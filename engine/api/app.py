"""The web server. Every response is built by view.py.

Handlers are all `async`, which keeps them on one thread. That is what makes it safe to share one
SQLite connection per story.
"""

import asyncio
import logging
import os
import sqlite3
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, Field, RootModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import view
from ..appdb import AppDb
from ..config import ensure_config, read_key
from ..models.adapter import ModelClient
from ..models.gateway import DEFAULT_MONTHLY_LIMIT, Gateway
from ..models.openrouter import OpenRouterClient
from ..models.practice import PracticeClient
from ..models.profiles import PRACTICE, PROFILES, Profile
from ..packs import load_packs
from ..paths import PACKS, WEB_DIST, DataFolder
from ..story.file import (
    MoveUnfinished,
    NoSuchMove,
    StoryDamaged,
    StoryError,
    StoryFile,
    StoryMovedOn,
    StoryTooNew,
)
from ..story.library import Library
from ..turn.runner import TurnRunner

log = logging.getLogger(__name__)

LOCAL_HOSTS = ["127.0.0.1", "localhost"]
KEEP_ALIVE_SECONDS = 10


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("Write something first.")
    return text.strip()


class NewStory(BaseModel):
    world_id: str


class NewMove(BaseModel):
    text: Annotated[str, Field(max_length=20_000), AfterValidator(_not_blank)]
    expected_turn: int


class SettingsChange(BaseModel):
    narrator: str | None = None
    monthly_limit_usd: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None = None


class PageTiming(BaseModel):
    first_word_ms: Annotated[int, Field(ge=0, le=3_600_000)]


class StreamEventBody(RootModel[view.StreamEvent]):
    """One message of the reply stream."""


def _problem_code(error: Exception) -> tuple[int, str]:
    match error:
        case StoryMovedOn():
            return 409, "story_moved_on"
        case MoveUnfinished():
            return 409, "move_unfinished"
        case NoSuchMove():
            return 404, "move_not_found"
        case StoryDamaged():
            return 422, "story_damaged"
        case StoryTooNew():
            return 422, "story_too_new"
        case StoryError():
            return 503, "story_unavailable"
        case FileNotFoundError():
            return 404, "story_not_found"
        case _:
            return 500, "internal"


def _problem_response(status: int, code: str) -> JSONResponse:
    return JSONResponse(view.problem(code).model_dump(), status_code=status)


class Services:
    def __init__(self, data: DataFolder, packs: Path, clients: Mapping[str, ModelClient]) -> None:
        data.prepare()
        ensure_config(data.config)
        self.data = data
        self.packs = load_packs(packs)
        self.app_db = AppDb(data.app_db)
        self.library = Library(data.stories)
        self.gateway = Gateway(clients, self.app_db)
        self.runner = TurnRunner(self.gateway, self.app_db)

    async def close(self) -> None:
        await self.runner.close()
        await self.gateway.close()
        self.library.close()
        self.app_db.close()

    def story(self, story_id: str) -> StoryFile:
        story = self.library.get(story_id)
        self.runner.recover(story_id, story)
        return story

    def narrator(self) -> Profile:
        return PROFILES.get(self.app_db.setting("narrator", PRACTICE.id), PRACTICE)

    def start(self, story_id: str, story: StoryFile, move_id: int) -> view.MoveView:
        move = story.move(move_id)
        self.runner.start(story_id, story, move, self.narrator())
        return view.move_view(move)


def create_app(
    data: DataFolder,
    *,
    packs: Path = PACKS,
    web: Path = WEB_DIST,
    clients: Mapping[str, ModelClient] | None = None,
) -> FastAPI:
    services: Services

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        nonlocal services
        services = Services(
            data,
            packs,
            clients
            or {
                "practice": PracticeClient(float(os.environ.get("ENGINE_PACE", "1"))),
                "openrouter": OpenRouterClient(lambda: read_key(data.config)),
            },
        )
        yield
        await services.close()

    app = FastAPI(
        title="engine",
        version="1",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        responses={"4XX": {"model": view.Problem}},
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)

    @app.middleware("http")
    async def same_site_only(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Other websites open in the same browser must not be able to use this server."""
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).hostname not in LOCAL_HOSTS:
            return _problem_response(403, "bad_request")
        return await call_next(request)

    async def on_error(_: Request, error: Exception) -> JSONResponse:
        status, code = _problem_code(error)
        if status == 500:
            log.error("Unexpected error", exc_info=error)
        return _problem_response(status, code)

    async def on_bad_request(_: Request, error: Exception) -> JSONResponse:
        return _problem_response(422, "bad_request")

    for kind in (StoryError, FileNotFoundError, sqlite3.Error, Exception):
        app.add_exception_handler(kind, on_error)
    app.add_exception_handler(RequestValidationError, on_bad_request)

    # Reading and starting stories

    @app.get("/api/worlds")
    async def list_worlds() -> list[view.WorldView]:
        return [view.world_view(pack) for pack in services.packs.values()]

    @app.get("/api/stories")
    async def list_stories() -> list[view.StorySummary]:
        opened = services.app_db.last_opened()
        summaries: list[view.StorySummary] = []
        for story_id in services.library.ids():
            last = opened.get(story_id)
            try:
                story = services.story(story_id)
                summaries.append(view.story_summary(story_id, story, last))
            except (StoryError, sqlite3.Error, ValueError, OSError) as error:
                code = _problem_code(error)[1]
                code = "story_damaged" if code == "internal" else code
                summaries.append(view.broken_summary(story_id, code, last))
        return sorted(summaries, key=lambda s: s.last_opened or "", reverse=True)

    @app.post("/api/stories", status_code=201, response_model=view.StoryView)
    async def create_story(
        body: NewStory,
    ) -> view.StoryView | JSONResponse:
        pack = services.packs.get(body.world_id)
        if pack is None:
            return _problem_response(404, "world_not_found")
        story_id, story = services.library.create(pack)
        services.app_db.touch_story(story_id)
        return view.story_view(story_id, story)

    @app.get("/api/stories/{story_id}")
    async def read_story(story_id: str) -> view.StoryView:
        story = services.story(story_id)
        services.app_db.touch_story(story_id)
        return view.story_view(story_id, story)

    # Playing

    @app.post("/api/stories/{story_id}/moves", status_code=202)
    async def send_move(story_id: str, body: NewMove) -> view.MoveView:
        story = services.story(story_id)
        move = story.begin_move(body.text, body.expected_turn)
        return services.start(story_id, story, move.id)

    @app.post("/api/stories/{story_id}/moves/{move_id}/retry", status_code=202)
    async def retry_move(story_id: str, move_id: int) -> view.MoveView:
        story = services.story(story_id)
        story.retry_move(move_id)
        return services.start(story_id, story, move_id)

    @app.post("/api/stories/{story_id}/moves/{move_id}/stop", status_code=204)
    async def stop_move(story_id: str, move_id: int) -> None:
        await services.runner.stop(story_id, move_id)

    @app.delete("/api/stories/{story_id}/moves/{move_id}", status_code=204)
    async def discard_move(story_id: str, move_id: int) -> None:
        services.story(story_id).discard_move(move_id)

    @app.get(
        "/api/stories/{story_id}/moves/{move_id}/stream",
        response_class=StreamingResponse,
        responses={200: {"model": StreamEventBody, "description": "Server-sent events"}},
    )
    async def stream_move(story_id: str, move_id: int) -> StreamingResponse:
        story = services.story(story_id)
        story.move(move_id)
        return StreamingResponse(
            _server_sent(services.runner, story_id, story, move_id),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/stories/{story_id}/moves/{move_id}/timing", status_code=204)
    async def page_timing(story_id: str, move_id: int, body: PageTiming) -> None:
        services.app_db.set_page_timing(story_id, move_id, body.first_word_ms)

    # Settings

    def settings_view() -> view.SettingsView:
        return view.SettingsView(
            narrator=services.narrator().id,
            models=[view.model_view(profile) for profile in PROFILES.values()],
            key_status=read_key(services.data.config)[0],
            key_file=str(services.data.config),
            spent_usd=services.app_db.spent_this_month(),
            monthly_limit_usd=services.app_db.setting("monthly_limit_usd", DEFAULT_MONTHLY_LIMIT),
        )

    @app.get("/api/settings")
    async def read_settings() -> view.SettingsView:
        return settings_view()

    @app.patch("/api/settings", response_model=view.SettingsView)
    async def change_settings(
        body: SettingsChange,
    ) -> view.SettingsView | JSONResponse:
        if body.narrator is not None:
            if body.narrator not in PROFILES:
                return _problem_response(422, "bad_request")
            services.app_db.set_setting("narrator", body.narrator)
        if body.monthly_limit_usd is not None:
            services.app_db.set_setting("monthly_limit_usd", body.monthly_limit_usd)
        return settings_view()

    if (web / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web, html=True))
    else:

        @app.get("/", include_in_schema=False)
        async def not_built() -> HTMLResponse:
            return HTMLResponse(
                "<p>The page hasn't been built yet. Close this and run <code>uv run play</code>.",
                status_code=503,
            )

    return app


async def _server_sent(
    runner: TurnRunner, story_id: str, story: StoryFile, move_id: int
) -> AsyncGenerator[str]:
    updates = aiter(runner.follow(story_id, story, move_id))
    waiting: asyncio.Task[Any] | None = None
    try:
        while True:
            waiting = waiting or asyncio.ensure_future(_next(updates))
            done, _ = await asyncio.wait([waiting], timeout=KEEP_ALIVE_SECONDS)
            if not done:
                yield ": still here\n\n"
                continue
            progress = waiting.result()
            waiting = None
            if progress is None:
                return
            yield f"data: {view.stream_event(progress).model_dump_json()}\n\n"
    finally:
        if waiting:
            waiting.cancel()


async def _next(updates: AsyncIterator[Any]) -> Any:
    return await anext(updates, None)

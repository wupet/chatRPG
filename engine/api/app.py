"""The web server. Every response is built by view.py.

Handlers are all `async`, which keeps them on one thread. That is what makes it safe to share one
SQLite connection per story.
"""

import asyncio
import json
import logging
import os
import secrets
import sqlite3
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AfterValidator, BaseModel, Field, RootModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .. import view
from ..appdb import AppDb
from ..config import ensure_config, read_key
from ..models.adapter import ModelClient, ModelError
from ..models.gateway import DEFAULT_MONTHLY_LIMIT, Gateway
from ..models.openrouter import OpenRouterClient
from ..models.practice import PracticeClient
from ..models.profiles import PRACTICE, PROFILES, Profile, find_profile
from ..models.profiles import Step as HelpStep
from ..packs import COVER_TYPES, Pack, load_catalogue, load_packs
from ..paths import PACKS, WEB_DIST, DataFolder
from ..settings import (
    Label,
    PlayerCharacter,
    StorySettings,
    known_settings,
    offered_choices,
)
from ..state.events import Event
from ..state.replay import replay
from ..story.copies import DELETING, Clock, Trashed, utc_now
from ..story.file import (
    BackupFailed,
    MoveUnfinished,
    NoSuchMove,
    NothingThere,
    StoryDamaged,
    StoryError,
    StoryFile,
    StoryMovedOn,
    StoryTooNew,
)
from ..story.library import Library
from ..turn import aside
from ..turn.correct import Correction, correction, known_lines
from ..turn.narrate import recorded_ages
from ..turn.plan import read_plan
from ..turn.remember import Call, Helpers, estimate, record_late, unrecorded
from ..turn.runner import TurnRunner
from ..view_memory import MemoryView, UnknownView, memory_view, unknown_view

log = logging.getLogger(__name__)

LOCAL_HOSTS = ["127.0.0.1", "localhost"]
KEEP_ALIVE_SECONDS = 10
SECONDS_A_TURN = 3  # to record one, about


def _not_blank(text: str) -> str:
    if not text.strip():
        raise ValueError("Write something first.")
    return text.strip()


type MoveText = Annotated[str, Field(max_length=20_000), AfterValidator(_not_blank)]


class NewStory(BaseModel):
    world_id: str
    settings: StorySettings | None = None


class Step(BaseModel):
    """Every change names the step it was made from, so that two tabs can't overwrite each other."""

    expected_turn: int


class NewMove(Step):
    text: MoveText


class Again(Step):
    """Write a turn again. With `text`, the player's move changes too."""

    text: MoveText | None = None
    note: Annotated[str, Field(max_length=2000)] = ""


class NewSettings(Step):
    settings: StorySettings


class BranchChange(BaseModel):
    name: Annotated[str, Field(max_length=60), AfterValidator(_not_blank)]


class DraftHint(BaseModel):
    """What to help with. Without text, it is what to do next."""

    text: Annotated[str, Field(max_length=20_000)] = ""
    earlier: Annotated[list[Annotated[str, Field(max_length=4000)]], Field(max_length=12)] = []
    """What was offered before, so that another try is different."""


class Words(BaseModel):
    turn_id: int
    words: Annotated[str, Field(max_length=300), AfterValidator(_not_blank)]


class Question(BaseModel):
    text: Annotated[str, Field(max_length=4000), AfterValidator(_not_blank)]


class Decision(Step):
    accept: bool


class Anyway(BaseModel):
    """Send a move in spite of a clash, and say how it fits, if the player wants to."""

    how: Annotated[str, Field(max_length=2000)] = ""


class HelperChange(BaseModel):
    plan: bool | None = None
    check: bool | None = None
    memory: bool | None = None
    facts: bool | None = None


class SettingsChange(BaseModel):
    default_model: str | None = None
    helpers: dict[str, HelperChange] | None = None
    """For each model, whether its replies are planned and checked."""
    spoilers: bool | None = None
    job_models: dict[str, str | None] | None = None
    monthly_limit_usd: Annotated[float, Field(ge=0, le=1000, allow_inf_nan=False)] | None = None


MOST_PERSONAS = 100


def _named(character: PlayerCharacter) -> PlayerCharacter:
    if not character.name:
        raise ValueError("Give the character a name.")
    return character


class NewPersona(BaseModel):
    character: Annotated[PlayerCharacter, AfterValidator(_named)]
    default: bool | None = None
    """Whether new stories start with this one. Empty leaves that as it is."""


class StoryChange(BaseModel):
    title: Annotated[str, Field(max_length=80), AfterValidator(_not_blank)] | None = None
    model: str | None = None


class NewFlag(BaseModel):
    note: Annotated[str, Field(max_length=2000)] = ""


class PageTiming(BaseModel):
    first_word_ms: Annotated[int, Field(ge=0, le=3_600_000)]


JOBS = {
    "plan": ("Scene plan", "Decides what each reply is about, before it is written."),
    "check": ("Reply check", "Finds and fixes lines that speak or decide for you."),
    "record": ("Memory", "Records what each turn shows, so the story stays true to it."),
    "facts": ("Fact check", "Compares your moves and the replies with what is recorded."),
    "draft": ("Help me write", "Suggests moves, or writes yours out more fully."),
    "aside": ("Ask outside the story", "Answers questions and suggests changes to settings."),
    "lookup": ("Word lookup", "Explains words you select. A small model is enough."),
}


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
        case NothingThere():
            return 409, "nothing_there"
        case ModelError():
            return 502, error.problem
        case BackupFailed():
            return 503, "backup_failed"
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
    def __init__(
        self,
        data: DataFolder,
        packs: Path,
        clients: Mapping[str, ModelClient],
        clock: Clock = utc_now,
    ) -> None:
        data.prepare()
        ensure_config(data.config)
        self.data = data
        self.packs = load_packs(packs)
        self.catalogue = load_catalogue(packs)
        self.app_db = AppDb(data.app_db)
        self.library = Library(data, clock)
        self.gateway = Gateway(clients, self.app_db)
        self.runner = TurnRunner(self.gateway, self.app_db, self._back_up)
        try:
            self.library.copies.adopt_old_removals(data.stories)
        except OSError as error:
            log.warning("A deleted chat's file couldn't be moved: %s", type(error).__name__)
        for story_id, path in self.library.copies.removing():  # interrupted before it was finished
            self._finish_removing(story_id, path)
        self.clear_expired()

    async def close(self) -> None:
        await self.runner.close()
        await self.gateway.close()
        self.library.close()
        self.app_db.close()

    def story(self, story_id: str) -> StoryFile:
        story = self.library.get(story_id)
        if pack := self.packs.get(story.info().pack_id):
            story.dropped_choices = pack.about.dropped_choices
            story.who_knows = {one.id: one.known_by for one in pack.about.facts if one.known_by}
        self.runner.recover(story_id, story)
        return story

    async def delete(self, story_id: str) -> None:
        for move_id in self.runner.running(story_id):
            await self.runner.stop(story_id, move_id)
        self.library.delete(story_id)

    async def restore_backup(self, story_id: str, backup_id: str) -> None:
        for move_id in self.runner.running(story_id):
            await self.runner.stop(story_id, move_id)
        self.library.restore(story_id, backup_id)

    def remove_for_good(self, one: Trashed) -> None:
        self.library.copies.begin_removing(one)
        self._finish_removing(one.story_id, one.path.with_suffix(DELETING))

    def _finish_removing(self, story_id: str, path: Path) -> None:
        """Remove the text in the log and the backups too, unless another copy is still in use."""
        copies = self.library.copies
        last = story_id not in {*self.library.ids(), *(one.story_id for one in copies.trashed())}
        if last:
            self.app_db.forget_story(story_id)
        try:
            copies.finish_removing(story_id, path, backups_too=last)
        except OSError as error:
            # It is out of the trash and the log already. The next start tries again.
            log.warning("A deleted chat's file couldn't be removed yet: %s", type(error).__name__)

    def clear_expired(self) -> None:
        for one in self.library.copies.expired():
            try:
                self.remove_for_good(one)
            except OSError as error:  # in use, so it is tried again later
                log.warning("An old chat in the trash stays for now: %s", type(error).__name__)

    def _back_up(self, story_id: str) -> None:
        """After a turn. A backup that can't be made never costs the player the turn."""
        try:
            if self.library.copies.is_due(story_id):
                self.library.back_up(story_id, "played")
        except (OSError, StoryError, sqlite3.Error) as error:
            log.warning("A story couldn't be backed up: %s", type(error).__name__)

    def default_model(self) -> Profile:
        return find_profile(self.app_db.setting("default_model", PRACTICE.id)) or PRACTICE

    def model(self, story_id: str) -> Profile:
        chosen = self.app_db.story_model(story_id)
        return (find_profile(chosen) or PRACTICE) if chosen else self.default_model()

    def job_model(self, job: str, story_id: str) -> Profile:
        chosen = self.app_db.setting("job_models", {}).get(job)
        own = self.model(story_id)
        if job in ("plan", "check", "record", "facts"):
            own = PROFILES.get(own.helper, own)
        return find_profile(chosen) or own

    def helped(self, model: Profile) -> tuple[bool, bool, bool, bool]:
        """Whether this model's replies are planned, checked, remembered and compared with that."""
        chosen = self.app_db.setting("helpers", {}).get(model.id, {})

        def on(step: HelpStep) -> bool:
            return chosen.get(step, step in model.steps)

        return on("plan"), on("check"), on("memory"), on("facts")

    def labels(self) -> tuple[list[Label], list[Label]]:
        """The genres and tags on offer: the app's, every world's, and the player's own."""
        genres = {label.name.lower(): label for label in self.catalogue.genres}
        tags = {label.name.lower(): label for label in self.catalogue.tags}
        own = self.app_db.setting("own_labels", {"genres": [], "tags": []})
        for pack in self.packs.values():
            _offer(genres, pack.settings.genre, *pack.settings.more_genres)
            _offer(tags, *pack.settings.tags)
        _offer(genres, *(Label.model_validate(one) for one in own["genres"]))
        _offer(tags, *(Label.model_validate(one) for one in own["tags"]))
        return [genres[name] for name in sorted(genres)], [tags[name] for name in sorted(tags)]

    def remember_labels(self, settings: StorySettings) -> None:
        """Offer what a player made up in their other chats too."""
        genres, tags = ({one.name.lower() for one in kind} for kind in self.labels())
        own = self.app_db.setting("own_labels", {"genres": [], "tags": []})
        mine = [settings.genre] if settings.genre else []
        new_genres = [g for g in (*mine, *settings.more_genres) if g.name.lower() not in genres]
        new_tags = [tag for tag in settings.tags if tag.name.lower() not in tags]
        if new_genres or new_tags:
            own["genres"] += [one.model_dump() for one in new_genres]
            own["tags"] += [one.model_dump() for one in new_tags]
            self.app_db.set_setting("own_labels", own)

    async def check(self, settings: StorySettings, story_id: str = "") -> StorySettings:
        """Raise an error if the settings break the rule on minors, or can't be checked."""
        model = self.model(story_id) if story_id else self.default_model()
        await self.gateway.allow(_words_in(settings), model, story_id=story_id)
        return settings

    def personas(self) -> dict[str, PlayerCharacter]:
        saved = self.app_db.setting("personas", {})
        return {key: PlayerCharacter.model_validate(one) for key, one in saved.items()}

    def default_persona(self) -> str | None:
        chosen = self.app_db.setting("default_persona", None)
        return chosen if chosen in self.app_db.setting("personas", {}) else None

    async def save_persona(self, persona_id: str, body: NewPersona) -> None:
        """Stories hold a copy of their own, so nothing here changes one."""
        await self.gateway.allow(body.character.told(), self.default_model(), story_id="")
        saved = self.app_db.setting("personas", {})
        saved[persona_id] = body.character.model_dump()
        self.app_db.set_setting("personas", saved)
        if body.default:
            self.app_db.set_setting("default_persona", persona_id)
        elif body.default is False and self.default_persona() == persona_id:
            self.app_db.set_setting("default_persona", None)

    def personas_view(self) -> list[view.PersonaView]:
        default = self.default_persona()
        return [
            view.PersonaView(id=key, character=one, default=key == default)
            for key, one in self.personas().items()
        ]

    def suggested(self, pack: Pack) -> StorySettings:
        """What the world suggests, with the player's usual character if they have one."""
        default = self.default_persona()
        if default is None:
            return pack.settings
        return pack.settings.model_copy(update={"character": self.personas()[default]})

    def story_view(self, story_id: str, story: StoryFile) -> view.StoryView:
        return view.story_view(
            story_id,
            story,
            self.packs.get(story.info().pack_id),
            model=self.model(story_id).id,
            spent_usd=self.app_db.story_cost(story_id),
            flags=self.app_db.flags(story_id),
        )

    def start(self, story_id: str, story: StoryFile, move_id: int) -> view.MoveView:
        move = story.move(move_id)
        model = self.model(story_id)
        plan, check, memory, facts = self.helped(model)
        helpers = Helpers(
            plan=self.job_model("plan", story_id) if plan else None,
            check=self.job_model("check", story_id) if check else None,
            memory=self.job_model("record", story_id) if memory else None,
            facts=self.job_model("facts", story_id) if facts else None,
        )
        self.runner.start(story_id, story, move, model, helpers)
        return view.move_view(move)


def _corrections(proposal: Mapping[str, Any]) -> list[Correction]:
    return [Correction.model_validate(one) for one in proposal.get("memory", [])]


def _offer(known: dict[str, Label], *labels: Label | None) -> None:
    for label in labels:
        if label:
            known.setdefault(label.name.lower(), label)


def _words_in(settings: StorySettings) -> str:
    """Everything in the settings that somebody wrote, for the check of the fixed rule."""
    labels = [settings.genre, *settings.more_genres, *settings.tags]
    parts = [f"{one.name}: {one.meaning}" for one in labels if one]
    parts += [settings.blend, settings.character.told(), settings.guidance]
    return "\n\n".join(part for part in parts if part)


def create_app(
    data: DataFolder,
    *,
    packs: Path = PACKS,
    web: Path = WEB_DIST,
    clients: Mapping[str, ModelClient] | None = None,
    clock: Clock = utc_now,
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
            clock,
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

    for kind in (StoryError, ModelError, FileNotFoundError, sqlite3.Error, Exception):
        app.add_exception_handler(kind, on_error)
    app.add_exception_handler(RequestValidationError, on_bad_request)

    # Worlds

    @app.get("/api/worlds/{world_id}", response_model=view.WorldDetailsView)
    async def read_world(world_id: str) -> view.WorldDetailsView | JSONResponse:
        pack = services.packs.get(world_id)
        if pack is None:
            return _problem_response(404, "world_not_found")
        return view.world_details(pack, services.suggested(pack))

    @app.get("/api/worlds/{world_id}/cover", response_class=FileResponse)
    async def read_cover(world_id: str) -> Response:
        pack = services.packs.get(world_id)
        if pack is None or pack.cover is None:
            return _problem_response(404, "world_not_found")
        # A pack may come from anyone, and an SVG can hold scripts. This stops them running.
        return FileResponse(
            pack.cover,
            media_type=COVER_TYPES[pack.cover.suffix],
            headers={
                "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox",
                "X-Content-Type-Options": "nosniff",
            },
        )

    # The player's own characters

    @app.get("/api/personas")
    async def list_personas() -> list[view.PersonaView]:
        return services.personas_view()

    @app.post("/api/personas", status_code=201, response_model=list[view.PersonaView])
    async def add_persona(body: NewPersona) -> list[view.PersonaView] | JSONResponse:
        if len(services.personas()) >= MOST_PERSONAS:
            return _problem_response(422, "bad_request")
        await services.save_persona(secrets.token_hex(4), body)
        return services.personas_view()

    @app.put("/api/personas/{persona_id}", response_model=list[view.PersonaView])
    async def change_persona(
        persona_id: str, body: NewPersona
    ) -> list[view.PersonaView] | JSONResponse:
        if persona_id not in services.personas():
            return _problem_response(404, "persona_not_found")
        await services.save_persona(persona_id, body)
        return services.personas_view()

    @app.delete("/api/personas/{persona_id}")
    async def delete_persona(persona_id: str) -> list[view.PersonaView]:
        saved = services.app_db.setting("personas", {})
        saved.pop(persona_id, None)
        services.app_db.set_setting("personas", saved)
        return services.personas_view()

    # Reading and starting stories

    @app.get("/api/worlds")
    async def list_worlds() -> list[view.WorldView]:
        return [view.world_view(pack) for pack in services.packs.values()]

    @app.get("/api/stories")
    async def list_stories() -> list[view.StorySummary]:
        services.clear_expired()
        opened = services.app_db.last_opened()
        summaries: list[view.StorySummary] = []
        for story_id in services.library.ids():
            last = opened.get(story_id)
            try:
                story = services.story(story_id)
                pack = services.packs.get(story.info().pack_id)
                summaries.append(view.story_summary(story_id, story, pack, last))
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
        if body.settings:
            await services.check(body.settings)
        try:
            story_id, story = services.library.create(
                pack, body.settings or services.suggested(pack)
            )
        except ValueError:  # an answer this world doesn't offer
            return _problem_response(422, "bad_request")
        if body.settings:
            services.remember_labels(body.settings)
        services.app_db.touch_story(story_id, services.default_model().id)
        return services.story_view(story_id, story)

    @app.get("/api/stories/{story_id}")
    async def read_story(story_id: str) -> view.StoryView:
        story = services.story(story_id)
        services.app_db.touch_story(story_id, services.default_model().id)
        return services.story_view(story_id, story)

    @app.patch("/api/stories/{story_id}", response_model=view.StoryView)
    async def change_story(story_id: str, body: StoryChange) -> view.StoryView | JSONResponse:
        story = services.story(story_id)
        if body.model is not None:
            if find_profile(body.model) is None:
                return _problem_response(422, "bad_request")
            services.app_db.touch_story(story_id, services.default_model().id)
            services.app_db.set_story_model(story_id, body.model)
        if body.title is not None:
            story.rename(" ".join(body.title.split()))
        return services.story_view(story_id, story)

    @app.get("/api/stories/{story_id}/suggested-name", response_model=view.NameView)
    async def suggest_name(story_id: str) -> view.NameView | JSONResponse:
        pack = services.packs.get(services.story(story_id).info().pack_id)
        if pack is None:
            return _problem_response(404, "world_not_found")
        return view.NameView(name=pack.suggest_name(services.library.names(pack.about.id)))

    @app.delete("/api/stories/{story_id}", status_code=204, response_model=None)
    async def delete_story(story_id: str) -> JSONResponse | None:
        try:
            await services.delete(story_id)
        except PermissionError:
            return _problem_response(409, "delete_failed")
        return None

    # Backups and the trash

    @app.get("/api/stories/{story_id}/backups")
    async def list_backups(story_id: str) -> list[view.BackupView]:
        if story_id not in services.library.ids():
            raise FileNotFoundError(story_id)
        return view.backups_view(services.library.copies.backups(story_id))

    @app.post(
        "/api/stories/{story_id}/backups/{backup_id}/restore", status_code=204, response_model=None
    )
    async def restore_backup(story_id: str, backup_id: str) -> JSONResponse | None:
        try:
            await services.restore_backup(story_id, backup_id)
        except FileNotFoundError:
            return _problem_response(404, "backup_not_found")
        except StoryDamaged:
            return _problem_response(422, "backup_damaged")
        except OSError:
            return _problem_response(409, "restore_failed")
        return None

    @app.get("/api/trash")
    async def list_trash() -> list[view.TrashedView]:
        services.clear_expired()
        copies = services.library.copies
        return [view.trashed_view(one, copies.days_left(one)) for one in copies.trashed()]

    @app.post("/api/trash/{trash_id}/restore", status_code=204, response_model=None)
    async def undelete_story(trash_id: str) -> JSONResponse | None:
        try:
            services.library.undelete(trash_id)
        except FileNotFoundError:
            return _problem_response(404, "not_in_trash")
        except OSError:
            return _problem_response(409, "restore_failed")
        return None

    @app.delete("/api/trash/{trash_id}", status_code=204, response_model=None)
    async def remove_story(trash_id: str) -> JSONResponse | None:
        try:
            services.remove_for_good(services.library.copies.in_trash(trash_id))
        except FileNotFoundError:
            return _problem_response(404, "not_in_trash")
        except OSError:
            return _problem_response(409, "delete_failed")
        return None

    @app.delete("/api/trash", status_code=204, response_model=None)
    async def empty_trash() -> JSONResponse | None:
        refused = False
        for one in services.library.copies.trashed():
            try:
                services.remove_for_good(one)
            except OSError:
                refused = True  # the others can still go
        return _problem_response(409, "delete_failed") if refused else None

    # Playing

    @app.post("/api/stories/{story_id}/moves", status_code=202)
    async def send_move(story_id: str, body: NewMove) -> view.MoveView:
        story = services.story(story_id)
        move = story.begin_move(body.text, body.expected_turn)
        return services.start(story_id, story, move.id)

    @app.post("/api/stories/{story_id}/continue", status_code=202)
    async def continue_story(story_id: str, body: Step) -> view.MoveView:
        story = services.story(story_id)
        move = story.begin_move("", body.expected_turn, "continue")
        return services.start(story_id, story, move.id)

    @app.post("/api/stories/{story_id}/turns/{turn_id}/again", status_code=202)
    async def write_again(story_id: str, turn_id: int, body: Again) -> view.MoveView:
        story = services.story(story_id)
        move = story.begin_again(
            turn_id, body.expected_turn, text=body.text, note=body.note.strip()
        )
        return services.start(story_id, story, move.id)

    # Moving around the story

    @app.post("/api/stories/{story_id}/undo")
    async def undo(story_id: str, body: Step) -> view.StoryView:
        story = services.story(story_id)
        story.undo(body.expected_turn)
        return services.story_view(story_id, story)

    @app.post("/api/stories/{story_id}/redo")
    async def redo(story_id: str, body: Step) -> view.StoryView:
        story = services.story(story_id)
        story.redo(body.expected_turn)
        return services.story_view(story_id, story)

    @app.post("/api/stories/{story_id}/turns/{turn_id}/choose")
    async def choose_version(story_id: str, turn_id: int, body: Step) -> view.StoryView:
        story = services.story(story_id)
        story.choose_version(turn_id, body.expected_turn)
        return services.story_view(story_id, story)

    @app.post("/api/stories/{story_id}/branches/{branch_id}/open")
    async def open_branch(story_id: str, branch_id: int) -> view.StoryView:
        story = services.story(story_id)
        story.choose_branch(branch_id)
        return services.story_view(story_id, story)

    @app.patch("/api/stories/{story_id}/branches/{branch_id}")
    async def rename_branch(story_id: str, branch_id: int, body: BranchChange) -> view.StoryView:
        story = services.story(story_id)
        story.rename_branch(branch_id, " ".join(body.name.split()))
        return services.story_view(story_id, story)

    @app.put("/api/stories/{story_id}/settings", response_model=view.StoryView)
    async def change_story_settings(
        story_id: str, body: NewSettings
    ) -> view.StoryView | JSONResponse:
        story = services.story(story_id)
        try:
            settings = body.settings.check_choices(offered_choices(story.state().settings))
        except ValueError:
            return _problem_response(422, "bad_request")
        await services.check(settings, story_id)
        story = services.story(story_id)  # it may have been deleted meanwhile
        story.change_settings(settings, body.expected_turn)
        services.remember_labels(settings)
        return services.story_view(story_id, story)

    @app.get("/api/story-options")
    async def story_options() -> view.OptionsView:
        return view.options_view(*services.labels())

    # Beside the story. None of these changes it.

    @app.post("/api/stories/{story_id}/drafts")
    async def help_me_write(story_id: str, body: DraftHint) -> view.DraftsView:
        story = services.story(story_id)
        model, turns, settings = (
            services.job_model("draft", story_id),
            story.turns(),
            story.settings(),
        )
        written = body.text.strip()
        if not written:
            request = aside.ideas_request(model, turns, settings, body.earlier)
            ideas = await services.gateway.structured(request, aside.Ideas, story_id=story_id)
            return view.DraftsView(drafts=ideas.drafts)
        answer = await services.gateway.structured(
            aside.flesh_out_request(model, turns, settings, written, body.earlier),
            aside.FleshedOut,
            story_id=story_id,
            wrong=lambda found: aside.wrong_speech(written, found.move),
        )
        return view.DraftsView(drafts=[answer.move])

    @app.post("/api/stories/{story_id}/lookup")
    async def look_up(story_id: str, body: Words) -> view.LookupView:
        story = services.story(story_id)
        if body.turn_id not in story.path_to(story.head()):
            raise NothingThere("That turn isn't in this branch.")
        request = aside.lookup_request(
            services.job_model("lookup", story_id), story.turns(body.turn_id), body.words
        )
        return view.LookupView(text=await services.gateway.complete(request, story_id=story_id))

    def asides_view(story: StoryFile) -> list[view.AsideView]:
        now, state = story.settings(), story.state()
        offered = offered_choices(state.settings)
        views: list[view.AsideView] = []
        for message in story.ooc_messages():
            changes: list[view.ChangeView] = []
            if message.proposal:
                proposal = json.loads(message.proposal)
                before = known_settings(proposal["before"])
                change = aside.saved_change(proposal["change"])
                # An open suggestion is compared with today, and a settled one with back then.
                start = before if message.decision else now
                after = change.apply(start, offered, services.labels()[1])
                changes = view.changes_view(start, after, offered)
                changes += [
                    view.ChangeView(name=one.name, before=one.before, after=one.after)
                    for one in _corrections(proposal)
                ]
            views.append(view.aside_view(message, changes))
        return views

    @app.get("/api/stories/{story_id}/asides")
    async def read_asides(story_id: str) -> list[view.AsideView]:
        return asides_view(services.story(story_id))

    @app.post("/api/stories/{story_id}/asides")
    async def ask_aside(story_id: str, body: Question) -> list[view.AsideView]:
        story = services.story(story_id)
        state = story.state()
        settings, offered = story.settings(), offered_choices(state.settings)
        recorded, ages = known_lines(state), recorded_ages(state)
        request = aside.aside_request(
            services.job_model("aside", story_id),
            story.turns(),
            settings,
            offered,
            story.ooc_messages(),
            body.text,
            state,
            recorded,
        )
        request = replace(request, ages=ages)
        answer = await services.gateway.structured(request, aside.AsideAnswer, story_id=story_id)
        story = services.story(story_id)  # it may have been deleted meanwhile
        proposal: str | None = None
        if answer.change:
            try:
                after = answer.change.apply(settings, offered, services.labels()[1])
            except ValueError:
                after = settings  # it suggested something that doesn't exist
            fixes = [correction(one, state, recorded) for one in answer.change.memory]
            fixes = [one for one in fixes if one and one.before != one.after]
            if fixes:
                told = "\n\n".join(one.after for one in fixes)
                model = services.model(story_id)
                await services.gateway.allow(told, model, story_id=story_id, ages=ages)
            if after != settings or fixes:
                await services.check(after, story_id)
                story = services.story(story_id)
                proposal = json.dumps(
                    {
                        "before": settings.model_dump(mode="json"),
                        "change": answer.change.model_dump(mode="json", exclude={"memory"}),
                        "memory": [one.model_dump(mode="json") for one in fixes],
                    },
                    ensure_ascii=False,
                )
        story.add_ooc(body.text, answer.reply, proposal)
        return asides_view(story)

    @app.post("/api/stories/{story_id}/asides/{message_id}")
    async def decide_aside(story_id: str, message_id: int, body: Decision) -> view.StoryView:
        story = services.story(story_id)
        after: StorySettings | None = None
        fixes: list[Event] = []
        if body.accept:
            proposal = next((m.proposal for m in story.ooc_messages() if m.id == message_id), None)
            if proposal is None:
                raise NothingThere("There is no such suggestion.")
            change = aside.saved_change(json.loads(proposal)["change"])
            offered = offered_choices(story.state().settings)
            after = change.apply(story.settings(), offered, services.labels()[1])
            await services.check(after, story_id)
            story = services.story(story_id)
            state = story.state()
            for one in _corrections(json.loads(proposal)):
                new = one.load(state)
                state = replay(new, state, story.head())
                fixes += new
        story.decide_ooc(message_id, body.expected_turn, after, fixes)
        return services.story_view(story_id, story)

    @app.get("/api/stories/{story_id}/turns/{turn_id}/plan", response_model=view.PlanView)
    async def read_scene_plan(story_id: str, turn_id: int) -> view.PlanView | JSONResponse:
        if not services.app_db.setting("spoilers", False):
            return _problem_response(403, "spoilers_off")
        story = services.story(story_id)
        if turn_id not in story.path_to(story.head()):
            raise NothingThere("That turn isn't in this branch.")
        return view.plan_view(read_plan(story.turns(turn_id)[-1].plan))

    # What the story has recorded

    def memory(story_id: str, story: StoryFile) -> MemoryView:
        state, turns = story.state(), story.turns()
        left = unrecorded(state, turns)
        cost = estimate(services.job_model("record", story_id), left)
        return memory_view(
            state, turns, unrecorded=len(left), cost=cost, seconds=len(left) * SECONDS_A_TURN
        )

    @app.get("/api/stories/{story_id}/memory")
    async def read_memory(story_id: str) -> MemoryView:
        return memory(story_id, services.story(story_id))

    @app.get("/api/stories/{story_id}/memory/unknown", response_model=list[UnknownView])
    async def read_unknown(story_id: str) -> list[UnknownView] | JSONResponse:
        if not services.app_db.setting("spoilers", False):
            return _problem_response(403, "spoilers_off")
        return unknown_view(services.story(story_id).state())

    @app.post("/api/stories/{story_id}/memory/record")
    async def record_so_far(story_id: str, body: Step) -> view.StoryView:
        """Read the turns that were never recorded. What is found goes in as one step."""
        story = services.story(story_id)
        if story.open_move():
            raise MoveUnfinished
        if story.head() != body.expected_turn:
            raise StoryMovedOn
        state = story.state()
        call = Call(services.gateway, story_id, 0, recorded_ages(state))
        model = services.job_model("record", story_id)
        found = await record_late(call, model, state, story.turns())
        if not found:
            raise ModelError("bad_answer", "nothing was recorded")
        story = services.story(story_id)  # it may have been deleted meanwhile
        story.change_memory(found, body.expected_turn)
        return services.story_view(story_id, story)

    # A move that is running or unfinished

    @app.post("/api/stories/{story_id}/moves/{move_id}/anyway", status_code=202)
    async def send_anyway(story_id: str, move_id: int, body: Anyway) -> view.MoveView:
        story = services.story(story_id)
        story.accept_clash(move_id, body.how.strip())
        return services.start(story_id, story, move_id)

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

    # Flags, which stay on this computer and never reach a model

    @app.put("/api/stories/{story_id}/turns/{turn_id}/flag", status_code=204)
    async def flag_reply(story_id: str, turn_id: int, body: NewFlag) -> None:
        story = services.story(story_id)
        turn = next((one for one in story.turns() if one.node_id == turn_id), None)
        if turn is None:
            raise NothingThere
        services.app_db.flag(
            story_id,
            turn_id,
            move_id=turn.move_id,
            note=body.note.strip(),
            move=turn.player_input or "",
            reply=turn.reply,
            version=story.version_number(turn_id),
        )

    @app.delete("/api/stories/{story_id}/turns/{turn_id}/flag", status_code=204)
    async def unflag_reply(story_id: str, turn_id: int) -> None:
        services.app_db.unflag(story_id, turn_id)

    @app.post("/api/stories/{story_id}/moves/{move_id}/timing", status_code=204)
    async def page_timing(story_id: str, move_id: int, body: PageTiming) -> None:
        services.app_db.set_page_timing(story_id, move_id, body.first_word_ms)

    # Settings

    def settings_view() -> view.SettingsView:
        return view.SettingsView(
            default_model=services.default_model().id,
            jobs=[
                view.JobView(
                    id=job,
                    name=name,
                    about=about,
                    model=services.app_db.setting("job_models", {}).get(job),
                )
                for job, (name, about) in JOBS.items()
            ],
            models=[
                view.model_view(profile, *services.helped(profile)) for profile in PROFILES.values()
            ],
            spoilers=services.app_db.setting("spoilers", False),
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
        if body.default_model is not None:
            if find_profile(body.default_model) is None:
                return _problem_response(422, "bad_request")
            services.app_db.set_setting("default_model", body.default_model)
        if body.job_models:
            chosen = {**services.app_db.setting("job_models", {}), **body.job_models}
            models = [model for model in chosen.values() if model is not None]
            if not set(chosen) <= set(JOBS) or not all(map(find_profile, models)):
                return _problem_response(422, "bad_request")
            services.app_db.set_setting("job_models", chosen)
        if body.helpers:
            if not all(map(find_profile, body.helpers)):
                return _problem_response(422, "bad_request")
            helpers = services.app_db.setting("helpers", {})
            for model, change in body.helpers.items():
                helpers[model] = {**helpers.get(model, {}), **change.model_dump(exclude_none=True)}
            services.app_db.set_setting("helpers", helpers)
        if body.spoilers is not None:
            services.app_db.set_setting("spoilers", body.spoilers)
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

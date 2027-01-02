"""Shared fixtures, and the guard that keeps every test off the network."""

import asyncio
import json
import os
import socket
import sys
from collections.abc import AsyncGenerator, Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.api.app import create_app
from engine.models.adapter import Delta, Finished, ModelRequest
from engine.models.practice import PracticeClient
from engine.paths import DataFolder

os.environ["ENGINE_OFFLINE"] = "1"  # the real client refuses to work while this is set


class NetworkBlocked(RuntimeError):
    pass


def _guard(address: Any) -> None:
    host = address[0] if isinstance(address, tuple) else address  # pyright: ignore[reportUnknownVariableType]
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise NetworkBlocked("Tests may only connect to this computer.")


@pytest.fixture(autouse=True, scope="session")
def no_network() -> Iterator[None]:
    patch = pytest.MonkeyPatch()
    connect, connect_ex, lookup = (
        socket.socket.connect,
        socket.socket.connect_ex,
        socket.getaddrinfo,
    )

    def guarded_connect(self: socket.socket, address: Any) -> None:
        _guard(address)
        connect(self, address)

    def guarded_connect_ex(self: socket.socket, address: Any) -> int:
        _guard(address)
        return connect_ex(self, address)

    def guarded_lookup(host: Any, *rest: Any, **options: Any) -> Any:
        if host is not None:
            _guard((host,))
        return lookup(host, *rest, **options)

    patch.setattr(socket.socket, "connect", guarded_connect)
    patch.setattr(socket.socket, "connect_ex", guarded_connect_ex)
    patch.setattr(socket, "getaddrinfo", guarded_lookup)
    if sys.platform == "win32":
        # asyncio on Windows connects without going through socket.connect
        proactor = asyncio.IocpProactor
        original = proactor.connect

        def guarded_proactor(self: Any, conn: Any, address: Any) -> Any:
            _guard(address)
            return original(self, conn, address)

        patch.setattr(proactor, "connect", guarded_proactor)
    yield
    patch.undo()


class ScriptedClient:
    """Plays whatever the test tells it to, and remembers what it was asked."""

    def __init__(self) -> None:
        self.requests: list[ModelRequest] = []
        # The scene plan and the reply check are asked for around every reply. They have answers
        # of their own, so that a test about something else doesn't have to mention them.
        self.behind: list[ModelRequest] = []
        self.plan = json.dumps({"thread": "What the player just did"})
        self.check = json.dumps({"problems": []})
        # The story's memory: what the move clashes with, what the reply gets wrong and what is
        # new. A test about it puts answers here, and may look at what was asked.
        self.memory: list[ModelRequest] = []
        self.answers: dict[str, str] = {}
        # What the check of the rule on minors answers, unless a test is about that check.
        self.verdict = "unclear"
        self.judged: list[ModelRequest] = []
        self.script: list[Delta | Finished | Exception] = []
        self.say("The door opens.")

    def say(self, *parts: str, cost: float | None = 0.001) -> None:
        self.script = [*(Delta(part) for part in parts)]
        self.script.append(Finished("stop", 100, 10, cost, "test-host"))

    async def stream(self, request: ModelRequest) -> AsyncGenerator[Delta | Finished]:
        if request.job == "guard":
            self.judged.append(request)
            await asyncio.sleep(0)
            yield Delta(json.dumps({"sexual": "", "involves": "", "verdict": self.verdict}))
            yield Finished("stop", 100, 10, 0.0, "test-host")
            return
        if request.job in ("plan", "check"):
            self.behind.append(request)
            await asyncio.sleep(0)
            yield Delta(self.plan if request.job == "plan" else self.check)
            yield Finished("stop", 100, 10, 0.0, "test-host")
            return
        if request.job in ("record", "clash", "confirm", "facts", "settle"):
            self.memory.append(request)
            await asyncio.sleep(0)
            yield Delta(self.answers.get(request.job, "{}"))
            yield Finished("stop", 100, 10, 0.0, "test-host")
            return
        self.requests.append(request)
        for item in self.script:
            await asyncio.sleep(0)
            if isinstance(item, Exception):
                raise item
            yield item

    async def close(self) -> None:
        pass


@pytest.fixture
def data(tmp_path: Path) -> DataFolder:
    return DataFolder(tmp_path / "data")


@pytest.fixture
def paid() -> ScriptedClient:
    """Stands in for OpenRouter."""
    return ScriptedClient()


type StartApp = Callable[[], TestClient]


@pytest.fixture
def start_app(data: DataFolder, paid: ScriptedClient) -> Iterator[StartApp]:
    """Starts the app, stopping the one before it, as closing and reopening would."""
    running: list[TestClient] = []

    def stop() -> None:
        while running:
            running.pop().__exit__(None, None, None)

    def start() -> TestClient:
        stop()
        app = create_app(data, clients={"practice": PracticeClient(pace=0), "openrouter": paid})
        client = TestClient(app, base_url="http://127.0.0.1")
        client.__enter__()
        running.append(client)
        return client

    yield start
    stop()


@pytest.fixture
def client(start_app: StartApp) -> TestClient:
    return start_app()


def plan_replies(client: TestClient, *models: str) -> None:
    """Planning is off unless somebody turns it on."""
    body = {"helpers": {model: {"plan": True} for model in models}}
    assert client.patch("/api/settings", json=body).status_code == 200


def new_story(client: TestClient, world: str = "isekai") -> dict[str, Any]:
    response = client.post("/api/stories", json={"world_id": world})
    assert response.status_code == 201
    return response.json()


def stream(client: TestClient, story_id: str, move_id: int) -> list[dict[str, Any]]:
    response = client.get(f"/api/stories/{story_id}/moves/{move_id}/stream")
    assert response.status_code == 200
    lines = response.text.split("\n\n")
    return [json.loads(line.removeprefix("data: ")) for line in lines if line.startswith("data: ")]


def play(client: TestClient, story_id: str, text: str) -> dict[str, Any]:
    """Send a move and return the event that ended it."""
    turns = client.get(f"/api/stories/{story_id}").json()["turns"]
    response = client.post(
        f"/api/stories/{story_id}/moves", json={"text": text, "expected_turn": turns[-1]["id"]}
    )
    assert response.status_code == 202, response.text
    return stream(client, story_id, response.json()["id"])[-1]

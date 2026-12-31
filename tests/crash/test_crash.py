"""Kill the real server mid-reply, then reopen it."""

import json
import os
import socket
import subprocess
import sys
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import httpx

from engine.paths import REPO


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@contextmanager
def server(data: Path, pace: str) -> Generator[httpx.Client]:
    port = free_port()
    program = (
        "import uvicorn; from engine.api.app import create_app;"
        "from engine.paths import default_data_folder;"
        f"uvicorn.run(create_app(default_data_folder()), port={port}, log_level='warning')"
    )
    environment = {**os.environ, "ENGINE_DATA_DIR": str(data), "ENGINE_PACE": pace}
    process = subprocess.Popen([sys.executable, "-c", program], cwd=REPO, env=environment)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as client:
            for _ in range(200):
                try:
                    client.get("/api/worlds")
                    break
                except httpx.TransportError:
                    time.sleep(0.05)
            yield client
    finally:
        process.kill()  # no warning and no chance to tidy up
        process.wait()


def test_a_killed_app_keeps_the_partial_reply_and_can_retry(tmp_path: Path) -> None:
    with server(tmp_path, pace="1") as client:
        story = client.post("/api/stories", json={"world_id": "mystery"}).json()
        move = client.post(
            f"/api/stories/{story['id']}/moves",
            json={"text": "I look at the case.", "expected_turn": story["turns"][-1]["id"]},
        ).json()
        url = f"/api/stories/{story['id']}/moves/{move['id']}/stream"
        seen = ""
        with client.stream("GET", url) as response:
            for line in response.iter_lines():
                if line.startswith("data: "):
                    seen += json.loads(line[6:])["text"]
                if len(seen) > 250:
                    break

    with server(tmp_path, pace="0") as client:
        story = client.get(f"/api/stories/{story['id']}").json()
        assert len(story["turns"]) == 1
        left = story["open_move"]
        assert left["input"] == "I look at the case."
        assert left["problem"]["code"] == "closed"
        assert left["partial"]
        assert seen.startswith(left["partial"][:100])

        client.post(f"/api/stories/{story['id']}/moves/{left['id']}/retry")
        client.get(f"/api/stories/{story['id']}/moves/{left['id']}/stream")
        story = client.get(f"/api/stories/{story['id']}").json()
        assert story["open_move"] is None
        assert len(story["turns"]) == 2
        assert story["turns"][1]["input"] == "I look at the case."

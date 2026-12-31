"""A hidden fact, or a key, must never leave the engine."""

import logging
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from engine.api.app import create_app
from engine.models.adapter import ModelError
from engine.models.practice import PracticeClient
from engine.paths import PACKS, DataFolder

from ..conftest import ScriptedClient, new_story, play

MARKER = "zq-hidden-marker"
KEY = "key-marker-value"  # pragma: allowlist secret


def test_hidden_facts_and_keys_stay_inside(
    tmp_path: Path, data: DataFolder, paid: ScriptedClient, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    packs = tmp_path / "packs"
    shutil.copytree(PACKS / "mystery", packs / "mystery")
    with (packs / "mystery" / "world.yaml").open("a", encoding="utf-8") as file:
        file.write(f"  - id: {MARKER}\n    text: {MARKER}\n    visibility: hidden\n")
    (packs / "mystery" / "secrets.yaml").write_text(
        f"- id: s\n  truth: {MARKER}\n  revealed_after: [c]\n"
        f"  clues: [{{ id: c, text: {MARKER}, found_by: {MARKER} }}]\n",
        encoding="utf-8",
    )
    data.prepare()
    data.config.write_text(f'openrouter_api_key = "{KEY}"\n', encoding="utf-8")

    seen: list[str] = []
    app = create_app(data, packs=packs, clients={"practice": PracticeClient(0), "openrouter": paid})
    with TestClient(app, base_url="http://127.0.0.1") as client:
        send = client.send

        def recording(request: object, **options: object) -> object:
            response = send(request, **options)  # pyright: ignore
            seen.append(response.text + str(response.headers))
            return response

        client.send = recording  # pyright: ignore
        story_id = new_story(client, "mystery")["id"]
        client.patch(f"/api/stories/{story_id}", json={"model": "glm-5.3"})
        play(client, story_id, "I look around.")
        paid.script = [ModelError("host_failed")]
        play(client, story_id, "I look again.")
        for path in ("worlds", "worlds/mystery", "stories", f"stories/{story_id}", "settings"):
            assert client.get(f"/api/{path}").status_code == 200

    # The marker really was in the story, so this test would notice it getting out.
    assert MARKER.encode() in (data.stories / f"{story_id}.story").read_bytes()
    prompts = "".join(m.content for request in paid.requests for m in request.messages)
    everything = "".join([*seen, prompts, caplog.text])
    assert len(seen) > 8
    assert MARKER not in everything
    assert KEY not in everything
    for path in (data.app_db, data.stories / f"{story_id}.story"):
        assert KEY.encode() not in path.read_bytes()

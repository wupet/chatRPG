import json
import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.api.app import create_app
from engine.models.adapter import Delta, Finished, ModelError
from engine.models.practice import REPLIES
from engine.paths import REPO, DataFolder
from engine.story.file import StoryFile

from ..conftest import ScriptedClient, StartApp, new_story, play, stream


def test_play_close_reopen_and_carry_on(start_app: StartApp) -> None:
    story_id = new_story(start_app())["id"]
    first = play(start_app(), story_id, "I follow the light.")
    assert first["type"] == "saved"
    assert first["turn"]["reply"] == REPLIES[0]

    client = start_app()
    assert play(client, story_id, "I knock.")["turn"]["reply"] == REPLIES[1]
    story = client.get(f"/api/stories/{story_id}").json()
    assert [turn["input"] for turn in story["turns"]] == [None, "I follow the light.", "I knock."]
    assert story["open_move"] is None
    [summary] = client.get("/api/stories").json()
    assert summary["turn_count"] == 2
    assert summary["last_opened"]


@pytest.mark.parametrize("world", ["hero", "isekai", "mystery", "river"])
def test_the_model_reads_the_world_and_the_whole_story(
    client: TestClient, paid: ScriptedClient, world: str
) -> None:
    client.patch("/api/settings", json={"default_model": "deepseek-v4.1-flash"})
    story = new_story(client, world)
    play(client, story["id"], "I knock.")
    paid.say("Nobody ", "answers.")
    assert play(client, story["id"], "I wait.")["turn"]["reply"] == "Nobody answers."
    contents = [message.content for message in paid.requests[-1].messages]
    assert contents[2:-1] == [story["turns"][0]["reply"], "I knock.", "The door opens."]
    move, instructions = contents[-1].split("\n\n", 1)
    assert move == "I wait."
    assert instructions.startswith("[For the narrator: ")


def test_streamed_text_adds_up_to_the_saved_reply(client: TestClient, paid: ScriptedClient) -> None:
    client.patch("/api/settings", json={"default_model": "deepseek-v4.1-flash"})
    paid.say("  \n", "The ", "door ", "opens.", "\n")
    story = new_story(client)
    turn = story["turns"][0]["id"]
    sent = client.post(
        f"/api/stories/{story['id']}/moves", json={"text": "go", "expected_turn": turn}
    ).json()
    events = stream(client, story["id"], sent["id"])
    if events[0]["type"] == "snapshot":  # the reply may already have finished
        assert "".join(e["text"] for e in events[:-1]).strip() == "The door opens."
    assert events[-1]["turn"]["reply"] == "The door opens."


@pytest.mark.parametrize(
    ("script", "code", "partial"),
    [
        ([ModelError("rate_limited", billed=False)], "rate_limited", ""),
        ([Delta("The door "), ModelError("host_failed")], "host_failed", "The door"),
        ([Finished("stop")], "empty_reply", ""),
        ([Delta(" \n "), Finished("stop")], "empty_reply", ""),
        ([Delta("The door "), ValueError("bug")], "internal", "The door"),
    ],
)
def test_failures_keep_the_move_and_can_be_retried(
    client: TestClient, paid: ScriptedClient, script: list[Any], code: str, partial: str
) -> None:
    client.patch("/api/settings", json={"default_model": "deepseek-v4.1-flash"})
    paid.script = script
    story_id = new_story(client)["id"]
    ended = play(client, story_id, "I push.")
    assert ended["type"] == "stopped"
    assert ended["move"]["problem"]["code"] == code
    assert ended["move"]["partial"] == partial
    story = client.get(f"/api/stories/{story_id}").json()
    assert len(story["turns"]) == 1
    assert story["open_move"] == ended["move"]

    paid.say("It gives.")
    move_id = ended["move"]["id"]
    assert client.post(f"/api/stories/{story_id}/moves/{move_id}/retry").status_code == 202
    assert stream(client, story_id, move_id)[-1]["turn"]["input"] == "I push."
    # Only the finished reply was ever added to the story the model reads.
    assert "The door" not in "".join(m.content for m in paid.requests[-1].messages[3:])


def test_a_failed_move_can_be_changed(client: TestClient) -> None:
    story_id = new_story(client)["id"]
    ended = play(client, story_id, "I push. [fail]")
    url = f"/api/stories/{story_id}/moves/{ended['move']['id']}"
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert play(client, story_id, "I pull.")["type"] == "saved"


def test_cut_off_replies_end_at_a_sentence(client: TestClient) -> None:
    reply = play(client, new_story(client)["id"], "Go. [cut]")["turn"]["reply"]
    assert reply != REPLIES[0]
    assert REPLIES[0].startswith(reply)
    assert reply[-1] in '."'


def test_stopping_keeps_what_was_written(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("engine.models.practice.asyncio.sleep", _forever_after(3))
    story = new_story(client)
    turn = story["turns"][0]["id"]
    url = f"/api/stories/{story['id']}/moves"
    move = client.post(url, json={"text": "go", "expected_turn": turn}).json()
    client.get("/api/worlds")
    assert client.post(f"{url}/{move['id']}/stop").status_code == 204
    left = client.get(f"/api/stories/{story['id']}").json()["open_move"]
    assert left["problem"]["code"] == "stopped"
    assert REPLIES[0].startswith(left["partial"])


def _forever_after(calls: int) -> Any:
    import asyncio

    count = 0
    real = asyncio.sleep

    async def sleep(_: float) -> None:
        nonlocal count
        count += 1
        await (asyncio.Event().wait() if count > calls else real(0))

    return sleep


def test_a_disk_error_never_leaves_a_move_stuck(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: Any, **__: Any) -> None:
        raise sqlite3.OperationalError("database is locked")

    story_id = new_story(client)["id"]
    with monkeypatch.context() as broken:
        for method in ("finish_move", "stop_move", "save_partial"):
            broken.setattr(StoryFile, method, refuse)
        ended = play(client, story_id, "Go.")
    assert ended["type"] == "stopped"
    assert ended["move"]["problem"]

    left = client.get(f"/api/stories/{story_id}").json()["open_move"]
    assert left["problem"]["code"] == "closed"
    assert client.delete(f"/api/stories/{story_id}/moves/{left['id']}").status_code == 204
    assert play(client, story_id, "Go on.")["type"] == "saved"


def test_a_second_tab_cannot_overwrite_the_first(client: TestClient) -> None:
    story = new_story(client)
    play(client, story["id"], "First.")
    late = {"text": "Late.", "expected_turn": story["turns"][0]["id"]}
    response = client.post(f"/api/stories/{story['id']}/moves", json=late)
    assert response.status_code == 409
    assert response.json()["code"] == "story_moved_on"


@pytest.mark.parametrize("body", [{"text": "  ", "expected_turn": 1}, {"text": "x"}, {}])
def test_bad_input_gets_a_readable_answer(client: TestClient, body: dict[str, Any]) -> None:
    response = client.post(f"/api/stories/{new_story(client)['id']}/moves", json=body)
    assert response.status_code == 422
    assert response.json().keys() == {"code", "title", "help"}


def test_missing_and_damaged_stories(client: TestClient, data: DataFolder) -> None:
    for name in ("nope", "..%2F..%2Fapp", "%2e%2e"):
        assert client.get(f"/api/stories/{name}").status_code == 404
    good = new_story(client)["id"]
    (data.stories / "bad.story").write_bytes(b"nonsense" * 200)
    response = client.get("/api/stories/bad")
    assert (response.status_code, response.json()["code"]) == (422, "story_damaged")
    listed = {s["id"]: s["problem"] for s in client.get("/api/stories").json()}
    assert listed[good] is None
    assert listed["bad"]["code"] == "story_damaged"


def test_other_websites_are_refused(client: TestClient) -> None:
    evil = {"origin": "https://example.com"}
    body = {"world_id": "isekai"}
    assert client.post("/api/stories", json=body, headers=evil).status_code == 403
    assert client.get("/api/stories", headers={"host": "example.com"}).status_code == 400
    assert client.get("/api/stories").json() == []


def test_every_turn_is_timed(client: TestClient, data: DataFolder) -> None:
    story_id = new_story(client)["id"]
    move_id = play(client, story_id, "Go.")["turn"]["move_id"]
    url = f"/api/stories/{story_id}/moves/{move_id}/timing"
    assert client.post(url, json={"first_word_ms": 412}).status_code == 204
    db = sqlite3.connect(data.app_db)
    row = db.execute(
        "SELECT model, page_first_word_ms, server_first_word_ms, total_ms FROM timings"
    )
    model, page, server, total = row.fetchone()
    db.close()
    assert (model, page) == ("practice", 412)
    assert 0 <= server <= total


def test_the_committed_api_description_is_current(data: DataFolder) -> None:
    committed = json.loads((REPO / "web" / "openapi.json").read_text("utf-8"))
    assert committed == json.loads(json.dumps(create_app(data).openapi())), (
        "Run: uv run python scripts/api_types.py"
    )

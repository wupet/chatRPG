"""Managing chats: worlds, names, models, deleting, and chats from earlier versions."""

import shutil
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.models.adapter import Delta
from engine.paths import DataFolder
from engine.story.library import Library

from ..conftest import ScriptedClient, StartApp, new_story, play

OLD = Path(__file__).parent.parent / "fixtures" / "checkpoint-1"
MODEL = "deepseek-v4.1-flash"


def calls(data: DataFolder) -> list[Any]:
    db = sqlite3.connect(data.app_db)
    try:
        sql = (
            "SELECT story_id, prompt, reply, cost_usd, tokens_in FROM calls "
            "WHERE job = 'narrator' ORDER BY id"
        )
        return db.execute(sql).fetchall()
    finally:
        db.close()


def left_over(data: DataFolder) -> list[Path]:
    """Everything that is still on the disk of any chat."""
    return [one for kind in (data.stories, data.backups, data.trash) for one in kind.iterdir()]


def test_worlds_show_a_card_and_public_details(client: TestClient) -> None:
    cards = client.get("/api/worlds").json()
    assert {card["id"] for card in cards} == {"hero", "isekai", "mystery", "river"}
    for card in cards:
        assert card["tags"]
        details = client.get(f"/api/worlds/{card['id']}").json()
        for field in ("description", "tone", "characters", "content_notes", "suggested_settings"):
            assert details[field], field
        cover = client.get(card["cover"]["url"])
        assert cover.headers["content-type"] == "image/svg+xml"
        assert "sandbox" in cover.headers["content-security-policy"]
    for path in ("nowhere", "nowhere/cover", "..%2Fmystery"):
        assert client.get(f"/api/worlds/{path}").status_code == 404


def test_chats_in_one_world_get_different_names(client: TestClient) -> None:
    names = [new_story(client)["title"] for _ in range(8)]
    assert len(set(names)) == 8
    story_id = client.get("/api/stories").json()[0]["id"]
    suggested = client.get(f"/api/stories/{story_id}/suggested-name").json()["name"]
    assert suggested not in names


def test_a_chat_can_be_renamed(start_app: StartApp) -> None:
    story_id = new_story(start_app())["id"]
    url = f"/api/stories/{story_id}"
    renamed = start_app().patch(url, json={"title": "  The one with\n the goat "}).json()
    assert renamed["title"] == "The one with the goat"
    client = start_app()
    assert client.get("/api/stories").json()[0]["title"] == "The one with the goat"
    for bad in ("  ", "x" * 81):
        assert client.patch(url, json={"title": bad}).status_code == 422


def test_each_chat_keeps_its_own_model(start_app: StartApp, paid: ScriptedClient) -> None:
    client = start_app()
    first = new_story(client)
    client.patch("/api/settings", json={"default_model": "glm-5.3"})
    second = new_story(client)
    assert (first["model"], second["model"]) == ("practice", "glm-5.3")
    client.patch(f"/api/stories/{first['id']}", json={"model": MODEL})

    client = start_app()
    client.patch("/api/settings", json={"default_model": "practice"})
    play(client, first["id"], "Go.")
    play(client, second["id"], "Go.")
    assert [request.profile.id for request in paid.requests] == [MODEL, "glm-5.3"]
    bad = client.patch(f"/api/stories/{first['id']}", json={"model": "nope"})
    assert bad.status_code == 422


def test_emptying_the_trash_removes_the_text_and_keeps_the_cost(
    start_app: StartApp, paid: ScriptedClient, data: DataFolder
) -> None:
    client = start_app()
    client.patch("/api/settings", json={"default_model": MODEL})
    gone, kept = new_story(client)["id"], new_story(client)["id"]
    paid.say("A zebra-reply.")
    play(client, gone, "A zebra-move.")
    paid.say("Another reply.")
    play(client, kept, "Another move.")

    assert client.delete(f"/api/stories/{gone}").status_code == 204
    assert client.get(f"/api/stories/{gone}").status_code == 404
    assert client.delete(f"/api/stories/{gone}").status_code == 404
    assert "zebra" in calls(data)[0][1]  # until it leaves the trash, all of it can come back
    assert client.delete("/api/trash").status_code == 204
    assert [story["id"] for story in client.get("/api/stories").json()] == [kept]
    assert client.get("/api/settings").json()["spent_usd"] == pytest.approx(0.002)  # pyright: ignore[reportUnknownMemberType]
    assert client.get(f"/api/stories/{kept}").json()["spent_usd"] == 0.001

    removed, other = calls(data)
    assert removed == ("deleted", "", "", 0.001, 100)
    assert "Another move." in other[1]
    start_app()
    for path in data.root.rglob("*"):
        if path.is_file():
            assert b"zebra" not in path.read_bytes(), path.name
            assert gone not in path.name


def test_deleting_during_a_reply_stops_it_first(client: TestClient, paid: ScriptedClient) -> None:
    client.patch("/api/settings", json={"default_model": MODEL})
    story = new_story(client)
    paid.script = [Delta("word ")] * 100_000
    body = {"text": "Go.", "expected_turn": story["turns"][0]["id"]}
    client.post(f"/api/stories/{story['id']}/moves", json=body)
    assert client.delete(f"/api/stories/{story['id']}").status_code == 204
    assert client.get("/api/stories").json() == []


def test_a_damaged_chat_can_be_deleted(client: TestClient, data: DataFolder) -> None:
    (data.stories / "bad.story").write_bytes(b"nonsense" * 200)
    assert client.delete("/api/stories/bad").status_code == 204
    assert client.get("/api/stories").json() == []


def test_a_removal_cut_short_is_finished_at_the_next_start(
    start_app: StartApp, paid: ScriptedClient, data: DataFolder
) -> None:
    client = start_app()
    client.patch("/api/settings", json={"default_model": MODEL})
    story_id = new_story(client)["id"]
    play(client, story_id, "Go.")
    start_app()
    library = Library(data)
    library.delete(story_id)
    library.copies.begin_removing(library.copies.trashed()[0])  # and then the app dies
    start_app()
    assert calls(data)[0][:3] == ("deleted", "", "")
    assert left_over(data) == []


def test_a_deletion_from_before_the_trash_is_finished_too(
    start_app: StartApp, paid: ScriptedClient, data: DataFolder
) -> None:
    client = start_app()
    client.patch("/api/settings", json={"default_model": MODEL})
    story_id = new_story(client)["id"]
    play(client, story_id, "Go.")
    start_app().__exit__(None, None, None)
    (data.stories / f"{story_id}.story").rename(data.stories / f"{story_id}.deleting")
    assert start_app().get("/api/trash").json() == []
    assert calls(data)[0][:3] == ("deleted", "", "")
    assert left_over(data) == []


def test_chats_from_checkpoint_1_still_open_and_play(
    data: DataFolder, start_app: StartApp, paid: ScriptedClient
) -> None:
    shutil.copytree(OLD, data.root)
    client = start_app()
    listed = {story["id"]: story for story in client.get("/api/stories").json()}
    assert {story["title"] for story in listed.values()} == {"The Drowned Bell", "The Last Lot"}
    assert all(story["problem"] is None for story in listed.values())

    settings = client.get("/api/settings").json()
    assert (settings["default_model"], settings["monthly_limit_usd"]) == (MODEL, 7)

    # This one's world is no longer here, and it still plays on.
    bell = client.get("/api/stories/the-drowned-bell").json()
    assert (bell["world"], bell["world_id"], bell["model"]) == ("The Drowned Bell", None, MODEL)
    assert len(bell["turns"]) == 4
    assert bell["cover"]["url"] is None
    assert bell["spent_usd"] > 0
    assert play(client, "the-drowned-bell", "I pull.")["type"] == "saved"
    assert "Saltmere" in paid.requests[-1].messages[0].content

    # And this one was left with a failed move.
    lot = client.get("/api/stories/the-last-lot").json()
    assert lot["world_id"] == "mystery"
    move_id = lot["open_move"]["id"]
    client.post(f"/api/stories/the-last-lot/moves/{move_id}/retry")
    client.get(f"/api/stories/the-last-lot/moves/{move_id}/stream")
    lot = client.patch("/api/stories/the-last-lot", json={"title": "Mine"}).json()
    assert (lot["title"], lot["open_move"], len(lot["turns"])) == ("Mine", None, 3)

    # Deleting them leaves no trace, not even in the free space of a database this old.
    for story_id in listed:
        assert client.delete(f"/api/stories/{story_id}").status_code == 204
    assert client.delete("/api/trash").status_code == 204
    start_app()
    assert left_over(data) == []
    left = data.app_db.read_bytes()
    for text in (b"I walk out along the causeway", b"Saltmere", b"I look at the case"):
        assert text in (OLD / "app.db").read_bytes()
        assert text not in left


def test_chats_from_checkpoint_1b_still_open_play_and_branch(
    data: DataFolder, start_app: StartApp, paid: ScriptedClient
) -> None:
    shutil.copytree(OLD.with_name("checkpoint-1b"), data.root)
    client = start_app()
    listed = client.get("/api/stories").json()
    assert {story["id"] for story in listed} == {"grass-and-paperwork", "the-last-lot"}
    assert all(story["problem"] is None for story in listed)

    url = "/api/stories/grass-and-paperwork"
    before = client.get(url).json()
    assert (before["model"], len(before["turns"]), before["undo"]) == (MODEL, 4, "turn")
    assert (before["settings"]["inner_voice"], before["choices"]) == ("light", [])
    assert client.get(f"{url}/asides").json() == []
    assert play(client, "grass-and-paperwork", "I knock.")["type"] == "saved"
    assert before["turns"][1]["reply"] in [m.content for m in paid.requests[-1].messages]

    def step(path: str, **body: Any) -> Any:
        head = client.get(url).json()["head"]
        answer = client.post(f"{url}/{path}", json={"expected_turn": head, **body})
        assert answer.status_code < 300, answer.text
        return answer.json()

    for _ in range(4):
        step("undo")
    assert [t["id"] for t in step("redo")["turns"]] == [t["id"] for t in before["turns"][:2]]
    for _ in range(3):
        step("redo")
    move = step(f"turns/{before['turns'][1]['id']}/again", text="Instead, I wait.")
    client.get(f"{url}/moves/{move['id']}/stream")
    branched = client.get(url).json()
    assert [t["input"] for t in branched["turns"][1:]] == ["Instead, I wait."]
    assert [b["turn_count"] for b in branched["branches"]] == [4, 1]

    # This one was left with a failed move, which can still be tried again.
    lot = client.get("/api/stories/the-last-lot").json()
    move_id = lot["open_move"]["id"]
    client.patch("/api/stories/the-last-lot", json={"model": MODEL})  # "[drop]" stops practice
    client.post(f"/api/stories/the-last-lot/moves/{move_id}/retry")
    client.get(f"/api/stories/the-last-lot/moves/{move_id}/stream")
    assert len(client.get("/api/stories/the-last-lot").json()["turns"]) == len(lot["turns"]) + 1


def test_chats_from_checkpoint_2_still_open_play_and_branch(
    data: DataFolder, start_app: StartApp, paid: ScriptedClient
) -> None:
    shutil.copytree(OLD.with_name("checkpoint-2"), data.root)
    client = start_app()
    listed = client.get("/api/stories").json()
    assert {story["id"] for story in listed} == {"the-undone-errand", "the-last-lot"}
    assert all(story["problem"] is None for story in listed)
    [draft] = [j for j in client.get("/api/settings").json()["jobs"] if j["id"] == "draft"]
    assert draft["model"] == "gemma-4-31b"

    url = "/api/stories/the-undone-errand"
    before = client.get(url).json()
    assert [t["input"] for t in before["turns"][-2:]] == ["I look at the crack.", "I stay."]
    assert before["turns"][-1]["note"] == "Warmer."
    assert (len(before["versions"]), len(before["branches"])) == (2, 2)
    assert all(turn["repairs"] == [] for turn in before["turns"])
    # Strict meant nothing from inside the character, so it still does.
    settings = before["settings"]
    assert settings["inner_voice"] == "off" and "player_control" not in settings
    assert settings["length"] == "shorter"
    assert set(settings["character"].values()) == {""}

    client.patch("/api/settings", json={"spoilers": True})
    old_plan = client.get(f"{url}/turns/{before['turns'][-1]['id']}/plan").json()
    assert old_plan["thread"] == ""

    def step(path: str, **body: Any) -> Any:
        head = client.get(url).json()["head"]
        answer = client.post(f"{url}/{path}", json={"expected_turn": head, **body})
        assert answer.status_code < 300, answer.text
        return answer.json()

    move = step("moves", text="I knock.")
    client.get(f"{url}/moves/{move['id']}/stream")
    after = client.get(url).json()
    assert [t["id"] for t in after["turns"][:-1]] == [t["id"] for t in before["turns"]]
    step("undo")
    client.post(f"{url}/branches/{before['branches'][1]['id']}/open")
    assert client.get(url).json()["turns"][-1]["input"] == "I go home."


def test_chats_from_checkpoint_2b_keep_what_the_player_chose(
    data: DataFolder, start_app: StartApp, paid: ScriptedClient
) -> None:
    """Its world asked how strong the hero is. That is now a line in the chat's own notes."""
    shutil.copytree(OLD.with_name("checkpoint-2b"), data.root)
    client = start_app()
    listed = client.get("/api/stories").json()
    assert {story["id"] for story in listed} == {"the-second-errand", "the-last-lot"}
    assert all(story["problem"] is None for story in listed)

    url = "/api/stories/the-second-errand"
    before = client.get(url).json()
    settings = before["settings"]
    assert (before["choices"], settings["choices"]) == ([], {})
    mine, converted = settings["guidance"].splitlines()
    assert mine == "More rain."
    assert "There are real equals" in converted
    assert settings["character"]["personality"] == "Easily flustered."
    assert (settings["character"]["name"], settings["length"]) == ("", "shorter")
    assert settings["inner_voice"] == "light"  # a setting of its own by then

    def step(path: str, method: str = "POST", **body: Any) -> Any:
        head = client.get(url).json()["head"]
        answer = client.request(method, f"{url}/{path}", json={"expected_turn": head, **body})
        assert answer.status_code < 300, answer.text
        return answer.json()

    move = step("moves", text="I knock.")
    client.get(f"{url}/moves/{move['id']}/stream")
    after = client.get(url).json()
    assert [t["id"] for t in after["turns"][:-1]] == [t["id"] for t in before["turns"]]
    assert converted in paid.requests[-1].messages[0].content

    # The suggestion that was still open holds settings that are gone. The rest of it still works.
    offer = next(one for one in client.get(f"{url}/asides").json() if one["changes"])
    assert {change["name"] for change in offer["changes"]} == {"Reply length"}
    assert step(f"asides/{offer['id']}", accept=True)["settings"]["length"] == "longer"
    assert step("undo")["settings"] == settings

    # The line can be taken out like any other, and doesn't come back.
    assert (
        step("settings", "PUT", settings={**settings, "guidance": mine})["settings"]["guidance"]
        == mine
    )
    client = start_app()
    assert client.get(url).json()["settings"]["guidance"] == mine
    assert step("undo")["settings"] == settings
    client.post(f"{url}/branches/{before['branches'][-1]['id']}/open")
    assert client.get(url).status_code == 200


def test_a_read_only_chat_can_be_deleted(start_app: StartApp, data: DataFolder) -> None:
    client = start_app()
    file = data.stories / "backup.story"
    file.write_bytes(b"nonsense" * 200)
    file.chmod(0o400)
    assert client.delete("/api/stories/backup").status_code == 204
    assert client.delete("/api/trash").status_code == 204
    assert left_over(data) == []


def test_a_leftover_file_never_stops_the_app(
    start_app: StartApp, data: DataFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = start_app()
    (data.stories / "stuck.story").write_bytes(b"nonsense")

    def refuse(self: Path, missing_ok: bool = False) -> None:
        raise PermissionError

    with monkeypatch.context() as patched:
        patched.setattr(Path, "unlink", refuse)
        assert client.delete("/api/stories/stuck").status_code == 204
        assert client.delete("/api/trash").status_code == 204
        client = start_app()
        assert client.get("/api/stories").json() == client.get("/api/trash").json() == []
    start_app()
    assert left_over(data) == []

"""Undo, redo, versions, branches, editing, continuing and settings, through the API."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from ..conftest import ScriptedClient, StartApp, new_story, play, stream

type Story = dict[str, Any]


class Chat:
    """One chat, driven the way the page drives it: every change names the step it saw."""

    def __init__(self, client: TestClient, world: str = "isekai", **start: Any) -> None:
        self.client = client
        made = client.post("/api/stories", json={"world_id": world, **start})
        assert made.status_code == 201, made.text
        self.url = f"/api/stories/{made.json()['id']}"
        self.id: str = made.json()["id"]

    @property
    def now(self) -> Story:
        return self.client.get(self.url).json()

    @property
    def replies(self) -> list[str]:
        return [turn["reply"] for turn in self.now["turns"][1:]]

    @property
    def moves(self) -> list[str]:
        return [turn["input"] for turn in self.now["turns"][1:]]

    def do(self, path: str, status: int = 200, **body: Any) -> Any:
        method = "PUT" if path == "settings" else "POST"
        body = {"expected_turn": self.now["head"], **body}
        answer = self.client.request(method, f"{self.url}/{path}", json=body)
        assert answer.status_code == status, answer.text
        return answer.json()

    def write(self, path: str, **body: Any) -> dict[str, Any]:
        """Ask for a reply, wait for it, and return the event that ended it."""
        return stream(self.client, self.id, self.do(path, 202, **body)["id"])[-1]

    def say(self, text: str) -> dict[str, Any]:
        return self.write("moves", text=text)


@pytest.fixture
def chat(client: TestClient) -> Chat:
    chat = Chat(client)
    for text in ("One.", "Two.", "Three."):
        chat.say(text)
    return chat


def test_undo_and_redo_go_one_step_at_a_time(chat: Chat) -> None:
    whole = chat.now
    assert (whole["undo"], whole["redo"]) == ("turn", None)
    for left in (["One.", "Two."], ["One."], []):
        assert [t["input"] for t in chat.do("undo")["turns"][1:]] == left
    assert chat.now["undo"] is None
    assert chat.do("undo", 409)["code"] == "nothing_there"
    for _ in range(3):
        chat.do("redo")
    assert chat.now == whole
    assert chat.do("redo", 409)["code"] == "nothing_there"


def test_what_was_undone_is_kept_when_the_story_goes_another_way(chat: Chat) -> None:
    chat.do("undo")
    chat.do("undo")
    chat.say("Elsewhere.")
    story = chat.now
    assert chat.moves == ["One.", "Elsewhere."]
    [current, kept] = story["branches"]
    assert (current["splits_after"], current["kept"]) == (None, False)
    assert (kept["name"], kept["kept"], kept["splits_after"]) == ("Two.", True, 1)
    chat.do(f"branches/{kept['id']}/open")
    assert chat.moves == ["One.", "Two.", "Three."]


def test_a_new_reply_is_a_version_until_the_story_moves_on(chat: Chat) -> None:
    before = chat.now
    turn = before["turns"][-1]["id"]
    chat.write(f"turns/{turn}/again")
    chat.write(f"turns/{chat.now['turns'][-1]['id']}/again", note="Quieter.")
    story = chat.now
    assert len(story["versions"]) == 3 and len(story["branches"]) == 1
    assert chat.moves == ["One.", "Two.", "Three."]
    assert story["turns"][-1]["note"] == "Quieter."
    assert story["turns"][-1]["reply"] != before["turns"][-1]["reply"]
    assert chat.do(f"turns/{turn}/choose")["turns"] == before["turns"]
    chat.say("Four.")
    assert chat.now["versions"] == [chat.now["turns"][-1]["id"]]
    assert chat.replies[2] == before["turns"][-1]["reply"]
    assert chat.do(f"turns/{story['turns'][-1]['id']}/choose", 409)["code"] == "nothing_there"


def test_editing_an_earlier_move_leaves_the_original_whole(chat: Chat) -> None:
    before = chat.now
    chat.write(f"turns/{before['turns'][1]['id']}/again", text="Uno.")
    story = chat.now
    assert chat.moves == ["Uno."]
    assert story["branch_id"] != before["branch_id"]
    [main, new] = story["branches"]
    assert (main["name"], main["turn_count"], main["splits_after"]) == ("Main", 3, 0)
    assert new["name"] == "Uno."
    chat.client.patch(f"{chat.url}/branches/{new['id']}", json={"name": "  In   Italian "})
    assert [b["name"] for b in chat.now["branches"]] == ["Main", "In Italian"]
    assert chat.do(f"branches/{main['id']}/open")["turns"] == before["turns"]


def test_a_failed_new_version_can_be_dropped_for_the_original(chat: Chat) -> None:
    before = chat.now
    ended = chat.write(f"turns/{before['turns'][-1]['id']}/again", text="Three. [drop]")
    assert ended["type"] == "stopped"
    assert ended["move"]["replaces"] == before["turns"][-1]["id"]
    assert chat.now["turns"] == before["turns"]
    assert chat.do("undo", 409)["code"] == "move_unfinished"
    chat.client.delete(f"{chat.url}/moves/{ended['move']['id']}")
    assert chat.now == before


def test_continue_needs_no_move(chat: Chat, paid: ScriptedClient) -> None:
    chat.client.patch(chat.url, json={"model": "deepseek-v4.1-flash"})
    assert chat.write("continue")["type"] == "saved"
    newest = chat.now["turns"][-1]
    assert (newest["kind"], newest["input"], newest["parts"]) == ("continue", "", [])
    assert "wants the story to go on" in paid.requests[-1].messages[-1].content


@pytest.mark.parametrize("path", ["undo", "redo", "continue", "moves", "settings"])
def test_a_page_that_is_behind_changes_nothing(chat: Chat, path: str) -> None:
    before = chat.now
    old = before["turns"][1]["id"]
    body: dict[str, Any] = {"text": "Late.", "settings": before["settings"]}
    assert chat.do(path, 409, expected_turn=old, **body)["code"] == "story_moved_on"
    assert chat.now == before


def test_moves_come_back_in_parts(client: TestClient) -> None:
    chat = Chat(client)
    chat.say('*nods* "Fine." (I\'m lying.) I go')
    turn = chat.now["turns"][-1]
    assert [part for part in turn["parts"] if part["text"].strip()] == [
        {"kind": "action", "text": "nods"},
        {"kind": "speech", "text": '"Fine."'},
        {"kind": "context", "text": "(I'm lying.)"},
        {"kind": "plain", "text": " I go"},
    ]
    assert not turn["unclosed"]
    chat.say('"Wait')
    assert chat.now["turns"][-1]["unclosed"]


# Settings


def test_a_world_suggests_settings_and_the_player_decides(
    client: TestClient, paid: ScriptedClient
) -> None:
    world = client.get("/api/worlds/isekai").json()
    settings = world["settings"]
    assert settings["genre"]["name"] == "Comedy" and settings["genre"]["meaning"]
    for one in ("hero", "isekai", "mystery", "river"):
        choices = client.get(f"/api/worlds/{one}").json()["choices"]
        assert "narrator" not in json.dumps(choices)
    settings["genre"] = {
        "name": "Teahouse gothic",
        "meaning": "Dread, served politely.",
        "type": "",
    }
    settings["tags"] = [{"name": "Slow burn", "meaning": "Mine.", "type": "pacing"}]
    settings["inner_voice"] = "off"
    chat = Chat(client, settings=settings)
    assert chat.now["settings"] == settings
    client.patch(chat.url, json={"model": "deepseek-v4.1-flash"})
    chat.say("I wait.")
    told = paid.requests[-1].messages[0].content
    assert (
        "Teahouse gothic" in told
        and "Dread, served politely." in told
        and "Slow burn (pacing). Mine." in told
    )
    assert "Isekai" not in told
    # What a player makes up is offered to their other chats.
    offered = client.get("/api/story-options").json()
    assert settings["genre"] in offered["genres"]


def test_changing_settings_is_a_step_that_undo_covers(client: TestClient) -> None:
    chat = Chat(client)
    chat.say("One.")
    before = chat.now
    settings: dict[str, Any] = {**before["settings"], "length": "shorter", "tags": []}
    changed = chat.do("settings", settings=settings)
    assert (changed["settings"], changed["undo"]) == (settings, "settings")
    assert changed["turns"] == before["turns"]
    assert chat.do("undo")["settings"] == before["settings"]
    assert chat.now["redo"] == "settings"
    assert chat.do("redo")["settings"] == settings
    # Writing a turn again uses the settings of now, not those of back then.
    chat.write(f"turns/{before['turns'][-1]['id']}/again")
    assert chat.now["settings"] == settings


@pytest.mark.parametrize(
    "wrong",
    [
        {"player_control": "expand"},  # removed
        {"inner_voice": "loud"},
        {"choices": {"strength": "equals"}},  # removed
        {"choices": {"weather": "rain"}},
        {"genre": {"name": "x" * 41}},
        {"surprise": True},
    ],
)
def test_settings_that_dont_exist_are_refused(client: TestClient, wrong: dict[str, Any]) -> None:
    chat = Chat(client)
    settings = {**chat.now["settings"], **wrong}
    assert chat.do("settings", 422, settings=settings)["code"] == "bad_request"
    body = {"world_id": "isekai", "settings": settings}
    before = len(client.get("/api/stories").json())
    assert client.post("/api/stories", json=body).status_code == 422
    assert len(client.get("/api/stories").json()) == before


def test_everything_survives_a_restart(start_app: StartApp) -> None:
    chat = Chat(start_app())
    for text in ("One.", "Two."):
        chat.say(text)
    chat.write(f"turns/{chat.now['turns'][1]['id']}/again", text="Uno.")
    chat.do("settings", settings={**chat.now["settings"], "guidance": "More rain."})
    chat.do("undo")
    before = chat.now
    chat.client = start_app()
    assert chat.now == before
    assert chat.do("redo")["settings"]["guidance"] == "More rain."


def test_the_older_way_of_naming_the_last_turn_still_works(client: TestClient) -> None:
    story = new_story(client)
    assert play(client, story["id"], "Hello.")["type"] == "saved"

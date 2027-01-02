"""The player's own characters, the ones a world offers, and the copy that a story keeps."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from ..conftest import ScriptedClient, StartApp
from .test_controls import Chat

PAID = "deepseek-v4.1-flash"
ADA = {"name": "Ada Quill", "about": "ZQ1 a clockmaker, 41."}


def add(client: TestClient, status: int = 201, **body: Any) -> Any:
    answer = client.post("/api/personas", json=body)
    assert answer.status_code == status, answer.text
    return answer.json()


def test_characters_are_kept_changed_and_deleted(start_app: StartApp) -> None:
    client = start_app()
    assert client.get("/api/personas").json() == []
    [ada] = add(client, character=ADA)
    assert (ada["character"]["name"], ada["default"]) == ("Ada Quill", False)
    assert len(add(client, character={"name": "Ben"})) == 2
    client = start_app()
    url = f"/api/personas/{ada['id']}"
    changed = client.put(url, json={"character": {**ADA, "goals": "Rest."}, "default": True})
    assert changed.json()[0]["character"]["goals"] == "Rest."
    assert [one["default"] for one in changed.json()] == [True, False]
    [ben] = client.delete(url).json()
    assert (ben["character"]["name"], ben["default"]) == ("Ben", False)
    assert client.put(url, json={"character": ADA}).json()["code"] == "persona_not_found"


@pytest.mark.parametrize("wrong", [{}, {"name": " "}, {"name": "Ada", "level": 9}])
def test_a_character_needs_a_name_and_nothing_unknown(
    client: TestClient, wrong: dict[str, Any]
) -> None:
    assert add(client, 422, character=wrong)["code"] == "bad_request"


def test_a_story_has_a_copy_of_its_own(client: TestClient, paid: ScriptedClient) -> None:
    [ada] = add(client, character=ADA, default=True)
    # The usual character starts new stories, in any world.
    assert client.get("/api/worlds/mystery").json()["settings"]["character"] == ada["character"]
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    assert chat.now["settings"]["character"] == ada["character"]
    # Changing the copy leaves the original alone.
    mine = {**chat.now["settings"], "character": {**ada["character"], "about": "ZQ2 a duchess."}}
    chat.do("settings", settings=mine)
    assert client.get("/api/personas").json() == [ada]
    # Changing or deleting the original leaves the copy alone.
    client.put(f"/api/personas/{ada['id']}", json={"character": {**ADA, "about": "ZQ3."}})
    client.delete(f"/api/personas/{ada['id']}")
    chat.say("I bow.")
    system, last = paid.requests[-1].messages[0].content, paid.requests[-1].messages[-1].content
    assert "ZQ2 a duchess." in system and "ZQ1" not in system and "ZQ3" not in system
    assert '"You" are Ada Quill.' in last


@pytest.mark.parametrize("world", ["hero", "isekai", "mystery", "river"])
def test_worlds_offer_characters_and_suggest_the_first(client: TestClient, world: str) -> None:
    found = client.get(f"/api/worlds/{world}").json()
    assert len(found["protagonists"]) >= 2
    assert all(one["name"] and one["about"] for one in found["protagonists"])
    assert found["settings"]["character"] == found["protagonists"][0]
    assert Chat(client, world).now["settings"]["character"] == found["protagonists"][0]


def test_the_narrator_is_told_when_the_character_is_unknown(
    client: TestClient, paid: ScriptedClient
) -> None:
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    nobody = dict.fromkeys(chat.now["settings"]["character"], "")
    chat.do("settings", settings={**chat.now["settings"], "character": nobody})
    chat.say("I bow.")
    assert "hasn't described their character" in paid.requests[-1].messages[0].content


def test_the_authors_notes_start_it_and_the_players_count_for_more(
    client: TestClient, paid: ScriptedClient
) -> None:
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    authors = chat.now["settings"]["guidance"]
    assert authors
    chat.do("settings", settings={**chat.now["settings"], "guidance": f"{authors}\nZQ4 no rain."})
    chat.say("I bow.")
    told = paid.requests[-1].messages[0].content
    assert told.index(authors.splitlines()[0]) < told.index("What the player asked for")
    assert told.index("What the player asked for") < told.index("ZQ4 no rain.")
    # A line of the author's that the player takes out is gone.
    chat.do("settings", settings={**chat.now["settings"], "guidance": "ZQ4 no rain."})
    chat.say("I bow.")
    assert authors.splitlines()[0] not in paid.requests[-1].messages[0].content

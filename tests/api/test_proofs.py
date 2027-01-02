"""The checks that features.json promises for the story's memory, each as it is worded there."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.models.adapter import ModelRequest

from ..conftest import ScriptedClient
from .test_controls import Chat

PAID = "deepseek-v4.1-flash"


@pytest.fixture
def chat(client: TestClient, paid: ScriptedClient, monkeypatch: pytest.MonkeyPatch) -> Chat:
    """Every reply shows one new fact: what its move said."""
    original = paid.stream

    async def learning(request: ModelRequest) -> Any:
        if request.job == "record":
            asked = request.messages[-1].content
            lines = [line for line in asked.splitlines() if "I write " in line]
            number, _, text = lines[-1].partition("] ")
            fact = {"text": f"It says: {text}", "from": int(number.strip("["))}
            paid.answers["record"] = json.dumps({"facts": [fact]})
        async for item in original(request):
            yield item

    monkeypatch.setattr(paid, "stream", learning)
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    return chat


def learned(chat: Chat) -> list[str]:
    """What was recorded since the start, in order."""
    found = chat.client.get(f"{chat.url}/memory").json()
    every = [*found["facts"], *(fact for card in found["cards"] for fact in card["facts"])]
    mine = [(one["turn"], one["text"]) for one in every if one["text"].startswith("It says: ")]
    return [text.removeprefix("It says: I write ") for _, text in sorted(mine)]


def test_branches_stay_separate(chat: Chat) -> None:
    for n in range(1, 21):
        chat.say(f"I write {n}.")
    first = chat.now["branch_id"]
    tenth = chat.now["turns"][10]["id"]
    chat.write(f"turns/{tenth}/again", text="I write other 10.")
    for n in range(11, 14):
        chat.say(f"I write other {n}.")
    start = [f"{n}." for n in range(1, 10)]
    assert learned(chat) == start + [f"other {n}." for n in range(10, 14)]
    chat.client.post(f"{chat.url}/branches/{first}/open")
    assert learned(chat) == [f"{n}." for n in range(1, 21)]


def test_undo_is_complete(chat: Chat) -> None:
    seen: list[Any] = []
    for n in range(1, 9):
        seen.append(chat.client.get(f"{chat.url}/memory").json())
        chat.say(f"I write {n}.")
    for _ in range(5):
        chat.do("undo")
    assert chat.client.get(f"{chat.url}/memory").json() == seen[3]
    assert learned(chat) == ["1.", "2.", "3."]


def test_rejected_replies_leave_nothing_behind(chat: Chat) -> None:
    chat.say("I write 1.")
    once = chat.client.get(f"{chat.url}/memory").json()
    for _ in range(3):
        chat.write(f"turns/{chat.now['turns'][-1]['id']}/again")
    after = chat.client.get(f"{chat.url}/memory").json()
    assert len(chat.now["versions"]) == 4
    assert learned(chat) == ["1."]
    for one in (once, after):  # the same, but for the number of the version
        for fact in (*one["facts"], *(f for card in one["cards"] for f in card["facts"])):
            fact.pop("turn_id")
    assert once == after


def test_new_is_not_wrong(chat: Chat, paid: ScriptedClient) -> None:
    """Only a fact that is pointed at, and surely ruled out, warns. Everything new just counts."""
    assert chat.say("I write with my left hand, as my aunt Ida taught me.")["type"] == "saved"
    [told] = learned(chat)
    assert "aunt Ida" in told
    for found in ([], [{"from": 1, "fact": 1, "sure": False}], [{"from": 1, "fact": None}]):
        paid.answers["clash"] = json.dumps({"clashes": found})
        assert chat.say("I write with Ida's pen.")["type"] == "saved"
    paid.answers["clash"] = json.dumps({"clashes": [{"from": 1, "fact": 1, "sure": True}]})
    paid.answers["confirm"] = json.dumps({"decisions": [{"report": 1, "verdict": "clash"}]})
    assert chat.say("I write with my right hand.")["move"]["problem"]["code"] == "clash"


@pytest.mark.parametrize("world", ["hero", "isekai", "mystery", "river"])
def test_any_genre_works(client: TestClient, paid: ScriptedClient, world: str) -> None:
    """All worlds run on the same engine, which tests/rules keeps free of words of any genre."""
    chat = Chat(client, world)
    client.patch(chat.url, json={"model": PAID})
    assert chat.say("I look around.")["type"] == "saved"
    memory = client.get(f"{chat.url}/memory").json()
    assert memory["facts"] or memory["cards"]
    assert memory["unrecorded"] == 0
    assert {request.job for request in paid.memory} >= {"record", "clash", "facts"}

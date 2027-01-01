"""The scene plan before a reply and the check after it."""

import asyncio
import json
import threading
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.models.adapter import ModelRequest

from ..conftest import ScriptedClient, plan_replies
from .test_controls import Chat

PAID = "deepseek-v4.1-flash"
PLAN = {
    "open": ["ZQ1 the crack"],
    "thread": "ZQ2 the card",
    "changes": ["ZQ3 she lets go", "ZQ4 it falls"],
    "people": [{"name": "Brisa", "wants": "ZQ5 a signature"}],
    "explain": ["ZQ6 what the card is for"],
    "new": "",
}


@pytest.fixture
def chat(client: TestClient, paid: ScriptedClient) -> Chat:
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    plan_replies(client, PAID, "glm-5.3")
    paid.plan = json.dumps(PLAN)
    return chat


def last(request: ModelRequest) -> str:
    return request.messages[-1].content


def test_the_plan_reaches_the_narrator_and_the_next_plan(chat: Chat, paid: ScriptedClient) -> None:
    chat.say("I take the card.")
    told = last(paid.requests[-1])
    assert told.startswith("I take the card.")
    assert all(f"ZQ{number}" in told for number in (2, 3, 4, 5, 6))
    chat.say("I leave.")
    # The narrator gets this turn's plan only, and the planner the matters left open.
    assert all("ZQ" not in m.content for m in paid.requests[-1].messages[:-1])
    plans = [request for request in paid.behind if request.job == "plan"]
    assert "ZQ1" not in last(plans[0])
    assert "ZQ1 the crack" in last(plans[1])
    # Undo brings back what was open before.
    paid.plan = json.dumps({**PLAN, "open": ["ZQ7 the door"]})
    chat.say("I knock.")
    chat.do("undo")
    chat.say("I wait.")
    planned = last([request for request in paid.behind if request.job == "plan"][-1])
    assert "ZQ1" in planned and "ZQ7" not in planned


def test_the_plan_shows_only_with_spoilers_on(chat: Chat, paid: ScriptedClient) -> None:
    chat.say("I take the card.")
    turn = chat.now["turns"][-1]["id"]
    url = f"{chat.url}/turns/{turn}/plan"
    assert chat.client.get(url).json()["code"] == "spoilers_off"
    assert "ZQ" not in json.dumps(chat.now)
    assert chat.client.get("/api/settings").json()["spoilers"] is False
    assert chat.client.patch("/api/settings", json={"spoilers": True}).json()["spoilers"] is True
    assert chat.client.get(url).json() == PLAN
    assert chat.client.get(f"{chat.url}/turns/999/plan").status_code == 409


def test_each_model_can_go_without_either(chat: Chat, paid: ScriptedClient) -> None:
    def helped(answer: Any) -> tuple[bool, bool]:
        [model] = [one for one in answer.json()["models"] if one["id"] == PAID]
        return model["plan"], model["check"]

    client = chat.client
    assert helped(client.get("/api/settings")) == (True, True)
    off = client.patch("/api/settings", json={"helpers": {PAID: {"plan": False}}})
    assert helped(off) == (False, True)
    chat.say("Go.")
    assert [request.job for request in paid.behind] == ["check"]
    assert "ZQ" not in last(paid.requests[-1])
    client.patch("/api/settings", json={"helpers": {PAID: {"plan": True, "check": False}}})
    chat.say("Go.")
    assert [request.job for request in paid.behind] == ["check", "plan"]
    client.patch(chat.url, json={"model": "gemma-4-31b"})  # this one has what its file says
    chat.say("Go.")
    assert [request.job for request in paid.behind][2:] == ["check"]
    assert client.patch("/api/settings", json={"helpers": {"none": {}}}).status_code == 422


def test_a_slow_model_gets_a_quicker_one_to_plan_and_check(
    chat: Chat, paid: ScriptedClient
) -> None:
    chat.client.patch(chat.url, json={"model": "glm-5.3"})
    chat.say("Go.")
    assert paid.requests[-1].profile.id == "glm-5.3"
    assert {request.profile.id for request in paid.behind} == {PAID}
    chat.client.patch("/api/settings", json={"job_models": {"plan": "gemma-4-31b"}})
    chat.say("Go.")
    assert paid.behind[-2].profile.id == "gemma-4-31b"


@pytest.mark.parametrize("answer", ["Sure, here is a plan!", "[[declined]]", '{"open": 3}'])
def test_the_story_goes_on_when_a_helper_fails(
    chat: Chat, paid: ScriptedClient, answer: str
) -> None:
    paid.plan = paid.check = answer
    paid.say("The bell rings twice, and then the street is quiet.")
    assert chat.say("I listen.")["type"] == "saved"
    assert chat.replies == ["The bell rings twice, and then the street is quiet."]


def test_a_line_that_speaks_for_the_player_is_repaired_before_it_is_saved(
    chat: Chat, paid: ScriptedClient
) -> None:
    taken, instead = "You decide to trust her.", "She waits for an answer."
    paid.say(f"She slides the card across the counter. {taken}\n\n", '"Fine," you say.')
    paid.check = json.dumps({"problems": [{"quote": taken, "instead": instead}]})
    saved = chat.say("I look at the card.")["turn"]
    assert saved["reply"] == f"She slides the card across the counter. {instead}"
    assert saved["repairs"] == [
        {"before": taken, "after": instead},
        {"before": '"Fine," you say.', "after": ""},
    ]
    asked = paid.behind[-1].messages
    assert "I look at the card." in asked[0].content
    assert 'says such a thing:\n- "Fine," you say.' in asked[0].content
    # The narrator never sees the line it shouldn't have written.
    paid.check = json.dumps({"problems": []})
    chat.say("I wait.")
    assert taken not in "".join(m.content for m in paid.requests[-1].messages)


def test_stopping_during_the_check_keeps_the_finished_reply(
    chat: Chat, paid: ScriptedClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The words are all there by then, so nothing is thrown away."""
    stream, checking = paid.stream, threading.Event()

    async def stuck(request: ModelRequest) -> Any:
        if request.job == "check":
            checking.set()
            await asyncio.sleep(60)
        async for item in stream(request):
            yield item

    monkeypatch.setattr(paid, "stream", stuck)
    paid.say("The bell rings twice.")
    move = chat.do("moves", 202, text="I listen.")
    assert checking.wait(10)
    chat.client.post(f"{chat.url}/moves/{move['id']}/stop")
    assert chat.replies == ["The bell rings twice."]
    assert chat.now["open_move"] is None


def test_the_character_reaches_the_narrator_and_the_plan(chat: Chat, paid: ScriptedClient) -> None:
    settings = chat.now["settings"]
    who = dict.fromkeys(settings["character"], "")
    who |= {"name": "ZQ0 Ada", "personality": "ZQ8 timid", "speech": "ZQ9 mumbles"}
    chat.do("settings", settings={**settings, "character": who, "inner_voice": "rich"})
    chat.say("I nod.")
    for request in (paid.requests[-1], paid.behind[0]):
        assert "ZQ8 timid" in request.messages[0].content
        assert "Background:" not in request.messages[0].content
    assert "pass through the player's character" in paid.requests[-1].messages[0].content
    assert "This move is brief" in last(paid.requests[-1])
    assert '"You" are ZQ0 Ada.' in last(paid.requests[-1])
    assert chat.do("undo")  # the turn
    assert chat.do("undo")["settings"]["character"] == settings["character"]

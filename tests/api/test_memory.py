"""The story's memory as a player meets it: warnings, repairs, the panel, cards and corrections."""

import asyncio
import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.models.adapter import ModelError, ModelRequest
from engine.paths import DataFolder

from ..conftest import ScriptedClient, StartApp
from .test_controls import Chat

PAID = "deepseek-v4.1-flash"
FIXTURES = Path(__file__).parent.parent / "fixtures"
RUTH: dict[str, Any] = {
    "scene": {"place": "", "present": ["Ruth"]},
    "new": [{"name": "Ruth", "kind": "person", "from": 2}],
    "facts": [{"text": "Ruth's shop is closed for good.", "about": ["Ruth"], "from": 2}],
}


def learn(paid: ScriptedClient, **found: Any) -> None:
    paid.answers["record"] = json.dumps(found)


@pytest.fixture
def chat(client: TestClient, paid: ScriptedClient) -> Chat:
    """One turn in, with Ruth and one fact about her recorded."""
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    learn(paid, **{key: [{**one, "from": 99} for one in RUTH[key]] for key in ("new", "facts")})
    opening = chat.now["turns"][0]["reply"]
    paid.say("Ruth locks up.")
    record = paid.stream

    async def numbered(request: ModelRequest) -> Any:
        """Point at the sentence, whose number depends on how long the opening is."""
        if request.job == "record" and "] Ruth locks up." in request.messages[-1].content:
            before = request.messages[-1].content.partition("] Ruth locks up.")[0]
            at = int(before.rpartition("[")[2])
            paid.answers["record"] = json.dumps(
                {
                    "scene": RUTH["scene"],
                    "new": [{**RUTH["new"][0], "from": at}],
                    "facts": [{**RUTH["facts"][0], "from": at}],
                }
            )
        async for item in record(request):
            yield item

    paid.stream = numbered  # pyright: ignore[reportAttributeAccessIssue]
    chat.say("I look around.")
    paid.stream = record  # pyright: ignore[reportAttributeAccessIssue]
    paid.answers.clear()
    paid.memory.clear()
    assert opening
    return chat


def memory(chat: Chat) -> Any:
    return chat.client.get(f"{chat.url}/memory").json()


def facts(chat: Chat) -> list[str]:
    found = memory(chat)
    every = [*found["facts"], *(one for card in found["cards"] for one in card["facts"])]
    return [one["text"] for one in every]


def clash(paid: ScriptedClient, fact: str, second_look: str = "clash") -> None:
    """Answer that the first sentence of the move clashes with this fact, by its number."""
    decided = {"decisions": [{"report": 1, "verdict": second_look}]}
    paid.answers["confirm"] = json.dumps(decided)
    original = paid.stream

    async def answering(request: ModelRequest) -> Any:
        if request.job == "clash":
            listed = request.messages[-1].content.partition(f"] {fact}")
            number = int(listed[0].rpartition("[")[2]) if listed[1] else 0
            found = {"from": 1, "fact": number, "sure": True}
            paid.answers["clash"] = json.dumps({"clashes": [found]})
        async for item in original(request):
            yield item

    paid.stream = answering  # pyright: ignore[reportAttributeAccessIssue]


CLOSED = "Ruth's shop is closed for good."


def test_a_turn_is_recorded_and_undo_takes_it_back(chat: Chat) -> None:
    assert CLOSED in facts(chat)
    [ruth] = [one for one in memory(chat)["cards"] if one["name"] == "Ruth"]
    assert (ruth["here"], ruth["first_met"], ruth["last_met"]) == (True, 1, 1)
    assert ruth["facts"][0]["words"] == "Ruth locks up."
    assert {"name": "Ruth", "card": ruth["id"]} in chat.now["names"]
    chat.do("undo")
    assert CLOSED not in facts(chat)
    assert "Ruth" not in json.dumps(chat.now["names"])
    chat.do("redo")
    assert CLOSED in facts(chat)


def test_a_clash_warns_before_a_word_is_shown_and_can_be_sent_anyway(
    chat: Chat, paid: ScriptedClient
) -> None:
    clash(paid, CLOSED)
    before = chat.now
    ended = chat.say("I buy bread in Ruth's shop.")
    assert ended["type"] == "stopped"
    move = ended["move"]
    assert move["problem"]["code"] == "clash"
    assert move["partial"] == ""
    assert move["clashes"] == [{"move": "I buy bread in Ruth's shop.", "fact": CLOSED}]
    assert not move["asks_how"]
    assert chat.now["turns"] == before["turns"]

    response = chat.client.post(f"{chat.url}/moves/{move['id']}/anyway", json={"how": "Reopened."})
    assert response.status_code == 202
    chat.client.get(f"{chat.url}/moves/{move['id']}/stream")
    assert chat.now["open_move"] is None
    sent = paid.requests[-1].messages[-1].content
    assert "Reopened." in sent
    assert CLOSED in sent
    assert CLOSED not in facts(chat)  # the player has the last word
    chat.do("undo")
    assert CLOSED in facts(chat)


@pytest.mark.parametrize("verdict", ["fine", "unsure"])
def test_nobody_is_stopped_unless_a_second_look_agrees(
    chat: Chat, paid: ScriptedClient, verdict: str
) -> None:
    clash(paid, CLOSED, second_look=verdict)
    assert chat.say("I try the door of Ruth's shop.")["type"] == "saved"


@pytest.mark.parametrize(("rules", "warns"), [("loose", False), ("firm", True), ("hard", True)])
def test_world_rules_decide_whether_it_warns(
    chat: Chat, paid: ScriptedClient, rules: str, warns: bool
) -> None:
    chat.do("settings", settings={**chat.now["settings"], "world_rules": rules})
    clash(paid, CLOSED)
    ended = chat.say("I buy bread in Ruth's shop.")
    assert (ended["type"] == "stopped") is warns
    if warns:
        assert ended["move"]["asks_how"] is (rules == "hard")


def test_a_warned_move_can_be_taken_back(chat: Chat, paid: ScriptedClient) -> None:
    clash(paid, CLOSED)
    move = chat.say("I buy bread in Ruth's shop.")["move"]
    assert chat.client.delete(f"{chat.url}/moves/{move['id']}").status_code == 204
    assert chat.now["open_move"] is None
    paid.answers.clear()


def test_what_the_character_doesnt_know_never_warns_and_never_reaches_the_page(
    client: TestClient, paid: ScriptedClient
) -> None:
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    client.patch("/api/settings", json={"spoilers": True})
    unknown = [one["text"] for one in client.get(f"{chat.url}/memory/unknown").json()]
    assert unknown  # so the checks below mean something
    chat.say("I look around.")
    asked = [one for one in paid.memory if one.job in ("clash", "record")]
    assert asked
    for request in asked:
        assert not any(text in request.messages[-1].content for text in unknown)
    client.patch("/api/settings", json={"spoilers": False})
    refused = client.get(f"{chat.url}/memory/unknown")
    assert (refused.status_code, refused.json()["code"]) == (403, "spoilers_off")
    shown = json.dumps([memory(chat), chat.now], ensure_ascii=False)
    assert not any(text in shown for text in unknown)


def test_a_sure_mistake_in_a_reply_is_put_right_and_shown_without_a_reason(
    chat: Chat, paid: ScriptedClient
) -> None:
    wrong, right = "Ruth's shop is full of customers.", "Ruth's shop is dark and empty."
    original = paid.stream

    async def answering(request: ModelRequest) -> Any:
        asked = request.messages[-1].content
        if request.job == "facts":
            fact = int(asked.partition(f"] {CLOSED}")[0].rpartition("[")[2])
            at = int(asked.partition(f"] {wrong}")[0].rpartition("[")[2])
            found = {"from": at, "fact": fact, "kind": "contradicts", "sure": True}
            paid.answers["facts"] = json.dumps({"problems": [found]})
        if request.job == "settle":
            decided = {"report": 1, "verdict": "clash", "instead": right}
            paid.answers["settle"] = json.dumps({"decisions": [decided]})
        async for item in original(request):
            yield item

    paid.stream = answering  # pyright: ignore[reportAttributeAccessIssue]
    paid.say(f"The street is quiet today. {wrong} A dog barks somewhere.")
    chat.say("I walk down the street.")
    turn = chat.now["turns"][-1]
    assert turn["reply"] == f"The street is quiet today. {right} A dog barks somewhere."
    assert turn["repairs"] == [{"before": wrong, "after": right}]


def test_checks_that_fail_cost_nothing_but_the_record(
    chat: Chat, paid: ScriptedClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = paid.stream

    async def failing(request: ModelRequest) -> Any:
        if request.job in ("record", "clash", "facts"):
            raise ModelError("host_failed")
        async for item in original(request):
            yield item

    monkeypatch.setattr(paid, "stream", failing)
    paid.say("The wind turns.")
    assert chat.say("I wait.")["type"] == "saved"
    assert chat.now["turns"][-1]["reply"] == "The wind turns."
    assert chat.now["unrecorded"] == 1
    head = chat.now["head"]
    body = {"expected_turn": head}
    refused = chat.client.post(f"{chat.url}/memory/record", json=body)
    assert refused.status_code >= 400
    assert chat.now["head"] == head

    monkeypatch.setattr(paid, "stream", original)
    learn(paid, facts=[{"text": "The wind comes from the sea.", "from": 2}])
    assert memory(chat)["record_cost_usd"] > 0  # said before it runs
    after = chat.client.post(f"{chat.url}/memory/record", json=body)
    assert after.status_code == 200, after.text
    assert after.json()["unrecorded"] == 0
    assert "The wind comes from the sea." in facts(chat)
    chat.do("undo")
    assert chat.now["unrecorded"] == 1


def test_the_page_hears_when_the_words_are_done(
    chat: Chat, paid: ScriptedClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = paid.stream

    async def slow(request: ModelRequest) -> Any:
        if request.job == "record":
            await asyncio.sleep(0.5)
        async for item in original(request):
            yield item

    monkeypatch.setattr(paid, "stream", slow)
    move = chat.do("moves", 202, text="I wait.")
    events = chat.client.get(f"{chat.url}/moves/{move['id']}/stream").text
    kinds = [
        json.loads(one.removeprefix("data: "))["type"]
        for one in events.split("\n\n")
        if one.startswith("data: ")
    ]
    assert kinds[-2:] == ["written", "saved"]


def test_the_record_is_corrected_in_the_chat_beside_the_story(
    chat: Chat, paid: ScriptedClient
) -> None:
    original = paid.stream

    async def answering(request: ModelRequest) -> Any:
        if request.job == "aside":
            asked = "\n".join(m.content for m in request.messages)
            number = int(asked.partition(f"] {CLOSED}")[0].rpartition("[")[2])
            fix = {"do": "change", "fact": number, "text": "Ruth's shop opens on Mondays."}
            paid.say(json.dumps({"reply": "Shall I?", "change": {"memory": [fix]}}))
        async for item in original(request):
            yield item

    paid.stream = answering  # pyright: ignore[reportAttributeAccessIssue]
    asked = chat.client.post(f"{chat.url}/asides", json={"text": "Her shop opens on Mondays."})
    assert asked.status_code == 200, asked.text
    offer = chat.client.get(f"{chat.url}/asides").json()[-1]
    assert [(one["before"], one["after"]) for one in offer["changes"]] == [
        (CLOSED, "Ruth's shop opens on Mondays.")
    ]
    assert CLOSED in facts(chat)  # nothing changes before the player agrees
    chat.do(f"asides/{offer['id']}", accept=True)
    assert "Ruth's shop opens on Mondays." in facts(chat)
    assert CLOSED not in facts(chat)
    chat.do("undo")
    assert CLOSED in facts(chat)


def test_each_branch_and_version_has_its_own_record(chat: Chat, paid: ScriptedClient) -> None:
    first = chat.now["turns"][-1]["id"]
    learn(paid, facts=[{"text": "The bridge is down.", "from": 2}])
    chat.say("I go to the bridge.")
    assert "The bridge is down." in facts(chat)
    learn(paid, facts=[{"text": "The bridge is fine.", "from": 2}])
    chat.write(f"turns/{chat.now['turns'][-1]['id']}/again")
    assert "The bridge is fine." in facts(chat)
    assert "The bridge is down." not in facts(chat)
    chat.do("undo")
    learn(paid, facts=[{"text": "The mill burned.", "from": 2}])
    chat.say("I go to the mill.")
    found = facts(chat)
    assert "The mill burned." in found
    assert "The bridge is fine." not in found
    assert chat.now["turns"][-2]["id"] == first


def test_the_final_chats_of_checkpoint_2b_open_and_can_be_recorded(
    data: DataFolder, start_app: StartApp, paid: ScriptedClient
) -> None:
    shutil.copytree(FIXTURES / "checkpoint-2b-final", data.root)
    client = start_app()
    listed = client.get("/api/stories").json()
    assert {one["id"] for one in listed} == {"the-kept-errand", "the-last-lot"}
    assert all(one["problem"] is None for one in listed)
    url = "/api/stories/the-kept-errand"
    before = client.get(url).json()
    assert before["unrecorded"] == len(before["turns"])
    estimate = client.get(f"{url}/memory").json()
    assert estimate["unrecorded"] == before["unrecorded"]
    learn(paid, facts=[{"text": "The errand is real.", "from": 1}])
    client.patch(url, json={"model": PAID})
    body = {"expected_turn": client.get(url).json()["head"]}
    done = client.post(f"{url}/memory/record", json=body)
    assert done.status_code == 200, done.text
    after = done.json()
    assert after["unrecorded"] == 0
    assert [one["reply"] for one in after["turns"]] == [one["reply"] for one in before["turns"]]
    [failed] = [one for one in listed if one["id"] == "the-last-lot"]
    assert client.get(f"/api/stories/{failed['id']}").json()["open_move"]["problem"]

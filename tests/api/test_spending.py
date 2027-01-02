"""Goal 1 check: runs stop at the configured cost limit."""

import json
import sqlite3
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.models import gateway
from engine.models.adapter import Delta, ModelError
from engine.models.profiles import PROFILES
from engine.paths import DataFolder

from ..conftest import ScriptedClient, StartApp, new_story, plan_replies, play

MODEL = "deepseek-v4.1-flash"


def rows(data: DataFolder, sql: str) -> list[Any]:
    db = sqlite3.connect(data.app_db)
    try:
        return db.execute(sql).fetchall()
    finally:
        db.close()


def set_up(client: TestClient, limit: float) -> str:
    client.patch("/api/settings", json={"default_model": MODEL, "monthly_limit_usd": limit})
    plan_replies(client, MODEL)
    return new_story(client)["id"]


def test_play_stops_before_the_limit_is_passed(client: TestClient, paid: ScriptedClient) -> None:
    story_id = set_up(client, 0.10)
    paid.say("On it goes.", cost=0.02)
    ended: dict[str, Any] = {}
    for turn in range(20):
        ended = play(client, story_id, f"Turn {turn}.")
        if ended["type"] == "stopped":
            break
    assert ended["move"]["problem"]["code"] == "spending_limit"
    settings = client.get("/api/settings").json()
    assert 0 < settings["spent_usd"] <= 0.10
    # The refused call never reached the model.
    assert len(paid.requests) == round(settings["spent_usd"] / 0.02)


def test_a_zero_limit_makes_no_paid_calls_but_practice_still_works(
    client: TestClient, paid: ScriptedClient
) -> None:
    story_id = set_up(client, 0)
    ended = play(client, story_id, "Go.")
    assert ended["move"]["problem"]["code"] == "spending_limit"
    assert paid.requests == paid.behind == []
    client.patch(f"/api/stories/{story_id}", json={"model": "practice"})
    client.post(f"/api/stories/{story_id}/moves/{ended['move']['id']}/retry")
    client.get(f"/api/stories/{story_id}/moves/{ended['move']['id']}/stream")
    assert len(client.get(f"/api/stories/{story_id}").json()["turns"]) == 2


def test_raising_the_limit_lets_the_same_move_continue(client: TestClient) -> None:
    story_id = set_up(client, 0)
    move_id = play(client, story_id, "Go.")["move"]["id"]
    client.patch("/api/settings", json={"monthly_limit_usd": 1})
    client.post(f"/api/stories/{story_id}/moves/{move_id}/retry")
    client.get(f"/api/stories/{story_id}/moves/{move_id}/stream")
    assert client.get(f"/api/stories/{story_id}").json()["open_move"] is None


@pytest.mark.parametrize(
    ("script", "status", "counted"),
    [
        ([Delta("The "), ModelError("host_failed")], "failed", True),
        ([ModelError("key_rejected", billed=False)], "failed", False),
    ],
)
def test_a_call_without_a_known_cost_counts_at_its_worst_case(
    client: TestClient,
    paid: ScriptedClient,
    data: DataFolder,
    script: list[Any],
    status: str,
    counted: bool,
) -> None:
    story_id = set_up(client, 5)
    paid.script = script
    play(client, story_id, "Go.")
    [(saved_status, cost)] = rows(data, "SELECT status, cost_usd FROM calls WHERE job = 'narrator'")
    assert saved_status == status
    assert (cost > 0) is counted


def test_the_worst_case_is_on_the_books_before_the_model_is_called(
    client: TestClient, paid: ScriptedClient, data: DataFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    story_id = set_up(client, 5)
    seen: list[tuple[Any, Any]] = []
    original = paid.stream

    def spy(request: Any) -> Any:
        newest = "SELECT status, cost_usd, cost_is_estimate FROM calls ORDER BY id DESC LIMIT 1"
        [row] = rows(data, newest)
        seen.append((request, row))
        return original(request)

    monkeypatch.setattr(paid, "stream", spy)
    play(client, story_id, "Go.")
    asked = [*paid.behind, *paid.requests, *paid.memory]
    assert len(seen) == len(asked) == 6
    for request, (status, reserved, estimate) in seen:
        assert (status, estimate) == ("started", 1)
        assert reserved == pytest.approx(gateway.worst_case_usd(request))  # pyright: ignore[reportUnknownMemberType]
    settled = rows(data, "SELECT status, cost_usd, cost_is_estimate FROM calls")
    assert sorted(settled) == [*[("ok", 0, 0)] * 5, ("ok", 0.001, 0)]


def test_a_model_without_a_price_is_never_called(
    client: TestClient, paid: ScriptedClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(PROFILES, MODEL, PROFILES[MODEL].model_copy(update={"ceiling_out": None}))
    ended = play(client, set_up(client, 1000), "Go.")
    assert ended["move"]["problem"]["code"] == "spending_limit"
    assert paid.requests == paid.behind == []


def test_spending_survives_a_restart_and_every_call_is_logged(
    start_app: StartApp, data: DataFolder
) -> None:
    client = start_app()
    play(client, set_up(client, 5), "Go.")
    assert start_app().get("/api/settings").json()["spent_usd"] == 0.001
    sql = "SELECT job, model, host, tokens_in, tokens_out, prompt, reply, saw_hidden FROM calls"
    logged = rows(data, sql)
    jobs = [row[0] for row in logged]
    assert sorted(jobs) == ["check", "clash", "facts", "narrator", "plan", "record"]
    assert all(row[5] and row[6] and not row[7] for row in logged)
    narrated = logged[jobs.index("narrator")]
    job, model, host, tokens_in, tokens_out, prompt, reply, saw_hidden = narrated
    assert (job, model, host) == ("narrator", "deepseek/deepseek-v4.1-flash", "test-host")
    assert (tokens_in, tokens_out, reply, saw_hidden) == (100, 10, "The door opens.", 0)
    last = json.loads(prompt)[-1]
    assert last["role"] == "user"
    assert last["content"].startswith("Go.\n\n[For the narrator: ")

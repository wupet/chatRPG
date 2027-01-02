"""Backups while playing and before upgrades, restoring them, and the trash."""

import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine.api.app import create_app
from engine.models.practice import PracticeClient
from engine.paths import DataFolder
from engine.story.copies import KEEP_DAYS, KEEP_NEWEST, TRASH_DAYS, Copies
from engine.story.schema import MIGRATIONS

from ..conftest import ScriptedClient, StartApp, new_story, play

FIXTURES = Path(__file__).parent.parent / "fixtures"
MODEL = "deepseek-v4.1-flash"


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2027, 3, 1, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def skip(self, **time: float) -> None:
        self.now += timedelta(**time)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def timed(data: DataFolder, paid: ScriptedClient, clock: Clock) -> Iterator[TestClient]:
    clients = {"practice": PracticeClient(pace=0), "openrouter": paid}
    app = create_app(data, clients=clients, clock=clock)
    with TestClient(app, base_url="http://127.0.0.1") as client:
        yield client


def backups(client: TestClient, story_id: str) -> list[Any]:
    return client.get(f"/api/stories/{story_id}/backups").json()


def inputs(client: TestClient, story_id: str) -> list[str]:
    return [turn["input"] for turn in client.get(f"/api/stories/{story_id}").json()["turns"][1:]]


def restore(client: TestClient, story_id: str, backup: Any) -> None:
    answer = client.post(f"/api/stories/{story_id}/backups/{backup['id']}/restore")
    assert answer.status_code == 204, answer.text


def test_a_story_is_backed_up_while_it_is_played(timed: TestClient, clock: Clock) -> None:
    story_id = new_story(timed)["id"]
    assert backups(timed, story_id) == []
    play(timed, story_id, "One.")
    clock.skip(minutes=9)
    play(timed, story_id, "Two.")
    assert [(b["reason"], b["turn_count"]) for b in backups(timed, story_id)] == [("played", 1)]
    clock.skip(minutes=1)
    play(timed, story_id, "Three.")
    assert [b["turn_count"] for b in backups(timed, story_id)] == [3, 1]
    assert backups(timed, story_id)[0]["last_line"]


def test_old_backups_make_room(timed: TestClient, clock: Clock) -> None:
    story_id = new_story(timed)["id"]
    for day in range(12):
        for _ in range(4):
            play(timed, story_id, f"Day {day}.")
            clock.skip(minutes=10)
        clock.skip(hours=23, minutes=20)
    made = [datetime.fromisoformat(b["made_at"]) for b in backups(timed, story_id)]
    assert len({when.astimezone().date() for when in made}) == KEEP_DAYS
    # The newest few, which here come from two days, and the last one of each day before those.
    assert len(made) == KEEP_NEWEST + KEEP_DAYS - 2
    assert made[0] - made[3] == timedelta(minutes=30)


def test_restoring_goes_back_and_can_be_undone(timed: TestClient, clock: Clock) -> None:
    story_id = new_story(timed)["id"]
    for move in ("One.", "Two.", "Three."):
        play(timed, story_id, move)
        clock.skip(minutes=10)
    before = timed.get(f"/api/stories/{story_id}").json()
    last = before["turns"][-1]["id"]
    timed.put(f"/api/stories/{story_id}/turns/{last}/flag", json={"note": "odd"})
    restore(timed, story_id, backups(timed, story_id)[2])
    assert inputs(timed, story_id) == ["One."]

    # A tab that still shows the later turns can't write onto the older story.
    stale = {"text": "Four.", "expected_turn": last}
    assert timed.post(f"/api/stories/{story_id}/moves", json=stale).status_code == 409
    # New turns never take the number of a lost one, which has a flag.
    play(timed, story_id, "Instead.")
    now = timed.get(f"/api/stories/{story_id}").json()["turns"]
    assert now[-1]["id"] > last and now[-1]["flag"] is None

    [undo] = [b for b in backups(timed, story_id) if b["reason"] == "restore"]
    restore(timed, story_id, undo)
    after = timed.get(f"/api/stories/{story_id}").json()
    assert inputs(timed, story_id) == ["One.", "Two.", "Three."]
    assert [t["id"] for t in after["turns"]] == [t["id"] for t in before["turns"]]
    assert after["turns"][-1]["flag"] == "odd"


def test_restoring_during_a_reply_stops_it_first(timed: TestClient, paid: ScriptedClient) -> None:
    story_id = new_story(timed)["id"]
    play(timed, story_id, "One.")
    head = timed.get(f"/api/stories/{story_id}").json()["head"]
    body = {"text": "[slow] Two.", "expected_turn": head}
    assert timed.post(f"/api/stories/{story_id}/moves", json=body).status_code == 202
    restore(timed, story_id, backups(timed, story_id)[0])
    assert timed.get(f"/api/stories/{story_id}").json()["open_move"] is None
    assert play(timed, story_id, "Three.")["type"] == "saved"


def test_a_damaged_story_comes_back_from_a_backup(start_app: StartApp, data: DataFolder) -> None:
    client = start_app()
    story_id = new_story(client)["id"]
    play(client, story_id, "One.")
    last = client.get(f"/api/stories/{story_id}").json()["head"]
    start_app().__exit__(None, None, None)
    file = data.stories / f"{story_id}.story"
    file.write_bytes(b"nonsense" * 200)

    client = start_app()
    assert client.get("/api/stories").json()[0]["problem"]["code"] == "story_damaged"
    [backup] = backups(client, story_id)
    restore(client, story_id, backup)
    assert inputs(client, story_id) == ["One."]
    play(client, story_id, "Two.")
    assert client.get(f"/api/stories/{story_id}").json()["head"] > last + 1
    [kept] = (data.backups / story_id).glob("*-damaged.story")
    assert kept.read_bytes() == b"nonsense" * 200
    assert all(b["reason"] != "damaged" for b in backups(client, story_id))


def test_a_bad_backup_changes_nothing(client: TestClient, data: DataFolder) -> None:
    story_id = new_story(client)["id"]
    play(client, story_id, "One.")
    [backup] = backups(client, story_id)
    url = f"/api/stories/{story_id}/backups"
    for wrong in ("nope", "..%2F..%2Fapp"):
        assert client.post(f"{url}/{wrong}/restore").status_code in (404, 405)
    (data.backups / story_id / f"{backup['id']}.story").write_bytes(b"nonsense" * 200)
    answer = client.post(f"{url}/{backup['id']}/restore")
    assert (answer.status_code, answer.json()["code"]) == (422, "backup_damaged")
    assert backups(client, story_id) == []
    assert inputs(client, story_id) == ["One."]
    assert [one.name for one in data.stories.iterdir()] == [f"{story_id}.story"]


def test_a_restore_cut_short_leaves_nothing_behind(start_app: StartApp, data: DataFolder) -> None:
    story_id = new_story(start_app())["id"]
    (data.stories / f"{story_id}.restoring").write_bytes(b"half")
    (data.stories / f"{story_id}.restoring-journal").write_bytes(b"half")
    assert start_app().get("/api/stories").json()[0]["problem"] is None
    assert [one.name for one in data.stories.iterdir()] == [f"{story_id}.story"]


def version(path: Path) -> int:
    with closing(sqlite3.connect(path)) as db:
        return db.execute("PRAGMA user_version").fetchone()[0]


@pytest.mark.parametrize("old", sorted(one.name for one in FIXTURES.iterdir()))
def test_old_stories_are_copied_before_their_upgrade(
    old: str, data: DataFolder, start_app: StartApp
) -> None:
    shutil.copytree(FIXTURES / old, data.root)
    before = {one.stem: version(one) for one in data.stories.glob("*.story")}
    client = start_app()
    assert all(story["problem"] is None for story in client.get("/api/stories").json())
    for story_id, was in before.items():
        now = client.get(f"/api/stories/{story_id}").json()
        made = backups(client, story_id)
        assert len(made) == (was < len(MIGRATIONS))
        for backup in made:
            file = data.backups / story_id / f"{backup['id']}.story"
            assert (backup["reason"], version(file)) == ("upgrade", was)
            assert backup["turn_count"] == len(now["turns"]) - 1
            restore(client, story_id, backup)
            again = client.get(f"/api/stories/{story_id}").json()
            assert again["turns"] == now["turns"]


def test_without_a_copy_there_is_no_upgrade(
    data: DataFolder, start_app: StartApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(FIXTURES / "checkpoint-1", data.root)
    was = (data.stories / "the-last-lot.story").read_bytes()

    def full(*_: Any) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(Copies, "make", full)
        listed = start_app().get("/api/stories").json()
        assert {story["problem"]["code"] for story in listed} == {"backup_failed"}
    assert (data.stories / "the-last-lot.story").read_bytes() == was
    assert all(story["problem"] is None for story in start_app().get("/api/stories").json())


def test_a_backup_that_fails_never_costs_a_turn(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(Copies, "make", full)
    story_id = new_story(client)["id"]
    assert play(client, story_id, "One.")["type"] == "saved"
    assert play(client, story_id, "Two.")["type"] == "saved"


def test_a_deleted_chat_comes_back_whole(
    start_app: StartApp, paid: ScriptedClient, data: DataFolder
) -> None:
    client = start_app()
    client.patch("/api/settings", json={"default_model": MODEL})
    story_id = new_story(client)["id"]
    play(client, story_id, "One.")
    turn = client.get(f"/api/stories/{story_id}").json()["turns"][-1]["id"]
    client.put(f"/api/stories/{story_id}/turns/{turn}/flag", json={"note": "odd"})
    before = client.get(f"/api/stories/{story_id}").json()
    client.patch("/api/settings", json={"default_model": "practice"})

    assert client.delete(f"/api/stories/{story_id}").status_code == 204
    client = start_app()
    assert client.get("/api/stories").json() == []
    [gone] = client.get("/api/trash").json()
    assert (gone["title"], gone["turn_count"]) == (before["title"], 1)
    assert gone["days_left"] == TRASH_DAYS
    assert client.post(f"/api/trash/{gone['id']}/restore").status_code == 204
    assert client.get("/api/trash").json() == []
    assert client.get(f"/api/stories/{story_id}").json() == before
    assert len(backups(client, story_id)) == 1
    assert client.post(f"/api/trash/{gone['id']}/restore").status_code == 404


def test_the_trash_empties_itself_after_30_days(
    timed: TestClient, clock: Clock, data: DataFolder
) -> None:
    old, new = new_story(timed)["id"], new_story(timed)["id"]
    play(timed, old, "A zebra-move.")
    timed.delete(f"/api/stories/{old}")
    clock.skip(days=TRASH_DAYS - 1)
    timed.delete(f"/api/stories/{new}")
    assert [one["days_left"] for one in timed.get("/api/trash").json()] == [TRASH_DAYS, 1]
    clock.skip(days=1)
    timed.get("/api/stories")  # the trash doesn't have to be opened for this
    assert [one.name.startswith(new) for one in data.trash.iterdir()] == [True]
    assert list(data.backups.iterdir()) == []
    assert len(timed.get("/api/trash").json()) == 1


def test_one_chat_can_be_removed_from_the_trash(client: TestClient, data: DataFolder) -> None:
    one, two = new_story(client)["id"], new_story(client)["id"]
    for story_id in (one, two):
        play(client, story_id, "Go.")
        client.delete(f"/api/stories/{story_id}")
    gone = next(t for t in client.get("/api/trash").json() if t["id"].startswith(one))
    assert client.delete(f"/api/trash/{gone['id']}").status_code == 204
    assert client.delete(f"/api/trash/{gone['id']}").status_code == 404
    [left] = client.get("/api/trash").json()
    assert left["id"].startswith(two)
    assert [folder.name for folder in data.backups.iterdir()] == [two]


def test_a_chat_put_back_by_hand_is_never_overwritten(client: TestClient, data: DataFolder) -> None:
    story_id = new_story(client)["id"]
    play(client, story_id, "One.")
    client.delete(f"/api/stories/{story_id}")
    [gone] = client.get("/api/trash").json()
    shutil.copyfile(data.trash / f"{gone['id']}.story", data.stories / f"{story_id}.story")
    play(client, story_id, "Two.")
    answer = client.post(f"/api/trash/{gone['id']}/restore")
    assert (answer.status_code, answer.json()["code"]) == (409, "restore_failed")
    # Emptying the trash leaves the one in use alone, with its backups.
    assert client.delete("/api/trash").status_code == 204
    assert inputs(client, story_id) == ["One.", "Two."]
    assert len(backups(client, story_id)) == 1

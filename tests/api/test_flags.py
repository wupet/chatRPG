"""Flagged replies: kept with what wrote them, on this computer only, and gone with their chat."""

import sqlite3
from contextlib import closing
from typing import Any

import pytest
from fastapi.testclient import TestClient

from engine import appdb
from engine.instructions import instructions_version
from engine.paths import DataFolder
from scripts import flags

from ..conftest import ScriptedClient, StartApp
from .test_controls import Chat

PAID = "deepseek-v4.1-flash"


def put(chat: Chat, turn: int, note: str = "", status: int = 204) -> None:
    answer = chat.client.put(f"{chat.url}/turns/{turn}/flag", json={"note": note})
    assert answer.status_code == status, answer.text


def rows(data: DataFolder) -> list[Any]:
    with closing(sqlite3.connect(data.app_db)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM flags ORDER BY created_at")]


def test_a_flag_keeps_the_reply_and_what_wrote_it(
    data: DataFolder, client: TestClient, paid: ScriptedClient
) -> None:
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    chat.say("I knock.")
    first = chat.now["turns"][-1]
    chat.write(f"turns/{first['id']}/again")
    second = chat.now["turns"][-1]
    assert second["flag"] is None
    client.patch(chat.url, json={"model": "practice"})  # not the one that wrote it
    put(chat, second["id"])
    assert chat.now["turns"][-1]["flag"] == ""
    put(chat, second["id"], " It repeats me. ")
    assert chat.now["turns"][-1]["flag"] == "It repeats me."

    [kept] = rows(data)
    assert (kept["move"], kept["reply"], kept["version"]) == ("I knock.", second["reply"], 2)
    assert (kept["model"], kept["instructions"]) == (
        "deepseek/deepseek-v4.1-flash",
        instructions_version(),
    )
    # The flag belongs to that version only, and stays when another one is settled.
    chat.do(f"turns/{first['id']}/choose")
    assert chat.now["turns"][-1]["flag"] is None
    chat.say("I go on.")
    assert len(rows(data)) == 1


def test_an_opening_can_be_flagged_and_a_flag_taken_back(
    data: DataFolder, client: TestClient
) -> None:
    chat = Chat(client)
    opening = chat.now["turns"][0]["id"]
    put(chat, opening)
    assert rows(data)[0]["instructions"] == ""
    url = f"{chat.url}/turns/{opening}/flag"
    assert client.delete(url).status_code == 204
    assert chat.now["turns"][0]["flag"] is None
    assert rows(data) == []
    put(chat, 999, status=409)
    put(chat, opening, "x" * 2001, status=422)


def test_flags_never_reach_a_model_and_go_with_their_chat(
    data: DataFolder, client: TestClient, paid: ScriptedClient
) -> None:
    chat = Chat(client)
    client.patch(chat.url, json={"model": PAID})
    chat.say("I knock.")
    put(chat, chat.now["turns"][-1]["id"], "ZQ private note")
    chat.say("I wait.")
    sent = [*paid.requests, *paid.behind]
    assert not any("ZQ" in message.content for request in sent for message in request.messages)
    assert client.delete(chat.url).status_code == 204
    assert client.delete("/api/trash").status_code == 204
    assert rows(data) == []
    assert b"ZQ private note" not in data.app_db.read_bytes()


def test_the_script_lists_new_flags_until_they_are_read(
    data: DataFolder, client: TestClient
) -> None:
    assert flags.listed(data.app_db) == "No new flags."
    chat = Chat(client)
    chat.say("I knock.")
    turn = chat.now["turns"][-1]
    put(chat, turn["id"], "Too many asides.")
    told = flags.listed(data.app_db)
    for part in ("1 flagged", "Too many asides.", "I knock.", turn["reply"], "the current ones"):
        assert part in told
    assert flags.listed(data.app_db) == told  # listing alone changes nothing
    assert flags.mark_read(data.app_db) == 1
    assert flags.listed(data.app_db) == "No new flags."
    assert "Too many asides." in flags.listed(data.app_db, everything=True)
    put(chat, turn["id"], "On second thought.")  # a changed note is news
    assert "On second thought." in flags.listed(data.app_db)


def test_the_script_copes_without_an_app_or_with_an_older_one(
    data: DataFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert flags.listed(data.app_db) == "No flags yet."
    data.prepare()
    with monkeypatch.context() as older:
        older.setattr(appdb, "MIGRATIONS", appdb.MIGRATIONS[:2])
        appdb.AppDb(data.app_db).close()
    before = data.app_db.read_bytes()
    assert flags.listed(data.app_db) == "No new flags."
    assert flags.mark_read(data.app_db) == 0
    assert data.app_db.read_bytes() == before


def test_an_older_app_file_gets_room_for_flags(data: DataFolder, start_app: StartApp) -> None:
    import shutil

    from .test_chats import OLD

    shutil.copytree(OLD.with_name("checkpoint-2b"), data.root)
    client = start_app()
    url = "/api/stories/the-second-errand"
    turn = client.get(url).json()["turns"][-1]
    assert client.put(f"{url}/turns/{turn['id']}/flag", json={}).status_code == 204
    assert rows(data)[0]["instructions"] == ""  # nobody wrote down which ones it had
    assert client.get(url).json()["turns"][-1]["flag"] == ""

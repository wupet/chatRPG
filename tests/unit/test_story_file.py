"""SQLite refuses what the design forbids, even if the code above it asks."""

import sqlite3
from pathlib import Path

import pytest

from engine.state.events import DetailAdded
from engine.story.file import (
    MoveUnfinished,
    StoryDamaged,
    StoryFile,
    StoryMovedOn,
    StoryTooNew,
)


def make(path: Path) -> StoryFile:
    return StoryFile.create(
        path,
        title="T",
        pack_id="p",
        pack_name="P",
        pack_version="1",
        opening="Once.",
        events=[DetailAdded(fact_id="a", text="It rains.", source="pack")],
    )


@pytest.fixture
def path(tmp_path: Path) -> Path:
    path = tmp_path / "one.story"
    story = make(path)
    move = story.begin_move("I look.", story.head())
    story.finish_move(move.id, "You see.", ["a"], [DetailAdded(fact_id="b", text="B", source="t")])
    story.close()
    return path


@pytest.mark.parametrize(
    "forbidden",
    [
        "UPDATE nodes SET reply_text = 'changed'",
        "UPDATE events SET payload = '{}'",
        "UPDATE moves SET raw_input = 'changed'",
        "DELETE FROM nodes WHERE kind = 'root'",
        "DELETE FROM nodes WHERE kind = 'turn'",
        "DELETE FROM moves",
        "INSERT INTO nodes (kind, reply_text, created_at) VALUES ('root', 'x', 'x')",
        "INSERT INTO nodes (kind, reply_text, created_at) VALUES ('turn', 'x', 'x')",
        "INSERT INTO nodes (parent_id, kind, reply_text, created_at) VALUES (1, 'turn', 'x', 'x')",
        "INSERT INTO moves (parent_id, raw_input, status, created_at) "
        "VALUES (1, 'x', 'running', 'x'), (1, 'y', 'failed', 'x')",
    ],
)
def test_the_file_itself_refuses(path: Path, forbidden: str) -> None:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(forbidden)
    db.close()


def test_live_state_matches_a_reopened_file(path: Path) -> None:
    story = StoryFile.open(path)
    move = story.begin_move("I wait.", story.head())
    story.finish_move(move.id, "Later.", [], [DetailAdded(fact_id="c", text="C", source="t")])
    live = story.state()
    story.close()
    again = StoryFile.open(path)
    assert again.state() == live
    assert list(live.details) == ["a", "b", "c"]
    assert [t.reply for t in again.turns()] == ["Once.", "You see.", "Later."]
    again.close()


def test_only_the_current_turn_can_be_followed(path: Path) -> None:
    story = StoryFile.open(path)
    with pytest.raises(StoryMovedOn):
        story.begin_move("late", 1)
    move = story.begin_move("first", story.head())
    with pytest.raises(MoveUnfinished):
        story.begin_move("second", story.head())
    story.stop_move(move.id, "failed", "half", "host_failed")
    with pytest.raises(MoveUnfinished):
        story.begin_move("second", story.head())
    story.discard_move(move.id)
    story.begin_move("second", story.head())
    story.close()


def test_a_late_partial_save_cannot_undo_a_finished_move(path: Path) -> None:
    story = StoryFile.open(path)
    move = story.begin_move("go", story.head())
    story.finish_move(move.id, "Gone.", [])
    story.save_partial(move.id, "Go")
    story.stop_move(move.id, "failed", "Go", "host_failed")
    assert story.move(move.id).status == "done"
    story.close()


def test_other_files_are_refused_and_left_alone(tmp_path: Path, path: Path) -> None:
    junk = tmp_path / "junk.story"
    junk.write_bytes(b"this is not a database at all" * 50)
    with pytest.raises(StoryDamaged):
        StoryFile.open(junk)
    other = tmp_path / "other.story"
    db = sqlite3.connect(other)
    db.execute("CREATE TABLE t (x)")
    db.close()
    before = other.read_bytes()
    with pytest.raises(StoryDamaged):
        StoryFile.open(other)
    assert other.read_bytes() == before
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    with pytest.raises(StoryTooNew):
        StoryFile.open(path)
    with pytest.raises(FileNotFoundError):
        StoryFile.open(tmp_path / "missing.story")
    assert not (tmp_path / "missing.story").exists()

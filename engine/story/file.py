"""One story, in one SQLite file. Every change is a single transaction."""

import json
import sqlite3
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from ..state.events import Event, UnknownEvent, dump_event, load_event
from ..state.replay import State, replay
from .schema import APPLICATION_ID, MIGRATIONS

MoveStatus = Literal["running", "interrupted", "failed", "done"]


class StoryError(Exception):
    """Base for anything that stops a story from being opened or changed."""


class StoryDamaged(StoryError):
    pass


class StoryTooNew(StoryError):
    pass


class StoryMovedOn(StoryError):
    """The caller was looking at an older turn than the current one."""


class MoveUnfinished(StoryError):
    """A move is still running, or waiting to be retried or changed."""


class NoSuchMove(StoryError):
    pass


@dataclass(frozen=True)
class StoryInfo:
    title: str
    pack_id: str
    pack_name: str
    created_at: str


@dataclass(frozen=True)
class Turn:
    """A saved node with the move that led to it. The opening has no move."""

    node_id: int
    move_id: int | None
    player_input: str | None
    reply: str
    created_at: str


@dataclass(frozen=True)
class Move:
    id: int
    parent_id: int
    raw_input: str
    status: MoveStatus
    partial_reply: str
    problem: str | None


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class StoryFile:
    def __init__(self, path: Path, db: sqlite3.Connection) -> None:
        self.path = path
        self._db = db
        self._states: dict[int, State] = {}  # nodes never change, so this can't go stale

    # Opening and closing

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        title: str,
        pack_id: str,
        pack_name: str,
        pack_version: str,
        opening: str,
        events: Sequence[Event],
    ) -> "StoryFile":
        if path.exists():
            raise FileExistsError(path)
        story = cls(path, _connect(path))
        try:
            story._db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
            story._migrate()
            with story._transaction():
                story._db.execute(
                    "INSERT INTO story VALUES (1, ?, ?, ?, ?, ?)",
                    (title, pack_id, pack_name, pack_version, now()),
                )
                root = story._add_node(None, "root", None, opening, [], events)
                story._db.execute(
                    "INSERT INTO branches (name, head, tip) VALUES ('Main', ?, ?)", (root, root)
                )
        except BaseException:
            story.close()
            path.unlink(missing_ok=True)
            raise
        return story

    @classmethod
    def open(cls, path: Path) -> "StoryFile":
        if not path.is_file():
            raise FileNotFoundError(path)
        db = _connect(path)
        try:
            if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
                raise StoryDamaged("This file isn't a story.")
            if db.execute("PRAGMA user_version").fetchone()[0] > len(MIGRATIONS):
                raise StoryTooNew("This story was made by a newer version of the app.")
            story = cls(path, db)
            story._migrate()
            story.info()
            story.state()
            # Nothing can be running in a file that was only just opened.
            db.execute(
                "UPDATE moves SET status = 'interrupted', problem = 'closed' "
                "WHERE status = 'running'"
            )
        except UnknownEvent as error:
            db.close()
            raise StoryTooNew("This story holds events this version can't read.") from error
        except sqlite3.OperationalError as error:
            db.close()
            raise StoryError("The story file couldn't be opened.") from error
        except sqlite3.DatabaseError as error:
            db.close()
            raise StoryDamaged("The story file is damaged.") from error
        except BaseException:
            db.close()
            raise
        return story

    def close(self) -> None:
        self._db.close()

    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            try:
                self._db.executescript(f"BEGIN;{script};PRAGMA user_version = {number};COMMIT;")
            except BaseException:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    @contextmanager
    def _transaction(self) -> Generator[None]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:  # some errors have already rolled it back
                self._db.execute("ROLLBACK")
            raise

    # Reading

    def info(self) -> StoryInfo:
        row = self._db.execute("SELECT title, pack_id, pack_name, created_at FROM story").fetchone()
        if row is None:
            raise StoryDamaged("The story file is empty.")
        return StoryInfo(*row)

    def head(self) -> int:
        row = self._db.execute("SELECT head FROM branches WHERE id = 1").fetchone()
        if row is None:
            raise StoryDamaged("The story file has no current turn.")
        return row[0]

    def turns(self, node_id: int | None = None) -> list[Turn]:
        """The path from the opening to a node, oldest first."""
        rows = self._db.execute(
            """
            WITH RECURSIVE path (id, parent_id, depth) AS (
                SELECT id, parent_id, 0 FROM nodes WHERE id = ?
                UNION ALL
                SELECT n.id, n.parent_id, depth + 1 FROM nodes n JOIN path p ON n.id = p.parent_id
            )
            SELECT n.id, n.move_id, m.raw_input, n.reply_text, n.created_at
            FROM path JOIN nodes n ON n.id = path.id LEFT JOIN moves m ON m.id = n.move_id
            ORDER BY depth DESC
            """,
            (self.head() if node_id is None else node_id,),
        )
        return [Turn(*row) for row in rows]

    def state(self, node_id: int | None = None) -> State:
        wanted = self.head() if node_id is None else node_id
        missing: list[int] = []
        at: int | None = wanted
        while at is not None and at not in self._states:
            missing.append(at)
            at = self._db.execute("SELECT parent_id FROM nodes WHERE id = ?", (at,)).fetchone()[0]
        state = self._states[at] if at is not None else State()
        for node in reversed(missing):
            state = replay(self._events(node), state)
            self._states[node] = state
        return state

    def _events(self, node_id: int) -> list[Event]:
        rows = self._db.execute(
            "SELECT type, version, payload FROM events WHERE node_id = ? ORDER BY position",
            (node_id,),
        )
        return [load_event(type_, version, json.loads(payload)) for type_, version, payload in rows]

    def move(self, move_id: int) -> Move:
        row = self._db.execute(f"SELECT {_MOVE} FROM moves WHERE id = ?", (move_id,)).fetchone()
        if row is None:
            raise NoSuchMove(move_id)
        return Move(*row)

    def open_move(self) -> Move | None:
        row = self._db.execute(f"SELECT {_MOVE} FROM moves WHERE status <> 'done'").fetchone()
        return Move(*row) if row else None

    # Changing

    def rename(self, title: str) -> None:
        self._db.execute("UPDATE story SET title = ?", (title,))

    def begin_move(self, text: str, expected_head: int) -> Move:
        with self._transaction():
            if self.open_move():
                raise MoveUnfinished
            if self.head() != expected_head:
                raise StoryMovedOn
            cursor = self._db.execute(
                "INSERT INTO moves (parent_id, raw_input, status, created_at) "
                "VALUES (?, ?, 'running', ?)",
                (expected_head, text, now()),
            )
        assert cursor.lastrowid is not None
        return self.move(cursor.lastrowid)

    def retry_move(self, move_id: int) -> Move:
        with self._transaction():
            if self.move(move_id).status not in ("interrupted", "failed"):
                raise MoveUnfinished
            self._db.execute(
                "UPDATE moves SET status = 'running', partial_reply = '', problem = NULL "
                "WHERE id = ?",
                (move_id,),
            )
        return self.move(move_id)

    def save_partial(self, move_id: int, text: str) -> None:
        """Keep what has streamed so far, so a crash loses under a second of it."""
        self._db.execute(
            "UPDATE moves SET partial_reply = ? WHERE id = ? AND status = 'running'",
            (text, move_id),
        )

    def stop_move(
        self, move_id: int, status: Literal["interrupted", "failed"], text: str, problem: str
    ) -> None:
        self._db.execute(
            "UPDATE moves SET status = ?, partial_reply = ?, problem = ? "
            "WHERE id = ? AND status = 'running'",
            (status, text, problem, move_id),
        )

    def discard_move(self, move_id: int) -> None:
        with self._transaction():
            if self.move(move_id).status not in ("interrupted", "failed"):
                raise MoveUnfinished
            self._db.execute("DELETE FROM moves WHERE id = ?", (move_id,))

    def finish_move(
        self, move_id: int, reply: str, facts_given: Sequence[str], events: Sequence[Event] = ()
    ) -> Turn:
        """Save the reply, its events and the new current turn, all or nothing."""
        with self._transaction():
            move = self.move(move_id)
            if move.status != "running":
                raise MoveUnfinished
            if self.head() != move.parent_id:
                raise StoryMovedOn
            self._db.execute(
                "UPDATE moves SET status = 'done', partial_reply = '' WHERE id = ?", (move_id,)
            )
            node = self._add_node(move.parent_id, "turn", move_id, reply, facts_given, events)
            self._db.execute("UPDATE branches SET head = ?, tip = ? WHERE id = 1", (node, node))
        return self.turns(node)[-1]

    def _add_node(
        self,
        parent_id: int | None,
        kind: str,
        move_id: int | None,
        reply: str,
        facts_given: Sequence[str],
        events: Sequence[Event],
    ) -> int:
        cursor = self._db.execute(
            "INSERT INTO nodes (parent_id, kind, move_id, reply_text, facts_given, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (parent_id, kind, move_id, reply, json.dumps(list(facts_given)), now()),
        )
        node_id = cursor.lastrowid
        assert node_id is not None
        for position, event in enumerate(events):
            type_, version, payload = dump_event(event)
            self._db.execute(
                "INSERT INTO events (node_id, position, type, version, payload) "
                "VALUES (?, ?, ?, ?, ?)",
                (node_id, position, type_, version, json.dumps(payload)),
            )
        return node_id


_MOVE = "id, parent_id, raw_input, status, partial_reply, problem"


def _connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA foreign_keys = ON")
    return db

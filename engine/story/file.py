"""One story, in one SQLite file. Every change is a single transaction.

One rule covers the turn tree: a turn that something follows never changes. Until then its replies
are versions to switch between. Changing an earlier turn makes a branch instead.
"""

import json
import re
import sqlite3
from collections.abc import Callable, Collection, Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from ..settings import StorySettings, drop_choices, read_settings, setting_events
from ..state.events import Event, SettingChanged, UnknownEvent, dump_event, load_event
from ..state.replay import State, replay
from .schema import APPLICATION_ID, MIGRATIONS

MoveStatus = Literal["running", "interrupted", "failed", "done"]
MoveKind = Literal["say", "continue"]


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


class BackupFailed(StoryError):
    """The copy that has to come before an upgrade couldn't be made."""


class NothingThere(StoryError):
    """Nothing to undo or redo, or a turn, version or branch that isn't there."""


@dataclass(frozen=True)
class StoryInfo:
    title: str
    pack_id: str
    pack_name: str
    created_at: str


@dataclass(frozen=True)
class Repair:
    """Words of a reply that were changed before it was saved."""

    before: str
    after: str


@dataclass(frozen=True)
class Clash:
    """Something in the player's move that a recorded fact rules out."""

    ref: str
    fact: str
    move: str
    hard: bool = False


@dataclass(frozen=True)
class Turn:
    """A saved node with the move that led to it. The opening has no move."""

    node_id: int
    move_id: int | None
    player_input: str | None
    reply: str
    created_at: str
    kind: MoveKind = "say"
    note: str = ""
    plan: str | None = None
    """What was planned for this reply, as JSON. It gives away what is coming."""
    repairs: tuple[Repair, ...] = ()
    left_out: tuple[str, ...] = ()
    """Recorded things about this scene that didn't fit into the narrator's prompt."""


@dataclass(frozen=True)
class Move:
    id: int
    parent_id: int
    raw_input: str
    status: MoveStatus
    partial_reply: str
    problem: str | None
    kind: MoveKind = "say"
    replaces: int | None = None
    note: str = ""
    clashes: tuple[Clash, ...] = ()
    accepted: bool = False
    """The player was warned about the clashes and sent the move anyway."""
    how: str = ""
    """How it fits, in the player's words."""


@dataclass(frozen=True)
class Branch:
    id: int
    name: str
    head: int
    tip: int
    kept: bool
    """True if undoing and then writing something else left it behind."""


@dataclass(frozen=True)
class OocMessage:
    id: int
    author: Literal["player", "guide"]
    text: str
    proposal: str | None
    decision: Literal["accepted", "declined"] | None


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class StoryFile:
    def __init__(self, path: Path, db: sqlite3.Connection) -> None:
        self.path = path
        self._db = db
        self._states: dict[int, State] = {}  # nodes never change, so this can't go stale
        self.dropped_choices: Collection[str] = ()
        """Choices that this story's world asked once and doesn't anymore."""
        self.who_knows: Mapping[str, tuple[str, ...]] = {}
        """Who knows each fact of its world. Older chats copied the facts without saying so."""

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
                    "INSERT INTO story (id, title, pack_id, pack_name, pack_version, created_at) "
                    "VALUES (1, ?, ?, ?, ?, ?)",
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
    def open(
        cls, path: Path, before_upgrade: Callable[[sqlite3.Connection], None] | None = None
    ) -> "StoryFile":
        """`before_upgrade` copies the file. If that fails, the file stays as it was."""
        if not path.is_file():
            raise FileNotFoundError(path)
        db = _connect(path)
        try:
            if db.execute("PRAGMA application_id").fetchone()[0] != APPLICATION_ID:
                raise StoryDamaged("This file isn't a story.")
            if db.execute("PRAGMA user_version").fetchone()[0] > len(MIGRATIONS):
                raise StoryTooNew("This story was made by a newer version of the app.")
            story = cls(path, db)
            if before_upgrade and story._format() < len(MIGRATIONS):
                try:
                    before_upgrade(db)
                except (OSError, sqlite3.OperationalError) as error:
                    raise BackupFailed("The story couldn't be copied first.") from error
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

    def _format(self) -> int:
        return self._db.execute("PRAGMA user_version").fetchone()[0]

    def _migrate(self) -> None:
        version = self._format()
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

    def branch(self) -> Branch:
        """The branch the story is on now."""
        row = self._db.execute(
            f"SELECT {_BRANCH} FROM branches WHERE id = (SELECT branch_id FROM story)"
        ).fetchone()
        if row is None:
            raise StoryDamaged("The story file has no current turn.")
        return _branch(row)

    def branches(self) -> list[Branch]:
        rows = self._db.execute(f"SELECT {_BRANCH} FROM branches ORDER BY id")
        return [_branch(row) for row in rows]

    def head(self) -> int:
        return self.branch().head

    def path_to(self, node_id: int) -> list[int]:
        """Every node from the opening to this one, oldest first."""
        rows = self._db.execute(
            """
            WITH RECURSIVE path (id, parent_id, depth) AS (
                SELECT id, parent_id, 0 FROM nodes WHERE id = ?
                UNION ALL
                SELECT n.id, n.parent_id, depth + 1 FROM nodes n JOIN path p ON n.id = p.parent_id
            )
            SELECT id FROM path ORDER BY depth DESC
            """,
            (node_id,),
        )
        return [row[0] for row in rows]

    def _kind(self, node_id: int) -> str:
        return self._db.execute("SELECT kind FROM nodes WHERE id = ?", (node_id,)).fetchone()[0]

    def _parent(self, node_id: int) -> int:
        row = self._db.execute("SELECT parent_id FROM nodes WHERE id = ?", (node_id,)).fetchone()
        if row is None or row[0] is None:
            raise NothingThere("The opening can't be changed or undone.")
        return row[0]

    def _current_turn(self, node_id: int | None = None) -> int:
        """The newest turn at or before a node, skipping changes to settings."""
        at = self.head() if node_id is None else node_id
        while self._kind(at) == "edit":
            at = self._parent(at)
        return at

    def _below(self, node_id: int) -> list[int]:
        """Everything after a node, on any branch, oldest first."""
        rows = self._db.execute(
            """
            WITH RECURSIVE below (id) AS (
                SELECT id FROM nodes WHERE parent_id = ?
                UNION ALL
                SELECT n.id FROM nodes n JOIN below b ON n.parent_id = b.id
            )
            SELECT id FROM below ORDER BY id
            """,
            (node_id,),
        )
        return [row[0] for row in rows]

    def _is_followed(self, node_id: int) -> bool:
        return any(self._kind(node) == "turn" for node in self._below(node_id))

    def _first_version(self, node_id: int) -> int:
        return self._db.execute(
            "SELECT COALESCE(version_of, id) FROM nodes WHERE id = ?", (node_id,)
        ).fetchone()[0]

    def _all_versions(self, node_id: int) -> list[int]:
        rows = self._db.execute(
            "SELECT id FROM nodes WHERE kind = 'turn' AND COALESCE(version_of, id) = ? ORDER BY id",
            (self._first_version(node_id),),
        )
        return [row[0] for row in rows]

    def version_number(self, turn_id: int) -> int:
        """Which version of its turn a reply is, counting from 1 among those that are left."""
        versions = self._all_versions(turn_id)
        return versions.index(turn_id) + 1 if turn_id in versions else 1

    def versions(self) -> list[int]:
        """The replies to switch between, oldest first. Only the newest turn can have several."""
        turn = self._current_turn()
        if self._kind(turn) == "root" or self._is_followed(turn):
            return []
        return self._all_versions(turn)

    def next_steps(self) -> tuple[Literal["turn", "settings"] | None, ...]:
        """What undo would take back and what redo would bring back."""
        branch = self.branch()
        ahead = self._ahead(branch)

        def what(node: int) -> Literal["turn", "settings"] | None:
            kind = self._kind(node)
            return None if kind == "root" else "settings" if kind == "edit" else "turn"

        return what(branch.head), what(ahead[0]) if ahead else None

    def settings(self, node_id: int | None = None) -> StorySettings:
        return read_settings(self.state(node_id).settings)

    def before(self, move: Move) -> tuple[State, list[Turn]]:
        """What the narrator starts from: the story up to the move, with today's settings.

        Undo is the only thing that brings back older settings.
        """
        state = self.state(move.parent_id)
        if move.replaces is not None:
            state = replay(self._late(move.replaces, self.head()), state, move.parent_id)
        settings = {**state.settings, **self.state().settings}
        return replace(state, settings=settings), self.turns(move.parent_id)

    def _late(self, turn: int, head: int) -> list[Event]:
        """What was recorded after a turn about turns before it. Writing the turn again keeps it."""
        path = self.path_to(head)
        if turn not in path:
            return []
        older = path[: path.index(turn)]
        return [
            event
            for node in path[path.index(turn) + 1 :]
            if self._kind(node) == "edit"
            for event in self._events(node)
            if getattr(event, "turn", None) in older
        ]

    def turns(self, node_id: int | None = None) -> list[Turn]:
        """The path from the opening to a node, oldest first."""
        rows = self._db.execute(
            """
            WITH RECURSIVE path (id, parent_id, depth) AS (
                SELECT id, parent_id, 0 FROM nodes WHERE id = ?
                UNION ALL
                SELECT n.id, n.parent_id, depth + 1 FROM nodes n JOIN path p ON n.id = p.parent_id
            )
            SELECT n.id, n.move_id, m.raw_input, n.reply_text, n.created_at,
                   COALESCE(m.kind, 'say'), COALESCE(m.note, ''), n.plan, n.repairs,
                   n.left_out
            FROM path JOIN nodes n ON n.id = path.id LEFT JOIN moves m ON m.id = n.move_id
            WHERE n.kind <> 'edit' ORDER BY depth DESC
            """,
            (self.head() if node_id is None else node_id,),
        )
        return [
            Turn(
                *row[:-2],
                repairs=tuple(Repair(**one) for one in json.loads(row[-2])),
                left_out=tuple(json.loads(row[-1])),
            )
            for row in rows
        ]

    def state(self, node_id: int | None = None) -> State:
        state = self._recorded(node_id)
        details = {
            key: one.model_copy(update={"known_by": self.who_knows.get(key, ())})
            if one.source == "pack" and not one.known_by
            else one
            for key, one in state.details.items()
        }
        return replace(
            state, details=details, settings=drop_choices(state.settings, self.dropped_choices)
        )

    def _settings_changed(self, new: StorySettings, node_id: int | None = None) -> list[Event]:
        """What to record after a node so that these settings hold.

        A choice that was turned into a note on reading is recorded that way here. From then on the
        note is the player's own, to change or remove.
        """
        recorded, now = self._recorded(node_id).settings, self.state(node_id).settings
        changed = setting_events(new, read_settings(now))
        if recorded == now or not changed:
            return [*changed]
        keys = {event.key for event in changed}
        turned = [
            SettingChanged(key=key, value=now[key])
            for key in ("world_choices", "choices", "guidance")
            if key not in keys
        ]
        return [*turned, *changed]

    def _recorded(self, node_id: int | None = None) -> State:
        wanted = self.head() if node_id is None else node_id
        missing: list[int] = []
        at: int | None = wanted
        while at is not None and at not in self._states:
            missing.append(at)
            at = self._db.execute("SELECT parent_id FROM nodes WHERE id = ?", (at,)).fetchone()[0]
        state = self._states[at] if at is not None else State()
        for node in reversed(missing):
            state = replay(self._events(node), state, node)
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
        return _move(row)

    def open_move(self) -> Move | None:
        row = self._db.execute(f"SELECT {_MOVE} FROM moves WHERE status <> 'done'").fetchone()
        return _move(row) if row else None

    # Changing

    def copy_with(self, copy: Callable[[sqlite3.Connection], None]) -> None:
        """Lets a backup be made of the story as it is now."""
        copy(self._db)

    def last_ids(self) -> dict[str, int]:
        """The highest number that each table has ever given out."""
        return dict(self._db.execute("SELECT name, seq FROM sqlite_sequence").fetchall())

    def skip_ids(self, used: Mapping[str, int]) -> None:
        """Never give out these numbers. An older copy would use those of later turns again, and
        flags, timings and open tabs know a turn only by its number."""
        with self._transaction():
            for table, last in {**dict.fromkeys(used, 0), **self.last_ids()}.items():
                self._db.execute("DELETE FROM sqlite_sequence WHERE name = ?", (table,))
                self._db.execute(
                    "INSERT INTO sqlite_sequence (name, seq) VALUES (?, ?)",
                    (table, max(last, used.get(table, 0))),
                )

    def rename(self, title: str) -> None:
        self._db.execute("UPDATE story SET title = ?", (title,))

    def _start(self, expected_head: int) -> None:
        """Checks that every change to the tree makes first."""
        if self.open_move():
            raise MoveUnfinished
        if self.head() != expected_head:
            raise StoryMovedOn

    def begin_move(self, text: str, expected_head: int, kind: MoveKind = "say") -> Move:
        with self._transaction():
            self._start(expected_head)
            return self._add_move(expected_head, text, kind)

    def begin_again(
        self, turn_id: int, expected_head: int, *, text: str | None = None, note: str = ""
    ) -> Move:
        """Write a turn again, with a note about what to change, or with a different move."""
        with self._transaction():
            self._start(expected_head)
            if turn_id not in self.path_to(expected_head) or self._kind(turn_id) != "turn":
                raise NothingThere("That turn isn't in this branch.")
            raw_input, kind, ruling = self._db.execute(
                "SELECT raw_input, kind, ruling FROM moves WHERE id = "
                "(SELECT move_id FROM nodes WHERE id = ?)",
                (turn_id,),
            ).fetchone()
            if text is not None:
                raw_input, kind, ruling = text, "say", None  # it is judged afresh
            return self._add_move(self._parent(turn_id), raw_input, kind, turn_id, note, ruling)

    def _add_move(
        self,
        parent: int,
        text: str,
        kind: MoveKind,
        replaces: int | None = None,
        note: str = "",
        ruling: str | None = None,
    ) -> Move:
        cursor = self._db.execute(
            "INSERT INTO moves (parent_id, raw_input, kind, replaces, note, ruling, status, "
            "created_at) VALUES (?, ?, ?, ?, ?, ?, 'running', ?)",
            (parent, text, kind, replaces, note, ruling, now()),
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

    def warn(self, move_id: int, clashes: Sequence[Clash]) -> None:
        """Stop a move before anything of its reply is shown, because it clashes with the record."""
        ruling = {"clashes": [asdict(one) for one in clashes], "accepted": False, "how": ""}
        with self._transaction():
            self._db.execute(
                "UPDATE moves SET ruling = ?, status = 'interrupted', partial_reply = '', "
                "problem = 'clash' WHERE id = ? AND status = 'running'",
                (json.dumps(ruling), move_id),
            )

    def accept_clash(self, move_id: int, how: str) -> Move:
        """Send a move anyway. What the player wrote is right from then on."""
        with self._transaction():
            move = self.move(move_id)
            if move.problem != "clash" or move.status != "interrupted":
                raise MoveUnfinished
            ruling = {
                "clashes": [asdict(one) for one in move.clashes],
                "accepted": True,
                "how": how,
            }
            self._db.execute(
                "UPDATE moves SET ruling = ?, status = 'running', problem = NULL WHERE id = ?",
                (json.dumps(ruling), move_id),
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
        self,
        move_id: int,
        reply: str,
        facts_given: Sequence[str],
        events: Sequence[Event] = (),
        *,
        plan: str | None = None,
        repairs: Sequence[Repair] = (),
        left_out: Sequence[str] = (),
    ) -> Turn:
        """Save the reply, its events and the new current turn, all or nothing."""
        with self._transaction():
            move = self.move(move_id)
            if move.status != "running":
                raise MoveUnfinished
            self._db.execute(
                "UPDATE moves SET status = 'done', partial_reply = '' WHERE id = ?", (move_id,)
            )
            if move.replaces is None:
                node = self._follow(move, reply, facts_given, events, plan, repairs, left_out)
            else:
                node = self._write_again(
                    move, move.replaces, reply, facts_given, events, plan, repairs, left_out
                )
        return self.turns(node)[-1]

    def _follow(
        self,
        move: Move,
        reply: str,
        facts_given: Sequence[str],
        events: Sequence[Event],
        plan: str | None,
        repairs: Sequence[Repair],
        left_out: Sequence[str],
    ) -> int:
        branch = self.branch()
        if branch.head != move.parent_id:
            raise StoryMovedOn
        followed = self._current_turn()
        node = self._add_node(
            move.parent_id,
            "turn",
            move.id,
            reply,
            facts_given,
            events,
            plan=plan,
            repairs=repairs,
            left_out=left_out,
        )
        self._move_on(branch, node)
        self._drop_unchosen(followed)
        return node

    def _move_on(self, branch: Branch, node: int) -> None:
        """Point a branch at a new step, and keep what had been undone as a branch of its own."""
        undone = self._ahead(branch)
        turns = [one for one in undone if self._kind(one) == "turn"]
        self._point(branch.id, node, node)
        if turns:
            self._add_branch(self._title_of(turns[0]), branch.tip, kept=True)
            self._drop_unchosen(turns[-1])
        elif undone:
            self._delete_nodes(undone)  # only settings, which would make an empty branch

    def _ahead(self, branch: Branch) -> list[int]:
        """What redo would bring back, nearest first."""
        return self.path_to(branch.tip)[len(self.path_to(branch.head)) :]

    def _write_again(
        self,
        move: Move,
        target: int,
        reply: str,
        facts_given: Sequence[str],
        events: Sequence[Event],
        plan: str | None,
        repairs: Sequence[Repair],
        left_out: Sequence[str],
    ) -> int:
        branch = self.branch()
        if target not in self.path_to(branch.head):
            raise StoryMovedOn
        carried = [
            *self._settings_changed(self.settings(), move.parent_id),
            *self._late(target, branch.head),
        ]
        followed = self._is_followed(target)
        node = self._add_node(
            move.parent_id,
            "turn",
            move.id,
            reply,
            facts_given,
            [*carried, *events],
            version_of=None if followed else self._first_version(target),
            plan=plan,
            repairs=repairs,
            left_out=left_out,
        )
        if followed:
            self._point(branch.id, branch.tip, branch.tip)  # the original stays whole
            self._go_to(self._add_branch(self._title_of(node), node))
        else:
            self._point(branch.id, node, node)
        return node

    def _point(self, branch_id: int, head: int, tip: int) -> None:
        self._db.execute(
            "UPDATE branches SET head = ?, tip = ? WHERE id = ?", (head, tip, branch_id)
        )

    def _go_to(self, branch_id: int) -> None:
        self._db.execute("UPDATE story SET branch_id = ?", (branch_id,))

    def _add_branch(self, name: str, tip: int, *, kept: bool = False) -> int:
        taken = {branch.name for branch in self.branches()}
        unique, number = name, 2
        while unique in taken:
            unique, number = f"{name} {number}", number + 1
        cursor = self._db.execute(
            "INSERT INTO branches (name, head, tip, kept) VALUES (?, ?, ?, ?)",
            (unique, tip, tip, kept),
        )
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def _title_of(self, node_id: int) -> str:
        """A readable branch name from what the player wrote there."""
        turn = self.turns(node_id)[-1]
        words = " ".join(re.sub(r"[*\"“”()\\]", " ", turn.player_input or "").split())
        if not words:
            return "Another way on"
        return words if len(words) <= 40 else words[:40].rsplit(" ", 1)[0] + "…"

    def _drop_unchosen(self, turn: int) -> None:
        """Delete the versions of a turn that no branch leads to, now that another is settled."""
        if self._kind(turn) != "turn":
            return
        reached = {
            node for b in self.branches() for node in self.path_to(b.tip) + self.path_to(b.head)
        }
        for version in self._all_versions(turn):
            if version not in reached:
                self._delete_nodes([version, *self._below(version)])

    def _delete_nodes(self, nodes: Sequence[int]) -> None:
        for node in sorted(nodes, reverse=True):  # a node is always older than what follows it
            [move_id] = self._db.execute(
                "SELECT move_id FROM nodes WHERE id = ?", (node,)
            ).fetchone()
            self._db.execute("DELETE FROM nodes WHERE id = ?", (node,))
            if move_id is not None:
                self._db.execute("DELETE FROM moves WHERE id = ?", (move_id,))
            self._states.pop(node, None)

    # Moving around the tree

    def undo(self, expected_head: int) -> None:
        with self._transaction():
            self._start(expected_head)
            branch = self.branch()
            self._point(branch.id, self._parent(branch.head), branch.tip)

    def redo(self, expected_head: int) -> None:
        with self._transaction():
            self._start(expected_head)
            branch = self.branch()
            ahead = self._ahead(branch)
            if not ahead:
                raise NothingThere("There is nothing to redo.")
            self._point(branch.id, ahead[0], branch.tip)

    def choose_version(self, turn_id: int, expected_head: int) -> None:
        with self._transaction():
            self._start(expected_head)
            if turn_id not in self.versions():
                raise NothingThere("That version is gone.")
            settings = self.settings()
            newest = max([turn_id, *self._below(turn_id)])  # with the changes made after it
            self._point(self.branch().id, newest, newest)
            self._edit(self._settings_changed(settings, newest))

    def choose_branch(self, branch_id: int) -> None:
        with self._transaction():
            if self.open_move():
                raise MoveUnfinished
            self._check_branch(branch_id)
            self._go_to(branch_id)

    def rename_branch(self, branch_id: int, name: str) -> None:
        with self._transaction():
            self._check_branch(branch_id)
            self._db.execute(
                "UPDATE branches SET name = ?, kept = 0 WHERE id = ?", (name, branch_id)
            )

    def _check_branch(self, branch_id: int) -> None:
        if branch_id not in {branch.id for branch in self.branches()}:
            raise NothingThere("That branch is gone.")

    def change_settings(self, settings: StorySettings, expected_head: int) -> None:
        """Saved as a step of its own, so that undo covers it."""
        with self._transaction():
            self._start(expected_head)
            self._edit(self._settings_changed(settings))

    def change_memory(self, events: Sequence[Event], expected_head: int) -> None:
        """Facts that were recorded late or corrected. Like settings, they are a step to undo."""
        with self._transaction():
            self._start(expected_head)
            self._edit(events)

    def _edit(self, events: Sequence[Event]) -> None:
        """A step without a turn, on top of the current one. Anything undone stays reachable."""
        if not events:
            return
        branch = self.branch()
        self._move_on(branch, self._add_node(branch.head, "edit", None, "", [], events))

    # The chat about the story. No other part of the engine reads these.

    def ooc_messages(self) -> list[OocMessage]:
        rows = self._db.execute(f"SELECT {_OOC} FROM ooc_messages ORDER BY id")
        return [OocMessage(*row) for row in rows]

    def add_ooc(self, question: str, answer: str, proposal: str | None) -> None:
        with self._transaction():
            for author, text, change in (
                ("player", question, None),
                ("guide", answer, proposal),
            ):
                self._db.execute(
                    "INSERT INTO ooc_messages (created_at, author, text, proposal) "
                    "VALUES (?, ?, ?, ?)",
                    (now(), author, text, change),
                )

    def decide_ooc(
        self,
        message_id: int,
        expected_head: int,
        settings: StorySettings | None,
        memory: Sequence[Event] = (),
    ) -> None:
        """Accept a proposed change by giving the settings and facts it leads to, or decline it."""
        with self._transaction():
            self._start(expected_head)
            changed = self._db.execute(
                "UPDATE ooc_messages SET decision = ? "
                "WHERE id = ? AND proposal IS NOT NULL AND decision IS NULL",
                ("accepted" if settings else "declined", message_id),
            )
            if changed.rowcount != 1:
                raise NothingThere("That suggestion was already settled.")
            if settings:
                self._edit([*self._settings_changed(settings), *memory])

    def _add_node(
        self,
        parent_id: int | None,
        kind: str,
        move_id: int | None,
        reply: str,
        facts_given: Sequence[str],
        events: Sequence[Event],
        version_of: int | None = None,
        plan: str | None = None,
        repairs: Sequence[Repair] = (),
        left_out: Sequence[str] = (),
    ) -> int:
        cursor = self._db.execute(
            "INSERT INTO nodes (parent_id, kind, move_id, reply_text, facts_given, created_at, "
            "version_of, plan, repairs, left_out) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *(parent_id, kind, move_id, reply, json.dumps(list(facts_given)), now()),
                *(version_of, plan, json.dumps([asdict(one) for one in repairs])),
                json.dumps(list(left_out)),
            ),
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


_MOVE = "id, parent_id, raw_input, status, partial_reply, problem, kind, replaces, note, ruling"
_BRANCH = "id, name, head, tip, kept"
_OOC = "id, author, text, proposal, decision"


def _move(row: Sequence[Any]) -> Move:
    *plain, ruling = row
    if not ruling:
        return Move(*plain)
    judged = json.loads(ruling)
    clashes = tuple(Clash(**one) for one in judged["clashes"])
    return Move(*plain, clashes=clashes, accepted=judged["accepted"], how=judged["how"])


def _branch(row: tuple[int, str, int, int, int]) -> Branch:
    id_, name, head, tip, kept = row
    return Branch(id_, name, head, tip, bool(kept))


def _connect(path: Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("PRAGMA foreign_keys = ON")
    return db

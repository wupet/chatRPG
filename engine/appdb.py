"""What spans stories: model calls and their cost, timings, and app settings."""

import json
import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MIGRATIONS = [
    """
    CREATE TABLE calls (
        id               INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at       TEXT NOT NULL,
        story_id         TEXT NOT NULL,
        move_id          INTEGER NOT NULL,
        job              TEXT NOT NULL,
        model            TEXT NOT NULL,
        host             TEXT,
        prompt           TEXT NOT NULL,
        reply            TEXT NOT NULL DEFAULT '',
        tokens_in        INTEGER,
        tokens_out       INTEGER,
        cost_usd         REAL NOT NULL,
        cost_is_estimate INTEGER NOT NULL DEFAULT 1,
        duration_ms      INTEGER,
        status           TEXT NOT NULL CHECK (status IN ('started', 'ok', 'failed', 'stopped')),
        error            TEXT,
        saw_hidden       INTEGER NOT NULL
    ) STRICT;
    CREATE INDEX calls_created ON calls (created_at);

    CREATE TABLE timings (
        id                   INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at           TEXT NOT NULL,
        story_id             TEXT NOT NULL,
        move_id              INTEGER NOT NULL,
        model                TEXT NOT NULL,
        server_first_word_ms INTEGER,
        page_first_word_ms   INTEGER,
        total_ms             INTEGER
    ) STRICT;

    CREATE TABLE stories (
        id          TEXT PRIMARY KEY,
        last_opened TEXT NOT NULL
    ) STRICT;

    CREATE TABLE app_settings (
        key   TEXT PRIMARY KEY,
        value TEXT NOT NULL
    ) STRICT;
    """,
    # Each chat has its own model. Existing chats keep the one that was in use for all of them.
    """
    ALTER TABLE stories ADD COLUMN model TEXT;
    UPDATE app_settings SET key = 'default_model' WHERE key = 'narrator';
    UPDATE stories SET model =
        (SELECT json_extract(value, '$') FROM app_settings WHERE key = 'default_model');
    """,
    # Replies the player flagged, each with a copy of its text, because an unchosen version goes
    # away. They are here and not in the story file, which may be shared.
    """
    ALTER TABLE timings ADD COLUMN instructions TEXT NOT NULL DEFAULT '';
    CREATE TABLE flags (
        story_id     TEXT NOT NULL,
        turn_id      INTEGER NOT NULL,
        created_at   TEXT NOT NULL,
        note         TEXT NOT NULL,
        move         TEXT NOT NULL,
        reply        TEXT NOT NULL,
        version      INTEGER NOT NULL,
        model        TEXT NOT NULL,
        instructions TEXT NOT NULL,
        read_at      TEXT,
        PRIMARY KEY (story_id, turn_id)
    ) STRICT;
    """,
    # How long the checks took after the last word.
    """
    ALTER TABLE timings ADD COLUMN checks_ms INTEGER;
    """,
]


class AppDbTooNew(Exception):
    pass


class SpendingLimitReached(Exception):
    pass


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class AppDb:
    def __init__(self, path: Path) -> None:
        self._db = sqlite3.connect(path, isolation_level=None)
        self._db.execute("PRAGMA secure_delete = ON")  # deleted prompts leave no trace in the file
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > len(MIGRATIONS):
            self._db.close()
            raise AppDbTooNew("app.db was made by a newer version of the app.")
        if version == 1:
            # The first version left traces of old text in the file's free space. This drops them.
            self._db.execute("VACUUM")
        for number, script in enumerate(MIGRATIONS[version:], start=version + 1):
            self._db.executescript(f"BEGIN;{script};PRAGMA user_version = {number};COMMIT;")

    def close(self) -> None:
        self._db.close()

    # Settings

    def setting(self, key: str, default: Any) -> Any:
        row = self._db.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def set_setting(self, key: str, value: Any) -> None:
        self._db.execute(
            "INSERT INTO app_settings VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )

    # Spending

    def spent_this_month(self) -> float:
        month = _now()[:7]
        row = self._db.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM calls WHERE created_at >= ?", (month,)
        ).fetchone()
        return row[0]

    def reserve_call(
        self,
        *,
        limit_usd: float,
        worst_case_usd: float,
        story_id: str,
        move_id: int,
        job: str,
        model: str,
        prompt: str,
        saw_hidden: bool,
    ) -> int:
        """Record the call at its worst case before it is made, or refuse it.

        If the app dies mid-call, the worst case is what stays on the books.
        """
        self._db.execute("BEGIN IMMEDIATE")
        try:
            if worst_case_usd > 0 and self.spent_this_month() + worst_case_usd > limit_usd:
                raise SpendingLimitReached
            cursor = self._db.execute(
                "INSERT INTO calls (created_at, story_id, move_id, job, model, prompt, cost_usd, "
                "status, saw_hidden) VALUES (?, ?, ?, ?, ?, ?, ?, 'started', ?)",
                (_now(), story_id, move_id, job, model, prompt, worst_case_usd, saw_hidden),
            )
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def settle_call(
        self,
        call_id: int,
        *,
        status: str,
        reply: str,
        duration_ms: int,
        cost_usd: float | None = None,
        tokens_in: int | None = None,
        tokens_out: int | None = None,
        host: str | None = None,
        error: str | None = None,
    ) -> None:
        """Without a real cost, the reserved worst case stands."""
        self._db.execute(
            "UPDATE calls SET status = ?, "
            # A chat may be deleted while a call for it is still running.
            "reply = CASE story_id WHEN 'deleted' THEN '' ELSE ? END, "
            "duration_ms = ?, tokens_in = ?, "
            "tokens_out = ?, host = ?, error = ?, cost_usd = COALESCE(?, cost_usd), "
            "cost_is_estimate = ? WHERE id = ?",
            (
                *(status, reply, duration_ms, tokens_in, tokens_out, host, error),
                *(cost_usd, cost_usd is None, call_id),
            ),
        )

    # Timings

    def add_timing(
        self,
        story_id: str,
        move_id: int,
        model: str,
        first_word_ms: int | None,
        total_ms: int,
        instructions: str,
        checks_ms: int | None = None,
    ) -> None:
        self._db.execute(
            "INSERT INTO timings (created_at, story_id, move_id, model, server_first_word_ms, "
            "total_ms, instructions, checks_ms) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (_now(), story_id, move_id, model, first_word_ms, total_ms, instructions, checks_ms),
        )

    def set_page_timing(self, story_id: str, move_id: int, first_word_ms: int) -> None:
        self._db.execute(
            "UPDATE timings SET page_first_word_ms = ? WHERE id = "
            "(SELECT MAX(id) FROM timings WHERE story_id = ? AND move_id = ?)",
            (first_word_ms, story_id, move_id),
        )

    # Flags

    def flag(
        self,
        story_id: str,
        turn_id: int,
        *,
        move_id: int | None,
        note: str,
        move: str,
        reply: str,
        version: int,
    ) -> None:
        """Keep a reply that the player marked. Flagging it again changes the note."""
        row = self._db.execute(
            "SELECT model, instructions FROM timings WHERE story_id = ? AND move_id = ? "
            "ORDER BY id DESC LIMIT 1",
            (story_id, move_id),
        ).fetchone()
        model, instructions = row or ("", "")  # an opening, or a reply from another computer
        self._db.execute(
            "INSERT INTO flags VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL) "
            "ON CONFLICT (story_id, turn_id) DO UPDATE SET note = excluded.note, read_at = NULL",
            (story_id, turn_id, _now(), note, move, reply, version, model, instructions),
        )

    def unflag(self, story_id: str, turn_id: int) -> None:
        self._db.execute(
            "DELETE FROM flags WHERE story_id = ? AND turn_id = ?", (story_id, turn_id)
        )

    def flags(self, story_id: str) -> dict[int, str]:
        """The note of each flagged reply in a chat."""
        rows = self._db.execute("SELECT turn_id, note FROM flags WHERE story_id = ?", (story_id,))
        return dict(rows.fetchall())

    # Stories

    def touch_story(self, story_id: str, default_model: str) -> None:
        """Note that a chat was opened. The first time, it takes the default model for good."""
        self._db.execute(
            "INSERT INTO stories (id, last_opened, model) VALUES (?, ?, ?) "
            "ON CONFLICT (id) DO UPDATE SET last_opened = excluded.last_opened, "
            "model = COALESCE(model, excluded.model)",
            (story_id, _now(), default_model),
        )

    def story_model(self, story_id: str) -> str | None:
        row = self._db.execute("SELECT model FROM stories WHERE id = ?", (story_id,)).fetchone()
        return row[0] if row else None

    def set_story_model(self, story_id: str, model: str) -> None:
        self._db.execute("UPDATE stories SET model = ? WHERE id = ?", (model, story_id))

    def story_cost(self, story_id: str) -> float:
        return self._db.execute(
            "SELECT COALESCE(SUM(cost_usd), 0) FROM calls WHERE story_id = ?", (story_id,)
        ).fetchone()[0]

    def forget_story(self, story_id: str) -> None:
        """Remove what a chat said, and keep what it cost."""
        self._db.execute("BEGIN IMMEDIATE")
        try:
            self._db.execute(
                "UPDATE calls SET prompt = '', reply = '', story_id = 'deleted' WHERE story_id = ?",
                (story_id,),
            )
            self._db.execute(
                "UPDATE timings SET story_id = 'deleted' WHERE story_id = ?", (story_id,)
            )
            self._db.execute("DELETE FROM flags WHERE story_id = ?", (story_id,))
            self._db.execute("DELETE FROM stories WHERE id = ?", (story_id,))
            self._db.execute("COMMIT")
        except BaseException:
            if self._db.in_transaction:
                self._db.execute("ROLLBACK")
            raise

    def last_opened(self) -> dict[str, str]:
        rows: Sequence[tuple[str, str]] = self._db.execute(
            "SELECT id, last_opened FROM stories"
        ).fetchall()
        return dict(rows)

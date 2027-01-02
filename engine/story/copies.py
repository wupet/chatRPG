"""Backups of each story, and the trash. All of it stays in the player's own data folder.

backups/STORY/TIME-REASON.story   copies of a story, made while it is played and before big changes
trash/STORY.TIME.story            deleted chats, with the time they were deleted

The names say everything, so there is no list beside the files that could disagree with them.
"""

import logging
import os
import re
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, cast, get_args

from ..paths import DataFolder

log = logging.getLogger(__name__)

type Clock = Callable[[], datetime]
Reason = Literal["played", "upgrade", "restore", "damaged"]
"""Made while playing, before the format was upgraded, or before another backup was restored. The
last one is a file that couldn't be read when a backup took its place. It is kept as it was."""

BACKUP_EVERY = timedelta(minutes=10)
KEEP_NEWEST = 5
KEEP_DAYS = 7
KEEP_OTHERS = {"upgrade": 3, "restore": 3, "damaged": 1}
TRASH_DAYS = 30
DELETING = ".deleting"

_STAMP = "%Y%m%dT%H%M%S%fZ"
_BACKUP = re.compile(r"(\d{8}T\d{12}Z)-([a-z]+)")
_TRASHED = re.compile(r"(.+)\.(\d{8}T\d{12}Z)", re.DOTALL)


def utc_now() -> datetime:
    return datetime.now(UTC)


def _read_stamp(text: str) -> datetime:
    return datetime.strptime(text, _STAMP).replace(tzinfo=UTC)


@dataclass(frozen=True)
class Backup:
    path: Path
    made_at: datetime
    reason: Reason

    @property
    def id(self) -> str:
        return self.path.stem


@dataclass(frozen=True)
class Trashed:
    path: Path
    story_id: str
    deleted_at: datetime

    @property
    def id(self) -> str:
        return self.path.stem

    def days_left(self, now: datetime) -> int:
        """Counting the day that has begun, so the last one is 1."""
        left = self.deleted_at + timedelta(days=TRASH_DAYS) - now
        return max(left.days + (left % timedelta(days=1) > timedelta(0)), 0)


@dataclass(frozen=True)
class Glimpse:
    """What a copy holds, read without opening it as a story, which could upgrade it."""

    title: str
    world: str
    turn_count: int
    last_reply: str


def glimpse(path: Path) -> Glimpse | None:
    """Nothing if the file can't be read."""
    try:
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
            title, world = db.execute("SELECT title, pack_name FROM story").fetchone()
            first = db.execute("PRAGMA user_version").fetchone()[0] == 1  # it had one branch
            current = "SELECT id FROM branches" if first else "SELECT branch_id FROM story"
            rows = db.execute(
                f"""
                WITH RECURSIVE path (id, parent_id, kind, reply_text) AS (
                    SELECT id, parent_id, kind, reply_text FROM nodes
                    WHERE id = (SELECT head FROM branches WHERE id = ({current}))
                    UNION ALL
                    SELECT n.id, n.parent_id, n.kind, n.reply_text
                    FROM nodes n JOIN path p ON n.id = p.parent_id
                )
                SELECT kind, reply_text FROM path WHERE kind <> 'edit' ORDER BY id DESC
                """
            ).fetchall()
            return Glimpse(title, world, sum(kind == "turn" for kind, _ in rows), rows[0][1])
    except (sqlite3.Error, TypeError, IndexError):
        return None


def _put_aside(path: Path) -> None:
    if path.exists():
        path.chmod(0o600)  # Windows won't remove a read-only file
    path.unlink(missing_ok=True)


class Copies:
    def __init__(self, data: DataFolder, clock: Clock = utc_now) -> None:
        self._backups = data.backups
        self._trash = data.trash
        self._clock = clock

    # Backups

    def backups(self, story_id: str) -> list[Backup]:
        """Newest first."""
        found: list[Backup] = []
        for path in (self._backups / story_id).glob("*.story"):
            named = _BACKUP.fullmatch(path.stem)
            if named and named[2] in get_args(Reason):
                found.append(Backup(path, _read_stamp(named[1]), cast(Reason, named[2])))
        return sorted(found, key=lambda one: one.made_at, reverse=True)

    def backup(self, story_id: str, backup_id: str) -> Backup:
        for one in self.backups(story_id):
            if one.id == backup_id:
                return one
        raise FileNotFoundError(backup_id)

    def is_due(self, story_id: str) -> bool:
        made = [one.made_at for one in self.backups(story_id) if one.reason == "played"]
        # Not counting copies from the future, in case the computer's clock was wrong.
        return not any(timedelta(0) <= self._clock() - when < BACKUP_EVERY for when in made)

    def make(self, story_id: str, source: sqlite3.Connection, reason: Reason) -> None:
        """Copy an open story. The copy gets its name once it is whole."""

        def copy(part: Path) -> None:
            with closing(sqlite3.connect(part)) as target:
                source.backup(target)

        self._add(story_id, reason, copy)

    def keep_damaged(self, story_id: str, path: Path) -> None:
        self._add(story_id, "damaged", lambda part: shutil.copyfile(path, part))

    def _add(self, story_id: str, reason: Reason, copy: Callable[[Path], object]) -> None:
        folder = self._backups / story_id
        folder.mkdir(parents=True, exist_ok=True)
        for left in folder.glob("*.part*"):  # from a copy that was cut short
            left.unlink(missing_ok=True)
        part = folder / "new.part"
        try:
            copy(part)
            part.rename(self._unused(lambda stamp: folder / f"{stamp}-{reason}.story"))
        except BaseException:
            part.unlink(missing_ok=True)
            raise
        self._thin_out(story_id)

    def _unused(self, name: Callable[[str], Path]) -> Path:
        when = self._clock()
        while (path := name(when.strftime(_STAMP))).exists():
            when += timedelta(microseconds=1)
        return path

    def _thin_out(self, story_id: str) -> None:
        """Keep the newest few, and then one for each of the last days that it was played."""
        backups = self.backups(story_id)
        played = [one for one in backups if one.reason == "played"]
        days: dict[object, Backup] = {}
        for one in played:
            days.setdefault(one.made_at.astimezone().date(), one)
        keep = {one.id for one in (*played[:KEEP_NEWEST], *list(days.values())[:KEEP_DAYS])}
        for reason, number in KEEP_OTHERS.items():
            keep |= {one.id for one in [b for b in backups if b.reason == reason][:number]}
        for one in backups:
            if one.id not in keep:
                try:
                    one.path.unlink(missing_ok=True)
                except OSError as error:  # in use. The next copy tries again.
                    log.warning("An old backup couldn't be removed: %s", type(error).__name__)

    # Trash

    def trashed(self) -> list[Trashed]:
        """Newest first."""
        found: list[Trashed] = []
        for path in self._trash.glob("*.story"):
            if named := _TRASHED.fullmatch(path.stem):
                found.append(Trashed(path, named[1], _read_stamp(named[2])))
        return sorted(found, key=lambda one: one.deleted_at, reverse=True)

    def in_trash(self, trash_id: str) -> Trashed:
        for one in self.trashed():
            if one.id == trash_id:
                return one
        raise FileNotFoundError(trash_id)

    def days_left(self, one: Trashed) -> int:
        return one.days_left(self._clock())

    def expired(self) -> list[Trashed]:
        return [one for one in self.trashed() if self.days_left(one) == 0]

    def put_in_trash(self, story_id: str, path: Path) -> None:
        """One step, so a crash leaves the chat either in the list or in the trash."""
        target = self._unused(lambda stamp: self._trash / f"{story_id}.{stamp}.story")
        path.rename(target)
        _move_journal(path, target)

    def take_out(self, one: Trashed, target: Path) -> None:
        if target.exists():
            raise FileExistsError(target)
        one.path.rename(target)
        _move_journal(one.path, target)

    def begin_removing(self, one: Trashed) -> None:
        """From here on it is gone for the player. A crash is finished at the next start."""
        one.path.rename(one.path.with_suffix(DELETING))

    def adopt_old_removals(self, stories: Path) -> None:
        """Before there was a trash, deleted chats waited beside the others to be removed."""
        for path in stories.glob(f"*{DELETING}"):
            target = self._unused(
                lambda stamp, path=path: self._trash / f"{path.stem}.{stamp}.story"
            )
            path.rename(target.with_suffix(DELETING))

    def removing(self) -> list[tuple[str, Path]]:
        """The story and file of each removal that hasn't finished."""
        found: list[tuple[str, Path]] = []
        for path in self._trash.glob(f"*{DELETING}"):
            if named := _TRASHED.fullmatch(path.stem):
                found.append((named[1], path))
        return found

    def finish_removing(self, story_id: str, path: Path, *, backups_too: bool) -> None:
        """The file goes last. Until then, the next start knows that there is more to do."""
        folder = self._backups / story_id
        if backups_too and folder.is_dir():
            for file in folder.iterdir():
                _put_aside(file)
            folder.rmdir()
        _put_aside(path.with_name(f"{path.with_suffix('.story').name}-journal"))
        _put_aside(path)


def _move_journal(old: Path, new: Path) -> None:
    """Only a damaged story still has one. SQLite needs it to have the name of its file."""
    journal = old.with_name(f"{old.name}-journal")
    if journal.exists():
        os.replace(journal, new.with_name(f"{new.name}-journal"))

"""The folder of story files. Every open story is held once, so all requests share it."""

import os
import re
import secrets
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

from ..packs import Pack
from ..paths import DataFolder
from ..settings import StorySettings
from .copies import Clock, Copies, Reason, utc_now
from .file import StoryDamaged, StoryError, StoryFile, StoryTooNew

RESTORING = ".restoring"
LOST_IDS = 1000  # more than can be played between two backups


class Library:
    def __init__(self, data: DataFolder, clock: Clock = utc_now) -> None:
        self._folder = data.stories
        self.copies = Copies(data, clock)
        self._open: dict[str, StoryFile] = {}
        for left in self._folder.glob(f"*{RESTORING}*"):  # from a restore that was cut short
            left.unlink(missing_ok=True)

    def ids(self) -> list[str]:
        return [path.stem for path in self._folder.glob("*.story")]

    def get(self, story_id: str) -> StoryFile:
        # Only names that are really in the folder count, so an ID can't point outside it.
        if story_id not in self.ids():
            if gone := self._open.pop(story_id, None):
                gone.close()
            raise FileNotFoundError(story_id)
        if story_id not in self._open:
            self._open[story_id] = StoryFile.open(
                self._folder / f"{story_id}.story",
                before_upgrade=lambda db: self.copies.make(story_id, db, "upgrade"),
            )
        return self._open[story_id]

    def back_up(self, story_id: str, reason: Reason) -> None:
        story = self.get(story_id)
        story.copy_with(lambda db: self.copies.make(story_id, db, reason))

    def restore(self, story_id: str, backup_id: str) -> None:
        """Put a backup in the story's place. The story as it is now becomes a backup first.

        Everything happens on a copy until the last step, so a problem on the way changes nothing.
        """
        backup = self.copies.backup(story_id, backup_id)
        if story_id not in self.ids():
            raise FileNotFoundError(story_id)
        path = self._folder / f"{story_id}.story"
        fresh = path.with_suffix(RESTORING)
        try:
            shutil.copyfile(backup.path, fresh)
            story = StoryFile.open(fresh)  # refuses a damaged one, and upgrades an old one
            try:
                story.skip_ids(self._set_aside(story_id, path))
            finally:
                story.close()
            path.with_name(f"{path.name}-journal").unlink(missing_ok=True)
            os.replace(fresh, path)
        finally:
            fresh.unlink(missing_ok=True)
            fresh.with_name(f"{fresh.name}-journal").unlink(missing_ok=True)

    def _set_aside(self, story_id: str, path: Path) -> dict[str, int]:
        """Back up the story as it is, close it, and say which numbers it has used."""
        try:
            story = self.get(story_id)
            used = story.last_ids()
            self.back_up(story_id, "restore")
        except (StoryDamaged, StoryTooNew, sqlite3.DatabaseError, ValueError):
            self.copies.keep_damaged(story_id, path)
            used = self._guess_ids(story_id)
        if open_one := self._open.pop(story_id, None):
            open_one.close()
        return used

    def _guess_ids(self, story_id: str) -> dict[str, int]:
        """The story can't say, so go well past what its backups have used."""
        used: dict[str, int] = {}
        for backup in self.copies.backups(story_id):
            try:
                with closing(sqlite3.connect(f"{backup.path.as_uri()}?mode=ro", uri=True)) as db:
                    rows = db.execute("SELECT name, seq FROM sqlite_sequence").fetchall()
            except sqlite3.Error:
                continue
            for table, last in rows:
                used[table] = max(used.get(table, 0), last + LOST_IDS)
        return used

    def delete(self, story_id: str) -> None:
        """Move a story to the trash."""
        if story_id not in self.ids():
            raise FileNotFoundError(story_id)
        if story := self._open.pop(story_id, None):
            story.close()
        self.copies.put_in_trash(story_id, self._folder / f"{story_id}.story")

    def undelete(self, trash_id: str) -> None:
        one = self.copies.in_trash(trash_id)
        self.copies.take_out(one, self._folder / f"{one.story_id}.story")

    def names(self, pack_id: str) -> set[str]:
        """The names already used by chats in one world."""
        found: set[str] = set()
        for story_id in self.ids():
            try:
                info = self.get(story_id).info()
            except (StoryError, sqlite3.Error, OSError):
                continue
            if info.pack_id == pack_id:
                found.add(info.title)
        return found

    def create(self, pack: Pack, chosen: StorySettings | None = None) -> tuple[str, StoryFile]:
        name = re.sub(r"[^a-z0-9]+", "-", pack.about.name.lower()).strip("-") or "story"
        story_id = f"{name}-{secrets.token_hex(4)}"
        story = StoryFile.create(
            self._folder / f"{story_id}.story",
            title=pack.suggest_name(self.names(pack.about.id)),
            pack_id=pack.about.id,
            pack_name=pack.about.name,
            pack_version=pack.about.version,
            opening=pack.opening,
            events=pack.starting_events(chosen),
        )
        self._open[story_id] = story
        return story_id, story

    def close(self) -> None:
        for story in self._open.values():
            story.close()
        self._open.clear()

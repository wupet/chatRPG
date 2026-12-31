"""The folder of story files. Every open story is held once, so all requests share it."""

import re
import secrets
import sqlite3
from pathlib import Path

from ..packs import Pack
from ..settings import StorySettings
from .file import StoryError, StoryFile

DELETING = ".deleting"


class Library:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        self._open: dict[str, StoryFile] = {}

    def ids(self) -> list[str]:
        return [path.stem for path in self._folder.glob("*.story")]

    def get(self, story_id: str) -> StoryFile:
        # Only names that are really in the folder count, so an ID can't point outside it.
        if story_id not in self.ids():
            if gone := self._open.pop(story_id, None):
                gone.close()
            raise FileNotFoundError(story_id)
        if story_id not in self._open:
            self._open[story_id] = StoryFile.open(self._folder / f"{story_id}.story")
        return self._open[story_id]

    def delete(self, story_id: str) -> None:
        """Set the file aside in one step, so a crash can't leave half a deletion.

        The caller clears the call log, then `finish_deleting` removes the file for good.
        """
        if story_id not in self.ids():
            raise FileNotFoundError(story_id)
        if story := self._open.pop(story_id, None):
            story.close()
        path = self._folder / f"{story_id}.story"
        path.rename(path.with_suffix(DELETING))

    def deleting(self) -> list[str]:
        return [path.stem for path in self._folder.glob(f"*{DELETING}")]

    def finish_deleting(self, story_id: str) -> None:
        (self._folder / f"{story_id}.story-journal").unlink(missing_ok=True)
        path = self._folder / f"{story_id}{DELETING}"
        if path.exists():
            path.chmod(0o600)  # Windows won't remove a read-only file
        path.unlink(missing_ok=True)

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

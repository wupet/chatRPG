"""The folder of story files. Every open story is held once, so all requests share it."""

import re
import secrets
from pathlib import Path

from ..packs import Pack
from .file import StoryFile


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

    def create(self, pack: Pack) -> tuple[str, StoryFile]:
        name = re.sub(r"[^a-z0-9]+", "-", pack.about.name.lower()).strip("-") or "story"
        story_id = f"{name}-{secrets.token_hex(4)}"
        story = StoryFile.create(
            self._folder / f"{story_id}.story",
            title=pack.about.name,
            pack_id=pack.about.id,
            pack_name=pack.about.name,
            pack_version=pack.about.version,
            opening=pack.opening,
            events=pack.starting_events(),
        )
        self._open[story_id] = story
        return story_id, story

    def close(self) -> None:
        for story in self._open.values():
            story.close()
        self._open.clear()

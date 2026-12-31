"""World packs: folders of text that hold everything specific to one world."""

from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from .state.events import DetailAdded, Event, Hardness, SettingChanged, Visibility

COVER_TYPES = {
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

# The shapes the page can draw when a world has no cover of its own.
Motif = Literal["arches", "leaves", "orbits", "peaks", "rays", "threads", "waves", "windows"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PackFact(_Strict):
    id: str
    text: str
    visibility: Visibility = "visible"
    known_by: tuple[str, ...] = ()
    hardness: Hardness = "firm"


class SuggestedSettings(_Strict):
    play_style: Literal["roleplay", "story"] | None = None
    world_rules: Hardness | None = None
    chance: bool | None = None


class PackFile(_Strict):
    id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    version: str
    author: str = ""
    license: str = ""
    summary: str
    tags: list[Annotated[str, Field(min_length=1, max_length=30)]] = []
    description: str = ""
    tone: str = ""
    content_notes: list[str] = []
    suggested_settings: SuggestedSettings = SuggestedSettings()
    chat_names: list[Annotated[str, Field(min_length=1, max_length=80)]] = []
    cover_motif: Motif | None = None
    facts: list[PackFact] = []


class PackCharacter(_Strict):
    """Someone a player may read about before starting. Anything private is a secret."""

    id: str
    name: str
    about: str


class ClueNeeds(_Strict):
    present: list[str] = []
    draw: Literal["not_failed"] | None = None


class PackClue(_Strict):
    id: str
    text: str
    found_by: str
    needs: ClueNeeds = ClueNeeds()


class PackSecret(_Strict):
    """Checked when the pack loads. Nothing uses it until the reveal step exists."""

    id: str
    truth: str
    known_by: list[str] = []
    revealed_after: Annotated[list[str], Field(min_length=1)]
    clues: Annotated[list[PackClue], Field(min_length=1)]

    @model_validator(mode="after")
    def clues_exist(self) -> Self:
        if not set(self.revealed_after) <= {clue.id for clue in self.clues}:
            raise ValueError(f"secret {self.id} is revealed after a clue it doesn't have")
        return self


_characters = TypeAdapter(list[PackCharacter])
_secrets = TypeAdapter(list[PackSecret])


@dataclass(frozen=True)
class Pack:
    about: PackFile
    style: str
    opening: str
    characters: list[PackCharacter]
    secrets: list[PackSecret]
    cover: Path | None

    def starting_events(self) -> list[Event]:
        """Copied into the story, so editing a pack never changes a running one."""
        events: list[Event] = [SettingChanged(key="style", value=self.style)]
        events += [
            DetailAdded(
                fact_id=fact.id,
                text=fact.text,
                visibility=fact.visibility,
                known_by=fact.known_by,
                hardness=fact.hardness,
                source="pack",
            )
            for fact in self.about.facts
        ]
        return events

    def suggest_name(self, taken: set[str]) -> str:
        """A name from the opening scene that no other chat in this world has."""
        names = self.about.chat_names or [self.about.name]
        for name in names:
            if name not in taken:
                return name
        number = 2
        while f"{names[0]} {number}" in taken:
            number += 1
        return f"{names[0]} {number}"


def load_pack(folder: Path) -> Pack:
    def read(name: str) -> Any:
        path = folder / name
        return yaml.safe_load(path.read_text("utf-8")) if path.is_file() else []

    covers = [folder / f"cover{suffix}" for suffix in COVER_TYPES]
    return Pack(
        about=PackFile.model_validate(read("world.yaml")),
        style=(folder / "style.md").read_text("utf-8").strip(),
        opening=(folder / "opening.md").read_text("utf-8").strip(),
        characters=_characters.validate_python(read("characters.yaml")),
        secrets=_secrets.validate_python(read("secrets.yaml")),
        cover=next((path for path in covers if path.is_file()), None),
    )


def load_packs(folder: Path) -> dict[str, Pack]:
    packs = [load_pack(path.parent) for path in sorted(folder.glob("*/world.yaml"))]
    return {pack.about.id: pack for pack in packs}

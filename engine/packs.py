"""World packs: folders of text that hold everything specific to one world."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from .settings import (
    Choice,
    Label,
    Notes,
    Paragraph,
    PlayerCharacter,
    Short,
    StorySettings,
    dump_choices,
    setting_events,
)
from .state.events import (
    CharacterAdded,
    DetailAdded,
    Event,
    Hardness,
    SettingChanged,
    Visibility,
)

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
    # Who knows it: characters by their ID, "others" for everybody but the player's character, or
    # "nobody". Empty means everybody. The narrator gets every visible fact either way.
    # Who knows it: characters by their ID, "others" for everybody but the player's character, or
    # "nobody". Empty means everybody. The narrator gets every visible fact either way.
    known_by: tuple[str, ...] = ()
    hardness: Hardness = "firm"


class SuggestedSettings(_Strict):
    play_style: Literal["roleplay", "story"] | None = None
    world_rules: Hardness | None = None
    chance: bool | None = None
    length: str | None = None
    description: str | None = None
    inner_voice: str | None = None


# A name from genres.yaml or tags.yaml, or the world's own, with its meaning.
type LabelOrName = Label | Short


class PackFile(_Strict):
    id: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$")]
    name: Annotated[str, Field(min_length=1, max_length=80)]
    version: str
    author: str = ""
    license: str = ""
    summary: str
    genre: LabelOrName | None = None
    more_genres: list[LabelOrName] = []
    tags: list[LabelOrName] = []
    blend: Paragraph = ""
    choices: tuple[Choice, ...] = ()
    # Choices that earlier versions of this world asked. In older chats, the answer becomes a note.
    dropped_choices: tuple[str, ...] = ()
    # For the storyteller. The player reads them, can change them, and has the last word.
    notes: Notes = ""
    description: str = ""
    tone: str = ""
    content_notes: list[str] = []
    suggested_settings: SuggestedSettings = SuggestedSettings()
    chat_names: list[Annotated[str, Field(min_length=1, max_length=80)]] = []
    cover_motif: Motif | None = None
    facts: list[PackFact] = []


class PackCharacter(_Strict):
    """Someone in the world. A player may read the name and `about` before starting.

    The rest tells the narrator how to play them. It never reaches the page. Anything that would
    spoil the story is a secret and doesn't belong here, because the narrator sees all of this.
    """

    id: str
    name: str
    about: str
    voice: str = ""
    wants: str = ""
    opinions: str = ""
    attitude: str = ""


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
_protagonists = TypeAdapter(list[PlayerCharacter])
_secrets = TypeAdapter(list[PackSecret])


_labels = TypeAdapter(list[Label])


@dataclass(frozen=True)
class Catalogue:
    """The genres and tags that come with the app, with what they mean."""

    genres: list[Label]
    tags: list[Label]


def load_catalogue(folder: Path) -> Catalogue:
    def read(name: str) -> list[Label]:
        path = folder / name
        found: Any = yaml.safe_load(path.read_text("utf-8")) if path.is_file() else []
        return _labels.validate_python(found)

    return Catalogue(read("genres.yaml"), read("tags.yaml"))


def _named(wanted: LabelOrName, known: list[Label]) -> Label:
    if isinstance(wanted, Label):
        return wanted
    return next((one for one in known if one.name == wanted), Label(name=wanted))


@dataclass(frozen=True)
class Pack:
    about: PackFile
    settings: StorySettings
    style: str
    opening: str
    characters: list[PackCharacter]
    secrets: list[PackSecret]
    protagonists: list[PlayerCharacter]
    """Characters to play as, made for this world. The first one is suggested."""
    cover: Path | None

    def labels(self) -> list[str]:
        """What the world's card shows: its genres, then its tags."""
        chosen = self.settings
        first = [chosen.genre] if chosen.genre else []
        return [label.name for label in (*first, *chosen.more_genres, *chosen.tags)]

    def starting_events(self, chosen: StorySettings | None = None) -> list[Event]:
        """Copied into the story, so editing a pack never changes a running one."""
        chosen = (chosen or self.settings).check_choices(self.about.choices)
        events: list[Event] = [
            SettingChanged(key="style", value=self.style),
            SettingChanged(key="tone", value=self.about.tone),
            SettingChanged(key="author_notes", value=json.dumps(self.about.notes)),
            dump_choices(self.about.choices),
            *setting_events(chosen),
        ]
        events += [
            CharacterAdded(character_id=who.id, **who.model_dump(exclude={"id"}))
            for who in self.characters
        ]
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


def _suggested(
    about: PackFile, catalogue: Catalogue, protagonists: list[PlayerCharacter]
) -> StorySettings:
    options = about.suggested_settings.model_dump(
        include={"length", "description", "inner_voice", "world_rules"}, exclude_none=True
    )
    return StorySettings(
        genre=_named(about.genre, catalogue.genres) if about.genre else None,
        more_genres=tuple(_named(one, catalogue.genres) for one in about.more_genres),
        tags=tuple(_named(one, catalogue.tags) for one in about.tags),
        blend=about.blend,
        guidance=about.notes,
        character=protagonists[0] if protagonists else PlayerCharacter(),
        **options,
    ).check_choices(about.choices)


def load_pack(folder: Path, catalogue: Catalogue | None = None) -> Pack:
    def read(name: str) -> Any:
        path = folder / name
        return yaml.safe_load(path.read_text("utf-8")) if path.is_file() else []

    covers = [folder / f"cover{suffix}" for suffix in COVER_TYPES]
    about = PackFile.model_validate(read("world.yaml"))
    protagonists = _protagonists.validate_python(read("protagonists.yaml"))
    return Pack(
        about=about,
        settings=_suggested(about, catalogue or load_catalogue(folder.parent), protagonists),
        style=(folder / "style.md").read_text("utf-8").strip(),
        opening=(folder / "opening.md").read_text("utf-8").strip(),
        characters=_characters.validate_python(read("characters.yaml")),
        secrets=_secrets.validate_python(read("secrets.yaml")),
        protagonists=protagonists,
        cover=next((path for path in covers if path.is_file()), None),
    )


def load_packs(folder: Path) -> dict[str, Pack]:
    catalogue = load_catalogue(folder)
    packs = [load_pack(path.parent, catalogue) for path in sorted(folder.glob("*/world.yaml"))]
    return {pack.about.id: pack for pack in packs}

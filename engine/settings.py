"""Story settings: what a player can adjust, and what each choice tells the narrator.

They are saved as events, so they follow undo and branches. The choices themselves are data, in
settings.yaml here, in the genre and tag files beside the worlds, and in each world.
"""

import json
from collections.abc import Collection, Mapping
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Self

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    TypeAdapter,
    model_validator,
)

from .state.events import SettingChanged

FILE = Path(__file__).with_name("settings.yaml")

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Sentence = Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)]
Paragraph = Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)]
Notes = Annotated[str, StringConstraints(strip_whitespace=True, max_length=6000)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Option(_Strict):
    id: str
    name: str
    about: str = ""
    narrator: str = ""


class Choice(_Strict):
    """One question with a fixed list of answers. The engine has some, and worlds add their own."""

    id: Annotated[str, Field(pattern=r"^[a-z0-9_-]+$")]
    name: str
    about: str = ""
    default: str
    options: Annotated[tuple[Option, ...], Field(min_length=2)]

    @model_validator(mode="after")
    def default_exists(self) -> Self:
        self.option(self.default)
        return self

    def option(self, option_id: str) -> Option:
        for option in self.options:
            if option.id == option_id:
                return option
        raise ValueError(f"{self.id} has no option {option_id}")


class Label(_Strict):
    """A genre or a tag, with what it means here in plain words."""

    name: Short
    meaning: Sentence = ""
    # What kind of tag it is, such as a trope, a setting or a tone. Any word will do.
    type: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)] = ""


class PlayerCharacter(_Strict):
    """Who the player's character is, in the player's words. All of it is optional.

    A story has its own copy. The player's library and the worlds hold the ones to copy from.
    """

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=80)] = ""
    about: Paragraph = ""
    abilities: Paragraph = ""
    personality: Paragraph = ""
    goals: Paragraph = ""
    background: Paragraph = ""
    speech: Paragraph = ""

    def told(self) -> str:
        parts = {
            "Name": self.name,
            "Who they are": self.about,
            "What they can do": self.abilities,
            "Personality": self.personality,
            "Goals": self.goals,
            "Background": self.background,
            "Way of speaking": self.speech,
        }
        return "\n".join(f"- {name}: {text}" for name, text in parts.items() if text)


Choices = TypeAdapter(tuple[Choice, ...])


@cache
def built_in() -> dict[str, Choice]:
    found = Choices.validate_python(yaml.safe_load(FILE.read_text("utf-8")))
    return {choice.id: choice for choice in found}


def _known(choice_id: str) -> Any:
    return AfterValidator(lambda value: built_in()[choice_id].option(value).id)


class StorySettings(_Strict):
    genre: Label | None = None
    more_genres: Annotated[tuple[Label, ...], Field(max_length=5)] = ()
    tags: Annotated[tuple[Label, ...], Field(max_length=15)] = ()
    blend: Paragraph = ""
    length: Annotated[str, _known("length")] = "natural"
    description: Annotated[str, _known("description")] = "balanced"
    inner_voice: Annotated[str, _known("inner_voice")] = "light"
    # How strictly the record holds against the player's own moves.
    world_rules: Annotated[str, _known("world_rules")] = "firm"
    character: PlayerCharacter = PlayerCharacter()
    # Notes for the storyteller. They start as the author's, and the player can change them.
    guidance: Notes = ""
    # The world's own choices: which option was picked for each.
    choices: dict[str, str] = {}

    def check_choices(self, offered: tuple[Choice, ...]) -> Self:
        """Every choice the world offers has a valid answer, and there are no others."""
        known = {choice.id: choice for choice in offered}
        for choice_id, option_id in self.choices.items():
            if choice_id not in known:
                raise ValueError(f"This world has no choice {choice_id}")
            known[choice_id].option(option_id)
        answers = {c.id: self.choices.get(c.id, c.default) for c in offered}
        return self.model_copy(update={"choices": answers})


def read_settings(saved: Mapping[str, str]) -> StorySettings:
    """Anything an older story never recorded has its default."""
    found = {key: json.loads(saved[key]) for key in StorySettings.model_fields if key in saved}
    if "inner_voice" not in found and saved.get("player_control") == '"strict"':
        found["inner_voice"] = "off"  # from a setting that is gone, where strict meant this too
    return StorySettings.model_validate(found)


def known_settings(saved: Mapping[str, Any]) -> StorySettings:
    """Settings that were saved whole, without the ones that have since been removed."""
    return StorySettings.model_validate(
        {key: value for key, value in saved.items() if key in StorySettings.model_fields}
    )


def notes_by_author(saved: Mapping[str, str]) -> tuple[str, str]:
    """The notes for the storyteller, split into the lines the world came with and the player's."""
    notes = read_settings(saved).guidance
    given = {line.strip() for line in json.loads(saved.get("author_notes", '""')).splitlines()}
    lines = [line for line in notes.splitlines() if line.strip()]
    return (
        "\n".join(line for line in lines if line.strip() in given),
        "\n".join(line for line in lines if line.strip() not in given),
    )


def drop_choices(saved: Mapping[str, str], dropped: Collection[str]) -> Mapping[str, str]:
    """Settings of an older chat, where its world has since stopped asking some of its choices.

    What the player had chosen becomes a line in the notes, in the words they chose it by.
    """
    offered = offered_choices(saved)
    gone = [choice for choice in offered if choice.id in dropped]
    if not gone:
        return saved
    answers: dict[str, str] = json.loads(saved.get("choices", "{}"))
    lines = [json.loads(saved.get("guidance", '""'))]
    for choice in gone:
        chosen = choice.option(answers.pop(choice.id, choice.default))
        lines.append(f"{choice.name} {chosen.name}. {chosen.about}".strip())
    return {
        **saved,
        "world_choices": dump_choices(tuple(c for c in offered if c not in gone)).value,
        "choices": json.dumps(answers),
        "guidance": json.dumps("\n".join(line for line in lines if line), ensure_ascii=False),
    }


def offered_choices(saved: Mapping[str, str]) -> tuple[Choice, ...]:
    return Choices.validate_json(saved.get("world_choices", "[]"))


def setting_events(new: StorySettings, old: StorySettings | None = None) -> list[SettingChanged]:
    """One event for each setting that differs."""
    after = new.model_dump(mode="json")
    before = old.model_dump(mode="json") if old else {}
    return [
        SettingChanged(key=key, value=json.dumps(value, ensure_ascii=False))
        for key, value in after.items()
        if old is None or before[key] != value
    ]


def dump_choices(offered: tuple[Choice, ...]) -> SettingChanged:
    return SettingChanged(key="world_choices", value=Choices.dump_json(offered).decode())

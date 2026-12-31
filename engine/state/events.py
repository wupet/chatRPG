"""Every kind of state change a story can record.

This package is pure: no files, no network, and no imports from the rest of the engine.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Visibility = Literal["visible", "hidden"]
Hardness = Literal["loose", "firm", "hard"]


class _Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class DetailAdded(_Event):
    type: Literal["detail_added"] = "detail_added"
    fact_id: str
    text: str
    visibility: Visibility = "visible"
    known_by: tuple[str, ...] = ()
    hardness: Hardness = "firm"
    source: str


class CharacterAdded(_Event):
    """Someone in the story. Everything after `about` is for the narrator, to be shown in how
    they behave. It isn't secret, but the page never shows it.
    """

    type: Literal["character_added"] = "character_added"
    character_id: str
    name: str
    about: str
    voice: str = ""
    wants: str = ""
    opinions: str = ""
    attitude: str = ""


class SettingChanged(_Event):
    type: Literal["setting_changed"] = "setting_changed"
    key: str
    value: str


type Event = Annotated[DetailAdded | CharacterAdded | SettingChanged, Field(discriminator="type")]

# The version each type is written with today. When a payload changes shape, raise the number
# and teach `load_event` to upgrade the older one.
VERSIONS: dict[str, int] = {"detail_added": 1, "character_added": 1, "setting_changed": 1}

_adapter: TypeAdapter[DetailAdded | CharacterAdded | SettingChanged] = TypeAdapter(Event)


class UnknownEvent(ValueError):
    """The story holds an event that this version of the engine can't read."""


def dump_event(event: Event) -> tuple[str, int, dict[str, Any]]:
    return event.type, VERSIONS[event.type], event.model_dump(mode="json", exclude={"type"})


def load_event(type_: str, version: int, payload: dict[str, Any]) -> Event:
    if VERSIONS.get(type_) != version:
        raise UnknownEvent(f"{type_} version {version}")
    return _adapter.validate_python({**payload, "type": type_})

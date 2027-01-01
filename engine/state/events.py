"""Every kind of state change a story can record.

This package is pure: no files, no network, and no imports from the rest of the engine.
"""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

Visibility = Literal["visible", "hidden"]
Hardness = Literal["loose", "firm", "hard"]
EntityKind = Literal["person", "place", "item"]
DetailKind = Literal["trait", "event", "relationship"]
ClaimKind = Literal["name", "promise", "plan", "personal", "other"]

# Who knows something is a list of people. An empty list means everybody.
YOU = "you"  # the player's character, who is always there and never added
OTHERS = "others"  # everybody but the player's character


class _Event(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class _Shown(_Event):
    """Something that a turn showed. Code fills in who could perceive it."""

    turn: int | None = None
    """The turn it comes from. Empty means the step that holds the event."""
    words: str = ""
    """The words of the story that it was taken from."""
    known_by: tuple[str, ...] = ()


class DetailAdded(_Shown):
    type: Literal["detail_added"] = "detail_added"
    fact_id: str
    text: str
    visibility: Visibility = "visible"
    hardness: Hardness = "firm"
    source: str
    about: tuple[str, ...] = ()
    kind: DetailKind = "trait"
    disputed: bool = False
    """The player's move said so, and something their character doesn't know says otherwise. The
    page shows it like any other, because a difference would give that away."""


class DetailEnded(_Event):
    type: Literal["detail_ended"] = "detail_ended"
    fact_id: str
    why: Literal["changed", "overruled", "corrected"]
    """It changed in the story, the player's move went against it, or the player corrected it."""


class EntityAdded(_Shown):
    """A person, a place or a thing that the story brought in."""

    type: Literal["entity_added"] = "entity_added"
    entity_id: str
    kind: EntityKind
    name: str
    proper: bool = False
    """Whether it is a name, and not a description such as "the man in the grey coat"."""


class EntityNamed(_Shown):
    type: Literal["entity_named"] = "entity_named"
    entity_id: str
    name: str
    proper: bool = True


class EntitiesJoined(_Shown):
    """The story showed openly that two cards are the same. Nothing may suggest it before that."""

    type: Literal["entities_joined"] = "entities_joined"
    kept: str
    other: str


class EntitiesSeparated(_Event):
    type: Literal["entities_separated"] = "entities_separated"
    other: str


class SceneSet(_Shown):
    """Where a turn ends and who was there during it."""

    type: Literal["scene_set"] = "scene_set"
    place: str = ""
    present: tuple[str, ...] = ()


class Mentioned(_Shown):
    """People of the world whose names came up, so that the player has heard of them."""

    type: Literal["mentioned"] = "mentioned"
    people: tuple[str, ...]


class ItemMoved(_Shown):
    type: Literal["item_moved"] = "item_moved"
    item_id: str
    holder: str = ""
    """A person or a place. Empty means that it is gone."""


class StatusSet(_Shown):
    type: Literal["status_set"] = "status_set"
    entity_id: str
    text: str
    can_act: bool


class AgeNoted(_Shown):
    """A sign of somebody's age. All of them are kept, because one under 18 is never cleared by
    another."""

    type: Literal["age_noted"] = "age_noted"
    entity_id: str
    text: str
    under_18: bool
    said: bool = False
    corrected: bool = False
    """The player put it right. Only this shows from then on, and the earlier signs still count."""


class CounterSet(_Shown):
    type: Literal["counter_set"] = "counter_set"
    owner: str
    name: str
    value: str


class WantShown(_Shown):
    type: Literal["want_shown"] = "want_shown"
    entity_id: str
    text: str
    said: bool = False


class ClaimMade(_Shown):
    """Somebody said this. That they said it is true, and nothing more. `known_by` heard it."""

    type: Literal["claim_made"] = "claim_made"
    claim_id: str
    by: str
    text: str
    kind: ClaimKind = "other"
    about: tuple[str, ...] = ()


class ClaimRemoved(_Event):
    type: Literal["claim_removed"] = "claim_removed"
    claim_id: str


class Overheard(_Shown):
    """Words that not everybody present could hear or see. `known_by` did."""

    type: Literal["overheard"] = "overheard"


class Learned(_Event):
    """Somebody finds out a recorded thing that they didn't know. `ref` is the line it stands on."""

    type: Literal["learned"] = "learned"
    turn: int | None = None
    ref: str
    who: tuple[str, ...]


class PassageOverruled(_Event):
    """Words in a reply that lost to what was recorded. Later prompts read `instead`."""

    type: Literal["passage_overruled"] = "passage_overruled"
    turn: int | None = None
    words: str
    instead: str


class TurnRecorded(_Event):
    """This turn was read for what it shows. Without it, the page offers to do that."""

    type: Literal["turn_recorded"] = "turn_recorded"
    turn: int | None = None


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


type _AnyEvent = (
    DetailAdded
    | DetailEnded
    | CharacterAdded
    | SettingChanged
    | EntityAdded
    | EntityNamed
    | EntitiesJoined
    | EntitiesSeparated
    | SceneSet
    | Mentioned
    | ItemMoved
    | StatusSet
    | AgeNoted
    | CounterSet
    | WantShown
    | ClaimMade
    | ClaimRemoved
    | Overheard
    | Learned
    | PassageOverruled
    | TurnRecorded
)
type Event = Annotated[_AnyEvent, Field(discriminator="type")]

# The version each type is written with today. When a payload changes shape, raise the number
# and teach `load_event` to upgrade the older one. A new field with a default needs neither.
VERSIONS: dict[str, int] = {
    "detail_added": 1,
    "detail_ended": 1,
    "character_added": 1,
    "setting_changed": 1,
    "entity_added": 1,
    "entity_named": 1,
    "entities_joined": 1,
    "entities_separated": 1,
    "scene_set": 1,
    "mentioned": 1,
    "item_moved": 1,
    "status_set": 1,
    "age_noted": 1,
    "counter_set": 1,
    "want_shown": 1,
    "claim_made": 1,
    "claim_removed": 1,
    "overheard": 1,
    "learned": 1,
    "passage_overruled": 1,
    "turn_recorded": 1,
}

_adapter: TypeAdapter[Any] = TypeAdapter(Event)


class UnknownEvent(ValueError):
    """The story holds an event that this version of the engine can't read."""


def dump_event(event: Event) -> tuple[str, int, dict[str, Any]]:
    return event.type, VERSIONS[event.type], event.model_dump(mode="json", exclude={"type"})


def load_event(type_: str, version: int, payload: dict[str, Any]) -> Event:
    if VERSIONS.get(type_) != version:
        raise UnknownEvent(f"{type_} version {version}")
    return _adapter.validate_python({**payload, "type": type_})

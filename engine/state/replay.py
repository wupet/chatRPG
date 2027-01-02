"""Current state is never stored. It is what replaying the events gives you."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, fields
from types import MappingProxyType
from typing import Any

from .events import (
    AgeNoted,
    CharacterAdded,
    ClaimMade,
    ClaimRemoved,
    CounterSet,
    DetailAdded,
    DetailEnded,
    EntitiesJoined,
    EntitiesSeparated,
    EntityAdded,
    EntityKind,
    EntityNamed,
    Event,
    ItemMoved,
    Learned,
    Mentioned,
    Overheard,
    PassageOverruled,
    SceneSet,
    SettingChanged,
    StatusSet,
    TurnRecorded,
    WantShown,
)


@dataclass(frozen=True)
class Entity:
    """A card: somebody, somewhere or something that the story knows by a name."""

    id: str
    kind: EntityKind
    name: str
    proper: bool
    turn: int
    named_at: int
    earlier_names: tuple[str, ...] = ()


def _empty() -> Any:
    return MappingProxyType(dict[Any, Any]())


@dataclass(frozen=True)
class State:
    """Everything carries the turn it came from, in `turn`, once it is in here."""

    details: Mapping[str, DetailAdded] = field(default_factory=_empty)
    ended: Mapping[str, DetailEnded] = field(default_factory=_empty)
    characters: Mapping[str, CharacterAdded] = field(default_factory=_empty)
    settings: Mapping[str, str] = field(default_factory=_empty)
    entities: Mapping[str, Entity] = field(default_factory=_empty)
    joined: Mapping[str, str] = field(default_factory=_empty)
    scenes: Mapping[int, SceneSet] = field(default_factory=_empty)
    heard_of: Mapping[str, int] = field(default_factory=_empty)
    """The turn in which each card's name first came up."""
    items: Mapping[str, ItemMoved] = field(default_factory=_empty)
    statuses: Mapping[str, StatusSet] = field(default_factory=_empty)
    counters: Mapping[tuple[str, str], CounterSet] = field(default_factory=_empty)
    ages: Mapping[str, tuple[AgeNoted, ...]] = field(default_factory=_empty)
    wants: Mapping[str, WantShown] = field(default_factory=_empty)
    claims: Mapping[str, ClaimMade] = field(default_factory=_empty)
    overheard: Mapping[str, Overheard] = field(default_factory=_empty)
    overruled: Mapping[int, tuple[PassageOverruled, ...]] = field(default_factory=_empty)
    recorded: Mapping[int, bool] = field(default_factory=_empty)

    def visible_details(self) -> list[DetailAdded]:
        """What is true now and isn't a secret of the world."""
        return [
            d
            for d in self.details.values()
            if d.visibility == "visible" and d.fact_id not in self.ended
        ]

    def card(self, entity_id: str) -> str:
        """The card that stands for somebody now, after any that turned out to be the same."""
        while entity_id in self.joined:
            entity_id = self.joined[entity_id]
        return entity_id


_PART_OF = {
    "detail": "details",
    "claim": "claims",
    "want": "wants",
    "state": "statuses",
    "item": "items",
}


def replay(events: Iterable[Event], start: State | None = None, node: int = 0) -> State:
    """`node` is the step that holds the events.

    An event that was recorded later than its turn never overrides what a newer turn showed.
    """
    start = start or State()
    now: dict[str, dict[Any, Any]] = {f.name: dict(getattr(start, f.name)) for f in fields(State)}

    def newest(part: str, key: Any, event: Any) -> None:
        before = now[part].get(key)
        if before is None or before.turn <= event.turn:
            now[part][key] = event

    for given in events:
        event: Any = given
        if getattr(event, "turn", node) is None:
            event = event.model_copy(update={"turn": node})
        turn: int = getattr(event, "turn", node)
        match event:
            case DetailAdded():
                now["details"][event.fact_id] = event
            case DetailEnded():
                now["ended"][event.fact_id] = event
            case CharacterAdded():
                now["characters"][event.character_id] = event
                now["entities"][event.character_id] = Entity(
                    event.character_id, "person", event.name, True, node, node
                )
            case SettingChanged():
                now["settings"][event.key] = event.value
            case EntityAdded():
                now["entities"][event.entity_id] = Entity(
                    event.entity_id, event.kind, event.name, event.proper, turn, turn
                )
                now["heard_of"].setdefault(event.entity_id, turn)
            case EntityNamed():
                before = now["entities"].get(event.entity_id)
                if before and before.named_at <= turn and before.name != event.name:
                    now["entities"][event.entity_id] = Entity(
                        before.id,
                        before.kind,
                        event.name,
                        event.proper,
                        before.turn,
                        turn,
                        (*before.earlier_names, before.name),
                    )
            case EntitiesJoined():
                kept = event.kept
                while kept in now["joined"]:
                    kept = now["joined"][kept]
                if kept != event.other:
                    now["joined"][event.other] = kept
            case EntitiesSeparated():
                now["joined"].pop(event.other, None)
            case SceneSet():
                now["scenes"][event.turn] = event
            case Mentioned():
                for who in event.people:
                    first = now["heard_of"].get(who, event.turn)
                    now["heard_of"][who] = min(first, event.turn)
            case ItemMoved():
                newest("items", event.item_id, event)
            case StatusSet():
                newest("statuses", event.entity_id, event)
            case CounterSet():
                newest("counters", (event.owner, event.name.casefold()), event)
            case WantShown():
                newest("wants", event.entity_id, event)
            case AgeNoted():
                now["ages"][event.entity_id] = (*now["ages"].get(event.entity_id, ()), event)
            case ClaimMade():
                now["claims"][event.claim_id] = event
            case ClaimRemoved():
                now["claims"].pop(event.claim_id, None)
            case Overheard():
                now["overheard"][f"{event.turn}:{event.words}"] = event
            case Learned():
                kind, _, key = event.ref.partition(":")
                part = now.get(_PART_OF.get(kind, ""), {})
                thing = part.get(key)
                if thing and thing.known_by:  # empty means that everybody knows it already
                    known_by = tuple(dict.fromkeys((*thing.known_by, *event.who)))
                    part[key] = thing.model_copy(update={"known_by": known_by})
            case PassageOverruled():
                earlier = now["overruled"].get(event.turn, ())
                now["overruled"][event.turn] = (*earlier, event)
            case TurnRecorded():
                now["recorded"][event.turn] = True
            case _:
                raise TypeError("An event that replaying doesn't know.")
    return State(**{name: MappingProxyType(part) for name, part in now.items()})

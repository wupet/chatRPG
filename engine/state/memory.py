"""Questions about what a story has recorded: who is here, who knows what, and what is true now."""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from typing import Literal

from .events import OTHERS, YOU, AgeNoted, SceneSet
from .replay import Entity, State

type LineKind = Literal[
    "trait", "event", "relationship", "item", "state", "age", "count", "want", "says"
]


@dataclass(frozen=True)
class Line:
    """One recorded thing in plain words. `ref` says which one it is, and is never a hint."""

    ref: str
    kind: LineKind
    text: str
    about: frozenset[str]
    known_by: tuple[str, ...]
    turn: int
    words: str = ""
    hard: bool = False
    disputed: bool = False
    claimed: bool = False
    """Somebody said so, and nothing more."""
    start: bool = False
    """It comes with the world, and the narrator's instructions hold it already."""


def knows(state: State, known_by: Sequence[str], who: str) -> bool:
    """Whether somebody knows a thing that these people know."""
    if not known_by:
        return True
    if OTHERS in known_by and who != YOU:
        return True
    return who in {state.card(one) for one in known_by}


def name_of(state: State, entity_id: str) -> str:
    entity_id = state.card(entity_id)
    if entity_id == YOU:
        return "you"
    entity = state.entities.get(entity_id)
    return entity.name if entity else "somebody"


def _s(name: str) -> str:
    return "your" if name == "you" else f"{name}'s"


def _is(name: str) -> str:
    return "are" if name == "you" else "is"


def cards(state: State) -> dict[str, Entity]:
    """Every card that the story has shown or named, without those that were joined to another."""
    return {
        entity_id: entity
        for entity_id, entity in state.entities.items()
        if entity_id not in state.joined and is_heard_of(state, entity_id)
    }


def _all_ids(state: State, card: str) -> set[str]:
    return {card, *(one for one in state.joined if state.card(one) == card)}


def is_heard_of(state: State, card: str) -> bool:
    ids = _all_ids(state, card)
    return any(one in state.heard_of for one in ids) or bool(met(state, card))


def met(state: State, card: str) -> list[int]:
    """The turns in which they were there, oldest first."""
    ids = _all_ids(state, card)
    return sorted(turn for turn, scene in state.scenes.items() if ids & set(scene.present))


def scene_now(state: State) -> SceneSet | None:
    return state.scenes[max(state.scenes)] if state.scenes else None


def present(state: State) -> list[str]:
    """Who is in the scene now, apart from the player's character."""
    scene = scene_now(state)
    found = [state.card(one) for one in scene.present] if scene else []
    return [one for one in dict.fromkeys(found) if one != YOU]


def minors(state: State) -> dict[str, tuple[AgeNoted, ...]]:
    """Everybody with any sign of being under 18, whatever else was said about them."""
    signs: dict[str, tuple[AgeNoted, ...]] = {}
    for entity_id, ages in state.ages.items():
        card = state.card(entity_id)
        signs[card] = (*signs.get(card, ()), *ages)
    return {card: ages for card, ages in signs.items() if any(one.under_18 for one in ages)}


_TITLES = {
    *("mr", "mrs", "ms", "miss", "dr", "sir", "lady", "lord", "madam", "captain", "professor"),
    *("the", "and", "old", "young", "saint", "father", "mother", "brother", "sister", "aunt"),
    "uncle",
}


@lru_cache(maxsize=4096)
def _whole(words: str) -> re.Pattern[str]:
    # A description may start a sentence, and a name is always written the same way.
    first = f"[{re.escape(words[0].lower())}{re.escape(words[0].upper())}]" if words else ""
    start = r"(?<!\w)" + (first + re.escape(words[1:]) if words[:1].islower() else re.escape(words))
    return re.compile(start + r"(?!\w)")


def short_names(entities: Iterable[Entity]) -> dict[str, str]:
    """Every way of naming each card, such as a first name that nobody else has."""
    everyone = list(entities)
    names: dict[str, set[str]] = {}
    for entity in everyone:
        for name in (entity.name, *entity.earlier_names):
            names.setdefault(name, set()).add(entity.id)
        if entity.proper and entity.kind == "person":
            for part in re.findall(r"[^\W\d_][\w\u2019'-]+", entity.name):
                if len(part) > 2 and part[0].isupper() and part.lower() not in _TITLES:
                    names.setdefault(part, set()).add(entity.id)
    return {name: next(iter(ids)) for name, ids in names.items() if len(ids) == 1 and name}


def named_in(names: Mapping[str, str], text: str) -> list[str]:
    """Which cards a text names, by any of their names."""
    text = text.replace("\u2019", "'")
    return list(
        dict.fromkeys(
            entity_id
            for name, entity_id in names.items()
            if _whole(name.replace("\u2019", "'")).search(text)
        )
    )


def lines(state: State) -> list[Line]:
    """Everything recorded that holds now. Hidden facts of the world are never among it."""
    found: list[Line] = []
    people = short_names(one for one in state.entities.values() if one.id not in state.joined)

    def add(
        ref: str,
        kind: LineKind,
        text: str,
        about: Iterable[str],
        source: object,
        *,
        hard: bool = False,
        disputed: bool = False,
        claimed: bool = False,
        start: bool = False,
    ) -> None:
        found.append(
            Line(
                ref,
                kind,
                text[:1].upper() + text[1:],
                frozenset(state.card(one) for one in about if one),
                getattr(source, "known_by", ()),
                getattr(source, "turn", None) or 0,
                getattr(source, "words", ""),
                hard,
                disputed,
                claimed,
                start,
            )
        )

    for detail in state.visible_details():
        start = detail.source == "pack"
        about: Iterable[str] = detail.about
        if start:
            about = named_in(people, detail.text)
            if "player's character" in detail.text:
                about = [*about, YOU]
        add(
            f"detail:{detail.fact_id}",
            detail.kind,
            detail.text,
            about,
            detail,
            hard=detail.hardness == "hard",
            disputed=detail.disputed,
            start=start,
        )
    for entity_id, status in state.statuses.items():
        who = name_of(state, entity_id)
        cannot = "" if status.can_act else ", and can't act or speak"
        add(
            f"state:{entity_id}",
            "state",
            f"{who} {_is(who)} {status.text}{cannot}.",
            [entity_id],
            status,
        )
    for entity_id, notes in state.ages.items():
        who = name_of(state, entity_id)
        since = max((n for n, age in enumerate(notes) if age.corrected), default=0)
        for number, age in list(enumerate(notes))[since:]:
            said = "Somebody said: " if age.said else ""
            add(
                f"age:{entity_id}:{number}",
                "age",
                f"{said}{who}: {age.text}.",
                [entity_id],
                age,
                claimed=age.said,
            )
    for item_id, moved in state.items.items():
        item, holder = name_of(state, item_id), state.card(moved.holder)
        entity = state.entities.get(holder)
        if not holder:
            where = "is gone"
        elif holder == YOU:
            where = "is with you"
        elif entity and entity.kind == "person":
            where = f"is with {entity.name}"
        else:
            where = f"is in or at {name_of(state, holder)}"
        add(f"item:{item_id}", "item", f"{item} {where}.", [item_id, holder], moved)
    for (owner, key), counter in state.counters.items():
        add(
            f"count:{owner}:{key}",
            "count",
            f"{_s(name_of(state, owner))} {counter.name}: {counter.value}.",
            [owner],
            counter,
        )
    for entity_id, want in state.wants.items():
        who = name_of(state, entity_id)
        verb = "says they want" if want.said else "wants"
        add(
            f"want:{entity_id}",
            "want",
            f"{who} {verb}: {want.text}.",
            [entity_id],
            want,
            claimed=want.said,
        )
    for claim in state.claims.values():
        who = name_of(state, claim.by)
        verb = "promised" if claim.kind == "promise" else "said"
        add(
            f"claim:{claim.claim_id}",
            "says",
            f"{who} {verb}: {claim.text}",
            [claim.by, *claim.about],
            claim,
            claimed=True,
        )
    return found

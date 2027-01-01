"""What a player sees of the story's memory: the panel, and the card behind a name.

Like view.py, nothing here has a field for something that the player's character doesn't know. What
they don't know has a type of its own, which is only made while spoilers are on.
"""

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel

from .state.events import OTHERS, YOU, EntityKind
from .state.memory import Line, cards, knows, lines, met, name_of, present, scene_now, short_names
from .state.replay import State
from .story.file import Turn

type CardKind = EntityKind | Literal["you"]


class FactView(BaseModel):
    text: str
    turn: int
    """The number of the turn it comes from. 0 is the opening."""
    turn_id: int
    words: str
    """The words of the story that it was taken from."""


class CardView(BaseModel):
    id: str
    kind: CardKind
    name: str
    here: bool
    first_met: int | None
    """Empty for somebody they have only heard of."""
    last_met: int | None
    between_you: list[FactView]
    facts: list[FactView]
    says: list[FactView]
    """What they said and what was said about them. It may be untrue, and nothing here tells."""


class MemoryView(BaseModel):
    place: str
    cards: list[CardView]
    facts: list[FactView]
    """Everything that isn't about anybody or anything with a card."""
    left_out: int
    """How much about the last scene didn't fit into what the narrator was given."""
    unrecorded: int
    record_cost_usd: float | None
    record_seconds: int


class NameOnCard(BaseModel):
    name: str
    card: str


class UnknownView(BaseModel):
    """Something true that the player's character doesn't know. Only with spoilers on."""

    text: str
    known_by: list[str]


def _to_you(text: str) -> str:
    """The worlds' own facts are written for the narrator."""
    return text.replace("The player's character", "Your character").replace(
        "the player's character", "your character"
    )


def _numbers(turns: list[Turn]) -> Mapping[int, int]:
    return {turn.node_id: number for number, turn in enumerate(turns)}


def names_view(state: State) -> list[NameOnCard]:
    """Which words in the story open which card. Only names that the story has used."""
    return [
        NameOnCard(name=name, card=card)
        for name, card in short_names(cards(state).values()).items()
        if len(name) > 2
    ]


def memory_view(
    state: State, turns: list[Turn], *, unrecorded: int, cost: float | None, seconds: int
) -> MemoryView:
    numbers = _numbers(turns)

    def number(turn: int) -> int:
        """A correction belongs to the turn before it."""
        return numbers.get(turn, max((n for t, n in numbers.items() if t <= turn), default=0))

    def fact(line: Line) -> FactView:
        at = number(line.turn)
        return FactView(
            text=_to_you(line.text), turn=at, turn_id=turns[at].node_id, words=line.words
        )

    known = [one for one in lines(state) if knows(state, one.known_by, YOU)]
    here = set(present(state))
    shown: list[CardView] = []
    everybody: list[tuple[str, CardKind, str]] = [
        (YOU, "you", "You"),
        *((c.id, c.kind, c.name) for c in cards(state).values()),
    ]
    for card, kind, name in everybody:
        mine = [one for one in known if card in one.about]
        if card == YOU:
            mine = [
                one
                for one in mine
                if one.about == frozenset([YOU]) or one.kind in ("item", "count")
            ]
            if not mine:
                continue
        between = [one for one in mine if one.kind == "relationship" and YOU in one.about]
        meetings = [number(turn) for turn in met(state, card)] if kind == "person" else []
        shown.append(
            CardView(
                id=card,
                kind=kind,
                name=name,
                here=card in here,
                first_met=meetings[0] if meetings else None,
                last_met=meetings[-1] if meetings else None,
                between_you=[fact(one) for one in between if card != YOU],
                facts=[
                    fact(one)
                    for one in mine
                    if not one.claimed and (card == YOU or one not in between)
                ],
                says=[fact(one) for one in mine if one.claimed],
            )
        )
    scene = scene_now(state)
    with_card = {one.id for one in shown}
    left = {one.ref for one in known} & set(turns[-1].left_out)
    return MemoryView(
        place=name_of(state, scene.place) if scene and scene.place else "",
        cards=shown,
        facts=[fact(one) for one in known if not one.about & with_card],
        left_out=len(left),
        unrecorded=unrecorded,
        record_cost_usd=cost,
        record_seconds=seconds,
    )


def unknown_view(state: State) -> list[UnknownView]:
    """The caller has checked that spoilers are on."""
    return [
        UnknownView(
            text=_to_you(line.text),
            known_by=["everybody else"]
            if OTHERS in line.known_by
            else [name_of(state, one) for one in line.known_by if one in state.entities],
        )
        for line in lines(state)
        if not knows(state, line.known_by, YOU)
    ]

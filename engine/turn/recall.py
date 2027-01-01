"""Picks what the record holds for one moment, and puts it into words for a model.

The choice is by who is there, what the move mentions, the place and what is recent. There is a
limit to what a narrator can hold in mind, so the least useful lines are left out, and the turn
notes which ones were.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from ..settings import read_settings
from ..state.events import YOU
from ..state.memory import (
    Line,
    cards,
    knows,
    lines,
    met,
    name_of,
    named_in,
    present,
    scene_now,
    short_names,
)
from ..state.replay import State

NARRATOR_TOKENS = 600
CHECK_TOKENS = 1200
_CHARACTERS_PER_TOKEN = 4
_RECENT_TURNS = 3

_WEIGHT = {
    "state": 3.0,
    "item": 2.0,
    "count": 2.0,
    "relationship": 2.0,
    "age": 1.0,
    "want": 1.5,
    "says": 1.0,
    "trait": 1.0,
    "event": 0.5,
}


@dataclass(frozen=True)
class Recall:
    lines: list[Line] = field(default_factory=lambda: list[Line]())
    left_out: list[Line] = field(default_factory=lambda: list[Line]())
    """What is about somebody or something at hand, and didn't fit."""


def at_hand(state: State, text: str) -> tuple[set[str], set[str]]:
    """Whoever and whatever is here, and what the text names."""
    scene = scene_now(state)
    here = {*present(state)}
    if scene and scene.place:
        here.add(state.card(scene.place))
    return here, set(named_in(short_names(cards(state).values()), text))


def choose(state: State, candidates: Iterable[Line], text: str, tokens: int) -> Recall:
    here, named = at_hand(state, text)
    turns = sorted({*state.scenes, *state.recorded})
    people = {one for one in here | named if _is_person(state, one)}

    def score(line: Line) -> tuple[float, bool]:
        ago = sum(turn > line.turn for turn in turns)
        value, close = 0.0, False
        if line.about & named:
            value, close = value + 4, True
        if line.about & here:
            value, close = value + 3, True
        if YOU in line.about:
            # What the player's character has and can count on matters in every scene.
            mine = line.kind in ("item", "count", "state")
            value, close = value + (4 if mine else 1.5), close or mine
        if not value and ago >= _RECENT_TURNS:
            return 0.0, False
        value += _WEIGHT[line.kind] + 2 * 0.9**ago + (2 if line.hard else 0)
        if any(not knows(state, line.known_by, who) for who in (*people, YOU)):
            value += 1
        return value, close

    scored = [(line, *score(line)) for line in candidates]
    ranked = sorted((one for one in scored if one[1]), key=lambda one: -one[1])
    room = tokens * _CHARACTERS_PER_TOKEN
    kept: list[Line] = []
    left: list[Line] = []
    for line, _, close in ranked:
        room -= len(line.text) + 4
        if room >= 0:
            kept.append(line)
        elif close:
            left.append(line)
    order = {line.ref: number for number, line in enumerate(lines(state))}
    kept.sort(key=lambda line: order.get(line.ref, 0))
    return Recall(kept, left)


def _is_person(state: State, card: str) -> bool:
    entity = state.entities.get(card)
    return entity is not None and entity.kind == "person"


def who_knows(state: State, line: Line, people: Iterable[str]) -> str:
    """Said only where somebody who matters now doesn't know it."""
    if not line.known_by:
        return ""
    if not knows(state, line.known_by, YOU):
        return " (The player's character doesn't know this.)"
    without = [name_of(state, one) for one in people if not knows(state, line.known_by, one)]
    return f" ({', '.join(without)} can't know this.)" if without else ""


NEVER_TELL = (
    "Never let on what the player's character doesn't know. If their move takes something else for "
    "granted, let it stand as what they believe, and go on without correcting it."
)


def for_the_narrator(state: State, move: str, last_reply: str) -> tuple[str, Recall]:
    """What is recorded for this scene. The world's own facts are in the instructions already."""
    found = choose(
        state,
        [one for one in lines(state) if not one.start],
        f"{last_reply[-600:]}\n{move}",
        NARRATOR_TOKENS,
    )
    here, named = at_hand(state, move)
    people = [one for one in cards(state) if one in here | named and _is_person(state, one)]
    told: list[str] = []
    scene = scene_now(state)
    if scene:
        place = f"{name_of(state, scene.place)}. " if scene.place else ""
        company = ", ".join(name_of(state, one) for one in present(state)) or "nobody else"
        told.append(f"Where: {place}With the player's character: {company}.")
    told += [
        f"- {one.text}{who_knows(state, one, people)}" for one in found.lines if not one.claimed
    ]
    said = [f"- {one.text}{who_knows(state, one, people)}" for one in found.lines if one.claimed]
    if said:
        told += ["Only said, and maybe untrue:", *said]
    if not told:
        return "", found
    heading = (
        "What the story has recorded for this scene. It is right wherever something else differs, "
        "and nobody acts on what they can't know."
    )
    hidden = any(not knows(state, one.known_by, YOU) for one in found.lines)
    return "\n".join([heading, *told, *([NEVER_TELL] if hidden else [])]), found


def who_you_are(state: State) -> str:
    name = read_settings(state.settings).character.name
    return f'The player\'s character is "you"{f", and is called {name}" if name else ""}.'


def numbered(state: State, found: Sequence[Line], *, knowledge: bool = False) -> str:
    """Facts with a number each, for a job that answers with numbers."""
    rows: list[str] = []
    for number, line in enumerate(found, start=1):
        known = ""
        if knowledge and line.known_by:
            names = [name_of(state, one) for one in line.known_by if one in (YOU, *state.entities)]
            known = f" (known only to: {', '.join(dict.fromkeys(names)) or 'nobody here'})"
        rows.append(f"[{number}] {line.text}{known}")
    return "\n".join(rows) or "Nothing yet."


def company(state: State) -> str:
    """Everybody and everything with a card, for a job that has to use the same names."""
    people = [
        f"- {one.name} ({one.kind})"
        + ("" if met(state, one.id) or one.kind != "person" else ", not met")
        for one in cards(state).values()
    ]
    return "\n".join(people) or "- Nobody yet."

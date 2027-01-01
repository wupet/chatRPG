"""Corrections of the record that the player asks for outside the story.

The helper there suggests them, the player decides, and code turns them into events. They are a
step of their own, so undo takes them back.
"""

from collections.abc import Sequence
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints

from ..state.events import (
    YOU,
    AgeNoted,
    ClaimMade,
    ClaimRemoved,
    CounterSet,
    DetailAdded,
    DetailEnded,
    EntitiesJoined,
    EntitiesSeparated,
    EntityNamed,
    Event,
    ItemMoved,
    StatusSet,
    WantShown,
    dump_event,
    load_event,
)
from ..state.memory import Line, cards, knows, lines, name_of, named_in, short_names
from ..state.replay import State
from .record import first_number, is_proper, next_number

type _Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=400)]


class MemoryChange(BaseModel):
    """One correction, as the helper suggests it. `fact` is a number from the list it was given."""

    do: Literal["add", "change", "remove", "rename", "join", "separate"]
    fact: int | None = None
    text: _Text = ""
    who: _Text = ""
    to: _Text = ""
    can_act: bool = True


class Correction(BaseModel):
    """What the player is shown, and the events behind it."""

    name: str
    before: str
    after: str
    events: list[tuple[str, int, dict[str, Any]]]

    def load(self, state: State) -> list[Event]:
        """The events, with numbers that are free now."""
        found: list[Event] = []
        for type_, version, payload in self.events:
            event = load_event(type_, version, payload)
            match event:
                case DetailAdded():
                    event = event.model_copy(
                        update={"fact_id": f"f{next_number(state.details, 'f')}"}
                    )
                case ClaimMade():
                    event = event.model_copy(
                        update={"claim_id": f"c{next_number(state.claims, 'c')}"}
                    )
                case _:
                    pass
            found.append(event)
        return found


def known_lines(state: State) -> list[Line]:
    """What the helper may see: what the player's character knows, and no more."""
    return [one for one in lines(state) if knows(state, one.known_by, YOU)]


def correction(change: MemoryChange, state: State, known: Sequence[Line]) -> Correction | None:
    """Empty if it makes no sense, such as a name that nobody has."""
    names = {name.casefold(): who for name, who in short_names(cards(state).values()).items()}

    def find(name: str) -> str | None:
        plain = name.strip().casefold()
        if plain in ("you", "me", "i", "the player"):
            return YOU
        return names.get(plain) or names.get(f"the {plain}")

    def made(name: str, before: str, after: str, *events: Event) -> Correction:
        return Correction(
            name=name, before=before, after=after, events=[dump_event(one) for one in events]
        )

    if change.do == "add":
        if not change.text:
            return None
        about = named_in(short_names(cards(state).values()), change.text)
        if "you" in change.text.casefold().split():
            about.append(YOU)
        new = DetailAdded(fact_id="", text=change.text, source="player", about=tuple(about))
        return made("New fact", "Not recorded", change.text, new)
    if change.do in ("rename", "join", "separate"):
        who = find(change.who)
        if change.do == "separate":
            # It goes by a name that now belongs to the card it was joined to.
            apart = [
                one
                for one in state.joined
                if state.entities[one].name.casefold() == change.who.casefold()
            ]
            if not apart:
                return None
            other = state.entities[apart[0]].name
            kept = name_of(state, apart[0])
            return made(
                "Same person",
                f"{other} is {kept}",
                "Two different people",
                EntitiesSeparated(other=apart[0]),
            )
        if not who or who == YOU or not change.to:
            return None
        name = state.entities[who].name
        if change.do == "rename":
            return made(
                "Name",
                name,
                change.to,
                EntityNamed(entity_id=who, name=change.to, proper=is_proper(change.to)),
            )
        other = find(change.to)
        if not other or other in (who, YOU):
            return None
        return made(
            "Same person",
            "Two different people",
            f"{name} is {name_of(state, other)}",
            EntitiesJoined(kept=other, other=who),
        )

    if change.fact is None or not 0 < change.fact <= len(known):
        return None
    line = known[change.fact - 1]
    kind, _, ref = line.ref.partition(":")
    removed = change.do == "remove"
    if not removed and not (change.text or change.to):
        return None
    text = change.text or change.to
    after = "Not recorded" if removed else text
    if kind == "detail":
        old = state.details[ref]
        events: list[Event] = [DetailEnded(fact_id=ref, why="corrected")]
        if not removed:
            events.append(
                DetailAdded(
                    fact_id="",
                    text=text,
                    source="player",
                    about=tuple(line.about),
                    kind=old.kind,
                    known_by=old.known_by,
                    hardness=old.hardness,
                )
            )
        return made("Fact", line.text, after, *events)
    if kind == "claim":
        said = state.claims[ref]
        events = [ClaimRemoved(claim_id=ref)]
        if not removed:
            events.append(said.model_copy(update={"text": text, "turn": None}))
        return made("What was said", line.text, after, *events)
    if removed:
        return None
    if kind == "item":
        gone = text.casefold() in ("gone", "nobody", "nowhere")
        holder = "" if gone else find(change.to or change.text)
        if holder is None:
            return None
        where = "gone" if gone else name_of(state, holder)
        return made(name_of(state, ref), line.text, where, ItemMoved(item_id=ref, holder=holder))
    if kind == "count":
        owner, _, key = ref.partition(":")
        before = state.counters[owner, key]
        return made(
            before.name, before.value, text, CounterSet(owner=owner, name=before.name, value=text)
        )
    if kind == "state":
        status = StatusSet(entity_id=ref, text=text, can_act=change.can_act)
        return made(name_of(state, ref), line.text, text, status)
    if kind == "age":
        who = ref.partition(":")[0]
        years = first_number(text)
        age = AgeNoted(
            entity_id=who, text=text, under_18=years is not None and years < 18, corrected=True
        )
        return made(f"Age of {name_of(state, who)}", line.text, text, age)
    return made("What they want", line.text, text, WantShown(entity_id=ref, text=text))

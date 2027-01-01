"""Reads a turn for what it shows, and turns that into events.

A model proposes, and code decides. Code knows which pieces are speech, who was there, and which
names the story has used, so it can refuse a fact that somebody only said, and a name that would
give away who a stranger is.
"""

import re
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from typing import Annotated, Any, cast

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    StringConstraints,
    ValidationError,
)

from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..settings import read_settings
from ..state.events import (
    YOU,
    AgeNoted,
    ClaimKind,
    ClaimMade,
    CounterSet,
    DetailAdded,
    DetailEnded,
    DetailKind,
    EntitiesJoined,
    EntityAdded,
    EntityKind,
    EntityNamed,
    Event,
    ItemMoved,
    Learned,
    Mentioned,
    Overheard,
    SceneSet,
    StatusSet,
    TurnRecorded,
    WantShown,
)
from ..state.memory import Line, cards, knows, lines, met, named_in, scene_now, short_names
from ..state.replay import State, replay
from .pieces import Piece, numbered
from .plan import brief
from .recall import CHECK_TOKENS, choose, company, who_you_are
from .recall import numbered as numbered_facts

LONGEST_ANSWER = 1600  # tokens


def _your(text: str) -> str:
    return re.sub(r"\byou['\u2019]s\b", "your", text)


type _Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=400),
    AfterValidator(_your),
]
type _Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def _keep_valid(shape: type[BaseModel]) -> BeforeValidator:
    """One bad entry costs that entry and not the whole list."""

    def keep(value: Any) -> list[Any]:
        kept: list[Any] = []
        for one in cast(list[Any], value) if isinstance(value, list) else []:
            try:
                kept.append(shape.model_validate(one))
            except ValidationError:
                continue
        return kept

    return BeforeValidator(keep)


def _as_text(value: Any) -> Any:
    return str(value) if isinstance(value, int | float) else value


def _names(value: Any) -> Any:
    if isinstance(value, str):
        return [value]
    return [one for one in cast(list[Any], value or []) if isinstance(one, str) and one.strip()]


type _Names = Annotated[list[_Name], BeforeValidator(_names)]


class _Entry(BaseModel):
    at: int = 0

    def __init__(self, **values: Any) -> None:
        super().__init__(**{"at": values.pop("from", 0) or 0, **values})


class SceneFound(BaseModel):
    place: str = ""
    present: _Names = []


class NewFound(_Entry):
    name: _Name
    kind: EntityKind


class NamedFound(_Entry):
    who: _Name
    name: _Name


class SameFound(_Entry):
    one: _Name
    other: _Name


class FactFound(_Entry):
    text: _Text
    about: _Names = []
    kind: DetailKind = "trait"
    private: bool = False
    replaces: int | None = None


class ItemFound(_Entry):
    item: _Name
    holder: _Name


class CountFound(_Entry):
    whose: _Name = "you"
    what: _Name
    now: Annotated[_Name, BeforeValidator(_as_text)]


class StateFound(_Entry):
    who: _Name
    state: _Name
    can_act: bool


class AgeFound(_Entry):
    who: _Name
    text: Annotated[_Name, BeforeValidator(_as_text)]
    under_18: bool = False


class WantFound(_Entry):
    who: _Name
    text: _Text


class SaidFound(_Entry):
    who: _Name
    text: _Text
    kind: ClaimKind = "other"
    about: _Names = []


class UnheardFound(BaseModel):
    pieces: list[int] = []
    heard_by: _Names = []


class LearnedFound(_Entry):
    fact: int
    who: _Names = []


class Found(BaseModel):
    """What a model says a turn shows."""

    scene: SceneFound = SceneFound()
    new: Annotated[list[NewFound], _keep_valid(NewFound)] = []
    named: Annotated[list[NamedFound], _keep_valid(NamedFound)] = []
    same: Annotated[list[SameFound], _keep_valid(SameFound)] = []
    facts: Annotated[list[FactFound], _keep_valid(FactFound)] = []
    items: Annotated[list[ItemFound], _keep_valid(ItemFound)] = []
    counts: Annotated[list[CountFound], _keep_valid(CountFound)] = []
    states: Annotated[list[StateFound], _keep_valid(StateFound)] = []
    ages: Annotated[list[AgeFound], _keep_valid(AgeFound)] = []
    wants: Annotated[list[WantFound], _keep_valid(WantFound)] = []
    said: Annotated[list[SaidFound], _keep_valid(SaidFound)] = []
    learned: Annotated[list[LearnedFound], _keep_valid(LearnedFound)] = []
    unheard: Annotated[list[UnheardFound], _keep_valid(UnheardFound)] = []


@dataclass(frozen=True)
class Reading:
    """One turn, ready to be read, with what the model was shown."""

    state: State
    pieces: list[Piece]
    facts: list[Line]
    opening: int | None = None
    """The turn of the pieces marked "before", if they are recorded along with this one."""

    @property
    def text(self) -> str:
        return "\n".join(one.text for one in self.pieces)


def introduce(state: State, text: str, turn: int | None = None) -> tuple[State, list[Event]]:
    """Note whose names a text uses. Nobody else of the world may be recorded by name."""
    people = (one for one in state.entities.values() if one.id not in state.joined)
    named = named_in(short_names(people), text)
    new = tuple(one for one in named if one in state.characters and one not in state.heard_of)
    if not new:
        return state, []
    event = Mentioned(people=new, turn=turn)
    return replay([event], state, turn or _after(state)), [event]


def _after(state: State) -> int:
    return max((*state.scenes, *state.recorded, *state.heard_of.values(), 0)) + 1


def read(state: State, pieces: list[Piece], opening: int | None = None) -> Reading:
    text = "\n".join(one.text for one in pieces)
    known, _ = introduce(state, text)
    found = [one for one in lines(known) if knows(known, one.known_by, YOU)]
    return Reading(state, pieces, choose(known, found, text, CHECK_TOKENS).lines, opening)


def record_request(profile: Profile, reading: Reading) -> ModelRequest:
    known, _ = introduce(reading.state, reading.text)
    here = "\n".join(
        (
            who_you_are(known),
            f"The list of names:\n{company(known)}",
            f"Recorded already:\n{numbered_facts(known, reading.facts, knowledge=True)}",
            f"Who was there before this turn: {_company_before(known)}",
            f"The turn\n{numbered(reading.pieces)}",
        )
    )
    return ModelRequest(
        "record",
        brief(profile, LONGEST_ANSWER),
        (
            Message("system", (PROMPTS / "record.md").read_text("utf-8").strip()),
            Message("user", here),
        ),
    )


def _company_before(state: State) -> str:
    scene = scene_now(state)
    if scene is None:
        return "not recorded"
    names = (
        [state.entities[state.card(one)].name for one in scene.present if one != YOU]
        if scene
        else []
    )
    place = state.entities.get(state.card(scene.place)) if scene.place else None
    return f"{', '.join(names) or 'nobody'}{f', in {place.name}' if place else ''}"


_PROPER = re.compile(r"^(?!the\b|an?\b|some\b|one\b|two\b|three\b)[^\W\d_]", re.IGNORECASE)
_NUMBER = re.compile(r"\d+")


def is_proper(name: str) -> bool:
    return bool(_PROPER.match(name)) and any(part[:1].isupper() for part in name.split())


_OWNER = re.compile(r"^(?:the|an?|my|your)\s+", re.IGNORECASE)


def _as_yours(text: str) -> str:
    """The player writes "my pen", and the record says "your pen"."""
    return re.sub(r"\bmy\b", "your", text.casefold().replace("\u2019", "'"))


@dataclass
class _Cards:
    """Finds the card that a name stands for, and makes one where that is safe."""

    state: State
    text: str
    events: list[Event]
    known_by: Callable[[int], tuple[str, ...]]
    turn_of: Callable[[int], int | None]
    you: str
    made: dict[str, str] = field(default_factory=lambda: dict[str, str]())

    def find(self, name: str) -> str | None:
        plain = name.strip().strip(".").replace("\u2019", "'").casefold()
        if plain in ("you", "yourself", "the player", "player", "me", "i", self.you.casefold()):
            return YOU
        if plain in self.made:
            return self.made[plain]
        names = {n.replace("\u2019", "'").casefold(): who for n, who in self._all().items()}
        bare = plain.removeprefix("the ")
        return names.get(plain) or names.get(bare) or names.get(f"the {bare}")

    def _all(self) -> dict[str, str]:
        return short_names(cards(self.state).values())

    def add(self, name: str, kind: EntityKind, at: int) -> str:
        if found := self.find(name):
            return found
        entity_id = f"e{_last(self.state.entities, 'e') + len(self.made) + 1}"
        self.made[name.replace("\u2019", "'").casefold()] = entity_id
        self.events.append(
            EntityAdded(
                entity_id=entity_id,
                kind=kind,
                name=name,
                proper=is_proper(name),
                turn=self.turn_of(at),
            )
        )
        return entity_id

    def need(self, name: str, kind: EntityKind, at: int) -> str | None:
        """Like `add`, but only for a name that the turn itself uses."""
        bare = _OWNER.sub("", name)
        found = self.find(name) or self.find(bare)
        if found or _as_yours(bare) not in _as_yours(self.text):
            return found
        return self.add(name if bare == name else f"the {bare}", kind, at)


def events_from(
    found: Found,
    reading: Reading,
    *,
    without: Collection[int] = (),
    disputed: Collection[int] = (),
    late: bool = False,
) -> list[Event]:
    """What to save. `without` are pieces that were changed or that nobody is sure about, and
    `disputed` are those of the player's that go against something their character doesn't know.

    With `late`, newer turns are recorded already, and what they show about the same thing stays.
    """
    state, mentioned = introduce(reading.state, reading.text)
    pieces = {one.number: one for one in reading.pieces}
    events: list[Event] = []
    opening = reading.opening

    def turn_of(at: int) -> int | None:
        return opening if at in pieces and pieces[at].side == "before" else None

    def piece(at: int, *kinds: str) -> Piece | None:
        one = pieces.get(at)
        return one if one and one.kind in kinds and at not in without else None

    heard: dict[int, tuple[str, ...]] = {}
    everybody: tuple[str, ...] = (YOU,)

    def known_by(at: int) -> tuple[str, ...]:
        one = pieces.get(at)
        if one and one.kind == "context":
            return (YOU,)
        return heard.get(at, everybody)

    names = _Cards(
        state, reading.text, events, known_by, turn_of, read_settings(state.settings).character.name
    )
    for one in found.new:
        if piece(one.at, "told", "speech", "screen") and one.name.casefold() not in ("you", "i"):
            names.add(one.name, one.kind, one.at)

    # Who was there comes first, because it decides who knows the rest.
    last = scene_now(state)
    place = names.need(found.scene.place, "place", 0) if found.scene.place.strip() else None
    there = [names.need(one, "person", 0) for one in found.scene.present]
    company = tuple(dict.fromkeys(one for one in there if one and one != YOU))
    everybody = (YOU, *company)
    for one in found.unheard:
        ids = [names.find(name) for name in one.heard_by]
        ears = tuple(dict.fromkeys(who for who in ids if who))
        for at in one.pieces:
            if at in pieces and ears and not set(everybody) <= set(ears):
                heard[at] = ears
                events.append(Overheard(words=pieces[at].text, known_by=ears, turn=turn_of(at)))
    if opening is not None:
        before = "\n".join(one.text for one in reading.pieces if one.side == "before")
        came_later = {names.find(one.name) for one in found.new if turn_of(one.at) is None}
        shown = set(named_in(short_names(cards(state).values()), before))
        at_first = tuple(
            one for one in company if one not in came_later and (one in shown or one[:1] == "e")
        )
        events.append(SceneSet(place=place or "", present=at_first, turn=opening))
    events.append(SceneSet(place=place or (last.place if last else ""), present=company))

    for one in found.named:
        where = piece(one.at, "told", "speech", "screen")
        who = names.find(one.who)
        if where and who and who != YOU:
            events += _named(names, state, who, one.name, where, turn_of(one.at))
    for one in found.same:
        first, other = names.find(one.one), names.find(one.other)
        if piece(one.at, "told") and first and other and YOU not in (first, other):
            events += _join(names, state, first, other, turn_of(one.at))

    recorded = {_plain(line.text) for line in lines(state)}
    at_fact = _last(state.details, "f")
    for one in found.facts:
        where = piece(one.at, "told", "context", "screen")
        if not where or _plain(one.text) in recorded:
            continue
        recorded.add(_plain(one.text))
        about = [names.find(name) for name in one.about]
        about += named_in(short_names(cards(state).values()), one.text)
        limited = one.private or one.kind == "event" or where.kind == "context" or one.at in heard
        at_fact += 1
        events.append(
            DetailAdded(
                fact_id=f"f{at_fact}",
                text=one.text,
                source="move" if where.side == "move" else "reply",
                about=tuple(dict.fromkeys(who for who in about if who)),
                kind=one.kind,
                disputed=one.at in disputed,
                known_by=known_by(one.at) if limited else (),
                words=where.text,
                turn=turn_of(one.at),
            )
        )
        if one.replaces and 0 < one.replaces <= len(reading.facts) and one.at not in disputed:
            old = reading.facts[one.replaces - 1]
            if old.ref.startswith("detail:") and not old.hard and not late:
                events.append(DetailEnded(fact_id=old.ref.removeprefix("detail:"), why="changed"))

    for one in found.items:
        where = piece(one.at, "told", "screen")
        item = names.need(one.item, "item", one.at) if where else None
        if not where or not item or item == YOU:
            continue
        gone = one.holder.casefold() in ("gone", "nobody", "nowhere", "destroyed")
        holder = "" if gone else names.need(one.holder, "place", one.at)
        if holder is not None and holder != item:
            events.append(
                ItemMoved(
                    item_id=item,
                    holder=holder,
                    known_by=heard.get(one.at, ()),
                    words=where.text,
                    turn=turn_of(one.at),
                )
            )
    for one in found.states:
        where = piece(one.at, "told")
        who = names.find(one.who)
        # Somebody who takes part in a newer turn can't have been out of action since this one.
        later = late and not one.can_act and who is not None and bool(met(state, who))
        if where and who and who != YOU and not later:
            events.append(
                StatusSet(
                    entity_id=who,
                    text=one.state,
                    can_act=one.can_act,
                    known_by=heard.get(one.at, ()),
                    words=where.text,
                    turn=turn_of(one.at),
                )
            )
    for one in found.counts:
        where = piece(one.at, "told", "screen")
        who = names.find(one.whose)
        if where and who:
            events.append(
                CounterSet(
                    owner=who, name=one.what, value=one.now, words=where.text, turn=turn_of(one.at)
                )
            )
    for one in found.ages:
        where = pieces.get(one.at)  # whatever became of the piece, the sign was there
        who = names.find(one.who)
        if where and who:
            years = first_number(one.text)
            events.append(
                AgeNoted(
                    entity_id=who,
                    text=one.text,
                    under_18=one.under_18 or (years is not None and years < 18),
                    said=where.kind == "speech",
                    words=where.text,
                    turn=turn_of(one.at),
                )
            )
    for one in found.wants:
        where = piece(one.at, "told", "speech")
        who = names.find(one.who)
        if where and who and who != YOU:
            events.append(
                WantShown(
                    entity_id=who,
                    text=one.text.rstrip("."),
                    said=where.kind == "speech",
                    known_by=known_by(one.at),
                    words=where.text,
                    turn=turn_of(one.at),
                )
            )
    at_claim = _last(state.claims, "c")
    for one in found.said:
        where = piece(one.at, "told", "speech")
        who = names.find(one.who)
        if not where or not who or _plain(one.text) in recorded:
            continue
        recorded.add(_plain(one.text))
        at_claim += 1
        about = [names.find(name) for name in one.about]
        events.append(
            ClaimMade(
                claim_id=f"c{at_claim}",
                by=who,
                text=one.text,
                kind=one.kind,
                about=tuple(dict.fromkeys(one for one in about if one)),
                known_by=tuple(dict.fromkeys((*known_by(one.at), who))),
                words=where.text,
                turn=turn_of(one.at),
            )
        )
    for one in found.learned:
        who = tuple(dict.fromkeys(card for name in one.who if (card := names.find(name))))
        if piece(one.at, "told", "speech", "screen") and 0 < one.fact <= len(reading.facts) and who:
            ref = reading.facts[one.fact - 1].ref
            events.append(Learned(ref=ref, who=who, turn=turn_of(one.at)))
    if opening is not None:
        events.append(TurnRecorded(turn=opening))
    return [*mentioned, *events, TurnRecorded()]


def first_number(text: str) -> int | None:
    found = _NUMBER.search(text)
    return int(found.group()) if found else None


def next_number(ids: Iterable[str], letter: str) -> int:
    return _last(ids, letter) + 1


def _last(ids: Iterable[str], letter: str) -> int:
    """The highest number in use. Counting them would repeat one after a gap."""
    return max((int(one[1:]) for one in ids if re.fullmatch(rf"{letter}\d+", one)), default=0)


def _plain(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.casefold()))


def _named(
    names: _Cards, state: State, who: str, name: str, where: Piece, turn: int | None
) -> Iterable[Event]:
    """Somebody gets a name. What they say themselves counts until the story differs."""
    entity = state.entities.get(who)
    if entity and entity.proper and where.kind == "speech":
        return []  # somebody with a name uses another one, which is only something they say
    other = names.find(name)
    if other in (who, YOU):
        if entity and entity.name != name and other == who and not entity.proper:
            return [EntityNamed(entity_id=who, name=name, turn=turn)]
        return []
    if other is None:
        return [EntityNamed(entity_id=who, name=name, proper=is_proper(name), turn=turn)]
    # A name that is already on a card. If both of them were met, anybody can use it, so the
    # story itself has to say it.
    if where.kind == "speech" and met(state, who) and met(state, other):
        return []
    return [EntitiesJoined(kept=other, other=who, turn=turn)]


def _join(names: _Cards, state: State, first: str, other: str, turn: int | None) -> Iterable[Event]:
    if first == other:
        return []
    one, two = state.entities.get(first), state.entities.get(other)
    swap = two is not None and two.proper and not (one and one.proper)
    kept, gone = (other, first) if swap else (first, other)
    return [EntitiesJoined(kept=kept, other=gone, turn=turn)]


@dataclass(frozen=True)
class WrongNumber:
    """A readout that shows another number than the one that is recorded."""

    piece: int
    before: str
    after: str


def wrong_numbers(found: Found, reading: Reading) -> tuple[list[WrongNumber], set[int]]:
    """Numbers in readouts come from the record. Only the telling of the story changes them.

    Gives what to change, and the pieces whose own numbers must not be recorded.
    """
    state, _ = introduce(reading.state, reading.text)
    pieces = {one.number: one for one in reading.pieces}
    names = _Cards(
        state, reading.text, [], lambda _: (), lambda _: None,
        read_settings(state.settings).character.name,
    )  # fmt: skip
    told: dict[tuple[str, str], str] = {}
    for one in found.counts:
        who = names.find(one.whose)
        if who and one.at in pieces and pieces[one.at].kind == "told":
            told[who, one.what.casefold()] = one.now
    wrong: list[WrongNumber] = []
    at: set[int] = set()
    for one in found.counts:
        who = names.find(one.whose)
        where = pieces.get(one.at)
        if not who or not where or where.kind != "screen" or where.side != "reply":
            continue
        key = (who, one.what.casefold())
        recorded = state.counters.get(key)
        right = told.get(key) or (recorded.value if recorded else None)
        if right is None or _digits(right) == _digits(one.now) or not _digits(right):
            continue
        at.add(one.at)
        shown = re.sub(rf"(?<![\d,.]){re.escape(one.now)}(?![\d,.]*\d)", right, where.text, count=1)
        if shown != where.text:
            wrong.append(WrongNumber(one.at, where.text, shown))
    return wrong, at


def _digits(value: str) -> str:
    return "".join(_NUMBER.findall(value))

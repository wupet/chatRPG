"""What happens around a reply so that the story stays true to itself.

Before the first word shows, the player's move is compared with the record. Once the reply is
written, three readings run side by side: does it speak for the player, does it go against the
record, and what does it newly show. None of them can cost the player a turn. What fails or takes
too long is skipped, and a turn that couldn't be recorded says so and can be read again later.
"""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from pydantic import BaseModel

from ..models.adapter import ModelError, ModelRequest
from ..models.gateway import Gateway
from ..models.profiles import Profile
from ..settings import read_settings
from ..state.events import (
    YOU,
    DetailEnded,
    Event,
    ItemMoved,
    PassageOverruled,
    StatusSet,
)
from ..state.replay import State, replay
from ..story.file import Clash, Move, Repair, Turn
from . import facts
from .check import Findings, check_request, repair
from .pieces import split
from .record import (
    LONGEST_ANSWER,
    Found,
    Reading,
    events_from,
    read,
    record_request,
    wrong_numbers,
)

log = logging.getLogger(__name__)

MOVE_SECONDS = 8  # the first word waits for this one
CHECK_SECONDS = 20
RECORD_SECONDS = 30


@dataclass(frozen=True)
class Helpers:
    """The models that help with a reply. None skips the step."""

    plan: Profile | None = None
    check: Profile | None = None
    memory: Profile | None = None
    facts: Profile | None = None


@dataclass(frozen=True)
class Outcome:
    reply: str
    repairs: list[Repair] = field(default_factory=lambda: list[Repair]())
    events: list[Event] = field(default_factory=lambda: list[Event]())


@dataclass(frozen=True)
class Call:
    """Which turn the calls belong to, for the log."""

    gateway: Gateway
    story_id: str
    move_id: int
    ages: str = ""
    """Recorded signs that somebody is under 18, for the rule on minors."""

    async def ask[T: BaseModel](
        self, request: ModelRequest, shape: type[T], seconds: float
    ) -> T | None:
        try:
            async with asyncio.timeout(seconds):
                return await self.gateway.structured(
                    replace(request, ages=self.ages),
                    shape,
                    story_id=self.story_id,
                    move_id=self.move_id,
                )
        except (ModelError, TimeoutError) as error:
            log.warning("A turn went on without its %s step: %s", request.job, type(error).__name__)
            return None


def may_clash(state: State, move: Move) -> bool:
    """Whether to look at all. Loose worlds take whatever the player says, and a move that was
    sent in spite of a warning isn't questioned again."""
    return (
        move.kind == "say"
        and not move.accepted
        and read_settings(state.settings).world_rules != "loose"
    )


async def look_at_move(call: Call, profile: Profile, state: State, move: Move) -> list[Clash]:
    pieces = split(move.raw_input, "")
    if not any(one.kind == "told" for one in pieces):
        return []  # only talk, and talk can't clash
    known = facts.known_with(state, pieces)
    recorded = facts.facts_for_the_move(known, pieces)
    if not recorded:
        return []
    request = facts.clash_request(profile, known, pieces, recorded)
    found = await call.ask(request, facts.Clashes, MOVE_SECONDS)
    warn = facts.clashes_in(found, pieces, recorded) if found else []
    if warn:
        again = facts.confirm_request(profile, known, pieces, recorded, warn)
        warn = facts.confirmed(warn, await call.ask(again, facts.Decisions, MOVE_SECONDS))
    strict = read_settings(state.settings).world_rules == "hard"
    return [replace(one, hard=one.hard or strict) for one in warn]


async def look_back(
    call: Call,
    helpers: Helpers,
    state: State,
    turns: Sequence[Turn],
    move: Move,
    reply: str,
) -> Outcome:
    """Check a finished reply, repair it where that is surely needed, and record the turn."""
    opening = turns[0] if len(turns) == 1 and turns[0].node_id not in state.recorded else None
    asked = move.raw_input if move.kind == "say" else ""
    pieces = split(asked, reply, [opening.reply] if opening else [])
    newest = [one for one in pieces if one.side != "before"]
    known = facts.known_with(state, newest)
    recorded = facts.facts_for_the_reply(known, newest) if helpers.facts else []
    settled = {one.ref for one in move.clashes} if move.accepted else set[str]()
    reading = read(state, pieces, opening.node_id if opening else None)

    async def speaks_for_the_player() -> Findings | None:
        if not helpers.check:
            return None
        settings = read_settings(state.settings)
        request = check_request(helpers.check, settings, move, reply)
        return await call.ask(request, Findings, CHECK_SECONDS) or Findings()

    async def against_the_record() -> facts.Problems | None:
        if not helpers.facts or not recorded:
            return None
        allowed = facts.allowed_by_the_player(move.clashes) if move.accepted else ""
        request = facts.facts_request(helpers.facts, known, newest, recorded, allowed)
        return await call.ask(request, facts.Problems, CHECK_SECONDS)

    async def newly_shown() -> Found | None:
        if not helpers.memory:
            return None
        return await call.ask(record_request(helpers.memory, reading), Found, RECORD_SECONDS)

    findings, problems, found = await asyncio.gather(
        speaks_for_the_player(), against_the_record(), newly_shown()
    )
    text, repairs = repair(reply, findings, move) if findings is not None else (reply, [])
    without = {one.number for one in pieces if one.side == "reply" and one.text not in text}

    lost: list[tuple[str, str]] = []
    disputed = set[int]()
    if helpers.facts:
        again, unsure, disputed = facts.reports(
            problems or facts.Problems(), newest, recorded, settled
        )
        again = [
            one
            for one in again
            if one.kind != "knows_too_much" or not facts.could_have_heard(state, turns, one)
        ]
        known_wrong = {one.piece.number for one in again}
        again += [
            one for one in facts.speaks_though_silent(known, newest)
            if one.piece.number not in known_wrong and one.fact.ref not in settled
        ]  # fmt: skip
        again = [one for one in again if one.piece.text in text]
        without |= unsure
        if again:
            request = facts.settle_request(helpers.facts, known, newest, again)
            decided = await call.ask(request, facts.Decisions, CHECK_SECONDS)
            done = facts.settle(text, again, decided or facts.Decisions(), move.raw_input)
            text, lost = done.reply, done.lost
            repairs = [*repairs, *done.repairs]
            without |= done.changed | done.unsure

    events: list[Event] = [PassageOverruled(words=words, instead=right) for words, right in lost]
    if found is not None:
        wrong, at = wrong_numbers(found, reading)
        without |= at
        for one in wrong:
            if one.before in text:
                text = text.replace(one.before, one.after, 1)
                repairs = [*repairs, Repair(one.before, one.after)]
        events += events_from(found, reading, without=without, disputed=disputed)
    if move.accepted:
        events = [*_overruled(move.clashes, events), *events]
    return Outcome(text, repairs, events)


def _overruled(clashes: Sequence[Clash], events: Sequence[Event]) -> list[Event]:
    """What the player's move went against isn't true anymore, even if nobody noticed what is."""
    gone: list[Event] = []
    ended = {one.fact_id for one in events if isinstance(one, DetailEnded)}
    moved = {one.item_id for one in events if isinstance(one, ItemMoved)}
    changed = {one.entity_id for one in events if isinstance(one, StatusSet)}
    for clash in clashes:
        kind, _, ref = clash.ref.partition(":")
        if kind == "detail" and ref not in ended:
            gone.append(DetailEnded(fact_id=ref, why="overruled"))
        elif kind == "item" and ref not in moved:
            gone.append(ItemMoved(item_id=ref, holder=YOU, words=clash.move))
        elif kind == "state" and ref not in changed:
            gone.append(
                StatusSet(entity_id=ref, text="here and well", can_act=True, words=clash.move)
            )
    return gone


# Turns that were never recorded


def unrecorded(state: State, turns: Sequence[Turn]) -> list[Turn]:
    """The opening is read along with the first turn, so it doesn't count before that."""
    return [one for one in turns if one.node_id not in state.recorded] if len(turns) > 1 else []


_OTHER_TOKENS = 1500  # names and facts that go with each turn
_ANSWER_TOKENS = 350


def estimate(profile: Profile, turns: Sequence[Turn]) -> float | None:
    """What reading these turns will cost, about. Empty if the price isn't known."""
    price_in = profile.price_in if profile.price_in is not None else profile.ceiling_in
    price_out = profile.price_out if profile.price_out is not None else profile.ceiling_out
    if price_in is None or price_out is None:
        return None
    system = len(record_request(profile, Reading(State(), [], [])).messages[0].content) // 4
    told = sum(len(one.reply) + len(one.player_input or "") for one in turns) // 4
    tokens_in = told + len(turns) * (system + _OTHER_TOKENS)
    thinking = 0 if profile.reasoning.get("enabled") is False else LONGEST_ANSWER // 2
    tokens_out = len(turns) * (_ANSWER_TOKENS + thinking)
    return (tokens_in * price_in + tokens_out * price_out) / 1e6


async def record_late(
    call: Call, profile: Profile, state: State, turns: Sequence[Turn]
) -> list[Event]:
    """Read turns that were never recorded, oldest first. It stops at the first that fails, and
    gives what it has by then."""
    events: list[Event] = []
    for turn in unrecorded(state, turns):
        reading = read(state, split(turn.player_input or "", turn.reply))
        found = await call.ask(record_request(profile, reading), Found, RECORD_SECONDS)
        if found is None:
            break
        late = any(one > turn.node_id for one in state.recorded)
        new = [
            one.model_copy(update={"turn": turn.node_id})
            if getattr(one, "turn", 0) is None
            else one
            for one in events_from(found, reading, late=late)
        ]
        state = replay(new, state, turn.node_id)
        events += new
    return events

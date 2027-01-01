"""Compares a turn with what is recorded, and repairs the reply where the two can't both be true.

Three looks, each of which can only say where and which fact: does the player's move clash, does
the reply, and is it really so. Whatever the last one isn't sure about stays as it is. A wrong fix
is worse than a small slip.
"""

import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, StringConstraints

from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..state.events import YOU
from ..state.memory import Line, cards, knows, lines, name_of, present, short_names
from ..state.replay import State
from ..story.file import Clash, Repair, Turn
from .check import LEAST_LEFT, lines_for_the_player
from .pieces import Piece, numbered, split
from .plan import brief
from .recall import CHECK_TOKENS, choose, telling, who_you_are
from .recall import numbered as numbered_facts
from .record import introduce

LONGEST_ANSWER = 500  # tokens
LONGEST_DECISION = 900
MOST_REPAIRS = 4


def _whole(value: Any) -> Any:
    return 0 if value is None else value


class ClashFound(BaseModel):
    at: int = 0
    fact: Annotated[int, BeforeValidator(_whole)] = 0
    sure: bool = False

    def __init__(self, **values: Any) -> None:
        super().__init__(**{"at": values.pop("from", 0) or 0, **values})


class Clashes(BaseModel):
    clashes: list[ClashFound] = []


class ProblemFound(ClashFound):
    kind: Literal["contradicts", "knows_too_much"] = "contradicts"


class Problems(BaseModel):
    problems: list[ProblemFound] = []


class Decision(BaseModel):
    report: int
    verdict: Literal["clash", "fine", "unsure"]
    instead: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1500)] = ""


class Decisions(BaseModel):
    decisions: list[Decision] = []


@dataclass(frozen=True)
class Report:
    """One sentence and the fact that it seems to go against."""

    piece: Piece
    fact: Line
    kind: Literal["contradicts", "knows_too_much"]


# The player's move


def facts_for_the_move(state: State, pieces: Sequence[Piece]) -> list[Line]:
    """Only what the player's character knows. A warning about anything else would be a spoiler, so
    the model that looks for clashes never gets it, whatever the spoiler setting is.
    """
    text = "\n".join(one.text for one in pieces)
    known = [
        one
        for one in lines(state)
        if not one.claimed and one.kind != "want" and knows(state, one.known_by, YOU)
    ]
    return choose(state, known, text, CHECK_TOKENS).lines


def _dated(state: State, facts: Iterable[Line]) -> list[Line]:
    """Where somebody went many turns ago doesn't say where they are now."""
    turns = sorted({*state.scenes, *state.recorded})
    dated: list[Line] = []
    for one in facts:
        ago = sum(turn > one.turn for turn in turns)
        when = f" (recorded {ago} turns ago)" if ago and not one.start else ""
        dated.append(replace(one, text=one.text + when))
    return dated


def clash_request(
    profile: Profile, state: State, pieces: Sequence[Piece], facts: Sequence[Line]
) -> ModelRequest:
    here = ", ".join(name_of(state, one) for one in present(state)) or "nobody"
    asked = (
        f"{who_you_are(state)} With them now: {here}.\n\n"
        f"Recorded facts\n{numbered_facts(state, _dated(state, facts))}\n\n{numbered(pieces)}"
    )
    return _request("clash", profile, asked, LONGEST_ANSWER)


def clashes_in(found: Clashes, pieces: Sequence[Piece], facts: Sequence[Line]) -> list[Clash]:
    """What to warn about. Speech and thoughts are never a clash, whatever a model says."""
    by_number = {one.number: one for one in pieces}
    warn: dict[str, Clash] = {}
    for one in found.clashes:
        piece = by_number.get(one.at)
        if not one.sure or not piece or piece.kind != "told" or not 0 < one.fact <= len(facts):
            continue
        fact = facts[one.fact - 1]
        warn.setdefault(fact.ref, Clash(fact.ref, fact.text, piece.text, fact.hard))
    return list(warn.values())


def confirm_request(
    profile: Profile,
    state: State,
    pieces: Sequence[Piece],
    facts: Iterable[Line],
    warn: Sequence[Clash],
) -> ModelRequest:
    """A second look, which only a move that would be stopped has to wait for."""
    here = ", ".join(name_of(state, one) for one in present(state)) or "nobody"
    dated = {one.ref: one.text for one in _dated(state, facts)}
    reports = "\n\n".join(
        f"Report {number}\nThe move: {one.move}\nThe fact: {dated[one.ref]}"
        for number, one in enumerate(warn, start=1)
    )
    asked = f"{who_you_are(state)} With them now: {here}.\n\n{numbered(pieces)}\n\n{reports}"
    return _request("confirm", profile, asked, LONGEST_DECISION)


def confirmed(warn: Sequence[Clash], answer: Decisions | None) -> list[Clash]:
    """Nobody is stopped for something that nobody is sure about."""
    decisions = answer.decisions if answer else []
    sure = {one.report for one in decisions if one.verdict == "clash"}
    return [one for number, one in enumerate(warn, start=1) if number in sure]


# The reply


def facts_for_the_reply(state: State, pieces: Sequence[Piece]) -> list[Line]:
    text = "\n".join(one.text for one in pieces)
    useful = [
        one
        for one in lines(state)
        if one.kind != "want" and not one.disputed and (not one.claimed or one.known_by)
    ]
    return choose(state, useful, text, CHECK_TOKENS).lines


def facts_request(
    profile: Profile, state: State, pieces: Sequence[Piece], facts: Sequence[Line], allowed: str
) -> ModelRequest:
    asked = (
        f"{who_you_are(state)}\n\nRecorded before this turn\n"
        f"{numbered_facts(state, _dated(state, facts), knowledge=True)}\n\n"
        f"The turn\n{numbered(pieces)}{allowed}"
    )
    return _request("facts", profile, asked, LONGEST_ANSWER)


def allowed_by_the_player(clashes: Iterable[Clash]) -> str:
    """What the player decided against the record. It is right from now on."""
    told = [f'- "{one.move}" now holds, and no longer: {one.fact}' for one in clashes]
    heading = "\n\nThe player has settled these, so they aren't mistakes\n"
    return heading + "\n".join(told) if told else ""


_ONES = (
    *("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
    *("eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen"),
    "nineteen",
)
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")


def numbers_in(text: str) -> set[int]:
    """The numbers in a text, in digits or in words up to ninety-nine."""
    found = {int(one.replace(",", "")) for one in re.findall(r"\d[\d,]*", text)}
    tens = 0
    for word in re.findall(r"[a-z]+", text.casefold()):
        ones = _ONES.index(word) if word in _ONES else None
        if ones is not None:
            found.add(tens + ones if 0 < ones < 10 else ones)
        tens = 10 * (_TENS.index(word) + 2) if word in _TENS else 0
        if tens:
            found.add(tens)
    return found


def _same_number(fact: Line, text: str) -> bool:
    return bool(numbers_in(fact.text.rpartition(":")[2]) & numbers_in(text))


_A_NUMBER = re.compile(
    r"\d|\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|\w+teen|\w+ty|"
    r"hundred|thousand|half|all|some|another|last|rest|pair|couple|dozen)\b",
    re.IGNORECASE,
)


def reports(
    found: Problems, pieces: Sequence[Piece], facts: Sequence[Line], settled: Collection[str] = ()
) -> tuple[list[Report], set[int], set[int]]:
    """What to look at again, what nobody is sure about, and which of the player's own words go
    against something that their character doesn't know."""
    by_number = {one.number: one for one in pieces}
    moved = any(_A_NUMBER.search(one.text) for one in pieces if one.side == "move")
    again: list[Report] = []
    unsure: set[int] = set()
    disputed: set[int] = set()
    for one in found.problems:
        piece = by_number.get(one.at)
        if not piece or not 0 < one.fact <= len(facts):
            continue
        fact = facts[one.fact - 1]
        if fact.ref in settled:
            continue
        if piece.side == "move":
            hidden = bool(fact.known_by) and YOU not in fact.known_by
            if hidden and piece.kind == "told" and one.kind == "contradicts":
                disputed.add(piece.number)
            continue
        if piece.side != "reply" or piece.kind == "context":
            continue
        if one.kind == "contradicts" and (piece.kind == "speech" or fact.claimed):
            continue  # what somebody says can't contradict anything
        if one.kind == "knows_too_much" and not fact.known_by:
            continue  # everybody knows it
        if fact.kind == "count" and (moved or _same_number(fact, piece.text)):
            continue  # the move may have changed it, and then the reply did that sum already
        if not one.sure:
            unsure.add(piece.number)
        elif all(before.piece != piece for before in again):
            again.append(Report(piece, fact, one.kind))
    return again[:MOST_REPAIRS], unsure, disputed


def could_have_heard(state: State, turns: Sequence[Turn], report: Report) -> bool:
    """Whether somebody who isn't listed as knowing a fact was there when it came up later.

    The record can miss that somebody found out. Then it is the record that is wrong, and not them.
    """
    shared = telling(report.piece.text) & telling(report.fact.text)
    if not shared:
        return False
    for turn in turns:
        scene = state.scenes.get(turn.node_id)
        if scene is None or turn.node_id < report.fact.turn:
            continue
        for who in {state.card(one) for one in scene.present}:
            if knows(state, report.fact.known_by, who):
                continue
            missed = {
                one.words
                for one in state.overheard.values()
                if one.turn == turn.node_id and not knows(state, one.known_by, who)
            }
            heard = (
                one.text
                for one in split(turn.player_input or "", turn.reply)
                if one.kind != "context" and one.text not in missed
            )
            if shared <= telling(" ".join(heard)):
                return True
    return False


def speaks_though_silent(state: State, pieces: Sequence[Piece]) -> list[Report]:
    """Somebody who can't act or speak is given a line. Code can see the plain cases by itself."""
    silent = {
        state.card(who): status for who, status in state.statuses.items() if not status.can_act
    }
    if not silent:
        return []
    names = short_names(cards(state).values())
    facts = {next(iter(one.about), ""): one for one in lines(state) if one.kind == "state"}
    found: list[Report] = []
    for before, piece in pairwise(pieces):
        if before.kind != "speech" or piece.kind != "told" or piece.side != "reply":
            continue
        words = piece.text.split()
        start = " ".join(words[:5])
        for name, who in names.items():
            if who in silent and who in facts and _SAYS.search(start) and name in start:
                found.append(Report(before, facts[who], "contradicts"))
    return found


_SAYS = re.compile(r"\b(?:says|said|asks|asked|answers|replies|whispers|mutters|adds|shouts)\b")


def settle_request(
    profile: Profile, state: State, pieces: Sequence[Piece], asked: Sequence[Report]
) -> ModelRequest:
    rows: list[str] = []
    for number, one in enumerate(asked, start=1):
        what = (
            "The sentence can't be true together with the fact."
            if one.kind == "contradicts"
            else "Somebody in the sentence knows something that they can't know."
        )
        fact = numbered_facts(state, _dated(state, [one.fact]), knowledge=True)
        fact = fact.removeprefix("[1] ")
        rows.append(
            f"Report {number}: {what}\nThe sentence, piece {one.piece.number}: {one.piece.text}\n"
            f"The recorded fact: {fact}"
        )
    told = f"{who_you_are(state)}\n\nThe turn\n{numbered(pieces)}\n\n" + "\n\n".join(rows)
    return _request("settle", profile, told, LONGEST_DECISION)


@dataclass(frozen=True)
class Settled:
    reply: str
    repairs: list[Repair]
    changed: set[int]
    """Pieces that say something else now, so that nothing in them may be recorded."""
    unsure: set[int]
    lost: list[tuple[str, str]]
    """Words that should have been changed and couldn't be, each with what is right."""


def settle(reply: str, asked: Sequence[Report], answer: Decisions, written: str) -> Settled:
    """Change only what is surely wrong."""
    text, repairs = reply, list[Repair]()
    changed, unsure = set[int](), set[int]()
    lost: list[tuple[str, str]] = []
    decided = {one.report: one for one in answer.decisions}
    for number, one in enumerate(asked, start=1):
        decision = decided.get(number)
        if decision is None or decision.verdict == "unsure":
            unsure.add(one.piece.number)
            continue
        if decision.verdict == "fine" or one.piece.text not in text:
            continue
        hidden = bool(one.fact.known_by) and YOU not in one.fact.known_by
        # Whoever saw a fact that the player's character doesn't know can't be allowed to write.
        instead = "" if hidden else " ".join(decision.instead.split())
        if lines_for_the_player(instead, written):
            instead = ""
        off = one.fact.kind == "count" and not _same_number(one.fact, instead)
        if off or instead == one.piece.text:  # no sums by a model
            unsure.add(one.piece.number)
            continue
        changed.add(one.piece.number)
        after = text.replace(one.piece.text, instead, 1)
        if instead or (_stands_alone(one.piece, text) and len(after) >= LEAST_LEFT * len(reply)):
            text = _tidy(after)
            repairs.append(Repair(one.piece.text, instead))
        else:
            lost.append((one.piece.text, "" if hidden else one.fact.text))
    return Settled(text, repairs, changed, unsure, lost)


def _stands_alone(piece: Piece, text: str) -> bool:
    """Whether the text still reads well without it. A spoken line needs the words around it."""
    if piece.kind == "speech":
        return any(line.strip() == piece.text for line in text.splitlines())
    return piece.text[:1].isupper() and piece.text.rstrip("*_)")[-1:] in ".!?…]"


def _tidy(text: str) -> str:
    parts = (re.sub(r"[^\S\n]{2,}", " ", part).strip() for part in re.split(r"\n\s*\n", text))
    return "\n\n".join(part for part in parts if re.search(r"\w", part))


def _request(prompt: str, profile: Profile, asked: str, tokens: int) -> ModelRequest:
    system = (PROMPTS / f"{prompt}.md").read_text("utf-8").strip()
    return ModelRequest(
        prompt,
        brief(profile, tokens),
        (Message("system", system), Message("user", asked)),
    )


def known_with(state: State, pieces: Sequence[Piece]) -> State:
    """The state with everybody whose name this turn brings up."""
    return introduce(state, "\n".join(one.text for one in pieces))[0]

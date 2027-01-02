"""Cuts a turn into numbered pieces, so that a model can say exactly where something is.

Code knows which pieces are speech. That is how a lie can never become a fact: whatever a model
says about a spoken piece, only a claim comes of it.
"""

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from ..markup import parse

Side = Literal["before", "move", "reply"]
PieceKind = Literal["told", "speech", "context", "screen"]


@dataclass(frozen=True)
class Piece:
    """`text` is exactly what stands in the story."""

    number: int
    side: Side
    kind: PieceKind
    text: str


_SENTENCE_END = re.compile(
    r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<=[.!?…])[*_)]*\s+(?=[^\sa-z])"
)
_QUOTED = re.compile(
    r'"[^"\n]*(?:"|$)|“[^”\n]*(?:”|$)|«[^»\n]*(?:»|$)|「[^」\n]*(?:」|$)', re.MULTILINE
)
_SCREEN = re.compile(r"(?:\[[^\[\]]+\]\s*)+")


def _sentences(text: str) -> Iterator[str]:
    start = 0
    for gap in _SENTENCE_END.finditer(text):
        yield text[start : gap.end()].strip()
        start = gap.end()
    yield text[start:].strip()


def _has_words(text: str) -> bool:
    return any(letter.isalnum() for letter in text)


def _reply(text: str) -> Iterator[tuple[PieceKind, str]]:
    for line in (one.strip() for one in text.splitlines()):
        if not line:
            continue
        if _SCREEN.fullmatch(line):
            yield "screen", line
            continue
        start = 0
        for quoted in _QUOTED.finditer(line):
            for one in _sentences(line[start : quoted.start()]):
                yield "told", one
            yield "speech", quoted.group()
            start = quoted.end()
        for one in _sentences(line[start:]):
            yield "told", one


def _move(text: str) -> Iterator[tuple[PieceKind, str]]:
    for segment in parse(text):
        if segment.kind in ("speech", "context"):
            yield segment.kind, segment.source
        else:
            for one in _sentences(segment.text):
                yield "told", one


def split(move: str, reply: str, before: Sequence[str] = ()) -> list[Piece]:
    """The pieces of a turn, counted from 1. `before` is older text that is read along with it."""
    found = [Piece(0, "before", kind, text) for one in before for kind, text in _reply(one)]
    found += [Piece(0, "move", kind, text) for kind, text in _move(move)]
    found += [Piece(0, "reply", kind, text) for kind, text in _reply(reply)]
    kept = [one for one in found if _has_words(one.text)]
    return [replace(one, number=number) for number, one in enumerate(kept, start=1)]


_HEADS: dict[Side, str] = {
    "before": "Earlier",
    "move": "The player's move, where I and me are the player's character",
    "reply": "The reply, where you are the player's character",
}
_MARKS: dict[PieceKind, str] = {
    "told": "",
    "speech": " speech",
    "context": " private",
    "screen": " screen",
}


def numbered(pieces: Sequence[Piece]) -> str:
    """The pieces as a model reads them."""
    lines: list[str] = []
    side = ""
    for piece in pieces:
        if piece.side != side:
            side = piece.side
            lines.append(f"{_HEADS[piece.side]}:")
        lines.append(f"[{piece.number}{_MARKS[piece.kind]}] {piece.text}")
    return "\n".join(lines)

"""Splits what someone wrote into actions, speech and context. Pure code, no model.

    *does something*    an action
    "says something"    speech
    (explains)          context, which nobody in the story can perceive
    anything else       plain

The outermost mark wins, so whatever is inside a mark belongs to it. A mark that is never closed
runs to the end of its paragraph. A backslash makes the next mark an ordinary character.
"""

import re
from dataclasses import dataclass
from typing import Literal

Kind = Literal["plain", "action", "speech", "context"]

_PARAGRAPH_BREAK = re.compile(r"(\n[^\S\n]*\n\s*)")
_ESCAPED = re.compile(r'\\([*"()\\“”«»「」])')
_QUOTES = {'"': '"”', "“": '”"', "«": "»", "「": "」"}


@dataclass(frozen=True)
class Segment:
    """`source` is exactly what was written, marks included. `text` is what is inside them."""

    kind: Kind
    text: str
    source: str
    closed: bool = True


def parse(text: str) -> list[Segment]:
    """Joining every segment's source gives the text back."""
    segments: list[Segment] = []
    for paragraph in _PARAGRAPH_BREAK.split(text):
        for segment in _paragraph(paragraph):
            if segment.kind == "plain" and segments and segments[-1].kind == "plain":
                before = segments.pop()
                segment = _plain(before.source + segment.source)
            segments.append(segment)
    return segments


def _plain(source: str) -> Segment:
    return Segment("plain", _ESCAPED.sub(r"\1", source), source)


def _paragraph(text: str) -> list[Segment]:
    segments: list[Segment] = []
    start = at = 0
    while at < len(text):
        if text[at] == "\\":
            at += 2
            continue
        found = _marked(text, at)
        if found is None:
            at += 1
            continue
        if found.kind == "plain":  # an empty mark, such as ""
            at += len(found.source)
            continue
        if at > start:
            segments.append(_plain(text[start:at]))
        segments.append(found)
        start = at = at + len(found.source)
    if start < len(text):
        segments.append(_plain(text[start:]))
    return segments


def _marked(text: str, at: int) -> Segment | None:
    """The segment that opens here, if one does."""
    mark = text[at]
    kind: Kind
    if mark == "*":
        kind = "action"
        opening = len(text) - at - len(text[at:].lstrip("*"))
        if not _touches(text, at + opening):  # as in 5 * 3
            return None
        inside, end = _action_end(text, at + opening)
    elif mark in _QUOTES:
        if mark == '"' and at and text[at - 1].isdigit() and not _touches(text, at + 1):
            return None  # inches, as in a 5" pipe
        kind, opening = "speech", 1
        inside, end = _first(text, at + 1, _QUOTES[mark])
    elif mark == "(":
        kind, opening = "context", 1
        inside, end = _nested(text, at + 1)
    else:
        return None
    closed = inside is not None
    if inside is None:
        inside = end = len(text.rstrip())
    content = text[at + opening : inside]
    if not content.strip():
        return _plain(text[at:end])
    return Segment(kind, _ESCAPED.sub(r"\1", content).strip(), text[at:end], closed)


def _touches(text: str, at: int) -> bool:
    return at < len(text) and not text[at].isspace()


# Each of these gives where the content ends and where the mark ends, or None if it never closes.


def _first(text: str, at: int, closers: str) -> tuple[int | None, int]:
    while at < len(text):
        if text[at] == "\\":
            at += 1
        elif text[at] in closers:
            return at, at + 1
        at += 1
    return None, at


def _nested(text: str, at: int) -> tuple[int | None, int]:
    depth, last = 1, None
    while at < len(text):
        if text[at] == "\\":
            at += 1
        elif text[at] == "(":
            depth += 1
        elif text[at] == ")":
            depth, last = depth - 1, at
            if depth == 0:
                break
        at += 1
    return last, (last or 0) + 1


def _action_end(text: str, at: int) -> tuple[int | None, int]:
    depth, last, end = 1, None, at
    while at < len(text):
        if text[at] == "\\":
            at += 2
            continue
        if text[at] != "*":
            at += 1
            continue
        after = at + len(text[at:]) - len(text[at:].lstrip("*"))
        if not text[at - 1].isspace():
            opens_word = text[at - 1] in '"“«「(' and text[after : after + 1].isalnum()
            depth, last, end = (depth + 1, last, end) if opens_word else (depth - 1, at, after)
        elif _touches(text, after):
            depth += 1
        if depth == 0:
            break
        at = after
    return last, end

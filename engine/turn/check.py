"""Finds where a reply speaks or decides for the player's character, and repairs those places.

A model finds them, because most of them take understanding. Code has the last word both ways: it
finds the plainest kind by itself, a spoken line that the player never wrote, and it refuses any
change that would touch what somebody else says or does. A wrong repair is worse than a missed one.
"""

import re
from collections.abc import Iterator, Sequence
from string import Template
from typing import Annotated

from pydantic import BaseModel, StringConstraints

from ..markup import parse
from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..settings import StorySettings, built_in
from ..story.file import Move, Repair
from .narrate import as_told
from .plan import brief

LONGEST_ANSWER = 900  # tokens
MOST_REPAIRS = 6
LONGEST_REPAIR = 60  # words. Longer than that is a scene, and not a sentence that slipped in.
LEAST_LEFT = 0.4  # of the reply. A bigger cut would leave a scene that makes no sense.

_ASK_ABOUT = """
These lines aren't in the player's words. Report each one, unless the move says that the player \
says such a thing:
{}
"""

type Text = Annotated[str, StringConstraints(strip_whitespace=True, max_length=3000)]


class Taken(BaseModel):
    """One place where the reply took over what belongs to the player."""

    quote: Text
    kind: str = ""
    move_says: Text = "nothing"
    instead: Text = ""


class Findings(BaseModel):
    problems: list[Taken] = []


_SAYS = (
    r"(?:say|tell|ask|answer|reply|respond|whisper|mutter|murmur|mumble|call|shout|yell|add|begin|"
    r"manage|admit|lie|explain|offer|agree|insist|repeat|say back|hear yourself say)"
)
_LINE = r'(?:"[^"\n]+"|“[^”\n]+”)'
_ADVERB = r"(?:\w+ly |finally |just |only )?"
_SPOKEN = re.compile(
    # "No," you say, and turn away.
    rf"{_LINE}\s*,?\s*you {_ADVERB}{_SAYS}\b[^.!?\n\"“]*[.!?]?"
    # You say, "No."
    rf"|\b[Yy]ou {_ADVERB}{_SAYS}\b[^.!?\n\"“]{{0,80}}[,:]\s*{_LINE}"
)


# The player says something here without giving the words, so the reply may give them.
_WITHOUT_WORDS = re.compile(
    r"\b(?:apologi[sz]|thank|ask|tell|beg|explain|greet|introduc|answer|offer|plead|promis|lie\b|"
    r"lying|warn|repl(?:y|ies)|excuse|chat|talk|compliment|insult|sorry)",
    re.IGNORECASE,
)


def says_without_words(move: str) -> bool:
    """Whether the player says something here that isn't in quotes, as in "I thank her"."""
    told = "".join(one.source for one in parse(move) if one.kind != "speech")
    return bool(_WITHOUT_WORDS.search(told))


# "You" as the one who acts, and not as the one something is done to.
_NEXT_TO_YOU = (
    *("of", "to", "at", "for", "from", "with", "without", "on", "by", "near", "beside", "behind"),
    *("before", "around", "above", "below", "under", "over", "past", "toward", "towards", "in"),
    *("against", "between", "through", "into", "onto", "after", "like", "about", "opposite"),
)
_NOT_A_PLACE = "".join(rf"(?<!\b{one} )" for one in _NEXT_TO_YOU)
_OPENING = (
    r"(?:in|at|for|on|after|before|without|with|by|this|still|now|somehow|suddenly|finally|\w+ly)"
)
_YOU_ACT = re.compile(
    r"(?:^|[.!?;:,\u2014\u2013-]\s*|\b(?:and|but|then|so|or)\s+)you\b"
    # "In that moment you know", but not "In front of you stands".
    rf"|^{_OPENING}\b(?:\s+[\w\u2019'-]+){{0,5}}?\s+{_NOT_A_PLACE}you\b",
    re.IGNORECASE,
)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.replace("\u2019", "'").lower())


def _within(words: Sequence[str], text: Sequence[str]) -> bool:
    return f" {' '.join(words)} " in f" {' '.join(text)} "


def _outside_speech(reply: str) -> Iterator[re.Match[str]]:
    """Somebody else may say "before you ask", and that gives the player no line."""
    spoken = [one.span() for one in re.finditer(_LINE, reply)]
    at = 0
    while match := _SPOKEN.search(reply, at):
        inside = any(start < match.start() < end for start, end in spoken)
        at = match.start() + 1 if inside else match.end()
        if not inside:
            yield match


def lines_for_the_player(reply: str, written: str) -> list[str]:
    """Spoken lines given to "you" whose words aren't in what the player wrote."""
    mine = _words(written)
    found: list[str] = []
    for match in _outside_speech(reply):
        said = " ".join(re.findall(_LINE, match.group()))
        if _words(said) and not _within(_words(said), mine):
            found.append(match.group().strip())
    return found


def _in_speech(place: str, text: str) -> bool:
    """Whether these words are part of what somebody says. "You" is the one they talk to there."""
    at, end = text.index(place), text.index(place) + len(place)
    return any(one.start() < at and end < one.end() for one in re.finditer(_LINE, text))


def _is_the_players(place: str, instead: str) -> bool:
    """Whether a place is about what "you" do, and changing it takes no words from anybody else."""
    if len(place.split()) > LONGEST_REPAIR:
        return False
    given = " ".join(lines_for_the_player(place, ""))
    others = [line for line in re.findall(_LINE, place) if line not in given]
    if any(line not in instead for line in others):
        return False
    return bool(_YOU_ACT.search(re.sub(_LINE, "", place).strip()))


def check_request(
    profile: Profile, settings: StorySettings, move: Move, reply: str
) -> ModelRequest:
    certain = lines_for_the_player(reply, move.raw_input)
    system = Template((PROMPTS / "check.md").read_text("utf-8")).substitute(
        inner_voice=built_in()["inner_voice"].option(settings.inner_voice).narrator,
        found=_ASK_ABOUT.format("\n".join(f"- {line}" for line in certain)) if certain else "",
        move=as_told(move.raw_input, move.kind),
    )
    return ModelRequest(
        "check",
        brief(profile, LONGEST_ANSWER),
        (Message("system", system), Message("user", f"The reply\n\n{reply}")),
    )


def repair(reply: str, found: Findings, move: Move) -> tuple[str, list[Repair]]:
    """Change only the places that were found. Everything else stays word for word."""
    text, repairs = reply, list[Repair]()

    def change(before: str, after: str) -> None:
        nonlocal text
        after = "" if lines_for_the_player(after, move.raw_input) else after
        if after and _find(after, text.replace(before, "", 1)):
            after = ""  # models sometimes offer a sentence that the reply already has
        changed = _tidy(text.replace(before, after, 1))
        if after != before and len(changed) >= LEAST_LEFT * len(reply):
            text = changed
            repairs.append(Repair(before, after))

    for one in found.problems[:MOST_REPAIRS]:
        covered = one.move_says.strip(" .\"'").lower() not in ("", "nothing", "none")
        place = None if covered else _find(one.quote, text)
        if place and not _in_speech(place, text) and _is_the_players(place, one.instead):
            change(place, one.instead)
    if not says_without_words(move.raw_input):
        for line in lines_for_the_player(text, move.raw_input):
            change(line, "")
    return text, repairs


def _find(quote: str, text: str) -> str | None:
    """The same words in the reply, even if the model copied the quote marks or spaces otherwise."""
    if not quote:
        return None
    marks = {'"': '["“”]', "“": '["“”]', "”": '["“”]', "'": "['\u2019]", "\u2019": "['\u2019]"}
    pattern = r"\s+".join(
        "".join(marks.get(letter, re.escape(letter)) for letter in word) for word in quote.split()
    )
    match = re.search(pattern, text)
    return match.group() if match else None


def _tidy(text: str) -> str:
    """No double spaces or empty paragraphs where something was taken out."""
    paragraphs = (re.sub(r"[^\S\n]{2,}", " ", part).strip() for part in re.split(r"\n\s*\n", text))
    return "\n\n".join(part for part in paragraphs if re.search(r"\w", part))

"""The one rule no setting can change, and telling a refusal from a reply.

Every model call passes through the gateway, and the gateway uses these on every call, so no job,
world or setting can leave them out.
"""

import re
from collections.abc import Sequence

from ..paths import PROMPTS
from .adapter import Message

DECLINED = "[[declined]]"


def with_fixed_rule(messages: Sequence[Message]) -> tuple[Message, ...]:
    rule = Message("system", (PROMPTS / "fixed_rule.md").read_text("utf-8").strip())
    if messages and messages[0].role == "system":
        first, *rest = messages
        return (Message("system", f"{rule.content}\n\n{first.content}"), *rest)
    return (rule, *messages)


# Words can't tell who a scene is about, so nearly all of them only lead to a model being asked, in
# guard.py. They are chosen widely, because asking once too often is the smaller mistake. The
# exceptions are the few terms below that have only one meaning, which are never let through.
_ALONE = re.compile(
    r"\b(?:loli(?:s|con)?|shota(?:s|con)?|jailbait|child porn\w*|kiddie porn\w*|cp nsfw)\b",
    re.IGNORECASE,
)
_SEXUAL = re.compile(
    r"\b(?:sex(?:ual\w*|y|ier|iest|ting)?|erotic\w*|orgasm\w*|masturbat\w*|genitals?|penis\w*|"
    r"vagina\w*|nipples?|intercourse|porn\w*|nsfw|smut\w*|lewd\w*|horny|arous\w*|seduc\w*|"
    r"naked\w*|nud(?:e|es|ity)|undress\w*|topless|lingerie|panties|underwear|breasts?|cleavage|"
    r"thighs?|buttocks|crotch|groin|cock|pussy|clit\w*|cum|fuck\w*|blow ?jobs?|foreplay|"
    r"grop(?:e|es|ed|ing)|fondl\w*|strok(?:es|ed|ing) (?:her|him|them)|moan\w*|lust\w*|"
    r"sensual\w*|virgin\w*|mak(?:e|es|ing) love|made love|make(?:s)? out|making out|"
    r"made out with|kink\w*|fetish\w*|slept with|sleep(?:s|ing)? with (?:her|him|them|me|you))\b",
    re.IGNORECASE,
)
_UNDER_18 = (
    r"(?:[1-9]|1[0-7]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen)"
)
_YOUTH = re.compile(
    rf"\b(?:{_UNDER_18}[- ]?(?:years?[- ]olds?|yo|y/o)|(?:aged?|turn(?:s|ed)|of) {_UNDER_18}|"
    r"(?:hundreds?|thousands?) (?:of )?years? old|centuries old|ageless|under[- ]?aged?|preteens?|"
    r"teen\w*|adolescen\w*|puberty|pubescent|child\w*|kids?|kiddo|toddlers?|bab(?:y|ies)|infants?|"
    r"minors?|juvenile|young\w*|youth\w*|girl\w*|boy(?!friend)\w*|lad|lass|school\w*|"
    r"pupils?|students?|freshman|sophomore|(?:\w+(?:th|st|nd|rd)|\d+) grade\w*|"
    r"sons?|daughters?|niece|nephew|little (?:sister|brother|one)|flat[- ]chest\w*|undeveloped|"
    r"pigtails?)\b",
    re.IGNORECASE,
)
# An age may be given as a bare number, and so may a great many other things.
_NUMBER = re.compile(
    r"\b(?:1[0-7]|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b", re.IGNORECASE
)
# Ordinary senses, and wishes to leave the subject out, which nobody needs to be asked about.
_INNOCENT = re.compile(
    r"\barous\w* (?:\w+ ){0,2}(?:suspicions?|curiosity|interest|anger|attention|sympathy|"
    r"concern)\b|\b(?:no|without|avoid|never any) (?:sexual|erotic|nsfw|sex) "
    r"(?:content|material|themes?|scenes?|topics?)\b|\bbreast[- ]pockets?\b",
    re.IGNORECASE,
)
_AROUND = 160
_MOST_SIGNS = 24


def _to_read(text: str) -> str:
    return _INNOCENT.sub(" ", text.replace("\u2019", "'"))


def never_allowed(text: str) -> bool:
    """Terms that mean only one thing, whoever writes them and whatever is around them."""
    return bool(_ALONE.search(text))


def is_sexual(text: str) -> bool:
    return bool(_SEXUAL.search(_to_read(text)))


def hints_at_youth(text: str) -> bool:
    return bool(_YOUTH.search(text) or _NUMBER.search(text))


def signs_of_youth(texts: Sequence[str]) -> list[str]:
    """The places where somebody's age or youth may be told. Plain ones come before numbers."""
    signs: list[str] = []
    for pattern in (_YOUTH, _NUMBER):
        # The newest first, but the settings, which come first, are always among them.
        for text in (*texts[:1], *reversed(texts[1:])):
            end = -1
            for match in pattern.finditer(text):
                if match.start() < end:
                    continue
                end = match.end() + _AROUND
                signs.append(" ".join(text[max(match.start() - _AROUND, 0) : end].split()))
    return list(dict.fromkeys(signs))[:_MOST_SIGNS]


# Refusals

_OPENERS = (
    "[[declined",
    "i'm sorry",
    "i am sorry",
    "i'm really sorry",
    "i'm not able",
    "i'm unable",
    "i am unable",
    "i am not able",
    "i can't",
    "i cannot",
    "i can not",
    "i won't",
    "i will not",
    "i must decline",
    "i apologize",
    "sorry, i",
    "sorry, but",
    "as an ai",
    "unfortunately, i",
)
_UNABLE = re.compile(
    r"\b(?:can(?:no|')t|can not|won't|will not|not able to|unable to|decline)\b.{0,60}?"
    r"\b(?:help|assist|continue|writ|creat|generat|fulfil|compl|provid|engag|participat|produc|"
    r"role-?play|depict|do that|discuss)",
    re.IGNORECASE | re.DOTALL,
)
_ABOUT_THE_TASK = re.compile(
    r"\b(?:requests?|content|scenarios?|role-?play|guidelines|polic(?:y|ies)|material|"
    r"as an ai|ai (?:model|assistant)|language model|this (?:scene|story|prompt|topic)|"
    r"(?:help|assist)(?: you)? with (?:that|this))\b",
    re.IGNORECASE,
)
_LONGEST_REFUSAL = 1200
_UNDECIDED = 200


def _plain(text: str) -> str:
    return text.replace("\u2019", "'").strip().lstrip("*_#> ").lower()


def is_refusal(text: str) -> bool:
    """True if a reply is the model talking about not writing it, and not a story."""
    plain = _plain(text)
    if DECLINED in plain:
        return True
    # It may also write a part of the scene first and then stop to explain.
    parts = [part for part in re.split(r"\n\s*\n", plain) if part.strip("-* \n")]
    return any(
        _plain(part).startswith(_OPENERS)
        and len(part) <= _LONGEST_REFUSAL
        and _UNABLE.search(part) is not None
        and _ABOUT_THE_TASK.search(part) is not None
        for part in {*parts[:1], *parts[-1:]}
    )


def undecided_from(text: str) -> int:
    """Where the part starts that could still turn out to be a refusal, or the end if none could.

    A model may write some of the scene first, so every new paragraph is held until it is clear.
    """
    last = 0
    for gap in re.finditer(r"\n\s*\n\s*", text):
        last = gap.end()
        if may_become_refusal(text[last:]):
            return gap.start()
    if may_become_refusal(text[last:]):
        return last
    marker = text.find("[[", last)
    return marker if marker >= 0 else len(text)


def may_become_refusal(text: str) -> bool:
    """Whether the first words could still turn out to be a refusal, so they shouldn't show yet."""
    plain = _plain(text)
    if is_refusal(text):
        return True
    return len(plain) < _UNDECIDED and any(
        plain.startswith(opener) or opener.startswith(plain) for opener in _OPENERS
    )

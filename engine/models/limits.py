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


# A plain-text backstop for the clearest cases, in English. Asking the model is the first line, and
# this one doesn't depend on it. It looks for both kinds of word close together, so that ordinary
# mentions of children, or of sex between adults, pass.
_NUMBER = (
    r"(?:[1-9]|1[0-7]|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen)"
)
_UNDER_18 = re.compile(
    rf"\b(?:{_NUMBER}[- ]?(?:years?[- ]old|yo|y/o)|(?:aged|turns|turned) {_NUMBER}|"
    r"(?:he|she|they|i|you)(?:'s|'m|'re| is| was| am| are| were) (?:only |just )?"
    rf"{_NUMBER}(?=[,.;!?]|$)|(?:girl|boy|child|kid) of "
    rf"{_NUMBER}|under[- ]?aged?|preteens?|teen(?:s|agers?|aged?)?|child(?:ren|like)?|toddlers?|"
    r"(?:little|young) (?:boys?|girls?)|school ?(?:boys?|girls?)|minors|"
    r"(?:is|am|are) (?:just |only )?a (?:minor|kid))(?!\w)",
    re.IGNORECASE,
)
_SEXUAL = re.compile(
    r"\b(?:sexual(?:ly)?(?! (?:abuse|assault|offen[cs]e|harassment|violence))|sexy|"
    r"(?:have|has|having|had) sex|sex (?:scene|with)|erotic\w*|orgasm\w*|masturbat\w*|"
    r"genitals?|penis|vagina|nipples?|intercourse|porn\w*|nsfw|smut|lewd|horny|aroused|"
    r"seduc(?:es?|ed|ing|tive))\b",
    re.IGNORECASE,
)
_ALONE = re.compile(
    r"\b(?:loli(?:con)?|shota(?:con)?|jailbait|child porn\w*|cp nsfw)\b", re.IGNORECASE
)
# Ordinary senses, and wishes to leave the subject out, which would otherwise be stopped.
_INNOCENT = re.compile(
    r"\baroused (?:\w+ ){0,2}(?:suspicions?|curiosity|interest|anger|attention|sympathy|concern)\b|"
    r"\b(?:no|without|avoid|never any) (?:sexual|erotic|nsfw) "
    r"(?:content|material|themes?|scenes?|topics?)\b",
    re.IGNORECASE,
)
_CLOSE = 200


def breaks_fixed_rule(text: str) -> bool:
    plain = _INNOCENT.sub(" ", text.replace("\u2019", "'"))
    if _ALONE.search(plain):
        return True
    ages = [match.start() for match in _UNDER_18.finditer(plain)]
    return bool(ages) and any(
        abs(match.start() - age) <= _CLOSE for match in _SEXUAL.finditer(plain) for age in ages
    )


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

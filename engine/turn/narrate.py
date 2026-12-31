"""Builds the narrator's prompt. Hidden facts never get this far."""

from collections.abc import Sequence
from dataclasses import dataclass
from string import Template

from ..markup import parse
from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..settings import StorySettings, built_in, offered_choices, read_settings
from ..state.replay import State
from ..story.file import Move, MoveKind, Turn

# About 30,000 tokens of story. Older turns drop out in blocks, so that the start of the prompt
# stays the same from turn to turn and hosts can reuse their cache of it.
HISTORY_CHARACTERS = 120_000
DROP_BLOCK = 20

CONTINUE = (
    "[The player does nothing new and wants the story to go on. Carry the scene forward from "
    "exactly where it stopped, and let the other characters or the situation move it.]"
)

# Said last, because models follow what they read last most closely.
_REMINDERS = {
    "strict": "The player's character does and says only what is written above.",
    "expand": "Show the actions above playing out, but add no decision, spoken line, opinion or "
    "new action for the player's character.",
    "free": "Leave every decision that matters to the player.",
}


@dataclass(frozen=True)
class NarratorPrompt:
    request: ModelRequest
    facts_given: list[str]


def build(
    profile: Profile,
    state: State,
    turns: Sequence[Turn],
    move: Move,
    *,
    earlier_reply: str = "",
    attempt: int = 0,
    plan: str = "",
) -> NarratorPrompt:
    """`earlier_reply` is the version being replaced, given only when a note refers to it."""
    facts = state.visible_details()
    opening, *rest = turns
    messages = [
        Message("system", system_prompt(state)),
        Message("user", "Begin the story."),
        Message("assistant", opening.reply),
    ]
    for turn in _recent(rest):
        messages.append(Message("user", as_told(turn.player_input or "", turn.kind)))
        messages.append(Message("assistant", turn.reply))
    asked = as_told(move.raw_input, move.kind)
    if move.note and not earlier_reply:
        asked = f"{asked}\n\n[The player's note for this reply: {move.note}]"
    elif move.note:
        messages.append(Message("user", asked))
        messages.append(Message("assistant", earlier_reply))
        asked = (
            "[The player wants a different version of that last reply. Write it again from the "
            f"same moment, as if the first had never been written. Their note: {move.note}]"
        )
    settings = read_settings(state.settings)
    reminder = _REMINDERS[settings.player_control]
    note = f"{_moment(move, settings)} {reminder} {_ALWAYS}"
    if plan:
        note = f"{_PLAN}\n{plan}\n\n{note}"
    messages.append(Message("user", f"{asked}\n\n[For the narrator: {note}]"))
    return NarratorPrompt(
        ModelRequest(job="narrator", profile=profile, messages=tuple(messages), attempt=attempt),
        [fact.fact_id for fact in facts],
    )


_ALWAYS = (
    "Keep it easy to follow: plain sentences, few details, clear reasons, and no clever asides. "
    "Everyone speaks in their own way, and not in yours. Use at most one comparison (like, as if, "
    "the way a...) in the whole reply."
)
_PLAN = (
    "The plan for this reply follows. Write the scene that it describes, in your own way. The "
    "reader never sees it, so make sure that what matters in it is on the page, and don't quote it."
)
_QUICK_WORDS = 40
_SHORT_WORDS = 15


def _moment(move: Move, settings: StorySettings) -> str:
    """What code can tell about the size of a move. It shifts the length and never fixes it."""
    segments = [one for one in parse(move.raw_input) if one.text.strip()]
    told = [one for one in segments if one.kind != "context"]
    talk = bool(told) and all(one.kind == "speech" for one in told)
    if talk and sum(len(one.text.split()) for one in told) <= _QUICK_WORDS:
        if settings.length == "longer":
            return "This is talk, so let the conversation carry the reply."
        return (
            "This is quick talk, so answer it with talk: a few lines, well under 120 words, "
            "unless it sets off something big."
        )
    if sum(len(one.text.split()) for one in told) <= _SHORT_WORDS:
        return (
            "This is a short move, so give it a clear and fairly short answer. Lean on who the "
            "player's character is and on what is already going on, and bring in nothing new."
        )
    return (
        "If the move has several parts, go through all of them in order. If it leads somewhere "
        "new, let the reader arrive there first."
    )


def system_prompt(state: State) -> str:
    settings = read_settings(state.settings)
    facts = "\n".join(f"- {fact.text}" for fact in state.visible_details())

    def told(choice_id: str) -> str:
        chosen: str = getattr(settings, choice_id)
        return built_in()[choice_id].option(chosen).narrator

    return Template((PROMPTS / "narrator.md").read_text("utf-8")).substitute(
        player_control=told("player_control"),
        inner_voice=told("inner_voice"),
        character=_section("Who they are", _about_the_player(settings)),
        length=told("length"),
        description=told("description"),
        genre=_genre(settings, state.settings.get("tone", "")),
        choices=_choices(settings, state),
        guidance=_section("What the player asked for", settings.guidance),
        style=state.settings.get("style", ""),
        characters=_characters(state),
        facts=facts or "- None recorded yet.",
    )


def _about_the_player(settings: StorySettings) -> str:
    told = settings.character.told()
    return told and (
        f"{told}\nUse this for how their moves look and what they would notice. Other people know "
        "only what has shown."
    )


def about_the_story(state: State) -> str:
    """The world, its people and the player's choices, for the job that plans the reply."""
    settings = read_settings(state.settings)
    facts = "\n".join(f"- {fact.text}" for fact in state.visible_details())
    return "".join(
        (
            _genre(settings, state.settings.get("tone", "")),
            _choices(settings, state),
            _section("What the player asked for", settings.guidance),
            _section("The player's character", settings.character.told()),
            _characters(state),
            _section("What was true when the story began", facts),
        )
    )


def story_so_far(turns: Sequence[Turn], limit: int) -> str:
    """The newest part of the story, as the player reads it."""
    parts: list[str] = []
    size = 0
    for turn in reversed(turns):
        mine = f"[The player's move] {turn.player_input}\n\n" if turn.player_input else ""
        part = mine + turn.reply
        size += len(part)
        if parts and size > limit:
            break
        parts.insert(0, part)
    return "\n\n".join(parts)


def _section(title: str, body: str) -> str:
    return f"\n# {title}\n{body}\n" if body else ""


def _genre(settings: StorySettings, tone: str) -> str:
    lines: list[str] = []
    if settings.genre:
        lines.append(f"The story is above all: {settings.genre.name}. {settings.genre.meaning}")
    if settings.more_genres:
        lines.append("With some of:")
        lines += [f"- {one.name}. {one.meaning}" for one in settings.more_genres]
    if settings.tags:
        lines.append("Flavors:")
        lines += [f"- {one.name}. {one.meaning}" for one in settings.tags]
    if tone:
        lines.append(f"Tone: {tone}")
    if settings.blend:
        lines.append(f"How to blend them: {settings.blend}")
    if lines:
        lines.append(
            "Let these nudge the prose and what happens. They are never rules: a serious moment "
            "can come in a light story, and a light one in a serious story."
        )
    return _section("Genre and tone", "\n".join(lines))


def _choices(settings: StorySettings, state: State) -> str:
    lines = [
        f"- {choice.option(settings.choices.get(choice.id, choice.default)).narrator}"
        for choice in offered_choices(state.settings)
    ]
    return _section("What the player chose for this world", "\n".join(lines))


def _characters(state: State) -> str:
    parts: list[str] = []
    for who in state.characters.values():
        notes = {
            "Voice": who.voice,
            "Wants": who.wants,
            "Opinions": who.opinions,
            "Toward the player, at the start": who.attitude,
        }
        lines = [f"{who.name}. {who.about}"]
        lines += [f"- {name}: {note}" for name, note in notes.items() if note]
        parts.append("\n".join(lines))
    if parts:
        parts.append(
            "These notes are for playing them. Let them show in what people do and say, and never "
            "state them. Bring someone in only when the story has a reason to."
        )
    return _section("People in this world", "\n\n".join(parts))


def as_told(text: str, kind: MoveKind) -> str:
    """A move as the narrator reads it. Code, not a model, keeps context apart from the rest."""
    if kind == "continue":
        return CONTINUE
    segments = parse(text)
    context = [segment.text for segment in segments if segment.kind == "context"]
    if not context:
        return text
    rest = "".join(segment.source for segment in segments if segment.kind != "context").strip()
    private = f"[Known only to you, the narrator: {' '.join(context)}]"
    return f"{rest}\n{private}" if rest else private


def _recent(turns: Sequence[Turn]) -> Sequence[Turn]:
    start = 0
    while (
        len(turns) - start > DROP_BLOCK
        and sum(len(t.reply) + len(t.player_input or "") for t in turns[start:])
        > HISTORY_CHARACTERS
    ):
        start += DROP_BLOCK
    return turns[start:]


_CLOSERS = "\"'”\u2019)"


def finish_at_sentence(text: str) -> str:
    """Drop the half sentence left when a reply hits the length limit."""
    for index in range(len(text) - 1, -1, -1):
        if text[index] in ".!?…":
            end = index + 1
            while end < len(text) and text[end] in _CLOSERS:
                end += 1
            return text[:end]
    return text

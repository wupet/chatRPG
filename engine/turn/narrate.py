"""Builds the narrator's prompt. Hidden facts never get this far."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from string import Template

from ..markup import parse
from ..models.adapter import Message, ModelRequest
from ..models.profiles import Profile
from ..paths import PROMPTS
from ..settings import (
    StorySettings,
    built_in,
    notes_by_author,
    offered_choices,
    read_settings,
)
from ..state.events import YOU
from ..state.memory import knows, minors, name_of
from ..state.replay import State
from ..story.file import Move, MoveKind, Turn
from .recall import NEVER_TELL, Recall, for_the_narrator

# About 30,000 tokens of story. Older turns drop out in blocks, so that the start of the prompt
# stays the same from turn to turn and hosts can reuse their cache of it.
HISTORY_CHARACTERS = 120_000
DROP_BLOCK = 20

CONTINUE = (
    "[The player does nothing new and wants the story to go on. Carry the scene forward from "
    "exactly where it stopped, and let the other characters or the situation move it.]"
)


@dataclass(frozen=True)
class NarratorPrompt:
    request: ModelRequest
    facts_given: list[str]
    left_out: list[str]


def build(
    profile: Profile,
    state: State,
    turns: Sequence[Turn],
    move: Move,
    *,
    earlier_reply: str = "",
    attempt: int = 0,
    plan: str = "",
    memory: bool = False,
) -> NarratorPrompt:
    """`earlier_reply` is the version being replaced, given only when a note refers to it.

    What was recorded for this scene goes in last, with the move. The start of the prompt then
    stays the same from turn to turn, and it is read right before writing.
    """
    facts = [fact.fact_id for fact in state.visible_details() if fact.source == "pack"]
    recalled, found = (
        for_the_narrator(state, move.raw_input, turns[-1].reply) if memory else ("", Recall())
    )
    opening, *rest = turns
    messages = [
        Message("system", system_prompt(state)),
        Message("user", "Begin the story."),
        Message("assistant", opening.reply),
    ]
    for turn in _recent(rest):
        messages.append(Message("user", as_told(turn.player_input or "", turn.kind)))
        messages.append(Message("assistant", as_recorded(state, turn)))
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
    who = f'"You" are {settings.character.name}.' if settings.character.name else ""
    note = " ".join(
        part for part in (who, _moment(move, settings), _ALWAYS, profile.wording) if part
    )
    if plan:
        note = f"{_PLAN}\n{plan}\n\n{note}"
    if move.accepted:
        note = f"{_overruled(move)}\n\n{note}"
    if recalled:
        note = f"{recalled}\n\n{note}"
    messages.append(Message("user", f"{asked}\n\n[For the narrator: {note}]"))
    return NarratorPrompt(
        ModelRequest(
            job="narrator",
            profile=profile,
            messages=tuple(messages),
            attempt=attempt,
            ages=recorded_ages(state),
        ),
        [*facts, *(line.ref for line in found.lines)],
        [line.ref for line in found.left_out],
    )


def _overruled(move: Move) -> str:
    """The player was warned and wants it like this, so their move is what is true."""
    rows = [
        f'- "{one.move}" is true now, and this isn\'t anymore: {one.fact}' for one in move.clashes
    ]
    how = f"\nHow it fits, in the player's words: {move.how}" if move.how else ""
    return "The player's move changes what was true before.\n" + "\n".join(rows) + how


def as_recorded(state: State, turn: Turn) -> str:
    """A reply without the words that lost to what is recorded."""
    text = turn.reply
    for one in state.overruled.get(turn.node_id, ()):
        text = text.replace(one.words, one.instead, 1)
    return re.sub(r"[^\S\n]{2,}", " ", text)


def recorded_ages(state: State) -> str:
    """Everybody with any sign of being under 18, and every sign there is about them."""
    return "\n".join(
        f"- {name_of(state, card)}: " + "; ".join(dict.fromkeys(one.text for one in signs))
        for card, signs in minors(state).items()
    )


_PLAN = (
    "The plan for this reply follows. Write the scene that it describes, in your own way. The "
    "reader never sees it, so make sure that what matters in it is on the page, and don't quote it."
)
# Said last, because models follow what they read last most closely.
_ALWAYS = (
    "Tell it the way a good storyteller would tell it aloud to a friend, in everyday words and "
    "complete sentences. End where the player can answer or act."
)
_QUICK_WORDS = 40
_BRIEF_WORDS = 15


def _moment(move: Move, settings: StorySettings) -> str:
    """What code can tell about the size of a move. It shifts the reply and never fixes it."""
    if move.kind == "continue":
        return ""
    segments = [one for one in parse(move.raw_input) if one.text.strip()]
    told = [one for one in segments if one.kind != "context"]
    size = sum(len(one.text.split()) for one in told)
    if told and all(one.kind == "speech" for one in told) and size <= _QUICK_WORDS:
        if settings.length == "longer":
            return (
                "This is talk, so begin with the answer, and let the conversation carry the reply."
            )
        return (
            "This is quick talk, so begin with the answer and keep it to a few lines, well "
            "under 120 words, unless it sets off something big."
        )
    if size <= _BRIEF_WORDS:
        return (
            "This move is brief. Fill in what it leaves out, from who the character is and what is "
            "already going on, and give it a clear and fairly short answer."
        )
    return (
        "The reader has just read this move. Open with what somebody else does or says because of "
        "it, or with what it changes, and tell only the parts that it skips."
    )


def system_prompt(state: State) -> str:
    settings = read_settings(state.settings)
    facts = _world_facts(state)
    authors, mine = notes_by_author(state.settings)

    def told(choice_id: str) -> str:
        chosen: str = getattr(settings, choice_id)
        return built_in()[choice_id].option(chosen).narrator

    return Template((PROMPTS / "narrator.md").read_text("utf-8")).substitute(
        character=about_the_player(settings),
        inner_voice=told("inner_voice"),
        examples=(PROMPTS / "examples.md").read_text("utf-8").strip(),
        length=told("length"),
        description=told("description"),
        genre=_genre(settings, state.settings.get("tone", "")),
        choices=_choices(settings, state),
        authors_notes=_section("Notes from the world's author", authors),
        guidance=_section("What the player asked for", mine and f"{_MINE}\n{mine}"),
        style=state.settings.get("style", ""),
        characters=_characters(state),
        facts=facts or "- None recorded yet.",
    )


def _world_facts(state: State) -> str:
    """What came with the world and still holds. The rest goes in with the move."""
    rows: list[str] = []
    hidden = False
    for fact in state.visible_details():
        if fact.source != "pack":
            continue
        unknown = not knows(state, fact.known_by, YOU)
        hidden = hidden or unknown
        rows.append(f"- {fact.text}" + (" (The player's character doesn't know this.)" * unknown))
    return "\n".join([*rows, *([NEVER_TELL] if hidden else [])])


_MINE = (
    "These are the player's own notes. Where they differ from the author's notes, the tags, the "
    "style or the description, these count."
)


def about_the_player(settings: StorySettings) -> str:
    """Always says something, so that no job ever has to guess who the player is."""
    told = settings.character.told()
    if not told:
        return (
            "The player hasn't described their character. Take who they are only from the facts "
            "about them and from what the story has shown, and make nothing up about their past."
        )
    return (
        f"{told}\nThis is who they are in this story, along with what the facts say about their "
        "part in it. Use it for what they would notice and what they are able to do. Other people "
        "know only what has shown, so nobody knows their name before they have heard it. Where "
        'these notes don\'t say how to refer to them, other people say "they".'
    )


def about_the_story(state: State) -> str:
    """The world, its people and the player's choices, for the job that plans the reply."""
    settings = read_settings(state.settings)
    authors, mine = notes_by_author(state.settings)
    facts = _world_facts(state)
    return "".join(
        (
            _genre(settings, state.settings.get("tone", "")),
            _choices(settings, state),
            _section("Notes from the world's author", authors),
            _section("What the player asked for", mine and f"{_MINE}\n{mine}"),
            _section("The player's character", about_the_player(settings)),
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
        lines.append("Tags:")
        lines += [
            f"- {one.name}{f' ({one.type})' if one.type else ''}. {one.meaning}"
            for one in settings.tags
        ]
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

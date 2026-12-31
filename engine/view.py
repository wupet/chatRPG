"""The only code that turns state into something a player can see.

No type here has a field for a hidden fact, so nothing hidden can be sent by accident.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from .models.profiles import Profile
from .packs import Pack
from .story.file import Move, StoryFile, Turn
from .turn.runner import Progress, TextAdded, TextSoFar, TurnSaved


class Problem(BaseModel):
    """Something went wrong: what happened, and what to do about it."""

    code: str
    title: str
    help: str


class TurnView(BaseModel):
    id: int
    move_id: int | None
    input: str | None
    reply: str


class MoveView(BaseModel):
    """A move with no saved reply yet. `problem` is empty while it is being written."""

    id: int
    input: str
    partial: str
    problem: Problem | None


class StoryView(BaseModel):
    id: str
    title: str
    world: str
    turns: list[TurnView]
    open_move: MoveView | None


class StorySummary(BaseModel):
    id: str
    title: str
    world: str
    turn_count: int
    last_line: str
    last_opened: str | None
    problem: Problem | None


class WorldView(BaseModel):
    id: str
    name: str
    summary: str
    first_line: str


class ModelView(BaseModel):
    id: str
    label: str
    about: str
    needs_key: bool


class SettingsView(BaseModel):
    narrator: str
    models: list[ModelView]
    key_status: Literal["ready", "missing", "unreadable"]
    key_file: str
    spent_usd: float
    monthly_limit_usd: float


class SnapshotEvent(BaseModel):
    type: Literal["snapshot"] = "snapshot"
    text: str


class DeltaEvent(BaseModel):
    type: Literal["delta"] = "delta"
    text: str


class SavedEvent(BaseModel):
    type: Literal["saved"] = "saved"
    turn: TurnView


class StoppedEvent(BaseModel):
    type: Literal["stopped"] = "stopped"
    move: MoveView


type StreamEvent = Annotated[
    SnapshotEvent | DeltaEvent | SavedEvent | StoppedEvent, Field(discriminator="type")
]

_RETRY = "Your move is saved. Try again, or change it first."

_PROBLEMS: dict[str, tuple[str, str]] = {
    "stopped": ("You stopped this reply", "Try again for a new one, or change your move."),
    "closed": (
        "The app closed before this reply was finished",
        "Your move is saved. Try again to get the whole reply.",
    ),
    "no_key": (
        "This model needs an API key",
        "Open the model menu at the top to see where the key goes, or switch to the practice "
        "model. Then try again.",
    ),
    "key_unreadable": (
        "The key file can't be read",
        "Check that the key in config.toml sits between two straight quotes. Then try again.",
    ),
    "key_rejected": (
        "OpenRouter didn't accept the key",
        "Check that the whole key was pasted into config.toml and that it hasn't been revoked.",
    ),
    "no_credit": (
        "The OpenRouter account or key is out of credit",
        "Add credit or raise the key's limit on OpenRouter. Then try again.",
    ),
    "no_host": (
        "No suitable host is available for this model",
        "The app only uses hosts that don't keep your text, and none can answer right now. Try "
        "again later or pick another model.",
    ),
    "rate_limited": ("The model is busy", "Wait a few seconds, then try again."),
    "refused": (
        "The model declined to answer",
        "Try again, change your move, or pick another model.",
    ),
    "unreachable": (
        "Couldn't reach OpenRouter",
        "Check your internet connection, then try again.",
    ),
    "too_slow": ("The model stopped responding", _RETRY),
    "host_failed": ("The model failed partway", _RETRY),
    "empty_reply": ("The model sent back an empty reply", _RETRY),
    "spending_limit": (
        "This reply could pass your monthly limit",
        "Nothing was sent. Raise the limit in the model menu, or switch to the practice model.",
    ),
    "story_not_found": (
        "This story isn't here",
        "Its file may have been moved, renamed or deleted.",
    ),
    "story_damaged": (
        "This story can't be opened",
        "The file is damaged. If you have a copy, put it back in the stories folder.",
    ),
    "story_too_new": (
        "This story needs a newer version of the app",
        "It was last saved by a newer version. Update the app to open it.",
    ),
    "story_unavailable": (
        "This story can't be opened right now",
        "Another program may be using the file. Close it, then try again.",
    ),
    "story_moved_on": (
        "This story moved on in another tab",
        "This page is up to date again, and your text is still in the box.",
    ),
    "move_unfinished": (
        "The last move isn't finished",
        "Try it again or change it before you send another.",
    ),
    "move_not_found": ("That move is gone", "It may have been changed in another tab."),
    "world_not_found": ("That world isn't here", "Its folder may have been moved or renamed."),
    "bad_request": ("The app couldn't use that", "Check what you entered, then try again."),
    "internal": ("Something went wrong in the app", _RETRY),
}


def problem(code: str) -> Problem:
    title, help_ = _PROBLEMS.get(code, _PROBLEMS["internal"])
    return Problem(code=code, title=title, help=help_)


def turn_view(turn: Turn) -> TurnView:
    return TurnView(
        id=turn.node_id, move_id=turn.move_id, input=turn.player_input, reply=turn.reply
    )


def move_view(move: Move) -> MoveView:
    unfinished = move.status in ("interrupted", "failed")
    return MoveView(
        id=move.id,
        input=move.raw_input,
        partial=move.partial_reply,
        problem=problem(move.problem or "internal") if unfinished else None,
    )


def story_view(story_id: str, story: StoryFile) -> StoryView:
    info = story.info()
    move = story.open_move()
    return StoryView(
        id=story_id,
        title=info.title,
        world=info.pack_name,
        turns=[turn_view(turn) for turn in story.turns()],
        open_move=move_view(move) if move else None,
    )


def story_summary(story_id: str, story: StoryFile, last_opened: str | None) -> StorySummary:
    info = story.info()
    turns = story.turns()
    paragraphs = [line for line in turns[-1].reply.splitlines() if line.strip()]
    return StorySummary(
        id=story_id,
        title=info.title,
        world=info.pack_name,
        turn_count=len(turns) - 1,
        last_line=_shorten(paragraphs[-1] if paragraphs else ""),
        last_opened=last_opened,
        problem=None,
    )


def broken_summary(story_id: str, code: str, last_opened: str | None) -> StorySummary:
    return StorySummary(
        id=story_id,
        title=story_id,
        world="",
        turn_count=0,
        last_line="",
        last_opened=last_opened,
        problem=problem(code),
    )


def _shorten(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def world_view(pack: Pack) -> WorldView:
    return WorldView(
        id=pack.about.id,
        name=pack.about.name,
        summary=pack.about.summary,
        first_line=pack.opening.split("\n", 1)[0],
    )


def model_view(profile: Profile) -> ModelView:
    return ModelView(
        id=profile.id,
        label=profile.label,
        about=profile.about,
        needs_key=profile.client != "practice",
    )


def stream_event(
    progress: Progress,
) -> SnapshotEvent | DeltaEvent | SavedEvent | StoppedEvent:
    match progress:
        case TextSoFar(text):
            return SnapshotEvent(text=text)
        case TextAdded(text):
            return DeltaEvent(text=text)
        case TurnSaved(turn):
            return SavedEvent(turn=turn_view(turn))
        case _:
            return StoppedEvent(move=move_view(progress.move))

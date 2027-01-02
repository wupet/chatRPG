"""The only code that turns state into something a player can see.

No type here has a field for a hidden fact, so nothing hidden can be sent by accident.
"""

from collections.abc import Mapping, Sequence
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from .markup import Kind, parse
from .models.profiles import Profile
from .packs import Motif, Pack
from .settings import (
    Choice,
    Label,
    PlayerCharacter,
    StorySettings,
    built_in,
    offered_choices,
)
from .state.events import PassageOverruled
from .story.copies import Backup, Reason, Trashed, glimpse
from .story.file import Branch, Move, MoveKind, OocMessage, StoryFile, Turn
from .turn.plan import ScenePlan
from .turn.remember import unrecorded
from .turn.runner import Progress, TextAdded, TextDone, TextSoFar, TurnSaved
from .view_memory import NameOnCard, names_view


class Problem(BaseModel):
    """Something went wrong: what happened, and what to do about it."""

    code: str
    title: str
    help: str


class PartView(BaseModel):
    """A piece of what the player wrote, without the marks that only code needs."""

    kind: Kind
    text: str


class RepairView(BaseModel):
    """Words that spoke or decided for the player, and what stands there now."""

    before: str
    after: str


class TurnView(BaseModel):
    id: int
    move_id: int | None
    input: str | None
    parts: list[PartView]
    unclosed: bool
    """A mark in it was opened and never closed."""
    kind: MoveKind
    note: str
    reply: str
    repairs: list[RepairView]
    overruled: list[str]
    """Recorded facts that this reply goes against and that couldn't be worked into it."""
    flag: str | None
    """The player's note on a reply they flagged, which may be empty."""


class PersonView(BaseModel):
    name: str
    wants: str


class PlanView(BaseModel):
    """What was planned before a reply. Sent only while spoilers are on."""

    thread: str
    changes: list[str]
    people: list[PersonView]
    explain: list[str]
    new: str
    open: list[str]


class ClashView(BaseModel):
    """What the player wrote, and what their character knows that rules it out."""

    move: str
    fact: str


class MoveView(BaseModel):
    """A move with no saved reply yet. `problem` is empty while it is being written."""

    id: int
    input: str
    parts: list[PartView]
    kind: MoveKind
    note: str
    replaces: int | None
    """The turn being written again, if it isn't a new one."""
    partial: str
    problem: Problem | None
    clashes: list[ClashView]
    """Why it waits for the player, if that is the problem."""
    asks_how: bool
    """Whether the world is strict enough to ask how the clash fits."""


class CoverView(BaseModel):
    """A picture from the world's folder, or what the page needs to draw one."""

    url: str | None
    world: str
    genre: str
    motif: Motif | None


class OptionView(BaseModel):
    id: str
    name: str
    about: str


class ChoiceView(BaseModel):
    id: str
    name: str
    about: str
    options: list[OptionView]


class BranchView(BaseModel):
    id: int
    name: str
    turn_count: int
    last_line: str
    kept: bool
    """Kept when something undone was followed by something else."""
    splits_after: int | None
    """How many turns it shares with the current branch. Empty for the current one."""


class StoryView(BaseModel):
    id: str
    title: str
    world: str
    world_id: str | None
    cover: CoverView
    model: str
    started: str
    spent_usd: float
    turns: list[TurnView]
    open_move: MoveView | None
    head: int
    """The current step, which every change has to name."""
    undo: Literal["turn", "settings"] | None
    redo: Literal["turn", "settings"] | None
    versions: list[int]
    branch_id: int
    branches: list[BranchView]
    settings: StorySettings
    choices: list[ChoiceView]
    names: list[NameOnCard]
    """Names in the story that open a card."""
    unrecorded: int
    """Turns that the story's memory doesn't cover yet."""


class StorySummary(BaseModel):
    id: str
    title: str
    world: str
    world_id: str | None
    cover: CoverView
    turn_count: int
    last_line: str
    last_opened: str | None
    problem: Problem | None


class WorldView(BaseModel):
    id: str
    name: str
    summary: str
    tags: list[str]
    cover: CoverView


class CharacterView(BaseModel):
    name: str
    about: str


class SettingView(BaseModel):
    name: str
    value: str


class PersonaView(BaseModel):
    """One of the player's own characters, to start stories with."""

    id: str
    character: PlayerCharacter
    default: bool


class WorldDetailsView(WorldView):
    description: str
    tone: str
    characters: list[CharacterView]
    protagonists: list[PlayerCharacter]
    """Characters to play as, made for this world."""
    content_notes: list[str]
    settings: StorySettings
    choices: list[ChoiceView]
    suggested_settings: list[SettingView]
    """Suggestions for options that don't exist yet."""
    author: str
    license: str
    version: str


class NameView(BaseModel):
    name: str


class ModelView(BaseModel):
    id: str
    label: str
    about: str
    needs_key: bool
    plan: bool
    """Whether replies are planned before they are written."""
    check: bool
    """Whether replies are checked for speaking or deciding for the player."""
    memory: bool
    """Whether turns are recorded, and the record is given to the narrator."""
    facts: bool
    """Whether moves and replies are compared with the record."""


class OptionsView(BaseModel):
    """What story settings can be chosen from, in any world."""

    choices: list[ChoiceView]
    genres: list[Label]
    tags: list[Label]


class DraftsView(BaseModel):
    drafts: list[str]


class LookupView(BaseModel):
    text: str


class ChangeView(BaseModel):
    name: str
    before: str
    after: str


class AsideView(BaseModel):
    id: int
    author: Literal["player", "guide"]
    text: str
    changes: list[ChangeView]
    decision: Literal["accepted", "declined"] | None


class JobView(BaseModel):
    id: str
    name: str
    about: str
    model: str | None
    """Empty means the same model as the chat."""


class SettingsView(BaseModel):
    jobs: list[JobView]
    default_model: str
    models: list[ModelView]
    key_status: Literal["ready", "missing", "unreadable"]
    key_file: str
    spent_usd: float
    monthly_limit_usd: float
    spoilers: bool


class SnapshotEvent(BaseModel):
    type: Literal["snapshot"] = "snapshot"
    text: str


class DeltaEvent(BaseModel):
    type: Literal["delta"] = "delta"
    text: str


class WrittenEvent(BaseModel):
    """Every word is there, and the checks are still running."""

    type: Literal["written"] = "written"


class SavedEvent(BaseModel):
    type: Literal["saved"] = "saved"
    turn: TurnView


class StoppedEvent(BaseModel):
    type: Literal["stopped"] = "stopped"
    move: MoveView


type StreamEvent = Annotated[
    SnapshotEvent | DeltaEvent | WrittenEvent | SavedEvent | StoppedEvent,
    Field(discriminator="type"),
]


class BackupView(BaseModel):
    id: str
    made_at: str
    reason: Reason
    turn_count: int
    last_line: str


class TrashedView(BaseModel):
    """A deleted chat that can still come back."""

    id: str
    title: str
    world: str
    turn_count: int
    last_line: str
    deleted_at: str
    days_left: int


_RETRY = "Your move is saved. Try again, or change it first."

_PROBLEMS: dict[str, tuple[str, str]] = {
    "stopped": ("You stopped this reply", "Try again for a new one, or change your move."),
    "closed": (
        "The app closed before this reply was finished",
        "Your move is saved. Try again to get the whole reply.",
    ),
    "no_key": (
        "This model needs an API key",
        "Open the model menu below the text box to see where the key goes, or switch to the "
        "practice model. Then try again.",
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
        "The model refused to write this",
        "Nothing was added to your story. Try again, or choose another model.",
    ),
    "fixed_rule": (
        "This app never writes that",
        "Sexual content is ruled out when it involves anyone under 18, or anyone who seems like a "
        "child, in every world and with every setting. It is also left out when that isn't clear.",
    ),
    "unchecked": (
        "This couldn't be checked, so it wasn't written",
        "Some words in it need a quick check that everyone involved is an adult, and the check "
        "didn't work. Try again. It needs a real model, so the practice model can't do it.",
    ),
    "clash": (
        "This goes against something you know",
        "Nothing is written yet. Send the move anyway and it counts from now on, or change it.",
    ),
    "bad_answer": (
        "The model's answer couldn't be used",
        "It came back in the wrong form twice. Try again, or choose another model in Settings.",
    ),
    "spoilers_off": (
        "Spoilers are off",
        "Turn them on in Settings to see how replies were planned.",
    ),
    "nothing_there": (
        "That isn't there anymore",
        "This page is up to date again.",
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
        "Nothing was sent. Raise the limit in Settings, or switch to the practice model.",
    ),
    "story_not_found": (
        "This story isn't here",
        "It may be in the trash, or its file may have been moved or renamed.",
    ),
    "story_damaged": (
        "This story can't be opened",
        "The file is damaged. In My chats, open its menu and choose Backups to go back to a copy.",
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
    "persona_not_found": (
        "That character isn't in your library",
        "They may have been deleted in another tab. Your stories keep their own copies.",
    ),
    "backup_failed": (
        "This story couldn't be backed up, so it wasn't opened",
        "It needs an upgrade, and a copy is made first. Check that your disk has free space, then "
        "try again. Nothing was changed.",
    ),
    "backup_not_found": (
        "That backup isn't here anymore",
        "Older backups make room for newer ones. Close this window and open it again.",
    ),
    "backup_damaged": (
        "That backup can't be used",
        "Its file is damaged. Nothing was changed, so you can choose another one.",
    ),
    "not_in_trash": (
        "That chat isn't in the trash anymore",
        "It may have been restored or removed in another tab.",
    ),
    "restore_failed": (
        "The chat couldn't be restored",
        "Another program may be using its file, or a chat with the same file name may be back "
        "already. Nothing was changed.",
    ),
    "delete_failed": (
        "The chat couldn't be deleted",
        "Another program may be using its file. Close it, then try again.",
    ),
    "bad_request": ("The app couldn't use that", "Check what you entered, then try again."),
    "internal": ("Something went wrong in the app", _RETRY),
}


def problem(code: str) -> Problem:
    title, help_ = _PROBLEMS.get(code, _PROBLEMS["internal"])
    return Problem(code=code, title=title, help=help_)


def _parts(text: str) -> list[PartView]:
    """Stars disappear, because an action looks different anyway. The other marks stay."""
    return [
        PartView(kind=one.kind, text=one.source if one.kind in ("speech", "context") else one.text)
        for one in parse(text)
    ]


def turn_view(
    turn: Turn, flag: str | None = None, overruled: Sequence[PassageOverruled] = ()
) -> TurnView:
    written = turn.player_input or ""
    return TurnView(
        id=turn.node_id,
        move_id=turn.move_id,
        input=turn.player_input,
        parts=_parts(written),
        unclosed=not all(one.closed for one in parse(written)),
        kind=turn.kind,
        note=turn.note,
        reply=turn.reply,
        repairs=[RepairView(before=one.before, after=one.after) for one in turn.repairs],
        overruled=[one.instead for one in overruled if one.instead],
        flag=flag,
    )


def plan_view(plan: ScenePlan | None) -> PlanView:
    """Empty for a reply that was written without one."""
    if plan is None:
        return PlanView(thread="", changes=[], people=[], explain=[], new="", open=[])
    return PlanView(
        thread=plan.thread,
        changes=plan.changes,
        people=[PersonView(name=one.name, wants=one.wants) for one in plan.people],
        explain=plan.explain,
        new=plan.new,
        open=plan.open,
    )


def move_view(move: Move) -> MoveView:
    unfinished = move.status in ("interrupted", "failed")
    return MoveView(
        id=move.id,
        input=move.raw_input,
        parts=_parts(move.raw_input),
        kind=move.kind,
        note=move.note,
        replaces=move.replaces,
        partial=move.partial_reply,
        problem=problem(move.problem or "internal") if unfinished else None,
        clashes=[ClashView(move=one.move, fact=one.fact) for one in move.clashes]
        if move.problem == "clash"
        else [],
        asks_how=any(one.hard for one in move.clashes),
    )


def cover_view(world: str, pack: Pack | None) -> CoverView:
    return CoverView(
        url=f"/api/worlds/{pack.about.id}/cover" if pack and pack.cover else None,
        world=world,
        genre=pack.settings.genre.name if pack and pack.settings.genre else "",
        motif=pack.about.cover_motif if pack else None,
    )


def choice_view(choice: Choice) -> ChoiceView:
    """Without what the narrator is told, which can say more than the player should know."""
    return ChoiceView(
        id=choice.id,
        name=choice.name,
        about=choice.about,
        options=[OptionView(id=o.id, name=o.name, about=o.about) for o in choice.options],
    )


def options_view(genres: list[Label], tags: list[Label]) -> OptionsView:
    return OptionsView(
        choices=[choice_view(one) for one in built_in().values()], genres=genres, tags=tags
    )


def _last_line(turns: list[Turn]) -> str:
    return _last_paragraph(turns[-1].reply)


def _last_paragraph(reply: str) -> str:
    paragraphs = [line for line in reply.splitlines() if line.strip()]
    return _shorten(paragraphs[-1] if paragraphs else "")


def branch_view(story: StoryFile, branch: Branch, current: list[Turn] | None) -> BranchView:
    turns = story.turns(branch.tip if current else branch.head)
    shared = 0
    for one, two in zip(turns, current or [], strict=False):
        if one.node_id != two.node_id:
            break
        shared += 1
    return BranchView(
        id=branch.id,
        name=branch.name,
        turn_count=len(turns) - 1,
        last_line=_last_line(turns),
        kept=branch.kept,
        splits_after=max(shared - 1, 0) if current else None,
    )


_SAME = "Not set"


def changes_view(
    before: StorySettings, after: StorySettings, offered: tuple[Choice, ...]
) -> list[ChangeView]:
    """What a suggested change would do, in the words the settings page uses."""

    def names(labels: tuple[Label, ...]) -> str:
        return ", ".join(label.name for label in labels) or _SAME

    changes: list[ChangeView] = []
    for choice in built_in().values():
        old, new = getattr(before, choice.id), getattr(after, choice.id)
        if old != new:
            changes.append(
                ChangeView(
                    name=choice.name,
                    before=choice.option(old).name,
                    after=choice.option(new).name,
                )
            )
    for choice in offered:
        old = before.choices.get(choice.id, choice.default)
        new = after.choices.get(choice.id, choice.default)
        if old != new:
            changes.append(
                ChangeView(
                    name=choice.name,
                    before=choice.option(old).name,
                    after=choice.option(new).name,
                )
            )
    if before.tags != after.tags:
        changes.append(ChangeView(name="Tags", before=names(before.tags), after=names(after.tags)))
    if before.guidance != after.guidance:
        changes.append(
            ChangeView(
                name="Notes for the storyteller",
                before=before.guidance or _SAME,
                after=after.guidance or _SAME,
            )
        )
    return changes


def aside_view(message: OocMessage, changes: list[ChangeView]) -> AsideView:
    return AsideView(
        id=message.id,
        author=message.author,
        text=message.text,
        changes=changes,
        decision=message.decision,
    )


def story_view(
    story_id: str,
    story: StoryFile,
    pack: Pack | None,
    *,
    model: str,
    spent_usd: float,
    flags: Mapping[int, str],
) -> StoryView:
    info = story.info()
    move = story.open_move()
    current, turns = story.branch(), story.turns()
    undo, redo = story.next_steps()
    state = story.state()
    return StoryView(
        id=story_id,
        title=info.title,
        world=info.pack_name,
        world_id=pack.about.id if pack else None,
        cover=cover_view(info.pack_name, pack),
        model=model,
        started=info.created_at,
        spent_usd=spent_usd,
        turns=[
            turn_view(turn, flags.get(turn.node_id), state.overruled.get(turn.node_id, ()))
            for turn in turns
        ],
        open_move=move_view(move) if move else None,
        head=current.head,
        undo=undo,
        redo=redo,
        versions=story.versions(),
        branch_id=current.id,
        branches=[
            branch_view(story, one, None if one.id == current.id else turns)
            for one in story.branches()
        ],
        settings=story.settings(),
        choices=[choice_view(one) for one in offered_choices(state.settings)],
        names=names_view(state),
        unrecorded=len(unrecorded(state, turns)),
    )


def story_summary(
    story_id: str, story: StoryFile, pack: Pack | None, last_opened: str | None
) -> StorySummary:
    info = story.info()
    turns = story.turns()
    return StorySummary(
        id=story_id,
        title=info.title,
        world=info.pack_name,
        world_id=pack.about.id if pack else None,
        cover=cover_view(info.pack_name, pack),
        turn_count=len(turns) - 1,
        last_line=_last_line(turns),
        last_opened=last_opened,
        problem=None,
    )


def backups_view(backups: Sequence[Backup]) -> list[BackupView]:
    """Without those that can't be read, since nobody could go back to them."""
    return [
        BackupView(
            id=one.id,
            made_at=one.made_at.isoformat(timespec="milliseconds"),
            reason=one.reason,
            turn_count=seen.turn_count,
            last_line=_last_paragraph(seen.last_reply),
        )
        for one in backups
        if (seen := glimpse(one.path))
    ]


def trashed_view(one: Trashed, days_left: int) -> TrashedView:
    seen = glimpse(one.path)
    return TrashedView(
        id=one.id,
        title=seen.title if seen else one.story_id,
        world=seen.world if seen else "",
        turn_count=seen.turn_count if seen else 0,
        last_line=_last_paragraph(seen.last_reply) if seen else "",
        deleted_at=one.deleted_at.isoformat(timespec="milliseconds"),
        days_left=days_left,
    )


def broken_summary(story_id: str, code: str, last_opened: str | None) -> StorySummary:
    return StorySummary(
        id=story_id,
        title=story_id,
        world="",
        world_id=None,
        cover=cover_view(story_id, None),
        turn_count=0,
        last_line="",
        last_opened=last_opened,
        problem=problem(code),
    )


def world_details(pack: Pack, start_with: StorySettings) -> WorldDetailsView:
    about, suggested = pack.about, pack.about.suggested_settings
    settings: list[SettingView] = []
    if suggested.play_style:
        settings.append(SettingView(name="Play style", value=suggested.play_style.capitalize()))
    if suggested.chance is not None:
        settings.append(SettingView(name="Chance", value="On" if suggested.chance else "Off"))
    return WorldDetailsView(
        **dict(world_view(pack)),
        description=about.description.strip(),
        tone=about.tone,
        characters=[CharacterView(name=c.name, about=c.about) for c in pack.characters],
        content_notes=about.content_notes,
        protagonists=pack.protagonists,
        settings=start_with,
        choices=[choice_view(one) for one in about.choices],
        suggested_settings=settings,
        author=about.author,
        license=about.license,
        version=about.version,
    )


def _shorten(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def world_view(pack: Pack) -> WorldView:
    return WorldView(
        id=pack.about.id,
        name=pack.about.name,
        summary=pack.about.summary,
        tags=pack.labels(),
        cover=cover_view(pack.about.name, pack),
    )


def model_view(profile: Profile, plan: bool, check: bool, memory: bool, facts: bool) -> ModelView:
    return ModelView(
        id=profile.id,
        label=profile.label,
        about=profile.about,
        needs_key=profile.client != "practice",
        plan=plan,
        check=check,
        memory=memory,
        facts=facts,
    )


def stream_event(
    progress: Progress,
) -> SnapshotEvent | DeltaEvent | WrittenEvent | SavedEvent | StoppedEvent:
    match progress:
        case TextSoFar(text):
            return SnapshotEvent(text=text)
        case TextAdded(text):
            return DeltaEvent(text=text)
        case TextDone():
            return WrittenEvent()
        case TurnSaved(turn):
            return SavedEvent(turn=turn_view(turn))
        case _:
            return StoppedEvent(move=move_view(progress.move))

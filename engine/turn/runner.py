"""Runs a turn in the background, so closing or reloading the page doesn't interrupt it."""

import asyncio
import logging
import sqlite3
import time
from collections.abc import AsyncIterator, Callable
from contextlib import aclosing
from dataclasses import dataclass, field, replace
from typing import Literal

from ..appdb import AppDb
from ..instructions import instructions_version
from ..models.adapter import Delta, ModelError
from ..models.gateway import Gateway
from ..models.limits import is_refusal, undecided_from
from ..models.profiles import Profile
from ..state.replay import State
from ..story.file import Clash, Move, StoryFile, Turn
from . import narrate
from .check import Findings, repair
from .plan import ScenePlan, plan_request
from .remember import Call, Helpers, Outcome, look_at_move, look_back, may_clash

log = logging.getLogger(__name__)

SAVE_PARTIAL_SECONDS = 0.5
NO_HELP = Helpers()
PLAN_SECONDS = 20  # a reply never waits longer than this for its plan


@dataclass(frozen=True)
class TextSoFar:
    """Everything written up to now, for a page that joins partway through."""

    text: str


@dataclass(frozen=True)
class TextAdded:
    text: str


@dataclass(frozen=True)
class TextDone:
    """Every word is there. What follows are the checks, and the next move may wait for them."""


@dataclass(frozen=True)
class TurnSaved:
    turn: Turn


@dataclass(frozen=True)
class TurnStopped:
    move: Move


type Progress = TextSoFar | TextAdded | TextDone | TurnSaved | TurnStopped


@dataclass
class _Live:
    text: str = ""
    written: bool = False
    clashes: list[Clash] = field(default_factory=lambda: list[Clash]())
    result: TurnSaved | TurnStopped | None = None
    task: asyncio.Task[None] | None = None
    changed: asyncio.Event = field(default_factory=asyncio.Event)

    def notify(self) -> None:
        self.changed.set()
        self.changed = asyncio.Event()


def _stop(
    story: StoryFile,
    move: Move,
    status: Literal["interrupted", "failed"],
    text: str,
    problem: str,
) -> TurnStopped:
    """Always gives an answer, so the page never waits forever, even if the disk refuses."""
    try:
        story.stop_move(move.id, status, text, problem)
    except sqlite3.Error:
        log.exception("Couldn't save that a turn stopped. It is freed on the next request.")
    return TurnStopped(replace(move, status=status, partial_reply=text, problem=problem))


def _earlier_reply(story: StoryFile, move: Move) -> str:
    """The reply a note is about. A changed move leaves nothing for the note to refer to."""
    if move.replaces is None:
        return ""
    turn = story.turns(move.replaces)[-1]
    return turn.reply if turn.player_input == move.raw_input else ""


class TurnRunner:
    def __init__(
        self, gateway: Gateway, app_db: AppDb, saved: Callable[[str], None] = lambda _: None
    ) -> None:
        """`saved` is told the story's ID after each turn that was saved."""
        self._saved = saved
        self._gateway = gateway
        self._db = app_db
        self._live: dict[tuple[str, int], _Live] = {}

    def start(
        self,
        story_id: str,
        story: StoryFile,
        move: Move,
        profile: Profile,
        helpers: Helpers = NO_HELP,
    ) -> None:
        key = (story_id, move.id)
        live = self._live[key] = _Live()
        live.task = asyncio.create_task(self._run(story_id, story, move, profile, helpers, live))

        def finished(_: asyncio.Task[None]) -> None:
            if live.result is None:  # cancelled before it could begin
                live.result = _stop(story, move, "interrupted", "", "stopped")
                live.notify()
            if self._live.get(key) is live:
                del self._live[key]
            if isinstance(live.result, TurnSaved):
                self._saved(story_id)

        live.task.add_done_callback(finished)

    def recover(self, story_id: str, story: StoryFile) -> None:
        """Free a move that is marked as running when nothing is running it."""
        move = story.open_move()
        if move and move.status == "running" and (story_id, move.id) not in self._live:
            _stop(story, move, "interrupted", move.partial_reply, "closed")

    def running(self, story_id: str) -> list[int]:
        return [move_id for story, move_id in self._live if story == story_id]

    async def stop(self, story_id: str, move_id: int) -> None:
        live = self._live.get((story_id, move_id))
        if live and live.task:
            live.task.cancel("stopped")
            await asyncio.wait([live.task])

    async def close(self) -> None:
        tasks = [live.task for live in self._live.values() if live.task]
        for task in tasks:
            task.cancel("closed")
        if tasks:
            await asyncio.wait(tasks)

    async def follow(
        self, story_id: str, story: StoryFile, move_id: int
    ) -> AsyncIterator[Progress]:
        live = self._live.get((story_id, move_id))
        if live is None:
            move = story.move(move_id)
            if move.status == "running":  # nothing is running it, and the disk refused to say so
                move = replace(move, status="interrupted", problem="closed")
            if move.status != "done":
                yield TurnStopped(move)
                return
            for turn in story.turns():
                if turn.move_id == move_id:
                    yield TurnSaved(turn)
            return
        sent = len(live.text)
        yield TextSoFar(live.text)
        told = False
        while True:
            changed = live.changed
            if len(live.text) > sent:
                text, sent = live.text[sent:], len(live.text)
                yield TextAdded(text)
            elif live.written and not told:
                told = True
                yield TextDone()
            elif live.result:
                yield live.result
                return
            else:
                await changed.wait()

    async def _plan(
        self, story_id: str, profile: Profile, state: State, turns: list[Turn], move: Move
    ) -> ScenePlan | None:
        """Without a plan the story still goes on, so no problem here stops a turn."""
        try:
            async with asyncio.timeout(PLAN_SECONDS):
                return await self._gateway.structured(
                    replace(
                        plan_request(profile, state, turns, move),
                        ages=narrate.recorded_ages(state),
                    ),
                    ScenePlan,
                    story_id=story_id,
                    move_id=move.id,
                )
        except (ModelError, TimeoutError) as error:
            log.warning("A reply was written without a plan: %s", type(error).__name__)
            return None

    async def _run(
        self,
        story_id: str,
        story: StoryFile,
        move: Move,
        profile: Profile,
        helpers: Helpers,
        live: _Live,
    ) -> None:
        started = time.monotonic()
        first_word_ms: int | None = None
        cut_off = False
        # `written` is what the model wrote so far, and `held` what could still be a refusal.
        written = held = ""
        looking: asyncio.Task[list[Clash]] | None = None

        def stop(status: Literal["interrupted", "failed"], problem: str) -> None:
            # A refusal, or text that breaks the fixed rule, never becomes part of the story.
            unusable = problem in ("refused", "fixed_rule", "unchecked")
            text = "" if unusable else (live.text or written).strip()
            live.result = _stop(story, move, status, text, problem)

        def show() -> None:
            """Nothing shows while the player's move may still turn out to clash."""
            nonlocal first_word_ms
            if len(written) == len(live.text) or (looking and not looking.done()):
                return
            if first_word_ms is None:
                first_word_ms = round((time.monotonic() - started) * 1000)
            live.text = written
            live.notify()

        writing = asyncio.current_task()

        def looked(task: asyncio.Task[list[Clash]]) -> None:
            if task.cancelled() or live.written:
                return
            if error := task.exception():
                log.error("Comparing a move with the record failed", exc_info=error)
                return
            live.clashes = task.result()
            if live.clashes and writing:
                writing.cancel("clash")

        try:
            state, turns = story.before(move)
            call = Call(self._gateway, story_id, move.id, narrate.recorded_ages(state))
            replaced = _earlier_reply(story, move)
            # A move that is only written again went through once, so it isn't questioned.
            if helpers.facts and not replaced and may_clash(state, move):
                looking = asyncio.create_task(look_at_move(call, helpers.facts, state, move))
                looking.add_done_callback(looked)
            plan = (
                await self._plan(story_id, helpers.plan, state, turns, move)
                if helpers.plan
                else None
            )
            prompt = narrate.build(
                profile,
                state,
                turns,
                move,
                earlier_reply=replaced,
                attempt=len(story.versions()) if move.replaces else 0,
                plan=plan.told() if plan else "",
                memory=helpers.memory is not None,
            )
            last_save = started
            stream = self._gateway.stream(prompt.request, story_id=story_id, move_id=move.id)
            async with aclosing(stream) as items:
                async for item in items:
                    if not isinstance(item, Delta):
                        cut_off = item.reason == "length"
                        continue
                    text = held + item.text if written else (held + item.text).lstrip()
                    # Nothing shows while it could still be a refusal.
                    ready = max(undecided_from(written + text) - len(written), 0)
                    text, held = text[:ready], text[ready:]
                    written += text
                    show()
                    now = time.monotonic()
                    if live.text and now - last_save > SAVE_PARTIAL_SECONDS:
                        story.save_partial(move.id, live.text)
                        last_save = now
            if looking:
                await asyncio.wait([looking])  # if it fails, the turn goes on without it
                await asyncio.sleep(0)  # a clash stops the reply here
            reply = (written + held).strip()
            if is_refusal(reply):
                raise ModelError("refused", "said so in words")
            written += held
            show()
            if cut_off:
                reply = narrate.finish_at_sentence(reply)
            if not reply:
                raise ModelError("empty_reply")
            all_written = time.monotonic()
            live.written = True
            live.notify()
            try:
                outcome = await look_back(call, helpers, state, turns, move, reply)
            except asyncio.CancelledError:
                # The reply is whole by now, so stopping keeps it instead of throwing it away.
                if writing:
                    writing.uncancel()
                outcome = Outcome(*repair(reply, Findings(), move))
            except Exception:
                log.exception("The checks after a reply failed")
                outcome = Outcome(reply)
            live.result = TurnSaved(
                story.finish_move(
                    move.id,
                    outcome.reply,
                    prompt.facts_given,
                    outcome.events,
                    plan=plan.model_dump_json() if plan else None,
                    repairs=outcome.repairs,
                    left_out=prompt.left_out,
                )
            )
            self._db.add_timing(
                story_id,
                move.id,
                profile.model or profile.id,
                first_word_ms,
                round((all_written - started) * 1000),
                instructions_version(),
                round((time.monotonic() - all_written) * 1000),
            )
        except asyncio.CancelledError as cancelled:
            if live.result is None and live.clashes and "clash" in cancelled.args:
                story.warn(move.id, live.clashes)
                live.result = TurnStopped(story.move(move.id))
            elif live.result is None:
                stop("interrupted", "stopped" if "stopped" in cancelled.args else "closed")
        except ModelError as error:
            stop("failed", error.problem)
        except Exception:
            log.exception("A turn failed")
            if live.result is None:
                stop("failed", "internal")
        finally:
            if looking and not looking.done():
                looking.cancel()
            live.notify()

"""Runs a turn in the background, so closing or reloading the page doesn't interrupt it."""

import asyncio
import logging
import sqlite3
import time
from collections.abc import AsyncIterator
from contextlib import aclosing
from dataclasses import dataclass, field, replace
from typing import Literal

from ..appdb import AppDb
from ..instructions import instructions_version
from ..models.adapter import Delta, ModelError
from ..models.gateway import Gateway
from ..models.limits import is_refusal, undecided_from
from ..models.profiles import Profile
from ..settings import read_settings
from ..state.replay import State
from ..story.file import Move, Repair, StoryFile, Turn
from . import narrate
from .check import Findings, check_request, repair
from .plan import ScenePlan, plan_request

log = logging.getLogger(__name__)

SAVE_PARTIAL_SECONDS = 0.5
# A reply never waits longer than this for its plan or its check, and does without instead.
PLAN_SECONDS = 20
CHECK_SECONDS = 20


@dataclass(frozen=True)
class Helpers:
    """The models that plan a reply before it is written and check it after. None skips the step."""

    plan: Profile | None = None
    check: Profile | None = None


@dataclass(frozen=True)
class TextSoFar:
    """Everything written up to now, for a page that joins partway through."""

    text: str


@dataclass(frozen=True)
class TextAdded:
    text: str


@dataclass(frozen=True)
class TurnSaved:
    turn: Turn


@dataclass(frozen=True)
class TurnStopped:
    move: Move


type Progress = TextSoFar | TextAdded | TurnSaved | TurnStopped


@dataclass
class _Live:
    text: str = ""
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
    def __init__(self, gateway: Gateway, app_db: AppDb) -> None:
        self._gateway = gateway
        self._db = app_db
        self._live: dict[tuple[str, int], _Live] = {}

    def start(
        self,
        story_id: str,
        story: StoryFile,
        move: Move,
        profile: Profile,
        helpers: Helpers = Helpers(),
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
        while True:
            changed = live.changed
            if len(live.text) > sent:
                text, sent = live.text[sent:], len(live.text)
                yield TextAdded(text)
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
                    plan_request(profile, state, turns, move),
                    ScenePlan,
                    story_id=story_id,
                    move_id=move.id,
                )
        except (ModelError, TimeoutError) as error:
            log.warning("A reply was written without a plan: %s", type(error).__name__)
            return None

    async def _check(
        self, story_id: str, profile: Profile, state: State, move: Move, reply: str
    ) -> tuple[str, list[Repair]]:
        settings = read_settings(state.settings)
        found = Findings()
        try:
            async with asyncio.timeout(CHECK_SECONDS):
                found = await self._gateway.structured(
                    check_request(profile, settings, move, reply),
                    Findings,
                    story_id=story_id,
                    move_id=move.id,
                )
        except (ModelError, TimeoutError) as error:
            log.warning("A reply was checked by code alone: %s", type(error).__name__)
        except asyncio.CancelledError:
            # The reply is whole by now, so stopping keeps it instead of throwing it away.
            if task := asyncio.current_task():
                task.uncancel()
        return repair(reply, found, move)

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
        held = ""

        def stop(status: Literal["interrupted", "failed"], problem: str) -> None:
            # A refusal, or text that breaks the fixed rule, never becomes part of the story.
            text = "" if problem in ("refused", "fixed_rule", "unchecked") else live.text.strip()
            live.result = _stop(story, move, status, text, problem)

        try:
            state, turns = story.before(move)
            replaced = _earlier_reply(story, move)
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
            )
            last_save = started
            stream = self._gateway.stream(prompt.request, story_id=story_id, move_id=move.id)
            async with aclosing(stream) as items:
                async for item in items:
                    if not isinstance(item, Delta):
                        cut_off = item.reason == "length"
                        continue
                    text = held + item.text if live.text else (held + item.text).lstrip()
                    # Nothing shows while it could still be a refusal.
                    ready = max(undecided_from(live.text + text) - len(live.text), 0)
                    text, held = text[:ready], text[ready:]
                    if not text:
                        continue
                    now = time.monotonic()
                    if first_word_ms is None:
                        first_word_ms = round((now - started) * 1000)
                    live.text += text
                    live.notify()
                    if now - last_save > SAVE_PARTIAL_SECONDS:
                        story.save_partial(move.id, live.text)
                        last_save = now
            reply = (live.text + held).strip()
            if is_refusal(reply):
                raise ModelError("refused", "said so in words")
            if held:
                live.text += held
                live.notify()
            if cut_off:
                reply = narrate.finish_at_sentence(reply)
            if not reply:
                raise ModelError("empty_reply")
            written = time.monotonic()
            repairs: list[Repair] = []
            if helpers.check:
                reply, repairs = await self._check(story_id, helpers.check, state, move, reply)
            live.result = TurnSaved(
                story.finish_move(
                    move.id,
                    reply,
                    prompt.facts_given,
                    plan=plan.model_dump_json() if plan else None,
                    repairs=repairs,
                )
            )
            self._db.add_timing(
                story_id,
                move.id,
                profile.model or profile.id,
                first_word_ms,
                round((written - started) * 1000),
                instructions_version(),
            )
        except asyncio.CancelledError as cancelled:
            if live.result is None:
                stop("interrupted", "stopped" if "stopped" in cancelled.args else "closed")
        except ModelError as error:
            stop("failed", error.problem)
        except Exception:
            log.exception("A turn failed")
            if live.result is None:
                stop("failed", "internal")
        finally:
            live.notify()

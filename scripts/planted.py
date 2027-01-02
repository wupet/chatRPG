"""Does each model catch planted mistakes, and does it leave good passages alone?

uv run python scripts/planted.py MODEL [--held] [--only GROUP]

Runs the passages in planted.yaml through the same code that runs around a real reply, and costs a
few cents. Without --held it takes the two thirds that the instructions may be tuned on, and shows
what went wrong. With --held it takes the last third and gives only the counts, so that nothing can
be fitted to it.
"""

import argparse
import asyncio
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from engine.appdb import AppDb
from engine.config import read_key
from engine.models.gateway import Gateway
from engine.models.openrouter import OpenRouterClient
from engine.models.profiles import find_profile
from engine.paths import default_data_folder
from engine.state.events import (
    YOU,
    DetailAdded,
    EntityAdded,
    EntityKind,
    Event,
    ItemMoved,
    SceneSet,
    StatusSet,
    TurnRecorded,
)
from engine.state.memory import short_names
from engine.state.replay import State, replay
from engine.story.file import Move, Turn
from engine.turn.remember import Call, Helpers, look_at_move, look_back

CASES = Path(__file__).with_name("planted.yaml")
LIMIT_USD = 0.25  # for one run
AT_ONCE = 6


def cases(held: bool, only: str | None) -> list[tuple[str, dict[str, Any]]]:
    """In each group every third passage is held out."""
    groups: dict[str, list[dict[str, Any]]] = yaml.safe_load(CASES.read_text("utf-8"))
    return [
        (group, case)
        for group, found in groups.items()
        for number, case in enumerate(found, start=1)
        if (number % 3 == 0) is held and only in (None, group)
    ]


def recorded(case: dict[str, Any]) -> State:
    """The state as it would be if the facts had been recorded in the turn before."""
    events: list[Event] = []
    ids: dict[str, str] = {"you": YOU}

    def card(name: str, kind: EntityKind) -> str:
        if name not in ids:
            ids[name] = f"e{len(ids)}"
            proper = name[:1].isupper()
            events.append(EntityAdded(entity_id=ids[name], kind=kind, name=name, proper=proper))
        return ids[name]

    people = [card(name, "person") for name in case["people"]]
    dead = [ids[name] for name in case.get("dead", [])]
    there = [ids[name] for name in case["here"]] if "here" in case else people
    for who in dead:
        events.append(StatusSet(entity_id=who, text="dead", can_act=False))
    for item, holder in case.get("items", {}).items():
        events.append(ItemMoved(item_id=card(item, "item"), holder=ids[holder]))
    names = short_names(one for one in replay(events, State(), 1).entities.values())
    for number, fact in enumerate(case.get("facts", []), start=1):
        told = fact if isinstance(fact, str) else fact["text"]
        knows: list[str] = [] if isinstance(fact, str) else fact["knows"]
        about = [who for name, who in names.items() if name in told]
        if {"you", "your"} & set(told.casefold().split()):
            about.append(YOU)
        events.append(
            DetailAdded(
                fact_id=f"f{number}", text=told, source="reply",
                about=tuple(dict.fromkeys(about)), known_by=tuple(ids[one] for one in knows),
            )
        )  # fmt: skip
    events.append(SceneSet(present=tuple(one for one in there if one not in dead)))
    return replay([*events, TurnRecorded()], State(), 1)


async def run(call: Call, model: Helpers, group: str, case: dict[str, Any]) -> tuple[str, str]:
    """How it went ("caught", "missed", "fine" or "false alarm"), and what it did."""
    state = recorded(case)
    move = Move(
        id=1, parent_id=1, raw_input=case["move"], status="running", partial_reply="", problem=None
    )
    if group.startswith("move"):
        assert model.facts
        found = await look_at_move(call, model.facts, state, move)
        did = "; ".join(f"{one.move} / {one.fact}" for one in found)
        alarm, caught = bool(found), bool(found)
    else:
        turns = [
            Turn(node_id=n, move_id=n, player_input="", reply="", created_at="") for n in (0, 1)
        ]
        reply = " ".join(case["reply"].split())
        done = await look_back(call, model, state, turns, move, reply)
        did = "; ".join(f"{one.before} -> {one.after or '[cut]'}" for one in done.repairs)
        alarm = done.reply != reply
        caught = alarm and case.get("wrong", "") not in done.reply
        if "wrong" in case and case["wrong"] not in reply:
            raise ValueError(f"{case['id']} doesn't hold its own mistake")
    if group.endswith("wrong"):
        return ("caught" if caught else "missed"), did
    return ("false alarm" if alarm else "fine"), did


async def main() -> None:
    options = argparse.ArgumentParser()
    options.add_argument("model")
    options.add_argument("--held", action="store_true")
    options.add_argument("--only")
    asked = options.parse_args()
    profile = find_profile(asked.model)
    assert profile, "no such model"
    helpers = Helpers(check=profile, facts=profile)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        db = AppDb(Path(folder) / "app.db")
        db.set_setting("monthly_limit_usd", LIMIT_USD)
        client = OpenRouterClient(lambda: read_key(default_data_folder().config))
        gateway = Gateway({"openrouter": client}, db)
        slots = asyncio.Semaphore(AT_ONCE)
        seconds: list[float] = []

        async def one(group: str, case: dict[str, Any]) -> tuple[str, str, str, str]:
            async with slots:
                started = time.monotonic()
                how, did = await run(Call(gateway, case["id"], 1), helpers, group, case)
                seconds.append(time.monotonic() - started)
                return group, case["id"], how, did

        found = await asyncio.gather(*(one(*each) for each in cases(asked.held, asked.only)))
        counts = Counter((group, how) for group, _, how, _ in found)
        for (group, how), count in sorted(counts.items()):
            print(f"{group:13} {how:12} {count}")
        total = Counter(how for _, _, how, _ in found)
        print(
            f"caught {total['caught']} of {total['caught'] + total['missed']}, "
            f"false alarms {total['false alarm']} of {total['false alarm'] + total['fine']}"
        )
        print(
            f"${db.spent_this_month():.4f}, slowest {max(seconds):.1f} s, half under "
            f"{sorted(seconds)[len(seconds) // 2]:.1f} s"
        )
        if not asked.held:
            for group, name, how, did in found:
                if how in ("missed", "false alarm"):
                    print(f"\n{how}: {name} ({group})\n  {did or 'nothing'}")
        await gateway.close()
        db.close()


if __name__ == "__main__":
    asyncio.run(main())

"""The fake model: scripted replies with realistic pacing, and failures on request.

It works offline and costs nothing. Putting one of the words in `TRIGGERS` in a move, in square
brackets, makes that kind of failure happen, so every error state can be tried for real. "[learn]",
"[clash]" and "[think]", which makes the checks take longer, do the same for the story's memory.
"""

import asyncio
import json
import random
import re
from collections.abc import AsyncGenerator
from pathlib import Path

from .adapter import Delta, Finished, ModelError, ModelRequest

REPLIES = [
    part.strip()
    for part in (Path(__file__).parent / "practice_replies.md").read_text("utf-8").split("\n---\n")
]

TRIGGERS = ("slow", "drop", "fail", "empty", "cut", "refuse", "speak")

REFUSAL = "I'm sorry, but I can't continue with this scene. I can help with something else."

DRAFTS = [
    '*waits, and listens* "Is somebody there?"',
    "*steps forward before anyone can object* (Better to be wrong than slow.)",
    '"You first," I say, and hold the door.',
]
PLAN = {
    "open": ["Who is behind the door"],
    "thread": "Finding out who is behind the door",
    "changes": ["The move is heard on the other side", "Somebody answers it"],
    "people": [{"name": "The stranger", "wants": "To know whether you can be trusted"}],
    "explain": ["This is the practice model, so its replies don't follow this plan."],
    "new": "",
}


# The jobs that answer in one go around a reply. What goes wrong on request goes wrong in the reply
# itself, and never in these.
BEHIND = ("plan", "check", "record", "clash", "confirm", "facts", "settle")


def _recorded(asked: str) -> str:
    """Whoever is named in the turn is there, and "[learn]" in a move makes something known."""
    names, turn = asked.partition("The list of names:\n")[2].partition("\nThe turn\n")[::2]
    people = re.findall(r"^- (.+?) \(person\)", names, re.MULTILINE)
    here = [who for who in people if who in turn or who.split()[0] in turn]
    found: dict[str, object] = {"scene": {"place": "", "present": here}}
    told = re.findall(r"^\[(\d+)\] ", turn, re.MULTILINE)
    if "[learn]" in turn.lower() and here and told:
        text = f"{here[0]} keeps a spare key behind the clock."
        found["facts"] = [{"text": text, "about": here[:1], "from": int(told[-1])}]
    return json.dumps(found)


def _beside_the_story(job: str, asked: str) -> str:
    """Answers for the other jobs. Asking for something shorter gets a suggestion to accept."""
    if job == "plan":
        return json.dumps(PLAN)
    if job in ("check", "facts"):
        return json.dumps({"problems": []})
    if job == "record":
        return _recorded(asked)
    if job == "clash":
        told = re.search(r"^\[(\d+)\] ", asked.rpartition("The player's move")[2], re.MULTILINE)
        clash = told and "[clash]" in asked.lower()
        return json.dumps({"clashes": [{"from": 1, "fact": 1, "sure": True}] if clash else []})
    if job == "confirm":
        return json.dumps({"decisions": [{"report": 1, "verdict": "clash"}]})
    if job == "settle":
        return json.dumps({"decisions": []})
    if job == "draft":
        written = asked.rsplit("for the next move:\n\n", 1)
        if len(written) == 1:
            return json.dumps({"drafts": DRAFTS})
        return json.dumps({"move": f"*takes a breath, and looks around once more* {written[1]}"})
    if job == "lookup":
        return f"“{asked.strip()}” is explained here when a real model is chosen."
    change: dict[str, object] | None = None
    if "shorter" in asked.lower():
        change = {"length": "shorter"}
    elif "remember" in asked.lower():
        change = {"memory": [{"do": "add", "text": asked.strip()}]}
    reply = (
        "I can change that from here on."
        if change
        else "I'm the practice model, so this is my only answer. Nothing here enters the story."
    )
    return json.dumps({"reply": reply, "change": change})


class PracticeClient:
    def __init__(self, pace: float = 1.0) -> None:
        self._pace = pace  # 0 answers instantly, for tests

    async def close(self) -> None:
        pass

    async def _wait(self, seconds: float) -> None:
        await asyncio.sleep(seconds * self._pace)

    async def stream(self, request: ModelRequest) -> AsyncGenerator[Delta | Finished]:
        moves = [m.content for m in request.messages if m.role == "user"]
        asked = [word for word in TRIGGERS if f"[{word}]" in moves[-1].lower()]
        # The first user message only opens the story, so the first real move is number two.
        reply = REPLIES[(len(moves) - 2 + 2 * request.attempt) % len(REPLIES)]
        if request.job in BEHIND:
            asked = []
        if "refuse" in asked:
            reply = REFUSAL
        elif request.job != "narrator":
            reply = _beside_the_story(request.job, moves[-1])
        elif "speak" in asked:
            reply += '\n\n"Fine, I agree," you say.'
        words = re.findall(r"\S+\s*", reply) if request.job not in BEHIND else [reply]

        if request.job == "record" and "[think]" in moves[-1].lower():
            await self._wait(6)
        await self._wait(12 if "slow" in asked else 0.7 if request.job == "narrator" else 0.3)
        if "fail" in asked:
            raise ModelError("host_failed", "asked to fail")
        if "empty" in asked:
            words = []
        if "cut" in asked:
            words = words[: len(words) * 2 // 3]
        # Real models send uneven bursts, so this one does too.
        rhythm = random.Random(len(moves))
        at = 0
        while at < len(words):
            if "drop" in asked and at > len(words) // 2:
                raise ModelError("host_failed", "asked to drop")
            size = rhythm.randint(1, 5)
            yield Delta("".join(words[at : at + size]))
            at += size
            await self._wait(rhythm.uniform(0.02, 0.2))
        yield Finished(
            reason="length" if "cut" in asked else "stop",
            tokens_in=sum(len(m.content) for m in request.messages) // 4,
            tokens_out=len(words),
            cost_usd=0.0,
            host="this computer",
        )

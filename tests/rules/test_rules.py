"""Rules that hold for the whole repository."""

import ast
import asyncio
import re
import socket
from pathlib import Path

import httpx
import pytest

from engine.config import read_key
from engine.models.adapter import Message, ModelRequest
from engine.models.openrouter import OpenRouterClient
from engine.models.profiles import PROFILES
from engine.paths import REPO

from ..conftest import NetworkBlocked

ENGINE = REPO / "engine"

BANNED = """
    magic magical sword swords wizard wizards witch spell spells dragon dragons elf elves dwarf
    orc potion potions knight knights castle kingdom tavern quest dungeon mana goblin undead
    sorcery spaceship starship alien aliens laser planet galaxy robot robots android cyborg
    detective detectives murder murderer victim butler alibi corpse forensic vampire vampires
    werewolf zombie zombies ghost ghosts cowboy pirate pirates superhero
""".split()  # noqa: SIM905


def test_engine_has_no_genre_words() -> None:
    pattern = re.compile(rf"\b({'|'.join(BANNED)})\b", re.IGNORECASE)
    files = [p for p in ENGINE.rglob("*") if p.suffix in (".py", ".md", ".sql")]
    assert len(files) > 10
    found = [
        f"{path.relative_to(REPO)}:{number}: {match.group()}"
        for path in files
        for number, line in enumerate(path.read_text("utf-8").splitlines(), start=1)
        if (match := pattern.search(line))
    ]
    assert found == []


def test_only_the_model_files_name_a_model() -> None:
    """What holds for one model belongs in its file, so that no other model is forgotten."""
    names = "|".join(sorted({re.split(r"[^a-z]", one)[0] for one in PROFILES if one != "practice"}))
    assert names == "deepseek|gemma|glm"
    files = [p for p in ENGINE.rglob("*") if p.suffix in (".py", ".md", ".sql", ".yaml")]
    named = {p for p in files if re.search(names, p.read_text("utf-8"), re.IGNORECASE)}
    assert named and {p.parent for p in named} == {ENGINE / "models" / "known"}


def test_state_imports_nothing_else_from_the_engine() -> None:
    for path in (ENGINE / "state").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert node.level < 2, f"{path.name} reaches outside state/"
                assert not (node.module or "").startswith("engine")
            if isinstance(node, ast.Import):
                assert not any(name.name.startswith("engine") for name in node.names)


def test_network_is_blocked() -> None:
    with pytest.raises(NetworkBlocked), socket.socket() as probe:
        probe.connect(("192.0.2.1", 443))
    with pytest.raises(NetworkBlocked):
        socket.getaddrinfo("openrouter.ai", 443)


@pytest.mark.parametrize("address", ["https://192.0.2.1", "https://openrouter.ai"])
def test_network_is_blocked_for_the_http_library(address: str) -> None:
    async def call() -> None:
        async with httpx.AsyncClient() as http:
            await http.get(address)

    # A connection race wraps the error in a group.
    with pytest.RaisesGroup(NetworkBlocked, allow_unwrapped=True, flatten_subgroups=True):
        asyncio.run(call())


def test_real_client_refuses_to_start_during_tests(tmp_path: Path) -> None:
    async def call() -> None:
        client = OpenRouterClient(lambda: read_key(tmp_path / "config.toml"))
        request = ModelRequest(
            "narrator", PROFILES["deepseek-v4.1-flash"], (Message("user", "hi"),)
        )
        try:
            async for _ in client.stream(request):
                pass
        finally:
            await client.close()

    with pytest.raises(RuntimeError, match="switched off"):
        asyncio.run(call())

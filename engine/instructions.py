"""A short name for the instructions that a reply was written with.

It changes whenever a word of them does, so that flagged replies can be told apart by it. The
model is recorded next to it, and the world's own text isn't part of it.
"""

from functools import cache
from hashlib import sha256
from pathlib import Path

from .paths import PROMPTS

ENGINE = Path(__file__).resolve().parent
# The prompts, the text that code adds to them, and what each model's file says.
SOURCES = (
    *sorted(PROMPTS.glob("*.md")),
    *sorted((ENGINE / "models" / "known").glob("*.yaml")),
    ENGINE / "settings.yaml",
    ENGINE / "turn" / "narrate.py",
    ENGINE / "turn" / "recall.py",
)


@cache
def instructions_version() -> str:
    digest = sha256()
    for path in SOURCES:
        # Git may store line ends differently on each computer.
        digest.update(f"{path.name}\0{path.read_text('utf-8')}\0".encode())
    return digest.hexdigest()[:8]

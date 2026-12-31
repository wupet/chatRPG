"""The models on offer. Prices are US dollars per million tokens.

`ceiling_in` and `ceiling_out` are the most the engine will pay. They are sent with every request,
so a fallback host can't cost more, and they are what the spending limit reserves.
Checked against OpenRouter's model and zero-retention lists on December 30, 2026.
"""

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class Profile:
    id: str
    label: str
    about: str
    client: Literal["practice", "openrouter"]
    model: str = ""
    host: str = ""
    ceiling_in: float | None = None
    ceiling_out: float | None = None
    max_output: int = 1800
    precisions: tuple[str, ...] = ()
    # Every model here reasons by default or can be made to. Off unless the model forbids that.
    reasoning: dict[str, Any] = field(default_factory=lambda: {"enabled": False})
    # The model that plans and checks for this one. Empty means that it does so itself.
    helper: str = ""


PRACTICE = Profile(
    id="practice",
    label="Practice model",
    about="Scripted replies. Free, offline, and it doesn't read what you write.",
    client="practice",
    ceiling_in=0,
    ceiling_out=0,
)

PROFILES: dict[str, Profile] = {
    profile.id: profile
    for profile in (
        PRACTICE,
        Profile(
            id="deepseek-v4.1-flash",
            label="DeepSeek V4.1 Flash",
            about="Fast and cheap, at well under a cent a turn.",
            client="openrouter",
            model="deepseek/deepseek-v4.1-flash",
            host="deepinfra/fp8",
            ceiling_in=0.30,
            ceiling_out=1.20,
        ),
        Profile(
            id="gemma-4-31b",
            label="Gemma 4 31B",
            about="A small open model at a similar price.",
            client="openrouter",
            model="google/gemma-4-31b-it",
            host="deepinfra/fp8",
            ceiling_in=0.30,
            ceiling_out=0.60,
        ),
        Profile(
            id="glm-5.3",
            label="GLM-5.3",
            about="The strongest of the three, at up to a few cents a turn. It thinks before it "
            "writes, so the first word takes longer.",
            client="openrouter",
            model="z-ai/glm-5.3",
            host="sail-research/us",
            ceiling_in=1.05,
            ceiling_out=4.20,
            precisions=("fp8",),
            # This model refuses requests that turn reasoning off, and thinks at full effort if
            # not told otherwise. The thinking counts towards the output limit.
            max_output=4000,
            reasoning={"effort": "low"},
            helper="deepseek-v4.1-flash",
        ),
    )
}

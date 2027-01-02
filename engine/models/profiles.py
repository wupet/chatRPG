"""What is known about each model. The facts are data, in the `known` folder beside this file.

Nothing else in the engine may name a model or depend on which one is in use. A model without a
file still works, with the defaults below. They ask for nothing that a host might not offer.

`ceiling_in` and `ceiling_out` are the most the engine will pay, in US dollars per million tokens.
They are sent with every request, so a fallback host can't cost more, and they are what the
spending limit reserves. The files' prices were checked against OpenRouter's model and
zero-retention lists on December 30, 2026.
"""

import re
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

FOLDER = Path(__file__).with_name("known")

type Step = Literal["plan", "check", "memory", "facts"]


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    label: str
    about: str = ""
    client: Literal["practice", "openrouter"]
    order: int = 100
    """Its place in the list."""
    model: str = ""
    host: str = ""
    """The host to try first. Empty leaves the choice to OpenRouter."""
    precisions: tuple[str, ...] = ()
    ceiling_in: float | None = None
    ceiling_out: float | None = None
    price_in: float | None = None
    price_out: float | None = None
    """What its pinned host asks. Only used to say beforehand what something may cost."""
    max_output: int = 4000
    """Has room for thinking, which counts towards it."""
    reasoning: dict[str, Any] = {}
    """How much it thinks before it writes. Empty leaves it to the model."""
    json_mode: bool = False
    """Whether hosts can be told to answer in JSON. The engine checks the answer either way."""
    sampling: dict[str, float] = Field(default_factory=dict[str, float])
    """How freely the next word is picked when writing. Empty leaves it to the host."""
    steady: dict[str, float] = Field(default_factory=dict[str, float])
    """The same for jobs with a right answer, where a surprising word is never wanted."""
    wording: str = ""
    """An extra line for the narrator that only this model needs. Say in the file what showed it."""
    steps: tuple[Step, ...] = ("check", "memory", "facts")
    """Optional steps that a test showed it needs. An untested model gets these, to be safe."""
    helper: str = ""
    """The model that does the small jobs around a reply. Empty means that it does so itself."""
    judges: bool = False
    """Whether it was tested for judging the rule on minors."""


def _load() -> dict[str, Profile]:
    read = [yaml.safe_load(path.read_text("utf-8")) for path in FOLDER.glob("*.yaml")]
    found = sorted((Profile.model_validate(one) for one in read), key=lambda one: one.order)
    return {one.id: one for one in found}


PROFILES = _load()
PRACTICE = next(one for one in PROFILES.values() if one.client == "practice")

_MODEL_NAME = re.compile(r"[\w.-]+/[\w.:-]+")


def find_profile(model_id: str | None) -> Profile | None:
    """A known model, or any other one on OpenRouter by its full name, such as "maker/model"."""
    if model_id is None or model_id in PROFILES:
        return PROFILES.get(model_id or "")
    if not _MODEL_NAME.fullmatch(model_id):
        return None
    return Profile(
        id=model_id,
        label=model_id,
        about="This model hasn't been tested here.",
        client="openrouter",
        model=model_id,
        ceiling_in=1.5,
        ceiling_out=6.0,
    )


def judge_for(profile: Profile) -> Profile:
    """Who judges the rule on minors: a model tested for it, or else the chat's own.

    The practice model can't judge, so what it is asked about gets blocked.
    """
    if profile.client == "practice" or profile.judges:
        return profile
    return next((one for one in PROFILES.values() if one.judges), profile)

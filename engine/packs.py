"""World packs: folders of text that hold everything specific to one world."""

from dataclasses import dataclass
from pathlib import Path
from typing import cast

import yaml
from pydantic import BaseModel, ConfigDict

from .state.events import DetailAdded, Event, Hardness, SettingChanged, Visibility


class PackFact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    text: str
    visibility: Visibility = "visible"
    known_by: tuple[str, ...] = ()
    hardness: Hardness = "firm"


class PackFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str
    name: str
    version: str
    summary: str
    facts: list[PackFact] = []


@dataclass(frozen=True)
class Pack:
    about: PackFile
    style: str
    opening: str

    def starting_events(self) -> list[Event]:
        """Copied into the story, so editing a pack never changes a running one."""
        events: list[Event] = [SettingChanged(key="style", value=self.style)]
        events += [
            DetailAdded(
                fact_id=fact.id,
                text=fact.text,
                visibility=fact.visibility,
                known_by=fact.known_by,
                hardness=fact.hardness,
                source="pack",
            )
            for fact in self.about.facts
        ]
        return events


def load_pack(folder: Path) -> Pack:
    data = cast(object, yaml.safe_load((folder / "world.yaml").read_text("utf-8")))
    return Pack(
        about=PackFile.model_validate(data),
        style=(folder / "style.md").read_text("utf-8").strip(),
        opening=(folder / "opening.md").read_text("utf-8").strip(),
    )


def load_packs(folder: Path) -> dict[str, Pack]:
    packs = [load_pack(path.parent) for path in sorted(folder.glob("*/world.yaml"))]
    return {pack.about.id: pack for pack in packs}

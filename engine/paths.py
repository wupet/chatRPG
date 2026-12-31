"""Where things live. Player data stays outside the repository."""

import os
from dataclasses import dataclass
from pathlib import Path

import platformdirs

REPO = Path(__file__).resolve().parent.parent
PACKS = REPO / "packs"
WEB_DIST = REPO / "web" / "dist"
PROMPTS = Path(__file__).resolve().parent / "prompts"


@dataclass(frozen=True)
class DataFolder:
    root: Path

    @property
    def stories(self) -> Path:
        return self.root / "stories"

    @property
    def app_db(self) -> Path:
        return self.root / "app.db"

    @property
    def config(self) -> Path:
        return self.root / "config.toml"

    def prepare(self) -> None:
        self.stories.mkdir(parents=True, exist_ok=True)


def default_data_folder() -> DataFolder:
    override = os.environ.get("ENGINE_DATA_DIR")
    return DataFolder(
        Path(override) if override else platformdirs.user_data_path("chatRPG", appauthor=False)
    )

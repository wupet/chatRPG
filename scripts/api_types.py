"""Generate the page's types from the server, or check that they are current with --check."""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from engine.api.app import create_app
from engine.paths import DataFolder

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SCHEMA = WEB / "openapi.json"
TYPES = WEB / "src" / "schema.d.ts"


def main() -> int:
    before = [path.read_text("utf-8") if path.exists() else "" for path in (SCHEMA, TYPES)]
    # The folder is never touched: only starting the server prepares it.
    schema = create_app(DataFolder(Path(tempfile.gettempdir()) / "unused")).openapi()
    SCHEMA.write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8", newline="\n")
    npm = shutil.which("npm") or "npm"
    subprocess.run([npm, "run", "--silent", "types"], cwd=WEB, check=True, capture_output=True)
    after = [path.read_text("utf-8") for path in (SCHEMA, TYPES)]
    if "--check" in sys.argv and before != after:
        print("The page's types were out of date. They are updated now, so commit them.")
        return 1
    print("The page's types are current")
    return 0


if __name__ == "__main__":
    sys.exit(main())

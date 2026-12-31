"""Run the command that proves a goal check, save its output, and record the result.

uv run python scripts/evidence.py spending-is-limited     one check
uv run python scripts/evidence.py --all                   every check that has a command

This is the only thing that writes statuses in features.json.
"""

import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
FEATURES = ROOT / "features.json"


def prove(feature: dict[str, Any]) -> bool:
    command: str = feature["command"]
    done = subprocess.run(
        command.split(),
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "NO_COLOR": "1", "PYTHONUTF8": "1"},
    )
    commit = subprocess.run(
        ["git", "describe", "--always", "--dirty"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    checked = datetime.now(UTC).isoformat(timespec="seconds")
    output = done.stdout + done.stderr
    # The repository is public, so leave out where it sits on this computer.
    output = re.sub(re.escape(str(Path.home())), "~", output, flags=re.IGNORECASE)
    evidence = ROOT / "docs" / "evidence" / f"{feature['id']}.txt"
    evidence.parent.mkdir(parents=True, exist_ok=True)
    evidence.write_text(
        f"$ {command}\ncommit {commit}, {checked}, exit code {done.returncode}\n\n{output}",
        encoding="utf-8",
        newline="\n",
    )
    feature["status"] = "passing" if done.returncode == 0 else "failing"
    feature["evidence"] = evidence.relative_to(ROOT).as_posix()
    feature["checked"] = checked
    return done.returncode == 0


def main() -> int:
    features: list[dict[str, Any]] = json.loads(FEATURES.read_text("utf-8"))
    wanted = sys.argv[1:]
    chosen = [f for f in features if f["command"] and (wanted == ["--all"] or f["id"] in wanted)]
    if not chosen:
        print("Name a check that has a command:", *(f["id"] for f in features if f["command"]))
        return 1
    results = [prove(feature) for feature in chosen]
    FEATURES.write_text(
        json.dumps(features, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    for feature in chosen:
        print(f"{feature['status']:8} {feature['id']}")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

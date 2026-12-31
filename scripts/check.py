"""Every check in one command.

uv run python scripts/check.py          fast: lint, types and the fast tests
uv run python scripts/check.py --full   also the page build, generated types, secrets and browser
uv run python scripts/check.py --hook   fast, as Claude Code's Stop hook: exit code 2 blocks
"""

import hashlib
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
PASSED = ROOT / ".check-passed"

type Step = tuple[str, list[str], Path]


def tool(name: str) -> str:
    return shutil.which(name) or name


PY = [sys.executable, "-m"]
NPM = [tool("npm"), "run", "--silent"]

FAST: list[Step] = [
    ("ruff", [*PY, "ruff", "check", "."], ROOT),
    ("ruff format", [*PY, "ruff", "format", "--check", "."], ROOT),
    ("pyright", [*PY, "pyright"], ROOT),
    ("pytest", [*PY, "pytest", "-n", "4"], ROOT),
    ("eslint", [*NPM, "lint"], WEB),
    ("tsc", [*NPM, "typecheck"], WEB),
    ("vitest", [*NPM, "test"], WEB),
]
FULL: list[Step] = [
    ("secrets", [sys.executable, "scripts/secret_scan.py", "--all"], ROOT),
    ("generated types", [sys.executable, "scripts/api_types.py", "--check"], ROOT),
    ("build", [*NPM, "build"], WEB),
]
BROWSER: Step = ("browser", [*NPM, "e2e"], WEB)  # needs the build, so it runs after it


def run(step: Step) -> tuple[str, bool, str, float]:
    name, command, folder = step
    started = time.monotonic()
    done = subprocess.run(
        command,
        cwd=folder,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "PYTHONUTF8": "1", "NO_COLOR": "1"},
    )
    output = (done.stdout + done.stderr).strip()
    return name, done.returncode == 0, output, time.monotonic() - started


def fingerprint() -> str:
    """Changes whenever any file that git knows or could know changes."""
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z"],
        cwd=ROOT,
        capture_output=True,
        check=True,
    ).stdout.decode()
    digest = hashlib.sha256()
    for name in sorted(set(listed.split("\0")) - {""}):
        path = ROOT / name
        digest.update(name.encode())
        digest.update(path.read_bytes() if path.is_file() else b"gone")
    return digest.hexdigest()


def main() -> int:
    hook = "--hook" in sys.argv
    if hook and PASSED.exists() and PASSED.read_text() == fingerprint():
        return 0  # nothing has changed since the last pass

    steps = FAST + (FULL if "--full" in sys.argv else [])
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, steps))
    if "--full" in sys.argv and all(ok for _, ok, _, _ in results):
        results.append(run(BROWSER))

    report = sys.stderr if hook else sys.stdout  # the hook's stderr is what Claude reads
    for name, ok, output, seconds in results:
        if not ok:
            print(f"\n--- {name} failed ---\n{output[-6000:]}", file=report)
        elif not hook:
            last = output.splitlines()[-1] if output else "ok"
            print(f"{name:16} {seconds:5.1f}s  {last}")
    failed = [name for name, ok, _, _ in results if not ok]
    if failed:
        print(f"\nFailing: {', '.join(failed)}", file=report)
        return 2 if hook else 1
    PASSED.write_text(fingerprint())
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
        sys.stderr.reconfigure(encoding="utf-8")  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    try:
        sys.exit(main())
    except Exception as error:
        # Only exit code 2 blocks, so a check that can't run must not look like a pass.
        print(f"The checks couldn't run: {error!r}", file=sys.stderr)
        sys.exit(2)

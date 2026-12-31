"""Refuse to commit anything that looks like a key.

Runs before each commit on the staged files, and with --all in CI on every tracked file.
"""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from detect_secrets.core.secrets_collection import SecretsCollection
from detect_secrets.settings import default_settings

ROOT = Path(__file__).resolve().parent.parent
# Checked everywhere. detect-secrets only notices these when they are in quotes.
KEYS = re.compile(
    rb"sk-or-[a-z0-9-]*[0-9a-f]{16,}|sk-[A-Za-z0-9_-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}"
)
# Full of checksums, which look like secrets. They still get the check above.
CHECKSUM_FILES = {"uv.lock", "web/package-lock.json"}


def git(*arguments: str) -> bytes:
    return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, check=True).stdout


def find(names: list[str], *, staged: bool) -> list[str]:
    found: list[str] = []
    with tempfile.TemporaryDirectory() as folder, default_settings():
        collection = SecretsCollection(root=folder)
        for name in names:
            # What will be committed is the staged copy, which can differ from the one on disk.
            content = git("show", f":{name}") if staged else (ROOT / name).read_bytes()
            for number, line in enumerate(content.splitlines(), start=1):
                if KEYS.search(line):
                    found.append(f"{name}:{number}: looks like an API key")
            if name not in CHECKSUM_FILES:
                copy = Path(folder) / name
                copy.parent.mkdir(parents=True, exist_ok=True)
                copy.write_bytes(content)
                collection.scan_file(name)
        for name, secret in collection:
            found.append(f"{Path(name).as_posix()}:{secret.line_number}: {secret.type}")
    return found


def main() -> int:
    everything = "--all" in sys.argv
    listed = (
        git("ls-files", "-z")
        if everything
        else git("diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    )
    names = [name for name in listed.decode().split("\0") if name]
    if everything:
        names = [name for name in names if (ROOT / name).is_file()]
    found = find(names, staged=not everything)
    if found:
        print("Possible secrets found. The value is not shown here.", *found, sep="\n  ")
        print("If one is a false alarm, end that line with: pragma: allowlist secret")
        return 1
    print(f"No secrets in {len(names)} files")
    return 0


if __name__ == "__main__":
    sys.exit(main())

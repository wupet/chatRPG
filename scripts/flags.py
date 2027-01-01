"""The replies that the player flagged while playing.

uv run python scripts/flags.py          lists the new ones
uv run python scripts/flags.py --all    lists all of them
uv run python scripts/flags.py --done   marks the ones that exist now as read

Flags are in the player's own data and can quote real chats, so nothing this prints belongs in the
repository. Reading never changes the file.
"""

import sqlite3
import sys
from collections import Counter
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from engine.instructions import instructions_version
from engine.paths import default_data_folder


def _has_flags(db: sqlite3.Connection) -> bool:
    found = db.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'flags'")
    return found.fetchone() is not None


def listed(path: Path, everything: bool = False) -> str:
    if not path.is_file():
        return "No flags yet."
    with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        where = "" if everything else "WHERE read_at IS NULL"
        query = f"SELECT * FROM flags {where} ORDER BY created_at"
        rows = db.execute(query).fetchall() if _has_flags(db) else []
    if not rows:
        return "No flags yet." if everything else "No new flags."
    now = instructions_version()

    def written(row: sqlite3.Row) -> str:
        version = row["instructions"] or "not recorded"
        return f"{version} (the current ones)" if version == now else version

    counts = Counter((row["model"] or "no model", written(row)) for row in rows)
    parts = [f"{len(rows)} flagged"]
    parts += [f"- {n} by {model}, instructions {version}" for (model, version), n in counts.items()]
    for row in rows:
        parts.append(
            f"\n=== {row['story_id']}, turn {row['turn_id']}, version {row['version']}, "
            f"{row['created_at'][:10]}\n{row['model'] or 'no model'}, instructions {written(row)}"
        )
        parts.append(f"Note: {row['note'] or '(none)'}")
        parts.append(f"\nMove: {row['move'] or '(none)'}\n\nReply:\n{row['reply']}")
    return "\n".join(parts)


def mark_read(path: Path) -> int:
    if not path.is_file():
        return 0
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        if not _has_flags(db):
            return 0
        now = datetime.now(UTC).isoformat(timespec="milliseconds")
        return db.execute("UPDATE flags SET read_at = ? WHERE read_at IS NULL", (now,)).rowcount


def main() -> None:
    path = default_data_folder().app_db
    if "--done" in sys.argv:
        print(f"{mark_read(path)} marked as read.")
    else:
        print(listed(path, "--all" in sys.argv))


if __name__ == "__main__":
    main()

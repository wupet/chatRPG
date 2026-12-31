"""A blind comparison: two replies to the same moment, side by side, to pick from.

uv run python scripts/compare.py            opens the page
uv run python scripts/compare.py --results  joins the answers with the key, and counts them

Everything it reads and writes stays in the `compare` folder of the player's data, because it can
hold real chats:
- pairs.json: a list of {id, before: [{move, reply}], move, left, right}. When the two sides had
  different openings, `before` is empty and `setting` says where the story stands instead.
- key.json: for each id, {set, kind, left, right}, which says what wrote each reply. The page never
  gets any of it.
- answers.json: for each id, {pick: "left", "right" or "tie", note}
"""

import json
import sys
import webbrowser
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock
from typing import Any

from engine.paths import default_data_folder

PORT = 8450
PAGE = Path(__file__).with_name("compare.html")
PICKS = ("left", "right", "tie")


def read(path: Path) -> Any:
    return json.loads(path.read_text("utf-8")) if path.is_file() else {}


def save(folder: Path, pair: str, pick: str | None, note: str) -> None:
    """Keeps one answer. The file is replaced in one step, so it is never half written."""
    answers = read(folder / "answers.json")
    answers[pair] = {"pick": pick, "note": note}
    new = folder / "answers.new"
    new.write_text(json.dumps(answers, indent=1, ensure_ascii=False), "utf-8")
    new.replace(folder / "answers.json")


def results(folder: Path) -> str:
    """How often each version was picked, in each set, and what the notes say."""
    answers, key = read(folder / "answers.json"), read(folder / "key.json")
    counts: dict[tuple[str, str], Counter[str]] = {}
    notes: list[str] = []
    for pair, answer in sorted(answers.items(), key=lambda one: int(one[0])):
        about = key[pair]
        if answer["pick"]:
            chosen = "tie" if answer["pick"] == "tie" else about[answer["pick"]]
            for kind in ("all", about["kind"]):
                counts.setdefault((about["set"], kind), Counter())[chosen] += 1
        if answer["note"]:
            sides = f"left {about['left']}, right {about['right']}"
            notes.append(f"{pair} ({about['set']}, {sides}): {answer['note']}")
    lines = [
        f"{group}, {kind} moves: " + ", ".join(f"{who} {n}" for who, n in count.most_common())
        for (group, kind), count in sorted(counts.items())
    ]
    return "\n".join([*lines, *notes]) or "No answers yet."


def server(folder: Path, port: int = PORT) -> ThreadingHTTPServer:
    lock = Lock()
    host = ""

    class Handler(BaseHTTPRequestHandler):
        def answer(self, status: int, body: bytes = b"", kind: str = "application/json") -> None:
            self.send_response(status)
            self.send_header("Content-Type", f"{kind}; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def ours(self) -> bool:
            """Other websites can reach this computer too, but not under this name."""
            return self.headers.get("Host") == host

        def do_GET(self) -> None:
            if not self.ours():
                self.answer(403)
            elif self.path == "/":
                self.answer(200, PAGE.read_bytes(), "text/html")
            elif self.path == "/data":
                with lock:
                    answers = read(folder / "answers.json")
                data: dict[str, Any] = {
                    "pairs": read(folder / "pairs.json") or [],
                    "answers": answers,
                }
                self.answer(200, json.dumps(data).encode())
            else:
                self.answer(404)

        def do_POST(self) -> None:
            if not self.ours() or self.headers.get("Content-Type") != "application/json":
                return self.answer(403)
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                pair, pick, note = str(body["id"]), body["pick"], str(body["note"])[:4000]
            except (KeyError, TypeError, ValueError):
                return self.answer(400)
            known = {str(one["id"]) for one in read(folder / "pairs.json")}
            if pair not in known or pick not in (*PICKS, None):
                return self.answer(400)
            with lock:
                save(folder, pair, pick, note)
            return self.answer(204)

        def log_message(self, format: str, *args: Any) -> None:
            pass

    running = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    host = f"127.0.0.1:{running.server_port}"
    return running


def main() -> None:
    folder = default_data_folder().root / "compare"
    if "--results" in sys.argv:
        print(results(folder))
        return
    if not (folder / "pairs.json").is_file():
        sys.exit(f"There are no pairs in {folder}.")
    running = server(folder)
    address = f"http://127.0.0.1:{PORT}/"
    print(f"The comparison is at {address}. Answers are saved as you go. Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        webbrowser.open(address)
    try:
        running.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()

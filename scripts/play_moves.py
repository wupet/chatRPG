"""Play a list of moves on a real model and save the replies, to compare ways of writing.

uv run python scripts/play_moves.py --model deepseek-v4.1-flash --limit 0.05 --out replies.json

It uses your OpenRouter key and costs money, up to the limit. It has its own database, so your
chats and your monthly total in the app don't change. With --data that database stays in a folder,
outside the repository, and a later run goes on with the same story. Set PYTHONPATH to an older
copy of this repository to play the same moves on that version.
"""

import argparse
import json
import sys
import tempfile
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
from fastapi.testclient import TestClient  # noqa: E402

from engine.api.app import create_app  # noqa: E402
from engine.config import read_key  # noqa: E402
from engine.models.openrouter import OpenRouterClient  # noqa: E402
from engine.models.practice import PracticeClient  # noqa: E402
from engine.paths import PACKS, DataFolder, default_data_folder  # noqa: E402

MOVES = Path(__file__).parent.parent / "docs" / "samples" / "moves.txt"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", required=True)
    parser.add_argument("--limit", type=float, required=True, help="US dollars, at most")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--world", default="isekai")
    parser.add_argument("--moves", type=Path, default=MOVES)
    parser.add_argument("--data", type=Path, help="a folder to keep the story in")
    parser.add_argument("--no-memory", action="store_true", help="record and compare nothing")
    options = parser.parse_args()
    moves = [line for line in options.moves.read_text("utf-8").splitlines() if line.strip()]
    key_file = default_data_folder().config
    clients = {
        "practice": PracticeClient(0),
        "openrouter": OpenRouterClient(lambda: read_key(key_file)),
    }
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        kept = DataFolder(options.data or Path(folder))
        app = create_app(kept, packs=PACKS, clients=clients)
        with TestClient(app, base_url="http://127.0.0.1") as client:
            settings = {"default_model": options.model, "monthly_limit_usd": options.limit}
            if options.no_memory:
                settings["helpers"] = {options.model: {"memory": False, "facts": False}}
            client.patch("/api/settings", json=settings).raise_for_status()
            already = client.get("/api/stories").json()
            new = {"world_id": options.world}
            story = already[0] if already else client.post("/api/stories", json=new).json()
            url = f"/api/stories/{story['id']}"
            client.patch(url, json={"model": options.model}).raise_for_status()
            before = len(client.get(url).json()["turns"])
            for number, move in enumerate(moves, start=1):
                last = client.get(url).json()["turns"][-1]["id"]
                body = {"text": move, "expected_turn": last}
                sent = client.post(f"{url}/moves", json=body).json()
                client.get(f"{url}/moves/{sent['id']}/stream")
                story = client.get(url).json()
                if story["open_move"] and story["open_move"]["clashes"]:
                    print(f"Move {number} was warned about: {story['open_move']['clashes']}")
                    client.post(f"{url}/moves/{sent['id']}/anyway", json={}).raise_for_status()
                    client.get(f"{url}/moves/{sent['id']}/stream")
                    story = client.get(url).json()
                if story["open_move"]:
                    print(f"Move {number} failed: {story['open_move']['problem']['title']}")
                    break
            turns = [{"move": t["input"], "reply": t["reply"]} for t in story["turns"][before:]]
            options.out.write_text(json.dumps(turns, indent=1, ensure_ascii=False), "utf-8")
            spent = client.get("/api/settings").json()["spent_usd"]
            print(f"{len(turns)} of {len(moves)} moves, ${spent:.4f}")
    return 0 if len(turns) == len(moves) else 1


if __name__ == "__main__":
    sys.exit(main())

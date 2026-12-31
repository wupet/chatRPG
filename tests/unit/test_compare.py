import json
from collections.abc import Iterator
from pathlib import Path
from threading import Thread

import httpx
import pytest

from scripts import compare

PAIR = {"id": 1, "before": [{"move": None, "reply": "It rains."}], "move": "I wait."}


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    (tmp_path / "pairs.json").write_text(json.dumps([{**PAIR, "left": "A", "right": "B"}]), "utf-8")
    key = {"1": {"set": "style", "kind": "short", "left": "SECRET-new", "right": "SECRET-old"}}
    (tmp_path / "key.json").write_text(json.dumps(key), "utf-8")
    return tmp_path


@pytest.fixture
def page(folder: Path) -> Iterator[httpx.Client]:
    running = compare.server(folder, 0)
    Thread(target=running.serve_forever, daemon=True).start()
    with httpx.Client(base_url=f"http://127.0.0.1:{running.server_address[1]}") as client:
        yield client
    running.shutdown()
    running.server_close()


def test_the_page_never_says_what_wrote_a_reply(page: httpx.Client) -> None:
    assert "Which reply" in page.get("/").text
    data = page.get("/data").text
    assert '"left": "A"' in data
    assert "SECRET" not in data
    assert page.get("/key.json").status_code == 404


def test_answers_are_kept_and_counted(page: httpx.Client, folder: Path) -> None:
    assert compare.results(folder) == "No answers yet."
    for pick in ("right", "left"):  # a second thought replaces the first
        sent = page.post("/answer", json={"id": 1, "pick": pick, "note": "Clearer."})
        assert sent.status_code == 204
    assert page.get("/data").json()["answers"] == {"1": {"pick": "left", "note": "Clearer."}}
    told = compare.results(folder)
    assert "style, all moves: SECRET-new 1" in told
    assert "style, short moves: SECRET-new 1" in told
    assert "Clearer." in told


def test_only_real_answers_from_this_page_count(page: httpx.Client, folder: Path) -> None:
    assert page.post("/answer", json={"id": 2, "pick": "left", "note": ""}).status_code == 400
    assert page.post("/answer", json={"id": 1, "pick": "both", "note": ""}).status_code == 400
    assert page.post("/answer", content="{}").status_code == 403
    assert page.get("/data", headers={"Host": "elsewhere.example"}).status_code == 403
    assert not (folder / "answers.json").exists()

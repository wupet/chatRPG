import json
import random
from pathlib import Path
from typing import Any

import pytest

from scripts import grade

PAIRS: list[dict[str, Any]] = [
    {"id": 1, "before": [{"move": None, "reply": "It rains."}], "move": "I wait."},
    {"id": 2, "before": [], "setting": "A new chat.", "move": "I run."},
]


@pytest.fixture
def source(tmp_path: Path) -> Path:
    pairs = [{**one, "left": f"left{one['id']}", "right": f"right{one['id']}"} for one in PAIRS]
    key = {
        "1": {"set": "s", "kind": "short", "left": "SECRET-new", "right": "SECRET-old"},
        "2": {"set": "s", "kind": "short", "left": "SECRET-old", "right": "SECRET-new"},
    }
    answers = {"1": {"pick": "left", "note": "ZQ"}, "2": {"pick": "left", "note": ""}}
    for name, value in (("pairs", pairs), ("key", key), ("answers", answers)):
        (tmp_path / f"{name}.json").write_text(json.dumps(value), "utf-8")
    return tmp_path


def judge(source: Path, out: Path, number: int, likes: str) -> None:
    """Prefers the reply whose text starts with `likes`, or the one called A or B."""
    sides = json.loads((source / "sides.json").read_text("utf-8"))[str(number)]
    found = [
        {
            "id": name,
            "fails": {"A": ["clear"], "B": []},
            "interesting": {"A": 3, "B": 4},
            "quotes": [{"from": "A", "quote": side["A"], "about": "unclear"}],
            "better": likes if likes in "AB" else ("A" if side["A"] == likes else "B"),
            "why": "Because.",
        }
        for name, side in sides.items()
    ]
    (out / f"verdict-{number}.json").write_text(json.dumps(found), "utf-8")


def test_packets_swap_sides_and_give_nothing_away(source: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    grade.split(source, out, random.Random(1))
    one, two = (json.loads((source / "sides.json").read_text("utf-8"))[n] for n in ("1", "2"))
    sides = [{side["pair"]: side["A"] for side in kept.values()} for kept in (one, two)]
    for pair in ("1", "2"):
        assert {sides[0][pair], sides[1][pair]} == {"left", "right"}
    for number in grade.BOTH:
        text = (out / f"packet-{number}.md").read_text("utf-8")
        assert "left1" in text and "right2" in text and "A new chat." in text
        assert "SECRET" not in text and "ZQ" not in text
    assert sorted(path.name for path in out.iterdir()) == ["packet-1.md", "packet-2.md"]


def test_only_a_pick_that_survives_the_swap_counts(source: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    grade.split(source, out, random.Random(1))
    for number in grade.BOTH:
        judge(source, out, number, "A")  # always the first one, whatever it says
    assert {one["result"] for one in grade.join(source, out).values()} == {"tie"}

    for number in grade.BOTH:
        judge(source, out, number, "left")
    graded = grade.join(source, out)
    assert (graded["1"]["result"], graded["2"]["result"]) == ("SECRET-new", "SECRET-old")
    told = grade.report(source, graded)
    assert "Same as the player: 2 of 2. The opposite: 0 of 2." in told
    assert "ZQ" not in told


def test_a_stretch_shows_every_turn_of_both_sides(source: Path, tmp_path: Path) -> None:
    turns = {
        side: [{"move": f"{side} {n}", "reply": f"so {side} {n}"} for n in (1, 2)]
        for side in grade.OTHER
    }
    pair = {"id": 1, "before": [], "setting": "New.", "about": "A cozy comedy.", **turns}
    (source / "pairs.json").write_text(json.dumps([pair]), "utf-8")
    grade.split(source, tmp_path / "out", random.Random(1))
    for number in grade.BOTH:
        text = (tmp_path / "out" / f"packet-{number}.md").read_text("utf-8")
        assert all(text.count(f"so {side} {n}") == 1 for side in grade.OTHER for n in (1, 2))
        assert "A cozy comedy." in text and "to answer" not in text


def test_a_verdict_must_cover_every_pair(source: Path, tmp_path: Path) -> None:
    out = tmp_path / "out"
    grade.split(source, out, random.Random(1))
    for number in grade.BOTH:
        (out / f"verdict-{number}.json").write_text("[]", "utf-8")
    with pytest.raises(ValueError, match="doesn't cover"):
        grade.join(source, out)


def test_nothing_is_graded_inside_the_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.argv", ["grade.py", "split", str(grade.ROOT / "pairs"), "out"])
    with pytest.raises(SystemExit, match="outside the repository"):
        grade.main()

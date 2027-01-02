import os
import shutil
from pathlib import Path
from typing import Any

import pytest

from engine.cli import packages_are_stale
from engine.config import ensure_config, read_key
from engine.models.adapter import Message, ModelRequest
from engine.models.gateway import worst_case_usd
from engine.models.profiles import PRACTICE, PROFILES
from engine.packs import load_pack, load_packs
from engine.paths import PACKS
from engine.state.events import (
    DetailAdded,
    SettingChanged,
    UnknownEvent,
    dump_event,
    load_event,
)
from engine.state.replay import replay
from engine.story.file import Move, Turn
from engine.turn.narrate import DROP_BLOCK, build, finish_at_sentence


def test_key_file_starts_as_a_placeholder_and_is_never_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    assert read_key(path) == ("missing", None)
    ensure_config(path)
    assert read_key(path) == ("missing", None)
    path.write_text('openrouter_api_key = "abc"\n', encoding="utf-8-sig")
    ensure_config(path)
    status, key = read_key(path)
    assert status == "ready"
    assert key is not None
    assert key.get_secret_value() == "abc"
    assert "abc" not in repr(key)


def test_a_key_file_with_a_typo_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_text("openrouter_api_key = abc", encoding="utf-8")
    assert read_key(path) == ("unreadable", None)


@pytest.mark.parametrize(
    ("text", "kept"),
    [
        ("It opens. She steps b", "It opens."),
        ('"Come in." He turns and', '"Come in."'),
        ("It opens.", "It opens."),
        ("no sentence yet", "no sentence yet"),
    ],
)
def test_cut_off_replies_end_at_a_sentence(text: str, kept: str) -> None:
    assert finish_at_sentence(text) == kept


def test_events_survive_saving_and_unknown_ones_are_refused() -> None:
    events = [
        DetailAdded(fact_id="a", text="It rains.", source="pack", known_by=("x",)),
        SettingChanged(key="style", value="Plain."),
    ]
    assert [load_event(*dump_event(event)) for event in events] == events
    with pytest.raises(UnknownEvent):
        load_event("detail_added", 99, {})
    with pytest.raises(UnknownEvent):
        load_event("something_new", 1, {})


def written(text: str, **more: Any) -> Move:
    return Move(9, 1, text, "running", "", None, **more)


def test_the_narrator_gets_visible_facts_and_the_whole_recent_story() -> None:
    state = replay(
        [
            DetailAdded(fact_id="seen", text="It rains.", source="pack"),
            DetailAdded(fact_id="kept", text="SECRET", source="pack", visibility="hidden"),
        ]
    )
    turns = [Turn(1, None, None, "Opening.", ""), Turn(2, 1, "I wait.", "Time passes.", "")]
    prompt = build(PRACTICE, state, turns, written("I leave."))
    assert prompt.facts_given == ["seen"]
    text = "\n".join(m.content for m in prompt.request.messages)
    assert "It rains." in text
    assert "SECRET" not in text
    *before, last = [m.content for m in prompt.request.messages[2:]]
    assert before == ["Opening.", "I wait.", "Time passes."]
    assert last.startswith("I leave.\n\n[For the narrator: ")


def test_long_stories_drop_old_turns_in_blocks_but_keep_the_opening() -> None:
    turns = [Turn(1, None, None, "Opening.", "")]
    turns += [Turn(n, n, f"move {n}", "word " * 800, "") for n in range(2, 102)]
    contents = [
        m.content for m in build(PRACTICE, replay([]), turns, written("now")).request.messages
    ]
    assert contents[2] == "Opening."
    first_kept = int(contents[3].split()[1])
    assert (first_kept - 2) % DROP_BLOCK == 0
    assert 2 < first_kept < 101
    assert sum(map(len, contents)) < 130_000


def test_worst_case_is_never_less_than_the_price_of_the_longest_reply() -> None:
    profile = PROFILES["glm-5.3"]
    cost = worst_case_usd(ModelRequest("narrator", profile, (Message("user", "é" * 1000),)))
    assert cost > (2000 * 1.05 + 4000 * 4.20) / 1e6


def test_every_pack_loads() -> None:
    packs = load_packs(PACKS)
    assert set(packs) == {"hero", "isekai", "mystery", "river"}
    for pack in packs.values():
        ids = [fact.id for fact in pack.about.facts]
        assert len(ids) == len(set(ids))
        assert pack.opening
        assert pack.style
        assert pack.cover
        assert pack.about.tags
        assert pack.characters


def test_chat_names_come_from_the_opening_and_never_repeat() -> None:
    pack = load_packs(PACKS)["isekai"]
    taken: set[str] = set()
    for _ in range(len(pack.about.chat_names) + 2):
        name = pack.suggest_name(taken)
        assert name not in taken
        taken.add(name)
    assert f"{pack.about.chat_names[0]} 3" in taken


SECRET = """
- id: s1
  truth: T
  revealed_after: [a]
  clues: [{ id: a, text: C, found_by: Looking, needs: { present: [x], draw: not_failed } }]
"""


def test_secrets_are_checked_when_a_pack_loads(tmp_path: Path) -> None:
    folder = tmp_path / "w"
    shutil.copytree(PACKS / "mystery", folder)
    file = folder / "secrets.yaml"
    file.write_text(SECRET, encoding="utf-8")
    assert load_pack(folder).secrets[0].clues[0].needs.present == ["x"]
    file.write_text(SECRET.replace("[a]", "[b]"), encoding="utf-8")
    with pytest.raises(ValueError, match="a clue it doesn't have"):
        load_pack(folder)


def test_packages_are_installed_again_after_an_update(tmp_path: Path) -> None:
    wanted = tmp_path / "package-lock.json"
    installed = tmp_path / "node_modules" / ".package-lock.json"
    wanted.touch()
    assert packages_are_stale(tmp_path)
    installed.parent.mkdir()
    installed.touch()
    os.utime(wanted, (1000, 1000))
    assert not packages_are_stale(tmp_path)
    os.utime(installed, (500, 500))
    assert packages_are_stale(tmp_path)

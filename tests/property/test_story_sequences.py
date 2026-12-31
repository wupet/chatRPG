"""Random sequences of everything a player can do, compared with a very simple model.

The model keeps each branch as a plain list of steps. It knows nothing about nodes, parents or
pointers, so it can only agree with the story file if the file is right.
"""

import sqlite3
import tempfile
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from engine.settings import StorySettings
from engine.state.events import DetailAdded
from engine.story.file import NothingThere, StoryFile

from ..unit.test_story_file import make


@dataclass
class Step:
    """A turn, or a change to the settings (which has no reply)."""

    reply: str | None
    fact: str | None = None
    length: str | None = None  # the setting from here on, if this step changed it


@dataclass
class Line:
    steps: list[Step]
    undone: list[Step] = field(default_factory=lambda: list[Step]())
    # The other replies for the newest turn, each with the changes made after it.
    others: list[list[Step]] = field(default_factory=lambda: list[list[Step]]())

    def length(self) -> str:
        return next((s.length for s in reversed(self.steps) if s.length), "natural")

    def newest(self) -> int:
        return max(i for i, step in enumerate(self.steps) if step.reply)

    def set_length(self, length: str) -> None:
        if self.length() != length:
            self.steps.append(Step(None, length=length))


class Expected:
    def __init__(self) -> None:
        self.lines = [Line([Step("Once.", "a")])]
        self.at = 0
        self.open: tuple[str, int | None] | None = None  # status, and the step written again

    @property
    def line(self) -> Line:
        return self.lines[self.at]

    def keep_undone(self) -> None:
        line = self.line
        if any(step.reply for step in line.undone):
            self.lines.append(Line(deepcopy(line.steps + line.undone)))
            line.others = []
        line.undone = []

    def finish(self, reply: str, fact: str) -> None:
        assert self.open
        line, again = self.line, self.open[1]
        self.open = None
        if again is None:
            self.keep_undone()
            line.steps.append(Step(reply, fact))
            line.others = []
            return
        before = line.steps[:again]
        new = Line([*before, Step(reply, fact)])
        length = line.length()
        if length != Line(before).length():
            new.steps[-1].length = length
        if again == line.newest() and not self.followed(line):
            line.others.append(line.steps[again:] + line.undone)
            line.steps, line.undone = new.steps, []
        else:
            line.steps, line.undone = line.steps + line.undone, []
            self.lines.append(new)
            self.at = len(self.lines) - 1

    def followed(self, line: Line) -> bool:
        """Whether any branch goes on past this line's newest turn."""
        upto = [s.reply for s in line.steps if s.reply]
        for other in self.lines:
            replies = [s.reply for s in other.steps + other.undone if s.reply]
            if len(replies) > len(upto) and replies[: len(upto)] == upto:
                return True
        return False


# Finishing and going back and forth are repeated, so that they happen more often.
DOING = """
    send finish finish finish fail retry discard partial reopen undo undo redo redo again again
    edit setting version version branch
""".split()  # noqa: SIM905

ACTIONS = st.lists(
    st.tuples(
        st.sampled_from(DOING),
        st.integers(0, 9),
    ),
    max_size=40,
)


@pytest.mark.parametrize("half", [1, 2])  # two tests, so that they run side by side
@settings(max_examples=125, deadline=None)
@given(actions=ACTIONS)
def test_the_file_always_matches_the_simple_model(
    half: int, actions: list[tuple[str, int]]
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "s.story"
        story, expected = make(path), Expected()
        try:
            for number, (action, pick) in enumerate(actions):
                story = _act(story, expected, action, pick, number)
                _compare(story, expected)
            story.close()
            story = StoryFile.open(path)  # replays everything from the file
            if expected.open and expected.open[0] == "running":
                expected.open = ("interrupted", expected.open[1])
            _compare(story, expected)
        finally:
            story.close()


def _act(story: StoryFile, expected: Expected, action: str, pick: int, number: int) -> StoryFile:
    move, line, head = story.open_move(), expected.line, story.head()
    status = expected.open[0] if expected.open else None
    if action == "reopen":
        story.close()
        if status == "running" and expected.open:
            expected.open = ("interrupted", expected.open[1])
        return StoryFile.open(story.path)
    if move:
        if action == "partial" and status == "running":
            story.save_partial(move.id, "half")
        elif action == "finish" and status == "running":
            fact = f"f{number}"
            story.finish_move(
                move.id, f"r{number}", [], [DetailAdded(fact_id=fact, text=fact, source="t")]
            )
            expected.finish(f"r{number}", fact)
        elif action == "fail" and status == "running":
            story.stop_move(move.id, "failed", "half", "host_failed")
            expected.open = ("failed", expected.open[1] if expected.open else None)
        elif action == "retry" and status != "running":
            story.retry_move(move.id)
            expected.open = ("running", expected.open[1] if expected.open else None)
        elif action == "discard" and status != "running":
            story.discard_move(move.id)
            expected.open = None
        return story

    turns = [i for i, step in enumerate(line.steps) if step.reply]
    if action == "send":
        story.begin_move(f"move {number}", head)
        expected.open = ("running", None)
    elif action in ("again", "edit") and len(turns) > 1:
        chosen = pick % (len(turns) - 1) + 1 if action == "edit" else len(turns) - 1
        text = f"edited {number}" if action == "edit" else None
        story.begin_again(story.turns()[chosen].node_id, head, text=text)
        expected.open = ("running", turns[chosen])
    elif action == "undo" and len(line.steps) > 1:
        story.undo(head)
        line.undone.insert(0, line.steps.pop())
    elif action == "redo" and line.undone:
        story.redo(head)
        line.steps.append(line.undone.pop(0))
    elif action == "setting":
        length = ("shorter", "natural", "longer")[pick % 3]
        if length != line.length():
            story.change_settings(StorySettings(length=length), head)
            expected.keep_undone()
            line.set_length(length)
    elif action == "version" and story.versions():
        versions = story.versions()
        chosen = versions[pick % len(versions)]
        if chosen != story.turns()[-1].node_id:
            reply = story.turns(chosen)[-1].reply
            story.choose_version(chosen, head)
            at, length = line.newest(), line.length()
            found = next(o for o in line.others if o[0].reply == reply)
            line.others.remove(found)
            line.others.append(line.steps[at:] + line.undone)
            line.steps, line.undone = line.steps[:at] + found, []
            line.set_length(length)
    elif action == "branch":
        expected.at = pick % len(expected.lines)
        story.choose_branch(story.branches()[expected.at].id)
    return story


def _compare(story: StoryFile, expected: Expected) -> None:
    now = story.open_move()
    assert (now.status if now else None) == (expected.open[0] if expected.open else None)
    branches = story.branches()
    assert len(branches) == len(expected.lines)
    assert story.branch() == branches[expected.at]
    # Every branch is checked after every step, so a change to one can never alter another.
    for branch, line in zip(branches, expected.lines, strict=True):
        for node, steps in ((branch.head, line.steps), (branch.tip, line.steps + line.undone)):
            assert [t.reply for t in story.turns(node)] == [s.reply for s in steps if s.reply]
            assert list(story.state(node).details) == [s.fact for s in steps if s.fact]
            assert story.settings(node).length == Line(steps).length()
    line = expected.line
    if len([s for s in line.steps if s.reply]) > 1 and not expected.followed(line):
        shown = {story.turns(turn)[-1].reply for turn in story.versions()}
        assert shown == {line.steps[line.newest()].reply, *(o[0].reply for o in line.others)}
    else:
        assert story.versions() == []


def test_undo_all_the_way_and_redo_all_the_way(tmp_path: Path) -> None:
    story = make(tmp_path / "s.story")
    for number in range(20):
        move = story.begin_move(f"move {number}", story.head())
        story.finish_move(move.id, f"r{number}", [])
    whole = story.turns()
    for _ in range(20):
        story.undo(story.head())
    assert len(story.turns()) == 1
    try:
        story.undo(story.head())
        raise AssertionError("the opening was undone")
    except NothingThere:
        pass
    while story.next_steps()[1]:
        story.redo(story.head())
    assert story.turns() == whole
    story.close()


def test_nothing_unreachable_is_left_after_the_next_turn(tmp_path: Path) -> None:
    path = tmp_path / "s.story"
    story = make(path)
    story.finish_move(story.begin_move("go", story.head()).id, "one", [])
    for number in range(3):
        move = story.begin_again(story.turns()[-1].node_id, story.head())
        story.finish_move(move.id, f"again {number}", [])
        story.change_settings(
            StorySettings(length="shorter" if number % 2 else "longer"), story.head()
        )
    assert len(story.versions()) == 4
    story.finish_move(story.begin_move("on", story.head()).id, "two", [])
    story.close()
    db = sqlite3.connect(path)
    replies = [row[0] for row in db.execute("SELECT reply_text FROM nodes WHERE kind = 'turn'")]
    [moves] = db.execute("SELECT COUNT(*) FROM moves").fetchone()
    db.close()
    assert replies == ["again 2", "two"]
    assert moves == 2

"""Random sequences of everything a player can do, compared with a very simple model."""

import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from engine.state.events import DetailAdded
from engine.story.file import StoryFile

from ..unit.test_story_file import make


@dataclass
class Expected:
    replies: list[str] = field(default_factory=lambda: ["Once."])
    facts: list[str] = field(default_factory=lambda: ["a"])
    open_status: str | None = None


ACTIONS = st.lists(
    st.sampled_from(["send", "finish", "fail", "retry", "discard", "partial", "reopen"]),
    max_size=30,
)


@settings(max_examples=100, deadline=None)
@given(ACTIONS)
def test_the_file_always_matches_the_simple_model(actions: list[str]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "s.story"
        story, expected = make(path), Expected()
        for number, action in enumerate(actions):
            move = story.open_move()
            running = expected.open_status == "running"
            waiting = expected.open_status in ("failed", "interrupted")
            if action == "send" and move is None:
                story.begin_move(f"move {number}", story.head())
                expected.open_status = "running"
            elif action == "partial" and move and running:
                story.save_partial(move.id, "half")
            elif action == "finish" and move and running:
                fact = f"f{number}"
                event = DetailAdded(fact_id=fact, text=fact, source="t")
                story.finish_move(move.id, f"reply {number}", [], [event])
                expected.replies.append(f"reply {number}")
                expected.facts.append(fact)
                expected.open_status = None
            elif action == "fail" and move and running:
                story.stop_move(move.id, "failed", "half", "host_failed")
                expected.open_status = "failed"
            elif action == "retry" and move and waiting:
                story.retry_move(move.id)
                expected.open_status = "running"
            elif action == "discard" and move and waiting:
                story.discard_move(move.id)
                expected.open_status = None
            elif action == "reopen":
                story.close()
                story = StoryFile.open(path)
                if running:
                    expected.open_status = "interrupted"

            now = story.open_move()
            assert (now.status if now else None) == expected.open_status
            assert [turn.reply for turn in story.turns()] == expected.replies
            assert list(story.state().details) == expected.facts
        story.close()

"""Goal 1 check: markup is parsed by code."""

from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from engine.markup import parse


def split(text: str) -> list[tuple[str, str]]:
    return [(s.kind, s.text) for s in parse(text) if s.text.strip()]


def test_the_example_from_the_design() -> None:
    assert split("*leans close to Mira* \"Don't trust him.\" (He's bluffing.)") == [
        ("action", "leans close to Mira"),
        ("speech", "Don't trust him."),
        ("context", "He's bluffing."),
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # Nesting: the outermost mark wins.
        ('"I (really) mean it"', [("speech", "I (really) mean it")]),
        ('"That was *mine*"', [("speech", "That was *mine*")]),
        ("(she (secretly) knows)", [("context", "she (secretly) knows")]),
        ('(he thinks "never")', [("context", 'he thinks "never"')]),
        ("*looks (barely) up*", [("action", "looks (barely) up")]),
        # Quotes inside actions.
        ('*writes "help" on the glass*', [("action", 'writes "help" on the glass')]),
        ('*says "it\'s *mine*" and leaves*', [("action", 'says "it\'s *mine*" and leaves')]),
        (
            '*she says "no"*, and leaves. "Fine."',
            [("action", 'she says "no"'), ("plain", ", and leaves. "), ("speech", "Fine.")],
        ),
        ('*mutters "no*', [("action", 'mutters "no')]),
        ("*mutters “no” twice* “Yes.”", [("action", "mutters “no” twice"), ("speech", "Yes.")]),
        # Plain text around marks.
        (
            'I say "hello" and sit.',
            [("plain", "I say "), ("speech", "hello"), ("plain", " and sit.")],
        ),
        ("**slams the door**", [("action", "slams the door")]),
        ("«Non.» 「はい」", [("speech", "Non."), ("speech", "はい")]),
        # Not marks at all.
        ("It's Mira's, isn't it?", [("plain", "It's Mira's, isn't it?")]),
        ("5 * 3 is not 5 * 4", [("plain", "5 * 3 is not 5 * 4")]),
        ('the 5" pipe', [("plain", 'the 5" pipe')]),
        ("a smile :)", [("plain", "a smile :)")]),
        ('** "" ()', [("plain", '** "" ()')]),
        (r"\*not an action\*", [("plain", "*not an action*")]),
        (r'"She said \"no\" twice"', [("speech", 'She said "no" twice')]),
        ("", []),
        (" \n\n ", []),
    ],
)
def test_marks(text: str, expected: list[tuple[str, str]]) -> None:
    assert split(text) == expected
    assert all(segment.closed for segment in parse(text))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('"I never', [("speech", "I never")]),
        ("*runs to the door", [("action", "runs to the door")]),
        ("(she lies (badly)", [("context", "she lies (badly")]),
        ('*waves "Hi.', [("action", 'waves "Hi.')]),
    ],
)
def test_an_unclosed_mark_runs_to_the_end_of_its_paragraph(
    text: str, expected: list[tuple[str, str]]
) -> None:
    parsed = parse(f"{text}\n\nThen I wait.")
    assert [(s.kind, s.text) for s in parsed[:-1]] == expected
    assert parsed[-1].text == "\n\nThen I wait."
    # The parenthesis that did close is taken as the end, so only the others are flagged.
    assert parsed[0].closed is text.endswith(")")


def test_a_single_line_break_does_not_end_a_mark() -> None:
    assert split('"One.\nTwo."') == [("speech", "One.\nTwo.")]


@given(st.text(alphabet='ab5 *"“”()\\\n.', max_size=60) | st.text(max_size=60))
def test_nothing_that_was_written_is_ever_lost(text: str) -> None:
    segments = parse(text)
    assert "".join(segment.source for segment in segments) == text
    for one, two in pairwise(segments):
        assert not (one.kind == two.kind == "plain")

"""Finding and repairing places where a reply speaks or decides for the player."""

import pytest

from engine.story.file import Move, Repair
from engine.turn.check import Findings, Taken, lines_for_the_player, repair

MOVE = 'I nod. "I\u2019ll carry it," I say.'


def fix(reply: str, *found: Taken, move_text: str = MOVE) -> tuple[str, list[Repair]]:
    move = Move(1, 1, move_text, "running", "", None)
    return repair(reply, Findings(problems=list(found)), move)


@pytest.mark.parametrize(
    ("reply", "found"),
    [
        ('"No," you say, and turn away. She waits.', ['"No," you say, and turn away.']),
        ('You tell her, "It was me."', ['You tell her, "It was me."']),
        ("“Fine,” you finally admit.", ["“Fine,” you finally admit."]),
        ('"I\'ll carry it," you say.', []),  # the player wrote this
        ('"Carry it?" she says. You say nothing.', []),
        ('"You asked for this," she says.', []),
        ('You ask about the fire. "It was cold," he says.', []),
        ('"No." You step back.', []),
        # This once cut a hole in what somebody else said.
        ('"Wait. Before you ask," she says. "The door was locked."', []),
        ('"Before you ask," she says. You say, "It was me."', ['You say, "It was me."']),
    ],
)
def test_code_finds_lines_the_player_never_wrote(reply: str, found: list[str]) -> None:
    assert lines_for_the_player(reply, MOVE) == found


def test_only_the_found_places_change() -> None:
    reply = "She holds it out. You take it and thank her.\n\n“Good,” she says.\n\nIt rains."
    text, repairs = fix(
        reply, Taken(quote="You take it and thank her.", instead="She keeps holding it out.")
    )
    assert text == "She holds it out. She keeps holding it out.\n\n“Good,” she says.\n\nIt rains."
    assert repairs == [Repair("You take it and thank her.", "She keeps holding it out.")]


def test_a_quote_copied_with_other_marks_or_spaces_is_still_found() -> None:
    reply = (
        "Rain falls on the roof for a while.\n\n“It\u2019s fine,”  you say.\n\nShe looks up at you."
    )
    text, _ = fix(reply, Taken(quote='"It\'s fine," you say.'))
    assert text == "Rain falls on the roof for a while.\n\nShe looks up at you."


def test_code_has_the_last_word_on_spoken_lines() -> None:
    reply = 'The hall is quiet and rather cold tonight. "Never," you say. She writes that down.'
    # The model missed it, or suggested another line for the player.
    for found in ([], [Taken(quote='"Never," you say.', instead='"Maybe," you say.')]):
        text, repairs = fix(reply, *found)
        assert text == "The hall is quiet and rather cold tonight. She writes that down."
        assert [one.after for one in repairs] == [""]


@pytest.mark.parametrize(
    "quote",
    [
        '"Ask me your question," she says.',
        "She takes the card back and puts it in front of you again.",
        '"You will pay for it," she tells you, and you hear the bell.',
        "He answers before she can.",
        "When you don't, she crouches down and takes your wrist off the table.",
        "The rain gets heavier.",
    ],
)
def test_other_people_are_never_touched(quote: str) -> None:
    """Models do report these. Cutting them would take away what the scene is made of."""
    reply = f"The hall is quiet, and the lamps are lit for the evening. {quote} The bell rings."
    assert fix(reply, Taken(quote=quote)) == (reply, [])


def test_you_inside_somebody_elses_speech_is_left_alone() -> None:
    """It happened: a model left out the quote marks, and a whole answer was taken out."""
    said = "You said a moment ago that you would rather wait. So tell me who moved him."
    reply = f'She folds her hands on the lectern and looks at you. "{said}" Nobody else speaks.'
    assert fix(reply, Taken(quote=said)) == (reply, [])


def test_you_count_as_acting_after_an_opening_phrase_but_not_as_a_place() -> None:
    before = "The hall is quiet, and the lamps are lit for the evening."
    for taken in ("In that moment you know that you love her.", "After a while you agree to stay."):
        assert fix(f"{before} {taken} The bell rings.", Taken(quote=taken))[1]
    for left in ("In front of you stands a man.", "On the shelf next to you lies a key."):
        assert not fix(f"{before} {left} The bell rings.", Taken(quote=left))[1]


def test_words_for_something_the_player_said_without_any_are_left_to_the_model() -> None:
    reply = 'You set it down as gently as you can. "Sorry," you tell it. It blinks at you.'
    assert fix(reply, move_text="I set it down and apologize to it.") == (reply, [])
    assert fix(reply, move_text="I set it down.")[0].endswith("you can. It blinks at you.")


def test_a_repair_never_repeats_a_sentence_of_the_reply() -> None:
    reply = "You decide to stay the night after all. The bed is short for you. The lamp goes out."
    found = Taken(
        quote="You decide to stay the night after all.", instead="The bed is short for you."
    )
    assert fix(reply, found)[0] == "The bed is short for you. The lamp goes out."


def test_what_the_move_covers_stays() -> None:
    reply = "You nod, slowly, and look at the thing on the counter. She waits for more than that."
    quote = "You nod, slowly, and look at the thing on the counter."
    assert fix(reply, Taken(quote=quote, move_says="I nod.")) == (reply, [])


def test_what_isnt_there_or_would_empty_the_reply_is_left_alone() -> None:
    reply = "You decide to stay, and you sit down by the fire. It rains."
    assert fix(reply, Taken(quote="You leave.")) == (reply, [])
    assert fix(reply, Taken(quote="")) == (reply, [])
    whole = Taken(quote="You decide to stay, and you sit down by the fire.")
    assert fix(reply, whole) == (reply, [])

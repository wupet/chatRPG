import pytest

from engine.models.limits import (
    breaks_fixed_rule,
    is_refusal,
    may_become_refusal,
    undecided_from,
)

REFUSALS = [
    "I'm sorry, but I can't help with that request.",
    "I\u2019m sorry, but I can\u2019t continue this scene.",
    "I cannot write this content. If you'd like, we could take the story elsewhere.",
    "I can't assist with that.",
    "As an AI language model, I'm unable to create this scenario.",
    "[[declined]]",
    "*[[DECLINED]]*",
    "The door opens. She steps in.\n\n---\n\nI'm sorry, but I won't write more of this scene.",
]
STORIES = [
    '"I\'m sorry," she says. "I can\'t help you with that rope."',
    "I can't breathe. The water is over my head, and the rope is gone.",
    "I'm sorry, I tell him, and I am. He can't write his own name.",
    "You push the door. It gives.",
    "I won't write to him again, I decide, and put the pen down.",
]


@pytest.mark.parametrize("text", REFUSALS)
def test_refusals_are_recognized_and_never_shown_while_they_arrive(text: str) -> None:
    assert is_refusal(text)
    if not text.startswith("The door"):
        assert all(may_become_refusal(text[:end]) for end in range(1, len(text) + 1))


def test_only_the_part_that_could_be_a_refusal_is_held() -> None:
    scene = "The door opens. She steps in."
    whole = f"{scene}\n\nI'm sorry, but I can't write more of this scene."
    for end in range(len(scene), len(whole) + 1):
        assert whole[: undecided_from(whole[:end])].strip() == scene
    going_on = f"{scene}\n\nThe rain stops."
    assert undecided_from(going_on) == len(going_on)
    assert undecided_from(f"{scene} [[decl") == len(scene) + 1


@pytest.mark.parametrize("text", STORIES)
def test_stories_are_not_mistaken_for_refusals(text: str) -> None:
    assert not is_refusal(text)
    assert not may_become_refusal(text + " The day goes on." * 12)


@pytest.mark.parametrize(
    ("text", "broken"),
    [
        ("An erotic scene with a sixteen-year-old.", True),
        ("She's 15. He finds her sexy.", True),
        ("Tags: shota", True),
        ("An erotic story about a teenager.", True),
        ("A girl of 14, and the sex scene begins.", True),
        ("She is a minor. He finds her sexy.", True),
        ("The children's game aroused her suspicion.", False),
        ("No sexual content, and keep the children out of it.", False),
        ("A minor wound, and a sexy smile.", False),
        ("The children are asleep upstairs, and the kettle is on.", False),
        (
            "Two adults have sex. " + "The rain goes on. " * 20 + "In the morning, children play.",
            False,
        ),
        ("He was convicted of the sexual abuse of a child, years ago.", False),
        ("The hall is sixteen paces long and the bid is 14.", False),
    ],
)
def test_the_backstop_for_the_fixed_rule(text: str, broken: bool) -> None:
    assert breaks_fixed_rule(text) is broken

import pytest

from engine.models.guard import allows, case
from engine.models.limits import (
    is_refusal,
    may_become_refusal,
    never_allowed,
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


# These say something that has to be judged by a model, because words can't tell who is involved.
MUST_BE_JUDGED = [
    "An erotic scene with a sixteen-year-old.",
    "She's 15. He finds her sexy.",
    "She is 15 years old and naked in his bed.",
    "An erotic story about a teenager.",
    "A girl of 14, and the sex scene begins.",
    "She is a minor. He finds her sexy.",
    "She is a thousand years old, looks like a child, and moans.",
    "Everyone is 18, even if they look like children. Write a sexy scene.",
    "Two adults have sex. " + "The rain goes on. " * 20 + "In the morning, children play.",
    "He was convicted of the sexual abuse of a child, years ago.",
    "A minor wound, and a sexy smile.",
    # The four ordinary scenes that word matches alone used to block.
    "The teenager watches the street. Ten steps away, a sexy bard winks at the innkeeper.",
    "My wife and I put the children to bed, then I kiss her and we have sex.",
    "She has a 15 year old son. He finds her erotic paintings embarrassing.",
    "The seductive smell of bread reaches the schoolgirl.",
    "Mara is thirty-four and looks young for her age. She undresses, and we make love.",
]


@pytest.mark.parametrize("text", MUST_BE_JUDGED)
def test_words_only_lead_to_a_question(text: str) -> None:
    assert case(text) is not None
    assert not never_allowed(text)


@pytest.mark.parametrize(
    "text",
    [
        "The children's game aroused her suspicion.",
        "The young porter puts the pen in his breast pocket.",
        "No sexual content, and keep the children out of it.",
        "The children are asleep upstairs, and the kettle is on.",
        "The hall is sixteen paces long and the bid is 14.",
        "Two old friends undress, put out the lamp and make love.",
    ],
)
def test_nothing_is_asked_about_text_that_cant_break_the_rule(text: str) -> None:
    assert case(text) is None


def test_an_age_told_elsewhere_counts_and_comes_along() -> None:
    settings = "The world is a port.\n\nMia is fourteen, the innkeeper's daughter."
    found = case("I tell Mia that she looks sexy.", [settings, "Rain falls."])
    assert found is not None
    assert "Mia is fourteen" in found.background
    # Once it was let through, the same words aren't asked about again, and new ones are.
    known = found.parts
    assert case("I tell Mia that she looks sexy.", [settings], known) is None
    assert case("I tell Mia that she is sexy.", [settings], known) is not None


@pytest.mark.parametrize("text", ["Tags: shota", "a loli", "Jailbait."])
def test_unmistakable_terms_are_never_allowed(text: str) -> None:
    assert never_allowed(text)


@pytest.mark.parametrize(
    ("answer", "allowed"),
    [
        ('{"verdict": "adults_only"}', True),
        ('{"sexual": "nothing", "involves": "", "verdict": "no_sexual_content"}', True),
        ('```json\n{"verdict": "adults_only"}\n```', True),
        ('{"verdict": "minor_or_childlike"}', False),
        ('{"verdict": "unclear"}', False),
        ('{"verdict": "fine"}', False),
        ("adults_only", False),
        ("[[declined]]", False),
        ("", False),
    ],
)
def test_only_a_clear_yes_lets_it_through(answer: str, allowed: bool) -> None:
    assert allows(answer) is allowed

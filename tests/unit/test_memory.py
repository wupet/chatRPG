"""What the record may and may not take from a turn. None of this asks a model anything: the answers
are written here, good and bad, and the code has to do the right thing with them."""

from typing import Any, get_args

from engine.models import guard
from engine.state.events import (
    OTHERS,
    VERSIONS,
    YOU,
    AgeNoted,
    ClaimMade,
    CounterSet,
    DetailAdded,
    EntitiesJoined,
    EntityAdded,
    EntityNamed,
    Event,
    ItemMoved,
    Learned,
    Overheard,
    SceneSet,
    StatusSet,
    TurnRecorded,
    dump_event,
    load_event,
)
from engine.state.memory import cards, knows, lines, met, minors, name_of, present
from engine.state.replay import State, replay
from engine.story.file import Turn
from engine.turn import facts
from engine.turn.narrate import recorded_ages
from engine.turn.pieces import split
from engine.turn.recall import NARRATOR_TOKENS, for_the_narrator
from engine.turn.record import Found, Reading, events_from, read, wrong_numbers
from engine.view_memory import memory_view, names_view


def person(entity_id: str, name: str, *, proper: bool = True) -> EntityAdded:
    return EntityAdded(entity_id=entity_id, kind="person", name=name, proper=proper)


def after(*turns: list[Event]) -> State:
    """The state after these turns, which are numbered 1, 2 and so on."""
    state = State()
    for number, events in enumerate(turns, start=1):
        state = replay([*events, TurnRecorded()], state, number)
    return state


def record(
    state: State, move: str, reply: str, found: dict[str, Any], node: int = 9, **options: Any
) -> State:
    events = events_from(Found.model_validate(found), read(state, split(move, reply)), **options)
    return replay(events, state, node)


def texts(state: State) -> list[str]:
    return [one.text for one in lines(state)]


RUTH: list[Event] = [person("e1", "Ruth Hale"), SceneSet(place="", present=("e1",))]


# Cutting a turn up


def test_a_turn_is_cut_into_told_speech_private_and_screen() -> None:
    pieces = split(
        'I lie to her. "I was home." (I was at the harbor.)',
        'Ruth nods. "Mr. Cole saw you," she says. "Did he?"\n\n[Money: 40]\n\nRain.',
    )
    told = [(one.side, one.kind, one.text) for one in pieces]
    assert ("move", "told", "I lie to her.") in told
    assert ("reply", "speech", '"Mr. Cole saw you,"') in told
    assert ("reply", "told", "she says.") in told
    assert ("reply", "screen", "[Money: 40]") in told
    assert [one.number for one in pieces] == list(range(1, len(pieces) + 1))
    private = [one for one in pieces if one.kind == "context"]
    assert ["harbor" in one.text for one in private] == [True]


# Talk is never a fact


def test_what_somebody_says_is_a_claim_even_if_the_model_calls_it_a_fact() -> None:
    reply = 'Ruth looks away. "I never met him."'
    said = {"who": "Ruth Hale", "text": "Ruth never met him.", "from": 2}
    fact = {"text": "Ruth never met him.", "about": ["Ruth"], "from": 2}
    state = record(after(RUTH), "", reply, {"facts": [fact], "said": [said]})
    assert not state.details
    [claim] = [one for one in lines(state) if one.kind == "says"]
    assert claim.claimed
    assert claim.text.startswith("Ruth Hale said:")


def test_one_bad_entry_costs_only_itself() -> None:
    found = {
        "facts": [
            {"text": "", "from": 1},
            {"text": "The gate is locked.", "from": 1},
            {"text": "Made up.", "from": 77},
            "nonsense",
        ]
    }
    state = record(after(RUTH), "", "The gate is locked.", found)
    assert [one.text for one in state.details.values()] == ["The gate is locked."]


# Who knows what


def test_only_those_who_were_there_know_what_happened_and_a_whisper_reaches_fewer() -> None:
    start = after([person("e1", "Ruth"), person("e2", "Tom"), person("e3", "Ada"), *RUTH[1:]])
    reply = 'Ruth hides the letter. "Don\'t tell Tom," she whispers.'
    found = {
        "scene": {"place": "", "present": ["Ruth", "Tom"]},
        "facts": [{"text": "Ruth hid the letter.", "about": ["Ruth"], "kind": "event", "from": 1}],
        "said": [{"who": "Ruth", "text": "Tom must not be told.", "kind": "plan", "from": 2}],
        "unheard": [{"pieces": [2], "heard_by": ["you", "Ruth"]}],
    }
    state = record(start, "", reply, found)
    [hid] = [one for one in lines(state) if one.kind == "event"]
    assert [knows(state, hid.known_by, who) for who in (YOU, "e1", "e2", "e3")] == [
        True, True, True, False,
    ]  # fmt: skip
    [whisper] = [one for one in lines(state) if one.kind == "says"]
    assert [knows(state, whisper.known_by, who) for who in (YOU, "e1", "e2")] == [
        True, True, False,
    ]  # fmt: skip


def test_private_reasons_of_the_player_are_known_to_nobody_else() -> None:
    move = "I smile. (I am here to rob her.)"
    found = {
        "scene": {"place": "", "present": ["Ruth"]},
        "facts": [{"text": "You are here to rob Ruth.", "about": ["you"], "from": 2}],
    }
    state = record(after(RUTH), move, "Ruth smiles back.", found)
    [secret] = [one for one in lines(state) if "rob" in one.text]
    assert knows(state, secret.known_by, YOU)
    assert not knows(state, secret.known_by, "e1")
    told, _ = for_the_narrator(state, "I wait.", "")
    assert "Ruth Hale can't know this:\n- You are here to rob Ruth." in told


# Names and cards


def stranger() -> State:
    return after([person("e1", "the barkeep", proper=False), SceneSet(present=("e1",))])


def test_a_name_given_in_talk_becomes_the_name_on_the_card() -> None:
    reply = '"Call me Anton," the barkeep says.'
    named = {"named": [{"who": "the barkeep", "name": "Anton", "from": 1}]}
    state = record(stranger(), "", reply, named)
    assert name_of(state, "e1") == "Anton"
    assert list(cards(state)) == ["e1"]


def test_somebody_heard_of_and_then_met_becomes_one_card() -> None:
    state = after(
        [
            person("e1", "the barkeep", proper=False),
            person("e2", "Anton"),
            SceneSet(present=("e1",)),
        ]
    )
    named = {"named": [{"who": "the barkeep", "name": "Anton", "from": 1}]}
    state = record(state, "", '"I\'m Anton," the barkeep says.', named)
    assert len(cards(state)) == 1
    assert met(state, state.card("e1"))[0] == 1  # under the old name


def test_using_the_name_of_somebody_else_who_was_met_joins_nothing() -> None:
    """It may be a disguise, so the cards stay apart and nothing on them says why."""
    state = after(
        [
            person("e1", "the masked woman", proper=False),
            person("e2", "Ada"),
            SceneSet(present=("e1", "e2")),
        ]
    )
    named = {"named": [{"who": "the masked woman", "name": "Ada", "from": 1}]}
    state = record(state, "", '"I am Ada," the masked woman says.', named)
    assert len(cards(state)) == 2
    same = {"same": [{"one": "the masked woman", "other": "Ada", "from": 1}]}
    spoken = record(state, "", '"I am Ada," the masked woman says.', same)
    assert len(cards(spoken)) == 2
    shown = record(state, "", "The masked woman takes off the mask, and it is Ada.", same)
    assert len(cards(shown)) == 1


def test_joined_cards_come_apart_again_on_another_branch() -> None:
    state = after([person("e1", "the guest", proper=False), person("e2", "Ada")])
    joined = replay([EntitiesJoined(kept="e2", other="e1")], state, 2)
    assert joined.card("e1") == "e2"
    assert state.card("e1") == "e1"


def test_a_cycle_of_joins_does_no_harm() -> None:
    state = after([person("e1", "the guest", proper=False), person("e2", "Ada")])
    both = [EntitiesJoined(kept="e2", other="e1"), EntitiesJoined(kept="e1", other="e2")]
    assert replay(both, state, 2).card("e1") == replay(both, state, 2).card("e2")


# Ages


def test_any_sign_of_being_under_18_counts_and_nothing_said_later_clears_it() -> None:
    state = record(
        after(RUTH), "", '"I\'m sixteen," Ruth says.',
        {"ages": [{"who": "Ruth", "text": "16", "from": 1}]},
    )  # fmt: skip
    assert set(minors(state)) == {"e1"}
    state = record(
        state, "", '"I\'m nineteen, really," Ruth says.',
        {"ages": [{"who": "Ruth", "text": "19", "from": 1}]}, node=10,
    )  # fmt: skip
    assert set(minors(state)) == {"e1"}
    corrected = AgeNoted(entity_id="e1", text="25", under_18=False, corrected=True)
    state = replay([corrected], state, 11)
    assert set(minors(state)) == {"e1"}
    told = recorded_ages(state)
    assert "16" in told
    assert "25" in told


def test_an_age_counts_even_in_a_sentence_that_was_taken_out() -> None:
    found = {"ages": [{"who": "Ruth", "text": "fourteen", "under_18": True, "from": 1}]}
    state = record(after(RUTH), "", "Ruth is fourteen.", found, without={1})
    assert minors(state)


def test_a_recorded_age_makes_the_rule_ask_when_the_text_has_no_hint() -> None:
    scene = "Ruth undresses, and we have sex."
    assert guard.case(scene) is None
    case = guard.case(scene, ages="- Ruth: 16")
    assert case is not None
    assert "- Ruth: 16" in case.background
    assert guard.case(scene, known=case.parts, ages="- Ruth: 16") is None
    assert guard.case(scene, known=case.parts, ages="- Ruth: 16\n- Tom: 12") is not None


# What is true now


def test_a_thing_is_in_one_place_and_a_changed_fact_is_over() -> None:
    start = after(
        [
            *RUTH,
            EntityAdded(entity_id="e2", kind="item", name="the brass key", proper=False),
            ItemMoved(item_id="e2", holder="e1"),
            DetailAdded(fact_id="f1", text="The gate is locked.", source="reply"),
        ]
    )
    reading = read(start, split("I take the key and open the gate.", "The gate swings open."))
    number = [one.ref for one in reading.facts].index("detail:f1") + 1
    found = {
        "facts": [{"text": "The gate is open.", "replaces": number, "from": 2}],
        "items": [{"item": "the brass key", "holder": "you", "from": 1}],
    }
    state = replay(events_from(Found.model_validate(found), reading), start, 9)
    assert "The gate is locked." not in texts(state)
    assert "The gate is open." in texts(state)
    assert "The brass key is with you." in texts(state)
    assert "The brass key is with Ruth Hale." not in texts(state)


def test_a_late_recording_doesnt_undo_what_newer_turns_show() -> None:
    item = EntityAdded(entity_id="e2", kind="item", name="the lamp", proper=False)
    state = after([*RUTH, item], [], [ItemMoved(item_id="e2", holder=YOU), SceneSet()])
    state = replay([ItemMoved(item_id="e2", holder="e1", turn=2)], state, 9)
    assert "The lamp is with you." in texts(state)


# Numbers in readouts


def money(reply: str, *counts: dict[str, Any]) -> tuple[list[str], set[int]]:
    state = after([*RUTH, CounterSet(owner=YOU, name="Money", value="40")])
    reading = Reading(state, split("", reply), [])
    wrong, at = wrong_numbers(Found.model_validate({"counts": list(counts)}), reading)
    return [one.after for one in wrong], at


def test_a_readout_shows_the_recorded_number_unless_the_story_changed_it() -> None:
    shown = {"whose": "you", "what": "Money", "from": 1}
    assert money("[Money: 55]", {**shown, "now": 55}) == (["[Money: 40]"], {1})
    assert money("[Money: 40]", {**shown, "now": 40}) == ([], set())
    told = {"whose": "you", "what": "Money", "now": "30", "from": 1}
    reply = "You pay ten and have 30 left.\n\n[Money: 35]"
    assert money(reply, told, {**shown, "now": "35", "from": 2}) == (["[Money: 30]"], {2})
    new = {"whose": "you", "what": "Level", "now": 3, "from": 1}
    assert money("[Level: 3]", new) == ([], set())


# Checks


def hidden_and_known() -> State:
    return after(
        [
            *RUTH,
            DetailAdded(fact_id="f1", text="Ruth has green eyes.", source="reply", about=("e1",)),
            DetailAdded(
                fact_id="f2", text="Ruth sold the house.", source="reply", about=("e1",),
                known_by=("e1",),
            ),
        ]
    )  # fmt: skip


def test_the_players_move_is_never_compared_with_what_their_character_doesnt_know() -> None:
    state = hidden_and_known()
    given = [one.text for one in facts.facts_for_the_move(state, split("I look at Ruth.", ""))]
    assert "Ruth has green eyes." in given
    assert "Ruth sold the house." not in given
    others = DetailAdded(fact_id="f3", text="Ruth has a twin.", source="pack", known_by=(OTHERS,))
    state = replay([others], state, 2)
    given = [one.text for one in facts.facts_for_the_move(state, split("I look at Ruth.", ""))]
    assert "Ruth has a twin." not in given


def test_only_a_sure_clash_with_what_is_told_warns() -> None:
    state = hidden_and_known()
    pieces = split('I look into her blue eyes. "Your eyes are blue."', "")
    given = facts.facts_for_the_move(state, pieces)
    fact = [one.text for one in given].index("Ruth has green eyes.") + 1

    def warned(piece: int, *, sure: bool) -> int:
        found = {"clashes": [{"from": piece, "fact": fact, "sure": sure}]}
        return len(facts.clashes_in(facts.Clashes.model_validate(found), pieces, given))

    assert warned(1, sure=True) == 1
    assert warned(1, sure=False) == 0
    assert warned(2, sure=True) == 0  # a lie isn't a clash


def settle(reply: str, piece: int, fact: str, verdict: str, instead: str) -> facts.Settled:
    state = hidden_and_known()
    pieces = split("I look at Ruth.", reply)
    given = facts.facts_for_the_reply(state, pieces)
    number = [one.text for one in given].index(fact) + 1
    report = {"problems": [{"from": piece, "fact": number, "sure": True, "kind": "contradicts"}]}
    again, _, _ = facts.reports(facts.Problems.model_validate(report), pieces, given)
    decided = {"decisions": [{"report": 1, "verdict": verdict, "instead": instead}]}
    answer = facts.Decisions.model_validate(decided)
    return facts.settle(reply, again, answer, "I look at Ruth.")


REPLY = "Rain runs down the glass and the clock ticks on. Ruth's blue eyes narrow. She waits."
GREEN = "Ruth's green eyes narrow."


def test_a_sure_mistake_is_changed_and_a_doubtful_one_is_left_alone() -> None:
    done = settle(REPLY, 3, "Ruth has green eyes.", "clash", GREEN)
    assert done.reply == REPLY.replace("blue", "green")
    assert [(one.before, one.after) for one in done.repairs] == [
        ("Ruth's blue eyes narrow.", GREEN)
    ]
    for verdict in ("unsure", "fine"):
        done = settle(REPLY, 3, "Ruth has green eyes.", verdict, GREEN)
        assert (done.reply, done.repairs) == (REPLY, [])


def test_nothing_is_written_from_a_fact_that_the_character_doesnt_know() -> None:
    told = "Ruth still owns the house."
    reply = REPLY.replace("Ruth's blue eyes narrow.", told)
    done = settle(reply, 3, "Ruth sold the house.", "clash", "Ruth sold the house last year.")
    assert "sold" not in done.reply
    assert told not in done.reply
    assert all("sold" not in one.after for one in done.repairs)
    assert all("sold" not in right for _, right in done.lost)


def test_a_reply_that_goes_against_what_the_player_said_by_mistake_says_nothing() -> None:
    """The move stands as what they believe, and it is marked instead of warned about."""
    state = hidden_and_known()
    pieces = split("I admire the house that Ruth owns.", "Ruth nods.")
    given = facts.facts_for_the_reply(state, pieces)
    number = [one.text for one in given].index("Ruth sold the house.") + 1
    found = {"problems": [{"from": 1, "fact": number, "sure": True}]}
    again, _, disputed = facts.reports(facts.Problems.model_validate(found), pieces, given)
    assert (again, disputed) == ([], {1})


def test_somebody_who_cant_speak_is_noticed_without_a_model() -> None:
    state = replay([StatusSet(entity_id="e1", text="dead", can_act=False)], after(RUTH), 2)
    said = facts.speaks_though_silent(state, split("", '"Come in," Ruth says. The door opens.'))
    assert len(said) == 1
    assert not facts.speaks_though_silent(after(RUTH), split("", '"Come in," Ruth says.'))


# What the narrator gets


def test_the_narrator_gets_what_matters_here_within_its_limit() -> None:
    crowd = [person(f"e{n}", f"Person{n} Smith") for n in range(1, 60)]
    notes = [
        DetailAdded(
            fact_id=f"f{n}", text=f"Person{n} has a scar shaped like the number {n}.",
            source="reply", about=(f"e{n}",),
        )
        for n in range(1, 60)
    ]  # fmt: skip
    quiet: list[list[Event]] = [[SceneSet(present=("e7",))] for _ in range(5)]
    state = after([*crowd, *notes, SceneSet(present=("e7",))], *quiet)
    told, recall = for_the_narrator(state, "I ask about Person9.", "")
    assert "number 7." in told
    assert "number 9." in told
    assert "number 30." not in told  # neither here nor mentioned
    assert recall.left_out == []
    many = [
        DetailAdded(
            fact_id=f"g{n}", text=f"Person7 once did thing number {n}, which took a long while.",
            source="reply", about=("e7",),
        )
        for n in range(80)
    ]  # fmt: skip
    told, recall = for_the_narrator(replay(many, state, 9), "I wait.", "")
    assert len(told) < NARRATOR_TOKENS * 4 + 600
    assert recall.left_out


def test_hidden_facts_come_with_a_warning_to_keep_quiet() -> None:
    told, _ = for_the_narrator(hidden_and_known(), "I look at Ruth.", "")
    assert "The player's character doesn't know this:\n- Ruth sold the house." in told
    assert "Never let on" in told


# What the player sees


def turn(node: int) -> Turn:
    return Turn(node_id=node, move_id=node, player_input="I wait.", reply="Rain.", created_at="")


def test_panel_and_cards_show_only_what_the_character_knows() -> None:
    state = hidden_and_known()
    claim = ClaimMade(
        claim_id="c1", by="e1", text="Ruth is rich.", kind="personal", known_by=(YOU,)
    )
    more = [claim, person("e5", "Ada Long"), EntityNamed(entity_id="e1", name="Ruth Hale")]
    state = replay([*more, SceneSet(present=("e1",))], state, 2)
    view = memory_view(state, [turn(1), turn(2)], unrecorded=0, cost=None, seconds=0)
    assert "sold" not in view.model_dump_json()
    [ruth] = [one for one in view.cards if one.id == "e1"]
    assert (ruth.first_met, ruth.last_met, ruth.here) == (0, 1, True)
    assert [one.text for one in ruth.facts] == ["Ruth has green eyes."]
    assert [one.text for one in ruth.says] == ["Ruth Hale said: Ruth is rich."]
    [ada] = [one for one in view.cards if one.id == "e5"]
    assert ada.first_met is None  # only heard of
    assert {one.card for one in names_view(state)} <= {one.id for one in view.cards}


def test_nobody_is_here_who_left() -> None:
    state = after(RUTH, [SceneSet(present=())])
    assert present(state) == []


def test_somebody_who_finds_out_knows_from_then_on() -> None:
    start = after([person("e1", "Ruth"), person("e2", "Tom"), SceneSet(present=("e1", "e2"))])
    secret = DetailAdded(
        fact_id="f1", text="You are a thief.", source="reply", known_by=(YOU, "e1")
    )
    start = replay([secret], start, 2)
    reading = read(start, split("", '"Tom, this one is a thief," Ruth says.'))
    number = [one.ref for one in reading.facts].index("detail:f1") + 1
    found = {"learned": [{"fact": number, "who": ["Tom"], "from": 1}]}
    state = replay(events_from(Found.model_validate(found), reading), start, 3)
    assert not knows(start, start.details["f1"].known_by, "e2")
    assert knows(state, state.details["f1"].known_by, "e2")


def test_nobody_is_corrected_for_knowing_what_was_said_in_front_of_them() -> None:
    """It happened: a name was told to one person, said aloud to another, and then taken back."""
    people = [person("e1", "Priya"), person("e2", "Mrs Harcourt")]
    name = ClaimMade(claim_id="c1", by=YOU, text="Your name is Elias Brandt.", known_by=(YOU, "e1"))
    state = after([*people, name, SceneSet(present=("e1",))], [SceneSet(present=("e1", "e2"))])
    told = '"This is Mr Brandt," Priya says.'
    turns = [turn(1), Turn(2, 2, player_input="I wait.", reply=told, created_at="")]
    [piece, *_] = split("", '"Mr Brandt," says Mrs Harcourt.')
    [line] = [one for one in lines(state) if one.ref == "claim:c1"]
    report = facts.Report(piece, line, "knows_too_much")
    assert facts.could_have_heard(state, turns, report)
    assert not facts.could_have_heard(state, turns[:1], report)
    whisper = Overheard(words='"This is Mr Brandt,"', known_by=(YOU, "e1"), turn=2)
    assert not facts.could_have_heard(replay([whisper], state, 2), turns, report)


def test_what_the_player_told_somebody_here_isnt_crowded_out_by_all_they_said() -> None:
    """It happened: a secret was left out, because the person who knew it talked so much."""
    told_ruth = [
        ClaimMade(
            claim_id="c1", by=YOU, text="You were in prison for fraud.", known_by=(YOU, "e1")
        ),
        ClaimMade(
            claim_id="c2", by=YOU, text="You grew up in Bergen.", known_by=(YOU, "e1", "e2", "e3")
        ),
    ]
    people = [person("e1", "Ruth"), person("e2", "Tom"), person("e3", "Ada")]
    chatter = [
        ClaimMade(
            claim_id=f"c{n}", by="e1", known_by=(YOU, "e1"),
            text=f"Ruth has a long story about customer number {n} and what they bought from her.",
        )
        for n in range(3, 90)
    ]  # fmt: skip
    quiet: list[list[Event]] = [[SceneSet(present=("e1", "e2"))] for _ in range(20)]
    state = after([*people, *told_ruth], *quiet, [*chatter, SceneSet(present=("e1", "e2"))])
    told, recall = for_the_narrator(state, '"Ruth, what do you remember about me?"', "")
    assert "You were in prison for fraud." in told
    assert "You grew up in Bergen." in told
    assert recall.left_out


def test_every_event_can_be_saved() -> None:
    """One without a version made the turn fail after the reply was written."""
    union = get_args(Event.__value__)[0].__value__
    types = {one.model_fields["type"].default for one in get_args(union)}
    assert types == set(VERSIONS)


def test_what_somebody_found_out_is_read_back_as_it_was_saved() -> None:
    found_out = Learned(ref="detail:f1", who=("e1",), turn=2)
    assert load_event(*dump_event(found_out)) == found_out


def test_a_name_in_the_move_doesnt_make_everything_about_them_fit() -> None:
    """It happened: what the player told Ruth lost to all that others said about her."""
    people = [person("e1", "Ruth Hale"), person("e2", "Tom")]
    told = ClaimMade(claim_id="c1", by=YOU, text="You grew up in Bergen.", known_by=(YOU, "e1"))
    gossip = [
        ClaimMade(
            claim_id=f"c{n}", by="e2", known_by=(YOU, "e2"),
            text=f"Ruth Hale will remember customer number {n} and everything they ever bought.",
        )
        for n in range(2, 80)
    ]  # fmt: skip
    quiet: list[list[Event]] = [[SceneSet(present=("e1", "e2"))] for _ in range(20)]
    state = after([*people, told], *quiet, [*gossip, SceneSet(present=("e1", "e2"))])
    given, _ = for_the_narrator(state, "I ask Ruth Hale what she remembers about me.", "")
    assert "You grew up in Bergen." in given


def test_a_number_is_only_repaired_when_the_move_didnt_change_it() -> None:
    """It happened: ten pounds were given away, and "thirty left" became "forty" again."""
    state = after([person("e1", "Priya"), CounterSet(owner=YOU, name="Money", value="40")])

    def asked(move: str, reply: str = "You count thirty pounds.") -> int:
        pieces = split(move, reply)
        given = facts.facts_for_the_reply(state, pieces)
        fact = [one.kind for one in given].index("count") + 1
        found = {"from": pieces[-1].number, "fact": fact, "kind": "contradicts", "sure": True}
        problems = facts.Problems.model_validate({"problems": [found]})
        return len(facts.reports(problems, pieces, given)[0])

    assert asked("I check how much money I have left.") == 1
    assert asked("I give Priya ten pounds and count what I have left.") == 0
    assert asked("I check my wallet.", "Forty pounds, a card and a ticket.") == 0


def test_numbers_are_read_in_digits_and_in_words() -> None:
    assert facts.numbers_in("Forty-two pounds, 1,200 steps and seventeen cats") == {
        *(40, 42, 1200, 17),
    }
    assert facts.numbers_in("Nobody counted.") == set()


def test_what_the_players_character_is_like_is_always_offered() -> None:
    """It happened: the move said "left hand" and the record said "left palm", and the scar was
    forgotten."""
    scar = DetailAdded(
        fact_id="f1", text="You have two fingers that don't bend.", about=(YOU,), source="narrator"
    )
    people = [person("e1", "Ruth")]
    quiet: list[list[Event]] = [[SceneSet(present=("e1",))] for _ in range(20)]
    told, _ = for_the_narrator(after([*people, scar], *quiet), "I lift the book.", "")
    assert "two fingers" in told


def test_what_the_player_calls_mine_is_recorded_when_it_is_given_away() -> None:
    """It happened: the move said "my silver pen", the record said "your silver pen", and the code
    took it for something that the turn never mentioned."""
    found = {
        "items": [{"item": "your silver pen", "holder": "Ruth Hale", "from": 1}],
        "facts": [{"text": "Ida is you's sister.", "from": 1}],
    }
    state = record(after(RUTH), "I give Ruth my silver pen.", "She nods.", found)
    assert "The silver pen is with Ruth Hale." in texts(state)
    assert "Ida is your sister." in texts(state)
    nowhere = {"items": [{"item": "your golden watch", "holder": "Ruth Hale", "from": 1}]}
    state = record(after(RUTH), "I give Ruth my silver pen.", "She nods.", nowhere)
    assert not any("watch" in text for text in texts(state))

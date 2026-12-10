import random

import pytest

from engine import load_bank, session_for
from engine.learning import (MASTERY_NEED, MASTERY_WINDOW, MAX_ROUNDS, TIER3_MAX, LearningSession,
                             shuffle_choices, tier3_hopeless, tier3_passed)
from engine.simulate import SimulatedStudent, run


@pytest.fixture(scope="module")
def bank():
    return load_bank()


def diagnose_then_plan(bank, target_id, gaps):
    session = session_for(bank, bank.targets[target_id], max_questions=10)
    result = run(bank, session, SimulatedStudent(bank, gaps))
    found = [n for n, s in session.status.items() if s == "gap"]
    roots = [g.node for g in result.gaps]
    return LearningSession(bank, found, roots, [r.item_id for r in result.records], seed=1), roots


def wrong(item):
    return next(k for k in item["choices"] if k != item["answer"])


def answer(learning, right):
    item = learning.question()
    assert learning.question() is item          # stable across Streamlit reruns
    return learning.answer(item, item["answer"] if right else wrong(item))


# ── mastery rule ────────────────────────────────────────────────────

def test_tier3_rule_needs_four_of_the_last_five():
    assert not tier3_passed([True] * 4)                       # fewer than 5 answered
    assert tier3_passed([True, True, False, True, True])
    assert not tier3_passed([True, False, True, False, True])
    assert tier3_passed([False, False, True, True, True, True, True])   # window slides
    assert (MASTERY_WINDOW, MASTERY_NEED) == (5, 4)


def test_tier3_gives_up_only_when_passing_is_impossible():
    assert not tier3_hopeless([False, False])                 # 5 right in a row still fit in 8
    assert tier3_hopeless([False] * 5)                        # 4 of the last 5 by item 8? no
    assert not tier3_hopeless([False] * 4)
    assert len([False] * 4 + [True] * 4) == TIER3_MAX and tier3_passed([False] * 4 + [True] * 4)


# ── flow ────────────────────────────────────────────────────────────

def test_root_is_taught_first_and_upper_gaps_are_rechecked(bank):
    learning, roots = diagnose_then_plan(bank, "NYCU-103-2.6-S1", {"P01b": "C"})
    assert roots == ["P01b"]
    assert learning.current() == "P01b" and learning.mode() == "teach"
    assert learning.lesson()["node"] == "P01b"

    fixed = SimulatedStudent(bank, {})  # after the lesson the student knows everything
    while not learning.finished():
        item = learning.question()
        learning.answer(item, fixed.choose(item))
    assert learning.learned == ["P01b"]
    assert learning.skipped and not learning.needs_practice  # upper gaps passed the re-check
    assert learning.rounds == [{"node": "P01b", "round": 1, "decision": "A", "tier3_right": 5,
                                "tier3_total": 5, "why_right": True}]


def test_all_right_takes_one_item_per_tier_then_five_then_why(bank):
    learning = LearningSession(bank, ["L03"], ["L03"], seed=2)
    stages = []
    while not learning.finished():
        stages.append(learning.stage())
        answer(learning, True)
    assert stages == ["tier1", "tier2"] + ["tier3"] * 5 + ["why"]
    assert learning.learned == ["L03"]


def test_wrong_tier1_answer_switches_to_the_alternative_explanation(bank):
    learning = LearningSession(bank, ["L07"], ["L07"], seed=3)
    assert not learning.use_alt()
    answer(learning, False)
    assert learning.stage() == "tier1" and learning.use_alt()
    answer(learning, False)                    # second miss: move on to tier 2 anyway
    assert learning.stage() == "tier2"


def run_round(learning, tier3, why):
    """Answer one round: tiers 1–2 right, the given tier-3 pattern, then the why question."""
    while learning.stage() in ("tier1", "tier2"):
        answer(learning, True)
    for right in tier3:
        assert learning.stage() == "tier3"
        answer(learning, right)
    assert learning.stage() == "why"
    answer(learning, why)
    return learning.last_decision


def test_decision_B_gives_more_application_practice(bank):
    learning = LearningSession(bank, ["L11"], ["L11"], seed=4)
    d = run_round(learning, [False] * 5, why=True)
    assert d["decision"] == "B" and d["tier3_total"] == 5
    assert learning.current() == "L11" and learning.stage() == "tier2" and not learning.use_alt()
    d = run_round(learning, [True] * 5, why=True)
    assert d == {"node": "L11", "round": 2, "decision": "A", "tier3_right": 5, "tier3_total": 5,
                 "why_right": True}
    assert learning.learned == ["L11"]


def test_decision_C_reteaches_with_the_alternative_explanation(bank):
    learning = LearningSession(bank, ["P02b"], ["P02b"], seed=5)
    d = run_round(learning, [True] * 5, why=False)       # can compute, cannot say why
    assert d["decision"] == "C"
    assert learning.stage() == "tier1" and learning.mode() == "teach" and learning.use_alt()


def test_after_max_rounds_the_node_needs_practice(bank):
    learning = LearningSession(bank, ["P02b", "L03"], ["P02b"], seed=6)
    for _ in range(MAX_ROUNDS):
        run_round(learning, [False] * 5, why=False)
    assert learning.needs_practice == ["P02b"]
    assert learning.current() == "L03"                    # moved on
    assert [r["decision"] for r in learning.rounds] == ["C"] * MAX_ROUNDS


def test_skip_moves_on(bank):
    learning = LearningSession(bank, ["P02b", "L03"], ["P02b"], seed=7)
    learning.skip()
    assert learning.needs_practice == ["P02b"] and learning.current() == "L03"


def test_generated_items_do_not_repeat_within_a_session(bank):
    learning = LearningSession(bank, ["L07"], ["L07"], seed=8)
    seen = []
    while not learning.finished() and len(seen) < 12:
        item = learning.question()
        seen.append(item["statement"])
        learning.answer(item, item["answer"] if len(seen) % 3 else wrong(item))
    assert len(seen) == len(set(seen))


# ── why items ───────────────────────────────────────────────────────

def test_every_node_has_a_why_item(bank):
    assert set(bank.why) == set(bank.nodes)


def test_shuffle_keeps_the_right_answer(bank):
    rng = random.Random(0)
    item = bank.why["L03"][0]
    letters = set()
    for _ in range(20):
        s = shuffle_choices(item, rng)
        assert s["choices"][s["answer"]] == item["choices"][item["answer"]]
        assert {s["choices"][k] for k in s["distractors"]} == {
            item["choices"][k] for k in item["distractors"]}
        letters.add(s["answer"])
    assert len(letters) > 1                                # the answer is not always (A)


def test_every_node_has_a_lesson(bank):
    assert set(bank.lessons) == set(bank.nodes)


def test_dont_know_counts_as_wrong(bank):
    from engine.choices import DONT_KNOW
    learning = LearningSession(bank, ["L07"], ["L07"], seed=3)
    assert learning.answer(learning.question(), DONT_KNOW) is False
    assert learning.stage() == "tier1" and learning.use_alt()

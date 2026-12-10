import pytest

from engine import explain_result, load_bank, session_for
from engine.diagnosis import MAX_QUESTIONS
from engine.simulate import SimulatedStudent, run


@pytest.fixture(scope="module")
def bank():
    return load_bank()


def diagnose(bank, target_id, gaps, step=None, wrong=None):
    session = session_for(bank, bank.targets[target_id], step, wrong, seed=0)
    return run(bank, session, SimulatedStudent(bank, gaps))


def test_traces_sqrt_x_squared_back_to_absolute_value(bank):
    # √(3x²+1)/(3x−5) asymptotes; stuck at the x → −∞ step (skills L12, P03b).
    result = diagnose(bank, "NYCU-103-2.6-S1", {"P01b": "C"}, step=2)
    assert [g.node for g in result.gaps] == ["P01b"]  # L12 and P03b failures are explained by it
    assert result.gaps[0].kind == "C"
    assert result.gaps[0].path[0] in ("L12", "P03b")
    assert len(result.records) <= MAX_QUESTIONS


def test_wrong_choice_starts_from_its_likely_gap(bank):
    # Picking B (2 asymptotes) points at P03b; a student who lacks P03b itself.
    result = diagnose(bank, "NYCU-103-2.6-S1", {"P03b": "C"}, wrong=0)
    assert result.records[0].node == "P03b"
    assert [g.node for g in result.gaps] == ["P03b"]


def test_type_b_gap_when_concept_is_known(bank):
    result = diagnose(bank, "NTU-108-1A-1a", {"L07": "B"}, step=1)
    assert result.gaps[0].node == "L07"
    assert result.gaps[0].kind == "B"


def test_student_without_gaps_gets_no_diagnosis(bank):
    result = diagnose(bank, "NYCU-114-S1", {}, step=3)
    assert result.gaps == []
    headline, _ = explain_result(bank, result)
    assert "沒問題" in headline


def test_explanation_names_root_and_path(bank):
    result = diagnose(bank, "NYCU-103-2.6-S1", {"P01b": "C"}, step=2)
    headline, lines = explain_result(bank, result)
    assert "絕對值" in headline
    assert any("追查路徑" in line for line in lines)


def test_every_target_and_step_runs_within_budget(bank):
    student_gaps = [{}, {"P01b": "C"}, {"L02": "C"}, {"P08b": "B"}]
    for target in bank.targets.values():
        for step in range(len(target["steps"])):
            for gaps in student_gaps:
                result = diagnose(bank, target["id"], gaps, step=step)
                assert len(result.records) <= MAX_QUESTIONS
                if not gaps:
                    assert result.gaps == []


def test_nodes_mastered_earlier_are_not_checked_again(bank):
    target = bank.targets["NYCU-103-2.6-S1"]
    first = session_for(bank, target, max_questions=10)
    run(bank, first, SimulatedStudent(bank, {"P01b": "C"}))
    asked = {r.node for r in first.records}
    assert "P01b" in asked
    again = session_for(bank, target, max_questions=10, known={"P01b"})
    run(bank, again, SimulatedStudent(bank, {}))
    assert "P01b" not in {r.node for r in again.records}
    assert "P01b" in again.implied_ok


def test_every_node_has_one_concept_and_two_application_probes(bank):
    """The check asks 應用 items to find gaps and one 概念 item to tell B from C (doc/開發文件.md §5)."""
    from collections import Counter
    count = Counter((item["node"], item["kind"]) for item in bank.probes.values())
    for node in bank.nodes:
        assert count[(node, "概念")] >= 1 and count[(node, "應用")] >= 2, node


def test_every_application_probe_has_a_wrong_option_of_its_own(bank):
    """A gap that no option points to must still reach the prerequisites: a wrong option without
    points_to (or with no distractors entry) makes the engine open them all."""
    for item in bank.probes.values():
        if item["kind"] != "應用":
            continue
        distractors = item.get("distractors") or {}
        wrong = [k for k in item["choices"] if k != item["answer"]]
        assert any(not distractors.get(k, {}).get("points_to") for k in wrong), item["id"]


def test_options_are_shuffled_and_stay_put_until_answered(bank):
    # most probe items have the right answer at A in the data file
    target = bank.targets["NYCU-103-2.6-S1"]
    answers = []
    for seed in range(12):
        session = session_for(bank, target, step_index=2, seed=seed)
        item = session.next_question()
        assert session.next_question() is item           # a rerun shows the same order
        data = bank.probes[item["id"]]
        assert item["choices"][item["answer"]] == data["choices"][data["answer"]]
        assert item["original"][item["answer"]] == data["answer"]
        answers.append(item["answer"])
    assert len(set(answers)) > 1


def test_dont_know_counts_as_wrong_and_checks_the_prerequisites(bank):
    from engine.choices import DONT_KNOW
    session = session_for(bank, bank.targets["NYCU-103-2.6-S1"], 2, seed=0)
    item = session.next_question()
    session.answer(DONT_KNOW)
    record = session.records[-1]
    assert not record.correct and record.points_to is None
    assert session.status[item["node"]] == "gap"
    nxt = session.next_question()                      # goes on to a prerequisite
    assert nxt is not None and nxt["node"] in bank.nodes[item["node"]]["prereqs"]

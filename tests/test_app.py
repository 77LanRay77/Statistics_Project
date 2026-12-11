"""Click through app.py headlessly with Streamlit's AppTest."""
import re
from pathlib import Path

import pytest

from engine import load_bank
from engine.learning_map import node_states, required_nodes, unchecked_skills
from tests.conftest import pick_group

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def assert_no_raw_latex(at):
    """Every rendered text: no LaTeX command outside $…$, and radio labels carry no LaTeX."""
    for m in at.markdown:
        outside = re.sub(r"\$[^$]*\$", "", m.value)
        assert "\\" not in outside, m.value
    for r in at.radio:
        for option in r.options:
            assert "\\" not in option and "^" not in option, option


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception
    assert_no_raw_latex(at)


def answer_until_stage_changes(at, stage, choice="A", limit=60):
    """Submit answers until the stage changes. choice "right" answers the learning question
    correctly (otherwise every node would take two full practice rounds)."""
    for _ in range(limit):
        if at.session_state.stage != stage:
            return
        pick = at.session_state.learning.question()["answer"] if choice == "right" else choice
        at.radio[0].set_value(pick).run()
        click(at, "送出")
    raise AssertionError(f"stuck in stage {stage}")


@pytest.mark.parametrize("target_index", [0, 1, 5, 20, 40])
def test_full_flow_from_map_to_solution(target_index):
    at = pick_group(AppTest.from_file(APP, default_timeout=30).run())
    assert not at.exception
    target_id = list(load_bank().targets)[target_index]
    at.selectbox(key="target_pick").set_value(target_id).run()
    assert at.selectbox(key="target_pick").value == target_id

    click(at, "看看這題需要哪些能力")
    assert at.session_state.stage == "map"

    click(at, "開始檢查")
    answer_until_stage_changes(at, "check")       # always (A): some right, some wrong
    assert at.session_state.stage == "plan"

    if any(b.label == "開始學習" for b in at.button):
        click(at, "開始學習")
        answer_until_stage_changes(at, "learn", choice="right")
        assert at.session_state.learning.learned       # mastered through tiers 1–3 and the why item
    else:
        click(at, "直接看這題的解法")
    assert at.session_state.stage == "solve"

    for _ in range(10):
        if not any(b.label == "看下一步" for b in at.button):
            break
        click(at, "看下一步")
    assert any("答案" in m.value for m in at.markdown)


def start_learning(target_id):
    """Run the check answering (A) everywhere; return the app at the learning stage, or None."""
    at = pick_group(AppTest.from_file(APP, default_timeout=30).run())
    at.selectbox(key="target_pick").set_value(target_id).run()
    click(at, "看看這題需要哪些能力")
    click(at, "開始檢查")
    answer_until_stage_changes(at, "check")
    if not any(b.label == "開始學習" for b in at.button):
        return None
    click(at, "開始學習")
    return at


def test_learning_shows_tiers_decisions_and_the_learning_record():
    bank = load_bank()
    at = next(a for a in map(start_learning, list(bank.targets)[:10]) if a is not None)
    texts = lambda: " ".join(m.value for m in at.markdown)
    assert "第一層：模仿" in texts()
    learning = at.session_state.learning
    node = learning.current()
    for _ in range(40):                                 # finish the first node with right answers
        if learning.current() != node:
            break
        if learning.stage() == "tier3":
            assert any("已作答" in p.text for p in at.get("progress"))
        at.radio[0].set_value(learning.question()["answer"]).run()
        click(at, "送出")
    assert node in learning.learned
    if at.session_state.stage == "learn":               # the next node shows the decision
        assert any("情況 A" in s.value for s in at.success)
    else:                                               # it was the only node
        assert "這題學會的能力" in texts()
    # skip the rest, finish, and the sidebar remembers what was mastered
    for _ in range(20):
        if at.session_state.stage != "learn":
            break
        skip = [b for b in at.button if b.label.startswith("先跳過")]
        if skip:
            skip[0].click().run()
        else:                                           # a re-check question has no skip button
            at.radio[0].set_value(learning.question()["answer"]).run()
            click(at, "送出")
    assert at.session_state.stage == "solve"
    assert node in at.session_state.mastered
    assert any(bank.node_name(node) in m.value for m in at.sidebar.markdown)


def test_dont_know_is_offered_and_answered_as_wrong():
    from engine.choices import DONT_KNOW
    at = pick_group(AppTest.from_file(APP, default_timeout=30).run())
    at.selectbox(key="target_pick").set_value(list(load_bank().targets)[0]).run()
    click(at, "看看這題需要哪些能力")
    click(at, "開始檢查")
    assert at.radio[0].options[-1] == "不知道"         # shown after the letters
    at.radio[0].set_value(DONT_KNOW).run()
    click(at, "送出")
    assert not at.session_state.check.records[0].correct
    assert any("沒關係，正確答案是" in w.value for w in at.warning)


def test_paste_tab_states_the_scope_by_chapter():
    at = AppTest.from_file(APP, default_timeout=60).run()
    scope = next(c.value for c in at.caption if c.value.startswith("目前範圍"))
    assert "第 2 章" in scope and "第 3 章" in scope and "第 4 章" in scope
    assert "函數圖形描繪" not in scope   # an outline, not a list of every node


def test_plan_names_the_skills_the_check_did_not_reach():
    at = pick_group(AppTest.from_file(APP, default_timeout=30).run())
    at.selectbox(key="target_pick").set_value("NTU-112-M1-0104-7cd").run()
    click(at, "看看這題需要哪些能力")
    click(at, "開始檢查")
    answer_until_stage_changes(at, "check", choice="?")     # 不知道: uses up the questions
    bank, session = load_bank(), at.session_state.check
    target = bank.targets["NTU-112-M1-0104-7cd"]
    nodes, _ = required_nodes(bank, target)
    missing = unchecked_skills(bank, target, node_states(session, nodes))
    assert missing
    note = next(i.value for i in at.info if "沒檢查到" in i.value)
    assert f"{len(missing)} 項" in note and all(bank.node_name(n) in note for n in missing)

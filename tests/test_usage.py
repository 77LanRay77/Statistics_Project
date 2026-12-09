"""Usage records (engine/usage_log.py) and their statistics (engine/usage_stats.py)."""
import math
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from engine import load_bank, session_for
from engine import usage_stats as us
from engine.learning import LearningSession
from engine.learning_map import required_nodes
from engine.simulate import SimulatedStudent
from tests.conftest import pick_group
from engine.usage_log import UsageLog, group_code, load_schools, normalize_group, problem_hash

ROOT = Path(__file__).resolve().parent.parent
AppTest = pytest.importorskip("streamlit.testing.v1").AppTest


@pytest.fixture(scope="module")
def bank():
    return load_bank()


def rows(path, sql):
    with sqlite3.connect(path) as con:
        return con.execute(sql).fetchall()


def run_one(bank, path, target_id, gaps, group="", token="t"):
    """One full session by a simulated student, logged like the app does."""
    target = bank.targets[target_id]
    student = SimulatedStudent(bank, gaps)
    log = UsageLog(path)
    log.start(bank, target, group, "bank", required=required_nodes(bank, target), student_token=token)
    check = session_for(bank, target, max_questions=10)
    while (item := check.next_question()) is not None:
        choice = student.choose(item)
        log.answer("check", item, choice)
        check.answer(choice)
    log.stage("plan")
    log.diagnosis(check)
    found = [n for n, s in check.status.items() if s == "gap"]
    learning = None
    if found:
        learning = LearningSession(bank, found, [g.node for g in check.result().gaps],
                                   [r.item_id for r in check.records])
        for _ in range(50):
            if learning.finished():
                break
            item = learning.question()
            if item is None:
                learning.give_up_without_question()
                continue
            learning.answer(item, item["answer"])   # the lesson worked
    log.finish(learning)
    return log, check


# ── statistics helpers against known values ────────────────────────

def test_wilson_interval_known_values():
    lo, hi = us.wilson(5, 10)
    assert lo == pytest.approx(0.2366, abs=1e-4) and hi == pytest.approx(0.7634, abs=1e-4)
    lo, hi = us.wilson(0, 10)
    assert lo == 0 and hi == pytest.approx(0.2775, abs=1e-4)
    assert all(math.isnan(x) for x in us.wilson(0, 0))


def test_fisher_exact_matches_lady_tasting_tea():
    # table [[3, 1], [1, 3]]: one-sided p = 17/70, two-sided p = 34/70 (Fisher 1935)
    assert us.fisher_exact_p(3, 4, 1, 4) == pytest.approx(17 / 70)
    assert us.fisher_exact_p(3, 4, 1, 4, "two-sided") == pytest.approx(34 / 70)
    assert us.fisher_exact_p(1, 4, 3, 4) > 0.9          # lower, not higher
    assert math.isnan(us.fisher_exact_p(1, 0, 3, 4))


def test_benjamini_hochberg_known_values():
    q = us.benjamini_hochberg([0.01, 0.04, 0.03, 0.005])
    assert list(q) == pytest.approx([0.02, 0.04, 0.04, 0.02])


def test_group_names_are_normalized_and_problems_hashed():
    assert normalize_group("  nycu   微甲 a ") == "NYCU 微甲 A"
    assert problem_hash(text="lim x→0 sin x / x") == problem_hash(text="LIM x→0  sin x/x")
    assert problem_hash("NTU-1") != problem_hash(text="NTU-1")


# ── logging ────────────────────────────────────────────────────────

def test_full_session_is_recorded(bank, usage_db):
    target_id = next(iter(bank.targets))
    log, check = run_one(bank, usage_db, target_id, {"L02": "C"}, group="nycu 微甲 a")
    assert log.error is None
    (session,) = rows(usage_db, "SELECT group_code, source, target_id, stage_reached, finished_at "
                                "FROM sessions")
    assert session[:4] == ("NYCU 微甲 A", "bank", target_id, "solve") and session[4]
    nodes, _ = required_nodes(bank, bank.targets[target_id])
    assert {n for (n,) in rows(usage_db, "SELECT node FROM session_nodes")} == nodes
    assert len(rows(usage_db, "SELECT * FROM answers WHERE phase = 'check'")) == len(check.records)
    gaps = dict(rows(usage_db, "SELECT node, role FROM gaps"))
    assert {g.node for g in check.result().gaps} == {n for n, r in gaps.items() if r == "root"}
    # the lesson worked: every taught node ends its first round with decision A
    mastery = rows(usage_db, "SELECT node, round, decision, tier3_right, tier3_total, why_right FROM mastery")
    learned = {n for (n,) in rows(usage_db, "SELECT node FROM outcomes WHERE outcome = 'learned'")}
    assert mastery and {m[0] for m in mastery} == learned
    assert all(m[1:] == (1, "A", 5, 5, 1) for m in mastery)


def test_mastery_summary_counts_first_round_decisions(bank, usage_db):
    UsageLog(usage_db)._run(lambda con: None)
    with sqlite3.connect(usage_db) as con:
        con.executemany("INSERT INTO mastery VALUES (?, ?, ?, ?, ?, ?, ?)", [
            ("s1", "L03", 1, "A", 5, 5, 1),
            ("s2", "L03", 1, "C", 2, 5, 0), ("s2", "L03", 2, "A", 4, 5, 1),
            ("s3", "L03", 1, "B", 1, 5, 1), ("s3", "L03", 2, "B", 2, 5, 1),
        ])
    m = us.mastery_summary(us.load(usage_db), bank).set_index("node").loc["L03"]
    assert (m.first_rounds, m.A, m.B, m.C) == (3, 1, 1, 1)
    assert m.share_C == pytest.approx(1 / 3)
    assert (m.mastered, m.taught) == (2, 3)                 # s3 never reached A
    assert m.tier3_rate == pytest.approx(14 / 25)


def test_stage_only_moves_forward(bank, usage_db):
    target = next(iter(bank.targets.values()))
    log = UsageLog(usage_db)
    log.start(bank, target, required=required_nodes(bank, target))
    log.stage("learn")
    log.stage("check")
    assert rows(usage_db, "SELECT stage_reached FROM sessions") == [("learn",)]


def test_log_keeps_the_data_file_letter_of_a_shuffled_option(bank, usage_db):
    target = next(t for t in bank.targets.values() if t["steps"][0]["skills"])
    log = UsageLog(usage_db)
    log.start(bank, target, required=required_nodes(bank, target))
    check = session_for(bank, target, step_index=0, seed=3)
    item = check.next_question()
    log.answer("check", item, item["answer"])       # the letter on screen
    data_answer = bank.probes[item["id"]]["answer"]
    assert rows(usage_db, "SELECT choice, correct FROM answers") == [(data_answer, 1)]


def test_database_errors_never_reach_the_app(bank, tmp_path):
    target = next(iter(bank.targets.values()))
    log = UsageLog(tmp_path)        # a directory, not a database file
    log.start(bank, target, required=required_nodes(bank, target))
    log.answer("check", next(iter(bank.probes.values())), "A")
    log.finish()
    assert log.error is not None


# ── statistics on recorded data ────────────────────────────────────

def test_gap_rate_divides_by_exposure(bank, usage_db):
    target_id = next(t for t, p in bank.targets.items()
                     if "L02" in required_nodes(bank, p)[0])
    for i in range(4):
        run_one(bank, usage_db, target_id, {"L02": "C"} if i == 0 else {}, token=str(i))
    rates = us.node_gap_rates(us.load(usage_db), bank).set_index("node")
    assert rates.loc["L02", "exposed"] == 4
    assert rates.loc["L02", "root"] == 1 and rates.loc["L02", "rate"] == 0.25


def test_funnel_does_not_count_students_without_gaps_as_learning(bank, usage_db):
    target_id = next(iter(bank.targets))
    run_one(bank, usage_db, target_id, {}, token="a")              # no gap: plan -> solution
    run_one(bank, usage_db, target_id, {"L02": "C"}, token="b")    # gap: plan -> learn -> solution
    funnel = dict(us.overview(us.load(usage_db))["funnel"])
    assert funnel["plan"] == 2 and funnel["solve"] == 2
    assert funnel["learn"] == 1


def test_small_groups_are_hidden_counting_students_not_sessions(bank, usage_db):
    target_id = next(iter(bank.targets))
    for token in "abc":                       # 3 students, 9 sessions
        for _ in range(3):
            run_one(bank, usage_db, target_id, {}, group="small", token=token)
    for token in "defgh":                     # 5 students
        run_one(bank, usage_db, target_id, {}, group="big", token=token)
    data = us.load(usage_db)
    assert us.groups(data) == ["BIG"]
    assert us.group_comparison(data, bank).group.unique().tolist() in ([], ["BIG"])


def test_empty_database_gives_empty_tables(bank, usage_db):
    data = us.load(usage_db)
    assert us.overview(data)["sessions"] == 0
    for table in (us.node_gap_rates(data, bank), us.popular_problems(data, bank),
                  us.group_comparison(data, bank), us.learning_outcomes(data, bank),
                  us.item_analysis(data, bank), us.mastery_summary(data, bank)):
        assert table.empty


def test_simulated_dataset_finds_planted_weaknesses(bank, tmp_path):
    db = tmp_path / "simulated.sqlite3"
    subprocess.run([sys.executable, str(ROOT / "scripts/seed_usage.py"), "--db", str(db)],
                   check=True, capture_output=True)
    data = us.load(db)
    assert "示範大學 丁系" not in us.groups(data)       # 3 students: hidden
    comp = us.group_comparison(data, bank)
    found = set(zip(comp[comp.higher].group, comp[comp.higher].node))
    planted = {("示範大學 甲系", "P08b"), ("示範大學 甲系", "L07"), ("示範大學 乙系", "P03c"), ("示範大學 丙系", "P02b")}
    # no false alarm on any seed tried; two or more found on 5 of seeds 1–7 (seed 7, the default: 3)
    assert found <= planted and len(found) >= 2


def test_seed_refuses_the_real_database():
    from engine.usage_log import DEFAULT_DB
    done = subprocess.run([sys.executable, str(ROOT / "scripts/seed_usage.py"), "--db", str(DEFAULT_DB)],
                          capture_output=True, text=True)
    assert done.returncode != 0 and "拒絕" in done.stderr


# ── app ────────────────────────────────────────────────────────────

def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception


def pick(item, right=True):
    """The letter on screen: options are shuffled, so never assume the answer is A."""
    return item["answer"] if right else next(k for k in item["choices"] if k != item["answer"])


def walk_to_solution(at):
    """Miss the first check question (so there is something to learn), then answer right."""
    click(at, "看看這題需要哪些能力")
    click(at, "開始檢查")
    for i in range(40):
        if at.session_state.stage != "check":
            break
        at.radio[0].set_value(pick(at.session_state.check.next_question(), right=i > 0)).run()
        click(at, "送出")
    click(at, "開始學習")
    for _ in range(40):
        if at.session_state.stage != "learn":
            break
        at.radio[0].set_value(pick(at.session_state.learning.question())).run()
        click(at, "送出")
    assert at.session_state.stage == "solve"


def test_school_list_loads_and_group_code_needs_both():
    schools, departments = load_schools()
    assert "國立臺北科技大學" in schools and "資訊工程系" in departments
    assert len(set(schools)) == len(schools) and len(set(departments)) == len(departments)
    assert group_code("國立臺北科技大學", "資訊工程系") == "國立臺北科技大學 資訊工程系"
    assert group_code("國立臺北科技大學", None) == "" and group_code(None, "資訊工程系") == ""


def start_button(at):
    return next(b for b in at.button if b.label == "看看這題需要哪些能力")


def test_app_requires_school_and_department_before_starting(usage_db):
    at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
    assert not at.expander and not at.checkbox                 # always shown, not optional
    assert start_button(at).disabled and at.chat_input[0].disabled and at.info
    assert at.selectbox(key="_department").disabled            # pick the school first
    at.selectbox(key="_school").set_value("國立臺北科技大學").run()
    assert start_button(at).disabled
    at.selectbox(key="_department").set_value("資訊工程系").run()
    assert not start_button(at).disabled and not at.chat_input[0].disabled
    assert not any("請先選擇學校與科系" in i.value for i in at.info)


def test_app_records_every_session_and_keeps_the_choice(usage_db):
    at = pick_group(AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run())
    walk_to_solution(at)
    click(at, "換一題")
    assert at.selectbox(key="_school").value == "國立臺北科技大學"
    assert at.selectbox(key="_department").value == "資訊工程系"
    assert not start_button(at).disabled
    (row,) = rows(usage_db, "SELECT group_code, stage_reached, student_token FROM sessions")
    assert row[0] == "國立臺北科技大學 資訊工程系" and row[1] == "solve" and row[2]
    assert rows(usage_db, "SELECT COUNT(*) FROM answers")[0][0] > 0


def test_statistics_page_runs_on_empty_and_simulated_data(usage_db, tmp_path, monkeypatch):
    page = str(ROOT / "pages/使用統計.py")
    at = AppTest.from_file(page, default_timeout=30).run()
    assert not at.exception and any("還沒有紀錄" in i.value for i in at.info)
    subprocess.run([sys.executable, str(ROOT / "scripts/seed_usage.py"), "--db", str(usage_db),
                    "--students-per-class", "20"], check=True, capture_output=True)
    at = AppTest.from_file(page, default_timeout=30).run()
    assert not at.exception and at.metric[0].value != "0"
    at.selectbox[0].set_value("示範大學 甲系").run()
    assert not at.exception

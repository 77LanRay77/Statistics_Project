"""Fill records/simulated.sqlite3 with simulated students, to demo and test the statistics page.

NOT real data: it goes to its own file (never records/usage.sqlite3), and the statistics page
labels it as simulated. Each department is given a planted weakness, so the group comparison has
something true to find:
  示範大學 甲系  P08b 三角恆等式、L07 特殊極限 sin θ/θ
  示範大學 乙系  P03c 有理化（乘共軛式）
  示範大學 丙系  P02b 因式分解
  示範大學 丁系  only 3 students: must stay hidden (below MIN_GROUP)
  (no code)  records with no group (from before school and department became required)

Students answer with noise (5% slips, 25% lucky guesses), some stop part way, and a taught node
is learned with probability 0.7 each time its lesson (tier 1) is shown.

Usage: .venv/bin/python scripts/seed_usage.py [--students-per-class 80] [--seed 7] [--db PATH]
"""
import argparse
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import load_bank, session_for  # noqa: E402
from engine.learning import LearningSession  # noqa: E402
from engine.learning_map import required_nodes  # noqa: E402
from engine.simulate import SimulatedStudent  # noqa: E402
import uuid  # noqa: E402

from engine.usage_log import DEFAULT_DB, UsageLog  # noqa: E402

CHECK_QUESTIONS = 10
BASE_GAP = 0.05
CLASSES = {  # code -> (relative size, planted weak nodes)
    "示範大學 甲系": (1.0, ["P08b", "L07"]),
    "示範大學 乙系": (0.8, ["P03c"]),
    "示範大學 丙系": (0.7, ["P02b"]),
    "示範大學 丁系": (None, []),   # fixed 3 students
    "": (0.5, []),
}
# 0.45 was too weak to find reliably: over seeds 1–8 only one found two planted weaknesses.
# With 0.6 (per-node draws, chapter 1–2 problems only, since 2026-12-10), seeds 1–8 flag no wrong
# node; five (3, 4, 6, 7, 8) find two or more, seeds 2 and 5 find one, seed 1 none.
WEAK_GAP = 0.6
SLIP, GUESS, LEARN = 0.05, 0.25, 0.7


class NoisyStudent(SimulatedStudent):
    def __init__(self, bank, gaps, rng):
        super().__init__(bank, gaps)
        self.rng = rng

    def choose(self, item):
        if self.knows(item) and self.rng.random() < SLIP:
            return self.rng.choice([k for k in item["choices"] if k != item["answer"]])
        if not self.knows(item) and self.rng.random() < GUESS:
            return item["answer"]
        return super().choose(item)


def make_student(bank, rng, weak):
    # Each node's gap comes from its own generator (student base + node id) and the shared rng is
    # drawn exactly once, so publishing new nodes leaves the rest of the simulated data unchanged.
    base = rng.random()
    gaps = {}
    for n in bank.nodes:
        nrng = random.Random(f"{base}-{n}")
        if nrng.random() < (WEAK_GAP if n in weak else BASE_GAP):
            gaps[n] = nrng.choice("BC")
    return NoisyStudent(bank, gaps, rng)


def run_session(bank, rng, student, target, group, path, clock, token):
    log = UsageLog(path, clock=clock)
    log.start(bank, target, group, "bank", required=required_nodes(bank, target), student_token=token)
    if rng.random() < 0.08:            # looked at the map and left
        return
    log.stage("check")
    check = session_for(bank, target, max_questions=CHECK_QUESTIONS, seed=rng.random())
    while (item := check.next_question()) is not None:
        choice = student.choose(item)
        log.answer("check", item, choice)
        check.answer(choice)
    log.stage("plan")
    log.diagnosis(check)
    gaps = [n for n, s in check.status.items() if s == "gap"]
    if not gaps:
        log.finish(None)
        return
    if rng.random() < 0.1:             # saw the plan and left
        return
    log.stage("learn")
    roots = [g.node for g in check.result().gaps]
    # the learning phase draws from its own generator, so how many practice items it takes
    # never shifts the random stream that the next students' checks are drawn from
    lrng = random.Random(f"{token}-{target['id']}-{clock()}")
    learning = LearningSession(bank, gaps, roots, [r.item_id for r in check.records],
                               seed=lrng.random())
    main_rng, student.rng = student.rng, lrng
    while not learning.finished():
        node = learning.current()
        item = learning.question()
        if learning.mode() == "teach" and node in student.gaps and lrng.random() < LEARN:
            del student.gaps[node]     # the lesson worked
        choice = student.choose(item)
        log.answer("learn", item, choice)
        learning.answer(item, choice)
    student.rng = main_rng
    log.finish(learning)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--students-per-class", type=int, default=80)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--db", type=Path, default=DEFAULT_DB.with_name("simulated.sqlite3"))
    args = ap.parse_args()
    if args.db.resolve() == DEFAULT_DB.resolve():
        sys.exit("拒絕寫入真實紀錄檔：模擬資料必須放在別的檔案。")
    args.db.unlink(missing_ok=True)

    bank = load_bank()
    rng = random.Random(args.seed)
    # Chapter 1–2 problems only: the planted weaknesses are chapter-2 skills, and a fixed pool
    # keeps the dataset (and the test calibrated on it) from shifting each time problems are added.
    targets = [i for i, t in bank.targets.items() if str(t.get("section", "")).split(".")[0] in ("1", "2")]
    rng.shuffle(targets)
    popularity = [1 / (rank + 1) for rank in range(len(targets))]   # a few problems are asked a lot
    t = datetime(2026, 12, 9, 9, 0)

    def clock():
        return t.isoformat(timespec="seconds")

    sessions = 0
    for code, (size, weak) in CLASSES.items():
        n_students = 3 if size is None else round(args.students_per_class * size)
        for _ in range(n_students):
            student = make_student(bank, rng, weak)
            token = uuid.UUID(int=rng.getrandbits(128)).hex
            for target_id in rng.choices(targets, popularity, k=rng.randint(1, 3)):
                t += timedelta(minutes=rng.randint(3, 40))
                run_session(bank, rng, student, bank.targets[target_id], code, args.db, clock, token)
                sessions += 1
    print(f"寫入 {sessions} 筆模擬使用紀錄到 {args.db}")


if __name__ == "__main__":
    main()

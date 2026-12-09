"""How good is the mastery rule? Exact probabilities, then a simulation of whole learning sessions.

Rule (engine/learning.py): tier 3 passes when at least 4 of the last 5 answers are right, asking
at most 8 items and stopping as soon as it passes or can no longer pass; mastery also needs the
「為什麼這樣做」 question right.

Part 1 — a student who answers each tier-3 item right with probability p, independently
(a Bernoulli model; real answers are not independent). Every stopping sequence is enumerated, so
the probabilities are exact:
  P(pass tier 3), expected number of tier-3 items, and P(mastered) = P(pass) × P(why right),
  where the why question is answered right with probability p_why.
  A student who only guesses (p = p_why = 1/4 on four choices) is the false-mastery case.

Part 2 — LearningSession end to end with simulated students: how many questions a node takes,
and how often each decision A / B / C comes out.

Usage: .venv/bin/python scripts/evaluate_mastery.py [simulated students per profile, default 300]
"""
import random
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine import load_bank  # noqa: E402
from engine.learning import (MASTERY_NEED, MASTERY_WINDOW, TIER3_MAX, LearningSession,  # noqa: E402
                             tier3_hopeless, tier3_passed)


def tier3_outcome(p):
    """(P(pass), E[items asked]) for per-item accuracy p, by enumerating answer sequences."""
    @lru_cache(maxsize=None)
    def walk(seq):
        if tier3_passed(list(seq)):
            return 1.0, len(seq)
        if tier3_hopeless(list(seq)) or len(seq) >= TIER3_MAX:
            return 0.0, len(seq)
        pr, nr = walk(seq + (True,))
        pw, nw = walk(seq + (False,))
        return p * pr + (1 - p) * pw, p * nr + (1 - p) * nw
    return walk(())


def part1():
    print(f"Part 1 — exact: tier 3 passes with ≥ {MASTERY_NEED} of the last {MASTERY_WINDOW} right "
          f"(at most {TIER3_MAX} items), mastery also needs the why question\n")
    print("| 每題答對機率 p | 第三層過關 | 平均題數 | 觀念題答對機率 | 判定精熟 |")
    print("|---|---|---|---|---|")
    rows = [(0.25, 0.25, "只靠猜（4 選 1）"), (0.5, 0.5, ""), (0.6, 0.6, ""), (0.7, 0.7, ""),
            (0.8, 0.8, ""), (0.9, 0.9, ""), (0.95, 0.95, ""), (0.9, 0.25, "會算、不懂觀念（B→C 判斷）")]
    for p, p_why, note in rows:
        passed, items = tier3_outcome(p)
        label = f"{p:.2f}" + (f"（{note}）" if note else "")
        print(f"| {label} | {passed:.1%} | {items:.2f} | {p_why:.2f} | {passed * p_why:.2%} |")
    print()


class ProfileStudent:
    """Answers practice items right with probability p_apply and why items with p_why."""
    def __init__(self, rng, p_apply, p_why):
        self.rng, self.p_apply, self.p_why = rng, p_apply, p_why

    def choose(self, item):
        p = self.p_why if item["kind"] == "概念" else self.p_apply
        if self.rng.random() < p:
            return item["answer"]
        return self.rng.choice([k for k in item["choices"] if k != item["answer"]])


def part2(bank, n):
    print(f"Part 2 — simulated learning of one node (L03), {n} students per profile\n")
    print("| 學生 | 平均題數 | 最多題數 | 第一輪 A／B／C | 最後學會 |")
    print("|---|---|---|---|---|")
    profiles = [("已經會（0.95／0.95）", 0.95, 0.95), ("大致會（0.8／0.9）", 0.8, 0.9),
                ("懂觀念、不會算（0.4／0.9）", 0.4, 0.9), ("會算、不懂觀念（0.9／0.25）", 0.9, 0.25),
                ("只靠猜（0.25／0.25）", 0.25, 0.25)]
    for name, p_apply, p_why in profiles:
        rng = random.Random(name)
        counts, first, mastered = [], Counter(), 0
        for i in range(n):
            student = ProfileStudent(rng, p_apply, p_why)
            learning = LearningSession(bank, ["L03"], ["L03"], seed=i)
            asked = 0
            while not learning.finished():
                item = learning.question()
                learning.answer(item, student.choose(item))
                asked += 1
            counts.append(asked)
            first[learning.rounds[0]["decision"]] += 1
            mastered += bool(learning.learned)
        abc = "／".join(f"{first[d] / n:.0%}" for d in "ABC")
        print(f"| {name} | {sum(counts) / n:.1f} | {max(counts)} | {abc} | {mastered / n:.0%} |")
    print()


if __name__ == "__main__":
    part1()
    part2(load_bank(), int(sys.argv[1]) if len(sys.argv) > 1 else 300)

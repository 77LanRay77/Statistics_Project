"""Measure how often the diagnosis engine finds a simulated student's single gap.

For every target problem, every step, and every node the step depends on (its skills and
all their prerequisites), simulate a student whose only gap is that node, run a diagnosis
starting from the step, and check whether the top diagnosed gap is the true one.
"""
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import load_bank, session_for  # noqa: E402
from engine.simulate import SimulatedStudent, run  # noqa: E402

bank = load_bank()
budget = int(sys.argv[1]) if len(sys.argv) > 1 else None  # override MAX_QUESTIONS
hit = collections.Counter()
total = collections.Counter()
misses = collections.Counter()
kind_right = collections.Counter()  # among found gaps: was B/C classified correctly?
questions = []
for target in bank.targets.values():
    for step_index, step in enumerate(target["steps"]):
        candidates = set(step["skills"])
        for s in step["skills"]:
            candidates |= bank.ancestors(s)
        for gap in sorted(candidates):
            for kind in ("C", "B"):
                session = session_for(bank, target, step_index, seed=f"{target['id']}-{step_index}-{gap}",
                                      **({"max_questions": budget} if budget else {}))  # fixed option order
                result = run(bank, session, SimulatedStudent(bank, {gap: kind}))
                questions.append(len(result.records))
                depth = "direct" if gap in step["skills"] else "prereq"
                total[depth, kind] += 1
                found = bool(result.gaps) and result.gaps[0].node == gap
                if found:
                    hit[depth, kind] += 1
                    kind_right[result.gaps[0].kind == kind] += 1
                else:
                    got = result.gaps[0].node if result.gaps else ("budget" if result.unfinished else "none")
                    misses[gap, got] += 1

print("gap type      | found / cases | rate")
for key in sorted(total):
    print(f"{key[0]:<7} {key[1]}     | {hit[key]:>5} / {total[key]:<5} | {hit[key] / total[key]:.0%}")
all_hit, all_total = sum(hit.values()), sum(total.values())
print(f"overall        | {all_hit:>5} / {all_total:<5} | {all_hit / all_total:.0%}")
print(f"questions per diagnosis: mean {sum(questions) / len(questions):.1f}, max {max(questions)}")
print(f"B/C type correct among found gaps: {kind_right[True]} / {sum(kind_right.values())}")
print("\nmost common misses (true gap -> diagnosed):")
for (gap, got), n in misses.most_common(12):
    print(f"  {gap} -> {got}: {n}")

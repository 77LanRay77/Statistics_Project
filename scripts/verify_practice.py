"""Generate many practice items per node and tier, and verify each one with SymPy.

Checks: the item builds, has 3–4 distinct choices, and its `check` (when it has one) passes.
tests/test_practice.py runs the same checks on a few seeds; this sweeps many more.

Usage: .venv/bin/python scripts/verify_practice.py [seeds per node and tier, default 40] [node ...]
"""
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.practice_gen import FORMS, generate  # noqa: E402
from engine.sympy_check import evaluate  # noqa: E402

seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 40
nodes = sys.argv[2:] or list(FORMS)
failures = defaultdict(list)
stats = Counter()
start = time.time()
for node in nodes:
    for tier in (1, 2, 3):
        for seed in range(seeds):
            try:
                item = generate(node, tier, seed)
            except Exception as e:  # noqa: BLE001 - report every kind of failure
                failures[node].append(f"tier {tier} seed {seed}: {type(e).__name__}: {e}")
                continue
            stats["items"] += 1
            if not 3 <= len(set(item["choices"].values())) == len(item["choices"]) <= 4:
                failures[node].append(f"{item['id']}: choices {item['choices']}")
            check = item.get("check")
            if not check:
                stats["manual"] += 1
                continue
            try:
                ok, got = evaluate(check["expr"], check["expect"], curve=check.get("curve"))
            except Exception as e:  # noqa: BLE001
                ok, got = False, f"{type(e).__name__}: {e}"
            stats["verified" if ok else "failed"] += 1
            if not ok:
                failures[node].append(f"{item['id']}: {check} -> {got}")

for node, errs in failures.items():
    print(f"{node}: {len(errs)} problems")
    for e in errs[:5]:
        print("   ", e)
print(f"{stats['items']} items, {stats['verified']} verified with SymPy, {stats['failed']} failed, "
      f"{stats['manual']} without a check (text answers); {time.time() - start:.0f} s")
sys.exit(1 if failures else 0)

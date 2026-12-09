"""Validate data/knowledge_graph.yaml: unknown prereqs, duplicate ids, cycles; print a summary."""
import sys
from pathlib import Path

import yaml

path = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent / "data/knowledge_graph.yaml")
nodes = yaml.safe_load(path.read_text(encoding="utf-8"))["nodes"]
by_id = {}
errors = []
for n in nodes:
    if n["id"] in by_id:
        errors.append(f"duplicate id {n['id']}")
    by_id[n["id"]] = n
for n in nodes:
    for p in n["prereqs"]:
        if p not in by_id:
            errors.append(f"{n['id']}: unknown prereq {p}")
        elif not n.get("draft") and by_id[p].get("draft"):
            errors.append(f"{n['id']}: prereq {p} is still a draft")

# Cycle check via DFS
state = {}
def visit(i, trail):
    if state.get(i) == "done":
        return
    if state.get(i) == "active":
        errors.append("cycle: " + " -> ".join(trail + [i]))
        return
    state[i] = "active"
    for p in by_id[i]["prereqs"]:
        if p in by_id:
            visit(p, trail + [i])
    state[i] = "done"
for i in by_id:
    visit(i, [])

def depth(i, memo={}):
    if i not in memo:
        memo[i] = 1 + max((depth(p) for p in by_id[i]["prereqs"] if p in by_id), default=0)
    return memo[i]

layers = {}
for n in nodes:
    layers.setdefault(n["id"][0], []).append(n["id"])
print(f"{len(nodes)} nodes: " + ", ".join(f"{k}={len(v)}" for k, v in layers.items()))
drafts = [n["id"] for n in nodes if n.get("draft")]
if drafts:
    print(f"drafts ({len(drafts)}, not loaded by the app): " + " ".join(drafts))
print(f"misconceptions: {sum(len(n.get('misconceptions', [])) for n in nodes)}")
deepest = max(by_id, key=depth)
print(f"deepest chain: {deepest} (depth {depth(deepest)})")

# Cross-check target problems: every referenced node must exist; report coverage.
problems_path = path.parent / "target_problems.yaml"
if problems_path.exists():
    problems = yaml.safe_load(problems_path.read_text(encoding="utf-8"))["problems"]
    used = {i: 0 for i in by_id}
    for p in problems:
        refs = {s for step in p.get("steps", []) for s in step["skills"]}
        refs |= {w["likely_gap"] for w in p.get("wrong_answers", [])}
        for r in refs:
            if r in used:
                used[r] += 1
            else:
                errors.append(f"{p['id']}: unknown node {r}")
            if r in by_id and by_id[r].get("draft"):
                errors.append(f"{p['id']}: uses draft node {r}")
    unused = [i for i, c in used.items() if c == 0]
    print(f"{len(problems)} target problems; nodes used by none: {len(unused)}")
    print("  " + " ".join(unused))

if errors:
    print("ERRORS:\n  " + "\n  ".join(errors))
    sys.exit(1)
print("OK")

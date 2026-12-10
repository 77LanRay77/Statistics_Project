"""Verify every problem's answer in a problems YAML file with SymPy.

Each problem may carry a `check` block:
    check:
      expr: "limit(sqrt(3*x**2 + 1)/(3*x - 5), x, -oo)"   # what to compute
      expect: "-sqrt(3)/3"                                  # the answer we claim
      curve: "x**2 + y**2 - 25"   # optional: implicit differentiation, answers equal on curve = 0
Both strings are parsed with SymPy and compared by engine.sympy_check.same (simplify, then
equals, then random points; on the curve when one is given). A tuple "(a, b, ...)" is compared
element by element, e.g. the limits at +oo and -oo of one function.
Problems without `check` (concept / proof questions) are listed as "manual".
"""
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from engine.sympy_check import evaluate  # noqa: E402  (shared with the AI splitter)

path = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent / "data/target_problems.yaml")
data = yaml.safe_load(path.read_text(encoding="utf-8"))
is_probe = "items" in data      # probe_items.yaml
is_lesson = "lessons" in data   # lessons.yaml
graph_path = path.parent / "knowledge_graph.yaml"
graph_nodes = yaml.safe_load(graph_path.read_text(encoding="utf-8"))["nodes"] if graph_path.exists() else []
node_ids = {n["id"] for n in graph_nodes}  # items may already point at draft nodes being written
published = {n["id"] for n in graph_nodes if not n.get("draft")}  # these must have a lesson
prereqs = {n["id"]: n["prereqs"] for n in graph_nodes}


def ancestors(node):
    seen, stack = set(), list(prereqs.get(node, []))
    while stack:
        n = stack.pop()
        if n not in seen:
            seen.add(n)
            stack.extend(prereqs.get(n, []))
    return seen


def points_to_error(node, target):
    """points_to may name a prerequisite or a side node, never the node itself or one built on
    it: the search would probe content the student hasn't reached, and a gap there would have
    the node as its prerequisite and parent at once, so neither counts as the root. A
    prerequisite-layer node (P..) points only into that layer, for the same reason."""
    if target == node:
        return "points to its own node"
    if node in ancestors(target):
        return f"points to {target}, which is built on {node}"
    if node.startswith("P") and not target.startswith("P"):
        return f"points to {target}, outside the prerequisite layer"
    return None
if is_lesson:
    problems = [{"id": f"LESSON-{l.get('node')}", "lesson": l, "check": (l.get("example") or {}).get("check")}
                for l in data["lessons"]]
else:
    problems = data["items"] if is_probe else data["problems"]

FORMATS = {"單選", "多選", "填充", "計算", "證明"}
EVIDENCE = {"評分標準", "先備PDF", "題目設計", "推測"}

KINDS = {"概念", "應用"}

def probe_errors(p, pid):
    errs = []
    if node_ids and p.get("node") not in node_ids:
        errs.append(f"{pid}: unknown node {p.get('node')!r}")
    if p.get("kind") not in KINDS:
        errs.append(f"{pid}: kind {p.get('kind')!r} not in {sorted(KINDS)}")
    choices = p.get("choices") or {}
    if p.get("format") == "單選" and p.get("answer") not in choices:
        errs.append(f"{pid}: answer {p.get('answer')!r} is not one of the choices")
    for key, d in (p.get("distractors") or {}).items():
        if key not in choices:
            errs.append(f"{pid}: distractor {key} is not one of the choices")
        if key == p.get("answer"):
            errs.append(f"{pid}: the answer {key} is also listed as a distractor")
        target = d.get("points_to")
        if target and node_ids and target not in node_ids:
            errs.append(f"{pid}: distractor {key} points_to unknown node {target}")
        elif target and node_ids and (why := points_to_error(p.get("node"), target)):
            errs.append(f"{pid}: distractor {key} {why}")
    # A gap no option points to needs a wrong option that is the node's own error: the engine then
    # opens every prerequisite. A choice with no distractors entry counts as the node's own error.
    wrong = [k for k in choices if k != p.get("answer")]
    distractors = p.get("distractors") or {}
    if p.get("kind") == "應用" and wrong and all(distractors.get(k, {}).get("points_to") for k in wrong):
        errs.append(f"{pid}: every wrong option has points_to; make one the node's own error")
    return errs


def lesson_errors(problems):
    errs, covered = [], set()
    for p in problems:
        lesson, pid = p["lesson"], p["id"]
        if lesson.get("node") not in node_ids:
            errs.append(f"{pid}: unknown node")
        if lesson.get("node") in covered:
            errs.append(f"{pid}: duplicate lesson")
        covered.add(lesson.get("node"))
        for field in ("concept", "alt"):
            if not str(lesson.get(field) or "").strip():
                errs.append(f"{pid}: missing {field}")
        example = lesson.get("example") or {}
        for field in ("question", "steps", "answer"):
            if not example.get(field):
                errs.append(f"{pid}: example missing {field}")
    errs += [f"node {n}: no lesson" for n in sorted(published - covered)]
    return errs


def structure_errors(problems):
    if is_lesson:
        return lesson_errors(problems)
    errs, seen = [], set()
    for p in problems:
        pid = p.get("id", "?")
        if pid in seen:
            errs.append(f"{pid}: duplicate id")
        seen.add(pid)
        if p.get("format") not in FORMATS:
            errs.append(f"{pid}: format {p.get('format')!r} not in {sorted(FORMATS)}")
        if p.get("format") in ("單選", "多選") and not p.get("choices"):
            errs.append(f"{pid}: multiple-choice problem without choices")
        if is_probe:
            errs.extend(probe_errors(p, pid))
            continue
        for w in p.get("wrong_answers", []):
            if ("pick" in w) == ("pattern" in w):
                errs.append(f"{pid}: wrong answer needs exactly one of pick/pattern: {w}")
            if w.get("evidence") not in EVIDENCE:
                errs.append(f"{pid}: evidence {w.get('evidence')!r} not in {sorted(EVIDENCE)}")
    return errs

ok = bad = manual = 0
for p in problems:
    c = p.get("check")
    if not c:
        manual += 1
        print(f"  manual  {p['id']}")
        continue
    try:
        passed, got = evaluate(c["expr"], c["expect"], curve=c.get("curve"))
        if passed:
            ok += 1
            print(f"  ok      {p['id']}")
        else:
            bad += 1
            print(f"  MISMATCH {p['id']}: computed {got}, claimed {c['expect']}")
    except Exception as e:
        bad += 1
        print(f"  ERROR   {p['id']}: {e}")
print(f"\n{ok} verified, {bad} failed, {manual} need manual review")
errs = structure_errors(problems)
for e in errs:
    print(f"  STRUCTURE {e}")
print(f"structure: {len(errs)} problems")
sys.exit(1 if bad or errs else 0)

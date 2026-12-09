"""Rule-based diagnosis: trace a stuck target problem back to the missing node.

Search phase — for each node under investigation ask one 應用 item:
  - right -> the node is fine, and so are all its prerequisites (they are skipped)
  - wrong -> the node is a gap. Follow the chosen distractor's `points_to` if it has one,
             otherwise push the node's direct prerequisites from the knowledge graph.
  Nodes are probed depth first, foundation first among the starting nodes.
Classify phase — one question is reserved to ask the root gap's 概念 item:
  wrong -> type C (concept not understood), right -> type B (knows it, cannot apply it).

The diagnosis is the root gap: a gap none of whose probed children is a gap, and that is
not itself explained by another gap among its prerequisites.
"""
import random
from dataclasses import dataclass, field

from .choices import shuffle_choices

MAX_QUESTIONS = 8


@dataclass
class Record:
    item_id: str
    node: str
    kind: str
    choice: str
    correct: bool
    points_to: str | None


@dataclass
class Gap:
    node: str
    kind: str      # "B", "C", or "?" when the budget ran out before classifying
    path: list     # chain of nodes from the starting node down to this gap


@dataclass
class Result:
    gaps: list                 # root gaps, most important first
    checked_ok: list           # nodes the student showed they know
    records: list
    unfinished: list = field(default_factory=list)  # nodes left untested when the budget ran out


def start_nodes(target, step_index=None):
    """Skills of the step the student is stuck on (every skill of the problem if no step)."""
    if step_index is not None:
        skills = target["steps"][step_index]["skills"]
    else:
        skills = [s for step in target["steps"] for s in step["skills"]]
    return list(dict.fromkeys(skills))  # dedupe, keep order


def session_for(bank, target, step_index=None, wrong_answer_index=None, **kwargs):
    """Build a session for a target problem. The likely gap of the wrong answer the student
    picked (strong evidence) is probed first, then the stuck step's skills."""
    first = None
    if wrong_answer_index is not None:
        first = target["wrong_answers"][wrong_answer_index]["likely_gap"]
    nodes = [] if (first and step_index is None) else start_nodes(target, step_index)
    return DiagnosisSession(bank, nodes, first=first, **kwargs)


def foundation_first(bank, nodes):
    """Reorder so a node comes before every node that depends on it (stable otherwise):
    if a foundational skill is the gap, it explains the failures above it in one probe."""
    return sorted(nodes, key=lambda n: -sum(n in bank.ancestors(m) for m in nodes))


class DiagnosisSession:
    def __init__(self, bank, start, max_questions=MAX_QUESTIONS, first=None, known=(), seed=None):
        """known: nodes the student already mastered in this visit; they and their
        prerequisites are not probed again. Options are shuffled (most data items have the
        right answer at A); the open question is kept, so a Streamlit rerun shows the same order."""
        self.bank = bank
        self.rng = random.Random(seed)
        self.max_questions = max_questions
        order = ([first] if first else []) + [n for n in foundation_first(bank, start) if n != first]
        self.stack = list(reversed(order))   # top of stack = next node to probe
        self.status = {}                     # node -> "ok" | "gap"
        self.kind = {}                       # gap node -> "B" | "C" once classified
        self.implied_ok = set()              # prerequisites of nodes the student got right
        for n in known:
            self.implied_ok |= {n} | bank.ancestors(n)
        self.parent = {}                     # node -> node that led the search here
        self.records = []
        self.current = None

    # ── question flow ───────────────────────────────────────────────

    def next_question(self):
        """The next probe item to show, or None when the diagnosis is finished."""
        if self.current is not None:
            return self.current
        remaining = self.max_questions - len(self.records)
        if remaining <= 0:
            return None
        if remaining > 1:  # keep one question for classifying the root gap
            item = self._next_search_item()
            if item is not None:
                self.current = shuffle_choices(item, self.rng)
                return self.current
        item = self._classification_item()
        self.current = item and shuffle_choices(item, self.rng)
        return self.current

    def _next_search_item(self):
        while self.stack:
            node = self.stack[-1]
            if node in self.status or node in self.implied_ok:
                self.stack.pop()
                continue
            item = self._fresh_item(node, "應用")
            if item is None:  # no items to test this node: assume it is known
                self.status[node] = "ok"
                self.stack.pop()
                continue
            return item
        return None

    def _classification_item(self):
        for gap in self._root_gaps():
            if gap not in self.kind:
                item = self._fresh_item(gap, "概念")
                if item is not None:
                    return item
        return None

    def answer(self, choice):
        item, self.current = self.current, None
        if item is None:
            raise RuntimeError("answer() called with no open question")
        node, kind = item["node"], item["kind"]
        correct = choice == item["answer"]
        target = None if correct else (item.get("distractors") or {}).get(choice, {}).get("points_to")
        self.records.append(Record(item["id"], node, kind, choice, correct, target))

        if kind == "概念":  # classification of a gap already found
            self.kind[node] = "B" if correct else "C"
            return
        if self.stack and self.stack[-1] == node:
            self.stack.pop()
        if correct:
            self.status[node] = "ok"
            self.implied_ok |= self.bank.ancestors(node) - set(self.status)
            return
        self.status[node] = "gap"
        follow = [target] if target else list(self.bank.nodes[node]["prereqs"])
        for nxt in reversed(follow):  # reversed so the first one is probed first
            if nxt not in self.status and nxt not in self.implied_ok and nxt != node:
                self.parent.setdefault(nxt, node)
                self.stack.append(nxt)

    def _fresh_item(self, node, kind):
        asked = {r.item_id for r in self.records}
        for item in self.bank.probes_by_node.get(node, {}).get(kind, []):
            if item["id"] not in asked:
                return item
        return None

    # ── result ──────────────────────────────────────────────────────

    def _root_gaps(self):
        gaps = [n for n, s in self.status.items() if s == "gap"]
        roots = []
        for g in gaps:
            if any(self.parent.get(c) == g for c in gaps):
                continue  # the search went deeper and found the cause below g
            if any(o != g and o in self.bank.ancestors(g) for o in gaps):
                continue  # g failed because a prerequisite of it is a gap
            roots.append(g)
        return sorted(roots, key=lambda g: -len(self._path(g)))

    def finished(self):
        return self.next_question() is None

    def result(self):
        gaps = [Gap(g, self.kind.get(g, "?"), self._path(g)) for g in self._root_gaps()]
        unfinished = [n for n in reversed(self.stack)
                      if n not in self.status and n not in self.implied_ok]
        ok = [n for n, s in self.status.items() if s == "ok"]
        return Result(gaps, ok, list(self.records), unfinished)

    def _path(self, node):
        path = [node]
        while path[-1] in self.parent:
            path.append(self.parent[path[-1]])
        return list(reversed(path))

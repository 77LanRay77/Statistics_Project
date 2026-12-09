"""Teach the gaps a diagnosis found, foundations first, until each one is mastered.

Per node (PROJECT.md 系統流程 3–6):
  recheck   a non-root gap (it failed because of a root below it) first gets one probe question:
            after learning the root the student often already knows it → skipped
  teach     the lesson (concept, or the alternative explanation after a wrong answer) with its
            worked example, then tier-1 模仿 items that mirror the example
  practice  tier-2 換情境 items, then tier-3 獨立 items (no hint) until the last MASTERY_WINDOW
            hold MASTERY_NEED right answers, or that can no longer happen within TIER3_MAX;
            then one 「為什麼這樣做」 question
  Tiers 1 and 2 move on after one right answer or TIER_TRIES answers.

Decision at the end of each round (情況 A／B／C):
  A  tier 3 passed and the why question right → mastered, go to the next node
  B  why right, tier 3 not passed → knows the idea, cannot apply it yet: another round of tier 2–3
  C  why wrong → concept not understood: reteach with the alternative explanation, then tier 1–3
After MAX_ROUNDS rounds without A the node is marked needs_practice and the student moves on.
"""
import random
from dataclasses import dataclass, field

from .learning_map import learning_order
from .practice_gen import TIER_NAMES, generate

MASTERY_WINDOW, MASTERY_NEED = 5, 4   # tier 3: at least 4 of the last 5 right
TIER3_MAX = 8                         # tier-3 items per round at most
TIER_TRIES = 2                        # tier-1 / tier-2 items per round at most
MAX_ROUNDS = 2
MAX_TRIES = TIER_TRIES                # kept for older callers

DECISION_TEXT = {
    "A": "已學會，可以進到下一個能力。",
    "B": "觀念懂了，但還不太會應用，再多做幾題應用題。",
    "C": "觀念還沒建立，換一種講法再教一次。",
}


def tier3_passed(results):
    recent = results[-MASTERY_WINDOW:]
    return len(recent) == MASTERY_WINDOW and sum(recent) >= MASTERY_NEED


def tier3_hopeless(results):
    """True when even all-right answers from now on cannot pass within TIER3_MAX items."""
    future = list(results)
    while len(future) < TIER3_MAX:
        future.append(True)
        if tier3_passed(future):
            return False
    return not tier3_passed(future)


@dataclass
class Progress:
    """Where one node stands."""
    stage: str                        # recheck / tier1 / tier2 / tier3 / why
    round: int = 1
    tries: int = 0                    # answers at the current tier 1 or 2
    tier3: list = field(default_factory=list)   # this round's tier-3 results
    alt: bool = False                 # show the alternative explanation
    wrong: int = 0                    # wrong answers in total


class LearningSession:
    def __init__(self, bank, gaps, roots, used_item_ids=(), seed=None):
        self.bank = bank
        self.queue = learning_order(bank, gaps)
        self.roots = set(roots)
        self.used = set(used_item_ids)
        self.rng = random.Random(seed)
        self.progress = {n: Progress("tier1" if n in self.roots else "recheck") for n in self.queue}
        self.learned = []          # mastered in this session (decision A)
        self.skipped = []          # non-root gaps already known after learning the root
        self.needs_practice = []   # not mastered after MAX_ROUNDS, or skipped by the student
        self.rounds = []           # one dict per finished round: node, round, decision, tier3, why
        self.last_decision = None  # the round that just ended, for the app to show once
        self._pending = None       # the question on screen, stable across Streamlit reruns
        self._seen_statements = set()

    # ── state ───────────────────────────────────────────────────────

    def current(self):
        return self.queue[0] if self.queue else None

    def finished(self):
        return not self.queue

    def _p(self):
        return self.progress[self.current()]

    def stage(self):
        return self._p().stage

    def mode(self):
        """'recheck', 'teach' (lesson + tier 1) or 'practice' (tier 2, tier 3, why)."""
        stage = self.stage()
        return {"recheck": "recheck", "tier1": "teach"}.get(stage, "practice")

    def use_alt(self):
        return self._p().alt

    def lesson(self):
        return self.bank.lessons.get(self.current())

    @property
    def wrong(self):
        return {n: p.wrong for n, p in self.progress.items()}

    def tier3_status(self):
        """(right answers among the last MASTERY_WINDOW, how many answered) this round."""
        results = self._p().tier3
        return sum(results[-MASTERY_WINDOW:]), len(results)

    # ── questions ───────────────────────────────────────────────────

    def question(self):
        """The question for the current step (the same one until it is answered)."""
        if self.finished():
            return None
        if self._pending is None or self._pending["node"] != self.current():
            self._pending = self._new_question()
        return self._pending

    def _new_question(self):
        node, p = self.current(), self._p()
        if p.stage == "recheck":
            item = self._unused_probe(node, ("應用", "概念"))
            if item is not None:
                return item
            p.stage = "tier1"       # nothing left to re-check with: teach it
        if p.stage == "why":
            return self._why_question(node)
        tier = int(p.stage[-1])
        for _ in range(20):         # avoid showing the same generated item twice
            item = generate(node, tier, self.rng.randrange(10 ** 6))
            if item["statement"] not in self._seen_statements:
                break
        return item

    def _unused_probe(self, node, kinds):
        items = self.bank.probes_by_node.get(node, {})
        for kind in kinds:
            for item in items.get(kind, []):
                if item["id"] not in self.used:
                    return item
        return None

    def _why_question(self, node):
        """The node's why item; a later round uses an unused 概念 probe if there is one."""
        whys = [w for w in self.bank.why.get(node, []) if w["id"] not in self.used]
        item = (whys[0] if whys else self._unused_probe(node, ("概念",))
                or (self.bank.why.get(node) or [None])[0])
        if item is None:
            item = self._unused_probe(node, ("應用",)) or generate(node, 3, self.rng.randrange(10 ** 6))
        return shuffle_choices(item, self.rng)

    # ── actions ─────────────────────────────────────────────────────

    def answer(self, item, choice):
        """Record an answer to the current question; returns True if it was right."""
        node, p = self.current(), self._p()
        self._pending = None
        self.used.add(item["id"])
        self._seen_statements.add(item["statement"])
        self.last_decision = None
        correct = choice == item["answer"]
        if not correct:
            p.wrong += 1

        if p.stage == "recheck":
            if correct:
                self.skipped.append(node)
                self._next_node()
            else:
                p.stage = "tier1"
        elif p.stage in ("tier1", "tier2"):
            p.tries += 1
            if not correct and p.stage == "tier1":
                p.alt = True                     # explain it another way before the next try
            if correct or p.tries >= TIER_TRIES:
                p.stage, p.tries = ("tier2" if p.stage == "tier1" else "tier3"), 0
        elif p.stage == "tier3":
            p.tier3.append(correct)
            if tier3_passed(p.tier3) or tier3_hopeless(p.tier3):
                p.stage = "why"
        elif p.stage == "why":
            self._end_round(node, p, correct)
        return correct

    def _end_round(self, node, p, why_right):
        passed = tier3_passed(p.tier3)
        decision = "A" if passed and why_right else ("B" if why_right else "C")
        record = {"node": node, "round": p.round, "decision": decision,
                  "tier3_right": sum(p.tier3), "tier3_total": len(p.tier3), "why_right": why_right}
        self.rounds.append(record)
        self.last_decision = record
        if decision == "A":
            self.learned.append(node)
            self._next_node()
        elif p.round >= MAX_ROUNDS:
            self.needs_practice.append(node)
            self._next_node()
        else:
            p.round += 1
            p.tier3, p.tries = [], 0
            p.stage = "tier2" if decision == "B" else "tier1"
            p.alt = decision == "C"

    def skip(self):
        """The student moves on without finishing this node."""
        self.needs_practice.append(self.current())
        self._next_node()

    def give_up_without_question(self):  # kept for older callers; questions never run out now
        self.skip()

    def _next_node(self):
        self.queue.pop(0)
        self._pending = None


def tier_label(stage):
    return {"tier1": f"第一層：{TIER_NAMES[1]}", "tier2": f"第二層：{TIER_NAMES[2]}",
            "tier3": f"第三層：{TIER_NAMES[3]}", "why": "為什麼這樣做"}.get(stage, "")


def shuffle_choices(item, rng):
    """A copy of a single-choice item with its options in random order (answer and distractors
    relabelled), so the right answer is not always in the same place."""
    keys = list(item["choices"])
    order = keys[:]
    rng.shuffle(order)
    relabel = dict(zip(order, keys))  # old key -> new key
    out = dict(item)
    out["choices"] = {relabel[k]: item["choices"][k] for k in order}
    out["choices"] = dict(sorted(out["choices"].items()))
    out["answer"] = relabel[item["answer"]]
    out["distractors"] = {relabel[k]: v for k, v in (item.get("distractors") or {}).items()}
    return out

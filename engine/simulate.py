"""A simulated student for testing the diagnosis engine.

`gaps` maps node id -> "B" or "C". The student answers a probe wrongly when its node is a
gap (a B-gap still gets the 概念 item right) or when any prerequisite of the node is a gap.
When wrong, the student picks the distractor that leads toward one of their gaps, falling
back to an option without points_to (a misconception inside the node itself, or an option
with no distractor entry, which the engine treats the same way).
"""


class SimulatedStudent:
    def __init__(self, bank, gaps):
        self.bank = bank
        self.gaps = dict(gaps)

    def _broken_below(self, node):
        return any(a in self.gaps for a in self.bank.ancestors(node))

    def knows(self, item):
        node, kind = item["node"], item["kind"]
        if self._broken_below(node):
            return False
        if node in self.gaps:
            return self.gaps[node] == "B" and kind == "概念"
        return True

    def choose(self, item):
        if self.knows(item):
            return item["answer"]
        distractors = item.get("distractors") or {}
        leads_to_gap = [k for k, d in distractors.items()
                        if d.get("points_to") and (d["points_to"] in self.gaps
                                                   or self._broken_below(d["points_to"]))]
        if leads_to_gap and item["node"] not in self.gaps:
            return leads_to_gap[0]
        # An option without a distractor entry has no points_to either: the engine treats it
        # like a misconception inside the node and checks all of the node's prerequisites.
        wrong = [k for k in item["choices"] if k != item["answer"]]
        local = [k for k in wrong if not distractors.get(k, {}).get("points_to")]
        return (local or wrong)[0]


def run(bank, session, student):
    while (item := session.next_question()) is not None:
        session.answer(student.choose(item))
    return session.result()

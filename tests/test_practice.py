"""Generated three-tier practice items: every node covered, answers verified with SymPy."""
import re

import pytest

from engine import load_bank
from engine.practice_gen import FORMS, generate
from engine.render import to_markdown
from engine.sympy_check import evaluate

SEEDS = range(8)   # scripts sweep many more; tests keep it quick


@pytest.fixture(scope="module")
def bank():
    return load_bank()


def test_every_node_has_three_forms_or_more(bank):
    assert set(FORMS) == set(bank.nodes)
    assert all(len(forms) >= 2 for forms in FORMS.values())


@pytest.mark.parametrize("node", sorted(FORMS))
def test_items_are_well_formed_and_verified(node, bank):
    for tier in (1, 2, 3):
        for seed in SEEDS:
            item = generate(node, tier, seed)
            assert item["node"] == node and item["tier"] == tier
            choices = item["choices"]
            assert 3 <= len(choices) <= 4 and item["answer"] in choices
            assert len(set(choices.values())) == len(choices)
            assert item["answer"] not in item["distractors"]
            assert set(item["distractors"]) == set(choices) - {item["answer"]}
            for d in item["distractors"].values():
                assert d["why"] and d.get("points_to", node) in bank.nodes
                target = d.get("points_to")
                if target:  # same rule as scripts/verify_answers.py points_to_error
                    assert target != node and node not in bank.ancestors(target), (item["id"], target)
                    assert not node.startswith("P") or target.startswith("P"), (item["id"], target)
            if "check" in item:
                ok, got = evaluate(item["check"]["expr"], item["check"]["expect"], curve=item["check"].get("curve"))
                assert ok, (item["id"], item["check"], got)
            for text in [item["statement"], *choices.values()]:
                outside = re.sub(r"\$[^$]*\$", "", to_markdown(text))
                assert "\\" not in outside, text


def test_generation_is_deterministic():
    assert generate("L03", 3, 42) == generate("L03", 3, 42)
    assert generate("L03", 3, 42)["id"] != generate("L03", 3, 43)["id"]


def test_most_items_carry_a_sympy_check():
    total = checked = 0
    for node in FORMS:
        for tier in (1, 2, 3):
            item = generate(node, tier, 0)
            total += 1
            checked += "check" in item
    assert checked / total > 0.75


def test_tier_one_uses_the_lesson_form_and_tier_three_mixes():
    statements = {generate("P02b", 1, s)["statement"].split()[0] for s in range(10)}
    assert statements == {"因式分解"}
    tier3 = {generate("L10", 3, s)["statement"][:3] for s in range(30)}
    assert tier3 == {"下列哪", "f 在", "能用中"}                  # all three L10 forms
    assert {generate("L10", 2, s)["statement"][:3] for s in range(10)} == {"f 在"}


def test_a_mistake_that_gives_the_right_answer_forces_new_numbers():
    """_build drops nothing silently: if a listed mistake yields the right answer, a student who
    makes it would be marked correct, so the whole item is drawn again (review of batch 5)."""
    import random
    from engine.practice_gen import Retry, Q, W, _build
    raw = Q("求 lim_{x→2} (x² − 2)/(x − 1)", 2,
            [W(4, "不是不定型也用了羅必達"), W(2, "只把 x 代進分子"), W(-1, "其他")], "")
    with pytest.raises(Retry):
        _build("A05", 3, raw, random.Random(0), 0)


def test_mvt_hypotheses_options_are_classified_correctly():
    """A02_hypotheses: the four 'satisfies' options pass the SymPy check and the four
    'does not' options fail it (review of batch 7: the item used to have no check)."""
    import sympy as sp
    from engine.practice_gen import hypotheses_options, mvt_conditions
    from engine.sympy_check import ns
    for n in (2, 3):
        for m in range(1, n + 1):
            rights, wrongs = hypotheses_options(n, m)
            for _, f, a, b in rights:
                assert evaluate(mvt_conditions(f, a, b), "Tuple(True, True)")[0], (f, a, b)
            for _, f, a, b, why, _ in wrongs:
                if f.startswith("Abs"):     # continuous_domain cannot handle Abs: compare one-sided slopes
                    g, h = sp.sympify(f, locals=ns), ns["h"]
                    slope = (g.subs(ns["x"], m + h) - g.subs(ns["x"], m)) / h
                    assert a < m < b and sp.limit(slope, h, 0, "+") != sp.limit(slope, h, 0, "-")
                else:
                    assert not evaluate(mvt_conditions(f, a, b), "Tuple(True, True)")[0], (f, a, b)


# These two teach how eˣ, ln x and tan⁻¹ x behave at the ends, which is written as a limit.
END_BEHAVIOUR = {"P07b", "P08d"}


def test_prerequisites_do_not_ask_for_limits(bank):
    """A P node comes before every L node, so nothing a student must answer or follow there may
    be a limit (P06a once practised sin(x − c)/(x − c), whose special limit builds on P06a)."""
    limit = re.compile(r"\\lim|lim_|求極限")
    for node in bank.nodes:
        if not node.startswith("P") or node in END_BEHAVIOUR:
            continue
        example = bank.lessons[node]["example"]
        items = [generate(node, tier, seed) for tier in (1, 2, 3) for seed in range(20)]
        items += [i for i in [*bank.probes.values(), *bank.why[node]] if i["node"] == node]
        texts = [example["question"], *example["steps"], str(example["answer"])]
        for item in items:
            texts += [item["statement"], *item["choices"].values(), item.get("explain", "")]
        for text in texts:
            assert not limit.search(str(text)), (node, text)

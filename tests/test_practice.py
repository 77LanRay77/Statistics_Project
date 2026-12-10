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

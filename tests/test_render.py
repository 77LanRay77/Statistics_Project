import re

import pytest

from engine import load_bank
from engine.render import to_markdown


def all_display_strings(bank):
    for t in bank.targets.values():
        yield t["statement"]
        yield from (t.get("choices") or {}).values()
        yield from (s["do"] for s in t["steps"])
        yield str(t["answer"])
    for item in bank.probes.values():
        yield item["statement"]
        yield from item["choices"].values()
        yield item.get("explain", "")
    for lesson in bank.lessons.values():
        yield lesson["concept"]
        yield lesson["alt"]
        yield lesson["example"]["question"]
        yield from lesson["example"]["steps"]
        yield str(lesson["example"]["answer"])


@pytest.mark.parametrize("prefix", ["#### ", "1. ", "- ", "**題目：** "])
def test_markdown_prefix_stays_outside_math(prefix):
    out = to_markdown(prefix + r"\lim_{x\to2}\frac{x^2+1}{x-3} 等於多少？")
    assert out.startswith(prefix + "$")


def test_every_display_string_has_balanced_math():
    bank = load_bank()
    for s in all_display_strings(bank):
        for line in to_markdown(s).split("\n"):
            assert line.count("$") % 2 == 0, line
            assert not re.search(r"\$\s*(#|\*\*|\d+\.\s)", line), line


@pytest.mark.parametrize("text, expected", [
    # Chinese inside \text{…} is part of the formula, not prose that splits it in two
    (r"x^{-\frac{1}{2}} \text{ 或 } \frac{1}{\sqrt{x}}", r"$x^{-\frac{1}{2}} \text{ 或 } \frac{1}{\sqrt{x}}$"),
    (r"當 x^2 \leq 1 時，答案是 \frac{1}{2}", r"當 $x^2 \leq 1$ 時，答案是 $\frac{1}{2}$"),
    (r"f(x)=\left\{ x^2 當 x>0", r"$f(x)=\left\{ x^2$ 當 x>0"),      # escaped brace not counted
    (r"\frac{1}{2 等於", r"$\frac{1}{2$ 等於"),                       # unbalanced: old split
])
def test_cjk_inside_braces_stays_in_the_math(text, expected):
    assert to_markdown(text) == expected

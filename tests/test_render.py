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


@pytest.mark.parametrize("text, expected", [
    # TeX raises or lowers one token: without braces only "(" or "1" would move
    ("f′ = (4x³ − x⁴)e^(−x)", "$f′ = (4x³ − x⁴)e^{−x}$"),
    ("√(1 + x²e^(−2x)) / (1 − e^(−x)) → 1", "$√(1 + x²e^{−2x}) / (1 − e^{−x}) → 1$"),
    ("e^(x(a + b)^(1/2))", "$e^{x(a + b)^{1/2}}$"),
    ("lim_(u→0) tan u / u", "$lim_{u→0} tan u / u$"),
    ("log_10 u + x^−1 + x^12", "$log_{10} u + x^{−1} + x^{12}$"),
    (r"\lim_{x\to0^-} x^2", r"$\lim_{x\to0^-} x^2$"),                  # already fine
    # an nth derivative is not a power; x^(2) is, and so is y^(2) unless it is applied to x
    ("x^(2) + y^(2) = 1", "$x^{2} + y^{2} = 1$"),
    ("y^(2)(0) + f^(2)(x) + y^(3)", "$y^{(2)}(0) + f^{(2)}(x) + y^{(3)}$"),
    ("y^(4) + f^(n)(x) + f^(n+1)(0)", "$y^{(4)} + f^{(n)}(x) + f^{(n+1)}(0)$"),
    (r"x^(2) + e^(n) + \log^(2) x", r"$x^{2} + e^{n} + \log^{2} x$"),
    ("e^-2x + e^−x² + 2^-n + x^-1", "$e^{-2x} + e^{−x²} + 2^{-n} + x^{-1}$"),
    ("e^(−x", "$e^(−x$"),                                              # never closed
    ("斜漸近線為 ______。", r"斜漸近線為 $\underline{\hspace{3em}}$。"),
])
def test_scripts_are_braced_for_katex(text, expected):
    assert to_markdown(text) == expected


def test_no_display_string_has_a_script_katex_would_cut_short():
    for s in all_display_strings(load_bank()):
        for math in re.findall(r"\$([^$]*)\$", to_markdown(s)):
            assert not re.search(r"[\^_]\(|[\^_]\d\d|___", math), math

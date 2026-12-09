"""The shared answer check: three-step equivalence, including answers to implicit differentiation."""
import pytest
import sympy as sp

from engine.sympy_check import equivalent, ns, same

x, y, a = ns["x"], ns["y"], ns["a"]


@pytest.mark.parametrize("ans, ref", [
    (sp.diff(sp.sin(x) ** 2, x), sp.sin(2 * x)),            # step 1: simplify
    (sp.diff(sp.log(sp.Abs(x)), x), 1 / x),
    (sp.sqrt(x ** 2), sp.Abs(x)),
    (sp.diff(a ** x, x), a ** x * sp.log(a)),              # a is positive
    (sp.asin(x / sp.sqrt(x ** 2 + 1)), sp.atan(x)),         # only the numeric step settles this
])
def test_equal(ans, ref):
    assert equivalent(ans, ref)


@pytest.mark.parametrize("ans, ref", [
    (2 * x, x ** 2),
    (sp.atan(x) + sp.atan(1 / x), sp.pi / 2),              # true only for x > 0
    (sp.diff(sp.exp(x ** 2), x), sp.exp(x ** 2)),          # chain rule: forgot the inner derivative
])
@pytest.mark.parametrize("seed", range(5))
def test_not_equal(ans, ref, seed):
    assert not equivalent(ans, ref, seed=seed)


@pytest.mark.parametrize("seed", range(5))
def test_implicit_answers_are_compared_on_the_curve(seed):
    # xy = 1: dy/dx = −y/x, which equals −y² on the curve but not as expressions
    assert equivalent(-y / x, -y ** 2, curve=x * y - 1, seed=seed)
    assert not equivalent(-y / x, -y ** 2, seed=seed)
    assert not equivalent(-x / y, -y ** 2, curve=x * y - 1, seed=seed)
    # x² + y² = 25: y″ = −25/y³, also written −(x² + y²)/y³
    assert equivalent(-25 / y ** 3, -(x ** 2 + y ** 2) / y ** 3, curve=x ** 2 + y ** 2 - 25, seed=seed)


def test_same_keeps_its_rules_for_tuples_and_infinities():
    assert same(sp.Tuple(1, sp.pi), sp.Tuple(1, sp.pi))
    assert not same(sp.Tuple(1, 2), sp.Tuple(1, 3))
    assert same(sp.oo, sp.oo) and not same(sp.oo, -sp.oo) and not same(sp.oo, sp.Integer(5))

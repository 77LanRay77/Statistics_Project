"""The shared answer check: three-step equivalence, including answers to implicit differentiation."""
import pytest
import sympy as sp

from engine.sympy_check import checks_something_else, check_untrusted, equivalent, evaluate, ns, part_of, same

x, y, a, n = ns["x"], ns["y"], ns["a"], ns["n"]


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


def test_sets_and_truth_values_are_compared_as_they_are():
    # Interval(0, 1) - Interval(0, 2) is a set difference: comparing it with 0 used to raise
    assert same(sp.Interval(0, 1), sp.Interval(0, 1))
    assert not same(sp.Interval(0, 1), sp.Interval(0, 2))
    assert not same(sp.FiniteSet(1, 2), sp.FiniteSet(1, 3))
    assert not same(sp.true, sp.false)
    ok, _ = evaluate("continuous_domain(log(x - 1), x, Reals)", "Interval.open(0, oo)")
    assert not ok


def test_a_check_can_name_the_curve():
    # x² + y² = 25: dy/dx = −x/y, also x·y/(x² − 25) on the curve
    assert not evaluate("-x/y", "x*y/(x**2 - 25)")[0]
    assert evaluate("-x/y", "x*y/(x**2 - 25)", curve="x**2 + y**2 - 25")[0]
    assert not evaluate("x/y", "x*y/(x**2 - 25)", curve="x**2 + y**2 - 25")[0]


def test_nth_derivative_formulas_are_compared_at_whole_n():
    # (-1)**n is complex at n = 0.5, so real n leave no usable point; whole n settle it
    assert equivalent((-1) ** n, sp.cos(sp.pi * n))
    assert equivalent((-1) ** (n + 1) * sp.factorial(n - 1) / x ** n,
                      -sp.cos(sp.pi * n) * sp.factorial(n - 1) / x ** n)
    assert not equivalent((-1) ** n, -sp.cos(sp.pi * n))
    # real n that disagree still decide: cos(2πn) is 1 only at whole n
    assert not equivalent(sp.cos(2 * sp.pi * n), sp.Integer(1))


def test_untrusted_oscillating_limit_is_a_mismatch_not_an_error():
    # Interval is not in SAFE_NAMES; the model can still reach a non-number through a limit
    assert check_untrusted("limit(sin(1/x), x, 0)", "0") == ("mismatch", "AccumBounds(-1, 1)")


def test_part_of_pairs_each_claimed_entry_with_a_different_gold_entry():
    assert part_of("(0, 0)", "(1, 1, 0, 0)")
    assert part_of("Tuple(1, 0)", "(1, 1, 0, 0)")
    assert part_of("1/2", "(sqrt(2)/2, 1/2)")
    assert part_of("(0, 1)", "(1, 1, 0, 0)")                                    # any order
    # shapes from the 12/11 evaluation: a tuple where we have a set, a one-element set in a
    # tuple, a few entries out of order
    assert part_of("Tuple(1 - sqrt(3)/3, 1 + sqrt(3)/3)", "FiniteSet(1 - sqrt(3)/3, 1 + sqrt(3)/3)")
    assert part_of("Tuple(20*sqrt(3)/3, 20*sqrt(6)/3)", "Tuple(FiniteSet(20*sqrt(3)/3), 20*sqrt(6)/3)")
    assert part_of("Tuple(log(6), 0)", "Tuple(-oo, -oo, log(6), 2, 0)")
    assert part_of("Tuple(6*sqrt(3), -6*sqrt(3))", "Tuple(2, 0, -6*sqrt(3), 6*sqrt(3), FiniteSet(0))")
    assert not part_of("(0, 0, 0)", "(1, 1, 0, 0)")    # an entry is used once
    assert not part_of("(1, 2)", "(1, 1, 0, 0)")       # a value that is not there
    assert not part_of("(1, 1, 0, 0, 0)", "(1, 1, 0, 0)")
    assert not part_of("Tuple(0, 30)", "Tuple(30, FiniteSet(6))")
    assert not part_of("0", "0")                      # gold is not a tuple: compared elsewhere
    assert not part_of("__import__('os')", "(0, 0)")  # unsafe text is never parsed


def test_a_check_of_f_prime_is_not_compared_with_an_interval():
    assert checks_something_else("-x**3*(x - 4)*exp(-x)", "Interval.open(0, 4)")
    assert not checks_something_else("Tuple(log(6), 0)", "Tuple(-oo, log(6), 0)")
    assert not checks_something_else("2*x", "2*x")    # both have x: compared as usual

"""SymPy answer checking, shared by scripts/verify_answers.py (trusted data files) and the
AI problem splitter (untrusted strings written by the model).

A check is a pair of strings: `expr` (what to compute, e.g. "limit(sin(3*x)/x, x, 0)") and
`expect` (the claimed answer, e.g. "3"). It passes when `equivalent(expr, expect)` (see there),
both are the same infinity, two tuples agree element by element, or two sets / truth values
are identical. An optional `curve` (implicit differentiation) is passed on to `equivalent`.
"""
import json
import random
import re
import subprocess
import sys

import sympy as sp

# Trusted namespace for our own data files: every public SymPy name plus real symbols.
ns = {name: getattr(sp, name) for name in dir(sp) if not name.startswith("_")}
ns.update({s: sp.Symbol(s, real=True) for s in "xyzthn"})
ns.update({"k": sp.Symbol("k", real=True), "a": sp.Symbol("a", positive=True)})
ns.update({name: getattr(sp.calculus.util, name)       # not exported at the top level
           for name in ("continuous_domain", "function_range", "periodicity")})


def _close(u, v, tol):
    return abs(u - v) <= tol * max(1, abs(u), abs(v))


def _value(e, point):
    """e at a point as a Python complex, or None where it is undefined or not real."""
    try:
        v = complex(e.subs(point).evalf())
    except (TypeError, ValueError, ZeroDivisionError):
        return None
    if v != v or abs(v) == float("inf") or abs(v.imag) > 1e-12 * max(1, abs(v)):
        return None
    return v.real


INDEX_NAMES = {"n", "k"}  # real symbols in ns, but usually integers (n-th derivative, k-th term)


def _random_point(symbols, rng, k, integer=False):
    """Attempt k: symbols that may be negative take the signs of k's bits, so a few attempts
    cover every sign combination (5 random signs once all came out positive).
    integer=True gives n and k whole values 1..7 instead."""
    point = {}
    for j, s in enumerate(symbols):
        if integer and s.name in INDEX_NAMES:
            point[s] = rng.randint(1, 7)
        else:
            point[s] = rng.uniform(0.2, 3) * (1 if s.is_positive or not (k >> j) & 1 else -1)
    return point


def _curve_point(curve, x, y, rng, k):
    """A random point on the curve `curve` = 0 (solved numerically for y), or None."""
    x0 = rng.uniform(0.2, 3) * (-1 if k & 1 else 1)
    for guess in (1, -1, 2, -2, 0.5, -0.5):
        try:
            y0 = sp.nsolve(curve.subs(x, x0), y, guess)
        except (ValueError, ZeroDivisionError, TypeError):
            continue
        if abs(sp.im(y0)) < 1e-12:
            return {x: x0, y: float(sp.re(y0))}
    return None


def _sample(ans, ref, free, curve, samples, tries, tol, seed, integer):
    """True / False after `samples` agreeing points or one disagreeing point;
    None when too few points were usable."""
    rng = random.Random(seed)
    if curve is not None:
        x, y = ns["x"], ns["y"]
        extra = [s for s in free if s not in (x, y)]
    good = 0
    for k in range(tries):
        if curve is None:
            point = _random_point(free, rng, k, integer)
        else:
            point = _curve_point(curve, x, y, rng, k)
            if point is None:
                continue
            point.update(_random_point(extra, rng, k >> 1, integer))
        a, b = _value(ans, point), _value(ref, point)
        if a is None or b is None:
            continue
        if not _close(a, b, tol):
            return False
        good += 1
        if good >= samples:
            return True
    return None


def equivalent(ans, ref, curve=None, samples=8, tries=30, tol=1e-9, seed=0):
    """Whether two expressions are equal, in three steps (the first that succeeds decides):
    1. simplify(ans - ref) == 0;  2. (ans - ref).equals(0);
    3. equal at `samples` random points where both are defined and real (for ln|x|, √(x²),
       inverse-trig branches that symbolic simplification can't settle). Relative tolerance
       `tol`, so a decimal written to 10 places counts as the exact value.
    `curve` (an expression in x and y, meaning curve = 0) is for implicit differentiation:
    answers in x and y are often equal only on the curve, so step 3 samples points on it.
    n and k are real symbols but usually indices: when real values of them give too few
    usable points (e.g. (-1)**n is complex at n = 0.5), step 3 is retried with whole n, k.
    Real points that disagree still decide "not equal", so cos(2*pi*n) never passes as 1.
    Not enough usable points counts as not equal."""
    ans, ref = sp.sympify(ans), sp.sympify(ref)
    diff = ans - ref
    try:
        if sp.simplify(diff) == 0 or diff.equals(0) is True:
            return True
    except (TypeError, ValueError, NotImplementedError):
        pass
    free = sorted(diff.free_symbols, key=str)
    result = _sample(ans, ref, free, curve, samples, tries, tol, seed, integer=False)
    if result is None and any(s.name in INDEX_NAMES for s in free):
        result = _sample(ans, ref, free, curve, samples, tries, tol, seed, integer=True)
    return bool(result)


def same(a, b, curve=None):
    # a Tuple with one entry is that entry: solve() returns a single solution bare
    a, b = (v[0] if isinstance(v, sp.Tuple) and len(v) == 1 else v for v in (a, b))
    if a == b:
        return True
    if isinstance(a, sp.Tuple) and isinstance(b, sp.Tuple):
        return len(a) == len(b) and all(same(x, y, curve) for x, y in zip(a, b))
    if isinstance(a, (sp.Set, sp.logic.boolalg.Boolean)) or \
            isinstance(b, (sp.Set, sp.logic.boolalg.Boolean)):
        return False  # sets and truth values: a - b would be a set difference, not 0
    if getattr(a, "is_infinite", False) or getattr(b, "is_infinite", False):
        return False  # different infinities (equal ones were caught by a == b)
    try:
        return equivalent(a, b, curve)
    except (TypeError, AttributeError):
        return False


def two_sided_limit(e, z, z0, dir=None):
    """sp.limit defaults to dir='+'. At a finite point with no direction given,
    compute both one-sided limits and refuse to answer when they differ."""
    if dir is not None or sp.sympify(z0).is_infinite:
        return sp.limit(e, z, z0, dir or "+")
    right, left = sp.limit(e, z, z0, "+"), sp.limit(e, z, z0, "-")
    if not same(right, left):
        raise ValueError(f"one-sided limits differ: + {right}, - {left}")
    return right


ns["limit"] = two_sided_limit


def subs(e, old, new):
    """Function form of e.subs(old, new): model-written checks may not use attribute access,
    so a value on a curve is written subs(subs(idiff(F, y, x), x, 6), y, 3)."""
    return sp.sympify(e).subs(old, new)


ns["subs"] = subs


def evaluate(expr, expect, namespace=ns, curve=None):
    """Return (passed, computed value as text). `curve` is a string like "x**2 + y**2 - 25"."""
    got = sp.sympify(expr, locals=namespace)
    if hasattr(got, "doit"):
        got = got.doit()
    exp = sp.sympify(expect, locals=namespace)
    if curve is not None:
        curve = sp.sympify(curve, locals=namespace)
    return same(got, exp, curve), str(got)


# ── Untrusted strings (from the model) ─────────────────────────────────────────
# sympify() evaluates Python, so a model-written string is only parsed when it is plain
# arithmetic over an allowlist of names. Anything else is rejected, never executed.
SAFE_NAMES = {
    "limit", "diff", "sqrt", "root", "cbrt", "Abs", "sign", "floor", "ceiling",
    "sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan", "acot",
    "sinh", "cosh", "tanh", "exp", "log", "ln", "pi", "E", "oo", "zoo", "nan",
    "Rational", "Tuple", "Max", "Min", "factorial", "idiff", "solve", "subs",
    "factor", "simplify", "expand",
    "x", "y", "z", "t", "h", "n", "k", "a",
}


def _solve(*args):
    """solve() for model-written checks: one solution as itself, several as a Tuple in
    increasing order (the expect side cannot write a list or a set)."""
    sols = list(sp.ordered(sp.solve(*args)))
    return sols[0] if len(sols) == 1 else sp.Tuple(*sols)


safe_ns = {name: ns[name] for name in SAFE_NAMES} | {"solve": _solve}
_SAFE_CHARS = re.compile(r"^[A-Za-z0-9_\s+\-*/^().,]*$")
_IDENT = re.compile(r"[A-Za-z_]\w*")


def is_safe(text):
    text = re.sub(r"'[+-]'", "", str(text))  # the only string allowed: a limit direction
    if len(text) > 300 or "__" in text or not _SAFE_CHARS.match(text):
        return False
    if re.search(r"[A-Za-z_)\]]\s*\.\s*[A-Za-z_]", text):  # attribute access
        return False
    return all(name in SAFE_NAMES for name in _IDENT.findall(text))


def _entries(v):
    """A value as a list of entries: a tuple's entries, or a finite set's elements; a
    one-element set inside a tuple counts as its element (solveset gives {6} for x = 6)."""
    if isinstance(v, sp.FiniteSet):
        return list(v.args)
    if isinstance(v, (sp.Tuple, tuple)):
        return [e.args[0] if isinstance(e, sp.FiniteSet) and len(e.args) == 1 else e for e in v]
    return [v]


def _matched(claimed, gold):
    """Can every claimed entry be paired with a different gold entry it equals?"""
    if not claimed:
        return True
    first, rest = claimed[0], claimed[1:]
    return any(same(first, g) and _matched(rest, gold[:i] + gold[i + 1:]) for i, g in enumerate(gold))


def implicit_curve(expr):
    """The F of the idiff(F, y, x, …) calls in `expr` (the curve is F = 0), or None when there
    is none or they differ. A y″ such as −1/y³ equals SymPy's result only on the curve."""
    curves = set()
    for m in re.finditer(r"\bidiff\s*\(", expr):
        depth = 0
        for i in range(m.end(), len(expr)):
            if expr[i] == "," and depth == 0:
                curves.add(re.sub(r"\s", "", expr[m.end():i]))
                break
            depth += (expr[i] == "(") - (expr[i] == ")")
    return curves.pop() if len(curves) == 1 else None


def part_of(claimed, gold):
    """Is the model-written value `claimed` part of our expect `gold`, a tuple or a finite set?
    Our checks often verify a tuple of intermediate values, e.g. (1, 1, 0, 0) for "continuous,
    and both one-sided derivatives are 0", while the model checks only the final answer, (0, 0),
    perhaps in another order or as a tuple where we have a set. Every claimed entry must equal
    a different gold entry."""
    if not is_safe(claimed):
        return False
    try:
        c, g = sp.sympify(claimed, locals=safe_ns), sp.sympify(gold, locals=ns)
    except Exception:  # noqa: BLE001 - unparsable text is not a part
        return False
    if not isinstance(g, (sp.Tuple, tuple, sp.FiniteSet)):
        return False
    c, g = _entries(c), _entries(g)
    return len(c) <= len(g) and _matched(c, g)


def checks_something_else(claimed, gold):
    """The model's value still has x in it (say f′(x)) while ours is a number, set or interval:
    it verified an intermediate step, so there is nothing to compare."""
    if not is_safe(claimed):
        return False
    try:
        c, g = sp.sympify(claimed, locals=safe_ns), sp.sympify(gold, locals=ns)
    except Exception:  # noqa: BLE001 - unparsable text cannot be compared either way
        return False
    x = ns["x"]
    return x in getattr(c, "free_symbols", set()) and x not in getattr(g, "free_symbols", set())


def check_untrusted(expr, expect, timeout=15):
    """Verify a model-written check. Returns (status, computed):
    status is "verified", "mismatch", "unsafe", "error" or "timeout".
    A check that uses idiff is compared on its own curve.
    Runs in a separate Python process because some SymPy limits never finish."""
    if not (is_safe(expr) and is_safe(expect)):
        return "unsafe", ""
    try:
        proc = subprocess.run([sys.executable, "-I", __file__], input=json.dumps([expr, expect]),
                              capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return "timeout", ""
    try:
        kind, passed, computed = json.loads(proc.stdout)
    except (ValueError, TypeError):
        return "error", proc.stderr[-300:]
    if kind == "error":
        return "error", computed
    return ("verified" if passed else "mismatch"), computed


if __name__ == "__main__":  # child process of check_untrusted: re-checks safety, then evaluates
    expr, expect = json.load(sys.stdin)
    try:
        if not (is_safe(expr) and is_safe(expect)):
            raise ValueError("unsafe expression")
        print(json.dumps(["ok", *evaluate(expr, expect, safe_ns, implicit_curve(expr))]))
    except Exception as e:  # noqa: BLE001 - any SymPy failure means "not verified"
        print(json.dumps(["error", False, f"{type(e).__name__}: {e}"]))

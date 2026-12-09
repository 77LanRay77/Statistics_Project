"""SymPy answer checking, shared by scripts/verify_answers.py (trusted data files) and the
AI problem splitter (untrusted strings written by the model).

A check is a pair of strings: `expr` (what to compute, e.g. "limit(sin(3*x)/x, x, 0)") and
`expect` (the claimed answer, e.g. "3"). It passes when simplify(expr - expect) == 0, both are
the same infinity, or two tuples agree element by element.
"""
import json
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


def same(a, b):
    if a == b:
        return True
    if isinstance(a, sp.Tuple) and isinstance(b, sp.Tuple):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    try:
        return sp.simplify(a - b) == 0
    except TypeError:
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


def evaluate(expr, expect, namespace=ns):
    """Return (passed, computed value as text)."""
    got = sp.sympify(expr, locals=namespace)
    if hasattr(got, "doit"):
        got = got.doit()
    exp = sp.sympify(expect, locals=namespace)
    return same(got, exp), str(got)


# ── Untrusted strings (from the model) ─────────────────────────────────────────
# sympify() evaluates Python, so a model-written string is only parsed when it is plain
# arithmetic over an allowlist of names. Anything else is rejected, never executed.
SAFE_NAMES = {
    "limit", "diff", "sqrt", "root", "cbrt", "Abs", "sign", "floor", "ceiling",
    "sin", "cos", "tan", "cot", "sec", "csc", "asin", "acos", "atan", "acot",
    "sinh", "cosh", "tanh", "exp", "log", "ln", "pi", "E", "oo", "zoo", "nan",
    "Rational", "Tuple", "Max", "Min", "factorial",
    "x", "y", "z", "t", "h", "n", "k", "a",
}
safe_ns = {name: ns[name] for name in SAFE_NAMES}
_SAFE_CHARS = re.compile(r"^[A-Za-z0-9_\s+\-*/^().,]*$")
_IDENT = re.compile(r"[A-Za-z_]\w*")


def is_safe(text):
    text = re.sub(r"'[+-]'", "", str(text))  # the only string allowed: a limit direction
    if len(text) > 300 or "__" in text or not _SAFE_CHARS.match(text):
        return False
    if re.search(r"[A-Za-z_)\]]\s*\.\s*[A-Za-z_]", text):  # attribute access
        return False
    return all(name in SAFE_NAMES for name in _IDENT.findall(text))


def check_untrusted(expr, expect, timeout=15):
    """Verify a model-written check. Returns (status, computed):
    status is "verified", "mismatch", "unsafe", "error" or "timeout".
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
        print(json.dumps(["ok", *evaluate(expr, expect, safe_ns)]))
    except Exception as e:  # noqa: BLE001 - any SymPy failure means "not verified"
        print(json.dumps(["error", False, f"{type(e).__name__}: {e}"]))

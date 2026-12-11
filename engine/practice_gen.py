"""Three-tier practice items, generated from templates with random numbers.

Tiers (PROJECT.md 系統流程 4):
  1 模仿    the same form as the lesson's worked example, new numbers (the example stays on screen)
  2 換情境  the same skill in a different surface form
  3 獨立    any form of the node, no hint; mastery is judged on these

Every template returns the correct answer and wrong answers built from the node's
misconceptions, each with a reason (`why`) and, when the error really belongs to another
node, `points_to` (as in probe_items.yaml). Answers are computed with SymPy, and where the
answer is a number or an expression the item carries a `check` that recomputes it
independently (tests/test_practice.py runs every check over many seeds).

generate(node, tier, seed) is deterministic: the same seed gives the same item.
"""
import decimal
import random
import re

import sympy as sp

from engine.sympy_check import same

x, h, t = (sp.Symbol(s, real=True) for s in "xht")
TIER_NAMES = {1: "模仿", 2: "換情境", 3: "獨立"}
LETTERS = "ABCD"
DNE = "極限不存在"


class Retry(Exception):
    """The numbers drawn made a degenerate item (two choices coincide): draw again."""


# ── small helpers ──────────────────────────────────────────────────

def L(e):
    """LaTeX in Taiwanese textbook style: ln x, tan⁻¹ x."""
    return e if isinstance(e, str) else sp.latex(e, ln_notation=True, inv_trig_style="power")


def ri(r, lo, hi, exclude=(0,)):
    """Random integer in [lo, hi], not in exclude (0 by default)."""
    return r.choice([v for v in range(lo, hi + 1) if v not in exclude])


def distinct(r, k, lo, hi, exclude=(0,)):
    return r.sample([v for v in range(lo, hi + 1) if v not in exclude], k)


def lim(expr, at, side="", var=x):
    """LaTeX of a limit, e.g. \\lim_{x \\to 2^{-}} f."""
    to = L(at)
    if side:
        to = f"({to})^{{{side}}}" if str(at).startswith("-") else f"{to}^{{{side}}}"
    body = f"\\left({L(expr)}\\right)" if isinstance(expr, sp.Add) else L(expr)
    return f"\\lim_{{{L(var)} \\to {to}}} {body}"


def lim_check(expr, at, side=None, var="x"):
    d = f", '{side}'" if side else ""
    return f"limit({expr}, {var}, {at}{d})"


def check(expr, expect):
    return {"expr": str(expr), "expect": str(expect)}


def both_sides(expr, at, left, right):
    """Check for a limit that does not exist: the two one-sided limits differ."""
    return check(f"Tuple({lim_check(expr, at, '-')}, {lim_check(expr, at, '+')})",
                 f"Tuple({left}, {right})")


def sgn_word(v, pos, neg):
    return f"{pos} {v}" if v > 0 else f"{neg} {-v}"


def cases(p, q, c, left_op="<", right_op="\\ge"):
    return (f"f(x) = \\begin{{cases}} {L(p)}, & x {left_op} {L(c)} \\\\ "
            f"{L(q)}, & x {right_op} {L(c)} \\end{{cases}}")


def W(value, why, points_to=None):
    return (value, why, points_to)


def Q(statement, right, wrongs, explain, chk=None):
    return {"statement": statement, "right": right, "wrongs": wrongs, "explain": explain, "check": chk}


# ── assembling an item ─────────────────────────────────────────────

def _equal(a, b):
    """A wrong option equal to the right one (or another option) is dropped. SymPy values use
    the same three-step check as the answer verification, so ln|x| vs ½ln(x²) count as equal."""
    if isinstance(a, sp.Basic) and isinstance(b, sp.Basic):
        return same(a, b)
    return L(a).replace(" ", "") == L(b).replace(" ", "")


def _build(node, tier, raw, rng, seed):
    right = raw["right"]
    wrongs = []
    for value, why, points_to in raw["wrongs"]:
        if _equal(value, right):
            # The mistake gives the right answer here, so a student who makes it would be
            # marked correct and the item could not detect it: draw other numbers instead.
            raise Retry
        if any(_equal(value, w[0]) for w in wrongs):
            continue
        wrongs.append((value, why, points_to))
    if len(wrongs) < 2:
        raise Retry
    wrongs = rng.sample(wrongs, min(3, len(wrongs)))
    options = [(right, None, None)] + wrongs
    rng.shuffle(options)
    choices = {k: L(o[0]) for k, o in zip(LETTERS, options)}
    if len(set(choices.values())) < len(choices):
        raise Retry
    answer = next(k for k, o in zip(LETTERS, options) if o[1] is None)
    distractors = {}
    for k, (_, why, points_to) in zip(LETTERS, options):
        if why is not None:
            distractors[k] = {"why": why, **({"points_to": points_to} if points_to else {})}
    item = {"id": f"GEN-{node}-{tier}-{seed}", "node": node, "kind": "應用", "tier": tier,
            "format": "單選", "statement": raw["statement"], "choices": choices, "answer": answer,
            "distractors": distractors, "explain": raw["explain"]}
    if raw.get("check"):
        item["check"] = raw["check"]
    return item


def generate(node, tier, seed):
    """A practice item for a node at tier 1, 2 or 3."""
    rng = random.Random(f"{node}-{tier}-{seed}")
    forms = FORMS[node]
    pool = forms[:1] if tier == 1 else forms[1:2] if tier == 2 else forms
    for _ in range(100):
        try:
            return _build(node, tier, rng.choice(pool)(rng), rng, seed)
        except Retry:
            continue
    raise RuntimeError(f"no valid item for {node} tier {tier} seed {seed}")


# ═════════════ 先備層 ═════════════

def P01a_add(r):
    a, b = distinct(r, 2, -5, 5)
    lhs = 1 / (x + a) + 1 / (x + b)
    right = (2 * x + a + b) / ((x + a) * (x + b))
    return Q(f"化簡 {L(1 / (x + a))} + {L(1 / (x + b))}", right,
             [W(2 / (2 * x + a + b), "分子、分母分別相加"),
              W(2 / ((x + a) * (x + b)), "分母相乘了，但分子沒有乘上對方的分母"),
              W((a + b) / ((x + a) * (x + b)), "通分時分子漏了 x 項")],
             "先通分：公分母是兩個分母的乘積，分子各乘上對方的分母再相加。", check(lhs, right))


def P01a_sub(r):
    a = ri(r, -6, 6)
    lhs = 1 / x - 1 / (x + a)
    right = a / (x * (x + a))
    return Q(f"化簡 {L(1 / x)} - {L(1 / (x + a))}", right,
             [W(-a / (x * (x + a)), "分子相減的順序弄反"),
              W(sp.Integer(0), "分子、分母分別相減，得到 0 / (−a)"),
              W((2 * x + a) / (x * (x + a)), "把減號當成加號")],
             "通分後分子是 (x + a) − x = a。", check(lhs, right))


def P01a_complex(r):
    k = ri(r, 1, 5)
    lhs = (k / (x + h) - k / x) / h
    right = -k / (x * (x + h))
    return Q(f"化簡繁分式 \\frac{{\\frac{{{k}}}{{x+h}}-\\frac{{{k}}}{{x}}}}{{h}}（h ≠ 0）", right,
             [W(k / (x * (x + h)), "分子通分時符號弄反：k·x − k(x + h) = −kh"),
              W(-k * h ** 2 / (x * (x + h)), "除以 h 時改成乘以 h"),
              W(-k / x ** 2, "還沒化簡就先讓 h = 0")],
             "分子通分得 −kh / (x(x+h))，再除以 h（乘 1/h）消去 h。", check(lhs, right))


def P01b_below(r):
    a = ri(r, -6, 6)
    right = a - x
    return Q(f"當 x < {a} 時，|{L(x - a)}| 等於什麼？", right,
             [W(x - a, "忘了裡面是負數時要變號"),
              W(-x - a, "只把 x 變號，沒有把整個式子變號"),
              W(x + a, "把絕對值當成把負號改成正號")],
             f"x < {a} 時 {L(x - a)} < 0，所以要加負號：−({L(x - a)}) = {L(a - x)}。",
             check(f"Abs({x - a}).subs(x, {a - 3}) - ({right}).subs(x, {a - 3})", 0))


def P01b_above(r):
    a = ri(r, -6, 6)
    right = x - a
    return Q(f"當 x > {a} 時，|{L(a - x)}| 等於什麼？", right,
             [W(a - x, "沒注意到裡面在 x > a 時是負的"),
              W(a + x, "把絕對值當成把負號改成正號"),
              W(-x - a, "只把一部分變號")],
             f"x > {a} 時 {L(a - x)} < 0，所以 |{L(a - x)}| = {L(x - a)}。",
             check(f"Abs({a - x}).subs(x, {a + 3}) - ({right}).subs(x, {a + 3})", 0))


def P01b_ratio(r):
    k = ri(r, 1, 6)
    return Q(f"當 x < 0 時，{L(sp.Abs(k * x) / x)} 等於多少？", sp.Integer(-k),
             [W(sp.Integer(k), "把 |kx| 當成 kx 直接約掉"),
              W(sp.Integer(0), "以為絕對值會讓分子變成 0"),
              W("沒有定義", "以為有絕對值就無法化簡")],
             f"x < 0 時 |{k}x| = −{k}x，所以結果是 −{k}。",
             check(f"(Abs({k}*x)/x).subs(x, -2)", -k))


def P02a_square_diff(r):
    k = ri(r, -6, 6)
    lhs = (x + k) ** 2 - x ** 2
    right = sp.expand(lhs)
    return Q(f"展開並化簡 {L((x + k) ** 2)} - x^{{2}}", right,
             [W(sp.Integer(k ** 2), "把 (a + b)² 寫成 a² + b²，漏了 2ab"),
              W(2 * k * x, "漏了最後一項 b²"),
              W(k * x + k ** 2, "中間項忘了乘 2")],
             "(a + b)² = a² + 2ab + b²，減去 x² 之後剩 2ab + b²。", check(sp.expand(lhs), right))


def P02a_conjugate(r):
    c = ri(r, 2, 9)
    right = x - c ** 2
    return Q(f"(\\sqrt{{x}}-{c})(\\sqrt{{x}}+{c})（x > 0）等於什麼？", right,
             [W(x + c ** 2, "平方差的符號弄反"),
              W(x - c, "後項忘了平方"),
              W(x ** 2 - c ** 2, "把 √x 平方寫成 x²")],
             "(a − b)(a + b) = a² − b²，(√x)² = x。",
             check(f"expand((sqrt(x) - {c})*(sqrt(x) + {c})).subs(x, 7)", right.subs(x, 7)))


def P02a_binomial(r):
    a, k = ri(r, 2, 4), ri(r, -5, 5)
    right = sp.expand((a * x - k) ** 2)
    return Q(f"展開 {L((a * x - k) ** 2)}", right,
             [W(a ** 2 * x ** 2 + k ** 2, "漏了中間項 −2ab"),
              W(a * x ** 2 - 2 * a * k * x + k ** 2, "(ax)² 只把 x 平方，忘了係數也要平方"),
              W(a ** 2 * x ** 2 - a * k * x + k ** 2, "中間項忘了乘 2")],
             "(a − b)² = a² − 2ab + b²，其中 a 是整個 " + f"{a}x。", check(sp.expand((a * x - k) ** 2), right))


def P02b_quadratic(r):
    p, q = distinct(r, 2, -6, 6)
    poly = sp.expand((x - p) * (x - q))
    return Q(f"因式分解 {L(poly)}", (x - p) * (x - q),
             [W((x + p) * (x + q), "兩個因式的常數都變號"),
              W((x - p) * (x + q), "只有一個因式的符號對"),
              W((x + p) * (x - q), "只有一個因式的符號對")],
             "找兩個數，乘積是常數項、和是一次項係數的相反數。",
             check(f"expand({(x - p) * (x - q)}) - ({poly})", 0))


def P02b_squares(r):
    a, b = ri(r, 1, 4), ri(r, 1, 9)
    if sp.gcd(a, b) != 1:
        raise Retry
    poly = a ** 2 * x ** 2 - b ** 2
    right = (a * x - b) * (a * x + b)
    return Q(f"因式分解 {L(poly)}", right,
             [W((a * x - b) ** 2, "以為平方差可以寫成 (A − B)²"),
              W((a * x + b) ** 2, "以為平方差可以寫成 (A + B)²"),
              W((a ** 2 * x - b) * (x + b), "沒看出 " + f"{a ** 2}x² 是 ({a}x)²")],
             "A² − B² = (A − B)(A + B)。", check(f"expand({right}) - ({poly})", 0))


def P02b_cube(r):
    c = ri(r, 1, 4)
    poly = x ** 3 - c ** 3
    right = (x - c) * (x ** 2 + c * x + c ** 2)
    return Q(f"因式分解 {L(poly)}", right,
             [W((x - c) * (x ** 2 - c * x + c ** 2), "第二個因式的中間項符號錯（那是立方和的公式）"),
              W((x - c) ** 3, "把 a³ − b³ 當成 (a − b)³"),
              W((x - c) * (x ** 2 + c ** 2), "漏了中間項 ab")],
             "a³ − b³ = (a − b)(a² + ab + b²)。", check(f"expand({right}) - ({poly})", 0))


def P02c_basic(r):
    c = ri(r, -6, 6)
    expr = (x ** 2 - c ** 2) / (x - c)
    return Q(f"化簡 {L(expr)}，正確的寫法是？", f"x {'+' if c > 0 else '-'} {abs(c)}，x \\neq {c}",
             [W(f"{L(x + c)}，不需要附加條件", "約分後忘了保留原式的限制 x ≠ c"),
              W(f"{L(x - c)}，x \\neq {c}", "平方差分解錯，約掉了錯的因式", "P02b"),
              W(f"{L(x + c)}，x \\neq {-c}", "限制條件寫成約分後的式子為 0 的點")],
             "先分解成 (x − c)(x + c) 再約分；原式在 x = c 沒有定義，化簡後仍要保留 x ≠ c。",
             check(f"cancel({expr})", x + c))


def P02c_quadratics(r):
    p, q, s = distinct(r, 3, -5, 5)
    num, den = sp.expand((x - p) * (x - q)), sp.expand((x - p) * (x - s))
    rest = L((x - q) / (x - s))
    return Q(f"化簡 {L(num / den)}，正確的寫法是？", f"{rest}，x \\neq {p}, {s}",
             [W(f"{rest}，x \\neq {s}", "約掉 (x − p) 後忘了保留 x ≠ p"),
              W(f"{L((x + q) / (x + s))}，x \\neq {p}, {s}", "因式分解時符號錯", "P02b"),
              W(f"{L(sp.Rational(q, s) if s else 0)}", "把每一項的 x 都約掉")],
             "分子分母都先因式分解，約掉共同因式 (x − p)，原式的限制 x ≠ p 與 x ≠ s 都要保留。",
             check(f"cancel(({num})/({den}))", (x - q) / (x - s)))


def P02c_split(r):
    k = ri(r, -6, 6)
    expr = (x + k) / x
    return Q(f"{L(expr)}（x ≠ 0）可以怎麼化簡？", 1 + sp.Integer(k) / x,
             [W(sp.Integer(1 + k), "把 x 和分子的 x 約掉，但 x 只是其中一項"),
              W(sp.Integer(k), "把分子分母的 x 直接劃掉"),
              W("無法化簡", "不知道可以把分子拆成兩項分別除以 x")],
             "約分只能約「因式」，這裡要把分子拆開：(x + k)/x = 1 + k/x。",
             check(f"simplify(({expr}) - (1 + {k}/x))", 0))


def P02d_cubic(r):
    c, p, q = ri(r, -3, 3), ri(r, -4, 4, ()), ri(r, -5, 5, ())
    num = x ** 3 + p * x + q
    quo, rem = sp.div(num, x - c, x)
    quo2, rem2 = sp.div(num, x + c, x)
    if rem == 0:
        raise Retry
    ans = lambda Qx, R: f"商 {L(Qx)}，餘 {L(R)}"
    return Q(f"計算 ({L(num)}) ÷ ({L(x - c)})", ans(quo, rem),
             [W(ans(quo2, rem2), f"綜合除法用了 {-c} 而不是 {c}"),
              W(ans(quo, -rem), "餘式的符號弄錯"),
              W(ans(sp.div(x ** 3 + p * x ** 2 + q, x - c, x)[0], sp.div(x ** 3 + p * x ** 2 + q, x - c, x)[1]),
                "被除式缺 x² 項時沒有補 0，係數錯位")],
             "被除式缺的次方要補 0（x³ + 0x² + …），再做長除法或綜合除法。",
             check(f"Tuple(*div({num}, {x - c}, x))", f"Tuple({quo}, {rem})"))


def P02d_mixed(r):
    b, c, d = ri(r, -5, 5, ()), ri(r, -6, 6, ()), ri(r, -4, 4)
    num = x ** 2 + b * x + c
    quo, rem = sp.div(num, x + d, x)
    if rem == 0:
        raise Retry
    right = sp.Add(quo, rem / (x + d), evaluate=False)
    quo2, rem2 = sp.div(num, x - d, x)
    return Q(f"把 {L(num / (x + d))} 寫成「商式 + 餘式/除式」", right,
             [W(sp.Add(quo, rem, evaluate=False), "餘式忘了除以除式"),
              W(sp.Add(quo2, rem2 / (x + d), evaluate=False), f"綜合除法用了 {d} 而不是 {-d}"),
              W(sp.Add(x, rem / (x + d), evaluate=False), "商式只寫了最高次項")],
             "被除式 = 除式 × 商式 + 餘式，所以分式 = 商式 + 餘式/除式。",
             check(f"simplify(({num})/({x + d}) - ({quo}) - ({rem})/({x + d}))", 0))


def P02d_quadratic_divisor(r):
    a, b, c = ri(r, 1, 4), ri(r, -5, 5), ri(r, -5, 5, ())
    if b == a:
        raise Retry
    num = a * x ** 3 + b * x + c
    quo, rem = sp.div(num, x ** 2 + 1, x)
    ans = lambda Qx, R: f"商 {L(Qx)}，餘 {L(R)}"
    return Q(f"計算 ({L(num)}) ÷ (x^{{2}} + 1)", ans(quo, rem),
             [W(ans(quo, b * x + c), f"忘了減去 {a}x·(x² + 1) 中的 {a}x"),
              W(ans(a * x + b, sp.Integer(c)), "把 bx 也放進商式"),
              W(ans(a * x ** 2, rem), "商式的次數算錯")],
             "除式是二次，商式就是 3 − 2 = 1 次；被除式補 0x²，再逐項相減。",
             check(f"Tuple(*div({num}, x**2 + 1, x))", f"Tuple({quo}, {rem})"))


def P03a_factor(r):
    a, b = ri(r, 2, 5), ri(r, 1, 9)
    bx = "x" if b == 1 else f"{b}x"
    right = f"x\\sqrt{{{a ** 2}+\\frac{{{b}}}{{x}}}}"
    return Q(f"x > 0 時，把 \\sqrt{{{a ** 2}x^{{2}}+{bx}}} 提出 x，結果是？", right,
             [W(f"x\\sqrt{{{a ** 2}+{bx}}}", "提出 x 時沒有把每一項都除以 x²"),
              W(f"{a}x+\\sqrt{{{bx}}}", "把根號拆成兩項的根號相加"),
              W(f"x^{{2}}\\sqrt{{{a ** 2}+\\frac{{{b}}}{{x}}}}", "從根號提出 x² 時忘了開根號")],
             "√(x²·(a² + b/x)) = √(x²)·√(a² + b/x)，x > 0 時 √(x²) = x。",
             check(f"(sqrt({a ** 2}*x**2 + {b}*x) - x*sqrt({a ** 2} + {b}/x)).subs(x, 5)", 0))


def P03a_fractional(r):
    p, q = r.choice([(3, 2), (2, 3), (5, 2), (1, 3), (3, 4), (4, 3), (5, 3), (1, 4)])
    root = (lambda inner: f"\\sqrt{{{inner}}}" if q == 2 else f"\\sqrt[{q}]{{{inner}}}")
    power = lambda e: "x" if e == 1 else f"x^{{{e}}}"
    wrong_root = (f"\\sqrt{{{power(q)}}}" if p == 2 else f"\\sqrt[{p}]{{{power(q)}}}") if p > 1 else power(q)
    return Q(f"x^{{{p}/{q}}}（x > 0）等於下列哪一個？", root(power(p)),
             [W(wrong_root, "分數指數的分子、分母對調"),
              W(f"\\frac{{{power(p)}}}{{{q}}}", "把分數指數當成除法"),
              W(f"\\frac{{{p}x}}{{{q}}}", "把指數當成係數")],
             "x^{m/n} = \\sqrt[n]{x^m}：分母是根號的次數，分子是次方。",
             check(f"3**Rational({p}, {q}) - root(3**{p}, {q})", 0))


def P03a_negative(r):
    m = ri(r, 1, 3)
    den = ("x" if m == 1 else f"x^{{{m}}}") + "\\sqrt{x}"
    e = sp.Rational(-(2 * m + 1), 2)
    return Q(f"\\frac{{1}}{{{den}}}（x > 0）寫成 x 的次方是？", x ** e,
             [W(x ** (-e), "移到分母的次方要變號"),
              W(x ** sp.Rational(-1, 2), "只看根號，忘了乘上 x 的次方"),
              W(x ** (-m * sp.Rational(1, 2)), "把相乘的次方相乘而不是相加")],
             "同底相乘指數相加：x^m · x^{1/2} = x^{m+1/2}，在分母就變成負的次方。",
             check(f"(1/(x**{m}*sqrt(x)) - x**({e})).subs(x, 4)", 0))


def P03b_pull(r):
    a, c = ri(r, 2, 5), ri(r, 1, 9)
    root = f"\\sqrt{{{a * a}+\\frac{{{c}}}{{x^{{2}}}}}}"
    return Q(f"x < 0 時，把 \\sqrt{{{a * a}x^{{2}}+{c}}} 的 x 提出根號外，會變成什麼？", f"-x{root}",
             [W(f"x{root}", "把 √(x²) 當成 x，x < 0 時應該是 −x"),
              W(-x * sp.sqrt(a * a + c), f"提出 x² 後，常數項 {c} 忘了除以 x²"),
              W(a * x + sp.sqrt(c), "把 √(a + b) 拆成 √a + √b")],
             f"√({a * a}x² + {c}) = √(x²)·√({a * a} + {c}/x²) = |x|·√({a * a} + {c}/x²)，x < 0 時 |x| = −x。",
             check(f"(sqrt({a * a}*x**2 + {c}) + x*sqrt({a * a} + {c}/x**2)).subs(x, -3)", 0))


def P03b_abs(r):
    c = ri(r, -6, 6)
    return Q(f"\\sqrt{{{L((x - c) ** 2)}}} 等於什麼？（x 是任意實數）", sp.Abs(x - c),
             [W(x - c, "以為 √(A²) = A，忘了 A 可能是負的"),
              W(c - x, "以為一定要變號"),
              W(f"\\pm({L(x - c)})", "以為根號會有正負兩個值")],
             "√(A²) = |A|：根號的值一定 ≥ 0。",
             check(f"sqrt(({x - c})**2).subs(x, {c - 3})", 3))


def P03b_negative(r):
    k = ri(r, 2, 6)
    return Q(f"x < 0 時，\\sqrt{{{k ** 2}x^{{2}}}} 化簡是？", -k * x,
             [W(k * x, "把 √(x²) 當成 x，結果是負數，但根號不可能是負的"),
              W(k ** 2 * x, "係數忘了開根號"),
              W(f"\\pm {k}x", "以為根號會有正負兩個值")],
             f"√({k ** 2}x²) = {k}|x|，x < 0 時 |x| = −x。",
             check(f"sqrt({k ** 2}*x**2).subs(x, -2)", 2 * k))


def P03c_numerator(r):
    c = ri(r, 1, 5)
    right = f"\\frac{{1}}{{\\sqrt{{x+{c * c}}}+{c}}}"
    return Q(f"化簡 \\frac{{\\sqrt{{x+{c * c}}}-{c}}}{{x}}（x ≠ 0），消去分子的根號差", right,
             [W(f"\\frac{{1}}{{\\sqrt{{x+{c * c}}}-{c}}}", "乘的共軛式符號錯，分母應該是「加」"),
              W(f"\\frac{{1}}{{{2 * c}}}", "直接讓 x = 0，這是求極限，不是化簡"),
              W(f"\\frac{{\\sqrt{{x+{c * c}}}+{c}}}{{x}}", "只把減號改成加號，沒有分子分母同乘")],
             "分子分母同乘共軛式 √(x + c²) + c，分子變成 (x + c²) − c² = x，再和分母的 x 約掉。",
             check(f"((sqrt(x + {c * c}) - {c})/x - 1/(sqrt(x + {c * c}) + {c})).subs(x, 5)", 0))


def P03c_denominator(r):
    c = ri(r, 2, 6)
    return Q(f"化簡 \\frac{{x-{c * c}}}{{\\sqrt{{x}}-{c}}}（x ≥ 0，x ≠ {c * c}）", f"\\sqrt{{x}}+{c}",
             [W(f"\\sqrt{{x}}-{c}", "共軛式的符號弄反"),
              W(f"x+{c}", "把 √x 當成 x"),
              W(f"\\frac{{1}}{{\\sqrt{{x}}+{c}}}", "分子分母弄反")],
             f"x − {c * c} = (√x − {c})(√x + {c})，約掉 √x − {c}。",
             check(f"((x - {c * c})/(sqrt(x) - {c}) - (sqrt(x) + {c})).subs(x, 7)", 0))


def P03c_difference(r):
    k = ri(r, 1, 5)
    right = f"\\frac{{{k}}}{{\\sqrt{{x+{k}h}}+\\sqrt{{x}}}}"
    kh = "h" if k == 1 else f"{k}h"
    return Q(f"化簡 \\frac{{\\sqrt{{x+{kh}}}-\\sqrt{{x}}}}{{h}}（h ≠ 0）", right.replace(f"{k}h", kh),
             [W(f"\\frac{{{k}}}{{\\sqrt{{x+{kh}}}-\\sqrt{{x}}}}", "共軛式的符號弄反"),
              W(f"\\frac{{{k}}}{{2\\sqrt{{x}}}}", "讓 h = 0，那是極限，不是化簡"),
              W(f"\\frac{{{kh}}}{{\\sqrt{{x+{kh}}}+\\sqrt{{x}}}}", "分子的 h 沒有和分母的 h 約掉")],
             f"同乘 √(x + {kh}) + √x，分子變成 (x + {kh}) − x = {kh}，再約掉 h。",
             check(f"((sqrt(x + {k}*h) - sqrt(x))/h - {k}/(sqrt(x + {k}*h) + sqrt(x))).subs({{x: 3, h: 2}})", 0))


def P04b_quadratic(r):
    p, q = sorted(distinct(r, 2, -6, 6, ()))
    poly = sp.expand((x - p) * (x - q))
    return Q(f"解不等式 {L(poly)} < 0", f"{p} < x < {q}",
             [W(f"x < {p} 或 x > {q}", "開口向上的拋物線，小於 0 的部分在兩根之間"),
              W(f"x < {q}", "只看了其中一個因式"),
              W(f"x > {p}", "只看了其中一個因式")],
             f"分界點 {p}、{q}；拋物線開口向上，兩根之間的值是負的。",
             check(f"solveset({poly} < 0, x, Reals)", f"Interval.open({p}, {q})"))


def P04b_negative(r):
    a, b = ri(r, 2, 5), ri(r, -9, 9)
    bound = sp.Rational(b, a)
    return Q(f"解不等式 {L(-a * x + b)} > 0", f"x < {L(bound)}",
             [W(f"x > {L(bound)}", "兩邊同除以負數時忘了變號"),
              W(f"x < {L(-bound)}", "移項時符號錯"),
              W(f"x > {L(-bound)}", "移項和除以負數都出錯")],
             "兩邊同除以負數，不等號要反向。",
             check(f"solveset({-a * x + b} > 0, x, Reals)", f"Interval.open(-oo, {bound})"))


def P04b_rational(r):
    p, q = sorted(distinct(r, 2, -5, 5, ()))
    expr = (x - p) / (x - q)
    return Q(f"解不等式 {L(expr)} \\ge 0", f"x \\le {p} 或 x > {q}",
             [W(f"x \\le {p} 或 x \\ge {q}", f"x = {q} 會讓分母為 0，不能取"),
              W(f"{p} \\le x < {q}", "正負判斷反了"),
              W(f"x \\ge {p}", "直接把分母乘過去，忘了分母可能是負的")],
             "用分界點把數線分段，逐段判斷正負；分母為 0 的點不能取。",
             check(f"solveset(({expr}) >= 0, x, Reals)",
                   f"Union(Interval(-oo, {p}), Interval.open({q}, oo))"))


def P05a_shift(r):
    a, b = ri(r, 1, 4), ri(r, -5, 5)
    f = a * x ** 2 + b * x
    right = sp.expand(f.subs(x, x + h))
    return Q(f"f(x) = {L(f)}，求 f(x + h)", right,
             [W(f + h, "把 f(x + h) 當成 f(x) + h"),
              W(a * x ** 2 + a * h ** 2 + b * x + b * h, "(x + h)² 寫成 x² + h²"),
              W(sp.expand(a * (x + h) ** 2) + b * x, "只代換了第一個 x")],
             "把 x 全部換成 (x + h)，再展開。", check(f"expand(({f}).subs(x, x + h))", right))


def P05a_scale(r):
    k, c = ri(r, 2, 3), ri(r, 1, 6)
    f = x ** 2 - c * x
    right = sp.expand(f.subs(x, k * t))
    return Q(f"f(x) = {L(f)}，求 f({k}t)", right,
             [W(k * t ** 2 - c * k * t, f"({k}t)² 只把 t 平方"),
              W(sp.expand(k * (t ** 2 - c * t)), "把 f(kt) 當成 k·f(t)"),
              W(k ** 2 * t ** 2 - c * t, "只代換了第一個 x")],
             f"每個 x 都換成 ({k}t)，(kt)² = k²t²。", check(f"expand(({f}).subs(x, {k}*t))", right))


def P05a_reciprocal(r):
    k = ri(r, 1, 6)
    lhs = k / (x + h) - k / x
    right = -k * h / (x * (x + h))
    return Q(f"f(x) = {L(k / x)}，求 f(x + h) − f(x) 並化成單一分式", right,
             [W(sp.Integer(k) / h, "把 f(x + h) 當成 f(x) + f(h)"),
              W(-k / (x * (x + h)), "通分後分子漏了 h"),
              W(k * h / (x * (x + h)), "通分後分子的符號弄反")],
             f"{k}/(x + h) − {k}/x 通分：分子 {k}x − {k}(x + h) = −{k}h。", check(lhs, right))


def P05b_sqrt_frac(r):
    c = ri(r, -4, 6)
    d = ri(r, -6, 6, (0, -c))
    if -d >= c:
        raise Retry
    expr = sp.sqrt(c - x) / (x + d)
    return Q(f"f(x) = {L(expr)} 的定義域是？", f"x \\le {c} 且 x \\neq {-d}",
             [W(f"x \\le {c}", "忘了分母不能為 0"),
              W(f"x \\ge {c} 且 x \\neq {-d}", "根號內 ≥ 0 解錯方向"),
              W(f"x < {c} 且 x \\neq {-d}", "以為根號內不能等於 0")],
             "根號內 ≥ 0、分母 ≠ 0，兩個條件都要。",
             check(f"continuous_domain({expr}, x, Reals)",
                   f"Union(Interval.open(-oo, {-d}), Interval.Lopen({-d}, {c}))"))


def P05b_log_or_root(r):
    c = ri(r, -6, 6, ())
    if r.random() < 0.5:
        expr, right = sp.log(c - x), f"x < {c}"
        wrongs = [W(f"x > {c}", "c − x > 0 解錯方向"), W(f"x \\le {c}", "ln 裡面不能等於 0"),
                  W(f"x \\neq {c}", "以為只要不等於 0 就好")]
        chk = check(f"continuous_domain({expr}, x, Reals)", f"Interval.open(-oo, {c})")
    else:
        expr, right = 1 / sp.sqrt(x - c), f"x > {c}"
        wrongs = [W(f"x \\ge {c}", "根號在分母，不能等於 0"), W(f"x < {c}", "解錯方向"),
                  W(f"x \\neq {c}", "忘了根號內不能是負的")]
        chk = check(f"continuous_domain({expr}, x, Reals)", f"Interval.open({c}, oo)")
    return Q(f"f(x) = {L(expr)} 的定義域是？", right, wrongs,
             "ln 裡面要 > 0；分母的根號裡面也要 > 0（不能等於 0）。", chk)


def P05b_two_sided(r):
    c = ri(r, 1, 5)
    expr = sp.sqrt(x ** 2 - c ** 2)
    return Q(f"f(x) = {L(expr)} 的定義域是？", f"x \\le {-c} 或 x \\ge {c}",
             [W(f"x \\ge {c}", "漏了負的那一段"),
              W(f"{-c} \\le x \\le {c}", "x² − c² ≥ 0 的正負判斷反了", "P04b"),
              W(f"x \\ge \\pm {c}", "把 x² ≥ c² 寫成 x ≥ ±c")],
             f"x² − {c * c} ≥ 0 → (x − {c})(x + {c}) ≥ 0 → 兩根之外。",
             check(f"continuous_domain({expr}, x, Reals)",
                   f"Union(Interval(-oo, {-c}), Interval({c}, oo))"))


def _piece(r):
    c = ri(r, -2, 2, ())
    p = r.choice([x + ri(r, -3, 3), x ** 2, 2 * x + ri(r, -3, 3), -x + ri(r, -3, 3)])
    q = r.choice([x ** 2 + ri(r, -2, 2), 3 * x + ri(r, -3, 3), x - ri(r, -3, 3), -2 * x])
    if p.subs(x, c) == q.subs(x, c):
        raise Retry
    return c, p, q


def P05c_boundary(r):
    c, p, q = _piece(r)
    return Q(f"{cases(p, q, c)}，f({c}) 等於多少？", q.subs(x, c),
             [W(p.subs(x, c), f"x = {c} 屬於 x ≥ {c} 那段，不是 x < {c}"),
              W(p.subs(x, c) + q.subs(x, c), "兩段都代入再相加"),
              W(f"f({c}) 沒有定義", "以為接點的函數值沒有定義")],
             "先看 x 落在哪個範圍，只用那一段的公式。",
             check(f"Piecewise(({p}, x < {c}), ({q}, True)).subs(x, {c})", q.subs(x, c)))


def P05c_two_points(r):
    c, p, q = _piece(r)
    a, b = c - ri(r, 1, 3), c + ri(r, 1, 3)
    right = p.subs(x, a) + q.subs(x, b)
    return Q(f"{cases(p, q, c)}，求 f({a}) + f({b})", right,
             [W(q.subs(x, a) + p.subs(x, b), "兩個點都用錯了段"),
              W(p.subs(x, a) + p.subs(x, b), f"f({b}) 用了 x < {c} 那段"),
              W(q.subs(x, a) + q.subs(x, b), f"f({a}) 用了 x ≥ {c} 那段")],
             f"{a} < {c} 用第一段，{b} ≥ {c} 用第二段。",
             check(f"Piecewise(({p}, x < {c}), ({q}, True)).subs(x, {a}) + "
                   f"Piecewise(({p}, x < {c}), ({q}, True)).subs(x, {b})", right))


BASES = [("x^{2}", lambda u: f"{u}^{{2}}"), ("|x|", lambda u: f"|{u}|"),
         ("\\sqrt{x}", lambda u: f"\\sqrt{{{u}}}"), ("x^{3}", lambda u: f"{u}^{{3}}")]


def _shifted(fn, a, b):
    inner = "x" if a == 0 else f"(x {'-' if a > 0 else '+'} {abs(a)})"
    if fn is BASES[1][1] or fn is BASES[2][1]:
        inner = inner.strip("()")
    out = fn(inner)
    return out + ("" if b == 0 else f" {'+' if b > 0 else '-'} {abs(b)}")


def P05d_read(r):
    base, fn = r.choice(BASES)
    a, b = ri(r, -4, 4), ri(r, -4, 4)
    say = lambda dx, dy: f"{sgn_word(dx, '向右', '向左')}、{sgn_word(dy, '向上', '向下')}"
    return Q(f"y = {_shifted(fn, a, b)} 是 y = {base} 怎麼移動得到的？", say(a, b),
             [W(say(-a, b), "以為 x − a 是向左移"),
              W(say(a, -b), "上下方向弄反"),
              W(say(b, a), "把左右和上下的位移對調")],
             "f(x − a) + b：括號裡減 a 是向右移 a，外面加 b 是向上移 b。")


def P05d_write(r):
    base, fn = r.choice(BASES)
    a, b = ri(r, 1, 4), ri(r, 1, 4)
    return Q(f"把 y = {base} 的圖形向左移 {a}、向下移 {b}，新的式子是？", f"y = {_shifted(fn, -a, -b)}",
             [W(f"y = {_shifted(fn, a, -b)}", "向左移應該是 x + a"),
              W(f"y = {_shifted(fn, -a, b)}", "向下移應該是減"),
              W(f"y = {_shifted(fn, a, b)}", "左右、上下都弄反")],
             "向左移 a：把 x 換成 x + a；向下移 b：整個函數減 b。")


def P05d_reflect(r):
    base, fn = r.choice(BASES[:2] + BASES[3:])
    b = ri(r, 1, 4)
    return Q(f"y = -{fn('x')} + {b} 是 y = {base} 經過哪些變換得到的？", f"對 x 軸鏡射，再向上 {b}",
             [W(f"對 y 軸鏡射，再向上 {b}", "整個函數加負號是上下翻（對 x 軸）"),
              W(f"對 x 軸鏡射，再向下 {b}", "+b 是向上"),
              W(f"向右 {b}，再對 x 軸鏡射", "+b 在函數外面，是上下移動")],
             "y = −f(x) 對 x 軸鏡射；y = f(−x) 對 y 軸鏡射；外面加 b 是向上移。")


def P06a_compose(r):
    m, d, c = ri(r, 2, 4), ri(r, -4, 4), ri(r, -4, 4)
    f, g = x ** 2 + c, m * x + d
    right = f.subs(x, g)
    return Q(f"f(x) = {L(f)}，g(x) = {L(g)}，f(g(x)) 等於什麼？", right,
             [W(g.subs(x, f), "內外層弄反，算成 g(f(x))"),
              W(sp.Mul(f, g, evaluate=False), "把合成當成相乘"),
              W(m ** 2 * x ** 2 + c, f"只把 x 換成 {m}x，漏了 {d}")],
             "f(g(x))：先算內層 g(x)，再把整個 g(x) 代進 f。",
             check(f"expand(({f}).subs(x, {g}) - ({right}))", 0))


OUTERS = [("\\sin", "\\sin x"), ("\\sqrt", "\\sqrt{x}"), ("e", "e^{x}"), ("\\ln", "\\ln x")]


def P06a_decompose(r):
    a, c = ri(r, 1, 3), ri(r, 1, 6)
    inner = L(a * x ** 2 + c)
    name, outer = r.choice(OUTERS)
    shown = {"\\sqrt": f"\\sqrt{{{inner}}}", "e": f"e^{{{inner}}}"}.get(name, f"{name}({inner})")
    return Q(f"把 h(x) = {shown} 寫成 f(g(x))，內層 g(x) 是什麼？", f"g(x) = {inner}",
             [W(f"g(x) = {outer}", "內外層弄反"),
              W(f"g(x) = {shown}", "把整個函數當成內層"),
              W(f"g(x) = x^{{2}}", "只取了內層的一部分")],
             "先算的是內層：x 先變成 " + f"{inner}，再進入外層。")


def P06a_rename(r):
    """Substitution without a limit: every copy of the inner function becomes u."""
    a, k = ri(r, 1, 4), ri(r, 1, 9)
    inner = r.choice([x ** 2 + a, (a + 1) * x + k])
    i, again = L(inner), L(inner.subs(x, sp.Symbol("u")))
    form = lambda first, second: f"\\sqrt{{{first}}} + \\frac{{{k}}}{{{second}}}"
    return Q(f"令 u = {i}，{form(i, i)} 用 u 寫會變成什麼？", form("u", "u"),
             [W(form("u", i), "只換了一處；同一個內層出現幾次就要換幾次"),
              W(form(again, again), "換成 u 之後，又把 u 當成 x 套一次內層"),
              W(f"u + \\frac{{{k}}}{{u}}", "把外層的根號也吃進 u；u 只代表內層")],
             f"每一個 {i} 都換成 u，外層的根號和分數不變。",
             check(f"(sqrt(y) + {k}/y).subs(y, {inner}) - (sqrt({inner}) + {k}/({inner}))", 0))


def P06b_square(r):
    a = ri(r, 2, 5)
    f = a * x ** 2
    lhs = (f.subs(x, x + h) - f) / h
    right = 2 * a * x + a * h
    return Q(f"f(x) = {L(f)}，化簡差商 \\frac{{f(x+h)-f(x)}}{{h}}（h ≠ 0）", right,
             [W(2 * a * x, "已經讓 h → 0，那是導數，不是差商"),
              W(a * h, "(x + h)² 展開時漏了 2xh"),
              W(2 * a * x + h, "h² 項的係數忘了乘 a")],
             "a(x + h)² − ax² = 2axh + ah²，除以 h 得 2ax + ah。", check(lhs, right))


def P06b_quadratic(r):
    a, b, c = ri(r, 1, 4), ri(r, -5, 5), ri(r, 1, 6)
    f = a * x ** 2 + b * x + c
    lhs = (f.subs(x, x + h) - f) / h
    right = 2 * a * x + a * h + b
    return Q(f"f(x) = {L(f)}，化簡差商 \\frac{{f(x+h)-f(x)}}{{h}}（h ≠ 0）", right,
             [W(2 * a * x + b, "已經讓 h → 0，那是導數，不是差商"),
              W(2 * a * x + a * h + b + c, "常數項沒有消掉"),
              W(2 * a * x + a * h, "漏了一次項的 b")],
             "f(x + h) − f(x) 中常數項會消掉，剩下 2axh + ah² + bh。", check(lhs, right))


def P06b_reciprocal(r):
    k = ri(r, 1, 6)
    f = k / x
    lhs = (f.subs(x, x + h) - f) / h
    right = -k / (x * (x + h))
    return Q(f"f(x) = {L(f)}，化簡差商 \\frac{{f(x+h)-f(x)}}{{h}}（h ≠ 0）", right,
             [W(k / (x * (x + h)), "通分時分子符號弄反", "P01a"),
              W(-k / x ** 2, "已經讓 h → 0，那是導數，不是差商"),
              W(-k * h / (x * (x + h)), "分子的 h 沒有和分母的 h 約掉")],
             "分子通分得 −kh/(x(x+h))，再除以 h。", check(lhs, right))


def P07a_log_rules(r):
    m, n = ri(r, 2, 5), ri(r, 2, 4)
    return Q(f"x > 0 時，化簡 \\ln(e^{{{m}}} x^{{{n}}})", f"{m} + {n}\\ln x",
             [W(f"{m * n}\\ln x", "以為 ln(AB) = ln A · ln B"),
              W(f"{m} + \\ln {n} + \\ln x", f"把 x^{n} 當成 {n}x"),
              W(f"e^{{{m}}} + {n}\\ln x", f"ln(e^{m}) 沒有化簡成 {m}")],
             "ln(AB) = ln A + ln B，ln(e^m) = m，ln(x^n) = n ln x。",
             check(f"expand_log(log(exp({m})*a**{n}), force=True)", f"{m} + {n}*log(a)"))


def P07a_value(r):
    b, k = r.choice([(2, 3), (2, 5), (3, 4), (3, 2), (5, 3), (2, 6), (4, 3), (10, 3)])
    N = b ** k
    return Q(f"\\log_{{{b}}} {N} 等於多少？", sp.Integer(k),
             [W(sp.Integer(N // b), f"算成 {N} ÷ {b}"),
              W(sp.Integer(b), "把底數當成答案"),
              W(sp.Rational(1, k), "倒數弄反")],
             f"log_b N = k 的意思是 b^k = N，{b}^{k} = {N}。", check(f"log({N}, {b})", k))


def P07a_inverse(r):
    k = ri(r, 2, 5)
    if r.random() < 0.5:
        return Q(f"x > 0 時，e^{{{k}\\ln x}} 等於什麼？", x ** k,
                 [W(k * x, f"把 e^{{{k} ln x}} 當成 {k}·e^(ln x)"), W(x + k, "把指數的相乘當相加"),
                  W(f"{k}\\ln x", "以為 e 和 ln 抵消後指數不變")],
                 f"k ln x = ln(x^k)，所以 e^(k ln x) = x^k。",
                 check(f"simplify(exp({k}*log(a)))", f"a**{k}"))
    return Q(f"解方程式 \\ln x = {k}", sp.exp(k),
             [W(k * sp.E, "以為 ln x = k 代表 x = k·e"), W(sp.Integer(10) ** k, "把 ln 當成以 10 為底"),
              W(sp.log(k), "把 ln 移到另一邊")],
             "ln x = k 等價於 x = e^k。", check(f"exp({k})", sp.exp(k)))


def P07b_left(r):
    c = ri(r, -6, 6)
    expr = c + sp.exp(x)
    return Q(f"求 {lim(expr, -sp.oo)}", sp.Integer(c),
             [W(sp.oo, "把 x → −∞ 時的 eˣ 當成 → ∞"),
              W(sp.Integer(c + 1), "以為 eˣ → 1"),
              W(sp.Integer(0), "以為整個式子都趨近 0")],
             "x → −∞ 時 eˣ → 0（圖形往左貼近 x 軸），所以極限是 c。", check(lim_check(expr, "-oo"), c))


def P07b_trends(r):
    c = ri(r, -5, 5)
    k = ri(r, 1, 3)
    form = r.choice(["ln", "exp"])
    if form == "ln":
        expr = sp.log(x) + c
        return Q(f"求 {lim(expr, 0, '+')}", -sp.oo,
                 [W(sp.Integer(c), "以為 ln x → 0"), W(sp.Integer(0), "以為整個式子 → 0"),
                  W(sp.oo, "方向弄反")],
                 "x → 0⁺ 時 ln x → −∞（圖形沿 y 軸往下）。", check(lim_check(expr, 0, "+"), "-oo"))
    expr = sp.exp(-k * x) + c
    return Q(f"求 {lim(expr, sp.oo)}", sp.Integer(c),
             [W(sp.oo, "沒有注意指數是負的"), W(sp.Integer(c + 1), "以為 e^{−kx} → 1"),
              W(-sp.oo, "以為負指數會趨近 −∞")],
             "x → ∞ 時 −kx → −∞，所以 e^{−kx} → 0。", check(lim_check(expr, "oo"), c))


def P07b_inverse(r):
    c = ri(r, 1, 5)
    if r.random() < 0.5:
        return Q("y = eˣ 與 y = ln x 的圖形對稱於哪一條線？", "y = x",
                 [W("x 軸", "把反函數當成對 x 軸鏡射"), W("y 軸", "把反函數當成對 y 軸鏡射"),
                  W("原點", "把反函數當成對原點對稱")],
                 "互為反函數的兩個圖形，對稱於 y = x。")
    expr = c - sp.exp(-x)
    return Q(f"求 {lim(expr, sp.oo)}", sp.Integer(c),
             [W(-sp.oo, "以為 −e^{−x} → −∞"), W(sp.Integer(c - 1), "以為 e^{−x} → 1"),
              W(sp.oo, "把 e^{−x} 當成 eˣ")],
             "x → ∞ 時 e^{−x} → 0。", check(lim_check(expr, "oo"), c))


ANGLES = [sp.pi / 6, sp.pi / 4, sp.pi / 3, sp.pi / 2, 2 * sp.pi / 3, 3 * sp.pi / 4, 5 * sp.pi / 6,
          sp.pi, 7 * sp.pi / 6, 4 * sp.pi / 3, 3 * sp.pi / 2, 5 * sp.pi / 3]
TRIG_POOL = [sp.Integer(0), sp.Rational(1, 2), sp.sqrt(2) / 2, sp.sqrt(3) / 2, sp.Integer(1),
             -sp.Rational(1, 2), -sp.sqrt(3) / 2, -sp.sqrt(2) / 2, sp.Integer(-1)]


def P08a_values(r, fns=(sp.sin, sp.cos)):
    fn = r.choice(fns)
    other = sp.cos if fn is sp.sin else sp.sin
    ang = r.choice(ANGLES)
    right = fn(ang)
    filler = r.sample(TRIG_POOL, len(TRIG_POOL))
    return Q(f"\\{fn.__name__}\\left({L(ang)}\\right) 等於多少？", right,
             [W(other(ang), f"{fn.__name__} 和 {other.__name__} 弄反"),
              W(-right, "象限的正負號弄錯"),
              W(filler[0], "特殊角的值記錯"), W(filler[1], "特殊角的值記錯")],
             f"{L(ang)} 對應 {sp.deg(ang)}°，在單位圓上 cos 是 x 座標、sin 是 y 座標。",
             check(f"{fn.__name__}({ang})", right))


def P08a_degrees(r):
    d = r.choice([30, 45, 60, 90, 120, 135, 150, 210, 225, 240, 270, 300, 315, 330])
    right = sp.pi * d / 180
    return Q(f"{d}° 等於多少弧度？", right,
             [W(sp.Integer(d) * 180 / sp.pi, "換算公式倒過來，乘了 180/π"),
              W(sp.Rational(d, 180), "忘了乘 π"),
              W(sp.pi * d / 360, "以為 360° = π")],
             "180° = π 弧度，所以 d° = d·π/180。", check(f"pi*{d}/180", right))


def P08a_tan(r):
    ang = r.choice([a for a in ANGLES if sp.cos(a) != 0])
    right = sp.tan(ang)
    return Q(f"\\tan\\left({L(ang)}\\right) 等於多少？", right,
             [W(1 / right if right != 0 else sp.oo, "把 tan 算成 cos/sin"),
              W(-right if right != 0 else sp.Integer(1), "象限的正負號弄錯"),
              W(sp.sin(ang), "把 tan 當成 sin")],
             "tan θ = sin θ / cos θ。", check(f"tan({ang})", right))


def P08b_identities(r):
    k = ri(r, 1, 4)
    u = k * x
    pool = [
        (f"(1 - \\cos {L(u)})(1 + \\cos {L(u)})", sp.sin(u) ** 2,
         [W(1 - sp.cos(u ** 2), "把 cos²(kx) 寫成 cos((kx)²)"), W(sp.cos(u) ** 2, "sin 和 cos 弄反"),
          W(sp.Integer(1), "以為括號相乘後剩 1")], (1 - sp.cos(u)) * (1 + sp.cos(u))),
        (f"\\sin {L(2 * u)}", 2 * sp.sin(u) * sp.cos(u),
         [W(2 * sp.sin(u), "以為 sin 2θ = 2 sin θ"), W(sp.sin(u) * sp.cos(u), "倍角公式漏了係數 2"),
          W(sp.sin(u) ** 2, "倍角公式記錯")], sp.sin(2 * u)),
        (f"1 - \\cos {L(2 * u)}", 2 * sp.sin(u) ** 2,
         [W(2 * sp.cos(u) ** 2, "記成 1 + cos 2θ 的公式"), W(sp.sin(u) ** 2, "漏了係數 2"),
          W(1 - 2 * sp.cos(u), "以為 cos 2θ = 2 cos θ")], 1 - sp.cos(2 * u)),
    ]
    stmt, right, wrongs, lhs = r.choice(pool)
    return Q(f"{stmt} 等於下列哪一個？", right, wrongs,
             "sin²θ + cos²θ = 1；sin 2θ = 2 sin θ cos θ；cos 2θ = 1 − 2 sin²θ = 2cos²θ − 1。",
             check(f"simplify({lhs} - ({right}))", 0))


def P08b_rewrite(r):
    k = ri(r, 1, 4)
    pool = [
        (f"\\cos^{{2}} {L(k * x)} - \\sin^{{2}} {L(k * x)}", sp.cos(2 * k * x),
         [W(sp.Integer(1), "和 sin² + cos² = 1 弄混"), W(sp.cos(k * x), "倍角後角度沒有變成 2 倍"),
          W(-sp.cos(2 * k * x), "正負號弄反")], sp.cos(k * x) ** 2 - sp.sin(k * x) ** 2),
        (f"\\tan {L(k * x)} \\cos {L(k * x)}", sp.sin(k * x),
         [W(sp.Integer(1), "以為 tan 和 cos 互為倒數"), W(sp.cos(k * x) ** 2, "把 tan 當成 cos"),
          W(sp.sin(k * x) * sp.cos(k * x) ** 2, "tan = sin/cos 的分母沒約掉")],
         sp.tan(k * x) * sp.cos(k * x)),
        (f"\\frac{{1-\\cos {L(k * x)}}}{{\\sin {L(k * x)}}}", sp.sin(k * x) / (1 + sp.cos(k * x)),
         [W(sp.sin(k * x) / (1 - sp.cos(k * x)), "乘共軛式後分母符號錯"),
          W(1 / sp.sin(k * x) - 1, "分子分母各自相除時把 cos/sin 當成 1"),
          W(sp.Integer(0), "以為 1 − cos θ = 0")],
         (1 - sp.cos(k * x)) / sp.sin(k * x)),
    ]
    stmt, right, wrongs, lhs = r.choice(pool)
    return Q(f"{stmt} 可以改寫成？", right, wrongs,
             "常用：sin²θ + cos²θ = 1、tan θ = sin θ / cos θ、cos 2θ = cos²θ − sin²θ。",
             check(f"simplify({lhs} - ({right}))", 0))


def P08c_bounds(r):
    n = ri(r, 1, 3)
    k = ri(r, 1, 4)
    fn = r.choice(["sin", "cos"])
    p = x ** (2 * n)
    inner = L(sp.Integer(k) / x)
    return Q(f"x ≠ 0 時，{L(p)}\\{fn}\\left({inner}\\right) 的上下界是？",
             f"-{L(p)} \\le {L(p)}\\{fn}\\left({inner}\\right) \\le {L(p)}",
             [W(f"0 \\le {L(p)}\\{fn}\\left({inner}\\right) \\le {L(p)}", f"忘了 {fn} 可以是負的"),
              W(f"-1 \\le {L(p)}\\{fn}\\left({inner}\\right) \\le 1", f"只用了 {fn} 的範圍，忘了乘上 {L(p)}"),
              W(f"-{L(p)} \\le {L(p)}\\{fn}\\left({inner}\\right) \\le 0", "上下界的方向搞錯")],
             f"−1 ≤ {fn}(·) ≤ 1，兩邊同乘 {L(p)} ≥ 0，不等號方向不變。")


def P08c_range(r):
    a, b = ri(r, -4, 4, ()), ri(r, 2, 5)
    fn = r.choice([sp.sin, sp.cos])
    expr = a + b * fn(x)
    iv = lambda lo, hi: f"[{lo}, {hi}]"
    return Q(f"y = {L(expr)} 的值域是？", iv(a - b, a + b),
             [W(iv(-b, b), f"忘了加上 {a}"), W(iv(a - 1, a + 1), f"忘了乘上 {b}"),
              W(iv(a, a + b), f"忘了 {fn.__name__} 可以是負的")],
             f"−1 ≤ {fn.__name__} x ≤ 1，乘 {b} 再加 {a}。",
             check(f"function_range({expr}, x, Reals)", f"Interval({a - b}, {a + b})"))


def P08c_period(r):
    k = ri(r, 2, 6)
    fn = r.choice(["sin", "cos"])
    right = 2 * sp.pi / k
    return Q(f"y = \\{fn} {k}x 的週期是？", right,
             [W(2 * sp.pi * k, "週期是除以 k，不是乘以 k"), W(sp.pi / k, "把 sin、cos 的週期記成 π"),
              W(2 * sp.pi, "以為係數不影響週期")],
             f"{fn} x 的週期是 2π，{fn} kx 跑得快 k 倍，週期變成 2π/k。",
             check(f"periodicity({fn}({k}*x), x)", right))


def P08d_limit(r):
    side = r.choice(["oo", "-oo"])
    n = r.choice([1, 2, 3])
    k = ri(r, 1, 4)
    inner = k * x ** n
    expr = sp.atan(inner)
    goes = sp.limit(inner, x, sp.oo if side == "oo" else -sp.oo)
    right = sp.pi / 2 if goes == sp.oo else -sp.pi / 2
    return Q(f"求 {lim(expr, sp.oo if side == 'oo' else -sp.oo)}", right,
             [W(-right, "裡面趨近的方向判斷錯（看 x 的次方是奇是偶）"),
              W(sp.oo, "以為 tan⁻¹ 會跟著趨近無窮"),
              W(sp.pi, "把值域記成 (0, π)")],
             "tan⁻¹ 的值域是 (−π/2, π/2)；裡面 → ∞ 時趨近 π/2，→ −∞ 時趨近 −π/2。",
             check(lim_check(expr, side), right))


def P08d_values(r):
    v = r.choice([(1, sp.pi / 4), (-1, -sp.pi / 4), (sp.sqrt(3), sp.pi / 3), (0, sp.Integer(0))])
    return Q(f"\\tan^{{-1}}\\left({L(v[0])}\\right) 等於多少？", v[1],
             [W(v[1] + sp.pi, "沒有限制在值域 (−π/2, π/2) 內"),
              W(sp.atan(v[0]) * 180 / sp.pi, "用了角度而不是弧度"),
              W(1 / sp.tan(v[0]) if v[0] else sp.pi / 2, "把 tan⁻¹ 當成 1/tan")],
             "tan⁻¹ a 是「在 (−π/2, π/2) 中，tan 值為 a 的角」。", check(f"atan({v[0]})", v[1]))


def P08d_scaled(r):
    k = ri(r, 1, 4)
    if r.random() < 0.5:
        expr = k * sp.atan(x)
        return Q(f"求 {lim(expr, -sp.oo)}", -k * sp.pi / 2,
                 [W(k * sp.pi / 2, "x → −∞ 時 tan⁻¹ x 趨近 −π/2"), W(-sp.oo, "以為會趨近無窮"),
                  W(sp.Integer(0), "以為 tan⁻¹ x → 0")],
                 "x → −∞ 時 tan⁻¹ x → −π/2，再乘 k。", check(lim_check(expr, "-oo"), -k * sp.pi / 2))
    expr = sp.atan(k / x)
    return Q(f"求 {lim(expr, 0, '+')}", sp.pi / 2,
             [W(-sp.pi / 2, "x → 0⁺ 時 k/x → +∞，不是 −∞"), W(sp.oo, "以為會趨近無窮"),
              W(sp.Integer(0), "直接把 x = 0 代入")],
             "x → 0⁺ 時 k/x → +∞，tan⁻¹ → π/2。", check(lim_check(expr, 0, "+"), sp.pi / 2))


def _line(m, x0, y0):
    return sp.expand(m * (x - x0) + y0)


def P09a_point_slope(r):
    x0, y0, m = ri(r, -5, 5, ()), ri(r, -6, 6, ()), ri(r, -4, 4)
    right = _line(m, x0, y0)
    ln = lambda e: f"y = {L(e)}"
    return Q(f"求過點 ({x0}, {y0})、斜率 {m} 的直線", ln(right),
             [W(ln(_line(m, -x0, y0)), "點斜式寫成 y − y₀ = m(x + x₀)"),
              W(ln(m * x + y0), "直接把 y₀ 當成截距"),
              W(ln(_line(m, y0, x0)), "把 x、y 座標對調")],
             "點斜式：y − y₀ = m(x − x₀)，再整理。",
             check(f"Tuple(({right}).subs(x, {x0}), diff({right}, x))", f"Tuple({y0}, {m})"))


def P09a_two_points(r):
    x1, x2 = distinct(r, 2, -4, 4, ())
    m = ri(r, -3, 3)
    y1 = ri(r, -5, 5)
    y2 = y1 + m * (x2 - x1)
    right = _line(m, x1, y1)
    ln = lambda e: f"y = {L(e)}"
    if m in (1, -1):
        raise Retry
    return Q(f"求過 ({x1}, {y1}) 與 ({x2}, {y2}) 的直線", ln(right),
             [W(ln(_line(sp.Rational(1, m), x1, y1)), "斜率算成 Δx/Δy"),
              W(ln(_line(-m, x1, y1)), "斜率的分子分母順序不一致，正負號錯"),
              W(ln(m * x + y1), "直接把 y₁ 當截距")],
             "斜率 = (y₂ − y₁)/(x₂ − x₁)，再用點斜式。",
             check(f"Tuple(({right}).subs(x, {x1}), ({right}).subs(x, {x2}))", f"Tuple({y1}, {y2})"))


# ── P04a 解方程式 ──

def _fs(values):
    """Check text for a set of solutions: FiniteSet(0, pi/6)."""
    return f"FiniteSet({', '.join(str(v) for v in values)})"


def T(e):
    """L(e) with simple function arguments unbracketed: \\sin^{2} x, \\ln 3 (not \\ln{\\left(3 \\right)})."""
    return re.sub(r"\\(sin|cos|tan|ln)(\^\{\d+\})?\{\\left\((\w+) \\right\)\}", r"\\\1\2 \3", L(e))


def _listing(values):
    return "、".join(T(v) for v in sorted(values, key=float))


def _trig_solutions(fn, v):
    """All x in [0, 2π) with fn(x) = v, for fn sin or cos and a special value v."""
    base = sp.asin(v) if fn is sp.sin else sp.acos(v)
    other = sp.pi - base if fn is sp.sin else 2 * sp.pi - base
    norm = [s + 2 * sp.pi if s < 0 else 0 if s == 2 * sp.pi else s for s in (base, other)]
    return sp.FiniteSet(*norm)


def P04a_trig_factor(r):
    fn = r.choice([sp.sin, sp.cos])
    other = sp.cos if fn is sp.sin else sp.sin
    v = r.choice([sp.Rational(1, 2), -sp.Rational(1, 2), sp.sqrt(3) / 2, sp.Integer(1), -sp.Integer(1)])
    p = r.choice([1, 2]) if abs(v) == 1 else 2
    q = p * v                                           # p·f² = q·f
    f = fn(x)
    name = "sin" if fn is sp.sin else "cos"
    zeros, vals = _trig_solutions(fn, 0), _trig_solutions(fn, v)
    right = zeros | vals
    first = sp.FiniteSet(min(zeros, key=float), min(vals, key=float))
    return Q(f"在區間 [0, 2\\pi) 中，{T(p * f ** 2)} = {T(q * f)} 的所有解是什麼？", T(right),
             [W(T(vals), f"兩邊同除以 {name} x，漏了 {name} x = 0 的解"),
              W(T(first), "每個因式只寫了一個解，漏了區間內的其他解"),
              W(T(zeros | _trig_solutions(other, v)), "把 sin 和 cos 的特殊角記反", "P08a"),
              W(T(zeros | _trig_solutions(fn, -v)), "提出公因式後正負號弄錯", "P02b")],
             f"移項、提出公因式：\\{name} x \\left({T(p * f - q)}\\right) = 0（不要兩邊同除以 {name} x）。"
             f"\\{name} x = 0 得 x = {_listing(zeros)}；\\{name} x = {L(v)} 得 x = {_listing(vals)}。",
             # solveset on the whole equation drops solutions (2sin²x + sin x = 0 gives only 0, π), so
             # solve the quadratic in z = sin x first, then each sin x = z on its own
             check(f"Union(*[solveset({name}(x) - y, x, Interval.Ropen(0, 2*pi)) "
                   f"for y in solve({p * sp.Symbol('z') ** 2 - q * sp.Symbol('z')}, z)])", _fs(right)))


def P04a_exp(r):
    both = r.random() < 0.5                             # roots a, b; or a, −b (eˣ = −b has no solution)
    a, b = r.sample([2, 3, 4, 5] if both else [1, 2, 3, 4, 5], 2)   # a = 1 would make ln(ab) a root
    b2 = b if both else -b
    lhs = sp.exp(2 * x) - (a + b2) * sp.exp(x) + a * b2
    u = sp.Symbol("u")
    quad = u ** 2 - (a + b2) * u + a * b2
    if both:
        right = sp.FiniteSet(sp.log(a), sp.log(b))
        wrongs = [W(T(sp.FiniteSet(a, b)), "解出 eˣ 的值就當成 x，忘了取對數", "P07a"),
                  W(T(sp.FiniteSet(0, sp.log(a * b))), f"{L(quad)} 分解錯，寫成 (u − 1)(u − {a * b})", "P02b"),
                  W(T(sp.FiniteSet(sp.log(max(a, b)))), "兩個根只取了一個，漏解")]
        tail = f"eˣ = {a} 得 x = {T(sp.log(a))}；eˣ = {b} 得 x = {T(sp.log(b))}。"
    else:
        right = sp.FiniteSet(sp.log(a))
        wrongs = [W(f"\\left\\{{{T(sp.log(a))}, \\ln\\left(-{b}\\right)\\right\\}}",
                    f"沒注意 eˣ > 0，把 eˣ = −{b} 也當成有解"),
                  W(T(sp.FiniteSet(a)), "解出 eˣ 的值就當成 x，忘了取對數", "P07a"),
                  W(T(sp.FiniteSet(sp.log(b))), f"因式分解的正負號弄錯，寫成 (u + {a})(u − {b})", "P02b")]
        tail = f"eˣ = {a} 得 x = {T(sp.log(a))}；eˣ = −{b} 不合（eˣ 一定是正的）。"
    return Q(f"解方程式 {L(lhs)} = 0", T(right), wrongs,
             f"令 u = eˣ：{L(quad)} = {L(sp.factor(quad))} = 0。" + tail,
             check(f"solveset({lhs}, x, Reals)", _fs(right)))


def P04a_root(r):
    c = ri(r, -3, 3, exclude=())
    r1 = ri(r, -c, -c + 5, exclude=())                  # r1 + c ≥ 0: a real solution
    r2 = ri(r, -c - 5, -c - 1, exclude=())              # r2 + c < 0: extraneous
    p, q = r1 + r2 + 2 * c, c * c - r1 * r2
    if p == 0:
        raise Retry
    g = p * x + q
    right = sp.FiniteSet(r1)
    wrongs = [W(sp.FiniteSet(r1, r2), f"平方後沒有代回檢查；x = {r2} 代回時右邊是 {r2 + c}，根號不會是負的"),
              W(sp.FiniteSet(-r1, -r2), "因式分解的正負號弄錯", "P02b"),
              W(sp.FiniteSet(r2), "代回檢查時判斷反了，把真正的解當成增根")]
    if p != 1:
        wrongs.append(W(sp.FiniteSet(sp.Rational(c - q, p - 1)), "兩邊平方時右邊漏了平方"))
    return Q(f"方程式 {L(sp.sqrt(g))} = {L(x + c)} 的解是什麼？", right, wrongs,
             f"兩邊平方：{L(g)} = {L((x + c) ** 2)}，整理得 {L(sp.factor((x - r1) * (x - r2)))} = 0。"
             f"代回原式：x = {r1} 時兩邊都是 {r1 + c}；x = {r2} 時右邊是 {r2 + c}，根號不會是負的，所以是增根。",
             check(f"solveset(sqrt({g}) - ({x + c}), x, Reals)", _fs(right)))


def P04a_log(r):
    k = ri(r, -2, 3, exclude=(0, 1))                    # k = 1: {e, eᵏ} and {eᵏ} coincide
    coef = "" if k == 1 else "-" if k == -1 else str(k)
    right = sp.FiniteSet(1, sp.exp(k))
    return Q(f"解方程式 \\left(\\ln x\\right)^{{2}} = {coef}\\ln x", right,
             [W(sp.FiniteSet(sp.exp(k)), "兩邊同除以 ln x，漏了 ln x = 0 的解"),
              W(sp.FiniteSet(0, k), "解出 ln x 的值就當成 x，忘了換回 x", "P07a"),
              W(sp.FiniteSet(sp.E, sp.exp(k)), "把 ln x = 0 解成 x = e；ln 1 = 0 才對", "P07a")],
             f"移項、提出公因式：ln x (ln x − {L(k)}) = 0。ln x = 0 得 x = 1；ln x = {k} 得 x = {L(sp.exp(k))}。",
             check(f"solveset(log(x)**2 - {k}*log(x), x, Interval.open(0, oo))", _fs(right)))


# ── P10a 幾何關係式 ──

def P10a_cone(r):
    H = r.choice([4, 6, 8, 9, 10, 12])
    R = ri(r, 1, H - 1)
    k = sp.Rational(R, H)                               # r = k·h
    diameter = r.random() < 0.3
    right = sp.pi * k ** 2 * h ** 3 / 3
    wrongs = [W(sp.pi * k ** 2 * h ** 3, "圓錐體積公式少了 1/3"),
              W(sp.pi * h ** 3 / (3 * k ** 2), f"相似三角形的對應邊放錯，寫成 r/h = {H}/{R}"),
              W(sp.pi * R ** 2 * h / 3, f"水面半徑仍用頂面半徑 {R}，沒有用相似三角形換成 h")]
    if diameter:
        wrongs.append(W(sp.pi * (2 * k) ** 2 * h ** 3 / 3, f"把直徑 {2 * R} 當成半徑"))
    top = f"頂面直徑 {2 * R}" if diameter else f"頂面半徑 {R}"
    return Q(f"倒立的圓錐形水槽，高 {H}、{top}。水深 h 時，水的體積 V 用 h 表示是多少？", right, wrongs,
             (f"頂面半徑是 {2 * R}/2 = {R}。" if diameter else "")
             + f"相似三角形：r/h = {R}/{H}，所以 r = {L(k * h)}。代入 V = (1/3)πr²h = {L(right)}。",
             check(f"Rational(1, 3)*pi*({R}*h/{H})**2*h", right))


def P10a_shadow(r):
    p = r.choice([1, 2])
    H = ri(r, p + 1, 8)
    right = sp.Rational(p, H - p) * x
    return Q(f"路燈高 {H} m，身高 {p} m 的人站在離燈柱 x m 的地方，影子長 s m。s 用 x 表示是多少？", right,
             [W(sp.Rational(p, H) * x, "大三角形的底只用了 x，應該是燈柱到影子頂端的 x + s"),
              W(sp.Rational(H, p) * x, "相似三角形的對應邊放反"),
              W(sp.Rational(p, H + p) * x, "交叉相乘後移項時正負號弄錯"),
              W(sp.Rational(H, H - p) * x, "求成影子頂端到燈柱的距離 x + s")],
             f"燈柱和人各與地面形成直角三角形，兩者相似：{'s' if p == 1 else f's/{p}'} = (x + s)/{H}。"
             f"交叉相乘：{H}s = {L(p * x)} + {L(p * sp.Symbol('s'))}，所以 s = {L(right)}。",
             check(f"solve(Eq(y/{p}, (x + y)/{H}), y)[0]", right))


def P10a_sphere(r):
    D = sp.Symbol("D", positive=True)
    if r.random() < 0.5:
        right = sp.pi * D ** 3 / 6
        wrongs = [W(4 * sp.pi * D ** 3 / 3, "把直徑 D 當成半徑代入 (4/3)πr³"),
                  W(sp.pi * D ** 2, "把球的表面積 4πr² 當成體積"),
                  W(2 * sp.pi * D ** 3 / 3, "(D/2)³ 算成 D³/2，分母沒有一起三次方", "P01a"),
                  W(sp.pi * D ** 3 / 8, "球的體積公式漏了 4/3")]
        what, formula = "體積 V", f"V = (4/3)π(D/2)³ = {L(right)}"
        chk = "Rational(4, 3)*pi*(D/2)**3"
    else:
        right = sp.pi * D ** 2
        wrongs = [W(4 * sp.pi * D ** 2, "把直徑 D 當成半徑代入 4πr²"),
                  W(2 * sp.pi * D ** 2, "(D/2)² 算成 D²/2，分母沒有一起平方", "P01a"),
                  W(sp.pi * D ** 2 / 4, "把球的表面積記成圓面積 πr²"),
                  W(sp.pi * D ** 3 / 6, "把體積當成表面積")]
        what, formula = "表面積 S", f"S = 4π(D/2)² = {L(right)}"
        chk = "4*pi*(D/2)**2"
    return Q(f"球的直徑是 D，它的{what}用 D 表示是多少？", right, wrongs,
             f"半徑 r = D/2，{formula}。", check(chk, right))


def P10a_pythag(r):
    a = ri(r, 2, 9)
    right = sp.sqrt(x ** 2 + a ** 2)
    return Q(f"飛機在 {a} km 的高度水平飛行，和地面雷達站的水平距離是 x km。飛機和雷達站的直線距離 z 用 x 表示是多少？",
             right,
             [W(x + a, "畢氏定理寫成兩股相加"),
              W(sp.sqrt(x ** 2 - a ** 2), "把高度當成斜邊，平方相減"),
              W(x ** 2 + a ** 2, "忘了開根號，這是 z²")],
             f"高度、水平距離和直線距離形成直角三角形，z 是斜邊：z² = x² + {a * a}，z = {L(right)}。",
             check(f"sqrt(x**2 + {a}**2)", right))


# ═════════════ 極限 ═════════════

def L01_both(r):
    c = ri(r, -3, 3, ())
    p, q, fc = distinct(r, 3, -5, 5, ())
    stmt = (f"f(x) = \\begin{{cases}} {p}, & x < {c} \\\\ {q}, & x > {c} \\end{{cases}}，f({c}) = {fc}。"
            f"求 \\lim_{{x \\to {c}}} f(x)")
    return Q(stmt, DNE,
             [W(sp.Integer(fc), "以為極限就是 f(c)"), W(sp.Integer(p), "只看了左邊"),
              W(sp.Integer(q), "只看了右邊")],
             "左極限和右極限不相等，極限不存在；f(c) 的值不影響極限。",
             # each piece is checked on its own side: SymPy 1.14 gets left limits of Piecewise wrong
             check(f"Tuple({lim_check(p, c, '-')}, {lim_check(q, c, '+')})", f"Tuple({p}, {q})"))


def L01_one_side(r):
    c, p, q = _piece(r)
    side = r.choice(["-", "+"])
    right = p.subs(x, c) if side == "-" else q.subs(x, c)
    other = q.subs(x, c) if side == "-" else p.subs(x, c)
    stmt = f"{cases(p, q, c)}，求 \\lim_{{x \\to {c}^{{{side}}}}} f(x)"
    piece = p if side == "-" else q   # SymPy 1.14 gets left limits of Piecewise wrong
    return Q(stmt, right,
             [W(other, f"{'左' if side == '-' else '右'}極限要看 x {'<' if side == '-' else '>'} {c} 那段"),
              W(DNE, "以為分段函數在接點的單邊極限不存在"),
              W(right + other, "把兩段相加")],
             f"x → {c}{'⁻' if side == '-' else '⁺'} 只看 x 從{'左' if side == '-' else '右'}邊靠近的那一段。",
             check(lim_check(piece, c, side), right))


def L01_hole(r):
    c = ri(r, -3, 3, ())
    k, fc = ri(r, -4, 4, ()), ri(r, -6, 6)
    p = k * x
    if fc == k * c:
        raise Retry
    stmt = f"f(x) = {L(p)}（x ≠ {c}），f({c}) = {fc}。求 \\lim_{{x \\to {c}}} f(x)"
    return Q(stmt, sp.Integer(k * c),
             [W(sp.Integer(fc), "以為極限就是 f(c)"), W(DNE, "以為 f 在 c 不連續就沒有極限"),
              W(sp.Integer(k * c + fc), "把兩個值相加")],
             "極限只看 x 靠近 c（但不等於 c）時 f 的值，和 f(c) 無關。",
             check(lim_check(p, c), k * c))


def L02_substitute(r):
    a, b = ri(r, -4, 4), ri(r, -5, 5)
    c = ri(r, -5, 5, (0, -a))
    expr = (x ** 2 + b * x) / (x + c)
    right = sp.Rational(a * a + b * a, a + c)
    return Q(f"求 {lim(expr, a)}", right,
             [W(sp.Rational(a * a + b * a, 1), "只代入了分子"),
              W(DNE, "以為有分式就不能直接代入"),
              W(sp.Rational(a * a + b, a + c), "代入時 bx 漏了乘 x")],
             f"分母在 x = {a} 不為 0，可以直接代入。", check(lim_check(expr, a), right))


def L02_decide(r):
    a = ri(r, -5, 5)
    expr = (x ** 2 - a * a) / (x - a)
    return Q(f"{lim(expr, a)} 可以直接把 x = {a} 代入嗎？", "不行，代入得 0/0，要先化簡",
             [W("可以，答案是 0", "把 0/0 當成 0"),
              W("可以，答案是 1", "把 0/0 當成 1"),
              W("不行，所以極限不存在", "以為 0/0 代表極限不存在")],
             "代入得 0/0 是不定型：不代表極限不存在，要先化簡再代入。",
             check(lim_check(expr, a), 2 * a))


def L02_root(r):
    a, c = ri(r, 0, 6, ()), ri(r, 1, 6)
    expr = sp.sqrt(x + c) * x
    right = sp.sqrt(a + c) * a
    return Q(f"求 {lim(expr, a)}", right,
             [W(sp.sqrt(a) * a + sp.sqrt(c) * a, "把 √(x + c) 拆成 √x + √c"),
              W(sp.Integer(a), "忘了乘上根號的部分"),
              W(DNE, "以為有根號就不能直接代入")],
             "多項式、根號（在定義域內）都可以直接代入。", check(lim_check(expr, a), right))


def L03_quadratic(r):
    p, s = distinct(r, 2, -5, 5)
    num, den = sp.expand((x - p) * (x + p)), sp.expand((x - p) * (x - s))
    if p == -s:
        raise Retry
    right = sp.Rational(2 * p, p - s)
    return Q(f"求 {lim(num / den, p)}", right,
             [W(sp.Integer(0), "只把 x 代進分子"), W(sp.Integer(1), "把 0/0 當成 1"),
              W(DNE, "以為 0/0 代表極限不存在"),
              W(sp.Rational(2 * p, p + s), "因式分解時分母的符號錯", "P02b")],
             f"分子分母都有 (x − {p}) 這個因式，約掉後再代入 x = {p}。",
             check(lim_check(num / den, p), right))


def L03_cube(r):
    c = ri(r, -3, 3)
    expr = (x ** 3 - c ** 3) / (x - c)
    return Q(f"求 {lim(expr, c)}", sp.Integer(3 * c * c),
             [W(sp.Integer(c * c), "立方差分解錯，少了一些項", "P02b"),
              W(sp.Integer(0), "只把 x 代進分子"), W(DNE, "以為 0/0 代表極限不存在")],
             "x³ − c³ = (x − c)(x² + cx + c²)，約掉 x − c 後代入得 3c²。",
             check(lim_check(expr, c), 3 * c * c))


def L03_inverse(r):
    c = ri(r, -5, 5)
    expr = (x - c) / (x ** 2 - c ** 2)
    return Q(f"求 {lim(expr, c)}", sp.Rational(1, 2 * c),
             [W(sp.Integer(2 * c), "約分後分子分母弄反"), W(sp.Integer(0), "只把 x 代進分子"),
              W(DNE, "以為 0/0 代表極限不存在")],
             "x² − c² = (x − c)(x + c)，約掉後剩 1/(x + c)。",
             check(lim_check(expr, c), sp.Rational(1, 2 * c)))


def L04_basic(r):
    c = ri(r, 1, 5)
    expr = (sp.sqrt(x + c * c) - c) / x
    return Q(f"求 {lim(expr, 0)}", sp.Rational(1, 2 * c),
             [W(sp.Integer(0), "只把 x 代進分子"), W(DNE, "以為 0/0 代表極限不存在"),
              W(sp.Rational(1, c), "有理化後分母是 √(x+c²) + c，代入得 2c，不是 c")],
             f"分子分母同乘 √(x + {c * c}) + {c}，約掉 x 後代入。",
             check(lim_check(expr, 0), sp.Rational(1, 2 * c)))


def L04_shifted(r):
    c = ri(r, 1, 6)
    expr = (sp.sqrt(x) - c) / (x - c * c)
    return Q(f"求 {lim(expr, c * c)}", sp.Rational(1, 2 * c),
             [W(sp.Integer(2 * c), "有理化後分子分母弄反"), W(sp.Integer(0), "只把 x 代進分子"),
              W(sp.Rational(1, c), "√x + c 代入時漏了一項")],
             f"x − {c * c} = (√x − {c})(√x + {c})，約掉後剩 1/(√x + {c})。",
             check(lim_check(expr, c * c), sp.Rational(1, 2 * c)))


def L04_denominator(r):
    k = ri(r, 1, 6)
    expr = x / (sp.sqrt(1 + k * x) - 1)
    return Q(f"求 {lim(expr, 0)}", sp.Rational(2, k),
             [W(sp.Rational(k, 2), "有理化後分子分母弄反"), W(sp.Integer(0), "只把 x 代進分子"),
              W(DNE, "以為 0/0 代表極限不存在")],
             "分子分母同乘 √(1 + kx) + 1，分母變成 kx，約掉 x 後代入。",
             check(lim_check(expr, 0), sp.Rational(2, k)))


def L05_oscillate(r):
    n, k = ri(r, 1, 3), ri(r, 1, 5)
    fn = r.choice([sp.sin, sp.cos])
    expr = x ** n * fn(k / x)
    return Q(f"求 {lim(expr, 0)}", sp.Integer(0),
             [W(DNE, f"以為 {fn.__name__}(k/x) 震盪，整個極限就不存在"),
              W(sp.Integer(k), "誤用 sin θ / θ → 1 的形式", "L07"),
              W(sp.Integer(1), "誤用 sin θ / θ → 1", "L07")],
             f"−|x|^{n} ≤ x^{n}{fn.__name__}(k/x) ≤ |x|^{n}，上下界都 → 0，由夾擠定理得 0。",
             check(lim_check(f"Abs({x ** n})", 0), 0))


def L05_infinity(r):
    a, k = ri(r, -4, 4), ri(r, 1, 4)
    fn = r.choice([sp.sin, sp.cos])
    expr = (a + fn(k * x)) / x
    return Q(f"求 {lim(expr, sp.oo)}", sp.Integer(0),
             [W(DNE, "以為分子震盪，極限就不存在"), W(sp.Integer(a), "忘了除以 x"),
              W(sp.Integer(1), "誤用 sin θ / θ → 1（那是 θ → 0）", "L07")],
             f"(a − 1)/x ≤ 式子 ≤ (a + 1)/x（x > 0），兩邊都 → 0。",
             check(lim_check(f"({a} + 1)/x", "oo"), 0))


def L05_choose_bounds(r):
    k = ri(r, 1, 5)
    fn = r.choice(["sin", "cos"])
    stmt = f"用夾擠定理求 \\lim_{{x \\to 0}} x^{{2}}\\{fn}\\left(\\frac{{{k}}}{{x}}\\right)，上下界函數應該選？"
    return Q(stmt, "-x^{2} 與 x^{2}",
             [W("-1 與 1", "上下界的極限不同（−1 與 1），夾不出答案"),
              W("0 與 x^{2}", f"{fn} 可以是負的，0 不是下界", "P08c"),
              W("-x^{2} 與 1", "上界的極限是 1，和下界不同")],
             f"−1 ≤ {fn}(k/x) ≤ 1 同乘 x² 得 −x² ≤ 式子 ≤ x²，兩邊極限都是 0。")


def L06_ratio(r):
    c, k = ri(r, -4, 4), ri(r, 1, 4)
    expr = sp.Abs(x - c) / (k * (x - c))
    return Q(f"求 {lim(expr, c)}", DNE,
             [W(sp.Rational(1, k), "只算了右極限"), W(sp.Rational(-1, k), "只算了左極限"),
              W(sp.Integer(0), "以為絕對值讓分子 → 0 就是 0")],
             f"右極限 1/{k}、左極限 −1/{k}，不相等，極限不存在。",
             both_sides(expr, c, sp.Rational(-1, k), sp.Rational(1, k)))


def L06_one_side(r):
    c, k = ri(r, -4, 4), ri(r, 1, 4)
    side = r.choice(["-", "+"])
    expr = k * sp.Abs(x - c) / (x - c)
    right = -k if side == "-" else k
    return Q(f"求 {lim(expr, c, side)}", sp.Integer(right),
             [W(sp.Integer(-right), f"x → c{'⁻' if side == '-' else '⁺'} 時 x − c 是{'負' if side == '-' else '正'}的", "P01b"),
              W(sp.Integer(0), "以為絕對值讓分子 → 0 就是 0"), W(DNE, "以為單邊極限也不存在")],
             f"x {'<' if side == '-' else '>'} {c} 時 |x − {c}| = {'−' if side == '-' else ''}(x − {c})。",
             check(lim_check(expr, c, side), right))


def L06_square(r):
    c = ri(r, -4, 4)
    expr = sp.Abs(x ** 2 - c * c) / (x - c)
    return Q(f"求 {lim(expr, c)}", DNE,
             [W(sp.Integer(2 * abs(c)), "只算了右極限"), W(sp.Integer(0), "以為絕對值讓分子 → 0 就是 0"),
              W(sp.Integer(2 * c), "沒有處理絕對值，直接約分")],
             f"|x² − {c * c}| = |x − {c}|·|x + {c}|，左右極限一正一負。",
             both_sides(expr, c, sp.limit(expr, x, c, "-"), sp.limit(expr, x, c, "+")))


def L07_ratio(r):
    a, b = distinct(r, 2, 1, 7)
    expr = sp.sin(a * x) / sp.sin(b * x)
    return Q(f"求 {lim(expr, 0)}", sp.Rational(a, b),
             [W(sp.Integer(1), "把 sin 直接約掉"), W(sp.Rational(b, a), "分子分母弄反"),
              W(sp.Integer(0), "代入得 0/0 就當成 0")],
             f"sin {a}x / sin {b}x = [sin {a}x / ({a}x)]·[({b}x) / sin {b}x]·({a}/{b}) → {a}/{b}。",
             check(lim_check(expr, 0), sp.Rational(a, b)))


def L07_linear(r):
    a, b = distinct(r, 2, 1, 7)
    expr = sp.sin(a * x) / (b * x)
    return Q(f"求 {lim(expr, 0)}", sp.Rational(a, b),
             [W(sp.Rational(1, b), f"以為 sin {a}x / x → 1，沒有湊出 {a}x"),
              W(sp.Integer(a), "漏了分母的係數"), W(sp.Integer(1), "以為 sin 什麼 / 什麼 都是 1")],
             f"sin {a}x / ({b}x) = (sin {a}x / {a}x)·({a}/{b}) → {a}/{b}。",
             check(lim_check(expr, 0), sp.Rational(a, b)))


def L07_tan_cos(r):
    a = ri(r, 2, 6)
    if r.random() < 0.5:
        expr = sp.tan(a * x) / x
        return Q(f"求 {lim(expr, 0)}", sp.Integer(a),
                 [W(sp.Integer(1), f"沒有湊出 {a}x"), W(sp.Rational(1, a), "係數放錯位置"),
                  W(sp.Integer(0), "代入得 0/0 就當成 0")],
                 f"tan {a}x / x = (sin {a}x / {a}x)·({a}/cos {a}x) → {a}。", check(lim_check(expr, 0), a))
    expr = (1 - sp.cos(a * x)) / x ** 2
    return Q(f"求 {lim(expr, 0)}", sp.Rational(a * a, 2),
             [W(sp.Rational(a, 2), "係數沒有平方"), W(sp.Rational(1, 2), "忘了角度是 " + f"{a}x"),
              W(sp.Integer(0), "代入得 0/0 就當成 0")],
             f"1 − cos {a}x = 2 sin²({a}x/2)，湊出 (sin({a}x/2)/({a}x/2))² 後得 {a}²/2。",
             check(lim_check(expr, 0), sp.Rational(a * a, 2)))


def L07_shift(r):
    """The special limit away from 0: the substitution moves the limit point too."""
    c = ri(r, -4, 4)
    fn = r.choice([sp.sin, sp.tan])
    expr = fn(x - c) / (x - c)
    return Q(f"令 u = {L(x - c)}，求 {lim(expr, c)}", sp.Integer(1),
             [W(sp.Integer(0), "只把 x 的值代進分子"),
              W(DNE, "看到 0/0 就以為極限不存在", "L02"),
              W(fn(sp.Integer(c)) / c, f"代換時沒有把極限的位置一起換成 u → 0，算成了 u → {c}", "P06a")],
             f"令 u = {L(x - c)}，x → {c} 時 u → 0，極限變成 \\lim_{{u \\to 0}} \\frac{{\\{fn.__name__} u}}{{u}} = 1。",
             check(lim_check(expr, c), 1))


def L08_delta(r):
    m, c = ri(r, -5, 5, (0, 1, -1)), ri(r, -4, 4)
    b = ri(r, -6, 6)
    Lv = m * c + b
    am = abs(m)
    stmt = (f"要證明 \\lim_{{x \\to {c}}} ({L(m * x + b)}) = {Lv}：對任意 ε > 0，"
            f"取 δ = ? 就能保證 0 < |x − {c}| < δ 時 |({L(m * x + b)}) − {Lv}| < ε")
    return Q(stmt, f"\\frac{{\\varepsilon}}{{{am}}}",
             [W(f"{am}\\varepsilon", "δ 和 ε 的關係弄反：|f(x) − L| = |m|·|x − c|"),
              W("\\varepsilon", "忘了 |f(x) − L| 是 |x − c| 的 |m| 倍"),
              W(f"\\varepsilon - {am}", "把倍數關係當成相減")],
             f"|f(x) − L| = {am}|x − {c}| < {am}δ，取 δ = ε/{am} 就 < ε。")


def L08_simplify(r):
    m, c = ri(r, -5, 5, (0, 1, -1)), ri(r, -4, 4, ())
    b = ri(r, -6, 6)
    Lv = m * c + b
    return Q(f"|({L(m * x + b)}) - ({Lv})| 可以化成？", f"{abs(m)}|{L(x - c)}|",
             [W(f"|{L(x - c)}| + {abs(m)}", "把提出的係數當成相加"),
              W(f"{abs(m)}|{L(x + c)}|", "提出係數時括號內的符號錯"),
              W(f"{m}|{L(x - c)}|" if m < 0 else f"|{L(x - m * c)}|", "提出負數係數時沒加絕對值" if m < 0 else "提出係數時沒有整個提出")],
             "|mx + b − (mc + b)| = |m(x − c)| = |m|·|x − c|。",
             check(f"Abs({m * x + b} - ({Lv})).subs(x, {c + 2}) - {abs(m)}*Abs({x - c}).subs(x, {c + 2})", 0))


def L08_numeric(r):
    m = ri(r, 2, 6)
    c = ri(r, -3, 3)
    b = ri(r, -5, 5)
    right = sp.Rational(1, 10 * m)
    return Q(f"f(x) = {L(m * x + b)}，要讓 |f(x) − f({c})| < \\frac{{1}}{{10}}，|x − {c}| 最大可以小於多少？", right,
             [W(sp.Rational(m, 10), "δ 和 ε 的關係弄反"), W(sp.Rational(1, 10), "忘了乘上斜率的倍數"),
              W(sp.Rational(1, 10 * m * m), "多除了一次斜率")],
             f"|f(x) − f(c)| = {m}|x − c|，要 < 1/10，就要 |x − c| < 1/{10 * m}。",
             check(f"Rational(1, 10)/{m}", right))


def L09_fill(r):
    c, b = ri(r, -5, 5), ri(r, -5, 5)
    num = sp.expand((x - c) * (x + b))
    right = c + b
    return Q(f"f(x) = {L(num / (x - c))}（x ≠ {c}），f({c}) = k。k 是多少時 f 在 x = {c} 連續？", sp.Integer(right),
             [W(sp.Integer(0), "以為代入得 0/0 就是 0"), W("沒有這樣的 k", "以為 0/0 代表無法連續"),
              W(sp.Integer(c - b), "因式分解時符號錯", "P02b")],
             f"連續要求 f({c}) = lim f(x)；約分後 f(x) = x + {b}（x ≠ {c}），極限是 {c + b}。",
             check(lim_check(num / (x - c), c), right))


def L09_join(r):
    c = ri(r, 1, 3)
    a, b = ri(r, -4, 4), ri(r, -5, 5)
    d = a * c + b - c * c
    stmt = (f"f(x) = \\begin{{cases}} {L(sp.Symbol('a') * x + b)}, & x < {c} \\\\ {L(x ** 2 + d)}, & x \\ge {c} \\end{{cases}}，"
            f"a 是多少時 f 在 x = {c} 連續？")
    return Q(stmt, sp.Integer(a),
             [W(sp.Rational(c * c + d + b, c), "移項時符號錯"),
              W(sp.Integer(c * c + d - b), f"忘了除以 {c}"),
              W(sp.Rational(c * c + d, c), f"漏了常數 {b}")],
             f"左極限 {c}a + {b} 要等於右極限與 f({c}) = {c * c + d}。",
             check(f"solve({c}*k + {b} - ({c * c + d}), k)", f"[{a}]"))


def L09_judge(r):
    c = ri(r, -3, 3)
    k = ri(r, -9, 9, (c * c,))
    stmt = f"f(x) = \\begin{{cases}} x^{{2}}, & x \\neq {c} \\\\ {k}, & x = {c} \\end{{cases}}，f 在 x = {c} 連續嗎？"
    return Q(stmt, f"不連續：極限是 {c * c}，但 f({c}) = {k}",
             [W("連續：f 在每一點都有定義", "有定義只是三個條件之一"),
              W("不連續：極限不存在", f"左右極限都是 {c * c}，極限存在"),
              W(f"不連續：f({c}) 沒有定義", f"f({c}) = {k}，有定義")],
             "連續要三個條件：有定義、極限存在、兩者相等。這題第三個條件不成立。",
             check(lim_check("x**2", c), c * c))


def L10_interval(r):
    p, q = ri(r, -6, 2, ()), ri(r, -6, 6, ())
    f = x ** 3 + p * x + q
    cand = list(range(-3, 3))
    good = [n for n in cand if f.subs(x, n) * f.subs(x, n + 1) < 0]
    bad = [n for n in cand if f.subs(x, n) * f.subs(x, n + 1) > 0]
    if len(good) != 1 or len(bad) < 2:
        raise Retry
    n = good[0]
    iv = lambda a: f"({a}, {a + 1})"
    return Q(f"下列哪個區間保證 {L(f)} = 0 至少有一個根？", iv(n),
             [W(iv(m), f"f({m}) 與 f({m + 1}) 同號，中間值定理無法保證") for m in bad],
             "多項式連續；只要 f(a)、f(b) 異號，中間值定理保證 (a, b) 內有根。",
             check(f"sign(({f}).subs(x, {n})*({f}).subs(x, {n + 1}))", -1))


def L10_statement(r):
    a = ri(r, -3, 2)
    b = a + ri(r, 1, 3)
    fa, fb = ri(r, -6, -1), ri(r, 1, 6)
    m = ri(r, fa + 1, fb - 1, ())
    return Q(f"f 在 [{a}, {b}] 連續，f({a}) = {fa}、f({b}) = {fb}。下列何者一定成立？",
             f"存在 c ∈ ({a}, {b}) 使 f(c) = {m}",
             [W(f"存在 c ∈ ({a}, {b}) 使 f(c) = {fb + 2}", f"{fb + 2} 不在 f({a}) 和 f({b}) 之間"),
              W(f"f 在 ({a}, {b}) 恰有一個根", "中間值定理只保證「至少一個」"),
              W(f"f 在 [{a}, {b}] 遞增", "中間值定理不談單調性")],
             f"任何介於 {fa} 和 {fb} 之間的值，都會被 f 取到至少一次。")


def L10_discontinuous(r):
    c = ri(r, -3, 3)
    return Q(f"能用中間值定理說明 f(x) = {L(1 / (x - c))} 在 [{c - 1}, {c + 1}] 上有根嗎？",
             f"不能：f 在 x = {c} 不連續",
             [W("能：f 的兩端一負一正", "中間值定理要求在整個區間連續"),
              W(f"能：根是 x = {c}", f"f 在 x = {c} 沒有定義，更不會等於 0"),
              W("不能：f 的兩端同號", f"f({c - 1}) = −1、f({c + 1}) = 1，其實是異號")],
             "中間值定理的前提是「在閉區間上連續」，這裡在 x = c 斷開了。")


def _rational(r, dn, dd):
    a, b = ri(r, -5, 5), ri(r, 1, 5)
    num = a * x ** dn + ri(r, -5, 5) * x ** max(dn - 1, 0) + ri(r, -5, 5, ())
    den = b * x ** dd + ri(r, -5, 5) * x ** max(dd - 1, 0) + ri(r, -5, 5, ())
    return a, b, num, den


def L11_same(r):
    n = ri(r, 1, 3)
    a, b, num, den = _rational(r, n, n)
    side = r.choice(["oo", "-oo"])
    expr = num / den
    right = sp.Rational(a, b)
    const = sp.Rational(num.subs(x, 0), den.subs(x, 0)) if den.subs(x, 0) else sp.Integer(0)
    return Q(f"求 {lim(expr, sp.oo if side == 'oo' else -sp.oo)}", right,
             [W(sp.Integer(0), "以為分母有 x 就 → 0"), W(sp.oo, "以為次方高就 → ∞"),
              W(const, "看了常數項，而不是最高次項")],
             "分子分母同除以最高次 x^n，其他項都 → 0，剩最高次係數比。",
             check(lim_check(expr, side), right))


def L11_lower(r):
    n = ri(r, 1, 2)
    a, b, num, den = _rational(r, n, n + 1)
    expr = num / den
    return Q(f"求 {lim(expr, sp.oo)}", sp.Integer(0),
             [W(sp.Rational(a, b), "分子分母次數不同，不是係數比"), W(sp.oo, "以為分子分母都 → ∞ 就是 ∞"),
              W(DNE, "以為 ∞/∞ 代表不存在")],
             "分母次數比較高，同除以分母最高次後分子 → 0。", check(lim_check(expr, "oo"), 0))


def L11_higher(r):
    a, b, num, den = _rational(r, 2, 1)
    side = r.choice(["oo", "-oo"])
    expr = num / den
    right = sp.limit(expr, x, sp.oo if side == "oo" else -sp.oo)
    return Q(f"求 {lim(expr, sp.oo if side == 'oo' else -sp.oo)}", right,
             [W(-right, "x → −∞ 時要注意 x 的奇次方是負的"), W(sp.Rational(a, b), "分子次數高，不是係數比"),
              W(sp.Integer(0), "把分子分母的角色弄反")],
             "分子次數高一次，式子像 (a/b)·x，正負看 a/b 與 x 的正負。",
             check(lim_check(expr, side), right))


def L12_minus(r):
    a, c = ri(r, -5, 5), ri(r, 1, 4)
    b, d = ri(r, -5, 5), ri(r, 1, 9)
    expr = (a * x + b) / sp.sqrt(c * c * x ** 2 + d)
    right = sp.Rational(-a, c)
    return Q(f"求 {lim(expr, -sp.oo)}", right,
             [W(-right, "x → −∞ 時 √(x²) = −x，不是 x", "P03b"), W(sp.Integer(0), "以為有根號就 → 0"),
              W(sp.Rational(a, c * c), "根號內的係數忘了開根號")],
             f"分母 = |x|·√({c * c} + {d}/x²)，x → −∞ 時 |x| = −x。",
             check(lim_check(expr, "-oo"), right))


def L12_plus(r):
    a, c = ri(r, -5, 5), ri(r, 1, 4)
    b, d = ri(r, -5, 5), ri(r, 1, 9)
    expr = (a * x + b) / sp.sqrt(c * c * x ** 2 + d)
    right = sp.Rational(a, c)
    return Q(f"求 {lim(expr, sp.oo)}", right,
             [W(-right, "x → ∞ 時 |x| = x，不用變號"), W(sp.Integer(0), "以為有根號就 → 0"),
              W(sp.Rational(a, c * c), "根號內的係數忘了開根號")],
             f"分母 = x·√({c * c} + {d}/x²)（x > 0）。", check(lim_check(expr, "oo"), right))


def L12_difference(r):
    k = ri(r, -6, 6)
    expr = sp.sqrt(x ** 2 + k * x) - x
    return Q(f"求 {lim(expr, sp.oo)}", sp.Rational(k, 2),
             [W(sp.Integer(0), "把 ∞ − ∞ 當成 0"), W(sp.Integer(k), "有理化後分母 √(x² + kx) + x 約成 x，漏了 2 倍"),
              W(sp.oo, "以為 ∞ − ∞ 一定是 ∞")],
             "乘共軛式：kx / (√(x² + kx) + x)，同除以 x 得 k/2。", check(lim_check(expr, "oo"), sp.Rational(k, 2)))


def L13_ratio(r):
    a, b = ri(r, -5, 5), ri(r, 1, 6)
    c, d = ri(r, 1, 4), ri(r, 1, 6)
    expr = (a * sp.exp(x) + b) / (c * sp.exp(x) - d)
    side = r.choice(["oo", "-oo"])
    plus, minus = sp.Rational(a, c), sp.Rational(-b, d)
    right, other = (plus, minus) if side == "oo" else (minus, plus)
    return Q(f"求 {lim(expr, sp.oo if side == 'oo' else -sp.oo)}", right,
             [W(other, "x → ∞ 與 x → −∞ 弄反：eˣ 在 −∞ 時 → 0"), W(sp.Integer(0), "以為 eˣ 項都消失"),
              W(sp.Rational(a + b, c - d) if c != d else sp.oo, "把 eˣ 當成 1")],
             "x → ∞ 時同除以 eˣ；x → −∞ 時 eˣ → 0，直接代入。", check(lim_check(expr, side), right))


def L13_growth(r):
    k = ri(r, 1, 4)
    expr = x ** k / sp.exp(x)
    return Q(f"求 {lim(expr, sp.oo)}", sp.Integer(0),
             [W(sp.oo, "以為多項式長得比 eˣ 快"), W(sp.Integer(1), "以為兩者一樣快"),
              W(DNE, "以為 ∞/∞ 代表不存在")],
             "x → ∞ 時 eˣ 比任何多項式長得快，比值 → 0。", check(lim_check(expr, "oo"), 0))


def L13_tanh(r):
    k = ri(r, 1, 3)
    side = r.choice(["oo", "-oo"])
    expr = (sp.exp(k * x) - sp.exp(-k * x)) / (sp.exp(k * x) + sp.exp(-k * x))
    right = 1 if side == "oo" else -1
    return Q(f"求 {lim(expr, sp.oo if side == 'oo' else -sp.oo)}", sp.Integer(right),
             [W(sp.Integer(-right), "兩個方向弄反"), W(sp.Integer(0), "以為分子會互相抵消"),
              W(DNE, "以為 ∞/∞ 代表不存在")],
             "x → ∞ 時同除以 e^{kx}；x → −∞ 時同除以 e^{−kx}。", check(lim_check(expr, side), right))


def L14_cancel(r):
    p, s = distinct(r, 2, -5, 5)
    if p == -s:
        raise Retry
    expr = (x - p) / sp.expand((x - p) * (x - s))
    return Q(f"f(x) = {L(expr)} 的垂直漸近線是？", f"只有 x = {s}",
             [W(f"x = {p} 和 x = {s}", f"x = {p} 約分後是洞，不是漸近線", "P02c"),
              W(f"只有 x = {p}", "把洞和漸近線弄反"), W("沒有垂直漸近線", "以為約分後就沒有漸近線")],
             f"約分後 f(x) = 1/(x − {s})（x ≠ {p}）：x = {p} 只是洞，x = {s} 的極限才是 ±∞。",
             check(f"Tuple({lim_check(expr, p)}, {lim_check(expr, s, '+')})",
                   f"Tuple({sp.Rational(1, p - s)}, oo)"))


def L14_side(r):
    c, k = ri(r, -5, 5), ri(r, -6, 6)
    side = r.choice(["-", "+"])
    expr = k / (x - c)
    right = sp.oo if (k > 0) == (side == "+") else -sp.oo
    return Q(f"求 {lim(expr, c, side)}", right,
             [W(-right, f"x → c{'⁻' if side == '-' else '⁺'} 時 x − c 是{'負' if side == '-' else '正'}的", "P04b"),
              W(sp.Integer(0), "以為分母 → 0 就是 0"), W(sp.Integer(k), "以為分母 → 0 可以忽略")],
             "分子固定、分母 → 0，式子 → ±∞；正負看分子和分母的正負。",
             check(lim_check(expr, c, side), right))


def L14_square(r):
    c, k = ri(r, -5, 5), ri(r, 1, 6)
    side = r.choice(["-", "+"])
    expr = -k / (x - c) ** 2
    return Q(f"求 {lim(expr, c, side)}", -sp.oo,
             [W(sp.oo, "(x − c)² 一定是正的，加上負號 → −∞"),
              W(sp.oo if side == "+" else sp.Integer(0), "以為左右邊的正負號會不同"),
              W(DNE, "以為無窮大就是不存在，沒有判斷方向")],
             "(x − c)² 從兩邊都是正的且 → 0，分子是負數，所以 → −∞。",
             check(lim_check(expr, c, side), "-oo"))


def L15_root(r):
    a, d = ri(r, 1, 6), ri(r, 1, 9)
    expr = a * x / sp.sqrt(x ** 2 + d)
    return Q(f"f(x) = {L(expr)} 的水平漸近線是？", f"y = {a} 與 y = {-a}",
             [W(f"只有 y = {a}", "忘了分開算 x → −∞（√(x²) = −x）", "L12"),
              W("y = 0", "以為有根號就 → 0"), W("沒有水平漸近線", "以為根號函數不會有水平漸近線")],
             "x → ∞ 時極限 a，x → −∞ 時 √(x²) = −x，極限 −a，兩條都是。",
             check(f"Tuple({lim_check(expr, 'oo')}, {lim_check(expr, '-oo')})", f"Tuple({a}, {-a})"))


def L15_rational(r):
    a, b, num, den = _rational(r, 2, 2)
    expr = num / den
    v = sp.Rational(a, b)
    if den.subs(x, 0) == 0 or v == 0:
        raise Retry
    return Q(f"f(x) = {L(expr)} 的水平漸近線是？", f"y = {L(v)}",
             [W(f"y = {L(v)} 與 y = {L(-v)}", "有理函數在 x → ±∞ 的極限相同，只有一條"),
              W("y = 0", "分子分母同次，不是 0"), W("沒有水平漸近線", "分子分母同次時有水平漸近線")],
             "同次有理函數：水平漸近線是 y = 最高次係數比，兩個方向都一樣。",
             check(f"Tuple({lim_check(expr, 'oo')}, {lim_check(expr, '-oo')})", f"Tuple({v}, {v})"))


def L15_exp(r):
    a, b = distinct(r, 2, -5, 5)
    expr = (a * sp.exp(x) + b) / (sp.exp(x) + 1)
    return Q(f"f(x) = {L(expr)} 的水平漸近線是？", f"y = {a} 與 y = {b}",
             [W(f"只有 y = {a}", "忘了 x → −∞ 時 eˣ → 0", "L13"), W(f"只有 y = {b}", "忘了 x → ∞ 的情況"),
              W(f"y = {L(sp.Rational(a + b, 2))}", "把 eˣ 當成 1")],
             "x → ∞ 時同除以 eˣ 得 a；x → −∞ 時 eˣ → 0 得 b。",
             check(f"Tuple({lim_check(expr, 'oo')}, {lim_check(expr, '-oo')})", f"Tuple({a}, {b})"))


def L16_divide(r):
    b, c, d = ri(r, -5, 5), ri(r, -6, 6, ()), ri(r, -4, 4)
    num = x ** 2 + b * x + c
    if num.subs(x, -d) == 0:
        raise Retry
    expr = num / (x + d)
    ln = lambda e: f"y = {L(e)}"
    return Q(f"f(x) = {L(expr)} 的斜漸近線是？", ln(x + b - d),
             [W(ln(x + b), "沒有做除法，直接看分子的一次項"), W(ln(x), "只取了最高次項的比"),
              W("沒有斜漸近線", "以為有理函數只有水平漸近線")],
             "長除法：f(x) = 商式 + 餘式/除式，商式就是斜漸近線。",
             check(f"Tuple({lim_check(expr / x, 'oo')}, {lim_check(expr - x, 'oo')})", f"Tuple(1, {b - d})"))


def L16_over_x(r):
    a, b, c = ri(r, 1, 5), ri(r, -5, 5), ri(r, -6, 6, ())
    expr = (a * x ** 2 + b * x + c) / x
    ln = lambda e: f"y = {L(e)}"
    return Q(f"f(x) = {L(expr)} 的斜漸近線是？", ln(a * x + b),
             [W(ln(a * x), "漏了常數項"), W(ln(a * x + c), "把常數項和一次項弄混"),
              W(f"y = {a}", "把斜率當成水平漸近線")],
             "逐項除以 x：f(x) = ax + b + c/x，c/x → 0。",
             check(f"Tuple({lim_check(expr / x, 'oo')}, {lim_check(expr - a * x, 'oo')})", f"Tuple({a}, {b})"))


def L16_degree(r):
    k = ri(r, -5, 5)
    if r.random() < 0.5:
        expr = (x ** 3 + k) / (x ** 2 + 1)
        return Q(f"f(x) = {L(expr)} 的斜漸近線是？", "y = x",
                 [W(f"y = x + {k}" if k else "y = x + 1", "把常數項當成截距"), W("y = 0", "以為分母有 x² 就 → 0"),
                  W("沒有斜漸近線", "分子次數多一次，就有斜漸近線")],
                 "x³ + k = x(x² + 1) − x + k，餘式次數 < 除式，所以斜漸近線 y = x。",
                 check(f"Tuple({lim_check(expr / x, 'oo')}, {lim_check(expr - x, 'oo')})", "Tuple(1, 0)"))
    expr = (x ** 3 + k) / (x + 2)
    return Q(f"f(x) = {L(expr)} 有斜漸近線嗎？", "沒有：分子比分母高兩次，商式是二次式",
             [W("有，y = x", "只看了最高次項比"), W("有，y = x - 2", "商式取了一部分"),
              W("有，y = 1", "把係數比當成漸近線")],
             "只有分子剛好比分母高一次時，商式才是直線（斜漸近線）。",
             check(lim_check(expr / x, "oo"), "oo"))


# ═════════════ 導數 ═════════════

def D01_velocity(r):
    a, t0 = ri(r, 2, 6), ri(r, 1, 5)
    s = a * t ** 2
    return Q(f"位置 s(t) = {L(s)}，求 t = {t0} 時的瞬時速度", sp.Integer(2 * a * t0),
             [W(sp.Integer(a * t0 * t0), "把位置當成速度"),
              W(sp.Integer(a * t0), f"算成 0 到 {t0} 的平均速度"),
              W(sp.Integer(2 * a), "沒有代入 t")],
             "瞬時速度 = lim_(h→0) [s(t₀ + h) − s(t₀)]/h，平均速度的極限。",
             check(f"limit(({s.subs(t, t0 + h)} - {s.subs(t, t0)})/h, h, 0)", 2 * a * t0))


def D01_average(r):
    p, q = sorted(distinct(r, 2, -4, 6))
    return Q(f"f(x) = x^{{2}} 在區間 [{p}, {q}] 的平均變化率是？", sp.Integer(p + q),
             [W(sp.Integer(q * q - p * p), "忘了除以區間長度"), W(sp.Integer(2 * q), "算成右端點的瞬時變化率"),
              W(sp.Rational(q * q - p * p, 2), "除以 2 而不是區間長度")],
             "平均變化率 = [f(b) − f(a)]/(b − a)，就是割線斜率。",
             check(f"(({q})**2 - ({p})**2)/(({q}) - ({p}))", p + q))


def D01_linear_term(r):
    a, b, t0 = ri(r, 1, 5), ri(r, -6, 6), ri(r, 1, 4)
    s = a * t ** 2 + b * t
    right = 2 * a * t0 + b
    return Q(f"位置 s(t) = {L(s)}，求 t = {t0} 時的瞬時速度", sp.Integer(right),
             [W(s.subs(t, t0), "把位置當成速度"), W(sp.Integer(2 * a * t0), "漏了一次項的貢獻"),
              W(sp.Integer(a * t0 + b), f"算成 0 到 {t0} 的平均速度")],
             "瞬時速度是割線斜率在 h → 0 的極限：2at₀ + b。",
             check(f"limit(({s.subs(t, t0 + h)} - ({s.subs(t, t0)}))/h, h, 0)", right))


def D02_quadratic(r):
    b, a = ri(r, -5, 5), ri(r, -4, 4)
    f = x ** 2 + b * x
    right = 2 * a + b
    return Q(f"用定義求 f(x) = {L(f)} 在 x = {a} 的導數 f'({a})", sp.Integer(right),
             [W(f.subs(x, a), "算成函數值 f(a)"), W(sp.Integer(2 * a), "漏了一次項"),
              W(sp.Integer(b), "漏了 x² 的部分")],
             "f'(a) = lim_(h→0) [f(a + h) − f(a)]/h = 2a + b。",
             check(f"limit((({f}).subs(x, {a} + h) - ({f}).subs(x, {a}))/h, h, 0)", right))


def D02_recognize(r):
    n, a = ri(r, 2, 4), ri(r, 1, 3)
    expr = ((a + h) ** n - a ** n) / h
    right = n * a ** (n - 1)
    return Q(f"\\lim_{{h \\to 0}} \\frac{{({a}+h)^{{{n}}} - {a ** n}}}{{h}} 等於多少？", sp.Integer(right),
             [W(sp.Integer(0), "代入 h = 0 得 0/0 就當成 0"), W(sp.Integer(a ** n), "算成函數值"),
              W(sp.Integer(n * a ** n), "導數公式指數沒減 1")],
             f"這是 f(x) = x^{n} 在 x = {a} 的導數定義，f'({a}) = {n}·{a}^{n - 1}。",
             check(lim_check(expr, 0, var="h"), right))


def D02_reciprocal(r):
    k, a = ri(r, 1, 6), ri(r, 1, 4)
    expr = (k / (a + h) - sp.Rational(k, a)) / h
    right = sp.Rational(-k, a * a)
    return Q(f"用定義求 f(x) = {L(k / x)} 在 x = {a} 的導數", right,
             [W(-right, "通分後分子符號弄反", "P01a"), W(sp.Rational(-k, a), "分母只乘了一個 a"),
              W(sp.Integer(0), "代入 h = 0 得 0/0 就當成 0")],
             f"[k/(a + h) − k/a]/h = −k/(a(a + h)) → −k/a²。",
             check(lim_check(expr, 0, var="h"), right))


def _ld_rd(f1, f2, c):
    """Left and right derivative limits of a piecewise f (f1 for x ≤ c, f2 for x > c)."""
    return (f"limit((({f1}).subs(x, {c} + h) - ({f1}).subs(x, {c}))/h, h, 0, '-')",
            f"limit((({f2}).subs(x, {c} + h) - ({f1}).subs(x, {c}))/h, h, 0, '+')")


def D03_smooth(r):
    c = ri(r, -3, 3, ())
    f1, f2 = x ** 2, 2 * c * x - c * c
    left, right_d = _ld_rd(f1, f2, c)
    return Q(f"{cases(f1, f2, c, '\\le', '>')}，f 在 x = {c} 可微嗎？", f"可微，f'({c}) = {2 * c}",
             [W("不可微，因為是分段函數", "分段函數也可能可微，要算左右導數"),
              W(f"可微，f'({c}) = {c * c}", "把函數值當成導數"),
              W("不可微，左右導數不同", f"左右導數都是 {2 * c}")],
             f"先確認連續（兩段在 x = {c} 都等於 {c * c}），再算左右導數：都是 {2 * c}。",
             check(f"Tuple({left}, {right_d})", f"Tuple({2 * c}, {2 * c})"))


def D03_kink(r):
    c = ri(r, -3, 3, ())
    m = ri(r, -5, 5, (2 * c,))
    f1, f2 = x ** 2, m * x + c * c - m * c
    left, right_d = _ld_rd(f1, f2, c)
    return Q(f"{cases(f1, f2, c, '\\le', '>')}，f 在 x = {c} 可微嗎？",
             f"不可微：左導數 {2 * c}、右導數 {m}",
             [W(f"可微，f'({c}) = {2 * c}", "只算了左導數"), W(f"可微，f'({c}) = {m}", "只算了右導數"),
              W("不可微，因為不連續", f"兩段在 x = {c} 都等於 {c * c}，是連續的")],
             "連續，但左右導數不相等，在接點形成尖角。",
             check(f"Tuple({left}, {right_d})", f"Tuple({2 * c}, {m})"))


def D03_jump(r):
    c = ri(r, -3, 3, ())
    d = ri(r, -5, 5, (c * c - c,))
    f1, f2 = x ** 2, x + d
    return Q(f"{cases(f1, f2, c, '\\le', '>')}，f 在 x = {c} 可微嗎？", f"不可微：f 在 x = {c} 不連續",
             [W(f"可微，f'({c}) = {2 * c}", "只看了左段的導數"),
              W("可微，f'(" + f"{c}) = 1", "只看了右段的導數"),
              W(f"不可微，但 f 在 x = {c} 連續", f"左邊趨近 {c * c}、右邊趨近 {c + d}，不連續")],
             "可微必連續；先檢查連續，不連續就一定不可微。",
             check(f"Tuple(({f1}).subs(x, {c}), {lim_check(f2, c, '+')})", f"Tuple({c * c}, {c + d})"))


def D04_sign(r):
    p = ri(r, -4, 4, ())
    if r.random() < 0.5:
        stmt, right = (f"f 在 (−∞, {p}) 遞減、在 ({p}, ∞) 遞增，f' 的正負如何？",
                       f"x < {p} 時 f' < 0，x > {p} 時 f' > 0")
        wrongs = [W(f"x < {p} 時 f' > 0，x > {p} 時 f' < 0", "遞增、遞減和 f' 的正負對應反了"),
                  W("f' 都 > 0", "以為 f 有遞增就是 f' > 0"),
                  W(f"x < {p} 時 f' < 0，x > {p} 時 f' < 0", "以為 f' 的正負跟 f 的值有關")]
    else:
        stmt, right = (f"f 在 (−∞, {p}) 遞增、在 ({p}, ∞) 遞減，f'({p}) 若存在，等於多少？", "0")
        wrongs = [W("f 的最大值", "把 f'(p) 和 f(p) 弄混"), W("1", "以為轉折點的斜率是 1"),
                  W(f"不一定，要看 f({p})", "f' 存在時，高點的切線一定水平")]
    return Q(stmt, right, wrongs, "f' > 0 ⇔ f 遞增；f' < 0 ⇔ f 遞減；切線水平時 f' = 0。")


def D04_from_derivative(r):
    p, q = sorted(distinct(r, 2, -4, 4, ()))
    fp = sp.expand((x - p) * (x - q))
    return Q(f"f'(x) = {L(fp)}，f 在哪個範圍遞減？", f"{p} < x < {q}",
             [W(f"x < {p} 或 x > {q}", "那是 f' > 0（遞增）的範圍"), W(f"x > {q}", "只看了一個因式"),
              W(f"x < {p}", "只看了一個因式")],
             "f 遞減 ⇔ f' < 0；f' 開口向上，兩根之間是負的。",
             check(f"solveset({fp} < 0, x, Reals)", f"Interval.open({p}, {q})"))


def D04_shape(r):
    kind = r.choice(["quad", "cubic", "line"])
    if kind == "quad":
        return Q("f 是二次函數（拋物線），f' 的圖形是？", "一條斜直線",
                 [W("另一條拋物線", "求導後次數會降一次"), W("一條水平線", "那是一次函數的導函數"),
                  W("和 f 一樣的圖形", "以為導函數和原函數圖形相同")],
                 "二次函數微分後是一次函數，圖形是斜直線，過 x 軸的點對應拋物線頂點。")
    if kind == "cubic":
        return Q("f 是三次函數，有一個高點和一個低點，f' 的圖形是？", "和 x 軸交兩點的拋物線",
                 [W("一條斜直線", "三次函數微分後是二次"), W("和 x 軸交三點的三次曲線", "求導後次數會降一次"),
                  W("一條水平線", "那是一次函數的導函數")],
                 "高點、低點的切線水平，f' = 0，所以 f' 和 x 軸交於這兩個 x。")
    return Q("f 的圖形是斜率為負的直線，f' 的圖形是？", "在 x 軸下方的水平線",
             [W("在 x 軸上方的水平線", "斜率是負的"), W("一條斜直線", "直線的斜率處處相同"),
              W("和 x 軸重合", "那是水平線的導函數")],
             "直線的斜率處處相同，所以 f' 是常數，斜率負就是 x 軸下方的水平線。")


def D05_abs(r):
    c, k, d = ri(r, -4, 4), ri(r, 1, 4), ri(r, -5, 5)
    expr = k * sp.Abs(x - c) + d
    return Q(f"f(x) = {L(expr)} 在 x = {c} 連續嗎？可微嗎？", "連續，但不可微",
             [W("連續，也可微", "尖點處左右導數不同"), W("不連續，也不可微", "絕對值函數處處連續"),
              W("不連續，但可微", "可微一定連續，不可能可微卻不連續")],
             f"左導數 −{k}、右導數 {k}，在 x = {c} 是尖點；但圖形沒有斷開，所以連續。",
             check(f"Tuple({lim_check(expr, c)}, limit((({expr}).subs(x, {c} + h) - ({expr}).subs(x, {c}))/h, h, 0, '+'),"
                   f" limit((({expr}).subs(x, {c} + h) - ({expr}).subs(x, {c}))/h, h, 0, '-'))",
                   f"Tuple({d}, {k}, {-k})"))


def D05_smooth_abs(r):
    c = ri(r, -4, 4)
    if r.random() < 0.5:
        expr = (x - c) * sp.Abs(x - c)
        return Q(f"f(x) = {L(expr)} 在 x = {c} 可微嗎？", f"可微，f'({c}) = 0",
                 [W("不可微，因為有絕對值就有尖點", "左右導數都是 0，沒有尖點"),
                  W("不可微，因為不連續", "這個函數連續"), W(f"可微，f'({c}) = 1", "導數用定義算是 0")],
                 "[f(c + h) − f(c)]/h = h|h|/h = |h| → 0，左右導數都是 0。",
                 check(f"limit((({expr}).subs(x, {c} + h))/h, h, 0)", 0))
    expr = sp.cbrt(x - c) if c else sp.cbrt(x)
    return Q(f"f(x) = \\sqrt[3]{{{L(x - c)}}} 在 x = {c} 連續嗎？可微嗎？", "連續，但不可微（垂直切線）",
             [W("連續，也可微", "差商 → ∞，切線垂直，不可微"), W("不連續", "立方根處處連續"),
              W("不連續，但可微", "可微一定連續")],
             "[f(c + h) − f(c)]/h = h^{1/3}/h = h^{−2/3} → ∞：切線是垂直的。",
             check(f"limit((({expr}).subs(x, {c} + h) - ({expr}).subs(x, {c}))/h, h, 0, '+')", "oo"))


def D05_implication(r):
    c = ri(r, -3, 3)
    return Q(f"已知 f 在 x = {c} 可微，下列何者一定成立？", f"f 在 x = {c} 連續",
             [W(f"f' 在 x = {c} 連續", "f 可微不保證 f' 連續"),
              W(f"f({c}) = 0", "可微和函數值無關"),
              W(f"f 在 x = {c} 附近遞增", "可微不決定遞增或遞減")],
             "可微 ⇒ 連續；反過來不一定（例如 |x| 在 0）。")


def D06_power(r):
    n, a = ri(r, 2, 3), ri(r, -3, 3)
    f = x ** n
    m = n * a ** (n - 1)
    right = sp.expand(m * (x - a) + a ** n)
    ln = lambda e: f"y = {L(e)}"
    return Q(f"求 y = {L(f)} 在 x = {a} 的切線方程式", ln(right),
             [W(ln(sp.expand(a ** n * (x - a) + a ** n)), "把函數值當成斜率"),
              W(ln(m * x), "斜率對了，但沒有過切點"),
              W(ln(sp.expand(m * (x - a ** n) + a)), "點斜式的 x、y 座標對調")],
             f"斜率 f'({a}) = {m}，切點 ({a}, {a ** n})，用點斜式。",
             check(f"expand(diff({f}, x).subs(x, {a})*(x - ({a})) + ({f}).subs(x, {a}))", right))


def D06_quadratic(r):
    a, b, c, x0 = ri(r, 1, 3), ri(r, -4, 4), ri(r, -5, 5), ri(r, -3, 3)
    f = a * x ** 2 + b * x + c
    m, y0 = 2 * a * x0 + b, f.subs(x, x0)
    right = sp.expand(m * (x - x0) + y0)
    ln = lambda e: f"y = {L(e)}"
    return Q(f"求 y = {L(f)} 在 x = {x0} 的切線方程式", ln(right),
             [W(ln(sp.expand(m * (x + x0) + y0)), "點斜式寫成 y − y₀ = m(x + x₀)"),
              W(ln(m * x + y0), "直接把 y₀ 當截距"),
              W(ln(sp.expand((2 * a * x0) * (x - x0) + y0)), "斜率漏了一次項的 b")],
             f"f'(x) = {L(2 * a * x + b)}，斜率 f'({x0}) = {m}，切點 ({x0}, {y0})。",
             check(f"expand(diff({f}, x).subs(x, {x0})*(x - ({x0})) + ({f}).subs(x, {x0}))", right))


def D06_reciprocal(r):
    k, a = ri(r, 1, 4), r.choice([1, 2, -1, -2])
    f = k / x
    m, y0 = sp.Rational(-k, a * a), sp.Rational(k, a)
    right = sp.expand(m * (x - a) + y0)
    ln = lambda e: f"y = {L(e)}"
    return Q(f"求 y = {L(f)} 在 x = {a} 的切線方程式", ln(right),
             [W(ln(sp.expand(-m * (x - a) + y0)), "1/x 的導數是 −1/x²，斜率是負的"),
              W(ln(sp.expand(y0 * (x - a) + y0)), "把函數值當成斜率"),
              W(ln(m * x), "沒有過切點")],
             f"f'(x) = −{k}/x²，斜率 {L(m)}，切點 ({a}, {L(y0)})。",
             check(f"expand(diff({f}, x).subs(x, {a})*(x - ({a})) + ({f}).subs(x, {a}))", right))


# ═════════════ 微分法則 ═════════════

def _signed(c, term):
    """' + 3x^{-2}' / ' - 3x^{-2}' for building rewritten forms by hand."""
    coef = "" if abs(c) == 1 else abs(c)
    return f" + {coef}{term}" if c > 0 else f" - {coef}{term}"


def R01_rewrite(r):
    a, b, n, c = ri(r, 2, 6), ri(r, -5, 5), ri(r, 2, 3), ri(r, 1, 9)
    root, frac = a * sp.sqrt(x), b / x ** n
    f = root + frac + c
    right = sp.diff(f, x)
    return Q(f"求 y = {L(f)} 的導數 y'", right,
             [W(root / 2 + sp.diff(frac, x), f"√x 的導數寫成 √x/2"),
              W(sp.diff(root, x) + b / (n * x ** (n - 1)), f"沒有先把 1/x^{n} 改寫成 x^(−{n})，直接對分母微分"),
              W(right + c, f"常數 {c} 的導數沒有變成 0"),
              W(sp.diff(root, x) - n * b / x ** (n - 1), f"負次方減 1 時往錯的方向算（−{n} − 1 算成 −{n - 1}）", "P03a")],
             f"先改寫成 y = {a}x^{{1/2}}{_signed(b, f'x^{{-{n}}}')} + {c}，再逐項用冪次法則；常數的導數是 0。",
             check(f"diff({f}, x)", right))


def R01_value(r):
    # not x0 = 1: there "forgot to subtract 1" gives the right answer
    a, m, b, c, x0 = ri(r, 1, 4), ri(r, 3, 5), ri(r, -6, 6), ri(r, 1, 9), r.choice([-1, 2, -2])
    f = a * x ** m + b * x + c
    right = sp.Integer(a * m * x0 ** (m - 1) + b)
    if len({right, a * m * x0 ** m + b, right + c, f.subs(x, x0)}) < 4:
        raise Retry
    return Q(f"f(x) = {L(f)}，求 f'({x0})", right,
             [W(sp.Integer(a * m * x0 ** m + b), "次方拿下來之後沒有減 1"),
              W(right + c, f"常數 {c} 的導數沒有變成 0"),
              W(f.subs(x, x0), f"沒有求導，算成函數值 f({x0})")],
             f"f'(x) = {L(sp.diff(f, x))}，代入 x = {x0}。",
             check(f"diff({f}, x).subs(x, {x0})", right))


def R01_root(r):
    p, q = r.choice([(1, 3), (2, 3), (1, 4), (3, 2), (3, 4), (2, 5)])
    k = ri(r, 1, 6)
    rad = "x" if p == 1 else f"x^{{{p}}}"
    root = f"\\sqrt{{{rad}}}" if q == 2 else f"\\sqrt[{q}]{{{rad}}}"
    e = sp.Rational(p, q)
    f = k * x ** e
    right = sp.diff(f, x)
    return Q(f"x > 0 時，求 y = {'' if k == 1 else k}{root} 的導數", right,
             [W(sp.diff(k * x ** (1 / e), x), "根號改寫成冪次時，分子分母弄反", "P03a"),
              W(k * e * x ** e, "次方拿下來之後沒有減 1"),
              W(k * e * x ** (e + 1), "次方加 1 而不是減 1")],
             f"先改寫成 {'' if k == 1 else k}x^{{{p}/{q}}}，再用冪次法則：次方拿下來，再減 1。",
             check(f"diff({f}, x)", right))


def R02_sum(r):
    a, b, n, sgn = ri(r, 2, 5), r.choice([2, 3, 5, 10]), ri(r, 2, 4), r.choice([1, -1])
    power = sgn * x ** n
    f = a * sp.exp(x) + b ** x + power
    rest = sp.diff(power, x)
    right = sp.diff(f, x)
    return Q(f"求 y = {L(f)} 的導數", right,
             [W(a * sp.exp(x) + b ** x + rest, f"({b}ˣ)′ 漏掉 ln {b}"),
              W(a * sp.exp(x) + x * b ** (x - 1) + rest, f"把 {b}ˣ 當成冪次，寫成 x·{b}ˣ⁻¹"),
              W(a * sp.exp(x) + b ** x / sp.log(b) + rest, f"ln {b} 放到分母"),
              W(a * x * sp.exp(x - 1) + b ** x * sp.log(b) + rest, "把 eˣ 當成冪次")],
             f"(eˣ)′ = eˣ，({b}ˣ)′ = {b}ˣ ln {b}，xⁿ 用冪次法則。",
             check(f"diff({f}, x)", right))


def R02_value(r):
    a, b, x0 = ri(r, 1, 5), r.choice([2, 3, 5, 10]), r.choice([1, 2])   # x0 = 0 makes x·bˣ⁻¹ zero
    f = a * b ** x
    right = a * b ** x0 * sp.log(b)
    if a * b ** x0 == a * x0 * b ** (x0 - 1):   # b = 2, x0 = 2: two wrong options coincide
        raise Retry
    return Q(f"f(x) = {L(f)}，求 f'({x0})", right,
             [W(sp.Integer(a * b ** x0), f"漏掉 ln {b}"),
              W(sp.Integer(a * x0 * b ** (x0 - 1)), f"把 {b}ˣ 當成冪次，寫成 x·{b}ˣ⁻¹"),
              W(a * b ** x0 / sp.log(b), f"ln {b} 放到分母")],
             f"f'(x) = {L(a * b ** x * sp.log(b))}，代入 x = {x0}。",
             check(f"diff({f}, x).subs(x, {x0})", right))


def R02_compare(r):
    k = ri(r, 2, 5)
    f = x ** k + k ** x
    right = sp.diff(f, x)
    return Q(f"求 y = {L(f)} 的導數", right,
             [W(k * x ** (k - 1) + x * k ** (x - 1), f"把 {k}ˣ 也當成冪次"),
              W(k * x ** (k - 1) + k ** x, f"({k}ˣ)′ 漏掉 ln {k}"),
              W(x ** k * sp.log(x) + k ** x * sp.log(k), f"把 x^{k} 也當成指數函數")],
             f"x^{k} 的底數是變數、次方固定，用冪次法則；{k}ˣ 的底數固定、變數在次方，(aˣ)′ = aˣ ln a。",
             check(f"diff({f}, x)", right))


def R03_quotient(r):
    a, b = ri(r, -5, 5), ri(r, -4, 4)
    if a == -b ** 2:          # x² + a would cancel with x + b
        raise Retry
    num, den = x ** 2 + a, x + b
    top = sp.expand(2 * x * den - num)
    right = top / den ** 2
    return Q(f"求 y = {L(num / den)} 的導數", right,
             [W(-top / den ** 2, "除法律分子的兩項順序相反（差一個負號）"),
              W(top / den, "除法律的分母忘了平方"),
              W(2 * x, "分子、分母各自微分再相除")],
             f"分子 f'g − fg' = 2x({L(den)}) − ({L(num)}) = {L(top)}，分母 g² = {L(den ** 2)}。",
             check(f"diff({num / den}, x)", right))


def R03_product(r):
    a, b, c, d, x0 = ri(r, 1, 3), ri(r, -4, 4), ri(r, 1, 4), ri(r, -5, 5), ri(r, -2, 2)
    u, v = a * x ** 2 + b, c * x + d
    du, dv, u0, v0 = 2 * a * x0, c, u.subs(x, x0), v.subs(x, x0)
    right = sp.Integer(du * v0 + u0 * dv)
    if len({right, du * dv, du * v0, u0 * dv}) < 4:   # u or v is 0 at x0: a wrong option is right
        raise Retry
    # the factors are written by hand: SymPy would reorder them and the explanation's u, v with them
    return Q(f"f(x) = \\left({L(u)}\\right)\\left({L(v)}\\right)，求 f'({x0})", right,
             [W(sp.Integer(du * dv), "乘積的導數寫成導數的乘積"),
              W(sp.Integer(du * v0), "只算了 u′v，漏掉 uv′"),
              W(sp.Integer(u0 * dv), "只算了 uv′，漏掉 u′v")],
             f"令 u = {L(u)}、v = {L(v)}：u'({x0}) = {du}、v({x0}) = {v0}、u({x0}) = {u0}、v'({x0}) = {dv}，"
             f"(uv)′ = u′v + uv′ = ({du})({v0}) + ({u0})({dv}) = {right}。",
             check(f"diff(({u})*({v}), x).subs(x, {x0})", right))


def R03_linear(r):
    a, b, c, d = ri(r, 1, 5), ri(r, -5, 5), ri(r, 1, 3), ri(r, -5, 5)
    det = a * d - b * c
    if det == 0:
        raise Retry
    num, den = a * x + b, c * x + d
    right = det / den ** 2
    return Q(f"求 y = {L(num / den)} 的導數", right,
             [W(-det / den ** 2, "除法律分子的兩項順序相反（差一個負號）"),
              W(det / den, "除法律的分母忘了平方"),
              W(sp.Rational(a, c), "分子、分母各自微分再相除")],
             f"分子 {a}({L(den)}) − ({L(num)})·{c}，x 項互相抵消，剩 {det}；分母 ({L(den)})²。",
             check(f"diff({num / den}, x)", right))


def R05_root(r):
    a, m, c = ri(r, 1, 3), r.choice([2, 3]), ri(r, 1, 9)
    g = a * x ** m + c
    dg = sp.diff(g, x)
    right = dg / (2 * sp.sqrt(g))
    return Q(f"求 y = {L(sp.sqrt(g))} 的導數", right,
             [W(1 / (2 * sp.sqrt(g)), f"外層求導後漏乘內層的導數 {L(dg)}"),
              W(1 / (2 * sp.sqrt(dg)), "內層也換成導數再代入外層"),
              W(dg * sp.sqrt(g) / 2, "外層 u^(1/2) 的次方拿下來之後沒有減 1", "R01"),
              W(dg / sp.sqrt(g), "外層的 ½ 漏掉了", "R01")],
             f"內層 u = {L(g)}，外層 √u 求導得 1/(2√u)，再乘內層的導數 {L(dg)}。",
             check(f"diff(sqrt({g}), x)", right))


def R05_power(r):
    a, b, n = ri(r, 1, 4), ri(r, -5, 5), ri(r, 3, 6)
    g = a * x ** 2 + b
    dg = 2 * a * x
    right = n * g ** (n - 1) * dg
    return Q(f"求 y = {L(g ** n)} 的導數", right,
             [W(n * g ** (n - 1), f"外層求導後漏乘內層的導數 {L(dg)}"),
              W(n * dg ** (n - 1), "內層也換成導數再代入外層"),
              W(n * g ** n * dg, "外層的次方拿下來之後沒有減 1", "R01")],
             f"外層 u^{n} 求導得 {n}u^{n - 1}（u = {L(g)} 不動），再乘內層的導數 {L(dg)}。",
             check(f"diff(({g})**{n}, x)", right))


def R05_nested(r):
    # f = ((a x + b)² + c)ⁿ at x0: three layers, the innermost derivative a ≠ 1
    a, b, c, n, x0 = ri(r, 2, 3), ri(r, -4, 4), ri(r, 1, 3), r.choice([2, 3]), ri(r, -2, 2)
    u = a * x0 + b
    if not 0 < abs(u) <= 2:         # u = 0 makes every option 0; |u| > 2 makes six-digit answers
        raise Retry
    mid = u ** 2 + c
    right = sp.Integer(n * mid ** (n - 1) * 2 * u * a)
    wrongs = [n * mid ** (n - 1) * 2 * u, n * mid ** (n - 1), n * mid ** n * 2 * u * a]
    if len({right, *wrongs}) < 4:
        raise Retry
    f = ((a * x + b) ** 2 + c) ** n
    inner = L(a * x + b)
    return Q(f"f(x) = \\left(\\left({inner}\\right)^{{2}} + {c}\\right)^{{{n}}}，求 f'({x0})", right,
             [W(sp.Integer(wrongs[0]), f"多層合成只乘到第二層，漏乘最內層 {inner} 的導數 {a}"),
              W(sp.Integer(wrongs[1]), "只對最外層求導，漏乘內層的導數"),
              W(sp.Integer(wrongs[2]), "最外層的次方拿下來之後沒有減 1", "R01")],
             f"由外往內：{n}(…){'' if n == 2 else f'^{{{n - 1}}}'} · 2({inner}) · {a}。x = {x0} 時 {inner} = {u}、"
             f"中間層 = ({u})² + {c} = {mid}，f′({x0}) = {n} · {mid ** (n - 1)} · 2 · ({u}) · {a} = {right}。",
             check(f"diff({f}, x).subs(x, {x0})", right))


def R05b_base(r):
    b, p = r.choice([2, 3, 5, 10]), ri(r, -5, 5)
    g = x ** 2 + p * x
    dg = sp.diff(g, x)
    E = sp.Pow(b, g, evaluate=False)
    right = dg * b ** g * sp.log(b)
    return Q(f"求 y = {b}^{{{L(g)}}} 的導數", right,
             [W(dg * b ** g, f"(aᵘ)′ 漏掉 ln {b}", "R02"),
              W(b ** g * sp.log(b), f"外層求導後漏乘內層的導數 {L(dg)}", "R05"),
              W(g * b ** (g - 1), f"把 {b}^{{u}} 當成冪次，寫成 u·{b}^(u−1)", "R02"),
              W(dg * b ** g / sp.log(b), f"ln {b} 放到分母", "R02")],
             f"內層 u = {L(g)}，外層 {b}ᵘ 求導得 {b}ᵘ ln {b}，再乘內層的導數 {L(dg)}。",
             check(f"diff({E}, x)", right))


def R05b_exp(r):
    k, a, m = ri(r, 1, 4), ri(r, -4, 4, exclude=(0, 1)), r.choice([2, 3])
    g = a * x ** m
    dg = sp.diff(g, x)
    right = k * dg * sp.exp(g)
    return Q(f"求 y = {L(k * sp.exp(g))} 的導數", right,
             [W(k * sp.exp(g), "以為 e 的任何次方求導都是自己，漏乘內層的導數", "R05"),
              W(k * g * sp.exp(g - 1), "把 e^u 當成冪次，寫成 u·e^(u−1)", "R02"),
              W(k * sp.exp(dg), "內層也換成導數再代入外層", "R05")],
             f"(e^u)′ = e^u（u = {L(g)} 不動），再乘內層的導數 {L(dg)}。",
             check(f"diff({k * sp.exp(g)}, x)", right))


def R05b_value(r):
    # f = k e^{x² − c x} at a root of the exponent, so e^0 = 1 and the answer is an integer
    k, c = ri(r, 1, 3), ri(r, -4, 4, exclude=(0, 1, -1))
    x0 = r.choice([0, c])
    g = x ** 2 - c * x
    slope = 2 * x0 - c
    right = sp.Integer(k * slope)
    return Q(f"f(x) = {L(k * sp.exp(g))}，求 f'({x0})", right,
             [W(sp.Integer(k), "以為 e 的任何次方求導都是自己，漏乘內層的導數", "R05"),
              W(sp.Integer(0), "把 e^u 當成冪次，寫成 u·e^(u−1)", "R02"),
              W(k * sp.exp(slope), "內層也換成導數再代入外層", "R05")],
             f"f′(x) = {L(k * (2 * x - c) * sp.exp(g))}；x = {x0} 時次方是 0、e⁰ = 1，f′({x0}) = {right}。",
             check(f"diff({k * sp.exp(g)}, x).subs(x, {x0})", right))


def R04_product(r):
    m, a, trig = ri(r, 1, 3), ri(r, 2, 4), r.choice([sp.sin, sp.cos])
    p, s = x ** m, trig(a * x)
    dp = sp.diff(p, x)
    ds = sp.diff(s, x)                       # a·cos(ax) or −a·sin(ax)
    outer = ds / a                           # cos(ax) or −sin(ax)
    right = dp * s + p * ds
    wrongs = [W(dp * s - p * ds, "(cos u)′ 漏掉負號" if trig is sp.cos else "(sin u)′ 寫成 −cos u"),
              W(dp * s + p * outer, f"外層求導後漏乘內層 {a}x 的導數 {a}", "R05"),
              W(dp * ds, "乘積的導數寫成導數的乘積", "R03"),
              W(dp * s + p * outer.subs(x, 1),
                "cos(u) 的導數寫成 −sin(u′)" if trig is sp.cos else "sin(u) 的導數寫成 cos(u′)")]
    return Q(f"求 y = {L(p * s)} 的導數", right, wrongs,
             f"乘法律：({L(p)})′ 乘 {L(s)}，加上 {L(p)} 乘 {L(s)} 的導數；連鎖律：{L(s)} 的導數是 {L(ds)}。",
             check(f"diff({p * s}, x)", right))


def R04_power(r):
    n, trig = ri(r, 2, 4), r.choice([sp.sin, sp.cos, sp.tan])
    u = trig(x)
    du = sp.sec(x) ** 2 if trig is sp.tan else sp.diff(u, x)
    right = n * u ** (n - 1) * du
    wrong_sign = {sp.sin: (-n * u ** (n - 1) * sp.cos(x), "(sin x)′ 寫成 −cos x"),
                  sp.cos: (n * u ** (n - 1) * sp.sin(x), "(cos x)′ 漏掉負號"),
                  sp.tan: (n * u ** (n - 1) * sp.sec(x) * sp.tan(x), "把 (tan x)′ 和 (sec x)′ 搞混，寫成 sec x tan x")}[trig]
    name = L(u)
    return Q(f"求 y = {L(u ** n)} 的導數", right,
             [W(n * u ** (n - 1), f"外層 u^{n} 求導後漏乘內層 {name} 的導數", "R05"),
              W(du ** n, "外層和內層都直接換成導數"),
              W(*wrong_sign)],
             f"{L(u ** n)} = ({name})^{n}，外層求導得 {L(n * u ** (n - 1))}，再乘內層的導數 {L(du)}。",
             check(f"diff({u ** n}, x)", right))


def R04_value(r):
    k, a, trig = ri(r, 1, 3), ri(r, 2, 4), r.choice([sp.sin, sp.cos])
    # avoid π/4 (sin = cos makes options coincide) and angles where the derivative is 0
    angle = r.choice([sp.pi / 3, sp.pi / 6, sp.pi] if trig is sp.sin else [sp.pi / 3, sp.pi / 6, sp.pi / 2])
    x0 = angle / a
    f = k * trig(a * x)
    right = sp.diff(f, x).subs(x, x0)
    outer = right / a                                 # derivative without the inner factor
    return Q(f"f(x) = {L(f)}，求 f'\\left({L(x0)}\\right)", right,
             [W(outer, f"外層求導後漏乘內層 {a}x 的導數 {a}", "R05"),
              W(-right, "(cos u)′ 漏掉負號" if trig is sp.cos else "(sin u)′ 寫成 −cos u"),
              W(f.subs(x, x0), f"沒有求導，算成函數值 f({L(x0)})")],
             f"f′(x) = {L(sp.diff(f, x))}；x = {L(x0)} 時 {a}x = {L(angle)}。",
             check(f"diff({f}, x).subs(x, {x0})", right))


def R07_ln(r):
    a, m, b = ri(r, 1, 3), r.choice([2, 3]), ri(r, 1, 6)
    g = a * x ** m + b * x
    dg = sp.diff(g, x)
    right = dg / g
    return Q(f"x > 0 時，求 y = {L(sp.log(g))} 的導數", right,
             [W(1 / g, f"外層求導後漏乘內層的導數 {L(dg)}", "R05"),
              W(1 / dg, "內層也換成導數再代入外層", "R05"),
              W(dg, "(ln u)′ 寫成 u′，漏了除以 u"),
              W(g / dg, "內層的導數和內層上下顛倒")],
             f"(ln u)′ = u′/u：內層 u = {L(g)}，u′ = {L(dg)}。",
             check(f"diff(log({g}), x)", right))


def R07_log_base(r):
    b, c = r.choice([2, 3, 5, 10]), ri(r, 1, 9)
    g = x ** 2 + c
    right = 2 * x / (g * sp.log(b))
    return Q(f"求 y = \\log_{{{b}}}\\left({L(g)}\\right) 的導數", right,
             [W(2 * x / g, f"(log_a u)′ 漏掉 ln {b}"),
              W(2 * x * sp.log(b) / g, f"ln {b} 放到分子"),
              W(1 / (g * sp.log(b)), "外層求導後漏乘內層的導數 2x", "R05")],
             f"(log_{b} u)′ = u′/(u ln {b})：內層 u = {L(g)}，u′ = 2x。",
             check(f"diff(log({g}, {b}), x)", right))


def R07_logdiff(r):
    a, b, m, n = ri(r, 1, 5), ri(r, -4, 4), ri(r, 2, 4), ri(r, 2, 4)
    A, B = x ** 2 + a, x + b
    f = A ** m * B ** n
    right = m * 2 * x / A + n / B
    # ln|y|, not ln y: with n odd, y < 0 for x < −b (Stewart's logarithmic differentiation takes ln|y|)
    return Q(f"y = \\left({L(A)}\\right)^{{{m}}}\\left({L(B)}\\right)^{{{n}}}，用對數微分法時 "
             f"\\frac{{d}}{{dx}}\\ln|y| 等於什麼？", right,
             [W(m / A + n / B, f"ln({L(A)}) 求導時漏乘內層的導數 2x", "R05"),
              W(f"{L(m * 2 * x / A)} \\cdot {L(n / B)}", "把 ln(AB) 當成 ln A · ln B", "P07a"),
              W(2 * x / A + 1 / B, "忘了 ln(Aⁿ) = n ln A，次方沒有拿到前面", "P07a")],
             f"ln|y| = {m} ln({L(A)}) + {n} ln|{L(B)}|，逐項求導：{m} · 2x/({L(A)}) + {n}/({L(B)})。",
             check(f"diff(log({f}), x)", right))


# y and n for implicit differentiation and n-th derivatives (same names and assumptions as
# sympy_check.ns, so the checks re-parse to the same symbols)
Y, N = sp.Symbol("y", real=True), sp.Symbol("n", real=True)


def _implicit(a, m, b, c):
    """F = a xᵐ + b xy + c y²: the terms of dF/dx, so y′ = −(Fx)/(Fy)."""
    return a * m * x ** (m - 1) + b * Y, b * x + 2 * c * Y


def R06_dydx(r):
    a, m, b, c, k = ri(r, 1, 3), r.choice([2, 3]), ri(r, -3, 3), ri(r, 1, 3), ri(r, 2, 9)
    F = a * x ** m + b * x * Y + c * Y ** 2
    fx, fy = _implicit(a, m, b, c)
    xpart = a * m * x ** (m - 1)
    right = -fx / fy
    return Q(f"曲線 {L(F)} = {k}，求 \\frac{{dy}}{{dx}}", right,
             [W(-xpart / fy, "xy 項的導數只寫了 x·y′，漏掉 y（乘法律少一項）", "R03"),
              W(-(fx + 2 * c * Y) / (b * x), f"對 {L(c * Y ** 2)} 微分時漏乘 dy/dx"),
              W((k - fx) / fy, f"常數項 {k} 微分後沒有變成 0"),
              W(fx / fy, "移項時正負號弄錯")],
             f"兩邊對 x 微分：{L(xpart)}{_signed(b, '(y + xy′)')} + {L(2 * c * Y)}y′ = 0，"
             f"所以 ({L(fy)})y′ = −({L(fx)})。",
             check(f"idiff({F - k}, y, x)", right))


def R06_slope(r):
    a, m, b, c = ri(r, 1, 3), r.choice([2, 3]), ri(r, -3, 3), ri(r, 1, 3)
    x0, y0 = ri(r, -2, 2), ri(r, -2, 2)
    F = a * x ** m + b * x * Y + c * Y ** 2
    k = F.subs({x: x0, Y: y0})
    fx, fy = (e.subs({x: x0, Y: y0}) for e in _implicit(a, m, b, c))
    if fy == 0 or fx == 0:                    # vertical or horizontal tangent
        raise Retry
    slope = sp.Rational(-fx, fy)
    xpart = a * m * x0 ** (m - 1)
    normal = r.random() < 0.5
    right = -1 / slope if normal else slope
    wrongs = [W(sp.Rational(-xpart, fy), "xy 項只寫了 x·y′，漏掉 y", "R03"),
              W(sp.Rational(-(fx + 2 * c * y0), b * x0), "對 y² 微分時漏乘 dy/dx")]
    if normal:
        wrongs += [W(slope, "把切線斜率當成法線斜率"), W(1 / slope, "法線斜率取倒數時漏了負號")]
    else:
        wrongs.append(W(-slope, "移項時正負號弄錯"))
    if len({right, *(w[0] for w in wrongs)}) < len(wrongs) + 1:
        raise Retry
    word = "法線" if normal else "切線"
    return Q(f"曲線 {L(F)} = {k} 在點 ({x0}, {y0}) 的{word}斜率是多少？", right, wrongs,
             f"隱函數微分得 y′ = −({L(fx)})/({L(fy)}) = {L(slope)}"
             + (f"；法線斜率是切線斜率的負倒數 {L(right)}。" if normal else "。"),
             check(f"{'-1/' if normal else ''}(idiff({F - k}, y, x).subs({{x: {x0}, y: {y0}}}))", right))


def R06_second(r):
    a, c = ri(r, 1, 3), ri(r, 1, 3)
    x0, y0 = ri(r, -3, 3), ri(r, -3, 3)
    k = a * x0 ** 2 + c * y0 ** 2
    p = sp.Rational(-a * x0, c * y0)                       # y′ at the point
    right = sp.Rational(-a, c) * (y0 - x0 * p) / y0 ** 2
    wrongs = [W(sp.Rational(-a, c * y0), "對 y′ 的式子再微分時把 y 當成常數"),
              W(-right, "除法律分子的兩項順序相反", "R03"),
              W(sp.Rational(-a, c) * (y0 + x0 * p) / y0 ** 2, "y′ 的正負號弄錯再代入")]
    if len({right, *(w[0] for w in wrongs)}) < 4:
        raise Retry
    F = a * x ** 2 + c * Y ** 2
    return Q(f"曲線 {L(F)} = {k} 在點 ({x0}, {y0}) 的 y'' 等於多少？", right, wrongs,
             f"y′ = {L(-a * x / (c * Y))}，在該點是 {L(p)}。再用除法律微分（y 也要乘 y′）："
             f"y″ = {L(sp.Rational(-a, c))} · (y − xy′)/y²，代入得 {L(right)}。",
             check(f"idiff({F - k}, y, x, 2).subs({{x: {x0}, y: {y0}}})", right))


def R08_asin(r):
    a, m = ri(r, 1, 4), r.choice([1, 2])
    if a == 1 and m == 1:
        raise Retry
    g = a * x ** m
    dg = sp.diff(g, x)
    right = dg / sp.sqrt(1 - g ** 2)
    return Q(f"求 y = {L(sp.asin(g))} 的導數", right,
             [W(1 / sp.sqrt(1 - g ** 2), f"外層求導後漏乘內層的導數 {L(dg)}", "R05"),
              W(dg / sp.sqrt(1 + g ** 2), "根號裡的正負號記錯"),
              W(-dg * sp.cos(g) / sp.sin(g) ** 2, "把 sin⁻¹ 當成 1/sin 求導", "P08d"),
              W(dg / sp.sqrt(1 - g), "外層代回內層時沒有平方")],
             f"(sin⁻¹u)′ = 1/√(1 − u²)，u = {L(g)} 代回，再乘內層的導數 {L(dg)}。",
             check(f"diff(asin({g}), x)", right))


def R08_atan(r):
    a, m, b = ri(r, 1, 3), r.choice([1, 2]), ri(r, -3, 3, exclude=())
    g = a * x ** m + b
    if a == 1 and m == 1:          # inner derivative 1: nothing to show about the chain rule
        raise Retry
    dg = sp.diff(g, x)
    right = dg / (1 + g ** 2)
    return Q(f"求 y = {L(sp.atan(g))} 的導數", right,
             [W(1 / (1 + g ** 2), f"外層求導後漏乘內層的導數 {L(dg)}", "R05"),
              W(dg / (1 - g ** 2), "分母的正負號記錯"),
              W(dg / (1 + g), "外層代回內層時沒有平方"),
              W(-dg / sp.sin(g) ** 2, "把 tan⁻¹ 當成 1/tan（cot）求導", "P08d")],
             f"(tan⁻¹u)′ = 1/(1 + u²)，u = {L(g)} 代回，再乘內層的導數 {L(dg)}。",
             check(f"diff(atan({g}), x)", right))


def R08_value(r):
    # (inverse trig)² at a special value: the angle has to come from the range (P08d)
    if r.random() < 0.5:
        inv, x0, theta = sp.asin, *r.choice([(sp.Rational(1, 2), sp.pi / 6), (sp.sqrt(2) / 2, sp.pi / 4),
                                              (sp.sqrt(3) / 2, sp.pi / 3)])
        d, off, rng_text = 1 / sp.sqrt(1 - x0 ** 2), sp.pi - theta, "[−π/2, π/2]"
    else:
        inv, x0, theta = sp.atan, *r.choice([(sp.Integer(1), sp.pi / 4), (sp.sqrt(3), sp.pi / 3),
                                              (sp.sqrt(3) / 3, sp.pi / 6)])
        d, off, rng_text = 1 / (1 + x0 ** 2), theta - sp.pi, "(−π/2, π/2)"
    name, at = L(inv(x)), L(inv(x0, evaluate=False))
    right = sp.nsimplify(2 * theta * d)
    if len({right, 2 * theta, sp.nsimplify(2 * off * d), sp.nsimplify(theta * d)}) < 4:
        raise Retry
    return Q(f"f(x) = \\left({name}\\right)^{{2}}，求 f'\\left({L(x0)}\\right)", right,
             [W(2 * theta, f"外層 u² 求導後漏乘內層 {name} 的導數", "R05"),
              W(sp.nsimplify(2 * off * d), f"{at} 取成 {L(off)}，超出值域 {rng_text}", "P08d"),
              W(sp.nsimplify(theta * d), "外層 u² 的導數寫成 u，漏了係數 2", "R01")],
             f"{at} = {L(theta)}（值域 {rng_text}）。f′(x) = 2·{name} · ({name})′，"
             f"代入得 2 · {L(theta)} · {L(d)} = {L(right)}。",
             check(f"diff({inv(x)}**2, x).subs(x, {x0})", right))


def R08_inverse(r):
    p, q, b = ri(r, 1, 4), ri(r, -3, 3, exclude=()), r.choice([0, 1, 2, -1])
    f = x ** 3 + p * x + q
    a = f.subs(x, b)
    fb, fa = sp.diff(f, x).subs(x, b), sp.diff(f, x).subs(x, a)
    right = sp.Rational(1, fb)
    wrongs = [W(sp.Rational(1, fa), f"(f⁻¹)′(a) 寫成 1/f′(a)，直接用 f′({a}) = {fa}"),
              W(sp.Integer(fb), f"找到 f′({b}) = {fb} 之後忘了取倒數"),
              W(-right, "以為反函數的導數要多一個負號")]
    if len({right, *(w[0] for w in wrongs)}) < 4:
        raise Retry
    return Q(f"f(x) = {L(f)} 有反函數 f^{{-1}}，求 (f^{{-1}})'({a})", right, wrongs,
             f"先找 f(b) = {a} 的 b：b = {b}。(f⁻¹)′({a}) = 1/f′({b}) = 1/{fb}。",
             check(f"1/diff({f}, x).subs(x, real_roots({f - a})[0])", right))


def R09_second(r):
    c, n = ri(r, 1, 4), ri(r, 2, 4)
    g = x ** 2 + c
    d1 = 2 * n * x * g ** (n - 1)
    right = sp.diff(g ** n, x, 2)
    return Q(f"y = {L(g ** n)}，求 y''", right,
             [W(d1 ** 2, "二階導數寫成一階導數的平方"),
              W(4 * n * (n - 1) * x ** 2 * g ** (n - 2), f"y′ = {L(d1)} 是乘積，再微分時只微了 {L(g ** (n - 1))}", "R03"),
              W(2 * n * g ** (n - 1), f"y′ = {L(d1)} 是乘積，再微分時只微了 {L(2 * n * x)}", "R03"),
              W(2 * n * g ** (n - 1) + 2 * n * (n - 1) * x * g ** (n - 2), f"微分 {L(g ** (n - 1))} 時漏乘內層的導數 2x", "R05")],
             f"y′ = {L(d1)} 是乘積，用乘法律再微分：{L(2 * n * g ** (n - 1))} + {L(2 * n * x)} · "
             f"{L(sp.diff(g ** (n - 1), x))}。",
             check(f"diff(({g})**{n}, x, 2)", right))


def R09_value(r):
    b, x0 = ri(r, -3, 3), ri(r, -2, 2, exclude=())
    s = x0 + b
    if s not in (1, -1, 2, -2):
        raise Retry
    f = x / (x + b)
    d1, right = sp.Rational(b, s ** 2), sp.Rational(-2 * b, s ** 3)
    wrongs = [W(d1 ** 2, "二階導數寫成一階導數的平方"),
              W(-right, "次方 −2 拿下來時漏了負號", "R01"),
              W(d1, "只微了一次")]
    if len({right, *(w[0] for w in wrongs)}) < 4:
        raise Retry
    return Q(f"f(x) = {L(f)}，求 f''({x0})", right, wrongs,
             f"除法律：f′(x) = {L(b / (x + b) ** 2)}；再微分：f″(x) = {L(-2 * b / (x + b) ** 3)}，代入 x = {x0}。",
             check(f"diff({f}, x, 2).subs(x, {x0})", right))


def R09_nth(r):
    a, b = ri(r, 2, 4), ri(r, -5, 5)
    g = a * x + b
    right = (-1) ** N * sp.factorial(N) * a ** N / g ** (N + 1)
    f = 1 / g
    G = L(g)
    return Q(f"f(x) = {L(f)}，f 的 n 階導數 f^{{(n)}}(x) 等於什麼？", right,
             [W(sp.factorial(N) * a ** N / g ** (N + 1), "n 階規律漏了交錯的正負號 (−1)ⁿ"),
              W((-1) ** N * sp.factorial(N) / g ** (N + 1), f"每次求導漏乘內層的導數 {a}", "R05"),
              W((-1) ** N * N * a ** N / g ** (N + 1), "係數 1·2·3⋯ 的規律寫成 n，不是 n!"),
              W((-1) ** N * sp.factorial(N) * a ** N / g ** N, "分母的次方少了 1")],
             f"f = ({G})^{{-1}}：f′ = −{a}({G})^{{-2}}，f″ = 2·{a}²({G})^{{-3}}，"
             f"f‴ = −6·{a}³({G})^{{-4}}，規律是 (−1)ⁿ n! {a}ⁿ/({G})^{{n+1}}。",
             check("Tuple(" + ", ".join(f"diff({f}, x, {k})" for k in range(1, 5)) + ")",
                   "Tuple(" + ", ".join(str(right.subs(N, k)) for k in range(1, 5)) + ")"))

# Tier 1 uses the first form (the lesson example's form), tier 2 the second, tier 3 any of them.
# ── R10 相關變率、R11 線性近似與微分 ──

_TRIPLES = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (8, 15, 17), (9, 12, 15)]


def R10_ladder(r):
    a, b, c = r.choice(_TRIPLES)
    x0, y0 = (a, b) if r.random() < 0.5 else (b, a)
    v = ri(r, 1, 3)
    right = sp.Rational(-x0 * v, y0)
    return Q(f"長 {c} m 的梯子靠在垂直的牆上，底端以 {v} m/s 的速率離開牆。底端離牆 {x0} m 時，"
             f"頂端沿牆移動的速率 \\frac{{dy}}{{dt}} 是多少 m/s？（y 是頂端的高度）", right,
             [W(sp.Rational(-x0, y0), "x² 對 t 微分時漏乘 dx/dt", "R06"),
              W(0, f"先把 x = {x0}、y = {y0} 代入再微分，常數的導數都是 0"),
              W(-v, f"畢氏定理寫成 x + y = {c}，關係式列錯", "P10a"),
              W(-right, "減少的量沒有加負號"),
              W(sp.Rational(-y0 * v, x0), "代入時把 x、y 對調")],
             f"x² + y² = {c * c}，x = {x0} 時 y = {y0}。對 t 微分：2x·dx/dt + 2y·dy/dt = 0，"
             f"即 {2 * x0}·{v} + {2 * y0}·dy/dt = 0，dy/dt = {L(right)}（負號表示往下滑）。",
             check(f"(diff(sqrt({c * c} - x**2), x)*{v}).subs(x, {x0})", right))


def R10_cone(r):
    H = r.choice([6, 8, 9, 10, 12])
    R, h0, k = ri(r, 2, H - 1), ri(r, 2, H - 1), ri(r, 1, 5)
    out = r.random() < 0.5
    rate = -k if out else k
    K = sp.Rational(R, H)                               # r = K·h
    r0 = K * h0
    right = rate / (sp.pi * K ** 2 * h0 ** 2)
    return Q(f"倒立的圓錐形水槽，高 {H} m、頂面半徑 {R} m，水以每分鐘 {k} m³ 的速率{'流出' if out else '注入'}。"
             f"水深 {h0} m 時，水深的變化率 \\frac{{dh}}{{dt}} 是多少 m/min？", right,
             [W(-right, f"水在流出，dV/dt 應該是 −{k}，沒有加負號" if out else "水在注入，dV/dt 是正的，不該加負號"),
              W(rate * K ** 2 / (sp.pi * h0 ** 2), f"相似三角形的對應邊放錯，用了 r = {L(h / K)}", "P10a"),
              W(3 * rate / (sp.pi * r0 ** 2), f"先把當下的半徑 r = {L(r0)} 代入再微分，把會變的 r 當成常數"),
              W(rate / (3 * sp.pi * K ** 2 * h0 ** 2), "圓錐體積公式少了 1/3", "P10a")],
             f"相似三角形得 r = {L(K * h)}，V = (1/3)πr²h = {L(sp.pi * K ** 2 * h ** 3 / 3)}。"
             f"對 t 微分：dV/dt = {L(sp.pi * K ** 2 * h ** 2)}·dh/dt。代入 dV/dt = {rate}、h = {h0}，"
             f"得 dh/dt = {L(right)}。",
             check(f"({rate}/diff(pi*({R}*h/{H})**2*h/3, h)).subs(h, {h0})", right))


def R10_balloon(r):
    # r = 2: k/(8πr) (surface-area formula) equals the answer k/(4πr²), so that error would be marked
    # right; r = 6: it equals 3k/(4πr²) (missing the 3)
    k, r0 = r.choice([4, 8, 10, 12, 16, 20, 36, 50, 100]), ri(r, 1, 8, exclude=(0, 2, 6))
    diameter = r.random() < 0.5
    right = sp.Rational(k, 4 * r0 ** 2) / sp.pi
    wrongs = [W(sp.Rational(k, 8 * r0) / sp.pi, "把球的體積公式記成表面積 4πr²", "P10a"),
              W(sp.Rational(3 * k, 4 * r0 ** 2) / sp.pi, "r³ 對 t 微分時漏乘次方 3", "R01"),
              W(4 * sp.pi * r0 ** 2 * k, "解 dr/dt 時把 4πr² 乘到另一邊，應該用除的")]
    if diameter:
        wrongs.append(W(sp.Rational(k, 16 * r0 ** 2) / sp.pi, f"把直徑 {2 * r0} cm 當成半徑代入", "P10a"))
    size = f"直徑 {2 * r0} cm" if diameter else f"半徑 {r0} cm"
    return Q(f"以每秒 {k} cm³ 的速率對球形氣球充氣。氣球{size}時，半徑的變化率 \\frac{{dr}}{{dt}} 是多少 cm/s？",
             right, wrongs,
             (f"半徑 r = {2 * r0}/2 = {r0}。" if diameter else "")
             + f"V = (4/3)πr³，對 t 微分：dV/dt = 4πr²·dr/dt。代入 dV/dt = {k}、r = {r0}："
             f"{k} = {4 * r0 ** 2}π·dr/dt，dr/dt = {L(right)}。",
             check(f"({k}/diff(Rational(4, 3)*pi*x**3, x)).subs(x, {r0})", right))


def R10_shadow(r):
    p = r.choice([1, 2])
    H, v = ri(r, p + 1, 8), ri(r, 1, 3)
    tip = r.random() < 0.5

    def speed(coef):                                    # shadow s = coef·x; tip at x + s
        return v * (1 + coef) if tip else v * coef

    coef = sp.Rational(p, H - p)
    right = speed(coef)
    wrongs = [W(v * coef if tip else v * (1 + coef), "影子長度的變化率和影子頂端的速率搞混"),
              W(speed(sp.Rational(p, H)), "相似三角形中大三角形的底只用了 x，應該是 x + s", "P10a"),
              W(speed(sp.Rational(H, p)), "相似三角形的對應邊放反", "P10a"),
              W(speed(sp.Rational(p, H + p)), "交叉相乘後移項時正負號弄錯")]
    if tip:
        wrongs.append(W(v, "以為影子頂端和人走得一樣快"))
    what = "影子頂端移動" if tip else "影子長度增加"
    return Q(f"路燈高 {H} m，身高 {p} m 的人以 {v} m/s 的速率走離燈柱。{what}的速率是多少 m/s？", right, wrongs,
             f"設人離燈柱 x、影長 s，相似三角形：{'s' if p == 1 else f's/{p}'} = (x + s)/{H}，所以 s = {L(coef * x)}。"
             f"對 t 微分：ds/dt = {L(coef)}·dx/dt = {L(v * coef)}"
             + (f"；影子頂端離燈柱 x + s，速率是 {v} + {L(v * coef)} = {L(right)}。" if tip else "。"),
             check(f"{v}*diff(solve(Eq(y/{p}, (x + y)/{H}), y)[0]{' + x' if tip else ''}, x)", right))


def _dec(v):
    """An exact decimal string for a rational with a terminating expansion: 151/50 -> 3.02."""
    v = sp.Rational(v)
    with decimal.localcontext() as ctx:
        ctx.prec = 40
        d = decimal.Decimal(v.p) / decimal.Decimal(v.q)
        if d * v.q != v.p:
            raise Retry
        text = format(d.normalize(), "f")
    return "0" if text in ("-0", "0") else text


def R11_estimate(r):
    s, m, a = r.choice([2, 4, 5]), ri(r, 1, 6), ri(r, 1, 5)
    c = s * s - m * a
    d = r.choice([sp.Rational(1, 10), -sp.Rational(1, 10), sp.Rational(1, 20), -sp.Rational(1, 20),
                  sp.Rational(1, 5), sp.Rational(3, 100)])
    g = m * x + c
    slope = sp.Rational(m, 2 * s)
    right = s + slope * d
    return Q(f"用 f(x) = {L(sp.sqrt(g))} 在 x = {a} 的線性近似，估計 f({_dec(a + d)}) 約是多少？", _dec(right),
             [W(_dec(s + d / (2 * s)), f"連鎖律漏乘內層 {L(g)} 的導數 {m}", "R05"),
              W(_dec(s - slope * d), "點斜式的 x − a 寫成 a − x，正負號弄反", "P09a"),
              W(_dec(s + sp.Rational(m, s) * d), "把 (√u)′ 寫成 u′/√u，漏了 1/2", "R01"),
              W(_dec(s + slope * (a + d)), f"點斜式漏了減 {a}，f′({a}) 乘的是 x 而不是 x − {a}", "P09a")],
             f"f({a}) = {s}，f′(x) = {L(sp.diff(sp.sqrt(g), x))}，f′({a}) = {L(slope)}。"
             f"f({_dec(a + d)}) ≈ {s} + {L(slope)} × ({_dec(d)}) = {_dec(right)}。",
             check(f"(sqrt({g}) + diff(sqrt({g}), x)*({a + d} - x)).subs(x, {a})", right))


def R11_linear(r):
    p = ri(r, -4, 4, exclude=(0, 1, -1))                # p = ±1 makes two wrong options coincide
    n = r.choice([sp.Rational(1, 2), sp.Rational(1, 3), -sp.Rational(1, 2), sp.Integer(-1), sp.Integer(-2),
                  sp.Integer(3), sp.Integer(4)])
    f = (1 + p * x) ** n
    right = 1 + n * p * x
    return Q(f"f(x) = {L(f)} 在 x = 0 的線性近似 L(x) 是什麼？", right,
             [W(1 + n * x, f"連鎖律漏乘內層 {L(1 + p * x)} 的導數 {p}", "R05"),
              W(1 - n * p * x, "點斜式的 x − a 寫成 a − x，正負號弄反", "P09a"),
              W(1 + p * x, f"冪次法則沒有把次方 {L(n)} 拿下來乘", "R01"),
              W(n * p * x, "忘了加上 f(0) = 1")],
             f"f(0) = 1，f′(x) = {L(sp.diff(f, x))}，f′(0) = {L(n * p)}。"
             f"L(x) = f(0) + f′(0)(x − 0) = {L(right)}。",
             check(f"({f}).subs(x, 0) + diff({f}, x).subs(x, 0)*x", right))


def R11_differential(r):
    c, n, a = ri(r, 1, 4), r.choice([2, 3]), ri(r, -2, 2)
    dx = r.choice([sp.Rational(1, 10), -sp.Rational(1, 10), sp.Rational(1, 5)])
    f = (x ** 2 + c) ** n
    fp = sp.diff(f, x).subs(x, a)
    dy, delta = fp * dx, f.subs(x, a + dx) - f.subs(x, a)
    ask_delta = r.random() < 0.3
    right = delta if ask_delta else dy
    wrongs = [W(_dec(dy if ask_delta else delta),
                "算成微分 dy = f′(x)dx；題目要的是實際變化量 Δy" if ask_delta
                else "算成實際變化量 Δy = f(x + dx) − f(x)；題目要的是微分 dy = f′(x)dx"),
              W(_dec(n * (a * a + c) ** (n - 1) * dx), "連鎖律漏乘內層的導數 2x", "R05"),
              W(_dec(fp), f"只算了 f′({a})，忘了乘 dx")]
    word = "實際的變化量 Δy" if ask_delta else "微分 dy"
    chk = (check(f"({f}).subs(x, {a + dx}) - ({f}).subs(x, {a})", right) if ask_delta
           else check(f"diff({f}, x).subs(x, {a})*{dx}", right))
    return Q(f"y = {L(f)}，x 從 {a} 變到 {_dec(a + dx)}，{word} 是多少？", _dec(right), wrongs,
             f"dy = f′(x)·dx：f′(x) = {L(sp.factor(sp.diff(f, x)))}，f′({a}) = {fp}，dx = {_dec(dx)}，"
             f"所以 dy = {_dec(dy)}；實際變化量 Δy = f({_dec(a + dx)}) − f({a}) = {_dec(delta)}，兩者接近但不相等。",
             chk)


# ═════════════ 導數的應用 ═════════════

# A01's prerequisites are R05, P04a and L09: polynomials and powers (chain rule), no product or
# quotient rule. Extremes are given as "最大值 M，最小值 m" strings (the check recomputes them).

def _extremes(f, points):
    vals = [f.subs(x, v) for v in points]
    return max(vals), min(vals)


def _max_min(M, m):
    return f"最大值 {L(M)}，最小值 {L(m)}"


def A01_closed(r):
    p, c = r.choice([1, 2, -1, -2]), ri(r, -5, 5, exclude=())
    f = x ** 3 - 3 * p * x ** 2 + c
    lo_c, hi_c = sorted([0, 2 * p])
    if r.random() < 0.6:                                   # both critical points inside
        lo, hi = lo_c - ri(r, 1, 2), hi_c + ri(r, 1, 3)
    elif r.random() < 0.5:                                 # the left one outside
        lo, hi = lo_c + 1, hi_c + ri(r, 1, 3)
    else:                                                  # the right one outside
        lo, hi = lo_c - ri(r, 1, 3), hi_c - 1
    inside = [v for v in (lo_c, hi_c) if lo < v < hi]
    outside = [v for v in (lo_c, hi_c) if v not in inside]
    M, m = _extremes(f, [lo, hi, *inside])
    where = lambda val: next(v for v in [lo, hi, *inside] if f.subs(x, v) == val)
    wrongs = [W(_max_min(*_extremes(f, [lo, hi])), "只比較端點，漏了區間內的臨界點"),
              W(f"最大值 {where(M)}，最小值 {where(m)}", "答的是發生的位置 x，不是函數值")]
    if len(inside) == 2:
        wrongs.append(W(_max_min(*_extremes(f, inside)), "只比較臨界點，忘了比較端點"))
    if outside:
        wrongs.append(W(_max_min(*_extremes(f, [lo, hi, lo_c, hi_c])),
                        f"把區間外的臨界點 x = {outside[0]} 也拿來比較"))
    values = "、".join(f"f({v}) = {L(f.subs(x, v))}" for v in sorted([lo, hi, *inside]))
    note = f"（x = {outside[0]} 不在區間內，不用算）" if outside else ""
    return Q(f"求 f(x) = {L(f)} 在 [{lo}, {hi}] 上的絕對最大值與絕對最小值", _max_min(M, m), wrongs,
             f"f′(x) = {L(sp.factor(sp.diff(f, x)))}，臨界點 x = {lo_c}、{hi_c}{note}。比較 {values}："
             f"最大值 {L(M)}，最小值 {L(m)}。",
             check(f"Tuple(maximum({f}, x, Interval({lo}, {hi})), minimum({f}, x, Interval({lo}, {hi})))",
                   f"Tuple({M}, {m})"))


def A01_critical(r):
    a, b = ri(r, 1, 3), ri(r, -2, 2, exclude=())
    n, d = r.choice([(1, 3), (2, 3), (1, 5), (2, 5), (3, 5)])
    inner = sp.expand((x - b) ** 2 - a * a)
    f = inner ** sp.Rational(n, d)
    pts = lambda *vs: "x = " + ", ".join(str(v) for v in vs)
    return Q(f"f(x) = {L(f)} 的臨界點有哪些？", pts(b - a, b, b + a),
             [W("只有 " + pts(b), f"漏掉 f′ 不存在的點 x = {b - a}、{b + a}（f 在那裡有定義，所以是臨界點）"),
              W("只有 " + pts(b - a, b + a), f"求導時漏乘內層 {L(inner)} 的導數 {L(sp.diff(inner, x))}，"
                f"就找不到 f′ = 0 的點 x = {b}", "R05"),
              W(pts(b, b + a), f"解 {L(inner)} = 0 時漏了 x = {b - a}", "P04a")],
             f"f′(x) = {L(sp.Rational(n, d))} · ({L(inner)})^{{{L(sp.Rational(n - d, d))}}} · ({L(sp.diff(inner, x))})。"
             f"f′ = 0：x = {b}；f′ 不存在（分母為 0，但 f 有定義）：{L(inner)} = 0，x = {b - a}、{b + a}。",
             check(f"Union(solveset(numer(together(diff({f}, x))), x, Reals), "
                   f"solveset(denom(together(diff({f}, x))), x, Reals))",
                   f"FiniteSet({b - a}, {b}, {b + a})"))


def A01_no_max(r):
    c = ri(r, -2, 2, exclude=())
    lo, hi = c - ri(r, 1, 3), c + ri(r, 1, 3)
    if hi - c == c - lo:
        raise Retry                                        # the two endpoint values would coincide
    f = 1 / (x - c) ** 2
    f_lo, f_hi = f.subs(x, lo), f.subs(x, hi)
    return Q(f"f(x) = {L(f)} 在 [{lo}, {hi}] 上的絕對最大值是多少？", "不存在",
             [W(max(f_lo, f_hi), f"直接比較端點（f′ 沒有等於 0 的點），沒有先檢查 f 在 x = {c} 不連續", "L09"),
              W(sp.oo, f"∞ 不是函數值；f 在 x = {c} 沒有定義，函數值可以任意大，但取不到最大值"),
              W(min(f_lo, f_hi), f"比較端點時取了較小的值；而且 f 在 x = {c} 不連續，根本沒有最大值", "L09")],
             f"f 在 x = {c} 沒有定義，[{lo}, {hi}] 上不連續，不能用閉區間法。x → {c} 時 f(x) → ∞，"
             f"函數值可以任意大，所以沒有絕對最大值。",
             check(lim_check(f, c), "oo"))


# A02's prerequisites are D05 and R01: the power rule only (xⁿ, √x), no chain rule.

def _mvt_check(f, a, b):
    return f"solveset(Eq(diff({f}, x), (subs({f}, x, {b}) - subs({f}, x, {a}))/({b} - {a})), x, Interval.open({a}, {b}))"


def A02_cubic(r):
    a, m = ri(r, 0, 2, exclude=()), ri(r, -3, 3)
    b = a + ri(r, 2, 4)
    f = x ** 3 + m * x
    slope = (f.subs(x, b) - f.subs(x, a)) / (b - a)
    c = sp.sqrt(sp.Rational(a * a + a * b + b * b, 3))
    wrongs = [W(f"\\pm {L(c)}", f"{L(-c)} 不在區間 ({a}, {b}) 內，要捨去"),
              W(sp.Rational(a + b, 2), "以為 c 一定是區間中點；只有二次函數才剛好是中點"),
              W(sp.sqrt(slope / 3), f"求導時漏了 {L(m * x)} 的導數 {m}，寫成 f′(x) = 3x²", "R01")]
    rise = f.subs(x, b) - f.subs(x, a)
    if rise - m > 0:
        wrongs.append(W(sp.sqrt(sp.Rational(rise - m, 3)), f"割線斜率寫成 f({b}) − f({a})，忘了除以 {b} − {a}"))
    return Q(f"f(x) = {L(f)} 在 [{a}, {b}] 上，滿足均值定理結論的 c 是多少？", c, wrongs,
             f"割線斜率 [f({b}) − f({a})]/({b} − {a}) = {L(slope)}。解 f′(c) = 3c² {'+' if m > 0 else '−'} {abs(m)} = {L(slope)}，"
             f"得 c² = {L(c ** 2)}，c = ±{L(c)}；只有 {L(c)} 在 ({a}, {b}) 內。",
             check(_mvt_check(f, a, b), f"FiniteSet({c})"))


def A02_root(r):
    p = ri(r, 0, 2, exclude=())
    q = p + ri(r, 1, 3)
    a, b = p * p, q * q
    c = sp.Rational(p + q, 2) ** 2
    wrongs = [W(sp.Rational(a + b, 2), "以為 c 一定是區間中點"),
              W(sp.Integer((p + q) ** 2), f"把 (√x)′ 寫成 1/√x，解出 c = {(p + q) ** 2}，而且它不在區間內", "R01"),
              W(sp.Rational(p + q, 2), f"解出 √c = {L(sp.Rational(p + q, 2))} 後忘了平方")]
    if p == 0:
        wrongs.append(W("不能用均值定理，因為 f′(0) 不存在",
                        f"均值定理只要求在開區間 (0, {b}) 可微；端點只要連續，√x 在 [0, {b}] 連續"))
    return Q(f"f(x) = \\sqrt{{x}} 在 [{a}, {b}] 上，滿足均值定理結論的 c 是多少？", c, wrongs,
             f"√x 在 [{a}, {b}] 連續、在 ({a}, {b}) 可微。割線斜率 ({q} − {p})/({b} − {a}) = {L(sp.Rational(1, p + q))}；"
             f"解 1/(2√c) = {L(sp.Rational(1, p + q))}，得 √c = {L(sp.Rational(p + q, 2))}，c = {L(c)}。",
             check(_mvt_check(sp.sqrt(x), a, b), f"FiniteSet({c})"))


def A02_rolle(r):
    k = ri(r, 1, 4)
    if r.random() < 0.5:                                    # odd cubic: two values of c
        f, lo, hi = x ** 3 - k * k * x, -k, k
        c = k / sp.sqrt(3)
        right = f"c = {L(-c)} 或 c = {L(c)}"
        wrongs = [W(f"c = {L(c)}", f"漏了負的解；{L(-c)} 也在區間 ({lo}, {hi}) 內"),
                  W("c = 0", "以為 c 一定是區間中點"),
                  W(f"c = {-k}, 0, {k}", "解的是 f(c) = 0，不是 f′(c) = 0")]
        solve_text = f"f′(c) = 3c² − {k * k} = 0，c = ±{L(c)}，兩個都在 ({lo}, {hi}) 內"
        expect = f"FiniteSet({-c}, {c})"
    else:                                                   # even quartic: three values of c
        big = k + ri(r, 1, 2)
        f, lo, hi = x ** 4 - 2 * k * k * x ** 2, -big, big
        right = f"c = {-k}, 0, {k}"
        wrongs = [W("c = 0", "以為 c 一定是區間中點"),
                  W(f"c = {-k} 或 c = {k}", "解 f′(c) = 0 時兩邊除以 c，漏了 c = 0"),
                  W(f"c = {k}", f"只取了正的解；{-k}、0 也在區間 ({lo}, {hi}) 內")]
        solve_text = f"f′(c) = 4c³ − {4 * k * k}c = 4c(c² − {k * k}) = 0，c = {-k}、0、{k}，都在 ({lo}, {hi}) 內"
        expect = f"FiniteSet({-k}, 0, {k})"
    return Q(f"f(x) = {L(f)} 在 [{lo}, {hi}] 上滿足 Rolle 定理的條件（f({lo}) = f({hi}) = {L(f.subs(x, hi))}）。"
             f"求所有滿足結論的 c。", right, wrongs,
             f"Rolle 定理的 c 滿足 f′(c) = 0：{solve_text}。",
             check(f"solveset(diff({f}, x), x, Interval.open({lo}, {hi}))", expect))


def mvt_conditions(f, a, b):
    """SymPy check of the mean value theorem's hypotheses: (continuous on [a, b], f′ continuous on (a, b))."""
    return (f"Tuple(Interval({a}, {b}).is_subset(continuous_domain({f}, x, Reals)), "
            f"Interval.open({a}, {b}).is_subset(continuous_domain(diff({f}, x), x, Reals)))")


def hypotheses_options(n, m):
    """A02_hypotheses' options as (shown text, SymPy function, a, b): four that satisfy the
    hypotheses and four (with why, points_to) that do not. tests/test_practice.py checks both."""
    rights = [("\\sqrt{x}", "sqrt(x)", 0, n * n), ("x^{2/3}", "x**Rational(2, 3)", 1, n ** 3),
              (f"x^{{3}} - {n}x", f"x**3 - {n}*x", -n, n), ("\\frac{1}{x}", "1/x", 1, n)]
    wrongs = [("x^{2/3}", "x**Rational(2, 3)", -1, n ** 3, "x = 0 是尖點（垂直切線），在開區間內不可微", "D05"),
              ("\\frac{1}{x}", "1/x", -1, n, "x = 0 沒有定義，f 在這個閉區間上不連續", "L09"),
              (f"|x - {m}|", f"Abs(x - {m})", 0, n + 1, f"x = {m} 是尖點，在開區間內不可微", "D05"),
              ("x^{1/3}", "x**Rational(1, 3)", -n, n, "x = 0 是垂直切線，在開區間內不可微", "D05")]
    return rights, wrongs


def A02_hypotheses(r):
    n = r.choice([2, 3])
    rights, wrongs = hypotheses_options(n, ri(r, 1, n))
    text, f, a, b = r.choice(rights)
    show = lambda t, a, b: f"{t}，[{a}, {b}]"
    return Q("下列哪一個函數在指定的區間上符合均值定理的條件（在閉區間連續、在開區間可微）？", show(text, a, b),
             [W(show(t, a, b), why, pt) for t, _, a, b, why, pt in wrongs],
             "均值定理要求在 [a, b] 連續、在 (a, b) 可微；端點不必可微（例如 √x 在 [0, b]）。"
             "區間裡面有尖點、垂直切線或沒有定義的點，就不符合條件。",
             check(mvt_conditions(f, a, b), "Tuple(True, True)"))


# A03's prerequisites are A01 and P04b: polynomials, critical points, then a sign chart.

def _cubic(r):
    """f with f′ = 3(x − p)(x − q), p < q integers of the same parity (integer coefficients)."""
    p, q = sorted(distinct(r, 2, -4, 4, ()))
    if (p + q) % 2:
        raise Retry
    d = ri(r, -5, 5, exclude=())
    return p, q, x ** 3 - sp.Rational(3 * (p + q), 2) * x ** 2 + 3 * p * q * x + d


def _sign_text(f, p, q):
    fp = sp.diff(f, x)
    return (f"f′(x) = {L(fp)} = {L(sp.factor(fp))}，臨界點 {p}、{q}。x < {p} 時 f′ > 0，"
            f"{p} < x < {q} 時 f′ < 0，x > {q} 時 f′ > 0。")


def A03_interval(r):
    p, q, f = _cubic(r)
    up = f"(-\\infty, {p}) \\cup ({q}, \\infty)"
    down = f"({p}, {q})"
    if r.random() < 0.5:
        word, right, other, op = "遞增", up, down, ">"
        flip = f"(-\\infty, {-q}) \\cup ({-p}, \\infty)"
        part = W(f"({q}, \\infty)", f"只看了 x > {q}，漏了 x < {p} 那一段")
        expect = f"Union(Interval.open(-oo, {p}), Interval.open({q}, oo))"
    else:
        word, right, other, op = "遞減", down, up, "<"
        flip = f"({-q}, {-p})"
        part = W(f"(-\\infty, {q})", f"符號表的區間切錯：只用了 x = {q} 一個分界點")
        expect = f"Interval.open({p}, {q})"
    return Q(f"f(x) = {L(f)} 在哪些區間{word}？", right,
             [W(other, f"把 f′ 的正負號看反了：兩根之間 f′ 是負的", "P04b"),
              W(flip, f"因式分解 f′ 時兩根的正負號弄反", "P02b"), part],
             _sign_text(f, p, q) + f"{word}區間是 {right}。",
             check(f"solveset(diff({f}, x) {op} 0, x, Reals)", expect))


def A03_extrema(r):
    p, q, f = _cubic(r)
    fp_, fq = f.subs(x, p), f.subs(x, q)
    text = lambda big, small: f"相對極大值 {L(big)}，相對極小值 {L(small)}"
    return Q(f"求 f(x) = {L(f)} 的相對極大值與相對極小值", text(fp_, fq),
             [W(text(fq, fp_), "把極大、極小對反了：f′ 由正變負是極大，由負變正是極小"),
              W(text(p, q), "答的是發生的位置 x，不是函數值"),
              W(text(f.subs(x, -q), f.subs(x, -p)), "因式分解 f′ 時兩根的正負號弄反", "P02b")],
             _sign_text(f, p, q) + f"x = {p} 由增變減，相對極大值 f({p}) = {L(fp_)}；"
             f"x = {q} 由減變增，相對極小值 f({q}) = {L(fq)}。",
             check(f"Tuple(maximum({f}, x, Interval({p - 1}, {sp.Rational(p + q, 2)})), "
                   f"minimum({f}, x, Interval({sp.Rational(p + q, 2)}, {q + 1})))", f"Tuple({fp_}, {fq})"))


def A03_double(r):
    a, s = r.choice([1, 2, -1, -2]), r.choice([1, -1])
    f = s * (x ** 4 - 4 * a * x ** 3)
    c = 3 * a
    ext, opp = ("相對極小", "相對極大") if s > 0 else ("相對極大", "相對極小")
    say = lambda zero, at_c: f"x = 0 {zero}；x = {c} 是{at_c}"
    lo, hi = min(0, c), max(0, c)
    tests = [lo - 1, sp.Rational(lo + hi, 2), hi + 1]
    signs = [s * sp.sign(t - c) for t in tests]
    fp = sp.diff(f, x)
    sub = lambda t: f"subs(diff({f}, x), x, {t})"
    return Q(f"f(x) = {L(f)} 的臨界點是 x = 0 和 x = {c}。用一階導數檢定，這兩點各是什麼？",
             say("不是極值", ext),
             [W(say(f"是{opp}", ext), "f′(0) = 0 就斷定是極值；f′ 在 x = 0 兩邊同號"),
              W(say("不是極值", opp), f"把 f′ 在 x = {c} 的正負號變化看反了"),
              W(say(f"是{ext}", opp), "把 f′ 的正負號整個看反了；x² 不是負的", "P04b")],
             f"f′(x) = {L(fp)} = {L(sp.factor(fp))}。x² ≥ 0，正負號由 {L(s * (x - c))} 決定："
             f"x = 0 兩邊同號，不是極值；x = {c} 兩邊變號，是{ext}。",
             check(f"Tuple(sign({sub(tests[0])}), sign({sub(tests[1])}), sign({sub(tests[2])}))",
                   f"Tuple({signs[0]}, {signs[1]}, {signs[2]})"))


# A04's prerequisites are A03 and R09: second derivatives of polynomials and a sign chart.

def A04_concavity(r):
    """f = x³ − 3kx² + 3(k² − s²)x + d: f″ = 6(x − k), critical points k ± s."""
    k, s, d = ri(r, -3, 3), ri(r, 1, 3), ri(r, -5, 5, exclude=())
    f = x ** 3 - 3 * k * x ** 2 + 3 * (k * k - s * s) * x + d
    up, down = f"({k}, \\infty)", f"(-\\infty, {k})"
    half = sp.Rational(k, 2)
    if r.random() < 0.5:
        word, right, other, op, expect = "凹向上", up, down, ">", f"Interval.open({k}, oo)"
        slip, rising = f"({L(half)}, \\infty)", f"(-\\infty, {k - s}) \\cup ({k + s}, \\infty)"
        rising_why = "用 f′ 的正負號判斷，那是遞增區間，不是凹向上的區間"
    else:
        word, right, other, op, expect = "凹向下", down, up, "<", f"Interval.open(-oo, {k})"
        slip, rising = f"(-\\infty, {L(half)})", f"({k - s}, {k + s})"
        rising_why = "用 f′ 的正負號判斷，那是遞減區間，不是凹向下的區間"
    return Q(f"f(x) = {L(f)} 在哪個區間{word}？", right,
             [W(other, "把凹向上和凹向下對反了：f″ > 0 才是凹向上"),
              W(rising, rising_why),
              W(slip, f"f″ 算錯：({L(-3 * k * x ** 2)})″ = {-6 * k}，寫成了 {-3 * k}", "R09")],
             f"f′(x) = {L(sp.diff(f, x))}，f″(x) = {L(sp.diff(f, x, 2))} = 6(x {'−' if k > 0 else '+'} {abs(k)})。"
             f"x < {k} 時 f″ < 0（凹向下），x > {k} 時 f″ > 0（凹向上）。",
             check(f"solveset(diff({f}, x, 2) {op} 0, x, Reals)", expect))


def A04_inflection(r):
    if r.random() < 0.6:                                   # x⁴ − 6a²x²: inflection points ±a
        a, d = ri(r, 1, 3), ri(r, -5, 5, exclude=())
        f = x ** 4 - 6 * a * a * x ** 2 + d
        right = f"x = {-a}, {a}"
        wrongs = [W(f"x = {L(-sp.sqrt(3) * a)}, 0, {L(sp.sqrt(3) * a)}", "解的是 f′ = 0，那是臨界點，不是反曲點"),
                  W(f"只有 x = {a}", f"解 12x² − {12 * a * a} = 0 時漏了負根", "P04a"),
                  W(f"x = {L(-a / sp.sqrt(2))}, {L(a / sp.sqrt(2))}",
                    f"f″ 算錯：({L(-6 * a * a * x ** 2)})″ = {-12 * a * a}，寫成了 {-6 * a * a}", "R09")]
        explain = (f"f″(x) = 12x² − {12 * a * a} = 12(x − {a})(x + {a})，在 x = ±{a} 兩邊都變號，"
                   f"所以反曲點的 x 座標是 {-a} 和 {a}。")
        chk = check(f"solveset(diff({f}, x, 2), x, Reals)", f"FiniteSet({-a}, {a})")
    else:                                                  # x⁴ − 4c³x: f″ = 12x² never changes sign
        c, d = r.choice([1, 2, -1, -2]), ri(r, -5, 5, exclude=())
        f = x ** 4 - 4 * c ** 3 * x + d
        right = "沒有反曲點"
        wrongs = [W("x = 0", "f″(0) = 0 就斷定是反曲點；f″ = 12x² 在 x = 0 兩邊都是正的"),
                  W(f"x = {c}", f"x = {c} 是臨界點（f′ = 0），不是反曲點"),
                  W(f"x = 0, {c}", "把 f″ = 0 的點和臨界點都當成反曲點")]
        explain = "f″(x) = 12x² ≥ 0，只有 x = 0 時等於 0，而且兩邊都是正的，圖形一直凹向上，沒有反曲點。"
        chk = check(f"Tuple(solveset(diff({f}, x, 2), x, Reals), sign(subs(diff({f}, x, 2), x, -1)), "
                    f"sign(subs(diff({f}, x, 2), x, 1)))", "Tuple(FiniteSet(0), 1, 1)")
    return Q(f"f(x) = {L(f)} 的反曲點的 x 座標是什麼？", right, wrongs, explain, chk)


def A04_second_test(r):
    p, q, f = _cubic(r)
    mid = sp.Rational(p + q, 2)
    f2 = sp.diff(f, x, 2)
    fq = f.subs(x, q)
    if len({f.subs(x, p), sp.Integer(q), f2.subs(x, q)}) < 3:  # merged wrong options leave 3 choices
        raise Retry
    return Q(f"f(x) = {L(f)} 的臨界點是 x = {p} 和 x = {q}。用二階導數檢定求相對極小值。", fq,
             [W(f.subs(x, p), f"f″({p}) < 0 是凹向下，對應相對極大；把兩者對反了"),
              W(sp.Integer(q), "答的是發生的位置 x，不是函數值"),
              W(f2.subs(x, q), f"答的是 f″({q}) 的值，不是函數值")],
             f"f″(x) = {L(f2)}。f″({p}) = {f2.subs(x, p)} < 0，x = {p} 是相對極大；"
             f"f″({q}) = {f2.subs(x, q)} > 0，x = {q} 是相對極小，相對極小值 f({q}) = {L(fq)}。",
             check(f"minimum({f}, x, Interval({mid}, {q + 1}))", fq))


def A04_zero_test(r):
    a, s = r.choice([1, 2, -1, -2]), r.choice([1, -1])
    f = s * (x ** 4 - 4 * a * x ** 3)
    c = 3 * a
    ext, opp = ("相對極小", "相對極大") if s > 0 else ("相對極大", "相對極小")
    f2 = sp.diff(f, x, 2)
    say = lambda at_c, zero: f"x = {c} 是{at_c}；x = 0 {zero}"
    return Q(f"f(x) = {L(f)} 的臨界點是 x = 0 和 x = {c}。用二階導數檢定，可以得到什麼結論？",
             say(ext, "無法用二階導數檢定判斷"),
             [W(say(ext, f"是{opp}"), "f″(0) = 0 時二階導數檢定無法判斷，不能下結論"),
              W(say(opp, "無法用二階導數檢定判斷"), f"f″({c}) 的正負號和極大、極小的對應弄反了"),
              W(say(ext, f"也是{ext}"), "f″(0) = 0 時二階導數檢定無法判斷；其實 f′ 在 x = 0 兩邊同號，x = 0 不是極值")],
             f"f″(x) = {L(f2)}。f″({c}) = {f2.subs(x, c)}，所以 x = {c} 是{ext}；f″(0) = 0，二階導數檢定無法判斷。",
             check(f"Tuple(subs(diff({f}, x, 2), x, {c}), subs(diff({f}, x, 2), x, 0))",
                   f"Tuple({f2.subs(x, c)}, 0)"))


# A08's prerequisites are A03 and P10a: polynomial objective functions on a bounded domain.
# The "wrong set-up" mistakes point to P10a (geometry relations).

def A08_fence(r):
    n = r.choice(range(20, 124, 4))
    best = sp.Integer(n * n) / 8
    return Q(f"用 {n} 公尺的欄杆圍一塊矩形空地，其中一邊靠牆不用圍。空地的最大面積是多少平方公尺？", best,
             [W(sp.Integer(n * n) / 16, "四邊都用欄杆圍了；靠牆那一邊不用欄杆", "P10a"),
              W(sp.Integer(n * n) / 4, f"只扣了一邊垂直於牆的欄杆；兩邊都要扣，平行於牆的邊是 {n} − 2x", "P10a"),
              W(sp.Integer(n) / 4, "答的是垂直於牆的邊長，不是面積")],
             f"設垂直於牆的兩邊各長 x，平行於牆的邊長 {n} − 2x。A(x) = x({n} − 2x)，0 < x < {n // 2}。"
             f"A′(x) = {n} − 4x = 0，x = {L(sp.Integer(n) / 4)}；端點面積趨近 0，所以最大面積是 {L(best)}。",
             check(f"maximum(x*({n} - 2*x), x, Interval(0, {n // 2}))", best))


def A08_box(r):
    s = r.choice(range(6, 42, 6))
    best = sp.Integer(2 * s ** 3) / 27
    V = x * (s - 2 * x) ** 2  # expanded in the explanation: A08 has no product rule (R03)
    return Q(f"邊長 {s} 的正方形紙板，四個角各剪去邊長 x 的小正方形，折成無蓋的盒子。盒子的最大體積是多少？", best,
             [W(sp.Integer(4 * s ** 3) / 27, f"盒底邊長寫成 {s} − x；兩邊各剪去 x，應該是 {s} − 2x", "P10a"),
              W(sp.Integer(s) / 6, f"答的是剪去的邊長 x = {s // 6}，不是體積"),
              W(sp.Integer(0), f"x = {s // 2} 時 V′ 也是 0，但那時盒子沒有底，體積是最小值 0；沒有確認是最大還是最小")],
             f"V(x) = x({s} − 2x)² = {L(sp.expand(V))}，0 < x < {s // 2}。"
             f"V′(x) = {L(sp.expand(sp.diff(V, x)))} = {L(sp.factor(sp.diff(V, x)))}，臨界點 x = {s // 6}"
             f"（x = {s // 2} 是端點）。V({s // 6}) = {L(best)}，端點的體積趨近 0，所以最大體積是 {L(best)}。",
             check(f"maximum(x*({s} - 2*x)**2, x, Interval(0, {s // 2}))", best))


def A08_two_numbers(r):
    s = r.choice(range(3, 21, 3))
    best = sp.Integer(4 * s ** 3) / 27
    return Q(f"兩個正數 x、y 的和是 {s}。xy² 的最大值是多少？", best,
             [W(sp.Integer(s ** 3) / 8, f"以為兩數相等（各 {L(sp.Rational(s, 2))}）時最大，沒有寫目標函數求導"),
              W(sp.Integer(s) / 3, f"答的是 x = {s // 3}，不是 xy² 的值"),
              W(sp.Integer(0), f"x = {s} 時導數也是 0，但那時 xy² = 0 是最小值；沒有確認是最大還是最小")],
             f"y = {s} − x，P(x) = x({s} − x)² = {L(sp.expand(x * (s - x) ** 2))}，0 < x < {s}。"
             f"P′(x) = {L(sp.factor(sp.diff(x * (s - x) ** 2, x)))}，臨界點 x = {s // 3}（x = {s} 是端點）。"
             f"P({s // 3}) = {L(best)}，端點的值趨近 0，所以最大值是 {L(best)}。",
             check(f"maximum(x*({s} - x)**2, x, Interval(0, {s}))", best))


# A07's prerequisites are A04, L14, L15, L16 (R03 comes in through A04 → R09): rational functions
# with a vertical asymptote, where the domain break splits the sign chart.

def _a07_rational(r):
    """f = (x² + s² − a²)/(x − a) = (x − a) + 2a + s²/(x − a): vertical asymptote x = a, slant
    asymptote y = x + a, critical points a ± s, relative max 2a − 2s below relative min 2a + 2s."""
    a, s = ri(r, -3, 3), ri(r, 1, 4)
    return a, s, (x ** 2 + s * s - a * a) / (x - a)


def _a07_sign_text(f, a, s):
    return (f"定義域 x ≠ {a}（垂直漸近線 x = {a}）。f′(x) = {L(sp.factor(sp.diff(f, x)))}，"
            f"臨界點 x = {a - s}、{a + s}。符號表要把 x = {a} 也當分界點：x < {a - s} 時 f′ > 0，"
            f"{a - s} < x < {a} 和 {a} < x < {a + s} 時 f′ < 0，x > {a + s} 時 f′ > 0。")


def A07_decreasing(r):
    a, s, f = _a07_rational(r)
    lo, hi = a - s, a + s
    down = f"({lo}, {a}) \\cup ({a}, {hi})"
    up = f"(-\\infty, {lo}) \\cup ({hi}, \\infty)"
    ratio = "除法律寫成導數相除：分子、分母各自求導得 f′ = 2x"
    if r.random() < 0.5:
        word, right, op = "遞減", down, "<"
        expect = f"Union(Interval.open({lo}, {a}), Interval.open({a}, {hi}))"
        wrongs = [W(f"({lo}, {hi})", f"漏掉定義域的斷點 x = {a}：f 在 x = {a} 沒有定義，區間要在那裡分開"),
                  W(up, "把 f′ 的正負號看反了", "P04b"),
                  W("(-\\infty, 0)", ratio, "R03")]
    else:
        word, right, op = "遞增", up, ">"
        expect = f"Union(Interval.open(-oo, {lo}), Interval.open({hi}, oo))"
        wrongs = [W(down, "把 f′ 的正負號看反了", "P04b"),
                  W(f"(-\\infty, {a}) \\cup ({a}, \\infty)",
                    f"只看到分母 (x {'−' if a > 0 else '+'} {abs(a)})² > 0，就以為 f′ 恆正；分子也會變號"),
                  W("(0, \\infty)", ratio, "R03")]
    return Q(f"f(x) = {L(f)} 在哪些區間{word}？", right, wrongs,
             _a07_sign_text(f, a, s) + f"{word}區間是 {right}。",
             check(f"solveset(diff({f}, x) {op} 0, x, Reals)", expect))


def A07_extrema(r):
    a, s, f = _a07_rational(r)
    lo, hi = a - s, a + s
    big, small = 2 * a - 2 * s, 2 * a + 2 * s
    text = lambda mx, mn: f"相對極大值 {L(mx)}，相對極小值 {L(mn)}"
    return Q(f"求 f(x) = {L(f)} 的相對極大值與相對極小值", text(big, small),
             [W(text(small, big), f"以為極大值一定比極小值大。x = {lo} 由增變減才是相對極大；"
                                  f"兩點在垂直漸近線 x = {a} 的兩側，極大值可以比極小值小"),
              W(f"x = {a} 是相對極大，相對極小值 {small}", f"x = {a} 不在定義域，是垂直漸近線，不是極值"),
              W(f"只有相對極小值 {L(f.subs(x, 0))}", "除法律寫成導數相除：分子、分母各自求導得 f′ = 2x，"
                                                     "只找到臨界點 x = 0", "R03")],
             _a07_sign_text(f, a, s) + f"x = {lo} 由增變減，相對極大值 f({lo}) = {big}；"
             f"x = {hi} 由減變增，相對極小值 f({hi}) = {small}。",
             check(f"Tuple(maximum({f}, x, Interval({lo - 1}, {sp.Rational(2 * a - s, 2)})), "
                   f"minimum({f}, x, Interval({sp.Rational(2 * a + s, 2)}, {hi + 1})))", f"Tuple({big}, {small})"))


def A07_asymptotes(r):
    if r.random() < 0.5:                                   # (x² + c)/(x − a): slant y = x + a
        a, s, f = _a07_rational(r)
        vert = f"垂直 x = {a}"
        line = L(x + a)
        right = f"{vert}，斜 y = {line}"
        wrongs = [W(f"{vert}，水平 y = 1", "分子次數比分母高時沒有水平漸近線；只比了最高次項係數", "L15"),
                  W(f"{vert}，斜 y = x", f"只求出斜率 1，漏了截距：長除法的商是 {line}", "L16"),
                  W(f"x = {a - s} 和 x = {a + s}", "那是 f′ = 0 的臨界點（極值的位置），不是漸近線")]
        explain = (f"分母在 x = {a} 為 0、分子是 {s * s} ≠ 0，所以 x = {a} 是垂直漸近線。"
                   f"長除法：{L(f)} = {line} + {L(sp.Integer(s * s) / (x - a))}，x → ±∞ 時餘式趨近 0，"
                   f"斜漸近線是 y = {line}。")
        chk = check(f"Tuple(limit(({f})/x, x, oo), limit({f} - x, x, oo), limit({f}, x, {a}, '+'))",
                    f"Tuple(1, {a}, oo)")
    else:                                                  # kx²/(x² − b²): horizontal y = k
        k, b = ri(r, -4, 4), ri(r, 1, 3)
        f = k * x ** 2 / (x ** 2 - b * b)
        right = f"垂直 x = {-b}、x = {b}，水平 y = {k}"
        wrongs = [W(f"垂直 x = {-b}、x = {b}，水平 y = 0", "分子、分母次數相同時，水平漸近線是最高次項係數的比，不是 0", "L15"),
                  W(f"垂直 x = {b}，水平 y = {k}", f"解 x² − {b * b} = 0 時漏了負根", "P04a"),
                  W(f"x = 0、x = {-b}、x = {b}", "x = 0 是 f′ = 0 的臨界點（相對極值），不是漸近線")]
        inf = "∞" if k > 0 else "−∞"
        explain = (f"分母 x² − {b * b} 在 x = ±{b} 為 0、分子不為 0，所以 x = ±{b} 是垂直漸近線"
                   f"（x → {b}⁺ 時 f → {inf}）。分子、分母都是二次，x → ±∞ 時 f → {k}，水平漸近線是 y = {k}。")
        sgn = "oo" if k > 0 else "-oo"
        chk = check(f"Tuple(limit({f}, x, oo), limit({f}, x, -oo), limit({f}, x, {b}, '+'), limit({f}, x, {-b}, '-'))",
                    f"Tuple({k}, {k}, {sgn}, {sgn})")
    return Q(f"f(x) = {L(f)} 的漸近線是哪些？", right, wrongs, explain, chk)


def A07_concavity(r):
    """f = k/(x² − b²): f″ = k(6x² + 2b²)/(x² − b²)³ never vanishes, yet concavity changes at ±b."""
    k, b = ri(r, -4, 4), ri(r, 1, 3)
    f = sp.Integer(k) / (x ** 2 - b * b)
    outer, inner = f"(-\\infty, {-b}) \\cup ({b}, \\infty)", f"({-b}, {b})"
    left, right_ = f"(-\\infty, {-b}) \\cup ({-b}, 0)", f"(0, {b}) \\cup ({b}, \\infty)"
    whole = f"(-\\infty, {-b}) \\cup ({-b}, {b}) \\cup ({b}, \\infty)"
    up_word = r.random() < 0.5
    word, op = ("凹向上", ">") if up_word else ("凹向下", "<")
    up_set, down_set = (outer, inner) if k > 0 else (inner, outer)
    rising, falling = (left, right_) if k > 0 else (right_, left)   # sign of f′ = −2kx/(x² − b²)²
    answer, other = (up_set, down_set) if up_word else (down_set, up_set)
    slope_set, slope_word = (rising, "遞增") if up_word else (falling, "遞減")
    at_zero_up = k < 0                                            # sign of f″(0) = −2k/b⁴
    if at_zero_up == up_word:
        guess = W(whole, f"f″ = 0 沒有解，就以為凹凸不會改變，只代 x = 0 判斷；凹凸也可能在定義域的斷點 x = ±{b} 改變")
    else:
        guess = W(f"沒有{word}的區間", f"f″ = 0 沒有解，就以為凹凸不會改變，只代 x = 0 判斷；凹凸也可能在定義域的斷點 x = ±{b} 改變")
    expect = (f"Union(Interval.open(-oo, {-b}), Interval.open({b}, oo))" if answer == outer
              else f"Interval.open({-b}, {b})")
    return Q(f"f(x) = {L(f)} 在哪些區間{word}？", answer,
             [W(other, "把凹向上和凹向下對反了：f″ > 0 才是凹向上"),
              W(slope_set, f"用 f′ 的正負號判斷，那是{slope_word}區間"),
              guess],
             f"f″(x) = {L(sp.factor(sp.diff(f, x, 2)))}。分子恆{'正' if k > 0 else '負'}，f″ 永遠不等於 0，"
             f"但分母 (x² − {b * b})³ 在 x = ±{b} 變號，所以凹凸在 x = ±{b} 改變。"
             f"{word}區間是 {answer}。x = ±{b} 不在定義域（垂直漸近線），所以沒有反曲點。",
             check(f"solveset(diff({f}, x, 2) {op} 0, x, Reals)", expect))


# A05's prerequisites are L02 and R05 only: polynomials and powers (roots included), no eˣ, sin, ln.

def A05_root(r):
    s, m, a = ri(r, 1, 5), ri(r, 2, 6), ri(r, -3, 3, exclude=())
    c = s * s - m * a
    g = m * x + c
    expr = (sp.sqrt(g) - s) / (x - a)
    right = sp.Rational(m, 2 * s)
    return Q(f"求 {lim(expr, a)}", right,
             [W(sp.Rational(1, 2 * s), f"分子求導時漏乘內層 {L(g)} 的導數 {m}", "R05"),
              W(sp.Rational(m, s), "把 (√u)′ 寫成 u′/√u，漏了 1/2", "R01"),
              W(sp.Integer(1), "把 0/0 當成 1", "L02"),
              W(DNE, "用除法律去微整個分式，分母平方後代入是 0，誤以為極限不存在")],
             f"代入 x = {a}：分子 √{s * s} − {s} = 0、分母 0，是 0/0。分子求導 {L(sp.diff(sp.sqrt(g), x))}、"
             f"分母求導 1，代入得 {L(right)}。",
             check(lim_check(expr, a), right))


def _power_setup(r):
    """(p x + q)ⁿ with v = p a + q ≠ 0 at the limit point a."""
    # p = ±1 with q = 0 lets SymPy cancel the fraction to 1; q = 0 needs no chain rule at all
    a, p, n = ri(r, -2, 2), r.choice([2, 3, -2, -3]), r.choice([2, 3])
    v = ri(r, -2, 2)
    q = v - p * a
    if q == 0:
        raise Retry
    return a, p, n, v, (p * x + q) ** n


def A05_power(r):
    a, p, n, v, u = _power_setup(r)
    num, den = u - v ** n, x ** 2 - a ** 2
    right = sp.Rational(n * v ** (n - 1) * p, 2 * a)
    again = sp.Rational(n * (n - 1) * v ** (n - 2) * p * p, 2)
    expr = num / den
    once = f"\\frac{{{n * v ** (n - 1) * p}}}{{{2 * a}}}"   # the value after one step, unreduced
    return Q(f"求 {lim(expr, a)}", right,
             [W(sp.Rational(n * v ** (n - 1), 2 * a), f"分子求導時漏乘內層的導數 {p}", "R05"),
              W(again, f"求導一次後代入得 {once}，已經不是不定型，卻又用了一次羅必達"),
              W(DNE, "代入得 0/0 就說極限不存在", "L02"),
              W(sp.Integer(1), "把 0/0 當成 1", "L02")],
             f"代入 x = {a} 得 0/0。分子求導 {L(sp.diff(u, x))}、分母求導 2x，"
             f"代入得 {once} = {L(right)}，已經不是不定型。",
             check(lim_check(expr, a), right))


def A05_not_indeterminate(r):
    a, b, c = ri(r, -3, 3), ri(r, -4, 4), ri(r, -4, 4)
    f, g = x ** 2 + b, x + c
    fa, ga = f.subs(x, a), g.subs(x, a)
    if fa == 0 or ga == 0:
        raise Retry
    right = sp.Rational(fa, ga)
    return Q(f"求 {lim(f / g, a)}", right,
             [W(sp.Rational(2 * a, 1), "不是不定型也用了羅必達，分子分母各自求導"),
              W(sp.Integer(fa), "只把 x 代進分子", "L02"),
              W(sp.Rational(2 * a * ga - fa, ga ** 2), "用除法律去微整個分式，再代入"),
              W(DNE, "以為不能用羅必達就求不出來")],
             f"代入 x = {a}：分子 {fa}、分母 {ga}，不是不定型，直接代入就是答案 {L(right)}。"
             f"這時不能用羅必達：各自求導會得到 {2 * a}，是錯的。",
             check(lim_check(f / g, a), right))


def A05_twice(r):
    a, p, n, v, u = _power_setup(r)
    n = 3                                               # n = 2 would leave a polynomial in x − a
    u = (p * x + v - p * a) ** n
    num = sp.expand(u - v ** n - n * v ** (n - 1) * p * (x - a))
    expr = num / (x - a) ** 2
    right = sp.Integer(n * (n - 1) * v ** (n - 2) * p * p) / 2
    return Q(f"求 {lim(expr, a)}", right,
             [W(sp.Integer(n * (n - 1) * v ** (n - 2) * p) / 2, f"第二次求導時漏乘內層的導數 {p}", "R05"),
              W(sp.Integer(0), "求導一次後分子代入是 0，就說極限是 0，沒注意分母也是 0", "L02"),
              W(DNE, "求導一次後還是 0/0，就說極限不存在", "L02"),
              W(right * 2, "分母 (x − a)² 的二階導數 2 漏了")],
             f"代入 x = {a} 得 0/0；求導一次後分子 {L(sp.diff(num, x))}、分母 {L(2 * (x - a))}，代入還是 0/0，"
             f"所以再用一次：分子 {L(sp.diff(num, x, 2))}、分母 2，代入得 {L(right)}。",
             check(lim_check(expr, a), right))


def A06_one_inf(r):
    # a = 1 or b = 1 would make "forgot the inner derivative" / "b in the denominator" right
    a, b = ri(r, -4, 4, exclude=(0, 1)), ri(r, 2, 3)
    expr = (1 + a * x) ** (sp.Integer(b) / x)
    right = sp.exp(a * b)
    return Q(f"求 {lim(expr, 0)}", right,
             [W(sp.Integer(1), "底數趨近 1，就把 1^∞ 直接當成 1"),
              W(sp.Integer(a * b), f"取對數求出極限 {a * b} 之後，忘了還原成 e 的次方"),
              W(sp.exp(b), f"ln(1 + {a}x) 求導時漏乘內層的導數 {a}", "R05"),
              W(sp.exp(sp.Rational(a, b)), f"把次方 {b}/x 的 {b} 放到分母")],
             f"令 y = {L(expr)}，ln y = {L(b * sp.log(1 + a * x) / x)} 是 0/0。"
             f"羅必達：{L(b * a / (1 + a * x))} → {a * b}，所以 ln y → {a * b}，y → {L(right)}。",
             check(lim_check(expr, 0), right))


def A06_zero_inf(r):
    a = ri(r, -4, 4)
    expr = x * sp.log(1 + sp.Integer(a) / x)
    right = sp.Integer(a)
    return Q(f"求 {lim(expr, sp.oo)}", right,
             [W(sp.Integer(0), "把 ∞·0 當成 0"),
              W(sp.oo, "把 ∞·0 當成 ∞"),
              W(sp.exp(a), "多還原了一次 e 的次方；這題沒有取對數"),
              W(-sp.oo, f"ln(1 + {a}/x) 求導時漏乘內層的導數 {L(-a / x ** 2)}", "R05")],
             f"∞·0 型，改寫成 {L(sp.log(1 + sp.Integer(a) / x))}/(1/x)，是 0/0。分子分母各自求導："
             f"[{L(-a / x ** 2)}/({L(1 + sp.Integer(a) / x)})] ÷ (−1/x²) = {L(a / (1 + a / x))} → {a}。",
             check(lim_check(expr, "oo"), right))


def A06_ratio(r):
    a, b = distinct(r, 2, -3, 3, exclude=())
    base = (x + a) / (x + b)
    expr = base ** x
    right = sp.exp(a - b)
    return Q(f"求 {lim(expr, sp.oo)}", right,
             [W(sp.Integer(1), "底數趨近 1，就把 1^∞ 直接當成 1"),
              W(sp.Integer(a - b), f"取對數求出極限 {a - b} 之後，忘了還原成 e 的次方"),
              W(sp.exp(b - a), f"ln({L(x + a)}) − ln({L(x + b)}) 求導時兩項順序弄反"),
              W(sp.oo, "以為次方 x → ∞，結果就是無限大")],
             f"1^∞ 型。令 y = {L(expr)}，ln y = x[ln({L(x + a)}) − ln({L(x + b)})] = "
             f"[ln({L(x + a)}) − ln({L(x + b)})]/(1/x)，是 0/0。求導得 "
             f"[1/({L(x + a)}) − 1/({L(x + b)})]/(−1/x²) = {L(sp.factor((a - b) * x ** 2 / ((x + a) * (x + b))))} → {a - b}，"
             f"所以 y → {L(right)}。",
             check(lim_check(expr, "oo"), right))


FORMS = {
    "P01a": [P01a_add, P01a_sub, P01a_complex],
    "P01b": [P01b_below, P01b_above, P01b_ratio],
    "P02a": [P02a_square_diff, P02a_conjugate, P02a_binomial],
    "P02b": [P02b_quadratic, P02b_squares, P02b_cube],
    "P02c": [P02c_basic, P02c_quadratics, P02c_split],
    "P02d": [P02d_cubic, P02d_mixed, P02d_quadratic_divisor],
    "P03a": [P03a_factor, P03a_fractional, P03a_negative],
    "P03b": [P03b_pull, P03b_abs, P03b_negative],
    "P03c": [P03c_numerator, P03c_denominator, P03c_difference],
    "P04b": [P04b_quadratic, P04b_negative, P04b_rational],
    "P05a": [P05a_shift, P05a_scale, P05a_reciprocal],
    "P05b": [P05b_sqrt_frac, P05b_log_or_root, P05b_two_sided],
    "P05c": [P05c_two_points, P05c_boundary],
    "P05d": [P05d_read, P05d_write, P05d_reflect],
    "P06a": [P06a_compose, P06a_decompose, P06a_rename],
    "P06b": [P06b_square, P06b_quadratic, P06b_reciprocal],
    "P07a": [P07a_log_rules, P07a_value, P07a_inverse],
    "P07b": [P07b_left, P07b_trends, P07b_inverse],
    "P08a": [P08a_values, P08a_degrees, P08a_tan],
    "P08b": [P08b_identities, P08b_rewrite],
    "P08c": [P08c_bounds, P08c_range, P08c_period],
    "P08d": [P08d_limit, P08d_values, P08d_scaled],
    "P09a": [P09a_point_slope, P09a_two_points],
    "P04a": [P04a_trig_factor, P04a_exp, P04a_root, P04a_log],
    "P10a": [P10a_cone, P10a_shadow, P10a_sphere, P10a_pythag],
    "L01": [L01_both, L01_one_side, L01_hole],
    "L02": [L02_substitute, L02_decide, L02_root],
    "L03": [L03_quadratic, L03_cube, L03_inverse],
    "L04": [L04_basic, L04_shifted, L04_denominator],
    "L05": [L05_oscillate, L05_infinity, L05_choose_bounds],
    "L06": [L06_ratio, L06_one_side, L06_square],
    "L07": [L07_ratio, L07_linear, L07_tan_cos, L07_shift],
    "L08": [L08_delta, L08_simplify, L08_numeric],
    "L09": [L09_fill, L09_join, L09_judge],
    "L10": [L10_interval, L10_statement, L10_discontinuous],
    "L11": [L11_same, L11_lower, L11_higher],
    "L12": [L12_minus, L12_plus, L12_difference],
    "L13": [L13_ratio, L13_growth, L13_tanh],
    "L14": [L14_cancel, L14_side, L14_square],
    "L15": [L15_root, L15_rational, L15_exp],
    "L16": [L16_divide, L16_over_x, L16_degree],
    "D01": [D01_velocity, D01_average, D01_linear_term],
    "D02": [D02_quadratic, D02_recognize, D02_reciprocal],
    "D03": [D03_smooth, D03_kink, D03_jump],
    "D04": [D04_sign, D04_from_derivative, D04_shape],
    "D05": [D05_abs, D05_smooth_abs, D05_implication],
    "D06": [D06_power, D06_quadratic, D06_reciprocal],
    "R01": [R01_rewrite, R01_value, R01_root],
    "R02": [R02_sum, R02_value, R02_compare],
    "R03": [R03_quotient, R03_product, R03_linear],
    "R05": [R05_root, R05_power, R05_nested],
    "R05b": [R05b_base, R05b_exp, R05b_value],
    "R04": [R04_product, R04_power, R04_value],
    "R07": [R07_ln, R07_log_base, R07_logdiff],
    "R06": [R06_dydx, R06_slope, R06_second],
    "R08": [R08_asin, R08_value, R08_atan, R08_inverse],
    "R09": [R09_second, R09_value, R09_nth],
    "R10": [R10_ladder, R10_cone, R10_balloon, R10_shadow],
    "R11": [R11_estimate, R11_linear, R11_differential],
    "A01": [A01_closed, A01_critical, A01_no_max],
    "A02": [A02_cubic, A02_root, A02_rolle, A02_hypotheses],
    "A03": [A03_interval, A03_extrema, A03_double],
    "A04": [A04_concavity, A04_inflection, A04_second_test, A04_zero_test],
    "A05": [A05_root, A05_power, A05_not_indeterminate, A05_twice],
    "A06": [A06_one_inf, A06_zero_inf, A06_ratio],
    "A07": [A07_decreasing, A07_extrema, A07_asymptotes, A07_concavity],
    "A08": [A08_fence, A08_box, A08_two_numbers],
}

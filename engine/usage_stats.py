"""Statistics on the usage records (engine/usage_log.py), for teaching units and for us.

Key measure — root-gap rate of a node:
    sessions whose root gap was the node / sessions whose problem needed the node (diagnosed only)
Counting raw root gaps would favour nodes that many problems use (L02 sits under most limits);
dividing by exposure asks "of the students who needed this skill, how many lacked it?".

Small samples: every rate carries a Wilson 95% interval, and nodes are ranked by its lower bound
so a 3/8 does not outrank a solid 10/34. Groups (school / class) with fewer than MIN_GROUP
students are never shown on their own, so no one can be singled out.
Group vs rest: one-sided Fisher exact test per (group, node) — counts are too small for a z-test,
and the question is only "is this group weaker?" — with Benjamini–Hochberg over all tests.
Caveat: the unit is a session; one student's sessions are not independent.
"""
import math
import sqlite3
from pathlib import Path

import pandas as pd

from .usage_log import STAGES, db_path

MIN_GROUP = 5        # fewest students a group needs to be shown; fewest uses a cell needs
Z95 = 1.959964
TABLES = ["sessions", "session_nodes", "answers", "gaps", "outcomes", "mastery"]
DIAGNOSED = STAGES[STAGES.index("plan"):]


# ── loading ────────────────────────────────────────────────────────

def load(path=None):
    """All tables as DataFrames (empty ones if the database does not exist yet)."""
    path = Path(path or db_path())
    if not path.exists():
        from .usage_log import connect
        connect(path).close()
    with sqlite3.connect(path) as con:
        return {t: pd.read_sql_query(f"SELECT * FROM {t}", con) for t in TABLES}


def subset(data, group=None):
    """Only the sessions of one group code (None = everyone)."""
    if group is None:
        return data
    ids = set(data["sessions"].loc[data["sessions"].group_code == group, "id"])
    out = {"sessions": data["sessions"][data["sessions"].id.isin(ids)]}
    for t in TABLES[1:]:
        out[t] = data[t][data[t].session_id.isin(ids)]
    return out


def diagnosed_ids(data):
    s = data["sessions"]
    return set(s.loc[s.stage_reached.isin(DIAGNOSED), "id"])


def students(sessions):
    """Distinct students: the visit token, or the session itself when no token was stored."""
    return sessions.student_token.where(sessions.student_token != "", sessions.id)


def groups(data, min_size=MIN_GROUP):
    """Group codes with at least min_size distinct students who finished a check, largest first."""
    s = data["sessions"]
    s = s[s.id.isin(diagnosed_ids(data)) & (s.group_code != "")]
    counts = students(s).groupby(s.group_code).nunique().sort_values(ascending=False)
    return list(counts[counts >= min_size].index)


# ── statistics helpers ─────────────────────────────────────────────

def wilson(k, n, z=Z95):
    """Wilson score interval for a proportion k/n; (nan, nan) when n == 0."""
    if n == 0:
        return math.nan, math.nan
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def fisher_exact_p(k1, n1, k2, n2, alternative="greater"):
    """Fisher exact p-value for k1/n1 vs k2/n2 (nan if a group is empty).
    alternative="greater" (default): is group 1's rate higher? — the question a teaching unit asks.
    alternative="two-sided": sum of every table no more likely than the observed one."""
    k1, n1, k2, n2 = int(k1), int(n1), int(k2), int(n2)
    if n1 == 0 or n2 == 0:
        return math.nan
    n, k = n1 + n2, k1 + k2
    total = math.comb(n, n1)

    def prob(x):
        return math.comb(k, x) * math.comb(n - k, n1 - x) / total

    xs = range(max(0, n1 - (n - k)), min(k, n1) + 1)
    if alternative == "greater":
        return min(1.0, sum(prob(x) for x in xs if x >= k1))
    observed = prob(k1)
    return min(1.0, sum(p for p in map(prob, xs) if p <= observed * (1 + 1e-7)))


def benjamini_hochberg(pvalues):
    """BH-adjusted q-values, same order as the input (nan stays nan)."""
    p = pd.Series(pvalues, dtype=float)
    valid = p.dropna().sort_values()
    m = len(valid)
    q = valid * m / pd.Series(range(1, m + 1), index=valid.index)
    q = q[::-1].cummin()[::-1].clip(upper=1.0)
    return p.index.map(lambda i: q.get(i, math.nan)).to_numpy()


def with_interval(df, k, n, prefix=""):
    df[f"{prefix}rate"] = df[k] / df[n]
    bounds = [wilson(a, b) for a, b in zip(df[k], df[n])]
    df[f"{prefix}ci_low"] = [lo for lo, _ in bounds]
    df[f"{prefix}ci_high"] = [hi for _, hi in bounds]
    return df


# ── descriptive tables ─────────────────────────────────────────────

def overview(data):
    s = data["sessions"]
    reached = s.stage_reached.map(STAGES.index) if len(s) else pd.Series(dtype=int)
    funnel = [(stage, int((reached >= i).sum())) for i, stage in enumerate(STAGES[:3])]
    # students with no gap go from the plan straight to the solution, so "learn" is counted
    # from what happened (a learning answer or outcome), not from the furthest stage
    learned = (set(data["answers"].loc[data["answers"].phase == "learn", "session_id"])
               | set(data["outcomes"].session_id) | set(s.loc[s.stage_reached == "learn", "id"]))
    with_gaps = s.id.isin(set(data["gaps"].session_id))
    funnel += [("learn", len(learned & set(s.id))), ("solve", int(s.finished_at.notna().sum()))]
    return {
        "sessions": len(s),
        "diagnosed": len(diagnosed_ids(data)),
        "finished": int(s.finished_at.notna().sum()),
        "pasted": int((s.source == "pasted").sum()),
        "students": int(students(s).nunique()) if len(s) else 0,
        "groups": len(groups(data)),
        "check_answers": int((data["answers"].phase == "check").sum()),
        "funnel": funnel,
        "with_gaps": int(with_gaps.sum()),
    }


def popular_problems(data, bank, top=None):
    """How often each problem was asked: count, share of all sessions."""
    s = data["sessions"]
    if s.empty:
        return pd.DataFrame(columns=["problem", "section", "source", "sessions", "share"])

    def label(row):
        if row.source == "bank" and row.target_id in bank.targets:
            src = bank.targets[row.target_id]["source"]
            return f"{row.target_id}（{src['school']} {src['exam']} {src['number']}）"
        text = " ".join(str(row.problem_text or "").split())
        return "貼上：" + (text[:40] + "…" if len(text) > 40 else text)

    first = s.drop_duplicates("problem_hash").set_index("problem_hash")
    counts = s.problem_hash.value_counts()
    out = pd.DataFrame({
        "problem": [label(first.loc[h]) for h in counts.index],
        "section": [first.loc[h, "section"] for h in counts.index],
        "source": [first.loc[h, "source"] for h in counts.index],
        "sessions": counts.to_numpy(),
    })
    out["share"] = out.sessions / len(s)
    return out.head(top) if top else out


def node_gap_rates(data, bank):
    """Per node: exposure, root-gap count and rate (with Wilson CI), any-gap rate, B/C split."""
    ids = diagnosed_ids(data)
    exposure = data["session_nodes"][data["session_nodes"].session_id.isin(ids)]
    gaps = data["gaps"][data["gaps"].session_id.isin(ids)]
    if exposure.empty:
        return pd.DataFrame(columns=["node", "name", "exposed", "root", "rate", "ci_low", "ci_high",
                                     "any_gap", "any_rate", "type_B", "type_C"])
    roots = gaps[gaps.role == "root"]
    df = pd.DataFrame({"exposed": exposure.groupby("node").size()})
    df["root"] = roots.groupby("node").size()
    df["any_gap"] = gaps.groupby("node").size()
    df["type_B"] = roots[roots.gap_type == "B"].groupby("node").size()
    df["type_C"] = roots[roots.gap_type == "C"].groupby("node").size()
    df = df.fillna(0).astype(int).reset_index()
    df.insert(1, "name", df.node.map(bank.node_name))
    df = with_interval(df, "root", "exposed")
    df["any_rate"] = df.any_gap / df.exposed
    cols = ["node", "name", "exposed", "root", "rate", "ci_low", "ci_high", "any_gap", "any_rate",
            "type_B", "type_C"]
    return df[cols].sort_values(["ci_low", "rate"], ascending=False, ignore_index=True)


def group_comparison(data, bank, min_size=MIN_GROUP):
    """Each eligible group against everyone outside it, per node it was exposed to ≥ min_size times.
    `higher` marks q < 0.05 with the group's rate above the rest; `signal` labels it in words."""
    rows = []
    overall = node_gap_rates(data, bank).set_index("node")
    for g in groups(data, min_size):
        mine = node_gap_rates(subset(data, g), bank).set_index("node")
        for node, r in mine.iterrows():
            if r.exposed < min_size:
                continue
            rest_n = overall.loc[node, "exposed"] - r.exposed
            rest_k = overall.loc[node, "root"] - r.root
            rows.append({"group": g, "node": node, "name": r["name"], "exposed": r.exposed,
                         "root": r.root, "rate": r.rate, "ci_low": r.ci_low, "ci_high": r.ci_high,
                         "rest_exposed": rest_n, "rest_rate": rest_k / rest_n if rest_n else math.nan,
                         "p": fisher_exact_p(r.root, r.exposed, rest_k, rest_n)})
    df = pd.DataFrame(rows, columns=["group", "node", "name", "exposed", "root", "rate", "ci_low",
                                     "ci_high", "rest_exposed", "rest_rate", "p"])
    df["q"] = benjamini_hochberg(df.p) if len(df) else []
    df["higher"] = (df.q < 0.05) & (df.rate > df.rest_rate)
    # 明顯偏高: survives the correction; 值得留意: p < 0.05 alone, a lead to watch as data grows
    df["signal"] = ""
    df.loc[(df.p < 0.05) & (df.rate > df.rest_rate), "signal"] = "值得留意"
    df.loc[df.higher, "signal"] = "明顯偏高"
    return df.sort_values(["group", "ci_low"], ascending=[True, False], ignore_index=True)


def learning_outcomes(data, bank):
    """Per node taught: how many learned it, were already fine after the root, still need practice."""
    o = data["outcomes"]
    if o.empty:
        return pd.DataFrame(columns=["node", "name", "taught", "learned", "skipped", "needs_practice",
                                     "rate", "ci_low", "ci_high"])
    df = o.pivot_table(index="node", columns="outcome", aggfunc="size", fill_value=0)
    for c in ("learned", "skipped", "needs_practice"):
        if c not in df:
            df[c] = 0
    df["taught"] = df.learned + df.needs_practice   # skipped nodes were not taught
    df = df.reset_index()
    df.insert(1, "name", df.node.map(bank.node_name))
    df = df[df.taught > 0].copy()
    df = with_interval(df, "learned", "taught")
    cols = ["node", "name", "taught", "learned", "skipped", "needs_practice", "rate", "ci_low", "ci_high"]
    # lowest learning first, ranked by the CI's upper bound so a 0/1 does not top the list
    return df[cols].sort_values(["ci_high", "rate"], ignore_index=True)


def mastery_summary(data, bank):
    """Per taught node, how practice rounds ended (PROJECT.md 系統流程 6):
    A mastered; B knows the idea but cannot apply it (more application items);
    C concept not understood (explain it another way). Shares are of first rounds, so a
    student who needed two rounds counts once. Many C → the lesson needs rewriting; many B →
    the node needs more application practice."""
    m = data["mastery"]
    cols = ["node", "name", "first_rounds", "A", "B", "C", "share_A", "share_B", "share_C",
            "tier3_rate", "mastered", "taught", "mastered_rate"]
    if m.empty:
        return pd.DataFrame(columns=cols)
    first = m[m["round"] == 1]
    df = first.pivot_table(index="node", columns="decision", aggfunc="size", fill_value=0)
    for c in "ABC":
        if c not in df:
            df[c] = 0
    df["first_rounds"] = df.A + df.B + df.C
    for c in "ABC":
        df[f"share_{c}"] = df[c] / df.first_rounds
    t3 = m.groupby("node")[["tier3_right", "tier3_total"]].sum()
    df["tier3_rate"] = t3.tier3_right / t3.tier3_total.where(t3.tier3_total > 0)
    per_session = m.groupby(["session_id", "node"]).decision.apply(lambda d: "A" in set(d))
    df["mastered"] = per_session.groupby("node").sum()
    df["taught"] = per_session.groupby("node").size()
    df["mastered_rate"] = df.mastered / df.taught
    df = df.reset_index()
    df.insert(1, "name", df.node.map(bank.node_name))
    return df[cols].sort_values(["share_C", "share_B"], ascending=False, ignore_index=True)


def item_analysis(data, bank, phase="check"):
    """Probe item difficulty (classical p = proportion correct) with Wilson CI and a flag for
    items too easy (p > 0.9) or too hard (p < 0.2) once n ≥ MIN_GROUP.
    Only 應用 items are flagged: a 概念 item is asked only after its node failed, so its p is
    biased low by who gets asked (selection), not by how hard it is."""
    a = data["answers"][data["answers"].phase == phase]
    if a.empty:
        return pd.DataFrame(columns=["item_id", "node", "kind", "n", "correct", "rate", "ci_low",
                                     "ci_high", "flag"])
    df = a.groupby(["item_id", "node", "kind"]).correct.agg(n="size", correct="sum").reset_index()
    df = with_interval(df, "correct", "n")
    df["flag"] = ""
    enough = (df.n >= MIN_GROUP) & (df.kind == "應用")
    df.loc[enough & (df.rate > 0.9), "flag"] = "太簡單"
    df.loc[enough & (df.rate < 0.2), "flag"] = "太難"
    return df.sort_values("rate", ignore_index=True)


def group_report(data, bank, group, top=10):
    """What a teaching unit receives: its weakest nodes, compared with everyone else."""
    mine = subset(data, group)
    rates = node_gap_rates(mine, bank)
    rates = rates[(rates.exposed >= MIN_GROUP) & (rates.root > 0)].head(top)
    comp = group_comparison(data, bank)
    comp = comp[comp.group == group].set_index("node")[["rest_rate", "p", "q", "higher", "signal"]]
    return {
        "group": group,
        "overview": overview(mine),
        "weak_nodes": rates.join(comp, on="node"),
        "problems": popular_problems(mine, bank, top=top),
    }

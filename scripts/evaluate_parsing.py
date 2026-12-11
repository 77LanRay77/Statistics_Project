"""Measure how well the AI splitter labels target problems with knowledge-graph nodes.

Each target problem is sent to the model as a student would paste it (statement
and choices, annotations hidden), with that problem left out of the few-shot examples.
The predicted nodes are compared with our hand annotation:
  strict    precision / recall of the nodes named in the steps
  lenient   a predicted node also counts when it is a prerequisite of an annotated node,
            and an annotated node counts as found when a predicted node builds on it
            (the ability map adds all prerequisites anyway, so these errors cost little)
  answers   the model's SymPy check (verified / mismatch / …) and whether its claimed
            answer equals ours

Usage: .venv/bin/python scripts/evaluate_parsing.py [max_problems]
Writes doc/eval/parsing-<model>-<date>.json; a later run on the same day writes -v2, -v3, ...
"""
import collections
import datetime
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from engine import load_bank, llm  # noqa: E402
from engine.sympy_check import checks_something_else, evaluate, is_safe, ns, part_of, safe_ns  # noqa: E402

bank = load_bank()
targets = list(bank.targets.values())[:int(sys.argv[1]) if len(sys.argv) > 1 else None]
client = llm.make_client()
model = llm.model_name()


def call(target, attempts=4):
    errors = []  # why earlier attempts failed (kept even when a later one succeeds)
    for i in range(attempts):
        try:
            start = time.time()
            data, usage = llm.split_problem(llm.problem_text(target), bank, client, model, exclude=target["id"],
                                            retries=0)  # retried below, so the attempts are counted
            return data, usage, time.time() - start, None, i + 1, errors
        except llm.SplitError as e:
            error = f"SplitError: {e}"
            errors.append(error)
        except Exception as e:  # noqa: BLE001 - rate limits and server errors: retry
            error = f"{type(e).__name__}: {e}"[:200]
            errors.append(error)
            if not (llm.is_timeout(e) or any(code in str(e) for code in
                                             ("429", "503", "500", "RESOURCE_EXHAUSTED", "UNAVAILABLE"))):
                break
        time.sleep(2 ** i * 3)
    return None, {"input": 0, "output": 0}, 0, error, i + 1, errors


def letters(text):
    return "".join(sorted(c for c in str(text).upper() if c in "ABCDEFGH"))


def same_answer(target, data, verified=False):
    """Does the model's answer equal ours? Choice questions compare the letters (our checks
    there verify intermediate values); others compare check_expect with our expect by SymPy.
    `verified`: the model's own check computed its check_expect, which then also counts when
    its entries are among those of our expect tuple or set (sympy_check.part_of). None when
    there is nothing to compare: proofs, or a check of an intermediate step such as f′(x)."""
    if target.get("choices"):
        return letters(data.get("answer")) == letters(target["answer"])
    gold = (target.get("check") or {}).get("expect")
    claimed = data.get("check_expect", "").strip()
    if not gold or not claimed:
        return None
    # Our checks often verify a tuple of intermediate values (e.g. both squeeze bounds), so
    # also compare the model's value with our displayed answer, and the displayed answers.
    pairs = [(claimed, gold), (claimed, normalize(target["answer"])),
             (normalize(data.get("answer")), normalize(target["answer"]))]
    for a, b in pairs:
        if a and b and a == b:
            return True
        if is_safe(a) and is_safe(b):
            try:
                if evaluate(a, b, {**ns, **safe_ns})[0]:
                    return True
            except Exception:  # noqa: BLE001 - unparsable text just does not match
                pass
    if checks_something_else(claimed, gold):
        return None
    return verified and part_of(claimed, gold)


def normalize(text):
    """Display answer → SymPy-ish text: '2/π' → '2/pi', 'y = 9x − 17' → '9x-17'."""
    text = str(text or "")
    for a, b in (("π", "pi"), ("−", "-"), ("√", "sqrt"), ("∞", "oo"), (" ", "")):
        text = text.replace(a, b)
    return text.removeprefix("y=")


def evaluate_one(target):
    data, usage, seconds, error, attempts, retry_errors = call(target)
    gold = {s for step in target["steps"] for s in step["skills"]}
    row = {"id": target["id"], "chapter": str(target.get("section", "?")).split(".")[0], "gold": sorted(gold),
           "seconds": round(seconds, 1), "attempts": attempts, "retry_errors": retry_errors, "usage": usage, "error": error}
    if data is None:
        return row
    row["in_scope"] = data.get("in_scope", True)
    pred = {s for step in data.get("steps", []) for s in step["skills"]}
    row["pred"] = sorted(pred)
    row["steps"] = data.get("steps", [])
    row["check"] = llm.verify(data)[0] if row["in_scope"] else "none"
    row["same_answer"] = same_answer(target, data, row["check"] == "verified")
    row["answer"] = {"gold": str(target["answer"]), "model": data.get("answer"),
                     "check_expr": data.get("check_expr"), "check_expect": data.get("check_expect")}
    gold_closure = gold | {a for g in gold for a in bank.ancestors(g)}
    pred_closure = pred | {a for p in pred for a in bank.ancestors(p)}
    row["hit"] = len(pred & gold)
    row["lenient_hit_pred"] = len(pred & gold_closure)   # predicted nodes that are gold or below gold
    row["lenient_hit_gold"] = len(gold & pred_closure)   # gold nodes covered by the predicted map
    return row


WORKERS = 4
print(f"評估 {len(targets)} 題（模型 {model}，同時 {WORKERS} 題，每題約 10–30 秒，單次請求最多 "
      f"{llm.REQUEST_TIMEOUT_S} 秒，逾時或伺服器忙碌會重試）…", flush=True)
by_id = {}
pool = ThreadPoolExecutor(max_workers=WORKERS)
try:
    futures = [pool.submit(evaluate_one, t) for t in targets]
    for done, future in enumerate(as_completed(futures), 1):
        r = future.result()
        by_id[r["id"]] = r
        note = (f"  第 {r['attempts']} 次才成功（{r['retry_errors'][-1][:60]}）"
                if r["attempts"] > 1 and r["error"] is None else "")
        note += f"  失敗：{r['error']}" if r["error"] else ""
        print(f"  [{done}/{len(targets)}] {r['id']}  {r['seconds']}s{note}", flush=True)
except KeyboardInterrupt:
    pool.shutdown(wait=False, cancel_futures=True)
    sys.exit(f"\n中斷：已完成 {len(by_id)} 題，沒有寫入結果。")
pool.shutdown()
rows = [by_id[t["id"]] for t in targets]

ok = [r for r in rows if "pred" in r]
n_pred = sum(len(r["pred"]) for r in ok)
n_gold = sum(len(r["gold"]) for r in ok)


def ratio(a, b):
    return a / b if b else 0.0


for r in rows:
    if "pred" not in r:
        print(f"  FAIL  {r['id']}: {r['error']}")
        continue
    missing = sorted(set(r["gold"]) - set(r["pred"]))
    extra = sorted(set(r["pred"]) - set(r["gold"]))
    flag = "" if r["in_scope"] else "  [判為超出範圍]"
    print(f"  {r['hit']}/{len(r['gold'])}  {r['id']:<22} 漏 {missing or '-'}  多 {extra or '-'}  "
          f"驗算 {r['check']}  答案相同 {r['same_answer']}  {r['seconds']}s{flag}")

checks = collections.Counter(r["check"] for r in ok)
answers = [r["same_answer"] for r in ok if r["same_answer"] is not None]
tokens_in = sum(r["usage"]["input"] for r in rows)
tokens_out = sum(r["usage"]["output"] for r in rows)
seconds = sorted(r["seconds"] for r in ok)


def by_chapter():
    """Chapter 1–2 must not regress when chapters 3–4 are added, so score each part alone."""
    parts = {}
    for r in ok:
        parts.setdefault("1–2" if r["chapter"] in ("1", "2") else r["chapter"], []).append(r)
    out = {}
    for name, rs in sorted(parts.items()):
        pred, gold = sum(len(r["pred"]) for r in rs), sum(len(r["gold"]) for r in rs)
        out[name] = {"problems": len(rs),
                     "strict_precision": round(ratio(sum(r["hit"] for r in rs), pred), 3),
                     "strict_recall": round(ratio(sum(r["hit"] for r in rs), gold), 3),
                     "lenient_recall": round(ratio(sum(r["lenient_hit_gold"] for r in rs), gold), 3)}
    return out


summary = {
    "model": model,
    "date": datetime.date.today().isoformat(),
    "problems": len(rows),
    "failed": len(rows) - len(ok),
    "out_of_scope": sum(1 for r in ok if not r["in_scope"]),
    "strict_precision": round(ratio(sum(r["hit"] for r in ok), n_pred), 3),
    "strict_recall": round(ratio(sum(r["hit"] for r in ok), n_gold), 3),
    "lenient_precision": round(ratio(sum(r["lenient_hit_pred"] for r in ok), n_pred), 3),
    "lenient_recall": round(ratio(sum(r["lenient_hit_gold"] for r in ok), n_gold), 3),
    "checks": dict(checks),
    "same_answer": f"{sum(answers)}/{len(answers)}",
    "by_chapter": by_chapter(),
    "mean_seconds": round(ratio(sum(seconds), len(ok)), 1),
    # Latency: 12/09 took twice as long as 12/07 with the same token counts. Output tokens per
    # second and the retry count tell a slower server from a longer answer or hidden retries.
    "median_seconds": seconds[len(seconds) // 2] if seconds else 0,
    "max_seconds": seconds[-1] if seconds else 0,
    "output_tokens_per_second": round(ratio(sum(r["usage"]["output"] for r in ok), sum(seconds)), 1),
    "retried": sum(1 for r in rows if r["attempts"] > 1),
    "tokens": {"input": tokens_in, "output": tokens_out},
}
print()
for key, value in summary.items():
    print(f"{key:>18}: {value}")

out = ROOT / "doc" / "eval" / f"parsing-{model}-{summary['date']}.json"
n = 2
while out.exists():  # a second run on the same day keeps the first: -v2, -v3, ...
    out = out.with_name(f"parsing-{model}-{summary['date']}-v{n}.json")
    n += 1
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"\n寫入 {out.relative_to(ROOT)}")

"""Write the Markdown report a teaching unit receives: which skills its students lack most.

Usage:
  .venv/bin/python scripts/usage_report.py                       # everyone, real records
  .venv/bin/python scripts/usage_report.py --group "國立陽明交通大學 資訊工程系"  # one school + department
  .venv/bin/python scripts/usage_report.py --db records/simulated.sqlite3 --group "示範大學 甲系"
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine import load_bank  # noqa: E402
from engine import usage_stats as us  # noqa: E402
from engine.usage_log import db_path, normalize_group  # noqa: E402


def pct(x):
    return f"{x * 100:.0f}%"


def report(data, bank, group=None, top=10, simulated=False):
    lines = []
    if group:
        if group not in us.groups(data):
            return f"科系「{group}」完成檢查的學生少於 {us.MIN_GROUP} 人，不單獨產生報告。\n"
        rep = us.group_report(data, bank, group, top)
        ov, weak, problems = rep["overview"], rep["weak_nodes"], rep["problems"]
        lines.append(f"# 學習弱點報告：{group}")
    else:
        ov = us.overview(data)
        weak = us.node_gap_rates(data, bank)
        weak = weak[(weak.exposed >= us.MIN_GROUP) & (weak.root > 0)].head(top)
        problems = us.popular_problems(data, bank, top)
        lines.append("# 學習弱點報告：全部使用者")
    if simulated:
        lines.append("\n> **模擬資料**：由模擬學生產生，不是真實學生的紀錄。")
    lines.append(f"\n{ov['students']} 位學生、使用 {ov['sessions']} 人次，完成檢查 {ov['diagnosed']} 人次，走完全程 {ov['finished']} 人次。")
    lines.append("\n## 最多人卡住的能力\n")
    lines.append("根源缺口比率＝這個能力是卡住根源的次數 ÷ 題目用到它的次數（括號為 95% 信賴區間，依下限排序）。\n")
    head = "| 能力 | 根源缺口比率 | 次數 |" + (" 其他系 | 判讀 |" if group else "")
    lines += [head, "|" + "---|" * (head.count("|") - 1)]
    for _, r in weak.iterrows():
        row = (f"| {r['name']}（{r.node}） | {pct(r.rate)}（{pct(r.ci_low)}–{pct(r.ci_high)}） "
               f"| {r.root}/{r.exposed} |")
        if group:
            rest = "—" if r.isna().get("rest_rate", True) else pct(r.rest_rate)
            signal = r.get("signal")
            row += f" {rest} | {signal if isinstance(signal, str) else ''} |"
        lines.append(row)
    lines.append("\n## 最多人問的題目\n")
    lines += ["| 題目 | 次數 |", "|---|---|"]
    lines += [f"| {r.problem} | {r.sessions} |" for _, r in problems.iterrows()]
    lines.append(f"\n人數少於 {us.MIN_GROUP} 的科系不單獨顯示；「明顯偏高」＝單尾 Fisher 精確檢定經 "
                 "Benjamini–Hochberg 校正後 q < 0.05；「值得留意」＝只有未校正的 p < 0.05。")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=None)
    ap.add_argument("--group", default=None)
    ap.add_argument("--top", type=int, default=10)
    args = ap.parse_args()
    path = args.db or db_path()
    print(report(us.load(path), load_bank(), normalize_group(args.group) or None, args.top,
                 simulated=path.name == "simulated.sqlite3"), end="")

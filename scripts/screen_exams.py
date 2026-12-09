"""Score each downloaded exam PDF for chapter-2 (limits & derivatives) relevance.

Writes doc/raw/screening.csv sorted by score. Score = chapter-2 keyword hits minus
integral-topic hits, so first-quarter / fall-midterm exams float to the top.
"""
import csv
import logging
import re
import sys
from pathlib import Path

from pypdf import PdfReader

logging.getLogger("pypdf").setLevel(logging.ERROR)  # font-encoding warnings are noise here

RAW = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent.parent / "doc/raw")

CH2 = {
    "lim": r"\blim\b",
    "continu": r"continu|連續",
    "asymptote": r"asymptot|漸近",
    "derivative_def": r"definition of (the )?derivative|導數的定義|differentiable|可微",
    "tangent": r"tangent line|切線",
    "squeeze": r"squeeze|sandwich|夾擠",
    "ivt": r"intermediate value|中間值",
    "epsilon": r"ε|epsilon|δ",
}
LATER = {
    "integral": r"∫|integra|積分",
    "series": r"series|級數",
    "volume_area": r"volume|體積|arc length|弧長",
}

def text_of(pdf):
    try:
        return "\n".join(p.extract_text() or "" for p in PdfReader(pdf).pages)
    except Exception as e:  # damaged or scanned PDF
        return f"__error__ {e}"

rows = []
manifest = {r["local"]: r for r in csv.DictReader(open(RAW / "manifest.csv", encoding="utf-8"))}
for local, m in manifest.items():
    if m["status"] not in ("ok", "cached"):
        continue
    t = text_of(RAW / local)
    if t.startswith("__error__") or len(t.strip()) < 200:
        rows.append(dict(local=local, label=m["label"], chars=len(t.strip()), score="", note="no text (scanned?)"))
        continue
    low = t.lower()
    hits = {k: len(re.findall(p, low)) for k, p in CH2.items()}
    later = {k: len(re.findall(p, low)) for k, p in LATER.items()}
    score = sum(hits.values()) - sum(later.values())
    rows.append(dict(local=local, label=m["label"], chars=len(t), score=score,
                     note=" ".join(f"{k}={v}" for k, v in {**hits, **later}.items() if v)))

rows.sort(key=lambda r: (r["score"] == "", -(r["score"] or 0)))
with open(RAW / "screening.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["local", "label", "chars", "score", "note"])
    w.writeheader()
    w.writerows(rows)
scored = [r for r in rows if r["score"] != ""]
print(f"{len(rows)} files, {len(scored)} with text, {len(rows) - len(scored)} without text")
print(f"score > 10: {sum(r['score'] > 10 for r in scored)}")
for r in rows[:25]:
    print(f"{r['score']:>4}  {r['local']:<55} {r['note']}")

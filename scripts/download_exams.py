"""Download NTU 微甲 + NYCU 微甲(一) 會考 PDFs listed on their index pages, with a manifest."""
import csv, re, sys, time, urllib.request
from html.parser import HTMLParser
from pathlib import Path

NTU_HTML, NYCU_HTML, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
NYCU_BASE = "https://www.nycu.edu.tw"

class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.cur = None; self.text = []; self.out = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href", "").lower().endswith(".pdf"):
            self.cur = [a["href"], ""]
    def handle_endtag(self, tag):
        if tag == "a" and self.cur:
            self.out.append((self.cur[0], self.cur[1].strip(), " ".join(self.text[-15:]))); self.cur = None
    def handle_data(self, d):
        d = d.strip()
        if not d: return
        if self.cur is not None: self.cur[1] += d
        else: self.text.append(d)

def links(path):
    p = Links(); p.feed(path.read_text(encoding="utf-8", errors="replace")); return p.out

rows, seen = [], set()
for href, label, _ in links(NTU_HTML):
    if href in seen: continue
    seen.add(href)
    dirtag = href.split("/~mathcal/download/")[1].rsplit("/", 1)[0].replace("/", "-")
    name = href.rsplit("/", 1)[1]
    rows.append(dict(source="ntu", year="", label=label, url=href,
                     local=f"ntu/{dirtag}__{name}"))
kind = {"exam": "exam", "answer": "answer", "suggested answers": "solution"}
for href, label, ctx in links(NYCU_HTML):
    years = re.findall(r"(\d+) Fall Semester", ctx)
    y = years[-1] if years else "unknown"
    k = kind.get(label.lower(), label.lower().replace(" ", "_"))
    rows.append(dict(source="nycu", year=y, label=label, url=NYCU_BASE + href,
                     local=f"nycu/{y}_{k}.pdf"))

for r in rows:
    dest = OUT / r["local"]; dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        r["status"], r["bytes"] = "cached", dest.stat().st_size; continue
    try:
        req = urllib.request.Request(r["url"].replace("http://", "https://", 1) if r["source"] == "ntu" else r["url"])
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        if not data.startswith(b"%PDF"):
            raise ValueError("not a PDF")
        dest.write_bytes(data); r["status"], r["bytes"] = "ok", len(data)
    except Exception as e:
        r["status"], r["bytes"] = f"error: {e}", 0
    print(r["status"], r["local"], flush=True)
    time.sleep(1)

with open(OUT / "manifest.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["source", "year", "label", "url", "local", "status", "bytes"])
    w.writeheader(); w.writerows(rows)
ok = sum(r["status"] in ("ok", "cached") for r in rows)
print(f"done: {ok}/{len(rows)} ok")

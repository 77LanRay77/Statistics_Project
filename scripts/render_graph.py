"""Render data/knowledge_graph.yaml + data/target_problems.yaml as a self-contained HTML page.

Usage: .venv/bin/python scripts/render_graph.py [output.html]
Columns = depth (longest prereq chain), so foundations sit on the left and derivatives on the right.
The page also lists granularity signals: oversized steps, co-occurring nodes, redundant edges, unused nodes.
"""
import html
import itertools
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import yaml

root = Path(__file__).parent.parent
out = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "data/knowledge_graph.html"
nodes = yaml.safe_load((root / "data/knowledge_graph.yaml").read_text(encoding="utf-8"))["nodes"]
problems = yaml.safe_load((root / "data/target_problems.yaml").read_text(encoding="utf-8"))["problems"]
by_id = {n["id"]: n for n in nodes}

depth_memo, anc_memo = {}, {}
def depth(i):
    if i not in depth_memo:
        depth_memo[i] = 1 + max((depth(p) for p in by_id[i]["prereqs"]), default=0)
    return depth_memo[i]

def ancestors(i):
    if i not in anc_memo:
        anc_memo[i] = set().union(*({p} | ancestors(p) for p in by_id[i]["prereqs"])) if by_id[i]["prereqs"] else set()
    return anc_memo[i]

dependents = defaultdict(list)
for n in nodes:
    for p in n["prereqs"]:
        dependents[p].append(n["id"])

# ── Layout: one column per depth, rows ordered by a few barycenter sweeps to reduce crossings ──
cols = defaultdict(list)
for n in nodes:
    cols[depth(n["id"])].append(n["id"])
row = {}
for d in cols:
    for k, i in enumerate(cols[d]):
        row[i] = k
for _ in range(4):
    for d in sorted(cols)[1:]:
        cols[d].sort(key=lambda i: sum(row[p] for p in by_id[i]["prereqs"]) / len(by_id[i]["prereqs"]))
        for k, i in enumerate(cols[d]):
            row[i] = k
    for d in sorted(cols, reverse=True)[1:]:
        cols[d].sort(key=lambda i: (sum(row[c] for c in dependents[i]) / len(dependents[i])) if dependents[i] else row[i])
        for k, i in enumerate(cols[d]):
            row[i] = k

BOX_W, BOX_H, COL_GAP, ROW_GAP, PAD = 200, 46, 64, 16, 24
max_rows = max(len(c) for c in cols.values())
height = PAD * 2 + 28 + max_rows * (BOX_H + ROW_GAP)
width = PAD * 2 + len(cols) * BOX_W + (len(cols) - 1) * COL_GAP
pos = {}
for d, ids in cols.items():
    offset = (max_rows - len(ids)) * (BOX_H + ROW_GAP) / 2
    for k, i in enumerate(ids):
        pos[i] = (PAD + (d - 1) * (BOX_W + COL_GAP), PAD + 28 + offset + k * (BOX_H + ROW_GAP))

# ── Usage of each node in target problems ──
usage = defaultdict(list)       # node -> [(problem id, step text)]
gaps = defaultdict(list)        # node -> [(problem id, pick, reason, evidence)]
pair_count = Counter()
big_steps = []
for pr in problems:
    for s in pr.get("steps", []):
        for i in s["skills"]:
            usage[i].append((pr["id"], s["do"]))
        for a, b in itertools.combinations(sorted(set(s["skills"])), 2):
            pair_count[(a, b)] += 1
        if len(s["skills"]) >= 3:
            big_steps.append((pr["id"], s["do"], s["skills"]))
    for w in pr.get("wrong_answers", []):
        gaps[w["likely_gap"]].append((pr["id"], str(w.get("pick") or w["pattern"]), w["reason"], w["evidence"]))

redundant = [(n["id"], p, q) for n in nodes for p in n["prereqs"] for q in n["prereqs"]
             if q != p and p in ancestors(q)]
nested_tags = []  # a step tags both a node and one of its ancestors
for pr in problems:
    for s in pr.get("steps", []):
        for a in s["skills"]:
            for b in s["skills"]:
                if a != b and b in ancestors(a):
                    nested_tags.append((pr["id"], a, b))
unused = [i for i in by_id if not usage[i] and not gaps[i]]
many_mis = [i for i in by_id if len(by_id[i]["misconceptions"]) >= 3]

layer_name = {"P": "先備", "L": "極限", "D": "導數", "R": "微分法則", "A": "導數的應用"}
data = {
    i: {
        "id": i, "name": n["name"], "can_do": n["can_do"], "source": n["source"],
        "prereqs": n["prereqs"], "dependents": dependents[i],
        "ancestors": sorted(ancestors(i)),
        "misconceptions": n["misconceptions"],
        "usage": usage[i], "gaps": gaps[i], "depth": depth(i),
    }
    for i, n in by_id.items()
}

e = html.escape

def fit(text, limit=13):
    # CJK glyphs are about twice as wide as ASCII at the same font size
    width = 0
    for k, ch in enumerate(text):
        width += 1 if ord(ch) > 0x2E80 else 0.55
        if width > limit:
            return text[:k] + "…"
    return text

def chip(i):
    return f'<button class="chip L{i[0]}" data-go="{i}">{i}</button>'

def svg():
    parts = []
    for d in sorted(cols):
        x = PAD + (d - 1) * (BOX_W + COL_GAP) + BOX_W / 2
        parts.append(f'<text class="colhead" x="{x}" y="{PAD + 8}" text-anchor="middle">深度 {d}</text>')
    for n in nodes:
        x2, y2 = pos[n["id"]]
        for p in n["prereqs"]:
            x1, y1 = pos[p]
            sx, sy, tx, ty = x1 + BOX_W, y1 + BOX_H / 2, x2, y2 + BOX_H / 2
            mx = (sx + tx) / 2
            parts.append(f'<path class="edge" data-from="{p}" data-to="{n["id"]}" '
                         f'd="M{sx},{sy} C{mx},{sy} {mx},{ty} {tx},{ty}"/>')
    for i, (x, y) in pos.items():
        n = by_id[i]
        uses = len(usage[i])
        cls = "node L" + i[0] + ("" if uses or gaps[i] else " unused") + (" draft" if n.get("draft") else "")
        name = fit(n["name"])
        parts.append(
            f'<g class="{cls}" data-id="{i}" transform="translate({x},{y})" tabindex="0">'
            f'<title>{e(n["name"])}</title>'
            f'<rect width="{BOX_W}" height="{BOX_H}" rx="7"/>'
            f'<text class="nid" x="10" y="18">{i}</text>'
            f'<text class="cnt" x="{BOX_W - 10}" y="18" text-anchor="end">{uses} 步・{len(n["misconceptions"])} 錯</text>'
            f'<text class="nname" x="10" y="36">{e(name)}</text></g>')
    return f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}">{"".join(parts)}</svg>'

def li(items):
    return "".join(f"<li>{x}</li>" for x in items) or "<li class='muted'>無</li>"

checks = f"""
<details open><summary>一步對到 3 個以上節點（{len(big_steps)}）</summary>
<p class="hint">一步要用到很多節點，表示這一步可以再拆，或其中某些節點太細。</p>
<ul>{li(f'{e(p)}：{e(do)}<br>{" ".join(chip(s) for s in sk)}' for p, do, sk in big_steps)}</ul></details>

<details open><summary>同一步同時標了節點和它自己的先備（{len(nested_tags)}）</summary>
<p class="hint">如果後面的節點已經包含前面那個，標註時只留最具體的那個，診斷時再往下追；否則就是兩者其實是同一件事，可考慮合併。</p>
<ul>{li(f'{e(p)}：{chip(a)} 已經依賴 {chip(b)}' for p, a, b in nested_tags)}</ul></details>

<details open><summary>常一起出現的節點對（同一步出現 ≥ 2 次）</summary>
<p class="hint">總是綁在一起、無法單獨出題的兩個節點，是合併的候選。</p>
<ul>{li(f'{chip(a)} {chip(b)}：{c} 次' for (a, b), c in pair_count.most_common() if c >= 2)}</ul></details>

<details><summary>常見錯誤 ≥ 3 條的節點（{len(many_mis)}）</summary>
<p class="hint">如果這些錯誤講的是不同的事（補救教學不一樣），節點太粗，應該拆開。</p>
<ul>{li(f'{chip(i)} {e(by_id[i]["name"])}<ul>{li(e(m) for m in by_id[i]["misconceptions"])}</ul>' for i in many_mis)}</ul></details>

<details><summary>多餘的先備邊（{len(redundant)}）</summary>
<p class="hint">YAML 規定 prereqs 只列直接先備。這些邊已經能經由另一個先備間接推得。</p>
<ul>{li(f'{chip(n)} 的先備 {chip(p)} 已經經由 {chip(q)} 推得' for n, p, q in redundant)}</ul></details>

<details><summary>沒有任何目標題用到的節點（{len(unused)}）</summary>
<p class="hint">可能只是還沒挑到題目；如果挑完 50 題仍沒用到，考慮刪除或併入別的節點。</p>
<p>{" ".join(chip(i) for i in unused)}</p></details>
"""

problem_rows = "".join(
    f'<details><summary>{e(pr["id"])}（{e(pr["section"])}，{e(pr["format"])}）</summary><ol>'
    + "".join(f'<li>{e(s["do"])}<br>{" ".join(chip(k) for k in s["skills"])}</li>' for s in pr["steps"])
    + "</ol></details>"
    for pr in problems)

counts = Counter(i[0] for i in by_id)
drafts = [i for i in by_id if by_id[i].get("draft")]
summary = (f'{len(nodes)} 個節點（' + "、".join(f"{layer_name[k]} {counts[k]}" for k in "PLDRA" if counts[k])
           + (f"；草稿 {len(drafts)}" if drafts else "")
           + f'），{sum(len(n["prereqs"]) for n in nodes)} 條先備邊，'
           + f'{sum(len(n["misconceptions"]) for n in nodes)} 條常見錯誤，{len(problems)} 題目標題')

page = f"""<!doctype html>
<!-- 由 scripts/render_graph.py 產生，請改 YAML 後重新執行，不要手改本檔 -->
<html lang="zh-Hant-TW"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>微積分知識圖譜</title>
<style>
:root {{
  --bg: #f7f7f5; --panel: #ffffff; --ink: #1d1d1b; --muted: #6b6b66; --line: #d6d6d0;
  --P: #3f7d58; --L: #2f63a8; --D: #a2493b; --R: #7a4fa3; --A: #8a6d1f; --anc: #c98a10; --desc: #2f63a8; --edge: #b9b9b2;
}}
@media (prefers-color-scheme: dark) {{
  :root:not([data-theme="light"]) {{
    --bg: #171716; --panel: #22221f; --ink: #ecece6; --muted: #9c9c94; --line: #3a3a36;
    --P: #6cbf8b; --L: #78a6e6; --D: #e08a7a; --R: #b493d8; --A: #d6b85a; --anc: #f0b84a; --desc: #78a6e6; --edge: #4a4a45;
  }}
}}
:root[data-theme="dark"] {{
  --bg: #171716; --panel: #22221f; --ink: #ecece6; --muted: #9c9c94; --line: #3a3a36;
  --P: #6cbf8b; --L: #78a6e6; --D: #e08a7a; --R: #b493d8; --A: #d6b85a; --anc: #f0b84a; --desc: #78a6e6; --edge: #4a4a45;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: var(--bg); color: var(--ink);
  font: 15px/1.55 -apple-system, "PingFang TC", "Noto Sans TC", sans-serif; }}
header {{ padding: 16px 20px 8px; }}
h1 {{ font-size: 20px; margin: 0 0 4px; }}
h2 {{ font-size: 16px; margin: 0 0 8px; }}
.muted, .hint {{ color: var(--muted); }}
.hint {{ font-size: 13px; margin: 4px 0; }}
.legend {{ display: flex; gap: 14px; flex-wrap: wrap; font-size: 13px; color: var(--muted); margin-top: 6px; }}
.legend span::before {{ content: ""; display: inline-block; width: 10px; height: 10px; border-radius: 3px;
  margin-right: 5px; vertical-align: -1px; background: var(--c); }}
.layout {{ display: grid; grid-template-columns: minmax(0, 1fr) 360px; gap: 16px; padding: 0 20px 20px; }}
@media (max-width: 980px) {{ .layout {{ grid-template-columns: 1fr; padding: 0 16px 16px; }} }}
.card {{ background: var(--panel); border: 1px solid var(--line); border-radius: 10px; padding: 14px; }}
.graph {{ overflow: auto; padding: 4px; max-height: 78vh; position: relative; }}
.graph.fit svg {{ width: 100%; height: auto; }}
#fit {{ position: sticky; left: 4px; top: 4px; z-index: 1; font: inherit; font-size: 13px; padding: 3px 10px;
  border-radius: 6px; border: 1px solid var(--line); background: var(--panel); color: var(--ink); cursor: pointer; }}
svg {{ display: block; }}
.colhead {{ fill: var(--muted); font-size: 12px; }}
.edge {{ fill: none; stroke: var(--edge); stroke-width: 1.2; }}
.node rect {{ fill: var(--panel); stroke: var(--c); stroke-width: 1.6; }}
.node.LP {{ --c: var(--P); }} .node.LL {{ --c: var(--L); }} .node.LD {{ --c: var(--D); }} .node.LR {{ --c: var(--R); }} .node.LA {{ --c: var(--A); }}
.node.draft {{ opacity: 0.45; }}
.node.unused rect {{ stroke-dasharray: 4 3; }}
.node {{ cursor: pointer; }}
.node:focus {{ outline: none; }}
.nid {{ fill: var(--c); font-weight: 700; font-size: 13px; }}
.cnt {{ fill: var(--muted); font-size: 11px; }}
.nname {{ fill: var(--ink); font-size: 13px; }}
svg.sel .node, svg.sel .edge {{ opacity: .18; }}
svg.sel .node.on, svg.sel .edge.on {{ opacity: 1; }}
svg.sel .node.self rect {{ fill: var(--c); }}
svg.sel .node.self text {{ fill: var(--panel); }}
svg.sel .node.anc rect {{ stroke: var(--anc); stroke-width: 2.4; }}
svg.sel .node.desc rect {{ stroke: var(--desc); stroke-width: 2.4; stroke-dasharray: none; }}
svg.sel .edge.anc {{ stroke: var(--anc); stroke-width: 2; }}
svg.sel .edge.desc {{ stroke: var(--desc); stroke-width: 2; }}
.chip {{ font: inherit; font-size: 12px; font-weight: 700; padding: 1px 7px; border-radius: 99px;
  border: 1px solid var(--c); color: var(--c); background: transparent; cursor: pointer; margin: 1px 0; }}
.chip.LP {{ --c: var(--P); }} .chip.LL {{ --c: var(--L); }} .chip.LD {{ --c: var(--D); }} .chip.LR {{ --c: var(--R); }} .chip.LA {{ --c: var(--A); }}
#info h2 {{ margin-top: 0; }}
#info dt {{ font-size: 12px; color: var(--muted); margin-top: 10px; }}
#info dd {{ margin: 2px 0 0; }}
#info ul, .card ul, .card ol {{ margin: 4px 0; padding-left: 20px; }}
.side {{ display: flex; flex-direction: column; gap: 16px; }}
details {{ border-top: 1px solid var(--line); padding: 8px 0; }}
details:first-of-type {{ border-top: 0; }}
summary {{ cursor: pointer; font-weight: 600; }}
li {{ margin: 4px 0; }}
.bottom {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; padding: 0 20px 24px; }}
@media (max-width: 980px) {{ .bottom {{ grid-template-columns: 1fr; padding: 0 16px 16px; }} }}
</style></head><body>
<header>
<h1>微積分知識圖譜</h1>
<div class="muted">{summary}。由左到右是深度（最長先備鏈），點一個節點看它的先備鏈與用到它的題目。</div>
<div class="legend">
  <span style="--c: var(--P)">先備</span><span style="--c: var(--L)">極限</span><span style="--c: var(--D)">導數</span><span style="--c: var(--R)">微分法則</span><span style="--c: var(--A)">導數的應用</span>
  <span style="--c: var(--anc)">選取節點往下追的先備</span><span style="--c: var(--desc)">會受影響的後續節點</span>
  <span>虛線框＝還沒有目標題用到</span><span>淡色＝草稿（內容還沒補齊，App 不會用到）</span><span>「n 步・m 錯」＝被幾個解題步驟用到・幾條常見錯誤</span>
</div>
</header>
<div class="layout">
  <div class="card graph"><button id="fit">縮成全圖</button>{svg()}</div>
  <div class="side">
    <div class="card" id="info"><h2>點選節點</h2><p class="muted">選一個節點，這裡會顯示它的「能做到什麼」、常見錯誤，以及哪些題目的哪一步用到它。</p></div>
  </div>
</div>
<div class="bottom">
  <div class="card"><h2>顆粒度檢查</h2>
    <p class="hint">好的顆粒度：一道 1–2 分鐘的診斷題能單獨測出這個節點，答錯時只有一種補救教學。</p>
    {checks}</div>
  <div class="card"><h2>目標題拆解</h2>
    <p class="hint">每一步理想上只對到 1–2 個節點。點標籤可在圖上定位。</p>
    {problem_rows}</div>
</div>
<script>
const DATA = {json.dumps(data, ensure_ascii=False)};
const svg = document.querySelector("svg");
const esc = s => String(s).replace(/[&<>"]/g, c => ({{"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}})[c]);
const chip = i => `<button class="chip L${{i[0]}}" data-go="${{i}}">${{i}}</button>`;
function descendants(i, seen = new Set()) {{
  for (const c of DATA[i].dependents) if (!seen.has(c)) {{ seen.add(c); descendants(c, seen); }}
  return seen;
}}
function select(id) {{
  svg.querySelectorAll(".on,.self,.anc,.desc").forEach(el => el.classList.remove("on", "self", "anc", "desc"));
  if (!id) {{ svg.classList.remove("sel"); return; }}
  const d = DATA[id], anc = new Set(d.ancestors), desc = descendants(id);
  svg.classList.add("sel");
  svg.querySelectorAll(".node").forEach(g => {{
    const n = g.dataset.id;
    if (n === id) g.classList.add("on", "self");
    else if (anc.has(n)) g.classList.add("on", "anc");
    else if (desc.has(n)) g.classList.add("on", "desc");
  }});
  svg.querySelectorAll(".edge").forEach(p => {{
    const f = p.dataset.from, t = p.dataset.to;
    if ((anc.has(f) || f === id) && (anc.has(t) || t === id)) p.classList.add("on", "anc");
    else if ((desc.has(t)) && (desc.has(f) || f === id)) p.classList.add("on", "desc");
  }});
  const list = xs => xs.length ? xs.map(x => `<li>${{x}}</li>`).join("") : '<li class="muted">無</li>';
  document.getElementById("info").innerHTML = `
    <h2>${{chip(id)}} ${{esc(d.name)}}</h2>
    <dl>
      <dt>能做到</dt><dd>${{esc(d.can_do)}}</dd>
      <dt>出處</dt><dd>${{esc(d.source)}}</dd>
      <dt>直接先備</dt><dd>${{d.prereqs.map(chip).join(" ") || '<span class="muted">無（底層）</span>'}}</dd>
      <dt>全部先備（往下追 ${{d.ancestors.length}} 個）</dt><dd>${{d.ancestors.map(chip).join(" ") || '<span class="muted">無</span>'}}</dd>
      <dt>直接後續</dt><dd>${{d.dependents.map(chip).join(" ") || '<span class="muted">無</span>'}}</dd>
      <dt>常見錯誤（${{d.misconceptions.length}}）</dt><dd><ul>${{list(d.misconceptions.map(esc))}}</ul></dd>
      <dt>用到它的解題步驟（${{d.usage.length}}）</dt>
      <dd><ul>${{list(d.usage.map(([p, s]) => `<b>${{esc(p)}}</b>：${{esc(s)}}`))}}</ul></dd>
      <dt>被歸因到它的錯誤答案（${{d.gaps.length}}）</dt>
      <dd><ul>${{list(d.gaps.map(([p, pick, r, ev]) => `<b>${{esc(p)}}</b> 選 ${{esc(pick)}}：${{esc(r)}} <span class="muted">（${{esc(ev)}}）</span>`))}}</ul></dd>
    </dl>`;
}}
document.getElementById("fit").addEventListener("click", ev => {{
  const on = ev.target.parentElement.classList.toggle("fit");
  ev.target.textContent = on ? "原尺寸" : "縮成全圖";
}});
svg.addEventListener("click", ev => {{
  const g = ev.target.closest(".node");
  select(g ? g.dataset.id : null);
}});
svg.addEventListener("keydown", ev => {{
  const g = ev.target.closest(".node");
  if (g && (ev.key === "Enter" || ev.key === " ")) {{ ev.preventDefault(); select(g.dataset.id); }}
}});
document.addEventListener("click", ev => {{
  const b = ev.target.closest("[data-go]");
  if (!b) return;
  select(b.dataset.go);
  svg.querySelector(`.node[data-id="${{b.dataset.go}}"]`).scrollIntoView({{block: "center", inline: "center", behavior: "smooth"}});
}});
</script></body></html>
"""
out.write_text(page, encoding="utf-8")
print(f"wrote {out.relative_to(root) if out.is_relative_to(root) else out}")
print(f"granularity: {len(big_steps)} big steps, {len(nested_tags)} nested tags, "
      f"{len(redundant)} redundant edges, {len(unused)} unused nodes")

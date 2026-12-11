"""The ability map of a target problem: every node it needs, and the order to learn them."""

COLORS = {
    "ok": "#c8e6c9",        # checked, known
    "implied": "#e8f5e9",   # not asked, but a node built on it was known
    "gap": "#ef9a9a",       # root gap: the thing to learn
    "affected": "#ffe0b2",  # failed, but explained by a root gap below it
    "learned": "#bbdefb",   # taught in this session
    None: "#eeeeee",        # not checked
}
MAP_LIMIT = 25    # maps with more nodes than this collapse their deep prerequisites
SHOWN_DEPTH = 2   # …keeping the problem's skills and this many prerequisite levels below them
CHECKED = {"ok", "gap", "affected", "learned"}  # states that keep a deep node on the map
LEGEND = [("ok", "會"), ("implied", "推定會"), ("gap", "根源：要學"), ("affected", "受影響：學完再確認"),
          ("learned", "剛學會"), (None, "未檢查")]


def required_nodes(bank, target):
    """Skills used by the problem's steps plus all their prerequisites."""
    skills = {s for step in target["steps"] for s in step["skills"]}
    nodes = set(skills)
    for s in skills:
        nodes |= bank.ancestors(s)
    return nodes, skills


def visible_nodes(bank, target, states, limit=MAP_LIMIT):
    """Split a big map into (shown, hidden). Shown: the skills, SHOWN_DEPTH levels of
    prerequisites below them, and every node that was checked or taught, with the nodes
    between it and the problem so its edges still connect. Small maps show everything."""
    nodes, skills = required_nodes(bank, target)
    if len(nodes) <= limit:
        return nodes, set()
    dist, frontier = {s: 0 for s in skills}, list(skills)
    while frontier:
        n = frontier.pop(0)
        for p in bank.nodes[n]["prereqs"]:
            if p not in dist:
                dist[p] = dist[n] + 1
                frontier.append(p)
    shown = {n for n in nodes if dist[n] <= SHOWN_DEPTH}
    for e in {n for n in nodes if states.get(n) in CHECKED} - shown:
        shown |= {m for m in nodes if m == e or e in bank.ancestors(m)}
    return shown, nodes - shown


def learning_order(bank, nodes):
    """Foundations first: a node never comes before one of its prerequisites."""
    nodes = list(nodes)
    return sorted(nodes, key=lambda n: (len(bank.ancestors(n) & set(nodes)), n))


def node_states(session, nodes, learned=()):
    """Map each node to a COLORS key from a diagnosis session (session may be None)."""
    states = {}
    roots = {g.node for g in session.result().gaps} if session is not None else set()
    for n in nodes:
        if n in learned:
            states[n] = "learned"
        elif session is None:
            states[n] = None
        elif session.status.get(n) == "ok":
            states[n] = "ok"
        elif session.status.get(n) == "gap":
            states[n] = "gap" if n in roots else "affected"
        elif n in session.implied_ok:
            states[n] = "implied"
        else:
            states[n] = None
    return states


def unchecked_skills(bank, target, states):
    """Direct skills of the problem that the check ran out of questions for, foundations first."""
    _, skills = required_nodes(bank, target)
    return learning_order(bank, [n for n in skills if states.get(n) is None])


def to_dot(bank, target, states):
    """Graphviz DOT source: foundations at the bottom, the problem at the top."""
    _, skills = required_nodes(bank, target)
    nodes, hidden = visible_nodes(bank, target, states)
    lines = ['digraph G {', 'rankdir=BT;', 'bgcolor="transparent";',
             'node [shape=box, style="rounded,filled", fontname="PingFang TC", fontsize=11];',
             'edge [color="#9e9e9e", arrowsize=0.6];',
             f'TARGET [label="這一題\\n{target["id"]}", shape=doubleoctagon, fillcolor="#fff9c4"];']
    for n in sorted(nodes):
        name = bank.node_name(n).replace('"', "'")
        width = 2.5 if states.get(n) == "gap" else 1
        lines.append(f'"{n}" [label="{name}\\n({n})", fillcolor="{COLORS[states.get(n)]}", penwidth={width}];')
    for n in sorted(nodes):
        for p in bank.nodes[n]["prereqs"]:
            if p in nodes:
                lines.append(f'"{p}" -> "{n}";')
    for s in sorted(skills):
        lines.append(f'"{s}" -> TARGET;')
    if hidden:
        lines.append(f'HIDDEN [label="還有 {len(hidden)} 項基礎能力\\n（已收合）", style="rounded,filled,dashed", '
                     f'fillcolor="{COLORS[None]}"];')
        for n in sorted(nodes):
            if set(bank.nodes[n]["prereqs"]) & hidden:
                lines.append(f'HIDDEN -> "{n}" [style=dashed];')
    lines.append("}")
    return "\n".join(lines)

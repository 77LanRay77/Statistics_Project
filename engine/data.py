"""Load the knowledge graph, target problems, probe items, lessons and why items from data/*.yaml."""
from dataclasses import dataclass, field
from pathlib import Path

import yaml

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


@dataclass
class Bank:
    nodes: dict          # node id -> node dict
    targets: dict        # problem id -> problem dict
    probes: dict         # item id -> item dict
    probes_by_node: dict = field(default_factory=dict)  # node id -> {"概念": [...], "應用": [...]}
    lessons: dict = field(default_factory=dict)         # node id -> lesson dict
    why: dict = field(default_factory=dict)             # node id -> [「為什麼這樣做」 items]

    def node_name(self, node_id):
        return self.nodes[node_id]["name"]

    def ancestors(self, node_id):
        """All direct and indirect prerequisites of a node."""
        seen, stack = set(), list(self.nodes[node_id]["prereqs"])
        while stack:
            n = stack.pop()
            if n not in seen:
                seen.add(n)
                stack.extend(self.nodes[n]["prereqs"])
        return seen


def load_bank(data_dir=DATA_DIR, include_drafts=False):
    """Draft nodes (`draft: true`: content not written yet) are left out unless asked for."""
    def read(name, key):
        return yaml.safe_load((Path(data_dir) / name).read_text(encoding="utf-8"))[key]

    nodes = {n["id"]: n for n in read("knowledge_graph.yaml", "nodes")
             if include_drafts or not n.get("draft")}
    targets = {p["id"]: p for p in read("target_problems.yaml", "problems")}
    probes = {i["id"]: i for i in read("probe_items.yaml", "items")}
    by_node = {}
    for item in probes.values():
        by_node.setdefault(item["node"], {"概念": [], "應用": []})[item["kind"]].append(item)
    lessons_path = Path(data_dir) / "lessons.yaml"
    lessons = ({l["node"]: l for l in read("lessons.yaml", "lessons")} if lessons_path.exists() else {})
    why = {}
    if (Path(data_dir) / "why_items.yaml").exists():
        for item in read("why_items.yaml", "items"):
            why.setdefault(item["node"], []).append(item)
    return Bank(nodes, targets, probes, by_node, lessons, why)

"""The ability map: collapsing deep prerequisites on big maps, and draft nodes."""
import shutil

import pytest

from engine import load_bank
from engine.data import DATA_DIR
from engine.learning_map import MAP_LIMIT, SHOWN_DEPTH, required_nodes, to_dot, unchecked_skills, visible_nodes


@pytest.fixture(scope="module")
def bank():
    return load_bank()


@pytest.fixture(scope="module")
def full():
    """Every node, drafts included (none since batch 9): A07's map is big enough to collapse."""
    return load_bank(include_drafts=True)


def one_step(*skills):
    return {"id": "測試題", "steps": [{"do": "測試", "skills": list(skills)}]}


def test_drafts_are_left_out_of_the_app(bank, full):
    drafts = {n for n, node in full.nodes.items() if node.get("draft")}
    assert not drafts & bank.nodes.keys()
    for node in bank.nodes.values():  # a published node never builds on a draft
        assert not set(node["prereqs"]) & drafts, node["id"]


def test_a_draft_node_is_loaded_only_when_asked_for(tmp_path):
    """Since batch 9 the graph has no drafts: add one to a copy of the data."""
    for f in DATA_DIR.glob("*.yaml"):
        shutil.copy(f, tmp_path / f.name)
    graph = tmp_path / "knowledge_graph.yaml"
    graph.write_text(graph.read_text(encoding="utf-8") + """
  - id: A99
    name: 測試用草稿
    can_do: 測試
    source: 測試
    prereqs: [A07]
    misconceptions: []
    draft: true
""", encoding="utf-8")
    assert "A99" not in load_bank(tmp_path).nodes
    assert "A99" in load_bank(tmp_path, include_drafts=True).nodes


def test_small_maps_show_everything(bank):
    for target in bank.targets.values():
        nodes, _ = required_nodes(bank, target)
        if len(nodes) <= MAP_LIMIT:
            assert visible_nodes(bank, target, {}) == (nodes, set())
            assert "HIDDEN" not in to_dot(bank, target, {})


def test_big_map_keeps_skills_and_two_levels(full):
    target = one_step("A07")
    nodes, _ = required_nodes(full, target)
    assert len(nodes) > MAP_LIMIT
    shown, hidden = visible_nodes(full, target, {})
    assert hidden and shown | hidden == nodes and not shown & hidden
    assert "A07" in shown and set(full.nodes["A07"]["prereqs"]) <= shown
    assert len(shown) < len(nodes)
    dot = to_dot(full, target, {})
    assert f"還有 {len(hidden)} 項基礎能力" in dot
    for n in hidden:
        assert f'"{n}" [' not in dot
    # every shown node with a collapsed prerequisite hangs from the collapsed box
    for n in shown:
        if set(full.nodes[n]["prereqs"]) & hidden:
            assert f'HIDDEN -> "{n}"' in dot


def test_checked_deep_node_is_expanded_with_its_path(full):
    target = one_step("A07")
    _, hidden = visible_nodes(full, target, {})
    deep = next(n for n in sorted(hidden) if not full.nodes[n]["prereqs"])  # a foundation
    shown, hidden2 = visible_nodes(full, target, {deep: "gap"})
    assert deep in shown
    # the nodes between it and the problem are shown too, so its edges reach the problem
    assert all(m in shown for m in required_nodes(full, target)[0] if deep in full.ancestors(m))
    assert len(hidden2) < len(hidden)


def test_shown_depth_is_measured_from_the_skills(full):
    target = one_step("A07")
    shown, _ = visible_nodes(full, target, {})
    level = {"A07"}
    for _ in range(SHOWN_DEPTH):
        level = {p for n in level for p in full.nodes[n]["prereqs"]}
        assert level <= shown


def test_unchecked_skills_are_the_direct_ones_without_a_state(bank):
    target = bank.targets["NTU-112-M1-0104-7cd"]
    nodes, skills = required_nodes(bank, target)
    assert set(unchecked_skills(bank, target, dict.fromkeys(nodes))) == skills
    assert unchecked_skills(bank, target, dict.fromkeys(nodes, "ok")) == []
    states = dict.fromkeys(nodes, "ok") | {"A04": None, "A07": None, "L01": None}
    assert unchecked_skills(bank, target, states) == ["A04", "A07"]     # L01 is no direct skill

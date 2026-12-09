"""Turn a diagnosis Result into the sentence the student sees."""

KIND_TEXT = {
    "C": "觀念還沒建立",
    "B": "觀念懂，但還不會應用",
    "?": "還需要再確認是觀念或應用的問題",
}


def explain_result(bank, result):
    """Return (headline, detail lines) in Traditional Chinese."""
    if not result.gaps:
        if result.unfinished:
            names = "、".join(bank.node_name(n) for n in result.unfinished)
            return ("題數用完了，還沒找到缺口", [f"還沒檢查到的部分：{names}。可以再診斷一次。"])
        return ("先備知識都沒問題",
                ["你在這些先備知識上都答對了，卡住的原因可能是步驟之間的串接，建議直接看這題的完整解法。"])

    main = result.gaps[0]
    node = bank.nodes[main.node]
    headline = f"你這題卡住，是因為「{node['name']}」還不熟"
    lines = [f"類型：{KIND_TEXT[main.kind]}。", f"這個單元要能做到：{node['can_do']}。",
             f"對應教材：{node['source']}。"]
    if len(main.path) > 1:
        chain = " → ".join(bank.node_name(n) for n in main.path)
        lines.append(f"追查路徑：{chain}。表面上卡在「{bank.node_name(main.path[0])}」，"
                     f"根源在「{node['name']}」。")
    for other in result.gaps[1:]:
        lines.append(f"另外「{bank.node_name(other.node)}」也需要加強（{KIND_TEXT[other.kind]}）。")
    return headline, lines

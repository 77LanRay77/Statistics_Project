"""使用統計：哪些題目最多人問、哪些能力最多人卡住，可依學校科系篩選並下載給教學單位。"""
import altair as alt
import streamlit as st

from engine import load_bank
from engine import usage_stats as us
from engine.usage_log import DEFAULT_DB, db_path

SIMULATED_DB = DEFAULT_DB.with_name("simulated.sqlite3")
BAR = "#257de0"
STAGE_NAMES = {"map": "看能力地圖", "check": "開始檢查", "plan": "完成檢查", "learn": "開始學習",
               "solve": "回到原題"}

st.set_page_config(page_title="使用統計", page_icon="📊", layout="wide")


@st.cache_resource
def bank():
    return load_bank()


B = bank()


def pct(df, cols):
    """0–1 rates -> 0–100 for display."""
    df = df.copy()
    for c in cols:
        df[c] = df[c] * 100
    return df


def pct_cols(*names):
    return {n: st.column_config.NumberColumn(n, format="%.1f%%") for n in names}


st.title("📊 使用統計")
st.caption(f"根源缺口比率＝這個能力是根源缺口的次數 ÷ 題目用到這個能力、且完成檢查的次數。"
           f"信賴區間為 95%（Wilson），依下限排序，避免次數很少的能力排到前面；"
           f"學生少於 {us.MIN_GROUP} 人的科系不單獨顯示。")

sources = {"真實紀錄": db_path()}
if SIMULATED_DB.exists():
    sources["模擬資料（示範用）"] = SIMULATED_DB
top = st.columns([2, 2, 3])
source = top[0].radio("資料來源", list(sources), horizontal=True)
data_all = us.load(sources[source])
group_options = ["全部"] + us.groups(data_all)
group = top[1].selectbox("學校科系", group_options)
data = data_all if group == "全部" else us.subset(data_all, group)

if source != "真實紀錄":
    st.warning("這是 `scripts/seed_usage.py` 產生的**模擬資料**，用模擬學生跑出來的，不是真實學生的紀錄。")

ov = us.overview(data)
if ov["sessions"] == 0:
    st.info("還沒有紀錄。學生在首頁勾選「我同意匿名記錄這次的使用」後才會記錄；"
            "要先看示範，可執行 `.venv/bin/python scripts/seed_usage.py` 產生模擬資料。")
    st.stop()

m = st.columns(5)
m[0].metric("學生", ov["students"])
m[1].metric("使用次數", ov["sessions"])
m[2].metric("完成檢查", ov["diagnosed"])
m[3].metric("走完全程", ov["finished"])
m[4].metric(f"科系（≥{us.MIN_GROUP} 人）", ov["groups"] if group == "全部" else group)

tab_nodes, tab_problems, tab_groups, tab_learn, tab_items = st.tabs(
    ["最多人卡住的能力", "最多人問的題目", "科系比較", "學習成效", "診斷題品質"])

# ── 能力 ────────────────────────────────────────────────────────────
with tab_nodes:
    rates = us.node_gap_rates(data, B)
    min_exposed = st.slider("至少要有幾次用到這個能力才列出", 1, 30, us.MIN_GROUP)
    shown = rates[(rates.exposed >= min_exposed) & (rates.root > 0)].head(20)
    if shown.empty:
        st.info("目前沒有符合條件的能力。")
    else:
        chart_df = pct(shown, ["rate", "ci_low", "ci_high"])
        chart_df["label"] = chart_df.name + "（" + chart_df.node + "）"
        # dot = rate, whisker = 95% CI; rows sorted by the CI's lower bound, so dots need not descend
        y = alt.Y("label:N", sort=list(chart_df.label), title=None,
                  axis=alt.Axis(labelLimit=320, grid=False))
        tooltip = [alt.Tooltip("label:N", title="能力"),
                   alt.Tooltip("rate:Q", title="根源缺口比率 %", format=".1f"),
                   alt.Tooltip("ci_low:Q", title="95% CI 下限", format=".1f"),
                   alt.Tooltip("ci_high:Q", title="95% CI 上限", format=".1f"),
                   alt.Tooltip("root:Q", title="根源次數"), alt.Tooltip("exposed:Q", title="用到次數")]
        base = alt.Chart(chart_df).encode(y=y, tooltip=tooltip)
        x = alt.X("ci_low:Q", title="根源缺口比率（%，橫線為 95% 信賴區間）",
                  scale=alt.Scale(domain=[0, 100]), axis=alt.Axis(tickCount=5, gridOpacity=0.4))
        ci = base.mark_rule(color=BAR, strokeWidth=2, opacity=0.5).encode(x=x, x2="ci_high:Q")
        dots = base.mark_point(color=BAR, filled=True, size=90, opacity=1).encode(x="rate:Q")
        st.altair_chart((ci + dots).properties(height=26 * len(chart_df) + 50), use_container_width=True)
    st.dataframe(
        pct(rates, ["rate", "ci_low", "ci_high", "any_rate"]).rename(columns={
            "node": "節點", "name": "能力", "exposed": "用到次數", "root": "根源次數",
            "rate": "根源缺口比率", "ci_low": "CI 下限", "ci_high": "CI 上限", "any_gap": "不會（含受影響）",
            "any_rate": "不會比率", "type_B": "B 懂概念不會用", "type_C": "C 概念不懂"}),
        column_config=pct_cols("根源缺口比率", "CI 下限", "CI 上限", "不會比率"),
        hide_index=True, use_container_width=True)
    st.download_button("下載這張表（CSV）", rates.to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"根源缺口比率_{group}.csv", mime="text/csv")

# ── 題目 ────────────────────────────────────────────────────────────
with tab_problems:
    problems = us.popular_problems(data, B)
    st.dataframe(pct(problems, ["share"]).rename(columns={
        "problem": "題目", "section": "章節", "source": "來源", "sessions": "次數", "share": "佔全部"}),
        column_config=pct_cols("佔全部"), hide_index=True, use_container_width=True)
    st.caption("同一題被問很多次，代表那裡可能有共同的困難；要看卡在哪個能力，請看「最多人卡住的能力」。")

# ── 科系 ────────────────────────────────────────────────────────────
with tab_groups:
    comp = us.group_comparison(data_all, B)
    st.markdown(f"每個科系（≥{us.MIN_GROUP} 人）和其他所有人比較根源缺口比率：單尾 Fisher 精確檢定"
                "（次數太少，不適合 z 檢定；只問「是否比較高」），"
                "所有比較一起用 Benjamini–Hochberg 校正。q < 0.05 標「明顯偏高」；"
                "只有未校正的 p < 0.05 標「值得留意」，資料再多一些才能確定。")
    if comp.empty:
        st.info(f"還沒有人數達 {us.MIN_GROUP} 人的科系。")
    else:
        if group != "全部":
            comp = comp[comp.group == group]
        order = {"明顯偏高": 0, "值得留意": 1, "": 2}
        comp = comp.assign(_o=comp.signal.map(order)).sort_values(["_o", "group", "ci_low"],
                                                                 ascending=[True, True, False])
        view = pct(comp, ["rate", "ci_low", "ci_high", "rest_rate"])[
            ["group", "signal", "node", "name", "rate", "rest_rate", "root", "exposed", "ci_low",
             "ci_high", "p", "q"]]
        st.dataframe(view.rename(columns={
            "group": "學校科系", "signal": "判讀", "node": "節點", "name": "能力", "rate": "本系比率",
            "rest_rate": "其他人比率", "root": "根源次數", "exposed": "用到次數", "ci_low": "CI 下限",
            "ci_high": "CI 上限", "p": "p 值", "q": "q 值（BH）"}),
            column_config={**pct_cols("本系比率", "CI 下限", "CI 上限", "其他人比率"),
                           "p 值": st.column_config.NumberColumn(format="%.4f"),
                           "q 值（BH）": st.column_config.NumberColumn(format="%.4f")},
            hide_index=True, use_container_width=True)
        comp = comp.drop(columns="_o")
        st.download_button("下載科系比較（CSV）", comp.to_csv(index=False).encode("utf-8-sig"),
                           file_name=f"科系比較_{group}.csv", mime="text/csv")

# ── 學習 ────────────────────────────────────────────────────────────
with tab_learn:
    funnel = ov["funnel"]
    st.markdown("**每個階段還有多少人**")
    st.dataframe([{"階段": STAGE_NAMES[s], "人次": n, "佔開始": f"{n / funnel[0][1]:.0%}"}
                  for s, n in funnel], hide_index=True)
    st.caption(f"完成檢查的 {ov['diagnosed']} 人次中，{ov['with_gaps']} 人次有找到不會的能力（才會進入學習）。")
    outcomes = us.learning_outcomes(data, B)
    st.markdown("**教過的能力，學會的比率**（學會＝第三層練習最近 5 題答對 4 題以上，且「為什麼這樣做」答對；"
                "需要多練習＝兩輪都沒過關，或學生選擇先跳過；依信賴區間上限排序，最確定學不好的在最前面）")
    st.dataframe(pct(outcomes, ["rate", "ci_low", "ci_high"]).rename(columns={
        "node": "節點", "name": "能力", "taught": "教過", "learned": "學會", "skipped": "學完根源後已會",
        "needs_practice": "需要多練習", "rate": "學會率", "ci_low": "CI 下限", "ci_high": "CI 上限"}),
        column_config=pct_cols("學會率", "CI 下限", "CI 上限"), hide_index=True, use_container_width=True)

    mastery = us.mastery_summary(data, B)
    st.markdown("**第一輪練習的結果**（A＝學會；B＝觀念懂、還不會應用 → 要多一些應用題；"
                "C＝觀念題答錯 → 講解可能要改寫。C 比率最高的排在最前面）")
    st.dataframe(pct(mastery, ["share_A", "share_B", "share_C", "tier3_rate", "mastered_rate"]).rename(columns={
        "node": "節點", "name": "能力", "first_rounds": "第一輪次數", "share_A": "A 比率", "share_B": "B 比率",
        "share_C": "C 比率", "tier3_rate": "第三層答對率", "mastered": "最後學會", "taught": "教過",
        "mastered_rate": "最後學會率"}).drop(columns=["A", "B", "C"]),
        column_config=pct_cols("A 比率", "B 比率", "C 比率", "第三層答對率", "最後學會率"),
        hide_index=True, use_container_width=True)

# ── 診斷題 ──────────────────────────────────────────────────────────
with tab_items:
    items = us.item_analysis(data, B)
    st.markdown(f"檢查階段每一題的答對率（古典測驗理論的難度 p 值）。作答 ≥ {us.MIN_GROUP} 次且答對率 "
                "> 90% 或 < 20% 的應用題會標出來，可能需要改寫。概念題只在找到缺口後才問，答對率本來就會偏低，"
                "不能當成難度，所以不標記。")
    st.dataframe(pct(items, ["rate", "ci_low", "ci_high"]).rename(columns={
        "item_id": "題號", "node": "節點", "kind": "類型", "n": "作答次數", "correct": "答對",
        "rate": "答對率", "ci_low": "CI 下限", "ci_high": "CI 上限", "flag": "標記"}),
        column_config=pct_cols("答對率", "CI 下限", "CI 上限"), hide_index=True, use_container_width=True)

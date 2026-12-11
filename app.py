"""微積分學習地圖（MVP）。執行：.venv/bin/streamlit run app.py

流程：選題 → 能力地圖 → 在地圖上檢查 → 學習路徑 → 逐課教學與三層練習 → 回到原題
"""
import uuid

import streamlit as st

from engine import llm, load_bank, session_for
from engine.choices import DONT_KNOW, DONT_KNOW_LABEL
from engine.learning import (DECISION_TEXT, MASTERY_NEED, MASTERY_WINDOW, LearningSession,
                             tier_label)
from engine.learning_map import (LEGEND, COLORS, learning_order, node_states, required_nodes, to_dot,
                                 unchecked_skills, visible_nodes)
from engine.render import to_markdown
from engine.usage_log import UsageLog, group_code, load_schools

CHECK_QUESTIONS = 10  # whole-problem diagnosis budget (98% on simulated students)
MAX_IMAGE_MB = 10     # photo / screenshot of a problem, sent to Gemini inline

st.set_page_config(page_title="微積分學習地圖", page_icon="🧭", layout="wide")


@st.cache_resource
def bank():
    return load_bank()


@st.cache_resource
def schools():
    return load_schools()


B = bank()
state = st.session_state
state.setdefault("stage", "pick")
state.setdefault("student_token", uuid.uuid4().hex)  # anonymous: one per app visit


# survive "換一題": school and department, and what was mastered during this visit (學習紀錄)
KEEP_ON_RESET = ("school", "department", "student_token", "mastered", "practice_later")
state.setdefault("mastered", {})        # node -> problem id it was mastered on, in order
state.setdefault("practice_later", {})  # node -> problem id, not mastered yet


def go(stage):
    state.stage = stage
    state.pop("feedback", None)
    log().stage(stage)


def reset():
    for key in list(state.keys()):
        if key not in KEEP_ON_RESET:
            del state[key]
    state.stage = "pick"


class _NoLog:
    """Stands in for UsageLog before a problem has started (nothing to record yet)."""
    def __getattr__(self, name):
        return lambda *args, **kwargs: None


def log():
    return state.get("usage_log") or _NoLog()


def start_log(target, source, text=None):
    """Open the anonymous usage record for this problem."""
    state.usage_log = UsageLog()
    state.usage_log.start(B, target, group_code(state.get("school"), state.get("department")),
                          source, text, required_nodes(B, target), student_token=state.student_token)


def group_missing():
    """School or department not picked yet: no problem can start."""
    return not group_code(state.get("school"), state.get("department"))


def group_box():
    """School and department, required before a problem starts; every use is recorded anonymously."""
    with st.container(border=True):
        st.markdown("##### :material/school: 你的學校與科系")
        st.caption("使用時會匿名記錄你選的題目、檢查結果與學習結果，以及學校與科系，用來統計「哪些能力最多人卡住」，"
                   "回饋給老師安排補強教學。不記錄姓名、學號或任何個人資料；人數少於 5 人的科系不會單獨顯示。")
        # Streamlit drops a widget's key when the widget is not drawn (other stages), so the
        # choice lives in plain keys and seeds the widgets each time this page is shown
        for widget, saved in (("_school", "school"), ("_department", "department")):
            if widget not in state:
                state[widget] = state.get(saved)
        school_list, department_list = schools()
        left, right = st.columns(2)
        left.selectbox("學校（必填）", school_list, key="_school", placeholder="選擇學校")
        right.selectbox("科系（必填）", department_list, key="_department", placeholder="選擇科系",
                        disabled=not state._school)
        state.school, state.department = state._school, state._department
        if group_missing():
            st.info("請先選擇學校與科系，才能開始。", icon=":material/info:")


def unchecked_note(nodes):
    """Say which direct skills the check had no questions left for, so that silence is not
    read as "you know these"."""
    if nodes:
        st.info(f"題數用完，這題直接用到的能力還有 {len(nodes)} 項沒檢查到："
                f"{'、'.join(f'「{B.node_name(n)}」' for n in nodes)}。看解法時如果卡在用到它們的步驟，就從那裡補起。")


def md(text, prefix=""):
    """Render data text: convert the content to Markdown math first, then add the prefix."""
    st.markdown(prefix + to_markdown(text))


def show_choices(choices):
    for key, text in choices.items():
        st.markdown(f"**({key})** {to_markdown(text)}")


def show_map(target, states):
    st.graphviz_chart(to_dot(B, target, states), use_container_width=True)
    _, hidden = visible_nodes(B, target, states)
    if hidden:
        with st.expander(f"收合的 {len(hidden)} 項基礎能力"):
            st.markdown("、".join(B.node_name(n) for n in learning_order(B, hidden)))
            st.caption("能力太多時，地圖只畫題目直接用到的能力和往下兩層；檢查或學到更底層的能力時會自動展開。")
    st.caption("　".join(f"<span style='background:{COLORS[k]};color:#212121;padding:1px 6px;"
                        f"border-radius:4px;white-space:nowrap;display:inline-block'>{label}</span>"
                        for k, label in LEGEND), unsafe_allow_html=True)


def ask(item, key):
    """Render a probe question; return the chosen key once submitted, else None."""
    md(item["statement"], "#### ")
    show_choices(item["choices"])  # rendered once, with math; the radio only carries the letters
    pick = st.radio("選擇答案", [*item["choices"], DONT_KNOW], index=None, horizontal=True,
                    format_func=lambda k: DONT_KNOW_LABEL if k == DONT_KNOW else k,
                    key=f"{key}_{item['id']}")
    st.caption("不確定就選「不知道」：猜對的話，系統會以為你已經會，跳過你需要補的內容。")
    if st.button("送出", type="primary", disabled=pick is None, key=f"{key}_submit_{item['id']}"):
        return pick
    return None


def answer_text(item, pick):
    """Feedback after an answer: right, wrong, or 不知道."""
    if pick == item["answer"]:
        return "答對了！"
    return ("沒關係，" if pick == DONT_KNOW else "") + f"正確答案是 ({item['answer']})。"


def feedback():
    if state.get("feedback"):
        ok, text = state.feedback
        (st.success if ok else st.warning)(to_markdown(text))


def current_target():
    """The problem being worked on: a bank problem, or one the AI split from pasted text."""
    return state.get("custom_target") or B.targets[state.target_id]


@st.cache_resource
def ai_client():
    # On Streamlit Community Cloud the service-account key is in the app's secrets;
    # on a laptop there is no secrets file and the gcloud login is used.
    try:
        key = st.secrets.get("gcp_service_account")
    except Exception:  # noqa: BLE001 - no secrets.toml
        key = None
    return llm.make_client(key)


@st.cache_data(show_spinner=False, max_entries=50)
def analyze(text, image=None, mime_type=None):
    """Split pasted text and/or an image with the AI. Returns (target, "") or (None, the reason
    it can't be split: out of scope, or an unreadable image)."""
    data, _ = llm.split_problem(text, B, ai_client(), image=image, mime_type=mime_type)
    if not data.get("in_scope", True):
        return None, data.get("scope_note", "")
    return llm.to_target(data, *llm.verify(data)), ""


def start_pasted(target, text):
    state.custom_target = target
    state.target_id = None
    start_log(target, "pasted", text)
    go("map")


def show_image(data, mime_type):
    if mime_type in ("image/heic", "image/heif"):  # browsers other than Safari can't show HEIC
        st.caption("（HEIC 圖片無法預覽）")
    else:
        st.image(data, width=320)


def edit_read_problem():
    """讀錯了: put what the AI read into the input box for the student to fix (the image is
    not kept: the box clears its files once sent)."""
    state.paste_input = llm.problem_text(state.pending_target)
    state.reedit = True
    for key in ("pending_target", "pending_image"):
        state.pop(key, None)


def confirm_read_problem():
    """After an image is split: show what the AI read next to the image before starting, since
    a misread formula would send the whole diagnosis the wrong way."""
    target = state.pending_target
    st.subheader("AI 從圖片讀到的題目")
    st.caption("請對照圖片確認題目和選項都正確；讀錯的話按「讀錯了，我來修改」，改好文字再送出一次。")
    left, right = st.columns([2, 3])
    with left:
        show_image(*state.pending_image)
    with right:
        md(target["statement"])
        if target.get("choices"):
            show_choices(target["choices"])
    if st.button("題目正確，繼續", type="primary"):
        for key in ("pending_target", "pending_image"):
            state.pop(key, None)
        start_pasted(target, llm.problem_text(target))
        st.rerun()
    st.button("讀錯了，我來修改", on_click=edit_read_problem)


def scope_text():
    """The published scope by chapter, from the graph: chapter 2, plus chapter 3 (derivative
    rules, R nodes) and chapter 4 (applications, A nodes) once any of their nodes is published.
    The AI prompt lists every node; this caption only needs the outline."""
    layers = {i[0] for i in B.nodes}
    parts = ["極限與導數（Stewart 第 2 章）"]
    parts += [name for layer, name in (("R", "微分法則（第 3 章）"), ("A", "導數的應用（第 4 章）"))
              if layer in layers]
    return "、".join(parts) + "，以及它們的先備；積分還不能處理"


def paste_tab():
    st.caption(f"目前範圍：{scope_text()}。可以打字或貼上 LaTeX，也可以像跟 AI 聊天一樣"
               "直接貼上（⌘V／Ctrl+V）或拖曳題目的截圖、照片；按 Enter 送出，Shift+Enter 換行。"
               "圖中有好幾題的話，一起打上要拆第幾題。")
    sent = st.chat_input("貼上題目或截圖，按 Enter 送出", key="paste_input", accept_file=True,
                         file_type=list(llm.IMAGE_TYPES), max_upload_size=MAX_IMAGE_MB,
                         disabled=group_missing())
    if sent:
        split_pasted(sent.text or "", sent.files[0] if sent.files else None)


def split_pasted(text, image):
    """Send what was pasted (text, an image, or both) to the AI; an image goes to the confirm
    step first, text straight to the map."""
    text = text.strip()
    mime = llm.image_mime(image.name, image.type) if image else None
    if image and not mime:
        st.error("不支援這種圖片格式，請改用 PNG 或 JPG。")
        return
    if image:
        show_image(image.getvalue(), mime)
    if text:
        st.text(text)  # the box empties on send; show what is being split (plain: raw LaTeX)
    with st.spinner("AI 正在拆解題目，大約 10–30 秒…"):
        try:
            target, note = analyze(text, image.getvalue() if image else None, mime)
        except llm.SplitError as e:
            st.error(f"AI 的回答格式有問題，請再送出一次。（{e}）")
            return
        except Exception as e:  # noqa: BLE001 - network, credentials, quota
            if llm.is_timeout(e):
                st.error(f"AI 超過 {llm.REQUEST_TIMEOUT_S} 秒沒有回應，可能是服務暫時忙碌，請再送出一次。")
            else:
                st.error("連不上 AI 服務。請確認網路正常，並已執行 gcloud auth application-default login。")
            st.caption(f"{type(e).__name__}: {e}")
            return
    if target and image:
        state.pending_target, state.pending_image = target, (image.getvalue(), mime)
        st.rerun()
    elif target:
        start_pasted(target, text)
        st.rerun()
    elif image:
        st.warning(f"沒辦法拆解這題：{note}")
    else:
        st.warning(f"這題超出目前的範圍：{note}")


def ai_note(target):
    """Tell the student how far to trust an AI-split problem."""
    ai = target.get("ai")
    if not ai:
        return
    if ai.get("scope_note"):
        st.info(f"部分內容超出目前範圍：{ai['scope_note']}　地圖只涵蓋範圍內的能力。")
    if ai["check"] == "verified":
        st.success("這題由 AI 拆解，答案已用 SymPy 驗算。")
    elif ai["check"] == "mismatch":
        st.warning(f"這題由 AI 拆解，但 AI 給的驗算值和 SymPy 算出來的不一致（AI：`{ai.get('expect', '')}`，"
                   f"SymPy：`{ai['computed']}`），解法可能有錯。")
    elif ai["check"] == "none":
        st.info("這題由 AI 拆解，屬於無法自動驗算的題型（證明、觀念），解法可能有錯。")
    else:
        st.info("這題由 AI 拆解，答案沒能用 SymPy 驗算，解法可能有錯。")


def step_skills(step):
    """The skills a solution step uses, out-of-scope ones (AI-split problems) marked."""
    names = [B.node_name(s) for s in step["skills"]]
    if step.get("outside"):
        names.append(f"{step['outside']}（超出目前範圍）")
    return "、".join(names)


def learned_nodes():
    learning = state.get("learning")
    done = set(learning.learned + learning.skipped) if learning else set()
    return done | set(state.mastered)


def remember_learning(learning, problem_id):
    """Carry this problem's results into the visit's learning record."""
    for n in learning.learned:
        state.mastered.setdefault(n, problem_id)
        state.practice_later.pop(n, None)
    for n in learning.needs_practice:
        if n not in state.mastered:
            state.practice_later.setdefault(n, problem_id)


def learning_record():
    """Sidebar: what this visit has mastered and what still needs practice."""
    with st.sidebar:
        st.markdown("### 📒 這次的學習紀錄")
        if not state.mastered and not state.practice_later:
            st.caption("學完一個能力（第三層練習過關、觀念題答對）後，會記在這裡。換題目時，"
                       "已學會的能力不會再檢查一次。")
            return
        if state.mastered:
            st.markdown("**已學會**")
            for n in state.mastered:
                st.markdown(f"- {B.node_name(n)}")
        if state.practice_later:
            st.markdown("**還要多練習**")
            for n in state.practice_later:
                st.markdown(f"- {B.node_name(n)}")
        st.caption("只存在這次開啟的頁面中，關掉就會清除。")


st.title("🧭 微積分學習地圖")

# ── 1. 給題目 ──────────────────────────────────────────────────────
if state.stage == "pick" and state.get("pending_target"):
    confirm_read_problem()
elif state.stage == "pick":
    group_box()
    # back from 讀錯了: open on the paste tab, where the text is waiting to be fixed
    tab_bank, tab_own = st.tabs(["從題庫選題", "貼上自己的題目"],
                                default="貼上自己的題目" if state.get("reedit") else None)
    with tab_bank:
        target_id = st.selectbox(
            "選一題你不會的題目", list(B.targets), key="target_pick",
            format_func=lambda i: f"{B.targets[i]['source']['school']}｜{B.targets[i]['source']['exam']}"
                                  f"｜{B.targets[i]['source']['number']}（{B.targets[i]['section']}）")
        target = B.targets[target_id]
        md(target["statement"])
        if target.get("choices"):
            show_choices(target["choices"])
        if st.button("看看這題需要哪些能力", type="primary", disabled=group_missing()):
            state.target_id = target_id
            state.pop("custom_target", None)
            start_log(target, "bank")
            go("map")
            st.rerun()
    with tab_own:
        paste_tab()

# ── 2. 能力地圖 ────────────────────────────────────────────────────
elif state.stage == "map":
    target = current_target()
    nodes, skills = required_nodes(B, target)
    st.subheader("完成這題需要的能力")
    md(target["statement"])
    if target.get("choices"):
        show_choices(target["choices"])
    ai_note(target)
    left, right = st.columns([3, 2])
    with left:
        show_map(target, node_states(None, nodes, learned=set(state.mastered)))
    with right:
        st.markdown(f"這題用到 **{len(skills)}** 項直接能力，往下追溯共 **{len(nodes)}** 項。")
        st.markdown("**解題會經過這些步驟：**")
        for i, step in enumerate(target["steps"], 1):
            st.markdown(f"{i}. 需要：{step_skills(step)}")
        st.markdown("---")
        st.markdown(f"接下來用最多 {CHECK_QUESTIONS} 題小題目，找出你已經會的（綠色）和還不會的（紅色），"
                    "之後只教紅色的部分。")
        if st.button("開始檢查", type="primary"):
            state.check = session_for(B, target, max_questions=CHECK_QUESTIONS, known=set(state.mastered))
            go("check")
            st.rerun()
    st.button("換一題", on_click=reset)

# ── 3. 在地圖上檢查 ────────────────────────────────────────────────
elif state.stage == "check":
    target = current_target()
    session = state.check
    item = session.next_question()
    if item is None:
        go("plan")
        st.rerun()
    nodes, _ = required_nodes(B, target)
    left, right = st.columns([3, 2])
    with right:
        show_map(target, node_states(session, nodes, learned=set(state.mastered)))
    with left:
        n = len(session.records) + 1
        st.progress(min(n / CHECK_QUESTIONS, 1.0), text=f"檢查第 {n} 題（最多 {CHECK_QUESTIONS} 題）")
        st.caption(f"這題在檢查：{B.node_name(item['node'])}")
        feedback()
        pick = ask(item, "check")
        if pick:
            correct = pick == item["answer"]
            log().answer("check", item, pick)
            session.answer(pick)
            state.feedback = (correct, answer_text(item, pick))
            st.rerun()

# ── 4. 學習路徑 ────────────────────────────────────────────────────
elif state.stage == "plan":
    target = current_target()
    session = state.check
    result = session.result()
    if not state.get("logged_diagnosis"):
        log().diagnosis(session)
        state.logged_diagnosis = True
    nodes, _ = required_nodes(B, target)
    gaps = [n for n, s in session.status.items() if s == "gap"]
    roots = [g.node for g in result.gaps]
    states = node_states(session, nodes, learned=set(state.mastered))
    unchecked = unchecked_skills(B, target, states)
    left, right = st.columns([3, 2])
    with left:
        show_map(target, states)
    with right:
        outside = (target.get("ai") or {}).get("outside")
        if not gaps:
            if outside:
                st.success("檢查到的能力你都會！" if unchecked else "地圖上的能力你都會！")
                st.warning(f"這題還需要{'、'.join(f'「{n}」' for n in outside)}，超出目前範圍，"
                           "系統還沒辦法檢查和教學。卡住的可能是這部分，建議看課本相關章節或請老師協助；"
                           "解法會標出用到它的步驟。")
            else:
                st.success("檢查到的能力你都會！" if unchecked else
                           "檢查的能力你都會！卡住的地方可能是步驟之間的串接。")
            unchecked_note(unchecked)
            if st.button("直接看這題的解法", type="primary"):
                go("solve")
                st.rerun()
        else:
            root_names = "、".join(f"「{B.node_name(r)}」" for r in roots)
            st.subheader(f"這題卡住，根源在 {root_names}")
            for g in result.gaps:
                if len(g.path) > 1:
                    st.caption("追查路徑：" + " → ".join(B.node_name(n) for n in g.path))
            st.markdown("**學習路徑**（從最基礎的開始）：")
            for i, n in enumerate(learning_order(B, gaps), 1):
                tag = "要學" if n in roots else "學完上面後再確認"
                st.markdown(f"{i}. {B.node_name(n)}　<small>（{tag}）</small>", unsafe_allow_html=True)
            if outside:
                st.caption(f"這題另外還需要{'、'.join(outside)}，超出目前範圍，地圖沒有包含。")
            unchecked_note(unchecked)
            if st.button("開始學習", type="primary"):
                state.learning = LearningSession(B, gaps, roots, [r.item_id for r in session.records])
                go("learn")
                st.rerun()
    st.button("換一題", on_click=reset)

# ── 5. 逐課教學與三層練習 ──────────────────────────────────────────
elif state.stage == "learn":
    target = current_target()
    learning = state.learning
    if learning.finished():
        go("solve")
        st.rerun()
    node_id = learning.current()
    node = B.nodes[node_id]
    nodes, _ = required_nodes(B, target)
    left, right = st.columns([3, 2])
    with right:
        show_map(target, node_states(state.check, nodes, learned=learned_nodes()))
        st.caption(f"學習路徑：第 {len(learning.learned) + len(learning.skipped) + len(learning.needs_practice) + 1}"
                   f" 項，還剩 {len(learning.queue)} 項。")
    with left:
        decision = learning.last_decision
        if decision:
            name = B.node_name(decision["node"])
            text = (f"**{name}**（第 {decision['round']} 輪）— 情況 {decision['decision']}："
                    f"{DECISION_TEXT[decision['decision']]}　第三層 {decision['tier3_right']}/"
                    f"{decision['tier3_total']} 題答對，觀念題{'答對' if decision['why_right'] else '答錯'}。")
            if decision["decision"] != "A" and decision["node"] != node_id:
                text += "　這個能力先標記為「還要多練習」，繼續下一項。"
            (st.success if decision["decision"] == "A" else st.info)(text)
        feedback()
        item = learning.question()
        stage = learning.stage()
        lesson = learning.lesson() or {}
        if stage == "recheck":
            st.subheader(f"確認一下：{node['name']}")
            st.caption("你剛學完更基礎的部分，先看看這個是不是已經會了。")
        elif stage == "tier1":
            st.subheader(f"📘 {node['name']}")
            st.caption(f"對應教材：{node['source']}")
            if learning.use_alt():
                st.markdown("**換個方式說明**")
                md(lesson.get("alt", ""))
            else:
                st.markdown("**① 概念**")
                md(lesson.get("concept", node["can_do"]))
                with st.expander("常見錯誤"):
                    for m in node.get("misconceptions", []):
                        st.markdown(f"- {m}")
            example = lesson.get("example")
            if example:
                st.markdown("**② 例子**")
                md(example["question"], "**題目：** ")
                for i, step in enumerate(example["steps"], 1):
                    md(step, f"{i}. ")
                md(example["answer"], "**答案：** ")
            st.markdown(f"**③ {tier_label(stage)}**：照著上面例子的步驟做一題。")
        else:
            st.subheader(f"✏️ {node['name']}")
            if stage == "tier2":
                st.markdown(f"**{tier_label(stage)}**：同一個能力，換一種題目的樣子。")
                with st.expander("需要的話，再看一次例子"):
                    example = lesson.get("example") or {}
                    md(example.get("question", ""), "**題目：** ")
                    for i, step in enumerate(example.get("steps", []), 1):
                        md(step, f"{i}. ")
            elif stage == "tier3":
                right_n, answered = learning.tier3_status()
                st.markdown(f"**{tier_label(stage)}**：沒有提示，自己做。最近 {MASTERY_WINDOW} 題答對 "
                            f"{MASTERY_NEED} 題就過關。")
                st.progress(min(right_n / MASTERY_NEED, 1.0),
                            text=f"已作答 {answered} 題，最近 {min(answered, MASTERY_WINDOW)} 題答對 {right_n} 題")
            else:
                st.markdown(f"**最後一題：{tier_label(stage)}**　確認你知道背後的理由，不只是會算。")
        pick = ask(item, "learn")
        if pick:
            log().answer("learn", item, pick)
            correct = learning.answer(item, pick)
            msg = answer_text(item, pick) + " " + item.get("explain", "")
            state.feedback = (correct, msg)
            st.rerun()
        if stage != "recheck":
            st.button("先跳過這個能力（之後再練）", on_click=learning.skip, key=f"skip_{node_id}")

# ── 6. 回到原題 ────────────────────────────────────────────────────
else:
    target = current_target()
    nodes, _ = required_nodes(B, target)
    learning = state.get("learning")
    if not state.get("logged_finish"):
        log().finish(learning)
        if learning:
            remember_learning(learning, target.get("id") or "自訂題目")
        state.logged_finish = True
    st.subheader("回到原題")
    left, right = st.columns([3, 2])
    with right:
        show_map(target, node_states(state.get("check"), nodes, learned=learned_nodes()))
    with left:
        if learning and learning.learned:
            st.markdown("**這題學會的能力：**" + "、".join(B.node_name(n) for n in learning.learned))
        if learning and learning.needs_practice:
            st.warning("這些還需要多練習：" + "、".join(B.node_name(n) for n in learning.needs_practice)
                       + "。可以之後換一題再練，或請老師協助。")
        md(target["statement"])
        if target.get("choices"):
            show_choices(target["choices"])
        state.setdefault("revealed", 0)
        for i, step in enumerate(target["steps"][:state.revealed], 1):
            md(step["do"], f"**步驟 {i}：** ")
            st.caption(f"用到：{step_skills(step)}")
        ai_note(target)
        if state.revealed < len(target["steps"]):
            if st.button("看下一步", type="primary"):
                state.revealed += 1
                st.rerun()
        else:
            md(target["answer"], "**答案：** ")
    st.button("換一題", on_click=reset)

learning_record()  # drawn last, so it already includes what this run just recorded

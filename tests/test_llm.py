"""The AI splitter without the network: prompt, validation, SymPy safety, and the app flow
with a fake model."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from engine import llm, load_bank
from engine.learning_map import required_nodes
from engine.sympy_check import check_untrusted, implicit_curve, is_safe
from tests.conftest import pick_group

B = load_bank()

GOOD = {
    "in_scope": True, "scope_note": "",
    "statement": r"\lim_{x\to 2} \frac{x^2-4}{x-2}", "format": "計算", "choices": [],
    "steps": [{"do": "直接代入得 0/0 不定型", "skills": ["L02"]},
              {"do": "因式分解 $x^2-4$ 後約分", "skills": ["P02b", "L03", "L03"]},
              {"do": "代入 x = 2 得 4", "skills": ["L02"]}],
    "answer": "4", "check_expr": "limit((x**2-4)/(x-2), x, 2)", "check_expect": "4",
}


class FakeModels:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def generate_content(self, model, contents, config):
        self.calls.append(SimpleNamespace(model=model, contents=contents, config=config))
        if isinstance(self.reply, Exception):
            raise self.reply
        return SimpleNamespace(text=json.dumps(self.reply, ensure_ascii=False),
                               usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5,
                                                              thoughts_token_count=2))


def fake_client(reply=GOOD):
    return SimpleNamespace(models=FakeModels(reply))


def test_prompt_lists_every_node_and_leaves_out_the_evaluated_problem():
    prompt = llm.build_prompt(B)
    assert all(f"- {n}｜" in prompt for n in B.nodes)
    first = llm.EXAMPLE_IDS[0]
    assert B.targets[first]["statement"].strip() in prompt
    prompt = llm.build_prompt(B, exclude=first)
    assert B.targets[first]["statement"].strip() not in prompt
    assert prompt.count("\n範例 ") == len(llm.EXAMPLE_IDS)


def test_second_derivative_of_an_implicit_function_belongs_to_r06():
    """R09's probes are all explicit functions (doc/微分範圍擴充計畫.md §4)."""
    assert "隱函數求 y″" in llm.build_prompt(B)
    for t in B.targets.values():
        if "idiff" in (t.get("check") or {}).get("expr", ""):
            assert all("R09" not in step["skills"] for step in t["steps"]), t["id"]


def test_examples_are_valid_outputs():
    for target in llm.pick_examples(B):
        out = llm.as_output(target)
        assert llm.parse_response(json.dumps(out, ensure_ascii=False), B)["steps"]


def test_split_problem_sends_schema_and_returns_a_runnable_target():
    client = fake_client()
    data, usage = llm.split_problem("lim (x²−4)/(x−2), x→2", B, client)
    call = client.models.calls[0]
    assert call.config.response_mime_type == "application/json"
    assert call.config.http_options.timeout == llm.REQUEST_TIMEOUT_S * 1000  # a stuck call gives up
    skill_enum = call.config.response_json_schema["properties"]["steps"]["items"]["properties"]["skills"]
    assert set(skill_enum["items"]["enum"]) == set(B.nodes)
    assert usage == {"input": 10, "output": 7}
    assert "$" not in data["steps"][1]["do"]
    target = llm.to_target(data, "verified", "4")
    assert target["steps"][1]["skills"] == ["P02b", "L03"]  # duplicates dropped
    nodes, skills = required_nodes(B, target)
    assert skills == {"L02", "P02b", "L03"} and "P02a" in nodes  # prerequisites added


class FlakyModels(FakeModels):
    """Gives the replies in turn, the last one from then on."""

    def generate_content(self, model, contents, config):
        self.reply = self.replies[min(len(self.calls), len(self.replies) - 1)]
        return super().generate_content(model, contents, config)

    def __init__(self, *replies):
        super().__init__(replies[0])
        self.replies = replies


UNLABELLED = {**GOOD, "steps": [{"do": "化簡", "skills": [], "outside": ""}]}


@pytest.mark.parametrize("image", [None, b"img"])
def test_unusable_answer_is_asked_for_again(image):
    models = FlakyModels(UNLABELLED, GOOD)
    data, usage = llm.split_problem("題目", B, SimpleNamespace(models=models), image=image, mime_type="image/png")
    assert data["steps"][0]["skills"] and usage == {"input": 20, "output": 14}     # both calls cost
    first, second = (c.contents if image is None else c.contents[1] for c in models.calls)
    assert first == "題目" and second.startswith("題目") and "沒有標節點" in second


def test_retries_give_up_with_the_last_reason():
    models = FlakyModels(UNLABELLED)
    with pytest.raises(llm.SplitError, match="沒有標節點"):
        llm.split_problem("題目", B, SimpleNamespace(models=models))
    assert len(models.calls) == llm.SPLIT_RETRIES + 1
    models = FlakyModels(UNLABELLED)
    with pytest.raises(llm.SplitError):      # the evaluation counts attempts itself
        llm.split_problem("題目", B, SimpleNamespace(models=models), retries=0)
    assert len(models.calls) == 1


@pytest.mark.parametrize("bad, message", [
    ("not json", "JSON"),
    ({**GOOD, "steps": []}, "步驟"),
    ({**GOOD, "steps": [{"do": "?", "skills": ["X99"]}]}, "X99"),
    ({**GOOD, "steps": [{"do": "?", "skills": []}]}, "沒有標節點"),
])
def test_unusable_answers_raise(bad, message):
    text = bad if isinstance(bad, str) else json.dumps(bad)
    with pytest.raises(llm.SplitError, match=message):
        llm.parse_response(text, B)


# y = 5^(x³−6x²+4): only the exponent rewrite is on the map; the rest needs Chapter 3.
PARTLY_OUTSIDE = {
    **GOOD, "scope_note": "連鎖律與指數函數的導數超出範圍",
    "statement": "y = 5^{x^3-6x^2+4}，求 y'",
    "steps": [{"do": "把 y 看成 5^u 與 u = x^3-6x^2+4 的合成", "skills": ["P06a"], "outside": ""},
              {"do": "u' = 3x^2-12x", "skills": [], "outside": "冪次法則"},
              {"do": "y' = 5^u ln5 · u'", "skills": ["P07a"], "outside": "連鎖律、指數函數的導數"}],
    "answer": "5^{x^3-6x^2+4} ln5 (3x^2-12x)", "check_expr": "diff(5**(x**3-6*x**2+4), x)",
    "check_expect": "5**(x**3-6*x**2+4)*log(5)*(3*x**2-12*x)",
}


def test_out_of_scope_steps_are_named_not_mapped():
    data = llm.parse_response(json.dumps(PARTLY_OUTSIDE, ensure_ascii=False), B)
    target = llm.to_target(data)
    assert target["ai"]["outside"] == ["冪次法則", "連鎖律", "指數函數的導數"]
    assert target["steps"][1] == {"do": "u' = 3x^2-12x", "skills": [], "outside": "冪次法則"}
    assert "outside" not in target["steps"][0]
    nodes, skills = required_nodes(B, target)
    assert skills == {"P06a", "P07a"} and "D02" not in nodes


def test_problem_with_every_step_outside_is_out_of_scope():
    steps = [{"do": "u' = 3x^2-12x", "skills": [], "outside": "冪次法則"}]
    data = llm.parse_response(json.dumps({**GOOD, "steps": steps}, ensure_ascii=False), B)
    assert data["in_scope"] is False and "冪次法則" in data["scope_note"]


def test_out_of_scope_needs_no_steps():
    data = llm.parse_response(json.dumps({**GOOD, "in_scope": False, "scope_note": "積分", "steps": []}), B)
    assert data["in_scope"] is False


@pytest.mark.parametrize("text", ["limit(sin(3*x)/x, x, 0)", "Tuple(pi/2, -pi/2)", "limit(1/x, x, 0, '+')",
                                  "sqrt(3)/3", "diff(Abs(x), x)", "solve(x**2 - 4, x)",
                                  "subs(subs(idiff(x**2 + y**2 - 25, y, x), x, 3), y, 4)",
                                  "factor(diff(x**4*exp(-x), x, 2))", "simplify(diff(atan(x), x))"])
def test_safe_expressions(text):
    assert is_safe(text)


@pytest.mark.parametrize("text", ["__import__('os').system('ls')", "x.func", "(x).args", "sympify('1')",
                                  "open('f')", "lambda: 1", "x; 1", "[x]", "a" * 301,
                                  # the names added for implicit differentiation open no new door
                                  "subs.__globals__", "solve.__code__", "idiff(x**2 + y**2, y, x).func",
                                  "subs(x, x, 'os')", "idiff(x**2 + y**2 - 25, y, x).subs(x, 3)",
                                  "subs(x, x, {1: 2})", "solve(x, dict=True)", "solve(x**2 - 4, x)[0]",
                                  "len(solve(x, x))", "factor(x).func", "simplify(x, ratio=1)"])
def test_unsafe_expressions_are_never_evaluated(text):
    assert not is_safe(text)
    assert check_untrusted(text, "1") == ("unsafe", "")


def test_untrusted_check_results():
    assert check_untrusted("limit(sin(3*x)/x, x, 0)", "3") == ("verified", "3")
    assert check_untrusted("limit(sin(3*x)/x, x, 0)", "1")[0] == "mismatch"
    assert check_untrusted("limit(1/x, x, 0)", "oo")[0] == "error"  # one-sided limits differ
    assert llm.verify({**GOOD, "check_expr": ""}) == ("none", "")


def test_untrusted_implicit_differentiation_and_solve():
    on_circle = "subs(subs(idiff(x**2 + y**2 - 25, y, x), x, 3), y, 4)"
    assert check_untrusted(on_circle, "-3/4") == ("verified", "-3/4")
    swapped = "subs(subs(idiff(x**2 + y**2 - 25, x, y), x, 3), y, 4)"  # dx/dy, not dy/dx
    assert check_untrusted(swapped, "-3/4")[0] == "mismatch"
    assert check_untrusted("solve(x**2 - 4, x)", "Tuple(-2, 2)")[0] == "verified"  # increasing order
    assert check_untrusted("solve(2*x - 6, x)", "3")[0] == "verified"            # one solution: itself
    assert check_untrusted("solve(2*x - 6, x)", "Tuple(3)")[0] == "verified"     # or a Tuple of one
    assert check_untrusted("solve(2*x - 6, x)", "Tuple(4)")[0] == "mismatch"
    assert check_untrusted("solve(x**2 - 4, x)", "Tuple(2)")[0] == "mismatch"    # a solution is missing
    assert check_untrusted("factor(diff(x**4*exp(-x), x, 2))", "x**2*(x - 6)*(x - 2)*exp(-x)")[0] == "verified"


def test_implicit_second_derivative_is_compared_on_its_curve():
    """−1/y³ uses x² − y² = 1, so it equals SymPy's y″ on the curve only."""
    for curve, right, wrong in [("x**2 - y**2 - 1", "-1/y**3", "1/y**3"),
                                ("x**3 + y**3 - 1", "-2*x/y**5", "2*x/y**5"),
                                ("x**2 + y**2 - 4", "-4/y**3", "-4/y**2")]:
        assert check_untrusted(f"idiff({curve}, y, x, 2)", right)[0] == "verified"
        assert check_untrusted(f"idiff({curve}, y, x, 2)", wrong)[0] == "mismatch"


def test_implicit_curve():
    assert implicit_curve("subs(idiff(sin(x*y) - y, y, x), x, 0)") == "sin(x*y)-y"
    assert implicit_curve("Tuple(idiff(x*y - 1, y, x), idiff(x*y-1, y, x, 2))") == "x*y-1"
    assert implicit_curve("Tuple(idiff(x*y - 1, y, x), idiff(x + y, y, x))") is None   # which one?
    assert implicit_curve("diff(x**2, x)") is None


def test_untrusted_check_that_runs_too_long_times_out():
    assert check_untrusted("limit(sin(3*x)/x, x, 0)", "3", timeout=0.01) == ("timeout", "")


# ── App flow with a fake model ────────────────────────────────────────────────

AppTest = pytest.importorskip("streamlit.testing.v1").AppTest
APP = str(Path(__file__).resolve().parent.parent / "app.py")


def run_app(monkeypatch, reply):
    import streamlit as st
    st.cache_resource.clear()  # the app caches the client and the AI results
    st.cache_data.clear()
    monkeypatch.setattr(llm, "make_client", lambda key=None: fake_client(reply))
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    return pick_group(at)


def click(at, label):
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception
    for m in at.markdown:
        assert "\\" not in re.sub(r"\$[^$]*\$", "", m.value), m.value


def send_text(at, text):
    at.chat_input[0].set_value(text).run()
    assert not at.exception


def test_pasted_problem_goes_through_map_check_and_solution(monkeypatch):
    at = run_app(monkeypatch, GOOD)
    send_text(at, "求 x→2 時 (x²−4)/(x−2) 的極限（測試 1）")
    assert at.session_state.stage == "map"
    assert at.session_state.custom_target["ai"]["check"] == "verified"
    assert any("SymPy 驗算" in s.value for s in at.success)

    click(at, "開始檢查")
    for i in range(30):    # miss the first question, then answer right (options are shuffled)
        if at.session_state.stage != "check":
            break
        item = at.session_state.check.next_question()
        wrong = next(k for k in item["choices"] if k != item["answer"])
        at.radio[0].set_value(item["answer"] if i else wrong).run()
        click(at, "送出")
    assert at.session_state.stage == "plan"
    click(at, "開始學習")
    for _ in range(40):
        if at.session_state.stage != "learn":
            break
        at.radio[0].set_value(at.session_state.learning.question()["answer"]).run()
        click(at, "送出")
    assert at.session_state.stage == "solve"
    for _ in GOOD["steps"]:
        click(at, "看下一步")
    assert any("答案" in m.value for m in at.markdown)


class ReadTimeout(Exception):  # stands in for httpx.ReadTimeout
    pass


def test_timeouts_are_told_apart_from_other_errors():
    assert llm.is_timeout(ReadTimeout("The read operation timed out"))
    assert llm.is_timeout(RuntimeError("504 DEADLINE_EXCEEDED"))
    assert not llm.is_timeout(PermissionError("403 PERMISSION_DENIED"))


def test_slow_ai_says_to_retry_not_that_it_cannot_connect(monkeypatch):
    at = run_app(monkeypatch, ReadTimeout("The read operation timed out"))
    send_text(at, "求 x→2 時 (x²−4)/(x−2) 的極限（測試逾時）")
    assert any(f"{llm.REQUEST_TIMEOUT_S} 秒沒有回應" in e.value for e in at.error)
    assert not any("連不上" in e.value for e in at.error)


def test_out_of_scope_problem_stays_on_the_pick_page(monkeypatch):
    reply = {**GOOD, "in_scope": False, "scope_note": "這是積分題", "steps": []}
    at = run_app(monkeypatch, reply)
    send_text(at, "求 ∫x dx（測試 2）")
    assert at.session_state.stage == "pick"
    assert any("超出目前的範圍" in w.value for w in at.warning)


def test_all_known_but_partly_outside_says_what_is_missing(monkeypatch):
    at = run_app(monkeypatch, PARTLY_OUTSIDE)
    send_text(at, "設 y = 5^(x³−6x²+4)，求 y'（測試 3）")
    assert any("冪次法則（超出目前範圍）" in m.value for m in at.markdown)
    click(at, "開始檢查")
    for _ in range(30):
        if at.session_state.stage != "check":
            break
        at.radio[0].set_value(at.session_state.check.current["answer"]).run()
        click(at, "送出")
    assert at.session_state.stage == "plan"
    assert not any("步驟之間的串接" in s.value for s in at.success)
    assert any("「連鎖律」" in w.value for w in at.warning)


# ── Images ─────────────────────────────────────────────────────────────────────

def png_bytes():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (40, 20), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_image_is_sent_with_the_text_or_a_default_request():
    client = fake_client()
    llm.split_problem("拆第 2 題", B, client, image=b"img", mime_type="image/png")
    llm.split_problem("", B, client, image=b"img", mime_type="image/jpeg")
    (part, text), (part2, text2) = (c.contents for c in client.models.calls)
    assert part.inline_data.data == b"img" and part.inline_data.mime_type == "image/png"
    assert text == "拆第 2 題" and text2 == llm.IMAGE_ONLY_PROMPT
    assert part2.inline_data.mime_type == "image/jpeg"
    assert "## 圖片" in client.models.calls[0].config.system_instruction


def test_image_mime_falls_back_to_the_extension():
    assert llm.image_mime("a.png", "image/png") == "image/png"
    assert llm.image_mime("IMG_1.HEIC", "") == "image/heic"
    assert llm.image_mime("a.JPG", "application/octet-stream") == "image/jpeg"
    assert llm.image_mime("a.gif", "image/gif") is None


@pytest.fixture
def paste_image(monkeypatch):
    """AppTest can only type into st.chat_input, not attach files: this wraps it so the next run
    gets one image (with optional text) as if it had been pasted and sent."""
    import streamlit as st
    real, pending = st.chat_input, []

    def chat_input(*args, **kwargs):
        value = real(*args, **kwargs)
        return pending.pop() if pending else value

    monkeypatch.setattr(st, "chat_input", chat_input)

    def send(at, text="", data=None, name="截圖.png", mime="image/png"):
        data = data or png_bytes()
        pending.append(SimpleNamespace(text=text, files=[
            SimpleNamespace(name=name, type=mime, getvalue=lambda: data)]))
        at.run()
        assert not at.exception
    return send


def test_image_problem_is_confirmed_before_the_map(monkeypatch, paste_image):
    at = run_app(monkeypatch, GOOD)
    assert at.chat_input[0].proto.accept_file
    paste_image(at)
    assert at.session_state.stage == "pick" and at.session_state.pending_target
    assert any(s.value == "AI 從圖片讀到的題目" for s in at.subheader)
    click(at, "題目正確，繼續")
    assert at.session_state.stage == "map"
    assert at.session_state.custom_target["statement"] == GOOD["statement"]
    assert "pending_target" not in at.session_state


def test_misread_image_puts_the_text_back_for_editing(monkeypatch, paste_image):
    at = run_app(monkeypatch, GOOD)
    paste_image(at)
    click(at, "讀錯了，我來修改")
    assert at.session_state.stage == "pick" and "pending_target" not in at.session_state
    assert at.chat_input[0].proto.value == GOOD["statement"]   # pre-filled for the student to fix
    send_text(at, GOOD["statement"])                           # re-split as text: straight to the map
    assert at.session_state.stage == "map"


def test_unsupported_image_type_is_refused(monkeypatch, paste_image):
    at = run_app(monkeypatch, GOOD)
    paste_image(at, name="動畫.gif", mime="image/gif")
    assert at.session_state.stage == "pick" and any("不支援" in e.value for e in at.error)


def test_unreadable_image_says_why(monkeypatch, paste_image):
    reply = {**GOOD, "in_scope": False, "scope_note": "圖片看不清楚，請重拍或改用文字貼上", "steps": []}
    at = run_app(monkeypatch, reply)
    paste_image(at)
    assert at.session_state.stage == "pick"
    assert any("沒辦法拆解這題：圖片看不清楚" in w.value for w in at.warning)

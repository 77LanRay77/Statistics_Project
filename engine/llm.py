"""Split a pasted calculus problem (text, a photo / screenshot, or both) into solution steps
labelled with knowledge-graph nodes, using Gemini on Vertex AI.

The result has the same shape as a target problem in data/target_problems.yaml
(statement, choices, steps[].do / steps[].skills, answer), so the ability map, the diagnosis
and the lessons work on it unchanged.

Configuration (environment variables, all optional):
    GEMINI_MODEL           default "gemini-3.8-flash"
    GOOGLE_CLOUD_PROJECT   default: the project of the gcloud application-default login
    GOOGLE_CLOUD_LOCATION  default "global"
Credentials: `gcloud auth application-default login` (no API key) on a laptop; on a server
(e.g. Streamlit Community Cloud) pass the service-account key's fields to make_client().
"""
import json
import os
import re
from pathlib import Path

from .sympy_check import check_untrusted

DEFAULT_MODEL = "gemini-3.8-flash"
FORMATS = ["單選", "多選", "填充", "計算", "證明"]
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "webp": "image/webp",
               "heic": "image/heic", "heif": "image/heif"}  # extension -> MIME type Gemini accepts
IMAGE_ONLY_PROMPT = "請拆解圖片中的題目。"

# Few-shot examples: different sections and formats. When one of them is the problem being
# evaluated (leave-one-out), the next spare takes its place.
EXAMPLE_IDS = ["NYCU-100-2.3-S1", "NTU-108-1A-1b", "NTU-107-1A-1b", "NYCU-114-S1",
               "NTU-111-M1-1719-3b", "NYCU-106-S8"]  # last two: chapter 3 and 4
SPARE_IDS = ["NTU-109-M1-0612-1a", "NTU-110-M1-0105-1a", "NYCU-103-2.8-S1"]


# A request that takes longer is abandoned: 12/09 some calls took 80–140 s, and a call with no
# limit can hang the app (or an evaluation) indefinitely. Callers may retry once it raises.
REQUEST_TIMEOUT_S = 90
# Extra tries when the answer cannot be used: some problems fail two times in a row.
SPLIT_RETRIES = 2


def is_timeout(error):
    """Whether an exception from the SDK means the request ran past REQUEST_TIMEOUT_S."""
    text = f"{type(error).__name__} {error}".lower()
    return "timeout" in text or "timed out" in text or "deadline_exceeded" in text


class SplitError(Exception):
    """The model's answer could not be used (bad JSON, unknown node, no steps)."""


def model_name():
    return os.environ.get("GEMINI_MODEL", DEFAULT_MODEL)


def make_client(service_account=None):
    """A Vertex AI client. service_account: the fields of a service-account JSON key (a dict),
    used where there is no gcloud login; otherwise application-default credentials."""
    from google import genai  # imported lazily: tests and the bank-only app need no SDK

    credentials = None
    project = os.environ.get("GOOGLE_CLOUD_PROJECT")
    if service_account:
        from google.oauth2 import service_account as sa
        credentials = sa.Credentials.from_service_account_info(
            dict(service_account), scopes=["https://www.googleapis.com/auth/cloud-platform"])
        project = project or service_account["project_id"]
    if not project:
        import google.auth
        _, project = google.auth.default()
    return genai.Client(vertexai=True, project=project, credentials=credentials,
                        location=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"))


# ── Prompt ─────────────────────────────────────────────────────────────────────

def pick_examples(bank, exclude=None):
    ids = [i for i in EXAMPLE_IDS + SPARE_IDS if i != exclude and i in bank.targets]
    return [bank.targets[i] for i in ids[:len(EXAMPLE_IDS)]]


def problem_text(target):
    """What a student would paste: the statement plus the choices."""
    lines = [target["statement"].strip()]
    for key, text in (target.get("choices") or {}).items():
        lines.append(f"({key}) {text}")
    return "\n".join(lines)


def as_output(target):
    """A target problem written in the model's output format (for the few-shot examples)."""
    check = target.get("check") or {}
    return {
        "in_scope": True,
        "scope_note": "",
        "statement": target["statement"].strip(),
        "format": target["format"],
        "choices": [{"key": k, "text": str(v)} for k, v in (target.get("choices") or {}).items()],
        "steps": [{"do": s["do"], "skills": s["skills"], "outside": ""} for s in target["steps"]],
        "answer": str(target["answer"]),
        "check_expr": check.get("expr", ""),
        "check_expect": check.get("expect", ""),
    }


def build_prompt(bank, exclude=None):
    nodes = "\n".join(
        f"- {n['id']}｜{n['name']}｜{n['can_do']}｜直接先備：{', '.join(n['prereqs']) or '無'}"
        for n in bank.nodes.values())
    examples = "\n\n".join(
        f"範例 {i}\n題目：\n{problem_text(t)}\n輸出：\n{json.dumps(as_output(t), ensure_ascii=False)}"
        for i, t in enumerate(pick_examples(bank, exclude), 1))
    return f"""你是微積分助教。學生會貼上一題他不會的微積分題目，請把它拆成解題步驟，並標出每一步用到知識圖譜中的哪些能力節點。

## 範圍
以下面的節點清單為準：Stewart 第 2 章「極限與導數」與它的先備知識，加上第 3、4 章已經加入清單的微分法則（R 開頭）與導數的應用（A 開頭）。清單裡沒有的能力（還沒加入的微分公式、積分等）都算範圍外。
- 只要有任何一步真的用到下面的節點，in_scope 就設為 true。部分步驟需要清單裡沒有的能力時：照常拆完整題，範圍外的那一步在 outside 寫出用到的範圍外能力名稱（多個用「、」分隔，例如「定積分、泰勒展開」），skills 只標這一步「真的用到」的範圍內節點，沒有就留空陣列。
- 不要用範圍內的節點代替範圍外的能力：用微分公式求導的步驟，標清單裡對應的微分法則節點（例如冪次法則標 R01）；清單裡沒有那條公式就寫進 outside。這兩種情況都不要標 D02（導數的定義），因為解題時沒有用極限定義。反過來，題目要求「用定義」（極限式）求導時，那一步標 D02（以及計算極限用到的 L 節點），不要標微分法則（R 開頭）。
- 範圍內的步驟 outside 填空字串。有範圍外的步驟時，scope_note 用一句話說明哪部分超出範圍；完全在範圍內時 scope_note 填空字串。
- 整題都和這些節點無關（例如純積分題），或每一步的 skills 都是空的時，in_scope 設為 false，scope_note 用一句話說明原因，steps 留空陣列。

## 圖片
學生可能上傳題目的照片或截圖（也可能同時附上文字說明）。
- 先仔細讀出圖中的題目與選項，照原樣寫進 statement 與 choices，不要自己改題或補條件。
- 圖中有好幾題時，拆學生文字指定的那一題；沒有指定就拆第一題，並在 scope_note 寫「圖中有多題，只拆第一題」。
- 圖片看不清楚、被裁掉，或圖中沒有數學題時，in_scope 設為 false，scope_note 說明原因（例如「圖片看不清楚，請重拍或改用文字貼上」）。

## 知識圖譜節點（id｜名稱｜學會代表能做到｜直接先備）
{nodes}

## 標註規則
1. 每一步只標「這一步直接用到」的 0–3 個節點（只有範圍外的步驟可以是 0 個）；不要標它的先備（先備會由圖譜自動推得）。化簡、整理、代入數值的步驟也要標用到的能力（例如提公因式標 P02b、分式通分標 P01a），或併進前一步；不能有 skills 和 outside 都是空的步驟。
2. skills 只能使用上面清單中的 id。
3. 函數圖形的題目：某個點（f′ = 0 的解、f″ 變號處、分母為 0 處）因為不在定義域而不是臨界點、極值或反曲點，或把定義域、漸近線、遞增遞減、凹凸整合起來畫圖或列符號表，那一步要標 A07（函數圖形描繪），不要只標 A03、A04。
4. 隱函數求 y″：對含 y′ 的式子再微分一次、代入求 y″ 的步驟都標 R06（隱函數微分），不要標 R09；R09 只用在 y = f(x) 這種顯函數的高階導數。
5. 步驟用繁體中文（台灣用語）寫，一步做一件事，2–5 步。數學式可以用 Unicode 符號（x²、√、→）或不加 $ 的 LaTeX，不要使用 $ 符號。
6. statement 是整理後的題目本身（LaTeX、不加 $，不含選項）；選擇題的選項放在 choices。
7. answer 是給學生看的最終答案（選擇題寫選項字母）。
8. check_expr／check_expect 是給 SymPy 驗算的式子，變數用 x（隱函數另用 y、相關變率可用 t；最佳化等題目的其他變數也改寫成 x），只能用 limit、diff、sqrt、sin、cos、tan、exp、log、Abs、pi、E、oo 等基本函數（整理式子可以用 factor、simplify、expand），例如 check_expr = "limit(sin(3*x)/x, x, 0)"、check_expect = "3"；單邊極限寫 limit(f, x, 0, '+') 或 '-'；有多個答案時用 Tuple(a, b)。隱函數的 dy/dx 用 idiff(左邊減右邊, y, x)（二階導數加第四個參數 2）；代入數值用 subs(式子, x, 6)，兩個變數就寫兩層 subs(subs(式子, x, 6), y, 3)，不能寫成 .subs(...)。解方程式用 solve(式子, x)，多個解時 check_expect 寫由小到大的 Tuple。選擇題的 check_expect 寫正確選項的值，不是字母。不能用中括號：不能寫 [a, b]，也不能用 [0] 取出其中一個解（要用某個解就直接寫它的值）；不能用 len。分母是乘積時一定要加括號：1/(10*pi)，不能寫成 1/10*pi；check_expect 寫精確值，不要寫小數近似值或單位。check_expr 不超過 300 字元，太長就只驗算最後答案的一部分。答案無法用一個數值或式子表達時（證明、觀念題），兩者都填空字串。

## 範例
{examples}
"""


def response_schema(bank):
    node_ids = list(bank.nodes)
    return {
        "type": "object",
        "properties": {
            "in_scope": {"type": "boolean"},
            "scope_note": {"type": "string"},
            "statement": {"type": "string"},
            "format": {"type": "string", "enum": FORMATS},
            "choices": {"type": "array", "items": {
                "type": "object",
                "properties": {"key": {"type": "string"}, "text": {"type": "string"}},
                "required": ["key", "text"]}},
            "steps": {"type": "array", "items": {
                "type": "object",
                "properties": {"do": {"type": "string"},
                               "skills": {"type": "array", "items": {"type": "string", "enum": node_ids}},
                               "outside": {"type": "string"}},
                "required": ["do", "skills", "outside"]}},
            "answer": {"type": "string"},
            "check_expr": {"type": "string"},
            "check_expect": {"type": "string"},
        },
        "required": ["in_scope", "scope_note", "statement", "format", "choices", "steps",
                     "answer", "check_expr", "check_expect"],
    }


# ── Call and validate ──────────────────────────────────────────────────────────

def parse_response(text, bank):
    """Validate the model's JSON. Raises SplitError when it cannot be used."""
    try:
        data = json.loads(text)
    except (TypeError, json.JSONDecodeError) as e:
        raise SplitError(f"回傳的不是 JSON：{e}") from e
    if not data.get("in_scope", True):
        return data
    steps = data.get("steps") or []
    if not steps:
        raise SplitError("沒有拆出任何步驟")
    unknown = {s for step in steps for s in step.get("skills", [])} - bank.nodes.keys()
    if unknown:
        raise SplitError(f"出現圖譜中沒有的節點：{sorted(unknown)}")
    for step in steps:
        step["outside"] = str(step.get("outside") or "").strip()
    if any(not step.get("skills") and not step["outside"] for step in steps):
        raise SplitError("有步驟沒有標節點")
    if not any(step.get("skills") for step in steps):
        # Every step needs tools outside the graph: nothing on the map could be checked.
        names = "、".join(outside_skills(steps))
        return {**data, "in_scope": False, "steps": [],
                "scope_note": f"這題用到的能力（{names}）都超出目前範圍"}
    # The renderer wraps LaTeX in $…$ itself; a stray $ from the model would break it.
    for key in ("statement", "answer"):
        data[key] = str(data.get(key, "")).replace("$", "")
    for step in steps:
        step["do"] = str(step["do"]).replace("$", "")
    for choice in data.get("choices") or []:
        choice["text"] = str(choice["text"]).replace("$", "")
    return data


def outside_skills(steps):
    """The out-of-scope skills the steps name, each once, in order."""
    names = [n.strip() for step in steps for n in re.split(r"[、,，]", step.get("outside") or "")]
    return list(dict.fromkeys(n for n in names if n))


def image_mime(filename, mime_type=""):
    """The MIME type to send for an uploaded image (browsers leave it empty for some HEIC files),
    or None if it is not a type Gemini reads."""
    if mime_type in IMAGE_TYPES.values():
        return mime_type
    return IMAGE_TYPES.get(Path(filename).suffix.lower().lstrip("."))


def split_problem(text, bank, client=None, model=None, exclude=None, image=None, mime_type=None,
                  retries=SPLIT_RETRIES):
    """Ask the model to split `text`, and the problem in `image` (bytes of type `mime_type`)
    when one is given. `exclude` drops one target from the few-shot examples (used when
    evaluating on that target). An answer that cannot be used (a step without skills, broken
    JSON) is asked for again up to `retries` times, saying what was wrong; the last SplitError
    is raised. Returns (data, usage) where usage has token counts for cost tracking, summed
    over the attempts."""
    from google.genai import types

    client = client or make_client()
    if image:
        text = text.strip() or IMAGE_ONLY_PROMPT
    config = types.GenerateContentConfig(
        system_instruction=build_prompt(bank, exclude),
        response_mime_type="application/json",
        response_json_schema=response_schema(bank),
        http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_S * 1000),
    )
    usage, note = {"input": 0, "output": 0}, ""
    for attempt in range(retries + 1):
        contents = text + note
        if image:
            contents = [types.Part.from_bytes(data=image, mime_type=mime_type), contents]
        response = client.models.generate_content(model=model or model_name(), contents=contents, config=config)
        meta = response.usage_metadata
        usage["input"] += getattr(meta, "prompt_token_count", 0) or 0
        usage["output"] += ((getattr(meta, "candidates_token_count", 0) or 0)
                            + (getattr(meta, "thoughts_token_count", 0) or 0))
        try:
            return parse_response(response.text, bank), usage
        except SplitError as e:
            if attempt == retries:
                raise
            note = f"\n\n（上一次的輸出不能用：{e}。請照規則重新輸出整題。）"


def verify(data):
    """SymPy-check the model's answer. Returns (status, computed); status is "none" when the
    model gave no check (proof / concept questions)."""
    expr, expect = data.get("check_expr", "").strip(), data.get("check_expect", "").strip()
    if not expr or not expect:
        return "none", ""
    return check_untrusted(expr, expect)


def to_target(data, status="none", computed=""):
    """The model's output as a target problem the app can run."""
    return {
        "id": "自訂題目",
        "statement": data["statement"],
        "format": data.get("format", "計算"),
        "choices": {c["key"]: c["text"] for c in data.get("choices") or []} or None,
        "steps": [{"do": s["do"], "skills": list(dict.fromkeys(s["skills"])),
                   **({"outside": s["outside"]} if s.get("outside") else {})} for s in data["steps"]],
        "answer": data["answer"],
        "ai": {"model": model_name(), "check": status, "computed": computed,
               "expect": data.get("check_expect", "").strip(),
               "scope_note": str(data.get("scope_note", "")).strip(),
               "outside": outside_skills(data["steps"])},
    }

"""Split a pasted calculus problem into solution steps labelled with knowledge-graph nodes,
using Gemini on Vertex AI.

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

from .sympy_check import check_untrusted

DEFAULT_MODEL = "gemini-3.8-flash"
FORMATS = ["單選", "多選", "填充", "計算", "證明"]

# Few-shot examples: different sections and formats. When one of them is the problem being
# evaluated (leave-one-out), the next spare takes its place.
EXAMPLE_IDS = ["NYCU-100-2.3-S1", "NTU-108-1A-1b", "NTU-107-1A-1b", "NYCU-114-S1"]
SPARE_IDS = ["NTU-109-M1-0612-1a", "NTU-110-M1-0105-1a", "NYCU-103-2.8-S1"]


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
        "steps": [{"do": s["do"], "skills": s["skills"]} for s in target["steps"]],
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
Stewart 第 2 章「極限與導數」（2.2–2.8）以及它的先備知識。導數只到「用極限定義求導數」，不含微分公式（乘法律、連鎖律等）、積分、導數的應用。
- 只要有任何一步能用下面的節點描述，in_scope 就設為 true。部分步驟或選項需要範圍外的工具（例如羅必達、連鎖律、凹凸性）時：照常拆完整題，範圍外的那一步標最接近的節點，並在 do 的開頭寫「（超出範圍：羅必達）」這類說明；scope_note 用一句話說明哪部分超出範圍。
- 只有整題都和這些節點無關（例如純積分題、最佳化應用題）時，in_scope 才設為 false，scope_note 用一句話說明原因，steps 留空陣列。
- 完全在範圍內時 scope_note 填空字串。

## 知識圖譜節點（id｜名稱｜學會代表能做到｜直接先備）
{nodes}

## 標註規則
1. 每一步只標「這一步直接用到」的 1–3 個節點；不要標它的先備（先備會由圖譜自動推得）。
2. skills 只能使用上面清單中的 id。
3. 步驟用繁體中文（台灣用語）寫，一步做一件事，2–5 步。數學式可以用 Unicode 符號（x²、√、→）或不加 $ 的 LaTeX，不要使用 $ 符號。
4. statement 是整理後的題目本身（LaTeX、不加 $，不含選項）；選擇題的選項放在 choices。
5. answer 是給學生看的最終答案（選擇題寫選項字母）。
6. check_expr／check_expect 是給 SymPy 驗算的式子，變數用 x，只能用 limit、diff、sqrt、sin、cos、tan、exp、log、Abs、pi、E、oo 等基本函數，例如 check_expr = "limit(sin(3*x)/x, x, 0)"、check_expect = "3"；單邊極限寫 limit(f, x, 0, '+') 或 '-'；有多個答案時用 Tuple(a, b)。選擇題的 check_expect 寫正確選項的值，不是字母。答案無法用一個數值或式子表達時（證明、觀念題），兩者都填空字串。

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
                               "skills": {"type": "array", "items": {"type": "string", "enum": node_ids}}},
                "required": ["do", "skills"]}},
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
    if any(not step.get("skills") for step in steps):
        raise SplitError("有步驟沒有標節點")
    # The renderer wraps LaTeX in $…$ itself; a stray $ from the model would break it.
    for key in ("statement", "answer"):
        data[key] = str(data.get(key, "")).replace("$", "")
    for step in steps:
        step["do"] = str(step["do"]).replace("$", "")
    for choice in data.get("choices") or []:
        choice["text"] = str(choice["text"]).replace("$", "")
    return data


def split_problem(text, bank, client=None, model=None, exclude=None):
    """Ask the model to split `text`. `exclude` drops one target from the few-shot examples
    (used when evaluating on that target). Returns (data, usage) where usage has token
    counts for cost tracking."""
    from google.genai import types

    client = client or make_client()
    response = client.models.generate_content(
        model=model or model_name(),
        contents=text,
        config=types.GenerateContentConfig(
            system_instruction=build_prompt(bank, exclude),
            response_mime_type="application/json",
            response_json_schema=response_schema(bank),
        ),
    )
    meta = response.usage_metadata
    usage = {"input": getattr(meta, "prompt_token_count", 0) or 0,
             "output": (getattr(meta, "candidates_token_count", 0) or 0)
                       + (getattr(meta, "thoughts_token_count", 0) or 0)}
    return parse_response(response.text, bank), usage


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
        "steps": [{"do": s["do"], "skills": list(dict.fromkeys(s["skills"]))} for s in data["steps"]],
        "answer": data["answer"],
        "ai": {"model": model_name(), "check": status, "computed": computed,
               "scope_note": str(data.get("scope_note", "")).strip()},
    }

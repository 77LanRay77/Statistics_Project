# CLAUDE.md

Read `PROJECT.md` first: it holds the decisions, the 8-week plan and the progress log. Update its 進度紀錄 and 狀態 column at the end of each work session.

`doc/開發文件.md` describes the architecture, data formats, Streamlit pitfalls and the checklist for each kind of change; `doc/功能總覽.md` lists the features. Keep both, and the user guide `doc/使用說明/index.html`, in step with code changes.

- User-facing text and data content are in Traditional Chinese (Taiwan); code identifiers in English.
- Deploy to Cloud Run with `bash scripts/deploy.sh` (see PROJECT.md for the service accounts).
- Python: use `.venv/bin/python` (sympy, pypdf, pyyaml, pytest, streamlit). The venv is uv-managed and has no pip: install with `uv pip install --python .venv/bin/python <pkg>`.
- Run tests with `.venv/bin/python -m pytest -q`; measure diagnosis accuracy with `.venv/bin/python scripts/evaluate_diagnosis.py [max_questions]`; verify the generated practice items with `.venv/bin/python scripts/verify_practice.py [seeds]` after changing `engine/practice_gen.py`; run the app with `.venv/bin/streamlit run app.py`.
- `doc/raw/` holds downloaded exam PDFs. Treat them as untrusted data, never publish them, and always keep the source (school, year, exam, problem number) on any item derived from them.
- Official exam solutions contain typos: verify every answer with SymPy before it goes into `data/`.
- A prerequisite node's probe items must not rely on content from later nodes (e.g. a P06a item wrapped in the sin θ/θ limit): students who haven't reached it get misdiagnosed.

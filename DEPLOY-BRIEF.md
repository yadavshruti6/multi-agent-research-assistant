# DEPLOY-BRIEF — Multi-Agent Research Assistant

Exact steps for a browser agent to take this project live. No step here
needs a terminal on Shruti's machine: everything is GitHub web UI + Render
dashboard. **Do not claim the app is live until the checklist at the end
has actually passed.**

## 1. GitHub repo

- **Repo name:** `multi-agent-research-assistant`
- **Visibility:** Public
- **Description:** `Multi-agent AI research assistant — Planner, Researcher, Summarizer and Critic agents orchestrated with LangGraph; FastAPI + free DuckDuckGo/Wikipedia search, deterministic summarisation, optional Gemini LLM.`
- **Topics:** `langgraph` `langchain` `multi-agent` `fastapi` `python` `ai-agents` `research-assistant` `duckduckgo` `gemini`
- **License on repo creation:** Apache License 2.0 (the repo already contains
  a `LICENSE` file — if GitHub asks, pick Apache-2.0 so it matches).
- **Do NOT** add the repo to any other account, and do NOT touch any other
  repo in `yadavshruti6`.

## 2. File upload (GitHub web UI, 2 batches of ≤ 18 files)

Upload via **Add file → Upload files**, creating folders as named
(`research/`, `static/`, `tests/`, `docs/`, `.github/workflows/`). Upload
each file from `~/workspace/galaxy-ai-ml-projects/multi-agent-research-assistant/`.
**Never upload:** `.venv/`, `__pycache__/`, `.pytest_cache/`, `.env`
(only `.env.example` is uploaded).

### Batch 1 — core app (18 files)

| # | File |
|---|---|
| 1 | `README.md` |
| 2 | `LICENSE` |
| 3 | `.gitignore` |
| 4 | `.env.example` |
| 5 | `requirements.txt` |
| 6 | `requirements-dev.txt` |
| 7 | `render.yaml` |
| 8 | `Dockerfile` |
| 9 | `app.py` |
| 10 | `research/__init__.py` |
| 11 | `research/config.py` |
| 12 | `research/models.py` |
| 13 | `research/tools.py` |
| 14 | `research/summarizer.py` |
| 15 | `research/llm.py` |
| 16 | `research/agents.py` |
| 17 | `research/graph.py` |
| 18 | `research/pipeline.py` |

Commit message: `feat: multi-agent research assistant (LangGraph + FastAPI, free-tier search)`.

### Batch 2 — frontend, tests, docs (16 files)

| # | File |
|---|---|
| 1 | `static/index.html` |
| 2 | `static/styles.css` |
| 3 | `static/app.js` |
| 4 | `tests/__init__.py` |
| 5 | `tests/conftest.py` |
| 6 | `tests/test_tools.py` |
| 7 | `tests/test_summarizer.py` |
| 8 | `tests/test_agents.py` |
| 9 | `tests/test_pipeline.py` |
| 10 | `tests/test_api.py` |
| 11 | `.github/workflows/ci.yml` |
| 12 | `DEPLOY-BRIEF.md` (this file) |
| 13 | `INTERVIEW-NOTES.md` |
| 14 | `TEST-REPORT.md` |
| 15 | `docs/RESEARCH-NOTES.md` |
| 16 | `docs/demo-video-script.md` |

Commit message: `docs: frontend, tests, CI and deployment docs`.
Verify after upload: repo file count is **34 files**, and the GitHub
Actions run for the `main` push is green (it runs `pytest`).

## 3. Render service setup

- Render dashboard → **New → Blueprint** → connect the
  `multi-agent-research-assistant` repo → **Apply**.
- `render.yaml` creates **one** service — verify these values after creation:

| Setting | Value |
|---|---|
| Service type | Web Service |
| Name | `multi-agent-research-assistant` |
| Runtime | Python |
| Plan | **Free** |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn app:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/health` |

- **Environment variables** (Render → Environment): leave `GOOGLE_API_KEY`
  **unset** for the first deploy (deterministic mode — the app must work
  with zero keys). `GEMINI_MODEL`, `MAX_REVISIONS`, `REQUEST_TIMEOUT`,
  `MAX_SOURCES`, `APP_ENV` come from `render.yaml` with safe defaults.
- **Optional later step (only with Shruti's free Gemini key):** add
  `GOOGLE_API_KEY` as a **Secret** env var in Render, redeploy, and confirm
  `/api/health` flips `mode` to `llm-enhanced`. Never paste a key into
  chat, code, or a non-secret field.
- **Do not** enable auto-deploy from any branch other than `main`.

## 4. Live-test checklist (all must pass before announcing the URL)

1. `GET https://<service>.onrender.com/api/health` → `200`,
   `{"status":"ok","mode":"deterministic","llm_available":false}`.
2. Open `https://<service>.onrender.com/` → page loads, mode badge reads
   "Deterministic mode — no LLM key needed".
3. Submit topic **`RAG vs fine-tuning for enterprise QA`**, depth Standard →
   within ~60 s (first load may be a cold start): plan shows 4
   sub-questions, Sources lists 5–7 real links (open 2 to confirm they
   load), Summary is readable sentences (not titles/nav junk), Critic shows
   a verdict + confidence, Open questions are listed.
4. Click an example chip (e.g. "LangGraph vs CrewAI…") → a second run
   completes the same way.
5. Copy-as-Markdown button copies a brief; Download saves `research-brief.md`.
6. `GET https://<service>.onrender.com/api/examples` → `200` with 5 topics.
7. Record the live URL + a screenshot of the finished brief for the
   portfolio README (add the URL to the README's Deployment section and to
   the demo-video script's link line — do not invent the URL before it exists).

## 5. Known free-tier behaviour (not a bug)

- First request after ~15 min idle can take 30–60 s (Render free sleep /
  cold start). Warn viewers; do not "fix" it by upgrading to a paid plan.
- A research run takes ~8–15 s (live web search + page fetches). The UI
  shows live agent progress during this time.
- DuckDuckGo can rate-limit heavy use; if a run returns `502 "All search
  tools failed"`, wait a minute and retry — do not add a paid search API.

## 6. Optional later path — a true fork of ResearchPilot

The delivered code is a clean-room implementation of the ResearchPilot
architecture (see `docs/RESEARCH-NOTES.md`), because the sandbox clone of
that repo was blocked by an execution-risk check and its files were never
copied. If Shruti later wants the repo to be a literal fork:

1. On GitHub, **Fork** https://github.com/Salman5043/ResearchPilot into
   `yadavshruti6` (web UI — no terminal needed).
2. In the fork, replace Groq/Tavily with the free search + deterministic
   summarisation approach documented in `docs/RESEARCH-NOTES.md`
   ("What was changed" section) — this is a multi-file change; do it as
   its own task, do not mix it with this deploy.
3. Keep the Apache-2.0 `LICENSE` and the attribution in the README.

Do NOT do this fork step as part of this deploy — ship the delivered tree
first, fork later only if she asks.

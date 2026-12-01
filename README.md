# Multi-Agent Research Assistant
**Live demo:** https://multi-agent-research-assistant-t9yn.onrender.com

Four specialised AI agents — **Planner**, **Researcher**, **Summarizer** and
**Critic** — orchestrated as a LangGraph state graph. Ask a research question,
watch the agents hand work to each other live, and get a cited, structured
brief: plan → sources → summary → open questions.

**Runs with no API key and no payment.** Research uses free DuckDuckGo web
search + Wikipedia, and summarisation is deterministic extractive
summarisation (sentences scored against your question, taken from fetched
pages — never hallucinated). An optional Google Gemini free-tier LLM node
polishes the plan and summary when `GOOGLE_API_KEY` is set; without it the
app is fully functional and says so in the UI.

> **Customised by Shruti Yadav** (B.Tech ECE, IIIT Kota, 2027) · Architecture
> inspired by [ResearchPilot](https://github.com/Salman5043/ResearchPilot)
> by Salman5043 (Apache-2.0) — see [Attribution](#attribution) and
> [`docs/RESEARCH-NOTES.md`](docs/RESEARCH-NOTES.md). This implementation was
> written fresh for this project following that architecture; it is not a
> copy of the original repository's files.

## Features

- **4-agent workflow with visible handoffs** — Planner decomposes the topic
  into 3–5 sub-questions (comparison topics like "RAG vs fine-tuning" get a
  dedicated contrast plan); Researcher searches and reads pages; Summarizer
  writes cited sections; Critic checks citations/coverage and triggers one
  controlled revision pass when needed.
- **Structured outputs (Pydantic)** — every run returns a typed
  `ResearchResult`: plan, sources with stable `[S1]…[S7]` citation ids,
  findings, summary, sections, critique (verdict + confidence), open
  questions, and a per-agent trace with timings. The UI renders each part
  separately; nothing is a free-text blob.
- **Real sources, real URLs** — DuckDuckGo search (library first, lite-HTML
  fallback) + Wikipedia API, with a topic-relevance filter that drops
  dictionary/lyrics junk, a global source cap, and page fetching with
  boilerplate stripping. Summaries are built only from fetched content.
- **Live progress (SSE)** — `POST /api/research/stream` streams
  Planner → Researcher → Summarizer → Critic events, then the final result.
- **Honest mode badge** — the UI shows "Deterministic mode — no LLM key
  needed" or "LLM-enhanced mode (Gemini)" depending on configuration.
  The app never pretends deterministic output is LLM output.
- **Copy / download** — export any brief as Markdown.
- **Tests + CI** — 35 pytest tests (agents, tools with mocked HTTP, pipeline,
  API incl. error cases); GitHub Actions runs them on every push to `main`.

## Tech stack

| Layer | Technology |
| --- | --- |
| Orchestration | LangGraph `StateGraph` (nodes + conditional revision edge) |
| Agents / LLM | LangChain-style agent functions; optional Gemini via REST (`GOOGLE_API_KEY`) |
| API | FastAPI, Pydantic v2, Server-Sent Events |
| Search tools | DuckDuckGo (`duckduckgo-search` + lite-HTML fallback), Wikipedia REST API |
| Summarisation | Deterministic extractive (term-overlap scoring, title-case + boilerplate guards) |
| Frontend | Static HTML/CSS/JS served by the same FastAPI service (one deployable) |
| Deploy | Render free web service (`render.yaml`); Dockerfile included |
| Tests | pytest, mocked HTTP (no network in tests) |

## Architecture

```
User topic
    │
    ▼
┌─────────┐   sub-questions + keyword search queries
│ Planner │────────────────────────────────┐
└────┬────┘                                  │
     ▼                                       │
┌────────────┐  DuckDuckGo + Wikipedia,      │
│ Researcher │  relevance filter, fetch top  │
└────┬───────┘  pages, extract key points    │
     ▼                                       │
┌────────────┐  cited sections, deduped      │
│ Summarizer │  sentences, [S#] citations   │
└────┬───────┘                                │
     ▼                                       │
┌────────┐   verdict: accept → END           │
│ Critic │   verdict: revise → Researcher    │
└────────┘   (max 1 revision) → Summarizer → Critic → END
```

State is one typed dict flowing through the graph; each node appends a trace
step (`agent`, `action`, `detail`, `duration_ms`). If `langgraph` is ever
unavailable, the pipeline falls back to a sequential orchestrator running
the same agents in the same order (documented in `research/graph.py`).

## Quick start (local)

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env             # optional — only to set GOOGLE_API_KEY
uvicorn app:app --reload
```

Open http://127.0.0.1:8000 — try **"RAG vs fine-tuning for enterprise QA"**.

## Environment variables

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `GOOGLE_API_KEY` | No | — | Free-tier Gemini key; enables the optional LLM polish step. Without it the app runs in deterministic mode. |
| `GEMINI_MODEL` | No | `gemini-2.5-flash` | Gemini model for the optional LLM node |
| `MAX_REVISIONS` | No | `1` | Max Critic-driven revision passes |
| `REQUEST_TIMEOUT` | No | `15` | Seconds per web request |
| `MAX_SOURCES` | No | `5` | Max web sources per run (+ up to 2 Wikipedia) |
| `APP_ENV` | No | `development` | Environment label shown in `/api/health` |

Get a free Gemini key at https://aistudio.google.com/apikey — never commit it.

## API

| Endpoint | Description |
| --- | --- |
| `GET /` | Single-page UI |
| `GET /api/health` | `{"status","version","mode","llm_available",...}` |
| `GET /api/examples` | Example topics |
| `POST /api/research` | `{"topic","max_sources","depth"}` → full `ResearchResult` JSON |
| `POST /api/research/stream` | Same, as SSE: `progress` events + final `result` |

`depth`: `quick` (3 sub-questions), `standard` (4), `deep` (5).
Validation errors return `422`; a run where all search tools fail returns
`502` with an explanation instead of an empty report.

## Deployment (Render, free tier)

One web service, no other infrastructure:

1. Push this repo to GitHub.
2. Render → **New → Blueprint** → select the repo (`render.yaml` supplies
   build/start commands and the health check).
3. Optionally set `GOOGLE_API_KEY` as a secret env var (leave unset for
   deterministic mode).
4. Deploy, then verify `https://<your-service>.onrender.com/api/health`.

Free-tier note: the service sleeps after inactivity, so the first request
after idle can take ~30–60 s (cold start). This is a portfolio/demo
deployment, not a latency-sensitive production service. Full step-by-step
instructions (including the GitHub upload batches) are in
[`DEPLOY-BRIEF.md`](DEPLOY-BRIEF.md).

## Testing

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest tests/ -q
```

35 tests, all offline (HTTP mocked): tool parsing (DuckDuckGo lite HTML,
Wikipedia API, dedupe, fetch stripping), agent behaviour (planning,
relevance filter, citation rules, critic verdicts), the LangGraph pipeline,
and API endpoints including validation errors and the SSE stream.
Live end-to-end results (real search, real URLs, measured timings) are
recorded in [`TEST-REPORT.md`](TEST-REPORT.md).

## Measured results (local, 1 Dec 2026)

These are the only performance numbers claimed for this project — all
measured locally, not estimated:

| Check | Result |
| --- | --- |
| pytest | **35 passed** (0.63 s) |
| Live research, "RAG vs fine-tuning for enterprise QA" (standard, 5 sources) | HTTP 200, **7 relevant sources** (all real URLs), 4 sub-questions, 4 findings, 4 cited sections, Critic `accept` @ 0.95 confidence, **7.9–8.3 s** |
| Live SSE stream, "LangGraph vs CrewAI…" (quick) | 4 progress events + result, 7 sources, **4.6 s** |
| Duplicate sentences across summary + sections | **0** (after dedupe fixes; see TEST-REPORT) |

## Limitations (read before demoing)

- **No LLM key = extractive summaries.** The summary is assembled from
  sentences in fetched pages. It is accurate and cited, but reads like a
  briefing, not like GPT-written prose. That is the honest trade-off for ₹0.
- **Search quality depends on DuckDuckGo.** The relevance filter removes
  obvious junk, but a niche topic can still return thin sources; the Critic
  then says so (low confidence, open questions) instead of inventing content.
- **Occasional heading fragments** from fetched pages can slip into a point
  (e.g. a table-of-contents line glued to a sentence). Rare; flagged in
  TEST-REPORT.
- **Free Render sleeps.** First load after idle is slow (cold start).

## Attribution

- Architecture inspired by **ResearchPilot** by Salman5043 —
  https://github.com/Salman5043/ResearchPilot — **Apache License 2.0**.
  Its Planner → Research → Evidence → Critic → Revision design, FastAPI +
  static-UI single-service shape, and Render free-tier approach informed
  this project. The code here was written fresh for this project; no files
  were copied from that repository.
- Built with LangGraph / LangChain (MIT), FastAPI (MIT), DuckDuckGo and
  Wikipedia (free, no-key APIs).

## License

Apache License 2.0 — see [`LICENSE`](LICENSE).

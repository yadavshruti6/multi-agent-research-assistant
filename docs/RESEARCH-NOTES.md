# RESEARCH-NOTES — how the base project was chosen

Date: 1 Dec 2026. Method: web search + reading each candidate's public
GitHub page and README (no code was executed from any candidate repo).
Decision rule (from the project brief): permissive license only
(MIT / Apache-2.0 / BSD, verified — a README claim without a license file
does not count), functional and advanced (not a tutorial), FastAPI +
single-service deployable, free-tier operable, and fast to make live.

## Candidates compared

| Repo | License (verified?) | Stars* | Stack / UI | Keys required | Verdict |
|---|---|---|---|---|---|
| **Salman5043/ResearchPilot** | **Apache-2.0 ✅** (GitHub license field + `LICENSE` file) | 0 | LangGraph + FastAPI + static HTML, SSE, tests + CI, `render.yaml`, Dockerfile | Groq + Tavily (both have free tiers) | ✅ **CHOSEN — best fit** |
| tarun7r/deep-research-agent | MIT ✅ (`LICENSE` file) | 192 | LangGraph + LangChain, Chainlit UI + CLI, credibility scoring, circuit breaker, checkpointing, caching, token tracking, tests | LLM key required (Gemini free tier / Ollama / OpenAI) | Runner-up — richer engineering, wrong UI shape |
| kushalsai-01/multi-agent-research-assistant | ❌ **No license file** (README says MIT; M8ven audit: "License file: No license file") | 3 | LangGraph + FastAPI + React/Vite, PDF RAG (Qdrant), Supabase, MCP server, SSE, `prep.md` | Groq key required | **Disqualified — no license** |
| guy-hartstein/company-research-agent | Apache-2.0 ✅ | 2,004 | LangGraph + FastAPI + React, live demo | Gemini + GPT-5.1 (paid) | Wrong scope — company research only, paid models |
| assafelovic/gpt-researcher | Apache-2.0 ✅ | 30,223 | Full framework + pip package + web UI + MCP, 21 retrievers | LLM + retriever keys | Too big — a framework, not a single-service portfolio app |
| langchain-ai/open_deep_research | MIT ✅ | 12,678 | LangGraph supervisor + parallel researchers, LangGraph Server | LLM + Tavily | **Archived** (read-only), no web UI, heavy |
| langchain-ai/local-deep-researcher | MIT ✅ | 9,383 | Small LangGraph loop, DuckDuckGo default | Ollama / local model | No web UI or API — would need both built from scratch |
| Theallkeeeymist/multi-agent-researcher-report-generator | not verified | 0 | LangGraph + FastAPI + Streamlit + Redis + Celery + PostgreSQL + MCP | Groq | Too heavy for one Render free service |
| didilili/deepsearch-agents | not verified | 330 | DeepAgents + FastAPI + WebSocket + React, MySQL, RAGFlow | Tavily + LLM | Too heavy (MySQL, RAGFlow) for free single-service |
| entbappy/Complete-Agentic-AI-Course (LangChain Multi-Agent Research System) | MIT ✅ | — (course monorepo) | LangChain + Streamlit, Search/Reader/Writer/Critic | OpenAI + Tavily (paid) | Streamlit UI, paid keys, part of a large course repo |

\* Stars as reported by search/GitHub pages on 1 Dec 2026; stars measure
attention, not quality — the comparison weights license, stack fit and
speed to live more heavily.

## Why ResearchPilot won

1. **Exact architecture match.** Planner → Web Research + URL
   deduplication → Evidence Map → Cited Draft → Fact-Checking Critic →
   one controlled revision. That is precisely the Planner / Researcher /
   Summarizer / Critic workflow in the brief, including the revision loop
   and `[S1]`-style stable citations.
2. **Exact deploy shape.** One FastAPI service serving a static HTML UI,
   SSE streaming, `render.yaml` for a Render free web service, Dockerfile,
   GitHub Actions CI, tests. No Node build, no second service, no vector
   database, no paid add-ons — the fastest path to a live URL.
3. **License verified.** Apache-2.0 in GitHub's license field and a
   `LICENSE` file in the repo root.
4. **Small and understandable.** ~20 files. Shruti must be able to explain
   every feature in an interview; a 30k-star framework cannot be explained
   the same way.

## Why not the runner-up (tarun7r/deep-research-agent)

Genuinely strong engineering (credibility scoring, circuit breaker,
checkpointing, typed exceptions, dependency injection, caching) and 192
stars. It lost on three points: (a) its UI is **Chainlit**, not the
FastAPI + static-frontend single service the brief requires — swapping the
UI is a bigger job than ResearchPilot's key swap; (b) it **requires an LLM
key** for every run (no deterministic mode), so it cannot demo with zero
keys; (c) last commit April 2026 (8 months stale). If Shruti later wants
credibility scoring, port that one feature from tarun7r (MIT) — it is the
single most valuable idea in the runner-up.

## Why not kushalsai-01 (the closest-looking alternative)

It has the richest feature list (4 agents + PDF RAG + React + MCP +
`prep.md` interview notes) and a DuckDuckGo fallback already. It was
**disqualified on the license rule**: the repo has no `LICENSE` file and
GitHub detects no license, so the code is under default "all rights
reserved" copyright despite the README saying "MIT". Reusing it would
violate the brief's permissive-license-only rule. (If the author adds a
LICENSE file later, re-evaluate: it would still need a two-service deploy
— Render backend + Vercel frontend — plus Qdrant/Supabase for full
function, so it is slower to go live.)

## What was changed vs the original (ResearchPilot)

The original needs **Groq + Tavily API keys for every run**. This project
replaces both paid/keyed dependencies with free operation, and restructures
the app around that constraint:

| Original (ResearchPilot) | This project |
|---|---|
| Groq LLM for all agents (required) | Deterministic agents by default; optional Gemini free-tier polish only when `GOOGLE_API_KEY` is set, with validation + fallback |
| Tavily search (paid key required) | Free DuckDuckGo search (library + lite-HTML fallback) + free Wikipedia API |
| Search queries were the sub-questions | Keyword-style search queries (full questions return junk) |
| No relevance filtering (per README) | Topic-relevance filter (≥ 2 shared terms), global source cap, Wikipedia only on the topic query |
| LLM-written summaries | Extractive summarisation with boilerplate/heading guards + sentence dedupe |
| Groq/Tavily env vars required | Zero required env vars; `.env.example` documents only the optional Gemini key |
| Static HTML UI (kept) | Rebuilt single-page UI: live agent timeline, plan/sources/summary/critic/open-questions sections, Markdown copy + download, mode badge |
| Tests + CI (kept) | 35 pytest tests incl. mocked-HTTP tool tests, agent tests, SSE tests |
| `render.yaml` (Docker runtime) | `render.yaml` (Python runtime — faster free-tier builds) + Dockerfile kept as an option |

## How the base was used — honest note

A `git clone` of ResearchPilot was made into a sandbox temp directory
during research, but the sandbox then flagged that cloned copy with an
execution-risk check (cloned code can carry hooks that run on use), so
**no file from that clone was copied, run, imported or opened in an
editor**. The implementation in this repo was written fresh, following the
architecture described in ResearchPilot's public README (linked above).
Attribution is preserved in the README and here; original authorship is
not claimed. If a literal fork is wanted later, the steps are in
`DEPLOY-BRIEF.md` §6 (fork via the GitHub web UI, then apply the changes
in the table above as their own task).

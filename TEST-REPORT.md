# TEST-REPORT — Multi-Agent Research Assistant

Tested locally on 1 Dec 2026 (Asia/Calcutta) in this sandbox:
Python 3.12.3, venv `/tmp/mara-venv` (test-only, not part of the deliverable),
no LLM key set (`GOOGLE_API_KEY` unset → deterministic mode throughout).

## 1. Unit + API tests (offline, mocked HTTP)

**Command**

```bash
cd ~/workspace/galaxy-ai-ml-projects/multi-agent-research-assistant
/tmp/mara-venv/bin/python -m pytest tests/ -q
```

**Result: 35 passed, 0 failed** (final run: `35 passed in 0.63s`).

| File | Tests | What is covered |
|---|---|---|
| `tests/test_tools.py` | 8 | DuckDuckGo lite-HTML parsing (real-URL decoding), Wikipedia API parsing, dedupe + `[S#]` ids, fetch text stripping scripts/styles, empty-on-error behaviour, web+Wikipedia merge |
| `tests/test_summarizer.py` | 3 | Nav/byline boilerplate removal, body sentences preferred over titles, empty input |
| `tests/test_agents.py` | 13 | Planner question counts (quick 3 / standard 4 / deep 5), comparison-topic plan, keyword-style search queries, relevance filter (dictionary + lyrics pages dropped), Researcher collection + empty-search behaviour, Summarizer citations, LLM-without-citations fallback, Critic accept/revise verdicts |
| `tests/test_pipeline.py` | 4 | LangGraph compiles, mocked end-to-end run (4 agents in trace order, structured result validates), invalid topic/depth rejected, all-tools-failed raises `RuntimeError` |
| `tests/test_api.py` | 7 | Health (deterministic mode), index HTML, examples, `POST /api/research` 200 + structured body, 422 on short topic / bad depth, SSE stream emits progress → result, invalid stream body yields an error event |

## 2. Live end-to-end (real network, real search)

**Setup**

```bash
/tmp/mara-venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8000
curl -s http://127.0.0.1:8000/api/health
# {"status":"ok","version":"1.0.0","mode":"deterministic","llm_available":false,"llm_model":null,"env":"development"}
curl -s http://127.0.0.1:8000/api/examples   # 200, 5 topics
curl -s http://127.0.0.1:8000/                # 200, HTML page
```

**Main run**

```bash
curl -s -X POST http://127.0.0.1:8000/api/research \
  -H 'Content-Type: application/json' \
  -d '{"topic":"RAG vs fine-tuning for enterprise QA","max_sources":5,"depth":"standard"}'
```

**Result: HTTP 200 in 7.9–8.3 s** (three runs: 7.25 s, 7.92 s, 8.32 s;
an earlier unoptimised run took 15.99 s). Verified in the response:

- 4 sub-questions, all natural ("What is RAG and how does it work?",
  "What is fine-tuning and how does it work?", "How do RAG and
  fine-tuning differ on accuracy, cost, latency and maintenance?",
  "When should a team choose RAG over fine-tuning, and vice versa?").
- **7 sources, all real, relevant URLs**, e.g.
  `databricks.com/blog/rag-vs-fine-tuning`,
  `redhat.com/en/topics/ai/rag-vs-fine-tuning`,
  `en.wikipedia.org/wiki/Large_language_model`,
  `geeksforgeeks.org/deep-learning/what-is-fine-tuning/`. No dictionary,
  lyrics or dead links. (First run before the relevance filter: 13 sources
  including Merriam-Webster "FINE", Cambridge dictionary and a YouTube
  lyrics video — see §4.)
- Summary = real sentences from fetched pages (e.g. "A hybrid approach
  combining both RAG and fine tuning typically outperforms either method
  alone…"). **0 duplicate sentences** across summary + sections in the
  final run (checked programmatically).
- 4 sections, all citing `[S1]–[S7]` (citations spread across sources,
  not only S1/S2).
- Critic: `accept`, confidence `0.95`, no issues; 2 open questions listed.
- Trace: Planner 0 ms → Researcher ~8 s → Summarizer 0 ms → Critic 0 ms,
  0 revisions.

**SSE stream run**

```bash
curl -s -N -X POST http://127.0.0.1:8000/api/research/stream \
  -H 'Content-Type: application/json' \
  -d '{"topic":"LangGraph vs CrewAI for multi-agent systems","max_sources":5,"depth":"quick"}'
```

**Result: HTTP 200** — events `progress/Planner → progress/Researcher →
progress/Summarizer → progress/Critic → result`; result topic correct,
7 sources, mode `deterministic`, **4.58 s**.

## 3. Environment / dependency checks performed

- `langgraph` **1.2.24** installs and imports; `StateGraph` compiles and
  `invoke()` runs (covered by `test_graph_builds_and_compiles` and the
  live runs above).
- `duckduckgo-search` **8.1.1** installs, but its `DDGS.text()` backend
  fails in this sandbox (Bing DNS error: "no connections available").
  The **lite-HTML fallback was verified live** (`lite.duckduckgo.com`
  returns 200 with parseable results) — this is the path the live runs
  actually used.
- Wikipedia API verified live: `en.wikipedia.org/w/api.php` → 200 with
  real search hits.
- `fastapi 0.165.0`, `uvicorn 0.55.0`, `pydantic 2.14.4`,
  `requests 2.34.2` — all as pinned in `requirements.txt`.

## 4. Bugs found by live testing (all fixed, with regression tests)

| # | Bug found live | Fix | Regression test |
|---|---|---|---|
| 1 | Planner produced "What is fine-tuning **for enterprise QA**?" (purpose clause glued to the compared item) | Comparison splitter keeps only the head of each side | `test_planner_comparison_topic_produces_five_questions` |
| 2 | Full questions as search queries returned dictionary/lyrics junk; 13 sources accumulated | Keyword-style search queries; Wikipedia only on the topic query; global cap `max_sources + 2`; topic-relevance filter (≥ 2 shared terms) | `test_planner_search_queries_are_keyword_style`, `test_relevance_filter_drops_dictionary_and_lyrics_pages` |
| 3 | Summary was page titles + nav junk ("Skip to main content", "Published By: Dhruv Jain…") | Junk-phrase filter, `|` splitting, Title-Case heading penalty in the scorer | `test_split_sentences_drops_nav_and_byline_boilerplate`, `test_extractive_summary_prefers_body_sentences_over_titles` |
| 4 | Every section cited only S1/S2 | Two-pass point collection (1 point per source, then a 2nd) + cross-question sentence exclusion | covered by mocked end-to-end test asserting varied `source_ids` |
| 5 | Sentences repeated across summary and sections; one section printed "No evidence was retrieved" while evidence existed | Corpus dedupe, summary-first `used` set, per-section fallback to its finding's first point instead of the false "No evidence" line | final live run: 0 duplicate sentences, no "No evidence" |

## 5. What is NOT yet verified

- **Live deployment (Render).** No browser access in this sandbox; the
  Render steps in `DEPLOY-BRIEF.md` are written from `render.yaml` and
  the README of the original project, but the service has not been
  created and no `.onrender.com` URL exists. Do not claim otherwise.
- **Gemini LLM node.** No API key was available, so `GeminiClient` and
  the LLM polish/validation paths were never executed live. They are
  covered only by a mocked test (`test_summarizer_llm_output_without_citations_is_rejected`).
  First live check after deploy: set a free Gemini key in Render and
  confirm `/api/health` reports `llm-enhanced`.
- **GitHub Actions CI.** The workflow file is included but has never run
  (repo does not exist yet). First push must be checked green.
- **Cold-start latency on Render free tier.** Stated from Render's
  documented free-tier behaviour, not measured.
- **Second topic diversity.** Only two topics were run live end-to-end
  ("RAG vs fine-tuning…", "LangGraph vs CrewAI…"). Behaviour on very
  niche topics (thin sources → Critic low confidence) is by design but
  not live-verified.

## 6. Known minor issues (kept, not hidden)

- A heading fragment from a fetched page can occasionally glue onto a
  sentence (seen once: "What RAG and fine-tuning each actually do
  Retrieval-augmented generation controls what facts a model uses.").
  Rare; the sentence is still true to the source.
- Citation diversity depends on fetched pages: if only 2 pages fetch
  successfully, sections cite mainly those two. The Critic does not
  penalise this; it is visible in the trace.
- A standard run takes ~8 s locally; on Render free tier with a cold
  start, the first run of the day will be slower.

# INTERVIEW-NOTES — Multi-Agent Research Assistant

What Shruti must be able to explain about this project in an interview.
Read this file, then run the app once and click through a research run
before any interview — every answer below maps to something visible in the
UI or the code.

## The one-line pitch

> "A four-agent research assistant: a Planner breaks a question into
> sub-questions, a Researcher searches the live web and reads pages, a
> Summarizer writes a cited brief, and a Critic checks the citations and
> sends weak work back for one revision — all orchestrated as a LangGraph
> state graph, running free with no API key."

## The four agents (know each one's input → output)

| Agent | Input | Output | Where in code |
|---|---|---|---|
| **Planner** | Topic string + depth | `ResearchPlan`: 3–5 sub-questions + keyword search queries + rationale | `research/agents.py::plan_topic` |
| **Researcher** | Plan | Sources (`[S1]…`, title, real URL, snippet, fetched text) + `Finding`s per sub-question | `research/agents.py::research_plan` |
| **Summarizer** | Findings + sources | Summary + 4 sections (Overview, Key findings, Trade-offs, Practical guidance), every section citing `[S#]` ids | `research/agents.py::summarize` |
| **Critic** | Findings + sources + sections + summary | `Critique`: issues, missing angles, confidence 0–1, verdict `accept`/`revise`, open questions | `research/agents.py::critique` |

Key detail: the Planner writes **keyword search queries**, not the questions
themselves — "RAG how it works", not "What is RAG and how does it work?".
Full questions as search queries return dictionary definitions and junk;
keywords return articles. That is a real debugging story from building this
(see TEST-REPORT).

## Orchestration — the LangGraph graph

- The graph is a `StateGraph` with one typed state dict
  (`research/graph.py::ResearchState`): topic, plan, sources, findings,
  summary, sections, critique, revision count, trace.
- Nodes: `planner → researcher → summarizer → critic`. After the Critic,
  a **conditional edge** routes on the verdict: `revise` (and revisions < 1)
  → researcher again → summarizer → critic; otherwise → END.
- Each node appends a trace step with its duration — that is what the UI's
  live timeline shows.
- If `langgraph` is ever missing, `research/pipeline.py` falls back to a
  sequential orchestrator running the same agents in the same order.
  The graph is used as an **explicit state machine**, not as a black-box
  LLM framework — the nodes are deterministic functions.

## Tool calling (what the Researcher actually calls)

1. **DuckDuckGo web search** — the `duckduckgo-search` library first; if
   its backend is unreachable, a fallback scrapes `lite.duckduckgo.com`
   HTML with plain `requests` and decodes the `uddg` redirect parameter to
   recover the real destination URL. No API key, no payment.
2. **Wikipedia API** — MediaWiki search, used for the main topic query only.
3. **Page fetching** — `requests` + a standard-library HTML parser that
   skips `script`/`style`/`nav` and returns readable text (max ~6000 chars).

Then two quality gates that are worth mentioning unprompted:
- **Relevance filter**: a web result is kept only if its title/snippet
  shares ≥ 2 meaningful terms with the topic (prefix-tolerant, so
  "database" matches "databases"). This is what kills dictionary pages for
  the word "fine" and song lyrics.
- **Global cap**: at most `max_sources + 2` sources total, so four queries
  cannot accumulate 13 sources.

## Structured outputs (Pydantic)

All agent outputs are Pydantic models (`research/models.py`):
`ResearchPlan`, `Source`, `Finding`, `SummarySection`, `Critique`,
`ResearchResult`. If an agent produces something that does not validate,
the run fails loudly instead of rendering garbage. The API returns the
same typed object the UI renders — plan, sources, summary, sections,
critique, open questions, trace — so the frontend never parses free text.

## What is deterministic vs what is LLM

- **Deterministic (default, no key):** planning (rule-based decomposition,
  with a special comparison template for "A vs B" topics), search,
  fetching, extractive summarisation (sentences scored by query-term
  overlap, with a penalty for Title-Case headings and a junk-phrase filter
  for nav/cookie/byline boilerplate), and the Critic (rule-based checks).
- **LLM (optional):** if `GOOGLE_API_KEY` is set (free Gemini tier), the
  Planner may refine sub-questions and the Summarizer may rewrite sections
  in fluent prose. LLM output is **validated** before use: the rewritten
  summary must cite at least one real `[S#]` id that exists in the sources,
  otherwise the deterministic version is kept. The UI badge always shows
  which mode is active.
- **Never say** the deterministic mode is "LLM-powered" or "AI-written".
  Say: "extractive summarisation over fetched sources, with an optional
  Gemini polish step."

## How the summary stays honest

- Every summary sentence comes from a fetched page or a search snippet —
  the extractive scorer only selects sentences, never generates them.
- Sections carry `[S#]` citations; the Critic flags any section without
  one and any sub-question with no findings.
- If all search tools fail, the API returns `502` with an explanation
  instead of an empty or invented report.
- Known weakness to admit: the summary reads like a briefing, not like
  GPT prose, and occasionally a heading fragment from a fetched page slips
  into a point. The Critic's confidence score reflects thin evidence
  instead of hiding it.

## Likely interview questions (with short answers)

- **"Why LangGraph instead of a plain script?"** — The workflow has a
  loop (Critic → Researcher) and shared state with a visible trace. A
  graph makes the loop, the state and the handoffs explicit and testable;
  a script would hide them in nested calls. The fallback sequential
  orchestrator exists to prove the agents don't depend on the framework.
- **"Why not just call an LLM for everything?"** — Cost (₹0 budget, no
  paid keys) and verifiability: an LLM can cite a page it never fetched.
  Here every claim traces to a fetched URL, and the LLM (when present) is
  only a polish step whose output is validated.
- **"How do you handle a bad search result?"** — Relevance filter drops
  it; if a whole run finds nothing, the pipeline raises instead of
  fabricating; the Critic reports low confidence and open questions.
- **"What would you add next?"** — Source credibility scoring (like the
  runner-up repo in RESEARCH-NOTES), per-source fetch retries, and a
  second search backend (e.g. SearXNG) as another fallback.

## Files to open if asked to walk through code

1. `research/graph.py` — the graph, ~100 lines, the whole orchestration.
2. `research/agents.py` — the four agents.
3. `research/tools.py` — the DuckDuckGo lite fallback + relevance filter.
4. `research/summarizer.py` — the extractive scorer + heading penalty.
5. `app.py` — FastAPI + SSE streaming endpoint.

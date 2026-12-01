# Demo video script — Multi-Agent Research Assistant (2–4 min)

**Format:** screen recording of the deployed app + voiceover (Shruti's
voice). Captions on. No face cam needed. Record after the Render deploy
passes the checklist in `DEPLOY-BRIEF.md` §4.

**Links to show on screen at the end:** the live Render URL and the GitHub
repo URL — fill them in only after deploy; do not guess them while recording.

---

## 0:00–0:20 — Hook (show the finished brief first)

*[Screen: the app with a completed brief for "RAG vs fine-tuning for
enterprise QA" — plan, sources, summary, critic visible.]*

> "This is my Multi-Agent Research Assistant. I type one question, and four
> specialised AI agents research it for me — a Planner, a Researcher, a
> Summarizer and a Critic — and I get back a cited brief, not just an answer.
> It runs on LangGraph and FastAPI, and it works with no paid API key."

## 0:20–0:50 — The question (live run)

*[Screen: clear the topic box, type "LangGraph vs CrewAI for multi-agent
systems", depth Standard, click Research.]*

> "Let me run a fresh one. I ask about LangGraph versus CrewAI — something
> I actually wanted to understand before building this. Watch the timeline
> on the left: the Planner breaks the question into sub-questions first."

*[Timeline shows Planner → Researcher.]*

> "Then the Researcher searches the live web — DuckDuckGo and Wikipedia,
> both free — reads the pages, and pulls out evidence. No key, no payment."

## 0:50–1:40 — The result (scroll through each section)

*[Screen: scroll slowly through the finished brief.]*

> "Here is the plan it made — four sub-questions. Then the sources: real
> links, each with a stable ID like S1, S2, so every claim can be checked.
> The summary is built from sentences in those pages — nothing is invented.
> And the Critic reviewed its own work: verdict, confidence score, and the
> open questions it could not answer. That revision loop is my favourite
> part — if the Critic finds a gap, the Researcher goes back once."

*[Hover over two source links; click one to show it opens the real page.]*

## 1:40–2:20 — How it works (one architecture slide or repo view)

*[Screen: GitHub repo, open `research/graph.py` — or a simple diagram.]*

> "Under the hood it is a LangGraph state graph: four nodes, one shared
> state, and a conditional edge after the Critic that routes back to the
> Researcher when a revision is needed. Outputs are Pydantic models, so the
> API returns typed JSON and the frontend never parses free text. The
> summariser is deterministic extractive summarisation — sentence scoring,
> not generation — and there is an optional Gemini step if you add a free
> key. Without the key, everything still works."

## 2:20–2:50 — The honest part (say this — it builds trust)

*[Screen: the mode badge reading "Deterministic mode".]*

> "One honest note: without an LLM key the summary reads like a briefing,
> not like ChatGPT prose. That is the trade-off for running at zero cost —
> and the app says so on screen instead of pretending otherwise."

## 2:50–3:10 — Close

*[Screen: click "Copy as Markdown", then show the live URL + repo link.]*

> "I can copy the whole brief as Markdown, or download it. The code, the
> tests and the deployment are all on my GitHub, and the app is live on
> Render's free tier. Links in the description. Thanks for watching!"

---

## Recording checklist

- [ ] Deploy passes `DEPLOY-BRIEF.md` §4 first (never record against localhost).
- [ ] Run the "RAG vs fine-tuning" query once before recording so the demo
      topic is already warm (cold start makes the first run slow on Render free).
- [ ] Keep the run to one topic; do not switch topics mid-recording.
- [ ] Captions: auto-caption, then fix any misheard terms (LangGraph, RAG, Pydantic).
- [ ] Length: aim for ~3 minutes; cut pauses, keep the scrolling slow enough to read.
- [ ] Thumbnail: the finished brief with the four-agent timeline visible.

"""Pipeline: run one research job end to end.

Order: validate -> LangGraph (or sequential fallback) -> assemble the typed
``ResearchResult``. A ``progress`` callback receives ``(agent, action,
detail)`` tuples so the API can stream live updates to the UI.

Failure behaviour is explicit: bad input raises ValueError (HTTP 422), and
a run that retrieves zero sources raises RuntimeError (HTTP 502) instead of
returning an empty report dressed up as research.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from research import agents
from research.config import Settings, settings as default_settings
from research.llm import GeminiClient
from research.models import (
    Critique,
    Finding,
    ResearchPlan,
    ResearchResult,
    Source,
    SummarySection,
)

ProgressFn = Callable[[str, str, str], None]


def _assemble(topic: str, depth: str, state: dict, started: float,
              llm_used: bool) -> ResearchResult:
    plan = ResearchPlan(**state["plan"])
    sources = [Source(**s) for s in state["sources"]]
    findings = [Finding(**f) for f in state["findings"]]
    sections = [SummarySection(**s) for s in state["sections"]]
    critique = Critique(**state["critique"])
    return ResearchResult(
        topic=topic, plan=plan, sources=sources, findings=findings,
        summary=state.get("summary", ""), sections=sections,
        critique=critique, open_questions=critique.open_questions,
        mode="llm-enhanced" if llm_used else "deterministic",
        llm_used=llm_used, revisions=state.get("revision_count", 0),
        trace=state.get("trace", []),
        duration_seconds=round(time.time() - started, 2),
    )


def _run_sequential(topic: str, depth: str, max_sources: int,
                    settings: Settings, llm: GeminiClient | None,
                    progress: ProgressFn | None) -> dict:
    """Hand-rolled orchestrator used only if langgraph is unavailable."""
    trace: list[dict] = []

    def emit(agent: str, action: str, detail: str = "") -> None:
        if progress:
            progress(agent, action, detail)

    started = time.time()
    emit("Planner", "plan", "Decomposing topic")
    plan = agents.plan_topic(topic, depth, llm)
    trace.append(agents.timed("Planner", "plan", started,
                              f"{len(plan.sub_questions)} sub-questions"))
    started = time.time()
    emit("Researcher", "research", "Searching the web and Wikipedia")
    sources, findings = agents.research_plan(plan, max_sources=max_sources)
    trace.append(agents.timed("Researcher", "research", started,
                              f"{len(sources)} sources"))
    started = time.time()
    emit("Summarizer", "summarize", "Writing the cited summary")
    summary, sections = agents.summarize(topic, findings, sources, llm)
    trace.append(agents.timed("Summarizer", "summarize", started,
                              f"{len(sections)} sections"))
    started = time.time()
    emit("Critic", "critique", "Checking citations and coverage")
    critique = agents.critique(findings, sources, sections, summary)
    trace.append(agents.timed("Critic", "critique", started,
                              f"verdict={critique.verdict}"))
    return {
        "plan": plan.model_dump(),
        "sources": [s.model_dump() for s in sources],
        "findings": [f.model_dump() for f in findings],
        "summary": summary,
        "sections": [s.model_dump() for s in sections],
        "critique": critique.model_dump(),
        "revision_count": 0,
        "trace": trace,
    }


def run_research(topic: str, max_sources: int = 5, depth: str = "standard",
                 settings: Settings | None = None,
                 progress: ProgressFn | None = None) -> ResearchResult:
    """Run one research job and return the validated structured result."""
    topic = (topic or "").strip()
    if len(topic) < 3:
        raise ValueError("Topic must be at least 3 characters long.")
    if len(topic) > 200:
        raise ValueError("Topic must be at most 200 characters long.")
    if depth not in {"quick", "standard", "deep"}:
        raise ValueError("depth must be 'quick', 'standard' or 'deep'.")
    max_sources = max(3, min(8, int(max_sources)))

    settings = settings or default_settings
    llm = GeminiClient(settings)
    llm_used = bool(llm.available)
    started = time.time()

    try:
        from research.graph import run_graph

        state = run_graph(topic, depth, max_sources, settings, llm)
        if progress:
            for step in state.get("trace", []):
                progress(step["agent"], step["action"], step.get("detail", ""))
    except ImportError:
        # langgraph not installed -> same agents, sequential orchestration.
        state = _run_sequential(topic, depth, max_sources, settings, llm, progress)
        llm_used = bool(llm.available)

    if not state.get("sources"):
        raise RuntimeError(
            "All search tools failed (DuckDuckGo and Wikipedia unreachable). "
            "Check network access and try again."
        )
    return _assemble(topic, depth, state, started, llm_used)

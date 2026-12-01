"""LangGraph orchestration: the four agents as a StateGraph.

Graph::

    START -> Planner -> Researcher -> Summarizer -> Critic
                                                      | verdict=revise
                                                      | (max 1 revision)
                                                      v
                                                  Researcher (2nd pass)
                                                      |
                                                      v
                                                  Summarizer -> Critic -> END

State is one typed dict that every node reads and updates; the trace list
records what each agent did and how long it took, so the UI can show the
handoff live. Nodes are deterministic functions — LangGraph is used here as
an *orchestrator* (explicit state machine with a conditional edge), not as a
black-box LLM framework. That is a deliberate design choice: the graph runs
with no LLM key at all, and the optional Gemini node only polishes text
inside Planner/Summarizer.

If ``langgraph`` is not installed, :func:`build_graph` raises ImportError
and the pipeline falls back to the sequential orchestrator in
:mod:`research.pipeline` (same agent order, no conditional revision edge).
"""

from __future__ import annotations

import time
from typing import TypedDict

from research import agents
from research.config import Settings
from research.llm import GeminiClient


class ResearchState(TypedDict, total=False):
    topic: str
    depth: str
    max_sources: int
    plan: dict | None
    sources: list
    findings: list
    summary: str
    sections: list
    critique: dict | None
    revision_count: int
    llm_used: bool
    trace: list


def build_graph(settings: Settings, llm: GeminiClient | None = None):
    """Compile the agent graph. Raises ImportError if langgraph is missing."""
    from langgraph.graph import END, START, StateGraph

    max_revisions = settings.max_revisions

    def planner_node(state: ResearchState) -> dict:
        started = time.time()
        plan = agents.plan_topic(state["topic"], state.get("depth", "standard"), llm)
        step = agents.timed("Planner", "plan",
                             started, f"{len(plan.sub_questions)} sub-questions")
        return {"plan": plan.model_dump(),
                "trace": [*state.get("trace", []), step]}

    def researcher_node(state: ResearchState) -> dict:
        started = time.time()
        plan = state["plan"]
        from research.models import ResearchPlan

        sources, findings = agents.research_plan(
            ResearchPlan(**plan), max_sources=state.get("max_sources", 5))
        step = agents.timed(
            "Researcher", "research", started,
            f"{len(sources)} sources, {len(findings)} findings")
        return {"sources": [s.model_dump() for s in sources],
                "findings": [f.model_dump() for f in findings],
                "trace": [*state.get("trace", []), step]}

    def summarizer_node(state: ResearchState) -> dict:
        started = time.time()
        from research.models import Finding, Source

        findings = [Finding(**f) for f in state["findings"]]
        sources = [Source(**s) for s in state["sources"]]
        summary, sections = agents.summarize(state["topic"], findings, sources, llm)
        step = agents.timed("Summarizer", "summarize", started,
                            f"{len(sections)} sections")
        return {"summary": summary,
                "sections": [s.model_dump() for s in sections],
                "llm_used": bool(llm is not None and llm.available),
                "trace": [*state.get("trace", []), step]}

    def critic_node(state: ResearchState) -> dict:
        started = time.time()
        from research.models import Finding, Source, SummarySection

        findings = [Finding(**f) for f in state["findings"]]
        sources = [Source(**s) for s in state["sources"]]
        sections = [SummarySection(**s) for s in state["sections"]]
        critique = agents.critique(
            findings, sources, sections, state.get("summary", ""),
            revision_count=state.get("revision_count", 0))
        step = agents.timed(
            "Critic", "critique", started,
            f"verdict={critique.verdict}, confidence={critique.confidence}")
        return {"critique": critique.model_dump(),
                "trace": [*state.get("trace", []), step]}

    def revision_bump(state: ResearchState) -> dict:
        return {"revision_count": state.get("revision_count", 0) + 1}

    def route_after_critic(state: ResearchState) -> str:
        critique = state.get("critique") or {}
        if (critique.get("verdict") == "revise"
                and state.get("revision_count", 0) < max_revisions):
            return "revise"
        return "done"

    graph = StateGraph(ResearchState)
    graph.add_node("planner", planner_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("summarizer", summarizer_node)
    graph.add_node("critic", critic_node)
    graph.add_node("revision_bump", revision_bump)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "researcher")
    graph.add_edge("researcher", "summarizer")
    graph.add_edge("summarizer", "critic")
    graph.add_conditional_edges("critic", route_after_critic,
                                {"revise": "revision_bump", "done": END})
    graph.add_edge("revision_bump", "researcher")
    return graph.compile()


def run_graph(topic: str, depth: str, max_sources: int,
              settings: Settings, llm: GeminiClient | None = None) -> dict:
    """Run the compiled graph once and return the final state dict."""
    graph = build_graph(settings, llm)
    initial: ResearchState = {
        "topic": topic, "depth": depth, "max_sources": max_sources,
        "plan": None, "sources": [], "findings": [], "summary": "",
        "sections": [], "critique": None, "revision_count": 0,
        "llm_used": False, "trace": [],
    }
    return dict(graph.invoke(initial))

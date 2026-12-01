"""Tests for the pipeline + LangGraph orchestration (mocked tools)."""

import pytest

from research.config import Settings
from research.graph import build_graph
from research.pipeline import run_research
from tests.conftest import fake_sources


def _mock_tools(monkeypatch):
    sources = fake_sources()

    def fake_search_all(query, max_sources=5):
        return [s.model_copy(deep=True) for s in sources]

    monkeypatch.setattr("research.tools.search_all", fake_search_all)
    monkeypatch.setattr("research.tools.search_web",
                        lambda q, max_results=5: [s.model_copy(deep=True)
                                                  for s in sources])
    monkeypatch.setattr("research.tools.fetch_url_text",
                        lambda url, max_chars=6000: sources[0].content)
    monkeypatch.setattr("research.tools.polite_pause", lambda seconds=0.4: None)


def test_graph_builds_and_compiles():
    graph = build_graph(Settings())
    assert graph is not None


def test_run_research_end_to_end_mocked(monkeypatch):
    _mock_tools(monkeypatch)
    events = []
    result = run_research("RAG vs fine-tuning for enterprise QA",
                          max_sources=5, depth="standard",
                          settings=Settings(),
                          progress=lambda a, b, c="": events.append((a, b)))
    assert result.topic == "RAG vs fine-tuning for enterprise QA"
    assert result.mode == "deterministic"
    assert result.llm_used is False
    assert len(result.plan.sub_questions) == 4
    assert len(result.sources) == 2
    assert result.sources[0].url.startswith("https://")
    assert len(result.summary) > 40
    assert len(result.sections) == 4
    assert all(s.source_ids for s in result.sections)
    assert result.critique.verdict in {"accept", "revise"}
    assert 0.0 <= result.critique.confidence <= 1.0
    assert result.open_questions
    # Trace shows all four agents in order.
    agents_in_trace = [step.agent for step in result.trace]
    assert agents_in_trace == ["Planner", "Researcher", "Summarizer", "Critic"]
    assert all(step.duration_ms >= 0 for step in result.trace)
    assert result.duration_seconds >= 0
    # Progress callback fired for each agent.
    assert {a for a, _ in events} == {"Planner", "Researcher", "Summarizer", "Critic"}


def test_run_research_rejects_short_and_long_topics():
    with pytest.raises(ValueError):
        run_research("ab")
    with pytest.raises(ValueError):
        run_research("x" * 201)
    with pytest.raises(ValueError):
        run_research("valid topic", depth="extreme")


def test_run_research_fails_loudly_when_all_tools_fail(monkeypatch):
    monkeypatch.setattr("research.tools.search_all", lambda q, max_sources=5: [])
    monkeypatch.setattr("research.tools.search_web", lambda q, max_results=5: [])
    monkeypatch.setattr("research.tools.wikipedia_search", lambda q, max_results=3: [])
    monkeypatch.setattr("research.tools.polite_pause", lambda seconds=0.4: None)
    with pytest.raises(RuntimeError, match="All search tools failed"):
        run_research("RAG vs fine-tuning for enterprise QA",
                     settings=Settings())

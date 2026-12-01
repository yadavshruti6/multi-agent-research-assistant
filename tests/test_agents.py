"""Tests for the four agents — deterministic paths only (no LLM, no network)."""

from research import agents
from research.models import Finding, Source, SummarySection
from tests.conftest import fake_plan, fake_sources


def test_planner_comparison_topic_produces_five_questions():
    plan = agents.plan_topic("RAG vs fine-tuning for enterprise QA", depth="deep")
    assert len(plan.sub_questions) == 5
    assert plan.sub_questions[0].startswith("What is RAG")
    assert plan.sub_questions[1].startswith("What is fine-tuning")
    assert any("differ" in q for q in plan.sub_questions)
    assert any("hybrid" in q or "combined" in q for q in plan.sub_questions)
    assert plan.search_queries[0] == "RAG vs fine-tuning for enterprise QA"


def test_planner_depth_controls_question_count():
    assert len(agents.plan_topic("vector databases", depth="quick").sub_questions) == 3
    assert len(agents.plan_topic("vector databases", depth="standard").sub_questions) == 4
    assert len(agents.plan_topic("vector databases", depth="deep").sub_questions) == 5


def test_planner_open_topic_covers_definition_tradeoffs_and_future():
    plan = agents.plan_topic("quantum computing", depth="deep")
    joined = " ".join(plan.sub_questions).lower()
    assert "what is quantum computing" in joined
    assert "trade-off" in joined or "limitation" in joined
    assert "future" in joined


def test_planner_search_queries_are_keyword_style():
    """Queries must be keywords, not questions — questions return junk."""
    plan = agents.plan_topic("RAG vs fine-tuning for enterprise QA", depth="deep")
    assert plan.search_queries[0] == "RAG vs fine-tuning for enterprise QA"
    assert all("?" not in q and "What is" not in q for q in plan.search_queries)
    assert "RAG how it works" in plan.search_queries
    assert "fine-tuning how it works" in plan.search_queries


def test_relevance_filter_drops_dictionary_and_lyrics_pages():
    from research.models import Source

    terms = {"rag", "fine", "tuning", "enterprise", "qa"}
    junk = Source(id="S9", title="FINE Definition & Meaning - Merriam-Webster",
                  url="https://example.com/fine", snippet="The meaning of FINE.",
                  origin="duckduckgo")
    lyrics = Source(id="S10", title="Kyle Hume - Fine (Lyrics) - YouTube",
                    url="https://example.com/lyrics", snippet="Fine lyrics video.",
                    origin="duckduckgo")
    good = Source(id="S1", title="RAG vs Fine Tuning: Enterprise Decisions",
                  url="https://example.com/rag",
                  snippet="RAG connects models to data; fine-tuning updates weights.",
                  origin="duckduckgo")
    assert agents._relevant_to_topic(junk, terms) is False
    assert agents._relevant_to_topic(lyrics, terms) is False
    assert agents._relevant_to_topic(good, terms) is True


def test_researcher_collects_sources_and_findings(monkeypatch):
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
    found_sources, findings = agents.research_plan(fake_plan(), max_sources=5)
    assert len(found_sources) == 2
    assert [s.id for s in found_sources] == ["S1", "S2"]
    assert len(findings) == 4
    assert all(isinstance(f, Finding) for f in findings)
    # At least one finding must have evidence-backed points.
    assert any(f.points and f.source_ids for f in findings)
    # Fetched content landed on the web source.
    assert "Retrieval-augmented generation" in found_sources[0].content


def test_researcher_empty_search_gives_empty_findings(monkeypatch):
    monkeypatch.setattr("research.tools.search_all", lambda q, max_sources=5: [])
    monkeypatch.setattr("research.tools.search_web", lambda q, max_results=5: [])
    monkeypatch.setattr("research.tools.polite_pause", lambda seconds=0.4: None)
    found_sources, findings = agents.research_plan(fake_plan(), max_sources=5)
    assert found_sources == []
    assert all(f.points == [] for f in findings)


def test_summarizer_sections_carry_citations():
    topic = "RAG vs fine-tuning for enterprise QA"
    sources = fake_sources()
    findings = [
        Finding(sub_question="What is RAG and how does it work?",
                points=["RAG retrieves documents at query time and grounds answers."],
                source_ids=["S1", "S2"]),
        Finding(sub_question="What is fine-tuning and how does it work?",
                points=["Fine-tuning updates model weights on task data."],
                source_ids=["S1"]),
        Finding(sub_question="How do they differ?",
                points=["RAG is cheaper to update than fine-tuning."],
                source_ids=["S1"]),
        Finding(sub_question="When to choose each?",
                points=["Choose RAG when knowledge changes often."],
                source_ids=["S1"]),
    ]
    summary, sections = agents.summarize(topic, findings, sources, llm=None)
    assert len(summary) >= 40
    assert len(sections) == 4
    assert all(isinstance(s, SummarySection) for s in sections)
    assert all(s.source_ids for s in sections), "every section must cite a source"
    assert all("[S1]" in s.text or "[S2]" in s.text for s in sections)


def test_summarizer_llm_output_without_citations_is_rejected():
    """An LLM reply that cites nothing real falls back to deterministic."""

    class FakeLLM:
        available = True

        def generate(self, prompt, max_tokens=1200):
            return "This is a fluent paragraph with no citations at all."

    topic = "RAG vs fine-tuning for enterprise QA"
    sources = fake_sources()
    findings = [Finding(sub_question="What is RAG?",
                        points=["RAG retrieves documents at query time."],
                        source_ids=["S1"])]
    summary, sections = agents.summarize(topic, findings, sources, llm=FakeLLM())
    assert "[S1]" in sections[0].text  # deterministic fallback kept citations


def test_critic_accepts_well_covered_result():
    sources = fake_sources()
    findings = [
        Finding(sub_question="Q1", points=["p1"], source_ids=["S1"]),
        Finding(sub_question="Q2", points=["p2"], source_ids=["S2"]),
    ]
    sections = [SummarySection(heading="Overview", text="t [S1]",
                               source_ids=["S1"])]
    critique = agents.critique(findings, sources, sections,
                               summary="x" * 150)
    assert critique.verdict == "accept"
    assert critique.confidence >= 0.7
    assert critique.issues == []


def test_critic_revises_when_nothing_was_retrieved():
    critique = agents.critique([], [], [], summary="")
    assert critique.verdict == "revise"
    assert any("No sources" in issue for issue in critique.issues)
    assert critique.confidence <= 0.6


def test_critic_flags_uncovered_questions_and_uncited_sections():
    sources = fake_sources()
    findings = [
        Finding(sub_question="Covered question", points=["p1"], source_ids=["S1"]),
        Finding(sub_question="Uncovered question", points=[], source_ids=[]),
        Finding(sub_question="Also uncovered", points=[], source_ids=[]),
    ]
    sections = [SummarySection(heading="Overview", text="no citation",
                               source_ids=[])]
    critique = agents.critique(findings, sources, sections, summary="y" * 120)
    assert critique.verdict == "revise"
    assert "Uncovered question" in critique.missing_angles
    assert any("without a source citation" in i for i in critique.issues)

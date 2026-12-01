"""Shared fake data for the test-suite (no network, no LLM key)."""

from research.models import (
    Critique,
    Finding,
    ResearchPlan,
    ResearchResult,
    Source,
    SummarySection,
)


def fake_sources() -> list[Source]:
    return [
        Source(
            id="S1", title="RAG vs Fine-Tuning: Enterprise Guide",
            url="https://example.com/rag-vs-fine-tuning",
            snippet="RAG retrieves documents at query time while fine-tuning updates model weights.",
            content=(
                "Retrieval-augmented generation (RAG) retrieves relevant documents "
                "at query time and grounds the model answer in retrieved text. "
                "Fine-tuning updates the model's weights on task data, which can "
                "improve style and domain accuracy but costs more to train and "
                "risks forgetting. RAG is cheaper to update because the knowledge "
                "lives in the document store, not in the weights."
            ),
            origin="duckduckgo",
        ),
        Source(
            id="S2", title="Retrieval-augmented generation",
            url="https://en.wikipedia.org/wiki/Retrieval-augmented_generation",
            snippet="Retrieval-augmented generation is a technique for grounding LLM output in external documents.",
            content=(
                "Retrieval-augmented generation combines a retriever with a "
                "language model so answers are based on retrieved passages."
            ),
            origin="wikipedia",
        ),
    ]


def fake_plan(topic: str = "RAG vs fine-tuning for enterprise QA") -> ResearchPlan:
    return ResearchPlan(
        topic=topic,
        sub_questions=[
            "What is RAG and how does it work?",
            "What is fine-tuning and how does it work?",
            "How do RAG and fine-tuning differ on accuracy, cost, latency and maintenance?",
            "When should a team choose RAG over fine-tuning, and vice versa?",
        ],
        search_queries=[topic, "RAG how it works", "fine-tuning how it works"],
        rationale="Comparison topic.",
    )


def fake_result(topic: str = "RAG vs fine-tuning for enterprise QA") -> ResearchResult:
    sources = fake_sources()
    return ResearchResult(
        topic=topic,
        plan=fake_plan(topic),
        sources=sources,
        findings=[
            Finding(sub_question="What is RAG and how does it work?",
                    points=["RAG retrieves documents at query time."],
                    source_ids=["S1", "S2"]),
            Finding(sub_question="What is fine-tuning and how does it work?",
                    points=["Fine-tuning updates model weights on task data."],
                    source_ids=["S1"]),
        ],
        summary="RAG grounds answers in retrieved documents, while fine-tuning updates model weights. [S1]",
        sections=[
            SummarySection(heading="Overview",
                           text="RAG retrieves documents at query time. [S1]",
                           source_ids=["S1"]),
            SummarySection(heading="Key findings",
                           text="Fine-tuning updates weights on task data. [S1]",
                           source_ids=["S1"]),
        ],
        critique=Critique(issues=[], missing_angles=[], confidence=0.8,
                          verdict="accept",
                          open_questions=["What do recent developments change?"]),
        open_questions=["What do recent developments change?"],
        mode="deterministic", llm_used=False, revisions=0,
        trace=[], duration_seconds=1.23,
    )


# Sample lite.duckduckgo.com HTML (trimmed, same structure as the live page).
DDG_LITE_HTML = """
<html><body><table>
<tr><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.artiba.org%2Fblog%2Frag%2Dvs%2Dfine%2Dtuning&amp;rut=abc" class='result-link'>RAG vs. Fine-Tuning: Choosing the Right Enterprise AI Strategy</a></td></tr>
<tr><td>&nbsp;&nbsp;&nbsp;</td><td class='result-snippet'>Compare <b>RAG</b> and <b>fine-tuning</b> for enterprise AI.</td></tr>
<tr><td><a rel="nofollow" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fwww.databricks.com%2Fblog%2Frag%2Dvs%2Dfine%2Dtuning&amp;rut=def" class='result-link'>RAG vs. Fine-Tuning</a></td></tr>
<tr><td>&nbsp;&nbsp;&nbsp;</td><td class='result-snippet'>When to use retrieval and when to train.</td></tr>
</table></body></html>
"""

WIKI_JSON = {
    "query": {
        "search": [
            {"title": "Retrieval-augmented generation",
             "snippet": "Retrieval-augmented <b>generation</b> grounds LLM output."},
            {"title": "Fine-tuning (deep learning)",
             "snippet": "Fine-tuning adapts a pretrained model."},
        ]
    }
}

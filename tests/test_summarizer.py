"""Tests for deterministic extractive summarisation quality guards."""

from research.summarizer import extractive_summary, split_sentences

QUERY = "RAG vs fine-tuning for enterprise QA"


def test_split_sentences_drops_nav_and_byline_boilerplate():
    text = (
        "RAG vs Fine Tuning: Enterprise Decisions for AI Models. "
        "Skip to main content. "
        "Fine-Tuning for Enterprise AI: The 2026 Decision Guide "
        "Published By: Dhruv Jain Published On: June 19, 2026. "
        "RAG connects AI models to external data at query time, so answers "
        "can cite sources and stay current without retraining."
    )
    sentences = split_sentences(text)
    joined = " ".join(sentences)
    assert "Skip to main content" not in joined
    assert "Published By" not in joined
    assert "RAG connects AI models to external data" in joined


def test_extractive_summary_prefers_body_sentences_over_titles():
    text = (
        "RAG vs Fine Tuning: Enterprise Decisions for AI Models and AI Systems. "
        "What Is the Difference Between RAG and Fine-Tuning? "
        "RAG connects AI models to external data at query time, so answers "
        "can cite sources and stay current without retraining. "
        "Fine-tuning updates the model weights on task data, which improves "
        "domain accuracy but costs more to train and maintain."
    )
    summary = extractive_summary(text, QUERY, max_sentences=2)
    assert "RAG connects AI models to external data" in summary
    assert "Fine-tuning updates the model weights" in summary
    assert "Enterprise Decisions for AI Models" not in summary
    assert "What Is the Difference" not in summary


def test_extractive_summary_empty_text_returns_empty():
    assert extractive_summary("", QUERY) == ""
    assert extractive_summary("too short.", QUERY) == ""

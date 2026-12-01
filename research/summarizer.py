"""Deterministic extractive summarisation.

No LLM is involved here: sentences are scored by how many of the query's
meaningful words they contain (plus a small bonus for appearing early, where
introductions and definitions usually live), and the best ones are returned
in their original order. This is deliberately simple and explainable — in an
interview Shruti can describe it in one sentence — and it guarantees the
summary is *derived from fetched content*, never hallucinated.
"""

from __future__ import annotations

import re

STOPWORDS = {
    "a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "are", "was", "were", "be", "been", "by", "at", "as", "it", "its",
    "this", "that", "these", "those", "from", "into", "than", "then", "so",
    "such", "can", "could", "will", "would", "should", "may", "might",
    "what", "which", "when", "where", "who", "how", "why", "does", "do",
    "did", "have", "has", "had", "not", "but", "if", "we", "you", "they",
    "he", "she", "them", "his", "her", "their", "our", "your", "about",
    "over", "under", "between", "also", "more", "most", "other", "some",
    "any", "all", "each", "per",
}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def query_terms(query: str) -> set[str]:
    """Meaningful words of the query (stopwords removed)."""
    return {w for w in _words(query) if w not in STOPWORDS and len(w) > 2}


JUNK_PHRASES = {
    "skip to main content",
    "skip to content",
    "cookie policy",
    "all rights reserved",
    "subscribe to",
    "sign up for",
    "accept cookies",
    "published by",
    "published on",
    "published in",
    "table of contents",
    "min read",
}


def split_sentences(text: str) -> list[str]:
    """Split text into sentences, dropping fragments shorter than 40 chars.

    Also splits on ' | ' (page titles glued to nav text, e.g. 'Blog Title |
    Skip to main content Summary ...') and drops sentences containing
    navigation/cookie boilerplate, which otherwise pollutes summaries with
    text no human would call content.
    """
    text = text.replace(" | ", ". ")
    raw = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))
    out = []
    for sentence in raw:
        sentence = sentence.strip()
        lowered = sentence.lower()
        if any(junk in lowered for junk in JUNK_PHRASES):
            continue
        if sentence.rstrip().endswith(("...", "…")):
            continue  # truncated mid-sentence (page text cut off)
        if len(sentence) >= 40 and len(sentence) <= 400:
            out.append(sentence)
    return out


def _title_case_fraction(sentence: str) -> float:
    """Fraction of words in Title Case — high for headings, ~0 for body text.

    Acronyms (RAG, AI, LLM) are excluded: they are capitalised everywhere.
    Hyphenated words count as Title Case when every part is capitalised
    ('Fine-Tuning'), which plain ``str.istitle``-style checks miss.
    """
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z\-]+", sentence)
             if len(w) > 2 and not w.isupper()]
    if not words:
        return 0.0

    def _is_titled(word: str) -> bool:
        return all(part and part[0].isupper() and part[1:].islower()
                   for part in word.split("-"))

    titled = sum(1 for w in words if _is_titled(w))
    return titled / len(words)


def _score(sentence: str, terms: set[str], position: int) -> float:
    words = set(_words(sentence))
    overlap = len(words & terms)
    if not terms:
        return 0.0
    # Term overlap dominates; early sentences get a small bonus.
    score = overlap + max(0.0, 0.5 - position * 0.02)
    # Headings/titles are dense with query terms but are not summary
    # sentences — demote anything that is at least half Title Case.
    if _title_case_fraction(sentence) >= 0.5:
        score -= 4.0
    return score


def extractive_summary(text: str, query: str, max_sentences: int = 5) -> str:
    """Return the ``max_sentences`` most query-relevant sentences, in order."""
    sentences = split_sentences(text)
    if not sentences:
        return ""
    terms = query_terms(query)
    scored = sorted(
        enumerate(sentences),
        key=lambda pair: _score(pair[1], terms, pair[0]),
        reverse=True,
    )
    chosen = sorted(index for index, _ in scored[:max_sentences])
    return " ".join(sentences[i] for i in chosen)


def key_points(text: str, query: str, max_points: int = 4) -> list[str]:
    """Top query-relevant sentences as short bullet points."""
    summary = extractive_summary(text, query, max_sentences=max_points)
    return split_sentences(summary)[:max_points]

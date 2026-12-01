"""The four specialised agents.

Each agent is a plain function with one job, taking typed inputs and
returning typed (Pydantic) outputs — that is what makes the workflow
inspectable and testable. The LLM is used only as an *optional polish* step
inside Planner and Summarizer; every agent has a deterministic path that
works with no key at all, and LLM output is validated (citation ids must
exist, sub-question count must be 3-5) before it is accepted.

Agent contract:
- Planner     -> ResearchPlan (sub-questions + search queries)
- Researcher  -> sources + findings (evidence, with [S#] ids)
- Summarizer  -> summary + sections (every claim cites a source id)
- Critic      -> Critique (issues, missing angles, confidence, verdict)
"""

from __future__ import annotations

import re
import time

from research import tools
from research.llm import GeminiClient
from research.models import (
    Critique,
    Finding,
    ResearchPlan,
    Source,
    SummarySection,
)
from research.summarizer import extractive_summary, key_points, split_sentences

# ---------------------------------------------------------------- Planner ---

_DEPTH_COUNT = {"quick": 3, "standard": 4, "deep": 5}


def _split_comparison(topic: str) -> tuple[str, str] | None:
    """Return (A, B) for topics like 'RAG vs fine-tuning for enterprise QA'.

    Only the head of each side is kept: 'fine-tuning for enterprise QA'
    becomes 'fine-tuning', so sub-questions read naturally instead of
    repeating the purpose clause ('What is fine-tuning for enterprise QA?').
    """
    match = re.split(r"\s+vs\.?\s+|\s+versus\s+", topic, flags=re.I)
    if len(match) != 2:
        return None
    left = match[0].strip()
    right_head = re.split(r"\s+for\s+|\s+in\s+", match[1].strip(),
                          maxsplit=1, flags=re.I)[0].strip()
    if left and right_head:
        return left, right_head
    return None


def _deterministic_plan(topic: str, depth: str) -> ResearchPlan:
    """Rule-based decomposition — the always-available Planner."""
    count = _DEPTH_COUNT.get(depth, 4)
    comparison = _split_comparison(topic)
    if comparison:
        a, b = comparison
        questions = [
            f"What is {a} and how does it work?",
            f"What is {b} and how does it work?",
            f"How do {a} and {b} differ on accuracy, cost, latency and maintenance?",
            f"When should a team choose {a} over {b}, and vice versa?",
            f"Can {a} and {b} be combined, and what does a hybrid approach look like?",
        ]
        rationale = (
            f"'{topic}' is a comparison, so the plan contrasts the two options "
            "on the same dimensions, then covers the choice and hybrid cases."
        )
    else:
        questions = [
            f"What is {topic} and why does it matter?",
            f"What are the main approaches, options or components of {topic}?",
            f"What are the benefits, limitations and trade-offs of {topic}?",
            f"How is {topic} used in practice today?",
            f"What are the open questions and future directions for {topic}?",
        ]
        rationale = (
            f"'{topic}' is an open topic, so the plan moves from definition to "
            "approaches, trade-offs, real-world use and open questions."
        )
    questions = questions[:count]
    # Search queries are keyword-style, NOT the full questions: web search
    # engines return dictionary definitions for "What is X and how does it
    # work?" but good articles for "X how it works".
    if comparison:
        a, b = comparison
        queries = [
            topic,
            f"{a} how it works",
            f"{b} how it works",
            f"{a} vs {b} differences",
            f"when to use {a} vs {b}",
        ]
    else:
        queries = [
            topic,
            f"{topic} benefits limitations",
            f"{topic} use cases examples",
            f"{topic} future trends",
        ]
    return ResearchPlan(
        topic=topic, sub_questions=questions,
        search_queries=list(dict.fromkeys(queries)), rationale=rationale,
    )


def plan_topic(topic: str, depth: str = "standard",
               llm: GeminiClient | None = None) -> ResearchPlan:
    """Planner agent: decompose the topic into 3-5 sub-questions."""
    plan = _deterministic_plan(topic, depth)
    if llm is not None and llm.available:
        prompt = (
            "You are a research planner. Break this topic into exactly "
            f"{len(plan.sub_questions)} focused sub-questions, one per line, "
            "no numbering, no extra text.\nTopic: " + topic
        )
        refined = llm.generate(prompt, max_tokens=400)
        if refined:
            lines = [line.strip(" -•\t") for line in refined.splitlines()]
            lines = [line for line in lines if len(line) > 10][: len(plan.sub_questions)]
            if len(lines) >= 3:
                plan.sub_questions = lines
                # Keep the deterministic keyword search queries: full
                # questions perform badly as web-search queries.
    return plan


# -------------------------------------------------------------- Researcher ---

def _points_for_question(question: str, sources: list[Source],
                         exclude: frozenset[str] = frozenset()
                         ) -> tuple[list[str], list[str]]:
    """Collect query-relevant points for one sub-question from all sources.

    Two passes so citations spread across sources: first one point per
    source, then a second point per source until 4 points are collected.
    (A single long article used to supply all 4 points, so every section
    cited only S1/S2.) Sentences already used for an earlier sub-question
    are skipped (``exclude``) so findings do not all quote the same lines;
    if that leaves a question with fewer than 2 points, reuse is allowed
    as a fallback rather than returning nothing.
    """
    points: list[str] = []
    used_ids: list[str] = []
    per_source: list[tuple[Source, list[str]]] = []
    for src in sources:
        text = (src.content or src.snippet or "").strip()
        if not text:
            continue
        found = key_points(text, question, max_points=2)
        if found:
            per_source.append((src, found))
    for round_no in range(2):
        for src, found in per_source:
            if len(points) >= 4:
                break
            if round_no < len(found):
                point = found[round_no]
                if point not in points and point not in exclude:
                    points.append(point)
                    if src.id not in used_ids:
                        used_ids.append(src.id)
        if len(points) >= 4:
            break
    if len(points) < 2:  # fallback: reuse sentences rather than go empty
        for src, found in per_source:
            for point in found:
                if point not in points:
                    points.append(point)
                    if src.id not in used_ids:
                        used_ids.append(src.id)
                if len(points) >= 2:
                    break
            if len(points) >= 2:
                break
    return points[:4], used_ids


def _relevant_to_topic(src: Source, terms: set[str]) -> bool:
    """Keep a web result only if it shares >=2 meaningful terms with the topic.

    Without this, a query like 'fine-tuning how it works' returns dictionary
    pages for the word 'fine' and song lyrics — real URLs, but irrelevant.
    Matching is prefix-tolerant so 'database' matches 'databases'.
    """
    import re as _re

    words = set(_re.findall(r"[a-z0-9]+", f"{src.title} {src.snippet}".lower()))

    def _hit(term: str) -> bool:
        return any(
            w == term or (len(term) >= 4 and (w.startswith(term) or term.startswith(w)))
            for w in words
        )

    return sum(1 for term in terms if _hit(term)) >= 2


def research_plan(plan: ResearchPlan, max_sources: int = 5,
                  fetch_top_n: int = 3) -> tuple[list[Source], list[Finding]]:
    """Researcher agent: search every query, fetch top pages, extract points.

    Wikipedia is consulted only for the main topic query; follow-up queries
    use web search only. Total sources are capped at ``max_sources + 2`` so
    four queries cannot accumulate 13+ sources, and web results must pass
    the topic-relevance filter.
    """
    from research.summarizer import query_terms

    terms = query_terms(plan.topic)
    cap = max_sources + 2
    all_sources: list[Source] = []
    seen_urls: set[str] = set()
    for qi, query in enumerate(plan.search_queries):
        if len(all_sources) >= cap:
            break
        if qi == 0:
            found = tools.search_all(query, max_sources=max_sources)
        else:
            found = tools.search_web(query, max_results=max_sources)
        for src in found:
            if src.url in seen_urls or len(all_sources) >= cap:
                continue
            if src.origin == "duckduckgo" and terms and not _relevant_to_topic(src, terms):
                continue
            seen_urls.add(src.url)
            all_sources.append(src)
        tools.polite_pause(0.2)
    # Re-assign stable citation ids across the merged set, then fetch content
    # for the top few web sources (Wikipedia snippets are usually enough).
    for i, src in enumerate(all_sources, start=1):
        src.id = f"S{i}"
    web_sources = [s for s in all_sources if s.origin == "duckduckgo"]
    for src in web_sources[:fetch_top_n]:
        src.content = tools.fetch_url_text(src.url)
        tools.polite_pause(0.2)
    findings: list[Finding] = []
    used_points: set[str] = set()
    for question in plan.sub_questions:
        points, used_ids = _points_for_question(question, all_sources,
                                                exclude=frozenset(used_points))
        used_points.update(points)
        findings.append(Finding(sub_question=question, points=points,
                                source_ids=used_ids))
    return all_sources, findings


# -------------------------------------------------------------- Summarizer ---

_SECTION_HEADINGS = [
    "Overview",
    "Key findings",
    "Trade-offs and limitations",
    "Practical guidance",
]


def _deterministic_sections(topic: str, findings: list[Finding],
                            sources: list[Source]) -> tuple[str, list[SummarySection]]:
    """Build summary + sections from findings, with [S#] citations."""
    # Dedupe points (the same sentence often appears in several sources).
    seen_points: set[str] = set()
    unique_points: list[str] = []
    for f in findings:
        for point in f.points:
            if point not in seen_points:
                seen_points.add(point)
                unique_points.append(point)
    corpus = " ".join(
        unique_points
        or [s.snippet for s in sources if s.snippet]
        or ["No content was retrieved for this topic."]
    )
    summary = extractive_summary(corpus, topic, max_sentences=3) or corpus[:600]

    def _cite(ids: list[str], text: str) -> str:
        tags = " ".join(f"[{i}]" for i in ids if i)
        return f"{text} {tags}".strip() if tags else text

    # One finding per section (Overview, Key findings, Trade-offs,
    # Practical guidance). Sections prefer sentences not already used in
    # the summary or an earlier section. If a section would otherwise be
    # empty, it repeats its finding's first point rather than claiming
    # 'No evidence' when evidence exists.
    sections: list[SummarySection] = []
    used: set[str] = set(split_sentences(summary))
    for idx, heading in enumerate(_SECTION_HEADINGS):
        finding = findings[min(idx, len(findings) - 1)] if findings else None
        points: list[str] = []
        ids: list[str] = []
        if finding is not None:
            ids = list(finding.source_ids)
            points = [p for p in finding.points if p not in used]
            if not points and finding.points:
                points = [finding.points[0]]
            used.update(points)
        text = " ".join(points[:3]) or "No evidence was retrieved for this angle."
        sections.append(SummarySection(
            heading=heading, text=_cite(list(dict.fromkeys(ids)), text),
            source_ids=list(dict.fromkeys(ids)),
        ))
    return summary, sections


def summarize(topic: str, findings: list[Finding], sources: list[Source],
              llm: GeminiClient | None = None) -> tuple[str, list[SummarySection]]:
    """Summarizer agent: turn findings into a cited summary + sections."""
    summary, sections = _deterministic_sections(topic, findings, sources)
    if llm is None or not llm.available or not sources:
        return summary, sections
    evidence = "\n".join(
        f"[{s.id}] {s.title} — {s.snippet or s.content[:300]}" for s in sources
    )
    prompt = (
        "You are a research summarizer. Using ONLY the evidence below, write "
        "a 4-sentence summary and 4 short sections (Overview; Key findings; "
        "Trade-offs and limitations; Practical guidance). Every sentence must "
        "end with the citation id(s) of the evidence it uses, like [S1]. "
        "Do not add facts that are not in the evidence. Keep it factual.\n\n"
        f"Evidence:\n{evidence}"
    )
    polished = llm.generate(prompt, max_tokens=1200)
    if not polished:
        return summary, sections
    # Validate: the polished text must cite at least one real source id.
    known_ids = {s.id for s in sources}
    cited = set(re.findall(r"\[(S\d+)\]", polished))
    if not (cited & known_ids):
        return summary, sections  # LLM ignored citations -> keep deterministic
    lines = [line.strip() for line in polished.splitlines() if line.strip()]
    new_sections: list[SummarySection] = []
    current_heading, current_lines = _SECTION_HEADINGS[0], []
    for line in lines:
        heading = next(
            (h for h in _SECTION_HEADINGS
             if line.lower().startswith(h.lower())), None)
        if heading:
            if current_lines:
                new_sections.append(SummarySection(
                    heading=current_heading, text=" ".join(current_lines),
                    source_ids=sorted(set(re.findall(r"\[(S\d+)\]", " ".join(current_lines))) & known_ids),
                ))
            current_heading, current_lines = heading, [line]
        else:
            current_lines.append(line)
    if current_lines:
        new_sections.append(SummarySection(
            heading=current_heading, text=" ".join(current_lines),
            source_ids=sorted(set(re.findall(r"\[(S\d+)\]", " ".join(current_lines))) & known_ids),
        ))
    if len(new_sections) >= 2:
        first_body = next(
            (line for line in lines
             if not any(line.lower().startswith(h.lower())
                        for h in _SECTION_HEADINGS)),
            summary,
        )
        return first_body, new_sections
    return summary, sections


# ------------------------------------------------------------------ Critic ---

def critique(findings: list[Finding], sources: list[Source],
             sections: list[SummarySection], summary: str,
             revision_count: int = 0) -> Critique:
    """Critic agent: check coverage, citations and gaps; accept or revise."""
    issues: list[str] = []
    missing: list[str] = []
    if not sources:
        issues.append("No sources were retrieved — the report has no evidence base.")
    if len(summary) < 100:
        issues.append("The summary is very short; the retrieved evidence was thin.")
    uncovered = [f.sub_question for f in findings if not f.points]
    missing.extend(uncovered)
    uncited = [s.heading for s in sections if not s.source_ids]
    if uncited:
        issues.append(
            f"Sections without a source citation: {', '.join(uncited)}.")
    confidence = 0.5
    confidence += min(0.3, 0.06 * len(sources))      # up to +0.30 for 5 sources
    if findings and not uncovered:
        confidence += 0.1                            # every question answered
    if sections and not uncited:
        confidence += 0.1                            # every section cited
    confidence = round(min(confidence, 0.95), 2)
    verdict = "revise" if (
        not sources or (findings and len(uncovered) >= max(2, len(findings) // 2))
    ) else "accept"
    open_questions = list(missing)
    if not open_questions:
        open_questions = [
            "What do the most recent developments change about this topic?",
            "Which claims above most need verification against a primary source?",
        ]
    return Critique(
        issues=issues, missing_angles=missing, confidence=confidence,
        verdict=verdict, open_questions=open_questions,
    )


def timed(agent: str, action: str, started: float, detail: str = "") -> dict:
    """Helper: build one trace step with its duration in milliseconds."""
    return {
        "agent": agent,
        "action": action,
        "detail": detail,
        "duration_ms": int((time.time() - started) * 1000),
    }

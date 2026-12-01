"""Pydantic schemas — the structured outputs every agent must produce.

Structured outputs are the point of this project: instead of one free-text
blob, the UI receives a typed ``ResearchResult`` (plan -> sources -> summary
-> open questions) that it can render, validate and test. If any agent
produces something that does not validate against these models, the pipeline
fails loudly instead of silently showing garbage.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ResearchRequest(BaseModel):
    """Validated input for POST /api/research."""

    topic: str = Field(..., min_length=3, max_length=200, description="Research topic or question")
    max_sources: int = Field(5, ge=3, le=8, description="Maximum sources to gather")
    depth: Literal["quick", "standard", "deep"] = Field(
        "standard", description="quick=3 sub-questions, standard=4, deep=5"
    )


class Source(BaseModel):
    """One retrieved source. ``id`` is a stable citation id like ``S1``."""

    id: str
    title: str
    url: str
    snippet: str = ""
    content: str = ""  # fetched page text (may be empty if fetch failed)
    origin: Literal["duckduckgo", "wikipedia"]


class ResearchPlan(BaseModel):
    topic: str
    sub_questions: list[str] = Field(..., min_length=1, max_length=5)
    search_queries: list[str] = Field(..., min_length=1)
    rationale: str = ""


class Finding(BaseModel):
    sub_question: str
    points: list[str] = []
    source_ids: list[str] = []


class SummarySection(BaseModel):
    heading: str
    text: str
    source_ids: list[str] = []


class Critique(BaseModel):
    issues: list[str] = []
    missing_angles: list[str] = []
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    verdict: Literal["accept", "revise"]
    open_questions: list[str] = []


class AgentStep(BaseModel):
    agent: str
    action: str
    detail: str = ""
    duration_ms: int = 0


class ResearchResult(BaseModel):
    topic: str
    plan: ResearchPlan
    sources: list[Source]
    findings: list[Finding]
    summary: str
    sections: list[SummarySection]
    critique: Critique
    open_questions: list[str] = []
    mode: Literal["deterministic", "llm-enhanced"]
    llm_used: bool = False
    revisions: int = 0
    trace: list[AgentStep] = []
    duration_seconds: float = 0.0

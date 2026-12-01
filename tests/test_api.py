"""Tests for the FastAPI app — pipeline is mocked, no network."""

import json

from fastapi.testclient import TestClient

import app as app_module
from tests.conftest import fake_result


def _client(monkeypatch):
    monkeypatch.setattr(app_module, "run_research",
                        lambda **kwargs: fake_result(kwargs.get("topic", "x")))
    return TestClient(app_module.app)


def test_health_reports_deterministic_mode_without_key(monkeypatch):
    client = _client(monkeypatch)
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["mode"] == "deterministic"
    assert body["llm_available"] is False


def test_index_serves_html(monkeypatch):
    client = _client(monkeypatch)
    res = client.get("/")
    assert res.status_code == 200
    assert "Multi-Agent Research Assistant" in res.text
    assert "researchForm" in res.text


def test_examples_endpoint(monkeypatch):
    client = _client(monkeypatch)
    res = client.get("/api/examples")
    assert res.status_code == 200
    assert len(res.json()["topics"]) >= 3


def test_research_returns_structured_result(monkeypatch):
    client = _client(monkeypatch)
    res = client.post("/api/research", json={
        "topic": "RAG vs fine-tuning for enterprise QA",
        "max_sources": 5, "depth": "standard"})
    assert res.status_code == 200
    body = res.json()
    assert body["topic"] == "RAG vs fine-tuning for enterprise QA"
    assert body["plan"]["sub_questions"]
    assert body["sources"][0]["url"].startswith("https://")
    assert body["sections"]
    assert body["critique"]["verdict"] == "accept"
    assert body["mode"] == "deterministic"


def test_research_rejects_short_topic(monkeypatch):
    client = _client(monkeypatch)
    res = client.post("/api/research", json={"topic": "ab"})
    assert res.status_code == 422


def test_research_rejects_bad_depth(monkeypatch):
    client = _client(monkeypatch)
    res = client.post("/api/research", json={
        "topic": "RAG vs fine-tuning", "depth": "extreme"})
    assert res.status_code == 422


def test_research_stream_emits_progress_then_result(monkeypatch):
    def fake_run(topic, max_sources=5, depth="standard", progress=None):
        if progress:
            progress("Planner", "plan", "4 sub-questions")
            progress("Researcher", "research", "2 sources")
        return fake_result(topic)

    monkeypatch.setattr(app_module, "run_research", fake_run)
    client = TestClient(app_module.app)
    res = client.post("/api/research/stream", json={
        "topic": "RAG vs fine-tuning for enterprise QA"})
    assert res.status_code == 200
    assert "text/event-stream" in res.headers["content-type"]
    events = [json.loads(line[6:]) for line in res.text.splitlines()
              if line.startswith("data:")]
    types = [e["type"] for e in events]
    assert types[0] == "progress"
    assert types[-1] == "result"
    assert events[-1]["data"]["topic"] == "RAG vs fine-tuning for enterprise QA"


def test_research_stream_invalid_body_yields_error_event(monkeypatch):
    client = _client(monkeypatch)
    res = client.post("/api/research/stream", json={"topic": "ab"})
    events = [json.loads(line[6:]) for line in res.text.splitlines()
              if line.startswith("data:")]
    assert events and events[0]["type"] == "error"

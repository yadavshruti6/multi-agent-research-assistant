"""FastAPI entry point — one service serves the API *and* the frontend.

Endpoints:
    GET  /                        -> the single-page UI (static/index.html)
    GET  /api/health              -> liveness + mode (deterministic / llm-enhanced)
    POST /api/research            -> full structured ResearchResult (JSON)
    POST /api/research/stream     -> Server-Sent Events: progress + final result
    GET  /api/examples            -> example topics for the UI

Run locally:  uvicorn app:app --reload
Run on Render: uvicorn app:app --host 0.0.0.0 --port $PORT
"""

from __future__ import annotations

import json
import queue
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from research import __version__
from research.config import settings
from research.models import ResearchRequest
from research.pipeline import run_research

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(
    title="Multi-Agent Research Assistant",
    description=(
        "Planner, Researcher, Summarizer and Critic agents orchestrated with "
        "LangGraph. Free operation: DuckDuckGo + Wikipedia, deterministic "
        "summarisation, optional Gemini LLM node."
    ),
    version=__version__,
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

EXAMPLE_TOPICS = [
    "RAG vs fine-tuning for enterprise QA",
    "LangGraph vs CrewAI for multi-agent systems",
    "How do vector databases work?",
    "Retrieval-augmented generation",
    "AI agents in software engineering",
]


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((STATIC_DIR / "index.html").read_text(encoding="utf-8"))


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "version": __version__,
        "mode": "llm-enhanced" if settings.llm_enabled else "deterministic",
        "llm_available": settings.llm_enabled,
        "llm_model": settings.gemini_model if settings.llm_enabled else None,
        "env": settings.app_env,
    }


@app.get("/api/examples")
def examples() -> dict:
    return {"topics": EXAMPLE_TOPICS}


@app.post("/api/research")
def research(payload: dict) -> JSONResponse:
    try:
        request = ResearchRequest(**payload)
    except ValidationError as exc:
        return JSONResponse(status_code=422, content={"detail": exc.errors()})
    try:
        result = run_research(
            topic=request.topic,
            max_sources=request.max_sources,
            depth=request.depth,
        )
    except ValueError as exc:
        return JSONResponse(status_code=422, content={"detail": str(exc)})
    except RuntimeError as exc:
        return JSONResponse(status_code=502, content={"detail": str(exc)})
    return JSONResponse(status_code=200, content=result.model_dump())


@app.post("/api/research/stream")
async def research_stream(request: Request):
    """Stream progress events, then the final result, as SSE."""
    try:
        body = await request.json()
    except Exception:
        body = {}
    events: queue.Queue[dict | None] = queue.Queue()

    def _worker() -> None:
        try:
            req = ResearchRequest(**(body or {}))
        except ValidationError as exc:
            events.put({"type": "error", "detail": str(exc)})
            events.put(None)
            return

        def progress(agent: str, action: str, detail: str = "") -> None:
            events.put({"type": "progress", "agent": agent,
                        "action": action, "detail": detail})

        try:
            result = run_research(
                topic=req.topic, max_sources=req.max_sources,
                depth=req.depth, progress=progress)
            events.put({"type": "result", "data": result.model_dump()})
        except (ValueError, RuntimeError) as exc:
            events.put({"type": "error", "detail": str(exc)})
        finally:
            events.put(None)

    def _generate():
        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()
        while True:
            event = events.get()
            if event is None:
                break
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(_generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":  # pragma: no cover
    import uvicorn

    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=True)

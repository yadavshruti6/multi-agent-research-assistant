"""Multi-Agent AI Research Assistant.

Four specialised agents (Planner, Researcher, Summarizer, Critic) orchestrated
as a LangGraph StateGraph. Works with NO paid API key: free DuckDuckGo web
search + Wikipedia, deterministic extractive summarisation, and an OPTIONAL
Google Gemini free-tier LLM node (used only when GOOGLE_API_KEY is set).

Customised by Shruti Yadav (B.Tech ECE, IIIT Kota, 2027).
Architecture inspired by ResearchPilot by Salman5043 (Apache-2.0) — see
docs/RESEARCH-NOTES.md. All code in this package was written fresh for this
project; no files were copied from the original repository.
"""

__version__ = "1.0.0"

"""Tests for the free research tools — all HTTP is mocked, no network."""

from unittest.mock import Mock, patch

from research import tools
from tests.conftest import DDG_LITE_HTML, WIKI_JSON


class _FakeResponse:
    def __init__(self, text="", json_data=None, status=200, content_type="text/html"):
        self.text = text
        self._json = json_data or {}
        self.status_code = status
        self.headers = {"content-type": content_type}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._json


def test_ddg_lite_parser_decodes_real_urls():
    """Lite HTML -> real destination URLs (uddg decoding), titles, snippets."""
    with patch("research.tools.requests.get",
               return_value=_FakeResponse(text=DDG_LITE_HTML)):
        results = tools._ddg_lite_search("RAG vs fine-tuning", max_results=5)
    assert len(results) == 2
    assert results[0].url == "https://www.artiba.org/blog/rag-vs-fine-tuning"
    assert results[0].title.startswith("RAG vs. Fine-Tuning")
    assert "Compare RAG and fine-tuning" in results[0].snippet
    assert results[1].url == "https://www.databricks.com/blog/rag-vs-fine-tuning"
    assert all(r.origin == "duckduckgo" for r in results)


def test_ddg_lite_search_returns_empty_on_network_error():
    with patch("research.tools.requests.get", side_effect=RuntimeError("boom")):
        assert tools._ddg_lite_search("anything", 3) == []


def test_wikipedia_search_parses_api_response():
    with patch("research.tools.requests.get",
               return_value=_FakeResponse(json_data=WIKI_JSON,
                                          content_type="application/json")):
        results = tools.wikipedia_search("RAG", max_results=2)
    assert len(results) == 2
    assert results[0].url == (
        "https://en.wikipedia.org/wiki/Retrieval-augmented_generation")
    assert results[0].origin == "wikipedia"
    assert "generation" in results[0].snippet.lower()


def test_wikipedia_search_returns_empty_on_network_error():
    with patch("research.tools.requests.get", side_effect=RuntimeError("boom")):
        assert tools.wikipedia_search("anything") == []


def test_search_web_dedupes_and_assigns_ids():
    """Library + lite results with the same URL collapse to one, ids S1.."""
    lib = [Mock(id="", title="A", url="https://example.com/a", snippet="x",
                origin="duckduckgo")]
    # Build real Source objects instead of Mocks for the dedupe path.
    from research.models import Source
    lib = [Source(id="", title="A", url="https://example.com/a",
                  snippet="x", origin="duckduckgo")]
    lite = [Source(id="", title="A again", url="https://example.com/a/",
                   snippet="x", origin="duckduckgo"),
            Source(id="", title="B", url="https://example.com/b",
                   snippet="y", origin="duckduckgo")]
    with patch("research.tools._ddg_library_search", return_value=lib), \
         patch("research.tools._ddg_lite_search", return_value=lite):
        results = tools.search_web("q", max_results=5)
    assert [r.id for r in results] == ["S1", "S2"]
    assert [r.url for r in results] == ["https://example.com/a",
                                        "https://example.com/b"]


def test_fetch_url_text_strips_scripts_and_tags():
    html = ("<html><head><style>.x{}</style><script>alert(1)</script></head>"
            "<body><h1>Title here</h1><p>First real paragraph about RAG.</p>"
            "</body></html>")
    with patch("research.tools.requests.get",
               return_value=_FakeResponse(text=html)):
        text = tools.fetch_url_text("https://example.com/page")
    assert "First real paragraph about RAG" in text
    assert "alert(1)" not in text
    assert ".x{}" not in text


def test_fetch_url_text_returns_empty_on_failure():
    with patch("research.tools.requests.get", side_effect=RuntimeError("boom")):
        assert tools.fetch_url_text("https://example.com/page") == ""


def test_search_all_merges_web_and_wikipedia():
    from research.models import Source
    web = [Source(id="S1", title="A", url="https://example.com/a",
                  snippet="x", origin="duckduckgo")]
    wiki = [Source(id="S1", title="W", url="https://en.wikipedia.org/wiki/W",
                   snippet="w", origin="wikipedia")]
    with patch("research.tools.search_web", return_value=web), \
         patch("research.tools.wikipedia_search", return_value=wiki):
        results = tools.search_all("q", max_sources=5)
    assert len(results) == 2
    assert [r.id for r in results] == ["S1", "S2"]
    assert results[1].origin == "wikipedia"

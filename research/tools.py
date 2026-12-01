"""Free, no-key research tools.

Three tools, all usable without any API key or payment:

1. :func:`search_web` — DuckDuckGo web search. Tries the ``ddgs`` /
   ``duckduckgo_search`` library first; if that backend fails (it depends on
   a search backend that some networks block), falls back to scraping
   ``lite.duckduckgo.com`` with plain ``requests`` + the standard library.
   The lite fallback decodes DuckDuckGo's redirect links to recover the real
   destination URL, so sources are always real, clickable URLs.
2. :func:`wikipedia_search` — the free MediaWiki search API.
3. :func:`fetch_url_text` — fetches a page and extracts readable text with
   only the standard-library HTML parser (no BeautifulSoup dependency).

Every function degrades gracefully: on any network error it returns ``[]``
or ``""`` instead of raising, so one dead source never kills a run. The
pipeline only fails if *all* tools return nothing.
"""

from __future__ import annotations

import html as html_lib
import re
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, unquote, urlparse

import requests

from research.config import settings
from research.models import Source

HEADERS = {
    "User-Agent": (
        "multi-agent-research-assistant/1.0 (portfolio demo; "
        "contact: shrutiyadav7861@gmail.com)"
    )
}
DDG_LITE_URL = "https://lite.duckduckgo.com/lite/"
WIKI_API_URL = "https://en.wikipedia.org/w/api.php"


def _clean(text: str) -> str:
    """Unescape HTML entities/tags and collapse whitespace."""
    text = re.sub(r"<[^>]+>", " ", text)
    text = html_lib.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def _normalise_url(url: str) -> str:
    parsed = urlparse(url.strip())
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/") or "/"
    return f"{parsed.scheme or 'https'}://{host}{path}"


def _unwrap_ddg_redirect(url: str) -> str:
    """Decode a DuckDuckGo ``/l/?uddg=<real-url>`` redirect link."""
    parsed = urlparse(url)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        target = parse_qs(parsed.query).get("uddg", [""])[0]
        if target:
            return unquote(target)
    if url.startswith("//"):
        return "https:" + url
    return url


def _ddg_library_search(query: str, max_results: int) -> list[Source]:
    """Search via the ``ddgs`` / ``duckduckgo_search`` package, if usable."""
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
    except ImportError:
        return []
    try:
        with DDGS() as ddgs:
            rows = list(ddgs.text(query, max_results=max_results))
    except Exception:
        return []  # backend blocked/unreachable -> caller falls back to lite
    out: list[Source] = []
    for row in rows:
        url = (row.get("href") or "").strip()
        title = _clean(row.get("title") or "")
        if not url or not title:
            continue
        out.append(
            Source(id="", title=title, url=url,
                   snippet=_clean(row.get("body") or ""), origin="duckduckgo")
        )
    return out


def _ddg_lite_search(query: str, max_results: int) -> list[Source]:
    """Search by fetching lite.duckduckgo.com HTML and parsing result links."""
    try:
        resp = requests.get(
            DDG_LITE_URL, params={"q": query}, headers=HEADERS,
            timeout=settings.request_timeout,
        )
        resp.raise_for_status()
    except Exception:
        return []
    page = resp.text
    # Result titles: <a ... class='result-link' ...>Title</a> (href precedes class)
    link_re = re.compile(
        r"<a[^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>", re.S | re.I
    )
    href_re = re.compile(r'href="([^"]+)"', re.I)
    snippet_re = re.compile(
        r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>", re.S | re.I
    )
    titles = link_re.findall(page)
    # hrefs must be pulled from the full <a ...> tag, not the inner text
    tags = re.findall(r"<a[^>]*class=['\"]result-link['\"][^>]*>", page, re.I)
    snippets = snippet_re.findall(page)
    out: list[Source] = []
    for i, title_html in enumerate(titles[:max_results]):
        if i >= len(tags):
            break
        href_m = href_re.search(tags[i])
        if not href_m:
            continue
        url = _unwrap_ddg_redirect(href_m.group(1))
        if "duckduckgo.com" in urlparse(url).netloc:
            continue
        snippet = _clean(snippets[i]) if i < len(snippets) else ""
        out.append(
            Source(id="", title=_clean(title_html), url=url,
                   snippet=snippet, origin="duckduckgo")
        )
    return out


def _dedupe(sources: list[Source]) -> list[Source]:
    seen: set[str] = set()
    out: list[Source] = []
    for src in sources:
        key = _normalise_url(src.url)
        if key in seen:
            continue
        seen.add(key)
        out.append(src)
    return out


def _assign_ids(sources: list[Source]) -> list[Source]:
    for i, src in enumerate(sources, start=1):
        src.id = f"S{i}"
    return sources


def search_web(query: str, max_results: int = 5) -> list[Source]:
    """DuckDuckGo web search (library first, lite-HTML fallback), deduped."""
    results = _ddg_library_search(query, max_results)
    if len(results) < max_results:
        results = _dedupe(results + _ddg_lite_search(query, max_results))
    return _assign_ids(_dedupe(results)[:max_results])


def wikipedia_search(query: str, max_results: int = 3) -> list[Source]:
    """Free MediaWiki search API — good for definitions and background."""
    try:
        resp = requests.get(
            WIKI_API_URL,
            params={"action": "query", "list": "search", "srsearch": query,
                    "srlimit": max_results, "format": "json"},
            headers=HEADERS, timeout=settings.request_timeout,
        )
        resp.raise_for_status()
        hits = resp.json().get("query", {}).get("search", [])
    except Exception:
        return []
    out: list[Source] = []
    for hit in hits:
        title = hit.get("title", "")
        if not title:
            continue
        url = "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")
        out.append(Source(id="", title=title, url=url,
                          snippet=_clean(hit.get("snippet", "")),
                          origin="wikipedia"))
    return _assign_ids(out)


def search_all(query: str, max_sources: int = 5) -> list[Source]:
    """Web + Wikipedia merged and deduped, capped at ``max_sources`` + wiki.

    Wikipedia contributes at most 2 extra sources so the result stays
    web-led but always has encyclopaedic background when available.
    """
    web = search_web(query, max_results=max_sources)
    wiki = wikipedia_search(query, max_results=2)
    merged = _dedupe(web + wiki)
    return _assign_ids(merged[: max_sources + 2])


class _TextExtractor(HTMLParser):
    """Standard-library readable-text extractor (skips script/style/nav)."""

    SKIP = {"script", "style", "noscript", "nav", "header", "footer"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in self.SKIP:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        if tag in {"p", "h1", "h2", "h3", "li", "tr", "br"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            text = data.strip()
            if text:
                self.parts.append(text + " ")


def fetch_url_text(url: str, max_chars: int = 6000) -> str:
    """Fetch a URL and return its readable text (``""`` on any failure)."""
    try:
        resp = requests.get(url, headers=HEADERS,
                            timeout=settings.request_timeout)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "")
        if "html" not in content_type and "<html" not in resp.text[:500].lower():
            return _clean(resp.text)[:max_chars]
        parser = _TextExtractor()
        parser.feed(resp.text)
        text = _clean(" ".join(parser.parts))
        return text[:max_chars]
    except Exception:
        return ""


def polite_pause(seconds: float = 0.4) -> None:
    """Small delay between web requests so we are polite to free services."""
    time.sleep(seconds)

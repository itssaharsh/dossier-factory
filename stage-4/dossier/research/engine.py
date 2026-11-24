"""The research build: gather evidence within the budget, decide the six fields."""
from __future__ import annotations

import os
import re
from typing import Any, Callable, Optional

from . import support
from . import decide
from .decide import Evidence, host_of, is_own_site
from .gather import RENDER_COST, Gatherer, Served
from .support import FIELDS

FIELD_QUERY_WORDS = {
    "legal_name": "registered name legal name",
    "hq_city": "headquartered in based in",
    "ceo": "chief executive officer CEO",
    "founded_year": "founded established incorporated",
    "headcount_range": "employees headcount staff",
    "funding_total": "raised funding investment",
    "executives": "chief financial officer CFO chief operating officer COO chief technology officer CTO",
}


RESERVE_RESEARCH = 25   # units kept for the research run while pages are read
MAX_READ = 8            # pages read in full per step
MAX_RENDER = 6          # pages read rendered
RENDER_UNMARKED_OWN = False  # also render own-site pages that show no sign of script-filled content


def normalise_domain(domain: str) -> str:
    d = (domain or "").strip().lower()
    d = re.sub(r"^[a-z][a-z0-9+.-]*://", "", d)
    d = d.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    return d.rstrip(".")


def run_build(domain: str, *, budget: Any = 80, deadline_s: float = 280.0,
              cancelled: Callable[[], bool] = lambda: False, router: Any = None, **kw):
    from . import BuildResult

    domain = normalise_domain(domain)
    g = Gatherer(domain, budget=budget, deadline_s=deadline_s, cancelled=cancelled, router=router, **kw)
    ev = Evidence(domain)
    try:
        _plan(g, ev, domain)
    except Exception:  # noqa: BLE001  a build never raises; what was gathered still counts
        pass
    finally:
        g.close()
    return BuildResult(ok=g.successes > 0, spent_units=min(g.spent, 80), fields=ev.decide(),
                       calls=list(g.calls), pages=list(g.pages), page_versions=ev.page_versions())


class Pool:
    """URLs seen so far, what is known of each, and which were read in full."""

    def __init__(self, domain: str):
        self.domain = domain
        self.info: dict[str, dict[str, Any]] = {}

    def add(self, s: Served, full: bool) -> None:
        d = self.info.setdefault(s.url, {"full": False, "text": "", "title": ""})
        d["full"] = d["full"] or full
        if len(s.text) > len(d["text"]):
            d["text"] = s.text
        d["title"] = d["title"] or s.title

    def rank(self, url: str) -> tuple:
        d = self.info[url]
        blob = (d["title"] + "\n" + d["text"])
        names_domain = bool(support.occurrences(blob, self.domain))
        names_company = bool(support.occurrences(blob, support.company_name(self.domain)))
        return (0 if is_own_site(url, self.domain) else 1, 0 if names_domain else 1,
                0 if names_company else 1, url)

    def unread(self) -> list[str]:
        """Pages seen only in part (a snippet or a cut-off body), best first."""
        urls = [u for u, d in self.info.items() if not d["full"] and self.rank(u)[:3] != (1, 1, 1)]
        return sorted(urls, key=self.rank)


def _search(g: Gatherer, query: str, depth: str, **kw):
    """A search through nimble; when nimble could not answer it (refusals that outlasted their retries), through
    tavily (8 units, lite) when it is configured."""
    served = g.search("nimble", query, depth, **kw)
    if served is None and os.environ.get("TAVILY_API_KEY") and not g.cancelled():
        served = g.search("tavily", query, "lite")
    return served


def _ingest(ev: Evidence, pool: Pool, served: list[Served], live: bool) -> None:
    for s in served:
        full = (s.complete or s.source == "extract"
                or (not live and s.source == "search" and s.depth == "fast" and len(s.text) < 1400))
        pool.add(s, full)
        ev.add_text(s.url, s.provider, s.text, complete=s.complete or s.source == "extract",
                    rendered=s.rendered)


def _plan(g: Gatherer, ev: Evidence, domain: str) -> None:
    pool = Pool(domain)
    name = support.company_name(domain).title()

    # 1. the one search whose query is exactly the normalised domain
    served = _search(g, domain, "fast", retry_timeout=True)
    if served is None:
        return
    _ingest(ev, pool, served, g.live)

    # 2. the company's name finds the pages that do not mention the domain
    if g.can_start(5):
        served = _search(g, name, "fast")
        if served:
            _ingest(ev, pool, served, g.live)

    # 3. cheap searches naming the company and one field's phrases: they surface the remaining pages
    todo = list(FIELD_QUERY_WORDS)  # every candidate of every field counts, so every field's phrases are searched
    todo = todo[:max(0, g.remaining_units() - RESERVE_RESEARCH)]
    if todo:
        queries = [f"{name} {FIELD_QUERY_WORDS[f]}" for f in todo]
        for served in g.search_many("nimble", queries, "lite"):
            _ingest(ev, pool, served, g.live)

    # 4. read, in full, the pages seen only in part: own site and exact-domain pages first
    reserve = RESERVE_RESEARCH if g.remaining_units() >= RESERVE_RESEARCH + 4 else 0
    picks = pool.unread()[:max(0, min(MAX_READ, g.remaining_units() - reserve))]
    if picks:
        _ingest(ev, pool, g.extract(picks), g.live)

    # 5. one research run: the pages its claims cite are evidence whether or not a claim is supported
    cited: list[str] = []
    if g.can_start(25, min_left=75):
        query = (f"Research the company with web domain {domain}. "
                 f"Find its {', '.join(FIELDS)}.")
        claims = g.research(query)
        if claims is not None:
            for c in claims.citations:
                if c["url"] not in cited:
                    cited.append(c["url"])
    todo_urls = [u for u in cited if not ev.has_url(u)]
    todo_urls = todo_urls[:max(0, min(MAX_READ, g.remaining_units()))]
    if todo_urls:
        _ingest(ev, pool, g.extract(todo_urls), g.live)

    # 6. browser text: pages whose text says a browser fills part of it in are read rendered
    def can_yield(u: str) -> bool:
        """Only a page that can yield a candidate for this company is worth a render (cost finding C2-1):
        its own site, or a page whose text names the exact domain or the company."""
        if is_own_site(u, domain):
            return True
        t = ev.best_text(u)
        return bool(support.occurrences(t, domain) or support.occurrences(t, support.company_name(domain)))

    marked = [u for u in ev.versions
              if not ev.is_rendered(u) and decide.has_js_marker(ev.best_text(u)) and can_yield(u)]
    marked.sort(key=lambda u: (0 if is_own_site(u, domain) else 1, u))
    if RENDER_UNMARKED_OWN:
        marked += [u for u in sorted(ev.versions) if is_own_site(u, domain) and u not in marked
                   and not ev.is_rendered(u)]
    marked = marked[:max(0, min(MAX_RENDER, g.remaining_units() // RENDER_COST))]
    if marked:
        _ingest(ev, pool, g.extract(marked, render=True), g.live)

    # 7. originals: a candidate's page that is a copy points at its original; the build obtains each original
    #    it needs (at most three hops, one unit each) to know the page's origin
    for _ in range(3):
        need = [u for u in ev.missing_originals() if u not in ev.originals][:max(0, g.remaining_units())]
        if not need or not g.can_start(1):
            break
        got = g.extract(need)
        served = {s.url for s in got}
        for s in got:
            ev.add_original(s.url, s.text)
        for u in need:
            if u not in served:
                ev.failed_originals.add(u)  # no provider served it: its host stands in

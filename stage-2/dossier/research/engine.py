"""The research build: gather evidence within the budget, decide the six fields."""
from __future__ import annotations

import os
import re
from typing import Any, Callable, Optional

from . import support
from .decide import Evidence, host_of, is_own_site
from .gather import Gatherer, Served
from .support import FIELDS

FIELD_QUERY_WORDS = {
    "legal_name": "registered name legal name",
    "hq_city": "headquartered in based in",
    "ceo": "chief executive officer CEO",
    "founded_year": "founded established incorporated",
    "headcount_range": "employees headcount staff",
    "funding_total": "raised funding investment",
}


def normalise_domain(domain: str) -> str:
    d = (domain or "").strip().lower()
    d = re.sub(r"^[a-z][a-z0-9+.-]*://", "", d)
    d = d.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    return d.rstrip(".")


def run_build(domain: str, *, budget: int = 80, deadline_s: float = 280.0,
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
                       calls=list(g.calls), pages=list(g.pages))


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

    def targets(self, *, own_only: bool = False) -> list[str]:
        urls = [u for u, d in self.info.items() if not d["full"]]
        if own_only:
            urls = [u for u in urls if is_own_site(u, self.domain)]
        else:
            urls = [u for u in urls if self.rank(u)[:3] != (1, 1, 1)]
        return sorted(urls, key=self.rank)


def _ingest(ev: Evidence, pool: Pool, served: list[Served], live: bool) -> None:
    for s in served:
        full = s.complete or s.source == "extract" or (not live and s.source == "search" and s.depth == "fast" and len(s.text) < 1400)
        pool.add(s, full)
        ev.add_text(s.url, s.provider, s.text, complete=s.complete or s.source == "extract", source=s.source)


def _plan(g: Gatherer, ev: Evidence, domain: str) -> None:
    pool = Pool(domain)

    # 1. the one search whose query is exactly the normalised domain
    served = g.search("nimble", domain, "fast", retry_timeout=True)
    if served is None and os.environ.get("TAVILY_API_KEY"):
        served = g.search("tavily", domain, "lite")
    if served is None:
        return
    _ingest(ev, pool, served, g.live)

    # 2. the company's own site first: read own pages seen only in part
    own = pool.targets(own_only=True)
    if g.live and not any(is_own_site(u, domain) for u in pool.info):
        own = [f"https://{domain}/"] + own
    if own and (ev.unresolved() or _needs_own(ev)):
        _ingest(ev, pool, g.extract(own[:6]), g.live)

    # 3. fields still unknown: cheap searches with other queries (they also find URLs)
    todo = list(ev.unresolved())[:max(0, g.remaining_units())]
    if todo:
        name = support.company_name(domain).title()
        queries = [f"{name} {FIELD_QUERY_WORDS[f]}" for f in todo]
        for served in g.search_many("nimble", queries, "lite"):
            _ingest(ev, pool, served, g.live)

    # 4. one research run for the fields the pages did not settle
    if ev.unresolved() and g.can_start(25, min_left=75):
        query = (f"Research the company with web domain {domain}. "
                 f"Find its {', '.join(FIELDS)}.")
        claims = g.research(query)
        if claims is not None:
            for c in claims.citations:
                f = c["field"]
                if f not in FIELDS:
                    continue
                claimed = claims.structured.get(f)
                if claimed is None:
                    continue
                ev.add_excerpt(c["url"], "nimble", c["excerpt"], source="research", only={f: claimed})

    # 6. read the pages that name the exact domain or the company, best first, a few at a time
    for _ in range(3):
        if not ev.unresolved():
            break
        picks = pool.targets()[:max(0, min(3, g.remaining_units()))]
        if not picks:
            break
        _ingest(ev, pool, g.extract(picks), g.live)


def _needs_own(ev: Evidence) -> bool:
    return len(ev.own_resolved()) < len(FIELDS)

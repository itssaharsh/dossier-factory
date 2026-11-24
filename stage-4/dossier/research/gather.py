"""Provider access: every call goes through `web_router`; cost, time and retries are accounted here."""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Optional
from urllib.parse import urlsplit

from .budget import Budget
from .support import FIELDS

SEARCH_COST = {"nimble": {"lite": 1, "fast": 5, "deep": 15}, "tavily": {"lite": 8, "fast": 16, "deep": 16}}
EXTRACT_COST = {"nimble": 1, "tavily": 2}
RENDER_COST = 3  # nimble extract with render: 3 per URL
RESEARCH_COST = 25

MIN_CALL_WAIT = 30.0     # a call is never started with less than this left, so none is given up before 30 s
SEARCH_TIMEOUT = 60.0
EXTRACT_TIMEOUT = 60.0
RESEARCH_CREATE_TIMEOUT = 60.0
RESEARCH_WAIT = 170.0
RESEARCH_MIN_LEFT = 75.0
MAX_ATTEMPTS = 4          # a refused call (5xx / 429) is retried up to 3 times

RESEARCH_SCHEMA = {
    "type": "object",
    "properties": {
        "legal_name": {"type": ["string", "null"], "description": "registered legal name of the company"},
        "hq_city": {"type": ["string", "null"], "description": "city of the headquarters, no region or country"},
        "ceo": {"type": ["string", "null"], "description": "full name of the chief executive"},
        "founded_year": {"type": ["integer", "null"], "description": "year the company was founded"},
        "headcount_range": {"type": ["string", "null"],
                            "description": "employee count range: 1-10, 11-50, 51-200, 201-500, 501-1000, "
                                           "1001-5000, 5001-10000 or 10001+"},
        "funding_total": {"type": ["integer", "null"],
                          "description": "total equity funding raised, whole US dollars"},
    },
    "additionalProperties": False,
}


@dataclass
class Served:
    url: str
    provider: str
    title: str
    text: str
    complete: bool          # False: the text may be cut off (a snippet or truncated body)
    source: str             # search | extract
    depth: str = ""          # search depth
    rendered: bool = False   # the text a browser showed (nimble extract with render)


@dataclass
class ResearchClaims:
    structured: dict[str, Any]
    citations: list[dict[str, str]]  # {url, field, excerpt}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def tavily_configured() -> bool:
    return bool(os.environ.get("TAVILY_API_KEY"))


def is_live() -> bool:
    base = os.environ.get("NIMBLE_BASE_URL")
    if not base:
        return True
    return (urlsplit(base).hostname or "").lower().endswith("sdk.nimbleway.com")


def _dump(obj: Any) -> str:
    try:
        return json.dumps(obj, default=str, ensure_ascii=False)
    except (TypeError, ValueError):
        return repr(obj)


_ROUTERS: dict[tuple, Any] = {}
_ROUTERS_LOCK = threading.Lock()


def build_router(timeout: float = SEARCH_TIMEOUT):
    """The process' WebRouter (one per configuration, shared by every build); Nimble is the default,
    Tavily is configured when its base URL is set."""
    if "NIMBLE_BASE_URL" in os.environ and not os.environ["NIMBLE_BASE_URL"].strip():
        del os.environ["NIMBLE_BASE_URL"]  # an empty value counts as set and breaks every call
    key = (os.environ.get("NIMBLE_BASE_URL"), os.environ.get("TAVILY_BASE_URL"),
           os.environ.get("NIMBLE_API_KEY"), os.environ.get("TAVILY_API_KEY"), timeout)
    with _ROUTERS_LOCK:
        if key not in _ROUTERS:
            _ROUTERS[key] = _new_router(timeout)
        return _ROUTERS[key]


def _new_router(timeout: float):
    from web_router import Provider, WebRouter

    cfg: dict[str, dict[str, Any]] = {"nimble": {"max_retries": 0, "timeout": timeout}}
    base = os.environ.get("NIMBLE_BASE_URL")
    if base:
        cfg["nimble"]["base_url"] = base
    tbase = os.environ.get("TAVILY_BASE_URL", "").strip()
    if tbase:
        cfg["tavily"] = {"api_base_url": tbase}
    return WebRouter(Provider.NIMBLE, provider_config=cfg)


class _Started(Exception):
    """Raised for a failure after the provider accepted a run: its units are spent."""

    def __init__(self, original: BaseException):
        super().__init__(str(original))
        self.original = original


class Gatherer:
    def __init__(self, domain: str, *, budget: Any = 80, deadline_s: float = 280.0,
                 cancelled: Callable[[], bool] = lambda: False, router: Any = None,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep, live: Optional[bool] = None):
        self.domain = domain
        self.ledger = budget if isinstance(budget, Budget) else Budget(int(budget))
        self.deadline_s = float(deadline_s)
        self.cancelled = cancelled
        self._router = router
        self.clock = clock
        self.sleep = sleep
        self.live = is_live() if live is None else live
        self.t0 = clock()
        self.lock = threading.Lock()
        self.tl = threading.local()  # status of this thread's last call
        self.calls: list[dict[str, Any]] = []
        self.pages: list[dict[str, Any]] = []
        self.successes = 0
        self.pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="research")
        self.exact_search_done = False
        self.router_error: Optional[str] = None
        self.consec_fail: dict[str, int] = {}
        self.ok_calls: dict[str, int] = {}

    # ------------------------------------------------------------------ plumbing
    @property
    def router(self):
        if self._router is None:
            try:
                self._router = build_router()
            except Exception as exc:  # missing key, missing package, ...
                self.router_error = f"{type(exc).__name__}: {exc}"
                raise
        return self._router

    def elapsed(self) -> float:
        return self.clock() - self.t0

    def left(self) -> float:
        return self.deadline_s - self.elapsed()

    @property
    def spent(self) -> int:
        return self.ledger.spent

    def remaining_units(self) -> int:
        return self.ledger.remaining

    def down(self, provider: str) -> bool:
        """A provider that keeps refusing every call is not asked again in this build."""
        with self.lock:
            limit = 2 if self.ok_calls.get(provider, 0) == 0 else 3
            return self.consec_fail.get(provider, 0) >= limit

    def can_start(self, units: int, min_left: float = MIN_CALL_WAIT + 2, provider: str = "") -> bool:
        if self.cancelled():
            return False
        if provider and self.down(provider):
            return False
        if self.left() < min_left:
            return False
        return self.ledger.can_afford(units)

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def _refused(exc: BaseException) -> Optional[int]:
        """The error status of a call the provider refused (it costs nothing), else None."""
        from web_router.exceptions import ProviderError

        try:
            from web_router.exceptions_typed import ExtractFailedError
        except Exception:  # pragma: no cover
            ExtractFailedError = ()  # type: ignore[assignment]
        if isinstance(exc, _Started) or (ExtractFailedError and isinstance(exc, ExtractFailedError)):
            return None  # answered, with no page: not refused, costs its units
        if isinstance(exc, ProviderError):
            status = getattr(exc, "status_code", None)
            if isinstance(status, int) and status >= 400:
                return status
        try:
            from web_router.exceptions_budget import BudgetExceededError

            if isinstance(exc, BudgetExceededError):
                return -1  # never sent
        except Exception:  # pragma: no cover
            pass
        return None

    def _invoke(self, *, provider: str, kind: str, units: int, info: dict[str, Any],
                fn: Callable[[], Any], timeout: float, raw_of: Callable[[Any], Any],
                retry_timeout: bool = False) -> Any:
        """Run one provider call with budget reserved before it; returns the result or None."""
        attempt = 0
        while True:
            if not self.can_start(units, provider=provider):
                return None
            token = self.ledger.reserve(units, {"provider": provider, "kind": kind, "units": units, **info})
            if token is None:  # reserved BEFORE the call; a cap never exceeded
                return None
            wait = max(1.0, min(timeout, self.left() - 2.0))
            rec: dict[str, Any] = {"provider": provider, "kind": kind, **info, "units": units,
                                   "started_at": now_iso()}
            fut = self.pool.submit(fn)
            result = None
            err: Optional[BaseException] = None
            try:
                result = fut.result(timeout=wait + 3.0)
            except FutureTimeout:
                err = TimeoutError(f"no answer within {wait:.0f}s")
            except BaseException as exc:  # noqa: BLE001
                err = exc
            rec["finished_at"] = now_iso()
            self.tl.status = 200 if err is None else None
            if err is None:
                self.ledger.settle(token, units)
                rec["status"] = 200
                rec["response"] = _dump(raw_of(result))
                with self.lock:
                    self.calls.append(rec)
                    self.successes += 1
                    self.consec_fail[provider] = 0
                    self.ok_calls[provider] = self.ok_calls.get(provider, 0) + 1
                return result
            status = self._refused(err)
            if status is not None:
                self.ledger.settle(token, 0)
                rec["units"] = 0
                rec["status"] = status if status > 0 else "not_sent"
            else:
                orig = err.original if isinstance(err, _Started) else err
                if isinstance(orig, TimeoutError) or getattr(orig, "kind", "") == "timeout" \
                        or type(orig).__name__ in ("DeadlineExceededError", "ResearchTimeoutError"):
                    rec["status"] = "timeout"
                elif type(orig).__name__ == "ExtractFailedError":
                    rec["status"] = "no_page"  # answered, with no page for the URL: costs its units
                else:
                    rec["status"] = getattr(orig, "status_code", None) or "connection_error"
            rec["response"] = f"{type(err).__name__}: {err}"
            self.tl.status = rec["status"]
            with self.lock:
                self.calls.append(rec)
            retryable = (status is not None and status > 0 and (status == 429 or status >= 500)) or \
                        (status is None and retry_timeout and rec["status"] == "timeout")
            if not retryable or attempt + 1 >= MAX_ATTEMPTS:
                if rec["status"] != "no_page":
                    with self.lock:
                        self.consec_fail[provider] = self.consec_fail.get(provider, 0) + 1
                return None
            attempt += 1
            if status == 429:
                self.sleep(1.1)
            elif status is None:
                pass
            else:
                self.sleep((1.0, 2.0, 3.0)[attempt - 1] if self.live else (0.3, 0.6, 0.9)[attempt - 1])

    # ------------------------------------------------------------------ search
    def search(self, provider: str, query: str, depth: str, *, max_results: int = 10,
               retry_timeout: bool = False) -> Optional[list[Served]]:
        units = SEARCH_COST[provider][depth]
        router = self.router

        def go():
            return router.search(query, provider=provider, search_depth=depth, max_results=max_results,
                                 data_apis=False)

        resp = self._invoke(provider=provider, kind="search", units=units,
                            info={"query": query, "depth": depth, "max_results": max_results},
                            fn=go, timeout=SEARCH_TIMEOUT, raw_of=lambda r: r.raw, retry_timeout=retry_timeout)
        if resp is None:
            return None
        out = []
        items = (resp.raw or {}).get("results") if isinstance(resp.raw, dict) else None
        results = items if isinstance(items, list) and len(items) == len(resp.results) else None
        for i, r in enumerate(resp.results):
            text = r.content or r.description or ""
            if results is not None and isinstance(results[i], dict):
                it = results[i]
                text = it.get("content") or it.get("raw_content") or it.get("description") or text
                raw_content = it.get("raw_content")
                if raw_content:
                    text = raw_content
            complete = depth == "deep"
            s = Served(url=r.url, provider=provider, title=r.title or "", text=text,
                       complete=complete, source="search", depth=depth)
            out.append(s)
            self._record_page(s)
        return out

    def search_many(self, provider: str, queries: list[str], depth: str) -> list[list[Served]]:
        """Several searches at once (each its own call, retried on its own); results in query order."""
        futs = [self.pool.submit(self.search, provider, q, depth) for q in queries]
        out = []
        for f in futs:
            try:
                out.append(f.result() or [])
            except Exception:  # noqa: BLE001
                out.append([])
        return out

    # ------------------------------------------------------------------ extract
    def extract(self, urls: list[str], render: bool = False) -> list[Served]:
        """Nimble extract, one call per URL (1 unit each, 3 with render), a few in parallel.  A URL whose
        nimble call failed (a refusal that outlasted its retries, a timeout) is tried through tavily
        (2 units) when it is configured: the other provider."""
        urls = list(dict.fromkeys(urls))
        if not urls:
            return []
        results: list[Optional[Served]] = [None] * len(urls)

        def attempt(provider: str, url: str) -> Optional[Served]:
            router = self.router

            def go():
                if provider == "nimble" and render:
                    return router.extract([url], provider="nimble", timeout=None,
                                          provider_options={"render": True})
                return router.extract([url], provider=provider, timeout=None)

            units = (RENDER_COST if render else EXTRACT_COST["nimble"]) if provider == "nimble" else EXTRACT_COST["tavily"]
            resp = self._invoke(provider=provider, kind="extract", units=units,
                                info={"urls": [url], "render": render and provider == "nimble"}, fn=go,
                                timeout=EXTRACT_TIMEOUT, raw_of=lambda r: r.raw)
            if resp is None or not resp.documents:
                return None
            doc = resp.documents[0]
            text = doc.content or ""
            raw = resp.raw if isinstance(resp.raw, list) and resp.raw else None
            if provider == "nimble" and raw and isinstance(raw[0], dict):
                md = ((raw[0].get("data") or {}).get("markdown"))
                if isinstance(md, str) and md:
                    text = md
            return Served(url=url, provider=provider, title="", text=text, complete=True,
                          source="extract", rendered=render and provider == "nimble")

        def one(i: int, url: str) -> None:
            got = None
            if not self.down("nimble"):
                got = attempt("nimble", url)
                if got is None and getattr(self.tl, "status", None) == "no_page":
                    return  # the provider answered: there is no page at that URL
            if got is None and not render and tavily_configured():
                got = attempt("tavily", url)
            results[i] = got

        workers = 4 if len(urls) > 1 else 1
        futs = []
        with ThreadPoolExecutor(max_workers=workers) as ex:
            for i, u in enumerate(urls):
                futs.append(ex.submit(one, i, u))
            for f in futs:
                try:
                    f.result()
                except Exception:  # noqa: BLE001  (one URL failing never stops the others)
                    pass
        out = [r for r in results if r is not None]
        for s_ in out:
            self._record_page(s_)
        return out

    # ------------------------------------------------------------------ research
    def research(self, query: str) -> Optional[ResearchClaims]:
        if not self.can_start(RESEARCH_COST, min_left=RESEARCH_MIN_LEFT):
            return None
        router = self.router
        holder: dict[str, Any] = {}

        def go():
            job = router.submit_research(query, provider="nimble", output_schema=RESEARCH_SCHEMA)
            holder["job"] = job
            wait = max(10.0, min(RESEARCH_WAIT, self.left() - 8.0))
            try:
                return job.result(timeout=wait)
            except BaseException as exc:  # noqa: BLE001
                raise _Started(exc) from exc

        resp = self._invoke(provider="nimble", kind="research", units=RESEARCH_COST,
                            info={"query": query, "fields": sorted(FIELDS)}, fn=go,
                            timeout=RESEARCH_WAIT + RESEARCH_CREATE_TIMEOUT,
                            raw_of=lambda r: {"structured": r.structured, "answer": r.answer, "raw": r.raw,
                                              "citations": [c.model_dump() for c in r.citations]})
        if resp is None:
            return None
        structured = resp.structured if isinstance(resp.structured, dict) else {}
        cites = []
        for c in resp.citations or []:
            fld = (c.field or "")
            fld = fld[2:] if fld.startswith("$.") else fld
            excerpts = []
            if c.snippet:
                excerpts.append(c.snippet)
            for e in (c.extra or {}).get("excerpts") or []:
                if isinstance(e, str) and e not in excerpts:
                    excerpts.append(e)
            for e in excerpts:
                cites.append({"url": c.url, "field": fld, "excerpt": e, "title": c.title or ""})
        for c in cites:
            self.pages.append({"url": c["url"], "provider": "nimble", "title": c["title"],
                               "text": c["excerpt"], "partial": True})
        return ResearchClaims(structured=structured, citations=cites)

    # ------------------------------------------------------------------ pages
    def _record_page(self, s: Served) -> None:
        with self.lock:
            self.pages.append({"url": s.url, "provider": s.provider, "title": s.title, "text": s.text})

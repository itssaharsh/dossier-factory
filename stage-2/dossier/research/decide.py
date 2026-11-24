"""Decide each field from the evidence: one supported value, cited by supporting excerpts only."""
from __future__ import annotations

import re
from dataclasses import dataclass, field as dc_field
from typing import Any, Iterable, Optional
from urllib.parse import urlsplit

from . import support
from .. import selection
from .support import FIELDS

MAX_EXCERPT = 500
MAX_CITATIONS = 3
_END = re.compile(r"[.!?][\"”’)]*$")


@dataclass
class Candidate:
    field: str
    value: Any
    url: str
    excerpt: str
    provider: str
    source: str  # search | extract | research
    kind: str = ""  # page kind from header (own, filing, news, aggregator) or ""
    when: str = ""  # Effective / Published header, for recency
    own: bool = False
    published_at: Optional[str] = None
    names_domain: bool = False
    verified: bool = True  # the excerpt is inside a page text this build was served


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


VALID_KINDS = ("own", "filing", "news", "aggregator")


def kind_of(headers: dict, url: str, domain: str) -> str:
    """Stage 2 "Page kind": the Kind header when valid, else own for the company's host, else aggregator."""
    k = (headers.get("Kind") or "").strip()
    if k in VALID_KINDS:
        return k
    return "own" if host_of(url) == domain else "aggregator"


def is_own_site(url: str, domain: str) -> bool:
    h = host_of(url)
    return h == domain or h.endswith("." + domain)


def find_support(sentence: str, field: str, domain: str) -> Optional[tuple[Any, str]]:
    """(value, excerpt): the whole sentence (whitespace runs as one space, 1..500 chars) when it supports a value."""
    s = support.normalise_ws(sentence)
    if not s or len(s) > MAX_EXCERPT:
        return None
    v = support.supported_value(s, field, domain)
    return (v, s) if v is not None else None


def sentences_of(text: str, complete: bool) -> tuple[dict[str, str], list[str]]:
    headers_lines, prose = support.split_page(text)
    headers = support.header_dict(headers_lines)
    sents = support.split_sentences(prose)
    if sents and not complete and (not _END.search(sents[-1]) or support._ends_dotted_suffix(sents[-1], len(sents[-1]))):
        sents = sents[:-1]  # a cut-off last sentence is not evidence
    return headers, sents


class Evidence:
    def __init__(self, domain: str):
        self.domain = domain
        self.cands: list[Candidate] = []
        self.page_info: dict[str, dict[str, str]] = {}
        self._seen: set[tuple] = set()
        self.texts: dict[str, list[str]] = {}
        self.domain_pages: set[str] = set()

    # -- intake -------------------------------------------------------------
    def add_text(self, url: str, provider: str, text: str, *, complete: bool, source: str) -> int:
        headers, sents = sentences_of(text, complete)
        if headers:
            self.page_info.setdefault(url, headers)
        info = self.page_info.get(url, {})
        self.texts.setdefault(url, []).append(support.normalise_ws(text))
        if support.occurrences(text, self.domain):
            self.domain_pages.add(url)
        added = 0
        for sent in sents:
            added += self._add_sentence(url, provider, sent, source, info)
        return added

    def add_excerpt(self, url: str, provider: str, excerpt: str, *, source: str,
                    only: Optional[dict[str, Any]] = None) -> int:
        """An excerpt served by a research run; `only` restricts to {field: claimed value}."""
        info = self.page_info.get(url, {})
        added = 0
        for sent in support.split_sentences(excerpt):
            added += self._add_sentence(url, provider, sent, source, info, only=only)
        return added

    def _add_sentence(self, url, provider, sent, source, info, only=None) -> int:
        added = 0
        for f in FIELDS:
            if only is not None and f not in only:
                continue
            found = find_support(sent, f, self.domain)
            if found is None:
                continue
            v, ex = found
            if only is not None and not same_value(only[f], v):
                continue
            key = (f, repr(v), url)  # a candidate is one value from one page, once
            if key in self._seen:
                continue
            self._seen.add(key)
            self.cands.append(Candidate(
                field=f, value=v, url=url, excerpt=ex, provider=provider, source=source,
                kind=kind_of(info, url, self.domain),
                published_at=selection.normalise_time(info.get("Published")),
                when=info.get("Effective") or info.get("Published") or "",
                own=is_own_site(url, self.domain),
                names_domain=url in self.domain_pages or bool(support.occurrences(ex, self.domain)),
                verified=source != "research" or any(ex in t for t in self.texts.get(url, []))))
            added += 1
        return added

    # -- decision -----------------------------------------------------------
    def unresolved(self) -> list[str]:
        have = {c.field for c in self.cands}
        return [f for f in FIELDS if f not in have]

    def own_resolved(self) -> set[str]:
        return {c.field for c in self.cands if c.own}

    def candidates(self, f: str) -> list[dict]:
        out = []
        for c in self.cands:
            if c.field == f:
                out.append({"value": c.value, "url": c.url, "excerpt": c.excerpt, "provider": c.provider,
                            "kind": c.kind, "published_at": c.published_at})
        return out

    def decide(self) -> dict[str, dict[str, Any]]:
        """Per field: the selected value, its citations and every candidate (stage 2 selection rule)."""
        out: dict[str, dict[str, Any]] = {}
        for f in FIELDS:
            sel = selection.select_field(self.candidates(f))
            cands = [{k: v for k, v in c.items() if k not in ("selected", "retrieved_at")}
                     for c in sel["candidates"]]
            out[f] = {"value": sel["value"], "citations": sel["citations"], "candidates": cands}
        return out


def same_value(claim: Any, value: Any) -> bool:
    if claim is None:
        return False
    if isinstance(value, int) and not isinstance(value, bool):
        try:
            return int(str(claim).replace(",", "").strip()) == value
        except ValueError:
            try:
                return int(float(claim)) == value
            except (TypeError, ValueError):
                return False
    return str(claim).strip() == str(value)

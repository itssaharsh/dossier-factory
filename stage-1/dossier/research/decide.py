"""Decide each field from the evidence: one supported value, cited by supporting excerpts only."""
from __future__ import annotations

import re
from dataclasses import dataclass, field as dc_field
from typing import Any, Iterable, Optional
from urllib.parse import urlsplit

from . import support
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
    names_domain: bool = False
    verified: bool = True  # the excerpt is inside a page text this build was served


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def is_own_site(url: str, domain: str) -> bool:
    h = host_of(url)
    return h == domain or h.endswith("." + domain)


def find_support(sentence: str, field: str, domain: str) -> Optional[tuple[Any, str]]:
    """(value, excerpt) for a sentence: the sentence itself (1..500 chars) when it supports a value,
    else, for a longer sentence, the longest contiguous part within 500 chars that does
    (any part of a single sentence is itself a single sentence)."""
    s = support.normalise_ws(sentence)
    if not s:
        return None
    if len(s) <= MAX_EXCERPT:
        v = support.supported_value(s, field, domain)
        return (v, s) if v is not None else None
    words = [m.span() for m in re.finditer(r"\S+", s)]
    for i, (a, _) in enumerate(words):
        for k in range(len(words) - 1, i - 1, -1):
            if words[k][1] - a <= MAX_EXCERPT:
                piece = s[a:words[k][1]]
                v = support.supported_value(piece, field, domain)
                if v is not None:
                    return v, piece
                break
    return None


def sentences_of(text: str, complete: bool) -> tuple[dict[str, str], list[str]]:
    headers_lines, prose = support.split_page(text)
    headers = support.header_dict(headers_lines)
    sents = support.split_sentences(prose)
    if sents and not complete and not _END.search(sents[-1]):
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
            key = (f, repr(v), url, ex)
            if key in self._seen:
                continue
            self._seen.add(key)
            self.cands.append(Candidate(
                field=f, value=v, url=url, excerpt=ex, provider=provider, source=source,
                kind=info.get("Kind", "").lower(),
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

    def decide(self) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for f in FIELDS:
            out[f] = self._decide_field(f)
        return out

    def _authority(self, c: Candidate) -> float:
        if not c.verified:
            return 1.2  # a research excerpt that is not in any page text we were served
        if c.own:
            a = 4.0
        elif c.kind == "own":
            a = 3.5
        elif c.kind == "filing":
            a = 3.0
        elif c.kind == "news":
            a = 2.0
        elif c.kind == "aggregator":
            a = 1.0
        else:
            a = 1.5  # unknown page kind
        if not c.own and c.names_domain:
            a += 0.5
        return a

    def _decide_field(self, f: str) -> dict[str, Any]:
        groups: dict[str, list[Candidate]] = {}
        for c in self.cands:
            if c.field == f:
                groups.setdefault(repr(c.value), []).append(c)
        if not groups:
            return {"value": None, "citations": []}

        def score(cs: list[Candidate]):
            auth = max(self._authority(c) for c in cs)
            when = max((c.when for c in cs), default="")
            urls = len({c.url for c in cs})
            return (auth, when, urls)

        best = max(groups.values(), key=score)
        best = sorted(best, key=lambda c: (-self._authority(c), c.url, c.excerpt))
        cites: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for c in best:
            if c.url in seen_urls:
                continue
            seen_urls.add(c.url)
            cites.append({"url": c.url, "excerpt": c.excerpt, "provider": c.provider})
            if len(cites) >= MAX_CITATIONS:
                break
        return {"value": best[0].value, "citations": cites}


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

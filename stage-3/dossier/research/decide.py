"""Evidence -> candidates -> selected value (stage 2).

A candidate is one value of one field supported by one sentence of one page (once per page).
The page's text is the browser text: a rendered extract when this build has one for the page,
else the static text a search or extract served.  Selection is `dossier.selection`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlsplit

from . import support
from .. import selection
from .. import temporal
from .support import EXEC_TITLES, FIELDS

MAX_EXCERPT = 500
_END = re.compile(r"[.!?][\"”’)]*$")
VALID_KINDS = ("own", "filing", "news", "aggregator")
# Sentences a page shows in place of content that a browser fills in once scripts have run.
_JS_MARKER = re.compile(
    r"javascript|real[- ]time|load(?:s|ed|ing)?\s+live|loading|latest (?:numbers|figures)|"
    r"(?:numbers|figures|data)\b[^.!?]{0,40}\b(?:update|load|refresh|live)|"
    r"enable scripts|requires scripts|please wait", re.IGNORECASE)


def host_of(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def is_own_site(url: str, domain: str) -> bool:
    h = host_of(url)
    return h == domain or h.endswith("." + domain)


def normalised_host(url: str) -> str:
    """The URL's host normalised as a domain (RUL2-2): lowercase, one trailing '.' and one leading 'www.' dropped."""
    h = host_of(url)
    if h.endswith("."):
        h = h[:-1]
    if h.startswith("www."):
        h = h[4:]
    return h


def kind_of(headers: dict, url: str, domain: str) -> str:
    """Page kind: the Kind header when valid, else own when the normalised host is the company's domain
    (a subdomain such as blog.<domain> is not), else aggregator."""
    k = (headers.get("Kind") or "").strip()
    if k in VALID_KINDS:
        return k
    return "own" if normalised_host(url) == domain else "aggregator"


def has_js_marker(text: str) -> bool:
    """True when the prose says part of the page is filled in by a browser."""
    return bool(_JS_MARKER.search(support.split_page(text)[1]))


def find_support(sentence: str, field: str, domain: str) -> Optional[tuple[Any, str]]:
    """(value, excerpt): the whole sentence (whitespace runs as one space, 1..500 chars) if it supports a value."""
    s = support.normalise_ws(sentence)
    if not s or len(s) > MAX_EXCERPT:
        return None
    v = support.supported_value(s, field, domain)
    return (v, s) if v is not None else None


def sentences_of(text: str, complete: bool) -> tuple[dict[str, str], list[str]]:
    headers_lines, prose = support.split_page(text)
    headers = support.header_dict(headers_lines)
    sents = support.split_sentences(prose)
    if sents and not complete and (not _END.search(sents[-1])
                                   or support._ends_dotted_suffix(sents[-1], len(sents[-1]))):
        sents = sents[:-1]  # a cut-off last sentence is not evidence
    return headers, sents


@dataclass
class Version:
    provider: str
    text: str
    complete: bool
    rendered: bool


@dataclass
class Candidate:
    field: str  # one of the six fields, or "executives" (then `title` is cfo, coo or cto)
    value: Any
    url: str
    excerpt: str
    provider: str
    kind: str
    published_at: Optional[str]
    true_from: Optional[str] = None
    title: Optional[str] = None


class Evidence:
    def __init__(self, domain: str):
        self.domain = domain
        self.versions: dict[str, list[Version]] = {}
        self._cache: Optional[list[Candidate]] = None

    # -- intake ---------------------------------------------------------------
    def add_text(self, url: str, provider: str, text: str, *, complete: bool, rendered: bool = False,
                 source: str = "") -> None:
        self.versions.setdefault(url, []).append(Version(provider, text, complete, rendered))
        self._cache = None

    def has_url(self, url: str) -> bool:
        return url in self.versions

    def is_rendered(self, url: str) -> bool:
        return any(v.rendered for v in self.versions.get(url, []))

    def best_text(self, url: str) -> str:
        vs = self.versions.get(url, [])
        return max((v.text for v in vs), key=len, default="")

    # -- candidates -----------------------------------------------------------
    def _page_versions(self, url: str) -> list[Version]:
        vs = self.versions[url]
        rendered = [v for v in vs if v.rendered]
        if rendered:
            return [rendered[-1]]  # the browser text replaces what the static text said
        return sorted(vs, key=lambda v: -len(v.text))

    @property
    def cands(self) -> list[Candidate]:
        if self._cache is not None:
            return self._cache
        out: list[Candidate] = []
        for url in self.versions:
            seen: set[tuple] = set()
            for v in self._page_versions(url):
                headers, sents = sentences_of(v.text, v.complete)
                kind = kind_of(headers, url, self.domain)
                pub = selection.normalise_time(headers.get("Published"))
                tf = temporal.true_from_of(headers.get("Effective"), pub)
                for sent in sents:
                    for f in FIELDS + EXEC_TITLES:
                        found = find_support(sent, f, self.domain)
                        if found is None:
                            continue
                        val, ex = found
                        key = (f, repr(val))
                        if key in seen:
                            continue
                        seen.add(key)
                        if f in EXEC_TITLES:
                            out.append(Candidate("executives", val, url, ex, v.provider, kind, pub, tf, f))
                        else:
                            out.append(Candidate(f, val, url, ex, v.provider, kind, pub, tf))
        self._cache = out
        return out

    def unresolved(self) -> list[str]:
        have = {c.field for c in self.cands}
        return [f for f in FIELDS if f not in have]

    def fields_without_authority(self) -> list[str]:
        """Fields with no candidate from a page of kind own or filing."""
        have = {c.field for c in self.cands if c.kind in ("own", "filing")}
        return [f for f in FIELDS if f not in have]

    def candidates(self, f: str) -> list[dict]:
        out = []
        for c in self.cands:
            if c.field == f:
                d = {"value": c.value, "url": c.url, "excerpt": c.excerpt, "provider": c.provider,
                     "kind": c.kind, "published_at": c.published_at, "true_from": c.true_from}
                if c.title:
                    d["title"] = c.title
                out.append(d)
        return out

    def decide(self) -> dict[str, dict[str, Any]]:
        """Per field (seven): selected value, true_from, citations and every candidate, selected first."""
        out: dict[str, dict[str, Any]] = {}
        for f in temporal.FIELDS7:
            sel = temporal.select_one(f, self.candidates(f))
            cands = [{k: v for k, v in c.items() if k not in ("selected", "retrieved_at")}
                     for c in sel["candidates"]]
            out[f] = {"value": sel["value"], "true_from": sel["true_from"], "citations": sel["citations"],
                      "candidates": cands}
        return out

    def page_versions(self) -> list[dict[str, Any]]:
        """What this build gathered from each URL: its true_from and its candidates (with their field)."""
        by_url: dict[str, list[dict]] = {}
        tf_of: dict[str, Optional[str]] = {}
        for url in self.versions:
            vs = self._page_versions(url)
            headers, _ = sentences_of(vs[0].text, vs[0].complete)
            pub = selection.normalise_time(headers.get("Published"))
            tf_of[url] = temporal.true_from_of(headers.get("Effective"), pub)
            by_url[url] = []
        for c in self.cands:
            d = {"field": c.field, "value": c.value, "url": c.url, "excerpt": c.excerpt, "provider": c.provider,
                 "kind": c.kind, "published_at": c.published_at, "true_from": c.true_from}
            if c.title:
                d["title"] = c.title
            by_url[c.url].append(d)
        return [{"url": u, "true_from": tf_of[u], "candidates": by_url[u]} for u in sorted(by_url)]

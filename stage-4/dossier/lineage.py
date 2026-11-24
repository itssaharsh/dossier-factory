"""Stage 4: page lineage, origins, corroboration and investors.  Pure functions, no I/O.

Lineage header lines (stage-4.md): ``Registrant``, ``Canonical``, ``First-Published-By``.

* ``normalise_domain``, ``host_of``           domains as §4 normalises them
* ``page_lineage``, ``kind_for``               registrant, lookalike, the page's kind for the selection rule
* ``origin_of``, ``originals_missing``         origin rules 1-4 (canonical chains of at most 3 hops)
* ``origins_info``                             origins / corroborated of a field
* ``corroborated_since_single`` / ``_members``  standing origins over the ready builds
* ``investor_members`` and friends             the ``investors`` field
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Optional
from urllib.parse import urlsplit

from . import selection as S

VALID_KINDS = ("own", "filing", "news", "aggregator")
MAX_HOPS = 3
_LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", re.ASCII)


# ---------------------------------------------------------------------------- domains


def normalise_domain(value: Any) -> Optional[str]:
    """§4: trim, lowercase, drop one trailing '.', drop one leading 'www.'; None when not a valid domain."""
    if not isinstance(value, str):
        return None
    d = value.strip().lower()
    if d.endswith("."):
        d = d[:-1]
    if d.startswith("www."):
        d = d[4:]
    if not d or len(d) > 253 or not d.isascii():
        return None
    labels = d.split(".")
    if len(labels) < 2 or not all(_LABEL.fullmatch(x) for x in labels):
        return None
    return d


def host_of(url: Any) -> Optional[str]:
    """The URL's host, normalised as a domain (falls back to the lowercase host when that is not a domain)."""
    if not isinstance(url, str):
        return None
    try:
        h = (urlsplit(url.strip()).hostname or "").lower()
    except ValueError:
        return None
    if not h:
        return None
    return normalise_domain(h) or h


def _is_http_url(u: str) -> bool:
    try:
        p = urlsplit(u)
    except ValueError:
        return False
    return p.scheme.lower() in ("http", "https") and bool(p.hostname)


def same_url(a: str, b: str) -> bool:
    """Two URLs are the same when scheme, normalised host and the rest are equal (RUL4-1)."""
    try:
        pa, pb = urlsplit(a.strip()), urlsplit(b.strip())
    except ValueError:
        return False
    return (pa.scheme.lower() == pb.scheme.lower() and host_of(a) == host_of(b)
            and (pa.port or None) == (pb.port or None)
            and (pa.path, pa.query, pa.fragment) == (pb.path, pb.query, pb.fragment))


# ---------------------------------------------------------------------------- lineage of a page


@dataclass(frozen=True)
class PageLineage:
    url: str
    registrant: Optional[str]
    canonical: Optional[str]          # the Canonical URL when it is not the page's own URL
    first_published_by: Optional[str]
    stated_kind: Optional[str]        # a valid Kind header value
    lookalike: bool


def page_lineage(url: str, headers: dict) -> PageLineage:
    host = host_of(url)
    reg = normalise_domain(headers.get("Registrant")) or host
    fpb = normalise_domain(headers.get("First-Published-By"))
    canon = (headers.get("Canonical") or "").strip() or None
    if canon is not None and (not _is_http_url(canon) or same_url(canon, url)):
        canon = None  # not an http(s) URL, or the page's own URL
    k = (headers.get("Kind") or "").strip()
    stated = k if k in VALID_KINDS else None
    lookalike = stated == "own" and reg != host
    return PageLineage(url, reg, canon, fpb, stated, lookalike)


def kind_for(url: str, headers: dict, company: str) -> str:
    """The kind a candidate of this page reports (stage 2 rule, then "Own pages"): a page is ``own`` only
    when its registrant is the company's domain."""
    lin = page_lineage(url, headers)
    if lin.stated_kind is not None:
        if lin.stated_kind == "own" and lin.registrant != company:
            return "aggregator"
        return lin.stated_kind
    return "own" if (host_of(url) == company and lin.registrant == company) else "aggregator"


# ---------------------------------------------------------------------------- origins

Lookup = Callable[[str], Optional[dict]]


def origin_of(url: str, headers: dict, company: str, lookup: Lookup, _follows: int = 0) -> str:
    """The origin of a page: rules 1-4 of "Origins".  ``lookup(url)`` gives the headers of the page a
    provider served at ``url`` (None when none did)."""
    lin = page_lineage(url, headers)
    if lin.first_published_by:                                    # 1
        return lin.first_published_by
    if lin.canonical:                                             # 2
        if _follows >= MAX_HOPS:
            return host_of(lin.canonical) or lin.canonical
        orig = lookup(lin.canonical)
        if orig is None:
            return host_of(lin.canonical) or lin.canonical
        return origin_of(lin.canonical, orig, company, lookup, _follows + 1)
    if lin.lookalike:                                             # 3
        return company
    return lin.registrant or ""                                   # 4


def originals_missing(url: str, headers: dict, company: str, lookup: Lookup) -> list[str]:
    """The original a build still has to obtain to know this page's origin (at most one URL), else []."""
    cur_url, cur_h, follows = url, headers, 0
    while True:
        lin = page_lineage(cur_url, cur_h)
        if lin.first_published_by or not lin.canonical or follows >= MAX_HOPS:
            return []
        nxt = lookup(lin.canonical)
        if nxt is None:
            return [lin.canonical]
        cur_url, cur_h, follows = lin.canonical, nxt, follows + 1


def default_origin(url: str) -> str:
    """An imported candidate with no recorded origin takes the host of its URL."""
    return host_of(url) or ""


# ---------------------------------------------------------------------------- corroboration


def origin_of_candidate(c: dict) -> str:
    return c.get("origin") or default_origin(c.get("url") or "")


def origins_info(cands: Iterable[dict]) -> dict:
    """origins / corroborated for the candidates of one value (or of all members)."""
    origins = sorted({origin_of_candidate(c) for c in cands})
    return {"origins": origins, "corroborated": len(origins) >= 2}


def members_origins_info(by_member: dict[Any, list[dict]]) -> dict:
    """Member fields: origins of the candidates of all members; corroborated when every member has two or
    more distinct origins."""
    allc = [c for cs in by_member.values() for c in cs]
    origins = sorted({origin_of_candidate(c) for c in allc})
    ok = bool(by_member) and all(len({origin_of_candidate(c) for c in cs}) >= 2 for cs in by_member.values())
    return {"origins": origins, "corroborated": ok}


def corroborated_since_single(builds: list[tuple[str, list[dict]]]) -> Optional[str]:
    """``builds``: the ready builds from the one that made the value selected onward, as
    (build time, candidates of the selected value that build gathered).  The time of the earliest build
    after which the standing origins number two or more, else None."""
    standing: set[str] = set()
    for t, cands in builds:
        standing |= {origin_of_candidate(c) for c in cands}
        if len(standing) >= 2:
            return t
    return None


def corroborated_since_members(builds: list[tuple[str, dict[Any, list[dict]]]],
                               became: dict[Any, int]) -> Optional[str]:
    """``builds``: ready builds in order as (time, {member key: candidates gathered of that member}).
    ``became[key]``: index of the build after which the member last became a member.  The time of the
    earliest build after which every member has two or more standing origins, else None."""
    keys = list(became)
    if not keys:
        return None
    standing: dict[Any, set[str]] = {k: set() for k in keys}
    for i, (t, by_member) in enumerate(builds):
        for k in keys:
            if i >= became[k]:
                standing[k] |= {origin_of_candidate(c) for c in by_member.get(k, [])}
        if all(i >= became[k] and len(standing[k]) >= 2 for k in keys):
            return t
    return None


# ---------------------------------------------------------------------------- investors


def investor_members(cands: Iterable[dict]) -> dict[str, list[dict]]:
    """{name: its candidates, ranked} for the names that are members: one candidate has kind own or filing,
    or the candidates have two or more distinct origins."""
    by_name: dict[str, list[dict]] = {}
    for c in S.rank(cands):
        by_name.setdefault(S.canon_value(c.get("value")), []).append(c)
    out = {}
    for name, cs in by_name.items():
        if any(c.get("kind") in ("own", "filing") for c in cs) or len({origin_of_candidate(c) for c in cs}) >= 2:
            out[name] = cs
    return out


def investor_true_from(cs: list[dict]) -> Optional[str]:
    """A member's true_from: the earliest non-null true_from among its candidates, else None."""
    vals = [c.get("true_from") for c in cs if c.get("true_from") is not None]
    return min(vals) if vals else None


def select_investors(cands: Iterable[dict], retrieved_at: Optional[str] = None) -> dict:
    cands = list(cands)
    ranked = S.rank(cands)
    members = investor_members(cands)
    names = sorted(members)  # code point order
    out_c = []
    for c in ranked:
        o = {"value": S.canon_value(c.get("value")), "url": c.get("url"), "excerpt": c.get("excerpt"),
             "provider": c.get("provider"), "kind": c.get("kind"), "published_at": c.get("published_at"),
             "retrieved_at": retrieved_at if retrieved_at is not None else c.get("retrieved_at"),
             "selected": S.canon_value(c.get("value")) in members}
        for k in S.EXTRA_KEYS:
            if k in c:
                o[k] = c[k]
        o["origin"] = origin_of_candidate(c)
        out_c.append(o)
    if not names:
        return {"value": None, "status": "unknown", "true_from": None, "citations": [], "candidates": out_c,
                "origins": [], "corroborated": False}
    tfs = [investor_true_from(members[n]) for n in names]
    citations = [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
                 for n in names for c in members[n]]
    info = members_origins_info(members)
    return {"value": names, "status": "known", "true_from": None if any(t is None for t in tfs) else max(tfs),
            "citations": citations, "candidates": out_c, **info}


def classify_investors(prev: dict, new: dict) -> Optional[str]:
    """Entry type for investors: names in exactly one of the two values.  A name only in the new value
    counts as a correction when its true_from and the earlier value's true_from are both known and the
    former is on or before the latter; a name only in the earlier value never does."""
    pn, nn = set(prev.get("value") or []), set(new.get("value") or [])
    if pn == nn:
        return None
    mtf = new.get("member_true_from") or {}
    old_tf = prev.get("true_from")
    only_new, only_old = nn - pn, pn - nn
    if only_old:
        return "change"
    for n in only_new:
        t = mtf.get(n)
        if not (t is not None and old_tf is not None and t <= old_tf):
            return "change"
    return "correction"

"""Candidate ranking and field selection (stage 2: "The selection rule", "Status").

Pure functions, no I/O.  A candidate is a dict with at least
``value, url, excerpt, provider`` and optionally ``kind`` (own|filing|news|aggregator|None),
``published_at`` (RFC 3339 string | None) and ``retrieved_at``.

    rank(candidates)                 -> candidates sorted best first (new list, same dicts)
    select_field(candidates, retrieved_at=None) -> {"value", "status", "citations", "candidates"}
    same_value(a, b)                 -> equality as JSON values (strings after stripping)
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable, Optional

AUTHORITY = {"own": 3, "filing": 3, "news": 2, "aggregator": 1}
EXTRA_KEYS = ("title", "true_from", "learned_at", "origin")
PROVIDER_ORDER = {"nimble": 0, "tavily": 1, "kernel": 2, "browserbase": 3}

_RFC3339 = re.compile(
    r"\d{4}-\d{2}-\d{2}[Tt]\d{2}:\d{2}:\d{2}(\.\d{1,9})?([Zz]|[+-]\d{2}:\d{2})", re.ASCII)
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def parse_time(value: Any) -> Optional[datetime]:
    """An RFC 3339 timestamp (explicit offset) as an aware datetime, else None."""
    if not isinstance(value, str) or not _RFC3339.fullmatch(value.strip()):
        return None
    v = value.strip()
    if v[-1] in "Zz":
        v = v[:-1] + "+00:00"
    v = v[:10] + "T" + v[11:]
    m = re.search(r"\.(\d+)", v)
    if m and len(m.group(1)) > 6:
        v = v[:m.start(1)] + m.group(1)[:6] + v[m.end(1):]
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def normalise_time(value: Any) -> Optional[str]:
    """RFC 3339 string with explicit offset for a valid timestamp, else None."""
    dt = parse_time(value)
    return dt.isoformat() if dt else None


def authority(kind: Any) -> int:
    return AUTHORITY.get(kind, AUTHORITY["aggregator"])  # a null kind has the authority of aggregator


def canon_value(v: Any) -> Any:
    return v.strip() if isinstance(v, str) else v


def same_value(a: Any, b: Any) -> bool:
    a, b = canon_value(a), canon_value(b)
    if isinstance(a, bool) or isinstance(b, bool):
        return type(a) is type(b) and a == b
    return a == b and (isinstance(a, str) == isinstance(b, str))


def _micros(dt: datetime) -> int:
    return (dt - _EPOCH) // timedelta(microseconds=1)


def sort_key(c: dict) -> tuple:
    dt = parse_time(c.get("published_at"))
    v = canon_value(c.get("value"))
    num = isinstance(v, (int, float)) and not isinstance(v, bool)
    return (
        -authority(c.get("kind")),
        0 if dt is not None else 1,                 # no publication time ranks below any that has one
        -_micros(dt) if dt is not None else 0,       # later first (compared as instants)
        c.get("url") or "",                          # smaller URL by code point
        PROVIDER_ORDER.get(c.get("provider"), len(PROVIDER_ORDER)),
        0 if num else 1,                             # (a field never mixes types; keeps keys comparable)
        v if num else "",
        v if isinstance(v, str) else "",
    )


def rank(candidates: Iterable[dict]) -> list[dict]:
    """Candidates best first; the first one is the selected one."""
    return sorted(candidates, key=sort_key)


def status_of(candidates: list[dict]) -> str:
    if not candidates:
        return "unknown"
    first = candidates[0].get("value")
    return "known" if all(same_value(c.get("value"), first) for c in candidates) else "contested"


def select_field(candidates: Iterable[dict], retrieved_at: Optional[str] = None) -> dict:
    """The served shape of a field from its candidates: value, status, citations, candidates."""
    ranked = rank(candidates)
    if not ranked:
        return {"value": None, "status": "unknown", "citations": [], "candidates": []}
    top = ranked[0]
    value = canon_value(top.get("value"))
    out = []
    for i, c in enumerate(ranked):
        o = {"value": canon_value(c.get("value")), "url": c.get("url"), "excerpt": c.get("excerpt"),
             "provider": c.get("provider"), "kind": c.get("kind"),
             "published_at": c.get("published_at"),
             "retrieved_at": retrieved_at if retrieved_at is not None else c.get("retrieved_at"),
             "selected": i == 0}
        for k in EXTRA_KEYS:  # stage 3: true_from, learned_at and (executives) title pass through
            if k in c:
                o[k] = c[k]
        out.append(o)
    citations = [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
                 for c in out if same_value(c["value"], value)]
    return {"value": value, "status": status_of(ranked), "citations": citations, "candidates": out}

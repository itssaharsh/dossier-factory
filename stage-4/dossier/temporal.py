"""Stage 3: change over time.  Pure functions, no I/O.

* ``true_from_of``                 the two-times rule for a page
* ``select_all``                   the seven fields from candidates (executives per title)
* ``update_records`` / ``diff_build``   selected-value records, history and feed entries
* ``ready_build_at`` / ``spent_at``     ``?as_of=``
* ``page_versions`` / ``values_at``     ``/values?true_at=&as_of=``
* ``LearnedIndex``                 candidate ``learned_at`` (first build with the same key)

Shapes
------
candidate      {value, url, excerpt, provider, kind, published_at, true_from, [title], [learned_at], [retrieved_at]}
field result   {value, status, true_from, citations, candidates}      (select_all; learned_at added by the caller)
record         {value, true_from, learned_at, citations}              (the selected value of a field)
build          {started_at, status, spent_units, fields, page_versions, ...}
page version   {url, true_from, candidates: [candidate + field]}
"""
from __future__ import annotations

import re
from datetime import date, datetime, timezone
from typing import Any, Iterable, Optional

from . import lineage as L
from . import selection as S

FIELDS6 = ("legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total")
FIELDS7 = FIELDS6 + ("executives",)
ALL_FIELDS = FIELDS7 + ("investors",)  # stage 4: investors is the eighth field
TITLES = ("cfo", "coo", "cto")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)


# ---------------------------------------------------------------------------- times


def parse_date(value: Any) -> Optional[date]:
    """A valid calendar date written YYYY-MM-DD, else None."""
    if not isinstance(value, str) or not _DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def true_from_of(effective: Optional[str], published_at: Optional[str]) -> Optional[str]:
    """Two times per value: a valid ``Effective`` date, else the UTC date of ``published_at``, else None."""
    d = parse_date(effective.strip() if isinstance(effective, str) else effective)
    if d is not None:
        return d.isoformat()
    dt = S.parse_time(published_at)
    return dt.astimezone(timezone.utc).date().isoformat() if dt else None


def parse_as_of(value: Any) -> Optional[datetime]:
    """An RFC 3339 timestamp with an explicit offset, else None."""
    return S.parse_time(value)


def instant(value: Any) -> Optional[int]:
    dt = S.parse_time(value)
    return S._micros(dt) if dt else None


# ---------------------------------------------------------------------------- selection with executives


def _members(cands: list[dict]) -> list[dict]:
    """Selected candidate of each title, in title order (candidates are ranked best first per title)."""
    out = []
    for t in TITLES:
        mine = S.rank([c for c in cands if c.get("title") == t])
        if mine:
            out.append((t, mine))
    return out


def select_executives(cands: Iterable[dict], retrieved_at: Optional[str] = None) -> dict:
    cands = list(cands)
    groups = _members(cands)
    if not groups:
        return {"value": None, "status": "unknown", "true_from": None, "citations": [], "candidates": []}
    value, citations, ordered, tfs, contested = [], [], [], [], False
    for t, mine in groups:
        sel = S.select_field(mine, retrieved_at)
        for c in sel["candidates"]:
            c["title"] = t
        ordered.extend(sel["candidates"])
        value.append({"title": t, "name": sel["value"]})
        tfs.append(sel["candidates"][0].get("true_from"))
        citations.extend(sel["citations"])
        contested = contested or sel["status"] == "contested"
    tf = None if any(x is None for x in tfs) else max(tfs)
    by_member = {(m["title"], m["name"]): [c for c in cands if c.get("title") == m["title"]
                                            and S.canon_value(c.get("value")) == S.canon_value(m["name"])]
                 for m in value}
    return {"value": value, "status": "contested" if contested else "known", "true_from": tf,
            "citations": citations, "candidates": ordered, **L.members_origins_info(by_member)}


def select_one(field: str, cands: Iterable[dict], retrieved_at: Optional[str] = None) -> dict:
    """The served shape of one field from its candidates, with ``true_from`` of the selected value."""
    if field == "executives":
        sel = select_executives(cands, retrieved_at)
        for c in sel["candidates"]:
            c.setdefault("origin", L.origin_of_candidate(c))
        return sel
    if field == "investors":
        return L.select_investors(cands, retrieved_at)
    sel = S.select_field(cands, retrieved_at)
    sel["true_from"] = sel["candidates"][0].get("true_from") if sel["candidates"] else None
    same = [c for c in sel["candidates"] if S.same_value(c["value"], sel["value"])] if sel["candidates"] else []
    sel.update(L.origins_info(same) if same else {"origins": [], "corroborated": False})
    for c in sel["candidates"]:
        c.setdefault("origin", L.origin_of_candidate(c))
    return sel


def select_all(cands_by_field: dict[str, list[dict]], retrieved_at: Optional[str] = None) -> dict[str, dict]:
    return {f: select_one(f, cands_by_field.get(f) or [], retrieved_at) for f in ALL_FIELDS}


# ---------------------------------------------------------------------------- records, history, feed


UNKNOWN_SEL = {"value": None, "status": "unknown", "true_from": None, "citations": [], "candidates": [],
               "origins": [], "corroborated": False}


def record_of(sel: dict, learned_at: Optional[str]) -> dict:
    """The record kept for a field's selected value."""
    if sel.get("value") is None:
        return {"value": None, "true_from": None, "learned_at": None, "citations": []}
    return {"value": sel["value"], "true_from": sel.get("true_from"), "learned_at": learned_at,
            "citations": sel.get("citations") or []}


def same_field_value(field: str, a: Any, b: Any) -> bool:
    if field == "investors":
        return sorted(S.canon_value(x) for x in (a or [])) == sorted(S.canon_value(x) for x in (b or []))
    if field == "executives":
        da = {m["title"]: S.canon_value(m["name"]) for m in (a or [])}
        db = {m["title"]: S.canon_value(m["name"]) for m in (b or [])}
        return da == db
    if a is None or b is None:
        return a is None and b is None
    return S.same_value(a, b)


def _tf_not_after(new_tf: Optional[str], old_tf: Optional[str]) -> bool:
    """both known and new on or before old"""
    return new_tf is not None and old_tf is not None and new_tf <= old_tf


def classify(field: str, prev: dict, new: dict) -> Optional[str]:
    """'change' | 'correction' | None (no difference) for the earlier and new selected records."""
    if same_field_value(field, prev.get("value"), new.get("value")):
        return None
    if field == "investors":
        return L.classify_investors(prev, new)
    if field == "executives":
        pm = {m["title"]: m for m in (prev.get("value") or [])}
        nm = {m["title"]: m for m in (new.get("value") or [])}
        ptf = prev.get("member_true_from") or {}
        ntf = new.get("member_true_from") or {}
        differing = [t for t in TITLES if (t in pm) != (t in nm)
                     or (t in pm and t in nm and S.canon_value(pm[t]["name"]) != S.canon_value(nm[t]["name"]))]
        if not differing:
            return None
        every = all(t in pm and t in nm and _tf_not_after(ntf.get(t), ptf.get(t)) for t in differing)
        return "correction" if every else "change"
    if prev.get("value") is not None and new.get("value") is not None \
            and _tf_not_after(new.get("true_from"), prev.get("true_from")):
        return "correction"
    return "change"


def member_true_froms(sel: dict) -> dict[str, Optional[str]]:
    """{title: true_from of the title's selected candidate} for an executives selection."""
    out: dict[str, Optional[str]] = {}
    for c in sel.get("candidates") or []:
        if c.get("selected") and c.get("title"):
            out[c["title"]] = c.get("true_from")
    return out


def investor_member_true_froms(sel: dict) -> dict[str, Optional[str]]:
    """{name: earliest non-null true_from among the candidates with that name} for an investors selection."""
    by: dict[str, list[dict]] = {}
    for c in sel.get("candidates") or []:
        by.setdefault(c.get("value"), []).append(c)
    return {n: L.investor_true_from(by.get(n, [])) for n in (sel.get("value") or [])}


def update_records(prev_records: dict[str, dict], selections: dict[str, dict], build_time: str) -> dict[str, dict]:
    """New per-field records: learned_at stays with a value that stays selected, else the build time."""
    out = {}
    for f in ALL_FIELDS:
        sel = selections.get(f) or UNKNOWN_SEL
        prev = prev_records.get(f) or {}
        keep = prev.get("learned_at") if (sel.get("value") is not None
                                          and same_field_value(f, prev.get("value"), sel.get("value"))) else None
        rec = record_of(sel, keep or build_time)
        if f == "executives":
            rec["member_true_from"] = member_true_froms(sel)
        elif f == "investors":
            rec["member_true_from"] = investor_member_true_froms(sel)
        out[f] = rec
    return out


def diff_build(prev_records: dict[str, dict], selections: dict[str, dict], build_time: str, *,
               first_ready: bool) -> tuple[dict[str, Optional[dict]], list[dict], dict[str, dict]]:
    """What a build that completed ready adds.

    Returns (history_entries, feed_entries, records): ``history_entries[field]`` is an entry or None, the
    feed entries are in field order without ``seq``, ``records`` are the new selected-value records.
    """
    records = update_records(prev_records, selections, build_time)
    history: dict[str, Optional[dict]] = {}
    feed: list[dict] = []
    for f in ALL_FIELDS:
        new = records[f]
        prev = prev_records.get(f) or {"value": None, "true_from": None}
        entry = None
        if first_ready:
            if new["value"] is not None:
                entry = _entry("initial", new, build_time)
        else:
            typ = classify(f, prev, new)
            if typ is not None:
                entry = _entry(typ, new, build_time)
                feed.append({"field": f, "type": typ, "from": prev.get("value"), "to": new["value"],
                             "true_from": new["true_from"], "learned_at": build_time})
        history[f] = entry
    return history, feed, records


def _entry(typ: str, rec: dict, build_time: str) -> dict:
    if rec["value"] is None:
        return {"type": typ, "value": None, "true_from": None, "learned_at": build_time, "citations": []}
    return {"type": typ, "value": rec["value"], "true_from": rec["true_from"], "learned_at": rec["learned_at"],
            "citations": rec["citations"]}


def initial_history(records_by_field: dict[str, dict], researched_at: Optional[str]) -> dict[str, list[dict]]:
    """Upgrades: one ``initial`` entry per imported field that has a value (learned_at = researched_at,
    true_from null)."""
    out: dict[str, list[dict]] = {f: [] for f in ALL_FIELDS}
    for f in ALL_FIELDS:
        r = records_by_field.get(f) or {}
        if r.get("value") is not None:
            out[f].append({"type": "initial", "value": r["value"], "true_from": r.get("true_from"),
                           "learned_at": researched_at, "citations": r.get("citations") or []})
    return out


class LearnedIndex:
    """candidate -> learned_at: the time of the first build that gathered the same
    (field, value, URL, provider) — with the title for executives."""

    def __init__(self, seen: Optional[dict] = None):
        self.seen: dict[tuple, str] = dict(seen or {})

    @staticmethod
    def key(field: str, c: dict) -> tuple:
        v = S.canon_value(c.get("value"))
        return (field, c.get("title") if field == "executives" else None, repr(v), c.get("url"), c.get("provider"))

    def stamp(self, field: str, cands: list[dict], build_time: str) -> list[dict]:
        out = []
        for c in cands:
            k = self.key(field, c)
            self.seen.setdefault(k, build_time)
            out.append({**c, "learned_at": self.seen[k]})
        return out


# ---------------------------------------------------------------------------- ?as_of=


def build_instant(b: dict) -> Optional[int]:
    return instant(b.get("started_at"))


def ready_build_at(builds: list[dict], as_of: datetime) -> Optional[dict]:
    """The latest ready build whose time is at or before ``as_of``; of equal times (also across
    offsets) the last in build order."""
    limit = S._micros(as_of)
    best, best_key = None, None
    for i, b in enumerate(builds):
        t = build_instant(b)
        if b.get("status") != "ready" or t is None or t > limit:
            continue
        key = (t, i)
        if best_key is None or key > best_key:
            best, best_key = b, key
    return best


def spent_at(builds: list[dict], as_of: datetime) -> int:
    """Total spending of the builds whose time is at or before ``as_of``."""
    limit = S._micros(as_of)
    return sum(int(b.get("spent_units") or 0) for b in builds
               if (build_instant(b) is not None and build_instant(b) <= limit))


# ---------------------------------------------------------------------------- /values


def page_versions(builds: list[dict], as_of: datetime) -> dict[str, list[dict]]:
    """Per URL, the versions known at ``as_of`` with the date range each holds on.

    Every version is {true_from, start, end, candidates} where it holds on dates d with
    start <= d < end (end None = open).  Versions are taken from ready builds at or before ``as_of`` in
    build order (equal times keep build order).
    """
    limit = S._micros(as_of)
    order = sorted(((build_instant(b), i) for i, b in enumerate(builds)
                    if b.get("status") == "ready" and build_instant(b) is not None and build_instant(b) <= limit))
    urls: dict[str, list[dict]] = {}
    for _, i in order:
        for v in builds[i].get("page_versions") or []:
            live = urls.setdefault(v["url"], [])
            tf = v.get("true_from")
            if tf is None:
                live.clear()  # a version with a null true_from replaces every earlier version of its URL
            else:
                live[:] = [e for e in live if e["true_from"] is None or e["true_from"] < tf]
                earlier = [e for e in live if e["true_from"] is not None]
                if earlier:
                    max(earlier, key=lambda e: e["true_from"])["end"] = tf
            live.append({"url": v["url"], "true_from": tf, "start": tf, "end": None,
                         "candidates": list(v.get("candidates") or [])})
    return urls


def candidates_at(builds: list[dict], as_of: datetime, true_at: str) -> dict[str, list[dict]]:
    """Candidates of every version holding on ``true_at`` (YYYY-MM-DD), by field."""
    out: dict[str, list[dict]] = {f: [] for f in ALL_FIELDS}
    for url, versions in page_versions(builds, as_of).items():
        for v in versions:
            if v["start"] is None or v["start"] > true_at or (v["end"] is not None and true_at >= v["end"]):
                continue
            for c in v["candidates"]:
                f = c.get("field")
                if f in out:
                    out[f].append({**c, "url": url, "true_from": v["true_from"]})
    return out


def values_at(builds: list[dict], as_of: datetime, true_at: str) -> dict[str, dict]:
    """{field: {value, true_from, citations}} of the evidence held at ``as_of`` for the date ``true_at``."""
    cands = candidates_at(builds, as_of, true_at)
    out = {}
    for f in ALL_FIELDS:
        sel = select_one(f, cands[f])
        out[f] = {"value": sel["value"], "true_from": sel["true_from"] if sel["value"] is not None else None,
                  "citations": sel["citations"]}
    return out


# ---------------------------------------------------------------------------- history at a snapshot


def field_as_of(history: list[dict], snapshot_time: datetime) -> dict:
    """learned_at / true_from of a field's selected value at a snapshot, from its history alone: the
    last entry whose ``learned_at`` is at or before the snapshot (later entries are later history)."""
    limit = S._micros(snapshot_time)
    last = None
    for e in history:
        t = instant(e.get("learned_at"))
        if t is not None and t <= limit:
            last = e
    if last is None or last.get("value") is None:
        return {"value": None, "true_from": None, "learned_at": None}
    return {"value": last["value"], "true_from": last.get("true_from"), "learned_at": last.get("learned_at")}

"""Stage-3 oracle: true_from per page, executives candidates/value, history typing, page
versions for /values (RUL3-1..RUL3-6). Standard library only."""
from __future__ import annotations

import os
import re
import sys
from datetime import date, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from expected2 import evidence_pages, page_kind, page_published, parse_ts, rank_key, same_value  # noqa: E402
from oracle import FIELDS, TITLES, sentences, supported_value, ws  # noqa: E402

FIELDS7 = FIELDS + ["executives", "investors"]   # stage 4: eight fields
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_date(s):
    if not isinstance(s, str) or not _DATE.match(s.strip()):
        return None
    try:
        return date.fromisoformat(s.strip())
    except ValueError:
        return None


def page_true_from(pg):
    d = parse_date(pg.get("true_from"))
    if d is not None:
        return d
    p = page_published(pg)
    if p is not None:
        return p.astimezone(timezone.utc).date()
    return None


def candidates3(corpus, domain, epoch):
    """{field_or_title: {(url, value): info}} for required (own file + research-cited) pages."""
    out = {f: {} for f in FIELDS + list(TITLES)}
    for owner, pg, required in evidence_pages(corpus, domain, epoch):
        if not required:
            continue
        kind, pub, tf = page_kind(pg, domain), page_published(pg), page_true_from(pg)
        for sent in sentences(pg.get("text", "")):
            for f in out:
                v = supported_value(sent, f, domain)
                if v is None:
                    continue
                out[f].setdefault((pg["url"], v.strip() if isinstance(v, str) else v),
                                  {"url": pg["url"], "value": v, "kind": kind, "published": pub,
                                   "true_from": tf, "provider": "nimble", "excerpts": set()})["excerpts"].add(ws(sent))
    from expected4 import investor_candidates
    out["investors"] = investor_candidates(corpus, domain, epoch)
    return out


def select(cands):
    """(value, true_from) by the selection rule over a list of candidate infos."""
    if not cands:
        return None, None
    top = sorted(cands, key=rank_key)[0]
    return top["value"], top["true_from"]


def selected_state(cands_by_field):
    """field -> (value, true_from) for the six fields and executives."""
    st = {}
    for f in FIELDS:
        st[f] = select(list(cands_by_field.get(f, {}).values()))
    members, tfs = [], []
    for t in TITLES:
        v, tf = select(list(cands_by_field.get(t, {}).values()))
        if v is not None:
            members.append({"title": t, "name": v})
            tfs.append(tf)
    if not members:
        st["executives"] = (None, None)
    else:
        st["executives"] = (members, None if any(x is None for x in tfs) else max(tfs))
    from expected4 import investor_state
    iv, itf, _mt = investor_state(cands_by_field.get("investors", {}))
    st["investors"] = (iv, itf)
    return st


def entry_type(field, old, new, old_tf, new_tf, old_member_tf=None, new_member_tf=None):
    """'change' or 'correction' for a differing selected value (stage-3/4 typing)."""
    if field == "investors":
        added = set(new or []) - set(old or [])
        if set(old or []) - set(new or []):
            return "change"
        nm_tf = (new_member_tf or {}).get("investors", {})
        for n in added:
            if not (nm_tf.get(n) is not None and old_tf is not None and nm_tf[n] <= old_tf):
                return "change"
        return "correction"
    if field != "executives":
        if old is not None and new is not None and old_tf is not None and new_tf is not None and new_tf <= old_tf:
            return "correction"
        return "change"
    om = {m["title"]: m["name"] for m in (old or [])}
    nm = {m["title"]: m["name"] for m in (new or [])}
    for t in TITLES:
        if om.get(t) == nm.get(t):
            continue
        if t in om and t in nm and (old_member_tf or {}).get(t) is not None and (new_member_tf or {}).get(t) is not None \
                and new_member_tf[t] <= old_member_tf[t]:
            continue
        return "change"
    return "correction"


def member_tfs(cands_by_field):
    from expected4 import investor_state
    out = {"investors": investor_state(cands_by_field.get("investors", {}))[2]}
    for t in TITLES:
        v, tf = select(list(cands_by_field.get(t, {}).values()))
        if v is not None:
            out[t] = tf
    return out


def values_eq(a, b):
    if isinstance(a, list) or isinstance(b, list):
        return a == b
    if a is None or b is None:
        return a is None and b is None
    return same_value(a, b)


# ---------------------------------------------------------------- page versions (/values)
class Versions:
    """Versions of every URL known so far, in build order (RUL3-6)."""

    def __init__(self):
        self.by_url = {}      # url -> list of dicts {tf, cands, end}

    def add_build(self, gathered):
        """gathered: {url: (true_from, cands_by_field_for_that_url)} for one ready build."""
        for url, (tf, cands) in gathered.items():
            vs = self.by_url.setdefault(url, [])
            if tf is None:
                vs.clear()
            else:
                vs[:] = [v for v in vs if v["tf"] is None or v["tf"] < tf]
                dated = [v for v in vs if v["tf"] is not None]
                if dated:
                    last = dated[-1]
                    last["end"] = tf if last["end"] is None else min(last["end"], tf)
            vs.append({"tf": tf, "cands": cands, "end": None})

    def at(self, d):
        out = {}
        for url, vs in self.by_url.items():
            for v in vs:
                if v["tf"] is not None and v["tf"] <= d and (v["end"] is None or d < v["end"]):
                    for f, items in v["cands"].items():
                        out.setdefault(f, {}).update(items)
        return out


def gathered_by_url(corpus, domain, epoch):
    """{url: (true_from, cands)} for the company's own searchable + research-cited pages."""
    res = {}
    cands = candidates3(corpus, domain, epoch)
    for owner, pg, required in evidence_pages(corpus, domain, epoch):
        if not required:
            continue
        per = {}
        for f, items in cands.items():
            for k, info in items.items():
                if k[0] == pg["url"]:
                    per.setdefault(f, {})[k] = info
        res[pg["url"]] = (page_true_from(pg), per)
    return res

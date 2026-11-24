"""Stage-4 oracle: lookalikes, origins (canonical chains), investors candidates and membership,
field origins/corroborated. Standard library only."""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from expected2 import evidence_pages, page_kind, page_published, rank_key, registrant, url_host, valid_domain  # noqa: E402
from expected3 import page_true_from  # noqa: E402
from oracle import sentences, supported_value, values, ws  # noqa: E402


def is_lookalike(pg):
    return pg.get("kind") == "own" and registrant(pg) != url_host(pg["url"])


def page_at(corpus, url, epoch):
    for d in corpus.values():
        for pg in d.get("pages", []):
            if pg.get("url") == url and epoch in pg.get("epochs", [0]):
                return pg
    return None


def origin(corpus, pg, domain, epoch, hops=0):
    lin = pg.get("lineage") or {}
    fpb = valid_domain(lin.get("first_published_by"))
    if fpb:
        return fpb
    can = lin.get("canonical")
    if isinstance(can, str) and can.startswith(("http://", "https://")) and can != pg["url"]:
        if hops == 3:
            return url_host(can)
        orig = page_at(corpus, can, epoch)
        if orig is None:
            return url_host(can)
        return origin(corpus, orig, domain, epoch, hops + 1)
    if is_lookalike(pg):
        return domain
    return registrant(pg)


def investor_candidates(corpus, domain, epoch, required_only=True):
    """{(url, name): info} for investors from evidence pages."""
    out = {}
    for owner, pg, required in evidence_pages(corpus, domain, epoch):
        if required_only and not required:
            continue
        kind, pub, tf = page_kind(pg, domain), page_published(pg), page_true_from(pg)
        org = origin(corpus, pg, domain, epoch)
        for sent in sentences(pg.get("text", "")):
            names = values(sent, "investors", domain)
            for n in names or ():
                out.setdefault((pg["url"], n), {"url": pg["url"], "value": n, "kind": kind, "published": pub,
                                                "true_from": tf, "origin": org, "provider": "nimble"})
    return out


def investor_members(cands: dict):
    by = {}
    for (url, n), info in cands.items():
        by.setdefault(n, []).append(info)
    members = sorted(n for n, cs in by.items()
                     if any(c["kind"] in ("own", "filing") for c in cs) or len({c["origin"] for c in cs}) >= 2)
    return members, by


def investor_state(cands: dict):
    """(value, true_from, member_tfs) by the stage-4 investors rules."""
    members, by = investor_members(cands)
    if not members:
        return None, None, {}
    mt = {}
    for n in members:
        tfs = [c["true_from"] for c in by[n] if c["true_from"] is not None]
        mt[n] = min(tfs) if tfs else None
    tf = None if any(v is None for v in mt.values()) else max(mt.values())
    return members, tf, mt

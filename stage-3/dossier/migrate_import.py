"""Stage-2 state -> stage-3 state (spec stage 3, "Upgrades"; rulings RUL3-2, RUL3-5, RUL3-8).

A stage-1 export is first migrated to stage 2 (store.migrate_v1); this module then:
- keeps every stage-2 build with its time, outcome and spending; each ready one keeps the
  candidates it gathered (now with true_from and learned_at) and, for each URL it gathered,
  one page version whose true_from follows from that page's Effective / Published lines as
  that build gathered them;
- turns state the earlier service had itself imported (no ready build of its own, but a
  researched_at) into one synthetic ready build at the dossier's researched_at;
- gives every field that has a value one `initial` history entry (learned_at = researched_at);
- starts the feed empty; executives is unknown everywhere.
The original records are kept beside the new ones for provenance.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone

from . import clock as clk
from .builds import (EXEC_TITLES, cand_key, raw_candidates, select_executives, select_six,
                     valid_day)
from .store import ALL_FIELDS, FIELD_NAMES

EMPTY = {"value": None, "status": "unknown", "true_from": None, "learned_at": None,
         "citations": [], "candidates": []}


def header_lines(text: str) -> dict:
    """The leading `Name: value` header lines of a served page text, up to the first empty
    line (stage-1 §4 Pages)."""
    out = {}
    if not isinstance(text, str):
        return out
    for line in text.splitlines():
        if not line.strip():
            break
        if ":" not in line:
            break
        k, v = line.split(":", 1)
        k = k.strip()
        if not k or " " in k:
            break
        out.setdefault(k, v.strip())
    return out


def day_of_published(published_at) -> str | None:
    dt = clk.parse_rfc3339(published_at) if isinstance(published_at, str) else None
    return dt.astimezone(timezone.utc).date().isoformat() if dt else None


def page_true_from(pages: list, url: str, published_at=None) -> str | None:
    """true_from of a page as a build gathered it: its Effective line (a real date), else the
    UTC date of its publication time, else null (RUL3-1)."""
    eff, pub = None, published_at
    for p in pages or []:
        if not isinstance(p, dict) or p.get("url") != url:
            continue
        hdr = header_lines(p.get("text"))
        eff = eff or valid_day(hdr.get("Effective"))
        if pub is None and hdr.get("Published"):
            pub = hdr.get("Published")
    return eff or day_of_published(pub)


def _cands_of_stage2_fields(fields: dict, pages: list) -> dict:
    """{field: [raw candidate]} from a stage-2 build's served fields, with true_from."""
    out = {n: [] for n in ALL_FIELDS}
    for n in FIELD_NAMES:
        for c in ((fields or {}).get(n) or {}).get("candidates") or []:
            if not isinstance(c, dict) or c.get("value") is None:
                continue
            rc = {k: c.get(k) for k in ("value", "url", "excerpt", "provider", "kind", "published_at")}
            rc["true_from"] = page_true_from(pages, c.get("url"), c.get("published_at"))
            out[n].append(rc)
    return out


def _versions(cands: dict, pages: list) -> list:
    """One page version per URL the build gathered (pages it was served, and candidate URLs)."""
    urls = []
    for p in pages or []:
        if isinstance(p, dict) and isinstance(p.get("url"), str) and p["url"] not in urls:
            urls.append(p["url"])
    for n in ALL_FIELDS:
        for c in cands.get(n) or []:
            if c.get("url") not in urls:
                urls.append(c.get("url"))
    out = []
    for u in urls:
        vc = [{**c, "field": n} for n in ALL_FIELDS for c in cands.get(n) or [] if c.get("url") == u]
        tf = vc[0]["true_from"] if vc else page_true_from(pages, u)
        out.append({"url": u, "true_from": tf, "candidates": vc})
    return out


def _serve(cands: dict, build_time: str, learned: dict) -> dict:
    def learned_of_for(field):
        def lo(c):
            k = cand_key(field, c)
            learned.setdefault(k, build_time)
            return build_time, learned[k]
        return lo
    fields = {n: select_six(n, cands.get(n) or [], learned_of_for(n)) for n in FIELD_NAMES}
    fields["executives"] = select_executives([], learned_of_for("executives"))
    return fields


def migrate_v2(st: dict) -> dict:
    st = copy.deepcopy(st)
    for dom, d in st["dossiers"].items():
        researched_at = d.get("researched_at")
        learned: dict = {}
        kept: list = []
        last_ready_fields = None
        for bid in d.get("builds") or []:
            b = st["builds"].get(bid)
            if not isinstance(b, dict):
                continue
            kept.append(bid)
            if b.get("status") != "ready":
                b.setdefault("fields", None)
                continue
            pages = b.get("pages") or []
            cands = _cands_of_stage2_fields(b.get("fields"), pages)
            t = b.get("started_at") or researched_at
            fields = _serve(cands, t, learned)
            b["stage2_fields"] = b.get("fields")
            b["fields"] = fields
            b["snapshot"] = {"fields": fields, "researched_at": t}
            b["page_versions"] = _versions(cands, pages)
            last_ready_fields = fields
        if last_ready_fields is None and researched_at is not None:
            # state the earlier service had itself imported: one ready build at researched_at
            bid = f"imp_{d['dossier_id']}"
            cands = _cands_of_stage2_fields(d.get("fields"), [])
            for n in FIELD_NAMES:  # imported candidates: learned_at = retrieved_at
                for c, src in zip(cands[n], [x for x in (d["fields"].get(n) or {}).get("candidates") or []
                                             if isinstance(x, dict) and x.get("value") is not None]):
                    learned.setdefault(cand_key(n, c), src.get("retrieved_at") or researched_at)
            fields = _serve(cands, researched_at, learned)
            st["builds"][bid] = {"build_id": bid, "dossier_id": d["dossier_id"], "domain": dom,
                                 "started_at": researched_at, "finished_at": researched_at,
                                 "status": "ready", "ok": True,
                                 "spent_units": d.get("spent_units", 0) - sum(
                                     (st["builds"].get(x) or {}).get("spent_units", 0) for x in kept),
                                 "fields": fields, "snapshot": {"fields": fields, "researched_at": researched_at},
                                 "page_versions": _versions(cands, []), "calls": [], "pages": [],
                                 "synthetic": "imported state counts as one ready build"}
            kept.append(bid)
            last_ready_fields = fields
        d["stage2_builds"] = list(d.get("builds") or [])
        d["builds"] = kept
        d["learned"] = learned
        # current fields: those of the last ready build; one `initial` entry per valued field
        cur = copy.deepcopy(last_ready_fields) if last_ready_fields else {n: copy.deepcopy(EMPTY) for n in ALL_FIELDS}
        history = {n: [] for n in ALL_FIELDS}
        for n in ALL_FIELDS:
            f = cur[n]
            if f["value"] is None:
                f["learned_at"] = None
                continue
            f["learned_at"] = researched_at
            history[n].append({"type": "initial", "value": f["value"], "true_from": f["true_from"],
                               "learned_at": researched_at, "citations": list(f["citations"])})
        # as_of answers take field learned_at/true_from from that history (spec Upgrades)
        for bid in kept:
            snap = (st["builds"][bid].get("snapshot") or {}).get("fields")
            if not snap:
                continue
            for n in ALL_FIELDS:
                f = snap[n]
                if f["value"] is None:
                    f["learned_at"] = None
                elif history[n] and history[n][0]["value"] == f["value"]:
                    f["learned_at"] = history[n][0]["learned_at"]
                    f["true_from"] = history[n][0]["true_from"]
                else:
                    f["learned_at"] = st["builds"][bid].get("started_at")
        d["stage2_fields"] = d.get("fields")
        d["fields"] = cur
        d["history"] = history
    st["feed"] = []
    st.setdefault("seq", {})["feed"] = 0
    st["state_version"] = 3
    st.setdefault("migrations", []).append({"from_state_version": 2, "to_state_version": 3})
    return st


__all__ = ["migrate_v2", "header_lines", "page_true_from", "EXEC_TITLES"]
_ = datetime

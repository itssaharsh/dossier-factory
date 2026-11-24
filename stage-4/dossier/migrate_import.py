"""Stage-1 / stage-2 state -> stage-3 state (spec stage 3 "Upgrades"; RUL3-2, RUL3-5, RUL3-8).

Builds come from builder-two's research.migrate.derive_builds: stage-1 builds collapse into one
ready build at the time of the last ready one; stage-2 builds keep their time, outcome and
spending, and a ready one keeps its candidates with one page version per URL. This module
installs them, sets the current fields from the last ready build, gives every field that has
a value one `initial` history entry (learned_at = researched_at), and starts the feed empty.
Original records are kept beside the new ones for provenance.
"""
from __future__ import annotations

import copy

from . import temporal
from .builds import learned_key, served
from .store import ALL_FIELDS, empty_fields


def migrate(st: dict, from_version: int) -> dict:
    from .research import migrate as rmigrate
    st = copy.deepcopy(st)
    for dom, d in st["dossiers"].items():
        researched_at = d.get("researched_at")
        old_ids = [bid for bid in d.get("builds") or [] if isinstance(st["builds"].get(bid), dict)]
        derived = rmigrate.derive_builds(dom, [st["builds"][bid] for bid in old_ids], researched_at)
        ids, learned, last_ready = [], {}, None
        for i, b in enumerate(derived):
            bid = b.get("build_id") if b.get("build_id") and not b.get("imported") else None
            if bid is None or bid in ids:
                bid = f"imp_{d['dossier_id']}_{i}"
            b = dict(b, build_id=bid)
            if b.get("status") == "ready":
                b.setdefault("started_at", researched_at)
                # served fields of the kept build: the selected value's learned_at is set below
                recs = temporal.update_records({}, b["fields"], b["started_at"])
                b["fields"] = served(b["fields"], recs)
                b["snapshot"] = {"fields": b["fields"], "researched_at": b["started_at"]}
                for v in b.get("page_versions") or []:
                    for c in v.get("candidates") or []:
                        k = temporal.LearnedIndex.key(c["field"], c)
                        learned.setdefault(learned_key(k), c.get("learned_at") or b["started_at"])
                last_ready = b
            st["builds"][bid] = b
            ids.append(bid)
        if last_ready is None and researched_at is not None and from_version >= 2 \
                and any(((d.get("fields") or {}).get(n) or {}).get("candidates") for n in ALL_FIELDS):
            # state the stage-2 service had itself imported, with no build record of its own
            bid = f"imp_{d['dossier_id']}"
            cands = {n: [{k: v for k, v in c.items() if k not in ("selected", "retrieved_at")}
                         for c in ((d["fields"].get(n) or {}).get("candidates") or [])] for n in ALL_FIELDS}
            idx = temporal.LearnedIndex()
            stamped = {n: idx.stamp(n, cands[n], researched_at) for n in ALL_FIELDS}
            sel = temporal.select_all(stamped, retrieved_at=researched_at)
            fields = served(sel, temporal.update_records({}, sel, researched_at))
            versions: dict = {}
            for n in ALL_FIELDS:
                for c in stamped[n]:
                    versions.setdefault(c["url"], {"url": c["url"], "true_from": None, "candidates": []})[
                        "candidates"].append({**c, "field": n})
            st["builds"][bid] = {"build_id": bid, "dossier_id": d["dossier_id"], "domain": dom,
                                 "started_at": researched_at, "finished_at": researched_at,
                                 "status": "ready", "ok": True, "spent_units": d.get("spent_units", 0),
                                 "fields": fields, "snapshot": {"fields": fields, "researched_at": researched_at},
                                 "page_versions": list(versions.values()), "calls": [], "pages": [],
                                 "imported": True}
            for k, v in idx.seen.items():
                learned.setdefault(learned_key(k), v)
            ids.append(bid)
            last_ready = st["builds"][bid]
        d[f"stage{from_version}_builds"] = old_ids
        d[f"stage{from_version}_fields"] = d.get("fields")
        d["builds"] = ids
        d["learned"] = learned
        cur = copy.deepcopy(last_ready["fields"]) if last_ready else empty_fields()
        records = {}
        for n in ALL_FIELDS:
            f = cur[n]
            f["learned_at"] = researched_at if f.get("value") is not None else None
            if f.get("value") is None:
                f["true_from"] = None
            records[n] = temporal.record_of(f, f["learned_at"])
            if n == "executives":
                records[n]["member_true_from"] = temporal.member_true_froms(f)
        d["fields"] = cur
        d["records"] = records
        d["history"] = temporal.initial_history(records, researched_at)
    st["feed"] = []
    st.setdefault("seq", {})["feed"] = 0
    st["state_version"] = 3
    st.setdefault("migrations", []).append({"from_state_version": from_version, "to_state_version": 3})
    return st


# ---------------------------------------------------------------------------- stage 3 -> stage 4

def _v4_field(name: str, f: dict | None) -> dict:
    """A stage-3 served field with the stage-4 keys: every candidate has an origin (the host of
    its URL unless recorded, RUL4-8), origins / corroborated from them; investors unknown."""
    from . import lineage, selection
    from .builds import _member_map
    if name == "investors" or not isinstance(f, dict):
        return copy.deepcopy(EMPTY_V4)
    f = copy.deepcopy(f)
    for c in f.get("candidates") or []:
        c["origin"] = c.get("origin") or lineage.default_origin(c.get("url") or "")
    if f.get("value") is None:
        f.update({"origins": [], "corroborated": False})
    elif name == "executives":
        f.update(lineage.members_origins_info(_member_map(name, f)))
    else:
        same = [c for c in f.get("candidates") or [] if selection.same_value(c.get("value"), f["value"])]
        f.update(lineage.origins_info(same))
    f.setdefault("corroborated_since", None)
    return f


def migrate_v4(st: dict) -> dict:
    """Stage-3 state (or a stage-1/2 state already brought to stage 3) -> stage 4."""
    from . import lineage
    from .builds import corroborated_since
    from .store import ALL_FIELDS as F8
    st = copy.deepcopy(st)
    for dom, d in st["dossiers"].items():
        hist = d.setdefault("history", {})
        hist.setdefault("investors", [])
        recs = d.setdefault("records", {})
        recs["investors"] = {"value": None, "true_from": None, "learned_at": None, "citations": [],
                             "member_true_from": {}}
        ready = []
        for bid in d.get("builds") or []:
            b = st["builds"].get(bid)
            if not isinstance(b, dict):
                continue
            for v in b.get("page_versions") or []:
                for c in v.get("candidates") or []:
                    c["origin"] = c.get("origin") or lineage.default_origin(c.get("url") or v.get("url") or "")
            if b.get("status") != "ready":
                continue
            snap_src = (b.get("snapshot") or {}).get("fields") or b.get("fields") or {}
            fields = {n: _v4_field(n, snap_src.get(n)) for n in F8}
            b["fields"] = fields
            b["snapshot"] = {**(b.get("snapshot") or {}), "fields": fields}
            ready.append(b)
            t = temporal.instant(b.get("started_at"))
            for n in F8:
                h_upto = [e for e in hist.get(n) or [] if (temporal.instant(e.get("learned_at")) or 0) <= (t or 0)]
                fields[n]["corroborated_since"] = corroborated_since(n, list(ready), fields[n].get("value"), h_upto)
        cur = {n: _v4_field(n, (d.get("fields") or {}).get(n)) for n in F8}
        for n in F8:
            cur[n]["corroborated_since"] = corroborated_since(n, ready, cur[n].get("value"), hist.get(n) or [])
        d["fields"] = cur
    st["batches"] = st.get("batches") or {}
    st.setdefault("seq", {}).setdefault("batch", 0)
    st["state_version"] = 4
    st.setdefault("migrations", []).append({"from_state_version": 3, "to_state_version": 4})
    return st


EMPTY_V4 = {"value": None, "status": "unknown", "true_from": None, "learned_at": None,
            "citations": [], "candidates": [], "origins": [], "corroborated": False,
            "corroborated_since": None}

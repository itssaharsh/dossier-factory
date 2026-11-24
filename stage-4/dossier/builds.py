"""Build orchestration (spec §8 Builds).

One build per dossier at a time. A build runs the research engine on a background thread and,
when it completes, writes its whole outcome in one commit: nothing a build produces is visible
before then. Reset/import bump the store generation; a build from an older generation, or one
that is no longer its dossier's running build, never writes.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import threading
import time

from . import clock as clk
from . import selection
from . import temporal
from .store import ALL_FIELDS, Append, DELETE, FIELD_NAMES, Store

log = logging.getLogger("dossier.builds")

BUDGET_UNITS = 80
ENGINE_DEADLINE_S = 280.0
HARD_END_S = 295.0  # a build always ends ready/failed within 300 s of its request


def _engine():
    from . import research
    return research


def _plain(obj):
    """Convert a BuildResult (dataclass or dict) into JSON-safe plain data."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        obj = dataclasses.asdict(obj)
    return json.loads(json.dumps(obj, default=_default))


def _default(o):
    if isinstance(o, (bytes, bytearray)):
        return o.decode("utf-8", "replace")
    if dataclasses.is_dataclass(o) and not isinstance(o, type):
        return dataclasses.asdict(o)
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


EXEC_TITLES = temporal.TITLES


def valid_day(v):
    """A 'YYYY-MM-DD' naming a real date, else None (RUL3-1)."""
    d = temporal.parse_date(v)
    return v if d is not None else None


def raw_candidates(raw_fields) -> dict:
    """{field: [candidate]} from the engine's BuildResult.fields (seven fields; executives
    candidates carry a title)."""
    raw_fields = raw_fields if isinstance(raw_fields, dict) else {}
    out = {}
    for n in ALL_FIELDS:
        f = raw_fields.get(n) if isinstance(raw_fields.get(n), dict) else {}
        cands = f.get("candidates") if isinstance(f.get("candidates"), list) else []
        cands = [{k: v for k, v in c.items() if k not in ("selected", "retrieved_at", "learned_at")}
                 for c in cands if isinstance(c, dict) and c.get("value") is not None]
        if n == "executives":
            cands = [c for c in cands if c.get("title") in EXEC_TITLES]
        out[n] = cands
    return out


def page_versions_of(res: dict, cands_by_field: dict) -> list:
    """The engine's page versions ([{url, true_from, candidates:[candidate + field]}]); when it
    gives none, one version per URL that yielded candidates."""
    pv = res.get("page_versions")
    if isinstance(pv, list) and pv:
        return [v for v in pv if isinstance(v, dict) and isinstance(v.get("url"), str)]
    by_url: dict = {}
    for n, cands in cands_by_field.items():
        for c in cands:
            v = by_url.setdefault(c.get("url"), {"url": c.get("url"), "true_from": valid_day(c.get("true_from")),
                                                 "candidates": []})
            v["candidates"].append({**c, "field": n})
    return list(by_url.values())


def learned_index(d: dict) -> "temporal.LearnedIndex":
    """The dossier's persisted candidate learned_at index (keys stored as JSON lists)."""
    return temporal.LearnedIndex({tuple(json.loads(k)): v for k, v in (d.get("learned") or {}).items()})


def learned_key(k: tuple) -> str:
    return json.dumps(list(k), separators=(",", ":"), ensure_ascii=False)


def served(selections: dict, records: dict) -> dict:
    """Served fields: temporal's selections with the selected value's learned_at."""
    out = {}
    for n in ALL_FIELDS:
        f = dict(selections[n])
        f["learned_at"] = records[n]["learned_at"] if f.get("value") is not None else None
        if f.get("value") is None:
            f["true_from"] = None
        out[n] = f
    return out


def normalise_fields(raw, retrieved_at: str | None = None) -> dict:
    """Served fields of one build with no earlier history (tests, tools)."""
    sel = temporal.select_all(raw_candidates(raw), retrieved_at=retrieved_at)
    recs = temporal.update_records({}, sel, retrieved_at)
    return served(sel, recs)


class BuildManager:
    def __init__(self, store: Store):
        self.store = store

    def start(self, domain: str, build_time: str, dossier: dict | None = None):
        """Ops that register a running build for `domain`; caller holds the store lock and
        commits them, then calls launch(). Returns (ops, build_id)."""
        st = self.store.state
        bid, n = self.store.next_id("build", "b_", st["builds"])
        d = dossier if dossier is not None else st["dossiers"][domain]
        build = {"build_id": bid, "dossier_id": d["dossier_id"], "domain": domain,
                 "started_at": build_time, "finished_at": None, "status": "running",
                 "ok": None, "spent_units": 0, "fields": None, "calls": [], "pages": [],
                 "engine_error": None, "budget_units": BUDGET_UNITS}
        ops = [(("seq", "build"), n), (("builds", bid), build),
               (("dossiers", domain, "building"), bid),
               (("dossiers", domain, "builds"), list(d.get("builds", [])) + [bid])]
        return ops, bid

    def launch(self, domain: str, bid: str) -> None:
        gen = self.store.generation
        t = threading.Thread(target=self._run, args=(domain, bid, gen),
                             name=f"build-{bid}", daemon=True)
        t.start()

    def _stale(self, domain, bid, gen) -> bool:
        if self.store.generation != gen:
            return True
        d = self.store.state["dossiers"].get(domain)
        return d is None or d.get("building") != bid

    def _run(self, domain: str, bid: str, gen: int) -> None:
        started = time.monotonic()
        abandon = threading.Event()
        box: dict = {}

        def cancelled() -> bool:
            return abandon.is_set() or self.store.generation != gen

        def work():
            try:
                box["result"] = _engine().run_build(
                    domain, budget=BUDGET_UNITS, deadline_s=ENGINE_DEADLINE_S, cancelled=cancelled)
            except BaseException as e:  # noqa: BLE001 - an engine crash fails the build
                log.exception("research engine failed for %s", domain)
                box["error"] = f"{type(e).__name__}: {e}"

        w = threading.Thread(target=work, name=f"engine-{bid}", daemon=True)
        w.start()
        w.join(max(0.0, HARD_END_S - (time.monotonic() - started)))
        if w.is_alive():
            abandon.set()
            box["error"] = "hard end reached"
        self._finish(domain, bid, gen, box.get("result"), box.get("error"))

    def _finish(self, domain, bid, gen, result, error) -> None:
        try:
            res = _plain(result) if result is not None else {}
        except Exception as e:  # noqa: BLE001
            res, error = {}, f"unserialisable result: {e}"
        ok = bool(res.get("ok")) and error is None
        spent = res.get("spent_units", 0)
        if not isinstance(spent, int) or isinstance(spent, bool) or spent < 0:
            spent = 0
        with self.store.lock:
            if self._stale(domain, bid, gen):
                return
            st = self.store.state
            d = st["dossiers"][domain]
            b = dict(st["builds"][bid])
            build_time = b["started_at"]
            b.update({"finished_at": clk.fmt(self.store.now()),
                      "status": "ready" if ok else "failed", "ok": ok, "spent_units": spent,
                      "calls": res.get("calls") or [], "pages": res.get("pages") or [],
                      "engine_error": error,
                      "engine_result_extra": {k: v for k, v in res.items()
                                              if k not in ("ok", "spent_units", "fields", "calls",
                                                           "pages", "page_versions")}})
            ops = [(("dossiers", domain, "building"), None),
                   (("dossiers", domain, "spent_units"), d["spent_units"] + spent),
                   (("dossiers", domain, "outcome"), "ready" if ok else "failed")]
            if ok:
                cands = raw_candidates(res.get("fields"))
                idx = learned_index(d)
                before = set(idx.seen)
                stamped = {n: idx.stamp(n, cands[n], build_time) for n in ALL_FIELDS}
                selections = temporal.select_all(stamped, retrieved_at=build_time)
                first_ready = d.get("researched_at") is None and not any((d.get("history") or {}).values())
                hist, feed, records = temporal.diff_build(d.get("records") or {}, selections, build_time,
                                                          first_ready=first_ready)
                fields = served(selections, records)
                seq = st["seq"].get("feed", 0)
                entries = []
                for e in feed:
                    seq += 1
                    entries.append({"seq": seq, "domain": domain, **e})
                b["fields"] = fields
                b["snapshot"] = {"fields": fields, "researched_at": build_time}
                b["page_versions"] = page_versions_of(res, cands)
                b["raw_fields"] = res.get("fields")
                ops += [(("dossiers", domain, "fields"), fields),
                        (("dossiers", domain, "records"), records),
                        (("dossiers", domain, "researched_at"), build_time)]
                for k in set(idx.seen) - before:
                    ops.append((("dossiers", domain, "learned", learned_key(k)), idx.seen[k]))
                for n, e in hist.items():
                    if e is not None:
                        ops.append((("dossiers", domain, "history", n), Append([e])))
                if entries:
                    ops += [(("feed",), Append(entries)), (("seq", "feed"), seq)]
            else:
                b["fields"] = None
            ops.insert(0, (("builds", bid), b))
            self.store.commit(ops)


__all__ = ["BuildManager", "DELETE"]

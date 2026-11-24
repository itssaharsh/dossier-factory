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
from .store import DELETE, FIELD_NAMES, Store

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


def normalise_fields(raw, retrieved_at: str | None = None) -> dict:
    """Served fields from the engine's candidates: ranked by the selection rule, the first
    selected, value/status/citations derived from them, retrieved_at = the build's time."""
    out = {}
    raw = raw if isinstance(raw, dict) else {}
    for n in FIELD_NAMES:
        f = raw.get(n) if isinstance(raw.get(n), dict) else {}
        cands = f.get("candidates") if isinstance(f.get("candidates"), list) else []
        cands = [c for c in cands if isinstance(c, dict) and c.get("value") is not None]
        out[n] = selection.select_field(cands, retrieved_at=retrieved_at)
    return out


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
            fields = normalise_fields(res.get("fields"), self.store.state["builds"][bid]["started_at"])
            st = self.store.state
            d = st["dossiers"][domain]
            b = dict(st["builds"][bid])
            b.update({"finished_at": clk.fmt(self.store.now()),
                      "status": "ready" if ok else "failed", "ok": ok, "spent_units": spent,
                      "fields": fields, "calls": res.get("calls") or [],
                      "pages": res.get("pages") or [], "engine_error": error,
                      "engine_result_extra": {k: v for k, v in res.items()
                                              if k not in ("ok", "spent_units", "fields",
                                                           "calls", "pages")}})
            ops = [(("builds", bid), b),
                   (("dossiers", domain, "building"), None),
                   (("dossiers", domain, "spent_units"), d["spent_units"] + spent),
                   (("dossiers", domain, "outcome"), "ready" if ok else "failed")]
            if ok:
                ops += [(("dossiers", domain, "fields"), fields),
                        (("dossiers", domain, "researched_at"), b["started_at"])]
            self.store.commit(ops)


__all__ = ["BuildManager", "DELETE"]

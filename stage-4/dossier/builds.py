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


def ledger_spent(b: dict) -> int:
    """Units charged to a build. A finished build: its spent_units. A running build: the sum
    of its durable ledger, counting a reservation whose call has no outcome yet (in flight)
    at its full price."""
    if b.get("status") != "running" and "spent_final" in b:
        return int(b["spent_final"])
    total = 0
    for e in (b.get("ledger") or {}).values():
        total += e["units"] if e.get("billed") is None else e["billed"]
    return total


class SharedPool:
    """A batch's shared budget: every reservation of every build of the batch passes here."""

    def __init__(self, cap: int, used: int = 0):
        self.cap = int(cap)
        self.used = int(used)
        self.lock = threading.Lock()

    def take(self, units: int) -> bool:
        with self.lock:
            if self.used + units > self.cap:
                return False
            self.used += units
            return True

    def give_back(self, units: int) -> None:
        with self.lock:
            self.used = max(0, self.used - units)


class LedgerBudget:
    """A build's budget as the engine sees it (stage 4): reserve before each provider call,
    settle after it. Every reservation and outcome is committed to the journal (fsync'd)
    before the call starts / the engine continues, so a kill -9 never loses a billed unit.
    Caps: 80 units per build (§9) and, for a batch's build, the batch's shared budget."""

    def __init__(self, manager: "BuildManager", bid: str, gen: int, cap: int = BUDGET_UNITS,
                 parent: SharedPool | None = None):
        self.m, self.bid, self.gen = manager, bid, gen
        self.cap = int(cap)
        self.parent = parent
        self.lock = threading.Lock()
        self.used = 0
        self.n = 0

    # the engine's view
    def remaining(self) -> int:
        with self.lock:
            left = self.cap - self.used
        if self.parent is not None:
            with self.parent.lock:
                left = min(left, self.parent.cap - self.parent.used)
        return max(0, left)

    def can_afford(self, units: int) -> bool:
        return units <= self.remaining()

    def reserve(self, units: int, info: dict | None = None):
        units = int(units)
        with self.lock:
            if self.used + units > self.cap:
                return None
            if self.parent is not None and not self.parent.take(units):
                return None
            self.used += units
            self.n += 1
            token = f"c{self.n}"
        entry = {"units": units, "billed": None, "info": _plain(info or {}),
                 "reserved_at": time.time()}
        if not self.m.ledger_write(self.bid, self.gen, token, entry):
            self._undo(units)
            return None  # the build was superseded (reset/import): make no call
        return token

    def settle(self, token, billed: int) -> None:
        if token is None:
            return
        with self.m.store.lock:
            b = self.m.store.state["builds"].get(self.bid)
            e = ((b or {}).get("ledger") or {}).get(token)
            units = e["units"] if e else 0
        billed = max(0, min(int(billed), units))
        self._undo(units - billed)
        self.m.ledger_settle(self.bid, self.gen, token, billed)

    def _undo(self, units: int) -> None:
        if units <= 0:
            return
        with self.lock:
            self.used -= units
        if self.parent is not None:
            self.parent.give_back(units)


class BuildManager:
    def __init__(self, store: Store):
        self.store = store
        self.pools: dict[str, SharedPool] = {}

    def open_batch(self, batch_id: str, budget_units: int) -> SharedPool:
        from .batches import batch_spent
        with self.store.lock:
            p = self.pools.get(batch_id)
            if p is None:
                b = (self.store.state.get("batches") or {}).get(batch_id) or {}
                p = SharedPool(budget_units, batch_spent(self.store.state, b) if b else 0)
                self.pools[batch_id] = p
            return p

    def ledger_write(self, bid: str, gen: int, token: str, entry: dict) -> bool:
        with self.store.lock:
            if self.store.generation != gen or bid not in self.store.state["builds"]:
                return False
            if self.store.state["builds"][bid].get("status") != "running":
                return False
            self.store.commit([(("builds", bid, "ledger", token), entry)])
            return True

    def ledger_settle(self, bid: str, gen: int, token: str, billed: int) -> None:
        with self.store.lock:
            if self.store.generation != gen or bid not in self.store.state["builds"]:
                return
            b = self.store.state["builds"][bid]
            if token not in (b.get("ledger") or {}):
                return
            self.store.commit([(("builds", bid, "ledger", token, "billed"), billed)])

    def start(self, domain: str, build_time: str, dossier: dict | None = None, batch_id: str | None = None):
        """Ops that register a running build for `domain`; caller holds the store lock and
        commits them, then calls launch(). Returns (ops, build_id)."""
        st = self.store.state
        bid, n = self.store.next_id("build", "b_", st["builds"])
        d = dossier if dossier is not None else st["dossiers"][domain]
        build = {"build_id": bid, "dossier_id": d["dossier_id"], "domain": domain,
                 "started_at": build_time, "finished_at": None, "status": "running",
                 "ok": None, "spent_units": 0, "fields": None, "calls": [], "pages": [],
                 "engine_error": None, "budget_units": BUDGET_UNITS, "batch_id": batch_id,
                 "ledger": {}}
        ops = [(("seq", "build"), n), (("builds", bid), build),
               (("dossiers", domain, "building"), bid),
               (("dossiers", domain, "builds"), list(d.get("builds", [])) + [bid])]
        return ops, bid

    def launch(self, domain: str, bid: str) -> None:
        gen = self.store.generation
        t = threading.Thread(target=self._run, args=(domain, bid, gen),
                             name=f"build-{bid}", daemon=True)
        t.start()

    def budget_for(self, bid: str, gen: int):
        """The durable ledger budget for a build (with its batch's shared pool)."""
        with self.store.lock:
            b = self.store.state["builds"].get(bid) or {}
            batch_id = b.get("batch_id")
            batch = (self.store.state.get("batches") or {}).get(batch_id) if batch_id else None
        parent = self.open_batch(batch_id, batch["budget_units"]) if batch else None
        return LedgerBudget(self, bid, gen, BUDGET_UNITS, parent)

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
                    domain, budget=self.budget_for(bid, gen), deadline_s=ENGINE_DEADLINE_S,
                    cancelled=cancelled)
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
            if b.get("ledger"):
                # the durable ledger is the build's charge: every reserved call, billed or
                # still in flight, at most 80 units and within its batch's budget
                spent = ledger_spent(b)
            b["spent_final"] = spent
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

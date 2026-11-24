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
from . import lineage, temporal
from .research import budget as rbudget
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
        f.setdefault("origins", [])
        f.setdefault("corroborated", False)
        f.setdefault("corroborated_since", None)
        out[n] = f
    return out


def _member_map(field: str, f: dict) -> dict:
    """{member key: [candidates of that member]} for executives ((title, name)) and investors
    (name), from one build's served field."""
    out: dict = {}
    if field == "executives":
        keys = [(m["title"], selection.canon_value(m["name"])) for m in (f.get("value") or [])]
        for k in keys:
            out[k] = [c for c in f.get("candidates") or []
                      if c.get("title") == k[0] and selection.same_value(c.get("value"), k[1])]
    else:
        for name in f.get("value") or []:
            k = selection.canon_value(name)
            out[k] = [c for c in f.get("candidates") or [] if selection.same_value(c.get("value"), k)]
    return out


def corroborated_since(field: str, ready: list, value, history: list):
    """Stage 4 corroborated_since of the selected value after the ready builds `ready`
    (served-field snapshots in build order, the latest last; RUL4-3).
    Six fields: standing origins accumulate over the builds since the one that made the value
    selected (the learned_at of its latest history entry). executives/investors: per member,
    since the build after which it last became a member."""
    if value is None or not ready:
        return None
    snaps = [((b.get("snapshot") or {}).get("fields") or b.get("fields") or {}).get(field) or {} for b in ready]
    times = [b.get("started_at") for b in ready]
    if field in ("executives", "investors"):
        maps = [_member_map(field, f) for f in snaps]
        current = maps[-1]
        became = {}
        for k in current:
            idx = len(maps) - 1
            while idx > 0 and k in maps[idx - 1]:
                idx -= 1
            became[k] = idx
        return lineage.corroborated_since_members(list(zip(times, maps)), became)
    last = history[-1] if history else None
    since = temporal.instant(last.get("learned_at")) if last and last.get("value") is not None else None
    start = 0
    if since is not None:
        start = next((i for i, t in enumerate(times) if (temporal.instant(t) or 0) >= since), len(times) - 1)
    seq = [(times[i], [c for c in snaps[i].get("candidates") or []
                       if selection.same_value(c.get("value"), value)]) for i in range(start, len(snaps))]
    return lineage.corroborated_since_single(seq)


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


class LedgerBudget(rbudget.Budget):
    """The engine's Budget (research/budget.py) with a durable ledger (stage 4 Restarts).

    reserve() commits an intent entry, at the call's full price, to the journal (fsync'd)
    before it returns True, so a kill -9 never loses a billed unit; refund()/settle() commit the
    outcome. Caps: 80 units per build and, for a batch's build, the batch's SharedLedger."""

    def __init__(self, manager: "BuildManager", bid: str, gen: int, shared=None):
        super().__init__(per_build=BUDGET_UNITS, shared=shared)
        self.m, self.bid, self.gen = manager, bid, gen
        self._q_lock = threading.Lock()
        self._open: dict[int, list[str]] = {}  # price -> intents with no outcome yet, oldest first
        self._n = 0

    def reserve(self, units: int) -> bool:
        if not super().reserve(units):
            return False
        with self._q_lock:
            self._n += 1
            token = f"c{self._n}"
        if not self.m.ledger_write(self.bid, self.gen, token,
                                   {"units": int(units), "billed": None, "reserved_at": time.time()}):
            super().refund(units)
            return False  # the build was superseded (reset/import): make no call
        with self._q_lock:
            self._open.setdefault(int(units), []).append(token)
        return True

    def _close(self, units: int, billed: int) -> None:
        with self._q_lock:
            q = self._open.get(int(units)) or []
            token = q.pop(0) if q else None
        if token is not None:
            self.m.ledger_settle(self.bid, self.gen, token, max(0, int(billed)))

    def refund(self, units: int) -> None:
        super().refund(units)
        self._close(units, 0)

    def settle(self, reserved: int, actual: int) -> None:
        if actual < reserved:
            rbudget.Budget.refund(self, reserved - actual)
        self._close(reserved, min(actual, reserved))


class BuildManager:
    def __init__(self, store: Store):
        self.store = store
        self.pools: dict = {}

    def open_batch(self, batch_id: str, budget_units: int):
        """The batch's shared ledger (one per batch per process)."""
        from .batches import batch_spent
        with self.store.lock:
            p = self.pools.get((self.store.generation, batch_id))
            if p is None:
                b = (self.store.state.get("batches") or {}).get(batch_id) or {}
                p = rbudget.SharedLedger(budget_units, batch_spent(self.store.state, b) if b else 0)
                self.pools[(self.store.generation, batch_id)] = p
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
        return LedgerBudget(self, bid, gen, parent)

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
                b["fields"] = fields
                ready_prev = [st["builds"][x] for x in d.get("builds") or []
                              if x in st["builds"] and st["builds"][x].get("status") == "ready"]
                for n in ALL_FIELDS:
                    hist_n = list((d.get("history") or {}).get(n) or []) + ([hist[n]] if hist.get(n) else [])
                    fields[n]["corroborated_since"] = corroborated_since(
                        n, ready_prev + [b], fields[n].get("value"), hist_n)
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

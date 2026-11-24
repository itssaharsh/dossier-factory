"""Build orchestration (spec §8 Builds).

One build per dossier at a time. A build runs the research engine on a background thread and,
when it completes, writes its whole outcome in one commit: nothing a build produces is visible
before then. Reset/import bump the store generation; a build from an older generation, or one
that is no longer its dossier's running build, never writes.
"""
from __future__ import annotations

import dataclasses
import json
import re
from datetime import date
import logging
import threading
import time

from . import clock as clk
from . import selection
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


EXEC_TITLES = ("cfo", "coo", "cto")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}", re.ASCII)


def valid_day(v):
    """A 'YYYY-MM-DD' naming a real date, else None (RUL3-1)."""
    if not isinstance(v, str) or not _DAY.fullmatch(v):
        return None
    try:
        date.fromisoformat(v)
    except ValueError:
        return None
    return v


def instant(ts):
    dt = clk.parse_rfc3339(ts) if isinstance(ts, str) else None
    return dt


def canon(v):
    return selection.canon_value(v)


def cand_key(field: str, c: dict) -> str:
    """Identity of a candidate for learned_at: field (and title), value, URL, provider."""
    return json.dumps([field, c.get("title"), canon(c.get("value")), c.get("url"), c.get("provider")],
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _served_candidate(field: str, c: dict, retrieved_at, learned_at, selected: bool) -> dict:
    out = {}
    if field == "executives":
        out["title"] = c.get("title")
    out.update({"value": canon(c.get("value")), "url": c.get("url"), "excerpt": c.get("excerpt"),
                "provider": c.get("provider"), "kind": c.get("kind"),
                "published_at": c.get("published_at"), "true_from": valid_day(c.get("true_from")),
                "retrieved_at": retrieved_at, "learned_at": learned_at, "selected": selected})
    return out


def select_six(field: str, cands: list, learned_of) -> dict:
    """value/status/citations/candidates of one of the six fields; candidates carry their
    retrieved_at/learned_at already (learned_of(c) -> (retrieved_at, learned_at))."""
    ranked = selection.rank(cands)
    if not ranked:
        return {"value": None, "status": "unknown", "true_from": None, "citations": [], "candidates": []}
    out = [_served_candidate(field, c, *learned_of(c), i == 0) for i, c in enumerate(ranked)]
    value = out[0]["value"]
    return {"value": value, "status": selection.status_of(ranked), "true_from": out[0]["true_from"],
            "citations": [{"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
                          for c in out if selection.same_value(c["value"], value)],
            "candidates": out}


def select_executives(cands: list, learned_of) -> dict:
    """The executives field: the selection rule runs per title (cfo, coo, cto)."""
    members, cits, out, contested, tfs = [], [], [], False, []
    for title in EXEC_TITLES:
        ranked = selection.rank([c for c in cands if c.get("title") == title])
        if not ranked:
            continue
        served = [_served_candidate("executives", c, *learned_of(c), i == 0) for i, c in enumerate(ranked)]
        out.extend(served)
        name = served[0]["value"]
        members.append({"title": title, "name": name})
        tfs.append(served[0]["true_from"])
        if selection.status_of(ranked) == "contested":
            contested = True
        cits.extend({"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}
                    for c in served if selection.same_value(c["value"], name))
    if not members:
        return {"value": None, "status": "unknown", "true_from": None, "citations": [], "candidates": []}
    true_from = None if any(t is None for t in tfs) else max(tfs)
    return {"value": members, "status": "contested" if contested else "known", "true_from": true_from,
            "citations": cits, "candidates": out}


def member_true_from(field_value: dict, title: str):
    for c in field_value.get("candidates") or []:
        if c.get("title") == title and c.get("selected"):
            return c.get("true_from")
    return None


def values_equal(field: str, a, b) -> bool:
    if field == "executives":
        a, b = a or [], b or []
        return len(a) == len(b) and all(x.get("title") == y.get("title") and selection.same_value(x.get("name"), y.get("name"))
                                        for x, y in zip(a, b))
    if a is None or b is None:
        return a is None and b is None
    return selection.same_value(a, b)


def entry_type(field: str, old: dict, new: dict) -> str:
    """'correction' or 'change' for a differing selected value (spec: Changes and corrections)."""
    if field != "executives":
        ov, nv, ot, nt = old.get("value"), new.get("value"), old.get("true_from"), new.get("true_from")
        if ov is not None and nv is not None and ot is not None and nt is not None and nt <= ot:
            return "correction"
        return "change"
    om = {m["title"]: m["name"] for m in (old.get("value") or [])}
    nm = {m["title"]: m["name"] for m in (new.get("value") or [])}
    for title in EXEC_TITLES:
        if title not in om and title not in nm:
            continue
        if title in om and title in nm and selection.same_value(om[title], nm[title]):
            continue  # same member: not a differing title
        if title not in om or title not in nm:
            return "change"
        ot, nt = member_true_from(old, title), member_true_from(new, title)
        if ot is None or nt is None or nt > ot:
            return "change"
    return "correction"


def raw_candidates(raw_fields) -> dict:
    """{field: [candidate dicts]} from the engine's BuildResult.fields (stage 3 adds
    executives, true_from and title)."""
    raw_fields = raw_fields if isinstance(raw_fields, dict) else {}
    out = {}
    for n in ALL_FIELDS:
        f = raw_fields.get(n) if isinstance(raw_fields.get(n), dict) else {}
        cands = f.get("candidates") if isinstance(f.get("candidates"), list) else []
        cands = [c for c in cands if isinstance(c, dict) and c.get("value") is not None]
        if n == "executives":
            cands = [c for c in cands if c.get("title") in EXEC_TITLES]
        out[n] = cands
    return out


def page_versions_of(res: dict, cands_by_field: dict) -> list:
    """[{url, true_from, candidates:[{field, ...}]}] for one ready build: the engine's
    page_versions when given, else one version per URL that yielded candidates."""
    pv = res.get("page_versions")
    out = []
    if isinstance(pv, list):
        for v in pv:
            if not isinstance(v, dict) or not isinstance(v.get("url"), str):
                continue
            vc = []
            for c in v.get("candidates") or []:
                if isinstance(c, dict) and c.get("field") in ALL_FIELDS and c.get("value") is not None:
                    vc.append(c)
            out.append({"url": v["url"], "true_from": valid_day(v.get("true_from")), "candidates": vc})
        return out
    by_url: dict = {}
    for n, cands in cands_by_field.items():
        for c in cands:
            v = by_url.setdefault(c.get("url"), {"url": c.get("url"), "true_from": valid_day(c.get("true_from")),
                                                 "candidates": []})
            v["candidates"].append({**c, "field": n})
    return list(by_url.values())


def served_fields(cands_by_field: dict, build_time: str, learned: dict) -> tuple[dict, dict]:
    """Served fields for a ready build and the learned_at index entries it adds."""
    new_learned = {}

    def make_learned_of(field):
        def learned_of(c):
            k = cand_key(field, c)
            if k not in learned and k not in new_learned:
                new_learned[k] = build_time
            return build_time, learned.get(k) or new_learned[k]
        return learned_of

    fields = {}
    for n in FIELD_NAMES:
        fields[n] = select_six(n, cands_by_field.get(n) or [], make_learned_of(n))
    fields["executives"] = select_executives(cands_by_field.get("executives") or [], make_learned_of("executives"))
    return fields, new_learned


def apply_history(domain: str, prev_fields: dict, fields: dict, build_time: str, first_ready: bool):
    """Set each field's learned_at and return (history additions {field: entry}, feed entries
    in field order without seq). First ready build: 'initial' entries, no feed."""
    hist, feed = {}, []
    for n in ALL_FIELDS:
        new, old = fields[n], prev_fields.get(n) or {"value": None}
        if values_equal(n, old.get("value"), new["value"]):
            new["learned_at"] = (old.get("learned_at") or build_time) if new["value"] is not None else None
            continue
        new["learned_at"] = build_time if new["value"] is not None else None
        entry = {"value": new["value"], "true_from": new["true_from"] if new["value"] is not None else None,
                 "learned_at": build_time, "citations": list(new["citations"])}
        if first_ready:
            if new["value"] is None:
                continue
            hist[n] = {"type": "initial", **entry}
            continue
        typ = entry_type(n, old, new)
        hist[n] = {"type": typ, **entry}
        feed.append({"domain": domain, "field": n, "type": typ, "from": old.get("value"), "to": new["value"],
                     "true_from": entry["true_from"], "learned_at": build_time})
    for n in ALL_FIELDS:
        fields[n].setdefault("learned_at", None)
    return hist, feed


def normalise_fields(raw, retrieved_at: str | None = None) -> dict:
    """Stage-2 style served fields (no history) for tests and migration helpers."""
    fields, _ = served_fields(raw_candidates(raw), retrieved_at, {})
    for f in fields.values():
        f["learned_at"] = retrieved_at if f["value"] is not None else None
    return fields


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
                learned = d.get("learned") or {}
                fields, new_learned = served_fields(cands, build_time, learned)
                first_ready = d.get("researched_at") is None and not any((d.get("history") or {}).values())
                hist, feed = apply_history(domain, d.get("fields") or {}, fields, build_time, first_ready)
                seq = st["seq"].get("feed", 0)
                for e in feed:
                    seq += 1
                    e["seq"] = seq
                feed = [{"seq": e.pop("seq"), **e} for e in feed]
                b["fields"] = fields  # the snapshot ?as_of= answers with
                b["snapshot"] = {"fields": fields, "researched_at": build_time}
                b["page_versions"] = page_versions_of(res, cands)
                b["raw_fields"] = res.get("fields")
                ops += [(("dossiers", domain, "fields"), fields),
                        (("dossiers", domain, "researched_at"), build_time)]
                for k, v in new_learned.items():
                    ops.append((("dossiers", domain, "learned", k), v))
                for n, e in hist.items():
                    ops.append((("dossiers", domain, "history", n), Append([e])))
                if feed:
                    ops += [(("feed",), Append(feed)), (("seq", "feed"), seq)]
            else:
                b["fields"] = None
            ops.insert(0, (("builds", bid), b))
            self.store.commit(ops)


__all__ = ["BuildManager", "DELETE"]

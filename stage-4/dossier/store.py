"""In-memory service state with an append-only journal.

Every mutation is one `commit()` of a list of (path, value) operations, applied under the
store lock and appended to the journal (one JSON line, flushed) before the caller answers.
A restarted process replays the journal, so state survives a hard kill of the process.
Reset and import rewrite the journal with a single `replace` record.

State layout (JSON, also the body of `state` in exports, see `export_state`):
  state_version   int, layout version of this object
  users           {user_id: {id, email, display_name, password_hash, created_at, source}}
  emails          {lowercased email: user_id}
  tokens          {sha256(token): {user_id, created_at}}
  dossiers        {domain: {dossier_id, domain, created_at, outcome, fields, researched_at,
                            spent_units, builds: [build_id], building: build_id|None}}
  builds          {build_id: {build_id, dossier_id, domain, started_at, finished_at, status,
                              ok, spent_units, fields, calls, pages, engine_error}}
                  `calls` keeps every raw provider response with its provenance.
  idem            {idem key: {user_id, key, method, path, body, status, response, created_at}}
  seq             {user, dossier, build}: counters for generated ids
"""
from __future__ import annotations

import copy
import json
import os
import threading
from datetime import datetime

from . import clock as clk

STATE_VERSION = 4  # 4: origins, corroboration, investors, batches, call ledgers; 2: candidates + contested; 3: executives, true_from/learned_at, history, feed, kept builds
FIELD_NAMES = ("legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total")
FIELDS7 = FIELD_NAMES + ("executives",)  # stage 3: executives is the seventh field
ALL_FIELDS = FIELDS7 + ("investors",)  # stage 4: investors is the eighth
DELETE = object()


class Append:
    """A commit op value that appends items to the list at its path (e.g. the change feed)."""

    def __init__(self, items):
        self.items = list(items)


def empty_fields() -> dict:
    return {n: {"value": None, "status": "unknown", "true_from": None, "learned_at": None,
                "citations": [], "candidates": [], "origins": [], "corroborated": False,
                "corroborated_since": None}
            for n in ALL_FIELDS}


def fresh_state() -> dict:
    return {
        "state_version": STATE_VERSION,
        "users": {},
        "emails": {},
        "tokens": {},
        "dossiers": {},
        "builds": {},
        "idem": {},
        "seq": {"user": 0, "dossier": 0, "build": 0, "feed": 0, "batch": 0},
        "feed": [],
        "batches": {},
    }


class Store:
    def __init__(self, data_dir: str | None = None):
        self.lock = threading.RLock()
        self.state = fresh_state()
        self.clock: datetime | None = None  # None: follows system time until first reset
        self.generation = 0  # bumped by reset/import; stale builds never write
        self._journal = None
        self._path = None
        if data_dir:
            os.makedirs(data_dir, exist_ok=True)
            self._path = os.path.join(data_dir, "journal.jsonl")
            self._replay()
            # Compact: one snapshot record replaces the replayed journal (and drops a torn
            # final line a kill may have left), so later appends start on a clean line and
            # the next start replays one record.
            self._snapshot(self.state, self.clock)

    # ---- clock -------------------------------------------------------------------------
    def now(self) -> datetime:
        with self.lock:
            return self.clock if self.clock is not None else clk.system_now()

    def set_clock(self, dt: datetime) -> None:
        with self.lock:
            self._write({"clock": clk.fmt(dt)})
            self.clock = dt

    # ---- mutations ---------------------------------------------------------------------
    def commit(self, ops: list) -> None:
        """Apply [(path_tuple, value)] atomically; value DELETE removes the key."""
        with self.lock:
            rec = []
            for p, v in ops:
                if v is DELETE:
                    rec.append([list(p), None, True])
                elif isinstance(v, Append):
                    rec.append([list(p), v.items, "append"])
                else:
                    rec.append([list(p), v, False])
            self._write({"ops": rec})
            for p, v, flag in rec:
                self._apply(p, copy.deepcopy(v), flag)

    def replace(self, state: dict, clock: datetime | None, keep_clock: bool = False) -> None:
        """Reset/import: replace all state atomically, bump generation, rewrite journal."""
        with self.lock:
            self.generation += 1
            new_clock = self.clock if keep_clock else clock
            self._snapshot(state, new_clock)
            self.state = state
            self.clock = new_clock

    def _snapshot(self, state: dict, clock: datetime | None) -> None:
        """Atomically make the journal one `replace` record: write a temp file, fsync it,
        rename it over the journal, fsync the directory."""
        if not self._path:
            return
        tmp = self._path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"replace": state, "clock": clk.fmt(clock) if clock else None},
                               separators=(",", ":")) + "\n")
            f.flush()
            os.fsync(f.fileno())
        if self._journal:
            self._journal.close()
        os.replace(tmp, self._path)
        dfd = os.open(os.path.dirname(self._path), os.O_RDONLY)
        try:
            os.fsync(dfd)
        finally:
            os.close(dfd)
        self._journal = open(self._path, "a", encoding="utf-8")

    def _apply(self, path, value, flag):
        node = self.state
        for k in path[:-1]:
            node = node.setdefault(k, {})
        if flag == "append":
            node.setdefault(path[-1], []).extend(value)
        elif flag:
            node.pop(path[-1], None)
        else:
            node[path[-1]] = value

    def _write(self, rec: dict) -> None:
        """Append one record and force it to disk before the caller acknowledges anything."""
        if self._journal:
            self._journal.write(json.dumps(rec, separators=(",", ":")) + "\n")
            self._journal.flush()
            os.fsync(self._journal.fileno())

    def _replay(self) -> None:
        if not os.path.exists(self._path):
            return
        with open(self._path, encoding="utf-8") as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    break  # torn final line from a kill mid-write: ignore it
                if "replace" in rec:
                    self.state = rec["replace"]
                    c = rec.get("clock")
                    self.clock = clk.parse_rfc3339(c) if c else None
                elif "clock" in rec:
                    self.clock = clk.parse_rfc3339(rec["clock"])
                elif "ops" in rec:
                    for p, v, is_del in rec["ops"]:
                        self._apply(p, v, is_del)
        self.recover_running_builds()

    def recover_running_builds(self) -> None:
        """Stage 4 Restarts: a build running at the stop ends `failed` (fields unchanged) as
        the service starts, charged every unit of its durable ledger, including calls that
        were in flight; its dossier and batch never stay building."""
        from .builds import ledger_spent
        for d in self.state.get("dossiers", {}).values():
            bid = d.get("building")
            if not bid:
                continue
            d["building"] = None
            b = self.state["builds"].get(bid)
            if b and b.get("status") == "running":
                spent = ledger_spent(b)
                b.update({"status": "failed", "ok": False, "spent_units": spent, "spent_final": spent,
                          "engine_error": "interrupted by a restart", "fields": None})
                d["spent_units"] = d.get("spent_units", 0) + spent
                d["outcome"] = "failed"

    # ---- ids ---------------------------------------------------------------------------
    def next_id(self, kind: str, prefix: str, taken) -> tuple[str, int]:
        """Return (id, new counter); caller commits ("seq", kind) = counter."""
        n = self.state["seq"].get(kind, 0)
        while True:
            n += 1
            cand = f"{prefix}{n}"
            if cand not in taken:
                return cand, n

    # ---- views -------------------------------------------------------------------------
    @staticmethod
    def dossier_state(d: dict) -> str:
        if d.get("building"):
            return "building"
        return d.get("outcome") or "failed"

    def export_state(self) -> dict:
        """A snapshot of completed work only: running builds are left out and their
        dossiers appear as they were before that build."""
        with self.lock:
            st = copy.deepcopy(self.state)
        for d in st["dossiers"].values():
            if d.get("building"):
                bid = d["building"]
                d["building"] = None
                st["builds"].pop(bid, None)
                if bid in d.get("builds", []):
                    d["builds"] = [b for b in d["builds"] if b != bid]
            if not d.get("outcome"):
                d["outcome"] = "failed"
        return st


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def _valid_field_v1(name: str, f) -> bool:
    """A stage-1 field exactly as the stage-1 GET /dossiers/{domain} serves it (R1.43)."""
    if not isinstance(f, dict) or f.get("status") not in ("known", "unknown"):
        return False
    value, cits = f.get("value"), f.get("citations")
    if not isinstance(cits, list):
        return False
    if f["status"] == "unknown":
        return value is None and cits == []
    if value is None or not cits:
        return False
    if name in ("founded_year", "funding_total"):
        if not _is_int(value):
            return False
    elif not isinstance(value, str):
        return False
    for c in cits:
        if not isinstance(c, dict):
            return False
        if not all(isinstance(c.get(k), str) for k in ("url", "excerpt", "provider")):
            return False
    return True


def _valid_value(name: str, value) -> bool:
    if name in ("founded_year", "funding_total"):
        return _is_int(value)
    return isinstance(value, str)


def _valid_citation(c) -> bool:
    return isinstance(c, dict) and all(isinstance(c.get(k), str) for k in ("url", "excerpt", "provider"))


KINDS = ("own", "filing", "news", "aggregator")


def _valid_candidate(name: str, c) -> bool:
    if not _valid_citation(c) or not _valid_value(name, c.get("value")):
        return False
    if c.get("kind") is not None and c.get("kind") not in KINDS:
        return False
    for k in ("published_at", "retrieved_at"):
        v = c.get(k)
        if v is not None and (not isinstance(v, str) or clk.parse_rfc3339(v) is None):
            return False
    return isinstance(c.get("selected"), bool)


def _valid_field_v2(name: str, f) -> bool:
    """A stage-2 field as GET /dossiers/{domain} serves it: candidates ranked, the first
    selected, value/status/citations consistent with them."""
    if not isinstance(f, dict) or f.get("status") not in ("known", "contested", "unknown"):
        return False
    cands, cits = f.get("candidates"), f.get("citations")
    if not isinstance(cands, list) or not isinstance(cits, list):
        return False
    if not cands:
        return f["status"] == "unknown" and f.get("value") is None and cits == []
    if f["status"] == "unknown" or f.get("value") is None or not cits:
        return False
    if not all(_valid_candidate(name, c) for c in cands) or not all(_valid_citation(c) for c in cits):
        return False
    return [c["selected"] for c in cands] == [True] + [False] * (len(cands) - 1)


def migrate_v1(st: dict) -> dict:
    """Stage-1 state -> stage-2 state ("Existing clients after an upgrade").

    Each dossier's fields are rebuilt from the raw pages its last ready stage-1 build stored:
    one candidate per value and supporting page, retrieved_at = the dossier's researched_at,
    then value/status/citations by the selection rule. Everything else is kept as it is."""
    import copy as _copy
    from . import selection
    from .research import migrate as rmigrate
    st = _copy.deepcopy(st)
    for dom, d in st["dossiers"].items():
        pages = None
        for bid in reversed(d.get("builds") or []):
            b = st["builds"].get(bid)
            if isinstance(b, dict) and b.get("status") == "ready":
                pages = b.get("pages") or []
                break
        if pages is None:
            d["fields"] = empty_fields()
            continue
        try:
            cands = rmigrate.derive_candidates(dom, pages)
        except Exception:  # noqa: BLE001 - a page the deriver cannot read gives no candidate
            cands = {}
        fields = {}
        for n in FIELD_NAMES:
            fc = [c for c in (cands.get(n) or []) if isinstance(c, dict)]
            fields[n] = selection.select_field(fc, retrieved_at=d.get("researched_at"))
        d["stage1_fields"] = d.get("fields")  # kept for provenance
        d["fields"] = fields
    st["state_version"] = 2
    st.setdefault("migrations", []).append({"from_state_version": 1, "to_state_version": 2})
    return st


def _valid_day_or_none(v) -> bool:
    from .builds import valid_day
    return v is None or valid_day(v) is not None


def _valid_ts_or_none(v) -> bool:
    return v is None or (isinstance(v, str) and clk.parse_rfc3339(v) is not None)


def _valid_field_v3(name: str, f) -> bool:
    """A stage-3 field as served: the stage-2 shape plus true_from/learned_at; executives
    is ranked per title with one selected candidate per title and members as its value."""
    if not isinstance(f, dict) or not _valid_day_or_none(f.get("true_from")) \
            or not _valid_ts_or_none(f.get("learned_at")):
        return False
    cands = f.get("candidates")
    if not isinstance(cands, list) or not all(
            isinstance(c, dict) and _valid_day_or_none(c.get("true_from")) and _valid_ts_or_none(c.get("learned_at"))
            for c in cands):
        return False
    if name != "executives":
        return _valid_field_v2(name, f)
    if f.get("status") not in ("known", "contested", "unknown") or not isinstance(f.get("citations"), list):
        return False
    if not cands:
        return f["status"] == "unknown" and f.get("value") is None and f["citations"] == []
    titles = [c.get("title") for c in cands]
    if any(t not in ("cfo", "coo", "cto") for t in titles):
        return False
    members = f.get("value")
    if not isinstance(members, list) or not members:
        return False
    for c in cands:
        if not _valid_citation(c) or not isinstance(c.get("value"), str) or not isinstance(c.get("selected"), bool):
            return False
    sel_titles = [c["title"] for c in cands if c["selected"]]
    return sel_titles == [m.get("title") for m in members if isinstance(m, dict)] and \
        all(isinstance(m, dict) and isinstance(m.get("name"), str) for m in members)


def _valid_field_v4(name: str, f) -> bool:
    """A stage-4 field: the stage-3 shape plus origins / corroborated / corroborated_since;
    investors is a member field (value = sorted member names, never contested)."""
    if not isinstance(f, dict):
        return False
    origins = f.get("origins")
    if not isinstance(origins, list) or not all(isinstance(o, str) for o in origins) \
            or not isinstance(f.get("corroborated"), bool) or not _valid_ts_or_none(f.get("corroborated_since")):
        return False
    cands = f.get("candidates")
    if not isinstance(cands, list) or not all(isinstance(c, dict) and isinstance(c.get("origin", ""), str)
                                              for c in cands):
        return False
    if name != "investors":
        return _valid_field_v3(name, f)
    if f.get("status") not in ("known", "unknown") or not isinstance(f.get("citations"), list):
        return False
    v = f.get("value")
    if v is None:
        return f["status"] == "unknown"
    return f["status"] == "known" and isinstance(v, list) and v and all(isinstance(x, str) for x in v) \
        and all(_valid_citation(c) and isinstance(c.get("selected"), bool) for c in cands)


def prepare_import(st):
    """The state to install for an imported `state` object, or None when it is invalid.
    Stage-1 (state_version 1) and stage-2 (2) states are validated as their service served
    them, then migrated (spec stage 3 "Upgrades"); stage-3 states are validated as served."""
    from .migrate_import import migrate, migrate_v4
    if not isinstance(st, dict):
        return None
    v = st.get("state_version")
    if isinstance(v, bool):
        return None
    if v in (1, 2, 3):
        if not validate_state(st, v):
            return None
        try:
            if v in (1, 2):
                st = migrate(st, v)
            st = migrate_v4(st)
        except Exception:  # noqa: BLE001 - a state the migration cannot read is invalid
            import logging
            logging.getLogger("dossier.store").exception("import migration failed")
            return None
    return st if validate_state(st, STATE_VERSION) else None


def validate_state(st, version: int = STATE_VERSION) -> bool:
    """Check an imported `state` object against everything the service later serves from it."""
    from . import auth
    from .app import normalise_domain
    from .errors import ApiError
    if not isinstance(st, dict) or st.get("state_version") != version:
        return False
    valid_field = {1: _valid_field_v1, 2: _valid_field_v2, 3: _valid_field_v3}.get(version, _valid_field_v4)
    names = {1: FIELD_NAMES, 2: FIELD_NAMES, 3: FIELDS7}.get(version, ALL_FIELDS)
    for k in ("users", "emails", "tokens", "dossiers", "builds", "idem", "seq"):
        if not isinstance(st.get(k), dict):
            return False
    for uid, u in st["users"].items():
        if not isinstance(u, dict) or u.get("id") != uid or not uid or len(uid) > 64:
            return False
        if not isinstance(u.get("email"), str) or not isinstance(u.get("display_name"), str):
            return False
        if not auth.valid_hash(u.get("password_hash")):
            return False
        if st["emails"].get(auth.email_key(u["email"])) != uid:
            return False
    for ek, uid in st["emails"].items():
        if uid not in st["users"] or auth.email_key(st["users"][uid]["email"]) != ek:
            return False
    for t in st["tokens"].values():
        if not isinstance(t, dict) or t.get("user_id") not in st["users"]:
            return False
    ids = set()
    for dom, d in st["dossiers"].items():
        if not isinstance(d, dict) or d.get("domain") != dom:
            return False
        try:
            if normalise_domain(dom) != dom:
                return False
        except ApiError:
            return False
        did = d.get("dossier_id")
        if not isinstance(did, str) or not did or len(did) > 64 or did in ids:
            return False
        ids.add(did)
        if d.get("outcome") not in ("ready", "failed", None):
            return False
        f = d.get("fields")
        if not isinstance(f, dict) or not all(valid_field(n, f.get(n)) for n in names):
            return False
        if not _is_int(d.get("spent_units")) or d["spent_units"] < 0:
            return False
        ra = d.get("researched_at")
        if ra is not None and (not isinstance(ra, str) or clk.parse_rfc3339(ra) is None):
            return False
        if d.get("building"):
            return False
        b = d.get("builds", [])
        if not isinstance(b, list) or not all(isinstance(x, str) for x in b):
            return False
    if not all(isinstance(b, dict) for b in st["builds"].values()):
        return False
    for r in st["idem"].values():
        if not isinstance(r, dict) or not _is_int(r.get("status")) or not 200 <= r["status"] < 300:
            return False
        if not isinstance(r.get("response"), dict) or r.get("user_id") not in st["users"]:
            return False
        if not all(isinstance(r.get(k), str) for k in ("key", "method", "path", "body")):
            return False
    for k in ("user", "dossier", "build", "feed"):
        v = st["seq"].get(k, 0)
        if not _is_int(v) or v < 0:
            return False
    if version >= 3:
        feed = st.get("feed")
        if not isinstance(feed, list):
            return False
        last = 0
        for e in feed:
            if not isinstance(e, dict) or not _is_int(e.get("seq")) or e["seq"] <= last:
                return False
            last = e["seq"]
        if last > st["seq"].get("feed", 0):
            return False
    if version >= 4:
        bt = st.get("batches")
        if not isinstance(bt, dict):
            return False
        for b in bt.values():
            if not isinstance(b, dict) or b.get("user_id") not in st["users"] \
                    or not isinstance(b.get("domains"), list) or not _is_int(b.get("budget_units")) \
                    or not isinstance(b.get("builds"), dict):
                return False
        for d in st["dossiers"].values():
            h = d.get("history")
            if not isinstance(h, dict) or not all(isinstance(h.get(n, []), list) for n in names):
                return False
    return True

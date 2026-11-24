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

STATE_VERSION = 1
FIELD_NAMES = ("legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total")
DELETE = object()


def empty_fields() -> dict:
    return {n: {"value": None, "status": "unknown", "citations": []} for n in FIELD_NAMES}


def fresh_state() -> dict:
    return {
        "state_version": STATE_VERSION,
        "users": {},
        "emails": {},
        "tokens": {},
        "dossiers": {},
        "builds": {},
        "idem": {},
        "seq": {"user": 0, "dossier": 0, "build": 0},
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
            self._journal = open(self._path, "a", encoding="utf-8")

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
            rec = [[list(p), None if v is DELETE else v, v is DELETE] for p, v in ops]
            self._write({"ops": rec})
            for p, v, is_del in rec:
                self._apply(p, copy.deepcopy(v), is_del)

    def replace(self, state: dict, clock: datetime | None, keep_clock: bool = False) -> None:
        """Reset/import: replace all state atomically, bump generation, rewrite journal."""
        with self.lock:
            self.generation += 1
            new_clock = self.clock if keep_clock else clock
            if self._path:
                tmp = self._path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(json.dumps({"replace": state,
                                        "clock": clk.fmt(new_clock) if new_clock else None}) + "\n")
                    f.flush()
                    os.fsync(f.fileno())
                if self._journal:
                    self._journal.close()
                os.replace(tmp, self._path)
                self._journal = open(self._path, "a", encoding="utf-8")
            self.state = state
            self.clock = new_clock

    def _apply(self, path, value, is_del):
        node = self.state
        for k in path[:-1]:
            node = node.setdefault(k, {})
        if is_del:
            node.pop(path[-1], None)
        else:
            node[path[-1]] = value

    def _write(self, rec: dict) -> None:
        if self._journal:
            self._journal.write(json.dumps(rec, separators=(",", ":")) + "\n")
            self._journal.flush()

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
        # Builds that were running when the process died never finish: roll them back.
        for d in self.state.get("dossiers", {}).values():
            bid = d.get("building")
            if bid:
                d["building"] = None
                b = self.state["builds"].get(bid)
                if b and b.get("status") == "running":
                    b["status"] = "abandoned"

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


def validate_state(st) -> bool:
    """Structural check of an imported `state` object."""
    from . import auth
    if not isinstance(st, dict) or st.get("state_version") != STATE_VERSION:
        return False
    for k in ("users", "emails", "tokens", "dossiers", "builds", "idem", "seq"):
        if not isinstance(st.get(k), dict):
            return False
    for uid, u in st["users"].items():
        if not isinstance(u, dict) or u.get("id") != uid:
            return False
        if not isinstance(u.get("email"), str) or not isinstance(u.get("display_name"), str):
            return False
        if not auth.valid_hash(u.get("password_hash")):
            return False
    for ek, uid in st["emails"].items():
        if uid not in st["users"]:
            return False
    for t in st["tokens"].values():
        if not isinstance(t, dict) or t.get("user_id") not in st["users"]:
            return False
    for dom, d in st["dossiers"].items():
        if not isinstance(d, dict) or d.get("domain") != dom:
            return False
        if not isinstance(d.get("dossier_id"), str):
            return False
        if d.get("outcome") not in ("ready", "failed", None):
            return False
        f = d.get("fields")
        if not isinstance(f, dict) or any(not isinstance(f.get(n), dict) for n in FIELD_NAMES):
            return False
        if not isinstance(d.get("spent_units"), int) or isinstance(d.get("spent_units"), bool):
            return False
        ra = d.get("researched_at")
        if ra is not None and clk.parse_rfc3339(ra) is None:
            return False
        if d.get("building"):
            return False
        if not isinstance(d.get("builds", []), list):
            return False
    for r in st["idem"].values():
        if not isinstance(r, dict) or not isinstance(r.get("status"), int):
            return False
        if "response" not in r or r.get("user_id") not in st["users"]:
            return False
    for k in ("user", "dossier", "build"):
        if not isinstance(st["seq"].get(k, 0), int):
            return False
    return True

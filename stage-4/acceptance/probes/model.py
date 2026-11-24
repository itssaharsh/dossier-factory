"""Executable model of the stage-1 API state seen through create/refresh/get/list.

Each method takes the request and the service's response and returns (ok, why). The model
learns dossier ids from the first 202 and then predicts everything that follows: which
requests are replays (200 + stored body), which are key reuse (409), which create a dossier
(202) or find an existing one (200), 404/422 cases, and list content/order/paging.
Idempotency keys are scoped per (user, method, path) (RUL-7).
"""
from __future__ import annotations

import re
import urllib.parse

LABEL = re.compile(r"^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$")


def normalise(d: str):
    s = d.strip().lower()
    if s.endswith("."):
        s = s[:-1]
    if s.startswith("www."):
        s = s[4:]
    labels = s.split(".")
    if len(s) > 253 or len(labels) < 2 or not all(LABEL.match(x) for x in labels):
        return None
    return s


class Model:
    def __init__(self):
        self.ids = {}          # normalised domain -> dossier_id
        self.store = {}        # (user, method, path, key) -> (canonical body, body json)

    def domains(self):
        return sorted(self.ids)

    def _replay(self, user, path, key, canon, r):
        st = self.store.get((user, "POST", path, key))
        if st is None:
            return None
        if st[0] == canon:
            return (r.status == 200 and r.json == st[1], f"replay: want 200 {st[1]}, got {r!r}")
        return (r.status == 409 and _code(r) == "idempotency_key_reuse", f"want 409 reuse, got {r!r}")

    def create(self, user, key, dom, r):
        canon = repr({"domain": dom})
        rep = self._replay(user, "/dossiers", key, canon, r)
        if rep is not None:
            return rep
        n = normalise(dom)
        if n is None:
            return (r.status == 422 and _code(r) == "validation_failed", f"want 422, got {r!r}")
        if n in self.ids:
            ok = (r.status == 200 and isinstance(r.json, dict) and r.json.get("dossier_id") == self.ids[n]
                  and r.json.get("domain") == n and r.json.get("state") in ("building", "ready", "failed")
                  and set(r.json) == {"dossier_id", "domain", "state"})
            if ok:
                self.store[(user, "POST", "/dossiers", key)] = (canon, r.json)
            return ok, f"want 200 existing {self.ids[n]}, got {r!r}"
        ok = (r.status == 202 and isinstance(r.json, dict) and r.json.get("domain") == n
              and r.json.get("state") == "building" and isinstance(r.json.get("dossier_id"), str)
              and r.json["dossier_id"] not in self.ids.values())
        if ok:
            self.ids[n] = r.json["dossier_id"]
            self.store[(user, "POST", "/dossiers", key)] = (canon, r.json)
        return ok, f"want 202 new dossier for {n}, got {r!r}"

    def refresh(self, user, key, dom, r):
        path = f"/dossiers/{urllib.parse.quote(dom, safe='')}/refresh"
        rep = self._replay(user, path, key, "", r)
        if rep is not None:
            return rep
        n = normalise(dom)
        if n is None:
            return (r.status == 422 and _code(r) == "validation_failed", f"want 422, got {r!r}")
        if n not in self.ids:
            return (r.status == 404 and _code(r) == "not_found", f"want 404, got {r!r}")
        want = {"dossier_id": self.ids[n], "domain": n, "state": "building"}
        ok = r.status == 202 and r.json == want
        if ok:
            self.store[(user, "POST", path, key)] = ("", r.json)
        return ok, f"want 202 {want}, got {r!r}"

    def get(self, dom, r):
        n = normalise(dom)
        if n is None:
            return (r.status == 422 and _code(r) == "validation_failed", f"want 422, got {r!r}")
        if n not in self.ids:
            return (r.status == 404 and _code(r) == "not_found", f"want 404, got {r!r}")
        return (r.status == 200 and r.json.get("dossier_id") == self.ids[n] and r.json.get("domain") == n
                and r.json.get("state") in ("building", "ready", "failed"), f"want 200 {self.ids[n]}, got {r!r}")

    def list(self, qq, lim, off, r):
        if r.status != 200 or not isinstance(r.json, dict):
            return False, f"want 200, got {r!r}"
        got = r.json.get("dossiers") or []
        legal = {x.get("domain"): (x.get("legal_name") or "") for x in got}
        allx = [d for d in sorted(self.ids)
                if not qq or qq.lower() in d or qq.lower() in legal.get(d, "").lower()]
        lim = lim or 50
        off = off or 0
        want = allx[off:off + lim]
        more = len(allx) > off + lim
        ok = [x.get("domain") for x in got] == want and r.json.get("has_more") is more and all(
            x.get("dossier_id") == self.ids.get(x.get("domain")) for x in got)
        return ok, f"want {want} has_more={more}, got {[x.get('domain') for x in got]} {r.json.get('has_more')}"


def _code(r):
    try:
        return r.json["error"]["code"]
    except Exception:  # noqa: BLE001
        return None

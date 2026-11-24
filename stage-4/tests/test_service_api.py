"""Unit tests for the service shell (S1-1). The research engine is replaced by a fake."""
from __future__ import annotations

import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import app as appmod  # noqa: E402
from dossier import research  # noqa: E402
from dossier import auth  # noqa: E402

FIX = {"now": "2026-03-01T09:00:00+00:00",
       "users": [{"id": "u_ada", "email": "ada@example.com", "password": "correct horse",
                  "display_name": "Ada"},
                 {"id": "u_bob", "email": "bob@example.com", "password": "correct horse",
                  "display_name": "Bob"}]}


class FakeEngine:
    def __init__(self):
        self.calls = []
        self.gate = threading.Event()
        self.gate.set()
        self.ok = True
        self.spent = 7
        self.extra = []
        self.lock = threading.Lock()

    def candidates(self, domain):
        url = f"https://{domain}/"
        return [("legal_name", domain.split(".")[0].title() + " Inc.", url, "own", None),
                ("founded_year", 2014, url, "own", None)] + list(self.extra)

    def __call__(self, domain, *, budget=80, deadline_s=280.0, cancelled=lambda: False):
        with self.lock:
            self.calls.append(domain)
        self.gate.wait(10)
        fields = {n: {"value": None, "citations": [], "candidates": []} for n in
                  ("legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total")}
        if self.ok:
            for name, value, url, kind, pub in self.candidates(domain):
                fields[name]["candidates"].append(
                    {"value": value, "url": url, "excerpt": f"{name} is {value}.", "provider": "nimble",
                     "kind": kind, "published_at": pub})
        return research.BuildResult(ok=self.ok, spent_units=self.spent, fields=fields,
                                    calls=[{"provider": "nimble", "raw": "{\"r\":1}"}],
                                    pages=[{"url": f"https://{domain}/", "provider": "nimble",
                                            "title": "t", "text": "body"}])


class Base(unittest.TestCase):
    data_dir = None

    def setUp(self):
        self.engine = FakeEngine()
        self._orig = research.run_build
        research.run_build = self.engine
        self.srv = appmod.make_server("127.0.0.1", 0, self.data_dir)
        self.port = self.srv.server_address[1]
        self.th = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.th.start()
        self.assertEqual(self.req("POST", "/_test/reset", FIX)[0], 204)

    def tearDown(self):
        self.engine.gate.set()
        self.srv.shutdown()
        self.srv.server_close()
        research.run_build = self._orig

    def req(self, method, path, body=None, token=None, key=None, raw=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = dict(headers or {})
        if token:
            h["Authorization"] = f"Bearer {token}"
        if key is not None:
            h["Idempotency-Key"] = key
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        if data is not None:
            h["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        txt = r.read()
        c.close()
        return r.status, (json.loads(txt) if txt else None)

    def login(self, email="ada@example.com"):
        s, b = self.req("POST", "/auth/login", {"email": email, "password": "correct horse"})
        self.assertEqual(s, 200, b)
        return b["token"]

    def wait_state(self, tok, domain, want, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            s, b = self.req("GET", f"/dossiers/{domain}", token=tok)
            if s == 200 and b["state"] == want:
                return b
            time.sleep(0.02)
        self.fail(f"{domain} never reached {want}")


class TestControl(Base):
    def test_health(self):
        self.assertEqual(self.req("GET", "/health"), (200, {"status": "ok"}))

    def test_reset_validation(self):
        self.assertEqual(self.req("POST", "/_test/reset", raw=b"{nope")[1]["error"]["code"], "malformed_request")
        self.assertEqual(self.req("POST", "/_test/reset", {"users": []})[0], 422)
        dup = {"now": "2026-03-01T09:00:00+00:00", "users": [
            {"id": "a", "email": "x@e.com", "password": "p", "display_name": "A"},
            {"id": "b", "email": "x@e.com", "password": "p", "display_name": "B"}]}
        self.assertEqual(self.req("POST", "/_test/reset", dup)[1]["error"]["code"], "validation_failed")
        self.login()  # unchanged

    def test_clock(self):
        self.assertEqual(self.req("POST", "/_test/clock", {"now": "2026-03-01T09:30:00+00:00"})[0], 204)
        s, b = self.req("POST", "/_test/clock", {"now": "2026-03-01T09:10:00+00:00"})
        self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"))
        self.assertEqual(self.req("POST", "/_test/clock", {"now": "2026-03-01T09:30:00"})[0], 422)
        self.assertEqual(self.req("POST", "/_test/clock", {"now": 5})[0], 400)
        self.assertEqual(self.req("POST", "/_test/clock", {})[0], 422)
        self.assertEqual(self.req("POST", "/_test/clock", {"now": "2026-03-01T11:30:00+02:00"})[0], 204)

    def test_unknown_route(self):
        s, b = self.req("GET", "/nope")
        self.assertEqual((s, b["error"]["code"]), (404, "not_found"))


class TestAuth(Base):
    def test_seeded_login_and_ids(self):
        s, b = self.req("POST", "/auth/login", {"email": "ada@example.com", "password": "correct horse"})
        self.assertEqual((s, b["user_id"], b["display_name"]), (200, "u_ada", "Ada"))
        self.assertEqual(self.req("POST", "/auth/login", {"email": "ada@example.com", "password": "wrong pass"})[0], 401)
        self.assertEqual(self.req("POST", "/auth/login", {"email": "no@example.com", "password": "correct horse"})[0], 401)

    def test_signup(self):
        s, b = self.req("POST", "/auth/signup", {"email": "c@example.com", "password": "12345678", "display_name": "C"})
        self.assertEqual(s, 201)
        self.assertTrue(b["token"] and b["user_id"])
        self.assertEqual(self.req("POST", "/auth/signup", {"email": "c@example.com", "password": "12345678", "display_name": "C"})[1]["error"]["code"], "email_taken")
        for bad in ({"email": "d@example.com", "password": "1234567", "display_name": "D"},
                    {"email": "nodomain", "password": "12345678", "display_name": "D"},
                    {"email": "d@example.com", "password": "12345678", "display_name": ""},
                    {"email": "d@example.com", "password": "12345678", "display_name": "x" * 101},
                    {"email": "d@example.com", "password": "12345678"}):
            self.assertEqual(self.req("POST", "/auth/signup", bad)[0], 422, bad)
        self.assertEqual(self.req("POST", "/auth/signup", {"email": 5, "password": "12345678", "display_name": "D"})[0], 400)
        # two tokens, both valid
        t1, t2 = self.login(), self.login()
        self.assertNotEqual(t1, t2)
        for t in (t1, t2, b["token"]):
            self.assertEqual(self.req("GET", "/dossiers", token=t)[0], 200)

    def test_rul6_boundaries(self):
        ok = {"email": "e@x", "password": "\u00e9" * 8, "display_name": "y" * 100}
        self.assertEqual(self.req("POST", "/auth/signup", ok)[0], 201)
        self.assertEqual(self.req("POST", "/auth/signup", {**ok, "email": "E@x"})[0], 201)  # exact compare
        self.assertEqual(self.req("POST", "/auth/signup", {**ok, "email": "a@b@c"})[0], 422)
        self.assertEqual(self.req("POST", "/auth/signup", {**ok, "email": "a b@c"})[0], 422)
        self.assertEqual(self.req("POST", "/auth/signup", {**ok, "email": "@c"})[0], 422)

    def test_password_not_plaintext(self):
        s, b = self.req("GET", "/_test/export")
        self.assertNotIn("correct horse", json.dumps(b))

    def test_401_before_missing_key(self):
        s, b = self.req("POST", "/dossiers", {"domain": "acme.test"})
        self.assertEqual((s, b["error"]["code"]), (401, "unauthenticated"))
        s, b = self.req("POST", "/dossiers", {"domain": "acme.test"}, token="bogus")
        self.assertEqual(s, 401)
        s, b = self.req("GET", "/dossiers", headers={"Authorization": "Basic abc"})
        self.assertEqual(s, 401)


class TestDossiers(Base):
    def test_create_get_ready(self):
        t = self.login()
        s, b = self.req("POST", "/dossiers", {"domain": " WWW.Acme-Robotics.TEST. "}, token=t, key="k1")
        self.assertEqual(s, 202)
        self.assertEqual(b["domain"], "acme-robotics.test")
        self.assertEqual(b["state"], "building")
        d = self.wait_state(t, "Acme-Robotics.TEST.", "ready")
        self.assertEqual(d["dossier_id"], b["dossier_id"])
        self.assertEqual(d["researched_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(d["spent_units"], 7)
        self.assertEqual(list(d["fields"]), ["legal_name", "hq_city", "ceo", "founded_year",
                                             "headcount_range", "funding_total", "executives", "investors"])
        self.assertEqual(d["fields"]["founded_year"]["status"], "known")
        self.assertEqual(d["fields"]["ceo"], {"value": None, "status": "unknown", "true_from": None,
                                              "learned_at": None, "citations": [], "candidates": [],
                                              "origins": [], "corroborated": False, "corroborated_since": None})
        # existing domain: 200, no build
        s, b2 = self.req("POST", "/dossiers", {"domain": "acme-robotics.test"}, token=t, key="k2")
        self.assertEqual((s, b2), (200, {"dossier_id": b["dossier_id"], "domain": "acme-robotics.test", "state": "ready"}))
        self.assertEqual(len(self.engine.calls), 1)

    def test_building_view_before_first_ready(self):
        t = self.login()
        self.engine.gate.clear()
        self.req("POST", "/dossiers", {"domain": "slow.test"}, token=t, key="k")
        s, d = self.req("GET", "/dossiers/slow.test", token=t)
        self.assertEqual(d["state"], "building")
        self.assertIsNone(d["researched_at"])
        self.assertTrue(all(f["status"] == "unknown" for f in d["fields"].values()))
        self.engine.gate.set()
        self.wait_state(t, "slow.test", "ready")

    def test_validation(self):
        t = self.login()
        for body, code in (({}, 422), ({"domain": 5}, 400), ({"domain": "https://acme.test/x"}, 422),
                           ({"domain": "acme"}, 422), ({"domain": "-a.test"}, 422),
                           ({"domain": "a" * 64 + ".test"}, 422)):
            self.assertEqual(self.req("POST", "/dossiers", body, token=t, key=f"v{body}")[0], code, body)
        self.assertEqual(self.req("POST", "/dossiers", raw=b"[1]", token=t, key="z")[0], 400)
        s, b = self.req("POST", "/dossiers", {"domain": "a.test"}, token=t)
        self.assertEqual(b["error"]["code"], "missing_idempotency_key")
        s, b = self.req("POST", "/dossiers", {"domain": "a.test"}, token=t, key="")
        self.assertEqual(b["error"]["code"], "missing_idempotency_key")
        self.assertEqual(self.req("POST", "/dossiers", {"domain": "a.test"}, token=t, key="k" * 256)[0], 422)
        self.assertEqual(self.req("GET", "/dossiers/not_valid", token=t)[0], 422)
        self.assertEqual(self.req("GET", "/dossiers/none.test", token=t)[0], 404)

    def test_failed_build_keeps_fields(self):
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "f.test"}, token=t, key="a")
        d1 = self.wait_state(t, "f.test", "ready")
        self.engine.ok = False
        self.engine.spent = 0
        self.assertEqual(self.req("POST", "/dossiers/f.test/refresh", token=t, key="r")[0], 202)
        d2 = self.wait_state(t, "f.test", "failed")
        self.assertEqual(d2["fields"], d1["fields"])
        self.assertEqual(d2["researched_at"], d1["researched_at"])

    def test_refresh(self):
        t = self.login()
        s, b = self.req("POST", "/dossiers/none.test/refresh", token=t, key="x")
        self.assertEqual((s, b["error"]["code"]), (404, "not_found"))
        self.req("POST", "/dossiers", {"domain": "r.test"}, token=t, key="a")
        self.wait_state(t, "r.test", "ready")
        self.engine.gate.clear()
        self.req("POST", "/_test/clock", {"now": "2026-03-02T09:00:00+00:00"})
        s, b = self.req("POST", "/dossiers/WWW.R.test/refresh", token=t, key="r1", body={"x": 1})
        self.assertEqual((s, b["state"], b["domain"]), (202, "building", "r.test"))
        s, b2 = self.req("POST", "/dossiers/r.test/refresh", token=t, key="r2")
        self.assertEqual((s, b2), (202, b))
        s, d = self.req("GET", "/dossiers/r.test", token=t)
        self.assertEqual(d["state"], "building")
        self.assertEqual(d["fields"]["founded_year"]["value"], 2014)  # last ready fields
        self.engine.gate.set()
        d = self.wait_state(t, "r.test", "ready")
        self.assertEqual(len(self.engine.calls), 2)
        self.assertEqual(d["spent_units"], 14)
        self.assertEqual(d["researched_at"], "2026-03-02T09:00:00+00:00")
        # replay of refresh: 200, same body, no build, body ignored
        s, b3 = self.req("POST", "/dossiers/WWW.R.test/refresh", token=t, key="r1", body={"y": 2})
        self.assertEqual((s, b3), (200, b))
        self.assertEqual(len(self.engine.calls), 2)

    def test_list(self):
        t = self.login()
        for i, dom in enumerate(["c.test", "a.test", "b.test"]):
            self.req("POST", "/dossiers", {"domain": dom}, token=t, key=f"k{i}")
        for dom in ("a.test", "b.test", "c.test"):
            self.wait_state(t, dom, "ready")
        s, b = self.req("GET", "/dossiers", token=t)
        self.assertEqual([d["domain"] for d in b["dossiers"]], ["a.test", "b.test", "c.test"])
        self.assertEqual(b["dossiers"][0]["legal_name"], "A Inc.")
        self.assertFalse(b["has_more"])
        s, b = self.req("GET", "/dossiers?limit=2&offset=0&zzz=1", token=t)
        self.assertEqual((len(b["dossiers"]), b["has_more"]), (2, True))
        s, b = self.req("GET", "/dossiers?limit=2&offset=2", token=t)
        self.assertEqual((len(b["dossiers"]), b["has_more"]), (1, False))
        s, b = self.req("GET", "/dossiers?q=B%20INC", token=t)
        self.assertEqual([d["domain"] for d in b["dossiers"]], ["b.test"])
        s, b = self.req("GET", "/dossiers?q=", token=t)
        self.assertEqual(len(b["dossiers"]), 3)
        for bad in ("limit=0", "limit=201", "limit=1e1", "limit=4.0", "limit=+4", "offset=-1",
                    "limit=", "offset=x"):
            self.assertEqual(self.req("GET", f"/dossiers?{bad}", token=t)[0], 422, bad)


class TestIdempotency(Base):
    def test_replay_and_reuse(self):
        t = self.login()
        s, b = self.req("POST", "/dossiers", {"domain": "i.test", "extra": 1}, token=t, key="k")
        self.assertEqual(s, 202)
        self.wait_state(t, "i.test", "ready")
        s, b2 = self.req("POST", "/dossiers", {"domain": "i.test", "other": [1]}, token=t, key="k")
        self.assertEqual((s, b2), (200, b))  # original body, state still "building"
        s, e = self.req("POST", "/dossiers", {"domain": "I.test"}, token=t, key="k")
        self.assertEqual((s, e["error"]["code"]), (409, "idempotency_key_reuse"))
        s, e = self.req("POST", "/dossiers", {"domain": 7}, token=t, key="k")
        self.assertEqual(s, 409)
        s, e = self.req("POST", "/dossiers", {}, token=t, key="k")
        self.assertEqual(s, 409)
        # same key, other path: normal
        s, _ = self.req("POST", "/dossiers/i.test/refresh", token=t, key="k")
        self.assertEqual(s, 202)
        # other user, same key: independent
        tb = self.login("bob@example.com")
        s, b3 = self.req("POST", "/dossiers", {"domain": "i.test"}, token=tb, key="k")
        self.assertEqual(s, 200)

    def test_4xx_key_reusable(self):
        t = self.login()
        self.assertEqual(self.req("POST", "/dossiers", {"domain": "bad"}, token=t, key="q")[0], 422)
        self.assertEqual(self.req("POST", "/dossiers", {"domain": "good.test"}, token=t, key="q")[0], 202)
        self.assertEqual(self.req("POST", "/dossiers/zz.test/refresh", token=t, key="w")[0], 404)
        self.req("POST", "/dossiers", {"domain": "zz.test"}, token=t, key="w2")
        self.assertEqual(self.req("POST", "/dossiers/zz.test/refresh", token=t, key="w")[0], 202)

    def test_concurrent_same_key(self):
        t = self.login()
        self.engine.gate.clear()
        with ThreadPoolExecutor(20) as ex:
            res = list(ex.map(lambda _: self.req("POST", "/dossiers", {"domain": "c.test"}, token=t, key="same"), range(20)))
        codes = sorted(s for s, _ in res)
        self.assertEqual(codes, [200] * 19 + [202])
        self.assertEqual(len({json.dumps(b, sort_keys=True) for _, b in res}), 1)
        self.engine.gate.set()
        self.wait_state(t, "c.test", "ready")
        self.assertEqual(self.engine.calls, ["c.test"])

    def test_concurrent_different_keys_one_build(self):
        t = self.login()
        self.engine.gate.clear()
        with ThreadPoolExecutor(20) as ex:
            res = list(ex.map(lambda i: self.req("POST", "/dossiers", {"domain": "WWW.c.test"}, token=t, key=f"k{i}"), range(20)))
        self.assertEqual(sorted(s for s, _ in res), [200] * 19 + [202])
        self.assertEqual(len({b["dossier_id"] for _, b in res}), 1)
        self.engine.gate.set()
        self.wait_state(t, "c.test", "ready")
        self.assertEqual(len(self.engine.calls), 1)


class TestResetImport(Base):
    def test_reset_during_build(self):
        t = self.login()
        self.engine.gate.clear()
        self.req("POST", "/dossiers", {"domain": "x.test"}, token=t, key="k")
        self.assertEqual(self.req("POST", "/_test/reset", FIX)[0], 204)
        self.engine.gate.set()
        time.sleep(0.3)
        self.assertEqual(self.req("GET", "/dossiers", token=t)[0], 401)
        t = self.login()
        s, b = self.req("GET", "/dossiers", token=t)
        self.assertEqual(b, {"dossiers": [], "has_more": False})
        # key reusable after reset
        self.assertEqual(self.req("POST", "/dossiers", {"domain": "y.test"}, token=t, key="k")[0], 202)

    def test_export_import_roundtrip(self):
        t = self.login()
        s, signed = self.req("POST", "/auth/signup", {"email": "z@example.com", "password": "12345678", "display_name": "Z"})
        s, orig = self.req("POST", "/dossiers", {"domain": "e.test"}, token=t, key="k")
        d1 = self.wait_state(t, "e.test", "ready")
        self.engine.gate.clear()
        self.req("POST", "/_test/clock", {"now": "2026-03-05T09:00:00+00:00"})
        self.req("POST", "/dossiers", {"domain": "inflight.test"}, token=t, key="k2")
        s, exp = self.req("GET", "/_test/export")
        self.assertEqual((s, exp["track"], exp["format_version"]), (200, "dossier", 1))
        self.assertTrue(exp["state"]["builds"])
        self.engine.gate.set()
        self.wait_state(t, "inflight.test", "ready")
        self.req("POST", "/_test/reset", FIX)
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 204)
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 204)  # repeatable
        # clock unchanged by import (reset set it to 09:00 Mar 1)
        self.assertEqual(self.req("POST", "/_test/clock", {"now": "2026-03-01T09:00:00+00:00"})[0], 204)
        # old tokens valid
        s, d2 = self.req("GET", "/dossiers/e.test", token=t)
        self.assertEqual((s, d2), (200, d1))
        s, d3 = self.req("GET", "/dossiers/inflight.test", token=signed["token"])
        self.assertEqual(s, 200)
        self.assertEqual(d3["state"], "failed")
        self.assertTrue(all(f["status"] == "unknown" for f in d3["fields"].values()))
        # replay preserved
        s, rep = self.req("POST", "/dossiers", {"domain": "e.test"}, token=t, key="k")
        self.assertEqual((s, rep), (200, orig))
        # login still works with hashed password
        self.login("z@example.com".replace("z@", "z@")) if False else None
        s, _ = self.req("POST", "/auth/login", {"email": "z@example.com", "password": "12345678"})
        self.assertEqual(s, 200)
        # new dossier ids do not collide
        s, nb = self.req("POST", "/dossiers", {"domain": "new.test"}, token=t, key="k3")
        self.assertNotIn(nb["dossier_id"], {d1["dossier_id"], d3["dossier_id"]})
        self.wait_state(t, "new.test", "ready")
        self.assertEqual(len(self.engine.calls), 3)

    def test_import_invalid(self):
        t = self.login()
        s, exp = self.req("GET", "/_test/export")
        self.assertEqual(self.req("POST", "/_test/import", raw=b"{bad")[0], 400)
        self.assertEqual(self.req("POST", "/_test/import", raw=b"[]")[0], 400)  # RUL-4
        for bad in ({}, {**exp, "track": "x"}, {**exp, "format_version": 2},
                    {**exp, "state": []}, {"track": "dossier", "format_version": 1}):
            self.assertEqual(self.req("POST", "/_test/import", bad)[0], 422)
        self.assertEqual(self.req("GET", "/dossiers", token=t)[0], 200)


class TestHostile(Base):
    """F-S1-3-1 / F-S1-3-2 (builder-two review): no 5xx; import validates served shapes."""

    def raw(self, data: bytes) -> int:
        import socket
        s = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            s.sendall(data)
            return int(s.recv(64).split(b" ")[1])
        finally:
            s.close()

    def test_huge_integers(self):
        t = self.login()
        self.assertEqual(self.req("GET", "/dossiers?limit=" + "9" * 5000, token=t)[0], 422)
        self.assertEqual(self.req("GET", "/dossiers?limit=1" + "0" * 4400, token=t)[0], 422)
        self.assertEqual(self.req("GET", "/dossiers?limit=" + "0" * 5000 + "7", token=t)[0], 200)
        s, b = self.req("GET", "/dossiers?offset=" + "9" * 5000, token=t)
        self.assertEqual((s, b), (200, {"dossiers": [], "has_more": False}))

    def test_bad_framing(self):
        for data in (b"POST /auth/login HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\nZZ\r\nabc\r\n0\r\n\r\n",
                     b"POST /auth/login HTTP/1.1\r\nHost: x\r\nContent-Length: abc\r\n\r\n",
                     b"POST /auth/login HTTP/1.1\r\nHost: x\r\nContent-Length: 1_0\r\n\r\n",
                     b"POST /auth/login HTTP/1.1\r\nHost: x\r\nContent-Length: -1\r\n\r\n"):
            self.assertEqual(self.raw(data), 400, data)

    def _import_with(self, mutate):
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "v.test"}, token=t, key="k")
        self.wait_state(t, "v.test", "ready")
        s, exp = self.req("GET", "/_test/export")
        mutate(exp["state"])
        s, _ = self.req("POST", "/_test/import", exp)
        self.assertEqual(s, 422)
        self.assertEqual(self.req("GET", "/dossiers/v.test", token=t)[0], 200)  # unchanged

    def test_import_rejects_bad_fields(self):
        def bad(field):
            if isinstance(field, dict):
                field = {"candidates": [], **field}
            return lambda st: st["dossiers"]["v.test"]["fields"].__setitem__("ceo", field)
        for f in ({"value": 5, "status": "known", "citations": "oops"},
                  {"value": "x", "status": "known", "citations": []},
                  {"value": "x", "status": "unknown", "citations": []},
                  {"value": None, "status": "maybe", "citations": []},
                  {"value": 5, "status": "known", "citations": [{"url": "u", "excerpt": "e", "provider": "nimble"}]},
                  {"value": "x", "status": "known", "citations": [{"url": "u"}]}):
            self._import_with(bad(f))

    def test_import_rejects_bad_idem_and_ids(self):
        def resp(st):
            for r in st["idem"].values():
                r["response"] = "notadict"
        self._import_with(resp)
        self._import_with(lambda st: st["dossiers"]["v.test"].__setitem__("dossier_id", "x" * 65))
        self._import_with(lambda st: st["dossiers"].__setitem__("V.test", st["dossiers"].pop("v.test")))


class TestJournal(Base):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self._tmp.cleanup()

    def test_torn_tail_and_restart_twice(self):
        t = self.login()
        self.req("POST", "/_test/clock", {"now": "2026-03-02T10:00:00+00:00"})
        self.req("POST", "/dossiers", {"domain": "k.test"}, token=t, key="k")
        d = self.wait_state(t, "k.test", "ready")
        path = os.path.join(self.data_dir, "journal.jsonl")
        with open(path, "a", encoding="utf-8") as f:
            f.write('{"ops":[[["dossiers","k.test","spent_units"],99')  # kill mid-write
        svc = appmod.Service(self.data_dir)          # restart 1: replays, drops the torn tail
        self.assertEqual(svc.store.state["dossiers"]["k.test"]["spent_units"], d["spent_units"])
        self.assertEqual(svc.store.now().isoformat(), "2026-03-02T10:00:00+00:00")
        svc.store.commit([(("dossiers", "k.test", "spent_units"), 5)])
        svc2 = appmod.Service(self.data_dir)         # restart 2: the later append survived
        self.assertEqual(svc2.store.state["dossiers"]["k.test"]["spent_units"], 5)
        self.assertIn(auth.token_digest(t), svc2.store.state["tokens"])

    def test_replay_after_restart(self):
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "j.test"}, token=t, key="k")
        d = self.wait_state(t, "j.test", "ready")
        self.engine.gate.clear()
        self.req("POST", "/dossiers/j.test/refresh", token=t, key="r")
        svc = appmod.Service(self.data_dir)  # a new process reading the same journal
        st = svc.store.state
        self.assertIn("j.test", st["dossiers"])
        self.assertIsNone(st["dossiers"]["j.test"]["building"])
        self.assertEqual(st["dossiers"]["j.test"]["fields"], d["fields"])


if __name__ == "__main__":
    unittest.main()

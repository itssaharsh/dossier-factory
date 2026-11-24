"""Stage-2 service tests (S2-2): candidates and selection in served fields, stage-1 import
migration, browser routes and Accept negotiation."""
from __future__ import annotations

import http.client
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_service_api import FIX, Base  # noqa: E402
from dossier import auth  # noqa: E402


class TestCandidates(Base):
    def test_contested_selection_and_candidates(self):
        self.engine.extra = [
            ("ceo", "Sam Ortiz", "https://bizdata.test/a", "aggregator", "2026-02-20T00:00:00+00:00"),
            ("ceo", "Dana Ruiz", "https://a.test/about", "own", "2026-01-10T00:00:00+00:00"),
            ("ceo", " Dana Ruiz ", "https://news.test/x", "news", None),
            ("hq_city", "Lisbon", "https://news.test/y", "news", None),
        ]
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "a.test"}, token=t, key="k")
        d = self.wait_state(t, "a.test", "ready")
        ceo = d["fields"]["ceo"]
        self.assertEqual(ceo["status"], "contested")
        self.assertEqual(ceo["value"], "Dana Ruiz")
        self.assertEqual([c["url"] for c in ceo["candidates"]],
                         ["https://a.test/about", "https://news.test/x", "https://bizdata.test/a"])
        self.assertEqual([c["selected"] for c in ceo["candidates"]], [True, False, False])
        self.assertEqual([c["url"] for c in ceo["citations"]], ["https://a.test/about", "https://news.test/x"])
        self.assertTrue(all(c["retrieved_at"] == "2026-03-01T09:00:00+00:00" for c in ceo["candidates"]))
        self.assertEqual(d["fields"]["hq_city"]["status"], "known")
        self.assertEqual(d["fields"]["headcount_range"],
                         {"value": None, "status": "unknown", "true_from": None, "learned_at": None,
                          "citations": [], "candidates": [], "origins": [], "corroborated": False,
                          "corroborated_since": None})
        s, lst = self.req("GET", "/dossiers", token=t)
        self.assertEqual(lst["dossiers"][0]["legal_name"], "A Inc.")

    def test_export_import_v2_roundtrip(self):
        self.engine.extra = [("ceo", "X Y", "https://n.test/", "news", None),
                             ("ceo", "Z W", "https://m.test/", "news", None)]
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "r.test"}, token=t, key="k")
        d = self.wait_state(t, "r.test", "ready")
        s, exp = self.req("GET", "/_test/export")
        self.assertEqual(exp["state"]["state_version"], 4)
        self.req("POST", "/_test/reset", FIX)
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 204)
        self.assertEqual(self.req("GET", "/dossiers/r.test", token=t), (200, d))
        # a candidate list whose selected flags are wrong is rejected
        exp["state"]["dossiers"]["r.test"]["fields"]["ceo"]["candidates"][0]["selected"] = False
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 422)


def stage1_export(token: str) -> dict:
    """A stage-1 export as the frozen stage-1 service writes it (state_version 1)."""
    h = auth.hash_password("correct horse")
    page_own = {"url": "https://acme.test/about", "provider": "nimble", "title": "About",
                "text": "Kind: own\nPublished: 2026-01-10T00:00:00+00:00\n\nAcme Robotics, Inc. was founded in 2014. "
                        "Dana Ruiz is the chief executive officer of Acme Robotics."}
    page_agg = {"url": "https://bizdata.test/acme", "provider": "tavily", "title": "Acme",
                "text": "The CEO of Acme Robotics is Sam Ortiz."}
    s1_fields = {n: {"value": None, "status": "unknown", "citations": []}
                 for n in ("legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total")}
    s1_fields["ceo"] = {"value": "Dana Ruiz", "status": "known",
                        "citations": [{"url": page_own["url"], "excerpt": "Dana Ruiz is the chief executive officer of Acme Robotics.", "provider": "nimble"}]}
    resp = {"dossier_id": "d_1", "domain": "acme.test", "state": "building"}
    return {"track": "dossier", "format_version": 1, "state": {
        "state_version": 1,
        "users": {"u_ada": {"id": "u_ada", "email": "ada@example.com", "display_name": "Ada",
                            "password_hash": h, "created_at": "2026-03-01T09:00:00+00:00", "source": "fixture"}},
        "emails": {"ada@example.com": "u_ada"},
        "tokens": {auth.token_digest(token): {"user_id": "u_ada", "created_at": "2026-03-01T09:00:00+00:00"}},
        "dossiers": {
            "acme.test": {"dossier_id": "d_1", "domain": "acme.test", "created_at": "2026-03-01T09:00:00+00:00",
                          "outcome": "failed", "fields": s1_fields, "researched_at": "2026-03-01T09:00:00+00:00",
                          "spent_units": 30, "builds": ["b_1", "b_2"], "building": None},
            "none.test": {"dossier_id": "d_2", "domain": "none.test", "created_at": "2026-03-01T09:00:00+00:00",
                          "outcome": "failed", "fields": {n: {"value": None, "status": "unknown", "citations": []} for n in s1_fields},
                          "researched_at": None, "spent_units": 0, "builds": ["b_3"], "building": None}},
        "builds": {
            "b_1": {"build_id": "b_1", "status": "ready", "pages": [page_own, page_agg], "calls": [],
                    "started_at": "2026-03-01T09:00:00+00:00", "spent_units": 30,
                    "fields": s1_fields},
            "b_2": {"build_id": "b_2", "status": "failed", "pages": [], "calls": []},
            "b_3": {"build_id": "b_3", "status": "failed", "pages": [], "calls": []}},
        "idem": {json.dumps(["u_ada", "lost", "POST", "/dossiers"], separators=(",", ":")): {
            "user_id": "u_ada", "key": "lost", "method": "POST", "path": "/dossiers",
            "body": json.dumps({"domain": "acme.test"}, sort_keys=True, separators=(",", ":")),
            "status": 202, "response": resp, "created_at": "2026-03-01T09:00:00+00:00"}},
        "seq": {"user": 0, "dossier": 2, "build": 3},
        "provenance": {"service": "dossier", "stage": 1, "state_version": 1}}}


class TestStage1Import(Base):
    def test_migration(self):
        token = "stage1-token-abc"
        exp = stage1_export(token)
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 204)
        # browser signed in before the upgrade stays signed in
        s, d = self.req("GET", "/dossiers/acme.test", token=token)
        self.assertEqual(s, 200)
        self.assertEqual(d["state"], "failed")
        self.assertEqual(d["spent_units"], 30)
        ceo = d["fields"]["ceo"]
        self.assertEqual(ceo["status"], "contested")
        self.assertEqual(ceo["value"], "Dana Ruiz")
        self.assertEqual([c["value"] for c in ceo["candidates"]], ["Dana Ruiz", "Sam Ortiz"])
        self.assertEqual(ceo["candidates"][0]["retrieved_at"], "2026-03-01T09:00:00+00:00")
        self.assertIsNone(ceo["candidates"][0]["kind"])  # RUL2-8: null unless the export records it
        self.assertEqual(d["fields"]["founded_year"]["value"], 2014)
        self.assertEqual(d["fields"]["founded_year"]["status"], "known")
        s, d2 = self.req("GET", "/dossiers/none.test", token=token)
        self.assertTrue(all(f["status"] == "unknown" and f["candidates"] == [] for f in d2["fields"].values()))
        # a lost research request stays retryable: same key and body -> original response
        s, r = self.req("POST", "/dossiers", {"domain": "acme.test"}, token=token, key="lost")
        self.assertEqual((s, r), (200, {"dossier_id": "d_1", "domain": "acme.test", "state": "building"}))
        self.assertEqual(self.engine.calls, [])
        # password login still works; listing shows imported dossiers
        s, _ = self.req("POST", "/auth/login", {"email": "ada@example.com", "password": "correct horse"})
        self.assertEqual(s, 200)
        s, lst = self.req("GET", "/dossiers", token=token)
        self.assertEqual([x["domain"] for x in lst["dossiers"]], ["acme.test", "none.test"])
        # re-export is a stage-2 state and imports again unchanged
        s, exp2 = self.req("GET", "/_test/export")
        self.assertEqual(exp2["state"]["state_version"], 4)
        self.assertEqual(self.req("POST", "/_test/import", exp2)[0], 204)
        self.assertEqual(self.req("GET", "/dossiers/acme.test", token=token), (200, d))
        # the next completed build replaces imported candidates
        self.req("POST", "/dossiers/acme.test/refresh", token=token, key="r")
        d3 = self.wait_state(token, "acme.test", "ready")
        self.assertEqual(d3["fields"]["ceo"]["candidates"], [])

    def test_invalid_stage1_state_rejected(self):
        exp = stage1_export("t")
        exp["state"]["dossiers"]["acme.test"]["fields"]["ceo"]["status"] = "contested"  # not a stage-1 status
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 422)
        self.login()  # destination unchanged


class TestBrowserRoutes(Base):
    def get(self, path, accept=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", path, headers={"Accept": accept} if accept else {})
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, r.getheader("Content-Type"), body

    def test_routes(self):
        for p in ("/", "/signup", "/login", "/contested", "/dossiers/WWW.Acme.test/evidence", "/dossiers/x/evidence"):
            s, ct, body = self.get(p, "text/html")
            self.assertEqual((s, ct), (200, "text/html; charset=utf-8"), p)
            self.assertIn(b'src="/ui/app.js"', body)
        s, ct, _ = self.get("/dossiers/acme.test", "text/html,application/xhtml+xml,*/*;q=0.8")
        self.assertEqual((s, ct), (200, "text/html; charset=utf-8"))
        s, ct, body = self.get("/dossiers/acme.test")
        self.assertEqual((s, json.loads(body)["error"]["code"]), (401, "unauthenticated"))
        s, ct, _ = self.get("/dossiers/acme.test", "application/json")
        self.assertEqual(s, 401)
        s, ct, _ = self.get("/dossiers", "text/html")
        self.assertEqual(s, 401)  # the list API is not a browser route
        for p, t in (("/ui/app.js", "text/javascript"), ("/ui/style.css", "text/css"),
                     ("/ui/screens/dossier.js", "text/javascript")):
            s, ct, _ = self.get(p)
            self.assertEqual((s, ct.split(";")[0]), (200, t), p)
        for p in ("/ui/../app.py", "/ui/%2e%2e/app.py", "/ui/nope.js"):
            self.assertEqual(self.get(p)[0], 404, p)


if __name__ == "__main__":
    unittest.main()

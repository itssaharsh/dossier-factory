"""Stage-3 service tests (S3-2): executives, true_from/learned_at, history and feed, ?as_of=,
/values page-version rules, /changes, durability of feed/seq, stage-1/2 import upgrades."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_service_api import FIX, Base  # noqa: E402
from tests.test_service_stage2 import stage1_export  # noqa: E402
from dossier import app as appmod, research  # noqa: E402

FIELDS7 = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total", "executives",
           "investors"]  # stage 4 adds investors (the name is kept from stage 3)


def cand(field, value, url, true_from=None, kind="own", title=None, provider="nimble"):
    c = {"value": value, "url": url, "excerpt": f"{field} {title or ''} is {value}.".replace("  ", " "),
         "provider": provider, "kind": kind, "published_at": None, "true_from": true_from}
    if title:
        c["title"] = title
    return field, c


class ScriptedEngine:
    """Returns the candidates in self.cands: [(field, candidate dict)]."""

    def __init__(self):
        self.cands = []
        self.versions = None
        self.ok = True
        self.calls = []

    def __call__(self, domain, *, budget=80, deadline_s=280.0, cancelled=lambda: False):
        self.calls.append(domain)
        fields = {n: {"value": None, "citations": [], "candidates": []} for n in FIELDS7}
        for f, c in self.cands:
            fields[f]["candidates"].append(dict(c))
        r = research.BuildResult(ok=self.ok, spent_units=5, fields=fields, calls=[], pages=[])
        if self.versions is not None:
            r.page_versions = self.versions
        return r


class S3Base(Base):
    def setUp(self):
        super().setUp()
        self.eng = ScriptedEngine()
        research.run_build = self.eng

    def clock(self, ts):
        self.assertEqual(self.req("POST", "/_test/clock", {"now": ts})[0], 204)

    def build(self, t, domain, first=False, key=None):
        if first:
            s, _ = self.req("POST", "/dossiers", {"domain": domain}, token=t, key=key or f"c-{domain}")
        else:
            s, _ = self.req("POST", f"/dossiers/{domain}/refresh", token=t, key=key or f"r-{len(self.eng.calls)}")
        self.assertIn(s, (200, 202))
        return self.wait_state(t, domain, "ready" if self.eng.ok else "failed")


class TestHistoryFeed(S3Base):
    def test_history_feed_asof(self):
        t = self.login()
        A = "https://a.test/about"
        self.eng.cands = [cand("ceo", "Dana Ruiz", A, "2021-04-01"), cand("legal_name", "A Inc.", A, "2021-04-01")]
        d1 = self.build(t, "a.test", first=True)
        self.assertEqual(list(d1["fields"]), FIELDS7)
        ceo = d1["fields"]["ceo"]
        self.assertEqual((ceo["true_from"], ceo["learned_at"]), ("2021-04-01", "2026-03-01T09:00:00+00:00"))
        self.assertEqual(ceo["candidates"][0]["learned_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(d1["fields"]["executives"]["status"], "unknown")
        s, h = self.req("GET", "/dossiers/a.test/history", token=t)
        self.assertEqual(list(h["fields"]), FIELDS7)
        self.assertEqual([e["type"] for e in h["fields"]["ceo"]], ["initial"])
        self.assertEqual(h["fields"]["hq_city"], [])
        self.assertEqual(self.req("GET", "/changes", token=t)[1], {"changes": [], "has_more": False})

        # same value, different true_from: nothing added; learned_at unchanged
        self.clock("2026-03-10T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Dana Ruiz", A, "2021-05-01"), cand("legal_name", "A Inc.", A, "2021-05-01")]
        d2 = self.build(t, "a.test")
        self.assertEqual(d2["fields"]["ceo"]["learned_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(d2["fields"]["ceo"]["candidates"][0]["learned_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(self.req("GET", "/changes", token=t)[1]["changes"], [])

        # change: new CEO from a later date
        self.clock("2026-04-01T09:00:00+00:00")
        B = "https://a.test/news"
        self.eng.cands = [cand("ceo", "Lee Park", B, "2026-03-20"), cand("legal_name", "A Inc.", A, "2021-05-01"),
                          cand("hq_city", "Lisbon", A, "2021-05-01"),
                          cand("executives", "Ana Silva", A, "2025-09-01", title="cfo"),
                          cand("executives", "Ben Okafor", B, "2025-10-01", title="cto")]
        d3 = self.build(t, "a.test")
        ex = d3["fields"]["executives"]
        self.assertEqual(ex["value"], [{"title": "cfo", "name": "Ana Silva"}, {"title": "cto", "name": "Ben Okafor"}])
        self.assertEqual((ex["status"], ex["true_from"]), ("known", "2025-10-01"))
        self.assertEqual([c["title"] for c in ex["candidates"]], ["cfo", "cto"])
        s, ch = self.req("GET", "/changes", token=t)
        self.assertEqual([(c["seq"], c["field"], c["type"]) for c in ch["changes"]],
                         [(1, "hq_city", "change"), (2, "ceo", "change"), (3, "executives", "change")])
        self.assertEqual((ch["changes"][1]["from"], ch["changes"][1]["to"]), ("Dana Ruiz", "Lee Park"))
        self.assertEqual(ch["changes"][1]["learned_at"], "2026-04-01T09:00:00+00:00")

        # correction: a value true from an earlier date replaces Lee Park
        self.clock("2026-04-02T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Mia Chen", B, "2026-03-01"), cand("legal_name", "A Inc.", A, "2021-05-01"),
                          cand("hq_city", "Lisbon", A, "2021-05-01"),
                          cand("executives", "Ana Silva", A, "2025-09-01", title="cfo"),
                          cand("executives", "Ben Okafor", B, "2025-10-01", title="cto")]
        self.build(t, "a.test")
        s, ch = self.req("GET", "/changes?since=3", token=t)
        self.assertEqual([(c["seq"], c["field"], c["type"]) for c in ch["changes"]], [(4, "ceo", "correction")])
        s, ch = self.req("GET", "/changes?since=0&limit=2", token=t)
        self.assertEqual(([c["seq"] for c in ch["changes"]], ch["has_more"]), ([1, 2], True))
        for bad in ("since=-1", "limit=0", "limit=201", "since=1.0"):
            self.assertEqual(self.req("GET", f"/changes?{bad}", token=t)[0], 422, bad)
        self.assertEqual(self.req("GET", "/changes")[0], 401)
        s, h = self.req("GET", "/dossiers/a.test/history", token=t)
        self.assertEqual([e["type"] for e in h["fields"]["ceo"]], ["initial", "change", "correction"])

        # as_of: snapshot of the build at or before, decided by build time
        s, a = self.req("GET", "/dossiers/a.test?as_of=2026-03-15T00:00:00%2B00:00", token=t)
        self.assertEqual((s, a["state"], a["fields"]["ceo"]["value"], a["researched_at"]),
                         (200, "ready", "Dana Ruiz", "2026-03-10T09:00:00+00:00"))
        self.assertEqual(a["spent_units"], 10)
        self.assertEqual(a["fields"]["ceo"]["learned_at"], "2026-03-01T09:00:00+00:00")
        # RUL3-9: same value kept at build 2 while its true_from moved: times from history
        self.assertEqual(a["fields"]["ceo"]["true_from"], "2021-04-01")
        self.assertEqual(d2["fields"]["ceo"]["true_from"], "2021-05-01")  # live GET: candidate's
        s, a = self.req("GET", "/dossiers/a.test?as_of=2026-04-01T11:00:00%2B02:00", token=t)  # == 09:00Z
        self.assertEqual(a["fields"]["ceo"]["value"], "Lee Park")
        self.assertEqual(self.req("GET", "/dossiers/a.test?as_of=2026-02-01T00:00:00%2B00:00", token=t)[0], 404)
        self.assertEqual(self.req("GET", "/dossiers/a.test?as_of=2026-04-01", token=t)[0], 422)
        self.assertEqual(self.req("GET", "/dossiers/b.test?as_of=2026-04-01T00:00:00Z", token=t)[0], 404)

        # restart: same feed, next seq continues
        svc = appmod.Service(self.data_dir) if self.data_dir else None
        if svc:
            self.assertEqual(svc.store.state["seq"]["feed"], 4)

    def test_failed_build_adds_nothing(self):
        t = self.login()
        self.eng.cands = [cand("ceo", "Dana Ruiz", "https://f.test/", "2021-04-01")]
        self.build(t, "f.test", first=True)
        self.eng.ok = False
        self.build(t, "f.test")
        s, h = self.req("GET", "/dossiers/f.test/history", token=t)
        self.assertEqual(len(h["fields"]["ceo"]), 1)
        self.assertEqual(self.req("GET", "/changes", token=t)[1]["changes"], [])
        self.assertEqual(self.req("GET", "/dossiers/none.test/history", token=t)[0], 404)

    def test_unknown_after_first_build_then_change(self):
        t = self.login()
        self.eng.cands = [cand("ceo", "Dana Ruiz", "https://u.test/", "2021-04-01")]
        self.build(t, "u.test", first=True)
        self.clock("2026-03-02T09:00:00+00:00")
        self.eng.cands.append(cand("hq_city", "Porto", "https://u.test/", None))
        self.build(t, "u.test")
        s, ch = self.req("GET", "/changes", token=t)
        self.assertEqual([(c["field"], c["type"], c["from"], c["to"], c["true_from"]) for c in ch["changes"]],
                         [("hq_city", "change", None, "Porto", None)])


class TestValues(S3Base):
    def test_page_version_rules(self):
        t = self.login()
        U = "https://v.test/team"
        self.eng.cands = [cand("ceo", "Old Boss", U, "2020-01-01")]
        self.build(t, "v.test", first=True)  # build 1 @ 2026-03-01
        self.clock("2026-03-05T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "New Boss", U, "2025-06-01")]
        self.build(t, "v.test")             # build 2 @ 2026-03-05: ends the 2020 version on 2025-06-01
        q = "/dossiers/v.test/values?true_at={}"
        s, v = self.req("GET", q.format("2024-01-01"), token=t)
        self.assertEqual((s, v["fields"]["ceo"]["value"], v["fields"]["ceo"]["true_from"]), (200, "Old Boss", "2020-01-01"))
        self.assertEqual(v["as_of"], "2026-03-05T09:00:00+00:00")
        self.assertEqual(list(v["fields"]), FIELDS7)
        s, v = self.req("GET", q.format("2025-06-01"), token=t)
        self.assertEqual(v["fields"]["ceo"]["value"], "New Boss")
        s, v = self.req("GET", q.format("2019-12-31"), token=t)
        self.assertEqual(v["fields"]["ceo"], {"value": None, "true_from": None, "citations": []})
        # as_of before build 2: only the 2020 version, still holding
        s, v = self.req("GET", q.format("2025-07-01") + "&as_of=2026-03-02T00:00:00%2B00:00", token=t)
        self.assertEqual(v["fields"]["ceo"]["value"], "Old Boss")
        # a later version from an earlier date replaces later-dated versions
        self.clock("2026-03-06T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Fixed Boss", U, "2019-01-01")]
        self.build(t, "v.test")
        s, v = self.req("GET", q.format("2025-07-01"), token=t)
        self.assertEqual(v["fields"]["ceo"]["value"], "Fixed Boss")
        # a version with null true_from replaces all earlier versions and holds on no date
        self.clock("2026-03-07T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Nobody", U, None)]
        self.build(t, "v.test")
        s, v = self.req("GET", q.format("2025-07-01"), token=t)
        self.assertIsNone(v["fields"]["ceo"]["value"])
        for bad in ("", "?true_at=2025-02-30", "?true_at=2025-1-1", "?true_at=2025-01-01&as_of=2025-01-01"):
            self.assertEqual(self.req("GET", f"/dossiers/v.test/values{bad}", token=t)[0], 422, bad)
        self.assertEqual(self.req("GET", q.format("2025-01-01") + "&as_of=2026-01-01T00:00:00Z", token=t)[0], 404)
        self.assertEqual(self.req("GET", "/dossiers/zz.test/values?true_at=2025-01-01", token=t)[0], 404)


class TestUpgrades(S3Base):
    def test_stage1_import(self):
        token = "stage1-token-abc"
        exp = stage1_export(token)
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 204)
        s, d = self.req("GET", "/dossiers/acme.test", token=token)
        self.assertEqual(s, 200)
        self.assertEqual(d["fields"]["executives"]["status"], "unknown")
        self.assertEqual(d["fields"]["ceo"]["learned_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(d["fields"]["ceo"]["candidates"][0]["learned_at"], "2026-03-01T09:00:00+00:00")
        s, h = self.req("GET", "/dossiers/acme.test/history", token=token)
        self.assertEqual([e["type"] for e in h["fields"]["ceo"]], ["initial"])
        self.assertEqual(h["fields"]["ceo"][0]["learned_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(h["fields"]["executives"], [])
        self.assertEqual(self.req("GET", "/changes", token=token)[1], {"changes": [], "has_more": False})
        s, a = self.req("GET", "/dossiers/acme.test?as_of=2026-03-01T09:00:00Z", token=token)
        self.assertEqual((s, a["fields"]["ceo"]["value"], a["spent_units"]), (200, "Dana Ruiz", 30))
        self.assertEqual(self.req("GET", "/dossiers/acme.test?as_of=2026-03-01T08:59:59Z", token=token)[0], 404)
        self.assertEqual(self.req("GET", "/dossiers/none.test?as_of=2027-01-01T00:00:00Z", token=token)[0], 404)
        s, v = self.req("GET", "/dossiers/acme.test/values?true_at=2026-01-01", token=token)
        self.assertEqual(s, 200)  # imported candidates have null true_from: hold on no date
        self.assertIsNone(v["fields"]["ceo"]["value"])
        # first build after import compares with the imported values
        self.clock("2026-03-02T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Lee Park", "https://acme.test/about", "2026-02-01")]
        self.build(token, "acme.test")
        s, ch = self.req("GET", "/changes", token=token)
        self.assertEqual([(c["seq"], c["field"], c["type"], c["from"]) for c in ch["changes"]][:1],
                         [(1, "ceo", "change", "Dana Ruiz")])

    def test_stage3_roundtrip_keeps_history_feed_builds(self):
        t = self.login()
        self.eng.cands = [cand("ceo", "Dana Ruiz", "https://r.test/", "2021-04-01")]
        self.build(t, "r.test", first=True)
        self.clock("2026-03-02T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Lee Park", "https://r.test/", "2026-02-01")]
        self.build(t, "r.test")
        s, exp = self.req("GET", "/_test/export")
        before = [self.req("GET", p, token=t)[1] for p in (
            "/dossiers/r.test", "/dossiers/r.test/history", "/changes",
            "/dossiers/r.test?as_of=2026-03-01T12:00:00Z", "/dossiers/r.test/values?true_at=2025-01-01")]
        self.req("POST", "/_test/reset", FIX)
        self.assertEqual(self.req("POST", "/_test/import", exp)[0], 204)
        self.clock("2026-03-02T09:00:00+00:00")
        after = [self.req("GET", p, token=t)[1] for p in (
            "/dossiers/r.test", "/dossiers/r.test/history", "/changes",
            "/dossiers/r.test?as_of=2026-03-01T12:00:00Z", "/dossiers/r.test/values?true_at=2025-01-01")]
        self.assertEqual(before, after)
        self.clock("2026-03-03T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Mia Chen", "https://r.test/", "2026-02-15")]
        self.build(t, "r.test")
        s, ch = self.req("GET", "/changes?since=1", token=t)
        self.assertEqual([c["seq"] for c in ch["changes"]], [2])


class TestDurableFeed(S3Base):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self._tmp.cleanup()

    def test_seq_survives_restart(self):
        t = self.login()
        self.eng.cands = [cand("ceo", "Dana Ruiz", "https://d.test/", "2021-04-01")]
        self.build(t, "d.test", first=True)
        self.clock("2026-03-02T09:00:00+00:00")
        self.eng.cands = [cand("ceo", "Lee Park", "https://d.test/", "2026-02-01")]
        self.build(t, "d.test")
        svc = appmod.Service(self.data_dir)
        self.assertEqual([e["seq"] for e in svc.store.state["feed"]], [1])
        self.assertEqual(svc.store.state["seq"]["feed"], 1)
        self.assertEqual(svc.store.now().isoformat(), "2026-03-02T09:00:00+00:00")


if __name__ == "__main__":
    unittest.main()

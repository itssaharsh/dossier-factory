"""Stage-4 service tests (S4-2): batches with a shared budget, the durable per-call ledger and
recovery of builds running at a restart."""
from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.test_service_api import Base  # noqa: E402
from dossier import app as appmod, research  # noqa: E402

FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total", "executives"]


class SpendingEngine:
    """Makes `calls` provider calls of `units` each through the budget object it is given,
    the way the engine does: reserve before the call, settle after it."""

    def __init__(self, calls=6, units=15, refuse_every=0, delay=0.0):
        self.calls, self.units, self.refuse_every, self.delay = calls, units, refuse_every, delay
        self.gate = threading.Event()
        self.gate.set()
        self.made = []

    def __call__(self, domain, *, budget=80, deadline_s=280.0, cancelled=lambda: False):
        spent = 0
        for i in range(self.calls):
            if cancelled():
                break
            if isinstance(budget, int):
                if spent + self.units > budget:
                    break
                tok = True
            else:
                tok = budget.reserve(self.units, {"kind": "search", "n": i})
                if tok is None:
                    break
            self.gate.wait(10)
            if self.delay:
                time.sleep(self.delay)
            refused = self.refuse_every and (i + 1) % self.refuse_every == 0
            billed = 0 if refused else self.units
            if not isinstance(budget, int):
                budget.settle(tok, billed)
            spent += billed
            self.made.append((domain, billed))
        fields = {n: {"value": None, "citations": [], "candidates": []} for n in FIELDS}
        fields["legal_name"]["candidates"] = [{"value": domain.split(".")[0].title() + " Inc.",
                                               "url": f"https://{domain}/", "excerpt": "x.", "provider": "nimble",
                                               "kind": "own", "published_at": None, "true_from": None}]
        return research.BuildResult(ok=True, spent_units=spent, fields=fields, calls=[], pages=[])


class S4Base(Base):
    def setUp(self):
        super().setUp()
        self.eng = SpendingEngine()
        research.run_build = self.eng

    def batch(self, t, domains, budget, key="b1"):
        return self.req("POST", "/batches", {"domains": domains, "budget_units": budget}, token=t, key=key)

    def wait_batch(self, t, bid, timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            s, b = self.req("GET", f"/batches/{bid}", token=t)
            if b["state"] == "done":
                return b
            time.sleep(0.05)
        self.fail("batch never done")


class TestBatches(S4Base):
    def test_validation(self):
        t = self.login()
        for body in ({}, {"domains": [], "budget_units": 5}, {"domains": ["a.test"] * 0, "budget_units": 1},
                     {"domains": [f"d{i}.test" for i in range(51)], "budget_units": 5},
                     {"domains": ["bad"], "budget_units": 5},
                     {"domains": ["A.test", "www.a.test"], "budget_units": 5},
                     {"domains": ["a.test"]}, {"domains": ["a.test"], "budget_units": "5"},
                     {"domains": ["a.test"], "budget_units": True}, {"domains": ["a.test"], "budget_units": 1.5},
                     {"domains": ["a.test"], "budget_units": 0}, {"domains": ["a.test"], "budget_units": 100001},
                     {"domains": ["a.test"], "budget_units": None}):
            s, b = self.req("POST", "/batches", body, token=t, key=f"v{hash(str(body))}")
            self.assertEqual((s, b["error"]["code"]), (422, "validation_failed"), body)
        self.assertEqual(self.req("POST", "/batches", {"domains": "a.test", "budget_units": 5}, token=t, key="x")[0], 400)
        self.assertEqual(self.req("POST", "/batches", {"domains": ["a.test"], "budget_units": 5}, token=t)[0], 400)
        self.assertEqual(self.req("POST", "/batches", {"domains": ["a.test"], "budget_units": 5})[0], 401)
        s, ok = self.batch(t, ["a.test"], 100000, key="max")
        self.assertEqual(s, 202)

    def test_shared_budget_existing_dossier_and_replay(self):
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "old.test"}, token=t, key="o")
        self.wait_state(t, "old.test", "ready")
        before = len(self.eng.made)
        s, b = self.batch(t, ["A.test", "old.test", "c.test", "d.test"], 100)
        self.assertEqual(s, 202)
        self.assertEqual([x["domain"] for x in b["dossiers"]], ["a.test", "old.test", "c.test", "d.test"])
        self.assertEqual(b["dossiers"][1]["state"], "ready")
        self.assertEqual(b["dossiers"][0]["state"], "building")
        self.assertEqual((b["budget_units"], b["spent_units"]), (100, 0))
        done = self.wait_batch(t, b["batch_id"])
        self.assertLessEqual(done["spent_units"], 100)
        batch_calls = [m for m in self.eng.made[before:]]
        self.assertNotIn("old.test", [d for d, _ in batch_calls])
        self.assertEqual(done["spent_units"], sum(u for _, u in batch_calls))
        self.assertEqual(done["spent_units"], 90)  # 6 calls of 15 fit in 100, a 7th would not
        total = 0
        for dom in ("a.test", "c.test", "d.test"):
            d = self.wait_state(t, dom, "ready")
            self.assertLessEqual(d["spent_units"], 80)
            total += d["spent_units"]
        self.assertEqual(total, 90)
        # replay
        s, r = self.batch(t, ["A.test", "old.test", "c.test", "d.test"], 100)
        self.assertEqual((s, r), (200, b))
        s, e = self.batch(t, ["a.test"], 100)
        self.assertEqual((s, e["error"]["code"]), (409, "idempotency_key_reuse"))
        # another user's batch is 404
        tb = self.login("bob@example.com")
        self.assertEqual(self.req("GET", f"/batches/{b['batch_id']}", token=tb)[0], 404)
        self.assertEqual(self.req("GET", "/batches/nope", token=t)[0], 404)

    def test_per_build_cap_and_refusals_free(self):
        t = self.login()
        self.eng.calls, self.eng.units, self.eng.refuse_every = 20, 10, 3
        s, b = self.batch(t, ["p.test"], 1000)
        done = self.wait_batch(t, b["batch_id"])
        d = self.wait_state(t, "p.test", "ready")
        self.assertEqual(d["spent_units"], done["spent_units"])
        self.assertLessEqual(d["spent_units"], 80)

    def test_concurrent_builds_never_exceed_budget(self):
        t = self.login()
        self.eng.calls, self.eng.units, self.eng.delay = 8, 7, 0.01
        doms = [f"x{i}.test" for i in range(10)]
        s, b = self.batch(t, doms, 123)
        done = self.wait_batch(t, b["batch_id"], timeout=20)
        self.assertLessEqual(done["spent_units"], 123)
        self.assertEqual(done["spent_units"], sum(u for _, u in self.eng.made))
        self.assertGreater(done["spent_units"], 100)


class TestRestartLedger(S4Base):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self._tmp.cleanup()

    def test_running_builds_end_failed_with_ledger_spend(self):
        t = self.login()
        self.req("POST", "/dossiers", {"domain": "r.test"}, token=t, key="r0")
        before = self.wait_state(t, "r.test", "ready")
        self.eng.gate.clear()  # calls block after their reservation: in flight at the "kill"
        s, b = self.batch(t, ["k1.test", "k2.test"], 50)
        self.req("POST", "/dossiers/r.test/refresh", token=t, key="r1")
        time.sleep(0.3)
        svc = appmod.Service(self.data_dir)  # restart from the journal while builds run
        st = svc.store.state
        for dom in ("k1.test", "k2.test", "r.test"):
            d = st["dossiers"][dom]
            self.assertIsNone(d["building"])
            self.assertEqual(svc.store.dossier_state(d), "failed")
        self.assertEqual(st["dossiers"]["r.test"]["fields"], before["fields"] | {})  # unchanged
        self.assertEqual(st["dossiers"]["r.test"]["spent_units"], before["spent_units"] + 15)  # in-flight intent
        from dossier import batches
        bt = st["batches"][b["batch_id"]]
        self.assertEqual(batches.batch_state(st, bt), "done")
        self.assertEqual(batches.batch_spent(st, bt), 30)
        self.assertLessEqual(batches.batch_spent(st, bt), 50)
        self.eng.gate.set()


if __name__ == "__main__":
    unittest.main()

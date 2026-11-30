"""Stage 4 acceptance tests (stage-4.md). Run: python3 -m unittest test_stage_4 -v"""
import re
import time
import unittest
import urllib.parse

import common as C
import test_stage_3 as S3  # helpers only (check_executives, ...); its test classes are not imported here

EIGHT = C.SIX + ["executives", "investors"]
HOST_RE = re.compile(r"^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$")


def post_batch(tok, domains, budget, key=None):
    return C.svc("POST", "/batches", {"domains": domains, "budget_units": budget}, tok, key or C.new_key())


def host_of(url):
    return C.norm_domain(urllib.parse.urlsplit(url).hostname or "")


def check_batch_shape(tc, b):
    for k in ("batch_id", "state", "budget_units", "spent_units", "dossiers"):
        tc.assertIn(k, b)
    tc.assertIsInstance(b["batch_id"], str)
    tc.assertLessEqual(len(b["batch_id"]), 64)
    tc.assertIn(b["state"], ("running", "done"))
    tc.assertIs(type(b["spent_units"]), int)
    tc.assertLessEqual(b["spent_units"], b["budget_units"])
    for d in b["dossiers"]:
        tc.assertTrue({"domain", "state"} <= set(d))
        tc.assertIn(d["state"], ("building", "ready", "failed"))


def check_investors(tc, f, researched_at=None):
    """Invariants of stage-4.md Investors."""
    for k in ("value", "status", "citations", "candidates", "true_from", "learned_at", "origins", "corroborated",
              "corroborated_since"):
        tc.assertIn(k, f)
    cands = f["candidates"]
    if not cands:
        tc.assertEqual((f["value"], f["status"], f["citations"], f["origins"], f["corroborated"]),
                       (None, "unknown", [], [], False))
        tc.assertIsNone(f["corroborated_since"])
        return
    keys = [C.rank_key(c) for c in cands]
    tc.assertEqual(keys, sorted(keys), "investor candidates are not in selection-rule order")
    by = {}
    for c in cands:
        tc.assertIsInstance(c["value"], str)
        tc.assertIsInstance(c["origin"], str)
        by.setdefault(c["value"], []).append(c)
    members = sorted(n for n, cs in by.items()
                     if any(c["kind"] in ("own", "filing") for c in cs) or len({c["origin"] for c in cs}) >= 2)
    for c in cands:
        tc.assertIs(c["selected"], c["value"] in members)
    tc.assertEqual(f["value"], members or None)
    tc.assertEqual(f["status"], "known" if members else "unknown")
    if not members:
        tc.assertEqual((f["citations"], f["origins"], f["corroborated"], f["corroborated_since"]), ([], [], False, None))
        tc.assertEqual((f["true_from"], f["learned_at"]), (None, None))
        return
    tc.assertEqual(f["citations"], [C.cite(c) for n in members for c in sorted(by[n], key=C.rank_key)])
    tfs = []
    for n in members:
        nn = [c["true_from"] for c in by[n] if c["true_from"] is not None]
        tfs.append(min(nn) if nn else None)
    tc.assertEqual(f["true_from"], None if None in tfs else max(tfs))
    tc.assertEqual(f["origins"], sorted({c["origin"] for n in members for c in by[n]}))
    corr = all(len({c["origin"] for c in by[n]}) >= 2 for n in members)
    tc.assertIs(f["corroborated"], corr)
    if researched_at is not None:  # a dossier's first build: standing origins are those of this build
        if corr:
            tc.assertEqual(C.parse_ts(f["corroborated_since"]), C.parse_ts(researched_at))
        else:
            tc.assertIsNone(f["corroborated_since"])


def check_origin_keys(tc, name, f, researched_at):
    """origins / corroborated / corroborated_since of the six simple fields after a dossier's first build."""
    for k in ("origins", "corroborated", "corroborated_since"):
        tc.assertIn(k, f, name)
    if not f["candidates"]:
        tc.assertEqual((f["origins"], f["corroborated"], f["corroborated_since"]), ([], False, None), name)
        return
    for c in f["candidates"]:
        tc.assertIsInstance(c["origin"], str, name)
        tc.assertTrue(c["origin"], name)
    exp = sorted({c["origin"] for c in f["candidates"] if c["value"] == f["value"]})
    tc.assertEqual(f["origins"], exp, name)
    tc.assertIs(f["corroborated"], len(exp) >= 2, name)
    if len(exp) >= 2:
        tc.assertEqual(C.parse_ts(f["corroborated_since"]), C.parse_ts(researched_at), name)
    else:
        tc.assertIsNone(f["corroborated_since"], name)


class Batches(C.Base):
    def test_01_batch_validation(self):
        """stage-4.md POST /batches: '`domains` missing, empty or longer than 50 entries', an invalid entry, two entries
        'the same after normalisation', and '`budget_units` missing, not an integer, below 1 or above 100000' are all
        422 `validation_failed`; 'A `budget_units` that is not an integer is 422 whatever its JSON type: a string,
        `true` or `1.5` included.'"""
        ok = ["val-a.test"]
        bad_domains = [None, [], ["x%d.test" % i for i in range(51)], ["not a domain"], ["http://a.test"],
                       ["a.test", "WWW.A.TEST."], ["a.test", "a.test"], [""]]
        for dm in bad_domains:
            body = {"budget_units": 100}
            if dm is not None:
                body["domains"] = dm
            self.assertError(C.svc("POST", "/batches", body, self.ada, C.new_key()), 422, "validation_failed")
        for bu in ["missing", "100", True, 1.5, 0, -5, 100001, None, [1]]:
            body = {"domains": ok}
            if bu != "missing":
                body["budget_units"] = bu
            self.assertError(C.svc("POST", "/batches", body, self.ada, C.new_key()), 422, "validation_failed")
        self.assertEqual(C.svc("GET", "/dossiers", token=self.ada).body["dossiers"], [])
        self.assertStatus(post_batch(self.ada, ["edge-a.test"], 1), 202)
        self.assertStatus(post_batch(self.ada, ["edge-b.test"], 100000), 202)

    def test_02_batch_auth_and_key_requirements(self):
        """stage-4.md Batches: '`POST /batches` ... An idempotent write path. `Idempotency-Key` is required; see
        section 7'; stage-1.md 6: a missing token is 401 'even when it also lacks a required `Idempotency-Key`'."""
        body = {"domains": ["auth-a.test"], "budget_units": 50}
        self.assertError(C.svc("POST", "/batches", body), 401, "unauthenticated")
        self.assertError(C.svc("POST", "/batches", body, self.ada), 400, "missing_idempotency_key")
        self.assertError(C.svc("POST", "/batches", body, self.ada, key=""), 400, "missing_idempotency_key")
        self.assertError(C.svc("POST", "/batches", body, self.ada, key="k" * 256), 422, "validation_failed")
        self.assertError(C.svc("GET", "/batches/b_1"), 401, "unauthenticated")

    def test_03_batch_response_shape_and_completion(self):
        """stage-4.md POST /batches: 202 `{ batch_id, state: running, budget_units, spent_units, dossiers }`; '`dossiers`
        lists the normalised domains in the order given, each with its dossier's state'; GET: '`state` is `running`
        while any of its builds runs, then `done`'."""
        self.slow(1)
        r = post_batch(self.ada, ["Zed-Batch.TEST", "  www.alpha-batch.test. "], 200)
        self.assertStatus(r, 202)
        b = r.body
        check_batch_shape(self, b)
        self.assertEqual(b["state"], "running")
        self.assertEqual(b["budget_units"], 200)
        self.assertEqual([d["domain"] for d in b["dossiers"]], ["zed-batch.test", "alpha-batch.test"])
        self.assertEqual([d["state"] for d in b["dossiers"]], ["building", "building"])
        g = C.svc("GET", "/batches/" + b["batch_id"], token=self.ada)
        self.assertStatus(g, 200)
        self.assertEqual(g.body["state"], "running")
        done = C.wait_batch(self.ada, b["batch_id"], 150)
        check_batch_shape(self, done)
        self.assertEqual(done["state"], "done")
        self.assertEqual([d["domain"] for d in done["dossiers"]], ["zed-batch.test", "alpha-batch.test"])
        for d in done["dossiers"]:
            self.assertEqual(d["state"], "ready")
            self.assertEqual(C.get_dossier(self.ada, d["domain"]).body["state"], "ready")

    def test_04_batch_spend_is_the_sum_of_its_builds_and_within_caps(self):
        """stage-4.md Batches: '`spent_units` is the total cost of the provider calls the batch's builds made. It never
        exceeds `budget_units`. Each build in a batch still spends at most 80 units, and its cost also counts in its
        dossier's `spent_units`.'"""
        domains = ["sum-a.test", "sum-b.test", "sum-c.test"]
        r = post_batch(self.ada, domains, 100000)
        self.assertStatus(r, 202)
        b = C.wait_batch(self.ada, r.body["batch_id"])
        log = C.mock_log()
        spent = [C.get_dossier(self.ada, d).body["spent_units"] for d in domains]
        self.assertTrue(all(0 < s <= 80 for s in spent), spent)
        self.assertEqual(b["spent_units"], sum(spent))
        self.assertEqual(b["spent_units"], C.cost_sum(log))
        for d in domains:
            self.assertEqual(len(C.ok_domain_searches(log, d)), 1, d)

    def test_05_batch_never_exceeds_a_small_shared_budget(self):
        """stage-4.md Batches: 'When the budget would be exceeded by a further call, the batch makes no more provider
        calls, and its remaining builds complete with the pages and research claims they have obtained'; goal 5:
        'Spending never exceeds a budget that this specification or the caller sets.'"""
        for budget in (1, 9, 30):
            C.mock_reset(0)
            domains = ["tight%d-%s.test" % (budget, s) for s in "abcd"]
            r = post_batch(self.ada, domains, budget)
            self.assertStatus(r, 202)
            b = C.wait_batch(self.ada, r.body["batch_id"])
            log = C.mock_log()
            self.assertEqual(b["state"], "done")
            self.assertLessEqual(b["spent_units"], budget)
            self.assertLessEqual(C.cost_sum(log), budget)
            self.assertEqual(b["spent_units"], C.cost_sum(log))
            self.assertEqual(sum(C.get_dossier(self.ada, d).body["spent_units"] for d in domains), b["spent_units"])
            for d in domains:
                self.assertIn(C.get_dossier(self.ada, d).body["state"], ("ready", "failed"))

    def test_06_existing_dossiers_are_not_researched_by_a_batch(self):
        """stage-4.md Batches: 'A domain that already has a dossier is not researched by the batch and costs it
        nothing.'"""
        old = self.build("old-one.test")
        mark = len(C.mock_log())
        r = post_batch(self.ada, ["old-one.test", "new-one.test"], 500)
        self.assertStatus(r, 202)
        self.assertEqual(r.body["dossiers"][0]["domain"], "old-one.test")
        self.assertEqual(r.body["dossiers"][0]["state"], "ready")
        self.assertEqual(r.body["dossiers"][1]["state"], "building")
        b = C.wait_batch(self.ada, r.body["batch_id"])
        after = C.mock_log()[mark:]
        self.assertTrue(after)
        for c in after:
            self.assertNotIn("old-one.test", c.get("query") or "")
            self.assertNotIn("old-one.test", " ".join(c.get("urls") or []))
        self.assertEqual(C.get_dossier(self.ada, "old-one.test").body, old)
        self.assertEqual(b["spent_units"], C.cost_sum(after))
        only = post_batch(self.ada, ["old-one.test"], 10)
        self.assertStatus(only, 202)
        fin = C.wait_batch(self.ada, only.body["batch_id"], 20)
        self.assertEqual((fin["state"], fin["spent_units"]), ("done", 0))

    def test_07_batch_idempotency(self):
        """stage-4.md: 'There are three idempotent write paths'; stage-1.md 7: replay -> 200 with the original body, 'a
        successful replay ... starts no build and makes no provider call'; different body -> 409; failed 4xx frees the
        key; keys are per user and per path."""
        key = C.new_key()
        body = {"domains": ["idem-a.test"], "budget_units": 60}
        r1 = C.svc("POST", "/batches", body, self.ada, key)
        self.assertStatus(r1, 202)
        C.wait_batch(self.ada, r1.body["batch_id"])
        n = len(C.mock_log())
        r2 = C.svc("POST", "/batches", dict(body, unknown_field=1), self.ada, key)
        self.assertStatus(r2, 200)
        self.assertEqual(r2.body, r1.body)
        self.assertEqual(r2.body["state"], "running")  # the original response
        self.assertError(C.svc("POST", "/batches", dict(body, budget_units=61), self.ada, key), 409, "idempotency_key_reuse")
        self.assertError(C.svc("POST", "/batches", {"domains": ["idem-b.test"], "budget_units": 60}, self.ada, key), 409, "idempotency_key_reuse")
        self.assertError(C.svc("POST", "/batches", {"domains": [], "budget_units": 60}, self.ada, key), 409, "idempotency_key_reuse")
        # the same key on another path and for another user are separate requests
        self.assertStatus(C.svc("POST", "/dossiers", {"domain": "idem-c.test"}, self.ada, key), 202)
        self.assertStatus(C.svc("POST", "/batches", {"domains": ["idem-d.test"], "budget_units": 60}, self.bob, key), 202)
        # a 4xx leaves the key free
        k2 = C.new_key()
        self.assertError(C.svc("POST", "/batches", {"domains": ["bad domain"], "budget_units": 5}, self.ada, k2), 422, "validation_failed")
        self.assertStatus(C.svc("POST", "/batches", {"domains": ["idem-e.test"], "budget_units": 5}, self.ada, k2), 202)
        C.wait_quiet(2.0, 90.0)
        n = len(C.mock_log())
        self.assertStatus(C.svc("POST", "/batches", body, self.ada, key), 200)
        time.sleep(0.5)
        self.assertEqual(len(C.mock_log()), n)

    def test_08_concurrent_identical_batch_requests_start_one_batch(self):
        """stage-1.md 7: 'For concurrent identical requests with an unused key, exactly one returns the normal response.
        The others return 200 with the same body. The operation takes effect only once.'"""
        key = C.new_key()
        body = {"domains": ["conc-a.test", "conc-b.test"], "budget_units": 400}
        rs = C.parallel([lambda: C.svc("POST", "/batches", body, self.ada, key)] * 6)
        self.assertEqual(sorted(r.status for r in rs), [200] * 5 + [202])
        self.assertEqual(len({r.body["batch_id"] for r in rs}), 1)
        C.wait_batch(self.ada, rs[0].body["batch_id"])
        log = C.mock_log()
        for d in body["domains"]:
            self.assertEqual(len(C.ok_domain_searches(log, d)), 1, d)

    def test_09_batches_belong_to_their_creator(self):
        """stage-4.md Batches: 'A batch belongs to the user who created it; another user's batch is 404 `not_found`';
        'Unknown batch is 404 `not_found`.'"""
        r = post_batch(self.ada, ["own-a.test"], 100)
        self.assertStatus(r, 202)
        bid = r.body["batch_id"]
        self.assertStatus(C.svc("GET", "/batches/" + bid, token=self.ada), 200)
        self.assertError(C.svc("GET", "/batches/" + bid, token=self.bob), 404, "not_found")
        self.assertError(C.svc("GET", "/batches/b_does_not_exist", token=self.ada), 404, "not_found")
        C.wait_batch(self.ada, bid)

    def test_10_batch_of_established_dossiers_is_done_at_once(self):
        """stage-4.md GET /batches: '`state` is `running` while any of its builds runs, then `done`'; a batch whose
        domains all have dossiers runs no build and spends nothing."""
        self.build("est-a.test")
        r = post_batch(self.ada, ["est-a.test"], 7)
        self.assertStatus(r, 202)
        self.assertEqual(r.body["dossiers"][0]["state"], "ready")
        fin = C.wait_batch(self.ada, r.body["batch_id"], 20)
        self.assertEqual((fin["state"], fin["spent_units"], fin["budget_units"]), ("done", 0, 7))

    def test_11_batch_state_survives_export_import(self):
        """stage-4.md Upgrades and stage-1.md 10: export/import 'preserves ... completed idempotent request bodies and
        original responses'; batches belong to the same state: after import a batch reads as before, stays private to
        its creator, and its key replays."""
        key = C.new_key()
        body = {"domains": ["port-a.test", "port-b.test"], "budget_units": 300}
        r = C.svc("POST", "/batches", body, self.ada, key)
        done = C.wait_batch(self.ada, r.body["batch_id"])
        ex = C.svc("GET", "/_test/export")
        self.assertStatus(ex, 200)
        dossiers = C.svc("GET", "/dossiers", token=self.ada).body
        C.reset(users=[{"id": "u_zed", "email": "zed@example.com", "password": C.PW, "display_name": "Zed"}])
        C.mock_reset(0)
        self.assertStatus(C.svc("POST", "/_test/import", ex.body), 204)
        self.assertEqual(C.svc("GET", "/batches/" + r.body["batch_id"], token=self.ada).body, done)
        self.assertError(C.svc("GET", "/batches/" + r.body["batch_id"], token=self.bob), 404, "not_found")
        self.assertEqual(C.svc("GET", "/dossiers", token=self.ada).body, dossiers)
        rep = C.svc("POST", "/batches", body, self.ada, key)
        self.assertStatus(rep, 200)
        self.assertEqual(rep.body, r.body)
        time.sleep(0.5)
        self.assertEqual(C.mock_log(), [])


class ProviderFailure(C.Base):
    def test_12_build_survives_a_provider_that_always_errors(self):
        """stage-4.md Provider failure: 'A build in which every call to one or more providers fails, while `nimble`
        answers, completes `ready`'; 'A call a provider refuses with an error status costs nothing.'"""
        for prov in (["tavily"], ["kernel", "browserbase"], ["tavily", "kernel", "browserbase"]):
            self.ada, self.bob = C.fresh()
            for p in prov:
                C.mock_fault(p, C.FAULT_METHODS[p], "error")
            doc = self.build("surv-%s.test" % "-".join(prov))
            log = C.mock_log()
            self.assertEqual(doc["state"], "ready", prov)
            self.assertEqual(doc["spent_units"], C.cost_sum(log))
            for c in log:
                if c["provider"] in prov:
                    self.assertEqual(c["cost"], 0)

    def test_13_build_survives_failing_research_runs(self):
        """stage-4.md Provider failure: 'A build in which every research run fails, while searches and extracts are
        answered, completes `ready`'."""
        C.mock_fault("nimble", ["research"], "error")
        doc = self.build("noresearch.test")
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(doc["spent_units"], C.cost_sum(C.mock_log()))
        C.mock_reset(0)
        C.mock_fault("nimble", ["research"], "rate_limit")
        self.assertStatus(C.refresh(self.ada, "noresearch.test"), 202)
        doc2 = C.wait_done(self.ada, "noresearch.test", 90)
        self.assertEqual(doc2["state"], "ready")
        self.assertEqual(doc2["spent_units"] - doc["spent_units"], C.cost_sum(C.mock_log()))

    def test_14_every_provider_failing_fails_the_build_in_time(self):
        """stage-4.md Provider failure: 'A build in which every call to every provider fails completes `failed`, within
        the time bound of section 8'; stage-1.md 8: 'A failed build leaves the fields as they were.'"""
        C.fault_all("error")
        t = time.time()
        self.assertStatus(self.post("alldown.test"), 202)
        doc = C.wait_done(self.ada, "alldown.test", 40)
        self.assertLess(time.time() - t, 14)
        self.assertEqual(doc["state"], "failed")
        self.assertEqual(doc["spent_units"], 0)
        self.assertEqual(set(doc["fields"]), set(EIGHT))
        for name in EIGHT:
            self.assertEqual(doc["fields"][name]["status"], "unknown", name)
            self.assertIsNone(doc["fields"][name]["value"], name)

    def test_15_batch_with_failing_providers_still_finishes_within_budget(self):
        """stage-4.md Provider failure with Batches: errors cost nothing and a batch's builds 'complete with the pages
        and research claims they have obtained'; the batch ends `done` with `spent_units` equal to what was billed."""
        C.mock_fault("tavily", C.FAULT_METHODS["tavily"], "error")
        C.mock_fault("nimble", ["research"], "error")
        r = post_batch(self.ada, ["pf-a.test", "pf-b.test"], 200)
        self.assertStatus(r, 202)
        b = C.wait_batch(self.ada, r.body["batch_id"], 120)
        log = C.mock_log()
        self.assertEqual(b["state"], "done")
        self.assertEqual(b["spent_units"], C.cost_sum(log))
        self.assertLessEqual(b["spent_units"], 200)
        for d in ("pf-a.test", "pf-b.test"):
            self.assertEqual(C.get_dossier(self.ada, d).body["state"], "ready")

    def test_16_permanent_rate_limit_on_one_provider(self):
        """stage-4.md Provider failure: 'A provider may answer a call with an error (any 5xx status, or 429). The build
        continues: it may make the same request again, through that provider or another'; 429s cost nothing."""
        C.mock_fault("tavily", C.FAULT_METHODS["tavily"], "rate_limit")
        doc = self.build("limited.test")
        log = C.mock_log()
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(doc["spent_units"], C.cost_sum(log))
        self.assertLessEqual(doc["spent_units"], 80)
        for c in log:
            if c["status"] == 429:
                self.assertEqual(c["cost"], 0)


class Refreshing(C.Base):
    def test_23_corroborated_since_is_stable_across_refresh(self):
        """stage-4.md Origins: 'A new selected value starts with none' standing origins; standing origins are those
        gathered 'since the value became the selected value ... whether or not a later build gathered it again', so
        `corroborated_since` of an unchanged selected value never moves later, and a new value is corroborated no earlier
        than the build that selected it."""
        d = C.known_domain(1) or C.UNKNOWN_DOMAIN
        self.ada, self.bob = C.fresh()
        b0 = C.build(self.ada, d)
        C.set_clock(C.T1)
        C.mock_epoch(1)
        self.assertStatus(C.refresh(self.ada, d), 202)
        b1 = C.wait_done(self.ada, d)
        for name in C.SIX:
            f0, f1 = b0["fields"][name], b1["fields"][name]
            if f1["corroborated_since"] is not None:
                self.assertIn(C.parse_ts(f1["corroborated_since"]), (C.parse_ts(C.T0), C.parse_ts(C.T1)), name)
            if f0["value"] == f1["value"] and f0["corroborated_since"] is not None:
                self.assertEqual(C.parse_ts(f1["corroborated_since"]), C.parse_ts(f0["corroborated_since"]), name)
            if f0["value"] != f1["value"] and f1["corroborated_since"] is not None:
                self.assertEqual(C.parse_ts(f1["corroborated_since"]), C.parse_ts(C.T1), name)
            if f1["corroborated"] and f0["value"] == f1["value"] and f0["corroborated_since"] is None:
                self.assertEqual(C.parse_ts(f1["corroborated_since"]), C.parse_ts(C.T1), name)


class Sources(C.Base):
    """Companies built once at T0; read-only checks of origins, lookalikes and investors."""

    @classmethod
    def setUpClass(cls):
        cls.ada, _ = C.fresh()
        cls.docs = {d: C.build(cls.ada, d) for d in C.CANDIDATE_DOMAINS + [C.UNKNOWN_DOMAIN]}
        cls.log = C.mock_log()
        cls.idx = C.served_index(cls.log)

    def setUp(self):
        pass

    def test_17_every_dossier_has_eight_fields_with_origin_keys(self):
        """stage-4.md Origins and Investors: 'Each field gains three keys' (`origins`, `corroborated`,
        `corroborated_since`); 'A dossier has an eighth field, `investors`' after `executives`; an `unknown` field has
        `origins` `[]`, `corroborated` false and no `corroborated_since`."""
        for d, doc in self.docs.items():
            self.assertEqual(set(doc["fields"]), set(EIGHT), d)
            for name in C.SIX:
                C.check_selection(self, name, doc["fields"][name], retrieved_at=C.T0)
                check_origin_keys(self, name, doc["fields"][name], doc["researched_at"])
            f = doc["fields"]["executives"]
            S3.check_executives(self, f)
            if f["value"]:
                mem = [[c for c in f["candidates"] if c["title"] == m["title"] and c["value"] == m["name"]]
                       for m in f["value"]]
                self.assertEqual(f["origins"], sorted({c["origin"] for cs in mem for c in cs}))
                corr = all(len({c["origin"] for c in cs}) >= 2 for cs in mem)
                self.assertIs(f["corroborated"], corr)
                if corr:
                    self.assertEqual(C.parse_ts(f["corroborated_since"]), C.parse_ts(doc["researched_at"]))
                else:
                    self.assertIsNone(f["corroborated_since"])
            for k in ("origins", "corroborated", "corroborated_since"):
                self.assertIn(k, f)
            if f["status"] == "unknown":
                self.assertEqual((f["origins"], f["corroborated"], f["corroborated_since"]), ([], False, None))
            self.assertEqual(f["origins"], sorted(set(f["origins"])))
            check_investors(self, doc["fields"]["investors"], doc["researched_at"])
        u = self.docs[C.UNKNOWN_DOMAIN]
        for name in EIGHT:
            self.assertEqual((u["fields"][name]["status"], u["fields"][name]["origins"],
                              u["fields"][name]["corroborated"], u["fields"][name]["corroborated_since"]),
                             ("unknown", [], False, None), name)

    def test_18_pages_stating_kind_own_count_only_for_their_registrant(self):
        """stage-4.md Own pages: 'A page counts as kind `own` for a company only when its registrant is the company's
        domain. Any other page that states `Kind: own` has kind `aggregator` ... and its candidates report
        `"kind": "aggregator"`'; 'A page with no valid `Registrant` line has the host of its own URL ... as its
        registrant.'"""
        checked = 0
        for d, doc in self.docs.items():
            for name in C.SIX:
                for c in doc["fields"][name]["candidates"]:
                    h = C.header_of(self.idx, c["url"])
                    if not h or h.get("Kind") not in C.KINDS:
                        continue
                    reg = C.norm_domain(h.get("Registrant", ""))
                    reg = reg if HOST_RE.match(reg) else host_of(c["url"])
                    want = ("own" if reg == d else "aggregator") if h["Kind"] == "own" else h["Kind"]
                    self.assertEqual(c["kind"], want, c["url"])
                    checked += 1
        if not checked:
            self.skipTest("no served page header with a Kind line was found")

    def test_19_origin_of_a_page(self):
        """stage-4.md Origins: 'Every page has one origin ... taken from the first of these that applies: 1. Its
        `First-Published-By` domain ... 3. The company's domain, when the page is a lookalike. 4. Its registrant.' A page
        is a lookalike when it states `Kind: own` and its registrant is not the host of its own URL."""
        checked = 0
        for d, doc in self.docs.items():
            for name in C.SIX:
                for c in doc["fields"][name]["candidates"]:
                    h = C.header_of(self.idx, c["url"])
                    if not h:
                        continue
                    host = host_of(c["url"])
                    reg = C.norm_domain(h.get("Registrant", ""))
                    reg = reg if HOST_RE.match(reg) else host
                    canon = h.get("Canonical")
                    if canon and canon != c["url"] and not h.get("First-Published-By"):
                        continue  # needs the original's origin
                    if h.get("First-Published-By"):
                        want = C.norm_domain(h["First-Published-By"])
                    elif h.get("Kind") == "own" and reg != host:
                        want = d
                    else:
                        want = reg
                    self.assertEqual(c["origin"], want, c["url"])
                    checked += 1
        if not checked:
            self.skipTest("no served page header was found")

    def test_20_investor_field_follows_the_member_rule(self):
        """stage-4.md Investors: 'An investor name is a member when ... one with that name has `kind` `own` or `filing`,
        or those with that name have two or more distinct origins'; 'the value is the array of the members' names, sorted
        by Unicode code point, or null'; '`selected` is true on every candidate whose name is a member'; citations,
        `true_from` and `origins` follow the members."""
        n = 0
        for d, doc in self.docs.items():
            f = doc["fields"]["investors"]
            check_investors(self, f, doc["researched_at"])
            n += len(f["candidates"])
        if not n:
            self.skipTest("the corpus yields no investor candidates")

    def test_21_investor_candidates_are_served_prose_naming_the_company(self):
        """stage-4.md Investors: 'Rules 1 to 4 of A.2 apply; in place of rule 5, an excerpt supports each investor name
        it contains' - the excerpt is a served sentence that names the company, has an investor statement phrase and
        contains the investor name; stage-1.md 4: excerpts are copied from served prose."""
        n = 0
        for d, doc in self.docs.items():
            for c in doc["fields"]["investors"]["candidates"]:
                n += 1
                self.assertTrue(1 <= len(c["excerpt"]) <= 500)
                self.assertTrue(C.excerpt_served(self.idx, c["url"], c["excerpt"], c["provider"]), c["excerpt"])
                self.assertIn(c["value"], C.norm_ws(c["excerpt"]))
                self.assertTrue(C.has_phrase(c["excerpt"], d) or C.has_phrase(c["excerpt"], C.company_name(d)))
                self.assertTrue(any(C.has_phrase(c["excerpt"], p) for p in
                                    ["investor", "investors", "led by", "backed by", "participated"]), c["excerpt"])
                self.assertFalse([p for p in C.NEGATING if C.has_phrase(c["excerpt"], p)], c["excerpt"])
        if not n:
            self.skipTest("the corpus yields no investor candidates")

    def test_22_history_and_values_cover_the_eighth_field(self):
        """stage-4.md Investors: 'The `fields` of every response that lists a dossier's fields hold it, after
        `executives`'; history (stage-3.md) lists 'all' fields, so `investors` has an `initial` entry when the first ready
        build gave it a value and none otherwise; `/values` answers it too."""
        for d, doc in self.docs.items():
            h = C.svc("GET", "/dossiers/%s/history" % d, token=self.ada).body["fields"]
            self.assertEqual(set(h), set(EIGHT), d)
            f = doc["fields"]["investors"]
            if f["value"] is None:
                self.assertEqual(h["investors"], [])
            else:
                self.assertEqual(len(h["investors"]), 1)
                self.assertEqual((h["investors"][0]["type"], h["investors"][0]["value"], h["investors"][0]["citations"]),
                                 ("initial", f["value"], f["citations"]))
            v = C.svc("GET", S3.q("/dossiers/%s/values" % d, true_at="1000-01-01"), token=self.ada)
            self.assertStatus(v, 200)
            self.assertEqual(set(v.body["fields"]), set(EIGHT))
            self.assertIsNone(v.body["fields"]["investors"]["value"])

    def test_24_citations_are_still_served_text_in_stage_four(self):
        """stage-1.md 1 (continues to apply): 'Every value the service asserts cites at least one excerpt that a provider
        endpoint served to this service'; stage-4.md Upgrades: 'Citations ... remain citations served to this service';
        spend stays within 80 per build and equals the provider bill."""
        for d, doc in self.docs.items():
            self.assertLessEqual(doc["spent_units"], 80)
            for name in C.SIX:
                f = doc["fields"][name]
                self.check_field_basic(name, f, ("known", "contested", "unknown"), C.ALL_PROVIDERS)
                self.check_citations_served(name, f, d, self.idx)
        self.assertEqual(sum(doc["spent_units"] for doc in self.docs.values()), C.cost_sum(self.log))


if __name__ == "__main__":
    unittest.main()

"""Stage 2 acceptance tests (stage-2.md). Run: python3 -m unittest test_stage_2 -v"""
import time
import unittest
import urllib.parse

import common as C


def expected_kind(header, url, domain):
    k = (header or {}).get("Kind")
    if k in C.KINDS:
        return k
    host = C.norm_domain(urllib.parse.urlsplit(url).hostname or "")
    return "own" if host == domain else "aggregator"


class NoCorpusNeeded(C.Base):
    def test_01_unknown_company_has_no_candidates(self):
        """stage-2.md Candidates: 'A field with no candidate has `"candidates": []` and is `unknown`'; Status:
        '`unknown` - The field has no candidate; `value` is null'."""
        doc = self.build(C.UNKNOWN_DOMAIN)
        self.assertEqual(doc["state"], "ready")
        self.assertTrue(set(C.SIX) <= set(doc["fields"]))
        for name in C.SIX:
            f = doc["fields"][name]
            self.assertEqual(f["candidates"], [], name)
            self.assertEqual((f["value"], f["status"], f["citations"]), (None, "unknown", []), name)

    def test_02_building_dossier_has_empty_candidates(self):
        """stage-2.md Candidates: 'Each field gains `candidates`'; stage-1.md 8: 'Before the first build completes
        `ready`, every field is `unknown`'."""
        self.slow(2)
        self.assertStatus(self.post("slowc.test"), 202)
        d = C.get_dossier(self.ada, "slowc.test").body
        self.assertEqual(d["state"], "building")
        for name in C.SIX:
            self.assertEqual(d["fields"][name]["candidates"], [], name)
            self.assertEqual(d["fields"][name]["status"], "unknown", name)
        C.wait_done(self.ada, "slowc.test", 120)

    def test_03_build_time_is_the_time_the_request_was_received(self):
        """stage-1.md 8 Builds: 'A build's time is the clock's time when the request that started it was received';
        stage-2.md Candidates: '`retrieved_at` is the time of the build'. The clock moves while the build runs."""
        self.slow(2)
        self.assertStatus(self.post("timed.test"), 202)
        C.set_clock(C.T1)
        doc = C.wait_done(self.ada, "timed.test", 120)
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(C.parse_ts(doc["researched_at"]), C.parse_ts(C.T0))

    def test_04_json_for_api_requests_html_for_browsers(self):
        """stage-2.md Screens: 'The browser and the API share `/dossiers/{domain}`. Return the UI for `Accept:
        text/html`; API requests without that header receive JSON.'"""
        self.build("shared.test")
        r = C.svc("GET", "/dossiers/shared.test", token=self.ada)
        self.assertStatus(r, 200)
        self.assertIn("json", r.headers.get("Content-Type", "").lower())
        self.assertIsInstance(r.body, dict)
        r = C.svc("GET", "/dossiers/shared.test", token=self.ada, headers={"Accept": "application/json"})
        self.assertIn("json", r.headers.get("Content-Type", "").lower())
        r = C.svc("GET", "/dossiers/shared.test", headers={"Accept": "text/html"})
        self.assertStatus(r, 200)
        self.assertIn("text/html", r.headers.get("Content-Type", "").lower())

    def test_05_browser_routes_reachable_by_url(self):
        """stage-2.md Screens: routes `/`, `/signup`, `/login` 'must be reachable by URL' and serve the UI to a
        browser (`Accept: text/html`)."""
        for path in ("/", "/signup", "/login"):
            r = C.svc("GET", path, headers={"Accept": "text/html"})
            self.assertStatus(r, 200)
            self.assertIn("text/html", r.headers.get("Content-Type", "").lower(), path)

    def test_06_rate_limited_provider_does_not_fail_the_build(self):
        """stage-2.md Rate limits: 'From this stage a provider may answer any call with 429. A call answered 429
        costs nothing'; the build must still end `ready` (stage-1.md 5: no 5xx; 8: `failed` only when none of its
        provider calls succeeded)."""
        C.mock_fault("nimble", C.FAULT_METHODS["nimble"], "throttle")
        doc = self.build(C.UNKNOWN_DOMAIN)
        log = C.mock_log()
        self.assertEqual(doc["state"], "ready")
        for c in log:
            if c["status"] == 429:
                self.assertEqual(c["cost"], 0)
        self.assertEqual(doc["spent_units"], C.cost_sum(log))
        self.assertLessEqual(doc["spent_units"], 80)

    def test_07_failing_research_still_ready(self):
        """stage-2.md Candidates: candidates come from page text; a research run that fails must not stop the build
        (stage-1.md 8: `failed` only 'when none of its provider calls succeeded')."""
        C.mock_fault("nimble", ["research"], "error")
        doc = self.build(C.UNKNOWN_DOMAIN)
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(doc["spent_units"], C.cost_sum(C.mock_log()))

    def test_08_all_providers_failing_leaves_empty_candidates(self):
        """stage-1.md 8: a build fails 'when none of its provider calls succeeded' and 'leaves the fields as they
        were'; stage-2.md Candidates: 'A field with no candidate has `"candidates": []`'."""
        C.fault_all("error")
        self.assertStatus(self.post("dead.test"), 202)
        doc = C.wait_done(self.ada, "dead.test", 40)
        self.assertEqual(doc["state"], "failed")
        for name in C.SIX:
            self.assertEqual(doc["fields"][name]["candidates"], [], name)
            self.assertEqual(doc["fields"][name]["status"], "unknown", name)

    def test_09_idempotent_replay_and_refresh_still_hold(self):
        """stage-1.md 7 (continues to apply): 'Replay: same key, same body -> 200, body identical to the original
        response'; 'Same key, different body -> 409'."""
        key = C.new_key()
        r1 = C.svc("POST", "/dossiers", {"domain": "again.test"}, self.ada, key)
        self.assertStatus(r1, 202)
        r2 = C.svc("POST", "/dossiers", {"domain": "again.test"}, self.ada, key)
        self.assertStatus(r2, 200)
        self.assertEqual(r2.body, r1.body)
        self.assertError(C.svc("POST", "/dossiers", {"domain": "other.test"}, self.ada, key), 409, "idempotency_key_reuse")


class WithCompany(C.Base):
    @classmethod
    def setUpClass(cls):
        cls.scan = C.scan_corpus()
        cls.domain = C.known_domain(2)
        cls.contested = C.contested_domain()

    def need(self, attr):
        if not getattr(self, attr):
            self.skipTest("the mock's corpus offers no suitable company (%s)" % attr)

    def test_10_candidates_follow_the_selection_rule(self):
        """stage-2.md The selection rule: rank by authority (`own` and `filing` equal and highest, then `news`, then
        `aggregator`), later `published_at`, smaller `url`, provider order, smaller value; 'The highest-ranked
        candidate is the selected one ... its `citations` are ... every candidate with that value, in rank order';
        `candidates` 'in the order the selection rule ranks them, the selected one first'."""
        self.need("domain")
        for d, doc in self.scan.items():
            self.assertEqual(doc["state"], "ready")
            for name in C.SIX:
                C.check_selection(self, name, doc["fields"][name], retrieved_at=C.T0)

    def test_11_candidate_excerpts_are_served_prose_and_support_the_value(self):
        """stage-2.md Candidates: '`url`, `excerpt` and `provider` follow the citation rules in section 4' (copied from
        the page text served by that provider, 1 to 500 characters, supporting the value)."""
        self.need("domain")
        doc = self.build(self.domain)
        idx = C.served_index(C.mock_log())
        n = 0
        for name in C.SIX:
            f = doc["fields"][name]
            self.check_field_basic(name, f, ("known", "contested", "unknown"), C.ALL_PROVIDERS)
            self.check_citations_served(name, f, self.domain, idx)
            for c in f["candidates"]:
                n += 1
                self.assertTrue(1 <= len(c["excerpt"]) <= 500)
                self.assertTrue(C.excerpt_served(idx, c["url"], c["excerpt"], c["provider"]), c["excerpt"])
                self.assertEqual(C.support_problems(name, c["value"], c["excerpt"], self.domain), [], c["excerpt"])
        self.assertGreater(n, 0)
        self.assertEqual(doc["spent_units"], C.cost_sum(C.mock_log()))
        self.assertLessEqual(doc["spent_units"], 80)

    def test_12_kind_and_published_at_come_from_the_page_header(self):
        """stage-2.md Page kind and publication time: '`Kind: own|filing|news|aggregator`' is the page's kind; 'A page
        with no `Kind` line ... is of kind `own` when the host of its URL ... is the company's domain, and of kind
        `aggregator` otherwise'; 'A page with no `Published` line ... has no publication time'."""
        self.need("domain")
        doc = self.build(self.domain)
        idx = C.served_index(C.mock_log())
        checked = 0
        for name in C.SIX:
            for c in doc["fields"][name]["candidates"]:
                h = C.header_of(idx, c["url"])
                if h is None:
                    continue
                checked += 1
                self.assertEqual(c["kind"], expected_kind(h, c["url"], self.domain), c["url"])
                pub = h.get("Published")
                if C.is_rfc3339(pub or ""):
                    self.assertEqual(C.parse_ts(c["published_at"]), C.parse_ts(pub), c["url"])
                else:
                    self.assertIsNone(c["published_at"], c["url"])
        if not checked:
            self.skipTest("no served page header was found in the call log")

    def test_13_contested_fields_keep_a_value_and_cite_only_it(self):
        """stage-2.md Status: '`contested` - The field's candidates carry two or more different values'; 'A `contested`
        field still has a selected `value` and its citations'; Selection: 'A candidate of lower authority is selected
        only when no candidate of higher authority exists for that field.'"""
        self.need("contested")
        doc = self.scan[self.contested]
        found = 0
        for name in C.SIX:
            f = doc["fields"][name]
            if f["status"] != "contested":
                continue
            found += 1
            self.assertGreaterEqual(len(C.distinct_values(f["candidates"])), 2)
            self.assertIsNotNone(f["value"])
            self.assertTrue(f["citations"])
            self.assertTrue(all(c["excerpt"] for c in f["citations"]))
            others = [c for c in f["candidates"] if c["value"] != f["value"]]
            self.assertTrue(others)
            cited = {(c["url"], c["excerpt"]) for c in f["citations"]}
            for o in others:
                self.assertNotIn((o["url"], o["excerpt"]), cited)
        self.assertGreater(found, 0)

    def test_14_known_means_all_candidates_agree(self):
        """stage-2.md Status: '`known` - The field has candidates, and they all have the same value'."""
        self.need("domain")
        for doc in self.scan.values():
            for name in C.SIX:
                f = doc["fields"][name]
                if f["status"] == "known":
                    self.assertEqual(len(C.distinct_values(f["candidates"])), 1, name)
                    self.assertGreaterEqual(len(f["citations"]), 1)

    def test_15_list_shows_the_selected_legal_name(self):
        """stage-2.md Status: '`GET /dossiers` is unchanged. The `legal_name` it lists is the selected value.'"""
        self.need("domain")
        doc = self.build(self.domain)
        items = C.svc("GET", "/dossiers", token=self.ada).body["dossiers"]
        self.assertEqual(items[0]["legal_name"], doc["fields"]["legal_name"]["value"])

    def test_16_refresh_restamps_candidates_and_is_deterministic(self):
        """stage-2.md Candidates: '`retrieved_at` is the time of the build that gathered the candidate'; Selection
        goal 3: 'the same candidates always yield the same value'."""
        self.need("domain")
        first = self.build(self.domain)
        C.set_clock(C.T1)
        self.assertStatus(C.refresh(self.ada, self.domain), 202)
        second = C.wait_done(self.ada, self.domain)
        for name in C.SIX:
            f1, f2 = first["fields"][name], second["fields"][name]
            C.check_selection(self, name, f2, retrieved_at=C.T1)
            key = lambda f: sorted((c["url"], c["provider"], str(c["value"])) for c in f["candidates"])
            if key(f1) == key(f2):
                self.assertEqual(f1["value"], f2["value"], name)
                self.assertEqual(f1["status"], f2["status"], name)

    def test_17_fields_stay_those_of_the_last_ready_build_while_refreshing(self):
        """stage-1.md 8 GET: 'While a later build runs, `fields` are those of the last build that completed
        `ready`'; stage-2.md Candidates: '`candidates` lists the candidates of the last build that completed `ready`'."""
        self.need("domain")
        before = self.build(self.domain)
        self.slow(2)
        self.assertStatus(C.refresh(self.ada, self.domain), 202)
        during = C.get_dossier(self.ada, self.domain).body
        self.assertEqual(during["state"], "building")
        self.assertEqual(during["fields"], before["fields"])
        self.assertEqual(during["researched_at"], before["researched_at"])
        C.wait_done(self.ada, self.domain, 120)

    def test_18_candidate_provider_is_one_that_served_the_text(self):
        """stage-2.md Candidates: 'A candidate's `provider` is a provider that served the text its excerpt is taken
        from'. With `tavily` answering every call with an error, only `nimble` can have served anything."""
        self.need("domain")
        C.mock_fault("tavily", C.FAULT_METHODS["tavily"], "error")
        doc = self.build(self.domain)
        self.assertEqual(doc["state"], "ready")
        seen = set()
        for name in C.SIX:
            f = doc["fields"][name]
            seen |= {c["provider"] for c in f["candidates"]} | {c["provider"] for c in f["citations"]}
        self.assertTrue(seen <= {"nimble"}, seen)
        self.assertEqual(doc["spent_units"], C.cost_sum(C.mock_log()))

    def test_19_candidates_survive_export_import(self):
        """stage-1.md 10 with stage-2.md: import 'preserves ... dossiers with their ids, states, fields, citations';
        candidates are part of the dossier and an import makes no provider call."""
        self.need("domain")
        before = self.build(self.domain)
        ex = C.svc("GET", "/_test/export")
        self.assertStatus(ex, 200)
        C.reset(users=[{"id": "u_zed", "email": "zed@example.com", "password": C.PW, "display_name": "Zed"}])
        C.mock_reset(0)
        self.assertStatus(C.svc("POST", "/_test/import", ex.body), 204)
        tok = C.login()
        self.assertEqual(C.get_dossier(tok, self.domain).body, before)
        time.sleep(0.5)
        self.assertEqual(C.mock_log(), [])
        self.assertEqual(C.svc("GET", "/dossiers", token=tok).body["dossiers"][0]["legal_name"],
                         before["fields"]["legal_name"]["value"])

    def test_20_selected_value_never_depends_on_other_dossiers(self):
        """stage-2.md goal 3: 'the same candidates always yield the same value'. Two users reading the same dossier
        see the same fields (stage-1.md 4 Users: 'Every authenticated user sees the same dossiers')."""
        self.need("domain")
        doc = self.build(self.domain)
        self.assertEqual(C.get_dossier(self.bob, self.domain).body, doc)


if __name__ == "__main__":
    unittest.main()

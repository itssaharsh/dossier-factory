"""Stage 1 acceptance tests (stage-1.md). Run: python3 -m unittest test_stage_1 -v"""
import time
import unittest

import common as C


class Platform(C.Base):
    def test_01_health(self):
        """stage-1.md 3.2 Health: `GET /health -> 200 {"status": "ok"}`."""
        r = C.svc("GET", "/health")
        self.assertStatus(r, 200)
        self.assertEqual(r.body, {"status": "ok"})

    def test_02_reset_replaces_all_state(self):
        """stage-1.md 3.3 Reset: 'subsequent requests must see only that fixture: no users other than the seeded
        ones, no dossiers and no stored idempotent responses'; 6 Authentication: seeded user_id is the fixture id."""
        r = C.svc("POST", "/auth/signup", {"email": "carol@example.com", "password": C.PW, "display_name": "Carol"})
        self.assertStatus(r, 201)
        key = C.new_key()
        self.assertStatus(self.post("kept.test", key), 202)
        C.reset()
        r = C.svc("POST", "/auth/login", {"email": "carol@example.com", "password": C.PW})
        self.assertError(r, 401, "unauthenticated")
        r = C.svc("POST", "/auth/login", {"email": "ada@example.com", "password": C.PW})
        self.assertStatus(r, 200)
        self.assertEqual(r.body["user_id"], "u_ada")
        self.assertEqual(r.body["display_name"], "Ada")
        tok = r.body["token"]
        self.assertEqual(C.svc("GET", "/dossiers", token=tok).body["dossiers"], [])
        self.assertError(C.get_dossier(tok, "kept.test"), 404, "not_found")
        # the key used before the reset is a first use again
        self.assertStatus(C.post_dossier(tok, "kept.test", key), 202)

    def test_03_reset_duplicate_email_rejected_and_changes_nothing(self):
        """stage-1.md 4 Fixture format: 'A fixture with two users sharing an email is a reset error: 422
        `validation_failed`, changing nothing.'"""
        self.assertStatus(self.post("stays.test"), 202)
        users = [dict(C.USERS[0]), dict(C.USERS[1], id="u_bob2", email="ada@example.com")]
        r = C.svc("POST", "/_test/reset", {"now": C.T0, "users": users})
        self.assertError(r, 422, "validation_failed")
        self.assertStatus(C.get_dossier(self.ada, "stays.test"), 200)
        self.assertStatus(C.svc("POST", "/auth/login", {"email": "bob@example.com", "password": C.PW}), 200)

    def test_04_clock_moves_forward_only_and_stamps_builds(self):
        """stage-1.md 3.4 Clock: 'A `now` earlier than the clock's current time is 422 `validation_failed` and
        changes nothing'; 'Every timestamp the service records or returns is read from this clock.'"""
        C.set_clock(C.T1)
        r = C.svc("POST", "/_test/clock", {"now": C.T0})
        self.assertError(r, 422, "validation_failed")
        r = C.svc("POST", "/_test/clock", {"now": "2026-04-02T09:00:00"})  # no explicit offset
        self.assertError(r, 422, "validation_failed")
        r = C.svc("POST", "/_test/clock", {"now": "yesterday"})
        self.assertError(r, 422, "validation_failed")
        doc = self.build("clocked.test")
        self.assertEqual(C.parse_ts(doc["researched_at"]), C.parse_ts(C.T1))
        # an equal time is not earlier
        C.set_clock(C.T1)


class Auth(C.Base):
    def test_05_signup_shape_duplicate_and_token(self):
        """stage-1.md 6: `POST /auth/signup -> 201 { "user_id", "display_name", "token" }`; 'Email already
        registered -> 409 `email_taken`'."""
        body = {"email": "dora@example.com", "password": "12345678", "display_name": "Dora"}
        r = C.svc("POST", "/auth/signup", body)
        self.assertStatus(r, 201)
        self.assertEqual(set(r.body), {"user_id", "display_name", "token"})
        self.assertEqual(r.body["display_name"], "Dora")
        self.assertLessEqual(len(r.body["user_id"]), 64)
        self.assertStatus(C.svc("GET", "/dossiers", token=r.body["token"]), 200)
        self.assertError(C.svc("POST", "/auth/signup", body), 409, "email_taken")
        # a seeded email is taken as well
        r = C.svc("POST", "/auth/signup", {"email": "ada@example.com", "password": C.PW, "display_name": "X"})
        self.assertError(r, 409, "email_taken")

    def test_06_signup_validation_and_types(self):
        """stage-1.md 6 table: password shorter than 8 -> 422; email not `local@domain` -> 422; display_name
        empty or longer than 100 -> 422; 5: wrong JSON type or unparseable body -> 400 `malformed_request`."""
        ok = {"email": "e1@example.com", "password": "12345678", "display_name": "N"}
        cases = [
            dict(ok, password="1234567"),
            dict(ok, email="not-an-email"),
            dict(ok, email="a@"),
            dict(ok, email="@example.com"),
            dict(ok, display_name=""),
            dict(ok, display_name="x" * 101),
        ]
        for i, b in enumerate(cases):
            self.assertError(C.svc("POST", "/auth/signup", b), 422, "validation_failed")
        self.assertError(C.svc("POST", "/auth/signup", {k: v for k, v in ok.items() if k != "password"}), 422, "validation_failed")
        self.assertStatus(C.svc("POST", "/auth/signup", dict(ok, display_name="x" * 100, extra="ignored")), 201)
        self.assertError(C.svc("POST", "/auth/signup", dict(ok, email=12345)), 400, "malformed_request")
        self.assertError(C.svc("POST", "/auth/signup", dict(ok, password=12345678)), 400, "malformed_request")
        self.assertError(C.svc("POST", "/auth/signup", raw="{not json"), 400, "malformed_request")

    def test_07_login_failures_and_multiple_tokens(self):
        """stage-1.md 6: 'Wrong password or unknown email on login -> 401 `unauthenticated`'; 'An account may have
        multiple valid tokens and concurrent sessions.'"""
        self.assertError(C.svc("POST", "/auth/login", {"email": "ada@example.com", "password": "wrong password"}), 401, "unauthenticated")
        self.assertError(C.svc("POST", "/auth/login", {"email": "nobody@example.com", "password": C.PW}), 401, "unauthenticated")
        t1 = C.login()
        t2 = C.login()
        self.assertNotEqual(t1, t2)
        for t in (t1, t2, self.ada):
            self.assertStatus(C.svc("GET", "/dossiers", token=t), 200)

    def test_08_bearer_token_edge_cases(self):
        """stage-1.md 6: 'A request to such an endpoint that lacks a valid token is 401 `unauthenticated`, even when
        it also lacks a required `Idempotency-Key`.'"""
        for h in [None, "Bearer", "Bearer ", "Bearer not-a-token", "Basic " + self.ada, self.ada, "bearer"]:
            hdr = {"Authorization": h} if h is not None else {}
            r = C.svc("GET", "/dossiers", headers=hdr)
            self.assertError(r, 401, "unauthenticated")
        r = C.svc("POST", "/dossiers", {"domain": "x.test"})  # no token, no key
        self.assertError(r, 401, "unauthenticated")
        r = C.svc("POST", "/dossiers/x.test/refresh")
        self.assertError(r, 401, "unauthenticated")
        self.assertError(C.svc("GET", "/dossiers/x.test"), 401, "unauthenticated")


class Dossiers(C.Base):
    def test_09_idempotency_key_required_and_bounded(self):
        """stage-1.md 7 table: 'Header absent or empty -> 400 `missing_idempotency_key`'; 5 Shared ranges:
        'Idempotency-Key 1 to 255 characters, otherwise 422 `validation_failed`'."""
        self.assertError(C.svc("POST", "/dossiers", {"domain": "k.test"}, self.ada), 400, "missing_idempotency_key")
        self.assertError(C.svc("POST", "/dossiers", {"domain": "k.test"}, self.ada, key=""), 400, "missing_idempotency_key")
        self.assertError(C.svc("POST", "/dossiers", {"domain": "k.test"}, self.ada, key="k" * 256), 422, "validation_failed")
        self.assertStatus(C.svc("POST", "/dossiers", {"domain": "k.test"}, self.ada, key="k" * 255), 202)
        self.assertStatus(C.svc("POST", "/dossiers", {"domain": "k2.test"}, self.ada, key="1"), 202)

    def test_10_invalid_domains_and_types(self):
        """stage-1.md 4 Domains: the normalised domain must be 'two or more labels ... each label 1 to 63 characters
        of a-z, 0-9 and -, not starting or ending with -, 253 or fewer in total. Anything else, including a URL with a
        scheme or a path, is 422'; 8 POST /dossiers: 'domain missing -> 422'; 5: wrong JSON type -> 400."""
        bad = ["", "   ", "localhost", "www.test", "http://acme.test", "acme.test/path", "-a.test", "a-.test",
               "a b.test", "acme_x.test", "a..test", ".test", "acme.test..", "a" * 64 + ".test",
               ".".join(["a" * 60] * 5) + ".test", "acme.test:8080", "ac me.test", "acme.te$t"]
        for d in bad:
            r = self.post(d)
            self.assertError(r, 422, "validation_failed")
        self.assertError(C.svc("POST", "/dossiers", {}, self.ada, C.new_key()), 422, "validation_failed")
        self.assertError(C.svc("POST", "/dossiers", {"domain": 123}, self.ada, C.new_key()), 400, "malformed_request")
        self.assertError(C.svc("POST", "/dossiers", raw="{oops", token=self.ada, key=C.new_key()), 400, "malformed_request")
        self.assertEqual(C.svc("GET", "/dossiers", token=self.ada).body["dossiers"], [])
        # 63-character label and a 253-character name are valid
        self.assertStatus(self.post("a" * 63 + ".test"), 202)
        long = ".".join(["a" * 61] * 4) + ".bc"  # 61*4 + 4 dots-ish = 251 chars
        self.assertLessEqual(len(long), 253)
        self.assertStatus(self.post(long), 202)

    def test_11_domain_normalisation(self):
        """stage-1.md 4 Domains: 'surrounding whitespace removed, lowercased, one trailing `.` removed, and one
        leading `www.` removed ... `Acme-Robotics.TEST.`, `www.acme-robotics.test` and `acme-robotics.test` name the
        same company and the same dossier. Responses always carry the normalised domain.'"""
        r = self.post("  WWW.Acme-Robotics.TEST.  ")
        self.assertStatus(r, 202)
        self.assertEqual(r.body["domain"], "acme-robotics.test")
        did = r.body["dossier_id"]
        for d in ("Acme-Robotics.TEST.", "www.acme-robotics.test", "acme-robotics.test"):
            r2 = self.post(d)
            self.assertStatus(r2, 200)
            self.assertEqual(r2.body["dossier_id"], did)
            self.assertEqual(r2.body["domain"], "acme-robotics.test")
            r3 = C.get_dossier(self.ada, d)
            self.assertStatus(r3, 200)
            self.assertEqual(r3.body["dossier_id"], did)
            self.assertEqual(r3.body["domain"], "acme-robotics.test")
        # only one leading `www.` is removed
        r = self.post("www.www.double.test")
        self.assertStatus(r, 202)
        self.assertEqual(r.body["domain"], "www.double.test")
        self.assertEqual(len(C.svc("GET", "/dossiers", token=self.ada).body["dossiers"]), 2)

    def test_12_existing_dossier_200_and_unknown_404(self):
        """stage-1.md 8 POST /dossiers: 'When a dossier already exists ... starts no build and returns 200'; GET and
        refresh of a missing dossier: 404 `not_found`."""
        doc = self.build("exists.test")
        n = len(C.mock_log())
        r = self.post("exists.test")
        self.assertStatus(r, 200)
        self.assertEqual(r.body, {"dossier_id": doc["dossier_id"], "domain": "exists.test", "state": doc["state"]})
        time.sleep(1.0)
        self.assertEqual(len(C.mock_log()), n, "a second build was started")
        self.assertError(C.get_dossier(self.ada, "missing.test"), 404, "not_found")
        self.assertError(C.refresh(self.ada, "missing.test"), 404, "not_found")

    def test_13_building_state_shape_and_refresh_while_building(self):
        """stage-1.md 8 GET: 'Before the first build completes `ready`, every field is `unknown`'; 'researched_at is
        ... null'; refresh: 'A refresh received while a build is running starts no second build and returns 202 with
        the same body'; Builds: 'A dossier has at most one build running at a time.'"""
        self.slow(2)
        r = self.post("slow.test")
        self.assertStatus(r, 202)
        self.assertEqual(r.body["state"], "building")
        self.assertEqual(set(r.body), {"dossier_id", "domain", "state"})
        g = C.get_dossier(self.ada, "slow.test")
        self.assertStatus(g, 200)
        d = g.body
        self.assertEqual(d["state"], "building")
        self.assertIsNone(d["researched_at"])
        self.assertEqual(set(d["fields"]), set(C.SIX))
        for name in C.SIX:
            self.assertEqual(d["fields"][name], {"value": None, "status": "unknown", "citations": []})
        r2 = C.refresh(self.ada, "slow.test")
        self.assertStatus(r2, 202)
        self.assertEqual(r2.body, r.body)
        doc = C.wait_done(self.ada, "slow.test", 120)
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(len(C.ok_domain_searches(C.mock_log(), "slow.test")), 1)

    def test_14_reset_during_build_leaves_no_trace(self):
        """stage-1.md 3.3: 'A build still running when reset is called must not change the state that follows the
        reset.'"""
        self.slow(3)
        self.assertStatus(self.post("ghost.test"), 202)
        C.reset()
        C.mock_reset(0)  # clears the delay so the orphaned build can finish quickly
        tok = C.login()
        time.sleep(6)
        C.wait_quiet(3.0, 60.0)
        self.assertError(C.get_dossier(tok, "ghost.test"), 404, "not_found")
        self.assertEqual(C.svc("GET", "/dossiers", token=tok).body["dossiers"], [])

    def test_15_replay_returns_original_response_without_provider_calls(self):
        """stage-1.md 7: 'Replay: same key, same body -> 200, body identical to the original response'; 'A
        successful replay returns the original response, even after the dossier has changed. It starts no build and
        makes no provider call'; unknown fields play no part in the comparison."""
        key = C.new_key()
        r1 = C.svc("POST", "/dossiers", {"domain": "replay.test"}, self.ada, key)
        self.assertStatus(r1, 202)
        C.wait_done(self.ada, "replay.test")
        n = len(C.mock_log())
        r2 = C.svc("POST", "/dossiers", {"domain": "replay.test"}, self.ada, key)
        self.assertStatus(r2, 200)
        self.assertEqual(r2.body, r1.body)
        self.assertEqual(r2.body["state"], "building")  # original response, although the dossier is ready now
        r3 = C.svc("POST", "/dossiers", {"extra": [1, 2], "domain": "replay.test", "more": None}, self.ada, key)
        self.assertStatus(r3, 200)
        self.assertEqual(r3.body, r1.body)
        # reads make no provider call either
        C.svc("GET", "/dossiers", token=self.ada)
        C.get_dossier(self.ada, "replay.test")
        time.sleep(0.5)
        self.assertEqual(len(C.mock_log()), n)

    def test_16_key_reuse_conflicts_and_scoping(self):
        """stage-1.md 7: 'Same key, different body -> 409 `idempotency_key_reuse`'; 'Acme-Robotics.test and
        acme-robotics.test in a path or body are different requests'; 'The same key with the same body on a different
        path is a different request'; the key is 'scoped to the authenticated user'."""
        key = C.new_key()
        self.assertStatus(C.svc("POST", "/dossiers", {"domain": "one.test"}, self.ada, key), 202)
        self.assertError(C.svc("POST", "/dossiers", {"domain": "two.test"}, self.ada, key), 409, "idempotency_key_reuse")
        self.assertError(C.svc("POST", "/dossiers", {"domain": "One.test"}, self.ada, key), 409, "idempotency_key_reuse")
        # different path, same key: succeeds normally
        r = C.svc("POST", "/dossiers/one.test/refresh", None, self.ada, key)
        self.assertStatus(r, 202)
        # another user may use the same key string for a different request
        r = C.svc("POST", "/dossiers", {"domain": "three.test"}, self.bob, key)
        self.assertStatus(r, 202)
        self.assertError(C.svc("POST", "/dossiers", {"domain": "four.test"}, self.bob, key), 409, "idempotency_key_reuse")

    def test_17_failed_requests_free_the_key_and_claimed_key_beats_validation(self):
        """stage-1.md 7: 'Key reused after the original request failed with 4xx -> Treated as a first use'; 'an
        already claimed key is resolved before field validation. Thus changing a successful request to an invalid
        body with the same key still returns 409 `idempotency_key_reuse`.'"""
        key = C.new_key()
        self.assertError(C.svc("POST", "/dossiers", {"domain": "bad domain"}, self.ada, key), 422, "validation_failed")
        self.assertStatus(C.svc("POST", "/dossiers", {"domain": "good.test"}, self.ada, key), 202)
        self.assertError(C.svc("POST", "/dossiers", {"domain": "not a domain"}, self.ada, key), 409, "idempotency_key_reuse")
        self.assertError(C.svc("POST", "/dossiers", {}, self.ada, key), 409, "idempotency_key_reuse")
        key2 = C.new_key()
        self.assertError(C.svc("POST", "/dossiers/nothere.test/refresh", None, self.ada, key2), 404, "not_found")
        self.assertStatus(C.svc("POST", "/dossiers", {"domain": "nothere.test"}, self.ada, key2), 202)

    def test_18_refresh_idempotency_and_body_ignored(self):
        """stage-1.md 7: '`POST /dossiers/{domain}/refresh` takes no body; any body sent to it is ignored and plays
        no part in deciding a replay'; 8 refresh: 202 `{ dossier_id, domain, state: building }`."""
        doc = self.build("refr.test")
        key = C.new_key()
        r1 = C.svc("POST", "/dossiers/refr.test/refresh", None, self.ada, key)
        self.assertStatus(r1, 202)
        self.assertEqual(r1.body, {"dossier_id": doc["dossier_id"], "domain": "refr.test", "state": "building"})
        C.wait_done(self.ada, "refr.test")
        n = len(C.mock_log())
        r2 = C.svc("POST", "/dossiers/refr.test/refresh", {"anything": 1}, self.ada, key)
        self.assertStatus(r2, 200)
        self.assertEqual(r2.body, r1.body)
        time.sleep(0.5)
        self.assertEqual(len(C.mock_log()), n, "a replay made provider calls")
        self.assertError(C.svc("POST", "/dossiers/refr.test/refresh", None, self.ada), 400, "missing_idempotency_key")
        self.assertError(C.svc("POST", "/dossiers/refr.test/refresh", None, self.ada, key=""), 400, "missing_idempotency_key")
        self.assertError(C.svc("POST", "/dossiers/refr.test/refresh", None, self.ada, key="k" * 256), 422, "validation_failed")

    def test_19_concurrent_requests_one_dossier_one_build(self):
        """stage-1.md 7: 'For concurrent identical requests with an unused key, exactly one returns the normal
        response. The others return 200 with the same body'; 8: 'Concurrent requests for the same domain create one
        dossier and start one build, whatever their keys.'"""
        key = C.new_key()
        rs = C.parallel([lambda: C.svc("POST", "/dossiers", {"domain": "race.test"}, self.ada, key)] * 8)
        self.assertEqual(sorted(r.status for r in rs), [200] * 7 + [202])
        self.assertEqual(len({str(r.body) for r in rs}), 1)
        rs = C.parallel([lambda: C.post_dossier(self.ada, "race2.test") for _ in range(8)])
        self.assertEqual(sorted(r.status for r in rs), [200] * 7 + [202])
        self.assertEqual(len({r.body["dossier_id"] for r in rs}), 1)
        C.wait_done(self.ada, "race.test")
        C.wait_done(self.ada, "race2.test")
        log = C.mock_log()
        for d in ("race.test", "race2.test"):
            self.assertEqual(len(C.ok_domain_searches(log, d)), 1, d)
        self.assertEqual([x["domain"] for x in C.svc("GET", "/dossiers", token=self.ada).body["dossiers"]], ["race.test", "race2.test"])

    def test_20_list_filter_order_paging(self):
        """stage-1.md 8 GET /dossiers: 'Dossiers are ordered by domain ascending'; 'q ... only dossiers whose domain
        or legal_name contains q, compared case-insensitively ... An empty q lists every dossier'; 'has_more is true
        when items exist beyond the last one returned'; unknown query parameters are ignored (3.5)."""
        domains = ["zeta.test", "alpha.test", "mid.test", "gamma.test", "beta.test"]
        for d in domains:
            self.assertStatus(self.post(d), 202)
        for d in domains:
            C.wait_done(self.ada, d)
        srt = sorted(domains)

        def ls(**p):
            r = C.svc("GET", "/dossiers" + (C.qs(**p) if p else ""), token=self.ada)
            self.assertStatus(r, 200)
            self.assertEqual(set(r.body), {"dossiers", "has_more"})
            return r.body

        b = ls()
        self.assertEqual([x["domain"] for x in b["dossiers"]], srt)
        self.assertFalse(b["has_more"])
        for it in b["dossiers"]:
            self.assertEqual(set(it), {"dossier_id", "domain", "state", "legal_name", "researched_at", "spent_units"})
            self.assertEqual(it["state"], "ready")
        self.assertEqual([x["domain"] for x in ls(q="ALPHA")["dossiers"]], ["alpha.test"])
        self.assertEqual([x["domain"] for x in ls(q="ET")["dossiers"]], ["beta.test", "zeta.test"])
        self.assertEqual(len(ls(q="")["dossiers"]), 5)
        self.assertEqual(ls(q="zzz-none")["dossiers"], [])
        p = ls(limit=2)
        self.assertEqual([x["domain"] for x in p["dossiers"]], srt[:2])
        self.assertTrue(p["has_more"])
        p = ls(limit=2, offset=4)
        self.assertEqual([x["domain"] for x in p["dossiers"]], srt[4:])
        self.assertFalse(p["has_more"])
        p = ls(limit=5)
        self.assertFalse(p["has_more"])
        p = ls(offset=5)
        self.assertEqual((p["dossiers"], p["has_more"]), ([], False))
        self.assertEqual(len(ls(foo="bar")["dossiers"]), 5)
        self.assertEqual(len(ls(limit=200)["dossiers"]), 5)

    def test_21_list_parameter_validation(self):
        """stage-1.md 5: 'limit integer 1 to 200', 'offset integer 0 or more', otherwise 422 `validation_failed`;
        'An integer-valued query parameter is written as plain decimal digits: `1e9`, `4.0` and `+4` are 422'."""
        for q in ["limit=0", "limit=201", "limit=-1", "limit=abc", "limit=1e9", "limit=4.0", "limit=%2B4",
                  "offset=-1", "offset=abc", "offset=1e9", "offset=4.0", "offset=%2B4"]:
            r = C.svc("GET", "/dossiers?" + q, token=self.ada)
            self.assertError(r, 422, "validation_failed")
        for q in ["limit=1", "limit=200", "offset=0", "offset=3"]:
            self.assertStatus(C.svc("GET", "/dossiers?" + q, token=self.ada), 200)

    def test_22_unknown_company_is_all_unknown(self):
        """stage-1.md 4 Evidence: 'A field is `unknown` when no evidence supports a value for it'; 8 Builds: a build
        'ends in `ready` when it completed, or `failed` when none of its provider calls succeeded.'"""
        doc = self.build(C.UNKNOWN_DOMAIN)
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(set(doc["fields"]), set(C.SIX))
        for name in C.SIX:
            self.assertEqual(doc["fields"][name], {"value": None, "status": "unknown", "citations": []})
        self.assertEqual(C.parse_ts(doc["researched_at"]), C.parse_ts(C.T0))
        self.assertGreaterEqual(doc["spent_units"], 1)

    def test_23_spending_matches_provider_calls_and_cap(self):
        """stage-1.md 9 Providers and cost / 1: 'No build of a dossier spends more than 80 units'; 8 GET:
        '`spent_units` is the total cost of every provider call made for this dossier'; 4 Evidence: 'every build
        makes exactly one [search] whose query is exactly the company's normalised domain'."""
        domain = (C.known_domain(1) or C.UNKNOWN_DOMAIN)
        self.ada, self.bob = C.fresh()  # known_domain() scanned the corpus; start clean
        doc = self.build(domain)
        log = C.mock_log()
        self.assertEqual(doc["state"], "ready")
        self.assertEqual(doc["spent_units"], C.cost_sum(log))
        self.assertLessEqual(doc["spent_units"], 80)
        self.assertEqual(len(C.ok_domain_searches(log, domain)), 1)
        for c in log:
            if c["status"] >= 400:
                self.assertEqual(c["cost"], 0)

    def test_24_all_providers_failing_fails_the_build_and_keeps_fields(self):
        """stage-1.md 8 Builds: 'ends in ... `failed` when none of its provider calls succeeded. A failed build leaves
        the fields as they were'; 'A build whose provider calls each answer within one second ends within 10 seconds';
        5: requests must not produce 5xx when a provider answers with an error."""
        C.fault_all("error")
        t = time.time()
        self.assertStatus(self.post("down.test"), 202)
        doc = C.wait_done(self.ada, "down.test", 40)
        self.assertLess(time.time() - t, 14)
        self.assertEqual(doc["state"], "failed")
        self.assertIsNone(doc["researched_at"])
        self.assertEqual(doc["spent_units"], 0)
        for name in C.SIX:
            self.assertEqual(doc["fields"][name]["status"], "unknown")
        lst = C.svc("GET", "/dossiers", token=self.ada).body["dossiers"]
        self.assertEqual((lst[0]["state"], lst[0]["legal_name"]), ("failed", None))
        # recover, then fail a refresh: fields, researched_at and spend stay as they were
        C.mock_reset(0)
        self.assertStatus(C.refresh(self.ada, "down.test"), 202)
        good = C.wait_done(self.ada, "down.test")
        self.assertEqual(good["state"], "ready")
        C.fault_all("error")
        self.assertStatus(C.refresh(self.ada, "down.test"), 202)
        bad = C.wait_done(self.ada, "down.test", 40)
        self.assertEqual(bad["state"], "failed")
        self.assertEqual(bad["fields"], good["fields"])
        self.assertEqual(bad["researched_at"], good["researched_at"])
        self.assertEqual(bad["spent_units"], good["spent_units"])


class KnownCompany(C.Base):
    @classmethod
    def setUpClass(cls):
        cls.domain = C.known_domain(2)

    def setUp(self):
        if not self.domain:
            self.skipTest("no company with known fields found in the mock's corpus")
        super().setUp()

    def test_25_known_fields_carry_served_supporting_citations(self):
        """stage-1.md 4 Fields and Evidence: 'A known field has one or more citations. An unknown field has value null
        and citations []'; a citation is 'copied character for character from that served text', 1 to 500 characters,
        from the prose, and supports the value (Appendix A.2 rules 2 to 4); 1: every asserted value cites an excerpt
        'that a provider endpoint served to this service'."""
        doc = self.build(self.domain)
        log = C.mock_log()
        idx = C.served_index(log)
        self.assertEqual(doc["state"], "ready")
        known = 0
        for name in C.SIX:
            f = doc["fields"][name]
            self.check_field_basic(name, f)
            self.check_citations_served(name, f, self.domain, idx)
            known += f["status"] == "known"
        self.assertGreaterEqual(known, 2)

    def test_26_refresh_researches_again_and_counts_spend(self):
        """stage-1.md 8 refresh: 'A refresh researches again: its build makes provider calls whether or not anything
        has changed since the last build, and its spending counts in `spent_units`'; `researched_at` is the time of the
        last build that completed ready; each build spends at most 80."""
        first = self.build(self.domain)
        C.set_clock(C.T1)
        self.assertStatus(C.refresh(self.ada, self.domain), 202)
        second = C.wait_done(self.ada, self.domain)
        log = C.mock_log()
        self.assertEqual(second["state"], "ready")
        self.assertEqual(C.parse_ts(first["researched_at"]), C.parse_ts(C.T0))
        self.assertEqual(C.parse_ts(second["researched_at"]), C.parse_ts(C.T1))
        delta = second["spent_units"] - first["spent_units"]
        self.assertTrue(0 < delta <= 80, delta)
        self.assertEqual(second["spent_units"], C.cost_sum(log))
        self.assertEqual(len(C.ok_domain_searches(log, self.domain)), 2)
        self.assertEqual(second["fields"].keys(), first["fields"].keys())


class ExportImport(C.Base):
    def test_27_export_import_round_trip_preserves_everything(self):
        """stage-1.md 10: export is 200 with `track: "dossier"`, `format_version: 1` and `state`; import 'atomically
        replaces the service's state, returning 204' and preserves 'accounts and hashed-password login, existing
        bearer tokens, dossiers ... all completed idempotent request bodies and original responses'; 'Import makes no
        provider call'; 'repeating it restores the exported state without duplicating anything'."""
        carol = C.svc("POST", "/auth/signup", {"email": "carol@example.com", "password": C.PW, "display_name": "Carol"}).body
        key = C.new_key()
        orig = C.svc("POST", "/dossiers", {"domain": "porta.test"}, carol["token"], key)
        self.assertStatus(orig, 202)
        before = C.wait_done(carol["token"], "porta.test")
        listing = C.svc("GET", "/dossiers", token=carol["token"]).body
        ex = C.svc("GET", "/_test/export")
        self.assertStatus(ex, 200)
        self.assertEqual(ex.body["track"], "dossier")
        self.assertEqual(ex.body["format_version"], 1)
        self.assertIn("state", ex.body)
        C.reset(users=[{"id": "u_zed", "email": "zed@example.com", "password": C.PW, "display_name": "Zed"}])
        C.mock_reset(0)
        for _ in range(2):  # importing twice must give the same state
            self.assertStatus(C.svc("POST", "/_test/import", ex.body), 204)
            self.assertEqual(C.svc("GET", "/dossiers", token=carol["token"]).body, listing)
        self.assertEqual(C.get_dossier(carol["token"], "porta.test").body, before)
        self.assertStatus(C.svc("POST", "/auth/login", {"email": "carol@example.com", "password": C.PW}), 200)
        self.assertStatus(C.svc("POST", "/auth/login", {"email": "ada@example.com", "password": C.PW}), 200)
        self.assertError(C.svc("POST", "/auth/login", {"email": "zed@example.com", "password": C.PW}), 401, "unauthenticated")
        replay = C.svc("POST", "/dossiers", {"domain": "porta.test"}, carol["token"], key)
        self.assertStatus(replay, 200)
        self.assertEqual(replay.body, orig.body)
        time.sleep(0.5)
        self.assertEqual(C.mock_log(), [], "import or replay made provider calls")
        C.reset()
        self.assertEqual(C.svc("GET", "/dossiers", token=C.login()).body["dossiers"], [])

    def test_28_invalid_imports_change_nothing(self):
        """stage-1.md 10: 'Invalid JSON follows section 5; missing fields, wrong track/version or an invalid state
        give 422 `validation_failed` without changing the destination.'"""
        before = self.build("keep.test")
        ex = C.svc("GET", "/_test/export").body
        bad = [dict(ex, track="other"), dict(ex, format_version=2), {k: v for k, v in ex.items() if k != "state"},
               {k: v for k, v in ex.items() if k != "track"}, {k: v for k, v in ex.items() if k != "format_version"}]
        for b in bad:
            self.assertError(C.svc("POST", "/_test/import", b), 422, "validation_failed")
        self.assertError(C.svc("POST", "/_test/import", raw="{nope"), 400, "malformed_request")
        self.assertEqual(C.get_dossier(self.ada, "keep.test").body, before)


if __name__ == "__main__":
    unittest.main()

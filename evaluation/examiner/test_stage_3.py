"""Stage 3 acceptance tests (stage-3.md). Run: python3 -m unittest test_stage_3 -v"""
import json
import re
import time
import unittest
from datetime import date, timezone

import common as C

TITLES = ["cfo", "coo", "cto"]
SEVEN = C.SIX + ["executives"]
DATE_RE = re.compile(r"^\d{4}-\d\d-\d\d$")
T_MID = "2026-03-15T00:00:00+00:00"


def q(path, **p):
    return path + C.qs(**p)


def expected_true_from(header):
    """stage-3.md Two times per value."""
    e = header.get("Effective")
    if e and DATE_RE.match(e):
        try:
            date.fromisoformat(e)
            return e
        except ValueError:
            pass
    p = header.get("Published")
    if p and C.is_rfc3339(p):
        return C.parse_ts(p).astimezone(timezone.utc).date().isoformat()
    return None


def check_times(tc, name, f):
    """Per-field true_from / learned_at of the six simple fields."""
    for k in ("true_from", "learned_at"):
        tc.assertIn(k, f, name)
    if not f["candidates"]:
        tc.assertEqual((f["true_from"], f["learned_at"]), (None, None), name)
        return
    for c in f["candidates"]:
        tc.assertIn("true_from", c)
        tc.assertTrue(c["true_from"] is None or DATE_RE.match(c["true_from"]), c["true_from"])
        tc.assertTrue(C.is_rfc3339(c["learned_at"]), c.get("learned_at"))
        tc.assertLessEqual(C.parse_ts(c["learned_at"]), C.parse_ts(c["retrieved_at"]))
    tc.assertEqual(f["true_from"], f["candidates"][0]["true_from"], name)
    tc.assertTrue(C.is_rfc3339(f["learned_at"]), name)


def check_executives(tc, f):
    """Invariants of stage-3.md Executives."""
    for k in ("value", "status", "citations", "candidates", "true_from", "learned_at"):
        tc.assertIn(k, f)
    cands = f["candidates"]
    if not cands:
        tc.assertEqual((f["value"], f["status"], f["citations"], f["true_from"], f["learned_at"]),
                       (None, "unknown", [], None, None))
        return
    for c in cands:
        tc.assertIn(c["title"], TITLES)
        tc.assertIsInstance(c["value"], str)
    keys = [(TITLES.index(c["title"]), C.rank_key(c)) for c in cands]
    tc.assertEqual(keys, sorted(keys), "executive candidates are not ordered by title then rank")
    members, cites, tfs = [], [], []
    for t in TITLES:
        ts = [c for c in cands if c["title"] == t]
        if not ts:
            continue
        tc.assertEqual([c["selected"] for c in ts], [True] + [False] * (len(ts) - 1))
        members.append({"title": t, "name": ts[0]["value"]})
        cites += [C.cite(c) for c in ts if c["value"] == ts[0]["value"]]
        tfs.append(ts[0]["true_from"])
    tc.assertEqual(f["value"], members)
    tc.assertEqual(f["citations"], cites)
    contested = any(len(C.distinct_values([c for c in cands if c["title"] == t])) > 1 for t in TITLES)
    tc.assertEqual(f["status"], "contested" if contested else "known")
    tc.assertEqual(f["true_from"], None if None in tfs else max(tfs))
    tc.assertTrue(C.is_rfc3339(f["learned_at"]))


def nt(s):
    return C.parse_ts(s).astimezone(timezone.utc).isoformat()


def feed_all(tok, **extra):
    out, since = [], 0
    while True:
        r = C.svc("GET", q("/changes", since=since, limit=200, **extra), token=tok)
        assert r.status == 200, r
        out += r.body["changes"]
        if not r.body["has_more"] or not r.body["changes"]:
            return out
        since = r.body["changes"][-1]["seq"]


def expected_type(prev, new):
    ok = (prev["value"] is not None and new["value"] is not None and prev["true_from"] and new["true_from"]
          and new["true_from"] <= prev["true_from"])
    return "correction" if ok else "change"


class NoCorpusNeeded(C.Base):
    def test_01_executives_unknown_without_evidence(self):
        """stage-3.md Executives: 'When no title has a selected person, the value is null and the field is
        `unknown`'; Two times: both `true_from` and `learned_at` 'are null when the field is `unknown`'."""
        doc = self.build(C.UNKNOWN_DOMAIN)
        self.assertEqual(set(doc["fields"]), set(SEVEN))
        for name in SEVEN:
            f = doc["fields"][name]
            self.assertEqual((f["value"], f["status"], f["citations"], f["candidates"]), (None, "unknown", [], []), name)
            self.assertEqual((f["true_from"], f["learned_at"]), (None, None), name)

    def test_02_history_shape_and_missing_dossier(self):
        """stage-3.md History: '`fields` holds all seven fields. Each list is in the order the entries were added';
        'No dossier for the domain is 404 `not_found`'. A dossier with no value anywhere has empty lists."""
        self.assertError(C.svc("GET", "/dossiers/none.test/history", token=self.ada), 404, "not_found")
        self.build(C.UNKNOWN_DOMAIN)
        r = C.svc("GET", "/dossiers/%s/history" % C.UNKNOWN_DOMAIN, token=self.ada)
        self.assertStatus(r, 200)
        self.assertEqual(r.body["domain"], C.UNKNOWN_DOMAIN)
        self.assertEqual(set(r.body["fields"]), set(SEVEN))
        for name in SEVEN:
            self.assertEqual(r.body["fields"][name], [], name)
        self.assertError(C.svc("GET", "/dossiers/%s/history" % C.UNKNOWN_DOMAIN), 401, "unauthenticated")

    def test_03_changes_feed_parameters(self):
        """stage-3.md GET /changes: '`since` defaults to 0 ... an integer, 0 or more'; '`limit` defaults to 50, range 1
        to 200'; stage-1.md 5: plain decimal digits only."""
        r = C.svc("GET", "/changes", token=self.ada)
        self.assertStatus(r, 200)
        self.assertEqual(r.body, {"changes": [], "has_more": False})
        self.assertError(C.svc("GET", "/changes"), 401, "unauthenticated")
        for qq in ["since=-1", "since=abc", "since=1e9", "since=4.0", "since=%2B4", "limit=0", "limit=201", "limit=x",
                   "limit=4.0"]:
            self.assertError(C.svc("GET", "/changes?" + qq, token=self.ada), 422, "validation_failed")
        for qq in ["since=0", "limit=1", "limit=200", "since=99999&limit=5", "other=1"]:
            self.assertStatus(C.svc("GET", "/changes?" + qq, token=self.ada), 200)

    def test_04_as_of_validation_and_boundaries(self):
        """stage-3.md `?as_of=`: 'not an RFC 3339 timestamp with an explicit offset -> 422'; 'No build ... completed
        `ready` with a time at or before `as_of` -> 404'; 'No dossier for the domain -> 404'; 'This also applies when
        equivalent RFC 3339 timestamps use different offsets.'"""
        d = C.UNKNOWN_DOMAIN
        self.assertError(C.get_dossier(self.ada, d, as_of=C.T0), 404, "not_found")  # no dossier
        doc = self.build(d)
        for bad in ["2026-03-15", "2026-03-15T00:00:00", "garbage", "2026-13-01T00:00:00+00:00", "1772355600"]:
            self.assertError(C.get_dossier(self.ada, d, as_of=bad), 422, "validation_failed")
        self.assertError(C.get_dossier(self.ada, d, as_of="2026-02-28T23:59:59+00:00"), 404, "not_found")
        for ok in (C.T0, "2026-03-01T10:00:00+01:00", "2026-03-01T04:00:00-05:00", "2026-03-02T00:00:00+00:00"):
            r = C.get_dossier(self.ada, d, as_of=ok)
            self.assertStatus(r, 200)
            self.assertEqual(r.body["state"], "ready")
            self.assertEqual(C.parse_ts(r.body["researched_at"]), C.parse_ts(C.T0))
            self.assertEqual(r.body["spent_units"], doc["spent_units"])
        self.assertError(C.get_dossier(self.ada, d, as_of="2026-03-01T09:59:59+01:00"), 404, "not_found")  # 08:59:59 UTC

    def test_05_as_of_picks_the_build_by_time_and_sums_spend(self):
        """stage-3.md `?as_of=`: 'the latest build that completed `ready` and whose time is at or before `as_of` ...
        `spent_units` is the total of the builds whose time is at or before `as_of`. When several ready builds have the
        same time, return the last of them in build order ... The clock need not advance between builds.'"""
        d = C.UNKNOWN_DOMAIN
        b1 = self.build(d)
        self.assertStatus(C.refresh(self.ada, d), 202)  # second build at the same clock time
        b2 = C.wait_done(self.ada, d)
        self.assertGreater(b2["spent_units"], b1["spent_units"])
        r = C.get_dossier(self.ada, d, as_of=C.T0)
        self.assertEqual(r.body["spent_units"], b2["spent_units"])
        C.set_clock(C.T1)
        self.assertStatus(C.refresh(self.ada, d), 202)
        b3 = C.wait_done(self.ada, d)
        self.assertGreater(b3["spent_units"], b2["spent_units"])
        early = C.get_dossier(self.ada, d, as_of=T_MID).body
        self.assertEqual(early["spent_units"], b2["spent_units"])
        self.assertEqual(C.parse_ts(early["researched_at"]), C.parse_ts(b2["researched_at"]))
        late = C.get_dossier(self.ada, d, as_of=C.T1).body
        self.assertEqual(late["spent_units"], b3["spent_units"])
        self.assertEqual(C.parse_ts(late["researched_at"]), C.parse_ts(C.T1))

    def test_06_failed_builds_do_not_count_for_as_of_or_history(self):
        """stage-3.md Changes and corrections: 'A `failed` build adds nothing'; `?as_of=` answers from the latest build
        'that completed `ready`'."""
        d = C.UNKNOWN_DOMAIN
        b1 = self.build(d)
        C.set_clock(C.T1)
        C.fault_all("error")
        self.assertStatus(C.refresh(self.ada, d), 202)
        bad = C.wait_done(self.ada, d, 40)
        self.assertEqual(bad["state"], "failed")
        r = C.get_dossier(self.ada, d, as_of="2026-05-01T00:00:00+00:00")
        self.assertStatus(r, 200)
        self.assertEqual(r.body["state"], "ready")
        self.assertEqual(C.parse_ts(r.body["researched_at"]), C.parse_ts(b1["researched_at"]))
        self.assertEqual(C.svc("GET", "/changes", token=self.ada).body["changes"], [])

    def test_07_values_parameter_validation(self):
        """stage-3.md `/values`: '`true_at` missing or not a `YYYY-MM-DD` date, or `as_of` not an RFC 3339 timestamp
        with an explicit offset -> 422'; 'No dossier for the domain, or no build of it completed `ready` with a time at
        or before `as_of` -> 404'."""
        d = C.UNKNOWN_DOMAIN
        path = "/dossiers/%s/values" % d
        self.assertError(C.svc("GET", q("/dossiers/none.test/values", true_at="2025-06-01"), token=self.ada), 404, "not_found")
        self.build(d)
        self.assertError(C.svc("GET", path, token=self.ada), 422, "validation_failed")
        for bad in ["2025-6-1", "2025-13-01", "2025-02-30", "20250601", "2025-06-01T00:00:00+00:00", "June 1", ""]:
            self.assertError(C.svc("GET", q(path, true_at=bad), token=self.ada), 422, "validation_failed")
        for bad in ["2026-04-01", "2026-04-01T09:00:00", "nope"]:
            self.assertError(C.svc("GET", q(path, true_at="2025-06-01", as_of=bad), token=self.ada), 422, "validation_failed")
        self.assertError(C.svc("GET", q(path, true_at="2025-06-01", as_of="2026-02-01T00:00:00+00:00"), token=self.ada), 404, "not_found")
        self.assertError(C.svc("GET", q(path, true_at="2025-06-01")), 401, "unauthenticated")

    def test_08_values_response_shape_and_empty_answers(self):
        """stage-3.md `/values`: 'A field with no candidate at `true_at` has `"value": null`, `"true_from": null`,
        `"citations": []`'; the response carries `domain`, `true_at`, `as_of` and all fields; '`as_of` defaults to the
        current time'."""
        d = C.UNKNOWN_DOMAIN
        self.build(d)
        r = C.svc("GET", q("/dossiers/%s/values" % d, true_at="2025-06-01", as_of="2026-04-01T09:00:00+00:00"), token=self.ada)
        self.assertStatus(r, 200)
        b = r.body
        self.assertEqual((b["domain"], b["true_at"]), (d, "2025-06-01"))
        self.assertEqual(C.parse_ts(b["as_of"]), C.parse_ts("2026-04-01T09:00:00+00:00"))
        self.assertEqual(set(b["fields"]), set(SEVEN))
        for name in SEVEN:
            f = b["fields"][name]
            self.assertEqual((f["value"], f["true_from"], f["citations"]), (None, None, []), name)
        r = C.svc("GET", q("/dossiers/%s/values" % d, true_at="2025-06-01"), token=self.ada)
        self.assertStatus(r, 200)
        self.assertEqual(C.parse_ts(r.body["as_of"]), C.parse_ts(C.T0))  # the clock stands still at T0

    def test_09_concurrent_refreshes_add_each_change_once(self):
        """stage-3.md Changes and corrections: 'Concurrent refreshes of one dossier run one build and so add each entry
        once'; Concurrency: 'No change appears twice in the feed, and none is missing from it.'"""
        d = C.known_domain(1) or C.UNKNOWN_DOMAIN
        self.ada, self.bob = C.fresh()
        b0 = self.build(d)
        C.set_clock(C.T1)
        C.mock_epoch(1)
        rs = C.parallel([lambda: C.refresh(self.ada, d) for _ in range(8)])
        self.assertTrue(all(r.status == 202 for r in rs), rs)
        self.assertEqual(len({str(r.body) for r in rs}), 1)
        b1 = C.wait_done(self.ada, d)
        hist = C.svc("GET", "/dossiers/%s/history" % d, token=self.ada).body["fields"]
        feed = C.svc("GET", "/changes?limit=200", token=self.ada).body["changes"]
        later = sum(len([e for e in hist[n] if e["type"] != "initial"]) for n in SEVEN)
        self.assertEqual(len(feed), later)
        self.assertEqual(len({x["seq"] for x in feed}), len(feed))
        self.assertEqual(len({(x["field"], x["learned_at"]) for x in feed}), len(feed))
        changed = [n for n in SEVEN if b0["fields"][n]["value"] != b1["fields"][n]["value"]]
        self.assertEqual(sorted(x["field"] for x in feed), sorted(changed))

    def test_10_export_import_preserves_history_feed_and_as_of(self):
        """stage-3.md Upgrades: 'the history and feed of a stage-3 export survive a stage-3 import unchanged. So do its
        builds: after a stage-3 import, `?as_of=` and `/values` answer as they did in the exporting service.'"""
        d = C.known_domain(1) or C.UNKNOWN_DOMAIN
        self.ada, self.bob = C.fresh()
        self.build(d)
        C.set_clock(C.T1)
        C.mock_epoch(1)
        self.assertStatus(C.refresh(self.ada, d), 202)
        C.wait_done(self.ada, d)

        def snap(tok):
            g = lambda p: C.svc("GET", p, token=tok).body
            return [g("/dossiers/" + d), g("/dossiers/%s/history" % d), g("/changes?limit=200"),
                    g(q("/dossiers/" + d, as_of=T_MID)), g(q("/dossiers/" + d, as_of=C.T1)),
                    g(q("/dossiers/%s/values" % d, true_at="2999-12-31", as_of=T_MID)),
                    g(q("/dossiers/%s/values" % d, true_at="2999-12-31", as_of=C.T1)), g("/dossiers")]

        before = snap(self.ada)
        ex = C.svc("GET", "/_test/export")
        self.assertStatus(ex, 200)
        C.reset(now=C.T1, users=[{"id": "u_zed", "email": "zed@example.com", "password": C.PW, "display_name": "Zed"}])
        C.mock_reset(1)
        self.assertStatus(C.svc("POST", "/_test/import", ex.body), 204)
        after = snap(self.ada)
        self.assertEqual(after, before)
        self.assertEqual(C.mock_log(), [])


class Timeline(C.Base):
    """One company set built at T0 (epoch 0) and refreshed at T1 (epoch 1); read-only tests below."""

    @classmethod
    def setUpClass(cls):
        cls.ada, _ = C.fresh()
        cls.domains = C.CANDIDATE_DOMAINS + [C.UNKNOWN_DOMAIN]
        cls.docs0, cls.docs1 = {}, {}
        for d in cls.domains:
            cls.docs0[d] = C.build(cls.ada, d)
        cls.idx0 = C.served_index(C.mock_log())
        C.set_clock(C.T1)
        C.mock_epoch(1)
        for d in cls.domains:
            assert C.refresh(cls.ada, d).status == 202
            cls.docs1[d] = C.wait_done(cls.ada, d)
        cls.hist = {d: C.svc("GET", "/dossiers/%s/history" % d, token=cls.ada).body for d in cls.domains}
        cls.feed = feed_all(cls.ada)

    def setUp(self):  # read-only fixture: no reset
        pass

    def test_11_dossier_carries_two_times_on_every_field(self):
        """stage-3.md Two times per value: 'Candidates gain `true_from` and `learned_at`'; 'Each field ... also carries
        the selected value's `true_from` and `learned_at`' and 'A selected value's `true_from` is that of its selected
        candidate'; Executives: 'a seventh field'. The selection rule is unchanged."""
        for docs, at in ((self.docs0, C.T0), (self.docs1, C.T1)):
            for d, doc in docs.items():
                self.assertEqual(set(doc["fields"]), set(SEVEN), d)
                for name in C.SIX:
                    f = doc["fields"][name]
                    C.check_selection(self, name, f, retrieved_at=at)
                    check_times(self, name, f)
                check_executives(self, doc["fields"]["executives"])

    def test_12_first_build_times_are_the_build_time(self):
        """stage-3.md Two times per value: '`learned_at` ... For a candidate, it is the time of the first build that
        gathered a candidate with the same field, value, URL and provider. For a selected value, it is the time of the
        build that made it the selected value.'"""
        for d, doc in self.docs0.items():
            for name in C.SIX:
                f = doc["fields"][name]
                if f["candidates"]:
                    self.assertEqual(C.parse_ts(f["learned_at"]), C.parse_ts(C.T0), d + name)
                for c in f["candidates"]:
                    self.assertEqual(C.parse_ts(c["learned_at"]), C.parse_ts(C.T0))

    def test_13_learned_at_survives_refresh(self):
        """stage-3.md Two times per value: a candidate gathered again keeps the `learned_at` of the first build that
        gathered it while `retrieved_at` is that of the current build; a selected value that stays selected keeps its
        `learned_at`."""
        for d in self.domains:
            for name in C.SIX:
                f0, f1 = self.docs0[d]["fields"][name], self.docs1[d]["fields"][name]
                old = {(str(c["value"]), c["url"], c["provider"]): c for c in f0["candidates"]}
                for c in f1["candidates"]:
                    k = (str(c["value"]), c["url"], c["provider"])
                    want = old[k]["learned_at"] if k in old else C.T1
                    self.assertEqual(C.parse_ts(c["learned_at"]), C.parse_ts(want), (d, name, k))
                    self.assertEqual(C.parse_ts(c["retrieved_at"]), C.parse_ts(C.T1))
                if f0["value"] is not None and f0["value"] == f1["value"]:
                    self.assertEqual(f1["learned_at"], f0["learned_at"], (d, name))

    def test_14_true_from_follows_effective_then_published(self):
        """stage-3.md Two times per value: '`true_from` ... A page states it in the header line `Effective: <YYYY-MM-DD>`.
        A page with no valid `Effective` line takes the date part, in UTC, of its `published_at`; with neither,
        `true_from` is null.'"""
        checked = 0
        for d, doc in self.docs0.items():
            for name in C.SIX:
                for c in doc["fields"][name]["candidates"]:
                    h = C.header_of(self.idx0, c["url"])
                    if h is None:
                        continue
                    checked += 1
                    self.assertEqual(c["true_from"], expected_true_from(h), c["url"])
        if not checked:
            self.skipTest("no company with candidates and served headers in the corpus")

    def test_15_history_starts_with_initial_entries(self):
        """stage-3.md Changes and corrections: 'A field's first selected value, set by the dossier's first build that
        completes `ready`, gets a history entry of type `initial` and no feed entry. A field that is `unknown` after that
        build gets its first entry when it first gets a value, and that entry is a `change`.'"""
        for d in self.domains:
            h = self.hist[d]
            self.assertEqual(h["domain"], d)
            self.assertEqual(set(h["fields"]), set(SEVEN))
            for name in SEVEN:
                entries, f0 = h["fields"][name], self.docs0[d]["fields"][name]
                for e in entries:
                    self.assertTrue({"type", "value", "true_from", "learned_at", "citations"} <= set(e))
                    if e["value"] is None:
                        self.assertEqual((e["true_from"], e["citations"]), (None, []))
                if f0["value"] is not None:
                    self.assertEqual(entries[0]["type"], "initial", (d, name))
                    self.assertEqual(entries[0]["value"], f0["value"])
                    self.assertEqual(entries[0]["true_from"], f0["true_from"])
                    self.assertEqual(C.parse_ts(entries[0]["learned_at"]), C.parse_ts(f0["learned_at"]))
                    self.assertEqual(entries[0]["citations"], f0["citations"])
                elif entries:
                    self.assertEqual(entries[0]["type"], "change", (d, name))
                self.assertEqual(len([e for e in entries if e["type"] == "initial"]), 1 if f0["value"] is not None else 0)

    def test_16_second_build_adds_an_entry_exactly_when_the_value_changed(self):
        """stage-3.md Changes and corrections: 'each field whose selected value differs from its selected value before
        the build gets one history entry ... A build that completes with the same selected value for a field adds nothing
        for it, even when its candidates, citations or `true_from` differ.'"""
        for d in self.domains:
            for name in SEVEN:
                entries = self.hist[d]["fields"][name]
                v0, v1 = self.docs0[d]["fields"][name]["value"], self.docs1[d]["fields"][name]["value"]
                new = [e for e in entries if C.parse_ts(e["learned_at"]) == C.parse_ts(C.T1)]
                self.assertEqual(len(new), 0 if v0 == v1 else 1, (d, name, v0, v1))
                if new:
                    self.assertEqual(new[0]["value"], v1)
                    self.assertIn(new[0]["type"], ("change", "correction"))
                last = entries[-1]["value"] if entries else None
                self.assertEqual(last, v1)

    def test_17_entry_types_follow_the_true_from_rule(self):
        """stage-3.md Changes and corrections: '`correction`: Both the earlier and the new value are not null, and the
        new value's `true_from` is on or before the earlier value's `true_from`'; '`change`: Every other difference,
        including ... either `true_from` being null'."""
        for d in self.domains:
            for name in C.SIX:
                entries = self.hist[d]["fields"][name]
                for prev, new in zip(entries, entries[1:]):
                    self.assertNotEqual(prev["value"], new["value"])
                    self.assertEqual(new["type"], expected_type(prev, new), (d, name, prev, new))

    def test_18_feed_matches_history_and_numbering(self):
        """stage-3.md GET /changes: 'The feed holds every `change` and `correction` entry of every dossier'; '`seq` is a
        positive integer, unique across the feed, and larger for every later entry. Entries added by one build are
        numbered in the order of the fields in stage-1.md 4, then `executives`'; '`from` and `to` are the earlier and the
        new selected value ... `true_from` is the new value's. `learned_at` is the time of the build that added the entry.'"""
        seqs = [x["seq"] for x in self.feed]
        self.assertEqual(seqs, sorted(set(seqs)))
        self.assertTrue(all(isinstance(s, int) and s > 0 for s in seqs))
        want = []
        for d in self.domains:
            for name in SEVEN:
                entries = self.hist[d]["fields"][name]
                for prev, new in zip(entries, entries[1:]):
                    want.append((d, name, new["type"], json.dumps(prev["value"]), json.dumps(new["value"]),
                                 json.dumps(new["true_from"]), nt(new["learned_at"])))
        got = []
        for x in self.feed:
            self.assertTrue({"seq", "domain", "field", "type", "from", "to", "true_from", "learned_at"} <= set(x))
            self.assertIn(x["type"], ("change", "correction"))
            got.append((x["domain"], x["field"], x["type"], json.dumps(x["from"]), json.dumps(x["to"]),
                        json.dumps(x["true_from"]), nt(x["learned_at"])))
        self.assertEqual(sorted(got), sorted(want))
        for a, b in zip(self.feed, self.feed[1:]):
            if a["domain"] == b["domain"] and a["learned_at"] == b["learned_at"]:
                self.assertLess(SEVEN.index(a["field"]), SEVEN.index(b["field"]))

    def test_19_feed_paging(self):
        """stage-3.md GET /changes: 'lists only entries whose `seq` is greater than [since] ... ordered by `seq`
        ascending'; '`has_more` is true when entries exist beyond the last one returned'."""
        got, since, pages = [], 0, 0
        while pages < 500:
            r = C.svc("GET", q("/changes", since=since, limit=1), token=self.ada)
            self.assertStatus(r, 200)
            ch = r.body["changes"]
            self.assertLessEqual(len(ch), 1)
            got += ch
            pages += 1
            if not ch:
                self.assertFalse(r.body["has_more"])
                break
            self.assertGreater(ch[0]["seq"], since)
            self.assertEqual(r.body["has_more"], len(got) < len(self.feed))
            since = ch[-1]["seq"]
        self.assertEqual(got, self.feed)
        if self.feed:
            last = self.feed[-1]["seq"]
            self.assertEqual(C.svc("GET", q("/changes", since=last), token=self.ada).body, {"changes": [], "has_more": False})

    def test_20_as_of_returns_the_dossier_as_it_stood(self):
        """stage-3.md `?as_of=`: 'Returns the dossier as this service had it at `as_of`: the fields, candidates and
        `researched_at` of the latest build that completed `ready` and whose time is at or before `as_of`'; 'In an
        `as_of` response [times] describe the selected value at that snapshot, using no later history.'"""
        for d in self.domains:
            e = C.get_dossier(self.ada, d, as_of=T_MID)
            self.assertStatus(e, 200)
            self.assertEqual(e.body["state"], "ready")
            self.assertEqual(e.body["researched_at"], self.docs0[d]["researched_at"])
            self.assertEqual(e.body["spent_units"], self.docs0[d]["spent_units"])
            self.assertEqual(e.body["fields"], self.docs0[d]["fields"])
            l = C.get_dossier(self.ada, d, as_of=C.T1)
            self.assertEqual(l.body, self.docs1[d])
            self.assertEqual(C.get_dossier(self.ada, d, as_of="2999-01-01T00:00:00+00:00").body, self.docs1[d])
            self.assertEqual(C.get_dossier(self.ada, d, as_of="2026-04-01T11:00:00+02:00").body, self.docs1[d])
            self.assertError(C.get_dossier(self.ada, d, as_of="2026-02-28T00:00:00+00:00"), 404, "not_found")

    def test_21_values_at_a_far_future_date_follow_the_selection_rule(self):
        """stage-3.md `/values`: 'Each version holds from its `true_from`'; 'A version whose `true_from` is null holds
        from no date'; 'Each field's value is chosen from [the candidates at `true_at`] by the selection rule ... and its
        `true_from` is that of the chosen candidate. Citations are those of the candidates at `true_at` with the chosen
        value.' With a single build before `as_of`, every candidate with a `true_from` holds on 2999-12-31."""
        for d in self.domains:
            r = C.svc("GET", q("/dossiers/%s/values" % d, true_at="2999-12-31", as_of=T_MID), token=self.ada)
            self.assertStatus(r, 200)
            self.assertEqual(set(r.body["fields"]), set(SEVEN))
            for name in C.SIX:
                cands = [c for c in self.docs0[d]["fields"][name]["candidates"] if c["true_from"] is not None]
                got = r.body["fields"][name]
                if not cands:
                    self.assertEqual((got["value"], got["true_from"], got["citations"]), (None, None, []), (d, name))
                    continue
                best = min(cands, key=C.rank_key)
                self.assertEqual(got["value"], best["value"], (d, name))
                self.assertEqual(got["true_from"], best["true_from"], (d, name))
                self.assertEqual(got["citations"], [C.cite(c) for c in sorted(cands, key=C.rank_key) if c["value"] == best["value"]])

    def test_22_values_before_any_true_from_are_empty(self):
        """stage-3.md `/values`: 'Each version holds from its `true_from`', so on a date before every `true_from` no
        candidate holds and each field answers null with no citations."""
        for d in self.domains:
            r = C.svc("GET", q("/dossiers/%s/values" % d, true_at="1000-01-01"), token=self.ada)
            self.assertStatus(r, 200)
            for name in SEVEN:
                f = r.body["fields"][name]
                self.assertEqual((f["value"], f["true_from"], f["citations"]), (None, None, []), (d, name))

    def test_23_unchanged_reads_have_no_provider_cost(self):
        """stage-1.md 8 Builds: 'Reading a dossier, listing dossiers and every other request except `POST /dossiers` and
        `POST /dossiers/{domain}/refresh` make no provider call' - this includes history, feed, `as_of` and `/values`."""
        n = len(C.mock_log())
        d = self.domains[0]
        C.svc("GET", "/dossiers/%s/history" % d, token=self.ada)
        C.svc("GET", "/changes", token=self.ada)
        C.get_dossier(self.ada, d, as_of=T_MID)
        C.svc("GET", q("/dossiers/%s/values" % d, true_at="2025-06-01"), token=self.ada)
        time.sleep(0.5)
        self.assertEqual(len(C.mock_log()), n)

    def test_24_executive_candidates_are_supported_by_served_prose(self):
        """stage-3.md Executives: 'For Appendix A, each title is a field with these statement phrases and with the format
        and normalisation of `ceo`'; a candidate carries `title` beside `value`; its excerpt is served prose that names
        the company, has the title's statement phrase and no negating phrase."""
        n = 0
        for d, doc in self.docs0.items():
            for c in doc["fields"]["executives"]["candidates"]:
                n += 1
                self.assertEqual(C.support_problems(c["title"], c["value"], c["excerpt"], d), [], c["excerpt"])
                self.assertTrue(C.excerpt_served(self.idx0, c["url"], c["excerpt"], c["provider"]), c["excerpt"])
        if not n:
            self.skipTest("the corpus yields no executive candidates")


if __name__ == "__main__":
    unittest.main()

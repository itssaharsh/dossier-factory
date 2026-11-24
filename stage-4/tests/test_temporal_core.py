"""Unit tests for dossier.temporal (stage 3)."""
from __future__ import annotations

import os
import sys
import unittest
from datetime import timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import selection as S  # noqa: E402
from dossier import temporal as T  # noqa: E402


def cand(value, url="https://a.test/x", provider="nimble", kind="own", published_at=None, true_from=None,
         title=None, excerpt="e"):
    c = {"value": value, "url": url, "excerpt": excerpt, "provider": provider, "kind": kind,
         "published_at": published_at, "true_from": true_from}
    if title:
        c["title"] = title
    return c


def ts(s):
    return T.parse_as_of(s)


class TrueFromTest(unittest.TestCase):
    def test_effective_wins(self):
        self.assertEqual(T.true_from_of("2025-09-01", "2026-01-10T00:00:00Z"), "2025-09-01")

    def test_published_utc_date(self):
        self.assertEqual(T.true_from_of(None, "2026-01-10T23:30:00-05:00"), "2026-01-11")  # UTC date
        self.assertEqual(T.true_from_of(None, "2026-01-10T00:30:00+01:00"), "2026-01-09")

    def test_invalid_effective_falls_back(self):
        for bad in ("2025-13-01", "2025-02-30", "2025-9-1", "20250901", "yesterday", "2025-09-01T00:00:00Z", ""):
            self.assertEqual(T.true_from_of(bad, "2026-01-10T00:00:00Z"), "2026-01-10", bad)
            self.assertIsNone(T.true_from_of(bad, None), bad)

    def test_neither(self):
        self.assertIsNone(T.true_from_of(None, None))
        self.assertIsNone(T.true_from_of(None, "2026-01-10"))  # not an RFC 3339 timestamp: no publication time

    def test_leap_day(self):
        self.assertEqual(T.true_from_of("2024-02-29", None), "2024-02-29")
        self.assertIsNone(T.true_from_of("2025-02-29", None))


class SelectionTest(unittest.TestCase):
    def test_true_from_of_selected_candidate(self):
        r = T.select_one("ceo", [cand("A", true_from="2024-01-01"), cand("B", kind="news", true_from="2025-01-01")])
        self.assertEqual((r["value"], r["true_from"]), ("A", "2024-01-01"))

    def test_extra_keys_pass_through(self):
        r = T.select_one("ceo", [dict(cand("A", true_from="2024-01-01"), learned_at="2026-03-01T09:00:00+00:00")])
        self.assertEqual(r["candidates"][0]["learned_at"], "2026-03-01T09:00:00+00:00")
        self.assertEqual(r["candidates"][0]["true_from"], "2024-01-01")

    def test_unknown(self):
        r = T.select_one("ceo", [])
        self.assertEqual((r["value"], r["status"], r["true_from"], r["candidates"]), (None, "unknown", None, []))

    def test_executives_per_title(self):
        cs = [cand("Ben Okafor", title="cto", true_from="2025-09-01"),
              cand("Ana Silva", title="cfo", true_from="2025-06-01"),
              cand("Ana Silva", title="cfo", url="https://b.test", kind="aggregator"),
              cand("Zed Zeta", title="cto", url="https://c.test", kind="aggregator", provider="tavily")]
        r = T.select_one("executives", cs)
        self.assertEqual(r["value"], [{"title": "cfo", "name": "Ana Silva"}, {"title": "cto", "name": "Ben Okafor"}])
        self.assertEqual(r["status"], "contested")  # cto has two names
        self.assertEqual(r["true_from"], "2025-09-01")  # the latest of the members'
        self.assertEqual([(c["title"], c["value"], c["selected"]) for c in r["candidates"]],
                         [("cfo", "Ana Silva", True), ("cfo", "Ana Silva", False),
                          ("cto", "Ben Okafor", True), ("cto", "Zed Zeta", False)])
        self.assertEqual([c["url"] for c in r["citations"]], ["https://a.test/x", "https://b.test", "https://a.test/x"])

    def test_executives_known_and_null_true_from(self):
        r = T.select_one("executives", [cand("Ana Silva", title="cfo", true_from="2025-06-01"),
                                        cand("Ben Okafor", title="cto")])
        self.assertEqual(r["status"], "known")
        self.assertIsNone(r["true_from"])  # a member's true_from is null

    def test_executives_none(self):
        r = T.select_one("executives", [])
        self.assertEqual((r["value"], r["status"], r["citations"], r["candidates"]), (None, "unknown", [], []))

    def test_title_order(self):
        r = T.select_one("executives", [cand("C", title="cto"), cand("O", title="coo"), cand("F", title="cfo")])
        self.assertEqual([m["title"] for m in r["value"]], ["cfo", "coo", "cto"])


def sel(**vals):
    """selections for diff_build: field -> (value, true_from)"""
    out = {}
    for f in T.FIELDS7:
        v = vals.get(f)
        if v is None:
            out[f] = {"value": None, "status": "unknown", "true_from": None, "citations": [], "candidates": []}
        elif f == "executives":
            members, tfs = v
            out[f] = {"value": [{"title": t, "name": n} for t, n, _ in members], "status": "known",
                      "true_from": None, "citations": [{"url": "u", "excerpt": "e", "provider": "nimble"}],
                      "candidates": [{"title": t, "value": n, "selected": True, "true_from": tf} for t, n, tf in members]}
        else:
            value, tf = v
            out[f] = {"value": value, "status": "known", "true_from": tf,
                      "citations": [{"url": "u", "excerpt": "e", "provider": "nimble"}], "candidates": []}
    return out


T1, T2, T3 = "2026-03-01T09:00:00+00:00", "2026-04-01T09:00:00+00:00", "2026-05-01T09:00:00+00:00"


class DiffTest(unittest.TestCase):
    def run_build(self, prev, new, t, first=False):
        hist, feed, rec = T.diff_build(prev, sel(**new), t, first_ready=first)
        return hist, feed, rec

    def test_first_build_initial_no_feed(self):
        hist, feed, rec = self.run_build({}, {"ceo": ("Dana Ruiz", "2021-04-01")}, T1, first=True)
        self.assertEqual(hist["ceo"]["type"], "initial")
        self.assertEqual(hist["ceo"]["learned_at"], T1)
        self.assertEqual(feed, [])
        self.assertIsNone(hist["hq_city"])  # unknown after the first build: no entry
        self.assertEqual(rec["ceo"]["learned_at"], T1)

    def test_unknown_then_value_is_a_change(self):
        _, _, r1 = self.run_build({}, {}, T1, first=True)
        hist, feed, _ = self.run_build(r1, {"hq_city": ("Lisbon", None)}, T2)
        self.assertEqual(hist["hq_city"]["type"], "change")
        self.assertEqual([(f["field"], f["type"], f["from"], f["to"]) for f in feed], [("hq_city", "change", None, "Lisbon")])

    def test_change(self):
        _, _, r1 = self.run_build({}, {"ceo": ("Dana Ruiz", "2021-04-01")}, T1, first=True)
        hist, feed, r2 = self.run_build(r1, {"ceo": ("Lee Park", "2026-03-20")}, T2)
        self.assertEqual(hist["ceo"]["type"], "change")
        self.assertEqual(feed, [{"field": "ceo", "type": "change", "from": "Dana Ruiz", "to": "Lee Park",
                                 "true_from": "2026-03-20", "learned_at": T2}])
        self.assertEqual(r2["ceo"]["learned_at"], T2)

    def test_correction_when_new_true_from_not_after_earlier(self):
        _, _, r1 = self.run_build({}, {"ceo": ("Dana Ruiz", "2021-04-01")}, T1, first=True)
        hist, feed, _ = self.run_build(r1, {"ceo": ("Sam Ortiz", "2021-04-01")}, T2)  # equal: on or before
        self.assertEqual(feed[0]["type"], "correction")
        _, _, r1 = self.run_build({}, {"ceo": ("Dana Ruiz", "2021-04-01")}, T1, first=True)
        hist, feed, _ = self.run_build(r1, {"ceo": ("Sam Ortiz", "2020-01-01")}, T2)
        self.assertEqual(feed[0]["type"], "correction")

    def test_null_true_from_makes_a_change(self):
        _, _, r1 = self.run_build({}, {"ceo": ("Dana Ruiz", None)}, T1, first=True)
        _, feed, r2 = self.run_build(r1, {"ceo": ("Sam Ortiz", "2020-01-01")}, T2)
        self.assertEqual(feed[0]["type"], "change")
        _, feed, _ = self.run_build(r2, {"ceo": ("Dana Ruiz", None)}, T3)
        self.assertEqual(feed[0]["type"], "change")

    def test_disappearing_value(self):
        _, _, r1 = self.run_build({}, {"ceo": ("Dana Ruiz", "2021-04-01")}, T1, first=True)
        hist, feed, r2 = self.run_build(r1, {}, T2)
        self.assertEqual((feed[0]["type"], feed[0]["from"], feed[0]["to"], feed[0]["true_from"]),
                         ("change", "Dana Ruiz", None, None))
        self.assertEqual(hist["ceo"], {"type": "change", "value": None, "true_from": None, "learned_at": T2, "citations": []})
        self.assertIsNone(r2["ceo"]["learned_at"])

    def test_same_value_adds_nothing_and_keeps_learned_at(self):
        _, _, r1 = self.run_build({}, {"ceo": ("Dana Ruiz", "2021-04-01")}, T1, first=True)
        hist, feed, r2 = self.run_build(r1, {"ceo": (" Dana Ruiz ", "2022-01-01")}, T2)  # other true_from, spacing
        self.assertEqual(feed, [])
        self.assertIsNone(hist["ceo"])
        self.assertEqual(r2["ceo"]["learned_at"], T1)
        self.assertEqual(r2["ceo"]["true_from"], "2022-01-01")

    def test_back_to_an_earlier_value_gets_a_new_learned_at(self):
        _, _, r1 = self.run_build({}, {"founded_year": (2014, None)}, T1, first=True)
        _, _, r2 = self.run_build(r1, {"founded_year": (2015, None)}, T2)
        hist, feed, r3 = self.run_build(r2, {"founded_year": (2014, None)}, T3)
        self.assertEqual(feed[0]["type"], "change")
        self.assertEqual(r3["founded_year"]["learned_at"], T3)

    def test_feed_in_field_order(self):
        _, _, r1 = self.run_build({}, {"ceo": ("A", None), "founded_year": (2014, None)}, T1, first=True)
        _, feed, _ = self.run_build(r1, {"ceo": ("B", None), "founded_year": (2015, None),
                                         "legal_name": ("X Ltd", None)}, T2)
        self.assertEqual([f["field"] for f in feed], ["legal_name", "ceo", "founded_year"])

    def test_integers_are_not_strings(self):
        _, _, r1 = self.run_build({}, {"founded_year": (2014, None)}, T1, first=True)
        _, feed, _ = self.run_build(r1, {"founded_year": ("2014", None)}, T2)
        self.assertEqual(len(feed), 1)


class ExecutivesDiffTest(unittest.TestCase):
    def go(self, prev_members, new_members, first=False):
        def mk(ms):
            return {"executives": (ms, None)} if ms else {}
        _, _, r1 = T.diff_build({}, sel(**mk(prev_members)), T1, first_ready=True)
        return T.diff_build(r1, sel(**mk(new_members)), T2, first_ready=first)

    def test_title_appearing_is_a_change(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-01-01")], [("cfo", "Ana", "2025-01-01"), ("cto", "Ben", "2025-01-01")])
        self.assertEqual(feed[0]["type"], "change")

    def test_same_title_other_name_not_after_is_a_correction(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-06-01")], [("cfo", "Ola", "2025-06-01")])
        self.assertEqual(feed[0]["type"], "correction")
        self.assertEqual(hist["executives"]["type"], "correction")

    def test_one_title_corrected_other_changed_is_a_change(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-06-01")], [("cfo", "Ola", "2025-06-01"), ("coo", "Cy", "2025-06-01")])
        self.assertEqual(feed[0]["type"], "change")

    def test_all_differing_titles_corrections(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-06-01"), ("cto", "Ben", "2025-06-01")],
                                [("cfo", "Ola", "2025-01-01"), ("cto", "Bo", "2025-06-01")])
        self.assertEqual(feed[0]["type"], "correction")

    def test_new_true_from_after_is_a_change(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-06-01")], [("cfo", "Ola", "2025-07-01")])
        self.assertEqual(feed[0]["type"], "change")

    def test_null_member_true_from_is_a_change(self):
        hist, feed, _ = self.go([("cfo", "Ana", None)], [("cfo", "Ola", "2025-01-01")])
        self.assertEqual(feed[0]["type"], "change")

    def test_title_disappearing_is_a_change(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-06-01"), ("cto", "Ben", "2025-06-01")], [("cfo", "Ana", "2025-06-01")])
        self.assertEqual(feed[0]["type"], "change")

    def test_unchanged_adds_nothing(self):
        hist, feed, _ = self.go([("cfo", "Ana", "2025-06-01")], [("cfo", "Ana", "2025-09-01")])
        self.assertEqual(feed, [])

    def test_all_gone(self):
        hist, feed, rec = self.go([("cfo", "Ana", "2025-06-01")], [])
        self.assertEqual((feed[0]["type"], feed[0]["to"]), ("change", None))

    def test_first_build_initial(self):
        _, feed, rec = T.diff_build({}, sel(executives=([("cfo", "Ana", None)], None)), T1, first_ready=True)
        self.assertEqual(feed, [])

    def test_after_import_first_value_is_a_change(self):
        # an imported dossier: executives unknown, not the dossier's first ready build
        _, _, r1 = T.diff_build({}, sel(ceo=("A", None)), T1, first_ready=True)
        hist, feed, _ = T.diff_build(r1, sel(ceo=("A", None), executives=([("cfo", "Ana", None)], None)), T2, first_ready=False)
        self.assertEqual((hist["executives"]["type"], feed[0]["field"]), ("change", "executives"))


class InitialHistoryTest(unittest.TestCase):
    def test_import_initial(self):
        h = T.initial_history({"ceo": {"value": "A", "citations": [{"url": "u", "excerpt": "e", "provider": "nimble"}]},
                               "hq_city": {"value": None}}, T1)
        self.assertEqual(h["ceo"][0]["type"], "initial")
        self.assertEqual((h["ceo"][0]["learned_at"], h["ceo"][0]["true_from"]), (T1, None))
        self.assertEqual(h["hq_city"], [])
        self.assertEqual(h["executives"], [])
        self.assertEqual(set(h), set(T.ALL_FIELDS))


class LearnedTest(unittest.TestCase):
    def test_first_build_with_same_key(self):
        idx = T.LearnedIndex()
        a = idx.stamp("ceo", [cand("A")], T1)
        b = idx.stamp("ceo", [cand("A"), cand("A", provider="tavily"), cand("A", url="https://other")], T2)
        self.assertEqual(a[0]["learned_at"], T1)
        self.assertEqual([c["learned_at"] for c in b], [T1, T2, T2])

    def test_executives_key_has_title(self):
        idx = T.LearnedIndex()
        idx.stamp("executives", [cand("Ana", title="cfo")], T1)
        b = idx.stamp("executives", [cand("Ana", title="coo")], T2)
        self.assertEqual(b[0]["learned_at"], T2)

    def test_whitespace_and_ints(self):
        idx = T.LearnedIndex()
        idx.stamp("ceo", [cand("A ")], T1)
        self.assertEqual(idx.stamp("ceo", [cand("A")], T2)[0]["learned_at"], T1)
        idx.stamp("founded_year", [cand(2014)], T1)
        self.assertEqual(idx.stamp("founded_year", [cand("2014")], T2)[0]["learned_at"], T2)


def build(at, status="ready", spent=10, versions=None, fields=None):
    return {"started_at": at, "status": status, "spent_units": spent, "page_versions": versions or [], "fields": fields or {}}


class AsOfTest(unittest.TestCase):
    def test_latest_ready_at_or_before(self):
        bs = [build(T1), build(T2), build(T3)]
        self.assertIs(T.ready_build_at(bs, ts(T2)), bs[1])
        self.assertIs(T.ready_build_at(bs, ts("2026-04-15T00:00:00Z")), bs[1])
        self.assertIsNone(T.ready_build_at(bs, ts("2026-02-01T00:00:00Z")))

    def test_failed_builds_are_skipped(self):
        bs = [build(T1), build(T2, status="failed")]
        self.assertIs(T.ready_build_at(bs, ts(T3)), bs[0])

    def test_equal_times_last_in_build_order_across_offsets(self):
        bs = [build("2026-03-01T09:00:00+00:00"), build("2026-03-01T10:00:00+01:00"), build("2026-03-01T09:00:00Z")]
        self.assertIs(T.ready_build_at(bs, ts("2026-03-01T09:00:00+00:00")), bs[2])
        self.assertIs(T.ready_build_at(bs, ts("2026-03-01T11:00:00+02:00")), bs[2])

    def test_spent_counts_all_builds_up_to_as_of(self):
        bs = [build(T1, spent=10), build(T2, status="failed", spent=5), build(T3, spent=7)]
        self.assertEqual(T.spent_at(bs, ts(T2)), 15)
        self.assertEqual(T.spent_at(bs, ts("2026-01-01T00:00:00Z")), 0)
        self.assertEqual(T.spent_at(bs, ts("2030-01-01T00:00:00Z")), 22)

    def test_parse_as_of(self):
        for good in ("2026-03-15T00:00:00+00:00", "2026-03-15T00:00:00Z", "2026-03-15T00:00:00.5-05:30"):
            self.assertIsNotNone(T.parse_as_of(good), good)
        for bad in ("2026-03-15", "2026-03-15T00:00:00", "tomorrow", "", None, 5, "2026-13-01T00:00:00Z"):
            self.assertIsNone(T.parse_as_of(bad), bad)

    def test_field_as_of(self):
        hist = [{"type": "initial", "value": "A", "true_from": "2020-01-01", "learned_at": T1, "citations": []},
                {"type": "change", "value": "B", "true_from": "2026-03-20", "learned_at": T2, "citations": []},
                {"type": "change", "value": None, "true_from": None, "learned_at": T3, "citations": []}]
        self.assertEqual(T.field_as_of(hist, ts(T1))["value"], "A")
        self.assertEqual(T.field_as_of(hist, ts("2026-04-15T00:00:00Z")), {"value": "B", "true_from": "2026-03-20", "learned_at": T2})
        self.assertEqual(T.field_as_of(hist, ts(T3))["value"], None)
        self.assertEqual(T.field_as_of(hist, ts("2026-01-01T00:00:00Z"))["learned_at"], None)


def ver(url, true_from, *cands):
    return {"url": url, "true_from": true_from,
            "candidates": [dict(c, field=c.get("field", "ceo")) for c in cands]}


class VersionsTest(unittest.TestCase):
    A = "https://a.test/p"

    def at(self, builds, true_at, as_of="2030-01-01T00:00:00Z", field="ceo"):
        return T.values_at(builds, ts(as_of), true_at)[field]

    def test_single_version_holds_from_true_from(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))])]
        self.assertEqual(self.at(bs, "2025-06-01")["value"], "Dana Ruiz")
        self.assertEqual(self.at(bs, "2021-04-01")["value"], "Dana Ruiz")
        self.assertIsNone(self.at(bs, "2021-03-31")["value"])
        self.assertEqual(self.at(bs, "2021-03-31"), {"value": None, "true_from": None, "citations": []})

    def test_later_version_ends_the_earlier_on_its_true_from(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, versions=[ver(self.A, "2026-03-20", cand("Lee Park"))])]
        self.assertEqual(self.at(bs, "2026-03-19")["value"], "Dana Ruiz")
        self.assertEqual(self.at(bs, "2026-03-20")["value"], "Lee Park")
        self.assertEqual(self.at(bs, "2026-03-20")["true_from"], "2026-03-20")

    def test_later_version_with_earlier_true_from_replaces(self):
        # a correction: the page now says Lee Park held since 2021 -> Dana is replaced everywhere
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, versions=[ver(self.A, "2020-01-01", cand("Lee Park"))])]
        self.assertEqual(self.at(bs, "2025-06-01")["value"], "Lee Park")
        self.assertEqual(self.at(bs, "2021-04-01")["value"], "Lee Park")
        self.assertEqual(self.at(bs, "2020-06-01")["value"], "Lee Park")

    def test_equal_true_from_replaces(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, versions=[ver(self.A, "2021-04-01", cand("Lee Park"))])]
        self.assertEqual(self.at(bs, "2022-01-01")["value"], "Lee Park")

    def test_null_true_from_holds_never_and_replaces_everything(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, versions=[ver(self.A, None, cand("Lee Park"))])]
        self.assertIsNone(self.at(bs, "2025-06-01")["value"])
        bs = [build(T1, versions=[ver(self.A, None, cand("Dana Ruiz"))])]
        self.assertIsNone(self.at(bs, "2025-06-01")["value"])

    def test_a_version_without_candidates_still_ends_earlier(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, versions=[ver(self.A, "2026-03-20")])]
        self.assertEqual(self.at(bs, "2026-03-19")["value"], "Dana Ruiz")
        self.assertIsNone(self.at(bs, "2026-03-20")["value"])

    def test_version_between_earlier_ones(self):
        # v1 from 2021, v2 from 2026 (ends v1 on 2026), then v3 from 2023: replaces v2 (2026 >= 2023), ends v1 on 2023
        bs = [build(T1, versions=[ver(self.A, "2021-01-01", cand("V1"))]),
              build(T2, versions=[ver(self.A, "2026-01-01", cand("V2"))]),
              build(T3, versions=[ver(self.A, "2023-01-01", cand("V3"))])]
        self.assertEqual(self.at(bs, "2022-12-31")["value"], "V1")
        self.assertEqual(self.at(bs, "2023-01-01")["value"], "V3")
        self.assertEqual(self.at(bs, "2027-01-01")["value"], "V3")

    def test_as_of_limits_builds(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, versions=[ver(self.A, "2026-03-20", cand("Lee Park"))])]
        self.assertEqual(self.at(bs, "2026-04-01", as_of="2026-03-15T00:00:00Z")["value"], "Dana Ruiz")
        self.assertEqual(self.at(bs, "2026-04-01", as_of=T2)["value"], "Lee Park")

    def test_failed_builds_have_no_versions_used(self):
        bs = [build(T1, versions=[ver(self.A, "2021-04-01", cand("Dana Ruiz"))]),
              build(T2, status="failed", versions=[ver(self.A, "2026-03-20", cand("Lee Park"))])]
        self.assertEqual(self.at(bs, "2026-04-01")["value"], "Dana Ruiz")

    def test_selection_rule_over_versions_of_different_urls(self):
        bs = [build(T1, versions=[ver("https://a.test/own", "2021-04-01", cand("Dana Ruiz", url="https://a.test/own")),
                                  ver("https://b.test/agg", "2021-04-01", cand("Sam Ortiz", url="https://b.test/agg", kind="aggregator"))])]
        r = self.at(bs, "2025-01-01")
        self.assertEqual(r["value"], "Dana Ruiz")
        self.assertEqual([c["url"] for c in r["citations"]], ["https://a.test/own"])

    def test_only_candidates_with_the_chosen_value_are_cited(self):
        bs = [build(T1, versions=[ver("https://a.test/1", "2021-04-01", cand("Dana Ruiz", url="https://a.test/1")),
                                  ver("https://b.test/2", "2021-04-01", cand("Dana Ruiz", url="https://b.test/2", kind="news")),
                                  ver("https://c.test/3", "2021-04-01", cand("Sam Ortiz", url="https://c.test/3", kind="news"))])]
        self.assertEqual(len(self.at(bs, "2025-01-01")["citations"]), 2)

    def test_executives_values(self):
        bs = [build(T1, versions=[ver(self.A, "2025-09-01", cand("Ana Silva", title="cfo"), cand("Ben Okafor", title="cto"))])]
        for v in bs[0]["page_versions"]:
            for c in v["candidates"]:
                c["field"] = "executives"
        r = T.values_at(bs, ts("2030-01-01T00:00:00Z"), "2025-10-01")["executives"]
        self.assertEqual(r["value"], [{"title": "cfo", "name": "Ana Silva"}, {"title": "cto", "name": "Ben Okafor"}])
        self.assertEqual(r["true_from"], "2025-09-01")
        r = T.values_at(bs, ts("2030-01-01T00:00:00Z"), "2025-08-01")["executives"]
        self.assertEqual((r["value"], r["true_from"], r["citations"]), (None, None, []))

    def test_all_seven_fields_present(self):
        self.assertEqual(list(T.values_at([build(T1)], ts(T2), "2025-01-01")), list(T.ALL_FIELDS))


if __name__ == "__main__":
    unittest.main()

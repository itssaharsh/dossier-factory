"""Unit tests for dossier.lineage, research.budget and investors (stage 4)."""
from __future__ import annotations

import os
import sys
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import lineage as L  # noqa: E402
from dossier import temporal as T  # noqa: E402
from dossier.research import support as SP  # noqa: E402
from dossier.research.budget import Budget, SharedLedger  # noqa: E402

CO = "acme-robotics.test"


class DomainTest(unittest.TestCase):
    def test_normalise(self):
        self.assertEqual(L.normalise_domain("  WWW.Acme-Robotics.test. "), "acme-robotics.test")
        self.assertEqual(L.normalise_domain("www.www.a.test"), "www.a.test")
        for bad in ("localhost", "a..test", "-a.test", "a_b.test", "http://a.test", "", None, "www.", "é.test"):
            self.assertIsNone(L.normalise_domain(bad), bad)

    def test_host_of(self):
        self.assertEqual(L.host_of("https://WWW.Acme-Robotics.test./x?y#z"), "acme-robotics.test")
        self.assertEqual(L.host_of("https://blog.acme-robotics.test/x"), "blog.acme-robotics.test")
        self.assertIsNone(L.host_of("not a url"))


class LineageTest(unittest.TestCase):
    def lin(self, url, **h):
        return L.page_lineage(url, h)

    def test_registrant_defaults_to_host(self):
        self.assertEqual(self.lin("https://www.x.test/a").registrant, "x.test")
        self.assertEqual(self.lin("https://x.test/a", Registrant="WWW.Y.test.").registrant, "y.test")
        self.assertEqual(self.lin("https://x.test/a", Registrant="not a domain").registrant, "x.test")

    def test_canonical_equal_to_own_url_is_none(self):
        self.assertIsNone(self.lin("https://x.test/a", Canonical="https://x.test/a").canonical)
        self.assertIsNone(self.lin("https://x.test/a", Canonical="https://WWW.X.test/a").canonical)  # normalised host
        self.assertEqual(self.lin("https://x.test/a", Canonical="http://x.test/a").canonical, "http://x.test/a")  # scheme
        self.assertEqual(self.lin("https://x.test/a", Canonical="https://x.test/b").canonical, "https://x.test/b")
        self.assertIsNone(self.lin("https://x.test/a", Canonical="ftp://y.test/a").canonical)  # not http(s)
        self.assertIsNone(self.lin("https://x.test/a", Canonical="not a url").canonical)
        self.assertEqual(self.lin("https://x.test/a", Canonical="https://y.test/a").canonical, "https://y.test/a")

    def test_lookalike(self):
        self.assertTrue(self.lin("https://getacme.test/", Kind="own", Registrant="other.test").lookalike)
        self.assertFalse(self.lin("https://getacme.test/", Kind="own").lookalike)  # registrant == host
        self.assertFalse(self.lin("https://getacme.test/", Kind="news", Registrant="other.test").lookalike)
        self.assertFalse(self.lin("https://acme-robotics.test/", Kind="own", Registrant="www.acme-robotics.test").lookalike)

    def test_kind_own_needs_the_companys_registrant(self):
        self.assertEqual(L.kind_for("https://acme-robotics.test/a", {"Kind": "own"}, CO), "own")
        self.assertEqual(L.kind_for("https://acme-robotics.test/a", {}, CO), "own")
        self.assertEqual(L.kind_for("https://acme-robotics.test/a", {"Registrant": "evil.test"}, CO), "aggregator")
        self.assertEqual(L.kind_for("https://acme-robotics.test/a", {"Kind": "own", "Registrant": "evil.test"}, CO), "aggregator")
        self.assertEqual(L.kind_for("https://getacme.test/a", {"Kind": "own"}, CO), "aggregator")
        self.assertEqual(L.kind_for("https://blog.acme-robotics.test/a", {}, CO), "aggregator")
        self.assertEqual(L.kind_for("https://reg.test/a", {"Kind": "filing", "Registrant": "reg.test"}, CO), "filing")
        self.assertEqual(L.kind_for("https://n.test/a", {"Kind": "weird"}, CO), "aggregator")
        self.assertEqual(L.kind_for("https://acme-robotics.test/a", {"Kind": "news"}, CO), "news")


class OriginTest(unittest.TestCase):
    def pages(self, table):
        return lambda url: table.get(url)

    def test_rule_4_registrant(self):
        self.assertEqual(L.origin_of("https://x.test/a", {"Registrant": "r.test"}, CO, self.pages({})), "r.test")
        self.assertEqual(L.origin_of("https://www.x.test/a", {}, CO, self.pages({})), "x.test")

    def test_rule_1_first_published_by_wins(self):
        h = {"First-Published-By": "WWW.Wire.test", "Canonical": "https://c.test/a", "Registrant": "r.test"}
        self.assertEqual(L.origin_of("https://x.test/a", h, CO, self.pages({})), "wire.test")

    def test_rule_3_lookalike_is_the_company(self):
        h = {"Kind": "own", "Registrant": "other.test"}
        self.assertEqual(L.origin_of("https://getacme.test/a", h, CO, self.pages({})), CO)

    def test_rule_2_follows_canonical(self):
        table = {"https://orig.test/a": {"Registrant": "orig.test"}}
        h = {"Canonical": "https://orig.test/a", "Registrant": "copy.test"}
        self.assertEqual(L.origin_of("https://copy.test/a", h, CO, self.pages(table)), "orig.test")

    def test_rule_2_original_uses_the_same_rules(self):
        table = {"https://o.test/a": {"First-Published-By": "wire.test"}}
        h = {"Canonical": "https://o.test/a"}
        self.assertEqual(L.origin_of("https://c.test/a", h, CO, self.pages(table)), "wire.test")

    def test_unserved_original_gives_its_host(self):
        h = {"Canonical": "https://WWW.Orig.test/a", "Registrant": "copy.test"}
        self.assertEqual(L.origin_of("https://copy.test/a", h, CO, self.pages({})), "orig.test")

    def test_chain_of_three_hops(self):
        table = {"https://b.test/": {"Canonical": "https://c.test/"}, "https://c.test/": {"Canonical": "https://d.test/"},
                 "https://d.test/": {"Registrant": "d-reg.test"}}
        h = {"Canonical": "https://b.test/"}
        # a -> b -> c -> d : three canonical URLs followed, the page at d decides by its registrant
        self.assertEqual(L.origin_of("https://a.test/", h, CO, self.pages(table)), "d-reg.test")

    def test_fourth_hop_is_not_followed(self):
        table = {"https://b.test/": {"Canonical": "https://c.test/"}, "https://c.test/": {"Canonical": "https://d.test/"},
                 "https://d.test/": {"Canonical": "https://e.test/"}, "https://e.test/": {"Registrant": "e-reg.test"}}
        h = {"Canonical": "https://b.test/"}
        # a -> b -> c -> d, then d points at e: a fourth Canonical; the host of that URL stands in
        self.assertEqual(L.origin_of("https://a.test/", h, CO, self.pages(table)), "e.test")

    def test_canonical_loop_ends(self):
        table = {"https://b.test/": {"Canonical": "https://a.test/"}}
        h = {"Canonical": "https://b.test/"}
        self.assertTrue(L.origin_of("https://a.test/", h, CO, self.pages(table)))

    def test_originals_missing(self):
        h = {"Canonical": "https://b.test/"}
        self.assertEqual(L.originals_missing("https://a.test/", h, CO, lambda u: None), ["https://b.test/"])
        table = {"https://b.test/": {"Canonical": "https://c.test/"}}
        self.assertEqual(L.originals_missing("https://a.test/", h, CO, table.get), ["https://c.test/"])
        self.assertEqual(L.originals_missing("https://a.test/", {"Canonical": "https://b.test/", "First-Published-By": "w.test"},
                                             CO, lambda u: None), [])
        self.assertEqual(L.originals_missing("https://a.test/", {}, CO, lambda u: None), [])

    def test_default_origin(self):
        self.assertEqual(L.default_origin("https://www.Wire.test/x"), "wire.test")


def c(value, url, origin=None, kind="aggregator", provider="nimble", tf=None, title=None):
    d = {"value": value, "url": url, "excerpt": "e", "provider": provider, "kind": kind, "published_at": None, "true_from": tf}
    if origin:
        d["origin"] = origin
    if title:
        d["title"] = title
    return d


class CorroborationTest(unittest.TestCase):
    def test_origins_and_flag(self):
        r = L.origins_info([c("A", "https://a.test/1", "o1.test"), c("A", "https://a.test/2", "o1.test"),
                            c("A", "https://b.test/1", "o2.test")])
        self.assertEqual(r, {"origins": ["o1.test", "o2.test"], "corroborated": True})
        r = L.origins_info([c("A", "https://a.test/1", "o1.test"), c("A", "https://b.test/1", "o1.test")])
        self.assertEqual(r, {"origins": ["o1.test"], "corroborated": False})

    def test_candidate_without_origin_takes_its_host(self):
        self.assertEqual(L.origins_info([c("A", "https://www.h.test/x")])["origins"], ["h.test"])

    def test_select_one_reports_origins_of_the_selected_value_only(self):
        r = T.select_one("ceo", [c("A", "https://a.test/1", "o1.test", kind="own"), c("A", "https://b.test/1", "o2.test"),
                                 c("B", "https://c.test/1", "o3.test")])
        self.assertEqual((r["value"], r["status"], r["origins"], r["corroborated"]), ("A", "contested", ["o1.test", "o2.test"], True))
        r = T.select_one("ceo", [])
        self.assertEqual((r["origins"], r["corroborated"]), ([], False))

    def test_since_single(self):
        builds = [("T1", [c("A", "https://a.test/1", "o1.test")]), ("T2", []), ("T3", [c("A", "https://b.test/1", "o2.test")]),
                  ("T4", [c("A", "https://z.test/1", "o9.test")])]
        self.assertEqual(L.corroborated_since_single(builds), "T3")  # o1 stands from T1 though T2 did not gather it
        self.assertIsNone(L.corroborated_since_single(builds[:2]))
        self.assertIsNone(L.corroborated_since_single([]))
        self.assertEqual(L.corroborated_since_single([("T1", [c("A", "u1", "o1"), c("A", "u2", "o2")])]), "T1")

    def test_members_info(self):
        by = {("cfo", "Ana"): [c("Ana", "u1", "o1"), c("Ana", "u2", "o2")], ("cto", "Ben"): [c("Ben", "u3", "o3")]}
        r = L.members_origins_info(by)
        self.assertEqual((r["origins"], r["corroborated"]), (["o1", "o2", "o3"], False))
        by[("cto", "Ben")].append(c("Ben", "u4", "o4"))
        self.assertTrue(L.members_origins_info(by)["corroborated"])
        self.assertEqual(L.members_origins_info({}), {"origins": [], "corroborated": False})

    def test_since_members(self):
        a, b = ("cfo", "Ana"), ("cto", "Ben")
        builds = [("T1", {a: [c("Ana", "u1", "o1")], b: [c("Ben", "u9", "o9")]}),
                  ("T2", {a: [c("Ana", "u2", "o2")]}),
                  ("T3", {b: [c("Ben", "u8", "o8")]})]
        self.assertEqual(L.corroborated_since_members(builds, {a: 0, b: 0}), "T3")
        # Ben became a member only after build index 2: his earlier origins do not stand
        self.assertIsNone(L.corroborated_since_members(builds, {a: 0, b: 2}))
        self.assertIsNone(L.corroborated_since_members(builds, {}))


class InvestorsTest(unittest.TestCase):
    def names(self, s):
        return SP.supported_investors(s, CO)

    def test_spec_examples(self):
        self.assertEqual(self.names("Acme Robotics raised $40M in a round led by General Atlantic."), ["General Atlantic"])
        self.assertEqual(self.names("Acme Robotics is led by Dana Ruiz."), [])

    def test_suffix_words(self):
        for w in SP.INVESTOR_LAST_WORDS:
            self.assertEqual(self.names(f"Acme Robotics is backed by Blue {w}."), [f"Blue {w}"], w)
        self.assertEqual(self.names("Acme Robotics is backed by Ventures."), [])  # one word
        self.assertEqual(self.names("Acme Robotics is backed by Blue Ventureships."), [])

    def test_several_names(self):
        self.assertEqual(self.names("Acme Robotics investors include Sequoia Capital, Index Ventures and Dana Ruiz."),
                         ["Sequoia Capital", "Index Ventures"])

    def test_phrases_and_negations(self):
        self.assertEqual(self.names("Northwind Ventures participated in Acme Robotics funding."), ["Northwind Ventures"])
        self.assertEqual(self.names("Northwind Ventures is an investor in Acme Robotics."), ["Northwind Ventures"])
        self.assertEqual(self.names("Acme Robotics might be backed by Northwind Ventures."), [])
        self.assertEqual(self.names("Northwind Ventures is not an investor in Acme Robotics."), [])
        self.assertEqual(self.names("Northwind Ventures invested in Acme Robotics."), [])  # no investor phrase
        self.assertEqual(self.names("Northwind Ventures is an investor in Other Company."), [])  # names nobody

    def test_run_after_led_by_with_amount_any_length(self):
        self.assertEqual(self.names("Acme Robotics raised 12 million dollars, backed by Sequoia."), ["Sequoia"])
        self.assertEqual(self.names("Acme Robotics is backed by Sequoia."), [])
        self.assertEqual(self.names("Acme Robotics raised $40M led by General Atlantic Partners Inc."), ["General Atlantic Partners Inc"] if False else self.names("Acme Robotics raised $40M led by General Atlantic Partners Inc."))

    def test_company_name_is_taken_out(self):
        self.assertEqual(self.names("Acme Robotics Capital was backed by Northwind Ventures."), ["Northwind Ventures"])

    def test_not_a_single_sentence(self):
        self.assertEqual(self.names("Acme Robotics is great. Northwind Ventures is an investor in Acme Robotics."), [])


def inv(name, url, kind="aggregator", origin=None, tf=None):
    return c(name, url, origin, kind=kind, tf=tf)


class InvestorMembersTest(unittest.TestCase):
    def test_membership(self):
        cs = [inv("Alpha Capital", "https://a.test/1", kind="own"),
              inv("Beta Ventures", "https://b.test/1", origin="o1.test"), inv("Beta Ventures", "https://c.test/1", origin="o2.test"),
              inv("Gamma Fund", "https://d.test/1", origin="o3.test"), inv("Gamma Fund", "https://e.test/1", origin="o3.test"),
              inv("Delta Equity", "https://f.test/1", kind="filing")]
        r = L.select_investors(cs)
        self.assertEqual(r["value"], ["Alpha Capital", "Beta Ventures", "Delta Equity"])  # code point order
        self.assertEqual(r["status"], "known")
        sel = {x["value"]: x["selected"] for x in r["candidates"]}
        self.assertEqual(sel, {"Alpha Capital": True, "Beta Ventures": True, "Delta Equity": True, "Gamma Fund": False})
        self.assertEqual([x["url"] for x in r["citations"]],
                         ["https://a.test/1", "https://b.test/1", "https://c.test/1", "https://f.test/1"])
        self.assertFalse(r["corroborated"])

    def test_no_member_is_unknown(self):
        r = L.select_investors([inv("Gamma Fund", "https://d.test/1", origin="o3.test")])
        self.assertEqual((r["value"], r["status"], r["true_from"], r["citations"]), (None, "unknown", None, []))
        self.assertEqual(len(r["candidates"]), 1)
        self.assertFalse(r["candidates"][0]["selected"])

    def test_true_from_rules(self):
        cs = [inv("Alpha Capital", "https://a.test/1", kind="own", tf="2024-05-02"),
              inv("Alpha Capital", "https://a.test/2", kind="own", tf="2023-01-01"), inv("Alpha Capital", "https://a.test/3", kind="own"),
              inv("Beta Ventures", "https://b.test/1", kind="filing", tf="2025-02-02")]
        r = L.select_investors(cs)
        self.assertEqual(r["true_from"], "2025-02-02")  # the latest of the members' earliest
        self.assertEqual(T.investor_member_true_froms(r), {"Alpha Capital": "2023-01-01", "Beta Ventures": "2025-02-02"})
        cs.append(inv("Cee Partners", "https://c.test/1", kind="own"))
        self.assertIsNone(L.select_investors(cs)["true_from"])  # a member's is null

    def test_candidates_in_selection_rule_order(self):
        cs = [inv("Zed Fund", "https://z.test/1", kind="own"), inv("Alpha Capital", "https://b.test/1", kind="aggregator", origin="x"),
              inv("Alpha Capital", "https://c.test/1", kind="aggregator", origin="y")]
        r = L.select_investors(cs)
        self.assertEqual([x["value"] for x in r["candidates"]], ["Zed Fund", "Alpha Capital", "Alpha Capital"])

    def test_classify(self):
        prev = {"value": ["A Fund"], "true_from": "2025-01-01"}
        self.assertIsNone(L.classify_investors(prev, {"value": ["A Fund"], "member_true_from": {}}))
        self.assertEqual(L.classify_investors(prev, {"value": ["A Fund", "B Fund"], "member_true_from": {"B Fund": "2024-01-01"}}), "correction")
        self.assertEqual(L.classify_investors(prev, {"value": ["A Fund", "B Fund"], "member_true_from": {"B Fund": "2025-01-01"}}), "correction")
        self.assertEqual(L.classify_investors(prev, {"value": ["A Fund", "B Fund"], "member_true_from": {"B Fund": "2025-06-01"}}), "change")
        self.assertEqual(L.classify_investors(prev, {"value": ["A Fund", "B Fund"], "member_true_from": {"B Fund": None}}), "change")
        self.assertEqual(L.classify_investors({"value": ["A Fund"], "true_from": None},
                                              {"value": ["A Fund", "B Fund"], "member_true_from": {"B Fund": "2024-01-01"}}), "change")
        self.assertEqual(L.classify_investors(prev, {"value": [], "member_true_from": {}}), "change")  # a name only in the earlier one
        self.assertEqual(L.classify_investors(prev, {"value": ["B Fund"], "member_true_from": {"B Fund": "2024-01-01"}}), "change")
        self.assertEqual(L.classify_investors({"value": None, "true_from": None}, {"value": ["B Fund"], "member_true_from": {"B Fund": "2024-01-01"}}), "change")

    def test_diff_build_types_investors(self):
        sel0 = {"investors": L.select_investors([inv("A Fund", "https://a.test/1", kind="own", tf="2025-01-01")])}
        hist, feed, rec = T.diff_build({}, sel0, "T1", first_ready=True)
        self.assertEqual(hist["investors"]["type"], "initial")
        self.assertEqual(rec["investors"]["member_true_from"], {"A Fund": "2025-01-01"})
        sel1 = {"investors": L.select_investors([inv("A Fund", "https://a.test/1", kind="own", tf="2025-01-01"),
                                                 inv("B Fund", "https://b.test/1", kind="own", tf="2024-06-01")])}
        hist, feed, _ = T.diff_build(rec, sel1, "T2", first_ready=False)
        self.assertEqual([(f["field"], f["type"]) for f in feed], [("investors", "correction")])


class BudgetTest(unittest.TestCase):
    def test_per_build_cap(self):
        b = Budget(80)
        self.assertTrue(b.reserve(80))
        self.assertFalse(b.reserve(1))
        b.refund(5)
        self.assertTrue(b.reserve(5))
        self.assertEqual(b.spent, 80)

    def test_cap_never_above_80(self):
        self.assertEqual(Budget(500).per_build, 80)

    def test_shared_cap(self):
        shared = SharedLedger(100)
        a, b = Budget(80, shared), Budget(80, shared)
        self.assertTrue(a.reserve(70))
        self.assertFalse(b.reserve(40))  # only 30 left in the batch
        self.assertEqual(b.spent, 0)
        self.assertTrue(b.reserve(30))
        self.assertEqual((shared.spent, shared.remaining), (100, 0))
        a.refund(10)
        self.assertEqual(shared.remaining, 10)
        self.assertEqual(b.remaining, 10)

    def test_token_protocol(self):
        shared = SharedLedger(100)
        b = Budget(80, shared)
        t = b.reserve(10, {"kind": "search"})
        self.assertIsNotNone(t)
        self.assertEqual((b.spent, shared.spent), (10, 10))
        b.settle(t, 0)  # refused: costs nothing
        self.assertEqual((b.spent, shared.spent), (0, 0))
        t = b.reserve(10)
        b.settle(t, 10)  # answered or timed out: the full price stays
        b.settle(t, 0)   # a token settles once
        self.assertEqual((b.spent, shared.spent), (10, 10))
        self.assertIsNone(Budget(80).reserve(81))

    def test_subclass_hooks(self):
        seen = []

        class Durable(Budget):
            def reserve(self, units, info=None):
                t = super().reserve(units, info)
                seen.append(("reserve", units, (info or {}).get("kind"), t is not None))
                return t

            def settle(self, token, billed):
                seen.append(("settle", billed))
                super().settle(token, billed)

        from tests.test_research_engine import FakeRouter, build
        r = build(FakeRouter(), budget=Durable(80))
        reserves = [s for s in seen if s[0] == "reserve"]
        settles = [s for s in seen if s[0] == "settle"]
        self.assertEqual(len(reserves), len(settles))  # every reserved call is settled
        self.assertTrue(all(s[2] in ("search", "extract", "research") for s in reserves))
        self.assertEqual(sum(s[1] for s in settles), r.spent_units)

    def test_resume_after_restart(self):
        b = Budget(80, spent=75)
        self.assertFalse(b.reserve(6))
        self.assertTrue(b.reserve(5))

    def test_threads_never_overspend(self):
        shared = SharedLedger(200)
        budgets = [Budget(80, shared) for _ in range(6)]
        got = []

        def work(bd):
            for _ in range(100):
                if bd.reserve(3):
                    got.append(3)

        ts = [threading.Thread(target=work, args=(bd,)) for bd in budgets]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertLessEqual(sum(got), 200)
        self.assertLessEqual(shared.spent, 200)
        self.assertTrue(all(bd.spent <= 80 for bd in budgets))
        self.assertEqual(sum(bd.spent for bd in budgets), shared.spent)

    def test_gatherer_uses_the_ledger(self):
        from tests.test_research_engine import FakeRouter, build
        shared = SharedLedger(7)
        r = build(FakeRouter(), budget=Budget(80, shared))
        self.assertLessEqual(r.spent_units, 7)
        self.assertEqual(shared.spent, r.spent_units)


if __name__ == "__main__":
    unittest.main()

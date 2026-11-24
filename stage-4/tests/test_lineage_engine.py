"""Stage 4 engine: origins, lookalikes, investors, provider failure."""
from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import research  # noqa: E402
from dossier.research import decide  # noqa: E402
from tests.test_research_engine import FakeRouter, build, provider_error  # noqa: E402

D = "acme-robotics.test"
ABOUT = "https://acme-robotics.test/about"


def ev(pages, originals=None):
    e = decide.Evidence(D)
    for url, text in pages.items():
        e.add_text(url, "nimble", text, complete=True)
    for url, text in (originals or {}).items():
        e.add_original(url, text)
    return e


class OriginsTest(unittest.TestCase):
    def test_candidate_origin_follows_canonical(self):
        e = ev({"https://copy.test/a": "Kind: news\nRegistrant: copy.test\nCanonical: https://orig.test/a\n\n"
                                       "Acme Robotics was founded in 2014."},
               originals={"https://orig.test/a": "Kind: news\nRegistrant: orig.test\n\nAcme Robotics was founded in 2014."})
        f = e.decide()["founded_year"]
        self.assertEqual(f["candidates"][0]["origin"], "orig.test")
        self.assertEqual(f["origins"], ["orig.test"])
        self.assertFalse(f["corroborated"])
        self.assertEqual(e.missing_originals(), [])

    def test_missing_original_is_reported_until_served_or_failed(self):
        e = ev({"https://copy.test/a": "Kind: news\nCanonical: https://orig.test/a\n\nAcme Robotics was founded in 2014."})
        self.assertEqual(e.missing_originals(), ["https://orig.test/a"])
        e.failed_originals.add("https://orig.test/a")
        self.assertEqual(e.missing_originals(), [])
        self.assertEqual(e.decide()["founded_year"]["candidates"][0]["origin"], "orig.test")  # host stands in

    def test_two_copies_of_one_source_are_not_corroboration(self):
        e = ev({"https://a.test/x": "Kind: news\nCanonical: https://orig.test/a\n\nAcme Robotics was founded in 2014.",
                "https://b.test/x": "Kind: news\nFirst-Published-By: orig.test\n\nAcme Robotics was founded in 2014."},
               originals={"https://orig.test/a": "Registrant: orig.test"})
        f = e.decide()["founded_year"]
        self.assertEqual(f["origins"], ["orig.test"])
        self.assertFalse(f["corroborated"])

    def test_independent_origins_corroborate(self):
        e = ev({"https://a.test/x": "Kind: news\n\nAcme Robotics was founded in 2014.",
                "https://b.test/x": "Kind: aggregator\n\nAcme Robotics was founded in 2014."})
        f = e.decide()["founded_year"]
        self.assertEqual((f["origins"], f["corroborated"]), (["a.test", "b.test"], True))

    def test_lookalike_reports_aggregator_and_the_companys_origin(self):
        e = ev({"https://getacme-robotics.test/a": "Kind: own\nRegistrant: other.test\n\nAcme Robotics was founded in 2014."})
        c = e.decide()["founded_year"]["candidates"][0]
        self.assertEqual((c["kind"], c["origin"]), ("aggregator", D))

    def test_own_requires_the_companys_registrant(self):
        e = ev({ABOUT: "Kind: own\nRegistrant: someone.test\n\nAcme Robotics was founded in 2014.",
                "https://acme-robotics.test/team": "Kind: own\n\nAcme Robotics was founded in 2015."})
        by = {c["value"]: c["kind"] for c in e.decide()["founded_year"]["candidates"]}
        self.assertEqual(by, {2014: "aggregator", 2015: "own"})
        self.assertEqual(e.decide()["founded_year"]["value"], 2015)

    def test_page_versions_carry_lineage(self):
        e = ev({"https://copy.test/a": "Kind: news\nRegistrant: copy.test\nCanonical: https://orig.test/a\nFirst-Published-By: w.test\n\nNothing."})
        v = e.page_versions()[0]
        self.assertEqual((v["registrant"], v["canonical"], v["first_published_by"], v["lookalike"], v["origin"]),
                         ("copy.test", "https://orig.test/a", "w.test", False, "w.test"))

    def test_executives_origins_follow_members(self):
        e = ev({"https://acme-robotics.test/t": "Kind: own\n\nAna Silva is the chief financial officer of Acme Robotics.",
                "https://b.test/t": "Kind: news\n\nAcme Robotics CFO: Ana Silva."})
        x = e.decide()["executives"]
        self.assertEqual((x["origins"], x["corroborated"]), (["acme-robotics.test", "b.test"], True))


class InvestorsEngineTest(unittest.TestCase):
    def test_investor_candidates_and_membership(self):
        e = ev({"https://acme-robotics.test/i": "Kind: own\n\nAcme Robotics is backed by Northwind Ventures.",
                "https://n.test/1": "Kind: news\n\nAcme Robotics raised $40M in a round led by General Atlantic.",
                "https://m.test/1": "Kind: news\n\nAcme Robotics investors include Bluebird Capital.",
                "https://k.test/1": "Kind: aggregator\n\nAcme Robotics investors include Bluebird Capital."})
        x = e.decide()["investors"]
        self.assertEqual(x["value"], ["Bluebird Capital", "Northwind Ventures"])  # General Atlantic: one news origin
        self.assertEqual(sorted(c["value"] for c in x["candidates"]),
                         ["Bluebird Capital", "Bluebird Capital", "General Atlantic", "Northwind Ventures"])

    def test_research_claim_is_never_an_investor_candidate(self):
        ans = {"structured": {"ceo": "X Y"}, "citations": [{"url": "https://reg.test/e", "field": "ceo",
                                                              "excerpt": "Acme Robotics is backed by Northwind Ventures."}]}
        r = build(FakeRouter(pages={ABOUT: "Kind: own\n\nAcme Robotics is based in Lisbon."}, research=ans))
        self.assertIsNone(r.fields["investors"]["value"])


class FetchOriginsTest(unittest.TestCase):
    def test_build_fetches_the_original_a_copy_needs(self):
        pages = {"https://copy.test/a": "Kind: news\nCanonical: https://orig.test/a\n\nAcme Robotics was founded in 2014.",
                 "https://orig.test/a": "Kind: news\nRegistrant: orig.test\n\nOther text."}
        hidden = {"https://orig.test/a"}
        fr = FakeRouter(pages=pages)
        import tests.test_research_engine as te
        with mock.patch.object(te, "HIDDEN", hidden):
            r = build(fr)
        extracts = [c for c in fr.log if c["kind"] == "extract"]
        self.assertIn(["https://orig.test/a"], [c["urls"] for c in extracts])
        self.assertEqual(r.fields["founded_year"]["candidates"][0]["origin"], "orig.test")
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_unserved_original_costs_its_unit_and_falls_back_to_the_host(self):
        pages = {"https://copy.test/a": "Kind: news\nCanonical: https://gone.test/a\n\nAcme Robotics was founded in 2014."}
        fr = FakeRouter(pages=pages)
        r = build(fr)
        self.assertEqual(r.fields["founded_year"]["candidates"][0]["origin"], "gone.test")
        gone = [c for c in r.calls if c["kind"] == "extract" and c["urls"] == ["https://gone.test/a"]]
        self.assertEqual([c["units"] for c in gone], [1])


class FlakyRouter(FakeRouter):
    def __init__(self, fail=(), **kw):
        super().__init__(**kw)
        self.fail = set(fail)  # entries like ("nimble", "search")

    def search(self, query, provider="nimble", **kw):
        if (provider, "search") in self.fail:
            self.log.append({"kind": "search", "query": query, "depth": kw.get("search_depth"), "provider": provider})
            raise provider_error(500)
        return super().search(query, provider=provider, **kw)

    def extract(self, urls, provider="nimble", **kw):
        if (provider, "extract") in self.fail:
            self.log.append({"kind": "extract", "urls": list(urls), "provider": provider})
            raise provider_error(503)
        return super().extract(urls, provider=provider, **kw)

    def submit_research(self, *a, **kw):
        if ("nimble", "research") in self.fail:
            self.log.append({"kind": "research"})
            raise provider_error(500)
        return super().submit_research(*a, **kw)


class ProviderFailureTest(unittest.TestCase):
    PAGES = {ABOUT: "Kind: own\n\nAcme Robotics is based in Lisbon. Acme Robotics was founded in 2014.",
             "https://acme-robotics.test/team": "Kind: own\n\nDana Ruiz has led Acme Robotics as chief executive."}

    def test_tavily_failing_everywhere_changes_nothing(self):
        with mock.patch.dict(os.environ, {"TAVILY_API_KEY": "x"}):
            fr = FlakyRouter(fail={("tavily", "search"), ("tavily", "extract")}, pages=self.PAGES)
            r = build(fr)
        self.assertTrue(r.ok)
        self.assertEqual(r.fields["hq_city"]["value"], "Lisbon")
        self.assertEqual(r.fields["ceo"]["value"], "Dana Ruiz")

    def test_research_failing_still_completes_with_search_and_extract_evidence(self):
        fr = FlakyRouter(fail={("nimble", "research")}, pages=self.PAGES)
        r = build(fr)
        self.assertTrue(r.ok)
        self.assertEqual(r.fields["founded_year"]["value"], 2014)
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_nimble_down_uses_tavily(self):
        with mock.patch.dict(os.environ, {"TAVILY_API_KEY": "x"}):
            fr = FlakyRouter(fail={("nimble", "search"), ("nimble", "extract"), ("nimble", "research")}, pages=self.PAGES)
            r = build(fr)
        self.assertTrue(r.ok)
        self.assertTrue(any(c["provider"] == "tavily" for c in r.calls if c.get("units")))
        self.assertTrue(any(c["kind"] == "extract" and c["provider"] == "tavily" and c["units"] == 2 for c in r.calls))
        self.assertEqual(r.fields["hq_city"]["value"], "Lisbon")
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_every_provider_failing_is_failed(self):
        with mock.patch.dict(os.environ, {"TAVILY_API_KEY": "x"}):
            fr = FlakyRouter(fail={("nimble", "search"), ("nimble", "extract"), ("nimble", "research"),
                                   ("tavily", "search"), ("tavily", "extract")}, pages=self.PAGES)
            r = build(fr)
        self.assertFalse(r.ok)
        self.assertEqual(r.spent_units, 0)
        for f in research.FIELD_NAMES8:
            self.assertIsNone(r.fields[f]["value"])


if __name__ == "__main__":
    unittest.main()

"""Stage 2: candidates, page kind and publication time, browser (rendered) text."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import research, selection  # noqa: E402
from dossier.research import decide, migrate  # noqa: E402
from tests.test_research_engine import FakeRouter, build  # noqa: E402

D = "acme-robotics.test"


class RenderRouter(FakeRouter):
    """Pages may be (static_text, browser_text): search/extract serve the static one, render the other."""

    def __init__(self, pages, rendered=None, **kw):
        super().__init__(pages=pages, **kw)
        self.rendered = rendered or {}
        self.render_calls = []

    def extract(self, urls, provider="nimble", timeout=None, provider_options=None, **kw):
        if provider_options and provider_options.get("render"):
            self.render_calls.append(urls[0])
            url = urls[0]
            text = self.rendered.get(url, self.pages.get(url))
            from types import SimpleNamespace as NS
            return NS(raw=[{"data": {"markdown": text}}], documents=[NS(url=url, content=text)])
        return super().extract(urls, provider=provider, timeout=timeout, **kw)


STATIC = ("Kind: own\n\nAcme Robotics is based in Austin. Turn on JavaScript to view the latest numbers. "
          "Acme Robotics was founded in 2014.")
BROWSER = "Kind: own\n\nAcme Robotics is based in Plzen. Acme Robotics was founded in 2014."
ABOUT = "https://acme-robotics.test/about"


class RenderTest(unittest.TestCase):
    def test_script_filled_page_is_read_rendered(self):
        fr = RenderRouter({ABOUT: STATIC}, rendered={ABOUT: BROWSER})
        r = build(fr)
        self.assertEqual(fr.render_calls, [ABOUT])
        self.assertEqual(r.fields["hq_city"]["value"], "Plzen")
        self.assertEqual([c["value"] for c in r.fields["hq_city"]["candidates"]], ["Plzen"])  # not Austin
        self.assertEqual(r.fields["founded_year"]["value"], 2014)
        renders = [c for c in r.calls if c["kind"] == "extract" and c.get("render")]
        self.assertEqual([c["units"] for c in renders], [3])

    def test_plain_page_is_not_rendered(self):
        fr = RenderRouter({ABOUT: "Kind: own\n\nAcme Robotics is based in Lisbon."})
        build(fr)
        self.assertEqual(fr.render_calls, [])

    def test_render_budget_is_respected(self):
        pages = {f"https://acme-robotics.test/p{i}": STATIC for i in range(8)}
        fr = RenderRouter(pages)
        r = build(fr)
        self.assertLessEqual(r.spent_units, 80)
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_marker_detection(self):
        for t in ("Turn on JavaScript to view the latest numbers.", "Numbers shown here update in real time.",
                  "Figures on this page load live.", "Current figures: loading."):
            self.assertTrue(decide.has_js_marker("Kind: own\n\n" + t), t)
        self.assertFalse(decide.has_js_marker("Kind: own\n\nAcme Robotics is based in Lisbon."))
        self.assertFalse(decide.has_js_marker("Kind: own\nFacts: {\"x\": \"JavaScript\"}\n\nPlain."))


class CandidateTest(unittest.TestCase):
    def ev(self, pages):
        e = decide.Evidence(D)
        for url, text in pages.items():
            e.add_text(url, "nimble", text, complete=True)
        return e

    def test_every_value_every_page_once(self):
        e = self.ev({
            "https://acme-robotics.test/a": "Kind: own\nPublished: 2026-01-10T00:00:00Z\n\n"
                                            "Dana Ruiz has led Acme Robotics as chief executive.\n"
                                            "Acme Robotics CEO: Dana Ruiz.",
            "https://bizdata.test/x": "Kind: aggregator\nPublished: 2026-02-20T00:00:00+00:00\n\nAcme Robotics CEO: Sam Ortiz."})
        f = e.decide()["ceo"]
        self.assertEqual([(c["value"], c["url"]) for c in f["candidates"]],
                         [("Dana Ruiz", "https://acme-robotics.test/a"), ("Sam Ortiz", "https://bizdata.test/x")])
        self.assertEqual(f["value"], "Dana Ruiz")
        self.assertEqual(f["candidates"][0]["published_at"], "2026-01-10T00:00:00+00:00")
        self.assertEqual(f["candidates"][0]["kind"], "own")
        self.assertEqual(len(f["citations"]), 1)

    def test_www_host_is_own_but_a_subdomain_is_not(self):
        e = self.ev({
            "https://www.acme-robotics.test/a": "Acme Robotics was founded in 2014.",
            "https://WWW.Acme-Robotics.test./b": "Acme Robotics was founded in 2015.",
            "https://blog.acme-robotics.test/c": "Acme Robotics was founded in 2016.",
            "https://www.www.acme-robotics.test/d": "Acme Robotics was founded in 2017."})
        by = {c["value"]: c["kind"] for c in e.decide()["founded_year"]["candidates"]}
        self.assertEqual(by, {2014: "own", 2015: "own", 2016: "aggregator", 2017: "aggregator"})

    def test_default_kind_and_bad_headers(self):
        e = self.ev({
            "https://acme-robotics.test/a": "Acme Robotics was founded in 2014.",
            "https://blog.acme-robotics.test/b": "Kind: weird\nPublished: 2026-01-01\n\nAcme Robotics was founded in 2015.",
            "https://other.test/c": "Kind: filing\nPublished: not a time\n\nAcme Robotics was founded in 2016."})
        by = {c["value"]: c for c in e.decide()["founded_year"]["candidates"]}
        self.assertEqual(by[2014]["kind"], "own")          # no Kind line, host is the company's domain
        self.assertEqual(by[2015]["kind"], "aggregator")   # unlisted value; host blog.acme-robotics.test is not the domain
        self.assertIsNone(by[2015]["published_at"])        # not RFC 3339
        self.assertEqual(by[2016]["kind"], "filing")
        self.assertIsNone(by[2016]["published_at"])

    def test_filing_and_own_rank_equal_then_recency(self):
        e = self.ev({
            "https://acme-robotics.test/a": "Kind: own\nPublished: 2026-01-01T00:00:00Z\n\nAcme Robotics was founded in 2014.",
            "https://register.test/a": "Kind: filing\nPublished: 2026-03-01T00:00:00Z\n\nAcme Robotics was founded in 2013."})
        f = e.decide()["founded_year"]
        self.assertEqual(f["value"], 2013)
        self.assertEqual(f["candidates"][0]["url"], "https://register.test/a")

    def test_higher_authority_beats_recent_news(self):
        e = self.ev({
            "https://acme-robotics.test/a": "Kind: own\n\nAcme Robotics was founded in 2014.",
            "https://news.test/a": "Kind: news\nPublished: 2030-01-01T00:00:00Z\n\nAcme Robotics was founded in 2013."})
        self.assertEqual(e.decide()["founded_year"]["value"], 2014)

    def test_header_text_is_never_a_candidate(self):
        e = self.ev({"https://acme-robotics.test/a": "Kind: own\nFacts: {\"ceo\": \"Dana Ruiz\"}\n\nNothing here."})
        self.assertEqual(e.decide()["ceo"]["candidates"], [])

    def test_build_result_shape(self):
        r = build(FakeRouter())
        for f in research.FIELD_NAMES8:
            self.assertEqual(set(r.fields[f]), {"value", "true_from", "citations", "candidates", "origins", "corroborated"})
            for c in r.fields[f]["candidates"]:
                self.assertEqual(set(c) - {"title"}, {"value", "url", "excerpt", "provider", "kind", "published_at",
                                                      "true_from", "origin"})
            if r.fields[f]["candidates"]:
                self.assertEqual(r.fields[f]["value"], r.fields[f]["candidates"][0]["value"])


class MigrateTest(unittest.TestCase):
    def test_derive_candidates_from_served_text(self):
        pages = [
            {"url": "https://a.test/x", "provider": "nimble", "title": "t",
             "text": "Kind: news\nPublished: 2026-01-01T00:00:00Z\n\nAcme Robotics was founded in 2014. Acme Robotics is based in Lisbon."},
            {"url": "https://a.test/x", "provider": "nimble", "title": "t",
             "text": "Acme Robotics was founded in 2014. Acme Robotics is based in Lis"},  # a cut-off snippet
            {"url": "https://b.test/y", "provider": "tavily", "title": "t", "text": "Acme Robotics CEO: Sam Ortiz."},
            {"url": "https://a.test/x", "provider": "nimble", "title": "", "text": "Acme Robotics was founded in 2014.",
             "partial": True},
        ]
        out = migrate.derive_candidates(D, pages)
        self.assertEqual([(c["value"], c["url"], c["kind"], c["published_at"]) for c in out["founded_year"]],
                         [(2014, "https://a.test/x", None, None)])  # RUL2-8: kind/published_at null
        self.assertEqual([c["value"] for c in out["hq_city"]], ["Lisbon"])
        self.assertEqual(out["ceo"][0]["provider"], "tavily")
        self.assertIsNone(out["ceo"][0]["kind"])
        self.assertIsNone(out["ceo"][0]["published_at"])
        self.assertEqual(out["legal_name"], [])
        # the research citation snippet (partial) is served text: its page gets a candidate
        out2 = migrate.derive_candidates(D, [{"url": "https://reg.test/e", "provider": "nimble", "title": "",
                                             "text": "Acme Robotics was incorporated in 2008.", "partial": True}])
        self.assertEqual([(c["value"], c["url"]) for c in out2["founded_year"]], [(2008, "https://reg.test/e")])
        sel = selection.select_field(out["ceo"], "2026-03-01T09:00:00+00:00")
        self.assertEqual((sel["status"], sel["value"]), ("known", "Sam Ortiz"))


if __name__ == "__main__":
    unittest.main()

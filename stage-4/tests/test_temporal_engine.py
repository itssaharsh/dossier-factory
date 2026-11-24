"""Stage 3 research engine: executives, true_from, page versions, render filter, migration of exports."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import research, temporal  # noqa: E402
from dossier.research import decide, migrate, support  # noqa: E402
from tests.test_research_candidates import RenderRouter  # noqa: E402
from tests.test_research_engine import build  # noqa: E402

D = "acme-robotics.test"
TEAM = "https://acme-robotics.test/team"


def ev(pages):
    e = decide.Evidence(D)
    for url, text in pages.items():
        e.add_text(url, "nimble", text, complete=True)
    return e


class ExecutivesTest(unittest.TestCase):
    def test_titles_from_prose(self):
        e = ev({TEAM: "Kind: own\nEffective: 2025-09-01\n\n"
                      "Ana Silva is the chief financial officer of Acme Robotics.\n"
                      "Acme Robotics CTO: Ben Okafor.\n"
                      "Cy Dee leads operations as chief operating officer of Acme Robotics."})
        r = e.decide()["executives"]
        self.assertEqual(temporal.select_one("executives", e.candidates("executives"))["status"], "known")
        self.assertEqual(r["value"], [{"title": "cfo", "name": "Ana Silva"}, {"title": "coo", "name": "Cy Dee"},
                                      {"title": "cto", "name": "Ben Okafor"}])
        self.assertEqual(r["true_from"], "2025-09-01")
        self.assertEqual([c["title"] for c in r["candidates"]], ["cfo", "coo", "cto"])

    def test_none_is_unknown_null(self):
        r = ev({TEAM: "Acme Robotics makes arms."}).decide()["executives"]
        self.assertEqual((r["value"], r["true_from"], r["citations"], r["candidates"]), (None, None, [], []))

    def test_ceo_phrase_is_not_an_executive(self):
        e = ev({TEAM: "Dana Ruiz is the chief executive of Acme Robotics."})
        self.assertEqual(e.decide()["executives"]["value"], None)
        self.assertEqual(e.decide()["ceo"]["value"], "Dana Ruiz")

    def test_title_phrase_in_link_text_does_not_count(self):
        self.assertIsNone(support.supported_value("Acme Robotics [CFO](/cfo) is Ana Silva.", "cfo", D))
        self.assertEqual(support.supported_value("Acme Robotics CFO is [Ana Silva](/a).", "cfo", D), "Ana Silva")

    def test_contested_title(self):
        e = ev({TEAM: "Kind: own\n\nAna Silva is the chief financial officer of Acme Robotics.",
                "https://b.test/x": "Kind: aggregator\n\nAcme Robotics CFO: Ola Berg."})
        r = e.decide()["executives"]
        self.assertEqual(temporal.select_one("executives", e.candidates("executives"))["status"], "contested")
        self.assertEqual(r["value"], [{"title": "cfo", "name": "Ana Silva"}])

    def test_research_claims_are_never_executive_candidates(self):
        pages = {"https://acme-robotics.test/about": "Kind: own\n\nAcme Robotics is based in Lisbon."}
        ans = {"structured": {"ceo": "X Y"}, "citations": [{"url": "https://reg.test/e", "field": "ceo",
                                                              "excerpt": "Acme Robotics CFO: Ana Silva."}]}
        from tests.test_research_engine import FakeRouter
        r = build(FakeRouter(pages=pages, research=ans))
        self.assertIsNone(r.fields["executives"]["value"])


class TrueFromTest(unittest.TestCase):
    def test_candidate_true_from(self):
        e = ev({"https://a.test/1": "Kind: news\nEffective: 2025-01-01\nPublished: 2026-02-02T00:00:00Z\n\nAcme Robotics was founded in 2014.",
                "https://a.test/2": "Kind: news\nPublished: 2026-02-02T23:00:00-05:00\n\nAcme Robotics was founded in 2015.",
                "https://a.test/3": "Kind: news\nEffective: nope\n\nAcme Robotics was founded in 2016."})
        by = {c["value"]: c["true_from"] for c in e.decide()["founded_year"]["candidates"]}
        self.assertEqual(by, {2014: "2025-01-01", 2015: "2026-02-03", 2016: None})

    def test_page_versions_include_pages_without_candidates(self):
        e = ev({"https://a.test/1": "Kind: news\nEffective: 2025-01-01\n\nAcme Robotics was founded in 2014.",
                "https://a.test/2": "Kind: news\nEffective: 2025-03-03\n\nNothing here."})
        pv = {v["url"]: v for v in e.page_versions()}
        self.assertEqual(pv["https://a.test/1"]["true_from"], "2025-01-01")
        self.assertEqual(pv["https://a.test/1"]["candidates"][0]["field"], "founded_year")
        self.assertEqual((pv["https://a.test/2"]["true_from"], pv["https://a.test/2"]["candidates"]), ("2025-03-03", []))

    def test_build_result_has_page_versions_and_seven_fields(self):
        r = build(RenderRouter({TEAM: "Kind: own\nEffective: 2025-09-01\n\nAcme Robotics was founded in 2014."}))
        self.assertTrue(r.page_versions)
        self.assertEqual(list(r.fields), list(research.FIELD_NAMES8))
        self.assertEqual(r.fields["founded_year"]["true_from"], "2025-09-01")


class RenderFilterTest(unittest.TestCase):
    MARK = "Kind: aggregator\n\nOther Company makes things. Turn on JavaScript to view the latest numbers."

    def test_other_companys_marked_page_is_not_rendered(self):
        fr = RenderRouter({"https://other.test/about": self.MARK,
                           TEAM: "Kind: own\n\nAcme Robotics is based in Lisbon. Current figures: loading."})
        build(fr)
        self.assertEqual(fr.render_calls, [TEAM])

    def test_page_naming_the_company_is_rendered(self):
        fr = RenderRouter({"https://news.test/a": "Kind: news\n\nAcme Robotics is in the news. Figures on this page load live."})
        build(fr)
        self.assertEqual(fr.render_calls, ["https://news.test/a"])

    def test_page_naming_the_domain_is_rendered(self):
        fr = RenderRouter({"https://news.test/a": "Kind: news\n\nSee acme-robotics.test. Figures on this page load live."})
        build(fr)
        self.assertEqual(fr.render_calls, ["https://news.test/a"])


def b1_build(at="2026-03-01T09:00:00+00:00", status="ready", spent=30, pages=None):
    return {"build_id": "b_1", "status": status, "started_at": at, "spent_units": spent,
            "fields": {"ceo": {"value": "Dana Ruiz", "status": "known", "citations": []}},
            "pages": pages if pages is not None else [
                {"url": "https://a.test/x", "provider": "nimble", "title": "t",
                 "text": "Kind: own\nEffective: 2024-01-01\nPublished: 2026-01-10T00:00:00Z\n\nAcme Robotics CEO Dana Ruiz joined."}]}


def s2_build(at, ceo, url="https://a.test/x", effective="2025-02-02", published="2026-01-10T00:00:00Z", status="ready", spent=40):
    cand = {"value": ceo, "url": url, "excerpt": f"Acme Robotics CEO {ceo} joined.", "provider": "nimble", "kind": "own",
            "published_at": published, "retrieved_at": at, "selected": True}
    return {"build_id": "b_2", "status": status, "started_at": at, "spent_units": spent,
            "fields": {"ceo": {"value": ceo, "status": "known", "citations": [], "candidates": [cand]}},
            "pages": [{"url": url, "provider": "nimble", "title": "t",
                       "text": f"Kind: own\nEffective: {effective}\nPublished: {published}\n\nAcme Robotics CEO {ceo} joined."}]}


class MigrateBuildsTest(unittest.TestCase):
    def test_stage1_export_is_one_ready_build_with_null_true_from(self):
        out = migrate.derive_builds(D, [b1_build(), b1_build(at="2026-03-05T09:00:00+00:00", spent=10)])
        self.assertEqual(len(out), 1)
        b = out[0]
        self.assertEqual((b["status"], b["started_at"], b["spent_units"]), ("ready", "2026-03-05T09:00:00+00:00", 40))
        self.assertEqual([(v["url"], v["true_from"]) for v in b["page_versions"]], [("https://a.test/x", None)])
        ceo = b["fields"]["ceo"]
        self.assertEqual((ceo["value"], ceo["true_from"]), ("Dana Ruiz", None))
        self.assertEqual(ceo["candidates"][0]["learned_at"], "2026-03-05T09:00:00+00:00")
        self.assertEqual(b["fields"]["executives"]["status"], "unknown")
        self.assertEqual(list(b["fields"]), list(temporal.ALL_FIELDS))

    def test_stage1_without_ready_build_has_none(self):
        self.assertEqual(migrate.derive_builds(D, [b1_build(status="failed")]), [])
        self.assertEqual(migrate.derive_builds(D, []), [])

    def test_stage2_builds_keep_time_outcome_spending_and_versions(self):
        b2 = s2_build("2026-04-01T09:00:00+00:00", "Dana Ruiz")
        b3 = s2_build("2026-05-01T09:00:00+00:00", "Dana Ruiz", status="failed", spent=7)
        b4 = s2_build("2026-06-01T09:00:00+00:00", "Lee Park", effective="2026-05-20")
        out = migrate.derive_builds(D, [b2, b3, b4])
        self.assertEqual([(b["started_at"][:10], b["status"], b["spent_units"]) for b in out],
                         [("2026-04-01", "ready", 40), ("2026-05-01", "failed", 7), ("2026-06-01", "ready", 40)])
        self.assertEqual(out[0]["page_versions"][0]["true_from"], "2025-02-02")
        self.assertEqual(out[2]["page_versions"][0]["true_from"], "2026-05-20")
        self.assertEqual(out[1]["page_versions"], [])
        # learned_at: first build with the same field, value, URL, provider
        self.assertEqual(out[0]["fields"]["ceo"]["candidates"][0]["learned_at"], "2026-04-01T09:00:00+00:00")
        self.assertEqual(out[2]["fields"]["ceo"]["candidates"][0]["learned_at"], "2026-06-01T09:00:00+00:00")
        for b in (out[0], out[2]):
            self.assertEqual(b["fields"]["executives"]["value"], None)

    def test_stage2_same_candidate_keeps_first_learned_at(self):
        out = migrate.derive_builds(D, [s2_build("2026-04-01T09:00:00+00:00", "Dana Ruiz"),
                                        s2_build("2026-05-01T09:00:00+00:00", "Dana Ruiz", effective="2026-04-30")])
        self.assertEqual(out[1]["fields"]["ceo"]["candidates"][0]["learned_at"], "2026-04-01T09:00:00+00:00")

    def test_stage2_after_a_stage1_import(self):
        # a stage-2 export of a dossier that stage-2 had imported from stage-1: the old build, then a new one
        out = migrate.derive_builds(D, [b1_build(), s2_build("2026-04-01T09:00:00+00:00", "Lee Park")])
        self.assertEqual([b["started_at"][:10] for b in out], ["2026-03-01", "2026-04-01"])
        self.assertTrue(out[0].get("imported"))
        r = temporal.values_at(out, temporal.parse_as_of("2030-01-01T00:00:00Z"), "2030-01-01")
        self.assertEqual(r["ceo"]["value"], "Lee Park")

    def test_values_after_stage2_import(self):
        out = migrate.derive_builds(D, [s2_build("2026-04-01T09:00:00+00:00", "Dana Ruiz", effective="2021-04-01"),
                                        s2_build("2026-05-01T09:00:00+00:00", "Lee Park", effective="2026-03-20")])
        at = temporal.parse_as_of
        self.assertEqual(temporal.values_at(out, at("2026-05-02T00:00:00Z"), "2026-03-19")["ceo"]["value"], "Dana Ruiz")
        self.assertEqual(temporal.values_at(out, at("2026-05-02T00:00:00Z"), "2026-03-20")["ceo"]["value"], "Lee Park")
        self.assertEqual(temporal.values_at(out, at("2026-04-02T00:00:00Z"), "2026-03-20")["ceo"]["value"], "Dana Ruiz")


if __name__ == "__main__":
    unittest.main()

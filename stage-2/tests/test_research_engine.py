"""Unit tests for dossier.research (decide, gather, engine) against a fake WebRouter."""
from __future__ import annotations

import json
import os
import sys
import time
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import research  # noqa: E402
from dossier.research import decide, support  # noqa: E402
from dossier.research.gather import Gatherer  # noqa: E402

D = "acme-robotics.test"

PAGES = {
    "https://acme-robotics.test/about": (
        "Kind: own\nRegistrant: acme-robotics.test\n\n"
        "Acme Robotics trades under the registered name Acme Robotics, Inc. here.\n"
        "Acme Robotics is based in Lisbon. Acme Robotics was founded in 2014."),
    "https://acme-robotics.test/team": (
        "Kind: own\nRegistrant: acme-robotics.test\n\nDana Ruiz has led Acme Robotics as chief executive since 2021."),
    "https://startupindex.test/acme": (
        "Kind: aggregator\n\nAcme Robotics is headquartered in Porto. Acme Robotics employs about 120 people."),
    "https://news.test/acme": (
        "Kind: news\nPublished: 2025-01-01T00:00:00Z\n\n"
        "Acme Robotics has raised $12M. Acme Robotics is reportedly in talks to raise $40M."),
    "https://hidden.test/acme": "Kind: filing\n\nAcme Robotics was incorporated in 2013.",
}
HIDDEN = {"https://hidden.test/acme"}  # no search returns it


class FakeError(Exception):
    pass


def provider_error(status, kind="upstream"):
    from web_router.exceptions import ProviderError

    e = ProviderError("nimble", f"Error code: {status}")
    e.status_code = status
    e.kind = kind
    return e


def timeout_error():
    from web_router.exceptions import ProviderError

    e = ProviderError("nimble", "Request timed out.")
    e.status_code = None
    e.kind = "timeout"
    return e


class FakeRouter:
    """Serves PAGES like the mock: lite = 300 chars of prose, fast = 1500 chars, extract = all."""

    def __init__(self, pages=None, research=None):
        self.pages = dict(PAGES if pages is None else pages)
        self.research_answer = research
        self.log: list[dict] = []
        self.search_faults: list = []   # exceptions to raise on the next search calls
        self.extract_faults: list = []
        self.research_fault = None
        self.sleep_s = 0.0

    def search(self, query, provider="nimble", search_depth="lite", max_results=10, data_apis=False, **kw):
        self.log.append({"kind": "search", "query": query, "depth": search_depth, "provider": provider})
        if self.sleep_s:
            time.sleep(self.sleep_s)
        if self.search_faults:
            raise self.search_faults.pop(0)
        results = []
        for url, text in self.pages.items():
            if url in HIDDEN:
                continue
            if search_depth == "lite":
                _, prose = support.split_page(text)
                body = prose[:300]
            elif search_depth == "fast":
                body = text[:1500]
            else:
                body = text
            results.append({"url": url, "title": url.rsplit("/", 1)[-1], "content": body, "description": ""})
        results = results[:min(max_results, 10)]
        return NS(raw={"results": results}, results=[NS(url=r["url"], title=r["title"], content=r["content"],
                                                         description="") for r in results])

    def extract(self, urls, provider="nimble", timeout=None, **kw):
        self.log.append({"kind": "extract", "urls": list(urls)})
        if self.extract_faults:
            raise self.extract_faults.pop(0)
        url = urls[0]
        if url not in self.pages:
            from web_router.exceptions_typed import ExtractFailedError
            from web_router.types import ExtractFailure

            raise ExtractFailedError("nimble", "no URL could be extracted",
                                     [ExtractFailure(url=url, error="gone", kind="target", status_code=404)])
        text = self.pages[url]
        return NS(raw=[{"data": {"markdown": text}, "status": "success"}],
                  documents=[NS(url=url, content=text)])

    def submit_research(self, query, provider="nimble", output_schema=None, **kw):
        self.log.append({"kind": "research", "query": query, "schema": sorted(output_schema["properties"])})
        if self.research_fault:
            raise self.research_fault
        answer = self.research_answer or {"structured": {}, "citations": []}
        resp = NS(structured=answer["structured"], answer=None, raw=[{"run": 1}],
                  citations=[NS(url=c["url"], title="t", snippet=c["excerpt"], field="$." + c["field"],
                                extra={}, model_dump=lambda c=c: dict(c)) for c in answer["citations"]])
        return NS(result=lambda timeout=None: resp)


def build(router, **kw):
    kw.setdefault("deadline_s", 280.0)
    return research.run_build(D, router=router, sleep=lambda s: None, live=False, **kw)


class BuildShapeTest(unittest.TestCase):
    def test_result_shape_and_fields(self):
        r = build(FakeRouter())
        self.assertTrue(r.ok)
        self.assertEqual(set(r.fields), set(research.FIELD_NAMES))
        self.assertEqual(r.fields["ceo"]["value"], "Dana Ruiz")
        self.assertEqual(r.fields["legal_name"]["value"], "Acme Robotics, Inc.")
        self.assertEqual(r.fields["founded_year"]["value"], 2014)
        self.assertEqual(r.fields["hq_city"]["value"], "Lisbon")  # own site beats the aggregator's Porto
        self.assertEqual(r.fields["headcount_range"]["value"], "51-200")
        self.assertEqual(r.fields["funding_total"]["value"], 12000000)

    def test_every_citation_is_served_text_and_supports_the_value(self):
        r = build(FakeRouter())
        texts = {}
        for p in r.pages:
            texts.setdefault(p["url"], []).append(support.normalise_ws(p["text"]))
        for f, v in r.fields.items():
            if v["value"] is None:
                self.assertEqual(v["citations"], [])
                continue
            self.assertTrue(v["citations"], f)
            for c in v["citations"]:
                self.assertIn(c["provider"], ("nimble", "tavily"))
                self.assertTrue(1 <= len(c["excerpt"]) <= 500)
                self.assertTrue(any(c["excerpt"] in t for t in texts[c["url"]]), (f, c))
                self.assertEqual(support.supported_value(c["excerpt"], f, D), v["value"], (f, c))
                self.assertTrue(support.is_single_sentence(c["excerpt"]))

    def test_unknown_fields_have_null_value_and_no_citations(self):
        r = build(FakeRouter(pages={"https://acme-robotics.test/about": "Acme Robotics makes arms."}))
        for v in r.fields.values():
            self.assertEqual(v, {"value": None, "citations": []})
        self.assertTrue(r.ok)  # providers answered

    def test_hidden_page_alone_is_not_evidence(self):
        # RUL-5: a page no search returns supports nothing unless a research claim cites it
        r = build(FakeRouter())
        self.assertIsNone(self.field_value(r, "founded_year", other=2013))

    def field_value(self, r, f, other):
        v = r.fields[f]["value"]
        return v if v == other else None

    def test_research_claim_asserted_only_when_citation_supports(self):
        good = {"structured": {"founded_year": 2013},
                "citations": [{"url": "https://hidden.test/acme", "field": "founded_year",
                               "excerpt": "Acme Robotics was incorporated in 2013."}]}
        pages = {k: v for k, v in PAGES.items() if k != "https://acme-robotics.test/about"}
        r = build(FakeRouter(pages=pages, research=good))
        self.assertEqual(r.fields["founded_year"]["value"], 2013)
        self.assertEqual(r.fields["founded_year"]["citations"][0]["url"], "https://hidden.test/acme")
        bad = {"structured": {"founded_year": 1999},
               "citations": [{"url": "https://hidden.test/acme", "field": "founded_year",
                              "excerpt": "Acme Robotics was incorporated in 2013."}]}
        r = build(FakeRouter(pages=pages, research=bad))
        self.assertIsNone(r.fields["founded_year"]["value"])  # claim 1999, citation says 2013: not asserted
        unsupported = {"structured": {"founded_year": 2013},
                       "citations": [{"url": "https://hidden.test/acme", "field": "founded_year",
                                      "excerpt": "Acme Robotics makes arms."}]}
        r = build(FakeRouter(pages=pages, research=unsupported))
        self.assertIsNone(r.fields["founded_year"]["value"])

    def test_research_asks_for_all_six_fields_and_names_the_domain(self):
        fr = FakeRouter(pages={"https://acme-robotics.test/about": "Acme Robotics makes arms."})
        build(fr)
        runs = [c for c in fr.log if c["kind"] == "research"]
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["schema"], sorted(research.FIELD_NAMES))
        self.assertIn(D, runs[0]["query"])


class SearchRulesTest(unittest.TestCase):
    def test_exactly_one_successful_search_with_the_domain_query(self):
        fr = FakeRouter(pages={"https://acme-robotics.test/about": "Acme Robotics makes arms."})
        build(fr)
        searches = [c for c in fr.log if c["kind"] == "search"]
        self.assertEqual([c["query"] for c in searches].count(D), 1)
        self.assertTrue(all(c["query"] != D for c in searches[1:]))

    def test_errored_domain_search_is_retried_with_the_same_query(self):
        fr = FakeRouter()
        fr.search_faults = [provider_error(500), provider_error(503)]
        r = build(fr)
        self.assertTrue(r.ok)
        searches = [c for c in fr.log if c["kind"] == "search"]
        self.assertEqual([c["query"] for c in searches[:3]], [D, D, D])
        self.assertEqual([c["query"] for c in searches].count(D), 3)  # two errors do not count, one success
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_other_searches_name_the_company(self):
        fr = FakeRouter(pages={"https://acme-robotics.test/about": "Acme Robotics makes arms."})
        build(fr)
        for c in fr.log:
            if c["kind"] == "search" and c["query"] != D:
                self.assertTrue(support.occurrences(c["query"], "Acme Robotics"), c)


class CostTest(unittest.TestCase):
    def test_price_table(self):
        fr = FakeRouter()
        r = build(fr)
        price = {("search", "lite"): 1, ("search", "fast"): 5, ("search", "deep"): 15}
        total = 0
        for c in r.calls:
            if c["kind"] == "search":
                self.assertEqual(c["units"], price[("search", c["depth"])])
            elif c["kind"] == "extract":
                self.assertEqual(c["units"], 1 * len(c["urls"]))
            elif c["kind"] == "research":
                self.assertEqual(c["units"], 25)
            total += c["units"]
        self.assertEqual(r.spent_units, total)

    def test_refused_calls_cost_nothing(self):
        fr = FakeRouter()
        fr.search_faults = [provider_error(500), provider_error(429)]
        r = build(fr)
        refused = [c for c in r.calls if c["status"] in (500, 429)]
        self.assertEqual(len(refused), 2)
        self.assertTrue(all(c["units"] == 0 for c in refused))
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))
        self.assertEqual(sum(c["units"] for c in r.calls if c["kind"] == "search" and c["depth"] == "fast"), 5)

    def test_timeouts_cost_their_units(self):
        fr = FakeRouter()
        fr.search_faults = [timeout_error()]
        r = build(fr)
        t = [c for c in r.calls if c["status"] == "timeout"]
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0]["units"], 5)
        self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_extract_without_page_costs_its_unit(self):
        fr = FakeRouter()
        g = Gatherer(D, router=fr, sleep=lambda s: None, live=False)
        out = g.extract(["https://nowhere.test/x", "https://acme-robotics.test/about"])
        self.assertEqual(len(out), 1)
        self.assertEqual(g.spent, 2)  # one URL answered with no page still costs 1
        g.close()

    def test_budget_is_never_exceeded(self):
        for budget in (0, 1, 4, 5, 6, 12, 30, 31, 80, 500):
            fr = FakeRouter(pages={"https://acme-robotics.test/about": "Acme Robotics makes arms."})
            r = build(fr, budget=budget)
            self.assertLessEqual(r.spent_units, min(budget, 80), budget)
            self.assertEqual(r.spent_units, sum(c["units"] for c in r.calls))

    def test_default_run_is_within_80(self):
        r = build(FakeRouter())
        self.assertLessEqual(r.spent_units, 80)

    def test_research_not_started_without_room(self):
        fr = FakeRouter(pages={"https://acme-robotics.test/about": "Acme Robotics makes arms."})
        build(fr, budget=24)
        self.assertFalse([c for c in fr.log if c["kind"] == "research"])

    def test_no_render_option_on_extract(self):
        fr = FakeRouter()
        seen = []
        orig = fr.extract

        def spy(urls, **kw):
            seen.append(kw)
            return orig(urls, **kw)

        fr.extract = spy
        build(fr)
        for kw in seen:
            self.assertNotIn("provider_options", kw)


class FailureTest(unittest.TestCase):
    def test_every_call_refused_means_not_ok(self):
        fr = FakeRouter()
        fr.search_faults = [provider_error(500)] * 20
        fr.extract_faults = [provider_error(500)] * 20
        fr.research_fault = provider_error(500)
        r = build(fr)
        self.assertFalse(r.ok)
        self.assertEqual(r.spent_units, 0)
        for v in r.fields.values():
            self.assertEqual(v, {"value": None, "citations": []})

    def test_cancelled_makes_no_call(self):
        fr = FakeRouter()
        r = build(fr, cancelled=lambda: True)
        self.assertEqual(fr.log, [])
        self.assertFalse(r.ok)

    def test_no_new_call_near_the_deadline(self):
        clock = [0.0]
        fr = FakeRouter()
        g = Gatherer(D, router=fr, deadline_s=280.0, clock=lambda: clock[0], sleep=lambda s: None, live=False)
        clock[0] = 260.0  # < 30 s left: a call would be given up in under 30 s
        self.assertIsNone(g.search("nimble", D, "lite"))
        self.assertEqual(fr.log, [])
        g.close()

    def test_a_build_never_raises(self):
        class Boom(FakeRouter):
            def search(self, *a, **k):
                raise RuntimeError("boom")

        r = build(Boom())
        self.assertFalse(r.ok)

    def test_failed_extract_status_is_recorded(self):
        fr = FakeRouter()
        g = Gatherer(D, router=fr, sleep=lambda s: None, live=False)
        g.extract(["https://nowhere.test/x"])
        self.assertEqual(g.calls[0]["units"], 1)
        self.assertEqual(g.calls[0]["status"], "no_page")
        g.close()


class RecordsTest(unittest.TestCase):
    def test_call_records_carry_raw_response_and_timestamps(self):
        r = build(FakeRouter())
        self.assertTrue(r.calls)
        for c in r.calls:
            for k in ("provider", "kind", "units", "status", "response", "started_at", "finished_at"):
                self.assertIn(k, c)
            self.assertEqual(c["provider"], "nimble")
        first = r.calls[0]
        self.assertEqual((first["kind"], first["query"], first["depth"]), ("search", D, "fast"))
        json.loads(first["response"])  # the full raw response text

    def test_pages_carry_url_provider_title_text(self):
        r = build(FakeRouter())
        self.assertTrue(r.pages)
        for p in r.pages:
            for k in ("url", "provider", "title", "text"):
                self.assertIn(k, p)


class DecideTest(unittest.TestCase):
    def test_conflict_picks_one_value_and_cites_only_its_excerpts(self):
        ev = decide.Evidence(D)
        ev.add_text("https://acme-robotics.test/a", "nimble", "Acme Robotics is based in Lisbon.", complete=True,
                    source="extract")
        ev.add_text("https://x.test/a", "nimble", "Acme Robotics is based in Porto.", complete=True,
                    source="extract")
        out = ev.decide()["hq_city"]
        self.assertEqual(out["value"], "Lisbon")
        self.assertEqual({c["excerpt"] for c in out["citations"]}, {"Acme Robotics is based in Lisbon."})

    def test_truncated_last_sentence_is_not_cited(self):
        ev = decide.Evidence(D)
        ev.add_text("https://acme-robotics.test/a", "nimble", "Acme Robotics was founded in 2014", complete=False,
                    source="search")
        self.assertEqual(ev.decide()["founded_year"]["value"], None)
        ev.add_text("https://acme-robotics.test/a", "nimble", "Acme Robotics was founded in 2014.", complete=False,
                    source="search")
        self.assertEqual(ev.decide()["founded_year"]["value"], 2014)

    def test_header_is_not_prose(self):
        ev = decide.Evidence(D)
        ev.add_text("https://acme-robotics.test/a", "nimble",
                    'Facts: {"founded_year": "Acme Robotics was founded in 2014."}\n\nOther words.',
                    complete=True, source="extract")
        self.assertIsNone(ev.decide()["founded_year"]["value"])

    def test_sentence_longer_than_500_is_not_cited(self):
        ev = decide.Evidence(D)
        long = "Acme Robotics was founded in 2014 " + "and " * 200 + "grew."
        ev.add_text("https://acme-robotics.test/a", "nimble", long, complete=True, source="extract")
        self.assertIsNone(ev.decide()["founded_year"]["value"])

    def test_whitespace_runs_collapse_in_excerpt(self):
        ev = decide.Evidence(D)
        ev.add_text("https://acme-robotics.test/a", "nimble", "Acme  Robotics was   founded in 2014.",
                    complete=True, source="extract")
        c = ev.decide()["founded_year"]["citations"][0]
        self.assertEqual(c["excerpt"], "Acme Robotics was founded in 2014.")

    def test_unverified_research_excerpt_loses_to_a_page(self):
        ev = decide.Evidence(D)
        ev.add_excerpt("https://acme-robotics.test/a", "nimble", "Acme Robotics is based in Austin.",
                       source="research", only={"hq_city": "Austin"})
        ev.add_text("https://acme-robotics.test/a", "nimble", "Acme Robotics is based in Plzen.", complete=True,
                    source="extract")
        self.assertEqual(ev.decide()["hq_city"]["value"], "Plzen")

    def test_same_value(self):
        self.assertTrue(decide.same_value("2019", 2019))
        self.assertTrue(decide.same_value(2019, 2019))
        self.assertTrue(decide.same_value("51-200", "51-200"))
        self.assertFalse(decide.same_value(None, 1))
        self.assertFalse(decide.same_value("x", 1))


if __name__ == "__main__":
    unittest.main()

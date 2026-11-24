"""Unit tests for dossier.selection (stage 2: selection rule and status)."""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dossier import selection as S  # noqa: E402


def c(value, url="https://a.test/x", provider="nimble", kind="own", published_at=None, excerpt="e"):
    return {"value": value, "url": url, "excerpt": excerpt, "provider": provider, "kind": kind,
            "published_at": published_at}


class RankTest(unittest.TestCase):
    def order(self, cs):
        return [x["value"] for x in S.rank(cs)]

    def test_authority(self):
        cs = [c("agg", kind="aggregator"), c("news", kind="news"), c("filing", kind="filing", url="https://z.test"),
              c("own", kind="own", url="https://y.test")]
        self.assertEqual(self.order(cs), ["own", "filing", "news", "agg"])  # own and filing equal: url decides

    def test_null_kind_is_aggregator(self):
        self.assertEqual(self.order([c("imp", kind=None), c("news", kind="news")]), ["news", "imp"])
        self.assertEqual(self.order([c("imp", kind=None, url="https://a"), c("agg", kind="aggregator", url="https://b")]),
                         ["imp", "agg"])

    def test_higher_authority_wins_whatever_the_recency(self):
        cs = [c("old-own", published_at="2020-01-01T00:00:00Z"), c("new-agg", kind="aggregator",
                                                                   published_at="2030-01-01T00:00:00Z")]
        self.assertEqual(S.select_field(cs)["value"], "old-own")

    def test_recency_within_authority(self):
        cs = [c("a", published_at="2026-01-01T00:00:00Z"), c("b", published_at="2026-02-01T00:00:00Z")]
        self.assertEqual(self.order(cs), ["b", "a"])

    def test_recency_compares_instants_not_strings(self):
        # 2026-01-01T00:30:00+01:00 is 2025-12-31T23:30:00Z: earlier than 2026-01-01T00:00:00Z
        cs = [c("plus1", published_at="2026-01-01T00:30:00+01:00"), c("utc", published_at="2026-01-01T00:00:00Z")]
        self.assertEqual(self.order(cs), ["utc", "plus1"])

    def test_no_time_ranks_below_any_time_of_same_authority(self):
        cs = [c("none"), c("old", published_at="1999-01-01T00:00:00Z")]
        self.assertEqual(self.order(cs), ["old", "none"])
        cs = [c("none", kind="news"), c("old-agg", kind="aggregator", published_at="1999-01-01T00:00:00Z")]
        self.assertEqual(self.order(cs), ["none", "old-agg"])

    def test_invalid_time_is_no_time(self):
        cs = [c("bad", published_at="yesterday"), c("ok", published_at="2026-01-01T00:00:00Z")]
        self.assertEqual(self.order(cs), ["ok", "bad"])

    def test_url_code_point_order(self):
        cs = [c("b", url="https://b.test"), c("a", url="https://a.test"), c("Z", url="https://Z.test")]
        self.assertEqual(self.order(cs), ["Z", "a", "b"])  # uppercase sorts before lowercase
        cs = [c("é", url="https://é.test"), c("z", url="https://z.test")]
        self.assertEqual(self.order(cs), ["z", "é"])

    def test_provider_order_for_same_url(self):
        cs = [c("v", provider="browserbase"), c("v", provider="kernel"), c("v", provider="tavily"),
              c("v", provider="nimble")]
        self.assertEqual([x["provider"] for x in S.rank(cs)], ["nimble", "tavily", "kernel", "browserbase"])

    def test_value_order_same_url_and_provider(self):
        self.assertEqual(self.order([c(2020), c(2014), c(999)]), [999, 2014, 2020])  # numbers, not strings
        self.assertEqual([x.strip() for x in self.order([c("b"), c("a "), c(" Z")])], ["Z", "a", "b"])  # stripped, code points

    def test_deterministic(self):
        cs = [c("x", url="https://u%d" % (i % 3), provider=["nimble", "tavily"][i % 2]) for i in range(9)]
        a = S.rank(cs)
        b = S.rank(list(reversed(cs)))
        self.assertEqual([(x["url"], x["provider"]) for x in a], [(x["url"], x["provider"]) for x in b])


class SelectTest(unittest.TestCase):
    def test_unknown(self):
        self.assertEqual(S.select_field([]), {"value": None, "status": "unknown", "citations": [], "candidates": []})

    def test_known_all_same_value(self):
        cs = [c("Dana Ruiz", url="https://a.test/1"), c("Dana Ruiz ", url="https://b.test/1", kind="news")]
        r = S.select_field(cs, "2026-03-01T09:00:00+00:00")
        self.assertEqual(r["status"], "known")
        self.assertEqual(r["value"], "Dana Ruiz")
        self.assertEqual(len(r["citations"]), 2)
        self.assertEqual([x["selected"] for x in r["candidates"]], [True, False])
        self.assertTrue(all(x["retrieved_at"] == "2026-03-01T09:00:00+00:00" for x in r["candidates"]))

    def test_contested_and_citations_only_selected_value(self):
        cs = [c("Dana Ruiz", url="https://a.test/about"),
              c("Sam Ortiz", url="https://bizdata.test/x", kind="aggregator", provider="tavily"),
              c("Dana Ruiz", url="https://c.test/x", kind="news")]
        r = S.select_field(cs)
        self.assertEqual(r["status"], "contested")
        self.assertEqual(r["value"], "Dana Ruiz")
        self.assertEqual([x["url"] for x in r["citations"]], ["https://a.test/about", "https://c.test/x"])
        self.assertEqual([x["value"] for x in r["candidates"]], ["Dana Ruiz", "Dana Ruiz", "Sam Ortiz"])
        self.assertEqual(sum(1 for x in r["candidates"] if x["selected"]), 1)

    def test_citation_shape(self):
        r = S.select_field([c("v", excerpt="Some sentence.")])
        self.assertEqual(r["citations"], [{"url": "https://a.test/x", "excerpt": "Some sentence.", "provider": "nimble"}])

    def test_same_value_json_equality(self):
        self.assertTrue(S.same_value(2014, 2014))
        self.assertFalse(S.same_value(2014, "2014"))
        self.assertTrue(S.same_value(" a ", "a"))
        self.assertFalse(S.same_value(1, True))

    def test_integers_contested(self):
        r = S.select_field([c(12000000, kind="aggregator"), c(27000000, kind="news")])
        self.assertEqual((r["status"], r["value"]), ("contested", 27000000))

    def test_parse_time(self):
        self.assertIsNotNone(S.parse_time("2026-02-20T00:00:00Z"))
        self.assertIsNotNone(S.parse_time("2026-02-20T00:00:00.123456789+02:00"))
        self.assertIsNone(S.parse_time("2026-02-20"))
        self.assertIsNone(S.parse_time("2026-02-20T00:00:00"))
        self.assertIsNone(S.parse_time(None))
        self.assertEqual(S.normalise_time("2026-01-10T00:00:00Z"), "2026-01-10T00:00:00+00:00")


if __name__ == "__main__":
    unittest.main()

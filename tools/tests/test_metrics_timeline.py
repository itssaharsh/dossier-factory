import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import metrics, timeline
from _helpers import ROOM, make_repo


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def costs(self):
        d = os.path.join(self.tmp, "costs")
        os.makedirs(d)
        with open(os.path.join(d, "a.jsonl"), "w") as fh:
            fh.write(json.dumps({"seat": "Builder", "at": "2026-01-01T10:00:00Z", "model": "m", "input_tokens": 100,
                                 "output_tokens": 10, "cache_read_tokens": 5, "cache_write_tokens": 1,
                                 "cost_usd": 0.5, "duration_s": 3, "backend": "x"}) + "\nnot json\n")
            fh.write(json.dumps({"seat": "planner", "cost_usd": 0.25, "input_tokens": 1}) + "\n")
        return d

    def test_room_only(self):
        m = metrics.collect(ROOM)
        self.assertEqual(m["delivery"]["seconds"], 79 * 60)  # 10:01 -> 11:20 agent messages
        self.assertEqual(m["human"]["count"], 2)
        self.assertEqual(m["seats"], ["builder", "checker", "planner"])
        self.assertEqual(m["messages"]["per_seat"]["checker"]["text"], 3)
        self.assertEqual(m["verdicts"], {"accept": 2, "reject": 1})
        self.assertEqual(m["handoffs"]["count"], 5)
        self.assertIn(["builder", "checker"], m["handoffs"]["reciprocal_pairs"])
        self.assertIsNone(m["commits"])
        self.assertIsNone(m["cost"])
        self.assertEqual(m["longest_silence"]["seconds"], 20 * 60)  # 10:40 -> 11:00
        self.assertEqual(set(m["stages"]), {"1", "2"})
        self.assertIsNone(m["rejections"]["changed_work"])
        self.assertIn("# Factory run metrics", metrics.render_md(m))

    def test_with_repo_and_costs(self):
        m = metrics.collect(ROOM, make_repo(self.tmp), self.costs())
        self.assertEqual(m["commits"]["total"], 3)
        self.assertEqual(m["commits"]["per_author"]["builder"]["commits"], 2)
        self.assertEqual(m["commits"]["per_author"]["builder"]["lines_changed"], 10)
        self.assertEqual((m["rejections"]["count"], m["rejections"]["changed_work"]), (1, 1))
        self.assertAlmostEqual(m["cost"]["total"]["cost_usd"], 0.75)
        self.assertAlmostEqual(m["cost"]["per_seat"]["builder"]["cost_usd"], 0.5)
        self.assertEqual(m["stages"]["2"]["mentions"], 3)
        md = metrics.render_md(m)
        self.assertIn("$0.75", md)

    def test_bad_inputs_are_tolerated(self):
        m = metrics.collect(ROOM, "/nonexistent/repo", "/nonexistent/costs")
        self.assertIsNone(m["commits"])
        self.assertTrue(any("git log failed" in n for n in m["notes"]))

    def test_timeline_html(self):
        m = metrics.collect(ROOM, make_repo(self.tmp), self.costs())
        out = os.path.join(self.tmp, "t.html")
        self.assertEqual(timeline.main(["--room", ROOM, "--repo", os.path.join(self.tmp, "repo"),
                                        "--costs", os.path.join(self.tmp, "costs"), "--out", out,
                                        "--title", "Fixture run"]), 0)
        h = open(out).read()
        self.assertIn("<title>Fixture run</title>", h)
        for needle in (metrics.fmt_dur(79 * 60), "$0.75", "stage 2", "verdict reject"):
            self.assertIn(needle, h)
        for bad in ("http://", "https://", "<script"):
            self.assertNotIn(bad, h)
        self.assertEqual(h.count("class='m'"), len(m["events"]) + 2)
        try:
            import playwright  # noqa: F401
            shot = timeline.screenshot(out, os.path.join(self.tmp, "t.png"))
            self.assertEqual(len(shot), 2)
        except ImportError:
            self.skipTest("playwright missing")
        except Exception as exc:  # browser not installed
            self.skipTest(f"browser unavailable: {exc}")


if __name__ == "__main__":
    unittest.main()

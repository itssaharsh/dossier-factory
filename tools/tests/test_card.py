import json, os, subprocess, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import card

SHA = "a" * 40


def handoff(**kw):
    c = {"card": "handoff", "from": "a", "to": "b", "work_item": "W1",
         "task": "Implement the export endpoint so that it returns CSV with a header row.",
         "revision_in": SHA, "revision_out": "b" * 40, "commands": [{"cmd": "make test", "exit_code": 0}],
         "claim": "tests pass", "requirements": ["R1"], "at": "2026-01-01T00:00:00Z"}
    c.update(kw)
    return c


class CardTests(unittest.TestCase):
    def test_valid_handoff(self):
        self.assertEqual(card.validate(handoff()), [])

    def test_pointer_task_rejected(self):
        self.assertTrue(card.validate(handoff(task="see message 123")))
        self.assertTrue(card.validate(handoff(task="Please read the room above and do what it says there.")))

    def test_short_sha_rejected(self):
        self.assertTrue(card.validate(handoff(revision_out="abc123")))

    def test_verdict_rules(self):
        v = {"card": "verdict", "from": "c", "work_item": "W1", "revision": SHA, "decision": "REJECT",
             "checks": [{"name": "t", "result": "fail", "evidence": "x"}], "failed_requirements": [], "at": "t"}
        self.assertTrue(card.validate(v))  # REJECT needs failed requirements
        v["failed_requirements"] = [{"id": "R1", "expected": "a", "observed": "b", "how_to_reproduce": "run"}]
        self.assertEqual(card.validate(v), [])
        v["decision"] = "MAYBE"
        self.assertTrue(card.validate(v))

    def test_render_splits(self):
        big = handoff(task="line of task text\n" * 600)
        parts = card.render(big)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p) <= card.MAX_CHARS for p in parts))
        self.assertTrue(parts[0].startswith(f"[1/{len(parts)}]"))
        self.assertEqual(len(card.render(handoff())), 1)

    def test_cli_new_validate_render(self):
        tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "card.py")
        with tempfile.TemporaryDirectory() as d:
            for kind in ("handoff", "verdict", "finding", "ruling"):
                p = os.path.join(d, kind + ".json")
                subprocess.run([sys.executable, tool, "new", kind, "--out", p], check=True, capture_output=True)
                r = subprocess.run([sys.executable, tool, "validate", p], capture_output=True)
                self.assertEqual(r.returncode, 1, kind)  # blank template is not valid
            ok = os.path.join(d, "ok.json")
            json.dump(handoff(), open(ok, "w"))
            self.assertEqual(subprocess.run([sys.executable, tool, "validate", ok]).returncode, 0)
            self.assertIn("HANDOFF", subprocess.run([sys.executable, tool, "render", ok],
                                                    capture_output=True, text=True).stdout)

    def test_render_uses_the_clock_not_a_typed_time(self):
        tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "card.py")
        with tempfile.TemporaryDirectory() as d:
            typed = os.path.join(d, "typed.json")
            json.dump(handoff(at="2000-01-01T00:00:00Z"), open(typed, "w"))
            out = subprocess.run([sys.executable, tool, "render", typed], capture_output=True, text=True).stdout
            self.assertNotIn("2000-01-01", out)
            self.assertRegex(out.splitlines()[0], r"at \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
            missing = handoff()
            del missing["at"]
            self.assertEqual(card.validate(missing), [])

    def test_finding_and_ruling(self):
        f = {"card": "finding", "id": "F1", "from": "c", "requirement": "R1", "expected": "a",
             "observed": "b", "reproduce": ["x"], "at": "t"}
        self.assertEqual(card.validate(f), [])
        r = {"card": "ruling", "from": "p", "question": "q", "decision": "d", "reason": "r", "spec_ref": "s", "at": "t"}
        self.assertEqual(card.validate(r), [])
        self.assertIn("RULING", card.render(r)[0])


if __name__ == "__main__":
    unittest.main()

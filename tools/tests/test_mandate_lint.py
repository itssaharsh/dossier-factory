import json, os, shutil, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mandate_lint as ml

GOOD = "Harness: claude-code\nModel: some-model\nEffort: high\n\nYou review work and write verdicts.\n"


class LintTests(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.m = os.path.join(self.d, "mandates")
        os.makedirs(self.m)

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def write(self, name, text):
        with open(os.path.join(self.m, name), "w") as fh:
            fh.write(text)

    def vocab(self, data):
        p = os.path.join(self.d, "v.json")
        json.dump(data, open(p, "w"))
        return p

    def run_lint(self, vocab, *extra):
        return ml.main(["--mandates", self.m, "--vocabulary", self.vocab(vocab), *extra])

    def test_tokens_like_official_checker(self):
        text = ("/tables/{table_id}/hold x /tables/42-b y has_hold_ok z a-b-c w available_table_ids\n")
        got = {(k, t) for k, t in ml.terms_in(text)}
        self.assertIn(("endpoint", "/tables/{table_id}/hold"), got)
        self.assertIn(("identifier", "available_table_ids"), got)
        self.assertIn(("test id", "a-b-c"), got)
        # whole-token only: `table_ids` is not found inside `available_table_ids`
        self.assertNotIn(("identifier", "table_ids"), got)

    def test_clean_passes_and_vocab_hit_fails(self):
        self.write("reviewer.md", GOOD)
        self.assertEqual(self.run_lint(["hold_token"]), 0)
        self.write("reviewer.md", GOOD + "Never emit hold_token values.\n")
        self.assertEqual(self.run_lint(["hold_token"]), 1)

    def test_object_vocabulary_and_case_and_placeholder(self):
        self.write("a.md", GOOD + "Call /Orders/{id}/Cancel now\n")
        self.assertEqual(self.run_lint({"track": "x", "terms": ["/orders/{order_id}/cancel"]}), 1)
        self.write("a.md", GOOD + "Use SOME_CODE here\n")
        self.assertEqual(self.run_lint({"words": ["some_code"]}), 1)

    def test_header_required(self):
        self.write("a.md", "Harness: x\n\nbody\n")
        self.assertEqual(self.run_lint(["zzz_zzz"]), 1)
        self.write("a.md", "Harness:\nModel: m\n")
        self.assertEqual(self.run_lint(["zzz_zzz"]), 1)
        self.write("a.md", "**Harness:** x\n**Model:** m\n")
        self.assertEqual(self.run_lint(["zzz_zzz"]), 0)

    def test_warnings_do_not_fail_unless_strict(self):
        words = os.path.join(self.d, "w.txt")
        open(words, "w").write("# c\nsecret sauce\n")
        self.write("a.md", GOOD + "Returns 409 at https://x.example/api/v1 with secret sauce\n")
        self.assertEqual(self.run_lint(["zzz_zzz"], "--warn-words", words), 0)
        self.assertEqual(self.run_lint(["zzz_zzz"], "--warn-words", words, "--strict"), 1)
        fails, warns = ml.lint_file(os.path.join(self.m, "a.md") and __import__("pathlib").Path(self.m, "a.md"),
                                    set(), set(), ["secret sauce"])
        kinds = {w[2] for w in warns}
        self.assertEqual(kinds, {"URL or path", "HTTP status code", "warn word"})

    def test_seats(self):
        self.write("Plan-ner.md", GOOD)
        self.write("builder.md", GOOD)
        self.assertEqual(self.run_lint(["zzz_zzz"], "--seats", "planner,builder"), 0)
        self.assertEqual(self.run_lint(["zzz_zzz"], "--seats", "planner,builder,checker"), 1)
        self.assertEqual(self.run_lint(["zzz_zzz"], "--seats", "planner"), 1)


if __name__ == "__main__":
    unittest.main()

import json, os, subprocess, sys, tempfile, textwrap, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import faultline

CODE = textwrap.dedent('''
    import threading
    lock = threading.Lock()
    log = []

    def clamp(x, lo, hi):
        if x < lo and lo != hi:
            return lo
        if x > hi:
            return hi
        return x

    def record(v):
        with lock:
            log.append(v)
            print("recorded")

    def status(ok):
        return {"status": 409 if not ok else 200}

    async def go(c):
        await c.close()
        return 1
''')


class FaultlineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.src = os.path.join(self.tmp, "src")
        os.makedirs(os.path.join(self.src, "tests"))
        open(os.path.join(self.src, "mod.py"), "w").write(CODE)
        open(os.path.join(self.src, "tests", "test_mod.py"), "w").write("raise SystemExit(1)\n")
        # check: mod.clamp behaves; survives mutants on other lines
        self.check = ("cd {dir} && python3 -c \"import mod; assert mod.clamp(5,1,3)==3; "
                      "assert mod.clamp(0,1,3)==1; assert mod.clamp(2,1,3)==2\"")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_sites_cover_operators_and_skip_tests(self):
        sites = faultline.find_sites(CODE)
        ops = {s["operator"] for s in sites}
        for op in ("compare_flip", "negate_if", "return_none", "and_or_swap", "remove_with_call",
                   "delete_await", "status_code"):
            self.assertIn(op, ops)
        plan = faultline.make_plan(self.src, 50, 1)
        self.assertTrue(all(m["file"] == "mod.py" for m in plan["mutants"]))
        self.assertEqual(plan, faultline.make_plan(self.src, 50, 1))  # deterministic

    def test_plan_and_run_cleans_up_and_leaves_source(self):
        before = open(os.path.join(self.src, "mod.py")).read()
        plan = os.path.join(self.tmp, "plan.json")
        out = os.path.join(self.tmp, "res.json")
        self.assertEqual(faultline.main(["plan", "--src", self.src, "--n", "30", "--out", plan]), 0)
        import glob, tempfile as tf
        leftovers = set(glob.glob(os.path.join(tf.gettempdir(), "faultline-*")))
        rc = faultline.main(["run", "--plan", plan, "--src", self.src, "--check", self.check,
                             "--check", "true", "--label", "A,B", "--smoke", "cd {dir} && python3 -c 'import mod'",
                             "--out", out])
        self.assertEqual(rc, 0)
        res = json.load(open(out))
        s = res["summary"]
        self.assertGreater(s["caught_by"]["A"], 0)
        self.assertEqual(s["caught_by"]["B"], 0)  # `true` catches nothing
        self.assertGreater(s["survived_all"], 0)
        self.assertEqual(open(os.path.join(self.src, "mod.py")).read(), before)
        self.assertEqual(set(glob.glob(os.path.join(tf.gettempdir(), "faultline-*"))), leftovers)

    def test_baseline_failure_aborts(self):
        plan = os.path.join(self.tmp, "plan.json")
        faultline.main(["plan", "--src", self.src, "--n", "3", "--out", plan])
        rc = faultline.main(["run", "--plan", plan, "--src", self.src, "--check", "false",
                             "--out", os.path.join(self.tmp, "r.json")])
        self.assertEqual(rc, 3)


if __name__ == "__main__":
    unittest.main()

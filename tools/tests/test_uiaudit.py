import functools, http.server, json, os, shutil, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import uiaudit

PAGE = """<!doctype html><html lang=en><head><meta charset=utf-8><title>t</title></head><body>
<h1>Test</h1>
<form onsubmit="return false"><input id=email type=text><label for=ok>Name</label><input id=ok>
<button id=go>Go</button><button id=empty></button></form>
<img src="data:image/gif;base64,R0lGODlhAQABAAAAACw=">
<div hidden style="display:block">oops</div>
<div style="width:2000px;height:10px;background:#ccc"></div>
<script>console.error("boom"); fetch("/missing.json");</script>
</body></html>"""


class ScriptTests(unittest.TestCase):
    def test_load_script_validation(self):
        d = tempfile.mkdtemp()
        try:
            p = os.path.join(d, "a.json")
            json.dump([{"action": "navigate", "path": "/"}, {"action": "snapshot", "name": "home"}], open(p, "w"))
            self.assertEqual(uiaudit.load_script(p)[0]["name"], "run")
            json.dump({"runs": [{"name": "out", "steps": [{"action": "fly"}]}]}, open(p, "w"))
            with self.assertRaises(ValueError):
                uiaudit.load_script(p)
            self.assertEqual(uiaudit.main(["--base-url", "http://x", "--script", p, "--out", d]), 2)
        finally:
            shutil.rmtree(d)

    def test_env_values_and_url_sanitising(self):
        os.environ["UIAUDIT_TEST_VAL"] = "v"
        self.assertEqual(uiaudit.resolve_value("${ENV:UIAUDIT_TEST_VAL}"), "v")
        with self.assertRaises(ValueError):
            uiaudit.resolve_value("${ENV:UIAUDIT_NOT_SET_XYZ}")
        self.assertEqual(uiaudit.sanitize_url("http://h/p?token=abc#x"), "http://h/p")


class BrowserTests(unittest.TestCase):
    def test_audit_finds_planted_defects(self):
        try:
            import playwright  # noqa: F401
        except ImportError:
            self.skipTest("playwright not installed")
        d = tempfile.mkdtemp()
        site = os.path.join(d, "site")
        os.makedirs(site)
        open(os.path.join(site, "index.html"), "w").write(PAGE)
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=site)
        handler.log_message = lambda *a, **k: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            script = os.path.join(d, "audit.json")
            json.dump({"runs": [{"name": "signed-out", "steps": [
                {"action": "navigate", "path": "/index.html"}, {"action": "wait", "selector": "#go"},
                {"action": "fill", "selector": "#ok", "value": "${ENV:PATH}"},
                {"action": "snapshot", "name": "home"}]}]}, open(script, "w"))
            out = os.path.join(d, "out")
            rc = uiaudit.main(["--base-url", f"http://127.0.0.1:{srv.server_address[1]}", "--script", script, "--out", out])
            if rc == 3:
                self.skipTest("browser could not launch")
            self.assertEqual(rc, 1)
            report = json.load(open(os.path.join(out, "report.json")))
            snap = report["runs"][0]["snapshots"][0]
            kinds = {i["kind"] for w in snap["widths"].values() for i in w["issues"]}
            kinds |= {i["kind"] for i in snap["page_issues"]}
            for k in ("overflow", "unlabeled-input", "unnamed-control", "image-no-alt", "hidden-rendered",
                      "console-error", "failed-request"):
                self.assertIn(k, kinds)
            for w in ("375", "1280"):
                self.assertTrue(os.path.isfile(os.path.join(out, snap["widths"][w]["screenshot"])))
            self.assertNotIn(os.environ["PATH"], open(os.path.join(out, "report.json")).read())
        finally:
            srv.shutdown()
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()

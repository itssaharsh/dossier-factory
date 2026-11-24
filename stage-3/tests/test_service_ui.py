"""Browser test of the dossier screen (S3-2, gate verdict on 0091f7b: ui.md rule 10).

A contested executives title shows the chosen name and every competing name with its source
(excerpt, link, page kind, date, provider). Needs Playwright with Chromium (e.g. the probe
venv); skipped when it is not installed.
"""
from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    sync_playwright = None

from tests.test_service_stage3 import S3Base, cand  # noqa: E402


@unittest.skipIf(sync_playwright is None, "playwright not installed")
class TestExecutivesContestedUI(S3Base):
    def test_competing_executive_names_show_sources(self):
        t = self.login()
        A, B = "https://t.test/team", "https://bizdata.test/t"
        self.eng.cands = [
            cand("legal_name", "T Inc.", A, "2021-01-01"),
            cand("executives", "Rowan Kerrigan", A, "2025-01-01", title="cto"),
            cand("executives", "Mirela Drummond", B, "2025-02-01", kind="aggregator", title="cto"),
            cand("executives", "Ana Silva", A, "2025-01-01", title="cfo"),
        ]
        d = self.build(t, "t.test", first=True)
        self.assertEqual(d["fields"]["executives"]["status"], "contested")
        with sync_playwright() as p:
            br = p.chromium.launch()
            try:
                for width in (375, 1280):
                    pg = br.new_page(viewport={"width": width, "height": 900})
                    pg.goto(f"http://127.0.0.1:{self.port}/login")
                    pg.fill("[data-testid=login-email]", "ada@example.com")
                    pg.fill("[data-testid=login-password]", "correct horse")
                    pg.click("[data-testid=login-submit]")
                    pg.wait_for_selector("[data-testid=research-domain]")
                    pg.goto(f"http://127.0.0.1:{self.port}/dossiers/t.test")
                    errors = []
                    pg.on("pageerror", lambda e: errors.append(str(e)))
                    row = pg.wait_for_selector(".exec-card .exec-row[data-title=cto]", timeout=10000)
                    self.assertEqual(errors, [])
                    text = row.inner_text()
                    self.assertIn("Rowan Kerrigan", text)
                    self.assertIn("Mirela Drummond", text)
                    self.assertIn("cto is Mirela Drummond.", text)        # its excerpt
                    self.assertIn("Data aggregator", text)                 # its page kind
                    self.assertIn("via Nimble", text)                      # its provider
                    hrefs = [a.get_attribute("href") for a in row.query_selector_all("a")]
                    self.assertIn(B, hrefs)                                # a link to its page
                    self.assertIn(A, hrefs)
                    self.assertEqual(pg.evaluate("document.documentElement.scrollWidth"), width)
                    # no stage-2 data-testid on the executives card
                    self.assertEqual(pg.query_selector_all(".exec-card [data-testid]"), [])
                    pg.close()
            finally:
                br.close()


if __name__ == "__main__":
    unittest.main()

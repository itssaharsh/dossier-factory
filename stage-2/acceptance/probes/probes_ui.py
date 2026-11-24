"""Stage-2 browser probes (Playwright, Chromium) at 375 and 1280 CSS px.

Every data-testid of the stage-2 specification, the flows (research, refresh, polling,
latest-read-wins, lost responses, upgrade) and the standards/ui.md checks (no horizontal
scroll, labels, names, hidden, focus, contrast, distinct states, no external assets).
Built on tools/uiaudit.py's DOM checks. Run by run.py with a Python that has playwright
(/work/probe-venv/bin/python)."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
import urllib.parse

from lib import FIXTURE, PASSWORD, new_key, probe, q

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..", "..", "..", "tools")))
import uiaudit  # noqa: E402

FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]
WIDTHS = (375, 1280)

CONTRAST_JS = r"""
() => {
  const parse = c => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(',').map(x => parseFloat(x)); return {r:p[0], g:p[1], b:p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const bgOf = el => { for (let e = el; e; e = e.parentElement) { const c = parse(getComputedStyle(e).backgroundColor);
      if (c && c.a > 0.5) return c; } return {r:255, g:255, b:255, a:1}; };
  const vis = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && parseFloat(s.opacity) > 0.1; };
  const bad = [];
  const els = [...document.querySelectorAll('[data-testid], [data-testid] *, label, button, a')];
  for (const el of els.slice(0, 600)) {
    if (!vis(el)) continue;
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own) continue;
    const s = getComputedStyle(el), fg = parse(s.color); if (!fg) continue;
    const bg = bgOf(el); const L1 = lum(fg), L2 = lum(bg);
    const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const size = parseFloat(s.fontSize), bold = parseInt(s.fontWeight) >= 700;
    const need = (size >= 24 || (bold && size >= 18.66)) ? 3 : 4.5;
    if (ratio + 0.01 < need) bad.push((el.getAttribute('data-testid') || el.tagName.toLowerCase()) + ' ' + ratio.toFixed(2));
  }
  return bad.slice(0, 8);
}
"""

SIG_JS = r"""
(el) => { if (!el) return null; const out = new Set();
  for (const e of [el, ...el.querySelectorAll('*')]) { const s = getComputedStyle(e);
    if (s.display === 'none' || s.visibility === 'hidden') continue;
    out.add([s.color, s.backgroundColor, s.borderTopColor, s.borderLeftColor, s.fontWeight,
             s.textDecorationLine, s.fontStyle, s.outlineColor].join('|')); }
  return [...out].sort().join('#'); }
"""

LABEL_JS = r"""
(el) => { if (!el) return false;
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const t = e => (e.innerText || '').trim();
  if (el.id) { const l = document.querySelector('label[for="' + CSS.escape(el.id) + '"]'); if (l && vis(l) && t(l)) return true; }
  const w = el.closest('label'); if (w && vis(w) && t(w)) return true;
  for (const id of (el.getAttribute('aria-labelledby') || '').split(/\s+/)) {
    const l = id && document.getElementById(id); if (l && vis(l) && t(l)) return true; }
  return false; }
"""

FOCUS_JS = r"""
(el) => { el.blur(); const a = getComputedStyle(el); const before = [a.outlineStyle, a.outlineWidth, a.boxShadow].join('|');
  el.focus({focusVisible: true}); const b = getComputedStyle(el);
  const ow = parseFloat(b.outlineWidth) || 0;
  return {visible: (b.outlineStyle !== 'none' && ow >= 1) || (b.boxShadow && b.boxShadow !== 'none'),
          changed: before !== [b.outlineStyle, b.outlineWidth, b.boxShadow].join('|'), ow}; }
"""


def tid(page, t):
    return page.locator(f'[data-testid="{t}"]')


class UI:
    """One browser for a probe; helpers that turn findings into ctx checks."""

    def __init__(self, ctx, pw):
        self.ctx, self.pw = ctx, pw
        self.base = f"http://{ctx.svc.host}:{ctx.svc.port}"
        self.external = []

    async def page(self, width, auth=None):
        b = self.ctx.extra["browser"]
        c = await b.new_context(viewport={"width": width, "height": 900})
        p = await c.new_page()
        p.set_default_timeout(10000)
        p.on("request", lambda r: self._req(r))
        p.console_errors = []
        p.on("console", lambda m: p.console_errors.append(m.text) if m.type == "error" else None)
        if auth:
            await self.login(p, *auth)
        return p

    def _req(self, r):
        host = urllib.parse.urlsplit(r.url).netloc
        if r.url.startswith(("http://", "https://", "ws://", "wss://")) and host != f"{self.ctx.svc.host}:{self.ctx.svc.port}":
            self.external.append(r.url.split("?")[0])

    async def goto(self, p, path):
        await p.goto(self.base + path, wait_until="domcontentloaded")
        try:
            await p.wait_for_load_state("networkidle", timeout=4000)
        except Exception:  # noqa: BLE001
            pass

    async def login(self, p, email, password=PASSWORD):
        await self.goto(p, "/login")
        await tid(p, "login-email").fill(email)
        await tid(p, "login-password").fill(password)
        await tid(p, "login-submit").click()
        await tid(p, "current-user").first.wait_for(state="visible")

    async def visible(self, p, t, timeout=8000):
        try:
            await tid(p, t).first.wait_for(state="visible", timeout=timeout)
            return True
        except Exception:  # noqa: BLE001
            return False

    async def absent(self, p, t):
        return await tid(p, t).count() == 0 or not await tid(p, t).first.is_visible()

    async def text(self, p, t):
        return (await tid(p, t).first.inner_text()).strip()

    async def attr(self, p, t, a):
        return await tid(p, t).first.get_attribute(a)

    async def audit(self, p, label):
        """standards/ui.md checks via tools/uiaudit.py's DOM checks, plus contrast."""
        c = self.ctx
        dom = await p.evaluate(uiaudit.DOM_CHECKS_JS)
        issues = uiaudit.issues_from_checks(dom, [])
        for kind in ("overflow", "unlabeled-input", "unnamed-control", "image-no-alt", "hidden-rendered"):
            got = [i["detail"] for i in issues if i["kind"] == kind]
            c.check(f"{label}.U_A11Y.{kind}", not got, "; ".join(got)[:400])
        bad = await p.evaluate(CONTRAST_JS)
        c.check(f"{label}.U_A11Y.contrast", not bad, f"low contrast: {bad}")
        for el in await p.locator("[data-testid]:is(input, textarea, select)").all():
            if await el.is_visible():
                name = await el.get_attribute("data-testid")
                c.check(f"{label}.U_A11Y.visible_label.{name}", await el.evaluate(LABEL_JS), "no visible label")

    async def focus_check(self, p, t, label):
        loc = tid(p, t).first
        if await loc.count() and await loc.is_visible():
            r = await loc.evaluate(FOCUS_JS)
            self.ctx.check(f"{label}.U_A11Y.focus_visible.{t}", r["visible"], f"no visible focus ring: {r}")


def api_doc(ctx, tok, d):
    return ctx.get(tok, d).json


def uirun(fn):
    """Run an async UI probe body with a fresh Playwright browser."""
    def wrapper(ctx):
        from playwright.async_api import async_playwright

        async def main():
            async with async_playwright() as pw:
                browser = await pw.chromium.launch()
                ctx.extra["browser"] = browser
                ui = UI(ctx, pw)
                try:
                    await fn(ctx, ui)
                finally:
                    ctx.check("U_NO_EXTERNAL", not ui.external, f"external requests: {sorted(set(ui.external))[:5]}")
                    await browser.close()
        asyncio.run(asyncio.wait_for(main(), timeout=600))
    wrapper.__name__ = fn.__name__
    return wrapper


def seed(ctx, domains, tok=None):
    tok = tok or ctx.reset()
    for d in domains:
        ctx.create(tok, d)
    docs = {d: ctx.wait(tok, d)[0] for d in domains}
    return tok, docs


# ---------------------------------------------------------------- auth and routes
@probe("U_AUTH", ["R2.44", "R2.40"], group="ui")
@uirun
async def u_auth(ctx, ui):
    ctx.reset()
    for w in WIDTHS:
        p = await ui.page(w)
        await ui.goto(p, "/signup")
        for t in ("signup-email", "signup-password", "signup-display-name", "signup-submit"):
            ctx.check(f"{w}.{t}", await ui.visible(p, t), "missing")
        ctx.check(f"{w}.no_auth_error_initially", await tid(p, "auth-error").count() == 0
                  or not await tid(p, "auth-error").first.is_visible())
        await ui.audit(p, f"{w}.signup")
        await ui.focus_check(p, "signup-email", f"{w}.signup")
        await tid(p, "signup-email").fill("ada@example.com")         # taken
        await tid(p, "signup-password").fill(PASSWORD)
        await tid(p, "signup-display-name").fill("Again")
        await tid(p, "signup-submit").click()
        ok = await ui.visible(p, "auth-error")
        ctx.check(f"{w}.signup_taken_error", ok and await ui.text(p, "auth-error") != "", "no auth-error for taken email")
        email = f"ui{w}-{new_key()[-8:]}@example.com"
        await tid(p, "signup-email").fill(email)
        await tid(p, "signup-display-name").fill(f"Wren {w}")
        await tid(p, "signup-submit").click()
        ok = await ui.visible(p, "current-user")
        ctx.check(f"{w}.signup_signed_in", ok and f"Wren {w}" in await ui.text(p, "current-user"))
        ctx.check(f"{w}.auth_error_gone", await ui.absent(p, "auth-error"))
        ctx.check(f"{w}.logout_present", await ui.visible(p, "logout-button"))
        await ui.audit(p, f"{w}.signed_in")
        await tid(p, "logout-button").first.click()
        await p.wait_for_timeout(500)
        ctx.check(f"{w}.logout_signs_out", await ui.absent(p, "current-user"))
        await ui.goto(p, "/login")
        for t in ("login-email", "login-password", "login-submit"):
            ctx.check(f"{w}.{t}", await ui.visible(p, t))
        await ui.audit(p, f"{w}.login")
        await ui.focus_check(p, "login-submit", f"{w}.login")
        await tid(p, "login-email").fill("ada@example.com")
        await tid(p, "login-password").fill("wrong horse")
        await tid(p, "login-submit").click()
        ok = await ui.visible(p, "auth-error")
        ctx.check(f"{w}.login_wrong_pw_error", ok and await ui.text(p, "auth-error") != "")
        await ui.audit(p, f"{w}.login_error")
        await tid(p, "login-password").fill(PASSWORD)
        await tid(p, "login-submit").click()
        ok = await ui.visible(p, "current-user")
        ctx.check(f"{w}.login_ok", ok and "Ada" in await ui.text(p, "current-user"))
        ctx.check(f"{w}.login_error_cleared", await ui.absent(p, "auth-error"))
        await p.context.close()


@probe("U_ROUTES", ["R2.35", "R2.39", "R2.40", "R2.43", "R2.44"], group="ui")
@uirun
async def u_routes(ctx, ui):
    tok, docs = seed(ctx, ["probe-theta.test"])
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        for path in ("/", "/dossiers/probe-theta.test", "/dossiers/probe-theta.test/evidence", "/contested",
                     "/signup", "/login"):
            await ui.goto(p, path)
            ok = await ui.visible(p, "current-user")
            ctx.check(f"{w}.{path}.current_user", ok and "Ada" in await ui.text(p, "current-user"),
                      "current-user missing on a signed-in screen")
            await ui.audit(p, f"{w}.{path}")
        await p.context.close()


# ---------------------------------------------------------------- list and research
@probe("U_LIST", ["R2.47"], group="ui")
@uirun
async def u_list(ctx, ui):
    tok, docs = seed(ctx, ["probe-zeta.test", "probe-alpha.test", "probe-gamma.test"])
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/")
        ctx.check(f"{w}.dossier_list", await ui.visible(p, "dossier-list"))
        items = await p.locator('[data-testid="dossier-list"] [data-testid^="dossier-item-"]').all()
        ids = [await i.get_attribute("data-testid") for i in items]
        ctx.check(f"{w}.order", ids == [f"dossier-item-{d}" for d in sorted(docs)], repr(ids))
        for d, doc in docs.items():
            it = tid(p, f"dossier-item-{d}")
            if not await it.count():
                continue
            txt = await it.first.inner_text()
            ln = doc["fields"]["legal_name"]["value"]
            ctx.check(f"{w}.{d}.state", await it.first.get_attribute("data-state") == doc["state"])
            ctx.check(f"{w}.{d}.text", d in txt and (ln is None or ln in txt), f"{txt!r} lacks {d} / {ln!r}")
            href = await it.first.get_attribute("href") or await it.first.locator("a").first.get_attribute("href")
            ctx.check(f"{w}.{d}.link", href is not None and urllib.parse.urlsplit(href).path.rstrip("/") == f"/dossiers/{d}",
                      repr(href))
        await ui.audit(p, f"{w}.list")
        await ui.focus_check(p, "research-domain", f"{w}.list")
        await ui.focus_check(p, "research-submit", f"{w}.list")
        await tid(p, "dossier-search").fill("ZETA")
        await p.wait_for_timeout(1200)
        vis = [await i.get_attribute("data-testid") for i in
               await p.locator('[data-testid^="dossier-item-"]').all() if await i.is_visible()]
        ctx.check(f"{w}.search_filters", vis == ["dossier-item-probe-zeta.test"], repr(vis))
        await tid(p, "dossier-search").fill("holdings, inc")      # legal_name match only
        await p.wait_for_timeout(1200)
        vis = [await i.get_attribute("data-testid") for i in
               await p.locator('[data-testid^="dossier-item-"]').all() if await i.is_visible()]
        ctx.check(f"{w}.search_legal_name", vis == ["dossier-item-probe-alpha.test"], repr(vis))
        await tid(p, "dossier-search").fill("no-such-company")
        await p.wait_for_timeout(1200)
        ctx.check(f"{w}.empty_dossiers", await ui.visible(p, "empty-dossiers", 4000)
                  and await ui.text(p, "empty-dossiers") != "")
        await ui.audit(p, f"{w}.list_empty")
        await p.context.close()


@probe("U_RESEARCH", ["R2.45", "R2.56"], group="ui")
@uirun
async def u_research(ctx, ui):
    for w in WIDTHS:
        tok = ctx.reset()
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/")
        await tid(p, "research-domain").fill("  WWW.Probe-Gamma.TEST. ")
        await tid(p, "research-submit").click()
        try:
            await p.wait_for_url(f"**/dossiers/probe-gamma.test", timeout=10000)
            ok = True
        except Exception:  # noqa: BLE001
            ok = False
        ctx.check(f"{w}.opens_normalised", ok, p.url)
        ctx.check(f"{w}.dossier_domain", await ui.visible(p, "dossier-domain")
                  and await ui.text(p, "dossier-domain") == "probe-gamma.test")
        st = await ui.text(p, "dossier-state") if await ui.visible(p, "dossier-state") else None
        ctx.check(f"{w}.state_text", st in ("building", "ready", "failed"), repr(st))
        ctx.wait(tok, "probe-gamma.test")
        # created by another client after this browser read the list
        await ui.goto(p, "/")
        ctx.create(tok, "probe-delta.test")
        ctx.wait(tok, "probe-delta.test")
        time.sleep(0.3)
        seq0 = (ctx.mock.log() or [{"seq": 0}])[-1]["seq"]
        await tid(p, "research-domain").fill("probe-delta.test")
        await tid(p, "research-submit").click()
        try:
            await p.wait_for_url("**/dossiers/probe-delta.test", timeout=10000)
            ok = True
        except Exception:  # noqa: BLE001
            ok = False
        ctx.check(f"{w}.existing_opens", ok, p.url)
        ok = await ui.visible(p, "dossier-state")
        ctx.check(f"{w}.existing_shows_ready", ok and await ui.text(p, "dossier-state") == "ready")
        await p.wait_for_timeout(800)
        ctx.check(f"{w}.existing_no_build", not [e for e in ctx.mock.log() if e["seq"] > seq0],
                  "provider calls after researching an existing domain")
        await p.context.close()


@probe("U_RESEARCH_ERROR", ["R2.46", "R2.41"], group="ui")
@uirun
async def u_research_error(ctx, ui):
    ctx.reset()
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/")
        await tid(p, "research-domain").fill("https://bad_domain/path")
        await tid(p, "research-submit").click()
        ok = await ui.visible(p, "research-error")
        ctx.check(f"{w}.invalid_domain_error", ok and await ui.text(p, "research-error") != "")
        ctx.check(f"{w}.stays_on_list", urllib.parse.urlsplit(p.url).path in ("/", ""), p.url)
        ctx.check(f"{w}.no_uncertain", await ui.absent(p, "research-uncertain"))
        await ui.audit(p, f"{w}.research_error")
        await p.context.close()


# ---------------------------------------------------------------- dossier, evidence, contested
async def check_dossier_screen(ctx, ui, p, doc, label):
    d = doc["domain"]
    ctx.check(f"{label}.dossier_domain", await ui.text(p, "dossier-domain") == d)
    ctx.check(f"{label}.dossier_state", await ui.text(p, "dossier-state") == doc["state"])
    ctx.check(f"{label}.dossier_spent", await ui.attr(p, "dossier-spent", "data-units") == str(doc["spent_units"])
              and await ui.text(p, "dossier-spent") != "")
    if doc["researched_at"] is None:
        ctx.check(f"{label}.researched_at_absent", await tid(p, "dossier-researched-at").count() == 0)
    else:
        ctx.check(f"{label}.researched_at", await ui.visible(p, "dossier-researched-at", 3000)
                  and await ui.text(p, "dossier-researched-at") != "")
    order = [await e.get_attribute("data-testid") for e in await p.locator('[data-testid^="field-"]').all()]
    order = [o for o in order if o in {f"field-{f}" for f in FIELDS}]
    ctx.check(f"{label}.field_order", order == [f"field-{f}" for f in FIELDS], repr(order))
    for f in FIELDS:
        fv = doc["fields"][f]
        ctx.check(f"{label}.{f}.status", await ui.attr(p, f"field-{f}", "data-status") == fv["status"])
        if fv["value"] is None:
            ctx.check(f"{label}.{f}.no_value", await tid(p, f"field-value-{f}").count() == 0)
        else:
            dv = await ui.attr(p, f"field-value-{f}", "data-value")
            ctx.check(f"{label}.{f}.data_value", dv == str(fv["value"]), f"{dv!r} != {fv['value']!r}")
            ctx.check(f"{label}.{f}.value_text", await ui.text(p, f"field-value-{f}") != "")
        ctx.check(f"{label}.{f}.contested_marker",
                  (await tid(p, f"field-contested-{f}").count() > 0) == (fv["status"] == "contested"))
        cits = fv["citations"]
        n_ui = await p.locator(f'[data-testid="field-citations-{f}"] [data-testid^="citation-{f}-"]').count()
        ctx.check(f"{label}.{f}.citation_count", n_ui == len(cits), f"{n_ui} != {len(cits)}")
        for i, c in enumerate(cits, 1):
            el = tid(p, f"citation-{f}-{i}")
            if not await el.count():
                ctx.check(f"{label}.{f}.citation_{i}", False, "missing")
                continue
            txt = " ".join((await el.first.inner_text()).split())
            hrefs = [await a.get_attribute("href") for a in await el.first.locator("a").all()]
            if await el.first.evaluate("e => e.tagName") == "A":
                hrefs.append(await el.first.get_attribute("href"))
            ctx.check(f"{label}.{f}.citation_{i}", " ".join(c["excerpt"].split()) in txt and c["url"] in hrefs
                      and await el.first.get_attribute("data-provider") == c["provider"],
                      f"text/href/provider mismatch: {txt[:120]!r} {hrefs}")
    href = await ui.attr(p, "dossier-evidence-link", "href")
    ctx.check(f"{label}.evidence_link", href is not None and urllib.parse.urlsplit(href).path == f"/dossiers/{d}/evidence",
              repr(href))
    for t in ("dossier-refresh", "dossier-reload"):
        ctx.check(f"{label}.{t}", await ui.visible(p, t, 3000))


@probe("U_DOSSIER", ["R2.48-R2.52", "R2.42", "R2.37"], group="ui")
@uirun
async def u_dossier(ctx, ui):
    tok, docs = seed(ctx, ["probe-theta.test", "probe-gamma.test", "probe-beta.test"])
    ctx.mock.all_faults("error")
    ctx.create(tok, "failed-one.test")
    docs["failed-one.test"] = ctx.wait(tok, "failed-one.test", timeout=60)[0]
    ctx.mock.all_faults("none")
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        for d, doc in docs.items():
            await ui.goto(p, f"/dossiers/{d}")
            if not await ui.visible(p, "dossier-domain"):
                ctx.check(f"{w}.{d}.loaded", False, "dossier screen did not render")
                continue
            await check_dossier_screen(ctx, ui, p, doc, f"{w}.{d}")
            await ui.audit(p, f"{w}.{d}")
            await ui.focus_check(p, "dossier-refresh", f"{w}.{d}")
        await ui.goto(p, "/dossiers/WWW.Probe-Gamma.TEST.")
        ok = await ui.visible(p, "dossier-domain")
        ctx.check(f"{w}.U_DOSSIER_NORM", ok and await ui.text(p, "dossier-domain") == "probe-gamma.test")
        await ui.goto(p, "/dossiers/nope-nothing.test")
        ctx.check(f"{w}.U_NOT_FOUND.shown", await ui.visible(p, "dossier-not-found")
                  and await ui.text(p, "dossier-not-found") != "")
        ctx.check(f"{w}.U_NOT_FOUND.no_fields", await tid(p, "field-legal_name").count() == 0)
        await ui.audit(p, f"{w}.not_found")
        await p.context.close()


@probe("U_EVIDENCE", ["R2.54"], group="ui")
@uirun
async def u_evidence(ctx, ui):
    tok, docs = seed(ctx, ["probe-theta.test", "probe-eta.test"])
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        for d, doc in docs.items():
            await ui.goto(p, f"/dossiers/{d}/evidence")
            for f in FIELDS:
                cands = doc["fields"][f]["candidates"]
                lab = f"{w}.{d}.{f}"
                ctx.check(f"{lab}.container", await tid(p, f"evidence-{f}").count() == 1)
                if not cands:
                    ctx.check(f"{lab}.empty", await ui.visible(p, f"evidence-empty-{f}", 3000))
                    continue
                n_ui = await p.locator(f'[data-testid="evidence-{f}"] [data-testid^="candidate-{f}-"]').count()
                ctx.check(f"{lab}.count", n_ui == len(cands), f"{n_ui} != {len(cands)}")
                for i, c in enumerate(cands, 1):
                    el = tid(p, f"candidate-{f}-{i}")
                    if not await el.count():
                        ctx.check(f"{lab}.{i}", False, "missing")
                        continue
                    e = el.first
                    got = {a: await e.get_attribute(f"data-{a}") for a in
                           ("value", "provider", "kind", "url", "published-at", "selected")}
                    want = {"value": str(c["value"]), "provider": c["provider"], "kind": c["kind"] or "",
                            "url": c["url"], "published-at": c["published_at"] or "",
                            "selected": "true" if c["selected"] else "false"}
                    if c["kind"] is None and got["kind"] in (None, ""):
                        got["kind"] = ""
                    ctx.check(f"{lab}.{i}.attrs", got == want, f"{got} != {want}")
                    txt = " ".join((await e.inner_text()).split())
                    ctx.check(f"{lab}.{i}.excerpt", " ".join(c["excerpt"].split()) in txt, txt[:160])
            await ui.audit(p, f"{w}.{d}.evidence")
        await p.context.close()


@probe("U_CONTESTED", ["R2.55"], group="ui")
@uirun
async def u_contested(ctx, ui):
    tok, docs = seed(ctx, ["probe-zeta.test"])
    zc = [f for f in FIELDS if docs["probe-zeta.test"]["fields"][f]["status"] == "contested"]
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/contested")
        if not zc:
            ctx.check(f"{w}.empty_contested", await ui.visible(p, "empty-contested")
                      and await ui.text(p, "empty-contested") != "")
            await ui.audit(p, f"{w}.contested_empty")
        await p.context.close()
    tok, docs = seed(ctx, ["probe-theta.test", "probe-alpha.test", "halvorsen-robotics.test"])
    want = [(d, f) for d in sorted(docs) for f in FIELDS if docs[d]["fields"][f]["status"] == "contested"]
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/contested")
        ids = [await e.get_attribute("data-testid") for e in
               await p.locator('[data-testid="contested-list"] [data-testid^="contested-item-"]').all()]
        ctx.check(f"{w}.order", ids == [f"contested-item-{d}-{f}" for d, f in want], f"{ids} != {want}")
        for d, f in want:
            el = tid(p, f"contested-item-{d}-{f}")
            if not await el.count():
                continue
            fv = docs[d]["fields"][f]
            txt = await el.first.inner_text()
            vals = []
            for c in fv["candidates"]:
                if str(c["value"]) not in vals:
                    vals.append(str(c["value"]))
            ctx.check(f"{w}.{d}.{f}.data_value", await el.first.get_attribute("data-value") == str(fv["value"]))
            ctx.check(f"{w}.{d}.{f}.text", d in txt and f in txt and all(v in txt for v in vals),
                      f"{txt[:200]!r} lacks domain/field/{vals} (RUL2-7)")
            href = await el.first.get_attribute("href") or await el.first.locator("a").first.get_attribute("href")
            ctx.check(f"{w}.{d}.{f}.link", href is not None and urllib.parse.urlsplit(href).path == f"/dossiers/{d}/evidence",
                      repr(href))
        await ui.audit(p, f"{w}.contested")
        await p.context.close()


# ---------------------------------------------------------------- refresh, polling, latest read
def _is_dossier_read(req, d):
    path = urllib.parse.urlsplit(req.url).path
    return req.method == "GET" and d in urllib.parse.unquote(path) and not path.endswith("/evidence") \
        and req.resource_type in ("fetch", "xhr", "document")


@probe("U_REFRESH", ["R2.51", "R2.56", "R2.53"], group="ui")
@uirun
async def u_refresh(ctx, ui):
    for w in WIDTHS:
        tok, docs = seed(ctx, ["probe-gamma.test"])
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/dossiers/probe-gamma.test")
        ctx.mock.all_faults("delay", seconds=3)
        posts, reads = [], []
        p.on("request", lambda r: posts.append(r) if r.method == "POST" and "refresh" in r.url else
             (reads.append(time.monotonic()) if _is_dossier_read(r, "probe-gamma.test") else None))
        await tid(p, "dossier-refresh").first.click()
        saw_building = False
        for _ in range(40):
            if await ui.visible(p, "dossier-state", 500) and await ui.text(p, "dossier-state") == "building":
                saw_building = True
                break
            await p.wait_for_timeout(100)
        ctx.check(f"{w}.refresh_sent", len(posts) == 1 and posts[0].headers.get("idempotency-key"), repr(posts))
        ctx.check(f"{w}.shows_building", saw_building)
        await ui.audit(p, f"{w}.building")
        ctx.mock.all_faults("none")
        done = False
        for _ in range(100):
            if await ui.text(p, "dossier-state") == "ready":
                done = True
                break
            await p.wait_for_timeout(200)
        ctx.check(f"{w}.U_POLL.ready_without_reload", done)
        gaps = [b - a for a, b in zip(reads, reads[1:])]
        ctx.check(f"{w}.U_POLL.every_2s", len(reads) >= 2 and max(gaps or [99]) <= 2.5,
                  f"{len(reads)} reads, max gap {max(gaps or [0]):.2f}s")
        api = api_doc(ctx, tok, "probe-gamma.test")
        await check_dossier_screen(ctx, ui, p, api, f"{w}.after_refresh")
        # reload reads without a build
        seq0 = (ctx.mock.log() or [{"seq": 0}])[-1]["seq"]
        n = len(reads)
        await tid(p, "dossier-reload").first.click()
        await p.wait_for_timeout(1000)
        ctx.check(f"{w}.reload_reads", len(reads) > n, "reload made no read")
        ctx.check(f"{w}.reload_no_build", not [e for e in ctx.mock.log() if e["seq"] > seq0])
        # refused refresh (simulated 404 answer) -> refresh-error, no uncertain
        async def refuse(route):
            await route.fulfill(status=404, content_type="application/json; charset=utf-8",
                                body=json.dumps({"error": {"code": "not_found", "message": "gone"}}))
        await p.route("**/*refresh*", refuse)
        await tid(p, "dossier-refresh").first.click()
        ok = await ui.visible(p, "refresh-error")
        ctx.check(f"{w}.refresh_error", ok and await ui.text(p, "refresh-error") != "")
        ctx.check(f"{w}.refresh_error_not_uncertain", await ui.absent(p, "refresh-uncertain"))
        await ui.audit(p, f"{w}.refresh_error")
        await p.unroute("**/*refresh*")
        await p.context.close()


@probe("U_REFRESH_COMPETING", ["R2.58"], group="ui")
@uirun
async def u_competing(ctx, ui):
    tok, docs = seed(ctx, ["probe-zeta.test"])
    p = await ui.page(375, ("ada@example.com",))
    await ui.goto(p, "/dossiers/probe-zeta.test")
    ctx.mock.all_faults("delay", seconds=3)
    other = ctx.refresh(ctx.login("bob@example.com"), "probe-zeta.test")
    resp = []
    p.on("response", lambda r: resp.append(r.status) if r.request.method == "POST" and "refresh" in r.url else None)
    await tid(p, "dossier-refresh").first.click()
    await p.wait_for_timeout(800)
    ctx.check("answered_202", resp == [202], repr(resp))
    ctx.mock.all_faults("none")
    done = False
    for _ in range(100):
        if await ui.text(p, "dossier-state") == "ready":
            done = True
            break
        await p.wait_for_timeout(200)
    ctx.check("follows_build_to_end", done and other.status == 202)
    ctx.check("no_error", await ui.absent(p, "refresh-error") and await ui.absent(p, "refresh-uncertain"))
    await p.context.close()


@probe("U_LATEST_READ", ["R2.57"], group="ui")
@uirun
async def u_latest(ctx, ui):
    tok, docs = seed(ctx, ["probe-alpha.test"])
    real = docs["probe-alpha.test"]["fields"]["legal_name"]["value"]
    for w in WIDTHS:
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/dossiers/probe-alpha.test")
        held = {"n": 0}

        async def handler(route):
            req = route.request
            if not _is_dossier_read(req, "probe-alpha.test"):
                await route.continue_()
                return
            held["n"] += 1
            if held["n"] == 1:
                r = await route.fetch()
                body = (await r.body()).decode("utf-8", "replace").replace(real, "Stale Alpha Ltd")
                await asyncio.sleep(3.0)
                try:
                    await route.fulfill(response=r, body=body)
                except Exception:  # noqa: BLE001  (request was cancelled by the page: fine)
                    pass
            else:
                await route.continue_()
        await p.route("**/*", handler)
        await tid(p, "dossier-reload").first.click()
        await p.wait_for_timeout(300)
        try:
            await tid(p, "dossier-reload").first.click(timeout=1500)
        except Exception:  # noqa: BLE001
            pass
        await p.wait_for_timeout(4500)
        overlap = held["n"] >= 2
        ctx.check(f"{w}.overlapping_reads_possible", overlap, "second reload sent no read while the first was pending")
        dv = await ui.attr(p, "field-value-legal_name", "data-value")
        ctx.check(f"{w}.latest_read_wins", dv == real, f"shows {dv!r} after a late stale response")
        await p.unroute("**/*", handler)
        # building polls: a delayed 'building' poll must not overwrite 'ready'
        ctx.mock.all_faults("delay", seconds=2)
        ctx.refresh(tok, "probe-alpha.test")
        await ui.goto(p, "/dossiers/probe-alpha.test")
        held2 = {"n": 0}

        async def h2(route):
            req = route.request
            if _is_dossier_read(req, "probe-alpha.test") and held2["n"] == 0 and req.resource_type != "document":
                held2["n"] += 1
                r = await route.fetch()
                await asyncio.sleep(7.0)
                try:
                    await route.fulfill(response=r)
                except Exception:  # noqa: BLE001
                    pass
            else:
                await route.continue_()
        await p.route("**/*", h2)
        ctx.mock.all_faults("none")
        await p.wait_for_timeout(9000)
        ctx.check(f"{w}.poll_latest_wins", await ui.text(p, "dossier-state") == "ready",
                  f"state shows {await ui.text(p, 'dossier-state')!r} after a late building poll")
        await p.unroute("**/*", h2)
        await p.context.close()


# ---------------------------------------------------------------- lost responses
async def _lose_first(p, match, log):
    state = {"n": 0}

    async def handler(route):
        req = route.request
        if req.method == "POST" and match(urllib.parse.urlsplit(req.url).path):
            state["n"] += 1
            log.append({"key": req.headers.get("idempotency-key"), "body": req.post_data})
            if state["n"] == 1:
                await route.fetch()                       # the server commits ...
                await route.abort("failed")               # ... and the browser never hears back
                return
        await route.continue_()
    await p.route("**/*", handler)
    return handler


def _body(s):
    try:
        return json.loads(s) if s else None
    except ValueError:
        return s


@probe("U_UNCERTAIN", ["R2.59", "R2.46", "R2.41"], group="ui")
@uirun
async def u_uncertain(ctx, ui):
    for w in WIDTHS:
        tok = ctx.reset()
        p = await ui.page(w, ("ada@example.com",))
        await ui.goto(p, "/")
        sent = []
        h = await _lose_first(p, lambda path: path.rstrip("/") == "/dossiers", sent)
        await tid(p, "research-domain").fill("probe-zeta.test")
        await tid(p, "research-submit").click()
        ok = await ui.visible(p, "research-uncertain")
        ctx.check(f"{w}.research_uncertain", ok and await ui.text(p, "research-uncertain") != "")
        ctx.check(f"{w}.research_not_error", await ui.absent(p, "research-error"))
        await ui.audit(p, f"{w}.research_uncertain")
        try:
            un_sig = await tid(p, "research-uncertain").first.evaluate(SIG_JS)
        except Exception:  # noqa: BLE001
            un_sig = None
        ctx.wait(tok, "probe-zeta.test")
        await tid(p, "research-submit").click()
        try:
            await p.wait_for_url("**/dossiers/probe-zeta.test", timeout=10000)
            ok = True
        except Exception:  # noqa: BLE001
            ok = False
        ctx.check(f"{w}.retry_opens_dossier", ok, p.url)
        ctx.check(f"{w}.retry_same_key_body", len(sent) >= 2 and sent[0]["key"] and sent[1]["key"] == sent[0]["key"]
                  and _body(sent[1]["body"]) == _body(sent[0]["body"]), repr(sent))
        ctx.check(f"{w}.retry_clears", await ui.absent(p, "research-uncertain") and await ui.absent(p, "research-error"))
        dom = [e for e in ctx.mock.log() if e.get("method") == "search" and e.get("status") == 200
               and e.get("query") == "probe-zeta.test"]
        ctx.check(f"{w}.one_build", len(dom) == 1, f"{len(dom)} builds")
        await p.unroute("**/*", h)
        # refused research (invalid domain) vs uncertain look different
        await ui.goto(p, "/")
        await tid(p, "research-domain").fill("bad_domain")
        await tid(p, "research-submit").click()
        if await ui.visible(p, "research-error") and un_sig is not None:
            er_sig = await tid(p, "research-error").first.evaluate(SIG_JS)
            ctx.check(f"{w}.U_STATES_DISTINCT.error_vs_uncertain", er_sig != un_sig, "same styling")
        # refresh lost
        await ui.goto(p, "/dossiers/probe-zeta.test")
        sent = []
        h = await _lose_first(p, lambda path: path.endswith("/refresh"), sent)
        seq0 = (ctx.mock.log() or [{"seq": 0}])[-1]["seq"]
        await tid(p, "dossier-refresh").first.click()
        ok = await ui.visible(p, "refresh-uncertain")
        ctx.check(f"{w}.refresh_uncertain", ok and await ui.text(p, "refresh-uncertain") != "")
        ctx.check(f"{w}.refresh_not_error", await ui.absent(p, "refresh-error"))
        await ui.audit(p, f"{w}.refresh_uncertain")
        await tid(p, "dossier-refresh").first.click()
        await p.wait_for_timeout(1500)
        ctx.check(f"{w}.refresh_retry_same_key", len(sent) >= 2 and sent[1]["key"] == sent[0]["key"], repr(sent))
        ctx.check(f"{w}.refresh_retry_clears", await ui.absent(p, "refresh-uncertain") and await ui.absent(p, "refresh-error"))
        ctx.wait(tok, "probe-zeta.test")
        await p.wait_for_timeout(1000)
        dom = [e for e in ctx.mock.log() if e["seq"] > seq0 and e.get("method") == "search"
               and e.get("status") == 200 and e.get("query") == "probe-zeta.test"]
        ctx.check(f"{w}.refresh_one_build", len(dom) == 1, f"{len(dom)} builds")
        await p.unroute("**/*", h)
        await p.context.close()


@probe("U_STATES_DISTINCT", ["R2.41"], group="ui")
@uirun
async def u_states(ctx, ui):
    tok, docs = seed(ctx, ["probe-theta.test", "probe-alpha.test"])
    ctx.mock.all_faults("error")
    ctx.create(tok, "failed-two.test")
    ctx.wait(tok, "failed-two.test", timeout=60)
    ctx.mock.all_faults("none")
    p = await ui.page(1280, ("ada@example.com",))
    sig = {}
    await ui.goto(p, "/dossiers/probe-alpha.test")
    for f in FIELDS:
        st = docs["probe-alpha.test"]["fields"][f]["status"]
        sig.setdefault(st, await tid(p, f"field-{f}").first.evaluate(SIG_JS))
    sig["state:ready"] = await tid(p, "dossier-state").first.evaluate(SIG_JS)
    await ui.goto(p, "/dossiers/probe-theta.test")
    for f in FIELDS:
        st = docs["probe-theta.test"]["fields"][f]["status"]
        sig.setdefault(st, await tid(p, f"field-{f}").first.evaluate(SIG_JS))
    await ui.goto(p, "/dossiers/failed-two.test")
    sig["state:failed"] = await tid(p, "dossier-state").first.evaluate(SIG_JS)
    f0 = FIELDS[0]
    sig.setdefault("unknown", await tid(p, f"field-{f0}").first.evaluate(SIG_JS))
    ctx.mock.all_faults("delay", seconds=3)
    ctx.refresh(tok, "probe-alpha.test")
    await ui.goto(p, "/dossiers/probe-alpha.test")
    sig["state:building"] = await tid(p, "dossier-state").first.evaluate(SIG_JS)
    ctx.mock.all_faults("none")
    for a, b in (("known", "unknown"), ("known", "contested"), ("unknown", "contested"),
                 ("state:ready", "state:failed"), ("state:ready", "state:building"), ("state:failed", "state:building")):
        if a in sig and b in sig:
            ctx.check(f"{a}_vs_{b}", sig[a] != sig[b], "identical computed styling")
        else:
            ctx.check(f"{a}_vs_{b}", False, f"state not reached: {sorted(sig)}")
    ctx.wait(tok, "probe-alpha.test")
    await p.context.close()


# ---------------------------------------------------------------- upgrade (in place)
@probe("U_UPGRADE", ["R2.61", "R2.62", "R2.65"], group="ui")
@uirun
async def u_upgrade(ctx, ui):
    tok, docs = seed(ctx, ["probe-alpha.test"])
    p = await ui.page(375, ("ada@example.com",))
    await ui.goto(p, "/")
    sent = []
    h = await _lose_first(p, lambda path: path.rstrip("/") == "/dossiers", sent)
    await tid(p, "research-domain").fill("probe-gamma.test")
    await tid(p, "research-submit").click()
    ctx.check("uncertain_before_upgrade", await ui.visible(p, "research-uncertain"))
    ctx.wait(tok, "probe-gamma.test")
    exp = ctx.svc.get("/_test/export", timeout=15, limit=10).json
    r = ctx.svc.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    r = ctx.svc.post("/_test/import", exp, timeout=15, limit=10)
    ctx.check("import_204", r.status == 204, repr(r))
    seq0 = (ctx.mock.log() or [{"seq": 0}])[-1]["seq"]
    await tid(p, "research-submit").click()                  # no reload, same screen
    try:
        await p.wait_for_url("**/dossiers/probe-gamma.test", timeout=10000)
        ok = True
    except Exception:  # noqa: BLE001
        ok = False
    ctx.check("retry_recovers_after_import", ok and len(sent) >= 2 and sent[1]["key"] == sent[0]["key"], repr(sent))
    ctx.check("still_signed_in", await ui.visible(p, "current-user"))
    await p.wait_for_timeout(800)
    ctx.check("no_new_build", not [e for e in ctx.mock.log() if e["seq"] > seq0 and e.get("method") == "search"])
    await p.unroute("**/*", h)
    await ui.goto(p, "/")
    ctx.check("imported_listed", await tid(p, "dossier-item-probe-alpha.test").count() == 1
              and await tid(p, "dossier-item-probe-gamma.test").count() == 1)
    await p.context.close()

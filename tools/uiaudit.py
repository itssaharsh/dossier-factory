#!/usr/bin/env python3
"""Browser audit of a running web app (Playwright, Chromium).

  uiaudit.py --base-url http://localhost:8000 --script audit.json --out audit-out/

audit.json is either a list of steps or {"runs": [{"name": "signed-out", "steps": [...]}, ...]}.
Each run gets a fresh browser context (so signed-out and signed-in sequences do not leak).
Steps (one object each):
  {"action": "navigate", "path": "/login"}
  {"action": "fill",     "selector": "#email", "value": "a@example.com"}
  {"action": "click",    "selector": "button[type=submit]"}
  {"action": "wait",     "selector": ".dashboard"}      or  {"action": "wait", "text": "Welcome"}
  {"action": "snapshot", "name": "dashboard"}
A fill value of the form "${ENV:NAME}" is read from the environment, so secrets never
live in the script; fill values are never printed or written to the report.

At every snapshot, at widths 375 and 1280, it records: a full-page PNG, horizontal overflow,
inputs without an accessible label, buttons/links without an accessible name, images without
alt, elements with the `hidden` attribute that are still rendered, focus visibility (Tab
through the first 15 focusables; warning only, it is a heuristic), plus console errors and
failed network requests seen since the previous snapshot (query strings are stripped).

Output in --out: report.json, summary.txt, PNGs.
Exit codes: 0 no error-level issue, 1 error-level issue found, 2 usage/script error,
3 Playwright not installed or browser could not launch.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from urllib.parse import urlsplit, urlunsplit

WIDTHS = (375, 1280)
ERROR_KINDS = {"overflow", "unlabeled-input", "unnamed-control", "image-no-alt", "hidden-rendered",
               "console-error", "failed-request", "step-failed"}
ACTIONS = {"navigate": ("path",), "fill": ("selector", "value"), "click": ("selector",),
           "wait": (), "snapshot": ("name",)}

# Runs in the page. Returns lists of short descriptions of offending elements.
DOM_CHECKS_JS = r"""
() => {
  const vis = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const desc = el => { let d = el.tagName.toLowerCase();
    if (el.id) d += '#' + el.id;
    else if (el.getAttribute('name')) d += '[name=' + el.getAttribute('name') + ']';
    else if (typeof el.className === 'string' && el.className.trim()) d += '.' + el.className.trim().split(/\s+/)[0];
    return d; };
  const byId = id => document.getElementById(id);
  const text = el => (el.innerText || el.textContent || '').trim();
  const labelledBy = el => (el.getAttribute('aria-labelledby') || '').split(/\s+/)
    .some(id => id && byId(id) && text(byId(id)));
  const out = {};
  const w = window.innerWidth;
  out.overflow = { scrollWidth: document.documentElement.scrollWidth, innerWidth: w,
    overflowing: document.documentElement.scrollWidth > w,
    offenders: [...document.querySelectorAll('body *')].filter(e => vis(e) &&
      e.getBoundingClientRect().right > w + 1).slice(0, 5).map(desc) };
  out.unlabeledInputs = [...document.querySelectorAll('input, select, textarea')].filter(el => {
    const t = (el.getAttribute('type') || '').toLowerCase();
    if (['hidden', 'submit', 'button', 'reset', 'image'].includes(t) || !vis(el)) return false;
    if (el.getAttribute('aria-label') || labelledBy(el) || el.getAttribute('title')) return false;
    if (el.id && document.querySelector('label[for="' + CSS.escape(el.id) + '"]')) return false;
    if (el.closest('label')) return false;
    return true; }).map(desc);
  out.unnamedControls = [...document.querySelectorAll('button, a[href], [role=button], [role=link], input[type=submit], input[type=button]')]
    .filter(el => {
      if (!vis(el)) return false;
      if (el.getAttribute('aria-label') || labelledBy(el) || el.getAttribute('title')) return false;
      if (text(el)) return false;
      if (el.tagName === 'INPUT' && el.value) return false;
      if ([...el.querySelectorAll('img[alt], svg[aria-label], svg title')].some(i =>
        (i.getAttribute('alt') || i.getAttribute('aria-label') || i.textContent || '').trim())) return false;
      return true; }).map(desc);
  out.imagesNoAlt = [...document.querySelectorAll('img:not([alt])')]
    .filter(el => el.getAttribute('role') !== 'presentation' && el.getAttribute('aria-hidden') !== 'true').map(desc);
  out.hiddenRendered = [...document.querySelectorAll('[hidden]')]
    .filter(el => getComputedStyle(el).display !== 'none').map(desc);
  return out;
}
"""

FOCUS_PREP_JS = r"""
() => {
  const sel = 'a[href], button, input, select, textarea, [tabindex]';
  const props = el => { const s = getComputedStyle(el);
    return [s.outlineStyle, s.outlineWidth, s.outlineColor, s.boxShadow, s.borderColor,
            s.backgroundColor, s.color, s.textDecorationLine].join('|'); };
  window.__uiaudit = { props, base: new WeakMap() };
  document.activeElement && document.activeElement.blur();
  for (const el of document.querySelectorAll(sel)) window.__uiaudit.base.set(el, props(el));
}
"""

FOCUS_CHECK_JS = r"""
() => {
  const el = document.activeElement, u = window.__uiaudit;
  if (!el || el === document.body || !u.base.has(el)) return null;
  const now = u.props(el);
  const desc = (el.tagName.toLowerCase() + (el.id ? '#' + el.id : ''));
  return { desc, changed: now !== u.base.get(el) };
}
"""


def sanitize_url(url: str) -> str:
    try:
        p = urlsplit(url)
        return urlunsplit((p.scheme, p.netloc, p.path, "", ""))
    except ValueError:
        return url.split("?")[0]


def load_script(path: str) -> list[dict]:
    """Normalise to [{'name', 'steps'}]; raises ValueError with a readable message."""
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    runs = data["runs"] if isinstance(data, dict) and "runs" in data else [{"name": "run", "steps": data}]
    if not isinstance(runs, list) or not runs:
        raise ValueError("script needs a list of steps or {\"runs\": [...]}")
    out = []
    for r, run in enumerate(runs):
        steps = run.get("steps") if isinstance(run, dict) else None
        if not isinstance(steps, list):
            raise ValueError(f"run {r} needs a steps list")
        for n, st in enumerate(steps):
            act = st.get("action") if isinstance(st, dict) else None
            if act not in ACTIONS:
                raise ValueError(f"run {r} step {n}: action must be one of {sorted(ACTIONS)}")
            missing = [k for k in ACTIONS[act] if k not in st]
            if act == "wait" and not ({"selector", "text"} & st.keys()):
                missing = ["selector or text"]
            if missing:
                raise ValueError(f"run {r} step {n} ({act}): missing {', '.join(missing)}")
        out.append({"name": re.sub(r"[^A-Za-z0-9_.-]+", "-", str(run.get("name", f"run{r + 1}"))), "steps": steps})
    return out


def resolve_value(value: str) -> str:
    m = re.fullmatch(r"\$\{ENV:([A-Za-z_][A-Za-z0-9_]*)\}", str(value))
    if not m:
        return str(value)
    if m.group(1) not in os.environ:
        raise ValueError(f"environment variable {m.group(1)} is not set")
    return os.environ[m.group(1)]


def issues_from_checks(dom: dict, focus: list[dict]) -> list[dict]:
    """Turn raw page findings into [{kind, level, detail}]."""
    out = []
    o = dom["overflow"]
    if o["overflowing"]:
        out.append({"kind": "overflow", "level": "error",
                    "detail": f"scrollWidth {o['scrollWidth']} > innerWidth {o['innerWidth']}; "
                              f"wide elements: {', '.join(o['offenders']) or 'n/a'}"})
    for key, kind, msg in (("unlabeledInputs", "unlabeled-input", "input without accessible label"),
                           ("unnamedControls", "unnamed-control", "button/link without accessible name"),
                           ("imagesNoAlt", "image-no-alt", "image without alt attribute"),
                           ("hiddenRendered", "hidden-rendered", "element has `hidden` but is displayed")):
        for d in dom[key]:
            out.append({"kind": kind, "level": "error", "detail": f"{msg}: {d}"})
    for f in focus:
        if not f["changed"]:
            out.append({"kind": "focus-invisible", "level": "warning",
                        "detail": f"no visible focus style change on {f['desc']}"})
    return out


def summarize(report: dict) -> str:
    lines, errors, warnings = [], 0, 0
    for run in report["runs"]:
        for snap in run["snapshots"]:
            for w, res in snap["widths"].items():
                for i in res["issues"]:
                    errors += i["level"] == "error"
                    warnings += i["level"] == "warning"
                    lines.append(f"  [{i['level']}] {run['name']}/{snap['name']}@{w}: {i['kind']}: {i['detail']}")
            for i in snap["page_issues"]:
                errors += i["level"] == "error"
                lines.append(f"  [{i['level']}] {run['name']}/{snap['name']}: {i['kind']}: {i['detail']}")
        for i in run["step_issues"]:
            errors += 1
            lines.append(f"  [error] {run['name']}: {i['kind']}: {i['detail']}")
    head = f"uiaudit: {errors} error(s), {warnings} warning(s)"
    return "\n".join([head, *lines]) if lines else head + "\nno issues found"


def audit(base_url: str, runs: list[dict], out_dir: str, timeout_ms: int) -> dict:
    from playwright.sync_api import sync_playwright  # lazy: only uiaudit needs it
    report = {"base_url": base_url, "widths": list(WIDTHS), "runs": []}
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for run in runs:
                report["runs"].append(_run(browser, base_url, run, out_dir, timeout_ms))
        finally:
            browser.close()
    return report


def _run(browser, base_url, run, out_dir, timeout_ms) -> dict:
    ctx = browser.new_context(viewport={"width": WIDTHS[-1], "height": 900})
    ctx.set_default_timeout(timeout_ms)
    page = ctx.new_page()
    events: list[dict] = []
    page.on("console", lambda m: events.append({"kind": "console-error", "level": "error",
            "detail": m.text[:300]}) if m.type == "error" else None)
    page.on("pageerror", lambda e: events.append({"kind": "console-error", "level": "error",
            "detail": f"uncaught: {str(e)[:300]}"}))
    page.on("requestfailed", lambda r: events.append({"kind": "failed-request", "level": "error",
            "detail": f"{r.method} {sanitize_url(r.url)}: {r.failure}"}) if "ERR_ABORTED" not in str(r.failure) else None)
    page.on("response", lambda r: events.append({"kind": "failed-request", "level": "error",
            "detail": f"{r.request.method} {sanitize_url(r.url)} -> {r.status}"}) if r.status >= 400 else None)
    result = {"name": run["name"], "snapshots": [], "step_issues": []}
    try:
        for n, st in enumerate(run["steps"]):
            act = st["action"]
            try:
                if act == "navigate":
                    page.goto(base_url.rstrip("/") + "/" + st["path"].lstrip("/"), wait_until="load")
                elif act == "fill":
                    page.fill(st["selector"], resolve_value(st["value"]))
                elif act == "click":
                    page.click(st["selector"])
                elif act == "wait":
                    if "selector" in st:
                        page.wait_for_selector(st["selector"])
                    else:
                        page.get_by_text(st["text"]).first.wait_for()
                elif act == "snapshot":
                    page.wait_for_load_state("load")
                    result["snapshots"].append(_snapshot(page, run["name"], st["name"], out_dir, events))
            except Exception as exc:  # noqa: BLE001 - report any playwright failure, keep going to summary
                msg = str(exc).splitlines()[0][:200]
                if act == "fill":  # never echo the value
                    msg = msg.replace(str(st.get("value", "\0")), "***")
                result["step_issues"].append({"kind": "step-failed", "level": "error",
                                              "detail": f"step {n} ({act}): {msg}"})
                break
    finally:
        ctx.close()
    return result


def _snapshot(page, run_name, name, out_dir, events) -> dict:
    snap = {"name": name, "url": sanitize_url(page.url), "widths": {}, "page_issues": []}
    seen = set()
    for e in events:  # de-duplicate repeated identical events
        key = (e["kind"], e["detail"])
        if key not in seen:
            seen.add(key)
            snap["page_issues"].append(e)
    events.clear()
    for w in WIDTHS:
        page.set_viewport_size({"width": w, "height": 900})
        page.wait_for_timeout(150)
        png = f"{run_name}-{re.sub(r'[^A-Za-z0-9_.-]+', '-', name)}-{w}.png"
        page.screenshot(path=os.path.join(out_dir, png), full_page=True)
        dom = page.evaluate(DOM_CHECKS_JS)
        focus = []
        page.evaluate(FOCUS_PREP_JS)
        for _ in range(15):
            page.keyboard.press("Tab")
            r = page.evaluate(FOCUS_CHECK_JS)
            if r and r["desc"] not in {f["desc"] for f in focus}:
                focus.append(r)
        page.evaluate("document.activeElement && document.activeElement.blur()")
        snap["widths"][str(w)] = {"screenshot": png, "overflow": dom["overflow"],
                                  "focus_checked": len(focus), "issues": issues_from_checks(dom, focus)}
    return snap


def has_errors(report: dict) -> bool:
    return not summarize(report).startswith("uiaudit: 0 error(s)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=15000, help="per-step timeout in ms")
    a = ap.parse_args(argv)
    try:
        runs = load_script(a.script)
    except (OSError, ValueError) as exc:
        print(f"uiaudit: bad script: {exc}", file=sys.stderr)
        return 2
    try:
        import playwright  # noqa: F401
    except ImportError:
        print("uiaudit: python package `playwright` is not installed (pip install playwright; "
              "playwright install chromium)", file=sys.stderr)
        return 3
    os.makedirs(a.out, exist_ok=True)
    try:
        report = audit(a.base_url, runs, a.out, a.timeout)
    except ValueError as exc:
        print(f"uiaudit: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:  # noqa: BLE001
        print(f"uiaudit: browser error: {str(exc).splitlines()[0]}", file=sys.stderr)
        return 3
    text = summarize(report)
    with open(os.path.join(a.out, "report.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2)
    with open(os.path.join(a.out, "summary.txt"), "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
    print(text)
    return 1 if has_errors(report) else 0


if __name__ == "__main__":
    sys.exit(main())

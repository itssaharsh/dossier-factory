#!/usr/bin/env python3
"""Render timeline.html: one lane per seat across time, from the same inputs as metrics.py.

  timeline.py --room room.json [--repo DIR] [--costs DIR] [--rev HEAD]
              [--title "Run title"] [--out timeline.html] [--screenshot shot.png]

The page is a single self-contained static file (inline CSS, no JavaScript, no network),
light theme, responsive from 375px to 1280px+. Dots are text messages coloured by kind
(handoff, verdict ACCEPT, verdict REJECT, other), squares are commits, vertical lines are
stage boundaries (first mention of `stage-N`). The header shows delivery time, human
messages, spend, commits per seat and rejections that changed work. Commits outside the
room's time window are left out (counted in a footnote).

--screenshot needs the `playwright` package; without it the screenshot is skipped with a
notice. With --screenshot shot.png it writes shot-1280.png and shot-375.png.
Exit codes: 0 ok, 2 unreadable input. Standard library only (Playwright optional).
"""
from __future__ import annotations

import argparse
import html
import os
import sys
from datetime import datetime, timezone

import metrics

KINDS = [("handoff", "Handoff", "#2563eb"), ("verdict-accept", "Verdict ACCEPT", "#16a34a"),
         ("verdict-reject", "Verdict REJECT", "#dc2626"), ("other", "Other message", "#9ca3af")]
COLOR = {k: c for k, _, c in KINDS} | {"human": "#d97706"}

CSS = """
:root{--bg:#fafaf9;--card:#fff;--ink:#1c1917;--mute:#78716c;--line:#e7e5e4;--accent:#2563eb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 ui-sans-serif,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
-webkit-font-smoothing:antialiased}
main{max-width:1240px;margin:0 auto;padding:32px 16px 40px}
h1{font-size:28px;line-height:1.15;margin:0 0 4px;letter-spacing:-.02em}
.sub{color:var(--mute);margin:0 0 24px;font-size:14px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:12px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.stat b{display:block;font-size:30px;line-height:1.1;letter-spacing:-.02em;font-variant-numeric:tabular-nums}
.stat span{color:var(--mute);font-size:13px}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 24px}
.chip{background:var(--card);border:1px solid var(--line);border-radius:999px;padding:4px 12px;font-size:13px}
.chip i{font-style:normal;color:var(--mute)}
.legend{display:flex;flex-wrap:wrap;gap:6px 18px;font-size:13px;color:var(--mute);margin-bottom:12px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.dot{width:12px;height:12px;border-radius:50%;border:2px solid #fff;box-shadow:0 0 0 1px rgba(0,0,0,.12)}
.sq{width:10px;height:10px;background:var(--ink);transform:rotate(45deg)}
.vl{width:2px;height:14px;background:#a8a29e}
.chart{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.lane{display:grid;grid-template-columns:150px 1fr;align-items:center;border-top:1px solid var(--line);min-height:52px}
.lane:first-child{border-top:0}
.name{padding:8px 12px 8px 16px;font-weight:600;font-size:14px;overflow-wrap:anywhere}
.name small{display:block;font-weight:400;color:var(--mute);font-size:12px}
.track{position:relative;height:60px;margin:0 16px}
.track:before{content:"";position:absolute;left:0;right:0;top:50%;height:1px;background:var(--line)}
.m{position:absolute;top:50%;width:12px;height:12px;margin:-6px 0 0 -6px;border-radius:50%;border:2px solid #fff;
box-shadow:0 0 0 1px rgba(0,0,0,.12)}
.c{position:absolute;top:calc(50% + 11px);width:9px;height:9px;margin-left:-4.5px;background:var(--ink);transform:rotate(45deg)}
.st{position:absolute;top:0;bottom:0;width:0;border-left:2px dashed #a8a29e;opacity:.75}
.axis .track{height:36px}
.axis .tick{position:absolute;top:8px;font-size:12px;color:var(--mute);transform:translateX(-50%);white-space:nowrap;
font-variant-numeric:tabular-nums}
.axis .stl{position:absolute;top:8px;font-size:11px;font-weight:600;color:#44403c;white-space:nowrap}
.axis .name{color:var(--mute);font-weight:400}
.foot{color:var(--mute);font-size:12px;margin-top:14px}
@media(max-width:700px){
 main{padding:20px 16px 32px}h1{font-size:22px}.stat b{font-size:24px}
 .lane{grid-template-columns:1fr}.name{padding:10px 16px 0}.name small{display:inline;margin-left:8px}
 .track{height:40px}.axis .name{display:none}
}
"""


def _pct(t: datetime, t0: datetime, span: float) -> float:
    return 100.0 * (t - t0).total_seconds() / span


def build(m: dict, title: str) -> str:
    esc = html.escape
    P = metrics.parse_time
    ev = [(e["seat"], P(e["t"]), e["kind"]) for e in m["events"]]
    humans = [P(t) for t in m["human"]["timestamps"]]
    cms = [(c["seat"], P(c["t"]), c["sha"], c["lines"]) for c in m["commit_events"]]
    stamps = [t for _, t, _ in ev] + humans
    if not stamps:
        stamps = [datetime.now(timezone.utc)]
    t0, t1 = min(stamps), max(stamps)
    span = max((t1 - t0).total_seconds(), 1.0)
    pad = span * 0.03
    from datetime import timedelta
    w0, w1 = t0 - timedelta(seconds=pad), t1 + timedelta(seconds=pad)
    wspan = (w1 - w0).total_seconds()
    outside = sum(not (w0 <= t <= w1) for _, t, _, _ in cms)
    cms = [c for c in cms if w0 <= c[1] <= w1]
    multi_day = w0.date() != w1.date()

    def clock(t):
        return t.strftime("%m-%d %H:%M" if multi_day else "%H:%M:%S")

    # header
    d = m["delivery"]["seconds"]
    cost = m["cost"]["total"]["cost_usd"] if m["cost"] else None
    rj = m["rejections"]
    stats = [(metrics.fmt_dur(d), "delivery time"), (str(m["human"]["count"]), "human messages"),
             (f"${cost:.2f}" if cost is not None else "n/a", "model spend"),
             (str(m["commits"]["total"]) if m["commits"] else "n/a", "commits"),
             (f"{rj['changed_work']} of {rj['count']}" if rj["changed_work"] is not None else f"{rj['count']}",
              "rejections that changed work" if rj["changed_work"] is not None else "rejections")]
    h = [f"<h1>{esc(title)}</h1>",
         f"<p class='sub'>{len(m['seats'])} seats &middot; {m['messages']['agent_text_total']} messages &middot; "
         f"{clock(t0)} to {clock(t1)} UTC</p>",
         "<div class='stats'>" + "".join(f"<div class='stat'><b>{esc(v)}</b><span>{esc(k)}</span></div>"
                                         for v, k in stats) + "</div>"]
    if m["commits"]:
        chips = "".join(f"<span class='chip'>{esc(s)} <i>{p['commits']} commit{'s' if p['commits'] != 1 else ''} &middot; {p['lines_changed']} lines</i></span>"
                        for s, p in m["commits"]["per_author"].items() if p["commits"])
        h.append(f"<div class='chips'>{chips}</div>")
    leg = "".join(f"<span><i class='dot' style='background:{c}'></i>{esc(n)}</span>" for _, n, c in KINDS)
    if humans:
        leg += f"<span><i class='dot' style='background:{COLOR['human']}'></i>Human message</span>"
    leg += "<span><i class='sq'></i>Commit</span><span><i class='vl'></i>Stage start</span>"
    h.append(f"<div class='legend'>{leg}</div>")

    # stage markers
    stage_marks = [(k, P(v["first"])) for k, v in m["stages"].items() if w0 <= P(v["first"]) <= w1]
    stage_lines = "".join(f"<i class='st' style='left:{_pct(t, w0, wspan):.2f}%'></i>" for _, t in stage_marks)

    # axis: ticks at round clock times inside the window
    steps = [60, 120, 300, 600, 900, 1800, 3600, 7200, 14400, 21600, 43200, 86400, 172800]
    step = next((s for s in steps if wspan / s <= 4.5), steps[-1])
    first = (int(w0.timestamp()) // step + 1) * step
    tick_times = [datetime.fromtimestamp(x, timezone.utc) for x in range(first, int(w1.timestamp()), step)]
    ticks = "".join(f"<span class='tick' style='left:{_pct(x, w0, wspan):.2f}%'>"
                    f"{x.strftime('%m-%d %H:%M' if multi_day else '%H:%M')}</span>" for x in tick_times)
    stl = "".join(f"<span class='stl' style='left:{_pct(t, w0, wspan):.2f}%'>&nbsp;stage {esc(k)}</span>"
                  for k, t in stage_marks)
    axis = (f"<div class='lane axis'><div class='name'>UTC</div><div class='track'>{ticks}</div></div>")
    if stl:
        axis += f"<div class='lane axis'><div class='name'>stages</div><div class='track' style='height:28px'>{stl}</div></div>"

    def lane(name, sub, dots, commits):
        inner = stage_lines
        inner += "".join(f"<i class='c' style='left:{_pct(t, w0, wspan):.2f}%' title='commit {esc(sha)} &middot; {lines} lines &middot; {clock(t)}'></i>"
                         for _, t, sha, lines in commits)
        inner += "".join(f"<i class='m' style='left:{_pct(t, w0, wspan):.2f}%;background:{COLOR[k]}' "
                         f"title='{esc(k.replace('-', ' '))} &middot; {clock(t)}'></i>" for t, k in dots)
        return (f"<div class='lane'><div class='name'>{esc(name)}<small>{esc(sub)}</small></div>"
                f"<div class='track'>{inner}</div></div>")

    lanes = [axis]
    if humans:
        lanes.append(lane("human", f"{len(humans)} messages", [(t, "human") for t in humans], []))
    for s in m["seats"]:
        c = [x for x in cms if x[0] == s]
        sub = f"{m['messages']['per_seat'][s]['text']} msgs" + (f", {len(c)} commit{'s' if len(c) != 1 else ''}" if c else "")
        lanes.append(lane(s, sub, [(t, k) for n, t, k in ev if n == s], c))
    h.append("<div class='chart'>" + "".join(lanes) + "</div>")
    foot = "Dots are text messages; squares are commits; dashed lines mark the first mention of each stage."
    if outside:
        foot += f" {outside} commit(s) fall outside the room's time window and are not drawn."
    h.append(f"<p class='foot'>{esc(foot)}</p>")
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{esc(title)}</title><style>{CSS}</style></head><body><main>" + "".join(h) + "</main></body></html>\n")


def screenshot(html_path: str, png_base: str) -> list[str]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("timeline: playwright not installed, screenshot skipped", file=sys.stderr)
        return []
    root, ext = os.path.splitext(png_base)
    paths = []
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        try:
            for w, h in ((1280, 800), (375, 800)):
                pg = b.new_page(viewport={"width": w, "height": h})
                pg.goto("file://" + os.path.abspath(html_path))
                p = f"{root}-{w}{ext or '.png'}"
                pg.screenshot(path=p, full_page=True)
                paths.append(p)
                pg.close()
        finally:
            b.close()
    return paths


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--room", required=True)
    ap.add_argument("--repo")
    ap.add_argument("--costs")
    ap.add_argument("--rev", default="HEAD")
    ap.add_argument("--title", default="Software factory run")
    ap.add_argument("--out", default="timeline.html")
    ap.add_argument("--screenshot")
    a = ap.parse_args(argv)
    try:
        m = metrics.collect(a.room, a.repo, a.costs, a.rev)
    except (OSError, ValueError) as exc:
        print(f"timeline: cannot read room: {exc}", file=sys.stderr)
        return 2
    with open(a.out, "w", encoding="utf-8") as fh:
        fh.write(build(m, a.title))
    print(f"wrote {a.out}")
    if a.screenshot:
        try:
            for p in screenshot(a.out, a.screenshot):
                print(f"wrote {p}")
        except Exception as exc:  # noqa: BLE001
            print(f"timeline: screenshot failed: {str(exc).splitlines()[0]}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Stage-2 API probes: rate limits, Accept negotiation, retrieved_at, determinism."""
from __future__ import annotations

from checks import check_expected, check_shape
from expected2 import parse_ts
from lib import T0, probe, q
from probes_research import build_and_check


@probe("P2_429_THROTTLE", ["R2.5", "R2.14", "R2.15"])
def p_throttle(ctx):
    tok = ctx.reset()
    ctx.mock.fault("nimble", ["search", "extract", "research"], "throttle")
    ctx.mock.fault("tavily", ["search", "extract"], "throttle")
    doc, window = build_and_check(ctx, tok, "probe-zeta.test", tag="zeta.throttle")
    n429 = len([e for e in window if e.get("status") == 429])
    ctx.check("saw_429s", n429 > 0, "no 429 in the build's calls (throttle not exercised)")
    ctx.check("429_cost_0", all(e.get("cost", 0) == 0 for e in window if e.get("status") == 429))


@probe("P2_429_WEATHER", ["R2.14", "R2.15"])
def p_weather(ctx):
    tok = ctx.reset()
    ctx.mock._post("/_mock/weather", {"on": True})
    for d in ("probe-theta.test", "windrush-bakery.test"):
        build_and_check(ctx, tok, d, tag=d.split(".")[0] + ".weather")
    ctx.mock._post("/_mock/weather", {"on": False})


@probe("P2_ACCEPT", ["R2.36"])
def p_accept(ctx):
    tok = ctx.reset()
    ctx.create(tok, "probe-gamma.test")
    ctx.wait(tok, "probe-gamma.test")
    path = "/dossiers/probe-gamma.test"
    for name, hdr in [("none", None), ("json", "application/json"), ("any", "*/*")]:
        r = ctx.svc.get(path, token=tok, headers={"Accept": hdr} if hdr else {"Accept": ""})
        ctx.check(f"json_for_{name}", r.status == 200 and isinstance(r.json, dict)
                  and r.json.get("domain") == "probe-gamma.test", repr(r)[:200])
    for name, hdr in [("html", "text/html"),
                      ("browser", "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8")]:
        r = ctx.svc.get(path, headers={"Accept": hdr}, token=tok)
        ct = (r.header("Content-Type") or "").lower()
        ctx.check(f"html_for_{name}", r.status == 200 and ct.startswith("text/html"), f"{r.status} {ct}")
        r = ctx.svc.get(path, headers={"Accept": hdr})
        ctx.check(f"html_signed_out_{name}", r.status in (200, 302, 303) and r.status < 500
                  and not (r.json and "fields" in r.json), f"{r.status} {r.text[:120]}")
    for route in ("/", "/contested", "/login", "/signup", "/dossiers/probe-gamma.test/evidence"):
        r = ctx.svc.get(route, headers={"Accept": "text/html"})
        ctx.check(f"route {route}", r.status in (200, 302, 303) and
                  ((r.header("Content-Type") or "").lower().startswith("text/html") or r.status in (302, 303)),
                  f"{r.status} {r.header('Content-Type')}")
    r = ctx.svc.get("/dossiers", token=tok, headers={"Accept": "application/json"})
    ctx.check("list_json", r.status == 200 and "dossiers" in (r.json or {}))


@probe("P2_RETRIEVED_AT", ["R2.22", "R2.24"])
def p_retrieved(ctx):
    tok = ctx.reset()
    d = "probe-theta.test"
    ctx.create(tok, d)
    a, _ = ctx.wait(tok, d)
    ts_all = {c["retrieved_at"] for f in a["fields"].values() for c in f["candidates"]}
    ctx.check("first_build_t0", ts_all and all(parse_ts(t) == parse_ts(T0) for t in ts_all), repr(ts_all))
    t1 = "2026-03-05T08:00:00-05:00"
    ctx.check("clock", ctx.clock(t1).status == 204)
    ctx.refresh(tok, d)
    b, _ = ctx.wait(tok, d)
    ts_all = {c["retrieved_at"] for f in b["fields"].values() for c in f["candidates"]}
    ctx.check("refresh_build_t1", ts_all and all(parse_ts(t) == parse_ts(t1) for t in ts_all), repr(ts_all))
    check_shape(ctx, b, "theta.t1")
    check_expected(ctx, b, d, 0, "theta.t1")
    ctx.check("P2_DETERMINISM.same_values", {f: a["fields"][f]["value"] for f in a["fields"]} ==
              {f: b["fields"][f]["value"] for f in b["fields"]}, "selected values changed on an unchanged web")


@probe("P2_FAILED_KEEPS_CANDIDATES", ["R2.24"])
def p_failed_keeps(ctx):
    tok = ctx.reset()
    d = "probe-alpha.test"
    ctx.create(tok, d)
    good, _ = ctx.wait(tok, d)
    ctx.mock.all_faults("error")
    ctx.refresh(tok, d)
    bad, _ = ctx.wait(tok, d, timeout=60)
    ctx.check("failed", bad["state"] == "failed", bad["state"])
    ctx.check("candidates_kept", bad["fields"] == good["fields"], "failed build changed fields/candidates")


@probe("P2_LIST_SELECTED", ["R2.34"])
def p_list_selected(ctx):
    tok = ctx.reset()
    d = "probe-theta.test"
    ctx.create(tok, d)
    doc, _ = ctx.wait(tok, d)
    lst = ctx.svc.get(f"/dossiers?q={q('theta')}", token=tok).json["dossiers"]
    ctx.check("legal_name_selected", len(lst) == 1 and lst[0]["legal_name"] == doc["fields"]["legal_name"]["value"]
              and set(lst[0]) == {"dossier_id", "domain", "state", "legal_name", "researched_at", "spent_units"},
              repr(lst)[:300])

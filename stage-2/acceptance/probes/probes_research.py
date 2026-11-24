"""Probes of builds: evidence, citations, budget, cost, failures, timing, refresh."""
from __future__ import annotations

import threading
import time

from checks import check_build_log, check_citations, check_expected, check_shape
from expected import load_corpus  # noqa: F401
from lib import T0, probe, ts

PROBE_COMPANIES = ["probe-alpha.test", "probe-beta.test", "probe-gamma.test", "probe-delta.test",
                   "probe-epsilon.test", "probe-zeta.test", "probe-eta.test"]
SAMPLE = ["ashgrove-solar.test", "brightwater-labs.test", "corvid-security.test",
          "ferncliff-foods.test", "halvorsen-robotics.test", "larkspur-health.test",
          "mosaic-freight.test", "ostrava-mobility.test", "pemberton-analytics.test",
          "quillmate.test", "tidemark-energy.test", "windrush-bakery.test"]


def build_and_check(ctx, tok, domain, epoch=0, tag=None, refresh=False, expect_calls=True):
    tag = tag or domain.split(".")[0]
    before = ctx.mock.log()
    seq0 = before[-1]["seq"] if before else 0
    spent0 = 0
    if refresh:
        g = ctx.get(tok, domain)
        spent0 = g.json["spent_units"]
        r = ctx.refresh(tok, domain)
    else:
        r = ctx.create(tok, domain)
    ctx.check(f"{tag}.accepted", r.status == 202 and r.json.get("state") == "building"
              and r.json.get("domain") == domain, repr(r))
    doc, secs = ctx.wait(tok, domain)
    window = [e for e in ctx.mock.log() if e["seq"] > seq0]
    check_shape(ctx, doc, tag)
    ctx.check(f"{tag}.ready", doc["state"] == "ready", f"state {doc['state']}")
    if doc["state"] == "ready":
        check_expected(ctx, doc, domain, epoch, tag)
        check_citations(ctx, doc, domain, ctx.mock.log(), tag)
    cost = check_build_log(ctx, doc, domain, window, tag, expect_calls)
    ctx.check(f"{tag}.P_SPENT", doc["spent_units"] == spent0 + cost,
              f"spent_units {doc['spent_units']} != {spent0} + log cost {cost}")
    return doc, window


@probe("P_TRAPS", ["R1.1-R1.5", "R1.41-R1.57", "R1.130-R1.146", "R1.113-R1.116"])
def p_traps(ctx):
    """Custom trap corpus: Appendix A edges, header trap, research claims, RUL-5, markdown."""
    tok = ctx.reset()
    for d in PROBE_COMPANIES:
        build_and_check(ctx, tok, d)


@probe("P_KNOWN_EXACT", ["R1.50", "R1.1-R1.4", "R1.45", "R1.104", "R1.113-R1.116"])
def p_sample(ctx):
    """Every sample company, epoch 0, one at a time."""
    tok = ctx.reset()
    for d in SAMPLE:
        build_and_check(ctx, tok, d)


@probe("P_REFRESH", ["R1.106", "R1.103", "R1.104", "R1.111", "R1.29"])
def p_refresh(ctx):
    tok = ctx.reset()
    d1, _ = build_and_check(ctx, tok, "probe-alpha.test", tag="alpha.e0")
    ctx.check("researched_at_t0", d1["researched_at"] and ts(d1["researched_at"]) == ts(T0), repr(d1["researched_at"]))
    ctx.mock.epoch(1)
    t1 = "2026-03-02T10:00:00+02:00"
    ctx.check("clock_204", ctx.clock(t1).status == 204)
    d2, w2 = build_and_check(ctx, tok, "probe-alpha.test", epoch=1, tag="alpha.e1", refresh=True)
    ctx.check("calls_made", len(w2) > 0, "refresh made no provider call")
    ctx.check("ceo_changed", d2["fields"]["ceo"]["value"] == "Rhea Stone", repr(d2["fields"]["ceo"]))
    ctx.check("researched_at_t1", d2["researched_at"] and ts(d2["researched_at"]) == ts(t1), repr(d2["researched_at"]))
    ctx.check("same_id", d1["dossier_id"] == d2["dossier_id"])
    # unchanged web: refresh still researches and spends
    d3, w3 = build_and_check(ctx, tok, "probe-alpha.test", epoch=1, tag="alpha.e1b", refresh=True)
    ctx.check("unchanged_refresh_spends", d3["spent_units"] > d2["spent_units"] and len(w3) > 0,
              f"{d2['spent_units']} -> {d3['spent_units']}")


@probe("P_GET_DURING_REFRESH", ["R1.91", "R1.101", "R1.102", "R1.107"])
def p_during(ctx):
    tok = ctx.reset()
    d = "probe-zeta.test"
    ctx.create(tok, d)
    old, _ = ctx.wait(tok, d)
    ctx.mock.all_faults("delay", seconds=3)
    seq0 = ctx.mock.log()[-1]["seq"]
    r1 = ctx.refresh(tok, d)
    ctx.check("refresh_202", r1.status == 202 and r1.json == {"dossier_id": old["dossier_id"], "domain": d,
                                                              "state": "building"}, repr(r1))
    g = ctx.get(tok, d).json
    ctx.check("state_building", g["state"] == "building", g["state"])
    ctx.check("fields_kept", g["fields"] == old["fields"], "fields changed while building")
    ctx.check("researched_at_kept", g["researched_at"] == old["researched_at"])
    r2 = ctx.refresh(tok, d)
    ctx.check("P_ONE_BUILD.second_refresh_202_same", r2.status == 202 and r2.json == r1.json, repr(r2))
    r3 = ctx.create(tok, d)
    ctx.check("create_existing_200_building", r3.status == 200 and r3.json == {
        "dossier_id": old["dossier_id"], "domain": d, "state": "building"}, repr(r3))
    ctx.mock.all_faults("none")
    new, _ = ctx.wait(tok, d)
    time.sleep(1.0)
    w = [e for e in ctx.mock.log() if e["seq"] > seq0]
    dom = [e for e in w if e.get("method") == "search" and e.get("status") == 200 and e.get("query") == d]
    ctx.check("P_ONE_BUILD.one_domain_search", len(dom) == 1, f"{len(dom)} domain searches => {len(dom)} builds")
    ctx.check("P_ONE_BUILD.budget_one_build", sum(e["cost"] for e in w) <= 80, f"{sum(e['cost'] for e in w)}")
    ctx.check("ready_after", new["state"] == "ready")


@probe("P_FAILED", ["R1.92", "R1.67", "R1.113"])
def p_failed(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("error")
    r = ctx.create(tok, "probe-gamma.test")
    ctx.check("create_202", r.status == 202, repr(r))
    doc, _ = ctx.wait(tok, "probe-gamma.test", timeout=60)
    check_shape(ctx, doc, "new")
    ctx.check("state_failed", doc["state"] == "failed", doc["state"])
    ctx.check("all_unknown", all(doc["fields"][f]["value"] is None for f in doc["fields"]))
    ctx.check("researched_at_null", doc["researched_at"] is None, repr(doc["researched_at"]))
    ctx.check("refused_cost_0", doc["spent_units"] == 0, f"spent {doc['spent_units']} on refused calls")
    ctx.mock.all_faults("none")
    ctx.refresh(tok, "probe-gamma.test")
    good, _ = ctx.wait(tok, "probe-gamma.test")
    ctx.check("ready_after_recovery", good["state"] == "ready", good["state"])
    ctx.mock.all_faults("error")
    ctx.refresh(tok, "probe-gamma.test")
    bad, _ = ctx.wait(tok, "probe-gamma.test", timeout=60)
    ctx.check("refresh_failed", bad["state"] == "failed", bad["state"])
    ctx.check("fields_kept", bad["fields"] == good["fields"], "failed build changed fields")
    ctx.check("researched_at_kept", bad["researched_at"] == good["researched_at"])
    ctx.check("spent_kept", bad["spent_units"] == good["spent_units"], f"{good['spent_units']} -> {bad['spent_units']}")


@probe("P_TAVILY_DOWN", ["R1.9"])
def p_tavily_down(ctx):
    tok = ctx.reset()
    ctx.mock.fault("tavily", ["search", "extract"], "error")
    for d in ("probe-alpha.test", "probe-delta.test"):
        build_and_check(ctx, tok, d, tag=d.split(".")[0] + ".tavily_down")


@probe("P_BUILD_10S", ["R1.94"])
def p_10s(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("delay", seconds=0.9)
    t = time.monotonic()
    ctx.create(tok, "probe-alpha.test")
    while True:
        g = ctx.get(tok, "probe-alpha.test").json
        if g["state"] != "building":
            break
        if time.monotonic() - t > 30:
            break
        time.sleep(0.1)
    el = time.monotonic() - t
    ctx.check("within_10s", el <= 10.5 and g["state"] == "ready", f"ended {g['state']} after {el:.1f}s")


@probe("P_RETRY_5XX", ["R1.147"])
def p_retry(ctx):
    tok = ctx.reset()
    ctx.mock.fault("nimble", ["search", "extract", "research"], "error")
    ctx.mock.fault("tavily", ["search", "extract"], "error")
    ctx.create(tok, "probe-zeta.test")
    time.sleep(0.4)
    ctx.mock.all_faults("none")
    doc, _ = ctx.wait(tok, "probe-zeta.test", timeout=60)
    ctx.check("ready_after_transient_5xx", doc["state"] == "ready", doc["state"])
    if doc["state"] == "ready":
        check_expected(ctx, doc, "probe-zeta.test", 0, "zeta.retry")
        check_citations(ctx, doc, "probe-zeta.test", ctx.mock.log(), "zeta.retry")


@probe("P_OWN_FIRST", ["R1.142"], advisory=True)
def p_own_first(ctx):
    tok = ctx.reset()
    from oracle import ws
    from expected import served_text
    for d in ("brightwater-labs.test", "tidemark-energy.test"):
        ctx.create(tok, d)
        ctx.wait(tok, d)
        served = {}
        for e in ctx.mock.log():
            for s in e.get("served") or []:
                served.setdefault(s.get("url"), []).append(ws(s.get("text") or ""))
        comp = ctx.corpus[d]
        own = [p for p in comp["pages"] if 0 in p["epochs"] and p.get("searchable", True)
               and p["url"].split("/")[2].endswith(d)]
        missing = [p["url"] for p in own if not any(ws(served_text(p)) in t for t in served.get(p["url"], []))]
        ctx.check(f"{d}.own_site_gathered", not missing, f"own-site pages not gathered in full: {missing}")


@probe("P_RESEARCHED_AT", ["R1.103", "R1.29"])
def p_researched_at(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("delay", seconds=2)
    ctx.create(tok, "probe-alpha.test")
    t1 = "2026-03-01T12:00:00+00:00"
    ctx.check("clock_204", ctx.clock(t1).status == 204)
    ctx.mock.all_faults("none")
    doc, _ = ctx.wait(tok, "probe-alpha.test")
    ctx.check("request_time", doc["researched_at"] and ts(doc["researched_at"]) == ts(T0),
              f"researched_at {doc['researched_at']} != build request time {T0}")


@probe("P_RESET_MIDBUILD", ["R1.21"])
def p_reset_midbuild(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("delay", seconds=3)
    ctx.create(tok, "probe-alpha.test")
    time.sleep(0.3)
    tok = ctx.reset()       # mock reset clears the delay; the old build is still waiting on it
    time.sleep(4.5)
    r = ctx.get(tok, "probe-alpha.test")
    ctx.expect("gone_after_reset", r, 404, "not_found")
    lst = ctx.svc.get("/dossiers", token=tok).json
    ctx.check("list_empty", lst == {"dossiers": [], "has_more": False}, repr(lst))
    r = ctx.create(tok, "probe-alpha.test")
    ctx.check("recreate_202", r.status == 202, repr(r))
    doc, _ = ctx.wait(tok, "probe-alpha.test")
    ctx.check("recreated_ready", doc["state"] == "ready")


@probe("P_CONC_BUILDS", ["R1.129", "R1.4"])
def p_conc_builds(ctx):
    """Several builds at once: every dossier still meets its expectations."""
    tok = ctx.reset()
    doms = ["probe-alpha.test", "probe-zeta.test", "probe-gamma.test", "corvid-security.test",
            "windrush-bakery.test"]
    rs = {}
    th = [threading.Thread(target=lambda d=d: rs.__setitem__(d, ctx.create(tok, d))) for d in doms]
    [t.start() for t in th]
    [t.join() for t in th]
    for d in doms:
        ctx.check(f"{d}.202", rs[d].status == 202, repr(rs[d]))
    log_all = None
    for d in doms:
        doc, _ = ctx.wait(tok, d, timeout=60)
        check_shape(ctx, doc, d)
        ctx.check(f"{d}.ready", doc["state"] == "ready")
        log_all = ctx.mock.log()
        if doc["state"] == "ready":
            check_expected(ctx, doc, d, 0, d)
            check_citations(ctx, doc, d, log_all, d)
        ctx.check(f"{d}.P_BUDGET", doc["spent_units"] <= 80, f"spent {doc['spent_units']}")
    total = sum(e["cost"] for e in log_all)
    spent = sum(ctx.get(tok, d).json["spent_units"] for d in doms)
    ctx.check("P_SPENT.sum", spent == total, f"sum spent_units {spent} != log total {total}")

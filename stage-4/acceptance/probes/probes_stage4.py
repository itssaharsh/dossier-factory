"""Stage-4 probes: lineage/origins/corroboration, investors, batches, provider failure,
restart with running builds and batches, upgrades from frozen stage-1/2/3."""
from __future__ import annotations

import threading
import time
from datetime import date

from checks import check_expected, check_shape, served_by
from expected2 import parse_ts, url_host
from expected3 import FIELDS7, Versions, gathered_by_url, selected_state
from lib import FIXTURE, PASSWORD, Http, T0, new_key, probe, q
from oracle import supports
from probes_research import build_and_check
from probes_stage3 import TIMES, _wait_h, check_history_feed, feed_all, run_timeline

LAMBDA, MU, NU, XI = "probe-lambda.test", "probe-mu.test", "probe-nu.test", "probe-xi.test"


def _batch(ctx, tok, domains, budget, key=None):
    return ctx.svc.post("/batches", {"domains": domains, "budget_units": budget}, token=tok, key=key or new_key())


def _wait_batch(h, tok, bid, timeout=90):
    t = time.time()
    while time.time() - t < timeout:
        r = h.get(f"/batches/{bid}", token=tok)
        if r.status == 200 and r.json.get("state") == "done":
            return r.json
        time.sleep(0.25)
    raise AssertionError(f"batch {bid} not done after {timeout}s")


# ---------------------------------------------------------------- lineage, origins, corroboration
@probe("P4_ORIGINS", ["R4.2", "R4.6-R4.14", "R4.17-R4.24"])
def p4_origins(ctx):
    tok = ctx.reset()
    for d in (LAMBDA, MU):
        doc, window = build_and_check(ctx, tok, d, tag=d.split(".")[0])
    served = {s.get("url") for e in ctx.mock.log() if e.get("status") == 200 for s in e.get("served") or []}
    for u in ("https://h1-mu.test/x", "https://h2-mu.test/x", "https://h3-mu.test/x",
              "https://k1-mu.test/x", "https://k2-mu.test/x", "https://k3-mu.test/x"):
        ctx.check(f"R4.10.original_obtained {u}", u in served, "the build did not obtain a canonical original")
    lam = ctx.get(tok, LAMBDA).json
    look = [c for c in lam["fields"]["hq_city"]["candidates"] if c["url"].startswith("https://getprobe-lambda.test")]
    ctx.check("P4_LINEAGE.lookalike_kind_origin", len(look) == 1 and look[0].get("kind") == "aggregator"
              and look[0].get("origin") == LAMBDA, repr(look))
    ctx.check("P4_LINEAGE.own_wins", lam["fields"]["hq_city"]["value"] == "Oslo")
    hc = lam["fields"]["headcount_range"]
    ctx.check("P4_CORROBORATION.syndication_one_origin", hc.get("origins") == ["registry-lambda.test", "wire-lambda.test"]
              and hc.get("corroborated") is True, repr({k: hc.get(k) for k in ("origins", "corroborated")}))
    ctx.check("P4_CORROBORATION.lookalike_not_independent", lam["fields"]["hq_city"].get("origins") == [LAMBDA]
              and lam["fields"]["hq_city"].get("corroborated") is False)
    inv = lam["fields"].get("investors") or {}
    ctx.check("P4_INVESTORS.members", inv.get("value") == ["Granite Peak", "Northwind Ventures"], repr(inv.get("value")))


@probe("P4_CORR_SINCE", ["R4.15", "R4.17"])
def p4_corr_since(ctx):
    tok = ctx.reset()
    snaps = run_timeline(ctx, tok, NU, [0, 1, 2, 3], TIMES)
    for i, s in enumerate(snaps):
        check_shape(ctx, s, f"nu.e{i}")
        check_expected(ctx, s, NU, i, f"nu.e{i}")
    want = {  # (field) -> per build (corroborated, corroborated_since)
        "ceo": [(False, None), (True, TIMES[1]), (False, TIMES[1]), (True, TIMES[3])],
        "executives": [(False, None), (True, TIMES[1]), (False, TIMES[1]), (False, TIMES[1])],
    }
    for f, rows in want.items():
        for i, (corr, since) in enumerate(rows):
            fv = snaps[i]["fields"][f]
            ok = fv.get("corroborated") is corr and parse_ts(fv.get("corroborated_since")) == parse_ts(since)
            ctx.check(f"{f}.build{i}", ok, f"corroborated={fv.get('corroborated')} since={fv.get('corroborated_since')}, "
                                           f"want {corr} {since}")


@probe("P4_INVESTORS_HISTORY", ["R4.25", "R4.26", "R4.1"])
def p4_inv_history(ctx):
    tok = ctx.reset()
    snaps = run_timeline(ctx, tok, XI, [0, 1, 2], TIMES[:3])
    for i, s in enumerate(snaps):
        check_expected(ctx, s, XI, i, f"xi.e{i}")
    check_history_feed(ctx, ctx.svc, tok, XI, [0, 1, 2], TIMES[:3], snaps, "xi")
    for k in range(3):
        V = Versions()
        for ep in range(k + 1):
            V.add_build(gathered_by_url(ctx.corpus, XI, ep))
        for d in ("2022-06-01", "2023-06-01", "2024-06-01"):
            want = selected_state(V.at(date.fromisoformat(d)))["investors"]
            r = ctx.svc.get(f"/dossiers/{XI}/values?true_at={d}&as_of={q(TIMES[k])}", token=tok)
            got = ((r.json or {}).get("fields") or {}).get("investors") or {}
            ctx.check(f"P4_INVESTORS_VALUES.asof{k}.{d}", r.status == 200 and got.get("value") == want[0]
                      and (got.get("true_from") or None) == (want[1].isoformat() if want[1] else None),
                      f"{got.get('value')} {got.get('true_from')} != {want}")


# ---------------------------------------------------------------- batches
@probe("P4_BATCH", ["R4.28", "R4.31", "R4.32", "R4.35", "R4.5"])
def p4_batch(ctx):
    ada = ctx.reset()
    bob = ctx.login("bob@example.com")
    ctx.create(ada, "probe-zeta.test")
    z0, _ = ctx.wait(ada, "probe-zeta.test")
    time.sleep(0.5)
    seq0 = (ctx.mock.log() or [{"seq": 0}])[-1]["seq"]
    r = _batch(ctx, ada, ["Probe-Gamma.TEST", "probe-zeta.test", "www.probe-delta.test"], 500)
    ok = r.status == 202 and set(r.json) == {"batch_id", "state", "budget_units", "spent_units", "dossiers"} \
        and r.json["state"] == "running" and r.json["budget_units"] == 500 and 0 <= r.json["spent_units"] <= 500 \
        and [x["domain"] for x in r.json["dossiers"]] == ["probe-gamma.test", "probe-zeta.test", "probe-delta.test"] \
        and r.json["dossiers"][1]["state"] == "ready" and r.json["dossiers"][0]["state"] == "building" \
        and isinstance(r.json["batch_id"], str) and len(r.json["batch_id"]) <= 64
    ctx.check("202_shape", ok, repr(r)[:400])
    if r.status != 202:
        return
    bid = r.json["batch_id"]
    ctx.expect("other_user_404", ctx.svc.get(f"/batches/{bid}", token=bob), 404, "not_found")
    ctx.expect("unknown_404", ctx.svc.get("/batches/no-such-batch", token=ada), 404, "not_found")
    ctx.expect("unauth_401", ctx.svc.get(f"/batches/{bid}"), 401, "unauthenticated")
    b = _wait_batch(ctx.svc, ada, bid)
    time.sleep(0.5)
    w = [e for e in ctx.mock.log() if e["seq"] > seq0]
    cost = sum(e["cost"] for e in w)
    g = ctx.get(ada, "probe-gamma.test").json
    dl = ctx.get(ada, "probe-delta.test").json
    z1 = ctx.get(ada, "probe-zeta.test").json
    ctx.check("done_states", [x["state"] for x in b["dossiers"]] == [g["state"], z1["state"], dl["state"]]
              and g["state"] == "ready" and dl["state"] == "ready", repr(b["dossiers"]))
    ctx.check("spent_eq_billed", b["spent_units"] == cost == g["spent_units"] + dl["spent_units"],
              f"batch {b['spent_units']} log {cost} dossiers {g['spent_units']}+{dl['spent_units']}")
    ctx.check("existing_costs_0", z1["spent_units"] == z0["spent_units"] and z1["researched_at"] == z0["researched_at"])
    ctx.check("existing_not_researched", not [e for e in w if e.get("query") == "probe-zeta.test"])
    for d, doc in (("probe-gamma.test", g), ("probe-delta.test", dl)):
        check_shape(ctx, doc, f"batch.{d}")
        check_expected(ctx, doc, d, 0, f"batch.{d}")


@probe("P4_BATCH_422", ["R4.29"])
def p4_batch_422(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("error")
    ctx.create(tok, "probe-zeta.test")
    ctx.wait(tok, "probe-zeta.test", timeout=60)
    ok = lambda body: ctx.svc.post("/batches", body, token=tok, key=new_key())
    cases = {"missing_domains": {"budget_units": 10}, "empty": {"domains": [], "budget_units": 10},
             "51": {"domains": [f"b51-{i}.test" for i in range(51)], "budget_units": 10},
             "invalid_entry": {"domains": ["a.test", "bad_domain"], "budget_units": 10},
             "dup_normalised": {"domains": ["Dup.test", "www.dup.test."], "budget_units": 10},
             "budget_missing": {"domains": ["a.test"]}, "budget_0": {"domains": ["a.test"], "budget_units": 0},
             "budget_100001": {"domains": ["a.test"], "budget_units": 100001},
             "budget_string": {"domains": ["a.test"], "budget_units": "200"},
             "budget_true": {"domains": ["a.test"], "budget_units": True},
             "budget_1.5": {"domains": ["a.test"], "budget_units": 1.5},
             "budget_null": {"domains": ["a.test"], "budget_units": None},
             "budget_neg": {"domains": ["a.test"], "budget_units": -5}}
    for name, body in cases.items():
        ctx.expect(name, ok(body), 422, "validation_failed")
    for name, body in {"domains_string": {"domains": "a.test", "budget_units": 10},
                       "entry_int": {"domains": [5], "budget_units": 10}}.items():
        r = ok(body)
        ctx.check(name, r.status in (400, 422) and r.json and r.json.get("error", {}).get("code") in
                  ("malformed_request", "validation_failed"), repr(r))
    r = ok({"domains": [f"b50-{i}.test" for i in range(50)], "budget_units": 1})
    ctx.check("50_entries_ok", r.status == 202 and len(r.json["dossiers"]) == 50, repr(r)[:200])
    r = ok({"domains": ["probe-zeta.test"], "budget_units": 100000})
    ctx.check("budget_100000_ok", r.status == 202, repr(r)[:200])
    r = ok({"domains": ["probe-zeta.test"], "budget_units": 1})
    ctx.check("budget_1_ok", r.status == 202, repr(r)[:200])
    ctx.expect("unparseable", ctx.svc.post("/batches", raw="{", token=tok, key=new_key()), 400, "malformed_request")
    ctx.expect("no_key", ctx.svc.post("/batches", {"domains": ["a.test"], "budget_units": 5}, token=tok),
               400, "missing_idempotency_key")
    ctx.expect("no_token_no_key", ctx.svc.post("/batches", {"domains": ["a.test"], "budget_units": 5}),
               401, "unauthenticated")
    ctx.mock.all_faults("none")


@probe("P4_BATCH_IDEM", ["R4.4", "R4.30"])
def p4_batch_idem(ctx):
    ada = ctx.reset()
    bob = ctx.login("bob@example.com")
    k = new_key()
    body = {"domains": ["probe-gamma.test"], "budget_units": 200}
    r = ctx.svc.post("/batches", body, token=ada, key=k)
    ctx.check("first_202", r.status == 202, repr(r))
    rep = ctx.svc.post("/batches", {"budget_units": 200, "domains": ["probe-gamma.test"], "x": 1}, token=ada, key=k)
    ctx.check("replay_200_same", rep.status == 200 and rep.json == r.json, repr(rep))
    ctx.expect("reuse_409", ctx.svc.post("/batches", {"domains": ["probe-delta.test"], "budget_units": 200},
                                         token=ada, key=k), 409, "idempotency_key_reuse")
    ctx.expect("claimed_before_validation", ctx.svc.post("/batches", {"domains": []}, token=ada, key=k),
               409, "idempotency_key_reuse")
    r2 = ctx.svc.post("/batches", {"domains": ["probe-delta.test"], "budget_units": 200}, token=bob, key=k)
    ctx.check("other_user_same_key", r2.status == 202 and r2.json["batch_id"] != r.json["batch_id"], repr(r2))
    _wait_batch(ctx.svc, ada, r.json["batch_id"])
    _wait_batch(ctx.svc, bob, r2.json["batch_id"])
    rep = ctx.svc.post("/batches", body, token=ada, key=k)
    ctx.check("replay_after_done_original", rep.status == 200 and rep.json == r.json)


@probe("P4_BATCH_BUDGET", ["R4.3", "R4.33", "R4.34"])
def p4_batch_budget(ctx):
    tok = ctx.reset()
    doms = ["probe-alpha.test", "probe-theta.test", "probe-beta.test", "probe-eta.test"]
    r = _batch(ctx, tok, doms, 25)
    b = _wait_batch(ctx.svc, tok, r.json["batch_id"])
    time.sleep(0.5)
    cost = sum(e["cost"] for e in ctx.mock.log())
    docs = {d: ctx.get(tok, d).json for d in doms}
    ctx.check("billed_le_budget", cost <= 25, f"billed {cost} > 25")
    ctx.check("spent_le_budget_eq_billed", b["spent_units"] <= 25 and b["spent_units"] == cost
              == sum(x["spent_units"] for x in docs.values()), f"batch {b['spent_units']} billed {cost}")
    for d, doc in docs.items():
        check_shape(ctx, doc, f"tight.{d}")
        ctx.check(f"tight.{d}.ended", doc["state"] in ("ready", "failed"))
        for f, fv in doc["fields"].items():
            for c in fv.get("candidates") or []:
                fld = c.get("title") or f
                ok = served_by(ctx.mock.log(), c["provider"], c["url"], c["excerpt"]) and (
                    f == "investors" or supports(c["excerpt"], fld, c["value"], d))
                ctx.check(f"tight.{d}.{f}.cand_served_supported", ok, repr(c)[:200])
    # two concurrent batches: each within its budget, a shared domain built once
    tok = ctx.reset()
    res = {}
    th = [threading.Thread(target=lambda i=i, ds=ds: res.__setitem__(i, _batch(ctx, tok, ds, 40)))
          for i, ds in enumerate((["probe-alpha.test", "probe-zeta.test"], ["probe-zeta.test", "probe-gamma.test"]))]
    [t.start() for t in th]
    [t.join() for t in th]
    bs = [_wait_batch(ctx.svc, tok, res[i].json["batch_id"]) for i in (0, 1)]
    time.sleep(0.5)
    total = sum(e["cost"] for e in ctx.mock.log())
    ctx.check("concurrent_each_le_budget", all(x["spent_units"] <= 40 for x in bs)
              and total == sum(x["spent_units"] for x in bs), f"{[x['spent_units'] for x in bs]} billed {total}")
    dq = [e for e in ctx.mock.log() if e.get("method") == "search" and e.get("status") == 200
          and e.get("query") == "probe-zeta.test"]
    ctx.check("shared_domain_one_build", len(dq) == 1, f"{len(dq)} builds of probe-zeta.test")


# ---------------------------------------------------------------- provider failure
@probe("P4_FAILURE_MATRIX", ["R4.36-R4.40"])
def p4_failure(ctx):
    scen = [("tavily_500", [("tavily", ["search", "extract"], "error")]),
            ("tavily_429", [("tavily", ["search", "extract"], "rate_limit")]),
            ("research_500", [("nimble", ["research"], "error")]),
            ("research_429", [("nimble", ["research"], "rate_limit")]),
            ("nimble_search_429", [("nimble", ["search"], "rate_limit")])]
    for name, faults in scen:
        tok = ctx.reset()
        for prov, methods, mode in faults:
            ctx.mock.fault(prov, methods, mode)
        build_and_check(ctx, tok, "probe-zeta.test", tag=f"{name}.zeta")
    tok = ctx.reset()
    ctx.mock.all_faults("error")
    t = time.monotonic()
    ctx.create(tok, "probe-zeta.test")
    doc, _ = ctx.wait(tok, "probe-zeta.test", timeout=30)
    el = time.monotonic() - t
    ctx.check("all_fail.failed_in_10s", doc["state"] == "failed" and el <= 10.5, f"{doc['state']} after {el:.1f}s")
    ctx.check("all_fail.cost_0", doc["spent_units"] == 0 == sum(e["cost"] for e in ctx.mock.log()))


# ---------------------------------------------------------------- restart with running builds
def _poll_out_of_building(h, tok, doms, t_health, limit=10.5):
    left = set(doms)
    while left and time.monotonic() - t_health < 30:
        for d in list(left):
            r = h.get(f"/dossiers/{d}", token=tok)
            if r.status == 200 and r.json["state"] != "building":
                left.discard(d)
        time.sleep(0.1)
    return time.monotonic() - t_health, left


@probe("P4_RESTART", ["R4.41-R4.45"], group="restart")
def p4_restart(ctx):
    def fresh():
        h = Http(ctx.extra["dest"])
        assert h.post("/_test/reset", FIXTURE, timeout=15, limit=10).status == 204
        ctx.mock.reset(0)
        return h, h.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD}).json["token"]

    def kill_and_start():
        ctx.mock.all_faults("none")
        base = ctx.extra["restart_dest"]()
        return (Http(base) if base else None), time.monotonic()

    # A: one running build
    h, tok = fresh()
    ctx.mock.all_faults("delay", seconds=3)
    h.post("/dossiers", {"domain": "probe-zeta.test"}, token=tok, key=new_key())
    time.sleep(1.5)
    h, t_h = kill_and_start()
    if not ctx.check("A.restarted", h is not None):
        return
    el, left = _poll_out_of_building(h, tok, ["probe-zeta.test"], t_h)
    ctx.check("A.not_building_within_10s", not left and el <= 10.5, f"{el:.1f}s, still building: {left}")
    time.sleep(1.0)
    billed = sum(e["cost"] for e in ctx.mock.log())
    doc = h.get("/dossiers/probe-zeta.test", token=tok).json
    ctx.check("A.le_80_across_restart", billed <= 80, f"billed {billed}")
    ctx.check("A.billed_counted", billed <= doc["spent_units"] <= 80, f"spent {doc['spent_units']} billed {billed}")
    if doc["state"] == "failed":
        ctx.check("A.failed_leaves_fields", all(fv["value"] is None for fv in doc["fields"].values()))
    r = h.post("/dossiers/probe-zeta.test/refresh", token=tok, key=new_key())
    ctx.check("A.refresh_after_restart_202", r.status == 202, repr(r))
    _wait_h(h, tok, "probe-zeta.test")
    # B: a running batch
    h, tok = fresh()
    ctx.mock.all_faults("delay", seconds=3)
    doms = ["probe-gamma.test", "probe-delta.test", "probe-theta.test"]
    r = h.post("/batches", {"domains": doms, "budget_units": 40}, token=tok, key=new_key())
    bid = r.json["batch_id"] if r.status == 202 else None
    time.sleep(1.5)
    h, t_h = kill_and_start()
    if not ctx.check("B.restarted", h is not None and bid is not None):
        return
    el, left = _poll_out_of_building(h, tok, doms, t_h)
    ctx.check("B.not_building_within_10s", not left and el <= 10.5, f"{el:.1f}s, still building: {left}")
    b = _wait_batch(h, tok, bid, timeout=30)
    time.sleep(1.0)
    billed = sum(e["cost"] for e in ctx.mock.log())
    ctx.check("B.batch_le_budget", billed <= 40 and b["spent_units"] <= 40, f"billed {billed} batch {b['spent_units']}")
    ctx.check("B.billed_counted", billed <= b["spent_units"], f"batch spent {b['spent_units']} < billed {billed}")
    per = sum(h.get(f"/dossiers/{d}", token=tok).json["spent_units"] for d in doms)
    ctx.check("B.dossiers_count_billed", per >= billed, f"dossiers {per} < billed {billed}")
    # C: a finished batch survives a restart unchanged
    before = h.get(f"/batches/{bid}", token=tok).json
    h, t_h = kill_and_start()
    after = h.get(f"/batches/{bid}", token=tok).json if h else None
    ctx.check("C.batch_same_after_restart", after == before, f"{after} != {before}")


# ---------------------------------------------------------------- upgrades
def _upgrade(ctx, key, tag):
    h = Http(ctx.extra[key])
    ctx.mock.reset(0)
    assert h.post("/_test/reset", FIXTURE, timeout=15, limit=10).status == 204
    tok = h.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD}).json["token"]
    for d in (LAMBDA, "probe-iota.test"):
        h.post("/dossiers", {"domain": d}, token=tok, key=new_key())
        _wait_h(h, tok, d)
    k = new_key()
    orig = h.post("/dossiers", {"domain": LAMBDA}, token=tok, key=k)
    old = {d: h.get(f"/dossiers/{d}", token=tok).json for d in (LAMBDA, "probe-iota.test")}
    old_feed = feed_all(h, tok) if key == "s3" else None
    old_hist = h.get(f"/dossiers/{LAMBDA}/history", token=tok).json if key == "s3" else None
    exp = h.get("/_test/export", timeout=15, limit=10).json
    ctx.reset()
    r = ctx.svc.post("/_test/import", exp, timeout=15, limit=10)
    if not ctx.check(f"{tag}.import_204", r.status == 204, repr(r)[:300]):
        return
    ctx.check(f"{tag}.token", ctx.svc.get("/dossiers", token=tok).status == 200)
    rep = ctx.svc.post("/dossiers", {"domain": LAMBDA}, token=tok, key=k)
    ctx.check(f"{tag}.replay", rep.status == 200 and rep.json == orig.json)
    for d, o in old.items():
        g = ctx.svc.get(f"/dossiers/{d}", token=tok).json
        check_shape(ctx, g, f"{tag}.{d}")
        six = lambda doc: {f: doc["fields"][f]["value"] for f in FIELDS7[:6]}
        # stage-1 imports re-select values from re-derived candidates (stage-2 upgrade rule), so values are
        # compared only for stage-2/3 exports
        ctx.check(f"{tag}.{d}.values_kept", (key == "s1" or six(g) == six(o)) and g["dossier_id"] == o["dossier_id"]
                  and g["spent_units"] == o["spent_units"], f"{six(g)} vs {six(o)}"[:400])
        inv = g["fields"].get("investors") or {"value": "MISSING"}
        ctx.check(f"{tag}.{d}.investors_unknown", inv.get("value") is None and inv.get("status") == "unknown"
                  and inv.get("candidates") == [])
        hist = (ctx.svc.get(f"/dossiers/{d}/history", token=tok).json or {}).get("fields") or {}
        ctx.check(f"{tag}.{d}.investors_no_history", hist.get("investors") == [])
        for f in FIELDS7:
            fv = g["fields"].get(f) or {}
            for c in fv.get("candidates") or []:
                ctx.check(f"{tag}.{d}.{f}.imported_origin_host", c.get("origin") == url_host(c["url"]),
                          f"{c.get('origin')} vs host {url_host(c['url'])}")
            if fv.get("value") is not None and f in FIELDS7[:6]:
                want = sorted({c["origin"] for c in fv["candidates"] if c["value"] == fv["value"]})
                ctx.check(f"{tag}.{d}.{f}.origins", fv.get("origins") == want and fv.get("corroborated") is (len(want) >= 2))
        if key == "s3":
            r = ctx.svc.get(f"/dossiers/{d}?as_of={q(o['researched_at'])}", token=tok)
            ctx.check(f"{tag}.{d}.as_of_kept_build", r.status == 200 and six(r.json) == six(o)
                      and (r.json["fields"].get("investors") or {"value": 1})["value"] is None)
            v = ctx.svc.get(f"/dossiers/{d}/values?true_at=2025-06-01&as_of={q(o['researched_at'])}", token=tok)
            ctx.check(f"{tag}.{d}.values_kept_build", v.status == 200 and "investors" in v.json["fields"])
    if key == "s3":
        ctx.check(f"{tag}.feed_preserved", feed_all(ctx.svc, tok) == old_feed)
        nh = ctx.svc.get(f"/dossiers/{LAMBDA}/history", token=tok).json or {}
        ctx.check(f"{tag}.history_preserved", {f: (nh.get("fields") or {}).get(f) for f in old_hist["fields"]} == old_hist["fields"])
    else:
        ctx.check(f"{tag}.feed_empty", feed_all(ctx.svc, tok) == [])
    ctx.clock(TIMES[1])
    ctx.refresh(tok, LAMBDA)
    ctx.wait(tok, LAMBDA)
    ex = [e for e in feed_all(ctx.svc, tok) if e["domain"] == LAMBDA and e["field"] == "investors"]
    ctx.check(f"{tag}.investors_change_after_import", len(ex) == 1 and ex[0]["type"] == "change" and ex[0]["from"] is None
              and ex[0]["to"] == ["Granite Peak", "Northwind Ventures"], repr(ex))


@probe("P4_UPGRADE_S1", ["R4.46", "R4.48", "R4.16"], group="migrate")
def p4_up1(ctx):
    _upgrade(ctx, "s1", "s1")


@probe("P4_UPGRADE_S2", ["R4.46", "R4.48", "R4.16"], group="migrate")
def p4_up2(ctx):
    _upgrade(ctx, "s2", "s2")


@probe("P4_UPGRADE_S3", ["R4.46-R4.49", "R4.16"], group="migrate")
def p4_up3(ctx):
    _upgrade(ctx, "s3", "s3")

"""Stage-3 probes: true_from/learned_at, executives, history, change feed, as_of, /values,
concurrent refreshes, restart drills, upgrades from frozen stage-1/stage-2 and stage-3 round trip."""
from __future__ import annotations

import threading
import time
from datetime import date, datetime, timedelta, timezone

from checks import check_expected, check_shape
from expected3 import (FIELDS7, TITLES, Versions, candidates3, entry_type, gathered_by_url, member_tfs,
                       parse_date, select, selected_state, values_eq)
from expected2 import parse_ts, rank_key
from lib import FIXTURE, PASSWORD, Http, T0, new_key, probe, q

TIMES = ["2026-03-01T09:00:00+00:00", "2026-03-02T09:00:00+00:00", "2026-03-03T11:00:00+02:00",
         "2026-03-04T09:00:00+00:00", "2026-03-05T09:00:00+00:00"]
IOTA, KAPPA = "probe-iota.test", "probe-kappa.test"


def _d(x):
    return None if x is None else x.isoformat()


def feed_all(h, tok, since=0):
    out, s = [], since
    for _ in range(100):
        r = h.get(f"/changes?since={s}&limit=200", token=tok)
        if r.status != 200:
            raise AssertionError(f"/changes -> {r!r}")
        out += r.json["changes"]
        if not r.json["has_more"]:
            return out
        s = r.json["changes"][-1]["seq"]
    return out


def run_timeline(ctx, tok, domain, epochs, times, svc=None):
    """Build `domain` once per epoch at the given clock times; return snapshots."""
    svc = svc or ctx.svc
    snaps = []
    for i, ep in enumerate(epochs):
        ctx.mock.epoch(ep)
        if i > 0:
            r = svc.post("/_test/clock", {"now": times[i]})
            assert r.status == 204, repr(r)
            svc.post(f"/dossiers/{domain}/refresh", token=tok, key=new_key())
        else:
            svc.post("/dossiers", {"domain": domain}, token=tok, key=new_key())
        t = time.time()
        while True:
            g = svc.get(f"/dossiers/{domain}", token=tok).json
            if g["state"] != "building":
                break
            if time.time() - t > 60:
                raise AssertionError("build did not finish")
            time.sleep(0.15)
        snaps.append(g)
    return snaps


def expected_history(ctx, domain, epochs, times):
    """Oracle history per field and expected feed entries for a timeline of ready builds."""
    hist = {f: [] for f in FIELDS7}
    feed = []
    prev, prev_m = None, None
    for i, ep in enumerate(epochs):
        cands = candidates3(ctx.corpus, domain, ep)
        st, mt = selected_state(cands), member_tfs(cands)
        for f in FIELDS7:
            v, tf = st[f]
            if prev is None:
                if v is not None:
                    hist[f].append({"type": "initial", "value": v, "true_from": tf, "learned_at": times[i]})
                continue
            pv, ptf = prev[f]
            if values_eq(pv, v):
                continue
            if not hist[f]:
                typ = "change"
            else:
                typ = entry_type(f, pv, v, ptf, tf, prev_m, mt)
            hist[f].append({"type": typ, "value": v, "true_from": tf, "learned_at": times[i]})
            feed.append({"domain": domain, "field": f, "type": typ, "from": pv, "to": v, "true_from": tf,
                         "learned_at": times[i]})
        prev, prev_m = st, mt
    return hist, feed


def _norm_entry(e):
    return {"type": e.get("type"), "value": e.get("value"), "true_from": parse_date(e.get("true_from")),
            "learned_at": parse_ts(e.get("learned_at"))}


def _norm_exp(e):
    return {"type": e["type"], "value": e["value"], "true_from": e["true_from"], "learned_at": parse_ts(e["learned_at"])}


def _norm_feed(e):
    tf = e.get("true_from")
    return {k: e.get(k) for k in ("domain", "field", "type", "from", "to")} | {
        "true_from": tf if isinstance(tf, date) else parse_date(tf), "learned_at": parse_ts(e.get("learned_at"))}


def check_history_feed(ctx, h, tok, domain, epochs, times, snaps, tag, feed_since=0):
    hist_exp, feed_exp = expected_history(ctx, domain, epochs, times)
    r = h.get(f"/dossiers/{domain}/history", token=tok)
    ctx.check(f"{tag}.P3_HISTORY.200", r.status == 200 and isinstance(r.json, dict) and r.json.get("domain") == domain
              and list((r.json or {}).get("fields", {})) == FIELDS7, repr(r)[:300])
    if r.status != 200:
        return
    hist = r.json["fields"]
    for f in FIELDS7:
        got = [_norm_entry(e) for e in hist.get(f, [])]
        want = [_norm_exp(e) for e in hist_exp[f]]
        ctx.check(f"{tag}.{f}.P3_HISTORY{'_EXEC' if f == 'executives' else ''}.entries", got == want,
                  f"got {got} want {want}"[:700])
        for e in hist.get(f, []):
            if e.get("value") is None:
                ctx.check(f"{tag}.{f}.P3_HISTORY.null_entry", e.get("true_from") is None and e.get("citations") == [])
        if hist.get(f):
            last = hist[f][-1]
            cur = snaps[-1]["fields"][f]
            ctx.check(f"{tag}.{f}.P3_FIELD_TIMES.learned_at", parse_ts(cur.get("learned_at")) == parse_ts(last.get("learned_at"))
                      if cur.get("value") is not None else cur.get("learned_at") is None,
                      f"GET learned_at {cur.get('learned_at')} vs last entry {last.get('learned_at')}")
        # entry citations = the selected value's citations in the snapshot of the build that added it
        for e in hist.get(f, []):
            la = parse_ts(e.get("learned_at"))
            for i, t in enumerate(times[:len(snaps)]):
                if parse_ts(t) == la and e.get("value") is not None:
                    ctx.check(f"{tag}.{f}.P3_HISTORY.citations", e.get("citations") == snaps[i]["fields"][f]["citations"],
                              "entry citations differ from the selected value's citations at that build")
    feed = [e for e in feed_all(h, tok, feed_since) if e.get("domain") == domain]
    got, want = [_norm_feed(e) for e in feed], [_norm_feed(e) for e in feed_exp]
    diff = [(i, g.get("field"), {k: (g.get(k), w.get(k)) for k in set(g) | set(w) if g.get(k) != w.get(k)})
            for i, (g, w) in enumerate(zip(got, want)) if g != w]
    ctx.check(f"{tag}.P3_FEED.entries", got == want,
              f"{len(got)} vs {len(want)} entries; first differences {diff[:2]}; extra {got[len(want):][:2]}; missing {want[len(got):][:2]}"[:1200])
    seqs = [e.get("seq") for e in feed]
    ctx.check(f"{tag}.P3_FEED.seq_increasing", all(isinstance(s, int) and s > 0 for s in seqs)
              and seqs == sorted(seqs) and len(set(seqs)) == len(seqs), repr(seqs))


@probe("P3_TIMELINE", ["R3.5-R3.12", "R3.13-R3.30", "R3.33"])
def p3_timeline(ctx):
    tok = ctx.reset()
    eps = [0, 1, 2, 3]
    snaps = run_timeline(ctx, tok, IOTA, eps, TIMES)
    for i, (ep, doc) in enumerate(zip(eps, snaps)):
        check_shape(ctx, doc, f"iota.e{ep}")
        ctx.check(f"iota.e{ep}.ready", doc["state"] == "ready")
        check_expected(ctx, doc, IOTA, ep, f"iota.e{ep}", ctx.mock.log())
    # candidate learned_at: first build (epoch) that gathered (field/title, value, url)
    first = {}
    for i, ep in enumerate(eps):
        for f, items in candidates3(ctx.corpus, IOTA, ep).items():
            for (url, v) in items:
                first.setdefault((f, url, v), TIMES[i])
    last = snaps[-1]
    for f in FIELDS7:
        for c in (last["fields"].get(f) or {}).get("candidates") or []:
            key = (c.get("title") if f == "executives" else f, c["url"], c["value"])
            want = first.get(key)
            ctx.check(f"iota.{f}.P3_CAND_TIMES.learned_at", want is not None and parse_ts(c.get("learned_at")) == parse_ts(want),
                      f"{key}: learned_at {c.get('learned_at')} want {want}")
            ctx.check(f"iota.{f}.P3_CAND_TIMES.retrieved_at", parse_ts(c["retrieved_at"]) == parse_ts(TIMES[3]))
    ctx.check("iota.ceo.P3_TRUE_FROM.utc_date", parse_date(snaps[0]["fields"]["ceo"].get("true_from")) == date(2025, 12, 31),
              repr(snaps[0]["fields"]["ceo"].get("true_from")))
    ctx.check("iota.founded.P3_TRUE_FROM.invalid_effective", parse_date(snaps[0]["fields"]["founded_year"].get("true_from"))
              == date(2025, 3, 3), repr(snaps[0]["fields"]["founded_year"].get("true_from")))
    ctx.check("iota.ceo.P3_FIELD_TIMES.same_value_keeps_learned_at",
              parse_ts(snaps[1]["fields"]["ceo"].get("learned_at")) == parse_ts(TIMES[0])
              and parse_date(snaps[1]["fields"]["ceo"].get("true_from")) == date(2025, 11, 1),
              repr({k: snaps[1]["fields"]["ceo"].get(k) for k in ("learned_at", "true_from")}))
    check_history_feed(ctx, ctx.svc, tok, IOTA, eps, TIMES, snaps, "iota")
    # as_of: each build time, between builds, other offsets, before the first build.
    # Field true_from/learned_at in an as_of response come from the history as of then (RUL3-9).
    hist = (ctx.svc.get(f"/dossiers/{IOTA}/history", token=tok).json or {}).get("fields") or {}

    def hist_times(f, t):
        es = [e for e in hist.get(f, []) if parse_ts(e.get("learned_at")) and parse_ts(e["learned_at"]) <= t]
        if not es or es[-1].get("value") is None:
            return None, None
        return es[-1].get("true_from"), es[-1].get("learned_at")
    strip = lambda fs: {f: {k: v for k, v in fv.items() if k not in ("true_from", "learned_at")} for f, fv in fs.items()}
    for i, doc in enumerate(snaps):
        for label, at in (("at", parse_ts(TIMES[i])), ("after", parse_ts(TIMES[i]) + timedelta(hours=3))):
            for tz in (timezone.utc, timezone(timedelta(hours=-5))):
                s = at.astimezone(tz).isoformat()
                r = ctx.svc.get(f"/dossiers/{IOTA}?as_of={q(s)}", token=tok)
                ok = r.status == 200 and r.json.get("state") == "ready" and strip(r.json.get("fields", {})) == strip(doc["fields"]) \
                    and r.json.get("researched_at") == doc["researched_at"] and r.json.get("spent_units") == doc["spent_units"]
                bad_t = []
                if r.status == 200:
                    for f in FIELDS7:
                        tf, la = hist_times(f, parse_ts(TIMES[i]))
                        got = r.json["fields"].get(f, {})
                        if parse_date(got.get("true_from")) != parse_date(tf) or parse_ts(got.get("learned_at")) != parse_ts(la):
                            bad_t.append((f, got.get("true_from"), tf, got.get("learned_at"), la))
                ctx.check(f"iota.P3_AS_OF.b{i}.{label}.{tz.utcoffset(None)}", ok,
                          f"{r.status} fields/candidates/researched_at/spent differ from build {i} snapshot")
                ctx.check(f"iota.P3_AS_OF.b{i}.{label}.{tz.utcoffset(None)}.history_times", not bad_t,
                          f"(field, got true_from, history true_from, got learned_at, history learned_at): {bad_t}"[:600])
    r = ctx.svc.get(f"/dossiers/{IOTA}?as_of={q('2026-03-01T08:59:59+00:00')}", token=tok)
    ctx.expect("iota.P3_AS_OF_ERRORS.before_first_404", r, 404, "not_found")
    for bad in ("2026-03-02T09:00:00", "2026-03-02", "yesterday", "2026-03-02T09:00+00:00"):
        ctx.expect(f"iota.P3_AS_OF_ERRORS.bad_{bad}", ctx.svc.get(f"/dossiers/{IOTA}?as_of={q(bad)}", token=tok),
                   422, "validation_failed")
    ctx.expect("P3_AS_OF_ERRORS.no_dossier", ctx.svc.get(f"/dossiers/none-here.test?as_of={q(TIMES[0])}", token=tok),
               404, "not_found")
    ctx.expect("P3_HISTORY.no_dossier", ctx.svc.get("/dossiers/none-here.test/history", token=tok), 404, "not_found")
    ctx.extra["iota_tl"] = (tok, snaps)


@probe("P3_FEED_PAGING", ["R3.29-R3.31"])
def p3_feed_paging(ctx):
    tok = ctx.reset()
    run_timeline(ctx, tok, IOTA, [0, 1, 2, 3], TIMES)
    allf = feed_all(ctx.svc, tok)
    n = len(allf)
    if not ctx.check("enough_entries", n >= 8, f"{n} entries"):
        return
    g = lambda qs: ctx.svc.get(f"/changes{qs}", token=tok)
    r = g("")
    ctx.check("default", r.status == 200 and r.json["changes"] == allf[:50] and r.json["has_more"] is (n > 50))
    r = g("?limit=1")
    ctx.check("limit_1", r.json["changes"] == allf[:1] and r.json["has_more"] is True)
    r = g(f"?since={allf[2]['seq']}&limit=2")
    ctx.check("since_mid", r.json["changes"] == allf[3:5] and r.json["has_more"] is (n > 5))
    r = g(f"?since={allf[-1]['seq']}")
    ctx.check("since_last", r.json["changes"] == [] and r.json["has_more"] is False)
    r = g(f"?since={allf[-2]['seq']}&limit=1")
    ctx.check("exact_end", r.json["changes"] == allf[-1:] and r.json["has_more"] is False)
    ctx.check("limit_200", g("?limit=200").status == 200)
    for bad in ("since=-1", "since=1.0", "since=%2B1", "since=x", "limit=0", "limit=201", "limit=1e1"):
        ctx.expect(bad, g(f"?{bad}"), 422, "validation_failed")
    ctx.expect("unauth", ctx.svc.get("/changes"), 401, "unauthenticated")
    keys = {"seq", "domain", "field", "type", "from", "to", "true_from", "learned_at"}
    ctx.check("entry_keys", all(set(e) == keys for e in allf), repr([sorted(e) for e in allf[:1]]))
    ctx.check("no_initial_in_feed", all(e["type"] in ("change", "correction") for e in allf))
    fo = {f: i for i, f in enumerate(FIELDS7)}
    by_build = {}
    for e in allf:
        by_build.setdefault((e["domain"], e["learned_at"]), []).append(e)
    ctx.check("field_order_within_build", all([fo[e["field"]] for e in es] == sorted(fo[e["field"]] for e in es)
                                              for es in by_build.values()))


@probe("P3_AS_OF_TIES", ["R3.34", "R3.33"])
def p3_ties(ctx):
    tok = ctx.reset()
    snaps = run_timeline(ctx, tok, KAPPA, [0, 1, 2], [T0, T0, T0])     # clock never moves
    for s in (T0, "2026-03-01T10:00:00+01:00", "2026-03-01T04:00:00-05:00"):
        r = ctx.svc.get(f"/dossiers/{KAPPA}?as_of={q(s)}", token=tok)
        ctx.check(f"last_in_build_order@{s}", r.status == 200 and r.json["fields"] == snaps[-1]["fields"]
                  and r.json["spent_units"] == snaps[-1]["spent_units"],
                  f"{r.status} hq={((r.json or {}).get('fields') or {}).get('hq_city', {}).get('value')}")
    # spent_units counts every build at or before as_of, failed ones included
    ctx.mock.all_faults("error")
    ctx.clock(TIMES[1])
    ctx.refresh(tok, KAPPA)
    failed, _ = ctx.wait(tok, KAPPA, timeout=60)
    ctx.mock.all_faults("none")
    r = ctx.svc.get(f"/dossiers/{KAPPA}?as_of={q(TIMES[1])}", token=tok)
    ctx.check("failed_build_not_snapshot", r.status == 200 and r.json["fields"] == snaps[-1]["fields"]
              and r.json["state"] == "ready" and r.json["spent_units"] == failed["spent_units"], repr(r)[:200])


@probe("P3_VALUES", ["R3.36-R3.40", "R3.21"])
def p3_values(ctx):
    tok = ctx.reset()
    eps = [0, 1, 2, 3, 4]
    snaps = run_timeline(ctx, tok, KAPPA, eps, TIMES)
    days = ["2018-12-31", "2019-01-01", "2020-01-01", "2021-06-01", "2021-12-31", "2022-01-01", "2022-12-31",
            "2023-01-01", "2023-12-31", "2024-01-01", "2026-01-01"]
    for k in range(len(eps)):
        V = Versions()
        for ep in eps[:k + 1]:
            V.add_build(gathered_by_url(ctx.corpus, KAPPA, ep))
        for d in days:
            cands = V.at(date.fromisoformat(d))
            st = selected_state(cands)
            r = ctx.svc.get(f"/dossiers/{KAPPA}/values?true_at={d}&as_of={q(TIMES[k])}", token=tok)
            if not ctx.check(f"asof{k}.{d}.200", r.status == 200 and r.json.get("domain") == KAPPA
                             and r.json.get("true_at") == d and list(r.json.get("fields", {})) == FIELDS7, repr(r)[:200]):
                continue
            for f in ("hq_city", "ceo", "executives"):
                got = r.json["fields"][f]
                want_v, want_tf = st[f]
                ok = values_eq(got.get("value"), want_v) and parse_date(got.get("true_from")) == want_tf
                if want_v is None:
                    ok = ok and got.get("citations") == []
                else:
                    urls = {u for (u, v) in cands.get(f, {}) if values_eq(v, want_v)} if f != "executives" else None
                    ok = ok and (urls is None or {c["url"] for c in got.get("citations", [])} == urls)
                ctx.check(f"asof{k}.{d}.{f}", ok, f"got {got} want {want_v} {want_tf}"[:300])
    r = ctx.svc.get(f"/dossiers/{KAPPA}/values?true_at=2024-06-01", token=tok)
    ctx.check("as_of_default_now", r.status == 200 and parse_ts(r.json.get("as_of")) == parse_ts(TIMES[4]), repr(r)[:200])
    for bad in ("", "true_at=2024-6-1", "true_at=2024-02-30", "true_at=20240601", "true_at=2024-06-01&as_of=2026-03-05",
                "true_at=2024-06-01&as_of=nope"):
        ctx.expect(f"P3_VALUES_ERRORS.{bad or 'missing'}", ctx.svc.get(f"/dossiers/{KAPPA}/values?{bad}", token=tok),
                   422, "validation_failed")
    ctx.expect("P3_VALUES_ERRORS.before_first", ctx.svc.get(
        f"/dossiers/{KAPPA}/values?true_at=2024-06-01&as_of={q('2026-02-01T00:00:00+00:00')}", token=tok), 404, "not_found")
    ctx.expect("P3_VALUES_ERRORS.no_dossier", ctx.svc.get("/dossiers/none-here.test/values?true_at=2024-06-01", token=tok),
               404, "not_found")


@probe("P3_CONC_FEED", ["R3.32", "R3.49"])
def p3_conc(ctx):
    ada = ctx.reset()
    bob = ctx.login("bob@example.com")
    ctx.mock.epoch(0)
    ctx.create(ada, IOTA)
    s0, _ = ctx.wait(ada, IOTA)
    ctx.mock.epoch(1)
    ctx.clock(TIMES[1])
    res, lock = [], threading.Lock()

    def go(tok):
        r = ctx.svc.post(f"/dossiers/{IOTA}/refresh", token=tok, key=new_key())
        g = ctx.svc.get(f"/dossiers/{IOTA}/history", token=tok)
        with lock:
            res.append((r.status, g.status))
    th = [threading.Thread(target=go, args=(ada if i % 2 else bob,)) for i in range(12)]
    [t.start() for t in th]
    [t.join() for t in th]
    ctx.check("all_202_200", all(a == 202 and b == 200 for a, b in res), repr(res))
    s1, _ = ctx.wait(ada, IOTA)
    time.sleep(0.5)
    dom = [e for e in ctx.mock.log() if e.get("method") == "search" and e.get("status") == 200 and e.get("query") == IOTA]
    ctx.check("one_build_per_epoch", len(dom) == 2, f"{len(dom)} builds")
    check_history_feed(ctx, ctx.svc, ada, IOTA, [0, 1], TIMES[:2], [s0, s1], "conc")
    # two dossiers refreshed concurrently: feed stays unique and complete
    ctx.create(ada, KAPPA)
    ctx.wait(ada, KAPPA)
    ctx.mock.epoch(2)
    ctx.clock(TIMES[2])
    th = [threading.Thread(target=lambda d=d: ctx.refresh(ada, d)) for d in (IOTA, KAPPA, IOTA, KAPPA)]
    [t.start() for t in th]
    [t.join() for t in th]
    ctx.wait(ada, IOTA)
    ctx.wait(ada, KAPPA)
    allf = feed_all(ctx.svc, ada)
    seqs = [e["seq"] for e in allf]
    ctx.check("global_seq_unique", len(seqs) == len(set(seqs)) and seqs == sorted(seqs))
    hist_exp, feed_exp = expected_history(ctx, IOTA, [0, 1, 2], TIMES[:3])
    got = [_norm_feed(e) for e in allf if e["domain"] == IOTA]
    ctx.check("iota_each_change_once", got == [_norm_feed(e) for e in feed_exp], f"{got}"[:600])


# ---------------------------------------------------------------- restarts
def _capture(h, tok, doms, times):
    cap = {"list": h.get("/dossiers", token=tok).json, "changes": feed_all(h, tok)}
    for d in doms:
        cap[d] = {"get": h.get(f"/dossiers/{d}", token=tok).json,
                  "history": h.get(f"/dossiers/{d}/history", token=tok).json,
                  "asof": [h.get(f"/dossiers/{d}?as_of={q(t)}", token=tok).text for t in times],
                  "values": [h.get(f"/dossiers/{d}/values?true_at={td}&as_of={q(t)}", token=tok).text
                             for t in times for td in ("2019-06-01", "2022-06-01", "2025-06-01")]}
    return cap


@probe("P3_RESTART", ["R3.50-R3.54", "R3.2"], group="restart")
def p3_restart(ctx):
    h = Http(ctx.extra["dest"])
    r = h.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    ctx.check("reset", r.status == 204)
    ada = h.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD}).json["token"]
    signup = h.post("/auth/signup", {"email": "rs@example.com", "password": "restart pass", "display_name": "Rs"})
    stok = signup.json["token"]
    ctx.mock.reset(0)
    run_timeline(ctx, ada, IOTA, [0, 1], TIMES[:2], svc=h)
    ctx.mock.epoch(0)
    k = new_key()
    orig = h.post("/dossiers", {"domain": KAPPA}, token=ada, key=k)
    t = time.time()
    while h.get(f"/dossiers/{KAPPA}", token=ada).json["state"] == "building" and time.time() - t < 60:
        time.sleep(0.2)
    clock_t = "2026-03-02T12:34:56+00:00"
    h.post("/_test/clock", {"now": clock_t})
    times = [TIMES[0], TIMES[1], clock_t]
    before = _capture(h, ada, [IOTA, KAPPA], times)
    maxseq = max([e["seq"] for e in before["changes"]] or [0])
    t0 = time.time()
    base = ctx.extra["restart_dest"]()
    ctx.check("P3_RESTART.health_within_60s", base is not None and time.time() - t0 < 75, f"{time.time() - t0:.1f}s")
    if base is None:
        return
    h = Http(base)
    ctx.check("login_after", h.post("/auth/login", {"email": "rs@example.com", "password": "restart pass"}).status == 200)
    ctx.check("seeded_login_after", h.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD}).status == 200)
    ctx.check("token_after", h.get("/dossiers", token=stok).status == 200 and h.get("/dossiers", token=ada).status == 200)
    after = _capture(h, ada, [IOTA, KAPPA], times)
    for key in ("list", "changes"):
        ctx.check(f"same_{key}", after[key] == before[key], f"{key} differs after restart")
    for d in (IOTA, KAPPA):
        for key in ("get", "history", "asof", "values"):
            ctx.check(f"{d}.same_{key}", after[d][key] == before[d][key], f"{key} differs after restart")
    rep = h.post("/dossiers", {"domain": KAPPA}, token=ada, key=k)
    ctx.check("replay_after", rep.status == 200 and rep.json == orig.json, repr(rep))
    ctx.check("clock_kept", h.post("/_test/clock", {"now": "2026-03-02T12:34:55+00:00"}).status == 422
              and h.post("/_test/clock", {"now": clock_t}).status == 204, "clock not at the pre-stop time")
    ctx.mock.epoch(2)
    h.post(f"/dossiers/{IOTA}/refresh", token=ada, key=new_key())
    t = time.time()
    while h.get(f"/dossiers/{IOTA}", token=ada).json["state"] == "building" and time.time() - t < 60:
        time.sleep(0.2)
    g = h.get(f"/dossiers/{IOTA}", token=ada).json
    ctx.check("researched_at_uses_kept_clock", parse_ts(g["researched_at"]) == parse_ts(clock_t), g["researched_at"])
    new = [e for e in feed_all(h, ada) if e["seq"] > maxseq]
    ctx.check("new_seq_above", len(new) > 0 and all(e["seq"] > maxseq for e in new)
              and len(feed_all(h, ada)) == len(before["changes"]) + len(new), f"{len(new)} new entries")


# ---------------------------------------------------------------- upgrades and round trip
def _wait_h(h, tok, d):
    t = time.time()
    while time.time() - t < 60:
        g = h.get(f"/dossiers/{d}", token=tok)
        if g.status == 200 and g.json["state"] != "building":
            return g.json
        time.sleep(0.2)
    raise AssertionError(f"{d} still building")


def _old_service(ctx, key):
    h = Http(ctx.extra[key])
    ctx.mock.reset(0)
    assert h.post("/_test/reset", FIXTURE, timeout=15, limit=10).status == 204
    tok = h.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD}).json["token"]
    return h, tok


def _check_import_common(ctx, tok, doms, olddocs, tag, first_build=None):
    svc = ctx.svc
    ctx.check(f"{tag}.feed_empty", feed_all(svc, tok) == [])
    for d in doms:
        old = olddocs[d]
        g = svc.get(f"/dossiers/{d}", token=tok).json
        check_shape(ctx, g, f"{tag}.{d}")
        ex = g["fields"].get("executives") or {"value": "MISSING"}
        ctx.check(f"{tag}.{d}.executives_unknown", ex.get("value") is None and ex.get("status") == "unknown"
                  and ex.get("candidates") == [])
        hist = (svc.get(f"/dossiers/{d}/history", token=tok).json or {}).get("fields") or {}
        ctx.check(f"{tag}.{d}.executives_no_history", (hist or {}).get("executives") == [])
        for f in FIELDS7[:-1]:
            v = g["fields"][f]["value"]
            want_n = 1 if v is not None else 0
            es = hist.get(f, [])
            ok = len(es) == want_n and all(e["type"] == "initial" and values_eq(e["value"], v)
                                           and parse_ts(e["learned_at"]) == parse_ts(old["researched_at"]) for e in es)
            ctx.check(f"{tag}.{d}.{f}.initial_history", ok, repr(es)[:300])
        if old["researched_at"]:
            ra = parse_ts((first_build or {}).get(d) or old["researched_at"])
            r = svc.get(f"/dossiers/{d}?as_of={q((ra - timedelta(seconds=1)).isoformat())}", token=tok)
            ctx.expect(f"{tag}.{d}.as_of_before_404", r, 404, "not_found")
            r = svc.get(f"/dossiers/{d}?as_of={q(old['researched_at'])}", token=tok)
            ctx.check(f"{tag}.{d}.as_of_at_imported", r.status == 200 and
                      {f: r.json["fields"][f]["value"] for f in FIELDS7[:-1]} == {f: g["fields"][f]["value"] for f in FIELDS7[:-1]},
                      repr(r)[:200])
        else:
            r = svc.get(f"/dossiers/{d}?as_of={q('2030-01-01T00:00:00+00:00')}", token=tok)
            ctx.expect(f"{tag}.{d}.never_ready_as_of_404", r, 404, "not_found")


@probe("P3_UPGRADE_S1", ["R3.41-R3.45", "R3.47"], group="migrate")
def p3_upgrade_s1(ctx):
    h, tok = _old_service(ctx, "s1")
    for d in (IOTA, KAPPA):
        h.post("/dossiers", {"domain": d}, token=tok, key=new_key())
        _wait_h(h, tok, d)
    ctx.mock.all_faults("error")
    h.post("/dossiers", {"domain": "probe-beta.test"}, token=tok, key=new_key())
    _wait_h(h, tok, "probe-beta.test")
    ctx.mock.all_faults("none")
    k = new_key()
    orig = h.post("/dossiers", {"domain": IOTA}, token=tok, key=k)
    olddocs = {d: h.get(f"/dossiers/{d}", token=tok).json for d in (IOTA, KAPPA, "probe-beta.test")}
    exp = h.get("/_test/export", timeout=15, limit=10).json
    ctx.reset()
    r = ctx.svc.post("/_test/import", exp, timeout=15, limit=10)
    if not ctx.check("import_204", r.status == 204, repr(r)[:300]):
        return
    ctx.check("token_valid", ctx.svc.get("/dossiers", token=tok).status == 200)
    rep = ctx.svc.post("/dossiers", {"domain": IOTA}, token=tok, key=k)
    ctx.check("replay", rep.status == 200 and rep.json == orig.json)
    _check_import_common(ctx, tok, [IOTA, KAPPA, "probe-beta.test"], olddocs, "s1")
    for d in (IOTA, KAPPA):
        g = ctx.svc.get(f"/dossiers/{d}", token=tok).json
        for f in FIELDS7[:-1]:
            for c in g["fields"][f]["candidates"]:
                ctx.check(f"s1.{d}.{f}.cand_learned_eq_retrieved", parse_ts(c.get("learned_at")) == parse_ts(c["retrieved_at"]))
    # first build after import: compares with imported values; executives appear as a change
    ctx.mock.epoch(1)
    ctx.clock(TIMES[1])
    ctx.refresh(tok, IOTA)
    g, _ = ctx.wait(tok, IOTA)
    feed = [e for e in feed_all(ctx.svc, tok) if e["domain"] == IOTA]
    fields = [e["field"] for e in feed]
    ctx.check("first_build_feed", "executives" in fields and "legal_name" in fields and "hq_city" in fields,
              repr([(e["field"], e["type"]) for e in feed]))
    ex = [e for e in feed if e["field"] == "executives"]
    ctx.check("executives_change", len(ex) == 1 and ex[0]["type"] == "change" and ex[0]["from"] is None, repr(ex))
    hist = (ctx.svc.get(f"/dossiers/{IOTA}/history", token=tok).json or {}).get("fields") or {}
    for e in feed:
        prev = hist.get(e["field"], [])[-2] if len(hist.get(e["field"], [])) >= 2 else None
        if prev is not None and prev["value"] is not None and e["to"] is not None:
            want = "correction" if prev.get("true_from") and e.get("true_from") and \
                parse_date(e["true_from"]) <= parse_date(prev["true_from"]) else "change"
            ctx.check(f"typed_vs_imported.{e['field']}", e["type"] == want, f"{e['type']} != {want}")


@probe("P3_UPGRADE_S2", ["R3.41", "R3.42", "R3.44", "R3.46", "R3.47"], group="migrate")
def p3_upgrade_s2(ctx):
    h, tok = _old_service(ctx, "s2")
    snaps = run_timeline(ctx, tok, KAPPA, [0, 1], TIMES[:2], svc=h)
    ctx.mock.all_faults("error")
    h.post("/_test/clock", {"now": TIMES[2]})
    h.post(f"/dossiers/{KAPPA}/refresh", token=tok, key=new_key())
    failed = _wait_h(h, tok, KAPPA)
    ctx.mock.all_faults("none")
    ctx.mock.epoch(0)
    h.post("/dossiers", {"domain": IOTA}, token=tok, key=new_key())
    _wait_h(h, tok, IOTA)
    olddocs = {d: h.get(f"/dossiers/{d}", token=tok).json for d in (IOTA, KAPPA)}
    exp = h.get("/_test/export", timeout=15, limit=10).json
    ctx.reset()
    r = ctx.svc.post("/_test/import", exp, timeout=15, limit=10)
    if not ctx.check("import_204", r.status == 204, repr(r)[:300]):
        return
    _check_import_common(ctx, tok, [IOTA, KAPPA], olddocs, "s2", first_build={KAPPA: TIMES[0]})
    six = lambda doc: {f: doc["fields"][f]["value"] for f in FIELDS7[:-1]}
    for i, s in enumerate(snaps):
        r = ctx.svc.get(f"/dossiers/{KAPPA}?as_of={q(TIMES[i])}", token=tok)
        ctx.check(f"kept_build_{i}", r.status == 200 and six(r.json) == six(s) and r.json["spent_units"] == s["spent_units"]
                  and r.json["researched_at"] == s["researched_at"], f"{r.status} {six(r.json) if r.status == 200 else ''}")
    r = ctx.svc.get(f"/dossiers/{KAPPA}?as_of={q(TIMES[2])}", token=tok)
    ctx.check("failed_build_kept_spend", r.status == 200 and six(r.json) == six(snaps[1])
              and r.json["spent_units"] == failed["spent_units"], repr(r)[:200])
    ctx.expect("before_first_404", ctx.svc.get(f"/dossiers/{KAPPA}?as_of={q('2026-02-28T00:00:00+00:00')}", token=tok),
               404, "not_found")
    g = ctx.svc.get(f"/dossiers/{KAPPA}", token=tok).json
    for c in g["fields"]["ceo"]["candidates"]:
        ctx.check("ceo_cand_learned_first_build", parse_ts(c.get("learned_at")) == parse_ts(TIMES[0]), repr(c.get("learned_at")))
    for c in g["fields"]["hq_city"]["candidates"]:
        ctx.check("hq_cand_learned_second_build", parse_ts(c.get("learned_at")) == parse_ts(TIMES[1]), repr(c.get("learned_at")))
    V = Versions()
    for ep in (0, 1):
        V.add_build(gathered_by_url(ctx.corpus, KAPPA, ep))
    for d in ("2021-06-01", "2024-06-01"):
        r = ctx.svc.get(f"/dossiers/{KAPPA}/values?true_at={d}&as_of={q(TIMES[2])}", token=tok)
        want = selected_state(V.at(date.fromisoformat(d)))["hq_city"][0]
        got = (r.json or {}).get("fields", {}).get("hq_city", {}).get("value") if r.status == 200 else "ERR"
        ctx.check(f"values_{d}", r.status == 200 and got in (want, None), f"{got!r} (want {want!r}, or null per RUL3-8)")
    ctx.mock.epoch(1)
    ctx.clock(TIMES[3])
    ctx.refresh(tok, IOTA)
    ctx.wait(tok, IOTA)
    ex = [e for e in feed_all(ctx.svc, tok) if e["domain"] == IOTA and e["field"] == "executives"]
    ctx.check("executives_change_after_import", len(ex) == 1 and ex[0]["type"] == "change" and ex[0]["from"] is None, repr(ex))


@probe("P3_EXPORT_ROUNDTRIP", ["R3.48"], group="restart")
def p3_roundtrip(ctx):
    tok = ctx.reset()
    run_timeline(ctx, tok, IOTA, [0, 1, 2], TIMES[:3])
    ctx.mock.epoch(0)
    ctx.create(tok, KAPPA)
    ctx.wait(tok, KAPPA)
    times = TIMES[:3]
    before = _capture(ctx.svc, tok, [IOTA, KAPPA], times)
    exp = ctx.svc.get("/_test/export", timeout=15, limit=10).json
    d = Http(ctx.extra["dest"])
    d.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    r = d.post("/_test/import", exp, timeout=15, limit=10)
    if not ctx.check("import_204", r.status == 204, repr(r)[:200]):
        return
    after = _capture(d, tok, [IOTA, KAPPA], times)
    for key in ("list", "changes"):
        ctx.check(f"same_{key}", after[key] == before[key])
    for dom in (IOTA, KAPPA):
        for key in ("get", "history", "asof", "values"):
            ctx.check(f"{dom}.same_{key}", after[dom][key] == before[dom][key], f"{key} differs after round trip")
    maxseq = max([e["seq"] for e in before["changes"]] or [0])
    d.post("/_test/clock", {"now": TIMES[3]})
    ctx.mock.epoch(3)
    d.post(f"/dossiers/{IOTA}/refresh", token=tok, key=new_key())
    _wait_h(d, tok, IOTA)
    new = [e for e in feed_all(d, tok) if e["seq"] > maxseq]
    ctx.check("seq_continues", len(new) > 0, "no new entries above imported seq")

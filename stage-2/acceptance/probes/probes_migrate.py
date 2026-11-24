"""Upgrade probe: the frozen stage-1 service (stage-1/, 43177be) builds dossiers, its export is
imported into the stage-2 service, and the imported state is checked (R2.60-R2.66, RUL2-8)."""
from __future__ import annotations

import time

from checks import check_expected, check_rule, check_shape
from expected import served_text
from expected2 import page_by_url, page_kind, page_published, parse_ts
from lib import FIXTURE, PASSWORD, Http, new_key, probe
from oracle import FIELDS, is_header_line, prose_of, sentences, single_sentence, supported_value, supports, ws


def _canon(v):
    return v.strip() if isinstance(v, str) else v


def stage1_candidates(corpus, domain, window, epoch=0):
    """field -> {(url, value)} supported by whole sentences of text served in the build window."""
    out = {f: set() for f in FIELDS}
    for e in window:
        if e.get("status") != 200:
            continue
        for s in e.get("served") or []:
            url, text = s.get("url"), s.get("text") or ""
            if e.get("method") == "research":
                sents = [text] if single_sentence(text) else []
            else:
                body = prose_of(text) if text.split("\n", 1)[0] and is_header_line(text.split("\n", 1)[0]) else text
                _o, pg = page_by_url(corpus, url, epoch)
                whole = {ws(x) for x in sentences(served_text(pg))} if pg else set()
                sents = [x for x in sentences(body) if ws(x) in whole]
            for x in sents:
                for f in FIELDS:
                    v = supported_value(x, f, domain)
                    if v is not None:
                        out[f].add((url, _canon(v)))
    return out


def _wait(h, tok, d, timeout=60):
    t = time.time()
    while True:
        r = h.get(f"/dossiers/{d}", token=tok)
        if r.status == 200 and r.json.get("state") != "building":
            return r.json
        if time.time() - t > timeout:
            raise AssertionError(f"{d} still building")
        time.sleep(0.2)


@probe("P2_MIGRATE", ["R2.60-R2.66"], group="migrate")
def p_migrate(ctx):
    s1 = Http(ctx.extra["s1"])
    ctx.mock.reset(0)
    r = s1.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    ctx.check("s1_reset", r.status == 204, repr(r))
    ada = s1.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD}).json["token"]
    bob = s1.post("/auth/login", {"email": "bob@example.com", "password": PASSWORD}).json["token"]
    windows, originals = {}, {}

    def build(domain, key=None, refresh=False):
        seq0 = (ctx.mock.log() or [{"seq": 0}])[-1]["seq"]
        k = key or new_key()
        if refresh:
            resp = s1.post(f"/dossiers/{domain}/refresh", token=ada, key=k)
        else:
            resp = s1.post("/dossiers", {"domain": domain}, token=ada, key=k)
        _wait(s1, ada, domain)
        time.sleep(0.3)
        windows[domain] = [e for e in ctx.mock.log() if e["seq"] > seq0]
        return k, resp

    build("probe-alpha.test")
    build("probe-theta.test")
    kl, rl = build("probe-gamma.test")                      # response "lost" by the client
    build("windrush-bakery.test")
    kr, rr = build("windrush-bakery.test", refresh=True)      # refresh response "lost"
    originals = {"create": (kl, rl.json), "refresh": (kr, rr.json)}
    kf = new_key()
    ctx.check("s1_failed_key", s1.post("/dossiers", {"domain": "bad_domain"}, token=ada, key=kf).status == 422)
    ctx.mock.all_faults("error")
    s1.post("/dossiers", {"domain": "probe-beta.test"}, token=bob, key=new_key())   # never ready
    _wait(s1, bob, "probe-beta.test")
    ctx.mock.all_faults("none")
    s1_docs = {d: s1.get(f"/dossiers/{d}", token=ada).json for d in
               ("probe-alpha.test", "probe-theta.test", "probe-gamma.test", "windrush-bakery.test", "probe-beta.test")}
    s1_list = s1.get("/dossiers", token=ada).json
    exp = s1.get("/_test/export", timeout=15, limit=10)
    ctx.check("s1_export", exp.status == 200 and exp.json.get("track") == "dossier", repr(exp)[:200])

    svc = ctx.svc
    ctx.reset()                                               # stage-2 has its own state first
    n0 = len(ctx.mock.log())
    r = svc.post("/_test/import", exp.json, timeout=15, limit=10)
    ctx.check("import_204", r.status == 204, repr(r)[:300])
    if r.status != 204:
        return
    ctx.check("token_valid", svc.get("/dossiers", token=ada).status == 200)
    ctx.check("login_valid", svc.post("/auth/login", {"email": "bob@example.com", "password": PASSWORD}).status == 200)
    lst = svc.get("/dossiers", token=ada).json
    strip = lambda L: [{k: x[k] for k in ("dossier_id", "domain", "state", "researched_at", "spent_units")}
                       for x in L["dossiers"]]
    ctx.check("list_preserved", strip(lst) == strip(s1_list), f"{strip(lst)} != {strip(s1_list)}"[:500])
    for d, old in s1_docs.items():
        g = svc.get(f"/dossiers/{d}", token=ada)
        tag = f"migrate.{d.split('.')[0]}"
        if not ctx.check(f"{tag}.present", g.status == 200, repr(g)[:200]):
            continue
        doc = g.json
        check_shape(ctx, doc, tag)
        for k in ("dossier_id", "domain", "state", "researched_at", "spent_units"):
            ctx.check(f"{tag}.{k}_preserved", doc.get(k) == old.get(k), f"{doc.get(k)!r} != {old.get(k)!r}")
        want = stage1_candidates(ctx.corpus, d, windows.get(d, [])) if old.get("researched_at") else \
            {f: set() for f in FIELDS}
        for f in FIELDS:
            fv = doc["fields"][f]
            cands = fv.get("candidates") or []
            have = {(c["url"], _canon(c["value"])) for c in cands}
            ctx.check(f"{tag}.{f}.cands_exact", have == want[f],
                      f"missing {sorted(want[f] - have, key=str)} extra {sorted(have - want[f], key=str)}"[:500])
            for c in cands:
                bad = []
                if not supports(c["excerpt"], f, c["value"], d):
                    bad.append("excerpt does not support value")
                if parse_ts(c["retrieved_at"]) != parse_ts(doc.get("researched_at")):
                    bad.append("retrieved_at != researched_at")
                _o, pg = page_by_url(ctx.corpus, c["url"], 0)
                if c["kind"] is not None and pg is not None and c["kind"] != page_kind(pg, d):
                    bad.append(f"kind {c['kind']} neither null nor the page kind")
                if c["published_at"] is not None and pg is not None and parse_ts(c["published_at"]) != page_published(pg):
                    bad.append("published_at neither null nor the page time")
                served = any(e.get("provider") == c["provider"] and any(
                    s.get("url") == c["url"] and ws(c["excerpt"]) in ws(s.get("text") or "") for s in e.get("served") or [])
                    for e in windows.get(d, []) if e.get("status") == 200)
                if not served:
                    bad.append(f"excerpt not served by {c['provider']} to the stage-1 build")
                ctx.check(f"{tag}.{f}.cand_valid", not bad, f"{c['value']!r}@{c['url']}: {bad}")
            check_rule(ctx, fv, tag, f)
    time.sleep(0.5)
    k, body = originals["create"]
    rep = svc.post("/dossiers", {"domain": "probe-gamma.test"}, token=ada, key=k)
    ctx.check("lost_create_replay", rep.status == 200 and rep.json == body, f"{rep!r} != {body}")
    k, body = originals["refresh"]
    rep = svc.post("/dossiers/windrush-bakery.test/refresh", token=ada, key=k)
    ctx.check("lost_refresh_replay", rep.status == 200 and rep.json == body, f"{rep!r} != {body}")
    time.sleep(0.5)
    ctx.check("no_provider_calls", len(ctx.mock.log()) == n0, "import/read/replay made provider calls")
    r = svc.post("/dossiers", {"domain": "probe-zeta.test"}, token=ada, key=kf)
    ctx.check("failed_key_reusable", r.status == 202, repr(r))
    ctx.wait(ada, "probe-zeta.test")
    # next completed build replaces imported candidates
    ctx.refresh(ada, "probe-theta.test")
    doc, _ = ctx.wait(ada, "probe-theta.test")
    ctx.check("rebuilt_ready", doc["state"] == "ready")
    if doc["state"] == "ready":
        check_expected(ctx, doc, "probe-theta.test", 0, "migrate.theta.rebuilt")
        ctx.check("rebuilt_kinds_set", all(c["kind"] is not None for fv in doc["fields"].values()
                                           for c in fv["candidates"]))

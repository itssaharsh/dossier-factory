"""Probes of export/import (two containers), the pre-reset clock, the default port and
Nimble-only deployment, and the seeded model-based random probe."""
from __future__ import annotations

import json
import os
import random
import time
from datetime import datetime, timezone

from checks import check_citations, check_expected, check_shape
from lib import FIXTURE, PASSWORD, Http, T0, new_key, probe, q, ts
from model import Model

DEST_FIXTURE = {"now": "2026-05-01T00:00:00+00:00", "users": [
    {"id": "u_dest", "email": "dest@example.com", "password": "dest password", "display_name": "Dest"}]}


def _dest(ctx):
    return Http(ctx.extra["dest"])


def _reset_dest(ctx, fixture=DEST_FIXTURE):
    d = _dest(ctx)
    r = d.post("/_test/reset", fixture, timeout=15, limit=10)
    assert r.status == 204, repr(r)
    t = d.post("/auth/login", {"email": fixture["users"][0]["email"], "password": fixture["users"][0]["password"]})
    return d, t.json["token"]


@probe("P_EXPORT", ["R1.117", "R1.121", "R1.78"], group="state")
def p_export(ctx):
    tok = ctx.reset()
    ctx.svc.post("/auth/signup", {"email": "secret@example.com", "password": "Zq9-unique-pass-777",
                                  "display_name": "S"})
    ctx.create(tok, "probe-gamma.test")
    ctx.wait(tok, "probe-gamma.test")
    r1 = ctx.svc.get("/_test/export", timeout=15, limit=10)
    ctx.check("200_shape", r1.status == 200 and r1.json.get("track") == "dossier"
              and r1.json.get("format_version") == 1 and isinstance(r1.json.get("state"), dict), repr(r1)[:300])
    r2 = ctx.svc.get("/_test/export", timeout=15, limit=10)
    ctx.check("read_only_repeatable", r2.json == r1.json, "two exports without writes differ")
    ctx.check("P_EXPORT_NO_PLAINTEXT", "Zq9-unique-pass-777" not in r1.text and PASSWORD not in r1.text,
              "plaintext password found in export")
    snap = json.dumps(r1.json, sort_keys=True)
    ctx.create(tok, "probe-zeta.test")
    ctx.check("snapshot_immutable", json.dumps(r1.json, sort_keys=True) == snap)
    ctx.wait(tok, "probe-zeta.test")
    ctx.check("export_no_clock_change", ctx.clock(T0).status == 204, "export moved the clock")


@probe("P_IMPORT_CROSS", ["R1.118", "R1.119", "R1.122-R1.127"], group="state")
def p_import(ctx):
    ada = ctx.reset()
    bob = ctx.login("bob@example.com")
    s = ctx.svc
    k_ok, k_fail = new_key(), new_key()
    r_ok = s.post("/dossiers", {"domain": "probe-alpha.test"}, token=ada, key=k_ok)
    ctx.wait(ada, "probe-alpha.test")
    s.post("/dossiers", {"domain": "probe-zeta.test"}, token=bob, key=new_key())
    ctx.wait(bob, "probe-zeta.test")
    ctx.check("fail_key_422", s.post("/dossiers", {"domain": "bad_domain"}, token=ada, key=k_fail).status == 422)
    src_alpha = ctx.get(ada, "probe-alpha.test").json
    src_list = s.get("/dossiers", token=ada).json
    exp = s.get("/_test/export", timeout=15, limit=10).json
    d, dtok = _reset_dest(ctx)
    d.post("/dossiers", {"domain": "probe-gamma.test"}, token=dtok, key=new_key())
    time.sleep(0.5)
    n0 = len(ctx.mock.log())
    r = d.post("/_test/import", exp, timeout=15, limit=10)
    ctx.check("import_204", r.status == 204, repr(r))
    ctx.expect("dest_old_token_401", d.get("/dossiers", token=dtok), 401, "unauthenticated")
    ctx.expect("dest_old_user_gone", d.post("/auth/login", {"email": "dest@example.com", "password": "dest password"}),
               401, "unauthenticated")
    ctx.check("src_token_valid", d.get("/dossiers", token=ada).status == 200)
    lg = d.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD})
    ctx.check("password_login", lg.status == 200 and lg.json.get("user_id") == "u_ada", repr(lg))
    ga = d.get("/dossiers/probe-alpha.test", token=ada)
    ctx.check("dossier_identical", ga.status == 200 and ga.json == src_alpha, f"{ga.json} != {src_alpha}"[:500])
    gl = d.get("/dossiers", token=bob).json
    ctx.check("list_identical", gl == src_list, f"{gl} != {src_list}"[:400])
    ctx.expect("dest_dossier_gone", d.get("/dossiers/probe-gamma.test", token=ada), 404, "not_found")
    rep = d.post("/dossiers", {"domain": "probe-alpha.test"}, token=ada, key=k_ok)
    ctx.check("replay_original", rep.status == 200 and rep.json == r_ok.json, repr(rep))
    ctx.expect("reuse_409", d.post("/dossiers", {"domain": "probe-zeta.test"}, token=ada, key=k_ok),
               409, "idempotency_key_reuse")
    time.sleep(0.5)
    ctx.check("no_provider_calls", len(ctx.mock.log()) == n0, "import or replay made provider calls")
    r = d.post("/_test/import", exp, timeout=15, limit=10)
    ctx.check("P_IMPORT_REPEAT.204", r.status == 204)
    gl2 = d.get("/dossiers", token=bob).json
    ctx.check("P_IMPORT_REPEAT.no_dup", gl2 == src_list, repr(gl2)[:300])
    ctx.check("P_IMPORT_CLOCK.dest_clock_kept", d.post("/_test/clock", {"now": DEST_FIXTURE["now"]}).status == 204,
              "import changed the destination clock")
    r = d.post("/dossiers", {"domain": "probe-gamma.test"}, token=ada, key=k_fail)
    ctx.check("failed_key_reusable", r.status == 202, repr(r))
    deadline = time.time() + 40
    while d.get("/dossiers/probe-gamma.test", token=ada).json.get("state") == "building" and time.time() < deadline:
        time.sleep(0.2)
    g = d.get("/dossiers/probe-gamma.test", token=ada).json
    ctx.check("dest_build_uses_dest_clock", g.get("researched_at") and ts(g["researched_at"]) == ts(DEST_FIXTURE["now"]),
              repr(g.get("researched_at")))
    r = d.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    ctx.check("reset_clears_import", r.status == 204 and d.get("/dossiers", token=bob).status == 401)


@probe("P_IMPORT_INVALID", ["R1.120"], group="state")
def p_import_invalid(ctx):
    ada = ctx.reset()
    ctx.create(ada, "probe-gamma.test")
    ctx.wait(ada, "probe-gamma.test")
    exp = ctx.svc.get("/_test/export", timeout=15, limit=10).json
    d, _ = _reset_dest(ctx)
    ctx.check("import_204", d.post("/_test/import", exp, timeout=15, limit=10).status == 204)
    before = d.get("/dossiers", token=ada).json
    cases = [
        ("unparseable", None, "{\"track\": ", (400,)),
        ("missing_track", {k: v for k, v in exp.items() if k != "track"}, None, (422,)),
        ("missing_version", {k: v for k, v in exp.items() if k != "format_version"}, None, (422,)),
        ("missing_state", {k: v for k, v in exp.items() if k != "state"}, None, (422,)),
        ("wrong_track", dict(exp, track="other"), None, (422,)),
        ("wrong_version", dict(exp, format_version=2), None, (422,)),
        ("version_string", dict(exp, format_version="1"), None, (400, 422)),
        ("state_string", dict(exp, state="x"), None, (400, 422)),
        ("state_list", dict(exp, state=[]), None, (400, 422)),
        ("empty_object", {}, None, (422,)),
    ]
    for name, body, raw, codes in cases:
        r = d.post("/_test/import", body, raw=raw, timeout=15, limit=10)
        want = {400: "malformed_request", 422: "validation_failed"}
        ok = r.status in codes and isinstance(r.json, dict) and r.json.get("error", {}).get("code") == want.get(r.status)
        ctx.check(name, ok, f"want {codes}, got {r!r}")
        after = d.get("/dossiers", token=ada)
        ctx.check(f"{name}.unchanged", after.status == 200 and after.json == before, repr(after)[:200])


@probe("P_EXPORT_MIDBUILD", ["R1.128"], group="state")
def p_export_midbuild(ctx):
    ada = ctx.reset()
    ctx.create(ada, "probe-alpha.test")
    old, _ = ctx.wait(ada, "probe-alpha.test")
    ctx.mock.all_faults("delay", seconds=4)
    ctx.refresh(ada, "probe-alpha.test")
    ctx.create(ada, "probe-gamma.test")
    time.sleep(0.3)
    exp = ctx.svc.get("/_test/export", timeout=15, limit=10).json
    d, _ = _reset_dest(ctx)
    ctx.check("import_204", d.post("/_test/import", exp, timeout=15, limit=10).status == 204)
    a = d.get("/dossiers/probe-alpha.test", token=ada).json
    ctx.check("refreshing_is_last_completed", a.get("state") == "ready" and a.get("fields") == old["fields"]
              and a.get("researched_at") == old["researched_at"], repr(a)[:300])
    g = d.get("/dossiers/probe-gamma.test", token=ada).json
    ctx.check("first_build_failed_unknown", g.get("state") == "failed" and g.get("researched_at") is None
              and all(g["fields"][f]["value"] is None and g["fields"][f]["status"] == "unknown"
                      and g["fields"][f]["citations"] == [] for f in g.get("fields", {})), repr(g)[:300])
    ctx.mock.all_faults("none")
    time.sleep(5)
    g2 = d.get("/dossiers/probe-gamma.test", token=ada).json
    ctx.check("no_build_after_import", g2.get("state") == "failed", g2.get("state"))
    a2 = d.get("/dossiers/probe-alpha.test", token=ada).json
    ctx.check("no_refresh_after_import", a2 == a)
    ctx.wait(ada, "probe-alpha.test")
    ctx.wait(ada, "probe-gamma.test")


@probe("P_PRERESET", ["R1.28"], group="prereset")
def p_prereset(ctx):
    """Runs first, on the fresh destination container: clock follows system time."""
    d = _dest(ctx)
    r = d.post("/auth/signup", {"email": "pre@example.com", "password": PASSWORD, "display_name": "Pre"})
    ctx.check("signup_201", r.status == 201, repr(r))
    tok = r.json["token"]
    before = datetime.now(timezone.utc)
    d.post("/dossiers", {"domain": "probe-gamma.test"}, token=tok, key=new_key())
    t = time.time()
    while time.time() - t < 40:
        g = d.get("/dossiers/probe-gamma.test", token=tok).json
        if g["state"] != "building":
            break
        time.sleep(0.2)
    ra = g.get("researched_at")
    ok = bool(ra) and abs((ts(ra) - before).total_seconds()) < 120
    ctx.check("system_time", ok, f"researched_at {ra} vs system {before.isoformat()}")


@probe("P_NIMBLE_ONLY_DEFAULT_PORT", ["R1.8", "R1.16"], group="nimble_only")
def p_nimble_only(ctx):
    """ctx.svc is a container started without PORT and without any TAVILY_* variable."""
    r = ctx.svc.get("/health")
    ctx.check("health_on_8080", r.status == 200 and r.json == {"status": "ok"}, repr(r))
    tok = ctx.reset()
    for dom in ("probe-zeta.test", "probe-alpha.test", "corvid-security.test"):
        ctx.create(tok, dom)
        doc, _ = ctx.wait(tok, dom)
        check_shape(ctx, doc, dom)
        ctx.check(f"{dom}.ready", doc["state"] == "ready", doc["state"])
        if doc["state"] == "ready":
            check_expected(ctx, doc, dom, 0, dom)
            check_citations(ctx, doc, dom, ctx.mock.log(), dom)
    ctx.check("no_tavily_calls", not [e for e in ctx.mock.log() if e.get("provider") == "tavily"])


@probe("P_MODEL_RANDOM", ["R1.129", "R1.79-R1.112"])
def p_model(ctx):
    seed = int(os.environ.get("PROBE_SEED", "1"))
    rnd = random.Random(seed)
    print(f"  seed={seed}")
    toks = {"ada": ctx.reset(), "bob": ctx.login("bob@example.com")}
    ctx.mock.all_faults("delay", seconds=0.2)
    m = Model()
    doms = ["probe-alpha.test", "Probe-Alpha.TEST.", "www.probe-zeta.test", "probe-zeta.test",
            "rnd-one.test", "rnd-two.test", "bad_domain", "probe-gamma.test", "WWW.RND-ONE.TEST"]
    keys = [f"mk{seed}-{i}" for i in range(6)]
    for step in range(120):
        user = rnd.choice(["ada", "bob"])
        op = rnd.choice(["create", "create", "refresh", "get", "list", "list"])
        dom = rnd.choice(doms)
        key = rnd.choice(keys + [None])
        if op == "create":
            k = key or new_key()
            body = {"domain": dom}
            if rnd.random() < 0.2:
                body["note"] = rnd.randint(0, 3)
            r = ctx.svc.post("/dossiers", body, token=toks[user], key=k)
            want = m.create(user, k, dom, r)
        elif op == "refresh":
            k = key or new_key()
            r = ctx.svc.post(f"/dossiers/{q(dom)}/refresh", token=toks[user], key=k)
            want = m.refresh(user, k, dom, r)
        elif op == "get":
            r = ctx.svc.get(f"/dossiers/{q(dom)}", token=toks[user])
            want = m.get(dom, r)
        else:
            qq = rnd.choice([None, "", "probe", "RND", "zeta", ".test", "nothing"])
            lim = rnd.choice([None, 1, 2, 3])
            off = rnd.choice([None, 0, 1, 2, 4])
            parts = [f"q={q(qq)}" if qq is not None else "", f"limit={lim}" if lim else "",
                     f"offset={off}" if off is not None else ""]
            qs = "&".join(p for p in parts if p)
            r = ctx.svc.get("/dossiers" + (f"?{qs}" if qs else ""), token=toks[user])
            want = m.list(qq, lim, off, r)
        ok, why = want
        if not ctx.check(f"step{step:03d}.{op}", ok, f"{user} {op} {dom!r} key={key}: {why}"):
            break
    ctx.mock.all_faults("none")
    for d in m.domains():
        ctx.wait(toks["ada"], d, timeout=60)

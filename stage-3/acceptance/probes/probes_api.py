"""Probes of the HTTP contract: health, reset, clock, conventions, domains, errors, auth,
idempotency, create/get/list."""
from __future__ import annotations

import threading
import time

from lib import FIXTURE, PASSWORD, RFC3339, T0, is_error, new_key, probe, q, ts

AUTH_PATHS = [("GET", "/dossiers"), ("GET", "/dossiers/probe-alpha.test"),
              ("POST", "/dossiers"), ("POST", "/dossiers/probe-alpha.test/refresh")]


def _ctype_ok(r):
    c = (r.header("Content-Type") or "").lower().replace(" ", "")
    return c.startswith("application/json") and "charset=utf-8" in c


@probe("P_HEALTH", ["R1.17", "R1.30"])
def p_health(ctx):
    r = ctx.svc.get("/health")
    ctx.check("200_ok", r.status == 200 and r.json == {"status": "ok"}, repr(r))
    ctx.check("ctype", _ctype_ok(r), r.header("Content-Type"))


@probe("P_RESET", ["R1.19", "R1.20", "R1.22", "R1.55"])
def p_reset(ctx):
    tok = ctx.reset()
    ctx.signup("zed@example.com")
    k = new_key()
    r = ctx.create(tok, "probe-alpha.test", key=k)
    ctx.check("created", r.status == 202, repr(r))
    ctx.wait(tok, "probe-alpha.test")
    r = ctx.svc.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    ctx.check("reset_204_no_auth", r.status == 204, repr(r))
    r = ctx.svc.post("/_test/reset", FIXTURE, timeout=15, limit=10)
    ctx.check("repeat_reset_204", r.status == 204, repr(r))
    r = ctx.svc.post("/auth/login", {"email": "zed@example.com", "password": PASSWORD})
    ctx.expect("signup_user_gone", r, 401, "unauthenticated")
    r = ctx.svc.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD})
    ctx.check("seeded_login", r.status == 200 and r.json.get("user_id") == "u_ada"
              and r.json.get("display_name") == "Ada", repr(r))
    r = ctx.svc.post("/auth/login", {"email": "bob@example.com", "password": PASSWORD})
    ctx.check("seeded_login_bob", r.status == 200 and r.json.get("user_id") == "u_bob", repr(r))
    tok = r.json["token"] if r.status == 200 else ctx.login("ada@example.com")
    r = ctx.get(tok, "probe-alpha.test")
    ctx.expect("no_dossiers", r, 404, "not_found")
    r = ctx.svc.get("/dossiers", token=tok)
    ctx.check("list_empty", r.status == 200 and r.json == {"dossiers": [], "has_more": False}, repr(r))
    r = ctx.create(ctx.login("ada@example.com"), "probe-alpha.test", key=k)
    ctx.check("idem_store_cleared", r.status == 202, f"old key replayed after reset: {r!r}")


@probe("P_FIXTURE", ["R1.54", "R1.55", "R1.56"])
def p_fixture(ctx):
    tok = ctx.reset()
    ctx.create(tok, "probe-gamma.test")
    ctx.wait(tok, "probe-gamma.test")
    r = ctx.svc.post("/_test/reset", {"users": FIXTURE["users"]}, timeout=15, limit=10)
    ctx.expect("missing_now_422", r, 422, "validation_failed")
    dup = {"now": "2027-01-01T00:00:00+00:00", "users": [
        {"id": "u_x", "email": "x@example.com", "password": PASSWORD, "display_name": "X"},
        {"id": "u_y", "email": "x@example.com", "password": PASSWORD, "display_name": "Y"}]}
    r = ctx.svc.post("/_test/reset", dup, timeout=15, limit=10)
    ctx.expect("dup_email_422", r, 422, "validation_failed")
    ctx.check("state_unchanged.dossier", ctx.get(tok, "probe-gamma.test").status == 200)
    r = ctx.svc.post("/auth/login", {"email": "x@example.com", "password": PASSWORD})
    ctx.expect("state_unchanged.no_new_user", r, 401, "unauthenticated")
    ctx.check("state_unchanged.clock", ctx.clock(T0).status == 204, "clock moved by a rejected reset")
    r = ctx.svc.post("/_test/reset", raw="{not json", timeout=15, limit=10)
    ctx.expect("unparseable_400", r, 400, "malformed_request")


@probe("P_CLOCK", ["R1.23", "R1.24", "R1.25", "R1.29"])
def p_clock(ctx):
    tok = ctx.reset()
    for d in ("probe-alpha.test", "probe-zeta.test"):
        ctx.create(tok, d)
    a, _ = ctx.wait(tok, "probe-alpha.test")
    z, _ = ctx.wait(tok, "probe-zeta.test")
    ctx.check("reset_sets_clock", a["researched_at"] and ts(a["researched_at"]) == ts(T0), repr(a["researched_at"]))
    ctx.check("clock_still", z["researched_at"] == a["researched_at"] or
              (z["researched_at"] and ts(z["researched_at"]) == ts(T0)), repr(z["researched_at"]))
    t1 = "2026-03-01T11:30:00+02:00"   # = 09:30Z
    r = ctx.svc.post("/_test/clock", {"now": t1})
    ctx.check("clock_204_no_auth", r.status == 204, repr(r))
    ctx.refresh(tok, "probe-alpha.test")
    a2, _ = ctx.wait(tok, "probe-alpha.test")
    ctx.check("clock_moved", a2["researched_at"] and ts(a2["researched_at"]) == ts(t1), repr(a2["researched_at"]))
    ctx.check("ts_rfc3339", bool(RFC3339.match(a2["researched_at"] or "")), repr(a2["researched_at"]))


@probe("P_CLOCK_BACK", ["R1.26"])
def p_clock_back(ctx):
    tok = ctx.reset()
    r = ctx.clock("2026-03-01T08:59:59+00:00")
    ctx.expect("earlier_422", r, 422, "validation_failed")
    r = ctx.clock("2026-03-01T10:59:59+02:00")   # also earlier, other offset
    ctx.expect("earlier_offset_422", r, 422, "validation_failed")
    r = ctx.clock(T0)
    ctx.check("equal_204", r.status == 204, repr(r))
    ctx.create(tok, "probe-gamma.test")
    d, _ = ctx.wait(tok, "probe-gamma.test")
    ctx.check("unchanged", d["researched_at"] and ts(d["researched_at"]) == ts(T0), repr(d["researched_at"]))


@probe("P_CLOCK_FMT", ["R1.27", "R1.59"])
def p_clock_fmt(ctx):
    ctx.reset()
    for i, bad in enumerate(["2026-03-02T09:30:00", "not a time", "2026-03-02", ""]):
        ctx.expect(f"bad_now_{i}", ctx.clock(bad), 422, "validation_failed")
    ctx.expect("missing_now", ctx.svc.post("/_test/clock", {}), 422, "validation_failed")
    ctx.expect("wrong_type_now", ctx.svc.post("/_test/clock", {"now": 1772355600}), 400, "malformed_request")
    ctx.expect("unparseable", ctx.svc.post("/_test/clock", raw="{"), 400, "malformed_request")
    ctx.check("Z_accepted", ctx.clock("2026-03-02T09:30:00Z").status == 204)


@probe("P_CTYPE_TS_IDS", ["R1.30", "R1.31", "R1.34", "R1.68", "R1.69"])
def p_conventions(ctx):
    tok = ctx.reset()
    r = ctx.svc.post("/auth/signup", {"email": "c@example.com", "password": PASSWORD, "display_name": "C"})
    ctx.check("signup_ctype", _ctype_ok(r), r.header("Content-Type"))
    ctx.check("signup_body", r.status == 201 and set(r.json) >= {"user_id", "display_name", "token"}
              and r.json["display_name"] == "C" and isinstance(r.json["user_id"], str)
              and len(r.json["user_id"]) <= 64, repr(r))
    r2 = ctx.svc.post("/auth/login", {"email": "c@example.com", "password": PASSWORD})
    ctx.check("login_body", r2.status == 200 and r2.json.get("user_id") == r.json.get("user_id")
              and r2.json.get("display_name") == "C" and isinstance(r2.json.get("token"), str), repr(r2))
    r = ctx.create(tok, "probe-gamma.test")
    ctx.check("create_ctype", _ctype_ok(r), r.header("Content-Type"))
    ctx.check("create_id_len", isinstance(r.json.get("dossier_id"), str) and 0 < len(r.json["dossier_id"]) <= 64)
    ctx.wait(tok, "probe-gamma.test")
    for path in ("/dossiers/probe-gamma.test", "/dossiers"):
        r = ctx.svc.get(path, token=tok)
        ctx.check(f"ctype {path}", _ctype_ok(r), r.header("Content-Type"))
    r = ctx.svc.get("/dossiers/nope.test", token=tok)
    ctx.check("error_ctype", _ctype_ok(r), r.header("Content-Type"))
    r = ctx.svc.get("/_test/export")
    ctx.check("export_ctype", _ctype_ok(r), r.header("Content-Type"))


@probe("P_UNKNOWN_FIELDS", ["R1.32", "R1.33"])
def p_unknown(ctx):
    tok = ctx.reset()
    r = ctx.svc.post("/auth/signup", {"email": "u@example.com", "password": PASSWORD, "display_name": "U",
                                      "role": "admin", "x": [1]})
    ctx.check("signup_extra", r.status == 201, repr(r))
    r = ctx.svc.post("/dossiers", {"domain": "probe-gamma.test", "priority": 9, "fields": ["ceo"]},
                     token=tok, key=new_key())
    ctx.check("create_extra", r.status == 202, repr(r))
    r = ctx.svc.get("/dossiers?foo=bar&sort=desc", token=tok)
    ctx.check("list_extra_query", r.status == 200, repr(r))
    r = ctx.svc.get("/dossiers/probe-gamma.test?verbose=1", token=tok)
    ctx.check("get_extra_query", r.status == 200, repr(r))


@probe("P_SHARED", ["R1.35"])
def p_shared(ctx):
    ada = ctx.reset()
    bob = ctx.login("bob@example.com")
    r = ctx.create(ada, "probe-gamma.test")
    g = ctx.get(bob, "probe-gamma.test")
    ctx.check("bob_sees", g.status == 200 and g.json["dossier_id"] == r.json["dossier_id"], repr(g))
    r2 = ctx.create(bob, "probe-gamma.test")
    ctx.check("bob_create_existing_200", r2.status == 200 and r2.json["dossier_id"] == r.json["dossier_id"], repr(r2))
    lst = ctx.svc.get("/dossiers", token=bob).json
    ctx.check("bob_lists", [x["domain"] for x in lst["dossiers"]] == ["probe-gamma.test"], repr(lst))


@probe("P_DOMAIN_NORM", ["R1.36", "R1.39", "R1.105"])
def p_domain_norm(ctx):
    tok = ctx.reset()
    r = ctx.create(tok, "  Probe-Gamma.TEST.  ")
    ctx.check("normalised_202", r.status == 202 and r.json.get("domain") == "probe-gamma.test", repr(r))
    did = r.json.get("dossier_id")
    for i, v in enumerate(["www.probe-gamma.test", "WWW.PROBE-GAMMA.TEST.", "probe-gamma.test"]):
        r = ctx.create(tok, v)
        ctx.check(f"same_dossier_{i}", r.status == 200 and r.json.get("dossier_id") == did
                  and r.json.get("domain") == "probe-gamma.test", repr(r))
    for i, v in enumerate(["WWW.Probe-Gamma.Test.", "www.probe-gamma.test", "Probe-Gamma.test"]):
        g = ctx.svc.get(f"/dossiers/{q(v)}", token=tok)
        ctx.check(f"path_norm_{i}", g.status == 200 and g.json.get("domain") == "probe-gamma.test", repr(g))
    r = ctx.create(tok, "www.www.probe-gamma.test")
    ctx.check("one_www_only", r.status == 202 and r.json.get("domain") == "www.probe-gamma.test", repr(r))
    ctx.expect("two_trailing_dots", ctx.create(tok, "probe-gamma.test.."), 422, "validation_failed")
    ctx.wait(tok, "probe-gamma.test")
    ctx.wait(tok, "www.probe-gamma.test")


@probe("P_DOMAIN_VALID", ["R1.37", "R1.38", "R1.100"])
def p_domain_valid(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("error")   # builds of the valid boundary domains fail fast and cheap
    l63, l64 = "a" * 63, "a" * 64
    d253 = ".".join(["b" * 63, "c" * 63, "d" * 63, "e" * 61])
    d254 = ".".join(["b" * 63, "c" * 63, "d" * 63, "e" * 62])
    assert len(d253) == 253 and len(d254) == 254
    bad = ["localhost", "-ab.test", "ab-.test", "a..test", "a_b.test", "https://ab.test",
           "ab.test/about", "ab.test:8080", f"{l64}.test", d254, "", "   ", ".test", "ab.test..",
           "bücher.test", "ab .test", "http://www.ab.test/", "ab.test?x=1"]
    for i, d in enumerate(bad):
        ctx.expect(f"invalid_{i}:{d[:20]!r}", ctx.create(tok, d), 422, "validation_failed")
    for i, d in enumerate([f"{l63}.test", d253, "xn--bcher-kva.test", "a.b", "1-2.test"]):
        r = ctx.create(tok, d)
        ctx.check(f"valid_{i}:{d[:20]}", r.status == 202 and r.json.get("domain") == d, repr(r)[:200])
    ctx.expect("missing_domain", ctx.svc.post("/dossiers", {}, token=tok, key=new_key()), 422, "validation_failed")
    ctx.expect("get_invalid_path", ctx.svc.get("/dossiers/a_b.test", token=tok), 422, "validation_failed")
    ctx.expect("refresh_invalid_path", ctx.svc.post("/dossiers/a_b.test/refresh", token=tok, key=new_key()),
               422, "validation_failed")


@probe("P_MALFORMED", ["R1.59", "R1.63"])
def p_malformed(ctx):
    tok = ctx.reset()
    ctx.expect("unparseable", ctx.svc.post("/dossiers", raw="{\"domain\": ", token=tok, key=new_key()),
               400, "malformed_request")
    ctx.expect("array_body", ctx.svc.post("/dossiers", raw="[]", token=tok, key=new_key()), 400, "malformed_request")
    ctx.expect("domain_int", ctx.svc.post("/dossiers", {"domain": 123}, token=tok, key=new_key()),
               400, "malformed_request")
    ctx.expect("domain_list", ctx.svc.post("/dossiers", {"domain": ["a.test"]}, token=tok, key=new_key()),
               400, "malformed_request")
    ctx.expect("signup_unparseable", ctx.svc.post("/auth/signup", raw="nope"), 400, "malformed_request")
    ctx.expect("signup_email_int", ctx.svc.post("/auth/signup", {"email": 5, "password": PASSWORD,
                                                                 "display_name": "N"}), 400, "malformed_request")
    ctx.expect("login_password_int", ctx.svc.post("/auth/login", {"email": "ada@example.com", "password": 12345678}),
               400, "malformed_request")
    ctx.expect("signup_missing_pw", ctx.svc.post("/auth/signup", {"email": "m@example.com", "display_name": "M"}),
               422, "validation_failed")
    ctx.expect("login_missing_email", ctx.svc.post("/auth/login", {"password": PASSWORD}), 422, "validation_failed")


@probe("P_AUTH", ["R1.61", "R1.75"])
def p_auth(ctx):
    ctx.reset()
    for m, p in AUTH_PATHS:
        body = {"domain": "probe-alpha.test"} if p == "/dossiers" and m == "POST" else None
        for name, hdr in [("none", {}), ("bad", {"Authorization": "Bearer nope-not-a-token"}),
                          ("basic", {"Authorization": "Basic YWRhOmNvcnJlY3QgaG9yc2U="}),
                          ("empty_bearer", {"Authorization": "Bearer "})]:
            r = ctx.svc.req(m, p, body=body, headers=dict(hdr, **({"Idempotency-Key": new_key()} if m == "POST" else {})))
            ctx.expect(f"{m} {p} {name}", r, 401, "unauthenticated")
        if m == "POST":
            r = ctx.svc.req(m, p, body=body)
            ctx.expect(f"P_AUTH_ORDER {m} {p} no token no key", r, 401, "unauthenticated")


@probe("P_SIGNUP_LOGIN", ["R1.68-R1.74", "R1.77"])
def p_signup(ctx):
    ctx.reset()
    s = ctx.svc
    ok = lambda e, pw=PASSWORD, n="N": s.post("/auth/signup", {"email": e, "password": pw, "display_name": n})
    ctx.expect("taken_409", ok("ada@example.com"), 409, "email_taken")
    ctx.expect("pw7_422", ok("p7@example.com", "1234567"), 422, "validation_failed")
    ctx.check("pw8_201", ok("p8@example.com", "12345678").status == 201)
    ctx.expect("pw7_unicode_422", ok("pu@example.com", "ééééééé"), 422, "validation_failed")
    ctx.check("pw8_unicode_201", ok("pv@example.com", "éééééééé").status == 201)
    for i, e in enumerate(["ada", "ada@", "@example.com", ""]):
        ctx.expect(f"email_bad_{i}", ok(e), 422, "validation_failed")
    ctx.expect("name_empty", ok("ne@example.com", n=""), 422, "validation_failed")
    ctx.expect("name_101", ok("n101@example.com", n="x" * 101), 422, "validation_failed")
    ctx.check("name_100", ok("n100@example.com", n="x" * 100).status == 201)
    ctx.expect("wrong_pw", s.post("/auth/login", {"email": "ada@example.com", "password": "wrong horse"}),
               401, "unauthenticated")
    ctx.expect("unknown_email", s.post("/auth/login", {"email": "nobody@example.com", "password": PASSWORD}),
               401, "unauthenticated")
    t1 = ctx.login("ada@example.com")
    t2 = ctx.login("ada@example.com")
    ctx.check("two_tokens_valid", s.get("/dossiers", token=t1).status == 200 and s.get("/dossiers", token=t2).status == 200)
    r = ok("new@example.com")
    ctx.check("signup_token_works", r.status == 201 and s.get("/dossiers", token=r.json["token"]).status == 200)
    ctx.check("signup_then_login", s.post("/auth/login", {"email": "new@example.com", "password": PASSWORD}).status == 200)


@probe("P_TOKEN_CLOCK", ["R1.76"])
def p_token_clock(ctx):
    tok = ctx.reset()
    ctx.check("clock_far", ctx.clock("2031-01-01T00:00:00+00:00").status == 204)
    ctx.check("token_still_valid", ctx.svc.get("/dossiers", token=tok).status == 200)


@probe("P_NOT_FOUND", ["R1.62", "R1.108"])
def p_not_found(ctx):
    tok = ctx.reset()
    ctx.expect("get", ctx.get(tok, "nope.test"), 404, "not_found")
    k = new_key()
    ctx.expect("refresh", ctx.refresh(tok, "nope.test", key=k), 404, "not_found")
    ctx.create(tok, "probe-gamma.test")
    r = ctx.refresh(tok, "probe-gamma.test", key=new_key())
    ctx.check("refresh_existing_202", r.status == 202, repr(r))
    ctx.wait(tok, "probe-gamma.test")


@probe("P_QUERY_INT", ["R1.64", "R1.66"])
def p_query_int(ctx):
    tok = ctx.reset()
    g = lambda qs: ctx.svc.get(f"/dossiers?{qs}", token=tok)
    for v in ["1e9", "4.0", "%2B4", "-1", "0", "201", "abc", "%204", "0x10", "1_0"]:
        ctx.expect(f"limit={v}", g(f"limit={v}"), 422, "validation_failed")
    for v in ["-1", "1e2", "2.0", "%2B1", "x"]:
        ctx.expect(f"offset={v}", g(f"offset={v}"), 422, "validation_failed")
    for v in ["1", "200", "50", "04"]:
        ctx.check(f"limit={v} ok", g(f"limit={v}").status == 200)
    for v in ["0", "999999"]:
        r = g(f"offset={v}")
        ctx.check(f"offset={v} ok", r.status == 200 and r.json.get("dossiers") == [], repr(r))


@probe("P_LIST", ["R1.109", "R1.110", "R1.111"])
def p_list(ctx):
    tok = ctx.reset()
    doms = ["probe-zeta.test", "probe-alpha.test", "probe-gamma.test"]
    for d in doms:
        ctx.create(tok, d)
    docs = {d: ctx.wait(tok, d)[0] for d in doms}
    r = ctx.svc.get("/dossiers", token=tok)
    ctx.check("200", r.status == 200 and isinstance(r.json.get("dossiers"), list) and r.json.get("has_more") is False, repr(r))
    items = r.json["dossiers"]
    ctx.check("order", [x["domain"] for x in items] == sorted(doms), repr([x["domain"] for x in items]))
    for x in items:
        d = docs[x["domain"]]
        ctx.check(f"{x['domain']}.keys", set(x) == {"dossier_id", "domain", "state", "legal_name",
                                                     "researched_at", "spent_units"}, repr(sorted(x)))
        ctx.check(f"{x['domain']}.values", x.get("dossier_id") == d["dossier_id"] and x.get("state") == d["state"]
                  and x.get("legal_name") == d["fields"]["legal_name"]["value"]
                  and x.get("researched_at") == d["researched_at"] and x.get("spent_units") == d["spent_units"], repr(x))
    f = lambda qq: [x["domain"] for x in ctx.svc.get(f"/dossiers?q={q(qq)}", token=tok).json["dossiers"]]
    ctx.check("q_domain_ci", f("ALPHA") == ["probe-alpha.test"], repr(f("ALPHA")))
    ctx.check("q_legal_name", f("holdings, INC") == ["probe-alpha.test"], repr(f("holdings, INC")))
    ctx.check("q_legal_name2", f("zeta as") == ["probe-zeta.test"], repr(f("zeta as")))
    ctx.check("q_empty_all", f("") == sorted(doms), repr(f("")))
    ctx.check("q_none", f("no-such-thing") == [], repr(f("no-such-thing")))
    ctx.check("q_dot", f(".test") == sorted(doms))
    r = ctx.svc.get("/dossiers?limit=1&offset=1", token=tok).json
    ctx.check("page_mid", [x["domain"] for x in r["dossiers"]] == ["probe-gamma.test"] and r["has_more"] is True, repr(r))
    r = ctx.svc.get("/dossiers?limit=2&offset=1", token=tok).json
    ctx.check("page_exact_end", len(r["dossiers"]) == 2 and r["has_more"] is False, repr(r))


@probe("P_LIST_PAGE", ["R1.112", "R1.111"])
def p_list_page(ctx):
    tok = ctx.reset()
    ctx.mock.all_faults("error")
    doms = [f"pg-{i:03d}.test" for i in range(205)]
    errs = []

    def mk(chunk):
        for d in chunk:
            r = ctx.create(tok, d)
            if r.status != 202:
                errs.append((d, r.status))
    th = [threading.Thread(target=mk, args=(doms[i::8],)) for i in range(8)]
    [t.start() for t in th]
    [t.join() for t in th]
    ctx.check("created_205", not errs, repr(errs[:3]))
    g = lambda qs: ctx.svc.get(f"/dossiers{qs}", token=tok).json
    r = g("")
    ctx.check("default_limit_50", len(r["dossiers"]) == 50 and r["has_more"] is True
              and [x["domain"] for x in r["dossiers"]] == doms[:50], f"{len(r['dossiers'])} {r['has_more']}")
    r = g("?limit=200")
    ctx.check("limit_200", len(r["dossiers"]) == 200 and r["has_more"] is True)
    r = g("?limit=200&offset=200")
    ctx.check("tail", [x["domain"] for x in r["dossiers"]] == doms[200:] and r["has_more"] is False, repr(r)[:200])
    r = g("?limit=5&offset=200")
    ctx.check("exact_end_has_more_false", len(r["dossiers"]) == 5 and r["has_more"] is False)
    r = g("?limit=4&offset=200")
    ctx.check("one_left_has_more_true", len(r["dossiers"]) == 4 and r["has_more"] is True)
    r = g("?offset=205")
    ctx.check("past_end", r["dossiers"] == [] and r["has_more"] is False)
    r = g("?q=pg-1&limit=200")
    ctx.check("q_and_page", [x["domain"] for x in r["dossiers"]] == [d for d in doms if "pg-1" in d])
    ctx.mock.all_faults("none")


@probe("P_CONC50", ["R1.13", "R1.67"])
def p_conc50(ctx):
    tok = ctx.reset()
    ctx.create(tok, "probe-gamma.test")
    out, lock = [], threading.Lock()

    def one(i):
        try:
            if i % 5 == 0:
                r = ctx.create(tok, f"c50-{i}.test")
            elif i % 5 == 1:
                r = ctx.svc.get("/dossiers?limit=10", token=tok)
            elif i % 5 == 2:
                r = ctx.get(tok, "probe-gamma.test")
            elif i % 5 == 3:
                r = ctx.svc.post("/auth/login", {"email": "bob@example.com", "password": PASSWORD})
            else:
                r = ctx.create(tok, "probe-gamma.test")
            with lock:
                out.append((i, r.status, r.elapsed))
        except Exception as e:  # noqa: BLE001
            with lock:
                out.append((i, repr(e), 99))
    th = [threading.Thread(target=one, args=(i,)) for i in range(50)]
    [t.start() for t in th]
    [t.join() for t in th]
    bad = [o for o in out if not isinstance(o[1], int) or o[1] >= 500 or o[2] > 5.0]
    ctx.check("50_in_flight_ok", len(out) == 50 and not bad, repr(bad[:5]))
    for i in range(0, 50, 5):
        ctx.wait(tok, f"c50-{i}.test", timeout=60)


@probe("P_NO_CALLS", ["R1.18", "R1.96"])
def p_no_calls(ctx):
    tok = ctx.reset()
    k = new_key()
    ctx.create(tok, "probe-gamma.test", key=k)
    ctx.wait(tok, "probe-gamma.test")
    time.sleep(0.5)
    n0 = len(ctx.mock.log())
    s = ctx.svc
    s.get("/health")
    ctx.get(tok, "probe-gamma.test")
    s.get("/dossiers", token=tok)
    s.get("/dossiers?q=gamma", token=tok)
    s.post("/auth/login", {"email": "ada@example.com", "password": PASSWORD})
    s.post("/auth/signup", {"email": "nc@example.com", "password": PASSWORD, "display_name": "NC"})
    ctx.clock("2026-03-01T10:00:00+00:00")
    s.get("/_test/export")
    r = ctx.create(tok, "probe-gamma.test", key=k)            # replay
    ctx.check("replay_200", r.status == 200, repr(r))
    r = ctx.create(tok, "probe-gamma.test")                    # existing dossier
    ctx.check("existing_200", r.status == 200, repr(r))
    time.sleep(1.0)
    n1 = len(ctx.mock.log())
    ctx.check("no_provider_calls", n1 == n0, f"{n1 - n0} provider calls from non-build requests")


# ---------------------------------------------------------------- idempotency
@probe("P_IDEM", ["R1.60", "R1.65", "R1.79-R1.90"])
def p_idem(ctx):
    ada = ctx.reset()
    bob = ctx.login("bob@example.com")
    s = ctx.svc
    D = "probe-gamma.test"
    # missing / empty / length
    ctx.expect("P_IDEM_MISSING.create", s.post("/dossiers", {"domain": D}, token=ada), 400, "missing_idempotency_key")
    ctx.expect("P_IDEM_MISSING.create_empty", s.post("/dossiers", {"domain": D}, token=ada,
                                                     headers={"Idempotency-Key": ""}), 400, "missing_idempotency_key")
    ctx.expect("P_IDEM_MISSING.refresh", s.post(f"/dossiers/{D}/refresh", token=ada), 400, "missing_idempotency_key")
    ctx.expect("P_IDEM_LEN.256", s.post("/dossiers", {"domain": D}, token=ada, key="k" * 256), 422, "validation_failed")
    k255 = "x" * 250 + new_key()[-5:]
    k255 = k255[:255]
    r0 = s.post("/dossiers", {"domain": D}, token=ada, key=k255)
    ctx.check("P_IDEM_LEN.255_ok", r0.status == 202, repr(r0))
    # replay identical, even after dossier changed
    rep = s.post("/dossiers", {"domain": D}, token=ada, key=k255)
    ctx.check("P_IDEM_REPLAY.200_same", rep.status == 200 and rep.json == r0.json, repr(rep))
    ctx.wait(ada, D)
    n0 = len(ctx.mock.log())
    rep = s.post("/dossiers", {"domain": D}, token=ada, key=k255)
    ctx.check("P_IDEM_REPLAY.after_ready_original", rep.status == 200 and rep.json == r0.json
              and rep.json.get("state") == "building", repr(rep))
    time.sleep(0.5)
    ctx.check("P_IDEM_REPLAY.no_calls", len(ctx.mock.log()) == n0)
    # same body as a JSON value
    rep = s.post("/dossiers", raw='{ "x": 1,\n "domain" :"probe-gamma.test" , "y": {"z": [1]} }', token=ada, key=k255)
    ctx.check("P_IDEM_SAMEBODY.unknown_fields_ws", rep.status == 200 and rep.json == r0.json, repr(rep))
    # different body
    ctx.expect("P_IDEM_REUSE.other_domain", s.post("/dossiers", {"domain": "probe-zeta.test"}, token=ada, key=k255),
               409, "idempotency_key_reuse")
    ctx.expect("P_IDEM_CASE.body_case", s.post("/dossiers", {"domain": "Probe-Gamma.test"}, token=ada, key=k255),
               409, "idempotency_key_reuse")
    # claimed key before validation
    ctx.expect("P_IDEM_BEFORE_VALID.missing_domain", s.post("/dossiers", {}, token=ada, key=k255),
               409, "idempotency_key_reuse")
    ctx.expect("P_IDEM_BEFORE_VALID.invalid_domain", s.post("/dossiers", {"domain": "a_b"}, token=ada, key=k255),
               409, "idempotency_key_reuse")
    ctx.expect("P_IDEM_BEFORE_VALID.unparseable_400", s.post("/dossiers", raw="{", token=ada, key=k255),
               400, "malformed_request")
    ctx.expect("P_IDEM_BEFORE_VALID.no_token_401", s.post("/dossiers", {"domain": D}, key=k255), 401, "unauthenticated")
    # per user scope
    r = s.post("/dossiers", {"domain": "probe-zeta.test"}, token=bob, key=k255)
    ctx.check("P_IDEM_SCOPE.other_user_same_key", r.status == 202 and r.json.get("domain") == "probe-zeta.test", repr(r))
    # same key on a different path is a new request
    r = s.post(f"/dossiers/{D}/refresh", token=ada, key=k255)
    ctx.check("P_IDEM_PATH.refresh_with_create_key", r.status == 202, repr(r))
    ctx.wait(ada, D)
    rr = s.post(f"/dossiers/{D}/refresh", token=ada, key=k255)
    ctx.check("P_IDEM_PATH.refresh_replay", rr.status == 200 and rr.json == r.json, repr(rr))
    r2 = s.post("/dossiers/Probe-Gamma.test/refresh", token=ada, key=k255)
    ctx.check("P_IDEM_CASE.path_case_new_request", r2.status == 202, repr(r2))
    ctx.wait(ada, D)
    # refresh body ignored
    k2 = new_key()
    r = s.post(f"/dossiers/{D}/refresh", {"a": 1}, token=ada, key=k2)
    ctx.check("P_IDEM_REFRESH_BODY.first", r.status == 202, repr(r))
    rr = s.post(f"/dossiers/{D}/refresh", {"b": 2}, token=ada, key=k2)
    ctx.check("P_IDEM_REFRESH_BODY.replay_other_body", rr.status == 200 and rr.json == r.json, repr(rr))
    rr = s.post(f"/dossiers/{D}/refresh", raw="not json at all", token=ada, key=k2)
    ctx.check("P_IDEM_REFRESH_BODY.replay_garbage_body", rr.status == 200 and rr.json == r.json, repr(rr))
    ctx.wait(ada, D)
    # key after 4xx is a first use
    k3 = new_key()
    ctx.expect("P_IDEM_AFTER_4XX.invalid", s.post("/dossiers", {"domain": "bad_domain"}, token=ada, key=k3),
               422, "validation_failed")
    r = s.post("/dossiers", {"domain": "probe-alpha.test"}, token=ada, key=k3)
    ctx.check("P_IDEM_AFTER_4XX.reuse_ok", r.status == 202, repr(r))
    k4 = new_key()
    ctx.expect("P_IDEM_AFTER_4XX.refresh_404", s.post("/dossiers/probe-eta.test/refresh", token=ada, key=k4),
               404, "not_found")
    ctx.create(ada, "probe-eta.test")
    ctx.wait(ada, "probe-eta.test")
    r = s.post("/dossiers/probe-eta.test/refresh", token=ada, key=k4)
    ctx.check("P_IDEM_AFTER_4XX.refresh_reuse", r.status == 202, repr(r))
    # 200 (existing dossier) responses are replayed as stored
    k5 = new_key()
    r = s.post("/dossiers", {"domain": D}, token=ada, key=k5)
    ctx.check("P_IDEM_REPLAY.existing_200", r.status == 200, repr(r))
    rr = s.post("/dossiers", {"domain": D}, token=ada, key=k5)
    ctx.check("P_IDEM_REPLAY.existing_replay", rr.status == 200 and rr.json == r.json, repr(rr))
    for d in ("probe-alpha.test", "probe-zeta.test", "probe-eta.test", D):
        ctx.wait(ada, d)


@probe("P_IDEM_CONC", ["R1.88", "R1.99"])
def p_idem_conc(ctx):
    tok = ctx.reset()
    k = new_key()
    res, lock = [], threading.Lock()

    def go():
        r = ctx.svc.post("/dossiers", {"domain": "probe-zeta.test"}, token=tok, key=k)
        with lock:
            res.append(r)
    th = [threading.Thread(target=go) for _ in range(12)]
    [t.start() for t in th]
    [t.join() for t in th]
    st = sorted(r.status for r in res)
    ctx.check("one_202_rest_200", st == [200] * 11 + [202], repr(st))
    bodies = {repr(sorted(r.json.items())) for r in res if r.json}
    ctx.check("same_body", len(bodies) == 1, repr(bodies))
    # different keys, same domain
    res.clear()

    def go2():
        r = ctx.svc.post("/dossiers", {"domain": "probe-alpha.test"}, token=tok, key=new_key())
        with lock:
            res.append(r)
    seq0 = ctx.mock.log()[-1]["seq"] if ctx.mock.log() else 0
    th = [threading.Thread(target=go2) for _ in range(12)]
    [t.start() for t in th]
    [t.join() for t in th]
    st = sorted(r.status for r in res)
    ctx.check("P_CREATE_CONC.one_202", st == [200] * 11 + [202], repr(st))
    ids = {r.json.get("dossier_id") for r in res if r.json}
    ctx.check("P_CREATE_CONC.one_id", len(ids) == 1, repr(ids))
    ctx.wait(tok, "probe-alpha.test")
    ctx.wait(tok, "probe-zeta.test")
    time.sleep(0.5)
    dom = [e for e in ctx.mock.log() if e["seq"] > seq0 and e.get("method") == "search"
           and e.get("status") == 200 and e.get("query") == "probe-alpha.test"]
    ctx.check("P_CREATE_CONC.one_build", len(dom) == 1, f"{len(dom)} builds")
    lst = ctx.svc.get("/dossiers", token=tok).json["dossiers"]
    ctx.check("two_dossiers", [x["domain"] for x in lst] == ["probe-alpha.test", "probe-zeta.test"], repr(lst))


@probe("P_CREATE", ["R1.97", "R1.98"])
def p_create(ctx):
    tok = ctx.reset()
    r = ctx.create(tok, "probe-gamma.test")
    ctx.check("202_body", r.status == 202 and set(r.json) == {"dossier_id", "domain", "state"}
              and r.json["state"] == "building" and r.json["domain"] == "probe-gamma.test", repr(r))
    g = ctx.get(tok, "probe-gamma.test").json
    ctx.check("get_building_all_unknown", g["state"] in ("building", "ready") and (
        g["state"] == "ready" or all(g["fields"][f]["value"] is None for f in g["fields"])), repr(g)[:300])
    ctx.check("get_building_researched_null", g["state"] == "ready" or g["researched_at"] is None)
    doc, _ = ctx.wait(tok, "probe-gamma.test")
    n0 = len(ctx.mock.log())
    r2 = ctx.create(tok, "probe-gamma.test")
    ctx.check("existing_200", r2.status == 200 and r2.json == {"dossier_id": doc["dossier_id"],
                                                               "domain": "probe-gamma.test", "state": "ready"}, repr(r2))
    time.sleep(0.5)
    ctx.check("existing_no_build", len(ctx.mock.log()) == n0)
    ctx.check("ts_fmt", bool(RFC3339.match(doc["researched_at"] or "")), repr(doc["researched_at"]))
    ctx.check("error_shape_helper", is_error(ctx.get(tok, "zzz.test"), "not_found"))

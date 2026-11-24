#!/usr/bin/env python3
"""Stage 1 cost measurement. Stdlib only. Needs a running mock (with MOCK_ADMIN_TOKEN) and service.

  measure.py --service http://localhost:8000 --mock http://localhost:8080 \
             --admin-token $MOCK_ADMIN_TOKEN --corpus <corpus/sample dir> \
             [--domains 8] [--baseline] [--out report.json]

Fixed workload: the corpus company files, sorted by name, first N (default all), epoch 0,
weather off, no faults, one build per domain in that order. Same inputs every run.
Spend = sum of `cost` in the mock's own call log, reset before each build.

Correctness (never reads key.json): oracle = probes/expected2.py. A field is correct when known with a
value in allowed[f] AND every cited excerpt is a whitespace-normalised substring of a text the mock
served in this build, or when unknown and not required[f]. Also reports spent_units vs log cost and
uncited_units (units of calls whose served text yielded no cited excerpt: savings candidates).

Stage 4: counts seven fields (six + executives, probes/expected3.py oracle), reports repeated_url_units
(units spent re-extracting a URL already served in the same build), and --batch (see batch()).
"""
import argparse, glob, json, os, re, sys, time, urllib.request, urllib.error

FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]
CAP = 80


def http(method, url, body=None, headers=None, timeout=330):
    data = json.dumps(body).encode() if body is not None else None
    h = {"Content-Type": "application/json"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, raw.decode("utf8", "replace")


class Mock:
    def __init__(self, base, token):
        self.base, self.h = base.rstrip("/"), {"X-Mock-Admin": token}

    def reset(self, epoch=0):
        http("POST", self.base + "/_mock/reset", {"epoch": epoch}, self.h)

    def log(self):
        return http("GET", self.base + "/_mock/log", None, self.h)[1]["calls"]


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip().lower()


def spend_of(calls):
    return sum(c.get("cost", 0) for c in calls)


def served_texts(calls):
    out = []
    for c in calls:
        for s in c.get("served") or []:
            out.append(norm(s.get("text", "")))
    return out


def cites_of(f):
    return [c.get("excerpt", "") for c in (f.get("citations") or []) if isinstance(c, dict)]


def is_known(f):
    return isinstance(f, dict) and f.get("status") in ("known", "contested") and f.get("value") is not None


def build_and_wait(service, tok, domain, refresh=False, limit=300):
    path = f"/dossiers/{domain}/refresh" if refresh else "/dossiers"
    hdr = {"Authorization": f"Bearer {tok}", "Idempotency-Key": f"cost-{domain}-{time.time_ns()}"}
    t0 = time.time()
    code, doc = http("POST", service + path, None if refresh else {"domain": domain}, hdr)
    while time.time() < t0 + limit:
        code2, doc2 = http("GET", f"{service}/dossiers/{domain}", None, {"Authorization": f"Bearer {tok}"})
        if code2 == 200 and isinstance(doc2, dict) and doc2.get("state") in ("ready", "failed"):
            return time.time() - t0, doc2["state"], doc2
        time.sleep(0.2)
    return time.time() - t0, "timeout", doc


def measure(args):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probes"))
    from expected import load_corpus
    from expected2 import expected_candidates, rank_key, same_value
    from lib import FIXTURE
    corpus = load_corpus(args.corpus)
    mock = Mock(args.mock, args.admin_token)
    domains = sorted(d for d in corpus)
    domains = domains[: args.domains] if args.domains else domains
    mock.reset(0)
    c, _ = http("POST", args.service + "/_test/reset", FIXTURE)
    c, lg = http("POST", args.service + "/auth/login",
                 {"email": FIXTURE["users"][0]["email"], "password": FIXTURE["users"][0]["password"]})
    tok = lg["token"]
    rows, tot = [], dict(spend=0, produced=0, correct=0, bad_cite=0, cap_breaches=0, builds=0,
                         uncited_units=0, spent_units_mismatch=0, failed_builds=0,
                         repeated_url_units=0, render_units=0, refused_429=0, known_correct=0, browser_units=0)
    for d in domains:
        mock.reset(0)
        if args.weather:
            http("POST", args.mock.rstrip("/") + "/_mock/weather", {"on": True}, mock.h)
        secs, st, doc = build_and_wait(args.service, tok, d)
        calls = mock.log()
        spend = spend_of(calls)
        texts = served_texts(calls)
        e = expected_candidates(corpus, d, 0)
        fields = (doc or {}).get("fields", {}) if isinstance(doc, dict) else {}
        prod = corr = badc = 0
        per, cited = {}, []
        for name in FIELDS:
            f = fields.get(name)
            req, allowed = e[name]["required"], e[name]["allowed"]
            pool = {k: dict(i, provider="nimble") for k, i in req.items()}
            for cd in ((f or {}).get("candidates") or []):
                k = (cd["url"], cd["value"].strip() if isinstance(cd["value"], str) else cd["value"])
                if k in allowed:
                    pool[k] = dict(allowed[k], provider=cd["provider"])
            top = sorted(pool.values(), key=rank_key)[0]["value"] if pool else None
            if not is_known(f):
                ok = st == "ready" and not pool
                corr += ok
                per[name] = "unknown_ok" if ok else "unknown_but_required"
                continue
            prod += 1
            ex = [x for x in cites_of(f) if x] or [cd.get("excerpt", "") for cd in (f.get("candidates") or []) if cd.get("excerpt")]
            cited += [norm(x) for x in ex]
            cite_ok = bool(ex) and all(any(norm(x) in t for t in texts) for x in ex)
            val_ok = top is not None and same_value(f["value"], top)
            badc += not cite_ok
            corr += cite_ok and val_ok
            per[name] = "ok" if (cite_ok and val_ok) else ("bad_citation" if not cite_ok else "wrong_value")
        # executives (stage 3): value = members of the selected cfo/coo/cto, unknown when none
        from expected3 import candidates3, selected_state
        sel = selected_state(candidates3(corpus, d, 0))["executives"][0]
        ef = fields.get("executives")
        if not is_known(ef):
            ok = st == "ready" and sel is None
            corr += ok
            per["executives"] = "unknown_ok" if ok else "unknown_but_required"
        else:
            prod += 1
            ex = [x for x in cites_of(ef) if x] or [cd.get("excerpt", "") for cd in (ef.get("candidates") or []) if cd.get("excerpt")]
            cited += [norm(x) for x in ex]
            cite_ok = bool(ex) and all(any(norm(x) in t for t in texts) for x in ex)
            val_ok = ef.get("value") == sel
            badc += not cite_ok
            corr += cite_ok and val_ok
            per["executives"] = "ok" if (cite_ok and val_ok) else ("bad_citation" if not cite_ok else "wrong_value")
        # repeated URLs: units spent re-requesting a URL already served in this build
        seen_u, rep_units = set(), 0
        for c in calls:
            if c.get("method") == "extract" and c.get("cost", 0):
                per_url = c["cost"] / max(1, len(c.get("urls") or [1]))
                for u in c.get("urls") or []:
                    rep_units += per_url if u in seen_u else 0
                    seen_u.add(u)
            for sv in c.get("served") or []:
                seen_u.add(sv.get("url"))
        by, uncited = {}, 0
        for c in calls:
            k = f"{c['provider']}.{c['method']}" + (f".{c['depth']}" if c.get("depth") else "")
            x = by.setdefault(k, {"n": 0, "units": 0, "refused": 0})
            x["n"] += 1; x["units"] += c.get("cost", 0); x["refused"] += c.get("status", 200) >= 400
            if c.get("cost", 0) and not any(ct in norm(s.get("text", "")) for ct in cited for s in (c.get("served") or [])):
                uncited += c["cost"]
        render_units = sum(c.get("cost", 0) for c in calls if c.get("provider") == "nimble" and c.get("method") == "extract" and c.get("cost", 0) > len(c.get("urls") or []))
        browser_units = sum(c.get("cost", 0) for c in calls if c.get("provider") in ("kernel", "browserbase"))
        n429 = sum(1 for c in calls if c.get("status") == 429)
        known_ok = sum(1 for v in per.values() if v == "ok")
        mism = isinstance(doc, dict) and doc.get("spent_units") != spend
        rows.append(dict(domain=d, state=st, secs=round(secs, 2), spend=spend, spent_units=(doc or {}).get("spent_units"),
                         budget_share=round(spend / CAP, 3), produced=prod, correct=corr, bad_citations=badc,
                         uncited_units=uncited, repeated_url_units=round(rep_units, 1), render_units=render_units, browser_units=browser_units, refused_429=n429, fields=per, calls=by))
        tot["spend"] += spend; tot["produced"] += prod; tot["correct"] += corr; tot["bad_cite"] += badc
        tot["cap_breaches"] += spend > CAP; tot["builds"] += 1; tot["uncited_units"] += uncited
        tot["repeated_url_units"] += rep_units; tot["render_units"] += render_units; tot["browser_units"] += browser_units; tot["refused_429"] += n429; tot["known_correct"] += known_ok
        tot["spent_units_mismatch"] += bool(mism); tot["failed_builds"] += st != "ready"
        print(f"{d}: {st} {secs:.1f}s spend={spend}/{CAP} produced={prod} correct={corr} uncited_units={uncited}", file=sys.stderr)
    tot["spend_per_correct"] = round(tot["spend"] / tot["correct"], 3) if tot["correct"] else None
    tot["spend_per_known_correct"] = round(tot["spend"] / tot["known_correct"], 3) if tot["known_correct"] else None
    tot["avg_budget_share"] = round(tot["spend"] / (CAP * tot["builds"]), 3) if tot["builds"] else None
    tot["oracle"] = "probes/expected2.py (stage-2 browser-text oracle; status known|contested count as produced) + citation substring check"
    return dict(service=rows, total=tot)


def batch(args):
    """One POST /batches over the first --domains companies with budget_units = --budget (default 80 x n).
    Reports batch spent_units vs the mock log, per-build cap, and spend per known field."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probes"))
    from expected import load_corpus
    from lib import FIXTURE
    corpus = load_corpus(args.corpus)
    domains = sorted(corpus)
    domains = domains[: args.domains] if args.domains else domains
    mock = Mock(args.mock, args.admin_token); mock.reset(0)
    http("POST", args.service + "/_test/reset", FIXTURE)
    c, lg = http("POST", args.service + "/auth/login", {"email": FIXTURE["users"][0]["email"], "password": FIXTURE["users"][0]["password"]})
    h = {"Authorization": f"Bearer {lg['token']}", "Idempotency-Key": f"batch-{time.time_ns()}"}
    budget = args.budget or CAP * len(domains)
    c, b = http("POST", args.service + "/batches", {"domains": domains, "budget_units": budget}, h)
    t0 = time.time()
    while isinstance(b, dict) and time.time() < t0 + 600:
        c2, b = http("GET", f"{args.service}/batches/{b['batch_id']}", None, {"Authorization": h["Authorization"]})
        if isinstance(b, dict) and b.get("state") == "done":
            break
        time.sleep(0.5)
    calls = mock.log(); spend = spend_of(calls)
    per = {}
    for d in domains:
        c3, doc = http("GET", f"{args.service}/dossiers/{d}", None, {"Authorization": h["Authorization"]})
        per[d] = doc.get("spent_units") if isinstance(doc, dict) else None
    return dict(batch=dict(budget_units=budget, batch_spent_units=(b or {}).get("spent_units"), mock_log_spend=spend,
                           sum_dossier_spent=sum(v or 0 for v in per.values()), max_build=max((v or 0) for v in per.values()),
                           over_budget=spend > budget, over_cap=any((v or 0) > CAP for v in per.values()),
                           secs=round(time.time() - t0, 1), per_dossier=per))


def find_urls(o, acc):
    if isinstance(o, dict):
        for k, v in o.items():
            if k == "url" and isinstance(v, str):
                acc.append(v)
            else:
                find_urls(v, acc)
    elif isinstance(o, list):
        for v in o:
            find_urls(v, acc)


def baseline(args):
    """Every available operation once per input: both providers x 3 depths, extract the first URL
    on both providers, one nimble research run. Uncapped; reports raw spend and field coverage."""
    mock = Mock(args.mock, args.admin_token)
    n, t = args.mock.rstrip("/") + "/nimble", args.mock.rstrip("/") + "/tavily"
    domains = [os.path.basename(p)[:-5] for p in sorted(glob.glob(os.path.join(args.corpus, "*.test.json")))]
    domains = domains[: args.domains] if args.domains else domains
    spend = 0; per = []
    for d in domains:
        mock.reset(0)
        urls = []
        for depth, extra in (("lite", {}), ("standard", {}), ("standard", {"full_content": True})):
            c, r = http("POST", n + "/v2/search", dict(query=d, search_depth=depth, max_results=10, **extra))
            find_urls(r, urls)
        for kw in ({}, {"search_depth": "advanced"}, {"search_depth": "advanced", "include_raw_content": True}):
            c, r = http("POST", t + "/search", dict(query=d, max_results=10, **kw))
            find_urls(r, urls)
        if urls:
            http("POST", n + "/v2/extract", {"url": urls[0]})
            http("POST", t + "/extract", {"urls": [urls[0]]})
        http("POST", n + "/v2/agents/runs", {"input": f"Research {d}: " + ", ".join(FIELDS),
             "output_schema": {"type": "object", "properties": {f: {"type": "string"} for f in FIELDS}}})
        calls = mock.log(); s = spend_of(calls); spend += s
        per.append(dict(domain=d, spend=s, calls=len(calls)))
    return dict(spend=spend, per_domain=per, avg_per_domain=round(spend / max(1, len(per)), 1),
                note="baseline is uncapped (exceeds 80/build by design); not a valid build")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--service"); ap.add_argument("--mock", required=True)
    ap.add_argument("--admin-token", default=os.environ.get("MOCK_ADMIN_TOKEN", ""))
    ap.add_argument("--corpus", required=True)
    ap.add_argument("--domains", type=int, default=0); ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--batch", action="store_true"); ap.add_argument("--budget", type=int, default=0)
    ap.add_argument("--out"); ap.add_argument("--weather", action="store_true", help="turn mock weather (429s) on for each build")
    a = ap.parse_args()
    rep = {}
    if a.baseline:
        rep["baseline"] = baseline(a)
    if a.service and a.batch:
        rep.update(batch(a))
    elif a.service:
        rep.update(measure(a))
    txt = json.dumps(rep, indent=2)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)
    t = rep.get("total", {})
    return 1 if t.get("cap_breaches") else 0


if __name__ == "__main__":
    sys.exit(main())

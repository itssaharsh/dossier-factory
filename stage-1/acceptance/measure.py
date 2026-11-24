#!/usr/bin/env python3
"""Stage 1 cost measurement. Stdlib only. Needs a running mock (with MOCK_ADMIN_TOKEN) and service.

  measure.py --service http://localhost:8000 --mock http://localhost:8080 \
             --admin-token $MOCK_ADMIN_TOKEN --corpus <corpus/sample dir> \
             [--expect expect.json] [--domains 8] [--baseline] [--out report.json]

Fixed workload: the corpus company files, sorted by name, first N (default all), epoch 0,
weather off, no faults, one build per domain in that order. Same inputs every run.
Spend = sum of `cost` in the mock's own call log, reset before each build.

Correctness (never reads key.json):
  * citation check (spec §3 rule 1): every cited excerpt must be a whitespace-normalised
    substring of some text the mock served in this build.
  * --expect FILE ({domain: {field: value|null}}, supplied by spec-analyst's probes): a field
    is correct when known with the expected value, or unknown when expected null; also requires
    its citations to pass.
  Without --expect, `correct` = known fields whose citations all verify (reported as proxy).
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
    """Tolerant extraction of excerpts from a field object."""
    for k in ("citations", "evidence", "sources", "excerpts"):
        v = f.get(k)
        if isinstance(v, list):
            res = []
            for c in v:
                if isinstance(c, dict):
                    res.append(c.get("excerpt") or c.get("snippet") or c.get("text") or "")
                elif isinstance(c, str):
                    res.append(c)
            return res
    return []


def is_known(f):
    if not isinstance(f, dict):
        return False
    st = f.get("status", f.get("state"))
    if isinstance(st, str):
        return st == "known"
    return f.get("value") is not None


def build_and_wait(service, domain, refresh=False, limit=300):
    path = f"/dossiers/{domain}/refresh" if refresh else "/dossiers"
    body = None if refresh else {"domain": domain}
    t0 = time.time()
    code, doc = http("POST", service + path, body)
    deadline = t0 + limit
    while time.time() < deadline:
        code2, doc2 = http("GET", f"{service}/dossiers/{domain}")
        if code2 == 200 and isinstance(doc2, dict):
            st = doc2.get("status") or (doc2.get("build") or {}).get("status")
            if st in ("ready", "failed"):
                return time.time() - t0, st, doc2
        time.sleep(0.25)
    return time.time() - t0, "timeout", doc


def measure(args):
    mock = Mock(args.mock, args.admin_token)
    domains = [os.path.basename(p)[:-5] for p in sorted(glob.glob(os.path.join(args.corpus, "*.test.json")))]
    domains = domains[: args.domains] if args.domains else domains
    expect = json.load(open(args.expect)) if args.expect else None
    rows, tot = [], dict(spend=0, produced=0, correct=0, bad_cite=0, cap_breaches=0, builds=0)
    for d in domains:
        mock.reset(0)
        secs, st, doc = build_and_wait(args.service, d)
        calls = mock.log()
        spend = spend_of(calls)
        texts = served_texts(calls)
        fields = (doc or {}).get("fields", {}) if isinstance(doc, dict) else {}
        prod = corr = badc = 0
        per = {}
        for name in FIELDS:
            f = fields.get(name)
            if not is_known(f):
                if expect is not None and (expect.get(d, {}).get(name) is None):
                    corr += 0  # unknown-when-null: correct but not "produced"
                per[name] = "unknown"
                continue
            prod += 1
            ex = cites_of(f)
            cite_ok = bool(ex) and all(any(norm(e) in t for t in texts) for e in ex if e)
            if not cite_ok:
                badc += 1
            ok = cite_ok
            if expect is not None:
                ok = ok and norm(str(f.get("value"))) == norm(str(expect.get(d, {}).get(name)))
            corr += ok
            per[name] = "ok" if ok else ("bad_citation" if not cite_ok else "wrong")
        by = {}
        for c in calls:
            k = f"{c['provider']}.{c['method']}" + (f".{c['depth']}" if c.get("depth") else "")
            e = by.setdefault(k, {"n": 0, "units": 0, "refused": 0})
            e["n"] += 1; e["units"] += c.get("cost", 0); e["refused"] += c.get("status", 200) >= 400
        rows.append(dict(domain=d, status=st, secs=round(secs, 2), spend=spend,
                         budget_share=round(spend / CAP, 3), produced=prod, correct=corr,
                         bad_citations=badc, fields=per, calls=by))
        tot["spend"] += spend; tot["produced"] += prod; tot["correct"] += corr
        tot["bad_cite"] += badc; tot["cap_breaches"] += spend > CAP; tot["builds"] += 1
        print(f"{d}: {st} {secs:.1f}s spend={spend}/{CAP} produced={prod} correct={corr}", file=sys.stderr)
    tot["spend_per_correct"] = round(tot["spend"] / tot["correct"], 3) if tot["correct"] else None
    tot["avg_budget_share"] = round(tot["spend"] / (CAP * tot["builds"]), 3) if tot["builds"] else None
    tot["oracle"] = "expect-file" if expect is not None else "proxy:citations-verified"
    return dict(service=rows, total=tot)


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
    ap.add_argument("--corpus", required=True); ap.add_argument("--expect")
    ap.add_argument("--domains", type=int, default=0); ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    rep = {}
    if a.baseline:
        rep["baseline"] = baseline(a)
    if a.service:
        rep.update(measure(a))
    txt = json.dumps(rep, indent=2)
    if a.out:
        open(a.out, "w").write(txt)
    print(txt)
    t = rep.get("total", {})
    return 1 if t.get("cap_breaches") else 0


if __name__ == "__main__":
    sys.exit(main())

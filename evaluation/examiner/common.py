"""Shared helpers for the black-box Dossier acceptance tests (standard library only).

Environment: SERVICE_URL, MOCK_URL, MOCK_ADMIN_TOKEN; optional DOSSIER_DOMAINS
(comma separated extra company domains to try when looking for a company in the
mock's corpus).
"""
import json
import os
import re
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone

SERVICE_URL = os.environ.get("SERVICE_URL", "http://localhost:8000").rstrip("/")
MOCK_URL = os.environ.get("MOCK_URL", "http://localhost:8080").rstrip("/")
MOCK_ADMIN_TOKEN = os.environ.get("MOCK_ADMIN_TOKEN", "local-admin")

T0 = "2026-03-01T09:00:00+00:00"
T1 = "2026-04-01T09:00:00+00:00"
PW = "correct horse"
USERS = [
    {"id": "u_ada", "email": "ada@example.com", "password": PW, "display_name": "Ada"},
    {"id": "u_bob", "email": "bob@example.com", "password": PW, "display_name": "Bob"},
]
SIX = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]
HEADCOUNTS = ["1-10", "11-50", "51-200", "201-500", "501-1000", "1001-5000", "5001-10000", "10001+"]
# Domains the specifications use as examples; the tests discover through the
# service whether the mock's corpus holds them.
CANDIDATE_DOMAINS = ["acme-robotics.test", "brightgear.test"] + [
    d.strip() for d in os.environ.get("DOSSIER_DOMAINS", "").split(",") if d.strip()
]
UNKNOWN_DOMAIN = "no-such-company-qq.test"
RFC3339_RE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)$")


# ----------------------------------------------------------------- http
class Resp:
    def __init__(self, status, raw, headers):
        self.status = status
        self.raw = raw
        self.headers = headers
        try:
            self.body = json.loads(raw) if raw else None
        except ValueError:
            self.body = None

    def __repr__(self):
        return "<Resp %s %s>" % (self.status, self.raw[:200])


def http(base, method, path, body=None, headers=None, raw=None, timeout=20):
    h = dict(headers or {})
    data = None
    if raw is not None:
        data = raw if isinstance(raw, bytes) else raw.encode()
        h.setdefault("Content-Type", "application/json")
    elif body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    elif method in ("POST", "PUT", "PATCH"):
        data = b""
    req = urllib.request.Request(base + path, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Resp(r.status, r.read().decode("utf-8", "replace"), dict(r.headers))
    except urllib.error.HTTPError as e:
        return Resp(e.code, e.read().decode("utf-8", "replace"), dict(e.headers))


def svc(method, path, body=None, token=None, key=None, headers=None, raw=None):
    h = dict(headers or {})
    if token:
        h["Authorization"] = "Bearer " + token
    if key is not None:
        h["Idempotency-Key"] = key
    return http(SERVICE_URL, method, path, body, h, raw)


def qs(**params):
    return "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


def new_key():
    return uuid.uuid4().hex


def parallel(fns, workers=8):
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(f) for f in fns]
        return [f.result() for f in futs]


# ----------------------------------------------------------------- mock
def mock(method, path, body=None):
    return http(MOCK_URL, method, path, body, {"X-Mock-Admin": MOCK_ADMIN_TOKEN})


def mock_reset(epoch=0):
    r = mock("POST", "/_mock/reset", {"epoch": epoch})
    assert r.status == 204, "mock reset failed: %r" % r


def mock_epoch(n):
    r = mock("POST", "/_mock/epoch", {"epoch": n})
    assert r.status == 204, r


def mock_log():
    r = mock("GET", "/_mock/log")
    assert r.status == 200, r
    return r.body["calls"]


FAULT_METHODS = {
    "nimble": ["search", "extract", "research"],
    "tavily": ["search", "extract"],
    "kernel": ["session"],
    "browserbase": ["session", "browse"],
}


def mock_fault(provider, methods, mode, seconds=None):
    body = {"provider": provider, "methods": methods, "mode": mode}
    if seconds is not None:
        body["seconds"] = seconds
    r = mock("POST", "/_mock/faults", body)
    assert r.status == 204, r


def fault_all(mode, providers=None, seconds=None):
    for p in providers or list(FAULT_METHODS):
        mock_fault(p, FAULT_METHODS[p], mode, seconds)


def wait_quiet(quiet=1.0, limit=60.0):
    """Wait until the mock's call log has not grown for `quiet` seconds."""
    end = time.time() + limit
    last = None
    since = time.time()
    while time.time() < end:
        n = len(mock_log())
        if n != last:
            last, since = n, time.time()
        elif time.time() - since >= quiet:
            return
        time.sleep(0.25)


def drain():
    """Clear mock faults, then wait for in-flight builds to stop calling."""
    mock_reset(0)
    wait_quiet(3.0, 90.0)


def cost_sum(log):
    return sum(c.get("cost", 0) for c in log)


def ok_domain_searches(log, domain):
    return [c for c in log if c["method"] == "search" and c["status"] == 200 and c["query"] == domain]


# ----------------------------------------------------------------- service
def reset(now=T0, users=None):
    r = svc("POST", "/_test/reset", {"now": now, "users": USERS if users is None else users})
    assert r.status == 204, "reset failed: %r" % r


def set_clock(now):
    r = svc("POST", "/_test/clock", {"now": now})
    assert r.status == 204, "clock failed: %r" % r


def login(email="ada@example.com", password=PW):
    r = svc("POST", "/auth/login", {"email": email, "password": password})
    assert r.status == 200, "login failed: %r" % r
    return r.body["token"]


def fresh(now=T0):
    reset(now)
    wait_quiet(1.0)
    mock_reset(0)
    return login("ada@example.com"), login("bob@example.com")


def post_dossier(tok, domain, key=None):
    return svc("POST", "/dossiers", {"domain": domain}, tok, key or new_key())


def refresh(tok, domain, key=None):
    return svc("POST", "/dossiers/%s/refresh" % domain, None, tok, key or new_key())


def get_dossier(tok, domain, **params):
    return svc("GET", "/dossiers/%s%s" % (domain, qs(**params) if params else ""), token=tok)


def wait_done(tok, domain, timeout=60.0):
    """Poll until the dossier is no longer building; return the dossier JSON."""
    end = time.time() + timeout
    while True:
        r = get_dossier(tok, domain)
        assert r.status == 200, r
        if r.body["state"] != "building":
            return r.body
        if time.time() > end:
            raise AssertionError("build of %s still running after %ss" % (domain, timeout))
        time.sleep(0.25)


def build(tok, domain, key=None):
    r = post_dossier(tok, domain, key)
    assert r.status in (200, 202), r
    return wait_done(tok, domain)


def wait_batch(tok, batch_id, timeout=90.0):
    end = time.time() + timeout
    while True:
        r = svc("GET", "/batches/" + batch_id, token=tok)
        assert r.status == 200, r
        if r.body["state"] != "running":
            return r.body
        if time.time() > end:
            raise AssertionError("batch still running")
        time.sleep(0.25)


# ----------------------------------------------------------------- parsing
def parse_ts(s):
    d = datetime.fromisoformat(s)
    assert d.tzinfo is not None, "timestamp without offset: %r" % s
    return d


def is_rfc3339(s):
    if not isinstance(s, str) or not RFC3339_RE.match(s):
        return False
    try:
        parse_ts(s)
        return True
    except (ValueError, AssertionError):
        return False


def norm_ws(s):
    return re.sub(r"\s+", " ", s).strip()


HEADER_RE = re.compile(r"^([A-Z][A-Za-z]*(?:-[A-Z][A-Za-z]*)*):[ \t]?(.*)$")


def split_header(text):
    """Return (header dict, prose) of a served text (stage-1 section 4, Pages)."""
    lines = text.split("\n")
    if not HEADER_RE.match(lines[0].rstrip("\r")):
        return {}, text
    header = {}
    i = 0
    while i < len(lines) and lines[i].strip() != "":
        m = HEADER_RE.match(lines[i].rstrip("\r"))
        if m:
            header[m.group(1)] = m.group(2).strip()
        i += 1
    return header, "\n".join(lines[i + 1:])


def served_index(log):
    idx = {}
    for c in log:
        for s in c.get("served") or []:
            idx.setdefault(s.get("url"), []).append((c["provider"], s.get("text") or ""))
    return idx


def excerpt_served(idx, url, excerpt, provider=None):
    """True when excerpt (whitespace runs collapsed) is in the served prose of url."""
    e = norm_ws(excerpt)
    for key in (url, None):
        for p, t in idx.get(key, []):
            if provider is not None and p != provider:
                continue
            if e in norm_ws(split_header(t)[1]):
                return True
    return False


def header_of(idx, url):
    for p, t in idx.get(url, []):
        h, _ = split_header(t)
        if h:
            return h
    return None


def norm_domain(d):
    d = d.strip().lower()
    if d.endswith("."):
        d = d[:-1]
    if d.startswith("www."):
        d = d[4:]
    return d


def company_name(domain):
    return domain.split(".")[0].replace("-", " ")


STATEMENT = {
    "legal_name": ["legal name", "registered name", "registered as", "registered company", "legal entity", "name of record"],
    "hq_city": ["headquartered in", "headquarters in", "head office in", "based in", "registered office in", "registered seat in"],
    "ceo": ["chief executive officer", "chief executive", "CEO"],
    "founded_year": ["founded", "founding", "established", "incorporated"],
    "headcount_range": ["employs", "employees", "staff", "people", "headcount", "workforce"],
    "funding_total": ["raised", "funding", "invested", "investment"],
    "cfo": ["chief financial officer", "CFO"],
    "coo": ["chief operating officer", "COO"],
    "cto": ["chief technology officer", "CTO"],
}
NEGATING = ["in talks to", "plans to", "planning to", "wants to", "expects to", "hopes to", "aims to",
            "seeking", "could", "would", "might", "reportedly", "rumoured", "former", "formerly",
            "will become", "not"]


def has_phrase(text, phrase):
    pat = r"(?<![^\W_])" + re.escape(phrase) + r"(?![^\W_])"
    return re.search(pat, text, re.I) is not None


def support_problems(field, value, excerpt, domain):
    """Necessary conditions of Appendix A.2 (rules 2, 3, 4 and the value text)."""
    probs = []
    if not (has_phrase(excerpt, domain) or has_phrase(excerpt, company_name(domain))):
        probs.append("does not name the company")
    if not any(has_phrase(excerpt, p) for p in STATEMENT[field]):
        probs.append("no statement phrase for " + field)
    neg = [p for p in NEGATING if has_phrase(excerpt, p)]
    if neg:
        probs.append("negating phrase %r" % neg)
    if field in ("legal_name", "hq_city", "ceo", "cfo", "coo", "cto"):
        if str(value) not in norm_ws(excerpt):
            probs.append("value %r not in excerpt" % (value,))
    if field == "founded_year" and str(value) not in excerpt:
        probs.append("year not in excerpt")
    return probs


# ----------------------------------------------------------------- selection rule (stage 2)
AUTHORITY = {"own": 0, "filing": 0, "news": 1, "aggregator": 2, None: 2}
PROVIDER_RANK = {"nimble": 0, "tavily": 1, "kernel": 2, "browserbase": 3}


def rank_key(c):
    pa = c.get("published_at")
    v = c["value"]
    return (
        AUTHORITY.get(c.get("kind"), 2),
        0 if pa else 1,
        -parse_ts(pa).timestamp() if pa else 0.0,
        c["url"],
        PROVIDER_RANK.get(c["provider"], 9),
        v if isinstance(v, int) else v.strip(),
    )


def distinct_values(cands):
    out = []
    for c in cands:
        if c["value"] not in out:
            out.append(c["value"])
    return out


def cite(c):
    return {"url": c["url"], "excerpt": c["excerpt"], "provider": c["provider"]}


# ----------------------------------------------------------------- discovery
_cache = {}


def scan_corpus():
    """Build each candidate domain once (epoch 0, clock T0); return {domain: dossier}."""
    if "scan" not in _cache:
        ada, _ = fresh()
        res = {}
        for d in CANDIDATE_DOMAINS:
            doc = build(ada, d)
            if doc["state"] != "ready":
                raise AssertionError("build of %s ended %s" % (d, doc["state"]))
            res[d] = doc
        _cache["scan"] = res
    return _cache["scan"]


def known_domain(min_known=2):
    best = None
    for d, doc in scan_corpus().items():
        n = sum(1 for f in SIX if doc["fields"][f]["status"] != "unknown")
        if n >= min_known and (best is None or n > best[0]):
            best = (n, d)
    return best[1] if best else None


def contested_domain():
    for d, doc in scan_corpus().items():
        if any(doc["fields"][f]["status"] == "contested" for f in SIX):
            return d
    return None


# ----------------------------------------------------------------- base class
class Base(unittest.TestCase):
    def setUp(self):
        self.ada, self.bob = fresh()

    def assertStatus(self, r, status):
        self.assertEqual(r.status, status, "unexpected response %r" % r)

    def assertError(self, r, status, code):
        self.assertEqual(r.status, status, "unexpected response %r" % r)
        self.assertIsInstance(r.body, dict, r.raw[:200])
        err = r.body.get("error")
        self.assertIsInstance(err, dict, r.raw[:200])
        self.assertEqual(err.get("code"), code, r.raw[:200])
        self.assertIsInstance(err.get("message"), str)

    def slow(self, seconds=2):
        """Make nimble and tavily answer slowly so that a build stays running."""
        fault_all("delay", ["nimble", "tavily"], seconds)
        self.addCleanup(drain)

    def post(self, domain, key=None, tok=None):
        return post_dossier(tok or self.ada, domain, key)

    def build(self, domain, tok=None):
        return build(tok or self.ada, domain)

    def check_timestamps(self, doc):
        if doc.get("researched_at") is not None:
            self.assertTrue(is_rfc3339(doc["researched_at"]), doc["researched_at"])

    def check_field_basic(self, name, f, statuses=("known", "unknown"), providers=("nimble", "tavily")):
        self.assertIsInstance(f, dict, name)
        for k in ("value", "status", "citations"):
            self.assertIn(k, f, name)
        self.assertIn(f["status"], statuses, name)
        if f["status"] == "unknown":
            self.assertIsNone(f["value"], name)
            self.assertEqual(f["citations"], [], name)
        else:
            self.assertIsNotNone(f["value"], name)
            self.assertGreaterEqual(len(f["citations"]), 1, name)
        for c in f["citations"]:
            self.assertEqual(set(c), {"url", "excerpt", "provider"}, name)
            self.assertIn(c["provider"], providers, name)
        v = f["value"]
        if v is None:
            return
        if name in ("legal_name", "hq_city", "ceo"):
            self.assertIsInstance(v, str)
            self.assertEqual(v, v.strip())
            self.assertTrue(v)
        elif name == "founded_year":
            self.assertIs(type(v), int)
        elif name == "headcount_range":
            self.assertIn(v, HEADCOUNTS)
        elif name == "funding_total":
            self.assertIs(type(v), int)
            self.assertGreaterEqual(v, 0)

    def check_citations_served(self, name, f, domain, idx):
        for c in f["citations"]:
            e = c["excerpt"]
            self.assertTrue(1 <= len(e) <= 500, "%s excerpt length %d" % (name, len(e)))
            self.assertTrue(
                excerpt_served(idx, c["url"], e, c["provider"]),
                "%s: excerpt not found in prose served by %s for %s: %r" % (name, c["provider"], c["url"], e),
            )
            if name in SIX and f["value"] is not None:
                self.assertEqual(support_problems(name, f["value"], e, domain), [], "%s %r" % (name, e))


# ----------------------------------------------------------------- stage 2+ invariants
CAND_KEYS = {"value", "url", "excerpt", "provider", "kind", "published_at", "retrieved_at", "selected"}
KINDS = ("own", "filing", "news", "aggregator")
ALL_PROVIDERS = ("nimble", "tavily", "kernel", "browserbase")


def check_selection(tc, name, f, retrieved_at=None):
    """Invariants of stage-2.md Candidates, The selection rule and Status for one of the six simple fields."""
    tc.assertIn("candidates", f, name)
    cands = f["candidates"]
    tc.assertIn(f["status"], ("known", "contested", "unknown"), name)
    if not cands:
        tc.assertEqual((f["value"], f["status"], f["citations"]), (None, "unknown", []), name)
        return
    seen = set()
    for c in cands:
        tc.assertTrue(CAND_KEYS <= set(c), "%s candidate keys %s" % (name, sorted(c)))
        tc.assertIn(c["provider"], ALL_PROVIDERS)
        tc.assertIn(c["kind"], KINDS)
        tc.assertTrue(c["published_at"] is None or is_rfc3339(c["published_at"]), c["published_at"])
        tc.assertTrue(is_rfc3339(c["retrieved_at"]), c["retrieved_at"])
        tc.assertIn(c["selected"], (True, False))
        tc.assertTrue(isinstance(c["selected"], bool))
        if retrieved_at is not None:
            tc.assertEqual(parse_ts(c["retrieved_at"]), parse_ts(retrieved_at), name)
        k = (json.dumps(c["value"]), c["url"])
        tc.assertNotIn(k, seen, "%s: two candidates for one value and page" % name)
        seen.add(k)
    keys = [rank_key(c) for c in cands]
    tc.assertEqual(keys, sorted(keys), "%s candidates are not in selection-rule order" % name)
    tc.assertEqual([c["selected"] for c in cands], [True] + [False] * (len(cands) - 1), name)
    tc.assertEqual(f["value"], cands[0]["value"], name)
    tc.assertEqual(f["citations"], [cite(c) for c in cands if c["value"] == f["value"]], name)
    tc.assertEqual(f["status"], "known" if len(distinct_values(cands)) == 1 else "contested", name)
    best = min(AUTHORITY.get(c["kind"], 2) for c in cands)
    tc.assertEqual(AUTHORITY.get(cands[0]["kind"], 2), best, name + ": a lower authority was selected")

"""Shared plumbing for the stage-1 black-box probes: HTTP client, mock-web admin, docker
helpers, probe registry and result bookkeeping. Standard library only."""
from __future__ import annotations

import http.client
import json
import os
import re
import subprocess
import threading
import time
import traceback
import urllib.parse
from datetime import datetime

ADMIN_TOKEN = "probe-admin"
T0 = "2026-03-01T09:00:00+00:00"
PASSWORD = "correct horse"
FIXTURE = {
    "now": T0,
    "users": [
        {"id": "u_ada", "email": "ada@example.com", "password": PASSWORD, "display_name": "Ada"},
        {"id": "u_bob", "email": "bob@example.com", "password": PASSWORD, "display_name": "Bob"},
    ],
}
RFC3339 = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$")


# ---------------------------------------------------------------- results
class Results:
    def __init__(self):
        self.lock = threading.Lock()
        self.rows = []          # (probe, check, ok, advisory, detail)
        self.fivexx = []        # (method, path, status)
        self.slow = []          # (method, path, seconds)

    def add(self, probe, check, ok, detail="", advisory=False):
        with self.lock:
            self.rows.append((probe, check, bool(ok), advisory, detail))
        tag = "PASS" if ok else ("WARN" if advisory else "FAIL")
        print(f"  {tag} {check}" + (f" :: {detail}" if detail and not ok else ""), flush=True)
        return ok


RESULTS = Results()


class ProbeAbort(Exception):
    pass


# ---------------------------------------------------------------- HTTP
class Resp:
    def __init__(self, status, headers, body, elapsed):
        self.status, self.headers, self.raw, self.elapsed = status, headers, body, elapsed
        self.text = body.decode("utf-8", "replace")
        try:
            self.json = json.loads(self.text) if self.text.strip() else None
        except ValueError:
            self.json = None

    def header(self, name):
        for k, v in self.headers:
            if k.lower() == name.lower():
                return v
        return None

    def __repr__(self):
        return f"<{self.status} {self.text[:300]}>"


class Http:
    def __init__(self, base: str):
        u = urllib.parse.urlparse(base)
        self.host, self.port = u.hostname, u.port

    def req(self, method, path, body=None, token=None, key=None, headers=None, raw=None,
            timeout=12.0, limit=5.0) -> Resp:
        h = {"Accept": "application/json"}
        data = None
        if raw is not None:
            data = raw if isinstance(raw, bytes) else raw.encode()
            h["Content-Type"] = "application/json"
        elif body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        if token is not None:
            h["Authorization"] = f"Bearer {token}"
        if key is not None:
            h["Idempotency-Key"] = key
        if headers:
            h.update(headers)
        t = time.monotonic()
        conn = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        try:
            conn.request(method, path, body=data, headers=h)
            r = conn.getresponse()
            resp = Resp(r.status, r.getheaders(), r.read(), time.monotonic() - t)
        except Exception as e:  # noqa: BLE001
            RESULTS.slow.append((method, path, f"no answer: {e!r}"))
            raise ProbeAbort(f"{method} {path}: no answer within {timeout}s ({e!r})")
        finally:
            conn.close()
        if resp.status >= 500:
            RESULTS.fivexx.append((method, path, resp.status))
        if resp.elapsed > limit:
            RESULTS.slow.append((method, path, round(resp.elapsed, 2)))
        return resp

    def get(self, path, **kw):
        return self.req("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.req("POST", path, body=body, **kw)


def q(s: str) -> str:
    return urllib.parse.quote(s, safe="")


# ---------------------------------------------------------------- mock web admin
class Mock:
    def __init__(self, base):
        self.http = Http(base)
        self.h = {"X-Mock-Admin": ADMIN_TOKEN}

    def _post(self, path, body):
        r = self.http.post(path, body, headers=self.h, timeout=20, limit=20)
        if r.status != 204:
            raise ProbeAbort(f"mock admin {path} -> {r.status} {r.text[:200]}")

    def reset(self, epoch=0):
        self._post("/_mock/reset", {"epoch": epoch})

    def epoch(self, n):
        self._post("/_mock/epoch", {"epoch": n})

    def fault(self, provider, methods, mode, seconds=None):
        b = {"provider": provider, "methods": methods, "mode": mode}
        if seconds is not None:
            b["seconds"] = seconds
        self._post("/_mock/faults", b)

    def all_faults(self, mode, seconds=None, providers=("nimble", "tavily")):
        for p in providers:
            self.fault(p, ["search", "extract", "research"] if p == "nimble" else ["search", "extract"],
                       mode, seconds)

    def log(self):
        r = self.http.get("/_mock/log", headers=self.h, timeout=20, limit=20)
        if r.status != 200:
            raise ProbeAbort(f"mock log -> {r.status}")
        return r.json["calls"]


# ---------------------------------------------------------------- docker
def sh(cmd, timeout=600, check=True):
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if check and p.returncode != 0:
        raise RuntimeError(f"{' '.join(cmd)} -> {p.returncode}\n{p.stdout[-2000:]}\n{p.stderr[-2000:]}")
    return p


def host_port(container, cport):
    out = sh(["docker", "port", container, f"{cport}/tcp"]).stdout.strip().splitlines()[0]
    return int(out.rsplit(":", 1)[1])


def wait_http(base, path="/health", timeout=60.0):
    """Seconds until GET path answers 200, or None."""
    h = Http(base)
    t = time.monotonic()
    while time.monotonic() - t < timeout:
        try:
            conn = http.client.HTTPConnection(h.host, h.port, timeout=2)
            conn.request("GET", path)
            r = conn.getresponse()
            body = r.read()
            conn.close()
            if r.status == 200:
                return time.monotonic() - t, body
        except Exception:  # noqa: BLE001
            pass
        time.sleep(0.25)
    return None, None


# ---------------------------------------------------------------- probe registry
PROBES = []


def probe(pid, reqs, advisory=False, group="main"):
    def deco(fn):
        PROBES.append({"id": pid, "reqs": reqs, "fn": fn, "advisory": advisory, "group": group})
        return fn
    return deco


class Ctx:
    """What a probe gets: the service under test, the mock and helpers."""

    def __init__(self, svc_base, mock, corpus, extra=None):
        self.svc = Http(svc_base)
        self.mock = mock
        self.corpus = corpus
        self.extra = extra or {}
        self.pid = "?"
        self.advisory = False
        self.failed = False

    # assertions --------------------------------------------------------
    def check(self, name, ok, detail=""):
        ok = RESULTS.add(self.pid, f"{self.pid}.{name}", ok, detail, self.advisory)
        if not ok and not self.advisory:
            self.failed = True
        return ok

    def expect(self, name, resp, status, code=None):
        ok = resp.status == status
        if ok and code is not None:
            ok = is_error(resp, code)
        elif ok and status >= 400:
            ok = is_error(resp, None)
        return self.check(name, ok, f"want {status} {code or ''}, got {resp!r}")

    # service helpers ----------------------------------------------------
    def reset(self, fixture=None, epoch=0):
        self.mock.reset(epoch)
        r = self.svc.post("/_test/reset", fixture or FIXTURE, timeout=15, limit=10)
        if r.status != 204:
            raise ProbeAbort(f"reset -> {r!r}")
        return self.login("ada@example.com")

    def login(self, email, password=PASSWORD):
        r = self.svc.post("/auth/login", {"email": email, "password": password})
        if r.status != 200 or not r.json or "token" not in r.json:
            raise ProbeAbort(f"login {email} -> {r!r}")
        return r.json["token"]

    def signup(self, email, password=PASSWORD, name="User"):
        r = self.svc.post("/auth/signup", {"email": email, "password": password, "display_name": name})
        if r.status != 201:
            raise ProbeAbort(f"signup {email} -> {r!r}")
        return r.json["token"]

    def create(self, token, domain, key=None):
        return self.svc.post("/dossiers", {"domain": domain}, token=token, key=key or new_key())

    def refresh(self, token, domain, key=None):
        return self.svc.post(f"/dossiers/{q(domain)}/refresh", token=token, key=key or new_key())

    def get(self, token, domain):
        return self.svc.get(f"/dossiers/{q(domain)}", token=token)

    def wait(self, token, domain, timeout=40.0):
        t = time.monotonic()
        while True:
            r = self.get(token, domain)
            if r.status == 200 and r.json.get("state") != "building":
                return r.json, time.monotonic() - t
            if time.monotonic() - t > timeout:
                raise ProbeAbort(f"{domain} still building after {timeout}s: {r!r}")
            time.sleep(0.15)

    def clock(self, now):
        return self.svc.post("/_test/clock", {"now": now})


_KEYN = [0]
_KEYL = threading.Lock()


def new_key(prefix="k"):
    with _KEYL:
        _KEYN[0] += 1
        return f"{prefix}-{os.getpid()}-{_KEYN[0]}-{time.time_ns()}"


def is_error(resp, code):
    j = resp.json
    if not isinstance(j, dict) or not isinstance(j.get("error"), dict):
        return False
    e = j["error"]
    if not isinstance(e.get("code"), str) or not isinstance(e.get("message"), str):
        return False
    return code is None or e["code"] == code


def ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def run_probe(p, ctx):
    ctx.pid, ctx.advisory, ctx.failed = p["id"], p["advisory"], False
    print(f"[{p['id']}] {', '.join(p['reqs'])}", flush=True)
    t = time.monotonic()
    try:
        p["fn"](ctx)
    except ProbeAbort as e:
        ctx.check("aborted", False, str(e))
    except Exception as e:  # noqa: BLE001
        ctx.check("crashed", False, f"{e!r}\n{traceback.format_exc()[-1500:]}")
    finally:
        try:
            ctx.mock.reset(0)
        except Exception:  # noqa: BLE001
            pass
    print(f"  ({time.monotonic() - t:.1f}s)", flush=True)

"""Stage-1 acceptance probes: build the mock web and the service image, start them the way
RUN.md / the participant guide does (`docker build stage-1`, `docker run -e PORT=...`),
run every probe against the public HTTP interface, print a summary and exit 0 only when
every non-advisory probe passed.

usage: python3 -I run.py [--service DIR] [--web DIR] [-k SUBSTR ...] [--keep]
env:   PROBE_SEED (model probe seed, default 1)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import probes_api  # noqa: E402,F401
import probes_research  # noqa: E402,F401
import probes_state  # noqa: E402,F401
from expected import load_corpus  # noqa: E402
from lib import PROBES, RESULTS, Ctx, Mock, host_port, run_probe, sh, wait_http  # noqa: E402

ACC = os.path.dirname(HERE)
REPO_STAGE = os.path.dirname(ACC)
DEFAULT_WEB = "/work/runs/dossier-c5/kit-spec/challenges/dossier/web"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--service", default=REPO_STAGE, help="folder holding the service Dockerfile")
    ap.add_argument("--web", default=os.environ.get("MOCK_WEB_DIR", DEFAULT_WEB))
    ap.add_argument("-k", action="append", default=[], help="run probes whose id contains this")
    ap.add_argument("--keep", action="store_true", help="leave containers running")
    a = ap.parse_args()

    run_id = uuid.uuid4().hex[:8]
    net, web = f"s1p-net-{run_id}", f"s1p-web-{run_id}"
    svc, dest, nim = f"s1p-svc-{run_id}", f"s1p-dest-{run_id}", f"s1p-nim-{run_id}"
    corpus_dir = tempfile.mkdtemp(prefix="s1p-corpus-")
    os.chmod(corpus_dir, 0o755)
    sample = os.path.join(a.web, "corpus", "sample")
    for f in os.listdir(sample):
        if f.endswith(".json") and f != "key.json":           # never copy or read an answer key
            shutil.copy(os.path.join(sample, f), corpus_dir)
    probe_dir = os.path.join(ACC, "corpus", "probe")
    for f in os.listdir(probe_dir):
        shutil.copy(os.path.join(probe_dir, f), corpus_dir)
    for f in os.listdir(corpus_dir):
        os.chmod(os.path.join(corpus_dir, f), 0o644)
    corpus = load_corpus(corpus_dir)

    t0 = time.time()
    started = []
    try:
        print(f"== build mock web ({a.web})", flush=True)
        sh(["docker", "build", "-q", "-t", "s1p-mockweb", a.web], timeout=900)
        print(f"== build service ({a.service})", flush=True)
        for need in ("Dockerfile", "RUN.md"):
            RESULTS.add("P_BOOT", f"P_BOOT.{need}_present", os.path.isfile(os.path.join(a.service, need)),
                        f"{need} missing in {a.service}")
        b = sh(["docker", "build", "-t", f"s1p-svc:{run_id}", a.service], timeout=1800, check=False)
        if not RESULTS.add("P_BOOT", "P_BOOT.docker_build", b.returncode == 0, b.stderr[-1500:]):
            return finish(t0)
        sh(["docker", "network", "create", net])
        sh(["docker", "run", "-d", "--name", web, "--network", net, "-e", "MOCK_ADMIN_TOKEN=probe-admin",
            "-v", f"{corpus_dir}:/data/corpus:ro", "-p", "127.0.0.1::8080", "s1p-mockweb"])
        started.append(web)
        mock_base = f"http://127.0.0.1:{host_port(web, 8080)}"
        secs, _ = wait_http(mock_base, "/_mock/health", 60)
        if secs is None:
            raise RuntimeError("mock web did not become healthy")
        mock = Mock(mock_base)
        mock.reset(0)
        env = ["-e", "NIMBLE_API_KEY=local", "-e", f"NIMBLE_BASE_URL=http://{web}:8080/nimble"]
        tav = ["-e", "TAVILY_API_KEY=local", "-e", f"TAVILY_BASE_URL=http://{web}:8080/tavily"]
        other = ["-e", "KERNEL_API_KEY=local", "-e", f"KERNEL_BASE_URL=http://{web}:8080/kernel",
                 "-e", "BROWSERBASE_API_KEY=local", "-e", f"BROWSERBASE_BASE_URL=http://{web}:8080/browserbase"]
        lim = ["--cpus", "2", "--memory", "3g"]

        def start(name, port, extra_env):
            args = ["docker", "run", "-d", "--name", name, "--network", net] + lim + extra_env
            if port:
                args += ["-e", f"PORT={port}", "-p", f"127.0.0.1::{port}"]
            else:
                args += ["-p", "127.0.0.1::8080"]
            sh(args + [f"s1p-svc:{run_id}"])
            started.append(name)
            base = f"http://127.0.0.1:{host_port(name, port or 8080)}"
            s, body = wait_http(base, "/health", 60)
            return base, s

        base, s = start(svc, 8123, env + tav + other)
        RESULTS.add("P_BOOT", "P_HEALTH.within_60s", s is not None, "no 200 from /health within 60 s")
        if s is None:
            print(sh(["docker", "logs", "--tail", "80", svc], check=False).stderr[-3000:])
            return finish(t0)
        print(f"== service healthy after {s:.1f}s at {base}", flush=True)
        dbase, ds = start(dest, 8124, env + tav + other)
        RESULTS.add("P_BOOT", "P_BOOT.second_container", ds is not None)

        sel = [p for p in PROBES if not a.k or any(k in p["id"] for k in a.k)]
        groups = {"prereset": [], "main": [], "state": [], "nimble_only": []}
        for p in sel:
            groups[p["group"]].append(p)
        for p in groups["prereset"]:
            run_probe(p, Ctx(dbase, mock, corpus, {"dest": dbase}))
        for g in ("main", "state"):
            for p in groups[g]:
                run_probe(p, Ctx(base, mock, corpus, {"dest": dbase}))
        if groups["nimble_only"]:
            nbase, ns = start(nim, None, env + other)
            RESULTS.add("P_BOOT", "P_NIMBLE_ONLY.health", ns is not None, "nimble-only / default-port container unhealthy")
            if ns is not None:
                for p in groups["nimble_only"]:
                    run_probe(p, Ctx(nbase, mock, corpus, {"dest": dbase}))
    finally:
        if not a.keep:
            for c in started:
                sh(["docker", "rm", "-f", c], check=False)
            sh(["docker", "network", "rm", net], check=False)
            sh(["docker", "rmi", f"s1p-svc:{run_id}"], check=False, timeout=120)
        shutil.rmtree(corpus_dir, ignore_errors=True)
    return finish(t0)


def finish(t0):
    rows = RESULTS.rows
    RESULTS.add("GLOBAL", "R1.67.no_5xx", not RESULTS.fivexx, repr(RESULTS.fivexx[:10]))
    RESULTS.add("GLOBAL", "R1.13.answer_within_limit", not RESULTS.slow, repr(RESULTS.slow[:10]))
    fails = [r for r in rows if not r[2] and not r[3]]
    warns = [r for r in rows if not r[2] and r[3]]
    by_probe = {}
    for r in rows:
        by_probe.setdefault(r[0], [0, 0])
        by_probe[r[0]][0 if r[2] or r[3] else 1] += 1
    print("\n== summary")
    for pid, (ok, bad) in by_probe.items():
        print(f"  {'FAIL' if bad else 'PASS'} {pid}: {ok} ok, {bad} failed")
    print(f"checks: {len(rows)}  failed: {len(fails)}  advisory warnings: {len(warns)}  "
          f"time: {time.time() - t0:.0f}s")
    for r in fails:
        print(f"  FAILED {r[1]} :: {r[4][:400]}")
    out = os.environ.get("PROBE_RESULTS") or os.path.join(
        tempfile.gettempdir(), f"stage1-probe-results-{os.getuid()}.json")
    try:
        with open(out, "w") as f:
            json.dump([{"probe": r[0], "check": r[1], "ok": r[2], "advisory": r[3], "detail": r[4]}
                       for r in rows], f, indent=1)
        print(f"results: {out}")
    except OSError as e:
        print(f"results not written ({out}: {e}); verdict unaffected")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())

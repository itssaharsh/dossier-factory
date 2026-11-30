"""Matched research-economy benchmark: the submitted stage-4 method against one named simple baseline.

Workload: the kit's 12 sample companies at mock epochs 0 and 1 = 24 builds per method, each a first build after a
reset, mock weather off, no faults (the mock is deterministic: same corpus and epoch, same answers).
Spend: the mock web's own call log, reset before every build.
Correctness: the spec-analyst's oracle, unchanged (stage-4/acceptance/probes/expected2.py): the value must equal
the top-ranked candidate the specification's rules select, and the cited excerpt must be text the mock served in
that build. Six core fields. A field is right, wrong or unknown; unknown never counts as correct.

Methods:
  submitted   the frozen stage-4 service, unchanged, driven over HTTP
  baseline    "research only": the one exact-domain search every build must make (lite, 1 unit) and one Nimble
              research run for all six fields (25 units); each field takes the research answer as returned

Written by the operator after the factory run; nothing here is product code.

  usage (from the repository root, mock web and stage-4 service running; see evaluation/README.md):
    python3 -I evaluation/economy_benchmark.py --service http://localhost:8000 --mock http://localhost:8081 \
        --admin-token local-admin --corpus <kit>/challenges/dossier/web/corpus/sample --out evaluation/economy-benchmark.json
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ACC = os.path.join(HERE, "..", "stage-4", "acceptance")
sys.path.insert(0, ACC)
sys.path.insert(0, os.path.join(ACC, "probes"))
import measure as M                                            # the economist's script: http, Mock, helpers
from expected import load_corpus                               # the analyst's oracle
from expected2 import expected_candidates, rank_key, same_value
from lib import FIXTURE

RANGES = [(1, 10), (11, 50), (51, 200), (201, 500), (501, 1000), (1001, 5000), (5001, 10000)]


def grade(expected, value, listed, excerpts, served):
    """right / wrong / unknown for one field, by the oracle's own selection rule."""
    if value is None:
        return "unknown"
    pool = {k: dict(i, provider="nimble") for k, i in expected["required"].items()}
    for url, val, provider in listed:
        k = (url, val.strip() if isinstance(val, str) else val)
        if k in expected["allowed"]:
            pool[k] = dict(expected["allowed"][k], provider=provider)
    top = sorted(pool.values(), key=rank_key)[0]["value"] if pool else None
    cited = bool(excerpts) and all(any(M.norm(x) in t for t in served) for x in excerpts)
    return "right" if cited and top is not None and same_value(value, top) else "wrong"


def submitted(args, mock, corpus, domain, epoch, token):
    mock.reset(epoch)
    _, state, doc = M.build_and_wait(args.service, token, domain)
    calls = mock.log()
    served, fields = M.served_texts(calls), (doc or {}).get("fields", {}) if isinstance(doc, dict) else {}
    exp, out = expected_candidates(corpus, domain, epoch), {}
    for name in M.FIELDS:
        f = fields.get(name) or {}
        value = f.get("value") if M.is_known(f) else None
        listed = [(c["url"], c["value"], c.get("provider")) for c in f.get("candidates") or []]
        excerpts = [x for x in M.cites_of(f) if x] or [c.get("excerpt", "") for c in f.get("candidates") or [] if c.get("excerpt")]
        out[name] = grade(exp[name], value, listed, excerpts, served)
    return M.spend_of(calls), out


def baseline(args, mock, corpus, domain, epoch):
    mock.reset(epoch)
    n = args.mock.rstrip("/") + "/nimble"
    M.http("POST", n + "/v2/search", {"query": domain, "search_depth": "lite", "max_results": 10})
    _, run = M.http("POST", n + "/v2/agents/runs", {
        "input": f"Research {domain}: " + ", ".join(M.FIELDS),
        "output_schema": {"type": "object", "properties": {f: {"type": "string"} for f in M.FIELDS}}})
    base = f"{n}/v2/agents/{run['web_search_agent_id']}/runs/{run['id']}"
    M.http("GET", base)
    _, res = M.http("GET", base + "/result")
    answer = (res.get("output") or {}).get("content") or {}
    cites = {c["path"][2:]: c["citations"][0] for c in (res["output"].get("trust") or {}).get("claims", [])}
    calls = mock.log()
    served, exp, out = M.served_texts(calls), expected_candidates(corpus, domain, epoch), {}
    for name in M.FIELDS:
        value, cite = answer.get(name), cites.get(name)
        if name == "headcount_range" and isinstance(value, int):   # a number has the range that contains it (spec section 4)
            value = next((f"{a}-{b}" for a, b in RANGES if a <= value <= b), "10001+")
        listed = [(cite["url"], value, "nimble")] if cite and value is not None else []
        out[name] = grade(exp[name], value, listed, cite["excerpts"] if cite else [], served)
    return M.spend_of(calls), out


def main():
    ap = argparse.ArgumentParser()
    for a in ("--service", "--mock", "--admin-token", "--corpus", "--out"):
        ap.add_argument(a, required=a != "--out")
    args = ap.parse_args()
    corpus, mock = load_corpus(args.corpus), M.Mock(args.mock, args.admin_token)
    domains, report = sorted(corpus), {"workload": "12 sample companies x epochs 0 and 1, six core fields", "methods": {}}
    for method in ("submitted", "baseline"):
        rows, tot = [], dict(builds=0, units=0, right=0, wrong=0, unknown=0, max_units=0)
        for epoch in (0, 1):
            token = None
            if method == "submitted":
                M.http("POST", args.service + "/_test/reset", FIXTURE)
                token = M.http("POST", args.service + "/auth/login", {"email": FIXTURE["users"][0]["email"],
                                                                      "password": FIXTURE["users"][0]["password"]})[1]["token"]
            for d in domains:
                units, out = submitted(args, mock, corpus, d, epoch, token) if method == "submitted" else baseline(args, mock, corpus, d, epoch)
                rows.append(dict(domain=d, epoch=epoch, units=units, fields=out))
                tot["builds"] += 1; tot["units"] += units; tot["max_units"] = max(tot["max_units"], units)
                for g in out.values():
                    tot[g] += 1
        tot["units_per_correct_field"] = round(tot["units"] / tot["right"], 2) if tot["right"] else None
        report["methods"][method] = dict(totals=tot, builds=rows)
    if args.out:
        json.dump(report, open(args.out, "w"), indent=1)
    print("| Method | Builds | Units | Right | Wrong | Unknown | Units per correct field | Most units in one build |")
    print("|---|---|---|---|---|---|---|---|")
    for method, r in report["methods"].items():
        t = r["totals"]
        print(f"| {method} | {t['builds']} | {t['units']} | {t['right']} | {t['wrong']} | {t['unknown']} | {t['units_per_correct_field']} | {t['max_units']} |")


if __name__ == "__main__":
    main()

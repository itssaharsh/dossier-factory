#!/usr/bin/env python3
"""Offline query-plan replay (no ports needed): which required pages does a query plan find?
Replays the mock's own ranking (nimble noise) over the corpus. Usage:
  cost_sim.py <kit>/challenges/dossier/web <corpus/sample dir>
Prints, per plan, required (own + research-cited, searchable) pages missed of the total.
Never reads key.json."""
import os, sys
kit, corpus = sys.argv[1], sys.argv[2]
sys.path.insert(0, kit)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "probes"))
from mockweb import corpus as mc, search as ms
from expected import load_corpus
from expected2 import expected_candidates
C = mc.load(corpus); raw = load_corpus(corpus); pages = C.pages(0)
FQ = {"legal_name": "registered name legal name", "hq_city": "headquartered in based in",
      "ceo": "chief executive officer CEO", "founded_year": "founded established incorporated",
      "headcount_range": "employees headcount staff", "funding_total": "raised funding investment"}
nonsearch = {p.url for p in pages if not p.searchable}


def run(label, mk):
    miss = tot = 0
    for d in sorted(C.companies):
        ex = expected_candidates(raw, d, 0)
        req = {k[0] for f in ex.values() for k in f["required"]} - nonsearch
        name = C.companies[d].names[0]; seen = set()
        for q in mk(d, name):
            seen |= {p.url for p in ms.rank(pages, q, 10, provider="nimble", traits=C.traits)}
        miss += len(req - seen); tot += len(req)
    print(f"{label:55} missed {miss}/{tot}")


run("domain + name", lambda d, n: [d, n])
run("domain + name + 6 field lite (stage 2/3 plan)", lambda d, n: [d, n] + [f"{n} {v}" for v in FQ.values()])
run("domain + name + 3 paired lite", lambda d, n: [d, n] + [f"{n} {FQ[a]} {FQ[b]}" for a, b in
    (("legal_name", "hq_city"), ("ceo", "founded_year"), ("headcount_range", "funding_total"))])

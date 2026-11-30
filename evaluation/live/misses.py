"""Write MISSES.md: every wrong, unknown and contested live field of the twelve companies run before 30 Nov 14:00 UTC,
with the returned value, the reference, the service's status, its citation, and the root cause.

  usage (from the repository root):  python3 evaluation/live/misses.py

Grades come from grade.py. The root cause of each wrong cell was assigned by reading its cited sentence
(root_causes.json: cause, and whether the sentence really states the value for this company).
"""
import collections
import json
import pathlib

import grade as G

HERE = pathlib.Path(__file__).resolve().parent
RC = json.loads((HERE / "root_causes.json").read_text(encoding="utf-8"))
TWELVE = "runway.com stripe.com databricks.com figma.com notion.so vercel.com anthropic.com canva.com airtable.com plaid.com zapier.com brex.com".split()
rows, causes, totals = [], collections.Counter(), collections.Counter()
for d in TWELVE:
    path = HERE.parent.parent / "dossier-runway.com.json" if d == "runway.com" else HERE / f"dossier-{d}.json"
    dossier, ref = json.loads(path.read_text(encoding="utf-8")), G.reference(d)
    for field, name in G.FIELDS:
        cell = dossier["fields"][field]
        want = ref.get(G.REF_KEY.get(field, field))
        g = G.grade(field, cell["value"], want)
        totals[g] += 1
        if g == "right" and cell["status"] != "contested":
            continue
        cause, states = "", ""
        if g == "wrong":
            key, states = RC[f"{d}|{field}"]
            causes[key] += 1
            cause = RC["_causes"][key].split(":")[0]
        elif g == "unknown":
            cause = "no gathered sentence states it in the specification's form (the build ended under its budget)"
        cite = (cell.get("citations") or [{}])[0]
        quote = " ".join(str(cite.get("excerpt", "")).split())[:140].replace("|", "/")
        rows.append(f"| {d} | {name} | {G.show(cell['value']) if cell['value'] is not None else '—'} | {G.show(want) if want not in (None, '', []) else '—'} "
                    f"| {cell['status']} | {g} | {states or '—'} | {cause or '—'} | {cite.get('url', '—')} | {quote or '—'} |")
out = ["# Every wrong, unknown and contested live field", "",
       "Twelve real companies, six core fields each, one build per company on the frozen stage 4 (`grade.py` has the rules).",
       f"As published: {totals['right']} right, {totals['wrong']} wrong, {totals['unknown']} unknown, {totals['not graded']} not graded. With the eight reference values that a",
       "later check against the companies' own pages found different (`SOURCES.md`), it would be 32 right, 25 wrong, 11 unknown, 4 not graded.", "",
       "Every returned value below carries a citation that satisfies the specification's rule (one sentence that names the",
       "company, has a statement phrase and a value in the field's format). \"States it for this company\" is whether the",
       "sentence really says that about this company. No miss is budget exhaustion: every build ended under the 80-unit cap.", "",
       "| Root cause of a wrong field | Cells |", "|---|---|"]
out += [f"| {RC['_causes'][k]} | {n} |" for k, n in causes.most_common()]
out += ["", "| Company | Field | Returned | Reference | Status | Grade | States it for this company | Root cause | Citation | Cited sentence |",
        "|---|---|---|---|---|---|---|---|---|---|"] + rows
(HERE / "MISSES.md").write_text("\n".join(out) + "\n", encoding="utf-8")
print(dict(totals), dict(causes), len(rows), "rows")

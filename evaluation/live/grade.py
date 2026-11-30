"""Grade every saved live response against its reference and print the table in FACTORY.md section 10.

  usage (from the repository root):  python3 evaluation/live/grade.py [<domain> ...]
  `--from run7` first grades the responses saved in evaluation/live/run7/ (run 7's stage 4, FIELD.md) instead.
  With no domains it prints three reports: the twelve companies run first; the five held-out companies, whose
  references were committed and checked against the companies' own pages before their runs; and the second held-out
  six, whose references come from primary sources only (HELDOUT2.md).

Six core fields per company. The rules, applied the same way to every cell:
  unknown     the service returned no value
  not graded  the reference has no value for the field, or gives a range or a note instead of one value
  right       legal name: same words, ignoring case and punctuation ("LLC" and "Inc." differ)
              headquarters: same city as the reference's first-named city ("New York" = "New York City")
              CEO: one of the reference's CEOs, ignoring case and accents
              founded: same year
              headcount: the reference's number falls inside the returned range
              funding: within 10 % of the reference's amount
  wrong       anything else
Precision is right ÷ (right + wrong): of the answers that could be graded, how many were right. It is also given
for the service's own two labels: `known`, and `contested` (its sources disagree and every value is listed).
The reference is one web-search answer from another model, made before the live run: a check, not ground truth.
corrections.json overrides single reference values that a primary source showed to be wrong; every override was
committed before that company's live run, and SOURCES.md gives the page each one comes from.
"""
import json
import pathlib
import re
import sys
import unicodedata

HERE = pathlib.Path(__file__).resolve().parent
FIELDS = [("legal_name", "legal name"), ("hq_city", "headquarters"), ("ceo", "CEO"), ("founded_year", "founded"),
          ("headcount_range", "headcount"), ("funding_total", "funding")]
REF_KEY = {"headcount_range": "employees_estimate", "funding_total": "total_funding_usd"}
HELD_OUT = {"linear.app", "ramp.com", "deel.com", "supabase.com", "webflow.com"}
SECOND = {"posthog.com", "sentry.io", "gitlab.com", "mercury.com", "elevenlabs.io", "retool.com"}   # HELDOUT2.md


def words(x):
    x = unicodedata.normalize("NFKD", str(x)).encode("ascii", "ignore").decode().lower()
    return " ".join(re.findall(r"[a-z0-9]+", x))


def number(x):
    """First number in a reference value: 579, "12,000-17,306", "Approximately $32,000,000,000", "1.4 billion"."""
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return float(x)
    m = None if isinstance(x, (dict, list)) else re.search(r"(\d[\d,]*\.?\d*)\s*(billion|million|thousand|[bmk]\b)?", str(x or ""), re.I)
    if not m:
        return None
    scale = {"b": 1e9, "m": 1e6, "t": 1e3, "k": 1e3}.get((m.group(2) or " ")[0].lower(), 1)
    return float(m.group(1).replace(",", "")) * scale


def city(x):
    first = re.split(r",| and ", str(x))[0]
    return re.sub(r" city$", "", words(first))


def grade(field, got, ref):
    if got is None:
        return "unknown"
    if ref in (None, "", []):
        return "not graded"
    if field == "legal_name":
        ok = words(got) == words(ref)
    elif field == "hq_city":
        ok = city(got) == city(ref)
    elif field == "ceo":
        ok = words(got) in [words(r) for r in (ref if isinstance(ref, list) else [ref])]
    elif field == "founded_year":
        ok = number(got) == number(ref)
    elif field == "headcount_range":
        n, lo_hi = number(ref), re.findall(r"\d+", str(got).replace(",", ""))
        if n is None or not lo_hi:
            return "not graded"
        ok = int(lo_hi[0]) <= n <= (int(lo_hi[1]) if len(lo_hi) > 1 else float("inf"))
    else:
        n = number(ref)
        if n is None:
            return "not graded"
        ok = abs(float(got) - n) <= 0.10 * n
    return "right" if ok else "wrong"


SOURCES = json.loads((HERE / "sources.json").read_text(encoding="utf-8")) if (HERE / "sources.json").exists() else {}
CORRECTIONS = json.loads((HERE / "corrections.json").read_text(encoding="utf-8")) if (HERE / "corrections.json").exists() else {}


def reference(domain):
    text = (HERE / f"reference-{domain}.txt").read_text(encoding="utf-8")
    return {**json.loads(text[text.index("{"):text.rindex("}") + 1]), **CORRECTIONS.get(domain, {})}


def show(v):
    if isinstance(v, list):
        return " / ".join(map(str, v))
    if isinstance(v, dict):
        return "a range"
    return f"${v / 1e6:,.0f}M" if isinstance(v, (int, float)) and v >= 1e6 else str(v)


def main(only=frozenset(), skip=frozenset()):
    files = sorted((HERE / FROM).glob("dossier-*.json")) if FROM else [HERE.parent.parent / "dossier-runway.com.json"] + sorted(HERE.glob("dossier-*.json"))
    checked, by_status = {}, {}
    total, by_field, rows = {}, {f: {} for f, _ in FIELDS}, []
    for path in files:
        domain = path.name[len("dossier-"):-len(".json")]
        if (only and domain not in only) or domain in skip:
            continue
        dossier, ref = json.loads(path.read_text(encoding="utf-8")), reference(domain)
        cells = []
        for field, _ in FIELDS:
            got, want = dossier["fields"][field]["value"], ref.get(REF_KEY.get(field, field))
            g = grade(field, got, want)
            total[g] = total.get(g, 0) + 1
            st = by_status.setdefault(dossier["fields"][field]["status"], {})
            st[g] = st.get(g, 0) + 1
            if SOURCES.get(domain, {}).get(REF_KEY.get(field, field), {}).get("status") in ("CONFIRMED", "CORRECTED"):
                checked[g] = checked.get(g, 0) + 1
            by_field[field][g] = by_field[field].get(g, 0) + 1
            cells.append(g if g == "unknown" else f"{g}: {show(got)} ({show(want)})" if g != "right" else f"right: {show(got)}")
        rows.append((domain, cells, dossier.get("spent_units")))
    print("| Company | " + " | ".join(name for _, name in FIELDS) + " | units |")
    print("|---|" + "---|" * (len(FIELDS) + 1))
    for domain, cells, units in rows:
        print(f"| {domain} | " + " | ".join(cells) + f" | {units} |")
    n = sum(total.values())
    print(f"\n{len(rows)} companies, {n} cells: " + ", ".join(f"{total.get(k, 0)} {k}" for k in ("right", "wrong", "unknown", "not graded")))
    print("\n| Field | right | wrong | unknown | not graded |\n|---|---|---|---|---|")
    for f, name in FIELDS:
        print(f"| {name} | " + " | ".join(str(by_field[f].get(k, 0)) for k in ("right", "wrong", "unknown", "not graded")) + " |")
    print(f"units spent: {sum(u or 0 for *_, u in rows)}")
    pct = lambda r, w: f"{r} of {r + w} = {100 * r / (r + w):.0f} %" if r + w else "none graded"
    print(f"precision (right ÷ answers graded right or wrong): {pct(total.get('right', 0), total.get('wrong', 0))}")
    for status in ("known", "contested"):  # the service's own label: contested = its sources disagree
        st = by_status.get(status, {})
        print(f"  when the service marks the field {status}: {pct(st.get('right', 0), st.get('wrong', 0))}")
    if checked:
        print(f"cells whose reference was checked against a primary source (SOURCES.md): {sum(checked.values())}: "
              + ", ".join(f"{checked.get(k, 0)} {k}" for k in ("right", "wrong", "unknown", "not graded")))


if __name__ == "__main__":
    assert grade("hq_city", "New York", "New York City") == "right" and grade("hq_city", "San Francisco", "South San Francisco, California and Dublin, Ireland") == "wrong"
    assert grade("headcount_range", "201-500", 579) == "wrong" and grade("headcount_range", "1001-5000", "2,877") == "right"
    assert grade("funding_total", 500000000, "Approximately $32,000,000,000") == "wrong" and number("1.4 billion") == 1.4e9
    assert grade("ceo", "Cristobal Valenzuela", ["Cristóbal Valenzuela"]) == "right" and grade("legal_name", None, "X") == "unknown"
    FROM = ""
    if sys.argv[1:2] == ["--from"]:   # --from run7: another service's saved responses
        FROM = sys.argv[2]
        del sys.argv[1:3]
    if sys.argv[1:] or FROM:
        main(only=set(sys.argv[1:]))
    else:
        print("## The twelve companies run first\n")
        main(skip=HELD_OUT | SECOND)
        print("\n## The five held-out companies\n")
        main(only=HELD_OUT)
        print("\n## The second held-out six (references from primary sources only)\n")
        main(only=SECOND)

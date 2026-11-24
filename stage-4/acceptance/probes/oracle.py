"""Appendix A of the stage-1 specification, as an executable oracle.

values(excerpt, field, domain) -> set of normalised values when conditions 1-4 of A.2 hold
(possibly empty), or None when they do not.
supports(excerpt, field, value, domain) -> bool, A.2 in full.
sentences(prose) -> list of A.1 sentences.

Also implements the task research policy as ruled in RUL-2/RUL-3 (markdown nav bars and
link text). Text without markdown links is treated exactly per the specification.
Standard library only.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

FIELDS = ["legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total"]
RANGES = [(1, 10, "1-10"), (11, 50, "11-50"), (51, 200, "51-200"), (201, 500, "201-500"),
          (501, 1000, "501-1000"), (1001, 5000, "1001-5000"), (5001, 10000, "5001-10000")]
RANGE_NAMES = [r[2] for r in RANGES] + ["10001+"]

STATEMENT = {
    "legal_name": ["legal name", "registered name", "registered as", "registered company",
                   "legal entity", "name of record"],
    "hq_city": ["headquartered in", "headquarters in", "head office in", "based in",
                "registered office in", "registered seat in"],
    "ceo": ["chief executive officer", "chief executive", "CEO"],
    "founded_year": ["founded", "founding", "established", "incorporated"],
    "headcount_range": ["employs", "employees", "staff", "people", "headcount", "workforce"],
    "funding_total": ["raised", "funding", "invested", "investment"],
    "cfo": ["chief financial officer", "CFO"],
    "coo": ["chief operating officer", "COO"],
    "cto": ["chief technology officer", "CTO"],
}
STATEMENT["investors"] = ["investor", "investors", "led by", "backed by", "participated"]
INVESTOR_LAST = {"Ventures", "Capital", "Partners", "Fund", "Investments", "Holdings", "Equity"}
PERSON_FIELDS = ("ceo", "cfo", "coo", "cto")
TITLES = ("cfo", "coo", "cto")
NEGATING = ["in talks to", "plans to", "planning to", "wants to", "expects to", "hopes to",
            "aims to", "seeking", "could", "would", "might", "reportedly", "rumoured", "former",
            "formerly", "will become", "not"]
SUFFIXES = ["Inc.", "Corp.", "LLC", "LLP", "L.P.", "Ltd", "Limited", "Pty Ltd", "plc", "PLC",
            "GmbH", "AG", "KG", "SE", "AS", "A/S", "ASA", "AB", "Oy", "Oyj", "B.V.", "N.V.",
            "S.A.", "S.A.S.", "S.L.", "S.r.l.", "S.p.A.", "s.r.o.", "a.s.", "K.K."]
DOT_SUFFIXES = [s for s in SUFFIXES if s.endswith(".")]
CLOSERS = "\"”’)"
SEP = "\u0001"  # stands for text that states nothing; not a letter, digit or space


def alnum(c: str) -> bool:
    return c.isalnum()


def ws(s: str) -> str:
    """Every run of whitespace written as one space, trimmed."""
    return " ".join(s.split())


# ---------------------------------------------------------------- A.1 sentences
def split_line(line: str) -> list[str]:
    out, start, i, n = [], 0, 0, len(line)
    while i < n:
        c = line[i]
        if c in ".!?":
            j = i + 1
            while j < n and line[j] in CLOSERS:
                j += 1
            if j < n and line[j].isspace():
                if not (c == "." and _ends_dot_suffix(line, i)):
                    out.append(line[start:j])
                    start = j
                    i = j
                    continue
        i += 1
    out.append(line[start:])
    return [s.strip() for s in out if s.strip()]


def _ends_dot_suffix(line: str, dot: int) -> bool:
    for s in DOT_SUFFIXES:
        b = dot + 1 - len(s)
        if b >= 0 and line[b:dot + 1] == s and (b == 0 or not alnum(line[b - 1])):
            return True
    return False


def sentences(prose: str) -> list[str]:
    out = []
    for line in prose.splitlines():
        out.extend(split_line(line))
    return out


def single_sentence(excerpt: str) -> bool:
    return len(split_line(ws(excerpt))) == 1


# ---------------------------------------------------------------- pages
def _cap_word(tok: str) -> bool:
    return len(tok) >= 2 and tok[0].isupper() and tok[0].isalpha() and all(
        c.isalpha() and c.islower() for c in tok[1:])


def is_header_line(line: str) -> bool:
    m = re.match(r"^([^:\s]+):( |$)", line)
    if not m:
        return False
    return all(_cap_word(p) for p in m.group(1).split("-"))


def prose_of(text: str) -> str:
    lines = text.split("\n")
    if not lines or not is_header_line(lines[0]):
        return text
    for k, ln in enumerate(lines):
        if ln.strip() == "":
            return "\n".join(lines[k + 1:])
    return ""


# ---------------------------------------------------------------- matching helpers
def find_phrase(s: str, phrase: str) -> list[tuple[int, int]]:
    """Case-insensitive whole-word matches; a space in the phrase matches one space."""
    out, low, p = [], s.lower(), phrase.lower()
    i = low.find(p)
    while i != -1:
        j = i + len(p)
        if (i == 0 or not alnum(s[i - 1])) and (j == len(s) or not alnum(s[j])):
            out.append((i, j))
        i = low.find(p, i + 1)
    return out


def company_name(domain: str) -> str:
    return domain.split(".")[0].replace("-", " ")


# ---------------------------------------------------------------- markdown policy (RUL-2/3)
_LINK = re.compile(r"\[([^\[\]]*)\]\(([^()\s]*)\)")
_NAVGAP = re.compile(r"^[\s|·•/\\>»–—\-,;:]*$")


def markdown_view(s: str) -> tuple[str, list[bool]]:
    """Return (text with nav bars and link targets blanked by SEP, link-text mask)."""
    chars = list(s)
    mask = [False] * len(s)
    links = list(_LINK.finditer(s))
    # nav bars: 2+ consecutive links with only separators between
    groups, cur = [], []
    for m in links:
        if cur and _NAVGAP.match(s[cur[-1].end():m.start()]):
            cur.append(m)
        else:
            if cur:
                groups.append(cur)
            cur = [m]
    if cur:
        groups.append(cur)
    for g in groups:
        if len(g) >= 2:
            for k in range(g[0].start(), g[-1].end()):
                chars[k] = SEP
        else:
            m = g[0]
            for k in range(m.start(2) - 1, m.end()):
                chars[k] = SEP          # "(target)" states nothing
            chars[m.start()] = SEP      # "["
            chars[m.end(1)] = SEP       # "]"
            for k in range(m.start(1), m.end(1)):
                mask[k] = True
    # links cut at either end
    first_open = s.find("](")
    if first_open != -1 and "[" not in s[:first_open]:
        for k in range(0, first_open):
            mask[k] = True
    last_br = s.rfind("[")
    if last_br != -1 and "](" not in s[last_br:]:
        for k in range(last_br + 1, len(s)):
            mask[k] = True
    return "".join(chars), mask


# ---------------------------------------------------------------- A.4 tokens
def words(s: str) -> list[tuple[int, int, str]]:
    """Maximal letter/digit runs."""
    out, i, n = [], 0, len(s)
    while i < n:
        if alnum(s[i]):
            j = i
            while j < n and alnum(s[j]):
                j += 1
            out.append((i, j, s[i:j]))
            i = j
        else:
            i += 1
    return out


def is_cap(tok: str) -> bool:
    return _cap_word(tok)


def is_upper(tok: str) -> bool:
    return len(tok) >= 2 and all(c.isalpha() and c.isupper() for c in tok)


_NUMRUN = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
_NUMOK = re.compile(r"^(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?$")


def number_at(s: str, i: int, allow_letter_after: bool = False, after_prefix: bool = False):
    """A number starting at i: (end, Decimal, text) or None."""
    if i > 0 and s[i - 1].isdigit():
        return None
    if i > 0 and s[i - 1].isalpha() and not after_prefix:
        return None
    m = _NUMRUN.match(s, i)
    if not m or not _NUMOK.match(m.group()):
        return None
    j = m.end()
    if j < len(s) and s[j].isalpha() and not allow_letter_after:
        return None
    return j, Decimal(m.group().replace(",", "")), m.group()


def numbers(s: str):
    out = []
    for m in _NUMRUN.finditer(s):
        r = number_at(s, m.start())
        if r:
            out.append((m.start(), r[0], r[1], r[2]))
    return out


SCALE_DIRECT = [("mn", 10**6), ("bn", 10**9), ("k", 10**3), ("m", 10**6)]
SCALE_WORD = [("thousand", 10**3), ("million", 10**6), ("billion", 10**9)]


def amounts(s: str):
    """[(start, end, value Decimal)] for every amount (A.4)."""
    out = []
    low = s.lower()
    # form 1
    for pre in ("us$", "usd", "$"):
        i = low.find(pre)
        while i != -1:
            if i == 0 or not alnum(s[i - 1]):
                k = i + len(pre)
                if k < len(s) and s[k] == " ":
                    k2 = k + 1
                else:
                    k2 = k
                for start in (k2,):
                    if start < len(s) and s[start].isdigit():
                        r = number_at(s, start, allow_letter_after=True, after_prefix=True)
                        if r:
                            j, val, _ = r
                            cand = []
                            for sc, mul in SCALE_DIRECT:
                                if low.startswith(sc, j):
                                    cand.append((j + len(sc), val * mul))
                            for sc, mul in SCALE_WORD:
                                if low.startswith(" " + sc, j):
                                    cand.append((j + 1 + len(sc), val * mul))
                            cand.append((j, val))
                            for end, v in cand:
                                if end == len(s) or not alnum(s[end]):
                                    out.append((i, end, v))
                                    break
            i = low.find(pre, i + 1)
    # form 2
    for (a, b, val, _t) in numbers(s):
        if a > 0 and alnum(s[a - 1]):
            continue
        heads = [(b, val)]
        for sc, mul in SCALE_WORD:
            if low.startswith(" " + sc, b):
                heads.append((b + 1 + len(sc), val * mul))
        for j, v in heads:
            for cur in (" us dollars", " dollars"):
                if low.startswith(cur, j):
                    end = j + len(cur)
                    if end == len(s) or not alnum(s[end]):
                        out.append((a, end, v))
                        break
    return out


# ---------------------------------------------------------------- A.4 per field
def _cap_runs(s: str, joiners: str) -> list[tuple[int, int]]:
    """Maximal runs of capitalised words joined by one char from joiners."""
    ws_ = [w for w in words(s) if is_cap(w[2])]
    runs, cur = [], None
    for (a, b, _t) in ws_:
        if cur and a - cur[1] == 1 and s[cur[1]] in joiners:
            cur = (cur[0], b, cur[2] + 1)
        else:
            if cur:
                runs.append(cur)
            cur = (a, b, 1)
    if cur:
        runs.append(cur)
    return runs


def _name_spans(s: str, domain: str):
    return find_phrase(s, company_name(domain)) + find_phrase(s, domain)


def legal_values(s: str, domain: str) -> set:
    out = set()
    for (a, b) in _name_spans(s, domain):
        q, best = b, None
        while True:
            for comma in (True, False):
                k = q
                if comma:
                    if k < len(s) and s[k] == ",":
                        k += 1
                    else:
                        continue
                if k < len(s) and s[k] == " ":
                    for suf in SUFFIXES:
                        e = k + 1 + len(suf)
                        if s[k + 1:e] == suf and (e == len(s) or not alnum(s[e])):
                            if best is None or e < best:
                                best = e
            if best is not None:
                break
            # one more word
            if q < len(s) and s[q] == " " and q + 1 < len(s) and alnum(s[q + 1]) and not alnum(s[q]):
                j = q + 1
                while j < len(s) and alnum(s[j]):
                    j += 1
                tok = s[q + 1:j]
                if is_cap(tok) or is_upper(tok):
                    q = j
                    continue
            break
        if best is not None:
            out.add(s[a:best])
    return out


def hq_values(s: str) -> set:
    out = set()
    runs = _cap_runs(s, " -")
    for ph in STATEMENT["hq_city"]:
        for (_a, b) in find_phrase(s, ph):
            if b < len(s) and s[b] == " ":
                st = b + 1
                for (ra, rb, _n) in runs:
                    if ra == st:
                        out.add(s[ra:rb])
                    # a run that merely contains st (starts earlier) is "part of a longer run"
    return out


def ceo_values(s: str, domain: str, field: str = "ceo") -> set:
    chars = list(s)
    spans = find_phrase(s, company_name(domain))
    for ph in STATEMENT[field]:
        spans += find_phrase(s, ph)
    for (a, b) in spans:
        for k in range(a, b):
            chars[k] = SEP
    t = "".join(chars)
    return {t[a:b] for (a, b, n) in _cap_runs(t, " ") if n in (2, 3)}


def investor_values(s: str, domain: str) -> set:
    chars = list(s)
    spans = find_phrase(s, company_name(domain))
    for ph in STATEMENT["investors"]:
        spans += find_phrase(s, ph)
    for (a, b) in spans:
        for k in range(a, b):
            chars[k] = SEP
    t = "".join(chars)
    runs = _cap_runs(t, " ")
    out = set()
    for (a, b, n) in runs:
        if n >= 2 and t[a:b].split(" ")[-1] in INVESTOR_LAST:
            out.add(t[a:b])
    if amounts(s):
        for ph in ("led by", "backed by"):
            for (a, b) in find_phrase(s, ph):
                if b < len(s) and s[b] == " ":
                    for (ra, rb, n) in runs:
                        if ra == b + 1:
                            out.add(t[ra:rb])
    return out


def _in_amount(a, b, ams):
    return any(x <= a and b <= y for (x, y, _v) in ams)


def year_values(s: str) -> set:
    ams = amounts(s)
    out = set()
    for (a, b, val, t) in numbers(s):
        if re.fullmatch(r"[0-9]{4}", t) and 1800 <= int(t) <= 2099 and not _in_amount(a, b, ams):
            out.add(int(t))
    return out


def range_of(n: int) -> str:
    for lo, hi, name in RANGES:
        if lo <= n <= hi:
            return name
    return "10001+"


def headcount_values(s: str) -> set:
    ams = amounts(s)
    out = set()
    for (a, b, val, t) in numbers(s):
        if "." in t or _in_amount(a, b, ams):
            continue
        n = int(val)
        if n >= 1:
            out.add(range_of(n))
    return out


def funding_values(s: str) -> set:
    out = set()
    for (_a, _b, v) in amounts(s):
        if v == v.to_integral_value():
            out.add(int(v))
    return out


# ---------------------------------------------------------------- A.2
def values(excerpt: str, field: str, domain: str):
    """Normalised values in F's format when A.2 conditions 1-4 hold, else None."""
    s = ws(excerpt)
    if not s or not single_sentence(s):
        return None
    view, mask = markdown_view(s)
    if not _name_spans(view, domain):
        return None
    phrases = []
    for ph in STATEMENT[field]:
        for (a, b) in find_phrase(view, ph):
            if field in PERSON_FIELDS and any(mask[a:b]):
                continue
            phrases.append((a, b))
    if not phrases:
        return None
    for ng in NEGATING:
        if find_phrase(view, ng):
            return None
    if field == "legal_name":
        return legal_values(view, domain)
    if field == "hq_city":
        return hq_values(view)
    if field in PERSON_FIELDS:
        return ceo_values(view, domain, field)
    if field == "investors":
        return investor_values(view, domain)
    if field == "founded_year":
        return year_values(view)
    if field == "headcount_range":
        return headcount_values(view)
    if field == "funding_total":
        return funding_values(view)
    raise ValueError(field)


def supported_value(excerpt: str, field: str, domain: str):
    v = values(excerpt, field, domain)
    if v and len(v) == 1:
        return next(iter(v))
    return None


def supports(excerpt: str, field: str, value, domain: str) -> bool:
    if not (1 <= len(excerpt) <= 500):
        return False
    v = supported_value(excerpt, field, domain)
    return v is not None and v == value


def normalise_claim(field: str, value):
    """Best-effort reading of a research structured value, for comparison only."""
    if value is None:
        return None
    if field in ("founded_year", "funding_total"):
        try:
            d = Decimal(str(value).replace(",", "").replace("$", "").strip())
            return int(d) if d == d.to_integral_value() else None
        except (InvalidOperation, ValueError):
            return None
    if field == "headcount_range":
        sv = str(value).strip()
        if sv in RANGE_NAMES:
            return sv
        try:
            return range_of(int(sv.replace(",", "")))
        except ValueError:
            return None
    return str(value).strip()

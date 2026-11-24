"""Appendix A of the specification as pure functions: when an excerpt supports a value.

Nothing here touches the network.  Entry points:

* ``split_sentences(text)``      A.1 on one line (or a text with line breaks)
* ``is_single_sentence(text)``   A.1, the "single sentence" test for an excerpt
* ``split_page(text)``           header lines / prose of a served page text
* ``supported_value(excerpt, field, domain)``  A.2: the value V the excerpt supports, else None
* ``company_name(domain)``       A.2 rule 2
"""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any, Optional

FIELDS = ("legal_name", "hq_city", "ceo", "founded_year", "headcount_range", "funding_total")
# stage 3: each executive title is a field with the format and normalisation of ceo
EXEC_TITLES = ("cfo", "coo", "cto")
PERSON_FIELDS = ("ceo",) + EXEC_TITLES

PHRASES: dict[str, tuple[str, ...]] = {
    "legal_name": ("legal name", "registered name", "registered as", "registered company",
                   "legal entity", "name of record"),
    "hq_city": ("headquartered in", "headquarters in", "head office in", "based in",
                "registered office in", "registered seat in"),
    "ceo": ("chief executive officer", "chief executive", "CEO"),
    "founded_year": ("founded", "founding", "established", "incorporated"),
    "headcount_range": ("employs", "employees", "staff", "people", "headcount", "workforce"),
    "funding_total": ("raised", "funding", "invested", "investment"),
    "cfo": ("chief financial officer", "CFO"),
    "coo": ("chief operating officer", "COO"),
    "cto": ("chief technology officer", "CTO"),
}

NEGATING = ("in talks to", "plans to", "planning to", "wants to", "expects to", "hopes to",
            "aims to", "seeking", "could", "would", "might", "reportedly", "rumoured",
            "former", "formerly", "will become", "not")

SUFFIXES = ("Inc.", "Corp.", "LLC", "LLP", "L.P.", "Ltd", "Limited", "Pty Ltd", "plc", "PLC",
            "GmbH", "AG", "KG", "SE", "AS", "A/S", "ASA", "AB", "Oy", "Oyj", "B.V.", "N.V.",
            "S.A.", "S.A.S.", "S.L.", "S.r.l.", "S.p.A.", "s.r.o.", "a.s.", "K.K.")
DOTTED_SUFFIXES = tuple(s for s in SUFFIXES if s.endswith("."))

RANGES = ((1, 10, "1-10"), (11, 50, "11-50"), (51, 200, "51-200"), (201, 500, "201-500"),
          (501, 1000, "501-1000"), (1001, 5000, "1001-5000"), (5001, 10000, "5001-10000"),
          (10001, None, "10001+"))

SCALES = {"k": 1000, "thousand": 1000, "m": 10 ** 6, "mn": 10 ** 6, "million": 10 ** 6,
          "bn": 10 ** 9, "billion": 10 ** 9}

_WS = re.compile(r"\s+")
_TERMINATOR = re.compile(r"[.!?][\"”’)]*(?=\s)")
_LINEBREAK = re.compile(r"\r\n|\r|\n")
_NUM_TOKEN = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
_NUM_GRAMMAR = re.compile(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?")
_WORD = re.compile(r"[^\W_]+")  # a maximal run of letters/digits


def normalise_ws(text: str) -> str:
    """Every run of whitespace as one space, without surrounding whitespace."""
    return _WS.sub(" ", text).strip()


def is_alnum(ch: str) -> bool:
    return ch.isalnum()


# ---------------------------------------------------------------------------- A.1


def _ends_dotted_suffix(text: str, end: int) -> bool:
    """True when text[:end] ends with a dotted legal-form suffix written as a whole word."""
    for suf in DOTTED_SUFFIXES:
        start = end - len(suf)
        if start >= 0 and text[start:end] == suf and (start == 0 or not is_alnum(text[start - 1])):
            return True
    return False


def _split_line(line: str) -> list[str]:
    out: list[str] = []
    start = 0
    for m in _TERMINATOR.finditer(line):
        if m.group()[0] == "." and _ends_dotted_suffix(line, m.start() + 1):
            continue
        if m.start() < start:
            continue
        piece = line[start:m.end()].strip()
        if piece:
            out.append(piece)
        start = m.end()
    tail = line[start:].strip()
    if tail:
        out.append(tail)
    return out


def split_sentences(text: str) -> list[str]:
    """A.1: split into lines at each line break, each line into sentences (stripped, non-empty)."""
    out: list[str] = []
    for line in _LINEBREAK.split(text):
        out.extend(_split_line(line))
    return out


def is_single_sentence(excerpt: str) -> bool:
    """A.1: with every run of whitespace written as one space, the rule splits it into exactly one sentence."""
    return len(split_sentences(normalise_ws(excerpt))) == 1


# ---------------------------------------------------------------------------- pages


def is_cap_word(tok: str) -> bool:
    """A capitalised word: an uppercase letter followed by one or more lowercase letters."""
    return len(tok) >= 2 and tok[0].isupper() and all(c.islower() for c in tok[1:])


def is_upper_word(tok: str) -> bool:
    """An uppercase word: two or more uppercase letters."""
    return len(tok) >= 2 and tok.isalpha() and all(c.isupper() for c in tok)


def _is_header_line(line: str) -> bool:
    name, sep, rest = line.partition(":")
    if not sep or (rest and not rest[0].isspace()):
        return False
    parts = name.split("-")
    return all(is_cap_word(p) for p in parts)


def split_page(text: str) -> tuple[list[str], str]:
    """Header lines and prose of a served text (see "Pages")."""
    lines = _LINEBREAK.split(text)
    if not lines or not _is_header_line(lines[0]):
        return [], text
    for i, line in enumerate(lines):
        if not line.strip():
            return lines[:i], "\n".join(lines[i + 1:])
    return list(lines), ""


def header_dict(header_lines: list[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in header_lines:
        name, _, rest = line.partition(":")
        out.setdefault(name.strip(), rest.strip())
    return out


# ---------------------------------------------------------------------------- matching


def occurrences(text: str, needle: str) -> list[tuple[int, int]]:
    """Whole-word, case-insensitive occurrences of needle (spaces in needle match one space)."""
    pat = re.compile(re.escape(needle), re.IGNORECASE)
    out = []
    pos = 0
    while True:
        m = pat.search(text, pos)
        if not m:
            break
        a, b = m.span()
        if (a == 0 or not is_alnum(text[a - 1])) and (b == len(text) or not is_alnum(text[b])):
            out.append((a, b))
        pos = a + 1
    return out


def company_name(domain: str) -> str:
    """A.2: the first label of the domain with each "-" read as a space."""
    return domain.split(".", 1)[0].replace("-", " ")


def names_company(s: str, domain: str) -> bool:
    return bool(occurrences(s, domain) or occurrences(s, company_name(domain)))


def has_phrase(s: str, phrases: tuple[str, ...]) -> bool:
    return any(occurrences(s, p) for p in phrases)


# ---------------------------------------------------------------------------- values


def _tokens(s: str) -> list[tuple[int, int, str]]:
    return [(m.start(), m.end(), m.group()) for m in _WORD.finditer(s)]


def _legal_name_values(s: str, domain: str) -> list[str]:
    values = []
    for needle in (company_name(domain), domain):
        for a, b in occurrences(s, needle):
            pos = b
            while True:
                end = _suffix_end(s, pos)
                if end is not None:
                    values.append(s[a:end])
                    break
                nxt = _word_after_space(s, pos)
                if nxt is None:
                    break
                pos = nxt
    return values


def _suffix_end(s: str, pos: int) -> Optional[int]:
    p = pos
    if p < len(s) and s[p] == ",":
        p += 1
    if p >= len(s) or s[p] != " ":
        return None
    p += 1
    for suf in SUFFIXES:
        if s.startswith(suf, p):
            e = p + len(suf)
            if e == len(s) or not is_alnum(s[e]):
                return e
    return None


def _word_after_space(s: str, pos: int) -> Optional[int]:
    """End of a capitalised or uppercase word that follows pos after exactly one space."""
    if pos >= len(s) or s[pos] != " ":
        return None
    m = _WORD.match(s, pos + 1)
    if not m or not (is_cap_word(m.group()) or is_upper_word(m.group())):
        return None
    return m.end()


def _cap_run_from(s: str, i: int, joiners: str) -> Optional[tuple[int, int]]:
    """Longest run of capitalised words joined by one of `joiners`, starting exactly at i."""
    m = _WORD.match(s, i)
    if not m or not is_cap_word(m.group()):
        return None
    end = m.end()
    while end < len(s) and s[end] in joiners:
        m2 = _WORD.match(s, end + 1)
        if not m2 or not is_cap_word(m2.group()):
            break
        end = m2.end()
    return i, end


def _preceded_by_cap_word(s: str, i: int, joiners: str) -> bool:
    if i < 2 or s[i - 1] not in joiners:
        return False
    j = i - 1
    k = j
    while k > 0 and is_alnum(s[k - 1]):
        k -= 1
    return is_cap_word(s[k:j]) and (k == 0 or not is_alnum(s[k - 1]))


def _hq_city_values(s: str, domain: str) -> list[str]:
    values = []
    for phrase in PHRASES["hq_city"]:
        for a, b in occurrences(s, phrase):
            if b < len(s) and s[b] == " ":
                run = _cap_run_from(s, b + 1, " -")
                if run and not _preceded_by_cap_word(s, b + 1, " -"):
                    values.append(s[run[0]:run[1]])
    return values


def _person_values(s: str, domain: str, field: str = "ceo") -> list[str]:
    spans = list(occurrences(s, company_name(domain)))
    for p in PHRASES[field]:
        spans.extend(occurrences(s, p))
    spans.sort()
    buf = []
    last = 0
    for a, b in spans:
        if a < last:
            continue
        buf.append(s[last:a])
        buf.append("\x00")
        last = b
    buf.append(s[last:])
    t = "".join(buf)
    return _name_runs(t)


def _name_runs(t: str) -> list[str]:
    """Maximal runs of capitalised words joined by single spaces; those of 2 or 3 words."""
    toks = _tokens(t)
    values = []
    i = 0
    while i < len(toks):
        if not is_cap_word(toks[i][2]):
            i += 1
            continue
        j = i
        while (j + 1 < len(toks) and is_cap_word(toks[j + 1][2])
               and t[toks[j][1]:toks[j + 1][0]] == " "):
            j += 1
        n = j - i + 1
        if n in (2, 3):
            values.append(t[toks[i][0]:toks[j][1]])
        i = j + 1
    return values


def numbers(s: str) -> list[tuple[int, int, str]]:
    """A.4 numbers: (start, end, token) of every valid number (digits next to a letter excluded)."""
    out = []
    for m in _NUM_TOKEN.finditer(s):
        a, b = m.span()
        if a > 0 and s[a - 1].isalpha():
            continue
        if b < len(s) and s[b].isalpha():
            continue
        if not _NUM_GRAMMAR.fullmatch(m.group()):
            continue
        out.append((a, b, m.group()))
    return out


def _dec(token: str) -> Decimal:
    return Decimal(token.replace(",", ""))


def _scale_options(s: str, p: int) -> list[tuple[int, int]]:
    """(multiplier, end) options for a scale at p, longest first, ending with 'no scale'."""
    opts = []
    low = s[p:p + 9].lower()
    for word in ("mn", "bn", "k", "m"):
        if low.startswith(word):
            opts.append((SCALES[word], p + len(word)))
    for word in (" thousand", " million", " billion"):
        if low.startswith(word):
            opts.append((SCALES[word.strip()], p + len(word)))
    opts.append((1, p))
    return opts


def _boundary_after(s: str, e: int) -> bool:
    return e == len(s) or not is_alnum(s[e])


def amounts(s: str) -> list[tuple[int, int, Decimal]]:
    """A.4 amounts: (start, end, dollars). Dollars may be fractional (then not a value)."""
    found: list[tuple[int, int, Decimal]] = []
    low = s.lower()
    # form 1: symbol, optional space, number, optional scale
    for sym in ("us$", "usd", "$"):
        pos = 0
        while True:
            a = low.find(sym, pos)
            if a < 0:
                break
            pos = a + 1
            if a > 0 and is_alnum(s[a - 1]):
                continue
            p = a + len(sym)
            if p < len(s) and s[p] == " ":
                p += 1
            m = _NUM_TOKEN.match(s, p)
            if not m or not _NUM_GRAMMAR.fullmatch(m.group()):
                continue
            for mult, e in _scale_options(s, m.end()):
                if _boundary_after(s, e):
                    found.append((a, e, _dec(m.group()) * mult))
                    break
    # form 2: number, optional scale word, "dollars" / "US dollars"
    for m in _NUM_TOKEN.finditer(s):
        a, b = m.span()
        if (a > 0 and is_alnum(s[a - 1])) or not _NUM_GRAMMAR.fullmatch(m.group()):
            continue
        mults = [(1, b)]
        low_tail = low[b:b + 9]
        for word in (" thousand", " million", " billion"):
            if low_tail.startswith(word):
                mults.insert(0, (SCALES[word.strip()], b + len(word)))
        done = False
        for mult, p in mults:
            for tail in (" us dollars", " dollars"):
                if low.startswith(tail, p) and _boundary_after(s, p + len(tail)):
                    found.append((a, p + len(tail), _dec(m.group()) * mult))
                    done = True
                    break
            if done:
                break
    return found


def _in_spans(a: int, b: int, spans: list[tuple[int, int, Any]]) -> bool:
    return any(x <= a and b <= y for x, y, _ in spans)


def range_of(n: int) -> Optional[str]:
    if n < 1:
        return None
    for lo, hi, name in RANGES:
        if n >= lo and (hi is None or n <= hi):
            return name
    return None


def _founded_values(s: str, domain: str) -> list[int]:
    amts = amounts(s)
    out = []
    for a, b, tok in numbers(s):
        if "," in tok or "." in tok or len(tok) != 4:
            continue
        v = int(tok)
        if 1800 <= v <= 2099 and not _in_spans(a, b, amts):
            out.append(v)
    return out


def _headcount_values(s: str, domain: str) -> list[str]:
    amts = amounts(s)
    out = []
    for a, b, tok in numbers(s):
        if "." in tok or _in_spans(a, b, amts):
            continue
        r = range_of(int(tok.replace(",", "")))
        if r:
            out.append(r)
    return out


def _funding_values(s: str, domain: str) -> list[int]:
    out = []
    for _, _, dollars in amounts(s):
        if dollars == dollars.to_integral_value():
            out.append(int(dollars))
    return out


_VALUE_FINDERS = {
    "legal_name": _legal_name_values,
    "hq_city": _hq_city_values,
    "ceo": _person_values,
    "cfo": lambda s, d: _person_values(s, d, "cfo"),
    "coo": lambda s, d: _person_values(s, d, "coo"),
    "cto": lambda s, d: _person_values(s, d, "cto"),
    "founded_year": _founded_values,
    "headcount_range": _headcount_values,
    "funding_total": _funding_values,
}


def values_in(s: str, field: str, domain: str) -> list[Any]:
    """Every value in the field's format (A.4) that the (whitespace-normalised) sentence contains."""
    return _VALUE_FINDERS[field](s, domain)



# ---------------------------------------------------------------------------- markdown (RUL-2, RUL-3)

_LINK = re.compile(r"\[[^\[\]]*\]\([^()\s]*(?:\([^()\s]*\)[^()\s]*)*\)|\[[^\[\]]*\]\([^)]*\)")
_NAV_GAP = re.compile(r"[\s|·•/\\>»–—,;:\-]*")
_MD_HINT = re.compile(r"\]\(|\[")
_SEP = "\x00"


def markdown_view(s: str) -> tuple[str, list[tuple[int, int]]]:
    """The sentence as A.2 reads it: nav bars absent, a link replaced by its text, targets dropped.

    Returns (text, link_text_spans) where the spans are the positions of link text in `text`
    (including a link cut off at either end of the sentence).
    """
    links = list(_LINK.finditer(s))
    # nav bars: runs of 2+ links with only whitespace / separators between them
    pieces: list[tuple[str, object]] = []  # ("text", str) | ("link", Match) | ("nav", None)
    i = 0
    last = 0
    while i < len(links):
        j = i
        while j + 1 < len(links) and _NAV_GAP.fullmatch(s[links[j].end():links[j + 1].start()]):
            j += 1
        pieces.append(("text", s[last:links[i].start()]))
        if j > i:
            pieces.append(("nav", None))
        else:
            pieces.append(("link", links[i]))
        last = links[j].end()
        i = j + 1
    pieces.append(("text", s[last:]))
    out: list[str] = []
    spans: list[tuple[int, int]] = []
    pos = 0
    for kind, val in pieces:
        if kind == "text":
            t = val  # type: ignore[assignment]
            out.append(t)
            pos += len(t)
        elif kind == "nav":
            out.append(_SEP)
            pos += 1
        else:
            m = val  # type: ignore[assignment]
            txt = m.group()[1:m.group().index("](")]  # type: ignore[union-attr]
            out.append(txt)
            spans.append((pos, pos + len(txt)))
            pos += len(txt)
    text = "".join(out)
    # a link cut off at the start ("text](target) ...") or at the end ("... [text")
    k = text.find("](")
    if k >= 0 and "[" not in text[:k]:
        e = text.find(")", k)
        e = len(text) if e < 0 else e + 1
        text = text[:k] + text[e:]
        spans = [(a if a >= e else a, b) for a, b in spans]
        spans = [(a - (e - k), b - (e - k)) if a >= e else (a, b) for a, b in spans]
        spans.append((0, k))
    k = text.rfind("[")
    if k >= 0 and "](" not in text[k:]:
        text = text[:k] + text[k + 1:]
        spans = [(a - 1, b - 1) if a > k else (a, b) for a, b in spans]
        spans.append((k, len(text)))
    return text, spans


def _outside(spans: list[tuple[int, int]], a: int, b: int) -> bool:
    return not any(a < y and b > x for x, y in spans)


# ---------------------------------------------------------------------------- A.2


def supported_value(excerpt: str, field: str, domain: str) -> Any:
    """A.2: the value V of `field` the excerpt supports for the company `domain`, or None.

    The rule is evaluated on the excerpt as written (whitespace runs as they are) and on its
    whitespace-normalised form; the value is returned only when both agree, so an excerpt that
    is written with a different spacing never changes the verdict.
    """
    norm = normalise_ws(excerpt)
    v = _supported_norm(norm, field, domain)
    if v is None:
        return None
    raw = excerpt.strip()
    if raw != norm and "\n" not in raw and "\r" not in raw and _supported_norm(raw, field, domain) != v:
        return None
    return v


def _supported_norm(s: str, field: str, domain: str) -> Any:
    if not s or not is_single_sentence(s):
        return None
    spans: list[tuple[int, int]] = []
    if _MD_HINT.search(s):
        s, spans = markdown_view(s)
    if not names_company(s, domain):
        return None
    if field in PERSON_FIELDS and spans:
        ok = any(_outside(spans, a, b) for p in PHRASES[field] for a, b in occurrences(s, p))
    else:
        ok = has_phrase(s, PHRASES[field])
    if not ok:
        return None
    if has_phrase(s, NEGATING):
        return None
    vals = values_in(s, field, domain)
    if not vals or any(v != vals[0] for v in vals):
        return None
    return vals[0]


# ---------------------------------------------------------------------------- stage 4: investors

INVESTOR_PHRASES = ("investor", "investors", "led by", "backed by", "participated")
INVESTOR_LAST_WORDS = ("Ventures", "Capital", "Partners", "Fund", "Investments", "Holdings", "Equity")


def _remove_spans(s: str, spans: list[tuple[int, int]]) -> str:
    spans = sorted(spans)
    buf, last = [], 0
    for a, b in spans:
        if a < last:
            continue
        buf.append(s[last:a])
        buf.append("\x00")
        last = b
    buf.append(s[last:])
    return "".join(buf)


def _cap_runs(t: str) -> list[tuple[int, int, list[str]]]:
    """Maximal runs of capitalised words joined by single spaces: (start, end, words)."""
    toks = _tokens(t)
    out = []
    i = 0
    while i < len(toks):
        if not is_cap_word(toks[i][2]):
            i += 1
            continue
        j = i
        while (j + 1 < len(toks) and is_cap_word(toks[j + 1][2])
               and t[toks[j][1]:toks[j + 1][0]] == " "):
            j += 1
        out.append((toks[i][0], toks[j][1], [x[2] for x in toks[i:j + 1]]))
        i = j + 1
    return out


def investor_names(s: str, domain: str) -> list[str]:
    """Investor names in a (whitespace-normalised) sentence, in order of appearance, distinct."""
    spans = list(occurrences(s, company_name(domain)))
    phrase_spans: dict[str, list[tuple[int, int]]] = {}
    for p in INVESTOR_PHRASES:
        occ = occurrences(s, p)
        phrase_spans[p] = occ
        spans.extend(occ)
    t = _remove_spans(s, spans)
    # a "led by" / "backed by" run counts whatever its length when the sentence has an amount: positions in
    # the text with the removed spans replaced by one char each, so map by rebuilding start offsets
    after: set[int] = set()
    if amounts(s):
        sp = sorted(spans)
        shift, last, mapping = 0, 0, []
        for a, b in sp:
            if a < last:
                continue
            mapping.append((a, b))
            last = b
        # offset of original position x in t
        def to_t(x: int) -> int:
            off = 0
            for a, b in mapping:
                if b <= x:
                    off += (b - a) - 1
                else:
                    break
            return x - off
        for p in ("led by", "backed by"):
            for a, b in phrase_spans[p]:
                if b < len(s) and s[b] == " ":
                    after.add(to_t(b + 1))
    names: list[str] = []
    for a, b, words in _cap_runs(t):
        ok = (len(words) >= 2 and words[-1] in INVESTOR_LAST_WORDS) or a in after
        if ok:
            name = t[a:b]
            if name not in names:
                names.append(name)
    return names


def supported_investors(excerpt: str, domain: str) -> list[str]:
    """A.2 rules 1-4 for ``investors``; in place of rule 5 the excerpt supports each investor name it contains."""
    s = normalise_ws(excerpt)
    if not s or not is_single_sentence(s):
        return []
    if _MD_HINT.search(s):
        s, _ = markdown_view(s)
    if not names_company(s, domain) or not has_phrase(s, INVESTOR_PHRASES) or has_phrase(s, NEGATING):
        return []
    return investor_names(s, domain)

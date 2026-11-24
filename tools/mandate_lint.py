#!/usr/bin/env python3
"""Lint agent instruction files ("mandates") before they are submitted.

  mandate_lint.py --mandates DIR --vocabulary vocabulary.json
                  [--seats planner,builder,checker] [--warn-words words.txt] [--strict]

Failures (exit 1, printed as file:line:token):
  * a .md file lacks a non-empty `Harness:` or `Model:` line (`Effort:` is optional)
  * a line contains a token that is in the vocabulary. Tokens are extracted from the
    lowercased line the way the event's own checker does it:
      endpoint    (?<![a-z0-9_])/[a-z][a-z0-9_]*(?:[/-][a-z0-9_{}]+)*
      identifier  \\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\\b          (snake_case)
      test id     \\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\\b          (kebab-case)
    A token also fails when it equals a vocabulary entry once every `{placeholder}`
    on both sides is reduced to `{}`.
  * with --seats: a mandate file name (lowercased, non-alphanumerics stripped) matches no
    seat, or a seat has no mandate file
Warnings (exit still 0 unless --strict): URL paths, HTTP status code numbers, and any
word from --warn-words (one per line, `#` comments allowed).

vocabulary.json is a JSON list of strings, or an object containing one or more such lists
(at any depth). The vocabulary is always supplied by the caller; this tool has none built in.
Exit codes: 0 clean, 1 failures (or warnings with --strict), 2 usage/unreadable input.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

SHAPES = (
    ("endpoint", re.compile(r"(?<![a-z0-9_])/[a-z][a-z0-9_]*(?:[/-][a-z0-9_{}]+)*")),
    ("identifier", re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")),
    ("test id", re.compile(r"\b[a-z][a-z0-9]*(?:-[a-z0-9]+)+\b")),
)
FIELDS = ("Harness", "Model")
URL = re.compile(r"https?://[^\s)>\]\"']+|(?<![a-z0-9_/])/[a-z][a-z0-9_]*(?:/[a-z0-9_{}.-]+)+", re.I)
STATUS_CODES = {100, 101, 200, 201, 202, 204, 206, 301, 302, 303, 304, 307, 308, 400, 401, 402, 403,
                404, 405, 406, 408, 409, 410, 412, 413, 415, 416, 418, 422, 423, 425, 426, 428, 429,
                431, 451, 500, 501, 502, 503, 504}
PLACEHOLDER = re.compile(r"\{[^}]*\}")


def terms_in(text: str):
    """(kind, term) for every identifier-shaped token in the lowercased text."""
    lowered = text.lower()
    for kind, pattern in SHAPES:
        for term in pattern.findall(lowered):
            yield kind, term


def norm_placeholders(term: str) -> str:
    return PLACEHOLDER.sub("{}", term)


def load_vocabulary(path: str) -> set[str]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    found: list[str] = []

    def walk(node):
        if isinstance(node, list):
            found.extend(x for x in node if isinstance(x, str))
            for x in node:
                if isinstance(x, (list, dict)):
                    walk(x)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)

    walk(data)
    if not found:
        raise ValueError("vocabulary has no list of strings")
    return {w.strip().lower() for w in found if w.strip()}


def load_words(path: str) -> list[str]:
    with open(path, encoding="utf-8") as fh:
        return [ln.strip().lower() for ln in fh if ln.strip() and not ln.lstrip().startswith("#")]


def seat_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def lint_file(path: pathlib.Path, vocab: set[str], vocab_norm: set[str], warn_words: list[str]):
    """Returns (failures, warnings), each a list of (line, token, message)."""
    text = path.read_text(encoding="utf-8", errors="replace")
    fails, warns = [], []
    for field in FIELDS:
        if not re.search(rf"(?im)^[-*_ \t]*{field}[*_ \t]*:[*_ \t]*[^*_\s]", text):
            fails.append((1, f"{field}:", f"no non-empty `{field}:` line"))
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    if not re.match(r"(?i)[-*_ \t]*(harness|model)", first) and not fails:
        warns.append((1, first[:30], "mandate should begin with its Harness: and Model: lines"))
    words = [re.compile(rf"(?<![a-z0-9]){re.escape(w)}(?![a-z0-9])", re.I) for w in warn_words]
    for n, line in enumerate(text.splitlines(), 1):
        seen = set()
        for kind, term in terms_in(line):
            hit = term in vocab or (("{" in term) and norm_placeholders(term) in vocab_norm)
            if hit and term not in seen:
                seen.add(term)
                fails.append((n, term, f"{kind} is in the vocabulary"))
        for u in URL.findall(line):
            warns.append((n, u, "URL or path"))
        for c in re.findall(r"(?<![\w.])([1-5]\d\d)(?![\w.])", line):
            if int(c) in STATUS_CODES:
                warns.append((n, c, "HTTP status code"))
        for w, rx in zip(warn_words, words):
            if rx.search(line):
                warns.append((n, w, "warn word"))
    return fails, warns


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mandates", required=True, help="directory of .md mandate files")
    ap.add_argument("--vocabulary", required=True)
    ap.add_argument("--seats", help="comma-separated seat names; file names must match")
    ap.add_argument("--warn-words", help="file with one warning word per line")
    ap.add_argument("--strict", action="store_true", help="warnings also fail")
    a = ap.parse_args(argv)
    folder = pathlib.Path(a.mandates)
    if not folder.is_dir():
        print(f"mandate_lint: {folder} is not a directory", file=sys.stderr)
        return 2
    try:
        vocab = load_vocabulary(a.vocabulary)
        warn_words = load_words(a.warn_words) if a.warn_words else []
    except (OSError, ValueError) as exc:
        print(f"mandate_lint: {exc}", file=sys.stderr)
        return 2
    vocab_norm = {norm_placeholders(w) for w in vocab}
    files = sorted(folder.glob("*.md"))
    nfail = nwarn = 0
    if not files:
        print(f"{folder}: FAIL no .md mandate files found")
        nfail += 1
    for f in files:
        fails, warns = lint_file(f, vocab, vocab_norm, warn_words)
        for n, tok, msg in fails:
            print(f"{f}:{n}:{tok}  FAIL {msg}")
        for n, tok, msg in warns:
            print(f"{f}:{n}:{tok}  warn {msg}")
        nfail += len(fails)
        nwarn += len(warns)
    if a.seats:
        seats = {seat_key(s): s for s in a.seats.split(",") if s.strip()}
        stems = {seat_key(f.stem): f for f in files}
        for k, f in stems.items():
            if k not in seats:
                print(f"{f}:1:{f.stem}  FAIL file name matches no seat ({', '.join(seats.values())})")
                nfail += 1
        for k, s in seats.items():
            if k not in stems:
                print(f"{folder}:1:{s}  FAIL seat has no mandate file")
                nfail += 1
    print(f"mandate_lint: {len(files)} file(s), {nfail} failure(s), {nwarn} warning(s)")
    return 1 if nfail or (a.strict and nwarn) else 0


if __name__ == "__main__":
    sys.exit(main())

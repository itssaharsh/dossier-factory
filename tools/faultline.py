#!/usr/bin/env python3
"""Measure how good a check suite is by planting faults on a temporary copy.

  faultline.py plan --src DIR --n 30 --seed 1 --out plan.json
  faultline.py run  --plan plan.json --src DIR --check "CMD A" [--check "CMD B"]
                    --label A,B [--smoke "CMD"] [--timeout 900] [--jobs 1]
                    --out result.json

`plan` parses the non-test Python files under DIR with `ast` and picks N mutation
sites using generic rules (see OPERATORS). Nothing is modified.

`run` copies DIR to a fresh temp dir per mutant, applies the mutation there, and runs
each check command with `{dir}` replaced by the mutant dir (cwd is also the mutant
dir). The working tree is never touched; temp dirs are always removed.
Outcome per check: caught (non-zero exit), survived (exit 0), timeout.
A mutant whose --smoke command fails is "build-broken" and not counted.
Unmutated baselines are run first: if a check fails on the pristine copy every mutant
would look "caught", so the run aborts (exit 3) unless --no-baseline is given.

Exit codes: 0 ok, 2 usage error, 3 baseline failed / nothing to do.
Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import concurrent.futures as cf
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "env", "site-packages",
             ".tox", ".mypy_cache", ".pytest_cache", "build", "dist", "tests", "test", "testing"}
COPY_IGNORE = shutil.ignore_patterns(".git", "__pycache__", "*.pyc")
CMP_SWAP = {"==": "!=", "!=": "==", "<": "<=", "<=": "<", ">": ">=", ">=": ">"}
CMP_OPS = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
STATUS_SWAP = {200: 204, 201: 200, 204: 200, 400: 404, 401: 403, 403: 401, 404: 400,
               409: 400, 422: 400, 429: 503, 500: 503, 502: 500, 503: 500}
OPERATORS = ["compare_flip", "negate_if", "return_none", "off_by_one", "remove_with_call",
             "and_or_swap", "delete_await", "status_code"]


def is_test_file(rel: str) -> bool:
    parts = rel.split(os.sep)
    name = parts[-1]
    return (any(p in SKIP_DIRS for p in parts[:-1]) or name.startswith("test_")
            or name.endswith("_test.py") or name == "conftest.py")


def py_files(src: str):
    for root, dirs, files in os.walk(src):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(root, f), src)
            if f.endswith(".py") and not is_test_file(rel):
                yield rel


class Offsets:
    """Convert ast (line, utf8 col) positions to string offsets in the source text."""

    def __init__(self, text: str):
        self.text = text
        self.lines = text.splitlines(keepends=True)
        self.starts, pos = [], 0
        for ln in self.lines:
            self.starts.append(pos)
            pos += len(ln)

    def off(self, line: int, col: int) -> int:
        raw = self.lines[line - 1].encode("utf-8")[:col].decode("utf-8", "ignore")
        return self.starts[line - 1] + len(raw)

    def span(self, node) -> tuple[int, int]:
        return (self.off(node.lineno, node.col_offset), self.off(node.end_lineno, node.end_col_offset))


def _stmt_is_call(stmt) -> bool:
    v = stmt.value if isinstance(stmt, ast.Expr) else None
    if isinstance(v, ast.Await):
        v = v.value
    return isinstance(v, ast.Call)


def _name_of(node) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _is_int(node) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is int


def find_sites(text: str) -> list[dict]:
    """All mutation sites in one source file: {operator, start, end, mutated} (offsets)."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    o = Offsets(text)
    sites: list[dict] = []
    seen: set[tuple[int, int, str]] = set()

    def add(op, start, end, new):
        if (start, end, new) not in seen and text[start:end] != new:
            seen.add((start, end, new))
            sites.append({"operator": op, "start": start, "end": end, "mutated": new})

    def add_node(op, node, new):
        add(op, *o.span(node), new)

    def add_between(op, left, right, tokens, swap):
        """Swap the operator token sitting between two sibling nodes."""
        a, b = o.span(left)[1], o.span(right)[0]
        seg = text[a:b]
        for tok in tokens:
            i = seg.find(tok)
            if i >= 0:
                add(op, a + i, a + i + len(tok), swap[tok])
                return

    def status_consts(node, ctx_status):
        for c in ast.walk(node):
            if _is_int(c) and c.value in STATUS_SWAP and ctx_status:
                add_node("status_code", c, str(STATUS_SWAP[c.value]))

    for node in ast.walk(tree):
        if isinstance(node, ast.Compare):
            operands = [node.left, *node.comparators]
            for i, op in enumerate(node.ops):
                sym = CMP_OPS.get(type(op))
                if sym:
                    add_between("compare_flip", operands[i], operands[i + 1], [sym], CMP_SWAP)
            for side in operands:
                if _is_int(side) and not isinstance(side.value, bool):
                    add_node("off_by_one", side, f"{side.value + 1}")
            if any("status" in _name_of(s).lower() for s in operands):
                for s in operands:
                    status_consts(s, True)
        elif isinstance(node, ast.If):
            seg = text[slice(*o.span(node.test))]
            add_node("negate_if", node.test, f"not ({seg})")
        elif isinstance(node, ast.BoolOp):
            kw = {"and": "or", "or": "and"}
            tok = "and" if isinstance(node.op, ast.And) else "or"
            add_between("and_or_swap", node.values[0], node.values[1], [tok], kw)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if len(node.body) >= 2:
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Return) and sub.value is not None and not (
                            isinstance(sub.value, ast.Constant) and sub.value.value is None):
                        add_node("return_none", sub.value, "None")
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            if len(node.body) > 1:
                for st in node.body:
                    if _stmt_is_call(st):
                        add_node("remove_with_call", st, "pass")
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Await):
            add_node("delete_await", node, "pass")
        elif isinstance(node, ast.keyword) and node.arg and "status" in node.arg.lower():
            status_consts(node.value, True)
        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Tuple) and len(node.value.elts) == 2:
            status_consts(node.value.elts[1], True)
        elif isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and "status" in k.value.lower():
                    status_consts(v, True)
    return sites


def snippet(text: str, start: int, end: int) -> str:
    return text[start:end]


def make_plan(src: str, n: int, seed: int) -> dict:
    by_op: dict[str, list[dict]] = {}
    for rel in py_files(src):
        with open(os.path.join(src, rel), encoding="utf-8", errors="replace") as fh:
            text = fh.read()
        for s in find_sites(text):
            mutated = text[:s["start"]] + s["mutated"] + text[s["end"]:]
            try:
                ast.parse(mutated)
            except (SyntaxError, ValueError):
                continue
            line = text.count("\n", 0, s["start"]) + 1
            by_op.setdefault(s["operator"], []).append({
                "file": rel.replace(os.sep, "/"), "line": line, "operator": s["operator"],
                "start": s["start"], "end": s["end"],
                "original": text[s["start"]:s["end"]], "mutated": s["mutated"]})
    rng = random.Random(seed)
    for lst in by_op.values():
        rng.shuffle(lst)
    chosen = []
    ops = [op for op in OPERATORS if op in by_op]
    while len(chosen) < n and any(by_op[op] for op in ops):
        for op in ops:
            if by_op[op] and len(chosen) < n:
                chosen.append(by_op[op].pop())
    for i, m in enumerate(chosen, 1):
        m["id"] = i
    available = sum(len(v) for v in by_op.values()) + len(chosen)
    return {"src": os.path.abspath(src), "seed": seed, "requested": n, "available_sites": available,
            "mutants": chosen}


def apply_mutant(dest: str, m: dict) -> bool:
    path = os.path.join(dest, m["file"])
    with open(path, encoding="utf-8") as fh:
        text = fh.read()
    if text[m["start"]:m["end"]] != m["original"]:
        return False  # source changed since the plan was made
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text[:m["start"]] + m["mutated"] + text[m["end"]:])
    return True


def run_cmd(cmd: str, cwd: str, timeout: int) -> str:
    """'pass' (exit 0), 'fail' (non-zero) or 'timeout'."""
    cmd = cmd.replace("{dir}", cwd)
    try:
        p = subprocess.Popen(cmd, shell=True, cwd=cwd, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             start_new_session=True, env={**os.environ, "FAULTLINE_DIR": cwd})
    except OSError:
        return "fail"
    try:
        return "pass" if p.wait(timeout=timeout) == 0 else "fail"
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, 9)
        except OSError:
            p.kill()
        p.wait()
        return "timeout"


def with_copy(src: str, fn):
    tmp = tempfile.mkdtemp(prefix="faultline-")
    try:
        dest = os.path.join(tmp, "work")
        shutil.copytree(src, dest, ignore=COPY_IGNORE, symlinks=True)
        return fn(dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run_mutant(src, m, checks, labels, smoke, timeout) -> dict:
    res = {k: m[k] for k in ("id", "file", "line", "operator", "original", "mutated")}

    def go(dest):
        if not apply_mutant(dest, m):
            return "stale", {}
        if smoke and run_cmd(smoke, dest, timeout) != "pass":
            return "build-broken", {}
        out = {}
        for label, cmd in zip(labels, checks):
            r = run_cmd(cmd, dest, timeout)
            out[label] = {"pass": "survived", "fail": "caught", "timeout": "timeout"}[r]
        return "ok", out

    status, outcomes = with_copy(src, go)
    res["status"], res["outcomes"] = status, outcomes
    return res


def summarize(results: list[dict], labels: list[str]) -> dict:
    valid = [r for r in results if r["status"] == "ok"]
    caught = lambda r, l: r["outcomes"][l] == "caught"
    s = {"mutants": len(results), "counted": len(valid),
         "build_broken": sum(r["status"] == "build-broken" for r in results),
         "stale": sum(r["status"] == "stale" for r in results),
         "caught_by": {l: sum(caught(r, l) for r in valid) for l in labels},
         "caught_only_by": {l: sum(caught(r, l) and not any(caught(r, o) for o in labels if o != l)
                                   for r in valid) for l in labels},
         "timeouts": {l: sum(r["outcomes"][l] == "timeout" for r in valid) for l in labels},
         "survived_all": sum(not any(caught(r, l) for l in labels) for r in valid)}
    return s


def print_summary(s: dict, labels: list[str]) -> None:
    print(f"\nmutants: {s['mutants']}  counted: {s['counted']}  build-broken: {s['build_broken']}"
          f"  stale: {s['stale']}")
    rows = [(f"caught by {l}", s["caught_by"][l]) for l in labels]
    if len(labels) > 1:
        rows += [(f"caught by {l} only", s["caught_only_by"][l]) for l in labels]
    rows += [(f"timeout in {l}", s["timeouts"][l]) for l in labels if s["timeouts"][l]]
    rows.append(("survived (caught by none)", s["survived_all"]))
    w = max(len(r[0]) for r in rows)
    for name, v in rows:
        pct = f"{100 * v / s['counted']:5.1f}%" if s["counted"] else "   n/a"
        print(f"  {name:<{w}}  {v:>4}  {pct}")


def main(argv=None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    for i, a in enumerate(argv):  # --skip-dir must take effect before files are listed
        if a == "--skip-dir" and i + 1 < len(argv):
            SKIP_DIRS.add(argv[i + 1])
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="choose mutation sites")
    p.add_argument("--src", required=True)
    p.add_argument("--n", type=int, default=30)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out", required=True)
    p.add_argument("--skip-dir", action="append", default=[],
                   help="folder name never mutated (repeatable), e.g. a folder of black-box probes")
    r = sub.add_parser("run", help="apply mutants to temp copies and run checks")
    r.add_argument("--plan", required=True)
    r.add_argument("--src", required=True)
    r.add_argument("--check", action="append", required=True, help="command; {dir} = mutant dir")
    r.add_argument("--label", help="comma-separated labels, one per --check")
    r.add_argument("--smoke", help="command that must pass for a mutant to count")
    r.add_argument("--timeout", type=int, default=900)
    r.add_argument("--jobs", type=int, default=1)
    r.add_argument("--no-baseline", action="store_true")
    r.add_argument("--out", required=True)
    a = ap.parse_args(argv)

    if a.cmd == "plan":
        if not os.path.isdir(a.src):
            print(f"faultline: {a.src} is not a directory", file=sys.stderr)
            return 2
        plan = make_plan(a.src, a.n, a.seed)
        with open(a.out, "w", encoding="utf-8") as fh:
            json.dump(plan, fh, indent=2)
        print(f"planned {len(plan['mutants'])} of {plan['available_sites']} sites -> {a.out}")
        return 0 if plan["mutants"] else 3

    labels = a.label.split(",") if a.label else [f"check{i + 1}" for i in range(len(a.check))]
    if len(labels) != len(a.check) or len(set(labels)) != len(labels):
        print("faultline: --label needs one unique label per --check", file=sys.stderr)
        return 2
    if not os.path.isdir(a.src):
        print(f"faultline: {a.src} is not a directory", file=sys.stderr)
        return 2
    try:
        with open(a.plan, encoding="utf-8") as fh:
            mutants = json.load(fh)["mutants"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"faultline: bad plan {a.plan}: {exc}", file=sys.stderr)
        return 2
    if not a.no_baseline:
        def base(dest):
            bad = [l for l, c in zip(labels, a.check) if run_cmd(c, dest, a.timeout) != "pass"]
            if a.smoke and run_cmd(a.smoke, dest, a.timeout) != "pass":
                bad.append("smoke")
            return bad
        bad = with_copy(a.src, base)
        if bad:
            print(f"faultline: baseline (unmutated) failed for: {', '.join(bad)}; "
                  "every mutant would look caught. Fix the checks or pass --no-baseline.", file=sys.stderr)
            return 3
    results = []
    with cf.ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        futs = [ex.submit(run_mutant, a.src, m, a.check, labels, a.smoke, a.timeout) for m in mutants]
        for f in futs:
            res = f.result()
            results.append(res)
            print(f"#{res['id']:<3} {res['file']}:{res['line']} {res['operator']:<17} "
                  f"{res['status'] if res['status'] != 'ok' else ' '.join(f'{k}={v}' for k, v in res['outcomes'].items())}")
    summary = summarize(results, labels)
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump({"labels": labels, "summary": summary, "mutants": results}, fh, indent=2)
    print_summary(summary, labels)
    return 0


if __name__ == "__main__":
    sys.exit(main())

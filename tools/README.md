# Factory tools

Small, generic command-line tools for a software factory of AI coding agents ("seats") that
collaborate in a chat room and commit to one git repository. Nothing here is tied to a
specific product. Python 3.12 standard library only, except `uiaudit.py` (needs the
`playwright` package, and `timeline.py --screenshot` optionally uses it).
None of the tools print secrets: `uiaudit.py` reads fill values from the environment and never
echoes them, and strips query strings from URLs it reports.

Run any tool with `--help`. Tests: `python3 -m unittest discover factory/tools/tests`
(Playwright-dependent tests skip themselves when Playwright or a browser is unavailable).

| Tool | Purpose |
|---|---|
| `card.py` | Structured handoff / verdict / finding / ruling cards for the room |
| `faultline.py` | Mutation testing: how many planted faults does a check suite catch? |
| `uiaudit.py` | Scripted browser audit of a running web app at 375 and 1280 px |
| `metrics.py` | Run metrics from the room export, git history and cost logs |
| `timeline.py` | One-file HTML timeline of a run (opening frame for a demo video) |
| `mandate_lint.py` | Lint seat instruction files against a vocabulary list |

## card.py

```
card.py new handoff|verdict|finding|ruling --out card.json
card.py validate card.json     # exit 0 valid, 1 problems on stderr, 2 unreadable
card.py render card.json       # chat text, < 4,500 chars per message
```

A card carries everything its reader needs; it never points at an earlier message.

- **handoff**: `from, to, work_item, task, revision_in, revision_out, commands[{cmd, exit_code}], claim, requirements[], at`.
  `task` must be the complete pasted text (at least 40 characters); a pointer such as "see message 123" or "read the room above"
  is rejected. Both revisions are full 40-hex shas.
- **verdict**: `from, work_item, revision, decision (ACCEPT|REJECT), checks[{name, result, evidence}], failed_requirements[{id, expected, observed, how_to_reproduce}], cost_metric{name, value, baseline}? , at`.
  A REJECT needs at least one failed requirement; an ACCEPT may not list any.
- **finding**: one defect: `id, from, requirement, expected, observed, reproduce[], at` (`work_item` optional).
- **ruling**: an ambiguity decision: `from, question, decision, reason, spec_ref, at`.

`render` prints a fixed-format block (`HANDOFF ...`, `VERDICT REJECT ...`). If it exceeds 4,500
characters it is split into parts prefixed `[1/3]`, `[2/3]`, ... printed separated by blank lines.

## faultline.py

Measures a check suite by planting faults on a temporary copy of a Python codebase. The working
tree is never modified and temp dirs are always removed.

```
faultline.py plan --src DIR --n 30 --seed 1 --out plan.json
faultline.py run --plan plan.json --src DIR \
    --check "cd {dir} && python3 -m pytest -q" --check "bash {dir}/scripts/e2e.sh" \
    --label unit,e2e --smoke "cd {dir} && python3 -c 'import app'" \
    --timeout 900 --jobs 1 --out result.json
```

Mutation rules (generic, AST-based, non-test files only; `tests/`, `test_*.py`, `conftest.py`,
virtualenvs and `node_modules` are skipped): `compare_flip` (== / !=, < / <=, > / >=),
`negate_if`, `return_none` (in functions with 2+ statements), `off_by_one` (integer constant
in a comparison, n becomes n+1), `remove_with_call` (a call statement inside `with`),
`and_or_swap`, `delete_await` (awaited call statement becomes `pass`), `status_code`
(status integers in `status*` keyword args, `status` dict keys, `status` comparisons and
`return body, code`, e.g. 409 becomes 400). Planning picks round-robin across operators using
the seed, and only keeps mutants that still parse.

`run` first runs every check (and `--smoke`) on the unmutated copy; if any fails the run aborts
(exit 3) because every mutant would look "caught" (`--no-baseline` overrides). Per mutant, each
check records `caught` (non-zero exit), `survived` (exit 0) or `timeout`. A mutant whose
`--smoke` fails is `build-broken` and excluded. `{dir}` is replaced by the mutant dir, which is
also the working directory. The summary prints caught by each check, caught by one check only,
and survived by all. `result.json` lists file, line, operator, original/mutated snippet and
the outcome per check.

## uiaudit.py

```
uiaudit.py --base-url http://localhost:8000 --script audit.json --out audit-out/
```

`audit.json` is a list of steps or `{"runs": [{"name": "signed-out", "steps": [...]}, ...]}`; each
run uses a fresh browser context (so signed-out and signed-in sequences are independent).

```json
{"runs": [
  {"name": "signed-out", "steps": [
    {"action": "navigate", "path": "/"},
    {"action": "snapshot", "name": "landing"}]},
  {"name": "signed-in", "steps": [
    {"action": "navigate", "path": "/login"},
    {"action": "fill", "selector": "#email", "value": "${ENV:AUDIT_EMAIL}"},
    {"action": "fill", "selector": "#password", "value": "${ENV:AUDIT_PASSWORD}"},
    {"action": "click", "selector": "button[type=submit]"},
    {"action": "wait", "text": "Dashboard"},
    {"action": "snapshot", "name": "dashboard"}]}]}
```

At each `snapshot`, at widths 375 and 1280: full-page PNG, horizontal overflow
(`scrollWidth > innerWidth`), inputs without an accessible label, buttons/links without an
accessible name, images without `alt`, elements with the `hidden` attribute that are still
displayed, focus visibility (Tab through the first 15 focusables; a warning when no computed
outline/box-shadow/border/colour change is seen, a heuristic), plus console errors and failed
network requests (status >= 400 or request failure) since the previous snapshot.
Output: `report.json`, `summary.txt`, PNGs named `<run>-<snapshot>-<width>.png`.
Exit 0 clean, 1 any error-level issue (warnings do not fail), 2 bad script, 3 Playwright or
browser unavailable.

## metrics.py

```
metrics.py --room room.json [--repo DIR] [--costs DIR] [--rev HEAD] [--json-out m.json] [--md-out m.md]
```

Inputs: the Band "Download full session" export; a git repo (commit author name = seat name,
case-insensitive); a directory of `*.jsonl` cost logs (`{seat, at, model, input_tokens,
output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, duration_s, backend}` per line;
unparseable lines are ignored). Only `--room` is required.

Reports: delivery time (first to last Agent message), human message count and timestamps,
per-seat text message counts and share, per-seat commits and lines changed
(`git log --numstat`, added + deleted), handoffs (Agent text messages mentioning another seat
via `@[[id]]`), reciprocal pairs, REJECT verdicts (text with `VERDICT REJECT` or
`decision: REJECT`) and how many were followed by a later commit from a different seat,
per-seat and total spend and tokens, longest silence between any two messages, and per-stage
durations (first to last mention of `stage-N` in messages or commit subjects, so approximate).
Markdown goes to stdout (or `--md-out`), JSON to `--json-out`; skipped sections are listed under
`notes`.

## timeline.py

```
timeline.py --room room.json [--repo DIR] [--costs DIR] --title "Run" --out timeline.html [--screenshot shot.png]
```

Writes one self-contained `timeline.html` (inline CSS, no scripts, no network, light theme,
responsive 375 to 1280 px): a lane per seat with dots for text messages coloured by kind
(handoff, verdict ACCEPT, verdict REJECT, other), diamond commit markers, dashed stage
boundaries, a legend and a header with delivery time, human messages, spend, commits (total and per
seat) and rejections that changed work. `--screenshot` uses Playwright if present (writes
`shot-1280.png` and `shot-375.png`) and is skipped with a notice otherwise.

## mandate_lint.py

```
mandate_lint.py --mandates mandates/ --vocabulary vocabulary.json \
    [--seats planner,builder,checker] [--warn-words words.txt] [--strict]
```

Failures (exit 1, printed as `file:line:token`): a mandate lacks a non-empty `Harness:` or
`Model:` line (`Effort:` optional); a line contains a vocabulary token; with `--seats`, a file
name (lowercased, non-alphanumerics removed) matches no seat or a seat has no file.
Tokens are extracted from each lowercased line with three shapes, matching the event harness:
endpoint paths (`/word/...`, `{placeholder}` allowed), snake_case, and kebab-case. A token
also matches when it equals a vocabulary entry after reducing every `{placeholder}` to `{}`.
Warnings (exit 0 unless `--strict`): URLs/paths, standard HTTP status code numbers, and words from
`--warn-words`. `vocabulary.json` may be a JSON list of strings or an object containing such
lists. The vocabulary is always supplied by the caller; the tool contains none.

## Exit codes

`0` success, `1` check failed (invalid card, mandate failure, UI error), `2` usage or unreadable
input, `3` environment problem (baseline failing, Playwright missing).

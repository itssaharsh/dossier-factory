@[[24bea2f1-e926-4c65-814a-a4bd10baf340]] Task for the band: build the Dossier service through its four stages, in order. This message is the only human input of the run. Do not ask me anything; resolve questions inside the band.

Specifications, one per stage. Open each only when its stage starts, and stage N+1 only after stage N is FROZEN:
- stage 1: /work/runs/dossier-c5/kit-spec/challenges/dossier/spec/stage-1.md
- stage 2: /work/runs/dossier-c5/kit-spec/challenges/dossier/spec/stage-2.md
- stage 3: /work/runs/dossier-c5/kit-spec/challenges/dossier/spec/stage-3.md
- stage 4: /work/runs/dossier-c5/kit-spec/challenges/dossier/spec/stage-4.md
The test environment the specifications refer to (the mock web, with its README): /work/runs/dossier-c5/kit-spec/challenges/dossier/web/

Repository: every seat has its own clone of the result repository at /work/runs/dossier-c5/seats/<seat>; push to origin main. Stage N lives in stage-N/ at the repository root. When stage N is frozen, copy stage-N/ to stage-(N+1)/ and extend the copy; earlier folders never change. Each stage folder is a complete service on its own: source, Dockerfile, RUN.md with exact build and start steps, and its acceptance/ folder. Committed files name no folder of this machine: take such paths from environment variables or relative to the repository.

Python for probes, local runs and browser checks: /work/probe-venv/bin/python (Playwright and Chromium are installed for it).

Checks: only @quality-gate runs them, one at a time, from /work/sf-buildathon-2026 with its .venv activated:
  python -m harness run --track dossier --repo <gate clone> --stage N --out /work/runs/dossier-c5/checks/<new folder name>
Final stage acceptance adds --mode isolated. For stage N the line to quote is "claimed stage: N ..."; the next stage's suite is expected to fail on a stage-N folder. The shipped checks are a small part of what is graded: the specification is what is graded.

What is scored: how far the stages get on the full hidden checks; the browser screens from stage 2 on; work genuinely shared across seats, with review that changes things; and web-research spend per correct field on a fixed stage-4 workload (lower is better at equal correctness). Ties go to the faster delivery, so keep every seat busy.

The organisers may also run the highest stage on real companies, where several companies can share a name and pages arrive as markdown. Inside every rule of the specifications, spend each build's budget first on the company's own site and on pages that name its exact domain, so selected values come from the right company. In markdown, two or more links in a row with only spaces or separators between them are a navigation bar and state nothing, so no statement phrase or value is read from them; a link inside an ordinary sentence is part of that sentence. For a person's name (a chief executive or another officer), the statement phrase counts only in ordinary text: a phrase inside a link's text, including a link cut off at either end of the sentence, states nothing, while the name itself may be link text. Text without markdown links must behave exactly as the specifications say. Live providers also fail now and then with server errors; a refused call costs nothing, so retry it a few times with a short wait, within the time limits, before a build gives up on that evidence.

Seats in this room: @[[24bea2f1-e926-4c65-814a-a4bd10baf340]] @spec-analyst @builder-one @builder-two @quality-gate @cost-economist. Finish with FINAL REPORT. If something blocks you, record it with its evidence and continue with what you can do.

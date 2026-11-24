# Dossier, built by a six-seat Band Desktop factory from one message

**Team:** Saharsh Tibrewala (solo) · **Track:** dossier · **Event:** BAND Dark Factory Buildathon, San Francisco & Remote

You give the factory one message naming four specifications. Six Claude Code seats in one Band Desktop
room plan, build, check and cost the service, stage by stage, and post a final report about three hours
later. Nobody types anything in between.

| | |
|---|---|
| Stages | **1–4**, each folder claims its stage with `--mode isolated` on a fresh clone |
| Human messages in the room | **1** (the dispatch) |
| Delivery time | **3 h 04 min** to the final report |
| Model spend | **$94.60**, Band's estimate at list prices |
| Planted faults caught | **26 of 40** by the factory's probes, against **11 of 40** by the shipped checks |
| Research economy | **6.37 units per correct field** on the stage-4 sample (535 units for 12 companies) |
| Gate | 7 verdicts on distinct revisions: 5 accepts, 2 rejections that changed the work |

Live accuracy on real companies is mixed (14 of 24 core fields right, 7 wrong, 3 unknown); `FACTORY.md` §10
shows the evidence and why.

## For judges, in five minutes

1. **The factory:** `FACTORY.md` (seats, the one-line separation of duties, how bad work is caught,
   measured time and spend) and `mandates/` (one file per seat; generic: no endpoint, field or code).
2. **The run:** `room.json` is the whole room as downloaded from Band; `dispatch/sent.md` is the one
   message a person sent. Every commit under `stage-*/` is a seat's (`git log --format=%an -- 'stage-*'`).
3. **The service:** follow `stage-4/RUN.md`, or from the kickoff checkout:
   ```sh
   python -m harness run --track dossier --repo <this repository> --all --mode isolated
   ```
4. **Live:** `dossier-runway.com.json` is `GET /dossiers/runway.com` from `stage-4/`, built against the
   live web with a Nimble key and saved unedited.

## The app

The stage-2 screens, from the frozen folder on the kickoff package's sample corpus. Every screen is in
`evaluation/ui/`, at 1280 and 375 pixels wide.

| A dossier: each value beside its evidence | Disagreement stays visible | At 375 px |
|---|---|---|
| ![Dossier screen](evaluation/ui/05-dossier.png) | ![Contested fields](evaluation/ui/07-contested.png) | ![Dossier on a phone](evaluation/ui/09-dossier-375.png) |

## How to read this repository

| Path | What it holds |
|---|---|
| `FACTORY.md` | the factory: seats, design choices and their cost, time and spend, catching and recovering from bad work |
| `mandates/` | one instruction file per seat, headed by its harness, model and effort |
| `run/` | how the seats run: Band Desktop daemons and seats, room driver, one-command launch |
| `tools/` | programs the seats and the operator use: handoff and verdict cards, freeze, browser audit, metrics, timeline, fault planting, mandate lint |
| `standards/ui.md` | the user-interface bar the gate audits against |
| `dispatch/` | the dispatch template and the exact message sent (`sent.md`) |
| `stage-1/` … `stage-4/` | one complete service per stage: `Dockerfile`, `RUN.md`, source, unit tests, and `acceptance/` (the analyst's ledger, traps, rulings, probes and the economist's cost notes) |
| `evaluation/` | measurements made after the run on copies of the frozen folders, spend per seat and screenshots (see its `README.md`) |
| `room.json` | the whole room, as downloaded from Band |
| `dossier-runway.com.json` | the live research of runway.com (see the limits in `FACTORY.md` §10) |

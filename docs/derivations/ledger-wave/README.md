# Ledger derivation wave (2026-12-01)

One derivation doc per law-ledger group, each independently reviewed and revised in place. Struck-through
text is the original claim; "After review" notes carry the change. Shared brief: `BRIEF.md`; process
lessons: `LESSONS.md`. The BBR goodput diagnosis lives beside this folder: `../bbrrs-c2-goodput.md`.

Every number read from stored logs in these docs is post hoc (a formula checked against rows registered for
something else), not a scored run. Code line numbers are those of the main sha each doc names.

## Tally

Counts are from each doc's status table after the review notes (the "now" table where a doc has two).
A row that a doc splits into two labels is counted under "split", not twice.

| group | doc | rows covered | DERIVED | PLAN | PLAN (pick pending) | split | reviewed |
|---|---|---|---|---|---|---|---|
| clocks | `clocks.md` | 3 (E01, E03, E11) | 1 (E11) | 1 (E03) | 0 | 1 (E01: DERIVED ruling + PLAN question) | 2026-12-01 |
| inputs | `inputs.md` | 9 (E02, E04, E07-E10, E12-E14) | 1 (E02) | 8 | 0 (E12 and E10 await a coordinator pick, labelled PLAN) | 0 | 2026-12-01 |
| F | `F.md` | 6 (F01-F05, F07) | 1 (F02, build frozen) | 5 | 0 | 0 | 2026-12-01 |
| R | `R.md` | 7 (R01-R05, R07, R09) | 1 (R01) | 3 | 3 (R05, R07, R09: "owner call first") | 0 | 2026-12-01 |
| S | `S.md` | 10 (S01-S10) | 1 (S06) | 5 (S01, S02, S03, S05, S07) | 3 (S04, S08, S10) | 1 (S09: pick-pending half + PLAN half) | 2026-12-01 |
| C | `C.md` | 11 (C01, C02, C04-C11, C13) | 5 (C01, C04, C05, C10, C11) | 6 (C02, C06, C07, C08, C09, C13) | 0 | 0 | 2026-12-01 |
| K | `K.md` | 12 (K01-K12) | 0 | 9 | 0 | 3 (K02 "follows K01"; K05 and K09: DERIVED paper part + PLAN rest) | 2026-12-01 |
| M | `M.md` | 4 (M01-M04) | 3 (M02, M03, M04) | 1 (M01, waits on F01's fork) | 0 | 0 | 2026-12-01 |
| G | `G.md` | 11 (G01-G04, G06-G12) | 1 (G04, "scope only") | 10 (G02, G06, G07, G08 also ADR-0084 frozen) | 0 | 0 | 2026-12-01 |
| total | | 73 | 14 | 48 | 6 | 5 | |

No doc uses DEAD. R's three owner-call rows and S's three pick-pending rows are the "PLAN (owner call first)"
and "PLAN (formula stands, pick pending)" labels of those docs; G09 and G10 also wait on an owner decision.
`inputs.md` also records an E06 finding (E06 is not one of its nine rows): not OK at c8, no-copy arm.

Every non-OK ledger row has an open roadmap node: `python tools/roadmap/ledger_cover.py` reports
"73 non-OK rows, 73 covered by an open node" (it matches the `ledger: <id>` token in node notes).

## Files

- `scripts/`: small scripts that read committed data, run from the repo root: `inputs/stored.py`,
  `R/forms_at_measured.py`, `C/c06_review.py`, `M/*.mjs` (probes of the committed visualizer page).
  The other work folders (extracts, logs, tarballs, `*.out`, other scripts) are not archived; docs that name
  them (`<group>-work\`) refer to the original scratchpad. Paths such as `<scratchpad>` and `<repo>` replace
  machine-local paths.

# hoff69: plan 69 ledgers (hand-off gate step 2)

Registration: `docs/derivations/reg-handoff-gate.md` §17. Result: §18 there.

- **69a** (scored, 2026-12-01 17:44–19:36Z): stages `g1` (B against G: main against `bbr_rs` plus the gate) and `g2` (B against Z: main against the candidate with both arms off), plan 41d, 96 rows each.
- **69b** (reported only, 20:17–22:15Z): stages `k` (B, G, R4), `a` (B, G, Z), `rt` (B, G, Z), `l` and `p` (B on BASE-P, G). 36, 36, 36, 12 and 12 rows.

Seats (`BINSHA.txt`, checked against the rehearsal's pins in `launch.out`): BASE `dd0655d1…` (main `3906ac6f`), CAND `cae42aff…` (`gate-step2` `0522c480`), BASE-P `3d4d1455…` (`perf-knobs` `5bb8c147`, 69b only).

## Files

Per session (`69a/`, `69b/`):
- `launch.out` (the launcher's log), `all.out`, `all-era.txt`, `BINSHA.txt`, `parser-test.log`, `score.txt` (the session summary), `DONE-ALL`, `suites/TESTS.txt`, `suites/TOOLS-MANIFEST.sha256`.

Per stage (`69a/g1/`, …, `69b/p/`):
- `ld.log`: the ledger;
- `score.txt`: the VM's score with the rehearsed tools (`harness69` `5479dac8`);
- `host-score.txt`: the host re-score of record (`harness69` `1c225470`, `s69_score.py`), converted to UTF-8 with LF line ends;
- `stops69.txt`, `DONE`, and on `g1`/`g2` `repl-slots.txt` and `repl-slots.err` (no slot was replaced);
- `diag-ld.tgz`: the per-row client, server and driver logs (`tar xzf diag-ld.tgz` gives `diag-ld/`).

**Host re-score against the VM score.** For every stage, the verdict, p and every number agree exactly. The one line that differs on `g1` and `g2` is the RESOLUTION hint near line 280, which prints the path of the ledger it was given.

**Stale header string.** `score.txt` and `host-score.txt` on `g1` and `g2` open with `BASE = main 4926822`. The scorer (`place38_parse.py`) prints the first 8 characters of `LD_BASE_SHA` and falls back to `4926822`, plan 41's main, when it is unset. Plan 69's launches did not set it. The BASE seat of these rows is main `3906ac6f`, binary `dd0655d1…`, which every row header confirms by its `sha=`. The scorer is not changed.

**`AMENDMENT69.txt` is not here.** `launch.out` lists it only as a probed sentinel path. The harness writes it in the rehearsal's run directory, where 69a and 69b read the seat pins from it (`loopdiag_p69.sh`). No launch wrote one into its own run directory, so neither run copy has it. Its pins are the three shas above, recorded in §17.7.

**Scrubbed.** The VM user is replaced by `VMUSER` and its home path by `~` in every file (the per-row logs had neither). The tarballs are built with `tar --owner=0 --group=0 --numeric-owner --sort=name`.

## post/

Every script runs from this directory after the tarballs are extracted in place, so the paths are like `69b/k`. Each `.out` beside a script was produced that way from the committed files.

| script | source | run | output |
|---|---|---|---|
| `epochfill.py` | post script, tested before the 69b data (§17.8) | `python -I post/epochfill.py 69b/k` | `epochfill-k.out` |
| `evict.py` | same | `python -I post/evict.py 69b/k` and `69b/a` | `evict-k.out`, `evict-a.out` |
| `tests/` | the pre-data tests of those two scripts on stored rows (paths in the `.out` files are the author's working folders) | | |
| `guard.py` | independent review: own parser and rank-minp for G1 and G2 | `python -I post/guard.py 69a/g1 g1` (and `g2`) | `guard-g1.out`, `guard-g2.out` |
| `minp_family.py` | independent review: rank-minp over clause families | `python -I post/minp_family.py 69a/g1/ld.log` (and `g2`) | `minp_family-g1.out`, `minp_family-g2.out` |
| `stage69b.py` | independent review: own recompute of each 69b stage | `python -I post/stage69b.py 69b/k k` (and `a`, `rt`, `l`, `p`) | `stage69b-<s>.out` |
| `iown.py` | independent review: `[IOWN]` loop counters, RT Z against B | `python -I post/iown.py 69b/rt B,Z` | `iown-rt.out` |
| `gatecpu.py` | post-data, gate-cpu attribution (reg §19): stage K G against R4, producer time and owner-timer wakes | `python -I post/gatecpu.py 69b/k` | `gatecpu-k.out` |
| `reads178.py` | written after a first look at the rows: §17.8's first table had no script when the rows were read | `python -I post/reads178.py 69b/l 69b/a` | `reads178.out` |

**Script verdict lines that are not the reading of record** (§18 gives the reading):
- `epochfill-k.out` prints `WITNESS69B … HOLDS`. No ProbeBw epoch fell below 0.95 fill (0 of 36), so the witness was never exercised.
- `evict-a.out` prints `PRED69B P1 … PASS`. P1 is registered for stage K's c8 B and R4 rows only. On stage A the script reads the same test on B rows, which has no registered criterion there.
- The scorer's `TOL69 l … B_max … inside` compares the median (3). One G row reads B max 5, above the limit 4.

**The review's `PROBLEMS` lines.**
- `stage69b-k.out` and `stage69b-a.out` list `MISMATCH-cod_src` and `MISMATCH-coded_share` on every c8 row, and on no c2 row. They compare the review's own coded-share reading with the scorer's on the two-leg cell. The gap is about 9–10 % of a share near 0.006 on stage K and below 0.05 % on stage A. No ratio or tolerance verdict in §18 changes. §18 uses the scorer's values.
- `guard-g1.out` and `guard-g2.out` read `PROBLEMS: 0`. The review's own stored `g1` output listed 48 `INORDER` lines. It came from an earlier version of `guard.py` that compared the in-order mean in seconds against the scorer's milliseconds. The committed script multiplies by 1000, and its outputs are the committed ones. Apart from that block, the two `g1` outputs are identical.

The scripts' outputs reproduce from this directory. `epochfill`, `evict` and `stage69b` give byte-identical output to the review's run on the unpacked VM copy, and the tarballs unpack to the same per-row logs.

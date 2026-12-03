# aa5: session offbulk-2, the A/A calibration (S against S)

Registration: `docs/derivations/aa-calibration-registration.md` (`reg-aa.md` here is the VM's copy). The readings are in `docs/derivations/aa-calibration-result.md`.

- **Stage A only** (`LD_OB_AA=1 LD_OB_AA_STAGES=A`): cells c2-100 and c8-100, arms B, P and C, 12 rows each, 72 rows.
- **Seats.** BASE, MID and CAND are all the S build 2f473d83, binary `e0207b507c97aed7e6fe8bbbc039168a3bfd640e95f1331c0c0995b6d3654f73`, installed from offbulk-1's binaries by sha. Nothing was built.
- **Harness.** `harness-offbulk` 180b478b.
- **Times.** Session 2026-12-03 12:38:34Z to 14:08:22Z; suites done 12:54:42Z; stage A battery 4 416 s.
- **Verdict.** `GUARD-VERDICT-PARTIAL ABS-FAIL` (T-window at A c8 on the C seat); `GUARD-FAMILY` p 0.0323, confirm pending.

## Files

Per session:
- `all.out`, `all-era.txt`, `ENDED`, `BINSHA.txt`, `parser-test.log`, `score.txt` (the session summary);
- `guard-session.txt` (the VM's `--partial` record), `guard-session.err` and `reg-parse.err` (both empty);
- `AA` (the A/A marker), `DONE-ALL`, `reg-aa.md`;
- `suites/TESTS.txt` and `suites/TOOLS-MANIFEST.sha256`. The run copy's `suites/test-*.log` and `TOOLS-TESTS-OK` are not kept.

Stage A (`a/`):
- `ld.log` (the ledger), `score.txt` (the stage scorer), `stops-ob.txt` and `DONE`;
- `diag-ld.tgz`: per row the client, server and driver logs, plus the 36 c8 `-wire.txt` sidecars (252 files; `tar xzf diag-ld.tgz` gives `diag-ld/`).

No binary is stored (the run copy's `binsob/` is left out).

Host (`host/`), run with `python -I` from extracted copies:
- `guard-session-host.txt`: the host re-score, `offbulk_guard.py score reg-aa.md A=a/ld.log --partial --rundir <run-copy>`. The `tools/l1` trees at 180b478b and 2fb1943f are identical, and both give this file. It equals the VM's `guard-session.txt` on every line but line 1, the registration path.
- `clauses.py`/`.txt`: per clause p, d80, median ratio and the family p without that clause, for C vs B, P vs B and C vs P.
- `position.py`/`.txt`: goodput by rotation position and session half.
- `witness.py`/`.txt`: the wire sidecars against `[TRUTH]` and the fed counters, plus the rtt and wrtt share distributions, sampler period and coverage.
- `rewindow.py`/`.txt`: the 36 c8 rows re-read from `-c.log` and `-wire.txt`; 36 of 36 equal the ledger's `twin_*` fields.
- `armconfig.py`/`.txt`: the row config fields that differ across arms (only `seat`).
- `gauges.py`/`.txt`: the member gauges `ifd` and `ldm[2]` by cell and arm, and the rtt and wrtt share spreads with and without the one severe row.
- `seat_rows.py`/`.txt` and `seat_order.py`/`.txt`: the seat check (result doc §6): c8 rows by goodput with their T-window shares, the goodput test without the low rows or B's lowest row, per-arm spreads, and each c8 row's predecessor.

Each script takes the `tools/l1` directory and the stage directory (or its `ld.log`) as arguments.

## Scrubbed

- The VM user is replaced by `VMUSER` and its home prefix by `~` in `all.out`, `all-era.txt`, `ENDED` and `guard-session.txt`.
- Line 1 of `guard-session.txt` reads `~/naa5/reg-aa.md`. Line 1 of `host/guard-session-host.txt` is rewritten to `reg-aa.md`.
- The per-row logs and ledgers had no hits.
- `diag-ld.tgz` is built with `tar --sort=name --owner=0 --group=0 --numeric-owner`.
- After the scrub, a grep of every stored file and of the unpacked tarball for the user, home paths, host paths, private addresses, keys and tokens finds nothing. A grep of the compressed tarball bytes themselves can report a case-folded match that is not in any file.

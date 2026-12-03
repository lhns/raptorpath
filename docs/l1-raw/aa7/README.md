# aa7: session offbulk-c, the registered confirmation of aa5's argmin pool

Registration: the same text as aa5 (`reg-aa.md`, byte-identical to `../aa5/reg-aa.md`). Readings: `docs/derivations/aa-calibration-result.md` §7.

- **What ran.** A c8-100 only, arms B (BASE seat) and C (CAND seat), seeds 43 and 8, 12 + 12 rows.
- **Run order.** B C | C B per group, as printed in `confirm-order.txt` and the `CONFIRM-ORDER` era line.
- **Seats.** All three seats installed binary `e0207b50…6d3654f73` from offbulk-1's binaries by sha; MID ran no rows.
- **Harness.** `harness-offbulk` f74b0b9e.
- **Times.** Session 2026-12-03 16:14:31Z to 16:55:11Z; the stage battery took 1 386 s.

## Files

Session and stage files are laid out as in `../aa5` (`README.md` there), plus `confirm-order.txt` and its empty `.err`. `a/diag-ld.tgz` holds 96 files: per row the client, server and driver logs and the wire sidecar. No binary is stored.

Host (`host/`), run with `python -I` and the f74b0b9e `tools/l1`:
- `guard-session-host.txt`: the host re-score of this session as its own `--partial` file. It equals the VM's `guard-session.txt` but for line 1, the registration path.
- `confirm.py`/`.txt`, which read:
  - the witnesses (sha, seeds, bytes, seats, and the ledger order against `confirm-order.txt`);
  - the confirmation p: the argmin pool alone, its 5 clauses, rank-minp with N_PERM 10 000 and seed 4141;
  - per-clause p and C/B;
  - T-window's quantifier on the fresh CAND rows;
  - the predecessor and seed split.
- `aa5-guard-with-confirmation.txt`: aa5's guard re-scored with `--confirm-p 0.0136 --confirm-rows A=<this ld.log>`. It equals aa5's VM file but for line 1 and the `confirm=` field.

## Scrubbed

- The VM user is `VMUSER` and its home prefix `~` in `all.out`, `all-era.txt`, `ENDED` and `guard-session.txt`.
- Line 1 of each host file is rewritten to a relative path.
- The tarball is built with `tar --sort=name --owner=0 --group=0 --numeric-owner`.
- A grep of every stored file and of the unpacked tarball for the user, home and host paths, and private addresses finds nothing.

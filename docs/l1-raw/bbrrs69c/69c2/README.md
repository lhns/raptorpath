# bbrrs69c / 69c2: plan 69c2 rows (our BBR alone, stage c)

Layout and conventions as in `../69c1/` (see `../README.md`).

- **69c2/c** (11:29Z to 12:24:51Z): the 5 GB c1 cells, c1s-400 and c1d-400, B = main against R4 = `bbr_rs` alone, 12 + 12 rows per cell (48 rows). Verdict: `WITNESS69C MET` (B collapses on 3 of 12 rows at c1s, two of them the cell's two DNFs, and 3 of 12 at c1d: 6 of 24; R4 does not). `host-ladder.txt` is the full ladder of 69c1's `g3` with stage C: `LADDER69C REGRESSION`.

Seats (`BINSHA.txt`, same builds as 69c1):
- BASE `dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a`, main `3906ac6f`;
- CAND `cae42aff33f376d247946e389d2a4fbd6d1ea25d9867b571bd0d8e29cb6e42ef`, `gate-step2` `0522c480`.

Harness: `harness69c` `b93c019e`. Nothing was built; no binary is stored.

The session reused 69c1's tools tests (`LD_PRIOR_TOOLS`, see `all.out`); `suites/TESTS.txt` records them at rc 0 (the engine suites ran in CI). The host is the VM: the host re-scores were run on the VM's kept ledger.

## Files

- Session: `all.out`, `all-era.txt`, `BINSHA.txt`, `parser-test.log`, `score.txt`, `DONE-ALL`, `suites/TESTS.txt`, `suites/TOOLS-MANIFEST.sha256`.
- Stage `c/`: `ld.log`, `score.txt` (the VM's score), `host-score.txt` (host re-score, UTF-8, LF), `host-ladder.txt` (the full ladder, relative paths only; it held none), `stops69.txt`, `DONE`, `diag-ld.tgz` (144 per-row client, server and driver logs; `tar xzf diag-ld.tgz` gives `diag-ld/`).

## Scrubbed

The VM user is replaced by `VMUSER`, and its home directory prefix by `~`, in every text file and inside the tarball. The tarball is built with `tar --owner=0 --group=0 --numeric-owner --sort=name`.

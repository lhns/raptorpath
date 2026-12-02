# bbrrs69c: plan 69c1 rows (our BBR alone)

Registration: `docs/derivations/reg-bbrrs-alone.md`. Readings from these rows: `docs/derivations/bbrrs-69c1-c8.md`.

- **69c1/g3** (the scored guard, 2026-12-02 09:24–10:35Z): B = main against R4 = `bbr_rs` alone, plan 41d, cells c1s-400, c1d-400, c2-100 and c8-100, 12 + 12 rows per cell (96 rows). The 24 Z rows (the candidate with both arms off) are interleaved at c2-100 and c8-100. Verdict: `GATE-41d[rank-minp] FAIL (p=0.0017)`, `LADDER69C REGRESSION`.
- **69c1/d** (the diagnostics stage, 10:35–10:47Z): c2-100 Realtime, Boff, Zoff, Bon and Zon, 12 rows each (48 rows). Verdict: `TRIGGER69D UNRESOLVED`.
- **69c2** (stage c, 2026-12-02 11:29Z to 12:24:51Z): the 5 GB c1 rows (c1s-400 and c1d-400, 48 rows), same seats and harness as 69c1. Verdict `WITNESS69C MET`. See `69c2/README.md`.

Session start 09:10:03Z, suites done 09:24:25Z, end 10:47:19Z (`all.out`).

Seats (`BINSHA.txt`; `all.out` checks each against its pin, the rehearsal and 69a):
- BASE `dd0655d1a871e1c6c2f81756f22ff52d207559538f0fcdaef917c5e6401dc91a`, main `3906ac6f`;
- CAND `cae42aff33f376d247946e389d2a4fbd6d1ea25d9867b571bd0d8e29cb6e42ef`, `gate-step2` `0522c480`.

Harness: `harness69c` `b93c019e`. The binaries were installed from the plan-69 builds by sha; nothing was built.

## Files

Per session (`69c1/`): `all.out`, `all-era.txt`, `BINSHA.txt`, `parser-test.log`, `score.txt` (the session summary), `DONE-ALL`, `suites/TESTS.txt` and `suites/TOOLS-MANIFEST.sha256`, as in `hoff69`. The run copy's `suites/test-*.log` and `TOOLS-TESTS-OK` are not kept. `TESTS.txt` records both suites at rc 0. The run copy has no `launch.out`.

Per stage (`69c1/g3/`, `69c1/d/`):
- `ld.log`: the ledger;
- `score.txt`: the VM's score;
- `host-score.txt`: the host re-score, converted to UTF-8 with LF line ends;
- `stops69.txt` and `DONE`;
- `diag-ld.tgz`: the per-row client, server and driver logs (`tar xzf diag-ld.tgz` gives `diag-ld/`; 360 files on `g3`, 144 on `d`).

On `g3` only:
- `repl-slots.txt`, `repl-slots.err`, `repl-slots-z.txt` and `repl-slots-z.err` are all empty: no slot was replaced;
- `z-check.txt`: `CHECK69cz`, 24 of 24 Z slots;
- `host-ladder.txt`: the host's ladder readout.

No binary is stored (`bins69` and the run's `run.tgz` are left out).

## Host re-score against the VM score

- **`g3`.** The host's `host-score.txt` equals the VM's `score.txt` on every line but line 280, the RESOLUTION hint, which prints the path of the ledger it was given. That path is rewritten here to a relative `../../../r69c1/run-copy/…`. The verdict is the same on both: `GATE-41d[rank-minp] FAIL (p=0.0017)`, min-p 0.0001 at c8-100 goodput.
- **`host-ladder.txt`.** Its ladder lines equal the VM score's. Its first line, the `P_REST` v2 / v1 summary (p 0.0016 and 0.1167), is printed only on the host. Its p values equal the VM's `P_REST69` lines.
- **`d`.** The host's `host-score.txt` holds 9 lines: the `RATIO69D` lines, the two `TRIGGER69D-CLAUSE` lines and the verdict. Each is a verbatim line of the VM's `score.txt`, which has 29 lines (it adds the per-arm reads, `COUNTER69D` and `CAP69D`).

## Scrubbed

The VM user is replaced by `VMUSER`, and its home directory prefix by `~`, in every text file. Only `all.out` (28 hits) and `all-era.txt` had any. The per-row logs, ledgers and scores had none. The tarballs are built with `tar --owner=0 --group=0 --numeric-owner --sort=name`. After the scrub, a grep of every stored file and of both unpacked tarballs for the user, the home path, the host user, private addresses, tokens and keys finds nothing.

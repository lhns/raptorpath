FROZEN 2026-12-29 03:19 UTC, before any scored row. Arms: A = github main 8cbe48df; B = viz-lambda-core (74e2ad45) merged with github main 8cbe48df, branch viz-lambda-core-g41c, merge commit 4744e3c6 (CI and binid green). The merge brings only wasm/paper changes; the engine tree differs from A only by the move. Session dir on VM1: ~/g41c, launcher waits for CHAIN-DONE in ~/mvd/chain.log plus a 60-min grace plus an idle VM.

# Registration: VM guard for the raptorpath-core::giveup move (viz-lambda-scope.md step 4) against main

**What this measures.** One change: the delivery-price give-up law (`Term`, `resend_margin`, `give_up`, `lambda_star`), the per-flow
delay anchor (`FlowShare`, `FlowDelay`) and the verdict set (`Verdicts`) move from `raptorpath/src/net/giveup.rs` to
`raptorpath-core/src/giveup.rs`; the engine re-exports them. No line of the law changed. It is an engine-side crossing, so CLAUDE.md
asks for the decision pins, the host ns bench and a §41c guard (plan id `g41c`), waived only for an identical release sha. The sha is
not identical: binid run 52432462407 (branch `viz-lambda-core`, commit 1dc36457) reads binary 8 808 424 -> 8 817 280 B, `.text`
5 726 736 -> 5 735 376 B (+8 640 B, layout shifted, so most bytes differ), `.rodata` the same size with 204 077 bytes differing. So codegen
moved (cross-crate inlining and layout), and the guard runs. It is an identity: SAME or a defect; there is nothing to win.

**Host evidence (before the freeze).** `giveup_trace_pin` (digest 4384a209..., captured on the untouched tree 9e89f4e7) and every
`decision_trace_pin` digest unchanged in debug and release; the core's wasm32 check and deny list; `hint_deny_list` (law row moved,
ceiling 15 -> 14) and `rho_deny_list`; `sim_delivery_price`; the branch CI. Host ns bench `give_up_verdict_ns` (Docker, release,
median ns per call, BASE verbatim copy / CAND engine path): before the move `terms+give_up` 15.4-25.3 ns, after 15.3-25.3 ns, every CAND
equal to its own pre-move CAND within the run spread (the lambda = 61.5, 2-share CAND reads 25.3 before and after, above its BASE both
times).

## 1. Arms

- **A** = github main at placement (fill: 8cbe48df), **B** = github `viz-lambda-core` head (fill: 4744e3c6; at drafting 74e2ad45 =
  1dc36457 + a core test commit, no engine byte changes after 1dc36457). One binary per arm per VM, both ends of a row from one binary,
  built per RUNBOOK 3 from the crate dir (`build.sh`). Neither arm takes a flag or config the other does not.
- `ARM` per pass dir (stage 2) and `LD_SHA`/`LD_SHA_BASE` (stage 1) record each binary's sha256.

## 2. Stage 1: plan g41c (the CLAUDE.md-named guard)

- Plan 41c's registered design, statistic and gate, unchanged (status 41c, `place41b_score.py` rank-minp, PASS iff p > 0.05; cells
  c1s-400, c1d-400, c2-100, c8-100 default; BASE n = 12, CAND n = 12 per cell; 96 rows + the 2-row smoke), on the shipped machine
  (`LD_PLAN=g41c`, ADR-0086). No new number.
- **Launch gap, stated:** `loopdiag_run_all.sh` has no g41c case, so `g41c.sh` calls `loopdiag_battery.sh` directly (smoke, then the
  battery, then `loopdiag_parse.py score41c`). It runs no replacement pass: a voided slot leaves its cell short and the scorer reads
  NO VERDICT, re-run (the registered rule), never PASS.
- **No executes witness in this stage.** The battery keeps only its `KEEP_PAT` lines of the driver output; `[GIVEUP-L]` and `[DPRICE]`
  live in the per-row `/tmp/rwm-{c,s}.log`, overwritten each row. The rows are Bulk-hint (`bulk window runs=1`), every one with
  `RWM_DIAG=1`, and every cell loses packets (c1 0.10 %, c2 2.6 %, c3 4.9 %, `tools/l1/lib.sh`), so the verdict site runs on every row,
  but this stage cannot show it. Stage 2 carries the witness.

## 3. Stage 2: the off-Bulk identity cell with the executes witness (CLAUDE.md "No engine merge on a Bulk-only guard")

- `reg-rhodel-identity.md`'s rig, rows, bands and clauses for its **Realtime H** cell, unchanged: `tools/soak/intake_rows.sh` from the
  B tree, forwarded topology, row D4 + `--content-udp 600`, 120 s rows, `--diag 1`, links H, ABBA, **n = 28 per arm (56 rows)**,
  bands as registered there (Realtime H n 28: ln_gp 0.0401, ln_d_mean 0.1174, sigma 0.0003; the wider of these and the session's own).
  The row gate is that session's (`content-row2/gate.py`; not in the repo at drafting: the coordinator holds it).
- **Arm witness, every row, both arms (VOID otherwise):** both logs `[DPRICE] lambda=inf`; no `[GIVEUP]` line; every `[GIVEUP-L]`
  line `gave_up=0`; and the **executes witness** `[GIVEUP-L] judged >= 1` on at least one line of the sender's log (the moved
  `give_up`, `lambda_star` and `FlowDelay::terms` ran). `dpw.txt` per row records the counts (`giveupL_judged`, `giveupL_gave1`).
  A cell whose rows all read `giveupL_judged=0` is no guard for this change and goes to the coordinator.
- One cell, not the three of `reg-rhodel-identity.md`: Realtime H is the off-Bulk cell where the law will act (λ_RT, change (c)), and
  stage 1 + 56 rows fit one session; Auto H would push the session past 5 h.
- **C1 goodput, C2 content delay, C3 CPU (reported with the session's own bound), C4 absolute** exactly as `reg-rhodel-identity.md`
  section 3, with B's prediction P1: same CPU per packet (no thread, wake or syscall changes; the code is the same, called across a crate
  boundary).

## 4. Verdict

SAME iff stage 1 reads PASS and stage 2's C1 and C2 hold with C4 and the executes witness on every row. Any stage-1 FAIL, any C1/C2
outside its band, any C4 or witness failure is not an identity and goes to the coordinator; no merge reading on this guard alone.
NO VERDICT on stage 1 is a re-run of stage 1, not a pass.

## 5. Session

- One VM, one session, under on-VM `timeout 17400`: build (about 10 min), one unscored Realtime H smoke row per arm (stage 2 witness
  check by hand from `smoke/pass*/.../dpw.txt` before trusting the chain), stage 1 (98 rows, about 15-20 min), stage 2 (56 rows x about
  205 s = 3.2 h). Expected about 4 h.
- Launch: `launch.sh <predecessor chain.log | none>` (setsid nohup on the VM). It waits for the predecessor's `CHAIN-DONE` and an idle VM
  (no raptorpath, no rp-* netns, no lock), builds, checks `expected.sha` when present, runs the smoke rows, then `chain.sh`, which writes
  `CHAIN-DONE` at the end. Copy back with `stage.sh`, scrub (VM user, host, IP, home: 0 hits), delete the run dir, leave the VM idle.
- Kit: the session kit `kit-g41c-core\` (scratchpad, not kept) (`mktars.sh`, `build.sh`, `g41c.sh`, `driver.sh`, `chain.sh`, `launch.sh`, `stage.sh`). The
  driver is `reg-rhodel-identity.md`'s with the directory renamed and the `judged` count added to `dpw.txt`.

## Addendum: Stage 1 re-run (2026-12-29 22:58 UTC, before any stage-1 scored row): launch fixes only, no clause changed

The first stage 1 returned NO VERDICT (g41c-core.md): no scored row. Two launch defects found there are fixed; plan g41c, rows, parser, scorer, statistic, gate and PASS rule (p > 0.05) are unchanged.
1. `loopdiag_battery.sh` marks every row VOID-ONDISK unless the row binary and LD_OUTDIR are under /dev/shm. The new launcher `kit-g41c-core/g41cb.sh` installs both binaries as root into /dev/shm/g41cb/{bin,bin-base} (1777), as `loopdiag_run_all.sh` does, and sets LD_BIN, LD_BIN_BASE and LD_OUTDIR under it (results copied out afterwards).
2. `place38_parse.base_promoted()` reads LD_BASE_SHA (a commit sha; any value not starting 4926822 means BASE is promoted main, which prints the wire gauges). g41c.sh set only LD_SHA_BASE (binary sha). The launcher exports LD_BASE_SHA = 8cbe48dfaa931fa5a73bce6e7073390faeda2894 (arm A's commit), also to the scorer.
Plus run_all's plan-41c replacement pass (`place38_parse.py replacements41c`, at most 4 witness-voided slots re-run once, `LD_REPL_FILE`, tag repl): it is the harness's own registered rule for this plan, which g41c.sh had left out. Both arms are rebuilt fresh on VM1 from the same tars (A.tar e8e29abd..., B.tar 62dd056c...), binary shas checked against A 8dc4fa91..., B 6a004925.... Stage 2's result is unchanged and not re-run.

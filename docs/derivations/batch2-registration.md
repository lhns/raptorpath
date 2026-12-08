# VM batch 2: off-Bulk guard registration (DRAFT, 2026-12-07; SUPERSEDED 2026-12-08)

**Superseded** by one change per session (CLAUDE.md, 2026-12-08): see `vm-guards-after-flip.md`, `reg-inflight-main.md` and `reg-cleanup-cpu.md`. Kept as the record of the host identity runs, the in-flight screen and the span-bound finding (§13).

Form: `guard-offbulk.md` (offbulk-v2), law variant, batched (§6.1, CLAUDE.md "VM guards are batched"). Pattern: `batch1-vm-guard-registration.md` (branch `batch1-reg`, `f1afd8cc`). T-send's owed stages: `realtime-goodput-098.md` §7.8 (branch `rt098-design`).

**Status: DRAFT, not registered.** Nothing here has touched the VM. Values from stored rows are post hoc; the sim screen of §5.2 was committed before its rows. The registration commit carries the owner's answers to §11 and the pins of §1.

## Revision 3 (base moved to main, 2026-12-08)

The owner merged the flip alone to main (`b557edae`, merge `fc41ffd0`; engine identical to `default-flip` `accbe909`). Rejoin and T-send are not on main and follow on their own guards. Batch 2's base is now **plain main**. This revision supersedes revisions 1 and 2 where they disagree; sections below that still name `rejoin-fix3`, `b45bf970`, T-send, B0, TF, TH or `sim_rejoin` describe the earlier base and are kept as the record.

- **Branch `batch2-main`** (from `github/main`). Engine commits: the same segments as revision 2, re-picked from their **source commits** where the rejoin merge had changed them. On main the io_owner commits apply as written (`42650280`, `e7081312`, `185c9db5`, `bea723ca`): no rejoin deadline in `want_dl`, no generation-swap guard, the `qwin` store-on-change keeps the source's cached `last_qwin` (main has no swap that zeroes `qwin`). `98812e89` applies as written (its per-batch wire mirror calls `sched.mirror_wire_rtts(|id| transport.wire_rtt(id))`, main's form). The packer-timer split (`1b64848c` there), the gauges, the in-flight fix and its host tests follow; `sim_truth`'s ack-stall cell uses `SIM_BLACKOUT` (the source branch's seam, added to `sim_support` here; main has no `SIM_BLACKOUT_DGRAM`).
- **Tools.** Main has no off-Bulk or stack harness. `tools/l1` is imported whole from `batch2-stack2` in one tools-only commit (the off-Bulk, stack and batch-2 harness, and the rejoin and T-send tools they share code with). That is an open decision (below).
- **Segments and seats on `batch2-main`:** A `b2m-segA`; B′ = KCPU `b2m-segB`; MID = S−1 `b2m-mid` (B′ plus the gauges); CAND = S `b2m-engine` (MID plus the in-flight fix). BASE = main `b557edae`.
- **Dropped with T-send:** the B0 arm, stages TF and TH, the T-send row witness and `RWM_RATE_TSEND` in the arm env. T-send's owed stages go back to T-send's own guard.
- **Arms:** B, S−1, S at every off-Bulk cell; K at stage D only.
- **Budget** (form §7 row times, n and row lengths unchanged): session 1 = G 2 930, A (B, S−1, S at c2 and c8) 72 × 80 = 5 760, R 36 × 30 = 1 080, installs 260, replacements 2 400: **12 430 s (3.45 h), `LD_HARD` launch + 4 h**; session 2 = P 2 700, M 2 880, E 36 × 65 = 2 340, installs 260, replacements 1 800: **9 980 s (2.8 h), launch + 3.25 h**; session 3 = C 5 760, D 1 920, installs 260, replacements 2 400: **10 340 s (2.9 h), launch + 3.25 h**; rehearsal 9 340 s (launch + 2.75 h).
- **Identity on main:** §2.4 below. `sim_rejoin` does not exist on main, so only `sim_full_store` is run.
- **Open decision 11 (new): the harness import.** The batch-2 harness sits on top of the stack and off-Bulk harness, which reached the rejoin lineage and not main. Importing it whole with the engine stack is the simplest path; the alternative is to land the off-Bulk harness on main first as its own tools change.

## Revision 2 (coordinator's decisions, 2026-12-07)

This revision supersedes the first draft where they disagree. The engine stack is now branch **`batch2-stack2`** (pushed beside `batch2-stack`, which is kept unchanged as the record of the first draft).
- **Segment D is dropped** (decision 0). The span bound wedges a ρ < 1 transfer after an outage (finding in §13). It returns only with a fix and a ρ < 1 outage completion test. The members are now seven: M0 to M6; the in-flight fix is the last member.
- **`98812e89` is split** (decision 0b): the Realtime change is its persistent packer `Sleep`, not the merged per-batch wire mirror. With the packer timer restored to a per-turn sleep and everything else of `98812e89` kept, Realtime rows are identical to segment A (§2.1, row B′). The persistent `Sleep` leaves this batch (commit `1b64848c`); it is a candidate for its own default-off switch later.
- **Arms:** B; **S−1 = segment B′ plus the gauges** (`b2s2-mid`); **S = S−1 plus the in-flight fix** (`b2s2-engine`). S against S−1 now isolates the in-flight fix; S−1 against B carries segments A, B′ and the gauges with the five switches on.
- **The in-flight fix stays in** (decision 4): at N = 1 no reader acts (`atcwnd` 0, the repair cap reads the gate's spare); at N = 2 (A c8) its effect is a reported reading with no-harm bands (§5.3).
- **Stage E reports without R2** (decision 10): `[ACCT]` exists only in test-seams builds, so E's U and `oldest_unchanged_max` are not read on these release rows; E reports delivered fraction and CPU per delivered GB, S against B and B against B0.
- **No rebase yet** (decision 9). The base moves when the rejoin session merges; §1.2 gives the mechanical move.
- Decisions 1-3 and 5-8 stand as drafted in §11.

## 0. Short answer (first draft)

- **Base.** B = `rejoin-fix3` `b45bf970` (the flip, the rejoin fix, T-send default-on): main after the rejoin merge. If the rejoin session fails, the base is `rejoin-fix2` and the stack moves by `git rebase --onto github/rejoin-fix2 github/rejoin-fix3 batch2-stack` (§1.2); T-send's stages then leave this batch.
- **Stack** (`batch2-stack`, linear, in this order): A cleanup (zero-behaviour), B the five default-off switches with the sender CPU work, C the in-flight count fix, D the receiver's reorder span bound, then G the switch gauges (printed only with the switch on) and two test fixes. Host trace identity per segment is §2.
- **Two findings from the identity (§2) that change the batch:** `98812e89` (segment B) moves Realtime decisions though it claims none, and **segment D wedges a ρ < 1 transfer after a 40 s outage** (`sim_rejoin` row 47710: the in-order ack stops at 30 558 of 151 823). Segment D should not go to the VM as built (§11, decision 0).
- **Arms.** B (BASE, default env); **S−1** (MID = segment C's tip, the five switches on); **S** (CAND = the tip, the five switches on), scored against B. Two same-binary arms serve one stage family each: **B0** = BASE with `RWM_RATE_TSEND=0` (T-send's reference) and **K** = KCPU (segment B's tip, switches off) on the CPU stage only.
- **Members and their gauges** (§3): eight members, each with its own token, ran condition and predicted cells. Five switch members read their new execution-witness counters; the in-flight fix reads `infl=`, T-count and IFD-ID; the span bound is an identity member (`reorder_refused=` 0 on every row, S = S−1).
- **Stages.** Session 1: G (41d, S v B), A (c2, c8), R. Session 2: P, M, E. Session 3: C (c2, c8, S only), D (CPU, diagnostics off, K v B), TF (frames) and TH (headroom) for T-send. T-send's Auto identity and ρ < 1 stages ride as the B0 arm at A c2 and at E. Full n (12 + 12, seeds 42 and 7) and the form's row lengths everywhere; no row is shortened.
- **Scored:** only S against B on the form's family (A c2, R, P, M scored; A c8 held as a veto), plus each member's own gauge. Everything else is reported.
- **Budget** (§8): a rehearsal (9 340 s with the tools tests) and three sessions, worst 13 390 / 10 760 / 11 780 s, each `LD_HARD` = launch + 4.25 h or less, all under the five-hour cap.
- **Harness:** `tools/l1` on this branch (§10).
## 1. Stack, seats and pins

### 1.1 The stack (cumulative order)

| segment | content (source branch, all from the old base `1d3b4cd8`) | commits | claim |
|---|---|---|---|
| A | `bbr-gate-cleanup` `bea723ca` without its three switch commits (bbr_rs splits and deletions, the gate's code moves, io_owner's line layout, one timer deadline); then `recv-cleanup` `fc186666` up to `2b7d867d` (receiver refactors, the shared repair-header parser, eta/lat books, the request arm (A) timer, which is default-off), first-parent, its four sub-branch merges applied as one commit each | 30 | zero behaviour |
| B | the switches `RWM_BBRRS_IDLE_RESTART`, `RWM_BBRRS_PROBERTT_NOFULL`, `RWM_HOFF_QWIN_AFTER` (`bbr-gate-cleanup`), then `sender-fixes` `7cbad7eb`'s six commits (`RWM_FATE_SPAN`, `RWM_TAPER_CADENCE`, and the CPU work: the BOCD quantile memo, the persistent packer and shutdown futures, the per-batch wire-RTT mirror, placement's reused softmax buffer) | 9 | zero behaviour with every switch off |
| C | `inflight-fix` `0ab56178` and its host tests `inflight-host` `3e0c7ea6`, merges skipped (roadmap hunks dropped; the coordinator edits `nodes.yaml`) | 24 | behaviour change (E15) |
| ~~D~~ | `recv-cleanup`'s reorder span bound: `e65689b8` to `fc186666`. **Dropped in revision 2** (§13) | 8 | wedges ρ < 1 after an outage (§2.2) |
| B′ (revision 2) | segment B plus `1b64848c`: the packer flush timer back to a per-turn sleep | 1 | zero behaviour with every switch off (§2.1) |
| G and fixes | the registration's first commit; one gauge-only commit (an execution-witness counter per switch, printed only while that switch is on, §3); the rejoin base's test fixes (`sim_reorder_span` sized to 1 MB so it reads a `[CTLD]` tick; `test_plan69` reads the new scrub header) | 3 | zero behaviour in both switch states (§2.1 tip row) |

**Deviation from the requested order, stated:** `98812e89` carries both the two sender switch bodies and the sender CPU items in one commit, so the sender CPU work sits in segment B, not A. No arm sees the difference: every seat is a segment tip, and A and B are both zero-behaviour with the switches off.

**Merge resolutions that are not mechanical** (all on `io_owner.rs`, against the rejoin owner loop):
- the `qwin` store on change compares against the atomic, not a cached `last_qwin`: `begin_generation` zeroes `qwin`, and an unchanged window must be stored again after a swap (test `the_window_is_republished_after_a_swap_zeroes_it`);
- the owner's one timer deadline is the earliest of the rejoin clock, the shim's release and the republish timer (`owner_timer_deadline(.., rejoin_dl)`, test `the_owner_deadline_includes_the_rejoin_clock`); the rejoin block's own reset and its memo invalidation are gone, which moves timer wakes after a rejoin ends, on death rows only;
- `RWM_HOFF_QWIN_AFTER`'s store site follows the rejoin probe's current-generation check (a stale connection's acks store nothing in either order);
- the per-batch wire mirror calls the rejoin base's `transport.mirror_wire_rtts(out, sched)` once per drained batch;
- `sim_truth`'s ack-stall cell uses the rejoin base's `SIM_BLACKOUT_DGRAM` (seconds) instead of the branch's `SIM_BLACKOUT` (milliseconds).

### 1.2 If the base moves to `rejoin-fix2`

`git rebase --onto github/rejoin-fix2 github/rejoin-fix3 batch2-stack`. A dry run (branch `b2-rf2-dry`, not compiled) rebased the 72 engine commits with one conflict, `ci.yml`'s sim list (T-send's `sim_rate_tsend` absent there). T-send's stages (TF, TH, the B0 arm) then leave this registration, and B's pin becomes `rejoin-fix2`. That is an amendment before the rehearsal.

**Revision 2: the base move, prepared (decision 9; not done).** `batch2-stack2` is engine commits `b45bf970..b2s2-engine` (`202f0d38`) followed by tools and docs commits only. Dry runs on 2026-12-07 (`git rebase --onto <base> b45bf970`, not compiled):
- onto `github/rejoin-fix3` (`1e53fcf4`, five commits past `b45bf970`, tools and docs only): the whole branch rebases with **no conflict**;
- onto `github/rejoin-fix2` (`a151e9a8`): the engine commits rebase with **no conflict**; the tools commits conflict in `loopdiag_run_all.sh` (the CRLF guard list names `s_rejoin_r.py`, which exists only on `rejoin-fix3`), and `offbulk_b2.py`'s T-send witness imports `s_rejoin_r`. On that base T-send's stages and the B0 arm leave the batch (above), so the move is: rebase the engine part, drop B0, TF and TH from §12, and re-pick the harness with the T-send witness removed.
After either move: re-pin BASE, re-run §2.1's B′ and tip rows against the new base (one build each, fresh volumes), CI.

### 1.3 Seats

| seat | build | arms |
|---|---|---|
| **BASE** | main after the rejoin merge (today `b45bf970`; pinned at the merge) | B; B0 (`RWM_RATE_TSEND=0`) |
| **KCPU** | `batch2-stack2` at segment B′ (`b2s2-segB`, `1b64848c`) | K (stage D only, every switch off) |
| **MID** | `batch2-stack2` at B′ plus the gauges (`b2s2-mid`, `cebdd6ad`) | S−1 |
| **CAND** | `batch2-stack2` with the in-flight fix (`b2s2-engine`, `202f0d38`; the tools and docs commits after it change no engine byte) | S |

- **Arm env.** S−1 and S set `RWM_BBRRS_IDLE_RESTART=1 RWM_BBRRS_PROBERTT_NOFULL=1 RWM_HOFF_QWIN_AFTER=1 RWM_FATE_SPAN=1 RWM_TAPER_CADENCE=1` on every row. B0 sets `RWM_RATE_TSEND=0`. B and K set none. Every row also runs the form's `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1` (stage D: `RWM_DIAG=0`, §6). All six names are scrubbed (`env -u`) before the arm env on every row.
- **Machine.** Every arm runs the shipped default (`bbr_rs` plus the hand-off gate; the battery's `new` machine with no pin). No arm sets a CC or gate token.
- **Pins at the rehearsal, before any scored row:** the four release shas (pairwise distinct, else `ABORT-BUILD`), CAND's engine-tree digest, the tools-manifest hash.
- **Seat strings** (must / must not): BASE has ` tsend=x` and none of `ifd=`, `reorder_refused=`, `RWM_FATE_SPAN`; KCPU has `RWM_FATE_SPAN` and none of `qidr=`, `ifd=`, `reorder_refused=`; MID has `ifd=` and `qidr=` and not `reorder_refused=`; CAND has all three.
- **Release binary.** Every segment carries `binid: expected-change` lines from its source commits; the wasm model is untouched (no golden re-capture).
## 2. Host trace identity with every new switch off

**Recipe** (the rejoin registration's `idre` recipe, unchanged): the sim test binaries `sim_full_store` and `sim_rejoin`, built `--release --features sim,test-seams` with `RUSTFLAGS="--cfg tokio_unstable"`, one fresh Docker target volume per commit (named by the commit's sha, removed after the copy), the fixed `sim_full_store.rs` harness copied into every tree. `sim_full_store` rows: c8-100, W256 and W304, seeds 301-325, Bulk, Auto and Realtime (`FS_HINT`). The only env is the recipe's own (`RWM_TEST_PLACE_WIN=152.6,95.4`, `RWM_STORE_PATH_POOL=W/2`); no switch is set. Raw client `c.log` compared byte for byte. `sim_rejoin`: the whole non-ignored suite (33 tests), every row's log dumped (`RJ_DUMP`, 60 rows); B against B was run twice first and is byte-stable (60 of 60). Evidence: `scratchpad/b2id` (host only).

### 2.1 `sim_full_store`, each segment against the one before

| comparison | Bulk | Auto | Realtime | reading |
|---|---|---|---|---|
| A (`f03833a5`) v B (`b45bf970`) | 0 / 50 | 0 / 50 | **50 / 50** | not identical at Bulk and Auto: **one sim-seed draw, not a decision.** `cc2aa727` (bbr_rs: delete the inert gain cycle) removed `BbrRs`'s `random_number_generator: crate::clock::std_rng()`, which under the sim draws from the global seeded stream (`clock.rs:77`), so every later seeded draw shifts. Proof: segment A plus one line restoring that draw (`let _ = crate::clock::std_rng();`, probe commit `a1f59963`, not for merge) reads **20 / 20 identical** to B at Bulk and Auto (W256 and W304, seeds 301-305). In a release build the draw is OS entropy and feeds nothing |
| B (`4c1e8e43`) v A | **50 / 50** | **50 / 50** | **0 / 50** | not identical at Realtime: bisected to **`98812e89`** (sender CPU work and switch bodies): its parent pick `38f0e000` reads 3 / 3 identical to A at Realtime. The first difference is at t = 0.2 s, in `sig_us` and `rvar_us` (the wire-RTT signal) and `flush=`. Two candidates, not split here: the per-batch wire-RTT mirror **as merged here** (it now gates the rejoin base's `transport.mirror_wire_rtts(out, sched)`, a merge resolution, not the source commit's code), and the persistent packer `Sleep` (packing runs at Realtime only). The source commit claimed "decisions unchanged" |
| **B′ (`1b64848c`, revision 2) v A** | 5 / 5 | 5 / 5 | **50 / 50** | identical: with the packer timer back to a per-turn sleep and the rest of `98812e89` kept (the per-batch wire mirror included), segment B is decision-identical to A. The split: a probe with only the mirror made per-message again still differed (0 / 3); a probe with only the per-turn packer sleep restored read 3 / 3. `sim_rejoin` B′ v A: 60 / 60 (gauge lines stripped) |
| C (`611549cc`) v B | 0 / 50 | 0 / 50 | 0 / 50 | the in-flight fix: decisions differ (the `cum=` series differ on all 100 Bulk and Auto rows: two legs, so placement's load term reads the count). Expected |
| D (`db568f70`) v C | **50 / 50** | **50 / 50** | **50 / 50** | identical: no `sim_full_store` row reaches the span bound |
| tip (`17e34ecb`: + gauges G + test fixes) v D | 10 / 10 | 10 / 10 | 10 / 10 | identical (W256 and W304, seeds 301-305): the gauges print nothing with the switches off |

Binary shas (`sim_full_store` / `sim_rejoin`), distinct per tree as required: B `c392a18f` / `de73adcc`, A `2856767b` / `23e3d6ab`, B-seg `1d189a66` / `c4c64849`, C `cec0e11e` / `3402b89e`, D `36bc2740` / `9fd79bfc`, tip `1a4a1a17` / `7ab9200e`.

### 2.2 `sim_rejoin` (60 rows; gauge-only lines and tokens stripped: `[GATES]`, `[HOFF]`, `[SUMCAP]`, `[DCAP]`, `ifd=`, `rwz=`, `swp=`, `reorder_refused=`)

| comparison | identical | reading |
|---|---|---|
| A v B | 0 / 60 | the same seed-stream shift as 2.1 (every rejoin row runs bbr_rs) plus `[WIDLE]`'s first-window fix (`396947fb`, gauge) |
| B-seg v A | 55 / 60 | rows 47700, 47710, 47920, 47930, 48450 (Realtime and paced rows) differ: `98812e89`, as in 2.1 |
| C v B-seg | 4 / 60 | the in-flight fix, expected |
| **D v C** | **59 / 60** | **row 47710 (`t7_at_realtime_server_to_client_outage_returns_within_the_attempt_bound`: N = 1, Realtime, ρ < 1, 2 % loss, a 40 s server-to-client outage): after the leg returns, the receiver's span bound refuses 69 134 symbols and the in-order ack stops at 30 558 for the rest of the run (C reaches 151 823, the whole object, by 118 s).** The test passes because it asserts the return, not completion. Mechanism (a hypothesis; the refusing site and the frontier's stuck hole are not identified): a refused symbol is "neither recorded nor acked" and the design relies on the sender re-sending it once the frontier advances; at ρ < 1 the sender may have evicted it, so the frontier never advances (§11) |
| tip v D | 60 / 60 (raw) | identical |

### 2.3 Per-commit reading

Every commit inside A and B was not run separately (about 40 commits at about 35 min each does not fit); segment tips were run in full and the two non-identical segments were bisected to one commit each. Commits claimed zero-behaviour that are not trace-identical: **`cc2aa727`** (sim seed-stream draw only; decisions identical, proven by the probe) and **`98812e89`** (Realtime decisions move; cause not yet split). `e7081312`'s rejoin-timer change (death rows only) is not read separately: A v B on `sim_rejoin` is masked by the seed shift. D v C's single difference is the span bound's own. **Not verified on a trace:** the hand-merged `qwin` store and `want_dl` deadline (§1.1) act on generation swaps and rejoin timers, which only `sim_rejoin` exercises, and there A against B is masked by the seed shift; they rest on their unit tests and the suite's 33 passing tests.
## 3. Members: gauge, ran condition, prediction

Each member names its own gauge and registers its prediction here (form §6.1). A member whose gauge reads silent on every S row of its predicted cells reads `GUARD-BLIND-<member>`: the batch cannot merge that member, whatever S against B reads. ACTS for a switch member is its execution witness: the counter's changed-path count (field 1) > 0 on every live S row of at least one predicted cell. B cannot read these counters (the code path does not exist there), so no rank-sum is drawn for them; this is the form's "registration names BASE's reading" case with BASE's reading 0 by construction.

| # | member (segment) | gauge, where | ran on S | predicted ACTS cells | predicted outcome |
|---|---|---|---|---|---|
| M0 | cleanup and sender CPU (A, B) | none (no decision changes): host identity (§2) and stage D | | D | `cpu_cli/GB` K/B ≤ 1.00 (D) |
| M1 | `RWM_BBRRS_IDLE_RESTART` | `qidr=<restarts>` per path on `[QCC]` | > 0 | A, R, P, E (sim, switches on: `qidr` 0-6 per path at Bulk and Auto, 20-38 at Realtime) | none claimed; `qbw` (b̂) at P reported, up |
| M2 | `RWM_BBRRS_PROBERTT_NOFULL` | `qnfs=<skips>` per path on `[QCC]` | > 0 | A c2, M (sim: `qnfs` 2-7 per path at Bulk and Auto, 0 at Realtime; the sim's legs stay in Startup, a known sim limit, so the VM count may be lower) | none |
| M3 | `RWM_HOFF_QWIN_AFTER` | `qwa=<moved>/<ends>` on `[HOFF]` | field 1 > 0 | A, R, M, P (the gate is on everywhere; the window moves inside `on_end_acks` in every growth phase) | none |
| M4 | `RWM_FATE_SPAN` | `fsp=<differ>/<repairs>` on `[DIAG]` | field 1 > 0 | A, R, M (repair slots sent) | none claimed: placement's fate term reads the generated range |
| M5 | `RWM_TAPER_CADENCE` | `tpc=<differ>/<calls>` on `[DIAG]` | field 1 > 0 | R, E (`emit_batch_on` is false at Realtime, `use_packing`, and at ρ < 1) | none; it retires a hint-keyed refresh (`use_packing`), so its continuity is read at C's Realtime preset |
| M6 | the in-flight count (C) | `infl=` (every arm), T-count, IFD-ID (`ifd=`, `rwz=`, `swp=` on S−1 and S) | post-boot max of `infl=` > 0 | §5.3, from the screen of §5.2 | §5.3 |
| ~~M7~~ (dropped, §13) | the reorder span bound (D) | `reorder_refused=` on `[CTLD]` (S only) | printed | none: identity member | `reorder_refused=` = 0 on every S row; S = S−1 two-sided at every pool (§4.3). **Refuted on the host for outage rows** (§2.2: 69 134 refusals and a wedge on `sim_rejoin` row 47710); holds on the no-outage `sim_full_store` rows |

- **Gauge commit (segment G).** The five counters print only while their switch is on, so B, K and every switch-off identity row print nothing new (the §2 identity holds by construction, re-checked on the tip). Each counts where the switch changed the path: M1 the drained-pipe restarts it performed (`bbr_rs.rs`, `note_idle` from the switch's branch); M2 the round starts whose full-bandwidth test it skipped inside ProbeRtt; M3 the ack ends where the inner `on_end_acks` moved the window (the stale publish the old order made); M4 the repairs whose generated range differs from the window span; M5 the refresh decisions that differ from the switch-off rule.
- **Switches-on sim check** (the tip binary, the five switches set, c8-like W256 seeds 301-302 per hint; `scratchpad/b2id/run-tipon-*`): all five tokens print in real logs. Bulk / Auto / Realtime, last values: `qidr` 0-6 / 0-6 / 20-38 per path; `qnfs` 2-7 / 2-6 / 0; `qwa` 394-395/23 018-23 116, 387-402/24 185-24 433, 6 512-6 864/101 723-102 191; `fsp` 0/0 (no repair at Bulk), 28 003-31 001 / 28 003-31 001 at Auto (every repair: the generated range always differs from the window span), 0/0 at Realtime ρ < 1 (the count sits in the reliable branch); `tpc` 0 of about 506 000 calls at Bulk and Auto, 1 195 594-1 195 597 of 1 214 575 at Realtime. The predicted cells follow these readings; R is ρ = 1 Realtime, so `fsp` and `tpc` are both expected there.
- **Attribution among the switches is not possible here.** S−1 and S both run all five, so the reported S−1 against B carries all of segments A, B, G and C. A scored failure with S−1 against B reading it too is attributed to "segments A to C" and the members are separated by a later session if needed. This is the cost of three arms (the brief's constraint) and is accepted before any row.
## 4. Stages, cells, arms; the statistic

### 4.1 Stages

Required stages (hand closure, form §2.2 interim; gate 1's reviewer re-derives it): the in-flight count's E15 closure gives A, R, P, M, E, C (c2 and c8: K05 reads `multipath`), as batch 1 §2 found; the switches add nothing outside it (M1 to M3 are CC and gate inputs read at every off-Bulk stage, M4 reads ρ_fate (E), M5 reads the hint (C at Realtime)); the span bound reads `eviction` (E). L is not required (no closure row reads `low-rate-accounting`; batch 1 needed it for the loss feed, which is not here).

| stage | cell, hint, ρ, size | arms | n per arm | session | role |
|---|---|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, S | 12 per cell | 1 | 41d's rule, S scored; S−1 not run (GZ dropped, stated) |
| A | c2-100 and c8-100, Auto, ρ = 1, 600 MB, timeout 200 s | B, S−1, S; **B0 at c2 only** | 12 | 1 | scored (c2); c8 held (veto); B0 is T-send's Auto identity (§6) |
| R | c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s | B, S−1, S | 12 | 1 | scored |
| P | c2-100, Auto, paced 70 Mbit/s (PC), ρ = 1 | B, S−1, S | 12 | 2 | scored |
| M | c2-100, Auto carrier, `RWM_DELTA=0.05`, ρ = 1, 600 MB | B, S−1, S | 12 | 2 | scored |
| E | c2-100, Realtime, evicting (no `--window-reliable`), paced 35 Mbit/s (PM), 262.5 MB | B, S−1, S; **B0** | 12 | 2 | R2-HOLD on S v B (§7); B0 is T-send's ρ < 1 stage |
| C | §51 T1 on S only: Bulk, Auto, Realtime presets, P/1.02 v P·1.02, c2-100 and c8-100 | S | 6 v 6 per preset and cell | 3 | FAIL at a preset iff p ≤ 0.05/3, confirmed |
| D | c2-100, Auto, ρ = 1, 600 MB, timeout 200 s, `RWM_DIAG=0` | B, K | 12 | 3 | M0's CPU (§6) |
| TF | frames: c2-100, Realtime, ρ = 1, `RWM_PERF_BURST=200/33+70000` (52.6 MB) and `400/33+70000` (70.6 MB) | B, B0 | 6 per k | 3 | T-send, reported |
| TH | headroom: c2-100, Realtime, ρ = 1, 100 MB, `RWM_PERF_RATE_MBIT=70` | B, B0 | 6 | 3 | T-send, reported |

- **Order.** Each group runs every arm of the stage once per cell, in the arm order `random.Random("ob-order:7212:<stage>:<g>:<cell>")`, each arm from a fresh sha-checked copy of its seat in the slot drawn by `random.Random("ob-slot:7212:<stage>:<g>")` (batch 1's design, new seed 7212). C keeps plan 51's rotation (one seat).
- **Seeds** 42 and 7 (6 groups each); confirmation 43 and 8, the argmin pool alone, its own session (form §3.3).
- **Never shortened.** Sizes, timeouts and n are the form's; TF and TH take §7.8's cells (the sim screen's `f200_s`, `f400_s`, `p70_s`) at §7.8's n.

### 4.2 Scored: S against B

- **Family:** the form's §3.2 pools: A c2, R c2, M c2 (goodput, `cpu_cli/GB`, `cpu_srv/GB`, `inorder_delay_mean`), P c2 (wire overhead in place of goodput), and A c8 as a held veto (its four plus T-loss not worse). Rank-minp, one-sided (S worse), stratified within seed, exact null (every within-seed labelling), N_PERM unused. `CALIBRATION-OWED` unless the A/A session has run.
- **Decision readouts** (coded share, in-order delay; two-sided at 0.05/k, k = 4): predicted directions are member 6's (§5.3); every switch member predicts none, and M7 predicts S = S−1.
- **Absolute clauses** (form §5): T-loss on every arm (A c8 held), T-complete (R, M), IFD-ID exact on S−1 and S at every stage (§5.3), T-count banded only if the screen's I2 holds (§5.3).
- **Score only what each change should move.** A member is read on its own gauge at its predicted cells (§3); its other cells are printed. The switch members claim no outcome, so their outcome clauses are the family's, unchanged, and nothing else is scored for them.

### 4.3 Attribution and the identity member

- A scored S-against-B failure, or an absolute clause, is read through S−1 at the same clause (one-sided, p ≤ 0.05): S−1 against B reads it, S against S−1 does not → segments A, B′ and the switches (M0-M5, not separable); S against S−1 reads it, S−1 against B does not → M6 (the in-flight fix); both → both, named; neither → an interaction, all held.
- **M7 is dropped** (revision 2, §13).
## 5. Member M6: the in-flight count (E15)

### 5.1 The changed law

`I_i = n_i − E_i − T_i` (paper §5.7, `4a9c90ca`): every per-path sequence charged at `BatchCounter::next_charged`, the leak guard deleted. Formula and provenance: `inflight-count.md` §5. IFD-ID (`infl_i − ifd_i = m_rwz,i − m_swp,i`, exact on every post-boot tick and path) and the rule-18 verdicts on the release floor and the sweep horizon are batch 1's §5.2-§5.3, unchanged.

### 5.2 Sim screen of member 1 alone on the new default (registered 2026-12-07, before any screen row)

**Why.** Batch 1's predictions for the in-flight fix were made on the legacy machine (stock quinn CC, gate off). On the flipped default (`bbr_rs` plus the hand-off gate) the repair cap's spare is the gate's (`net/emit_source.rs:618`: `spare = if ctx.hg.on() { ctx.hg.spare_all() } else { sched.spare_capacity() }`), so K04's spare no longer reads the count. The count's remaining readers are `PathState::available()` (the path filter of every source and repair pick, `scheduler/mod.rs`, Copa's cwnd minus the count) and the placement load term `I/W` (`path.rs:448`, multipath only). Batch 1's "coded share down through the spare clamp" (§4.3 there) cannot happen on this default; the screen asks what does.

**Builds.** K′ = `batch2-stack` at the segment-B tip (cleanup plus the five switches, all off) with segment C's `tests/sim_truth.rs` copied in (test file only); S−1 = the segment-C tip. Default env on both (the new machine), every switch off. One build each, fresh target volume.

**Cells** (`tests/sim_truth.rs`, unchanged): `report_count_over_sout` (Auto and Bulk at 1.3 % loss, Auto at 5 % and 10 %, Bulk at 10 %; seeds 42, 43, 44; one path, paced 20 Mbit/s, ρ = 1) and `report_realtime_count_against_cwnd` (Realtime ρ < 1, c2-like leg, paced 80 Mbit/s, seeds 1-6). On S−1 only, the asserted tests: `clean_paced_count_covers_the_link`, `lossy_paced_count_covers_the_link`, `..._off_bulk`, `..._at_two_paths`, `ifd_identity_holds_every_tick_bulk`, `..._auto`, `..._at_two_paths`.

| # | reading | line |
|---|---|---|
| I1 | the seven asserted tests on S−1 | all pass (the count covers the link and IFD-ID is exact with both mass terms non-zero, on the new default) |
| I2 | `[SOUT]` per-seed infl/sout median, Auto and Bulk at 1.3 % | S−1 in [0.90, 1.10] on every seed; K′ below 0.50 on every seed (the dishonest count) |
| I3 | `[RT]` `atcwnd` (share of post-boot ticks with infl ≥ cwnd, i.e. `available()` = 0) | reported: S−1 against K′ per seed. S−1 > K′ on ≥ 4 of 6 seeds means the count's path filter binds on the new default (the reader acts); otherwise member 1 has no acting reader at Realtime N = 1 |
| I4 | `[RT]` `ack_mbit` S−1 / K′ | median over the 6 seeds ≥ 0.98, and ≥ 0.98 on ≥ 4 of 6 |
| I5 | `[RT]` `inorder_p50` S−1 / K′ | median ≤ 1.05 |
| R1 | `[RT]` `cod`, `pslot`, `inorder_p99`; `[SOUT]` coded share at every loss | reported |

**Decision.** The screen passes if I1, I2, I4 and I5 hold; a pass keeps member 1 in the batch with the predictions of §5.3 rewritten from these rows. I3 sets member 1's predicted ACTS cells on the VM: with I3 holding, Realtime cells (R, E) are predicted to move `infl=` and the outcome readouts; without it, member 1's VM witness is `infl=` and T-count alone and its outcome prediction is "none". A failure of I4 or I5 is reported to the coordinator before any VM time (member 1 would cost goodput or delay on the new default).

### 5.2a Screen results (2026-12-07, scored as registered in 5.2)

Builds: K′ `sim_truth` binary `5ab0e866…` (segment B tip `4c1e8e43` with segment C's `sim_truth.rs`), S−1 `f6f85767…` (segment C tip `611549cc`), fresh volumes. Every row ran to its end; per-seed lines are in the run logs (`scratchpad/b2id/scr-scrK`, `scr-scrM`; host evidence, not committed).

| # | result | verdict |
|---|---|---|
| I1 | all seven asserted tests pass on S−1 (count covers the link at Bulk, Auto and N = 2; IFD-ID exact at Bulk, Auto and N = 2) | **holds** |
| I2 | 1.3 % loss, per seed 42 / 43 / 44: S−1 Auto 1.051 / 1.036 / 1.044, Bulk 1.000 / 1.000 / 1.000; K′ Auto 0.123 / 0.136 / 0.119, Bulk 0.105 / 0.117 / 0.105 | **holds** |
| I3 | `atcwnd` = 0.000 on all 6 seeds on both builds | **fails**: the count's path filter never binds at Realtime N = 1 on the new default |
| I4 | `ack_mbit` S−1 / K′ = 1.000 on all 6 seeds (65.78-66.07 Mbit/s) | **holds** |
| I5 | `inorder_p50` S−1 / K′: 1.000 on 5 seeds, 0.959 on seed 2 (median 1.000) | **holds** |
| R1 | coded share identical on every `[SOUT]` cell (1.3 % Auto 0.055 / 0.049 / 0.048 on both; 10 % Auto 0.177-0.183 on both); `[RT]` seeds 1, 3, 5, 6 identical in every field, seeds 2 and 4 differ in `cwnd_med`, `pslot` and `inorder` by < 1 %. Reported: infl/sout at higher loss reads above 1.10 on S−1 (Auto 5 %: 1.117-1.129; Auto 10 %: 1.241-1.270; Bulk 10 %: 1.051-1.062) | reported |

**Verdict: the screen passes as registered, but I4 and I5 are weak:** on 4 of 6 Realtime seeds K′ and S−1 are identical in every field, `infl_med` included, so the fix did not change the Realtime count there and those seeds are not exercised. The count is made honest at Bulk and Auto (I2), and **no reader of the count acts at N = 1**: the repair cap reads the gate's spare, and `available()` never reaches 0 (I3). Its only remaining reader is placement's load term at N ≥ 2.

### 5.3 Member M6's predictions on the new default (from 5.2a)

- **Gauge and witness:** `infl=` post-boot median up, S−1 and S against B, at A c2 and M c2 (ACTS cells, k = 2); IFD-ID exact on every S−1 and S row (the absolute clause; unchanged from batch 1).
- **T-count is reported, not banded.** The sim reads infl/sout above 1.10 once link loss passes a few percent (the count holds recovery and repair sends that `sout` does not), and the VM's c2 leg loses about 2.5 % in runs. Banding [0.90, 1.10] would test the band, not the fix. Reported on every arm at A c2 and M c2 with B's reading beside it.
- **Outcomes at N = 1 (A c2, R, P, M, E): none.** Coded share and in-order delay: predicted none (the screen's R1, I4, I5).
- **A c8 (N = 2, held veto):** the load term reads the honest count, so placement moves. Host evidence (§2.1's rows, segment C against B, c8-like two legs, 50 rows per hint): the `cum=` series differ on every Bulk and Auto row; the last tick's time C/B has median 1.002 (Bulk, range 0.984-1.018) and 1.004 (Auto, 0.984-1.026); acked C/B 1.000 (0.995-1.006); Auto coded share 0.0553 → 0.0539. Realtime rows end at `virtual_limit` with identical final `cum=`. Predicted at A c8: no outcome move beyond the family's noise; coded share down slightly (reported).
- **A c8 readings and no-harm bands (revision 2, decision 4).** Reported, S against S−1 (the in-flight fix alone, both with the switches on) and S against B: goodput, in-order delay, coded share, `cpu_cli/GB`, and each leg's share of sent datagrams (placement, from the `p<i>:` blocks). **No-harm bands** on the medians, S/S−1: goodput ≥ 0.97 (the sim's completion time spread ±2.6 %), coded share ≤ 1.10, in-order delay ≤ 1.25 (c8 delay spread, form §3.1 reason 2), `cpu_cli/GB` ≤ 1.05. A band outside reads `M6-HARM-<clause>`, which holds M6 for the owner; inside, the reading is reported. They are reported bands, not family clauses: A c8 stays a held veto pool for S against B.
- **At N = 1** no reader of the count acts on the new default (`atcwnd` = 0 in the screen; the repair cap reads the gate's spare). M6's N = 1 cells carry its gauge and IFD-ID only.
- **Consequence for the batch:** M6 merges on its gauge, IFD-ID and no regression; it supplies no outcome ACTS. That is the open question Fable raised, now answered by the screen: on the new default the fix is a correctness fix of a gauge whose decision readers are bypassed at N = 1 (§11).
## 6. T-send's owed stages and the CPU stage

### 6.1 T-send (§7.8's four reported stages)

T-send is in B already (default-on in `rejoin-fix3`), so its question here is the same binary with and without it: **B against B0** (`RWM_RATE_TSEND=0` restores the report-EWMA t_sym; `gates.rs` echoes it, the `[SPAN]` ` tsend=` token is absent at 0). Its scored line (stage R, S′/B ≥ 0.98) is the rejoin session's; nothing here is scored for T-send, as §7.8 registered.

| stage | cells, arms, n | reported readings (§7.8) | prediction (§7.3, §7.5, §7.7, 11 sim seeds) |
|---|---|---|---|
| TF (frames) | f200, f400; B, B0; 6 + 6 each | frame repair: cod/src over the frame phase; per-symbol frame wait from the receiver's `[LAT]` (A_x + R) differenced from the first line with n ≥ 70 000 to the object's end (`frames_lat.py`, §7.6), witnesses: both arms' first window line at 70 000 ≤ n ≤ 72 000 and delivered symbols equal within 1 % (else the row pair is unread) | frame wait B/B0 within 5 %; frame cod/src B/B0 ≤ 1.0 |
| TH (headroom) | Realtime paced 70; B, B0; 6 + 6 | coded share, goodput | coded share B/B0 about 0.65-0.70 (sim −29 to −36 %); goodput B/B0 in [0.99, 1.03] |
| A c2 identity | the B0 arm beside B at A c2, 12 + 12 | the identity variant's family, two-sided, printed; a goodput move beyond 0.5 % is a finding | identical decisions: only the `first_cap` gauge moves (sim I1) |
| ρ < 1 | the B0 arm beside B at E, 12 + 12 | R2's readings (§7), delivered fraction | identical apart from `first_cap` (sim R1) |

- **T-send witness, per row** (`VOID-WITNESS`, replaced under the cap): every B row prints a client `[SPAN]` with ` tsend=x<x̂>`, x̂ > 0, at t ≤ 0.6 s and its first `rsat` < 1 at t ≤ 1.1 s; no B0 row prints ` tsend=`. B0's first `rsat` < 1 is reported against D2's ≥ 3.5 s.
- **Forwarding:** `RWM_RATE_TSEND` is in `lib.sh`'s forward list; the off-Bulk plans scrub it on every row and set it on B0 only (§10, stub case).

### 6.2 Stage D: the cleanup's CPU (member M0)

- **Why.** Segments A and B claim no decision change and move hot-path code (the gate's turn, io_owner's line layout and one deadline, bbr_rs's split, the BOCD quantile memo, the persistent packer future, the per-batch mirror). Host trace identity (§2) covers the decisions; D measures what a user pays, with diagnostics off (form §3.6 item 3, plan 69c's stage D shape).
- **Arms.** B and K (KCPU, every switch off), 12 + 12, `RWM_DIAG=0` on both (no gauges in the comparison), the **A c2 cell** (Auto, 600 MB, 80 s rows): segment B is trace-identical to A at Bulk and Auto but not at Realtime (§2.1, `98812e89`), so D sits where K's decisions equal B's.
- **Reading.** `cpu_cli/GB` and `cpu_srv/GB`, K against B, exact one-sided rank-sum (K worse). **FIRED** if r − 1 > max(0.03, q) on either clause (q the clause's d80 from B's half-splits), as §3.6; FIRED is reported to the coordinator, and does not hold any other member.
- **Prediction.** `cpu_cli/GB` K/B ≤ 1.00 (direction down, magnitude not claimed: the host benches measure per-call costs, not their share of a row); `cpu_srv/GB` K/B in [0.97, 1.03] (the receiver refactors claim no cost change).
- K's decisions equal B's at Auto by §2.1 (apart from the sim-only seed draw), so D's rows are an identity-variant pair: a goodput move beyond 0.5 % at D is a finding against §2.
## 7. Stage E's scorer (the gap `rejoin-vm-guard-registration-2.md` §9 left owed)

**Revision 2: E reports without R2** (decision 10; point 2 below is not run). E's rows are read live by points 1, 3, 4 and 5.


- **The gap.** E is not in `offbulk_family.FAMILY_STAGES`, by the form (§2.2: E's test is R2-HOLD; delivered fraction and CPU are reported; in-order delay is undefined at ρ < 1). Its rows end by the ρ < 1 contract, not by `client_ok`, so `goodput` and `inorder_delay_mean` are null and `offbulk_rows.is_bad` reads every E row as a DNF: worst rank in any pool, and a `VOID-WITNESS` from the non-null-fields witness.
- **The fix (harness, §10 item 6).**
  1. An E row whose end is the contract's (the ρ < 1 echo on both ends, the object's last source symbol sent, no crash) is **live, DNF-by-design**: not voided by the non-null-fields witness for goodput or delay, never worst-ranked, and it carries no goodput or delay clause.
  2. R2-HOLD on S against B: exact one-sided rank-sums on the unresolved blockers U and on `oldest_unchanged_max`; p ≤ 0.05 on either reads `HOLD-R2` (form §2.2). The same pair is reported for S against S−1 (M7) and B against B0 (T-send's ρ < 1 stage). **Gap found by the harness:** U and `oldest_unchanged_max` come from `[ACCT]`, which `net/mod.rs` compiles only in debug or test-seams builds, so on plain release rows R2 reads `UNSCOREABLE` and `HOLD-R2` fires every run. Either E runs batch 1's test-seams twins (BASET, CANDT; +24 rows, +1 560 s in session 2) or R2 is reported from the delivered fraction alone (§11, decision 10).
  3. Reported per arm: delivered fraction, `cpu_cli/GB` and `cpu_srv/GB` per delivered GB.
  4. T-complete at E is E's own test: every S row reaches the contract's end wherever every B row does.
  5. A crash (`VOID-RC`, `NO_DATA`) is still a crash: on S a finding, never replaced.
- **Stub case** (`test_offbulk_b2`): a DNF-by-design E row stays live, enters R2-HOLD, has no goodput clause, is not voided, and is not worst-ranked; an E row that crashed is.
- **Twins.** Plain rows only in this draft; see point 2.

## 8. Budget and sessions (form §7 row times)

| session | content | rows | worst case (s) | `LD_HARD` |
|---|---|---|---|---|
| R (rehearsal) | the four release builds' pins, one smoke row per (stage, arm), the T-send and switch-gauge echoes, tools tests | about 40 | 5 400 + tools tests 3 940 | launch + 2.75 h |
| 1 | installs 260; G (B v S) 2 930; A c2 + c8, B, S−1, S: 72 × 80 = 5 760; A c2 B0: 12 × 80 = 960; R: 36 × 30 = 1 080; replacements 4 × 600 | 216 | **13 390 (3.7 h)** | launch + 4.25 h |
| 2 | installs 260; P: 36 × 75 = 2 700; M: 36 × 80 = 2 880; E (B, S−1, S, B0): 48 × 65 = 3 120; replacements 3 × 600 | 120 | **10 760 (3.0 h)** | launch + 3.5 h |
| 3 | installs 260; C: 72 × 80 = 5 760; D: 24 × 80 = 1 920; TF: 24 × 40 = 960; TH: 12 × 40 = 480; replacements 4 × 600 | 132 | **11 780 (3.3 h)** | launch + 3.75 h |
| (4) | confirmation of the argmin pool if `HOLD-CONFIRM` (B and S, seeds 43 and 8) | 24 | about 2 800 | own |

- **Stage start thresholds:** a stage with less than max(1 800, its worst + 600) s before `LD_HARD` is not started; a cut stage reads `TRUNCATED` and no PASS (plan 67's rule). Order within a session as listed; session 3 cuts TH first, then TF.
- TF and TH row times (40 s) are not measured on the VM: the sim's lead-in is 34.6 MB and the frame phase about 6 s; R's 30 s cell is the nearest measured row. The rehearsal's smoke rows replace both figures by an amendment if they read longer.
- The sessions are independent of the rejoin session: they need only BASE's pin (the rejoin merge) and the rehearsal's builds.

## 9. Row witnesses and voids (form §4.1, with these additions)

| witness | arm | void |
|---|---|---|
| seat sha and strings (§1.3) | each | `VOID-SEAT` / `ABORT-SEAT` |
| machine: `[GATES] RWM_HOFF_GATE=1` and the `bbr_rs` echo on both ends | all | `VOID-MACHINE` |
| switch echoes: the five `=1` in `[GATES]` / the bbr_rs construction echo on S−1 and S; `=0` on B, B0, K | all | `VOID-WITNESS` |
| T-send (§6.1): ` tsend=x` by 0.6 s and `rsat` < 1 by 1.1 s on B; no ` tsend=` on B0 | B, B0 | `VOID-WITNESS` |
| repair sent and used (`cod` > 0, `rr_med` > 0, `fill_coded` > 0) | B only | `VOID-NOREPAIR`, `VOID-NOREPAIR-RX` |
| member ran (§3) at its predicted cells | S | `VOID-INERT` for that member (rows stay live for outcomes) |
| hint, ρ, pacer, `RWM_DELTA` echoes; clause fields non-null (E: §7) | all | as the form |

Replacement cap: 4 slots per stage. An S or S−1 crash is a finding, never replaced.
## 10. Harness (`tools/l1`; on `batch2-main` imported from `batch2-stack2`)

Built on batch 1's harness draft (`batch1-harness`'s seven commits, cherry-picked) and extended; tools only. Verbs and modules: `plan_offbulk.py` parses §12 (seats BASE, KCPU, MID, CAND; arms B, P, C, B0, K; per-cell arm lists; stages D, TF, TH; seed 7212; sessions and `budget-table`), `offbulk_b2.py` (member token readers in one table, ACTS per listed cell, `GUARD-BLIND-<member>`, the identity member `M7-NOT-IDENTICAL`, the T-send row witness, the TF / TH / D / B0 readers, stage E's DNF-by-design rows and R2 pairs), the battery and envelope (plans `obD`, `obTF`, `obTH`; `RWM_RATE_TSEND` in `scrub_env.txt`; stage G's S arm and stage C carry the switches). Stage D uses the battery's `LD_DIAGS=off` (plan 69c's mechanism; it also drops `RWM_RDIAG` and `RWM_RTOBS`).

- **Budget verb** (`plan_offbulk.py budget-table`): session 1 13 390 s (launch + 4.25 h), session 2 10 760 s (+ 3.5 h), session 3 11 780 s (+ 3.75 h, from the block's Sessions line), rehearsal 9 340 s; start thresholds G 3 530, A 7 320, E 3 720, C 6 360, D 2 520, TF and TH 1 800.
- **Stub cases** (`test_stubrun.py`): `offbulk-1/b2-rehearse` (no launch-env token reaches a B row; B0 gets only `RWM_RATE_TSEND=0`; S−1, S and stage G's S carry the switches; K and D carry no diagnostics; TF rows carry the burst), `offbulk-1/b2-rehearse-red` (scrub list emptied: the T-send leak voids B rows and aborts), `offbulk-1/b2-full`, `offbulk-2/b2-full` (stage E), `offbulk-3/b2-full` (D, TF, TH). New unit file `test_offbulk_b2.py`.
- **Not yet run:** the full `test_stubrun.py` (the off-Bulk cases were). The block's Sessions and Seat strings lines are taken from module defaults (§8, §1.3) when absent.
## 11. Known limits and open decisions

**Open decisions (owner or coordinator), before the registration commit:**
0. **Segment D (the span bound) wedges ρ < 1 after an outage** (§2.2, `sim_rejoin` row 47710, reproducible on the host). The bound refuses a symbol so that the sender re-sends it once the frontier moves; at ρ < 1 the sender has evicted it and the frontier never moves. Options: (a) drop D from batch 2: `batch2-mid` (`c9244e16`, segment C plus the gauges) is already that candidate; S−1 would be segment B plus the gauges, and the in-flight fix becomes the last member; (b) fix D first (at ρ < 1 a refused symbol must count as abandoned, or the bound must advance the frontier), with a test on row 47710's cell asserting completion, then re-run §2. Recommended: (a) now, D in a later batch. This draft keeps D's arms as written until the decision.
0b. **`98812e89` is not decision-identical at Realtime** (§2.1). Split its packer timer and per-batch mirror hunks and re-run the Realtime identity, or register segment B as a Realtime behaviour change carried by the family's R stage.
1. **Membership.** Form §6.1 batches fixes that share an input; these members mostly do not (the switches, the count and the span bound read different inputs). The batch follows CLAUDE.md's "VM time is the bottleneck" rule instead. Accept, or split the switches into their own batch.
2. **Which member is last.** The span bound is last (S−1 = segment C), as requested. The in-flight fix last would isolate the one member that changes default behaviour; the span bound is near-identity.
3. **M2 (`RWM_BBRRS_PROBERTT_NOFULL`)** fires in the sim only because the sim's legs stay in Startup; on the VM it may read `GUARD-BLIND`. Then merge it on its unit test, or drop it.
4. **M6 on the new default** (§5.2a): the count is now honest and costs nothing, but no reader acts at N = 1 (the repair cap reads the gate's spare). Merge on gauge, IFD-ID and no regression, or hold until a reader exists (the gate's own spare, or placement at N ≥ 2).
5. **The fourth seat (KCPU) for stage D.** Alternative: drop D and rely on the host benches; S against B cannot isolate the cleanup's CPU (M6 changes decisions).
6. **Gauge placement.** The switch counters print only with their switch on (preserves §2's identity), so BASE never prints them; the form's "gauges land on main first" is met only in the sense that they cost nothing when off.
7. **A c8 stays held** (E06, the loss feed, is not in this batch): veto only, no ACTS.
8. **No trade bands** are registered.
10. **Stage E's R2 needs `[ACCT]`** (§7 point 2): add the test-seams twins, or report E without R2.
9. **BASE's pin waits for the rejoin merge**; `rejoin-fix3` has moved past `b45bf970` since this draft (round 3 and 4 registration commits), so the stack is rebased at the merge (§1.2). That rebase is not yet tried: the harness commits touch shared `tools/l1` files the rejoin rounds also edit.

**Known limits:**
- No attribution among segments A to C or among the five switches (§3).
- TF and TH row times are estimates until the rehearsal.
- The host identity is a sim trace identity on one cell family (c8-like, two legs, W256/W304) plus the `sim_rejoin` suite, not on every VM cell.
- **CI on the rejoin base** found the span bound's own sim test (`sim_reorder_span`) unable to read its gauge: at 300 kB the transfer completes in 0.35 s virtual on the flipped default, before any `[CTLD]` tick. Sized to 1 MB it passes, but with the bound shrunk to 64 it takes 71 s virtual, and 3 MB stalls past 120 s: the same mechanism as decision 0, at ρ = 1 under a shrunk bound.
**Revision 2 resolutions:** 0 drop D (§13); 0b split `98812e89` (done: the persistent packer `Sleep` leaves the batch, §2.1 row B′); 4 the in-flight fix stays, with A c8 bands (§5.3); 9 no rebase until the rejoin session merges; 10 E without R2. Decisions 1-3 and 5-8 stand as written: the batch follows CLAUDE.md's batching rule (1); the in-flight fix is now the last member (2); M2 may read `GUARD-BLIND` on the VM and then merges on its unit test (3); KCPU stays for stage D (5); the counters print only with their switch on (6); A c8 stays held (7); no trade bands (8).

## 12. Registration block (form §9.1; parsed by `plan_offbulk.py`)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: batch-2 (batch2-main, switches on in S-1 and S); fixes: model-fix-inflight-count, bbr-gate-cleanup, sender-fixes, recv-cleanup (refactors only); ledger rows: E15; default-off arm: no
- BASE: main b557edaec9aacce66c043e6a8d2f923cbe4bc27f (the flip alone); KCPU: 8ab6278cceb718cc37d1e81d0194cc63219e4b92 (b2m-segB: segment B prime); STACK-1: d68d8c23dc69d8e45a7ee773d460227bba0a555d (b2m-mid: B prime plus the gauges); CAND: 7ccf824026ca47b58a263e1b7f4d3d6666248b1c (b2m-engine); engine tree: (at the rehearsal)
- Arm env: P RWM_BBRRS_IDLE_RESTART=1 RWM_BBRRS_PROBERTT_NOFULL=1 RWM_HOFF_QWIN_AFTER=1 RWM_FATE_SPAN=1 RWM_TAPER_CADENCE=1 | C RWM_BBRRS_IDLE_RESTART=1 RWM_BBRRS_PROBERTT_NOFULL=1 RWM_HOFF_QWIN_AFTER=1 RWM_FATE_SPAN=1 RWM_TAPER_CADENCE=1 | K none on KCPU
- Changed law: scheduler/path.rs::PathState::charge_in_flight via net/mod.rs::BatchCounter::next_charged (paper 5.7)
- Batch members: idle-restart: token qidr= ran > 0 cells A/c2-100, R/c2-100, P/c2-100, E/c2-100 | probertt-nofull: token qnfs= ran > 0 cells A/c2-100, M/c2-100 | qwin-after: token qwa= field 1 ran > 0 cells A/c2-100, R/c2-100, M/c2-100, P/c2-100 | fate-span: token fsp= field 1 ran > 0 cells A/c2-100, R/c2-100, M/c2-100 | taper-cadence: token tpc= field 1 ran > 0 cells R/c2-100, E/c2-100 | inflight-fix: token infl= ran > 0 direction up fixes T-count (section 5.3)
- Bounds in the closure: release-floor=rwz, sweep-horizon-floor=swp
- Stages: core A, R, P, M; extensions E, C; C cells c2-100, c8-100; registration stages D (CPU, K v B, A c2 cell, diagnostics off)
- Headroom (rule 16): section 8 of batch 1 (A c2 24 %, A c8 26 %, R c2 31 %; M read in session; P, L paced), to be re-read on B's session-1 rows (the default moved)
- Trade clauses: none
- Decision readouts: per member (section 5.3)
- Absolute clauses: held cells at this date A/c8-100 (E06); fixes an owed input? T-count and IFD-ID (E15)
- Predictions: sections 3, 5.3, 6
- Budget: sessions R, 1, 2, 3 as section 8
- Sessions: 1 = G, A, R (replacements 4, hard 4); 2 = P, M, E (replacements 3, hard 3.25); 3 = C, D (replacements 4, hard 3.25)
- Seat strings: BASE forbid tsend=x,ifd=,reorder_refused=,RWM_FATE_SPAN | KCPU need RWM_FATE_SPAN forbid qidr=,ifd=,reorder_refused= | MID need qidr= forbid ifd=,reorder_refused= | CAND need ifd=,qidr= forbid reorder_refused=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7212

## 13. Finding: the reorder span bound wedges a ρ < 1 transfer after an outage (segment D, dropped)

- **Where.** `sim_rejoin` row 47710, `t7_at_realtime_server_to_client_outage_returns_within_the_attempt_bound`: N = 1, Realtime, ρ < 1, 2 % loss, a 40 s server-to-client outage. Segment D (`db568f70`) against segment C (`611549cc`), host sim, switches off.
- **What.** After the leg returns, the receiver's `[CTLD]` `reorder_refused=` climbs to **69 134** and the in-order ack (`cum=` third field) stops at **30 558** for the rest of the 500 s run; segment C reaches **151 823** (the whole object) by 118 s. The sender's `[SHED-R]` reads `holes=573 frontier=30558` to the end. The test passes because it asserts the leg's return and the repair slots after it, not completion.
- **The refusing site.** `net/receiver.rs` (segment D, the data path's per-symbol loop): `if !rb.admits_through(wire_top_seq(symbol)) { rb.note_refused(); continue; }`, where `ReorderBuffer::admits_through(top)` is `top < next_deliver_seq || top - next_deliver_seq < max_span` and `max_span` = 2 · `WIN_STORE_MAX` = 8 192 (`net/reorder.rs`, `REORDER_MAX_SPAN`).
- **Hypothesis.** The refused symbol is neither recorded nor acked, and the design relies on the sender re-sending it once the frontier advances. At ρ < 1 the sender has already evicted it, so nothing re-sends it. Every later symbol also sits more than 8 192 above the stuck frontier, so it is refused too and the reorder buffer holds nothing. The EVICT hold expiry (`drain_expired`) advances the frontier only over buffered entries, so it never moves it: the wedge sustains itself. Not yet confirmed by a trace of `next_deliver_seq` and the buffer's fill.
- **Also seen.** `sim_reorder_span` (ρ = 1, the bound shrunk to 64 by the test seam) takes 71 s virtual for 1 MB and stalls past 120 s at 3 MB, so the "a retransmit, never a stall" claim fails under a small bound at ρ = 1 as well.
- **Condition to return.** A fix (at ρ < 1 a refused symbol counts as abandoned, or the bound advances the frontier past what it refuses), with a ρ < 1 outage test on row 47710's cell that asserts completion, then §2's identity again.
- **Roadmap sentence** (for the coordinator's `nodes.yaml` edit): "The reorder span bound (recv-cleanup segment D) wedges a ρ < 1 transfer after a 40 s outage: on sim_rejoin row 47710 it refuses 69 134 symbols and the in-order ack stops at 30 558 of 151 823; dropped from VM batch 2, it returns with a fix and a ρ < 1 outage completion test."

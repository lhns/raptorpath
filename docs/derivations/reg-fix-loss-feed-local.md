# VM guard: the loss feed counts only datagrams that left the host (fix-loss-feed-local), registration DRAFT

**Status: pins set; the next commit (`registration: frozen`) is tagged `fixlf-frozen`.** No VM contact before the tag. Any change after it is an amendment committed before the session.

Bug-fix branch (CLAUDE.md: bug fixes are branches, not switches; always on, no env switch, no off path). Form: `guard-offbulk.md` **offbulk-v3** (U at the stage's δ, §3.7), law variant, two arms (B, C), one candidate, as `reg-resend-same-rules.md`. Node `rate-defect-loss-feed-local-drops`, ledger E06; paper §2.6 item 2 and §11.3 ("the local-drop law"); derivation `loss-feed-local-drops.md` (§12 for this revision).

## 0. Short answer

- **Arms.** B = main (pin at the freeze; the branch's base is `e0cf6c40`); C = branch `fix-loss-feed-local` (the paper and derivation first, then fix S of `lossfeed-build` ported to main). Only C against B; 12 + 12 per cell, seeds 42 and 7, exact null.
- **The bar** (CLAUDE.md): the red test fails without the fix (`sim_truth::loss_feed_excludes_local_drops_on_the_slow_leg`, and the one-path `loss_feed_excludes_local_drops`); the fix's gauge fires on the VM rows; no regression against main.
- **Witness: leg 1's fed/truth at Q c8 moves to 1.** On the stored sessions (§2) it reads median 4.65-4.82 (0.98-8.94) on B and on every candidate; C is predicted in [0.90, 1.10] on every Q row. Leg 0 at Q and both legs at A c8 are identities (no eviction with the gate on: 0 of 216 leg-rows evict), predicted unchanged.
- **Not A c8.** The brief proposed A c8 as a second witness cell. With the gate on (the shipped default since ADR-0086), A c8 evicts on neither leg in any stored session, so the fix is inert there by construction: A c8 is a no-regression cell and its `ld<i>=` reads 0.
- **Scored with offbulk-v3 U.** The family's U@δ clause at A, R, M and at Q. Q was a veto pool in the stored sessions only because its T-loss read out of band on both arms (`HELD-NEW:Q/c8-100`); this registration names Q c8's T-loss as the input it fixes, so `truth_check.classify(fixes=True)` scores it on C alone, the cell is not held, and Q is scored like any core pool (U@δ = 50 in place of goodput and delay, the v3 rails).

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `e0cf6c408821dda49932b1f5ec24a809dd34700f` | B |
| CAND | branch `fix-loss-feed-local`, engine commit `92d0a959473c88f644860edc710e932677fc82f3` (the later branch commits touch `raptorpath/tests`, `tools` and docs only; main has not moved since the branch base) | C |

- Engine diff against main: `transport/drop_log.rs` (new: the owner's replay of quinn's drop-oldest queue and the drop log), `transport/io_owner.rs` (every hand-off goes through the replay; the mirror closes with a connection generation; the gate's drain test reads `datagram_send_cap()`, the constant in release), `transport/quic.rs` (tags staged with each data datagram), `scheduler/path.rs` (`local_drop_match`), `net/control_msg.rs` (the WindowAck arm feeds `(e − m, r)` to the estimator only), `control/estimator.rs` and `net/diag.rs` (gauges). The release binary changes by design (`binid: expected-change`).
- Seat strings (checked on the binary, not on rows): CAND must hold `lfm=` and `ldm` (the format pieces of the new gauges); BASE must hold neither.
- Env on every row: the form's (`RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`); the shipped default machine (gate on); every default-off arm scrubbed. No `RWM_TEST_*` (the seam exists only with `--features test-seams`).

## 2. Stored evidence and margins (sessions `fate`, `mw3`, `rs2`; 12 + 12 rows per cell each; read by `docs/l1-raw/lossfeed-q/scan.py` (output `scan.out`))

| cell, leg | rows | fed/truth (min / median / max) | rows evicting |
|---|---|---|---|
| A c8, legs 0 and 1 | 144 | 0.990 / 1.000 / 1.005 | 0 |
| Q c8, leg 0 | 72 | 0.986 / 1.000 / 1.017 | 0 |
| Q c8, leg 1, BASE seats | 36 | 0.995 / 4.82 / 8.24 | 32 |
| Q c8, leg 1, CAND seats | 36 | 0.980 / 4.65 / 8.94 | 31 |

No-regression margins: the d80 the form printed on those sessions (one-sided C worse; the resolvable move at 12 + 12):

| clause | A c8 | Q c8 |
|---|---|---|
| goodput | 0.002-0.016 | 0.018-0.098 |
| in-order delay mean | 0.028-0.058 | 0.105-0.132 |
| client CPU / GB | 0.019-0.107 | 0.014-0.128 |
| server CPU / GB | 0.027-0.107 | 0.021-0.114 |

U at the stage's δ (A c8 δ = 0.5, Q c8 δ = 50): `SAME` in every stored A and Q pair but one (`mw3` A c8 `WINS-PARTIAL`, an identity session).

## 3. The change, the gauge, the prediction

The change (paper §11.3): the I/O owner replays quinn's drop-oldest rule on a mirror of its hand-offs and logs each evicted data datagram's `path_seq`; the WindowAck arm releases a logged drop once the acked frontier `cum_E` has passed it and matches it out of the estimator's pair, `fed = (e − m, r)`, `m = min(c_m + released, e − r)`. The delivery release, `sched.ack` and the in-flight release keep `(e, r)`. An empty log feeds the shipped pair bit for bit.

**Gauges** (client `[DIAG]`, `RWM_DIAG`): `lfm=<Σ over paths of the drops matched out of the estimator's pair>`, one scalar on every row (the registered law gauge: the harness reads per-path tokens on the data-sender path only, the one with the most hand-offs, which at Q c8 is leg 0, the leg that never evicts); and per path i: `ld<i>=<evicted data>/<evicted control>/<rejected>/<staged, never handed>`, `ldr<i>=` (net over-count at the latest drain), `ldu<i>=` (logged, not yet passed by the frontier), `ldm<i>=<binds>/<acks with a release>/<c_m>/<Σm>` (the match clamp's bind fraction), `lfe<i>=`, `lfl<i>=` (the estimator's cumulative fed expected and fed loss counts).

| reading | cells | prediction | decides |
|---|---|---|---|
| `lfm=` (drops matched out of the fed pair, all paths), last `[DIAG]` tick, C only (B has no token, reads 0); ran = `present` (it prints 0 on every C row that does not evict) | Q c8 | > 0 on at least 10 of 12 C rows (31-32 of 36 stored Q rows evict per arm), about `dgq1 full=` on those rows (each eviction whose gap the receiver charged is matched once); 0 at A and the c2 cells | ACTS at Q c8; silent at Q reads `GUARD-BLIND` |
| `ld1=` field 1 (evicted data datagrams on leg 1, read by hand: `ld<i>=` is read on the data-sender path, leg 0) | Q c8 | within 2 % of `dgq1 full=` on rows with `full` ≥ 1 000 | reported |
| **T-loss leg 1** (`plc` over `[TRUTH] leg=1 loss=`), the fixed input | Q c8 | **C in [0.90, 1.10] on every row** (point 0.98-1.02); B as stored (median about 4.7) | form §5.2 exception: scored on C alone. C out of band on any row is `ABS-FAIL` |
| T-loss legs 0 and 1 | A c8; Q c8 leg 0 | in band on both arms (identity: `ld<i>` field 1 = 0 predicted on every row) | as the form |
| `ldm1` bind fraction, `ldr1` | Q c8 | about 0 (binds only on reorder at a drop or a replay race) | reported; a nonzero value is a finding |
| ε̂ leg 1 (`plc`, `plu`) | Q c8 | falls to the wire value, 0.04-0.06 from 0.04-0.40 | reported |
| proactive repair (`cod`, coded share) | Q c8 | **down** on evicting rows (the rate law reads ε̂ ≈ 0.05 on leg 1 instead of up to 0.85 on the EWMA). Host (slow-leg cell, ρ = 1, 6 seeds): coded symbols −16 to −20 % | coded share readout: `down` at Q c8 |
| evictions (`dgq1 full=`, `ld1=`) | Q c8 | **not predicted to fall**: the overload's trigger is gate-exempt repair placement (derivation §12.2, §12.5), which this fix does not touch; host: about +4 % | reported only |
| resends (`retx`) | Q c8 | up (host: about +20 %): the evicted holes go to the reactive channels (derivation §5.2) | reported only |
| goodput | Q c8 | **up, small** (host: completion 4-5 % sooner on 6 of 6 seeds; the VM's Q goodput d80 is 0.018-0.098, so a move of this size may not resolve at 12 + 12) | goodput readout `up` at Q c8; the rails as the form |
| in-order delay | Q c8 | none claimed (fewer coded symbols, more resends: two-sided) | readout `none`; a move is `HOLD-UNPREDICTED` |
| client CPU / GB | all | +0.03 to +0.11 s/GB (+0.2-0.8 %; derivation §11, +36 to +127 ns per hand-off), below every cell's d80 | the family |
| the family (offbulk-v3: U@δ at A, R, M and Q; P wire overhead) | A, R, P, M, Q | no regression; the c2 cells (N = 1, never evicting: `full = 0` on every stored c2 row) identical in law, the hot-path cost aside | the family p, one-sided |

**Host evidence** (branch, Docker; derivation §12.7): the slow-leg red cell (Q's point, ρ = 1, six seeds) reads leg 1 at 9.79-10.84 on main and 0.990-1.007 on the branch; every one-path seam cell and unit pin passes; the drop log counts quinn's evictions exactly on a live connection (167 463 = 167 463); `sim_preset_identity`'s 30 cells (N = 1 and N = 2 at every preset, ρ both ways) are byte-identical to main in fresh volumes, since none evicts.

## 4. Stages and cells (form §2; n and row lengths unchanged)

| stage | cell | arms | n |
|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, C | 12 per cell |
| A | c2-100, c8-100, Auto, ρ = 1, 600 MB | B, C | 12 |
| R | c2-100, Realtime, ρ = 1, 100 MB | B, C | 12 |
| Q | c8-100, Realtime, ρ = 1, 100 MB (two legs) | B, C | 12 |
| P | c2-100, Auto, paced 70 Mbit/s | B, C | 12 |
| M | c2-100, `RWM_DELTA=0.05`, 600 MB | B, C | 12 |

The off-Bulk guard rule (CLAUDE.md, `meas-guard-bulk-blind`): the change's own regime is Q (Realtime, repair-carrying slow leg); G's Bulk rows send no repair and cannot see it. Budget as `reg-resend-same-rules.md` §5: session worst 15 790 s (4.39 h), `LD_HARD` launch + 4.75 h; rehearsal `LD_HARD` launch + 12 600 s.

## 5. Merge rule

As `reg-resend-same-rules.md` §4 (`c2_merge.py` with Q): MERGE iff no promotion line (L1 CPU ≤ 1.12; L2 Realtime goodput ≥ 0.95 at R and Q; L3 every C row completes; L4 no C row below 0.5 × B's median goodput) is REFUTED, the guard verdict is not `FAIL`, `ABS-FAIL` or `HOLD-CONFIRM`, and Q's leg-1 T-loss on C is in band.

## 6. Registration block (form §9.1)

```
## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: fix-loss-feed-local (the local-drop law, always on); fixes: rate-defect-loss-feed-local-drops; ledger rows: E06; default-off arm: no
- BASE: main e0cf6c408821dda49932b1f5ec24a809dd34700f; CAND: 92d0a959473c88f644860edc710e932677fc82f3; engine tree: (at the rehearsal)
- Changed law: scheduler/path.rs::PathState::local_drop_match (the WindowAck estimator pair, paper 11.3); transport/drop_log.rs::hand_off (the owner's replay of quinn's queue)
- Law gauge: token lfm= ran present direction up; ACTS cells Q/c8-100; BASE reading if the law is new 0
- Bounds in the closure: none
- Stages: core A, R, P, M, Q
- Headroom (rule 16): not claimed
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none goodput=none; A/c8-100 coded_share=none inorder_delay=none goodput=none; R/c2-100 coded_share=none inorder_delay=none goodput=none; Q/c8-100 coded_share=down inorder_delay=none goodput=up; P/c2-100 coded_share=none inorder_delay=none goodput=none; M/c2-100 coded_share=none inorder_delay=none goodput=none
- Absolute clauses: held cells at this date none; fixes an owed input? Q/c8-100 T-loss (E06, leg 1)
- Predictions: section 3
- Sessions: 1 = G, A, R, Q, P, M (replacements 6, hard 4.75)
- Seat strings: BASE forbid lfm=,ldm | CAND need lfm=,ldm
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 6143
```

## 7. Known limits and owed

- **The eviction stays.** The fix makes the feed honest; it does not stop the slow leg's queue from overfilling. Repair placed on a path is bounded only by the scheduler-wide spare (max over paths), so the gate never refuses it on leg 1, and the gate's `B_i` counts evictions as backlog until a drain (derivation §12.3, §12.5). Both are queue-policy changes with their own derivation and guard; they are not in this tree.
- **The receiver's RX estimator** still counts the evictions (derivation §5.6); it is read at ρ < 1 only (the receiver shed budget) and by the mirror's NACK effectiveness. Q runs at ρ = 1, so the shed reader does not run there. Owed: the bounding test (test 3, §7 of the derivation).
- **Earlier draft.** S was drafted once as batch-1 member 2 (`batch1-vm-guard-registration.md`, a law variant stacked on the in-flight fix, gate off; never registered, and the in-flight fix later merged alone). This draft replaces it, as a single bug-fix branch on today's main with the gate on. The owner should confirm the bug-fix framing: S adds no law term or dial reading, but it does add a hot-path replay (+36 to +127 ns per hand-off).
- The two default-off feed arms (`RWM_ACK_MERGE=0`, `RWM_LOSS_SENT_TRUTH=1`) keep the old pair, bounded by tests (`loss_feed_bound_*`).

# VM batch 1 (in-flight count, then the loss feed): off-Bulk guard registration (DRAFT, 2026-12-04)

Roadmap nodes `model-fix-inflight-count` (ledger E15) and `rate-defect-loss-feed-local-drops` (ledger E06). Form: `guard-offbulk.md` (offbulk-v2), law variant, batched (§6.1). Pattern: `reg-bbr-stack-promotion.md` (branch `stack-session`) and `rejoin-vm-guard-registration.md` (branch `rejoin-build`).

**Status: DRAFT, not registered.** Nothing here has touched the VM. The registration commit is the one that carries the owner's answers to §12 and the pins of §1; any change after the rehearsal is an amendment committed before session 1. Values computed in this draft from stored rows are post hoc. They come from `docs/l1-raw/hoff69/post/b1_rows.py` over plan 69b's B client logs, with its output beside it in `b1_rows.out`.

**Corrections to the form's batch-1 paragraph (§6.1), which predate the builds:**
- member 1 is `inflight-fix` at `0ab56178`, not `8082d61a` (the review fixes and the `ifd=` rework came after);
- `lossfeed-build` was not rebased onto `inflight-fix`: it merges it (`5e27c98c` is a merge whose second parent is `0ab56178`). S−1 is still exactly `inflight-fix`, an ancestor of S;
- "stage T" in that paragraph names the **T-count clause** (§5.1's in-flight ratio over flat-outstanding ticks), not the tunnel stage T. `guard_stages.py` (branch `stack-session`) on main's ledger with the start set E15, E06 prints `required=A,R,P,M,L,E,C`: no closure row reads `tunnel`, so the tunnel stage is not run (§2).

## 0. Short answer

- **Arms.** B = main `60da0305`, S−1 = `inflight-fix` `0ab56178`, S = `lossfeed-build` `5e27c98c`. Only S against B is scored; S−1 against B and S against S−1 are reported with the same statistic and attribute (§4.4).
- **Stages.** Core A (c2, c8), R, P, M; extensions L, E, C (c2 and c8), from the stage script; G (Bulk, 41d) for both S and S−1. Two stages added by this registration: **F**, a forced-eviction cell on test-seams twins, which keeps member 2 from being guard-blind if the stack stops evicting at A c8; and **H**, a reported gate-on cell. 12 rows per arm and cell, seeds 42 and 7, exact null, a randomised order fixed now (`order: randomised 7111`). No row is shortened and no n is cut.
- **Member 1 (in-flight count).** Gauge: the count itself, `infl=`, printed by every arm. It is predicted up at A c2 (B 114–156 → S about 2 000) and M c2. New absolute clause **IFD-ID**, exact on every tick: `infl − ifd = rwz mass − swp mass`. T-count is banded [0.90, 1.10] on S−1 and S at c2. Rule-18 verdict registered up front: the sweep horizon is the constant 250 ms at P and L (PIN, no ACTS there). The node's "cwnd +25 % at c8" is unreadable on row medians, because Copa's 10 000 cap binds on 44–78 % of B's c8 ticks; it is read on the ramp instead, and reported.
- **Member 2 (loss feed).** Gauge: leg-0 fed loss `plc=` (on every arm), S against **S−1**, down. Execution witness: `ld0` on S equals quinn's evictions (`dgq0 full=`, `dgev0=`, which are B's and S−1's readings of the same quantity). Its magnitudes are registered against S−1, not B. T-loss at A c8 is scored on S (§5.2's fixes-the-input exception). F carries the witness when A c8 shows no eviction on the stack. "Identical" at A c2, R, P, M and L is predicted for S against S−1 only.
- **Gate.** Every scored row runs gate off, today's default. H (A c8, gate on, S−1 and S, 6 + 6) reports the loss feed's inertness there (main's gate rows had `full = 0` on 18 of 18) and bounds its per-send cost.
- **Budget.** A rehearsal and three sessions, each inside its own `LD_HARD` and under the five-hour cap: session 1 (G, GZ, E) 10 260 s worst; session 2 (the core, three arms) 15 080 s; session 3 (C, F, L, H) 14 000 s.
- **Harness.** The base is `stack-session` plus `harness-offbulk`'s two confirmation commits. Eighteen changes are listed in §11, none built.

## 1. Seats, builds and pins

| seat | build | role |
|---|---|---|
| **BASE** | main `60da0305b30d5a29b1f97448fb7b538060124328` (the merge base of both members with main) | arm B |
| **MID** | `inflight-fix` `0ab561789fa50a7a4a1ae9b10590e2bc263ed8bd` | arm P = S−1, reported |
| **CAND** | `lossfeed-build` `5e27c98c63eeeadca7ef01c1be0ffca70a1eb33a` | arm C = S, scored |
| **BASET**, **MIDT**, **CANDT** | the three above built `--release --features test-seams`. MIDT also carries the test-seams send-buffer seam from `ca119735ad6fb2d80596b842f5e82b9473f62d07` (its `test_seams.rs` and `transport/quic.rs` hunks only, cherry-picked) | stage E's `[ACCT]` twins (all three); stage F (MIDT and CANDT). Never merge |

- The seam reads `RWM_TEST_DGRAM_SNDBUF` behind `#[cfg(feature = "test-seams")]` on existing lines, so release builds are untouched: binid run 46885207766 found the release binary identical with and without it (`loss-feed-local-drops.md` §7). CANDT has it natively.
- **Pins filled at the rehearsal, before any scored row:** the six binary shas; the engine-tree digest of CAND (form §8); the tools-manifest hash; the stub shas under `LD_TEST_SEAMS=1`. Two seats that are one binary are `ABORT-BUILD`.
- **If main moves before the rehearsal:**
  - with no engine byte changed (binid identical), BASE stays `60da0305`;
  - otherwise both members are re-merged and the registration is amended before session 1. That includes a default flip of the hand-off gate or `bbr_rs` from the stack session. Every arm here sets no CC or gate token, so a flipped default would silently change all three arms.
- **Release binary:** both members change it, so each carries a `binid: expected-change` line (ADR-0082). The wasm model is untouched, and no golden re-capture is needed.

## 2. Stages: what each member requires

`guard_stages.py` (branch `stack-session`, blob `80c9ad79`) over main's `law-ledger.yaml` with `guard_reads.yaml`:

| start | closure (depth 2) | required |
|---|---|---|
| E15 | E15, K04, K05, K06, K07, K08, G01 | A, R, P, M, E, C (c2 and c8: K05 reads `multipath`) |
| E06 | E06, E07, E08, R02, R06, R07 | A, R, P, M, L, E, C (c2 and c8) |
| **union** | 13 rows | **A, R, P, M, L, E, C (c2, c8)** |

- The `reads:` sets are the side file's (a stated interim, form §2.2). Gate 1's reviewer re-derives them for these 13 rows before registration.
- `inflight-count.md` §6 says the fix owes "off-Bulk and preset-continuity stages". That is A, R, P, M and C here, and E through G01, which the node did not name.
- **Stage T (tunnel): not required.** No closure row reads `tunnel`. `inflight-count.md` §2 lists every reader of the count: `available()`, `spare_capacity()`, placement's load term and gauges. The only gate on it is `cwnd_full`, which runs under the brake and is off by default; none of these is tunnel code. The tunnel shares the window sender, so A and R exercise the same count.
- **Stage F (this registration, member 2's witness):** c2, Auto, ρ = 1, 600 MB, `RWM_PERF_TIMEOUT_S=200`, unpaced, `RWM_TEST_DGRAM_SNDBUF=1048576`. Arms MIDT and CANDT, 12 + 12.
  - Why 1 MiB: the store's datagram reach at N = 1 is about 2.53 MB (`loss-feed-local-drops.md` §2, from K11). That is under 4 MiB, which is why c2 never evicts, and over 1 MiB. B's A c2 echo RTT, 246–250 ms over a 10 ms path (`b1_rows.out`), agrees: it means a standing queue of about 3 MB. So a 1 MiB quinn buffer puts one path in c8's regime. The sim used 64 KiB at 40 Mbit/s.
  - **Rehearsal rule:** the MIDT smoke row must show `dgq0 full=` > 0. If it does not, the size is 65 536 (the sim's) by an amendment before session 3, and the reading is recorded. No other size is tried.
  - F's binaries are twins, so F supplies member 2's witness only (§6.2). Its outcomes are reported and never enter the family.
- **Stage H (this registration, reported):** A c8 with `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` on arms S−1 and S, 6 + 6 (seeds 42 and 7, reps 1–3). That is plan 69's G arm (`plan69.ARM_ENV["G"]`), whose rows gave the 18-of-18 `full = 0` reading, and the default the stack session's PROMOTE rule would flip to. It is read in §6.5 and never decides.

## 3. Cells, n, rows, order

| stage | cell, hint, ρ, size | arms | n per arm | session | role |
|---|---|---|---|---|---|
| G | 41d: c1s-400, c1d-400 (400 MB), c2-100, c8-100 (600 MB); Bulk | B v S (G), B v S−1 (GZ) | 12 per cell | 1 | 41d rule, S scored, S−1 reported |
| E | c2, Realtime, evicting (no `--window-reliable`), paced 35 Mbit/s, 262.5 MB | B, S−1, S plain; BASET, MIDT, CANDT twins | 6 plain + 6 twin | 1 | R2-HOLD on S v B (form §2.2) |
| A | c2-100 and c8-100, Auto, ρ = 1, 600 MB, timeout 200 s | B, S−1, S | 12 | 2 | scored |
| R | c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s | B, S−1, S | 12 | 2 | scored |
| P | c2-100, Auto, paced 70 Mbit/s (PC), ρ = 1 | B, S−1, S | 12 | 2 | scored |
| M | c2-100, Auto carrier, `RWM_DELTA=0.05` (β = 0.5), ρ = 1, 600 MB | B, S−1, S | 12 | 2 | scored |
| C | §51 T1 on S only: Bulk, Auto, Realtime presets, P/1.02 v P·1.02, c2-100 and c8-100 | S | 6 v 6 per preset | 3 | FAIL at a preset iff p ≤ 0.05/3, confirmed |
| F | §2 | MIDT, CANDT | 12 | 3 | member 2's witness |
| L | c2-100, Realtime ρ = 1, LR (about 36 datagrams/s), 1 MB | B, S−1, S | 12 | 3 | held veto (§4.2) |
| H | A c8 with `bbr_rs` and the gate on | S−1, S | 6 | 3 | reported |

- **Order (fairness, fixed now).** Each group runs every arm once per cell, in the arm order `random.Random("ob-order:7111:<stage>:<g>:<cell>")`. Each arm runs a fresh sha-checked copy of its seat binary in the slot drawn by `random.Random("ob-slot:7111:<stage>:<g>")`, the stack session's design after the A/A seat check. The realised position counts are printed and not asserted. C keeps plan 51's rotation (one seat).
- **Env.** `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1` on every row of every arm. No arm env token outside F (`RWM_TEST_DGRAM_SNDBUF`), H (`RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1`), M and C (`RWM_DELTA`). Everything else is on the scrub list.
- **Gate off.** Every row outside H runs the hand-off gate off (main's default) and stock quinn CC. Witness: `[GATES]` shows the gate off and `[HOFF] gate=off` (form §4.1 seat strings).
- **Confirmation:** seeds 43 and 8, the argmin pool alone, its own session (form §3.3).
- **Never shortened.** Row sizes and n are the form's. F and H are new cells with their size set here, not cut down from a registered one.

## 4. The family, the statistic, attribution

### 4.1 Statistic

- Rank-minp over the form's §3.2 family, S against B, one-sided (S worse), stratified within seed, **exact null** (every within-seed labelling enumerated, as the stack registration). The scored pools are A c2, A c8, R c2, P c2 and M c2. L is a veto pool (below).
- `CALIBRATION-OWED` prints beside the label unless the A/A calibration session (`aa-calibration-result.md`) has run by then. Its result is then cited instead.
- 41d's G keeps its registered rule (no confirmation). GZ (B against S−1) is reported.

### 4.2 Held cells and the input this batch fixes

- **A c8 is not held in this guard.** Member 2 fixes its input (E06), so by form §5.2's exception T-loss is scored on S there, and A c8 can supply ACTS.
  - Its four outcome clauses are scored like any pool, with no trade clauses unless the owner sets the bands proposed in §12.
  - B is expected out of band (stored 1.20–3.22 on leg 0). That is a finding on main, not a hold.
- **L is held** as `UNREAD-LOWCOUNT`. `truth_owed.txt` dropped L once the truth reader read data datagrams (`loss-feed-local-drops.md` §8). But 12 rows lose about 76 data datagrams each, about 900 in all, under the 1 000 floor. So L vetoes (outcomes plus T-loss not worse) and supplies no ACTS.
- **Trade clauses: none registered** (§12 proposes A c8 bands for the owner). `loss-feed-local-drops.md` §9's "trade clauses, no direction claimed" is not expressible in the form, which needs a band and a source arm.

### 4.3 Decision readouts (coded share, in-order delay; S against B, two-sided at 0.05/k)

| pool | coded share | in-order delay | basis |
|---|---|---|---|
| A c2 | down | none | M1: during the ramp the honest count exceeds Copa's cwnd (B's cwnd reaches 10 000 only at 11.5–20.6 s of 63 s rows), so `spare` = 0 clamps proactive repair |
| M c2 | down | none | as A c2 (no stored M row) |
| R c2 | down | none | M1: R rows are about 11 s, all ramp. B's ramp-mean cwnd is 1 390–2 098 (12 rows) against `sout` about 2 020, so `spare` is about 0 |
| P c2 | none | none | M1: cwnd never reaches the cap (ramp mean 416–669, about 820 after 10 s on the row read) against an honest count of about 140 gives `spare` about 5, far above the repair fraction |
| A c8 | down | none | M2: ε̂ on leg 0 falls to the wire value, so proactive repair falls by up to S−1's fed/truth; M1's ramp clamp as at c2 |

The delay direction is "none" everywhere. Neither derivation gives one: less proactive repair could raise it, and an honest feed could lower it. That leaves about 5 % `HOLD-UNPREDICTED` exposure from the delay readouts (form §4.5), and the owner-line exit applies.

### 4.4 Attribution (stated before any row)

A scored S-against-B failure, or an absolute clause, is attributed by the reported comparisons at the same clause, one-sided, p ≤ 0.05:

| S−1 v B reads it | S v S−1 reads it | attributed to |
|---|---|---|
| yes | no | member 1 (in-flight count) |
| no | yes | member 2 (loss feed) |
| yes | yes | both, named in the label |
| no | no | the stack (an interaction): both members held |

- **Absolute clauses:** IFD-ID, T-count, `rwz` and `swp` belong to member 1. T-loss at A c8, the windowed clause, F's clauses and `ld0` belong to member 2. T-complete goes to member 1 if an S−1 row fails it too, else to member 2.
- **A c2, R, P, M and L:** member 2 predicts S = S−1, since the fed pair is bit-identical where nothing drops. A two-sided S-against-S−1 move there at p ≤ 0.05/k (coded share and delay included) reads `M2-NOT-IDENTICAL`. That holds member 2 (a new registration, or an owner line), whatever S against B reads.
- **CPU under DIAG:** the gauges did not land on main first (form §6). B prints none of `ifd=`, `rwz=`, `swp=`, `ld*`, `lfe`, `lfl`; S−1 pays the first three and S all of them. A CPU clause failure is attributed by the table, and the DIAG share of it cannot be separated (no diagnostics-off stage). That is a known limit (§10).

## 5. Member 1: the in-flight count (E15)

**Changed law.** `I_i = n_i − E_i − T_i` (paper §5.7, landed on `inflight-fix` in `4a9c90ca`), shipped as "every per-path sequence charged at `BatchCounter::next_charged`; the leak guard deleted". Formula and provenance: `inflight-count.md` §5.

### 5.1 Gauge and ACTS

- **Token `infl=`**: the top-level `[DIAG]` sum over paths of `PathState::in_flight`, the post-bound count every reader takes (`available()`, `spare_capacity()`, K05's load term). B, S−1 and S all print it, so B's reading is real and not an assumed zero.
- **Row statistic:** the median over the data-sender's ticks with t ≥ 5 s (the harness's post-boot rule, `BOOT_S`). It is not the last tick, since a level gauge drains at the row's end. One rule fits every stage: R's rows are about 11 s and give 26–28 such ticks, and A's give about 230.
- **"Ran":** the row's maximum over post-boot ticks > 0, on every arm. The median cannot serve: B's L rows read a median of 0, with the count non-zero on 34–41 % of ticks.
- **Direction:** up, S against B.
- **ACTS** per stage-cell: exact one-sided rank-sum at p ≤ 0.05/k1, with k1 = 5 (A c2, A c8, R, P, M: scored and not held). Predicted ACTS at **A c2 and M c2**. A c8 and R c2 are expected to move too but are not claimed. P is predicted PIN (§5.3).
- `ifd=` is not the gauge. It is printed by S−1 and S only, as one signed value per path (`ifd=<n_i − E_i>` after `plx=` in each `p<i>:` block), and it is read by IFD-ID.

### 5.2 Absolute clauses (S−1 and S; B is not banded)

**IFD-ID (new, exact).** On every post-boot data-sender tick and every path i:

```text
infl_i − ifd_i = m_rwz,i − m_swp,i
```

- `infl_i` is the `p<i>:infl=` count; `ifd_i` = n_i − E_i.
- m_rwz,i is the mass the release floor discarded, `rwz=<binds>/<calls>/m<mass>` field 3. Each discard leaves the count above n − E by its size.
- m_swp,i is the mass the expiry sweep released, `swp=<floor binds>/<sweeps>/m<mass>` field 3. A swept charge is released again when its ack arrives, so it leaves the count below n − E by its size.
- **Why exact.** Every charge is one sequence, and every ack-arm release totals the `cum_expected` delta. The two masses record exactly what the floor and the sweep removed (`path.rs`: `rel_mass += n − in_flight`, `swp_mass += c.min(in_flight)`). Both sides are printed from one borrow of the path in one report call.
- **Writers checked** (`git grep` on `lossfeed-build`, non-test code): the count changes only in
  - `charge_in_flight` (from `next_charged`, plus `Scheduler::schedule`, which nothing calls);
  - `release_in_flight` (every ack arm, including `Scheduler::ack`, `control_msg.rs` :567/:571/:671 on the WindowAck arm);
  - the sweep in `expire_in_flight`;
  - the path-recovery reset `path.in_flight = 0` (`scheduler/mod.rs:411`).
- **Sim:** the difference read 0 on every post-boot tick of the three `sim_truth` cells (Bulk N = 1, Auto N = 1, Bulk N = 2), with both masses 0. Their 2 % + 2 slack was calibrated, not derived, and is not used here. **The mass terms have never been exercised:** no run has had a non-zero `rwz` or `swp` mass, so the identity's two correction terms are derived from the code and not yet witnessed. A host test that forces both (§12 item 7) is owed before registration.
- **Exception:** ticks after a path-recovery reset (`path timed out` / `path recovered` on that path) are printed and not scored. The reset writes the count directly and has no gauge.
- **Decision:** any scored tick off by ≠ 0 reads `ABS-FAIL` for member 1 (a single row: `HOLD-CONFIRM`, form §5.2). It names the charge or release that bypassed the ledger. All stages, all cells, c8 included: unlike T-count it needs no `sout`.

**T-count (form §5.1, the fixed input).**
- Reading: `infl/sout` on flat-outstanding tick pairs (consecutive lines with `sout` > 100 and |Δsout| ≤ 20), per-row median.
- Band: [0.90, 1.10] on S−1 and S at A c2 and M c2.
- B is printed, not banded: on 69b A c2 it reads 0.06–0.08 (median of all post-10 s ticks) and 0.12–0.15 on flat pairs (`b1_rows.out`).
- A row with no flat pair is `UNREAD` (never a pass). A cell with fewer than 10 read rows per arm is `UNREAD`.
- P (B has 0–3 flat pairs a row), R (short rows) and L (no outstanding) print it `UNBANDED` when read.
- The band is post hoc (form §5.1) and stays registered as the form set it. IFD-ID is the derived clause.

### 5.3 Bounds and the rule-18 verdicts (registered before any row)

**Bounds on the gauge's own path** (they write the count):
- the release floor (`rwz`);
- the expiry sweep's horizon floor of 250 ms (`swp`).

Bind fraction per row = Δ(field 1)/Δ(field 2) over post-boot ticks. These are cumulative counters, so a per-tick "value > 0" read would class every cell PIN after one bind (§11 item 3). Classes: PIN when every S row is ≥ 0.5, `moving` when every row is below, MIXED otherwise.

| bound | predicted class on S−1 and S | basis |
|---|---|---|
| `rwz` release floor | `moving` everywhere, fraction ≤ 0.01, mass about 0 | after the fix no release exceeds the count (`inflight-count.md` §8; sim 0) |
| `swp` horizon floor | **PIN at P and L**; `moving` at A c2, A c8 and M; R not claimed | proxy: share of B's data-sender lines (whole row, no time filter) with 4 × `rtt=` < 250 ms. P 0.98–1.00 (`rtt` 17 ms), L 1.00 (11–12 ms), R 0.02–0.21 (96–117 ms), A c2 0.02–0.12 (246–250 ms), A c8 0.00–0.01 (`b1_rows.out`). The proxy reads the estimator's `rtt=`, while the sweep reads `srtt()` (Copa's echo-fed srtt where set), so R may read PIN as the batch review expected |
| `swp` mass | about 0 at every c2 cell; reported at c8 | horizon ≥ 250 ms against acks within one RTT |

**Rule-18 verdict, registered now, for every stage-cell where `swp` reads PIN (predicted P and L):**
- "The in-flight expiry sweep operates as a constant there: its horizon is the 250 ms floor, and `4 × srtt` never sets it. The 4 and the 250 ms have no provenance (E15 clamp, `inflight-count.md` §5; `IN_FLIGHT_EXPIRY_MIN`). It is a backstop: it changes the count only through its swept mass, predicted about 0."
- Consequences:
  1. Those stage-cells read **PIN** (form §4.3) and supply no ACTS for member 1. Their outcome clauses still score.
  2. If `swp` mass > 0 on any row of a PIN cell, the constant-horizon backstop released live charges. IFD-ID still balances, since it carries the mass. The ledger gets a defect finding: "E15 sweep horizon pinned and acting".
  3. The fix (provenance or removal of the horizon) is its own node, not this batch.
- This verdict goes to the ledger's E15 row with the session's numbers, whatever they read.

**Bounds on the count's readers** (they do not write the count):
- Copa's cwnd cap (10 000 per path, K01; listed in E15's `clamp` field);
- K04's `min(window_rate, spare)`.

They are read and printed as `GUARD-BIND` lines and **do not class member 1's stage-cells PIN**: a cap on a reader's other input does not make the count constant. Under the stricter reading (every clamp in the closure classes the cell), A c2 and probably M c2 would read PIN through the Copa cap, since B binds it on 0.69–0.83 of post-1 s ticks at A c2 (`b1_rows.out`). Member 1 would then need R c2 or A c8 for ACTS. This choice is registered here so that the scorer cannot make it after the data.

A Copa-cap PIN at a cell is reported as K04/K05's rule-18 finding: "K04's spare and K05's I/W read W = 10 000, a constant". It is a known K01 debt (`inflight-count.md` §9).

### 5.4 Predictions (S−1 against B unless named; S = S−1 for member 1's quantities)

| quantity | cell | B (stored 69b B rows, post hoc) | predicted S−1 and S |
|---|---|---|---|
| `infl` row median, t ≥ 5 s (sum over paths) | A c2 | 114–156 | ≥ 1 800 (T-count ≥ 0.90 of `sout` 2 048): ACTS |
| | M c2 | no stored row | as A c2: ACTS |
| | R c2 | 191–839 | up, toward `sout` about 2 020: not claimed |
| | P c2 | 30–38 | about 100–140 (`sout` 136–140): PIN, so not an ACTS cell |
| | L c2 | 0 (non-zero on 34–41 % of ticks) | held: no ACTS |
| | A c8 | 877–2 049 | up: not claimed (`sout` is the whole store there) |
| T-count | A c2, M c2 | 0.06–0.08 (all ticks) | [0.90, 1.10] |
| IFD-ID | every cell | not printed | exact on every tick |
| `rwz` fraction, mass | every cell | not printed | ≤ 0.01, about 0 |
| `swp` class | §5.3 | not printed | PIN at P and L, else `moving` (R open) |
| **Copa cwnd at c8 (the node's +25 %)** | A c8 | `scw` sum over legs: ramp mean (t ≤ 10 s) 1 606–2 903; at the cap on 0.44–0.78 of post-1 s ticks; time to cap 12.5–24.3 s | ramp-mean S−1/B about **1.25**, time to cap earlier. Post-ramp medians equal the cap on both arms, so the +25 % is unreadable there. **Reported, not decisive.** Source: `store_cap_sf_bench` (the model bench, not engine rows), via the node's notes. A ramp ratio ≤ 1.0 is a ledger note that the bench's effect did not transfer |
| K05 at c8 | A c8 | leg-0 share (reported) | down: the loaded leg's honest I raises its price (`inflight-count.md` §9). The direction only; K05 stays DISHONEST-INPUT through K01 |
| outcomes (family clauses) | A, R, P, M c2 | | no regression: S/B goodput, CPU and delay inside the family's noise |

## 6. Member 2: the loss feed without local drops (E06)

**Changed law.** WindowAck arm only: `(e, r)` from `ack_merge_counter_delta` (credit first), then `m = min(c_m + released, e − r)`. The estimator is fed `(e − m, r)`; the release, `sched.ack` and the ackdiag gauge keep `(e, r)` (`loss-feed-local-drops.md` §6; paper §11.3 and §2.6 on `lossfeed-build`).

### 6.1 Gauge, readings, witness

- **Gauge: `plc=`** in the `p0:` block, leg 0's cumulative fed loss, the value the rate laws read. Every arm prints it.
  - Reference arm: **S−1** (member 2's own increment, §6.1 of the form); S against B is reported.
  - Direction: down. Row value: last data-sender tick (cumulative).
  - Eligible stage-cells: **A c8 and F** (k2 = 2, ACTS at p ≤ 0.025). Elsewhere the drop log is empty by design (D = 0, the law's zero point). Member 2 is `BLIND-BY-DESIGN` there: no `VOID-INERT`, no replacement spent, and the identity reading of §4.4 instead.
- **B's and S−1's readings of the same quantity** (the `ld*` gauges are on S only):
  - `dgq<i>[full=]`, the sends that met quinn's eviction predicate (`io_owner.rs`, on main);
  - `dgev<i>=`, `hand − tx`, evictions plus what is still queued.
- **Execution witness, on every S row of an eligible cell:**
  - `ld0` field 1 (evicted data) > 0 wherever `dgq0 full=` > 0 on that row;
  - `ld0` field 1 + field 2 within 2 % of `full0` where `full0` ≥ 2 600 (§2 of the derivation: below that the excess is inside wire noise);
  - `ldr0` field 1 = 0 on rows whose drain checks (field 2) > 0;
  - `ldm0` bind fraction (binds/acks) ≤ 0.01, reported.
  - A row with `full0` > 0 and `ld0` = 0 is `VOID-INERT` for member 2.
- **The stack precondition (S−1 at A c8 leg 0):** `full0` > 0 on the row, and on rows with `full0` ≥ 1 000, fed/truth > 1.10.
  - This is read before ACTS. If fewer than 10 S−1 rows at A c8 show `full0` > 0, A c8 is BLIND for member 2 and F carries the witness.
  - Main's 2 642–34 011 (`evict-a.out`) came from rows with the dishonest count. On the stack, the honest load term and the ramp clamp may move traffic off leg 0. So no S−1 eviction count is predicted.
- **GUARD-BLIND for member 2** iff neither A c8 nor F reads ACTS. F reads BLIND when fewer than 10 MIDT rows show `full0` > 0.

### 6.2 Stage F (forced eviction on the twins)

- Precondition: MIDT `full0` > 0 on every row (the seam acted).
- MIDT: fed/truth > 1.10 on rows with `full0` ≥ 1 000. The sim read 1.682 at 64 KiB on main's code.
- CANDT: per row fed/truth in [0.90, 1.10] (c2 rows lose well over 1 000 datagrams); the execution witness of §6.1; the windowed clause of §6.3.
- ACTS: `plc` CANDT against MIDT, down.
- F's outcome clauses (goodput, CPU, delay) are reported with their ratios. They never enter the family: the binaries are twins, and a 1 MiB buffer is not shipped.

### 6.3 Absolute clauses (S; B and S−1 printed)

| clause | where | band | note |
|---|---|---|---|
| T-loss (form §5.1) | A c8, both legs, per row (leg 0 loses about 13 000 a row) | [0.90, 1.10] on **S**: the fixed input, scored on CAND (§5.2's exception) | B expected 1.20–3.22 on leg 0, S−1 out of band where it evicts; both printed |
| windowed T-loss | A c8 leg 0, and F (single leg) | per 2 s window with ≥ 200 wire losses and ≤ 2 % non-data share: fed/truth in [0.8, 1.25] on ≥ 90 % of qualifying windows, per S row; a row with < 5 qualifying windows or < 50 % coverage is UNREAD (never a pass) | `offbulk_windows.py` and `wire_sample.sh` (on `stack-session`); fed = Δ`lfl0`/Δ`lfe0` on S. The thresholds are provisional until a calibration exists, and the clause scores S only |
| T-loss elsewhere | every stage, both arms | form §5.2 four-case rule | A c2, R and P at 0.97–1.02 on the stored rows (`ltruth-*.out`); M has no stored row; L `UNREAD-LOWCOUNT` |

### 6.4 Predictions (against S−1)

| quantity | cell | predicted |
|---|---|---|
| leg-0 `plc` | A c8 (rows where S−1 evicts), F | S < S−1, ACTS. The magnitude is S−1's excess over wire loss, which is about its `full0` share of the leg's sequences |
| T-loss leg 0, per row | A c8 | S in [0.90, 1.10], point 0.98–1.02 (telescoping, §6 of the derivation: D_late ≤ start-up offset) |
| `ld0` against `full0` | A c8, F | within 2 % where `full0` ≥ 2 600 |
| `ldr0`, `ldm0` | A c8, F | 0 and ≤ 0.01 |
| coded share leg 0, `cod`, `pslot` | A c8 | down, by up to S−1's fed/truth (r ≈ ε/(1 − ε)) |
| `retx`, requested repair, leg 0 | A c8 | up (evicted holes are repaired reactively, §5.2 of the derivation) |
| NACK budget's worst path (on `plc` as proxy) | A c8 | moves from leg 0 to leg 1 on rows where S−1's leg 0 over-reads |
| GE burst (E08) on leg 0 | A c8 | mean burst and σ²_burst down (reported) |
| everything | A c2, R, P, M, L | `full0` = 0 and `ld0` = 0 on both arms; S = S−1 (two-sided, §4.4) |
| CPU per GB | c2 / c8 | +0.03 to +0.05 / +0.03 to +0.11 s/GB from the host bench (§11 of the derivation), about +0.2–0.8 %: below the resolution of any clause, so no CPU clause moves |

### 6.5 Stage H: the gate on (reported)

- **Why it is there.** The hand-off gate is the likely new default, and main's gate rows read `full0 = 0` on 18 of 18 (69b G). With the gate on, member 2 should be inert.
- **Predictions:**
  - `full0 = 0` and `ld0 = 0` on every S−1 and S row;
  - `plc` S/S−1 identical (two-sided rank-sum p > 0.05).
- **CPU per GB S/S−1** is printed with its realised d80. At 6 + 6 on c8 the resolution is about 12 % (§51), so H bounds the per-send cost from above and does not measure it. The host bench is the measurement.
- **If any H row evicts,** member 2's witness there is read as in §6.1 and reported. It changes no label.

## 7. Row witnesses and voids (form §4.1, with these additions)

| witness | arm | void |
|---|---|---|
| seat sha and strings: BASE no `ifd=` and no `ld0`; MID `ifd=`, `rwz=`, `swp=` and no `ld`; CAND all of them plus `ld`, `ldm`, `ldr`, `lfe`, `lfl` | each | `VOID-SEAT` / `ABORT-SEAT` |
| `[GATES]` gate off and `[HOFF] gate=off` (H: on) | all | `VOID-WITNESS` |
| repair sent and used: `cod` > 0, `rr_med` > 0, `fill_coded` > 0 | **B only** (form §4.1). On S−1 and S they are outcomes: member 1 predicts `spare` = 0 clamping proactive repair through the ramp, and all of an R row is ramp | `VOID-NOREPAIR`, `VOID-NOREPAIR-RX` |
| member 1 ran: the row's post-boot maximum of `infl` > 0 | all, off Bulk | `VOID-INERT` (member 1) |
| member 2 ran: §6.1 | S at A c8 and F | `VOID-INERT` (member 2), rows kept live for outcomes |
| F's seam acted: `full0` > 0 | MIDT | BLIND for F (not void-and-replace: it is the cell's precondition) |
| hint, ρ, pacer, `RWM_DELTA` echoes; clause fields non-null | all | as form |

Replacement cap: 4 slots per stage (41d). A CAND (S) crash is a finding, never replaced.

## 8. Rule 16 and rule 17

**Headroom (rule 16)**, from the cell definitions in `lib.sh` `scenario_params`, against B's stored utilisation (69b B rows):

| cell | shaped capacity | B goodput | headroom | goodput clause |
|---|---|---|---|---|
| A c2 | 100 Mbit/s, one leg | 76.1 Mbit/s | 24 % | scored |
| A c8 | 120 Mbit/s (c2 leg 100 + c3 leg 20) | 88.6 Mbit/s | 26 % | scored |
| R c2 | 100 Mbit/s | 69.2 Mbit/s | 31 % | scored |
| M c2 | 100 Mbit/s | no stored row | read from session 2's B arm before scoring: below 5 % headroom, M's goodput clause is reported, not scored | scored if ≥ 5 % |
| P c2, L c2 | paced 70 and 0.142 Mbit/s | the pacer's | none | wire overhead instead (form §3.2) |

**Rule 17 (the scaling-structure tests).**
- What exists, on the members' branches:
  - the count against the link and against n − E at N = 1 and N = 2, and off Bulk (`sim_truth`: `lossy_paced_count_covers_the_link`, `..._off_bulk`, `..._at_two_paths`, `count_matches_closed_form`);
  - the text pin that every sequence is charged (`every_path_seq_is_charged_to_in_flight`);
  - for the loss law: `an_empty_drop_log_feeds_the_shipped_pair` (D = 0), `local_drops_are_per_path` (N = 2), the per-ack pins, `local_drop_telescoping_adds_the_held_credit` and the absolute sim cells.
- Missing, and owed before either member merges (not a session precondition):
  - a property test of `I = n − E` over N = 1…8 with synthetic charge and release streams;
  - the sweep horizon's unclamped `4 × srtt` tested apart from its 250 ms clamp (§5.3's verdict says the clamp is all that operates at P and L);
  - `wire_loss_pair` over N = 1…8.

## 9. Budget and sessions (form §7 row times)

| session | content | rows | worst case (s) | `LD_HARD` |
|---|---|---|---|---|
| R (rehearsal) | one smoke row per (stage, arm), the twins, F's buffer check, H's gate echo; pins | about 45 | 5 400 | launch + 2 h |
| 1 | G (B v S) and GZ (B v S−1): 2 × 2 930; E: 36 rows × 65 = 2 340; installs 260; replacements 3 × 600 | 228 | **10 260 (2.9 h)** | launch + 3.5 h |
| 2 | A (c2 + c8) 72 × 80; R 36 × 30; P 36 × 75; M 36 × 80; installs 260; replacements 2 400 | 180 | **15 080 (4.2 h)** | launch + 4.5 h |
| 3 | C 72 × 80 (two cells); F 24 × 80; L 36 × 75; H 12 × 80; installs 260; replacements 4 × 600 | 144 | **14 000 (3.9 h)** | launch + 4.5 h |
| (4) | confirmation of the argmin pool, if `HOLD-CONFIRM` (B and S) | 24 | about 2 800 | own |

- **Stage start thresholds** (the stage's seconds + 600, never below 1 800): G and GZ 3 530 each, E 2 940, A 6 360, R 1 800, P 3 300, M 3 480, C 6 360, F 2 520, L 3 300, H 1 800.
- **Session 3's order:** C, F, L, H. H is cut first, then L; a cut stage reads no PASS (plan 67's rule).
- **F's risk.** If 1 MiB makes F's rows run to their 200 s timeout (24 × 200 = 4 800 s), session 3's worst case reaches 16 880 s, over `LD_HARD`. The truncation rule then cuts H and part of L, and the amendment rule of §2 does not change this.
- Session 1's E and session 3's F use the test-seams seats, installed and sha-checked like the others.
- The two-session default-off split of form §7 becomes three here because the extensions (C at two cells, L, E with twins at three arms) and F and H do not fit one `LD_HARD`.

## 10. Known limits, stated before the rows

- **Gauges did not land on main first** (form §6). Two things follow:
  - B rows cannot fail `VOID-INERT` on member 1's new tokens, which is why the gauge is `infl=`;
  - the DIAG print cost of the new tokens rides on S−1 and S only (§4.4).
  Landing `ifd=`, `rwz=` and `swp=` on main through the gauge-only exemption (§3.6) first would remove that from member 1. It was not done, and it is the coordinator's call whether to do it before the rehearsal.
- **Member 2's magnitudes rest on rows of main's dishonest count.** The stack may evict less at A c8. F exists for that case, but F is a twin cell with a non-shipped buffer: it proves the law executes and is honest, not that S's outcomes improve where it matters.
- **A Copa-cap PIN** (§5.3) is reported for the readers, not for member 1's ACTS. That is a registered choice, not the form's mechanical reading.
- **The swp proxy** reads `rtt=`, not `srtt()`. R's class is not predicted.
- **The windowed clause's thresholds** are provisional (`offbulk_windows.py`), and it scores S only.
- **One session is one draw.** With `CALIBRATION-OWED`, a family p near 0.05 is read with the A/A result when it exists.

## 11. Harness work the session needs (not built here)

Base: branch `stack-session` (`706e3a59`), plus `harness-offbulk`'s `2fe6bf55` and `f74b0b9e` (the confirmation wiring), merged. Each item is marked by what was checked on that tree.

1. **`plan_offbulk.parse_members`: tokens with a `:` and per-condition arms** (verified missing). The token regex rejects `p<i>:infl=`; member 1 uses top-level `infl=`, so that is optional. An `also` condition takes the member's arms, while member 2 needs `plc=` on every arm and `ld<i>=` on C only, so add `also ... on C`. Add `against P` (the member's reference arm, §6.1). Today `against` is silently ignored.
2. **Row statistic per member** (verified missing): `read_token` takes the last tick. Add a post-boot median for `infl=` (t ≥ 5 s) and a post-boot maximum for its "ran" (§5.1); keep the last tick for cumulative tokens (`plc=`, `ld`).
3. **Cumulative bind gauges** (verified wrong for these tokens): `offbulk_gauge.bind_fraction` counts ticks whose first number is > 0. For `rwz=` and `swp=` (`binds/calls/m<mass>`, per path in the `p<i>:` block) use Δ field 1 / Δ field 2 post-boot, plus the mass (field 3, `m` prefix). Print `GUARD-BIND` per bound, including the Copa cap's share of ticks at 10 000 per path (`scw=`), as reported.
4. **IFD-ID reader** (verified missing): per tick and path, `p<i>:infl=` against `ifd=` (one signed value; `tcount.IFD_RE` expects `ifd=<I>/<n−E>` and matches nothing on these builds) and the two masses. Skip ticks after a path reset; exact equality; one `GUARD-ABS IFD-ID` line per cell.
5. **T-count** (verified mismatched): make `tcount.py` read `infl/sout` on every arm, the form's quantity, and drop the `ifd` two-field branch. Band S−1 and S at A c2 and M c2.
6. **Member 2's reference arm and eligible cells** (verified missing): `offbulk_family` reads each member's `law_reads` on `c["base"]` against `c["cand"]`. Member 2 needs P against C, k2 over {A c8, F} only, `BLIND-BY-DESIGN` elsewhere with no `VOID-INERT`, and the S−1 precondition of §6.1 (`full0` > 0 on ≥ 10 rows, fed/truth > 1.10 where `full0` ≥ 1 000).
7. **Attribution table** (partly present: `res.attribution`, `GUARD-ATTRIBUTION`): add the four-row rule of §4.4 per clause, the absolute-clause owners and `M2-NOT-IDENTICAL` at the no-drop pools.
8. **Stage F** (verified missing; `RWM_TEST_DGRAM_SNDBUF` is on `scrub_env.txt`): a table (c2, Auto, 600 MB, timeout 200), arms MIDT and CANDT, the env token forwarded on F's rows only (a per-stage scrub exception, with a stub case showing it reaches no other row), `RWM_WIRE_SAMPLE=1` on both arms, the rehearsal's `full0` > 0 check and its single registered fallback (65 536).
9. **Stage H** (verified missing; no `HOFF_GATE` in the off-Bulk modules): A c8 with `RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1` as an arm env on P and C, 6 groups, the `[GATES]`/`[HOFF] gate=on` witness, report only.
10. **Gate-off witness on every other row** (unverified in `s_offbulk`): `[GATES]` gate off, `[HOFF] gate=off`.
11. **Stage E as the form's R2** (verified missing in `plan_offbulk`, which runs 12 plain rows per arm and no twins): 6 plain + 6 twin rows per arm for three arms, `[ACCT]`/`[ACCT-RX]` kept, R2-HOLD on S against B, the S−1 readings reported.
12. **Twin seats** (verified missing: `seats()` knows BASE, MID, CAND): BASET, MIDT, CANDT pins, strings and installs, and the MIDT build recipe (MID plus the `ca119735` seam hunks).
13. **Session split and budget** (verified different): on this block `session_stages` gives `offbulk-3` = L, E, C, and `budget` prints 8 180 s for it. That counts C at c2 only (it uses `STAGE_CELLS`, not the registration's `C cells`) and adds no replacements. Here session 1 = G, GZ, E; session 3 = C, F, L, H in that order, with budgets and start thresholds per §9.
14. **Windowed clause at F** (present at A c8 only, `WIRE_CELL`): extend `wire_env` and the reader to F's single leg.
15. **Exact null** (present: `offbulk_family` reads `reg["null"] = "exact"`; its three-arm batch path is unverified). **L as a held veto with three arms** (unverified): `UNREAD-LOWCOUNT` handling exists in `truth_check`; check that the batch path vetoes and reads no ACTS.
16. **Seat strings** (present, `strings()`): MID must hold `ifd=`, `rwz=`, `swp=` and not `ldm`; CAND all; BASE none. The batch fixture's member line is stale (`ldm<i>= field 2`, `stages E`), so replace it with this registration's block.
17. **Two parser bugs** (verified, §13.1): with a batch, a block-level `Decision readouts` line holding cell items crashes `parse_registration` (`dict(ro, **reg["readouts"])` with tuple keys), and the `parse` verb's JSON dump fails on the members' tuple-keyed readouts. This block puts its readouts on the members line to get past the first.
18. **Stub cases:** member 2 silent at A c8 with F acting (no GUARD-BLIND), both silent (GUARD-BLIND names lossfeed), IFD-ID off by one (ABS-FAIL member 1), a `swp` PIN at P (P reads PIN, no ACTS), H evicting (reported only), F's seam inert (F BLIND).

## 12. Owed before VM contact, and owner decisions

1. **Owner: trade bands at A c8 (proposed; none registered until set).** In-order delay S/B ≤ 1.25 and `cpu_cli/GB`, `cpu_srv/GB` S/B ≤ 1.12, source arm S in-stage. Goodput needs a lower band (S/B ≥ 0.95), which the parser does not take (§11 item 1 would extend it).
   - Why: member 2 moves c8 repair from proactive to reactive, and member 1 changes c8 placement. Without bands, a c8 regression reads FAIL, not TRADE.
2. **Owner or coordinator: land member 1's gauges on main first** (§10). If yes, B also prints `ifd=`, `rwz=` and `swp=`, so B's seat strings and DIAG CPU change. The gauge stays `infl=`. That is an amendment.
3. **Gate 1's reviewer** re-derives the 13 `reads:` sets (§2).
4. **Ledger:** E15's `clamp` field still reads "none on the count". It should list the release floor and the sweep floor with their gauges (`rwz=`, `swp=`), as `inflight-count.md`'s proposed row does. The rule-18 verdict of §5.3 lands there after the session.
5. **Harness** §11, with its stubs, then the rehearsal on the registration commit.
6. **Calibration:** cite the A/A session's result if it exists by the registration commit; else `CALIBRATION-OWED`.
7. **IFD-ID's mass terms, a host test (owed before registration).** A `scheduler` unit test drives one `PathState` through:
   - charges;
   - a release larger than the count (the floor binds);
   - a sweep past the horizon;
   - the swept charges' late acks.
   At every step it asserts `in_flight − (n − E) = m_rwz − m_swp` from `ledger_gauges()`. Without it, IFD-ID rests on reading the code.

## 13. Registration block (form §9.1; parsed by `plan_offbulk.py`)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: batch-1 (inflight-fix then lossfeed-build); fixes: model-fix-inflight-count, rate-defect-loss-feed-local-drops; ledger rows: E15, E06; default-off arm: no
- BASE: main 60da0305b30d5a29b1f97448fb7b538060124328 (merge base); STACK-1: 0ab561789fa50a7a4a1ae9b10590e2bc263ed8bd; CAND: 5e27c98c63eeeadca7ef01c1be0ffca70a1eb33a; engine tree: (at the rehearsal)
- Changed law: scheduler/path.rs::PathState::charge_in_flight via net/mod.rs::BatchCounter::next_charged (paper 5.7); scheduler/path.rs::PathState::local_drop_match from net/control_msg.rs WindowAck arm (paper 11.3)
- Batch members: inflight-fix: token infl= ran > 0 direction up fixes T-count readouts A/c2-100 coded_share=down inorder_delay=none readouts M/c2-100 coded_share=down inorder_delay=none readouts R/c2-100 coded_share=down inorder_delay=none readouts P/c2-100 coded_share=none inorder_delay=none | lossfeed: token plc= ran present direction down against P fixes A/c8-100 fixes T-window readouts A/c8-100 coded_share=down inorder_delay=none also ld<i>= field 1 ran > 0 cells A/c8-100, F/c2-100
- Bounds in the closure: release-floor=rwz, sweep-horizon-floor=swp
- Stages: core A, R, P, M; extensions L, E, C; C cells c2-100, c8-100; registration stages F (forced eviction, twins), H (gate on, reported)
- Headroom (rule 16): A c2 24 %, A c8 26 %, R c2 31 %, M c2 read in session; P and L paced (section 8)
- Trade clauses: none
- Decision readouts: per member, on the Batch members line (section 4.3)
- Absolute clauses: held cells at this date L (UNREAD-LOWCOUNT); fixes an owed input? A/c8-100 T-loss (E06), T-count and IFD-ID (E15), T-window (E06)
- Predictions: sections 5.4 and 6.4
- Budget: sessions R, 1, 2, 3 as section 9; worst 10 260 / 15 080 / 14 000 s; LD_HARD launch + 3.5 h / 4.5 h / 4.5 h
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 + 12 per cell; exact null
- null: exact
- order: randomised 7111

### 13.1 Parse check

Run on the `stack-session` tree (`706e3a59`), calling `parse_registration` directly, since the `parse` verb fails (§11 item 17). It reads:
- variant law, the three commits, extensions L, E, C, C cells c2 and c8, null exact, order seed 7111, trades none;
- `fixes_input` T-count, A/c8-100, T-window, and the two bounds;
- member 1 `infl=` up, ran > 0, with its four readouts; member 2 `plc=` down with the `ld<i>=` field-1 condition at A c8 and F;
- arms B, P, C and seats BASE, MID, CAND; 72 rows at A and 36 at R, P, M, L and E.

Silently dropped by today's parser:
- `against P` (§11 item 1);
- F and H (§11 items 8 and 9);
- the IFD-ID clause (§11 item 4).

`strings()` asks every seat for `infl=` and `plc=` only (§11 item 16).

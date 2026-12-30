# Law ledger: a correctness audit of every shipped law

Status: AUDIT. There are no engine changes and no VM. Base: `github/main` at `cbe2be3f`
(2026-11-13). Branch-only rows say so: `snapver-law` at `8191b3de`, `bbrrs-r3` at `d1fadd7c`,
`slaw-gauge` at `d416d59b` (E13, E14), and the store-law derivation (F07, `store-law-r68.md`).

**Why.** The owner wants the product fast, with the mathematical modelling correct first. Several
laws have been found pinned, degenerate or fed over-read inputs (status §3.10 items 1–9, §53
Erratum 1). This ledger puts every law in one place, gives each a verdict under FORMULA-FIRST and
NO-MODE-SWITCH (`CLAUDE.md`; measurement discipline rules 17–18), and orders the fixes.

**Files.**
- `law-ledger.yaml` is the source of truth, readable by a machine. Every row has `id, name,
  verdicts, priority, depends_on, evidence`. It also has `rank`, `ships_with`, `fix_class`,
  `measured`, `gauge` and the ten audit columns.
- `law-ledger/render.py` checks the YAML: unique ids, resolvable `depends_on`/`ships_with`, valid
  tags, and ranks 1..N with each used once. It then regenerates the marked blocks of this file.
  `python law-ledger/render.py --check` fails if this file is stale.

**Sources reused, not redone.** Each is cited where a row depends on it:
- the paper reconciliation (`paper-recon`, `w3-paper-reconciliation.md`, on `fdad664e`);
- the bounding tests (`bound-tests`, merged into main; this ledger records the bounds as landed);
- the wasm audit (`wasm-modeswitch-audit`, `docs/derivations/wasm-modeswitch-audit.md`);
- the §44 law inventory and its erratum;
- the §3.4 / paper §11.2 open-constants register;
- the W1.2 derivation (`derive-w1`, `w1-who-limits.md`);
- `p0-dwell-diag.md` and `dup-diag.md`.

**How the code was read.** Four read-only lookup passes covered store/emission/shed, recovery,
scheduler/CC/estimators and math/rate/wasm. They located each law with file:line on `cbe2be3f`.
I re-read these lines myself:
- `pooled_store_cap` and its doc comment;
- `bdp_anchor`, `record_delivery` vs `rs_on_delivered` and their callers, including
  `copa_feed_attribute`'s body;
- Copa's `min_rtt` deque;
- `RateSnapshot::rate`;
- the quinn CC factory;
- the `serve_gaps` ripe-gate branches;
- `recovery_laws.rs` in full;
- the receiver refresh's srtt source and the estimator seed;
- the NACK throttle;
- `TaperBudget`;
- `store_gate_released`;
- `place_costs` and `expected_delivery_load_at`;
- the `wire_rtt` field doc;
- `clamp_cwnd_with_anchor`.

Every other row's file:line and formula come from the lookup passes and were not re-read; those
rows are P2/P3. Every Appendix A function name maps to a row or to the exclusion list below.

**Excluded (not laws).** Instruments and resource bounds that no decision reads:
- `[ETA]` (`net/eta.rs`), `[HOLD]` (`net/holddown.rs`), `stall_threshold_us`, `LAG_TICK`;
- the I/O-owner channel depths, `VIEW_REFRESH`, `INBOUND_BATCH_MAX`, `CONTROL_SEND_TIMEOUT`;
- `qnative_window_n`, which has no engine caller;
- `contract_stall_s`, reached only from the off three-term cap, which is in F04;
- the removed arms (`archive/RWM_*`).

The shared pieces of two laws are folded into one row:
- `BULK_TAIL_BUDGET` is in R05;
- the knee 2048, boot 128 and floor 10 are in F01;
- `MAX_NACK_GAPS` is in C02.

## 1. Verdict criteria (advisor-reviewed before the audit)

| tag | meaning here |
|---|---|
| `OK` | Four conditions hold. (1) The formula is in the paper with per-symbol provenance. (2) The code has the same shape: order in N, units, monotonicity. (3) Its inputs measure what the law's sentence assumes. (4) No hint, `reliable`/ρ, or δ/ρ threshold selects a different formula. `OK` alone does not mean verified: the `measured` flag says whether the law was ever measured in its operating regime, and the distribution counts "OK but unverified" separately. |
| `DIVERGENT` | Code and paper differ in shape, input or constant. Since `bound-tests` merged, the evidence line says whether a test bounds the divergence. An unbounded divergence ranks higher. |
| `UNDERIVED` | A symbol or constant has no provenance (measured with its sweep, cited, a declared dial, or a resource bound stated outside the law). A "declared corner" and "the argmax of a failed sweep" count as underived. |
| `PINNED(cells)` | The output sits at a bound (floor, ceiling or search cap) over the operating range. The threshold is **a bind fraction ≥ 0.5 at a measured cell**. It is declared here, since rule 18 names no number, and the fraction is printed. A two-valued floor/cap law (T_cut) is `PINNED`, following §3.10's usage. |
| `DEGENERATE(cells)` | The law body or an input is constant, or the law sits on its trivial branch, over the regime: r ≡ 0, the P_fec = 0 side, an input that is a constructor seed. |
| `DISHONEST-INPUT` | An input measures a different quantity from the one the law's sentence names. The estimator row carries the tag. A consumer row carries it only where that input is live in that law, and it lists the estimator in `depends_on`. A cited constant applied to the wrong coordinate (RFC 9002's 9/8 on a dwell-inclusive age) is `DISHONEST-INPUT`, not `UNDERIVED`. |
| `MODE-SWITCH(live\|dead)` | Only a hint equality, the `reliable`/ρ boolean, or a δ/ρ threshold that selects a different law. Experiment gates, continuous clamps in the δ maps and path-count branches go in column 8 as notes. `live` means the default build or UI reaches it; `dead` means only tests do. |

**Column 6.** "No gauge" is itself a finding, recorded in the `gauge` flag. A clamp with no gauge
is never tagged `PINNED` on a guess.

**Priority.** Priority combines correctness impact with reach. Reach means what the default build
actually executes, at what the L1 cells actually run: `--protocol-hint bulk` with
`--window-reliable` (`tools/l1/perf_rwm_c.sh:38`). The default hint is Auto, and Auto has never been
measured.

| P | rule |
|---|---|
| P0 | The decision is wrong by a large factor on the default path at a measured cell, with a user-visible cost. |
| P1 | Default path, and the law is wrong or unverifiable, with a plausible material cost. |
| P2 | Bounded cost, or narrow reach: ρ < 1, Realtime, one cell, or a candidate branch. |
| P3 | Opt-in arm, model only, dead code, or cosmetic. |

**Rank** orders the fixes within and across priorities. The tie-break puts the row with the most
dependents first. **Fix class** is kept separate from rank. It is one of: input, law change needing a
battery, gauge, paper, owner call, delete, merge, model, measurement.

## 2. Distribution

<!-- BEGIN:dist -->
- rows: 94
- verdict tags (a row may carry several): OK 28, DIVERGENT 18, UNDERIVED 37, PINNED 7, DEGENERATE 17, DISHONEST-INPUT 27, MODE-SWITCH 1
- rows that are OK only: 28, of which not measured in regime (OK but unverified): 24 (D01, D02, D03, D04, D05, D06, F02, R06, R08, S04, S08, C12, M03, G01, G02, G03, G04, G06, G07, G08, G09, G10, G11, G12)
- priorities: P0 8, P1 15, P2 31, P3 40
<!-- END:dist -->

## 3. Summary, in fix order (every row is ranked; rows with fix class "none" come last)

<!-- BEGIN:summary -->
| id | law | verdicts | priority | rank | depends on |
|---|---|---|---|---|---|
| [E04](#e04) | Copa max_bw / btlbw (delivery-rate max) | DISHONEST-INPUT | P0 | 1 | - |
| [E03](#e03) | Copa min_rtt (RTprop) | DISHONEST-INPUT | P0 | 2 | - |
| [F01](#f01) | pooled store cap | PINNED(c8,c1s,c2 at every δ), DISHONEST-INPUT, UNDERIVED | P0 | 3 | E03, E04 |
| [E13](#e13) | lifetime echo minimum l-hat (WinSampler::life_min; gauge branch github/slaw-gauge, not on main) | DISHONEST-INPUT | P0 | 4 | - |
| [E14](#e14) | boot brake b-hat0+ (WinSampler::close; gauge branch github/slaw-gauge, not on main) | UNDERIVED, DISHONEST-INPUT | P0 | 5 | E03 |
| [F07](#f07) | store-law candidate allowance sigma + q(delta)*l-hat (R6.2 / R6.7 line; derivation only, not built) | UNDERIVED, DISHONEST-INPUT | P0 | 6 | E13 |
| [C02](#c02) | packet threshold 3 and the 20-gap report horizon | UNDERIVED, DEGENERATE(c8: the law sees only old holes) | P0 | 7 | F01 |
| [C03](#c03) | snapshot-order filter (on main since §54, merge 516dc13a) | OK | P0 | 8 | - |
| [K09](#k09) | quinn BBR (the default substrate CC) | DISHONEST-INPUT | P1 | 9 | K16 |
| [E01](#e01) | app-echo RTT EWMA (est.rtt()) | DISHONEST-INPUT | P1 | 10 | - |
| [E11](#e11) | pooled recovery srtt (max over live paths of est.rtt()) | DISHONEST-INPUT | P1 | 11 | E01 |
| [E10](#e10) | receiver's srtt for the refresh clock (published TX view) | DEGENERATE(all one-way cells) | P1 | 12 | E01 |
| [C07](#c07) | receiver hole refresh (hole_nack_refresh) | DEGENERATE(all one-way cells), UNDERIVED | P1 | 13 | E10, E01 |
| [C05](#c05) | per-sequence retransmit cooldown | DISHONEST-INPUT, UNDERIVED | P1 | 14 | E11 |
| [C01](#c01) | per-path time threshold 9/8 * max(srtt, ewma) | DISHONEST-INPUT | P1 | 15 | E11, F01 |
| [C09](#c09) | NACK repair throttle (NackCongestionState x MAX_NACK_REPAIRS_PER_NACK, per-period nack cap) | UNDERIVED | P1 | 16 | E03 |
| [R01](#r01) | rate mix r(beta) | DEGENERATE(L1 cells: Bulk with chi = 0) | P1 | 17 | R02, R05 |
| [R02](#r02) | controller_rate (anchor term body) | UNDERIVED, DISHONEST-INPUT | P1 | 18 | E07, E08, E01 |
| [C04](#c04) | legacy age gate srtt/2 (the shipped N = 1 recovery law) | DIVERGENT, UNDERIVED, DISHONEST-INPUT | P2 | 19 | E11 |
| [C06](#c06) | tail-sweep timeout | PINNED(c2, c8), UNDERIVED, DISHONEST-INPUT | P2 | 20 | E11 |
| [R07](#r07) | W* derived window and the keep-behind clip | DIVERGENT, UNDERIVED | P2 | 21 | E07, E01 |
| [R03](#r03) | P_fec normal approximation (truncated) | DIVERGENT, DEGENERATE(below r = eps/(1-eps)) | P2 | 22 | - |
| [R04](#r04) | r_saturation soft cap | UNDERIVED, DIVERGENT, DISHONEST-INPUT | P2 | 23 | R03, E01 |
| [E07](#e07) | BOCD predictive_loss_upper (eps upper quantile) | DIVERGENT, DISHONEST-INPUT, UNDERIVED | P2 | 24 | E06 |
| [E08](#e08) | Gilbert-Elliott estimator (sigma2_burst, mean burst, mass stats) | DIVERGENT | P2 | 25 | E06 |
| [E09](#e09) | RTTVAR stand-ins (0.1*SRTT for P_lost, 0.125*SRTT for chi) | UNDERIVED, DIVERGENT | P2 | 26 | E01 |
| [R05](#r05) | completion exposure chi and BULK_TAIL_BUDGET | UNDERIVED, DEGENERATE(tunnel) | P2 | 27 | E09 |
| [F02](#f02) | store gate scope (tx_paused / plain_dyn_cap require reliable) | OK | P2 | 28 | - |
| [F03](#f03) | emission burst bound (Law 0, burst = 64) | PINNED(c1s,c1d), UNDERIVED | P2 | 29 | E03 |
| [S01](#s01) | span deadline D | DIVERGENT, DISHONEST-INPUT | P2 | 30 | E01, E03 |
| [S04](#s04) | shed budget | OK | P2 | 31 | - |
| [S05](#s05) | receiver shed hold | PINNED(c2), DEGENERATE(c8: the 50 ms seed) | P2 | 32 | - |
| [S06](#s06) | taper copy decision (P_lost) | OK | P2 | 33 | - |
| [S08](#s08) | Realtime duplicate source send | OK | P2 | 34 | - |
| [S09](#s09) | symbol packing and emission-batching scope (turn_quantum, pack_hold_us, emit_batch_on) | UNDERIVED | P2 | 35 | - |
| [K05](#k05) | placement cost (place_costs) | DIVERGENT, UNDERIVED, DISHONEST-INPUT | P2 | 36 | E15, E02, K01, K11 |
| [K10](#k10) | bbr_rs (the shipped substrate controller, the only one since ADR-0091) | DIVERGENT | P2 | 37 | - |
| [K11](#k11) | quinn datagram send buffer (4 MiB drop-oldest FIFO per path) | UNDERIVED | P1 | 38 | - |
| [E15](#e15) | engine per-path in-flight count (PathState::in_flight) | DISHONEST-INPUT | P2 | 39 | E02 |
| [K12](#k12) | hand-off gate owner wait tau_o (branch github/handoff-gate, not on main) | UNDERIVED, DEGENERATE(68v cells: tau_o constant at 2.970 ms) | P2 | 40 | - |
| [S10](#s10) | proactive repair emission (taper density and TaperBudget accrual) | DIVERGENT, DEGENERATE(as wired) | P3 | 41 | R01 |
| [C13](#c13) | T_cut give-up horizon (wasm model) | UNDERIVED | P3 | 42 | - |
| [M04](#m04) | wasm give-up law (cartoon + sim; was V5/V6 and W14) | DEGENERATE(rho inert at Auto and Realtime under the shipped R), DIVERGENT | P3 | 43 | R03 |
| [M03](#m03) | wasm rate beta-guard and the dead classic-hint machine | OK | P3 | 44 | - |
| [M01](#m01) | wasm store pool 512 per path | DIVERGENT, UNDERIVED | P3 | 45 | F01 |
| [M02](#m02) | wasm tail target interpolation (Bulk anchor 0.05) | DIVERGENT | P3 | 46 | - |
| [K01](#k01) | Copa app-echo cwnd law (queue target, P10 floor, anchor floor and pull) | UNDERIVED, DISHONEST-INPUT, PINNED(c2, c8) | P3 | 47 | E03, E04 |
| [K02](#k02) | Copa delta off the wire signal (constant 0.5) | DIVERGENT | P3 | 48 | K01 |
| [K03](#k03) | Copa wire-mode law and TCP-compete mode (opt-in) | MODE-SWITCH(live) | P3 | 49 | - |
| [K04](#k04) | spare capacity and the active_paths saturation filter | DISHONEST-INPUT, DEGENERATE(paced c2) | P3 | 50 | K01, E15 |
| [E02](#e02) | Copa srtt / PathState::srtt() | DISHONEST-INPUT | P3 | 51 | E01 |
| [S02](#s02) | span width A* | DISHONEST-INPUT | P3 | 52 | S01, E12 |
| [S03](#s03) | trailing offset Delta | UNDERIVED, DISHONEST-INPUT, PINNED(floor 1) | P3 | 53 | - |
| [S07](#s07) | taper-cache staleness 50 ms | UNDERIVED | P3 | 54 | - |
| [R06](#r06) | r*_mass burst-tail provisioning | OK | P3 | 55 | E08 |
| [C08](#c08) | gap-report minimum interval GAP_ACK_MIN_INTERVAL = 2 ms | UNDERIVED, PINNED(c2, c8) | P3 | 56 | - |
| [C10](#c10) | reactive repair margin ceil(retx*eps) | UNDERIVED | P3 | 57 | - |
| [C11](#c11) | repair debt reduction (debt -= nacked*r) | UNDERIVED, DEGENERATE(r = 0), DEGENERATE(Realtime low rate: one ack advance per source) | P3 | 58 | R01 |
| [C12](#c12) | receiver request law (l*, request_bar, request_m; off) | OK | P3 | 59 | - |
| [K06](#k06) | placement temperature T_p = 0.15 | UNDERIVED | P3 | 60 | K05 |
| [K07](#k07) | diversity weight w_div = 1.0 | UNDERIVED | P3 | 61 | K05 |
| [K08](#k08) | repair spare near-tie band 0.8 / floor 0.25 (opt-in) | UNDERIVED | P3 | 62 | K04 |
| [E12](#e12) | SendRateAnchor (the rate A* multiplies) | UNDERIVED | P3 | 63 | E01 |
| [F04](#f04) | store-cap control and off arms (STORE_PATHS=0, DELTA_CAP=0, SUM_CAP=0; the RWM_THREE_TERM engine arm was removed in untangle U1, law kept as a pure function) | UNDERIVED | P3 | 64 | F01 |
| [F05](#f05) | generation pipeline depth M* (opt-in seat) | UNDERIVED | P3 | 65 | E03 |
| [R09](#r09) | generation repair floor 0.15 / 0.20 (opt-in seat) | UNDERIVED, DIVERGENT | P3 | 66 | - |
| [G01](#g01) | placement split (place_symbol law vs best-goodput pick) | OK | P2 | 67 | - |
| [G02](#g02) | SACK release scope (store_sack_release_on, sender_sack_tx) | OK | P2 | 68 | - |
| [G03](#g03) | multipath hole law scope (recov_mp) | OK | P2 | 69 | - |
| [G04](#g04) | single-path hole law scope (recov_sp, gate default off) | OK | P3 | 70 | - |
| [G06](#g06) | receiver request arms scope (request_law_armed, request_arm; gates default off) | OK | P3 | 71 | - |
| [G07](#g07) | Copa plain delivery feed scope (plain_inorder) | OK | P3 | 72 | - |
| [G08](#g08) | object-corner domain refusal below rho = 1 | OK | P3 | 73 | - |
| [G09](#g09) | receiver reorder buffer seat (never-pass buffer vs hold/expiry/force-drain) | OK | P2 | 74 | - |
| [G10](#g10) | delivery on a full consumer channel (hold vs drop) | OK | P2 | 75 | - |
| [G11](#g11) | receiver shed hold arm (recv_shed_on) | OK | P2 | 76 | - |
| [G12](#g12) | receiver hole timer (refresh vs give-up) | OK | P2 | 77 | - |
| [E05](#e05) | quinn wire SRTT (wire_rtt mirror) | OK | P3 | 78 | - |
| [E06](#e06) | per-path loss estimate eps-hat (tx EWMA) and its feed | DISHONEST-INPUT(c8, no-copy arm) | P3 | 79 | - |
| [F06](#f06) | SACK-clocked release (store_gate_released) | OK | P3 | 80 | - |
| [R08](#r08) | rate cadence min(5 ms, SRTT/4) | OK | P3 | 81 | E01 |
| [D01](#d01) | delta(hint) named points / delta_price | OK | P3 | 82 | - |
| [D02](#d02) | b(delta) span horizon | OK | P3 | 83 | - |
| [D03](#d03) | q(delta) CoDel setpoint | OK | P3 | 84 | - |
| [D04](#d04) | beta(delta) bulkness | OK | P3 | 85 | - |
| [D05](#d05) | w_bw(delta) placement loss weight | OK | P3 | 86 | - |
| [D06](#d06) | t_tail(delta) tail target | OK | P3 | 87 | - |
| [R10](#r10) | dead-path horizon DEAD_PATH_TIMEOUT (leg liveness) | UNDERIVED | P1 | 88 | - |
| [K13](#k13) | quinn BBR b-hat in the simulator (stock controller on the 1 ms clock) | DEGENERATE(sim: b-hat constant at s / 1 ms on every leg), DIVERGENT | P1 | 89 | - |
| [K14](#k14) | quinn BBR b-hat over-read on the VM (main's default controller) | DISHONEST-INPUT, DIVERGENT | P1 | 90 | - |
| [K15](#k15) | hand-off gate admission bound B_i < beta_i (shipped, unconditional) | DEGENERATE(sim c8 static W 192-448: hand_bind 0.00 on G7) | P2 | 91 | K10, K12 |
| [K16](#k16) | quinn rtt.min() (lifetime minimum of RTT samples taken on the endpoint-poll stamp) | DISHONEST-INPUT | P1 | 92 | - |
| [K17](#k17) | bbr_rs Start-up window (the initial-window clause; quinn BBR carries the same clause) | DEGENERATE(cc_sim AL90/AL50 and 69b L: held W constant at about 2*W_init while b-hat differs 2x), UNDERIVED | P2 | 93 | - |
| [C14](#c14) | delivery-price give-up (lambda; resend test after the flight test, WindowFloor) | DEGENERATE | P2 | 94 | - |
<!-- END:summary -->

## 4. Fix order

Correctness comes first. Each item names what it waits on. "Ships with" means the items go in the
same change and battery: one without the other is wrong, not merely incomplete.

1. **E04 + E03 + F01: the store law and both of its inputs, as one change.**
   - **What is wrong.** The pooled cap reads `max_bw` at 11–24× the link and `min_rtt` at 7–33× the
     propagation delay at c8. It asks 12–43 k against a ceiling of 4 096 and sits on the clamp for
     0.74–0.98 of every run, on main.
   - **Why the fixes cannot be split.**
     - With honest inputs, the shipped law (1 + q)·Σ bw·RTprop undershoots. It has no
       hole/dwell term. At c2 it collapses to its floor (41 → 10 in 3 s, 7.2 against 89.9 Mbit/s;
       W1 §2 H1, §43).
     - So the input fixes alone break c2.
     - The law fix alone keeps reading 11–33× inputs.
   - **E04 (rank 1): an open input design, not a rewire.**
     - The default `max_bw` is the ack-interval sampler. It over-reads through ack bunching
       (§23 Q1 `MECHANISM-CONFIRMED`, paper §2.7). The honest send-interval sampler runs only on
       the Copa-feed seat.
     - Rewiring it is no fix. §23 showed that on a store-bound sender every delivered-rate sampler
       reads the cap's own throughput: the send-interval anchor under-reads ×0.1–0.5, and the law on
       it collapses to its floor. The input is circular.
     - Every candidate so far has failed:
       - the min-filtered loop time `INFLATES` (§24);
       - quinn's rate `OVER-READ`s ×7.6 (§24);
       - `bbr_rs`'s rate is `CIRCULAR` at c2 (§27);
       - receiver dispersion is `NOT-YET` (§36, §40);
       - the derivation is `NONE-CLOSES` (§34);
       - a netem-oracle L converges only at c2 (§43b).
     - The next step is a derivation: a rate the store cap does not set, or a law that does not
       need one. More samplers are not the next step.
   - **E03 (rank 2).** RTprop from a wire clock in place of a 10 s minimum of the app-echo clock.
     There are two candidates: quinn's `rtt.min()` and `bbr_rs` m̂. Neither has been tested as the
     store's RTprop. §24 option 1, the min-filtered app-echo loop time, `INFLATES`.
   - **F01 (rank 3).** Write the term the paper's own Little's-law sentence omits:
     - the hole population (1 250–1 500 slots at c8 on main);
     - the no-queue offset b₀ (§44 erratum), which has no engine source yet.

     Derive it in the paper first (FORMULA-FIRST), and put the `[SUMCAP] pin=` and `ask=` gauges on
     the battery.
   - **Soft dependency.** §48b (K09/K10) decides whether `bbr_rs`'s b̂/m̂ become the honest source.
     Do not wait on it to build the gauges and the derivation.
   - **E13 + F07 (ranks 4–5, branch-only): the replacement law's own defects, from §60**
     (`store-law-r68.md`).
     - **E13:** ℓ̂ (`life_min`) is `DISHONEST-INPUT`. It reads a jitter-tail depth that drifts with the sample count
       below the knee, or the first window's minimum above it. The fix is q(δ)·F̂ in place of q(δ)·ℓ̂.
     - **F07:** the allowance σ + q(δ)·ℓ̂ is `UNDERIVED`. It is SHORT at c2 by 1.69 ms on a converged floor, and
       δ's q band supplies about 5 of the 31 slots.
     - The E13 fix alone leaves D at +1.38 ms.
     - F07 waits on an owner call (U2), or on one c3 static sweep for the measured-spread candidate.

2. **C02 + C03: the c8 recovery horizon and the snapshot-order filter, as one change.**
   - **What is wrong.**
     - Under the 20-gap report horizon, main's packet threshold sees only holes about 3.5 s old.
     - The c8 tail is 3.95 s, and the mean in-order delay is about 5.3 s against about 1.0 s under
       lever B.
   - **Why both, together.**
     - Lever B alone raises duplicates (1 546 → 4 004), because about 99 % of the slow leg's
       reports are stale.
     - The filter brings duplicates and retransmits/GB back to or below main.
     - The filter is already formula-first on its branch.
   - **What remains.**
     - The §41c guard of the CAND + filter build against main.
     - The owner's merge call, with the costs §53 lists: c8 `rtp_floor_p0` +29 %, which is itself a
       run-minimum artefact (§3.10 item 7), and c1d duplicates +13 %.
   - **Dependency.** Independent of item 1. But the freed store slots land in quinn's p0 send
     buffer (p0-dwell-diag §2), so item 1's cap fix bounds that cost.

3. **K09: the default substrate.**
   - quinn's BBR latches a lifetime-minimum RTT, which collapses the c1s window (§47). At c2 its
     window is 1.4–4.8× the BDP.
   - `bbr_rs` is in the §48b battery.
   - Its verdict also settles the source question in item 1.

4. **E01 → E11 → E10/C07, C05, C01, C04: one honest recovery clock.**
   - **The receiver's refresh (E10 + C07).**
     - On every one-way transfer, the receiving endpoint's own sender sends nothing and gets no
       echoes. So the srtt the receiver borrows is the 50 ms `LossEstimator` seed, and the refresh
       is a constant 100 ms (§3.10 item 6, now traced to its source).
     - Publishing the data sender's current srtt does not fix it alone. At c8 that srtt is
       257–542 ms, and 2·srtt still clamps to 100 ms, so the law goes from DEGENERATE to PINNED
       with the same output.
     - The output moves only where an honest srtt is below 50 ms, as at c1s and c2 propagation. So
       E10 waits on E01.
   - **The clocks today.** Every recovery clock reads the app-echo EWMA. It carries the sender's own
     send-buffer dwell (64–282 ms at c8 on a 10 ms leg). The pooled form takes the max across legs.
   - **The effects.**
     - **Cooldown (C05):** 257–542 ms per seq on a 10 ms leg.
     - **Time threshold (C01):** about 215–390 ms.
     - **N = 1 law (C04, P2):** the shipped N = 1 recovery law is the pre-RFC `srtt/2` age gate,
       not the RFC threshold. `RWM_RECOV_MP_LAW` needs N > 1 and `RWM_RECOV_SP` is off, so
       c1s/c2/c3 run it. On a FIFO single path it probably suppresses little, but nobody has read
       `mpd_supp_age` there.
   - **The fix.** A per-path wire clock and an age from the wire send. The paper's C04 text can be
     fixed now. C01 at N = 1 (the existing `RWM_RECOV_SP` arm) is one law across N, and it needs a
     battery.

5. **C09: the NACK repair throttle (new in this ledger).**
   - A default-path AIMD heuristic decides how many retransmits a gap report may carry: at most
     10 × a multiplier, halved on "rising loss and rising RTT". It also sets a per-period cap.
   - It has seven unprovenanced constants. It appears nowhere in the paper, whether searched by
     symbol or by prose.
   - Its rising-RTT input is dwell-inclusive.
   - It has no gauge.
   - First a gauge: the per-report cap and multiplier bind fractions, at c8. By inference, not
     measurement, about 1 400 old holes compete for at most 10 retransmits per report there. Then a
     paper entry or deletion.
   - It matters for item 2's liveness note: a "spent repair budget" drops a batch.

6. **R01 + R02: the rate law has never run off its corner.**
   - On every measured cell r ≡ 0: Bulk, with χ ≡ 0 on the tunnel.
   - At the default hint (Auto) the anchor term has never been measured. No engine gauge says which
     `max()` term or clamp wins.
   - Register the off-Bulk which-term-wins row (§44 item 5, §45) before any further rate-law work.
   - R03, R04, R06, R07 and the taper grant (S10) cannot be verified until this runs.

7. **C06: the tail sweep.** It is pinned at 100 ms (30/30 c8 rows). Derive it from the self-heal
   lateness after item 4, since its input is the pooled clock.

8. **R07, R03, R04: owner calls already on file.**
   - The W* budget: 1 RTT at every δ, against the paper's b(δ).
   - The 200 clip (paper-recon Q1, Q2).
   - The P_fec truncation (§3.10 item 2): the paper's continuous Φ against the engine pin.
   - r_sat's constants.
   - All of them are bounded by tests. They wait on item 6 to matter.

9. **The estimators' approximations: E07, E08, E09.**
   - The BOCD quantile approximation is bounded. Its clean-link floor of 0.0354 is unexplained.
   - The GE batch lumping is unbounded: paper-recon §7 specified a test for it, and that test was
     never landed.
   - Replace the two RTTVAR stand-ins with one measured RTTVAR per leg. The engine already computes
     four, and only gauges read them.

**Then the ρ < 1 and Realtime set (P2, ranks 27–36).**
- The ρ term of the store gate (F02). §6.1 derives it.
- D and the shed budget, which read the dwell-inclusive EWMA (S01, S04).
- The receiver hold, which should be b(δ)·SRTT (S05).
- The two live hint equalities (S08, S09).
- The paper text for placement (K05) and `bbr_rs` (K10).

**Then the sender's hand-off (ranks 37–40, added 2026-12-01).** `bbr_rs` (K10), quinn's unmanaged
datagram queue (K11), the engine in-flight count (E15) and the gate's quantized τ̂_o (K12, branch only)
ship with the hand-off gate (plan 69).

**Then the P3 tail (ranks 41–66).**
- Paper-only fixes: the taper grant law (S10), C08, C10.
- The model, from the wasm audit's F1–F4: the cartoon shed (M04), T_cut (C13) and the dead classic
  machine (M03). The 512 pool waits until F01 settles (M01).
- Copa's legacy controller and its readers (K01–K04, E02), deleted or reduced as §44 item 4 asks.
- Gauges and derivations for the remaining constants.
- The opt-in seats (F05, R09) wait for their disposition.

Ranks 67–77 are the ρ = 1 step sites (G01–G12). Ranks 78–87 owe no fix: E05, F06, R08 and the six δ maps. E06 sits here by rank only: since 2026-12-01 it is DISHONEST-INPUT on c8's no-copy arm and has a fix class (rank not yet revised).

**Dependency graph (only edges that gate a fix).**

```text
   E04 ─┐
   E03 ─┼─ ship together ─ F01 ─→ M01, F02, F04
   E13 ─→ F07 ═ F01 (the replacement law's allowance; ship together)
        └─(soft) K09/K10 §48b may supply the RTprop candidate
   C02 ═ C03 (ship together) ; C09 gauge informs C03's liveness
   E01 ─→ E11 ─→ C05, C01, C04, C06 ;  E01 ─→ E10 ═ C07 (ship together)
   E01 ─→ S01 ─→ S02, S04 ;  E01 ─→ E09 ─→ R05   (S06 is dead code since ADR-0079, OK)
   R01 measurement ─→ R02, R03, R04, R06, R07, S10, C11
   R03 ─→ S04, M04   (C13's site is gone, c42331e9)
```

`ships_with` overrides the order that `depends_on` alone suggests. F01 depends on E03 and E04, but
all three go in one change.

## 5. Findings this ledger adds

These are new, or newly traced, beyond the cited audits. Each was checked against the code lines
listed in the header.

1. **The N = 1 recovery law is the legacy age gate (C04).**
   - `serve_gaps` takes the per-path branch only when `mp_n_paths > 1`
     (`net/sender_phases.rs:898`). It takes the single-path time threshold only under
     `RWM_RECOV_SP`, which is off.
   - So `legacy_age_ripe` (`srtt/2`) is the shipped recovery decision at every single-path cell.
   - Paper §11.2 says it runs only with per-path detection off. That is wrong.
   - Status §3.4's "inert at c1" may still hold in effect: a FIFO path reports a gap about one RTT
     after the send, so age > srtt/2. No gauge reading backs it.
   - It is also a path-count law step at N = 1 → 2, the shape ADR-0072 removed from the store.
2. **The receiver refresh's 50 ms is the `LossEstimator` constructor seed (E10).**
   - The seed (`estimator.rs:281`) is read through the receiving endpoint's own idle sender
     (`publish_tx_view`).
   - PathReport RTTs are deliberately not recorded under `RWM_MSTAR_ANCHOR`
     (`control_msg.rs:429-436`).
   - This closes §3.10 item 6's "source not yet traced".
   - The obvious fix (publish the data sender's srtt) changes nothing at c8 until E01 is honest.
3. **A default-path recovery law with no paper entry (C09).** This is `NackCongestionState` and the
   10-per-report cap.
4. **The store law's two inputs fail for one reason (E03, E04).** Both are measured on the clock or
   rate that the store's own queue sets:
   - the RTprop is a minimum of a dwell-inclusive echo;
   - the rate is a delivered rate on a store-bound sender (§23).

   The over-read is circular, not noise. Past audits list both defects; they had not been joined as
   one dependency, nor put beside W1's finding that the honest-input law collapses.
5. **Stale texts.**
   - The `pooled_store_cap` doc comment says the pool funds "BDP + one recovery round of runway".
     The expression funds q·RTprop, which is 5–10 % of RTprop. The paper's §6.1 text is right.
   - Paper §11.2's knee row says the knee is "inert at c7/c8 under the δ-cap". It is pinned
     0.74–0.98 at c8.
   - Paper A.4's placement E_i line is the pre-ADR-0073 echo price. §5.7 is current.
   - Paper A.2 prints the superseded raw taper density. The shipped grant law (S10) is only in a
     code comment.
   - The `wire_rtt` field doc says "written only while the arm is on". The arm was promoted and
     deleted (ADR-0073), and the mirror is written unconditionally.
6. **Clamp gauges missing on default-path laws.**
   - There is none for r_sat / `max_overhead`, the W* terms, the 200 clip, `r*_mass`'s ceiling of
     2.0, the Δ cap of 64, the taper cache, the taper grant's caps, or C09.
   - Copa's anchor floor and coupling cap have none either. `clamp_cwnd_with_anchor` raises cwnd to
     the anchor floor (0.85·bdp). The lookup reports that it runs after the wire-mode coupling cap,
     so the floor can exceed the cap; that order was not re-read.

## 6. Full rows

Each row gives the ten audit columns in order. Line numbers are on `cbe2be3f` unless the row names
a branch.

<!-- BEGIN:rows -->

### Area: estimator

#### E01

**app-echo RTT EWMA (est.rtt())** (default, every cell)

- *1. location:* control/estimator.rs:465 record_rtt, :523 rtt(); fed net/control_msg.rs:298 (Ack), :572 (WindowAck); seed 50 ms estimator.rs:281
- *2. formula (code):* 

  ```text
  ewma <- 0.125*(now - echo_send_ts) + 0.875*ewma ; first sample replaces the 50 ms seed
  ```

- *3. paper:* §2.6 / §3.2 call it SRTT; §11.3 row 'span deadline' notes it is used where the model says RTprop
- *4. derivation:* cited (RFC 6298 gain 1/8). The sample is stamped at the placement lock, before the owner channel and quinn's send buffer (net/lat.rs header), so it is RTprop + network queue + sender dwell
- *5. measured in regime?:* measured as a gauge (`rtt=` on [DIAG]); p0-dwell-diag §1: rtt0 - wrtt0 = quinn send-buffer dwell within 6 ms on 24/30 c8 rows (64 ms BASE, 222 ms CAND)
- *6. clamp bind:* none
- *7. inputs honest?:* honest as an app-echo round trip; DISHONEST wherever a law reads it as a path RTT or RTprop (S01, S02, E12, R07). For the recovery clocks (E11, C01, C04, C05, C06) it is the right measurand, sharing the age origin (the placement stamp), but inflated by the store defect (status §55 Erratum 1)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: c8: app-echo excess over the wire RTT equals quinn's p0 send-buffer dwell (64-282 ms on a 10 ms leg), p0-dwell-diag §1. Ledger wave 2026-12-01 (clocks review): inputs line split by consumer as status §55 Erratum 1 ruled (the recovery clocks keep the echo clock, per leg); S06 dropped from the consumer list (dead on main)
- *10. fix class, priority:* input; **P1**, rank 10
- *flags:* measured yes, gauge yes

#### E02

**Copa srtt / PathState::srtt()** (default, every cell)

- *1. location:* scheduler/copa.rs:942-949 (7/8 EWMA of cc_rtt); scheduler/path.rs:690 srtt() = copa.srtt else est.rtt(); Copa DEFAULT_SRTT 50 ms copa.rs:248
- *2. formula (code):* 

  ```text
  srtt <- 7/8*srtt + 1/8*cc_rtt ; cc_rtt = app-echo (the RWM_COPA_WIRE wire-RTT source was removed in untangle D2)
  ```

- *3. paper:* §8.2; §44 item 3 says it equals est.rtt() bit for bit while RWM_COPA_WIRE is off, but raptorpath/docs/derivations/w3-per-leg-state.md §1.2 (rows R1, R2) lists four differences: Duration vs f64 rounding, a reset on path revival (copa.reset(), scheduler/mod.rs:403; the estimator keeps its value), the seed, and RWM_COPA_WIRE
- *4. derivation:* cited (RFC 6298). A duplicate of E01 on the default path
- *5. measured in regime?:* as E01
- *6. clamp bind:* none
- *7. inputs honest?:* same samples as E01, so the same dwell (the wire-RTT source, which smoothed quinn's already-smoothed srtt, was removed in untangle D2)
- *8. NO-MODE-SWITCH:* none (the RWM_COPA_WIRE sample-source gate was removed in untangle D2)
- *9. verdict:* **DISHONEST-INPUT**: duplicate of E01 off-wire (§44 item 3); C01 takes max(srtt, ewma) of two copies of one stream. Ledger wave 2026-12-01 (clocks review, inputs review): not bit for bit E01 (w3-per-leg-state.md §1.2); the revival reset is live on the default path, but no path revival occurs in the 60 stored Stage A rows, so that branch has no execution witness
- *10. fix class, priority:* delete (keep one clock, §44 item 3); **P3**, rank 51; depends on E01
- *flags:* measured yes, gauge yes

#### E03

**Copa min_rtt (RTprop)** (default, every cell)

- *1. location:* scheduler/copa.rs:1000-1008 (monotone min-deque), window 10 s copa.rs:641, expiry :1490; accessor scheduler/path.rs:1070
- *2. formula (code):* 

  ```text
  min_rtt = min{ cc_rtt(t) : t > now - 10 s } ; cc_rtt = app-echo (the RWM_COPA_WIRE source was removed in untangle D2)
  ```

- *3. paper:* §6.1 symbol table: 'windowed-min RTT, measured anchor'; §8.3; A.7 BtlBw anchor
- *4. derivation:* cited (BBR's 10 s RTprop filter), but applied to the app-echo clock, which carries the sender's own standing queue
- *5. measured in regime?:* measured at c8 (§3.10 item 9, p0-dwell-diag §2.1): 95-129 ms on main, 163-319 ms under lever B, on a 10 ms leg, from t = 10.3 s (start-up sample leaves the window) on 30/30 rows; §44 erratum: c2 250 ms min sits 1.7-2.5 ms above the 10 s min under jitter
- *6. clamp bind:* window 10 s
- *7. inputs honest?:* DISHONEST: a min of a dwell-inclusive clock never reads propagation once the sender's queue persists > 10 s; 7-33x propagation at c8
- *8. NO-MODE-SWITCH:* none (the sample-source gate was removed in untangle D2)
- *9. verdict:* **DISHONEST-INPUT**: reads 95-319 ms on a 10 ms path at c8, 30/30 rows (§3.10 item 9; p0-dwell-diag §2.1, §4). 2026-12-03 (store-inputs-bbrrs.md §6.2, §7.1; registered eca7372f; 236 bbr_rs path-rows on binary cae42aff: 69a g1, 69b k/a/rt/l/p, 69c1 g3, 69c2 c, 70a): bbr_rs m-hat, the last E03 candidate, is NOT ADOPTED. It never reads below 2(D-J)+s (0 ticks, unlike K16) and on the hoff=0 rows where Copa min_rtt reads 7.3-18.8x (2D+s) on c8/c2 leg 0 it reads 0.975-0.989x on leg 0 on the same ticks (0.95-1.00x over all strata; it cannot see the sender store at Bulk: send stamps are taken after it). It fails the registered bound 2D+s+1 ms on > 5 % of LATE ticks in 13 of 14 c2/c8 strata by the registered key (13 of 15 split; by <= 2.5 ms on c2-type legs, <= 3.8 ms on c8 leg 1, at ProbeRtt re-seeds), but that bound was MIS-SPECIFIED as a queue test (a registration error: netem with rate is FIFO, so a loaded minimum reaches 2D; the failures do not track the store, and the cap-10 0.14 Mbit/s rows fail it too). Not adopted on precision and need: on c2-type legs a row's p05-p95 spans 0.76-0.84 to 1.10x its median, 38-48 % of LATE ticks sit > 10 % off it, row medians 7.1-11.6 ms; one re-seed on 69b l s7 r1 jumped 4.63 -> 37.61 ms for 0.5 s (no ack-delay subtraction, inferred); it rises with load (c2: 4.9 ms under a 0.14 Mbit/s source, 9.9 ms saturated); and for the law it reads low (F01: ask/knee 0.62 on 2D, 1.00 on 2(D+J)). Fed to the Little (rate-free) form it runs to the floor at c2, c8 and c1s Owner declaration 2026-12-07 (paper Section 6.1, store-inputs-bbrrs.md section 8): no honest input exists, so this input stays DISHONEST-INPUT and the store law (F01) stays open; the cap ships with the declared N*pool ceiling as a resource bound outside the law.
- *10. fix class, priority:* input: candidates are bbr_rs m-hat (tested 2026-12-03, store-inputs-bbrrs.md: not adopted, see evidence) and, struck 2026-12-03, quinn's wire rtt.min() (K16: below propagation on 23 of 24 c1d path-rows, quinn-rttmin.md; §24 option 1, the min-filtered app-echo loop time, INFLATES); the §44 erratum's b0 offset needs a source too; **P0**, rank 2; ships with F01, E04
- *flags:* measured yes, gauge yes

#### E04

**Copa max_bw / btlbw (delivery-rate max)** (default, every cell)

- *1. location:* scheduler/copa.rs:746 record_delivery (ack-interval, the only feeder via scheduler/path.rs:484 on_ack; the send-interval sampler rs_on_sent/rs_on_delivered, fed only by the Copa feed, was removed in untangle D2, tag pre-untangle); max filter copa.rs:723; gate effective_btlbw :1472 (>= 8 samples)
- *2. formula (code):* 

  ```text
  max_bw = max over the window of (delta_delivered / delta_t_ack), delta_t >= 1 ms ; window 10 s (ack-interval feeder) ; bdp_anchor = max_bw * min_rtt (copa.rs:1458)
  ```

- *3. paper:* §2.7 (fec-arq-model.md:400-416) documents it: the default ack-interval sampler over-reads x4.6-7.4 and the over-read is 'partly load-bearing'; the honest send-interval sampler (RWM_PLAIN_RS, removed §49) read 1.02x the link but cost c2 20 %; §6.1 symbol table
- *4. derivation:* the send-interval sampler is cited (BBR delivery-rate sampling) and survived only on the Copa-feed seat, removed in untangle D2; §23 showed that on a store-bound sender BOTH sampler families measure the rate the cap lets through, so neither can be the store law's input alone (paper §2.7)
- *5. measured in regime?:* measured at c8 (p0-dwell-diag §4): 110k-240k sym/s against a 9.8k/s link (11-24x); c1 x8-29 (§23 Q1 MECHANISM-CONFIRMED at c1s and c2: ack-interval samples over bunched acks); the send-interval anchor UNDER-reads x0.1-0.5 on a store-bound sender and the shipped law on it collapses to its floor (§23 Q2)
- *6. clamp bind:* window 10 s; >= 8 samples
- *7. inputs honest?:* DISHONEST and circular: the ack-interval rate measures ack bunching (§23 Q1), and any delivered-rate sampler on a store-bound sender reads the cap's own throughput (§23). The c8 11-24x is presumably the same mechanism (p0-dwell-diag §7 left it undiagnosed; not confirmed here)
- *8. NO-MODE-SWITCH:* none (the RWM_COPA_FEED sampler gate was removed in untangle D2)
- *9. verdict:* **DISHONEST-INPUT**: max_bw 11-24x the c8 link rate (p0-dwell-diag §4), x8-29 at c1 by the ack-bunching mechanism (§23 Q1); the honest send-interval sampler ran only on the Copa-feed seat (removed in untangle D2; code at tag pre-untangle) and under-reads a store-bound sender (§23 Q2). Unit (2026-12-01, per-leg design Q8, see F01): max_bw counts wire datagrams, source and repair, where the store law's sentence counts source seqs, a factor of 1.03 at Bulk and 1.22-1.32 at Auto. 2026-12-03 (store-inputs-bbrrs.md §6.3, §6.4, §7.2; registered eca7372f; bbr_rs rows on binary cae42aff): bbr_rs b-hat is NOT ADOPTED. Against C_q = (R/8)*U_pay/W (netem bytes per datagram, U_pay = W - 42; the delivered rate reads 1.001-1.002 x C_q on every saturated c2/c8 path-row, which validates the unit) it OVER-READs in 14 of 15 loaded c2/c8 strata, Bulk included: median 1.088-1.095 x C_q on c2-type legs (J/D 0.6, p95 1.14-1.15), 1.070-1.072 on c8 leg 1 (J/D 0.25, p95 1.096-1.104), and 1.069 at c1s with J = 0 (p95 1.20, 12/12 rows), so J/D alone does not explain it; against q(delta) = 0.05-0.10. Under app-limit with no non-app-limited sample it is a held maximum, not a rate: 0.013-0.022 x C_q with a 0.14 Mbit/s source (DEGENERATE-HELD 6/6, the source's rate). With a 70 Mbit/s source (d = 0.91) it stays a fresh link reading (1.10) on 4 of 6 rows and on 2 ratchets (app-limited samples admitted only when they raise b-hat): 1.05 -> 1.22 x C_q over 13 s. Circularity: VACUOUS on every c2/c8 stratum and on 70a's pool arms (the store never holds a leg below the link on these rows); c1s is not a throttle test (AL 1.00 on every row, d 0.88 at and off cap). NEEDS-MORE-ROWS(knee), which reopens b-hat only after a derived over-read correction (store-inputs-bbrrs.md §9) Owner declaration 2026-12-07 (paper Section 6.1, store-inputs-bbrrs.md section 8): no honest input exists, so this input stays DISHONEST-INPUT and the store law (F01) stays open; the cap ships with the declared N*pool ceiling as a resource bound outside the law.
- *10. fix class, priority:* open input design: no candidate has passed - send-interval sampler under-reads (§23), min-filtered loop time INFLATES and quinn's rate OVER-READs x7.6 (§24), bbr_rs reads the delivered rate, CIRCULAR at c2 (§27), receiver dispersion NOT-YET (§36, §40), derivation NONE-CLOSES (§34), netem-oracle L converges only at c2 (§43b); bbr_rs b-hat OVER-READs and its circularity is untested at the knee (2026-12-03, store-inputs-bbrrs.md; knee rows specified in its §9); **P0**, rank 1; ships with F01, E03
- *flags:* measured yes, gauge yes

#### E05

**quinn wire SRTT (wire_rtt mirror)** (default, every cell (placement base))

- *1. location:* transport/io_owner.rs:344 (published view, Connection::rtt()); scheduler/mod.rs:196 mirror_wire_rtts -> scheduler/path.rs:679, called unconditionally from net/control_msg.rs:236/419/510
- *2. formula (code):* 

  ```text
  wire_rtt_i = quinn smoothed path RTT (packet-timed; includes the network queue, excludes quinn's send buffer)
  ```

- *3. paper:* §5.7 placement base (ADR-0073); §8.4
- *4. derivation:* cited (quinn / RFC 9002 smoothed_rtt)
- *5. measured in regime?:* measured (`wrtt=`): c8 p1 181-445 ms on a 40 ms leg is netem queue (p0-dwell-diag §1)
- *6. clamp bind:* none
- *7. inputs honest?:* honest for what placement prices (wire transit); blind to quinn's send buffer, so placement cannot see p0's 1.5-3k datagram backlog (p0-dwell-diag §4)
- *8. NO-MODE-SWITCH:* none. Code nit: the path.rs:28-35 field doc says 'written only while the arm is on', the code writes unconditionally
- *9. verdict:* **OK**: the honest wire clock; the candidate replacement source for E03 and E11
- *10. fix class, priority:* none (stale field doc); **P3**, rank 78
- *flags:* measured yes, gauge yes

#### E06

**per-path loss estimate eps-hat (tx EWMA) and its feed** (default, every cell)

- *1. location:* control/estimator.rs:310 record_batch, :498 loss_rate() (alpha 0.1); credit LossCredit estimator.rs:35-57; tracker net/mod.rs:3816 PathBatchTracker, record_batch :3764
- *2. formula (code):* 

  ```text
  eps <- 0.1*(lost/sent)_batch + 0.9*eps ; fed = max(0, raw - c), c carried (late-arrival credit)
  ```

- *3. paper:* §2.6, §11.3 per-path loss feed rows (tracker and credit laws written out)
- *4. derivation:* declared EWMA gain; credit law derived in §11.3 and bounded by s10_tracker_true_loss_plus_reorder_reads_exactly_the_true_loss, loss_credit_law_anchor_points
- *5. measured in regime?:* measured against per-datagram truth: plc/truth 0.95-1.03 at c2, c3 and both c8 legs on the copy-era binaries (§3.6, §3.8); reorder credit never exercised on L1 (netem FIFO, §3.8). Not at c8 on the no-copy arm, main's engine: 1.26-2.12 on leg 0 (evidence)
- *6. clamp bind:* none
- *7. inputs honest?:* honest at c2 and on the copy-era arms; DISHONEST at c8 on the no-copy arm: datagrams quinn evicts from a full send buffer (K11) took a per-path sequence number and never reached the wire, and the peer's tracker counts them as path loss
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT(c8, no-copy arm)**: fed loss matches per-datagram truth 0.95-1.03x (§3.6, §3.8); reorder branch tested only in unit tests. Ledger wave 2026-12-01 (inputs review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (inputs review): **DISHONEST-INPUT at c8 on the no-copy arm, the arm main ships.** VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; all Auto; post hoc): fed loss (plc at row end) over the harness's per-datagram truth reads 1.26 / 1.46 / 2.12 (min / median / max) on 12/12 rows of c8-100 S2 leg 0, against 1.00 on all 30 c2 rows and 0.99-1.01 on the copy-era arms B0 and S1 at c8 (36 leg-rows); c8 S2 leg 1 reads 0.97-1.28 (one row above 1.1). On c8 S2 leg 0 the excess of fed over wire loss equals dgq0[full=] (hand-offs that met a byte-full quinn send buffer, the eviction predicate, net/diag.rs:745-767; median 6 086, range 3 676-16 347) within 2 % (excess/full 0.98-1.00). The eviction itself is quinn's and was not read. Effect: eps-hat of c8 leg 0 is inflated about 1.5x, and every c8 S2 reading of E07, E08 and R02 is against the wrong reference. Owed: a host red test (fill a path's send buffer, hand off 100 more, deliver the rest without loss, assert fed loss 0) and the witness dgq full= > 0 with dgev on the same row
- *10. fix class, priority:* input: do not evict, or do not count an evicted datagram as sent (direction from the inputs review, not derived). Prediction under the hand-off gate: full = 0 and fed/truth 0.99-1.01 on c8 leg 0; **P3**, rank 79
- *flags:* measured yes, gauge yes

#### E07

**BOCD predictive_loss_upper (eps upper quantile)** (default (rate law, W*, NACK budget))

- *1. location:* raptorpath-math/src/changepoint.rs:203 predictive_quantile; control/estimator.rs:515 (Beta fallback < 5 updates); confidences 0.95 (fec_rate.rs:491, :543) and 1 - t_tail (net/mod.rs:3235)
- *2. formula (code):* 

  ```text
  q_c = sum_l w_l * Q_l(c) / sum_l w_l, Q_l = clamp(mean_l + Phi^-1(c)*sd_l, 0, 1) (run-length-weighted AVERAGE of quantiles)
  ```

- *3. paper:* §2.6; §11.3 BOCD row: model = mixture quantile, engine = average of quantiles
- *4. derivation:* cited (Adams & MacKay 2007) for BOCD; the averaging is an approximation with no derivation of its error
- *5. measured in regime?:* plu reads ~0.0354 on clean links (status §3.7); reproduced as the formula's zero-loss fixed point at one symbol per BOCD update (bocd_floor.py), 2026-12-01
- *6. clamp bind:* [0,1]; MAX_RUN_LENGTH 200, hazard 0.01
- *7. inputs honest?:* fed by E06
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DIVERGENT, DISHONEST-INPUT, UNDERIVED**: divergence bounded by bocd_quantile_is_the_weighted_average_of_quantiles_not_the_mixture_quantile (gap 0.003-0.0045); clean-link floor 0.0354 unexplained (§3.7) **DISHONEST-INPUT** (status §51 block 51 Result, Addendum 3, 2026-11-19; `rate-overprovision` doc): plu reads below the wire truth on 54–65 % of ticks and above twice the truth on 15–25 %. The feed is one per-WindowAck counter delta into `record_batch`; why it misreads is not yet read from code.. 2026-12-01 (infra-defect-recorded-not-fixed item a): **the clean-link floor is reproduced from the formula.** At zero loss the run-length mix is h-geometric (P(r = 0) = h = 0.01 after every update), MAX_RUN_LENGTH = 200 is absorbing with stats of exactly 201 updates, and the prior is Beta(1, 1), so the 0.95 average of quantiles has a floor that depends only on the symbols per update n: 0.03543 at n = 1, 0.0193 at 2, 0.0046 at 10, 0.0005 at 100 (docs/derivations/law-ledger/bocd_floor.py, a port of changepoint.rs update / predictive_quantile, run to its fixed point). The §3.7 reading (about 0.0354, c1dual400 rows) equals the n = 1 value: the one-symbol window batches of a per-call feed (inferred; the feed of those rows is not recorded). **UNDERIVED:** hazard 0.01 is declared as 'every ~100 batches (200 s at 2 s intervals)' (changepoint.rs default_fec), but the feed updates on a loss or the 10 ms heartbeat (estimator.rs record_counts_at, EST_HEAVY_CADENCE), so the segment length and the floor are set by the feed cadence, not by the link. Verdict owed: plu's share of ticks at that floor on a current clean-link row. Ledger wave 2026-12-01 (inputs review): on c8 S2 leg 0 the feed itself is 1.26-2.12x the wire loss (E06), so any c8 no-copy reading of plu against truth is against the wrong reference; score c8 against plc, or on rows with dgq full = 0
- *10. fix class, priority:* paper or law (bounded); **P2**, rank 24; depends on E06
- *flags:* measured partial, gauge yes

#### E08

**Gilbert-Elliott estimator (sigma2_burst, mean burst, mass stats)** (default (rate law, W*, r_sat))

- *1. location:* raptorpath-math/src/gilbert_elliott.rs (decay 0.999, valid >= 30 transitions); fed by control/estimator.rs:310 record_batch (lost Bad then received Good)
- *2. formula (code):* 

  ```text
  p_gb, p_bg from decayed transition counts ; sigma2 = max(1, 1 + 2(1-p_gb-p_bg)/(p_gb+p_bg)) ; B = 1/p_bg
  ```

- *3. paper:* §2.3-2.4, A.1; §11.3 GE estimator row: model per-symbol sequence, engine per-batch counts with losses first
- *4. derivation:* cited (Gilbert-Elliott); the batch lumping is an undeclared approximation
- *5. measured in regime?:* GE adequacy against real traces checked offline (§2.5); burst length on L1 is GSO-inflated by the datagrams-per-skb factor (§3.8)
- *6. clamp bind:* sigma2 >= 1
- *7. inputs honest?:* lumped batch order biases burst length upward when a batch mixes losses and receives; window batches carry one symbol (§11.3), so the bias is small on the window path
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DIVERGENT**: per-batch lumping is unbounded: owed (not in the tree): ge_batch_feed_orders_losses_before_receives, roadmap model-ledger-corrections (specified in paper-recon §7, not landed by bound-tests). 2026-12-01 (model-defect-ge-after-outage), engine read plus a port (docs/derivations/law-ledger/ge_lump.py, not the engine run): after an outage the first ack's counter delta carries every symbol charged to the path meanwhile (PathBatchTracker::record_batch charges gap x received with no cap, net/mod.rs:3780-3788; fed at net/control_msg.rs:339, :637), and record_batch feeds it as `lost` Bad symbols then `received` (>= 1) Good symbols in one call (control/estimator.rs:323-330). The port, a 3 % stream then a lump of L losses: in the middle of the lump the mean burst reads 1.1e8 at L = 15 000 (the model's figure, which suggests the model reads mid-feed; its feed was not read), but after the call it reads 1 000 = 1/(1 - 0.999) at L = 15 000 and 400 at L = 3 000. sigma2 reads 1 982-1 999 at L = 15 000 with >= 2 receives in the call (1 with one receive: p_gb = 0 is the no-data sentinel, raptorpath-math lib.rs:82-91), 60-180 at L = 3 000, 33-59 at L = 1 000. So the engine reaches the sigma2 blow-up for a long enough lump, and its mean burst stays bounded near 1e3: a model-engine divergence that owes a bounding test (CLAUDE.md). Not measured: how many symbols the engine charges to a dead path during an outage. Fix direction: a raptorpath-math bounding test of the post-lump state, then a law question (an outage is not a burst of the GE channel), with a GOLDEN re-capture if the shared estimator changes. Ledger wave 2026-12-01 (inputs review): on c8 S2 leg 0 the evictions counted as loss by E06 fall in runs and enter the same transition counts as channel loss, so sigma2 there mixes the channel with the sender's drops; c8 sigma2 readings on no-copy rows are not readings of the channel
- *10. fix class, priority:* test (bound) then paper; **P2**, rank 25; depends on E06
- *flags:* measured partial, gauge no

#### E09

**RTTVAR stand-ins (0.1*SRTT for P_lost, 0.125*SRTT for chi)** (none in the engine: the chi arm that read it was removed (flags gone; tag archive/RWM_COMPLETION_EXPOSURE); the P_lost stand-in was removed with S06)

- *1. location:* removed with the chi feed (flags gone; was net/sender_phases.rs, 0.125*srtt); the 0.1*srtt P_lost stand-in was removed with S06 (a2262a4e; it was at net/channel_set.rs line 69); measured variants unused by any law: copa.rs:970 rtt_var_sq, :979 rtt_mdev, path.rs:798 qsp_us, :943 tlag_us
- *2. formula (code):* 

  ```text
  rttvar_chi = 0.125*est.rtt() (the P_lost stand-in 0.1*est.rtt() is gone)
  ```

- *3. paper:* §11.3 P_lost row (0.1); paper-recon N2 (two stand-ins, undocumented in §11.3)
- *4. derivation:* none: 0.125 is quoted from RFC 6298's steady-state relation in a code comment (sender_phases.rs:1301), not measured on the path; the second constant (0.1) left with S06
- *5. measured in regime?:* not measured; the measured dispersions exist only as [DIAG] gauges
- *6. clamp bind:* P_lost floors rttvar at 1 ms
- *7. inputs honest?:* a fixed fraction of a dwell-inclusive clock, not a variance
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, DIVERGENT**: no test bounds it (the two stand-in tests were deleted with a2262a4e); no provenance for either constant. Ledger wave 2026-12-01 (inputs review): **half the row is gone.** The P_lost stand-in and both named tests were removed with S06 (a2262a4e; neither test name is found on main), so the 0.125 left on the chi arm has no bounding test; reach, loc and formula updated
- *10. fix class, priority:* input (one measured RTTVAR per leg); **P2**, rank 26; depends on E01
- *flags:* measured no, gauge n/a

#### E10

**receiver's srtt for the refresh clock (published TX view)** (default, every unidirectional reliable transfer (all L1 cells))

- *1. location:* net/receiver.rs:729-736 (max over live_tx_views(..).srtt), :2260 live_tx_views; published by scheduler/mod.rs:474 publish_tx_view = PathState::srtt() of the receiving endpoint's OWN sender
- *2. formula (code):* 

  ```text
  srtt_recv = max_i TxPublished_i.srtt = local sender's p.srtt(), else est.rtt(), else the 50 ms seed
  ```

- *3. paper:* §7.1 refresh row reads 'SRTT' with no source
- *4. derivation:* none: the receiver borrows its own sender's clock, which measures nothing when that sender sends no data
- *5. measured in regime?:* [QCLK] site=receiver: srtt = exactly 50 000 us with sigma n = 0 on 12/12 c8 rows (§3.10 item 6); source now traced (below). The seed holds at c8 Bulk and Auto only: at c2 the value is one latched sample per row, 7.5-14 ms (the reverse leg's own srtt), and at c8 Realtime 35.7-46.1 ms, also latched (liveness-audit.md row E10, §51 block 51 seats)
- *6. clamp bind:* none
- *7. inputs honest?:* DEGENERATE: on a one-way transfer the receiving endpoint's sender gets no echoes (PathReport avg_rtt is not recorded, control_msg.rs on_path_report), so the value is the constructor seed estimator.rs:281
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DEGENERATE(all one-way cells)**: 50 000 us, n = 0, 12/12 c8 rows (§3.10 item 6); traced here to the 50 ms LossEstimator seed read through the receiver's own idle sender. Ledger wave 2026-12-01 (inputs review): DEGENERATE still holds on every one-way cell (one frozen value per row), but the value is the 50 ms seed only at c8 B/A; at c2 it is a latched 7.5-14 ms sample (liveness-audit.md)
- *10. fix class, priority:* input (publish the data sender's measured RTT to the receiver, or measure at the receiver); only useful once that RTT is honest (E01); **P1**, rank 12; depends on E01; ships with C07
- *flags:* measured yes, gauge yes

#### E11

**pooled recovery srtt (max over live paths of est.rtt())** (default, multipath cells mostly)

- *1. location:* net/recovery_laws.rs:311 pooled_recovery_srtt_iter (fallback 10 ms), :251; used net/mod.rs:2719, net/sender_phases.rs:708-716
- *2. formula (code):* 

  ```text
  srtt_pool = max_{i in live} est_i.rtt()  (10 ms if no path)
  ```

- *3. paper:* A.6 / §7.1 write 'SRTT'; §11.2 legacy age row notes 'a max over live paths' and the dwell
- *4. derivation:* none for the max: a per-sequence clock is set by the slowest leg's dwell-inclusive RTT
- *5. measured in regime?:* [QCLK] srtt_us_mean 257-375 ms (20-gap rows), 375-542 ms (lever B) at c8 on 10/40 ms legs (p0-dwell-diag §4)
- *6. clamp bind:* none
- *7. inputs honest?:* DISHONEST: max of E01 across legs, so a hole on the 10 ms leg is clocked by the 40 ms leg's queue plus p0's own send-buffer dwell
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: 257-542 ms at c8 where the legs' propagation RTTs are 10/40 ms (p0-dwell-diag §4). Ledger wave 2026-12-01 (clocks review): fix_class follows status §55 Erratum 1: the recovery clocks keep the app-echo loop, per leg; a wire clock would sit at its floor at c1d (loop 19-23 ms on a 2-3 ms wire RTT)
- *10. fix class, priority:* input: each seq's clock reads its own leg's echo clock, not the pooled max (status §55 Erratum 1 withdrew the wire clock; perleg-clock-paper.md); **P1**, rank 11; depends on E01
- *flags:* measured yes, gauge yes

#### E12

**SendRateAnchor (the rate A* multiplies)** (default (unified span))

- *1. location:* control/anchor.rs:185-335; bucket clamp(srtt/2, 5, 250 ms) :197; window clamp(8*srtt, 0.5, 10 s) :201; read net/emit_source.rs:563
- *2. formula (code):* 

  ```text
  rate = windowed max of (count/dt) over send buckets
  ```

- *3. paper:* §5.3 (A* = ceil(rate*D))
- *4. derivation:* window and bucket constants declared, not derived
- *5. measured in regime?:* not measured on its own; the anchor gauge [SPAN] ar= reads a 0.5 s window (rate(now, 50 ms), emit_source.rs:686-689) where the law reads clamp(8*srtt, 0.5, 10 s)
- *6. clamp bind:* the two clamps above; no bind gauge
- *7. inputs honest?:* srtt argument is est.rtt() (E01)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: four window/bucket constants with no provenance; feeds only A* (S02), which acts only through repairs (r ~ 0 on the measured cells). Ledger wave 2026-12-01 (inputs review): 'acts only through repairs (r ~ 0)' is stale: off Bulk r is live, [SPAN] rr p50 0.230-0.280 by arm on VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; Auto; S1 and S2 arms, 48 rows, ticks at t >= 2 s; post hoc)
- *10. fix class, priority:* paper; **P3**, rank 63; depends on E01
- *flags:* measured no, gauge partial

#### E13

**lifetime echo minimum l-hat (WinSampler::life_min; gauge branch github/slaw-gauge, not on main)** (candidate (gauge branch); read by the store-law candidate allowance F07 and by the s60 replay)

- *1. location:* github/slaw-gauge d416d59b: net/slaw.rs:100 observe (life_min = min over every echo sample), :129 life_min(); printed as l= on [SLAW] / [WSTAT]
- *2. formula (code):* 

  ```text
  l_i = min{ echo rtt sample of leg i : since the sampler's first sample }
  ```

- *3. paper:* store-law.md §3.1 symbol table ('lifetime minimum of the echo series; measured; never expires'), R6.3 (q(delta)*l-hat, the one delta seat); store-law-r67.md §5 (C keeps it only in q*l-hat)
- *4. derivation:* sentence: the queue-free loop. The estimator is a single-sample extreme with an unbounded, history-dependent sample count; no derivation ties it to the sentence
- *5. measured in regime?:* s60 (store-law-r68.md §2.2, r68allow.out §5): at the floor pools l is set in boot on 2/36 rows, is still falling after 15 s (0.37-1.11 ms) and sits 3.1 ms below the floor F_c at c2 (5.58 vs 8.68); at c2 W256/2048 and c8 leg 0 W384-1280 it is set in window 1 on 28/30 rows (the first <= 2 100 samples). P3: +5.17 ms at c2, +4.90 at c8 leg 0 (RISES), +2.06 at c8 leg 1 (FLAT against its 3.31 allowance)
- *6. clamp bind:* none
- *7. inputs honest?:* DISHONEST: measures a jitter-tail depth reached after a history-dependent number of low-load samples, or the first window's minimum; neither is the queue-free loop of the path at the operating point
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: s60 P3 RISES at c2 (+5.17 +- 0.88 ms) and c8 leg 0 (+4.90 +- 0.53): two regimes (sample-count drift below the knee, start history above it), not a path property; the swap to q*F-hat moves D by +0.31 ms only (store-law-r68.md §2.5)
- *10. fix class, priority:* delete from the law: q(delta)*F-hat in place of q(delta)*l-hat (store-law-r68.md §2.4; F-hat = R6.7's candidate floor). Keep l as a gauge; **P0**, rank 4; ships with F07, F01
- *flags:* measured yes, gauge yes

#### E14

**boot brake b-hat0+ (WinSampler::close; gauge branch github/slaw-gauge, not on main)** (candidate (gauge branch); read by R6.2's F_cnt = min(m, l + b0p) + b0p and the counterfactual R; printed as b0p= / b0k= on [SLAW])

- *1. location:* github/slaw-gauge d416d59b: net/slaw.rs WinSampler::close :150-165 (brake_k = tmin_k - m_k pushed for k <= K_GAUGE = 8; b0p = max once k >= 8); K_GAUGE :29
- *2. formula (code):* 

  ```text
  b0p_i = max{ tmin_i,k - m_i,k : k = 1..8 }   (m = Copa min_rtt at the close of window k)
  ```

- *3. paper:* store-law.md R6.2 input table ('the sampler's first K windows'); K = 8 declared without provenance (§13.1, R6.7)
- *4. derivation:* sentence: the zero-load gap between the window minimum the law steers and the long-run minimum it anchors on. That gap is a function of the window's sample count, b(n), and falls as windows fill; the estimator reads it at the boot count, as one extreme of 8 start-transient windows, never at the operating count (sampler-design.md §1.1, §2)
- *5. measured in regime?:* count-rule.md §2, sampler-design.md §1.1 (floor rows; min-max over rows): b0p 4.03-5.40 (c3 J = 0), 3.26-12.62 (61c), 6.35-103.40 (61a), 2.04-4.10 (c2), against a steady native-count brake of 3.2-3.6 / 7.5-8.6 / 5.6-8.4 / 2.2-2.7 and a knee-count brake of 0.1-0.3 / 2.7-4.7 / 1.0-4.3 / 0.5-1.1 ms. 61a G12 s42 r5's 103.4 ms brake (k = 2) is the B1 outlier (LATE median err -101.25). On static pools above the queue-free sizes b0p latches the pool's start queue (R6.7 §1.2)
- *6. clamp bind:* none on a value; the k <= K window set has no bind gauge (the K raw brakes are printed, b0k=)
- *7. inputs honest?:* DISHONEST: a maximum over start-transient differences against an m-hat seconds old, at the boot count; neither the operating count nor zero load
- *8. NO-MODE-SWITCH:* none by section 1's definition (no hint, rho or delta/rho threshold). Note: a predicate on the window index (k <= K_GAUGE) fixes the set, which R6.7's mode screen flags for the law
- *9. verdict:* **UNDERIVED, DISHONEST-INPUT**: count-rule.md §2: F_cnt = min(m, l + b0p) + b0p spreads 37.2-46.2 (61c) and 42.9-138.5 ms (61a) through b0p while the native minimum differs by 0.4 ms; sampler-design.md §1.1 (b0p against the brake at the native and the knee count) and §1.5 (K1 fails on static pools, K2 shows any at-load brake is circular). Ledger wave 2026-12-01 (clocks review): m in b0p is Copa min_rtt at the window close (slaw-gauge d416d59b scheduler/path.rs:638-641 slaw_close), so the row depends on E03
- *10. fix class, priority:* delete from the law (sampler-design.md §2.1, owner question O1): a count-free location makes the brake 0 by construction; under a minimum law, the count-matched zero-load ladder M0(n) replaces it; **P0**, rank 5; depends on E03; ships with F07, F01, E13
- *flags:* measured yes, gauge yes

#### E15

**engine per-path in-flight count (PathState::in_flight)** (default, every cell: read by the send gate, the repair clamp's spare (K04) and placement's load term (K05))

- *1. location:* charge scheduler/path.rs:1114 charge_in_flight, at staging net/emit_source.rs:455, :524, :825; release net/control_msg.rs:355 (Ack arm, expected - received), :649 (WindowAck arm, d_expected - d_received), :258/:272/:557/:561 (received); backstop scheduler/path.rs:1169 expire_in_flight (max(4*SRTT, 250 ms)); readers scheduler/path.rs:441-444, :456-458, :467
- *2. formula (code):* 

  ```text
  I_i += 1 per datagram staged ; I_i -= received + (expected - received) per ack ; I_i -= entries older than max(4*SRTT, 250 ms)
  ```

- *3. paper:* §5.7 (E_i's I_i/W_i), §8.4; the sentence: datagrams of path i sent and not yet acknowledged or declared lost
- *4. derivation:* none; the release arms are the code's own 'contaminated' expected - received term (path.rs doc on expire_in_flight)
- *5. measured in regime?:* measured (sender-queue-law.md (branch sender-queue-law 69c0cee5) §1.3, the §48b ledgers handoff/q3_out.txt, q3b_out.txt; 96 Bulk rows, quinn BBR and bbr_rs): median engine in-flight Σ 33 / 37 at c2 against about 1 900-2 030 seqs on the wire and in quinn's queue (I1: 227 + 1 803, 1 100 + 808). c1s 1 300-1 523, c1d 1 621-1 698 and c8 188-609 are printed beside Copa's cwnd; the outstanding count is reconstructed only at c2
- *6. clamp bind:* none on the count; its readers clamp against Copa's cwnd (10 000 per path)
- *7. inputs honest?:* DISHONEST: charged at staging, ahead of quinn's queue; released by arms that do not track the charge; the cause of the under-read is not identified
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: 2026-12-01 (model-defect-inflight-count): 33-37 at c2 against about 2 000 outstanding, a factor of about 60 (sender-queue-law.md (branch sender-queue-law 69c0cee5) §1.3, §9 item 2); the send gate, the repair clamp's spare and placement's I/W all read it. Shown at c2 only; not generalised to c1s, c1d or c8. Ledger wave 2026-12-01 (clocks review, inputs review): the expiry backstop max(4*SRTT, 250 ms) reads p.srtt() (scheduler/path.rs:1174, E02), so the row depends on E02
- *10. fix class, priority:* input: identify the release defect (code read), or replace the count by B_i under the hand-off gate (sender-queue-law.md §2.6-2.7); **P2**, rank 39; depends on E02
- *flags:* measured partial, gauge partial


### Area: dial

#### D01

**delta(hint) named points / delta_price** (default)

- *1. location:* net/store_cap.rs:316 delta_price; scheduler/copa.rs:47 hint_delta_price; control/fec_rate.rs:70 tail_loss_scale
- *2. formula (code):* 

  ```text
  delta = RWM_DELTA if set else 0.5/zeta(hint), zeta in {0.01, 1, 100} -> {50, 0.5, 0.005}
  ```

- *3. paper:* A.3 line 1, §4.1
- *4. derivation:* declared dial: named points
- *5. measured in regime?:* only the Bulk point is measured on L1 (perf_rwm_c.sh HINT default bulk)
- *6. clamp bind:* none
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* the one sanctioned hint read; everything downstream reads delta
- *9. verdict:* **OK**: delta_budget_b_is_the_dial_not_a_mode pins 50/0.5/0.005 bit-exactly
- *10. fix class, priority:* none; **P3**, rank 82
- *flags:* measured partial, gauge yes

#### D02

**b(delta) span horizon** (default)

- *1. location:* raptorpath-math/src/lib.rs:183 span_horizon_b; net/store_cap.rs:299 delta_budget_b
- *2. formula (code):* 

  ```text
  b = clamp(2^(-0.5*log10(delta/0.5)), 0.5, 2)
  ```

- *3. paper:* A.4 line 1, §5.4; same shape
- *4. derivation:* declared dial map (§5.4)
- *5. measured in regime?:* b = 2 (Bulk) only, on L1
- *6. clamp bind:* [0.5, 2] = the dial's own range; binds outside the presets only
- *7. inputs honest?:* D01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: published_span_horizon_b_equals_the_engine_over_the_whole_delta_dial (formula_agreement.rs:556)
- *10. fix class, priority:* none; **P3**, rank 83
- *flags:* measured partial, gauge yes

#### D03

**q(delta) CoDel setpoint** (default)

- *1. location:* net/store_cap.rs:130 codel_setpoint_q, constants :141/:146
- *2. formula (code):* 

  ```text
  q = 0.05 + 0.05*(clamp(b,0.5,2) - 0.5)/1.5 = (b+1)/30
  ```

- *3. paper:* A.5, §6.1 symbol table; same shape (affine in b, increasing in b, units: a ratio of RTprop)
- *4. derivation:* cited endpoints (RFC 8289 §3.2), declared affine map between them
- *5. measured in regime?:* [DCAP] q = 0.1 at Bulk; the law it scales (F01) is pinned at c8 and c1s, so q's effect is unmeasured; §44 erratum: knees need ~1.2 where q stops at 0.10
- *6. clamp bind:* b clamp = the dial's range
- *7. inputs honest?:* D02
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: formula provenanced and pinned (published_codel_setpoint_equals_the_engine_map_and_spans_the_derived_band); unverified because F01 is pinned
- *10. fix class, priority:* none (see F01); **P3**, rank 84
- *flags:* measured no, gauge yes

#### D04

**beta(delta) bulkness** (default (rate mix))

- *1. location:* raptorpath-math/src/lib.rs:196 bulkness_of_delta; resolved once control/fec_rate.rs:340
- *2. formula (code):* 

  ```text
  beta = clamp((log10 0.5 - log10 delta)/2, 0, 1)
  ```

- *3. paper:* A.3; same shape
- *4. derivation:* declared dial map
- *5. measured in regime?:* beta = 1 (Bulk) only, on L1
- *6. clamp bind:* [0,1]; flat (beta = 0) across the whole Realtime half (§44 item 1)
- *7. inputs honest?:* D01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: the_bulkness_weight_is_exact_at_the_presets_and_the_ablation_zeroes_it; flat over [Auto, Realtime] by construction
- *10. fix class, priority:* none; **P3**, rank 85
- *flags:* measured partial, gauge no

#### D05

**w_bw(delta) placement loss weight** (default (placement))

- *1. location:* scheduler/mod.rs:59 SchedulingWeights::from_delta
- *2. formula (code):* 

  ```text
  w_bw = clamp(0.5 - 0.25*log10(delta/0.5), 0, 1)
  ```

- *3. paper:* A.4; same shape
- *4. derivation:* declared dial map
- *5. measured in regime?:* w_bw = 1 (Bulk) only; Track A placement battery INERT-AS-DERIVED on latency
- *6. clamp bind:* [0,1]
- *7. inputs honest?:* D01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: scheduling_weights_are_the_dial_not_a_mode pins {0, 0.5, 1} Delivery price (C14, ADR-0098): reads no lambda; at a finite lambda a residual loss costs 1 + lambda, which w_bw*r_i does not price; identical at lambda = inf, every named point.
- *10. fix class, priority:* none; **P3**, rank 86
- *flags:* measured partial, gauge no

#### D06

**t_tail(delta) tail target** (default (rate law, W*))

- *1. location:* control/fec_rate.rs:335-337; base config.rs:337 (1e-5)
- *2. formula (code):* 

  ```text
  t_tail = clamp(1e-5 * zeta(delta), 1e-9, 0.1) -> 1e-7 / 1e-5 / 1e-3
  ```

- *3. paper:* A.3 line 2, §4.1; same shape
- *4. derivation:* declared dial (base 1e-5 declared)
- *5. measured in regime?:* Bulk point only; at Bulk with chi = 0 the anchor term is weighted 0 (R01), so t_tail is never exercised on L1
- *6. clamp bind:* [1e-9, 0.1]
- *7. inputs honest?:* D01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: continuous and pinned; never exercised on a measured cell Delivery price (C14, ADR-0098): prices a miss as lateness; at a finite lambda the machine charges a given-up hole 1 + lambda (c_miss = min(delta*(m_arq - 1), 1 + lambda), paper §3.9), so t_tail buys repair against a lateness that no longer happens: one-sided (more repair, never less); identical at lambda = inf, every named point.
- *10. fix class, priority:* none; **P3**, rank 87
- *flags:* measured no, gauge no


### Area: flow control

#### F01

**pooled store cap** (default, every reliable cell)

- *1. location:* net/store_cap.rs:76 pooled_store_cap, :182 unclamped, :167 multiplier; seat net/sender_phases.rs:60 refresh_store_cap, call :191 (5 ms refresh :64); input net/channel_set.rs:113 store_cap_pool_inputs; gate net/mod.rs:2472
- *2. formula (code):* 

  ```text
  cap = clamp( ceil( (1 + q(delta)) * sum_{i in live} max_bw_i * min_rtt_i ), 10, N*2048 ) ; boot 128 before any anchor
  ```

- *3. paper:* A.5 line 1, §6.1. Shape check: units symbols (sym/s x s), but the paper does not say which: the store counts source seqs, and max_bw counts every wire datagram (source and repair), a factor of (1 + r) (per-leg design Q8); order 1 in N; non-decreasing in every bw_i, RTprop_i; increasing in b. Paper and code agree in shape. The code doc comment (store_cap.rs:55-57) says 'BDP + one recovery round of runway', which the expression does not compute (runway is q*RTprop = 5-10 % of RTprop): stale comment. §6.1 derives a hole-residence term + eps_i*bw_i*stall(delta,rho,i) and does not ship it. Stale: §11.2's knee row says the knee is 'inert at c7/c8 under the delta-cap', against pin = 0.74-0.98 at c8
- *4. derivation:* §6.1: q cited (RFC 8289), floor derived (resource bound), knee 2048 a resource bound with a stale measured value, boot 128 'a fit to one cell' (§11.2). The Little's-law sentence omits the hole population, which p0-dwell-diag §2.2 measures at 1 250-1 500 slots at c8 on main Owner declaration 2026-12-07 (paper Section 6.1): pool = 2048 symbols per path is a declared resource bound outside the law, measured by one static sweep in commit 5cace520 (2026-07-14, c7, N = 2: 1024 -> 103, 2048 -> 123, 4096 -> 141, 8192 -> 144 Mbit/s), good to a factor of two, stale (July engine), not a memory limit (about 2.5 MB per path); N >= 3 open (store-pool-n3); at 1 Gbit x 100 ms it would cap goodput below about 197 Mbit/s (computed, no row). Its bind fraction [SUMCAP] pin= is reported on every battery; the store law is left open, E03 and E04 stay DISHONEST-INPUT.
- *5. measured in regime?:* c8: PINNED at N*pool = 4096 for 0.74-0.98 of each run, all five §53 arms (§3.10 item 8, §53 Erratum 1); c1s: knee binds in 70 % of windows (§19, paper §6.1); c2: reaches the knee only through the ack-interval over-read, and with an honest sampler contracts to its floor, 41 -> 10 in 3 s, 7.2 vs 89.9 Mbit/s (W1 §2 H1, §43). §48b ledgers (sender-queue-law.md (branch sender-queue-law 69c0cee5) §9 item 1; handoff/q7_out.txt, q3_out.txt): at the N*P clamp on 100 % of c1s lines, 80-82 % of c2's and 71-72 % of c8's at t >= 1 s, under quinn BBR and bbr_rs; at c2 and c8 every line after the ramp (about 8-10 s); c2 store full on 99.7 %. quinn-vm-overread.md §4.1 (69a/69b/69c/70a stock-quinn rows, share of [DIAG] ticks with win a >= b over 6 s <= t <= last - 2 s): c8 Bulk 0.76 (0.68-0.83), Auto 0.71 (0.67-0.78); c2 Bulk 0.70 (0.62-0.78), Auto 0.55 (0.50-0.59), Realtime 0.13 (0.00-0.36); the occupancy median's within-group range is 0 slots on c2 and c8
- *6. clamp bind:* ceiling N*2048: gauge [SUMCAP] pin=, 0.74-0.98 (c8) over the whole row including the boot ramp, 97-100 % of LATE ticks on the §51 sweep (evidence), ~0.7 (c1s); floor 10: [SUMCAP] floor=; boot 128: no gauge; law asks 12-43 k at c8 ([DCAP] ask=)
- *7. inputs honest?:* both inputs DISHONEST (E03 min_rtt 7-33x, E04 max_bw 11-24x), so ask = 3-10x the ceiling and a positive loop queue -> min_rtt -> ask is cut only by the clamp (p0-dwell-diag §4). With honest inputs the law undershoots (no hole/dwell term): W1 H1, §44 erratum (b0 offset has no engine source)
- *8. NO-MODE-SWITCH:* none on the default seat. Path-count: none (ADR-0072). rho: see F02
- *9. verdict:* **PINNED(c8,c1s,c2 at every δ), DISHONEST-INPUT, UNDERIVED**: pin = 0.74-0.98 at c8 on main (§53 Erratum 1); ask 12-43 k vs 4096; honest-input form collapses to the floor at c2 (W1 H1) - the law needs its hole/dwell term in the same change as honest inputs. The replacement law (store-law R6.2/R6.7) carries its own rows: F07 (allowance SHORT at c2, s60) and E13 (l-hat) **Pinned at every δ, and it sets the c2 delay** (status §51, the store-law state entry, 2026-11-19; `store-law-state` `bdc9f431`): on the 152 sweep rows the cap sits at N·2048 on 97–100 % of LATE ticks (arm medians) at every δ. The ask (1+q)·Σ max_bw·min_rtt is 3–34× above that ceiling, because `btlbw` reads 6–19× the link and `rtp` 5–25× the floor (E03, E04), so δ (through q) moves nothing. At c2 the in-order delay is 1.49–1.60 × 2048/λ_src on all 14 arms (coordinator-reproduced from the score file: Bulk 0.215 s → 340 ms, Auto 0.255 s → 394–403 ms, named Realtime 0.120 s → 187 ms), so the delay is the store's standing queue. Delay rises with δ only because repair lowers the source rate through a fixed store. At c8 it is 10–14 × 2048/λ_src (the old holes). The (1+r) unit mismatch is still on main: `max_bw` counts every datagram on the path (1.03 at Bulk, 1.22–1.32 at Auto).. 2026-12-01 (store-defect-cap-constant, with the folded model-defect-store-law-constant): the §48b readings above, inputs 7-15x over (Copa BtlBw 7-14x the leg's transmit rate, RTprop the 190 ms echo clock at c2), so delta has no authority in the cap. **Units (under DISHONEST-INPUT, an input in the wrong unit; per-leg design Q8, raptorpath/docs/derivations/w3-per-leg-state.md §2 and §6 item 8):** max_bw counts every datagram on the path (source and repair), so Σ max_bw*min_rtt is in wire symbols, while the store it caps holds source seqs: the ask is (1 + r) too large in the store's unit; status §51 store-law state measures the factor at 1.03 at Bulk and 1.22-1.32 at Auto. Moot while the clamp binds; it matters the moment the inputs are honest. The paper's §6.1 says only 'symbols', so this is not a code-paper divergence; it is E04's input read in wire units where the sentence counts source seqs. Fix direction: convert in the store-law derivation (W3.3), and say the unit in §6.1. Ledger wave 2026-12-01 (F review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (F review): **UNDERIVED added.** Boot 128 is 'a fit to one cell's link budget, never swept' (paper §11.2 register row), which meets section 1's UNDERIVED criterion; the knee 2048 does not, being a resource bound stated outside the law, though its value is a stale sweep. Ledger wave 2026-12-01 (F review): the fix direction above ('the law needs its hole/dwell term') is not the main gap at c2. Post-hoc arithmetic on the shipped shape (1 + q)*Σ rate_src*time at Bulk, by time input (F review, netem D and J, measured floors §60/§61): ask/knee is 0.25 (c2) / 0.58 (c3) / 0.31 (c8) on the true minimum 2(D-J), 0.54 / 0.75 / 0.50 on the measured floor, 0.62 / 0.77 / 0.56 on the nominal 2D and 1.00 / 0.97 / 0.80 on the top of the jitter range 2(D+J). So at c2 and c3 the gap is jitter under a link that keeps order (the loop at load sits at the top of the zero-load loop), and honest minima for E03 and E04 still collapse the law
- *10. fix class, priority:* law change needing a battery, shipped with the input fixes; **P0**, rank 3; depends on E03, E04; ships with E03, E04, F07, E13
- *flags:* measured yes, gauge yes

#### F02

**store gate scope (tx_paused / plain_dyn_cap require reliable)** (none on main once rho-seat-delete merges: the reliable conjunct is folded to its rho = 1 value (ADR-0098 change (b), 2026-12-27), so the gate exists at every configuration; row kept as the record)

- *1. location:* net/mod.rs run_window_sender tx_paused = store_len >= effective_store_cap (no reliable conjunct); net/sender_policy.rs plain_dyn_cap (no reliable conjunct)
- *2. formula (code):* 

  ```text
  gate(rho=1) = store_len >= cap ; gate(rho<1) = none
  ```

- *3. paper:* §6.1 'where rho enters' derives the rho term and states the engine has no rho < 1 seat; §3.3 row 'reliable boolean branches'
- *4. derivation:* the composing form is derived in §6.1 (stall = (1-rho)*D + rho*17/8*SRTT); not shipped
- *5. measured in regime?:* rho < 1 not measured except the crown spot (Realtime, §2 row)
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the reliable bool is deleted (was MODE-SWITCH(live))
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): the reliable conjunct is gone, so the gate runs at every configuration as it always did at every preset; identity on the 15 rho = 1 sim preset traces. Before: §3.3 last row; at rho < 1 there is no sent_store and no store gate (paper §6.1). Re-read on 060db8af: net/mod.rs:2473 and the burst copy :3219, net/sender_policy.rs:522 (docs/derivations/adr84-engine-brief.md §1, A4-A6). Ledger wave 2026-12-01 (F review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (F review): formula, paper and derivation describe §6.1's hole-residence term (stall = (1-rho)*D + rho*17/8*SRTT), while the fix cites the source bound pause <=> O >= cap (§6.1 'The source bound at every rho', A.5), a different derivation. The unbounded state is measured in the sim: the lost-tail run reads O_hwm = 12 146 against a cap of 1 024 (adr84-engine-brief.md step 5), so measured is partial. The bound's tests are registered there (T7a, T7b, T7c) 2026-12-24 (lost-tail gate diagnosis): the sim_lost_tail rho < 1 intake-bound test (deleted with the seat, ADR-0098 change (b)) asserted `O_hwm <= cap_at_hwm` at rho < 1, a bound no shipped law keeps: tx_paused is reliable-only (this row) and the hand-off gate bounds the quinn backlog B_i, not outstanding seqs. Its pass is chunk-size luck. At k's first send the dead seam returns before `stage`, so B_i = 0 and the unpaced source takes the whole object tail in 1 ms virtual: O = N - F(t_k) = 797 on main (494 B chunks), 1 071 with 484 B chunks (per-flow-order's framing), against B = 1 024. Main's printed O_hwm 845 is the start-up ramp, not the tail. Passes iff the chunk payload >= ~486 B. Verdict on the test bound: UNDERIVED (a measured number with no law behind it at rho < 1); the row's own verdict MODE-SWITCH(live) stands. The assertion is T7a's (ADR-0084 decision 3, pending) without T7a's executes witness; it is not evidence for the gate's intake bound at rho < 1, and ADR-0086's sim evidence for that bound (`sim_lost_tail`) is withdrawn for this test (now #[ignore]).
- *10. fix class, priority:* done: the scope bit is deleted with the rho < 1 seat (ADR-0098 change (b)); the bound itself is F01 and K15; **P2**, rank 28
- *flags:* measured partial, gauge no (the test reads O_hwm with no pause-executes witness)

#### F03

**emission burst bound (Law 0, burst = 64)** (default, rho = 1, non-Realtime)

- *1. location:* net/emit_burst.rs:28 emit_burst_bound(q) = q; gates.rs:363-365 (constant 64; RWM_EMIT_BURST is a test seam, clamp [1,512], read only with --features test-seams); loop net/mod.rs:3214
- *2. formula (code):* 

  ```text
  burst <= 64 symbols per pacer quantum
  ```

- *3. paper:* A.5 last line, §11.2 row
- *4. derivation:* none ('~64 KB', not swept; §11.2)
- *5. measured in regime?:* measured at the §8 re-run: binds 0.838 (c1s), 0.831 (c1d), 0.005 (c2), 0.118 (c8)
- *6. clamp bind:* the law is a constant; gauge eb_end cap: on [DIAG]
- *7. inputs honest?:* none
- *8. NO-MODE-SWITCH:* scope excludes rho < 1 and Realtime packing (S09)
- *9. verdict:* **PINNED(c1s,c1d), UNDERIVED**: the cap ends 0.83-0.84 of bursts at c1s/c1d (§11.2); 64 never swept. Ledger wave 2026-12-01 (F review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (F review): the derived form T_b of burst-bound.md (tau_b = q(delta)*RTprop_min) reads RTprop and names that input as blocking (burst-bound.md, 'Input dependency'), so the row depends on E03; the shipped constant reads none
- *10. fix class, priority:* sweep or derive (a CPU/latency quantum, not a correctness law); **P2**, rank 29; depends on E03
- *flags:* measured yes, gauge yes

#### F04

**store-cap control and off arms (STORE_PATHS=0, DELTA_CAP=0, SUM_CAP=0; the RWM_THREE_TERM engine arm was removed in untangle U1, law kept as a pure function)** (removed (untangle U4): switches and arms deleted; code kept at tag pre-untangle; the control face stays a pure function (pooled_store_cap flags) for the benches and the counterfactual gauges)

- *1. location:* pre-untangle:net/sender_phases.rs:210 (control chain clamp(2*bdp,10,1024)); net/sender_phases.rs (the Copa-feed seat, Sigma cwnd base, removed in untangle D2); store_cap.rs pooled_store_cap/pooled_store_cap_unclamped (pure, flags kept); three_term_store_cap store_cap.rs:557 (a pure function, no engine caller since untangle U1)
- *2. formula (code):* 

  ```text
  control: clamp(ceil(2.0*bdp), 10, 1024) ; DELTA_CAP=0: gain 2.0 ; SUM_CAP=0: N*Sigma (quadratic) ; three-term: Sigma rate*K*RTprop + Sigma rate*stall + 2*rate_fast*skew, clamp to 4096 ; Copa-feed seat: gain*Sigma cwnd in place of Sigma anchor (sender_phases.rs:85-132)
  ```

- *3. paper:* §6.2 (control), §6.4/§10 (three-term refuted)
- *4. derivation:* gain 2.0 and RELIABLE_STORE_MAX 1024 unprovenanced (§11.2)
- *5. measured in regime?:* control measured as the comparison arm (§18/§19)
- *6. clamp bind:* 1024 bound in every post-warm-up c1s window while it was the shipped single-path ceiling (§11.2)
- *7. inputs honest?:* as F01
- *8. NO-MODE-SWITCH:* experiment gates, not dials
- *9. verdict:* **UNDERIVED**: kept as A/B arms; the quadratic SUM_CAP=0 arm is pinned as a documented defect (path_scaled_store_cap_value_is_quadratic_in_n_the_documented_defect). Ledger wave 2026-12-01 (F review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (F review): the formula lacked the Copa-feed Sigma cwnd seat in the same function. RWM_STORE_GAIN is read only inside refresh_store_cap, all of it under plain_dyn_cap (sender_phases.rs:62), and in one log line (net/mod.rs:1788), so the gain goes with the arms. model-delete-dead-laws (2026-12-03) checked and left the row: the four gates are live opt-in env reads that select code when set (gates.rs:334, :380, :381, :384; sender_phases.rs:143, :179-194; net/mod.rs:2104-2119), pinned by gates/tests.rs and decision_trace_pin.rs; deleting them is an engine change in net/mod.rs and waits on F01's battery
- *10. fix class, priority:* delete in two steps: the four arms and RWM_STORE_GAIN after F01's battery (RWM_STORE=<n> is the one control, a test seam since flags gone); 1024 only after ADR-0084 A6, since store_max is the effective cap wherever plain_dyn_cap is false (net/mod.rs:2463-2471), which includes every rho < 1 run; **P3**, rank 64; depends on F01
- *flags:* measured partial, gauge partial

#### F05

**generation pipeline depth M* (opt-in seat)** (removed (untangle D1): the generation stack (the three modes and RWM_GEN*) is deleted; code kept at tag archive/generation-seat)

- *1. location:* archive/generation-seat:net/mod.rs gen_pipe_depth, GEN_PIPE_MAX_GENS = 32; refresh in the sender loop (rate filter: 8 buckets of 500 ms)
- *2. formula (code):* 

  ```text
  M* = clamp(ceil(rate_max*2*RTprop/G) + 1, 2, 32) ; cap = min(M*G, store_max)
  ```

- *3. paper:* A.4 line 4; §11.2 M* row. A*_q in the paper is the generation width G, so formula and code agree; §5.3's sentence 'δ moves A* and M* smoothly' (fec-arq-model.md:1800) holds for A* and not for M*, whose 2 is D's Bulk cap written as a constant
- *4. derivation:* 2 = cold-start pipeline, 32 a declared memory backstop
- *5. measured in regime?:* not measured (seat opt-in, §3.2)
- *6. clamp bind:* [2,32]: no bind gauge ([GPIPE] prints changes only)
- *7. inputs honest?:* RTprop = max over live of Copa min_rtt (E03)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: opt-in seat with no keep-or-remove decision (§3.2). Ledger wave 2026-12-01 (F review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (F review): not DIVERGENT (A*_q = G, per the gen_pipe_depth doc comment); the paper sentence is wrong for M*. The rate filter's bucket constants (8 x 500 ms, net/mod.rs:2225) are now in loc; they have no provenance in the row
- *10. fix class, priority:* decide the seat's disposition (§3.2) first; **P3**, rank 65; depends on E03
- *flags:* measured no, gauge no

#### F06

**SACK-clocked release (store_gate_released)** (default, every reliable cell (unconditional since untangle U4))

- *1. location:* net/sack.rs:397 store_gate_released, :361 received_above_released, :387 store_released_for_gate; store_len net/mod.rs:2223 (sack_release_outstanding sack.rs:461)
- *2. formula (code):* 

  ```text
  store_len = retained - released ; released = min(|S|, max(|M|, |S ∩ [0,F)| + (A - ((s_max+1-F) - |S ∩ [F,s_max]|))+))
  ```

- *3. paper:* A.5 lines 3-4, §6.3; same shape (counts, order 1, no constant)
- *4. derivation:* §6.3 derives it as a lower bound on |S ∩ received| from v9 wire fields; the outer min is a totality clamp that cannot bind
- *5. measured in regime?:* c8: on 20-gap rows the gate's released count is 28-75 k against 4-26 k SACK marks, so the received-above count does the work (p0-dwell-diag §1, srel= gauge)
- *6. clamp bind:* outer min cannot bind (derived)
- *7. inputs honest?:* honest (wire fields F, A); premise: the reliable receiver never evicts above its frontier (rho = 1 only)
- *8. NO-MODE-SWITCH:* none in the law; its scope is ADR-0084 Amendment 1 item C2 (release at rho = 1 only, until its option-B rewrite; G02)
- *9. verdict:* **OK**: bounded by store_gate_released_never_exceeds_the_retained_received_truth and stalled_frontier_store_gate_converges_past_the_sack_cap
- *10. fix class, priority:* none; **P3**, rank 80
- *flags:* measured yes, gauge yes

#### F07

**store-law candidate allowance sigma + q(delta)*l-hat (R6.2 / R6.7 line; derivation only, not built)** (candidate (derivation; the s60 replay R~67), the replacement law for F01)

- *1. location:* store-law.md R6.2 (the line), store-law-r67.md §5 (candidate floor C); replayed in docs/derivations/store-law/s60replay.py r67_r and r68allow.py; no engine code
- *2. formula (code):* 

  ```text
  T_store*_i = Phi_i + A_i + S_i ; A_i = sigma_i + q(delta)*l_i ; one leg: Tmin(n*) = F + sigma + q(delta)*l (superseded: decision 8 replaced it with g(delta)*S_F + q(delta)*F-hat, and §61a refuted that shape; no form stands)
  ```

- *3. paper:* not in the paper (store-law.md §11's draft text predates R6). Sentence (R3.1): the queue floor covers the release spread of report times (sigma = qsp_us, P90 - P50 of the last 256 echoes), plus a delta-priced margin q(delta)*l-hat
- *4. derivation:* sigma's quantile pair is the one the engine already computed (R3.1), not derived from the sentence; no term carries the knee's partial-load queue. R3.1's c2 knee decomposition used the b0+ over-read as the margin, which R6.7 removed
- *5. measured in regime?:* s60 c2 (status §60, store-law-r68.md §1): the knee needs Tmin 4.05 ms above the converged floor (E = 0.18 +- 0.03); the allowance supplies 1.79 + 0.56 = 2.34; D = +1.692 ms [+1.588, +1.836], SHORT on both bracket arms; R~67 crosses below W160 on 6/6 replicates at every delta. c8's landing is set by the half-gap coupling (> 512 under every form); c1s has no knee bracket
- *6. clamp bind:* the line's clamp(floor, N*knee) is F01's; not built, no bind measured
- *7. inputs honest?:* l-hat DISHONEST (E13); sigma honest as the echo spread it measures, its quantile pair declared
- *8. NO-MODE-SWITCH:* none: one expression, delta only through q(delta)
- *9. verdict:* **UNDERIVED, DISHONEST-INPUT**: s60 C2-SHORT: D = +1.692 ms [+1.588, +1.836] on a CONVERGED floor (status §60 Result item 1); delta's whole authority is 0.28 ms (~5 slots) against a 31-slot shortfall; fixed forms reach the knee only through a constant fitted at c2 Bulk (c_B 2.26 ms, q' 0.26). §61a re-run Result (2026-11-17, SCORED, with Erratum 1): rho DISAGREES; at c3 the knee needs 0.46 S_F against c2's 0.80, so decision 8's g(delta)*S_F + q(delta)*F-hat carries a coefficient that is not shape-free, and every candidate allowance covers c3's knee by 2-10 ms (over-allocates). Erratum 1: the label stands, F07 stays UNDERIVED, decision 8's form is not in the engine. Allowance verdict: UNDERIVED, SHORT at c2 and over-allocating at c3; its form is R6.7 open item 2 (store-law-r67.md), carried by the store-law derivation. Ledger wave 2026-12-01 (F review): formula field marked superseded; it still printed the R6.2 line
- *10. fix class, priority:* owner call (U2: a delta-free spread term, a delta-scaled knee term, or a re-declared q band), then a law change needing a battery; a measured-spread branch (S_F + q(delta)*F-hat, no candidate yet fully provenanced) needs one c3 static sweep first (store-law-r68.md §3); **P0**, rank 6; depends on E13; ships with F01, E13
- *flags:* measured yes, gauge yes


### Area: rate

#### R01

**rate mix r(beta)** (default, every cell)

- *1. location:* control/fec_rate.rs RateSnapshot::rate (~:130); evaluated via net/emit_source.rs:944 cadenced_repair_rate
- *2. formula (code):* 

  ```text
  r = (1 - beta)*r_anchor + beta*r_late-is-fine ; both terms always computed
  ```

- *3. paper:* A.3, §4.5; same shape; continuity bound |r(beta) - r_bulk| <= (1-beta)*r_max
- *4. derivation:* §4.5 (declared mix, beta from D04)
- *5. measured in regime?:* r ~ 0 on every measured cell (§37, §44 item 5, paper-recon §4). L1 runs --protocol-hint bulk (tools/l1/perf_rwm_c.sh:38), beta = 1, chi = 0 on the tunnel, so r = r_late = 0 identically. The default hint (Auto, beta = 0) has never been measured; the off-Bulk which-term-wins row (§44 item 5, §45) does not exist
- *6. clamp bind:* via R02
- *7. inputs honest?:* R02's inputs
- *8. NO-MODE-SWITCH:* none in the engine (no beta = 0 fast path); the wasm has one (M03)
- *9. verdict:* **DEGENERATE(L1 cells: Bulk with chi = 0)**: the_rate_mix_is_byte_identical_at_the_presets and the no-step test pin the shape; on every measured cell it computes exactly 0 (bulk_rate_is_exactly_zero_through_the_controller) **Measured off Bulk** (status §51 block 51 Result, Addendum 3, 2026-11-19; `rate-overprovision` doc): off Bulk r = (1−β)·r_anchor, because χ = 0 on the tunnel makes r_late zero. Its shape (continuous in δ, no step at a preset) is measured; DEGENERATE stays for the Bulk cells.. The low-rate cell (plan 68r LR) computes r 0.44-0.47 and emits none of it proactively: that defect is in the debt accounting, C11, not in this mix
- *10. fix class, priority:* measurement (one off-Bulk row with a which-term-wins tally); **P1**, rank 17; depends on R02, R05
- *flags:* measured no, gauge partial

#### R02

**controller_rate (anchor term body)** (default (Auto anchor term))

- *1. location:* raptorpath-math/src/lib.rs:735 controller_rate; inputs control/fec_rate.rs:486 rate_snapshot
- *2. formula (code):* 

  ```text
  r = clamp( soft_sat( max(r_core + codec_eff, r_burst, r_mass), r_sat ), 0, 0.5 ) ; r_core = max(0, p/(1-p) + Phi^-1(1 - t/p)*sqrt(p*sigma2/(W(1-p)))) ; r_burst = (B/T_rtt)*(1 - t/p)+
  ```

- *3. paper:* A.3 lines 4-7, §4.2-4.4; same shape. Code drops codec_eff when r_core = 0; paper does not say
- *4. derivation:* r_core derived (§4.2); r_burst and the max of three terms declared (§4.4); max_overhead 0.5 declared
- *5. measured in regime?:* measured off Bulk on VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; Auto; S1 and S2 arms, 48 rows, ticks at t >= 2 s; post hoc): the anchor term's winner is mass on 0.62-0.92 of ticks per row (arm medians 0.69-0.84), core 0.08-0.36, burst <= 0.03; the outer clamp: soft_sat binds 0.30-0.56, the 0.5 cap 0.03-0.25 (rr = 0.5 on 0.05-0.18 of ticks)
- *6. clamp bind:* max_overhead 0.5 and soft_sat: [SPAN] rlaw=a:<term>/<clamp> on main (emit_source.rs:712, :837-848) prints which max() term wins and which clamp binds
- *7. inputs honest?:* p = E07 upper quantile, sigma2/B = E08, srtt = E01, t_symbols = srtt*tput/sym; W at c2/c8 is the head-side window cap (win_cap, net/mod.rs:3593; [SPAN] wsize = 201 on 0.83-0.95 of Stage A ticks), not the law's W*
- *8. NO-MODE-SWITCH:* bulk_late_is_fine bool selects the term inside R01's always-computed mix (a term selector, not a mode)
- *9. verdict:* **UNDERIVED, DISHONEST-INPUT**: the composition max(core, burst, mass) has no derivation of why max (§4.4 'partial' in §9.10); no gauge of which term or clamp binds **DISHONEST-INPUT, UNDERIVED parts named** (status §51 block 51 Result, Addendum 3, 2026-11-19; `rate-overprovision` doc): off Bulk the core term's margin z·S is 85–90 % of r at c8. That margin rests on the tail target t_tail = `target_tail_loss`·ζ(δ) (default 10⁻⁵; ζ = 0.5/δ), a **declared dial**: the `--target-tail-loss` CLI flag, the Home (10⁻⁴) and Datacenter (10⁻⁶) profiles, and ADR-0050 (Accepted), ADR-0012, ADR-0013. What is missing is a delivered-tail gauge and the margin's derivation to that target (erratum 2026-11-19: an earlier line here called it a config default with no derivation). The law gives the NACK channel no credit at ρ = 1, and `max(r_core, r_burst, r_mass)` has no stated reason. Which term wins at c2 is **undecided**: the core term needs σ² ≈ 30 against an honest 13, so the window-mass term cannot be excluded without the term gauge (`rate-fix-term-gauge`). The 0.5 overhead cap binds on 6–8 % of c2 ticks and 12–16 % of c8 ticks at Auto and above (inferred from a port of the law, not yet checked on a row).. 2026-12-01 (rate-overprovision-verdict): the Addendum 3 tags above are the recorded verdicts. rate-overprovision.md §5's fuller proposals (R02 DIVERGENT for ADR-0050's unwired NACK credit; R01 OK off Bulk) are not adopted here: the first belongs to rate-adr50-split-unwired, the second rests on an inferred term win with no gauge. The fix direction (§6 fractile, NOT ADOPTED; §9) is not yet reviewed. Ledger wave 2026-12-01 (inputs review): eps-hat of c8 leg 0 on the no-copy arm is inflated about 1.5x by evictions counted as loss (E06), so the worst-eps leg and r follow a dishonest input there. Ledger wave 2026-12-01 (R review): 'no gauge of which term wins', 'which term wins at c2 is undecided' and the inferred 6-8 % cap bind are stale: rlaw= is on main and reads mass as the winner (regime). Numbers re-read here from the stored rows; the R review's arm-level figures were mass 0.68-0.80, sat 0.37-0.50, cap 0.07-0.21
- *10. fix class, priority:* gauge (term-win tally) then measurement; **P1**, rank 18; depends on E07, E08, E01
- *flags:* measured yes, gauge yes

#### R03

**P_fec normal approximation (truncated)** (default via r_sat (R04); the rho < 1 shed budget (S04) that also read it is deleted (ADR-0098 change (b)))

- *1. location:* raptorpath-math/src/lib.rs:920 p_fec_normal (cut :921-923); callers r_saturation lib.rs:952 (via :970) and residual_loss_after_fec (control/fec_rate.rs:819, called at net/emit_source.rs:636)
- *2. formula (code):* 

  ```text
  P_fec = 0 if r(1-eps) - eps <= 0 else Phi( sqrt(W)*(r(1-eps) - eps)/sqrt(eps(1-eps)(r + sigma2)) )
  ```

- *3. paper:* §4.2 (fec-arq-model.md:699) and A.3: continuous Phi with no cut. DIVERGENT: a 0 -> 1/2 step at r = eps/(1-eps)
- *4. derivation:* §4.2 derives the Phi form; the cut has none (since da837ee9)
- *5. measured in regime?:* measured off Bulk ([SPAN] pfec=, the law's P_fec at its own rate; VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; Auto; S1 and S2 arms, 48 rows, ticks at t >= 2 s; post hoc)): P_fec >= 0.99 on 0.845-0.972 of ticks by arm; the cut side (P_fec = 0 with r > 0) on 0.008 (c2) and 0.035-0.057 (c8)
- *6. clamp bind:* the cut: [SPAN] pfec= = 0 marks it (no separate bind counter)
- *7. inputs honest?:* eps = E06/E07, sigma2 = E08, W = A* (shed) or encoder window. The two callers read different eps: r_saturation and pfec= the 0.95 quantile p_upper (fec_rate.rs:205), the shed caller the point EWMA est.loss_rate() (emit_source.rs:636-641), and the shed caller passes the handed r (flat_rate = min(window_rate, spare)), not the consumed r
- *8. NO-MODE-SWITCH:* a threshold on r that selects a branch (not a dial threshold; a step in the law)
- *9. verdict:* **DIVERGENT, DEGENERATE(below r = eps/(1-eps))**: 0 -> 1/2 step at r = eps/(1-eps) (wasm audit W22), bounded by test_p_fec_normal_vs_paper_phi_divergence_is_bounded; under the sliding bound premises the shipped form over-predicts recovery at A* 3-7 (20/20 cells). Ledger wave 2026-12-01 (R review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (R review): measured and gauge flags were stale; pfec= is on main and settles which side the engine runs on (regime)
- *10. fix class, priority:* derivation open (docs/derivations/pfec-continuous.md): the §4.2 event is the window event; block-exact C6 does not ship; next = an executed sliding oracle (R review: its decidable cells serve the shed caller, which ADR-0084 decision 5 and three knobs would both turn into a gauge, if adopted); **P2**, rank 22; ships with M04
- *flags:* measured yes, gauge yes

#### R04

**r_saturation soft cap** (default (saturation_cap on))

- *1. location:* raptorpath-math/src/lib.rs:952 r_saturation; soft_saturate lib.rs:1117 (s = 0.1*r_sat)
- *2. formula (code):* 

  ```text
  r_sat = argmin_{r in 0.01..1.0 step 0.005} (1 - P_fec(r))*1.5*srtt + B*t_sym*(1+r)/(r(1-eps)) + 0.5*(1+r)*W*t_sym
  ```

- *3. paper:* §4.4
- *4. derivation:* cost terms declared; 1.5*srtt, C_DILUTION 0.5, the grid and SAT_SOFTNESS 0.1 have no provenance
- *5. measured in regime?:* measured off Bulk ([SPAN] rsat=; VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; Auto; S1 and S2 arms, 48 rows, ticks at t >= 2 s; post hoc)): r_sat p50 0.30-0.33 by arm, p10 0.235-0.250, at its 1.0 grid end on 0.040-0.085 of ticks
- *6. clamp bind:* grid [0.01, 1]: [SPAN] rsat= (1.0 marks the top of the grid)
- *7. inputs honest?:* inherits R03's step through P_fec; srtt = E01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, DIVERGENT, DISHONEST-INPUT**: four constants with no provenance; its cost curve carries the P_fec cut (R03) **DISHONEST-INPUT** (status §51 block 51 Result, Addendum 3, 2026-11-19; `rate-overprovision` doc): r_sat reads a dwell-inclusive srtt (564–600 ms at c8 against the design's 250 ms). That puts the live r_sat near 0.32, so c8's consumed r above the predicted 0.245–0.250 is in r_sat's inputs, not a breach of the cap. No r_sat gauge exists. Ledger wave 2026-12-01 (R review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (R review): 'No r_sat gauge exists' is stale (rsat=, emit_source.rs:712). The DISHONEST-INPUT(srtt) tag is disputed by rate-overprovision-fix.md §3; the R review finds that dispute conditional on R03's form, so the tag is left as recorded
- *10. fix class, priority:* paper + gauge; **P2**, rank 23; depends on R03, E01
- *flags:* measured partial, gauge yes

#### R05

**completion exposure chi and BULK_TAIL_BUDGET** (default at Bulk (chi = 0 in the engine: no driver knows T_rem; the perf feed is removed))

- *1. location:* raptorpath-math/src/lib.rs:564 completion_exposure, :123 BULK_TAIL_BUDGET = 0.05; engine: no reader since flags gone (the perf feed and the sender site are removed; code at tag archive/RWM_COMPLETION_EXPOSURE); control/fec_rate.rs set_completion_exposure stays as the model setter
- *2. formula (code):* 

  ```text
  chi = PhiBar((T_rem - 1.5*srtt)/max(4*rttvar, srtt/4)) ; t_eff,bulk = p + (0.05 - p)*chi
  ```

- *3. paper:* A.3, §4.6; same shape
- *4. derivation:* 1.5, 4*RTTVAR, SRTT/4 and 0.05 unprovenanced (§11.2: '0.05 an e.g. promoted to a constant')
- *5. measured in regime?:* chi = 0 identically on the tunnel (paper-recon N1) and, since flags gone, in every engine driver, so the Bulk glide never runs
- *6. clamp bind:* [0,1]
- *7. inputs honest?:* T_rem unavailable on the tunnel; rttvar = 0.125*srtt (E09)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, DEGENERATE(tunnel)**: chi never evaluated on the tunnel (its reachability test and the [CHI] gauge were removed with the feed). Ledger wave 2026-12-01 (R review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (R review): DEGENERATE reaches beyond the tunnel: t_eff = p + (0.05 - p)*chi (lib.rs:768) is >= p whenever p_upper <= 0.05, so the glide asks no repair at any chi on such ticks; it acts only where p_upper > 0.05, i.e. on estimator spikes. The scope string is kept (tools/l1/pinned_gauges.py maps it) **Verdict (flags gone, 2026-12-15): chi term degenerate in the shipped engine (no driver knows T_rem); the feed is archived at tag archive/RWM_COMPLETION_EXPOSURE; the term stays in the paper as the model of an object-aware sender.**
- *10. fix class, priority:* owner call (paper-recon Q3: is chi = 0 the tunnel contract?); **P2**, rank 27; depends on E09
- *flags:* measured no, gauge n/a

#### R06

**r*_mass burst-tail provisioning** (default anchor term (Auto))

- *1. location:* raptorpath-math/src/lib.rs:479 r_star_mass, :285 fit_burst_tail; mass stats gilbert_elliott.rs (block 64)
- *2. formula (code):* 

  ```text
  r*_mass = min{ r in [0,2] : (1-f)*T_lo(R) + f*T_hi(R) <= t/p } , S_m(x) = theta^(x^k)
  ```

- *3. paper:* A.3, §4.3; same shape; doc admits 'not a distribution-free bound'
- *4. derivation:* §4.3 (Weibull tail fit); w0 = 64, k in [0.2, 8], 8 scales declared
- *5. measured in regime?:* active off Bulk: r*_mass is the winning anchor term on 0.62-0.92 of ticks per row (arm medians 0.69-0.84; [SPAN] rlaw=a:mass, VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; Auto; S1 and S2 arms, 48 rows, ticks at t >= 2 s; post hoc)); the ceiling 2.0 is not gauged
- *6. clamp bind:* ceiling 2.0: no gauge
- *7. inputs honest?:* E08 mass stats
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: derived and bit-pinned (rstar_bitpin_solver_is_bit_identical); never active on a measured cell. Ledger wave 2026-12-01 (R review): 'never active on a measured cell' is stale: it wins most anchor ticks at Auto (regime)
- *10. fix class, priority:* gauge (ceiling bind) with the R01 measurement; **P3**, rank 55; depends on E08
- *flags:* measured partial, gauge no

#### R07

**W* derived window and the keep-behind clip** (default)

- *1. location:* raptorpath-math/src/lib.rs:1035 derive_window; control/fec_rate.rs:566-590 (budget 0.0); net/sender_phases.rs:1376-1379 keep_behind = W*.clamp(16, win_cap=200)
- *2. formula (code):* 

  ```text
  W* = clamp( clamp(W_over, min(W_bur, W_lat), W_lat), 16, 512 ), W_lat = srtt*rate (budget 0 -> 1 RTT) ; keep_behind = clamp(W*, 16, 200)
  ```

- *3. paper:* A.3, §4.8: budgets b(delta) = 1/2, 1, 2 RTT. DIVERGENT: engine runs 1 RTT at every delta (paper-recon N3); the table's 512/429/214 are clipped to 200 on the seat (N4). The §4.8 worked table uses targets 10x looser than §4.1's presets (Bulk 1e-2, Auto 1e-4, Realtime 1e-6 against 1e-3, 1e-5, 1e-7; fec-arq-model.md:990-991, :729)
- *4. derivation:* W_over/W_bur derived (§4.8); alpha 0.25, [16, 512] and MAX_WINDOW_SIZE 200 declared (§11.2: 200 is below W_mp at the heterogeneous cell)
- *5. measured in regime?:* not measured; no gauge of which term or the 200 clip binds
- *6. clamp bind:* [16,512] then [16,200]: no gauge
- *7. inputs honest?:* eps = E07 upper (0.95), srtt = E01, rate = est tput
- *8. NO-MODE-SWITCH:* none (b(delta)*SRTT would be continuous; paper-recon Q1)
- *9. verdict:* **DIVERGENT, UNDERIVED**: bounded by derived_window_runs_one_rtt_budget_at_every_delta and keep_behind_is_w_star_clipped_to_the_seat_cap; 200 unprovenanced. Ledger wave 2026-12-01 (R review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (R review): the §4.8 table's targets do not match §4.1. No PINNED tag: the audit's witness wsize=201 is the head-side win_cap (net/mod.rs:3593), not the keep-behind clip, so at c2/c8 W* has no measured effect on the window
- *10. fix class, priority:* owner call (paper-recon Q1/Q2), then gauge; **P2**, rank 21; depends on E07, E01
- *flags:* measured no, gauge no

#### R08

**rate cadence min(5 ms, SRTT/4)** (default)

- *1. location:* control/fec_rate.rs:216 RATE_CADENCE_MAX_US, :268 period_us
- *2. formula (code):* 

  ```text
  re-evaluate r when now - t_last >= min(5 ms, srtt/4)
  ```

- *3. paper:* §11.2 row
- *4. derivation:* 5 ms a resource bound (CPU), SRTT/4 declared
- *5. measured in regime?:* staleness cost not measured; gauge rce= exists
- *6. clamp bind:* 5 ms
- *7. inputs honest?:* srtt = E01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: rate_cadence_is_one_period_stale_and_bounded; r ~ 0 so staleness is moot on L1. Ledger wave 2026-12-01 (clocks review): its srtt input is E01 (row inputs), now listed as an edge; cosmetic while the verdict is OK
- *10. fix class, priority:* none; **P3**, rank 81; depends on E01
- *flags:* measured partial, gauge yes

#### R09

**generation repair floor 0.15 / 0.20 (opt-in seat)** (removed (untangle D1): the generation stack is deleted; code kept at tag archive/generation-seat)

- *1. location:* archive/generation-seat:net/sender_policy.rs gen_repair_floor; net/emit_source.rs
- *2. formula (code):* 

  ```text
  r = max(r_law, r_gen) on the generation seat (emit_source.rs:743-744) ; r_gen = RWM_GEN_R or (0.15 systematic | 0.20 coded), clamp [0,2]
  ```

- *3. paper:* §11.2, §11.3 'r* to the generation encoder'
- *4. derivation:* none (a constant prior where r(beta) is derived)
- *5. measured in regime?:* not measured
- *6. clamp bind:* [0,2]
- *7. inputs honest?:* none
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, DIVERGENT**: Deleted with the generation stack (untangle D1; its bounding test went with it); the seat had no disposition. Ledger wave 2026-12-01 (R review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (R review): the formula lacked the max with the law's r
- *10. fix class, priority:* decide the seat (§3.2); **P3**, rank 66
- *flags:* measured no, gauge no


### Area: recovery

#### R10

**dead-path horizon DEAD_PATH_TIMEOUT (leg liveness)** (default, every cell, every path count (N = 1 included))

- *1. location:* net/mod.rs:500 DEAD_PATH_TIMEOUT = 6 s; checked on the 2 s report tick (net/tasks/report.rs report_tick_tx, Scheduler::check_dead_paths scheduler/mod.rs); revival only by an arrival (touch_path_at scheduler/mod.rs:396); reports and pings only on live paths
- *2. formula (code):* 

  ```text
  live_i <=> t - a_i <= 6 s at report ticks (a_i = latest arrival on leg i) ; no re-dial ; store ceiling counts live legs (max(n_live, 1) * knee)
  ```

- *3. paper:* §5.12 Leg liveness (rule block with provenance; H_dead marked not derived) and §11.2 rows 'death horizon H_dead' and 'live-leg clamp max(n_live, 1)'; §5.1's bullet now reads 'no arrival, data or control, for H_dead'. Rejoin is §11.3 row 'leg rejoin' (designed, not built; ADR-0085 Proposed)
- *4. derivation:* none. leg-liveness.md §4.1: an eps-bounded H_dead = PTO*(2^m - 1), m = ceil((ln eps/ln(1 - p_bg) + 1 - w)/2), exists below quinn's 30 s idle close only for short loss runs (0.7-24 s at a per-skb run of 2); at the sim's per-datagram run of 6.3 none does
- *5. measured in regime?:* sim c8 round 2: 40 of 996 static rows lose leg 0 at the 6 s horizon after a ProbeRtt-floor loss run, 26 never return (sim-c8-honest-inputs.md §6.6, leg-liveness.md §2-3). That death chain is a simulator artifact: the sim's 1 ms clock caps quinn's per-packet b-hat at ~10 Mbit/s, so the ProbeRtt window is 4-6 datagrams (quinn-bhat.md; VM: 0 leg deaths in 474 stock-quinn c8 rows); VM windows are 256-729 datagrams and the chain is essentially absent. The constant still decides every real outage: a one-way outage > 30 s loses the leg on any network (F1-F3)
- *6. clamp bind:* max(n_live, 1) in the store ceiling: binds when every leg is dead; no gauge (paper §11.2 'live-leg clamp'; owed: report ticks with n_live = 0, in [LIVE] with the rejoin seams, leg-rejoin-owner-loop.md §7 commit 3)
- *7. inputs honest?:* a_i: honest arrival stamps; the death propagates to the peer because a dead-marking end withdraws its reports (F1)
- *8. NO-MODE-SWITCH:* none (no delta, rho or hint input)
- *9. verdict:* **UNDERIVED**: leg-liveness.md (branch leg-redial): the 6 s constant has no provenance; a blocked sender's evidence grows as log tau, so survival falls as tau^(2 ln(1-p_bg)/ln 2); re-dial, not a horizon, bounds a false death's cost. Roadmap rec-defect-leg-no-redial
- *10. fix class, priority:* re-dial plus revival plus session binding first (leg-liveness.md §8, ADR-0085 Proposed); H_dead itself after its inputs are measured; **P1**, rank 88
- *flags:* measured partial, gauge no


### Area: span

#### S01

**span deadline D** (default (feeds A*); the shed at rho < 1 that also read it is deleted (ADR-0098 change (b)))

- *1. location:* net/shed.rs:31 shed_deadline_us; net/emit_source.rs:615-634 (rtprop := est.rtt() :615)
- *2. formula (code):* 

  ```text
  D = min(b*rtt, 2*rtt), rtt = est.rtt() of the worst-eps path
  ```

- *3. paper:* A.4 line 2, §5.3: min(b*RTprop, 2*RTprop). DIVERGENT input (§11.3 row 1)
- *4. derivation:* §5.3 (declared via b)
- *5. measured in regime?:* not measured; refreshed only on a taper-cache miss (S07)
- *6. clamp bind:* b capped at 2
- *7. inputs honest?:* DISHONEST: an EWMA of E01 named rtprop (§44 item 3)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DIVERGENT, DISHONEST-INPUT**: bounded by span_deadline_reads_the_ewma_rtt_not_rtprop; reads the dwell-inclusive EWMA, not RTprop. Ledger wave 2026-12-01 (S review): loc lines refreshed on main 0c33af95
- *10. fix class, priority:* input (read RTprop from a wire clock); **P2**, rank 30; depends on E01, E03
- *flags:* measured no, gauge yes

#### S02

**span width A*** (default (trailing repair span))

- *1. location:* net/emit_source.rs:621-622
- *2. formula (code):* 

  ```text
  A* = clamp(ceil(rate_sym*D), 1, window_size)
  ```

- *3. paper:* A.4 line 3, §5.3; same shape
- *4. derivation:* §5.3
- *5. measured in regime?:* not measured; acts only through repairs (r ~ 0 on L1)
- *6. clamp bind:* [1, W]: [SPAN] a_star= gauge, no bind fraction
- *7. inputs honest?:* D from S01, rate from E12
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: inherits S01's dwell-inclusive D. Ledger wave 2026-12-01 (S review): loc lines refreshed on main 0c33af95
- *10. fix class, priority:* follows S01; **P3**, rank 52; depends on S01, E12
- *flags:* measured no, gauge partial

#### S03

**trailing offset Delta** (default (trailing repair span))

- *1. location:* net/emit_source.rs:623-625; jitter control/estimator.rs:550 (RFC 3550, receiver arrivals)
- *2. formula (code):* 

  ```text
  Delta = clamp(ceil(rate_sym*jitter), 1, 64)
  ```

- *3. paper:* A.4, §5.3, §11.2 'Delta cap 64'
- *4. derivation:* floor 1 structural; 64 none
- *5. measured in regime?:* yes (status "The two K4 input checks, post hoc", 2026-11-19): `[SPAN] delta=Some(1)` on every line of §51 block E, §60, §61 (c3, 5 ms forward netem jitter), §62, §63, §65
- *6. clamp bind:* floor 1 binds on every measured line; 64: no gauge
- *7. inputs honest?:* **no**: the sender reads its own endpoint's receive-side arrival jitter (the reverse direction, `Scheduler::sync_rx` mirror), 0 on one-way runs; the peer-reported forward jitter (`WindowAck.jitter_us`) reaches only the monitor stat
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, DISHONEST-INPUT, PINNED(floor 1)**: the 64 has no provenance and no bind gauge (§11.2). **DISHONEST-INPUT, PINNED(floor 1)**: wrong-direction jitter, so Δ sits at its floor on every measured run; the pinned-law check (tools/l1/pinned_law_check.py) reads delta mode 1 on 1.000 of ticks at all seven seats (§51 block 51 c2/c8 arms and block E). Ledger wave 2026-12-01 (S review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (S review): fix class re-scoped as blind in L1 and blind to cross-path skew; the cap 64 can never bind on one FIFO path, so it has no regime in L1
- *10. fix class, priority:* input fix (read the peer-reported forward jitter) + gauge (print J). S review: that fix would be inert in L1, not harmful: on one FIFO path an arrival gap cannot be negative, so lambda*J <= 2 in the mean and ceil(rate*J) stays at a few symbols, and a per-path J cannot see the cross-path skew, the only lateness at N = 2; **P3**, rank 53
- *flags:* measured yes, gauge no


### Area: shed

#### S04

**shed budget** (none on main once rho-seat-delete merges: deleted with the rho < 1 seat (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* removed: shed_budget_frac (net/emit_source.rs) and shed_allowed (net/shed.rs) went with the shed (ADR-0098 change (b), rho-seat-delete)
- *2. formula (code):* 

  ```text
  shed iff age > D and shed_total + 1 <= eps*(1 - P_fec(r, eps, A*, sigma2))*src_total
  ```

- *3. paper:* A.4, §5.6. Stale: §5.6 was rewritten by ADR-0084 (budget = the declared 1 - rho, R a gauge; fec-arq-model.md:1909-1939), a different shape from the engine's eps*(1 - P_fec)*src_total, which also inherits R03's cut
- *4. derivation:* §5.6
- *5. measured in regime?:* crown spot only (Realtime, §2 row)
- *6. clamp bind:* [0,1]
- *7. inputs honest?:* eps = E06, D = S01 (dwell), A* = S02; cached with the taper cache (S07)
- *8. NO-MODE-SWITCH:* none: deleted (was armed only at rho < 1)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): deleted, an identity at every preset (the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) byte-identical). Before: budget halves where r* crosses eps/(1-eps) (wasm audit step table, W22). Ledger wave 2026-12-01 (S review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (S review): paper column no longer 'same shape'
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b)); giving up a resend is the delivery price law (paper §3.9, ledger C14); **P2**, rank 31
- *flags:* measured partial, gauge yes

#### S05

**receiver shed hold** (none on main once rho-seat-delete merges: deleted with the rho < 1 seat (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* removed: shed_recv_hold, its REORDER_MIN/MAX_HOLD constants and the evicting reorder buffer it timed (net/shed.rs, net/mod.rs, net/reorder.rs) went with the rho < 1 seat (ADR-0098 change (b), rho-seat-delete)
- *2. formula (code):* 

  ```text
  H_hold = srtt/2 if shed_on and given_up < eps_recv*frontier else clamp(4*srtt, 60, 300 ms) ; srtt = max over live of the sender-published srtt
  ```

- *3. paper:* §5.6, §11.3 row 2: model b(delta)*SRTT, engine hard-codes 1/2; §11.2 receiver hold row
- *4. derivation:* 60, 300 and 4 unprovenanced; 1/2 equals b(Realtime) by seat, not by evaluation
- *5. measured in regime?:* measured (VM batch 1, docs/l1-raw/vmb1/slowleg-measure.md §5; stages A and R1, one-way Bulk/Realtime rows at rho = 1): c2 floor_frac = 1.0000 on 56 of 60 rows (hold 60 ms; the other 4 frozen in the interior at 61.6-86.4 ms), c8 interior_frac = 1.0000 on 30/30 rows (hold 200 ms = 4 x the never-measured 50 ms DEFAULT_SRTT); dial_frac and cap_frac 0 everywhere. The pinned-law check reads floor_frac 1.000 at the s51b c2 seats too. Two-way traffic not reported: the tunnel rows read a measured receiver srtt (128-131 ms, docs/l1-raw/vmb1/tun/qclk-receiver.txt) but carry no [SHEDH] line
- *6. clamp bind:* [60, 300] ms: [SHEDH] floor_frac = 1 at c2 (PINNED); cap never binds
- *7. inputs honest?:* srtt from E10's published view (seed-prone on one-way flows)
- *8. NO-MODE-SWITCH:* none: deleted (was armed only at rho < 1)
- *9. verdict:* **PINNED(c2), DEGENERATE(c8: the 50 ms seed)**: 2026-12-27 (ADR-0098 change (b)): deleted; the measured PINNED(c2) and DEGENERATE(c8) verdicts stay as the record of the removed law (tools/l1/pinned_law_check.py reads the stored [SHEDH] rows), DIVERGENT and UNDERIVED went with it. Deleted, an identity at every preset (the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) byte-identical). Before: bounded by its delta-dial unit test (deleted with the law); three unprovenanced constants. 2026-12-01 (rec-defect-shedh-frozen; slowleg-measure.md §5): the law runs as a constant on every one-way row, mean hold = 4 x the receiver's [QCLK] srtt_us_mean exactly, all-or-nothing fractions over 0.24-0.63 M evaluations per row. PINNED at the 60 ms floor at c2; DEGENERATE at c8, where the input is the constructor seed (E10). Inert at rho = 1: shedding is unarmed and the reliable reorder buffer never expires a hole, so no batch 1 result depends on it. Seat E (block E) stays on the owed list: E10 reads no line there, so the frozen input is not witnessed. Ledger wave 2026-12-01 (S review): seat E is partly read, not unread: [SHEDH] prints on 12 of 12 block E receiver logs (docs/l1-raw/s51e/s51e-session.tgz, dial_frac 0.043-0.154, floor_frac 1.000). What is not read there is the receiver's srtt input (E10's line), which is all that stays owed
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b)); giving up a resend is the delivery price law (paper §3.9, ledger C14); **P2**, rank 32
- *flags:* measured yes, gauge yes


### Area: span

#### S06

**taper copy decision (P_lost)** (none on main: the copy branch was deleted (ADR-0079, a2262a4e); row kept as the record)

- *1. location:* removed: net/emit_source.rs:755-760 now codes every proactive slot (ADR-0079); p_lost stays at raptorpath-math/src/lib.rs:64 with no engine reader
- *2. formula (code):* 

  ```text
  copies per proactive slot = 0 at every delta, rho, N (removed law: copy the oldest unacked with probability P = eps/(eps + (1-eps)*Q((age - srtt)/max(0.1*srtt, 1 ms))))
  ```

- *3. paper:* A.2 P_lost, §3.2-3.3; §11.3 P_lost row
- *4. derivation:* §3.2; rttvar stand-in E09
- *5. measured in regime?:* copy-era binaries only (before ADR-0079): measured waste is zero; why it never fires is undecided (§11.2 taper row). It does fire on the paced Realtime rows of status §51 block E (ρ < 1, r ≈ 0.23–0.41): `plost` = `taper` = 10 197 on PM s42 r1, about a tenth of the debt slots (status "The two K4 input checks, post hoc") **Unpaced too** (status §51 block 51 Result, 2026-11-19, evidence pending a verdict): `plost=` = `taper=` > 0 on every row above Bulk in both cells, at ρ = 1. Copies are about 64 % of proactive slots at c2 (taper 0.126 against cod 0.072 per source at Auto) and nearly all of them at c8 (0.238 against 0.0039 above the margin). The "never fires" reading is withdrawn for these cells; the verdict moves with `rate-c8-frontier-recopy`.
- *6. clamp bind:* [0,1]
- *7. inputs honest?:* none on main (the removed law read srtt = E01 of the worst-eps path and rttvar = 0.1*srtt)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: status §51 block 51, the copy diagnosis (2026-11-19). The earlier DEGENERATE(L1: never fires) is withdrawn: at ρ = 1 the decision fires on every row above Bulk in both cells of the off-Bulk sweep. Formula against its sentence: the paper's P_lost is the posterior that a symbol sent once is still missing, and assumes a spread of ages in the buffer (§3.2). The code evaluates it on one seq only, `retransmit_buffer.first()`, the cumulative-ack blocker, on its ORIGINAL send age, on every debt slot. A copy re-stamps nothing, writes no `nack_retx_at` and is not conditioned on copies in flight, so between two cumulative advances every slot copies the same seq. Measured: copies are 4–7× true wire losses, at least about 70 % land below the receiver's decode floor, and the NACK path already resends each loss about once. At c8 the blocker's age (5–7 s) pins P_lost at about 1, so no proactive coded symbol is sent on two paths at any δ. An honest E01 makes it worse (an earlier knee); E09 cannot matter at that age. So E01 / E09 are inputs, not the cause. Ledger wave 2026-12-01 (S review): **dead on main.** ADR-0079 deleted the copy branch (a2262a4e); every proactive slot is coded (emit_source.rs:755-760) and paper §3.2 records the removed law. The PINNED, UNDERIVED and DISHONEST-INPUT tags described that law and are withdrawn; OK now means the shipped constant (no copies). Witness: taper=0, plost=0 and pslot>0 at row end on 24/24 S2 rows of VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; all Auto; post hoc). Rank and priority are left for the owner. Closed by deletion (model-delete-dead-laws, cfcb1ddd): the stale emit_source.rs header paragraph about the shed decision inside the P_lost retransmit branch is removed; no code reads p_lost on the engine side
- *10. fix class, priority:* done: deleted on main (ADR-0079, a2262a4e); bounded by tests/s06_no_copy.rs and tests/sim_s06_nack.rs; **P2**, rank 33
- *flags:* measured yes, gauge yes

#### S07

**taper-cache staleness 50 ms** (default, rho = 1)

- *1. location:* net/emit_source.rs:51 TAPER_CACHE_MAX_AGE_US; net/emit_burst.rs:38 taper_recompute_due
- *2. formula (code):* 

  ```text
  recompute iff !batching or !cached or syms >= burst bound or age > 50 ms
  ```

- *3. paper:* §11.2 row
- *4. derivation:* none
- *5. measured in regime?:* shipped inside the measured EB0 arm (§8); no refresh-cause tally
- *6. clamp bind:* 50 ms: no gauge
- *7. inputs honest?:* n/a. Note: D and the shed budget are cached with it, and the NACK path reads the cached values
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: no derivation, no gauge (§11.2)
- *10. fix class, priority:* gauge; **P3**, rank 54
- *flags:* measured partial, gauge no


### Area: emission

#### S08

**Realtime duplicate source send** (none on main: the duplicate send was deleted (rate-hint-dup-send, 2026-12-16); row kept as the record)

- *1. location:* removed: the Realtime duplicate send in net/emit_source.rs and Scheduler::redundant_source_path (rate-hint-dup-send, 2026-12-16)
- *2. formula (code):* 

  ```text
  copies per source symbol = 0 at every delta, rho, N (removed law: at Realtime send each source symbol a second time on the cheapest other active path)
  ```

- *3. paper:* §11.1 q13; §3.3
- *4. derivation:* none (a redundancy decision priced by nothing)
- *5. measured in regime?:* crown spot only **c8, ρ = 1** (status §51 block 51 Result, finding 2, evidence pending a verdict): the duplicate fills the slow leg (p1: 687–1 703 source placements against 272k–591k handoffs), drives it to loss 0.55 or RTT 2.2 s, and pins the min-over-legs spare at 0.000–0.002, so granted rr falls from about 0.03 to 0.001–0.005 once p1 in-flight passes 9 000. T2 Realtime FAILs in both cells.
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: §3.3 row 1; no test, no gauge. Ledger wave 2026-12-01 (S review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (S review): 'every source symbol twice' overstates what ships: the copy goes out only while another path shows available() > 0 on today's in-flight count (E15)
- *10. fix class, priority:* done: deleted on branch retire-dup-send (owner decision 2026-12-16); bounded by tests/hint_deny_list.rs; **P2**, rank 34
- *flags:* measured no, gauge no

#### S09

**symbol packing and emission-batching scope (turn_quantum, pack_hold_us, emit_batch_on)** (default at every configuration: the batching scope bit (emit_batch_on = reliable) is deleted with the rho < 1 seat (ADR-0098 change (b)), so batching is always on; the hint key is retired on branch brake-dial)

- *1. location:* net/emit_burst.rs:52 turn_quantum; :64 pack_hold_us (the scope field emit_batch_on in net/sender_policy.rs was removed by ADR-0098 change (b))
- *2. formula (code):* 

  ```text
  n_turn = round(64^(1 - phi)), tau_pack = phi * 1 ms, phi = clamp(-log2 b(delta), 0, 1) (the hint key retired, turn-brake-dial.md); batching on at every configuration
  ```

- *3. paper:* §3.3 rows 2 and 5; §11.2 use_packing row
- *4. derivation:* none (declared corner)
- *5. measured in regime?:* not measured at Realtime
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the reliable bool is deleted (ADR-0098 change (b)); the turn and the hold follow the dial
- *9. verdict:* **UNDERIVED**: 2026-12-27 (ADR-0098 change (b)): the MODE-SWITCH verdict is retired with the reliable bool (batching was on at every preset, so identity on the sim preset traces); UNDERIVED stays for 64 and 1 ms. Before: §3.3 rows 2 and 5; the batching echo prints 'out of scope' at rho < 1 and Realtime. ADR-0084 Amendment 1 item C5: after the flag leaves, the reliable conjunct reads the mid-stack scaffolding bit rho1_debt (rho >= 1) until its option-B rewrite, counted by tests/rho_deny_list.rs and no bound was ever built
- *10. fix class, priority:* law (a continuous packing/batching quantum) or owner call; **P2**, rank 35
- *flags:* measured no, gauge yes


### Area: span

#### S10

**proactive repair emission (taper density and TaperBudget accrual)** (default: how r reaches the wire (the RWM_TAPER_R=0 per-ack-cycle arm was removed in untangle U6))

- *1. location:* control/fec_rate.rs:713 TaperBudget::accrue (TaperFunction :633); single production call net/emit_source.rs:580-592 (rate = flat_rate = window_rate.min(spare), and the same spare)
- *2. formula (code):* 

  ```text
  owed <- min(owed + r, max(r*W, 1)) ; grant = min(owed, max(r*shape(t mod W), r), spare, 1) , shape(t) = W*p_bg*(1-p_bg)^t/(1-(1-p_bg)^W) ; owed -= grant
  ```

- *3. paper:* A.2 prints the raw density tau(t) = r*p_bg*(1-p_bg)^t (TaperFunction), the superseded per-ack-cycle emitter; §3.3 'Taper budget' says only 'banks owed += r per source symbol'. The grant expression is in the code doc comment, not the paper
- *4. derivation:* doc comment argues conservation (sum of grants <= sum of rates up to the one-window expiry); p_bg default 0.5 and the [0.01,1] clamp unprovenanced
- *5. measured in regime?:* off Bulk r is live and the grant passes it through: owed = 0.00 on 5 595 of 5 595 [SPAN] lines, pslot > 0 on 24/24 S2 rows (VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; Auto; S1 and S2 arms, 48 rows, ticks at t >= 2 s; post hoc))
- *6. clamp bind:* spare and the 1.0-per-source cap: no gauge
- *7. inputs honest?:* r from R01, p_bg from E08, spare from K04 (inflated cwnd)
- *8. NO-MODE-SWITCH:* none (the RWM_TAPER_R experiment gate was removed in untangle U6)
- *9. verdict:* **DIVERGENT, DEGENERATE(as wired)**: A.2's formula is the emitter §3.3 says was fixed; the shipped grant law appears only in code **Evidence** (status §51 block 51 Result, Addendum 3, 2026-11-19; `rate-overprovision` doc): `TaperBudget::accrue` passes the rate straight through, with `owed=0.00` on all 16 843 `[SPAN]` lines, so the emitted rate is min(r, spare). **Reason corrected** (liveness audit, 2026-11-19): it is PINNED at `owed = 0` at every r, not DEGENERATE(r = 0); the emitted rate is min(r, spare).. **2026-12-01 (rate-defect-taper-inert): DEGENERATE(as wired) replaces PINNED(owed = 0 at every r)**: owed = 0 is not a clamp bind. The identity: the call site passes rate = min(window_rate, spare) and the same spare, so after owed += rate the grant is min(owed = rate, max(r*shape, rate) >= rate, spare >= rate, 1) = rate (r <= max_overhead 0.5), and owed returns to 0 for any p_bg and any phase: the taper shape cannot act. K0 on branch pfec-oracle 08bdfa96 (pfec_oracle.rs on that branch; owed (not in the tree): k0_r_zero_and_grant_is_rate, roadmap rate-pfec-oracle; read, not re-run; its commit records K0-K3 passing) asserts grant == rate bit for bit at r 0.0791-0.5 with spare > r; the field reads owed = 0.00 on 16 843 / 16 843 [SPAN] lines and owed mode 0 on 1.000 of ticks at every seat with r > 0. Fix direction: the paper writes the grant law (or deletes the re-timing); it can only act where spare < rate. Ledger wave 2026-12-01 (S review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (S review): 'r ~ 0 on every measured cell' is stale (regime); the accounting is derived in repair-debt-accounting.md (pick S against U pending)
- *10. fix class, priority:* paper (write the grant law on its own line; retire A.2's raw-density line); **P3**, rank 41; depends on R01
- *flags:* measured no, gauge no


### Area: recovery

#### C01

**per-path time threshold 9/8 * max(srtt, ewma)** (default, N >= 2)

- *1. location:* net/recovery_laws.rs:118 mp_time_threshold_split; net/sender_phases.rs:683-748 (mp_clocks = (p.srtt(), est.rtt()))
- *2. formula (code):* 

  ```text
  ripe iff now - t_flight >= max(9/8*max(srtt_i, ewma_i), 10 ms)
  ```

- *3. paper:* A.6 line 1, §7.1; same shape
- *4. derivation:* cited (RFC 9002 §6.1.2; 9/8 is empirical); floor 10 ms (10x kGranularity, §11.2)
- *5. measured in regime?:* c8 measured in regime only from §52 (lever B); p0 threshold ~390 ms (CAND) vs ~215 ms (BASE) on a 10 ms leg (p0-dwell-diag §4); it also fires on stale reports (tt_st 999 BASE, 2 481 CAND, §53)
- *6. clamp bind:* 10 ms floor: pf= gauge on [DIAG]
- *7. inputs honest?:* DISHONEST: srtt and ewma are both E01 copies (dwell-inclusive) and age runs from the original send, so the RFC constant is applied to a coordinate that includes sender dwell (§11.2 thresholds row). status §55 Erratum 1: age and clock share the placement origin, so the echo loop is the right measurand; what stays dishonest is the standing queue inside it (the store defect)
- *8. NO-MODE-SWITCH:* path-count: applies at N >= 2 only; N = 1 runs C04 (a law step at N = 1 -> 2, column-8 note)
- *9. verdict:* **DISHONEST-INPUT**: threshold ~215-390 ms on a 10 ms leg at c8 (p0-dwell-diag §4); RFC 9002 assumes a wire-timed age. Ledger wave 2026-12-01 (C review, clocks review): fix_class and depends_on follow status §55 Erratum 1; the derivation is in perleg-clock-paper.md, not yet in paper §7.1
- *10. fix class, priority:* input: keep the echo clock per leg (status §55 Erratum 1 withdrew the wire clock; perleg-clock-paper.md §2); the loop's size waits on the store fix (F01); **P1**, rank 15; depends on E11, F01
- *flags:* measured yes, gauge yes

#### C02

**packet threshold 3 and the 20-gap report horizon** (default, N >= 2)

- *1. location:* net/recovery_laws.rs:142 MP_PACKET_THRESHOLD = 3, :166 mp_fast_lost; net/mod.rs:225 MAX_NACK_GAPS = 20; net/sack.rs:77 sack_to_gaps truncates to the 20 oldest runs (:83)
- *2. formula (code):* 

  ```text
  lost(s) iff #{delivered seqs on s's original path above s} >= 3 ; a report names only the 20 oldest gap runs
  ```

- *3. paper:* A.6 line 2, §7.1; MAX_NACK_GAPS is not in the paper
- *4. derivation:* 3 cited (RFC 9002 kPacketThreshold); 20 none (a report-size choice)
- *5. measured in regime?:* NOT measured in regime before §52 (§3.10 item 5): under the 20-gap horizon p0 holes reach the law at ~3.5 s age; the channel fires 0-755 times per run on main vs 3.7-6.6 k under lever B. Mean in-order delay at c8 ~5.3 s on main vs ~1.0 s under lever B (§53 Erratum 1); tail 3.95 s vs 0.36 s (§53)
- *6. clamp bind:* the 20-run horizon is a clamp on which holes the law can see: no gauge on main (the snapver branch's horizon test measures it). **The SACK encoding cap binds at c8** (status §51 block 51; evidence pending a verdict): `MAX_SACK_RANGES` = 64, and `[SACKI] ranges/reports` reads 63.7 on c8 HA s42 r1 (1 754 631 / 27 557), 63.0–63.9 on every c8 HA / RM / RP row, against 3.7 at c2 (95 119 / 25 824). So every c8 report is truncated at the cap, and which holes a report can name is set by the cap, not by the loss pattern. That clamp needs its own derivation or a verdict, alongside the 20-run horizon.
- *7. inputs honest?:* fed gap reports; stale reports from the slow return leg feed it false evidence (C03). Evidence D (fix rec-defect-evidence-watermark, branch fix-evidence-membership): the union of every dequeued report's SACK ranges at full extent, folded by membership (net/recovery_laws.rs mp_ingest_evidence, EvidenceFolded) at the dequeue, before the budget gate and coalescing; seqs resent before their first fold are left out. It replaced a positional watermark that sat one seq past the 20th listed gap and never counted a slow-path seq that was a hole when it passed (docs/results/feedback-law-3.md §1.3). The 20-gap horizon still bounds which holes are judged, no longer the evidence; the evidence's reach is the SACK cap (MAX_SACK_RANGES, [SACKI])
- *8. NO-MODE-SWITCH:* N >= 2 only (as C01)
- *9. verdict:* **UNDERIVED, DEGENERATE(c8: the law sees only old holes)**: c8 on main: holes judged at ~3.5 s, tail 3.95 s, in-order delay ~5.3 s; lever B (64-gap) cuts the tail to 0.36 s (§53). Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95
- *10. fix class, priority:* law change needing a battery (lever B horizon), shipped with C03; **P0**, rank 7; depends on F01; ships with C03
- *flags:* measured yes, gauge partial

#### C03

**snapshot-order filter (on main since §54, merge 516dc13a)** (default path (merged at §54, 516dc13a))

- *1. location:* github/snapver-law 8191b3de: net/snapver.rs snapver_judges, snapver_coalesce_keeps, SnapOrder; seam serve_gaps -> take_gap_batch / judged_gaps. Main: last-arrival-wins coalescing net/sender_phases.rs:658-666
- *2. formula (code):* 

  ```text
  judge(R) iff V_snap(R) >= V_snap*, V_snap = (next_expected, received_above) lexicographic, V_snap* = max V_snap over every dequeued batch this run; tail sweep always judged
  ```

- *3. paper:* §7.1 'Snapshot order' and A.6 on the branch (formula-first, symbol table, safety and liveness argued)
- *4. derivation:* complete on the branch: every symbol is a wire field or the gap channel's own fold; no constant
- *5. measured in regime?:* measured at c8 and c1d in §53 as an env arm: stale/rep 0.984-0.997 on the slow leg; under lever B duplicates 4 004 -> 1 291, retransmits/GB 30 661 -> 25 157; c1d 7-16 % stale, lever B's +13 % duplicates not removed. rho < 1 untested
- *6. clamp bind:* none
- *7. inputs honest?:* honest (wire fields)
- *8. NO-MODE-SWITCH:* none: reads no dial, no gate
- *9. verdict:* **OK**: §53 CONFIRMED AND EFFECTIVE at c8; derivation docs/derivations/dup-diag.md on the branch
- *10. fix class, priority:* merge (with C02's horizon, §41c guard first); **P0**, rank 8; ships with C02
- *flags:* measured yes, gauge yes

#### C04

**legacy age gate srtt/2 (the shipped N = 1 recovery law)** (default, every single-path cell (c1s, c2, c3))

- *1. location:* net/recovery_laws.rs:266 legacy_age_ripe; net/sender_phases.rs:962 (the else branch when !(recov_mp && N > 1); the RWM_RECOV_SP arm was removed in untangle U1)
- *2. formula (code):* 

  ```text
  ripe iff now - t_send_original >= srtt_pool/2
  ```

- *3. paper:* §11.2 says it 'runs only when per-path detection is off' and status §3.4 says 'inert at c1'. DIVERGENT: with the per-flight law on (always, on reliable plain-window), it is the law at every N = 1 cell, since the per-path branch needs N > 1
- *4. derivation:* none (pre-RFC; §3.4)
- *5. measured in regime?:* not measured as the N = 1 law. §3.4 calls it inert at c1, which is plausible (a single FIFO path reports a gap about one RTT after the send, so age > srtt/2 and it rarely suppresses) but unread: the mpd_supp_age gauge is not reported for a single-path cell
- *6. clamp bind:* none (10 ms only via the pool fallback)
- *7. inputs honest?:* DISHONEST: srtt_pool = E11 (dwell-inclusive) against an age from the original send
- *8. NO-MODE-SWITCH:* path-count switch: N = 1 runs this, N >= 2 runs C01/C02 (column-8 note; a step at N = 1 -> 2, like the guard ADR-0072 removed from the store). Since rec-resend-same-rules the N = 1 arms also keep the per-seq cooldown (C05) that N >= 2 no longer has: a resend at N = 1 obeys a gate an original does not, the same deviation from the owner's rule (2026-12-08), recorded here as debt
- *9. verdict:* **DIVERGENT, UNDERIVED, DISHONEST-INPUT**: code: sender_phases.rs:898 needs mp_n_paths > 1 and :937 needed RWM_RECOV_SP (off; since removed), so :958 is the N = 1 law; paper §11.2 says it runs only with per-path detection off. Likely inert in effect, never gauged **The N = 1 age gate never suppressed** (liveness audit, 2026-11-19, worker read): the age-suppression counter is 0 on every tick of the 24 c2 rows and the 12 block E rows read, against about 13.5k fires per row. So the shipped N = 1 law is effectively constant true. Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95
- *10. fix class, priority:* paper correction now; law (C01 at N = 1; the RWM_RECOV_SP off arm was removed in untangle U1, tag pre-untangle) with a battery; **P2**, rank 19; depends on E11
- *flags:* measured no, gauge yes

#### C05

**per-sequence retransmit cooldown** (default, every reliable cell (largest at N >= 2))

- *1. location:* net/recovery_laws.rs:317 retx_cooldown_us, :323 cooldown_elapsed; net/sender_phases.rs:713, :879
- *2. formula (code):* 

  ```text
  resend seq only if now - last_retx >= max(srtt_pool, 10 ms)
  ```

- *3. paper:* §7.1 ('once per SRTT'); §11.2 NACK_RETX_COOLDOWN_FLOOR_US row
- *4. derivation:* 'once per SRTT' declared; the 10 ms floor '10x kGranularity by choice', moves W by 6.8x across its range (§3.4)
- *5. measured in regime?:* [QCLK] srtt 257-542 ms at c8 (p0-dwell-diag §4): a retransmit on the 10 ms leg is held ~0.5 s
- *6. clamp bind:* 10 ms floor: mpd_supp_cool counts suppressions, no bind fraction
- *7. inputs honest?:* DISHONEST: E11, the slowest leg's dwell-inclusive clock, applied to every seq
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT, UNDERIVED**: cooldown = 257-542 ms at c8 for seqs whose leg RTT is 10 ms (p0-dwell-diag §4). Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (C review, clocks review): fix_class follows status §55 Erratum 1; the wire clock is withdrawn. rec-resend-same-rules (2026-12-09, sim, legs 40 Mbit at 5 and 25 ms one-way, k's first sends swallowed, rho = 1): under the per-path law the cooldown held a resend on the fast leg 62-81 ms (Auto) and 76-130 ms (Realtime) where the same leg re-detects in 14-24 ms without it; lifting only the packet-threshold exclusion left every send time identical (the cooldown bound first)
- *10. fix class, priority:* retired at N >= 2 by rec-resend-same-rules (branch resend-same-rules): the cooldown no longer gates the per-path law, so a resend is judged by its live flight's time threshold and the m_f packet threshold like an original (paper §7.1). This supersedes the earlier plan (keep one measured session re-keyed per leg, then delete; status §55 Erratum 1), which was the agents' plan, not the owner's. The N = 1 arms keep it: C04 debt; **P1**, rank 14; depends on E11
- *flags:* measured yes, gauge partial

#### C06

**tail-sweep timeout** (default, every reliable cell)

- *1. location:* net/recovery_laws.rs:331 tail_sweep_timeout_us (called net/mod.rs:2806, fire :3033-3036); TAIL_SWEEP_MIN/MAX net/mod.rs:250-251
- *2. formula (code):* 

  ```text
  T_pool = clamp(2*srtt_pool, 25 ms, 100 ms)
  ```

- *3. paper:* A.6 refresh row covers the clamp; §7.1; §11.2 refresh clamp row
- *4. derivation:* none ('undefeated, not derived'; §3.4)
- *5. measured in regime?:* c8: w_us p05 = p95 = 100 000 us on 30/30 rows (§3.10 item 4; p0-dwell-diag §4); earlier 92.4-99.7 % bind was measured on the saturation-filtered set and not re-measured (§3.5 item 5)
- *6. clamp bind:* 100 ms upper: [QCLK] site=sender w_us distribution (no explicit bind counter)
- *7. inputs honest?:* E11 (dwell-inclusive); the clamp hides it
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **PINNED(c2, c8), UNDERIVED, DISHONEST-INPUT**: 100 ms at p05 and p95 on 30/30 c8 rows; 3-8 fires per run (§3.10 item 4). Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (C review): **Meets PINNED at c2 too.** The pinned-law check reads the 100 ms cap latched in 6/6, 4/6 and 6/6 rows at the c2 B / A / R seats (the repo's pinned-law check (tools/l1/pinned_law_check.py on tools/l1/pinned_summary.json, §51 block 51 seats)). '3-8 fires per run' counts fires at c8; the timer itself expires 477-556 times per row at c2 and 504-540 at c8 (sweeps= at row end, VM batch 1 Stage A, docs/l1-raw/vmb1/sa-diag-ld.tgz, 30 rows per cell, post hoc). The C review also reads the 25 ms floor on 9/9 plan 68r LR rows (outside the seats; not re-read here). The tag is not added in this change: it makes the matching OWED lines of tools/l1/pinned_owed.txt stale, and that file is edited with the tag
- *10. fix class, priority:* law (derive from self-heal lateness F_late, §11.2) after E11; **P2**, rank 20; depends on E11
- *flags:* measured yes, gauge partial

#### C07

**receiver hole refresh (hole_nack_refresh)** (default, every reliable one-way transfer)

- *1. location:* net/recovery_laws.rs:340 hole_nack_refresh; caller net/receiver.rs:738 (reliable only); HOLE_NACK_REFRESH_MIN/MAX net/mod.rs:241-242
- *2. formula (code):* 

  ```text
  refresh = clamp(2*srtt_recv, 25 ms, 100 ms), 100 ms if srtt_recv is None
  ```

- *3. paper:* A.6 line 4, §7.1; same shape
- *4. derivation:* none (§3.4 tail-sweep / refresh clamp row)
- *5. measured in regime?:* c8 B/A: srtt_recv = the 50 ms seed on 12/12 rows, so refresh = 100 ms constant (§3.10 item 6); c2: one latched sample per row puts the output on its 25 ms floor; c8 R: 71-92 ms (2 x the latched srtt) (liveness-audit.md row C07, §51 block 51 seats)
- *6. clamp bind:* [25,100] ms: [QCLK] site=receiver
- *7. inputs honest?:* DEGENERATE: E10 (seed); the seed gives exactly the None fallback
- *8. NO-MODE-SWITCH:* reliable only; rho < 1 uses S05
- *9. verdict:* **DEGENERATE(all one-way cells), UNDERIVED**: a constant 100 ms on every c8 row because its input is the seed (§3.10 item 6). Feeding it the data sender's current app-echo srtt (257-542 ms at c8) would still clamp to 100 ms (DEGENERATE -> PINNED, same output); the output moves only where an honest srtt < 50 ms (c1s, c2 propagation), so it needs E01 first. Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (C review): DEGENERATE holds on every one-way cell (the input is frozen per row), but the constant is 100 ms only at c8 B/A; at c2 it is the 25 ms floor
- *10. fix class, priority:* input (E10 after E01), then derive the cadence; **P1**, rank 13; depends on E10, E01; ships with E10
- *flags:* measured yes, gauge yes

#### C08

**gap-report minimum interval GAP_ACK_MIN_INTERVAL = 2 ms** (default)

- *1. location:* net/mod.rs:236; net/receiver.rs:1959
- *2. formula (code):* 

  ```text
  advertise gaps iff new data above the frontier and >= 2 ms since the last gap report
  ```

- *3. paper:* §7.1 (fec-arq-model.md:2803), §11.2 row
- *4. derivation:* none (a rate limit that is also the hole sampler)
- *5. measured in regime?:* manufactures no holes on a lossless wire (holeclass_reachability.rs)
- *6. clamp bind:* 2 ms: [LATE] sampler_bind
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, PINNED(c2, c8)**: §11.2: 'none yet; it sets the alpha ~ 1 corner'. Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (C review): **Meets PINNED(c2, c8).** [LATE] sampler_bind median 1.000 at the three c2 seats and 0.900 / 0.932 / 0.966 at c8 B / A / R (the repo's pinned-law check (tools/l1/pinned_law_check.py on tools/l1/pinned_summary.json, §51 block 51 seats)), above the 0.5 threshold. Seat E reads 0.984 and stays on the owed list (no scope string maps it for this row); the C review reads 0.0 on 9/9 plan 68r LR rows. The tag is not added in this change: it makes the matching OWED lines of tools/l1/pinned_owed.txt stale, and that file is edited with the tag
- *10. fix class, priority:* paper; **P3**, rank 56
- *flags:* measured partial, gauge yes

#### C09

**NACK repair throttle (NackCongestionState x MAX_NACK_REPAIRS_PER_NACK, per-period nack cap)** (default, every reliable cell)

- *1. location:* net/mod.rs:258-346 NackCongestionState, :227 MAX_NACK_REPAIRS_PER_NACK = 10, :352 IDLE_RECOVERY_FLOOR 0.1, :3270-3337 refresh every 5 ms (inputs net/channel_set.rs:65 nack_congestion_inputs); BudgetAllocator control/fec_rate.rs; enforced net/sender_phases.rs:664, :806
- *2. formula (code):* 

  ```text
  max retransmits per gap report = round(10*m) ; m halves when loss rose >10 %+0.001 AND rtt rose >1 ms for 2 periods, +0.1 when both flat, floor 0.1 when idle ; per-period cap = nack_cap(p_upper at 1 - t_tail)*source_symbols, at least 10
  ```

- *3. paper:* absent: no symbol and no prose (grepped NackCongestion, MAX_NACK_REPAIRS, BudgetAllocator, nack_cap, 'repair budget', 'per NACK', 'per gap report' in fec-arq-model.md); the snapver-law branch's §7.1 text mentions 'a spent repair budget' only as a liveness case
- *4. derivation:* none (thresholds 1.1, 0.001, 1 ms, 2, 0.5, 0.1, 10)
- *5. measured in regime?:* not measured; no gauge of how often the per-report cap or the multiplier binds. The snapver liveness note names 'a spent repair budget drops it' as a live case on main
- *6. clamp bind:* 10 per report; m in [0,1]: [DIAG] gapdrop= (reports dropped whole for a spent budget, sender_phases.rs:664-667) and nbud= (the period budget)
- *7. inputs honest?:* the RTT input is Copa min_rtt of the worst-eps path (E03; net/channel_set.rs:65-70 nack_congestion_inputs), not E01
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: a default-path AIMD heuristic with seven constants and no paper entry. Inference, not measured: at c8 ~1 400 old holes (p0-dwell-diag §2.2) compete for <= 10 retransmits per report. Ledger wave 2026-12-01 (C review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (clocks review): the throttle reads p.copa_min_rtt() of the worst-eps path (channel_set.rs:67), so its clock edge is E03, not E01. Whether the halving branch ever fires on a 10 s minimum is not settled here. Ledger wave 2026-12-01 (C review): the gauges exist: nbud = 0 on 0.020-0.072 (c2) and 0.014-0.130 (c8) of [DIAG] ticks per row, and gapdrop is 0.033-0.088 of gap reports (VM batch 1 Stage A, 30 rows per cell, post hoc). A dropped report costs at most one 5 ms refresh, so these show the budget binding, not starvation
- *10. fix class, priority:* gauge first, then paper or delete; **P1**, rank 16; depends on E03
- *flags:* measured no, gauge yes

#### C10

**reactive repair margin ceil(retx*eps)** (default)

- *1. location:* net/sender_phases.rs:1108-1164
- *2. formula (code):* 

  ```text
  margin = ceil(retransmitted * max_i eps_i) coded repairs per gap report
  ```

- *3. paper:* §11.2 row ('a step, not a law'), §11.3 feedback-leg row
- *4. derivation:* none; the derived replacement is the DoF ledger (§4.13; §39 CONTINUOUS-BUT-CANNOT-HELP-MEASURABLY)
- *5. measured in regime?:* bounded by the r > 0 battery's [RFA] counters. Plan 68r LR (Realtime 36 dgr/s; reg-handoff-gate.md §9.2): Δcod 44-54 per row matches the gap reports (51-53) and served resends (52-55) on the r1 rows, consistent with ceil(retx*eps) rounding eps about 0.001 up to one repair per served gap; the ceil's verdict is listed open there (§9.3), so no tag here
- *6. clamp bind:* budget/window
- *7. inputs honest?:* E06 (max over channel paths)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: bounded by rate_law_feedback_leg_is_the_open_loop_budget
- *10. fix class, priority:* paper (record as declared) or ledger arm; **P3**, rank 57
- *flags:* measured partial, gauge partial

#### C11

**repair debt reduction (debt -= nacked*r)** (default)

- *1. location:* accrual net/emit_source.rs:748 (debt += r per source), emission :751 (while debt >= 1); per report net/sender_phases.rs:1176-1177 (debt -= nacked*r); per ack advance :1332-1333 (debt -= newly_acked*r)
- *2. formula (code):* 

  ```text
  debt += max(r, floors) per source ; debt -= nacked*r per report ; debt -= newly_acked*r per ack
  ```

- *3. paper:* §11.2 row
- *4. derivation:* none ('a proxy'); subsumed by the ledger's a_c (§4.13)
- *5. measured in regime?:* r ~ 0 on the Bulk L1 cells, so debt ~ 0. Off Bulk at low rate (plan 68r cell LR, Realtime at 36 datagrams/s, RTT about 11 ms, rho = 1; BASE, R4 and GATE, 9 rows): [SPAN] debt p50 0.03, max 0.21-0.33, never 1, against rr 0.44-0.47; repairs per source 0.022-0.027
- *6. clamp bind:* floor 0
- *7. inputs honest?:* nacked counts suppressed seqs too
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED, DEGENERATE(r = 0), DEGENERATE(Realtime low rate: one ack advance per source)**: inert while r = 0; bounded by rate_law_feedback_leg_is_the_open_loop_budget. 2026-12-01 (rate-defect-lowrate-cancel; reg-handoff-gate.md §8, §9.2 on sender-queue-law): each source is acked before the next is sent (27.8 ms between sources against 11 ms RTT), so each ack advance cancels exactly the r its source added and the proactive repair law emits nothing over this range (m-bar < 1/r). The 2.4 % sent is reactive repair. Not the gate: all three arms read the same. Fix direction: derive the debt accounting (what an ack advance should cancel) in the paper; the registered LR rule compares accrual with emission after cancellation and cannot pass as worded
- *10. fix class, priority:* with the DoF ledger; **P3**, rank 58; depends on R01
- *flags:* measured no, gauge yes

#### C12

**receiver request law (l*, request_bar, request_m; off)** (removed (untangle U1): switch and arm deleted; code kept at tag pre-untangle)

- *1. location:* pre-untangle: net/late.rs:99 request_bar, request_m (was :135, deleted), :241 pi0, :317-358 l*; net/succ.rs
- *2. formula (code):* 

  ```text
  request iff rho_heal(l) <= c/(1+c), c = delta/0.5 ; m = clamp(ceil(ln2/(-ln pi0)), 1, A*)
  ```

- *3. paper:* A.6 last lines, §7.6
- *4. derivation:* §7.6
- *5. measured in regime?:* refuted on every arm at both duals (receiver-law battery, Track C); pi0 estimator fixed since (§3.1 item 1), not re-run
- *6. clamp bind:* l* capped by (H_s - d)+
- *7. inputs honest?:* pi0 from sender-stamp order
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **OK**: REFUTED-WITH-RECORD on the pre-fix estimator; not re-run
- *10. fix class, priority:* none (off arm; re-run or retire); **P3**, rank 59
- *flags:* measured partial, gauge yes


### Area: model

#### C13

**T_cut give-up horizon (wasm model)** (none on main: find_t_cut and its fields were deleted (cfcb1ddd, model-delete-dead-laws); row kept as the record. The sim call site had gone on 2026-11-14 (c42331e9))

- *1. location:* removed: raptorpath-math find_t_cut, p_recovered_within, compute_buffer_max and the t_cut and buffer_max fields of ThreeVarResult; the wasm export and both pages' JS glue; the former sim site (cut = max(t_cut, 2*RTT)) went with c42331e9
- *2. formula (code):* 

  ```text
  T_cut = min{t in [0, 10W] : 1 - eps(1-P_fec)(1-P_arq(t)) >= rho} (the 2*RTT floor went with the removed call site)
  ```

- *3. paper:* A.3 'rho < 1' line, §4.10
- *4. derivation:* §4.10; the 2*RTT floor and the 10W search cap have none
- *5. measured in regime?:* none on main (no reader). Before c42331e9: at all ten measured rho < 1 points it was the floor or the cap (§3.10 item 1)
- *6. clamp bind:* 10W search cap (no provenance); the 2*RTT floor is gone
- *7. inputs honest?:* uses the TRUE p_bg (agg_q), not an estimate
- *8. NO-MODE-SWITCH:* no reader on main (the steps at non-preset rho* 0.983332 and 0.988175, wasm audit F4, were in the removed site)
- *9. verdict:* **UNDERIVED**: two-valued over its range (§3.10 item 1); no engine caller. Ledger wave 2026-12-01 (C review): **the row's site is gone.** c42331e9 removed the sim's find_t_cut call and its 2*RTT floor; give-up law (ii) took its place (M04). find_t_cut now reaches no decision and no display: the page wrappers return tCut (interactive-visualizer.html:2562-2570) and nothing reads it. PINNED described the removed site and is withdrawn; UNDERIVED stays for the 10W cap. The only test (an ordinal monotone-in-rho check, deleted with the function) was ordinal, not the bounding test CLAUDE.md named. depends_on R03 and ships_with M04 no longer hold. Deleted in cfcb1ddd (model-delete-dead-laws): goldens unchanged, both .mjs gates and test_continuum_one_law_across_the_dial green, the release binary identical (.text and size identical, .rodata 4 bytes: a panic-location line number shifted)
- *10. fix class, priority:* done: deleted on main (cfcb1ddd): find_t_cut, p_recovered_within, compute_buffer_max, the t_cut and buffer_max fields, the wasm export and JS glue, the ordinal test, 63 mutants-baseline lines and the CLAUDE.md sentence. Open: the paper's T_cut text (§3.5, §4.10, §6, A.3) goes with three-knobs L5 (owner pick); **P3**, rank 42
- *flags:* measured no, gauge n/a


### Area: recovery

#### C14

**delivery-price give-up (lambda; resend test after the flight test, WindowFloor)** (branch delivery-price (ADR-0098): every seq that reaches the resend site; decides only at a finite lambda, which no named point has (all lambda = inf))

- *1. location:* raptorpath-core/src/giveup.rs give_up, resend_margin, lambda_star, FlowDelay, Verdicts (re-exported by net/giveup.rs); closed forms raptorpath-math/src/delivery_price.rs mu_of, give_up_ratio, lambda_star_of; site net/sender_phases.rs serve_gaps after the flight test and the nack_path pick
- *2. formula (code):* 

  ```text
  give up s iff sum_f (k_f/n_f)*(1 - mu*delta*(d_f(s) - dbar_f)/dbar_f) < 0, mu = 1/(1+lambda); one flow: d_f(s) > (1 + (1+lambda)/delta)*dbar_f; lambda*(s) = delta*B/A - 1
  ```

- *3. paper:* §3.9; A.2
- *4. derivation:* §3.9: U = ln g - delta ln dbar + lambda ln sigma_dlv, per-packet marginal under the arithmetic mean; resends only (the linearisation's domain)
- *5. measured in regime?:* DEGENERATE on unqueued paths: a first resend lands at RTT_p + gap + o_p', a geometric constant, so the outcome is piecewise constant in lambda with N + 1 bands, lambda_edge = delta*(d_resend/dbar - 1) - 1 (symmetric path at Realtime 99; soak 61.5 and ~180). Inside a band lambda moves only the cut age, and only where a queue or an outage stretches d_f(s). Not measured on a VM
- *6. clamp bind:* none (m unbounded; lambda = inf is mu = 0)
- *7. inputs honest?:* dbar_f: cumulative per-flow mean of first-copy (t_send1 - t_read) + o_hat; o_hat = srtt_measured - RTprop/2 (declared half split, three-knobs Q18; srtt dwell-inclusive, C01 inherited)
- *8. NO-MODE-SWITCH:* none: one formula in mu, no branch on lambda, delta, rho or hint; the delta comparison lives in raptorpath-core (its hint_deny_list law row went with the move), guarded there by the preset +-2 % continuity tests
- *9. verdict:* **DEGENERATE**: docs/results/delivery-price.md §4-5 and lambda-prereqs.md §6 band tables; paper §3.9. Divergences at finite lambda recorded on D06 (t_tail prices a miss as lateness) and D05 (w_bw), one-sided. Model note (2026-12-29): the L0 model took this law from raptorpath-core at viz-lambda scope step 7 (M04 retired), one flow per seq, per-path o_hat in f64 handed to the core as the nearest us (its saturation at 0 bounded as never binding, paper §11.3 one-way row); its band edges are DEGENERATE in the model too, so its finite-lambda cell is the outage row, where d_f(s) stretches. On unqueued stream rows the golden cells resend (almost) nothing at Realtime and Auto, so the model's band-edge test adds the harsh cell (eps 0.20, q 0.1, RTT 100 ms)
- *10. fix class, priority:* not a fix target: inherent to any resend price on a fixed-delay path. Rule 18: no mechanism verdict on lambda from unqueued rows; the Realtime value goes to the owner as a choice of band, read with queued and outage rows ([GIVEUP-L] lambda* per seq; reg-delivery-price); **P2**, rank 94
- *flags:* measured no, gauge yes


### Area: congestion

#### K01

**Copa app-echo cwnd law (queue target, P10 floor, anchor floor and pull)** (default, but the cwnd gates nothing (in-flight brake unarmed); read on main by placement's load term (K05), the saturation filter and spare (K04) and the in-flight leak guard (net/tasks/report.rs:183))

- *1. location:* scheduler/copa.rs:314 queue_target_mult, :1157 queue_floor (P10), :1227-1250 above-target, :1316-1338 update; anchor floor :1483 (0.85*bdp), clamp scheduler/path.rs:1092 clamp_cwnd_with_anchor, ceiling scheduler/path.rs:116 MAX_CWND
- *2. formula (code):* 

  ```text
  above iff (winmin - P10floor) > q(delta)*floor + 2*jitter (m_q = 1 + q(delta), the contract delta) ; c <- 0.92c | 1.5c+1 | c + max(0.25(bdp - c), 2) ; c >= 0.85*bdp
  ```

- *3. paper:* A.7, §8.2; §11.2 row (anchor 0.85/0.25/1.0)
- *4. derivation:* m_q = 1 + q(delta): q cited (RFC 8289 via codel_setpoint_q, paper §6.1), owner decision 10; 0.85 set by one measurement; 0.25, 1.0 untested. The ceiling MAX_CWND = 10 000 has no provenance: added for the first AIMD controller (8857788d, 2026-03-12; its ADR-0009 names a minimum, no maximum), kept by the Copa-lite port, absent from the paper and the §11.2 register (copa-cwnd-maxclamp.md §1)
- *5. measured in regime?:* c8: cwnd 10-20 k vs in-flight 0.1-1 k (p0-dwell-diag §4): inflated by the anchor floor from E03/E04. Per leg, main, LATE (copa-cwnd-maxclamp.md §2, 626 stored VM rows with scw=): c8 Bulk leg 0 at the ceiling on 0.86 [0.39, 0.98] of ticks (48 rows), leg 1 on 0.00; c8 Auto 1.00 / 0.82 (18 rows); c2 Bulk 0.86, c2 Auto 0.89. Whole run (t >= 2 s) rows at or above 0.5: c2 Bulk 42/42, c2 Auto 18/18, c8 Bulk leg 0 44/48, c8 Auto 18/18 and 16/18; at t >= 30 s c2 reads 1.00. Onset: no main row at the ceiling before 10.3 s (first MAX tick c2 Bulk 20.6 s [20.3, 25.8], c8 Bulk leg 0 14.2 s [10.5, 34.1]), after min_rtt leaves its honest first-10-s value (11 ms leg 0) for 191 ms (c2 Bulk) / 118 ms (c8 Bulk leg 0); c2 Bulk is 0 before the onset and 1.00 after it on 42 of 42 rows. c2 holds the ceiling once reached (42 of 42 never leave); c8 Bulk leg 0 does not (46 of 48 rows leave, 33 more than 3 s before the end; 0.90 [0.57, 1.00] at the ceiling after first entry). Not at the ceiling: the short c2 Realtime rows (end at 11.5 s, at the onset; 10 of 36 reach MAX in their last second) and c1s/c1d (72 of 96 rows are 4 s long; max 0.36)
- *6. clamp bind:* [8, 10000], floor 0.85*bdp. Ceiling bind gauge: scw= per path on [DIAG] since c207e000, share computed by copa-cwnd-maxclamp/scan.py (a script, not an engine counter); the pinned-law check's predicate cwnd_max is the sum over legs, so it reads c8 B and A as EX while leg 0 is pinned. Floor bind (W = round(0.85*bdp) below the ceiling, within 1; a lower bound, copa-cwnd-maxclamp/dynamics.py): c2 Bulk 0.36, c2 Auto 0.30, c2 Realtime 0.97, c8 Bulk leg 0 0.26 / leg 1 0.27, c8 Auto 0.20 / 0.28, c1d 0.53 / 0.55, c1s 0.46 of ticks (t >= 2 s, row medians). On main c2 and c8 leg 0 W = min(0.85*bdp, 10000) on 0.92-1.00 of ticks; the update law sets W above the floor on 0.00-0.08. The floor follows bdp, so it is a finding (the anchor, not Copa's delay law, sets the window there), not a PINNED tag
- *7. inputs honest?:* app-echo (E01-class) and bdp from E03 x E04
- *8. NO-MODE-SWITCH:* none: queue_target_mult is m_q = 1 + q(delta) from the contract delta (owner decision 10, rate-hint-queue-target); the hint table 1.08/1.125/1.25 is gone
- *9. verdict:* **UNDERIVED, DISHONEST-INPUT, PINNED(c2, c8)**: cwnd reaches only placement's queue term and the active_paths filter; the hint table is a §3.3 debt. Ledger wave 2026-12-01 (K review): **Meets PINNED(c2).** cwnd = MAX_CWND on 0.591 / 0.698 / 0.759 of ticks at the c2 B / A / R seats (the repo's pinned-law check (tools/l1/pinned_law_check.py on tools/l1/pinned_summary.json, §51 block 51 seats), predicate cwnd_max), above the 0.5 threshold; the K review reads 0.78-0.81 on the 24 bbr48b c2 rows and the pin absorbing (share 1.000 from t = 30 s). c8 R reads 0.787 and stays on the owed list (the scope string covers c8 only as a whole). What lifts c8's cwnd above the anchor floor is open. The tag is not added in this change: it makes the matching OWED lines of tools/l1/pinned_owed.txt stale, and that file is edited with the tag. **Verdict 2026-12-03 (cc-defect-copa-cwnd-maxclamp, copa-cwnd-maxclamp.md): PINNED(c2, c8).** Per leg on 626 stored VM rows with scw= (69a, 69b, 69c1, 69c2, 70a, vmb1; main = BASE binary dd0655d1 or 70a P2048 with no arm env): c8 Bulk leg 0 at MAX_CWND on 0.86 [0.39, 0.98] of LATE ticks, 46 of 48 rows at or above 0.5, 0.65 over the whole run; leg 1 0.00 on 48 of 48; c8 Auto leg 0 1.00, leg 1 0.82 (18 rows); c2 Bulk 0.86 (42), c2 Auto 0.89 (18); not at the ceiling at c1s, c1d or the short c2 Realtime rows. The identity seat (CAND binary, no env) reads the same. This law operates as the constant 10 000 on c8 leg 0 and c2 at Bulk and Auto, and on both c8 legs at Auto. The OWED K01 c8_R line goes with the tag. Cause: every entry into the ceiling on main c2 and c8 rows (221 of 221) has bdp = max_bw*min_rtt at or above 10 000 (E04 12.9x the link, E03 113 ms on a 10 ms leg at c8 Bulk leg 0); the gate arms (min_rtt 15-18 ms, max_bw 6-8x) never bind, bbr_rs alone (no wire queue; min_rtt 75 ms at c8, 190 ms at c2) binds. Before scw= (3 005 older client logs, arms pooled, summed cwnd only): single-leg c2 rows pin from bbr48b on (session medians 0.62-1.00, s51b's long Realtime rows 0.75) and read 0.00 in older eras; two-leg cells have no per-leg reading there. Readers on main: K05's load term keeps I and s but its leg-0 normaliser is the constant (queue term 5.7 ms, 0.09 of E_0 at c8 Bulk; 0.7 ms at c2; 60 ms, 0.46 at c8 Auto); K04's filter and the leak guard are constant (no bind tick has I >= W); the Copa-feed store seat (F04), the Copa pacer, the late brake and the pass-through window read it but none runs on main (gates echo, ANCHOR sent=0 on every main row). K14 reaches the clamp through min_rtt, not through max_bw, whose 1 ms sample floor excludes one packet over a poll gap: removing the wire queue (bbr_rs alone) lowers c8 leg-0 min_rtt from 113 to 75 ms, about a third of its factor (inferred from the arm difference); per row min_rtt / wire srtt is 0.89 [0.23, 1.95], so the two do not track row by row. Re-scoped: store-coupling.md §2.2's queue-term reading and K05's c2/c8 main measurements read the constant; sim-c8-honest-inputs' window arms run where the sim's leg-0 window never pins. Scope: the tag's c2 R and c8 R seats rest on the pinned-law check's s51b readings (0.759, 0.787; a sum over legs); the scw= rows hold no c8 Realtime cell and only short, unloaded c2 Realtime rows (0.00) Revised 2026-12-03 after review: c8 Bulk leg 0 is not absorbing (46 of 48 rows leave the ceiling; exits land on one x0.92 step or the floor, 7 174 lowest); the counterfactual's 2.6 k was a median of row medians (per tick 7.5 k, a 1.3x margin); the floor's bind is measured (clamp field); the onset is in regime; the window gates on 0.01 [0.00, 0.06] of c8 Bulk leg-0 ticks off the ceiling, never on c2 (copa-cwnd-maxclamp.md §0, §2, §3, dynamics.out)
- *10. fix class, priority:* delete or reduce (§44 item 4: a controller that supplies one denominator), and input (E03, E04). Not the ceiling: unclamped, the floor asks for 12-54 k, so lifting MAX_CWND makes the window larger. With either input nominal no main c2 or c8 LATE tick's floor reaches 10 000, but per tick it reaches 7.5 k (min_rtt nominal, c8 Auto leg 0; max_bw nominal 3.4 k), a 1.3x margin; at c1s max_bw nominal alone does not suffice (679 of 3 802 ticks); this holds for the anchor route on 50 s rows, and whether Copa's +2 probe walks an honest-anchored window to the ceiling on longer runs is untested (copa-cwnd-maxclamp.md §3). E03 has one untested candidate left (bbr_rs m-hat; quinn's rtt.min() struck by K16). Readers: K05 drops W (place-load-law.md), K04 follows its gate predicate; **P3**, rank 47; depends on E03, E04
- *flags:* measured yes, gauge partial

#### K02

**Copa delta off the wire signal (constant 0.5)** (removed (untangle D2): the wire option and with it CopaState's delta field are deleted; the cwnd law reads no delta; the hint to delta map stays (hint_delta_price))

- *1. location:* pre-untangle: scheduler/copa.rs:611 delta (the field and copa_delta_for_hint, deleted in untangle D2); scheduler/copa.rs hint_delta_price
- *2. formula (code):* 

  ```text
  delta_copa = 0.5 at every hint unless RWM_COPA_WIRE (the field is gone; COPA_DELTA / zeta(hint) is the one map)
  ```

- *3. paper:* A.7 / §8.2: delta(hint); §11.3 Copa price row
- *4. derivation:* n/a
- *5. measured in regime?:* inert by default
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none (the experiment gate was removed in untangle D2)
- *9. verdict:* **DIVERGENT**: the hint to delta map is pinned by hint_delta_price_is_the_paper_map; the constant-0.5 field it used to bound is deleted (untangle D2)
- *10. fix class, priority:* follows K01; **P3**, rank 48; depends on K01
- *flags:* measured no, gauge yes

#### K03

**Copa wire-mode law and TCP-compete mode (opt-in)** (removed (untangle D2): switches and arms deleted; code kept at tag pre-untangle)

- *1. location:* pre-untangle: scheduler/copa.rs (wire_dq_secs, wire_above_target, wire_update_cwnd velocity and coupling cap, compete_update; deleted in untangle D2)
- *2. formula (code):* 

  ```text
  above iff cwnd*delta*dq > srtt ; step = max(v/delta, 1) ; cwnd <= bdp + 2/delta ; compete: 1/delta AIMD on quinn congestion events
  ```

- *3. paper:* A.7, §8.2
- *4. derivation:* cited (Copa, Arun & Balakrishnan 2018)
- *5. measured in regime?:* not on any default path
- *6. clamp bind:* velocity cap delta*10000; coupling cap: no gauges
- *7. inputs honest?:* quinn wire srtt (E05) smoothed again
- *8. NO-MODE-SWITCH:* MODE-SWITCH(live, opt-in): compete mode (§3.3 row 4)
- *9. verdict:* **MODE-SWITCH(live)**: §3.3 row 4; the anchor floor is applied after the coupling cap, so the floor can exceed the cap
- *10. fix class, priority:* delete with K01 or keep as arm; **P3**, rank 49
- *flags:* measured no, gauge partial


### Area: placement

#### K04

**spare capacity and the active_paths saturation filter** (default repair cap; not the placement set: Scheduler::spare_capacity filters on p.active only (scheduler/mod.rs:568-573) and place_symbol prices every live leg; the available() > 0 filter runs only in the best-path picks (the rho < 1 seat, G01), S08's redundant_source_path and two readers of active_paths() (diag.rs:532, sender_phases.rs:173))

- *1. location:* scheduler/path.rs:467 spare_capacity; scheduler/mod.rs:108 Scheduler::spare_capacity (min over active legs), :226 active_paths; read net/emit_source.rs:574-580 (flat_rate = window_rate.min(spare))
- *2. formula (code):* 

  ```text
  spare_i = (cwnd_i - inflight_i)/inflight_i ; active iff cwnd_i > inflight_i
  ```

- *3. paper:* §5.7, §11.3 path-set rows
- *4. derivation:* declared
- *5. measured in regime?:* np_act = 2 on nearly every pinned c8 tick: the filter almost never excludes a leg (p0-dwell-diag §4)
- *6. clamp bind:* n/a
- *7. inputs honest?:* Copa cwnd inflated by the anchor floor (K01), so 'saturated' rarely fires; in-flight expiry max(4*srtt, 250 ms) on E02
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT, DEGENERATE(paced c2)**: cwnd 10-20 k against in-flight 0.1-1 k at c8 (p0-dwell-diag §4). **DEGENERATE(paced c2)** (status §51 block E Result, 2026-11-19): as the repair cap (flat_rate = min(window_rate, spare)) it never binds at either paced load (φ = 0 over 1 105 LATE windows each at 700 sym/s and 35 Mbit) and binds 96 % on the overdriven row, where the cwnd it reads is not enforced (τ_x 0.81 / 0.89). A saturation switch, not a headroom law (MEASUREMENT DISCIPLINE 18). **Binds at c8 named Realtime** (status §51 block 51 Result, evidence pending a verdict with `rate-spare-clamp-verdict`): the min-over-legs spare is pinned near 0 on 81–99 % of both-legs-at-MAX ticks on every HR row, through S08's in-flight charge. It is the first measured regime where it binds.. **Verdict 2026-12-01 (rate-spare-clamp-verdict):** DEGENERATE as a headroom law over its measured range: on the two rows that are not overdriven (block E PL, PM: phi = 0.0000 over 1 105 LATE windows each, class SLACK, as registered) it never binds; on the overdriven U row it binds 0.960 against a cwnd that nothing enforces (tau_x 0.81 / 0.89). A saturation switch, not the paper's 'stop repair where there is no spare capacity'. The c8 named-Realtime bind stays evidence, not PINNED: the per-leg cwnd is not printed, so the bracket is MISSING there. Inputs: E15 (in-flight under-reads) and K01 (cwnd at MAX_CWND). Fix direction: the gate's predicate (sender-queue-law.md §2.6, spare_i from B_i against beta_i), whose own bind onset is measured between 75 and 80 % offered load on its tree (reg-handoff-gate.md §8 PC 70 %: 0.018; §13 P7 75 %: 0.041, P8 80 %: 0.18; 0.99 saturated): those numbers are the gate predicate's, not this clamp's. Ledger wave 2026-12-01 (K review): reach corrected (half right before). The fix direction above (spare_i from B_i against beta_i) is the window form that paper §6.8 revision 4 withdrew; the proposed clamp now reads how the producer's last turn for the path ended (fec-arq-model.md §6.8) Rule 18 (2026-12-03, copa-cwnd-maxclamp.md §4 item 2): on c2 and c8 main rows the filter reads a W pinned at MAX_CWND on leg 0 (K01 PINNED(c2, c8)), so it is constant there (no bind tick has I >= W); its readings on those cells measure the clamp, not the gate predicate
- *10. fix class, priority:* law change with its own derivation (the gate predicate); follows K01 and E15; **P3**, rank 50; depends on K01, E15
- *flags:* measured yes, gauge yes

#### K05

**placement cost (place_costs)** (default)

- *1. location:* scheduler/place.rs:321 place_costs; E_i scheduler/path.rs:441; cold r = 10.0 place.rs:347; ref floor place.rs:38
- *2. formula (code):* 

  ```text
  c_i = E_i/ref + w_bw*r_i + div_i , E_i = (I_i/W_i)*s_i + (0.5 + eps_i)*wire_i , r_i = eps/(1-eps) (10.0 when infinite)
  ```

- *3. paper:* §5.7 matches the code (its '(E_i - min(S, 9/8*srtt_i))+' with S = 0 is E_i). A.4's E_i line is stale: 'srtt_i/2 + eps_i*srtt_i' (the pre-ADR-0073 echo price) where the code prices (0.5+eps_i)*wire_i. DIVERGENT paper text (appendix only)
- *4. derivation:* base term derived (ADR-0073 wire price); 10.0 and the 50 ms cold seed unprovenanced (§11.2)
- *5. measured in regime?:* Track A battery: INERT-AS-DERIVED on latency; §41/§41b wire price cured the idle-leg lock-out
- *6. clamp bind:* 10.0 cold r: [ETA] cold_r = 0 on 31 807 lines (§11.2). The 10.0 is unreachable from loss: eps-hat is an EWMA of batch fractions <= 1 (estimator.rs:351) and stops at 0.9999999999999994, so r = eps/(1 - eps) is never infinite (place.rs:343-347) and the live burden is unbounded
- *7. inputs honest?:* DISHONEST: I_i/W_i reads E15 (about 0 at c2: 33-37 against W 10 000) and wire_i (E05) cannot see quinn's queue (K11); s_i = E02
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DIVERGENT, UNDERIVED, DISHONEST-INPUT**: place_costs_match_the_pinned_wired_table pins the code; A.4's c_i and E_i lines describe superseded forms. 2026-12-01 (model-defect-placement-blind; sender-queue-law.md (branch sender-queue-law 69c0cee5) §1.2, §2.7): the price reads the wire RTT and a near-zero I/W, so it cannot see datagrams waiting in quinn's queue. Measured at c8 under bbr_rs (CAND, 12 rows): leg 1 runs at line rate, leg 1's wire RTT falls 250 -> 90 ms while its queue rises to about 0.5 s, so the price falls where the delay rose; bursts from the store-cap steps wait 0.24-0.49 s there. Under quinn BBR (BASE) the same bursts sit on the link, where the wire RTT (246-284 ms) does price them. Fix direction: I_i/W_i -> B_i/beta_i under the gate. Ledger wave 2026-12-01 (K review): depends_on extended (s_i = E02, W from K01, the queue in K11); the dead-leg clamp is dead code (clamp line) Rule 18 (2026-12-03, copa-cwnd-maxclamp.md §4 item 1, §6): on c2 and c8 main rows leg 0's I/W divides by the constant 10 000 (K01 PINNED(c2, c8)); the queue term is small (5.7 ms, 0.09 of E_0 at c8 Bulk) because W is the clamp, so results measured there read the clamp, not placement's load law
- *10. fix class, priority:* paper (A.4 lines), then derive the cold price; **P2**, rank 36; depends on E15, E02, K01, K11
- *flags:* measured yes, gauge yes

#### K06

**placement temperature T_p = 0.15** (default)

- *1. location:* scheduler/place.rs:18 PLACE_TEMPERATURE, :160 softmax; ref = place_ref_srtt :234-246 (min over active legs of the echo srtt, floored 1 ms), shared with the temperature by design (:204-206); sigma-hat_e = net/eta.rs sig_us (tau-lag dispersion of e = rtt - (eta_rel + RTprop/2) at lag tau = RTprop); removed derived arm archive/RWM_PLACE_T_DERIVED place.rs:158-200
- *2. formula (code):* 

  ```text
  P_i proportional to exp(-(c_i - min c)/0.15)
  ```

- *3. paper:* A.4, §5.7, §11.2
- *4. derivation:* none: the argmax of a four-point sweep whose verdict failed; derived form (sqrt6/pi)*sigma_e/ref exists (removed arm)
- *5. measured in regime?:* law route (sig_us / min_i [DIAG] rtt=, tools/l1/eta_s4.py at tools-hygiene 77a83837; reported by the coordinator, per row, not re-run here): stored c2 / c8 rows sigma/ref median 0.048 / 0.071; plan 68v gate rows GK2 r1 0.047, GK8 r1 0.092 (one row each, Bulk); against 0.192 = pi*0.15/sqrt(6). The old tau_us route read 0.17 / 0.27 and 0.140 / 0.150. A pooled re-run of 77a83837 on the 68v GK2/GK8 logs here (cell context not parsed, so the script itself reads UNREADABLE) gives sender 0.047-0.185, median 0.064 (n = 9), receiver median 0.127
- *6. clamp bind:* n/a
- *7. inputs honest?:* c_i (K05)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: §11.2 PLACE_TEMPERATURE row. **2026-12-01 (the Luce/Gumbel identity, paper §5.7):** the identity is in cost units, sigma(E_i error)/ref = pi*T_p/sqrt(6), with ref the divisor place_costs applies, the echo-clocked min_j s_j; the code shares that ref with the temperature on purpose and the removed derived arm computed T_p from sig_us / ref_srtt. So the law has no clock mismatch: sigma is in seconds at any lag, and tau = RTprop only sets which dispersion is measured. The mismatch was the script's old route, which divided by tau_us (RTprop) instead of the law's ref; on a standing queue RTprop is 3-4x below SRTT, which is why the routes do not meet, and on the 68v rows bbr_rs and the gate still hold a queue of about 2 RTprop (inferred from K10's 2.2 x BDP window; rtt=/wrtt=/tau_us not read on those rows). **Shipped T_p = 0.15: off by the factor, provisionally.** On the law's route T_p* = (sqrt(6)/pi)*sigma/ref = 0.037-0.072, so 0.15 is 2.1-4.1x too hot, by cell, because ref carries dwell (paper §5.7 already says T_p is load-dependent in seconds). Not tagged DIVERGENT yet: the instrument's own witness (sigma_sender >= sigma_recv, eta.rs header) is not passed on these logs (pooled receiver median above the sender's), so the reading is owed a passing witness first (meas-defect-eta-witness). The round-trip error e also over-reads the forward error. Fix direction: not a new constant. Correct the paper's sentence 'asserts sigma_e ~ 0.19*ref at every cell', then re-derive T_p after E15 and K11 (honest load term and queue) on the estimator cadence, per the removed arm's re-ask conditions (paper §9.8 table)
- *10. fix class, priority:* derive (sigma_e on the [ETA] stream); **P3**, rank 60; depends on K05
- *flags:* measured partial, gauge no

#### K07

**diversity weight w_div = 1.0** (default (repairs only; r ~ 0))

- *1. location:* scheduler/mod.rs:93; place.rs w_div * fate; the derived arm RWM_PLACE_WDIV_DERIVED was removed (flags gone; tag archive/RWM_PLACE_WDIV_DERIVED)
- *2. formula (code):* 

  ```text
  div_i = 1.0*fate_i for repairs
  ```

- *3. paper:* A.4, §5.7, §11.2
- *4. derivation:* none; derived form (p_BB - eps)+*srtt/ref gives 0.475 (c2), 0.552 (c3)
- *5. measured in regime?:* repairs are rare on L1
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: §11.2 w_div row
- *10. fix class, priority:* derive (revive the derived arm from tag archive/RWM_PLACE_WDIV_DERIVED, then a battery); **P3**, rank 61; depends on K05
- *flags:* measured no, gauge no

#### K08

**repair spare near-tie band 0.8 / floor 0.25 (opt-in)** (removed (untangle U1): switch and arm deleted; code kept at tag pre-untangle)

- *1. location:* pre-untangle: scheduler/place.rs (the max-spare repair placement function, deleted in untangle U1)
- *2. formula (code):* 

  ```text
  pick uniformly among s >= min(0.8*max, max - 0.25)
  ```

- *3. paper:* §11.2 row
- *4. derivation:* none ('a missing scale')
- *5. measured in regime?:* not measured
- *6. clamp bind:* n/a
- *7. inputs honest?:* spare (K04)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: §11.2 near-tie row. Ledger wave 2026-12-01 (K review): reach needed both RWM_XPATH_REPAIR and the generation seat (both deleted: untangle U1, D1). model-delete-dead-laws (2026-12-03) checked and left the row: the max-spare repair placement function (deleted in untangle U1) was called at sender_phases.rs:424 and :522 whenever xpath_repair is set (sender_policy.rs:679, generation && RWM_XPATH_REPAIR), pinned by a scheduler test (also deleted); it was a live opt-in seat, not dead, and goes with the generation seat's disposition
- *10. fix class, priority:* derive or delete; **P3**, rank 62; depends on K04
- *flags:* measured no, gauge no


### Area: substrate

#### K09

**quinn BBR (the default substrate CC)** (removed (flags gone BL, ADR-0091): quinn's BBR is no longer selectable; code kept at tag archive/bl-machine)

- *1. location:* archive/bl-machine transport/quic.rs quic_cc_mode, BbrConfig (RWM_QUIC_CC unset = bbr, before ADR-0086); quinn-proto 0.11.14 (not in repo)
- *2. formula (code):* 

  ```text
  W = 2*b-hat*m-hat (ProbeBw) ; b-hat = 10-round max of min(send_rate, ack_rate) ; m-hat = lifetime rtt.min() ; quinn paces at 1.25*W/srtt and ignores pacing_rate
  ```

- *3. paper:* §8.4 (substrate is a controller), §47
- *4. derivation:* cited (BBR v1); quinn's sampler differs from BBR's
- *5. measured in regime?:* c1s: window collapse from a latched-low min_rtt (§47); c2: window over-reads ~180-600 KB against ~125 KB and never binds (W1 §2); §48 reproduces the collapse on a 10 us grid (share 0.81)
- *6. clamp bind:* none relevant
- *7. inputs honest?:* DISHONEST: m-hat never expires (lifetime min), b-hat over-reads under ack clusters (bbr_rs.rs module doc)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: latched min_rtt collapses the c1s window (§47); c2 window 1.4-4.8x the BDP (W1 §2). On the c8 VM the over-read window does bind: it sets leg 0's queue (wire RTT = qcwnd / C), see K14; in the simulator b-hat is pinned at the clock cap, see K13. 2026-12-03 (meas-defect-quinn-rttmin-below-prop, quinn-rttmin.md): its m-hat input is K16; on the VM rtt.min() reads below the 2 ms propagation on 23 of 24 c1d path-rows (to 0.00 ms) because the receive stamp is early. quinn BBR copies rtt.min() into m-hat on every ACK, so the effect does not wait for ProbeRtt, but main rows print no m-hat: their min qcwnd at t >= 1.5 s is 192-834 kB on 24 c1d path-rows (main_arm.out), with the ack-height term acting the other way; only ProbeRtt exposes m-hat alone. 2026-12-03 (quinn-stamp-main.md): on main's 5 GB c1 rows (plan 69c2 arm B, 3906ac6f) the ProbeRtt window at the 10 s marks is init_cwnd = 240 000 B (m-hat = 0 us; the same rows exclude b-hat < 1.33 MB/s) on 14 of 24 c1d and 4 of 12 c1s path-rows (rule-free), and 4 MTU on 2 + 2 (the c1s pair are the cell's DNF rows). With m-hat = 0 every get_target_cwnd returns init_cwnd, so the window becomes init_cwnd + ack height at every gain (about 0.9 x the c1 BDP); no goodput cost is visible on those rows (not tested). For a product dip D, m-hat < 2 ms iff b-hat > kappa* C with kappa* = (D/0.75)/(C 2 ms); a 4 MTU dip is censored and gives only m-hat < 2 ms if b-hat > 0.031 C. On fingerprinted dips (value repeated at >= 2 marks) kappa* < 1 on 24 of 27 (c1d) and 45 of 48 (c1s); the post hoc mark rule's false catches are about a quarter of its product dips. K14's over-read is a c8 result; at c1 quinn's smoothed RTT (wpl_us >= rtt.min()) and the product dips give b-hat >= 0.04-1.28 x C (median 0.33-0.40), so an over-read is not shown there. The b-hat ratchet (b-hat only rises), with m-hat at the earlier mark bounded by the path-row's own lowest smoothed RTT (2.26-2.39 ms), puts m-hat below 2 ms on 4 of 13 69c2 path-rows whose two marks both carry the ProbeRtt fingerprint
- *10. fix class, priority:* replace (bbr_rs, §48b running); **P1**, rank 9; depends on K16
- *flags:* measured yes, gauge partial

#### K10

**bbr_rs (the shipped substrate controller, the only one since ADR-0091)** (shipped, unconditional (every cell; a set RWM_QUIC_CC is ignored))

- *1. location:* github/bbrrs-r3 d1fadd7c transport/bbr_rs.rs: estimator :190-340, max filter 10 rounds :75-160, m-hat :906-915, ProbeRtt :658-720, target cwnd :723, pacing :750-773
- *2. formula (code):* 

  ```text
  W = max(4 mtu, 2*b-hat*m-hat) + max_ack_height (ProbeBw) ; b-hat = 10-round max of delivered/max(send_elapsed, ack_elapsed), interval >= m-hat ; m-hat <- r_e if r_e <= m-hat ; expiry 10 s -> ProbeRtt at 0.75*target
  ```

- *3. paper:* §8.4: law line says 'if r_e < m-hat' while the code uses <= (paper-recon N5, paper stale); §8.4 'reads no delta, rho or hint'
- *4. derivation:* cited (BBR v1); gains 2.885, 1.25, 0.75 cited; PROBE_RTT_ROUNDS = 1 declared (a constant; it was an env diagnostic)
- *5. measured in regime?:* §48 host gate on cc_sim; §48b VM battery running (REHEARSAL-PASS)
- *6. clamp bind:* min_cwnd 4 mtu
- *7. inputs honest?:* honest by construction in its clocks (send-interval sampler, own ack clock; qrt_us/qbw on [QCC]), but not in its rate on the VM (2026-12-03, see evidence)
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DIVERGENT**: tied_min_rtt_samples_keep_the_filter_fresh_under_le_and_would_fire_probe_rtt_under_lt; paper §8.4 still prints <. 2026-12-03 (store-inputs-bbrrs.md §6.3, §7.2; binary cae42aff): rule 18 DEGENERATE-HELD on source-limited rows: b-hat held at the 0.14 Mbit/s source rate on 6/6 path-rows of 69b l (0.013-0.022 x C_q) and on 2/6 of 69b p (70 Mbit/s source), where it ratchets 1.05 -> 1.22 x C_q in 13 s because app-limited samples are admitted only when they raise it (on_ack :406-411). b-hat over-reads saturated links by 7-9 % and also at c1s with J = 0 (1.069 x C_q, p95 1.20, 12/12): mechanism (reviewer-derived, unchecked) is the ack span carrying a falling return delay or host ack-timing noise. 2026-12-03 verdict (bbrrs-overread-cause.md §8): DEFECT as a rate input (rule 18). The per-flight sample is bounded only by the flight's own send rate, <= gain x b-hat. When the post-receiver delay falls across a sample by as much as the forward delay rose, the sample re-reads the sender's pacing rate and the windowed max keeps it. cc_sim, loss off, 50 us grid: +0.047-0.051 from return jitter alone, forward jitter none; stored arms add loss (+0.016) and a 1 ms grid (+0.028). Under an app-limited source the same samples are admitted raise-only and b-hat climbs (>= 0.03 in 4 of 8 seeds, not monotone). Every arm using the per-flight sampler shares it (bbrrs-vs-reference.md:292-295). VM: +0.09 at c2-type legs and +0.07 at c1s with J = 0, shares not separated, c1s unexplained (stall models null; stamp grid untested). No sender-side exact correction; k2min (-43-48 %) missed its rule. Not shown to be headroom in the sim; untested under loss. Consumers that read b-hat as a link rate (store inputs, the gate's beta) must not treat it as C.
- *10. fix class, priority:* paper (the <= sign) and the §48b verdict; **P2**, rank 37
- *flags:* measured partial, gauge yes

#### K11

**quinn datagram send buffer (4 MiB drop-oldest FIFO per path)** (default, every cell: every first send, resend, repair and control datagram)

- *1. location:* transport/quic.rs:952, :997 datagram_send_buffer_size(4 MiB); quinn-proto datagrams.rs:39-55 push_back / pop-front-when-over, :167 write (not in repo); every send stages through quic.rs send_symbols / send_symbol and io_owner.rs send_one (sender-queue-law.md (branch sender-queue-law 69c0cee5) §1.1)
- *2. formula (code):* 

  ```text
  B_i <- B_i + staged ; while bytes(B_i) > 4 MiB: drop the oldest ; quinn sends from the front when its window and pacer allow
  ```

- *3. paper:* §6.8 'The hand-off reserve (proposed, not shipped)' names it and proposes the hand-off gate (B_i < beta_i); no shipped law reads B_i
- *4. derivation:* none: 4 MiB is a resource bound with no stated provenance, and no engine law sees B_i
- *5. measured in regime?:* measured (sender-queue-law.md (branch sender-queue-law 69c0cee5) §1.1-1.3, §48b ledgers; Bulk): B_q 840 under quinn BBR and 1 804 under bbr_rs at c2; 480-990 (median, 4-16 s) on c8's slow leg under bbr_rs; the app-echo clock equals wrtt + B_q/x within 2-15 % on four cells (I2)
- *6. clamp bind:* 4 MiB drop-oldest: drop gauge [DIAG] dgq<i>[full=] and dgev<i>= under RWM_DIAG (net/diag.rs:745-767); no tick-share bind fraction
- *7. inputs honest?:* n/a (a queue, not an estimator); invisible to E01's consumers except as dwell inside the echo
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **UNDERIVED**: 2026-12-01 (model-defect-quinn-queue): one unmanaged FIFO per path, no priority or deadline, holds the store's surplus in front of every resend and control datagram (sender-queue-law.md (branch sender-queue-law 69c0cee5) §9 item 3). A resend waits B_i/x_i there: 0.24-0.49 s on c8's slow leg under bbr_rs. UNDERIVED, not PINNED: no drop bind is measured. Ledger wave 2026-12-01 (K review, inputs review): the drop gauges exist on main (dgq full=, sp=, dgev=), so 'no drop bind is measured' is stale: VM batch 1 Stage A (docs/l1-raw/vmb1/sa-diag-ld.tgz, folder sa/diag-ld; all Auto; post hoc) reads dgq0[full=] > 0 on 12/12 c8 S2 leg-0 rows (median 6 086 hand-offs into a full buffer), 0 on every c2 row; the excess is charged as path loss (E06). Still not a PINNED tag: no tick-share bind fraction is printed
- *10. fix class, priority:* law change needing a battery: the hand-off gate (paper §6.8 on sender-queue-law; plan 69); **P1**, rank 38
- *flags:* measured yes, gauge yes

#### K12

**hand-off gate owner wait tau_o (branch github/handoff-gate, not on main)** (shipped, unconditional: one of the four terms of L in beta_i)

- *1. location:* github/handoff-gate 43a70ae8: net/hoff_gate.rs:193-215 HistRoll::update (tau_o = hist_p99_s over a 1 s roll), :418; net/hoff.rs:106 hist_p99_s (returns the bucket's upper edge); transport/io_owner.rs:249 WorkHist::upper_ns(k) = 2^((k+1)/2) ns, two buckets per octave; samples io_owner.rs:1460 timer_wait.record
- *2. formula (code):* 

  ```text
  tau_o = upper edge of the bucket holding the p99 of the owner's republish-timer wait over the last 1 s = 2^((k+1)/2) ns ; L = tau_o + l_o + tau_p + l_p (timer terms floored at 1 ms) ; beta_i = 1.25*cwnd_i/srtt_i * L / s_i
  ```

- *3. paper:* §6.8 (proposed, not shipped): tau_o is 'the owner's realized wait on its VIEW_REFRESH republish timer', measured. The code reads it rounded up to a sqrt(2) bucket edge
- *4. derivation:* the sqrt(2) quantizer has no provenance (reg-handoff-gate.md §11.2(b)), and its reported edge does not match its bucketing (io_owner.rs bucket against upper_ns)
- *5. measured in regime?:* measured: tau_o takes only 2.97, 4.19 or 5.93 ms on the 68s rows (reg-handoff-gate.md §11.2(b) on sender-queue-law); 2.970 ms on all 27 rows of plan 68v (§16; K2, K8, A2, both seats) and in plan 68. Code read: WorkHist::bucket splits each octave at 1.5*2^e, while upper_ns reports 2^((k+1)/2) = 1.414*2^e for even k, so bucket 42 holds [2.097, 3.146) ms and reports 2.966 ms. A reading of 2.970 means the p99 lies in [2.10, 3.15) ms: up to 6 % above the reading, or up to 29 % below it
- *6. clamp bind:* the 1 ms timer floor never binds here; the quantizer itself has no gauge
- *7. inputs honest?:* the reported edge, not the realized p99; l_o reads the same quantizer (a second HistRoll, hoff_gate.rs:242, :418). Even buckets report below their top (by up to 6 %), odd buckets report their top (up to 33 % above the bucket floor), so the error has no fixed sign; the 'rounds a worst case upward' premise of the node is false for even buckets
- *8. NO-MODE-SWITCH:* none (not a dial; deny-list test in hoff_gate_tests)
- *9. verdict:* **UNDERIVED, DEGENERATE(68v cells: tau_o constant at 2.970 ms)**: 2026-12-01 (model-defect-tau-o-quantized): constant input to L over the 68v operating range (27/27 rows at 2.970 ms) while tau_p moves. Not conservative as wired: the even-bucket edge is below the bucket's top, so tau_o can understate the p99 by up to 6 %; the edge fix plus its bounding test is the whole fix. Owed in the gate lane; not on main. Ledger wave 2026-12-01 (K review): l_o shares tau_o's bucket edge, so the fix covers both terms
- *10. fix class, priority:* test (bound) then a small fix on the gate tree: a red-first absolute test that the reported tau_o is >= every sample in its bucket (red today on even buckets), then report the true bucket top (1.5*2^e for even k) or interpolate; **P2**, rank 40
- *flags:* measured yes, gauge yes

#### K13

**quinn BBR b-hat in the simulator (stock controller on the 1 ms clock)** (removed (flags gone BL, ADR-0091): the stock-quinn sim arm is no longer selectable; code kept at tag archive/bl-machine)

- *1. location:* quinn-proto 0.11.14 bandwidth estimator, lines 21-86 of its bw_estimation (not in repo); clock: sim.rs:27-31 (1 ms paused clock); archive/bl-machine transport/quic.rs BbrConfig (the stock-quinn controller selection, removed in ADR-0091)
- *2. formula (code):* 

  ```text
  b-hat = raise-only max_k min(send_rate_k, ack_rate_k) <= s_max / Delta ; Delta = 1 ms in the sim => b-hat = s / 1 ms = 1 267 000 B/s on every leg ; W_ProbeRtt = max(floor(0.75*b-hat*m-hat), 4*MTU) = 4-6 datagrams on leg 0
  ```

- *3. paper:* none (quinn's estimator, read from its source in quinn-bhat.md §1)
- *4. derivation:* quinn-bhat.md §1 (read) and §2 (arithmetic fit on 845 + 886 round-1 dips, null 0.64 % / 0.26 %)
- *5. measured in regime?:* measured: b-hat = 1 267 B / 1 ms on leg 0 and 1 266 B / 1 ms on leg 1 in all three [QBBR] rows; 15/15 leg-0 floor ticks equal the window law (quinn-bhat.md §3.2). The link is 12.5 MB/s, so b-hat is pinned at 0.10 x link over the whole operating range
- *6. clamp bind:* the clock cap s_max/Delta binds on every row once reached (raise-only filter never expires it); bind fraction 1.0 by construction
- *7. inputs honest?:* DISHONEST: the sample reads the simulator's event clock, not the path
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DEGENERATE(sim: b-hat constant at s / 1 ms on every leg), DIVERGENT**: quinn_bhat_is_one_packet_per_clock_step (cc_sim: b-hat * Delta is one client packet at Delta >= 1 ms; b-hat <= s_max/Delta at 2 ms, 1 ms, 250 us, 50 us); quinn_bbr_with_the_per_flight_sampler_reads_the_link_on_a_1ms_grid (the sampler alone restores 0.54-1.11 x link). VM: 0 leg deaths in 474 stock-quinn c8 rows where the sim rate predicts about 13 (quinn-bhat.md §4)
- *10. fix class, priority:* re-scope, no code: stock-quinn sim arms carry the named voids (ProbeRtt leg death, near-mark stalls); bbr_rs runs beside as a bracket; claim only what holds under both or go to the VM (quinn-bhat.md §5.2). Bounded by quinn_bhat_is_one_packet_per_clock_step; declared in the sim_full_store.rs header; **P1**, rank 89
- *flags:* measured yes, gauge partial

#### K14

**quinn BBR b-hat over-read on the VM (main's default controller)** (default; the over-read is measured on the VM's c8 (100 Mbit/s legs) and c2 rows only. At c1 (1 Gbit/s) it is not shown: in-row bounds give b-hat >= 0.04-1.28 x C (quinn-stamp-main.md §2.3))

- *1. location:* quinn-proto 0.11.14 bandwidth estimator (bw_estimation lines 21-86) and window (bbr mod lines 275-336), not in repo; now taken once per endpoint-driver poll (quinn 0.11.9 endpoint, line 372); transport/quic.rs:192-196
- *2. formula (code):* 

  ```text
  b-hat <= s_max / Delta with Delta the host's driver-poll gap (microseconds) ; W_ProbeBw = 2*b-hat*m-hat + max_ack_height ; wire RTT_0 = qcwnd_0 / C_0
  ```

- *3. paper:* none for the window's level; §8.4 names the substrate a controller
- *4. derivation:* quinn-bhat.md §1 (cap) and §5.1; the effect on main: quinn-vm-overread.md §2 (F1, w_i = (8/3*D_i + h)/C_i for a window-bound leg; no law claimed for in-order delay or occupancy)
- *5. measured in regime?:* measured on 36 VM c8 rows (69b B/Z, 70a P): b-hat*m-hat = 342-973 datagrams, b-hat >= 2.1 x link unconditionally (>= 4.3 x if m-hat <= 8 ms). Effect on main (quinn-vm-overread.md; within-group over same-seed repeats of the 69a/69b/69c/70a Bulk and Auto rows; Realtime rows have no steady mark): leg-0 wire RTT follows the per-row ProbeRtt dip as F1 says, in slope (within-group Theil-Sen 19.2 c8 / 20.9 c2 ms per 100 datagrams against 20; window 1.975 datagrams per datagram against 2) and level (w0 / (8/3*D_bar/C) median 1.05), R2 0.73 (c8) / 0.80 (c2); plain OLS reads about half through leverage of the largest dips, which stop short of F1 (hypothesis, not established: the store cap bounds a one-leg queue). Leg 1 is not window-bound. In-order delay: none on c2 (under the pinned cap, F01); on c8 a fragile association (-80 ms per 100 datagrams, R2 0.23; -45 [-95, +2] without four rows; not replicated in older cap-4096 sessions). Goodput: no cost (c2 <= 0.2 % per SD; c8 association only). The level is set per row by a host-timing extreme
- *6. clamp bind:* none in this law; main's store-occupancy reading is pinned by F01 (pooled store cap), so it cannot show this defect
- *7. inputs honest?:* DISHONEST: b-hat reads the host's shortest poll gap, not the path
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT, DIVERGENT**: 2026-12-03: m-hat is K16, a lifetime min of poll-stamped samples, so both factors of b-hat*m-hat are set by poll-stamp extremes (quinn-rttmin.md). quinn-bhat.md §4 and §5.1 (vm.py, vm1.py, vm2.py on docs/l1-raw/hoff69/69b and s70/run70a); quinn-vm-overread.md §3-§5 (extract.py, analyze.py, truth2.py, sig.py on every stock-quinn row in docs/l1-raw): F1 holds in slope and level for main's leg-0 wire RTT; c8 in-order delay and goodput move with the dip only as a fragile, unreplicated association; the occupancy median is F01's pinned reading
- *10. fix class, priority:* open defect for main, effect measured: it sets leg 0's wire RTT per row (one-row spread 22-23 %); no measurable cost to goodput or c2 in-order delay under the pinned cap; no registered clause is at risk from it at its measured lower bound, twelve in-order clauses sit within host spread (quinn-vm-overread.md §5.2). Remedy track bbr_rs (K10), whose own leg-0 over-read is open (cc-defect-bbrrs-bhat-overread); **P1**, rank 90
- *flags:* measured yes, gauge partial

#### K15

**hand-off gate admission bound B_i < beta_i (shipped, unconditional)** (shipped, unconditional (every sender; a set RWM_HOFF_GATE is ignored); the sim's c8 static stores and the VM c2 gate rows)

- *1. location:* net/hoff_gate.rs:48 admits, :38 beta_of, :455 begin_turn (closed_turns, the hand_bind numerator); gauge net/hoff.rs:288 turn, :162 backlog
- *2. formula (code):* 

  ```text
  a first send is handed to path i iff B_i < beta_i ; beta_i = R_i * L_i / s_i ; R_i = 1.25 * cwnd_i / srtt_i ; B_i = staged - tx - dropped - discards
  ```

- *3. paper:* §6.8 (proposed, not shipped)
- *4. derivation:* §6.8; L's terms are K12's
- *5. measured in regime?:* measured off the shipped range only. Sim c8, static W 192-448 (reg-gate-static-screen §12, 12-16 rows per cell): hand_bind 0.00 on both legs of G7 (L pinned at 7.2 ms) at every cell; G (L 2.05 ms) closes 0.00-0.14 of turns on leg 0. At the default store the gate binds (G7 hand_bind 0.73 leg 0 / 0.84 leg 1), so the degenerate range is the static store, not the shipped one. On G7 leg 0 the per-window B_q p95 is 52-70 datagrams and the window max 100-133 at W 256-448, against beta_0 135-211 (held start-up window) and 97 at the W 2048 control (start-up left). VM, plan 69b stage P gate arm (c2, six rows, vmbeta.py / vmLR.py): hand_bind 0.000-0.001 on all six; two rows hold start-up (R 43-46 MB/s, beta_0 239-245), four left it (R 21-24 MB/s, beta_0 114-129); L 6.0-7.0 ms; with a 12.5 MB/s link R reads the pacer ceiling, not the drain rate
- *6. clamp bind:* hand_bind is the bind gauge. begin_turn counts every turn in its denominator, while hoff.rs defines a closed turn on waiting turns only (the two agree only when units always wait). The median B_q (0 on the gate arms, 14-20 on R) reads tx from the owner's published view, which an armed owner republishes more often; that caveat is confined to the median: R's tail at W 320 (p95 67, max 119) matches G7's (60, 121)
- *7. inputs honest?:* R_i reads 1.25 * cwnd / srtt: a pacer ceiling, not the path's drain rate. In the sim at static stores cwnd is the held start-up window (reg-gate-static-screen §2.6), which widens beta 2-4x; the VM's start-up rows show the same inflation
- *8. NO-MODE-SWITCH:* none (not a dial; deny-list test in hoff_gate_tests)
- *9. verdict:* **DEGENERATE(sim c8 static W 192-448: hand_bind 0.00 on G7)**: reg-gate-static-screen.md §12 (reg.out, rows.out; btail.py, vmbeta.py, vmLR.py in reg-gate-static-screen/review/); plan 69b stage P rows docs/l1-raw/hoff69/69b/p/diag-ld.tgz
- *10. fix class, priority:* measurement first: a VM stage with bbr_rs, the gate and the pool knob, reading hand_bind, the B_q tail and beta's R against the link rate. Cause, not separated: the sender is store-limited first (G7's B_q p95 sits below even the un-inflated beta_0 of 97, so an honest R would still close under 5 % of turns) and the held window widens the margin 2-4x. The screen's G7 results at W <= 448 measure bbr_rs with an inactive gate, not the gate's mechanism; **P2**, rank 91; depends on K10, K12
- *flags:* measured partial, gauge partial

#### K16

**quinn rtt.min() (lifetime minimum of RTT samples taken on the endpoint-poll stamp)** (default, every cell: the m-hat of quinn BBR (K09) on every path; under bbr_rs a gauge only ([QCC] qmin_us). Measured directly on bbr_rs-arm rows; on main measured at c1 only, on plan 69c2's 5 GB rows, through quinn BBR's ProbeRtt window (quinn-stamp-main.md: init_cwnd at the 10 s marks on 14 of 24 c1d and 4 of 12 c1s path-rows, i.e. m-hat = 0 us; the same rows exclude b-hat = 0 and b-hat < 1.33 MB/s); other cells inferred)

- *1. location:* quinn-proto 0.11.14 RttEstimator update and min (connection paths, lines 320-351), sample at connection mod line 1521, not in repo; stamp taken once per endpoint-driver poll (quinn 0.11.9 endpoint, line 372); gauge transport/bbr_rs.rs:1299 qcc, print net/diag.rs:976-1000
- *2. formula (code):* 

  ```text
  sample = max(0, tau_poll - s_largest) ; rtt.min() = min over the connection's life of every sample (no ack-delay term, no expiry; reset only by a path reset, to the 333 ms initial RTT) ; tau_poll = the endpoint driver's stamp, taken before the socket is drained
  ```

- *3. paper:* §8.4 (the clock: a datagram arriving after the stamp is processed with it; a single early stamp latches below the path)
- *4. derivation:* cited (quinn's estimator, RFC 9002 5.2 min_rtt without its ack-delay rule); the stamp's age has no bound in quinn
- *5. measured in regime?:* measured (quinn-rttmin.md §3, 72 bbr_rs rows, 108 path-rows, of 69c g3 CAND and 69b k R4 and G): below the 2 ms propagation on 23 of 24 c1d and 2 of 12 c1s path-rows (0.00-2.06 ms), never below the floor at c2 or c8 (early stamps occur there too: qrt - qmin up to 0.34 ms at c2); on the same rows and send stamps bbr_rs's event-clock minimum reads 2.11-2.24 ms at c1 and never below the floor anywhere, so the early term is the receive stamp, by at least 2 ms minus the reading (up to a whole RTT: one c1d row reads qmin_us=0). No estimator reset on any row
- *6. clamp bind:* none (the saturation at 0 is the only bound)
- *7. inputs honest?:* DISHONEST: one stale poll stamp latches an impossible minimum for the connection's life
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DISHONEST-INPUT**: quinn-rttmin.md (qmin_qrt.py, qmin_qrt.out on docs/l1-raw/bbrrs69c/69c1/g3 and docs/l1-raw/hoff69/69b/k). Mechanism pinned in the simulator by quinn_bbr_min_rtt_under_reads_under_stale_stamps and bbr_rs_min_rtt_never_reads_below_the_path (cc_sim; not re-run here). Why the stamp is milliseconds old on the VM is inferred, not measured. 2026-12-03 (quinn-stamp-main.md, scripts in quinn-stamp-main/): on plan 69c2's 50 s rows (docs/l1-raw/bbrrs69c/69c2/c) quinn's minimum on the bbr_rs arm ends below 2 ms on 36 of 36 c1 path-rows, at 0 us on 22 (bbr_rs's own minimum never below 2.12 ms); on main's arm of the same session quinn BBR's ProbeRtt window equals init_cwnd (240 000 B, reached only when floor(0.75 b-hat m-hat) = 0) at the marks on 14 of 24 c1d and 4 of 12 c1s path-rows (rule-free count; all 57 such ticks at the 10 s grid phase) and latched (no later ProbeRtt reads another value): m-hat = 0 us, since the window after the latch stays <= 808 kB while the leg sends 49-108 MB/s, which excludes b-hat = 0 (stuck in Startup) and b-hat < 1.33 MB/s (unbounded ack height). No stored row carries the deep gauge (RWM_RTOBS=2, task qep-client-p<k>) beside [QCC]; at c8 the endpoint driver's longest poll is >= 2 ms on 27 of 114 path-rows, and of the 96 polls >= 1 ms 70 count no context switch (steal, clock granularity or uncharged irq/softirq; not verified) and 26 a preemption; at c1 only per-poll totals exist (9.9-11.5 ms/s off-CPU in polls), so the stamp age at c1 is still bounded only from below
- *10. fix class, priority:* replace the reader, not the field: the substrate (K09) moves to bbr_rs's own event clock (K10); no engine law may adopt rtt.min() as an RTprop (E03's candidate list); a stamp-age gauge (event clock minus quinn's stamp per ACK event) is the direct measurement still owed; **P1**, rank 92
- *flags:* measured yes, gauge partial

#### K17

**bbr_rs Start-up window (the initial-window clause; quinn BBR carries the same clause)** (bbr_rs (K10 candidate) wherever the sender is app- or store-limited in Start-up: the sim's c8 static stores, the VM's 69b L and P gate rows; quinn BBR shares the clause but its Start-up never stops growing (Q congestion/bbr/mod.rs:326))

- *1. location:* transport/bbr_rs.rs:1665-1676 (Start-up cwnd), :1673 the clause, :890 acked_bytes (cumulative), :2248 K_MAX_INITIAL_CONGESTION_WINDOW = 200, :2074 the default window, 200 * BASE_DATAGRAM_SIZE
- *2. formula (code):* 

  ```text
  in Start-up: W <- W + acked iff W < 2.885*b-hat*m-hat or acked_bytes < W_init (the port's + excess_acked removed by cc-fix-startup-excess-acked) ; W_init = 200 * 1 200 B = 240 000 B ; when the source is app-limited 2.885*b-hat*m-hat stays below W_init, so W holds at about 2*W_init until Start-up exits
  ```

- *3. paper:* none (§8.4 describes ProbeBw's window, not Start-up's)
- *4. derivation:* the clause is v1's (Linux tcp_bbr.c bbr_set_cwnd: delivered < TCP_INIT_CWND = 10 packets); the 200-packet constant is quinn's, with no provenance (bbrrs-vs-reference.md §1.4 St1, St5)
- *5. measured in regime?:* measured: cc_sim AL90 and AL50 (bbrrs-vs-reference.md §3.4 item 5): W 477 749-479 119 B on 32/32 full rows at both supply rates while b-hat differs 2x (W_tgt(2.885) 0.32-0.86 x W from per-run medians); VM plan 69b L gate arm 6/6 rows hold 60 s at 478 296-479 941 B (383-385 datagrams); 69b P gate arm 3 rows at 467-479 kB, 3 at 532-591 kB (the held window ratchets above 2*W_init on the VM)
- *6. clamp bind:* the clause acts as the binding floor of the Start-up target on app-limited rows; no bind-fraction gauge (the share of Start-up ticks where the clause, not W_tgt(2.885), grows W is not printed)
- *7. inputs honest?:* W_init is a constant; acked_bytes is honest
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DEGENERATE(cc_sim AL90/AL50 and 69b L: held W constant at about 2*W_init while b-hat differs 2x), UNDERIVED**: 2026-12-03 (bbrrs-vs-reference.md §3.4 item 5; grid.log, an.py, vm.py in bbrrs-vs-reference/; stored rows docs/l1-raw/hoff69/69b/l and p diag-ld.tgz). Feeds K15: beta's R = 1.25*cwnd/srtt reads this held window (reg-gate-static-screen.md §2.6). The sim and L rows end 0.0-0.5 % below 2*W_init because acked_bytes is raised per packet (:890) before the event's window step reads it (:1673), so the crossing event is not added: the clause alone ends in [2*W_init - one ACK event, 2*W_init); only the W_tgt(2.885) term grows it beyond
- *10. fix class, priority:* measurement first (bbrrs-vs-reference.md §3.6: one static-store c8 VM row, prediction held W >= 2*W_init minus one ACK event and ratcheting, falsified if it tracks 2.885*b-hat*m-hat); then the initial-window constant, a one-line candidate whose effect on start-up from cold must be shown first; **P2**, rank 93
- *flags:* measured yes, gauge partial


### Area: model

#### M01

**wasm store pool 512 per path** (model only)

- *1. location:* raptorpath-wasm/src/lib.rs:417 STORE_PER_PATH, :2463 stall
- *2. formula (code):* 

  ```text
  stall source iff occupancy >= 512*n_paths
  ```

- *3. paper:* §11.3 store-cap row (wasm clause), understated per paper-recon 4b
- *4. derivation:* none (the engine law is §6.1)
- *5. measured in regime?:* model
- *6. clamp bind:* the whole law is a constant
- *7. inputs honest?:* none
- *8. NO-MODE-SWITCH:* none
- *9. verdict:* **DIVERGENT, UNDERIVED**: bounded by wasm_pool_is_constant_per_path_whatever_the_dial_and_bdp. Ledger wave 2026-12-01 (M review): loc lines refreshed on main 0c33af95
- *10. fix class, priority:* model (adopt §6.1 after F01 settles; golden re-capture); **P3**, rank 45; depends on F01
- *flags:* measured n/a, gauge yes

#### M02

**wasm tail target interpolation (Bulk anchor 0.05)** (model only (UI))

- *1. location:* raptorpath-math/src/span_forms.rs:69 sim_tail_target_of_delta (moved from raptorpath-wasm, e5cef8ce)
- *2. formula (code):* 

  ```text
  log t piecewise linear in log delta through (50,1e-7), (0.5,1e-5), (0.005,0.05)
  ```

- *3. paper:* §11.3 visualizer row: engine Bulk t_tail = 1e-3
- *4. derivation:* none for 0.05 (BULK_TAIL_BUDGET)
- *5. measured in regime?:* model
- *6. clamp bind:* flat outside [0.005, 50] (never reached from the UI)
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* continuous; slope kink at Auto (wasm audit W1, class A)
- *9. verdict:* **DIVERGENT**: bounded by test_sim_engine_tail_anchor_divergence_is_bounded (log10 50). Ledger wave 2026-12-01 (M review): loc lines refreshed on main 0c33af95
- *10. fix class, priority:* model; **P3**, rank 46
- *flags:* measured n/a, gauge n/a

#### M03

**wasm rate beta-guard and the dead classic-hint machine** (model only; the classic-hint machine and the beta = 0 fast path were deleted on main (d9a2a3d4, 2026-11-14))

- *1. location:* raptorpath-wasm/src/lib.rs:1556 rate_now (no beta guard), :2070 named-hint alias table, :2892 get_completion_exposure; residue :1424 continuum_tail `if self.bulkness <= 0.0` (display only)
- *2. formula (code):* 

  ```text
  rate = (1 - beta)*r_anchor + beta*r_late at every hint; bulk, auto, realtime alias the continuum at delta 0.005 / 0.5 / 50
  ```

- *3. paper:* §4.5: 'There is no if beta == 0 fast path; that would be the mode switch again'
- *4. derivation:* n/a
- *5. measured in regime?:* wasm audit: classic outputs equal the continuum at the presets on all six golden cells
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a (W4, the hint-gated rho, went with the classic path)
- *8. NO-MODE-SWITCH:* none in the law since d9a2a3d4. Residue, no law: the display-only bulkness guard at lib.rs:1430 (audit W8) and the fixed-r override :2078 (audit class D, reachable from neither page)
- *9. verdict:* **OK**: §3.10 item 3; wasm audit site table. Ledger wave 2026-12-01 (M review): **fixed on main and re-labelled.** d9a2a3d4 deleted the classic-hint machine and the beta = 0 fast path (audit F1/F2/W11/W17); rate_now always returns the mix (lib.rs:1561 onward). Pinned by test_rate_now_has_no_beta_branch (lib.rs:3845) and test_continuum_one_law_across_the_dial (:3702). The two MODE-SWITCH tags described the deleted code
- *10. fix class, priority:* done: deleted on main (d9a2a3d4); the one-line display guard at lib.rs:1430 is an optional cleanup; **P3**, rank 44
- *flags:* measured n/a, gauge n/a

#### M04

**wasm give-up law (cartoon + sim; was V5/V6 and W14)** (model only (UI))

- *1. location:* retired at viz-lambda scope step 7: its sites (the giveup_budget export, the sim give-up loop, the page cartoon law) were deleted; the model's verdict is now raptorpath-wasm/src/lib.rs give_up_verdict, calling raptorpath-core/src/giveup.rs give_up
- *2. formula (code):* 

  ```text
  give up iff age > D(delta) and given_up + 1 <= min(1 - rho, R)*src_total; R = eps*(1 - P_fec(r, eps, W_site, sigma2))
  ```

- *3. paper:* §5.6 now states the declared 1 - rho with R as a gauge (ADR-0084; fec-arq-model.md:1909-1939), not the min the model runs; the §11.3 give-up row
- *4. derivation:* docs/derivations/giveup-law-model.md (owner decision 2026-11-14 item 3, Fable round 1)
- *5. measured in regime?:* bind gauge, rho 0.900-0.999: Bulk 1-rho binds 50/100 (eps .05), 100/100 (eps >= .1); Auto and Realtime R binds 100/100 on every audit cell
- *6. clamp bind:* the min: giveup_law_tests and the UI gate report which argument is smaller, which is not a bind gauge (it does not say whether the budget limited the count)
- *7. inputs honest?:* R inherits R03 (provisional until the sliding per-loss P_fec lands)
- *8. NO-MODE-SWITCH:* none (one formula; rho = 1 is the retain point; the engine seat switch on reliable is deleted, ADR-0098 change (b))
- *9. verdict:* **DEGENERATE(rho inert at Auto and Realtime under the shipped R), DIVERGENT**: giveup_law_tests + UI gate; sim gives up 4-10 (was 23-28) on the harsh cells, 0 at rho = 1; diverges from the engine only for 0 < 1 - rho < R. Ledger wave 2026-12-01 (M review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (M review): the paper pointer is stale; the reported 'bind' is not a bind gauge. The give-up counts above are one seed per cell (the sim's seed is a hash of the cell) (raptorpath-wasm lib.rs:2096 seeds from the bits of eps and p_bg), so each count is one draw; the M review reads the DEGENERATE scope narrower than its string on a 24-seed ensemble (not re-run here; the string is kept, tools/l1/pinned_gauges.py maps it); the page's cartoon law sits at interactive-visualizer.html:3671-3678. Verdict 2026-12-29 (viz-lambda scope step 1): superseded by C14, not repaired; its replacement tests landed with step 7 (raptorpath-wasm giveup_sim_tests, test_visualizer.mjs §4): the lambda = inf one-sided continuity, the absolute lambda* witness and the N = 1 / N = 2 band edges, paper §3.9 'The model'
- *10. fix class, priority:* superseded by C14 (verdict 2026-12-29): the engine seat it mirrored is deleted (ADR-0098 change (b)), so the model's rho block, its 1 - rho budget, the unprovenanced clamp(0.9, 1.0) on custom_rho (lib.rs, constructor), the giveup_budget and shed_budget_residual exports, the page dial and cartoon law and the rho < 1 tests were deleted at step 7 of docs/results/viz-lambda-scope.md (branch viz-lambda-7b), where the model took the shared core law (raptorpath_core::giveup, paper §3.9 'The model'); the row is retired, kept as the record; **P3**, rank 43; depends on R03
- *flags:* measured n/a, gauge partial


### Area: seat

#### G01

**placement split (place_symbol law vs best-goodput pick)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/emit_source.rs:362 source, :795 correction; net/sender_phases.rs:978 NACK resend, :1123 repair margin (main 0c33af95)
- *2. formula (code):* 

  ```text
  rho = 1: place_symbol(.., fate paths) ; rho < 1: select_source_path / select_repair_path[_avoiding]
  ```

- *3. paper:* §11.3 row C1; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: owed (not in the tree): rho1_debt_bounds::c01_placement_split_steps_only_at_rho_1, roadmap model-ledger-corrections; reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 67
- *flags:* measured no, gauge no

#### G02

**SACK release scope (store_sack_release_on, sender_sack_tx)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/sender_policy.rs:628; net/mod.rs:1102
- *2. formula (code):* 

  ```text
  released = SACK-released seqs at rho = 1 ; released = empty at rho < 1
  ```

- *3. paper:* §11.3 row C2; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: the step reaches decision 3's pause through its input |released| (identically 0 at rho < 1), |Delta O| = |released| <= |S ∩ [0, F)| + received_above (the gate is read before the cumulative prune; the earlier [0, received_above] was too tight, G review); owed (not in the tree): sack_release_step_is_bounded, rho1_debt_bounds::c02_sack_release_steps_only_at_rho_1, roadmap model-ledger-corrections; reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 68
- *flags:* measured no, gauge no

#### G03

**multipath hole law scope (recov_mp)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/sender_policy.rs:692
- *2. formula (code):* 

  ```text
  recov_mp = gate && rho1
  ```

- *3. paper:* §11.3 row C3; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: owed (not in the tree): rho1_debt_bounds::c03_recov_mp_steps_only_at_rho_1, roadmap model-ledger-corrections; reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 69
- *flags:* measured no, gauge no

#### G04

**single-path hole law scope (recov_sp, gate default off)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* pre-untangle: net/sender_policy.rs:705
- *2. formula (code):* 

  ```text
  recov_sp = gate && rho1
  ```

- *3. paper:* §11.3 row C4; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: owed (not in the tree): rho1_debt_bounds::c04_recov_sp_steps_only_at_rho_1, roadmap model-ledger-corrections; reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P3**, rank 70
- *flags:* measured no, gauge no

#### G06

**receiver request arms scope (request_law_armed, request_arm; gates default off)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* pre-untangle: net/mod.rs:1048, :1057 via net/sack.rs:36; net/mod.rs:1751
- *2. formula (code):* 

  ```text
  armed = rho1 && gate
  ```

- *3. paper:* §11.3 row C6; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: owed (not in the tree): rho1_debt_bounds::c06_request_arms_step_only_at_rho_1, roadmap model-ledger-corrections; reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P3**, rank 71
- *flags:* measured no, gauge no

#### G07

**Copa plain delivery feed scope (plain_inorder)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* pre-untangle: net/mod.rs:938
- *2. formula (code):* 

  ```text
  fed iff rho1 && plain && in-order && gate
  ```

- *3. paper:* §11.3 row C7; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: owed (not in the tree): rho1_debt_bounds::c07_copa_plain_feed_steps_only_at_rho_1, roadmap model-ledger-corrections; reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P3**, rank 72
- *flags:* measured no, gauge no

#### G08

**object-corner domain refusal below rho = 1** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* config.rs:337 (inside resolve; no check_window_rho function on main); runtime conjuncts net/mod.rs:632, :646, :647, :1206 (live, counted by tests/rho_deny_list.rs)
- *2. formula (code):* 

  ```text
  out_of_order refused iff rho < 1 (config time); coded_only / generation / systematic are removed keys (untangle D1)
  ```

- *3. paper:* §11.3 row C8; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: a per-site bounding test was owed here; it is moot since the rho < 1 seat is deleted (roadmap model-rho-seat-delete); allowlisted once in tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the row described the unbuilt branch state; on main the runtime conjuncts are live and the refusal is inline; derivation now cites docs/derivations/rho-step-sites.md (on main since 2026-11-20)
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P3**, rank 73
- *flags:* measured no, gauge no

#### G09

**receiver reorder buffer seat (never-pass buffer vs hold/expiry/force-drain)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/receiver.rs:163; net/reorder.rs:90, :127, :200
- *2. formula (code):* 

  ```text
  rho = 1: never pass, never expire, never force-drain ; rho < 1: hold H_hold, expiry, force-drain at max_buffered
  ```

- *3. paper:* §11.3 row C9; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: a per-site bounding test was owed here; it is moot since the rho < 1 seat is deleted (roadmap model-rho-seat-delete); reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): loc lines refreshed on main 0c33af95. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist (owed for C9-C11 by rho-step-sites.md §5); fix_class superseded by rho-step-sites.md §1.1
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 74
- *flags:* measured no, gauge no

#### G10

**delivery on a full consumer channel (hold vs drop)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/receiver.rs:172; net/delivery.rs:66
- *2. formula (code):* 

  ```text
  rho = 1: hold ; rho < 1: drop (not counted in G_rx)
  ```

- *3. paper:* §11.3 row C10; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: a per-site bounding test was owed here; it is moot since the rho < 1 seat is deleted (roadmap model-rho-seat-delete); reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist (owed for C9-C11 by rho-step-sites.md §5); fix_class superseded by rho-step-sites.md §1.1
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 75
- *flags:* measured no, gauge no

#### G11

**receiver shed hold arm (recv_shed_on)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/receiver.rs:183
- *2. formula (code):* 

  ```text
  armed iff !rho1 && in-order && reorder buffer && unified shed gate; hold = SRTT/2 within eps_recv budget
  ```

- *3. paper:* §11.3 row C11; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: a per-site bounding test was owed here; it is moot since the rho < 1 seat is deleted (roadmap model-rho-seat-delete); reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist (owed for C9-C11 by rho-step-sites.md §5); fix_class superseded by rho-step-sites.md §1.1
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 76
- *flags:* measured no, gauge no

#### G12

**receiver hole timer (refresh vs give-up)** (none on main once rho-seat-delete merges: the rho < 1 seat is deleted (ADR-0098 change (b), 2026-12-27); row kept as the record)

- *1. location:* net/receiver.rs:734, :860
- *2. formula (code):* 

  ```text
  rho = 1: re-advertise at hole_nack_refresh ; rho < 1: hold expiry
  ```

- *3. paper:* §11.3 row C12; §5.1 'The flag leaves'; ADR-0084 Amendment 1 item 4
- *4. derivation:* docs/derivations/rho-step-sites.md (on main since 2026-11-20) gives this site a form with no rho comparison, its reason check, a pin and a red-first test
- *5. measured in regime?:* not measured as a step; recorded by its bounding test once it exists
- *6. clamp bind:* n/a
- *7. inputs honest?:* n/a
- *8. NO-MODE-SWITCH:* none: the bit is deleted (was MODE-SWITCH(live) on the window_reliable flag)
- *9. verdict:* **OK**: 2026-12-27 (ADR-0098 change (b)): retired with the seat; the 15 rho = 1 sim preset traces and the Realtime trace (run at rho = 1) are byte-identical across the deletion, so the rho = 1 arm is unchanged. Before: a per-site bounding test was owed here; it is moot since the rho < 1 seat is deleted (roadmap model-rho-seat-delete); reader count pinned by tests/rho_deny_list.rs. Ledger wave 2026-12-01 (G review): the named rho1_debt_bounds test does not exist, and no plan owes it now (rho-step-sites.md §5 re-cut owes the file for C9-C11 only); this site has no per-site bound today
- *10. fix class, priority:* done: deleted with the rho < 1 seat (ADR-0098 change (b), branch rho-seat-delete, 2026-12-27): the window_reliable bit and every name derived from it are gone, only the rho = 1 arm exists, so nothing selects it and no bound is owed; the reader count is 0 in tests/rho_deny_list.rs (only the removed-key tombstones remain, each a startup error); **P2**, rank 77
- *flags:* measured no, gauge no

<!-- END:rows -->

# VM guard: the Copa queue target from the dial, m_q = 1 + q(δ) (rate-hint-queue-target), registration DRAFT

Status: DRAFT until the tag `hintq-frozen`; no VM contact before it. Law change (one change per VM session, CLAUDE.md). Form: `guard-offbulk.md`
**offbulk-v3** (U at the stage's δ, paper §9.1, `tools/l1/uscore.py`), law variant, one candidate. Node
`rate-hint-queue-target`; ledger K01; paper §8.2 and A.7; owner decision 10. Owner rule 2026-12-14 (via the
coordinator): a preset may move if U at its δ scores SAME or better; only a broken rail (TRADE) goes to the owner.

## 0. Short answer

- **Arms.** B = main `182b0d87` (current head; the draft's `68ad79a8` was the merge base); C = branch `hint-queue-target` merged with main (`426cd44f`; engine commit `74c8086e`; later commits are tests,
  docs and roadmap). Only C against B; 12 + 12 per cell, seeds 42 and 7, exact null.
- **The change.** The legacy Copa backoff threshold `d_q > (m_q − 1)·queue_floor + 2·max(jitter)` reads
  m_q(δ) = 1 + q(δ) from the contract δ (`delta_price`) instead of the hint table 1.08 / 1.125 / 1.25. Named
  points: Bulk 1.25 → 1.10, Auto 1.125 → 1 + 1/15, Realtime 1.08 → 1.05. It moves every named point (Bulk too).
- **Scored (v3):** U@δ at A c2, A c8, R, M and Q; rails at every scored pool; the gauge `scw=` acting; the family as
  the no-regression check.
- **Budget:** as `reg-resend-same-rules.md` §5 (same stages): session worst 15 790 s (4.39 h), `LD_HARD` launch +
  4.75 h.

## 1. Seats

| seat | build | arm |
|---|---|---|
| BASE | main `182b0d87a37e0d298aa50806c02b9c92dfebbc33` | B |
| CAND | branch `hint-queue-target` merged with main, `426cd44f66d8d0c58f3605bf09f676e37cfbc913` (engine commit `74c8086e`; the engine diff against main is byte-identical to the branch's against its merge base, md5 73924aba...; main + the paper commit `a226325e` + the engine commit; the commits after it touch `raptorpath/src/scheduler/tests.rs`, `docs/` and the roadmap only) | C |

- Engine diff: `raptorpath/src/scheduler/{copa,path}.rs` (`queue_target_mult(δ)`, its two callers, the
  `copa_queue_mult` accessor). Commit line `binid: expected-change`. No env switch.
- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine; `RWM_DELTA` on M
  only. No seat string: the change adds no token (the gauge is the existing `scw=`).

## 2. The change, the gauge, the prediction (written before any VM row)

**Formula** (paper §8.2): `m_q(δ) = 1 + q(δ) = 1 + (b(δ) + 1)/30`; backoff iff
`d_q > q(δ)·queue_floor + 2·max(jitter_est, win_jitter_est)`. q cited (RFC 8289 §3.2 via `codel_setpoint_q`, §6.1),
b a declared dial, the floor and jitters measured. The threshold's 0.1 ms clamp binds only below a 1–2 ms queue floor;
no VM cell is that short.

**Where it acts on the shipped machine** (bbr_rs + hand-off gate): Copa's cwnd gates neither intake nor the substrate;
it is read by placement's queue term (`I/W·s`) and by the spare (`cwnd − in_flight`) that clamps repair (K04). So the
move reaches the wire at N = 2 (placement) and wherever repair is sent (spare clamp).

**Host sim screen** (fresh Docker volumes, main `68ad79a8` against `74c8086e`; prediction written first,
`scratchpad/hqt/predict-A.txt`):
- `sim_preset_identity`: 22 of 30 cells byte-identical; the 8 that differ are all ρ = 1 cells: Auto N = 2 (c2,
  lossy), Bulk N = 2 c2, Realtime N = 2 (c2, lossy) and Realtime N = 1 (c2, c2_nodiag, lossy_legacy). Every ρ < 1
  cell is identical.
- `sim_full_store` c8 two legs, pool 128 (W256), seeds 301–310, no place-window seam: every row differs. U@δ
  (uscore, paired by seed, n = 10):

| arm | δ | dln g | dln d | class | rails (g, d) |
|---|---|---|---|---|---|
| Bulk | 0.005 | +0.0006 | −0.0035 | SAME | ok (1.0003, 1.0008) |
| Auto | 0.5 | −0.0030 | −0.0272 | SAME | ok (0.9983, 0.9868) |
| δ = 5 (Auto carrier) | 5 | −0.0018 | +0.0089 | SAME | ok (0.9987, 1.0169) |
| Realtime (acked) | 50 | +0.0000 | −0.0117 | SAME | ok (1.0000, 0.9776) |

- The Realtime full-store rows never end (each idles to the 120 s limit after the whole object is acked in order), so
  for them g = 600 MB / the first client tick at which the in-order ack reached its final value, and d = the in-order
  delay mean over the ticks up to that tick (the idle tail cut: it grows with t and would bias whichever arm finishes
  first).
- Realtime, `sim_rt_identity` (paced 6 Mbit/s, two legs, 1 % loss, ρ < 1, seeds 301–308): see §2.1.
- Gauge `scw=` (Copa cwnd per path, per-row median, median over rows; B → C): Bulk p0 780 → 512, p1 2 764 → 1 045
  (the MAX_CWND pin 0.224 → 0); Auto 534 → 483, 712 → 623; Realtime p0 1 782 → 1 648 (p1 pinned at 10 000 on
  0.86 of ticks on both); δ = 5 527 → 528, 717 → 687.

### 2.1 Realtime paced cell

`sim_rt_identity`, seeds 301–308, ρ < 1: all 8 logs differ, every row completes on both arms, completion time identical
to the millisecond (virt 41.285–41.305 s), so goodput (5.810–5.813 Mbit/s) and the in-order delay reading are equal to
four digits (in-order delay mean 13.6–13.8 ms on both, from the client's `[DIAG]` ticks, cum > 100 as
`sim_full_store`'s filter: the server's lines read cum=1/0/1): U@50 class **SAME**, rails ok (1.0000, 1.0000).

### 2.2 VM predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| gauge `scw=` (per-row median per path, C against B, one-sided down; "ran" = printed) | A c2, A c8, R, Q, M | **down** where cwnd is not pinned at MAX_CWND; at c2 the pin binds 59–76 % of ticks on main (ledger K01), so the c2 move is the unpinned share's | ACTS; without it `GUARD-BLIND` |
| U@δ | A c2 (0.5), A c8 (0.5), R (50), M (0.05), Q (50) | **SAME** at every pool (no sign at the band ends or δ) | v3 family |
| rails | every scored pool | goodput ≥ 0.95, in-order delay ≤ 1.25: **hold** | a break is TRADE (owner) |
| readouts: goodput, coded share, in-order delay | A c8, Q, M | goodput **none**; coded share **none or down** (less spare → the spare clamp cuts repair); in-order delay **none** | `HOLD-UNPREDICTED` on an unpredicted move |
| G (Bulk, plan 41d) | c1s, c1d, c2, c8 | none: Bulk sends no repair; placement is the only path, single-leg cells unchanged by construction except through the anchor-floor-bound cwnd | reported |
| absolute clauses | all | in band | as the form |

- Magnitude: the sim's Auto c8 rows move goodput −0.3 % and in-order delay −2.7 %, both inside the VM's d80. No VM
  outcome is claimed beyond SAME.

## 3. Stages and cells (form §2; n and row lengths unchanged)

| stage | cell | arms | n |
|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, C | 12 per cell |
| A | c2-100, c8-100, Auto, ρ = 1, 600 MB, timeout 200 s | B, C | 12 |
| R | c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s | B, C | 12 |
| Q | c8-100, Realtime, ρ = 1, 100 MB, timeout 150 s (two legs) | B, C | 12 |
| P | c2-100, Auto, paced 70 Mbit/s, ρ = 1 | B, C | 12 |
| M | c2-100, `RWM_DELTA=0.05`, ρ = 1, 600 MB | B, C | 12 |

Extension C (continuity through the presets) is not run: m_q's ±2 % continuity is exact by construction and pinned by
`queue_target_mult_is_one_plus_q` and `tests/queue_target_routing.rs` (through the scheduler wiring at
δ_p·{0.98, 1, 1.02}). E is not run: the law reads no ρ.

## 4. Merge rule

Owner, 2026-12-14: merge if U@δ is SAME or better at every scored pool and no rail breaks; a broken rail, or the ladder's
TRADE exit, goes to the owner. `FAIL`, `ABS-FAIL` and `HOLD-CONFIRM` block. `GUARD-BLIND` and `HOLD-UNPREDICTED` are
reported.

## 5. Budget

As `reg-resend-same-rules.md` §5: installs 260 s, G 2 930, A 3 840, R 720, Q 720, P 1 800, M 1 920, replacements
3 600; worst 15 790 s (4.39 h); `LD_HARD` launch + 17 100 s; rehearsal `LD_HARD` launch + 12 600 s.

Bounds, stated outside the block (the parser reads the block line as a list): K01 clamp [8, 10000] (bind gauge `scw=` at 10000, scan.py); the anchor floor 0.85 bdp and the 0.1 ms threshold floor (both BIND-UNREAD; no VM cell has a queue floor below 2 ms).

## 6. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v3)
- Variant: law; change: hint-queue-target 74c8086e; fixes: rate-hint-queue-target; ledger rows: K01; default-off arm: no
- BASE: main 182b0d87a37e0d298aa50806c02b9c92dfebbc33; CAND: 426cd44f66d8d0c58f3605bf09f676e37cfbc913; engine tree: (at the rehearsal)
- Changed law: scheduler/copa.rs::queue_target_mult; formula in the paper at §8.2 and A.7 (CLAUDE.md formula-first)
- Law gauge: token scw= ran present direction down; ACTS cells A/c8-100, Q/c8-100, R/c2-100, M/c2-100
- Bounds in the closure: none
- Stages: core A, R, P, M, Q; G; no extension (hand-written closure: K01 → K04 spare, K05 placement; reads: multipath, delta)
- Headroom (rule 16): as reg-resend-same-rules.md §3 (same cells)
- Trade clauses: none
- Decision readouts: goodput none; coded share none or down at A c8, Q, M; in-order delay none
- Absolute clauses: held cells at this date as the form; fixes an owed input? no
- Predictions: U@δ SAME at A c2, A c8, R, M, Q; rails hold; scw= down
- Budget: §5; worst 15 790 s; LD_HARD launch + 17 100 s; sessions 1
- Sessions: 1 = G, A, R, P, M, Q (replacements 6, hard 4.75)
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; N_PERM 10 000; seed 4141
- null: exact
- order: randomised 7621

## 7. Amendment a1 (doc only, 2026-12-14, before the session is scored; no clause, stage, seat or `tools/l1` change; scoring unchanged)

From the registration's author (coordinator), after the freeze:

1. **Stage C is owed.** The closure reads delta, so `guard-offbulk.md` §2.2 requires stage C (c2, and c8 when multipath is read). It does not fit the 5 h cap with G, A, R, P, M, Q. Decision: no waiver. Stage C runs as its own follow-up session right after this one, from the same frozen seats (BASE `182b0d87`, CAND `426cd44f`, the binaries recorded by the rehearsal), and the merge waits for both sessions. §3's sentence that extension C "is not run" is superseded by this item.
2. **How to read R and Q.** The host sim's Realtime SAME (§2, §2.1) came from rho < 1 rows. R and Q are rho = 1 and are less supported by the sim than A and M: their predictions (SAME, rails hold) are not backed by a rho = 1 Realtime sim row, and a move there is a finding, not a surprise the sim should have caught.
3. **Citations.** The "Owner rule 2026-12-14" and "Owner, 2026-12-14" lines (header and §4) stand for the 2026-12-09 U form (`guard-offbulk.md` §3.7, scored at the stage's delta) and the coordinator's brief for the merge rule (U SAME or better and no broken rail merges; a broken rail goes to the owner).

## 8. Amendment a2 (doc only, 2026-12-15, before the session is scored; no clause, stage, seat or `tools/l1` change; scoring unchanged)

From the registration's author (coordinator), carrying the branch onto main (`hintq-main`):

1. **Deviation from a1 item 1 ("the merge waits for both sessions").** The VM harness has no stage C table, so stage C cannot be run as a VM session. The host sim stands in for it: the stage-C arms (the preset nudges, below) run in the sim on CAND only, and the merge reads that result instead of a VM stage C. This is a deviation from a1, not a waiver of the stage: a VM stage C remains available if the sim shows anything.
2. **The sim stage-C arms.** At each named point (Bulk 0.005, Auto 0.5, Realtime 50) run `RWM_DELTA` = delta/1.02 (BASE of the pair) against delta x 1.02 (CAND of the pair), on CAND (`hintq-main`) only, with seeds 301-306, on two cells: the saturated c2 cell (`sim_preset_identity`'s N = 2 c2 cell, rho = 1; the file's 20 MB object, link and seed 42 replaced by seeds 301-306) and the two-leg c8 cell (`sim_full_store`, W256, pool 128, no place seam). Each pair is scored with `tools/l1/uscore.py` at the preset's delta (band k = 10).
3. **Prediction, written before any row.** SAME at all six (preset, cell) pairs: no sign at the band's low, mid or high price, rails hold (goodput ratio >= 0.95, in-order delay ratio <= 1.25). A +-2 % nudge of delta moves m_q = 1 + q(delta) by a fraction of a percent, continuously across the preset point; there is no branch on delta or rho in the law. WORSE, LOSES-PARTIAL or TRADE-loses at a preset nudge is a behaviour step across a preset (CLAUDE.md, the no-mode-switch invariant): stop and report, no merge.
4. **Result (2026-12-15; `hintq-main` at `d800b61f`, fresh Docker volume, seeds 301-306, BASE = delta/1.02, CAND = delta x 1.02, `uscore.score` at the preset's delta).** All six pairs SAME: no sign at the band's low, mid or high price, rails hold. The prediction held.

| cell | preset (delta) | dln g | dln d | dU | p | signs | class | rails (g, d) |
|---|---|---|---|---|---|---|---|---|
| c2 | Bulk (0.005) | -0.0006 | -0.0001 | -0.0006 | 0.625 | 0/0/0 | SAME | ok (1.0006, 0.9474) |
| c2 | Auto (0.5) | -0.0055 | -0.0574 | +0.0232 | 0.438 | 0/0/0 | SAME | ok (0.9967, 0.9865) |
| c2 | Realtime (50) | -0.0125 | +0.0069 | -0.3561 | 0.688 | 0/0/0 | SAME | ok (0.9836, 1.0046) |
| two-leg W256 | Bulk (0.005) | +0.0009 | -0.0105 | +0.0009 | 0.438 | 0/0/0 | SAME | ok (1.0014, 0.9773) |
| two-leg W256 | Auto (0.5) | -0.0006 | -0.0249 | +0.0118 | 0.563 | 0/0/0 | SAME | ok (0.9997, 0.9687) |
| two-leg W256 | Realtime (50, acked) | +0.0000 | -0.0777 | +3.8874 | 0.156 | 0/0/0 | SAME | ok (1.0000, 0.9232) |

   How the cells were run. The c2 cell is `sim_preset_identity`'s N = 2 c2 cell (both legs `100,5,3,0.0253,1500000,2`, 20 MB, rho = 1 at every point) run through a scratch copy of `sim_full_store`'s row harness (not committed) so that the seed varies and g and d are read as in the full-store rows: the preset test itself has a fixed seed and prints no delay. `RWM_DELTA` is the only difference between the two arms of a pair. The two-leg Realtime rows never end (they idle to the 120 s limit with the object acked), so g and d are read as in §2 (g = 600 MB / the first client tick at which the in-order ack reached its final value; d = the in-order delay mean up to that tick). With six pairs the signed-rank test cannot reach p <= 0.05 unless all six agree in sign, so a SAME here excludes a step the size of the +-2 % nudge's own noise, not a smaller one; the pairs' dln g and dln d are small and of mixed sign.

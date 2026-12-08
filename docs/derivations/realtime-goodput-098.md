# Realtime goodput to 0.98 of the legacy machine under `bbr_rs` plus the hand-off gate (design)

**Status:** design and sim screen, 2026-12-05. Docs only: no engine change on this branch. Base `rejoin-on-flip`
`3adabc4d` (ships the flip, ADR-0086). The candidate was built for the screen only, on a local prototype branch; its
diff and the screen's test file are stored beside this doc (`realtime-goodput-098/`). No VM.

**Question.** The stack session read Realtime c2 goodput S/B 0.9664 (stage R, 100 MB, n = 12, p 4.5e-05); the owner's
target is 0.98, and ADR-0086 records the −3.4 % as no-mode-switch debt (node `cc-defect-gate-spare-turn-size`).
What loses the 3.4 %, which fix is one formula continuous in δ with no hint branch, and what goes to the VM?

**Tags.** [rows] VM rows of the stack session, read by `realtime-goodput-098/read.py` (the same reader as the sim;
it reproduces the scorer's in-order delay to the printed digit: B 101.8, R4 117.0, S 29.69 ms); [score] the stack
session's score text; [code] `rejoin-on-flip` source; [sim] the sim rows of §5; [inferred] reasoning on the others.

## 0. Answer

1. **Mechanism.** The whole 3.4 % is the repair share. The gate lets the law's start-up repair through at Realtime
   because the Realtime producer turn is one symbol: batching is switched off by a hint equality
   (`¬use_packing`), and the gate's repair clamp latches per turn. The clamp therefore binds 0.016 at Realtime and
   0.990 at Auto on the same link (§1). The sim reproduces both the mechanism and the step (§6.1).
2. **Chosen formula: C1, batching at every δ** (§2.1). It drops `¬use_packing` from `emit_batch_on`, with b = 64.
   Nothing in it reads δ, ρ or the hint.
3. **Screen (§6), scored as registered.**
   - **Hold:** the executes lines E1–E3, the goodput lines G1–G4 (predicted VM S′/B **1.14–1.16**), the cross-carrier
     line C2x, identity I1, headroom H1.
   - **Fails as registered:** C1x, on one reading. The candidate's coded share at δ = 51 reads +4.7 % relative on the
     median: 0.0092 against 0.0088, an absolute 0.0004 on a share that is now near 0. Goodput is within 0.02 %.
     Seeds 1 and 7 are bit-identical to the preset.
   - **Not readable:** the base validity witness D0 fails narrowly (legacy/S delay 1.98 against the registered 2), so
     the delay lines are directions only.
   - **Post hoc:** the frame window's registered rule finds no gap on the candidate; read post hoc, F1 and F2 fail.
4. **Directions the owner must see before any VM time.**
   - On the saturated Realtime cell, the sim's in-order delay rises from 33 to 59 ms. That is 0.87 of `bbr_rs`
     alone, so most of the gate's delay gain is gone in the sim.
   - Realtime frames above β lose most of their repair (0.15–0.55 of R4's), and their delay rises 18–66 %.
   - That is §6.8's "bursts with headroom" limit, now reaching Realtime as predicted.
5. **Recommendation.** By its registered decision rule C1 does not go to the VM: C1x failed. The C1x failure is not
   a mode step; it is a relative tolerance on a near-zero share. Whether to re-register that line with an absolute
   floor is the coordinator's call. The delay and frame directions are the owner's call (§4). **C1 is not built.**
   The goodput target alone is met by a wide margin, and only through the delay trade.

## 1. Mechanism

### 1.1 The rows (stack session 2, stage R; medians of 12 rows) [rows, score]

| arm | goodput Mbit/s | coded share (whole row) | cod/src 0–2 s | 2–5 s | ≥ 5 s | source at 2 s | at 5 s | source rate after 5 s | in-order ms | `spare_bind` | turns per 0.25 s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B (legacy: quinn BBR, gate off) | 68.55 | 0.1889 | 0.154 | 0.267 | 0.248 | 37 780 | 89 400 | 17 290 | 101.8 | – | 4 525 |
| R4 (`bbr_rs`, gate off) | 67.99 | 0.2000 | 0.152 | 0.296 | 0.260 | 37 690 | 88 040 | 17 050 | 117.0 | – | 4 453 |
| S (`bbr_rs` + gate, the default) | 66.25 | 0.2154 | **0.287** | **0.309** | 0.257 | **32 920** | **82 770** | 16 970 | 29.7 | **0.016** | 4 423 |
| Auto c2, S (stage A, for contrast) | 89.31 | **0.0064** | 0.020 | 0.005 | 0.006 | | | | 48.8 | **0.990** | 359 |

1. **The whole loss is the repair share.** Goodput tracks the source share of the symbols sent: S/B
   (1 − 0.2154)/(1 − 0.1889) = 0.9673 against the measured 0.9664. Link busy, framing and netem loss are each within
   0.2 % (the 69b decomposition, `gate-realtime-goodput.md` §1, holds on the stack rows too).
2. **The gate's part is 2.6 %, `bbr_rs`'s 0.8 %.** R4/B 0.9917 × S/R4 0.9745 = 0.9664 [score]. R4 starts like B
   (source at 2 s 37.7 k against 37.8 k) and pays a little steady repair (0.260 against 0.248 after 5 s).
3. **The gate's part is start-up repair.** S sends 0.29–0.31 repair per source in 0–5 s against 0.15 and 0.27 on B,
   and is 4.9 k source symbols behind B at 2 s and 6.6 k behind at 5 s. After 5 s S's repair (0.257) is R4's.
   Time split (one row of 202 k source symbols): the 5 s deficit costs 6.6 k / 17.0 k/s ≈ 0.39 s of a ≈ 11.5 s row,
   the slower steady rate ≈ 0.11 s; start-up is about three quarters of the loss [inferred from the medians].
4. **Why the gate lets start-up repair through at Realtime and not at Auto: turn size.** Under the gate the clamp is
   r_eff = min(r_law, spare), and spare_i is a per-turn latch: 0 iff path i refused a waiting first send in the last
   completed producer turn (paper §6.8, `hoff_gate.rs` `begin_turn`) [code]. At Auto a turn drains up to 64 queued
   packets and ends at a closed gate, so nearly every first send follows a refusal: `spare_bind` 0.990, 359 turns
   per tick, repair 0.006. At Realtime the turn is one symbol, because batching is switched off by the hint
   (`emit_batch_on = emit_batch ∧ reliable ∧ ¬coded_wire ∧ ¬use_packing`, `use_packing = hint == Realtime`,
   `sender_policy.rs:684, 743`): 4 423 turns per tick, a turn rarely meets B ≥ β, `spare_bind` 0.016, and the clamp
   never binds [rows, code]. The sim proof (`gate-realtime-goodput.md` §11) showed the bind follows turn size at a
   fixed hint (Auto, burst 1..64: 0.078..0.998) and that Realtime reads as Auto with one-symbol turns.
5. **What the open clamp lets through is the law's start-up output (D2).** R04's saturation cap reads "no cap"
   until the report task's second tick (≈ 3.5 s on the VM), so the anchor term sits at the 0.5 `max_overhead` cap
   (`gate-realtime-goodput.md` §3.3). On B, Copa's cwnd clamp hides it (it binds on 71 % of first-2-s ticks); the gate
   replaces Copa's clamp with its predicate, which at one-symbol turns does not bind. So the loss needs both:
   D1 (the hint-keyed turn size, a no-mode-switch defect) opens the clamp, D2 fills it.
6. **The step is a no-mode-switch defect, not a trade between two correct behaviours.** On the same c2 link the
   repair clamp binds 0.99 at Auto and 0.016 at Realtime, and the only difference on that path is a hint
   equality. Paper §6.8 derives "c2 saturated: 0" for every hint.

### 1.2 The sim baseline (rows read before the registration, mechanism only)

Read before the registration, mechanism only: base rows `r_leg`, `r_r4`, `r_s`, seeds 42, 7, 1 (§6.1, base columns). S sends
0.24–0.33 repair per source in 0–2 s against R4's 0.13–0.14. S is 3.6–6.3 k source symbols behind R4 at 2 s, with
`spare_bind` 0.005 at 5 220 turns per tick, and its whole-row coded share is 0.176–0.188 against 0.159–0.167. The sim's
legacy machine starts with R4's repair but not with R4's source (36.5 k at 2 s), as the registration notes.

## 2. Candidates

Each is one formula over the dials with no hint, δ or ρ comparison in the changed code.

### 2.1 C1: batching at every δ (retires the `¬use_packing` conjunct; chosen)

**Sentence.** *The sender emits already-queued intake in bursts at every point of the dial; the repair clamp keeps
reading how the last turn ended.* (This is the batching half of `hint-keyed-continuous.md` §4.3, on its stated
fallback quantum of 64, the order that section recommends.)

```text
emit_batch_on = gate_emit_batch ∧ reliable ∧ ¬coded_wire                      (was: … ∧ ¬use_packing)
n_turn        = min( q_intake , b , k_gate , k_store , k_tokens )            first sends per producer turn
spare_i       = 0 if path i refused a waiting first send in the last completed turn, else +∞    (§6.8, unchanged)
r_eff         = min( r_law(δ, ρ, ε̂, …) , max_i spare_i )                     (§6.8, unchanged)
```

| symbol | provenance |
|---|---|
| q_intake | measured: packets already queued in the TUN intake (`tun.try_read_packet`); the burst never waits for one |
| b | declared: `RWM_EMIT_BURST` = 64 (status §8, the shipped quantum at Bulk and Auto); F03's τ_b(δ) = q(δ)·RTprop_min (`burst-bound.md` §3) is its derived successor and needs an honest RTprop (E03) |
| k_gate | §6.8: the first send at which B_i ≥ β_i on every active path (`check_live` before each read, unchanged) |
| k_store, k_tokens | the existing contracts: the pooled store backstop and the `cc_pace` bucket, checked per symbol (unchanged) |
| gate_emit_batch | an arm (`RWM_EMIT_BATCH`, default on), not a dial |
| reliable | ρ = 1: the ρ conjunct is **not** retired here (ADR-0084 C5, ledger S09's other half; §2.4) |
| coded_wire | a wire format (generation mode), not a dial |
| the packer | unchanged: at Realtime each burst read goes through `packer.push`, as one read does today; the packer's own hint key (`use_packing`) and the 512 B symbol (P6) stay recorded debt |

What else the conjunct moves at Realtime [code]: the derived taper/span math refreshes once per burst (≤ 64 symbols
or 50 ms, `TAPER_CACHE_MAX_AGE_US`) instead of per symbol, as at Bulk and Auto; the A* anchor is still fed per
symbol, and the predicate is applied per symbol outside the cache (`emit_source.rs` after the taper block), so the
cache cannot leak repair into a closed turn. The `[DIAG]` burst gauge (`eb_bursts`, `eb_depth`, `eb_end`) starts
printing at Realtime. The legacy machine at Realtime batches too (the conjunct is not gate-keyed).

**Shape.** n_turn reads no δ, ρ or hint: constant in δ, so the ±2 % test is exact equality of the formula, and the
named Realtime point and Auto with `RWM_DELTA = 50` take the same turn size. The discrete output is a symbol count
between 1 and b. No new clamp; the existing clamp (`spare_bind`) is the bind gauge.

**Predicted (VM, stage R, against B)** [inferred from §1.1's Auto contrast and the decomposition]:
- `spare_bind` 0.016 → ≥ 0.9; turns per tick 4 423 → below 1 500; `eb_bursts` > 0 (0 today).
- Coded share 0.2154 → ≤ 0.03, start-up and steady alike (Auto reads 0.006).
- **Goodput S′/B 1.10–1.22** (useful share 0.97–0.99 against B's 0.811, times Auto's goodput-to-useful factor 0.99).
- **In-order delay up, 29.7 → 30–60 ms**, and below 0.6 × B's 101.8 ms. Repair at Realtime bought delay on a
  saturated link; with it off, losses wait for a resend round, as at Auto (48.8 ms, 1 196 B symbols, 600 MB). This is
  the price of continuity: Realtime moves onto the machine Auto already runs. It is stated for the owner, not hidden.
- CPU per GB down at Realtime (batching saved 12–35 % of client CPU per GB at Bulk, status §8).
- Bulk and Auto: identical (the conjunct is already true there).
- Realtime with headroom (paced, call rate): no change while turns end dry (no refusal, spare +∞).
- Known risk, registered as a screen cell: **frames above β with headroom** (§6.8's registered limit). A frame of
  k > β packets now drains in bursts that end at a closed gate, so the next turn reads spare = 0 and the frame can
  lose its repair while the link idles. Auto has this today; Realtime will inherit it. If the screen shows it, the
  fix belongs to β (§6.8's open bucket term), not to the turn size (§2.3).

### 2.2 C2: T-send (removes D2 only; not chosen)

```text
t_sym = 1 / x̂_send,i(t),   x̂_send,i(t) = Σ_{b ∈ B_i(t)} c_b / Σ_{b ∈ B_i(t)} Δt_b   once Σ Δt_b ≥ H/4,   H = clamp(8·SRTT, 0.5 s, 10 s)
```

Provenance and shape: paper §4.4 on branch `rate-startup-tsend` (`baadfa83`), `rate-startup-tsend.md` §2. Its
registered sim screen (base `main` `80f855f1`, so not this base) read bbr_rs + gate Realtime goodput ×1.020–1.034
and the legacy machine ×1.011, both through start-up repair [sim, cited].
- **Predicted S/B on the VM: 0.975–0.99.** Against today's legacy binary 0.9664 × (1.020–1.034) = 0.986–0.999; but
  T-send moves the legacy arm too (every arm reads R04), so against the same binary's legacy 0.975–0.988. The stack
  rows bound it from the other side: a start-up as good as R4's leaves S's steady rate (0.984 of B after 5 s), about
  0.98–0.99. Marginal against 0.98.
- **Delay: unchanged** (the steady repair stays).
- **It does not retire D1**: the clamp still binds 0.99 at Auto and 0.016 at Realtime. The no-mode-switch debt stays,
  and a later D1 fix makes T-send invisible on saturated cells (the clamp holds repair at 0 there). T-send is worth
  shipping for its own reason (R04 cold for 3.5 s on every arm), on its own guard; it is not this node's fix.

### 2.3 C3: a horizon predicate (W-pred), fallback only

```text
spare_i(t) = 0 if a waiting first send was refused on path i in (t − H_i, t], else +∞
```

H_i has no derivation (`gate-realtime-goodput.md` §6.1: L_i is a candidate, refusal spacing is set by ack wakes). It
removes D1 like C1 and has the same frame limit, worse (it holds spare = 0 for H after each refusal), and it adds an
underived constant. It is listed because it is the other way to make the clamp turn-size-free; C1 dominates it.

### 2.4 Not in scope, named

- **The ρ conjunct** (`reliable` in `emit_batch_on`): at ρ < 1 turns stay one symbol at every hint, so the same clamp
  step survives at ρ < 1. Retiring it is ADR-0084 C5's rewrite (`rho1_debt` scaffolding, `tests/rho_deny_list.rs`),
  which needs the ρ < 1 intake law (§6.8's three-knob T) first. C1 leaves it as recorded debt and the screen reads
  it (§3, `rho_nl_s`).
- **Packing and symbol size** (`use_packing` as the packer switch, 512 B at Realtime): S09's packing half and P6, with
  their own owner questions (`hint-keyed-continuous.md` §4.3–4.4).
- **The legacy machine's Realtime start-up (D2)**: T-send, its own node.

## 3. Sim screen: registration (written before any candidate row)

**Binaries.** Base = `rejoin-on-flip` `3adabc4d` + the test file `tests/sim_rt098.rs` (local commit `6c93de75`,
test only). Candidate = base + C1 (local commit `2a2ea338`; diff `realtime-goodput-098/c1.diff`). Docker
`rust:1-slim-bookworm`, `--release --features sim,test-seams`, `RUSTFLAGS="--cfg tokio_unstable"`,
`CARGO_INCREMENTAL=0`. One path, c2 as the VM's netem (`SIM_LEG0=100,5,3,0.0253,1500000,2`). Readings: `read.py`
over the child logs (data sender's lines only).

**Cells** (`sim_rt098.rs`; machine leg = `RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`, r4 = `bbr_rs`, gate 0, s = `bbr_rs`, gate 1):

| cell | hint, ρ, size | machine | role |
|---|---|---|---|
| `r_leg`, `r_r4`, `r_s` | Realtime, 1, 100 MB | leg, r4, s | stage R analogue |
| `r_s_d49`, `r_s_d51` | Realtime, 1, 100 MB, `RWM_DELTA` 49, 51 | s | ±2 % at the Realtime point (δ_RT = 50) |
| `x_auto_d50` | Auto, 1, 100 MB, `RWM_DELTA=50` | s | the Auto carrier at Realtime's δ (one machine at one dial point) |
| `a_s`, `a_s_d049`, `a_s_d051` | Auto, 1, 60 MB (δ 0.5, 0.49, 0.51) | s | identity and ±2 % at Auto |
| `k_s` | Bulk, 1, 60 MB | s | identity |
| `p70_s` | Realtime, 1, 30 MB, fed at 70 Mbit/s | s | headroom |
| `f200_s`, `f200_r4`, `f400_s`, `f400_r4` | Realtime, 1, 2.8 s lead-in then k = 200 / 400 chunks every 33 ms | s, r4 | frames above β with headroom |
| `rho_nl_s` | Realtime, ρ < 1, 40 MB, loss-free | s | the ρ conjunct (not retired) |

**Seeds** 42, 7, 1 on every cell except the frame cells (42, 7: their frame clock starts at a wall-time stamp,
`perf.rs:387`, so they are not reproducible run to run; `gate-realtime-goodput.md` §11.2).
**Verdict rule.** A line holds if it holds on the median over the seeds and on at least 2 of 3 seeds (frame cells: on
both seeds). Goodput in the sim is bytes / `virt_s`.

**Why relative lines.** The sim's legacy machine does not start like the VM's (the T-send screen read legacy at 2 s
level with S, not with R4), so S/legacy in the sim is not the VM's 0.9664 and a line on it would pass the unfixed
stack. The screen therefore scores the candidate against the base S and translates through the VM's measured ratio:

```text
predicted VM S′/B  =  0.9664 · g_S / g_leg ,    g_S = goodput(r_s, cand) / goodput(r_s, base),   g_leg = the same for r_leg
```

g_leg is there because C1 also moves the legacy machine at Realtime. The 0.98 is therefore a VM prediction, not a
sim reading.

**Pass lines (candidate unless named):**

| # | reading | line | what it proves |
|---|---|---|---|
| E1 | `eb_bursts` at `r_s` | > 0 on the candidate, = 0 on the base; `eb_depth` ≥ 2 | executes: Realtime batches |
| E2 | turns per tick at `r_s` (t ≥ 2 s, sending phase) | ≤ 0.5 × base | the turn got larger |
| E3 | `spare_bind` at `r_s` | ≥ 0.80 (base 0.006 expected) | the clamp binds at Realtime as at Auto |
| G1 | 0.9664 · g_S | ≥ 0.98 (g_S ≥ 1.0141) | the owner's line, predicted |
| G2 | 0.9664 · g_S / g_leg | ≥ 0.98 | the same against the candidate binary's legacy |
| G3 | useful-share ratio (1 − cs_cand)/(1 − cs_base) at `r_s` | ≥ 1.0141 | the gain is the repair share (the mechanism) |
| G4 | coded share (whole row) at `r_s` | ≤ 0.05 | start-up and steady repair off on a saturated link |
| D0 | base validity: in-order delay `r_leg` and `r_r4` ≥ 2 × `r_s` | holds on the base | the sim's delay reading separates the machines as the VM does (102 / 117 / 30 ms); if it fails, every D line reads "not readable in the sim" |
| D1 | in-order delay `r_s`, candidate | ≤ 0.6 × base `r_r4` (and reported against base `r_s`) | the gate's delay gain survives |
| C1x | ±2 %: `r_s_d49`, `r_s_d51` against `r_s`; `a_s_d049`, `a_s_d051` against `a_s` (each binary) | goodput and coded share within 2 % relative, `spare_bind` within 0.05 | no step at the presets in δ |
| C2x | `x_auto_d50` against `r_s` | `spare_bind` both ≥ 0.80 and within 0.10 of each other (base: expected to fail, ≈ 0.99 against 0.006) | one clamp at one dial point; goodput is not compared (symbol size P6, packer) |
| I1 | `a_s`, `a_s_d049`, `a_s_d051`, `k_s` | candidate identical to base: same `virt_s` and same final `cum=` totals | Bulk and Auto untouched |
| H1 | `p70_s` | `spare_bind` ≤ 0.05 and coded share within 10 % of base | repair kept with headroom |
| F1 | frame-only window cod/src, `f200_s` / `f200_r4` and `f400_s` / `f400_r4` | ≥ 0.9 (base read 0.94 and 0.92 on `84417565`) | frames with headroom keep their repair |
| F2 | frame-window in-order delay `f*_s`, candidate against base | ≤ 1.10 × | frames keep their delay |
| R1 | `rho_nl_s` sending-phase `spare_bind` | reported (C1 keeps the ρ conjunct: expected one-symbol turns, ≈ 0.005, on both binaries) | the remaining ρ step, recorded |

**Decision rule.** C1 goes to the VM if E1–E3, G1–G4, C1x, C2x, I1 and H1 hold. A failed F line does not stop it
but is recorded as the §6.8 frame limit reaching Realtime, with its own node (β's bucket term). A failed D1 goes to
the owner as the delay price before the VM batch. A failed G line means the mechanism is not the whole loss, and
the doc returns to §1.

**What the paused clock cannot show** (as `gate-realtime-goodput.md` §9): the VM's refusal statistics, L's value,
host CPU. In-order delay is read in virtual time, which holds link and recovery delay but no host time.

## 4. VM batch (if C1 is released for it)

The screen does not release C1 by its own rule (§6.3). Two things must happen first: the coordinator decides on C1x,
and the owner sees the delay and frame directions. If both release it, this is the batch.
- **Candidate.** `rejoin-on-flip` + C1, release build. The commit line is `binid: expected-change Realtime emission
  batches (emit_batch_on drops ¬use_packing)`. The binary changes only in the window sender's emission block and in
  `SenderPolicy::resolve`.
- **Arms.** B (legacy override on main), S (main's default), S′ (the candidate's default) and B′ (the candidate's
  legacy). B′ is needed because C1 moves the legacy machine at Realtime too.
- **Stage R.** c2-100, Realtime, ρ = 1, 100 MB, n = 12, all four arms. Scored: S′/B goodput ≥ 0.98 (the owner's
  line). In-order delay of S′ is a named owner trade, reported against S and B; CPU is reported.
- **Stage L** (off-Bulk, headroom). Realtime at about 36 datagrams/s, S and S′. Identity is expected (bursts of one);
  the witness is `eb_depth` ≈ 1.
- **Frames** (off-Bulk). Realtime bursty W cells (68t/68u lead-in then frames), S and S′. Reported: frame repair
  and frame-window delay (the §6.8 limit; sim direction §6.2).
- **Stage A identity variant.** Auto c2, S against S′: same decisions expected (I1 held in the sim).
- **Gauge (the row witness).** On every S′ Realtime row, `[DIAG]` `eb_bursts` > 0 with `eb_depth` ≥ 2, and `[HOFF]`
  `spare_bind` ≥ 0.8 (sending-phase median). A row without both is VOID-WITNESS. S rows read `eb_bursts` = 0.
- **Predictions** (registered here; sim-translated in §6). Stage R:
  - S′/B goodput 1.10–1.22 (sim translation 1.14–1.16);
  - coded share ≤ 0.03;
  - `spare_bind` ≥ 0.9, turns per tick ≤ 0.2 × S's;
  - in-order delay up from 29.7 to 40–70 ms (sim direction ×1.8);
  - client CPU per GB down.
- **Owed with it.** A ledger verdict on the spare clamp binding near 1.0 on every saturated off-Bulk cell
  (MEASUREMENT DISCIPLINE 17/18). The re-pin of `sim_gate_turn_size::spare_bind_follows_turn_size_not_hint`:
  Realtime `spare_bind` ≥ 0.80 and within 0.10 of Auto at 64; Auto one-symbol (`RWM_EMIT_BATCH=0`) stays ≤ 0.10.

## 5. Roadmap sentences (for `docs/roadmap/nodes.yaml`; not edited here)

- `cc-defect-gate-spare-turn-size`, note 2026-12-05: "Design `realtime-goodput-098.md` (branch `rt098-design`).
  Mechanism from the stack rows: the 3.4 % is start-up repair the gate lets through at Realtime, because the
  Realtime turn is one symbol (batching keyed on the hint), so the repair clamp binds 0.016 against Auto's 0.990.
  The cost splits as `bbr_rs` 0.8 % and gate 2.6 %. Fix C1, batching at every δ (`emit_batch_on` drops
  `¬use_packing`, b = 64), was screened in the sim (registered first, seeds 42/7/1).
  - Held: executes (spare_bind 0.97, 5 220 → 630 turns per tick), goodput (predicted VM S′/B 1.14–1.16), one clamp
    at the Realtime dial point, Bulk and Auto identical, headroom.
  - Failed as registered: the ±2 % line on a near-zero coded share (+4.7 % relative, 0.0004 absolute).
  - Delay not readable (validity witness 1.98 against 2); direction: saturated Realtime delay 33 → 59 ms, and frames
    above β lose their repair (§6.8 limit).
  - Not built; the coordinator decides on the ±2 % line, the owner on the delay trade."
- State stays `next`. Outcome: unrated until the owner's call.
- New node `cc-gate-batch-every-delta-vm` (depends on `cc-defect-gate-spare-turn-size` and the owner's delay call):
  "VM batch for C1 on the flipped default. Stage R with B, S, S′, B′; L, frames and the Auto identity variant. The
  witness on Realtime rows is `eb_bursts` > 0 and `spare_bind` ≥ 0.8. `binid: expected-change`. A ledger verdict is
  owed on the spare clamp binding near 1.0 off Bulk."
- New node `cc-gate-frames-beta-bucket`: "§6.8's 'bursts with headroom' limit reaches Realtime under C1. In the sim,
  frames of 200/400 chunks keep 0.15–0.55 of their repair and their delay rises 18–66 %. The fix belongs to β (the
  bucket term §6.8 left open), not to the turn size."
- Ledger S09: "batching half designed as C1 (`realtime-goodput-098.md` §2.1); ρ conjunct and packing half
  unchanged."

## 6. Screen results (2026-12-05, scored as registered)

Rows: base `6c93de75`, candidate `2a2ea338` (pushed as `rt098-screen-base` and `rt098-c1-proto`), Docker,
`--cfg tokio_unstable`. Every row ended `client_ok`, and no child failed. All rows are in
`realtime-goodput-098/screen-rows.out` (`read.py`). The frames post hoc reading is in `frames-posthoc.out`
(`frames_posthoc.py`).

### 6.1 The R cells (medians over seeds 42, 7, 1)

| cell | binary | virt s | coded share | cod/src 0–2 s | source at 2 s | at 5 s | in-order ms | `spare_bind` | turns/tick | `eb_depth` |
|---|---|---|---|---|---|---|---|---|---|---|
| `r_leg` | base | 10.84 | 0.155 | 0.117 | 36 480 | 92 560 | 65.7 | – | 5 242 | 0 |
| `r_r4` | base | 10.70 | 0.166 | 0.137 | 40 070 | 95 800 | 67.5 | – | 5 234 | 0 |
| `r_s` | base | 10.97 | 0.178 | 0.281 | 35 440 | 90 450 | 33.2 | 0.006 | 5 219 | 0 |
| `r_leg` | cand | 10.87 | 0.159 | 0.114 | 36 340 | 92 040 | 68.3 | – | 647 | 25.9 |
| `r_r4` | cand | 10.72 | 0.165 | 0.126 | 40 620 | 95 530 | 66.2 | – | 647 | 25.9 |
| `r_s` | cand | **9.18** | **0.009** | 0.011 | 44 140 | 111 200 | **58.9** | **0.967** | **630** | 31.0 |

### 6.2 Frames (post hoc window: after the lead-in, `frames-posthoc.out`)

| cell | frame cod/src base | cand | S/R4 cand | frame in-order ms base | cand |
|---|---|---|---|---|---|
| k = 200, seed 42 / 7 | S 0.281 / 0.258, R4 0.271 / 0.265 | S 0.143 / 0.038, R4 0.259 / 0.249 | 0.55 / 0.15 | S 17.7 / 18.0 | S 20.9 / 21.3 |
| k = 400, seed 42 / 7 | S 0.196 / 0.195, R4 0.210 / 0.196 | S 0.054 / 0.023, R4 0.202 / 0.202 | 0.27 / 0.11 | S 18.4 / 18.4 | S 30.6 / 28.3 |

The frame phase is frame-shaped in every row (source per tick 0.97–1.02 × the offered 7.58·k).

### 6.3 Lines

| # | reading | result | verdict |
|---|---|---|---|
| E1 | `eb_bursts`, `eb_depth` at `r_s` | cand 6 311–6 565, depth 30.6–31.8; base 0 | **holds** |
| E2 | turns per tick, cand/base | 630 / 5 219 = 0.12 | **holds** |
| E3 | `spare_bind` at `r_s` | 0.965–0.970 (base 0.005–0.006) | **holds** |
| G1 | 0.9664 · g_S | g_S 1.179 / 1.196 / 1.196 (seeds 42 / 7 / 1) → 1.139–1.156 | **holds** |
| G2 | 0.9664 · g_S / g_leg | g_leg 0.997 / 0.999 / 0.996 → 1.142–1.161 | **holds** |
| G3 | useful-share ratio | 1.203 / 1.206 / 1.218 | **holds** |
| G4 | coded share ≤ 0.05 | 0.0086–0.0107 | **holds** |
| D0 | base delay `r_leg`, `r_r4` ≥ 2 × `r_s` | legacy 1.98 (median; seeds 1.98 / 2.25 / 1.96), R4 2.03 | **fails**: every D line is not readable in the sim |
| D1 | cand `r_s` delay ≤ 0.6 × base `r_r4` | 58.9 / 67.5 = 0.87; ×1.77 against base S | not readable; direction against |
| C1x | ±2 %, goodput and coded share within 2 %, `spare_bind` within 0.05 | base: all within 1.4 % and 0.001. Cand δ 49: within 0.3 % (seed 7 −5.6 % on coded share, 1 of 3). **Cand δ 51: coded share median +4.7 % (0.0092 against 0.0088; seed 42 alone moves, seeds 1 and 7 bit-identical)**, goodput +0.01 %. Auto ±2 %: within 1.8 % | **fails** (cand δ 51 coded share) |
| C2x | `x_auto_d50` against `r_s`, `spare_bind` | base 0.997 against 0.006 (fails, the step); cand 0.997 against 0.967 | **holds** on the candidate |
| I1 | Auto, Auto ±2 %, Bulk identical | every row bit-identical (virt, cum totals); `x_auto_d50` and `rho_nl_s` too | **holds** |
| H1 | `p70_s`: `spare_bind` ≤ 0.05, coded share within 10 % | `spare_bind` 0; coded share −2.2 / −2.5 / −4.1 %; turns 4 737 → 589 | **holds** |
| F1 | frame cod/src S/R4 ≥ 0.9 | registered window: setup not met on the candidate (no idle gap; source 1.3–1.9 × offered). Post hoc window: 0.55 / 0.15 (k 200), 0.27 / 0.11 (k 400); base 1.04 / 0.97, 0.93 / 0.99 | **not met** as registered; post hoc **fails** |
| F2 | frame delay cand/base ≤ 1.10 | post hoc 1.18 / 1.18 (k 200), 1.66 / 1.54 (k 400) | post hoc **fails** (D0 caveat) |
| R1 | `rho_nl_s` | bit-identical on both binaries: 6 080 turns per tick, `spare_bind` 0.005 | reported: the ρ step remains |

**Decision rule:** C1x failed, so C1 does not go to the VM as registered.

- **Why the C1x failure is not a step** [inferred]. The candidate has no δ term in the changed code. Seeds 1 and 7 at
  δ = 51 are bit-identical to the preset. The seed-42 move is 0.0004 absolute: a δ-priced law input diverged one
  trajectory, on a share the clamp now holds near 0. The base's ±2 % moves are of the same absolute size (0.002–0.003
  on 0.18).
- **The registration's flaw.** A relative tolerance on a quantity the fix drives to about 0. An absolute floor
  (e.g. 0.002) would have held.
- **Coordinator's call.** Re-register C1x with that floor and re-score, or keep the failure.

**What the screen says about the trade** (directions; the delay readings are not validated by D0):
- C1 meets the goodput target by a wide margin (predicted 1.14–1.16) by taking repair to about 0 on a saturated
  Realtime link, exactly as at Auto.
- The price is in-order delay. In the sim the saturated cell goes 33 → 59 ms, close to `bbr_rs` alone, and frames
  above β lose their repair and up to 66 % more delay.
- That is the owner's trade between continuity with Auto and Realtime's delay. It is not a defect of C1.
- T-send (§2.2) would reach about 0.98 without the delay price but leaves the step.

## 7. B: T-send on the flipped default (owner 2026-12-05: B first, then A′)

The owner's order: C1 is not re-scored. Its screen stands as §6 read it, with C1x failed as registered. B (T-send,
§2.2) goes first; A′ (a turn size that keeps delay and frames) follows, derivation first.

### 7.1 The law (paper first)

The formula and its provenance are paper §4.4, "t_sym, the send slot time". The text is on branch
`rate-startup-tsend` and is ported unchanged with the code.

```text
t_sym = 1 / x̂_send,i(t)
x̂_send,i(t) = Σ_{b ∈ B_i(t)} c_b / Σ_{b ∈ B_i(t)} Δt_b      once Σ Δt_b ≥ H/4
H = clamp(8·SRTT, 0.5 s, 10 s)
```

| symbol | provenance (paper §4.4, `rate-startup-tsend.md` §2) |
|---|---|
| c_b, Δt_b | measured: path i's `symbols_sent` differenced at each window ack, engine clock |
| B_i(t) | the A* anchor's bucket set over (t − H, t] (`SendRateAnchor`, paper §5.3), clock-gap quarantine included |
| H | the A* anchor's horizon (cited §5.3); the 0.5 s and 10 s bounds are that anchor's |
| H/4 | the anchor's own minimum-coverage rule |
| mean, not max | r_sat's terms sum slot times, so they need the mean slot time (definitional) |

- It reads no hint, δ, ρ or N. The ported diff (`rt098-tsend`) contains no hint or dial comparison; the only hint is
  a unit test's constructor argument.
- Only `RateInputs.t_sym` moves (R04's r_sat and the inner-feedback floor, weight 0 by default).
- Cold and idle behaviour is the shipped EWMA until the first valid mean; after it, the last valid x̂.

**Port.** The seven `rate-startup-tsend` commits were cherry-picked onto `rejoin-on-flip` (`3adabc4d`), with two
conflicts:
- `gates.rs`: the flip's gate fields, plus the test-seams `rate_tsend` field on the `hoff_gate` line, as on the
  source branch.
- `ci.yml`: the flip's sim test list, plus `sim_rate_tsend`.

`RWM_RATE_TSEND` stays test-seams only for the screen (default off), and the screen's test file is added
(`sim_rt098.rs`).

### 7.2 Screen registration (written before any T-send row on this base)

**Binary.** `rt098-tsend` (port + `sim_rt098.rs`); one build. Base = the same binary with `RWM_RATE_TSEND` unset;
candidate = `RWM_RATE_TSEND=1` in the runner's environment, which every child inherits. Cells are §3's, all of them,
seeds 42, 7, 1 (frames 42, 7). Readings are `read.py`; frames use the window registered here, after the lead-in
(`frames_posthoc.py`), because the idle-gap rule failed on fast lead-ins (§6.3).

**Prediction from the source branch's screen** (base `80f855f1`):
- bbr_rs + gate Realtime goodput ×1.020 (seed 42); the legacy machine ×1.011.
- So G1 ≈ 0.986 and G2 ≈ 0.975: **G2 is predicted to fail**.

| # | reading | line |
|---|---|---|
| E1 | first `[SPAN]` tick with `rsat` < 1 at `r_s` | ≤ 1.0 s on the candidate; ≥ 3.5 s on the base (executes) |
| G1 | 0.9664 · g_S, with g_S = virt(base `r_s`) / virt(cand `r_s`) | ≥ 0.98 |
| G2 | 0.9664 · g_S / g_leg (g_leg the same on `r_leg`: T-send moves every arm) | ≥ 0.98 |
| G3 | cod/src 0–2 s at `r_s` | ≤ 0.20 (base 0.24–0.33): the start-up repair falls |
| D1 | in-order delay at `r_s`, cand / base | ≤ 1.05 (the delay stays within the base S's) |
| F2 | frame-window in-order delay `f*_s`, cand / base | ≤ 1.10 |
| F1 | frame-window cod/src `f*_s` / `f*_r4` on the candidate | ≥ 0.9 |
| C1x | ±2 %: `r_s_d49`, `r_s_d51` against `r_s`; `a_s_d049`, `a_s_d051` against `a_s` (candidate) | goodput within 2 %; coded share within max(2 % relative, 0.002 absolute); `spare_bind` within 0.05 |
| C2x | `x_auto_d50` against `r_s`, `spare_bind` | reported (T-send does not touch the step: expected 0.997 against 0.006) |
| I1 | Auto, Auto ±2 %, Bulk (S): cand against base | stated movement: identical, or goodput within 0.5 % and coded share within 0.002 absolute (the clamp binds there, so R04's cap is not read) |
| H1 | `p70_s` | coded share within 10 % of base, or lower; goodput within 1 % |
| R1 | `rho_nl_s` | reported |

**Decision rule.**
- **Passes** if E1, G1, G2, G3, D1, C1x, I1 and H1 hold. A pass goes to a default-on build.
- **F lines** are reported and do not block, unless F2 fails.
- **G2 is the owner's line**, measured against the same binary's legacy. If G1 holds and G2 fails, the screen reads
  "meets 0.98 against today's legacy binary only" and goes back to the coordinator.

### 7.3 Screen results (2026-12-05, scored as registered)

Binary `rt098-tsend` `2131f761`, one build. All 88 rows ended `client_ok`. Rows: `realtime-goodput-098/tsend-rows.out`
(`read.py`); frames: `tsend-frames.out` (`frames_posthoc.py`, the window registered in §7.2). Values are per seed,
42 / 7 / 1.

| # | reading | result | verdict |
|---|---|---|---|
| E1 | first `rsat` < 1 at `r_s` | cand 0.5 / 0.5 / 0.5 s; base 4.0 / 4.0 / 4.0 s | **holds** |
| G1 | 0.9664 · g_S | g_S 1.022 / 1.035 / 1.035 → 0.987 / 1.000 / 1.000 (median 1.000) | **holds** |
| G2 | 0.9664 · g_S / g_leg | g_leg 1.011 / 1.010 / 1.011 → **0.977** / 0.990 / 0.989 (median 0.989) | **holds** (median and 2 of 3) |
| G3 | cod/src 0–2 s at `r_s` | 0.179 / 0.186 / 0.191 (base 0.244 / 0.281 / 0.327) | **holds** |
| D1 | delay `r_s`, cand / base | 0.992 / 1.004 / 0.976 (32.8–33.0 ms) | **holds** |
| F1 | frame cod/src S/R4 (cand) | k 200: 0.951 / 0.963; k 400: 0.954 / 0.928 | **holds** |
| F2 | frame delay `f*_s`, cand / base | k 200: 1.086 / 0.955; k 400: 0.899 / **1.141** | **fails** (k 400, seed 7) |
| C1x | ±2 % (cand) | goodput within 0.5 %; coded share within 0.0015 absolute | **holds** |
| C2x | `x_auto_d50` against `r_s`, `spare_bind` | 0.996 against 0.005 | reported: the D1 step is untouched, as predicted |
| I1 | Auto, Auto ±2 %, Bulk | Bulk bit-identical; Auto goodput within 0.3 %, coded share within 0.0002 | **holds** (stated movement) |
| H1 | `p70_s`: coded share within 10 % or lower; goodput within 1 % | coded share −29 / −31 / −33 % (lower); goodput **+1.5** / +0.3 / **+1.7 %** | **fails** (goodput outside ±1 % on 2 of 3 seeds) |
| R1 | `rho_nl_s` | bit-identical on both arms | reported |

**Verdict: T-send does not pass as registered.** Two lines fail.

- **H1:** the goodput line was two-sided, and the paced cell finished up to 1.7 % faster.
- **F2:** one frame row read 1.14 against the 1.10 line.
  - The other three frame rows read 0.90–1.09.
  - The frame cells carry the wall-clock frame-origin nondeterminism (`perf.rs:387`). On the base the same cells moved
    15.1–20.7 ms between seeds.

Both failures are in the direction of gain or noise, not loss. They are failures as registered and are not
re-scored.

**What it says about the target** (direction, not a verdict):

- T-send brings the predicted Realtime goodput to 0.989 of the same binary's legacy (median) and 1.000 of today's
  legacy, with the delay unchanged (33 ms) and the frames' repair kept.
- Seed 42 reads 0.977.
- The 0.98 is met on the median with a margin of about one seed's spread.
- It does not touch the D1 step (`spare_bind` 0.005 at Realtime against 0.996 at δ = 50 under the Auto hint).
- Not built default-on, per the decision rule.

### 7.4 Confirmation screen on fresh seeds (registered before any run)

The same binary (`rt098-tsend` `2131f761`), the same cells and readings as §7.2, on **fresh seeds 11, 13, 17**.
- Frames also run on 11, 13 and 17. The coordinator named 11/13; 17 is added so that F2's rule below (2 of 3) applies
  to the frame cells as to every other line.
- Seeds 42, 7 and 1 are not reused.

Two lines change. The reasons are stated, not tuned to §7.3's readings.
- **H1 becomes one-sided.** At `p70_s`, goodput ≥ −1 % against the base, and the coded share is not higher than the
  base's. The line guards against harm at headroom, and a gain is not harm. **The two-sided form in §7.2 was a design
  error.**
- **F2 uses the rule every other line uses.** For each k, the frame-window delay cand/base must be ≤ 1.10 on the
  median over seeds and on at least 2 of 3 seeds. In §7.2, frames alone required every seed.
  - The frame delay is nondeterministic run to run: the frame clock's origin is a wall-time stamp (`perf.rs:387`).
  - The base frame cells spread 15.1–20.7 ms between seeds (§7.3).

Every other line, the verdict rule and the decision rule are §7.2's, unchanged:
- **E1:** first `rsat` < 1 within 1.0 s.
- **G1 and G2:** ≥ 0.98, with G2 against the same binary's legacy.
- **G3:** start-up repair per source (cod/src, 0–2 s) ≤ 0.20.
- **D1:** in-order delay ≤ 1.05.
- **F1:** frame cod/src at least 0.9 of R4's.
- **C1x:** ±2 %, with the absolute floor for near-zero shares.
- **I1:** stated movement.
- **R1:** reported.

**A pass leads to the default-on build** (binid line, witness gauge, CI green) and a VM-batch proposal. A fail is
reported, and the work stops.

### 7.5 Confirmation results (2026-12-07, scored as registered in §7.4)

**Run:** binary `rt098-tsend` `2131f761`, one build. All 96 rows ended `client_ok`.
- Rows: `realtime-goodput-098/tsend-confirm-rows.out` (`read.py`).
- Frames: `tsend-confirm-frames.out` (`frames_posthoc.py`).
- Values are per seed, 11 / 13 / 17.

| # | reading | result | verdict |
|---|---|---|---|
| E1 | first `rsat` < 1 at `r_s` | cand 0.5 / 0.5 / 0.5 s; base 4.0 / 4.0 / 4.0 s | **holds** |
| G1 | 0.9664 · g_S | g_S 1.021 / 1.025 / 1.031 → 0.987 / 0.990 / 0.996 (median 0.990) | **holds** |
| G2 | 0.9664 · g_S / g_leg | g_leg 1.003 / 1.017 / 1.013 → 0.984 / **0.974** / 0.984 (median 0.984) | **holds** (median and 2 of 3) |
| G3 | cod/src 0–2 s at `r_s` | 0.173 / 0.193 / 0.189 (base 0.229 / 0.276 / 0.313) | **holds** |
| D1 | delay `r_s`, cand / base | 1.019 / 1.006 / 0.966 (32.2–34.8 ms) | **holds** |
| F1 | frame cod/src S/R4 (cand) | k 200: 0.962 / 1.050 / 0.965; k 400: 0.959 / 0.954 / 0.949 | **holds** |
| F2 | frame delay `f*_s`, cand / base | k 200: 0.923 / 1.049 / 0.987 (median 0.987); k 400: **1.156 / 1.145** / 1.025 (median **1.145**) | **fails** (k 400: median and 2 of 3 above 1.10) |
| C1x | ±2 % (cand) | goodput within 0.15 %; coded share within 0.0006 absolute; `spare_bind` within 0.003 | **holds** |
| C2x | `x_auto_d50` against `r_s`, `spare_bind` | 0.995 / 1.000 / 1.000 against 0.005 | reported: the D1 step is untouched |
| I1 | Auto, Auto ±2 %, Bulk | identical rows apart from the `first_cap` gauge (4 → 0.5 s) on 11 of 12; `a_s_d049` seed 13 goodput +0.02 %, coded share −0.0001 | **holds** (stated movement) |
| H1 | `p70_s` (one-sided): goodput ≥ −1 %, coded share not higher | goodput +0.8 / −0.03 / +1.8 %; coded share 0.192 → 0.146, 0.221 → 0.158, 0.236 → 0.155 | **holds** |
| R1 | `rho_nl_s` | identical apart from `first_cap` | reported |

**Verdict: T-send fails the confirmation screen on F2 (k = 400).** Every other decision line holds. Per the decision
rule, T-send is not built default-on.

**Reading (direction, not a re-score):**
- The k = 400 frame delay rose on 4 of the 5 frame rows across both screens: 0.899, 1.141, 1.156, 1.145, 1.025.
  - So the k = 400 frame delay looks like a cost of T-send, not the wall-clock noise §7.4 allowed for: the base spread
    between seeds is 17.3–19.7 ms here, while the candidate reads 19.8–20.7 ms.
  - The candidate's frame window also starts 0.3–0.9 s earlier, because the faster lead-in reaches the 72 000-symbol
    mark sooner.
  - Whether that window shift, rather than the law, carries the rise is not settled by these rows.
- k = 200 is unaffected.
- G2's margin is thin: 0.984 on the median, with one seed at 0.974. This matches §7.3 (0.989, seed 42 at 0.977).

### 7.6 Diagnostic: the cause of the k = 400 frame-delay rise (read, not a screen)

**Question:** does the k = 400 frame-delay rise in §7.3 and §7.5 come from the window shift (an artefact of the read)
or from T-send's rate law? This section reads the existing dumps of both screens (seeds 42/7 and 11/13/17); nothing
new was run.

**Scripts:**
- `frames_wall.py` gives F2's own reading on the common wall-clock window, with per-tick noise (`frames-wall.out`).
- `frames_lat.py` gives the receiver's per-symbol wait over the frame phase (`frames-lat.out`).

**1. The same wall-clock window does not remove the rise.**
- Method: F2's reading recomputed on the intersection of both arms' frame phases, with identical t0 and t1 for both.
- Results at k = 400: 0.876 / 1.075 (seeds 42 / 7) and 1.217 / 1.070 / 0.991 (seeds 11 / 13 / 17).
- The registered window read 0.898 / 1.145 and 1.157 / 1.144 / 1.025.
- So the window shift is not the cause.

**2. F2's reading is too coarse for a 1.10 line.**
- What it measures: in-order delay sampled once per data-sender tick (every 0.25 s), as t − t_src(ack), with t_src
  interpolated on the 0.25 s cumulative source curve.
- Sample size: a 5.5 s frame phase gives 22–24 samples.
- Each sample lands at an arbitrary phase of the 33 ms frame sawtooth. The per-tick values run from 6 to 47 ms, with
  a standard deviation of 6–13 ms.
- So each arm's mean carries a standard error of 1.3–2.7 ms on about 18 ms, which is 8–15 %. The cand/base ratio
  therefore has a standard error of about 0.12–0.2.
- Against that noise:
  - a 1.10 line fails by chance on a no-change build;
  - the pooled k = 400 ratio over the five seeds (1.07) is about one standard error from 1.

**3. The receiver's per-symbol wait shows no rise.**

The engine's `[LAT]` gauge (`net/lat.rs`) is cumulative over every delivered source symbol. Its two components:
- A_x: sender store dwell, plus wire queue, plus propagation, above the path floor;
- R: reorder and repair wait.

Differencing its lines from the first line with n ≥ 70 000 to the end gives the mean wait over exactly the frame
symbols. That window is symbol-indexed, so it is identical in both arms.

| cell | cand / base, (A_x + R) per symbol | seeds |
|---|---|---|
| `f400_s` | 1.008 / 0.981; 1.011 / 1.004 / 1.046 | 42 / 7; 11 / 13 / 17 |
| `f200_s` | 1.006 / 1.000; 0.986 / 0.988 / 1.015 | 42 / 7; 11 / 13 / 17 |
| `f400_r4` | 1.005 / 0.996; 1.010 / 0.990 / 0.992 | 42 / 7; 11 / 13 / 17 |
| `f200_r4` | 1.026 / 0.987; 1.006 / 1.028 / 1.014 | 42 / 7; 11 / 13 / 17 |

- At `f400_s`, A_x is 6.31–6.66 ms on both arms and R is 0.16–0.29 ms.
- The queue and in-flight that T-send's start-up cap could have changed are what A_x measures, and A_x does not move.

**Answer.**
- **The rise is an artefact of the read**, but of its sampling, not of the window shift.
- **It does not come from the rate law.** No term needs a fix, so no fix sketch is given.
- **T-send stays failed as registered.** §7.3 and §7.5 stand; this section re-scores nothing.

**4. Re-registered F2, for a fresh run on new seeds (written here, not run).**
- **Reading.** Per-symbol frame wait, computed with `frames_lat.py`: the receiver's `[LAT]` (A_x + R), differenced
  from the first `[LAT]` line with n ≥ 70 000 to the last line of the object.
  - The window is fixed by symbol index (the frame symbols 70 000 to the end), not by wall clock or sender ticks, so
    both arms read the same frames.
  - A fixed wall-clock window cannot do that, because the frame clock starts at `lead_end` (`perf.rs`, the lead-in's
    last feed), which moves with the lead-in's speed.
- **Witnesses**, both required, otherwise the row is invalid:
  - in both arms, the window's first line has 70 000 ≤ n ≤ 72 000;
  - the window's delivered-symbol counts are equal within 1 %.
- **Line.** cand / base ≤ 1.10 on the median and on at least 2 of 3 seeds, at k = 200 and at k = 400.
  - The readings above spread 0.98–1.05, so the line has headroom of about 2 standard deviations.
- **Seeds and status.** Fresh seeds 19 / 23 / 29, for frames and all cells, if T-send is screened again.
  - The tick-sampled reading is kept as a reported row, not a decision line.
  - The other lines are §7.4's, unchanged.

### 7.7 Fresh screen on seeds 19 / 23 / 29 (2026-12-07, scored as registered in §7.4 and §7.6)

**Run:** binary `rt098-tsend` `2131f761`, one build; all cells, frames included. All 96 rows ended `client_ok`.

**Files:**
- rows: `tsend-fresh-rows.out` (`read.py`);
- lines: `score_tsend.py`;
- F2: `tsend-fresh-lat.out` (`frames_lat.py`, now printing §7.6's witnesses);
- F1 and the reported tick reading: `tsend-fresh-frames.out`.

Values are per seed, 19 / 23 / 29.

| # | reading | result | verdict |
|---|---|---|---|
| E1 | first `rsat` < 1 at `r_s` | cand 0.5 / 0.5 / 0.5 s; base 4.0 / 4.0 / 4.0 s | **holds** |
| G1 | 0.9664 · g_S | g_S 1.027 / 1.023 / 1.034 → 0.993 / 0.989 / 0.999 (median 0.993) | **holds** |
| G2 | 0.9664 · g_S / g_leg | g_leg 1.012 / 1.015 / 1.009 → 0.981 / **0.974** / 0.990 (median 0.981) | **holds** (median and 2 of 3) |
| G3 | cod/src 0–2 s at `r_s` | 0.187 / 0.193 / 0.203 (base 0.275 / 0.281 / 0.327) | **holds** (median 0.193; 2 of 3 ≤ 0.20) |
| D1 | delay `r_s`, cand / base | 0.990 / 0.983 / 0.957 | **holds** |
| F1 | frame cod/src S/R4 (cand) | k 200: 0.957 / 0.911 / 0.939; k 400: 0.967 / 0.992 / 0.933 | **holds** |
| F2 (§7.6) | per-symbol frame wait (A_x + R), cand / base | k 200: 1.000 / 1.001 / 0.986; k 400: 0.994 / 1.017 / 0.998; witnesses valid on every `f*_s` row | **holds** |
| C1x | ±2 % (cand) | goodput within 0.42 %; coded share within 0.0011 absolute; `spare_bind` within 0.007 | **holds** |
| C2x | `x_auto_d50` against `r_s`, `spare_bind` | 0.994–0.998 against 0.005–0.006 | reported: the D1 step is untouched |
| I1 | Auto, Auto ±2 %, Bulk | identical apart from `first_cap` on 10 of 12; `a_s` and `a_s_d051` seed 23: goodput −0.04 %, coded share +0.0001 | **holds** (stated movement) |
| H1 | `p70_s`, one-sided | goodput +2.0 / +0.3 / +2.3 %; coded share 0.239 → 0.155, 0.226 → 0.155, 0.243 → 0.159 | **holds** |
| R1 | `rho_nl_s` | identical apart from `first_cap` | reported |

Reported rows, not decision lines:
- **F2's old tick reading** (`f*_s`, cand / base) is k 200: 1.061 / 1.000 / 0.823; k 400: 1.037 / 1.140 / 0.906. This is
  the same spread §7.6 explains.
- **One r4 frame row is invalid.** At `f400_r4` seed 23 the candidate's window started at n = 72 649 (> 72 000), so
  its §7.6 witness fails. That row reads 0.994, and R4 rows carry no decision line.

**Verdict: T-send passes.** By the decision rule it goes to a default-on build.

**The margin on the owner's line is thin.** G2's median is 0.981, with one seed at 0.974. Over the 11 seeds of
§7.3, §7.5 and §7.7, the G2 median sits at 0.981–0.989 and the low seed at 0.974–0.977.
- The VM batch, not this sim, decides 0.98.
- On the VM, a G2 under 0.98 means T-send alone does not carry the target. The next step is then the open δ seat
  (§8.5), not a re-tune.

### 7.8 VM batch proposal for T-send default-on (registered before any VM row)

**Candidate.** `rt098-tsend` `39ec1943`: `rejoin-on-flip` (`3adabc4d`) + T-send default-on, release build.
- Commit line: `binid: expected-change T-send default-on: the send meter, its feed and R04's t_sym read now compile
  into the release binary`.
- What changes in the binary:
  - the send meter (`control/tsend.rs`) and its feed in the two ack stats blocks (`net/control_msg.rs`);
  - the t_sym read in `FecRateController::rate_snapshot` (`fec_rate.rs:508`);
  - the `[SPAN] tsend=` token.

**Batching.** T-send shares no input with the rejoin fix, which is already in its base. If the rejoin guard is still
open when VM time is booked, the two ride one session as cumulative arms: main, then main + rejoin, then main + rejoin
+ T-send. Only the full stack is scored against main; the middle arm is reported for attribution.

**Arms.**

| arm | build | setting |
|---|---|---|
| B | main | legacy override (`RWM_QUIC_CC=bbr`, `RWM_HOFF_GATE=0`) |
| S | main | default |
| S′ | candidate | default |
| B′ | candidate | legacy override |

B′ is needed because T-send moves the legacy machine too (sim g_leg 1.003–1.017).

**Stages.**
- **Stage R** (the owner's line): c2-100, Realtime, ρ = 1, 100 MB, n = 12, all four arms.
  - Scored: S′/B goodput ≥ 0.98.
  - Reported: S′/B′, the same-binary legacy (§7.2's G2 reading); in-order delay of S′ against S; client CPU.
- **Stage F** (off-Bulk, frames): Realtime bursty W cells (lead-in then frames), S and S′, n = 6.
  - Reported: frame repair (cod/src over the frame phase).
  - Reported: per-symbol frame wait from the receiver's `[LAT]` over the symbol-indexed frame window, with §7.6's
    witnesses. This is F2 as re-registered; the tick-sampled reading is not used.
- **Stage H** (off-Bulk, headroom): Realtime paced at about 70 % of the link, S and S′, n = 6.
  - Reported: coded share and goodput (sim H1: coded share −30 %, goodput 0 to +2 %).
- **Stage A identity variant**: Auto c2, S against S′.
  - Same decisions are expected; the only difference should be the `first_cap` gauge (sim I1).
  - Any goodput move beyond 0.5 % is reported as a finding.
- **ρ < 1** (the default Realtime contract): one c2 Realtime cell with `reliable=false`, S and S′.
  - Reported: R1, identical in the sim apart from `first_cap`.

**Witness, per row.**
- **Every S′ and B′ row:** the first data-sender `[SPAN]` with `tsend=x<x̂>` > 0 comes at or before the 0.5 s tick,
  and the first `rsat` < 1 within 1.0 s. A row without both is VOID-WITNESS.
- **S and B rows:** no `tsend=` token, and the first `rsat` < 1 at ≥ 3.5 s (D2 as measured).

**Predictions** (from §7.3, §7.5 and §7.7, over 11 seeds):
- Stage R:
  - S′/B = 0.9664 · g_S with g_S 1.021–1.035, giving 0.987–1.000;
  - S′/B′ 0.974–0.990, median about 0.984;
  - S′ start-up cod/src (0–2 s) about 0.19, against S's 0.23–0.33;
  - in-order delay within 5 % of S.
- Stage F: frame wait within 5 % of S's.
- Stage A: identical decisions.

**Decision.**
- The owner's line is S′/B ≥ 0.98 on the median and on at least 2 of 3 (here: two-thirds of the n = 12 rows).
- If S′/B holds and S′/B′ is under 0.98, the result reads "meets 0.98 against today's legacy binary only" and goes
  back to the owner (§7.2 rule).
- A miss on S′/B means T-send alone does not carry the target. The next step is the open δ seat (§8.5).

## 8. A′: one machine that keeps Realtime's delay and frames (derivation; registered, not run)

**Status.** Derivation and screen registration only. Not built and not run, pending review.

### 8.1 Why a burst size cannot do it

- **The delay C1 lost went with repair, not with the loop hold.** §6.1: under C1, S's repair fell from 0.178 to 0.009
  and its in-order delay rose from 33 to 59 ms. R4 keeps 0.166 repair, but with no gate its queue sits in quinn, and
  it reads 66 ms. Losses that proactive repair used to cover now wait for a resend round.
- **The clamp's bind is a function of turn size.** At a fixed hint (Auto, gate-realtime-goodput §11) it reads 0.078
  at 1 symbol, 0.151 at 2, 0.291 at 4, 0.535 at 8 and 0.852 at 16.
  - F03's τ_b(δ) at c2 Realtime is 32–66 symbols (`burst-bound.md` §3.3), the same order as 64. It needs an honest
    RTprop (E03), which no estimator provides yet.
  - Any turn size that makes the spare test bind removes saturated-link repair, and any that keeps the repair leaves
    the test open.
  - "The spare test binds" and "repair survives on a full path" are the same quantity read twice, so no turn size
    gives both.
- **What A′ changes instead.** It keeps C1's turn size, so the predicate reads the path the same way at every hint.
  It lets δ price how much of the predicate's cut the path takes. Repair that displaces source on a full path buys
  in-order delay, and δ is the price of delay.

### 8.2 Proposed paper text (§6.8, the repair clamp; replaces "r_eff = min(r_law, spare)")

**The sentence.** *On a path that refuses first sends, repair displaces source one for one. The latency dial says
how much of that displacement the stream buys: none where delay is cheap, all of it where delay is dearest.*

```text
r_eff  =  φ(δ) · r_law  +  (1 − φ(δ)) · min(r_law , spare)
φ(δ)   =  clamp( ½ · log10(δ / δ_Auto) , 0 , 1 )   =   clamp( −log2 b(δ) , 0 , 1 )
```

Both terms are always computed. Equivalently, r_eff = r_law − (1 − φ)·max(0, r_law − spare): the predicate's cut,
weighted.

| symbol | provenance |
|---|---|
| r_law | the shipped rate law r(β) = (1 − β)·r_anchor + β·r_late, with T-send's t_sym (§7) for R04 |
| spare | §6.8's predicate, unchanged (0 iff the last completed turn refused a waiting first send on the path, max over active paths), read at C1's turn size (§2.1) |
| δ_Auto = 0.5 | the dial's declared anchor (`raptorpath-math` `DELTA_AUTO`, paper §5.4) |
| b(δ) | shipped: `span_horizon_b`, clamp(2^(−½·log10(δ/δ_Auto)), ½, 2) (paper §5.4) |
| φ(δ) | **declared shape**, a composition of the shipped b(δ) with no new constant (`hint-keyed-continuous.md` §0). It is 0 at Auto and below, 1 at δ = 50 and above, and log-linear between |
| why log-linear | δ is a price spanning four decades, and every shipped dial function is log-linear in δ between its anchors: bulkness `bulkness_of_delta`, the span horizon b(δ), and the scheduler weights `w_bw = ½ − ¼·log10(δ/δ_Auto)`. φ's anchors are the named points, and its shape between them is declared, not derived, like β(δ) itself. §8.4's sensitivity line tests that no verdict rests on it |

**Shape.**
- Units: r_eff and r_law are repair per source and φ is dimensionless, so the expression is a convex combination of
  two rates and lies in [min(r_law, spare), r_law].
- Monotone: non-decreasing in φ, hence in δ. Continuous in δ (a clamp of a continuous function), with no step at any
  preset.
- At the named points:
  - Auto (φ = 0) and Bulk (φ = 0): r_eff = min(r_law, spare), byte-for-byte today's clamp.
  - Realtime (φ = 1): r_eff = r_law, so the predicate never cuts.
- It reads no hint, ρ or N. The predicate still aggregates over paths as §6.8 says.
- §6.8's line "c2 saturated: 0" becomes "c2 saturated: (φ(δ))·r_law".

**Seams.** Both §6.8 seams read r_eff only:
- the taper grant (`emit_source.rs`, `r_eff` after the cache);
- the proactive-slot loop's guard `!(spare_all() <= 0)`, which becomes `r_eff > 0`.

The guard otherwise cuts at Realtime what the formula keeps.

**Composition with the rest of the stack.**
- **C1 (batching at every δ)** stays. Without it the predicate's reading still steps by hint at an interior δ: Auto at
  `RWM_DELTA = 5` takes 64-symbol turns, a Realtime-hint stream at δ = 5 takes one-symbol turns, and both weight the
  cut by 0.5.
- **T-send (§7)** is needed, because at φ = 1 the clamp no longer hides the law's start-up over-ask (D2). A′'s
  Realtime goodput is therefore T-send's: if §7's G2 fails, A′'s does too.
- A′ buys the retirement of D1 (one predicate at every hint) without C1's delay and frame price.

**Gauges.**
- **New: `cut_share`** = Σ(r_law − r_eff) / Σ r_law over the tick's first sends, per path, on `[HOFF]`: the share of
  the law's repair the clamp removed.
- `spare_bind` keeps its meaning: the share of first sends with spare = 0, the predicate's reading, not its effect.

| | `spare_bind` | `cut_share` |
|---|---|---|
| Realtime saturated (c2) | ≥ 0.8 | ≈ 0 |
| Auto saturated | ≈ 0.99 | ≈ 0.99 |
| headroom (paced 70 %) | 0 | 0 |
| δ = 5 saturated | ≈ 0.97 | ≈ 0.5 × 0.97 |

**The clamp-always-binds rule.**
- At Auto and Bulk the clamp still binds near 1.0 on saturated cells. That is §6's open ledger item, unchanged.
- At Realtime the predicate binds and cuts nothing, which `cut_share` shows. The law's shape then stays visible
  through `rr` on `[SPAN]`.

### 8.3 Predicted

| cell (c2, saturated) | goodput against today's S | coded share | in-order delay | frames |
|---|---|---|---|---|
| Realtime | T-send's g_S (§7) | about today's steady repair (0.25 cod/src), start-up at the steady value | within 5 % of today's S | repair kept (φ = 1) |
| Auto, Bulk | identical to T-send-only | as today | as today | as today |
| headroom | as today | as today | as today | — |

### 8.4 Screen registration (fresh; not run)

**Binaries.**
- **A′ build:** `rt098-tsend` + C1 (`c1.diff`) + the weighted clamp and its guard. T-send on by `RWM_RATE_TSEND=1` in
  every arm, and `cut_share` on `[HOFF]`.
- **Sensitivity seam:** `RWM_PHI_SHAPE=quad` (test-seams only) selects φ_alt(δ) = φ(δ)², a second monotone shape with
  the same anchors (convex, 0.25 against 0.5 at δ = 5).
- **Base:** the same binary with every A′ piece off (today's default).
- **Reference:** the `rt098-tsend` arm (T-send alone).

**Cells.**
- §3's set on seeds 42, 7, 1 (frames 42, 7).
- Interior points, 100 MB each:
  - `r_s_d5`: Realtime hint, `RWM_DELTA=5`;
  - `x_auto_d5`: Auto hint, `RWM_DELTA=5`;
  - `r_s_d5q` and `x_auto_d5q`: the same two cells with `RWM_PHI_SHAPE=quad`.

| # | reading | line |
|---|---|---|
| E1 | `eb_bursts` at `r_s` | > 0 (C1 executes) |
| E2 | `spare_bind` at `r_s` | ≥ 0.8 (the predicate reads the full path) |
| E3 | `cut_share` at `r_s` / `a_s` | ≤ 0.02 / ≥ 0.9 (the weight executes at both anchors) |
| G1, G2 | as §7 (0.9664·g_S and 0.9664·g_S/g_leg, g against base) | ≥ 0.98 |
| D1 | in-order delay `r_s`, A′ / base | ≤ 1.05 |
| F1 | frame cod/src `f*_s` / `f*_r4` (A′) | ≥ 0.9 |
| F2 | frame delay `f*_s`, A′ / base | ≤ 1.10 |
| C1x | ±2 % at Realtime and Auto | goodput within 2 %; coded share within max(2 %, 0.002 absolute); `spare_bind` within 0.05; `cut_share` within 0.02 |
| C2x | `x_auto_d50` against `r_s` and `x_auto_d5` against `r_s_d5` | `spare_bind` within 0.10 and `cut_share` within 0.05 (one clamp at one dial point; goodput not compared: P6) |
| I1 | Auto, Auto ±2 %, Bulk: A′ against the T-send-only arm | bit-identical (φ = 0 there) |
| H1 | `p70_s` | `cut_share` ≤ 0.02, coded share within 10 % of base |
| S1 | shape at the presets: every preset cell under `quad` against log-linear | bit-identical (the anchors are equal) |
| S2 | shape at δ = 5: for each shape, goodput, coded share and in-order delay at `r_s_d5` lie between the same reading at δ = 0.5 and δ = 50 (Realtime hint), within 2 % slack; and `cut_share(d5)` = (1 − φ_shape(5))·`cut_share`(δ = 0.5) within 0.10 | holds for both shapes |

**Decision rule.**
- **A′ goes to a VM batch** if every line holds.
- **S1 or S2 failing** means a verdict hinges on the declared shape, and the shape goes back to the paper.
- **G2 failing** with the rest holding means A′ is the right machine and T-send is not enough goodput, which is
  reported with T-send's own G2.

### 8.5 A′ is parked (coordinator, 2026-12-05, after Fable's review)

**Review:** `scratchpad/rvaprime/notes.md`, against `6881dd75`. **Verdict:** revise; the simpler path wins. A′ was
never built or run. The findings:

- **The seams are wrong.** §8.2 names two seams, but the code clamps by spare in four more places, all inside the
  taper cache:
  - `emit_source.rs:625` reads spare;
  - `:631` takes `window_rate.min(spare)`;
  - `:638–642` calls `taper_budget.accrue(…, spare)`, which applies `.min(spare)` at `fec_rate.rs:764`;
  - `:649` takes `density.min(spare)`;
  - `:689` reads the clamped rate for the shed budget.

  Under C1 the cache refreshes once per 64 symbols or 50 ms, with `spare_bind` 0.97. So the value the post-cache
  seam calls r_law is already cut. A build of §8.2 as written keeps Realtime repair near 0, and `cut_share`, measured
  after the cut, would read 0: a gauge blind to its mechanism.
  - Paper §6.8 names its own seams as "emit_source cadence, fec_rate taper grant" (`fec-arq-model.md:3284`), and
    §8.2 lists neither.
  - The stateful `accrue` bank also needs a stated form.
- **φ is undetermined.**
  - It has no derivation from the paper's utility U = log x − δ·log d.
  - The `hint-keyed-continuous.md` text cited as its provenance names φ only so that alternatives can be written
    down, and recommends nothing with it.
  - §8 reverses §1.1 item 6 and paper §6.8's "c2 saturated: 0" without retracting either.
  - φ's own clamp binds at every named point; the interior is reached only by `RWM_DELTA`.
  - A keep-or-cut comparison under U would be a threshold on δ, which the invariant forbids. The derived form must be
    an interior optimum over r, that is, a term of r_law.
- **The screen is broken.**
  - I1 fails a correct build: `a_s_d051` has φ = 0.0043, not 0.
  - S1 holds by construction (0² = 0, 1² = 1). S2's betweenness holds for any monotone φ, so the line constrains
    nothing in the interior.
  - The base was ambiguous (T-send on in every arm, against today's default), and A′'s own line g(A′)/g(T-send) was
    missing.
  - D0's failure was dropped silently, and ρ < 1 had no line. The default Realtime is ρ < 1, where the `reliable`
    conjunct keeps one-symbol turns, so A′ there is T-send alone.
- **No goodput beyond T-send's.** At φ = 1 the steady Realtime repair stays (S after 5 s is 0.984 of B), so A′'s
  Realtime goodput is T-send's by construction. C1 + φ buys only the retirement of D1.

**Decision.**
- Ship T-send alone if the fresh-seed confirmation (§7.4) passes.
- D1, the hint-keyed turn size, stays recorded debt, bounded by
  `sim_gate_turn_size::spare_bind_follows_turn_size_not_hint`.
- Follow-up (roadmap): derive saturated-path repair inside r_law from U = log x − δ·log d, which is paper §6.8's open
  δ seat. Fable's rough break-even is δ ≈ 0.3. That figure is a check for the derivation, not a finding: it uses
  delay readings that D0 left unreadable, Realtime-hint rows, and an unread definition of d.

## 9. The δ seat: the knee at a finite δ (branch `rt-delta-seat`, 2026-12-08)

**Status.** Derivation in the paper first (§4.4, "The knee at a finite δ"), then this registration, written before any
candidate row. The owner's request: Realtime goodput ≥ 0.98 of the old default (legacy override `RWM_QUIC_CC=bbr
RWM_HOFF_GATE=0`) without giving up Realtime's in-order delay and frame gains.

### 9.1 What sets the steady Realtime repair (rows read before the derivation, mechanism only)

From the §7.7 T-send dumps (seeds 19 / 23 / 29, `r_s`, candidate = today's main), data sender, t ≥ 5 s:

| row | cod/src ≥ 5 s | `rr` median | `rsat` median | share of `[SPAN]` ticks with `rlaw=…/sat` |
|---|---|---|---|---|
| `r_s` 19 | 0.190 | 0.207 | 0.207 | 1.00 |
| `r_s` 23 | 0.188 | 0.190 | 0.195 | 0.91 |
| `r_s` 29 | 0.195 | 0.200 | 0.280 | 1.00 |
| `r_leg` 19 / 23 | 0.164 / 0.161 | 0.180 / 0.185 | 0.188 / 0.182 | 0.75 / 0.92 |

- The window-mass term asks for more and r_sat's soft cap holds the rate: steady Realtime repair **is** the knee.
  So the δ seat of the knee is the lever, and no clamp seam is touched (A′'s defect, §8.5).
- Two or three ticks per row read `rr` 0.5 with `pfec` collapsed (ε̂ jumps, the cap binds). A 1/δ term barely moves
  those; they are left as they are.
- The legacy arm's SRTT is about twice S's (`rtt=` 68 against 32 ms in `[DIAG]`), so the same law cuts more there
  (§9.2): the same-binary line G2 moves against S′.

### 9.2 The formula (paper §4.4) and what it predicts

```text
   r_knee(δ)  =  argmin_{r ∈ [0.01, 1]}  [ ln( SRTT/2 + p99(r) )  +  ln(1 + r) / δ ]      (vertex-refined grid)
```

Sentence: *on a busy path each repair displaces one source, so the stream keeps the repair rate that maximises
U = log x − δ·log d, with x = C/(1+r) and d the one-way time plus the p99 recovery tail r_sat already minimises.*
Provenance and shape are in the paper. Knee cut at δ = 50 over SRTT 16 / 25 / 33 / 68 ms (ε̂ 0.03, σ² 6, W 201,
t_sym 43 µs): 0.005 / 0.007 / 0.008 / 0.013; with ô = SRTT instead of SRTT/2 about 1.6× that. At Auto the knee is
about half of r_sat (0.106 against 0.190).

**Predicted for the sim** (written before any candidate row):
- `r_s` steady cod/src (t ≥ 5 s) down by 0.004–0.010 absolute; start-up (0–2 s) down by about as much.
- g_S = goodput(cand `r_s`) / goodput(base `r_s`) = **1.003–1.008**, so G1 = 0.9765·g_S = **0.979–0.984**: on the
  line, not clear of it.
- g_leg ≥ g_S (the legacy SRTT is larger): **G2 is predicted below 0.98**.
- In-order delay at `r_s`: within +2 %. Frame wait: within +2 %.
- Auto saturated (`a_s`): the clamp holds repair near 0; goodput within 0.5 %.
- Auto paced at 70 % (`a_p70_s`): coded share −20 to −50 % (the knee halves where the rate is sat-bound); in-order
  delay up, size unknown: this is the premise's limit (paper §4.4) and the cell carries a harm line.
- Bulk (`k_s`): bit-identical (β = 1, χ = 0).

### 9.3 Screen registration

**Binaries.** Base = `main` `45b7f68b` + this branch's `tests/sim_rt098.rs` (test file only; local commit, pushed as
`rtds-screen-base`). Candidate = branch `rt-delta-seat` (the knee default-on, `[SPAN] rkn=`). Two builds, each in a
fresh Docker volume, `--release --features sim,test-seams`, `RUSTFLAGS="--cfg tokio_unstable"`.

**Cells.** §3's, plus:
- `a_p70_s`: Auto, ρ = 1, 30 MB, fed at 70 Mbit/s (`RWM_PERF_RATE_MBIT=70`), S. The headroom harm cell.
- `r_s_d5`, `x_auto_d5`: Realtime hint and Auto hint at `RWM_DELTA=5`, 100 MB, S. Interior point, reported.

**Seeds.** Fresh **31, 37, 41** on every cell, frames included (none used by §6–§7).
**Verdict rule.** A line holds if it holds on the median and on at least 2 of 3 seeds.
**Translation.** VM S/BL on main with T-send = **0.9765** (rejoin-3 stage R), so predicted VM S′/BL = 0.9765·g_S.

| # | reading | line |
|---|---|---|
| E1 | `rsat − rkn` on the candidate's data-sender `[SPAN]` ticks, t ≥ 2 s, `r_s` (median over ticks) | ≥ 0.002 (the δ term acts); at `k_s` the rate is 0 on both binaries |
| M1 | cod/src t ≥ 5 s at `r_s`, base − cand | ≥ 0.002 (the mechanism: the steady share falls) |
| G1 | 0.9765·g_S (the owner's line, against today's legacy) | ≥ 0.98 |
| G2 | 0.9765·g_S/g_leg (the same binary's legacy) | reported; predicted < 0.98. If G1 holds and G2 fails: "meets 0.98 against today's legacy binary only" (§7.2 rule), to the owner |
| D1 | in-order delay at `r_s`, cand / base | ≤ 1.05 |
| F2 | per-symbol frame wait (`[LAT]` A_x + R over frame symbols 70 000…end, `frames_lat.py`, §7.6 witnesses), `f200_s` and `f400_s`, cand / base | ≤ 1.05 |
| F1 | frame cod/src `f*_s` / `f*_r4` (cand) | reported (both arms move) |
| C1x | ±2 %: `r_s_d49`, `r_s_d51` against `r_s`; `a_s_d049`, `a_s_d051` against `a_s` (candidate) | goodput within 2 %; coded share within max(2 % relative, 0.002 absolute); `rsat − rkn` within 0.002 absolute |
| I1 | Bulk `k_s` cand against base | identical `virt` and `cum` totals |
| I2 | Auto `a_s`, `a_s_d049`, `a_s_d051` cand against base (stated movement) | goodput within 0.5 %; coded share within 0.002 absolute |
| H1 | `p70_s` (Realtime with headroom), cand against base | goodput ≥ −1 %; coded share not higher; in-order delay ≤ 1.05 |
| A1 | `a_p70_s` (Auto with headroom), cand against base | goodput ≥ −1 %; in-order delay ≤ 1.05. Coded share reported |
| X1 | `r_s_d5`, `x_auto_d5` | reported: `rkn` and coded share; one knee at one dial point (same `rkn` distribution within 0.01) |
| R1 | `rho_nl_s` | reported (loss-free: ε̂ ≈ 0, rate 0, identical expected) |

**Decision rule.** Passes if E1, M1, G1, D1, F2, C1x, I1, I2, H1 and A1 hold. A pass goes to the default-on build
(binid line, witness gauge, CI green) and a one-change VM registration draft. A1 failing means the unconditional
premise costs Auto with headroom more than registered: the law goes back to the paper for a displacement weight.
G1 failing with E1 and M1 holding means U at δ = 50 does not buy 0.98 through the knee: reported as the finding.

### 9.4 Finding before any candidate row: the U-optimum knee jumps in δ (stopped; not built, not run)

**What was found** while building the candidate, before any candidate row:
- ln(SRTT/2 + p99(r)) is not convex in r. Its tail_fec term has a cliff where P_fec rises from 0 to 1 near the
  erasure minimum ε/(1−ε).
- Adding the throughput term ln(1+r)/δ therefore moves the global argmin across the cliff at some δ\*, in one step of
  up to 0.3–0.8 in r.
- This is U's keep-or-cut comparison (§8.5, Fable), not a numerical artefact.

**What was tried:**
- the grid vertex refinement (removes quantisation, not the jump);
- a floor at ε/(1−ε) (second jumps above it: 0.067 → 0.08–0.114 at ε̂ 0.06, 0.117 → 0.14–0.17 at ε̂ 0.1);
- the local branch continued from r_sat (folds);
- the first-order step r_sat − (1/δ)/((1+r_sat)·L″) (continuous; matches the argmin at δ = 50 to 0.0003; reads 0.010
  at Auto against 0.106).

**The map** (`dstar.py`, `dstar_auto.py`, output `dstar.out`; 4 000 input points over ε̂ 0.005–0.45, σ² 1.5–20,
SRTT 5–600 ms, t_sym 4.3 µs–28 ms, W 16–512):

| reading | value |
|---|---|
| points with a jump somewhere in δ ∈ [0.003, 5 000] | 2 548 |
| δ\* ≥ 0.4 / ≥ 5 / ≥ 40 | 959 / 42 / 7 (max δ\* 104: ε̂ 0.2, σ² 20, SRTT 5 ms, t_sym 4.3 ms, W 512) |
| a step > 2.5 grid steps inside Auto's ±2 % window | 141 points |
| the same inside Realtime's ±2 % window | 1 point (ε̂ ≥ 0.2 class) |
| c2-like inputs (ε̂ ≈ 0.03, t_sym 43 µs) | jumps only at δ ≤ 0.09 |

**Verdict.** The formula as registered in §9.2 is not continuous in δ. Under CLAUDE.md's invariant it cannot be
built default-on, whatever G1 would read. δ\* reaches 50 at high-loss, slow-send inputs (cold-start and spike ε̂,
call rates), so a Realtime pass could come through the switch rather than the δ term. Per the decision brought to
the advisor, the work stops here, before any candidate row:
- The screen of §9.3 is **not run on a candidate**.
- The engine prototype is kept on branch `rtds-knee-proto` (`e88368e0`; not built, not run).
- Base rows for §9.3 (`main` + the cells, seeds 31/37/41) were started; they are the base side only.

**At c2 the size of the prize is small anyway.** At δ = 50 the δ term moves the knee by 0.005–0.013 over SRTT
16–68 ms. That predicts g_S 1.003–1.008, so G1 0.979–0.984: on the line. It also cuts more on the legacy arm, whose
SRTT is twice S's, so G2 is predicted below 0.98 (§9.2).

**Open design question, for the coordinator and owner.** A continuous knee needs a form that:
- matches the argmin to first order in 1/δ (Realtime is that regime);
- is continuous in δ by proof;
- adds no constant.

Options to weigh, none chosen here:
- the first-order form with an Auto-side bound that is derived, not declared;
- Revision 4's continuous relaxation of a bang-bang optimum, which needs its own derivation;
- pricing the throughput term only where repair displaces source, which removes the Auto movement but needs a
  displacement reading free of turn size (§9.2, paper §4.4).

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

(Written after the screen; see §6.)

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

(Filled from the base rows `r_leg`, `r_r4`, `r_s`, seeds 42, 7, 1; §5.1.)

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

# rec-defect-full-store-holes: what holds main's c8 in-order delay at seconds

Node `rec-defect-full-store-holes`. Evidence so far, from stored VM rows only:
`bbrrs-c8-delay.md` and `bbrrs-69c1-c8.md`. Here: the mechanism read from the code (§1), a
simulator reproduction (§2), a registered simulator variation (§3, registered before its
runs), and a draft VM store-cap run (§4). Host and Docker only; no VM time, no engine change.

Line numbers are on branch `fullstore`, based on github/main `b495c225`.

## 1. Mechanism, from the code

### 1a. The report: 64 ranges, of which the sender acts on the first 20 gaps

- **The receiver encodes at most 64 ranges.** `MAX_SACK_RANGES` (`raptorpath/src/net/sack.rs:522`)
  is ⌊(1155 − 72 − 48)/16⌋ = 64: the largest count whose `WindowAck` (72 B + 16 B per range)
  fits one QUIC DATAGRAM of the 1200-byte guaranteed minimum less 45 B of overhead
  (`SACK_DATAGRAM_BUDGET`, `sack.rs:501`) and a 48 B margin. Its provenance is a resource bound
  (datagram size, RFC 9000 §14), pinned by `window_ack_sack_size_fits_the_control_datagram`
  (`net/tests.rs:1607`).
- **A capped report is a prefix.** `received_sack_ranges` (`sack.rs:542`) stops at the 64th
  received run; everything above it is "not reported (may be in flight)" to the sender.
- **The sender turns a report into at most 20 gaps.** `on_window_ack` inverts the ranges with
  `sack_to_gaps` (`control_msg.rs:728`), which stops at `MAX_NACK_GAPS` = 20
  (`net/mod.rs:227`, `sack.rs:83`). A 64-range report names about 63 gaps; the repair loop
  sees the lowest 20. `MAX_NACK_GAPS` has no derivation beyond its doc comment ("per-report
  gap cap ... the NACK repair loop's per-report work"); it predates the 64-range encoding.
- **So the 64-range cap does not bind repair while the 20-gap cap does.** Raising
  `MAX_SACK_RANGES` alone moves only what the ranges feed besides repair: the per-seq release
  marks (`sack_released`) and the Copa delivery feed. The store gate does not need it past the
  prefix: wire v9's `received_above` count makes the gate converge regardless
  (`store_released_for_gate`, `sack.rs:387`).
- **Cadence.** While the frontier is stalled the receiver sends a SACK-bearing `WindowAck` at
  most every `GAP_ACK_MIN_INTERVAL` = 2 ms (`mod.rs:238`, `receiver.rs:1958`), and each time
  the highest seen seq moves; a timer re-advertises the same prefix every 2×SRTT clamped to
  25–100 ms (`HOLE_NACK_REFRESH_*`, `mod.rs:243`; `receiver.rs:920`).

### 1b. The repair loop on those 20 gaps

`serve_gaps` (`sender_phases.rs:614`) takes the newest snapshot (`take_gap_batch`; older queued
reports are coalesced away), then walks its gaps from the lowest (`sender_phases.rs:790`):

- at most `cached_max_repairs` = 10 × the congestion multiplier retransmits per report
  (`MAX_NACK_REPAIRS_PER_NACK`, `mod.rs:229`; `sender_phases.rs:806`);
- a seq retransmitted less than one pooled SRTT ago is skipped (`sender_phases.rs:876`,
  `retx_cooldown_us`, `recovery_laws.rs:317`);
- a seq whose flight is not yet past its path's time threshold (and not fired by the packet
  threshold) is skipped by the multipath hole law (`RWM_RECOV_MP_LAW`, on).

The other producers are narrower: the tail sweep resends only the cumulative blocker
(`mod.rs:3056`), and the receiver-seat request law is off (`RWM_RECV_REQUEST_LAW=0`).

**The visible window is therefore the lowest 20 gaps above the frontier.** At c8 most of them
are cross-path gaps: seqs still in flight on the slow leg (`[SUCC]`: 96 % of holes close by an
arrival on the other leg). A seq lost on the fast leg is repaired only once it is among the
lowest 20 gaps. The stored VM rows say this is the operating regime: at t = 20 s on a BASE
row the repair loop has visited 412 100 seqs over 8 181 reports (50 per report) and fired
5 049; 396 046 visits were cooldown skips and 11 005 law skips (`[DIAG] mpr[...]`). The loop
mostly re-reads the same few open holes near the frontier.

### 1c. The store and what pauses the sender

- **Outstanding** = retained − released (`mod.rs:2307`–2313), released =
  `max(|SACK marks|, received_above − not retained)` clamped to retained
  (`store_released_for_gate`, `sack.rs:387`). A lost seq above the frontier stays outstanding
  until it is delivered.
- **The cap** at c8 is the pooled law `clamp((1 + q(δ)) · Σ cwnd_i, floor, N · pool)`
  (`pooled_store_cap`, `store_cap.rs:76`; called from `sender_phases.rs:109`). quinn's BBR
  window makes the value exceed the ceiling, so the cap is the ceiling N · pool = 2 × 2048 =
  4 096 (`RWM_STORE_PATH_POOL`, default 2048, `gates.rs:335`).
- **The pause**: `tx_paused = reliable && (outstanding ≥ cap || cwnd_full)` (`mod.rs:2477`);
  paused, the sender stops reading its source and keeps serving acks, gaps and sweeps.

### 1d. The loop this predicts

A hole far above the frontier is invisible to repair until the frontier reaches it, so its
life is about the frontier's wait D itself; the frontier in turn waits on the oldest unrepaired
holes. A backlog therefore sustains itself: once more open holes and cross-path gaps sit above
the frontier than the 20-gap window covers, new losses queue for visibility, the backlog grows,
and the only bound is the store, which pauses the source when outstanding reaches the cap. In
that regime the store's accounting (`bbrrs-c8-delay.md` §2) sets D:

```text
D ≈ κ · (C − Σ_x r_x·E_x) / (r·p)
```

so D scales with the cap C. Direction, as a hypothesis: the gap window causes the regime (holes
keep the store full), the cap sets its size. The opposite direction (free store room draws
holes in) predicts that D follows C but that the gap window does not matter. §3 separates them.

## 2. Simulator reproduction (measured)

**Cell.** `raptorpath/tests/sim_full_store.rs` (`#[ignore]`d harness, one row per run; Docker,
`--release`, `RUSTFLAGS="--cfg tokio_unstable"`). Two legs, Bulk, reliable, `perf::client`
(a backlogged source, as the VM's perf client), 600 MB, `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1
RWM_RDIAG=1`, all gates at their shipped values:

| | VM c8 netem (`tools/l1/lib.sh`) | sim |
|---|---|---|
| leg 0 | 100 Mbit/s, 5 ± 3 ms, GE 1.3 %/50 % (2.53 %) | 100 Mbit/s, 2 + U[0, 6) ms, 2.53 % |
| leg 1 | 20 Mbit/s, 20 ± 5 ms, GE 2 %/40 % (4.76 %) | 20 Mbit/s, 15 + U[0, 10) ms, 4.76 % |
| loss runs | netem drops GSO skbs: 6.3 (leg 0) and 3.5 (leg 1) datagrams lost per dropped skb, medians of the 12 G3 BASE rows | a two-state chain with those mean runs (`LinkCfg::loss_stick`, new; 0 is the old Bernoulli, same draws) |
| queue | netem limit 1 000 packets | 1.25 MB drop-tail |
| reverse | shaped and delayed alike, no loss | same |

The rows are written in the VM battery's file layout, so `bbrrs-c8-delay/waits.py` reads them
unchanged; `full-store-holes/fs_read.py` adds the gap-cap bind (`[FSEAM]`, a new test-seams
counter) and goodput. Each row takes 80–110 s of wall time for 50–56 s of virtual time.

**Baseline, 3 seeds (42, 7, 11), medians; VM = plan 69c1 G3 BASE (12 rows) and
`bbrrs-c8-delay.md` §1.**

| gauge | sim B | VM B |
|---|---|---|
| in-order delay D (source phase) | 1.19 s (1.02–1.42) | 4.34 s (3.71–4.85) |
| hole wait H | 0.96 s | 4.49 s (69b K) |
| same-path hole life `[SUCC]` sp_p50 | 1.97 s | 5.2 s |
| cross-path hole p50 / p90 | 82 / 262 ms | 86 / 221 ms |
| store pinned, share of source ticks | 1.00 | 0.73–0.87 |
| sender paused | 87 % | 78 % |
| SACK report at 64 ranges, share of intervals | 0.96 (0.91–0.98) | 0.96–0.98 |
| reports cut at the 20-gap cap | 0.997 | not gauged |
| store cap C | **1 396** (the law: (1 + q)·Σ cwnd) | **3 645** (the ceiling N·pool = 4 096) |
| round-trip occupancy F = Σ r_x·E_x | 988 | 2 358 |
| hole room C − F | 425 | 1 340 |
| `[SUCC]` open holes | 756 | 2 025 |
| κ = D / (room/(r·p)) | 1.18 (1.04–1.21) | 1.09–1.21 |
| wire loss p (`[TRUTH]`) | 0.043 | 0.036 |
| goodput | 93 Mbit/s | 98.6 Mbit/s |

**Reading.**
- **The regime reproduces.** The store pins on every source tick, the SACK report is full in
  96 % of intervals, the gap list is cut at 20 on 99.7 % of reports, holes live seconds (sp_p50
  2 s against cross-path gaps of 0.1 s), and the store-room accounting closes with the VM's κ.
- **The size does not, and the accounting says why.** The sim's C is the law's value, not the
  4 096 ceiling: quinn's BBR window in the sim is about 1 000 datagrams (the VM's is 8–13× the
  BDP on a bloated netem queue), so the cap sits at about 1 400. With a third of the VM's room the
  sim reads about a quarter of its delay, as D ∝ room predicts.
- **Loss.** The sim's p includes 1.7 points of drop-tail queue loss on leg 0 (its BBR fills the
  1.25 MB queue); the VM's `[TRUTH]` counts tail drops too, at 2.5 % in total on leg 0.

## 3. Registered variation (written and committed before any arm below ran)

Only the baseline B (3 seeds) above has run. Every arm below runs at seeds 42, 7, 11, 23; B
gets seed 23 in the same batch. Same cell, same binary.

### 3a. Seams (test builds only; `test-seams` feature; the release binary is unchanged)

- `RWM_TEST_NACK_GAPS=<n>`: the gap cap in `sack_to_gaps` (shipped 20).
- `RWM_TEST_SACK_RANGES=<n>`: the range cap in `received_sack_ranges` (shipped 64). A report
  longer than 64 ranges does not fit one control datagram, so the wire carries the 64-range
  prefix and the rest rides an in-process side channel keyed by that prefix's
  (`next_expected`, last range): it arrives with its datagram and is lost with it. Two biases,
  both toward helping the arm: the extra ranges cost no wire bytes (at 2 ms cadence, 192 more
  ranges would be about 1.5 MB/s on the reverse path), and a key repeated by a stalled frontier
  returns the newest stash, which may be a few ms fresher than the datagram.
- The store cap: `RWM_STORE=<n>`, the existing static override (it switches the dynamic law off;
  the VM plans' S<n> arms use it). `RWM_STORE_PATH_POOL` would not move C here: the sim's cap is
  the law's value, below the 4 096 ceiling.

### 3b. Arms and predictions

Symbols: D = source-phase in-order delay (fs_read `D`), sp = `[SUCC]` same-path hole life p50,
pin = store-pinned share, G = goodput. Ratios are of arm medians against B's (4 seeds).

| arm | env | prediction |
|---|---|---|
| B | (shipped) | the §2 regime at seed 23 too: pin ≥ 0.9, sack_atcap ≥ 0.9, gap_capped ≥ 0.95, D 0.8–1.8 s |
| I | `RWM_TEST_SACK_RANGES=64 RWM_TEST_NACK_GAPS=20` | **identical to B, row by row** (D, sp, every `[FSEAM]` count): the seam's identity witness |
| S128 | `RWM_TEST_SACK_RANGES=128` | null on repair: gaps/rep stays 20, gap_capped ≥ 0.95; D/B and sp/B in 0.85–1.15 (§1a: ranges past the 20th gap reach only the release marks, which `received_above` already covers) |
| S256 | `RWM_TEST_SACK_RANGES=256` | as S128 |
| G64 | `RWM_TEST_NACK_GAPS=64` | visibility ×3: gaps/rep > 40; **sp/B ≤ 0.6 and D/B ≤ 0.6**; G/B ≥ 1.0 |
| G256S256 | `RWM_TEST_NACK_GAPS=256 RWM_TEST_SACK_RANGES=256` | leaves the regime: **D < 0.4 s, sp < 0.5 s, pin < 0.5**; G/B ≥ 1.0 |
| C700 | `RWM_STORE=700` (×0.5) | C below F (≈ 990): the store throttles the source, **G/B ≤ 0.85**; little hole room, D < 0.6 s |
| C1400 | `RWM_STORE=1400` (×1, static) | as B: D/B 0.75–1.3, pin ≥ 0.9 |
| C2800 | `RWM_STORE=2800` (×2) | still pinned (pin ≥ 0.8); room ≈ 2 800 − F ≈ 1 800, so by D ≈ κ·room/(r·p) with B's κ: **D 3.5–6.5 s (D/B 3–5)**, sp/B ≥ 2, κ within ±0.15 of B's; G/B 0.9–1.05 |
| C2800G | `RWM_STORE=2800 RWM_TEST_NACK_GAPS=256 RWM_TEST_SACK_RANGES=256` | the discriminator at ×2: with visibility the extra room is not filled: **pin < 0.5 and D < 0.5 s** |

### 3c. What decides the direction

- **"Visibility causes the regime, the cap sizes it"** (the §1d hypothesis) is supported if G64
  and G256S256 both cut D as predicted, C2800 scales D with the room, and C2800G stays out of
  the regime.
- **"Free room draws holes in"** (the cap is the cause, visibility is not) is supported if the
  G arms are within ±15 % of B on D and sp while C2800 scales D: then the store size alone sets
  the backlog.
- **Neither** if C2800 does not raise D (D/B < 1.5): the room accounting would then not be what
  sets D, and §2's κ fit is a coincidence of one cap value.
- **If B at seed 23 does not pin** (pin < 0.5), the cell is not retuned: the arms are still run
  and read against the seeds that do pin, and the miss is reported.
- Each arm's executes witness: `[FSEAM] sack_cap=` / `gap_cap=` echo the seam values, gaps/rep
  shows the gap cap acting (G arms > 20), and `win=.../C` shows the static cap (C arms).

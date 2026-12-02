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
  gap cap ... the NACK repair loop's per-report work"); it dates from the first NACK repair
  commit (`628fdb1c`, 2026-03-14).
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
- **Note added after §3's runs (2026-12-02).** The second bullet's "D ∝ room" reads the sim B's
  *mean* cap. §3f shows that this is wrong for the sim's B: its cap is the swinging law
  (624–4 096), not a ceiling as on the VM, and the store's high-water episodes set its D. The
  regime bullets above stand; the size comparison with the VM does not.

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

### 3d. Results (run after the registration commit `85037e62`)

37 rows plus the 3 baseline rows, all at the registered seeds. Rows:
`full-store-holes/sim-rows.tgz` (per row the c/s/drv files in the VM layout and the `[FSEAM]`
line); readout: `full-store-holes/fs_read.out` (`fs_read.py`: every row and the arm medians).
The seam was later reworked so that the release binary is byte-identical to main's (§5). The
reworked seam is the same function in test builds, so the rows stand.

Arm medians (4 seeds; D and sp in s, G in Mbit/s):

| arm | C | room C − F | D | sp | pin | gaps/rep | gap_capped | p | G | D/B | sp/B | G/B |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B | 1 443 (dynamic) | 454 | 1.30 | 2.16 | 1.00 | 20 | 0.997 | 0.043 | 90 | 1 | 1 | 1 |
| I | 1 443 | 454 | 1.30 | 2.16 | 1.00 | 20 | 0.997 | 0.043 | 90 | 1.00 | 1.00 | 1.00 |
| S128 | 1 532 | 471 | 1.32 | 2.23 | 1.00 | 20 | 0.993 | 0.044 | 91 | 1.01 | 1.03 | 1.01 |
| S256 | 1 553 | 513 | 1.55 | 2.88 | 1.00 | 20 | 0.993 | 0.045 | 90 | 1.19 | 1.33 | 1.00 |
| G64 | 1 844 | 666 | 1.17 | 1.84 | 1.00 | 63 | 0.956 | 0.058 | 92 | 0.89 | 0.85 | 1.02 |
| G256S256 | 1 825 | 573 | 1.11 | 1.38 | 1.00 | 168 | 0.209 | 0.068 | 91 | 0.85 | 0.64 | 1.01 |
| C700 | 700 | ≈ 0 | 0.16 | 0.10 | 1.00 | 18 | 0.715 | 0.029 | 108 | 0.12 | 0.05 | 1.19 |
| C1400 | 1 400 | 84 | 0.56 | 0.36 | 1.00 | 20 | 0.995 | 0.037 | 108 | 0.43 | 0.17 | 1.20 |
| C2800 | 2 800 | 1 376 | 3.28 | 3.02 | 1.00 | 20 | 0.998 | 0.042 | 104 | 2.52 | 1.39 | 1.15 |
| C2800G | 2 800 | 977 | 1.19 | 0.79 | 1.00 | 206 | 0.233 | 0.118 | 107 | 0.91 | 0.36 | 1.19 |

### 3e. Scorecard against §3b

| arm | clause | measured | |
|---|---|---|---|
| B s23 | pin ≥ 0.9, sack_atcap ≥ 0.9, gap_capped ≥ 0.95 | 1.00, 0.98, 0.99 | PASS |
| B s23 | D 0.8–1.8 s | 1.99 s | MISS |
| I | identical to B row by row | identical on every column and every `[FSEAM]` count | PASS |
| S128 | gaps/rep 20; D/B and sp/B in 0.85–1.15 | 20; 1.01, 1.03 | PASS |
| S128 | (not predicted) | seed 11 did not finish: at t ≈ 47 s one leg left the active set (`np_act=1`), the cap fell to 1 × pool = 2 048 and the row crawled to the 120 s limit | UNEXPLAINED |
| S256 | D/B and sp/B in 0.85–1.15 | 1.19, 1.33 (seed 42: F > C, G 70) | MISS |
| G64 | gaps/rep > 40 | 63 | PASS (executes) |
| G64 | sp/B ≤ 0.6, D/B ≤ 0.6 | 0.85, 0.89 | **FAIL** |
| G256S256 | D < 0.4 s, sp < 0.5 s, pin < 0.5 | 1.11 s, 1.38 s, 1.00 | **FAIL** |
| C700 | G/B ≤ 0.85 | 1.19 | **FAIL** (goodput rose) |
| C700 | D < 0.6 s | 0.16 s | PASS |
| C1400 | D/B 0.75–1.3, pin ≥ 0.9 | 0.43, 1.00 | **FAIL** on D |
| C2800 | pin ≥ 0.8; κ within ±0.15 of B's | 1.00; 1.164 against 1.149 | PASS |
| C2800 | D 3.5–6.5 s (D/B 3–5), sp/B ≥ 2 | 3.05–3.31 s (2.52), 1.39 | MISS (low) |
| C2800 | G/B 0.9–1.05 | 1.15 | MISS (high) |
| C2800G | pin < 0.5, D < 0.5 s | 1.00, 1.19 s | **FAIL** |

### 3f. Reading

- **The SACK range cap is not the lever** (measured). At 128 and 256 ranges the repair loop
  still gets 20 gaps per report (`[FSEAM]`), and D stays within the seed spread (S128 1.01;
  S256 1.19, carried by one row). This is §1a's reading: the 20-gap cap binds first.
- **The gap cap is a second lever, read cleanly only at a fixed cap** (measured).
  - At the dynamic cap the G arms are confounded: C itself rose (1 443 → about 1 840) and so did
    the room (454 → about 600). Against that, G64 cuts D by 11 % and sp by 15 %, and G256S256
    cuts D by 15 % and sp by 36 %.
  - The clean pair is C2800 against C2800G (same static C): D falls 64 % (3.28 → 1.19 s) and sp
    74 % (3.02 → 0.79 s), although p nearly triples.
  - The store stays pinned in every G arm.
  - Visibility buys that at a wire cost. Retransmits per row (`[DIAG] retx=`, medians): B
    22 900, G64 31 800, G256S256 38 700; C2800 22 300 against C2800G 69 500. Per report the loop
    walks 35 seqs in B and 225 in C2800G, of which cooldown skips 30 and 209 and the hole law
    skips 3 and 9; it fires 1.3 and 6.0 (`mpr[...]`). So the next bind behind the gap cap is
    the cooldown, not the 10-repairs-per-report limit. The extra resends raise p (0.043 →
    0.058 / 0.068; 0.042 → 0.118 at C2800) through the drop-tail queues (inferred: the link's own
    loss is fixed per leg, so the rise is queue drops; the trace split was not read).
- **The store cap sets D** (measured).
  - All static arms pin, and D rises with the room: C 700 / 1 400 / 2 800 gives room ≈ 0 / 84 /
    1 376 and D 0.16 / 0.56 / 3.28 s.
  - The slope between the two arms with room, (3.28 − 0.56) s / (1 376 − 84) = 2.1 ms per
    datagram of room, matches 1/(r·p) = 1/(11 578 · 0.042) = 2.0 ms (C2800's source rate and loss). Holes fill the room the
    cap leaves, and κ is unchanged (C2800 1.16, B 1.15).
  - At room ≈ 0 the law stops applying (κ 3–4): D is then the round trip plus the hole's own
    repair.
- **Direction: neither branch of §3c holds as registered.**
  - "Visibility causes" fails: no gap arm leaves the regime, and C2800G stays pinned.
  - "Free room draws holes in" also misses its own clause: G64's sp/B (0.848) and G256S256's
    D/B (0.848) and sp/B (0.64) are outside ±15 %.
  - The reading the rows support (not registered): **the pin does not need holes, and the cap
    sets how many holes it holds.** C700 and C1400 pin on every tick with room near 0 and
    same-path hole life of 0.10 and 0.36 s, so a full store is not caused by holes. Given a
    cap, the source fills it, and the room left above the round-trip occupancy fills with lost
    seqs waiting for the frontier, one hole-life per r·p of room (the slope above). Causation
    runs from the cap to the backlog.
  - Visibility sets how fast the frontier clears what it can see: at a fixed cap with room
    (C2800) it cuts D by 64 %, at the price of three times the resends.
- **What the registration missed, and why** (inferred).
  - Every B-relative C prediction assumed that B's dynamic cap behaves like a static cap at its
    mean. It does not.
  - B's cap swings 624–4 096: the law follows quinn's cwnd, whose probes reach the 4 096
    ceiling. Outstanding sits above the cap on 13–21 % of ticks, and the source emits nothing on
    11–20 % of ticks (seeds 42, 7).
  - A static cap at B's mean (C1400) halves D and raises goodput by 20 %. Even C2800 beats B on
    goodput (+15 %).
  - So in the sim, B's delay is set by the store's high-water episodes, not by its mean cap, and
    part of the c8 goodput loss is the dynamic law's own swing.
- **VM transfer** (inferred).
  - The VM's cap is the 4 096 ceiling on most ticks (C mean 3 645), not a swinging law. The VM
    therefore sits where the sim's static arms sit, at a larger room (1 340).
  - The sim's slope predicts that the VM's D falls about linearly with C − F. §4 registers that.

## 4. Draft: the registered VM store-cap run (for a later batch; not run)

**Purpose.** Settle on the VM what the sim showed:
- D is set by the store's room, D ≈ κ·(C − F)/(r·p), with κ fixed;
- a smaller cap costs no goodput down to about F.

This is a diagnosis stage, not an engine-merge guard. It is Bulk only, so no fix may cite it as
its guard (`meas-guard-bulk-blind`).

**Cell.** c8-100 Bulk, 600 MB, seeds 42 and 7, `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`.
Binary: current main. No engine change is needed, since both knobs exist.

**Arms.** One session, interleaved; n = 6 per arm (3 reps × 2 seeds). B and R4 run at every
cap, so the node's R4 − B excess is read at each value.

| arm | env | C (expected `win=` cap) |
|---|---|---|
| B | shipped | the 4 096 ceiling (mean ≈ 3 650) |
| B-S2048 | `RWM_STORE=2048` | 2 048, static |
| B-S1024 | `RWM_STORE=1024` | 1 024, static |
| B-P1024 | `RWM_STORE_PATH_POOL=1024` | the law under a 2 048 ceiling (**needs a harness change**: the battery scrubs `RWM_STORE_PATH_POOL` with `env -u`; drop the arm if that change is not made) |
| R4, R4-S2048, R4-S1024 | the same with `RWM_QUIC_CC=bbr_rs` | as above |

The battery already names these arms: `S<n>` sets `RWM_STORE=<n>` and `BRS<n>` sets
`RWM_QUIC_CC=bbr_rs RWM_STORE=<n>` (`ld.log` header of plan 69c1). So B-S2048 is `S2048`,
R4-S2048 is `BRS2048`, and so on.

There is no ×2 arm:
- the shipped ceiling is N · pool = 4 096 at c8, and a larger static store is untested on the VM
  (memory, and the 150 s row timeout at a predicted D near 10 s);
- the sim's C2800 already shows D growing with the room.

**Predictions** (from §3f's slope and the stored B: F ≈ 2 360, r·p ≈ 400/s, κ 1.15). The sim's
goodput gain from a static cap (+15–20 %) is measured against a swinging-law B and is not carried
over: the VM's B sits at its ceiling, so the goodput clauses below only bound a loss.

| arm | store pinned | D (in-order delay mean) | goodput / B | other |
|---|---|---|---|---|
| B | ≥ 0.7 | 3.7–4.9 s (as G3) | 1 | SACK at cap ≥ 0.95 |
| B-S2048 | ≥ 0.9 | **0.2–1.5 s**: C < F, so F must shrink (the queues drain), and the room is what is left | ≥ 0.98 | E0 and E1 fall; SACK at cap below B's |
| B-S1024 | ≥ 0.9 | **≤ 0.6 s** | ≥ 0.95 | leg queues at most half of B's |
| B-P1024 | ≥ 0.7 | between B-S2048 and B: 0.5–2.5 s | ≥ 0.98 | the cap swings below 2 048; outstanding over the cap on some ticks |
| R4 at each C | as B | R4/B falls toward 1 with C: ≤ 1.2 at 2 048 and at 1 024 | R4/B ≥ 0.99 at 1 024 | the room step R4 − B shrinks with C |

**Witnesses, on every row.**
- `win=` cap at the arm's value (static arms exactly; otherwise the row is VOID);
- store-pinned share; `[SACKI]` at-cap share;
- κ = D / (room/(r·p)) on rows with room > 300;
- per-leg E_x and B_x;
- `[TRUTH]` loss: a cap arm that moves p by more than 0.5 points is read with its own p, not
  against B's.

**Falsifiers.** Any of these:
- a static-cap row whose D is not below B's lowest row;
- κ differing from B's by more than 0.2 on rows with room > 300;
- goodput below 0.95 × B at 2 048 (the cap would then be throttling the source, not freeing the
  regime);
- R4/B above 1.3 at 1 024 (the excess would then not be room).

**Cost.** 7 arms × 6 rows × about 60 s ≈ 45 min of VM time plus bring-up. It can ride any batch
whose stages include c8-100.

## 5. Notes and limits

- **Release binary.** The seams sit under `#[cfg(feature = "test-seams")]` and are folded onto
  existing lines (a macro on `sack.rs`'s `use` line, one prefix on `control_msg.rs`'s first
  statement), so no line moves.
  - A release build of this branch and one of github/main `b495c225`, both at `/src` in
    `rust:1-slim-bookworm`, give the same sha256 for the binary, `.text` and `.rodata`
    (binary `803667165f5c…`).
  - The first version of the seam captured a local in a closure and changed `.text`. That
    version ran the rows (its test-build behaviour is the same); it was pushed in `85037e62` and replaced in the next commit.
- **The sim is not the VM.**
  - Its cap is the swinging law, not the ceiling.
  - Its loss is a two-state chain at the VM's mean run length, not netem's GE over GSO skbs.
  - It adds 1.7 points of drop-tail loss on leg 0.
  - One process, 1 ms steps, no reordering within a leg.
- **The side channel** (S128, S256, G256S256, C2800G) costs no reverse-path bytes. A real wire
  with more than 64 ranges would need two datagrams or a different encoding.
- **Open.**
  - Prolonged leg drops in the side-channel arms. Every row shows `np_act=1` on 6–17 ticks
    during start-up (t ≈ 1–3 s). Two rows show far more: S128 seed 11 (316 ticks; one leg left
    the active set at t ≈ 47 s, the cap fell to 1 × pool = 2 048 and the transfer did not finish
    in 120 s) and S256 seed 42 (49 ticks; G 70 Mbit/s, F > C). Both are side-channel range arms
    at the dynamic cap: 2 of 8 such rows, against 0 of the 24 rows without the side channel and
    0 of the 8 G256S256 / C2800G rows. A seam or long-report effect cannot be excluded; the
    S256 MISS rests on the seed-42 row. Not investigated.
  - The queue-drop share behind the G arms' higher p was not read from the traces.
  - `[LAT]`'s pending bound (the node's third clamp) was not touched.

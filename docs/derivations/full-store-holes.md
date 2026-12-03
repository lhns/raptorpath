# rec-defect-full-store-holes: what holds main's c8 in-order delay at seconds

Node `rec-defect-full-store-holes`. Evidence so far, from stored VM rows only:
`bbrrs-c8-delay.md` and `bbrrs-69c1-c8.md`. Here: the mechanism read from the code (§1), a
simulator reproduction (§2), a registered simulator variation (§3, registered before its
runs), and a draft VM store-cap run (§4). Host and Docker only; no VM time, no engine change.

Line numbers are on branch `fullstore2` (github/main `bbfa815d` plus this study; it started on
branch `fullstore` at `b495c225`).

## 0. What the VM already measured (read before the sim)

Stored rows, c8-100 Bulk 600 MB, read with `bbrrs-c8-delay/waits.py` (`row_readout`, source
phase) and the driver's `mean_mbps`; medians of n = 6 (54b) and n = 4 (56). Reader:
`full-store-holes/vm_read.py`, output `full-store-holes/vm_read.out`.

| plan, arm | what it is | cap C | room C − F | D | goodput |
|---|---|---|---|---|---|
| 54b B2048 | main seat, shipped pool 2048 | 3 559 | 1 174 | **4.44 s** | **98.5** |
| 54b B1024 | pool 1024 | 1 998 | 124 | **0.93 s** | **107.0** |
| 54b B640 | pool 640 | 1 269 | 10 | 0.38 s | 106.7 |
| 56 P640 | pool 640, main | 1 269 | 18 | **0.38 s** | 106.5 |
| 56 P256 | pool 256, main | 512 | −4 | **0.09 s** | 106.0 |
| 54b L2048 | lever B (gap cap 64) at the shipped store | 3 605 | −7 | **0.91 s** | **107.9** |

(`docs/l1-raw/s54/rep54b-diag-ld.tgz`, `docs/l1-raw/s56/rep56-diag-ld.tgz`.)

- **Both levers this study varies were already measured on the VM.** A smaller pool cuts D
  from 4.4 s to 0.9 s (1024) and 0.1 s (256) and raises goodput by 8.6 %; lever B (the
  20-gap literal raised to 64) at the shipped store cuts D to 0.9 s with the same goodput.
- **The 20-gap literal is ledger C02** (`law-ledger.yaml`: "20 none (a report-size choice)"),
  and its fix, lever B, is built and VM-guarded (status §52–§54, roadmap `rec-leverb-guard`).
- **`store-law.md` §3.4 treats the two as one inequality**, transit* < P_h(G_h): old holes
  accumulate once the store's transit exceeds P_h, which scales with the gap horizon G_h over the
  loss-run rate. Measured on these 54b rows: P_h(20) ∈ (1.9 k, 2.5 k) at c8 (B1024 shows no old
  holes, B2048 1 289); predicted P_h(64) ≈ 6–8 k (L2048: none at 4.1 k). So store size and gap
  horizon are one condition of the store law, not separate fixes.
- **The owner ruled on both** (14, 16 and 19–20 Nov, `docs/roadmap/nodes.yaml`
  `rec-leverb-guard` notes): lever B and a smaller pool constant are workarounds; the fix is the
  store law (`store-law-derivation`).

So this study's sim results replicate stored VM facts at a smaller scale; what is new here is
the mechanism reading (§1), the sim's fidelity limits (§2, §3g) and the registration-ready VM
draft (§4), which is a diagnosis, not a fix candidate.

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
- **The cap** at c8 is the pooled law on the anchor sum:

  ```text
  C = clamp( (1 + q(δ)) · Σ_i max_bw_i · min_rtt_i , floor , N · pool )      1 + q(Bulk) = 1.1
  ```

  `store_cap_pool_inputs` (`channel_set.rs:113`) sums each live path's Copa `bdp_anchor()`
  (`copa.rs:1458`: windowed max rate × windowed min RTT), and `pooled_store_cap`
  (`store_cap.rs:76`) applies the value multiplier (`RWM_DELTA_CAP` on: 1 + q(δ), q = 0.10 at
  Bulk; `RWM_SUM_CAP` on: Σ counted once) and the clamp. In the sim at t = 7.5 s:
  (561 + 714) × 1.1 = 1 403 = `win=`. This is the shipped seat
  (`sender_phases.rs:175` the inputs, `:191`–209 the pooled cap, in the `else` branch). The Σ cwnd form is a different branch,
  taken only `if copa_feed.is_some()` (`sender_phases.rs:85`); the VM rows echo
  `RWM_COPA_FEED=0`, so it does not run there. N · pool = 2 × 2048 = 4 096
  (`RWM_STORE_PATH_POOL`, default 2048, `gates.rs:335`).
- **Why the VM's cap is the ceiling** (status §3.8 items 8–9, `p0-dwell-diag.md`): `min_rtt` is a
  10 s minimum of the app-echo RTT, which includes the sender's own queue. When the start-up
  sample leaves the window (t ≈ 10.3 s) it re-seeds from the queue-inflated RTT (95–129 ms on a
  10 ms path) and latches there, since the queue it measures is kept standing by the cap it
  feeds. The law then asks 12–43 k and the clamp binds on 0.74–0.98 of each run.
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
| loss runs | netem steps GE per GSO skb: about 2 skbs per burst (1/q), 6.3 (leg 0) and 3.5 (leg 1) datagrams per skb (medians of the 12 G3 BASE rows), so about 12 and 9 datagrams per run (`tools/l1/lib.sh` 150–172) | per-datagram Gilbert-Elliott (`Burst::GilbertElliott`, main's sim phase 2) at mean runs 6.3 and 3.5 datagrams: **about half the VM's** (the registered rows used an equivalent two-state chain, §3d) |
| queue | netem limit 1 000 *skbs*: about 6× (leg 0) and 3.5× (leg 1) the sim's bytes | 1.25 MB drop-tail |
| reverse | shaped and delayed alike, no loss | same |

The rows are written in the VM battery's file layout, so `bbrrs-c8-delay/waits.py` reads them
unchanged; `full-store-holes/fs_read.py` adds the gap-cap bind (`[FSEAM]`, a new test-seams
counter) and goodput. Each row takes 80–110 s of wall time for 50–56 s of virtual time.

**Baseline, 3 seeds (42, 7, 11), medians; VM = plan 69c1 G3 BASE (12 rows) and
`bbrrs-c8-delay.md` §1.** These are the registered rows on the branch's first loss chain; on
main's GE chain B reads D 1.45 s, C 1 594, room 568, κ 1.11, goodput 89 (§3d).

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
| store cap C | **1 396** (time mean of the re-seed swing, below) | **3 645** (the ceiling N·pool = 4 096 after the latch) |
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
- **The size does not.** The sim's cap is the same anchor-sum law (§1c), and it goes through the
  same `min_rtt` re-seed, but it does not latch. On B s42 the cap holds 1 403 until t = 10.5 s;
  then the start-up sample leaves the window, `min_rtt` re-seeds from the queue-inflated RTT
  (11 → 40 ms on leg 0, 42 → 121 ms on leg 1) and the cap jumps to the 4 096 ceiling, as on
  the VM. About 2 s later a low sample re-enters (leg 0: 6–9 ms), the cap collapses to about
  1 100, and outstanding sits above it with the source fully paused for about 3 s
  (`paused=100%`, t = 13–16 s). The cycle repeats every ~16 s (10.5, 26.5, 42.5 s). The VM's
  bigger netem queue (6× in bytes) keeps its RTT inflated, so its re-seed latches. So the
  sim's mean cap (~1 400) is a time average of that swing, not a static cap, and the sim's D
  is not comparable with the VM's through the room (`full-store-holes/cap_trace.py`).
- **Loss.** The sim's p includes 1.7 points of drop-tail queue loss on leg 0 (its BBR fills the
  1.25 MB queue); the VM's `[TRUTH]` counts tail drops too, at 2.5 % in total on leg 0.
- **Correction (2026-12-02, after review).** The first version of this section read the sim's
  cap as "(1 + q)·Σ cwnd below the ceiling" and compared D with the VM's through the mean room.
  Both were wrong: the Σ cwnd branch does not run (§1c), and the sim's cap is the re-seed swing
  above.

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

**Replication on main's Gilbert-Elliott chain (after the rebase onto `bbfa815d`).** The
registered rows above used the branch's own two-state chain (`LinkCfg::loss_stick`, commit
`85037e62` on branch `fullstore`). Main's sim phase 2 brought `Burst::GilbertElliott`, so the
harness now maps `SIM_LEG`'s run field to it (q = 1/run, p = loss·q/(1 − loss)) and the chain
is dropped. That changes every row's loss draws, so all 40 rows were re-run at the same arms
and seeds, plus BRUN2: B at the VM's run lengths in datagrams (12.6 and 8.75, §2's table),
seeds 42, 7, 11, 23. Not a registered test: a replication of the table above. Rows:
`full-store-holes/sim-rows-ge.tgz`; readouts `fs_read_ge.out` (every row) and
`fs_read_ge_clean.out` (leg-drop rows removed).

- **Leg drops are common on this chain**: 6 of 44 rows lose a leg for more than 20 ticks after
  t = 5 s (C700 s11 and s7, BRUN2 s23 did not finish; C1400 s42 took 116 s; BRUN2 s11;
  G256S256 s11). Three of them are in arms with no seam at all (C700, C1400, BRUN2), which
  settles §5's question: the drops are the link model, not the seam. The medians below leave
  those rows out (the §4d VOID rule).

| arm (GE) | n | C | room | D | sp | gaps/rep | p | G | D/B | G/B |
|---|---|---|---|---|---|---|---|---|---|---|
| B | 4 | 1 594 | 568 | 1.45 | 2.23 | 20 | 0.044 | 89 | 1 | 1 |
| I | 4 | 1 594 | 568 | 1.45 | 2.23 | 20 | 0.044 | 89 | 1.00 | 1.00 |
| S128 | 4 | 1 487 | 460 | 1.19 | 2.23 | 20 | 0.045 | 91 | 0.82 | 1.02 |
| S256 | 4 | 1 609 | 543 | 1.62 | 2.36 | 20 | 0.046 | 91 | 1.11 | 1.01 |
| G64 | 4 | 1 824 | 587 | 1.21 | 2.03 | 63 | 0.056 | 90 | 0.83 | 1.01 |
| G256S256 | 3 | 1 792 | 545 | 1.18 | 1.31 | 172 | 0.062 | 92 | 0.81 | 1.03 |
| C700 | 2 | 700 | ≈ 0 | 0.15 | 0.10 | 18 | 0.028 | 107 | 0.11 | 1.20 |
| C1400 | 3 | 1 400 | 68 | 0.57 | 0.39 | 20 | 0.038 | 108 | 0.39 | 1.21 |
| C2800 | 4 | 2 800 | 1 376 | 3.39 | 3.02 | 20 | 0.042 | 103 | 2.33 | 1.15 |
| C2800G | 4 | 2 800 | 961 | 1.22 | 0.79 | 206 | 0.117 | 104 | 0.84 | 1.17 |
| BRUN2 | 2 | 1 743 | 663 | 1.33 | 2.29 | 20 | 0.047 | 94 | 0.91 | 1.05 |

- **Every reading of §3f replicates.** At the dynamic cap the range and gap arms all land in
  0.81–1.11 × B (S128 0.82, S256 1.11, G64 0.83, G256S256 0.81): this chain's seed spread is
  wide enough that the dynamic-cap rows resolve no gap effect, as §3f said of the confounded
  G arms. Only the fixed-cap pair resolves it: D falls 64 % (C2800 3.39 s → C2800G 1.22 s); the static caps give D 0.15 / 0.57 / 3.39 s at room ≈ 0 /
  68 / 1 376, and the two-point slope is (3.39 − 0.57) s / 1 308 = 2.2 ms per datagram; every
  static arm gains 15–21 % goodput. I is again identical to B on every row.
- **The VM's run length does not move the regime** (BRUN2, 2 clean rows): D/B 0.91, goodput
  1.05, store pinned. But it doubles the leg-drop exposure (2 of 4 rows), as §5's mechanism
  predicts for longer runs.

### 3e. Scorecard against §3b

| arm | clause | measured | |
|---|---|---|---|
| B s23 | pin ≥ 0.9, sack_atcap ≥ 0.9, gap_capped ≥ 0.95 | 1.00, 0.98, 0.99 | PASS |
| B s23 | D 0.8–1.8 s | 1.99 s | MISS |
| I | identical to B row by row | identical on every column and every `[FSEAM]` count | PASS |
| S128 | gaps/rep 20; D/B and sp/B in 0.85–1.15 | 20; 1.01, 1.03 | PASS |
| S128 | (not predicted) | seed 11 did not finish: leg 0's QUIC connection idled out after 22 consecutive losses at quinn's minimum window, and the row crawled on one leg to the 120 s limit | explained after the fact (§5): a link-model artifact, not the seam |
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
  - B's cap swings 624–4 096: the `min_rtt` re-seed lifts it to the ceiling and the next low
    sample drops it (§2). Outstanding sits above the cap on 13–21 % of ticks, and the source emits nothing on
    11–20 % of ticks (seeds 42, 7).
  - A static cap at B's mean (C1400) halves D and raises goodput by 20 %. Even C2800 beats B on
    goodput (+15 %).
  - So in the sim, B's delay is set by the store's high-water episodes, not by its mean cap, and
    part of the c8 goodput loss is the dynamic law's own swing.

### 3g. What transfers to the VM, and what does not

Read against the stored VM rows of §0.

- **The gap lever does not transfer in size.** Sim G64 cuts D by 11 % at the dynamic cap; on
  the VM, lever B (gap cap 64, 54b L2048 against B2048) cuts it by 79 % (4.44 → 0.91 s). The
  sim's G arms are confounded by the swinging cap (§3f), so the sim says nothing about the
  lever's VM size.
- **The goodput gain splits in two.** The sim's +15–20 % (static cap against B) is mostly the
  swing: B's source is fully paused (`paused=100%`) on 0.11–0.20 of source ticks (median 0.13;
  `full-store-holes/paused_share.py`), every static arm on none. That ~13–15 points is the
  re-seed collapse of §2 and does not transfer: the VM latches at the ceiling instead. The
  remainder (a few points; the reviewer's estimate is ~4) would be the end-of-run drain that a
  smaller room shortens. That split is not measured here (the `[DIAG]` source counter does not
  mark the source's end on B rows); what is measured is that the VM, which has no swing, gains
  1.086 × at pool 1024 (§0).
- **The 2.1 ms/datagram slope is Little's law from two points**, C1400 (room 84) and C2800
  (room 1 376), and C1400 sits in the excluded small-room regime (κ ≫ 1, below). It agrees with
  1/(r·p) but is not a fit. The VM's own pair reads 3.35 ms: (4.44 − 0.93) s / (1 174 − 124)
  (54b B2048 against B1024), against 1/(r·p) = 1/(11 403 × 0.029) = 3.0 ms (r·p ≈ 331/s).
- **Sim fidelity, two known gaps.** The netem limit counts skbs, so the VM's queues are about
  6× (leg 0) and 3.5× (leg 1) the sim's 1.25 MB; and the VM's loss runs are about twice the
  sim's in datagrams (netem steps GE per GSO skb, ~2 skbs per burst; `tools/l1/lib.sh`
  150–172). The first is why the VM's `min_rtt` latches and the sim's does not; the second
  clusters the VM's holes into longer runs at the same loss rate.

## 4. Draft: VM store-room diagnosis (registration-ready; not run)

**What it is.** A diagnosis stage for the store law, not a fix candidate. The owner ruled that a
smaller pool constant is a workaround and the fix is the store law (§0); a pool value chosen
per cell would also be a constant standing in for the law, and selecting one by cell or hint
would break the no-mode-switch rule. The run asks one question the store-law derivation
needs: **does in-order delay follow the store's hole room, D ≈ κ·(C − F)/(r·p) with one κ, at a
room the stored rows do not cover (300–1 100), and is the R4 − B step the room step?** It is
Bulk only, so no engine change may cite it as a guard (`meas-guard-bulk-blind`).

### 4a. Score the B clauses on the stored rows first

Three of the clauses below are already decided by plans 54b and 56 (§0, `vm_read.out`). Scored
now, before any session; the session's B arms at pools 2048 and 1024 are therefore labelled
**controls (replications)**, not tests.

| clause | stored rows | value | verdict |
|---|---|---|---|
| B at pool 2048: D 3.7–4.9 s | 54b B2048 (n = 6) | 4.44 s | PASS |
| B at pool 1024: D 0.75–1.0 s | 54b B1024 (n = 6) | 0.93 s | PASS |
| B at pool 1024: goodput / pool 2048 in 1.05–1.11 | 54b B1024 / B2048 | 107.0 / 98.5 = 1.086 | PASS |
| κ in 1.05–1.30 on arms with room > 300 | 54b B2048 (room 1 174) | 1.19 | PASS |
| (no clause) rooms between 124 and 1 174 | none stored | — | the gap this run fills |

### 4b. Arms (existing battery entries, not `RWM_STORE`)

`RWM_STORE=<n>` is a static override that switches the dynamic law off, so it would measure a
different machine. The pool arms use plan 56's `P<pool>` entry (`loopdiag_battery.sh:523`:
`RWM_STORE_PATH_POOL=<pool>`, nothing set at 2048, pool checked against the `[GATES]` echo by
the parser). R4 at a pool has no entry yet (checked: `BRS<n>` pairs `bbr_rs` with
`RWM_STORE`, plan 67's armspec sets only the pool, and 69c1's R4 was a candidate binary seat,
not an env arm): **one harness change**, an `RP<pool>` token = `P<pool>` +
`RWM_QUIC_CC=bbr_rs` (main's switch for the in-tree BBR, gate off, as 69c1's R4), with the
parser's pool and CC echo checks extended to it. One seat: current main's binary, no build.

| arm | env | role | expected C (source phase) |
|---|---|---|---|
| P2048 | (shipped) | control, replicates 54b B2048 | ≈ 3 550 (ceiling 4 096) |
| P1536 | `RWM_STORE_PATH_POOL=1536` | **test: the middle room** | 2 650–3 000 (ceiling 3 072) |
| P1024 | `RWM_STORE_PATH_POOL=1024` | control, replicates 54b B1024 | ≈ 2 000 (ceiling 2 048) |
| RP2048 | `RWM_QUIC_CC=bbr_rs` | control, replicates 69c1 R4 | ≈ 3 700 |
| RP1536 | `RWM_QUIC_CC=bbr_rs RWM_STORE_PATH_POOL=1536` | **test** | 2 650–3 000 |
| RP1024 | `RWM_QUIC_CC=bbr_rs RWM_STORE_PATH_POOL=1024` | **test** | ≈ 2 000 |

Cell c8-100 Bulk, 600 MB, `RWM_GEN=0 RWM_DIAG=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=300` (plan
56's env). Seeds 42 and 7, 3 reps each: n = 6 per arm, 36 rows.

**Rotation.** Six groups (seed × rep); each group runs all six arms, in the table's order
rotated by one position per group (a 6 × 6 Latin square), so no arm always runs first or
after the same neighbour.

### 4c. Predictions, from the accounting

Inputs, all stored: B's round-trip occupancy F_B = 2 383 (54b B2048); R4's is about 500 lower,
F_R4 = 1 861 (69b R4, `bbrrs-c8-delay.md` §2: R4 cuts leg 0's wire queue); r·p = 331/s
(54b: r 11 403/s, p 0.029); κ = 1.10–1.25 (54b B2048 1.19; 69b B 1.11–1.21, R4 1.12–1.17).
C at pool 1536: the clamp binds after the t ≈ 10 s latch, and the stored mean C / ceiling is
0.87 (2048) to 0.98 (1024), so C ≈ 2 650–3 000.

Assumption, stated so it can fail: at a cap above its natural occupancy an arm keeps it
(F = F_nat); at a cap below, occupancy is squeezed to about the cap, and R4 cannot hold more
than B at the same cap: F_R4(C) = min(1 861, F_B(C)).

```text
room = C − F                    D = κ · room / (r·p)                 R4 − B step = κ · (F_B − F_R4) / (r·p)
```

| arm | room | D | other |
|---|---|---|---|
| P2048 | ≈ 1 170 (control) | 3.7–4.9 s | goodput 1 (the reference) |
| **P1536** | 270–620 | **0.9–2.3 s** | goodput / P2048 1.02–1.09 |
| P1024 | ≈ 120 (control) | 0.75–1.0 s | goodput / P2048 1.05–1.11 |
| RP2048 | ≈ 1 850 (control) | 6.0–6.9 s | RP2048 / P2048 1.35–1.50 |
| **RP1536** | 790–1 140 | **2.6–4.3 s** | **RP1536 − P1536 = 1.3–2.3 s** (ΔF ≈ 500 at κ 1.10–1.25) |
| **RP1024** | ≈ 140 (F_R4 squeezed to F_B) | **0.7–1.3 s** | **RP1024 / P1024 0.8–1.4**: the step closes when neither arm has room |

### 4d. Locked scoring

- **Statistic.** Per row, `waits.row_readout` over the source phase (D, `room_rt`, `kappa`,
  `Csrc`, `pin_src`) and the driver's `mean_mbps`. Per arm, the median over its scored rows.
  Ratios are of arm medians in this session (goodput against this session's P2048, R4 against
  P at the same pool). The κ clause is read only on rows with `room_rt` > 300.
- **Clauses.** Each bold cell in §4c is one clause, PASS if the arm median lies in the band.
  Plus: κ of every arm with room > 300 in 1.05–1.30. The controls are reported against §4a's
  stored values, not scored.
- **VOID and replacement.** A row is VOID if: its `[GATES]` echo (both ends) does not show the
  arm's pool and CC with `RWM_STORE` unset and `RWM_COPA_FEED=0`; it does not finish (rc ≠ 0 or
  `dnf`); `np_act=1` on more than 20 ticks after t = 5 s (a leg drop, §5; the stored 54b and 56
  c8 rows show 0–4 such ticks, so the rule voids no control); or the battery's
  co-tenant / IO-pressure check flags it. Each VOID row is re-run once, at the end of the
  session in the same seed and rep slot. An arm with fewer than 4 scored rows is UNSCORED, and
  its clauses report as such.
- **Falsifiers.** P1536's D outside 0.9–2.3 s with its room inside 270–620; κ outside
  1.05–1.30 on any arm with room > 300; RP1536 − P1536 outside 1.3–2.3 s or of the wrong sign;
  RP1024 / P1024 above 1.4. Any of these says D is not set by the room alone, which the store
  law's room term assumes.

### 4e. Witnesses, on every row

- `[GATES]` knob echo, both ends: `RWM_STORE_PATH_POOL`, `RWM_QUIC_CC`, `RWM_STORE` unset,
  `RWM_COPA_FEED=0`.
- Cap-clamp bind fraction: `[SUMCAP] pin=` (the share of refreshes where the law's value is
  above N·pool), reported per arm; P1536's C prediction assumes it is ≥ 0.7.
- Per-leg `min_rtt` (`[DIAG]` `rtp` per path) and the time of its re-seed: the latch is what
  puts C at the ceiling (§1c).
- Drain-tail split: goodput over the source phase and over the drain, so a goodput change is
  attributed to the steady state or the tail (§3g).
- `np_act`: leg-drop ticks after t = 5 s (the VOID rule).
- CPU: the driver's `CPU:` line, sender and receiver, so a cap arm that moves CPU is visible.

**Cost.** 36 rows × about 60 s ≈ 40 min plus bring-up, and the one `RP<pool>` arm token. It can
ride any batch with c8-100 stages.

## 5. Notes and limits

- **Release binary.** The seams sit under `#[cfg(feature = "test-seams")]` and are folded onto
  existing lines (a macro on `sack.rs`'s `use` line, one prefix on `control_msg.rs`'s first
  statement), so no line moves.
  - A release build of this branch and one of github/main `b495c225`, both at `/src` in
    `rust:1-slim-bookworm`, give the same sha256 for the binary, `.text` and `.rodata`
    (binary `803667165f5c…`).
  - The first version of the seam captured a local in a closure and changed `.text`. That
    version ran the rows (its test-build behaviour is the same); it was pushed in `85037e62` and replaced in the next commit.
  - After the rebase onto `bbfa815d` (branch `fullstore2`), the binid workflow (run
    46948124513, dispatched on the head) builds every commit of the range: the second commit and
    the head are byte-identical to main (binary sha256 `3ea6c727…`); the first commit, the
    registration with the closure seam, differs as above, so the run reads "changed". A merge
    that keeps that commit needs a squash or a binid note for it.
- **The sim is not the VM.**
  - Its cap is the re-seed swing, not the latched ceiling (§2).
  - Its loss is GE per datagram at half the VM's run length in datagrams, not netem's GE over
    GSO skbs; and its queues are a fraction of netem's skb-counted limit (§3g).
  - It adds 1.7 points of drop-tail loss on leg 0.
  - One process, 1 ms steps, no reordering within a leg.
- **The side channel** (S128, S256, G256S256, C2800G) costs no reverse-path bytes. A real wire
  with more than 64 ranges would need two datagrams or a different encoding.
- **Qualifier (2026-12-03, `quinn-bhat.md`).** S128 seed 11's lost leg is the ProbeRtt artifact: on the sim's
  1 ms clock quinn's b̂ is one packet per ms, so the window falls to 4–6 datagrams. The sim results of this
  section stand.
- **The leg drops are a link-model artifact meeting quinn's back-off and idle timeout; not the
  seam, not a deadlock** (re-run with traces, 2026-12-02). Registered rows: S128 s11 (316 ticks
  of `np_act=1`, did not finish in 120 s) and S256 s42 (49 ticks). The rows are deterministic:
  S128 s11 re-run on its own harness (`FS_TRACE=1`) reproduces exactly. At the head, on main's
  GE chain, C700 s7 (an arm with no seam) was traced the same way. Readout
  `full-store-holes/leg_trace.py`; outputs `leg_trace_S128_s11.out` (old chain) and
  `leg_trace_C700_s7_ge.out` (GE, head). Both traces read the same:
  - quinn's leg-0 window falls to its minimum (5 701 B in S128 s11 at t = 33.2 s; 6 651 B in C700
    s7 at 30.2 s). Measured from `qcwnd=`; the cause is not read here (inferred: the §47 quinn
    BBR collapse or the start of the loss run itself);
  - from then on every client-to-server datagram on leg 0 is lost: **22 in a row** (S128 s11,
    t = 33.63–65.07 s: 6 data datagrams and 16 PTO probes, in pairs at 33.8, 34.1, 34.6, 35.6,
    37.5, 41.5, 49.3 and 65.1 s, doubling back-off) and **25 in a row** (C700 s7, 30.35–84.94 s),
    all `drop_loss`. The server-to-client direction (no loss) delivers the server's probes;
  - the engine marks the leg inactive (`np_act=1`, sustained) at t ≈ 44 s in both rows, 10–14 s
    after the leg went silent;
  - the server last hears leg 0 at 33.64 s / 30.34 s and sends its last probe at 52.2 s / 56.0 s;
    the client's last probes are at 65.1 s / 84.9 s. Both are consistent with quinn's 30 s idle
    timeout (`QUIC_IDLE_TIMEOUT`, `quic.rs:224`) closing each end 30 s after it last heard the
    other (inferred from the constant and the timing; no log line shows the close). The rest of
    the row runs on leg 1 (cap 1 × pool) at 20 Mbit/s.
  - **Why it is the link model.** The chain is per datagram: in the loss state each datagram is
    lost with probability 1 − 1/run = 0.84 (run 6.3), and the state only moves when a datagram
    is sent. A sender down to PTO probes stays in a loss run for seconds, and 22–25 in a row is
    about 0.84²¹ to 0.84²⁴ ≈ 0.015–0.03 per run that starts at a trickle. netem steps its chain
    per skb with q = 0.5, so the same run of lost probes would be about 0.5²¹ ≈ 5·10⁻⁷ on the
    VM; the stored 54b and 56 c8 rows show at most 4 `np_act=1` ticks after t = 5 s. Main's
    `Burst::GilbertElliott` is per datagram too, and its re-run shows the exposure: 6 of 44
    rows drop a leg (§3d).
  - **Not the seam.** The seam changes no link draw and no quinn state; it moves the
    trajectory. B s11 on the old harness never drops a leg, and on the GE chain three of the six
    leg-drop rows are in arms with no seam at all (C700, C1400, BRUN2), one of them traced
    above.
  - **Not a deadlock: the link really delivers nothing on leg 0.** Recorded for the owner, an
    engine liveness note: the engine does not re-dial a leg whose QUIC connection idles out, so
    the row continues on one leg to the end. A real 30 s one-way blackout would do the same.
    Whether a leg should be re-established is a liveness design question outside this node;
    nothing here says it happens on the VM.
  - S256 s42's 49 ticks were not re-traced; they recovered inside the idle timeout.
- **Open.**
  - `[LAT]`'s pending bound (the node's third clamp) was not touched.

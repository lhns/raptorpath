# quinn-bhat: why quinn's b̂ reads ~10 Mbit/s on the sim's 100 Mbit/s leg (diagnosis; 2026-12-03)

Suggested node: `cc-defect-quinn-bhat-low`, track cc. Host only:
- quinn-proto source;
- stored sim and VM rows;
- two host tests (`cc_sim`, test-only);
- three sim rows run with a diagnosis-only trace patch.

No engine behaviour change, no VM.

Inputs:
- `leg-liveness.md` §2.1 (github/leg-redial) and `sim-c8-honest-inputs.md` §6.6;
- round-1 sim rows `sim-c8-honest-inputs/reg-rows-*.tgz`;
- VM rows of hoff69 69b (`docs/l1-raw/hoff69/69b/{k,a,l}/diag-ld.tgz`) and s70 70a (`docs/l1-raw/s70/run70a.tgz`).

quinn is quinn-proto 0.11.14 (Cargo.lock). `Q:bbr/…` means `src/congestion/bbr/…`; `Q:connection/…` means
`src/connection/…`. Scripts and outputs are in `quinn-bhat/` (§7).

## 0. Result

**Cause: quinn's bandwidth estimator measures the host's event clock, not the path. On the simulator's 1 ms
clock, that gives b̂ = one packet per millisecond = 1 267 000 B/s ≈ 10.1 Mbit/s, on every leg, whatever the
link rate.** The tiny ProbeRtt window that lets one loss run kill leg 0 follows from it.

**On the VM the same estimator over-reads, by at least 4×.** Leg 0's ProbeRtt window there is 256–729 datagrams, not
4–6. The death chain of `leg-liveness.md` enters through that ProbeRtt window, and that entry is a **simulator
artifact**: it does not occur on the VM's c8. A second entry to a 4-datagram window, the recovery floor, does occur
on the VM, but only in the transfer tail (§4). It is not bounded here.

**Whose defect.**
- **quinn's:** the sampler is per packet and between adjacent events (§1). It is the same mechanism as
  `bbrrs-c2-goodput.md` D1, seen from the other side.
- **The simulator's:** the 1 ms clock (`sim.rs:27–31`) caps the sampler at s / 1 ms.
- **Not our usage:**
  - b̂ sits exactly on the clock cap (§3.2).
  - App-limited marking or the datagram path can only keep a sample *out* of the raise-only filter. They cannot
    put b̂ on s / 1 ms.
  - Ack frequency and placement change which packet is first in an ACK event, so they move s by a few bytes.
    They do not move the 1 ms.

**Evidence.** Items 2–5 are absolute pins; item 1 is a fit, given with its null rate.
1. **Arithmetic on stored rows (§2).** The near-mark ProbeRtt windows of the round-1 sim rows are
   floor(0.75 · m · s), with m a whole number of ms and s a packet size:
   - leg 0: 587 of 845 (69 %) solve with s = 1 261–1 267 B and m = 6–9 ms. A random value in the same range does
     so 0.64 % of the time.
   - leg 1: 458 of 886 (52 %) solve with s = 1 265–1 267 B and m = 32–38 ms (null 0.26 %).
   - So leg 1 (20 Mbit/s) also reads about 10 Mbit/s. Its window is 30–32 kB only because its m is 5× longer,
     which is why leg 1 "shows no near-mark stalls".
2. **cc_sim law test (§3.1).** Real quinn connections on c8's leg-0 link (`quinn_bhat_is_one_packet_per_clock_step`).
   - b̂ = s/Δ exactly at every poll grid: Δ = 1 ms gives 0.105 × link, 2 ms gives 0.053 (half).
   - Finer grids follow the same law: 250 µs gives 0.42 × link; 50 µs gives 2.1 × link, an over-read.
   - Every ProbeRtt window equals max(floor(0.75 · b̂ · min_rtt), 4 · MTU).
3. **The c8 simulator itself (§3.2).** The diagnosis patch prints quinn's whole BBR state. In three c8 rows
   (FW W 256 s209 and s221, F W 256 s205):
   - leg 0's b̂ ends at **1 267 000 B/s = 1 267 B per 1 ms** in all three; leg 1's at 1 266 000 B/s.
   - Every step of its history is s / 1 ms, with s a client packet size (1 267 B is one: 422 such packets on leg
     0 in s209).
   - All 15 leg-0 floor ticks equal floor(0.75 · b̂ · min_rtt): 13 against the latest `[QBBR]` line, and 2 against
     the next one, because ProbeRtt refreshed min_rtt between the tick and the read.
4. **Isolation (§3.3).** Same 1 ms grid; quinn's BBR with **only** the sampler replaced by the per-flight one:
   - b̂ reads 0.54–1.11 × link.
   - ProbeRtt windows after 1 s are 49 295–90 666 B (39–72 datagrams).
   - In the c8 simulator itself, `RWM_QUIC_CC=bbr_rs` reads leg 0 at 0.90–1.29 × link on all three rows.
     Leg 0's window never falls below 364 datagrams, and no leg dies (§3.4).
5. **The VM (§4).** In all 36 quinn-BBR c8 rows (69b B and Z, 70a P), leg 0 dips at the 10 s marks to one value
   per row:
   - 0.75 · b̂ · m̂ = 322–915 kB, i.e. b̂·m̂ = 342–973 datagrams.
   - For any m̂ ≤ 8 ms that is b̂ ≥ 4.3 × the 100 Mbit/s link.
   - The six leg-0 ticks below 9 000 B are off the grid, in the last 0.2–4.4 s of their rows, single ticks, each
     with a congestion event: recovery windows in the transfer tail, not ProbeRtt.

**Fix (§5).** None is needed in the product for this mechanism.
- **The config route is closed.** `BbrConfig` has only `initial_window`. `initial_rtt` never reaches b̂, and
  can only lower m̂.
- **For the simulator:** the divergence is bounded by `quinn_bhat_is_one_packet_per_clock_step`. A header line
  declaring it is proposed (§5); not added here.
  - Its leg-death counts on quinn-BBR rows are not VM predictions.
  - A sim measurement that depends on the ProbeRtt window or on b̂ must run a controller whose b̂ does not
    depend on the clock grid. In tree that is `RWM_QUIC_CC=bbr_rs` (env only), witnessed in this simulator (§3.4).

**Effect on the death rate** (`deathrate.out`, leg-liveness §2.3's chain):

| w (ProbeRtt window) | source | deaths in round 2's 4 612 marks |
|---|---|---|
| 4–6 | sim today | 28–68 (40 observed) |
| 43–58 | b̂ at the link | 0.004–0.08 |
| 256–729 | the VM | below 10⁻¹⁷ |

The chain vanishes. Leg-liveness's engine facts F1–F3 (no re-dial, death propagates, idle close) still stand for
real outages longer than 30 s, but this simulator gives no rate for them.

## 1. The estimator, read from code

**Formula (quinn's, read; one line per symbol):**

```
sample_k  =  min( send_rate_k , ack_rate_k )                                   Q:bbr/bw_estimation.rs:64
ack_rate_k  =  bytes_k / (now_k − now_{k−1})          (0 when the gap is 0)     :36–39, :55–62, :82–86
send_rate_k =  B_tx / (t_tx − t_tx')   of the last two transmits (skip if equal) :21–26, :46–53
b̂  =  max_k sample_k   over samples that are not app-limited, raise-only       :65–66
```

| symbol | provenance |
|---|---|
| k | one `on_ack` call. quinn calls it **once per acknowledged packet** (`Q:connection/mod.rs:1478–1501` loops over the newly acked packets; `:1587–1598` calls `on_ack(now, info.time_sent, info.size, …)`), all with the ACK frame's single `now` |
| bytes_k | `info.size`: **one** packet's bytes, not the event's |
| now_k − now_{k−1} | the gap to the previous `on_ack` call. Inside one ACK event it is 0, so every packet after the first samples 0 (`bw_from_delta` returns `None` on a zero delta, `:82–86`; `unwrap_or(0)`, `:60`). The first packet's gap is the time since the previous ACK event |
| B_tx | `buf.len()` of the last transmit (`Q:connection/mod.rs:930`), possibly a GSO batch. Equal stamps give `u64::MAX`, so the send side drops out of the min |
| raise-only | `update_max` is called only when the sample exceeds the current max (`:65`). The 10-round window never expires a value (status §37: "Quinn's `max_bw` is a ratchet") |

So, with s_e the size of the first packet acknowledged in ACK event e, and Δ_e the time since the previous
event:

```
b̂ = max_e  s_e / Δ_e
```

On a clock grid of step Δ, every Δ_e is a whole multiple of Δ, so b̂ ≤ s_max/Δ.
- **Equality holds once one full-size packet heads an ACK event one grid step after the previous one.** That
  happens within a few rounds whenever the link delivers more than s per Δ.
- **In the simulator, Δ = 1 ms.** The timer wheel has 1 ms slots and the paused clock jumps to the next deadline
  (`sim.rs:27–31`). quinn's `now` is that clock (`sim.rs:547` → tokio's `Instant::now()`).

```
b̂_sim  =  s / 1 ms  =  1 267 B / 1 ms  =  1 267 000 B/s  ≈  10.1 Mbit/s        on any leg faster than that
```

**The `bbr_rs.rs` header is inexact here.** It says `ack_rate` is "this ack event's bytes / gap to the previous
ack event". It is one packet's bytes.

**What b̂ drives.** The ProbeRtt window is `get_target_cwnd(0.75)` (`Q:bbr/mod.rs:275–281`):

```
W_R = max( floor(0.75 · b̂ · m̂),  4 · MTU )        m̂ = quinn's lifetime rtt.min() (:410–412), 4·MTU = min_cwnd (:632–634)
```

It is entered every 10 s (`:212–218`) and held for 200 ms after the window drains, plus a round start
(`:237–257`).

**Why leg 0 still carries ~98 Mbit/s.**
- **quinn's pacer does not read the controller's pacing rate.** It paces the window over the smoothed RTT
  (`Q:connection/pacing.rs:48–120`). `pacing_rate` reaches only the qlog metrics (`Q:connection/paths.rs:198`).
- **Outside ProbeRtt, the window is mostly the ack-aggregation term:** min(2·b̂·m̂ + max_ack_height, cwnd + acked)
  (`:308–336`, `:315`).
- **That term grows without bound when b̂ under-reads.** The aggregation epoch resets only when the bytes acked
  fall to b̂ × elapsed (`:561–573`). At 10× the delivery rate that never happens, so the excess keeps growing
  (`:578–581`).
- §3.2 reads it: ProbeBw cwnd median 253–269 **MB** on leg 0, against 2·b̂·m̂ = 17.7 kB.
- **So b̂ binds only in ProbeRtt** (`:275–281`, no ack-height term), which is exactly where the leg dies.

## 2. The arithmetic, on stored rows (no build; `floorfit.py` → `floorfit-r1.out`)

The fit tests the law W_R = floor(0.75 · m · s):
- On a 1 ms grid, b̂ = s · 1000 B/s exactly (`bw_from_delta`: s · 10⁹ / 10⁶).
- The sim's m̂ is a whole number of ms.

Method:
- **A "mark dip"** is the first DIAG tick at t ≥ 6 s within 0.35 s after a 10 s mark whose qcwnd is below half the
  row's median.
- **Solving:** each dip is solved for integer m ∈ [3, 60] ms and s ∈ [1 200, 1 460] B. The kept solution is the
  one with s nearest 1 265.
- **Data:** the 288 round-1 rows (F, FW, M, MW: `reg-rows-*.tgz`); 283 have leg-0 dips. Round 2's slim extract has
  no qcwnd.

| leg | dips | solved exactly | m (kept) | s (kept), top |
|---|---|---|---|---|
| 0 (100 Mbit/s) | 845 | 724 (86 %) | 6 ms 243, 7 ms 320, 8 ms 134, 9 ms 23 | 1 267 B 422, 1 263 54, 1 262 42, 1 266 34, 1 261 30 |
| 1 (20 Mbit/s) | 886 | 710 (80 %) | 32–38 ms on 692 | 1 266 B 234, 1 265 143, 1 267 81 |

- **The wide solve is weak alone:** an integer solution in the wide range exists for many numbers (92 leg-0 dips
  have more than one s).
- **The narrow band is not.** Take s in the client's packet sizes with an ACK frame and m at the leg's RTT floor:
  - leg 0: s = 1 261–1 267 B, m = 6–9 ms, 587 of 845 dips (69 %);
  - leg 1: s = 1 265–1 267 B, m = 32–38 ms, 458 of 886 (52 %).
  - Uniform random integers over the same dip ranges solve 0.64 % and 0.26 % of the time.
- **What carries it:**
  - The kept solutions sit on the client's packet sizes: 1 261–1 267 B, the data packets plus an ACK frame
    (`s209-c2s-sizes.txt`).
  - The m values are leg 0's and leg 1's RTT floors.
  - §3.2 reads b̂ and m̂ directly.
- **Leg 1 reads ~10 Mbit/s on a 20 Mbit/s link.** Its ProbeRtt window is 30–32 kB (about 25 datagrams) only
  because m ≈ 33 ms. This answers "leg 1 shows no near-mark stalls": the same cap, 5× more RTT.
- **The unsolved 14–20 % are dips that are not ProbeRtt windows** (recovery at a mark, a tick inside the
  window's descent). They are not examined further.

## 3. Executes witnesses

### 3.1 cc_sim: the law on real quinn connections (`quinn_bhat_is_one_packet_per_clock_step`)

`cc_sim` drives a quinn-proto client/server pair (the engine's own configs) over a netem-rule link on a synthetic
clock whose poll grid `tick` is a parameter:
- Link: c2_jitter, 12.5 MB/s, 5 ± 3 ms per direction (c8's leg 0), always backlogged, stock `BbrConfig::default()`.
- Only `tick` changes between arms.
- The test reads quinn's `max_filter` from its Debug and records every client wire size.

Absolute pins:
- at Δ ≥ 1 ms, b̂ · Δ is exactly one client packet's size;
- b̂ ≤ s_max/Δ at every Δ;
- every ProbeRtt sample's window equals max(floor(0.75 · b̂ · min_rtt), 4 · MTU);
- each arm has ProbeRtt samples (the window law executed).

| tick Δ | b̂ (B/s) | × link | b̂ · Δ | s_max | ProbeRtt samples |
|---|---|---|---|---|---|
| 2 ms | 657 500 | 0.053 | 1 315 B | 1 341 | 61 |
| 1 ms | 1 316 000 | 0.105 | 1 316 B | 1 343 | 60 |
| 250 µs | 5 276 000 | 0.422 | 1 319 B | 1 344 | 22 |
| 50 µs | 26 360 000 | 2.109 | 1 318 B | 1 342 | 22 |

The law holds exactly at all four grids, including the two fine ones: there, too, b̂ is one packet over one poll
step. At 50 µs, quinn over-reads 2×.
- That is the VM's side of the same law: there Δ is the gap between two ACK-processing wakeups of a real host,
  which can be microseconds.
- cc_sim's packets are 1 315–1 344 B (its own datagram size of 1 279 B plus headers), not the c8 sim's 1 267 B.

### 3.2 The c8 simulator: quinn's state in three rows (`diag-qbbr.patch`, `qbbr.py` → `qbbr.out`)

- **The patch (diagnosis only, never merged).** It was the local branch `quinn-bhat-diag` (`515e6e18`, on main
  `96d327cf`), deleted after this commit; `diag-qbbr.patch` is the diff. Under `RWM_DIAG_QBBR`, the I/O owner prints `[QBBR]`, the stock `Bbr`'s whole Debug, at each
  DIAG tick for each connection.
- **The rows.** FW W 256 s209 and s221 (§6.6's traced death seeds, original env and ports) and F W 256 s205, run
  with `sim_full_store`. Rows and log are in `diag-rows.tgz` and `diag-rows.log`.
- **None died on this main.** The rows ran on main `96d327cf`, not on `b2193de6` where s209 and s221 died, and
  their trajectories differ. All three still enter the floor at the marks.
- **Both peers print.** The process runs both ends; the server's connection on each path stays in Startup with
  b̂ = 0 and is listed separately.

| row | leg 0: b̂ history (s / Δ) | leg 0: m̂ | leg 1: b̂ history | leg-0 floor ticks = floor(0.75 b̂ m̂) |
|---|---|---|---|---|
| FW W256 s209 | 1 249, 1 251, 1 257, 1 259, 1 260, **1 267** B / 1 ms | 10 → 7 ms | 1 249/2 ms, 1 250, 1 262, 1 265, **1 266** / 1 ms | 4 + 1 of 5 |
| FW W256 s221 | 1 251, 1 262, 1 266, **1 267** / 1 ms | 8 → 7 ms | 1 249, 1 250, 1 252, 1 265, **1 266** / 1 ms | 4 + 1 of 5 |
| F W256 s205 | 1 256, **1 267** / 1 ms | 8 → 7 ms | 1 249/3 ms, 1 250, 1 258, 1 265, **1 266** / 1 ms | 5 of 5 |

- **Every value is a client packet size over a whole number of ms.** b̂ climbs only when a larger packet happens
  to head an ACK event one ms after the previous one (the ratchet).
- **s209's leg-0 wire sizes** (`s209-c2s-sizes.txt`): 1 254 B data packets dominate. 1 267 B is a real size, 422
  packets. The largest (1 339 B) never headed an event, so b̂ never reached it.
- **"4 + 1 of 5":** 4 ticks match the latest `[QBBR]` line and 1 matches the next. Those two ticks read
  6 651 = floor(0.75 · 1 267 · 7) while the latest line still had m̂ = 8 ms; the next line has 7 ms. ProbeRtt
  refreshes m̂ (`:410–412`), and the `[QBBR]` read lags the DIAG tick by one owner snapshot.
- **Leg 0's ProbeBw window is the ack-height term:** cwnd median 253–269 MB, max_ack_height 253–269 MB, against
  2·b̂·m̂ = 17.7 kB and a true BDP of 87.5 kB (§1).

### 3.3 Isolation: the sampler alone (`quinn_bbr_with_the_per_flight_sampler_reads_the_link_on_a_1ms_grid`)

**Same cc_sim link, Δ = 1 ms.** `bbr_rs` with every difference from quinn reverted except the sampler (Rev
`minrtt, probertt, startup, drain, recfloor, al, aclock`: D2–D9 and D12 of `bbrrs-c2-goodput.md`). That is
quinn's BBR with only the per-flight delivery-rate sampler, whose interval is at least max(m̂, 1 ms).

Result:
- b̂ reads 6.74–13.83 MB/s = **0.54–1.11 × link** over [2, 12] s.
- ProbeRtt windows after 1 s are 49 295–90 666 B (39–72 datagrams). The 10 s entry is W = 90 666 B at
  b̂ = 13.4 MB/s and m̂ = 9 ms.
- The ProbeRtt at the first ack (W = 5 400 B, before any rate sample) is excluded: quinn enters one when none has
  started yet (`:212–218`).

- b̂'s median over [2, 12] s is 1.08 × link.
- Pins:
  - b̂ ∈ [0.3, 2] × link (at least 3 × stock quinn's grid cap of 0.105);
  - median within 25 % of the link;
  - every ProbeRtt window after 1 s is ≥ 20 datagrams.
- The gain-cycle RNG is OS-seeded (`bbr_rs.rs:845`). Four runs gave identical numbers.
- Run: both tests pass on `13505529`; the full `cc_sim` module passes (13 tests). Output in `cc-sim-tests.out`.

### 3.4 The route-around in the c8 simulator (`RWM_QUIC_CC=bbr_rs`; `qcc.py` → `qcc-bbrrs.out`)

The same three rows (FW W 256 s209 and s221, F W 256 s205), same env and ports plus `RWM_QUIC_CC=bbr_rs`, on the
same build. `bbr_rs`'s ack clock is tokio's `Instant::now()` (`BbrRsConfig::default`, `bbr_rs.rs:2039–2080`), the
simulator's paused clock. `[QCC]` gives b̂ (`qbw`) per path; the server's reply-sender lines are skipped. Rows are
in `bbrrs-rows.tgz`.

| row | leg 0 b̂ at t ≥ 6 s (× 12.5 MB/s) | leg 0 min qcwnd at t ≥ 6 s | leg 1 b̂ (× 2.5 MB/s) | leg deaths |
|---|---|---|---|---|
| FW W256 s209 | 1.10–1.27 (median 1.27) | 485 116 B (387 dgrams) | 0.52–0.98 | 0 |
| FW W256 s221 | 0.90–1.29 (median 1.23) | 456 416 B (364 dgrams) | 0.67–1.04 | 0 |
| F W256 s205 | 1.02–1.27 (median 1.23) | 465 208 B (371 dgrams) | 0.76 | 0 |

- **b̂ reads the link (+23–29 %) on the 1 ms clock.** That is 12× stock quinn's 1 267 000 B/s.
- **Leg 0's ProbeRtt is not sampled.** `bbr_rs`'s ProbeRtt lasts one round (D4), shorter than the 0.3 s DIAG tick,
  so no qcwnd tick falls inside it.
  - By its formula, 0.75 · 15.4 MB/s · 7–8 ms ≈ 81–92 kB, i.e. 65–74 datagrams.
  - Leg 1's ProbeRtt is sampled: 47–64 kB, 38–51 datagrams.
- **No leg died.** Neither did the stock-quinn rows of §3.2 on this main, so three rows show the window, not a
  change in the death rate.

So the 10× under-read is the sampler meeting the grid. Nothing else in quinn's BBR is needed to produce it.

## 4. The VM: no low b̂ (`vmfloor.py` → `vmfloor-69b.out`, `vmfloor-70a.out`)

**Rows.** Every c8 row whose client log says `quinn congestion controller: BBR (shipped default` is scanned:
- 69b: B and Z, 18 rows;
- 70a: P1024/1536/2048, 18 rows; the RP rows run `bbr_rs` and are excluded.

DIAG ticks are 0.30 s apart (median and p90). ProbeRtt lasts at least 200 ms plus a round, so a single dip is
caught with probability about 0.7–0.9 per mark.

**One value per row, every 10 s.** Leg 0's qcwnd dips below 0.6 × its row median at the marks (t = 10.3,
20.3, 30.1–30.3, 40.1–40.4, …).
- The modal dip value repeats 2–7 times per row. Repetition is what b̂ (a ratchet) times m̂ (a lifetime minimum)
  predicts.
- The dip is 0.75 · b̂ · m̂ = 322–915 kB, so **b̂·m̂ = 342–973 datagrams (median 506–528)**.
- **quinn over-reads on the VM**, as `bbrrs-c2-goodput.md` D1 found on c2 by another route. m̂ is not logged, so
  only a bound follows: c8's leg 0 is 12.5 MB/s with 2 + U[0, 6) ms per direction, so quinn's lifetime minimum is
  4–8 ms. That gives b̂ = b̂·m̂ / m̂ ≥ 342 · 1 254 B / 8 ms = 4.3 × link, and about 9–24 × if m̂ is near 4–5 ms.
- The ProbeRtt window on the VM is **w = 256–729 datagrams**.

**The ticks below 9 000 B: recovery, not ProbeRtt.** There are 2 in 69b (8 757 B and 8 802 B) and 4 in 70a (5 808 B
= 4 × 1 452, the VM's MTU). All six:
- are at t = 45–48 s, off the 10 s grid, in the last 0.2–4.4 s of their rows (the transfer tail);
- are single ticks between windows of 1–2.8 MB;
- each comes with a qce (congestion-event) step of 1–3.

That is `calculate_recovery_window`'s floor (`:338–368`) on a loss. It is not ProbeRtt.
- **This entry exists on the VM:** the window falls to about 4 datagrams through recovery.
- **What was not checked:** a loss run covering it would need the same chain. Seen only in the tail here, it is not
  bounded by this document.

## 5. Fix: the fewest moving parts

**Config: closed.**
- `BbrConfig` exposes only `initial_window` (`Q:bbr/mod.rs:514–536`).
- `TransportConfig::initial_rtt` never reaches b̂. It does start the `RttEstimator`'s minimum
  (`Q:connection/paths.rs:297–302`, `min = min(min, latest)` at `:332`). A value below the path RTT would
  therefore pin m̂ low and shrink W_R further. It cannot raise either.
- The ProbeRtt gain (0.75, `:276`) and `PROBE_RTT_BASED_ON_BDP` (`:649`) are constants.

**Our usage: nothing to change.** b̂ is pinned at the clock cap. No engine-side send pattern can raise a sample
above s/Δ, and lowering it is not the fault.

**The product: no change for this mechanism.**
- On the VM, b̂ is over-read and w = 256–729, so a covering loss run has probability below 10⁻⁵⁶ at the sim's q
  and below 10⁻⁸¹ at netem's (`deathrate.out`).
- The over-read has its own costs (D1: the window never binds). Its remedy is the `bbr_rs` track, out of scope.

**The simulator: declare and bound, then route around.**
1. **Bound.** `quinn_bhat_is_one_packet_per_clock_step` (§3.1) is the bounding test for the sim's model-vs-engine
   divergence: CLAUDE.md requires one per documented divergence. It fails if quinn's sampler or the grid law
   changes.
2. **Declare.** Add a line to the `sim_full_store.rs` header's "differences from the VM by construction" (today it
   says only "1 ms time steps"):

   > quinn's stock BBR reads b̂ = one packet per ms (≈ 10 Mbit/s) on every leg. Its ProbeRtt window is 4–6
   > datagrams on leg 0, where the VM's is 256–729. Any result that depends on quinn's ProbeRtt window or b̂
   > (leg death through the ProbeRtt chain, ProbeRtt stalls) is a simulator artifact on the stock controller.

3. **Route around, when such a result is the object.** Run the rows with `FS_ENV="… RWM_QUIC_CC=bbr_rs"`.
   - Env only, no code.
   - Its per-flight sampler is grid-independent. §3.3 shows that this one change restores b̂ on the 1 ms grid, and
     §3.4 shows the shipped controller doing so in this simulator (leg 0 at 1.23–1.27 × link).
   - It is a different controller from main's. Its other differences (D2–D9) are documented in
     `bbrrs-c2-goodput.md`.
   - No sim change can reproduce the VM's b̂: by §1 that value is set by the host's microsecond ACK-processing
     gaps. A sub-ms sim clock would give an over-read set by the sim's own event spacing instead.

**Not proposed:**
- **A sub-ms sim clock:** tokio's timer wheel is fixed at 1 ms, and per the above the result would still not be the
  VM's b̂.
- **A sim-only wrapper that rescales quinn's b̂:** the fields are private, and it would be a fabricated value.
- **Patching quinn:** the in-tree port already exists as `bbr_rs`.

**Expected effect on the death rate** (`deathrate.py`; leg-liveness §2.3's chain with its s209/s221 start rate
a = 0.16–0.28 per mark):

```
deaths per mark = a · (1 − q)^(w + 2·7 − 1)          q = 1/6.3 (sim GE), 7 PTO pairs to the client's death
```

| ProbeRtt window w | where | deaths in 4 612 marks (round 2) | S at netem's q = 0.5 |
|---|---|---|---|
| 4–6 | sim on main (b̂ = s / 1 ms) | 28–68 (40 observed) | 10⁻⁶ |
| 43–58 | b̂ at the link (0.75 · 12.25 MB/s · 6–8 ms) | 0.004–0.08 | 10⁻¹⁷ |
| 256–729 | VM 69b/70a | < 10⁻¹⁷ | < 10⁻⁸¹ |

- **The start rate a would grow with w,** since more datagrams are in flight at the floor. Even a 10× larger a
  leaves under one death per 4 612 marks at w ≥ 43.
- leg-liveness wrote w ≈ 37 for "the true BDP". At 1 254 B per datagram, 0.75 × 98 Mbit/s × 6 ms is 44, and the
  conclusion is the same.

## 6. Consequences for other documents (reported, not edited here)

- **`leg-liveness.md` (github/leg-redial):**
  - **§2.1's open defect is closed:** b̂ = s / 1 ms, the simulator's clock meeting quinn's per-packet sampler.
  - **§0 "the result rests on b̂ ≈ 10 Mbit/s":** that value is a simulator artifact. On the VM, w = 256–729 and
    the chain does not kill leg 0.
  - **The calibration and its round-1/round-2 bands (§2.3) describe the simulator only.** The engine facts F1–F3
    and the re-dial design keep their argument for real outages longer than 30 s. Their rate on c8 is not what
    the simulator shows.
  - **§2.1's "5 of 8 long stalls at the 7 602 B floor":** 7 602 B is m̂ = 8 ms, against 6–7 ms for the other
    floors. A longer RTT is also a longer PTO t₁. That is a lead, not checked.
- **`sim-c8-honest-inputs.md` §6.6:** the 40 halvings follow a chain that needs the 1 ms-clock ProbeRtt window.
  They should carry that qualifier.
- **`bbr_rs.rs` header:** "ack event's bytes" should read "one packet's bytes (the first acked in the event)".
- **A second simulator divergence, from the same cause:** leg 0's ProbeBw window.
  - In the simulator: 253–269 MB, the runaway ack-height term of §1.
  - On the VM: median 0.86–2.5 MB (`vmfloor-*.out`).
  - In the simulator, stock quinn therefore never limits leg 0 outside ProbeRtt. Any sim-c8 result that leans on
    leg 0's congestion window or queueing under quinn's BBR carries this caveat.

## 7. Files (`quinn-bhat/`)

| file | what |
|---|---|
| `floorfit.py` → `floorfit-r1.out` | §2 fit on round-1 sim rows (extract `../sim-c8-honest-inputs/reg-rows-*.tgz` first) |
| `vmfloor.py` → `vmfloor-69b.out`, `vmfloor-70a.out` | §4 VM scan (extract the `diag-ld.tgz` files and `run70a.tgz` first) |
| `diag-qbbr.patch` | the diagnosis-only `[QBBR]` patch against main `96d327cf` (local branch `quinn-bhat-diag`, `515e6e18`, deleted) |
| `diag-rows.tgz`, `diag-rows.log` | §3.2 rows (all.log, drv.out) and the run log |
| `qbbr.py` → `qbbr.out` | §3.2 parse |
| `s209-c2s-sizes.txt` | client-to-server wire sizes per leg in the s209 trace (port 22232 = leg 0) |
| `deathrate.py` → `deathrate.out` | §5 death rate against w |
| `cc-sim-tests.out` | §3.1 and §3.3 test output |
| `qcc.py` → `qcc-bbrrs.out`, `bbrrs-rows.tgz` | §3.4 route-around rows and parse |

The cc_sim tests are on this branch in `raptorpath/src/transport/cc_sim.rs` (test-only module): no release-binary
change.

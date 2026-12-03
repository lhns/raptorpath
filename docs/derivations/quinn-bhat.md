# quinn-bhat: why quinn's b̂ reads ~10 Mbit/s on the sim's 100 Mbit/s leg (diagnosis; 2026-12-03)

Suggested node: `cc-defect-quinn-bhat-low`, track cc. Host only:
- quinn-proto source;
- stored sim and VM rows;
- two host tests (`cc_sim`, test-only);
- three sim rows run with a diagnosis-only trace patch.

No engine behaviour change, no VM.

Inputs:
- `leg-liveness.md` §2.1 and `sim-c8-honest-inputs.md` §6.6;
- round-1 sim rows `sim-c8-honest-inputs/reg-rows-*.tgz`;
- VM rows of hoff69 69b (`docs/l1-raw/hoff69/69b/{k,a,l}/diag-ld.tgz`) and s70 70a (`docs/l1-raw/s70/run70a.tgz`).

quinn is quinn-proto 0.11.14 (Cargo.lock). `Q:bbr/…` means `src/congestion/bbr/…`; `Q:connection/…` means
`src/connection/…`. Scripts and outputs are in `quinn-bhat/` (§7).

## 0. Result

**Cause: quinn's bandwidth estimator measures the host's event clock, not the path. On the simulator's 1 ms
clock, that gives b̂ = one packet per millisecond = 1 267 000 B/s ≈ 10.1 Mbit/s, on every leg, whatever the
link rate.** The tiny ProbeRtt window that lets one loss run kill leg 0 follows from it.

**On the VM the same estimator over-reads, by at least 2.1× (4.3× if m̂ ≤ 8 ms, likely but not shown).** Leg 0's
ProbeRtt window there is 256–729 datagrams, not 4–6. The death chain of `leg-liveness.md` enters through that
ProbeRtt window, and that entry is a **simulator artifact**: 0 legs died in 474 stock-quinn c8 VM rows (1 521 marks
with ≥ 12 s left), where the sim's rate predicts about 13 (§4). A second entry to a 4-datagram window, the recovery floor on an already empty
flight, does occur on the VM, so far only in the transfer tail (§4). It is an open path, not rated here.

**The VM over-read is its own defect, for main (§5.1).** It is not harmless: leg 0's wire RTT equals qcwnd / C on
33 of 36 VM rows (69–203 ms against a 10 ms base), and the level is set per row by a host-timing extreme.

**Ledger:** K13 (the sim's b̂, DEGENERATE: re-scopes stock-quinn sim arms) and K14 (the VM over-read, open).

**Whose defect.**
- **quinn's:** the sampler is per packet and between adjacent events (§1). It is the same mechanism as
  `bbrrs-c2-goodput.md` D1, seen from the other side.
- **The simulator's:** the 1 ms clock (`sim.rs:27–31`) caps the sampler at s / 1 ms.
- **Not our usage:**
  - b̂ sits exactly on the clock cap (§3.2).
  - App-limited marking or the datagram path can only keep a sample *out* of the raise-only filter. They cannot
    put b̂ on s / 1 ms.
  - Ack frequency and placement change which packets are acked together, so they move s by a few bytes. They do
    not move the 1 ms.

**Evidence.** Items 2–5 are absolute pins; item 1 is a fit, given with its null rate; item 6 is an observed count.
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
   - All 15 leg-0 floor ticks equal floor(0.75 · b̂ · min_rtt) of the next `[QBBR]` line, the one in ProbeRtt
     (one rule, 15/15).
4. **Isolation (§3.3).** Same 1 ms grid; quinn's BBR with **only** the sampler replaced by the per-flight one:
   - b̂ reads 0.54–1.11 × link.
   - ProbeRtt windows after 1 s are 49 295–90 666 B (39–72 datagrams).
   - In the c8 simulator itself, `RWM_QUIC_CC=bbr_rs` reads leg 0 at 0.90–1.29 × link on all three rows.
     Leg 0's window never falls below 364 datagrams, and both legs stay live on every tick (§3.4).
5. **The VM (§4).** In all 36 quinn-BBR c8 rows (69b B and Z, 70a P), leg 0 dips at the 10 s marks to one value
   per row:
   - 0.75 · b̂ · m̂ = 322–915 kB, i.e. b̂·m̂ = 342–973 datagrams.
   - m̂-free check: the window just before the mark over the dip is 2.82 (median of 126 pairs; 2.09–3.79), against
     (2 · b̂m̂ + ack height) / (0.75 · b̂m̂) = 2.67 plus the ack-height share. The dip is quinn's ProbeRtt window.
   - m̂ is not logged. With m̂ ≤ 16 ms (the leg's largest unqueued RTT, 2 × (2 + 6) ms), b̂ ≥ 2.1 × the 100 Mbit/s link; with m̂ ≤ 8 ms
     (likely, not shown), b̂ ≥ 4.3 ×.
   - The six leg-0 ticks below 9 000 B are off the grid, in the last 0.2–4.4 s of their rows: a loss on an
     already empty flight (in_flight 0, the tick's sends ≤ 8 % of the link rate), whose initial recovery window
     is max(4·MTU, in_flight + bytes_acked): four at 4·MTU, two a few datagrams above. Not ProbeRtt.
6. **VM leg death (§4, `deaths2.py`).** 474 unique stock-quinn c8 VM client logs, 2 010 marks (1 521 with ≥ 12 s
   of row left): **0 `marking inactive`** (a WARN line; every row carries WARN output). At the sim's rate
   (40 in 4 612 marks) about 13 were expected.

**Fix (§5).** None is needed in the product for the death chain; the VM over-read is a separate defect (§5.1).
- **The config route is closed.** `BbrConfig` has only `initial_window`. `initial_rtt` never reaches b̂, and
  can only lower m̂.
- **For the simulator:** the divergence is bounded by `quinn_bhat_is_one_packet_per_clock_step` and declared in
  the `sim_full_store.rs` header.
  - Its leg-death counts on quinn-BBR rows are not VM predictions.
  - Policy for sim arms (§5.2): stock quinn stays main's sim arm under the fidelity anchor, with the artifact's
    voids named; `bbr_rs` runs beside it as a bracket; claim only what holds under both, or go to the VM.

**Effect on the death rate** (`deathrate.out`, leg-liveness §2.3's chain; model, except the observed counts):

| w (ProbeRtt window) | source | deaths |
|---|---|---|
| 4–6 | sim today | model 28–68 in round 2's 4 612 marks; 40 observed |
| 43–58 | b̂ at the link | model 0.004–0.08 in 4 612 marks |
| 256–729 | the VM | observed 0 in 1 521 marks (about 13 expected at the sim's rate); model below 10⁻¹⁷ |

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

`now` is taken once per endpoint-driver poll (quinn 0.11.9 `endpoint.rs:372`), so every `on_ack` of one poll
shares it, and a nonzero ack gap is a whole number of poll gaps. The send side is kept: a sample is the min of
both rates. With Δ the poll (clock) step and s_max the largest packet:

```
b̂ = max_k min(send_rate_k, ack_rate_k)  ≤  max_k ack_rate_k  ≤  s_max / Δ
```

This cap is the statement the evidence supports. Which packet of an ACK event supplies the sample is not
distinguished by any test here and is not claimed.
- **Equality is reached** once a large packet's ack lands one step after the previous ack, while the send side is
  not the smaller term. That happens within a few rounds whenever the link delivers more than s per Δ.
- **The filter is raise-only:** `update_max` runs only on a larger sample (`:65`), so once reached the cap is never
  given back; nothing expires it.
- **In the simulator, Δ = 1 ms.** The timer wheel has 1 ms slots and the paused clock jumps to the next deadline
  (`sim.rs:27–31`). quinn's `now` is that clock (`sim.rs:547` → tokio's `Instant::now()`).
- **On the VM, Δ is the gap between two driver polls of a real host:** microseconds when acks arrive back to back,
  so the cap is far above the link and b̂ is set by the shortest gap seen (§4, §5.1).

```
b̂_sim  =  s / 1 ms  =  1 267 B / 1 ms  =  1 267 000 B/s  ≈  10.1 Mbit/s        on any leg faster than that
```

**The `bbr_rs.rs` header was inexact here.** It said `ack_rate` is "this ack event's bytes / gap to the previous
ack event". It is one packet's bytes; corrected on this branch.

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
- §3.2 reads it: the raw cwnd field's ProbeBw median is 253–269 **MB** on leg 0, against 2·b̂·m̂ = 17.7 kB.
- **The raw field is not the effective window.** In recovery quinn uses the recovery window instead (`:338–368`);
  on leg 0 that is the case on 40–48 % of the `[QBBR]` reads, at a median of 0.23–0.28 MB (`qb3.py`). The DIAG
  qcwnd medians of the three rows are 1.1, 71 and 115 MB.
- **So in the simulator b̂ binds mainly in ProbeRtt** (`:275–281`, no ack-height term), which is where the leg
  dies; outside it the recovery window and the pacer bound leg 0.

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
| FW W256 s209 | 1 249, 1 251, 1 257, 1 259, 1 260, **1 267** B / 1 ms | 10 → 7 ms | 1 249/2 ms, 1 250, 1 262, 1 265, **1 266** / 1 ms | 5 of 5 |
| FW W256 s221 | 1 251, 1 262, 1 266, **1 267** / 1 ms | 8 → 7 ms | 1 249, 1 250, 1 252, 1 265, **1 266** / 1 ms | 5 of 5 |
| F W256 s205 | 1 256, **1 267** / 1 ms | 8 → 7 ms | 1 249/3 ms, 1 250, 1 258, 1 265, **1 266** / 1 ms | 5 of 5 |

- **Every value is a client packet size over a whole number of ms.** b̂ climbs only when a larger packet's ack
  lands one ms after the previous ack (the ratchet).
- **s209's leg-0 wire sizes** (`s209-c2s-sizes.txt`): 1 254 B data packets dominate. 1 267 B is a real size, 422
  packets. The largest (1 339 B) never gave a sample at the cap, so b̂ never reached it.
- **The floor check is one rule:** each leg-0 floor tick against the next path-0 `[QBBR]` line, which is in
  ProbeRtt every time; 15/15 equal. The `[QBBR]` read follows the DIAG tick, and ProbeRtt refreshes m̂
  (`:410–412`), so the next line holds the window's inputs (in s209 and s221 one tick reads 6 651 = floor(0.75 ·
  1 267 · 7) while the line before still had m̂ = 8 ms).
- **Leg 0's raw ProbeBw cwnd is the ack-height term:** median 253–269 MB, max_ack_height 253–269 MB, against
  2·b̂·m̂ = 17.7 kB and a true BDP of 87.5 kB (§1). The effective window is the recovery window on 40–48 % of reads
  (median 0.23–0.28 MB, `qb3.py` → `qb3.out`).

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
  - b̂ ∈ [0.5, 2] × link (about 5 × stock quinn's grid cap of 0.105; the observed minimum is 0.539 over four
    runs);
  - median within 25 % of the link;
  - every ProbeRtt window after 1 s is ≥ 20 datagrams.
- The gain-cycle RNG is `clock::std_rng()` (`bbr_rs.rs:846`), OS-seeded outside an active simulation. Four runs
  gave identical numbers; the run on the 0.5 bound read the same 0.539–1.106.
- Run: both tests pass (13 tests in the `cc_sim` module); output in `cc-sim-tests.out`.
- **Scope of this witness:** one grid (1 ms). "Grid-independent" is not shown for `bbr_rs`; only that its sampler
  reads the link on this grid.
- **Release binary:** both tests are `#[cfg(test)]` in `cc_sim.rs`, so the release binary is unchanged by
  construction. `binid.yml`'s path filter does not cover `cc_sim.rs`, so that check would not run on this file.

### 3.4 The route-around in the c8 simulator (`RWM_QUIC_CC=bbr_rs`; `qcc.py` → `qcc-bbrrs.out`)

The same three rows (FW W 256 s209 and s221, F W 256 s205), same env and ports plus `RWM_QUIC_CC=bbr_rs`, on the
same build. `bbr_rs`'s ack clock is tokio's `Instant::now()` (`BbrRsConfig::default`, `bbr_rs.rs:2039–2080`), the
simulator's paused clock. `[QCC]` gives b̂ (`qbw`) per path; the server's reply-sender lines are skipped. Rows are
in `bbrrs-rows.tgz`.

| row | leg 0 b̂ at t ≥ 6 s (× 12.5 MB/s) | leg 0 min qcwnd at t ≥ 6 s | leg 1 b̂ (× 2.5 MB/s) | ticks np_act=2; client_ok |
|---|---|---|---|---|
| FW W256 s209 | 1.10–1.27 (median 1.27) | 485 116 B (387 dgrams) | 0.52–0.98 | 172/172; yes |
| FW W256 s221 | 0.90–1.29 (median 1.23) | 456 416 B (364 dgrams) | 0.67–1.04 | 172/172; yes |
| F W256 s205 | 1.02–1.27 (median 1.23) | 465 208 B (371 dgrams) | 0.76 | 173/173; yes |

- **Leg liveness is read from the scheduler, not from logs.** These rows carry no tracing lines, so a
  `marking inactive` count would be vacuous. `np_act` counts paths that are live and have window room
  (`diag.rs:541–554`, `scheduler/mod.rs:226–231`); both legs are counted on every client tick at t ≥ 6 s, and every
  row completed.
- **b̂ reads near the link on the 1 ms clock, but over it: +23–29 % on leg 0.** That is 12× stock quinn's
  1 267 000 B/s. The over-read is unexplained, and larger than the 2–12 % of `cc-defect-bbrrs-bhat-overread`.
- **Leg 0's ProbeRtt is not sampled.** `bbr_rs`'s ProbeRtt lasts one round (D4), shorter than the 0.3 s DIAG tick,
  so no qcwnd tick falls inside it.
  - By its formula, 0.75 · 15.4 MB/s · 7–8 ms ≈ 81–92 kB, i.e. 65–74 datagrams.
  - Leg 1's ProbeRtt is sampled: 47–64 kB, 38–51 datagrams.
- **No leg died.** Neither did the stock-quinn rows of §3.2 on this main, so three rows show the window, not a
  change in the death rate.
- **`bbr_rs` is a different controller.** Its leg-0 window here has a median of 0.48–0.57 MB: 3.8–4.6× a 125 kB
  BDP, about 2× the BDP at its own 18–20 ms wire RTT (`qb3.out`). VM main's median is 0.87–2.55 MB, 7–20× (§5.1).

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
- **The dip is quinn's ProbeRtt window, without needing m̂** (`vm.py` → `vm.out`). The window on the tick before
  the mark over the dip is 2.82 (median of 126 pairs on all 36 rows; 2.09–3.79). ProbeBw's window over ProbeRtt's
  is (2·b̂m̂ + ack height) / (0.75·b̂m̂) = 2.67 plus the ack-height share, so the ratio is what the law predicts.
- **quinn over-reads on the VM**, as `bbrrs-c2-goodput.md` D1 found on c2 by another route. m̂ is not logged
  (`rtp_us` in DIAG is Copa's, not quinn's), so only bounds follow:
  - **unconditional:** quinn's m̂ is a lifetime minimum that includes the first, unqueued samples, and leg 0's
    unqueued RTT is at most 2 × (2 + 6) = 16 ms. So b̂ ≥ 342 · 1 254 B / 16 ms = **2.1 × link**;
  - **if m̂ ≤ 8 ms** (likely, since the per-direction delay is 2 + U[0, 6) ms, but not shown): b̂ ≥ 4.3 × link,
    and about 9–24 × if m̂ is near 4–5 ms.
- The ProbeRtt window on the VM is **w = 256–729 datagrams**.
- **The over-read sets leg 0's queue.** See §5.1: wire RTT = qcwnd / C on 33 of 36 rows.

**The ticks below 9 000 B: a loss on an already empty flight, not ProbeRtt.** There are 2 in 69b (8 757 B and
8 802 B) and 4 in 70a (5 808 B = 4 × 1 452, the VM's MTU). All six:
- are at t = 45–48 s, off the 10 s grid, in the last 0.2–4.4 s of their rows (the transfer tail);
- are single ticks between windows of 1–2.8 MB;
- have in_flight = 0 on the tick and on the ticks around it, and the tick's sends are at most 8 % of the link rate
  (the `dgq0 tx` step into the tick, against 12.5 MB/s over 1 452 B datagrams; `vm.out`): the flight was already
  empty when the loss was declared.

That is `calculate_recovery_window` (`:338–368`): on entering recovery the window starts at
max(4·MTU, in_flight + bytes_acked), so on an empty flight it is at or near the floor: the four 70a ticks are
exactly 4·MTU = 5 808 B, the two 69b ticks (8 757 and 8 802 B) a few datagrams above. A qce step comes with 90–100 % of all leg-0
ticks (median 98 %), so the step at these ticks is not evidence by itself and is not used.
- **Leg 1 shows the same:** seven ticks below 9 000 B, six of them with zero sends in the tick (`vm1.py` →
  `vm1.out`), also in the tail.
- **The open path, not rated here:** an app-limited small flight (the sender has little to send) meets netem's
  loss chain, and the window sits at 4 datagrams. That is the entry the leg-liveness chain would need on the VM.
  Its rate is not measured; it has been seen only in the transfer tail.

**VM leg deaths: none observed** (`deaths2.py` → `deaths2.out`, `deaths3.py` → `deaths3.out`; the reviewer's
scripts, over every `docs/l1-raw` archive).
- 474 unique stock-quinn c8 client logs (9 duplicates skipped by hash), 2 010 marks, 1 521 of them with ≥ 12 s of
  row left: **0 `marking inactive`**. That line is a `tracing::warn!` (`scheduler/mod.rs:424`), and all 474 logs
  carry WARN lines, so the count is not vacuous.
- At the simulator's rate (40 deaths in 4 612 marks), about 13 were expected in 1 521 marks.
- Ticks with `np_act < np` in mid-row (68 rows) are a saturated path (no window room), not a dead one; the first
  6 s hold most of them (3 563 of 4 301).

## 5. Fix: the fewest moving parts

**Config: closed.**
- `BbrConfig` exposes only `initial_window` (`Q:bbr/mod.rs:514–536`).
- `TransportConfig::initial_rtt` never reaches b̂. It does start the `RttEstimator`'s minimum
  (`Q:connection/paths.rs:297–302`, `min = min(min, latest)` at `:332`). A value below the path RTT would
  therefore pin m̂ low and shrink W_R further. It cannot raise either.
- The ProbeRtt gain (0.75, `:276`) and `PROBE_RTT_BASED_ON_BDP` (`:649`) are constants.

**Our usage: nothing to change.** b̂ is pinned at the clock cap. No engine-side send pattern can raise a sample
above s/Δ, and lowering it is not the fault.

**The product: no change for the death chain.**
- On the VM, b̂ is over-read and w = 256–729, so a covering loss run has probability below 10⁻⁵⁶ at the sim's q
  and below 10⁻⁸¹ at netem's (`deathrate.out`; model). Observed: 0 deaths where the sim's rate gives about 13 (§4).
- That is all "no product fix" covers. The over-read is a defect of its own (§5.1).

### 5.1 The VM over-read: a separate defect, for main (open, unmeasured effect)

An earlier version of this document said the over-read's window "never binds". On the VM that is wrong.
- **Leg 0's wire RTT is its window over the link rate** (`vm2.py` → `vm2.out`): per row, the median wire RTT
  (`wrtt`) equals the median qcwnd / 12.5 MB/s within 2 ms on 33 of 36 VM c8 rows (within 3.1 ms on 34; worst
  9.6 ms), Spearman 1.00. The medians are 69–203 ms, against a 10 ms base RTT. So quinn's window is what queues
  leg 0, and the window is 7–20× the BDP (`vm.out`).
- **The level is set per row by a host-timing extreme.** b̂ is a raise-only maximum of s / Δ (§1), so each row's
  b̂·m̂ (342–973 datagrams) is fixed by the shortest driver-poll gap that row happened to see. Two runs of the
  same cell and seed sit at different levels.
- **Leg 1 over-reads too:** its dips are 0.37–1.7 MB against a 100 kB BDP, and its wire RTT p50 is 296 ms
  (p10 112, p90 965; `vm1.out`).
- **What inherits it:** main's leg queues, and any clause on main's wire RTT or in-order delay, carry this
  per-row variance. Its effect on goodput, delay or the store has not been measured.
- **Remedy track:** `bbr_rs` (K10) samples per flight; its own leg-0 over-read is open
  (`cc-defect-bbrrs-bhat-overread`). Not proposed here.

### 5.2 The simulator: bound, declare, and a policy for sim arms

1. **Bound.** `quinn_bhat_is_one_packet_per_clock_step` (§3.1) is the bounding test for the sim's model-vs-engine
   divergence: CLAUDE.md requires one per documented divergence. It fails if quinn's sampler or the grid law
   changes.
2. **Declare.** The `sim_full_store.rs` header's "differences from the VM by construction" now carries:

   > quinn's stock BBR reads b̂ = one packet per ms (≈ 10 Mbit/s) on every leg (quinn-bhat.md). Its ProbeRtt window
   > is 4–6 datagrams on leg 0, where the VM's is 256–729. Any result that depends on quinn's ProbeRtt window or b̂
   > (leg death through the ProbeRtt chain, near-mark stalls) is a simulator artifact on the stock controller.

3. **No sim clock makes stock quinn honest.** A sub-ms clock would not give the VM's b̂: by §1 the VM's value is
   set by the host's shortest poll gap. Matching the VM's 342–973 datagrams would need Δ ≈ 7–21 µs, a fitted
   knob, not a measured input. tokio's timer wheel is also fixed at 1 ms.
4. **`bbr_rs` is not a drop-in replacement.** It is a different controller (window about 2× BDP at its wire RTT,
   against 7–20× for VM main), it over-reads leg 0 by +23–29 % in the simulator (unexplained, above
   `cc-defect-bbrrs-bhat-overread`'s 2–12 %), and its sampler was tested on one grid only (§3.3).
5. **Policy:**
   - stock quinn stays main's sim arm, under the fidelity anchor (`sim-c8-honest-inputs.md` §1), with the
     artifact's voids named (leg death through ProbeRtt, near-mark stalls);
   - `bbr_rs` (`FS_ENV="… RWM_QUIC_CC=bbr_rs"`, env only) runs beside it as a bracket;
   - claim only what holds under both controllers, or go to the VM;
   - a main-vs-`bbr_rs` comparison needs per-arm controls: the controllers differ in goodput at the same seed
     (§6, gate screen).

**Not proposed:**
- **A sub-ms sim clock** (item 3).
- **A sim-only wrapper that rescales quinn's b̂:** the fields are private, and it would be a fabricated value.
- **Patching quinn:** the in-tree port already exists as `bbr_rs`.

### 5.3 Expected effect on the death rate (model; `deathrate.py`; leg-liveness §2.3's chain with its s209/s221 start rate
a = 0.16–0.28 per mark)

```
deaths per mark = a · (1 − q)^(w + 2·7 − 1)          q = 1/6.3 (sim GE), 7 PTO pairs to the client's death
```

| ProbeRtt window w | where | deaths in 4 612 marks (round 2) | S at netem's q = 0.5 |
|---|---|---|---|
| 4–6 | sim on main (b̂ = s / 1 ms) | 28–68 (40 observed) | 10⁻⁶ |
| 43–58 | b̂ at the link (0.75 · 12.25 MB/s · 6–8 ms) | 0.004–0.08 | 10⁻¹⁷ |
| 256–729 | VM 69b/70a | < 10⁻¹⁷ | < 10⁻⁸¹ |

Observed on the VM: 0 deaths in 1 521 marks with ≥ 12 s of row left, about 13 expected at the sim's rate (§4).

- **The start rate a would grow with w,** since more datagrams are in flight at the floor. Even a 10× larger a
  leaves under one death per 4 612 marks at w ≥ 43.
- leg-liveness wrote w ≈ 37 for "the true BDP". At 1 254 B per datagram, 0.75 × 98 Mbit/s × 6 ms is 44, and the
  conclusion is the same.

## 6. Consequences for other documents

| document / result | verdict |
|---|---|
| `sim-c8-honest-inputs.md` §1.1 fidelity, round 2's W₉₅(M) 324.8 | survive within the band; why the sim agrees with the VM is unknown (the VM's leg 0 is queued by an over-read window, the sim's is not) |
| rounds 1–2 UNSCOREABLE verdicts (§3.2, §6.3) | stand as scored; both voided cells (round 1 F W 320, round 2 FW W 256) are this artifact, and "an event in the engine" falls |
| §6.6 store halvings and near-mark stall rates | fall as VM predictions: the halvings follow the ProbeRtt death chain, and 120 of 148 round-2 silences ≥ 1 s are near a mark (review count, 2026-12-03) |
| `place-load-law.md` §8 and `loop5` | survive, with the qualifier that the periodic leg-0 near-stall at the 10 s marks is sim-only |
| `leg-liveness.md` | already qualified; "under review" dropped |
| store-coupling | unaffected |
| `full-store-holes.md` | sim parts survive; S128 seed 11's lost leg is this artifact |
| gate screen (`place-target-machine.md` §5.1) | same-seed FW/F W 256 stock-quinn late goodput is 2.8–4.1 % below `bbr_rs`'s (`qb3.out`): a sim comparison across controllers needs per-arm controls |

Short dated qualifier lines were added on this branch to `sim-c8-honest-inputs.md` (§3.2, §6.3, §6.5's stall
readouts, §6.6), `place-load-law.md` §8, `place-target-machine.md` §5.1, `full-store-holes.md` (S128) and
`leg-liveness.md`.

Other notes:
- **`leg-liveness.md` §2.1's "5 of 8 long stalls at the 7 602 B floor":** 7 602 B is m̂ = 8 ms, against 6–7 ms for
  the other floors. A longer RTT is also a longer PTO t₁. That is a lead, not checked.
- **`bbr_rs.rs` header:** "ack event's bytes" now reads "one packet's bytes" (this branch, comment only).
- **The sim's leg-0 ProbeBw window is a second divergence from the same cause.** The raw cwnd field reads
  253–269 MB, but the effective window is the recovery window (median 0.23–0.28 MB) on 40–48 % of reads; DIAG
  qcwnd medians are 1.1, 71 and 115 MB in the three rows (`qb3.out`). On the VM the median is 0.87–2.55 MB and it
  queues the leg (§5.1). Any sim-c8 result that leans on leg 0's window or queue under quinn's BBR carries this
  caveat.

## 7. Files (`quinn-bhat/`)

| file | what |
|---|---|
| `floorfit.py` → `floorfit-r1.out` | §2 fit on round-1 sim rows (extract `../sim-c8-honest-inputs/reg-rows-*.tgz` first) |
| `vmfloor.py` → `vmfloor-69b.out`, `vmfloor-70a.out` | §4 VM scan (extract the `diag-ld.tgz` files and `run70a.tgz` first) |
| `diag-qbbr.patch` | the diagnosis-only `[QBBR]` patch against main `96d327cf` (local branch `quinn-bhat-diag`, `515e6e18`, deleted) |
| `diag-rows.tgz`, `diag-rows.log` | §3.2 rows (all.log, drv.out) and the run log |
| `qbbr.py` → `qbbr.out` | §3.2 parse |
| `s209-c2s-sizes.txt` | client-to-server wire sizes per leg in the s209 trace (port 22232 = leg 0) |
| `deathrate.py` → `deathrate.out` | §5.3 death rate against w (model) |
| `cc-sim-tests.out` | §3.1 and §3.3 test output |
| `qcc.py` → `qcc-bbrrs.out`, `bbrrs-rows.tgz` | §3.4 route-around rows and parse |
| `vm.py`, `vm1.py`, `vm2.py` → `.out` | the review's VM scans (§4, §5.1): pre-mark/dip ratio, low ticks with their sends, leg 1, wire RTT against qcwnd / C. Args: the extracted 69b `{k,a,l}/diag-ld` and 70a `rep70a/diag-ld` dirs |
| `deaths2.py`, `deaths3.py` → `.out` | the review's VM leg-death count over every `docs/l1-raw` archive (§4). Arg: `docs/l1-raw` |
| `qb3.py` → `qb3.out` | the review's read of the §3.2 and §3.4 rows: recovery share, raw and recovery windows, DIAG qcwnd, wire RTT, late goodput. Args: the extracted `diag-rows.tgz` and `bbrrs-rows.tgz` dirs |

The cc_sim tests are on this branch in `raptorpath/src/transport/cc_sim.rs` (test-only module): no release-binary
change.

## 8. Changelog

- **2026-12-03, review (Fable) changes.** §1 restates the estimator as the cap b̂ ≤ s_max/Δ, with `now` per
  driver poll and the send-rate term kept; §3.2's floor check is one rule (next `[QBBR]` line, 15/15); §3.3's lower
  bound is back to 0.5 × link; §3.4 reads leg liveness from `np_act` and `client_ok`; §4 adds the m̂-free check, the
  unconditional 2.1× bound, the empty-flight reading of the low ticks, the open app-limited path and the observed
  VM death count; §5.1 (VM over-read as its own defect) and §5.2 (sim policy) are new; §6 is a verdict table, and
  the qualifier lines it lists were added to the merged documents.
- **Commit `13505529`'s message is wrong.** It says it touches cc_sim only; it also updated scripts and outputs
  under `quinn-bhat/`. History is not rewritten.


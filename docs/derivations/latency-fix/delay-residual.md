# The second delay source under a saturating download (MF1): where it sits and why

Diagnosis only. Nothing is merged and no engine behaviour changed.

**Binary.** Branch `github/intake-diag2` (`2cf039f5`) = the gauge branch `intake-gauge` (`9308b95e`) plus gauge-only additions:
- `[TUNW]`: per 100 ms of the receiver's TUN writer, the packets written, the writer channel's depth and the largest gap between writes.
- `tools/soak/qsamp.py`: netem backlog per egress and wire/tunnel packet counters in each rp- namespace at 10 Hz.
- Held-rate ladder rows `H<n>` in `intake_rows.sh`.

**Run.** VM1 (clean host), release build on the VM, sha256 `80059839…62dbc`. Rows are 120 s, run with RWM_DIAG=1 and hint auto, on the soak topology: p0 20 Mbit/s 20 ms 0.5 %, p1 10 Mbit/s 40 ms 1 %, netem limit 1000.

**Rows and data.**
- Session `dg2`: 4 passes of U2, H20, H21, H22, H23, H24, D4 and R1, rotated in order.
- I also re-read the full `client.log`/`server.log` of the rows of record (`ig` pass1/pass2). They were still on the VM, and only their `[INTAKE]` lines had been copied before.
- Scrubbed copies: `scratchpad/dr/ig/`, `scratchpad/dr/dg2/`. Scripts: `scratchpad/dr/scripts/` (`ana.py`, `table.py`, `budget.py`, `lat_cls.py`, `hole_ax.py`, `diag_q.py`, `qcc.py`).

## 1. Measurements

### 1.1 The residual closes on two receiver-side terms (rows of record, `[LAT]` at both receivers)

`[LAT]` (net/lat.rs) splits every delivered symbol's wait into two terms:
- **A_x**: the time from the sender's placement stamp to arrival, above the path's floor. This is quinn's queue, pacer, kernel and the wire queue.
- **R**: the reorder wait from arrival to in-order delivery.

The table gives means per delivered symbol over t = 30–140 s. "fwd" is the data direction and "rev" the ACK and ping-reply direction.

| row | ping p50 | intake soj p50 | ping − soj | fwd A_x | fwd R | rev A_x + R | base + fwd + rev |
|---|---|---|---|---|---|---|---|
| U2 p1 / p2 | 64 / 64 | 0 / 0 | 64 / 64 | 2 / 3 | 13 / 13 | 9 / 10 | 66 / 67 |
| D4 p1 / p2 | 783 / 631 | 328 / 180 | 455 / 451 | 153 / 150 | 187 / 166 | 68 / 59 | 449 / 416 |
| R1 p1 / p2 | 436 / 653 | 45 / 229 | 391 / 424 | 153 / 139 | 122 / 173 | 50 / 64 | 367 / 418 |
| AS p1 / p2 | 818 / 678 | 524 / 393 | 293 / 285 | 115 / 99 | 155 / 121 | 42 / 38 | 354 / 300 |

(ms; base ≈ 42 ms idle; means against medians, so expect ±30 ms.)

The residual is accounted for, within the means-against-medians slack:
- About half is A_x, a queue below the intake.
- About half is R, the receiver's in-order hold.
- 40–70 ms is in the reverse direction.

### 1.2 A_x is the wire queue at the netem bottleneck, admitted by the `bbr_rs` window

Sender `[DIAG]`/`[QCC]`, medians over t = 30–140 s, rows of record:

| row | path | app-echo rtt | quinn wrtt | RTprop | wrtt − RTprop | quinn cwnd / BDP |
|---|---|---|---|---|---|---|
| U2 | p0 / p1 | 44 / 82 | 43 / 81 | 41 / 81 | 2 / 0 | 4.6 / 4.7 (app-limited) |
| D4 p1 | p0 / p1 | 179 / 281 | 166 / 268 | 41 / 82 | **125 / 186** | 3.8 / 3.0 |
| R1 p1 | p0 / p1 | 188 / 252 | 175 / 239 | 41 / 82 | **134 / 157** | 5.0 / 2.7 |

- Sender dwell (rtt − wrtt) is about 13 ms.
- The queue is past quinn's send, on the wire.

The dg2 session measures that wire queue directly. Below is the netem backlog at the sender's egress, 10 Hz, pass 1, in packets (BDP ≈ 85 packets on each path):

| row | p0 backlog p10/p50/p90/max | p1 backlog p10/p50/p90/max |
|---|---|---|
| H22 | 1 / 82 / 134 / 274 | 0 / 50 / 115 / 278 |
| H23 | 1 / 216 / 395 / 619 | 0 / 193 / 418 / 619 |
| H24 | 1 / 245 / 407 / 610 | 0 / 244 / 480 / 730 |
| D4 | 0 / 100 / 163 / 260 | 0 / 94 / 154 / 239 |

The backlog includes the packets in netem's delay line (about 42 on each path at line rate).

Over all 4 passes, the netem queue in ms above propagation (p50) against quinn's wrtt − RTprop:

| row | netq p0 | wrtt − RTprop p0 | netq p1 | wrtt − RTprop p1 |
|---|---|---|---|---|
| H22 | 22–27 | 16–19 | 12–18 | 4–9 |
| H23 | 87–107 | 73–94 | 171–213 | 110–153 |
| H24 | 61–125 | 81–118 | 177–251 | 150–186 |
| D4 | 34–44 | 89–110 | 61–87 | 128–172 |
| R1 | 39–43 | 102–107 | 68–79 | 154–160 |

- On the held rungs the forward netem queue is the whole of wrtt − RTprop.
- On D4/R1 the forward netem queue is 35–50 % of it. Part of the rest is the reverse direction: the ACK-side netem backlog has p50 35–53 and p90 70–190 packets, i.e. bursts of ACKs and SACKs released by the receiver's holds.
- Quinn's datagram queue `[HOFF]` B, per-line mean, p50/p90:
  - H23: 6/23 (p0) and 4/17 (p1);
  - D4/R1: 38–43/97–115 (p0) and 18–19/43–47 (p1), with `dgq` p50 10–21 on top.
- **Forward A_x per path, against what is located** (pass 1; netem by its mean, quinn's queue by B over the path's rate):

| row | path | fwd A_x mean | netem queue mean | quinn queue | unlocated |
|---|---|---|---|---|---|
| H23 | p0 / p1 | 106 / 168 | 85 / 161 | ~3 / ~4 | ~18 / ~3 |
| D4 | p0 / p1 | 98 / 147 | 27 / 49 | ~18 / ~19 | **~53 / ~79** |

  - On the held rungs, A_x is the wire.
  - **On D4/R1, 50–80 ms of the forward A_x per path is not located** by netem or quinn's queue.
  - The receiver's socket is not it: `[CTLD]` fr = rd, no rxdrop, rcvbuf granted 8 MB.
  - Remaining candidates:
    - bbr_rs pacer hold inside quinn, if B does not count it;
    - the sender's owner queue beyond `dgq`;
    - the receiver engine's stamp lag while it delivers released bursts of up to 1 900 packets.
  - Telling them apart needs a send-side wire stamp. That is an open item (§6), not covered by this proof.

**Against the first diagnosis.** On the contended host, `standing-queue.md` read "netem backlog 0-60" and ruled the wire out.
- For D4 this roughly agrees: about 100 packets at p50, of which about 42 are the delay line.
- On the held rungs just past capacity (H23/H24) the wire holds 200–480 packets at p50–p90, which the host diagnosis never ran.
- So the wire is ruled out only for the unlimited row, not for the regime where the residual first appears.

### 1.3 The held-rate ladder: the residual appears at the tunnel's capacity with the intake empty

dg2 pass 1 (all passes below), ms unless noted. Columns:
- netq: the netem queue in ms above propagation.
- holes/s and hole: `[SUCC]` holes resolved per second and their mean duration.
- wr cv: the coefficient of variation of TUN writes per 100 ms at the receiver.
- arr cv: the same for wire arrivals at the receiver.
- burst: the share of writes that fall in 100 ms windows of at least twice the mean count.

| row | goodput Mb/s | ping p50 / p95 | intake soj p50 | netq p0 / p1 | quinn cwnd/BDP p0 / p1 | fwd A_x | fwd R | holes/s | hole ms | arr cv | wr cv | burst | wr dmax |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U2 (18) | 17.9 | 64 / 99 | 0 | 0 / 0 | 4.7 / 4.7 | 2 | 13 | 142 | 19 | 0.09 | 0.17 | 0.00 | 177 |
| H20 | 19.8 | 77 / 118 | 0 | 8 / 0 | 4.7 / 4.7 | 6 | 14 | 321 | 15 | 0.09 | 0.29 | 0.00 | 203 |
| H21 | 20.8 | 81 / 131 | 0 | 12 / 0 | 4.7 / 4.7 | 8 | 13 | 431 | 13 | 0.11 | 0.30 | 0.00 | 288 |
| H22 | 21.8 | 99 / 195 | 0 | 24 / 15 | 5.2 / 4.7 | 21 | 19 | 772 | 23 | 0.16 | 0.48 | 0.10 | 557 |
| **H23** | 21.9 | **360 / 766** | **0** (p95 0.1) | **107 / 202** | 7.1 / 8.3 | 124 | 109 | 999 | 126 | 0.30 | 1.36 | 0.52 | 1660 |
| **H24** | 22.1 | **393 / 914** | **0** (p95 0.1) | **122 / 251** | 6.5 / 9.5 | 147 | 124 | 981 | 139 | 0.31 | 1.39 | 0.51 | 1928 |
| D4 | 24.0 | 416 / 919 | 66 | 34 / 61 | 3.8 / 3.2 | 114 | 123 | 964 | 77 | 0.21 | 1.09 | 0.62 | 1000 |
| R1 | 23.9 | 563 / 997 | 131 | 40 / 76 | 3.9 / 3.4 | 136 | 142 | 917 | 94 | 0.23 | 1.01 | 0.59 | 1119 |

All 4 passes: median and [range] per row (`scratchpad/dr/dg2/ladder-all.tsv`, one line per row and pass).

| row | goodput | ping p50 | ping p95 | intake soj p50 | netq p0 / p1 | fwd A_x | fwd R | holes/s | hole ms | wr cv | burst |
|---|---|---|---|---|---|---|---|---|---|---|---|
| U2 | 17.9 | 64 [64-66] | 96 | 0 | 0 / 0 | 2 | 13 | 137 | 20 | 0.17 | 0.00 |
| H20 | 19.9 | 77 [77-78] | 119 | 0 | 8 / 0 | 6 | 14 | 327 | 15 | 0.29 | 0.00 |
| H21 | 20.8 | 81 [80-81] | 129 | 0 | 12 / 0 | 9 | 12 | 434 | 13 | 0.31 | 0.00 |
| H22 | 21.8 | 108 [99-119] | 212 | 0 | 25 / 17 | 24 | 23 | 813 | 27 | 0.52 | 0.12 |
| **H23** | 22.3 | **343 [276-360]** | 699 | **0 [0-0]** | 102 / 206 | 118 | 107 | 1019 | 125 | 1.33 | 0.52 |
| **H24** | 22.5 | **365 [288-422]** | 839 | **0 [0-0]** | 97 / 210 | 142 | 119 | 954 | 133 | 1.20 | 0.44 |
| D4 | 23.3 | 488 [416-719] | 978 | 86 [53-262] | 37 / 72 | 131 | 137 | 957 | 93 | 1.08 | 0.60 |
| R1 | 24.0 | 581 [390-791] | 1021 | 156 [29-328] | 41 / 77 | 136 | 144 | 925 | 94 | 1.07 | 0.59 |

On every pass the ping on H23 and H24 is 276–422 ms with the intake at 0, while H22 stays at 99–119 ms.

What the ladder shows:
- **The onset is a step at the tunnel's goodput capacity, about 22 Mbit/s.** Up to H22, ping is 64–99 ms. At H23 (offered 23, delivered 21.9) ping p50 jumps to 360 ms.
- **The intake stays empty there.** soj p50 is 0 and p95 is 0.1 ms on H23 and H24, and the hand-off gate never pauses (paused 0 %). The whole overload sits on the wire.
- **The R1 download (MF1's case) shares the same shape but is only partly located.** Of its forward A_x of 136 ms, the wire and quinn's queue explain about half (§1.2). R (144 ms) and the stall-and-burst are the same as on H23. The unlocated forward share on D4/R1 is open.
- **What bounds the queue on H23/H24 is the load generator.**
  - The inner TCP is paced at 23/24 Mbit/s, above the 22.3 delivered, and sees no loss (iperf retransmits 1 and 3 in 120 s).
  - Its in-flight is capped by its own send buffer: ss shows sndbuf_limited 0.8–2 %, unacked 1 160–1 480, srtt 353–432 ms.
  - So the 350 ms magnitude is set by that buffer. The **seat** is the wire.
  - The tunnel never gives this flow a loss or a pause: the wire absorbs it and the intake stays empty. A flow with a larger buffer would sit deeper on the wire, up to netem's 1 000-packet limit.

### 1.4 Stall-and-burst is made at the receiver's in-order hold, from smooth arrivals

At saturation, wire arrivals at the receiver are smooth:
- arr cv is 0.2–0.3;
- no 100 ms window has 1 packet or fewer.

The receiver's TUN writes are bursty:
- wr cv is 1.0–1.4;
- 51–62 % of writes fall in windows of at least twice the mean;
- writer-channel depth reaches 1 000–1 930 packets, which is one released hold;
- the 95th-percentile gap between writes is 250–270 ms.

At H21 and below there are no bursts.

Mechanism, from the `[LAT]` classes and `[SUCC]`:
- Holes go from 140/s at U2 to about 1 000/s at saturation, and 98 % of them are resolved by the original packet arriving, not by repair. They are reordering, not loss.
- `[ETA]` placement error, p50/p90, pass 1:
  - U2: 1.7 / 3.6 ms on p0;
  - H23: 53 / 123 ms on p0 and 147 / 295 ms on p1;
  - late share: 0.83–0.86.
- Placement prices each leg with a stale wire RTT while two independent wire queues of 100–250 ms swing. Consecutive sequence numbers land on legs whose real delays differ by tens to hundreds of ms.
- Mean hole duration follows the wire queue across the ladder: 19, 15, 13, 23, 126, 139 ms against p0 netq 0, 8, 12, 24, 107, 122 ms.
- Per second inside the rows of record, hole duration against A_x has slope 0.5–2.2 with r = 0.46–0.89 on 7 of 8 rows (AS pass 2: r = 0.21). The R term is therefore a consequence of the wire queue, not an independent hold.

The bursts it releases (up to 1 900 packets) reach the inner TCP's ACK clock: this is MF1's "300 ms of nothing, then 314 ACKs". They then reach the sender's intake as the reader's stall-and-burst.

## 2. The mechanism, and the evidence that it executes

1. **The `bbr_rs` window is several BDPs, so the tunnel forwards an overload straight to the narrowest link.**
   - Quinn's cwnd is 4.7 BDP even at U2 and 6.5–9.5 BDP on H23/H24.
   - `[QCC]` shows `qm=S` (Startup) on 97–99 % of ticks on every held row.
   - In Startup the window grows by the acked bytes while below its target (`bbr_rs.rs:929-939`). It follows the inflight up: the peak netem backlog of 619–730 packets is about the 7–9.5 BDP window. The window bounds only the peaks, and sets no queue target.
   - Why Startup never exits on the held rows is **not shown**:
     - the exit test skips app-limited rounds (`:1170-1173`);
     - the sampler's own witness `qal` marks about 16 % of p0 sends app-limited on H23 against about 5 % on D4;
     - that alone does not prove no 3-round plateau ever completes.
   - On D4/R1 it reaches ProbeBw on 82–85 % of ticks. W = 2·b̂·m̂ + A, with b̂ reading 1.15–1.45 × the link (`[QCC]` qbw), gives 3–4 BDP.
2. **The inner TCP's queue therefore forms in netem, not at the intake.**
   - CUBIC sees no loss: FEC and ARQ hide the 0.5–1 % netem loss, and the intake never tail-drops on H23/H24.
   - It grows until the wire queue is a few hundred packets (§1.2 netem samples, wrtt − RTprop).
   - Nothing upstream pushes back while W > inflight, so the hand-off gate never pauses and the intake stays at 0.
3. **The two legs' queues are independent and swing, so placement mispredicts and the receiver reorders.**
   - About 1 000 holes/s of 80–140 ms mean.
   - The in-order hold R (window_reliable) adds 110–140 ms per symbol and releases in bursts.
4. **Ping = base + fwd (A_x + R) + rev**, which closes within 10–60 ms (§1.1).

**Evidence each link executes:**
- netem backlog sampled in the namespace;
- quinn's own wrtt and cwnd per path;
- `[QCC]` mode;
- `[HOFF]` app_limited and B;
- `[ETA]` error and late share;
- `[LAT]`/`[SUCC]` per-class waits and hole counts;
- `[TUNW]` write windows against qsamp arrival windows.

Each is read on the rows where the delay is, and compared with the rows where it is absent.

## 3. Defect class

**A missing law: the per-path wire queue is unpriced, and the record's premise that it is small is false on this rig.**
- `sender-queue-law.md` keeps "the `bbr_rs` window stays δ-free" (:405). Its δ-freeness rests on "the wire's standing queue (≤ b̂·m̂ + A ≈ 12 ms at c2) is the controller's probing margin" (:410, also :245).
- Measured at saturation: 100–250 ms, 3–9.5 BDP.
- The paper's own setpoint m_q(δ) = 1 + q(δ) (about 7 % of RTprop at Auto) is enforced only on Copa's app-echo backoff (`copa.rs:216-226`, whose cwnd gates nothing, ledger K01) and on the store cap. Nothing applies it to the window that actually admits the wire queue.
- Under MEASUREMENT DISCIPLINE 17/18 this is a defect finding that needs a ledger verdict. K10, the `bbr_rs` row, still reads "branch … not default" and lists no queue bound.

**Contributing, suspected: a law reading its own queue.**
- `bbr_rs` Startup's exit test reads app-limitedness from quinn's queue, which the hand-off gate deliberately keeps short.
- Startup persists on held traffic (§2.1; ledger K17's "DEGENERATE" Startup), but the causal link is not shown.

**Not a pinned clamp.** No clamp binds. The window binds only at the queue's peaks, and it grows with them while in Startup.

**The reorder hold is not a separate defect at this grain.** Its size follows the wire queue (§1.4). Placement's price (`E_i` on quinn's stale wrtt, paper §5.7) cannot see a queue that moves faster than the RTT. That is already recorded for quinn's queue (`sender-queue-law.md` :136). Here it is the wire queue.

## 4. Would the intake law as derived remove it?

**No.** It controls the intake sojourn and signals only when that exceeds q(δ)·R for an interval.
- On H23/H24 the intake is empty (p95 0.1 ms) while ping p50 is 360–393 ms. The law would never fire, and the residual is the whole delay.
- On D4/R1 it would trim the intake's 66–131 ms but leave the 230–280 ms of A_x + R. Part of that A_x is not yet located (§1.2, §6).
- Its interval would also be read against an RTT dominated by this queue (MF1 point 4).

The brief's delay predictions (ping p50 < 120 ms on P1–P3, DL, AS) fail on this term alone.

## 5. Proposed fix (formula first; a law change, not a fix branch)

Keep the one-δ-seat decision (`sender-queue-law.md`: the intake holds δ), and make it true: **bound the substrate window to the controller's own probing margin.** An overload then backs up through quinn, the hand-off gate and the intake, where the intake law prices it.

```
  W_i  =  min( W_i^bbr_rs ,  g_p · b̂_i · m̂_i  +  MSS_floor )        g_p = 5/4
```

| symbol | provenance |
|---|---|
| b̂_i, m̂_i | measured: `bbr_rs`'s own max-filtered delivery rate and windowed min RTT (`[QCC]` qbw, qrt_us) |
| g_p = 5/4 | cited: BBR's ProbeBw up-probe pacing gain (Cardwell et al., ACM Queue 2016; draft-ietf-ccwg-bbr). The inflight a 5/4 probe needs for one round; the probing margin `sender-queue-law.md` assigns to the controller |
| MSS_floor | resource bound: `bbr_rs`'s existing min_cwnd (4 MTU), outside the law |

Shape check:
- Bytes; order 1 in N, per path.
- No δ, ρ or hint read, so it adds no second δ seat.
- The bound on the wire queue becomes (g_p·b̂/b − 1)·BDP:
  - at today's b̂/b = 1.25–1.45 that is 0.6–0.8 BDP, about 25–35 ms on p0 and 50–65 ms on p1;
  - with an honest b̂ it is 0.25 BDP.
- The b̂ over-read (bbrrs-overread-cause, open) is the remaining error term. The clamp gets a bind-fraction gauge, reported.

**It closes Startup's loop.** With the window bounded, an overload fills quinn's queue, rounds stop reading app-limited, and Startup exits on its own test. No change to the exit test is needed. Whether that holds is the first thing to check (`[QCC]` qm leaves S on H23).

**This reverses a recorded give-up; it does not keep the record.**
- `sender-queue-law.md` measured exactly this kind of brake below the controller's window (W1.2 A: −1.9 to −8.5 % goodput for Tp50 ≈ 16–20 ms at c2).
- It gave it up so that one queue would not carry two δ seats, leaving the trade to the owner (Q-S5).
- What changes the trade: the premise it rested on, a wire queue ≤ b̂·m̂ + A ≈ 12 ms, measures 100–250 ms here. Without the bound, the one δ seat (the intake) sees an empty queue.
- The brake proposed here is δ-free, so it is not a second δ seat. It is still the owner's Q-S5 call.
- Costs to state:
  - 5/4 is BBR's probe *pacing* gain, used here as a window gain;
  - the clamp drops `bbr_rs`'s ack-aggregation allowance A. The receiver releases ACKs in bursts (§1.4), so the clamp will underfill the pipe while those bursts last. They should shrink with the queue, but that is a prediction, not a reading;
  - expect W1.2 A's goodput cost.

**It must ship with the intake law, not alone.** By itself it moves the queue from the wire into the intake, which today is unlawed and 4 096 packets deep. That could make ping worse, as on D3/I0.

**Prediction to register (paired with the intake law; off-Bulk stages; H23, H24, D4, R1; n ≥ 6):**
- netem backlog p50 ≤ 0.8·BDP + delay line on each path;
- fwd A_x ≤ 40 ms;
- hole mean ≤ 30 ms and fwd R ≤ 25 ms (H22's level);
- `[TUNW]` burst share ≤ 0.10;
- ping p50 ≤ base + fwd/rev terms at H22's level + the intake law's target, i.e. ≤ 130 ms;
- goodput no worse than W1.2 A's measured cost, i.e. within 8.5 % of today's (22.3, 22.5, 23.3, 24.0). Within 3 % is the hope, not the bar;
- `[QCC]` Startup share < 10 % after the first 10 s.

A miss on goodput points at g_p, not at the intake law. A miss on R with A_x met makes the reorder hold its own defect.

Cheaper evidence before any law code:
- `bbr_rs` already exposes its gain seams under `#[cfg(test)]`. A cc_sim or sim run of the H23 shape (paced source above capacity, hand-off-gated quinn) should reproduce Startup-stuck and the 7–9 BDP window, which T5 lacks today.
- A gauge-only VM row with a test-seam cap (`RWM_*`, diag branch only) would show the queue move to the intake.

## 6. Open

- The rev-direction 40–70 ms (ACKs, ping replies) was not split further. It runs at a light load, and its A_x is probably the busy peer's sender dwell.
- **D4/R1's unlocated forward A_x (50–80 ms per path, §1.2).** It needs a send-side wire stamp, or B split into pacer-held and queued. If it is a second forward seat, the answer in §4 for D4/R1 and the fix both need revisiting. The held-rate result (H23/H24) does not depend on it.
- `max_ack_height` (A) is not printed. Its size is inferred as qcwnd − 2·b̂·m̂ (about 100–300 packets on D4) and should get a `[QCC]` token.

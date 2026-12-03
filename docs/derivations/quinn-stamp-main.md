# quinn-stamp-main: stamp age and main's m̂ from stored VM rows (host-only screens; 2026-12-03)

Nodes `meas-quinn-stamp-age` (A) and `meas-quinn-rttmin-main-effect` (B); ledger K16, K09, K14. Host only: stored
rows under `docs/l1-raw`, read in memory. No engine change, no VM, no build. Builds on `quinn-rttmin.md` (§0, §5,
§6), `quinn-bhat.md` §1 and §4, and `quinn-vm-overread.md`.

Tags: **[code]** read in source (`Q:` quinn-proto 0.11.14 `src/`, `QE:` quinn 0.11.9 `src/`; main `3906ac6f`'s
Cargo.lock pins both), **[rows]** read in stored rows by a script in `quinn-stamp-main/` (§4), **[inferred]**
neither.

## 0. Result

**A. Stamp age: no stored row measures it at c1, and none carries quinn's minimum beside the gauge.**
- The deep gauge's endpoint-driver lines are named `task=qep-client-p<k>` (and `qep-server-p<k>`), not
  `qep-p<k>` as `quinn-rttmin.md` §6 had it (corrected there) [code, rows].
- They exist on 57 c8 rows (`lag-diag`, `lag-diag2`, `sk-step0`; c8 = c2/c3 dual) with `max_poll_us`,
  `long_polls` and `[LPOLL]`, and on 16 c1 rows (13 c1s, 3 c1d; `thread-r1-diag`, `thread-r3-diag`) from an older
  binary that prints only per-poll totals. No row with these lines prints `[QCC]` [rows].
- **c8:** the endpoint driver's longest poll is ≥ 1 ms on 60 of 114 path-rows and ≥ 2 ms on 27 (max 8.2 ms).
  Of the 96 polls ≥ 1 ms, 70 count no context switch (hypervisor steal) and 26 a preemption; the median one has
  62 µs of CPU in 1.5 ms of wall [rows].
- **c1:** the endpoint driver is off-CPU inside its polls for 9.9 (c1d) and 11.5 (c1s) ms per second of row,
  against 1.5 at c8 [rows, different sessions]. That neither shows nor excludes one poll ≥ 1.9 ms.
- The smallest row set that settles it, with no binary change, is in §1.4.

**B. Effect on main: on main's long c1 rows quinn's m̂ reads 0 µs on about half the path-rows.**
- **[rows]** On plan 69c2's 5 GB rows (main `3906ac6f`, arm B, 12 c1d and 12 c1s rows, 49–200 s), quinn's
  ProbeRtt window equals `init_cwnd` = 240 000 B at the 10 s marks on 13 of 24 c1d and 4 of 12 c1s path-rows.
  - Those ticks are grid-locked: 55 of 57 fall in a mark window that covers 13 % of the time.
  - **[code]** `get_target_cwnd` returns `init_cwnd` only when floor(0.75·b̂·m̂) = 0.
  - **[inferred]** That leaves m̂ = 0 µs, given b̂ ≥ 1.33 MB/s. The only alternative is b̂ < 1.33 MB/s on a
    1 Gbit/s path.
  - **[rows]** The value latches as a lifetime minimum must: 38 of the 40 later mark windows on those path-rows
    hold a 240 000 B tick, and the other 2 show no ProbeRtt tick at all (lowest tick ≥ 328 kB).
- **4·MTU (5 808 B), §47's reading:** 2 c1d and 2 c1s path-rows; the c1s pair are the cell's two DNF rows [rows].
- **Same session, `bbr_rs` arm R4 (control)** [rows]:
  - quinn's own `rtt.min()` ends below 2 ms on 36 of 36 path-rows, at 0 µs on 17 of 24 c1d and 5 of 12 c1s;
  - bbr_rs's event-clock minimum is never below 2.12 ms.
  - Main's m̂ = 0 rate (13/24, 4/12) is that arm's qmin = 0 rate (17/24, 5/12) read through another window
    [inferred: cross-arm].
- **Every other caught mark, conditional on b̂** [rows]:
  - m̂ < 2 ms holds whenever b̂ exceeds κ*·C, with κ* = (D/0.75)/(C·2 ms).
  - κ* < 1 on 32 of 42 c1d and 61 of 65 c1s non-`init_cwnd` dips, and κ* < 0.05 on 7 and 26.
- **K14 does not supply that b̂ bound at c1** (§2.3).
- **The ratchet bound needs no b̂ value** (§2.4): b̂ only rises, so a fall of b̂·m̂ between two marks is a fall of
  m̂.
  - It assumes m̂ ≤ 2.24 ms at the earlier mark [inferred, cross-arm: `quinn-rttmin.md` §3].
  - Only pairs where both marks carry the ProbeRtt fingerprint count. On those it puts m̂ below 2 ms on 4 of 13
    69c2 path-rows, including m̂ ≤ 160 µs on §47's form.
  - The looser all-pairs reading is not used: the same procedure on mid-cycle null windows also shows falls.
- **Against status §47's single c1s row (5 808 B at the marks):**
  - that row is the rarer form, a collapse to 4·MTU;
  - the common form is m̂ = 0, which turns quinn BBR's target into the constant `init_cwnd` at every gain (§2.5);
  - on c1 that constant is about 0.9 × the BDP.

**What this does not settle.** Goodput or delay cost on main. The m̂ = 0 rows show no obvious goodput deficit, but
that is not tested. Whether the c1 stamp age is steal or preemption is not settled either.

## 1. A: stamp age

### 1.1 What a poll's wall bounds [code]

```
EndpointDriver::poll:  lock(state) → now := runtime.now() → drive_recv(now) (recvmmsg loop) → handle_events
                                                                                  QE:endpoint.rs:366–374, :494–507
stamp age of a datagram read in that poll  =  arrival − now  ≤  read − now  ≤  wall(poll)
sample q < physical RTT R   ⟹   some poll with wall ≥ R − q on that path's endpoint driver
```

| symbol | provenance |
|---|---|
| wall(poll) | `Timed` wraps each quinn driver future (`task_obs.rs:22–27`, `TimedRuntime` `:603`). Its wall spans the whole poll, so it includes the endpoint-lock wait before the stamp and `handle_events` after the drain: an **upper bound** on stamp age, not a measurement |
| `max_poll_us` | the longest poll of the task since process start (`task_obs.rs:388`, printed at `:445–470`; since `b2a5fcc7`, 2026-10-26) |
| `long_polls`, `[LPOLL]` | polls ≥ `LONG_POLL` = 1 ms (`task_obs.rs:166`). Each `[LPOLL]` carries wall, CPU, vcsw and ivcsw |
| `asl_inv_us`, `asl_none_us` | wall − CPU inside polls, attributed to involuntary switches or to none counted (steal or clock granularity). `asl_vol_us` is futex sleep, which in this poll can only be the lock wait **before** the stamp |

Through the qmin readings of `quinn-rttmin.md` §3, a c1d qmin of 0.12 ms needs a poll ≥ 1.88 ms. qmin = 0 needs a
poll at least as long as the RTT (≈ 2.1 ms).

### 1.2 Which stored rows carry the gauge (`survey.py` → `survey.out`; `rtobs.py` → `rtobs.out`) [rows]

| set | cell (from `drv.out` `A= B= mode=`) | rows | `max_poll_us` / `[LPOLL]` | `[QCC]` | CC |
|---|---|---|---|---|---|
| `lag-diag`, `lag-diag2`, `sk-step0` | c8 (c2/c3 dual) | 57 | yes | no | stock quinn BBR |
| `thread-r1-diag` | c1s | 10 | no (pre-`b2a5fcc7`) | no | stock quinn BBR |
| `thread-r3-diag/run` | c1s 3, c1d 3 | 6 | no | no | stock quinn BBR |

No stored row has the deep gauge and quinn's minimum together. So no same-row relation exists, and every link
between the two below is cross-session [inferred].

### 1.3 In-poll time per endpoint driver (client side, the sender's ACK receiver; phase xfer) [rows]

| cell | path-rows | polls/s (p50) | mean poll wall | off-CPU in polls, per s of row | longest poll |
|---|---|---|---|---|---|
| c8 | 114 | 1 051 | 19.7 µs | 1.5 ms/s (94 % no switch counted) | p50 1.05 ms, p90 3.3 ms, max 8.2 ms; ≥ 1 ms on 60, ≥ 2 ms on 27 |
| c1d | 6 | 2 506 | 25.0 µs | 9.9 ms/s (58 % no switch counted) | not printed |
| c1s | 13 | 3 503 | 21.9 µs | 11.5 ms/s (77 % no switch counted) | not printed |

**c8's long polls.** There are 96 `[LPOLL]` entries (polls ≥ 1 ms):
- median wall 1.5 ms, p90 3.8 ms, max 8.2 ms;
- median CPU 62 µs;
- 70 count no switch (hypervisor steal) and 26 a preemption. None of the 96 counts a voluntary switch, so none is
  a lock wait.

**Relating it to the early-stamp evidence.**
- **c8:** the early stamps `quinn-rttmin.md` §3 reads at c8 (qrt − qmin median 0.04 ms, max 0.17 ms on leg 0 and
  0.63 ms on leg 1) need polls of that size. The c8 rows show such polls on most path-rows, so the necessary
  condition holds with room to spare [inferred: different sessions].
- **c1:** the polls c1 needs (≥ 1.9–2.1 ms) are the size of c8's p90 longest poll. c1's endpoint driver spends
  6.5–7.6 × more off-CPU time per second than c8's, mostly with no switch counted.
  - That is consistent with steal stalls between the stamp and `recvmmsg`.
  - The totals give only an upper bound: at most 32–36 polls per path-row could hold ≥ 2 ms off-CPU, and the
    totals do not exclude zero.
  - The c1 rows are from October binaries and a different host load.
- So for c1 the stamp's age is still bounded only from below, by `quinn-rttmin.md`'s 2 ms − qmin.

**A side read for the b̂ bound of §2.** The c1 endpoint drivers poll 1 600–4 400 times per second. The mean gap
between poll starts is 230–620 µs per path-row, far below the 955 µs that one ACK per gap needs to give b̂ ≥ 1.33 MB/s
[rows, older binary].

### 1.4 The smallest row set (batched with other VM work; no binary change)

- **Rows:**
  - c1d-400 × 6 and c1s-400 × 6;
  - `RWM_QUIC_CC=bbr_rs RWM_RTOBS=2` on the current main binary, standard length;
  - `[QCC]` (`net/diag.rs`) and `[TASK]` / `[LPOLL]` (`task_obs.rs`) are independent printers, so one row carries
    both.
  - The 69c1 g3 4 s rows were sub-floor on 23 of 24 c1d path-rows; c1s needs the 6 rows (2 of 12 at 4 s in 69c1
    g3, 9 of 12 by 4 s in 69c2).
- **Registered prediction [code, §1.1]:** on every path-row with final `qmin_us` < 2000,
  `max_poll_us(qep-client-p<k>)` ≥ 2000 − `qmin_us`, and ≥ the row's lowest `qrt_us` where `qmin_us` = 0.
  - A sub-floor path-row that fails this falsifies the in-poll stall as the mechanism.
  - The prediction counts as exercised only with at least 6 sub-floor path-rows, 3 of them with qmin < 1 ms so
    that `[LPOLL]` sees them. If standard-length c1s rows give fewer (2 of 12 in 69c1 g3), fall back to 69c2's
    5 GB length, where all 36 c1 path-rows were sub-floor (§2.6).
- **Classification:** the `[LPOLL]` class of the polls that meet the prediction (no switch, ivcsw or vcsw) names
  steal, preemption or lock.
- **Witness:** the sub-floor rate must reproduce with the gauge on. `getrusage` per poll adds work inside the
  window it measures.
- **Tick join:** only drops below 1 ms are visible in `[LPOLL]` (`LONG_POLL` = 1 ms). Joining them to the
  `[QCC]` tick of the drop needs a unix anchor for the `[DIAG]` clock; `[LAGRAW]`'s `origin_unix_us` is a
  candidate, not checked. The per-path-row test above needs no join.

## 2. B: quinn's m̂ on main at the 10 s marks

### 2.1 Formula [code]

```
W_R  =  init_cwnd                       if X = 0                Q:congestion/bbr/mod.rs:263–273, :275–281
     =  max(X, 4·MTU)                   otherwise
X    =  floor(0.75 · b̂[B/s] · m̂[µs] / 10⁶)
window() = W_R in ProbeRtt, whatever the recovery state                                     :484–493
ProbeRtt entry: first non-app-limited ACK more than 10 s after the last entry, and at start  :212–232
```

| symbol | provenance |
|---|---|
| b̂ | quinn's raise-only max of min(send_rate, ack_rate) (`quinn-bhat.md` §1) [code] |
| m̂ | `self.min_rtt`, copied from `rtt.min()` when lower or on expiry (`:410–412`), in whole µs (`as_micros`) [code] |
| 0.75 | `K_MODERATE_PROBE_RTT_MULTIPLIER` (`:276`), with `PROBE_RTT_BASED_ON_BDP = true` (`:649`) [code] |
| init_cwnd | `BbrConfig::default()` (`transport/quic.rs:194`): 200 × 1 200 = **240 000 B** (`:533`, `:647`), raised to at least 4·MTU [code] |
| 4·MTU | `calculate_min_window` (`:632–634`); 5 808 B at the VM's 1 452 B [code, rows] |
| C | netem `rate` of the leg: 125 MB/s at c1 (`tools/l1/lib.sh`, `drv.out` QDISC) [rows] |

**What a mark gives, per case.** P = b̂·m̂ in bytes. Each clamp's share of the 69c2 B dips is in §2.2.

| D at the mark | P = b̂·m̂ | m̂ < 2 ms if |
|---|---|---|
| D > 4·MTU, D ≠ 240 000 | [D/0.75, (D+1)/0.75) | b̂ > κ*·C, κ* = P/(C·2 ms) |
| D = 4·MTU (clamp) | < (D+1)/0.75, censored above | b̂ > 0.031·C (31 Mbit/s); a bound, not a value |
| D = 240 000 (`init_cwnd`) | < 1.33 B | b̂ ≥ 1.33 MB/s suffices for **m̂ = 0 µs** |

**The contrapositive:** an honest m̂ ≥ 2 ms forces b̂ ≤ κ*·C on that mark.

**Mark identification** (`marks.py`):
- Mark windows are [a_k − 0.35, a_k + 0.95] s. a₁ = 10 s, and a_{k+1} is the caught dip's tick plus 10 s, so the
  windows follow quinn's drift (10.0, 20.1, 30.1, …).
- The lowest tick in the window is a dip if any of three holds:
  - it is ≤ 0.6 × the leg's median over [a_k − 3, a_k − 0.5] s, a local reference. A whole-row median would sit
    near the floor on a collapsed row and drop exactly the rows wanted;
  - it equals the previous dip;
  - it equals `init_cwnd`.
- **Null:** the same rule at a_k + 5 s, mid-cycle.

### 2.2 Rows and counts (`marks.py` → `marks.json`, `bounds.py` → `bounds.out`) [rows]

**Strata.**
- **69c2 B** gives the rate. These are main `3906ac6f` rows of 5 GB, long by design: 12 c1d rows (49–60 s) and 12
  c1s rows (50–200 s), with `bbr_rs` arm R4 interleaved in the same session.
- **Other** shows existence only. It is every other stock-quinn-BBR c1 row longer than 10.4 s under `docs/l1-raw`:
  77 c1d and 187 c1s rows, all arms and eras.
  - They are almost all 400 MB rows, which run past 10 s only when slow, so they are selected on the outcome.

| | 69c2 B c1d | 69c2 B c1s | other c1d | other c1s |
|---|---|---|---|---|
| path-rows | 24 | 12 | 154 | 187 |
| marks / caught | 118 / 84 | 92 / 78 | 709 / 389 | 994 / 730 |
| null (a_k + 5 s) caught | 13 of 101 | 16 of 89 | 53 of 642 | 57 of 907 |
| ticks = 240 000 B at t ≥ 9.6 s: in mark window / outside | 42 / 1 | 13 / 1 | 121 / 13 | 122 / 9 |
| ticks = 4·MTU: in / outside | 7 / 0 | 25 / 2 | 11 / 3 | 66 / 22 |
| caught dips: init / 4·MTU / product | 42 / 7 / 35 | 13 / 25 / 40 | 120 / 11 / 258 | 122 / 66 / 542 |
| path-rows reaching init / 4·MTU (lowest case) | **13** / 2 | **4** / 2 | 58 / 4 | 43 / 6 |
| κ* over 4·MTU + product dips: median | 0.46 | 0.16 | 0.54 | 0.23 |
| κ* < 0.05 / < 0.5 / < 1 / < 2.1 | 7 / 25 / 32 / 42 of 42 | 26 / 49 / 61 / 65 of 65 | 14 / 130 / 240 / 268 of 269 | 78 / 351 / 483 / 607 of 608 |

The mark windows cover 1.3 s in 10 s, 13 % of the time. Against that:
- **`init_cwnd` ticks are grid-locked:** 55 of 57 fall in a window in 69c2 B, and 243 of 265 in the other rows.
- **4·MTU ticks lock less well outside 69c2:** 66 of 88 in other c1s. Off-mark 4·MTU ticks are the recovery
  floor on an empty flight (`quinn-bhat.md` §4).
- **The rule's false-positive rate is 13–18 %** mid-cycle on 69c2 B. It comes from the 0.6 × reference
  branch, so a product dip carries that risk; `init_cwnd` dips do not.
- **A window that holds a 240 000 B tick is read as `init_cwnd`** even when a lower tick sits beside it. In
  ProbeRtt, `window()` is W_R whatever the recovery state, so the lower tick lies outside ProbeRtt. This happened
  in 2 windows, both 69c2 B c1d.
- **The latch check** (`bounds.py`, last section): m̂ is a lifetime minimum and b̂ only rises, so once m̂ = 0
  every later ProbeRtt window must be 240 000 B.
  - After a path-row's first on-mark 240 000 B tick, 38 of 40 later mark windows hold one in 69c2 B, and 141 of
    157 in the other rows.
  - Every window that lacks one has its lowest tick at ≥ 240 688 B. That is a ProbeRtt that fell between ticks,
    not a different ProbeRtt value.
  - No window contradicts the latch. This also rules out a b̂ dropout as the reason for X = 0.

**The marks where m̂ is implied below 2 ms, 69c2 B**, by the b̂ each tier needs:

| needs | c1d (84 caught dips, 24 path-rows) | c1s (78, 12) |
|---|---|---|
| b̂ ≥ 1.33 MB/s (0.011·C): `init_cwnd`, m̂ = 0 µs | 42 dips, 13 path-rows | 13 dips, 4 path-rows |
| b̂ ≥ 0.05·C: adds κ* < 0.05 | 49 dips | 39 dips |
| b̂ ≥ C: adds κ* < 1 | 74 dips | 74 dips |

Status §47's one c1s row (5 808 B at every mark) is the 4·MTU form. 69c2 B has it on its two c1s DNF rows (s42-r4,
s7-r5; 25 marks) and on two c1d legs (s42-r2 leg 0, s7-r4 leg 1 from 40 s).

### 2.3 Why K14 does not bound b̂ here [inferred]

- **K14's ≥ 2.1 × the link** was derived at c8's 100 Mbit/s leg from an *upper* bound on m̂ (16 ms, the leg's
  largest unqueued RTT). It is not a property of the estimator at any rate, so it does not port to 1 Gbit/s.
- **What b̂ ≥ C needs at c1.** b̂ ≤ s_max/Δ (`quinn-bhat.md` §1), so b̂ ≥ C needs one gap between ACK-carrying
  endpoint polls of at most 1 273 B / 125 MB/s ≈ 10 µs.
  - That is shorter than the mean poll wall of 22–25 µs (§1.3).
  - So at c1, b̂ may under-read. Nothing stored shows which.
- **The confound runs both ways:**
  - an over-read (b̂ > C) makes m̂ smaller than κ*'s reading, so a κ* < 1 dip is then certainly sub-floor;
  - an under-read lets a small D coexist with an honest m̂.
- **Hence the tiers above, and the two bounds that do not use b̂:**
  - `init_cwnd`, which needs only b̂ ≥ 1.33 MB/s. That holds if any one gap between ACK-carrying polls in the row's
    life is ≤ 955 µs, while the mean gap is 230–620 µs (§1.3);
  - the ratchet (§2.4).
- **A cross-arm plausibility read:** if main's m̂ is distributed as R4's quinn qmin (§2.6: ≤ 1.31 ms on all 36
  path-rows), every main product dip implies b̂ ≥ 1.5·κ*·C. That is 0.7·C at the c1d median κ*, not an
  over-read. This is not used for any count.

### 2.4 The ratchet bound: no b̂ value needed

```
b̂ raise-only (quinn-bhat.md §1)  ⟹  for caught dips i < j of one path-row:
    m̂_j  =  P_j / b̂_j  ≤  P_j / b̂_i  =  m̂_i · P_j / P_i
m̂_i ≤ M_UP = 2.24 ms   ⟹   m̂_j ≤ 2.24 ms · P_j / P_i,  below 2 ms when P_j / P_i < 0.893
```

- **The bound on m̂_i is [inferred]** from the bbr_rs-arm rows (`quinn-rttmin.md` §3). There, quinn's minimum is ≤
  bbr_rs's on 108 of 108 path-rows, and bbr_rs's is ≤ 2.24 ms at c1.
- **What the two marks must be:** P_i must be exact (a product dip). P_j may be an upper bound (4·MTU, or
  `init_cwnd` at 1.33 B).

| 69c2 B | path-rows with a pair | m̂_j = 0 µs | m̂_j < 2 ms | not shown |
|---|---|---|---|---|
| all pairs, c1d (not used) | 12 | 3 | 5 (60–1 900 µs) | 4 |
| all pairs, c1s (not used) | 11 | 3 | 6 (105–1 270 µs) | 2 |
| strict, c1d | 7 | 2 | 1 | 4 |
| strict, c1s | 6 | 0 | 1 (160 µs) | 5 |

- **The strict rows** require both dips to carry the ProbeRtt fingerprint: `init_cwnd`, or the exact value at two
  or more marks of the path-row. A misidentified recovery tick would fake a fall.
- **Only the strict rows are used.** The all-pairs rows take the deepest fall over every pair of caught dips. Run
  on the mid-cycle null windows, that procedure finds a fall below 0.893 on 5 of the 6 69c2 path-rows that have a
  null pair (11 of 19 overall).
  - So its sub-2-ms counts are not separated from identification noise.
  - Its falls to `init_cwnd` are: the null never reaches 240 000 B.
- **The strict c1s row is s42-r4:** P falls ×0.071, from 81 410 B (twice) to 5 808 B (repeated), giving
  m̂ ≤ 160 µs. That is the §47 form, with the m̂ bound now free of b̂.
- **Other rows, strict:** 4 + 7 path-rows reach m̂ = 0 µs, 1 + 7 reach m̂ < 1 ms, and 0 + 6 reach 1–2 ms.

### 2.5 What m̂ = 0 does to main's controller [code]

- `get_target_cwnd(g)` returns `init_cwnd` for **every** gain once X = 0 (`:269–271`). So the controller's target
  no longer depends on b̂ or m̂:
  - ProbeBw: cwnd = min(240 000 + h, cwnd + acked) (`:308–328`);
  - ProbeRtt: 240 000 B;
  - recovery still caps the window (`window()`, `:484–493`).
- **The gain cycle** advances on every ACK event: now − cycle_start > m̂ = 0 (`:158–163`). quinn's pacer ignores
  the gain anyway (`quinn-bhat.md` §1).
- **At c1, 240 000 B is about 0.9 × the BDP** (125 MB/s × 2.1 ms ≈ 262 kB).
  - On these paths the latched-zero m̂ thus gives a window near the pipe by accident.
  - The 4·MTU form, about 0.02 × the BDP, is the one that collapses (§47; the c1s DNF rows).
- No goodput cost of the m̂ = 0 rows is visible in 69c2 B: c1d rows with it run at 669–809 Mbit/s. This is not
  tested, and is not an effect estimate.

### 2.6 Same-session control: `bbr_rs` arm R4 of 69c2 (`qcc69c2.py` → `qcc69c2.out`) [rows]

| cell | path-rows | final qmin < 2 ms | final qmin = 0 | qmin < 2 ms by t = 10 s | lowest qrt | qmin rises |
|---|---|---|---|---|---|---|
| c1d | 24 | 24 | 17 | 24 | 2.12–2.18 ms | 0 |
| c1s | 12 | 12 | 5 | 12 | 2.13–2.23 ms | 0 |

- **This extends K16 to 50 s rows.** On the 4 s rows of `quinn-rttmin.md` §3 the counts were 23 of 24 and 2 of 12,
  with one zero. Here quinn's minimum ends below the floor on every c1 path-row, and at 0 µs on 22 of 36.
- **First sub-floor tick:** 0.5–5.8 s on c1d and 0.5–6.0 s on c1s.
- **The main and R4 arms agree on m̂ = 0:** 13/24 against 17/24 at c1d, and 4/12 against 5/12 at c1s. Main's count
  is a lower bound: a leg whose m̂ is 0 between marks, or whose mark was not caught, is not counted.

## 3. Consequences

| item | verdict |
|---|---|
| K16 | reach on main: quinn BBR's ProbeRtt window is `init_cwnd` at the marks on 13/24 c1d and 4/12 c1s path-rows [rows]. That is m̂ = 0 µs given b̂ ≥ 1.33 MB/s [inferred]. 69c2's long R4 rows put quinn's minimum below 2 ms on 36/36 c1 path-rows (0 µs on 22) [rows] |
| K09 | at c1 on main, m̂ = 0 (given b̂ ≥ 1.33 MB/s) on ≥ 13/24 c1d and ≥ 4/12 c1s path-rows of 50 s rows, which turns quinn BBR into a fixed `init_cwnd` + ack-height window; 4·MTU collapse on 2 + 2 |
| K14 | its ≥ 2.1× is a c8 result. At c1, b̂ has no stored lower bound above 1.33 MB/s, and its over-read is not shown there |
| §47 / paper §8.4 | §47's 5 808 B row is the rarer of two forms. Paper §8.4's "0 < m̂ ≤ 82 µs" holds on the 4·MTU rows given b̂ ≥ C, and the ratchet gives ≤ 160 µs on s42-r4 without it. The paper is not edited here |
| `quinn-rttmin.md` §6 | gauge task name corrected to `qep-client-p<k>` |

## 4. Files (`quinn-stamp-main/`)

| script | output | reads |
|---|---|---|
| `survey.py <docs/l1-raw>` | `survey.out` | every log (loose and `.tgz` members in memory) with endpoint-driver `[TASK]` lines; per set: `max_poll_us`, `asl_*`, `[QCC]`, controller, `[LPOLL]` |
| `rtobs.py <docs/l1-raw>` | `rtobs.out` | §1.3: per cell, polls/s, poll wall, off-CPU split, `max_poll_us`, `[LPOLL]` classes; per c1 path-row totals |
| `marks.py <docs/l1-raw> marks.json` | `marks.json` | §2.1–2.2: per stock-BBR c1 row > 10.4 s and leg, the window at each mark and at the null offset, the leg's link rate and wire rate, and the times of `init_cwnd` and 4·MTU ticks |
| `bounds.py marks.json` | `bounds.out` | §2.2–2.4: strata, cases, κ*, every caught dip, the ratchet bound (all pairs with its null, and strict), the latch check |
| `qcc69c2.py <69c2/c/diag-ld.tgz>` | `qcc69c2.out` | §2.6: R4's qmin and qrt per path-row |

All scripts run with `python -I` and read archives in memory.

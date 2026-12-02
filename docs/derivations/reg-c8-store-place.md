# c8 store room, and bbr_rs's rate under a binding store: plan 70 (pre-registration, 2026-12-02, before any VM row)

One VM session on main's own release binary, env-only arms: no engine change, no candidate seat, Bulk only,
so no engine change may cite it as a guard (`meas-guard-bulk-blind`). Two stages:

- **Stage A, the store-room arms** (roadmap `rec-defect-full-store-holes`), carries out
  `full-store-holes.md` §4 (its registration-ready draft): the confirmation `reg-bbrrs-alone.md` §15 and
  §9.1 owe for the c8 in-order delay ("diagnosed, not confirmed … §9.1 needs a registered run before any
  fix"). Does in-order delay follow the store's hole room, D ≈ κ·(C − F)/(r·p) with one κ, at rooms the
  stored rows do not cover, and is our BBR's extra delay at c8 the room step?
- **Stage C, bbr_rs's rate estimate under a binding store** (roadmap `store-fix-maxbw-minrtt`), the
  post-fix re-run of status §27's rate question: does b̂ (`[QCC] qbw`) read the link within ±10 % while a
  static store binds below the c2 knee? That decides whether b̂ is an honest rate input for the store law.

**Part B is withdrawn** (§7): the placement-temperature sweep of `store-coupling.md` §4 is not run.

Where this file and its sources differ, it names the change and its reason (§0).

## 0. What this changes in its sources, and why

1. **No `[GATES]` echo for the controller.** `RWM_QUIC_CC` is off `[GATES]` (`raptorpath/src/gates.rs`,
   `EXTERNALLY_ECHOED`); `full-store-holes.md` §4d's "pool and CC on `[GATES]`" cannot be read literally.
   The controller witness is its own echo line ("quinn congestion controller: BBR" / "burst-robust BBR")
   and bbr_rs's `[QCC]` block, as plan 69's witness read it.
2. **The order is a Williams square, not a cyclic one.** §4b asks for a 6 × 6 Latin square "so no arm
   always runs first or after the same neighbour". A cyclic rotation by one keeps every arm's successor
   fixed; a Williams square (base order 0, 1, 5, 2, 4, 3, shifted by one per group) puts every arm in every
   position once and every ordered pair of neighbours exactly once.
3. **Stage A's timeout is 150 s, not plan 56's 300 s.** `RWM_PERF_TIMEOUT_S` is the harness's completion
   timeout (`src/perf.rs`), not engine behaviour. Stored c8 600 MB rows took 47–55 s at pools 640–2 048
   (54b) and no c8 row at W ≥ 32 took over 97 s (60a), so neither value binds a live row; 150 s (plan 60's
   c8 value) lets the session fit the five-hour cap with every row at its bound (§5).
4. **Stage A's controls are already scored on stored rows** (§4a there, re-run in §6): P2048 and P1024
   replicate 54b, RP2048 replicates 69c1's R4. They are reported, not tested.
5. **Bind gauges on every clamp read** (CLAUDE.md, rule 18): the store pin share and the Copa window's
   `MAX_CWND` share (`scw=` at 10 000, `PathState::MAX_CWND`) on every row of both stages (§4).
6. **Stage C reads `qbw`, not `pacing_rate`.** §27 (2026-10-27) read bbr_rs's `q_pace_bps`
   (pacing_gain · max_bandwidth) and predates the app-limited fix `d3697f66` (2026-11-27: app-limited is
   stamped per packet at send, so app-limited samples no longer lower the max filter). `[QCC] qbw` is b̂
   itself.

## 1. Seat, binary and harness

- **One seat: main's release binary.** The VM builds the branch head once, in the rehearsal; the session
  installs that binary (`LD_BIN_PREBUILT`) and checks its sha256 (`LD_BIN_SHA_EXPECT`) before any row.
  The rehearsal's sha is the registered binary.
- **Freeze check, on the host before each launch:**
  `git diff github/main <branch head> -- raptorpath/src raptorpath-math/ gf256/ Cargo.lock` must be empty,
  and so must any change to the `[package]`, `[dependencies]`, `[features]` or `[profile]` sections of
  either `Cargo.toml` (reg-bbrrs-alone §10's amended form). A non-empty diff stops the launch.
- **Harness: plan 70** (`tools/l1/plan70.py`, one table read by the battery and the scorer
  `tools/l1/s70_score.py`; `LD_PLAN=70a`). Hooks in `loopdiag_battery.sh` and `loopdiag_run_all.sh`; the
  session rides the single-seat gates plans 57 and 59 use (budget guard, `/dev/shm` pre-flight, one stage
  directory), with plan 70's own preflight and witnesses (plan 60's check `RWM_SLAW`, which main's binary
  no longer has).
  - New arm token `RP<pool>` = `P<pool>` + `RWM_QUIC_CC=bbr_rs` (the one change §4b names). Stage C uses
    the existing `BRS<n>` = `RWM_QUIC_CC=bbr_rs RWM_STORE=<n>`, owned by plan 70's table.
  - `perf_rwm_c.sh` prints `[FWDENV] <env>`: the forwarded env handed to both endpoints' command lines.
    `RWM_PLACE_T` joins the battery's per-arm `env -u` scrub (it has no echo; nothing may leak it).
  - Engine suites are reused by a reference-manifest hit (`tools/l1/ref70-manifest.sha256`, this tree);
    a miss is ABORT-SUITES with nothing run. The tools tests run, or are reused through `LD_PRIOR_TOOLS`
    on a byte-identical `tools/l1`.
- **Base env, every row:** Bulk, `--window-reliable`, `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`,
  `RWM_PERF_TIMEOUT_S=150`.
- **Seeds and groups, both stages:** six groups g = 0…5, (seed, rep) = (42, 1), (7, 1), (42, 2), (7, 2),
  (42, 3), (7, 3); every group runs every arm of its stage once: n = 6 per arm.

## 2. Stage A: store room × controller (c8-100, 600 MB)

### 2.1 Arms

| arm | env beyond the base | role | expected C (source phase) |
|---|---|---|---|
| P2048 | (shipped pool) | control, replicates 54b B2048 | ≈ 3 550 (ceiling 4 096) |
| P1536 | `RWM_STORE_PATH_POOL=1536` | **test: the middle room** | 2 650–3 000 (ceiling 3 072) |
| P1024 | `RWM_STORE_PATH_POOL=1024` | control, replicates 54b B1024 | ≈ 2 000 (ceiling 2 048) |
| RP2048 | `RWM_QUIC_CC=bbr_rs` | control, replicates 69c1 R4 | ≈ 3 700 |
| RP1536 | `RWM_QUIC_CC=bbr_rs RWM_STORE_PATH_POOL=1536` | **test** | 2 650–3 000 |
| RP1024 | `RWM_QUIC_CC=bbr_rs RWM_STORE_PATH_POOL=1024` | **test** | ≈ 2 000 |

**Order.** Arm list L = [P2048, P1536, P1024, RP2048, RP1536, RP1024]; group g runs
L[(b + g) mod 6] for b in (0, 1, 5, 2, 4, 3). 36 rows.

### 2.2 Predictions (verbatim from `full-store-holes.md` §4c)

Inputs, all stored: F_B = 2 383 (54b B2048), F_R4 = 1 861 (69b R4), r·p = 331/s (54b), κ = 1.10–1.25.
C at pool 1536 ≈ 2 650–3 000 (stored mean C / ceiling 0.87–0.98). Assumption, stated so it can fail:
F_R4(C) = min(1 861, F_B(C)).

```text
room = C − F                    D = κ · room / (r·p)                 R4 − B step = κ · (F_B − F_R4) / (r·p)
```

| arm | room | D | other |
|---|---|---|---|
| P2048 | ≈ 1 170 (control) | 3.7–4.9 s | goodput 1 (the reference) |
| **P1536** | 270–620 | **0.9–2.3 s** | goodput / P2048 1.02–1.09 |
| P1024 | ≈ 120 (control) | 0.75–1.0 s | goodput / P2048 1.05–1.11 |
| RP2048 | ≈ 1 850 (control) | 6.0–6.9 s | RP2048 / P2048 1.35–1.50 |
| **RP1536** | 790–1 140 | **2.6–4.3 s** | **RP1536 − P1536 = 1.3–2.3 s** |
| **RP1024** | ≈ 140 | **0.7–1.3 s** | **RP1024 / P1024 0.8–1.4** |

### 2.3 Clauses, statistic and label

**Statistic.** Per row, `waits.row_readout` over the source phase (D, `room_rt`, `kappa`, `Csrc`,
`pin_src`) and the driver's `mean_mbps`. Per arm, the median over its scored rows. A difference or ratio is
of arm medians in this session. Every clause also prints its per-seed medians and every per-rep value
(rule 4); a clause whose two per-seed medians fall on
opposite sides of a band edge is printed `EDGE` (reported; the verdict is the pooled median's).

| clause | condition (PASS) |
|---|---|
| A1 | P1536 median D in 0.9–2.3 s |
| A2 | RP1536 median D in 2.6–4.3 s |
| A3 | RP1536 − P1536 (medians of D) in 1.3–2.3 s |
| A4 | RP1024 median D in 0.7–1.3 s |
| A5 | RP1024 / P1024 (medians of D) in 0.8–1.4 |
| A6 | κ in 1.05–1.30 on every arm with median `room_rt` > 300 (κ read on rows with `room_rt` > 300) |

**Falsifiers** (`full-store-holes.md` §4d, verbatim): F1 P1536's D outside 0.9–2.3 s with its room inside
270–620; F2 κ outside 1.05–1.30 on any arm with room > 300; F3 RP1536 − P1536 outside 1.3–2.3 s or
negative; F4 RP1024 / P1024 above 1.4. Any of these says D is not set by the room alone.

**Label (`LABEL70A`), in precedence order:**
1. `UNSCOREABLE` if P1536 or RP1536 has fewer than 4 scored rows.
2. `ROOM-REFUTED` (REFUTED-WITH-RECORD) if any falsifier fires.
3. `ROOM-CONFIRMED` if A1–A6 all pass.
4. `NEEDS-MORE-ROOM` if P1536's median room is outside 270–620 (A1 then does not test the prediction):
   the session did not reach the middle room. The close names the pool that would.
5. `ROOM-PARTIAL` otherwise, listing the failed clauses (a band missed with no falsifier fired, e.g. A2 or A4).

An arm with fewer than 4 scored rows is UNSCORED and its clauses print UNSCORED.

**Reported beside the label (decide nothing):** the goodput ratios of §2.2's last column; each control
against its stored value (P2048 D 3.7–4.9 s, P1024 D 0.75–1.0 s, P1024 / P2048 goodput 1.05–1.11,
RP2048 D 6.0–6.9 s and RP2048 / P2048 1.35–1.50); the drain-tail split of every goodput ratio; CPU per arm.
- **Control input.** The rooms of §2.2 rest on F_B = 2 383. If P2048's in-session median F_rt is outside
  2 383 ± 15 %, the score prints `CONTROL-INPUT-MOVED` and re-derives each test arm's predicted D from
  the session's own F and r·p beside the registered band (reported); the clauses still score literally.
- **Premise of P1536's C.** `full-store-holes.md` §4e assumes `[SUMCAP] pin=` ≥ 0.7 on P1536. Below that, the score prints
  `PREMISE-PIN-FAILED` beside A1; A1 still reads D against the band, and F1 still conditions on the
  measured room.


## 3. Stage C: bbr_rs's b̂ under a binding static store (c2-100, 300 MB)

### 3.1 Why, and what decides

`store-fix-maxbw-minrtt` needs a link-rate input the store cap does not itself set. bbr_rs's b̂ read
1.01–1.06 × the link on stored VM rows, but there the store bound on only 9–11 % of ticks, at caps 3–9 ×
the knee (`store-holding-time.md` §2.3: "b̂ was never read with the store binding near the knee, so §27's
circularity is untested for it"). §27 read bbr_rs's pacing rate, before the app-limited fix, as
`CIRCULAR` at c2 (0.40–0.80 of the link, Spearman with the cap 0.91). Stage C reads b̂ itself, after the
fix, with a static store that binds.

**Mechanism, and the prediction it gives.** A static store of n source seqs bounds the flight at about
n datagrams, so no delivery-rate sample can exceed about n · 1 279 B per round trip. At c2 the queue-free
loop holds λ·R̂ = 152.6 seqs (`store-coupling.md` §1, the oracle top: 9 537.8 /s × 16 ms). Below that
every sample is capped at ≈ (n / 152.6) of the link. The fix stops app-limited samples from lowering
the max filter; it cannot create a sample above what the store lets through. So b̂ should read the
delivered rate, not the link: **CIRCULAR**. An honest reading would need a sample the store does not
bound, which this cell cannot produce below the knee.

### 3.2 Arms and order

| arm | env beyond the base | role |
|---|---|---|
| BRS64, BRS96, BRS128 | `RWM_QUIC_CC=bbr_rs RWM_STORE=<n>` | **test: the store binds below the knee** |
| BRS160 | `RWM_QUIC_CC=bbr_rs RWM_STORE=160` | reported (at the knee's foot: c2 W₉₅ = 168 on the pool maps) |
| BRS512 | `RWM_QUIC_CC=bbr_rs RWM_STORE=512` | **reference: the store does not bind** (3.4 × the 0.95 point) |

- **Static store, law off.** `RWM_STORE` is §27's arm (DEF/BRS at static n), so the cap is n exactly and
  the reading is not confounded by the law. The c2 knee on static stores is n* ≈ 192 (§27's DEF band
  128–288), on pool maps W₉₅ 168 and W₉₈ 183 (`store-coupling/coupling.out`): 64–128 lie below both.
- **300 MB per row:** about 65 s at n = 64 (§27's stored c2 BRS64 rows ran 37 Mbit/s), about 27 s at 512 (88 Mbit/s); t ≥ 5 s leaves
  20–55 s of `[QCC]` lines (one per 0.25 s tick).
- **Order:** group g runs [64, 96, 128, 160, 512] rotated left by g mod 5, reversed on odd g. 30 rows,
  after stage A's 36 and its replacements.

### 3.3 Statistic, clauses and label

- **Per row:** Q = the median of the client's `[QCC]` p0 `qbw=` over lines at t ≥ 5 s, divided by the
  c2 link, 12.5·10⁶ B/s (b̂'s unit is wire bytes, as `store-holding-time/bind.py` reads it); the LATE
  goodput g = the median of the client's `[DIAG]` `good=` over t ≥ 5 s, in Mbit/s / 100 (the same window
  as Q; the whole-row `mean_mbps` mixes in start-up, which weighs differently at 27 s and 65 s rows, and
  is reported); the store pin share (client `[DIAG]` ticks at t ≥ 2 s with `win=` numerator ≥ denominator,
  reported); the last `[QCC]` line's `qal=` (stamps / bubbles / rejected).
- **Per arm:** medians over scored rows, with per-seed medians and every per-rep value (rule 4).
- **The overhead factor** k = Q(512) / g(512): wire bytes per goodput byte, read on the unbound arm, so a
  circular b̂ reads Q(n) ≈ k · g(n).

| clause | condition |
|---|---|
| C-REF | BRS512: median Q in 0.95–1.10 (stored unbound b̂ at c2: p05–p95 1.022–1.105). Otherwise `CONTROL-MOVED` |
| C-BIND | a test arm binds iff its median g ≤ 0.90 × BRS512's (the store throttles delivery); one that does not prints `NOT-BINDING` and is left out |
| C-HONEST | median Q in 0.90–1.10 at every binding test arm |
| C-CIRC | Q(64) < 0.90, and Q / (k · g) in 0.90–1.10 at every binding test arm |

**Label (`LABEL70C`), in precedence order:** `CONTROL-MOVED` if C-REF fails; `UNSCOREABLE` if fewer than
2 test arms bind or have 4 scored rows; `NEEDS-MORE-APPLIMITED-WITNESS` if `qal`'s bubble count is 0 on
every binding row (the fix's code did not run where the store binds); `HONEST` if C-HONEST holds;
`CIRCULAR` if C-CIRC holds; `NEITHER` otherwise, with the numbers.

**Why binding is read from goodput, not the pin share** (host check on stored rows before any session):
the pin share does not separate a binding store at c2. On §27's c2 rows (static stores, both
controllers, 100 MB) it reads 0.50–0.79 at every n from 64 to 1 024, while goodput reads 37, 53 and 68
Mbit/s at n = 64, 96 and 128 against 87–90 at n ≥ 192. A store that holds delivery 10 % below the
unbound arm's is binding by the quantity this stage is about.

**Predictions:** `CIRCULAR`. Q(64) 0.35–0.53, Q(96) 0.53–0.79, Q(128) 0.70–1.06 (k ≈ 1.05 times
n / 152.6, ± 20 %); Q / (k · g) in 0.90–1.10 at each; BRS512 Q ≈ 1.05; `qal` bubbles > 0 on every binding
row. Q(128)'s band reaches into C-HONEST's; that is why C-CIRC needs Q(64) < 0.90.

**What each label means for `store-fix-maxbw-minrtt`:** `HONEST`: b̂ is a rate input the store cap does
not set, at least at c2, and a c8 reading is next. `CIRCULAR`: b̂ joins the node's failed candidates under
a binding store, and the node's remaining exits are "a law that needs no rate" or the declared fallback.
`NEITHER`: owner with the numbers.

## 4. Witnesses, on every row, and what each proves executed

A failed row witness (marked VOID) makes the row VOID (§4.1). Every witness and gauge prints per row.

| witness | stage | read from | proves |
|---|---|---|---|
| W-POOL (VOID) | A | `[GATES]` `RWM_STORE_PATH_POOL` and the pool-per-path line, both ends (`pool_echo56`), equal to the arm's pool (2 048 when unset) | the pool reached the store law on both ends |
| W-LAW (VOID) | A | `RWM_STORE` unset and `RWM_COPA_FEED=0` on the echo, both ends | the dynamic law with the anchor-sum inputs is the seat (`full-store-holes.md` §1c), not a static override or the Σ cwnd branch |
| W-STATIC (VOID) | C | `[GATES]` `RWM_STORE=<n>` on both ends; `[SUMCAP] eng` absent or 0; every client `[DIAG]` `win=` denominator after t = 2 s equal to n (§27's witness) | the static store n is the cap |
| W-CC (VOID) | both | client: "quinn congestion controller: BBR" and no `[QCC]` block on P rows; "burst-robust BBR" and a `[QCC]` block on RP and BRS rows | the controller each arm names ran |
| W-FWD (VOID) | both | `[FWDENV]`: the arm's `RWM_STORE_PATH_POOL` / `RWM_STORE` / `RWM_QUIC_CC` exactly, nothing else of the three | the arm env reached both endpoints' command lines |
| W-SHA (VOID) | both | the row's binary sha256 equals the registered binary's | one seat |
| W-LEG (VOID) | A | `np_act=1` ticks after t = 5 s, VOID above 20 | no leg dropped (stored 54b / 56 c8 rows: 0–4 ticks) |
| G-PIN (gauge) | both | the store pin share (`pin_src`: source ticks with outstanding at the cap) and, in A, `[SUMCAP] pin=` (refreshes where the law's ask is above N·pool) | which clamp sets C (stage C reads binding from goodput, §3.3). Rule 18: stage A's arms pin the law by design (the pool is the arm), so no store-law verdict is drawn from them; A reads D against the measured C (`Csrc`). §4e's premise for P1536 is `pin=` ≥ 0.7 (§2.3) |
| G-CWND (gauge) | both | per path, the share of client `[DIAG]` ticks (t ≥ 2 s) with `scw=` at `MAX_CWND` = 10 000 | whether Copa's window clamp binds (it feeds placement, `store-coupling.md` §2.2) |
| W-FIX (stage witness) | C | `qal=` bubbles > 0 on binding rows | the app-limited stamping of `d3697f66` ran (§3.3) |
| G-RTT (gauge) | A | per leg, the minimum and median of `[DIAG]` `rtp` and the time of its largest upward step | the min-RTT latch that puts C at the ceiling (`full-store-holes.md` §1c) |
| G-TAIL (gauge) | A | goodput over the source phase and the drain seconds after it | a goodput change is attributed to the steady state or the tail (§3g there). Known limit: the source end is read off the 0.25 s `[DIAG]` source counter, which on stored c8 rows lands at 44.4 s on most rows (`reg-bbrrs-alone.md` §15), so the split is coarse |
| G-CPU (gauge) | both | the driver's `CPU:` line, client and server | an arm that moves CPU is visible |

### 4.1 VOID and replacement

A row is VOID if a VOID witness fails, it does not finish (rc ≠ 0 or DNF), or the battery's co-tenant /
IO-pressure check flags it. Each VOID row is listed with its reason, kept in the ledger, and re-run once
at the end of its stage, in the same arm, seed and rep slot. A wrong binary is never re-run: it aborts
the session. An arm with fewer than 4 scored rows is UNSCORED. Only scored rows enter a median.

## 5. Budget and stops

Row walls from stored ledgers: c8 600 MB 47–53 s (54b, pools 640–2 048), 48–55 s (56, W 224–1 280);
RP rows taken at +2 s (69c1's R4 transfers ran 1.5 s longer). Stage C from §27's stored c2 goodputs
(37, 53 and 68 Mbit/s at n = 64, 96 and 128; 87–90 above) at 300 MB plus about 8 s bring-up: ≈ 73, 53, 43,
37 and 35 s for n = 64…512.

| launch | contents | expected | registered worst case (every row at its bound, 165 s = the 150 s timeout + bring-up) | `LD_HARD` |
|---|---|---|---|---|
| 70r (rehearsal) | VM build, manifest reuse, tools tests (69c: 872 s for tests and installs), 6 smoke rows | ≈ 2 000 s (0.55 h) | 3 600 s | launch + 1.25 h |
| 70a | tools reuse, smoke (RP1536, P1536, BRS64), A 36 rows ≈ 1 900 s, C 30 rows ≈ 1 450 s, replacements | ≈ 4 000 s (1.1 h) | A 40 × 165 + C 32 × 165 + 900 = **12 800 s (3.6 h)** | launch + 4 h |
| **total** | | **≈ 6 000 s (1.7 h)** | | |

- One session holds both stages under the cap even with every row at its bound, so no split is needed.
- **Stops:** a group is not started with less than its rows × 165 s left before `LD_HARD` (A: 6 rows, C: 5).
  A stopped stage writes `TRUNCATED-70a stage=<A|C> groups=<n>/6` and is scored at the n
  it reached; a null at reduced n reads NEEDS-MORE or GUARD-UNDERPOWERED, never a refutation.
- **Budget guard:** the launch is refused with less than the registered worst case left (70r 3 600 s,
  70a 12 800 s).

## 6. Pre-score on stored rows (host, before any session)

`reg-c8-store-place/prescore.py` → `prescore.out`.

- **Stage A's baseline clauses** (`full-store-holes.md` §4a), plan 54b's c8 rows, n = 6: B2048 D 4.44 s
  (band 3.7–4.9) PASS; B1024 D 0.93 s (0.75–1.0) PASS; B1024 / B2048 goodput 1.086 (1.05–1.11) PASS;
  B2048 κ 1.19 (1.05–1.30) PASS. The session's P2048, P1024 and RP2048 are therefore controls
  (replications), reported against these values, not tests.
- **Stage C:** no stored row reads `qbw` with a binding store (the gap `store-holding-time.md` §2.3 names);
  §27's pacing-rate reading (`CIRCULAR` at c2, pre-fix) is the prior, not a score. C-REF's band is the
  stored unbound reading.
- **The scorer's readouts on real rows** (`s70_score.row_metrics` on 69c1 G3's stored logs, n = 12 per
  arm; a parser check, not a result): c2 R4 Q = 1.053 (the stored 1.054); c8 B D 4.34 s and R4 6.21 s
  (69c1's 4.34 / 6.2); `[SUMCAP] pin=` 0.74–0.75; leg-0 rtp minimum 8 ms, median 68–106 ms, largest
  step at 10.3–14.8 s (the latch); `np_act` 0. **The `MAX_CWND` gauge binds:** Copa's leg-0 window sits
  at 10 000 on 0.52–0.65 of c8 ticks and 0.64 at c2, on every arm, and never on c8's leg 1. The clamp the
  placement window reads (`store-coupling.md` §2.2, K05) is pinned more than half the time; reported per
  rule 18, it decides nothing here.
- **Part B (withdrawn, kept as a finding for the next sweep's registration):** `store-coupling.md` §4's
  share clause, scored at T = 0.15 on stored main rows with the Σ cwnd lower bound (those eras log no
  `scw=`), passes at W 256–512 (0.79–1.21) but **fails at W 768 (1.58, s56 P384) and at the W 2 048
  control (1.92, s54b B1024)**, where the slow leg sits at its link cap. As worded, two failing arms refute
  (d2), so the clause would have fired on the T = 0.15 replication alone; a scope below each T's flat edge
  is needed.

## 7. Part B withdrawn

The placement-temperature sweep (`store-coupling.md` §4) is withdrawn from this registration on the
coordinator's instruction (2026-12-02), after a Fable review of `store-coupling.md` found it not ready:
closure B is not self-consistent, T = 0.075 sits on the refutation line, `RWM_PLACE_T` has no `[GATES]`
witness and falls back to 0.15 silently on a bad value, and it had no control, statistics or void rule. The
decisive test is now a simulator run (input fix against law), outside this file.
- Its simulator screen was registered in `2c84b7e6` (this file's §7 then) and started; it was stopped
  before any row finished, no row was written and nothing was read. Its readout script is removed.
- The draft's part-B text is in `6fd5fbe0` for reference.

## 8. Rehearsal (before 70a; nothing in it is a result)

**On the host, before VM contact:**
1. The tools suite, with `tools/l1/test_harness70.py`: tables (36 and 30 rows; the Williams square's
   properties; C's rotation), the armspec of every token, the scrub list, every row witness both ways,
   the replacement rule, the stops and budget guard, scorer dry runs for every `LABEL70A` and `LABEL70C`
   value.
2. **Stub runs of every token through the real battery path** (`stubrun_gen.py` / `test_stubrun.py`):
   P2048, P1536, RP2048, RP1024, BRS64, BRS512. Each must carry every readout of §2.3, §3.3 and §4
   **non-null** (stage A: D, `room_rt`, κ, `Csrc`, pin shares, `[SUMCAP] pin=`, goodput, CPU, per-leg rtp
   minimum / median / step time, the drain split, `np_act`, the `MAX_CWND` share; stage C: Q, goodput, pin
   share, `qal`, the `MAX_CWND` share, CPU), and every witness must read as the token requires.
3. The freeze check (§1) and the CR check (`tools/l1/lib.sh` 0 CR bytes, rule 10).

**On the VM (70r: `LD_PLAN=70a LD_REHEARSE=1`):** both locks; build the branch head and record its
sha256 (the registered binary); manifest hit; tools tests; then 6 rows, s42 r1 each: P2048, RP2048, P1536,
RP1024 (c8) and BRS64, BRS512 (c2). `REHEARSAL-PASS` requires every witness of §4 as each arm requires and
every readout non-null, and prints `[FWDENV]` and the controller echo of each row. A failed rehearsal
launches nothing.

## 9. Abort classes (priority order; the scored section opens with this table, filled)

| class | token |
|---|---|
| lock held | the battery's lock refusal |
| CRLF in the synced tree | `crlf_guard` |
| plan or launch env invalid | `ABORT-PLAN`, `ABORT-REHEARSE` |
| too little time left | `ABORT-BUDGET` (§5) |
| binary missing a knob or echo string | `ABORT-SHA` (preflight: `RWM_STORE_PATH_POOL`, `RWM_QUIC_CC`, both controller echoes, `[SUMCAP]`, `[QCC] t=`, `qal=`) |
| binary sha not the registered one | `ABORT-BIN-SHA` |
| engine tree not the manifest's | `ABORT-SUITES` |
| tools tests fail | `ABORT-TOOLS` |
| smoke witness fails | `ABORT-SMOKE` |
| sentinel unwritable, stage non-zero exit, bring-up exhausted | the battery's existing tokens |
| a group not started for time | `TRUNCATED-70a stage=A` / `stage=C`, with the completed group count (a label, not an abort; §5) |

## 10. What each outcome triggers (registered now; nothing here edits the roadmap)

| stage | outcome | goes to |
|---|---|---|
| A | `ROOM-CONFIRMED` | The c8 in-order delay is the store's hole room, and our BBR's extra delay at c8 is the room step: `reg-bbrrs-alone.md` §9.1's confirmation is met for the room mechanism. The fix stays the store law (`store-law-derivation`; owner rulings of 14–20 Nov): a smaller pool constant remains a workaround. Owner: whether §9.5's c8 route (gate-on default) is re-opened on this cause |
| A | `ROOM-REFUTED` | D is not set by the room alone: `rec-defect-full-store-holes` records the refuted accounting with its rows; the R4 − B step needs another mechanism before any fix |
| A | `ROOM-PARTIAL` | Owner with the failed clauses; no fix is built on the missed cells |
| A | `NEEDS-MORE-ROOM` | A pool that reaches the middle room, from the session's own C and F, registered before it runs |
| C | `HONEST` | `store-fix-maxbw-minrtt`: b̂ is a candidate rate input at c2; the same reading at c8 (two legs) before any law uses it, and b̂ exists only under bbr_rs |
| C | `CIRCULAR` | b̂ joins the node's failed candidates under a binding store (the eighth); the node's exits narrow to "a law that needs no rate" or the declared fallback |
| C | `NEITHER`, `CONTROL-MOVED`, `NEEDS-MORE-APPLIMITED-WITNESS` | Owner with the numbers; the close names the instrument that would decide |

The roadmap moves with each result in the same push (`rec-defect-full-store-holes`,
`cc-defect-bbrrs-c8-delay`, `store-fix-maxbw-minrtt`), by the coordinator.

## 11. Owed before VM contact

1. Review of the plan-70 harness diff and of this registration.
2. The host rehearsal steps of §8 passing on the reviewed harness commit.
3. The VM rehearsal 70r passing; its binary sha recorded here as the registered binary.
4. The freeze check before the launch.

## 12. Files

| file | what |
|---|---|
| `reg-c8-store-place/prescore.py`, `prescore.out` | the pre-score on stored rows (§6) |
| `tools/l1/plan70.py`, `tools/l1/s70_score.py`, `tools/l1/test_harness70.py`, `tools/l1/ref70-manifest.sha256` | the plan-70 table, scorer, tests and reference manifest |

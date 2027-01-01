FROZEN 2027-01-01T03:56:08Z, before any row. Kit sha256 8cae1a2647da71e91602540e534ef6d5762356ea75c1f3df2c32b57fff0a1005.

# Registration (FROZEN): the seats of the Realtime held-TCP cost, one VM1 session

Owner decision 2027-01-01: measure the Realtime held-TCP cost before 0.3.0. This is a seat map (`docs/direction.md` step 4
form): it says which seat holds the cost. It scores nothing, merges nothing and proposes no mechanism. One binary, the 0.3.0
candidate, whose dials are set by config only, plus v0.2.0 as the reference. No code change.

## 0. The finding being mapped

The 0.3.0 release soak, Realtime leg (`docs/results/soak-0-3.md`, branch `results-soak-0-3`; data in the evidence archive under
`release/soak-0-3/realtime/`): the held TCP load (iperf3 `--fq-rate 18M`, one flow, S links p0 20 Mbit/s, 20 ms, 0.5 % and
p1 10 Mbit/s, 40 ms, 1 %, no rate, content 600 pps beside it) received **12.6 Mbit/s outside fault windows (70 %)** against
**17.8 (99 %)** on v0.2.0 in the same schedule (`soak-v020-baseline.md`). In the same soak the Auto leg (same binary) held
**17.9 (99 %)**. The largest 30 s mean of the held load over the whole 2 h Realtime leg was 16.8, so the deficit holds between
faults as well as after them.

### What the existing data says, seat by seat (host only, 2027-01-01)

Sources: soak `iperf-sat.log` and `score.txt` for both legs and both binaries; the whole-design proof S1 pack
(`release/triangle-proof/S1.pack.tar.gz`, A = v0.2.0 c7a83ef0, B = main 45d99d94 = the candidate's Rust source, n = 6 per
arm per cell); the change (c) packs `lrt-vm1` and `lrt2-vm1` (A = main 31d6551b, λ = ∞, H = 0; B = λ = 124, H = 0); the
order-hold packs (`ohold-vm2.md`, `ohold-tcp-diag.md`; λ = ∞ both arms). Extractors: `rtt/tools/rows.py` (scratchpad), `summ.py`,
`paths.py` (counters.txt, iperf.json, content.txt). Cross-session subtractions below are bounds, not a split: they compare
different sessions, binaries and rows.

1. **Two components, not one.** The soak's unlimited 120 s TCP row, same rig: Realtime v0.2.0 18.8 → 0.3.0 15.7 Mbit/s
   (−17 %), retransmits 141 → 15 447; Auto 21.6 → 21.9. So 18 Mbit/s is about 96 % of v0.2.0's Realtime capacity on that rig
   and about 115 % of 0.3.0's. The 99 → 70 % is (a) the unlimited capacity down 17 % and (b) the paced flow (12.6) 20 % below
   what the unlimited flow reaches (15.7). n = 1 each.
2. **The rig.** The soak's held sender runs in the client tunnel namespace (local to the TUN: `soak.sh` `nsc iperf3 -c
   $SRV_TUN`), the sender form `brief-common` says misleads (TSQ back-pressure). On the forwarded rig the unlimited
   Realtime D4 at S fell only 16.17 → 15.35 (−5 %, proof RT-S-n, n = 6/6, sd ln 0.011 / 0.032). Local sender against forwarded
   is therefore a candidate seat of component (a).
3. **λ = 124 (give-ups).** Same session, both arms H = 0, λ alone: unlimited D4 at S 15.21 → 15.10 (−0.7 %, lrt1 n = 6); rated
   D4 at S 8.94 → 8.21 (lrt1) and 8.73 → 8.88 (lrt2), pooled Δ ln ≈ −0.03 (n = 12, not resolved against sd 0.03-0.04); rated
   100+50 19.30 → 16.96 (Δ ln −0.13, n = 6). With an outage in the row (O1-S-r, held 18M, rate 14.4): **−0.176** (7.44 → 6.24,
   n = 37), RTOs 0.03 → 6.8 per row, content lost 0.3 → 923 per row: the λ cost at S sits in the dark window, which the soak's
   held figure leaves out (−5 s, +30 s around each fault). The λ arm gives up 700-7300 tunnel seqs per row at S (`[GIVEUP-L]`
   gave_up at the data sender) with no resolved effect on an unlimited or rated flow without an outage. Bound: at S between
   faults, λ's own cost is not shown; with faults it is about −0.18.
4. **H = 0 (reorder).** λ = ∞ both arms, H alone (ohold-vm2): unlimited D4 at S **+0.02** (retransmits 13.6×); 100+50 −0.22
   (VM2) / −0.11 (VM1), with the PAWS cascade proven as its mechanism (timestamps off removes it, `ohold-tcp-diag.md`). The
   H = 0 signature is the same in both lrt arms (it does not come from λ): receiver PAWS discards 0 (v0.2.0) → 170-550 per row,
   sender PAWS-dropped ACKs 0 → 3 500-100 000, recoveries 13-20 → 65-790 (nearly all undone), DSACK 0 → 136-17 000, content
   reorder 0 → 3 100-22 700 per row (soak: 18.2 %). In the cwnd-limited cell at S (rated D4, no standing queue, like the held
   flow) v0.2.0 → 0.3 is Δ ln gp −0.26 (11.05 → 8.53), −0.21 after the 5 % lower R of B; minus λ's pooled −0.03 leaves
   **about −0.17 for the pre-λ changes, H = 0 the one with a witnessed signature** (cross-session; bound, not split).
   `known-limits.md` says the cascade is "not seen on 20+10": true for the unlimited flow (link-limited, a standing queue absorbs
   the cuts, ohold §4). The soak's held flow is neither case: 18 Mbit/s is above 0.3.0's unlimited 15.7 on that rig, yet the
   paced flow got 12.6, 20 % below the unlimited one, so it loses more than the capacity drop explains. No existing row
   measures a paced flow on an H = 0 binary, at S or elsewhere.
5. **The absent rate (queueing).** Not a seat of the soak's deficit: both soak arms ran without a rate. 0.3.0 queues less, not
   more: ping under the held load p50 52 ms (0.3.0) against 124 ms (v0.2.0); inner-TCP RTT in B below A on every S cell (rated
   50 vs 67 ms, unlimited 96 vs 161 ms); client TUN ring drops 1 264 → 0 per row. A set rate adds a seat rather than removing
   one: rated S rows give TCP 0.58 of R (0.3) against 0.72 (v0.2.0), and `rate-pin.md` has each entrance drop at the cap
   starting the same cascade.
6. **The path scheduler.** Share of the client's wire bytes on p1, v0.2.0 against 0.3: unlimited S 0.318 / 0.308, rated S
   0.134 / 0.136, λ alone 0.309 / 0.301: unchanged. Wire bytes per inner payload byte rise 1.63 → 1.77 on the unlimited S row,
   which the inner TCP's own spurious retransmits account for (about 23 000 × 446 B ≈ 4.5 % of the payload). The Auto leg of the
   same soak held 99 %, so code shared by Auto and Realtime (drain threads, per-flow order machinery at Auto's hold) is not the
   seat. Not gauged: placement of the held flow (no Realtime U2 row exists on any H = 0 binary).

Gaps in the existing data: the held flow's `iperf.log` (1 s retransmits and cwnd) was not copied from the soak; the packs'
engine logs were filtered (`[GIVEUP]` per-flow lines and `[C8CONV-S]` are gone); no held-row (U1/U2) Realtime measurement on
an H = 0 binary. The `genuine` column (retx − DSACK − PAWS) is not a loss count (it goes negative on O1 A), `gave_up` counts
tunnel seqs judged, not inner segments lost, and the content row's loss rate does not scale to the inner TCP.

So the existing data bounds the seats but does not apportion the 29 points. This session does that on the held row itself.

## 1. Arms

One candidate binary with its two dials moved by config only (the dials' own escape, ADR-0098 / ADR-0097; both keys take
`inf`, the ohold Binf config file proved `order_hold_s = inf` is read and identical to main, `ohold-tcp-diag.md` VM1 table),
plus v0.2.0.

| arm | binary | config file (both engines, `--config`) | λ, H at Realtime |
|---|---|---|---|
| **V** | v0.2.0 `abd0f670`, sha256 c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e | none | v0.2.0's machine |
| **M** | 0.3.0 candidate `df7ca01e`, sha256 1e9e5c273ac2502ff52d14673edee977f01289eec2b1cae9e55c8375a2cdd4a7 | none | 124, 0 |
| **L** | same as M | `delivery_price = inf` | ∞, 0 |
| **H** | same as M | `order_hold_s = inf` | 124, ∞ |
| **LH** | same as M | both lines | ∞, ∞ |

Build on VM1 from `git archive` tars (tar sha256 checked on both ends), **from the crate directory** `raptorpath/`, `cargo
build --release --locked`, fresh target dirs (`soak030/repro.md`: the workspace root gives other bytes). If either binary sha
differs from the table, no row runs. `--hint realtime` on every arm.

LH is not v0.2.0: it differs by everything else 0.2 → 0.3 changed (per-flow order scope, drain threads, protocol 14). LH − V
is a **residual**, reported as such, not a seat.

## 2. Cells and rig

Rig: `tools/soak/intake_rows.sh` on current main (forwarded sender, third namespace; 120 s rows; `--diag 1` on every arm, as the
proof and lrt rows ran, so the witness lines exist; logs not filtered), `--hint realtime`, default S links (p0 20mbit/20ms/0.5 %,
p1 10mbit/40ms/1 %), no `--rate-limit`, `--content-udp 600` (the soak's content row), `--config FILE` for L, H, LH.

| cell | row | why | arms | n per arm |
|---|---|---|---|---|
| **U2** | held 18 Mbit/s (`--fq-rate`), both paths | the soak's held load without faults | V, M, L, H, LH | 14 |
| **U1** | held 9 Mbit/s, both paths | a paced flow well below both capacities: separates "capacity fell" from "a paced flow gets cut" | V, M | 6 (reported) |

No rate cell: a rate cannot remove a seat of the soak's deficit (neither soak arm had one), and at S the calibrated R (14.4-15.4
Mbit/s) is below the 18 Mbit/s hold, so a rated U2 caps the flow and reads the entrance-drop cascade of `rate-pin.md`, a
different seat. Queueing is gauged in every arm instead (section 4).

Fault rows are not run: the soak's figure leaves the fault windows out, and λ's outage cost is already measured (O1-S-r, −0.176,
n = 37).

## 3. n and bands

Registered null sd of ln goodput: **0.0496, df 25**, the pooled within-arm sd of the VM1 H = 0-era Realtime S rows with a
cwnd-limited inner TCP (rated D4: proof B 0.0824, lrt1 A 0.0317 and B 0.0438, lrt2 A 0.0371 and B 0.0347, df 5 each). Provenance:
VM1, S links, Realtime, content 600, H = 0 binaries, the flow below the link (rate-held), the nearest existing rows to a paced
held flow; they are D4 rows with an entrance rate, not U2 rows, so the **wider-of rule** applies: each contrast's band uses
max(registered sd_up, the session's own pooled within-arm sd). The only U2 Realtime spread (VM2, pre-H = 0, sd 0.034-0.042) is
the source mismatch that invalidated lrt S1's bands and is not used. The v0.2.0 U2 spread on VM1 is not known; V's own spread
enters through the wider-of rule.

sd_up = 0.0496 · √(25 / χ²₀.₀₅(25) = 14.61) = **0.0649**. Band of a contrast X − Y at n per arm: t(2n − 2) · sd · √(2/n).

Margin: the goodput rail ln 0.95 = **0.0513** (declared rail, `brief-common`). n is the smallest with band ≤ margin: n = 14,
t(26) 2.056 · 0.0649 · √(2/14) = **0.0504** (n = 13 gives 0.0525). Floor 6 for the reported U1 cell (band 2.228 · 0.0649 ·
√(1/3) = 0.0835).

n is fixed: no re-estimate, no top-ups. A contrast whose band at the rows witnessed exceeds the margin is read UNRESOLVED.
There is no early stage: a clause at n = 2 (band about 0.28) would be finer than its band (`direction.md`), so all five arms
run to n = 14 and reproduction is read from M − V at n = 14.

## 4. Gauges (every row; the rig records all of them)

| seat | gauge | source |
|---|---|---|
| the cost | inner-TCP goodput, ln (`end.sum_received`) | iperf.json |
| λ (give-ups) | seqs given up at the data sender, per-flow packets given up and passed; content lost and σ; inner RTOs | client.log `[GIVEUP-L]`, `[GIVEUP]`; content.txt; counters.txt TcpExtTCPTimeouts |
| H (reorder seen by TCP) | content reorder; receiver TcpExtPAWSEstab (data discarded), TCPOFOQueue; sender PAWSEstab, TCPSACKReorder, TCPTSReorder, DSACKRecvSegs, TCPSackRecovery, Full/PartialUndo, RetransSegs; deep collapses per row (1 Hz snd_cwnd below 0.3 × its 5 s max, the `ohold-tcp-diag.md` rule) | content.txt; counters.txt (rp-sa, rp-ca); iperf.json intervals |
| queue (no rate) | iperf mean RTT against ss minrtt; ping p50 under the load; client rpath0 TX dropped | iperf.json, ss.txt, ping.txt, counters.txt |
| scheduler | share of the client's wire bytes on p1 (rpc1 / (rpc0 + rpc1) TX bytes); wire bytes per payload byte | counters.txt (rp-c) |

Kept in the pack: full client and server logs (no tag filter), counters.txt, iperf.json, ss.txt, ping.txt, content.txt,
meta.txt, witness.

## 5. Witnesses (per row; a row failing its witness is VOID, logged, not re-run, not scored)

- W-bin: ARM file sha equals section 1's for the arm.
- W-dial: M and H print `[DPRICE] lambda=124`; L and LH print `lambda=inf`; M and L print `[ORDER] hold_s=0`; H and LH print
  `hold_s=inf`; both engines. V prints neither (v0.2.0).
- W-act: M and H have gave_up > 0 in `[GIVEUP-L]`; L and LH have no `[GIVEUP-L]` line with gave_up > 0. M and L have content
  reorder > 0; H, LH and V have content reorder 0.
- W-row: iperf.json complete (120 s), content gate as the proof's (`recv_reason=marker`, margin ≥ 4 s), `--fq-rate` in meta.

## 6. Kit, smoke, order, time

- **Kit changes (done before the freeze, see section 10; host-side tools only, no engine code). As drafted, they were:** a five-arm driver (the `lrt-kit` driver runs
  A/B only) that passes `--config` per arm; and a per-arm witness: `tools/soak/row_witness.py` arm B expects `[ORDER] hold_s=0`
  and `[DPRICE] lambda=X` at Realtime, so H and LH rows would VOID as it stands. It needs the arm's expected (λ, H) as inputs
  (e.g. `--lambda-rt X --hold-rt Y`), everything else (sha, hint, gate, diag, brake, wire 12/14) unchanged. Both are stub-run on
  the host before the freeze; the stub run is cited in the frozen text.
- **Smoke, before any scored row:** one 120 s U2 row per arm (5 rows, about 15 min, unscored). No row at λ = 124 with H = ∞ has
  run before. A smoke row whose witness fails stops the session before the scored rows (`RIG-BROKEN`, reported, nothing scored);
  the arm is not dropped silently.
- Order: arms rotate per pass, pass p starting at arm (p − 1) mod 5 of (V, M, L, H, LH) on U2; U1 passes (V, M alternating
  first) run after the U2 passes. U1 is the first thing cut by the time stop.
- Rows: U2 70 + U1 12 = 82 scored rows + 5 smoke = 87 rows at 178 s (the lrt rows' measured time, content 600 and diag 1
  alike) = 15 490 s, plus builds about 900 s: **about 4.6 h**; at the time stop U1 is cut first (U2 alone: 75 rows, 4.0 h). Driver hard stop 16 000 s (a pass that cannot finish before it is not started,
  `TIME-STOP`); session under `timeout 17400` on VM1. Never shortened or lengthened.
- Chaining: the launcher waits for the running leak test's `CHAIN-DONE` in its chain.log plus no raptorpath, no rp-* netns, no
  lock (`brief-common`). VM idle afterwards.

## 7. Reading (seat map; no verdict, no merge)

Contrasts on U2, Δ ln gp with band (section 3), each with its gauges:

| contrast | the seat it reads | reading |
|---|---|---|
| M − V | the cost on this rig (reproduction) | reproduced if Δ + band < 0; not reproduced if the point is inside the rail (\|Δ\| < 0.0513) with band ≤ margin; else UNRESOLVED |
| L − M | λ = 124 | seat shown if Δ − band > 0; bounded if the point is inside the rail (\|Δ\| < 0.0513) and band ≤ 0.0513; else UNRESOLVED |
| H − M | H = 0 | same rule |
| LH − M | both dials together | same rule; the interaction (LH − H) − (L − M) is reported |
| LH − V | residual: everything else between v0.2.0 and the candidate at these dials | same rule, reported as a residual, not located |

Each arm's share of the cost, (X − M) / (V − M), is reported only when M − V is reproduced, as a point with the two contrasts'
bands beside it (no ratio interval is claimed).

If M − V is not reproduced, the outcome is **"the seat is in what the soak has and the row lacks: the local sender, the faults,
the short flows beside it (716 × 1 MiB) or the 2 h run"**, to be split by its own registration; the dial contrasts are then
reported, not read as seats of the soak's cost. The queue and scheduler gauges are compared across
all five arms; a seat there is reported only if its gauge moves with the goodput (no mechanism is inferred from a residual).
U1: M − V reported; M at or above 0.95 × V means the U2 loss needs a load near capacity; M below beyond band means the paced flow
loses below capacity too.

## 8. Predictions (registered, from section 0)

| item | prediction | from |
|---|---|---|
| V on U2 | 17.0-18.0 Mbit/s (95-100 % of 18) | soak baseline 17.8; VM2 Realtime U2 17.0 (pre-H = 0) |
| M on U2 | 11.5-15.5 Mbit/s | soak 12.6 (local sender); B's unlimited D4 at S 15.35 on this rig (a reference, not a ceiling: on VM2 the held U2 ran above D4, 17.0 vs 16.1) |
| M − V | −0.20, interval [−0.40, −0.05]: reproduced | soak −0.35; rated S cell −0.21 after R; forwarded unlimited only −0.05 |
| L − M | +0.02, [−0.03, +0.05]: bounded | lrt λ alone at S without an outage (−0.007 unlimited, −0.03 rated) |
| H − M | +0.10, [0, +0.25]: shown or UNRESOLVED | two sources disagree: rated S remainder about −0.17 (where entrance drops start the cascade) against H alone unlimited at S +0.02 (ohold-vm2); U2 sits above M's forwarded unlimited 15.35, nearer the unlimited case |
| LH − V | within ±0.0513 (residual bounded) | Auto leg 99 %, scheduler shares unchanged |
| gauges M | PAWS rcv 150-550 per row, recoveries 60-800, content reorder 3 000-23 000, gave_up 700-7 300 seqs; H arm PAWS 0, reorder 0; L arm gave_up 0 | proof and lrt S rows |
| queue | M's RTT over minrtt and ping p50 at or below V's; client ring drops M ≈ 0 | soak ping 52 vs 124 ms; proof S rows |
| scheduler | p1 byte share equal across arms within 0.02 | proof and lrt S rows |
| U1 | M − V in [−0.10, 0] | none direct; reported |

A prediction missed is reported as missed; the design is not changed after the freeze.

## 9. Not in this session

TCP timestamps off (splits H's cost into PAWS and plain reordering, `ohold-tcp-diag.md` Bn arm), the local-sender rig, fault
rows, 100+50 links, a rate. Each is its own session if this map names its seat.

## 10. Freeze addendum: the kit as built, the written rules, the pinned readings

This section replaces section 6's "Kit changes owed". It changes no design choice of sections 0-9 (arms, cells, n, bands, gauges, witnesses,
predictions); it writes down the rules the kit executes, and pins the places where section 7 overlaps itself.

**Kit.** `release/rttcp-kit/` (scratchpad kit; the frozen kit is in the evidence archive) on the host, copied to `~/rttcp` on VM1: `arms.tbl` (the one arm table every part reads), `cfg/{L,H,LH}.toml`
(`delivery_price = inf`; `order_hold_s = inf`; both), `build.sh`, `driver.sh`, `chain.sh`, `launcher.sh`, `waiter.sh`, `pack.sh`, `row_witness.py`,
`rowcheck.py`, `rttlib.py`, `rttscore.py`, `test_rttscore.py`. kit.list sha256 (the kit sha): **8cae1a2647da71e91602540e534ef6d5762356ea75c1f3df2c32b57fff0a1005**. Rig: `tools/soak` of main 370c345f
(`rig.tar` sha256 347f5696b1632d2c...; `intake_rows.sh` with `--config`, `--content-udp`, forwarded sender). Tars: V.tar = `git archive v0.2.0` (c2c36bc9b68755a7...),
M.tar = `git archive df7ca01e` (857eeb2b7e7722a9..., the soak030/repro.md tar).

**Builds (in the session, after the leak test: nothing is built on VM1 while it runs).** M: `cd raptorpath && CARGO_TARGET_DIR=<fresh> cargo build
--release --locked` must give 1e9e5c27...a7. V: the recipe that gave c7a83ef0 in the whole-design proof (workspace root, `-p raptorpath --bin
raptorpath`) is tried first, then the crate-dir recipes; the first whose binary equals c7a83ef0...b072e is kept and named in build.out (the
brief's crate-dir recipe was not verified for v0.2.0 and cannot be tested before the leak test ends). No sha match, no row: BUILD-FAIL, CHAIN-DONE.

**Witness.** `row_witness.py` is the repo file at 370c345f plus `--hold-rt` (default 0; `inf` accepted) for arm B; V runs as arm A (wire 12),
M, L, H, LH as arm B (wire 14) with `--lambda-rt` and `--hold-rt` from arms.tbl (M 124/0, L inf/0, H 124/inf, LH inf/inf). `rowcheck.py` adds
W-dial's config half (meta `config=` is the arm's file), W-act (client `[GIVEUP-L]` gave_up summed > 0 at finite lambda, 0 at lambda = inf; content
reorder > 0 at H = 0, 0 at H = inf and at V), W-row (iperf.json without error, 120 one-second intervals, meta: realtime, diag 1, no rate limit, the S
links, 120 s, `rate=` 18M at U2 and 9M at U1) and the gauge check: every gauge of section 4 readable from the row's files. A row that fails either is
VOID: logged, not re-run, not scored.

**Rules the driver executes.** One session: build, five smoke rows (one U2 row per arm, unscored, same witness and checks), then the scored rows.
- Smoke: all five run; any VOID stops the session before a scored row (`RIG-BROKEN`, reported, nothing scored; the arm is named, not dropped).
- U2 pass p (p = 1..14): one row per arm, the arm order being the cyclic rotation of (V M L H LH) that starts at arm index (p - 1) mod 5. U1 passes
  q = 1..6, after every U2 pass: (V M) for odd q, (M V) for even q. U2 70 + U1 12 scored rows plus 5 smoke = 87 rows.
- Time: the driver's hard stop is 16000 s from its start (smoke included); a pass that cannot finish before it (rows x 178 s) is not started and
  nothing after it starts, so U1 is cut first; `TIME-STOP` is logged. The build (timeout 3600 s) and the driver share one 17400 s budget from the
  chain's start; the driver gets what is left. The waiter stops a hung session at 18000 s. CHAIN-DONE is the last line on every path.
- Not in the driver, on purpose: a two-VOID stop (its count has no provenance here; a systematic defect shows in the smoke rows, which run every arm
  through the same witness before any scored row). The 400 s per-row timeout and the 5 s gap between rows are the lrt and proof kits', inherited;
  they decide no outcome (the timeout only binds on a hung row, which is VOID by its exit code).
- Constants from this registration: 178 s per row and 16000 s (section 6), 14 and 6 (section 3), 120 s and 600 pps (section 2).
- Logs are unfiltered and kept whole per row; the pack is the whole run tree (home path and host name scrubbed in the copy).

**Scorer** (`rttscore.py PACK_DIR`; `test_rttscore.py` pins 0.0649, 0.0504 at n = 14, 0.0525 at n = 13 and 0.0835 at n = 6 and every reading below).
Pinned where section 7 is silent or overlaps (first match in the written order):
1. Overlaps. M - V reads REPRODUCED if Delta + band < 0, else NOT REPRODUCED if |Delta| < 0.0513 and band <= 0.0513, else UNRESOLVED; so a point
   such as -0.03 +- 0.02 reads REPRODUCED (first listed). L - M, H - M, LH - M: SEAT SHOWN if Delta - band > 0, else BOUNDED if |Delta| < 0.0513 and
   band <= 0.0513, else UNRESOLVED (+0.03 +- 0.02 reads SEAT SHOWN). A dial contrast below zero beyond its band is not a reading of section 7: it reads
   BOUNDED or UNRESOLVED by the same rule and the scorer prints "removing the dial lowers goodput beyond band" beside it.
2. The sentence of section 3 "a band above the margin reads UNRESOLVED" is applied as the `band <= 0.0513` clause of BOUNDED / NOT REPRODUCED, as
   section 7 writes them; REPRODUCED and SEAT SHOWN need only their own inequality, which already contains the band.
3. LH - V (a residual, section 7 "same rule"): RESIDUAL COST SHOWN if Delta + band < 0 (LH below V beyond band), else BOUNDED if |Delta| < 0.0513
   and band <= 0.0513, else UNRESOLVED. The sign is flipped against the dial rule because a residual is a cost that remains.
4. sd of every band: max(0.0649, the pooled within-arm sd of ln goodput over all five U2 arms' witnessed rows), one value per session (the wider-of
   rule of section 3 read session-wide).
5. Unequal witnessed n (VOID rows): band = t(nX + nY - 2) x sd x sqrt(1/nX + 1/nY), the registered form at equal n; the interaction
   (LH - H) - (L - M) uses t(sum n - 4) x sd x sqrt(sum 1/n). Reported, not read.
6. Shares (X - M) / (V - M) are printed only when M - V reads REPRODUCED. Otherwise the scorer prints the section 7 outcome sentence.
7. U1 (reported): Delta = M - V; "M at or above 0.95 x V" if Delta >= ln 0.95, else "M below V beyond band" if Delta + band < 0, else UNRESOLVED; the
   band is the same wider-of form at n per arm (0.0835 at n = 6).
8. Queue and scheduler gauges are printed per arm with their Spearman rank correlation against the arms' goodput; no threshold is applied (a seat
   there is named by the reader if its gauge moves with the goodput). The section 8 predictions are checked mechanically and each is printed met or
   MISSED; "client ring drops about 0" is checked as a mean below 1 per row.

**Dry run** (host, stubbed rows, the kit's real scripts; the V020_SHA constant of the dry copy of row_witness.py is the fake V binary's hash):
- main: build (stub cargo; the workspace-root recipe's other bytes for V rejected, crate-dir recipe kept), 5 smoke + 70 U2 + 12 U1 rows at the registered constants, every row of every arm (H and LH included) WITNESS and CHECK-OK; pass order asserted against the rotation rule; pack; scorer reads M - V REPRODUCED, L - M BOUNDED, H - M and LH - M SEAT SHOWN, LH - V BOUNDED on the stub model (whose lambda and H come from the config file handed in, never the arm name). PASS.
- faults (each its own session): config ignored by H, gauge missing at LH, wrong binary hash at M, content reorder at V, intake failure at L, H.toml holding L's content: each smoke fault gives RIG-BROKEN, exactly the faulted arm VOID, zero scored rows, CHAIN-DONE last. Scored-row faults (wrong hash, reorder at H, config ignored at LH, short iperf at V): exactly those four rows VOID, none re-run, 82 scored rows attempted, scorer lists them. PASS.
- time stop at the registered constants (fake clock, 178 s per row): HARDS 14000 gives U2 whole and U1 cut after its first pass; 10000 gives U2 cut at a pass boundary (50 rows), U1 not run. PASS.
- build gates: tar mismatch, M hash mismatch, no V recipe matching (all three tried), cargo failure: BUILD-FAIL, no row, CHAIN-DONE last. PASS.
- launcher: waits for an unfinished predecessor (absolute dir), for a busy VM, starts on CHAIN-DONE, on a gone dir, on a stale chain.log. PASS.
- test_rttscore.py: 0.0649, 0.0504, 0.0525, 0.0835 and the readings at the overlaps. PASS.

**Smoke and start.** The smoke rows are the first five rows of the session. The launcher is armed on VM1 keyed on the leak test's
`/tmp/leak030/chain.log` holding CHAIN-DONE (or its dir gone, or its chain.log older than 18000 s) plus an idle VM (no raptorpath, intake_rows,
soak.sh, driver or chain script, rp-* netns or lock). Expected: about 4.6 h from the start (build about 15 min, 87 rows at 178 s).

## 11. Addendum 2027-01-01: witness fix before any scored row (no scored row existed)

Session S1 (kit sha 8cae1a26...) stopped at its smoke gate: `RIG-BROKEN 1 of 5 smoke rows VOID; nothing scored`. V, M, L and LH were CHECK-OK; H (config
`order_hold_s = inf`, lambda 124) read `CHECK-FAIL W-act content reorder=3, want 0 at H=inf`. The failure is in the check, not in the engine or the rig:
at a finite lambda a packet the engine gave up on that arrives late is still delivered, so content reorder can be above 0 at H = inf; the premise
"reorder 0 at H = inf" holds only where nothing is given up, that is at lambda = inf. The smoke row itself is clean: the witness read
`[ORDER] hold_s=inf` and `[DPRICE] lambda=124` in both logs (WITNESS), gave_up 849 (so lambda acts), reorder 3 (so the hold is nearly total), rcv PAWS 0.

What changed (no design choice of sections 0-9, no arm, cell, n, band, gauge or prediction): `arms.tbl` REORDER column is `pos` (M, L: checked > 0), `zero`
(LH only: checked == 0, because LH is the only arm that gives nothing up and releases nothing early) or `report` (H and V: printed, not gated); `rowcheck.py`
skips the reorder check for `report`. That the hold is active at H is asserted where it already was, by `row_witness.py` per arm from the same table
(`[ORDER] hold_s` = the arm's H and `[DPRICE] lambda` = the arm's lambda, in both logs, else VOID). V's reorder check is dropped with H's on the
owner's instruction to keep reorder == 0 as a check for LH only; V's reorder is reported. The dry-run stub now reads reorder 3 at H (finite lambda, H = inf)
and 0 only at LH and V; its reorder fault is injected at LH (smoke) and at LH pass 5 (scored) in place of V and H. Nothing else in the kit changed.
The section 8 prediction "H arm: rcv PAWS 0 and reorder 0" is unchanged and stays a printed prediction (the scorer will print MISSED on the reorder half
if H reads above 0, as the smoke row did at 3); it was never a gate.

Checked on the real S1 smoke rows (copies; `rttcp-s1\real\`): the fixed `row_witness.py` and `rowcheck.py` over all five: V, M, L, H, LH each WITNESS and
CHECK-OK, H included (hold_s=inf, lambda=124 in both logs; reorder 3 reported). Host dry run of the fixed kit: main (5 smoke + 70 U2 + 12 U1 stub rows, all WITNESS and CHECK-OK, H included) PASS; faults (7 sessions, the reorder fault now injected at LH) PASS; timestop (2) PASS; build gates (4) PASS; launcher (6 checks) PASS. `test_rttscore.py`: OK.

Session S2 replaces S1 (same tars, same registered binaries V c7a83ef0 and M 1e9e5c27, rebuilt and sha-checked by `build.sh`; S1's dir deleted after its pack
was copied to the host, sha verified). Kit sha256 (kit.list) of the fixed kit: **578c5387828b78e2eaa9b6db941a492841f88f00ebffc8ba56dc31a207d8f2ab**. Kit files changed: arms.tbl, rowcheck.py (and the host-only dry/ files).

FROZEN (with addendum section 11) 2027-01-01T14:51:06Z, before any scored row. sha256 of this file above this line: f4f27a3c6222308fffaf172d8bc7580e63d628faaf471c90b3be065153576511; kit sha256 (kit.list): 578c5387828b78e2eaa9b6db941a492841f88f00ebffc8ba56dc31a207d8f2ab

# Registration: VM proof for `tun-ring-stage-bound` (VM1)

Written before any scored VM row; it does not change after the first scored row (later notes go in a marked addendum).
Owner decisions 2026-12-23: the ring raise no longer waits for an automatic rate; the delay rail follows δ (`delay-rail.md`).
Source of the predictions: `ring-rl.md` (with a rate), `tput-diagnosis.md` §2 (without a rate), `cap-ring.md` (rates, noise floor).
One change: main against main + the ring.

## 1. Arms

- **M** = github main `e0ec518d` (the branch's base). TUN ring = Linux default 500.
- **B** = branch `tun-ring-stage-bound` (2 commits on `e0ec518d`: paper §6.9 row `L_ring = L_stage`; `tun/linux`: write
  `/sys/class/net/<dev>/tx_queue_len` = `entrance::LIMIT_PKTS` (4 096) at creation, log the read-back). Nothing else.
- Both built on VM1 from `git archive` trees, `--release --locked`, fresh target dirs; sha256 recorded.
  `RWM_DIAG=1` (rig `--diag 1`) on both; no other `RWM_*`; ρ = 1. **Neither arm passes `--tun-txqlen`.**
- **Arm witness and executes (MD rule 1), per cell:** the `qlen` of `rpath0` in both tunnel namespaces, read from
  `counters.txt` (`ip -s -s link` per namespace, already written by the rig; confirm in the smoke that it prints qlen,
  else add one read-only `ip link show rpath0` line to the driver): M must read 500 and 500, B 4096 and 4096, else the
  cell is VOID and the session stops; plus `meta.txt` `bin_sha256`, and B's log line `TUN ring set to the flow stage
  bound tx_queue_len=4096` on both ends.

## 2. Rig, rows, sessions

Rig: github main's `tools/soak/intake_rows.sh` (forwarded sender, `counters.txt` per cell), driver = `ring-rl-vm1/scripts/driver.sh`
adapted (arms M/B instead of MR/RR/CRR, rate column per cell, CRLF stripped, aborts on an unknown arm, link, hint
or rate). Rows **D4 + D4P** per cell, **75 s** each (the length of the n = 2 anchors the predictions come from).
Links: **H** = p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %; **S** = 20+10, same delays and losses (soak defaults).
Presets auto / bulk / realtime. Rate column (`--rate-limit`, total Mbit/s; the ring-rl method R = 0.95 × the preset's
CR goodput at that link in `cap-ring.md`):

| link | auto | bulk | realtime |
|---|---|---|---|
| H | 88 | 92 | 70.6 (ring-rl's values) |
| S | 20.6 | 21.4 | 17.2 (0.95 × 21.7 / 22.5 / 18.1) |

Caveat carried from ring-rl: with these rates goodput reached only 0.72-0.88 × R at H; the rate is a fixed input, the
same in both arms, so the comparison stays one change.

Cells: 2 links × 3 presets × {no rate, rate} × 2 arms × n = 6 = **144 cells** (288 rows). ring-rl ran 18 cells in 1.3 h
(4.3 min per cell at 75 s), so **≈ 10.4 h of VM time**, split into four sessions of 36 cells (≈ 2.6 h each, on-VM
`timeout 17000`, one waiter, one session at a time). Each session is one complete mirrored block, so it scores alone:

| session | block | why this order |
|---|---|---|
| s1 | H, rate | the decision cell of the owner's question (ring-rl's n = 2 data) |
| s2 | H, no rate | the release default (no `--rate-limit`) at a fast link |
| s3 | S, no rate | the soak link, release default; Realtime regression check |
| s4 | S, rate | no n = 2 anchor (weak prediction) |

Within a block: 6 passes; in each pass the three presets in rotated order (pass k starts at preset k mod 3), and per
preset M and B back to back, M first on odd passes, B first on even (ABBA). A 40 s unscored smoke (one B cell, H auto,
rate) precedes s1 to check the witness line and the parsers; deleted, not scored.

## 3. Scoring

Per cell (link × preset × rate) over the 6 passes, paired by pass:
- g = mean D4 goodput B / M; d = mean D4 ping p50 B / M (the predictions' statistic; the paper's d is the in-order delay
  row mean, owner item 11, printed beside it from `[DIAG]`); D4P echo p50 (udp/tcp) printed as a second delay readout.
- u = ln g − δ·ln d at the preset's δ (auto 0.5, bulk 0.005, realtime 50); dU per pass = u_B − u_M.
- **Rails (the δ-rail of `delay-rail.md`, form A):** g ≥ 0.95 and d ≤ d_max(δ) = 1.128 · (1/0.95)^(1/δ), i.e.
  **realtime 1.129, auto 1.25, bulk 32 200** (no practical delay rail at Bulk). A broken rail = **TRADE** (owner).
  For reference, every cell also prints the verdict under the old constant rail (d ≤ 1.25 at every δ) and under form B
  (d_max(10·δ): 1.129 / 1.140 / 3.15).
- Noise bands and row classes exactly as `reg-cap-j2.md` §3 (g band 0.98-1.02 on S, 0.96-1.04 on H; d band 0.95-1.05;
  DOMINATES / WINS / LOSES / SAME by the ≥ 5/6 sign rule on dU). Printed beside each class, not deciding: the paper's
  paired test (exact two-sided Wilcoxon over the 6 dU_j, p ≤ 0.05 needs 6/6 agreeing) at δ/10, δ, 10·δ and its
  `offbulk-v3` class.
- Preset verdict (per link × rate) as `reg-cap-j2.md` §3. SAME / WINS / DOMINATES merge-class; TRADE and LOSES go to the owner.
- **Executes** (a failing cell is VOID and withholds its verdict): the qlen witness (M 500, B 4096, both ends) and
  M's ring drops (client `rpath0` TX dropped, `counters.txt`) > 0 on every H cell (the defect present, else the cell
  cannot show the change). B's ring drops are a prediction (section 4), not a witness. Gauges printed per cell: ring drops, `[ENTR]`
  drop / ovf, inner retransmits (sender netns `nstat` RetransSegs), intake and entrance sojourn p50/p99, hand_bind.

## 4. Predictions (n = 2 anchors) and falsifiers

Mechanism: M's ring drops > 0 (H: 210-1 874 per row in ring-rl / cap-ring; S: 106-933 in cap-ring without a rate);
inner retransmits on M ≈ ring drops, on B ≈ `[ENTR]` drop + ovf + B's ring drops. B's ring drops are 0 where an anchor
shows it: H with a rate (all presets, ring-rl RR 0), H realtime without a rate (Q4 0), S without a rate (QA 0); S with
a rate has no anchor (0 expected). **H auto and bulk without a rate: B ring drops > 0 with `[ENTR]` ovf > 0** (Q4: 686
and 526 ring drops, once the intake backs up to its 4 096 bound behind the quinn window: the same tail one queue back).
**Falsifier F0:** B ring drops > 0 on any cell while that cell's `[ENTR]` ovf = 0 (the ring tail-drops before the
stage is full: the change does not do what §6.9 says).

| cell | anchor (n = 2) | g × | d × | dU at δ | class predicted (new rail) | old rail |
|---|---|---|---|---|---|---|
| H auto rate | ring-rl MR→RR | 1.06 (noise ±7 %) | 1.01 | +0.05 | SAME (both inside H bands is likely) | SAME |
| H bulk rate | ring-rl | 1.69 (44→75) | 1.32 (80→106) | +0.52 | **WINS** (g up, d up beyond bands) | TRADE (d > 1.25) |
| H realtime rate | ring-rl | 1.58 (32→51) | 1.04 (61→64) | −1.55 | **SAME** (d inside the 0.95-1.05 band). By d at g 1.58: DOMINATES below 1.009 (U's break-even g^(1/50)), SAME 1.009-1.05, LOSES 1.05-1.129, TRADE above | same up to 1.25 |
| H auto no rate | tput-diag ML→Q4 | 0.99 | 3.5 (85→298) | −0.64 | TRADE (d > 1.25) | TRADE |
| H bulk no rate | tput-diag | 1.82 (46→83) | 3.5 (79→280) | +0.60 | **WINS** | TRADE |
| H realtime no rate | tput-diag | 2.40 (29→71) | 1.65 (60→99) | −24 | TRADE (d > 1.129) | TRADE |
| S auto no rate | tput-diag MA→QA | 1.07 | 0.77 | +0.20 | DOMINATES | DOMINATES |
| S bulk no rate | tput-diag | 1.12 | 1.17 | +0.12 | WINS | WINS |
| S realtime no rate | tput-diag | 1.05 | 1.87 (108→202) | −31 | TRADE (d > 1.129) | TRADE |
| S, rate (all presets) | none | ≥ 0.95 | ≤ 1.25 auto, ≤ 1.129 realtime | ? | weak, no anchor: SAME or WINS (the rate sits at ≈ main's goodput, so there is little surplus to queue; the ring still sees the inner flow's bursts, which the rate stage behind it does not smooth, so B should remove M's ring drops) | |

Registered prediction, in one sentence: **with a rate set, ring 4096 is SAME at Auto, WINS at Bulk (a TRADE under the
old rail) and SAME at Realtime on H; without a rate it is a TRADE at Auto and Realtime on H and at Realtime on
S, a WIN at Bulk on both links, DOMINATES at Auto on S.**

Falsifiers (the anchor is wrong, reported as a miss):
- F1: H bulk rate g < 1.40 or d > 1.60.
- F2: H realtime rate g < 1.30, or d > 1.05 (LOSES or a rail break, which the anchor did not show). This cell turns on
  under 1 % of ping (break-even 1.009, inside the delay band); at n = 2 its δ* was 11.4 against the named 50: whether
  Realtime's named point prices this right is an owner item, not this session's.
- F3: H auto rate g < 0.95 or d > 1.10.
- F4: any S no-rate cell with g < 0.95; S realtime no-rate d < 1.25 (the doubling did not reproduce).
- F5: any S rate cell breaking a rail.

What this session cannot decide: the ring raise is not a bug-fix branch (it moves which queue signals and where the
delay sits, `tput-diagnosis.md` §3 "Class"); its merge is the owner's on these verdicts, presets with a TRADE included.

## 5. Housekeeping

Data under `evidence\release\reg-ring-vm1\{s1..s4}`, scrubbed, `cells.tsv`, `agg.txt`,
scripts. VM1 idle after each session (no raptorpath, no rp-* netns, no lock); build dirs deleted at the end.

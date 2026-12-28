DRAFT rev 2, NOT FROZEN, NOT LAUNCHED (2026-12-28; rev 1 2026-12-27). Roadmap `meas-triangle-proof`. The coordinator freezes it before the first scored row; later notes go in a marked addendum. Values marked ADDENDUM are filled by the rule given, before the freeze or between sessions. **One owner value is open (§0); the freeze records the answer.**

# Registration (draft): the two-prices-and-order-dial machine against v0.2.0

**What this measures.** The success test of the owner's design (`model-delivery-triangle`): the finished machine against the
v0.2.0 release machine at every preset, on rows that carry a download, a paced content stream and a ping at once. It is not a
change under test: each slice merged on its own proof first (criterion 1). This session asks whether the whole is better than
what users have now and where it is not.

**Success criteria (from the node, restated as clauses in §5):** (1) every slice merged on its own proof (per-flow order done; H,
Realtime H = 0 done; λ = ∞ identity done; Realtime λ at the owner's value); (2) Realtime WINS on U with the λ term; Auto and Bulk
SAME or better; no row LOSES or TRADEs; goodput rail 0.95 and d_max(δ) held; the inner-TCP download within its goodput rail at Auto
and Bulk (owner 2026-12-26: "H 0 is not meant to carry tcp usually": at Realtime it is reported, a known limit); the Auto 100+50
no-rate cell carries the owner-accepted delay trade of the TUN drain fix (owner 2026-12-27: reported, not a clause); (3) the ρ < 1
path deleted, paper and ledger rows in place, visualizer gates (`model-viz-three-knobs`) updated, no new deny-list rows; (4) the
4 h soak with an Auto and a Realtime leg (`meas-soak-realtime-leg`, its own session). Then `rel-0-3`.

**What rev 2 changes (learned since rev 1):** the ladder (`ladder.md`) measured both arms at Realtime 100+50 on VM1 and replaces
the v0.2.0 pilot p0 and every Realtime-H placeholder; without a rate that cell is load noise (ln d_mean sd 0.27-0.34, delay tracks
goodput, r = 0.72), with a rate it is tight (sd 0.0016-0.0033, about 22.9 ms) and the inner TCP is pinned near 0.32 of R by the
PAWS cascade (`rate-pin.md`, `rate-pin-vm2.md`); `evidence\release\null-vm1-rt.md`'s 0.0028 was a braked, throughput-starved reading (diag brake,
`rhodel-bisect.md`) and is no longer a source; R gets its unit; the drain fix is merged (a fact, not a condition); the ρ deletion,
the D1 row and `row_witness.py` are merged; the diag brake becomes a per-row witness; VM2 is excluded with reasons (§8); the
Realtime reading is put to the owner (§0).

**Deviation from the node's notes, for the coordinator (who owns `nodes.yaml`):** the notes say "bands from
docs/results/content-null2.md, n per cell from that table" (VM2). This draft uses VM1 and VM1's sources (the ladder, `tdrain`,
`tdseat`, `fo-vm1`), because Realtime delay on VM1 is far tighter with a rate (ladder MR ln d_mean sd 0.0033 against VM2's
0.218 in `content-null2` RT-H and MR's 32.1 ± 7.3 ms on VM2, `rate-pin-vm2.md`), VM2 stalls at Auto and Bulk (§8), and the two
VMs' bands must not be mixed (`evidence\release\null-vm1-rt.md`). VM2 numbers appear below only as placeholders where VM1 has no source; the
session's stage 1 replaces them (§4). The node note wants this deviation recorded.

## 0. The one owner value: is 0.3's Realtime judged with a rate set?

**Proposal (coordinator to put; not decided here): yes.** Realtime is judged with `--rate-limit` set, scored on the content
flow's delay (tight there), the inner TCP reported. The registration specifies both answers; the answer selects which Realtime
cells carry the Realtime clauses C1-C3 (§5). Nothing else changes with it: same arms, rows, witnesses, Auto and Bulk clauses.

| answer | Realtime cells scored on C1-C3 | Realtime cells reported | VM1 hours (§4) |
|---|---|---|---|
| **yes, reading R** (proposed) | RT-H-r, RT-S-r | RT-H-n, RT-S-n, RT-1p | 8.1 to 14.1 h + soak |
| **no, reading N** (the node as written: every Realtime row) | RT-H-n, RT-H-r, RT-S-n, RT-S-r, RT-1p | none | 17.0 to 38.4 h + soak |

The evidence the owner answers on (not a verdict):
- **Use.** The README tells users to set the limit on any link ("set the limit to about 0.95 of" the measured speed), and
  Realtime is "meant for calls, games and live streams; their delay with a limit set stays low". With a rate, the content delay
  resolves at the floor n (ladder VR, MR ln d_mean sd 0.0016, 0.0033): the U band at n = 6 is 0.3, against a predicted ΔU of +22.
- **Without a rate** the delay is set by how much the inner TCP pushes into unrated links (ladder T, M, M0: r = 0.72 between ln
  d_mean and ln goodput, slope 1.33). Its sd needs 77-96 rows per arm for the delay rail (§4), more than one 5 h session, and the
  ladder predicts the cell fails: main against v0.2.0 is +0.238 in ln d_mean (×1.27, beyond the 1.129 rail as a point estimate,
  inside its n = 8 band), ΔU about −12. Under reading N the proof is predicted to TRADE at RT-H-n, and RT-1p is predicted not to
  WIN (§7 P3, P5), so criterion 2 is predicted to fail unless the owner then accepts that trade.
- **What reading R rests on that is not measured:** RT-S-r (Realtime, 20+10, with a rate) has never run on VM1 for either arm;
  its n and its WIN come from stage 1 and P2 (§4, §7). RT-H-r is measured (ladder VR, MR).
- **Inner TCP at Realtime** is reported under both answers (owner 2026-12-26). With a rate it measures the PAWS cascade, not the
  engine (ladder PR, TR, MR identical within band); `rate-pin.md` §7 recommends the same split.
- **Consequence of R, for the coordinator:** 0.3 then makes no no-rate Realtime claim; the README and `known-limits.md` say that
  Realtime's low delay on fast links needs the rate set (the no-rate RT-H numbers are reported in the result).

## 1. Arms and binaries

- **A = v0.2.0** (tag `v0.2.0`, `abd0f670`): tunnel-wide in-order delivery (H = ∞ for every flow, pre-ADR-0096), ρ = 1 at every
  preset (ADR-0090), no λ, no `[ORDER]`, no `[DPRICE]`, kernel TUN ring 500, wire version 12. Built twice on VM1 already (ladder
  arm V, the v0.2.0 baseline soak): sha256 `c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e` (the ladder's
  full hash; the soak write-up quotes the same prefix).
- **B = github main at freeze**, carrying (each merged on its own proof, §6): the ρ < 1 seat deleted (merged, `e6e7e2c6`), the TUN
  drain fix (merged, `11f99d55`), the two host fixes (stale gap walk, tail sweep pace), ADR-0098 change (c) (Realtime's finite λ at
  the owner's value λ_RT, with decision 5's protocol bump or older-peer refusal), and whatever else main carries then.
- Both built on VM1 per RUNBOOK §3 (`--release --locked -p raptorpath --bin raptorpath`, fresh target dir each), sha256 in §9. A's
  build must reproduce the sha above; if it does not, the session stops before the smoke (a different tree or toolchain). Both ends
  of a row run the same arm's binary. No config file and no flag beyond the cell's moves anything: every cell runs the named point
  of its hint. `--version` prints 0.2.0 for both arms, so identity is the sha plus the wire version.
- **Arm witness, every row** (VOID otherwise; not scored, not re-run; a VOID by identity in pass 1 stops the session, a systematic
  defect, as in `reg-ladder.md`). Both arms: `meta.txt` `bin_sha256` = the arm's; both logs' resolved-configuration line carries
  the cell's `protocol_hint`; `[GATES] RWM_DIAG=1` and at least one `[DIAG]` line in the client log; **zero per-entry give-up lines**
  (`[GIVEUP-L] seq=` and `[GIVEUP-NS] seq=` forms, the brake of `rhodel-bisect.md`, 1.1 M lines per row) in either log; in the
  **client log** (where the ladder's witness found them; the server log has no handshake line): `[ENTR]` `seam_mbit` = the cell's R
  at a rate cell and 0 at a no-rate cell, and `handshake complete local_version=V peer_version=V` with the arm's V. Arm A: V = 12; no `[DPRICE]`, `[ORDER]` or `[GIVEUP-L]` line (absent from v0.2.0's source); `window_reliable: true`. Arm B:
  V = main's at freeze (13 today; the bump of change (c) if it bumps); `[DPRICE] lambda=λ_RT` at Realtime and `lambda=inf` at Auto
  and Bulk; `[ORDER] hold_s=0` at Realtime and `hold_s=inf` at Auto and Bulk; no `[SHEDH]`; no `window_reliable` key (refused at
  startup since the ρ deletion); at Realtime at least one `[GIVEUP-L] judged=` line in the client log (the per-second form executes).
  Each log's line count and tag histogram are written to `witness.txt` and reported per arm (ladder: V 6650, M 6972 client lines per
  row; the brake's arms had 1.1 M). A per-row line-count bound is not registered: it would need a constant; the absolute forms
  above, the smoke's tag read and the sim test (§6 M5) carry the diag-brake rule.
- **Row gate** (content-null2 gate, unchanged): `recv_reason=marker`, `recv_margin_s` ≥ 4 s, UdpNoPorts 0, content.txt present.
- **Rate cells, bind (reported, not a witness):** per row the seconds where `[ENTR]` `sig` steps and the `wait` counter rises, and
  the per-second peak `d_mbit` / R, both arms. Not a VOID rule: binding is an outcome of the row, not its setup (`seam_mbit` is the
  setup), and one valid row in `rate-pin-vm2.md` had no such second. The `backlogged` flag is not read (`meas-defect-entr-bind-gauge`).

## 2. Can today's rig drive v0.2.0? Yes, and it has

- **Flags** (`tools/soak/intake_rows.sh`, github main): `run --server --psk-file --bind --tun-name --tun-addr --protocol-hint
  [--rate-limit]`, client `--peer --route`; all in v0.2.0's `RunArgs`/`Cli`; main adds no flag (`order_hold_s`, `delivery_price` are
  config-file keys only). `RWM_DIAG=1` is read by v0.2.0; `--seat` is not used.
- **Done on VM1 since rev 1:** the ladder drove v0.2.0 through this rig (32 rows at Realtime 100+50, none void) and the v0.2.0
  baseline soak ran both legs. The S link, Auto, Bulk and D1 rows have not been driven with v0.2.0: the smoke (§4) covers them.

## 3. Rows and cells (VM1)

- **Row:** **D4** (one inner TCP download, iperf3, forwarded sender) + `--content-udp 600` (200 B paced one-way) + the rig's ping
  (ICMP, 5/s, `ping.txt`), 120 s, `--diag 1`, `--hint` per cell. One row gives all three readings. `--diag 1` because the rate and
  witness gauges need it; the ladder's M0 − M (diag off against on) is inside the band on delay, goodput and ping (band 0.33 in delay,
  RT-H-n only), and no arm logs per entry (§1).
- **Links:** S = `--p0-rate 20mbit --p1-rate 10mbit`; H = `--p0-rate 100mbit --p1-rate 50mbit`; both 20 / 40 ms one-way, loss
  0.5 / 1 % (the soak defaults). **RT-1p:** row D1 (merged: D4 with path 1 dark from before the load) at H's `--p0-rate 100mbit`.
- **Rate:** "n" (no `--rate-limit`: the release default) and "r" (`--rate-limit R`), at both links.
  - **R per arm and cell = 0.95 × that arm's mean iperf goodput (TCP payload, Mbit/s) in the same preset and link without a rate**,
    from that cell's **stage-1** no-rate rows (6 per arm; the same R under both readings, whatever the top-ups), frozen in the
    addendum before the rate cells run. Provenance: the README rule as a user applies
    it ("measure ... set the limit to about 0.95 of" it; iperf is what the user measures), as `reg-ladder.md` applied it per arm.
    Per arm because each machine's user sets the limit from that machine's speed; the ladder ran this way.
  - **Unit, stated:** the limiter counts inner IP bytes; iperf reports payload. Payload / IP is MSS / PMTU of the inner flow: 446 /
    498 = 0.896 at Realtime (`ss`, `rate-pin.md`), 1134 / 1186 = 0.956 at Auto (`ss10-snd.txt` of the Auto rows in
    `tdseat-vm1`, `tdrain-vm1`; Bulk rows there have no `ss` sample, so Bulk's ratio is read from this session's rows). So R is about
    0.85 × the IP-byte speed at Realtime and 0.91 × at Auto. Not corrected (it is what users do; `reg-ladder.md`'s
    "about 0.984" used 1448/1500 and was wrong at Realtime). Each rate row reports goodput / R in payload and, by the row's own
    MSS / PMTU from `ss.txt`, in IP bytes.

| cell | preset | link | rate | why |
|---|---|---|---|---|
| RT-H-n, RT-H-r | Realtime | H | none / R | the Realtime claim on a fast link |
| RT-S-n, RT-S-r | Realtime | S | none / R | standing queues |
| RT-1p | Realtime | H path 0 only (D1) | none | single-path inner TCP (the known-limits "not expected on one path") |
| AU-H-n, AU-H-r, AU-S-n, AU-S-r | Auto | H, S | none / R | SAME or better, inner-TCP rail; AU-H-n carries the accepted trade |
| BU-H-n, BU-H-r, BU-S-n, BU-S-r | Bulk | H, S | none / R | SAME or better, inner-TCP rail |

## 4. n per cell, stages, sessions, VM hours

**n rule** (unchanged from rev 1). Per cell, for each scored clause (§5), the smallest n per arm with
t(2n − 2) · sd_up · √(2/n) ≤ the clause's margin, sd_up the 95 % upper confidence limit of the null sd at its df; n is the largest
over the cell's scored clauses and not below 6 (the 6-vs-6 of `direction.md`'s null bands; n = 3 reported a 1.2 % loss that n = 6
did not reproduce, CLAUDE.md). Margins: goodput rail ln(1/0.95) = 0.0513 (Auto, Bulk); delay rail ln d_max(δ) (Realtime 0.121,
Auto 0.223, Bulk not breakable); ping rail 0.121 (Realtime); a predicted WIN's low end where it is below the rail: RT-S-r when A's
mean content delay d_A exceeds 12.7 / (1 − e^−0.121) = 111 ms (P2's effect ln(d_A / (d_A − 12.7 ms)) then falls below 0.121; the
margin is taken from stage 1's d_A), and RT-S-n's 0.04 under reading N (n 143: not registered as resolvable, so C1 at RT-S-n is
predicted not to WIN, P4).
A reported cell has no clause to resolve and runs at the floor 6 (its no-rate rows set R). Script `evidence\proofreg\nsize_proof.py`.

**Two stages, one re-estimate** (an internal pilot: the n is re-estimated from the session's own within-arm sd, not its effect).
Stage 1: every cell at 6 per arm. Then, per scored cell, n_final = max over its scored clauses of max(n_src, n_own): n_src from the
registered VM1 source below (VM2 placeholders give no n_src: bands do not transfer between VMs, `evidence\release\null-vm1-rt.md`), n_own by the
same rule from the stage-1 pooled sd at its df (10). Top-up rows n_final − 6 per arm, frozen in the addendum before they run. No
third stage. A clause whose band at n_final still exceeds its margin is reported UNRESOLVED (§5), not run longer.
**Blocks (both readings).** A cell whose rows fall in more than one session (a top-up, or reading N's long cells) is analysed with
the session as a block: every cell present in a session runs ABBA inside it, the cell's contrast is the row-weighted mean of its
per-session B − A differences, and its band uses the pooled within-session sd at df = rows − 2 × blocks (arm and block fixed
effects). The ladder's XR − X rows show that rows hours apart drift (VR − V +0.026 in delay, band 0.004), so no contrast compares
arms across sessions.

| cell | binding clause: sd (df), source | n_src | n_final if the session's sd equals the source's |
|---|---|---|---|
| RT-H-n | delay rail: 0.241 (14), ladder V→M own pooled (V 0.0041, M 0.3408); ping 0.186 | 77 | 96 (scored, N) / 6 (reported, R) |
| RT-H-r | delay rail: 0.0026 (10), ladder VR→MR; ping 0.0037 | 6 | 6 |
| RT-S-n, RT-S-r | delay rail: no VM1 source; VM2 tdrain RT-S 0.151 (46) as a placeholder; ping `fo-vm1` R3 0.0444 (10) | — | 6 to 39 (VM2-like noise); 6 for RT-S-n under R |
| RT-1p | no source on one path: stage 1 sizes it | — | 6 to 96 (N) / 6 (R) |
| AU-H-n | goodput rail: 0.0299 (38), tdrain VM1 (delay and U reported, owner) | 6 | 10 |
| AU-H-r | goodput rail: 0.0311 (40), tdseat VM1 (band at n 6: 0.0512 against 0.0513) | 6 | 11 |
| AU-S-n, AU-S-r | delay rail 0.0625 (16), goodput 0.0061 (16), tdrain VM1 (AU-S-r: AU-S-n's as placeholder) | 6 | 6 |
| BU-H-n, BU-H-r | goodput rail: 0.0188 (22) tdrain / 0.0157 (22) tdseat, VM1 | 6 | 6 |
| BU-S-n, BU-S-r | goodput rail: 0.0136 (22), tdrain VM1 (BU-S-r: BU-S-n's as placeholder) | 6 | 6 |

Sources of v0.2.0's own VM1 spread: ladder V and VR only (Realtime H). Elsewhere the A spread is unmeasured; stage 1 measures it.

**VM hours.** Row time 178 s to 205 s: 178 s is the ladder's (64 Realtime-H rows from 14:26:52 to `DRIVER-DONE` 17:36:17,
`driver.log`), 205 s rev 1's (the content-null sessions); D1 rows sleep 20 s more. Smoke 8 rows. Hours below are at 178 / 205 s.
- **Reading R:** all cells at the floor: 156 + 8 = 164 rows = **8.1 / 9.3 h**; with RT-S as noisy as VM2 and the Auto H cells at
  their df-10 n: 240 + 8 = 248 rows = **12.2 / 14.1 h**.
- **Reading N:** 336 + 8 = 344 rows = **17.0 / 19.6 h** (RT-H-n at its ladder sd, 96 per arm; RT-S and RT-1p tight); 666 + 8 = 674
  rows = **33.2 / 38.4 h** (RT-S as VM2, RT-1p as RT-H-n).
- Plus two builds (about 11 min each on VM1, `rate-pin-vm2.md` 653 s on VM2) and the soak (criterion 4: 4 h of legs, 4.2 h on VM1
  for the v0.2.0 baseline), its own session with B's freeze sha.

**Sessions** (VM1 only; ≤ 5 h each: driver row limit 16 000 s, on-VM `timeout 17400`; ABBA within each cell, cell order rotated per
pass; clean = `CHAIN-DONE`, every `rc=0`, `DRIVER-DONE`; VM idle before and after; no row starts within 400 s of the deadline).
1. Builds, smoke (one row per arm at Realtime H none, Auto H none, Bulk S none, D1: unscored, `SMOKE-OK` needs all 8 witnessed and
   gated, and the coordinator reads B's tag histogram: every tag B prints that A does not is checked at its source as a per-tick
   line; a per-entry line stops the proof before any scored row), then stage 1 of the H-link no-rate cells and RT-1p (48 rows).
2. Stage 1 of the S-link no-rate cells (36 rows) and the no-rate top-ups (reading R: about 8, AU-H-n). **Addendum:** R per arm and
   cell; no-rate n_final.
3. Stage 1 of the six rate cells (72 rows, 3.6 h). **Addendum:** rate n_final.
4. Rate top-ups (reading R: 0 to 76 rows).
- **Reading N adds** the RT-H-n, RT-1p and RT-S-n top-ups (180 to 426 rows): 2 to 5 more sessions, analysed by blocks (above).

## 5. Clauses (B − A on arm means)

**band95** of a metric = the wider of two: the session's own, t(df) · sd_w · √(1/n_A + 1/n_B) with sd_w the pooled within-arm
(within-block, §4) sd of the per-row metric, as `content_stream.py bands` computes it; and, where §4 lists a VM1 source for that
metric, the registered one, t(2n − 2) · sd_src · √(2/n) at the cell's n with the source's point sd. Metrics with no VM1 source take
the session's own band only: every U (C1: the per-row u at the preset's δ and λ), σ (C5), Realtime ping at RT-S and RT-1p, and the
placeholder cells' delay.

**Score per preset.** U = ln g − δ·ln d̄ + λ·ln σ (owner, 2026-12-25), at the preset's δ (Realtime 50, Auto 0.5, Bulk 0.005) and λ
(Realtime λ_RT, Auto and Bulk ∞). Which flow:
- **Realtime: the content flow** (g its delivered rate, d̄ its arithmetic mean one-way delay, σ its delivered share; content.txt);
  the per-row u and its band are `content_stream.py bands ROOT --delta 50 --lam λ_RT`. The ping is its own clause (`direction.md`:
  score Realtime with separate clauses, not U alone). The download is reported (owner).
- **Auto and Bulk:** g = the download (iperf ln_gp, the inner-TCP rail), d̄ = the content flow's mean delay. At λ = ∞ the σ term
  is the limit of a price larger than any finite one: σ is its own clause (C5) and U is ln g − δ·ln d̄. Both arms lose a few content
  packets outside any resend's reach (kernel ring drops before the tunnel), so the literal λ·ln σ would be −∞ in both.

| clause | Realtime scored cells (§0) | Auto cells | Bulk cells |
|---|---|---|---|
| C0 witness, gate | every row, every cell | every row | every row |
| C1 U | WINS: ΔU > band (content U) | SAME or better: ΔU ≥ −band; AU-H-n reported | SAME or better |
| C2 delay rail | content Δ ln d̄ < +0.121 | < +0.223; AU-H-n reported | not breakable |
| C3 ping | Δ ln ping p50 < +0.121 | reported | reported |
| C4 goodput rail | download reported (owner); content σ inside U | download Δ ln_gp > −0.0513 (AU-H-n included) | download Δ ln_gp > −0.0513 |
| C5 σ | inside the λ_RT term of U | not below A beyond band | not below A beyond band |

- **A rail reads on the point estimate** (the common rule: a broken rail is a TRADE for the owner). It counts as held for
  criterion 2 only if it is also **resolved**: band95 ≤ its margin. Otherwise it is UNRESOLVED and goes to the owner with its numbers;
  UNRESOLVED is not a pass.
- **Verdict per cell:** DOMINATES / WINS / SAME / LOSES / TRADE (common brief) on its scored clauses; a reported cell gets no verdict.
- **Overall (criterion 2):** every scored Realtime cell WINS with C2 and C3 held; every Auto and Bulk cell SAME, WINS or DOMINATES
  on its scored clauses (AU-H-n: C4 and C5 only); no scored cell LOSES, TRADEs or is UNRESOLVED.
- **Reported, not scored, every cell:** the reported cells' full clause set with rails crossed or not; Realtime download ln_gp,
  goodput / R (payload and IP bytes) and `retrans.txt` (PAWS); d_p50, d_p95/p99, lost, reorder, late counts; ping p95; client rpath0
  tx_dropped; CPU per packet (`cpu-*.txt`); zero-goodput seconds per row (Realtime H rows have them on VM1 for protocol reasons,
  `evidence\release\vm2-stalls.md`; never a reason to drop a row: selecting on them selects on the outcome); log lines per row per arm; the bind seconds.

## 6. Prerequisites (state on github main `6c25a35f`)

**Merged, nothing owed:** per-flow order (ADR-0096), H with Realtime H = 0 (ADR-0097), λ = ∞ identity (`model-lambda-inf`), ρ seat
deletion with the CLAUDE.md wording (`e6e7e2c6`), TUN drain fix (`11f99d55`), diag-brake fix (one `[GIVEUP-L]` line per tick),
proof rig: D1 row, `row_witness.py`, ping in `content_stream.py bands` (`6ec26872`, `719fac3b`), the soak's Realtime leg.

**Still to merge, in order:**
- **M1 host fixes:** `fix-stale-gap-walk` (`136569dd`) and `fix-tail-sweep-pace` (`64cf9621`), stacked VM proof `evidence\release\reg-hostfixes.md`.
- **M2 Realtime λ:** the λ sweep on current main (`model-lambda-sweep`, with the null stage rerun the diag brake owes), the owner's
  λ_RT (`model-user-realtime-lambda`, its own node, filled here at freeze), change (c) with decision 5 (protocol bump or older-peer
  refusal) and its own proof (`model-lambda-change-c`).
- **M3 criterion 3:** paper and ledger rows, visualizer gates (`model-viz-three-knobs`), deny lists not grown: checked on the
  freeze commit, not on the VM.
- **M4 entrance gauge fix** (`meas-defect-entr-bind-gauge`, diag text only): not required (§1 reads bind from `sig` and `wait`,
  which both arms print); if merged, B's backlog share is reported for B only.
- **M5 diag lines sim test** (`meas-defect-diag-brake`, owed): a sim test bounding diag lines per simulated second, so no per-entry
  form can return to B. Today's evidence that main has none: the ladder's M rows log 6972 client lines per row at `--diag 1`
  (v0.2.0 6650), tag histogram led by `[INTAKE]` about 1335 and `[GIVEUP-L]` about 470 per row, 0 per-entry lines.

**Rig, tools-only commits with host tests (each its own commit):**
- **R1 clause scorer:** per row content.txt, iperf.json ln_gp, ping.txt p50/p95, witness; per cell B − A with band95 (wider-of),
  U at the preset's δ and λ, C5 at λ = ∞, rails with the resolved flag, the verdict under the frozen reading, the stage-1 n_final
  table, and reading N's per-session block contrast. `ladder-score.py` (with its real-layout fix) is the pattern.
- **R3b witness port:** `row_witness.py` lacks the per-entry line check, `[GIVEUP-L] judged=` on B, `[GATES] RWM_DIAG`, `seam_mbit`,
  the wire version and the tag histogram; port them from `ladder_witness.py` (`evidence\ladder\kit\`), absolute forms only.
- **R4 rig leak:** `intake_rows.sh` leaves its 1 Hz `ss` loop running after each row (14 after a 14-row session,
  `rate-pin-vm2.md`); over a 90-row session that is a growing sampler load on the VM, so the loop must end with its row.

## 7. Predictions (registered with their inputs)

- **P1 RT-H-r** (scored in both readings). Ladder MR − VR: content Δ ln d̄ −0.441 (band 0.004; A 35.6 ms, B 22.9 ms), ping p50
  −0.302, Δ ln gp −0.057 (inside band). B differs from M by λ_RT and the host fixes; finite λ only gives up sooner (lower or equal
  delay, lower σ). Predicted Δ ln d̄ ≤ −0.40, so ΔU = −50 Δ ln d̄ + λ_RT Δ ln σ ≥ +20 (σ at λ = ∞: 1.00000 in both arms;
  the λ_RT term from the sweep's σ at λ_RT, ADDENDUM). WINS; C2, C3 held, resolved at n = 6.
- **P2 RT-S-r** (scored in both). Not measured on VM1. A's in-order hold is the cross-path wait set by the path delays (20 / 40 ms,
  the same at S and H) and cost A +12.7 ms at H with a rate (VR − MR). Predicted Δ ln d̄ ≈ ln((d_A − 12.7 ms) / d_A), d_A the
  session's A mean: B below A beyond band, WINS. Falsifier: Δ inside the band.
- **P3 RT-H-n** (reported under R, scored under N). Ladder M − V: delay +0.238 (×1.27), goodput +0.612 (×1.84), ping −0.073 (inside),
  content ΔU ≈ −12. Under N: C1 not WINS and C2 broken on the point estimate (TRADE). B's drain-fix load (T − P +0.708) carries it.
- **P4 RT-S-n** (reported under R, scored under N). VM2 only: tunnel-wide → per-flow + H = 0 −0.20, H = 0 alone −0.04 (`content-null2`,
  `tdrain` VM2, `evidence\release\ohold-vm2.md`); the drain fix SAME at Realtime S (`tdrain-vm.md`). Predicted −0.04 to −0.25, C2 held; a WIN at the low
  end (0.04) would need n = 143: not registered as resolvable.
- **P5 RT-1p** (reported under R, scored under N). One path: no cross-path reordering, so no PAWS drops and no cross-path hold for A
  to pay. Predicted download within the 0.95 rail of A (the first measurement of the known-limits "not expected on one path"; a fall
  beyond the rail falsifies it) and content delay SAME: under N, C1 is predicted not to WIN.
- **P6 Realtime inner TCP** (reported). With a rate, B about 0.32 R_B (PAWS cascade, `rate-pin.md`, `rate-pin-vm2.md`), A about 0.74 R_A;
  because R_B ≈ 1.9 R_A at H, Δ ln gp ≈ −0.06 at RT-H-r. Without a rate +0.6 at RT-H-n.
- **P7 Auto and Bulk.** Inputs are B's changes against pre-drain-fix main on VM1 (`tdrain-vm.md`, `tdseat.md`); v0.2.0 against that
  main adds per-flow order (ADR-0096), which removes the cross-flow wait (content delay lower or SAME). AU-H-n: goodput up (+0.21 in
  tdrain), delay up (×2.4, accepted, reported); AU-H-r goodput up (+9 %), delay SAME; AU-S, BU-S SAME (ring drops to 0, Bulk S
  goodput +0.065); BU-H-n U WINS (goodput +0.45; Bulk's delay rail cannot break); BU-H-r goodput +32 %. Every scored Auto and Bulk
  clause holds. Not measured: v0.2.0 itself at Auto and Bulk on VM1 (stage 1 measures it).
- **P8** Every row completes; zero VOID rows.

## 8. VM2: no cell

VM1 only. Reasons, per cell class: the bands do not transfer between VMs (`evidence\release\null-vm1-rt.md`), so a cell is run where its source
was measured, and every source above is VM1. Realtime delay: VM2 cannot resolve it (MR on VM2 32.1 ms, sd 7.3 ms against VM1
22.9 ms, sd 0.08 ms, `rate-pin-vm2.md`; RT-H content ln sd 0.218 in `content-null2`). Auto and Bulk: VM2 rows stall at Auto and
Bulk in 33-35 % of rows against 1-2 % on VM1 (`evidence\release\vm2-stalls.md`), a 1-3 s goodput tax on the goodput rail these cells are scored on.
The soak also stays on VM1 (its v0.2.0 baseline is VM1's). VM2 stays free for work that is not banded against VM1.

## 9. What is not tested here

The soak (criterion 4, its own session with a Realtime leg); a both-path or N = 1 outage (the soak's); objects and perf; mismatched
peers (decision 5's refusal is a protocol test, host side); a load-matched delay score without a rate (`ladder.md` Open).

## 10. Binaries (filled at launch)

| VM | arm | commit | sha256 |
|---|---|---|---|
| VM1 | A | v0.2.0 `abd0f670` | must equal `c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e` |
| VM1 | B | main at freeze | |

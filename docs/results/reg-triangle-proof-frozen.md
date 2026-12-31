FROZEN 2026-12-31T02:19:28Z, before any row (UTC 2026-12-31T02:19:28Z). B = 45d99d9481234b0eac012655d122a9d419831c70, A = v0.2.0 abd0f670. kit.sha c811b160b8dcaa2a2c4880fdcc9d46961572c83704253082f9e8cdb21d18d6fe. The sha256 of this file is in the launch report (it cannot hold its own hash).

Rev 3 (2026-12-30), frozen 2026-12-31 with the fill-ins of section 11.11. Roadmap `meas-triangle-proof` (plan step 6). Rev 2 was 2026-12-28. The coordinator freezes it, with the launch fill-ins of section 11, before the first scored row; later notes go in a marked addendum. Values marked ADDENDUM are filled by the rule given, on the VM, before the rows they gate. **Reading R is decided (section 0).**

# Registration: the two-prices-and-order-dial machine against v0.2.0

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

**What rev 3 changes (2026-12-30, learned since rev 2):** reading R is the owner-approved one (section 0), so the Realtime clauses are scored on the rate cells and no reading-N cell runs. B is now defined as main AFTER change (c) merges: Realtime's finite λ = 124 at the named point (ADR-0099), wire version 14 (A is v0.2.0's 12); the TUN drain fix and the tail-sweep fix (`0fc00233`) are merged; the stale-gap-walk fix is NOT in B (its VM proof stopped it, 2026-12-29, `rec-defect-stale-gap-walk`). R is now measured in an unscored calibration block of the same session as the rate rows (section 3), not from stage 1 of another session; the stage-1 to final-n re-estimate runs on the VM and is frozen before any top-up (section 4); the proof is 5 chained sessions on VM1, each scored as its own block (sections 4 and 11). The rig tools R1 (`proof_score.py`), R3b (`row_witness.py`), R4 (the `ss` sampler loop ends with its row) and M5 (the diag-lines sim test) are merged.

**What rev 2 changed (learned since rev 1):** the ladder (`ladder.md`) measured both arms at Realtime 100+50 on VM1 and replaces
the v0.2.0 pilot p0 and every Realtime-H placeholder; without a rate that cell is load noise (ln d_mean sd 0.27-0.34, delay tracks
goodput, r = 0.72), with a rate it is tight (sd 0.0016-0.0033, about 22.9 ms) and the inner TCP is pinned near 0.32 of R by the
PAWS cascade (`rate-pin.md`, `rate-pin-vm2.md`); `docs/results/null-vm1-rt.md`'s 0.0028 was a braked, throughput-starved reading (diag brake,
`rhodel-bisect.md`) and is no longer a source; R gets its unit; the drain fix is merged (a fact, not a condition); the ρ deletion,
the D1 row and `row_witness.py` are merged; the diag brake becomes a per-row witness; VM2 is excluded with reasons (§8); the
Realtime reading was put to the owner (decided, §0).

**Deviation from the node's notes, for the coordinator (who owns `nodes.yaml`):** the notes say "bands from
docs/results/content-null2.md, n per cell from that table" (VM2). This draft uses VM1 and VM1's sources (the ladder, `tdrain`,
`tdseat`, `fo-vm1`), because Realtime delay on VM1 is far tighter with a rate (ladder MR ln d_mean sd 0.0033 against VM2's
0.218 in `content-null2` RT-H and MR's 32.1 ± 7.3 ms on VM2, `rate-pin-vm2.md`), VM2 stalls at Auto and Bulk (§8), and the two
VMs' bands must not be mixed (`docs/results/null-vm1-rt.md`). VM2 numbers appear below only as placeholders where VM1 has no source; the
session's stage 1 replaces them (§4). The node note wants this deviation recorded.

## 0. Decided: Realtime is judged with a rate set (reading R)

Owner-approved (2026-12-30, with the 0.3 decisions of `docs/direction.md`). Realtime is judged with `--rate-limit` set, scored on the
content flow's delay (tight there) with the ping as its own clause, the inner TCP reported. The Realtime clauses C1-C3 are scored on
RT-H-r and RT-S-r only; RT-H-n, RT-S-n and RT-1p are reported (their numbers are in the result). Auto and Bulk are unchanged. The scorer
flag is `--reading R`; reading N (every Realtime cell scored) is not run, and the no-rate Realtime predictions P3-P5 below are
history kept for the report (their cells are reported).

- **Use.** The README tells users to set the limit on any link ("set the limit to about 0.95 of" the measured speed), and Realtime is
  "meant for calls, games and live streams; their delay with a limit set stays low". With a rate the content delay resolves at the
  floor n (ladder VR, MR ln d_mean sd 0.0016, 0.0033): the U band at n = 6 is 0.3, against a predicted ΔU of +22.
- **Without a rate** the delay is set by how much the inner TCP pushes into unrated links (ladder T, M, M0: r = 0.72 between ln
  d_mean and ln goodput): main against v0.2.0 is +0.238 in ln d_mean at RT-H-n (reported; the 1.129 rail would read broken on the
  point estimate). 0.3 therefore makes no no-rate Realtime claim: the README and `known-limits.md` say Realtime's low delay on fast
  links needs the rate set (coordinator's release item).
- **What reading R rests on that is not measured:** RT-S-r (Realtime, 20+10, with a rate) has never run on VM1 for either arm; its n
  and its WIN come from stage 1 and P2 (section 4, section 7). RT-H-r is measured (ladder VR, MR).
- **Inner TCP at Realtime** is reported (owner 2026-12-26); with a rate it measures the PAWS cascade, not the engine (`rate-pin.md`).

## 1. Arms and binaries

- **A = v0.2.0** (tag `v0.2.0`, `abd0f670`): tunnel-wide in-order delivery (H = ∞ for every flow, pre-ADR-0096), ρ = 1 at every
  preset (ADR-0090), no λ, no `[ORDER]`, no `[DPRICE]`, kernel TUN ring 500, wire version 12. Built twice on VM1 already (ladder
  arm V, the v0.2.0 baseline soak): sha256 `c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e` (the ladder's
  full hash; the soak write-up quotes the same prefix).
- **B = github main after change (c) merges** (its commit is a launch fill-in, section 11), carrying, each merged on its own proof (§6):
  the ρ < 1 seat deleted (`e6e7e2c6`), the TUN drain fix (`11f99d55`), the tail-sweep fix (`0fc00233`, guard SAME), per-flow order
  (ADR-0096), order hold H (ADR-0097, Realtime 0), λ = ∞ at Auto and Bulk (ADR-0098 a), and ADR-0099 (change (c)): **Realtime's
  named point λ = 124, wire version 14** (an older v13 peer ignores WindowFloor; ADR-0098 decision 5). The stale-gap-walk fix is
  not in B (stopped, `hfx-vm.md`).
- Both built on VM1 per RUNBOOK §3 (`--release --locked -p raptorpath --bin raptorpath`, fresh target dir each), sha256 in §10. A's
  build must reproduce the sha above (`build.sh` compares to the registered constant and stops with A-SHA-MISMATCH before the smoke).
  **Never mixed:** both ends of a row run the same arm's binary (`intake_rows.sh` starts client and server from the one `--bin`), the
  rig for both arms is B's `tools/soak`, and the witness requires `handshake complete local_version=V peer_version=V` with V = 12
  (A) or 14 (B): a v12 peer inside a B row, or the reverse, is VOID by version (the dry run injects it). Arms are never run against each other. No config file and no flag beyond the cell's moves anything: every cell runs the named point
  of its hint. `--version` prints 0.2.0 for both arms, so identity is the sha plus the wire version.
- **Arm witness, every row** (VOID otherwise; not scored, not re-run; a VOID by identity in pass 1 stops the session, a systematic
  defect, as in `reg-ladder.md`). Both arms: `meta.txt` `bin_sha256` = the arm's; both logs' resolved-configuration line carries
  the cell's `protocol_hint`; `[GATES] RWM_DIAG=1` and at least one `[DIAG]` line in the client log; **zero per-entry give-up lines**
  (`[GIVEUP-L] seq=` and `[GIVEUP-NS] seq=` forms, the brake of `rhodel-bisect.md`, 1.1 M lines per row) in either log; in the
  **client log** (where the ladder's witness found them; the server log has no handshake line): `[ENTR]` `seam_mbit` = the cell's R
  at a rate cell and 0 at a no-rate cell, and `handshake complete local_version=V peer_version=V` with the arm's V. Arm A: V = 12; no `[DPRICE]`, `[ORDER]` or `[GIVEUP-L]` line (absent from v0.2.0's source); `window_reliable: true`. Arm B:
  V = 14 (ADR-0099's bump; confirmed against B's `PROTOCOL_VERSION` at launch); `[DPRICE] lambda=124` at Realtime and `lambda=inf` at Auto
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
  - **R per arm = 0.95 × that arm's own mean iperf goodput (TCP payload, Mbit/s, `sum_received`) over its witnessed no-rate
    CALIBRATION rows of the same preset and link, measured in the SAME session as the rate rows it sets, printed to 2 decimals
    and passed as `--rate-limit R` (and `--rate R` to the witness).** Provenance: the README rule as a user applies it ("measure
    ... set the limit to about 0.95 of" it; iperf is what the user measures), per arm because each machine's user sets the limit from that
    machine's speed (`reg-ladder.md`); same session because rows hours apart drift (ladder XR − X, section 4).
  - **Calibration block, unscored:** 6 rows per arm of the cell's no-rate protocol (the 6-vs-6 floor of the n rule; no other n is derived),
    run first in the group's session, ABBA. At Realtime the calibration rows ARE the reported RT-H-n / RT-S-n rows (those cells are
    unscored under reading R, so nothing scored is reused). At Auto and Bulk the no-rate cells are scored (C4, C5), so their calibration is a
    separate block (`cal/` in the run dir; never read by the scorer): 48 extra rows in stage 1 (section 4). R is computed on the VM by
    `calib.py` from witnessed rows only and written to the session's addendum with `FROZEN <UTC>, before any rate row` before the
    first rate row. A later session that runs rate rows (a top-up) calibrates again and uses its own R; no rate row uses another
    session's R. `proof_score.py addendum`'s `R` field (R from stage-1 rows) is superseded by this rule: reported only, never used.
  - **Unit, stated:** the limiter counts inner IP bytes; iperf reports payload. Payload / IP is MSS / PMTU of the inner flow: 446 /
    498 = 0.896 at Realtime (`ss`, `rate-pin.md`), 1134 / 1186 = 0.956 at Auto (`ss10-snd.txt` of the Auto rows in
    `tdseat-vm1`, `tdrain-vm1`; Bulk's ratio is read from this session's `ss.txt`). So R is about 0.85 × the IP-byte speed at
    Realtime and 0.91 × at Auto. Not corrected (it is what users do; `reg-ladder.md`'s "about 0.984" used 1448/1500 and was wrong at
    Realtime). Each rate row reports goodput / R in payload and, by the row's own MSS / PMTU from `ss.txt`, in IP bytes.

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
**The t in this rule is the family-level one** (section 5): t(2n − 2) at 1 − α/(2·36). At the registered sds (after the source audit of 2026-12-30, `proof-sources-audit.md`) this gives n_final of 17 (AU-H-r), 14 (BU-H-n), 11 (AU-S delay), 9 (BU-H-r), 8 (AU-H-n), 6 (BU-S, AU-S goodput) and 6 for the Realtime rate cells, against 7 (AU-H-r) and 6 elsewhere at 95 % alone (before the audit: 25, 27, 12, 8) (`proof_score.n_for(sd, df, margin, 36)`). A reported cell has no clause to resolve and runs at the floor 6 (its no-rate rows set R). Script `evidence\proofreg\nsize_proof.py`.

**Two stages, one re-estimate** (an internal pilot: the n is re-estimated from the session's own within-arm sd, not its effect).
Stage 1: every cell at 6 per arm, in the session of its group (section 11). At the end of a group's stage 1 the driver runs
`proof_score.py addendum` (via `nfinal.py`) on that session's first 6 witnessed rows per arm: n_final = max over the cell's scored
clauses of max(n_src, n_own), n_src from the registered VM1 source below (VM2 placeholders give no n_src: bands do not transfer between
VMs, `docs/results/null-vm1-rt.md`), n_own by the same rule from the stage-1 pooled sd at its df (10). It is written once to
`frozen/nfinal.txt` with the line `FROZEN <UTC>, before any top-up row` and never recomputed; the top-up session reads it. Top-up rows
per arm = n_final − the attempted rows (a VOID row is not re-run, so it counts as attempted; `needs.py`). No third stage. A clause whose
band at n_final still exceeds its margin is reported UNRESOLVED (§5), not run longer; so is a top-up that does not fit before the
session's hard stop (logged TIME-STOP).
**Blocks.** Every session is a block: a cell that has rows in more than one session (a top-up) is analysed with the session as a block:
every cell present in a session runs ABBA inside it, the cell's contrast is the row-weighted mean of its per-session B − A differences,
and its band uses the pooled within-session sd at df = rows − 2 × blocks (arm and block fixed effects; `proof_score.py contrast`). The
ladder's XR − X rows show that rows hours apart drift (VR − V +0.026 in delay, band 0.004), so no contrast compares arms across sessions.
The per-session R is part of the block (each block's rate rows carry that block's calibration).

| cell | binding clause: sd (df), source | n_src | n_final if the session's sd equals the source's |
|---|---|---|---|
| RT-H-n | delay rail: 0.241 (14), ladder V→M own pooled (V 0.0041, M 0.3408); ping 0.186 | 77 | 96 (scored, N) / 6 (reported, R) |
| RT-H-r | delay rail: 0.0026 (10), ladder VR→MR; ping 0.0037 | 6 | 6 |
| RT-S-r | delay rail: 0.00282 (10), ping 0.0051 (10), `lambda-rt` S1 RT-S-r (VM1, rate R_S, both arms post drain fix) | 6 | 6 |
| RT-S-n | reported under R; no source entered (VM2 tdrain 0.151 and `fo-vm1` R3 0.0444 are not VM1-post-fix-same-rate sources, audit) | — | 6 (reported) |
| RT-1p | no source on one path: stage 1 sizes it | — | 6 to 96 (N) / 6 (R) |
| AU-H-n | goodput rail: 0.0132 (19), tdrain VM1 arm B (the drain fix) only (delay and U reported, owner) | 6 | 8 |
| AU-H-r | goodput rail: 0.0236 (20), tdseat VM1 arm B only, rate 85.7 | 12 | 17 |
| AU-S-n | delay rail 0.0699 (8), goodput 0.0069 (8), tdrain VM1 arm B only | 11 | 11 |
| AU-S-r | no VM1 rate source at Auto S: the session's own band (not entered) | — | 6 or more (stage 1) |
| BU-H-n, BU-H-r | goodput rail: 0.0211 (11) tdrain / 0.0153 (11) tdseat (rate 66.9), VM1, arm B only | 13 / 9 | 14 / 9 |
| BU-S-n | goodput rail: 0.0084 (11), tdrain VM1 arm B only | 6 | 6 |
| BU-S-r | no VM1 rate source at Bulk S: the session's own band (not entered) | — | 6 or more (stage 1) |

Sources of v0.2.0's own VM1 spread: ladder V and VR only (Realtime H). Elsewhere the A spread is unmeasured; stage 1 measures it.

**Rows and hours** (VM1; 178 s to 205 s per row, the ladder's and rev 1's; a D1 row sleeps 20 s more).

| session | content | rows | hours at 178 / 205 s |
|---|---|---|---|
| S0 | two builds (about 11 min each), smoke 10 (unscored) | 10 | 0.9 / 1.0 |
| S1 | stage 1 of RT-H (calibration = RT-H-n, then RT-H-r), RT-1p, RT-S (same) | 24 + 12 + 24 = 60 | 3.0 / 3.5 |
| S2 | stage 1 of AU-H, AU-S (each: calibration 12, then the n and r cells 12 + 12) | 72 | 3.6 / 4.1 |
| S3 | stage 1 of BU-H, BU-S | 72 | 3.6 / 4.1 |
| S4, S5, S6 | top-ups owed by the frozen n_final (family-level n), each group after its own calibration; each is the same `topup` mode, `needs.py` reads what is still owed | 80 predicted (AU-H 38, AU-S 8, BU-H 34, BU-S 0, each AU-H/BU-H including 12 calibration rows), 76 at most each | 4.0 / 4.6 in all |
| S7 (only if S6 stopped on time) | the same mode again | 0 to 76 | up to 4.3 |

**About 15.1 h (178 s) to 17.3 h (205 s) on VM1 in 5 chained sessions of at most 5 h (S0 to S4, S5 for the 80-row tail: 80 > 76), plus RT-S-r's top-ups (no VM1 delay source for A) and any rise of n from v0.2.0's own spread, which stage 1 measures (S6, S7 buffer).** S0 to S3 are 11.1 / 12.7 h; the top-ups are recomputed with the audited sources (2026-12-31, `proof_score.n_for(sd, 10, margin, 36)`, df 10 as if the session's sd equals the source's): AU-H-n 8, AU-H-r 17, AU-S-n 10, BU-H-n 14, BU-H-r 9, BU-S-n 6, so AU-H 2 + 11 per arm = 26 rows + 12 calibration, AU-S 4 per arm = 8, BU-H 8 + 3 per arm = 22 + 12 calibration, BU-S 0: 80 rows (the pre-audit 168 used 25 / 27 for AU-H). The audit's caveat stands: the sources are arm B's (post drain fix) spread, A's (v0.2.0) was larger on the one comparable pre-fix pair (AU-H 0.0402 against 0.0132), so n_final and these hours are a floor; stage 1 decides. The soak (criterion 4) is its own later session with B's sha.

**Sessions** (VM1 only; ≤ 5 h each: driver row limit 16 000 s, on-VM `timeout 17400`; ABBA within each cell, cell order rotated per
pass; clean = every `rc=0`, `DRIVER-DONE`, `CHAIN-DONE` last; VM idle before and after; no row starts within 400 s of the deadline).
Per-group procedure and the exact row order are in section 11.

## 5. Clauses (B − A on arm means)

**band95** of a metric = the wider of two: the session's own, t(df) · sd_w · √(1/n_A + 1/n_B) with sd_w the pooled within-arm
(within-block, §4) sd of the per-row metric, as `content_stream.py bands` computes it; and, where §4 lists a VM1 source for that
metric, the registered one, t(2n − 2) · sd_src · √(2/n) at the cell's n with the source's point sd. Metrics with no VM1 source take
the session's own band only: every U (C1: the per-row u at the preset's δ and λ = 124 at Realtime), σ (C5), Realtime ping at RT-S-n and RT-1p, and the
cells without an entered source.

**Score per preset.** U = ln g − δ·ln d̄ + λ·ln σ (owner, 2026-12-25), at the preset's δ (Realtime 50, Auto 0.5, Bulk 0.005) and λ
(Realtime λ = 124, Auto and Bulk ∞). Which flow:
- **Realtime: the content flow** (g its delivered rate, d̄ its arithmetic mean one-way delay, σ its delivered share; content.txt);
  the per-row u and its band are `content_stream.py bands ROOT --delta 50 --lam λ = 124`. The ping is its own clause (`direction.md`:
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
| C5 σ | inside the λ = 124 term of U | not below A beyond band | not below A beyond band |

- **Family-wise level (coordinator, 2026-12-30).** The declared 95 % is the level of the PROOF, so every test that can stop it is one
  family and the Holm-Bonferroni step-down runs over it at α = 0.05 (no new constant: Holm is the standard family-wise procedure, α the
  declared level). Family, listed: for each scored cell the one-sided tests **C1 U below A** (LOSES), **C5 σ below A** (LOSES), and the
  rail-breaking tests **C2 delay above +rail, C3 ping above +rail, C4 goodput below −rail**, over the clauses of that cell
  (RT-H-r, RT-S-r: C1 C2 C3; AU-H-n: C4 C5; AU-H-r, AU-S-n, AU-S-r, BU-H-n, BU-H-r, BU-S-n, BU-S-r: C1 C2 C4 C5) = **36 tests**
  under reading R (`proof_score.family_size`). A LOSES is a Holm rejection on C1 or C5; a rail is BROKEN (TRADE) when its test is
  rejected. WINS, SAME, DOMINATES and the rails' "resolved" flag read the same adjusted intervals: the band is t(1 − α/(2·36), df) × the
  band's own standard error (the Bonferroni interval, the one that goes with the step-down's smallest threshold), about twice the 95 % band
  at df 10. A rail whose point estimate is beyond the rail but whose test is not rejected is UNRESOLVED (not a pass, not a TRADE). The n
  rule of section 4 is read at the same level (t at α/(2·36), not the 95 % t), so n_final is sized for the intervals the verdict reads.
  Simulation (`tools/l1/test_proof_score_family.py`, 300 runs of two identical machines, 13 cells at n = 6): 62 runs show a false
  LOSES or TRADE with each test at 95 % alone (21 %), 1 run under the family.
- **A rail reads on the point estimate** in the per-test reading (the common rule: a broken rail is a TRADE for the owner); in the family reading it is broken when its Holm test rejects. It counts as held for
  criterion 2 only if it is also **resolved**: band95 ≤ its margin. Otherwise it is UNRESOLVED and goes to the owner with its numbers;
  UNRESOLVED is not a pass.
- **Verdict per cell:** DOMINATES / WINS / SAME / LOSES / TRADE (common brief) on its scored clauses; a reported cell gets no verdict.
- **Overall (criterion 2):** every scored Realtime cell WINS with C2 and C3 held; every Auto and Bulk cell SAME, WINS or DOMINATES
  on its scored clauses (AU-H-n: C4 and C5 only); no scored cell LOSES, TRADEs or is UNRESOLVED.
- **Reported, not scored, every cell:** the reported cells' full clause set with rails crossed or not; Realtime download ln_gp,
  goodput / R (payload and IP bytes) and `retrans.txt` (PAWS); d_p50, d_p95/p99, lost, reorder, late counts; ping p95; client rpath0
  tx_dropped; CPU per packet (`cpu-*.txt`); zero-goodput seconds per row (Realtime H rows have them on VM1 for protocol reasons,
  `docs/results/vm2-stalls.md`; never a reason to drop a row: selecting on them selects on the outcome); log lines per row per arm; the bind seconds.

## 6. Prerequisites (state on github main `75b011fa`, 2026-12-30)

**Merged, nothing owed:** per-flow order (ADR-0096), H with Realtime H = 0 (ADR-0097), λ = ∞ identity (`model-lambda-inf`), ρ seat
deletion with the CLAUDE.md wording (`e6e7e2c6`), TUN drain fix (`11f99d55`), diag-brake fix (one `[GIVEUP-L]` line per tick) and its
sim test bounding diag lines per tick (M5, `dcaa2025`), the tail-sweep fix (`0fc00233`), the entrance bind gauge fix (M4, `5b70ec16`,
diag text only), proof rig R1 (`proof_score.py`), R3b (`row_witness.py`: per-entry line check, `[GIVEUP-L] judged=`, `RWM_DIAG`,
`seam_mbit`, wire version, tag histogram), R4 (`intake_rows.sh` sampler loops end with their row, `6f711e8f`), D1 row, ping in the content
bands, the soak's Realtime leg, the owner's Realtime λ (124, `model-user-realtime-lambda`, `lambda-sweep.md`).
**Not in B:** the stale-gap-walk fix (`rec-defect-stale-gap-walk`: VM proof stopped, branch kept).

**Merged since this section was drafted (2026-12-31):** change (c) (`lambda-rt`, ADR-0099 accepted, merged as `11fdf7f1` / `45d99d94`). B is frozen at `45d99d94`.
**Was still to merge before B is frozen (now done, except the M3 check):**
- **Change (c)** (`model-lambda-change-c`, ADR-0099, branch `lambda-rt`): Realtime λ = 124 at the named point, protocol v14; its own VM proof
  (`reg-lambda-rt.md`) first, then CI green on the merged tree (fast-forward only).
- **M3 criterion 3:** paper and ledger rows, visualizer gates (`model-viz-three-knobs`), deny lists not grown: checked on the freeze
  commit, not on the VM.

## 7. Predictions (registered with their inputs)

- **P1 RT-H-r** (scored in both readings). Ladder MR − VR: content Δ ln d̄ −0.441 (band 0.004; A 35.6 ms, B 22.9 ms), ping p50
  −0.302, Δ ln gp −0.057 (inside band). B differs from M by λ = 124 and the tail-sweep fix; finite λ only gives up sooner (lower or equal
  delay, lower σ). Predicted Δ ln d̄ ≤ −0.40, so ΔU = −50 Δ ln d̄ + λ = 124 Δ ln σ ≥ +20 (σ at λ = ∞: 1.00000 in both arms; the
  λ term from `lambda-sweep.md`'s σ at λ = 124.45 on the no-rate cells: 124 × ln 0.99979 = −0.026 at H, 124 × ln 0.99973 = −0.034 at S, so
  ≥ +20 is net of it; with a rate σ is measured in this session). WINS; C2, C3 held, resolved at n = 6.
- **P2 RT-S-r** (scored in both). Not measured on VM1. A's in-order hold is the cross-path wait set by the path delays (20 / 40 ms,
  the same at S and H) and cost A +12.7 ms at H with a rate (VR − MR). Predicted Δ ln d̄ ≈ ln((d_A − 12.7 ms) / d_A), d_A the
  session's A mean: B below A beyond band, WINS. Falsifier: Δ inside the band.
- **P3 RT-H-n** (reported under R, scored under N). Ladder M − V: delay +0.238 (×1.27), goodput +0.612 (×1.84), ping −0.073 (inside),
  content ΔU ≈ −12. Under N: C1 not WINS and C2 broken on the point estimate (TRADE). B's drain-fix load (T − P +0.708) carries it.
- **P4 RT-S-n** (reported under R, scored under N). VM2 only: tunnel-wide → per-flow + H = 0 −0.20, H = 0 alone −0.04 (`content-null2`,
  `tdrain` VM2, `docs/results/ohold-vm2.md`); the drain fix SAME at Realtime S (`tdrain-vm.md`). Predicted −0.04 to −0.25, C2 held; a WIN at the low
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

VM1 only. Reasons, per cell class: the bands do not transfer between VMs (`docs/results/null-vm1-rt.md`), so a cell is run where its source
was measured, and every source above is VM1. Realtime delay: VM2 cannot resolve it (MR on VM2 32.1 ms, sd 7.3 ms against VM1
22.9 ms, sd 0.08 ms, `rate-pin-vm2.md`; RT-H content ln sd 0.218 in `content-null2`). Auto and Bulk: VM2 rows stall at Auto and
Bulk in 33-35 % of rows against 1-2 % on VM1 (`docs/results/vm2-stalls.md`), a 1-3 s goodput tax on the goodput rail these cells are scored on.
The soak also stays on VM1 (its v0.2.0 baseline is VM1's). VM2 stays free for work that is not banded against VM1.

## 9. What is not tested here

The soak (criterion 4, its own session with a Realtime leg); a both-path or N = 1 outage (the soak's); objects and perf; mismatched
peers (decision 5's refusal is a protocol test, host side); a load-matched delay score without a rate (`ladder.md` Open).

## 10. Binaries (filled at launch, section 11)

| VM | arm | commit | sha256 |
|---|---|---|---|
| VM1 | A | v0.2.0 `abd0f670a161554ee77c90155db8a43764b995f0` | binary must equal `c7a83ef0ed87b87856112d20b9a57d91599496b853d3ddd3865d301b98ab072e` (`build.sh` stops otherwise); `A.tar` sha256 `c2c36bc9b68755a7e6836a3f22bb5a93bbdbb554800c5bbd8499cd99b0e1e937` |
| VM1 | B | github main `45d99d9481234b0eac012655d122a9d419831c70` (change (c) merged; `PROTOCOL_VERSION` 14, Realtime λ 124 verified in the tree; code identical to CI-green `11fdf7f1`, the diff to `45d99d94` is docs only) | `B.tar` sha256 `90c505b36a1b702f4374f29f86301d25753fdea6182715ba24f67813fccb3f94`; binary sha256: `bin.sha` from S0's build |

## 11. Launch addendum: kit, sessions, freezes, fill-ins (rev 3; part of this registration)

**11.1 Kit** (`SP\proof-run\`; on the VM in `$HOME/proof`, `TD`): `build.sh driver.sh chain.sh launcher.sh waiter.sh pack.sh calib.py nfinal.py needs.py cfg.json`
(`kit.list` / `kit.sha` from `stage.sh`); host: `stage.sh` (tars A = `git archive v0.2.0`, B = `git archive <B commit>`), `scoreall.sh` (merge packs, run
`proof_score.py score --reading R --config cfg.json`), `dry/` (the dry run). The rig is B's `tools/soak` (`src-B/tools/soak`: `intake_rows.sh`, `content_stream.py`,
`row_witness.py`, `proof_score.py`) for both arms. `cfg.json` carries λ = 124 and the registered VM1 null sds of section 4 (each cell's `sources`, with its df, and the RT-S-r `delay_win` 12.7 ms of P2). Cells whose
source is a placeholder or absent (RT-S-n; AU-S-r and BU-S-r, which have no VM1 rate source) are NOT entered, so section 5 holds: their bands are the session's
own and their n_src is the floor 6. Every entered source is VM1, the cell's rate condition and post drain fix (audit 2026-12-30, `proof-sources-audit.md`; RT-H-n and RT-H-r keep the ladder's V/VR + M/MR pool, whose pre-fix half is the A binary itself).

**11.2 Groups and sessions** (row = D4 + `--content-udp 600`, 120 s, `--diag 1`, Realtime/Auto/Bulk = the cell's `--hint`; RT-1p = D1):

| session | mode | groups, in this order | rows |
|---|---|---|---|
| S0 | smoke | build both arms; smoke: RT-H-n, AU-H-n, BU-S-n, RT-1p per arm (A then B), then RT-H-r per arm at 0.95 × that arm's smoke RT-H-n goodput | 10 |
| S1 | s1 | RTH (RT-H-n, RT-H-r), RT1P (RT-1p), RTS (RT-S-n, RT-S-r) | 60 |
| S2 | s2 | AUH (AU-H-n, AU-H-r), AUS | 72 |
| S3 | s3 | BUH, BUS | 72 |
| S4 to S6 | topup | owed rows of every group, order AUH AUS BUH BUS RTH RTS RT1P; a session that stops on time is followed by the same mode again | 80 predicted, 76 at most each |
| S7 | topup | only if S6 stopped on time | 0 to 76 |

**11.3 Row order, per group (no free choice).** Passes p = 1..6 (top-ups p = 6 + k). Within a pass the cells rotate by (p − 1) mod nc over the group's cell list; the
arm order of the cell at position j is A,B when (p + j) is even and B,A when odd. Rate groups at Realtime (RTH, RTS): phase 1 = RT-X-n, 6 passes (= the calibration);
R frozen; phase 2 = RT-X-r, 6 passes. At Auto and Bulk (AUH ... BUS): calibration = 6 passes of the n protocol in `cal/` (arm order B,A on odd passes, A,B on even),
R frozen, then 6 passes over [X-n, X-r]. RT1P: 6 passes. Then `nfinal.py` freezes n_final for the group's cells. Top-up session: per group with rows owed
(`needs.py`: n_final − attempted per arm), if its r cell is owed rows the calibration is run first (its own session's R), then pass 6 + k (k = 1..max owed) over the cells owed ≥ k;
a pass that cannot finish before the hard stop is not started (TIME-STOP, those cells UNRESOLVED by time).
**A group cut by a stop** (DEADLINE-STOP, RIG-BROKEN or IDENTITY-VOID mid-group) has no frozen n_final: its cells are UNRESOLVED by time, `scoreall.sh` says `NO-FREEZE`, and `topup` skips it. One rule: a stop caused by the rig or the clock (not by a row's outcome) is repaired by running the same mode again as the next session (S5, S6 ...): groups with a frozen n_final print SKIP-DONE and run nothing, a cut group runs whole as a new block with its own calibration, and its first session's rows stay and are scored in their block. An IDENTITY-VOID is a different failure (wrong binary or version): the coordinator stops and reports it, no re-run. **Time margin:** a 72-row session (S2, S3) starts its last row only if rows average at most 219 s (the 400 s rule on 16 000 s); the table assumes 178 to 205 s, so the margin is thin above 215 s (the `lrt` kit budgeted 215 s).

**11.4 Freezes, on the VM, in the session's `driver.log`, addendum files and `frozen/`:** (i) the registration (this file with section 10 filled) and the kit by sha,
before S0 starts; (ii) per group, `addendum-R.<G>.txt` with `FROZEN <UTC>, before any rate row` (R per arm, n rows, mean, registration and kit sha256) before the first rate row
(`frozen/R.<S>.<G>.txt`); (iii) per group, `addendum-n.<G>.txt` and `frozen/nfinal.txt` with `FROZEN <UTC>, before any top-up row`. `frozen/ledger.tsv` has one line
per attempted row (session, group, cell, arm, pass, WIT or VOID); calibration rows of Auto and Bulk are `CAL-<G>`, never the cell's.

**11.5 Witness per row (C0):** `row_witness.py --arm X --sha <the arm's binary sha256> --hint <cell's hint> --wire-version 12|14 [--lambda-rt 124 for B at Realtime] [--rate R for rate cells] ROW`
(all the checks of section 1; the no-per-entry-line rule, `[GIVEUP-L] judged=` at B Realtime, seam_mbit = R or 0, `[DPRICE]`/`[ORDER]` values, versions). A row with
intake rc ≠ 0 (including the 400 s timeout) is VOID. VOID rows are logged, not re-run, not scored.

**11.6 Guards and constants, with their source** (none decides an outcome except the first three, which are rev 2's):

| value | where | source |
|---|---|---|
| 6 rows per arm (stage 1, calibration) | `NFLOOR` | the n rule's floor, the 6-vs-6 of `direction.md` (section 4); no calibration n is derived beyond it |
| R = 0.95 × the arm's mean payload goodput | `calib.py` | the README rule (section 3) |
| goodput rail 0.95, d_max(δ) | `proof_score.py` | owner's common rails (brief); section 5 |
| 120 s, 600 pps, 200 B, `--diag 1`, links S and H | `driver.sh` | rev 2 section 3 |
| EST 205 s per row | time check of the top-up passes | rev 1's sessions (205 s); the ladder's 178 s is the lower end |
| 400 s | on-VM per-row `timeout`; no row starts within 400 s of the hard stop | rev 2 section 4 |
| 16 000 s driver limit inside `timeout 17400` | `HARDS`, `chain.sh` | rev 2 section 4; 17 400 s < the 5 h cap (brief) |
| 18 000 s | launcher: a predecessor without CHAIN-DONE is dead when its `chain.log` is older than this and the VM is idle; waiter's hard stop | the 5 h session cap (`p0-wait.sh`'s value) |
| two VOID rows in a row stop the session | `driver.sh` RIG-BROKEN | operational guard (`reg-lambda-rt` A2.3), not a scoring rule |
| a VOID by identity in pass 1 stops the session | `driver.sh` IDENTITY-VOID | rev 2 section 1 |
| `GAP` 5 s between rows | `driver.sh` | the rig's settle time (`p0-driver.sh`, `lrt` kit); not a measurement input |

**11.7 Chaining, on the VM1 only, never while another run is on it.** Arm S0 alone (`launcher.sh S0 smoke [PREV]`, setsid nohup); S0's PREV may be an ABSOLUTE directory,
so it can key on the `CHAIN-DONE` of the `chain.log` of the run that holds VM1 now (read its dir and last line first). After the coordinator
reads the smoke, arm S1 .. S4 in order so each predecessor's dir exists (S1 prev S0, S2 prev S1, S3 prev S2, S4 prev S3, then S5 prev S4 and S6 prev S5 as the top-ups need). The launcher waits for an idle VM (no `raptorpath`, `intake_rows`,
`driver.sh` or `chain.sh` of any run: a driver is idle for 5 s between rows, so the script check is what holds the VM; no `rp-*` netns, no lock) and for PREV's `chain.log` to hold
`CHAIN-DONE`, or PREV's dir to be gone, or PREV dead (above). The session's own waiter is started by `chain.sh` at the session's start (18 000 s from then), stops only that
session's driver (pid file) and, if the chain does not end, the chain, then the session's `intake_rows` and tunnel by name; it never reads another session's clock. `chain.sh` ends every path with `CHAIN-DONE` last (build failure,
missing driver, timeout, early stop): a failed session never blocks its successor, and S4 reads only `frozen/` (so it works if S1..S3's dirs are gone, and skips with a
logged reason, then CHAIN-DONE, if no stage 1 completed). S0's smoke is read by the coordinator before S1 is armed (S1 to S4 are not pre-armed): `SMOKE-OK` and B's tag histogram (every tag B prints that A
does not is checked at its source as a per-tick line; a per-entry line stops the proof before any scored row). After each `CHAIN-DONE`: copy `S/pack.tar.gz` (`pack.sh` already replaces the VM home path and host name in every packed file: `<HOME>`, `<HOST>`), scrub (grep 0 hits
for the VM user, host, IP and home path in the copied pack), `sudo -n rm -rf` the run dir, confirm idle.

**11.8 Scoring (host):** `scoreall.sh <B tools/soak> OUT S1/pack.tar.gz S2/pack.tar.gz S3/pack.tar.gz S4/pack.tar.gz [S5]` = `proof_score.py score --reading R --config cfg.json` on the merged
`pass_*` dirs (each carries its session as block). Verdict rule: section 5 unchanged. `proof_score.py` prints `criterion 2 ... HOLDS` on an empty or partial set of cells (nothing failing is vacuously true), so `scoreall.sh` ends with `COMPLETE: 13 of 13 cells scored` or `INCOMPLETE`; a HOLDS line counts only with `COMPLETE`, which also needs each cell's frozen n_final and attempted rows per arm >= it (read from the `frozen/` of the last pack: give the packs in session order), else `NO-FREEZE` / `UNDERSIZED` lines name the cut cells. Decided (coordinator, 2026-12-30): the family-wise reading of section 5 is the one scored; `proof_score.py` applies it by default (`--family-alpha 0` is the per-test reading, kept only to reproduce rev 2 numbers).

**11.9 Dry run (host, stubbed rows; `SP\proof-run\dry\dryrun.sh`; all 7 scenarios re-run on the final kit files and the family-wise scorer, 2026-12-30, 77 checks, 0 failures, `dry/final2.out`; the scorer is branch `proof-score-family` `cdfdb069`, its simulation test `tools/l1/test_proof_score_family.py`; in the full chain the scorer printed `family: Holm over 36 tests at 0.05` and `COMPLETE`):** the unmodified kit scripts;
stub `sudo`, `pgrep`, `pkill`, `ip`, `python3`, `cargo` and `intake_rows.sh`; the real `proof_score.py`, `row_witness.py` (only its v0.2.0 hash constant replaced by the fake binary's),
`content_stream.py`. Asserted: the exact row list and ABBA order of S1, S2, S3, S4 (the full S0 to S4 chain run through the launchers); R = 0.95 × the calibration mean and FROZEN before
the first rate row; top-ups = n_final − 6; attempted rows per cell = n_final; every handshake local = peer = the arm's version; a seam fault gives a VOID row the scorer skips; mixed versions in
pass 1 stop the session (identity) and the smoke; the launcher waits on CHAIN-DONE and on a live driver or chain script, runs when the predecessor dir is gone or the predecessor is dead;
CHAIN-DONE is last after a build failure, a missing driver and a waiter stop; the waiter stops a hung session after CAP and leaves an unrelated session alone; a top-up with no frozen n_final
skips; TIME-STOP when no room; a cut stage-1 session is flagged INCOMPLETE (`NO-FREEZE`), its re-run (S5) freezes it and a second re-run (S6) prints SKIP-DONE for both groups; the merged packs
score with 13 cells COMPLETE and `blocks` = 2 for a two-session cell. Not testable on the host: the real `intake_rows.sh` (netns), real logs of both arms (the stub logs were written to the witness's
patterns; S0's smoke on VM1 is the real test), `pgrep` patterns against live processes. `kit.sha` at the freeze: `c811b160b8dcaa2a2c4880fdcc9d46961572c83704253082f9e8cdb21d18d6fe` (`stage.sh`); the dry run was re-run at launch on the kit files as frozen with the scorer taken from B's tree (`45d99d94`, `tools/soak` unchanged since `cdfdb069`).

**11.10 Fill-ins at launch (nothing else is open):**
1. B's commit (main after change (c) merged, CI green) and its `git archive` tar sha256; A's tar sha256 (`stage.sh` prints both; `commits.txt`).
2. B's binary sha256 (`bin.sha`, from S0's build); A's binary must equal the registered `c7a83ef0...b072e` (checked by `build.sh`).
3. B's `PROTOCOL_VERSION` (expected 14: `WIRE_B`) and Realtime λ (expected 124: `LAMBDA_B`, `cfg.json`): confirm against the merged tree; change the defaults in the kit only if they differ.
4. The registration sha256 (this file with section 10 filled) and `kit.sha`, copied to `$TD/registration.md`, `$TD/kit.sha`; the freeze UTC.
5. Computed on the VM, not filled by hand: R per arm and group (per session), n_final per cell, the top-up rows.


**11.11 Fill-ins as made (2026-12-31).** (1) B = `45d99d9481234b0eac012655d122a9d419831c70`; tars as in section 10; `stage.sh` commits: v0.2.0 `abd0f670`, B above. (2) binary shas: S0's `bin.sha`. (3) `PROTOCOL_VERSION` 14 (`raptorpath/src/transport/protocol.rs`) and Realtime λ 124 (`the_named_point_table_and_realtime_lambda_124`) confirmed in B's tree; kit defaults `WIRE_B=14`, `LAMBDA_B=124` stand. (4) registration sha256 and freeze UTC: the frozen file's header. (5) on the VM.

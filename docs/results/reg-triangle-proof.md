DRAFT, NOT FROZEN, NOT LAUNCHED (2026-12-27). Roadmap `meas-triangle-proof`. The coordinator freezes it before the first scored row; later notes go in a marked addendum. Values marked ADDENDUM are filled by the rule given, before the freeze or (rates) between sessions.

# Registration (draft): the two-prices-and-order-dial machine against v0.2.0

**What this measures.** The success test of the owner's design (`model-delivery-triangle`): the finished machine against the
v0.2.0 release machine at every preset, on rows that carry a download, a paced content stream and a ping at once. It is not a
change under test: each slice merged on its own proof first (criterion 1). This session asks whether the whole is better than
what users have now and where it is not.

**Success criteria (from the node, restated as clauses in §5):** (1) every slice merged on its own proof (per-flow order done; H,
Realtime H = 0 done; λ = ∞ identity done; Realtime λ at the owner's value); (2) Realtime WINS on U with the λ term; Auto and Bulk
SAME or better; no row LOSES or TRADEs; goodput rail 0.95 and d_max(δ) held; the inner-TCP download within its goodput rail at Auto
and Bulk (owner 2026-12-26: at Realtime it is reported, a known limit); (3) the ρ < 1 path deleted, paper and ledger rows in place,
visualizer gates (`model-viz-three-knobs`) updated, no new deny-list rows; (4) the 4 h soak with an Auto and a Realtime leg
(`meas-soak-realtime-leg`, its own session). Then `rel-0-3`.

**Deviation from the node's notes, for the coordinator:** the notes say bands from `content-null2.md` (VM2). This draft uses VM1
and VM1's bands (`null-vm1-rt.md`, `dpid`, `tdrain`, `tdseat`), because Realtime's delay noise on VM1 is 75× smaller (ln d_mean sd
0.0028 against 0.218, for the H = 0 machine; v0.2.0's VM1 spread is measured by the pilot p0, §4), and the two VMs' bands must
not be mixed (`null-vm1-rt.md`). The cost: VM1's Realtime goodput noise is larger (sd 0.117), but Realtime goodput is reported only.

## 1. Arms and binaries

- **A = v0.2.0** (tag `v0.2.0`, `abd0f670`): tunnel-wide in-order delivery (H = ∞ for every flow, pre-ADR-0096), ρ = 1 at every
  preset (ADR-0090), no λ, no `[ORDER]`, no `[DPRICE]`, kernel TUN ring 500.
- **B = github main at freeze**, after (each merged on its own proof): ADR-0098 change (b) (ρ < 1 seat deleted), change (c)
  (Realtime's finite λ at the owner's value, λ_RT, with decision 5's protocol bump or older-peer refusal), and whatever else main
  carries then. **Conditional on the TUN-drain fix:** branch `fix-tun-blocking-drain` was not merge-class (`tdrain-vm.md`: Auto H
  without a rate a TRADE, content delay ×2.4; `tdseat.md`: with a rate it wins at Bulk). If it is in B, the Auto H and Bulk H
  no-rate cells are predicted to break "no row TRADEs" (P5) and the coordinator should hold the proof until the reader-CPU fix
  (`fix-tun-reader-cpu`) has its own proof, or run B without it. The sha says which.
- Both built on VM1 per RUNBOOK §3 (`--release --locked -p raptorpath --bin raptorpath`, fresh target dir each), sha256 in §9.
  Both ends of a row run the same arm's binary. No config file and no flag beyond the cell's moves anything: every cell runs the
  named point of its hint.
- **Arm witness, every row (VOID otherwise; not scored, not re-run):** `ARM` with the letter and the binary's sha256 (hash only).
  A: no `[DPRICE]`, no `[ORDER]` line in either log (absent from v0.2.0's source), `window_reliable: true` in the resolved-config
  line. B: `[DPRICE] lambda=<λ_RT>` at Realtime and `lambda=inf` at Auto and Bulk; `[ORDER] hold_s=0` at Realtime and `hold_s=inf`
  at Auto and Bulk; no `[SHEDH]`.
- **Row gate** (`content-row2/gate.py`): `recv_reason=marker`, margin ≥ 4 s, UdpNoPorts 0, content.txt present.

## 2. Can today's rig drive v0.2.0? Yes, checked against the tag's source

- **Flags the rig passes** (`tools/soak/intake_rows.sh`, github main): global `--config` (only when given; not used here),
  `run --server --psk-file --bind --tun-name --tun-addr --protocol-hint [--rate-limit]` and the client's `--peer --route`. Every one
  is in v0.2.0's `RunArgs`/`Cli` (`git show v0.2.0:raptorpath/src/main.rs`); the CLI diff from v0.2.0 to main adds no flag
  (`order_hold_s` and `delivery_price` are config-file keys only).
- **Env the rig sets:** `RWM_DIAG=1` (v0.2.0 reads it: `[CTLD]`, `[SUCC]`, `[ENTR]`, `[INTAKE]` all print). `RWM_SEAT` (only
  with `--seat 1`) does not exist in v0.2.0, so no seat map for arm A; this registration does not use `--seat`.
- **Gauges the rig greps** (`[INTAKE]`, `[ENTR]`) exist in both. The content stream, iperf3, ping and the forwarded topology are
  rig-side and binary-independent (`content-null2` ran them on a pre-0096 main).
- **Echoes:** A's witness is absence of `[DPRICE]`/`[ORDER]` plus the sha (above). The B-arm row witness in
  `tools/l1` (commit `e8ff16e3` on `rho-seat-delete`, reads `[DPRICE] lambda`) is the plan driver's, not this rig's: the per-row
  witness here is a script (§6, precondition R3).
- **Build:** not checked on the VM here (host only). v0.2.0's `Cargo.lock` is in the tag; whether VM1's current toolchain builds it
  with `--locked` is checked at launch, and one smoke row per arm per link (unscored) runs before the first scored row.

## 3. Rows and cells (VM1)

- **Row:** **D4** (one inner TCP download, iperf3, forwarded sender) + `--content-udp 600` (200 B paced one-way) + the rig's ping
  (ICMP, 5/s, `ping.txt`), 120 s, `--diag 1`, `--hint` per cell. One row gives all three readings.
- **Links:** S = `--p0-rate 20mbit --p1-rate 10mbit`; H = `--p0-rate 100mbit --p1-rate 50mbit`; both 20 / 40 ms one-way, loss
  0.5 / 1 % (the soak defaults).
- **Rate:** "none" (no `--rate-limit`: the release default) and "rate" (`--rate-limit R`), at both links: the README tells users
  to set it on any link (known limits: "A full-speed download raises latency unless `rate_limit_mbit` is set").
  - **R per arm, per preset and link = 0.95 × that arm's own unlimited D4 goodput on that cell**, arm mean from this session's
    no-rate cells, frozen in the addendum before the rate cells run. Provenance: the 0.2 README rule, as `reg-ring.md` and
    `reg-tdrain-seat.md` applied it ("R = 0.95 × the candidate build's unlimited goodput at that link with that preset"). Per arm
    because each machine's user sets the rate from that machine's speed; the frozen values of earlier registrations belong to
    other builds and are not reused. **Departure, flagged:** `reg-ring` and `reg-tdrain-seat` set one R (the candidate's) for both
    arms, because they tested one change; this proof compares two released machines as a user would run each, so a single R
    taken from B could cap A below its own speed (or leave it unbound). The coordinator may overrule this to one R.
- **Single-path Realtime cell (RT-1p):** H's path 0 (100 Mbit/s, 20 ms, 0.5 %) with path 1 dark from before the load, unlimited
  TCP, no rate. No existing row is this: S1 holds iperf at 6 Mbit/s and LR hard-codes 2 Mbit/s. It measures the known-limits line
  "TCP inside a Realtime tunnel ... not seen on 20+10 or expected on one path", which is unmeasured. Needs rig precondition R2.

| cell | preset | link | rate | why |
|---|---|---|---|---|
| RT-H-n, RT-H-r | Realtime | H | none / R | the Realtime claim on a fast link |
| RT-S-n, RT-S-r | Realtime | S | none / R | standing queues |
| RT-1p | Realtime | H path 0 only | none | single-path inner TCP (reported, predicted unchanged) |
| AU-H-n, AU-H-r, AU-S-n, AU-S-r | Auto | H, S | none / R | SAME or better, inner-TCP rail |
| BU-H-n, BU-H-r, BU-S-n, BU-S-r | Bulk | H, S | none / R | SAME or better, inner-TCP rail |

## 4. n per cell, sessions, VM hours

**The bands are B's; A's spread on VM1 is unmeasured.** Every VM1 content band (`null-vm1-rt`, `dpid`, `tdrain`, `tdseat`) is of a
post-ADR-0096 main, mostly at H = 0. v0.2.0 holds content behind tunnel-wide order, and on VM2 that machine's RT-H ln d_mean sd was
0.218 (`content-null2`) against VM1's H = 0 sd of 0.0028. So the content-delay n of the Realtime cells and of AU-H comes from a
v0.2.0 pilot (session p0, below), by the rule; the table shows the placeholder the rule gives with VM2's pre-0096 sd. Ping and
goodput have VM1 sources for a tunnel-wide machine: `fo-vm1` arm M (per-pass ping p50, n = 6 per arm, `fo-vm1/score.txt`) and the
download, whose path ADR-0096 did not change.

**n rule.** Per cell, for each clause that must resolve (§5), the smallest n per arm with t(2n − 2)·sd_up·√(2/n) ≤ the clause's
margin, sd_up the 95 % upper confidence limit of the null sd at its own df; n is the largest over the cell's clauses and not below
6 (the 6-vs-6 at which `direction.md`'s null bands were measured; n = 3 reported a 1.2 % loss that n = 6 did not reproduce,
CLAUDE.md). Margins: goodput rail ln(1/0.95) = 0.0513 (Auto, Bulk); delay rail ln d_max(δ) (Realtime 0.121, Auto 0.223, Bulk not
breakable); ping rail 0.121 (Realtime); for a cell predicted to WIN, the predicted effect's low end (P1, P2), since a WIN at that
margin also holds the rail. Script `evidence\regdp\nsize.py`.

| cell | binding clause and sd source | placeholder n per arm | rows |
|---|---|---|---|
| RT-H-n, RT-H-r | content U WINS, margin 0.2 (P1 low end); sd VM2 pre-0096 0.218 (44 df) until p0. Ping: `fo-vm1` R1 pooled 0.0052 (10 df): n 2 | 16 (ADDENDUM from p0) | 32 + 32 |
| RT-S-n, RT-S-r | content delay rail 0.121; sd VM2 pre-0096 0.136 (44 df) until p0 (a WIN at P2's low end, 0.04, would need 143: not registered as resolvable). Ping: `fo-vm1` R3 pooled 0.0444 (10 df): n 5 | 17 (ADDENDUM from p0) | 34 + 34 |
| RT-1p | as RT-H-n (no single-path content band) | 16 (ADDENDUM from p0) | 32 |
| AU-H-n, AU-H-r | content delay rail 0.223; sd VM2 pre-0096 0.2145 (16 df) until p0. Goodput: `dpid` 0.0346 (38 df): n 8 | 18 (ADDENDUM from p0) | 36 + 36 |
| AU-S-n, AU-S-r | delay rail, VM2 pre-0096 0.103 (16 df): n 6; goodput `tdrain` 0.0061: n 2 | 6 | 12 + 12 |
| BU-H-n, BU-H-r | goodput rail: `tdrain` 0.0188 / `tdseat` 0.0157 (22 df) | 6 (floor) | 12 + 12 |
| BU-S-n, BU-S-r | goodput rail: `tdrain` 0.0136 (22 df) | 6 (floor) | 12 + 12 |

- **p0, the v0.2.0 pilot (A only, unscored):** RT-H-n, RT-S-n, AU-H-n, 12 rows each (the content-null's sizing-stage count; its
  sd is taken at its upper 95 % limit for 11 df), 36 rows, 2.1 h. Its within-arm sd replaces the placeholders by the rule, in the
  addendum, before p1. If VM1's tunnel-wide spread is near its H = 0 spread, every Realtime and AU-H cell drops to the floor of 6.
- **Totals.** Placeholders: 308 rows + p0 36 = 344 rows × 205 s ≈ **19.6 VM-hours** (five scored sessions plus p0). With every
  cell at the floor: 156 + 36 = 192 rows ≈ **10.9 h**. The addendum says which. Plus the soak (criterion 4, 4 h, its own session).
- **Session layout** (VM1 only; ≤ 5 h each, driver row limit 16 000 s, on-VM `timeout 17400`; ABBA within each cell, cell order
  rotated per pass): p0 pilot; then no-rate cells (H link first, then S); then the per-arm rates frozen in the addendum (§3); then
  the rate cells. Clean = `CHAIN-DONE`, every `rc=0`, `DRIVER-DONE`; VM idle before and after. One VM: not split across VMs (bands
  do not transfer).

## 5. Clauses (B − A on arm means; band95 = the wider of the registered and the session's own)

**Score per preset.** U = ln g − δ·ln d̄ + λ·ln σ (owner, 2026-12-25), at the preset's δ (Realtime 50, Auto 0.5, Bulk 0.005) and λ
(Realtime λ_RT, Auto and Bulk ∞). Which flow:
- **Realtime: the content flow** (the traffic Realtime is for: g its delivered rate, d̄ its arithmetic mean one-way delay, σ its
  delivered share; content.txt). The ping is its own clause (`direction.md`: score Realtime with separate clauses, not U alone).
  The download is reported.
- **Auto and Bulk:** goodput g = the download (iperf ln_gp, the inner-TCP rail), d̄ = the content flow's mean delay. At λ = ∞ the
  σ term is the limit of a price larger than any finite one: σ is scored as its own clause (B not below A beyond its band) and U is
  ln g − δ·ln d̄. Both arms lose a few content packets outside any resend's reach (kernel ring drops before the tunnel), so the
  literal λ·ln σ would be −∞ in both.

| clause | Realtime cells | Auto cells | Bulk cells |
|---|---|---|---|
| C0 witness, gate | every row | every row | every row |
| C1 U | WINS: ΔU > band (content U) | SAME or better: ΔU ≥ −band | SAME or better |
| C2 delay rail | content Δ ln d̄ < +0.121 | < +0.223 | not breakable |
| C3 ping | Δ ln ping p50 < +0.121 and reported against its band | reported | reported |
| C4 goodput rail | content σ reported; download reported (owner) | download Δ ln_gp > −0.0513 | download Δ ln_gp > −0.0513 |
| C5 σ | inside the λ_RT term of U | not below A beyond band | not below A beyond band |

- **Verdict per row (cell):** DOMINATES / WINS / SAME / LOSES / TRADE as in the common brief; a broken rail is a TRADE for the owner.
- **Overall (criterion 2):** every Realtime cell WINS (RT-1p included only on C1-C3; its download is reported); every Auto and
  Bulk cell SAME, WINS or DOMINATES; no cell LOSES or TRADEs.
- **Reported, not scored:** Realtime download ln_gp and `retrans.txt` (known limit: −20 % on 100+50 from PAWS, `ohold-tcp-diag.md`),
  RT-1p's download against the 0.95 rail with its prediction (P4), d_p50, lost, reorder, late counts, d_p95/p99, ping p95, client
  rpath0 tx_dropped, CPU per packet (`cpu-*.txt`).

## 6. Preconditions (what must be merged first, and rig work)

- **M1 ρ deletion** (ADR-0098 (b), `rho-seat-delete`): its VM identity guard's Realtime H cell (VM1) scored, then merged with the
  owner-approved CLAUDE.md ρ wording (`claude-md-rho-wording.md`).
- **M2 Realtime λ value** (ADR-0098 (c)): the λ sweep (`reg-delivery-price.md`), the owner's value, its own change proof, with
  decision 5 (protocol bump or older-peer refusal), and the tail-sweep fix (`reg-delivery-price.md` §6.4) before a finite named
  point ships. The `nan` verdict finding (§6.1 there) resolved first.
- **M3 TUN-drain fix:** not required; if present, see §1 (conditional binary, P5).
- **M4 criterion 3:** paper and ledger rows, visualizer gates (`model-viz-three-knobs`), deny lists not grown: checked on the
  freeze commit, not on the VM.
- **R1 scorer** (rig-only commit): per row content.txt, iperf.json ln_gp, ping.txt p50/p95, the arm witness; per cell the U of §5
  with the preset's δ and λ, the σ clause at λ = ∞, bands as `content_stream.py bands` plus ping. Host test like
  `test_content_stream.py`.
- **R2 single-path row** (rig-only, `tools/soak/intake_rows.sh`): a row `D1` = D4 with path 1 dark from before the load
  (`D1) rate=""; dark1=1 ;;`), run with H's `--p0-rate 100mbit`. Without it every row is unchanged.
- **R3 per-row witness script** for both arms (A: absence of `[DPRICE]`/`[ORDER]`, sha; B: the echoes of §1).
- Not needed: `--config` (named points only).

## 7. Predictions (registered with their inputs)

- **P1 Realtime content delay (H).** v0.2.0 holds every flow behind tunnel-wide order. VM2 measured the two steps: tunnel-wide →
  per-flow H = ∞ (content d_mean 47.5 → 43.0 ms, `content-null2` vs `ohold-vm2` arm A) and H = ∞ → 0 (43.0 → 32.5 ms,
  Δ ln −0.235, beyond its band, `ohold-vm2`). VM1 main now sits at 23.5 ms. Predicted RT-H Δ ln d̄ −0.2 to −0.5 (the two steps
  sum to −0.38 on VM2), so ΔU = +10 to +25 at δ = 50. The U band depends on v0.2.0's VM1 spread (p0): at VM2's pre-0096 sd and
  n = 16 it is ≈ 50 × 0.20 = 10, so WINS resolves at the predicted low end; if VM1's tunnel-wide spread is near its H = 0 spread, by
  far more. The λ term costs ≈ λ_RT × 0.0006 (σ, `reg-delivery-price.md` §2), about 0.08 at λ = 125: negligible.
  RT-H rate: the same order (with a rate the whole loaded-ping rise on main was the in-order hold, `direction.md` seat map).
- **P2 Realtime content delay (S).** VM2: H = 0 alone −0.04 (inside band, `ohold-vm2`); tunnel-wide → per-flow plus H = 0
  87.6 → 71.6 ms (`content-null2` vs `tdrain` RT-S A), Δ ln −0.20. Predicted −0.04 to −0.25: ΔU +2 to +12; resolved only if VM1's
  S spread is well under VM2's (the RT-S n addendum).
- **P3 Realtime ping.** The seat map (VM1, `direction.md`): with a rate the loaded-ping rise is the in-order hold (+13.2 of +12.5 ms
  on 100+50); without a rate the hold is +21 ms of +67 (20+10). H = 0 removes the hold for the ping: ping p50 lower by 10–20 ms on
  RT-H-r and RT-S-n, inside or below the band elsewhere. C3 holds on every Realtime cell.
- **P4 inner TCP (reported).** RT-H: −20 % (PAWS, known limit), below the 0.95 rail. RT-S: unchanged (`ohold-vm2` S +0.021). RT-1p:
  unchanged within its band (no cross-path reordering on one path, so no PAWS drops) — the first measurement of the known-limits
  claim; a fall beyond the rail falsifies it.
- **P5 Auto and Bulk.** Content delay lower or SAME (per-flow order removes the cross-flow wait, ADR-0096); download goodput SAME
  (H = ∞ per flow, λ = ∞, no ρ seat: the only download-path change since v0.2.0 is ADR-0096's release rule). Every Auto and Bulk
  cell SAME or better. **If B carries the TUN-drain fix:** AU-H-n TRADE (delay ×2.4, `tdrain-vm.md`), BU-H-n U WINS with delay ×1.45
  (Bulk's rail cannot break), AU-H-r / BU-H-r goodput up (`tdseat.md`).
- **P6 no stall, no void.** Every row completes; zero VOID rows.

## 8. What is not tested here

The soak (criterion 4, its own session with a Realtime leg); a both-path or N = 1 outage (the soak's); objects and perf; mismatched
peers (decision 5's refusal is a protocol test, host side).

## 9. Binaries (filled at launch)

| VM | arm | commit | sha256 |
|---|---|---|---|
| VM1 | A | v0.2.0 `abd0f670` | |
| VM1 | B | main at freeze | |

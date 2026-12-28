FROZEN 2026-12-26 20:50 UTC, before any scored row (launch: the coordinator's identity-guard worker). Supersedes the DRAFT line below.

**Frozen arms and binaries.** A = github main `c98f7906e44ea3b84bb89fedd8b9331a93b9f2d5` (docs-only since `fdc8755d`; the TUN-drain fix is NOT merged, so it is in neither arm). B = github `delivery-price` `abeb256802427f9e5fb03b359fbb037e0a28f847` (merged with main `fdc8755d`; CI green, run 51976101885). The code differs in this change only (main's c98f7906 is roadmap text).
Source tars (git archive): A.tar sha256 `dbc38432390ba9aad5494ca16fafbd346a18542cbc79ca631788028f89e1c073`, B.tar `a83678dc20f618f29fc7b160c8c32211c9617cf8996f39468fb2ee45ea253f24` (verified at both ends, both VMs).
Binaries (`--release --locked -p raptorpath --bin raptorpath`, fresh CARGO_TARGET_DIR per VM; identical on VM1 and VM2): A `a13e67b5e19ede949b4de46c5d16572dc095fd1bc20c0deb32af07e5d67dca4a`, B `a5adadc9d701bea08d3099ba7f95f259757e89b9eff019ec218a400a6b37ecdc`.
Cells and VMs as section 2: Realtime H n=28/arm on VM2; Auto H n=20/arm then Bulk H n=12/arm on VM1; rows D4 + `--content-udp 600`, 120 s, `--diag 1`, ABBA. The rig runs the B tree's `tools/soak/intake_rows.sh` for both arms. The row driver records the arm witness per row in `dpw.txt` (`[DPRICE]` lines, `[GIVEUP]` and `[GIVEUP-L]` tallies, last `[CTLD]` per log). Smoke rows (one per arm per VM) ran before the first scored row and are not scored.

DRAFT, NOT FROZEN, NOT LAUNCHED (2026-12-26). The coordinator freezes it before the first scored row and writes later notes in a marked addendum.

# Registration (draft): VM identity guard for the delivery price at lambda = inf (ADR-0098 change (a), branch `delivery-price`) against main

**What this measures.** One change: the delivery-price machinery (per-flow delay anchor, give-up verdict, floor) enters the
engine with lambda = inf at every named point. The host proves it byte-identical in the sim (`sim_preset_identity` 27
traces, `sim_rt_identity`). This guard asks the VM question the sim cannot: does the always-on state (shares recorded per
source seq, the delay fold) cost goodput, content delay or CPU on the real rig. Acceptance of ADR-0098 waits on it.
The change carries its own gauge: `[DPRICE] lambda=inf` at startup, and zero `[GIVEUP]` give-ups and floors. It is an
identity, so the verdict is SAME or a defect; there is no U to win. No finite lambda runs here (that is
`reg-delivery-price.md`).

## 1. Arms

- **A** = github main at launch (the 2026-12-26 head is `fdc8755d` plus the roadmap commits since; the coordinator records
  the sha at launch, and the TUN-drain fix, branch `fix-tun-blocking-drain`, may have merged by then: A is then main with
  it, and B must be rebased on that main or merged with it, so the two arms differ in this change only).
- **B** = github branch `delivery-price` at launch (head after its CI is green; at drafting `abeb2568` on main
  `fdc8755d`; if main has moved, B is the branch merged with the new main).
- One binary per arm per VM, both ends of a row from the same binary, built per RUNBOOK section 3 (`git archive`,
  `--release --locked`, fresh target dir); sha256 of both recorded in the addendum (they differ: the branch commit
  carries `binid: expected-change`).
- No config file and no flag moves lambda: both arms run the named point of the cell's hint.
- **Arm witness, every row (VOID otherwise; a VOID row is not scored and not re-run; a cell with fewer than its
  registered n of valid rows per arm is reported at the n it reached, band rescaled, and goes to the coordinator):**
  - B: both logs carry the startup line `[DPRICE] lambda=inf mu=...` once. A: no `[DPRICE]` line (main has none).
  - B: the sender's log has no `[GIVEUP]` line (the engine prints it only when a count is non-zero, `take_line`), so
    give-ups = 0 and floors sent = 0 on every B row. The per-judgment `[GIVEUP-L]` lines (printed with `--diag 1` at every
    lambda, one per resend judged) are expected on B and every one must read `gave_up=0`; `[GIVEUP]` is the count line. A `[GIVEUP]` line on any B row is a defect, not noise: the
    session stops scoring and goes to the coordinator.
  - `ARM` in each pass dir records the letter and the binary's sha256 (hash only).
- **Row gate** (`content-row2/gate.py`): `recv_reason=marker`, stop margin at least 4 s, UdpNoPorts 0, `content.txt`
  present. A failing row is VOID.

## 2. Rig and rows

- **Rig:** `tools/soak/intake_rows.sh` from the branch tree, forwarded topology (forwarded sender, standing rule), row
  **D4** (one inner TCP download, iperf3) plus the content stream `--content-udp 600` (200 B, paced, one-way), 120 s
  rows, `--diag 1`, `--hint` per cell, no rate limit. This is the row of `content-null2.md`, so its bands apply.
  The rig's own `cpu-{client,server}.txt` (1 Hz tunnel-process ticks and `rpath0` packet counts) and
  `cputh-{client,server}.txt` (per-thread ticks) give the CPU clause.
- **Links:** H = `--p0-rate 100mbit --p1-rate 50mbit`, delays 20 / 40 ms one way, loss 0.5 / 1 % (the soak links). H is the
  cell that stresses the per-packet work (about 15 000 source symbols per second at 150 Mbit/s). The S links are not
  run: the identity holds at every link or at none, and H carries the most per-packet work (the CPU clause).
- **Cells, n per arm, arms in ABBA order on one VM per cell** (row i of a cell: i mod 4 in {1, 0} = A, else B; the two
  arms of a cell never split across VMs):

| cell | hint | n per arm | rows | why this n |
|---|---|---|---|---|
| Realtime H | Realtime | 28 | 56 | `content-null2.md`: at least 27 per arm for the delay band (0.1295 at 23) to fall under the 0.121 rail |
| Auto H | Auto | 20 | 40 | `content-null2.md`: goodput band 0.0765 at 9, about 0.051 at 20; an identity clause "same within the band" is empty if the band is wider than the rail, so n is raised to resolve it (9 would do for the delay band alone) |
| Bulk H | Bulk | 12 | 24 | no content-row band for Bulk; 12 per arm as `release-burst-seat.md` read per cell; the clauses use this session's own band95 and the `direction.md` Bulk floor (goodput 2.1 %, 6-vs-6 across sessions) if wider |

- **Never shorten rows or cut n** (CLAUDE.md).
- **Sessions** (each at most 5 h, on-VM `timeout 17400`, driver refuses a row after 16 000 s, about 205 s a row): the
  Realtime H cell on one VM (56 rows, 3.2 h); Auto H then Bulk H on the other (64 rows, 3.6 h); the two VMs in parallel.
  Realtime bands were measured on VM2: put Realtime H there; Auto and Bulk read at the wider of the stored band and
  the session's own. Each session has an on-VM waiter writing `ENDED` after the chain exits and a VM-side until-loop;
  clean = `CHAIN-DONE`, every `rc=0`, `DRIVER-DONE`. VM idle before and after (no `raptorpath`, no `rp-*` netns, no
  lock). Copy and scrub as `content-row.md` U3 (content.txt, content-recv.log, content-sent.txt, counters.txt,
  iperf.json, ARM, retrans.txt, cpu-*.txt, cputh-*.txt, every `[DPRICE]` and `[GIVEUP]` line, the last `[CTLD]` of each
  log); the grep for the VM user, host, IP and home must print 0.
- **Preconditions:** none (no rig change: the arms are two binaries; the scorer reads `cpu-*.txt` and `cputh-*.txt`
  that the rig already writes).

## 3. Clauses (per cell; B - A on arm means; band95 = the 95 % half-width of a difference of two arm means)

Bands: `content-null2.md` band95 scaled by sqrt(23/n) where it has one (Realtime H n 28: ln_gp 0.0401, ln_d_mean 0.1174,
sigma 0.0003; Auto H n 20: ln_gp 0.051, ln_d_mean 0.143, sigma 0.0005 (scaled from the n = 9 values 0.0765, 0.214)), else
the session's own band95; if the session's is wider, the wider is used.

- **C0, arm witness** (section 1).
- **C1, goodput (the STOP row, inner TCP):** |Delta ln_gp| inside the cell's band95, so SAME. An identity is a two-sided test:
  a drop below the band is a regression, a rise above it is unexplained and also reported. Outside the band: the
  change is not an identity, to the coordinator. Rail for reference: ln 0.95 = -0.0513.
- **C2, content delay:** |Delta ln_d_mean| inside the cell's band95, SAME. Rail for reference: +0.121 Realtime, +0.223 Auto.
  Delta sigma reported against its band.
- **C3, CPU per arm (reported, with a bound).** Per row: the busiest thread's CPU share of one core (`cputh-*.txt`
  ticks over the loaded window, thread name and share, for client and server) and the tunnel process's CPU per
  `rpath0` packet (`cpu-*.txt` ticks per tx+rx packet). Per cell: arm means and the difference B - A.
  - **Bound.** No CPU null exists in the repository (the content-row nulls are goodput and delay), so the bound is the
    session's own: the 95 % half-width of the difference of arm means from the A rows' pooled row-to-row sd,
    t(0.975, 2n - 2) * sd_pooled * sqrt(2/n), the form the stored bands use. A CPU difference beyond it is reported as a
    change and goes to the owner with its thread name; a difference inside it is SAME. No fixed percentage, because any
    percentage would be a constant without provenance.
  - **Prediction (P1):** B adds one allocation-free arena append and a fold per first-sent source seq and a clock read
    per read packet on the TUN path; no thread, wake or syscall is added. Confound: with `--diag 1` B also formats one `[GIVEUP-L]` line per judged resend, which A does not; the resends are 0.35-0.57 % of symbols, so the cost is small, and a CPU difference beyond the bound is re-read on the busiest-thread share before it is attributed to the always-on state. Predicted: inside the band on every cell
    (the sim's `alloc_per_symbol` and `hotpath_pin` hold on the host).
- **C4, absolute (every B row):** `[DPRICE] lambda=inf` present, no `[GIVEUP]` line, no `[GIVEUP-L]` with `gave_up=1`, no `floor_rx`/`floor_late` above 0 in the last `[CTLD]` (section 1). Any failure is a defect.

**Verdict.** SAME if C1 and C2 hold on all three cells and C4 holds on every B row; CPU reported with its bound. Any C1 or
C2 clause outside its band, or any C4 failure, is not an identity and goes to the coordinator; no merge reading is
made on this guard alone. Reported, not scored: d_p50, lost, reorder, retrans (inner RetransSegs), late counts,
d_p95/p99 (heavy-tailed, no verdict, `content-null2.md`).

## 4. Order of work

Not launched. When the TUN-drain fix has merged, A and B move with main (section 1); the guard is then one change
against main again. It does not wait behind any VM session of a different registration: it runs when a VM is free,
one change per session.

## 5. Host evidence before launch

`sim_preset_identity` (27 traces) and `sim_rt_identity` byte-identical to github main, the CI `sim` job, the deny
lists, ledger render and cover checks: recorded in the delivery-price report of 2026-12-26 (branch head at its
CI-green sha).

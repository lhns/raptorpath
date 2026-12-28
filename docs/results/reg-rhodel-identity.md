FROZEN 2026-12-27 04:02 UTC, before any scored row (launch: the coordinator's identity-guard worker). Smoke rows (one per arm per VM) run before the first scored row and are not scored.

**Frozen arms and binaries.** A = github main `f5174b5cbd9d4edbda189e295480fb8b227e2446` (delivery price merged, roadmap since). B = github `rho-seat-delete` merge commit `e1ea3cff4f806ff839298323e41b03575dc957c0` (the branch `ee3cc916` merged with main `f5174b5c`; CI of the branch head is the check, the row tool changes pushed after this commit touch `tools/l1`, ADR text and docs only, no Rust, no `tools/soak`, so the binary and the rig are those of this commit). The code differs in this change only (main's own commits since the branch point are roadmap and docs).
Source tars (git archive): A.tar sha256 `85d6250bb29d930288b831d017e76c78959933e1c54d084af713f19b365f1ffd`, B.tar `b919d3cbdfd385440e0ccca49377a1df988a4af8c3c45ec4bcd739f06022b1df` (verified at both ends, both VMs).
Binaries (`--release --locked -p raptorpath --bin raptorpath`, fresh CARGO_TARGET_DIR per VM): A `a5adadc9d701bea08d3099ba7f95f259757e89b9eff019ec218a400a6b37ecdc`, B `bda9fd36b34cbbe2680aebc1996b93ff8ace407ef355c0ec08cdcf7dd119ed44` (VM2; VM1 builds after its previous session ended and its launcher aborts if either differs: expected.sha).
The rig runs the B tree's `tools/soak/intake_rows.sh` for both arms. The row driver records the arm witness per row in `dpw.txt`.

# Registration: VM identity guard for deleting the rho < 1 seat (ADR-0098 change (b), branch `rho-seat-delete`) against main

Modelled on `reg-dprice-identity.md` (same rig, rows, cells, bands, ABBA order).

**What this measures.** One change: the retention dial and the whole rho < 1 seat go (the shed, the give-up age D(delta), the
evicting receiver hold, `--window-reliable`, `window_reliable` in the config, the seat's branches and state). At every named
point rho was already 1 (ADR-0090), so the host proves the change byte-identical in the sim (`sim_preset_identity`,
`sim_rt_identity`). This guard asks the VM question the sim cannot: does the deleted code, which never ran at rho = 1,
leave goodput, content delay or CPU unchanged on the real rig. It is an identity: the verdict is SAME or a defect; there is no U
to win. B should cost the same CPU or less.

## 1. Arms

- **A** = github main, B = github `rho-seat-delete` (frozen above). One binary per arm per VM, both ends of a row from the same
  binary, built per RUNBOOK section 3. No config file and no flag moves anything: both arms run the named point of the cell's hint.
- **Arm witness, every row (VOID otherwise; a VOID row is not scored and not re-run; a cell with fewer than its registered n of
  valid rows per arm is reported at the n it reached, band rescaled, and goes to the coordinator):**
  - both arms: both logs carry the startup line `[DPRICE] lambda=inf mu=...` once (both binaries have the delivery price now).
  - B: the log carries no `[SHEDH]` line (the shed hold's gauge, deleted with the seat); the process started (it rejects nothing
    at startup: no retention flag is passed, so the removed-flag error cannot fire).
  - both arms: the sender's log has no `[GIVEUP]` line (zero give-ups, zero floors; lambda = inf); every per-tick `[GIVEUP-L]`
    line (printed with `--diag 1`) reads `gave_up=0`.
  - `ARM` in each pass dir records the letter and the binary's sha256 (hash only).
- **Row gate** (`content-row2/gate.py`): `recv_reason=marker`, stop margin at least 4 s, UdpNoPorts 0, `content.txt` present.
  A failing row is VOID.

## 2. Rig and rows

- **Rig:** `tools/soak/intake_rows.sh` from the B tree, forwarded topology (forwarded sender), row **D4** (one inner TCP
  download, iperf3) plus the content stream `--content-udp 600` (200 B, paced, one-way), 120 s rows, `--diag 1`, `--hint` per
  cell, no rate limit: the row of `content-null2.md`, so its bands apply. CPU from the rig's `cpu-{client,server}.txt` and
  `cputh-{client,server}.txt`.
- **Links:** H = `--p0-rate 100mbit --p1-rate 50mbit`, delays 20 / 40 ms one way, loss 0.5 / 1 %. H carries the most per-packet
  work (the CPU clause); the S links are not run (the identity holds at every link or at none).
- **Cells, n per arm, ABBA order on one VM per cell** (row i of a cell: i mod 4 in {1, 0} = A, else B):

| cell | hint | n per arm | rows | VM | why this n |
|---|---|---|---|---|---|
| Auto H | Auto | 20 | 40 | VM2, first | as `reg-dprice-identity.md`: goodput band about 0.051 at 20 resolves the clause |
| Bulk H | Bulk | 12 | 24 | VM2, second | as `reg-dprice-identity.md`: the session's own band95 and the `direction.md` Bulk floor if wider |
| Realtime H | Realtime | 28 | 56 | VM1, after its previous session ended | `content-null2.md`: at least 27 per arm for the delay band to fall under the 0.121 rail |

- **Never shorten rows or cut n.** Each session at most 5 h (on-VM `timeout 17400`, driver refuses a row after 16 000 s, about
  205 s a row). VM2: Auto H then Bulk H (64 rows, 3.6 h). VM1: Realtime H (56 rows, 3.2 h) starts from an on-VM launcher that
  waits for the previous session's `ENDED` and for its processes, namespaces and lock to be gone, builds, checks the binary
  sha256 against VM2's, runs one unscored smoke row, then the chain. Realtime bands were measured on VM2 and this cell now runs
  on VM1: its band is the wider of the stored one and the session's own. Each session writes `ENDED` only after the chain
  exits; clean = `CHAIN-DONE` in `chain.log`, `s1 rc=0`, every `driver.log` row `rc=0`, `DRIVER-DONE`.
- **Copy and scrub** as `content-row.md` U3 (content.txt, content-recv.log, content-sent.txt, counters.txt, iperf.json, ARM,
  retrans.txt, cpu-*.txt, cputh-*.txt, every `[DPRICE]` and `[GIVEUP]` line, the last `[CTLD]` of each log); the grep for the
  VM user, host, IP and home must print 0. VMs idle after (no `raptorpath`, no `rp-*` netns, no lock).

## 3. Clauses (per cell; B - A on arm means; band95 = the 95 % half-width of a difference of two arm means)

Bands: as `reg-dprice-identity.md` section 3 (`content-null2.md` band95 scaled by sqrt(23/n): Realtime H n 28: ln_gp 0.0401,
ln_d_mean 0.1174, sigma 0.0003; Auto H n 20: ln_gp 0.051, ln_d_mean 0.143, sigma 0.0005; Bulk H: the session's own); if the
session's own is wider, the wider is used.

- **C0, arm witness** (section 1).
- **C1, goodput (the STOP row, inner TCP):** |Delta ln_gp| inside the cell's band95, SAME. A drop below the band is a
  regression, a rise above it is unexplained and also reported. Outside the band: not an identity, to the coordinator.
  Rail for reference: ln 0.95 = -0.0513.
- **C2, content delay:** |Delta ln_d_mean| inside the cell's band95, SAME. Rail for reference: +0.121 Realtime, +0.223 Auto.
  Delta sigma reported against its band.
- **C3, CPU per arm (reported, with a bound).** Per row: the busiest thread's CPU share of one core (`cputh-*.txt` ticks over the
  loaded window, thread name and share, client and server) and the tunnel process's CPU per `rpath0` packet (`cpu-*.txt` ticks
  per tx+rx packet). Per cell: arm means and B - A.
  - **Bound.** The session's own: the 95 % half-width of the difference of arm means from the A rows' pooled row-to-row sd,
    t(0.975, 2n - 2) * sd_pooled * sqrt(2/n). A difference beyond it is reported as a change with its thread name; inside it is
    SAME. No fixed percentage.
  - **Prediction (P1):** B deletes code that never ran at rho = 1 and a field read per packet on the shed path; no thread, wake
    or syscall changes. Predicted: B costs the same or less per packet, inside the band on every cell. A B cost above the bound
    is a defect finding, not an identity.
  - **Confound, known before launch (smoke rows).** B carries the tick-format `[GIVEUP-L]` (one line per diag tick, commit `2e41ae81`, in the
    branch, not in main); A prints one `[GIVEUP-L]` line per judged resend (smoke Auto H: 36 981 lines on A's client log, 460 on B's). With
    `--diag 1` A therefore formats and writes far more log lines than B. A B cost below A is read first as this logging, not as the deleted
    seat's code; the busiest-thread share and the log-line counts per row (`dpw.txt`) are reported beside the CPU difference. A B cost above
    the bound is not explained by it.
- **C4, absolute (every row, both arms):** `[DPRICE] lambda=inf` present, no `[GIVEUP]` line, no `[GIVEUP-L]` with `gave_up` above
  0, no `floor_rx`/`floor_late` above 0 in the last `[CTLD]`; B: no `[SHEDH]` line. Any failure is a defect.

**Verdict.** SAME if C1 and C2 hold on all three cells and C4 holds on every row; CPU reported with its bound (B at or below A
predicted). Any C1 or C2 clause outside its band, or any C4 failure, is not an identity and goes to the coordinator; no merge
reading is made on this guard alone. Reported, not scored: d_p50, lost, reorder, retrans (inner RetransSegs), late counts,
d_p95/p99 (heavy-tailed, no verdict, `content-null2.md`).

## 4. Host evidence

`sim_preset_identity` (27 traces) and `sim_rt_identity` byte-identical to github main, the deny lists, ledger render and cover
checks, and the CI of the branch head: recorded in the `rho-seat-delete` report (ADR-0098 change (b) section) and the branch's
CI run.

## 5. Launch addendum (2026-12-27, written after the freeze; the frozen clauses and bounds above are unchanged; the section 3 confound note was added from the smoke rows' evidence a few minutes after the first scored row of VM2 started and changes no clause, bound or verdict rule)

- VM2: smoke rows (Auto H, one per arm, unscored) passed the arm witness (A and B: `[DPRICE] lambda=inf` on both logs, no `[GIVEUP]`, no `[SHEDH]`, `gave_up=0`). Scored chain started 04:10 UTC: Auto H n 20 then Bulk H n 12, 64 rows, expected end about 07:50 UTC, marker `~/rhoid/ENDED` on VM2.
- VM1: Realtime H n 28 (56 rows) from an on-VM one-shot launcher (`~/rhoid/launch1.sh`), waiting for the previous session's `ENDED`.

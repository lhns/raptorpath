FROZEN 2026-12-25T14:51:11Z, before any scored row

# Registration (DRAFT, frozen at the first scored row): the order hold H = 0 at the Realtime point (ADR-0097) against main

One change per session (CLAUDE.md): this proof tests one change, the Realtime named point's H moving from ∞ to 0
(commit 2 of branch `order-hold`). Commit 1 of the branch (H as a dial, every point at ∞) is proven identical to main
on the host (§7) and is not what is scored. Nothing here is launched by the worker; the coordinator freezes this file
before the first scored row and writes later notes in a marked addendum.

## 1. Arms

- **A** = github main at launch (today `74d5cb1c`: ADR-0096 merged, wire v13).
- **B** = github branch `order-hold` at launch, head commit `1b2b74ff` (= main + ADR-0097: H as a dial resolved from the
  named point, the per-flow hold term in `net/flow_order.rs`, `[CTLD] flow_ahead/flow_late`, Realtime H = 0). No wire
  change: A and B are both v13, so a mismatched pair would connect; the driver runs both ends from one binary per row.
- **Build.** Each arm on each VM from a `git archive` tree, `--release --locked`, fresh target dir (RUNBOOK §3); record
  both sha256s per VM in §8 (B's must differ from A's: the receiver code changed, `binid: expected-change` on the branch).
- **Arm witness, every row (VOID otherwise; a VOID row is not scored and not re-run; a cell with fewer than its registered n of valid rows per arm is reported at the n it reached, with its band rescaled, and goes to the coordinator).**
  - B: the server log has `[ORDER] hold_s=0` at Realtime and `[ORDER] hold_s=inf` at Auto/Bulk, and its `[CTLD]` lines
    carry `flow_ahead=` and `flow_late=`.
  - A: no `[ORDER]` line, no `flow_ahead=` field.
  - `ARM` in each pass dir records the arm letter and the binary's sha256, hash only (driver).
- **Row gate** (`ohold-vm/gate.py`, the null session's `content-row2/gate.py` unchanged): every row `recv_reason=marker`, stop margin ≥ 4 s, UdpNoPorts 0, content.txt present. A failing row is VOID.

## 2. Rig and rows

- **Rig.** `tools/soak/intake_rows.sh` from the branch tree (identical to main's: the branch does not touch `tools/soak`),
  the forwarded topology, row **D4** (one inner TCP download, iperf3, forwarded sender) plus the content stream
  `--content-udp 600` (200 B, paced, one-way, 110 s), 120 s rows, `--diag 1`, no rate limit. This is the row of the
  content-row null bands (`content-null2.md`), unchanged.
- **Links.** S = `--p0-rate 20mbit --p1-rate 10mbit`, H = `--p0-rate 100mbit --p1-rate 50mbit`; both with the soak
  delays 20 / 40 ms one-way and loss 0.5 / 1 %.
- **The STOP row is the same row's inner TCP.** The D4 download is an inner TCP connection through the tunnel, and its
  goodput is `ln_gp` of the content-row scorer. Its band is measured on exactly this row (`content-null2.md`); a separate
  download-only row would have no band. Its retransmits (`retrans.txt`, TCP RetransSegs of the sending namespace) are
  read beside it.

| cell | VM | arms | passes (ABBA) | rows | est. time (about 205 s a row) | scored? |
|---|---|---|---|---|---|---|
| Realtime S | VM2 | A, B | 48 (24 per arm) | 48 | 2.7 h | yes |
| Realtime H | VM2 | A, B | 56 (28 per arm) | 56 | 3.2 h | yes |
| Auto S, Auto H, Bulk S, Bulk H | VM1 | A, B | 8 (4 per arm) | 32 | 1.8 h | identity controls, reported |

- **n.** content-null2 asks Realtime S 23 per arm and Realtime H at least 27 (its delay band at 23 is 0.1295, above the
  0.121 rail). ABBA quads give 24 and 28.
- **Why the scored cells are on VM2.** The bands were measured there; RUNBOOK §0: all arms of one comparison on one VM,
  and the two VMs' numbers do not compare. VM1 runs only the identity controls, whose verdict is absolute (§4 C1), so
  they need no VM1 band.

## 3. Sessions (each ≤ 5 h, on-VM `timeout 17400`, driver refuses a row after 16 000 s; files in `evidence\release\ohold-vm\`)

- **VM2, chained** (`chain-vm2.sh`): s1 = Realtime S passes 1-48 (`~/ohold/run-s`, about 2.7 h), then s2 = Realtime H
  passes 1-56 (`~/ohold/run-h`, about 3.2 h). Total about 6 h; each session under 5 h.
- **VM1, in parallel** (`chain-vm1.sh`): s1 = Auto S, Auto H, Bulk S, Bulk H, passes 1-8 (`~/ohold/run-c`, about 1.8 h),
  cell order reversed on even passes.
- **Layout** on each VM: `~/ohold/rig/src` (branch tree, for `tools/soak`), `~/ohold/bin/A/raptorpath`,
  `~/ohold/bin/B/raptorpath`, `~/ohold/driver.sh`, `~/ohold/chain-vm{1,2}.sh`, `~/ohold/wait.sh` (writes
  `~/ohold/ENDED`). Before launch: VM idle (no raptorpath, no rp-* netns, no lock). Launch the chain and the waiter with
  `setsid nohup`; watch with a VM-side until-loop on `~/ohold/ENDED`, re-armed hourly. Clean = `chain.log` ends
  `CHAIN-DONE` with every `rc=0` and each `driver.log` ends `DRIVER-DONE`.
- **Copy and scrub** as `content-row.md` U3 (content.txt, content-recv.log, content-sent.txt, counters.txt, iperf.json,
  ARM, retrans.txt, and the last `[CTLD]` and the `[ORDER]` line of each `server.log`); grep for the VM user and home
  must print 0.

## 4. Clauses (B − A, per cell; arm means over the cell's passes)

Bands are the registered null bands scaled to the cell's n, band(n) = band(23)·sqrt(23/n) (`content-null2.md`), or the
session's own band95 (`content_stream.py bands`) if that is wider. Provenance caveat: the null bands were measured on
main `61052dca`, before ADR-0096; arm A here is after it. The wider-of rule is what covers a changed spread:

| cell | ln_gp band | ln_d_mean band | goodput rail (ln 0.95) | delay rail (ln 1.129, Realtime) |
|---|---|---|---|---|
| Realtime S (n 24) | 0.0121 | 0.0793 | −0.0513 | +0.121 |
| Realtime H (n 28) | 0.0401 | 0.1174 | −0.0513 | +0.121 |

- **C0, arm witness** (§1). Any failure: that row is VOID.
- **C1, the knob acts (absolute, every row).**
  - B at Realtime: the server's last `[CTLD]` has `flow_late > 0` and `flow_ahead > 0`, and the content stream's
    `reorder > 0`.
  - A at every point, and B at Auto and Bulk: content `reorder = 0`; B's `flow_ahead = flow_late = 0`.
  - A B-Realtime row failing C1 means the hold did not act there; a B-Auto/Bulk or any A row failing it means the
    identity or the instrument is wrong. Either stops the scoring of its cell and goes back to the coordinator.
- **C2, the delay rail (content):** Δ ln_d_mean < +0.121. Broken: TRADE (owner).
- **C3, the STOP row (inner TCP):** Δ ln_gp > ln 0.95 = −0.0513. Broken: STOP, TRADE for the owner (the inner-TCP cost of
  reordering, ADR-0097's named consequence).
- **Verdict per Realtime cell** (rails held):
  - **WINS** if Δ ln_d_mean < −band and Δ ln_gp > −band;
  - **SAME** if both |Δ| ≤ band;
  - **DOMINATES** if Δ ln_d_mean < −band and Δ ln_gp > +band;
  - otherwise (a metric worse than its band inside its rail) **LOSES on that metric**: no merge without the owner.
  - The change merges on SAME, WINS or DOMINATES at both Realtime cells with C1 holding on every row.
- **Reported, not scored:** σ (`sigma`, resolves a loss change above about 0.05 %; predicted unchanged: H moves no
  data, ρ = 1), `lost`, `d_p50`, `d_lnmean`, `late2..10`, `d_p95/p99/max`, `retrans.txt`, `flow_late` per packet, the
  Auto/Bulk diffs against the borrowed VM2 bands, and U at δ = 50 (resolves only effects of several units).

## 5. Predictions (registered; model arithmetic, stated with its inputs)

Inputs: the soak delays (one-way 20 ms on p0, 40 ms on p1), the 2 : 1 capacity split, the content spacing 1/600 s =
1.67 ms, and the null rows (`content-null2.md`, pre-ADR-0096 main): Realtime H d_p50 40.8 ms (band 0.38), d_mean 48 ms;
Realtime S d_p50 76 ms, d_mean 87 ms; reorder 0 in all 128 rows.

- **P1, reorder (content).** A: 0 in every row. B at Realtime: every content packet that a slower path delivers after its
  flow's successor on a faster one is released late. If placement spreads the content flow over both paths in the 2 : 1
  split and the skew (20 ms plus the queue difference) exceeds the 1.67 ms spacing, that is about 1/3 of 66 000 ≈
  22 000 per row at H; the loss holes alone give the floor, about 0.7 % ≈ 460. Predicted B reorder per row: H 10 000 to
  25 000; S 500 to 25 000 (the S queues may make the paths' delays meet).
- **P2, content delay.** On A (post-ADR-0096) a content packet waits for its own flow's slow-path predecessors: with
  about a third of a 600 pps flow on p1, nearly every p0 packet has one within the 20 ms skew, so the flow is delivered at
  about the slow path's delay (the null's 40.8 ms p50 at H is that). On B, p0 packets go at p0's delay.
  - Realtime H: B d_p50 about 22-26 ms against A about 41; Δ ln_d_mean ≈ −0.45 (range −0.7 to −0.1): **WINS** on delay.
  - Realtime S: the queues dominate (d_mean 87 ms); Δ ln_d_mean ≈ −0.15 (range −0.4 to 0): WINS or SAME.
- **P3, inner TCP (STOP row).** At H = 0 about a third of the download's segments arrive displaced by about the path skew
  (20 ms plus queues), against Linux RACK's initial reordering window min_RTT/4 (RFC 8985 §6.2), about 12-15 ms at this
  rig's inner RTT. So: spurious retransmits early in each row (retrans.txt B > A), window cuts undone by DSACK, the window
  adapting upward. Predicted Δ ln_gp: S −0.02 (range −0.08 to +0.02), H −0.02 (range −0.08 to +0.03). Rail held is
  predicted but not certain: this is the row's job.
- **P4, controls (VM1).** Auto and Bulk B rows: `flow_ahead = flow_late = 0` and reorder 0 in every row (absolute, from
  H = ∞ by construction); every Δ inside the borrowed VM2 band.
- **P5, σ.** Unchanged within its band at every cell (H releases data, it never drops it; ρ = 1).

## 6. What is not tested here

- A finite H between the ends (the law is continuous; the host tests sweep it, no VM point is registered).
- Inner-TCP reordering at Auto or Bulk (H = ∞ there).
- A both-path Realtime outage (`delivery-price.md` §2.5), and any finite lifetime (late counts as lost only for T < ∞).

## 7. Host evidence before launch (filled by the worker)

- **Commit 1 (`53be0aee`, every point H = ∞) is identical to main `74d5cb1c`:** the 27 `sim_preset_identity` socket
  traces (3 hints × ρ both ways × N = 1, 2 × lossy and c2, plus the nodiag cells) are byte-identical, and the CI sim
  list passes with no golden re-capture (Docker, `--cfg tokio_unstable`; `ohdk/out-ohsim1`, `ohdk/out-ohsimmain`).
- **Commit 2 (`612e5f70`, Realtime H = 0):** the 18 Auto and Bulk preset traces stay byte-identical to main, the 9
  Realtime traces move (`ohdk/out-ohsim2`). Loopback through two engines: Realtime N = 1 and N = 2 deliver every packet
  once, with a flow's packet arriving after a later packet of its own flow (within_flow_late 2 and 4); Bulk N = 1 and
  N = 2 keep strict per-flow order. flow_order unit and property tests: H = ∞ arms no timer and equals ADR-0096;
  H = 0 releases every packet on arrival (reliable and evicting buffer); release monotone in H and never more than H
  after arrival on a grid 0..40 ms and ∞; the gap timer test.
- **Commit 3 (`d2e11070`):** one due instant for timer and sweep; Realtime at H = inf strict (N = 1, 2) and Bulk at H = 0 passing its own gap (N = 2, within_flow_late 110) through two engines.
- **Commit 4 (`1b2b74ff`):** the loopback rig asserts the cross-flow overtake at N = 1 only (a repair can fill the seam hole first at N = 2); 3 local repeats of all 7 loopback cases pass.
- **CI:** `612e5f70` ci and binid green; `d2e11070` binid green, ci red on one flaky precondition (fixed in `1b2b74ff`); `1b2b74ff` ci green (run 51794215674; binid did not trigger: tests only, last binid green on `d2e11070`).

## 8. Binaries (filled at launch)

| VM | arm | commit | sha256 |
|---|---|---|---|
| VM2 | A | main 97c7de1b (github main HEAD at launch; supersedes 74d5cb1c in section 1) | 2a4c60bb7992c607a4ef430803f8846384c8db38963dd07a6cc6d43b209b7e48 |
| VM2 | B | 1b2b74ff | e3ec905d70d92008a8121b30e2575af7e2632480cf4647d6bdbc120aabae449b |
| VM1 | A | main 97c7de1b (github main HEAD at launch; supersedes 74d5cb1c in section 1) | 2a4c60bb7992c607a4ef430803f8846384c8db38963dd07a6cc6d43b209b7e48 |
| VM1 | B | 1b2b74ff | e3ec905d70d92008a8121b30e2575af7e2632480cf4647d6bdbc120aabae449b |

PARTLY FROZEN (rework 2026-12-27, update 2026-12-28; first draft 2026-12-25 in `evidence\regdp\reg-delivery-price.prev.md`, the 2026-12-27 text in `evidence\regdp\reg-delivery-price.pre-s0.md`). **The S0 section (§S0 at the end) is FROZEN as marked there; everything else is still a draft** and the coordinator freezes it before the first scored row (s1) and writes later notes in a marked addendum.

# Registration (draft): the delivery price λ swept at the Realtime point (ADR-0098, route step 4)

**What this measures.** It merges nothing. It gives the owner the measured curve from which Realtime's λ is declared (ADR-0098
decision 3): per λ, the content stream's delivered share σ (the cost) and mean delay (the benefit), the give-up share read from the
engine's own λ*(s) (paper §3.9), and, reported only, the inner-TCP download. One change, the λ dial at Realtime, sampled at three
values from one binary; no arm moves anything but λ.

**What changed from the first draft (advisor review, 2026-12-27).** VM1 and its H = 0 bands (`null-vm1-rt.md`), not VM2's
`content-null2`; the effect size computed first (§2): the steady-row delay benefit is about 0, so RT-H and RT-S are σ cost rows and O1 is the scored benefit row; the inner TCP reported only (owner 2026-12-26: "H 0 is not meant to carry tcp
usually"); the outage row scored on its own null (§3.3); `--config` and decision 5 placed (§6); the tail-sweep pace placed (§6.4);
the objects line restated (§7). **2026-12-28 update:** the 72 % undefined verdicts were a gauge defect (already-acked gap entries printed as NaN; fixed on main, node `model-law-delivery-price`), so the registered λ_m rule stands unrestated and yields λ_m = 124.45 (§1); §6.1 and §6.2 are resolved; s0 is RT-S and O1-S only, 24 rows (§S0).

## 1. Arms and binary

- **One binary for every arm of s1-s3:** github main after ADR-0098 change (b) (the ρ < 1 seat deletion, branch `rho-seat-delete`) has
  merged, at launch, built per RUNBOOK §3 (`--release --locked`, fresh target dir), sha256 in §9. It carries ADR-0096 (per-flow
  order), ADR-0097 (Realtime H = 0), ADR-0098 (a) and (b): every named point λ = ∞, one decider on a hole (no ρ < 1 seat), the
  tick-format `[GIVEUP-L]` (one line per diag tick, commit `2e41ae81`). (§6.1 was a gauge fix, already on main.)
- **λ per arm by config file:** `delivery_price = <λ>` in a TOML passed with the global `--config` to both ends; both ends of a row
  run the same file. The CLI's `--psk-file` and `--protocol-hint` stay on the command line (the file is the base, the CLI the
  overlay; `config.rs` `resolve`).
  - **A: λ = ∞** (no file: the named point).
  - **B0: λ = 0**, the formula's lower end (m_λ = 1 + 1/δ = 1.02 at δ = 50: a resend is worth only its throughput).
  - **Bm: λ = λ_m = 124.45**, a sample point inside the populated band. **Rule (as first registered, not restated):** λ_m is the
    median of the multiset of the data sender's judged resend verdicts (D4: the client log), the λ* of every listed entry (kept and
    given-up together; all kept at λ = ∞), with `nan` and `neg` seqs counted below every λ ≥ 0; no λ_m if `nan + neg` are half or
    more. Seqs with NO flow terms ("stale": the cumulative ack had passed the gap entry; never resent, G = 0 at every λ) are not
    verdicts on a resend and are out of the denominator; the gauge printed them as `nan` (defect, fixed on main: `[GIVEUP-NS]`).
    - **Value, re-read 2026-12-28** from the 28 stored VM1 Realtime H rows, client log, per-seq format
      (`evidence\release\rhoid-vm1-giveupL\giveupL-all.txt.gz`, script `evidence\regdp\s0\gscore.py lm`): 411 634 lines, of which 290 851 have
      no shares (lstar NaN with d_us and dbar_us NaN) and are removed; judged 120 783 = 120 777 listed + 6 `nan` (a share term without
      a measured anchor) + 0 `neg`. `nan + neg` = 0.005 % < half, so the rule yields **λ_m = 124.446 -> 124.45** (p10 109.4, p90 145.8).
      Cross-check, an inference only: the 28 tick-format rows (their `nan` includes the no-share seqs and cannot be split) with `nan`
      read as stale give 124.454. Server log (reported only): 139.6. This equals the median of the defined values the first redraft
      proposed, so the redraft's "restated rule" is dropped.
    - Provenance: λ_m is a sample point of the curve, not a threshold; no clause is judged against it. The value is a property of the
      stored RT-H rows; s0 additionally reports each cell's own A-row λ* median (RT-S, O1-S), not used.
- **Arm witness, every row (VOID otherwise; not scored, not re-run).** Both logs carry `[DPRICE] lambda=inf` (A), `lambda=0`
  (B0) or `lambda=<λ_m>` (Bm), and `[ORDER] hold_s=0`. `ARM` in each pass dir records the arm and the binary's sha256 (hash only).
  `meta.txt` records `config=<file>` (A: `none`).
- **Row gate** (`content-row2/gate.py`, unchanged): `recv_reason=marker`, stop margin ≥ 4 s, UdpNoPorts 0, content.txt present.

## 2. Effect size first

The law gives up only resends (paper §3.9), and at H = 0 no content packet waits behind another's hole, so a give-up moves only the
given-up packet itself: it leaves the delay mean and costs one delivered packet. With N content packets per row, K of them closed by
a resend, arriving at d_r against the row mean d̄:

```text
   Δ ln d̄   ≈   −(K/N) · (d_r/d̄ − 1)            Δσ   ≈   −K/N            (B0: every listed resend given up)
```

| input | value | provenance |
|---|---|---|
| N | 66 000 | 600 pps × 110 s (`content-row.md` §2) |
| K/N, first draft | 0.0016–0.0029 | resend-closed `rtx_n` per source symbol on H = ∞ soak-link rows (`giveup-rule.md` §4) |
| K/N, VM1 RT-H (used) | ≤ 0.00064 (42 of 66 000) | content packets later than 3 × p50 = 66.9 ms, `late3` 41–43 per row (`rhoid-bands-vm1-rt.txt`); a resend reaches d ≈ 3.5 d̄ (below), so every resend-closed content packet is in `late3`; an upper bound |
| d_r / d̄ | ≈ 3.5 | λ* = δ·(d/d̄ − 1) − 1 with the stored 0>1 p50 λ* = 124.8 (§1) |
| d̄ | 23.5 ms | VM1 RT-H content d_mean (`null-vm1-rt.md`) |

- **VM1 Realtime H (B0):** Δ ln d̄ ≈ −0.00064 × 2.5 = **−0.0016** (range −0.0013 at d_r = 67 ms to −0.0024 at 100 ms);
  Δσ ≈ **−0.0006**. In U at δ = 50: +0.08 units of delay against λ_eval·0.0006 of delivery, break-even at λ_eval ≈ 125 (the law's own
  break-even, by construction).
- **The steady-row delay benefit is about 0.** −0.0016 in ln is 0.04 ms on 23.5 ms. It is an upper bound (`late3` counts every
  packet past 67 ms, not only resends), and at
  VM1's ln d_mean sd 0.0028 (`null-vm1-rt.md`) a band equal to it needs n = 33 per arm, which is a coin flip at the predicted
  value (`direction.md`). On VM2 (band95 0.13) it is 50–100× under the band. **So RT-H and RT-S are cost rows: σ (delivered
  share lost) is scored, delay is reported with its band.**
- **The cost resolves.** VM1 RT-H content `lost` sd 5.6 packets per row (σ 1.0000): B0 adds 12–42 lost packets per row (42
  × the reachable share 0.28–1), Bm about half (6–21). n for Bm's low end (§4) is 12 per arm.
- **On VM2 even σ would be marginal** (σ band 0.0003–0.0004, `content-null2`, against 0.0002–0.0006). So this sweep runs on VM1.
- **Outage (O1, §3.3).** The stranded burst is larger per row. Content on path 0 ≈ 400 pps; stranded ≈ 0.25–0.4 s of it
  (the r-rows' 560–1 040 tunnel resends in the cut's first 3 s at 2 500–4 200 source symbols/s, `giveup-rule.md` §4) ≈ 100–160
  content packets, each resent 0.2–1 s late at λ = ∞. Against N·d̄ ≈ 66 000 × ~0.07 s: Δ ln d̄ (B0) ≈ **−0.004 to −0.035**, plus
  the steady term. Its spread is unknown (no O1 row with content exists; the 30 s on path 1 alone carries an iperf held at 18 Mbit/s
  over a 10 Mbit/s path, a common-mode load both arms share), so its n comes from its own null (§3.3).
- **The 72 % `nan` share is not in these numbers.** It was the stale gap entries of the gauge (2026-12-28 finding): the law reaches
  every real resend, so §2's effects are not scaled down; K/N above is a bound on the resends themselves.

## 3. Rig, rows and cells (VM1)

- **Rig.** `tools/soak/intake_rows.sh` from the binary's tree (with §6.2's `--config`), forwarded topology, row **D4** (one inner
  TCP download, iperf3) plus `--content-udp 600` (200 B, paced, one-way), 120 s rows, `--diag 1` (`[GIVEUP]`, `[GIVEUP-L]`,
  `[CTLD]`), `--hint realtime`, no rate limit.
- **3.1 RT-H** = `--p0-rate 100mbit --p1-rate 50mbit`, 20 / 40 ms one-way, loss 0.5 / 1 %. The identity guard's cell: its bands
  apply. Close to unqueued (content d_p50 22.3 ms, d_p99 43.5 ms), so λ acts by band membership (ledger C14, DEGENERATE):
  the **cost row** (σ scored, the λ* curve, C2; delay reported, §2).
- **3.2 RT-S** = `--p0-rate 20mbit --p1-rate 10mbit`, same delays and loss: standing queues, where the cut age moves continuously
  with λ and the λ* distribution is broad. No VM1 band exists; s0 measures it. **Cost row** (σ scored; delay reported with its band).
- **3.3 O1-S** = row **O1** (iperf held at 18 Mbit/s, path 0 dark both ways for 30 s from t = 40 s, path 1 alive) on the S links with
  `--content-udp 600`: the stale-resend cut that λ = ∞ cannot make. **Benefit row, scored on its own null:**
  - **The null.** No O1 row with content exists on either VM. s0 runs O1-S at λ = ∞ only (one binary), 12 rows; the within-arm
    sd of ln d_mean over those rows is the null spread, as `null-vm1-rt.md` took the within-arm sd of the identity cell (pairing
    by quad bought nothing there: lag-1 autocorrelation not significant). In s3 the band is the wider of this s0 band rescaled to
    s3's n and s3's own pooled band.
  - **Its predicted effect** is read from s0's own per-packet delays (`content-recv.txt`, copied for s0 only): per row, the content
    packets later than m_λ·d̄ (d̄ = that row's content mean before the cut) whose send time lies between the cut and the first
    later-sent packet delivered via path 1 (the stranded set; arrival order identifies it), removed from the mean: Δ ln d̄(λ). A
    prediction, not a clause.
  - Why s0 has 12 rows: the content-null's own sizing stage (6 + 6 passes) whose sd set the later n; with 11 df the sd's 95 %
    interval is wide, so n is computed from its upper 95 % confidence limit (chi-square), not the point value.
- **Copy and scrub** as `content-row.md` U3, plus every `[GIVEUP*]`, `[DPRICE]` and the last `[CTLD]` line of both logs, and for
  s0's O1 rows `content-recv.txt`; the grep for the VM user, host, IP and home must print 0.

## 4. Sessions (VM1; RUNBOOK §0)

n rule: per scored metric, the smallest n per arm with t(2n − 2)·sd_up·√(2/n) ≤ the smallest predicted effect the cell must show
(the cost at Bm's low end; O1's benefit at B0's low end), sd_up = the 95 % upper confidence limit of the null sd at its own df
(script `evidence\regdp\nsize.py`).

| session | cell | arms (rotation A, B0, Bm / B0, Bm, A / Bm, A, B0) | n per arm | rows | est. at 205 s | scored? |
|---|---|---|---|---|---|---|
| s0 | RT-S, O1-S | A only | 12 rows per cell | 24 | 1.4 h | gauge + nulls: RT-S sd, O1 sd, window nulls and predicted Δ, λ* curves (§S0, FROZEN) |
| s1 | RT-H | A, B0, Bm | 12 | 36 | 2.1 h | σ yes; delay reported |
| s2 | RT-S | A, B0, Bm | from s0 (σ clause) | 3n | — | σ yes; delay reported |
| s3 | O1-S | A, B0, Bm | from s0 (delay clause) | 3n | — | yes |

- **RT-H n = 12 per arm:** content `lost` sd 5.6 per row at 54 df (`rhoid-bands-vm1-rt.txt`), sd_up 6.9, Bm's predicted low end
  +6 packets → n = 12 (band95 5.8 packets). B0's low end (+12) alone would need 4.
- **RT-S, O1-S:** n written in the addendum from s0 before s2/s3 start; the VM hours follow from it (if O1 needs more than two
  sessions, the coordinator decides whether to spend them; n is not cut). s2 and s3 may share a session when 3n + 3n fits.
- Known total: s0 1.4 h + s1 2.1 h = 3.5 h, plus s2 and s3. The s0 binary is main before change (b); if (b) merges before s1, the nulls carry over only while the Realtime identity guard of (b) (`reg-rhodel-rt2.md`) says the ρ = 1 machine is unchanged: open, stated in the addendum.
- Each session ≤ 5 h, on-VM `timeout 17400`, a waiter, a VM-side until-loop; clean = every `rc=0`, `CHAIN-DONE`, `DRIVER-DONE`.
  VM idle before and after.

## 5. Clauses (per scored cell; B − A on arm means; band95 = the wider of the registered and the session's own)

| cell | ln d_mean band | σ band | delay rail | goodput (inner TCP) |
|---|---|---|---|---|
| RT-H (n 12) | 0.0024 (null-vm1-rt, n 12; reported) | `lost` 5.8 packets (σ ≈ 0.0001) | +0.121 | reported |
| RT-S | addendum (s0) | addendum (s0) | +0.121 | reported |
| O1-S | addendum (s0) | addendum (s0) | +0.121 | reported |

- **C0, arm witness** (§1). Failure: the row is VOID.
- **C1, the knob acts and nothing stalls (absolute, every row).**
  - A: no `[GIVEUP]` line, `floor_rx = floor_late = 0`, `gave_up=0` on every `[GIVEUP-L]` tick line.
  - B0 and Bm: verdicts > 0 (`floor_rx` reported: proactive repair can decode a given-up seq before its floor arrives); the row
    completes (gate) and iperf reports its full duration.
  - A failure in an A row means λ = ∞ is not the identity; in a B row, that the knob did not act or the floor stalled. Either stops
    the session's scoring and goes to the coordinator.
- **C2, the law executes as derived (absolute, every B row).** Over the `cls=` lists of all tick lines of a row:
  max(kept) ≤ λ_arm < min(given-up) (give up ⇔ λ < λ*(s); `nan`, `neg` seqs sit in no list), and per line `gave_up` equals the
  number of given-up entries. A single violation is a defect, not noise.
- **C3, cost (σ), RT-H, RT-S, O1-S:** Δσ against its band, reported with sign. Predicted below the band at B0 and Bm on every cell
  (P2). σ above A is a defect finding (a give-up cannot add delivery).
- **C4, benefit (delay), O1-S:** Δ ln d_mean against its band; predicted negative (P3). On RT-H and RT-S reported with its band
  (§2). On any cell a rise beyond the band is a defect finding (a give-up cannot add delay at H = 0, except through the floor).
- **C5, delay rail (content), every cell:** Δ ln d_mean < +0.121. Broken: TRADE.
- **No merge verdict.** The output is the curve, per cell: for λ ∈ {0, λ_m, ∞} the arm means and bands of σ, ln d_mean, content
  ln_gp, the verdict count, the given-up share and the unreachable (`nan` + `neg`) share, each B − A marked inside or outside its band.
- **The give-up curve at every λ at once.** From the A rows, the survival of the defined λ*(s): the share of verdicts a value λ gives
  up is the share with λ*(s) > λ, printed with the `nan` + `neg` share in the denominator and per class (0>0, 0>1, 1>0, 1>1), no
  tolerance constant. On the stored RT-H rows: 27.5 % of client verdicts at λ ≤ 61.5, 26 % at 100, 4.5 % at 140, 0.1 % at 180.
- **Reported, not scored:** the inner-TCP download (ln_gp, `retrans.txt`; λ is tunnel-wide and gives up the download's packets
  too, which the inner TCP then resends late, paper §3.9 Open; at Realtime it is a known limit, not a clause); U = ln g −
  50·ln d_mean + λ_eval·ln σ at λ_eval ∈ {0, λ_m} (the consistency check: at λ_eval = 0 arm B0 should score highest, at λ_m arm Bm,
  within U's band; at RT-H that band is 50 × 0.0024 ≈ 0.12 at n = 12 against a predicted +0.08, so it does not resolve there,
  and only O1 can show it); `floor_late` (spurious judgments turned into
  give-ups); the law-against-score divergence (content flow's k-weighted `dbar_us` against the row's d_mean); d_p50, lost, reorder,
  late counts, d_p95/p99; O1's verdicts during the outage.

## 6. Preconditions (each its own commit)

### 6.1 The undefined verdicts: RESOLVED 2026-12-28 (gauge defect, no fix needed to the law)

With two paths about 92 % of the gap entries reaching the verdict are stale (the cumulative ack had passed the seq; it is dropped
right after by the "not in store => acked" arm and never resent). Their empty share set gave G = 0 (no action at any λ) but printed
NaN. Branch `fix-giveup-shares` (merged to main): such entries print `[GIVEUP-NS]`, `[GIVEUP-L]` counts only seqs with terms and gains
`k=`; legitimate NaN remains 0.005 % (client) / 0.12 % (server). The law was reachable all along; no engine behaviour change. The
rho-seat-delete tick format has no such split yet (open on that branch): its `nan` includes stale seqs; `gscore.py` takes an optional
`stale=` field and otherwise flags the row `stale_split = False`.

### 6.2 Rig: `intake_rows.sh --config`: RESOLVED, on main (merge of `rig-config`); no cherry-pick of `70ee6565` needed.

### 6.3 Scorer

Reads `[DPRICE]`, `[ORDER]`, the last `[GIVEUP]`/`[CTLD]` of BOTH logs (the receiver's floors are in the server's `[CTLD]`) and every `[GIVEUP-L]` line (seq-old, seq-new with `[GIVEUP-NS]`, or tick format) of the data sender's log (`cls=` lists per
class, `nan`/`neg` as counts), prints per row the verdicts, `floor_rx`, `floor_late`, the C2 check, the defined λ* multiset and the
unreachable share, and λ_m by §1's rule; `content_stream.py bands` for σ, ln d_mean, ln_gp (the arithmetic mean is already its
`ln_d_mean`). For s0 O1 rows, the outage windows and the predicted Δ ln d̄(λ) of §3.3 from `content-recv.txt` (§S0 fixes the operational form). Kit: `evidence\regdp\s0\gscore.py` (`lm`, `row`, `tree`) with its tests `test_gscore.py` (stored lines and synthetic rows).

### 6.4 Not preconditions of the sweep, recorded for change (c)

- **ADR-0098 decision 5 (protocol version).** A finite named point must bump the protocol version or refuse an older peer: a v13
  peer built before ADR-0098 ignores `WindowFloor` and stalls on the first give-up. That is a precondition for **change (c)** (the
  finite Realtime named point), not for this sweep: here both ends run one binary and λ is set by config on both, so no older peer
  meets a finite λ.
- **The tail-sweep pace (paper §3.9 Open: a lost tail given up one seq per sweep, 314 of 598 left after 30 s in
  `sim_delivery_price`).** It binds only where no seq above the tail is delivered: N = 1 outages, both-path outages, the end of a
  stream. O1 keeps path 1 delivering, so every stranded seq has delivered seqs above it and gap reports name it; the stored
  Realtime O1-like rows judged 560–1 040 resends in the cut's first 3 s (`giveup-rule.md` §4, r3/r10/r30), which is gap-report pace,
  not sweep pace. **So no fix is needed before this sweep.** It is needed before change (c) ships and before the soak's Realtime
  leg runs a both-path or N = 1 outage at a finite λ (a slowly given-up tail stays in the retransmit buffer and is resent stale
  when the path returns: exactly what λ exists to prevent). One-line form, acting only when a verdict gives up, so an identity
  at λ = ∞ by arithmetic (μ = 0, nothing is given up, the walk stops at its first seq), with no test on λ:

  ```text
     a tail-sweep fire walks the retransmit buffer upward from first(), each seq under its own path's flight test and the verdict,
     and stops at the first seq it resends, the first seq whose flight is not yet judged lost, or the end of the buffer
  ```

  It adds no constant (the sweep's clamp(2·SRTT, 25, 100 ms) stays recorded debt). Its own fix branch, own test (a 598-seq lost
  tail at λ = 0 given up in one fire, N = 1), λ = ∞ traces byte-identical.

## 7. Predictions (registered with their inputs)

Inputs: §2's table; one-way 20 / 40 ms, 2 : 1 split; VM1 RT-H d̄ 23.5 ms, σ 1.0000, late3 42 per row; stored λ* classes (§1).

- **P1, λ* (A rows).** RT-H: as stored, 0>1 dominant at p50 ≈ 125, 0>0 ≈ 86, 1>0 ≈ 128–192; `nan` share ≈ 0 % (0.005 % client), the
  stale share 70 % of the raw gap entries (reported separately). RT-S: queues enter both d and d̄; classes broader, predicted in [20, 300]. O1: the stranded burst at
  λ* ≫ 200.
- **P2, σ (cost).** A: 1.0000 (VM1 RT-H). B0: RT-H +12 to +42 lost packets per row, Δσ −0.00018 to −0.00064 (the range is the share of late content packets that are resends; every real resend is reachable, the 72 % `nan` having been stale gap entries); Bm about half of B0's. RT-S larger (more late
  content). O1 B0: −0.0015 to −0.0025 more (the stranded set). Outside the band at B0 and Bm on RT-H; at B0 on every cell.
- **P3, delay (benefit).** RT-H B0: Δ ln d_mean −0.0004 to −0.0024 (inside its band at n = 12; reported). O1 B0: −0.004 to
  −0.035. RT-S: inside its band (reported). No delay rise beyond a band on any cell.
- **P4, inner TCP (reported).** B0 hands the download 0.1–0.5 % extra loss: its goodput falls, by more than the 0.95 rail on RT-H
  and RT-S (a loss-based inner TCP at 60–90 ms is held near MSS/(RTT·√p)), unless repair closes most holes first.
- **P5, no stall.** Every row completes; `floor_late` small, not 0 at N = 2.
- **P6, identity.** A rows: zero verdicts given up (λ = ∞).
- **P7, U consistency.** RT-H: at λ_eval = 0, B0's U exceeds A's by at most ≈ +0.08 (50 × 0.0016), inside U's band (0.12 at
  n = 12): not resolved. O1: B0 above A at λ_eval = 0 by 50 × the O1 delay effect (+0.2 to +1.7), resolved if C4 is.

## 8. What is not tested here

- A both-path or N = 1 Realtime outage (§6.4: needs the tail-sweep fix first; the soak's Realtime leg carries it after (c)).
- Objects (perf, the native API): their λ is a value the caller declares for its own hand-over (the native API's setting, perf's
  config; ∞ unless set), not a value the engine selects by traffic kind; ADR-0098's "λ = ∞ by hand-over kind (owner)" is to be read
  this way. The sweep sets λ for the whole tunnel.
- Auto and Bulk (λ = ∞, identity proven on VM1/VM2), first copies and the unsent backlog (outside λ's scope), the one-price forms of
  t_tail and w_bw (their own law changes).
- A finite λ at a mismatched peer (§6.4).

## 9. Host evidence before launch, and binaries

- λ = ∞ identity: ADR-0098 (a) merged on its VM identity guard (`dpid-vm.md`); (b) on its guard (`rhoid-vm.md`, Realtime H on
  VM1 to be added).
- Finite λ in the sim (`sim_delivery_price`, seed 42, λ = 0, Realtime): N = 1 at 10 % loss 560 give-ups; N = 2 asymmetric 1 292
  give-ups, every one with `fast` or age ≥ its own path's threshold, floor_late 0. At 2.5 % loss FEC decoded every given-up seq
  before its floor arrived: expect `floor_rx` small on VM1's 0.5 / 1 % links, and C1 to rest on verdicts > 0.
- Floor chatter: every ack below an owed floor repeats it on every path (2 156 floors for 1 292 give-ups at N = 2, about 20 B
  each); reported in `[GIVEUP] floor_rep`.

| VM | arms | commit | sha256 |
|---|---|---|---|
| VM1 | A, B0, Bm | | |

## S0: the null stage (FROZEN 2026-12-28T02:35Z, before any scored row)

Frozen: this section and the §1 λ_m value. Nothing below is scored against a clause; s0 measures the nulls and the gauge on the
machine that s1-s3 sweep, at λ = ∞.

- **Binary.** github main `9a9b0995a58938fef789313a3d6d8343c2394656` (= 1a70d4aa plus a roadmap-only commit; before change (b); per-seq `[GIVEUP-L]` with `[GIVEUP-NS]`), as
  `git archive` (tar sha256 `433b482dd13618cb356fb23974411f0df1ea4a625dca0c9ea9e889041f6adfc3`, verified on both ends), checked on both ends, built on VM1 `cargo build --release --locked`
  into a fresh target dir; binary sha256 in `ARM` of every pass. One binary for all 24 rows; no `--config` file (λ = ∞ is the named point).
- **Rig.** `tools/soak/intake_rows.sh` of that tree, `--hint Realtime --diag 1 --content-udp 600` (200 B), 120 s rows, S links
  `--p0-rate 20mbit --p1-rate 10mbit` with the script's defaults 20 / 40 ms one-way and loss 0.5 / 1 %. Cell **RT-S** = row D4;
  cell **O1-S** = row O1 (iperf held 18 Mbit/s, path 0 dark both ways 30 s from 40 s on the outage clock, path 1 alive).
- **Rows.** 12 per cell, 24 in all, in 12 pairs; pass p is pair ceil(p/2); the pair's two cells swap order every pair (odd: RT-S
  first). ~205 s per row: 1.4 h. On-VM `timeout 17400`, driver hard stop 16000 s. Operational guard, not a scoring rule: two failed
  rows in a row (rc != 0, no content.txt, or for O1 no event lines) stop the driver (`RIG-BROKEN`).
- **Row gate** (as `content-row2/gate.py`): `recv_reason=marker`, stop margin >= 4 s, UdpNoPorts 0, content.txt present.
- **A-arm witness.** C0: `[DPRICE] lambda=inf` and `[ORDER] hold_s=0` on both ends (VOID otherwise). C1(A): no `[GIVEUP]` line on
  either end, `gave_up=0` on every `[GIVEUP-L]` line, `floor_rx = floor_late = 0` on both ends. C2 at λ = ∞: nothing given up (kept
  <= ∞ < min(given-up) holds with an empty given-up set). A C1/C2 failure stops the scoring and goes to the coordinator.
- **What s0 reports per cell** (n = 12; mean, sd, and sd at its 95 % upper limit with df 11, chi-square quantile by Wilson-Hilferty):
  content σ, `lost`, ln d_mean (ln of the arithmetic mean delay), d_p50, d_p99, `late3`, `reorder`, ln_gp (inner TCP, reported), judged
  verdicts, given-up share, unreachable (`nan + neg`) share, stale count, the cell's own median λ*. These feed `nsize.py` for n of s2/s3.
- **O1 windows (the outage null).** By content packet SEND time (scheduled `start + i / pps`): pre (before the cut), dark (the 30 s
  the path is dark), after (the 30 s after it comes back), rest. Per window: scheduled n, delivered share, arithmetic mean delay and
  its ln, p50, p99, max. Also affected = dark + after, against outside = pre + rest. The 30 s "after" is a reporting window, not a
  clause. Times: `events.txt` (realtime of the cut and the return) mapped onto the content stamps (CLOCK_MONOTONIC) by `clockoff.txt`
  (realtime - monotonic, taken before and after the row; drift reported).
- **Predicted Δ ln d̄(λ), report-only (§3.3), at λ = 0 and λ_m = 124.45.** m_λ = 1 + (1 + λ)/δ, δ = 50; d_pre = mean delay of packets
  sent before the cut; remove delivered packets later than m_λ · d_pre from the row mean; Δ ln d̄ and Δσ = −removed / scheduled.
  Two forms: **stranded** = delivered packets sent from the cut to t_end, t_end the send time of the last packet sent before the path
  returned that a later-sent packet overtook (arrival order); **bound** = every delivered packet sent from the cut on. The draft's
  "first later-sent packet delivered via path 1" needs a path label the content files do not carry; the arrival-order form is its
  operational reading, and the bound is the upper limit whatever the reading (as `late3`). Path asymmetry (20 / 40 ms) also
  overtakes first copies, so `stranded` is an upper estimate of the resend-closed set; both are reported.
- **Not done in s0:** no RT-H rows (the gauge fix changed no behaviour; λ_m is re-read offline); no B arm; no rail, no merge verdict.
- **Launch.** On-VM launcher waits for `CHAIN-DONE` in `~/rt2/chain.log` (another session, never touched) and for `~/rt2` to be gone or
  30 min after CHAIN-DONE (the chain.log mtime), or a `~/dp0/GO` file; then an idle VM (no raptorpath, intake_rows, rp-* netns,
  `/tmp/rwm-vm.lock`, `~/rp.lock`); builds; runs the chain (own `chain.log` in `~/dp0`, `CHAIN-DONE` last). Kit: `evidence\regdp\s0\`.
- **Scoring commands.** `python -I gscore.py tree <pack> --lm 124.45` (per row TSV, then the cell nulls); `gscore.py row <row dir>` (one
  row, full JSON with the sorted λ* lists and the windows); tests `python -I test_gscore.py`.

### S0b (FROZEN 2026-12-28T18:34:23Z, before any scored row)

Same design as S0 above, on main `b3ca8777f6488795433f8b3b5352f93835ef8c50`, because the first s0 binary (9a9b0995) was diag-braked: it logged one diag line per judged gap entry (docs/results/rhodel-bisect.md). Changes to S0, all else unchanged (rig, cells, 12 pairs, 120 s rows, gate, witness, reporting, windows, predicted Δ):
- **Binary.** github main `b3ca8777f6488795433f8b3b5352f93835ef8c50` (per-second `[GIVEUP-L] judged= gave_up= nan= neg= acked= d_us= dbar_us= cls=`); tar sha256 recorded in `evidence\regdp\s0\vm\armed.txt` and verified on both ends; built on VM1 into a fresh dir `~/dp0b` (nothing of the first s0 run reused).
- **Gauge.** `acked` counts the gap entries the cumulative ack passed (outside `judged` and `nan`); `gscore.py` reads it as stale (taken out of the λ_m denominator). The first s0 results (`docs/results/dp-s0.md`) stay as the braked reference only.
- **Launch.** The on-VM launcher waits for `~/lad` to be deleted (another worker), then an idle VM, builds, runs the chain; `CHAIN-DONE` in `~/dp0b/chain.log`.

## Sweep (FROZEN 2026-12-29T01:16:44Z, before any scored row)

Coordinator decisions, 2026-12-29. The registration above (§1 arms, §3 rig, §5 clauses) stands as the definition of what is measured; this section fixes how the sweep is run. Nothing below is scored.

- **No clause is judged on the sweep.** Its output is the curve for the owner (per arm: the means, sds and bands below). Stages are not sized on a chosen effect: each session runs as many interleaved passes per arm as fit (a pass starts only if three rows still fit before the 16000 s hard stop; on-VM timeout 17400 s), and the band reached is reported. C0, C1 and C2 are computed per row as witnesses (a failed one marks the row, not the curve).
- **Binary.** github main `6539733eb27515546f451858ed330a6f80a3ca0d` (roadmap-only commits over 42213b8e), as `git archive`, tar sha256 `b0e4769f2aafaea4a4b6e214e030c20726dccfcb4edfb9927dd1789d000fd8b4` (verified on both ends), built on VM1 `cargo build --release --locked` into a fresh dir (`~/dps`, nothing reused); binary sha256 `8dc4fa914a1fe63a40ad5b495fb1141545657aacb6868e124c2606f72099b641` (byte-identical to the binary of the 35 hfx A rows and of s0b). One binary for every row of s1-s3. The stale-gap fix is not merged and not needed: `[GIVEUP-L]` carries `acked=`, read by `gscore.py` as stale.
- **Arms.** A: lambda = inf (no config file); B0: `delivery_price = 0.0`; Bm: `delivery_price = 124.45` (lambda_m, §1), each by `--config` to `intake_rows.sh` (both ends). Witness per row, from the logs: `[DPRICE] lambda=` equals the arm on both ends (`inf`, `0`, `124.45`), `[ORDER] hold_s=0`, `[GIVEUP-L]` per-second lines; C2: max(kept lambda*) <= lambda_arm < min(given-up lambda*) (`gscore.py`). `ARM` in each arm dir records arm and binary sha256; `meta.txt` records `config=`.
- **Rig, per cell** (`tools/soak/intake_rows.sh` of that tree, `--hint Realtime --diag 1 --content-udp 600`, 120 s rows, links 20 / 40 ms one-way, loss 0.5 / 1 %): **s1 RT-H** = row D4, `--p0-rate 100mbit --p1-rate 50mbit` (Realtime 100+50 named point); **s2 RT-S** = row D4, `--p0-rate 20mbit --p1-rate 10mbit`; **s3 O1-S** = row O1 (path 0 dark both ways 30 s from t = 40 s), S links.
- **Passes.** Pass p runs the three arms in rotation (A B0 Bm / B0 Bm A / Bm A B0). Row ~178 s (RT-H), ~210 s (RT-S, O1-S) including the 5 s gap: s1 about 29 passes (87 rows, 4.3 h), s2 and s3 about 25 passes each (75 rows, 4.4 h). Operational guard, not a scoring rule: two failed or VOID rows in a row stop the session (`RIG-BROKEN`).
- **Sessions** chained on the VM (`~/dps/s1`, `s2`, `s3`, each with its own `chain.log`, `CHAIN-DONE` last, after the driver and the pack): the s2 launcher starts only after `CHAIN-DONE` in s1's `chain.log` plus an idle VM (no raptorpath, intake_rows, rp-* netns, lock), s3 likewise after s2. Pack per session: `~/dps/sN/pack.tar.gz` (gauge and witness lines, content files).
- **Null for the Realtime 100+50 cell:** s1 carries its own A arm (same binary, same session); additionally main's 35 A rows of `evidence\release\hfx-vm1\run` (same binary sha) are the reference.
- **Report per arm and cell:** content ln d_mean and d_p95, delivered share sigma and lost per row, inner-TCP goodput (ln_gp, reported only), outage-window metrics (dark / after / outside, s3), give-ups and floors per row, the lambda* distribution. Smoke (one 40 s D4 row per arm, RT-H links, not scored) showed all three witnesses at 1 and C0-C2 ok.
- **Scoring commands.** `python -I gscore.py tree <pack dir> --lm 124.45` (per row TSV, then per-arm means and sds; layout `passP/ARM/ROW`), `gscore.py row <row dir>` for one row.

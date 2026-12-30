DRAFT, NOT FROZEN, NOT LAUNCHED (rework 2026-12-27; first draft 2026-12-25, kept as `SP\regdp\reg-delivery-price.prev.md`). The coordinator freezes it before the first scored row and writes later notes in a marked addendum.

# Registration (draft): the delivery price λ swept at the Realtime point (ADR-0098, route step 4)

**What this measures.** It merges nothing. It gives the owner the measured curve from which Realtime's λ is declared (ADR-0098
decision 3): per λ, the content stream's delivered share σ (the cost) and mean delay (the benefit), the give-up share read from the
engine's own λ*(s) (paper §3.9), and, reported only, the inner-TCP download. One change, the λ dial at Realtime, sampled at three
values from one binary; no arm moves anything but λ.

**What changed from the first draft (advisor review, 2026-12-27).** VM1 and its H = 0 bands (`null-vm1-rt.md`), not VM2's
`content-null2`; the effect size computed first (§2): the steady-row delay benefit is about 0, so RT-H and RT-S are σ cost rows and O1 is the scored benefit row; the inner TCP reported only (owner 2026-12-26: "H 0 is not meant to carry tcp
usually"); the outage row scored on its own null (§3.3); `--config` and decision 5 placed (§6); the tail-sweep pace placed (§6.4);
λ_m's rule restated after the stored λ* showed 72 % undefined verdicts (§1, §6.1); the objects line restated (§7).

## 1. Arms and binary

- **One binary for every arm:** github main after ADR-0098 change (b) (the ρ < 1 seat deletion, branch `rho-seat-delete`) has
  merged, at launch, built per RUNBOOK §3 (`--release --locked`, fresh target dir), sha256 in §9. It carries ADR-0096 (per-flow
  order), ADR-0097 (Realtime H = 0), ADR-0098 (a) and (b): every named point λ = ∞, one decider on a hole (no ρ < 1 seat), the
  tick-format `[GIVEUP-L]` (one line per diag tick, commit `2e41ae81`). If the §6.1 fix branch is needed it is in the binary too.
- **λ per arm by config file:** `delivery_price = <λ>` in a TOML passed with the global `--config` to both ends; both ends of a row
  run the same file. The CLI's `--psk-file` and `--protocol-hint` stay on the command line (the file is the base, the CLI the
  overlay; `config.rs` `resolve`).
  - **A: λ = ∞** (no file: the named point).
  - **B0: λ = 0**, the formula's lower end (m_λ = 1 + 1/δ = 1.02 at δ = 50: a resend is worth only its throughput).
  - **Bm: λ = λ_m**, a sample point inside the populated band. **Rule (restated):** λ_m is the median of the *defined* λ*(s) on the
    data sender (D4: the client log): the multiset of every listed λ* in the `cls=` lists of the tick-format `[GIVEUP-L]` lines (kept
    and given-up together; all kept at λ = ∞). `nan` seqs (no flow terms or an unmeasured path: resent at every λ) and `neg` seqs
    (λ* < 0: given up at no λ ≥ 0) are outside the set: no λ of the dial can move them, so they cannot locate a point on the curve.
    Their counts are reported beside the curve as the share of verdicts the law cannot reach.
    - Why restated: the first rule put `nan + neg` below every λ and refused λ_m when they were half or more. On the stored VM1
      Realtime H rows (`rhoid-vm1-giveupL`, 56 rows, both formats) the client's verdicts are 72.5 % `nan` (617 210 of 851 114), so
      that rule yields no λ_m at all (by the registered rule λ_m does not exist and the session goes to the coordinator). The
      restated rule, the median of the population the law acts on, is this draft's proposal, for the coordinator to accept or not.
    - **Value on the stored rows** (client, B arm's tick lines only, 113 127 listed λ*): **λ_m = 124.45** (p10 112.1, p90 146.4).
      Both formats together: 124.5. Script `SP\regdp\lstar.py`. Classes (orig > resend path): 0>1 97 % (p50 124.8), 0>0 2.6 % (p50
      85.6), 1>0 0.2 % (p50 128.4). The value is frozen in the addendum only if §6.1 finds the `nan` share is not a defect; otherwise
      it is re-read by the same rule from the fixed binary's RT-H rows in s0 (§4).
    - Provenance: λ_m is a sample point of the curve, not a threshold; no clause is judged against it.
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
  packet past 67 ms, not only resends), it falls to about 28 % of that if content seqs share the 72 % `nan` rate (below), and at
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
- **What the 72 % `nan` share does to these numbers.** If content seqs fall in the `nan` group in the same proportion, every effect
  above shrinks to about 28 % of its value (the σ cost included). That is why §6.1 is a precondition.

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
(script `SP\regdp\nsize.py`).

| session | cell | arms (rotation A, B0, Bm / B0, Bm, A / Bm, A, B0) | n per arm | rows | est. at 205 s | scored? |
|---|---|---|---|---|---|---|
| s0 | RT-S, O1-S (+ RT-H 12 if §6.1 lands a fix) | A only | 12 rows per cell | 24 (36) | 1.4 h (2.1 h) | gauge + nulls: RT-S sd, O1 sd and predicted Δ, λ* curves; λ_m re-read if §6.1 fixed |
| s1 | RT-H | A, B0, Bm | 12 | 36 | 2.1 h | σ yes; delay reported |
| s2 | RT-S | A, B0, Bm | from s0 (σ clause) | 3n | — | σ yes; delay reported |
| s3 | O1-S | A, B0, Bm | from s0 (delay clause) | 3n | — | yes |

- **RT-H n = 12 per arm:** content `lost` sd 5.6 per row at 54 df (`rhoid-bands-vm1-rt.txt`), sd_up 6.9, Bm's predicted low end
  +6 packets → n = 12 (band95 5.8 packets). B0's low end (+12) alone would need 4.
- **RT-S, O1-S:** n written in the addendum from s0 before s2/s3 start; the VM hours follow from it (if O1 needs more than two
  sessions, the coordinator decides whether to spend them; n is not cut). s2 and s3 may share a session when 3n + 3n fits.
- Known total before s0: s0 1.4 h + s1 2.1 h = 3.5 h, plus s2 and s3.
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

### 6.1 The undefined verdicts (diagnosis, then possibly a fix branch) — blocks the freeze

On the stored VM1 RT-H rows, 72.5 % of the data sender's verdicts (client; 70.7 % per-seq format on main, 74.3 % tick format on the
deletion branch) and 26 % of the server's have λ* = NaN with **both** `d_us` and `dbar_us` NaN: the seq's share lookup
(`seq_shares.get_into`, `sender_phases.rs` ~512) most likely returned no flow terms (inferred: both-NaN also fits terms whose
anchor has n_f = 0; λ* is NaN when no term has n_f > 0). Neither merged identity guard read the `nan` share. The code comment reads that case as "a seq that is not a
framed source seq", but on a D4 row nearly every resend is of a framed source seq, and shares are recorded for every first send
(`emit_source.rs` ~490, beside the retransmit-buffer insert) and pruned on the same ack bound as the retransmit buffer. So either the
recorded shares are empty for most seqs (candidate: `ctx.shares` is read from the packer's last emitted symbol at the emission
site, `mod.rs` `sctx!`, which can differ from the symbol being emitted) or the verdict's seq is not the key recorded. Not isolated
here. Consequence: λ cannot reach about three in four of the data sender's resends at any value, so the sweep would measure a
machine whose finite λ acts on a quarter of what the paper says. If it is a defect, its fix restores the law's intended reach and
adds no term, constant or dial: a fix branch (CLAUDE.md), with a test that fails without it (a seq's terms are non-empty for every
framed first send), identity at λ = ∞ (`sim_preset_identity` byte-identical: the terms are read only by the verdict and the gauge,
and μ = 0 there), landed before s0. Then s0 adds RT-H rows and λ_m is re-read.

### 6.2 Rig: `intake_rows.sh --config` (not on github main)

Main's `tools/soak/intake_rows.sh` has no `--config` (also absent on `rho-seat-delete`). It exists on branch `seat-release-burst` in
commit `70ee6565` ("soak: --rburst rig ... and --config"), which touches `tools/soak/` only (intake_rows.sh, release_burst.py,
ring_sampler.py). Main's intake_rows.sh is byte-identical to that commit's parent, so **cherry-pick `70ee6565` onto main** should
apply cleanly (not test-applied here) and is binary-neutral (no Rust; binid unaffected). It also brings the `--rburst` rig option,
whose engine side (`[RBURST]`, `RWM_RBURST`) is not on main: harmless unless `--rburst 1` is passed (no lines would print). The
alternative is a rig commit with only the `--config` hunks (parse, `ENGARGS`, the two `spawn` lines, `meta.txt`). The rest of
`seat-release-burst` (engine diagnostics) must not come along. Without `--config` the rows are unchanged; `meta.txt` gains `config=`.

### 6.3 Scorer

Reads `[DPRICE]`, the last `[GIVEUP]`/`[CTLD]` and every tick-format `[GIVEUP-L]` line of the data sender's log (`cls=` lists per
class, `nan`/`neg` as counts), prints per row the verdicts, `floor_rx`, `floor_late`, the C2 check, the defined λ* multiset and the
unreachable share, and λ_m by §1's rule; `content_stream.py bands` for σ, ln d_mean, ln_gp (the arithmetic mean is already its
`ln_d_mean`). For s0 O1 rows, the predicted Δ ln d̄(λ) of §3.3 from `content-recv.txt`.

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

- **P1, λ* (A rows).** RT-H: as stored, 0>1 dominant at p50 ≈ 125, 0>0 ≈ 86, 1>0 ≈ 128–192; `nan` share 70–75 % on the client
  unless §6.1 fixes it. RT-S: queues enter both d and d̄; classes broader, predicted in [20, 300]. O1: the stranded burst at
  λ* ≫ 200.
- **P2, σ (cost).** A: 1.0000 (VM1 RT-H). B0: RT-H +12 to +42 lost packets per row, Δσ −0.00018 to −0.00064 (the low end if
  content seqs share the 72 % `nan` rate, the high end if all are reachable); Bm about half of B0's. RT-S larger (more late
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

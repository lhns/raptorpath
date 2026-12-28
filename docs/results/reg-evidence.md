# Registration: VM proof for `fix-evidence-membership` (VM2, 2026-12-22)

Written before any scored VM row; it does not change after the first scored row (later notes go in a marked addendum).
Source of the change and its predictions: `docs/results/evidence-membership.md` (sections 2, 4, 5).
One change: main against main + the fix.

## 1. Arms

- **M** = github main `99d4574d`. `git diff a1c56500 github/main -- raptorpath/src` is empty (the 0.2.0 bump touches
  only the four Cargo.toml version fields, Cargo.lock, docs), so M's engine source equals the fix's base `a1c56500`.
  M carries version 0.2.0, F the pre-bump version string; that is the only engine-side difference besides the fix.
- **F** = branch `fix-evidence-membership` `e2fe49da` (4 commits on `a1c56500`: red test, the fix, decision-pin and
  test re-pins, bench fixtures). Not merged with main (nothing to merge in `raptorpath/src`).
- Both built on VM2 from `git archive` trees, `--locked`, fresh target dirs; shas recorded in `evidence-vm2.md`.
  No `RWM_*` env on either arm apart from `RWM_DIAG=1` (rig `--diag 1`). Reliable (rho = 1, default) on every row.
  Arm witness per cell: `meta.txt` `bin_sha256`.

## 2. Rig and rows

Rig: github main's `tools/soak/intake_rows.sh` (forwarded sender and receiver in their own netns, no TSQ
back-pressure), 120 s per row, TUN ring default, `--hint` per row.
Links (two legs, asymmetric delay):
- **S** = soak topology: p0 20 Mbit/s 20 ms 0.5 %, p1 10 Mbit/s 40 ms 1 % (RTT 40 / 80 ms).
- **A** = asymmetric lossy variant: p0 20 Mbit/s 5 ms 0.5 %, p1 10 Mbit/s 25 ms 1 % (the feedback-law legs, RTT 10 / 50
  ms), more reordering of slow-leg packets behind fast-leg ones, so the 20-gap SACK cap is likelier to bind. Whether it
  binds is reported (`[SACKI]` ranges per report), not assumed.
Rows: D4 (both paths, unlimited upload) and R1 (`iperf3 -R`, a download, the server's intake carries the flow).
- Session sA: Auto x {S, A} x {D4, R1}; sR: Realtime, same; sB: Bulk control, S x {D4, R1} only (no-regression control).
- n = 6 per arm per row (passes 1-6), ABBA: in a pass M and F run back to back, M first on odd passes; rows rotated by
  pass. 48 + 48 + 24 = 120 cells, about 3.05 min per cell (the previous VM2 sessions), each session < 5 h with an on-VM
  `timeout 17400`, a waiter, one session at a time. Driver aborts on an unknown arm, link, hint or row.
- A short unscored smoke (one cell per new link/hint, 45 s) precedes sA to check the rig and `cell.py`; deleted, not scored.

## 3. Scoring

- g = mean goodput F / mean goodput M; d = mean ping p50 F / M (5 Hz ping over the bulk run); U = ln(goodput) -
  delta ln(ping p50), delta = 0.5 (Auto), 50 (Realtime), 0.005 (Bulk); dU per pass = U_F - U_M.
- Rails: g < 0.95 or d > 1.25 on a row = **TRADE** (owner's call). Noise bands: g 0.98-1.02, d 0.95-1.05
  (the S-link bands of `reg-cap-j2.md`).
- Row class: DOMINATES / WINS / LOSES / SAME with the 5-of-6 sign rule exactly as `reg-cap-j2.md` section 3; preset
  verdict as there. SAME, WINS, DOMINATES merge; TRADE and LOSES go to the owner.
- Gauges per cell (both logs, last cumulative line, summed client + server): `[DIAG]` `mpr[... fired= ... fast= ...
  fp/on p0:a/b p1:c/d]` (fast = packet-threshold fires; time-threshold fires = fired - fast; fires by flight path),
  `[DIAG] retx=` (sender source retransmits), `[RFA] dup_src` and `fill_src` (receiver), `[SACKI] reports/ranges`
  (mean ranges per report against `MAX_SACK_RANGES`), inner TCP RetransSegs. Deviation to note: the engine does not
  split pt and time fires per path (`[SNAPV]` counts only stale-snapshot fires by return leg, not by flight path), only
  fires per flight path, so "pt fires on the slow leg" is read from total `fast` plus fires by flight path p1 (`fp1`), and
  the slow-leg claim is not separable beyond that. Fast resends = `rsf=` (pt fires on a resend flight), present on both
  arms. `mpr[... age=..ms]` = mean flight age at fire = the resend-latency reading of prediction 2.
- Cap-bind rate: no direct gauge exists. `MAX_SACK_RANGES` = 64 (wire cap), the 20-gap cut = `MAX_NACK_GAPS` = 20; `gapdrop=`
  counts budget-gate drops, not the cut. Proxy (reported as a proxy): `capsec` = share of 1 s intervals whose mean
  `[SACKI]` ranges per report >= 21, max over the two logs. Null M-vs-B rows (`quinn-bump-vm2` s2/s3, same rig, link S):
  Auto 0.10, Realtime 0.29-0.37.
- Direction pairing: `[RFA]` is receiver-side, so the scored ratio uses the data direction only: sender = client on D4,
  server on R1; dup_src read at the other end. Parsing is strict: a missing gauge fails the cell (printed FAIL), never 0.
- Spurious share = dup_src / sender retx, per row and arm.

## 4. Predictions (copied from `evidence-membership.md` section 4/5) and falsifiers

1. Packet-threshold fires rise on the slow leg (sim: 5 -> 9 resends; bench wire mix 70/84 -> 0/154); time-channel fires
   fall. Operational: F mean `fast` > M mean `fast` on the reliable N = 2 Auto/Realtime rows, and F `tfire` < M `tfire`.
   Falsifier: `fast` not higher in F on the Auto S and A rows (the fix does not execute off the unit tests: the row is VOID
   as an executes witness, MD rule 1).
2. Resend latency of real slow-leg losses falls from the time threshold (9/8 SRTT_slow) toward one slow-path skew
   (bench p50 14.3 -> 13.4 ms). Operational: mean flight age at fire (`age=`, data sender) F < M on the Auto/Realtime
   N = 2 rows (fires fire earlier in the flight's life), and fewer time-channel fires. Not a per-loss latency: the age
   mixes all fires.
3. Spurious resends do not rise: F dup_src (and dup/retx) <= M beyond noise. Noise measured now from the null rows
   (`quinn-bump-vm2` s2/s3 M vs B, n = 6, same rig and link S): `fast` +-5-10 % per arm, data-direction dup_src
   +-20 % per arm, dup/retx 0.22-0.25 (Auto), 0.07-0.09 (Realtime), arm difference <= 0.02. A dup_src rise together with a
   `fast` rise is a **STOP** signal (the exclusion of resent seqs is insufficient), fixed as: on a row, mean data-direction
   `fast` F/M >= 1.10 AND mean dup_src F/M >= 1.25 AND dup/retx (pooled) F - M > +0.03 AND dup_src higher in F in >= 5 of
   6 passes. Any one missing: reported, not STOP. Also read: the sim's extra datagrams
   (+0.1-1.0 % trace lines) as the sender's total retx and `fills`.
4. Goodput SAME or better at Auto (g >= 0.98, row not LOSES). Realtime N = 2: read against the sim's +0.6-1.2 %
   completion time; a Realtime goodput cost of that size is inside the noise band and is reported, not a rail.
Rails: g >= 0.95, d <= 1.25 on every row; U at each preset's delta.
Bulk control: SAME expected (the change moves repair-path decisions, Bulk sends no repair slots); a LOSES or a
rail break on Bulk would be a regression.

## 5. Verdict rule

- **Merge-class**: no TRADE, no LOSES, prediction 1 executes, and no STOP signal (prediction 3).
- **STOP**: dup_src rises with `fast`, on Auto or Realtime.
- **TRADE/LOSES**: reported to the owner with the rows.

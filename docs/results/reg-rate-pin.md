# Registration: rate pin, TCP timestamps off (roadmap `rate-defect-realtime-rate-pin`), VM2

FROZEN 2026-12-28T19:16:40Z, before any scored row (the smoke rows, one MR and one MRn, are unscored and already ran).

Source: `rate-pin.md` section 8, copied verbatim below, then the choices the draft left open.

## Draft section 8 (verbatim)

## 8. One-session VM check (registration draft, NOT launched)

**Question.** Is the with-rate goodput loss the PAWS cascade? **One change:** TCP timestamps off in both app namespaces. This
is an endpoint change, with the engine binary unchanged.

- Arm: main `4a70bd11` binary only (the ladder's M build procedure, fresh target dir, sha256 recorded).
- Cells: `MR` (as in the ladder: `--rate-limit 53.32`, the ladder's `rates.txt` M value, diag 1) and `MRn` (the same, plus
  `OTD_TS=0`). Realtime, links p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %, row D4 + `--content-udp 600` + ping, 120 s,
  forwarded sender. n = 6 per cell, alternating order per pass. Never shorten rows or cut n.
- Rig: main's `tools/soak/intake_rows.sh` at `4a70bd11` plus two hooks of `otd/intake_rows_diag.sh`, nothing else: the
  10 Hz `ss`/TcpExt sampler (the `fast-snd.txt`/`fast-rcv.txt` lines near line 299, same in both cells) and the timestamps hook, lines
  235-238 (`nca`/`nsa sysctl -qw net.ipv4.tcp_timestamps=$OTD_TS`, and `otd.txt` recording the value read back in both
  namespaces). `nca`/`nsa` exist in main's rig (lines 141-142).
- Witness per row: `otd.txt` shows ca = sa = 0 (MRn) or 1 (MR); `[ORDER] hold_s=0`; `seam_mbit=53.320`; a per-row bind
  witness: at least one second where `sig` steps and the `wait` delta is > 0. Peak d / R is reported, not thresholded.
  Content gate as in the ladder. A 10 Hz `ss` sampler is included (`otd` rig's `fast-snd.txt`/`fast-rcv.txt` hook), to show
  the chain step by step.
- Deep collapse as defined in `ohold-tcp-diag.md` (cwnd < 0.3 × its 5 s max); this report used the same 0.3 × 5 s rule on d_mbit.
- Bands: as `reg-ladder.md` (floor from `null-vm1-rt.md`). At n = 6 the goodput band is about 0.15 ln.
- **Prediction (registered):** MRn receiver PAWS = 0, deep collapses about 0/row, goodput / R in the range V reached
  (0.74), so Δln goodput MRn - MR about +0.6 to +0.8 (OUT). Delay stays near 22.9 ms (the limiter still holds the queue).
  **Falsifier:** Δln goodput MRn - MR inside band95 with PAWS = 0. Then the cascade is not the seat, and the next reading
  is the 5 ms target with spurious-recovery epoch resets, which stay present without timestamps (`ohold-tcp-diag` Bn: 45.8
  recoveries entered, 16.0 net). **In between** (OUT but MRn goodput / R well under V's 0.74): the cascade is part of
  the loss. The rest is reported with MRn's deep-collapse and recovery counts, not attributed.
- Time: 12 rows × about 210 s ≈ 45 min plus one build.

An `order_hold_s = inf` arm would also answer it, but it may run below R and never bind, so it was left out (one change per
session).


## Choices made at registration (where the draft was open or out of date)

- **Binary:** current github main `c2df9252` (the draft said `4a70bd11`; the diff between them touches no engine code: only
  `tools/soak`, `tools/l1`, a sim test and the changelog). `git archive`, sha256 on host and VM, `cargo build --release --locked -p raptorpath`,
  fresh target dir. Binary sha256 recorded in the report.
- **Rig:** `tools/soak/*` of that archive; `intake_rows.sh` carries exactly two added hunks (the draft's hooks): the `OTD_TS` timestamps
  hook with `otd.txt`, and the 10 Hz sender `ss -tin` + TcpExt sampler (`fast-snd.txt`, `fast-rcv.txt`). `--rburst` is not used (it sets an engine env). Diff vs the archive's file is in the report.
- **Order:** passes 1-6, both cells every pass, order alternating (odd passes MR first, even MRn first). Smoke (unscored) ran one MR and one MRn first.
- **VM2 stalls:** VM2 shows known zero-goodput rows (`vm2_stalls.py`). A stall row = the row's iperf received goodput is 0 or iperf.json is unusable.
  Stall rows are reported separately and are excluded from every cell mean and contrast. A stalled or void row is never re-run in place; instead extra
  passes (both cells, up to pass 9) run while either cell has fewer than 6 witnessed non-stall rows. The scored n is whatever non-stall witnessed rows result (target 6 per cell).
- **Void rows:** identity failure (sha, hint, diag, rate_limit 53.32, `[ORDER] hold_s=0` in both logs, `seam_mbit=53.320`, `otd.txt` ca = sa = 0 for MRn and 1 for MR) or the content gate (`recv_reason=marker`, `recv_margin_s >= 4`, UdpNoPorts 0, carried unchanged from the ladder). Void rows are excluded and reported. The bind witness (a second where `sig` steps and the `wait` counter rises) is reported per row, not thresholded.
- **Metrics:** goodput = iperf `sum_received` Mbit/s (payload; R = 53.32 is over inner IP bytes, so goodput / R is 0.896 at most, as in `rate-pin.md` section 3). PAWS discards = receiver namespace `TcpExtPAWSEstab` over the row (`counters.txt`; the 10 Hz TcpExt series gives timing).
  Deep collapse = the 0.3 x preceding-5-s-max rule on `d_mbit` of `entr-client.log` (peak > 10 Mbit/s, as `ratepin/rows.py`). CoDel signals = the entrance `sig` counter at the end of the row; entrance drops = `drop`. Content delay = `d_mean` of the content stream (ms), scored as ln.
- **Contrast and band:** per-row ln values, contrast = MRn - MR, band95 = t(0.975, n1 + n2 - 2) x pooled within-cell sd x sqrt(1/n1 + 1/n2) (the ladder's rule; no floor is added, the predicted effect is 4 to 5 times the VM1 band, and VM2's own session sd is the noise measure). OUT = |contrast| > band95.
- **Verdict rules (from the draft's prediction / falsifier / in-between):**
  - PREDICTION holds if: every MRn row has receiver PAWS = 0; MRn deep collapses average below 1 per row; and Delta ln goodput (MRn - MR) is OUT with Delta >= 0.6 - band95 (the draft's lower end, less the band). Content delay is reported (predicted near 22.9 ms, ln 3.131 as in the ladder's MR); a delay contrast OUT is reported, not part of the verdict.
  - FALSIFIED (cascade is not the seat) if Delta ln goodput is inside band95 with MRn PAWS = 0 in every row.
  - IN BETWEEN otherwise (Delta OUT and positive but below 0.6 - band95, or PAWS > 0 in some MRn rows, or deep collapses persisting): the cascade is part of the loss; the rest is reported with MRn's deep-collapse and recovery counts and not attributed.
  - Validity check on MR: it should reproduce the ladder's MR (goodput / R 0.32-0.43, receiver PAWS 641-792 per row, deep collapses 5-7 per row). If it does not, that is reported before the verdict.
- **Not tested here:** nothing about the engine changes. Owner decision remains for H_Realtime regardless of this result.

# Registration FROZEN 2026-12-24 21:16 UTC (fo1 launched 21:14:57 UTC with its two unloaded controls first; the first loaded cell, p1-R2-M, starts about 21:21): per-flow delivery order (ADR-0096) against main, VM1

This registration is written before any scored row runs; sections 1-6 are unchanged from the draft except where section 9 (addendum, same freeze) says so. Later notes go in a marked addendum. One change per session (CLAUDE.md): this session tests the per-flow release rule and its wire stamp, and nothing else.

## 1. Arms

- **M** = github main at launch, 3717c844 (docs-only above 92b4bb13; `raptorpath`, `raptorpath-core/math/wasm`, `gf256`, `Cargo.*` and `tools` are identical to 92b4bb13, the branch's base).
- **B** = github branch `per-flow-order` at launch. It is main plus ADR-0096: the per-packet stamp (f, k), the per-flow release in `net/flow_order.rs`, wire v13, and the TUN MTU at S − 14.
- **Build.** Each arm is built on VM1 from `git archive` trees, with `--release --locked` and a fresh target dir (RUNBOOK §3). Record both binary sha256s in §8.
- **Arm witness, every cell.**
  - The client log's `window mode: clamping TUN MTU` line reads `mtu=1186` on B and `mtu=1196` on M at Bulk/Auto. At Realtime it reads 498 on B and 508 on M.
  - The B receiver's RWM_DIAG line carries `flow_early=` and `flow_frontier=`. M has no such fields.
  - If either witness is wrong, the cell is VOID and the driver stops.
  - The two ends of a cell always run the same arm. A mismatch fails at the handshake (v12 against v13) and is VOID.

## 2. Rig and rows

- **Rig.** The forwarded-sender rig of `reg-seatmap.md` §2 (`tools/soak/intake_rows.sh`, the forwarded topology), with `--diag 1 --seat 1`, 75 s rows.
- **Links.** **H** = p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %. **S** = 20 + 10 Mbit/s, with the same delays and losses.
- **Kinds.** Every row runs as D4 and as D4P. D4P is D4 plus the UDP and TCP echo probes at 20 Hz, 64 B. Ping runs in both.

| row | link | hint (δ) | `--rate-limit` | why |
|---|---|---|---|---|
| R1 | H | realtime (50) | 70.6 | seat map: the whole rise on main is the hold |
| R2 | H | auto (0.5) | none | seat map: hold 56 % of the rise on M |
| R3 | S | realtime (50) | none | seat map: hold 32 % of the rise on M |
| R4 | H | bulk (0.005) | none | off the map; Bulk holes wait for ARQ |
| R5 | P1 | auto (0.5) | none | single path: only loss holes (order-hold §2's (b)) remain |

- **P1** is the H link's p0 alone (100 Mbit/s, 20 ms, 0.5 %), with path 1 dark from before the load. That is the mechanism of row S1 in `intake_rows.sh`, applied to D4/D4P. The row needs a rig copy with that one row added, as `UP` was added for the seat map. Keep the diff next to the session.
- **Unloaded control** per arm: row `UP` of the seat map's `intake_rows_ctl.sh` (H, realtime, no rate, probes and ping only). Run it at the start of the first session and at the end of the last.
- **Scale.** n = 6 passes, ABBA: pass p starts at row p mod 5, and per row M and B run back to back, M first on odd passes. That makes 5 rows × 2 kinds × 2 arms × 6 = 120 loaded cells plus 4 controls. At the seat map's pace of about 2.3 min a cell, that is about 4.7 h.
- **Sessions.** Three sessions of 2 passes each (fo1, fo2, fo3), about 1.6 h each. They are chained, each starting only after the previous one logged DONE. Each has an on-VM `timeout` of 17 400 s. A smoke run of 4 cells first (UP M/B, R1 D4P M/B) is unscored and deleted.

## 3. Primary read

1. **The probe's hold seat**, from `seat_map.py`: e.hold, ICMP, mean over fwd + rev, per row and arm, over the 6 passes, with the 6 per-pass values beside it. `[SEAT] ev=dlv` is stamped per packet at its own release on B, so the seat reads the per-flow hold.
2. **Ping p50** (cell2.py, D4 rows), per row and arm.

Read with them:
- the probe's RTT closure (residual, as in the seat map);
- goodput;
- the echo probes' p50 (D4P);
- f.chan;
- `flow_early` / `flow_frontier` on B.

## 4. Predictions (registered; arithmetic from `order-hold.md` §2 and §5, means, all other seats held fixed)

**e.hold (ICMP, fwd + rev mean, ms).** The predicted B value is the own-flow-only hold computed on main's own rows (`own_flow.py`).

| row | M on the seat map | B predicted | probe RTT mean M → B predicted |
|---|---|---|---|
| R1 | 13.95 | 0.00 | 62.82 → 48.87 (−22 %) |
| R2 | 22.10 | 0.00 | 83.73 → 61.63 (−26 %) |
| R3 | 21.94 | 0.05 | 117.25 → 95.36 (−19 %) |

- Those are means. order-hold §5: no p50 can be derived from per-seat means. So the ping p50 clause below registers a direction and the band, not a number.
- f.chan follows the hold ("bursts released by the hold queue"). It is predicted to fall too, by an amount that is inferred and not counted.
- **Goodput.** The inner MSS is 10 B smaller, so goodput is predicted to fall by 10/1 186 = 0.84 % on every row (ratio 0.992). Another flow's hole does not hold the download, because iperf runs one stream (`num_streams` 1). The download's own hold is unchanged.
- **R4 and R5: inferred, reported, not scored.**
  - R4 (Bulk) sends no repair, so its loss holes wait about one ARQ round. Its cross-flow hold on M is likely larger than on the mapped rows; it was not measured.
  - R5 (N = 1) has no path skew. Its M hold is only the loss-hole part, whose lower bound on the mapped rows was 0.45-0.64 ms (order-hold §2). B removes it.

## 5. Clauses (per row; B against M; n = 6 against n = 6; bands from `null-bands.md` 6v6, or the row type's own where it is wider)

- **C0, executes.** On every B cell, `flow_early` > 0 at exit on the receiver of the probe direction. If any B cell reads 0, the row is VOID (MEASUREMENT DISCIPLINE rule 1).
- **C1, mechanism (R1-R3).** B's e.hold mean must be at most the predicted own-flow hold plus M's unloaded-control e.hold (0.76 ms fwd + rev, measured on the seat map's UP rows). That gives a bound of 0.76 / 0.76 / 0.81 ms. If C1 fails on any mapped row, the change does not do what it claims: STOP, report, no merge.
- **C2, ping p50.** The ratio B/M must lie below the lower edge of its 6v6 band.
  - Bands: Realtime 0.942, Auto 0.933; S rows use the row type's own band, S-N-D4 ping 0.961.
  - Predicted direction: down on R1-R3.
  - A ratio inside the band is SAME on ping, not WINS. A ratio above 1.129× (Realtime) or 1.25× (Auto) breaks the delay rail.
- **C3, goodput.** The ratio B/M against its 6v6 band: Realtime 0.967-1.034, Auto 0.972-1.028, Bulk 0.980-1.020. The prediction is 0.992, inside the band. A ratio below 0.95× breaks the goodput rail, which is a TRADE for the owner.
- **Score (brief-common.md).**
  - U = ln(goodput) − δ·ln(ping p50) at the row's δ.
  - Auto rows (R2, R5): dU against ±0.046. Predicted R2: ln 0.992 − 0.5·ln 0.74 ≈ +0.14, which is WINS.
  - Realtime rows (R1, R3) are scored by C2 and C3 as separate clauses (direction.md: at δ = 50 the ±7 % ping band alone is dU ±3.5).
  - Bulk (R4): dU against ±0.020. Predicted about −0.008, which is SAME; reported.
  - Delay rail: d_max(δ) = 1.25 · 0.95^(1/0.5 − 1/δ). That is 1.129× at Realtime, 1.25× at Auto and about 3.2e4× at Bulk.
- **Merge class.** WINS, SAME or DOMINATES merges. A broken rail on any row is a TRADE for the owner.
- **f-collision.**
  - The probe shares f with the download (fwd) or with its ACKs (rev) with probability 1/1 024 per process and direction. Across 60 B cells × 2 directions, that is about a 12 % chance of at least one collision cell.
  - Such a cell keeps main's hold by construction. The rule is correct there; the flows share one order.
  - **Witness:** a B cell whose per-pass e.hold lies inside M's per-pass range for that row while `flow_early` > 0. It is reported and listed. It is excluded from C1 only if the `[SEAT] dlv f=` of the probe equals the f of the download. The download's f is not logged, so for now it is "candidate, inferred". This clause is owed a download-f readout before launch (open, §7).

## 6. Not read

- No d.wire or window-bound claim.
- No placement claim.
- No Bulk or single-path merge clause beyond the rails.

## 7. Open before launch: closed (details in section 9)

- The P1 rig row: closed (a flag, `--dark1 1`, section 9).
- The f-collision witness: closed for the probe's f (read per cell). The download's f cannot be read without an engine change or a trace of the download itself; section 9 says what replaces it.
- Shas and the smoke addendum: closed (section 8, section 9).

## 8. Shas

- M: `3717c8440a8b` (github main; full 3717c84407fc234c80e5c5d51eb2733875abbd1b), binary sha256 `bc425ad9e987f5b4f29b2762cb86862bf4c78bfc799262ae5bc95aaf351f2d23` (the same binary sha as the seat map's M, cfcc9510).
- B: `1c82ccb2` (github `per-flow-order`; full 1c82ccb2148ce835a858831423e17eeeee18ea75), binary sha256 `8ab608615a1998f8d9025d548320ee006b16c9e4dd29b94c5ab268ee51dd841c`.
- Seat trees: `git archive --prefix=src/` of the sha without `docs/` and `raptorpath-visualizer/`; tar sha256 M `7ab6021dc925df3b636eeb7df437e5b5f595fad582411e26845e402c9025eab5`, B `b456ebf3c3a4117b5af544aade7c7d2f07aa88686920d1daaded729340cafbfc`. Both built on VM1, `cargo build --release --locked --bin raptorpath`, fresh target dirs (4 min 49 s and 4 min 58 s).

## 9. Addendum at freeze (2026-12-24, before the first scored cell)

- **Rig.** `intake_rows_fo.sh` = the seat map's `intake_rows_ctl.sh` plus 3 lines (diff in `evidence\release\fo-vm\intake_rows_fo.diff`): option `--dark1 1` forces the S1 mechanism (path 1 dark from before the load, 20 s for the engine to drop it) on any row. R5 is the D4 and D4P rows run with `--dark1 1` on the H link (p0 100 Mbit/s, 20 ms, 0.5 %). The helper scripts (echo_probe.py, intake_rows_summ.py) are main's; both arms use the same ones.
- **Arm witness (replaces the seat map's qlen witness).** Per row and per end: `clamping TUN MTU ... mtu=` is 1186 (B) or 1196 (M) at Bulk and Auto, 498 or 508 at Realtime; the last `[CTLD]` carries `flow_early= flow_frontier=` on B and no such field on M. A wrong value is VOID and the driver aborts. `flow_early` > 0 (C0) is scored afterwards; it is recorded, not a driver stop.
- **Kinds read.** e.hold (ICMP, fwd + rev summed) is read from the D4P rows (as the seat map was); ping p50 and goodput from the D4 rows (D4P values are printed beside them).
- **Cell layout.** Cell = a rig run of the row's two kinds (D4 then D4P, 75 s each), named `p<pass>-R<row>-<arm>`; controls `ctl-a-<arm>` (start of fo1) and `ctl-z-<arm>` (end of fo3) are the UP row. 64 cells: 60 loaded + 4 controls. fo1 = passes 1, 2 + `ctl-a`; fo2 = passes 3, 4; fo3 = passes 5, 6 + `ctl-z`. Within a pass the row order starts at row index (pass mod 5) and cycles; M first on odd passes.
- **Pace.** Measured on the smoke: one row costs about 3 min (75 s load + setup), so a cell is about 5.7 min and a session about 1.9 h (22 cells fo1 and fo3, 20 cells fo2): about 5.7 h in all, not 4.7 h. The on-VM timeout stays 17 400 s per session.
- **Smoke (unscored, deleted):** UP M and B, R1 D4P M and B. Witness OK on all four. B: `flow_early` 91 and 112 (UP, client and server), 72 660 and 509 903 (R1 loaded); M: no field. B R1 D4P ping p50 45.9 ms against M 63.0 ms (one pass; not read). B's e.hold fwd read -0.21 ms in that one cell: e.hold is `dlv - arr` of the same packet, and a packet delivered before its own `arr` line is stamped gives a small negative value. C1 is an upper bound, so this does not change it; it is reported.
- **f-collision witness (clause in section 5).** The probe's f (ICMP, UDP, TCP; both directions) is read in every cell from `[SEAT] ev=dlv f=` (`fo_score.py` prints it). The download's f cannot be read: its packets are not traced (`RWM_SEAT` names the probes only; tracing the download is about 8 000 packets/s of log lines on both ends and would change every cell), and the salt is a per-process random. So a collision cell stays a candidate by the section 5 rule, and the identification is by a replacement run: a candidate cell listed by the scorer is re-run once on VM1 (new processes, new salts); if its e.hold then reads at the B level of the other passes, the candidate was a collision and is excluded from C1; if it reads at M level again, it is not excluded. This rule adds nothing to the predictions or clauses.
- **Scoring (after all three ENDED files).**
  1. Pull the three run dirs with the runbook's tar copy and scrub.
  2. `SEAT_MAP_DIR=<evidence\release\fo-vm\scripts> SEAT_KIND=icmp python cell2.py <run dir> > foN.tsv` for each session (writes `seat.tsv` per row; the scripts are `evidence\release\fo-vm\scripts`, seat_map.py = main's at 3717c844).
  3. `python fo_score.py fo1.tsv fo2.tsv fo3.tsv -- <fo1 dir> <fo2 dir> <fo3 dir>`: prints C0-C3, the rails (d_max, 0.95), dU against +-0.046 (Auto) and +-0.020 (Bulk), the f-collision candidates and the probe f of every B cell.
- **Launch record.** Sessions `fo1`, `fo2`, `fo3` in `~/pfo/runs/` on VM1, chained on the VM (`chain.sh` waits for `ENDED-<prev>` and a `DONE` line, then launches): ENDED files `~/pfo/runs/ENDED-fo1`, `ENDED-fo2`, `ENDED-fo3`; drivers `~/pfo/runs/<s>/driver.log`. On-VM `timeout 17400` per session; the waiter writes ENDED. fo1 launched 21:14:57 UTC.

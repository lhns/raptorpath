# dp-s0: the delivery-price sweep's null stage (VM1, λ = ∞, main 9a9b0995)

2026-12-28. Registration: `reg-delivery-price.md` §S0 (frozen). Data: `evidence\release\dp-s0\pack\` (pack tar sha256
`c55a81c56468b022da865270ffcc7865d24f0e866313c7c63496483f4d819762`; scrubbed, grep for VM user/host/IP/home: 0 hits). Scorer output:
`dp-s0\tree.txt` (`python -I regdp\s0\gscore.py tree <pack> --lm 124.45`), `dp-s0\counts.txt` (line counts, `count.py`),
`dp-s0\row-pass2.json` (one full row, O1-S). Binary sha256 `8178061d...3fdc` in all 24 rows (matches `bin.sha`). Driver: 24 rows rc=0, `DRIVER-DONE`.

## Witnesses
24 of 24 rows: gate = 1, C0 = 1 (`[DPRICE] lambda=inf`, `[ORDER] hold_s=0` both ends), C1(A) = 1 (no `[GIVEUP]`, `gave_up=0`, `floor_rx = floor_late = 0`),
C2 = 1. Given-up share 0 everywhere. No stop for the coordinator.

## Per-cell nulls (n = 12 rows, mean / sd / sd_up at df 11)

| metric | RT-S (D4) | O1-S |
|---|---|---|
| content ln d_mean | 4.1865 / 0.0883 / **0.1504** | 4.3450 / 0.1814 / **0.3089** |
| d_mean (geometric of ln) | 65.8 ms | 77.1 ms |
| d_p50 ms | 58.2 / 7.19 / 12.2 | 49.6 / 4.63 / 7.89 |
| d_p99 ms | 172.7 / 9.9 / 16.8 | 317.2 / 74.6 / 127.1 |
| delivered share σ | 1.0000, sd 0 (lost 0 in all 12 rows) | 1.0000 (lost 0.5 per row, sd 0.52, sd_up 0.89 packets) |
| late3 | 681 / 601 | 7 993 / 5 217 |
| reorder | 23 272 / 1 600 | 13 469 / 1 384 |
| goodput, inner TCP (reported): ln_gp / Mbit/s | 2.7209 / 0.0172 / 0.0293; 15.20 sd 0.26 | 2.5689 / 0.0329 / 0.0560; 13.06 sd 0.43 |
| median λ* (A rows, the cell's own) | 167.3 (sd 7.8) | 117.7 (sd 13.2) |
| judged verdicts per row (with terms) | 5 606 (sd 1 116) | 3 847 (sd 282) |
| unreachable share (`nan + neg`) | 0.006 % | 0.58 % (sd 0.77 %) |

O1-S outage windows (by send time; ln of the arithmetic mean delay, mean / sd / sd_up; shares): dark 5.045 / 0.315 / 0.536 (share 0.99997);
after (30 s) 3.877 / 0.210 / 0.358 (share 1.0000); affected (dark + after) 4.632 / 0.256 / 0.436 (share 0.99999); outside (pre + rest) 3.799 / 0.140 / 0.239
(share 1.0000). No content is lost in the outage at λ = ∞ (path 1 carries it, late): the cost is delay, not delivery.

Predicted Δ ln d̄ and Δσ from removing late content (report-only, §S0), O1-S, 12 rows:

| form | λ = 0: Δ ln d̄ mean (row range) | λ = 0: Δσ | λ_m = 124.45: Δ ln d̄ mean (row range) | λ_m: Δσ |
|---|---|---|---|---|
| stranded | -0.504 (-0.810 to -0.225) | -0.255 (-0.273 to -0.156) | -0.340 (-0.772 to -0.023) | -0.115 |
| bound | -0.691 | -0.460 | -0.354 | -0.119 |

Flag: this is 15 to 100 times the §7 P3 prediction (-0.004 to -0.035) and its Δσ (-0.26, about the dark 30 s of 120 s) shows that the removed set is
everything delayed past m_λ·d_pre in the dark window, i.e. the path-1 queue under the 18 Mbit/s hold, not only resend-closed stranded packets.
The operational `stranded` form is therefore an upper estimate; the prediction is not a resend-count. It is report-only; no clause rests on it.

## n for s2 and s3 (`regdp\nsize.py` form: t(2n-2)·sd_up·√(2/n) <= margin)

| session | scored metric | sd_up | margin | n per arm |
|---|---|---|---|---|
| s2 RT-S, delay rail C5 | ln d_mean | 0.1504 | 0.121 | **14** |
| s2 RT-S, σ clause | σ / lost | 0 (no variance in 12 rows) | the cost prediction | not computable from this null; the clause cannot be sized by sd_up = 0 |
| s2 RT-S, delay band (reported) | ln d_mean | 0.1504 | RT-H's -0.0016 | none (> 2000): stays reported with its band, as §2 |
| s3 O1-S, benefit C4 | ln d_mean | 0.3089 | 0.225 (smallest row of the predicted stranded Δ at λ = 0) | **16** |
| s3 O1-S, rail C5 | ln d_mean | 0.3089 | 0.121 | 52 |

By the registered rule the binding n for s3 is 16 (the benefit clause). The rail clause alone would need 52, because the rail margin is smaller than the
predicted benefit; it is a TRADE test only when a rise is seen, and the coordinator decides whether to size it. If the margin were B0 at λ_m's low end
(-0.023, the stranded form at one row), n = 1 365: not a target. s2: the σ clause has no sd to size from (open: needs a declared minimal σ effect for RT-S,
or the B rows' own variance); n = 14 is the rail's.
Rows: s3 16 × 3 = 48 (≈ 2.7 h at 205 s); s2 14 × 3 = 42 (≈ 2.4 h); together 90 rows ≈ 5.1 h: they do not share one 5 h session.

## The confound: one diag line per judged gap entry (main, s0 binary)

Counts in this pack are exact line counts of `[GIVEUP-L]` (entries with flow terms) plus `[GIVEUP-NS]` (stale: already acked) per log.

| cell | log | lines per row: min / mean / max | total, 12 rows |
|---|---|---|---|
| RT-S | client (data sender) | 97 437 / 111 815 / 145 296 | 1 341 775 |
| RT-S | server | 4 153 / 6 306 / 7 632 | 75 667 |
| O1-S | client | 252 890 / 333 432 / 398 703 | 4 001 184 |
| O1-S | server | 2 001 / 3 845 / 6 782 | 46 135 |

Of these, `[GIVEUP-NS]` is about 95 % (RT-S client) and 99 % (O1-S client). Per-row figures are in `dp-s0\counts.txt`, the per-seq split in `tree.txt` (`judged`, `stale`).
Each line is one synchronous log write in the client's `serve_gaps`; the client's rate is 0.8 to 3.3 k lines/s (RT-S 0.9 k, O1-S 2.8 k). This is the logging load
the rho-seat regression note names as hypothesis H1 (`rhodel-regression.md`: 0.4 to 2.3 M lines per row on the pre-tick arm). A later binary with the tick-format
per-second summary writes one line per tick (about 145 lines per row) and may read differently on the delay metrics: these nulls are the per-entry-logging machine's,
and s1 to s3 carry over only if the binary and its logging are the same (open, as §4 states).

## Open
- s2's σ clause has no sd (0 lost packets in 12 rows).
- O1's predicted effect is far above P3; the stranded set includes the standing path-1 queue.
- Carry-over to a later binary: the delay nulls depend on the per-entry logging above.

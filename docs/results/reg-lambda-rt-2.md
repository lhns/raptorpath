# Registration (FROZEN at the end): change (c) re-run of the unresolved cells, O1-S-r and RT-S-r, VM1

Follows `reg-lambda-rt.md` (frozen 2026-12-30T17:16:51Z, sha256 192ef1d8...; with its on-VM addenda `addendum-R.txt` and
`addendum-topups.frozen.txt`), whose two sessions S1 and S2 scored NOT merge-class by the frozen text:

- **O1-S-r C1 (benefit) NOT shown.** C1 is the whole-row Δ ln d_mean ("C1 benefit, O1-S-r: Δ ln d_mean (whole row) below 0 beyond
  its band"; merge rule "O1-S-r C1 WINS (delta ln d_mean + band < 0)"); ΔU and the dark window are not in the merge rule. Measured
  Δ = −0.452, own band 0.201, registered band 0.546 (from `dp-s0b.md`'s O1-S null sd_up 0.4687, a no-rate source applied to rate
  rows); −0.452 + 0.546 > 0.
- **RT-S-r delay rail UNRESOLVED** (band at n_final above its margin, §4 of `reg-lambda-rt.md`: "reported UNRESOLVED, not run
  longer"): Δ +0.0005, own band 0.0036, registered band 0.244 from the VM2 placeholder sd 0.151 (df 46) that A2.4 lists in the
  wider-of rule. (The first scorer printed "BROKEN (TRADE)" here; corrected, see `lrtscore.py` in `lrt-kit`.)
- **RT-H-r** SAME, both rails inside, C0/C2 clean: it carries over unchanged (same binaries, below) and is not re-run.

This registration re-runs ONLY O1-S-r and RT-S-r, on fresh rows, with bands whose provenance matches the cells (VM1, a rate set,
the same two binaries). The S1/S2 rows are not pooled into the verdict: they are this registration's source (its pilot).

## 1. Arms (unchanged; pinned by binary sha so that RT-H-r's SAME carries over)

| arm | tree | tar sha256 | binary sha256 |
|---|---|---|---|
| A | github main 31d6551b10b794c00d9712ba24a1d88102be7b62 (λ = ∞, wire v13) | 9d8d8fea37f12d53643831e8f19517cc4b7d059c25454747e336245aca5e86d5 | 3907e44e30505d7b28c201b321009c54e02f1df7734f8a8fcae2696b795fcf88 |
| B | `lambda-rt` e37b07df9bffac929318aa56748e25481f332c86 (ADR-0099, λ = 124, wire v14) | ea77101dacfeb3e73877eb4501f09cdfcfc37e43f94d500e29b7a9afae4f3ebf | 79ed9f4a6da83d4145a46d1182e01c56e714f9e97cb62becbd8ea38a8ed37e87 |

Rebuilt on VM1 from the same tars (tar sha256 checked on both ends), `--release --locked -p raptorpath --bin raptorpath`, fresh
target dirs, at the same paths as the first build. **If either binary sha differs from the table, no row runs** (the carry-over
of RT-H-r and the source bands rest on it). No config file on either arm; `--hint realtime`.

## 2. Rows, rate, witness (unchanged from `reg-lambda-rt.md` §2 and A2.3)

- Rows, rig and witness exactly as `reg-lambda-rt.md`: O1-S-r = O1 row on S links, RT-S-r = D4 row on S links, 120 s, `--diag 1`,
  `--content-udp 600`; the per-row witness `witness.py` (C0, version 13/14, DPRICE inf/124, ORDER hold 0, GIVEUP-L, rate echo, the
  content gate, A: no give-up and no floor, B: C2 at 124); VOID rows are logged, not re-run, not scored.
- **The rate: the frozen R values are reused, not recomputed** (no calibration block): R_S = 14.45 Mbit/s (A), 14.35 Mbit/s (B),
  from S1's `addendum-R.txt` (frozen 2026-12-30T18:28:00Z, rule R = 0.95 × the arm's own mean witnessed no-rate goodput). Shipped as
  `rates.frozen.txt` (sha256 73f52b22...), identical to S1's `rates.txt`. Provenance: reusing them keeps the rate condition of the
  source rows that set this registration's bands.
- **Fresh rows only**: no S1/S2 row enters the verdict.

## 3. Bands, margins, n (rule of `reg-lambda-rt.md` §4: smallest n per arm with t(2n − 2) · sd_up · √(2/n) ≤ margin, sd_up the 95 % upper confidence limit of the null sd at its df, t from the rig's table `content_stream.T975` (next lower row, 2.000 above df 60), never below 6)

Registered null sd = **the A arm's spread over this change's own S1 rate rows on VM1** (`lrt-vm1/aspread.txt`, computed by
`lrtscore.load` on the S1 pack, witnessed rows only). Provenance per band:

| cell | metric | sd (df) | sd_up | source and why it is valid |
|---|---|---|---|---|
| O1-S-r | ln d_mean (whole row) | 0.238714 (6) | 0.532463 | S1 O1-S-r, arm A, 7 rows: VM1, rate R_S, O1 row, binary 3907e44e (post drain fix and tail-sweep fix), the same arm A as here |
| RT-S-r | ln d_mean | 0.002782 (5) | 0.006964 | S1 RT-S-r, arm A, 6 rows: VM1, rate R_S, D4 row, binary 3907e44e |
| both | ln σ | none | — | the A arm's σ is exactly 1 on every rated S1 row (sd 0): no band from the A spread; the session's own pooled band governs (the wider-of rule with 0) |

The A arm is the base (no give-ups); B's own spread is smaller on O1-S-r (sd 0.054), so the A spread is the conservative null.

**Prediction (from S1, the measured size):** O1-S-r Δ ln d_mean = −0.452 (S1 own 95 % interval [−0.654, −0.251]).
**Margins** (the frozen construction: a benefit clause's margin is the low end of the source effect's 95 % interval, as
`reg-lambda-rt.md` took 0.592 from `lambda-sweep.md`'s [−0.819, −0.592]):

| cell | clause | margin | n per arm |
|---|---|---|---|
| O1-S-r | C1 benefit: Δ ln d_mean + band95 < 0 | 0.2506 (= 0.45204 − 0.20148) | **37** (t 2.000 · 0.532463 · √(2/37) = 0.2476 ≤ 0.2506; n 36 gives 0.2510) |
| O1-S-r | delay rail, one-sided against the predicted low end: band < ln 1.129 + 0.2506 | 0.3719 | 18 (below 37) |
| O1-S-r | goodput rail | 0.0513 | 6 (no registered σ band) |
| RT-S-r | delay rail | 0.121 | **6** (floor; 2.228 · 0.006964 · √(2/6) = 0.0090) |
| RT-S-r | goodput rail | 0.0513 | 6 (floor) |

- **n is fixed here: no stage-1 re-estimate, no top-ups** (the bands now come from valid VM1 rate rows). A clause whose band95 at
  the rows actually witnessed exceeds its margin is reported UNRESOLVED (VOID rows lower n; they are not re-run).
- **Rows and time:** 2 × 37 O1-S-r + 2 × 6 RT-S-r = 86 rows; at S1's measured 178 s per row (driver log, all cells 177.7-178.6 s)
  15 300 s, beyond one session's 16 000 s hard stop with its margins, so **two chained sessions**, each a block (ABBA inside it; no
  contrast across sessions, the combination of `reg-lambda-rt.md` A2.4: B − A within each block, weights n_A n_B / (n_A + n_B),
  band from the pooled within arm × block sd):
  - **T1:** passes 1-6 over (O1-S-r, RT-S-r), then passes 7-19 O1-S-r only: 24 + 26 = 50 rows, about 2.5 h.
  - **T2:** passes 20-37 O1-S-r only: 36 rows, about 1.8 h.
  - Order rule (`reg-lambda-rt.md` A5): the cells rotate by (p − 1) mod (cells in the pass); within a cell the arms run A, B when
    (p + j) is even, B, A when odd.
  - A pass that cannot finish before the driver's hard stop (16 000 s; 215 s per row estimated, + 400 s) is not started
    (`TIME-STOP`, logged); its rows are missing and the affected clauses are read at the witnessed n (UNRESOLVED if the band then
    exceeds the margin). Never shortened, never run longer.
  - Each session under `timeout 17400` on the VM, chained by `launcher.sh` (T2 keyed on T1's `CHAIN-DONE` and an idle VM),
    `CHAIN-DONE` last in each `chain.log`; VM idle after T2. Two failed or VOID rows in a row stop a session (`RIG-BROKEN`,
    operational, as before).

## 4. Clauses and verdict (as `reg-lambda-rt.md` §3 and A2.4; only the bands and margins above change)

- Score U = ln g_kBps − 50 ln d_mean on the content flow; B − A on arm means; band95 = the wider of the session's own pooled band and
  the registered band t(df) · sd_up · √(Σ (w/W)² (1/n_A + 1/n_B)) with the registered sd_up above.
- **C1 (O1-S-r):** Δ ln d_mean (whole row) + band95 < 0 → WINS. The dark-window and after-window delays, d_p95, ΔU are reported.
- **Rails (both cells):** delay Δ ln d_mean + band95 < ln 1.129; goodput Δ ln σ − band95 > ln 0.95. A broken rail is a TRADE for the
  owner. A clause whose band95 exceeds its margin (table above) is UNRESOLVED.
- **RT-S-r verdict:** U SAME / WINS / DOMINATES (ΔU ± its own band).
- **Witness and gauge:** C0 and C2 clean on every row; B's give-up gauge acts on every O1-S-r row; A gives nothing up.
- **Merge rule:** O1-S-r C1 WINS, RT-S-r SAME or better, no rail broken or UNRESOLVED in either cell, C0 and C2 clean on every row,
  and RT-H-r as carried over from S1 (SAME, rails inside; same binary shas). Anything else goes to the owner.
- **Predictions:** O1-S-r Δ ln d_mean ≈ −0.45 (WINS at n 37 if the S1 size holds; a true effect at the low end −0.25 resolves only
  about half the time), Δ ln σ ≈ −0.014 (inside the rail), dark-window Δ ≈ −0.80; RT-S-r SAME, Δ ln d_mean ≈ +0.0005,
  Δ ln σ ≈ −0.0003.

## 5. Kit (`SP\release\lrt2-kit\`; on the VM in `~/lrt`)

The frozen lambda-rt kit with three changes: `driver.sh` has modes `r2smoke` (unscored, pass 1, O1-S-r A and B at the frozen R),
`t1` and `t2` (the pass plans above, R read from `rates.frozen.txt`, no calibration and no re-estimate); `reest.py` is dropped;
the host scorer is `lrtscore2.py` (the frozen `lrtscore.py` with the UNRESOLVED label fix, REG_SD and margins of §3, cells O1-S-r
and RT-S-r). `witness.py`, `gscore.py`, `build.sh`, `chain.sh`, `launcher.sh`, `pack.sh` are byte-identical to the frozen kit.

```
f8be4772a1394a690b5396b86a20bdb25b96bbd89dc5470df880dfca5dc8a2aa  build.sh
39791c535f942fcdc68812cfdb0542ec0f65d1d88038bb152e9a4982b06c019e  witness.py
9356f7cd4d0e21cfe9d5c6e6178389ccf475c9381d7374acdac14da77bfd15b1  gscore.py
df0367b2129674fe980327ee5d1effc394a78c833e1554fdd7b5086d7683ce95  driver.sh
ff39ad8a4e2658b8799df800cf9c2677d9546492ece99ccc9ca126ca895b28e6  chain.sh
b919d12d4ea9ad5a47e4f86f402499e23cf9d20417cf4f26ffd2c50f284c31bf  launcher.sh
1c3a6a7334f9c1c7f7d5b87663e09d58ab0bfe7410566e1013648d39135a4ab8  pack.sh
73f52b220ae290792b32da2c063cff6d41251fae58751922943a09ac918a4b40  rates.frozen.txt
kit.list sha256 4a72f641d67f569414ec9aa66993fd1b9e7e7734491eeb83c38d4168a59671c8
host scorer lrtscore2.py sha256 4dbf6fbee21ef17efbe3353a733fa4f1680d89776b00d235e47f74c38bf2bf36
corrected frozen-session scorer lrt-kit/lrtscore.py sha256 b29b9bf07d2c8fb07723e9e63c6abfade8ea43256daa3265c8d3f2cf796484cc
```

**Freeze order:** this file is frozen (below) before any row, the smoke included; the smoke (2 rows, own dir, unscored,
`SMOKE-OK` needs both rows witnessed and B's give-up gauge acting) runs after the freeze and before T1.

**Scoring (host, after T2's `CHAIN-DONE`):** `python -I lrtscore2.py <untarred T1 pack> <untarred T2 pack>` in `SP\release\lrt2-kit\`;
`python -I gscore.py tree <pack> --lm 124` per pack for C2 and the λ* curve. Write-up: `docs/results/lambda-rt-vm.md` on branch
`results-lambda-rt`, a section for this re-run.

Rebuild on VM1 (before the freeze, no row run): both tars OK on both ends, binaries A 3907e44e30505d7b28c201b321009c54e02f1df7734f8a8fcae2696b795fcf88, B 79ed9f4a6da83d4145a46d1182e01c56e714f9e97cb62becbd8ea38a8ed37e87, equal to the table.

FROZEN 2026-12-30T20:42:28Z, before any row (smoke included): sha256 of this file above the "Rebuild" line: 3a1ef0c59a2debd5af26f26276cb618d84b6959e092bb987c5f2a7c55bebfe10

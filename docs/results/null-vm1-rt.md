# VM1 null bands for Realtime H (D4 + content 600, forwarded sender, 120 s rows)

Source: the ABBA rho-deletion identity cell on VM1, `rhoid-vm1/` (56 rows, n = 28 per arm, 14 quads), scored in `rhoid-vm.md`; scripts `SP\rhoid-null.py`,
`rhoid-rt.py`; bands tool `tools/soak/content_stream.py bands` (`rhoid-bands-vm1-rt.txt`). Binaries A and B differ by the rho-seat deletion only.
**There is no clean null here.** Both arms differ by a real code change, so the observed B - A (ln gp -0.0656) is not a null difference. The sd's below are
within-arm (an arm's rows are the same binary), so they are null spreads; the arm-mean difference is not used. t = 0.975 quantile at the stated df.

## Bands at n = 28 per arm (ln = natural log of the row metric)

| metric | sd_pooled (row) | pooled band95 = t(54) sd sqrt(2/28) | paired-by-quad band95 = t(13) sd_q / sqrt(14) | sd of quad diff | VM2 (content-null2, n 23) |
|---|---|---|---|---|---|
| ln goodput | 0.1170 | **0.0627** | **0.0617** | 0.1068 | 0.0442 |
| ln d_mean | 0.00284 | **0.0015** | **0.0014** | 0.00248 | 0.1295 |

- Pairing by quad (ABBA, A rows 1 and 4, B rows 2 and 3) buys nothing for goodput (0.0617 against 0.0627): neighbouring rows are not correlated
  (lag-1 autocorrelation of residuals -0.14 goodput, +0.17 delay; both p > 0.2). Use the pooled formula, or the paired one, they agree.
- Same-binary pairs inside the quad (A1 - A4, B2 - B3) give per-row sd 0.123 and 0.116 for goodput, equal to the pooled 0.117: the noise is the rows' own.
- VM1's goodput noise is bigger than VM2's (sd 0.117 against about 0.07 implied by VM2's 0.0442 at n 23) and VM1's delay noise is about 75 times smaller
  (ln d_mean sd 0.0028; VM2's 0.218 comes from heavy-tailed content rows, VM1's d_mean sits at 23.5 ms with d_p99 43.5 ms).
  So on VM1 the Realtime H delay rail is resolved at any n, and the goodput rail is the limit; on VM2 it is the other way round.

## n per arm needed to resolve the rails (band95 below the rail; same sd, t at 2n - 2 df)

| rail | pooled n per arm | paired by quad: quads (n per arm) | band95 at n 12 / 20 / 28 (pooled) |
|---|---|---|---|
| goodput 0.95x: ln 0.95 = 0.0513 | **42** | 20 quads (40) | 0.0991 / 0.0749 / 0.0627 |
| delay 1.129x: ln 1.129 = 0.1213 | 2 (any registered n; the band at n 12 is 0.0024) | 2 quads (4) | 0.0024 / 0.0018 / 0.0015 |

- n = 28 per arm (the registered n for this cell) does NOT resolve the goodput rail on VM1: its band 0.0627 is above the rail margin 0.0513; it needs n = 42 per arm
  (about 84 rows, 4.8 h at 205 s a row, one session's limit is 5 h) at this sd. A candidate whose goodput difference lies within +-0.063 of zero is not
  distinguishable from main at n 28.
- The delay rail is resolved by a tiny n; the band of 0.0015 means VM1 sees a delay change of 0.15 % (50 x 0.0015 = 0.076 in U at delta 50, which is
  U-relevant even though it is far under the rail).
- The cell's own caveat: the sd is the within-arm sd of this rho-deletion session (28 rows per arm over 3.2 h); a different binary pair or time of day may differ.

## Comparison

- **VM2 (content-null2, same binary both arms, n 23, `content-null2.md`):** goodput band 0.0442 (VM1 0.0627, 1.4 times wider), delay 0.1295 (VM1 0.0015, 86 times narrower).
  The rails resolved at n 28 per arm: VM2 delay no (needed about 27), goodput yes; VM1 delay yes, goodput no (needs 42). Do not mix the VMs: a Realtime H
  registration must say which VM and take that VM's bands (the rho deletion cell's registered bands were VM2's and its goodput clause was out by 0.003 of
  the VM1 own band).
- **PAWS diagnosis VM1 paired intervals (`ohold-tcp-diag.md`, 12 passes, paired by pass, 11 df):** Binf (order hold inf, identity with main) goodput +0.005 +- 0.019,
  Ar +0.010 +- 0.024; delay +0.002 +- 0.004 and -0.006 +- 0.008. Those are the null-like arms of that rig: at n 12 their goodput half-width is 0.019 to 0.024, against
  0.099 here (pooled, n 12) or 0.062 here (14 quads paired): 4 to 5 times tighter. Their delay half-widths (0.004 to 0.008) are 2 to 3 times wider than here
  (0.0024 at n 12). The cell is not the same row (different arm count and driver, "arm order rotated every pass" and a different content d_mean level, 28 against 23.5 ms;
  I did not establish why the goodput noise differs 4 to 5 times). The goodput noise of the identity guard cell (sd 0.117 per row) is the
  larger one; any Realtime H registration on VM1 sized from the PAWS diagnosis's +-0.019 would be 4 to 5 times too optimistic for goodput.

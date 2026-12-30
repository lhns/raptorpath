# Result: main vs the TUN-drain-fix head at Realtime 100+50, no rate (VM1, one block)

Registration (frozen before any row): `reg-mvd.md`. Question and sizing: `main-vs-drain.md`. Run 2026-12-29, VM1, 56 rows ABBA, one session; scorer `mvd-score.py` (unchanged, ran on the real layout without edits). Raw rows: a scrubbed copy kept outside the repo.

## Identity and rows
- A = main `9e89f4e7`, binary sha256 `8dc4fa914a1f...` (meta `bin_sha256` on every A row); T = `0eedeab2`, binary `a800967ade2f...` (the ladder's T binary). Both built on the VM, smoke OK, driver rc=0, CHAIN-DONE.
- Witness: 56 of 56 rows witnessed, 0 VOID (A rows: `[DPRICE] lambda=inf` and `[ORDER] hold_s=0` in both logs; T rows: no `[DPRICE]`, `[ORDER] hold_s=` present; row gate passed).

## Verdict (frozen rule: Welch 95 % interval of ln goodput A - T)
ln gp A - T = +0.0518, se 0.0303, t +1.71, df 52.2, 95 % CI [-0.0091, +0.1127]. The interval contains 0: **null stands, no difference.** H1 (main slower by 9-10 %, ln gp about -0.10) is not supported: the point estimate has the opposite sign and -0.10 lies far outside the interval. The block excludes main being slower than T by more than 0.9 % (ln gp -0.0091); it does not exclude main being faster by up to 12 %.

## Numbers (n = 28 per arm)
| measure | A (main) | T (drain fix) | A - T | 95 % CI |
|---|---|---|---|---|
| goodput Mbit/s | 62.94 (sd 6.18) | 59.91 (sd 7.41) | +3.03 | [-0.63, +6.69] |
| ln gp | 4.1373 (sd 0.1022) | 4.0855 (sd 0.1235) | +0.0518 | [-0.0091, +0.1127] |
| ln d_mean (content) | 3.9051 (sd 0.2317) | 3.9320 (sd 0.1994) | -0.0269 | [-0.1429, +0.0892] |
| d_mean ms (content) | 50.97 (sd 12.08) | 52.03 (sd 10.94) | -1.06 | [-7.25, +5.13] |

ABBA-quad paired (n = 14): goodput A - T +3.03 Mbit/s, se 1.98, 95 % CI [-1.27, +7.33]; ln d_mean A - T -0.0269, se 0.041, CI [-0.116, +0.063]. Same sign and a wider interval than Welch.

Content delay: no difference (interval contains 0, no prediction registered).

Per-row goodput (Mbit/s, row index and arm): 1A:71.7 2T:67.8 3T:55.2 4A:69.3 5A:64.2 6T:58.8 7T:68.3 8A:60.7 9A:66.6 10T:66.3 11T:68.9 12A:67.3 13A:57.0 14T:64.8 15T:66.7 16A:67.1 17A:57.9 18T:57.8 19T:64.5 20A:52.6 21A:66.2 22T:51.6 23T:55.8 24A:58.7 25A:65.1 26T:56.5 27T:70.8 28A:57.4 29A:68.3 30T:58.2 31T:53.8 32A:69.3 33A:66.6 34T:49.6 35T:56.7 36A:69.3 37A:58.5 38T:58.9 39T:77.7 40A:67.1 41A:49.5 42T:46.3 43T:66.2 44A:58.3 45A:66.3 46T:61.0 47T:58.2 48A:59.4 49A:70.7 50T:47.7 51T:56.0 52A:60.8 53A:66.4 54T:54.8 55T:58.7 56A:50.1

## Reading (not a verdict of this block)
- The earlier estimate (hfx A n = 35 against ladder T n = 8, A about 60-61 against T about 67) was cross-session; this same-session ABBA block puts T at 59.9, not 67. The ladder T figure (n = 8) is not reproduced; the earlier gap was between sessions, not between arms.
- Row sd is 6-7 Mbit/s (10-12 %): the design resolves about 6.7 Mbit/s at this n; the observed +3 Mbit/s is inside it.
- No merge, rail or law verdict follows from this block.

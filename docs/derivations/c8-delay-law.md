# c8-delay-law: the in-order delay at c8 under a pinned store (formula first, 2026-12-03)

Nodes: `rec-defect-full-store-holes`, `cc-defect-bbrrs-c8-delay`, `store-fix-holding-time`,
`store-law-derivation`. Host only: stored rows, engine source read, no engine change, no VM.
Everything here is **post hoc** on rows already scored (plans 54b, 56, 69c1 G3, 70a). Nothing is
registered. §5 drafts the run that would test it.

**Scope: Bulk only.** Every row read here is a Bulk row. The law does not hold off Bulk: see §0,
"Out of sample".

Base: github/main `2f6a2067`. Scripts and outputs in `c8-delay-law/` (§7).

## 0. Result

**Formula.** Under a pinned store, a lost seq keeps its store slot from emission until the sender
learns that it was repaired. The in-order frontier waits on the oldest such seq.

```text
(A) store, Little, pinned:   O − F  =  r_h · ( L̄ − Ē_o − m·E_r )
(B) hole life, class j:      L_{x,j} = max(V, τ_x) + j·τ_r + E_r
(C) frontier:                D = ∫₀^∞ [ 1 − exp( −Σ_{x,j} λ_{x,j} · (L_{x,j} − a)⁺ ) ] da
```

Read as a room term plus an additive term:

```text
D  ≈  (O − F)/r_h  +  Ē_o + E_r + τ_r·g(λ₁τ_r) − 1/Λ_run          g(u) = 1 − (1 − e^{−u})/u
```

- The **room term**, (O − F)/r_h, has slope 1 on the hole birth rate r_h. No κ is fitted.
  - On the room axis, slope 1 is close to an identity: Little's law plus hole lives of nearly equal
    length give it.
  - It is **untested on r_h**: every stored row has the same r_h.
  - The non-circular evidence is the repair loop's fire age. It matches the V derived from the room
    within 1–3 % on every big-room arm (§1.3).
  - Three readout choices were made after seeing the data: F counted once, r_h instead of r·p, and
    O instead of C. Each moves the room term by 1–4 % (§1.2).
- The **additive term** is made of the repair loop's clocks:
  - Ē_o: the lost original's own round trip, which F already counts;
  - E_r: the repair's round trip;
  - τ_r·g: the frontier waiting on holes whose repair was lost. Their retry spacing is
    τ_r = max(pooled cooldown, 9/8 of the repair path's clock).
- The gap horizon (`MAX_NACK_GAPS` = 20), the report tick, the 64-range SACK cap and the
  per-report repair cap do not enter the additive term. G_h sets the room: whether holes queue for
  visibility at all (§2.5).

**F(C), the round-trip occupancy.**
- Every leg's wire part sits at its controller's window (0.91–0.96 of quinn's cwnd), except main's
  slow leg (0.28–0.33).
- The send-queue part is quinn's fast-leg queue (B₀, Little closes within 3 % at pool ≥ 1 024).
- Placement holds the fast leg's loop at E₀ = (W₁ − W₀)/(2T·ln(r₀/r₁)), within 0.89–1.13 on every
  arm at pool ≥ 1 024.
- Under our BBR all wire parts are window-bound, so F is controller-set and flat in C (1 562–1 604).
- The window-bound reading holds only at pool ≥ 1 024. At smaller pools the store binds before the
  windows do (r₀W₀/cwnd₀ 0.18–0.80).
- Under main, the slow leg's wire queue is not window-bound. It is the store's residual, shared with
  the hole room. So W₁ falls with the pool, and E₀ and the send-queue part follow it through
  placement (§2.6).
- What splits the store between main's W₁ and the room is **not derived**.

**Residuals (plateau window, arm medians, §3).**
- **Room route** (D from (A)–(C) with V solved from the measured room):
  - −0.31 … +0.18 s (−6.8 % … +2.2 %) on every arm with room/r_h > 1 s, both controllers, as first
    read;
  - **corrected (`auto-store-identity.md` §6): −0.41 … +0.03 s (−10.8 % … +0.3 %).** F counted the
    46–82 coded datagrams/s (F_c = 12–18 seqs) and r_h counted their losses. With coded out of F and
    r_h, every big-room residual moves by −0.07 … −0.15 s and the sign split between the controllers
    disappears. The fire route and the bracket move by ≤ 0.002 s. The room step (§4.2) and the
    3 ms/seq cost (§4.1) are unchanged;
  - our BBR's arms no longer miss (the reviewer's 3F/r form missed them by 0.16–0.56 s);
  - it **fails the small-room arms** (pools 80–1 024 on main, lever B at every pool): it over-predicts
    by 0.04–0.30 s (17–151 %). There V = room/r_h is ill-conditioned: 1–4 % of F moves it by the
    whole miss.
- **Fire route** (the same frontier fed V from the repair loop's own fire-age gauge, not the room):
  - −0.02 … −0.21 s on every arm, ≈ −0.7·E_r, flat across the SACK regimes;
  - with the retry classes left out, the residual is +0.00 … +0.20 s. The truth is bracketed on every
    arm. The realised share of the retry term rises with the pool: 0.01–0.32 at pools ≤ 384,
    0.18–0.71 above. Why is open (§3.3).
- **Against A itself** (D − room/r_h, measured, against the law's A): the residual is −26 … −45 % on
  main's big rooms and +15 … +32 % on ours. The fitted 1.05·room/(r·p) + 0.53 fits the big rooms as
  well as the law does. **A is bracketed, not predicted.** E_r is the contested term.

**Out of sample** (read with the reviewer's scripts, `c8-delay-law/review/`).
- **Bulk rows replicate:** 69b stage K (B, R4), 69a BASE and G2 CAND, 68 BK8 and RK8.
- **The 12 pinned Auto rows of plan 69b stage a, arms B and Z, fail:**
  - as read, F is 5 300–7 300 against O ≈ 4 086, so identity (A) has no solution;
  - D is 0.9–1.7 s, against 2.4–4.7 s on the room route, and outside the j = 0 bracket.
- The same binary replicates at hint = bulk, so the hint is the difference.
- **Cause found (`auto-store-identity.md`): the reader.**
  - F counted coded datagrams, which hold no store slot.
  - r_h missed quinn's send-buffer drops on leg 0.
  - Corrected, (A) is no longer contradicted. The hole-life model (B) still over-predicts Auto by
    ≈ 2 s, so the law stays a Bulk law.

**Two input defects found on the way (§1.2).**
- `waits.py`'s per-tick F reads +4.0–4.3 % high on every row ([DIAG] `t=` is printed to 0.1 s on
  250 ms ticks). Every stored `F_rt`, `room_rt` and κ carries it.
- r·p over-reads the hole birth rate by 1–3 %.
- Together with the frontier term they are most of the registered κ = 1.10–1.25.
- Past scores are not re-scored. With the bias removed, nothing changes:
  - 70a's label stands (A6 medians would read P2048 1.11, P1536 1.18, RP2048 1.12, RP1536 1.16,
    RP1024 1.38; F2 still fires);
  - in 69c1 G3, two witness lines that printed 24/24 would print 23/24 (one BASE κ 1.025 against
    1.05; one open − room 491 against 500);
  - no falsifier changes.

**Verdict.**
- **On Bulk, D = room/r_h + A holds at slope 1 (κ ≡ 1 on r_h) at big rooms on both controllers.**
  Post hoc, and close to an identity on the room axis. Every stored row has the same r·p, so the
  slope on r_h is untested. Off Bulk (Auto) the law fails in (B), the hole-life model
  (`auto-store-identity.md`).
- **The additive term is derived in structure. It is bracketed, not closed, in size.**
- **F is derived for our BBR (controller-set) and not closed for main** (one free store-set
  variable, W₁).

**For the store law (§4.1).**
- A seq of store above F costs 1/r_h ≈ 3.0 ms of in-order delay at c8.
- A seq spent as queue costs ≈ 2–3/r ≈ 0.2 ms, about 14 × less.
- At the store law's c8 landing (total C ≈ 273–553, below F) there is no room. The stored rows
  nearest it (P112–P256, C 224–512) **measure** D 0.04–0.09 s.
  - The law over-reads those rows by 55–150 %; only the j = 0 bracket fits.
  - Goodput has a price there: the source rate is −14 % at P112, −7 % at P160 and −2.4 % at P256.

**For our BBR (§4.2).**
- Post hoc, and 70a's ROOM-REFUTED stands. Our BBR's c8 excess at a pinned C decomposes into the
  room step (F_main − F_RP)/r_h: 1.04 / 1.57 / 2.61 s against 1.08 / 1.65 / 2.87 s measured at pools
  1 024 / 1 536 / 2 048.
  - This is a decomposition from the same rows' F, not a prediction.
  - The step is steady only at pool 1 024. At 1 536 and 2 048, main's F falls through the plateau
    window and the gap between our BBR and main shrinks: 3.10 → 1.88 s on 70a and 3.09 → 1.19 s on
    69c1.
- The reading says it closes below C ≈ F_RP ≈ 1 600 (pool ≤ 800); RP1024 keeps 477 seqs of room.
  Whether the defect routes to the store law waits on the VM draft's S5 (§5).

**Branch** `store-delay`, head in the report.

## 1. Host re-read

### 1.1 Rows, windows and the plateau statistic

Rows: every c8-100 row in the four archives, diag-ld members only (the smoke rows in 54b's archive
are skipped):

| archive | arms (n) |
|---|---|
| 54b `s54/rep54b-diag-ld.tgz` | B640, B1024, B2048, and lever B L640, L1024, L2048 (gap cap 64, a candidate seat) (6 each) |
| 56 `s56/rep56-diag-ld.tgz` | P80, P112, P160, P256, P384, P640 (4 each), P640D (1) |
| 69c1 `bbrrs69c/69c1/g3/diag-ld.tgz` | B69 = BASE (main), R69 = CAND (bbr_rs, gate off), Z69 = Z (12 each) |
| 70a `s70/run70a.tgz` | P1024, P1536, P2048, RP1024, RP1536, RP2048 (6 each) |

**The plateau statistic (written into `reread.py`'s docstring before any number was computed).** No
registration witnesses it: the statistic and the numbers landed in the same commit, and t ≥ 25 s
was already in `reg-c8-store-place.md` §12.2. The rule |dfrac| ≤ 0.15 admits ramps of about
0.1 s/s on a big-pool row.
- **PLAT** = source-phase ticks (sent < the row's final sent) with t ≥ 25 s and t ≤ the last source
  tick − 2 s.
- **Drift gauge:** dfrac = (mean D over PLAT's second half − first half) / mean D.
- A row is **on plateau** if |dfrac| ≤ 0.15. A row with fewer than 20 PLAT ticks has no PLAT value
  (none here).
- **SRC** = every source-phase tick, the scorer's window, is read beside it.
- Every quantity of a window is read over the same ticks:
  - D, the per-tick in-order delay as the score computes it;
  - C, the cap, and O, the logged outstanding (the `win=` numerator);
  - F, its wire part FW and its send-queue part FQ;
  - per leg, E (echo), W (wire), B (quinn queue) and quinn's cwnd;
  - the repair counters as window deltas (`retx`, `fp/on`, `mpr[...]` including the fire age);
  - `sack_atcap` over the window's `[SACKI]` intervals.

**Plateau result.**
- Main's big-pool arms **fail the plateau** in 600 MB rows: P2048 3/6, P1536 2/6, B2048 3/6,
  B69 7/12, Z69 4/12 (median dfrac 0.10–0.33). D is still rising.
- Our BBR's arms pass: RP2048 6/6, RP1536 5/6, RP1024 6/6, R69 12/12.
- The small pools are mixed: 2/6 to 5/6, with |dfrac| driven by noise on a small D.
- §3 reports residuals on on-plateau rows separately. The failure is the row-length evidence for §5.

### 1.2 Two corrections to the stored readouts

1. **F reads 4 % high in `waits.py`.**
   - `waits.py` (line 224) takes each leg's rate per tick as Δtx/Δt. The `t=` field is printed to
     0.1 s on 250 ms ticks, so Δt alternates 0.2/0.3 and the mean of Δtx/Δt is biased high.
   - Here F = Σ_x Σ_k Δtx_{x,k}·E_{x,k} / T, which counts each datagram once. Its rates close
     against the counters: r₀ + r₁ = 11 831 at P2048 PLAT, against r + retx = 11 779 (the rest is
     control datagrams).
   - **F_b/F = 1.039–1.043 on every arm** (`law.out`, F composition).
   - At P2048 that is ≈ 100 seqs of room, or +0.3 s of room/(r·p). Every stored `F_rt`, `room_rt`
     and κ (`waits.out`, `vm_read.out`, `s70_score`) carries it. `waits.py` is left unchanged, since
     scored outputs are pinned to it.
2. **The hole birth rate is r_h = Σ_x (r_x − on_x)·p_x, not r·p.**
   - Here r_x − on_x is the leg's originals and p_x the leg's `[TRUTH]` loss.
   - Repairs go 72–75 % on the lossier slow leg, so p over all egress over-reads the originals' loss.
   - **r·p / r_h = 1.010–1.029.**
3. The room is read off O (the logged outstanding), not C: pin is 0.65–0.85, and C − O is 6–12
   seqs (`room` against `roomC`).

### 1.3 Arm medians on the plateau window (`reread.out`, `law.out`)

D in s; C, O, F, room in seqs; E in s. FW is the wire part Σ r_x·W_x and FQ the send-queue part
Σ r_x·(E_x − W_x). B₀ is quinn's fast-leg queue. Fire age is the mean live-flight age at repair fire
(`mpr[... age=]`, window mean).

| arm | D | C | O | F | FW | FQ | B₀ | room O−F | r_h | room/r_h | E₀ | E₁ | fire age | sack_atcap | on plateau |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P80 | 0.031 | 160 | 154 | 147 | 137 | 9 | 10 | 8 | 211 | 0.04 | 0.016 | 0.045 | 0.024 | 0.00 | 3/4 |
| P112 | 0.038 | 224 | 218 | 208 | 196 | 13 | 11 | 10 | 252 | 0.04 | 0.019 | 0.046 | 0.028 | 0.00 | 4/4 |
| P160 | 0.053 | 320 | 313 | 307 | 292 | 19 | 15 | 5 | 289 | 0.02 | 0.026 | 0.048 | 0.036 | 0.00 | 4/4 |
| P256 | 0.089 | 512 | 504 | 493 | 464 | 29 | 18 | 11 | 314 | 0.04 | 0.039 | 0.065 | 0.060 | 0.00 | 3/4 |
| P384 | 0.166 | 768 | 760 | 739 | 680 | 55 | 33 | 21 | 323 | 0.06 | 0.057 | 0.094 | 0.100 | 0.00 | 4/4 |
| P640 | 0.359 | 1 280 | 1 271 | 1 221 | 1 116 | 108 | 49 | 53 | 323 | 0.17 | 0.096 | 0.147 | 0.203 | 0.00 | 2/4 |
| B640 | 0.357 | 1 280 | 1 273 | 1 225 | 1 125 | 108 | 55 | 46 | 326 | 0.14 | 0.097 | 0.147 | 0.202 | 0.00 | 5/6 |
| L640 | 0.286 | 1 280 | 1 272 | 1 251 | 1 140 | 102 | 59 | 21 | 327 | 0.07 | 0.099 | 0.145 | 0.146 | 0.00 | 5/6 |
| P1024 | 0.766 | 2 048 | 2 038 | 1 905 | 1 315 | 578 | 494 | 131 | 329 | 0.40 | 0.157 | 0.188 | 0.534 | 0.47 | 3/6 |
| B1024 | 0.880 | 2 048 | 2 042 | 1 846 | 1 605 | 247 | 169 | 198 | 328 | 0.60 | 0.152 | 0.215 | 0.586 | 0.56 | 2/6 |
| L1024 | 0.473 | 2 048 | 2 039 | 2 003 | 1 568 | 438 | 401 | 38 | 329 | 0.11 | 0.163 | 0.209 | 0.225 | 0.03 | 3/6 |
| P1536 | 3.310 | 3 072 | 3 064 | 2 122 | 1 414 | 708 | 681 | 943 | 330 | 2.88 | 0.174 | 0.205 | 3.009 | 1.00 | 2/6 |
| P2048 | 5.416 | 4 096 | 4 086 | 2 439 | 1 475 | 896 | 855 | 1 645 | 325 | 4.99 | 0.205 | 0.231 | 4.883 | 1.00 | 3/6 |
| B2048 | 5.806 | 4 096 | 4 089 | 2 386 | 1 506 | 870 | 818 | 1 705 | 327 | 5.20 | 0.201 | 0.234 | 5.225 | 1.00 | 3/6 |
| B69 | 5.708 | 4 096 | 4 089 | 2 397 | 1 527 | 877 | 842 | 1 696 | 328 | 5.23 | 0.205 | 0.233 | 5.187 | 1.00 | 7/12 |
| Z69 | 5.634 | 4 096 | 4 087 | 2 373 | 1 361 | 952 | 898 | 1 715 | 329 | 5.22 | 0.204 | 0.215 | 5.235 | 1.00 | 4/12 |
| L2048 | 0.867 | 4 096 | 4 089 | 4 043 | 1 641 | 2 413 | 2 416 | 46 | 328 | 0.14 | 0.356 | 0.283 | 0.403 | 0.78 | 5/6 |
| RP1024 | 1.845 | 2 048 | 2 038 | 1 562 | 434 | 1 128 | 884 | 477 | 326 | 1.48 | 0.116 | 0.220 | 1.549 | 1.00 | 6/6 |
| RP1536 | 4.963 | 3 072 | 3 061 | 1 604 | 432 | 1 177 | 896 | 1 456 | 329 | 4.42 | 0.118 | 0.235 | 4.468 | 1.00 | 5/6 |
| RP2048 | 8.285 | 4 096 | 4 086 | 1 591 | 442 | 1 141 | 863 | 2 497 | 328 | 7.64 | 0.116 | 0.236 | 7.641 | 1.00 | 6/6 |
| R69 | 8.045 | 4 096 | 4 088 | 1 613 | 429 | 1 198 | 939 | 2 474 | 331 | 7.44 | 0.120 | 0.221 | 7.485 | 1.00 | 12/12 |

(The column medians are of per-row values, so O − F of the medians and the room median can differ
by a few seqs.)

- **The plateau D is higher than the scorer's source-phase D at big pools** (P2048 5.42 against
  4.40; RP2048 8.29 against 6.36). The ramp after the t ≈ 10–14 s latch is in SRC.
- **The fire age is an independent reading of the room.** It is the repair loop's own clock (the age
  of the flight a repair replaces), read from `mpr[...]`, not from the store's occupancy. At big rooms
  it sits within 0.3 s of room/r_h on every arm.

### 1.4 The sack_atcap split

- **Per arm.** The 64-range cap is at its limit on 1.00 of PLAT intervals at every room > 900, on
  0.47–0.56 at P1024 and B1024, 0.78 at L2048, and ≤ 0.03 at every pool ≤ 640 and at L1024.
- **Pooled over every row, by the window's own share** (`law.out`, last block):

| sack_atcap | rows | room-route residual | fire-route residual | fire-route residual / E_r |
|---|---|---|---|---|
| < 0.2 | 44 | −0.103 s | −0.078 s | −0.73 |
| 0.2–0.8 | 13 | −0.242 s | −0.120 s | −0.64 |
| > 0.8 | 76 | −0.144 s | −0.140 s | −0.67 |

- **Within P1024 and B1024** (sack 0.13–0.94 by row), the fire-route residual is −0.09 … −0.19 s
  with no trend in sack.
- **The SACK regime does not move the additive term** (it stays at −0.64 … −0.73 E_r).
- The middle bin's room-route residual is the small-room ill-conditioning of §3.2 (its rows are P1024
  and B1024), not the SACK cap.

## 2. The law

### 2.1 Sentence

*Under a pinned store every slot is a seq that is either on its round trip or a hole. A lost seq holds
its slot from emission until the sender learns that its repair arrived. The in-order frontier is the
oldest open hole, so the in-order delay is the expected maximum age over the open holes.*

### 2.2 Formula

```text
(A)  O − F  =  r_h·L̄  −  r_h·Ē_o  −  retx·E_r                                (Little, pinned store)
(B)  L_{x,j}  =  max(V, τ_x)  +  j·τ_r  +  E_r ,      λ_{x,0} = Λ_run,x·(1 − p_r) ,  λ_{x,j≥1} = r_h·h_x·(1 − p_r)·p_r^j
     L̄       =  Σ_x h_x·max(V, τ_x)  +  E_r  +  τ_r·p_r/(1 − p_r)
(C)  D  =  ∫₀^∞ [ 1 − exp( −Σ_{x,j} λ_{x,j}·(L_{x,j} − a)⁺ ) ] da
```

V is solved from (A) with L̄ from (B); L̄ is continuous and non-decreasing in V.

**Where the two terms come from.**
- (A) says F already counts one round trip for every datagram quinn sends. That includes each lost
  original (Ē_o) and each repair (E_r), though neither releases a slot at its echo. The hole's extra
  life beyond those round trips is what the room holds.
- (C) is the mean of the maximum age of independent Poisson classes with fixed lives.
- In the backlog regime (V ≥ τ_x on both legs), (A)–(C) reduce to:

```text
D  ≈  (O − F)/r_h  +  Ē_o  +  E_r  +  τ_r·g(λ₁τ_r)  −  1/Λ_run  +  (p_r/(1 − p_r))·(E_r − τ_r)
      g(u) = 1 − (1 − e^{−u})/u ,   λ₁ = r_h·p_r·(1 − p_r) ,   Λ_run = Σ_x Λ_run,x
```

- At V < τ_x (no backlog) the hole waits for ripeness instead.
- The room then has a floor of r_h·Σ_x h_x·(τ_x − E_x) = r_h·Ē_o/8, about 5–10 seqs at pools
  ≤ 640 (the `floor` column of `law.out` marks rows below it).

### 2.3 Provenance per symbol

| symbol | meaning | provenance |
|---|---|---|
| O | store outstanding | measured: `[DIAG] win=` numerator (retained − released, `mod.rs` 2307–2313) |
| F | round-trip occupancy Σ_x r_x·E_x | measured: quinn tx counters (`dgq_x tx`) × echo RTT, per tick, counted once (§1.2) |
| r_x, on_x | datagrams/s sent on leg x; repairs/s sent on leg x | measured (`dgq_x tx`, `fp/on` second field) |
| p_x | wire loss of leg x | measured (`[TRUTH]` lost / egress) |
| r_h, h_x | hole birth rate Σ_x (r_x − on_x)·p_x; share born on leg x | derived from the above |
| E_x | echo RTT of leg x (send queue + wire + report) | measured (`rtt=`, `estimator.rtt()`, `diag.rs:569`) |
| Ē_o | Σ_x h_x·E_x | derived |
| E_r, p_r | repair round trip Σ_y s_y·E_y and repair loss Σ_y s_y·p_y, s_y = on_y/Σ on | derived. That a repair rides the same queue as source datagrams is cited: `transport.send_symbols`, `sender_phases.rs:1060` |
| m | repairs per hole, retx/r_h | measured, 0.90–1.07 (1/(1 − p_r) = 1.04 in the model) |
| τ_x = 9/8·E_x | the original's ripeness | cited: `mp_time_threshold_split` (9/8 × max(Copa srtt, EWMA), `recovery_laws.rs:118`), applied in `serve_gaps` (`sender_phases.rs:912`). The fast (packet-threshold) channel fires 1–18 % of repairs (`mpr fast=`), so the time channel is the law |
| τ_r | retry spacing Σ_y s_y·max(E_max, 9/8·E_y) | cited: the per-seq cooldown is the pooled max echo (`retx_cooldown_us`, `pooled_recovery_srtt_us`), and the retx flight's threshold is 9/8 of its path's clock (`sender_phases.rs:878`, `:912`) |
| Λ_run,x | loss-run rate of leg x: originals × skb drops per datagram × q_x | measured (`[TRUTH] netem_dropped_skbs` / egress) × cited q_x (netem GE r per skb: 0.50 on c2, 0.40 on c3, `tools/l1/lib.sh scenario_params`). A bad period drops ≈ 1/q consecutive skbs of one leg, so its seqs are born and live together: one frontier event |
| V | visibility wait: emission until the hole is among the lowest G_h gaps | solved from (A), or from the fire age (§3) |
| G_h = 20 | `MAX_NACK_GAPS` | cited (`net/mod.rs:227`, ledger C02). It enters only through V (§2.5) |
| W_x | wire RTT of leg x | measured (`[DIAG]` per-leg wire RTT, `reread.py`) |
| FW, FQ | wire part Σ r_x·W_x; send-queue part F − FW | derived |
| B_x | quinn's send queue on leg x (`dgq_x` hand − tx) | measured |
| cwnd_x | quinn's congestion window on leg x, ÷ 1 200 | measured (`qcwnd`) |
| T = 0.15 | placement softmax temperature | cited (`place.rs:18` `PLACE_TEMPERATURE`) |
| E₀* | (W₁ − W₀)/(2T·ln(r₀/r₁)), the reduced share condition | derived from placement's costs (`store-coupling.md` §1.4, ε = r = 0); checked, not derived here |

**No fitted constant.** The only constants are the code's 9/8 and the harness's GE q.

### 2.4 Shape check (sentence against expression)

Scope: Bulk. Off Bulk, (A) holds only after the reader corrections of `auto-store-identity.md`,
and (B) fails on the stored Auto rows (§0, "Out of sample").

- **Units:** seqs ÷ seqs/s = s. Every additive term is a round trip or a clock.
- **Order in N:**
  - (A) and (C) are sums over legs: order 1.
  - At N = 1: h = s = 1, Ē_o = E_r = E, τ_r = 9/8·E, and no path-count branch exists.
  - (Repair avoidance of the original path is placement's ρ_fate price, not a branch here; at N = 1
    the repair rides the same leg.)
- **Monotone:** D is non-decreasing in the room (V rises with it, L with V, (C) with L), in every
  E_x and in p_r.
- **Slope:** ∂D/∂room → 1/r_h at large V. **κ ≡ 1 on r_h, by construction.**
- **Limits:**
  - Room → 0: D → the frontier floor, max-age over lives τ_x + E_r (+ j·τ_r).
  - p_r → 0: the retry classes vanish.
  - Λ_run → ∞: D → L.
- **No δ, ρ or hint input, and no threshold branch.** max(V, τ_x) is a continuous clamp. Its bind
  fraction is the share of PLAT rows with V < τ_x, per leg (the `floor` column only counts rows
  where (A) has no solution):
  - **Room route:** 0 on every arm with room/r_h > 0.3 s. At small pools it binds on leg 1 on
    0.25–1.00 of rows (P80 0.50, P112 0.25, P160 1.00, P256 0.25, L640 0.50, L1024 and P1024 0.17),
    and on leg 0 on ≤ 0.33.
  - **Fire route:** binds on leg 1 on **1.00** of rows at P80–P384 and L640, 0.83 at L1024; on leg 0
    on at most 0.33 (L2048); 0 on every other arm.
  - So at the store law's landing the clamp binds: holes there wait for ripeness (9/8·E), not for
    visibility, and D is set by the round trips alone. That is where the room route mis-places V
    (§3.2).

### 2.5 The repair loop's constants: where each one enters

| constant | value | enters | bind gauge on these rows |
|---|---|---|---|
| `MAX_NACK_GAPS` (G_h) | 20 | V only: holes beyond the lowest 20 gaps wait | not logged on the VM (no `[FSEAM]`). Lever B (G_h = 64) arms keep room ≈ 0 at every pool (21–46 seqs), and the same additive term fits them (§3), so G_h moves V, not A |
| report tick `GAP_ACK_MIN_INTERVAL` | 2 ms | the report half of E_r, at ≤ 2.7 ms | gap reports 357–473/s (`mpr rep=`), every one data-driven (`[FCAUSE] gap_data` 0.9997) |
| hole refresh `HOLE_NACK_REFRESH` | 2·SRTT, 25–100 ms | nothing while reports are data-driven | `gap_refresh` 0 of 14 311 fires |
| `MAX_SACK_RANGES` | 64 | nothing in A (§1.4) | 1.00 at rooms > 900; 0.47–0.56 at P/B1024; ≤ 0.03 at ≤ 640 |
| repairs per report (`MAX_NACK_REPAIRS_PER_NACK` × mult) | 10 × | nothing: fired per report 0.68–0.97 (mean) | far from the cap |
| store pin | | the identity (A) needs O; read directly | 0.65–0.85 of PLAT ticks |

So the **additive term is the repair loop's clocks (E, 9/8, the cooldown), not its counts**. The
counts (G_h, the SACK cap) decide whether holes queue (V > 0). That is the P_h condition of
`store-law.md` §3.4.

### 2.6 F(C): the composition, and why main's send-queue part falls with the pool

Per arm on PLAT (`law.out`, F composition):

| arm | F | r₀W₀ / quinn cwnd₀ | r₁W₁ / quinn cwnd₁ | FQ₀ / B₀ | E₀ | E₀* | E₀*/E₀ |
|---|---|---|---|---|---|---|---|
| P1024 | 1 905 | 0.95 | 0.31 | 1.01 | 0.157 | 0.138 | 0.89 |
| P1536 | 2 122 | 0.95 | 0.28 | 1.01 | 0.174 | 0.181 | 1.05 |
| P2048 | 2 439 | 0.95 | 0.29 | 1.00 | 0.205 | 0.206 | 0.99 |
| B1024 | 1 846 | 0.91 | 0.28 | 1.03 | 0.152 | 0.144 | 0.91 |
| L1024 | 2 003 | 0.96 | 0.29 | 1.00 | 0.163 | 0.153 | 0.91 |
| B2048 / B69 / Z69 | 2 373–2 397 | 0.95–0.96 | 0.28–0.33 | 1.00 | 0.201–0.205 | 0.205–0.216 | 1.03–1.05 |
| L2048 | 4 043 | 0.96 | 0.29 | 0.99 | 0.356 | 0.338 | 0.96 |
| RP1024 | 1 562 | 0.93 | 0.93 | 1.01 | 0.116 | 0.127 | 1.11 |
| RP1536 | 1 604 | 0.93 | 0.93 | 1.01 | 0.118 | 0.131 | 1.10 |
| RP2048 | 1 591 | 0.94 | 0.94 | 1.00 | 0.116 | 0.130 | 1.13 |

E₀* = (W₁ − W₀) / (2T·ln(r₀/r₁)), T = 0.15: placement's share condition in its reduced form
(`store-coupling.md` §1.4, ε = r = 0; `place.rs:18` `PLACE_TEMPERATURE`).

```text
F  =  r₀·W₀ + r₁·W₁ + r₀·(E₀ − W₀) + r₁·(E₁ − W₁)
   =  cwnd₀  +  r₁·W₁  +  r₀·( (W₁ − W₀)/(2T·ln(r₀/r₁)) − W₀ )  +  B₁
```

Each part, with its provenance:
- **r₀·W₀ = the fast leg's window, on both controllers.** quinn's leg-0 cwnd (quinn BBR on main,
  bbr_rs on RP) bounds the fast leg's wire in-flight at 0.93–0.96. Measured.
- **The send-queue part is quinn's fast-leg queue.** FQ₀ = r₀·(E₀ − W₀) closes against B₀ = `dgq₀`
  hand − tx within 3 % at pool ≥ 1 024 (Little; 1 % except B1024). Measured.
- **E₀ is placement's.** The softmax prices the legs' wire RTTs over the fast leg's loop, so the fast
  leg's loop settles where the share condition holds: E₀* / E₀ = 0.89–1.13 at pool ≥ 1 024 on both
  controllers. Cited law (`place_costs`); its reduced form is checked here, not derived.
- **The slow leg's wire part is where the controllers differ.**
  - **bbr_rs:** r₁·W₁ is at its cwnd (0.93–0.94). Every wire part is window-bound, so W₀, W₁ and
    hence E₀ are the controller's: F_RP = 1 562–1 604, flat over C = 2 048–4 096, and the store's
    surplus goes entirely to the room.
  - **quinn BBR (main):** r₁·W₁ sits at 0.28–0.33 of quinn's cwnd. quinn's leg-1 window does not
    bound it (its max_bw over-reads, `store-holding-time.md` §2.1). The slow leg's netem queue is
    therefore set by what the pinned store admits: W₁ = 0.170 / 0.189 / 0.208 s at pools 1 024 /
    1 536 / 2 048.
- **So main's send-queue part falls with the pool through placement.**
  - W₁ falls, so W₁ − W₀ falls (0.066 → 0.080 → 0.096 s, the reverse order), so E₀* falls, so
    FQ₀ = B₀ falls (494 → 681 → 855).
  - Main's wire part on leg 0 stays at its window (1 315–1 475); its leg-1 wire part falls a little
    (295 → 362).
  - Lever B shows the same mechanism with holes cleared. At L2048 the room is 46, F ≈ C, W₁ rises to
    0.277 s, E₀ to 0.356 s (E₀* 0.338) and B₀ to 2 416: the store's surplus goes to main's slow-leg
    queue and, through placement, to the fast leg's quinn queue.
- **On main the split is not even fixed at a given C.** B1024 (54b, the earlier main) and P1024
  (70a) have the same C and nearly the same F (1 846 against 1 905), but B₀ is 169 against 494 and
  the room 198 against 131.
- **Not derived: what splits main's surplus between W₁ and the room.** Under the 20-gap horizon,
  70a's main arms put 26 % of ΔC into F and 74 % into the room (C 2 048 → 4 096: ΔF +534, Δroom
  +1 514). Under lever B everything goes to F.
  - A closing equation would be the hole service capacity against the run rate, i.e.
    `store-law.md` §3.4's P_h(G_h) as an equality.
  - Its inputs (gaps per report against 20, the gap visit order) are not logged on the VM.
  - **F_main is carried as a measured input.**

## 3. Test on every stored arm

### 3.1 Residuals (PLAT, arm medians of per-row values; residual = measured − law, s)

Routes:
- **room:** (A)–(C) with V from the room;
- **fire:** (B)–(C) with V solved from the measured fire age;
- **fire, j = 0:** the fire route with no retry classes.

The reference forms are as they were stated, on the scorer's biased `room_rt`, `F_rt` and r·p:
- **reg** (plan 70's registration): 1.175·room/(r·p);
- **fit** (§12.2 of `reg-c8-store-place.md`): 1.05·room/(r·p) + 0.53;
- **rev** (the reviewer's form): room/(r·p) + 3F/r.

| arm | n | D | room law | **res room** | res/D | fire law | **res fire** | res fire j=0 | res reg | res fit | res rev |
|---|---|---|---|---|---|---|---|---|---|---|---|
| P80 | 4 | 0.031 | 0.075 | −0.043 | −143 % | 0.048 | −0.017 | +0.008 | −0.010 | −0.536 | −0.059 |
| P112 | 4 | 0.038 | 0.094 | −0.057 | −151 % | 0.064 | −0.027 | +0.005 | +0.002 | −0.524 | −0.058 |
| P160 | 4 | 0.053 | 0.095 | −0.042 | −79 % | 0.087 | −0.033 | +0.003 | +0.055 | −0.475 | −0.035 |
| P256 | 4 | 0.089 | 0.155 | −0.064 | −70 % | 0.139 | −0.051 | +0.000 | +0.091 | −0.439 | −0.046 |
| P384 | 4 | 0.166 | 0.264 | −0.099 | −60 % | 0.233 | −0.065 | +0.017 | +0.168 | −0.362 | −0.036 |
| P640 | 4 | 0.359 | 0.515 | **−0.148** | −40 % | 0.439 | −0.085 | +0.058 | +0.331 | −0.197 | −0.002 |
| P640D | 1 | 0.333 | 0.450 | **−0.118** | −35 % | 0.427 | −0.094 | +0.043 | +0.353 | −0.179 | +0.013 |
| B640 | 6 | 0.357 | 0.509 | **−0.141** | −38 % | 0.451 | −0.100 | +0.051 | +0.340 | −0.189 | +0.005 |
| L640 | 6 | 0.286 | 0.409 | **−0.124** | −44 % | 0.385 | −0.097 | +0.039 | +0.375 | −0.165 | +0.017 |
| P1024 | 6 | 0.766 | 0.932 | **−0.132** | −17 % | 0.887 | **−0.113** | +0.087 | +0.546 | +0.033 | +0.047 |
| B1024 | 6 | 0.880 | 1.133 | **−0.298** | −34 % | 1.001 | **−0.113** | +0.090 | +0.408 | −0.072 | −0.025 |
| L1024 | 6 | 0.473 | 0.662 | **−0.201** | −45 % | 0.612 | **−0.138** | +0.068 | +0.558 | +0.016 | −0.003 |
| RP1024 | 6 | 1.845 | 1.996 | −0.121 | −7 % | 1.969 | −0.143 | +0.094 | +0.390 | +0.009 | +0.164 |
| P1536 | 6 | 3.310 | 3.427 | −0.183 | −5 % | 3.511 | −0.195 | +0.046 | +0.172 | −0.016 | +0.078 |
| RP1536 | 6 | 4.963 | 4.997 | +0.083 | +2 % | 5.034 | −0.103 | +0.143 | +0.128 | +0.110 | +0.416 |
| P2048 | 6 | 5.416 | 5.638 | −0.174 | −3 % | 5.609 | −0.159 | +0.120 | +0.015 | +0.065 | +0.146 |
| B2048 | 6 | 5.806 | 5.797 | −0.187 | −4 % | 5.882 | −0.076 | +0.183 | −0.001 | +0.035 | +0.101 |
| B69 | 12 | 5.708 | 5.794 | −0.306 | −5 % | 5.797 | −0.129 | +0.137 | −0.143 | −0.081 | +0.064 |
| Z69 | 12 | 5.634 | 5.772 | −0.216 | −4 % | 5.829 | −0.143 | +0.112 | −0.117 | −0.045 | +0.074 |
| L2048 | 6 | 0.867 | 1.133 | **−0.284** | −34 % | 1.059 | **−0.209** | +0.196 | +1.228 | +0.662 | +0.082 |
| RP2048 | 6 | 8.285 | 8.213 | +0.181 | +2 % | 8.444 | −0.163 | +0.112 | −0.308 | +0.087 | **+0.556** |
| R69 | 12 | 8.045 | 8.013 | +0.100 | +1 % | 8.164 | −0.143 | +0.103 | −0.373 | +0.001 | **+0.455** |

**Correction to the room-route column (`auto-store-identity.md` §6,
`auto-store-identity/review/v2.out`).**
- F and r_h above count the coded datagrams Bulk also sends: 29–82/s, F_c = 1–18 seqs. These hold
  no store slot.
- With them out, every room-route residual moves further negative. The fire route and the j = 0
  bracket move by ≤ 0.002 s.

| arm | res room, as read | res room, coded out | shift |
|---|---|---|---|
| P1024 | −0.132 | −0.174 | −0.040 |
| B1024 | −0.298 | −0.340 | −0.042 |
| RP1024 | −0.121 | −0.193 | −0.070 |
| P1536 | −0.183 | −0.263 | −0.076 |
| RP1536 | +0.083 | −0.026 | −0.111 |
| P2048 | −0.174 | −0.274 | −0.093 |
| B2048 | −0.187 | −0.289 | −0.111 |
| B69 | −0.306 | −0.406 | −0.101 |
| Z69 | −0.216 | −0.320 | −0.103 |
| RP2048 | +0.181 | +0.027 | −0.146 |
| R69 | +0.100 | −0.038 | −0.139 |
| L2048 | −0.284 | −0.324 | −0.044 |

Pools ≤ 640 move by −0.005 … −0.024 s.
- 54b L2048 is the one Bulk arm with quinn send-buffer drops: 7–21.5/s on 3 of 6 rows.
- The other Bulk arms read 0.

**Bold** marks a residual over both 0.1 s and 10 % of D (for the reference forms, only where it
matters to the comparison).

**On-plateau rows only** (`res_on_plat` in `law.out`): the room-route residual moves by at most
0.11 s.
- P2048 −0.29 (3 rows), B69 −0.33 (7), RP1536 −0.03 (5).
- No arm changes class.

**SRC window** (the scorer's): the same pattern.
- Room route: −0.43 … −0.05 s; within −9 % … −1 % at room/r_h > 1 s; failing the same small-room
  arms.
- Fire route: −0.02 … −0.79 s. The large values are R69 −0.67 and RP2048 −0.79, where SRC's
  pre-latch ramp breaks the steady state that (C) assumes.

### 3.2 Which arms fail, and where

- **The room route fails every main and lever-B arm with room/r_h < 1 s** (pools 640–1 024 and L2048;
  over by 0.12–0.30 s, 17–45 %). In relative terms it also fails the pools 80–384 (over by
  0.04–0.10 s, 60–151 %).
  - The failure sits in the accounting's V, not in the frontier. At small rooms V = room/r_h is a
    difference of two numbers of size F: the fire-route V is smaller by r_h·ΔV = 0.3–4 % of F
    (`dF/F` in `law.out`).
  - That is inside F's resolution: E is printed in whole ms, and 1 ms is 2.5 % of E₀ at P256; E is
    also an EWMA, not a sojourn mean.
  - **The room route is usable only where the room dominates.**
- **RP1024 passes the room route** (−0.12 s, −7 %). Our BBR's room there is 477, against main's 131.
- **The fire route fails nothing by more than 0.21 s.** Its residual is −0.7·E_r on every arm. On
  4 arms it exceeds both 0.1 s and 10 %: P1024, B1024, L1024, L2048 (−0.11 … −0.21 s, 13–29 %).
- **The reviewer's form, room/(r·p) + 3F/r**, fits main within −0.06 … +0.15 s, small pools
  included. It misses our BBR's big-room arms by +0.42 … +0.56 s (RP1536, RP2048, R69) and RP1024 by
  +0.16 s.
  - The law of §2 has 3F/r's size on main for a reason: its additive term is ≈ Ē_o + E_r + 0.6·τ_r
    ≈ 2.6·Ē, and on main Ē ≈ F/r because E₀ ≈ E₁.
  - On our BBR E₀ ≠ E₁ (0.116 against 0.236), so F/r (rate-weighted, dominated by E₀) under-reads the
    repair round trip, which rides leg 1 (72–75 % of repairs, avoiding the original's leg).
- **The registered κ·room** (κ 1.175) misses every small room by +0.1 … +1.2 s. That is
  `reg-c8-store-place.md` §12's ROOM-REFUTED, re-read: the misses are its κ absorbing the F bias
  (+4 %), r·p against r_h (+1–3 %) and the additive term.

### 3.3 The open part: the retry term

- With the retry classes (j ≥ 1) at their model rates, the fire route is −0.02 … −0.21 s. Without
  them it is +0.00 … +0.20 s. **The truth is bracketed on every arm.** The realised share of the modelled
  retry term rises with the pool: 0.01–0.32 at pools ≤ 384 and 0.18–0.71 above.
- Against A itself, the residuals are −26 … −45 % on main's big rooms and +15 … +32 % on ours. The
  fitted 1.05·x + 0.53 fits as well. The contested term is E_r.
- The candidates, none tested here:
  - **The repairs' loss p_r is lower than the leg loss used.** A repair is a one-datagram send; its
    skb's loss is the per-skb rate, but its correlation with the source's GE bad periods is not
    measured.
  - **E_r over-reads the repair's trip.** E is the EWMA of every echo on the leg; a repair at the
    frontier is reported at once.
  - The frontier holds a lost-repair hole for less than τ_r.
- No VM gauge splits these. The repair's own round trip, the repair-loss count and the frontier's
  holder class would each need a gauge.
- The tail sweep is not the explanation:
  - it re-presents only the cumulative blocker after 2·SRTT clamped to 25–100 ms (`tail_sweep_timeout_us`,
    `TAIL_SWEEP_MIN_US`/`MAX_US`, `mod.rs:252`), and the cooldown and threshold still gate the fire (`mod.rs` 2800–2826, 3055);
  - sweeps are ~9/s at big pools and 0–17 per row at pools ≤ 256.

## 4. What this means

### 4.1 For the store law's sizing (`store-law-derivation`, `store-fix-holding-time`)

Scope: Bulk. Nothing here carries to Auto or Realtime: the Auto failure sits in the hole-life
model (B) (§0, `auto-store-identity.md`).

1. **A seq of store above the round-trip occupancy is 1/r_h of in-order delay, one for one.**
   - That is 3.0 ms at c8 (r_h ≈ 325–331/s). No κ.
   - The same seq spent as queue costs ≈ (2.1 … 2.7)/r ≈ 0.2 ms: through E, it lengthens the additive
     term. That is about 14 × less.
   - So at c8 the store's surplus is cheap as queue and dear as holes. What decides which one it
     becomes is G_h's P_h condition (`store-law.md` §3.4) and the controller (§2.6).
2. **The cost is a slope, not a threshold.** `store-law.md` §3.4 states the coupling as
   transit* < P_h(G_h): above P_h old holes accumulate.
   - The delay law adds the price: every seq of room is 3 ms.
   - The pool-1 024 rows have rooms of 131–198, i.e. 0.4–0.6 s of delay with no goodput in return
     (source-phase goodput is 108 Mbit/s on every 70a arm, `reg-c8-store-place.md` §12).
3. **At the store law's c8 landing there is no room, and D is the frontier floor.**
   - The landing is C ≈ 273 (`store-holding-time.md` §0, F1 fed the oracle top), 340 (W₉₅) or ≈ 553
     (`store-law.md` §4.4).
   - Those are totals (`store-holding-time.md` §0: "273 total"). The stored rows nearest them are
     P112, P160 and P256 (C 224, 320, 512): room 5–11 and **measured** D 0.038 / 0.053 / 0.089 s.
   - The law's value is the frontier floor (Ē_o + E_r + 9/8 ripeness, clamp binding on leg 1):
     0.064 / 0.087 / 0.139 s on the fire route. That over-reads by 55–150 %; only the j = 0 bracket
     fits (+0.00 … +0.01 s).
   - **The goodput price at the landing:** source rate −14 % at P112, −7 % at P160, −2.4 % at P256.
     `store-holding-time.md` §0 reads 0.91 of the knee at 273.
   - **Reconciled with `store-law.md` §4.4:** its ≈ 0.14 s is 3·T̄ at C 512–768. The measured rows
     there read 0.089 s (C 512) and 0.166 s (C 768), so the two agree over that range.
   - **No hole term is needed in the law's c8 sizing below P_h.** `store-law.md` §3.4's "H is
     implicit" stands.
   - The law's falsifiers should still carry the room gauge, O − F with F counted once (§1.2), and
     its bind fraction.
4. **The store law should read r_h and the unbiased F.**
   - Any κ carried from `waits.py`-era readouts includes a 4 % F bias.
   - Proposed for the law's gauges: F from counter deltas, and r_h from per-leg originals × per-leg
     loss.

### 4.2 For our BBR's c8 delay (`cc-defect-bbrrs-c8-delay`)

Post hoc throughout. 70a's ROOM-REFUTED stands.

1. **The excess decomposes into a room step; the step's F_RP is set by the controller.**
   - Under our BBR every wire part sits at its window, so F_RP ≈ 1 600 whatever the pool. Main's F
     grows with C, through its slow leg's store-set wire queue.
   - At the same pinned C, the step reads as (F_main − F_RP)/r_h: 1.04 / 1.57 / 2.61 s, against
     1.08 / 1.65 / 2.87 s measured (pools 1 024 / 1 536 / 2 048, PLAT). This is a decomposition from
     the same rows' F, not a prediction.
   - The step is steady only at pool 1 024. At 1 536 and 2 048, main's F falls through the plateau
     window and the RP − main gap shrinks: 3.10 → 1.88 s on 70a, 3.09 → 1.19 s on 69c1.
   - The additive terms differ by +0.05 / +0.28 / +0.27 s. The parts are medians over rows, so they
     do not add exactly (at 1 536: 1.57 + 0.28 = 1.85 against 1.65 measured); the room part carries
     the step at every pool.
2. **It closes only where our BBR has no room either: C ≤ F_RP ≈ 1 600, a pool ≤ 800.**
   - Plan 70's A4/A5 predicted the step closed at pool 1 024 on the assumption F_R4(C) = min(1 861,
     F_B(C)).
   - Our BBR's F does not follow main's down, so RP1024 kept a room of 477. That is the A4/A5 miss
     in one line.
3. **At the store law's landing (C ≈ 273–553 < F_RP), neither controller has room.**
   - Our BBR's c8 delay is then its frontier floor, ≈ Ē_o + E_r + the retry term.
   - Our BBR's E₀ is about half of main's at the same pool (0.116 against 0.157–0.205), so its floor
     is predicted not above main's. No stored RP row exists below pool 1 024, so this is untested.
4. **Routing waits on S5 (§5).** If the reading holds, our BBR's excess at c8 is the room the
   shipped pool leaves, larger because it holds less queue, and the fix is the store law (the owner's
   rulings of 14–20 Nov). That is not established on stored rows.

## 5. VM registration draft (not registered, not launched)

**Is a VM run needed to decide?**
- Yes, for the slope. Every stored c8 row has the same r_h (≈ 325–331/s), so "slope 1/r_h" and
  "κ/(r·p) with κ ≈ 1" cannot be told apart on them. The room term has only been read against the
  row's own occupancy.
- **The discriminating clause is S5.** It is the routing question of §4.2. S1 has low power (see
  below).
- And for the plateau: main's big-pool rows do not plateau at 600 MB (§1.1).
- Main's release binary has **no gap-horizon knob**: `RWM_TEST_NACK_GAPS` is test-seams only
  (`test_seams.rs:317`), and the L arms were a candidate seat. So the independent lever is r·p,
  through the harness's netem loss. That is an `l1` harness change, not an engine change.

**Simulator screen first** (Docker, `raptorpath/tests/sim_full_store.rs`, no VM):
- A static store (`RWM_STORE` = 2 800 and 1 400 through `FS_ENV`; the sim's dynamic law swings,
  `full-store-holes.md` §2) at two leg-0 losses through `FS_LEG0` (field 4: 0.0253 shipped, 0.0506),
  run 6.3. Seeds 101–106. Both knobs exist, so no harness change is needed. The sim runs the engine
  in-process, so its `[DIAG]` carries the same `mpr[...]` fields.
- Readouts: `reread.py`/`law.py` on the sim rows (they are in the VM layout).
- **Screen passes if** at C 2 800 the room-route slope ∂D/∂(room/r_h) across the two losses is
  0.9–1.1, and every arm's D lies within its fire-route bracket ± 0.05 s.
- **Does a screen failure count against the law or against the sim?** First the shipped-loss arm
  must reproduce the stored VM rows' residual pattern: room route within ± 0.1 s of the VM arm of
  the same room/r_h, and inside the bracket.
  - If it does, a failure on the doubled loss counts against the law, and no VM time is spent.
  - If it does not, the failure counts against the sim. The VM stage then runs only on the owner's
    decision.

**VM stage (draft).**
- **Seat:** main's release binary, env and harness only, Bulk.
- **Cells:**
  - c8-100, the shipped netem;
  - **c8L2**, c8 with the fast leg's GE p doubled (1.3 % → 2.6 %, q 50 %). That is one
    `scenario_params` token; r_h ≈ 1.7×, which `[TRUTH]` measures.
    - Its fast-leg loss is 4.94 %, just under `BULK_TAIL_BUDGET` = 0.05 (`raptorpath-math/src/lib.rs:123`).
      So the cell can cross into the coding law; the `cod=` witness below guards it.
- **Arms:** P2048 and RP2048 (rooms 1 600–2 500) in both cells. P1024 and RP1024 in c8-100 only.
  P640 and RP640 in c8-100 only: the step-closure test (S5), the first RP row below pool 1 024.
- **Off-Bulk stage (reported, decides nothing):** P2048 and RP2048 at hint Auto, c8-100, n = 6.
  - On the stored Auto rows, identity (A) as first read had no solution, and (B) fails after the
    reader corrections (§0, `auto-store-identity.md`). This stage records whether that holds on the
    candidate seat, with the same witnesses, and reads F and r_h with those corrections.
  - The law claims Bulk only, so no clause is scored on it. CLAUDE.md's "no Bulk-only guard" rule is
    for engine merges; this is a law test, but the stage keeps the scope visible.
- **Rows long enough to plateau at pool 2 048: not derivable from stored rows.** Main's 600 MB rows
  (P2048, B69; D in 5 s bins) still rise at t = 25–42 s, by ≈ 0.08 s/s (≈ 5.0 → 6.2 s), with no
  visible asymptote. Our BBR's flatten by t ≈ 25 s. So a first stage sets the row length:
  - **Stage 0 (length probe):** 2 P2048 rows at 3 GB (≈ 220 s source phase). The row length is the
    first t at which a 30 s window passes dfrac ≤ 0.15 on both rows, plus 30 s of PLAT.
  - If neither row plateaus by 200 s, the session stops. That D under main's store does not plateau
    at pool 2 048 is a finding in itself.
    - Pool 1 536 is no fallback: it drifts worst (2/6 on plateau, §1.1).
    - The S-clauses are then re-registered on our BBR's arms, which plateau, and main's drift is
      reported.
  - **If stage 0 asks for 3 GB rows**, the cut is the c8-100 P/RP1024 arms. The 2048 arms in both
    cells and the 640 arms stay.
  - PLAT is as here, its start moved to the probe's plateau time; the on-plateau share is reported
    per arm.
- **Static-store witness (VOID):**
  - `win=…/C` reads C = 2·pool on ≥ 95 % of PLAT ticks (no store-halving, the lost-path class of
    `sim-c8-honest-inputs.md` §6.6);
  - `np_act` = 2 on every PLAT tick;
  - the pool and CC echoes as plan 70's W-POOL / W-CC / W-FWD;
  - `[TRUTH]` per leg present, with the realised r_h and per-leg loss within ± 15 % of the cell's
    design value (c8L2 r_h at 1.5–1.9 × c8-100's);
  - `cod=` in c8L2 within c8-100's range on the same arm. A rise means the cell crossed
    `BULK_TAIL_BUDGET`, and the coding law moved D, not the store: VOID.
- **Order:** a Williams square per cell (plan 70 §0.2). n = 6 per arm (seeds 42 and 7 × 3 reps).
- **Budget** (at a 1.5 GB row, ≈ 110 s source phase; scales with stage 0's answer):
  - stage 0 ≈ 0.15 h; 8 arms × 6 × ≈ 130 s ≈ 1.75 h, plus 2 arms × 6 × ≈ 60 s ≈ 0.2 h;
  - the off-Bulk stage ≈ 0.45 h;
  - registered worst case at the 300 s timeout ≈ 4.5 h. To cut, drop arms; do not split cells,
    since S1 needs both cells in one session.
- **Clauses (prediction = the §2 law on each row's own in-session inputs; nothing fitted):**
  - S1 (slope): across the two cells at pool 2 048, per controller, the arm-median
    (D − A_law) / (room/r_h) is in 0.90–1.10.
    - Its power is low. On the room axis it is close to an identity, so it can fail only if r_h's
      1.7 × changes the spread of hole lives, or if the room tracks r·p and not r_h.
    - It does not test whether room/r_h is the cause of D.
  - S2 (bracket): every arm's median D lies within [fire-route D, fire-route j = 0 D] ± 0.05 s.
  - S3 (room route at big rooms): |residual| ≤ max(0.3 s, 6 % of D) on every arm with
    room/r_h > 1 s.
    - **As written, S3 fails on stored rows.** With F and r_h read correctly (coded datagrams out,
      `auto-store-identity.md` §6), stored B69 reads −0.406 s against a band of 0.34 s. The
      corrected big-room residuals span −0.41 … +0.03 s (−10.8 % … +0.3 %).
    - Before registration, S3 must be computed on the corrected inputs and its band re-set from
      those numbers, not from the first read. That is an owner choice and is not made here.
  - (S4 dropped. "F scaled by the cell's measured E and r" is F's own definition, an identity. F is
    reported on both controllers.)
  - **S5 (step closure, the discriminating clause):** RP640 / P640 median D in 0.8–1.25.
- **Falsifiers:**
  - S1 outside 0.8–1.2 (the room is not 1/r_h per seq);
  - S2 missed by more than 0.15 s on two or more arms (the additive term is not the repair loop's
    clocks);
  - S5 above 1.5 (our BBR's excess is not the room).
- **Reported, decide nothing:** sack_atcap, pin, fire age, B₀, quinn cwnd shares, goodput and the
  drain split, CPU.
- **Before registering:** this draft needs a review, the scorer as a function of `law.py`, the
  harness token and its witness tests, and a rehearsal.

## 6. Proposed roadmap text (not applied; for the coordinator)

- **`rec-defect-full-store-holes`**, append to notes: "2026-12-03 c8-delay-law (branch
  `store-delay`, host only, post hoc on 54b/56/69c1/70a Bulk rows): D = (O − F)/r_h + A at slope 1
  (κ ≡ 1 on the hole birth rate) on every big-room arm, both controllers, within −7 … +2 %. That
  slope is near an identity on the room axis and untested on r_h. Bulk out-of-sample rows replicate;
  69b stage a's pinned Auto rows (arms B and Z) fail: as first read, identity (A) had no
  solution; the cause is the reader (auto-store-identity.md), and (B) still fails. A is the
  repair loop's clocks (the lost original's and the repair's round trips, the retry spacing), not
  G_h, the SACK cap or the report tick; it is bracketed, not closed (retry term realised at 0.01–0.71 of
  model, rising with the pool). Found: waits.py F_rt reads +4 % (0.1 s tick stamps); r·p over-reads holes 1–3 %. The room
  route fails small rooms (ill-conditioned); the fire-age route holds there within 0.21 s. A VM draft
  (vary r·p by netem, row length from a 3 GB probe stage) is in §5; not registered."
- **`cc-defect-bbrrs-c8-delay`**, append: "2026-12-03 c8-delay-law §4.2 (post hoc; 70a's
  ROOM-REFUTED stands): our BBR's c8 excess at a pinned C decomposes as (F_main − F_RP)/r_h
  (1.04/1.57/2.61 s from the same rows' F, against 1.08/1.65/2.87 measured at pools 1024/1536/2048).
  The step is steady only at pool 1024; at 1536/2048 the gap shrinks through the plateau window
  (3.10 → 1.88 s on 70a, 3.09 → 1.19 on 69c1). F_RP is controller-set (every wire part at bbr_rs's
  cwnd); F_main is store-set through its slow leg's unbounded wire queue. The reading says the step
  closes at C ≤ F_RP ≈ 1 600 (pool ≤ 800). Routing to store-law-derivation waits on the draft's S5."
- **`store-law-derivation`** and **`store-fix-holding-time`**, append: "c8-delay-law §4.1: each store
  seq above F costs 3 ms of in-order delay at c8 (1/r_h), on Bulk. At the law's c8 landing (C < F)
  there is no room: stored rows P112–P256 (C 224–512) measure D 0.04–0.09 s (the law over-reads them
  55–150 %), at a source-rate price of −14 / −7 / −2.4 %. Gauges should read F from counter deltas
  and r_h per leg."
- **Possible new node** (owner to place): `meas-defect-waits-f-bias`, "waits.py's per-tick F reads
  +4 % (0.1 s `t=` stamps on 250 ms ticks); scored κ and room_rt carry it. Fix in a new reader, not
  in waits.py."

## 7. Files and reproduction

| file | what |
|---|---|
| `c8-delay-law/reread.py` | the host re-read: PLAT and SRC windows, F counted once and split into wire and send-queue parts, the repair counters, fire age, sack_atcap, quinn cwnd |
| `c8-delay-law/reread.out` | its arm tables and every row (`--rows`) |
| `c8-delay-law/law.py` | the law of §2 (room and fire routes, the j = 0 bracket, the reference forms), the F composition and the sack split |
| `c8-delay-law/law.out` | its output (`--rows --extra`) |

Run from the repo root: `python3 -I docs/derivations/c8-delay-law/reread.py --rows` and
`python3 -I docs/derivations/c8-delay-law/law.py --rows --extra`. Both read the committed archives
and import `bbrrs-c8-delay/waits.py` (unchanged).

**The review's scripts** (`c8-delay-law/review/`, committed after the merge): `an1.py`–`an5b.py` and
their outputs `an*.out`. They reproduce the numbers this document quotes from the review, which
`reread.py` and `law.py` do not print:
- `an1`: the slope fits on room/r_h, κ_eff and A per arm, and 70a's A6 with F counted once;
- `an2`: the 69c1 G3 and 70a scored readouts with F counted once (the 23/24 witness lines);
- `an3`: the out-of-sample arm table, including the Auto failure (69b stage a);
- `an4`: the 12 Auto rows one by one;
- `an5`, `an5b`: F, O and the room in 5 s bins (70a and 69c1 G3).

Run from the repo root: `python3 -I docs/derivations/c8-delay-law/review/anN.py`. Each reads the
committed archives through `reread.py`, `law.py` and `waits.py`. The cause of the Auto failure is in
`auto-store-identity.md`.

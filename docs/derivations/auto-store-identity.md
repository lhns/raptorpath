# auto-store-identity: why F > O on the pinned Auto rows (2026-12-03)

Node: `meas-defect-auto-store-identity`. Host only: stored rows and engine source, no engine change, no VM.
Post hoc on rows that are already scored. Nothing is registered.

Base: github/main `24efbd9e`. Script and output: `auto-store-identity/autoid.py`, `autoid.out` (§6).
Engine citations are at `3906ac6f`, the commit that built BASE `dd0655d1` (`reg-handoff-gate.md`). Line
numbers on main differ.

## 0. Result

**Cause: (a), the reader.** On Auto, F counts the proactive coded (FEC) datagrams, and those hold no
store slot.
- `reread.py` builds F from quinn's per-leg datagram counter (`dgq_x tx`), which counts every kind of
  datagram.
- On the 12 Auto rows, 2 690–3 210 of the ≈ 12 000 datagrams/s are coded repair (Bulk: 46–80/s).
  49–64 % of them go to the slow leg 1, where the echo RTT is E₁ = 0.84–1.63 s.
- Their round-trip occupancy is F_c = 1 730–3 180 seqs. That is the whole of F − O (1 240–3 230).
- The same input makes `law.py` over-read the hole birth rate r_h by 40–50 %: it counts lost coded
  datagrams as lost originals.

**(b) and (c) are ruled out** by witnesses that hold on every tick of all 48 rows (§2):
- (b): O, the `win=` numerator, is source seqs only. Coded symbols never enter `sent_store`. Every
  account of the store closes against the gate.
- (c): one datagram carries one symbol. The handoff count closes against src + cod + retx to within
  5/s out of ≈ 12 000/s.

**Absolute check (PLAT window, every Auto row):**

| F counts | F ≤ O on | min O − F |
|---|---|---|
| every datagram (`reread.py` as is) | **0/12** | −3 230 |
| every datagram except coded (F_s) | 11/12 | −55 (B s42 r1) |
| first source placements only (F_src) | **12/12** | +201 (Z s42 r3), with either weighting |

F_src ≤ O is the bound that must hold: a seq placed on leg x keeps its slot for at least its own echo
round trip. F_s may exceed O, because it still counts retransmit copies, and those hold no slot either;
identity (A) subtracts them again as retx·E_r. The Bulk controls give 36/36 on all three lines.

**The delay law does not hold on Auto after the correction.** It gets worse, not better:
- On the room route, the arm medians over-predict by 2.6–2.7 s (−220 … −230 % of D; D = 1.15–1.23 s).
- On the fire route they over-predict by 1.4–1.5 s. The j = 0 bracket is still 0.32 s high.
- The cause is no longer the accounting. The law's hole model (B)–(C) has the wrong mechanism on Auto:
  - Coded symbols fill 35–46 % of fills.
  - Half the detected holes are reorder, not loss (`orig_frac` 0.47–0.59, against 0.99 on Bulk).
  - The frontier sits at the slow leg's own loop: D − E₁ = −0.19 … +0.35 s on every Auto row, where Bulk
    has D − E ≈ 3–8 s.
- §5 says what an Auto law would need.

**Verdict.** The F > O defect is a reader defect, found and corrected. The c8 delay law stays a Bulk
law. Its off-Bulk failure now has a measured mechanism. It is no longer an "identity with no
solution".

## 1. What each field counts (engine source at `3906ac6f`)

| field | source | counts |
|---|---|---|
| `win=` numerator (O) | `net/mod.rs:2302–2308`, printed at `net/diag.rs:922` | `sent_store.len()` − `store_gate_released` (`net/sack.rs:397`) |
| what enters `sent_store` | `net/emit_source.rs:354` | only the source symbol, `wire_sym`, at its first emission. Coded repair is built at `:760–790` and sent at `:807`, with no insert |
| `cum=src/cod/ack` | `net/diag.rs:471–472` | `total_source_symbols` (`emit_source.rs:474`), `total_repair_symbols` (coded only: `monitor/stats.rs` `record_correction`, `emit_source.rs:831`, `sender_phases.rs:1161`) |
| `dgq_x[hand= tx=]` | `net/diag.rs:782`, `transport/quic.rs:568–580` | hand = datagrams handed to quinn on leg x, of every kind; tx = DATAGRAM frames quinn sent (`io_owner.rs:365`) |
| `[C8CONV-S] p_x:sp=` | `net/diag.rs:995–1003`, `emit_source.rs:487` | cumulative first source placements on leg x. Printed right after each `[DIAG]` tick |
| `fp/on p_x:../on` | `sender_phases.rs:1048` | targeted retransmits sent on leg x |
| `p_x: sout=` | `emit_source.rs:496`, `mod.rs:2273`, `sender_phases.rs:1430` | store seqs charged to placement leg x, released by SACK marks or the cumulative frontier only |
| `p_x: rtt=` (E_x) | `net/diag.rs:548` | `estimator.rtt()`, the per-leg app echo |

**Where coded datagrams go.** The proactive slot (`emit_source.rs:750–831`) places each coded symbol
with `place_symbol(true, covered)`, where covered = the window's source paths (`:796–801`).
- The ρ_fate term pushes a coded symbol away from the legs that carry the sources it covers.
- On Auto about 98 % of sources go to leg 0 (s₁ = 51–188/s of ≈ 8 900/s), so 49–64 % of coded
  symbols land on leg 1.
- Leg 1 carries ≈ 1 950 datagrams/s, of which ≈ 1 650 are coded.
- So F₁ = r₁·E₁ is mostly coded occupancy: F_c,1 = 1 190–2 760 seqs.

## 2. Witnesses: proving the fields mean what §1 says (`autoid.py`, every tick of all 48 rows)

| witness | holds on |
|---|---|
| Σ_x sp_x = `cum` src | 48/48 rows, every tick |
| Σ_x on_x = `retx=` | 48/48, every tick |
| Σ_x sout_x = win + gate − srel (sout releases on SACK marks only; win releases on the gate, gate ≥ srel) | 48/48, every tick |
| Σ_x Δhand_x − Δsrc − Δcod − Δretx, per s over PLAT | −3.1 … +2.3 /s (Auto), −2.3 … +4.7 /s (Bulk), against ≈ 12 000/s |

- The last row closes the datagram split. The coded count per leg is inferred as
  c_x = Δhand_x − Δsp_x − Δon_x. Its sum equals the engine's own coded counter `cod`, which is metered
  at a different site. So c_x is the coded traffic, and one handoff is one symbol.
- First reading of the sout witness: Σ sout = win failed on every row. On Bulk, Σ sout ≈ 27–84 k
  against win ≈ 4 085.
  - The reason is in the code, not a leak: sout is not released by the v9 gate's received-above count,
    while win is.
  - With the gate term the witness is exact. It also shows that on Bulk the store keeps ≈ 23–80 k
    payloads that the gate has released (Σ sout − win). O is the gate-counted outstanding, which is the count that
    pins (`tx_paused`, `mod.rs:2472`).

## 3. The datagram split and the identity per row (PLAT, `autoid.out`)

Auto rows (69b stage a, hint = auto): arm B = BASE `dd0655d1`, arm Z = CAND `cae42aff`, no arm env.

| row | D | O | src/s | cod/s | c₁/s | E₁ | F | F_c | F_s | F_src | O − F | O − F_src |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B 42 1 | 1.445 | 4 087 | 8 930 | 2 694 | 1 699 | 1.632 | 7 316 | 3 174 | 4 142 | 3 866 | −3 230 | 220 |
| B 42 2 | 1.019 | 4 086 | 9 026 | 2 705 | 1 725 | 1.021 | 6 160 | 2 129 | 4 031 | 3 837 | −2 074 | 249 |
| B 42 3 | 1.323 | 4 082 | 8 930 | 3 037 | 1 610 | 1.143 | 6 102 | 2 278 | 3 824 | 3 629 | −2 020 | 453 |
| B 7 1 | 1.246 | 4 080 | 9 009 | 3 028 | 1 502 | 0.899 | 5 366 | 1 764 | 3 601 | 3 478 | −1 285 | 602 |
| B 7 2 | 0.909 | 4 083 | 8 945 | 2 889 | 1 762 | 0.915 | 5 984 | 2 039 | 3 944 | 3 847 | −1 901 | 236 |
| B 7 3 | 1.209 | 4 082 | 8 812 | 3 208 | 1 573 | 0.877 | 5 323 | 1 803 | 3 520 | 3 386 | −1 240 | 697 |
| Z 42 1 | 1.737 | 4 084 | 8 883 | 3 021 | 1 713 | 1.566 | 6 956 | 3 179 | 3 777 | 3 586 | −2 872 | 498 |
| Z 42 2 | 1.122 | 4 086 | 8 789 | 2 855 | 1 674 | 0.921 | 5 801 | 1 931 | 3 869 | 3 688 | −1 714 | 399 |
| Z 42 3 | 1.244 | 4 087 | 8 942 | 2 748 | 1 735 | 1.343 | 6 761 | 2 739 | 4 023 | 3 886 | −2 675 | 201 |
| Z 7 1 | 1.038 | 4 086 | 8 830 | 2 826 | 1 715 | 0.843 | 5 638 | 1 779 | 3 860 | 3 671 | −1 553 | 414 |
| Z 7 2 | 1.179 | 4 053 | 8 828 | 3 163 | 1 564 | 0.981 | 5 687 | 2 068 | 3 619 | 3 342 | −1 635 | 710 |
| Z 7 3 | 1.100 | 4 066 | 8 749 | 2 943 | 1 554 | 0.860 | 5 455 | 1 727 | 3 728 | 3 477 | −1 389 | 589 |

- F is the review's F (5 300–7 300). The table reproduces it from the same reader.
- **Weighting.** F_c and F_src weight handoff deltas, while `reread.py` weights quinn tx deltas. The two
  differ by quinn's queue change over the window.
  - Weighted on tx, F_c moves by ≤ 100 seqs and F_src by ≤ 190. F_src stays ≤ O on 12/12, and the
    minimum margin over both weightings is 201.
  - The margin is 5 % of O, against F's 1–4 % resolution (E is a whole-ms EWMA; `c8-delay-law.md` §3.2).
    It is thin on two rows: B 42 1 and Z 42 3, the rows with the largest E₁.
- **Hole births.** The originals rate per leg becomes Δsp_x/T (the law's r_x − on_x). That gives
  r_h = 217–234/s against 313–343/s raw. Bulk barely moves: F_c = 11–17, r_h −1 %.
- **Bulk controls** (69b stage k arms B and R4; 69a G2 BASE and CAND): F ≤ O on 36/36. O − F_src is
  1 420 or more.

## 4. The delay law on the corrected inputs (`law.predict` unchanged; inputs F_s and r_x from §3)

Arm medians of per-row values, PLAT; residual = measured − law (s):

| set | arm | n | D | law, raw inputs | law, corrected | res room | res fire | res fire j = 0 |
|---|---|---|---|---|---|---|---|---|
| 69b a (auto) | B | 6 | 1.227 | 2.753 | 4.101 | **−2.718** (−229 %) | **−1.531** | −0.319 |
| 69b a (auto) | Z | 6 | 1.150 | 2.646 | 3.708 | **−2.597** (−220 %) | **−1.425** | −0.321 |
| 69b k (bulk) | B | 6 | 5.687 | 5.723 | 5.814 | −0.247 (−4 %) | −0.116 | +0.150 |
| 69b k (bulk) | R4 | 6 | 8.009 | 7.951 | 8.095 | −0.070 (−1 %) | −0.179 | +0.065 |
| 69a G2 (bulk) | BASE | 12 | 5.341 | 5.514 | 5.595 | −0.272 (−5 %) | −0.167 | +0.145 |
| 69a G2 (bulk) | CAND | 12 | 5.344 | 5.906 | 5.997 | −0.470 (−9 %) | −0.172 | +0.159 |

- After the correction, (A) has a solution on 11/12 Auto rows. B 42 1 sits at the V = 0 floor.
- The Bulk rows replicate as in `c8-delay-law.md` §0. The correction moves them by +0.08–0.14 s, from
  the 1 % in r_h.
- **Auto fails on every route, and the hole model is what fails, not the room.**
  - The L̄ implied by (A), room/r_h + Ē_o + m·E_r, is 1.1–4.4 s against D = 0.9–1.7 s (L̄ − D up to
    +3.2 s; Bulk −0.4 … +1.1, median ≈ +0.1).
  - A frontier that waits on the oldest hole cannot sit well below the mean hole life.
  - The large term is m·E_r: m = retx/r_h = 0.8–2.8 on Auto against 0.84–1.12 on Bulk, at
    E_r = 0.6–1.1 s.
  - Retransmit copies far outnumber holes. They are sent on the slow leg and are mostly redundant, so
    the (B) premise "a hole lives until its retransmit's round trip ends" does not hold.

## 5. What an Auto law would need (post hoc, not a law)

What closes the holes, from the receiver's final `[RFA]` and `[SUCC]`:

| | Auto (12 rows) | Bulk (36 rows) |
|---|---|---|
| fills by a coded symbol (`fill_coded`) | 14 291–39 993 | 1 083–1 846 |
| fills by a source or copy (`fill_src`) | 25 811–52 203 | 100 455–265 298 |
| detected holes closed by the late original (`orig_frac`) | 0.47–0.59 | 0.99 |
| retransmit copies (`rtx_n`) | 3 358–9 542 | 12 650–14 167 |
| D − E₁ (s) | −0.19 … +0.35 (medians B +0.09, Z +0.20) | 3.2–8.2 |

An Auto law needs three things (B)–(C) do not have:
1. **A coded-fill class.** A hole closes when the receiver holds enough coded symbols over a span
   that covers it. Its life is set by the proactive rate and the coded symbols' leg (E₁), not by the
   retransmit loop.
2. **A reorder class.** Half the detected holes are leg-1 sources still in flight. They are not loss.
3. **The slow leg's own loop as a frontier floor.** With sources on leg 1, the frontier waits ≥ E₁
   with no hole at all. That is the no-hole term of `waits.py`, D = Q_x* + W_x* + H. On Auto, H is
   −0.2 … +0.35 s, so E₁ carries most of D.

A first form to test is D ≈ max(E_slow, hole frontier). It is read from these 12 rows only, so it is a
**hypothesis, not a result**. It would need its own registration on rows not used here (other pools
and seeds at hint = auto), and a derivation of the coded-fill life before any number.

## 6. Premises corrected and side findings

- **"Stages A, B, Z"** is plan 69b **stage a**, **arms B and Z** (c8-100, 6 rows each). G is skipped,
  as in the review. Arm Z is the CAND binary `cae42aff` with no arm env, not BASE. Only arm B is BASE
  `dd0655d1`.
- **Bulk is not zero-coded.** It sends 46–80 coded/s, F_c = 11–17 seqs. This is within F's
  resolution, so the Bulk results stand. `reread.py` still counts them.
- **`reread.py` / `law.py` carry the defect for any off-Bulk row.** F and r_x should come from first
  placements and retransmits: `[C8CONV-S] sp` and `fp/on`. `waits.py`'s F_rt has the same input. These
  scripts are left unchanged here (the Bulk results they back are unaffected). A reader that takes an
  Auto row must take F_src.
- **A third datagram kind exists at hint = Realtime**: the redundant source copy
  (`emit_source.rs:507–520`, a hint branch, recorded debt). F would count it, while sp, on and cod do
  not. The handoff closure in §2 shows it is zero on these rows. A Realtime reading must close the
  same sum first.
- **The `sout=` gauge is not the store count** whenever the v9 gate binds past the SACK marks (§2).
  `emit_source.rs:490`'s comment says it is charged "in lockstep with the sent_store insert", which is
  true, but its release is SACK-only. As a per-leg store share it reads 7–21 × high on Bulk. This is a
  gauge-semantics note, not an engine change.

**Reproduce** (repo root): `python3 -I docs/derivations/auto-store-identity/autoid.py > autoid.out`.
It reads the committed `docs/l1-raw/hoff69` archives through `reread.py`, `law.py` and `waits.py`.

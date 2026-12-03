# auto-store-identity: why F > O on the pinned Auto rows (2026-12-03)

Node: `meas-defect-auto-store-identity`. Host only: stored rows and engine source, no engine change, no
VM. Post hoc on rows that are already scored. Nothing is registered.

Base: github/main `24efbd9e`. Script and output: `auto-store-identity/autoid.py`, `autoid.out` (§7).
The review's scripts and outputs are in `auto-store-identity/review/` (`v1`, `v2`).

Engine citations are at `3906ac6f`, the commit that built BASE `dd0655d1` (`reg-handoff-gate.md`), so
they cover arm B. Arm Z is CAND `cae42aff`, built from `0522c480`; the witnesses of §2 hold on its rows
too. Line numbers on main differ.

## 0. Result

**Cause: (a), the reader, in two parts.** Both are Auto traffic that the Bulk rows do not have.

1. **F counts coded (FEC) datagrams, which hold no store slot.** This is most of the gap.
   - `reread.py` weights quinn's per-leg datagram counter (`dgq_x tx`, every kind) by the leg's echo RTT.
   - On Auto, 2 690–3 210 of ≈ 12 000 datagrams/s are coded repair (Bulk: 46–80/s). Most of the Auto
     traffic is proactive. The `cod` counter also counts the repair margin sent after retransmits
     (`sender_phases.rs:1108–1161`), probably Bulk's 46–80/s. The split was not read.
   - 49–64 % of them go to the slow leg 1, at E₁ = 0.84–1.63 s.
   - Their occupancy is F_c = 1 730–3 180 seqs. That covers F − O (1 240–3 230) on 11 of 12 rows.
2. **The hole rate misses local drops.**
   - On Auto, quinn's leg-0 datagram send buffer is full at 77–986 handoffs/s, 1–10 % of leg 0's
     handoffs. Each such handoff drops a queued datagram that never reaches the wire: Δ(hand − tx)
     tracks Δ`full`.
   - The evicted sources are holes, but `[TRUTH]` wire loss does not count them. Counted in, the hole
     rate is r_h = 291–1 017/s against 217–234/s from wire loss alone. Local drops are 23–79 % of holes.
   - The same drops make `reread.py`'s B₀ = hand − tx a cumulative drop count on Auto (13–16 k), not
     a queue.
   - Bulk: `full` is 0 on every row except 54b L2048, which reads 7–21.5/s on 3 of 6 rows.

**(b) and (c) are ruled out** by witnesses that hold on every tick of all 48 rows (§2):
- (b): O, the `win=` numerator, is source seqs only. Coded symbols never enter `sent_store`, and every
  account of the store closes against the gate.
- (c): one datagram carries one symbol. Handoffs close against src + cod + retx to within 5/s out of
  ≈ 12 000/s.

**Absolute check (PLAT window, every Auto row):**

| F counts | F ≤ O on | min O − F |
|---|---|---|
| every datagram (`reread.py` as is) | **0/12** | −3 230 |
| every datagram except coded, handoff-weighted (F_s) | 11/12 | −55 (B s42 r1) |
| every datagram except coded, weighted on quinn tx (F_s2: dropped datagrams make no round trip) | **12/12** | +14 |
| first source placements only (F_src) | **12/12** | +201, on either weighting |

The 36 Bulk controls pass on every line (min O − F_src 1 420).

**After both corrections, identity (A) is no longer contradicted on Auto.** It is not shown to hold.
- The mean hole life it implies, L̄ = room/r_h + Ē_o + m·E_r, is 1.05–1.51 s.
- L̄ − D = −0.25 … +0.16 s on all 12 rows, near Bulk's level of agreement (Bulk median ≈ +0.1 s).
- **The drop correction does the work.**
  - Without it, L̄ − D is −0.02 … +3.06 s.
  - It rests on an assumed source share of the drops: the leg's handoff mix, 0.82–0.89.
  - At half that share, L̄ − D is −0.15 … +0.63 s (`review/v1.out`).
- **Independent support:** retransmits rise from 183 to 619/s with the drop rate, while wire-loss
  holes stay at 217–234/s.
- **What is missing:**
  - No independent reading of hole life exists.
  - "L̄ ≈ D" presumes that the mean hole life is close to the frontier's maximum.
  - 8/12 rows sit at V = 0.
- m = retx/r_h = 0.55–0.65 on the corrected r_h. If the drops are right, about 60 % of holes are closed
  by a retransmit and coded fills close most of the rest (§5).

**The delay law (B)–(C) still does not hold on Auto.** Arm medians over-predict:
- room route: by 2.0 s, and the room sits at the V = 0 floor on 8/12 rows;
- fire route: by 2.3 s;
- j = 0 bracket: by 0.31 s.

(B) gives every hole the retransmit loop's life, max(V, τ) + E_r, and that is already longer than the
measured mean life L̄. On Auto, coded fills close holes sooner. §5 says what an Auto law would need.

**Verdict.**
- The F > O defect is a reader defect, found and corrected: coded datagrams in F, local drops out of r_h.
- With both corrected, the store accounting (A) is no longer contradicted on Auto. The drop term
  carries it, under an assumed source share.
- The c8 delay law stays a Bulk law. Its off-Bulk failure is now located in the hole-life model (B),
  not in the identity.
- **The coded correction also applies to Bulk, and moves the merged law's numbers** (§6): every
  big-room room-route residual moves by −0.07 … −0.15 s.
- The send-buffer drops are already recorded (`rate-defect-loss-feed-local-drops`). New here: they are
  23–79 % of the store's holes on Auto (§6).

## 1. What each field counts (engine source at `3906ac6f`)

| field | source | counts |
|---|---|---|
| `win=` numerator (O) | `net/mod.rs:2302–2308`, printed at `net/diag.rs:922` | `sent_store.len()` − `store_gate_released` (`net/sack.rs:397`) |
| what enters `sent_store` | `net/emit_source.rs:354` | only the source symbol, `wire_sym`, at its first emission. Coded repair is built at `:760–790` and sent at `:807`, with no insert |
| `cum=src/cod/ack` | `net/diag.rs:471–472` | `total_source_symbols` (`emit_source.rs:474`), `total_repair_symbols` (coded only: `record_correction`, `emit_source.rs:831`, `sender_phases.rs:1161`) |
| `dgq_x[hand= tx= full=]` | `net/diag.rs:782`, `transport/quic.rs:568–580`, `transport/io_owner.rs:1367–1376` | hand = datagrams accepted by `send_datagram` on leg x, of every kind; tx = DATAGRAM frames quinn sent (`io_owner.rs:365`); full = handoffs made with zero buffer space |
| `[C8CONV-S] p_x:sp=` | `net/diag.rs:995–1003`, `emit_source.rs:487` | cumulative first source placements on leg x. Printed right after each `[DIAG]` tick |
| `fp/on p_x:../on` | `sender_phases.rs:1048` | targeted retransmits sent on leg x |
| `p_x: sout=` | `emit_source.rs:496`, `mod.rs:2273`, `sender_phases.rs:1430` | store seqs charged to placement leg x, released by SACK marks or the cumulative frontier only |
| `p_x: rtt=` (E_x) | `net/diag.rs:548` | `estimator.rtt()`, the per-leg app echo |

**Where coded datagrams go.** The proactive slot (`emit_source.rs:750–831`) places each coded symbol
with `place_symbol(true, covered)`, where covered = the window's source paths (`:796–801`).
- The ρ_fate term pushes a coded symbol away from the legs that carry its sources.
- On Auto about 98 % of sources go to leg 0 (s₁ = 51–188/s of ≈ 8 900/s), so 49–64 % of coded symbols
  land on leg 1.
- Leg 1 carries ≈ 1 950 datagrams/s, of which ≈ 1 650 are coded. So F₁ = r₁·E₁ is mostly coded
  occupancy: F_c,1 = 1 190–2 760 seqs.

## 2. Witnesses: proving the fields mean what §1 says (`autoid.py`; the tick witnesses run on all 48 rows)

The first three rows are parser checks: both sides are printed from the same site's state. The
independent witnesses are the handoff closure and Δ(hand − tx) against Δfull.

| witness | holds on |
|---|---|
| Σ_x sp_x = `cum` src | 48/48 rows, every tick |
| Σ_x on_x = `retx=` | 48/48, every tick |
| Σ_x sout_x = win + gate − srel (sout releases on SACK marks only; win releases on the gate, gate ≥ srel) | 48/48, every tick |
| Σ_x Δhand_x − Δsrc − Δcod − Δretx, per s over PLAT | −3.1 … +2.3 /s (Auto), −2.3 … +4.7 /s (Bulk), against ≈ 12 000/s |
| Δ(hand₀ − tx₀) against Δfull₀, per s over PLAT (Auto) | 23 against 77 (B s42 r1); 175–911 against 169–986 on the other 11 rows |

- **The handoff row closes the datagram split.**
  - The coded count per leg is inferred as c_x = Δhand_x − Δsp_x − Δon_x.
  - Its sum equals the engine's own `cod` counter, metered at a different site. So c_x is the coded
    traffic, and one handoff is one symbol.
- **The last row identifies hand − tx growth as drops, not queue.**
  - quinn's buffer holds ≈ 3 500 datagrams (`sp=` ≤ 4 194 304 B), while hand₀ − tx₀ grows by 4.6–25 k
    over the window.
  - The exception is B s42 r1, the row with the fewest drops: its queue also shrank over the window.
- **The sout witness.**
  - First reading: Σ sout = win failed on every row. On Bulk, Σ sout ≈ 27–84 k against win ≈ 4 085.
  - The reason is in the code: sout is not released by the v9 gate's received-above count, while win
    is.
  - With the gate term the witness is exact. O is the gate-counted outstanding, the count that pins
    (`tx_paused`, `mod.rs:2472`).

## 3. The datagram split and the identity per row (PLAT, `autoid.out`)

Auto rows (69b stage a, hint = auto): arm B = BASE `dd0655d1`, arm Z = CAND `cae42aff`, no arm env.

| row | D | O | cod/s | c₁/s | drops₀/s | E₁ | F | F_c | F_src | O − F | O − F_s2 | r_h | m | L̄ (A) | L̄ − D |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| B 42 1 | 1.445 | 4 087 | 2 694 | 1 699 | 77 | 1.632 | 7 316 | 3 174 | 3 866 | −3 230 | 15 | 291 | 0.63 | 1.198 | −0.246 |
| B 42 2 | 1.019 | 4 086 | 2 705 | 1 725 | 212 | 1.021 | 6 160 | 2 129 | 3 837 | −2 074 | 79 | 405 | 0.61 | 1.080 | +0.061 |
| B 42 3 | 1.323 | 4 082 | 3 037 | 1 610 | 714 | 1.143 | 6 102 | 2 278 | 3 629 | −2 020 | 355 | 808 | 0.55 | 1.269 | −0.054 |
| B 7 1 | 1.246 | 4 080 | 3 028 | 1 502 | 836 | 0.899 | 5 366 | 1 764 | 3 478 | −1 285 | 450 | 907 | 0.57 | 1.270 | +0.025 |
| B 7 2 | 0.909 | 4 083 | 2 889 | 1 762 | 346 | 0.915 | 5 984 | 2 039 | 3 847 | −1 901 | 115 | 527 | 0.58 | 1.050 | +0.141 |
| B 7 3 | 1.209 | 4 082 | 3 208 | 1 573 | 986 | 0.877 | 5 323 | 1 803 | 3 386 | −1 240 | 532 | 1 017 | 0.59 | 1.284 | +0.076 |
| Z 42 1 | 1.737 | 4 084 | 3 021 | 1 713 | 479 | 1.566 | 6 956 | 3 179 | 3 586 | −2 872 | 305 | 618 | 0.58 | 1.510 | −0.227 |
| Z 42 2 | 1.122 | 4 086 | 2 855 | 1 674 | 430 | 0.921 | 5 801 | 1 931 | 3 688 | −1 714 | 176 | 586 | 0.61 | 1.162 | +0.041 |
| Z 42 3 | 1.244 | 4 087 | 2 748 | 1 735 | 169 | 1.343 | 6 761 | 2 739 | 3 886 | −2 675 | 14 | 365 | 0.62 | 1.049 | −0.195 |
| Z 7 1 | 1.038 | 4 086 | 2 826 | 1 715 | 397 | 0.843 | 5 638 | 1 779 | 3 671 | −1 553 | 197 | 566 | 0.64 | 1.199 | +0.160 |
| Z 7 2 | 1.179 | 4 053 | 3 163 | 1 564 | 919 | 0.981 | 5 687 | 2 068 | 3 342 | −1 635 | 398 | 959 | 0.65 | 1.251 | +0.072 |
| Z 7 3 | 1.100 | 4 066 | 2 943 | 1 554 | 606 | 0.860 | 5 455 | 1 727 | 3 477 | −1 389 | 268 | 728 | 0.56 | 1.143 | +0.043 |

- F is the review's F (5 300–7 300). The table reproduces it from the same reader.
- **Second correction.** r_h and m use the second correction:
  - F_s2 = F minus the coded datagrams, with the coded share applied to quinn's tx deltas.
  - The originals rate per leg is Δsp_x/T.
  - Per leg, holes = wire-lost originals + dropped originals. A drop is taken to be a source in the
    leg's source share of handoffs: the buffer drops by age, not by kind.
- **Order of the F variants, and what they show.**
  - The criterion stated first was F_src ≤ O: a placed seq keeps its slot for at least its own round
    trip. It holds on 12/12 rows with a margin of at least 201 (5 % of O).
  - The handoff-weighted F_s came next (11/12), then the tx-weighted F_s2 (12/12).
  - 12 against 11 is not a distinction. The margins are ≤ 2 % of F (O − F_s2 = 14–79 on B 42 1,
    B 42 2 and Z 42 3), inside F's 1–4 % resolution (E is a whole-ms EWMA; `c8-delay-law.md` §3.2).
  - With handoff weighting plus drops, L̄ − D is −0.49 … +0.21 s (`review/v1.out`). The conclusion is
    the same.
- **Plateau.** 7 of the 12 Auto rows are on plateau (|dfrac| ≤ 0.15). On the off-plateau rows D is
  falling (dfrac −0.17 … −0.53), and their L̄ − D is no different.
- **Bulk controls** (69b stage k arms B and R4; 69a G2 BASE and CAND):
  - F ≤ O on 36/36. Drops are 0.
  - F_c = 11–17 seqs. The correction moves r_h by −1 %.
  - The law moves by +0.08–0.14 s. That is not negligible against the law's claimed accuracy (§6).

## 4. The delay law on the corrected inputs (`law.predict` unchanged)

Arm medians of per-row values, PLAT; residual = measured − law (s). Correction (1): coded removed
from F and r_h. Correction (2): also tx-weighted, with local drops as holes.

| set | arm | n | D | law, raw | res room (1) | res room (2) | floor (2) | res fire (2) | res fire j = 0 (2) |
|---|---|---|---|---|---|---|---|---|---|
| 69b a (auto) | B | 6 | 1.227 | 2.753 | −2.718 | **−2.010** | 4/6 | **−2.338** | −0.314 |
| 69b a (auto) | Z | 6 | 1.150 | 2.646 | −2.597 | **−1.989** | 4/6 | **−2.267** | −0.319 |
| 69b k (bulk) | B | 6 | 5.687 | 5.723 | −0.247 | −0.251 | 0 | −0.116 | +0.150 |
| 69b k (bulk) | R4 | 6 | 8.009 | 7.951 | −0.070 | −0.071 | 0 | −0.179 | +0.065 |
| 69a G2 (bulk) | BASE | 12 | 5.341 | 5.514 | −0.272 | −0.284 | 0 | −0.167 | +0.145 |
| 69a G2 (bulk) | CAND | 12 | 5.344 | 5.906 | −0.470 | −0.479 | 0 | −0.172 | +0.159 |

- **The Bulk rows replicate** as in `c8-delay-law.md` §0.
- **On Auto, (A) is right and (B) is wrong.**
  - (A)'s L̄ matches D (§3). But on 8/12 rows the room sits at the V = 0 floor: L̄ at V = 0 is already
    longer than the measured L̄.
  - (B) at V = 0 is Σ_x h_x·τ_x + E_r + τ_r·p_r/(1 − p_r), with τ_x = 9/8·E_x and E_r = 0.6–1.1 s. That
    is the retransmit loop's life.
  - On Auto, about 40 % of holes never wait for that loop (m ≈ 0.6). A coded symbol fills them first.
  - (C) then takes the maximum over many long-lived classes and over-predicts by ≈ 2 s.

## 5. What an Auto law would need (post hoc, not a law)

What closes the holes, from the receiver's final `[RFA]` and `[SUCC]`:

| | Auto (12 rows) | Bulk (36 rows) |
|---|---|---|
| fills by a coded symbol (`fill_coded`) | 14 291–39 993 | 1 083–1 846 |
| fills by a source or copy (`fill_src`) | 25 811–52 203 | 100 455–265 298 |
| detected holes closed by the late original (`orig_frac`) | 0.47–0.59 | 0.99 |
| retransmit copies (`rtx_n`) | 3 358–9 542 | 12 650–14 167 |
| D − E₁ (s) | −0.19 … +0.35 (medians B +0.09, Z +0.20) | 3.2–8.2 |

An Auto law needs, in (B):
1. **A coded-fill class.** A hole closes once the receiver has enough coded symbols over a span that
   covers it. Its life is set by the proactive rate and the coded symbols' leg (E₁), not by the
   retransmit loop. m ≈ 0.6 measures the split.
2. **Local drops as a birth channel.** Their rate is the buffer-full rate, not wire loss. They are born
   at the sender.
3. **A reorder class.** Half of the receiver's detected holes are leg-1 sources still in flight. These
   hold no extra store slot, so (A) already has them right. They do bound the frontier.

D tracks E₁ on every Auto row (D − E₁ = −0.19 … +0.35 s). One form to test is
D ≈ max(E_slow, hole frontier). It is read from these 12 rows only, so it is a **hypothesis, not a
result**. Testing it needs its own registration on rows not used here (other pools and seeds at hint =
auto), and a derivation of the coded-fill life first. How `estimator.rtt()` is sampled was not read
here, so "the frontier waits on the slow leg's loop" is not yet shown.

## 6. Premises corrected and side findings

- **"Stages A, B, Z"** is plan 69b **stage a**, **arms B and Z** (c8-100, 6 rows each). G is skipped,
  as in the review.
  - Arm Z is the CAND binary `cae42aff` with no arm env. Only arm B is BASE `dd0655d1`.
- **Local drops on Auto are already recorded** (node `rate-defect-loss-feed-local-drops`; the audit
  comment at `io_owner.rs:133–157`).
  - At hint = auto the sender hands leg 0 more datagrams than quinn sends: source, plus 1 000–1 600
    coded/s. quinn's datagram send buffer stays full and drops 77–986 datagrams/s.
  - `[TRUTH]` does not count this loss. The engine's loss feed does, because the drops look like wire
    loss: fed loss reads 1.20–3.22 × truth.
  - New for that node: the drops are 23–79 % of the store's holes on these rows, and on Auto B₀ =
    hand − tx is the cumulative drop count, not a queue.
- **Bulk is not zero-coded, and that moves the merged c8 law** (`review/v2.out`, all 133 merged rows).
  - Bulk sends 29–82 coded/s (F_c = 1–18 seqs).
  - With them out of F and r_h, every big-room room-route residual moves by −0.07 … −0.15 s:
    - B69 −0.306 → −0.406;
    - P1536 −0.183 → −0.263;
    - P2048 −0.174 → −0.274;
    - RP1024 −0.121 → −0.193;
    - RP2048 +0.181 → +0.027;
    - R69 +0.100 → −0.038.
  - The headline −0.31 … +0.18 s (−6.8 … +2.2 %) becomes −0.41 … +0.03 s (−10.8 … +0.3 %). The sign
    split between the controllers disappears.
  - The fire route and the bracket move by ≤ 0.002 s. The room step and the 3 ms/seq cost are
    unchanged.
  - The VM draft's S3 band would fail on stored B69.
  - `c8-delay-law.md` §0, §3.1 and S3 are updated.
- **`reread.py`, `law.py` and `waits.py` carry both defects.**
  - The fixes: F from first placements and retransmits (`[C8CONV-S] sp`, `fp/on`), tx-weighted;
    holes including drops (`dgq full`); B_x = hand − tx only where `full` is flat.
  - The scripts are left unchanged here. The corrected numbers are in `review/v2.out`, and fixing the
    reader is its own node.
- **A third datagram kind exists at hint = Realtime**: the redundant source copy
  (`emit_source.rs:507–520`, a hint branch, recorded debt).
  - F would count it, while sp, on and cod do not. The handoff closure (§2) shows it is zero here.
  - A Realtime reading must close the same sum first.
- **The `sout=` gauge is not the store count** whenever the v9 gate binds past the SACK marks (§2).
  - `emit_source.rs:490` says it is charged "in lockstep with the sent_store insert", which is true,
    but its release is SACK-only.
  - As a per-leg store share it reads 7–21 × high on Bulk. This is a gauge-semantics note, not an
    engine change.

## 7. Reproduce

From the repo root: `python3 -I docs/derivations/auto-store-identity/autoid.py >
docs/derivations/auto-store-identity/autoid.out`. It reads the committed `docs/l1-raw/hoff69`
archives through `reread.py`, `law.py` and `waits.py` (unchanged).

The review's scripts, run the same way, are `review/v1.py` and `review/v2.py`, with outputs `v1.out` and
`v2.out`:
- `v1`: the Auto rows under each F variant and drop-share assumption;
- `v2`: correction (1) on all 133 rows of the four merged c8-delay-law archives, and the `full`
  counter.

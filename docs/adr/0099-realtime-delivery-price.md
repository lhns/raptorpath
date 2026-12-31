# ADR-0099: Realtime's delivery price is λ = 124; objects declare their own, default ∞; wire v14

## Status: Accepted (2026-12-31). VM proof: `docs/results/lambda-rt-vm-2.md` (O1-S-r C1 WINS, RT-S-r SAME, 86 fresh rows, registration `reg-lambda-rt-2.md`) with RT-H-r SAME and the first session's C2/rails in `docs/results/lambda-rt-vm.md`. ADR-0098 change (c). Owner decisions for 0.3 (docs/direction.md, approved 2026-12-30): item 1 (λ = 124 at Realtime, declared by its meaning) and "λ for objects: a value the caller declares, default ∞". The VM proof ran after the tail-sweep fix (`fix-tail-sweep-pace-2`) was proven alone; this branch is built on that fix. Supersedes ADR-0090 at the Realtime point.

## Context

- **What ADR-0098 left open.** The law (give up s ⇔ G(s) < 0, paper §3.9) is shipped with λ = ∞ at every named point, an identity. Its decision 8 (c) puts Realtime's finite λ at the named point as one change; its decision 5 says the first finite named point must bump the wire version or refuse the older peer.
- **Why a bump.** A v13 peer built before ADR-0098 ignores `WindowFloor` (ADR-0096 reserved it, unread). A sender at a finite λ talking to it stalls on its first give-up: the receiver waits forever for a seq the sender will not send again.
- **The owner's value.** The sweep on main (docs/results/lambda-sweep.md, 29 passes per cell) measured λ = ∞, 124.45 and 0. The owner declared λ by its meaning, not from the sweep's median λ*: resend while the copy can still arrive within 3.5× the stream's normal delay. 124 itself is first measured in this change's proof.
- **Objects.** A piece given up from a K-piece object costs about K·(1 + λ) (paper §3.9, Open), so "objects never give up" does not fall out of λ. A perf or native-API object needs every byte: one give-up and the object never completes.

## Decision

1. **Realtime's named point is λ = 124.** One flow gives a resend up past m_λ·d̄_f (paper §3.9), so the owner's 3.5 fixes λ:

   ```text
   m_λ(δ) = 1 + (1 + λ)/δ = 3.5   at δ = 50   ⇔   λ = δ·(m_λ − 1) − 1 = 50·2.5 − 1 = 124
   ```

   | symbol | provenance |
   |---|---|
   | 3.5 | declared, owner 2026-12-30: the multiple of the stream's normal delay within which a resend is still worth sending |
   | δ = 50 | Realtime's named δ (δ = 0.5/ζ, ζ = 0.01; paper §4.1) |

   `ProtocolHint::named_point` (the one hint table, ADR-0097 decision 3) returns λ = 124 at Realtime; Auto and Bulk stay ∞. The match keeps its three variant tokens in one scope, so `hint_deny_list` is unchanged (the `named_point` preset row counts 3; a value moved, not a site). The sender still reads only μ = 1/(1 + λ); nothing branches on λ, δ or the hint. A configured `delivery_price` overrides the point at any hint, as before.

2. **Objects declare their λ; the default is ∞; the named point is the tunnel's.** The engine takes λ as a number and never reads the traffic kind. One form at the engine's resolution, with no hint read:

   ```text
   λ  =  the caller's declared delivery_price,  or  ∞
   ```

   - **`config::resolve`** (every caller: perf, the native API's config path, test rigs) applies it: an unset `delivery_price` is ∞.
   - **The tunnel** (`run`, kernel TUN traffic) is the caller that declares the hint's named point: `config::tunnel_config` sets an unset `delivery_price` to `ProtocolHint::named_point(hint).delivery_price` before `resolve`. So 124 reaches tunnel traffic only.
   - **The native API** (`net::run_with_tun`, `net::run_with_shutdown`): `PeerConfig.delivery_price` is a plain f64; a caller that builds it through `config::resolve` gets ∞ unless it declares a value.
   - **`perf`** resolves through `config::perf_config` and `resolve`: ∞ unless its config file declares `delivery_price`.
   - **Gap:** λ is per session (the sender reads one μ), not per object or per flow. A session that carries both objects and a Realtime stream prices both at its one λ. A per-object or per-flow λ would need its own derivation and a carrier (the flow stamp is per packet, the verdict per seq); not built.
   - Test harnesses that call `config::resolve` directly (the sim harness, the loopback rigs) are object callers (they send perf objects): ∞ unless declared. The sim harness resolves as the tunnel with `SIM_TUNNEL=1` (`config::tunnel_config`), which is how its Realtime cells reach the named point.

3. **Supersedes ADR-0090 at the Realtime point.** Realtime may now give up a resend that can no longer arrive in time: a lost packet whose resend would arrive later than 3.5× its flow's mean first-copy delay is given up, the floor passes it, and a copy that still arrives is delivered late. Auto and Bulk still retain until acknowledged (λ = ∞). ADR-0090's decision 1 stands for Auto and Bulk.

4. **Wire v14.** `PROTOCOL_VERSION` 13 → 14, no layout change: the version is the refusal. A v13 peer is refused at the handshake (`Handshake::deserialize`: "protocol version mismatch: expected 14, got 13") and on the data path (`WireMessage::deserialize`), as ADR-0096 refused v12. The `hotpath_pin.rs` digests hash the header's version, so they are re-captured; the encoder output is unchanged.

5. **The model follows the table.** `raptorpath-wasm` `hint_point("realtime")` becomes (δ 50, H 0, λ 124), held to the engine by `named_points_match_the_engine_table`. The page runs the hint "continuum" at every dial position with no λ dial (the UI gate), so it shows λ = ∞ at the Realtime position; putting the named λ on the page is `model-viz-three-knobs`.

## Consequences

- **Traces.** Every `sim_preset_identity` trace (perf objects, so λ = ∞) and the eight `sim_rt_identity` logs are byte-identical to the base, Realtime included: the named point reaches tunnel traffic only, and the v14 version field does not enter the traces. The Realtime named point is exercised by the `SIM_TUNNEL` cells of `sim_delivery_price`. The release binary changes (`binid: expected-change`): the version constant and the Realtime point.
- **The degenerate band** (ledger C14). On an unqueued symmetric path the first resend lands at 3·ô against d̄_f = ô, λ_edge = 99 < 124: it is kept. λ = 124 acts where a standing queue or an outage stretches d_f(s): the sweep's outage cell cut the dark-window delay from 145 to 45 ms at about 3 % of that window's packets (at 124.45). 124 and 124.45 sit in one band on the sweep's links only if no λ* fell between them; that is not claimed.
- **Inner TCP at Realtime.** Its σ_dlv stays 1 whatever the tunnel does; giving a packet up moves its resend to the inner sender, later, with a window cut. The sweep measured −17 % inner-TCP rate on 100+50 links and −23 % in the outage (at 124.45); the proof reports it, not scores it.
- **One loss price, divergent at a finite λ, now acting.** t_tail(δ) and w_bw(δ) still price a miss at λ = ∞ (paper §3.9, "One price"): at Realtime they buy repair against a lateness the machine now caps. One-sided (more repair, never less), recorded, each its own law change.
- **ADR-0098** decision 3's table row and decision 5's "Protocol stays v13" are superseded at Realtime and at the wire by this ADR; its law is unchanged.
- **Deny lists.** `hint_deny_list` and `rho_deny_list` unchanged.
- **Retired debt:** none. **New debt:** none; the one new number, 3.5, is the owner's declaration.

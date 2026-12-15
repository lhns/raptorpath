# ADR-0089: The session starts on the legs that are up; a missing leg joins later

## Status: Accepted (2026-12-15, owner: the start bound is T_a + T_hs, option 1 below; roadmap `rel-start-with-missing-path`). No wire change (v12 stays). ADR-0085 and ADR-0088 are unchanged. Lands as an always-on fix branch: law text in the paper, no new constant, no switch. Derivation: paper §5.12, "Session start". Implementation brief: `docs/derivations/start-missing-path-impl.md`.

## Context

If any configured leg is down when the client starts, the client exits after 30 s with `Error: timed out`
and never brings the tunnel up, though leg 0 has completed its handshake (VM kernel-TUN check of rel-auth,
step 4b; identical on main 182b0d87). The owner's model (2026-12-14): the session continues while any leg
delivers, n-1 of n continues, and with no live leg it waits the hold time before giving up.

The cause is the engine's start loop, `run_impl` (`net/mod.rs:828-850`):
- It connects (client) or accepts (server) leg 0, then leg 1, and so on, each awaited to the end. `r = leg =>
  Ok(r?)` (`:838`) returns any leg's error from `run_impl`.
- A client leg's first dial is one `connect_admitted` → `connect()` (`transport/io_owner.rs:1975, 1989`). On
  a silent peer, `connecting.await?` waits until quinn's idle timeout (the client's `max_idle_timeout`, 30 s by
  default) and fails with `ConnectionError::TimedOut`, whose text is "timed out" (quinn-proto 0.11.19
  `connection/mod.rs:3927`). That error ends the client.
- With leg 0 down, the client never dials leg 1.
- The server's `accept()` (`io_owner.rs:2055`) loops until an authenticated connection arrives and ends only on
  a closed endpoint, so a server whose client is missing leg 1 never starts its engine. That is the "half-built
  session" ADR-0088 lets the next client supersede.
- `scheduler.add_path` (`net/mod.rs:819`) creates every configured leg active, with its arrival clock seeded at
  that moment (`scheduler/path.rs:149-153`). A leg that never joined would get placement for H = 6 s and then
  die. The store ceiling would then step from 2·pool to 1·pool at 6 s: the path-count step already seen at a
  leg's death.

Leg rejoin (ADR-0085) already keeps a dead leg dialling every T_a. The server's first-phase accept already takes
a token proof on a leg's first connection (`server_reply`, `io_owner.rs:1892`). What is missing is a first
generation that can come after the engine has started.

## Decision

1. **A leg is live only after it has joined**, at its first verified Handshake read. Before that it gets no
   placement and does not count in N, at both ends. At engine start every configured leg without a verified
   read is marked inactive, as a dead leg is. Its first generation stamps the arrival and wakes the sender
   (`Revive`). From then on it is an ordinary leg: revival, death and rejoin as in ADR-0085.
2. **A leg that has not joined keeps attempting, like a dead leg.** On the client the first phase becomes a dial
   loop on the leg's own owner: one attempt at a time, each started when the previous one started + T_a or when
   it ended, whichever is later, with no end of its own. An attempt is today's `connect_admitted`, unchanged,
   with one addition: if it has heard no packet T_a after its start, it is released. That is ADR-0085's release
   rule `max(s, r) + T_a` with no r. Once it has heard a packet, it keeps main's bounds: the 5 s QUIC handshake
   deadline per redial and ADR-0088's SUPERSEDED redial with its 30 s budget. The server's first-phase accept
   loops already.
3. **One opener.** A client proves the pre-shared key on at most one connection at a time. A leg that finds no
   token takes the session's opener slot in `client_handshake`, after its QUIC handshake has completed. It holds
   the slot until its attempt ends: on adoption of the token, on release, or on failure. A leg that finds the
   slot taken waits for the token or for the slot to free. A leg that cannot reach the server never holds the
   slot. Without this rule, two token-less legs could make the server supersede the client's own session
   (`server_reply`: a PSK proof while a token exists supersedes).
4. **The start rule, the same at both ends.** The engine starts at

   `t_go = min(all legs joined, first join + T_a)`.

   - The server issues every leg's accept at once.
   - The client dials in index order, each leg after the previous leg's first attempt has resolved (joined or
     released). At t_go, any leg not yet dialled is dialled.
   - No new constant: T_a is the attempt period of ADR-0085.
5. **Only a silent release keeps the start waiting.** A first attempt that ends in an error is returned to the
   engine and ends the start, as on main. That covers a refusal, a wrong key, a version or symbol-size refusal,
   and a failed proof. Only a release for silence leaves the leg unjoined and dialling. Errors of later
   attempts (after the first was released, or after start) are logged, and the leg keeps dialling.
6. **No leg at all.** If no leg has joined T_end after the client's first dial, the client fails with "no leg
   joined within T_end". T_end is its `quic_idle_timeout`, the same horizon that ends a running session with no
   arrival. The server waits for its first leg without limit, as a server does today.
7. **The symbol size is admitted at every join** against the session's size (the first join's): one rule for
   the first leg and every later one. A late leg that announces another size is refused (server) or fails its
   attempt (client).

## Consequences

- **The session starts on the legs that are up.** On loss-free legs:
  - With leg 1 down, both ends start about T_hs + T_a after the client's first dial: 2 s plus about 2 RTT.
  - With leg 0 down, about 2·T_a + T_hs.
  - Each down leg ahead of the first up leg in index order adds T_a.
- **The owner's "traffic within 2 s of start" is not met.** The bound is T_a + T_hs, about 2.05 s from the first
  dial at short RTT. Three ways to change it:
  - accept the bound;
  - dial every leg at once, which starts within T_hs whatever is down but changes every multi-leg trace;
  - start sooner with a new, shorter constant, which is a law change with its own provenance.

  This ADR takes the first (owner decision, 2026-12-15): the start bound is the derived T_a + T_hs, about 2 s with leg 1
  down and about 4 s (2·T_a + T_hs) with leg 0 down. The tests assert those bounds, not "2 s".
- **The missing leg is used within T_a + 2·RTT of coming back** (ADR-0085's T_back). No death is counted,
  because it never lived.
- **All-up rows keep their traces** (argued from the code, to be measured by the identity suites):
  - The client still dials in index order, each leg after the previous one has joined.
  - The engine still starts at the last join.
  - The additions are timers that do not fire and no-op calls made before the engine hooks exist.
  - This holds while every first handshake hears its first packet within T_a and every join comes within T_a of
    the first. Rows outside that are listed, not hidden (implementation brief, identity).
- **The server never holds a half-built session.** At most T_a after its first join, it runs the session on the
  legs it has. A leg that never comes is an unjoined leg of a running session. If its client vanishes, the
  session is held until a key holder supersedes it, as for any dead session (ADR-0088). The server still has no
  T_end of its own.
- **N steps up when a leg joins,** as at a revival: the store ceiling N·pool, `cc_rate_ceiling` =
  `gen_rate·n_live` and the existing `mp_n_paths > 1` branch of the recovery clock (recorded debt, not
  extended). It never steps down at start, because an unjoined leg never counted.
- **Stray refusals.** A released attempt that reached the server is counted as a refusal there (`refused=`),
  at most one per T_a.
- **Known limit kept:** the server's first-phase accept is serial, with a 5 s QUIC handshake deadline per
  candidate. A stalled candidate (an abandoned attempt whose close was lost) can hold the next attempt's accept
  past the client's T_a release on a lossy restore. Running the first phase on the rejoin candidate set
  (ADR-0085 Amendment 2) removes it: a follow-up, not part of this change.
- **Runtime `add_path` keeps its semantics:** an operator-added path whose first attempt is released is removed
  and the call fails, as today.

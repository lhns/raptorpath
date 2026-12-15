# Known limits (0.1 preview)

What a user can hit today, each with the roadmap node that tracks it
(`docs/roadmap/nodes.yaml`). The 0.1 scope is `rel-0-1-scope`: the Linux tunnel
and `perf`, up to two paths, full delivery at every preset.

## Defects that can stall or block a session

- **Fail-over stalls at Auto.** With two paths, goodput nearly stops for about 13
  s when one path goes dark, though the other could carry the traffic (a
  simulator reading, not yet reproduced on the VM). `place-defect-auto-leg-dark`
- **A path can stay down after a one-way outage.** After an outage in one
  direction on a single path, the path can stay down 5-6 s after the link is
  back. `rec-liveness-oneway-gap`
- **Partial delivery (ρ < 1) can stall.** A lost packet can be neither resent
  nor dropped, and a lost final packet with nothing after it is never resolved.
  `rec-evict-blocker-unresolved`
- **Peers with different retention settings stall.** A sender that may drop late
  data talking to a receiver that never skips a hole connects without any check
  and then stalls almost at once; give both ends the same ρ setting.
  `rec-mixed-rho-stall`, `rec-framing-followups`
- **Realtime delivers everything by default (ADR-0090).** On a long outage it
  delays data instead of dropping it. Partial delivery is only available as the
  experimental `window_reliable = false` setting, with the stalls above.
  `rel-realtime-rho1-default`

## Scope limits

- **Up to two paths.** More than two were never measured. `store-pool-n3`
- **The same build at both ends.** The wire version (12) is checked at handshake;
  a mismatch is refused and there is no compatibility promise between builds.
  `rel-0-1-scope`
- **One client per server, and any key holder can take it.** The server serves one
  session; a client that proves the pre-shared key for a new session replaces the
  current one (ADR-0088). Under `--insecure` any host can. `rel-server-reaccept`
- **A stranger can stall the first accept.** The server completes the QUIC handshake of every source before it
  reads the proof, and takes one at a time, so a host (or a spoofed source address) that opens a connection and
  says nothing holds the first accept for the 5 s handshake deadline, and a flood of them delays the real
  client's first connect without end. A client already connected is not affected. A stateless Retry would stop
  spoofed sources (branch `rel-auth-retry`, ADR-0088). `rel-auth-psk`
- **The key must be random.** Only 64 hex digits (32 random bytes) are accepted: a
  host that gets a client to dial it could guess a weak key offline. Copy the key
  file to the other end over a channel you trust. `rel-auth-psk`
- **A client starts only when every configured path completes its handshake within 30 s.** A path that is down at client start makes the client exit (pre-existing, also on 0.0 main; roadmap `rel-start-with-missing-path`).
- **`perf` ignores `--config`.** Tail target, overhead cap, pinning and ρ cannot
  be set from the file for a benchmark run; use the CLI. `perf-config-dropped`
- **Not run for long.** No multi-hour run of the real kernel tunnel; the evidence
  is transfers of seconds to minutes. `rel-soak`
- **Measured on an emulated link only.** All results are netem on one VM; there
  is no real-network run.
- **Windows is not supported in 0.1** until a recorded tunnel run shows it
  works. `rel-0-1-scope`

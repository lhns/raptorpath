# Known limits (0.3)

What a user can hit today, each with the roadmap node that tracks it
(`docs/roadmap/nodes.yaml`). The scope (unchanged since 0.1) is `rel-0-1-scope`: the Linux tunnel
and `perf`, up to two paths, full delivery at Auto and Bulk (Realtime gives up late resends, ADR-0099).

## Defects that can stall or block a session

- **A full-speed download raises latency unless `rate_limit_mbit` is set.** The
  entrance keeps one queue per connection and drops early, but without a rate it
  cannot keep the paths from filling: on the test VM ping through the tunnel read
  about 200-270 ms during a saturating download (Auto/Bulk), and Realtime gained
  nothing. With the rate set just under the tunnel's measured speed, ping read
  67-92 ms instead of 370-500 ms, at a single-download speed cost of about 12 %
  (Auto), 6-8 % (Realtime) and none (Bulk), all measured with the limit at 22.5
  Mbit/s on 20 + 10 Mbit/s emulated paths; that is above Realtime's and Bulk's own
  speed there, so their cost at 0.95 of their speed is not yet measured.
- **One download does not fill fast links.** On 100 + 50 Mbit/s emulated paths
  with 0.5-1 % loss a single TCP download reached about 84 (Auto), 46 (Bulk) and
  29 (Realtime) Mbit/s. The main brake is the kernel's 500-packet queue on the
  tunnel interface, which drops the download's bursts. Raising it to 4096
  (measured n = 6) speeds Bulk up 1.7-2.1x on these links, but raises ping
  under a download by about 5 ms at Realtime and, without a set rate, by 2.7x
  at Auto, so it is not in this release.
- **A short one-way outage can stall delivery for up to about 2-3 s.** When one
  direction of a path is dark for a few seconds, a full download can wait for a
  timeout probe after the path returns: on the test VM about 0.3 s after a 2 s
  outage and 0.8 s after a 4 s outage on average, up to 2.6 s in one case. The
  quinn-proto 0.11.19 update reduced it; the rest is being diagnosed.
- **The rate is set by hand.** It does not find the tunnel's speed itself; an
  automatic rate was screened four times for 0.2 and none held
  (`rel-law-entrance-rate`, parked).
- **A path failure can stall traffic for up to about 4 s.** In three 4 h soaks
  with the rate set, single-path outages resumed within 1.2-2.6 s, with one
  outage in eleven occasionally taking 3.1-3.8 s. A 0.3 candidate without the
  path-stall fix had one 4.1 s gap in ten; with the fix the 0.3 soak's ten
  single-path outages (Auto and Realtime) resumed within 1.1-2.2 s
  (docs/results/soak-0-3-resoak.md). Ten outages are too few to exclude a rare
  tail, so the limit stays at about 4 s.
- **Realtime gives up late resends; Auto and Bulk deliver everything.**
  Realtime's delivery price is λ = 124 (ADR-0099): a lost packet whose resend
  would arrive later than 3.5× its stream's normal delay is given up, so on a
  long outage Realtime drops the late part (about 3 % of a 30 s dark window's
  packets in the sweep, docs/results/lambda-sweep.md, at λ = 124.45) instead
  of delaying everything behind it. TCP inside a Realtime tunnel resends what
  the tunnel gave up, later and with a smaller window: the sweep measured its
  speed −17 % on 100+50 Mbit/s links and −23 % across an outage. Set
  `delivery_price = inf` for a Realtime tunnel that must deliver everything;
  `perf` objects take ∞ unless the config sets it. λ is one number per session,
  not per flow. Auto and Bulk (λ = ∞) delay data on an outage instead of dropping
  it (ADR-0090). The experimental partial delivery setting
  (`window_reliable = false`, ρ < 1) and its stalls are gone (ADR-0098):
  `window_reliable` is now a startup error.
  Realtime sends no duplicate copy of each packet (removed 2026-12-16,
  `rate-hint-dup-send`): loss is covered by repair symbols and retransmission, as at
  Bulk and Auto.
  `rel-realtime-rho1-default`

- **TCP inside a Realtime tunnel over two paths can lose about 20 % of its speed** (0.3, ADR-0097). Realtime releases each packet as it arrives (order hold H = 0). When an inner TCP resends a segment, the resend can overtake the originals still on the slower path; the receiving host's PAWS timestamp check (RFC 7323 §5.3) then drops those originals and TCP cuts its window repeatedly. Measured on 100+50 Mbit/s links: −20 % (docs/results/ohold-tcp-diag.md); not seen on 20+10 or expected on one path. With `--rate-limit` set the cost is larger: each entrance drop at the rate cap starts the same cascade, and a TCP download reaches only about a third of the limit (0.32 of R on 100+50, against 0.74 for v0.2.0; TCP timestamps off restores it to 0.57; docs/results/rate-pin.md, docs/results/rate-pin-vm2.md). Realtime is meant for calls, games and live streams; use Auto for TCP transfers.

- **A held TCP flow inside Realtime runs at about 68 % of v0.2.0's speed** (0.3, accepted by the owner 2027-01-02). On a paced 18 Mbit/s inner flow, Realtime 0.3 delivered 11.8 Mbit/s against v0.2.0's 17.4 on the forwarded rig (docs/results/rt-tcp-seats.md), and 12.5 against 17.8 in the 2 h soak outside fault windows (docs/results/soak-0-3-resoak.md). It is the price of Realtime's delivery price λ = 124 and its order hold H = 0 acting together: removing both recovers 96 % of the loss, either one 59-73 %. A flow at 9 Mbit/s also loses. Short TCP transfers are faster (soak p50 1.32 s against 3.91 s). Use Auto for TCP transfers, or set `delivery_price = inf` and `order_hold_s = inf` for a Realtime tunnel that must carry TCP at full speed.

- **Realtime delivers a little less of a stream than v0.2.0** (0.3, accepted by the owner 2027-01-02). In the 2 h soak, 99.43 % of a 600 packets/s UDP stream arrived against v0.2.0's 99.80 % (99.99 % against 100.00 % outside fault windows), because the delivery price gives up late resends (ADR-0099); in return its delay was p50 28 ms against 89 (docs/results/soak-0-3-resoak.md). Up to 18 % of packets arrive out of order, by design (H = 0, ADR-0097).

- **Realtime memory settles higher than v0.2.0 after outages** (0.3, accepted by the owner 2027-01-02). In the 2 h soak the Realtime server settled at 38.3 MiB against 23.5 and client#2 at 28.9 against 20.8; it rose in steps at three of five single-path outages and stayed flat after the last fault (docs/results/soak-0-3-resoak.md). Auto settled at or below v0.2.0 (server 24.0 against 25.0). The leak test on the first soak's binary read both-path outages as bounded (plateau 20.9 MiB with a content stream, 15.4 without, flat after the last fault). A leak schedule with single-path outages at Realtime was not run, so whether the Realtime level stops rising with more outages is not shown.

- **Without `--rate-limit`, Auto on fast links trades delay for speed** (0.3). The Linux tunnel now reads and writes its device on dedicated threads, so it no longer drops the inner flow's packets on its way in. On 100+50 Mbit/s links an Auto download runs about 23 % faster, but with no rate set the extra traffic waits in the link queue and the mean delay of a UDP stream next to the download rises about 2.4x (docs/results/tdrain-vm.md). With `--rate-limit` (0.95 of the measured speed) delay is unchanged and the download is faster (Auto +9 %, Bulk +32 %). Set `--rate-limit`; an automatic entrance rate does not exist yet.

- **Without `--rate-limit`, a Realtime stream beside a download on fast links has more delay than on v0.2.0** (0.3, accepted by the owner 2026-12-30: 0.3's Realtime is judged with a rate set). On 100+50 Mbit/s links a UDP stream beside a download reads about 50 ms mean delay against v0.2.0's 35 ms (docs/results/ladder.md: v0.2.0 34.65 ms, main 46.36 ms, main with diagnostics off 57.64 ms; n = 8). The faster device drain carries more of the download into the link queue. With the rate set, main reads 22.9 ms against v0.2.0's 35.6 ms, but the download then ran at about 20 Mbit/s against 56 without a rate (the entrance held it near 20 Mbit/s whatever the limit; docs/results/ladder.md). Set `--rate-limit` for a Realtime call beside a download.

- **Realtime on one path without `--rate-limit` can read about twice v0.2.0's delay** (0.3, reported by the whole-design proof, not gated). In the proof's single-path Realtime cell without a rate (n = 6), mean delay was +0.77 and ping +0.56 in ln units against v0.2.0 (about 2.2x and 1.8x), and the utility score was 38.7 nats lower, with wide bands (docs/results/triangle-proof.md, cell RT-1p). The registered prediction (same as v0.2.0) failed; the cause is not yet measured. Set `--rate-limit` or use two paths. `rate-defect-one-path-delay`

## Scope limits

- **One congestion controller.** `bbr_rs` with the hand-off gate is the only machine;
  quinn's BBR, NewReno and Cubic are no longer selectable and a set `RWM_QUIC_CC` or
  `RWM_HOFF_GATE` is ignored (ADR-0091). The gate's recorded Realtime goodput trade
  against the pre-0.1 stack (ADR-0086) applies to every build. `cc-defect-gate-spare-turn-size`
- **Up to two paths.** More than two were never measured. `store-pool-n3`
- **δ between the presets is experimental.** The delay dial is set by `protocol_hint`.
  `RWM_DELTA` (an environment variable, set at both ends) overrides it and is the one
  declared dial still read from the environment, but it moves only the laws that price δ
  directly: the sites that still select on the hint (the pinned hint
  deny-list) follow `protocol_hint`, so an off-preset δ does not move them yet.
  There is no config key or flag for it in 0.1. `rate-hint-inventory`
- **The same build at both ends.** The wire version (14) is checked at handshake;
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
- **The server's first accept is serial.** A stalled candidate (an abandoned attempt whose close was lost) can hold the next attempt's accept, up to the 5 s QUIC handshake deadline, past the client's release on a lossy restore (ADR-0089; a follow-up runs it on the rejoin candidate set).
- **A lost PSK reply ends in a supersede.** The server stamps leg 0 and holds the token, the client never adopts it; its attempt ends at the idle timeout and its next proof supersedes the server's own session, which restarts for it (same on main; ADR-0089).
- **Run for 4 h, not longer.** The 0.3 soak of the real kernel tunnel (VM, netem,
  outages and a client restart) ran two 2 h legs, Auto and Realtime: no crash,
  all 1 433 short transfers completed, file descriptors flat, memory flat after
  the last fault. Memory rises in steps at outages (most at Realtime, see above);
  a run longer than 2 h per leg has not been done. `rel-soak`
- **Measured on an emulated link only.** All results are netem on one VM; there
  is no real-network run.
- **Windows is not supported in 0.1** until a recorded tunnel run shows it
  works. `rel-0-1-scope`

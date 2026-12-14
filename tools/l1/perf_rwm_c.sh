#!/bin/bash
# Run under sudo: resolve $HOME to the invoking user's home, not root's, so paths and the tree lock match.
HOME="$(getent passwd "${SUDO_USER:-$(id -un)}" | cut -d: -f6)"
# `raptorpath perf` (rp-native objects) over the reliable sliding-window
# pipeline, single, dual or quad path, with an optional out-of-order object
# delivery toggle (the H->inf corner, paper §4.11).
#
#   sudo bash perf_rwm_c.sh <scenA> <scenB> <hint> <bytes> <runs> <dual|single|quad> [T]
#
#   env RWM_OOO=1     -> add --window-out-of-order (H->inf, decode-on-total)
#   env RWM_EXTRA=".." -> extra CLI args appended to server+client (raise-r arm)
#   env RWM_PLACE_T=.. -> placement-temperature override (via 7th arg too)
#   env RWM_C_PIPELINE=window (the only value) -> `block` is refused: the
#                        block pipeline was deleted (ADR-0069, executed)
#   env RWM_C_RELIABLE=0 -> no --window-reliable (the evicting seat, rho < 1; needs RWM_GEN=0)
#
#   C7 = c2 c2   C8 = c2 c3
#
# Quad mode runs four veth legs via topo_quad.sh; the two scenario arguments
# are the two leg classes, each used for two legs: `<scenA> <scenA> <scenB>
# <scenB>`. So
#
#   C9  = c2 c2 ... quad   ->  c2 c2 c2 c2   the symmetric quad
#   C9H = c2 c3 ... quad   ->  c2 c2 c3 c3   the heterogeneous quad
#
# Only 2 + 2 geometries are expressible here; four distinct classes or a
# 3 + 1 split would need another positional argument (topo_quad.sh itself
# takes four independent scenarios).
set -uo pipefail
cd "$(dirname "$0")"
source ./lib.sh
# The abort-cause witness. Recorders only: every capture below preserves the
# exit code it observed and changes no control flow. See abort_witness.sh for
# why "no [GATES] on either endpoint" narrows the cause to the four
# pre-transfer steps instrumented here.
source ./abort_witness.sh
# The binary is overridable so a battery can run a second binary as a baseline
# arm; `$BIN` is echoed into the witness to prove which binary an invocation
# ran.
BIN="${RWM_BIN:-$HOME/raptorpath/target/release/raptorpath}"
SCENA="${1:?scenA}"; SCENB="${2:?scenB}"; HINT="${3:-bulk}"
BYTES="${4:-1800000}"; RUNS="${5:-10}"; MODE="${6:-dual}"; PLACE_T="${7:-}"

# Gate forwarding: one shared list in lib.sh, so every set RWM_* gate reaches
# both endpoints explicitly (docs/measurement-discipline.md rule 15).
TENV="$(rwm_forward_env)"
[[ -n "$PLACE_T" ]] && TENV="$TENV RWM_PLACE_T=$PLACE_T"

# Name collision: the binary reads RWM_GEN as the generation size G (gates.rs,
# default 384, `.max(1)`), while this harness uses it as the on/off gate for
# --window-generation-coding: RWM_GEN=0 -> plain window control, unset/1 ->
# generation on at the binary's default G.
#
# The sentinels 0 and 1 must not reach the binary (=1 would set a 1-symbol
# generation). The binary inherits this script's whole environment, so the
# only way to withhold a var is to `unset` it here; a real generation size
# (>=2) is forwarded normally by rwm_forward_env.
GEN_GATE="${RWM_GEN:-1}"
if [[ "${RWM_GEN:-}" == "0" || "${RWM_GEN:-}" == "1" ]]; then
    unset RWM_GEN
    TENV="$(rwm_forward_env)"
    [[ -n "$PLACE_T" ]] && TENV="$TENV RWM_PLACE_T=$PLACE_T"
fi

OOO_FLAG=""
[[ "${RWM_OOO:-0}" == "1" ]] && OOO_FLAG="--window-out-of-order"
EXTRA="${RWM_EXTRA:-}"

# Generation defaults on here. The coded/generation pipeline is enabled only by
# the --window-generation-coding CLI flag (net/mod.rs gates window_generation on
#   window_reliable && (window_generation_coding || window_systematic_repair));
# RWM_GEN_R/RWM_RATE_SAMPLE only configure it. Set RWM_GEN=0 for the
# plain-window control. --window-reliable is kept (generation requires it).
GEN_FLAG="--window-generation-coding"
# GEN_GATE, not RWM_GEN: the sentinel branch above `unset`s RWM_GEN so it cannot
# reach the binary as a 1-symbol generation size, so the GATE meaning must be
# read from the saved copy.
[[ "$GEN_GATE" == "0" ]] && GEN_FLAG=""

# The pipeline arm. Not named RWM_PIPELINE: that is an engine gate and the
# binary inherits this script's environment. The block pipeline is deleted
# (ADR-0069, executed); its re-test is done and lives in history, so `block`
# is refused rather than silently run as the window. `window` passes
# --window-reliable (ρ = 1, the Bulk/Auto default — explicit so the Realtime
# hint is retain-until-acked here too). Echoed on the `--- RWM-C perf` line.
PIPELINE="${RWM_C_PIPELINE:-window}"
case "$PIPELINE" in
    window) WR_FLAG="--window-reliable" ;;
    block)
        echo "RWM_C_PIPELINE=block: the block pipeline was deleted (ADR-0069, executed); there is no block arm to run" >&2
        exit 2
        ;;
    *) echo "unknown RWM_C_PIPELINE '$PIPELINE' (want window)" >&2; exit 2 ;;
esac
# RWM_C_RELIABLE=0 (plan 59, the evicting seat; harness-only, the engine never reads it): drop --window-reliable, so the Realtime hint keeps its EVICT preset (rho < 1) and the
# unified shed law arms. Generation coding presupposes retention (config.rs bails), so it is refused here rather than left to the engine; run with RWM_GEN=0.
RELIABLE="${RWM_C_RELIABLE:-1}"
case "$RELIABLE" in
    1) ;;
    0)
        [[ -z "$GEN_FLAG" ]] || { echo "RWM_C_RELIABLE=0 needs RWM_GEN=0 (generation coding requires retain-until-acked retention)" >&2; exit 2; }
        WR_FLAG=""
        ;;
    *) echo "unknown RWM_C_RELIABLE '$RELIABLE' (want 0 or 1)" >&2; exit 2 ;;
esac
# Force the cumulative coded-emission counter on so the sanity guard (below)
# can assert cod>0 on the sender.  RWM_PFRAC makes run_window_sender print
# "[PFRAC] ... total_coded=N ..." every 500 ms (generation-gated, cheap).
if [[ -n "$GEN_FLAG" && -z "${RWM_PFRAC:-}" ]]; then
    TENV="$TENV RWM_PFRAC=1"
fi
# The recorded proof of what reached both endpoints' command lines (RWM_PLACE_T has no engine echo): the final TENV, one line.
echo "[FWDENV] $TENV"

# The device lists this invocation's topology owns. Set with the mode, read by
# the qdisc captures at the bottom — one definition, so a capture cannot keep
# reading two legs after the topology grows to four.
case "$MODE" in
    quad)   CLI_LEGS=(cli0 cli1 cli2 cli3); SRV_LEGS=(srv0 srv1 srv2 srv3) ;;
    dual)   CLI_LEGS=(cli0 cli1);           SRV_LEGS=(srv0 srv1) ;;
    single) CLI_LEGS=(cli0);                SRV_LEGS=(srv0) ;;
    *) echo "unknown mode '$MODE' (want single|dual|quad)" >&2; exit 2 ;;
esac
TOPO=./topo_dual.sh
[[ "$MODE" == "quad" ]] && TOPO=./topo_quad.sh

TCPD_PIDS=()   # capture PIDs (RWM_PCAP_DIR; empty otherwise)
cleanup() {
    # A capture still running (early exit) is stopped by PID, never by pattern.
    for _tp in "${TCPD_PIDS[@]}"; do kill -TERM "$_tp" 2>/dev/null || true; done
    [[ -n "${WIRE_PID:-}" ]] && { kill -TERM "$WIRE_PID" 2>/dev/null || true; }      # the windowed-truth sampler (an early exit must not leave it reading a namespace the teardown below deletes)
    # TERM + 3 s grace + KILL (lib.sh): the receiver's `final=1` exit flush
    # rides on the graceful path, and the server log is read AFTER this.
    stop_raptorpath
    # BOTH topologies are torn down regardless of this invocation's mode: they
    # share the rp-cli/rp-srv namespaces, so a quad left behind by a crashed
    # run would otherwise be inherited by the next dual run as a four-legged
    # cell wearing a two-legged cell's name. `down` is idempotent and deletes
    # the namespaces, so the second call is a no-op.
    bash ./topo_dual.sh down >/dev/null 2>&1 || true
    bash ./topo_quad.sh down >/dev/null 2>&1 || true
}
trap cleanup EXIT
# Arm the witness before the first thing that can fail — `cleanup` itself,
# whose `pkill` opens the SIGTERM race the `BUSY` pre-check below can lose.
aw_begin "perf_rwm_c $SCENA/$SCENB/$MODE $BYTES"
aw_kv bin "$BIN"
cleanup
# The teardown race, measured on every invocation (not only on aborts, so the
# column has a control). `cleanup` has just sent SIGTERM; the `pgrep` below
# aborts the invocation if anything is still alive. SIGTERM is not synchronous
# and shutdown duration differs per arm. The probe is instantaneous by
# construction: a witness that slept here would lower the abort rate it exists
# to explain.
aw_drain_probe
# The tc capture below writes a FIXED path, so a run that aborts before
# reaching it would leave the PREVIOUS invocation's counters there for the
# caller to copy under this cell's name. Silently attributing one cell's
# wire truth to another is worse than having no capture, so clear it first:
# an absent file is then an unambiguous "this invocation produced none".
rm -f /tmp/rwm-q.txt

if pgrep -x raptorpath >/dev/null 2>&1; then
    echo "BUSY: raptorpath already running -- aborting" >&2
    # The first of the four pre-transfer abort causes, and the only one that
    # produces no log file on either endpoint. Recorded after the decision.
    aw_cause busy_precheck "pgrep hit after cleanup's SIGTERM"
    aw_state busy
    aw_drain_watch
    exit 3
fi

# The witness records `topo*.sh up`'s exit code and stderr; control flow does
# not depend on it (`aw_step` re-returns the code and nothing here reads it),
# so the witness explains the abort class without moving it.
#
# SEED is a per-leg spec (see lib.sh): a bare `42` derives 42/1042/2042/3042
# and gives every leg its own netem realization. It is passed through verbatim
# so a caller can still pin the legs equal (`SEED=42,42`).
if [[ "$MODE" == "quad" ]]; then
    aw_step topo_up bash "$TOPO" up "$SCENA" "$SCENA" "$SCENB" "$SCENB" \
        --seed "${SEED:-42}"
else
    aw_step topo_up bash "$TOPO" up "$SCENA" "$SCENB" --seed "${SEED:-42}"
fi
aw_state post_topo
# Status 62: the LIVE qdisc of the first data leg and its ACK leg, read right after the topology is up (pre) and again before the teardown (post) and printed as `[NETEM] tag= leg=cli|srv dev= qdisc: <tc qdisc show>`
# (RWM_NETEM_WITNESS=1, set by the 62 battery only). The battery reads them (plan62.py netem) and stops the launch on a jitter term: nothing here decides. `|| true`: this script runs under `set -e`.
netem_witness() { # tag
    local c s
    c="$(ip netns exec "$NS_CLI" tc qdisc show dev "${CLI_LEGS[0]}" 2>&1 | tr '\n' ' ' || true)"
    s="$(ip netns exec "$NS_SRV" tc qdisc show dev "${SRV_LEGS[0]}" 2>&1 | tr '\n' ' ' || true)"
    echo "[NETEM] tag=$1 leg=cli dev=${CLI_LEGS[0]} qdisc: $c"
    echo "[NETEM] tag=$1 leg=srv dev=${SRV_LEGS[0]} qdisc: $s"
}
if [ "${RWM_NETEM_WITNESS:-0}" = 1 ]; then netem_witness pre; fi
# The receiver netns's kernel UDP receive-buffer drops, baselined before the
# server starts: the one local-loss term no engine token counts (read again
# at run end for the `[TRUTH]` lines' `rcvbuf_drops=`).
RCVBUF0=$(udp_snmp_field "$NS_SRV" RcvbufErrors)

# Bind/peer lists are built from the leg list, not written out per mode: the
# addressing stride is 10.(77+i).0.x, so the address set and the device set
# cannot drift apart when a leg is added.
SRV_BIND=""; PEERS=""; CLI_BIND=""
for ((li = 0; li < ${#CLI_LEGS[@]}; li++)); do
    SRV_BIND="${SRV_BIND}${SRV_BIND:+,}10.$((77 + li)).0.2:7000"
    CLI_BIND="${CLI_BIND}${CLI_BIND:+,}10.$((77 + li)).0.1:0"
done
PEERS="$SRV_BIND"

# Log sources: the --server is the perf receiver of the bulk transfer (its
# reverse sender loop places almost no source or coded symbols, so its
# sender-side counters are meaningless) -> /tmp/rwm-s.log. The --client is the
# bulk sender; the per-path anchor, pacer, depth budget and coded-emission
# counters live there -> /tmp/rwm-c.log. Sender-side DIAG (btlbw, dbud, cod,
# eff_pace, ANCHOR ...) must be scraped from /tmp/rwm-c.log.
# ADR-0088: the isolated namespace pair runs without a pre-shared key. A binary
# from before the key has no --insecure flag (and needs none).
# `grep -c ... || true`, not `grep -q`: under pipefail an early-exiting grep fails the pipe.
AUTH_FLAG=""
[ "$("$BIN" perf --help 2>/dev/null | grep -c -- '--insecure' || true)" -gt 0 ] && AUTH_FLAG="--insecure" || true
ip netns exec "$NS_SRV" env $TENV "$BIN" perf --server $AUTH_FLAG --bind "$SRV_BIND" \
    $WR_FLAG $GEN_FLAG $OOO_FLAG $EXTRA --protocol-hint "$HINT" >/tmp/rwm-s.log 2>&1 &
SRV_PID=$!
aw_kv srv_pid "$SRV_PID"

SRV_WAITS=0
SRV_BOUND=0
for _ in $(seq 1 20); do
    # `grep -c`, not `grep -q`: under pipefail an early-exiting `grep -q` can
    # SIGPIPE `ss`, and the failed pipeline would read a BOUND server as unbound.
    if [ "$(ip netns exec "$NS_SRV" ss -uln 2>/dev/null | grep -c ':7000')" -gt 0 ]; then SRV_BOUND=1; break; fi
    SRV_WAITS=$((SRV_WAITS + 1))
    sleep 0.3
done
# The second pre-transfer cause. The loop above falls through after 6 s.
# `srv_bound=0` with an empty server log is "the process never started"
# (`ip netns exec` failed, or the binary died before `net::run_impl`'s
# `[GATES]` echo); `srv_bound=0` with a populated log is a bind failure the
# log itself explains.
aw_kv srv_bound "$SRV_BOUND"
aw_kv srv_waits "$SRV_WAITS"
kill -0 "$SRV_PID" 2>/dev/null && aw_kv srv_alive 1 || aw_kv srv_alive 0
if [ "$SRV_BOUND" -eq 0 ]; then
    aw_cause srv_bind "no :7000 in $SRV_WAITS x 0.3 s"
    aw_logs srv_bind
    aw_state srv_bind
fi

# Opt-in receiver-side capture (status §36): one UNFILTERED tcpdump per data leg in the server netns, on
# the receiver device, inbound only (-Q in): every skb that reaches the leg counts, of any protocol,
# because netem's rate server spaces them all. Netem sits on the client-side egress, so these stamps are
# taken right after its release. Stopped by PID, never pkill. Unset RWM_PCAP_DIR = nothing below runs.
#   RWM_PCAP_DIAG=1 (diagnostic row, status §36 amendment 5) adds a tap on each client device (-Q out,
#   c<i>.pcap) and raw counter snapshots (ip -s link, softnet_stat) at the window's start and stop.
# Counter snapshots bracket the capture window; the witnesses compare deltas over it:
#   [SNAP] tag=start|stop leg=<i> dev=<cliN> qdisc: <tc -s qdisc text>  filter: <tc -s filter egress text>
PCAP_DIR="${RWM_PCAP_DIR:-}"
unset RWM_PCAP_DIR
PCAP_DIAG="${RWM_PCAP_DIAG:-0}"
unset RWM_PCAP_DIAG
pcap_snap() { # tag
    local tag="$1" li dev q e
    for ((li = 0; li < ${#CLI_LEGS[@]}; li++)); do
        dev="${CLI_LEGS[$li]}"
        q=$(qdisc_stats_netem "$NS_CLI" "$dev" | tr '\n' ' ')
        e=$(ip netns exec "$NS_CLI" tc -s filter show dev "$dev" egress 2>/dev/null | tr '\n' ' ')
        echo "[SNAP] tag=$tag leg=$li dev=$dev qdisc: $q filter: $e"
        if [[ "$PCAP_DIAG" == "1" ]]; then
            { ip netns exec "$NS_CLI" ip -s link show dev "$dev"; ip netns exec "$NS_SRV" ip -s link show dev "${SRV_LEGS[$li]}"; } \
                > "$PCAP_DIR/ipl.$tag.$li.txt" 2>&1
        fi
    done
    [[ "$PCAP_DIAG" == "1" ]] && cat /proc/net/softnet_stat > "$PCAP_DIR/softnet.$tag.txt" 2>/dev/null
    return 0
}
if [[ -n "$PCAP_DIR" ]]; then
    command -v tcpdump >/dev/null 2>&1 || { echo "RWM_PCAP_DIR set but tcpdump is missing" >&2; exit 2; }
    mkdir -p "$PCAP_DIR" || exit 2
    for ((li = 0; li < ${#SRV_LEGS[@]}; li++)); do
        ip netns exec "$NS_SRV" tcpdump -Z root -i "${SRV_LEGS[$li]}" -Q in -s 64 --time-stamp-precision=nano -B 16384 \
            -w "$PCAP_DIR/p$li.pcap" 2>"$PCAP_DIR/p$li.err" &
        TCPD_PIDS+=("$!")
        if [[ "$PCAP_DIAG" == "1" ]]; then
            ip netns exec "$NS_CLI" tcpdump -Z root -i "${CLI_LEGS[$li]}" -Q out -s 64 --time-stamp-precision=nano -B 16384 \
                -w "$PCAP_DIR/c$li.pcap" 2>"$PCAP_DIR/c$li.err" &
            TCPD_PIDS+=("$!")
            # the pre-amendment-5 configuration (filtered, both directions), for the reconciliation
            ip netns exec "$NS_SRV" tcpdump -Z root -i "${SRV_LEGS[$li]}" -s 64 --time-stamp-precision=nano -B 16384 \
                -w "$PCAP_DIR/f$li.pcap" udp and src "10.$((77 + li)).0.1" 2>"$PCAP_DIR/f$li.err" &
            TCPD_PIDS+=("$!")
        fi
    done
    # Ready when each tcpdump says it is listening (bounded: 5 s).
    for _e in "$PCAP_DIR"/*.err; do
        for _w in $(seq 1 50); do
            grep -q "listening on" "$_e" 2>/dev/null && break
            sleep 0.1
        done
    done
    pcap_snap start
fi
sleep 1

echo "--- RWM-C perf pipeline=$PIPELINE mode=$MODE hint=$HINT A=$SCENA B=$SCENB ooo=${RWM_OOO:-0} extra='$EXTRA' T=${PLACE_T:-default} ($BYTES x $RUNS) rate=${RWM_PERF_RATE_MBIT:-unset} start=$(date +%T) reliable=$RELIABLE"
# CPU accounting: the client (bulk sender / encoder) is wrapped in
# /usr/bin/time -v; the server's (receiver / decoder)
# cumulative CPU is read from /proc/<pid>/stat right after the transfer, before
# teardown.  Reported as CPUCLI/CPUSRV seconds so utilization = cpu/elapsed.
rm -f /tmp/rwm-cli-time
# The loaded delivered-latency probe (RWM_LATPROBE=1), one per leg.
#
# The score for a latency control is what a *different* flow experiences while
# the bulk transfer runs. The engine's own `rtt=`/`rtp` gauges are the
# sender's estimate of its own path, produced by the code under test. An
# independent ICMP flow sharing the same shaped qdisc is delivered round-trip
# time, measured by the kernel, identical in both arms.
#
# The two gauges measure different quantities and may move in opposite
# directions (the engine can drain its own queue while pushing more bytes into
# the shaped one); both are recorded, never averaged:
#
#   `q_p50`  median(max(0, rtt - rtp)) computed by the code under test from the
#            sender's own estimate of its own path: self-reported standing
#            queue, not delivered latency.
#   `ping_*` delivered RTT for an unrelated flow, measured by the kernel,
#            through the whole shaped path — netem's fixed delay, its jitter,
#            its rate serialization, its queue, and our own bytes queued ahead
#            of the probe.
#
# Design constraints:
#   1. One probe per leg, count derived from `CLI_LEGS`, addresses from the
#      same 10.(77+i).0.2 stride the bind lists use. On asymmetric duals the
#      arms load the legs differently, so one leg's probe is not enough.
#   2. Reaped with SIGINT, not SIGTERM: `iputils` `ping` prints its
#      `N packets transmitted, M received` summary only from its SIGINT/SIGALRM
#      handler, and that summary is what the parsers read for loss.
#   3. Loss censors the tail downward: a lost probe never produces a `time=`
#      line, and netem drops in bursts in exactly the worst states, so a
#      percentile over the survivors is biased low. `latt_probe.py` prints the
#      censoring fraction beside every percentile.
#
# It must run here because the namespaces exist only for this script's
# lifetime. 20 probes/s per leg, backgrounded before the transfer starts and
# reaped after it ends; raw RTTs land in /tmp/rwm-ping-<i>.txt. Default off.
# /tmp/rwm-ping.txt is also written, as leg 0's file, for callers that parse
# that path.
#
# Cost: 20 pkt/s of 84 B is 13 kbit/s, 1.3e-4 of a 100 Mbit cell, present in
# every arm and on every leg.
PING_PIDS=()
PING_FILES=()
if [[ "${RWM_LATPROBE:-0}" != "0" ]]; then
    rm -f /tmp/rwm-ping.txt
    for ((li = 0; li < ${#CLI_LEGS[@]}; li++)); do
        PF="/tmp/rwm-ping-$li.txt"
        rm -f "$PF"
        # Not -q: the per-packet `time=<ms>` lines are the measurement; the
        # summary line only carries min/avg/max/mdev, and a tail percentile is
        # the whole point of a bufferbloat probe.
        ip netns exec "$NS_CLI" ping -i 0.05 -W 2 -D "10.$((77 + li)).0.2" > "$PF" 2>&1 &
        PP=$!
        PING_PIDS+=("$PP")
        PING_FILES+=("$PF")
        disown "$PP" 2>/dev/null || true
    done
fi
# Status section 46: the path-event injector (harness only). RWM_EVENT=<leg>:<delta_ms> steps that leg's one-way delay up at
# transfer start + RWM_EVENT_ONSET_S (default 5) and restores it RWM_EVENT_HOLD_S (default 2) later; RWM_EVENT_QDISC=1 also captures
# `tc -s qdisc show` around the event. Unset (every other plan): nothing runs and nothing is written.
EVT_PID=""
if [[ -n "${RWM_EVENT:-}" ]]; then
    rm -f /tmp/rwm-evt.txt /tmp/rwm-evtq.txt
    _evleg="${RWM_EVENT%%:*}"; _evdelta="${RWM_EVENT#*:}"
    _evscen="$SCENA"; [[ "$_evleg" == "1" ]] && _evscen="$SCENB"
    python3 ./event_inject.py --log /tmp/rwm-c.log --out /tmp/rwm-evt.txt --ns "$NS_CLI" --dev "cli${_evleg}" \
        --scenario "$_evscen" --seed "$(leg_seed "${SEED:-42}" "$_evleg")" --delta-ms "$_evdelta" \
        --onset-s "${RWM_EVENT_ONSET_S:-5}" --hold-s "${RWM_EVENT_HOLD_S:-2}" \
        ${RWM_EVENT_QDISC:+--qdisc-out /tmp/rwm-evtq.txt} > /tmp/rwm-evt.err 2>&1 &
    EVT_PID=$!
fi
# Off-bulk guard 6.1: the windowed-truth sampler (wire_sample.sh: read-only tc counters of the data legs, one WIRE line per leg every RWM_WIRE_SAMPLE_S seconds, default 0.5). Unset: nothing runs and nothing is written.
WIRE_PID=""
rm -f /tmp/rwm-wire.txt
if [[ "${RWM_WIRE_SAMPLE:-0}" != "0" ]]; then
    WIRE_TICK_LOG=/tmp/rwm-c.log bash ./wire_sample.sh "$NS_CLI" /tmp/rwm-wire.txt "${RWM_WIRE_SAMPLE_S:-0.5}" "${CLI_LEGS[@]}" > /tmp/rwm-wire.err 2>&1 &
    WIRE_PID=$!
fi
# BLACKOUT-BEGIN
# Leg-rejoin guard (docs/derivations/leg-rejoin-owner-loop.md 7.2; blackout_inject.py, topo_dual.sh blackout): RWM_BLACKOUT=<leg>:<dir>:<onset_s>:<dur_s>, dir = c2s | s2c | both,
# switches that leg's client egress (c2s) / server egress (s2c) to loss 100% at transfer start + onset_s for dur_s and restores it. The injector also stamps the server log's
# [DIAG] lines (the server has its own t axis). Unset (every other plan): nothing runs and nothing is written. Output /tmp/rwm-blk.txt (+ .err).
BLK_PID=""
if [[ -n "${RWM_BLACKOUT:-}" ]]; then
    rm -f /tmp/rwm-blk.txt /tmp/rwm-blk.err
    IFS=: read -r _blleg _bldir _blon _bldur <<< "$RWM_BLACKOUT"
    case "$_bldir" in c2s|s2c|both) ;; *) echo "RWM_BLACKOUT=$RWM_BLACKOUT: want <leg>:<c2s|s2c|both>:<onset_s>:<dur_s>" >&2; exit 2 ;; esac
    [[ "$_blleg" =~ ^[0-9]+$ && "$_blon" =~ ^[0-9.]+$ && "$_bldur" =~ ^[0-9.]+$ ]] || { echo "RWM_BLACKOUT=$RWM_BLACKOUT: leg, onset_s and dur_s must be numbers" >&2; exit 2; }
    _blscen="$SCENA"; [[ "$_blleg" == "1" ]] && _blscen="$SCENB"
    # session rejoin-5 only (loopdiag_rejoin.sh sets LD_NEIGH_PIN=1 for it, the battery hands it to the row): the leg's neighbour entries are made static and witnessed at the restore (blackout_inject.py --neigh-pin)
    _blneigh=""; [[ "${LD_NEIGH_PIN:-0}" == "1" ]] && _blneigh="--neigh-pin"
    # shellcheck disable=SC2086
    python3 ./blackout_inject.py --log /tmp/rwm-c.log --srv-log /tmp/rwm-s.log --out /tmp/rwm-blk.txt --ns-cli "$NS_CLI" --ns-srv "$NS_SRV" \
        --leg "$_blleg" --dir "$_bldir" --scenario "$_blscen" --seed "$(leg_seed "${SEED:-42}" "$_blleg")" \
        --onset-s "$_blon" --dur-s "$_bldur" --tail-s 2 $_blneigh > /tmp/rwm-blk.err 2>&1 &
    BLK_PID=$!
fi
# BLACKOUT-END
timeout 700 ip netns exec "$NS_CLI" /usr/bin/time -v -o /tmp/rwm-cli-time env $TENV "$BIN" perf --client $AUTH_FLAG \
    --peer "$PEERS" --bind "$CLI_BIND" \
    $WR_FLAG $GEN_FLAG $OOO_FLAG $EXTRA --protocol-hint "$HINT" \
    --bytes "$BYTES" --runs "$RUNS" 2>&1 | tee /tmp/rwm-c.log \
    | grep -E "summary|warmup|dnf|PFRAC" | tail -8
# The third pre-transfer cause. `PIPESTATUS[0]` is the client's own status
# (127 = `ip netns exec` could not exec at all, 124 = the 700 s `timeout`
# fired, anything else = the binary's exit); under `pipefail` a `grep` that
# matched nothing would otherwise look the same as a binary that never ran.
# The array must be copied on the first line after the pipeline — any other
# command in between overwrites it.
CLI_PIPE=("${PIPESTATUS[@]}")
CLI_RC="${CLI_PIPE[0]}"
if [[ -n "$WIRE_PID" ]]; then kill -TERM "$WIRE_PID" 2>/dev/null || true; wait "$WIRE_PID" 2>/dev/null || true; fi
if [[ -n "$EVT_PID" ]]; then
    # The injector ends itself a few seconds after the restore; a client that died early leaves it waiting, so stop it by PID.
    _w=0
    while kill -0 "$EVT_PID" 2>/dev/null && [[ "$_w" -lt 30 ]]; do sleep 0.1; _w=$((_w + 1)); done
    kill -TERM "$EVT_PID" 2>/dev/null || true
    wait "$EVT_PID" 2>/dev/null || true
fi
# BLACKOUT-STOP-BEGIN
if [[ -n "$BLK_PID" ]]; then
    # The injector ends itself after its tail; a client that died early leaves it waiting: stop it by PID (it restores a switched leg on the TERM).
    _w=0
    while kill -0 "$BLK_PID" 2>/dev/null && [[ "$_w" -lt 60 ]]; do sleep 0.1; _w=$((_w + 1)); done
    kill -TERM "$BLK_PID" 2>/dev/null || true
    wait "$BLK_PID" 2>/dev/null || true
fi
# BLACKOUT-STOP-END
CLI_ST=0
for _s in "${CLI_PIPE[@]}"; do [ "$_s" -ne 0 ] && CLI_ST="$_s"; done
[ "$CLI_ST" -ne 0 ] && echo "{\"dnf\":true,\"mode\":\"$MODE\"}"
# F2 witness (f2-framing-design section 8 step 9): the largest `undeliv=` on any [CTLD] line and the number of [UNFRAMABLE] lines over both logs, for l1common.f2_void / f2_counts.
# lib.sh turns `set -e` on in this script and `grep` exits 1 on no match, so every substitution here ends in `|| true` (a bare `grep -c` killed the script on plan 63's first rows: rc 1, VOID-RC on all of them).
_F2_TXT="$(sed 's/\x1b\[[0-9;]*m//g' /tmp/rwm-s.log /tmp/rwm-c.log 2>/dev/null || true)"
_F2_UND="$(printf '%s\n' "$_F2_TXT" | grep -a '\[CTLD\]' | grep -aoE 'undeliv=[0-9]+' | cut -d= -f2 | sort -n | tail -1 || true)"
_F2_UNF="$(printf '%s\n' "$_F2_TXT" | grep -ac '\[UNFRAMABLE\]' || true)"
echo "--- F2 undeliv=${_F2_UND:-0} unframable=${_F2_UNF:-0}"
# Stop the captures (SIGINT by PID, then wait) and print each one's counts as a parseable line:
#   [CAPTURE] leg=<i> dev=<dev> captured=<n> kdrop=<n>     (`-` when tcpdump printed no summary)
# SIGINT can be ignored by a `&` job without job control: bounded wait, then SIGTERM by PID.
if [[ "${#TCPD_PIDS[@]}" -gt 0 ]]; then
    # The client can exit while netem still holds a standing queue (limit 1000 skbs: ~0.6 s of a 100 Mbit
    # leg). Stopping the taps then loses the tail the qdisc counters still count. So wait until every client
    # device's qdisc backlog is 0 (bounded by RWM_PCAP_DRAIN_MAX_S, default 5; 0 = do not wait, which
    # reproduces the status 36 amendment 5 check row's 5 % gap), then snapshot the counters and stop the
    # taps: the window is [start snapshot, stop snapshot].
    _dmax=$(( ${RWM_PCAP_DRAIN_MAX_S:-5} * 10 ))
    for ((_w = 0; _w < _dmax; _w++)); do
        _bl=0
        for DEV in "${CLI_LEGS[@]}"; do
            [[ "$(qdisc_stats_netem "$NS_CLI" "$DEV" | grep -m1 -o 'backlog [0-9]*b [0-9]*p')" == 'backlog 0b 0p' ]] || _bl=1
        done
        [[ "$_bl" == 0 ]] && break
        sleep 0.1
    done
    sleep "${RWM_PCAP_SETTLE_S:-1.5}"   # partial AF_PACKET blocks retire on libpcap's 1 s timeout
    pcap_snap stop
    for _tp in "${TCPD_PIDS[@]}"; do kill -INT "$_tp" 2>/dev/null || true; done
    for _e in "$PCAP_DIR"/*.err; do
        for _w in $(seq 1 50); do
            grep -q "dropped by kernel" "$_e" 2>/dev/null && break
            sleep 0.1
        done
    done
    for _tp in "${TCPD_PIDS[@]}"; do
        kill -0 "$_tp" 2>/dev/null && kill -TERM "$_tp" 2>/dev/null
        wait "$_tp" 2>/dev/null || true
    done
    for _e in "$PCAP_DIR"/*.err; do
        _b=$(basename "$_e" .err)
        _cap=$(sed -n 's/^\([0-9]*\) packets captured.*/\1/p' "$_e" | tail -1)
        _kd=$(sed -n 's/^\([0-9]*\) packets dropped by kernel.*/\1/p' "$_e" | tail -1)
        case "$_b" in
            p*) echo "[CAPTURE] leg=${_b#p} dev=${SRV_LEGS[${_b#p}]} captured=${_cap:--} kdrop=${_kd:--}" ;;
            c*) echo "[CAPTURE-DIAG] tap=cli leg=${_b#c} dev=${CLI_LEGS[${_b#c}]} captured=${_cap:--} kdrop=${_kd:--}" ;;
            f*) echo "[CAPTURE-DIAG] tap=filtered leg=${_b#f} dev=${SRV_LEGS[${_b#f}]} captured=${_cap:--} kdrop=${_kd:--}" ;;
        esac
    done
    TCPD_PIDS=()   # reaped: cleanup must not signal a recycled PID
fi
# Recorded on every invocation, so it is a column with a control and not only
# an abort field.
aw_kv cli_rc "$CLI_RC"
aw_kv cli_pipe "${CLI_PIPE[*]}"
# Reap the loaded-latency probes before the qdisc counters below, so their own
# packets are inside the tc totals every arm is measured on. All legs are
# reaped before any counter is read, for the same reason.
#
# `-INT`, not the default SIGTERM: `iputils` `ping` installs its `sigexit`
# statistics handler on SIGINT and SIGALRM only, so a SIGTERM'd probe dies
# without the `N packets transmitted, M received` line — the only count that
# includes probes lost after the last reply.
if [[ "${#PING_PIDS[@]}" -gt 0 ]]; then
    # SIGINT to every leg first, so all the probes stop at the same moment and
    # none of them keeps sending while another leg's summary is being waited on
    # — their packets would land in the tc counters unevenly across legs.
    for _pp in "${PING_PIDS[@]}"; do
        kill -INT "$_pp" 2>/dev/null || true
    done
    # The summary is written by the handler, so the file is not complete the
    # instant the signal is delivered: poll for it, with a hard bound.
    #
    # Fallback: a shell sets SIGINT to SIG_IGN for `&` jobs when job control is
    # off, and a program using the `if (signal(...) != SIG_IGN)` idiom would
    # never install its handler. SIGALRM is not subject to that rule and
    # `sigexit` handles it too. So: INT, then ALRM if no summary appeared, then
    # TERM to guarantee the process is gone. Worst case ~2 s per leg after the
    # transfer; zero in the healthy case.
    _pi=0
    for _pf in "${PING_FILES[@]}"; do
        for _w in 1 2 3 4 5 6 7 8 9 10; do
            grep -q "packets transmitted" "$_pf" 2>/dev/null && break
            sleep 0.1
        done
        if ! grep -q "packets transmitted" "$_pf" 2>/dev/null; then
            kill -ALRM "${PING_PIDS[$_pi]}" 2>/dev/null || true
            for _w in 1 2 3 4 5 6 7 8 9 10; do
                grep -q "packets transmitted" "$_pf" 2>/dev/null && break
                sleep 0.1
            done
        fi
        kill -TERM "${PING_PIDS[$_pi]}" 2>/dev/null || true
        _pi=$((_pi + 1))
    done
    # Belt-and-braces for a probe whose pid was lost; the pattern matches every
    # leg, so no probe keeps sending into the next arm's tc counters.
    pkill -f "ping -i 0.05 -W 2 -D 10\.[0-9]*\.0\.2" 2>/dev/null || true
    # The readout: one line per leg, every percentile carrying its censoring
    # fraction and its scoreability.
    python3 ./latt_probe.py "${PING_FILES[@]}" 2>/dev/null | sed 's/^/    /' || true
    echo "    LATPROBE: ${#PING_FILES[@]} leg(s) $(for _pf in "${PING_FILES[@]}"; do printf '%s=%s ' "$_pf" "$(grep -c 'time=' "$_pf" 2>/dev/null || echo 0)"; done)replies"
    # /tmp/rwm-ping.txt is leg 0's file, written last as a copy, for callers
    # that parse that path.
    cp "${PING_FILES[0]}" /tmp/rwm-ping.txt 2>/dev/null || true
fi
SRV_TICKS=0
for P in $(pgrep -x raptorpath); do
    T=$(awk '{print $14+$15}' /proc/$P/stat 2>/dev/null || echo 0)
    SRV_TICKS=$((SRV_TICKS + T))
done
HZ=$(getconf CLK_TCK)
CLI_U=$(grep -oP 'User time \(seconds\): \K[0-9.]+' /tmp/rwm-cli-time 2>/dev/null || echo 0)
CLI_S=$(grep -oP 'System time \(seconds\): \K[0-9.]+' /tmp/rwm-cli-time 2>/dev/null || echo 0)
echo "    CPU: CPUSRV=$(awk "BEGIN{printf \"%.2f\", $SRV_TICKS/$HZ}")s CPUCLI=$(awk "BEGIN{printf \"%.2f\", $CLI_U+$CLI_S}")s (srv=decoder cli=sender; whole-invocation incl warmup)"
# The runtime-observability summary of the transfer window (src/runtime_obs.rs;
# threading redesign P0): each endpoint's `[THR] sum phase=xfer` and
# `[LAG] phase=xfer` lines, so the driver output and every ledger built from
# it carry them. The per-worker / per-thread tables stay in the endpoint
# logs (/tmp/rwm-c.log, /tmp/rwm-s.log), which the batteries copy. A binary
# without the instrument prints nothing here.
for _lg in /tmp/rwm-c.log /tmp/rwm-s.log; do
    sed 's/\x1b\[[0-9;]*m//g' "$_lg" 2>/dev/null \
        | grep -aE '\[THR\] sum phase=xfer|\[LAG\] phase=xfer' | sed 's/^/    /' || true
done
echo "    done $(date +%T)"
echo "--- server log tail:"; sed 's/\x1b\[[0-9;]*m//g' /tmp/rwm-s.log | tail -3
if [ "${RWM_NETEM_WITNESS:-0}" = 1 ]; then netem_witness post; fi

# netem's qdisc counters before teardown: bytes/pkts that passed netem per
# direction plus its drops. Read-only; whole-invocation totals (warm-up object
# is 64 B, negligible). cli*=data direction, srv*=acks.
#
# These are NOT loss truth. `Sent … pkt` counts datagrams (GSO segments) but
# `dropped` counts skbs, each of which may carry several datagrams, so
# `dropped / Sent` understates datagram loss by the GSO factor. The truth is
# the `[TRUTH]` lines below. `qdisc_stats_netem` leaves out the truth
# counter's clsact block so these lines read exactly as before it existed.
for DEV in "${CLI_LEGS[@]}"; do
    ST=$(qdisc_stats_netem "$NS_CLI" "$DEV" | tr '\n' ' ') \
        && [[ -n "$ST" ]] && echo "    QDISC $DEV: $ST"
done
for DEV in "${SRV_LEGS[@]}"; do
    ST=$(qdisc_stats_netem "$NS_SRV" "$DEV" | tr '\n' ' ') \
        && [[ -n "$ST" ]] && echo "    QDISC $DEV: $ST"
done

# Loss truth, per datagram, per data-direction leg (lib.sh `truth_line`): the
# egress counter the topology installed ahead of netem, against what netem
# passed. `leg=<i>` is the CLI_LEGS index, i.e. the engine's `p<i>` (the bind
# list is built in the same order). `gso` = egress datagrams per skb, the
# factor by which netem's own `dropped` understates datagram loss.
# `rcvbuf_drops` is the receiver netns's RcvbufErrors delta over the run
# (per netns, not per leg): datagrams the kernel dropped after the wire.
RCVBUF1=$(udp_snmp_field "$NS_SRV" RcvbufErrors)
RCVBUF_D="-"
[[ -n "${RCVBUF0:-}" && -n "$RCVBUF1" ]] && RCVBUF_D=$((RCVBUF1 - RCVBUF0))
TRUTH_LINES=""
for ((li = 0; li < ${#CLI_LEGS[@]}; li++)); do
    TL=$(truth_line "$NS_CLI" "${CLI_LEGS[$li]}" "$li" "$RCVBUF_D")
    TRUTH_LINES="${TRUTH_LINES}${TL}"$'\n'
    echo "    $TL"
done

# tc counters on every cell, in sectioned form, so the shaped link's
# utilisation is readable for every run.
#
# The capture must happen inside this script: `trap cleanup EXIT` destroys both
# namespaces the instant this process returns. So write to a fixed path and let
# the caller copy it under its own rep-unique name.
#
# Banner names match `adv_cells.sh counters` so one parser reads both. The
# banner is `== CLI<n>`/`== SRV<n>`, one per leg (up to four with the quad);
# readers match the device as `(CLI\d|SRV\d)`.
{
    for DEV in "${CLI_LEGS[@]}"; do
        ip netns exec "$NS_CLI" ip link show "$DEV" >/dev/null 2>&1 || continue
        echo "== ${DEV^^} (data-dir egress: netem or tbf+netem bottleneck)"
        qdisc_stats_netem "$NS_CLI" "$DEV" || true
    done
    for DEV in "${SRV_LEGS[@]}"; do
        ip netns exec "$NS_SRV" ip link show "$DEV" >/dev/null 2>&1 || continue
        echo "== ${DEV^^} (ack-dir egress)"
        qdisc_stats_netem "$NS_SRV" "$DEV" || true
    done
    echo "== SRV0-INGRESS (policer, when present)"
    ip netns exec "$NS_SRV" tc -s filter show dev srv0 parent ffff: 2>/dev/null || true
    # Wall duration of the shaped window, so utilisation is computable from
    # this file ALONE rather than joined against a RUNTIME line elsewhere.
    echo "== INVOCATION_S ${SECONDS}"
    # The per-datagram loss truth: the same `[TRUTH]` lines printed above (one
    # read of the counters), so a battery's copied `-q.txt` carries them.
    echo "== TRUTH (per-datagram loss per data leg; lib.sh truth_line)"
    printf '%s' "$TRUTH_LINES"
} > /tmp/rwm-q.txt 2>/dev/null || true
echo "    QCAP: /tmp/rwm-q.txt $(wc -l < /tmp/rwm-q.txt 2>/dev/null || echo 0) lines"

# The witness's closing read must happen here: `trap cleanup EXIT` destroys
# both namespaces the instant this process returns, so a caller has no way left
# to ask what the netns/interface/socket state was.
#
# The residual cause `no_gates_unknown` is not a synonym for the abort: it
# records that all four instrumented steps reported success and the engine
# still never echoed, i.e. none of the four hypotheses explains that run.
aw_logs final
# `grep -c` prints `0` and exits 1 on no match, so the idiom must be `|| true`
# and never `|| echo 0` — the latter yields the two-word string `0 0` and turns
# the test below into a shell error.
GC=$(grep -c '\[GATES\]' /tmp/rwm-c.log 2>/dev/null || true); GC="${GC:-0}"
GS=$(grep -c '\[GATES\]' /tmp/rwm-s.log 2>/dev/null || true); GS="${GS:-0}"
aw_kv gates_cli "$GC"
aw_kv gates_srv "$GS"
if [ "$GC" -eq 0 ] && [ "$GS" -eq 0 ]; then
    aw_cause no_gates_unknown "all instrumented steps reported OK; cli_rc=$CLI_RC srv_bound=$SRV_BOUND"
    aw_state no_gates
fi
aw_kv aw_finished "$(date -u +%FT%TZ)"

# --- Sanity guard ----------------------------------------------------------------
# A measurement where the mechanism under test did not run must fail loudly
# (docs/measurement-discipline.md rule 1). When generation is requested
# (GEN_FLAG set, i.e. RWM_GEN!=0), assert that coded symbols flowed on the
# sender — the --client, /tmp/rwm-c.log, not the receiver's /tmp/rwm-s.log.
# Coded count = max total_coded over the run's [PFRAC] lines.
if [[ -n "$GEN_FLAG" ]]; then
    CODED=$(sed 's/\x1b\[[0-9;]*m//g' /tmp/rwm-c.log 2>/dev/null \
        | grep -oE 'total_coded=[0-9]+' | grep -oE '[0-9]+' | sort -n | tail -1)
    CODED="${CODED:-0}"
    if [[ "$CODED" -le 0 ]]; then
        aw_cause guard_cod0 "generation requested, total_coded=0 on the sender"
        echo "FATAL: generation requested but cod=0 (mechanism inert) -- NO coded symbols flowed on the sender (/tmp/rwm-c.log). The measured binary ran the coded path DEAD; the numbers above are INVALID. Check that --window-generation-coding is on the wire and RWM_GEN!=0." >&2
        exit 7
    fi
    echo "    GUARD OK: generation ACTIVE on the sender (total_coded=$CODED coded symbols flowed)"
fi

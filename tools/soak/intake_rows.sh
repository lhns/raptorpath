#!/bin/bash
# Intake rows: what the TUN intake's sojourn is under a known load (the [INTAKE] gauge, RWM_DIAG=1).
# Gauge rows only: they measure a binary, they change nothing. Roadmap rel-law-intake-delta-seat.
#
#   sudo bash tools/soak/intake_rows.sh --bin target/release/raptorpath [--rows S1,U1,U2,D4,O1,R1]
#                                       [--duration 120] [--out DIR] [--cake F [--cake-opts "besteffort flows"]]
#                                       [--rate-limit MBIT[,MBIT]] [--p0-rate R] [--p1-rate R] [--p0-delay D] [--p1-delay D]
#                                       [--p0-loss L] [--p1-loss L] [--hint auto|bulk|realtime] [--diag 0|1] [--seat 0|1]
#                                       [--content-udp PPS [--content-size BYTES]] [--rburst 0|1] [--config FILE]
#
# Branch tput-rows (throughput rows): path rate/delay/loss options (rate "none" = netem without a rate: delay and
# loss only), --hint (default auto), --diag (default 1; 0 leaves RWM_DIAG unset), and per row cpu-{client,server}.txt
# Rate "none" also raises the netem queue limit to 100000 (1000 would drop at 1 Gbit/s x delay).
# (per second: epoch, utime+stime ticks of the tunnel process, rpath0 tx/rx packets), schedth-{client,server}.txt (per
# second and thread: name, on-CPU ns, run-queue wait ns, timeslices from /proc schedstat) and cputh-{client,server}.txt
# (per second, per thread: name, ticks) sampled from /proc by the PID this script recorded.
#
# --cake F: after the tunnel is up, `tc qdisc replace dev rpath0 root cake bandwidth <F x 30> Mbit <opts>` on the TUN
# device of BOTH tunnel ends, inside the rows' own rp- namespaces (30 Mbit/s = the paths' sum). Per row the CAKE
# counters (`tc -s qdisc`, both ends, before the load and after) go to cake-{client,server}.txt and the netem
# backlog of the four path devices is sampled every 1 s into netem.txt. Without --cake the rows are unchanged.
#
# --seat 1 (needs --diag 1 and tcpdump): the seat map of the probe flows (docs/direction.md step 2). Both engines get
# RWM_SEAT=icmp,udp:PROBE_PORT,tcp:PROBE_PORT (their [SEAT] lines, raptorpath/src/net/seat.rs), and four captures of
# the probe flows only, inside the tunnel namespaces, go to cap-c-cvt.pcap, cap-c-rpath0.pcap (client side: the app
# veth and the TUN device), cap-s-rpath0.pcap and cap-s-svt.pcap (server side). tools/soak/seat_map.py ROW_DIR turns
# them into ms per seat (seat.tsv). Without --seat the rows are unchanged. With --content-udp as well, the content
# stream's port joins the traced flows and the captures (seat_map.py reports it as kind udp in a D4 row).
#
# --content-udp PPS (branch content-row): a paced one-way UDP content stream beside the iperf flow, in the iperf data
# direction (sender in the iperf sender's app namespace, receiver in the other), forwarded through the tunnel like the
# echo probes. PPS packets/s of --content-size bytes (default 200) for DUR-10 s from the iperf start. Each packet carries
# a sequence number and a CLOCK_MONOTONIC send stamp (one host clock, so arrival - send is the exact one-way delay).
# Per row: content-sent.txt, content-recv.txt (seq arrival_ns send_ns), content.txt (the summary line of
# `content_stream.py summ`: sigma, reorder, delay mean/ln-mean/p50/p95/p99, late counts at 2/3/5/10 x p50), and one line
# per row in OUT/content.tsv. The receiver reads until 5 s after the sender's end marker (hard stop DUR+25 s after its
# start; start/stop/reason in content-recv.log); refused sends (the socket raised) are `refused`, not `lost`. Without the option the rows are unchanged. docs: tools/soak/content_stream.py header.
#
# --schedtrace 1 (branch tcpu-rig, needs tracefs): sched-trace of the client's tun-read thread (sched.txt, sched-clk.txt).
# --rburst 1 (branch seat-release-burst, needs --diag 1): the release-burst seat (roadmap perf-defect-tun-ring-drops).
# Both engines get RWM_RBURST=1 (their [RBURST] lines, raptorpath/src/net/rburst.rs: per-ms TUN reads/writes and the
# receiver's release events), kept in rburst-{client,server}.log. tools/soak/ring_sampler.py runs in both tunnel
# namespaces (ring-client.txt: cvt -> rpath0, ring-server.txt: svt -> rpath0): per-ms arrivals, reads, ring drops,
# writes and the ring occupancy estimate. 10 Hz `ss -tin` of the inner flow on the sending side (ss10-snd.txt) and
# `ss -tinm` on the receiving side (ss10-rcv.txt, Recv-Q and the receive buffer), and `tc -s qdisc` of both rpath0
# at 1 Hz (qdisc-{client,server}.txt), /proc/stat cpu lines at 1 Hz (stat.txt). Without --rburst the rows are unchanged.
# --config FILE: `--config FILE` for both engines (a diagnosis arm, e.g. order_hold_s = inf).
#
# --rate-limit X: passes `--rate-limit X` (the tunnel's own entrance limiter, Mbit/s, or `a,b` per path) to the client and
# the server `run`; needs a binary that has the flag. The [ENTR] gauge lines go to entr-{client,server}.log.
#
# FORWARDED topology (branch entrance-rows-fwd): the iperf3 sender and receiver, the echo probes and the ping run in
# two more namespaces, rp-ca-<pid> (client side) and rp-sa-<pid> (server side), each joined to its tunnel namespace by a
# veth pair; the tunnel namespaces forward (ip_forward=1 in them only) and route the other side's app subnet through
# rpath0. Traffic is therefore FORWARDED into the TUN, never local to it: no TCP Small Queues backpressure from the
# TUN's qdisc (CAKE) to the sender, as for a real download arriving from the internet. Adds the row D4X (iperf3 -P 4).
# Per row: netns-check.txt (the sender's socket seen from the app ns and from the tunnel ns) and retrans.txt
# (TCP RetransSegs of the sending ns over the load).
#
# k = (srtt p95 - sojourn p50) / interval p50 (the interval rule of the derivation, brief 5.3).
# Rows (120 s each, hint auto, topology of soak.sh: p0 20 Mbit/s 20 ms 0.5 %, p1 10 Mbit/s 40 ms 1 %, netem limit 1000):
#   S1  path 0 only (path 1 dark from before the load), iperf3 held at 6 Mbit/s (30 % of 20)
#   U1  both paths, held 9 Mbit/s       U2  both paths, held 18 Mbit/s
#   D4  both paths, unlimited TCP
#   O1  both paths, held 18 Mbit/s, path 0 dark for 30 s from t = 40 s
#   R1  both paths, iperf3 -R (a download), unlimited: the SERVER's intake carries the flow
#   AS  both paths, unlimited, p0 at 5 ms one-way (asymmetric legs: R = 80 ms, min RTprop 10 ms)
#   LR  p0 only (path 1 dark) at 2 Mbit/s, unlimited  (AS and LR are not in the default list: --rows AS,LR) (a packet takes 4.8 ms to serialise)
#   D4P D4 plus two small echo flows (UDP and TCP, 20 Hz, 64 B, tools/soak/echo_probe.py) next to the bulk flow
# "Held" is iperf3 --fq-rate (the kernel's pacing, no catch-up after a stall), not -b.
# Per row, in DIR/<row>/: intake-client.log, intake-server.log ([INTAKE] lines), ping.txt, ss.txt (ss -ti of the
# inner flow every 1 s, on the sending side), iperf.json, pressure.txt, and row.txt (the summary line,
# from intake_rows_summ.py). DIR/summary.tsv has one line per row.
#
# VM safety. Everything runs inside two network namespaces named rp-c-<pid> and rp-s-<pid>, created and deleted
# by this script only: the veths, netem, the tunnel devices, the routes and the iptables DROP rules are all in
# them. The host's default namespace (interfaces, routes, firewall, resolv.conf, sysctls) is never written: every
# iptables call goes through ipt(), which refuses to run unless it is inside a namespace other than the host's;
# nothing writes /etc. Processes are stopped by the PIDs this script recorded, never by name or pattern.
# Needs root, iproute2 (ip, tc), iptables, iperf3, python3, ping, ss.
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)

BIN=""; OUT=""; ROWS="S1,U1,U2,D4,O1,R1"; DUR=120; CAKE=""; CAKE_OPTS=""; RATE_LIMIT=""
SCHEDTRACE=0; RBURST=0; ENGCFG=""; CONTENT_PPS=0; CONTENT_SIZE=200; HINT=auto; DIAG=1; SEAT=0; XENV=(); TXQ=""; SRCFQ=0; P0_RATE=20mbit; P0_DELAY=20ms; P0_LOSS=0.5%; P1_RATE=10mbit; P1_DELAY=40ms; P1_LOSS=1%
while [ $# -gt 0 ]; do
    case "$1" in
        --bin) BIN="$2"; shift 2 ;;
        --rows) ROWS="$2"; shift 2 ;;
        --duration) DUR="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --cake) CAKE="$2"; shift 2 ;;
        --cake-opts) CAKE_OPTS="$2"; shift 2 ;;
        --rate-limit) RATE_LIMIT="$2"; shift 2 ;;
        --p0-rate) P0_RATE="$2"; shift 2 ;;
        --p1-rate) P1_RATE="$2"; shift 2 ;;
        --p0-delay) P0_DELAY="$2"; shift 2 ;;
        --p1-delay) P1_DELAY="$2"; shift 2 ;;
        --p0-loss) P0_LOSS="$2"; shift 2 ;;
        --p1-loss) P1_LOSS="$2"; shift 2 ;;
        --content-udp) CONTENT_PPS="$2"; shift 2 ;;
        --content-size) CONTENT_SIZE="$2"; shift 2 ;;
        --hint) HINT="$2"; shift 2 ;;
        --diag) DIAG="$2"; shift 2 ;;
        --seat) SEAT="$2"; shift 2 ;;
        --rburst) RBURST="$2"; shift 2 ;;
        --schedtrace) SCHEDTRACE="$2"; shift 2 ;;
        --config) ENGCFG="$2"; shift 2 ;;
        --xenv) XENV+=("$2"); shift 2 ;;   
        --tun-txqlen) TXQ="$2"; shift 2 ;;
        --src-fq) SRCFQ="$2"; shift 2 ;;   # diagnosis: fq on the app-side veths, so the inner TCP is paced (EDT) instead of bursting   # diagnosis: rpath0 txqueuelen on both tunnel ends (the tun ring; default 500)   # extra K=V for both engines (diagnosis seams), repeatable
        -h|--help) sed -n 2,36p "$0"; exit 0 ;;
        *) echo "unknown argument $1" >&2; exit 2 ;;
    esac
done
[ "$(id -u)" = 0 ] || { echo "intake_rows.sh needs root" >&2; exit 2; }
[ -x "$BIN" ] || { echo "--bin PATH to raptorpath is required" >&2; exit 2; }
BIN=$(readlink -f "$BIN")
OUT=${OUT:-/tmp/intake-rows-$(date +%Y%m%d-%H%M%S)}
mkdir -p "$OUT"; OUT=$(readlink -f "$OUT")
for c in ip tc iptables iperf3 python3 ping ss pgrep; do
    command -v "$c" >/dev/null || { echo "missing tool: $c" >&2; exit 2; }
done
CONTENT_PORT=5301
PROBE_PORT=5300   # echo_probe.py's port (the D4P probes); --seat traces it and the ping
if [ "$SEAT" = 1 ]; then
    [ "$DIAG" = 1 ] || { echo "--seat 1 needs --diag 1 (the [SEAT] lines print under RWM_DIAG)" >&2; exit 2; }
    command -v tcpdump >/dev/null || { echo "missing tool: tcpdump (--seat 1)" >&2; exit 2; }
    SEATSEL="icmp,udp:$PROBE_PORT,tcp:$PROBE_PORT"; SEATCF="icmp or port $PROBE_PORT"
    if [ "$CONTENT_PPS" -gt 0 ] 2>/dev/null; then SEATSEL+=",udp:$CONTENT_PORT"; SEATCF+=" or port $CONTENT_PORT"; fi
    XENV+=("RWM_SEAT=$SEATSEL")
fi
if [ "$SCHEDTRACE" = 1 ]; then [ -d /sys/kernel/tracing/instances ] || { echo "no tracefs (--schedtrace 1)" >&2; exit 2; }; fi
if [ "$RBURST" = 1 ]; then
    [ "$DIAG" = 1 ] || { echo "--rburst 1 needs --diag 1 (the [RBURST] lines print under RWM_DIAG)" >&2; exit 2; }
    [ -f "$HERE/ring_sampler.py" ] || { echo "missing $HERE/ring_sampler.py" >&2; exit 2; }
    XENV+=("RWM_RBURST=1")
fi
ENGARGS=(); if [ -n "$ENGCFG" ]; then ENGCFG=$(readlink -f "$ENGCFG"); ENGARGS=(--config "$ENGCFG"); fi

CLI=rp-c-$$; SRV=rp-s-$$; CAP=rp-ca-$$; SAP=rp-sa-$$
C_APP=10.60.1.2; S_APP=10.61.1.2    # app-namespace addresses (/24 each, gateway .1 in the tunnel namespace)
SRV_TUN=10.99.0.1; CLI_TUN=10.99.0.2; ROUTE=192.168.50.0/24
HOSTNET=$(readlink /proc/self/ns/net)
now() { date +%s.%N; }
nsc() { ip netns exec "$CLI" "$@"; }
nss() { ip netns exec "$SRV" "$@"; }
nca() { ip netns exec "$CAP" "$@"; }
nsa() { ip netns exec "$SAP" "$@"; }
# iptables only inside our own namespace: refuse when the process would share the host's network namespace.
ipt() {
    nsc sh -c '[ "$(readlink /proc/self/ns/net)" != "$1" ] || { echo "ipt: refusing to touch the host namespace" >&2; exit 99; }; shift; exec iptables "$@"' _ "$HOSTNET" "$@"
}
drop() { # path on|off
    local op=-I; [ "$2" = off ] && op=-D
    ipt $op INPUT -i "rpc$1" -j DROP; ipt $op OUTPUT -o "rpc$1" -j DROP
}

PIDS=()      # every pid this script started (wrappers and their children)
NS_UP=0
stop_pids() {
    local p
    for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done
    sleep 0.5
    for p in "${PIDS[@]:-}"; do [ -n "$p" ] && kill -KILL "$p" 2>/dev/null; done
    PIDS=()
}
teardown() {
    stop_pids
    local ti=/sys/kernel/tracing/instances/tcpu-$$   # --schedtrace: never leave the instance behind
    if [ -d "$ti" ]; then echo 0 >"$ti/events/sched/sched_waking/enable"; echo 0 >"$ti/events/sched/sched_switch/enable"; rmdir "$ti"; fi 2>/dev/null
    if [ "$NS_UP" = 1 ]; then for n in "$CAP" "$SAP" "$CLI" "$SRV"; do ip netns del "$n" 2>/dev/null; done; NS_UP=0; fi
}
KEYDIR=$(mktemp -d)   # the PSK lives here, mode 600, not in the (possibly bind-mounted) output tree
trap 'teardown; rm -rf "$KEYDIR"' EXIT
trap 'echo "interrupted" >&2; exit 2' INT TERM

# `ip netns exec` forks and waits: $! is the wrapper, the real process is its child. Sets SPID (real) and
# records both.
spawn() { # ns name cmd...    (output goes to the caller's redirection)
    local ns=$1 name=$2; shift 2
    ip netns exec "$ns" "$@" &
    local w=$! p="" i
    for i in $(seq 50); do
        p=$(pgrep -P "$w" -x "$name" | head -1); [ -n "$p" ] && break
        kill -0 "$w" 2>/dev/null || break
        sleep 0.1
    done
    PIDS+=("$w"); [ -n "$p" ] && PIDS+=("$p")
    SPID=${p:-$w}
}

topology() { # p0 one-way delay, p0 rate
    local d0=$1 r0=$2
    ip netns add "$CLI" && NS_UP=1 && ip netns add "$SRV" || { echo "cannot create namespaces" >&2; exit 2; }
    local i net
    for i in 0 1; do
        net=$((77 + i))
        ip link add "rpc$i" netns "$CLI" type veth peer name "rps$i" netns "$SRV" || exit 2
        nsc ip addr add "10.$net.0.1/24" dev "rpc$i"; nss ip addr add "10.$net.0.2/24" dev "rps$i"
        nsc ip link set "rpc$i" up; nss ip link set "rps$i" up
    done
    nsc ip link set lo up; nss ip link set lo up
    shape() { local lim=1000 rt=(rate "$3"); [ "$3" = none ] && { rt=(); lim=100000; }; ip netns exec "$1" tc qdisc add dev "$2" root netem delay "$4" ${rt[@]+"${rt[@]}"} loss "$5" limit $lim; }
    shape "$CLI" rpc0 $r0 $d0 $P0_LOSS; shape "$SRV" rps0 $r0 $d0 $P0_LOSS
    shape "$CLI" rpc1 $P1_RATE $P1_DELAY $P1_LOSS; shape "$SRV" rps1 $P1_RATE $P1_DELAY $P1_LOSS
}

apps_up() { # after the tunnel is up: app namespaces, veths, forwarding, routes through rpath0
    local mtu; mtu=$(nsc cat /sys/class/net/rpath0/mtu)
    ip netns add "$CAP" && ip netns add "$SAP" || { echo "cannot create app namespaces" >&2; return 1; }
    ip link add cva netns "$CAP" type veth peer name cvt netns "$CLI" || return 1
    ip link add sva netns "$SAP" type veth peer name svt netns "$SRV" || return 1
    nca ip addr add "$C_APP/24" dev cva; nsc ip addr add 10.60.1.1/24 dev cvt
    nsa ip addr add "$S_APP/24" dev sva; nss ip addr add 10.61.1.1/24 dev svt
    local x
    for x in "$CAP cva" "$CLI cvt" "$SAP sva" "$SRV svt"; do set -- $x
        ip netns exec "$1" ip link set "$2" mtu "$mtu" up; ip netns exec "$1" ip link set lo up; done
    nca ip route add default via 10.60.1.1; nsa ip route add default via 10.61.1.1
    nsc sysctl -qw net.ipv4.ip_forward=1; nss sysctl -qw net.ipv4.ip_forward=1
    nsc ip route add 10.61.1.0/24 via "$SRV_TUN" dev rpath0; nss ip route add 10.60.1.0/24 via "$CLI_TUN" dev rpath0
    nca ping -c 3 -W 2 "$S_APP" >/dev/null 2>&1 || { echo "app namespaces: no forwarded path" >&2; return 1; }
}

row() { # name
    local R=$1 D="$OUT/$1" rate="" reverse="" peers="10.77.0.2:4433,10.78.0.2:4434" binds="0.0.0.0:4433,0.0.0.0:4434"
    local DIAGENV=(); [ "$DIAG" = 1 ] && DIAGENV=(RWM_DIAG=1); DIAGENV+=(${XENV[@]+"${XENV[@]}"})
    local RLA=(); [ -n "$RATE_LIMIT" ] && RLA=(--rate-limit "$RATE_LIMIT")
    local par="" outage=0 dark1=0 probe=0 side=client p0delay=$P0_DELAY p0rate=$P0_RATE
    case "$R" in
        S1) rate=6M; dark1=1 ;;
        U1) rate=9M ;;
        U2) rate=18M ;;
        D4) rate="" ;;
        D4P) rate=""; probe=1 ;;
        D4X) rate=""; par="-P 4" ;;
        O1) rate=18M; outage=1 ;;
        R1) rate=""; reverse="-R"; side=server ;;
        AS) rate=""; p0delay=5ms ;;
        LR) rate=""; dark1=1; p0rate=2mbit ;;
        *) echo "unknown row $R" >&2; return 2 ;;
    esac
    mkdir -p "$D"; : >"$D/server.log"; : >"$D/client.log"
    topology "$p0delay" "$p0rate"
    head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' >"$KEYDIR/psk"; chmod 600 "$KEYDIR/psk"
    spawn "$SRV" raptorpath env ${DIAGENV[@]+"${DIAGENV[@]}"} NO_COLOR=1 "$BIN" ${ENGARGS[@]+"${ENGARGS[@]}"} run --server --psk-file "$KEYDIR/psk" \
        --bind 0.0.0.0:4433,0.0.0.0:4434 --tun-name rpath0 --tun-addr "$SRV_TUN/24" \
        --protocol-hint "$HINT" ${RLA[@]+"${RLA[@]}"} >>"$D/server.log" 2>&1
    local SRV_PID=$SPID; sleep 2
    spawn "$CLI" raptorpath env ${DIAGENV[@]+"${DIAGENV[@]}"} NO_COLOR=1 "$BIN" ${ENGARGS[@]+"${ENGARGS[@]}"} run --psk-file "$KEYDIR/psk" \
        --bind "$binds" --peer "$peers" --tun-name rpath0 --tun-addr "$CLI_TUN/24" --route "$ROUTE" \
        --protocol-hint "$HINT" ${RLA[@]+"${RLA[@]}"} >>"$D/client.log" 2>&1
    local CLI_PID=$SPID i up=0
    for i in $(seq 60); do nsc ping -c 1 -W 1 "$SRV_TUN" >/dev/null 2>&1 && { up=1; break; }; sleep 1; done
    if [ "$up" != 1 ]; then echo "$R: the tunnel never came up (see $D/client.log)" >&2; teardown; return 1; fi
    sleep 5
    # "path 0 only": path 1 goes dark (iptables in the client namespace) and the engine is given 20 s to drop it.
    # A client with one --peer did not bring the tunnel up against the two-bind server.
    if [ "$dark1" = 1 ]; then drop 1 on; sleep 20; fi
    apps_up || { echo "$R: app namespaces failed" >&2; teardown; return 1; }
    if [ "$SRCFQ" = 1 ]; then nca tc qdisc replace dev cva root fq; nsa tc qdisc replace dev sva root fq; fi
    if [ -n "$TXQ" ]; then nsc ip link set rpath0 txqueuelen "$TXQ"; nss ip link set rpath0 txqueuelen "$TXQ"; fi
    { echo "== rpath0 client/server"; nsc ip link show rpath0; nss ip link show rpath0; echo "== app veths"; nca tc qdisc show dev cva; nsa tc qdisc show dev sva; } >"$D/tun-link.txt" 2>&1
    if [ -n "$CAKE" ]; then
        local bw; bw=$(python3 -c "print(max(1, round($CAKE * 30, 2)))")
        # shellcheck disable=SC2086
        nsc tc qdisc replace dev rpath0 root cake bandwidth ${bw}mbit $CAKE_OPTS || { echo "$R: cake client failed" >&2; teardown; return 1; }
        # shellcheck disable=SC2086
        nss tc qdisc replace dev rpath0 root cake bandwidth ${bw}mbit $CAKE_OPTS || { echo "$R: cake server failed" >&2; teardown; return 1; }
        echo "cake: bandwidth ${bw}mbit opts '$CAKE_OPTS'" >"$D/cake-cfg.txt"
    fi
    local sm=""; [ "$SEAT" = 1 ] && sm="seat=1 "
    { echo "row=$R hint=$HINT diag=$DIAG ${sm}p0=$P0_RATE/$P0_DELAY/$P0_LOSS p1=$P1_RATE/$P1_DELAY/$P1_LOSS rate_limit=${RATE_LIMIT:-none} config=${ENGCFG:-none} rburst=$RBURST xenv=${XENV[*]:-none} tun_txqlen=${TXQ:-default} src_fq=$SRCFQ rate=${rate:-unlimited} reverse=${reverse:-no} duration=$DUR peers=$peers"
      echo "bin_sha256=$(sha256sum "$BIN" | cut -d' ' -f1) kernel=$(uname -r) nproc=$(nproc) loadavg=$(cut -d' ' -f1-3 /proc/loadavg)"
      echo "psi_cpu_start: $(cat /proc/pressure/cpu 2>/dev/null | head -1)"; } >"$D/meta.txt"

    cpu_sample() { # pid tag: 1 Hz tunnel-process CPU ticks (CLK_TCK) and rpath0 packets, plus per-thread ticks
        local pid=$1 tag=$2 ns=$3
        ( while [ -d /proc/$pid ]; do
            echo "$(now) $(awk '{print $14+$15}' /proc/$pid/stat 2>/dev/null) $(ip netns exec "$ns" cat /sys/class/net/rpath0/statistics/tx_packets /sys/class/net/rpath0/statistics/rx_packets 2>/dev/null | tr '\n' ' ')" >>"$D/cpu-$tag.txt"
            { echo "## $(now)"; for t in /proc/$pid/task/*/stat; do awk '{print $2, $14+$15}' "$t" 2>/dev/null; done; } >>"$D/cputh-$tag.txt"
            # per thread: name, on-CPU ns, run-queue wait ns (runnable but not running), timeslices (/proc schedstat)
            { echo "## $(now)"; for t in /proc/$pid/task/*; do echo "$(cat "$t/comm" 2>/dev/null) $(cat "$t/schedstat" 2>/dev/null)"; done; } >>"$D/schedth-$tag.txt"
            sleep 1; done ) &
        PIDS+=($!)
    }
    echo "clk_tck=$(getconf CLK_TCK)" >>"$D/meta.txt"
    cpu_sample "$CLI_PID" client "$CLI"; cpu_sample "$SRV_PID" server "$SRV"
    # --schedtrace 1 (branch tcpu-rig): every wake-up and context switch of the client's `tun-read` thread, system-wide
    # (a wake-up runs in the waker's context), kernel-filtered to that tid, in an own ftrace instance (trace_clock mono;
    # a perf record of the same events collapsed the VM2 smoke row). sched-clk.txt holds realtime/monotonic pairs at
    # start and end to align with ring_sampler.py.
    local TRT="" TI="" TCAT=""
    if [ "$SCHEDTRACE" = 1 ]; then
        for i in $(seq 100); do TRT=$(grep -lx 'tun-read' /proc/$CLI_PID/task/*/comm 2>/dev/null | head -1 | cut -d/ -f5); [ -n "$TRT" ] && break; sleep 0.1; done
        echo "tun_read_tid=${TRT:-none}" >>"$D/meta.txt"
        if [ -n "$TRT" ]; then
            TI=/sys/kernel/tracing/instances/tcpu-$$; mkdir "$TI" && echo mono >"$TI/trace_clock" && echo 8192 >"$TI/buffer_size_kb"
            echo "pid == $TRT" >"$TI/events/sched/sched_waking/filter"
            echo "prev_pid == $TRT || next_pid == $TRT" >"$TI/events/sched/sched_switch/filter"
            python3 -c 'import time; print("start", time.time_ns(), time.clock_gettime_ns(time.CLOCK_MONOTONIC))' >"$D/sched-clk.txt"
            echo 1 >"$TI/events/sched/sched_waking/enable"; echo 1 >"$TI/events/sched/sched_switch/enable"
            cat "$TI/trace_pipe" >"$D/sched.txt" 2>"$D/sched-trace.log" &
            TCAT=$!
        fi
    fi
    spawn "$SAP" iperf3 iperf3 -s -p 5201 >"$D/iperf-server.log" 2>&1
    if [ "$SEAT" = 1 ]; then
        # The probe flows only (kernel filter), first 160 bytes, written per packet (-U) so a kill loses nothing.
        local cf="$SEATCF" x
        for x in "$CLI cvt c-cvt" "$CLI rpath0 c-rpath0" "$SRV rpath0 s-rpath0" "$SRV svt s-svt"; do set -- $x
            spawn "$1" tcpdump tcpdump -i "$2" -n -U -Z root -s 160 -w "$D/cap-$3.pcap" $cf >"$D/cap-$3.log" 2>&1
        done
        sleep 1
    fi
    if [ "$probe" = 1 ]; then
        spawn "$SAP" python3 python3 "$HERE/echo_probe.py" server $PROBE_PORT >"$D/probe-server.log" 2>&1
        spawn "$CAP" python3 python3 "$HERE/echo_probe.py" udp "$S_APP" $PROBE_PORT $((DUR - 10)) "$D/probe-udp.txt" >"$D/probe-udp.log" 2>&1
        spawn "$CAP" python3 python3 "$HERE/echo_probe.py" tcp "$S_APP" $PROBE_PORT $((DUR - 10)) "$D/probe-tcp.txt" >"$D/probe-tcp.log" 2>&1
    fi
    if [ -n "$CAKE" ]; then
        { echo "=== before"; nsc tc -s qdisc show dev rpath0; } >"$D/cake-client.txt" 2>&1
        { echo "=== before"; nss tc -s qdisc show dev rpath0; } >"$D/cake-server.txt" 2>&1
    fi
    # netem backlog of the four path devices, every 1 s (own namespaces only)
    ( while :; do echo "## $(now)"
        ip netns exec "$CLI" tc -s qdisc show dev rpc0; ip netns exec "$CLI" tc -s qdisc show dev rpc1
        ip netns exec "$SRV" tc -s qdisc show dev rps0; ip netns exec "$SRV" tc -s qdisc show dev rps1
        sleep 1; done ) >"$D/netem.txt" 2>&1 &
    PIDS+=($!)
    sleep 1
    # ping: 5 Hz, with a per-reply timestamp; its Not-ECT packets share the intake with the flow
    spawn "$CAP" ping ping -D -i 0.2 -c $((DUR * 5 + 25)) "$S_APP" >"$D/ping.txt" 2>&1
    # ss -ti of the inner flow every second, on the side that sends the data
    local sns=$CAP sflt="dport = :5201"
    [ -n "$reverse" ] && { sns=$SAP; sflt="sport = :5201"; }
    ( while :; do echo "## $(now)"; ip netns exec "$sns" ss -tin state established "( $sflt )"; sleep 1; done ) >"$D/ss.txt" 2>&1 &
    PIDS+=($!)
    if [ "$RBURST" = 1 ]; then
        local rns=$SAP rflt="sport = :5201" REND=$(( $(date +%s) + DUR + 30 ))
        [ -n "$reverse" ] && { rns=$CAP; rflt="dport = :5201"; }
        ip netns exec "$CLI" python3 "$HERE/ring_sampler.py" "$D/ring-client.txt" $((DUR + 30)) cvt rpath0 >"$D/ring-client.err" 2>&1 &
        PIDS+=($!)
        ip netns exec "$SRV" python3 "$HERE/ring_sampler.py" "$D/ring-server.txt" $((DUR + 30)) svt rpath0 >"$D/ring-server.err" 2>&1 &
        PIDS+=($!)
        ( exec ip netns exec "$sns" bash -c 'while [ $(date +%s) -lt '$REND' ]; do echo "## $(date +%s.%N)"; ss -tin state established "( '"$sflt"' )"; sleep 0.1; done' ) >"$D/ss10-snd.txt" 2>&1 &
        PIDS+=($!)
        ( exec ip netns exec "$rns" bash -c 'while [ $(date +%s) -lt '$REND' ]; do echo "## $(date +%s.%N)"; ss -tinm state established "( '"$rflt"' )"; sleep 0.1; done' ) >"$D/ss10-rcv.txt" 2>&1 &
        PIDS+=($!)
        ( while [ "$(date +%s)" -lt "$REND" ]; do echo "## $(now)"; nsc tc -s qdisc show dev rpath0; sleep 1; done ) >"$D/qdisc-client.txt" 2>&1 &
        PIDS+=($!)
        ( while [ "$(date +%s)" -lt "$REND" ]; do echo "## $(now)"; nss tc -s qdisc show dev rpath0; sleep 1; done ) >"$D/qdisc-server.txt" 2>&1 &
        PIDS+=($!)
        # host CPU accounting (steal included) at 1 Hz: a vCPU the hypervisor deschedules stalls whatever runs on it
        ( while [ "$(date +%s)" -lt "$REND" ]; do echo "## $(now)"; grep '^cpu' /proc/stat; sleep 1; done ) >"$D/stat.txt" 2>&1 &
        PIDS+=($!)
    fi
    if [ "$outage" = 1 ]; then
        ( sleep 40; drop 0 on; echo "$(now) path0 dark" >>"$D/events.txt"; sleep 30; drop 0 off
          echo "$(now) path0 back" >>"$D/events.txt" ) &
        PIDS+=($!)
    fi
    local fq=""; [ -n "$rate" ] && fq="--fq-rate $rate"
    local CPID=""
    if [ "$CONTENT_PPS" -gt 0 ] 2>/dev/null; then
        local cns=$CAP rns=$SAP caddr=$S_APP   # sender ns, receiver ns, receiver address: the iperf data direction
        [ -n "$reverse" ] && { cns=$SAP; rns=$CAP; caddr=$C_APP; }
        spawn "$rns" python3 python3 "$HERE/content_stream.py" recv $CONTENT_PORT $((DUR + 25)) "$D/content-recv.txt" >"$D/content-recv.log" 2>&1
        CPID=$SPID
        sleep 1
        spawn "$cns" python3 python3 "$HERE/content_stream.py" send "$caddr" $CONTENT_PORT "$CONTENT_PPS" "$CONTENT_SIZE" $((DUR - 10)) "$D/content-sent.txt" >"$D/content-send.log" 2>&1
    fi
    # shellcheck disable=SC2086
    local tns=$CLI; [ -n "$reverse" ] && tns=$SRV   # the tunnel namespace on the sending side
    rtx() { ip netns exec "$1" awk '/^Tcp:/ && $2 != "RtoAlgorithm" {print $13}' /proc/net/snmp; }
    local rtx0; rtx0=$(rtx "$sns")
    cat /proc/net/softnet_stat >"$D/softnet-before.txt" 2>&1
    ( sleep 10; { echo "== app ns $sns (sender socket)"; ip netns exec "$sns" ss -tn state established "( $sflt )"
        echo "== tunnel ns $tns (must hold no :5201 socket)"; ip netns exec "$tns" ss -tn state established "( sport = :5201 or dport = :5201 )"
        echo "== ip_forward client/server: $(nsc cat /proc/sys/net/ipv4/ip_forward) $(nss cat /proc/sys/net/ipv4/ip_forward)"
        echo "== netns: sender $(ip netns exec "$sns" readlink /proc/self/ns/net) tunnel $(ip netns exec "$tns" readlink /proc/self/ns/net)"; } >"$D/netns-check.txt" 2>&1 ) &
    PIDS+=($!)
    # shellcheck disable=SC2086
    timeout $((DUR + 40)) ip netns exec "$CAP" iperf3 -c "$S_APP" -p 5201 -t "$DUR" $par $fq $reverse -J \
        --connect-timeout 5000 >"$D/iperf.json" 2>"$D/iperf.err"
    if [ -n "$CPID" ]; then
        for i in $(seq 30); do kill -0 "$CPID" 2>/dev/null || break; sleep 1; done
        python3 "$HERE/content_stream.py" summ "$D/content-recv.txt" "$D/content-sent.txt" "$D/content-recv.log" >"$D/content.txt" 2>"$D/content.err"
        echo "$R $(cat "$D/content.txt")" >>"$OUT/content.tsv"
    fi
    echo "tcp_retrans_segs=$(( $(rtx "$sns") - rtx0 )) sender_ns=$sns" >"$D/retrans.txt"
    # Drop/spurious-retransmit witnesses: TCP extended counters and link stats of every namespace (diagnosis).
    { cat /proc/net/softnet_stat; for ns in "$CAP" "$CLI" "$SRV" "$SAP"; do echo "=== $ns"
        ip netns exec "$ns" nstat -az 2>&1 | grep -E 'Tcp|Udp|Ip|Icmp'; ip netns exec "$ns" ip -s -s link 2>&1; done; } >"$D/counters.txt" 2>&1
    if [ -n "$CAKE" ]; then
        { echo "=== after"; nsc tc -s qdisc show dev rpath0; } >>"$D/cake-client.txt" 2>&1
        { echo "=== after"; nss tc -s qdisc show dev rpath0; } >>"$D/cake-server.txt" 2>&1
    fi
    echo "psi_cpu_end: $(cat /proc/pressure/cpu 2>/dev/null | head -1)" >>"$D/meta.txt"
    if [ -n "$TI" ]; then
        echo 0 >"$TI/events/sched/sched_waking/enable"; echo 0 >"$TI/events/sched/sched_switch/enable"
        python3 -c 'import time; print("end", time.time_ns(), time.clock_gettime_ns(time.CLOCK_MONOTONIC))' >>"$D/sched-clk.txt"
        sleep 1; kill "$TCAT" 2>/dev/null; wait "$TCAT" 2>/dev/null
        { echo "overrun/lost per cpu:"; grep -h -E '^(overrun|dropped events):' "$TI"/per_cpu/cpu*/stats | sort | uniq -c; } >>"$D/sched-trace.log" 2>&1
        rmdir "$TI" 2>>"$D/sched-trace.log"
    fi
    # Both drop rules must be gone before the next row (they die with the namespace anyway).
    kill -TERM "$CLI_PID" 2>/dev/null; kill -TERM "$SRV_PID" 2>/dev/null; sleep 2
    grep -a '^\[INTAKE\]' "$D/client.log" >"$D/intake-client.log"
    grep -a '^\[INTAKE\]' "$D/server.log" >"$D/intake-server.log"
    grep -a '^\[ENTR\]' "$D/client.log" >"$D/entr-client.log"
    grep -a '^\[ENTR\]' "$D/server.log" >"$D/entr-server.log"
    if [ "$RBURST" = 1 ]; then
        grep -a '^\[RBURST\]' "$D/client.log" >"$D/rburst-client.log"
        grep -a '^\[RBURST\]' "$D/server.log" >"$D/rburst-server.log"
    fi
    teardown
    python3 "$HERE/intake_rows_summ.py" "$D" "$side" | tee "$D/row.txt"
    cat "$D/row.txt" >>"$OUT/summary.tsv"
}

printf 'row\tside\tsmin_p50_ms\tsoj_p50_ms\tsoj_p95_ms\tsrtt_p50_ms\tsrtt_p95_ms\tping_p50_ms\tping_p95_ms\tping_loss\trate_mbit\tintake_lines\tchan_full\tring_drop\tdepth_max\trtp_min_max_ms\tlhat_p50_ms\tivl_p50_ms\tk\tep\tivl_above\tcake_c_drop\tcake_c_mark\tcake_s_drop\tcake_s_mark\tnetem_max_pkts\tnetem_max_ms\tudp_p50\tudp_p95\tudp_loss\ttcp_p50\ttcp_p95\ttcp_loss\n' >"$OUT/summary.tsv"
IFS=, read -ra RL <<<"$ROWS"
for r in "${RL[@]}"; do row "$r" || echo "row $r failed" >&2; done
echo "done: $OUT/summary.tsv"

#!/bin/bash
# Soak of the real kernel tunnel (roadmap rel-soak, docs/derivations/reg-rel-soak.md).
#
#   sudo bash tools/soak/soak.sh --bin target/release/raptorpath [--duration SECS | --smoke] [--out DIR] [--rate-limit A,B]
#                                [--hint auto|realtime|bulk] [--content-udp PPS [--content-size BYTES]]
#   sudo bash tools/soak/soak.sh --bin ... --legs auto,realtime --content-udp 600 [--duration SECS | --smoke]
#   ... --both-only SECS   faults are only both-path outages, one every SECS (leak test: RSS step per outage)
#   bash tools/soak/soak.sh --print-schedule [--duration SECS | --smoke]     (no root, no run)
#
# Two network namespaces (soak-cli, soak-srv) joined by two veth paths with netem on each
# direction. Through the tunnel, all the time: a rate-limited iperf3 TCP stream (restarted
# hourly), a 1 s ping and a 1 MB short-flow fetch loop. Faults on a schedule (schedule.py),
# a 10 s sampler of RSS / CPU / fds, and the logs with RWM_DIAG=1. At the end it scores the
# run with score.py and exits with its status (0 pass, 1 fail, 2 harness error).
#
# The held load is paced (iperf3 --fq-rate), not throttled on the cumulative average (-b), so it
# does not catch up after a fault. After the schedule a 2 min unlimited flow is run as a separate
# saturating row (sat_start / sat_end events, INFO). Each raptorpath gets its own cores (taskset)
# and the load generators the rest; CPU pressure is sampled every 10 s (pressure.tsv).
#
# Legs (roadmap meas-soak-realtime-leg): --legs auto,realtime runs one soak per hint in turn, each in OUT/<hint>/
# (the single-leg run below, same faults, outages and short-flow checks), the --duration split evenly between them
# (--smoke: 600 s each). A leg is `--hint H` alone. score.py on OUT scores every leg, then the legs side by side.
# --content-udp PPS: a paced one-way UDP content stream (content_stream.py, the delivery-price content row) through the
# tunnel beside the held load, in 600 s segments to bound memory (content-<k>-{sent,recv}.txt); score.py reports delivered
# share, reorder and delay from them (INFO). The stream is a load: the pass criteria are the same with or without it.
#
# Needs root, iproute2 (ip, tc), iptables, iperf3 (3.12 tested: --fq-rate, --timestamps), curl, python3, taskset,
# ping (iputils, -D).
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)

DUR=14400; SMOKE=0; BIN=""; OUT=""; PRINT=0; RATE_LIMIT=""; HINT=auto; LEGS=""; CONTENT_PPS=0; CONTENT_SIZE=200
CONTENT_SEG_S=600; BOTH_ONLY=0; KILL_FRAC=0.45
while [ $# -gt 0 ]; do
    case "$1" in
        --duration) DUR="$2"; shift 2 ;;
        --smoke) SMOKE=1; DUR=600; shift ;;
        --bin) BIN="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --rate-limit) RATE_LIMIT="$2"; shift 2 ;;   # Mbit/s, one number or one per path (a,b); both ends
        --hint) HINT="$2"; shift 2 ;;
        --legs) LEGS="$2"; shift 2 ;;
        --content-udp) CONTENT_PPS="$2"; shift 2 ;;
        --content-size) CONTENT_SIZE="$2"; shift 2 ;;
        --both-only) BOTH_ONLY="$2"; shift 2 ;;     # faults = both-path outages only, one every SECS (first at SECS)
        --print-schedule) PRINT=1; shift ;;
        -h|--help) sed -n 2,24p "$0"; exit 0 ;;
        *) echo "unknown argument $1" >&2; exit 2 ;;
    esac
done

# Path model (one-way netem delay and rate per egress, both directions alike).
P0_RATE=20mbit; P0_DELAY=20ms; P0_LOSS=0.5%
P1_RATE=10mbit; P1_DELAY=40ms; P1_LOSS=1%
BULK_MBIT=18                       # 60 % of the 30 Mbit/s aggregate
SAT_S=${SOAK_SAT_S:-120}           # saturating row after the schedule (0 = skip)
ENGINE_CPUS=${SOAK_ENGINE_CPUS:-2} # cores per raptorpath process
# Schedule and load cadences: the full run, then the smoke scale.
SINGLE_EVERY=1200; SINGLE_DUR=30; BOTH_EVERY=3600; BOTH_OFF=1800; BOTH_DUR=20
FLOW_EVERY=10; IPERF_RESTART=3600; BASELINE_S=3600
if [ "$SMOKE" = 1 ]; then
    SINGLE_EVERY=100; BOTH_EVERY=600; BOTH_OFF=400
    FLOW_EVERY=5; IPERF_RESTART=240; BASELINE_S=120
fi
if [ "$BOTH_ONLY" -gt 0 ]; then SINGLE_EVERY=0; KILL_FRAC=0; BOTH_EVERY=$BOTH_ONLY; BOTH_OFF=$BOTH_ONLY; fi
STARTDOWN=${SOAK_STARTDOWN:-1}
sched() {
    python3 "$HERE/schedule.py" --duration "$DUR" --single-every "$SINGLE_EVERY" --single-dur "$SINGLE_DUR" \
        --both-every "$BOTH_EVERY" --both-off "$BOTH_OFF" --both-dur "$BOTH_DUR" --kill-frac "$KILL_FRAC"
}
case "$HINT" in auto|realtime|bulk) ;; *) echo "--hint must be auto, realtime or bulk" >&2; exit 2 ;; esac
if [ -n "$LEGS" ]; then
    IFS=, read -ra LEG_LIST <<<"$LEGS"
    for l in "${LEG_LIST[@]}"; do
        case "$l" in auto|realtime|bulk) ;; *) echo "--legs: $l is not auto, realtime or bulk" >&2; exit 2 ;; esac
    done
    # the leg runs below are this script again with --hint; the total duration is shared, a smoke leg is a smoke
    if [ "$SMOKE" = 1 ]; then LEG_DUR=600; else LEG_DUR=$((DUR / ${#LEG_LIST[@]})); fi
    DUR=$LEG_DUR
fi
if [ "$PRINT" = 1 ]; then sched; exit $?; fi

[ "$(id -u)" = 0 ] || { echo "soak.sh needs root" >&2; exit 2; }
[ -x "$BIN" ] || { echo "--bin PATH to the release raptorpath is required" >&2; exit 2; }
BIN=$(readlink -f "$BIN"); BIN_COMM=$(basename "$BIN" | cut -c1-15)
OUT=${OUT:-/tmp/soak-$(date +%Y%m%d-%H%M%S)}
mkdir -p "$OUT"; OUT=$(readlink -f "$OUT")
if [ -n "$LEGS" ]; then
    # Driver: one leg after the other (a leg tears its namespaces down before the next), then the combined score.
    # A leg that cannot run (rc 2) is recorded and the next still runs: the score reports the missing leg as a failure.
    DUR_ARG=(--duration "$LEG_DUR"); [ "$SMOKE" = 1 ] && DUR_ARG=(--smoke)
    for l in "${LEG_LIST[@]}"; do
        echo "=== leg $l $(date +%s)" | tee -a "$OUT/legs.log"
        bash "$0" --bin "$BIN" --hint "$l" --out "$OUT/$l" --content-udp "$CONTENT_PPS" --content-size "$CONTENT_SIZE" \
            ${RATE_LIMIT:+--rate-limit "$RATE_LIMIT"} "${DUR_ARG[@]}" \
            >>"$OUT/legs.log" 2>&1
        echo "=== leg $l rc=$? $(date +%s)" | tee -a "$OUT/legs.log"
        sleep 10
    done
    python3 "$HERE/score.py" "$OUT" | tee "$OUT/score.txt"
    exit "${PIPESTATUS[0]}"
fi
for c in ip tc iptables iperf3 curl python3 ping taskset; do
    command -v "$c" >/dev/null || { echo "missing tool: $c" >&2; exit 2; }
done

# CPU plan: server and client raptorpath get ENGINE_CPUS cores each, everything else (this script,
# iperf3, ping, curl, the http server, the sampler) the remaining ones. Fewer than 2 * ENGINE_CPUS + 2
# usable cores: no pinning, recorded in meta.txt.
SRV_CPUS=""; CLI_CPUS=""; LOAD_CPUS=""
cpu_plan() {
    local plan
    plan=$(python3 - "$(taskset -cp $$ | sed 's/.*: //')" "$ENGINE_CPUS" <<'PY'
import sys
cpus = []
for part in sys.argv[1].split(","):
    a, _, b = part.partition("-")
    cpus += range(int(a), int(b or a) + 1)
n = int(sys.argv[2])
if len(cpus) < 2 * n + 2:
    sys.exit(1)
j = lambda c: ",".join(map(str, c))
print(j(cpus[:n]), j(cpus[n:2 * n]), j(cpus[2 * n:]))
PY
    ) || return 1
    read -r SRV_CPUS CLI_CPUS LOAD_CPUS <<<"$plan"
}
if cpu_plan; then taskset -cp "$LOAD_CPUS" $$ >/dev/null; else echo "warning: too few cpus to pin, running unpinned" >&2; fi

# Own namespace names under the rp- prefix (so tooling that only touches rp-* sees them), distinct from
# the l1 harness's rp-cli / rp-srv. Everything below acts inside these two namespaces or on pids we started.
CLI=rp-soak-cli; SRV=rp-soak-srv
SRV_TUN=10.99.0.1; CLI_TUN=10.99.0.2
ROUTE=192.168.50.0/24
now() { date +%s.%N; }
ev() { printf '%s\t%s\t%s\n' "$(now)" "$1" "${2:-}" >>"$OUT/events.tsv"; }
nsc() { ip netns exec "$CLI" "$@"; }
nss() { ip netns exec "$SRV" "$@"; }
sleep_until() { local d; d=$(awk -v a="$1" -v b="$(now)" 'BEGIN{d=a-b; print (d<0?0:d)}'); sleep "$d"; }
# The engine process of a namespace: the process in it whose comm is the binary's name (the shell
# subshell, `ip netns exec`, `taskset` and `env` in front of it are not what the sampler must measure;
# the kernel keeps the first 15 characters of the name).
# Fails loudly (empty output, rc 1) when none shows up: a wrong pid would make every sample meaningless.
real_pid() { # ns
    local p q _i
    for _i in $(seq 100); do
        p=""
        for q in $(ip netns pids "$1" 2>/dev/null); do
            [ "$(cat "/proc/$q/comm" 2>/dev/null)" = "$BIN_COMM" ] && { p=$q; break; }
        done
        [ -n "$p" ] && { echo "$p"; return 0; }
        sleep 0.1
    done
    return 1
}
# Record the tracked pid and its comm; score.py fails the run if the comm is not raptorpath.
pid_check() { # role pid
    ev pid_check "role=$1 pid=$2 comm=$(cat "/proc/$2/comm" 2>/dev/null || echo gone) want=$BIN_COMM"
}
# Kill the processes of a given name that live in one of OUR namespaces (by pid, never by command-line
# pattern, so another worker's iperf3 or http.server on the host is never matched). No name: all of them.
ns_kill() { # ns [comm]
    local p
    for p in $(ip netns pids "$1" 2>/dev/null); do
        [ -z "${2:-}" ] || [ "$(cat "/proc/$p/comm" 2>/dev/null)" = "$2" ] && kill -KILL "$p" 2>/dev/null
    done
}
alive() { [ -n "${1:-}" ] && kill -0 "$1" 2>/dev/null; }

BG=()      # background loop pids
SRV_PID=""; CLI_PID=""; CLI_WRAP=""
cleanup() {
    trap - EXIT INT TERM
    local p
    for p in "${BG[@]:-}"; do [ -n "$p" ] && kill "$p" 2>/dev/null; done
    [ -n "$CLI_PID" ] && kill -KILL "$CLI_PID" 2>/dev/null
    [ -n "$SRV_PID" ] && kill -KILL "$SRV_PID" 2>/dev/null
    ns_kill "$CLI"; ns_kill "$SRV"
    ip netns del "$CLI" 2>/dev/null; ip netns del "$SRV" 2>/dev/null
    rm -rf "/etc/netns/$CLI" "/etc/netns/$SRV"
}
trap cleanup EXIT
trap 'echo "interrupted" >&2; exit 2' INT TERM

# ---- topology -------------------------------------------------------------------------------
ip netns del "$CLI" 2>/dev/null; ip netns del "$SRV" 2>/dev/null
ip netns add "$CLI" && ip netns add "$SRV" || { echo "cannot create namespaces" >&2; exit 2; }
for i in 0 1; do
    net=$((77 + i))
    ip link add "c$i" netns "$CLI" type veth peer name "s$i" netns "$SRV" || exit 2
    nsc ip addr add "10.$net.0.1/24" dev "c$i"; nss ip addr add "10.$net.0.2/24" dev "s$i"
    nsc ip link set "c$i" up; nss ip link set "s$i" up
done
nsc ip link set lo up; nss ip link set lo up
shape() { # ns dev rate delay loss
    ip netns exec "$1" tc qdisc add dev "$2" root netem delay "$4" rate "$3" loss "$5" limit 1000
}
shape "$CLI" c0 $P0_RATE $P0_DELAY $P0_LOSS; shape "$SRV" s0 $P0_RATE $P0_DELAY $P0_LOSS
shape "$CLI" c1 $P1_RATE $P1_DELAY $P1_LOSS; shape "$SRV" s1 $P1_RATE $P1_DELAY $P1_LOSS
# A private resolv.conf per namespace (ip netns exec bind-mounts it), so DNS handling is observable.
mkdir -p "/etc/netns/$CLI" "/etc/netns/$SRV"
printf 'nameserver 192.0.2.53\n' >"/etc/netns/$CLI/resolv.conf"
printf 'nameserver 192.0.2.54\n' >"/etc/netns/$SRV/resolv.conf"
cp "/etc/netns/$CLI/resolv.conf" "$OUT/resolv-client.base"

head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' >"$OUT/psk"; chmod 600 "$OUT/psk"
head -c 1048576 /dev/urandom >"$OUT/obj1m"
: >"$OUT/events.tsv"; : >"$OUT/samples.tsv"; : >"$OUT/flows.tsv"

state_snapshot() { # tag -> file with routes and resolv.conf of both namespaces and the host
    {
        echo "## host routes"; ip route show | sort
        echo "## host resolv.conf"; cat /etc/resolv.conf
        echo "## client routes"; nsc ip route show | sort
        echo "## client resolv.conf"; nsc cat /etc/resolv.conf
        echo "## server routes"; nss ip route show | sort
        echo "## server resolv.conf"; nss cat /etc/resolv.conf
    } >"$OUT/state-$1.txt" 2>&1
}
state_snapshot before

# ---- processes -------------------------------------------------------------------------------
start_server() {
    nss ${SRV_CPUS:+taskset -c "$SRV_CPUS"} env RWM_DIAG=1 NO_COLOR=1 "$BIN" run --server --psk-file "$OUT/psk" \
        --bind 0.0.0.0:4433,0.0.0.0:4434 --tun-name rpath0 --tun-addr "$SRV_TUN/24" \
        --protocol-hint "$HINT" ${RATE_LIMIT:+--rate-limit "$RATE_LIMIT"} >>"$OUT/server.log" 2>&1 &
    SRV_PID=$(real_pid "$SRV") || { echo "no engine process in $SRV" >&2; exit 2; }
    echo "$SRV_PID" >"$OUT/server.pid"; pid_check server "$SRV_PID"
}
start_client() {
    echo "=== client start $(now)" >>"$OUT/client.log"
    nsc ${CLI_CPUS:+taskset -c "$CLI_CPUS"} env RWM_DIAG=1 NO_COLOR=1 "$BIN" run --psk-file "$OUT/psk" \
        --bind 0.0.0.0:4433,0.0.0.0:4434 --peer 10.77.0.2:4433,10.78.0.2:4434 \
        --tun-name rpath0 --tun-addr "$CLI_TUN/24" --route "$ROUTE" --dns "$SRV_TUN" \
        --protocol-hint "$HINT" ${RATE_LIMIT:+--rate-limit "$RATE_LIMIT"} >>"$OUT/client.log" 2>&1 &
    CLI_WRAP=$!
    CLI_PID=$(real_pid "$CLI") || { CLI_PID=""; echo "no engine process in $CLI" >&2; return 1; }
    echo "$CLI_PID" >"$OUT/client.pid"; pid_check client "$CLI_PID"
}
wait_tunnel() { # seconds -> 0 when the tunnel carries a ping
    local end=$((SECONDS + $1))
    while [ $SECONDS -lt $end ]; do
        nsc ping -c 1 -W 1 "$SRV_TUN" >/dev/null 2>&1 && return 0
        sleep 1
    done
    return 1
}
drop() { # path on|off
    local op=-I; [ "$2" = off ] && op=-D
    nsc iptables $op INPUT -i "c$1" -j DROP; nsc iptables $op OUTPUT -o "c$1" -j DROP
}

{ echo "mode=$([ $SMOKE = 1 ] && echo smoke || echo full)"; echo "duration_s=$DUR"; echo "baseline_s=$BASELINE_S"
  echo "flow_every_s=$FLOW_EVERY"; echo "iperf_restart_s=$IPERF_RESTART"; echo "bulk_mbit=$BULK_MBIT"
  echo "sat_s=$SAT_S"; echo "cpus=server ${SRV_CPUS:-unpinned}; client ${CLI_CPUS:-unpinned}; load ${LOAD_CPUS:-unpinned}"
  echo "iperf=$(iperf3 --version | head -1)"
  echo "bin=$BIN"; echo "bin_sha256=$(sha256sum "$BIN" | cut -d' ' -f1)"; echo "kernel=$(uname -r)"
  echo "paths=p0 $P0_RATE $P0_DELAY $P0_LOSS; p1 $P1_RATE $P1_DELAY $P1_LOSS (one-way netem per egress)"
  echo "rate_limit=${RATE_LIMIT:-none}"
  echo "hint=$HINT"; echo "content_pps=$CONTENT_PPS"; echo "content_size=$CONTENT_SIZE"
  # CLOCK_MONOTONIC is shared by both namespaces; this turns a packet's send stamp into the epoch of events.tsv
  echo "mono_offset_ns=$(python3 -c 'import time; print(time.time_ns() - time.monotonic_ns())')"
  echo "bin_version=$("$BIN" --version 2>&1 | head -1)"
} >"$OUT/meta.txt"

start_server; sleep 2
if [ "$STARTDOWN" = 1 ]; then
    # One path down at client start. A build that cannot start on one path exits (known-limits);
    # record which and carry on with both paths up.
    drop 1 on; ev startdown_begin path=1
    start_client || true       # a client that exits at once is the "unsupported" case below
    t0=$SECONDS; res=supported
    while alive "$CLI_PID"; do
        [ $((SECONDS - t0)) -ge 45 ] && break
        sleep 1
    done
    if alive "$CLI_PID"; then
        res="supported"
        ev startdown_result "supported (client alive after 45 s with path 1 down)"
        drop 1 off; ev startdown_end path=1
    else
        wait "$CLI_WRAP" 2>/dev/null; rc=$?
        ev startdown_result "unsupported (client exited rc=$rc after $((SECONDS - t0)) s)"
        drop 1 off; ev startdown_end path=1
        state_snapshot afterstartdown
        CLI_PID=""; start_client || exit 2
    fi
else
    ev startdown_result "skipped"
    start_client || exit 2
fi
if ! wait_tunnel 60; then
    ev abort "tunnel never came up"; echo "tunnel never came up (see $OUT/client.log)" >&2
    exit 2
fi

# ---- loads and sampler ------------------------------------------------------------------------
ping_loop() {
    while :; do nsc ping -D -i 1 -W 1 "$SRV_TUN" >>"$OUT/ping.log" 2>&1; sleep 1; done
}
iperf_srv_loop() {
    while :; do
        echo "=== iperf-server start $(now)" >>"$OUT/iperf-server.log"
        nss iperf3 -s -p 5201 -i 1 --forceflush --timestamps="%s " --rcv-timeout 10000 >>"$OUT/iperf-server.log" 2>&1; sleep 1
    done
}
iperf_loop() {
    while :; do
        echo "=== iperf start $(now)" >>"$OUT/iperf.log"
        # --fq-rate paces the socket (SO_MAX_PACING_RATE): a stall is not made up afterwards, unlike -b,
        # which throttles on the cumulative average and sends 21-40 Mbit/s to catch up.
        nsc iperf3 -c "$SRV_TUN" -p 5201 -t "$IPERF_RESTART" --fq-rate "${BULK_MBIT}M" -i 1 --forceflush --timestamps="%s " \
            --connect-timeout 5000 >>"$OUT/iperf.log" 2>&1
        sleep 1
    done
}
http_srv() { nss python3 -m http.server 8080 --bind "$SRV_TUN" -d "$OUT" >/dev/null 2>&1; }
flow_loop() {
    local next s r rc
    next=$(now)
    while :; do
        s=$(now)
        r=$(nsc curl -s -o /dev/null -m 60 -w '%{http_code}\t%{size_download}\t%{time_total}' \
            "http://$SRV_TUN:8080/obj1m" 2>/dev/null); rc=$?
        printf '%s\t%s\t%s\n' "$s" "$rc" "${r:-0	0	0}" >>"$OUT/flows.tsv"
        next=$(awk -v n="$next" -v e="$FLOW_EVERY" -v c="$(now)" 'BEGIN{n+=e; printf "%.6f", (n<c?c:n)}')
        sleep_until "$next"
    done
}
pressure_sampler() { # every 10 s: ts, then the host's /proc/pressure/cpu "some" line (avg10 avg60 avg300 total)
    local l
    while :; do
        l=$(sed -n 's/^some //p' /proc/pressure/cpu 2>/dev/null)
        printf '%s\t%s\n' "$(now)" "${l:-unavailable}" >>"$OUT/pressure.tsv"
        sleep 10
    done
}
sampler() { # every 10 s: ts role pid rss_kb cpu_pct fds threads   (or: ts role pid dead)
    local role pid ts j rss fds thr
    declare -A pj pt
    while :; do
        for role in server client; do
            pid=$(cat "$OUT/$role.pid" 2>/dev/null); ts=$(now)
            if [ -n "$pid" ] && [ -r "/proc/$pid/stat" ]; then
                j=$(awk '{print $14+$15}' "/proc/$pid/stat" 2>/dev/null)
                rss=$(awk '/^VmRSS/{print $2}' "/proc/$pid/status" 2>/dev/null)
                thr=$(awk '/^Threads/{print $2}' "/proc/$pid/status" 2>/dev/null)
                fds=$(ls "/proc/$pid/fd" 2>/dev/null | wc -l)
                cpu=$(awk -v j="$j" -v pj="${pj[$role:$pid]:-}" -v t="$ts" -v pt="${pt[$role:$pid]:-}" \
                    'BEGIN{ if (pj=="") print "0.0"; else printf "%.1f", (j-pj)/100/(t-pt)*100 }')
                pj[$role:$pid]=$j; pt[$role:$pid]=$ts
                printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$ts" "$role" "$pid" "${rss:-0}" "$cpu" "$fds" "${thr:-0}" >>"$OUT/samples.tsv"
            else
                printf '%s\t%s\t%s\tdead\n' "$ts" "$role" "${pid:--}" >>"$OUT/samples.tsv"
            fi
        done
        sleep 10
    done
}
content_loop() { # segments of CONTENT_SEG_S, one port each (a late packet of one is not read by the next), until 15 s before the end
    local k=0 left seg port base rp
    while :; do
        left=$(awk -v e="$((${T0%.*} + DUR - 15))" -v c="$(now)" 'BEGIN{printf "%d", e-c}')
        [ "$left" -ge 30 ] || break
        seg=$CONTENT_SEG_S; [ "$left" -lt "$seg" ] && seg=$left
        port=$((5300 + k + 1)); base="$OUT/content-$k"
        nss python3 "$HERE/content_stream.py" recv "$port" $((seg + 40)) "$base-recv.txt" >"$base-recv.log" 2>&1 &
        rp=$!; sleep 1
        ev content_seg "k=$k port=$port secs=$seg"
        # the sender stops 8 s short of the segment: end markers (1 s) and the receiver's 5 s drain fit in the rest
        nsc python3 "$HERE/content_stream.py" send "$SRV_TUN" "$port" "$CONTENT_PPS" "$CONTENT_SIZE" $((seg - 8)) "$base-sent.txt" >"$base-send.log" 2>&1
        if [ ! -s "$base-sent.txt" ]; then ev content_seg_failed "k=$k (sender gave no result, see content-$k-send.log)"; kill "$rp" 2>/dev/null; sleep 5; fi
        wait "$rp" 2>/dev/null
        k=$((k + 1))
    done
}
ping_loop & BG+=($!)
iperf_srv_loop & BG+=($!)
http_srv & BG+=($!)
sleep 1
iperf_loop & IPERF_PID=$!; BG+=($IPERF_PID)
flow_loop & BG+=($!)
T0=$(now); ev run_start "duration=$DUR"
if [ "$CONTENT_PPS" -gt 0 ]; then content_loop & CONTENT_BG=$!; BG+=($CONTENT_BG); fi
sampler & BG+=($!)
pressure_sampler & BG+=($!)

# ---- fault schedule ----------------------------------------------------------------------------
while read -r t kind arg dur; do
    [ -n "${t:-}" ] || continue
    sleep_until "$(awk -v a="$T0" -v t="$t" 'BEGIN{printf "%.3f", a+t}')"
    case "$kind" in
        single) drop "$arg" on; ev outage_start "path=$arg dur=$dur"; sleep "$dur"
                drop "$arg" off; ev outage_end "path=$arg" ;;
        both)   drop 0 on; drop 1 on; ev both_start "dur=$dur"; sleep "$dur"
                drop 0 off; drop 1 off; ev both_end "" ;;
        kill)   kill -KILL "$CLI_PID"; ev client_kill "pid=$CLI_PID"; wait "$CLI_WRAP" 2>/dev/null
                # A SIGKILLed client cannot restore resolv.conf: record that, then put the baseline back
                # (the operator's repair) so the final graceful stop is judged on its own.
                if ! cmp -s "/etc/netns/$CLI/resolv.conf" "$OUT/resolv-client.base"; then
                    ev resolv_stale_after_kill "client resolv.conf not restored after SIGKILL"
                    cp "$OUT/resolv-client.base" "/etc/netns/$CLI/resolv.conf"
                fi
                sleep 1; start_client || exit 2; ev client_restart "pid=$CLI_PID" ;;
    esac
done < <(sched)
sleep_until "$(awk -v a="$T0" -v d="$DUR" 'BEGIN{printf "%.3f", a+d}')"

# ---- end ---------------------------------------------------------------------------------------
alive "$SRV_PID" && sa=1 || sa=0; alive "$CLI_PID" && ca=1 || ca=0
ev run_end "server_alive=$sa client_alive=$ca"
if [ "$SAT_S" -gt 0 ] && [ "$ca" = 1 ] && [ "$sa" = 1 ]; then
    # Saturating row: the held load stops, the queue drains, then an unlimited TCP flow with both paths up.
    # The ping, sampler and flow loops keep running; score.py reports the ping under it (INFO).
    kill "$IPERF_PID" 2>/dev/null; ns_kill "$CLI" iperf3; sleep 15
    ev sat_start "dur=$SAT_S"
    nsc iperf3 -c "$SRV_TUN" -p 5201 -t "$SAT_S" -i 1 --forceflush --timestamps="%s " --connect-timeout 5000 >"$OUT/iperf-sat.log" 2>&1
    ev sat_end ""
fi
[ -n "${CONTENT_BG:-}" ] && wait "$CONTENT_BG" 2>/dev/null   # it stops itself 15 s before the end; its last segment is done by now
for p in "${BG[@]}"; do kill "$p" 2>/dev/null; done; BG=()
ns_kill "$CLI" python3
ns_kill "$CLI" iperf3; ns_kill "$SRV" iperf3; ns_kill "$SRV" python3
# Graceful stop: the client must give back its routes and resolv.conf.
[ "$ca" = 1 ] && { kill -TERM "$CLI_PID"; for _ in $(seq 20); do alive "$CLI_PID" || break; sleep 1; done; }
alive "$CLI_PID" && { ev client_term_timeout ""; kill -KILL "$CLI_PID"; }
[ "$sa" = 1 ] && { kill -TERM "$SRV_PID"; for _ in $(seq 20); do alive "$SRV_PID" || break; sleep 1; done; }
alive "$SRV_PID" && { ev server_term_timeout ""; kill -KILL "$SRV_PID"; }
sleep 1
state_snapshot after
grep -a -E '\[DIAG\]|\[RJ\]' "$OUT/client.log" >"$OUT/diag-client.log"
grep -a -E '\[DIAG\]|\[RJ\]' "$OUT/server.log" >"$OUT/diag-server.log"

python3 "$HERE/score.py" "$OUT" | tee "$OUT/score.txt"
exit "${PIPESTATUS[0]}"

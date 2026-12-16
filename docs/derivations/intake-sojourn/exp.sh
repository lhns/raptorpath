#!/bin/bash
# Standing-queue diagnosis: one load point on the soak topology (tools/soak/soak.sh), 1 s samples.
#   exp.sh BIN OUTDIR NPATHS LOAD(18M | 0 = unlimited) DUR [OUTAGE_AT OUTAGE_DUR]
# Env: HINT (protocol hint, default auto), IPERF_ARGS (extra iperf3 client args, e.g. -R for a download),
#      P0_RATE / P0_DELAY (p0's netem rate and one-way delay, default 20mbit / 20ms), OPATH (outage leg), TXQLEN (rpath0 txqueuelen, client), NETEM_LIMIT (default 1000), SQ_TUNCHAN (diag build).
set -uo pipefail
BIN=$1; OUT=$2; NP=$3; LOAD=$4; DUR=$5; OAT=${6:-0}; ODUR=${7:-0}
mkdir -p "$OUT"; : >"$OUT/samples.txt"
CLI=sq-cli; SRV=sq-srv; LIM=${NETEM_LIMIT:-1000}
nsc() { ip netns exec "$CLI" "$@"; }
nss() { ip netns exec "$SRV" "$@"; }
die() { echo "ABORT: $*" | tee -a "$OUT/meta.txt"; pkill -f -- "-bin run"; ip netns del $CLI; ip netns del $SRV; exit 2; }
ip netns del $CLI 2>/dev/null; ip netns del $SRV 2>/dev/null
ip netns add $CLI; ip netns add $SRV
for i in 0 1; do
  net=$((77 + i))
  ip link add "c$i" netns $CLI type veth peer name "s$i" netns $SRV
  nsc ip addr add "10.$net.0.1/24" dev "c$i"; nss ip addr add "10.$net.0.2/24" dev "s$i"
  nsc ip link set "c$i" up; nss ip link set "s$i" up
done
nsc ip link set lo up; nss ip link set lo up
shape() { ip netns exec "$1" tc qdisc add dev "$2" root netem delay "$4" rate "$3" loss "$5" limit $LIM || die "tc $2"; }
P0R=${P0_RATE:-20mbit}; P0D=${P0_DELAY:-20}ms
shape $CLI c0 $P0R $P0D 0.5%; shape $SRV s0 $P0R $P0D 0.5%
shape $CLI c1 10mbit 40ms 1%;   shape $SRV s1 10mbit 40ms 1%
head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' >"$OUT/psk"; chmod 600 "$OUT/psk"
if [ "$NP" = 2 ]; then SB=0.0.0.0:4433,0.0.0.0:4434; PEER=10.77.0.2:4433,10.78.0.2:4434
else SB=0.0.0.0:4433; PEER=10.77.0.2:4433; fi
nss env RWM_DIAG=1 NO_COLOR=1 "$BIN" run --server --psk-file "$OUT/psk" --bind $SB \
  --tun-name rpath0 --tun-addr 10.99.0.1/24 --protocol-hint ${HINT:-auto} >"$OUT/server.log" 2>&1 &
sleep 2
nsc env RWM_DIAG=1 NO_COLOR=1 "$BIN" run --psk-file "$OUT/psk" --bind $SB --peer $PEER \
  --tun-name rpath0 --tun-addr 10.99.0.2/24 --protocol-hint ${HINT:-auto} >"$OUT/client.log" 2>&1 &
up=0; for _ in $(seq 60); do nsc ping -c1 -W1 10.99.0.1 >/dev/null 2>&1 && { up=1; break; }; sleep 1; done
[ $up = 1 ] || die "tunnel never came up"
pid_in() { for p in $(ip netns pids "$1"); do [ "$(readlink /proc/$p/exe 2>/dev/null)" = "$BIN" ] && echo $p; done | head -1; }
CPID=$(pid_in $CLI); SPID=$(pid_in $SRV)
[ -n "$CPID" ] && [ -n "$SPID" ] || die "pids"
[ -n "${TXQLEN:-}" ] && nsc ip link set rpath0 txqueuelen "$TXQLEN"
{ echo "nproc=$(nproc) cpu.max=$(cat /sys/fs/cgroup/cpu.max 2>/dev/null) cpuset=$(cat /sys/fs/cgroup/cpuset.cpus.effective 2>/dev/null)"
  echo "np=$NP load=$LOAD dur=$DUR outage=$OAT/$ODUR opath=${OPATH:-0} netem_limit=$LIM p0=$P0R/$P0D iperf_args=${IPERF_ARGS:-} txqlen=${TXQLEN:-default} tunchan=${SQ_TUNCHAN:-4096}"
  nsc ip -d link show rpath0; nsc tc qdisc show dev rpath0; echo "default_qdisc=$(cat /proc/sys/net/core/default_qdisc)"
  for d in c0 c1; do nsc tc qdisc show dev $d; done; for d in s0 s1; do nss tc qdisc show dev $d; done
  echo "idle ping:"; nsc ping -c 5 -i 0.2 10.99.0.1 | tail -1
} >"$OUT/meta.txt" 2>&1
nsc nstat -n >/dev/null; nss nstat -n >/dev/null
nss iperf3 -s -p 5201 -1 >"$OUT/iperf-server.log" 2>&1 &
sleep 2
nsc ping -D -i 0.2 -W 10 -c $(( (DUR + 12) * 5 )) 10.99.0.1 >"$OUT/ping.log" 2>&1 &
PINGP=$!
sleep 2
if [ "$LOAD" = 0 ]; then B=(); else B=(-b "$LOAD"); fi
nsc iperf3 -c 10.99.0.1 -p 5201 -t "$DUR" "${B[@]}" ${IPERF_ARGS:-} -i 1 -J >"$OUT/iperf.json" 2>"$OUT/iperf.err" &
IP=$!
T0=$(date +%s)
declare -A pj
thr() { # pid tag -> "tag:proc% tag:maxthread%(name)"
  local p=$1 tag=$2 tot=0 mx=0 mn="" t j k d
  for t in /proc/$p/task/*; do
    k=${t##*/}; j=$(awk '{print $14+$15}' $t/stat 2>/dev/null) || continue
    d=$(( j - ${pj[$tag$k]:-$j} )); pj[$tag$k]=$j; tot=$((tot + d))
    [ $d -gt $mx ] && { mx=$d; mn=$(cat $t/comm); }
  done
  echo "$tag=${tot}j max_thr=${mx}j($mn)"
}
thr $CPID c >/dev/null; thr $SPID s >/dev/null
for s in $(seq "$DUR"); do
  ts=$(date +%s.%N)
  el=$(( $(date +%s) - T0 ))
  if [ "$OAT" -gt 0 ] && [ "$el" -eq "$OAT" ] && [ ! -e "$OUT/.odone" ]; then
    touch "$OUT/.odone"; echo "### OUTAGE_START $ts" >>"$OUT/samples.txt"
    nsc iptables -I INPUT -i c${OPATH:-0} -j DROP; nsc iptables -I OUTPUT -o c${OPATH:-0} -j DROP
    ( sleep "$ODUR"; nsc iptables -D INPUT -i c${OPATH:-0} -j DROP; nsc iptables -D OUTPUT -o c${OPATH:-0} -j DROP; echo "### OUTAGE_END $(date +%s.%N)" >>"$OUT/samples.txt" ) &
  fi
  {
    echo "### t=$ts el=$el $(thr $CPID c) $(thr $SPID s) load=$(cut -d" " -f1 /proc/loadavg) psi=$(head -1 /proc/pressure/cpu | cut -d" " -f2)"
    for d in c0 c1; do echo "tc $d $(nsc tc -s qdisc show dev $d | grep -E 'Sent|backlog' | tr '\n' ' ' | tr -s ' ')"; done
    for d in s0 s1; do echo "tc $d $(nss tc -s qdisc show dev $d | grep -E 'Sent|backlog' | tr '\n' ' ' | tr -s ' ')"; done
    echo "tun $(nsc ip -s link show rpath0 | tr -s ' ' | tr '\n' ' ')"
    echo "tunq $(nsc tc -s qdisc show dev rpath0 | grep -E 'Sent|backlog' | tr '\n' ' ' | tr -s ' ')"
    echo "ss $(nsc ss -tniH dst 10.99.0.1 | tr '\n' ' ' | tr -s ' ')"
    echo "sss $(nss ss -tniH dst 10.99.0.2 | tr '\n' ' ' | tr -s ' ')"
    echo "udpc $(nsc ss -uamnH | tr '\n' ' ' | tr -s ' ')"
    echo "udps $(nss ss -uamnH | tr '\n' ' ' | tr -s ' ')"
  } >>"$OUT/samples.txt"
  sleep 0.7
done
wait $IP
sleep 4
kill $PINGP 2>/dev/null
{ echo "## client nstat"; nsc nstat -a 2>/dev/null | grep -E "TcpRetrans|TcpExtTCPLostRetransmit|SpuriousRTO|DSACK|TCPTimeouts|TcpOutSegs|UdpRcvbufErrors|UdpSndbufErrors|UdpInErrors"
  echo "## server nstat"; nss nstat -a 2>/dev/null | grep -E "TcpRetrans|DSACK|UdpRcvbufErrors|UdpSndbufErrors|UdpInErrors|TcpExtTCPOFOQueue"
  echo "## client rpath0"; nsc ip -s link show rpath0; echo "## server rpath0"; nss ip -s link show rpath0
} >"$OUT/end.txt" 2>&1
kill $CPID $SPID 2>/dev/null; sleep 2; kill -9 $CPID $SPID 2>/dev/null
ip netns del $CLI; ip netns del $SRV
echo "done $OUT"

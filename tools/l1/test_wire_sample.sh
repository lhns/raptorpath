#!/bin/bash
for _v in $(compgen -e | grep -E '^(LD_BIN_SHA_|LD_BIN_PREBUILT_|LD_PIN_|LD_RUN_|LD_REHEARS|LD_HARD$|LD_PLAN$|LD_OB_REG$|LD_PRIOR_TOOLS$|LD_MACHINE$)'); do unset "$_v"; done  # Amendment 1: no launch env leaks into a test (hermetic.py is the python twin)
# wire_sample.sh offline: the WIRE line on a real tc capture (the same one test_topo.sh pins truth_compute on), an unreadable counter writes nothing, a non-rp namespace is refused.
cd "$(dirname "$0")" || exit 1
FAIL=0
WIRE_SAMPLE_LIB=1 source ./wire_sample.sh; set +euo pipefail
EGR='filter protocol all pref 49152 matchall chain 0 handle 0x1 not_in_hw (rule hit 67444) action order 1: gact action pass random type none pass val 0 index 1 ref 1 bind 1 Action statistics: Sent 219157052 bytes 178743 pkt (dropped 0, overlimits 0 requeues 0) backlog 0b 0p requeues 0'
Q='qdisc netem 84c1: root refcnt 7 limit 1000 delay 1ms loss gemodel p 0.05% r 50% 1-h 100% 1-k 0% rate 1Gbit seed 42  Sent 218953955 bytes 178579 pkt (dropped 72, overlimits 0 requeues 0)   backlog 0b 0p requeues 0 '
got=$(wire_line 1764669600.250 1 cli1 "$EGR" "$Q")
want='WIRE epoch=1764669600.250 leg=1 egress=178743 lost=164'
[[ "$got" == "$want" ]] && echo "ok    wire_line: egress and lost, cumulative, on a real capture ($want)" || { echo "FAIL  wire_line: got '$got' want '$want'"; FAIL=1; }
got=$(wire_line 1.000 0 cli0 "" "$Q")
[[ -z "$got" ]] && echo "ok    wire_line: an absent egress counter writes no sample (never a zero)" || { echo "FAIL  wire_line absent counter: '$got'"; FAIL=1; }
got=$(wire_line 1.000 0 cli0 "$EGR" "")
[[ -z "$got" ]] && echo "ok    wire_line: an absent netem block writes no sample" || { echo "FAIL  wire_line absent netem: '$got'"; FAIL=1; }
out=$(bash ./wire_sample.sh host0 /dev/null 1 eth0 2>&1); rc=$?
[[ "$rc" != 0 && "$out" == *REFUSED* ]] && echo "ok    wire_sample.sh: a namespace that is not rp-* is refused" || { echo "FAIL  wire_sample.sh namespace guard: rc=$rc $out"; FAIL=1; }
grep -v '^ *#' wire_sample.sh | grep -qE '(tc +(qdisc|filter|class) +(add|del|change|replace)|ip +link|iptables|nft |ufw|systemctl|sshd)' \
    && { echo "FAIL  wire_sample.sh contains a mutating or host-level command"; FAIL=1; } || echo "ok    wire_sample.sh is read-only (no tc change, no link, firewall or sshd command)"
# the REAL sampler loop (set -euo pipefail inside lib.sh, one netns exec per sample) against a stub `ip` / `tc` on PATH: the loop must survive a client log with no [DIAG] line yet, write WIRE lines for both legs
# every sample, and start writing TICK lines once the log has a tick. A sampler that dies after one sample (a grep that finds nothing under set -e) writes one sample and fails this.
STUB=$(mktemp -d); trap 'rm -rf "$STUB"' EXIT
cat > "$STUB/ip" <<'IPEOF'
#!/bin/bash
# stub `ip netns exec <ns> <cmd>...`: runs <cmd> (the namespace is not real)
[ "$1 $2" = "netns exec" ] || exit 1
shift 3
exec "$@"
IPEOF
cat > "$STUB/tc" <<'TCEOF'
#!/bin/bash
# stub tc: counters grow by 100 datagrams per call of the filter read (lost grows by 5 per call)
n=$(cat "$STUB_CNT" 2>/dev/null || echo 0)
case "$*" in
  *"filter show"*) n=$((n+1)); echo $n > "$STUB_CNT"; echo "filter protocol all pref 49152 matchall chain 0 handle 0x1 not_in_hw (rule hit $((1000+n))) action order 1: gact action pass random type none pass val 0 index 1 ref 1 bind 1 Action statistics: Sent 1000000 bytes $((10000+n*100)) pkt (dropped 0, overlimits 0 requeues 0) backlog 0b 0p requeues 0" ;;
  *"qdisc show"*) echo "qdisc clsact ffff: parent ffff:fff1"; echo "qdisc netem 84c1: root refcnt 7 limit 1000 delay 1ms loss 5% Sent 900000 bytes $((10000+n*95)) pkt (dropped 5, overlimits 0 requeues 0)   backlog 0b 0p requeues 0 " ;;
esac
TCEOF
chmod +x "$STUB/ip" "$STUB/tc"
: > "$STUB/c.log"; : > "$STUB/wire.txt"
STUB_CNT="$STUB/cnt" PATH="$STUB:$PATH" WIRE_TICK_LOG="$STUB/c.log" bash ./wire_sample.sh rp-stub "$STUB/wire.txt" 0.1 cli0 cli1 > "$STUB/err" 2>&1 &
SP=$!
sleep 1.5
echo "[DIAG] t=0.3s win=1" >> "$STUB/c.log"; sleep 0.2; echo "[DIAG] t=0.5s win=1" >> "$STUB/c.log"
sleep 3.0
alive=1; kill -0 $SP 2>/dev/null || alive=0
kill -TERM $SP 2>/dev/null; wait $SP 2>/dev/null
nw0=$(grep -c "^WIRE .* leg=0 " "$STUB/wire.txt"); nw1=$(grep -c "^WIRE .* leg=1 " "$STUB/wire.txt"); nt=$(grep -c "^TICK " "$STUB/wire.txt")
[[ "$alive" = 1 && "$nw0" -ge 4 && "$nw1" -ge 4 ]] && echo "ok    the real loop outlives a client log with no [DIAG] line (leg 0: $nw0, leg 1: $nw1 samples in 4.5 s at 0.1 s)" || { echo "FAIL  sampler died or wrote too few samples: alive=$alive leg0=$nw0 leg1=$nw1 $(cat "$STUB/err")"; FAIL=1; }
[[ "$nt" -ge 2 ]] && echo "ok    TICK lines start once the log holds a [DIAG] tick ($nt)" || { echo "FAIL  no TICK lines after the log gained a [DIAG] line ($nt)"; FAIL=1; }
python3 - "$STUB/wire.txt" <<'PYEOF' && echo "ok    the sidecar's egress and lost are cumulative and non-decreasing on both legs" || { echo "FAIL  sidecar counters not monotone"; FAIL=1; }
import re, sys
last = {}
for ln in open(sys.argv[1]):
    m = re.match(r"WIRE epoch=([\d.]+) leg=(\d) egress=(\d+) lost=(\d+)", ln)
    if m:
        k = m.group(2); v = (float(m.group(1)), int(m.group(3)), int(m.group(4)))
        if k in last and (v[0] < last[k][0] or v[1] < last[k][1] or v[2] < last[k][2]): sys.exit(1)
        last[k] = v
sys.exit(0 if len(last) == 2 else 1)
PYEOF
# a namespace that cannot be read (ip fails): the sampler gives up after WIRE_MAX_BAD consecutive empty reads (exit 3), writing no rows
mkdir -p "$STUB/bad"; printf '#!/bin/sh
exit 1
' > "$STUB/bad/ip"; chmod +x "$STUB/bad/ip"
PATH="$STUB/bad:$PATH" WIRE_MAX_BAD=3 bash ./wire_sample.sh rp-stub "$STUB/wire2.txt" 0.1 cli0 > "$STUB/err2" 2>&1 &
BP=$!
for _i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do kill -0 $BP 2>/dev/null || break; sleep 0.5; done
kill -0 $BP 2>/dev/null && { kill -TERM $BP 2>/dev/null; rc=running; } || { wait $BP; rc=$?; }
[[ "$rc" = 3 && ! -s "$STUB/wire2.txt" ]] && echo "ok    an unreadable namespace ends the sampler after WIRE_MAX_BAD empty reads (exit 3, no rows written)" || { echo "FAIL  unreadable-namespace exit (rc=$rc)"; FAIL=1; }
exit $FAIL

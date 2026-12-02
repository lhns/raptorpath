#!/bin/bash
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
exit $FAIL

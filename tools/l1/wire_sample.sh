#!/bin/bash
# The windowed-truth sampler (guard-offbulk 6.1, the loss-feed member's windowed clause): one `WIRE` line per leg per sample, read from the rp netns's own tc counters
# (the clsact egress counter and the netem qdisc of lib.sh `truth_line`: egress datagrams and lost = egress - netem sent - backlog, cumulative).
#
#   wire_sample.sh <ns> <out-file> <interval-s> <dev> [<dev> ...]      runs until killed; legs are numbered in the order of the devs
#   WIRE epoch=<unix s, 3 decimals> leg=<i> egress=<cum datagrams> lost=<cum datagrams>
#
# With WIRE_TICK_LOG=<client log> it also writes `TICK epoch=<wall> t=<latest [DIAG] t= of that log>` after each sample (the clock alignment, see offbulk_windows.py).
# READ-ONLY: `ip netns exec <ns> tc -s ... show` only; never a tc change, never the host's interface, firewall or sshd. All legs are read in ONE netns exec (egress counter and netem block of a leg back to back, so
# the two cannot straddle a sample). A sample with an unreadable counter is skipped, not written as zero (the reader treats a leg with no samples as UNREAD, never a pass). The file is append-only, one write per line.
# Sourced with WIRE_SAMPLE_LIB=1 it only defines wire_line (the offline test feeds it captured tc text).
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib.sh
. "$HERE/lib.sh"
set +e +o pipefail      # lib.sh sets -euo pipefail: a sampler must outlive a grep that finds nothing (no [DIAG] yet) and a tc read that fails once

# wire_line <epoch> <leg> <dev> <egress-filter-text> <netem-qdisc-text>: the WIRE line, nothing when a counter is unreadable.
wire_line() {
    local line
    line=$(truth_compute "$2" "$3" "$4" "$5" "-")
    awk -v ep="$1" -v leg="$2" '{
        eg = ""; lo = ""
        for (i = 1; i <= NF; i++) { if ($i ~ /^egress_dgrams=/) eg = substr($i, 15); if ($i ~ /^lost=/) lo = substr($i, 6) }
        if (eg ~ /^[0-9]+$/ && lo ~ /^-?[0-9]+$/) printf "WIRE epoch=%s leg=%s egress=%s lost=%d\n", ep, leg, eg, (lo < 0 ? 0 : lo)
    }' <<< "$line"
}

# wire_read <ns> <dev>...: one netns exec reading every leg: `@@DEV <dev>`, the egress filter text, `@@Q`, the qdisc text (clsact block removed as qdisc_stats_netem does).
wire_read() {
    local ns="$1"; shift
    ip netns exec "$ns" sh -c 'for d in "$@"; do echo "@@DEV $d"; tc -s filter show dev "$d" egress 2>/dev/null; echo "@@Q"; tc -s qdisc show dev "$d" 2>/dev/null | awk '"'"'/^qdisc /{ skip = ($2 == "clsact") } !skip'"'"'; done' _ "$@" 2>/dev/null
}

# wire_emit <epoch> <dev>...: reads once and prints the WIRE lines.
wire_emit() {
    local ep="$1"; shift
    local snap dev egr q mode li=0
    snap=$(wire_read "$NS_W" "$@")
    dev=""; egr=""; q=""; mode=""
    while IFS= read -r ln; do
        case "$ln" in
            "@@DEV "*) if [ -n "$dev" ]; then wire_line "$ep" "$li" "$dev" "$egr" "$q"; li=$((li + 1)); fi; dev="${ln#@@DEV }"; egr=""; q=""; mode=e ;;
            "@@Q") mode=q ;;
            *) if [ "$mode" = e ]; then egr="$egr$ln "; elif [ "$mode" = q ]; then q="$q$ln "; fi ;;
        esac
    done <<< "$snap"
    [ -n "$dev" ] && wire_line "$ep" "$li" "$dev" "$egr" "$q"
}

[ -n "${WIRE_SAMPLE_LIB:-}" ] && return 0 2>/dev/null
ns="$1"; out="$2"; every="$3"; shift 3
[ -n "$ns" ] && [ -n "$out" ] && [ "$#" -gt 0 ] || { echo "usage: wire_sample.sh <ns> <out> <interval-s> <dev>..." >&2; exit 2; }
guard_ns "$ns"
NS_W="$ns"
bad=0; max_bad="${WIRE_MAX_BAD:-20}"
while :; do
    ep=$(date +%s.%N | cut -c1-14)
    o=$(wire_emit "$ep" "$@")
    if [ -n "$o" ]; then printf '%s\n' "$o" >> "$out"; bad=0; else bad=$((bad + 1)); [ "$bad" -lt "$max_bad" ] || { echo "wire_sample: $bad consecutive unreadable reads of $ns: exiting (no sidecar rows, never a guess)" >&2; exit 3; }; fi
    # the clock alignment: the engine's [DIAG] lines carry no wall stamp, so note the latest tick the client log holds, with the wall clock at this read (offbulk_windows.tick_offset takes the minimum of wall - t)
    if [ -n "${WIRE_TICK_LOG:-}" ]; then
        tk=$(tail -c 30000 "$WIRE_TICK_LOG" 2>/dev/null | grep -a '^\[DIAG\] t=' | tail -n 1 | sed -n 's/^\[DIAG\] t=\([0-9.]*\)s.*/\1/p') || true
        [ -n "$tk" ] && printf 'TICK epoch=%s t=%s\n' "$(date +%s.%N | cut -c1-14)" "$tk" >> "$out"
    fi
    sleep "$every"
done

#!/bin/bash
# Leg-rejoin guard, stage T (docs/derivations/rejoin-vm-guard-registration.md 3, vm-batch-1-registration.md 3.3 on seats B and S): the tunnel itself.
#
#   sudo env LD_BIN_B=<bin> LD_SHA_B=<sha256> LD_BIN_S=<bin> LD_SHA_S=<sha256> LD_OUTDIR=<dir> LD_TAG=<tag> [LD_SMOKE=1] bash tun_rj_battery.sh
#
# Transfer rows (plan_rejoin.py t-pairs): cell c2, hints auto and realtime, seats B and S, ONE tunnel bring-up per (seat, hint) with 5 transfers of 100 MB at seed 42 (tun_bulk.sh: kernel TCP inside the tunnel, `raptorpath run` on
# both ends, no --window-reliable, info-level logs, RWM_DIAG=1 so the `[RJ]` readout is printed where the build has it): 4 invocations, 20 transfers. The smoke is one invocation per seat at auto with 1 transfer.
# Mixed-version rows: B as client against S as server, then S as client against B as server (tun_bulk.sh with RWM_BIN_SRV, ONE tunnel attempt group each: 3 bring-up attempts): neither tunnel comes up. The refusal is READ from the
# logs of both ends, never assumed: `protocol version mismatch: expected <v>, got <w>` (the engine's own handshake text) and `[RJ] ... refused=<n>` where printed.
# Ledger lines (the scorer s_rejoin_t.py reads them; tun_bulk.sh's own lines TUNARM / TUNSHA / TUNMTU / TUNPIPE / TUNCAD / TUNREP / TUNARM-DONE / TUN-BRINGUP-FAIL follow their header verbatim):
#   TRJSEAT seat=<B|S> hint=<h>                   before each transfer invocation          TRJEND seat=.. hint=.. rc=<n>      after it
#   TRJRJ seat=.. hint=.. cli=<n|-> srv=<n|->     the `[RJ]` refused= of the LAST [RJ] line of each end's log (`-`: no [RJ] line)
#   TRJMACH seat=.. hint=.. cli_gate=<0|1|-> srv_gate=.. cli_cc=<bbr_rs|bbr|both|-> srv_cc=..    the machine each end ran: [GATES] RWM_HOFF_GATE and the controller echo (rows run the shipped default, tun_bulk.sh machine `default`: the
#                                                 scorer voids (VOID-MACHINE-ROW) an invocation that is not the `new` machine: gate 1, bbr_rs; plan id rjT in the battery's machine table)
#   TRJMIX cli=<seat> srv=<seat>                  before each mixed attempt
#   TRJMIXREAD cli=.. srv=.. up=<0|1> reps=<n> mismatch_cli=<n> mismatch_srv=<n> text=<first mismatch line, spaces as _ | -> rj_cli=<n|-> rj_srv=<n|->
#   TRJDONE, then LD-BATTERY-DONE
# A seat whose binary does not hash to its pin or whose identity strings fail is ABORT-SEAT / ABORT-SHA (exit 5), nothing runs. A bring-up failure of a TRANSFER invocation is recorded by tun_bulk.sh and read by the scorer
# (ABORT-BRINGUP-T): it is not an abort here, the other invocations still run so the stage reports everything it saw.
set -uo pipefail
[ "$(id -u)" -eq 0 ] || { echo "must be root"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || { echo "ABORT-CD $HERE"; exit 3; }
source ./lib_battery.sh
declare -F crlf_guard >/dev/null || { echo "ABORT-LIB lib_battery.sh did not load"; exit 3; }
crlf_guard lib.sh lib_battery.sh tun_rj_battery.sh tun_bulk.sh plan_rejoin.py s_rejoin_t.py
OUTDIR="${LD_OUTDIR:?LD_OUTDIR}"
TAG="${LD_TAG:-ld}"
TMPD="${LD_TMPD:-/tmp}"
OUT="$OUTDIR/${TAG}.log"
DDIR="$OUTDIR/diag-${TAG}"
mkdir -p "$OUTDIR" "$DDIR"
: > "$OUT" 2>/dev/null || { echo "ABORT-SENTINEL-UNWRITABLE $OUT"; exit 3; }
LB_TAG=tun_rj_battery
LB_LOG="$OUT"
SMOKE="${LD_SMOKE:-0}"
if [ "$SMOKE" = "1" ]; then TREPS="$(python3 ./plan_rejoin.py t-reps smoke)"; else TREPS="$(python3 ./plan_rejoin.py t-reps)"; fi
TBYTES="$(python3 ./plan_rejoin.py t-bytes)"; MBYTES="$(python3 ./plan_rejoin.py t-bytes mixed)"; TSEED="$(python3 ./plan_rejoin.py t-seed)"

# the seats: file, sha against the pin, identity strings (plan_rejoin.py strings: S carries the `[RJ]` readout, B none)
for _seat in B S; do
  _bv="LD_BIN_$_seat"; _sv="LD_SHA_$_seat"
  [ -n "${!_bv:-}" ] && [ -n "${!_sv:-}" ] || { _lb_say "ABORT-SHA plan rejoin stage T seat $_seat: $_bv / $_sv unset"; exit 5; }
  preflight_binary "${!_bv}" "RWM_STORE"
  [ "$(sha256sum "${!_bv}" | cut -d' ' -f1)" = "${!_sv}" ] || { _lb_say "ABORT-SHA plan rejoin stage T seat $_seat: ${!_bv} does not hash to its pin ${!_sv}"; exit 5; }
  while read -r _kind _str; do
    case "$_kind" in
      need) grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan rejoin stage T seat $_seat: the binary has no '$_str' string"; exit 5; } ;;
      forbid) ! grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan rejoin stage T seat $_seat: the binary carries '$_str'"; exit 5; } ;;
    esac
  done < <(python3 ./plan_rejoin.py strings "$_seat")
done
[ "${LD_BIN_B}" != "${LD_BIN_S}" ] || { _lb_say "ABORT-SHA plan rejoin stage T: B and S are the same path"; exit 5; }
if pgrep -x raptorpath >/dev/null 2>&1; then _lb_say "BUSY: raptorpath already running -- aborting"; exit 3; fi

DEFAULT_TOML="$OUTDIR/tun-rj-default.toml"
printf '# rejoin stage T: the transfer rows load this file; it sets no object-mode key\n' > "$DEFAULT_TOML"
strip_ansi() { sed 's/\x1b\[[0-9;]*m//g'; }
rj_refused() { # log -> the refused= of the last [RJ] line, or `-`
  local l; l="$(strip_ansi < "$1" 2>/dev/null | grep -a '\[RJ\] ' | tail -n 1 | grep -ao 'refused=[0-9]*' | tail -n 1 | cut -d= -f2)"
  echo "${l:--}"
}

rj_machine() { # log -> `<gate|-> <bbr_rs|bbr|both|->`: the [GATES] RWM_HOFF_GATE of the last [GATES] line and the controller echo(es) the log carries
  local g b s cc
  g="$(strip_ansi < "$1" 2>/dev/null | grep -a '\[GATES\]' | tail -n 1 | grep -ao 'RWM_HOFF_GATE=[A-Za-z0-9]*' | tail -n 1 | cut -d= -f2)"
  b="$(strip_ansi < "$1" 2>/dev/null | grep -ac 'burst-robust BBR')"; s="$(strip_ansi < "$1" 2>/dev/null | grep -ac 'quinn congestion controller: BBR')"
  cc=-; [ "${b:-0}" -gt 0 ] && cc=bbr_rs; [ "${s:-0}" -gt 0 ] && { [ "$cc" = - ] && cc=bbr || cc=both; }
  echo "${g:--} $cc"
}

echo "=== TUN-RJ BATTERY tag=$TAG smoke=$SMOKE reps=$TREPS $(date -u +%FT%TZ)" >> "$OUT"
echo "=== binary B ${LD_BIN_B} sha256 ${LD_SHA_B}" >> "$OUT"
echo "=== binary S ${LD_BIN_S} sha256 ${LD_SHA_S}" >> "$OUT"

# ── transfer rows: seats alternate inside each hint (B first, then S), the hints in order ──
while read -r _k seat _h hint; do
  [ "$_k" = seat ] || continue
  _bv="LD_BIN_$seat"
  echo "TRJSEAT seat=$seat hint=$hint" >> "$OUT"
  rm -f "$TMPD"/tb-c.log "$TMPD"/tb-s.log "$TMPD"/tb-srv.log
  env RWM_BIN="${!_bv}" SEED="$TSEED" TB_CONFIG="$DEFAULT_TOML" TB_RUST_LOG=info TB_TMPD="$TMPD" RWM_DIAG=1 bash ./tun_bulk.sh "$(python3 ./plan_rejoin.py t-cell)" "$hint" "$TBYTES" "$TREPS" "$seat-$hint" < /dev/null >> "$OUT" 2>&1
  echo "TRJEND seat=$seat hint=$hint rc=$? $(date -u +%T)" >> "$OUT"
  echo "TRJRJ seat=$seat hint=$hint cli=$(rj_refused "$TMPD/tb-c.log") srv=$(rj_refused "$TMPD/tb-s.log")" >> "$OUT"
  _mc="$(rj_machine "$TMPD/tb-c.log")"; _ms="$(rj_machine "$TMPD/tb-s.log")"
  echo "TRJMACH seat=$seat hint=$hint cli_gate=${_mc%% *} srv_gate=${_ms%% *} cli_cc=${_mc##* } srv_cc=${_ms##* }" >> "$OUT"
  cp "$TMPD/tb-c.log" "$DDIR/$seat-$hint-tb-c.log" 2>/dev/null || true
  cp "$TMPD/tb-s.log" "$DDIR/$seat-$hint-tb-s.log" 2>/dev/null || true
done < <(python3 ./plan_rejoin.py t-pairs $([ "$SMOKE" = "1" ] && echo smoke))

# ── mixed-version rows: the client's binary and the server's differ; the tunnel must NOT come up ──
MIX_RE="$(python3 ./plan_rejoin.py t-refusal-re)"
while read -r _k cs ss; do
  [ "$_k" = mixed ] || continue
  _cv="LD_BIN_$cs"; _sv="LD_BIN_$ss"
  echo "TRJMIX cli=$cs srv=$ss" >> "$OUT"
  rm -f "$TMPD"/tb-c.log "$TMPD"/tb-s.log "$TMPD"/tb-srv.log
  _tb="$(env RWM_BIN="${!_cv}" RWM_BIN_SRV="${!_sv}" SEED="$TSEED" TB_CONFIG="$DEFAULT_TOML" TB_RUST_LOG=info TB_TMPD="$TMPD" RWM_DIAG=1 bash ./tun_bulk.sh "$(python3 ./plan_rejoin.py t-cell)" auto "$MBYTES" 1 "mix-$cs-$ss" < /dev/null 2>&1)"
  printf '%s\n' "$_tb" >> "$OUT"
  cp "$TMPD/tb-c.log" "$DDIR/mix-$cs-$ss-tb-c.log" 2>/dev/null || true
  cp "$TMPD/tb-s.log" "$DDIR/mix-$cs-$ss-tb-s.log" 2>/dev/null || true
  up=1; [ "$(printf '%s\n' "$_tb" | grep -ac '^TUN-BRINGUP-FAIL')" -gt 0 ] && up=0      # grep -c, not -q: under pipefail -q's early exit SIGPIPEs printf and the pipeline reads as no match
  reps="$(printf '%s\n' "$_tb" | grep -a '^TUNARM-DONE' | tail -n 1 | grep -ao 'reps=[0-9]*' | cut -d= -f2)"
  mc="$(strip_ansi < "$TMPD/tb-c.log" 2>/dev/null | grep -aEc -- "$MIX_RE")"; ms="$(strip_ansi < "$TMPD/tb-s.log" 2>/dev/null | grep -aEc -- "$MIX_RE")"
  txt="$(strip_ansi < "$TMPD/tb-s.log" 2>/dev/null | grep -aEh -- "$MIX_RE" | head -n 1; strip_ansi < "$TMPD/tb-c.log" 2>/dev/null | grep -aEh -- "$MIX_RE" | head -n 1)"
  txt="$(printf '%s' "$txt" | head -n 1 | tr ' \t' '__' | cut -c1-200)"
  echo "TRJMIXREAD cli=$cs srv=$ss up=$up reps=${reps:-0} mismatch_cli=${mc:-0} mismatch_srv=${ms:-0} text=${txt:--} rj_cli=$(rj_refused "$TMPD/tb-c.log") rj_srv=$(rj_refused "$TMPD/tb-s.log")" >> "$OUT"
done < <(python3 ./plan_rejoin.py t-pairs $([ "$SMOKE" = "1" ] && echo smoke))
echo "TRJDONE $(date -u +%FT%TZ)" >> "$OUT"
echo "LD-BATTERY-DONE tag=$TAG blocks=$([ "$SMOKE" = "1" ] && echo 0 || echo 1) $(date -u +%FT%TZ)" >> "$OUT"
exit 0

#!/bin/bash
for _v in $(compgen -e | grep -E '^(LD_BIN_SHA_|LD_BIN_PREBUILT_|LD_PIN_|LD_RUN_|LD_REHEARS|LD_HARD$|LD_PLAN$|LD_OB_REG$|LD_PRIOR_TOOLS$|LD_MACHINE$)'); do unset "$_v"; done  # Amendment 1: no launch env leaks into a test (hermetic.py is the python twin)
# Offline tests for lib_battery.sh (no root, no engine, no namespaces).
#   bash test_lib_battery.sh      # exit 0 iff every check passes
set -uo pipefail
cd "$(dirname "$0")" || exit 2
TD="$(mktemp -d)"
trap 'rm -rf "$TD"' EXIT
FAIL=0
ok()   { printf 'ok    %s\n' "$1"; }
bad()  { printf 'FAIL  %s\n' "$1"; FAIL=1; }
ckeq() { if [ "$2" = "$3" ]; then ok "$1 ($3)"; else bad "$1: want '$2' got '$3'"; fi; }

# Sourcing must not turn on errexit (the batteries run with per-arm tolerance).
( set +e; source ./lib_battery.sh; case $- in *e*) exit 1 ;; esac; exit 0 ) \
  && ok "sourcing does not set -e" || bad "sourcing set -e"
source ./lib_battery.sh

# ── field: token-anchored, first occurrence, '-' is empty ──
CHI="[CHI] n=120 max=0.7000 frac_gt_half=0.3100 mean=0.2100 rttvar_src=srtt_eighth"
ckeq "field n= is not read out of mean="   "120"    "$(field "$CHI" n)"
ckeq "field frac_gt_half"                  "0.3100" "$(field "$CHI" frac_gt_half)"
DIAG="[DIAG] t=9.9s rtt=41.2ms p0:infl=3 rtt=40/wrtt=42/rtp40ms"
ckeq "field rtt reads the head, not wrtt=" "41.2ms" "$(field "$DIAG" rtt)"
ckeq "field stops at '|'"                  "3"      "$(field "[X] gen=3|tail" gen)"
ckeq "field '-' is empty"                  ""       "$(field "[RFA] false_frac=- fires=0" false_frac)"
ckeq "field absent key is empty"           ""       "$(field "[RFA] fires=0" nope)"
ckeq "field on an empty line is empty"     ""       "$(field "" n)"

# ── lastline / countlines ──
printf '[RFA] fires=1\n\033[1m[RFA]\033[0m fires=2\r\n[DIAG] t=1\n' > "$TD/log"
ckeq "lastline strips colour and CR" "[RFA] fires=2" "$(lastline "$TD/log" '\[RFA\]')"
ckeq "lastline on a missing file is empty" "" "$(lastline "$TD/none" '\[RFA\]')"
ckeq "countlines" "2" "$(countlines "$TD/log" '\[RFA\]')"
ckeq "countlines on a missing file is 0, not empty" "0" "$(countlines "$TD/none" x)"

# ── count_final: the exit-flush count ──
{
  printf '[LAT] site=receiver n=5\n'
  printf '[LAT] site=receiver n=9 final=1\n'
  printf '\033[2m2026-09-08T18:54:50Z\033[0m INFO x [SUCC] det=7 final=1\r\n'
  printf '[ETA] site=receiver n=3 final=1\033[2m2026-09-08T18:54:50.1Z\033[0m  INFO cleaning up TUN interface\n'
  printf '[SUCC] det=7 final=10\n'
  printf '[SUCC] det=7 xfinal=1\n'
  printf '[ETA] site=sender n=3 final=1\n'
} > "$TD/srv.log"
ckeq "count_final: plain, prefixed, glued-timestamp flushes; not final=10/xfinal=1" "3" \
  "$(count_final "$TD/srv.log" '\[(LAT\] site=receiver|SUCC\]|ETA\] site=receiver)')"
ckeq "count_final: the sender's [ETA] is its own kind" "1" "$(count_final "$TD/srv.log" '\[ETA\] site=sender')"
ckeq "count_final on a missing file is 0" "0" "$(count_final "$TD/none" '\[LAT\]')"

# ── crlf_guard ──
printf 'echo hi\r\n' > "$TD/crlf.sh"; printf 'echo hi\n' > "$TD/lf.sh"
( crlf_guard "$TD/lf.sh" >/dev/null ) && ok "crlf_guard passes an LF file" || bad "crlf_guard refused an LF file"
( crlf_guard "$TD/lf.sh" "$TD/crlf.sh" >/dev/null ); ckeq "crlf_guard refuses a CR file (exit 3)" "3" "$?"

# ── sentinels ──
mkdir -p "$TD/out"
OUTP=$(prove_sentinels "$TD/out" DONE-ALL FAILED-ALL)
case "$OUTP" in *SENTINEL-PROOF-COMPLETE*) ok "prove_sentinels writes the proof line" ;; *) bad "no proof line" ;; esac
ckeq "probes leave nothing behind" "0" "$(find "$TD/out" -type f | wc -l | tr -d ' ')"
: > "$TD/out/r-s42.log"
seed_done 42 "$TD/out/r-s42.log" "R-BATTERY-DONE seed=42" R-ALL >/dev/null
ckeq "seed_done: an EMPTY ledger fails" "FAILED-S42" "$(ls "$TD/out" | grep -E '^(DONE|FAILED)-S42$')"
rm -f "$TD/out/FAILED-S42"
printf 'x\nR-BATTERY-DONE seed=42 now\n' > "$TD/out/r-s42.log"
seed_done 42 "$TD/out/r-s42.log" "R-BATTERY-DONE seed=42" R-ALL >/dev/null
ckeq "seed_done: the terminal line EARNS DONE" "DONE-S42" "$(ls "$TD/out" | grep -E '^(DONE|FAILED)-S42$')"

# ── locks: take, refuse a held lock, release on exit ──
L="$TD/lock"
( LB_TAG=t1; take_lock "$L" >/dev/null; release_locks >/dev/null )
[ ! -e "$L" ] && ok "release_locks removes the lock" || bad "lock left behind"
echo "999 other" > "$L"
( take_lock "$L" >/dev/null ); ckeq "a held lock is refused (exit 4)" "4" "$?"
ckeq "a refused lock is not removed" "999 other" "$(cat "$L")"
rm -f "$L"
( install_lock_traps; take_lock "$L" >/dev/null; exit 0 ) >/dev/null
[ ! -e "$L" ] && ok "the EXIT trap releases the lock" || bad "EXIT trap left the lock"
bash -c "source ./lib_battery.sh; install_lock_traps; take_lock '$L' >/dev/null; kill -TERM \$\$; sleep 5; echo RESUMED" > "$TD/term.out" 2>&1
RC=$?
ckeq "TERM exits 143" "143" "$RC"
[ ! -e "$L" ] && ok "TERM releases the lock" || bad "TERM left the lock"
grep -q RESUMED "$TD/term.out" && bad "TERM resumed the script" || ok "TERM does not resume the script"

# ── locks: the one convention -- noclobber file AND flock(2) on an fd opened <> ──
if command -v flock >/dev/null 2>&1; then
  rm -f "$L"
  (
    LB_TAG=t2
    take_lock "$L" >/dev/null
    case "$(cat "$L")" in *" t2 "*) ok "take_lock writes the owner token through its fd" ;; *) bad "no token: '$(cat "$L")'" ;; esac
    if flock -n "$L" true; then bad "a flock(1) user got a held lock"; else ok "a flock(1) user finds the lock held"; fi
    # The ad-hoc convention the library must defeat: `exec 8>PATH; flock -n 8`.
    if bash -c "exec 8>'$L'; flock -n 8"; then bad "an 'exec 8>; flock -n 8' user got a held lock"; else ok "an 'exec 8>; flock -n 8' user finds the lock held"; fi
    ( set -o noclobber; : > "$L" ) 2>/dev/null && bad "a noclobber creator got a held lock" || ok "a noclobber creator finds the lock held"
    ( take_lock "$L" >/dev/null ); ckeq "a second take_lock is refused (exit 4)" "4" "$?"
    release_locks >/dev/null
    [ ! -e "$L" ] && ok "release removes the file" || bad "release left the file"
    ckeq "release closes the flock fd" "0" "${#LB_LOCK_FD[@]}"
    : > "$L"
    if flock -n "$L" true; then ok "after release the path's flock is free"; else bad "flock still held after release"; fi
    rm -f "$L"
  )
  # A foreign flock(2) holder on an EXISTING file is refused by the noclobber
  # witness alone; its file is left as it was.
  printf 'foreign\n' > "$L"
  ( exec 7<>"$L"; flock -n 7; ( take_lock "$L" >/dev/null ); echo "rc=$?" ) > "$TD/foreign.out"
  ckeq "a file held by a foreign flock is refused (exit 4)" "rc=4" "$(cat "$TD/foreign.out")"
  ckeq "the foreign holder's file is untouched" "foreign" "$(cat "$L")"
  rm -f "$L"
  # Two lock paths at once, as the batteries take them.
  ( take_lock "$TD/l1" >/dev/null; take_lock "$TD/l2" >/dev/null
    ckeq "two locks hold two fds" "2" "${#LB_LOCK_FD[@]}"
    release_locks >/dev/null
    [ ! -e "$TD/l1" ] && [ ! -e "$TD/l2" ] && ok "both released" || bad "a lock was left" )
else
  bad "flock(1) is not installed: the lock convention cannot be tested here"
  ( take_lock "$L" >/dev/null 2>&1 ); ckeq "take_lock refuses without flock(1) (exit 4)" "4" "$?"
fi

# ── lock inheritance: LB_LOCK_PARENT=<pid> (plan 67pre's children; the inherit path needs no flock(1), the refusals fall through to the cases above) ──
L3="$TD/lock-inherit"
printf '%s parent-session %s
' "$$" "$(date -u +%FT%TZ)" > "$L3"
OUT3="$( ( LB_LOCK_PARENT=$$ take_lock "$L3"; echo "rc=$?"; release_locks ) 2>&1 )"
case "$OUT3" in *"LOCK-INHERITED $L3 from $$"*"rc=0"*) ok "a lock held by the live LB_LOCK_PARENT is inherited (LOCK-INHERITED, rc 0)" ;; *) bad "inherit: '$OUT3'" ;; esac
case "$OUT3" in *LOCK-RELEASED*) bad "the child released the inherited lock" ;; *) ok "release_locks does not release an inherited lock" ;; esac
case "$(cat "$L3")" in "$$ parent-session "*) ok "the parent's lock file is untouched" ;; *) bad "inherit: lock file is '$(cat "$L3")'" ;; esac
printf '999999 other-session x
' > "$L3"
( LB_LOCK_PARENT=$$ take_lock "$L3" >/dev/null 2>&1 ); ckeq "a lock held by another pid than LB_LOCK_PARENT is refused (exit 4)" "4" "$?"
( sleep 0 ) & DEADPID=$!; wait "$DEADPID" 2>/dev/null
printf '%s parent-session x
' "$DEADPID" > "$L3"
( LB_LOCK_PARENT=$DEADPID take_lock "$L3" >/dev/null 2>&1 ); ckeq "a lock whose LB_LOCK_PARENT is dead is refused (exit 4)" "4" "$?"
printf '%s parent-session x
' "$$" > "$L3"
( take_lock "$L3" >/dev/null 2>&1 ); ckeq "without LB_LOCK_PARENT the same lock is refused (exit 4)" "4" "$?"
# a child that inherited the lock and runs release_locks (explicitly, on exit, and in its EXIT / INT / TERM traps) leaves the parent's lock file with the parent's pid line
for how in explicit exit int term; do
  printf '%s parent-session x\n' "$$" > "$L3"
  case "$how" in
    explicit) LB_LOCK_PARENT=$$ bash -c "source ./lib_battery.sh; take_lock '$L3' >/dev/null; release_locks" >/dev/null 2>&1 ;;
    exit) LB_LOCK_PARENT=$$ bash -c "source ./lib_battery.sh; install_lock_traps; take_lock '$L3' >/dev/null; exit 0" >/dev/null 2>&1 ;;
    int) LB_LOCK_PARENT=$$ bash -c "source ./lib_battery.sh; install_lock_traps; take_lock '$L3' >/dev/null; kill -INT \$\$; sleep 5" >/dev/null 2>&1 ;;
    term) LB_LOCK_PARENT=$$ bash -c "source ./lib_battery.sh; install_lock_traps; take_lock '$L3' >/dev/null; kill -TERM \$\$; sleep 5" >/dev/null 2>&1 ;;
  esac
  case "$(cat "$L3" 2>/dev/null)" in "$$ parent-session x") ok "an inheriting child leaves the parent's lock file in place after $how (file exists, parent's pid line)" ;; *) bad "inherit/$how: lock file is '$(cat "$L3" 2>/dev/null)'" ;; esac
done
rm -f "$L3"

# ── preflight_binary ──
printf '#!/bin/sh\n# RWM_PLACE_WDIV_DERIVED\nexit 0\n' > "$TD/bin"; chmod +x "$TD/bin"
( preflight_binary "$TD/bin" RWM_PLACE_WDIV_DERIVED >/dev/null 2>&1 ) && ok "preflight passes a binary carrying the gate" || bad "preflight refused a good binary"
( preflight_binary "$TD/bin" RWM_NOPE >/dev/null 2>&1 ); ckeq "preflight refuses a missing gate (exit 5)" "5" "$?"
( preflight_binary "$TD/missing" >/dev/null 2>&1 ); ckeq "preflight refuses a missing binary (exit 4)" "4" "$?"

if [ "$FAIL" -eq 0 ]; then echo "test_lib_battery.sh: ALL CHECKS PASS"; else echo "test_lib_battery.sh: FAILURES ABOVE"; fi
exit "$FAIL"

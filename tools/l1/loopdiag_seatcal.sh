#!/bin/bash
# The seat calibration (docs/derivations/seat-calibration-registration.md; plan_seatcal.py, s_seatcal.py, seatcal_groups.sh, seatcal_score.py, seatcal_rescore.py): the SESSION ENVELOPE of LD_PLAN = seatcal-1.
# SOURCED by loopdiag_run_all.sh (SC=1) after the locks, the launch precondition, the budget guard, the tools gates and the definitions of run_suites / reuse_prior_tools; it never returns (every path exits).
# Modelled on loopdiag_stack.sh, with ONE binary on six seats and no build:
#   seatcal-1   stage K1 (the six copies K1..K6, 12 groups of six rows, a re-install of all six between groups 6 and 7) then stage K2 (arms B and C: the K1 and K2 paths, both files installed fresh before EACH group)
#   LD_REHEARSE=1 smokes BOTH stages (one row per copy for K1, one per arm for K2: the install witness, the wire sampler's null check, [GATES], ldm[2] > 0), no battery, and records the seat (BINSHA.txt, AMENDMENT-SEATCAL.txt,
#                 the realised draws). Nothing is built: the one file is installed from LD_BIN_PREBUILT_K and sha-checked against LD_BIN_SHA_K (rehearsal and launch alike); a launch also needs LD_RUN_SCR (the rehearsal's run dir).
# Seats: K1..K6 at $SHM/bin-K<i>/raptorpath (equal-length paths), every one `install -m 0755 -o root -g root` from the one source file, sha256 = the pin (plan_seatcal.PIN_SHA; LD_TEST_SEAMS=1 waives the registered sha).
# The duplicate-sha abort has a NEW NAMED EXCEPTION here: the six K seats are ONE binary by design (plan_seatcal.SAME_BINARY_SEATS); they must all be that file's sha (a seat that is not is ABORT-SEAT), and no other pair may share one.
# The group loop (seat steps, whole-group re-run) is seatcal_groups.sh, sourced by the battery. Scoring is the host's (seatcal_score.py: Part 1; seatcal_rescore.py: Part 2, the exact record): the session writes score.txt with the
# stage reports, the draws and a note, and, when numpy is on the box, the Part 1 table and the exact Part 2 p (the same exact re-score, not a screen); the record is the host re-score of the pulled run dir.
# Budget (plan_seatcal.py budget): 9 840 s at 80 s a row under LD_HARD = launch + 3 h; the rehearsal 4 500 s. A stage with under max(1 800, its seconds + 600) left is not started (ABORT-BUDGET, rc 8), a cut stage reads TRUNCATED
# (rc 7), a re-run group needs 900 s. Abort classes: ABORT-SEAT, ABORT-BUILD, ABORT-TESTS, ABORT-SMOKE, ABORT-BUDGET, ABORT-SEAM, ABORT-REHEARSAL-SC, ABORT-SCORE.

SCSESSION="$PLAN"
case "$PLAN" in seatcal-1) ;; *) fail_all "ABORT-PLAN plan $PLAN is not the seat calibration (seatcal-1)" ;; esac
SCSTAGES=($(python3 ./plan_seatcal.py stages "$SCSESSION"))      # a rehearsal smokes the same two stages (`stages all`)
[ "${#SCSTAGES[@]}" -gt 0 ] || fail_all "ABORT-PLAN plan $PLAN has no stage; NOTHING WAS RUN"
SCNEED=($(python3 ./plan_seatcal.py session-seats))
era "LD-ALL plan $PLAN seats: ${SCNEED[*]} stages: ${SCSTAGES[*]}"
SCSHA_REG=1
if [ "${LD_TEST_SEAMS:-}" = 1 ]; then SCSHA_REG=0; era "LD-ALL LD_TEST_SEAMS=1: the registered binary sha (plan_seatcal.PIN_SHA) is NOT enforced (a stub run: the stub binary carries its own sha, LD_BIN_SHA_K)"; fi
# the realised draws, in the era log and in $RUN/SEATCAL-DRAW.txt (each stage's ledger prints its own at its start)
sudo -n mkdir -p "$SHM" "$RUN" && sudo -n chmod 1777 "$SHM" "$RUN" || fail_all "ABORT-SHM cannot create the root-owned tmpfs tree"
python3 ./plan_seatcal.py draw all > "$RUN/SEATCAL-DRAW.txt" || fail_all "ABORT-PLAN plan $PLAN: the draw did not print"
grep -a '^SEATCAL-DRAW' "$RUN/SEATCAL-DRAW.txt" | while read -r _l; do era "$_l"; done

# ── 0. a launch installs the REHEARSAL's file ──
SCREHSHA=""
if [ "$REHEARSE" != 1 ]; then
  { [ -n "${LD_RUN_SCR:-}" ] && [ -f "$LD_RUN_SCR/BINSHA.txt" ] && [ -f "$LD_RUN_SCR/AMENDMENT-SEATCAL.txt" ]; } || fail_all "ABORT-REHEARSAL-SC plan $PLAN needs LD_RUN_SCR (the rehearsal's run dir: BINSHA.txt and AMENDMENT-SEATCAL.txt); NOTHING WAS RUN"
  [ ! -e "$LD_RUN_SCR/FAILED-ALL" ] || fail_all "ABORT-REHEARSAL-SC plan $PLAN: $LD_RUN_SCR has FAILED-ALL (the rehearsal failed); NOTHING WAS RUN"
  for _rs in "${SCSTAGES[@]}"; do
    [ -e "$LD_RUN_SCR/$_rs/REHEARSAL-PASS" ] || fail_all "ABORT-REHEARSAL-SC plan $PLAN: $LD_RUN_SCR/$_rs/REHEARSAL-PASS is missing (the rehearsal did not pass stage $_rs); NOTHING WAS RUN"
  done
  for _s in "${SCNEED[@]}"; do
    read -r _k _seat _sha _commit <<< "$(grep -a "^BINSHA $_s " "$LD_RUN_SCR/AMENDMENT-SEATCAL.txt" | head -n 1)"
    [ -n "$_sha" ] || fail_all "ABORT-REHEARSAL-SC plan $PLAN: no 'BINSHA $_s' line in $LD_RUN_SCR/AMENDMENT-SEATCAL.txt; NOTHING WAS RUN"
    _bs="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN_SCR/BINSHA.txt" | head -n 1)"
    [ "$_bs" = "$_sha" ] || fail_all "ABORT-REHEARSAL-SC plan $PLAN seat $_s: AMENDMENT-SEATCAL.txt says $_sha but BINSHA.txt says ${_bs:-<none>}; NOTHING WAS RUN"
    [ -z "$SCREHSHA" ] || [ "$_sha" = "$SCREHSHA" ] || fail_all "ABORT-REHEARSAL-SC plan $PLAN seat $_s: the rehearsal recorded $_sha, not the one file's $SCREHSHA; NOTHING WAS RUN"
    SCREHSHA="$_sha"
  done
fi

# ── 1. the one source file: prebuilt, sha-checked (nothing is built) ──
[ -n "${LD_BIN_PREBUILT_K:-}" ] && [ -n "${LD_BIN_SHA_K:-}" ] || fail_all "ABORT-BUILD plan $PLAN never builds: LD_BIN_PREBUILT_K (the one binary) and LD_BIN_SHA_K (its sha256) are required; NOTHING WAS RUN"
[ -f "$LD_BIN_PREBUILT_K" ] && [ -x "$LD_BIN_PREBUILT_K" ] || fail_all "ABORT-BUILD plan $PLAN: LD_BIN_PREBUILT_K=$LD_BIN_PREBUILT_K is not an executable file; NOTHING WAS RUN"
mkdir -p "$RUN/binsseatcal"
SCSRC="$RUN/binsseatcal/source-raptorpath"
cp "$LD_BIN_PREBUILT_K" "$SCSRC" || fail_all "ABORT-BUILD plan $PLAN: cannot keep the source file in $RUN/binsseatcal"
SCSRCSHA="$(sha256sum "$SCSRC" | cut -d' ' -f1)"
[ "$SCSRCSHA" = "$LD_BIN_SHA_K" ] || fail_all "ABORT-BUILD plan $PLAN: the source file hashes to $SCSRCSHA, not LD_BIN_SHA_K $LD_BIN_SHA_K; NOTHING WAS RUN"
if [ "$SCSHA_REG" = 1 ]; then
  _reg="$(python3 ./plan_seatcal.py pin-sha K1)"
  [ "$SCSRCSHA" = "$_reg" ] || fail_all "ABORT-SEAT plan $PLAN: the source file $SCSRCSHA is not the registered artefact $_reg (plan_seatcal.PIN_SHA); NOTHING WAS RUN"
fi
[ -z "$SCREHSHA" ] || [ "$SCSRCSHA" = "$SCREHSHA" ] || fail_all "ABORT-REHEARSAL-SC plan $PLAN: the source file $SCSRCSHA is not the rehearsal's $SCREHSHA (BINSHA.txt of $LD_RUN_SCR)"
era "LD-ALL the one source file $SCSRCSHA equals its pin"

# ── 2. six installs of the one file, equal-length paths, every sha checked ──
declare -A SCBIN SCSHA
T0=$(date +%s)
: > "$RUN/BINSHA.txt"
for _s in "${SCNEED[@]}"; do
  _out="$SHM/bin-$_s/raptorpath"
  sudo -n mkdir -p "$SHM/bin-$_s" && sudo -n chmod 1777 "$SHM/bin-$_s" || fail_all "ABORT-SHM cannot create $SHM/bin-$_s"
  sudo -n install -m 0755 -o root -g root "$SCSRC" "$_out" || fail_all "ABORT-BUILD plan $PLAN seat $_s: install"
  SCBIN[$_s]="$_out"; SCSHA[$_s]="$(sha256sum "$_out" | cut -d' ' -f1)"
  echo "${SCSHA[$_s]}  $_out  seat=$_s commit=prebuilt" >> "$RUN/BINSHA.txt"
  [ "${SCSHA[$_s]}" = "$SCSRCSHA" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: the installed copy ${SCSHA[$_s]} is not the source file $SCSRCSHA; NOTHING WAS RUN"
done
era "LD-ALL seats installed wall=$(( $(date +%s) - T0 ))s: ${SCNEED[*]} (one file $SCSRCSHA)"
_len=${#SCBIN[K1]}
for _s in "${SCNEED[@]}"; do [ "${#SCBIN[$_s]}" = "$_len" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: its path ${SCBIN[$_s]} is not as long as K1's ${SCBIN[K1]} (equal-length paths are the design); NOTHING WAS RUN"; done
# the duplicate-sha abort: two seats that are one binary are no comparison. The NAMED exception is the K1..K6 set (plan_seatcal.SAME_BINARY_SEATS): one file on six seats is the design (they were checked equal to the pin above)
for _a in "${SCNEED[@]}"; do for _b in "${SCNEED[@]}"; do
  [[ "$_a" < "$_b" ]] || continue
  [ "${SCSHA[$_a]}" = "${SCSHA[$_b]}" ] || continue
  _set=" $(python3 ./plan_seatcal.py same-binary-seats) "
  case "$_set" in *" $_a "*) case "$_set" in *" $_b "*) continue ;; esac ;; esac      # the named exception: both seats are in the K set
  fail_all "ABORT-BUILD plan $PLAN: seats $_a and $_b are the same binary (${SCSHA[$_a]})"
done; done
# ── 3. the seat identity strings ──
for _s in "${SCNEED[@]}"; do
  while read -r _kind _str; do
    [ -n "$_kind" ] || continue
    case "$_kind" in
      need) grep -aqF -- "$_str" "${SCBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary has no '$_str' string: it is not the registered build" ;;
      forbid) ! grep -aqF -- "$_str" "${SCBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary carries '$_str': it is not the registered build" ;;
    esac
  done < <(python3 ./plan_seatcal.py strings "$_s")
done
era "LD-ALL seat identity strings hold for ${SCNEED[*]}"

# ── 4. the tools tests (python and bash): a rehearsal always runs them; a launch reuses them (LD_PRIOR_TOOLS) on a byte-identical tools/l1, else runs them ──
SD="$RUN/suites"; mkdir -p "$SD"
ENGINE_SUITES=0; ENGINE_WHY="(seat calibration: no engine change; the tools tests run)"
if [ "$REHEARSE" != 1 ] && [ -n "${LD_PRIOR_TOOLS:-}" ] && reuse_prior_tools; then
  echo "ENGINE-SUITES-REUSED $ENGINE_WHY" > "$SD/TESTS.txt"; echo "TOOLS-TESTS-REUSED $PRIOR_TOOLS_DIR" >> "$SD/TESTS.txt"
else
  run_suites || fail_all "ABORT-TESTS ($SD/TESTS.txt)"
fi
era "LD-ALL tools tests ok"

# ── 5. one stage ──
SC_EXIT_NONPASS=7
stagesc() { # name (k1 k2)
  local name="$1" up bplan dir smk scr bto brc ok=0 s sbrc smrc T1 seats
  up="$(echo "$name" | tr a-z A-Z)"
  bplan="$(python3 ./plan_seatcal.py stage-plan "$name")"
  dir="$RUN/$name"; mkdir -p "$dir"
  seats="$(python3 ./plan_seatcal.py stage-seats "$up")"
  local SENV=(LD_OUTDIR="$dir" LD_HARD="${LD_HARD:-}" LD_REHEARSE="$REHEARSE" LD_WITNESS54=0 LD_WITNESS64=0 LD_SEATS69="$seats" LD_BIN="${SCBIN[K1]}" LD_SHA="${SCSHA[K1]}" LD_PLAN="$bplan" LD_SEATCAL_SRC="$SCSRC")
  [ "${LD_TEST_SEAMS:-}" != 1 ] || SENV+=(LD_BLOCK_ROW_S="${LD_BLOCK_ROW_S:-}" LD_ROW_BYTES="${LD_ROW_BYTES:-}" LD_TEST_SEAMS=1 LD_SEATCAL_GROUPS="${LD_SEATCAL_GROUPS:-}")
  for s in $seats; do SENV+=("LD_BIN_$s=${SCBIN[$s]}" "LD_SHA_$s=${SCSHA[$s]}"); done
  smk=(smoke "$bplan"); scr=(score "$bplan")
  if [ "$REHEARSE" = 1 ]; then
    era "LD-ALL stage $name smoke; $(prec_samples | cut -d" " -f2-) io=$(grep '^full' "$PROCFS"/pressure/io)"
    local smkto=$(( LD_HARD - $(date +%s) )); [ "$smkto" -le 1800 ] || smkto=1800
    if [ "$smkto" -lt 1 ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: no time left before LD_HARD"; return 1; fi
    timeout "$smkto" sudo -n env "${SENV[@]}" LD_TAG=smoke LD_SMOKE=1 bash ./loopdiag_battery.sh
    sbrc=$?
    if [ "$sbrc" = "124" ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: the smoke timed out after ${smkto}s"; return 1; fi
    python3 ./s_seatcal.py "${smk[@]}" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1
    smrc=$?
    if [ "$sbrc" != "0" ] || [ "$smrc" != "0" ]; then cat "$dir/smoke-check.txt" 2>/dev/null; touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name (smoke-check.txt)"; return 1; fi
    cat "$dir/smoke-check.txt"; touch "$dir/SMOKE-PASS" "$dir/REHEARSAL-PASS"; era "LD-ALL stage $name SMOKE-PASS (rehearsal: smoke only, no battery)"
    return 2
  fi
  bto=$(( LD_HARD - $(date +%s) ))
  local minst; minst="$(python3 ./plan_seatcal.py min-stage "$up")"
  if [ "$bto" -lt "$minst" ]; then era "ABORT-BUDGET stage $name: ${bto}s left before LD_HARD (need $minst): not started"; touch "$dir/NOT-STARTED"; return 8; fi
  T1=$(date +%s)
  timeout "$bto" sudo -n env "${SENV[@]}" LD_TAG=ld bash ./loopdiag_battery.sh
  brc=$?
  era "LD-ALL stage $name battery rc=$brc wall=$(( $(date +%s) - T1 ))s"
  local fault=0
  # the battery's ledger is created under `sudo -n` (root-owned): the envelope's own records go to user-owned sidecars beside it; a failed write is a harness fault
  sidecar_write() { printf '%s\n' "$2" >> "$1" || { era "ABORT-SCORE stage $name: cannot write $1: a harness fault"; fault=1; return 1; }; }
  if [ "$brc" = "124" ]; then
    sidecar_write "$dir/truncated-seatcal.txt" "LD-BATTERY-TRUNCATED at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the battery hit LD_HARD"
  elif [ "$brc" != "0" ]; then
    era "ABORT-BATTERY stage $name: the battery exited $brc (not 0, not the timeout's 124): a harness fault, the stage is not DONE"; fault=1
  fi
  sidecar_write "$dir/stops-seatcal.txt" "$(python3 ./s_seatcal.py stops "$bplan" "$dir/ld.log" 2>/dev/null)"
  python3 ./s_seatcal.py "${scr[@]}" "$dir/ld.log" > "$dir/score.txt" 2>&1; local scrc=$?
  [ "$scrc" = 0 ] || { era "ABORT-SCORE stage $name: the scorer exited $scrc ($dir/score.txt): a harness fault, not a verdict"; fault=1; }
  [ "$brc" = "0" ] && [ "$fault" = 0 ] && python3 ./plan_seatcal.py check "$bplan" "$dir/ld.log" && ok=1
  era "LD-ALL stage $name end ok=$ok fault=$fault $(grep -aE '^(SEATCALREPORT|SEATCALVOIDS|SEATCALFINAL|SEATCALGATES)' "$dir/score.txt" | tr '\n' ';' | cut -c1-300)"
  [ "$fault" = 1 ] && return 1
  [ -e "$dir/TRUNCATED" ] && return 7
  [ "$ok" = "1" ] && touch "$dir/DONE" && return 0
  return 1
}

# ── 6. the session ──
if [ "$REHEARSE" = 1 ]; then
  for _st in "${SCSTAGES[@]}"; do
    stagesc "$_st"; _rc=$?
    [ "$_rc" = "2" ] && continue
    fail_all "rehearsal: stage $_st smoke did not pass ($_st)"
  done
  {
    echo "AMENDMENT-SEATCAL plan $PLAN rehearsal $(date -u +%FT%TZ)"
    for _s in "${SCNEED[@]}"; do echo "BINSHA $_s ${SCSHA[$_s]} commit=prebuilt"; done
    grep -a '^SEATCAL-DRAW' "$RUN/SEATCAL-DRAW.txt"
    echo "TOOLS-MANIFEST $(sha256sum "$SD/TOOLS-MANIFEST.sha256" 2>/dev/null | cut -d' ' -f1)"
  } > "$RUN/AMENDMENT-SEATCAL.txt"
  cat "$RUN/AMENDMENT-SEATCAL.txt"
  persist; echo "LD-ALL-REHEARSAL-DONE"; exit 0
fi
SCBAD=(); SCCUT=()
for _st in "${SCSTAGES[@]}"; do
  stagesc "$_st"; _rc=$?
  case "$_rc" in 0) ;; 7|8) SCCUT+=("$_st(rc=$_rc)") ;; *) SCBAD+=("$_st(rc=$_rc)") ;; esac
done
# the session's score.txt: the draws, each stage's report, the note, then (numpy on the box) the Part 1 table and the exact Part 2 p (the same exact re-score); the record is the host re-score of the pulled run dir
{
  echo "SEATCAL (seat-calibration-registration.md, session $PLAN): suites/TESTS.txt, one score.txt per stage"
  grep -a '^SEATCAL-DRAW' "$RUN/SEATCAL-DRAW.txt"
  for _st in "${SCSTAGES[@]}"; do
    echo "== $_st"; grep -aE '^(SEATCALREPORT|SEATCALVOIDS|SEATCALFINAL|SEATCALARM|SEATCALGATES|SEATCALINSTALL|STOPS-SEATCAL|NO VERDICT|UNSCOREABLE)' "$RUN/$_st/score.txt" 2>/dev/null; ls "$RUN/$_st" 2>/dev/null | grep -a '^FAILED-' | sed 's/^/MARKER /'
  done
  echo "host re-score: seatcal_score.py / seatcal_rescore.py (Part 1 and the exact Part 2 p of record, from the pulled run dir; the numbers below are this box's exact run of them)"
} > "$RUN/score.txt"
SCP1="UNREAD"; SCP2="UNREAD"
if python3 -c 'import numpy' 2>/dev/null; then
  _draws=100000; [ "${LD_TEST_SEAMS:-}" != 1 ] || _draws="${LD_SEATCAL_DRAWS:-100000}"
  if [ -e "$RUN/k1/ld.log" ]; then
    python3 ./seatcal_score.py part1 "$RUN/k1/ld.log" --draws "$_draws" > "$RUN/score-part1.txt" 2> "$RUN/score-part1.err"; _r1=$?
    cat "$RUN/score-part1.txt" >> "$RUN/score.txt"
    if [ "$_r1" = 0 ]; then SCP1="READ"; elif [ "$_r1" = 2 ]; then SCP1="UNSCOREABLE"; else era "ABORT-SCORE plan $PLAN: seatcal_score.py exited $_r1 ($RUN/score-part1.err): a harness fault, not a verdict"; SCBAD+=("seatcal-score"); fi
  fi
  if [ -e "$RUN/k2/ld.log" ]; then
    python3 ./seatcal_rescore.py score "$RUN/k2/ld.log" > "$RUN/score-part2.txt" 2> "$RUN/score-part2.err"; _r2=$?
    cat "$RUN/score-part2.txt" >> "$RUN/score.txt"
    case "$_r2" in 0) SCP2="PASS" ;; 3) SCP2="FAIL" ;; 4) SCP2="UNSCOREABLE" ;; *) era "ABORT-SCORE plan $PLAN: seatcal_rescore.py exited $_r2 ($RUN/score-part2.err): a harness fault, not a verdict"; SCBAD+=("seatcal-rescore") ;; esac
  fi
else
  echo "SEATCAL-NOTE numpy is not on this box: Part 1 and Part 2 are scored on the host from the pulled run dir" >> "$RUN/score.txt"
fi
[ "${#SCCUT[@]}" = 0 ] || { [ "$SCP2" = "UNREAD" ] || SCP2="UNSCOREABLE"; }
echo "SEATCAL-LABEL part1=$SCP1 part2=$SCP2" >> "$RUN/score.txt"
era "LD-ALL end plan $PLAN stages=${SCSTAGES[*]} not-ok=${SCBAD[*]:-none} cut-at-LD_HARD=${SCCUT[*]:-none} raptorpath=$(pgrep -xc raptorpath) netns=$(sudo -n ip netns list 2>/dev/null | grep -c '^rp-')"
if [ "${#SCBAD[@]}" = 0 ] && [ "${#SCCUT[@]}" = 0 ]; then touch "$RUN/DONE-ALL"; persist; echo "LD-ALL-DONE"; exit 0; fi
if [ "${#SCBAD[@]}" = 0 ]; then era "LD-ALL TRUNCATED: plan $PLAN cut at LD_HARD: ${SCCUT[*]} (verdicts read UNSCOREABLE; not a pass, not a failure)"; touch "$RUN/TRUNCATED-ALL"; persist; echo "LD-ALL-TRUNCATED"; exit $SC_EXIT_NONPASS; fi
fail_all "plan $PLAN: stages not run to the end: ${SCBAD[*]}${SCCUT[*]:+; cut at LD_HARD: ${SCCUT[*]}}"

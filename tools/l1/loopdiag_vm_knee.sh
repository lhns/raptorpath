#!/bin/bash
# vm-knee session (docs/derivations/vm-knee-plan.md; plan_vm_knee.py, s_vm_knee.py, stub_rows_vm_knee.py): the SESSION ENVELOPE of LD_PLAN = vm-knee-1 (stages KR, AD, KA in that order; every stage one loopdiag_battery.sh
# launch with LD_PLAN = knKR | knAD | knKA, read by s_vm_knee.py). REPORTED ONLY: no stage is scored, no label or decision comes out of it.
# SOURCED by loopdiag_run_all.sh (PKN=1, which also sets PRJ=1) after the locks, the launch precondition, the budget guard, the tools gates and the definitions of run_suites / reuse_prior_tools; it never returns (every path exits).
# Shaped as loopdiag_brake_dial.sh (no source trees: the binary is PREBUILT, nothing is built here, no engine suites run), with ONE seat.
#
#   LD_PLAN=vm-knee-1 LD_REHEARSE=1   the rehearsal: install the seat (sha RECORDED, or checked when LD_BIN_SHA_T is given), the seat identity strings, the tools tests, and one smoke row per (stage, arm). No scored row. A smoke row
#                                     is VALID only if its witnesses hold, so a capped arm that honours its cap (the research seams are in the binary) is proved here. Ends LD-ALL-REHEARSAL-DONE with $RUN/AMENDMENT-KN.txt
#                                     and $RUN/BINSHA.txt (the sha, the budget, the draws): T's sha is recorded at the rehearsal.
#   LD_PLAN=vm-knee-1                 the launch: stages KR, AD, KA (plan_vm_knee.py stages), each one battery, read by s_vm_knee.py, then `s_vm_knee.py final` (KN-FINAL per stage, the reported lines).
# Seat (plan_vm_knee.py): T = the measurement binary: branch fixa-delay-check (merged with brake-dial-frozen; brake-dial plus the research seams RWM_TEST_TURN / RWM_TEST_NO_BRAKE / RWM_TEST_R_CAP and the per-kind bytes gauge `[HOFF] kc= kb=`), built
# release WITH `--features test-seams` (the seams are compiled out otherwise). Binary: LD_BIN_PREBUILT_T (a path) and LD_BIN_SHA_T (its sha); a launch needs both and the REHEARSAL'S recorded sha (BINSHA.txt of LD_REHEARSAL_RUN,
# compared by plan_vm_knee.py rehearsal-check), so no tracked file changes between the rehearsal and the launch and the tools tests are reused (LD_PRIOR_TOOLS defaults to the rehearsal's run dir). plan_vm_knee.py pin-sha stays
# empty (a test hook: a given sha is compared to it when non-empty). LD_TEST_SEAMS=1 (the stub marker) waives the rehearsal when no run dir is handed.
# Test seams (plan_vm_knee.py seams: LD_HARD_MIN_S, LD_ROW_BYTES, LD_BLOCK_ROW_S, the N_GROUPS / seed constants): run_all aborts ABORT-SEAM before the locks unless LD_TEST_SEAMS=1.
# Budget (plan_vm_knee.py budget-report): a stage with under max(1800, its seconds + 600) before LD_HARD is not started (ABORT-BUDGET, NOT-STARTED, rc 8); a battery killed at LD_HARD reads TRUNCATED (rc 7), read on the rows
# it has (every stage NOT SHOWN). Neither is a failure: the session ends TRUNCATED-ALL (exit 7) unless another stage failed.
# Abort classes: ABORT-PREFLIGHT (a missing tool), ABORT-SEAT (a given sha is not the registered one, an identity string fails), ABORT-BUILD (a missing prebuilt, a sha against its pin), ABORT-TESTS, ABORT-SMOKE,
# ABORT-BUDGET, ABORT-REHEARSAL-KN (a launch needs the rehearsal's run dir, LD_REHEARSAL_RUN, with every stage's REHEARSAL-PASS), ABORT-SCORE (the reader faulted: no stage line).
# Randomised order and slots: the plan table's sixth column is the group; the battery installs a fresh copy of the seat binary into each slot of the group (LD_SLOT_ROOT, plan_vm_knee.py slots) before its first row.

KN_SEATS=($(python3 ./plan_vm_knee.py session-seats))
KN_LEAD="${KN_SEATS[-1]}"      # the one seat (T); the batteries install it by arm (LD_BIN_<seat>)
[ "$(python3 ./plan_vm_knee.py session-name)" = "$PLAN" ] || fail_all "ABORT-PLAN plan $PLAN: plan_vm_knee.py is set to session $(python3 ./plan_vm_knee.py session-name); NOTHING WAS RUN"
KN_STAGES=($(python3 ./plan_vm_knee.py stages "$PLAN"))
kn_have() { # tool
  if [ "${LD_TEST_SEAMS:-}" = 1 ]; then case " ${STUB_MISSING_TOOLS:-} " in *" $1 "*) return 1 ;; esac; return 0; fi
  command -v "$1" > /dev/null 2>&1
}
kn_tools() {
  local need=(python3 sha256sum awk sed tar timeout flock xargs find sort ip tc ping tcpdump) t miss=()
  for t in "${need[@]}"; do kn_have "$t" || miss+=("$t"); done
  [ "${#miss[@]}" = 0 ] || fail_all "ABORT-PREFLIGHT plan $PLAN step tools: missing ${miss[*]}; NOTHING WAS RUN"
}
kn_tools
# a launch needs the rehearsal that registered it: its run dir (LD_REHEARSAL_RUN) holding every stage's REHEARSAL-PASS, AMENDMENT-KN.txt, BINSHA.txt (with the shas this launch was given). The stub marker
# LD_TEST_SEAMS=1 waives it unless the case asks for it (LD_REQUIRE_REHEARSAL=1) or hands a run dir.
if [ "$REHEARSE" != 1 ] && { [ "${LD_TEST_SEAMS:-}" != 1 ] || [ "${LD_REQUIRE_REHEARSAL:-}" = 1 ] || [ -n "${LD_REHEARSAL_RUN:-}" ]; }; then
  _rr="$(python3 ./plan_vm_knee.py rehearsal-check "${LD_REHEARSAL_RUN:-}" "$PLAN")" || fail_all "ABORT-REHEARSAL-KN plan $PLAN: ${_rr#ABORT-REHEARSAL-KN }; NOTHING WAS RUN"
fi
era "LD-ALL plan $PLAN seats: ${KN_SEATS[*]} stages: ${KN_STAGES[*]} (rehearsal=$REHEARSE)"

# ── 1. the binaries: prebuilt, installed onto the root-owned tmpfs tree (equal-length paths), sha-checked against the given pin and the registered one ──
sudo -n mkdir -p "$SHM" "$RUN" && sudo -n chmod 1777 "$SHM" "$RUN" || fail_all "ABORT-SHM cannot create the root-owned tmpfs tree"
declare -A KNBIN KNSHA
mkdir -p "$RUN/binskn"
T0=$(date +%s)
: > "$RUN/BINSHA.txt"
for _s in "${KN_SEATS[@]}"; do
  _pre="LD_BIN_PREBUILT_$_s"; _pin="LD_BIN_SHA_$_s"
  _pre_v="${!_pre:-}"; _pin_v="${!_pin:-}"
  _out="$SHM/bin-$_s/raptorpath"
  _reg="$(python3 ./plan_vm_knee.py pin-sha "$_s")"
  sudo -n mkdir -p "$SHM/bin-$_s" && sudo -n chmod 1777 "$SHM/bin-$_s" || fail_all "ABORT-SHM cannot create $SHM/bin-$_s"
  [ -n "$_pre_v" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre is unset (every seat is prebuilt; nothing is built here); NOTHING WAS RUN"
  [ -f "$_pre_v" ] && [ -x "$_pre_v" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre=$_pre_v is not an executable file; NOTHING WAS RUN"
  if [ "$REHEARSE" != 1 ]; then
    [ -n "$_pin_v" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre needs $_pin (the registration's pin); NOTHING WAS RUN"
    # the registered sha is the rehearsal's (BINSHA.txt, compared above by rehearsal-check with the given $_pin); an unregistered launch has no LD_REHEARSAL_RUN and aborted there (ABORT-REHEARSAL-KN)
  fi
  [ -z "$_reg" ] || [ -z "$_pin_v" ] || [ "$_reg" = "$_pin_v" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: $_pin $_pin_v is not the registered sha $_reg; NOTHING WAS RUN"
  sudo -n install -m 0755 -o root -g root "$_pre_v" "$_out" || fail_all "ABORT-BUILD plan $PLAN seat $_s: copy"
  KNBIN[$_s]="$_out"; KNSHA[$_s]="$(sha256sum "$_out" | cut -d' ' -f1)"
  echo "${KNSHA[$_s]}  $_out  seat=$_s" >> "$RUN/BINSHA.txt"
  cp "$_pre_v" "$RUN/binskn/$_s-raptorpath" || fail_all "ABORT-BUILD plan $PLAN: cannot keep $_s's binary in $RUN/binskn"
  if [ -n "$_pin_v" ]; then
    [ "${KNSHA[$_s]}" = "$_pin_v" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: installed ${KNSHA[$_s]} != pinned $_pin $_pin_v"
    era "LD-ALL seat $_s binary ${KNSHA[$_s]} equals its pin"
  else
    era "LD-ALL seat $_s binary ${KNSHA[$_s]} RECORDED (no $_pin: the rehearsal records it for the registration)"
  fi
done
era "LD-ALL seats installed wall=$(( $(date +%s) - T0 ))s"
# one seat: nothing to compare it against (every comparison of the session is within T).

# ── 2. the seat identity: the strings each binary must and must not hold (ABORT-SEAT, before any row, a rehearsal included): the research seams, the kc= gauge and the echo must be in the binary (a build without --features test-seams has none of the seams) ──
for _s in "${KN_SEATS[@]}"; do
  while read -r _kind _str; do
    case "$_kind" in
      need) grep -aqF -- "$_str" "${KNBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary has no '$_str' string: it is not the registered build; NOTHING WAS RUN" ;;
      forbid) ! grep -aqF -- "$_str" "${KNBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary carries '$_str': it is not the registered build; NOTHING WAS RUN" ;;
    esac
  done < <(python3 ./plan_vm_knee.py strings "$_s")
done
era "LD-ALL seat identity strings hold for ${KN_SEATS[*]}"

# ── 3. the tools tests (python and bash): a rehearsal always runs them and writes TOOLS-TESTS-OK + TOOLS-MANIFEST.sha256; a launch reuses them (LD_PRIOR_TOOLS) on a byte-identical tools/l1, else runs them ──
SD="$RUN/suites"; mkdir -p "$SD"
[ "$REHEARSE" = 1 ] || [ -n "${LD_PRIOR_TOOLS:-}" ] || LD_PRIOR_TOOLS="${LD_REHEARSAL_RUN:-}"
ENGINE_SUITES=0; ENGINE_WHY="(plan $PLAN: no engine suites; every seat is prebuilt)"
if [ "$REHEARSE" != 1 ] && [ -n "${LD_PRIOR_TOOLS:-}" ] && reuse_prior_tools; then
  echo "ENGINE-SUITES-REUSED $ENGINE_WHY" > "$SD/TESTS.txt"; echo "TOOLS-TESTS-REUSED $PRIOR_TOOLS_DIR" >> "$SD/TESTS.txt"
else
  run_suites || fail_all "ABORT-TESTS ($SD/TESTS.txt)"
fi
era "LD-ALL tools tests ok"

# ── 4. one stage ──
# returns 0 = the stage ran to the end (its verdicts are in score.txt), 1 = it did not complete, 2 = the rehearsal's smoke passed, 7 = cut at LD_HARD (TRUNCATED), 8 = not started (ABORT-BUDGET).
stagekn() { # name
  local name="$1" bplan dir bto brc ok=0 T1 sbrc smrc smkto minst
  bplan="$(python3 ./plan_vm_knee.py stage-plan "$name")"
  dir="$RUN/$(python3 ./plan_vm_knee.py stage-dir "$name")"
  mkdir -p "$dir"
  local SENV=(LD_OUTDIR="$dir" LD_HARD="${LD_HARD:-}" LD_REHEARSE="$REHEARSE" LD_WITNESS54=0 LD_WITNESS64=0 LD_PLAN="$bplan" LD_SEATSRJ="$(python3 ./plan_vm_knee.py stage-seats "$name")" LD_BIN="${KNBIN[$KN_LEAD]}" LD_SHA="${KNSHA[$KN_LEAD]}" LD_SLOT_ROOT="$SHM/slots-$name")
  local _s
  for _s in "${KN_SEATS[@]}"; do SENV+=("LD_BIN_$_s=${KNBIN[$_s]}" "LD_SHA_$_s=${KNSHA[$_s]}"); done
  [ "${LD_TEST_SEAMS:-}" != 1 ] || SENV+=(LD_TEST_SEAMS=1 LD_BLOCK_ROW_S="${LD_BLOCK_ROW_S:-}" LD_ROW_BYTES="${LD_ROW_BYTES:-}")      # the test seams reach a battery only under the explicit stub marker
  if [ "$REHEARSE" = 1 ]; then
    era "LD-ALL stage $name smoke; $(prec_samples | cut -d" " -f2-) io=$(grep '^full' "$PROCFS"/pressure/io)"
    # the smoke is bounded: min(smoke budget, the time left to LD_HARD); a timeout is ABORT-SMOKE with the reason (a hung smoke must not eat the session's budget)
    smkto=$(( LD_HARD - $(date +%s) )); [ "$smkto" -le 1800 ] || smkto=1800
    if [ "$smkto" -lt 1 ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: no time left before LD_HARD"; return 1; fi
    timeout "$smkto" sudo -n env "${SENV[@]}" LD_TAG=smoke LD_SMOKE=1 bash ./loopdiag_battery.sh
    sbrc=$?
    if [ "$sbrc" = "124" ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: the smoke timed out after ${smkto}s"; return 1; fi
    python3 ./s_vm_knee.py smoke "$bplan" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1
    smrc=$?
    if [ "$sbrc" != "0" ] || [ "$smrc" != "0" ]; then cat "$dir/smoke-check.txt" 2>/dev/null; touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name (smoke-check.txt)"; return 1; fi
    cat "$dir/smoke-check.txt"; touch "$dir/SMOKE-PASS" "$dir/REHEARSAL-PASS"; era "LD-ALL stage $name SMOKE-PASS (rehearsal: smoke only, no battery); rows: $(grep -a '^RUNTIME ' "$dir/smoke.log" | cut -d' ' -f2,6 | tr '\n' ';')"
    return 2
  fi
  minst="$(python3 ./plan_vm_knee.py min-stage "$name")"
  bto=$(( LD_HARD - $(date +%s) ))
  if [ "$bto" -lt "$minst" ]; then era "ABORT-BUDGET stage $name: ${bto}s left before LD_HARD (need $minst): not started"; touch "$dir/NOT-STARTED"; return 8; fi
  T1=$(date +%s)
  timeout "$bto" sudo -n env "${SENV[@]}" LD_TAG=ld bash ./loopdiag_battery.sh
  brc=$?
  era "LD-ALL stage $name battery rc=$brc wall=$(( $(date +%s) - T1 ))s"
  if [ "$brc" = "124" ]; then      # timeout's rc: the battery was killed at LD_HARD: the scorer reads the line and prints NOT SHOWN in place of a label
    { echo; echo "LD-BATTERY-TRUNCATED at LD_HARD $(date +%s)"; } >> "$dir/ld.log"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the battery hit LD_HARD (LD-BATTERY-TRUNCATED in $dir/ld.log)"
  fi
  python3 ./s_vm_knee.py score "$bplan" "$dir/ld.log" > "$dir/score.txt" 2>&1
  _src=$?
  if [ "$_src" != 0 ] || ! grep -aq '^KNSTAGE' "$dir/score.txt"; then      # a scorer fault is its own abort, never a label
    grep -aq '^ABORT-SCORE' "$dir/score.txt" || echo "ABORT-SCORE stage=$name plan=$bplan scorer rc=$_src without a KNSTAGE line" >> "$dir/score.txt"
    touch "$dir/ABORT-SCORE"; era "ABORT-SCORE stage $name: $(grep -a '^ABORT-SCORE' "$dir/score.txt" | head -1 | cut -c1-300)"; return 1
  fi
  python3 ./s_vm_knee.py stops "$bplan" "$dir/ld.log" >> "$dir/score.txt" 2>&1
  [ "$brc" = "0" ] && python3 ./plan_vm_knee.py check "$bplan" "$dir/ld.log" && ok=1
  era "LD-ALL stage $name end ok=$ok $(grep -aE '^KNSTAGE' "$dir/score.txt" | head -1 | cut -c1-200)"
  [ -e "$dir/TRUNCATED" ] && return 7      # cut at LD_HARD: scored (never a label), not a failure
  [ "$ok" = "1" ] && touch "$dir/DONE" && return 0
  return 1
}

# ── 5. the session ──
KN_BAD=(); KN_CUT=()
if [ "$REHEARSE" = 1 ]; then
  for _st in "${KN_STAGES[@]}"; do
    stagekn "$_st"; _rc=$?
    [ "$_rc" = "2" ] && continue
    fail_all "rehearsal: stage $_st smoke did not pass ($_st)"
  done
  {
    echo "AMENDMENT-KN plan $PLAN rehearsal $(date -u +%FT%TZ)"
    for _s in "${KN_SEATS[@]}"; do echo "BINSHA $_s ${KNSHA[$_s]}"; done
    python3 ./plan_vm_knee.py seat-line "${KNSHA[$KN_LEAD]}"      # T's registered commit and reference sha against the built one
    python3 ./plan_vm_knee.py budget-report
    for _st in "${KN_STAGES[@]}"; do python3 ./plan_vm_knee.py draw "$_st" | grep '^KN-DRAW'; done
    echo "TOOLS-MANIFEST $(sha256sum "$SD/TOOLS-MANIFEST.sha256" 2>/dev/null | cut -d' ' -f1)"
  } > "$RUN/AMENDMENT-KN.txt"
  cat "$RUN/AMENDMENT-KN.txt"
  persist; echo "LD-ALL-REHEARSAL-DONE"; exit 0
fi
for _st in "${KN_STAGES[@]}"; do
  stagekn "$_st"; _rc=$?
  case "$_rc" in 0) ;; 7|8) KN_CUT+=("$_st(rc=$_rc)") ;; *) KN_BAD+=("$_st(rc=$_rc)") ;; esac
done
{
  echo "VM-KNEE SESSION, REPORTED ONLY (plan $PLAN): suites/TESTS.txt, one score.txt per stage"
  for _st in "${KN_STAGES[@]}"; do
    echo "== $_st"; grep -aE '^(KNREPORT stage=[a-z]+ plan|KNVOIDS|KNKNEE|KNMODEL stage=[a-z]+ (sim-constants )?(registered|inputs|derived)|KNAD|KNSTAGE|STOPS-KN)' "$RUN/$(python3 ./plan_vm_knee.py stage-dir "$_st")/score.txt" 2>/dev/null
  done
  python3 ./s_vm_knee.py final $(for _st in "${KN_STAGES[@]}"; do echo "$RUN/$(python3 ./plan_vm_knee.py stage-dir "$_st")/score.txt"; done)
} > "$RUN/score.txt"
era "LD-ALL end plan $PLAN stages=${KN_STAGES[*]} not-ok=${KN_BAD[*]:-none} cut-at-LD_HARD=${KN_CUT[*]:-none} $(grep -a '^KN-SESSION' "$RUN/score.txt" | cut -c1-200) raptorpath=$(pgrep -xc raptorpath) netns=$(sudo -n ip netns list 2>/dev/null | grep -c '^rp-')"
if [ "${#KN_BAD[@]}" = 0 ] && [ "${#KN_CUT[@]}" = 0 ]; then touch "$RUN/DONE-ALL"; persist; echo "LD-ALL-DONE"; exit 0; fi
# A session cut at LD_HARD with no stage failing is TRUNCATED-ALL: never MERGE-OK (the cut stage reads NOT SHOWN: STOP) and not a failure (exit 7). Any other not-ok stage is FAILED-ALL.
if [ "${#KN_BAD[@]}" = 0 ]; then era "LD-ALL TRUNCATED: plan $PLAN cut at LD_HARD: ${KN_CUT[*]} (not a pass, not a failure)"; touch "$RUN/TRUNCATED-ALL"; persist; echo "LD-ALL-TRUNCATED"; exit 7; fi
fail_all "plan $PLAN: stages not run to the end: ${KN_BAD[*]}${KN_CUT[*]:+; cut at LD_HARD: ${KN_CUT[*]}}"

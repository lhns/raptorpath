#!/bin/bash
# The stack promotion guard (docs/derivations/reg-bbr-stack-promotion.md; plan_stack.py, s_stack.py, stack_score.py): the SESSION ENVELOPE of LD_PLAN = stack-1 | stack-2 | stack-3.
# SOURCED by loopdiag_run_all.sh (SK=1) after the locks, the launch precondition, the budget guard, the tools gates and the definitions of run_suites / reuse_prior_tools; it never returns (every path exits).
# Modelled on loopdiag_offbulk.sh, with the registration fixed in plan_stack.py (no registration file, no environment-selected stage set):
#   stack-1   stage G (B, B2, Z, S, F1 at the four guard cells) then stage C (B, S at 5 GB)      stack-2   stages A (B2 beside B at c8) R (R4 reported) P      stack-3   stages L, M, DB, DR (diagnostics off)
#   LD_REHEARSE=1 (any token) smokes EVERY stage of all three sessions (`plan_stack.py stages all`), no battery, and records the seats (BINSHA.txt, AMENDMENT-STACK.txt). It BUILDS BASE and CAND from their pinned trees
#                 (LD_PIN_BASE / LD_PIN_CAND, registered prefixes) or INSTALLS prebuilt ones (LD_BIN_PREBUILT_<SEAT> + LD_BIN_SHA_<SEAT>: the artefacts the registration pins, built in Docker; offbulk's rehearsal refuses prebuilt).
#                 A launch INSTALLS the rehearsal's binaries by sha (prebuilt + LD_BIN_SHA_<SEAT>) and builds nothing; LD_RUN_SKR names the rehearsal's run dir (ABORT-REHEARSAL-SK).
# Seats: BASE = main's release binary, BASE2 = a second install of the SAME artefact (the B2 arm of stage G and of stage A at c8), CAND = gate-cpu-up. Every binary's sha must equal its registered pin (plan_stack.PIN_SHA; LD_TEST_SEAMS=1 waives it).
# The duplicate-sha abort keeps aborting BASE == CAND and BASE2 == CAND; its one NAMED exception is the BASE / BASE2 pair, and a BASE2 that is not BASE's sha is ABORT-SEAT.
# Budgets (plan_stack.py budget): stack-1 11 886 s, stack-2 13 820 s, stack-3 10 580 s under LD_HARD = launch + 4.5 h; the rehearsal 4 500 s. A stage with under max(1 800, its seconds + 600) left is not started (ABORT-BUDGET, rc 8),
# a cut stage is scored at the n it reached and reads no PASS (TRUNCATED, rc 7), a replacement run (inside the battery: plan_stack.py replace, at most 4 slots a stage, a CAND-seat crash is never replaced) needs 900 s.
# A STOP (fs_over > 0 on an S / F1 row) is a label in the stage's stops sidecar and a STOP marker, not a failure: the stage ran its table and is scored; PASS is withheld.
# Abort classes: ABORT-SEAT, ABORT-BUILD, ABORT-TESTS, ABORT-SMOKE, ABORT-BUDGET, ABORT-SEAM, ABORT-REHEARSAL-SK, ABORT-SCORE.

SKSESSION="$PLAN"
case "$PLAN" in stack-1|stack-2|stack-3|stack-sup) ;; *) fail_all "ABORT-PLAN plan $PLAN is not a stack session (stack-1|stack-2|stack-3|stack-sup)" ;; esac
if [ "$REHEARSE" = 1 ]; then SKSTAGES=($(python3 ./plan_stack.py stages all)); else SKSTAGES=($(python3 ./plan_stack.py stages "$SKSESSION")); fi
[ "${#SKSTAGES[@]}" -gt 0 ] || fail_all "ABORT-PLAN plan $PLAN has no stage; NOTHING WAS RUN"
SKNEED=()      # the seats this session's stages run, in registered order (BASE2 only where stages G and A run)
for _s in $(python3 ./plan_stack.py session-seats); do
  for _st in "${SKSTAGES[@]}"; do
    case " $(python3 ./plan_stack.py stage-seats "$_st") " in *" $_s "*) SKNEED+=("$_s"); break ;; esac
  done
done
era "LD-ALL plan $PLAN seats: ${SKNEED[*]} stages: ${SKSTAGES[*]}"
SKPREFIX_ON=1
if [ "${LD_TEST_SEAMS:-}" = 1 ] && [ "${LD_PIN_PREFIX_CHECK:-}" != 1 ]; then SKPREFIX_ON=0; era "LD-ALL LD_TEST_SEAMS=1: the registered commit-pin prefix checks are DISABLED (a stub run)"; fi
SKSHA_REG=1
if [ "${LD_TEST_SEAMS:-}" = 1 ]; then SKSHA_REG=0; era "LD-ALL LD_TEST_SEAMS=1: the registered binary shas (plan_stack.PIN_SHA) are NOT enforced (a stub run: the stub binaries carry their own shas, LD_BIN_SHA_<SEAT>)"; fi
# ── 0. a launch installs the REHEARSAL's binaries ──
declare -A SKREHSHA SKREHCOMMIT
if [ "$REHEARSE" != 1 ]; then
  { [ -n "${LD_RUN_SKR:-}" ] && [ -f "$LD_RUN_SKR/BINSHA.txt" ] && [ -f "$LD_RUN_SKR/AMENDMENT-STACK.txt" ]; } || fail_all "ABORT-REHEARSAL-SK plan $PLAN needs LD_RUN_SKR (the rehearsal's run dir: BINSHA.txt and AMENDMENT-STACK.txt); NOTHING WAS RUN"
  [ ! -e "$LD_RUN_SKR/FAILED-ALL" ] || fail_all "ABORT-REHEARSAL-SK plan $PLAN: $LD_RUN_SKR has FAILED-ALL (the rehearsal failed); NOTHING WAS RUN"
  for _rs in "${SKSTAGES[@]}"; do
    [ -e "$LD_RUN_SKR/$_rs/REHEARSAL-PASS" ] || fail_all "ABORT-REHEARSAL-SK plan $PLAN: $LD_RUN_SKR/$_rs/REHEARSAL-PASS is missing (the rehearsal did not pass stage $_rs); NOTHING WAS RUN"
  done
  for _s in "${SKNEED[@]}"; do
    read -r _k _seat _sha _commit <<< "$(grep -a "^BINSHA $_s " "$LD_RUN_SKR/AMENDMENT-STACK.txt" | head -n 1)"
    SKREHSHA[$_s]="$_sha"; SKREHCOMMIT[$_s]="${_commit#commit=}"
    [ -n "$_sha" ] || fail_all "ABORT-REHEARSAL-SK plan $PLAN: no 'BINSHA $_s' line in $LD_RUN_SKR/AMENDMENT-STACK.txt; NOTHING WAS RUN"
    _bs="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN_SKR/BINSHA.txt" | head -n 1)"
    [ "$_bs" = "$_sha" ] || fail_all "ABORT-REHEARSAL-SK plan $PLAN seat $_s: AMENDMENT-STACK.txt says $_sha but BINSHA.txt says ${_bs:-<none>}; NOTHING WAS RUN"
    if [ "$SKPREFIX_ON" = 1 ] && [ "$_s" != BASE2 ] && [ "${SKREHCOMMIT[$_s]}" != prebuilt ]; then
      python3 ./plan_stack.py pin-ok "$_s" "${SKREHCOMMIT[$_s]}" || fail_all "ABORT-REHEARSAL-SK plan $PLAN seat $_s: the rehearsal's commit '${SKREHCOMMIT[$_s]}' does not carry the registered prefix ($(python3 ./plan_stack.py pin-prefix "$_s")); NOTHING WAS RUN"
    fi
  done
fi

# ── 1. the commit pins (ABORT-SEAT) of the seats that are BUILT, and the prebuilt switches ──
declare -A SKTREE SKPIN SKPRE
for _s in "${SKNEED[@]}"; do
  SKTREE[$_s]="$_s"
  _pre="LD_BIN_PREBUILT_$_s"
  if [ -n "${!_pre:-}" ]; then SKPRE[$_s]=1; else SKPRE[$_s]=0; fi
  [ "$_s" != BASE2 ] || continue      # no tree and no commit of its own: a second install of BASE's artefact
  if [ "$REHEARSE" != 1 ] && [ "${SKPRE[$_s]}" != 1 ]; then
    fail_all "ABORT-BUILD plan $PLAN launches never build (the rehearsal built or installed $_s): $_pre and LD_BIN_SHA_$_s are required; NOTHING WAS RUN"
  fi
  if [ "${SKPRE[$_s]}" != 1 ]; then      # built: the commit pin is required (no default) and checked against the registered prefix and the tree
    _penv="$(python3 ./plan_stack.py pin "$_s")"; _pv="${!_penv:-}"
    [ -n "$_pv" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: $_penv is unset (the commit pin of a built seat is required, none has a default); NOTHING WAS RUN"
    SKPIN[$_s]="$_pv"
    if [ "$SKPREFIX_ON" = 1 ]; then python3 ./plan_stack.py pin-ok "$_s" "$_pv" || fail_all "ABORT-SEAT plan $PLAN seat $_s: $_penv=$_pv is not the registered commit ($(python3 ./plan_stack.py pin-prefix "$_s")); NOTHING WAS RUN"; fi
    _cf="$ROOT/seats/${SKTREE[$_s]}/COMMIT"
    case "$(cat "$_cf" 2>/dev/null)" in "$_pv"*) ;; *) fail_all "ABORT-SEAT plan $PLAN seat $_s: $_cf is '$(cat "$_cf" 2>/dev/null)', not the pin $_pv ($_penv); NOTHING WAS RUN" ;; esac
  fi
done
era "LD-ALL seat commits: $(for _s in "${SKNEED[@]}"; do echo -n "$_s=${SKPIN[$_s]:-prebuilt} "; done)"

# ── 2. the binaries: built or prebuilt, installed onto the root-owned tmpfs tree, sha-checked against the pins (a rehearsal RECORDS them) ──
sudo -n mkdir -p "$SHM" "$RUN" && sudo -n chmod 1777 "$SHM" "$RUN" || fail_all "ABORT-SHM cannot create the root-owned tmpfs tree"
declare -A SKBIN SKSHA SKSRC
mkdir -p "$RUN/binsstack"
T0=$(date +%s)
: > "$RUN/BINSHA.txt"
for _s in "${SKNEED[@]}"; do
  _tree="${SKTREE[$_s]:-$_s}"; _pre="LD_BIN_PREBUILT_$_s"; _pin="LD_BIN_SHA_$_s"; _out="$SHM/bin-$_s/raptorpath"
  _pre_v="${!_pre:-}"; _pin_v="${!_pin:-}"
  if [ "$_s" = BASE2 ]; then      # the second install of BASE's artefact: its prebuilt file and sha default to BASE's
    _bpre="LD_BIN_PREBUILT_BASE"; _bpin="LD_BIN_SHA_BASE"
    [ -n "$_pre_v" ] || _pre_v="${!_bpre:-}"
    [ -n "$_pin_v" ] || _pin_v="${!_bpin:-}"
  fi
  sudo -n mkdir -p "$SHM/bin-$_s" && sudo -n chmod 1777 "$SHM/bin-$_s" || fail_all "ABORT-SHM cannot create $SHM/bin-$_s"
  if [ "$_s" = BASE2 ] && [ -z "$_pre_v" ]; then      # a rehearsal that built BASE: BASE2 is that very binary, installed a second time
    _src="${SKSRC[BASE]}"; era "LD-ALL seat BASE2: a second install of BASE's binary ($_src)"
  elif [ -n "$_pre_v" ]; then
    [ -n "$_pin_v" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre needs $_pin (the registered sha); NOTHING WAS RUN"
    [ -f "$_pre_v" ] && [ -x "$_pre_v" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre=$_pre_v is not an executable file; NOTHING WAS RUN"
    _src="$_pre_v"; era "LD-ALL seat $_s: binary prebuilt from $_src (no build)"
  else
    _sdir="$ROOT/seats/$_tree/src/raptorpath"; _tgt="$ROOT/target-$_s"
    [ -d "$_sdir" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: no source tree $_sdir"
    [ ! -e "$_sdir/target" ] && [ ! -e "$_tgt" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: $_sdir/target or $_tgt is not fresh"
    ( cd "$_sdir" && CARGO_TARGET_DIR="$_tgt" CARGO_BUILD_JOBS=4 "$CARGO" build --release --bin raptorpath ) > "$ROOT/build-$_s.log" 2>&1 || fail_all "ABORT-BUILD plan $PLAN seat $_s ($ROOT/build-$_s.log)"
    _src="$_tgt/release/raptorpath"
  fi
  SKSRC[$_s]="$_src"
  sudo -n install -m 0755 -o root -g root "$_src" "$_out" || fail_all "ABORT-BUILD plan $PLAN seat $_s: copy"
  SKBIN[$_s]="$_out"; SKSHA[$_s]="$(sha256sum "$_out" | cut -d' ' -f1)"
  echo "${SKSHA[$_s]}  $_out  seat=$_s commit=${SKPIN[$_s]:-prebuilt}" >> "$RUN/BINSHA.txt"
  cp "$_src" "$RUN/binsstack/$_s-raptorpath" || fail_all "ABORT-BUILD plan $PLAN: cannot keep $_s's binary in $RUN/binsstack"
  if [ -n "$_pin_v" ]; then
    [ "${SKSHA[$_s]}" = "$_pin_v" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: built / installed ${SKSHA[$_s]} != pinned $_pin $_pin_v"
    era "LD-ALL seat $_s binary ${SKSHA[$_s]} equals its pin"
  elif [ "$REHEARSE" = 1 ]; then
    era "LD-ALL seat $_s binary ${SKSHA[$_s]} RECORDED (no $_pin: the rehearsal records it for the launch)"
  else
    fail_all "ABORT-BUILD plan $PLAN seat $_s: a launch needs $_pin (the sha the rehearsal recorded); NOTHING WAS RUN"
  fi
  if [ "$SKSHA_REG" = 1 ]; then
    _reg="$(python3 ./plan_stack.py pin-sha "$_s")"
    [ "${SKSHA[$_s]}" = "$_reg" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary ${SKSHA[$_s]} is not the registered artefact $_reg (plan_stack.PIN_SHA); NOTHING WAS RUN"
  fi
  if [ -n "${SKREHSHA[$_s]:-}" ]; then
    [ "${SKSHA[$_s]}" = "${SKREHSHA[$_s]}" ] || fail_all "ABORT-REHEARSAL-SK plan $PLAN seat $_s: ${SKSHA[$_s]} is not the rehearsal's binary ${SKREHSHA[$_s]} (BINSHA.txt of $LD_RUN_SKR)"
  fi
done
era "LD-ALL seats installed wall=$(( $(date +%s) - T0 ))s"
# the duplicate-sha abort: two seats that are one binary are no comparison. The ONE named exception is the BASE / BASE2 pair (the same artefact installed twice: stage G's A/A seat); BASE2 must then BE BASE's sha
if [ -n "${SKSHA[BASE2]:-}" ]; then
  [ "${SKSHA[BASE2]}" = "${SKSHA[BASE]}" ] || fail_all "ABORT-SEAT plan $PLAN: BASE2 (${SKSHA[BASE2]}) is not BASE's binary (${SKSHA[BASE]}): the A/A seat must be a second install of the same artefact; NOTHING WAS RUN"
fi
for _a in "${SKNEED[@]}"; do for _b in "${SKNEED[@]}"; do
  [[ "$_a" < "$_b" ]] || continue
  [ "${SKSHA[$_a]}" = "${SKSHA[$_b]}" ] || continue
  [ "$_a/$_b" = "BASE/BASE2" ] && continue      # the named exception (plan_stack.SAME_BINARY_PAIR)
  fail_all "ABORT-BUILD plan $PLAN: seats $_a and $_b are the same binary (${SKSHA[$_a]})"
done; done
# ── 3. the seat identity strings (plan_stack.py strings: need / forbid) ──
for _s in "${SKNEED[@]}"; do
  while read -r _kind _str; do
    [ -n "$_kind" ] || continue
    case "$_kind" in
      need) grep -aqF -- "$_str" "${SKBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary has no '$_str' string: it is not the registered build" ;;
      forbid) ! grep -aqF -- "$_str" "${SKBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary carries '$_str': it is not the registered build" ;;
    esac
  done < <(python3 ./plan_stack.py strings "$_s")
done
era "LD-ALL seat identity strings hold for ${SKNEED[*]}"

# ── 4. the tools tests (python and bash): a rehearsal always runs them; a launch reuses them (LD_PRIOR_TOOLS) on a byte-identical tools/l1, else runs them ──
SD="$RUN/suites"; mkdir -p "$SD"
ENGINE_SUITES=0; ENGINE_WHY="(stack guard: the engine suites ran in CI on the merged trees; the tools tests run)"
if [ "$REHEARSE" != 1 ] && [ -n "${LD_PRIOR_TOOLS:-}" ] && reuse_prior_tools; then
  echo "ENGINE-SUITES-REUSED $ENGINE_WHY" > "$SD/TESTS.txt"; echo "TOOLS-TESTS-REUSED $PRIOR_TOOLS_DIR" >> "$SD/TESTS.txt"
else
  run_suites || fail_all "ABORT-TESTS ($SD/TESTS.txt)"
fi
era "LD-ALL tools tests ok"

# ── 5. one stage ──
SK_EXIT_NONPASS=7
SKSTOPPED=()
stagesk() { # name (g c a r p m l db dr)
  local name="$1" up bplan dir smk scr bto brc ok=0 s sbrc smrc T1 seats
  up="$(echo "$name" | tr a-z A-Z)"
  bplan="$(python3 ./plan_stack.py stage-plan "$name" "$SKSESSION")"
  dir="$RUN/$name"; mkdir -p "$dir"
  seats="$(python3 ./plan_stack.py stage-seats "$up")"
  local SENV=(LD_OUTDIR="$dir" LD_HARD="${LD_HARD:-}" LD_REHEARSE="$REHEARSE" LD_WITNESS54=0 LD_WITNESS64=0 LD_SEATS69="$seats" LD_SK=1 LD_BIN="${SKBIN[CAND]}" LD_SHA="${SKSHA[CAND]}" LD_PLAN="$bplan")
  [ "${LD_TEST_SEAMS:-}" != 1 ] || SENV+=(LD_BLOCK_ROW_S="${LD_BLOCK_ROW_S:-}" LD_ROW_BYTES="${LD_ROW_BYTES:-}" LD_TEST_SEAMS=1 LD_STACK_GROUPS="${LD_STACK_GROUPS:-}")
  for s in $seats; do SENV+=("LD_BIN_$s=${SKBIN[$s]}" "LD_SHA_$s=${SKSHA[$s]}"); done
  SENV+=(LD_SLOT_ROOT="$SHM/slots-$name")      # the randomised binary slots: the battery installs a fresh copy of each arm's seat binary per group under this root (plan_stack.py slots)
  smk=(smoke "$bplan"); scr=(score "$bplan")
  if [ "$REHEARSE" = 1 ]; then
    era "LD-ALL stage $name smoke; $(prec_samples | cut -d" " -f2-) io=$(grep '^full' "$PROCFS"/pressure/io)"
    local smkto=$(( LD_HARD - $(date +%s) )); [ "$smkto" -le 1800 ] || smkto=1800
    if [ "$smkto" -lt 1 ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: no time left before LD_HARD"; return 1; fi
    timeout "$smkto" sudo -n env "${SENV[@]}" LD_TAG=smoke LD_SMOKE=1 bash ./loopdiag_battery.sh
    sbrc=$?
    if [ "$sbrc" = "124" ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: the smoke timed out after ${smkto}s"; return 1; fi
    python3 ./s_stack.py "${smk[@]}" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1
    smrc=$?
    if [ "$sbrc" != "0" ] || [ "$smrc" != "0" ]; then cat "$dir/smoke-check.txt" 2>/dev/null; touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name (smoke-check.txt)"; return 1; fi
    cat "$dir/smoke-check.txt"; touch "$dir/SMOKE-PASS" "$dir/REHEARSAL-PASS"; era "LD-ALL stage $name SMOKE-PASS (rehearsal: smoke only, no battery)"
    return 2
  fi
  bto=$(( LD_HARD - $(date +%s) ))
  local minst; minst="$(python3 ./plan_stack.py min-stage "$up" "$SKSESSION")"
  if [ "$bto" -lt "$minst" ]; then era "ABORT-BUDGET stage $name: ${bto}s left before LD_HARD (need $minst): not started"; touch "$dir/NOT-STARTED"; return 8; fi
  T1=$(date +%s)
  timeout "$bto" sudo -n env "${SENV[@]}" LD_TAG=ld bash ./loopdiag_battery.sh
  brc=$?
  era "LD-ALL stage $name battery rc=$brc wall=$(( $(date +%s) - T1 ))s"
  local fault=0
  # the battery's ledger is created under `sudo -n` (root-owned): the envelope's own records go to user-owned sidecars beside it; a failed write is a harness fault
  sidecar_write() { printf '%s\n' "$2" >> "$1" || { era "ABORT-SCORE stage $name: cannot write $1: a harness fault"; fault=1; return 1; }; }
  if [ "$brc" = "124" ]; then
    sidecar_write "$dir/truncated-stack.txt" "LD-BATTERY-TRUNCATED at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the battery hit LD_HARD"
  elif [ "$brc" != "0" ]; then
    era "ABORT-BATTERY stage $name: the battery exited $brc (not 0, not the timeout's 124): a harness fault, the stage is not DONE"; fault=1
  fi
  local stopsl; stopsl="$(python3 ./s_stack.py stops "$bplan" "$dir/ld.log" 2>/dev/null)"
  case "$stopsl" in
    "STOPS-STACK count=0 "*) sidecar_write "$dir/stops-stack.txt" "$stopsl" ;;
    "STOPS-STACK count="*) sidecar_write "$dir/stops-stack.txt" "$stopsl"; touch "$dir/STOP"; SKSTOPPED+=("$name"); era "STOP stage $name: $stopsl (a label: the stage ran its full table and is scored; PASS is withheld)" ;;
    *) era "ABORT-SCORE stage $name: the stop reader failed (no STOPS-STACK line): a harness fault, not a stop"; fault=1 ;;
  esac
  python3 ./s_stack.py "${scr[@]}" "$dir/ld.log" > "$dir/score.txt" 2>&1; local scrc=$?
  [ "$scrc" = 0 ] || { era "ABORT-SCORE stage $name: the scorer exited $scrc ($dir/score.txt): a harness fault, not a verdict"; fault=1; }
  [ "$brc" = "0" ] && [ "$fault" = 0 ] && python3 ./plan_stack.py check "$bplan" "$dir/ld.log" && ok=1
  era "LD-ALL stage $name end ok=$ok fault=$fault $(grep -aE '^(STACKREPORT|STACKVOIDS|STOPS-STACK)' "$dir/score.txt" | tr '\n' ';' | cut -c1-300)"
  [ "$fault" = 1 ] && return 1
  [ -e "$dir/TRUNCATED" ] && return 7
  [ "$ok" = "1" ] && touch "$dir/DONE" && return 0
  return 1
}

# ── 6. the session ──
if [ "$REHEARSE" = 1 ]; then
  for _st in "${SKSTAGES[@]}"; do
    stagesk "$_st"; _rc=$?
    [ "$_rc" = "2" ] && continue
    fail_all "rehearsal: stage $_st smoke did not pass ($_st)"
  done
  {
    echo "AMENDMENT-STACK plan $PLAN rehearsal $(date -u +%FT%TZ)"
    for _s in "${SKNEED[@]}"; do echo "BINSHA $_s ${SKSHA[$_s]} commit=${SKPIN[$_s]:-prebuilt}"; done
    echo "TOOLS-MANIFEST $(sha256sum "$SD/TOOLS-MANIFEST.sha256" 2>/dev/null | cut -d' ' -f1)"
  } > "$RUN/AMENDMENT-STACK.txt"
  cat "$RUN/AMENDMENT-STACK.txt"
  persist; echo "LD-ALL-REHEARSAL-DONE"; exit 0
fi
SKBAD=(); SKCUT=()
for _st in "${SKSTAGES[@]}"; do
  stagesk "$_st"; _rc=$?
  case "$_rc" in 0) ;; 7|8) SKCUT+=("$_st(rc=$_rc)") ;; *) SKBAD+=("$_st(rc=$_rc)") ;; esac
done
# the session's score.txt: each stage's report, then the stack scorer's text (ends in STACK-LABEL); a scorer that dies is ABORT-SCORE, never a verdict
{
  echo "STACK GUARD (reg-bbr-stack-promotion.md, session $PLAN): suites/TESTS.txt, one score.txt per stage"
  for _st in "${SKSTAGES[@]}"; do
    echo "== $_st"; grep -aE '^(STACKREPORT|STACKVOIDS|STACKCELL|STOPS-STACK|NO VERDICT|UNSCOREABLE)' "$RUN/$_st/score.txt" 2>/dev/null; ls "$RUN/$_st" 2>/dev/null | grep -a '^FAILED-' | sed 's/^/MARKER /'
  done
  [ "${#SKSTOPPED[@]}" = 0 ] || echo "SESSION-STOPS-STACK stages=${SKSTOPPED[*]} (a label: every stage ran its full table; PASS is withheld on them)"
} > "$RUN/score.txt"
_args=()
for _st in "${SKSTAGES[@]}"; do
  [ -e "$RUN/$_st/ld.log" ] || continue
  case "$_st" in db|dr) ;; *) _args+=("$(echo "$_st" | tr a-z A-Z)=$RUN/$_st/ld.log") ;; esac
done
if [ "${#_args[@]}" -gt 0 ] && [ "$SKSESSION" != stack-sup ]; then      # the supplement (section 10) is read on the host: its 4 rows are not a stage ledger
  _stopflag=(); [ "${#SKSTOPPED[@]}" = 0 ] || _stopflag=(--stops "${#SKSTOPPED[@]}")
  _shaenv=(); for _s in "${!SKSHA[@]}"; do _shaenv+=("LD_SHA_$_s=${SKSHA[$_s]}"); done      # the scorer compares each row's bin_sha with PIN_SHA (with LD_TEST_SEAMS=1, with these stub shas)
  if ! env ${_shaenv[@]+"${_shaenv[@]}"} python3 ./stack_score.py score --label "$SKSESSION" ${_stopflag[@]+"${_stopflag[@]}"} --out "$RUN/score-stack.txt" "${_args[@]}" > "$RUN/score-stack.err" 2>&1; then
    era "ABORT-SCORE plan $PLAN: stack_score.py exited non-zero ($RUN/score-stack.err): a harness fault, not a verdict"; SKBAD+=("stack-score")
  else
    cat "$RUN/score-stack.txt" >> "$RUN/score.txt"
  fi
fi
era "LD-ALL end plan $PLAN stages=${SKSTAGES[*]} not-ok=${SKBAD[*]:-none} cut-at-LD_HARD=${SKCUT[*]:-none} raptorpath=$(pgrep -xc raptorpath) netns=$(sudo -n ip netns list 2>/dev/null | grep -c '^rp-')"
if [ "${#SKBAD[@]}" = 0 ] && [ "${#SKCUT[@]}" = 0 ]; then touch "$RUN/DONE-ALL"; [ "${#SKSTOPPED[@]}" = 0 ] || touch "$RUN/STOPPED-ALL"; persist; echo "LD-ALL-DONE"; exit 0; fi
if [ "${#SKBAD[@]}" = 0 ]; then era "LD-ALL TRUNCATED: plan $PLAN cut at LD_HARD: ${SKCUT[*]} (verdicts read TRUNCATED; not a pass, not a failure)"; touch "$RUN/TRUNCATED-ALL"; persist; echo "LD-ALL-TRUNCATED"; exit $SK_EXIT_NONPASS; fi
fail_all "plan $PLAN: stages not run to the end: ${SKBAD[*]}${SKCUT[*]:+; cut at LD_HARD: ${SKCUT[*]}}"

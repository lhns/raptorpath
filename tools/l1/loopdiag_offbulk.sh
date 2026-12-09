#!/bin/bash
# The off-Bulk merge guard (docs/derivations/guard-offbulk.md offbulk-v2; plan_offbulk.py, s_offbulk.py, offbulk_guard.py): the SESSION ENVELOPE of LD_PLAN = offbulk-1 | offbulk-2 | offbulk-3 | offbulk-c.
# SOURCED by loopdiag_run_all.sh (OB=1) after the locks, the launch precondition, the budget guard, the tools gates and the definitions of run_suites / reuse_prior_tools; it never returns (every path exits).
# Modelled on loopdiag_p69.sh (seats BASE and CAND only: the change under test is the CAND tree, BASE is main at the merge base, both pinned by the registration), with the stage set made data:
#   LD_OB_REG        the registration file (section 9.1 block): its commits are the pins' prefixes (ABORT-SEAT), its law gauge token is a string both binaries must hold, its extensions the stages.
#   offbulk-1        a plain change: stage G (plan 41d, B against CAND, LD_WITNESS69 = g2) then the core A R P M. A default-off change: stage G (the arm on, LD_OB_ARM_ENV) then GZ (the arm off).
#   offbulk-2        a plain change: the extensions (L E C). A default-off change: the core A R P M with three arms (B, Z, G).
#   offbulk-3        a default-off change's extensions.   offbulk-c   a confirmation run: the one stage LD_OB_CONFIRM_STAGE alone, seeds 43 and 8 (plan_offbulk SEEDS_CONFIRM).
#   LD_REHEARSE=1 (any token) BUILDS BASE and CAND (pins LD_PIN_BASE / LD_PIN_CAND), records the shas ($RUN/BINSHA.txt, AMENDMENT-OB.txt), saves the binaries ($RUN/binsob), runs the tools tests and the smoke of
#                 EVERY stage of EVERY session of the registration (`plan_offbulk.py stages all`), no battery. A launch INSTALLS the rehearsal's binaries by sha (LD_BIN_PREBUILT_<SEAT> + LD_BIN_SHA_<SEAT>) and builds nothing;
#                 LD_RUN_OBR names the rehearsal's run dir (ABORT-REHEARSAL-OB), LD_RUN_OB1 offbulk-1's run dir for the sessions after it (ABORT-ORDER; its binaries must be equal by sha).
# Batch 2 (the registration with `registration stages D, TF, TH` and `KCPU:`): offbulk-1 = G A R, offbulk-2 = P M E, offbulk-3 = C D TF TH (plan_offbulk.py sessions / budget-table); seats BASE KCPU MID CAND (pins LD_PIN_<SEAT>); a stage's seats are those of its arms
# (D: BASE KCPU, TF and TH: BASE); stage G's S arm and stage C carry the registration's `Arm env` (plan_offbulk.g_arm_env / armspec_of); a stage starts with max(1 800, its worst case + 600) s before LD_HARD (plan_offbulk.py min-stage).
# CPU measurement (docs/derivations/reg-cpu-main-measurement.md: identity, no core stage, no extension, `Stage groups: D 36, DB 36, DR 36`, `Sessions: 1 = DB, D, DR`): offbulk-1 runs the diagnostics-off stages DB (Bulk), D (Auto), DR (Realtime, rho = 1) as obDB / obD / obDR, B and C only; read on the host by cpu_main.py.
# Budgets (section 7): offbulk-1 core worst case 15 000 s, LD_HARD = launch + 4.5 h; a default-off offbulk-1 7 320 s (+ 3 h) and offbulk-2 15 080 s (+ 4.5 h); the rehearsal 4 500 s. A stage with under 1800 s left is not
# started (ABORT-BUDGET, rc 8), a cut stage is scored at the n it reached and reads no PASS (TRUNCATED, rc 7), a replacement run needs 900 s. The form has no STOP label (nothing to leak): a stop sidecar reads count=0.
# Replacement: a precondition-witness void is re-run ONCE inside the battery (plan_offbulk.py replace: at most 4 slots per stage; a CAND crash is a finding and never replaced); stage G uses 41d's own rule.
# Abort classes: ABORT-SEAT, ABORT-BUILD, ABORT-TESTS, ABORT-SMOKE, ABORT-BUDGET, ABORT-ORDER, ABORT-SEAM, ABORT-REHEARSAL-OB, ABORT-REG.
# Host side: the guard.txt of record is re-scored on the host from the pulled run dirs (offbulk_guard.py score); this script writes the session's own guard-session.txt from the stages it ran.

G_ROWSOB=96     # stage G's registered design (test_stubrun's fast mode shrinks it)
OBSESSION="$PLAN"
case "$PLAN" in offbulk-1|offbulk-2|offbulk-3|offbulk-c) ;; *) fail_all "ABORT-PLAN plan $PLAN is not an off-Bulk session (offbulk-1|offbulk-2|offbulk-3|offbulk-c)" ;; esac
[ -n "${LD_OB_REG:-}" ] && [ -f "$LD_OB_REG" ] || fail_all "ABORT-REG plan $PLAN needs LD_OB_REG (the registration file: guard-offbulk.md section 9.1 block); NOTHING WAS RUN"
export LD_OB_REG
python3 ./plan_offbulk.py parse "$LD_OB_REG" > /dev/null 2> "$RUN/reg-parse.err" || fail_all "ABORT-REG plan $PLAN: $LD_OB_REG does not parse ($(head -c 300 "$RUN/reg-parse.err" 2>/dev/null))"
if [ "$OBSESSION" = "offbulk-c" ]; then
  [ -n "${LD_OB_CONFIRM_STAGE:-}" ] || fail_all "ABORT-REG plan offbulk-c needs LD_OB_CONFIRM_STAGE (the argmin stage, one letter); NOTHING WAS RUN"
  export LD_OB_CONFIRM_STAGE
  export LD_OB_CONFIRM=1      # plan_offbulk.py's tables become the confirmation's (seeds 43 and 8; LD_OB_CONFIRM_CELL and LD_OB_CONFIRM_ARMS narrow them to the argmin pool)
fi
if [ "$REHEARSE" = 1 ]; then OBSTAGES=($(python3 ./plan_offbulk.py stages all)); else OBSTAGES=($(python3 ./plan_offbulk.py stages "$OBSESSION")); fi
[ "${#OBSTAGES[@]}" -gt 0 ] || fail_all "ABORT-REG plan $PLAN: the registration has no stage in this session (a plain change has no offbulk-3; a change with no extension has no offbulk-2); NOTHING WAS RUN"
OBNEED=($(python3 ./plan_offbulk.py session-seats))      # BASE and CAND; a batched guard (6.1) adds MID, the stack minus its last member
era "LD-ALL plan $PLAN seats: ${OBNEED[*]} stages: ${OBSTAGES[*]} reg=$LD_OB_REG"
if [ "$OBSESSION" = "offbulk-c" ]; then      # the confirmation's run order, printed once: plan69's rotation by (group + cell index), which for two arms alternates B,C / C,B per group
  python3 ./plan_offbulk.py plan "ob$(echo "$LD_OB_CONFIRM_STAGE" | tr a-z A-Z)" > "$RUN/confirm-order.txt" 2> "$RUN/confirm-order.err" || fail_all "ABORT-REG plan $PLAN: the confirmation table does not build ($RUN/confirm-order.err); NOTHING WAS RUN"
  era "CONFIRM-ORDER rows=$(wc -l < "$RUN/confirm-order.txt") arms=$(awk '{printf "%s%s", (NR>1?" ":""), $3}' "$RUN/confirm-order.txt") (file $RUN/confirm-order.txt)"
fi

# ── 0. session order: the sessions after offbulk-1 run the binaries of offbulk-1 (by sha) ──
declare -A OBRECSHA
if [ "$OBSESSION" != "offbulk-1" ]; then
  if [ -n "${LD_RUN_OB1:-}" ]; then
    for _s in "${OBNEED[@]}"; do
      OBRECSHA[$_s]="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN_OB1/BINSHA.txt" 2>/dev/null | head -n 1)"
      [ -n "${OBRECSHA[$_s]}" ] || fail_all "ABORT-ORDER plan $PLAN: no seat=$_s line in $LD_RUN_OB1/BINSHA.txt; NOTHING WAS RUN"
    done
  elif [ "$REHEARSE" != 1 ]; then
    fail_all "ABORT-ORDER plan $PLAN needs LD_RUN_OB1 (offbulk-1's run dir: its BINSHA.txt names the seats' shas); NOTHING WAS RUN"
  fi
fi
OBPREFIX_ON=1
if [ "${LD_TEST_SEAMS:-}" = 1 ] && [ "${LD_PIN_PREFIX_CHECK:-}" != 1 ]; then OBPREFIX_ON=0; era "LD-ALL LD_TEST_SEAMS=1: the registered commit-pin prefix checks are DISABLED (a stub run)"; fi
# ── 0b. a launch installs the REHEARSAL's binaries ──
declare -A OBREHSHA
if [ "$REHEARSE" != 1 ]; then
  { [ -n "${LD_RUN_OBR:-}" ] && [ -f "$LD_RUN_OBR/BINSHA.txt" ] && [ -f "$LD_RUN_OBR/AMENDMENT-OB.txt" ]; } || fail_all "ABORT-REHEARSAL-OB plan $PLAN needs LD_RUN_OBR (the rehearsal's run dir: BINSHA.txt and AMENDMENT-OB.txt); NOTHING WAS RUN"
  [ ! -e "$LD_RUN_OBR/FAILED-ALL" ] || fail_all "ABORT-REHEARSAL-OB plan $PLAN: $LD_RUN_OBR has FAILED-ALL (the rehearsal failed); NOTHING WAS RUN"
  for _rs in "${OBSTAGES[@]}"; do
    [ -e "$LD_RUN_OBR/$_rs/REHEARSAL-PASS" ] || fail_all "ABORT-REHEARSAL-OB plan $PLAN: $LD_RUN_OBR/$_rs/REHEARSAL-PASS is missing (the rehearsal did not pass stage $_rs); NOTHING WAS RUN"
  done
  for _s in "${OBNEED[@]}"; do
    read -r _k _seat _sha _commit <<< "$(grep -a "^BINSHA $_s " "$LD_RUN_OBR/AMENDMENT-OB.txt" | head -n 1)"
    OBREHSHA[$_s]="$_sha"
    [ -n "$_sha" ] || fail_all "ABORT-REHEARSAL-OB plan $PLAN: no 'BINSHA $_s' line in $LD_RUN_OBR/AMENDMENT-OB.txt; NOTHING WAS RUN"
    _bs="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN_OBR/BINSHA.txt" | head -n 1)"
    [ "$_bs" = "$_sha" ] || fail_all "ABORT-REHEARSAL-OB plan $PLAN seat $_s: AMENDMENT-OB.txt says $_sha but BINSHA.txt says ${_bs:-<none>}; NOTHING WAS RUN"
    if [ "$OBPREFIX_ON" = 1 ]; then
      _pp="$(python3 ./plan_offbulk.py pin-prefix "$_s")"
      case "${_commit#commit=}" in "$_pp"*) ;; *) fail_all "ABORT-REHEARSAL-OB plan $PLAN seat $_s: the rehearsal's commit '${_commit#commit=}' does not carry the registration's prefix $_pp; NOTHING WAS RUN" ;; esac
    fi
  done
fi

# ── 1. the commit pins (ABORT-SEAT) and the source trees of the seats that are BUILT ──
declare -A OBTREE OBPIN OBPRE
for _s in "${OBNEED[@]}"; do
  OBTREE[$_s]="$_s"
  _pre="LD_BIN_PREBUILT_$_s"
  if [ -n "${!_pre:-}" ]; then OBPRE[$_s]=1; else OBPRE[$_s]=0; fi
  if [ "$REHEARSE" = 1 ] && [ "${OBPRE[$_s]}" = 1 ]; then
    fail_all "ABORT-SEAT plan $PLAN rehearsal: $_pre is refused (the rehearsal BUILDS every seat from its pinned tree and records the shas; a launch installs them); NOTHING WAS RUN"
  fi
  if [ "$REHEARSE" != 1 ] && [ "${OBPRE[$_s]}" != 1 ]; then
    fail_all "ABORT-BUILD plan $PLAN launches never build (the rehearsal built and saved $_s): $_pre and LD_BIN_SHA_$_s are required; NOTHING WAS RUN"
  fi
  _penv="$(python3 ./plan_offbulk.py pin "$_s")"; _pv="${!_penv:-}"
  if [ "${OBPRE[$_s]}" != 1 ] || [ "$OBSESSION" = "offbulk-1" ]; then
    [ -n "$_pv" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: $_penv is unset (the commit pin of a seat is required, none has a default); NOTHING WAS RUN"
    OBPIN[$_s]="$_pv"
    if [ "$OBPREFIX_ON" = 1 ]; then
      _pp="$(python3 ./plan_offbulk.py pin-prefix "$_s")"
      case "$_pv" in "$_pp"*) ;; *) fail_all "ABORT-SEAT plan $PLAN seat $_s: $_penv=$_pv is not the registration's commit $_pp; NOTHING WAS RUN" ;; esac
    fi
  fi
  if [ "${OBPRE[$_s]}" != 1 ]; then
    _cf="$ROOT/seats/${OBTREE[$_s]}/COMMIT"
    case "$(cat "$_cf" 2>/dev/null)" in "$_pv"*) ;; *) fail_all "ABORT-SEAT plan $PLAN seat $_s: $_cf is '$(cat "$_cf" 2>/dev/null)', not the pin $_pv ($_penv); NOTHING WAS RUN" ;; esac
  fi
done
era "LD-ALL seat commits: $(for _s in "${OBNEED[@]}"; do echo -n "$_s=${OBPIN[$_s]:-prebuilt} "; done)"

# ── 2. the binaries: built or prebuilt, installed onto the root-owned tmpfs tree, sha-checked against the pins (a rehearsal RECORDS them) ──
sudo -n mkdir -p "$SHM" "$RUN" && sudo -n chmod 1777 "$SHM" "$RUN" || fail_all "ABORT-SHM cannot create the root-owned tmpfs tree"
declare -A OBBIN OBSHA
mkdir -p "$RUN/binsob"
T0=$(date +%s)
: > "$RUN/BINSHA.txt"
for _s in "${OBNEED[@]}"; do
  _tree="${OBTREE[$_s]}"; _pre="LD_BIN_PREBUILT_$_s"; _pin="LD_BIN_SHA_$_s"; _out="$SHM/bin-$_s/raptorpath"
  sudo -n mkdir -p "$SHM/bin-$_s" && sudo -n chmod 1777 "$SHM/bin-$_s" || fail_all "ABORT-SHM cannot create $SHM/bin-$_s"
  if [ "${OBPRE[$_s]}" = 1 ]; then
    [ -n "${!_pin:-}" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre needs $_pin (the registered sha); NOTHING WAS RUN"
    [ -f "${!_pre}" ] && [ -x "${!_pre}" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre=${!_pre} is not an executable file; NOTHING WAS RUN"
    _src="${!_pre}"; era "LD-ALL seat $_s: binary prebuilt from $_src (no build)"
  else
    _sdir="$ROOT/seats/$_tree/src/raptorpath"; _tgt="$ROOT/target-$_s"
    [ -d "$_sdir" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: no source tree $_sdir"
    [ ! -e "$_sdir/target" ] && [ ! -e "$_tgt" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: $_sdir/target or $_tgt is not fresh"
    ( cd "$_sdir" && CARGO_TARGET_DIR="$_tgt" CARGO_BUILD_JOBS=4 "$CARGO" build --release --bin raptorpath ) > "$ROOT/build-$_s.log" 2>&1 || fail_all "ABORT-BUILD plan $PLAN seat $_s ($ROOT/build-$_s.log)"
    _src="$_tgt/release/raptorpath"
  fi
  sudo -n install -m 0755 -o root -g root "$_src" "$_out" || fail_all "ABORT-BUILD plan $PLAN seat $_s: copy"
  OBBIN[$_s]="$_out"; OBSHA[$_s]="$(sha256sum "$_out" | cut -d' ' -f1)"
  echo "${OBSHA[$_s]}  $_out  seat=$_s commit=${OBPIN[$_s]:-prebuilt}" >> "$RUN/BINSHA.txt"
  cp "$_src" "$RUN/binsob/$_s-raptorpath" || fail_all "ABORT-BUILD plan $PLAN: cannot keep $_s's binary in $RUN/binsob"
  if [ -n "${!_pin:-}" ]; then
    [ "${OBSHA[$_s]}" = "${!_pin}" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: built / installed ${OBSHA[$_s]} != pinned $_pin ${!_pin}"
    era "LD-ALL seat $_s binary ${OBSHA[$_s]} equals its pin"
  elif [ "$REHEARSE" = 1 ]; then
    era "LD-ALL seat $_s binary ${OBSHA[$_s]} RECORDED (no $_pin: the rehearsal records it for the launch)"
  else
    fail_all "ABORT-BUILD plan $PLAN seat $_s: a launch needs $_pin (the sha the rehearsal recorded); NOTHING WAS RUN"
  fi
  if [ -n "${OBREHSHA[$_s]:-}" ]; then
    [ "${OBSHA[$_s]}" = "${OBREHSHA[$_s]}" ] || fail_all "ABORT-REHEARSAL-OB plan $PLAN seat $_s: ${OBSHA[$_s]} is not the rehearsal's binary ${OBREHSHA[$_s]} (BINSHA.txt of $LD_RUN_OBR)"
  fi
  if [ -n "${OBRECSHA[$_s]:-}" ]; then
    [ "${OBSHA[$_s]}" = "${OBRECSHA[$_s]}" ] || fail_all "ABORT-ORDER plan $PLAN seat $_s: ${OBSHA[$_s]} is not offbulk-1's binary ${OBRECSHA[$_s]} (BINSHA.txt of $LD_RUN_OB1)"
    era "LD-ALL seat $_s is offbulk-1's binary"
  fi
done
[ "${LD_OB_AA:-}" != "1" ] || { : > "$RUN/AA"; era "LD-ALL A/A calibration: every seat one binary, marker $RUN/AA (the guard prints GUARD-AA and the per-arm window readings)"; }
era "LD-ALL seats installed wall=$(( $(date +%s) - T0 ))s"
for _a in "${OBNEED[@]}"; do for _b in "${OBNEED[@]}"; do
  [[ "$_a" < "$_b" ]] && [ "${LD_OB_AA:-}" = "1" ] && [ "${OBSHA[$_a]}" != "${OBSHA[$_b]}" ] && fail_all "ABORT-BUILD plan $PLAN: LD_OB_AA=1 is the S-vs-S calibration and needs every seat the same binary, but $_a (${OBSHA[$_a]}) != $_b (${OBSHA[$_b]})"
  [[ "$_a" < "$_b" ]] && [ "${OBSHA[$_a]}" = "${OBSHA[$_b]}" ] && { [ "${LD_OB_AA:-}" = "1" ] && [ "${OBPIN[$_a]:-}" = "${OBPIN[$_b]:-}" ] || fail_all "ABORT-BUILD plan $PLAN: seats $_a and $_b are the same binary (${OBSHA[$_a]})"; }      # LD_OB_AA=1 (the A/A calibration: both arms the same commit and binary) is the one explicit exception
done; done
# ── 3. the seat identity strings (plan_offbulk.py strings: RWM_STORE and the registered law gauge token) ──
for _s in "${OBNEED[@]}"; do
  while read -r _kind _str; do
    case "$_kind" in
      need) grep -aqF -- "$_str" "${OBBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary has no '$_str' string: it is not the registered build" ;;
      forbid) ! grep -aqF -- "$_str" "${OBBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary carries '$_str': it is not the registered build" ;;
    esac
  done < <(python3 ./plan_offbulk.py strings "$_s")
done
era "LD-ALL seat identity strings hold for ${OBNEED[*]}"

# ── 4. the tools tests (python and bash): a rehearsal always runs them; a launch reuses them (LD_PRIOR_TOOLS) on a byte-identical tools/l1, else runs them ──
SD="$RUN/suites"; mkdir -p "$SD"
ENGINE_SUITES=0; ENGINE_WHY="(off-Bulk guard: the engine suites ran in CI on the merged trees; the tools tests run)"
if [ "$REHEARSE" != 1 ] && [ -n "${LD_PRIOR_TOOLS:-}" ] && reuse_prior_tools; then
  echo "ENGINE-SUITES-REUSED $ENGINE_WHY" > "$SD/TESTS.txt"; echo "TOOLS-TESTS-REUSED $PRIOR_TOOLS_DIR" >> "$SD/TESTS.txt"
else
  run_suites || fail_all "ABORT-TESTS ($SD/TESTS.txt)"
fi
era "LD-ALL tools tests ok"

# ── 5. one stage ──
OB_EXIT_NONPASS=7
OBSTAGE_FAULT=0
OBSTOPPED=()
# Every plan of this guard is the `new` machine (ADR-0086; stage G is its own id, obG): the ledger header the battery writes must say so before anything is scored. A header without it, or none, is ABORT-MACHINE.
machine_ok() { # <ledger> <stage dir> <stage name>
  [ -s "$1" ] || return 0
  grep -aq 'machine=new ' "$1" && return 0
  touch "$2/ABORT-MACHINE"; era "ABORT-MACHINE stage $3: the ledger header of $1 does not say machine=new (the plan id's table entry is not the flipped machine): a harness fault, the stage is not DONE"; return 1
}
stageob() { # dir name (g gz a r p m l e c)
  local name="$1" up bplan dir smk scr bto brc ok=0 w="" s sbrc smrc T1 seats hint
  up="$(echo "$name" | tr a-z A-Z)"
  bplan="$(python3 ./plan_offbulk.py stage-plan "$name")"
  dir="$RUN/$name"; mkdir -p "$dir"
  seats="$(python3 ./plan_offbulk.py stage-seats "$up")"      # a batch's stage G runs BASE and CAND, GZ BASE and MID
  local SENV=(LD_OUTDIR="$dir" LD_HARD="${LD_HARD:-}" LD_REHEARSE="$REHEARSE" LD_WITNESS54=0 LD_WITNESS64=0 LD_SEATS69="$seats" LD_OB=1 LD_OB_REG="$LD_OB_REG" LD_OB_GROUPS="${LD_OB_GROUPS:-}")
  [ "${LD_OB_CONFIRM:-}" != 1 ] || SENV+=(LD_OB_CONFIRM=1 LD_OB_CONFIRM_CELL="${LD_OB_CONFIRM_CELL:-}" LD_OB_CONFIRM_ARMS="${LD_OB_CONFIRM_ARMS:-}")
  [ "${LD_TEST_SEAMS:-}" != 1 ] || SENV+=(LD_BLOCK_ROW_S="${LD_BLOCK_ROW_S:-}" LD_ROW_BYTES="${LD_ROW_BYTES:-}" LD_TEST_SEAMS=1)
  if [ "$bplan" = "obG" ]; then
    w=g2
    local armbin=CAND; [ "$name" != "gz" ] || [ -z "${OBBIN[MID]:-}" ] || armbin=MID      # a batch's stage GZ is B against S-1 (the MID seat); G is B against S
    SENV+=(LD_BIN="${OBBIN[$armbin]}" LD_SHA="${OBSHA[$armbin]}" LD_BIN_BASE="${OBBIN[BASE]}" LD_SHA_BASE="${OBSHA[BASE]}" LD_BASE_SHA="${OBPIN[BASE]:-}" LD_PLAN=obG LD_WITNESS69=g2)      # obG: plan 41d's stage under the flipped default, its own plan id and machine-table entry (the battery runs it as 41d)
    [ "$name" != "g" ] || SENV+=(LD_OB_ARM_ENV="$(python3 -c "import plan_offbulk as po; print(po.g_arm_env(po.reg_from_env()))")")      # a default-off change's token, else batch 2's five switches (the Bulk stage runs S as every other stage does)
    for s in $seats; do SENV+=("LD_BIN_$s=${OBBIN[$s]}" "LD_SHA_$s=${OBSHA[$s]}"); done
    smk=(smokeg g2); scr=(scoreg g2)
  else
    SENV+=(LD_BIN="${OBBIN[CAND]}" LD_SHA="${OBSHA[CAND]}" LD_PLAN="$bplan")
    [ "$up" = "C" ] || [ -z "${OBBIN[BASE]:-}" ] || SENV+=(LD_BIN_BASE="${OBBIN[BASE]}" LD_SHA_BASE="${OBSHA[BASE]}")
    for s in $seats; do SENV+=("LD_BIN_$s=${OBBIN[$s]}" "LD_SHA_$s=${OBSHA[$s]}"); done
    [ -z "$(python3 ./plan_offbulk.py order)" ] || SENV+=(LD_SLOT_ROOT="$SHM/slots-$name")      # `order: randomised <seed>`: the battery installs a fresh copy of each arm's seat binary per group under this root
    smk=(smoke "$bplan"); scr=(score "$bplan")
  fi
  if [ "$REHEARSE" = 1 ]; then
    era "LD-ALL stage $name smoke; $(prec_samples | cut -d" " -f2-) io=$(grep '^full' "$PROCFS"/pressure/io)"
    local smkto=$(( LD_HARD - $(date +%s) )); [ "$smkto" -le 1800 ] || smkto=1800
    if [ "$smkto" -lt 1 ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: no time left before LD_HARD"; return 1; fi
    timeout "$smkto" sudo -n env "${SENV[@]}" LD_TAG=smoke LD_SMOKE=1 bash ./loopdiag_battery.sh
    sbrc=$?
    if [ "$sbrc" = "124" ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: the smoke timed out after ${smkto}s"; return 1; fi
    if [ -n "$w" ]; then python3 ./s69_score.py "${smk[@]}" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1; else python3 ./s_offbulk.py "${smk[@]}" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1; fi
    smrc=$?
    machine_ok "$dir/smoke.log" "$dir" "$name" || return 1
    if [ "$sbrc" != "0" ] || [ "$smrc" != "0" ]; then cat "$dir/smoke-check.txt" 2>/dev/null; touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name (smoke-check.txt)"; return 1; fi
    cat "$dir/smoke-check.txt"; touch "$dir/SMOKE-PASS" "$dir/REHEARSAL-PASS"; era "LD-ALL stage $name SMOKE-PASS (rehearsal: smoke only, no battery)"
    return 2
  fi
  bto=$(( LD_HARD - $(date +%s) ))
  local minst; minst="$(python3 ./plan_offbulk.py min-stage "$up")"
  if [ "$bto" -lt "$minst" ]; then era "ABORT-BUDGET stage $name: ${bto}s left before LD_HARD (need $minst): not started"; touch "$dir/NOT-STARTED"; return 8; fi
  T1=$(date +%s)
  timeout "$bto" sudo -n env "${SENV[@]}" LD_TAG=ld bash ./loopdiag_battery.sh
  brc=$?
  era "LD-ALL stage $name battery rc=$brc wall=$(( $(date +%s) - T1 ))s"
  local fault=0
  machine_ok "$dir/ld.log" "$dir" "$name" || fault=1
  sidecar_write() { printf '%s\n' "$2" >> "$1" || { era "ABORT-SCORE stage $name: cannot write $1: a harness fault"; fault=1; return 1; }; }
  if [ "$brc" = "124" ]; then
    sidecar_write "$dir/truncated-ob.txt" "LD-BATTERY-TRUNCATED at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the battery hit LD_HARD"
  elif [ "$brc" != "0" ]; then
    era "ABORT-BATTERY stage $name: the battery exited $brc (not 0, not the timeout's 124): a harness fault, the stage is not DONE"; fault=1
  fi
  if [ "$brc" = "0" ] && [ -n "$w" ]; then      # plan 41d's replacement rule (a witness-voided slot is re-run once, at most 4)
    python3 ./place38_parse.py replacements41c "$dir/ld.log" > "$dir/repl-slots.txt" 2> "$dir/repl-slots.err"
    local rrc=$?
    if [ "$rrc" = "3" ]; then era "LD-ALL stage $name: TOO-MANY voided slots, no replacement runs; the guard reads NO VERDICT"
    elif [ "$rrc" != "0" ]; then era "ABORT-REPLACE stage $name: replacements41c exited $rrc ($dir/repl-slots.err): a harness fault"; fault=1
    elif [ -s "$dir/repl-slots.txt" ]; then
      bto=$(( LD_HARD - $(date +%s) ))
      if [ "$bto" -ge "$(python3 ./plan_offbulk.py min-repl)" ]; then
        era "LD-ALL stage $name: re-running $(wc -l < "$dir/repl-slots.txt") voided slot(s) once"
        timeout "$bto" sudo -n env "${SENV[@]}" LD_REPL_FILE="$dir/repl-slots.txt" LD_TAG=repl bash ./loopdiag_battery.sh
        rrc=$?
        era "LD-ALL stage $name: replacement run rc=$rrc"
        if [ "$rrc" = "124" ]; then sidecar_write "$dir/truncated-ob.txt" "LD-BATTERY-TRUNCATED (replacement run) at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED"
        elif [ "$rrc" != "0" ]; then era "ABORT-REPLACE stage $name: the replacement battery exited $rrc: a harness fault"; fault=1; fi
      else era "TRUNCATED stage $name: ${bto}s left before LD_HARD for the replacement run: the voided slots stay unreplaced"; touch "$dir/TRUNCATED"; fi
    fi
  fi
  local scrc=0
  if [ -n "$w" ]; then
    LD_BASE_SHA="${OBPIN[BASE]:-}" python3 ./s69_score.py "${scr[@]}" "$dir/ld.log" "$dir/repl.log" > "$dir/score.txt" 2>&1; scrc=$?
    [ "$scrc" != 0 ] || python3 ./s_offbulk.py gjson "$dir/score.txt" "$dir/ld.log" > "$dir/g.json" 2>> "$dir/score.txt" || scrc=1
  else
    python3 ./s_offbulk.py "${scr[@]}" "$dir/ld.log" > "$dir/score.txt" 2>&1; scrc=$?
  fi
  [ "$scrc" = 0 ] || { era "ABORT-SCORE stage $name: the scorer exited $scrc ($dir/score.txt): a harness fault, not a verdict"; fault=1; }
  # the stop record: fs_over > 0 on a gate-on row (any stage; a voided original counts) is a STOP LABEL, not a failure: the stage ran its table and is scored, PASS is withheld (offbulk_guard flag `stops`)
  local stopsl
  if [ -n "$w" ]; then stopsl="$(python3 ./s69_score.py stops g "$dir/ld.log" $([ -e "$dir/repl.log" ] && echo "$dir/repl.log") 2>/dev/null | sed 's/^STOPS69 /STOPS-OB /')"
  else stopsl="$(python3 ./s_offbulk.py stops "$dir/ld.log" $([ -e "$dir/repl.log" ] && echo "$dir/repl.log") 2>/dev/null)"; fi
  case "$stopsl" in
    "STOPS-OB count=0 "*) sidecar_write "$dir/stops-ob.txt" "$stopsl" ;;
    "STOPS-OB count="*) sidecar_write "$dir/stops-ob.txt" "$stopsl"; touch "$dir/STOP"; OBSTOPPED+=("$name"); era "STOP stage $name: $stopsl (a label: the stage ran its full table and is scored; PASS is withheld)" ;;
    *) era "ABORT-SCORE stage $name: the stop reader failed (no STOPS-OB line): a harness fault, not a stop"; fault=1 ;;
  esac
  [ -z "$w" ] || { printf '%s\n' "$stopsl" >> "$dir/score.txt"; python3 ./s_offbulk.py g1r16 "$dir/ld.log" $([ -e "$dir/repl.log" ] && echo "$dir/repl.log") >> "$dir/score.txt" 2>&1 || era "ABORT-SCORE stage $name: the G1 rule-16 reading failed: a harness fault"; }      # a stage G's s69 score carries STOPS69 (and the label in its GATE-69G class); the s_offbulk stage report already prints its own STOPS-OB line
  if [ -n "$w" ]; then
    local nrows; nrows=$(grep -ac '^P38ROW ' "$dir/ld.log")
    [ "$brc" = "0" ] && [ "$fault" = 0 ] && [ "$nrows" = "$G_ROWSOB" ] && ok=1
    [ "$nrows" = "$G_ROWSOB" ] || era "ABORT-ROWS stage $name: $nrows P38ROW lines, the guard's design is $G_ROWSOB"
  else
    [ "$brc" = "0" ] && [ "$fault" = 0 ] && python3 ./plan_offbulk.py check "$bplan" "$dir/ld.log" && ok=1
  fi
  era "LD-ALL stage $name end ok=$ok fault=$fault $(grep -aE '^(GATE-69G|OBREPORT|OBFAMILY|OBC-VERDICT|STOPS-OB)' "$dir/score.txt" | tr '\n' ';' | cut -c1-300)"
  [ "$fault" = 1 ] && return 1
  [ -e "$dir/TRUNCATED" ] && return 7
  [ "$ok" = "1" ] && touch "$dir/DONE" && return 0
  return 1
}

# ── 6. the session ──
if [ "$REHEARSE" = 1 ]; then
  for _st in "${OBSTAGES[@]}"; do
    stageob "$_st"; _rc=$?
    [ "$_rc" = "2" ] && continue
    fail_all "rehearsal: stage $_st smoke did not pass ($_st)"
  done
  {
    echo "AMENDMENT-OB plan $PLAN rehearsal $(date -u +%FT%TZ)"
    for _s in "${OBNEED[@]}"; do echo "BINSHA $_s ${OBSHA[$_s]} commit=${OBPIN[$_s]:-prebuilt}"; done
    echo "TOOLS-MANIFEST $(sha256sum "$SD/TOOLS-MANIFEST.sha256" 2>/dev/null | cut -d' ' -f1)"
  } > "$RUN/AMENDMENT-OB.txt"
  cat "$RUN/AMENDMENT-OB.txt"
  persist; echo "LD-ALL-REHEARSAL-DONE"; exit 0
fi
OBBAD=(); OBCUT=()
for _st in "${OBSTAGES[@]}"; do
  stageob "$_st"; _rc=$?
  case "$_rc" in 0) ;; 7|8) OBCUT+=("$_st(rc=$_rc)") ;; *) OBBAD+=("$_st(rc=$_rc)") ;; esac
done
{
  echo "OFF-BULK GUARD (offbulk-v2, session $PLAN, $(python3 ./plan_offbulk.py order-line)): suites/TESTS.txt, one score.txt per stage"
  for _st in "${OBSTAGES[@]}"; do
    echo "== $_st"; grep -aE '^(OBREPORT|OBVOIDS|OBREAD|OBFAMILY|OBC|OBRJ|GATE-69G|GATE-41d|OBG1-RULE16|STOPS-OB|NO VERDICT|UNSCOREABLE)' "$RUN/$_st/score.txt" 2>/dev/null; ls "$RUN/$_st" 2>/dev/null | grep -a '^FAILED-' | sed 's/^/MARKER /'
  done
  [ "${#OBSTOPPED[@]}" = 0 ] || echo "SESSION-STOPS-OB stages=${OBSTOPPED[*]} (a label: every stage ran its full table; PASS is withheld on them)"
} > "$RUN/score.txt"
# the session's own guard-session.txt, from the stages this session ran (the file of record is re-scored on the host from every pulled run dir); a scorer that dies is ABORT-SCORE, never a verdict
_args=()
for _st in "${OBSTAGES[@]}"; do
  case "$_st" in
    g|gz) [ "$_st" != g ] || { [ -f "$RUN/g/g.json" ] && _args+=(--g "$RUN/g/g.json"); } ;;
    *) if [ -e "$RUN/$_st/repl.log" ]; then _args+=("$(echo "$_st" | tr a-z A-Z)=$RUN/$_st/ld.log,$RUN/$_st/repl.log"); else _args+=("$(echo "$_st" | tr a-z A-Z)=$RUN/$_st/ld.log"); fi ;;
  esac
done
if [ "${#_args[@]}" -gt 0 ] && ! python3 ./offbulk_guard.py score "$LD_OB_REG" "${_args[@]}" --partial --rundir "$RUN" --out "$RUN/guard-session.txt" > "$RUN/guard-session.err" 2>&1; then
  era "ABORT-SCORE plan $PLAN: offbulk_guard.py exited non-zero ($RUN/guard-session.err): a harness fault, not a verdict"; OBBAD+=("guard-session")
fi
era "LD-ALL end plan $PLAN stages=${OBSTAGES[*]} not-ok=${OBBAD[*]:-none} cut-at-LD_HARD=${OBCUT[*]:-none} raptorpath=$(pgrep -xc raptorpath) netns=$(sudo -n ip netns list 2>/dev/null | grep -c '^rp-')"
if [ "${#OBBAD[@]}" = 0 ] && [ "${#OBCUT[@]}" = 0 ]; then touch "$RUN/DONE-ALL"; [ "${#OBSTOPPED[@]}" = 0 ] || touch "$RUN/STOPPED-ALL"; persist; echo "LD-ALL-DONE"; exit 0; fi
if [ "${#OBBAD[@]}" = 0 ]; then era "LD-ALL TRUNCATED: plan $PLAN cut at LD_HARD: ${OBCUT[*]} (verdicts read TRUNCATED; not a pass, not a failure)"; touch "$RUN/TRUNCATED-ALL"; persist; echo "LD-ALL-TRUNCATED"; exit $OB_EXIT_NONPASS; fi
fail_all "plan $PLAN: stages not run to the end: ${OBBAD[*]}${OBCUT[*]:+; cut at LD_HARD: ${OBCUT[*]}}"

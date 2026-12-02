#!/bin/bash
# Plan 69 (the hand-off gate on bbr_rs against main, step 2: docs/derivations/reg-handoff-gate.md section 17; plan69.py, s69_score.py, s69_report.py): the SESSION ENVELOPE of LD_PLAN = 69a | 69b.
# SOURCED by loopdiag_run_all.sh (P69=1) after the locks, the launch precondition, the budget guard, the tools gates and the definitions of run_suites / reuse_prior_tools; it never returns (every path exits).
# Modelled on loopdiag_p67.sh (per-seat variables LD_BIN_<SEAT> / LD_SHA_<SEAT>), without its S2 family, tunnel stage, suite-reuse manifests and tools-diff witness (no seat has its own tools tree: BASE-P differs from main in raptorpath/src only).
#
#   LD_PLAN=69a   LAUNCH: stages G1 (B against G) then G2 (B against Z): plan 41d twice (LD_WITNESS69 = g1 | g2), the BASE seat on the BASE arm and the CAND seat on the CAND arm (G1: bbr_rs + the gate; G2: no arm env).
#                 Seats BASE, CAND: INSTALLED from the rehearsal's saved binaries (LD_BIN_PREBUILT_<SEAT> + LD_BIN_SHA_<SEAT>), nothing is built. No smoke of its own (the rehearsal is the smoke).
#   LD_PLAN=69b   LAUNCH: stages K, A, RT, L, P (reported only). BASE, CAND and BASE-P are installed the same way; BASE and CAND must equal 69a's shas (LD_RUN69A = 69a's run dir; a launch needs it and its two guard
#                 ledgers complete: ABORT-ORDER).
#   LD_REHEARSE=1 (either token) BUILDS BASE, CAND and BASE-P, records the shas ($RUN/BINSHA.txt, AMENDMENT69.txt), saves the binaries ($RUN/bins69), runs the tools tests and the smoke of every stage of both sessions (69a: a B row and a G row on each of c1s, c1d, c2, c8,
#                 then a B row and a Z row on c2; every witness read, the 22 clause fields non-null), no battery.
#   LD_PLAN=69c1 LAUNCH (reg-bbrrs-alone.md, plan 69c): stages G3 (plan 41d, the CAND arm = R4, with the reported Z rows interleaved) then D (the diagnostics cost). LD_PLAN=69c2 LAUNCH: stage C (the 5 GB collapse witness). Seats BASE and CAND only,
#                 INSTALLED by sha (LD_BIN_PREBUILT_<SEAT> + LD_BIN_SHA_<SEAT>), equal to 69a's (LD_RUN69A: ABORT-SEAT on a different sha); the pins LD_PIN_BASE / LD_PIN_CAND are required (LD_BASE_SHA rides to G3).
#                 69c2 runs only after 69c1's ledgers are complete (LD_RUN69C1: ABORT-ORDER). The 69c REHEARSAL (LD_REHEARSE=1 with either token) builds NOTHING new: it installs the same binaries by sha and smokes G3 (with its Z rows), D and C.
# Pins: a BUILT seat needs LD_PIN_<SEAT> (its commit, equal to $ROOT/seats/<tree>/COMMIT, ABORT-SEAT). Abort classes: ABORT-SEAT, ABORT-BUILD, ABORT-TESTS, ABORT-SMOKE, ABORT-BUDGET, ABORT-ORDER, ABORT-SEAM.
# Test seams (LD_HARD_MIN_S, LD_ROW_BYTES, LD_BLOCK_ROW_S and the fast-mode constants of plan69.py / G_ROWS69): loopdiag_run_all.sh aborts ABORT-SEAM before the locks unless LD_TEST_SEAMS=1 (the stub marker).
# Operator steps on the HOST, before the rehearsal (section 17.1, 17.7): the engine freeze check `git diff 3906ac6f main -- raptorpath/` must be empty (else the merge, CI and the arm-off identity are redone); this script cannot check it (no repo on the VM).
# Launches (69a, 69b) also need LD_RUN69R (the rehearsal's run dir): each seat's sha must equal its seat= line in $LD_RUN69R/BINSHA.txt (ABORT-REHEARSAL69), and LD_HARD within the registered offset of now (run_all).
# Truncation rules are plan 67's: a stage with under 1800 s left is not started (ABORT-BUDGET, rc 8), a cut stage is scored at the n it reached and reads no PASS (TRUNCATED, rc 7), a replacement run needs 900 s.

G_ROWS69=96     # stage G1 / G2's registered design (test_stubrun's fast mode shrinks it)
# Section 17.2 (67g's pattern): the REHEARSAL (LD_REHEARSE=1, either token) builds BASE, CAND and BASE-P, records their shas and saves the binaries ($RUN/bins69) and smokes every stage of both sessions; 69a and 69b only INSTALL the saved
# binaries against their pins (LD_BIN_PREBUILT_<SEAT> + LD_BIN_SHA_<SEAT>) and build nothing; the tools tests are reused (LD_PRIOR_TOOLS) when tools/l1 is byte-identical.
P69SESSION="$PLAN"
P69C=0; case "$PLAN" in 69c1|69c2) P69C=1 ;; esac      # plan 69c: the seats are 69a's binaries, installed by sha, in the rehearsal too
if [ "$REHEARSE" = 1 ] && [ "$P69C" = 1 ]; then
  P69STAGES=($(python3 ./plan69.py stages 69c))      # the rehearsal of plan 69c smokes G3, D and C whichever session token it carries
  P69NEED=(BASE CAND)
elif [ "$REHEARSE" = 1 ]; then
  P69STAGES=($(python3 ./plan69.py stages 69a) $(python3 ./plan69.py stages 69b))
  P69NEED=(BASE CAND BASEP)
else
  P69STAGES=($(python3 ./plan69.py stages "$P69SESSION"))
  P69NEED=($(python3 -c "import plan69; print(*plan69.SESSION_SEATS['$P69SESSION'])"))
fi
era "LD-ALL plan $PLAN seats: ${P69NEED[*]} stages: ${P69STAGES[*]}"

# ── 0. session order (section 17.4): 69b runs only after 69a's ledger is complete, whatever its label; its BASE / CAND binaries are 69a's by sha ──
declare -A P69RECSHA
if [ "$PLAN" = "69b" ]; then
  if [ -n "${LD_RUN69A:-}" ]; then
    for _st in g1 g2; do
      grep -aq 'LD-BATTERY-DONE' "$LD_RUN69A/$_st/ld.log" 2>/dev/null || fail_all "ABORT-ORDER plan 69b: 69a's ledger $LD_RUN69A/$_st/ld.log is not complete (no LD-BATTERY-DONE): 69b runs after 69a's ledger is complete; NOTHING WAS RUN"
    done
    for _s in BASE CAND; do
      P69RECSHA[$_s]="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN69A/BINSHA.txt" 2>/dev/null | head -n 1)"
      [ -n "${P69RECSHA[$_s]}" ] || fail_all "ABORT-ORDER plan 69b: no seat=$_s line in $LD_RUN69A/BINSHA.txt; NOTHING WAS RUN"
    done
  elif [ "$REHEARSE" != 1 ]; then
    fail_all "ABORT-ORDER plan 69b needs LD_RUN69A (69a's run dir: its ledgers and BINSHA.txt); NOTHING WAS RUN"
  fi
fi
# plan 69c: the seats are 69a's binaries (reg-bbrrs-alone.md sections 2 and 10): LD_RUN69A names 69a's BINSHA.txt, a different sha is ABORT-SEAT before any row (its ledgers need not be read)
if [ "$P69C" = 1 ]; then
  [ -n "${LD_RUN69A:-}" ] || fail_all "ABORT-SEAT plan $PLAN needs LD_RUN69A (69a's run dir: its BINSHA.txt names the seats' shas); NOTHING WAS RUN"
  for _s in BASE CAND; do
    P69RECSHA[$_s]="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN69A/BINSHA.txt" 2>/dev/null | head -n 1)"
    [ -n "${P69RECSHA[$_s]}" ] || fail_all "ABORT-SEAT plan $PLAN: no seat=$_s line in $LD_RUN69A/BINSHA.txt; NOTHING WAS RUN"
  done
  if [ "$PLAN" = "69c2" ] && [ "$REHEARSE" != 1 ]; then      # section 3: 69c2 runs only after 69c1's ledgers are complete, whatever its label
    [ -n "${LD_RUN69C1:-}" ] || fail_all "ABORT-ORDER plan 69c2 needs LD_RUN69C1 (69c1's run dir: its ledgers); NOTHING WAS RUN"
    for _st in g3 d; do
      grep -aq 'LD-BATTERY-DONE' "$LD_RUN69C1/$_st/ld.log" 2>/dev/null || fail_all "ABORT-ORDER plan 69c2: 69c1's ledger $LD_RUN69C1/$_st/ld.log is not complete (no LD-BATTERY-DONE): 69c2 runs after 69c1's ledgers are complete; NOTHING WAS RUN"
    done
  fi
fi

# The registered commit-pin prefixes (plan69.PIN_PREFIX: BASE 3906ac6f, CAND 0522c480, BASE-P 5bb8c147) are checked wherever a pin is read; the stub marker LD_TEST_SEAMS=1 disables them (logged) unless LD_PIN_PREFIX_CHECK=1 forces them on
P69PREFIX_ON=1
if [ "${LD_TEST_SEAMS:-}" = 1 ] && [ "${LD_PIN_PREFIX_CHECK:-}" != 1 ]; then P69PREFIX_ON=0; era "LD-ALL LD_TEST_SEAMS=1: the registered commit-pin prefix checks are DISABLED (a stub run)"; fi
# ── 0b. a launch installs the REHEARSAL's binaries: its run dir (LD_RUN69R) names each seat's sha ──
declare -A P69REHSHA
if [ "$REHEARSE" != 1 ]; then
  { [ -n "${LD_RUN69R:-}" ] && [ -f "$LD_RUN69R/BINSHA.txt" ] && [ -f "$LD_RUN69R/AMENDMENT69.txt" ]; } || fail_all "ABORT-REHEARSAL69 plan $PLAN needs LD_RUN69R (the rehearsal's run dir: BINSHA.txt and AMENDMENT69.txt); NOTHING WAS RUN"
  # the rehearsal's run dir must be a PASSED rehearsal: no FAILED-ALL, and every stage of both sessions has its REHEARSAL-PASS
  [ ! -e "$LD_RUN69R/FAILED-ALL" ] || fail_all "ABORT-REHEARSAL69 plan $PLAN: $LD_RUN69R has FAILED-ALL (the rehearsal failed); NOTHING WAS RUN"
  for _rs in "${P69STAGES[@]}"; do      # the launched session's own stages (a plan-69 rehearsal covers both 69a and 69b, a plan-69c rehearsal G3, D and C)
    [ -e "$LD_RUN69R/$_rs/REHEARSAL-PASS" ] || fail_all "ABORT-REHEARSAL69 plan $PLAN: $LD_RUN69R/$_rs/REHEARSAL-PASS is missing (the rehearsal did not pass stage $_rs); NOTHING WAS RUN"
  done
  for _s in "${P69NEED[@]}"; do
    # the seat's sha comes from AMENDMENT69.txt's BINSHA line (the rehearsal's own record) and must equal BINSHA.txt's seat= line; its commit= must carry the registered pin prefix
    read -r _k _seat _sha _commit <<< "$(grep -a "^BINSHA $_s " "$LD_RUN69R/AMENDMENT69.txt" | head -n 1)"
    P69REHSHA[$_s]="$_sha"
    [ -n "$_sha" ] || fail_all "ABORT-REHEARSAL69 plan $PLAN: no 'BINSHA $_s' line in $LD_RUN69R/AMENDMENT69.txt; NOTHING WAS RUN"
    _bs="$(sed -n "s/^\([0-9a-f]\{64\}\)  .*  seat=$_s .*/\1/p" "$LD_RUN69R/BINSHA.txt" | head -n 1)"
    [ "$_bs" = "$_sha" ] || fail_all "ABORT-REHEARSAL69 plan $PLAN seat $_s: AMENDMENT69.txt says $_sha but BINSHA.txt says ${_bs:-<none>}; NOTHING WAS RUN"
    if [ "$P69PREFIX_ON" = 1 ]; then
      _pp="$(python3 ./plan69.py pin-prefix "$_s")"
      [ -n "$_pp" ] || fail_all "ABORT-REHEARSAL69 plan $PLAN seat $_s: no registered pin prefix (fail closed); NOTHING WAS RUN"
      case "${_commit#commit=}" in "$_pp"*) ;; *) fail_all "ABORT-REHEARSAL69 plan $PLAN seat $_s: the rehearsal's commit '${_commit#commit=}' does not carry the registered prefix $_pp; NOTHING WAS RUN" ;; esac
    fi
  done
fi

# ── 1. the commit pins and the source trees of the seats that are BUILT (ABORT-SEAT) ──
declare -A P69TREE P69PIN P69PRE
for _s in "${P69NEED[@]}"; do
  P69TREE[$_s]="$(python3 -c "import plan69; print(plan69.SEATS['$_s']['tree'])")"
  _pre="LD_BIN_PREBUILT_$_s"
  if [ -n "${!_pre:-}" ]; then P69PRE[$_s]=1; else P69PRE[$_s]=0; fi
  if [ "$REHEARSE" = 1 ] && [ "$P69C" != 1 ] && [ "${P69PRE[$_s]}" = 1 ]; then
    fail_all "ABORT-SEAT plan $PLAN rehearsal: $_pre is refused (the rehearsal BUILDS every seat from its pinned tree and records the shas; a launch installs them); NOTHING WAS RUN"
  fi
  if { [ "$REHEARSE" != 1 ] || [ "$P69C" = 1 ]; } && [ "${P69PRE[$_s]}" != 1 ]; then
    fail_all "ABORT-BUILD plan $PLAN launches never build (the rehearsal built and saved $_s; a plan-69c rehearsal installs them too): $_pre and LD_BIN_SHA_$_s are required; NOTHING WAS RUN"
  fi
  _penv="$(python3 ./plan69.py pin "$_s")"
  _pv="${!_penv:-}"
  if [ "${P69PRE[$_s]}" != 1 ] || [ "$PLAN" = "69a" ] || [ "$P69C" = 1 ]; then      # a built seat needs its commit pin; 69a's and 69c's BASE pin also rides to the battery (LD_BASE_SHA of plan 41d)
    [ -n "$_pv" ] || fail_all "ABORT-SEAT plan 69 seat $_s: $_penv is unset (the commit pin of a built seat is required, none has a default); NOTHING WAS RUN"
    P69PIN[$_s]="$_pv"
    _pp="$(python3 ./plan69.py pin-prefix "$_s")"
    if [ "$P69PREFIX_ON" = 1 ]; then
      [ -n "$_pp" ] || fail_all "ABORT-SEAT plan 69 seat $_s: no registered pin prefix (fail closed); NOTHING WAS RUN"
      case "$_pv" in "$_pp"*) ;; *) fail_all "ABORT-SEAT plan 69 seat $_s: $_penv=$_pv is not the registered pin $_pp (section 17.1: main pinned to the tree gate-step2 was merged on, not main at launch); NOTHING WAS RUN" ;; esac
    fi
  fi
  if [ "${P69PRE[$_s]}" != 1 ]; then
    _cf="$ROOT/seats/${P69TREE[$_s]}/COMMIT"
    case "$(cat "$_cf" 2>/dev/null)" in "$_pv"*) ;; *) fail_all "ABORT-SEAT plan 69 seat $_s: $_cf is '$(cat "$_cf" 2>/dev/null)', not the pin $_pv ($_penv); NOTHING WAS RUN" ;; esac
  fi
done
era "LD-ALL seat commits: $(for _s in "${P69NEED[@]}"; do echo -n "$_s=${P69PIN[$_s]:-prebuilt} "; done)"

# ── 2. the binaries: built or prebuilt, installed onto the root-owned tmpfs tree, sha-checked against the pins (a rehearsal RECORDS them) ──
sudo -n mkdir -p "$SHM" "$RUN" && sudo -n chmod 1777 "$SHM" "$RUN" || fail_all "ABORT-SHM cannot create the root-owned tmpfs tree"
declare -A P69BIN P69SHA
mkdir -p "$RUN/bins69"
T0=$(date +%s)
: > "$RUN/BINSHA.txt"
for _s in "${P69NEED[@]}"; do
  _tree="${P69TREE[$_s]}"
  _pre="LD_BIN_PREBUILT_$_s"; _pin="LD_BIN_SHA_$_s"
  _out="$SHM/bin-$_s/raptorpath"
  sudo -n mkdir -p "$SHM/bin-$_s" && sudo -n chmod 1777 "$SHM/bin-$_s" || fail_all "ABORT-SHM cannot create $SHM/bin-$_s"
  if [ "${P69PRE[$_s]}" = 1 ]; then
    [ -n "${!_pin:-}" ] || fail_all "ABORT-BUILD plan 69: $_pre needs $_pin (the registered sha); NOTHING WAS RUN"
    [ -f "${!_pre}" ] && [ -x "${!_pre}" ] || fail_all "ABORT-BUILD plan 69: $_pre=${!_pre} is not an executable file; NOTHING WAS RUN"
    _src="${!_pre}"; era "LD-ALL seat $_s: binary prebuilt from $_src (no build)"
  else
    _sdir="$ROOT/seats/$_tree/src/raptorpath"; _tgt="$ROOT/target-$_s"
    [ -d "$_sdir" ] || fail_all "ABORT-BUILD plan 69 seat $_s: no source tree $_sdir"
    [ ! -e "$_sdir/target" ] && [ ! -e "$_tgt" ] || fail_all "ABORT-BUILD plan 69 seat $_s: $_sdir/target or $_tgt is not fresh"
    ( cd "$_sdir" && CARGO_TARGET_DIR="$_tgt" CARGO_BUILD_JOBS=4 "$CARGO" build --release --bin raptorpath ) > "$ROOT/build-$_s.log" 2>&1 || fail_all "ABORT-BUILD plan 69 seat $_s ($ROOT/build-$_s.log)"
    _src="$_tgt/release/raptorpath"
  fi
  sudo -n install -m 0755 -o root -g root "$_src" "$_out" || fail_all "ABORT-BUILD plan 69 seat $_s: copy"
  P69BIN[$_s]="$_out"; P69SHA[$_s]="$(sha256sum "$_out" | cut -d' ' -f1)"
  echo "${P69SHA[$_s]}  $_out  seat=$_s commit=${P69PIN[$_s]:-prebuilt}" >> "$RUN/BINSHA.txt"
  cp "$_src" "$RUN/bins69/$_s-raptorpath" || fail_all "ABORT-BUILD plan 69: cannot keep $_s's binary in $RUN/bins69"
  if [ -n "${!_pin:-}" ]; then
    [ "${P69SHA[$_s]}" = "${!_pin}" ] || fail_all "ABORT-BUILD plan 69 seat $_s: built / installed ${P69SHA[$_s]} != pinned $_pin ${!_pin}"
    era "LD-ALL seat $_s binary ${P69SHA[$_s]} equals its pin"
  elif [ "$REHEARSE" = 1 ] && [ "$P69C" != 1 ]; then
    era "LD-ALL seat $_s binary ${P69SHA[$_s]} RECORDED (no $_pin: the rehearsal records it for the launch)"
  else
    fail_all "ABORT-BUILD plan 69 seat $_s: a launch needs $_pin (the sha the rehearsal recorded); NOTHING WAS RUN"
  fi
  if [ -n "${P69REHSHA[$_s]:-}" ]; then
    [ "${P69SHA[$_s]}" = "${P69REHSHA[$_s]}" ] || fail_all "ABORT-REHEARSAL69 plan $PLAN seat $_s: ${P69SHA[$_s]} is not the rehearsal's binary ${P69REHSHA[$_s]} (BINSHA.txt of $LD_RUN69R)"
    era "LD-ALL seat $_s is the rehearsal's binary (sha equals the seat=$_s line of $LD_RUN69R/BINSHA.txt)"
  fi
  if [ -n "${P69RECSHA[$_s]:-}" ]; then
    if [ "$P69C" = 1 ]; then
      [ "${P69SHA[$_s]}" = "${P69RECSHA[$_s]}" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: ${P69SHA[$_s]} is not 69a's binary ${P69RECSHA[$_s]} (BINSHA.txt of $LD_RUN69A)"
    else
      [ "${P69SHA[$_s]}" = "${P69RECSHA[$_s]}" ] || fail_all "ABORT-ORDER plan 69b seat $_s: ${P69SHA[$_s]} is not 69a's binary ${P69RECSHA[$_s]} (BINSHA.txt of $LD_RUN69A)"
    fi
    era "LD-ALL seat $_s is 69a's binary (sha equals the seat=$_s line of 69a's BINSHA.txt)"
  fi
done
era "LD-ALL seats installed wall=$(( $(date +%s) - T0 ))s"
for _a in "${P69NEED[@]}"; do for _b in "${P69NEED[@]}"; do
  [[ "$_a" < "$_b" ]] && [ "${P69SHA[$_a]}" = "${P69SHA[$_b]}" ] && fail_all "ABORT-BUILD plan 69: seats $_a and $_b are the same binary (${P69SHA[$_a]})"
done; done

# ── 3. the seat identity: the strings each binary must and must not hold (ABORT-SEAT, before any row, a rehearsal included) ──
for _s in "${P69NEED[@]}"; do
  while read -r _kind _str; do
    case "$_kind" in
      need) grep -aqF -- "$_str" "${P69BIN[$_s]}" || fail_all "ABORT-SEAT plan 69 seat $_s: the binary has no '$_str' string: it is not the registered build" ;;
      forbid) ! grep -aqF -- "$_str" "${P69BIN[$_s]}" || fail_all "ABORT-SEAT plan 69 seat $_s: the binary carries '$_str': it is not the registered build" ;;
    esac
  done < <(python3 ./plan69.py strings "$_s")
done
era "LD-ALL seat identity strings hold for ${P69NEED[*]}"

# ── 4. the tools tests (python and bash): a rehearsal always runs them and writes TOOLS-TESTS-OK + TOOLS-MANIFEST.sha256; a launch reuses them (LD_PRIOR_TOOLS) on a byte-identical tools/l1, else runs them. No engine suites here: they ran in CI (17.7 items 1-3) ──
SD="$RUN/suites"; mkdir -p "$SD"
ENGINE_SUITES=0; ENGINE_WHY="(plan 69: the engine suites ran in CI on the merged trees, section 17.7 items 1 to 3; the tools tests run)"
if [ "$REHEARSE" != 1 ] && [ -n "${LD_PRIOR_TOOLS:-}" ] && reuse_prior_tools; then
  echo "ENGINE-SUITES-REUSED $ENGINE_WHY" > "$SD/TESTS.txt"; echo "TOOLS-TESTS-REUSED $PRIOR_TOOLS_DIR" >> "$SD/TESTS.txt"
else
  run_suites || fail_all "ABORT-TESTS ($SD/TESTS.txt)"
fi
era "LD-ALL tools tests ok"

# ── 5. one stage ──
# returns 0 = ran to the end (a STOP is a label in score.txt and a STOP marker, not a failure), 1 = did not complete or a harness fault (ABORT-SCORE), 2 = the rehearsal's smoke passed, 7 = cut at LD_HARD (TRUNCATED), 8 = not started: under 1800 s left (ABORT-BUDGET).
P69_EXIT_NONPASS=7
P69STOPPED=()
stage69() { # name
  local name="$1" bplan dir smk scr chk bto brc ok=0 w="" s sbrc smrc nrows T1 seats
  bplan="$(python3 -c "import plan69; print(plan69.STAGE_PLAN['$name'])")"
  dir="$RUN/$name"
  mkdir -p "$dir"
  seats="$(python3 ./plan69.py stage-seats "$name")"
  local SENV=(LD_OUTDIR="$dir" LD_HARD="${LD_HARD:-}" LD_REHEARSE="$REHEARSE" LD_WITNESS54=0 LD_WITNESS64=0 LD_SEATS69="$seats")
  [ "${LD_TEST_SEAMS:-}" != 1 ] || SENV+=(LD_BLOCK_ROW_S="${LD_BLOCK_ROW_S:-}" LD_ROW_BYTES="${LD_ROW_BYTES:-}")
  case "$name" in
    g1|g2|g3)
      w="$name"
      SENV+=(LD_BIN="${P69BIN[CAND]}" LD_SHA="${P69SHA[CAND]}" LD_BIN_BASE="${P69BIN[BASE]}" LD_SHA_BASE="${P69SHA[BASE]}" LD_BASE_SHA="${P69PIN[BASE]}" LD_PLAN=41d LD_WITNESS69="$w")
      for s in $seats; do SENV+=("LD_BIN_$s=${P69BIN[$s]}" "LD_SHA_$s=${P69SHA[$s]}"); done
      smk=(smokeg "$w"); scr=(scoreg "$w") ;;
    *)
      SENV+=(LD_BIN="${P69BIN[CAND]}" LD_SHA="${P69SHA[CAND]}" LD_PLAN="$bplan")
      for s in $seats; do SENV+=("LD_BIN_$s=${P69BIN[$s]}" "LD_SHA_$s=${P69SHA[$s]}"); done
      smk=(smoke "$bplan"); scr=(score "$bplan") ;;
  esac
  if [ "$REHEARSE" = 1 ]; then
    era "LD-ALL stage $name smoke; $(prec_samples | cut -d" " -f2-) io=$(grep '^full' "$PROCFS"/pressure/io)"
    local smkto=$(( LD_HARD - $(date +%s) )); [ "$smkto" -le 1800 ] || smkto=1800
    if [ "$smkto" -lt 1 ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: no time left before LD_HARD (the smoke runs for min(1800 s, the time left))"; return 1; fi
    timeout "$smkto" sudo -n env "${SENV[@]}" LD_TAG=smoke LD_SMOKE=1 bash ./loopdiag_battery.sh
    sbrc=$?
    if [ "$sbrc" = "124" ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: the smoke timed out after ${smkto}s"; return 1; fi
    python3 ./s69_score.py "${smk[@]}" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1
    smrc=$?
    if [ "$sbrc" != "0" ] || [ "$smrc" != "0" ]; then
      cat "$dir/smoke-check.txt" 2>/dev/null; touch "$dir/ABORT-SMOKE"
      era "ABORT-SMOKE stage $name (smoke-check.txt)"; return 1
    fi
    cat "$dir/smoke-check.txt"; touch "$dir/SMOKE-PASS" "$dir/REHEARSAL-PASS"; era "LD-ALL stage $name SMOKE-PASS (rehearsal: smoke only, no battery)"
    return 2
  fi
  bto=$(( LD_HARD - $(date +%s) ))
  local minst; minst="$(python3 ./plan69.py min-stage "$name")"      # 1800 s; plan 69c: G3 7000, D 2100, C 11200 (reg-bbrrs-alone.md section 7)
  if [ "$bto" -lt "$minst" ]; then era "ABORT-BUDGET stage $name: ${bto}s left before LD_HARD (need $minst): not started"; touch "$dir/NOT-STARTED"; return 8; fi
  T1=$(date +%s)
  timeout "$bto" sudo -n env "${SENV[@]}" LD_TAG=ld bash ./loopdiag_battery.sh
  brc=$?
  era "LD-ALL stage $name battery rc=$brc wall=$(( $(date +%s) - T1 ))s"
  local fault=0
  # the battery's ledger is created under `sudo -n` (root-owned 0644): the envelope's own records go to USER-OWNED sidecars beside it (stops69.txt, truncated69.txt, the TRUNCATED / STOP markers), never into the ledger;
  # a failed write is a HARNESS FAULT (ABORT-SCORE)
  sidecar_write() { # file text: appended (a function argument, not a pipe: the fault flag must survive in this shell)
    printf '%s\n' "$2" >> "$1" || { era "ABORT-SCORE stage $name: cannot write $1: a harness fault"; fault=1; return 1; }
  }
  if [ "$brc" = "124" ]; then
    sidecar_write "$dir/truncated69.txt" "LD-BATTERY-TRUNCATED at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the battery hit LD_HARD (truncated69.txt and the TRUNCATED marker beside the ledger)"
  elif [ "$brc" != "0" ]; then
    era "ABORT-BATTERY stage $name: the battery exited $brc (not 0, not the timeout's 124): a harness fault, the stage is not DONE"; fault=1
  fi
  if [ "$brc" = "0" ] && [ -n "$w" ]; then
    # plan 41d's replacement rule: a slot voided by a witness (not DNF, not crash) is re-run once, at most 4
    python3 ./place38_parse.py replacements41c "$dir/ld.log" > "$dir/repl-slots.txt" 2> "$dir/repl-slots.err"
    local rrc=$?
    if [ "$rrc" = "3" ]; then era "LD-ALL stage $name: TOO-MANY voided slots, no replacement runs; the guard reads NO VERDICT ($(cat "$dir/repl-slots.err"))"
    elif [ "$rrc" != "0" ]; then era "ABORT-REPLACE stage $name: replacements41c exited $rrc ($dir/repl-slots.err): a harness fault, the stage is not DONE"; fault=1
    elif [ -s "$dir/repl-slots.txt" ]; then
      bto=$(( LD_HARD - $(date +%s) ))
      if [ "$bto" -ge 900 ]; then
        era "LD-ALL stage $name: re-running $(wc -l < "$dir/repl-slots.txt") voided slot(s) once: $(tr '\n' ';' < "$dir/repl-slots.txt")"
        timeout "$bto" sudo -n env "${SENV[@]}" LD_REPL_FILE="$dir/repl-slots.txt" LD_TAG=repl bash ./loopdiag_battery.sh
        rrc=$?
        era "LD-ALL stage $name: replacement run rc=$rrc"
        if [ "$rrc" = "124" ]; then sidecar_write "$dir/truncated69.txt" "LD-BATTERY-TRUNCATED (replacement run) at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the replacement run hit LD_HARD"
        elif [ "$rrc" != "0" ]; then era "ABORT-REPLACE stage $name: the replacement battery exited $rrc: a harness fault, the stage is not DONE"; fault=1; fi
      else era "TRUNCATED stage $name: ${bto}s left before LD_HARD for the replacement run (need 900): the voided slots stay unreplaced, the stage reads TRUNCATED"; touch "$dir/TRUNCATED"; fi
    fi
  fi
  if [ "$brc" = "0" ] && [ "$name" = "g3" ] && [ "$fault" = 0 ]; then
    # plan 69c: G3's reported Z rows (P69ROW, plan 69cz, in the same ledger) are re-run once on a witness void, at most 4 slots of their own (not counted in 41d's cap); their own run and ledger file (replz.log)
    python3 ./plan69.py replacements 69cz "$dir/ld.log" > "$dir/repl-slots-z.txt" 2> "$dir/repl-slots-z.err"
    local zrc=$?
    if [ "$zrc" != "0" ]; then era "ABORT-REPLACE stage $name: plan69.py replacements exited $zrc ($dir/repl-slots-z.err): a harness fault, the stage is not DONE"; fault=1
    elif [ -s "$dir/repl-slots-z.txt" ]; then
      bto=$(( LD_HARD - $(date +%s) ))
      if [ "$bto" -ge 900 ]; then
        era "LD-ALL stage $name: re-running $(wc -l < "$dir/repl-slots-z.txt") voided Z slot(s) once: $(tr '\n' ';' < "$dir/repl-slots-z.txt")"
        timeout "$bto" sudo -n env "${SENV[@]}" LD_REPL_FILE="$dir/repl-slots-z.txt" LD_TAG=replz bash ./loopdiag_battery.sh
        zrc=$?
        era "LD-ALL stage $name: Z replacement run rc=$zrc"
        if [ "$zrc" = "124" ]; then sidecar_write "$dir/truncated69.txt" "LD-BATTERY-TRUNCATED (Z replacement run) at LD_HARD $(date +%s)"; touch "$dir/TRUNCATED-Z"; era "TRUNCATED-Z stage $name: the reported Z replacement run hit LD_HARD (G3's scored table is complete; G3 is not TRUNCATED)"
        elif [ "$zrc" != "0" ]; then era "ABORT-REPLACE stage $name: the Z replacement battery exited $zrc: a harness fault, the stage is not DONE"; fault=1; fi
      else era "TRUNCATED stage $name: ${bto}s left before LD_HARD for the Z replacement run (need 900): the voided Z slots stay unreplaced (reported only; G3 is not TRUNCATED)"; touch "$dir/TRUNCATED-Z"; fi
    fi
  fi
  # the stops (section 17.4) are a LABEL, recorded in the user-owned sidecar stops69.txt (count + rows) after the replacement run and BEFORE scoring (the scorer echoes it): the stage is still DONE. A stop reader that dies is ABORT-SCORE only, never a stop
  local stopsl=""
  case "$name" in
    g3) stopsl="$(python3 ./s69_score.py stops g3 "$dir/ld.log" "$dir/repl.log" "$dir/replz.log" 2>/dev/null)" ;;      # P38 slots and the Z rows; a witness failed again after the replacement is a STOP (section 10)
    d|c) stopsl="$(python3 ./s69_score.py stops c "$dir/ld.log" 2>/dev/null)" ;;
    *) if [ -n "$w" ]; then stopsl="$(python3 ./s69_score.py stops g "$dir/ld.log" "$dir/repl.log" 2>/dev/null)"; else stopsl="$(python3 ./s69_score.py stops p "$dir/ld.log" 2>/dev/null)"; fi ;;
  esac
  case "$stopsl" in
    "STOPS69 count=0 "*) sidecar_write "$dir/stops69.txt" "$stopsl" ;;
    "STOPS69 count="*) sidecar_write "$dir/stops69.txt" "$stopsl"; touch "$dir/STOP"; P69STOPPED+=("$name"); era "STOP stage $name: $stopsl (a label: the stage ran its full table and is scored; PASS is withheld)" ;;
    *) era "ABORT-SCORE stage $name: the stop reader failed (no STOPS69 line): a harness fault, not a stop"; fault=1 ;;
  esac
  local scrc=0
  if [ "$name" = "g3" ]; then LD_BASE_SHA="${P69PIN[BASE]:-}" python3 ./s69_score.py "${scr[@]}" "$dir/ld.log" "$dir/repl.log" "$dir/replz.log" > "$dir/score.txt" 2>&1; scrc=$?
  elif [ -n "$w" ]; then LD_BASE_SHA="${P69PIN[BASE]:-}" python3 ./s69_score.py "${scr[@]}" "$dir/ld.log" "$dir/repl.log" > "$dir/score.txt" 2>&1; scrc=$?
  else python3 ./s69_score.py "${scr[@]}" "$dir/ld.log" > "$dir/score.txt" 2>&1; scrc=$?; fi
  # a scorer that dies (a traceback, an import error) is a HARNESS FAULT, never a verdict or a stop
  [ "$scrc" = 0 ] || { era "ABORT-SCORE stage $name: s69_score.py exited $scrc ($dir/score.txt): a harness fault, not a verdict"; fault=1; }
  if [ -n "$w" ]; then
    nrows=$(grep -ac '^P38ROW ' "$dir/ld.log")
    [ "$brc" = "0" ] && [ "$fault" = 0 ] && [ "$nrows" = "$G_ROWS69" ] && ok=1
    [ "$nrows" = "$G_ROWS69" ] || era "ABORT-ROWS stage $name: $nrows P38ROW lines, the guard's design is $G_ROWS69"
    if [ "$name" = "g3" ] && ! python3 ./plan69.py check 69cz "$dir/ld.log" > "$dir/z-check.txt" 2>&1; then ok=0; era "ABORT-ROWS stage $name: the Z rows are not the registered 24 slots ($(cat "$dir/z-check.txt"))"; fi
  else
    [ "$brc" = "0" ] && [ "$fault" = 0 ] && python3 ./plan69.py check "$bplan" "$dir/ld.log" && ok=1
  fi
  era "LD-ALL stage $name end ok=$ok fault=$fault $(grep -aE '^(GATE-69G|REPORT69|STOPS69 |WITNESS69C |TRIGGER69D |LADDER69C )' "$dir/score.txt" | tr '\n' ';' | cut -c1-300)"
  [ -z "$w" ] || era "LD-ALL stage $name resolution NOT computed on the VM; on the host: python3 tools/l1/place38_parse.py resolution41d <pulled run dir>/$name/ld.log"
  [ "$fault" = 1 ] && return 1      # a harness fault (ABORT-SCORE, ABORT-BATTERY, ABORT-REPLACE) takes precedence over a TRUNCATED return
  [ -e "$dir/TRUNCATED" ] && return 7
  [ "$ok" = "1" ] && touch "$dir/DONE" && return 0
  return 1
}

# ── 6. the session ──
if [ "$REHEARSE" = 1 ]; then
  for _st in "${P69STAGES[@]}"; do
    stage69 "$_st"; _rc=$?
    [ "$_rc" = "2" ] && continue
    fail_all "rehearsal: stage $_st smoke did not pass ($_st)"
  done
  {
    echo "AMENDMENT69 plan $PLAN rehearsal $(date -u +%FT%TZ)"
    for _s in "${P69NEED[@]}"; do echo "BINSHA $_s ${P69SHA[$_s]} commit=${P69PIN[$_s]:-prebuilt}"; done
    echo "TOOLS-MANIFEST $(sha256sum "$SD/TOOLS-MANIFEST.sha256" 2>/dev/null | cut -d' ' -f1)"
  } > "$RUN/AMENDMENT69.txt"
  cat "$RUN/AMENDMENT69.txt"
  persist; echo "LD-ALL-REHEARSAL-DONE"; exit 0
fi
P69BAD=(); P69CUT=()
for _st in "${P69STAGES[@]}"; do
  stage69 "$_st"; _rc=$?
  case "$_rc" in 0) ;; 7|8) P69CUT+=("$_st(rc=$_rc)") ;; *) P69BAD+=("$_st(rc=$_rc)") ;; esac
done
{
  echo "HAND-OFF GATE STEP 2 (status 69, plan $PLAN): suites/TESTS.txt, one score.txt per stage"
  for _st in "${P69STAGES[@]}"; do
    echo "== $_st"; grep -aE '^(VERDICT|GATE-69G|GATE-41d|REPORT69|STOP69|STOPS69|NO VERDICT|UNSCOREABLE|WITNESS69C |TRIGGER69D |LADDER69C |FAMILY69|P_REST69)' "$RUN/$_st/score.txt" 2>/dev/null; ls "$RUN/$_st" 2>/dev/null | grep -a '^FAILED-' | sed 's/^/MARKER /'
  done
  [ "${#P69STOPPED[@]}" = 0 ] || echo "SESSION-STOPS69 stages=${P69STOPPED[*]} (a label: every stage ran its full table; PASS is withheld on them)"
} > "$RUN/score.txt"
[ "${#P69STOPPED[@]}" = 0 ] || { touch "$RUN/STOPPED-ALL"; era "LD-ALL-STOPS plan $PLAN stages=${P69STOPPED[*]}: stop labels in score.txt (the session still completed)"; }
era "LD-ALL end plan $PLAN stages=${P69STAGES[*]} not-ok=${P69BAD[*]:-none} cut-at-LD_HARD=${P69CUT[*]:-none} raptorpath=$(pgrep -xc raptorpath) netns=$(sudo -n ip netns list 2>/dev/null | grep -c '^rp-')"
if [ "${#P69BAD[@]}" = 0 ] && [ "${#P69CUT[@]}" = 0 ]; then touch "$RUN/DONE-ALL"; persist; echo "LD-ALL-DONE"; exit 0; fi
if [ "${#P69BAD[@]}" = 0 ]; then era "LD-ALL TRUNCATED: plan $PLAN cut at LD_HARD: ${P69CUT[*]} (verdicts read TRUNCATED; not a pass, not a failure)"; touch "$RUN/TRUNCATED-ALL"; persist; echo "LD-ALL-TRUNCATED"; exit $P69_EXIT_NONPASS; fi
fail_all "plan $PLAN: stages not run to the end: ${P69BAD[*]}${P69CUT[*]:+; cut at LD_HARD: ${P69CUT[*]}}"

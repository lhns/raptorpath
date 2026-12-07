#!/usr/bin/env python3
"""scrub_env.txt (default-off arms and test knobs no row may inherit): the file's grammar, the entries named so far, and that the battery reads it and puts it before the arm env. The stub runs
(offbulk-1/scrub-default-off and its mutant) execute it."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ((" -- " + str(detail)[:400]) if not ok else ""))
    if not ok:
        fails += 1


lines = [x.strip() for x in open(os.path.join(HERE, "scrub_env.txt"), encoding="utf-8").read().splitlines() if x.strip() and not x.startswith("#")]
names = {x.split()[1] for x in lines if x.startswith("name ")}
prefixes = {x.split()[1] for x in lines if x.startswith("prefix ")}
check("every line is `name <VAR>` or `prefix <PREFIX>` over RWM_ variables", all(re.fullmatch(r"(name|prefix) RWM_[A-Z0-9_]+", x) for x in lines), lines)
check("RWM_HOFF_TIMER_WANTED (gate-cpu F1; a later F2 arm under the same prefix is covered) , RWM_TEST_DGRAM_SNDBUF and RWM_TEST_LDROP_REV1 are listed", {"RWM_HOFF_TIMER_WANTED", "RWM_TEST_DGRAM_SNDBUF", "RWM_TEST_LDROP_REV1"} <= names and {"RWM_HOFF_TIMER_", "RWM_TEST_DGRAM_", "RWM_TEST_LDROP_"} <= prefixes)
check("the shared-code arms (RWM_LOSS_SENT_TRUTH, RWM_ACK_MERGE, RWM_RELEASE_1TO1, RWM_CHARGE_RECOVERY) are listed and every RWM_TEST_ knob is covered by one prefix", {"RWM_LOSS_SENT_TRUTH", "RWM_ACK_MERGE", "RWM_RELEASE_1TO1", "RWM_CHARGE_RECOVERY"} <= names and "RWM_TEST_" in prefixes)
bt = open(os.path.join(HERE, "loopdiag_battery.sh"), encoding="utf-8", newline="").read()
check("RWM_RATE_TSEND (default-on T-send's kill switch, batch 2's B0 arm env) is listed, so no launch shell reaches a B row; the rejoin plan's own scrub of it stays", "RWM_RATE_TSEND" in names and "-u RWM_BLACKOUT -u RWM_RATE_TSEND)" in bt)
check("the battery reads scrub_env.txt, aborts if it is missing, and passes the list before the arm env on every row", "scrub_env.txt" in bt and "ABORT-SCRUB" in bt and '"${SCRUB_DEFAULT_OFF[@]}" "${diag_scrub[@]}" "${SCRUB_EXTRA[@]}" "${MACHINE_ENV[@]}" "${arm_env[@]}"' in bt)      # test_plan69c pins `"${diag_scrub[@]}" "${SCRUB_EXTRA[@]}" "${MACHINE_ENV[@]}" "${arm_env[@]}"` contiguous (the machine pins, ADR-0086, sit after the scrub and before the arm env), so the list goes before diag_scrub
check("the battery's per-row scrub unsets RWM_QUIC_CC and RWM_HOFF_GATE (before the machine pins), so a `new` plan's unpinned row runs the shipped default whatever the launch shell holds (the stub run scrub-default-off injects both)",
      "-u RWM_QUIC_CC" in bt and "-u RWM_HOFF_GATE" in bt and bt.index("-u RWM_HOFF_GATE") < bt.index('"${MACHINE_ENV[@]}" "${arm_env[@]}"'))
print("FAILED %d" % fails if fails else "ALL OK")
sys.exit(1 if fails else 0)

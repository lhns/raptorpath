#!/usr/bin/env python3
"""Runs tools/soak/test_score.py (the soak scorer and fault schedule, incl. the legs, hint witness and content row)
under the l1 runner, which is what CI runs. Exit code = that script's number of failures."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)  # python -I does not put the script dir on the path
import hermetic  # noqa: E402,F401  (Amendment 1: no launch env leaks into a test)

sys.exit(subprocess.run([sys.executable, "-I", os.path.join(HERE, "..", "soak", "test_score.py")]).returncode)

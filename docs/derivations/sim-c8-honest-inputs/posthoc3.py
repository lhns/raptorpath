"""POST HOC, not a result (sim-c8-honest-inputs.md §6): score3.py with the cell-void rule of §5.3 step 3 lifted.
A cell keeps its rows that pass the static-store witness even when more than one row fails. Same arguments as `score3.py score`."""
import os
import sys
import types

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
src = open(os.path.join(here, "score3.py"), encoding="utf-8").read()
assert src.count("if len(bad) > 1:") == 1
mod = types.ModuleType("score3")
mod.__file__ = os.path.join(here, "score3.py")
sys.modules["score3"] = mod
exec(compile(src.replace("if len(bad) > 1:", "if False:  # POST HOC: cell void lifted"), "score3_posthoc", "exec"), mod.__dict__)
print("== POST HOC: cell-void rule lifted (rows failing the static-store witness are still dropped)")
mod.score(sys.argv[1:])

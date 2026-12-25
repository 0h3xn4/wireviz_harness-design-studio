import sys, time
from pathlib import Path
sys.path.insert(0, "tools"); sys.path.insert(0, "tests")
import runner_speed, make_large_harness as g
from hds.adapter import load_harness
from hds.drc import run_drc
s0 = runner_speed.measure()
g.write(Path("/tmp/large.yml"), meta=True)
t = time.perf_counter(); v = load_harness(Path("/tmp/large.yml")); parse = time.perf_counter() - t
t = time.perf_counter(); run_drc(v); rules = time.perf_counter() - t
s1 = runner_speed.measure()
print(f"PROBE speed0={s0:.3f} speed1={s1:.3f} parse={parse:.2f} rules={rules:.2f} ratio={parse/min(s0,s1):.1f} cpu={runner_speed.cpu()}")

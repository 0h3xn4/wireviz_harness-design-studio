import sys, time
from pathlib import Path
sys.path.insert(0, "tools"); sys.path.insert(0, "tests")
import runner_speed as r, make_large_harness as g
from hds.adapter import load_harness
from hds.drc import run_drc
def best(f, n=5):
    ts = []
    for _ in range(n):
        t = time.perf_counter(); f(); ts.append(time.perf_counter() - t)
    return min(ts)
lines = [f"W{i}:{i % 10} X{i % 200}:{i % 37} -> X{i % 199}:{i % 41}" for i in range(r.ROWS // 4)]
text = "\n".join(lines)
s0 = r.measure(); sc0 = best(lambda: r.scan(text))
g.write(Path("/tmp/large.yml"), meta=True)
t = time.perf_counter(); v = load_harness(Path("/tmp/large.yml")); parse = time.perf_counter() - t
t = time.perf_counter(); run_drc(v); rules = time.perf_counter() - t
s1 = r.measure(); sc1 = best(lambda: r.scan(text))
s = min(s0, s1); sc = min(sc0, sc1)
print(f"PROBE speed={s:.3f} scan={sc:.3f} rest={s-sc:.3f} parse={parse:.2f} rules={rules:.2f} p/s={parse/s:.1f} p/rest={parse/(s-sc):.1f} cpu={r.cpu()}")

import sys, time
from pathlib import Path
import graphviz.backend.execute as e
orig = e.run_check
def timed(cmd, **kw):
    t = time.perf_counter()
    try:
        return orig(cmd, **kw)
    finally:
        print(f"dot {cmd[1:4]} {time.perf_counter()-t:.1f} s", file=sys.stderr)
e.run_check = timed
from hds.export import render_files
t=time.perf_counter()
render_files(Path(sys.argv[1]), Path(sys.argv[2]), ["png", "svg"])
print(f"render_files {time.perf_counter()-t:.1f} s", file=sys.stderr)

# Temporary probe for R14 (removed before merge): which part of the offline audit is slow under
# Git Bash on Windows?
import contextlib
import io
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import offline_audit as oa  # noqa: E402


def timed(name, fn):
    def wrap(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            label = name
            if name == "run_step":
                label += " " + a[0].name
            print(f"  {label}: {time.perf_counter() - t:.1f} s", file=sys.stderr, flush=True)
    return wrap


for name in ("run_step", "scan_canaries", "scan_registry", "static_scan", "_git_repository"):
    setattr(oa, name, timed(name, getattr(oa, name)))
orig_run = oa._run


def run(cmd, work, env, timeout, keep):
    t = time.perf_counter()
    res = orig_run(cmd, work, env, timeout, keep)
    if time.perf_counter() - t > 20:
        print("    slow step output:", res[1][-1500:], file=sys.stderr)
    return res


oa._run = run
print("variant:", sys.argv[1:], "HOME", os.environ.get("HOME"), "MSYSTEM", os.environ.get("MSYSTEM"), file=sys.stderr)
buf = io.StringIO()
t = time.perf_counter()
with contextlib.redirect_stdout(buf):
    code = oa.main(["--json", "--gui-seconds", "2"])
print(f"  total {time.perf_counter() - t:.1f} s, exit {code}", file=sys.stderr)
import json  # noqa: E402

rep = json.loads(buf.getvalue())
print("  roots:", [(r["label"], r["path"]) for r in rep["canaries"]["roots"]], "files read", rep["canaries"]["files_read"], "keys", rep["canaries"]["registry_keys_read"], file=sys.stderr)

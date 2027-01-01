# Verify 6.45 THROWAWAY probe (never merged)
"""Verify 6.45 (audit only): time command-line steps of the INSTALLED (frozen) 6.43.1 and 6.45.0,
interleaved (ABBA per repetition), each run on a fresh copy of the project.

Usage: python bench_cli.py OUT.json REPS [step-filter ...]
Numbers are from a shared 4-CPU container (other auditors run at the same time).
"""

from __future__ import annotations

import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BIN = {"6.43.1": os.environ["BIN643"], "6.45.0": os.environ["BIN645"]}
ROOT = Path(os.environ["PROJ"])
TMP = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "bcli"
STEPS_ALL = [
    # (id, project, args)
    ("drc_project_s030", "s030", ["drc", "--project", "."]),
    ("drc_project_m150", "m150", ["drc", "--project", "."]),
    ("drc_project_w2000", "w2000", ["drc", "--project", "."]),
    ("drc_project_l400", "l400", ["drc", "--project", "."]),
    ("to_fill_in_m150", "m150", ["drc", "--project", ".", "--to-fill-in"]),
    ("to_fill_in_l400", "l400", ["drc", "--project", ".", "--to-fill-in"]),
    ("drc_H014", "w2000", ["drc", "H014.yml"]),
    ("export_H014", "w2000", ["export", "H014.yml", "--force"]),
    ("export_project_ex", "ex", ["export", "--project", ".", "--all", "--force"]),
    ("export_project_s030", "s030", ["export", "--project", ".", "--all", "--force"]),
    ("blocks_export_d400", "d400", ["blocks", "export", ".", "-o", "probe-out"]),
    ("blocks_export_l400r", "l400r", ["blocks", "export", ".", "-o", "probe-out"]),
]
STEPS = [s for s in STEPS_ALL if s[0] in (
    "drc_project_m150", "drc_project_l400", "drc_H014", "export_H014", "export_project_s030")]

out = Path(sys.argv[1])
reps = int(sys.argv[2])
filt = sys.argv[3:]
res: dict = json.loads(out.read_text()) if out.exists() else {}


def run(ver: str, proj: str, args: list[str]) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="bcli-", dir=str(TMP)))
    shutil.copytree(ROOT / proj, tmp / proj)
    env = dict(os.environ, SOURCE_DATE_EPOCH="1767225600")
    t0 = time.perf_counter()
    p = subprocess.run([BIN[ver], *args], cwd=tmp / proj, env=env, capture_output=True,
                       timeout=1800)
    s = time.perf_counter() - t0
    shutil.rmtree(tmp, ignore_errors=True)
    return {"s": round(s, 3), "exit": p.returncode, "tail": p.stdout.decode()[-200:]
            + p.stderr.decode()[-200:]}


TMP.mkdir(parents=True, exist_ok=True)
for sid, proj, args in STEPS:
    if filt and not any(f in sid for f in filt):
        continue
    rows = res.setdefault(sid, {"6.43.1": [], "6.45.0": [], "exit": {}})
    for i in range(reps):
        order = ["6.43.1", "6.45.0"] if i % 2 == 0 else ["6.45.0", "6.43.1"]
        for ver in order:
            r = run(ver, proj, args)
            rows[ver].append(r["s"])
            rows["exit"][ver] = r["exit"]
            if r["exit"] not in (0, 1):
                rows.setdefault("err", {})[ver] = r["tail"]
            print(sid, ver, r["s"], r["exit"], flush=True)
        out.write_text(json.dumps(res, indent=1))
    for ver in ("6.43.1", "6.45.0"):
        v = rows[ver]
        rows[ver + "_median"] = round(statistics.median(v), 2)
        rows[ver + "_range"] = [min(v), max(v)]
    print(sid, "medians", rows["6.43.1_median"], "->", rows["6.45.0_median"], flush=True)
    out.write_text(json.dumps(res, indent=1))

# Verify 6.45 THROWAWAY probe (never merged)
"""Verify 6.45 (audit only): run guitime.py for 6.43.1 and 6.45.0 interleaved, fresh copies."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
PLAN = [("s030", "goto_early,goto,check,save", 3), ("m150", "goto_early,goto,check,save", 3),
        ("l400", "goto_early,goto,check,save", 3)]
PY = {"6.43.1": os.environ["PY643"], "6.45.0": os.environ["PY645"]}
out = Path(os.environ["OUT"]) / "gui-times.json"
TMP = Path(os.environ["RUNNER_TEMP"])
res = json.loads(out.read_text()) if out.exists() else {}
only = sys.argv[1:]
for proj, steps, reps in PLAN:
    key = f"{proj}:{steps}"
    if only and proj not in only: continue
    for i in range(reps):
        for ver in (["6.43.1", "6.45.0"] if i % 2 == 0 else ["6.45.0", "6.43.1"]):
            work = TMP / "run" / proj
            shutil.rmtree(work, ignore_errors=True); work.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(str(Path(os.environ["PROJ"]) / proj), work)
            j = TMP / f"g-{proj}-{ver}-{i}.json"
            t0 = time.time()
            p = subprocess.run([PY[ver], str(Path(__file__).with_name("guitime.py")), str(work), str(j), steps],
                               capture_output=True, text=True, timeout=3600,
                               env=dict(os.environ))
            try:
                d = json.loads(j.read_text())
            except Exception as e:
                d = {"error": repr(e), "tail": p.stdout[-500:] + p.stderr[-1500:]}
            res.setdefault(key, {}).setdefault(ver, []).append(d)
            out.write_text(json.dumps(res, indent=1))
            print(key, ver, i, round(time.time() - t0), "s", flush=True)

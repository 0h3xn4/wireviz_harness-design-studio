# Temporary probe for R14 (removed before merge): why is the canary scan slow under Git Bash?
import collections
import os
import sys
import time

roots = {k: os.environ.get(k) for k in ("APPDATA", "LOCALAPPDATA", "TEMP")}
print("env:", roots, "USERPROFILE", os.environ.get("USERPROFILE"), flush=True)
for label, top in roots.items():
    if not top or not os.path.isdir(top):
        continue
    t = time.perf_counter()
    top = os.path.realpath(top)
    dirs_n = files_n = 0
    per_top = collections.Counter()
    deepest = ""
    junctions = []
    realpath_s = 0.0
    for folder, dirs, files in os.walk(top):
        dirs_n += 1
        files_n += len(files)
        rel = os.path.relpath(folder, top)
        per_top[rel.split(os.sep)[0]] += 1 + len(files)
        if len(folder) > len(deepest):
            deepest = folder
        for d in dirs:
            p = os.path.join(folder, d)
            t2 = time.perf_counter()
            os.path.normcase(os.path.realpath(p))
            realpath_s += time.perf_counter() - t2
            try:
                if os.path.isjunction(p) or os.path.islink(p):
                    junctions.append(p)
            except OSError:
                pass
        if time.perf_counter() - t > 100:
            print("  (stopped after 100 s)")
            break
    print(f"{label}: {time.perf_counter() - t:.1f} s, {dirs_n} folders, {files_n} files, realpath {realpath_s:.1f} s", flush=True)
    print("  biggest:", per_top.most_common(6))
    print("  deepest:", deepest[:400], len(deepest))
    print("  links/junctions walked into:", len(junctions), junctions[:8])

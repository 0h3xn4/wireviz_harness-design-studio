"""Throwaway (R241, thread "Measure HDS 6.41.1 speed on Windows", 2026-12-28): the drawing of the
System tab of a big project, without the window, in this thread only (so a profile shows only it).

Usage: python radraw.py PROJECT_FOLDER OUT.json [moves]

Times `hds.block_outputs.picture.drawing` as the canvas worker calls it (`DrawingRequest.draw`:
the diagram with the link status of the harnesses): the first drawing, the same diagram again,
then `moves` moves of one block (30, 20 canvas units each, as a drop), each timed; then one more
move under cProfile, split by module (router, lanes, labels, placement, jumps, picture, other),
and the top functions by own time. Same files, same Python for every version (run from a venv
of that version).
"""

from __future__ import annotations

import cProfile
import json
import pstats
import sys
import time
from pathlib import Path

import hds
from hds.block_outputs.picture import drawing
from hds.block_verify import link_status, verify
from hds.blocks.files import load_blocks
from hds.connection_list import readable_views

folder = Path(sys.argv[1])
out = Path(sys.argv[2])
moves = int(sys.argv[3]) if len(sys.argv) > 3 else 3
OUT: dict = {"hds": hds.__version__, "python": sys.version.split()[0], "project": folder.name}

t = time.perf_counter()
diagram = load_blocks(folder / "system.blocks.yaml")
views, unread = readable_views(folder)
status = link_status(verify(diagram, views))
OUT["prepare_s"] = round(time.perf_counter() - t, 3)
OUT["lines"] = str(diagram.lines)
OUT["blocks"] = len(diagram.blocks)
OUT["links"] = len(diagram.interfaces)
OUT["unread"] = len(unread)


def timed(d) -> tuple[float, int]:
    t0 = time.perf_counter()
    dr = drawing(d, status)
    return round(time.perf_counter() - t0, 3), len(dr.shapes)


OUT["first_s"], OUT["shapes"] = timed(diagram)
OUT["same_again_s"], _ = timed(diagram)
names = [b.name for b in diagram.blocks]
moved = diagram
OUT["moves_s"] = []
for k in range(moves):
    name = names[(len(names) // 2 + 7 * k) % len(names)]
    moved = moved.move([name], 30.0, 20.0)
    s, _ = timed(moved)
    OUT["moves_s"].append(s)
    print("move", k, name, s, flush=True)

GROUPS = ("router", "routes", "lanes", "labels", "placement", "jumps", "picture", "base")


def group(path: str) -> str:
    p = path.replace("\\", "/")
    if "/block_outputs/" in p:
        stem = p.rsplit("/", 1)[-1].removesuffix(".py")
        return stem if stem in GROUPS else "block_outputs-other"
    if "/hds/" in p:
        return "hds-other"
    return "python-builtin"


name = names[len(names) // 3]
moved = moved.move([name], -30.0, 20.0)
prof = cProfile.Profile()
prof.enable()
t0 = time.perf_counter()
drawing(moved, status)
OUT["profiled_move_s"] = round(time.perf_counter() - t0, 3)
prof.disable()
st = pstats.Stats(prof)
own: dict[str, float] = {}
top: list[tuple[float, str]] = []
cum: list[tuple[float, str]] = []
total = 0.0
for key, (_cc, nc, tt, ct, _callers) in st.stats.items():  # type: ignore[attr-defined]
    g = group(key[0])
    own[g] = own.get(g, 0.0) + tt
    total += tt
    label = f"{key[0].replace(chr(92), '/').rsplit('/', 1)[-1]}:{key[1]} {key[2]} x{nc}"
    top.append((tt, label))
    if "/hds/" in key[0].replace("\\", "/"):
        cum.append((ct, label))
top.sort(reverse=True)
cum.sort(reverse=True)
OUT["profile_total_s"] = round(total, 3)
OUT["profile_share"] = {k: round(v / total, 3) for k, v in sorted(own.items(), key=lambda x: -x[1])}
OUT["profile_own_top"] = [f"{t:.3f}s {n}" for t, n in top[:20]]
OUT["profile_cum_top"] = [f"{t:.3f}s {n}" for t, n in cum[:20]]
out.write_text(json.dumps(OUT, indent=1))
print(json.dumps({k: v for k, v in OUT.items() if not k.startswith("profile_")}))
print(json.dumps(OUT["profile_share"]))

"""THROWAWAY (R248 trial): drawing times after a move on a Windows runner, today vs steady.

python wintime.py BLOCKS_FILE BLOCK,BLOCK,...
For each router: the drawing of the file (fills the memos, as the Workbench has it), then for
each block the drawing of the file with that block moved by (30, 20) (`picture.drawing`, the
whole drawing: lines, labels, jumps), and the lines alone of the moved file again.
"""

import json
import sys
import time
from pathlib import Path

import hds.block_outputs.picture as P
import hds.block_outputs.router as R
import hds.block_outputs.steady as S
from hds.blocks.files import load_blocks

path, blocks = Path(sys.argv[1]), sys.argv[2].split(",")
d0 = load_blocks(path)
out = {"file": path.name, "links": len(d0.interfaces)}
for router in ("steady", "today"):
    P._lines = S._steady_lines if router == "steady" else R._lines
    S._MEMO.clear()
    t = time.perf_counter()
    P.drawing(d0, None)
    rows = {"file_drawing_s": round(time.perf_counter() - t, 2), "moves": []}
    for name in blocks:
        d1 = d0.move([name], 30.0, 20.0)
        t = time.perf_counter()
        P.drawing(d1, None)
        whole = time.perf_counter() - t
        t = time.perf_counter()
        P._lines(d1, P.layout(d1))
        lines = time.perf_counter() - t
        rows["moves"].append({"block": name, "drawing_s": round(whole, 2), "lines_again_s": round(lines, 2)})
        P.drawing(d0, None)
    out[router] = rows
print("@@@RESULT " + json.dumps(out))

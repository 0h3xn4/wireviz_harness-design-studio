"""Throwaway: write the probe projects (EXAMPLE data) into OUT/<name>/.

Usage: python make_projects.py REPO OUT [names...]
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

repo, out = Path(sys.argv[1]), Path(sys.argv[2])
want = set(sys.argv[3:])
spec = importlib.util.spec_from_file_location("gen", repo / "tests" / "project_generator.py")
gen = importlib.util.module_from_spec(spec)
assert spec.loader
sys.modules["gen"] = gen
spec.loader.exec_module(gen)


def plans(folder: Path) -> None:
    from hds.adapter import load_harness
    from hds.ods import write_plan

    for yml in sorted(folder.glob("*.yml")):
        write_plan(load_harness(yml, config_dir=folder / "config"), yml.with_suffix(".ods"))


SIZES = {
    # name: (blocks, subsystems, harnesses, pairs, open, min_wires, max_wires, with plans)
    "s030": (20, 3, 30, 2, 3, 20, 200, True),
    "m150": (80, 8, 150, 10, 10, 20, 200, True),
    "l400": (200, 16, 400, 20, 20, 20, 200, False),
    "d400": (400, 20, 60, 2, 600, 20, 60, False),  # one big diagram: 400 blocks, ~660 links
    "w2000": (12, 2, 14, 1, 2, 800, 2000, False),  # few, very big harnesses
}

for name, (b, s, h, p, o, lo, hi, with_plans) in SIZES.items():
    if want and name not in want:
        continue
    folder = out / name
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    gen.MIN_WIRES, gen.MAX_WIRES = lo, hi
    gen.write(folder, gen.Size(blocks=b, subsystems=s, harnesses=h, pairs=p, open=o))
    if with_plans:
        plans(folder)
    print(name, len(list(folder.glob("*.yml"))), "harnesses", flush=True)

for base in ("l400", "m150"):
    rname = base + "r"
    if rname not in want:
        continue
    import re

    src = out / base
    if not src.exists():
        raise SystemExit(rname + " needs " + base + " in the same call")
    dst = out / rname
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    bf = dst / "system.blocks.yaml"
    text = bf.read_text(encoding="utf-8")
    assert not re.search(r"^lines:", text, re.M)
    text = re.sub(r"^blocks:", "lines: right-angle\nblocks:", text, count=1, flags=re.M)
    assert "lines: right-angle" in text
    bf.write_text(text, encoding="utf-8")
    print(rname, "written", flush=True)

if False:  # R229: the 400-link project with right-angle lines (the router)
    import re

    src = out / "l400"
    if not src.exists():
        raise SystemExit("l400r needs l400 in the same call")
    dst = out / "l400r"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    bf = dst / "system.blocks.yaml"
    text = bf.read_text(encoding="utf-8")
    assert not re.search(r"^lines:", text, re.M)
    text = re.sub(r"^blocks:", "lines: right-angle\nblocks:", text, count=1, flags=re.M)
    assert "lines: right-angle" in text
    bf.write_text(text, encoding="utf-8")
    print("l400r written", flush=True)

if not want or "ex" in want:
    ex = out / "ex"
    if ex.exists():
        shutil.rmtree(ex)
    shutil.copytree(repo / "src" / "hds" / "examples" / "flatsat", ex)
    print("ex copied")

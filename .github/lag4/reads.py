"""Throwaway (R241, thread "Measure HDS 6.41.1 speed on Windows", 2026-12-28): what opening a
harness in the Workbench reads, for a file as the project generator writes it (compact
connection sets) and for the same harness in the normal form that the Workbench saves.

Usage: python reads.py PROJECT_FOLDER OUT.json [NAME.yml]

Makes a copy of the folder with NAME (default: the biggest .yml) written once by `HarnessDoc.save`
(the normal form), then opens NAME in a new Workbench window from each folder, three times each,
and counts and times each call of `wireviz.wireviz.parse` and of the YAML readers of hds
(`hds.meta.loading.load_yaml`, `safe_load`, `yaml.load`, `yaml.safe_load`, `yaml.compose`), with
the thread that made the call. The open is timed as the event plus the queue until it is empty,
then the loop runs until no drawing follows (as lag.py).
"""

from __future__ import annotations

import json
import os
import shutil
import statistics
import sys
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import yaml  # noqa: E402
from wireviz import wireviz as wv  # noqa: E402

import hds  # noqa: E402
from hds.meta import loading  # noqa: E402

src = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
name = sys.argv[3] if len(sys.argv) > 3 else max(src.glob("*.yml"), key=lambda p: p.stat().st_size).name
OUT: dict = {"hds": hds.__version__, "python": sys.version.split()[0], "file": name}

calls: list[tuple[str, str, float, str]] = []


def hint(a) -> str:
    """Which file a call reads: the length of a text, the name of a path, the size of a dict."""
    if not a:
        return "?"
    x = a[0]
    if isinstance(x, str) and "\n" in x:
        return f"text{len(x)}"
    if isinstance(x, (str, Path)):
        return Path(x).name
    if isinstance(x, dict):
        return f"dict{len(x.get('connectors') or {})}c{len(x.get('connections') or [])}s"
    return type(x).__name__


def counted(label: str, fn):
    def wrap(*a, **k):
        t = time.perf_counter()
        try:
            return fn(*a, **k)
        finally:
            calls.append((label, threading.current_thread().name, time.perf_counter() - t, hint(a)))

    return wrap


wv.parse = counted("wireviz.parse", wv.parse)
for attr in ("load_yaml", "safe_load", "_fast_load"):
    if hasattr(loading, attr):
        setattr(loading, attr, counted(f"loading.{attr}", getattr(loading, attr)))
yaml.load = counted("yaml.load", yaml.load)
yaml.safe_load = counted("yaml.safe_load", yaml.safe_load)
yaml.compose = counted("yaml.compose", yaml.compose)
# modules that imported a reader by name before the patch
for mod in list(sys.modules.values()):
    if getattr(mod, "__name__", "").startswith("hds.") and mod is not loading:
        for attr in ("load_yaml", "safe_load"):
            if getattr(mod, attr, None) is not None and getattr(mod, attr).__module__ == "hds.meta.loading":
                setattr(mod, attr, getattr(loading, attr))

from PySide6.QtWidgets import QApplication  # noqa: E402,F401

from hds.gui import app as gapp  # noqa: E402
from hds.gui import window_base  # noqa: E402
from hds.yaml_writer import HarnessDoc  # noqa: E402

window_base.LOCK_FILES = False
normal = src.parent / (src.name + "-normal")
if normal.exists():
    shutil.rmtree(normal)
shutil.copytree(src, normal)
t = time.perf_counter()
doc = HarnessDoc.load(normal / name)
doc.save(normal / name)
OUT["normal_form_written_s"] = round(time.perf_counter() - t, 3)
OUT["kb_generator"] = round((src / name).stat().st_size / 1024, 1)
OUT["kb_normal"] = round((normal / name).stat().st_size / 1024, 1)
calls.clear()

qapp = gapp.application()


def follows(win) -> bool:
    ed = getattr(win.system, "editor", None)
    f = getattr(getattr(ed, "canvas", None), "drawing_follows", None)
    return bool(f and f())


def one(folder: Path) -> dict:
    win = gapp.create_window()
    win.resize(1600, 1000)
    win.show()
    qapp.processEvents()
    calls.clear()
    t0 = time.perf_counter()
    win.open_file(folder / name)
    qapp.processEvents()
    qapp.processEvents()
    t_open = time.perf_counter() - t0
    end = time.perf_counter() + 60
    while time.perf_counter() < end and follows(win):
        qapp.processEvents()
        time.sleep(0.002)
    settle = time.perf_counter() + 1.0
    while time.perf_counter() < settle:
        qapp.processEvents()
        time.sleep(0.002)
    by: dict[str, dict] = {}
    big = {f"text{len(t)}" for t in TEXTS} | BIG_DICTS
    for label, thread, s, h in calls:
        mine = "target" if (h in big or h == name) else "other"
        key = f"{label} [{'main' if thread == 'MainThread' else 'worker'}] {mine}"
        e = by.setdefault(key, {"n": 0, "s": 0.0})
        e["n"] += 1
        e["s"] = round(e["s"] + s, 4)
    win.store.undo_stack.setClean()
    win.close()
    win.deleteLater()
    qapp.processEvents()
    return {"open_s": round(t_open, 3), "calls": by}


TEXTS: list[str] = []
BIG_DICTS: set[str] = set()
for label, folder in (("generator", src), ("normal", normal)):
    TEXTS[:] = [(folder / name).read_text(encoding="utf-8")]
    raw = yaml.load(TEXTS[0], Loader=yaml.CSafeLoader)  # noqa: S506
    BIG_DICTS.clear()
    BIG_DICTS.add(hint([raw]))
    runs = [one(folder) for _ in range(3)]
    OUT[label] = {"open_s": [r["open_s"] for r in runs],
                  "open_median_s": statistics.median(r["open_s"] for r in runs),
                  "calls_last": runs[-1]["calls"], "calls_first": runs[0]["calls"]}
    print(label, json.dumps(OUT[label])[:900], flush=True)
out.write_text(json.dumps(OUT, indent=1))

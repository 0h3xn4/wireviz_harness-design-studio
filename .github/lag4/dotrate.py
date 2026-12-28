"""Throwaway (R241, thread "Measure HDS 6.41.1 speed on Windows", 2026-12-28): how often a Graphviz
`dot` hangs at its exit after writing its whole drawing on a Windows runner, and how often the
early end of 6.41.1 (DOTSTOP-01, `hds.dot_limit`) saves the drawing.

Usage: python dotrate.py OUT.json CALLS THREADS

Runs CALLS drawings of a small harness-like graph through the `graphviz` package as WireViz does
(`render`, -Tsvg -O, so `hds.dot_limit` watches the output file), from THREADS threads at once
(the CI test jobs run 4 pytest workers), with the time limit of HDS installed. Counts the calls
that ended normally, the early ends (`before_early_end`), the stops (`before_stop`), and the
duration of every call.
"""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

import graphviz

import hds
from hds import dot_limit

out = Path(sys.argv[1])
calls = int(sys.argv[2])
threads = int(sys.argv[3])
dot_limit.install()
lock = threading.Lock()
early: list[float] = []
stops: list[float] = []
durations: list[float] = []
errors: list[str] = []
t_start = time.perf_counter()


def on_early(proc, seconds, kwargs) -> None:  # noqa: ANN001
    with lock:
        early.append(round(time.perf_counter() - t_start, 2))


def on_stop(proc, seconds, kwargs) -> None:  # noqa: ANN001
    with lock:
        stops.append(round(time.perf_counter() - t_start, 2))


dot_limit.before_early_end = on_early
dot_limit.before_stop = on_stop


def graph(k: int) -> graphviz.Graph:
    g = graphviz.Graph(f"g{k}", engine="dot")
    g.attr(rankdir="LR", fontname="arial")
    for n in range(6):
        g.node(f"X{n}", f"X{n}|{{1|2|3|4}}|PN-{k}-{n}", shape="record", fontname="arial")
    for n in range(5):
        for p in range(3):
            g.edge(f"X{n}", f"X{n + 1}", color="#ff0000:#000000:#ff0000", label=f"W{p}")
    return g


def work(index: int, folder: Path) -> None:
    for k in range(index, calls, threads):
        t = time.perf_counter()
        try:
            graph(k).render(filename=f"d{k}.gv", directory=folder, format="svg", cleanup=True)
        except Exception as exc:  # noqa: BLE001 (a probe: count and go on)
            with lock:
                errors.append(f"{type(exc).__name__}: {exc}"[:200])
        with lock:
            durations.append(time.perf_counter() - t)


with tempfile.TemporaryDirectory() as tmp:
    pool = [threading.Thread(target=work, args=(i, Path(tmp))) for i in range(threads)]
    for th in pool:
        th.start()
    for th in pool:
        th.join()
total = time.perf_counter() - t_start
OUT = {"hds": hds.__version__, "python": sys.version.split()[0], "calls": calls,
       "threads": threads, "wall_s": round(total, 1), "early_ends": len(early),
       "early_at_s": early, "stops": len(stops), "stops_at_s": stops, "errors": errors[:10],
       "n_errors": len(errors), "median_ms": round(statistics.median(durations) * 1000, 1),
       "p99_ms": round(sorted(durations)[int(0.99 * (len(durations) - 1))] * 1000, 1),
       "max_s": round(max(durations), 2), "over_1s": sum(1 for d in durations if d > 1.0)}
out.write_text(json.dumps(OUT, indent=1))
print(json.dumps(OUT))

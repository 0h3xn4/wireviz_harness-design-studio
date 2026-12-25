# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""How fast is this machine? A fixed piece of work of the standard library alone, timed, for the
timed tests of `tests/test_performance.py` (R-PERF-12).

The GitHub runners of one image are not one machine: the CI job `performance` saw at least five
speeds, with the parse of 20,000 wires from 5.0 s to 10.4 s, and on the slowest of them every step
of HDS took about 1.65 times its time on the usual runner (PRs 793, 794, 2026-12-25), so steps
near their limit failed although nothing had changed. This work does what the timed steps of HDS
spend their time on (reading a text one character at a time through method calls, as the
pure-Python YAML parser does, Python function calls, small objects and dicts, strings, sorting, a
regular expression, and the garbage collector over many small objects), but not one line of `hds` or
`wireviz`, so a slower HDS does not make it slower: its time says how fast the runner is, not how
fast HDS is.

`python tests/runner_speed.py` prints the time and the CPU."""

from __future__ import annotations

import gc
import platform
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

# The size of the work: about 0.36 s on the usual runner of the CI job `performance`.
ROWS = 40_000
WORD = re.compile(r"([A-Z]+)(\d+)")


@dataclass
class _End:
    connector: str
    pin: str


@dataclass
class _Wire:
    cable: str
    index: int
    a: _End
    b: _End
    colour: str


class _Reader:
    """Reads a text one character at a time, through method calls, as a pure-Python parser of
    YAML does (most of the time of a parse of a harness)."""

    def __init__(self, text: str) -> None:
        self.text = text + "\0"
        self.pointer = 0
        self.line = 0

    def peek(self, index: int = 0) -> str:
        return self.text[self.pointer + index]

    def forward(self, length: int = 1) -> None:
        for _ in range(length):
            if self.text[self.pointer] == "\n":
                self.line += 1
            self.pointer += 1


def scan(text: str) -> list[tuple[str, str]]:
    """The tokens of `text`: words, numbers and single other characters; spaces are skipped."""
    reader = _Reader(text)
    tokens: list[tuple[str, str]] = []
    while (ch := reader.peek()) != "\0":
        if ch in " \n":
            reader.forward()
        elif ch.isalpha() or ch.isdigit():
            length = 0
            while reader.peek(length).isalnum():
                length += 1
            start = reader.pointer
            reader.forward(length)
            word = reader.text[start : reader.pointer]
            tokens.append(("number" if word.isdigit() else "word", word))
        else:
            tokens.append(("mark", ch))
            reader.forward()
    return tokens


def work(rows: int = ROWS) -> int:
    """The fixed work; returns a check sum so that nothing of it can be left out."""
    colours = ("BK", "RD", "BU", "GN", "YE", "WH", "VT", "GY")
    wires: list[_Wire] = []
    for n in range(rows):
        wires.append(
            _Wire(
                f"W{n // 10 + 1}",
                n % 10 + 1,
                _End(f"X{n % 200 + 1}", str(n % 37 + 1)),
                _End(f"X{(n * 7) % 200 + 1}", str((n * 3) % 41 + 1)),
                colours[n % len(colours)],
            )
        )
    lines = [
        f"{w.cable}:{w.index} {w.a.connector}:{w.a.pin} -> {w.b.connector}:{w.b.pin}" for w in wires
    ]
    pins: dict[str, set[str]] = {}
    for w in wires:
        for end in (w.a, w.b):
            pins.setdefault(end.connector, set()).add(end.pin)
    rows_out = []
    for line in lines:
        head, _, tail = line.partition(" ")
        match = WORD.match(head)
        rows_out.append(
            {"cable": head, "ends": tail.split(" -> "), "n": int(match.group(2)) if match else 0}
        )
    rows_out.sort(key=lambda r: (r["n"], r["cable"]))
    per_colour: dict[str, int] = {}
    for w in wires:
        per_colour[w.colour] = per_colour.get(w.colour, 0) + len(w.cable)
    tokens = scan("\n".join(lines))
    return (
        len(rows_out) + sum(len(p) for p in pins.values()) + sum(per_colour.values()) + len(tokens)
    )


def measure(runs: int = 5) -> float:
    """The fastest of `runs` times of `work`, in seconds, with the garbage collector on as in the
    steps of HDS. The fastest counts: a time can only be made longer by another process."""
    work(ROWS // 10)  # warm up
    times = []
    for _ in range(runs):
        gc.collect()
        start = time.perf_counter()
        work()
        times.append(time.perf_counter() - start)
    return min(times)


def cpu() -> str:
    """The model name of the CPU, where the system tells it (Linux), else the platform."""
    info = Path("/proc/cpuinfo")
    if info.is_file():
        for line in info.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("model name"):
                return line.partition(":")[2].strip()
    return platform.processor() or platform.machine()


if __name__ == "__main__":
    print(f"runner speed: {measure():.3f} s  cpu: {cpu()}  python: {sys.version.split()[0]}")

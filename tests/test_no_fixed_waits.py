# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""R9: the tests wait for an event, not for a fixed time.

A busy CI runner starts a worker thread or a timer later than a quiet one, so a test that sleeps,
calls `qtbot.wait(ms)` or spins the event loop a fixed number of times and then expects the result
is flaky. The 6.13.0 release stopped on such a test (#514). A test waits with `qtbot.waitUntil`,
`qtbot.waitSignal` or for the end of the thread pool instead."""

from __future__ import annotations

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent

# (file, function) -> why a sleep there is no wait for an event
ALLOWED: dict[tuple[str, str], str] = {
    ("tests/gui/test_preview_wireviz.py", "__call__"): (
        "the stand-in for wireviz.parse is slow on purpose, in the worker thread"
    ),
}


def _name(node: ast.AST) -> str:
    """`time.sleep` for `time.sleep(...)`, `qtbot.wait` for `qtbot.wait(...)`."""
    if isinstance(node, ast.Attribute):
        return f"{_name(node.value)}.{node.attr}"
    if isinstance(node, ast.Name):
        return node.id
    return "?"


def _calls(nodes: list[ast.stmt]) -> list[str]:
    return [
        _name(n.func).rsplit(".", 1)[-1]
        for stmt in nodes
        for n in ast.walk(stmt)
        if isinstance(n, ast.Call)
    ]


def fixed_waits(source: str, rel: str) -> list[str]:
    """Each fixed wait of the test file `rel` with the text `source`, as `file:line: what`."""
    tree = ast.parse(source)
    found: list[str] = []

    def visit(node: ast.AST, function: str) -> None:
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, ast.FunctionDef) else function
            if isinstance(child, ast.Call):
                name = _name(child.func)
                last = name.rsplit(".", 1)[-1]
                wait = last in ("sleep", "qWait") or name.endswith("qtbot.wait")
                if wait and (rel, function) not in ALLOWED:
                    found.append(f"{rel}:{child.lineno}: {name}()")
            if isinstance(child, ast.For) and isinstance(child.iter, ast.Call):
                # `for _ in range(50): processEvents(); if done: break`: a count, not an event
                spins = _name(child.iter.func) == "range" and "processEvents" in _calls(child.body)
                breaks = any(isinstance(n, ast.Break) for s in child.body for n in ast.walk(s))
                if spins and breaks:
                    found.append(f"{rel}:{child.lineno}: a loop of processEvents with a break")
            visit(child, inner)

    visit(tree, "")
    return found


def test_no_test_waits_for_a_fixed_time() -> None:
    found = [
        f
        for path in sorted(TESTS.rglob("*.py"))
        for f in fixed_waits(path.read_text(encoding="utf-8"), path.relative_to(ROOT).as_posix())
    ]
    assert found == [], "wait with qtbot.waitUntil or qtbot.waitSignal instead:\n" + "\n".join(
        found
    )


def test_the_check_finds_each_kind_of_fixed_wait() -> None:
    sample = (
        "import time\n"
        "def test_a(qtbot):\n"
        "    time.sleep(0.1)\n"
        "    qtbot.wait(100)\n"
        "    for _ in range(50):\n"
        "        QApplication.processEvents()\n"
        "        if done():\n"
        "            break\n"
        "    for width in range(900, 500, -20):\n"  # a sweep, no wait: allowed
        "        QApplication.processEvents()\n"
        "    qtbot.waitUntil(done)\n"
    )
    assert fixed_waits(sample, "tests/sample.py") == [
        "tests/sample.py:3: time.sleep()",
        "tests/sample.py:4: qtbot.wait()",
        "tests/sample.py:5: a loop of processEvents with a break",
    ]
    # the slow stand-in of the Preview tests sleeps in its worker thread on purpose
    stand_in = "class Spy:\n    def __call__(self):\n        time.sleep(0.3)\n"
    assert fixed_waits(stand_in, "tests/gui/test_preview_wireviz.py") == []

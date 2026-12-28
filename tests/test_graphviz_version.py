# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Graphviz version of the provenance (`hds.provenance.graphviz_version`, HF10-02): a `dot`
that does not answer gives no version within a few seconds, never a wait of the drawing limit,
and once the Workbench reads it in the background, the GUI thread does not wait for it at all."""

from __future__ import annotations

import shutil
import threading
import time
from collections.abc import Iterator
from typing import Any

import pytest

from hds import dot_limit
from hds import provenance as prov

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def fresh(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """No version known yet, and the GUI thread waits (as on the command line)."""
    monkeypatch.setattr(prov, "_versions", {})
    monkeypatch.setattr(prov, "_gui_thread_waits", True)
    monkeypatch.setattr(prov, "_reading", False)
    yield


def _hung(release: threading.Event, calls: list[float]) -> Any:
    """A `run_limited` whose `dot` does not answer: it waits until `release`, or its limit."""

    def run(cmd: list[str], seconds: float) -> Any:
        calls.append(seconds)
        release.wait(seconds)
        raise dot_limit.DotStopped(seconds)

    return run


@needs_dot
def test_a_dot_that_answers_gives_its_version(fresh: None) -> None:
    import graphviz

    assert prov.graphviz_version() == ".".join(str(n) for n in graphviz.version())


def test_a_dot_that_does_not_answer_gives_none_within_the_short_limit(
    fresh: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[float] = []
    monkeypatch.setattr(prov, "VERSION_LIMIT_S", 0.3)
    monkeypatch.setattr(prov.dot_limit, "run_limited", _hung(threading.Event(), calls))
    start = time.monotonic()
    assert prov.graphviz_version() is None
    assert time.monotonic() - start < 2.0
    assert calls == [0.3]  # one try with the short limit, not the 30 s of a drawing
    assert prov.graphviz_version() is None and len(calls) == 2  # not kept: asked again


def test_the_gui_thread_does_not_wait_once_read_in_the_background(
    fresh: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    release, calls = threading.Event(), []  # type: ignore[var-annotated]
    monkeypatch.setattr(prov.dot_limit, "run_limited", _hung(release, calls))
    try:
        prov.read_graphviz_version_later()
        start = time.monotonic()
        for _ in range(5):  # each window that checks the outputs
            assert prov.graphviz_version() is None
        assert time.monotonic() - start < 0.5
        assert len(calls) == 1  # one `dot -V` at a time, no second read while one runs
    finally:
        release.set()


def test_an_export_waits_for_the_version_and_keeps_it(
    fresh: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    class Done:
        returncode = 0
        stdout = b""
        stderr = b"dot - graphviz version 9.0.0 (20230911.1827)\n"

    def run(cmd: list[str], seconds: float) -> Any:
        calls.append(cmd)
        return Done()

    monkeypatch.setattr(prov.dot_limit, "run_limited", run)
    monkeypatch.setattr(prov, "_gui_thread_waits", False)
    assert prov.environment()["graphviz_version"] == "9.0.0"  # wait=True on the GUI thread too
    assert prov.graphviz_version() == "9.0.0" and len(calls) == 1
    assert calls[0][1:] == ["-V"]


def test_troubleshooting_names_the_dot_of_the_program() -> None:
    """HF10-08: the packages draw with their own `dot`; the check names it, not `dot -V`."""
    from pathlib import Path

    docs = Path(__file__).resolve().parents[1] / "docs"
    guide = (docs / "GETTING_STARTED.md").read_text(encoding="utf-8")
    cli = (docs / "CLI.md").read_text(encoding="utf-8")
    trouble = guide[guide.index("### Graphviz dot did not finish") :]
    trouble = trouble[: trouble.index("\n### ")]
    assert "`/opt/harness-design-studio/graphviz/bin/dot -V` (`.deb`)" in trouble
    assert "`graphviz\\bin\\dot.exe -V` in the program folder" in trouble
    assert "Check in a terminal that `dot -V` prints" not in trouble
    assert "/opt/harness-design-studio/graphviz/bin/dot -V" in cli

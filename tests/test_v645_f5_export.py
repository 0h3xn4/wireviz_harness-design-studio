# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Fix batch F5 of the 6.45.0 check (export robustness):

- V645-S-04: `X.yml` and `X.tmp.yml` in one folder. WireViz draws `X` through the temporary
  `X.tmp.svg`, the name of the drawing of `X.tmp`: a serial export lost `X.tmp.svg`, a parallel
  one failed both.
- V645-S-05: two exports of one folder at the same time (a folder lock now refuses the second),
  and a provenance file written after a step failed, so that the status called the harness
  current while its drawing was missing (no provenance now; the status names outputs that the
  provenance file does not list).
- V645-S-06: Ctrl+C on `export --project` ended in a traceback and dropped lines; a stop now
  lets the harnesses that run finish, starts no other and says how many were not exported.

All values are EXAMPLE data, not a real design."""

from __future__ import annotations

import contextvars
import dataclasses
import json
import shutil
import signal
import sys
import threading
from pathlib import Path
from typing import Any

import pytest
from test_release_check import CLOSED

import hds.export as export_mod
import hds.project_export as project_export
from hds.adapter import HarnessError, load_harness
from hds.cli import main
from hds.export import LOCK_FILE, ExportBusy, export_harness, export_lock, output_names
from hds.project_export import (
    CURRENT,
    MISSING,
    NOT_EXPORTED,
    STALE,
    ItemDone,
    export_items,
    list_project,
    wireviz_clashes,
)
from hds.project_status import EXPORT_SUFFIXES, checked_outputs, output_state
from hds.provenance import SUFFIX, provenance_path, read_provenance, view_inputs

needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")


@pytest.fixture
def pair(tmp_path: Path) -> Path:
    """A folder with `X.yml` and `X.tmp.yml` (V645-S-04)."""
    root = tmp_path / "pair"
    root.mkdir()
    for name in ("X", "X.tmp"):
        (root / f"{name}.yml").write_text(CLOSED, encoding="utf-8")
    return root


def _drawing_ok(root: Path, stem: str) -> None:
    svg = root / f"{stem}.svg"
    assert svg.is_file(), f"{svg.name} is missing"
    assert "<svg" in svg.read_text(encoding="utf-8")
    view = load_harness(root / f"{stem}.yml")
    assert output_state(view, root).state == CURRENT


# ---- V645-S-04 ----------------------------------------------------------------------------------
def test_the_names_that_clash_are_found(pair: Path) -> None:
    (pair / "Y.yml").write_text(CLOSED, encoding="utf-8")
    listing = list_project(pair)
    files = [i.file for i in listing.items]
    assert files == ["X.tmp.yml", "X.yml", "Y.yml"]
    clashes = wireviz_clashes(listing.items)
    # X (second in the list) waits for X.tmp, the first; Y clashes with nothing
    assert clashes == {1: [0]}


def test_a_clash_needs_the_same_output_folder(pair: Path, tmp_path: Path) -> None:
    listing = list_project(pair)
    moved = [listing.items[0], dataclasses.replace(listing.items[1], out_dir=tmp_path / "o")]
    assert wireviz_clashes(moved) == {}


@needs_dot
def test_one_export_keeps_the_drawing_of_the_tmp_harness(pair: Path) -> None:
    first = export_harness(pair / "X.tmp.yml", pair)
    assert first.ok, first.failed
    kept = (pair / "X.tmp.svg").read_bytes()
    second = export_harness(pair / "X.yml", pair)
    assert second.ok, second.failed
    assert (pair / "X.tmp.svg").read_bytes() == kept  # was the temporary drawing of X
    _drawing_ok(pair, "X.tmp")
    _drawing_ok(pair, "X")
    assert not list(pair.glob("*.keep")) and not list(pair.glob(".*.keep"))


@needs_dot
@pytest.mark.parametrize("threads", [1, 3])
def test_the_project_export_writes_both(pair: Path, threads: int) -> None:
    listing = list_project(pair)
    done = [one.done for one in export_items(listing.items, threads=threads)]
    assert [d.failed for d in done] == [False, False], [d.line(pair) for d in done]
    _drawing_ok(pair, "X.tmp")
    _drawing_ok(pair, "X")


def test_a_clashing_harness_starts_after_the_one_before(pair: Path) -> None:
    """X waits until X.tmp ended, also with three threads."""
    listing = list_project(pair)
    order: list[str] = []
    release = threading.Event()

    def fake(item: Any, **_options: Any) -> ItemDone:
        if item.file == "X.tmp.yml":
            release.wait(10)  # X would start now if it did not wait
        order.append(item.file)
        return ItemDone(item, skipped=True)

    def started(k: int, item: Any) -> None:
        if item.file == "X.tmp.yml":
            threading.Timer(0.2, release.set).start()

    done = list(export_items(listing.items, threads=3, export=fake, started=started))
    assert [d.done.item.file for d in done] == ["X.tmp.yml", "X.yml"]
    assert order == ["X.tmp.yml", "X.yml"]


# ---- V645-S-05: provenance only for a whole export ----------------------------------------------
def test_no_provenance_after_a_step_failed(pair: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(*_args: Any, **_kwargs: Any) -> list[Path]:
        raise HarnessError("WireViz cannot render Y.yml: test")

    yml = pair / "X.yml"
    monkeypatch.setattr(export_mod, "render_files", broken)
    result = export_harness(yml, pair)
    assert result.failed and not result.ok
    assert not provenance_path(pair, "X").is_file()
    assert result.provenance is None
    assert any("no provenance file" in w for w in result.warnings)
    view = load_harness(yml)
    assert output_state(view, pair).state == NOT_EXPORTED


@needs_dot
def test_the_status_names_outputs_that_the_provenance_does_not_list(pair: Path) -> None:
    """A folder that 6.45 vouched for after its drawing failed: the provenance file lists no
    drawing, and the drawing is missing."""
    yml = pair / "X.yml"
    assert export_harness(yml, pair).ok
    prov = provenance_path(pair, "X")
    doc = json.loads(prov.read_text(encoding="utf-8"))
    doc["outputs"] = [o for o in doc["outputs"] if o["file"] != "X.svg"]
    prov.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    view = load_harness(yml)
    # the drawing is there but not vouched for: from an earlier export
    check = checked_outputs(prov, view_inputs(view))
    assert check.old == ["X.svg"] and not check.ok
    assert output_state(view, pair).state == STALE
    (pair / "X.svg").unlink()
    check = checked_outputs(prov, view_inputs(view))
    assert check.missing == ["X.svg"] and not check.ok
    state = output_state(view, pair)
    assert state.state == MISSING and "missing: X.svg" in state.notes
    assert main(["export", str(yml), "--check"]) == 1


def test_the_export_suffixes_are_those_of_the_export() -> None:
    names = output_names("S")
    assert [f"S{s}" for s in EXPORT_SUFFIXES] == [n for n in names if not n.endswith(SUFFIX)]


# ---- V645-S-05: one export into a folder at a time ----------------------------------------------
def _hold(folder: Path, taken: threading.Event, release: threading.Event) -> threading.Thread:
    """Hold the export lock of `folder` in another thread (a context of its own), as another
    program would."""

    def run() -> None:
        with export_lock(folder):
            taken.set()
            release.wait(30)

    thread = threading.Thread(target=lambda: contextvars.Context().run(run))
    thread.start()
    assert taken.wait(10)
    return thread


def test_a_second_export_into_the_folder_is_refused(
    pair: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    taken, release = threading.Event(), threading.Event()
    thread = _hold(pair, taken, release)
    try:
        assert (pair / LOCK_FILE).is_file()
        with pytest.raises(ExportBusy) as exc:
            export_harness(pair / "X.yml", pair)
        assert "Another export" in str(exc.value) and str(pair) in str(exc.value)
        assert not provenance_path(pair, "X").is_file()  # nothing written
        capsys.readouterr()
        code = main(["export", "--project", str(pair)])
        err = capsys.readouterr().err
        assert code == 1
        assert "Another export" in err and "Traceback" not in err
        assert not list(pair.glob("*.svg"))
    finally:
        release.set()
        thread.join(10)
    assert not (pair / LOCK_FILE).exists()  # no file is left in the folder


def test_the_lock_is_one_per_run(pair: Path) -> None:
    """The threads of one project export share the lock of the run; a new run in the same
    program is refused while it holds it."""
    with export_lock(pair):
        with export_lock(pair):  # the same run: no second lock
            pass
        assert (pair / LOCK_FILE).is_file()
        other = contextvars.Context()
        with pytest.raises(ExportBusy):
            other.run(lambda: export_lock(pair).__enter__())
    assert not (pair / LOCK_FILE).exists()


def test_a_folder_that_does_not_exist_is_not_locked(tmp_path: Path) -> None:
    with export_lock(tmp_path / "new"):
        assert not (tmp_path / "new").exists()


# ---- V645-S-06: stop ----------------------------------------------------------------------------
def test_a_stop_starts_no_other_harness(tmp_path: Path) -> None:
    root = tmp_path / "many"
    root.mkdir()
    for k in range(6):
        (root / f"W{k}.yml").write_text(CLOSED, encoding="utf-8")
    listing = list_project(root)
    stop = threading.Event()
    calls: list[str] = []

    def fake(item: Any, **_options: Any) -> ItemDone:
        calls.append(item.file)
        if len(calls) == 2:
            stop.set()
        return ItemDone(item, skipped=True)

    done = [one.done for one in export_items(listing.items, threads=1, export=fake, stop=stop)]
    assert calls == ["W0.yml", "W1.yml"]
    assert [d.item.file for d in done] == [i.file for i in listing.items]
    assert [d.stopped for d in done] == [False, False, True, True, True, True]
    assert not any(d.failed for d in done)
    assert done[2].line(root) == "W2.yml: not exported, stopped before its turn"
    summary = listing.summary(done)
    assert "4 not exported, stopped" in summary and "not chosen" not in summary


@pytest.mark.skipif(
    sys.platform == "win32", reason="raise_signal(SIGINT) reaches a console, not pytest"
)
def test_ctrl_c_ends_the_project_export_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    root = tmp_path / "many"
    root.mkdir()
    for k in range(8):
        (root / f"W{k}.yml").write_text(CLOSED, encoding="utf-8")
    calls: list[str] = []
    lock = threading.Lock()

    def fake(item: Any, **_options: Any) -> ItemDone:
        with lock:
            calls.append(item.file)
            first = len(calls) == 1
        if first:
            signal.raise_signal(signal.SIGINT)  # Ctrl+C while the first harness runs
        return ItemDone(item, skipped=True)

    monkeypatch.setattr(project_export, "export_item", fake)
    before = signal.getsignal(signal.SIGINT)
    code = main(["export", "--project", str(root), "--all"])
    got = capsys.readouterr()
    out, err = got.out, got.err
    assert code == 130
    assert signal.getsignal(signal.SIGINT) is before  # the handler of before is back
    assert "Traceback" not in err
    assert len(calls) < 8
    text = out + err
    for k in range(8):  # one line for every harness, the stopped ones too
        assert f"W{k}.yml:" in text
    assert "not exported, stopped" in text
    assert "Stopped (Ctrl+C)" in text


def test_the_lock_file_name_is_hidden() -> None:
    assert LOCK_FILE.startswith(".")


def test_provenance_reads_after_an_export_in_the_lock(pair: Path) -> None:
    """The provenance file of a whole export still lists every output (the write order only
    changed)."""
    if shutil.which("dot") is None:
        pytest.skip("Graphviz dot is missing")
    assert export_harness(pair / "X.yml", pair).ok
    listed = {o["file"] for o in read_provenance(provenance_path(pair, "X"))["outputs"]}
    assert {f"X{s}" for s in EXPORT_SUFFIXES} <= listed

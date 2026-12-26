# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The speed fixes of roadmap R204 for the project report of a big project, after R194: each
harness is parsed once for all parts of the report (the status table hands its views to the
interfaces, the trace and the retest), each sheet of a plan is read once (`reading_once`), and the
widths of the texts of a sheet are worked out once for each text. Each gives the same report, byte
for byte, as before. All values are EXAMPLE data."""

from __future__ import annotations

import contextlib
import shutil
import sys
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_plan_results import edit_test_sheet

import hds.adapter as adapter
import hds.connection_list as cl
import hds.odf_read as odf_read
import hds.project_report as pr
import hds.project_status as ps
from hds.adapter import load_harness
from hds.connection_list import load_views
from hds.odf_read import OdsError, ods_rows, reading_once
from hds.ods import fit, plan_results, read_project_retest, write_plan
from hds.ods.retest import COMPARED

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "src" / "hds" / "examples"
FLATSAT = EXAMPLES / "flatsat"
PROJECT = EXAMPLES / "project"
FILLED = 2  # the harnesses of `project` whose plans hold results


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A generated project with the plan of each harness next to it, the first `FILLED` of them
    with a result in each test, and the second reworked after that (a part number)."""
    sys.path.insert(0, str(ROOT / "tests"))
    import project_generator as gen

    folder = tmp_path / "project"
    gen.write(folder, gen.Size(blocks=6, subsystems=2, harnesses=7, pairs=2, open=1))
    ymls = sorted(folder.glob("*.yml"))
    for yml in ymls:
        write_plan(load_harness(yml, config_dir=folder / "config"), yml.with_suffix(".ods"))
    for yml in ymls[:FILLED]:
        total = plan_results(load_harness(yml), folder).total
        edit_test_sheet(yml.with_suffix(".ods"), ["PASS"] * total)
    text = ymls[1].read_text(encoding="utf-8")
    assert "mpn: EX-CIRC-" in text
    ymls[1].write_text(text.replace("mpn: EX-CIRC-", "mpn: EX-CIRC-B-", 1), encoding="utf-8")
    return folder


def _report_as_before(folder: Path, monkeypatch: pytest.MonkeyPatch) -> bytes:
    """The report as R194 made it: each part reads the harnesses and the plans itself."""
    with monkeypatch.context() as m:
        real_views, real_retest = pr.load_views, pr.read_project_retest
        m.setattr(pr, "reading_once", contextlib.nullcontext)
        m.setattr(pr, "load_views", lambda root, read=None: real_views(root))
        m.setattr(pr, "read_project_retest", lambda *a, views=None, **k: real_retest(*a, **k))
        return pr.read_report(folder).ods()


def _fields(view: Any) -> tuple[Any, ...]:
    """What a view holds, to compare two views of the same files."""
    return (
        view.yaml_data,
        view.meta,
        view.config,
        view.path,
        view.meta_path,
        view.wireviz_warnings,
        view.yaml_words,
        view.connectors(),
        view.wires(),
    )


# ---- each harness parsed once ---------------------------------------------------------------


def test_the_project_report_parses_each_harness_once(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-34: one project report reads each `.yml` file once, for the status table, the
    interfaces, the trace, the values to fill in and the retest (before R204 the interfaces read
    every harness a second time and the retest each one with a filled plan), and it is byte for
    byte the report that each part made by reading the files itself; the retest still compares
    the filled plans."""
    before = _report_as_before(project, monkeypatch)
    calls: list[str] = []
    real = adapter.load_harness

    def counted(path: Any, *args: Any, **kwargs: Any) -> Any:
        calls.append(Path(path).name)
        return real(path, *args, **kwargs)

    for module in (adapter, ps, cl):  # the retest imports it from the adapter when it reads
        monkeypatch.setattr(module, "load_harness", counted)
    report = pr.read_report(project)
    assert sorted(calls) == sorted(p.name for p in project.glob("*.yml"))
    assert report.ods() == before
    assert report.retest is not None
    compared = report.retest.of(COMPARED)
    assert len(compared) == FILLED


def test_a_folder_with_an_unreadable_harness_gives_the_same_report(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-34: a harness that cannot be read leaves out the parts that need every harness, as
    before; the report is the same as before."""
    (project / "W999.yml").write_text("connectors: [not, a, harness\n", encoding="utf-8")
    report = pr.read_report(project)
    assert report.interfaces is None and report.missing
    assert report.ods() == _report_as_before(project, monkeypatch)


def test_the_views_without_the_config_are_those_read_without_it(project: Path) -> None:
    """R-PERF-35: `load_views(folder, read)` turns the views that the status table read with the
    config folder into the views of the files without it, without parsing them again: the same
    as `load_views(folder)` reads, also for a project whose config has an own field of the kind
    number (flatsat: the misread words of the sidecar are found again for no config)."""
    for folder in (project, FLATSAT, PROJECT):
        config = folder / "config" if (folder / "config").is_dir() else None
        read = {p.name: load_harness(p, None, config) for p in sorted(folder.glob("*.yml"))}
        plain = load_views(folder)
        shared = load_views(folder, read)
        assert [n for n, _ in shared] == [n for n, _ in plain]
        for (name, a), (_, b) in zip(shared, plain, strict=True):
            assert _fields(a) == _fields(b), (folder.name, name)
            assert a.harness is read[name].harness  # not parsed again


def test_sidecar_words_follow_the_config_of_the_view(tmp_path: Path) -> None:
    """R-PERF-35: an own field of the kind number is judged in the sidecar without the config
    folder (it is a plain field there) and not with it, so the view without the config has the
    words of `load_harness` without the config, though the view with it has none."""
    folder = tmp_path / "flatsat"
    shutil.copytree(FLATSAT, folder)
    yml = folder / "W101.yml"
    side = folder / "W101.meta.yaml"
    text = side.read_text(encoding="utf-8")
    assert "fields: {Serial number:" in text
    side.write_text(
        text.replace("fields: {Serial number:", "fields: {Mass measured: 0123, Serial number:"),
        encoding="utf-8",
    )
    with_config = load_harness(yml, None, folder / "config")
    without = load_harness(yml)
    assert not [w for w in with_config.yaml_words if w.file == side.name]
    assert [w for w in without.yaml_words if w.file == side.name]
    shared = dict(load_views(folder, {yml.name: with_config}))[yml.name]
    assert shared.yaml_words == without.yaml_words
    assert shared.harness is with_config.harness


def test_the_retest_uses_the_views_it_is_given(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R-PERF-35: `read_project_retest(views=...)` compares the filled plans with the views it
    is given (read with the same config folder) and reads no harness; the list is the same."""
    config = project / "config"
    plain = read_project_retest(project, config)
    read = {p.name: load_harness(p, None, config) for p in sorted(project.glob("*.yml"))}

    def refused(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("read again")

    monkeypatch.setattr(adapter, "load_harness", refused)
    shared = read_project_retest(project, config, views=read)
    assert shared.rows == plain.rows
    assert len(shared.of(COMPARED)) == FILLED


# ---- each sheet of a plan read once -------------------------------------------------------------


@pytest.fixture
def parses(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """The names of the files whose `content.xml` is parsed."""
    seen: list[str] = []
    real = odf_read._content

    def counted(path: Path, sheet_name: str | None = None) -> Any:
        seen.append(Path(path).name)
        return real(path, sheet_name)

    monkeypatch.setattr(odf_read, "_content", counted)
    yield seen


def test_within_reading_once_a_sheet_is_parsed_once(project: Path, parses: list[str]) -> None:
    """R-PERF-36: within `reading_once` the second read of a sheet gives the same rows without
    parsing the file again (also when the first reader stopped early); another sheet is parsed
    on its own; outside it each read parses, as before."""
    plan = sorted(project.glob("*.ods"))[0]
    first = list(ods_rows(plan, "Test"))
    assert parses == [plan.name]
    with reading_once():
        next(ods_rows(plan, "Test"))  # a reader that stops at the first row
        assert list(ods_rows(plan, "Test")) == first
        assert list(ods_rows(plan, "Test")) == first
        rows = list(ods_rows(plan, "Test"))
        rows[0][1].append("EDITED")  # a reader that changes its rows changes no other
        assert list(ods_rows(plan, "Test")) == first
        assert parses == [plan.name] * 2
        list(ods_rows(plan, "Cover"))
        assert parses == [plan.name] * 3
        with reading_once():  # a nested use keeps the rows of the outer one
            list(ods_rows(plan, "Test"))
        assert parses == [plan.name] * 3
    list(ods_rows(plan, "Test"))
    assert parses == [plan.name] * 4


def test_within_reading_once_a_changed_file_is_read_again(project: Path, parses: list[str]) -> None:
    """R-PERF-36: a plan that changes (its size or time) while the report reads is read again."""
    plan = sorted(project.glob("*.ods"))[-1]
    with reading_once():
        before = list(ods_rows(plan, "Test"))
        edit_test_sheet(plan, ["PASS"])
        after = list(ods_rows(plan, "Test"))
    assert parses == [plan.name] * 2
    assert after != before and after == list(ods_rows(plan, "Test"))


def test_within_reading_once_an_error_comes_again_at_its_place(
    tmp_path: Path, parses: list[str]
) -> None:
    """R-PERF-36: a sheet that cannot be read to its end gives the rows before the bad row and
    then the same error, each time; a file that is no `.ods` raises the same error each time."""
    good = tmp_path / "good.ods"
    write_plan(load_harness(PROJECT / sorted(p.name for p in PROJECT.glob("*.yml"))[0]), good)
    bad = tmp_path / "bad.ods"
    with zipfile.ZipFile(good) as z, zipfile.ZipFile(bad, "w") as out:
        for item in z.infolist():
            data = z.read(item.filename)
            if item.filename == "content.xml":  # a later row repeats too often
                at = data.rfind(b"<table:table-row", 0, data.find(b"</table:table>"))
                data = data[:at] + data[at:].replace(
                    b"<table:table-row", b'<table:table-row table:number-rows-repeated="x"', 1
                )
            out.writestr(item, data)

    def read(path: Path) -> tuple[list[Any], str]:
        rows: list[Any] = []
        try:
            for row in ods_rows(path):
                rows.append(row)
        except OdsError as exc:
            return rows, str(exc)
        return rows, ""

    plain = read(bad)
    assert plain[0] and plain[1]
    with reading_once():
        assert read(bad) == plain
        assert read(bad) == plain
    assert parses == ["bad.ods"] * 2
    junk = tmp_path / "junk.ods"
    junk.write_text("not a zip", encoding="utf-8")
    with reading_once():
        assert read(junk) == read(junk) == ([], read(junk)[1])
        assert read(junk)[1]


def test_the_project_report_reads_each_plan_sheet_once(project: Path, parses: list[str]) -> None:
    """R-PERF-36: the project report parses the *Test* sheet of each plan once, though the
    status table, the values to fill in and the retest each read it (before R204: three times
    and more)."""
    pr.read_report(project)
    plans = sorted(p.name for p in project.glob("*.ods"))
    assert plans
    assert all(parses.count(name) <= 4 for name in plans), parses  # Test, Cover, Provenance...
    assert len(parses) <= 4 * len(plans)


# ---- the widths of the texts --------------------------------------------------------------------


def test_the_kept_widths_are_the_widths_worked_out(project: Path) -> None:
    """R-PERF-37: the widths and line counts that `hds.ods.fit` keeps for each text are the
    numbers it works out without keeping them, for the texts of a whole report."""
    texts = {
        str(cell.value)
        for sheet in pr.read_report(project).sheets()
        for row in sheet.rows
        for cell in row
        if cell is not None and cell.value != ""
    }
    texts |= {"", " ", "a-b c", "PWR-RET", "→ ü ẞ", "x" * 300, "two\nlines here"}
    assert len(texts) > 100
    for t in texts:
        assert fit._units(t) == sum(fit._char(c) for c in t)
        for bold in (False, True):
            assert fit.word_mm(t, bold) == fit.word_mm.__wrapped__(t, bold)
            for width in (8.0, 20.0, 55.5):
                assert fit.lines(t, width, bold) == fit.lines.__wrapped__(t, width, bold)

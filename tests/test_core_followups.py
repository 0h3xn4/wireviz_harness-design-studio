# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The core after the December 2026 audit (fix batch B7): one natural sort, WireViz warnings kept,
the save of the `.yml` and the `.meta.yaml` as one step, stricter input (colliding pins, KiCad
sheet paths, designators, misaligned tool lists, header-less pasted rows, YAML alias bombs), one
atomic write and a file lock that cannot be taken twice. Each test failed before its fix."""

from __future__ import annotations

import ctypes
import errno
import os
import re
import shutil
from pathlib import Path

import pytest
import yaml

from hds import files
from hds.adapter import HarnessError, load_harness, view_of
from hds.drc import run_drc
from hds.ods import verify_plan, write_plan
from hds.pin_rows import natural_key
from hds.yaml_writer import DocError, HarnessDoc, normalise

# ---- AUD-41: one natural sort -------------------------------------------------------------------


def test_the_natural_sort_puts_numbers_first_and_ignores_case() -> None:
    items = ["²", "a", "10", "A", "2", "1", "B2", "b10", "B1"]
    assert sorted(items, key=natural_key) == ["1", "2", "10", "A", "a", "B1", "B2", "b10", "²"]


def test_the_natural_sort_is_the_same_in_every_module() -> None:
    from hds import diff, pin_matrix
    from hds.drc import report
    from hds.library import device_import
    from hds.meta import document as meta
    from hds.ods.plan import base as plan

    items = ["²", "a", "10", "A", "2", "1", "J1:10", "J1:2", "x01", "x1"]
    want = sorted(items, key=natural_key)
    for key in (
        report.natural_key,
        device_import.natural_key,
        plan.natural_key,
        pin_matrix.natural_key,
        diff.natural_key,
        meta.natural_key,
    ):
        assert sorted(items, key=key) == want


SUPERSCRIPT = """\
connectors:
  X1:
    pins: [1, ², 10]
  X2:
    pins: [1, 2, 3]
cables:
  W1:
    wirecount: 3
    length: 1 m
connections:
  - - X1: [1, ², 10]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
"""


def test_a_pin_named_superscript_two_is_checked_and_planned(tmp_path: Path) -> None:
    path = tmp_path / "sup.yml"
    path.write_text(SUPERSCRIPT, encoding="utf-8")
    view = load_harness(path)
    run_drc(view)  # stopped with "invalid literal for int()" before
    plan = write_plan(view, tmp_path / "sup.ods")
    assert verify_plan(plan, view) == []


# ---- AUD-23: the warnings of WireViz ------------------------------------------------------------

UNITS = """\
connectors:
  J1: {pins: [1, 2]}
  J2: {pins: [1, 2]}
cables:
  W1: {wirecount: 2, colors: [RD, QQ], gauge: 0.5 mm2, gauge_unit: AWG, length: 1500 mm,
       length_unit: m}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def test_the_warnings_of_wireviz_are_kept_and_reported(tmp_path: Path) -> None:
    path = tmp_path / "units.yml"
    path.write_text(UNITS, encoding="utf-8")
    view = load_harness(path)
    assert view.wireviz_warnings == (
        "Cable W1 gauge_unit=AWG is ignored because its gauge contains mm2",
        "Cable W1 length_unit=m is ignored because its length contains mm",
        "Unknown color name: QQ",
    )
    found = [f for f in run_drc(view).findings if f.rule_id == "wireviz-warning"]
    assert [(f.target, f.severity) for f in found] == [
        ("colour QQ", "warning"),
        ("W1", "warning"),
        ("W1", "warning"),
    ]
    assert "WireViz: Unknown color name: QQ" in [f.message for f in found]


def test_a_harness_without_warnings_has_none(tmp_path: Path) -> None:
    path = tmp_path / "sup.yml"
    path.write_text(SUPERSCRIPT, encoding="utf-8")
    assert load_harness(path).wireviz_warnings == ()


# ---- AUD-37: the .yml and the .meta.yaml are saved as one step ----------------------------------

FIX = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def bench(tmp_path: Path) -> Path:
    shutil.copy(FIX / "bench.yml", tmp_path / "bench.yml")
    shutil.copy(FIX / "bench.meta.yaml", tmp_path / "bench.meta.yaml")
    return tmp_path / "bench.yml"


def _fail_for(monkeypatch: pytest.MonkeyPatch, name: str, where: str) -> None:
    """Make the disk full for the file `name`: at its temporary file or at its replace."""
    real_replace = os.replace

    def replace(src: object, dst: object) -> None:
        if where == "replace" and Path(str(dst)).name == name:
            raise OSError(errno.ENOSPC, "No space left on device")
        real_replace(src, dst)  # type: ignore[arg-type]

    monkeypatch.setattr(files.os, "replace", replace)
    real_temporary = files._temporary

    def temporary(path: Path, data: bytes) -> Path:
        if where == "temporary" and path.name == name:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real_temporary(path, data)

    monkeypatch.setattr(files, "_temporary", temporary)


@pytest.mark.parametrize("where", ["temporary", "replace"])
def test_a_failed_sidecar_write_leaves_a_pair_that_opens(
    bench: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    before = (bench.read_bytes(), bench.with_name("bench.meta.yaml").read_bytes())
    doc = HarnessDoc.load(bench)
    first = sorted(doc.data["connectors"])[0]
    doc.rename_connector(first, "J99")
    _fail_for(monkeypatch, "bench.meta.yaml", where)
    with pytest.raises(DocError, match="disk is full.*Nothing was saved"):
        doc.save(bench)
    monkeypatch.undo()
    assert (bench.read_bytes(), bench.with_name("bench.meta.yaml").read_bytes()) == before
    load_harness(bench)  # the pair on disk opens
    assert [p.name for p in bench.parent.iterdir() if p.name.endswith(".tmp")] == []
    doc.save(bench)  # and the next save works
    assert "J99" in bench.read_text(encoding="utf-8")
    load_harness(bench)


def test_a_failed_yml_write_changes_nothing(bench: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = (bench.read_bytes(), bench.with_name("bench.meta.yaml").read_bytes())
    doc = HarnessDoc.load(bench)
    doc.rename_connector(sorted(doc.data["connectors"])[0], "J99")
    _fail_for(monkeypatch, "bench.yml", "replace")
    with pytest.raises(DocError, match="Nothing was saved"):
        doc.save(bench)
    monkeypatch.undo()
    assert (bench.read_bytes(), bench.with_name("bench.meta.yaml").read_bytes()) == before


def test_write_pair_removes_an_empty_sidecar_with_a_backup(tmp_path: Path) -> None:
    yml, meta = tmp_path / "h.yml", tmp_path / "h.meta.yaml"
    yml.write_text("a\n")
    meta.write_text("m\n")
    assert files.write_pair(yml, "b\n", meta, None)
    assert yml.read_text() == "b\n" and not meta.exists()
    assert files.backup_path(meta).read_text() == "m\n"
    assert not files.write_pair(yml, "b\n", meta, None)  # nothing changed


# ---- AUD-82: the lock file cannot be taken twice ------------------------------------------------


def test_two_workbenches_cannot_both_take_a_free_lock(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    a, b = files.FileLock(f), files.FileLock(f)
    assert a.holder() is None and b.holder() is None  # both look before either takes it
    assert a.acquire()
    assert not b.acquire()  # took it over before the fix
    info = files.read_lock(f)
    assert info is not None and info.token == a.token


def test_open_anyway_takes_the_lock_that_holder_named(tmp_path: Path) -> None:
    f = tmp_path / "h.yml"
    a, b, c = files.FileLock(f), files.FileLock(f), files.FileLock(f)
    assert a.acquire()
    assert c.holder() is not None  # c saw a
    assert b.holder() is not None and b.acquire()  # the person opens it anyway in b
    assert not c.acquire()  # b took it after c looked: c does not take it from b
    info = files.read_lock(f)
    assert info is not None and info.token == b.token


def test_another_users_process_on_windows_counts_as_alive(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Kernel32:
        def OpenProcess(self, *_a: object) -> int:  # noqa: N802 (the Windows name)
            return 0

    monkeypatch.setattr(files.sys, "platform", "win32")
    monkeypatch.setattr(ctypes, "WinDLL", lambda *_a, **_k: Kernel32(), raising=False)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)  # ACCESS_DENIED
    assert files._alive(4242)
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 87, raising=False)  # no such process
    assert not files._alive(4242)


# ---- AUD-49: pins 1 and "1" ----------------------------------------------------------------------

INT_STR = """\
connectors:
  J1: {pins: [1, "1", 2], pinlabels: [A, B, C]}
  J2: {pincount: 3}
cables:
  W1: {wirecount: 2}
connections:
  - - J1: [1, "1"]
    - W1: [1, 2]
    - J2: [1, 2]
"""


def test_pins_one_and_text_one_are_refused_with_a_reason(tmp_path: Path) -> None:
    path = tmp_path / "int_str.yml"
    path.write_text(INT_STR, encoding="utf-8")
    with pytest.raises(HarnessError, match=r"int_str.yml, line 2.*J1 has two pins named 1"):
        load_harness(path)
    with pytest.raises(HarnessError, match="J1 has two pins named 1"):
        view_of(yaml.safe_load(INT_STR))


# ---- AUD-65: a YAML alias bomb ------------------------------------------------------------------


def _bomb(levels: int = 9) -> str:
    """A harness of a few hundred bytes whose notes are 9**9 entries once expanded."""
    lines = ['  a0: &a0 ["x", "x", "x", "x", "x", "x", "x", "x", "x"]']
    lines += [f"  a{i}: &a{i} [{', '.join([f'*a{i - 1}'] * 9)}]" for i in range(1, levels)]
    return (
        "metadata:\n" + "\n".join(lines) + "\n"
        f"connectors:\n  J1: {{pins: [1], notes: *a{levels - 1}}}\n  J2: {{pins: [1]}}\n"
        "cables:\n  W1: {wirecount: 1}\n"
        "connections:\n  - - J1: [1]\n    - W1: [1]\n    - J2: [1]\n"
    )


def test_a_yaml_alias_bomb_is_refused_at_once(tmp_path: Path) -> None:
    path = tmp_path / "bomb.yml"
    path.write_text(_bomb(), encoding="utf-8")
    assert len(path.read_bytes()) < 1000
    with pytest.raises(HarnessError, match="bomb.yml holds too much once its YAML aliases"):
        load_harness(path)
    with pytest.raises(HarnessError, match="too much once its YAML aliases"):
        view_of(yaml.safe_load(path.read_text(encoding="utf-8")))


def test_a_few_aliases_are_fine(tmp_path: Path) -> None:
    path = tmp_path / "few.yml"
    path.write_text(
        "metadata:\n  t: &t {pins: [1, 2]}\n"
        "connectors:\n  J1: *t\n  J2: *t\n"
        "cables:\n  W1: {wirecount: 2}\n"
        "connections:\n  - - J1: [1, 2]\n    - W1: [1, 2]\n    - J2: [1, 2]\n",
        encoding="utf-8",
    )
    assert len(load_harness(path).wires()) == 2


def test_an_error_without_text_is_named_by_its_type(monkeypatch: pytest.MonkeyPatch) -> None:
    from hds import adapter

    def fail(*_a: object, **_k: object) -> None:
        raise MemoryError

    monkeypatch.setattr(adapter.wireviz, "parse", fail)
    with pytest.raises(HarnessError, match="^MemoryError$"):
        adapter.parse_harness({"connectors": {}})


# ---- AUD-51: no look-alike designators after opening a file --------------------------------------

ROOT = Path(__file__).resolve().parents[1]


def test_generated_designators_do_not_look_like_others() -> None:
    ex14 = HarnessDoc.load(ROOT / "examples" / "ex14.yml").data["connectors"]
    assert "S1x" not in ex14 and {"S-1", "S1"} <= set(ex14)
    tutorial = HarnessDoc.load(ROOT / "tutorial" / "tutorial05.yml").data["connectors"]
    assert list(tutorial) == ["X1", "F1-1", "F1-2", "F1-3", "F1-4"]  # not F11, F12, ...


def test_a_template_with_a_letter_at_the_end_keeps_the_short_name() -> None:
    data = {
        "connectors": {"X1": {"pins": [1, 2]}, "F": {"style": "simple", "pincount": 1}},
        "cables": {"W1": {"wirecount": 2}},
        "connections": [[{"X1": [1, 2]}, {"W1": [1, 2]}, ["F.", "F."]]],
    }
    assert list(normalise(data)["connectors"]) == ["X1", "F1", "F2"]


# ---- AUD-50: KiCad net names keep their sheet path on a collision --------------------------------


def test_two_local_nets_of_the_same_name_stay_apart() -> None:
    from hds.config import KicadSettings
    from hds.library import KicadBoard, KicadConnector, KicadPin, kicad_device_connectors

    pins = (
        KicadPin("1", None, "/Power/VBAT", "passive"),
        KicadPin("2", None, "/Payload/VBAT", "passive"),
        KicadPin("3", None, "/CAN_H", "passive"),
        KicadPin("4", None, "GND", "passive"),
        KicadPin("5", None, "/Power/GND", "passive"),
    )
    board = KicadBoard(None, Path("board.net"), (KicadConnector("J1", None, None, {}, pins),))
    [j1] = kicad_device_connectors(board, ["J1"], KicadSettings())
    assert [p.function for p in j1.pins] == [
        "Power/VBAT",
        "Payload/VBAT",
        "CAN_H",
        "GND",
        "Power/GND",
    ]


# ---- AUD-53: rows without a header row ----------------------------------------------------------


@pytest.mark.parametrize(
    "text, bad",
    [
        ("J1:1\tJ2:1\t+28V\tW1\tRD\n", None),  # a signal in the Cable column: not seen (a name)
        ("J1:1\tJ2:1\tW1\tRD\t+28V\n", "'+28V' cannot be the Colour"),
        ("J1:1\tW1\tJ2:1\t+28V\tRD\n", "'J2:1' cannot be the Cable"),
        ("J1:1\tJ2:1\tW1\t+28V\tRD\t1.5 m\t0.5 mm2\n", None),  # a length as gauge still fits
        ("J1:1\tJ2:1\tW1\t+28V\tRD\tAWG 24\n", "'AWG 24' cannot be the Gauge"),
        ("+28 V\tJ2:1\n", "'+28 V' cannot be the From"),
    ],
)
def test_rows_without_a_header_must_fit_the_columns(text: str, bad: str | None) -> None:
    from hds.wires_io import WiresError, parse_wire_text

    if bad is None:
        parse_wire_text(text)
        return
    with pytest.raises(WiresError, match=f"Row 1: the rows have no header row.*{re.escape(bad)}"):
        parse_wire_text(text)
    parse_wire_text("From\tTo\tCable\tWire label\tColour\n" + text.replace("AWG 24", ""))


# ---- AUD-39: the refusal paths of the tool import and the rollback of an edit -------------------

TOOL = """\
connectors:
  X1: {pins: [1, 2, 3], pinlevel: %s}
  X2: {pins: [1, 2, 3], pinfunction: [A, B, C]}
cables:
  W1: {wirecount: 3, gauge: 24, length: 1 m}
connections:
  - - X1: [1, 2, 3]
    - W1: [1, 2, 3]
    - X2: [1, 2, 3]
"""


def _tool(tmp_path: Path, levels: str, by_position: bool = False) -> tuple[HarnessDoc, list[str]]:
    from hds.tool_import import import_tool_harness

    path = tmp_path / "tool.yaml"
    path.write_text(TOOL % levels, encoding="utf-8")
    return import_tool_harness(path, by_position=by_position)


def test_the_tool_import_does_not_guess_a_gauge_without_a_unit(tmp_path: Path) -> None:
    doc, notes = _tool(tmp_path, "[5V, 5V, GND]")
    assert "gauge" not in doc.data["cables"]["W1"]
    assert any("the gauge 24 has no unit: not written" in n for n in notes)


def test_the_tool_import_writes_no_level_that_is_not_a_list_or_not_a_text(tmp_path: Path) -> None:
    doc, notes = _tool(tmp_path, "5V")
    assert "X1" not in doc.meta.pins
    assert "X1: pinlevel is not a list of values (one for each pin): not written." in notes
    doc, notes = _tool(tmp_path, "[5V, {a: 1}, [x]]")
    assert {p: r.level for p, r in doc.meta.pins["X1"].items()} == {"1": "5V"}
    assert any("the level of pins 2, 3 is not a text" in n for n in notes)


def test_values_after_the_last_pin_are_not_written(tmp_path: Path) -> None:
    doc, notes = _tool(tmp_path, "[5V, 5V, GND, 28V]")
    assert "X1" not in doc.meta.pins  # another length: not written unless confirmed
    doc, notes = _tool(tmp_path, "[5V, 5V, GND, 28V]", by_position=True)
    assert {p: r.level for p, r in doc.meta.pins["X1"].items()} == {
        "1": "5V",
        "2": "5V",
        "3": "GND",
    }
    assert "X1: the pinlevel values after the last pin are not written." in notes


def test_a_failed_edit_leaves_the_document_as_it_was(bench: Path) -> None:
    doc = HarnessDoc.load(bench)
    before = (doc.to_yaml(), doc.to_meta())

    def edit() -> None:
        doc.data["cables"]["W1"]["wirecount"] = "many"  # WireViz refuses it in the check
        doc.meta.pins.setdefault("J1", {})

    with pytest.raises(DocError, match="^EXAMPLE edit: "):
        doc._all_or_nothing("EXAMPLE edit", edit)
    assert (doc.to_yaml(), doc.to_meta()) == before

    def refuse() -> None:
        doc.data["connectors"].clear()
        raise DocError("refused as it is")

    with pytest.raises(DocError, match="^refused as it is$"):
        doc._all_or_nothing("EXAMPLE edit", refuse)
    assert (doc.to_yaml(), doc.to_meta()) == before


# ---- AUD-65, AUD-77: the render path and the output files of an export ---------------------------


def test_render_refuses_an_alias_bomb_and_names_an_error_without_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.export import render_files
    from wireviz import wireviz

    bomb = tmp_path / "bomb.yml"
    bomb.write_text(_bomb(), encoding="utf-8")
    with pytest.raises(HarnessError, match="bomb.yml holds too much once its YAML aliases"):
        render_files(bomb, tmp_path / "out", ["svg"])  # took a minute and 4 GB before

    def fail(*_a: object, **_k: object) -> None:
        raise MemoryError

    monkeypatch.setattr(wireviz, "parse", fail)
    ok = tmp_path / "ok.yml"
    ok.write_text(SUPERSCRIPT, encoding="utf-8")
    with pytest.raises(HarnessError, match=r"^WireViz cannot render ok.yml: MemoryError$"):
        render_files(ok, tmp_path / "out", ["svg"])


def test_the_provenance_is_replaced_in_one_step(
    bench: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from hds.provenance import provenance_path, write_provenance

    view = load_harness(bench)
    out = tmp_path / "out"
    out.mkdir()
    old = provenance_path(out, view.name)
    old.write_text("EXAMPLE old\n", encoding="utf-8")
    _fail_for(monkeypatch, old.name, "replace")
    with pytest.raises(OSError):
        write_provenance(view, out, [])
    monkeypatch.undo()
    assert old.read_text(encoding="utf-8") == "EXAMPLE old\n"
    assert sorted(p.name for p in out.iterdir()) == [old.name]  # no temporary file left
    write_provenance(view, out, [])
    assert '"format"' in old.read_text(encoding="utf-8")


# ---- AUD-86: a file that another program holds for a moment on Windows ---------------------------


def _busy(winerror: int) -> OSError:
    exc = PermissionError(13, "The process cannot access the file")
    exc.winerror = winerror  # type: ignore[attr-defined,misc,unused-ignore]
    return exc


@pytest.mark.parametrize("winerror", [5, 32])
def test_a_replace_is_tried_again_while_another_program_holds_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, winerror: int
) -> None:
    real, calls, waits = os.replace, [], []

    def once(src: object, dst: object) -> None:
        calls.append(dst)
        if len(calls) == 1:
            raise _busy(winerror)  # a virus scanner checks the new temporary file
        real(src, dst)  # type: ignore[arg-type]

    monkeypatch.setattr(files.os, "replace", once)
    monkeypatch.setattr(files.time, "sleep", waits.append)
    out = tmp_path / "plan.ods"
    assert files.atomic_write_bytes(out, b"EXAMPLE", backup=False)
    assert out.read_bytes() == b"EXAMPLE" and len(calls) == 2 and waits == [files.REPLACE_WAIT_S]
    assert [p.name for p in tmp_path.iterdir()] == ["plan.ods"]


def test_a_replace_gives_up_and_other_errors_are_not_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []

    def busy(src: object, dst: object) -> None:
        calls.append(dst)
        raise _busy(32)

    monkeypatch.setattr(files.os, "replace", busy)
    monkeypatch.setattr(files.time, "sleep", lambda _s: None)
    with pytest.raises(PermissionError):
        files.atomic_write_bytes(tmp_path / "a.txt", b"x")
    assert len(calls) == files.REPLACE_TRIES

    def full(src: object, dst: object) -> None:
        calls.append(dst)
        raise OSError(errno.ENOSPC, "No space left on device")

    calls.clear()
    monkeypatch.setattr(files.os, "replace", full)
    with pytest.raises(OSError):
        files.atomic_write_bytes(tmp_path / "a.txt", b"x")
    assert len(calls) == 1
    assert list(tmp_path.iterdir()) == []

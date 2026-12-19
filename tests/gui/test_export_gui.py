# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Export window (audit batch B4): it runs the export of `hds.export` in a worker thread and
shows each step (AUD-27), asks before it exports a harness with open rule errors (AUD-12), before
it replaces outputs that were changed after the last export (AUD-25) and before it replaces
another harness file of the same name (AUD-62), saves through the Save of the window (AUD-26),
fills in the folder of the harness that is open now (AUD-24) and gives one count (AUD-57)."""

from __future__ import annotations

import shutil
import threading
from pathlib import Path

import pytest

import hds.gui.export_dialog as export_dialog
from hds.export import ExportResult
from hds.gui.main_window import MainWindow

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
needs_dot = pytest.mark.skipif(shutil.which("dot") is None, reason="Graphviz dot is missing")

DRIVEN_TWICE = """\
connectors:
  J1: {pins: [1, 2], pinlabels: [TX, B]}
  J2: {pins: [1, 2], pinlabels: [TX, B]}
cables:
  W1: {wirecount: 2, length: 1}
connections:
  - - J1: [1, 2]
    - W1: [1, 2]
    - J2: [1, 2]
"""
DRIVEN_TWICE_META = 'pins:\n  J1:\n    "1": {direction: out}\n  J2:\n    "1": {direction: out}\n'


def _bench(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("bench.yml", "bench.meta.yaml"):
        shutil.copy(FIXTURES / name, folder / name)
    return folder / "bench.yml"


def _write_results(path: Path, results: list[str]) -> None:
    """Write `results` into the *Result* cells of the first tests of the plan, as a person does
    in LibreOffice (the GUI job runs without tests/ on the path, so not from test_plan_results)."""
    import re
    import zipfile
    from xml.etree import ElementTree as ET

    ns = {
        "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0",
        "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
        "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
    }

    def q(prefix: str, name: str) -> str:
        return f"{{{ns[prefix]}}}{name}"

    with zipfile.ZipFile(path) as z:
        items = [(i, z.read(i.filename)) for i in z.infolist()]
    xml = dict((i.filename, d) for i, d in items)["content.xml"].decode("utf-8")
    for prefix, uri in re.findall(r'xmlns:([\w-]+)="([^"]+)"', xml):
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(xml)
    sheet = next(t for t in root.iter(q("table", "table")) if t.get(q("table", "name")) == "Test")
    todo = list(results)
    for row in sheet.iter(q("table", "table-row")):
        cells = [c for c in row if c.tag == q("table", "table-cell")]
        if todo and len(cells) > 7 and "".join(cells[6].itertext()) in ("continuity", "isolation"):
            cells[7].set(q("office", "value-type"), "string")
            ET.SubElement(cells[7], q("text", "p")).text = todo.pop(0)
    assert not todo, "fewer tests than results"
    new = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    with zipfile.ZipFile(path, "w") as z:
        for info, data in items:
            z.writestr(info, new if info.filename == "content.xml" else data)


class Answers:
    """The answers to the questions of the Export window, and the questions asked."""

    def __init__(self, *answers: bool) -> None:
        self.answers = list(answers)
        self.asked: list[str] = []

    def __call__(self, title: str, text: str, go: str) -> bool:
        self.asked.append(title)
        return self.answers.pop(0)


def test_the_export_runs_in_a_worker_and_the_window_stays_usable(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qtbot: object
) -> None:
    window.open_file(_bench(tmp_path / "lead"))
    gate = threading.Event()
    threads: list[int] = []

    def slow(yml: Path, folder: Path, **kwargs: object) -> ExportResult:
        threads.append(threading.get_ident())
        progress = kwargs["progress"]
        progress("harness plan")  # type: ignore[operator]
        assert gate.wait(10)
        return ExportResult(folder, yml.stem)

    monkeypatch.setattr(export_dialog, "export_harness", slow)
    dialog = window.show_export()
    assert dialog.export() is None  # started; the result comes later
    assert dialog.busy and not dialog.export_button.isEnabled()
    assert dialog.export_button.text() == "Exporting…" and not dialog.folder.isEnabled()
    # The worker thread may start late on a busy runner: wait for its step, not a fixed count of
    # event loop turns.
    qtbot.waitUntil(lambda: "harness plan" in dialog.outcome.text(), timeout=10000)  # type: ignore[attr-defined]
    assert "Exporting: harness plan…" in dialog.outcome.text()
    assert dialog.export() is None  # a second click does nothing while it runs
    gate.set()
    dialog.wait()
    assert not dialog.busy and dialog.export_button.text() == "Export"
    assert dialog.exported is not None
    assert threads and threads[0] != threading.get_ident()


@needs_dot
def test_the_folder_follows_the_open_harness(window: MainWindow, tmp_path: Path) -> None:
    window.open_file(_bench(tmp_path / "a"))
    dialog = window.show_export()
    assert dialog.folder.edit.text() == str(tmp_path / "a")
    dialog.folder.edit.setText(str(tmp_path / "a" / "delivery"))
    dialog.close()
    assert window.show_export().folder.edit.text() == str(tmp_path / "a" / "delivery")  # kept
    window.open_file(_bench(tmp_path / "b"))
    assert window.show_export().folder.edit.text() == str(tmp_path / "b")  # not the folder of a


@needs_dot
def test_open_rule_errors_are_asked_about(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    yml = tmp_path / "driven.yml"
    yml.write_text(DRIVEN_TWICE, encoding="utf-8")
    yml.with_name("driven.meta.yaml").write_text(DRIVEN_TWICE_META, encoding="utf-8")
    window.open_file(yml)
    dialog = window.show_export()
    dialog.folder.edit.setText(str(tmp_path / "out"))
    no = Answers(False)
    monkeypatch.setattr(dialog, "confirm", no)
    assert dialog.export(wait=True) is None
    assert no.asked == ["Export with open errors?"]
    assert dialog.outcome.text() == "Not exported." and not (tmp_path / "out").exists()
    yes = Answers(True)
    monkeypatch.setattr(dialog, "confirm", yes)
    result = dialog.export(wait=True)
    assert result is not None and result.open_errors == 1
    assert "Design rules: 1 open error(s)." in dialog.outcome.text()


@needs_dot
def test_changed_outputs_are_asked_about(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    window.open_file(_bench(tmp_path / "lead"))
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.export(wait=True) is not None
    plan = out / "bench.ods"
    filled = plan.read_bytes() + b"filled in"
    plan.write_bytes(filled)
    no = Answers(False)
    monkeypatch.setattr(dialog, "confirm", no)
    assert dialog.export(wait=True) is None
    assert no.asked == ["Replace changed outputs?"] and plan.read_bytes() == filled
    monkeypatch.setattr(dialog, "confirm", Answers(True))
    assert dialog.export(wait=True) is not None
    assert plan.read_bytes() != filled


@needs_dot
def test_replacing_a_filled_plan_names_its_results_and_keeps_it(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF3-04: the replace question says how many written test results the plan holds, and the
    export keeps the old plan as <stem>.results-<date>.ods."""
    window.open_file(_bench(tmp_path / "lead"))
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.export(wait=True) is not None
    plan = out / "bench.ods"
    _write_results(plan, ["PASS", "FAIL"])
    filled = plan.read_bytes()
    texts: list[str] = []
    # the harness changed since the plan (else the plan stays, HF6-03)
    monkeypatch.setattr(export_dialog, "keeps_plan", lambda *a, **k: None)

    def answer(title: str, text: str, go: str) -> bool:
        texts.append(text)
        return True

    monkeypatch.setattr(dialog, "confirm", answer)
    assert dialog.export(wait=True) is not None
    assert "bench.ods holds 2 written test result(s)" in texts[0]
    assert "bench.results-" in texts[0]
    copies = list(out.glob("bench.results-*.ods"))
    assert len(copies) == 1 and copies[0].read_bytes() == filled
    assert f"Kept the old plan with its 2 written test result(s) as {copies[0].name}." in (
        dialog.outcome.text()
    )


@needs_dot
def test_another_harness_file_of_the_same_name_is_asked_about(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A harness with no file yet is written into the folder: the window asks before it
    replaces another harness file of that name (AUD-62)."""
    window.store.apply("set-up", lambda doc: doc.add_connector("X2", "2"))
    assert window.store.path is None
    other = tmp_path / "other"
    other.mkdir()
    (other / "harness.yml").write_text("connectors: {X1: {pins: [1]}}\n", encoding="utf-8")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(other))
    no = Answers(False)
    monkeypatch.setattr(dialog, "confirm", no)
    assert dialog.export(wait=True) is None
    assert no.asked == ["Replace the harness file?"]
    assert "X1" in (other / "harness.yml").read_text(encoding="utf-8")
    monkeypatch.setattr(dialog, "confirm", Answers(True))
    assert dialog.export(wait=True) is not None
    assert "X1" not in (other / "harness.yml").read_text(encoding="utf-8")
    assert "Wrote the harness file harness.yml into the folder." in dialog.outcome.text()
    asked = Answers()
    monkeypatch.setattr(dialog, "confirm", asked)
    assert dialog.export(wait=True) is not None  # the same file now: no question
    assert asked.asked == []


@needs_dot
def test_a_harness_with_a_file_is_never_copied_into_the_folder(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF5-01: a harness with a file is exported from it, so another bench.yml in the folder
    is left as it is and nothing asks about it."""
    window.open_file(_bench(tmp_path / "lead"))
    other = tmp_path / "other"
    other.mkdir()
    (other / "bench.yml").write_text("connectors: {X1: {pins: [1]}}\n", encoding="utf-8")
    dialog = window.show_export()
    dialog.folder.edit.setText(str(other))
    asked = Answers()
    monkeypatch.setattr(dialog, "confirm", asked)
    assert dialog.export(wait=True) is not None
    assert asked.asked == []
    assert "X1" in (other / "bench.yml").read_text(encoding="utf-8")
    assert (other / "bench.svg").is_file()


@needs_dot
def test_the_export_saves_through_the_window_and_its_questions(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    yml = _bench(tmp_path / "lead")
    window.open_file(yml)
    window.add_splice()
    theirs = yml.read_text(encoding="utf-8") + "# a colleague's change\n"
    yml.write_text(theirs, encoding="utf-8")  # changed on disk while it is open
    asked: list[Path] = []

    def keep_theirs(path: Path) -> bool:
        asked.append(path)
        return False

    monkeypatch.setattr(window, "ask_overwrite", keep_theirs)
    # a window that becomes active again (Windows, xcb) asks to reload the changed file first;
    # this test is about the question of Save, so the check on activation is off
    monkeypatch.setattr(window, "check_disk", lambda: False)
    dialog = window.show_export()
    assert dialog.export(wait=True) is None
    assert asked == [yml]
    assert yml.read_text(encoding="utf-8") == theirs  # not saved over
    assert dialog.outcome.text() == "Not exported: the harness is not saved."
    assert not yml.with_name("bench.svg").exists()


@needs_dot
def test_the_window_says_the_revision_on_the_drawing(window: MainWindow, tmp_path: Path) -> None:
    window.open_file(_bench(tmp_path / "bare"))
    dialog = window.show_export()
    result = dialog.export(wait=True)
    assert result is not None and result.revision is None
    assert "No revision: the drawing shows none." in dialog.outcome.text()
    yml = tmp_path / "rev" / "lead.yml"
    yml.parent.mkdir()
    yml.write_text(
        "metadata:\n  revisions:\n    A: {date: 2026-12-01}\n" + DRIVEN_TWICE, encoding="utf-8"
    )
    window.open_file(yml)
    dialog = window.show_export()
    result = dialog.export(wait=True)
    assert result is not None and result.revision == "Revision A (2026-12-01)"
    assert "On the drawing: Revision A (2026-12-01)." in dialog.outcome.text()


@needs_dot
def test_a_filled_plan_of_an_unchanged_harness_stays_without_a_question(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """HF6-03: the PDF for print asked after the plan was filled in is written, the plan stays
    as it is and the window asks nothing."""
    window.open_file(_bench(tmp_path / "lead"))
    dialog = window.show_export()
    out = tmp_path / "out"
    dialog.folder.edit.setText(str(out))
    assert dialog.export(wait=True) is not None
    plan = out / "bench.ods"
    _write_results(plan, ["PASS", "FAIL"])
    filled = plan.read_bytes()
    asked = Answers()
    monkeypatch.setattr(dialog, "confirm", asked)
    dialog.pdf_option.tick.setChecked(True)
    result = dialog.export(wait=True)
    assert result is not None and result.plan_kept == 2
    assert asked.asked == [] and plan.read_bytes() == filled
    assert (out / "bench.pdf").is_file() and not list(out.glob("bench.results-*"))
    assert "Plan kept: bench.ods stays as people filled it in (2 written test result(s))" in (
        dialog.outcome.text()
    )

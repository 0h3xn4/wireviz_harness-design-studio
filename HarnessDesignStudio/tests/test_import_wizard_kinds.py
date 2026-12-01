# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""5.2.0, pull request 8 (design sections 6.1 and 7): the kind *Build data* of the import wizard
(the plan of `import-build-data`, told by the headings, all or nothing, recorded), and *Save the
import templates…* (a new folder `import-templates`, `-2` when taken, nothing half written; also
without a project). The plug-in importers follow in a second pull request under the same number."""

import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from harness_design_studio.core import templates  # noqa: E402
from harness_design_studio.core.commands import History  # noqa: E402
from harness_design_studio.core.io.loader import load_project  # noqa: E402
from harness_design_studio.gui import import_kinds, strings  # noqa: E402
from harness_design_studio.gui.main_window import MainWindow  # noqa: E402
from harness_design_studio.gui.theme import ThemeManager  # noqa: E402
from harness_design_studio.resources import examples_path  # noqa: E402


def _template(name: str, dest: Path) -> Path:
    root = examples_path()
    assert root is not None
    out = dest / name
    shutil.copyfile(root / "templates" / name, out)
    return out


@pytest.fixture
def project_folder(tmp_path: Path) -> Path:
    folder = tmp_path / "b"
    templates.create_project(folder, "build-data-and-as-built")
    return folder


def test_build_data_is_a_kind_of_the_wizard_with_its_own_menu_entry() -> None:
    assert "build-data" in import_kinds.KIND_BY_KEY
    assert import_kinds.KIND_BY_KEY["build-data"].title == strings.IMP_KIND_BUILD_DATA


def test_a_table_of_strip_lengths_is_planned_as_the_command_plans_it(
    project_folder: Path, tmp_path: Path
) -> None:
    project = load_project(project_folder).project
    path = _template("strip-lengths.csv", tmp_path)
    source = import_kinds.read_source("build-data", path)
    options = import_kinds.default_options("build-data", source)
    plan = import_kinds.plan_import(project, source, options, project_folder)
    assert strings.IMP_BUILD_DATA_KIND.format("strip lengths") in plan.notes
    assert [r.result for r in plan.rows] == [strings.IMP_WILL_UPDATE, strings.IMP_WILL_KEEP]
    assert plan.importable and plan.record is not None and plan.record.kind == "strip-lengths"
    History(project).execute(plan.label, [*plan.ops, *plan.record_ops(project)])
    wire = next(w for w in project.harnesses["W001"].wires if w.id == "W001-001")
    assert (wire.strip_a_mm, wire.strip_b_mm) == (6, 6)


def test_a_refused_row_stops_the_whole_build_data_import(
    project_folder: Path, tmp_path: Path
) -> None:
    project = load_project(project_folder).project
    bad = tmp_path / "bad.csv"
    bad.write_text("Wire,Strip A (mm),Strip B (mm)\nW001-001,6,6\nW999-001,6,6\n", encoding="utf-8")
    source = import_kinds.read_source("build-data", bad)
    plan = import_kinds.plan_import(project, source, import_kinds.default_options("build-data", source))  # fmt: skip
    assert plan.bad_count == 1 and not plan.importable


def test_the_unit_of_the_lengths_is_chosen(project_folder: Path, tmp_path: Path) -> None:
    project = load_project(project_folder).project
    inches = tmp_path / "in.csv"
    inches.write_text("Wire,Strip A,Strip B\nW001-001,0.25,0.25\n", encoding="utf-8")
    source = import_kinds.read_source("build-data", inches)
    options = import_kinds.default_options("build-data", source)
    options.length_unit = "in"
    plan = import_kinds.plan_import(project, source, options)
    History(project).execute(plan.label, plan.ops)
    wire = next(w for w in project.harnesses["W001"].wires if w.id == "W001-001")
    assert wire.strip_a_mm == 6.35


def test_save_the_import_templates_into_a_new_folder_and_a_second_one(tmp_path: Path) -> None:
    first = templates.save_import_templates(tmp_path)
    assert first == tmp_path / "import-templates" and (first / "README.md").is_file()
    second = templates.save_import_templates(tmp_path)
    assert second == tmp_path / "import-templates-2"
    assert sorted(p.name for p in first.iterdir()) == sorted(p.name for p in second.iterdir())
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".import-templates-")]
    with pytest.raises(templates.TemplateError):
        templates.save_import_templates(tmp_path / "missing")


def test_the_window_saves_the_templates_without_a_project(qtbot, tmp_path: Path) -> None:
    w = MainWindow(QSettings(str(tmp_path / "ui.ini"), QSettings.Format.IniFormat), ThemeManager(), first_run=False)  # fmt: skip
    qtbot.addWidget(w)
    target = tmp_path / "out"
    target.mkdir()
    w.ask_folder = lambda title: str(target)
    assert w.act_import_templates.isEnabled()
    w.act_import_templates.trigger()
    QApplication.processEvents()
    assert (target / "import-templates" / "README.md").is_file()
    assert any(str(target / "import-templates") in m for m in w.toasts.messages)

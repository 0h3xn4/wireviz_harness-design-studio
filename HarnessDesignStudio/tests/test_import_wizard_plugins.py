# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""5.2.0, pull request 8, second part (design section 6.1): the importers of a plug-in in the import
wizard. A kind per importer of an enabled and trusted plug-in, under *From extensions*, with the
importer's `doc` as its summary; none while no plug-in is trusted, and the first page says where to
trust one; the importer's rows are the preview and its ops one step *Import with NAME*; a plug-in
that raises is reported in its words and nothing changes; no import record."""

from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from PySide6.QtWidgets import QLabel, QRadioButton  # noqa: E402

from harness_design_studio.cli.main import main  # noqa: E402
from harness_design_studio.core.commands import History  # noqa: E402
from harness_design_studio.core.io.loader import load_project  # noqa: E402
from harness_design_studio.core.io.saver import save_project  # noqa: E402
from harness_design_studio.gui import import_kinds, strings  # noqa: E402
from harness_design_studio.gui.controller import EditorController  # noqa: E402
from harness_design_studio.gui.import_wizard import ImportWizard  # noqa: E402
from tests.ext_helpers import generated  # noqa: E402
from tests.test_extensions_cli import IMPORTER  # noqa: E402
from tests.test_extensions_plugins import add_plugin, plugin_source  # noqa: E402
from tests.ux_rel import themed  # noqa: E402

KIND = "plugin:loop"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    f = tmp_path / "p"
    save_project(generated(tmp_path / "g"), f)
    add_plugin(f, plugin_source(kinds='["rule", "importer"]', body=IMPORTER))
    return f


def trusted(folder: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["trust", str(folder), "demo", "--yes"]) == 0
    capsys.readouterr()


def test_no_kind_while_the_plugin_is_not_trusted(qtbot, folder: Path) -> None:
    assert import_kinds.plugin_kinds(load_project(folder).project) == ()
    ctl = EditorController(drc_delay_ms=600_000)
    ctl.open_path(folder)
    w = ImportWizard(ctl, themed())
    qtbot.addWidget(w)
    note = w.file_page.findChild(QLabel, "import-no-plugin")
    assert note is not None and note.text() == strings.IMP_NO_PLUGIN
    assert KIND not in w.file_page.radios


def test_a_trusted_importer_is_a_kind_with_its_doc(
    qtbot, folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trusted(folder, capsys)
    kinds = import_kinds.plugin_kinds(load_project(folder).project)
    assert len(kinds) == 1
    kind = kinds[0]
    assert kind.key == KIND and kind.title == "loop" and "service loop" in kind.summary
    ctl = EditorController(drc_delay_ms=600_000)
    ctl.open_path(folder)
    w = ImportWizard(ctl, themed(), kind=KIND)
    qtbot.addWidget(w)
    assert (
        isinstance(w.file_page.radios[KIND], QRadioButton) and w.file_page.radios[KIND].isChecked()
    )
    assert w.file_page.findChild(QLabel, "import-from-extensions") is not None


def test_the_importer_plans_one_step_and_a_raising_importer_changes_nothing(
    folder: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trusted(folder, capsys)
    project = load_project(folder).project
    data = tmp_path / "loop.txt"
    data.write_text("0.25\n")
    source = import_kinds.read_source(KIND, data)
    plan = import_kinds.plan_import(project, source, import_kinds.default_options(KIND, source))
    assert plan.importable and plan.label == strings.IMP_PLUGIN_LABEL.format("loop")
    assert [r.item for r in plan.rows] == ["service loop 0.25 m"]
    assert "from loop.txt" in plan.notes and plan.record is None
    History(project).execute(plan.label, plan.ops)
    assert project.config["generation"].values["service_loop_m"] == 0.25
    data.write_text("not a number\n")
    bad = import_kinds.plan_import(project, import_kinds.read_source(KIND, data), import_kinds.Options())  # fmt: skip
    assert not bad.importable and "stopped: ValueError" in bad.problem and not bad.ops

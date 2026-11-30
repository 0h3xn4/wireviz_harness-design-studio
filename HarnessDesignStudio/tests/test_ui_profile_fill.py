# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
# mypy: disable-error-code="no-untyped-def,no-untyped-call"
"""5.2.0, pull request 5 (design part A): *Fill from a standard profile* in the Engineering values
window, on a copy of `first-steps`. The confirmation lists the eleven values of ECSS-Q-ST-30-11C
with their requirements; *Fill* is one step that Undo takes back and gives the files that
`config --apply-profile` gives; a value a person set is kept and listed; the button is off with
unsaved edits; a release that froze a file refuses it; nothing to fill says so."""

import shutil
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
pytestmark = pytest.mark.gui

from harness_design_studio.cli.main import main  # noqa: E402
from harness_design_studio.core import standard_profiles, templates  # noqa: E402
from harness_design_studio.core.errors import TransactionError  # noqa: E402
from harness_design_studio.core.io.loader import load_project  # noqa: E402
from harness_design_studio.gui import config_dialog, strings  # noqa: E402
from harness_design_studio.gui.config_dialog import ConfigValueDialog  # noqa: E402
from harness_design_studio.gui.controller import EditorController  # noqa: E402
from tests.ux_rel import themed  # noqa: E402

PROFILE = "ecss-q-st-30-11c"


def controller(folder: Path) -> EditorController:
    templates.create_project(folder, "first-steps")
    ctl = EditorController(drc_delay_ms=600_000)
    ctl.open_path(folder)
    return ctl


@pytest.fixture
def dlg(qtbot, tmp_path):
    d = ConfigValueDialog(controller(tmp_path / "fs"), themed())
    qtbot.addWidget(d)
    d.asked = []  # type: ignore[attr-defined]

    def yes(title: str, text: str) -> bool:
        d.asked.append((title, text))  # type: ignore[attr-defined]
        return True

    d.confirm = yes
    return d


def test_the_profiles_are_listed_by_their_titles(dlg) -> None:
    names = [dlg.profile.itemData(i) for i in range(dlg.profile.count())]
    assert names == list(standard_profiles.PROFILES)
    assert dlg.profile.itemText(0) == standard_profiles.TITLES[PROFILE]
    assert dlg.profile_fill.isEnabled()


def test_the_confirmation_lists_eleven_values_and_fill_is_one_undo_step(dlg) -> None:
    before = dlg.ctl.history.revision
    assert dlg.fill_from_profile()
    (title, text), *_ = dlg.asked
    assert standard_profiles.TITLES[PROFILE] in title
    assert strings.CONFIG_PROFILE_SETS.format(11) in text
    assert text.count(standard_profiles.Q) == 11
    assert "RF power share of the rating" + strings.CONFIG_PROFILE_HIDDEN in text
    assert "config/derating.json" in text and strings.CONFIG_PROFILE_REVIEW in text
    assert dlg.ctl.history.revision == before + 1
    assert dlg.ctl.history.next_undo_label == strings.CONFIG_PROFILE_STEP.format(PROFILE)
    values = dlg.ctl.project.config["derating"].values
    assert values["contact_current_factor"] == 0.5 and values["max_mating_cycles"] == 50
    assert dlg.fields[("derating", "contact_current_factor")].ev.value == 0.5  # read again
    dlg.ctl.undo()
    assert dlg.ctl.project.config["derating"].values.get("contact_current_factor") is None


def test_fill_gives_the_files_of_config_apply_profile(dlg, tmp_path) -> None:
    other = tmp_path / "cli"
    templates.create_project(other, "first-steps")
    # exit 1: values are still missing after the profile, as `config` says for any project
    assert main(["config", str(other), "--apply-profile", PROFILE]) in (0, 1)
    assert dlg.fill_from_profile()
    dlg.ctl.save()
    root = dlg.ctl.root
    assert root is not None
    for name in ("derating", "generation"):
        mine = load_project(root).project.config[name]
        theirs = load_project(other).project.config[name]
        assert (mine.values, mine.placeholder) == (theirs.values, theirs.placeholder), name


def test_a_value_a_person_set_is_kept_and_listed(dlg) -> None:
    row = dlg.fields[("derating", "contact_current_factor")]
    row.editor.setText("0.6")
    row.edited.emit()
    assert not dlg.profile_fill.isEnabled()  # unsaved edits first
    assert dlg.profile_fill.toolTip() == strings.CONFIG_PROFILE_UNSAVED
    assert not dlg.fill_from_profile()
    assert dlg.apply()
    dlg2 = ConfigValueDialog(dlg.ctl, themed())
    dlg2.confirm = lambda title, text: dlg2.__dict__.setdefault("text", text) is not None
    assert dlg2.fill_from_profile()
    text = dlg2.__dict__["text"]
    assert strings.CONFIG_PROFILE_KEEPS.format(1) in text
    assert "you set 0.6, the profile says 0.5" in text
    assert dlg2.ctl.project.config["derating"].values["contact_current_factor"] == 0.6
    dlg2.close()


def test_nothing_to_fill_says_so_and_makes_no_step(dlg) -> None:
    assert dlg.fill_from_profile()
    before = dlg.ctl.history.revision
    assert not dlg.fill_from_profile()
    assert dlg.profile_line.text() == strings.CONFIG_PROFILE_NOTHING
    assert dlg.ctl.history.revision == before


def test_no_is_no_and_a_frozen_file_refuses(dlg, monkeypatch) -> None:
    dlg.confirm = lambda title, text: False
    before = dlg.ctl.history.revision
    assert not dlg.fill_from_profile() and dlg.ctl.history.revision == before

    def frozen(project, ops):
        raise TransactionError("locked", ["Harness W001 is released; make a new version."])

    monkeypatch.setattr(config_dialog, "check_locks", frozen)
    dlg.confirm = lambda title, text: True
    assert not dlg.fill_from_profile()
    assert "make a new version" in dlg.profile_line.text()
    assert dlg.ctl.history.revision == before


def test_a_read_only_project_has_the_button_off(qtbot, tmp_path) -> None:
    ctl = controller(tmp_path / "ro")
    ctl.project.read_only = True
    d = ConfigValueDialog(ctl, themed())
    qtbot.addWidget(d)
    assert not d.profile_fill.isEnabled()
    assert d.profile_fill.toolTip() == strings.CONFIG_READ_ONLY
    shutil.rmtree(tmp_path / "ro", ignore_errors=True)

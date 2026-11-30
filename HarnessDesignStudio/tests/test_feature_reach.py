# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""REQ-REACH-01: the registry of features (`core/features.py`) and its guard (5.2.0 part G,
`docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md` section 9.2).

1. Every command of the parser is named by a feature (or in `NOT_FEATURES` with a reason).
2. Every `act-*` action of the main window is named by a feature or in `WINDOW_ACTIONS`.
3. Every setting, the three of the harness plans included, has a row `setting-FILE-KEY` on
   *Settings > All settings* (since pull request 3) and is taken by `settings --set` (since pull
   request 2). The registry says where else each is changed: the Engineering values window, a
   field of its own (`SETTING_FIELDS`, `PLAN_SETTINGS`), or only its row (`ROW_ONLY`).
4. Every entry, command, function, page and example a feature names exists.
5. Every feature has an entry in the app or a reason, and a command or a reason.
6. The table *Every feature and its example* of the manual page *Examples* is what
   `python -m tools.gen_feature_docs` writes.

A reason of a gap names the pull request of 5.2.0 that closes it; when the command or the field
arrives, a check here fails until the reason goes."""

from __future__ import annotations

import argparse
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from harness_design_studio import api
from harness_design_studio.cli.main import build_parser
from harness_design_studio.core import configcheck, features, settings, templates
from harness_design_studio.core.features import FEATURES

ROOT = Path(__file__).resolve().parents[1]
MANUAL = ROOT / "docs" / "user-manual"
GUI = ROOT / "src" / "harness_design_studio" / "gui"


def subcommands() -> dict[str, argparse.ArgumentParser]:
    parser = build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return dict(sub.choices)


def engineering_value_keys() -> set[str]:
    return {f"{n.file}.{n.key}" for n in (*configcheck.NEEDS, *configcheck.OPTIONAL_NEEDS)}


# ---------------------------------------------------------------- the registry alone (no Qt)


def test_the_registry_has_one_row_per_feature_with_a_title_and_a_page() -> None:
    ids = Counter(f.id for f in FEATURES)
    assert not [i for i, n in ids.items() if n > 1]
    titles = Counter(f.title for f in FEATURES)
    assert not [t for t, n in titles.items() if n > 1]
    assert len(FEATURES) >= 54  # the catalogue of 5.1.0 (section 3.1) and the rows of the audit
    for f in FEATURES:
        assert re.fullmatch(r"[a-z0-9-]+", f.id), f.id
        assert f.title and f.pages, f.id


def test_every_command_of_the_parser_is_named_by_a_feature() -> None:
    """Point 1: a new command fails here until a feature names it (or NOT_FEATURES says why)."""
    commands = set(subcommands())
    assert len(commands) >= 52
    unnamed = commands - features.named_commands() - set(features.NOT_FEATURES)
    assert not unnamed, f"name these commands in core/features.py: {sorted(unnamed)}"
    assert set(features.NOT_FEATURES) <= commands
    assert not set(features.NOT_FEATURES) & features.named_commands()
    assert all(features.NOT_FEATURES.values())


def test_every_command_a_feature_names_exists_with_its_options() -> None:
    """Point 4, the commands: `config --apply-profile` is the command `config` with that option."""
    sub = subcommands()
    for f in FEATURES:
        for command in f.commands:
            name, *options = command.split()
            assert name in sub, (f.id, command)
            known = {o for a in sub[name]._actions for o in a.option_strings}
            for option in options:
                assert option in known, (f.id, command)


def test_a_planned_command_is_not_there_yet() -> None:
    """When `waive`, `import-interfaces` or `import-connections` arrives, its pull request names it
    in its feature and deletes the reason and the line of `PLANNED_COMMANDS`."""
    sub = subcommands()
    for name, pr in features.PLANNED_COMMANDS.items():
        assert name not in sub, f"{name} exists: name it in its feature, drop the reason of PR {pr}"
        waiting = [f.id for f in FEATURES if f"`{name}" in f.no_command and pr in f.gaps]
        assert waiting, f"no feature waits for {name}"


def test_every_function_a_feature_names_is_in_the_scripting_interface() -> None:
    for f in FEATURES:
        for name in f.api:
            assert name in api.__all__, (f.id, name)


def test_every_page_and_example_a_feature_names_exists() -> None:
    names = {t.name for t in templates.TEMPLATES}
    for f in FEATURES:
        for page in f.pages:
            assert (MANUAL / page).is_file(), (f.id, page)
        assert set(f.templates) <= names, (f.id, sorted(set(f.templates) - names))
        # the column *Example* names the same examples as `templates`
        shown = set(re.findall(r"`([\w-]+)`", f.example)) & names
        assert shown == set(f.templates), (f.id, sorted(shown ^ set(f.templates)))
        assert (
            f.templates
            or f.example in ("", "every example")
            or f.example.startswith("every example;")
        ), f.id


def test_every_feature_has_an_entry_or_a_reason_and_a_command_or_a_reason() -> None:
    """Point 5."""
    for f in FEATURES:
        assert f.editor or f.no_editor, f"{f.id}: no entry in the app and no reason"
        assert f.commands or f.no_command, f"{f.id}: no command and no reason"
        assert not f.app or f.editor, f"{f.id}: words for entries it does not name"
        for entry in f.editor:
            assert re.fullmatch(r"act-[a-z0-9-]+|(widget|string|setting):[\w.-]+", entry), entry


def test_every_reason_is_sentences_and_a_gap_names_a_pull_request_of_5_2_0() -> None:
    for reason in features.reasons():
        assert reason[0].isupper() or reason[0].isdigit() or reason[0] in "`*", reason
        assert reason.endswith("."), reason
        assert "|" not in reason and "\n" not in reason, reason
        for pr in features.planned_in(reason):
            assert pr in features.PULL_REQUESTS, reason
        # the form of `later` and nothing else that looks like it
        assert reason.count("pull request") == len(features.planned_in(reason)), reason
    with pytest.raises(ValueError):
        features.later(11, "The preparation closes nothing.")


def test_the_open_gaps_name_the_later_pull_requests_of_5_2_0() -> None:
    """Pull request 1 left gaps for pull requests 2 to 8 and 10; each later one deletes its own
    reasons (pull request 2 did), and the preparation of 5.2.0 expects none (`open_gaps() == {}`)."""
    gaps = features.open_gaps()
    assert set(gaps) <= set(features.PULL_REQUESTS)
    assert 5 not in gaps  # Fill… in the Engineering values window
    assert 6 not in gaps  # `waive` and *Take back…*
    assert 8 not in gaps  # the import wizard: build data, the plug-in importers, the templates
    assert 4 not in gaps  # the release rules, the parts library and the run record have fields
    assert 3 not in gaps  # every setting has a row on *Settings > All settings*
    assert 2 not in gaps  # the settings of the harness plans: `settings --set` takes them
    assert features.feature("waiver") is not None and features.feature("nothing") is None


def test_every_setting_is_an_engineering_value_has_a_field_of_its_own_or_only_its_row() -> None:
    """Point 3, the registry: each of the settings is an engineering value (a field of the
    Engineering values window), has a field of its own (`SETTING_FIELDS`), or has only its row on
    *All settings* (`ROW_ONLY`), never two of these; *All settings* links the first two to their
    place (`gui.all_settings.place_of`)."""
    every = {f"{s.file}.{s.key}" for s in settings.SETTINGS}
    values, own, row_only = (
        engineering_value_keys(),
        set(features.SETTING_FIELDS),
        set(features.ROW_ONLY),
    )
    assert len(features.ROW_ONLY) == len(row_only)
    assert values <= every and own <= every and row_only <= every, sorted(
        (values | own | row_only) - every
    )
    assert not (values & own) and not (values & row_only) and not (own & row_only)
    assert values | own | row_only == every, sorted(every - values - own - row_only)
    # 78 in all (design, 2.2); pull request 4 gave five of the 42 a field in Settings > Project
    assert (len(values), len(own), len(row_only)) == (29, 12, 37)


def test_every_setting_and_the_harness_plans_are_taken_by_settings_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Point 3, the command half (REQ-REACH-03, pull request 2): `settings --set` takes every key of
    `SETTINGS` and of `PLAN_SETTINGS`; the fields of the harness plans that the registry names are
    exactly those keys, and no reason waits for a command of a setting any more."""
    from harness_design_studio.cli.main import main

    assert set(features.PLAN_SETTINGS) == {s.id for s in settings.PLAN_SETTINGS}
    folder = tmp_path / "p"
    api.create_project(folder, template="first-steps")
    capsys.readouterr()
    for s in (*settings.SETTINGS, *settings.PLAN_SETTINGS):
        assert settings.any_setting(s.file, s.key) is s
        assert main(["settings", str(folder), "--unset", s.id]) == 0, s.id
    assert 2 not in features.open_gaps()
    assert not any(2 in features.planned_in(r) for r in features.reasons())


def test_every_string_entry_is_a_text_that_the_app_uses() -> None:
    """A `string:NAME` entry (a context menu, a button of a card, a tab) is a text of
    `gui/strings.py` that the code of the app uses; the guard cannot open every state."""
    code = "\n".join(
        p.read_text(encoding="utf-8") for p in sorted(GUI.rglob("*.py")) if p.name != "strings.py"
    )
    strings_py = (GUI / "strings.py").read_text(encoding="utf-8")
    for f in FEATURES:
        for entry in f.editor:
            if entry.startswith("string:"):
                name = entry.removeprefix("string:")
                assert re.search(rf"^{name} = ", strings_py, re.M), (f.id, name)
                assert re.search(rf"\bstrings\.{name}\b", code), (f.id, name)


def test_the_window_actions_are_in_one_group_each_with_a_reason() -> None:
    groups = [names for _, names in features.WINDOW_ACTIONS.values()]
    flat = [n for names in groups for n in names]
    assert len(flat) == len(set(flat))
    assert not set(flat) & features.named_actions(), sorted(set(flat) & features.named_actions())
    assert all(reason for reason, _ in features.WINDOW_ACTIONS.values())
    assert set(features.window_actions()) == set(flat)


# ---------------------------------------------------------------- the real window (Qt, offscreen)


@pytest.fixture(scope="module")
def app_names(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict[str, Any]]:
    """Open a copy of `overrides-and-deviations` in the main window, and the windows a feature
    names widgets of (the Engineering values window, the import wizard, the Export window); give
    the object names of the actions and of the widgets, and the menu path of each action."""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QObject
    from PySide6.QtGui import QAction
    from PySide6.QtWidgets import QApplication

    from harness_design_studio.gui import roles
    from harness_design_studio.gui.config_dialog import ConfigValueDialog
    from harness_design_studio.gui.export_dialog import ExportDialog
    from harness_design_studio.gui.import_wizard import ImportWizard
    from tests.gui_helpers import hold_drc, make_window
    from tools.gen_feature_docs import menu_paths

    tmp = tmp_path_factory.mktemp("reach")
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(roles, "FIRST_RUN_ROLE", "electrical")
        mp.setenv("HARNESS_DESIGN_STUDIO_CONFIG_DIR", str(tmp / "config"))
        folder = tmp / "project"
        api.create_project(folder, template="overrides-and-deviations")
        win = make_window(tmp)
        assert win.open_project(folder)
        hold_drc(win)
        QApplication.processEvents()
        values = ConfigValueDialog(win.ctl, win.theme)
        wizard = ImportWizard(win.ctl, win.theme, pick_file=lambda k, f: None)
        export = ExportDialog(win.ctl, win.theme, worker_factory=win.export_worker_factory)
        places = (win, values, wizard, export)
        widgets = {o.objectName() for p in places for o in p.findChildren(QObject)}
        widgets |= {p.objectName() for p in places}
        names = {
            "actions": {
                a.objectName()
                for a in win.findChildren(QAction)
                if a.objectName().startswith("act-")
            },
            "widgets": {w for w in widgets if w},
            "values": {o.objectName() for o in values.findChildren(QObject)},
            "paths": menu_paths(win),
        }
        yield names
        for p in (values, wizard, export, win):
            p.close()
        win.ctl.release()
        for p in (values, wizard, export, win):
            p.deleteLater()
        QApplication.processEvents()


@pytest.mark.gui
def test_every_action_of_the_window_is_named_by_a_feature_or_a_window_group(
    app_names: dict[str, Any],
) -> None:
    """Point 2: a new menu entry fails here until a feature names it (or a group of
    `WINDOW_ACTIONS` takes it, with its reason)."""
    actions = app_names["actions"]
    assert len(actions) >= 117
    unnamed = actions - features.named_actions() - set(features.window_actions())
    assert not unnamed, f"name these actions in core/features.py: {sorted(unnamed)}"
    gone = set(features.window_actions()) - actions
    assert not gone, f"WINDOW_ACTIONS names actions that are not there: {sorted(gone)}"
    # every action a feature or a group names is in a menu, so the page can give its path
    assert not (features.named_actions() - set(app_names["paths"])) - {"act-dark", "act-select"}


@pytest.mark.gui
def test_every_entry_a_feature_names_exists_in_the_app(app_names: dict[str, Any]) -> None:
    """Point 4, the entries: every action, every widget and every row of *All settings*."""
    for f in FEATURES:
        for entry in f.editor:
            if entry.startswith("act-"):
                assert entry in app_names["actions"], (f.id, entry)
            elif entry.startswith("widget:"):
                assert entry.removeprefix("widget:") in app_names["widgets"], (f.id, entry)
            elif entry.startswith("setting:"):
                file, _, key = entry.removeprefix("setting:").partition(".")
                assert f"setting-{file}-{key}" in app_names["widgets"], (f.id, entry)


@pytest.mark.gui
def test_every_setting_has_a_row_and_its_other_field_exists_in_the_app(
    app_names: dict[str, Any],
) -> None:
    """Point 3, the app half (REQ-REACH-03): every setting has a row `setting-FILE-KEY` on
    *Settings > All settings*; the Engineering values window has a field per engineering value,
    and each field of `SETTING_FIELDS` and `PLAN_SETTINGS` is there."""
    from harness_design_studio.gui.all_settings import place_of

    for s in (*settings.SETTINGS, *settings.PLAN_SETTINGS):
        assert f"setting-{s.file}-{s.key}" in app_names["widgets"], s.id
        assert bool(place_of(s)) == (s.id not in features.ROW_ONLY), s.id
    for key in sorted(engineering_value_keys()):
        file, _, name = key.partition(".")
        assert f"value-{file}-{name}" in app_names["values"], key
    for key, entry in {**features.SETTING_FIELDS, **features.PLAN_SETTINGS}.items():
        if entry.startswith("act-"):
            assert entry in app_names["actions"], key
        else:
            assert entry.removeprefix("widget:") in app_names["widgets"], key


@pytest.mark.gui
def test_the_examples_page_is_what_the_registry_writes(app_names: dict[str, Any]) -> None:
    """Point 6: the table of the page *Examples* with the columns *In the app* and *On the command
    line*, as `python -m tools.gen_feature_docs` writes it."""
    from tools.gen_feature_docs import TARGET, render_page, table_rows

    current = TARGET.read_text(encoding="utf-8")
    assert render_page(current, app_names["paths"]) == current, (
        "run: python -m tools.gen_feature_docs"
    )
    rows = table_rows(current)
    assert len(rows) == len(FEATURES)
    for f, row in zip(FEATURES, rows, strict=True):
        assert row[0] == f.title
        for entry in f.editor:
            if entry.startswith("act-"):
                assert app_names["paths"][entry] in row[3], (f.id, entry)

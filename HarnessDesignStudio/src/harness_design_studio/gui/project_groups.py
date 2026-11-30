# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Two groups of *Settings > Project* (5.2.0, pull request 4; `docs/ait/DESIGN_5.2_EVERY_FEATURE_
REACHABLE.md` sections 6.2 and 6.3).

- **Release rules**: *Different people in a release* (`naming.release_distinct_roles`), *Release
  needs complete as-built records* (`naming.release_requires_asbuilt`) with the two tolerances of
  the as-built report (`generation.asbuilt_cut_tolerance_mm`, `asbuilt_strip_tolerance_mm`), and
  the words for the two ends of a line (`naming.signal_counterparts`) with the two buttons that
  `config --counterparts default|none` has. Each change goes through `set_setting`, the window's
  call of `configcheck.plan_set_value` (which sends the roles and the words to their own planners),
  as one undo step; a refused value shows the planner's words under the group.
- **Parts library**: the name, version, source and date of the library, saved together through
  `set_library` (the window's call of `library_import.library_ops`, what `library DIR
  --library-name ...` sets).

The rows of these settings on *Settings > All settings* link here.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from harness_design_studio.core.model import Project
from harness_design_studio.gui import strings
from harness_design_studio.gui.all_settings import SettingState
from harness_design_studio.gui.theme import ThemeManager

DISTINCT = "naming.release_distinct_roles"
ASBUILT = "naming.release_requires_asbuilt"
CUT = "generation.asbuilt_cut_tolerance_mm"
STRIP = "generation.asbuilt_strip_tolerance_mm"
COUNTERPARTS = "naming.signal_counterparts"
RELEASE_RULE_KEYS = (DISTINCT, ASBUILT, CUT, STRIP, COUNTERPARTS)

SetSetting = Callable[[str, str, object], str | None]


def _muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setProperty("muted", True)
    return label


def _error() -> QLabel:
    label = QLabel()
    label.setWordWrap(True)
    label.setProperty("error", True)
    label.setVisible(False)
    return label


class ReleaseRulesGroup(QWidget):
    def __init__(self, theme: ThemeManager, *, set_setting: SetSetting) -> None:
        super().__init__()
        self.setObjectName("settings-release-rules")
        self._set = set_setting
        self._shown: dict[str, str] = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.space(8))
        title = QLabel(strings.SETTINGS_RELEASE_RULES)
        title.setProperty("heading", True)
        lay.addWidget(title)
        lay.addWidget(_muted(strings.SETTINGS_RELEASE_RULES_TEXT))
        self.distinct = self._box(strings.SETTINGS_DISTINCT_BOX, strings.SETTINGS_DISTINCT_TIP, "settings-distinct-roles")  # fmt: skip
        self.distinct.clicked.connect(lambda on: self._apply(DISTINCT, True if on else None))
        lay.addWidget(self.distinct)
        self.asbuilt = self._box(strings.SETTINGS_ASBUILT_BOX, strings.SETTINGS_ASBUILT_TIP, "settings-asbuilt-gate")  # fmt: skip
        self.asbuilt.clicked.connect(lambda on: self._apply(ASBUILT, True if on else None))
        lay.addWidget(self.asbuilt)
        form = QFormLayout()
        form.setContentsMargins(theme.space(24), 0, 0, 0)
        self.cut = self._line(strings.SETTINGS_CUT_TOLERANCE, "settings-cut-tolerance", CUT)
        self.strip = self._line(strings.SETTINGS_STRIP_TOLERANCE, "settings-strip-tolerance", STRIP)
        for text, edit in ((strings.SETTINGS_CUT_TOLERANCE, self.cut), (strings.SETTINGS_STRIP_TOLERANCE, self.strip)):  # fmt: skip
            edit.setPlaceholderText(strings.SETTINGS_TOLERANCE_NONE)
            edit.setToolTip(strings.SETTINGS_TOLERANCE_TIP)
            form.addRow(text, edit)
        lay.addLayout(form)
        words = QLabel(strings.SETTINGS_COUNTERPARTS)
        lay.addWidget(words)
        self.counterparts = self._line(strings.SETTINGS_COUNTERPARTS, "settings-counterparts", COUNTERPARTS)  # fmt: skip
        self.counterparts.setToolTip(strings.SETTINGS_COUNTERPARTS_TIP)
        self.counterparts.setPlaceholderText(strings.SETTINGS_COUNTERPARTS_TOOL)
        lay.addWidget(self.counterparts)
        row = QHBoxLayout()
        self.counterparts_default = QPushButton(strings.SETTINGS_COUNTERPARTS_DEFAULT)
        self.counterparts_default.setObjectName("settings-counterparts-default")
        self.counterparts_default.setToolTip(strings.SETTINGS_COUNTERPARTS_DEFAULT_TIP)
        self.counterparts_default.clicked.connect(lambda: self._apply(COUNTERPARTS, None))
        self.counterparts_none = QPushButton(strings.SETTINGS_COUNTERPARTS_NONE)
        self.counterparts_none.setObjectName("settings-counterparts-none")
        self.counterparts_none.setToolTip(strings.SETTINGS_COUNTERPARTS_NONE_TIP)
        self.counterparts_none.clicked.connect(lambda: self._apply(COUNTERPARTS, "none"))
        row.addWidget(self.counterparts_default)
        row.addWidget(self.counterparts_none)
        row.addStretch(1)
        lay.addLayout(row)
        self.about = _muted("")
        self.about.setObjectName("settings-release-rules-about")
        lay.addWidget(self.about)
        self.error = _error()
        self.error.setObjectName("settings-release-rules-error")
        lay.addWidget(self.error)

    @staticmethod
    def _box(text: str, tip: str, name: str) -> QCheckBox:
        box = QCheckBox(text)
        box.setObjectName(name)
        box.setAccessibleName(text)
        box.setToolTip(tip)
        return box

    def _line(self, text: str, name: str, key: str) -> QLineEdit:
        edit = QLineEdit()
        edit.setObjectName(name)
        edit.setAccessibleName(text)
        edit.editingFinished.connect(lambda: self._edited(key, edit))
        return edit

    def _edited(self, key: str, edit: QLineEdit) -> None:
        if edit.text() != self._shown.get(key, ""):
            self._apply(key, edit.text())

    def _apply(self, setting_id: str, value: object) -> None:
        file, _, key = setting_id.partition(".")
        error = self._set(file, key, value)
        self.error.setText(error or "")
        self.error.setVisible(bool(error))

    def show_states(self, states: dict[str, SettingState]) -> None:
        """Show the rules in force; the reason a value cannot change goes under the group."""
        whys = []
        for key, box in ((DISTINCT, self.distinct), (ASBUILT, self.asbuilt)):
            state = states[key]
            box.blockSignals(True)
            box.setChecked(state.value is True)
            box.blockSignals(False)
            box.setEnabled(not state.locked)
            whys.append(state.locked)
        for key, edit in ((CUT, self.cut), (STRIP, self.strip), (COUNTERPARTS, self.counterparts)):
            state = states[key]
            if not self.error.isVisible() or edit.text() == self._shown.get(key, ""):
                edit.blockSignals(True)
                edit.setText(state.text)
                edit.blockSignals(False)
            self._shown[key] = state.text
            edit.setEnabled(not state.locked)
            whys.append(state.locked)
        locked = states[COUNTERPARTS].locked
        self.counterparts_default.setEnabled(not locked and states[COUNTERPARTS].value is not None)
        self.counterparts_none.setEnabled(not locked and states[COUNTERPARTS].value != [])
        self.about.setText(" ".join(dict.fromkeys(w for w in whys if w)))


class PartsLibraryGroup(QWidget):
    def __init__(
        self,
        theme: ThemeManager,
        *,
        set_library: Callable[[str, str, str, str], str | None],
    ) -> None:
        super().__init__()
        self.setObjectName("settings-parts-library")
        self._set = set_library
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.space(8))
        title = QLabel(strings.SETTINGS_PARTS_LIBRARY)
        title.setProperty("heading", True)
        lay.addWidget(title)
        lay.addWidget(_muted(strings.SETTINGS_PARTS_LIBRARY_TEXT))
        form = QFormLayout()
        self.fields: dict[str, QLineEdit] = {}
        for key, text in (
            ("name", strings.SETTINGS_LIBRARY_NAME),
            ("version", strings.SETTINGS_LIBRARY_VERSION),
            ("source", strings.SETTINGS_LIBRARY_SOURCE),
            ("date", strings.SETTINGS_LIBRARY_DATE),
        ):
            edit = QLineEdit()
            edit.setObjectName(f"settings-library-{key}")
            edit.setAccessibleName(text)
            edit.textEdited.connect(lambda _t: self._edited())
            form.addRow(text, edit)
            self.fields[key] = edit
        lay.addLayout(form)
        self.save = QPushButton(strings.SETTINGS_LIBRARY_SAVE)
        self.save.setObjectName("settings-library-save")
        self.save.setToolTip(strings.SETTINGS_LIBRARY_SAVE_TIP)
        self.save.clicked.connect(self._save)
        lay.addWidget(self.save, 0)
        self.about = _muted("")
        self.about.setObjectName("settings-library-about")
        lay.addWidget(self.about)
        self.error = _error()
        self.error.setObjectName("settings-library-error")
        lay.addWidget(self.error)
        self._saved: dict[str, str] = {}
        self._why_not = ""

    def _edited(self) -> None:
        changed = any(e.text() != self._saved.get(k, "") for k, e in self.fields.items())
        self.save.setEnabled(changed and not self._why_not)

    def _save(self) -> None:
        f = {k: e.text().strip() for k, e in self.fields.items()}
        error = self._set(f["name"], f["version"], f["source"], f["date"])
        self.error.setText(error or "")
        self.error.setVisible(bool(error))

    def show_library(self, project: Project, why_not: str = "") -> None:
        """Show the details of the library in force; the fields a person changed and did not save
        are filled again only when the saved details changed (an undo, Save, another project)."""
        info = project.library_info
        saved = {
            "name": info.name or "",
            "version": info.version or "",
            "source": info.source or "",
            "date": info.date or "",
        }
        if saved != self._saved:
            self._saved = saved
            for key, edit in self.fields.items():
                edit.setText(saved[key])
            self.error.setVisible(False)
        self._why_not = why_not
        for edit in self.fields.values():
            edit.setEnabled(not why_not)
        self.about.setText(why_not)
        self._edited()

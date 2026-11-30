# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""*Settings > All settings* (5.2.0, pull request 3; `docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md`
section 4.3; REQ-REACH-03): one row for every setting, made from the registry (`core.settings`),
so a setting added to `SETTINGS` gets a row without a change here.

    states = setting_states(project, read_only=False)     # no Qt: what each row shows
    section = AllSettingsSection(theme, set_value=..., open_place=...)
    section.show_states(states)

A row shows the label and unit, an editor for the value, where the value comes from, the range
under it and *what it does* as the tooltip. The window applies a value through
`configcheck.plan_set_value` (one undo step) and gives back the planner's words when it refuses
them; they stay under the field and nothing is applied. *Reset* takes the key out. The 41 settings
that have a place of their own (the engineering values, eleven of Settings > Project, the wire
colours) and the three of the harness plans show their value and a link to that place: they are
not edited twice (owner answer G1). A value that a release froze has its editor off, with the
reason under it. Each row is `setting-<file>-<key>`.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from harness_design_studio.core import configcheck, settings
from harness_design_studio.core.model import Project
from harness_design_studio.gui import strings
from harness_design_studio.gui.theme import ThemeManager

# The settings of Settings > Project (with its group Release rules) and of the wire colours:
# they have fields of their own.
PROJECT_KEYS = frozenset(
    {
        "segmentation.mode",
        "model.label_format",
        "model.length_reference",
        "naming.review_checklist",
        "naming.far_device_names",
        "naming.signal_map",
        # the group Release rules (5.2.0, pull request 4; design section 6.2)
        "naming.release_distinct_roles",
        "naming.release_requires_asbuilt",
        "naming.signal_counterparts",
        "generation.asbuilt_cut_tolerance_mm",
        "generation.asbuilt_strip_tolerance_mm",
    }
)
WIRE_COLOURS_KEY = "generation.wire_colour_by_signal"


def place_of(s: settings.Setting) -> str:
    """Where a setting is changed, if not on this page: "values" (the Engineering values window),
    "project" (Settings > Project), "wire_colours" (Edit > Wire colours…), "harness_plan"
    (Settings > Harness plan); "" when its row edits it."""
    if s.file == settings.PLAN_FILE:
        return "harness_plan"
    if s.id in PROJECT_KEYS:
        return "project"
    if s.id == WIRE_COLOURS_KEY:
        return "wire_colours"
    if (s.file, s.key) in configcheck.FIELD_INFO and configcheck.need_for(s.file, s.key):
        return "values"
    return ""


@dataclass(frozen=True)
class SettingState:
    """What one row shows. No Qt."""

    setting: settings.Setting
    value: object  # as stored; None: not set in the project
    origin: str  # "project", "default" or "unset"
    placeholder: bool  # the file that holds it is still marked as not reviewed
    shown: str  # the value in force as text for a person
    text: str  # the text of the editor (the stored value, in a form the planner reads back)
    place: str  # see `place_of`
    locked: str  # why it cannot change now ("" when it can)


def setting_states(project: Project, *, read_only: bool) -> list[SettingState]:
    """Every setting of `SETTINGS` and then of `PLAN_SETTINGS`, in the order of the registry."""
    from harness_design_studio.core.vcs.lockview import field_lock_reason, locked_objects

    locked = locked_objects(project)
    out: list[SettingState] = []
    for row in [*settings.rows(project), *settings.plan_rows(project)]:
        s = row.setting
        cfg = project.config.get(s.file)
        stored = cfg.values.get(s.key) if cfg is not None else None
        why = (
            strings.WHY_READ_ONLY
            if read_only
            else field_lock_reason(project, "config", s.file, s.key, locked) or ""
        )
        out.append(
            SettingState(
                s, stored, row.origin, row.placeholder, row.display,
                settings.edit_text(s, stored), place_of(s), why,
            )
        )  # fmt: skip
    return out


def origin_text(state: SettingState) -> str:
    if state.origin == "project":
        return (
            strings.ALL_SETTINGS_ORIGIN_PLACEHOLDER
            if state.placeholder
            else strings.ALL_SETTINGS_ORIGIN_PROJECT
        )
    if state.origin == "default":
        return strings.ALL_SETTINGS_ORIGIN_DEFAULT
    return strings.ALL_SETTINGS_ORIGIN_UNSET.format(state.setting.used_by)


def _muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setProperty("muted", True)
    return label


class SettingRow(QWidget):
    """One setting: label, editor (or the value and a link), *Reset*, where it comes from, the
    range and an error line."""

    def __init__(
        self,
        theme: ThemeManager,
        s: settings.Setting,
        place: str,
        set_value: Callable[[str, str, object], str | None],
        open_place: Callable[[str, str, str], None],
    ) -> None:
        super().__init__()
        self.setting = s
        self.place = place
        self._set_value = set_value
        self._shown_text = ""
        self.setObjectName(f"setting-{s.file}-{s.key}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, theme.space(8))
        lay.setSpacing(theme.space(4))
        title = s.label + (f" ({s.unit})" if s.unit else "")
        self.title = QLabel(f"{title}   {s.key}")
        self.title.setWordWrap(True)
        self.title.setProperty("heading", True)
        tip = strings.ALL_SETTINGS_TIP.format(what=s.what, used_by=s.used_by)
        self.title.setToolTip(tip)
        lay.addWidget(self.title)
        line = QHBoxLayout()
        line.setSpacing(theme.space(8))
        self.edit: QLineEdit | None = None
        self.combo: QComboBox | None = None
        self.value_label: QLabel | None = None
        self.link: QPushButton | None = None
        self.reset: QPushButton | None = None
        if place:
            self.value_label = QLabel()
            self.value_label.setObjectName(f"setting-{s.file}-{s.key}-value")
            self.value_label.setWordWrap(True)
            self.value_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            line.addWidget(self.value_label, 1)
            self.link = QPushButton(strings.ALL_SETTINGS_PLACE[place])
            self.link.setObjectName(f"setting-{s.file}-{s.key}-link")
            self.link.setToolTip(strings.ALL_SETTINGS_PLACE_TIP)
            self.link.clicked.connect(lambda: open_place(place, s.file, s.key))
            line.addWidget(self.link)
        else:
            if s.kind in ("choice", "flag"):
                self.combo = QComboBox()
                self.combo.setObjectName(f"setting-{s.file}-{s.key}-edit")
                self.combo.setAccessibleName(s.label)
                self.combo.setToolTip(tip)
                default = (
                    strings.ALL_SETTINGS_DEFAULT_CHOICE.format(settings.display(s.default))
                    if s.default is not None
                    else strings.ALL_SETTINGS_DEFAULT_NONE
                )
                self.combo.addItem(default, None)
                if s.kind == "flag":
                    self.combo.addItem(strings.ALL_SETTINGS_YES, True)
                    self.combo.addItem(strings.ALL_SETTINGS_NO, False)
                else:
                    for c in s.choices:
                        self.combo.addItem(c, c)
                self.combo.currentIndexChanged.connect(self._picked)
                line.addWidget(self.combo, 1)
            else:
                self.edit = QLineEdit()
                self.edit.setObjectName(f"setting-{s.file}-{s.key}-edit")
                self.edit.setAccessibleName(s.label)
                self.edit.setToolTip(tip)
                self.edit.setClearButtonEnabled(False)
                self.edit.editingFinished.connect(self._edited)
                line.addWidget(self.edit, 1)
            self.reset = QPushButton(strings.ALL_SETTINGS_RESET)
            self.reset.setObjectName(f"setting-{s.file}-{s.key}-reset")
            self.reset.setToolTip(strings.ALL_SETTINGS_RESET_TIP)
            self.reset.clicked.connect(lambda: self._apply(None))
            line.addWidget(self.reset)
        lay.addLayout(line)
        self.origin = _muted("")
        self.origin.setObjectName(f"setting-{s.file}-{s.key}-origin")
        lay.addWidget(self.origin)
        self.range = _muted(strings.ALL_SETTINGS_RANGE.format(s.range))
        lay.addWidget(self.range)
        self.error = QLabel()
        self.error.setObjectName(f"setting-{s.file}-{s.key}-error")
        self.error.setWordWrap(True)
        self.error.setProperty("error", True)
        self.error.setVisible(False)
        lay.addWidget(self.error)
        self.search = f"{s.label} {s.id} {s.key}".casefold()

    def show_state(self, state: SettingState) -> None:
        """Show the value in force; the text a person typed and that was refused stays."""
        why = state.locked
        if self.value_label is not None:
            self.value_label.setText(state.shown)
        if self.edit is not None:
            if not self.error.isVisible() or self.edit.text() == self._shown_text:
                self.edit.blockSignals(True)
                self.edit.setText(state.text)
                self.edit.blockSignals(False)
            self._shown_text = state.text
            self.edit.setPlaceholderText(state.shown if state.value is None else "")
            self.edit.setEnabled(not why)
        if self.combo is not None:
            i = self.combo.findData(state.value) if state.value is not None else 0
            if i < 0:  # a value of a newer version: shown, never written back by this page
                self.combo.blockSignals(True)
                self.combo.addItem(str(state.value), state.value)
                self.combo.blockSignals(False)
                i = self.combo.count() - 1
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(i)
            self.combo.blockSignals(False)
            self.combo.setEnabled(not why)
        if self.reset is not None:
            self.reset.setEnabled(not why and state.value is not None)
        self.origin.setText(" ".join(t for t in (origin_text(state), why) if t))

    def _edited(self) -> None:
        if self.edit is not None and self.edit.text() != self._shown_text:
            self._apply(self.edit.text())

    def _picked(self, _index: int) -> None:
        if self.combo is not None:
            self._apply(self.combo.currentData())

    def _apply(self, value: object) -> None:
        error = self._set_value(self.setting.file, self.setting.key, value)
        self.error.setText(error or "")
        self.error.setVisible(bool(error))


class AllSettingsSection(QWidget):
    """The rows of every setting, grouped under a heading per file, and a filter above them."""

    def __init__(
        self,
        theme: ThemeManager,
        *,
        set_value: Callable[[str, str, object], str | None],
        open_place: Callable[[str, str, str], None],
    ) -> None:
        super().__init__()
        self.setObjectName("settings-all")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(theme.space(8))
        lay.addWidget(_muted(strings.ALL_SETTINGS_TEXT))
        self.filter = QLineEdit()
        self.filter.setObjectName("settings-all-filter")
        self.filter.setPlaceholderText(strings.ALL_SETTINGS_FILTER)
        self.filter.setAccessibleName(strings.ALL_SETTINGS_FILTER)
        self.filter.setToolTip(strings.ALL_SETTINGS_FILTER_TIP)
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self.apply_filter)
        lay.addWidget(self.filter)
        self.none = _muted("")
        self.none.setObjectName("settings-all-none")
        self.none.setVisible(False)
        lay.addWidget(self.none)
        self.rows: dict[str, SettingRow] = {}
        self.headings: dict[str, list[QWidget]] = {}
        current = ""
        for s in (*settings.SETTINGS, *settings.PLAN_SETTINGS):
            if s.file != current:
                current = s.file
                heading = QLabel(
                    strings.ALL_SETTINGS_PLAN_FILE
                    if s.file == settings.PLAN_FILE
                    else strings.ALL_SETTINGS_FILE.format(s.file)
                )
                heading.setObjectName(f"settings-all-file-{s.file}")
                heading.setProperty("heading", True)
                group = [heading]
                lay.addWidget(heading)
                if s.file == "naming":
                    note = _muted(strings.ALL_SETTINGS_NAMING_NOTE)
                    group.append(note)
                    lay.addWidget(note)
                self.headings.setdefault(s.file, []).extend(group)
            row = SettingRow(theme, s, place_of(s), set_value, open_place)
            self.rows[s.id] = row
            lay.addWidget(row)

    def show_states(self, states: list[SettingState]) -> None:
        for state in states:
            row = self.rows.get(state.setting.id)
            if row is not None:
                row.show_state(state)

    def apply_filter(self, text: str = "") -> None:
        """Show the rows whose label or key holds `text`, and the headings of their files."""
        words = text.strip().casefold()
        seen: set[str] = set()
        for row in self.rows.values():
            hit = not words or words in row.search
            row.setVisible(hit)
            if hit:
                seen.add(row.setting.file)
        for file, widgets in self.headings.items():
            for w in widgets:
                w.setVisible(file in seen)
        self.none.setText(strings.ALL_SETTINGS_FILTER_NONE.format(text.strip()))
        self.none.setVisible(bool(words) and not seen)

    def focus_setting(self, setting_id: str) -> QWidget | None:
        """The row of a setting, made visible (the filter is cleared when it hides the row)."""
        row = self.rows.get(setting_id)
        if row is None:
            return None
        if not row.isVisibleTo(self):
            self.filter.clear()
        target = row.edit or row.combo or row.link
        if target is not None:
            target.setFocus()
        return row

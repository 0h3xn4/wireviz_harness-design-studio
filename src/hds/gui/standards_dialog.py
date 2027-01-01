# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Team standards (Design > Team standards…): save the config folder of the project as a standard
of the team, or start a config folder from one (`hds.standards`).

The window lists the standards of the standards folder (a shared drive or a Git working copy of
the team; chosen once with **Change folder…** and kept in the settings, else `HDS_STANDARDS` or
the user's settings folder). **Save this config as standard…** asks for a name, a version and a
text, and saves the team-wide files of the config folder (a standard of the same name is replaced
only after a question). **Apply to this config…** shows what it will write first: new files are
added; a file that the project has and that differs stays, unless the person also chooses to
replace those (each keeps its `.bak`). Without a config folder, Apply asks for the folder (a new
project starts from the standard)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds import standards as st
from hds.gui import recent
from hds.gui import strings as S
from hds.gui.a11y import name_controls, refill_rows
from hds.gui.dialogs import (
    Dialog,
    EmptyNote,
    MessageBox,
    _button_row,
    fit_placeholders,
    note_label,
)

SETTINGS_KEY = "standards_folder"
COLUMNS = S.STD_COLUMNS


def standards_folder() -> Path:
    """The standards folder of the settings, else `hds.standards.default_folder`."""
    value = recent.settings().value(SETTINGS_KEY, "")
    return Path(value) if isinstance(value, str) and value else st.default_folder()


def set_standards_folder(folder: Path) -> None:
    recent.settings().setValue(SETTINGS_KEY, str(folder))


class SaveForm(QDialog):
    """The name, version and text of a standard to save."""

    def __init__(self, parent: QWidget | None = None, name: str = "") -> None:
        super().__init__(parent)
        self.setWindowTitle(S.STD_SAVE_TITLE)
        form = QFormLayout(self)
        self.name = QLineEdit(name)
        self.version = QLineEdit()
        self.version.setPlaceholderText(S.STD_VERSION_PLACEHOLDER)
        self.description = QLineEdit()
        form.addRow(S.STD_NAME, self.name)
        form.addRow(S.STD_VERSION, self.version)
        form.addRow(S.STD_DESCRIPTION, self.description)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        fit_placeholders(self)
        name_controls(self)

    def exec(self) -> int:
        """Modal to the main window only: the manual (F1, a window of its own) can still be
        scrolled and searched while this window asks (HF5-16)."""
        self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()


class StandardsDialog(Dialog):
    """The team standards; `config_dir()` gives the config folder of the project (None: none
    chosen yet). `applied` carries the config folder after a standard was applied to it."""

    applied = Signal(object)

    def __init__(self, config_dir: object, parent: QWidget | None = None) -> None:
        super().__init__(S.STD_TITLE, parent)
        self.config_dir = config_dir  # a callable: the config folder of the project, or None
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        self.add_header(S.STD_NOTE, S.STD_MORE)
        self.where = QLabel()
        self.where.setWordWrap(True)
        self.box.addWidget(self.where)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(S.STD_TABLE)
        self.table.verticalHeader().setVisible(False)
        # the Description column takes the width of the window (VIS-14)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.box.addWidget(self.table, 1)
        self.empty_note = EmptyNote(self.table, S.STD_EMPTY)  # not a blank box (VIS10-07)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.folder_button = QPushButton(S.STD_CHANGE_FOLDER)
        self.save_button = QPushButton(S.STD_SAVE)
        self.apply_button = QPushButton(S.STD_APPLY)
        close = QPushButton(S.CLOSE)
        self.folder_button.clicked.connect(lambda: self.change_folder())
        self.save_button.clicked.connect(lambda: self.save())
        self.apply_button.clicked.connect(lambda: self.apply())
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(self.folder_button, self.save_button, self.apply_button, close)
        )
        self.found: list[st.Standard] = []
        self.safe_plan = False  # the question asked now only adds files: Write is the default
        self.reload()
        self.resize(720, 420)
        name_controls(self)

    # ---- showing -------------------------------------------------------------------------------
    def folder(self) -> Path:
        return standards_folder()

    def project_config(self) -> Path | None:
        got = self.config_dir() if callable(self.config_dir) else self.config_dir
        return Path(str(got)) if got is not None else None

    def reload(self) -> None:
        self.where.setText(S.STD_FOLDER.format(folder=self.folder()))
        self.found = st.standards(self.folder())
        refill_rows(self.table, len(self.found))  # not read from the fill before (A11Y3-03)
        for r, s in enumerate(self.found):
            for c, text in enumerate((s.name, s.version, s.saved_on, s.description)):
                self.table.setItem(r, c, QTableWidgetItem(text))
        self.table.resizeColumnsToContents()
        if not self.found:
            self.outcome.setText(S.STD_NONE)
        elif self.outcome.text() == S.STD_NONE:
            self.outcome.setText("")  # Change folder… found standards (HF10-16)

    def selected(self) -> st.Standard | None:
        row = self.table.currentRow()
        return self.found[row] if 0 <= row < len(self.found) else None

    def select(self, name: str) -> None:
        for r, s in enumerate(self.found):
            if s.name == name:
                self.table.selectRow(r)
                return

    # ---- asking (tests replace these) ----------------------------------------------------------
    def ask_folder(self, title: str) -> Path | None:
        name = QFileDialog.getExistingDirectory(self, title, str(self.folder()))
        return Path(name) if name else None

    def ask_save(self) -> tuple[str, str, str] | None:
        """(name, version, text) of the standard to save (None: cancelled)."""
        chosen = self.selected()
        form = SaveForm(self, chosen.name if chosen is not None else "")
        if form.exec() != QDialog.DialogCode.Accepted:
            return None
        return form.name.text().strip(), form.version.text().strip(), form.description.text()

    def confirm(self, title: str, lines: list[str], other: str = "") -> str:
        """ "go", "other" (the button `other`, when given) or "cancel". While `safe_plan` is True
        **Write** only adds files and replaces none, so Enter takes it (HF10-12: Enter picked
        Cancel and the goals of the team were not applied); a question that replaces files keeps
        Cancel as the default, and `other` (which replaces) never is."""
        safe = self.safe_plan
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(S.STD_CONFIRM_TEXT)
        box.setInformativeText("\n".join(lines))
        go = box.addButton(S.STD_CONFIRM, QMessageBox.ButtonRole.AcceptRole)
        alt = box.addButton(other, QMessageBox.ButtonRole.DestructiveRole) if other else None
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(go if safe else cancel)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return (
            "go" if clicked is go else ("other" if alt is not None and clicked is alt else "cancel")
        )

    # ---- the actions ---------------------------------------------------------------------------
    def change_folder(self) -> bool:
        folder = self.ask_folder(S.STD_FOLDER_TITLE)
        if folder is None:
            return False
        set_standards_folder(folder)
        self.reload()
        return True

    def _write(self, plan: st.Plan, check: Path | None) -> bool:
        try:
            st.apply(plan, check=check)
        except (OSError, st.StandardsError) as exc:
            self.outcome.setText(S.STD_REFUSED.format(error=exc))
            return False
        return True

    def save(self) -> bool:
        config = self.project_config()
        if config is None or not config.is_dir():
            self.outcome.setText(S.STD_NO_CONFIG)
            return False
        asked = self.ask_save()
        if asked is None:
            return False
        name, version, text = asked
        replace = any(s.name == name for s in self.found)
        if replace and self.confirm(S.STD_SAVE_TITLE, [S.STD_REPLACE_Q.format(name=name)]) != "go":
            self.outcome.setText(S.STD_CANCELLED)
            return False
        try:
            plan = st.save_plan(
                config, self.folder(), name, version=version, description=text, replace=replace
            )
        except (OSError, st.StandardsError) as exc:
            self.outcome.setText(S.STD_REFUSED.format(error=exc))
            return False
        if not self._write(plan, None):
            return False
        self.reload()
        self.select(name)
        # the files it wrote, as the guide says, so the person sees that the goals went in
        # (HF10-15: only "Saved the standard … in …")
        files = [
            line.removeprefix(f"{name}/") for line in plan.lines if line.startswith(f"{name}/")
        ]
        self.outcome.setText(
            S.STD_SAVED.format(name=name, folder=self.folder(), files=", ".join(files))
        )
        return True

    def apply(self) -> bool:
        std = self.selected()
        if std is None:
            self.outcome.setText(S.STD_CHOOSE)
            return False
        config = self.project_config()
        if config is None:
            config = self.ask_folder(S.STD_CONFIG_TITLE)
            if config is None:
                return False
        try:
            plan = st.apply_plan(self.folder(), std.name, config)
        except (OSError, st.StandardsError) as exc:
            self.outcome.setText(S.STD_REFUSED.format(error=exc))
            return False
        if plan.empty and not plan.kept:
            self.outcome.setText(S.STD_NOTHING.format(name=std.name))
            return False
        lines = list(st.lines_of(plan))
        # Write adds the new files only; the files that differ stay unless the person chooses
        # Replace the files that differ too
        self.safe_plan = True
        try:
            answer = self.confirm(S.STD_APPLY_TITLE, lines, S.STD_REPLACE_TOO if plan.kept else "")
        finally:
            self.safe_plan = False
        if answer == "cancel":
            self.outcome.setText(S.STD_CANCELLED)
            return False
        if answer == "other":
            plan = st.apply_plan(self.folder(), std.name, config, replace=True)
            lines = list(st.lines_of(plan))
        if plan.empty:  # only files that differ, and they stay
            self.outcome.setText(S.STD_KEPT.format(files=", ".join(plan.kept)))
            return False
        if not self._write(plan, config):
            return False
        self.outcome.setText(S.STD_APPLIED.format(name=std.name, lines="; ".join(lines)))
        self.applied.emit(config)
        return True

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Config window: the config folder of the harness, its files, parts list and library."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QEvent, QStringListModel, Qt, Signal
from PySide6.QtGui import QCloseEvent, QResizeEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QCompleter,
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

from hds.drc.parts import ImportResult, import_parts
from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls, tab_readable
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    _button_row,
    _FolderRow,
    ask_typed,
    note_label,
    widen,
)
from hds.gui.theme import mark

if TYPE_CHECKING:
    from hds.family_gaps import FamilyGap


# ---- config and parts ---------------------------------------------------------------------------
def edit_targets() -> list[str]:
    """Each FILE.KEY that the Config window can set, as `config --set` takes it (the config
    files and `library.json`; the source of a value is set in its own field)."""
    from hds.config import EDITABLE_FILES, settable

    return [f"{name}.{key}" for name in EDITABLE_FILES for key in settable(name)]


def import_summary(result: ImportResult) -> str:
    """One short text for the result of a parts import: the counts, the columns that it read
    and those that it left out (R98: a list with other headings shows at once), and the first
    row that it left out."""
    counts = [
        S.IMPORT_COUNT.format(n=len(names), what=key)
        for key, names in (
            ("added", result.added),
            ("updated", result.updated),
            ("unchanged", result.unchanged),
        )
    ]
    text = S.IMPORT_SUMMARY.format(counts=", ".join(counts))
    taken = ", ".join(f"{heading} -> {key}" for heading, key in result.columns)
    left = ", ".join(result.left_out) or S.NO_COLUMNS
    text += S.IMPORT_COLUMNS.format(taken=taken or S.NO_COLUMNS, left=left)
    if result.problems:
        text += S.IMPORT_LEFT_OUT.format(n=len(result.problems), first=result.problems[0])
    if result.placeholder:
        text += S.IMPORT_STILL_PLACEHOLDER
    return text


def library_text(folder: Path | None) -> str:
    """The parts library of `parts.json` (`_library`, typed by a person) and the last file that
    `import-parts` read (`_imports`), in one short text."""
    from hds.config import library_record

    lib, imports = library_record(folder)
    parts = [f"{k} {lib[k]}" for k in ("name", "version", "source", "date") if k in lib]
    text = S.LIBRARY_RECORD.format(record=", ".join(parts) if parts else S.LIBRARY_NOT_STATED)
    if imports:
        last = imports[-1]
        more = S.N_IMPORTS.format(n=len(imports)) if len(imports) > 1 else ""
        text += S.LAST_IMPORT.format(file=last["file"], sha=last["sha256"][:12], more=more)
    return text


def value_hint(target: str) -> str:
    """What the key `FILE.KEY` takes, as its check says it (for `plan.label_format` the named
    formats with an example text each, R100); "" for a key without a check."""
    from hds.config import settable

    name, _dot, key = target.partition(".")
    check = settable(name).get(key) if name else None
    return S.VALUE_HINT.format(what=check.what) if check is not None else ""


def value_choices(target: str) -> list[str]:
    """The named values that the value field offers as you type (the label formats)."""
    from hds.config import LABEL_FORMATS

    return list(LABEL_FORMATS) if target == "plan.label_format" else []


def _config_module() -> Any:
    from hds import config

    return config


def _value_text(value: object) -> str:
    """A value as a person types it: a text as it is, anything else as JSON."""
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


class _Outcome(QLabel):
    """The outcome of the last action: a wrapped line that takes no room while it is empty (an
    empty line left a gap under the folder actions: VIS3-24)."""

    def __init__(self) -> None:
        super().__init__()
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setVisible(False)

    def setText(self, text: str) -> None:  # noqa: N802 (Qt name)
        super().setText(text)
        self.setVisible(bool(text))


class FamilyPickDialog(Dialog):
    """Add MPNs to families: the family of each MPN that no family of parts.json matches (R104
    TPL-28, VIS4-14). One row for each MPN with the connectors that carry it (a pattern of a
    family matches the MPN wherever it is used), what makes them look like a family member, and
    the choice of the family; every row starts at "leave out", so that pressing Add at once
    adds nothing. Add is the question: it names the file, and Cancel is the default."""

    def __init__(
        self,
        folder: Path,
        families: list[str],
        gaps: list[FamilyGap],
        no_mpn: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.FAMILY_GAPS_CONFIRM_TITLE, parent)
        self.folder = folder
        self.no_mpn = no_mpn  # the connectors without an MPN, named in the outcome
        rows: dict[str, list[FamilyGap]] = {}
        for g in gaps:
            if g.pattern is not None:
                rows.setdefault(g.pattern, []).append(g)
        self.patterns = list(rows)
        target = folder / "parts.json"
        self.box.addWidget(note_label(S.FAMILY_GAPS_PICK_TEXT.format(file=target)))
        self.table = QTableWidget(len(rows), len(S.FAMILY_GAPS_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(S.FAMILY_GAPS_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setAccessibleName(S.FAMILY_GAPS_PICK_TABLE)
        self.choices: list[QComboBox] = []
        for n, (pattern, of) in enumerate(rows.items()):
            why = ", ".join(dict.fromkeys(g.why for g in of))
            for c, text in enumerate((", ".join(g.where for g in of), pattern, why)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(n, c, item)
            combo = QComboBox()
            combo.addItem(S.FAMILY_GAPS_LEAVE_OUT, None)
            for family in families:
                combo.addItem(family, family)
            combo.setCurrentIndex(0)
            combo.setAccessibleName(S.FAMILY_GAPS_FAMILY_OF.format(mpn=pattern))
            combo.currentIndexChanged.connect(lambda _i: self._update())
            self.table.setCellWidget(n, len(S.FAMILY_GAPS_COLUMNS) - 1, combo)
            self.choices.append(combo)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        self.box.addWidget(self.table, 1)
        if no_mpn:
            self.box.addWidget(note_label(no_mpn))
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.add_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.add_button.setText(S.FAMILY_GAPS_ADD)
        self.add_button.setAutoDefault(False)
        self.add_button.setDefault(False)
        cancel = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.box.addWidget(self.buttons)
        widen(self, 100)
        self._update()

    def _update(self) -> None:
        self.add_button.setEnabled(any(c.currentData() is not None for c in self.choices))

    def chosen(self) -> dict[str, list[str]]:
        """Family -> the MPNs chosen for it (an MPN left out is not in it)."""
        out: dict[str, list[str]] = {}
        for pattern, combo in zip(self.patterns, self.choices, strict=True):
            family = combo.currentData()
            if family is not None:
                out.setdefault(str(family), []).append(pattern)
        return out


class ConfigDialog(Dialog):
    """Choose the config folder, write an opt-in standard profile (the list `profile`), import a
    parts list, set or unset one key (the planner of `config --set`).

    The config files are shared by every harness that uses the folder, so each write asks first
    and names the file with its old and new value (AUD-32). A folder that does not exist is made
    only when the person says so. Only "Use folder" changes the folder of the rules
    (`folder_changed`); a write emits `config_written` with its folder."""

    folder_changed = Signal(object)  # Path | None
    config_written = Signal(object)  # Path: the folder whose files were written

    def __init__(
        self,
        folder: Path | None = None,
        parent: QWidget | None = None,
        current: Callable[[], Path | None] | None = None,
    ) -> None:
        super().__init__(S.CONFIG_TITLE, parent)
        self.current = current  # the folder the Workbench uses now (shown at each present)
        self.add_header(S.CONFIG_TEXT)  # the one header (VIS10-04)
        self.folder = _FolderRow(S.CONFIG_FOLDER)
        field_help(self.folder.edit, S.CONFIG_FOLDER_HELP)  # the intro is one sentence (A11YWIN-03)
        if folder is not None:
            self.folder.edit.setText(str(folder))
        self.box.addWidget(self.folder)
        self.use_button = QPushButton(S.USE_FOLDER)
        mark(self.use_button, "primary")
        self.profile = QComboBox()  # the opt-in standard profiles (`config.PROFILES`)
        self.profile.addItems(list(getattr(_config_module(), "PROFILES", ())))
        self.profile.setAccessibleName(S.PROFILE)
        self.profile.setToolTip(S.PROFILE_TIP)
        self.profile_button = QPushButton(S.WRITE_PROFILE)
        self.profile_button.setToolTip(S.WRITE_PROFILE_TIP)
        self.parts_button = QPushButton(S.IMPORT_PARTS)
        self.family_button = QPushButton(S.FAMILY_GAPS_BUTTON)  # R104 TPL-28
        self.family_button.setToolTip(S.FAMILY_GAPS_TIP)
        close = QPushButton(S.CLOSE)
        self.use_button.clicked.connect(self.use_folder)
        self.profile_button.clicked.connect(self.write_profile)
        self.parts_button.clicked.connect(self.choose_parts)
        self.family_button.clicked.connect(lambda: self.add_family_patterns())
        close.clicked.connect(self.close)
        # the three folder actions right under the folder they act on; their outcome under
        # them; Close alone at the bottom (it stood between the folder and the keys: VIS3-24)
        buttons = _button_row(
            self.use_button, self.profile_button, self.parts_button, self.family_button
        )
        buttons.insertWidget(2, self.profile)  # after the stretch and Use folder
        self.box.addLayout(buttons)
        self.outcome = _Outcome()
        self.box.addWidget(self.outcome)
        self.key = QComboBox()
        self.key.addItems(edit_targets())
        self.key.setAccessibleName(S.KEY)
        self.value = QLineEdit()
        self.value.setPlaceholderText(S.VALUE_PLACEHOLDER)
        self.value.setAccessibleName(S.VALUE)
        self.choices = QStringListModel(self.value)  # the named values of the key, as you type
        self.value.setCompleter(QCompleter(self.choices, self.value))
        self.source = QLineEdit()  # `_sources.<key>`: where the value comes from (G6)
        self.source.setPlaceholderText(S.SOURCE_PLACEHOLDER)
        self.source.setAccessibleName(S.SOURCE)
        self.source.returnPressed.connect(lambda: self.set_value())
        # Key, Value and Source in a box of their own (no frame), and so is the row of Set:
        # NVDA reads every line of a dialog that is no field label as its dialog text, again on
        # some Tab moves, but leaves out a line right after such a box (P-W5). The value hint is
        # said on the Value field and the parts line is a Tab stop (A11YWIN-09)
        fields = QWidget()
        form = QFormLayout(fields)
        form.setContentsMargins(0, 0, 0, 0)
        form.addRow(S.KEY, self.key)
        form.addRow(S.VALUE, self.value)
        form.addRow(S.SOURCE, self.source)
        self.box.addWidget(fields)
        self.hint = note_label()  # what the chosen key takes, with examples
        self.box.addWidget(self.hint)
        self.set_button = QPushButton(S.SET)
        self.set_button.setToolTip(S.SET_TIP)
        self.unset_button = QPushButton(S.UNSET)
        self.set_button.clicked.connect(self.set_value)
        self.unset_button.clicked.connect(self.unset_value)
        self._shown = ("", "", "")  # the key, value and source as the folder has them (HF6-17)
        self.key.currentTextChanged.connect(self._key_changed)
        # the values of the folder in the field, not of the folder before (UX-FILES-07)
        self.folder.edit.textChanged.connect(lambda _t: self.show_value())
        self.value.returnPressed.connect(lambda: self.set_value())  # Enter sets (UX-FILES-01)
        set_row = QWidget()
        row = _button_row(self.set_button, self.unset_button)
        row.setContentsMargins(0, 0, 0, 0)
        set_row.setLayout(row)
        self.box.addWidget(set_row)
        self.library = tab_readable(note_label())  # the parts library, read by Tab (A11YWIN-09)
        self.box.addWidget(self.library)
        self.close_button = close
        self.family_dialog: FamilyPickDialog | None = None
        self.box.addStretch(1)
        self.box.addLayout(_button_row(close))
        self.show_value()

    def present(self) -> None:
        if self.current is not None:  # the folder in use now, not the one of the last time
            folder = self.current()
            self.folder.edit.setText(str(folder) if folder is not None else "")
            self.outcome.setText("")
            self.show_value()
        super().present()

    # ---- the size of the window (VIS4-20) -----------------------------------------------------
    def _fit_minimum(self) -> None:
        """The smallest height of the window for its width: the wrapped outcome and hint lines
        and the rows of Key, Value and Source always fit (they were drawn over each other when
        the window was made low: VIS4-20). As the Export project window does it."""
        layout = self.layout()
        if layout is None:
            return
        need = layout.totalMinimumHeightForWidth(self.width())
        if need > 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():  # the texts wrap anew
            self._fit_minimum()

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.LayoutRequest:  # a text changed: it may wrap to more lines
            self._fit_minimum()
        return super().event(event)

    def confirm(self, title: str, text: str, go: str, details: str = "") -> bool:
        """Ask one question; True when the person chooses `go` (Cancel is the default).
        `details`: the full paths, under Show Details (VIS4-29: a long path broke the question in
        the middle of a folder name)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(title)
        box.setText(text)
        if details:
            box.setDetailedText(details)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def _folder(self, create: bool) -> Path | None:
        """The folder of the field. `create`: a folder that does not exist is made when the
        person says so (a typing mistake must not make a folder)."""
        folder = self.folder.folder()
        if folder is None:
            self.outcome.setText(S.CHOOSE_A_FOLDER)
            return None
        if folder.is_dir():
            return folder
        if not create or not self.confirm(
            S.CREATE_FOLDER_TITLE, S.CREATE_FOLDER_TEXT.format(folder=folder), S.CREATE_FOLDER
        ):
            self.outcome.setText(S.NO_FOLDER.format(folder=folder))
            return None
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return None
        return folder

    def _written(self, folder: Path, text: str) -> None:
        """After a write: the outcome, and a note when the rules use another folder."""
        current = self.current() if self.current is not None else folder
        if current is None:  # none in use: not "no config folder next to the harness" (WALK-05)
            text = f"{text} {S.FOLDER_NONE_IN_USE}"
        elif current.resolve() != folder.resolve():
            text = f"{text} {S.FOLDER_NOT_IN_USE.format(folder=current)}"
        self.outcome.setText(text)
        self.config_written.emit(folder)
        self.show_value()

    def use_folder(self) -> Path | None:
        folder = self._folder(create=False)
        if folder is not None:
            self.folder_changed.emit(folder)
            self.outcome.setText(S.RULES_USE_FOLDER.format(folder=folder))
            self.show_value()
        return folder

    def show_value(self) -> None:
        """The value of the chosen key in the folder and its source, and the parts library."""
        from hds.config import current_value, source_target

        folder = self.folder.folder()
        key = self.key.currentText()
        self.value.setText(_value_text(current_value(folder, key)))
        self.hint.setText(value_hint(key))
        field_help(self.value, value_hint(key))  # heard on the field it is about (A11YWIN-09)
        self.choices.setStringList(value_choices(key))
        source = source_target(key)
        self.source.setEnabled(source is not None)
        self.source.setText(str(current_value(folder, source) or "") if source else "")
        self.source.setToolTip("" if source else S.SOURCE_NONE)
        self.library.setText(library_text(folder))
        self._shown = (key, self.value.text(), self.source.text())

    # ---- a typed value that is not set yet (HF6-17) -------------------------------------------
    @property
    def typed(self) -> bool:
        """A value or source is typed for the key shown and not set: it differs from the file."""
        _key, value, source = self._shown
        return self.value.text() != value or (
            self.source.isEnabled() and self.source.text() != source
        )

    def ask_typed(self, key: str) -> str:
        """The value typed for `key` is not set: "set", "discard" or "cancel" (the default is
        Set, as Waive asks for a typed reason)."""
        text = S.CONFIG_TYPED_TEXT.format(key=key, value=self.value.text())
        return ask_typed(self, S.CONFIG_TYPED_TITLE, text)

    def _choose_key(self, key: str) -> None:
        """Show `key` in the key list without reading its value again."""
        self.key.blockSignals(True)
        self.key.setCurrentText(key)
        self.key.blockSignals(False)

    def _key_changed(self, _key: str) -> None:
        """Another key chosen: a value typed for the key before is set, dropped or kept (with
        that key shown again) as the person says; then the value of the new key shows."""
        old, new = self._shown[0], self.key.currentText()
        if old and old != new and self.typed:
            answer = self.ask_typed(old)
            if answer != "discard":
                self._choose_key(old)
                if answer == "cancel" or not self.set_value():
                    return  # the typed value stays with its key
                self._choose_key(new)
        self.show_value()

    def may_close(self) -> bool:
        """True when the window can go: nothing typed and not set, or the person sets or drops
        it (Esc, Close, the window's X, closing the Workbench)."""
        if self.asked or not self.isVisible() or not self.typed:
            return True
        # bring the window up without our `present()`: it reads the folder and the value from
        # the files again, which dropped the typed text before the question (HF8-03)
        Dialog.present(self)
        answer = self.ask_typed(self.key.currentText())
        if answer == "discard":
            self.show_value()
            return True
        return answer == "set" and bool(self.set_value())

    def reject(self) -> None:
        if self.may_close():
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        if not self.may_close():
            event.ignore()
            return
        super().closeEvent(event)

    def _source_change(self, remove: bool) -> list[tuple[str, str | None]]:
        """The edit of the source of the chosen key: the typed source when it differs from the
        file; with `remove`, the source goes with its value."""
        from hds.config import current_value, source_target

        target = source_target(self.key.currentText())
        if target is None:
            return []
        old = str(current_value(self.folder.folder(), target) or "")
        new = "" if remove else self.source.text().strip()
        if new == old:
            return []
        return [(target, new or None)]

    def set_value(self) -> list[Path]:
        return self.edit(self.value.text())

    def unset_value(self) -> list[Path]:
        return self.edit(None)

    def edit(self, text: str | None) -> list[Path]:
        """Set (or with None remove) the chosen key and its source: the same planner and checks
        as `config --set`. A refused value changes no file. Asks first, with the file and the
        old and new value."""
        from hds.config import plan_edits

        # what was typed is taken as seen: a refused or cancelled value does not ask again on
        # another key or on close (HF6-17); a written one shows the file again
        self._shown = (self.key.currentText(), self.value.text(), self.source.text())
        folder = self._folder(create=True)
        if folder is None:
            return []
        if self.key.currentText() == "library.folder" and text is not None and text.strip():
            text = self.library_value(folder, text.strip())
            if text is None:
                self.outcome.setText(S.NOTHING_WRITTEN)
                return []
        changes = [(self.key.currentText(), text), *self._source_change(text is None)]
        try:
            plan = plan_edits(folder, changes)
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return []
        lines = [e.text()[:1].upper() + e.text()[1:] + "." for e in plan.edits]
        changed = [e for e in plan.edits if e.changed]
        if changed:
            files = dict.fromkeys(str(folder / f"{e.file}.json") for e in changed)
            question = S.CONFIRM_SET_TEXT.format(changes=" ".join(lines), files=", ".join(files))
            reviewed = [
                f"{e.file}.json" for e in changed if e.key == "placeholder" and e.new is False
            ]
            if reviewed:
                question += "\n\n" + S.MARKS_REVIEWED.format(file=", ".join(reviewed))
            if not self.confirm(S.CONFIRM_CONFIG_TITLE, question, S.WRITE):
                self.outcome.setText(S.NOTHING_WRITTEN)
                return []
        try:
            written = plan.write()
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return []
        self._written(folder, " ".join(lines + plan.notes()))
        return written

    def library_value(self, folder: Path, text: str) -> str | None:
        """The value of `library.folder` to write for the typed `text`: as typed when that folder
        is there (relative to the config folder `folder`); else the person chooses the folder
        (written relative to `folder`), writes the text anyway (a library made later) or
        cancels (None). `library` for `sat/library` was taken without a word, and only the next
        start card said that `config/library` is not there (WALK-04)."""
        from hds.gui.library_offer import relative_value

        typed = Path(text)
        where = typed if typed.is_absolute() else folder / typed
        if where.is_dir():
            return text
        answer = self.ask_library_folder(
            S.LIBRARY_FOLDER_MISSING.format(folder=where.resolve(), config=folder)
        )
        if answer == "anyway":
            return text
        if answer != "choose":
            return None
        chosen = QFileDialog.getExistingDirectory(self, S.LIBRARY_FOLDER, str(folder.parent))
        if not chosen:
            return None
        value = relative_value(Path(chosen), folder)
        self.value.setText(value)
        return value

    def ask_library_folder(self, text: str) -> str:
        """ "choose", "anyway" or "cancel" for a library folder that is not there (the default is
        Choose…: the folder is chosen, not typed again)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.LIBRARY_FOLDER_MISSING_TITLE)
        box.setText(text)
        choose = box.addButton(S.CHOOSE, QMessageBox.ButtonRole.AcceptRole)
        anyway = box.addButton(S.LIBRARY_FOLDER_ANYWAY, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(choose)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return "choose" if clicked is choose else "anyway" if clicked is anyway else "cancel"

    def write_profile(self) -> list[Path]:
        from hds import config

        writer = getattr(config, "write_profile", None)
        profiles = getattr(config, "PROFILES", ())
        name = self.profile.currentText() or (profiles[0] if profiles else "")
        if writer is None or name not in profiles:
            self.outcome.setText(S.PROFILE_MISSING)
            return []
        folder = self._folder(create=True)
        if folder is None:
            return []
        question = S.CONFIRM_PROFILE_TEXT.format(profile=name, folder=folder)
        if not self.confirm(S.CONFIRM_CONFIG_TITLE, question, S.WRITE):
            self.outcome.setText(S.NOTHING_WRITTEN)
            return []
        try:
            before = config.reviewed_files(folder, name)
            written = list(getattr(config, "init_config", lambda d: [])(folder))
            profiled = list(writer(folder, name, False))
            written += profiled
            kept = config.profile_kept(folder, name)
            again = config.unreviewed_again(before, profiled)  # HF6-13
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.CANNOT_WRITE_PROFILE.format(error=exc))
            return []
        text = S.PROFILE_WRITTEN.format(n=len(set(written)), folder=folder)
        if kept:
            first = f"{kept[0][0].file}.{kept[0][0].key}"
            text += S.PROFILE_KEPT.format(n=len(kept), first=first)
        if again:
            text += S.PROFILE_UNREVIEWED.format(files=", ".join(again))
        text += self._family_note(folder)
        self._written(folder, text)
        return written

    # ---- the connectors that no family rates (R104 TPL-28) ------------------------------------
    def _family_note(self, folder: Path) -> str:
        """The note on the connectors of the project that no family matches ("" for none)."""
        from hds.family_gaps import gaps_line, project_gaps

        gaps = project_gaps(folder.resolve().parent, folder)
        return S.FAMILY_GAPS_NOTE.format(n=len(gaps), gaps=gaps_line(gaps)) if gaps else ""

    def add_family_patterns(self) -> list[Path]:
        """**Add MPNs to families…**: the connectors of the project (the folder of the config
        folder) with a pigtail code or a family-like type that no family of parts.json matches
        (`hds.family_gaps`). The window `FamilyPickDialog` opens with one row for each MPN and
        "leave out" in every row (VIS4-14: one preselected family gave a Nano-D the rating of a
        Micro-D); its **Add** writes the chosen ones (`apply_families`). Returns [] (nothing is
        written before Add). No family is made and no rating is typed here."""
        from hds.family_gaps import gaps_line, project_gaps

        folder = self._folder(create=False)
        if folder is None:
            return []
        try:
            data = json.loads((folder / "parts.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        families = data.get("families") if isinstance(data, dict) else None
        if not isinstance(families, dict) or not families:
            self.outcome.setText(S.FAMILY_GAPS_NO_FAMILY.format(folder=folder))
            return []
        gaps = project_gaps(folder.resolve().parent, folder)
        if not gaps:
            self.outcome.setText(S.FAMILY_GAPS_NONE)
            return []
        bare = [g for g in gaps if g.pattern is None]
        named = [g for g in gaps if g.pattern is not None]
        no_mpn = S.FAMILY_GAPS_NO_MPN.format(gaps=gaps_line(bare)) if bare else ""
        if not named:
            self.outcome.setText(no_mpn)
            return []
        if self.family_dialog is not None:
            self.family_dialog.close()
        self.family_dialog = FamilyPickDialog(folder, list(families), named, no_mpn, self)
        self.family_dialog.accepted.connect(lambda: self.apply_families())
        self.family_dialog.present()
        return []

    def apply_families(self) -> list[Path]:
        """Add the MPNs of the open `FamilyPickDialog` to the families chosen there."""
        from hds.family_gaps import plan_add_patterns

        dialog = self.family_dialog
        if dialog is None:
            return []
        adding = dialog.chosen()
        if not adding:
            self.outcome.setText(S.FAMILY_GAPS_NONE_CHOSEN)
            return []
        folder = dialog.folder
        try:
            written = list(plan_add_patterns(folder, adding).write())
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.NOT_CHANGED.format(error=exc))
            return []
        lines = [f"{family}: {', '.join(patterns)}" for family, patterns in adding.items()]
        done = S.FAMILY_GAPS_ADDED.format(lines="; ".join(lines))
        if dialog.no_mpn:
            done += " " + dialog.no_mpn
        self._written(folder, done)
        return written

    def choose_parts(self) -> None:
        source, _ = QFileDialog.getOpenFileName(self, S.IMPORT_PARTS_TITLE, "", S.PARTS_FILTER)
        if source:
            self.import_parts(Path(source))

    def import_parts(self, source: Path) -> ImportResult | None:
        folder = self._folder(create=True)
        if folder is None:
            return None
        target = folder / "parts.json"
        # the file names in the question, the full paths in the details (VIS4-29)
        text = S.CONFIRM_IMPORT_TEXT.format(source=source.name, file=f"{folder.name}/parts.json")
        details = S.CONFIRM_IMPORT_DETAILS.format(source=source, file=target)
        if not self.confirm(S.CONFIRM_CONFIG_TITLE, text, S.WRITE, details):
            self.outcome.setText(S.NOTHING_WRITTEN)
            return None
        try:
            result = import_parts(source, folder)
        except (OSError, ValueError) as exc:
            self.outcome.setText(S.CANNOT_IMPORT_PARTS.format(error=exc))
            return None
        summary = import_summary(result)
        if result.placeholder and self.confirm(  # R104 TPL-12: offer the review mark
            S.IMPORT_REVIEW_TITLE,
            S.IMPORT_REVIEW_TEXT.format(file=result.path),
            S.IMPORT_REVIEW_GO,
        ):
            from hds.config import plan_edits

            try:
                plan_edits(folder, [("parts.placeholder", "false")]).write()
                result.placeholder = False
                summary = import_summary(result) + S.IMPORT_REVIEWED
            except (OSError, ValueError) as exc:
                summary += " " + S.NOT_CHANGED.format(error=exc)
        self._written(folder, summary)
        return result

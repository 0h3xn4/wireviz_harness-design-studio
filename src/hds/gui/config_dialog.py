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
    QComboBox,
    QCompleter,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QWidget,
)

from hds.drc.parts import ImportResult, import_parts
from hds.gui import config_parts_view as views
from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls, tab_readable
from hds.gui.config_parts_view import FamilyPickDialog, import_summary, library_text
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    _button_row,
    _FolderRow,
    ask_typed,
    note_label,
)
from hds.gui.theme import mark

if TYPE_CHECKING:
    pass


# ---- config and parts ---------------------------------------------------------------------------
def edit_targets(folder: Path | None = None, kind: bool = False) -> list[str]:
    """Each FILE.KEY that the Config window can set, as `config --set` takes it (the config
    files and `library.json`; the source of a value is set in its own field). `folder`, the
    config folder: the processes of its project are listed too (REC-07). `kind`: the keys of a
    kind folder, which holds no `library.json`."""
    from hds.config import CONFIG_FILES, EDITABLE_FILES, settable

    names = CONFIG_FILES if kind else EDITABLE_FILES
    return [f"{name}.{key}" for name in names for key in settable(name, folder)]


def value_hint(target: str) -> str:
    """What the key `FILE.KEY` takes, as its check says it (for `plan.label_format` the named
    formats with an example text each, R100); "" for a key without a check."""
    from hds.config import settable

    name, _dot, key = target.partition(".")
    check = settable(name).get(key) if name else None
    return S.VALUE_HINT.format(what=check.what) if check is not None else ""


def value_choices(target: str) -> list[str]:
    """The named values that the value field offers as you type (the label formats; true and
    false for a key that takes one of them)."""
    from hds.config import LABEL_FORMATS

    if target == "plan.label_format":
        return list(LABEL_FORMATS)
    check = _check_of(target)
    if check is not None and check.schema.get("type") == "boolean":
        return ["true", "false"]
    if check is not None and "enum" in check.schema:
        return [str(v) for v in check.schema["enum"]]
    return []


def _check_of(target: str) -> Any:
    """The `ValueCheck` of `FILE.KEY`, or None."""
    from hds.config import ConfigError, split_target

    try:
        return split_target(target)[2]
    except ConfigError:
        return None


def structured(target: str) -> bool:
    """True when the value of `target` is a list or a mapping (Edit… opens it, REC-08)."""
    from hds.gui.config_value_editor import shape_of

    check = _check_of(target)
    return check is not None and shape_of(check.schema) is not None


def _config_module() -> Any:
    from hds import config

    return config


def _same(a: Path, b: Path) -> bool:
    """True when `a` and `b` name the same folder."""
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return a == b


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
        project: Callable[[], Path | None] | None = None,
    ) -> None:
        super().__init__(S.CONFIG_TITLE, parent)
        self.current = current  # the folder the Workbench uses now (shown at each present)
        self.project = project  # the project folder, for its config folder (REC-03)
        self._placed: set[Path] = set()  # folders the person chose to write in anyway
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
        self.part_list_button = QPushButton(S.PARTS_LIST)  # one part at a time (REC-06)
        self.part_list_button.setToolTip(S.PARTS_LIST_TIP)
        self.part_list_button.clicked.connect(lambda: self.show_part_list())
        self.part_list: QWidget | None = None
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
            self.use_button,
            self.profile_button,
            self.parts_button,
            self.part_list_button,
            self.family_button,
        )
        buttons.insertWidget(2, self.profile)  # after the stretch and Use folder
        self.box.addLayout(buttons)
        self.outcome = _Outcome()
        self.box.addWidget(self.outcome)
        # REC-01/02: the kind whose own files a value goes into, from the kinds of the project
        # (a typed kinds/<KIND> folder broke the config of the whole project)
        self.kind = QComboBox()
        self.kind.setAccessibleName(S.CONFIG_KIND)
        field_help(self.kind, S.CONFIG_KIND_HELP)
        self.kind.setToolTip(S.CONFIG_KIND_HELP)
        self.key = QComboBox()
        self.key.addItems(edit_targets(folder))
        self.key.setAccessibleName(S.KEY)
        self.value = QLineEdit()
        self.value.setPlaceholderText(S.VALUE_PLACEHOLDER)
        self.value.setAccessibleName(S.VALUE)
        self.edit_button = QPushButton(S.VALUE_EDIT)  # a list or mapping in a table (REC-08)
        self.edit_button.setToolTip(S.VALUE_EDIT_TIP)
        self.edit_button.setAutoDefault(False)
        self.edit_button.clicked.connect(lambda: self.edit_value())
        self.value_editor: QWidget | None = None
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
        form.addRow(S.CONFIG_KIND, self.kind)
        form.addRow(S.KEY, self.key)
        value_row = QHBoxLayout()
        value_row.setContentsMargins(0, 0, 0, 0)
        value_row.addWidget(self.value, 1)
        value_row.addWidget(self.edit_button)
        form.addRow(S.VALUE, value_row)
        label = form.labelForField(value_row)
        if isinstance(label, QLabel):
            label.setBuddy(self.value)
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
        self.kind.currentIndexChanged.connect(lambda _i: self._kind_changed())
        # the values of the folder in the field, not of the folder before (UX-FILES-07); its
        # kinds and the processes of its project (REC-07)
        self.folder.edit.textChanged.connect(lambda _t: self._folder_changed())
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
        self._fill_kinds()
        self.show_value()

    def present(self) -> None:
        self.retarget()
        super().present()

    def retarget(self, note: str = "") -> None:
        """Show the config folder in use now, else the proposed one, with `note` first; also
        when the project changes while the window is open (V645-R-02)."""
        if self.current is None:
            return
        folder = self.current()
        proposed = folder is None and self.proposal() is not None
        if proposed:  # REC-03: config next to the harnesses, not an empty field
            folder = self.proposal()
        self.folder.edit.setText(str(folder) if folder is not None else "")
        outcome = S.CONFIG_PROPOSED.format(folder=folder) if proposed else ""
        # a config that cannot be read shows at once, not after a value (V645-R-06)
        self.outcome.setText(" ".join(t for t in (note, outcome, views.unread_config(folder)) if t))
        self.show_value()

    def proposal(self) -> Path | None:
        """The config folder of the project: `config` in the project folder (None: no project
        folder is known)."""
        project = self.project() if self.project is not None else None
        return Path(project) / "config" if project is not None else None

    # ---- the harness kind of the values (REC-01/02) -------------------------------------------
    def chosen_kind(self) -> str | None:
        """The kind whose own files the values go into, or None for all harnesses."""
        data = self.kind.currentData()
        return str(data) if data else None

    def _fill_kinds(self) -> None:
        """The kinds of the project of the folder in the field; the chosen one stays."""
        from hds.config import KINDS_DIR, ConfigError, project_kinds

        keep = self.chosen_kind()
        folder = self.folder.folder()
        try:
            kinds = project_kinds(folder if folder is not None and folder.is_dir() else None)
        except ConfigError:
            kinds = ()  # types.json cannot be read: the loader says why
        self.kind.blockSignals(True)
        self.kind.clear()
        self.kind.addItem(S.CONFIG_KIND_ALL, None)
        for kind in kinds:
            own = folder is not None and (folder / KINDS_DIR / kind).is_dir()
            self.kind.addItem(S.CONFIG_KIND_OWN.format(kind=kind) if own else kind, kind)
        at = self.kind.findData(keep) if keep else 0
        self.kind.setCurrentIndex(max(at, 0))
        self.kind.blockSignals(False)

    def choose_kind(self, kind: str | None) -> None:
        """Choose `kind` (None: all harnesses) in the kind list."""
        at = self.kind.findData(kind) if kind else 0
        if at >= 0:
            self.kind.setCurrentIndex(at)

    def _fill_keys(self) -> None:
        """The keys of the folder (the processes of its project) and of the kind; the chosen
        key stays when it is there."""
        keep = self.key.currentText()
        keys = edit_targets(self.folder.folder(), kind=self.chosen_kind() is not None)
        if keys == [self.key.itemText(i) for i in range(self.key.count())]:
            return
        self.key.blockSignals(True)
        self.key.clear()
        self.key.addItems(keys)
        if keep in keys:
            self.key.setCurrentText(keep)
        self.key.blockSignals(False)

    def _folder_changed(self) -> None:
        self._fill_kinds()
        self._fill_keys()
        self.show_value()

    def _kind_changed(self) -> None:
        self._fill_keys()
        self.show_value()

    def target(self) -> Path | None:
        """The folder that the values go into: the config folder, or its folder of the chosen
        kind (`kinds/<KIND>`)."""
        from hds.config import KINDS_DIR

        folder = self.folder.folder()
        kind = self.chosen_kind()
        return folder / KINDS_DIR / kind if folder is not None and kind else folder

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
        """The config folder of the field. `create`: a folder that does not exist is made when
        the person says so (a typing mistake must not make a folder), and a folder that the
        Workbench would not find again is written only when the person says so (REC-03).

        A kind folder (`config/kinds/Bench`) becomes its config folder with the kind chosen,
        when it is a kind of the project (`kinds/bench` for Bench too); any other folder in
        `kinds`, or in a kind folder, is refused: it stops the config of every harness from
        loading (REC-01, REC-02, V645-R-01). `kinds` itself becomes its config folder."""
        from hds.config import kind_folder_problem, kind_of_folder, matching_kind

        folder = self.folder.folder()
        if folder is None:
            self.outcome.setText(S.CHOOSE_A_FOLDER)
            return None
        if (inside := views.kinds_case(folder, self.chosen_kind())) is not None:
            self.outcome.setText(inside[1])
            if inside[0] is None:
                return None
            self.folder.edit.setText(str(folder := inside[0]))
        found = kind_of_folder(folder)
        if found is not None:
            config_dir, name = found
            kind = matching_kind(config_dir, name)
            if kind is None:
                self.outcome.setText(kind_folder_problem(folder))
                return None
            self.folder.edit.setText(str(config_dir))
            self.choose_kind(kind)
            self.outcome.setText(S.CONFIG_KIND_CHOSEN.format(folder=folder, kind=kind))
            folder = config_dir
        if create and not self.placed(folder):
            return None
        folder = self.folder.folder() or folder  # the proposal may have been taken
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

    def placed(self, folder: Path) -> bool:
        """True when values may be written into `folder`: it is the folder in use, it is a
        folder of its own (not the project folder, no harness files in it), or the person says
        so (REC-03: the project folder, the natural pick, wrote derating.json next to the
        harnesses, and the values were not read after a reopen). The person may take the
        proposed folder (`config` in the project folder) instead: the field then holds it."""
        current = self.current() if self.current is not None else None
        if current is not None and _same(current, folder):
            return True
        harnesses = folder.is_dir() and any(folder.glob("*.yml"))
        project = self.project() if self.project is not None else None
        if not harnesses and not (project is not None and _same(project, folder)):
            return True  # a folder of its own: the team's or config/ itself
        if any(_same(folder, p) for p in self._placed):
            return True
        proposal = self.proposal()
        text = (S.CONFIG_PLACE_HARNESSES if harnesses else S.CONFIG_PLACE_TEXT).format(
            folder=folder
        )
        answer = self.ask_place(text, proposal)
        if answer == "here":
            self._placed.add(folder)
            return True
        if answer == "proposal" and proposal is not None:
            self.folder.edit.setText(str(proposal))
            return True
        self.outcome.setText(S.NOTHING_WRITTEN)
        return False

    def ask_place(self, text: str, proposal: Path | None) -> str:
        """ "proposal", "here" or "cancel" for a folder that the Workbench would not find again
        (the default is the proposed folder, else Cancel)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.CONFIG_PLACE_TITLE)
        box.setText(text)
        take = None
        if proposal is not None:
            take = box.addButton(
                S.CONFIG_PLACE_PROPOSE.format(folder=proposal), QMessageBox.ButtonRole.AcceptRole
            )
        here = box.addButton(S.CONFIG_PLACE_HERE, QMessageBox.ButtonRole.DestructiveRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        if take is not None:
            box.setDefaultButton(take)
        else:
            box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        return (
            "proposal"
            if take is not None and clicked is take
            else ("here" if clicked is here else "cancel")
        )

    def _written(self, folder: Path, text: str) -> None:
        """After a write into the config folder `folder` (also into one of its kinds): the
        Workbench reads it again (and, when it uses no config folder yet, uses this one:
        REC-03), then the outcome, with a note when the rules use another folder."""
        self.config_written.emit(folder)
        current = self.current() if self.current is not None else folder
        if current is None:  # none in use: not "no config folder next to the harness" (WALK-05)
            text = f"{text} {S.FOLDER_NONE_IN_USE}"
        elif current.resolve() != folder.resolve():
            text = f"{text} {S.FOLDER_NOT_IN_USE.format(folder=current)}"
        self.outcome.setText(" ".join(t for t in (text, views.empty_kinds(folder)) if t))
        self._fill_kinds()  # a kind may have its own files now, or none any more
        self.show_value()

    def use_folder(self) -> Path | None:
        """Use the config folder of the field for the rules. A kind folder in the field is not
        used as the config of every harness (REC-02): its config folder is, with the kind
        chosen for the values."""
        folder = self._folder(create=False)
        if folder is not None:
            kinds_note = self.outcome.text()
            self.folder_changed.emit(folder)
            text = S.RULES_USE_FOLDER.format(folder=folder)
            self.outcome.setText(f"{kinds_note} {text}".strip())
            self.show_value()
        return folder

    def show_value(self) -> None:
        """The value of the chosen key in the folder (of the chosen kind) and its source, and
        the parts library."""
        from hds.config import current_value, source_target

        folder = self.target()
        key = self.key.currentText()
        self.value.setText(_value_text(current_value(folder, key)))
        self.hint.setText(value_hint(key))
        field_help(self.value, value_hint(key))  # heard on the field it is about (A11YWIN-09)
        self.choices.setStringList(value_choices(key))
        self.edit_button.setEnabled(structured(key))
        source = source_target(key)
        self.source.setEnabled(source is not None)
        self.source.setText(str(current_value(folder, source) or "") if source else "")
        self.source.setToolTip("" if source else S.SOURCE_NONE)
        self.library.setText(library_text(self.folder.folder()))
        self._shown = (key, self.value.text(), self.source.text())

    # ---- Edit…: a list or mapping in a table (REC-08) -----------------------------------------
    def edit_value(self) -> QWidget | None:
        """Open the value of the chosen key in a table (or as JSON on several lines); its Set…
        puts the value into the Value field and sets it (the same checks and question)."""
        from hds.gui.config_value_editor import ValueEditor

        key = self.key.currentText()
        check = _check_of(key)
        if check is None or not structured(key):
            return None
        if self.value_editor is not None:
            self.value_editor.close()
        editor = ValueEditor(key, check.schema, value_hint(key), self.value.text(), self)
        editor.accepted.connect(lambda: self._edited(key, editor.text()))
        self.value_editor = editor
        editor.present()
        return editor

    def _edited(self, key: str, text: str) -> list[Path]:
        if self.key.currentText() != key:
            self._choose_key(key)
            self.show_value()
        self.value.setText(text)
        return self.set_value()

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
        old = str(current_value(self.target(), target) or "")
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
        base = self._folder(create=True)
        folder = self.target() if base is not None else None
        if base is None or folder is None:
            return []
        if folder != base and self.key.currentText().startswith("library."):
            self.outcome.setText(S.CONFIG_KIND_LIBRARY)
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
        lines += [S.CONFIG_KIND_REMOVED.format(file=p) for p in plan.removed()]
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
        self._written(base, " ".join(lines + plan.notes()))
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

    def show_part_list(self) -> QWidget:
        """Parts list…: add, change or remove one part of parts.json of the config folder
        (`hds.gui.part_list_dialog`); a write reads the config again, as any write here."""
        from hds.gui.part_list_dialog import PartListDialog

        if self.part_list is None:
            dialog = PartListDialog(self.folder.folder, self._folder, self)
            dialog.written.connect(lambda folder, text: self._written(Path(folder), text))
            self.folder.edit.textChanged.connect(lambda _t: dialog.reload())
            self.part_list = dialog
        assert isinstance(self.part_list, Dialog)
        self.part_list.present()
        return self.part_list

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

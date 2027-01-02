# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Edit > Preferences… (`Ctrl+,`): the preferences of the person on this computer
(`hds.gui.preferences`), in one window with no OK or Apply: each change is saved and shown at
once, as the edits of the System tab are.

- *Appearance*: the colour scheme (follow the system, light, dark) and the text size (100 % to
  200 %); the Workbench changes as you choose.
- *You*: your name, the first value of *By* of a new change and of *Waived by* of a waiver.
- *Folders*: the team standards folder (the same setting as *Change folder…* of Design > Team
  standards…) and the settings folder of the Workbench, with *Copy path* (rule 6: nothing is
  opened).
- *Start card*: the row *Open example… / User manual* (the same as Help > Example and manual on
  the start card).
- *Remembered choices*: *Forget remembered choices* clears what Export, the pin face and Import
  tool files remember by themselves.

*Restore defaults* sets every preference of the window back (the remembered choices stay); the
outcome line says what it set, and the name that it cleared, so that it can be typed again."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from hds.gui import preferences as pref
from hds.gui import recent
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import Dialog, _button_row, note_label
from hds.gui.standards_dialog import SETTINGS_KEY, set_standards_folder, standards_folder
from hds.gui.theme import current_theme, mark
from hds.gui.theme.manager import TEXT_SCALES
from hds.gui.untitled import settings_folder

SCHEMES = ("system", "light", "dark")


def percent(scale: float) -> int:
    return round(scale * 100)


class PreferencesDialog(Dialog):
    """The preferences. `learn_hidden()` says whether the start card hides its row to learn,
    `set_learn_hidden(hidden)` hides or shows it (the start card keeps the setting).
    `standards_changed` carries the new team standards folder."""

    standards_changed = Signal(object)

    def __init__(
        self,
        learn_hidden: Callable[[], bool],
        set_learn_hidden: Callable[[bool], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.PREF_TITLE, parent)
        self.learn_hidden = learn_hidden
        self.set_learn_hidden = set_learn_hidden
        self.add_header(S.PREF_NOTE, S.PREF_MORE)
        page = QWidget()
        page.setObjectName("preferences_page")
        lay = self.page_box = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(current_theme().space(8))
        self._look(lay)
        self._you(lay)
        self._folders(lay)
        self._start(lay)
        lay.addStretch(1)
        # one page that scrolls at a large text size, never tabs or a side rail (rule 7)
        area = QScrollArea()
        area.setObjectName("preferences_scroll")
        area.setWidgetResizable(True)
        area.setFrameShape(QScrollArea.Shape.NoFrame)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        area.setWidget(page)
        self.box.addWidget(area, 1)
        self.area = area
        self.outcome = note_label()
        self.outcome.setObjectName("preferences_outcome")
        self.box.addWidget(self.outcome)
        self.restore_button = QPushButton(S.PREF_RESTORE)
        self.restore_button.setToolTip(S.PREF_RESTORE_TIP)
        self.restore_button.clicked.connect(lambda: self.restore_defaults())
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        row = _button_row(close)
        row.insertWidget(0, self.restore_button)
        self.box.addLayout(row)
        current_theme().changed.connect(self._follow_theme)
        self.page = page
        self.refresh()
        self.fit_page()
        name_controls(self)

    # ---- building ------------------------------------------------------------------------------
    def _heading(self, text: str) -> None:
        """A heading over the rows that follow, in the one form of the page (one column of
        labels, so the fields of every group line up)."""
        head = QLabel(text)
        mark(head, "heading")
        if self.form.rowCount():
            head.setContentsMargins(0, current_theme().space(12), 0, 0)
        self.form.addRow(head)

    def _row(self, label: str, field: QWidget | QHBoxLayout, note: str | None) -> QLabel:
        """The row `label`: `field` with `note` (muted) under it; the note label."""
        box = QWidget()
        col = QVBoxLayout(box)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(current_theme().space(4))
        if isinstance(field, QHBoxLayout):
            col.addLayout(field)
        else:
            col.addWidget(field)
        hint = note_label(note or "")
        mark(hint, "muted")
        if note is not None:  # a row with no note has no hidden label either
            col.addWidget(hint)
        col.addStretch(1)  # a taller row keeps its note under its field
        self.form.addRow(label, box)
        return hint

    def _look(self, lay: QVBoxLayout) -> None:
        self.form = QFormLayout()
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form.setVerticalSpacing(current_theme().space(8))
        lay.addLayout(self.form)
        self._heading(S.PREF_LOOK)
        self.scheme_group = QButtonGroup(self)
        row = QHBoxLayout()
        row.setSpacing(current_theme().space(16))
        self.scheme_buttons: dict[str, QRadioButton] = {}
        texts = (S.PREF_SCHEME_SYSTEM, S.PREF_SCHEME_LIGHT, S.PREF_SCHEME_DARK)
        for mode, text in zip(SCHEMES, texts, strict=True):
            button = QRadioButton(text)
            button.setObjectName(f"preferences_scheme_{mode}")
            button.setAccessibleDescription(S.PREF_SCHEME)
            self.scheme_group.addButton(button)
            self.scheme_buttons[mode] = button
            button.toggled.connect(lambda on, m=mode: self._scheme_toggled(on, m))
            row.addWidget(button)
        row.addStretch(1)
        self._row(S.PREF_SCHEME, row, None)
        self.text_size = QComboBox()
        self.text_size.setObjectName("preferences_text_size")
        for scale in TEXT_SCALES:
            words = S.PREF_TEXT_SIZE_DEFAULT if scale == 1.0 else S.PREF_TEXT_SIZE_ITEM
            self.text_size.addItem(words.format(percent=percent(scale)), scale)
        self.text_size.activated.connect(
            lambda i: self.choose_text_size(float(self.text_size.itemData(i)))
        )
        self.text_size.setAccessibleName(S.PREF_TEXT_SIZE)
        self.text_size.setAccessibleDescription(S.PREF_TEXT_SIZE_NOTE)
        size_row = QHBoxLayout()
        size_row.addWidget(self.text_size)
        size_row.addStretch(1)
        self._row(S.PREF_TEXT_SIZE, size_row, S.PREF_TEXT_SIZE_NOTE)

    def _you(self, lay: QVBoxLayout) -> None:
        self._heading(S.PREF_YOU)
        self.name = QLineEdit()
        self.name.setObjectName("preferences_name")
        self.name.setPlaceholderText(S.PREF_NAME_PLACEHOLDER)
        self.name.setMaxLength(pref.NAME_MOST)
        self.name.setAccessibleName(S.PREF_NAME)
        self.name.editingFinished.connect(lambda: self.keep_name())
        self.name_note = self._row(S.PREF_NAME, self.name, "")

    def _folders(self, lay: QVBoxLayout) -> None:
        self._heading(S.PREF_FOLDERS)
        self.standards = QLabel()
        self.standards.setObjectName("preferences_standards")
        self.standards.setWordWrap(True)
        self.standards.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mark(self.standards, "mono")
        self.standards.setAccessibleName(S.PREF_STANDARDS)
        self.standards_button = QPushButton(S.PREF_STANDARDS_CHANGE)
        self.standards_button.setAccessibleName(S.PREF_STANDARDS_CHANGE_NAME)
        self.standards_button.clicked.connect(lambda: self.change_standards())
        self.standards_default = QPushButton(S.PREF_STANDARDS_DEFAULT)
        self.standards_default.setAccessibleName(S.PREF_STANDARDS_DEFAULT_NAME)
        self.standards_default.clicked.connect(lambda: self.default_standards())
        field = self._with_buttons(self.standards, self.standards_button, self.standards_default)
        self._row(S.PREF_STANDARDS, field, S.PREF_STANDARDS_NOTE)
        self.settings = QLabel()
        self.settings.setObjectName("preferences_settings")
        self.settings.setWordWrap(True)
        self.settings.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mark(self.settings, "mono")
        self.settings.setAccessibleName(S.PREF_SETTINGS)
        self.copy_button = QPushButton(S.PREF_COPY_PATH)
        self.copy_button.setAccessibleName(S.PREF_COPY_PATH_NAME)
        self.copy_button.clicked.connect(lambda: self.copy_settings_path())
        field = self._with_buttons(self.settings, self.copy_button)
        self._row(S.PREF_SETTINGS, field, S.PREF_SETTINGS_NOTE)

    @staticmethod
    def _with_buttons(label: QLabel, *buttons: QPushButton) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(label, 1)
        for b in buttons:
            b.setAutoDefault(False)
            row.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        return box

    def _start(self, lay: QVBoxLayout) -> None:
        self._heading(S.PREF_START)
        self.learn = QCheckBox(S.PREF_LEARN)
        self.learn.setObjectName("preferences_learn")
        self.learn.toggled.connect(lambda on: self.show_learn(on))
        self.form.addRow("", self.learn)
        self._heading(S.PREF_REMEMBERED)
        self.forget_button = QPushButton(S.PREF_FORGET)
        self.forget_button.setAutoDefault(False)
        self.forget_button.clicked.connect(lambda: self.forget())
        row = QHBoxLayout()
        row.addWidget(self.forget_button)
        row.addStretch(1)
        self._row("", row, S.PREF_REMEMBERED_NOTE)

    # ---- showing -------------------------------------------------------------------------------
    def refresh(self) -> None:
        """Show the preferences as they are kept (also those changed elsewhere: the start card,
        the Team standards window)."""
        mode = pref.colour_scheme()
        button = self.scheme_buttons[mode]
        if not button.isChecked():
            button.blockSignals(True)
            button.setChecked(True)
            button.blockSignals(False)
        self._follow_theme()
        index = self.text_size.findData(pref.text_scale())
        self.text_size.setCurrentIndex(max(index, 0))
        if not self.name.hasFocus():
            self.name.setText(pref.your_name())
        login = pref.login_name()
        empty = S.PREF_NAME_NOTE_LOGIN.format(login=login) if login else S.PREF_NAME_NOTE_NO_LOGIN
        self.name_note.setText(S.PREF_NAME_NOTE.format(login=empty))
        self.name.setAccessibleDescription(self.name_note.text())
        self.standards.setText(str(standards_folder()))
        self.standards_default.setEnabled(recent.settings().contains(SETTINGS_KEY))
        self.settings.setText(str(settings_folder()))
        shown = not self.learn_hidden()
        if self.learn.isChecked() != shown:
            self.learn.blockSignals(True)
            self.learn.setChecked(shown)
            self.learn.blockSignals(False)

    def _follow_theme(self) -> None:
        """ "Follow the system" names what the system asks for now."""
        name = S.PREF_SCHEME_NAMES.get(current_theme().name, current_theme().name)
        if pref.colour_scheme() == "system":
            text = S.PREF_SCHEME_SYSTEM_NOW.format(name=name)
        else:
            text = S.PREF_SCHEME_SYSTEM
        self.scheme_buttons["system"].setText(text)

    def fit_page(self) -> None:
        """As high as the whole page needs (no scroll bar at 100 %), up to the free height of
        the screen: at a large text size the page scrolls."""
        width = max(self.width(), 680)
        screen = self.screen()
        room = 10_000
        if screen is not None:
            room = screen.availableGeometry().height() - 40  # the title bar and the borders
        self.resize(width, min(max(self.height(), 480), room))
        for _ in range(3):  # a taller window can wrap the notes in fewer lines
            self.box.activate()
            self.page_box.activate()
            extra = self.area.verticalScrollBar().maximum()
            if extra <= 0 or self.height() >= room:
                break
            self.resize(width, min(self.height() + extra, room))

    def present(self) -> None:
        self.refresh()
        super().present()

    # ---- the preferences -----------------------------------------------------------------------
    def _scheme_toggled(self, on: bool, mode: str) -> None:
        if on:
            self.choose_scheme(mode)

    def choose_scheme(self, mode: str) -> None:
        pref.set_colour_scheme(mode)
        self._follow_theme()
        button = self.scheme_buttons[mode]
        self.outcome.setText(S.PREF_OUT_SCHEME.format(scheme=button.text()))

    def choose_text_size(self, scale: float) -> None:
        pref.set_text_scale(scale)
        self.refresh()
        self.outcome.setText(S.PREF_OUT_TEXT_SIZE.format(percent=percent(pref.text_scale())))
        self.fit_page()

    def keep_name(self, text: str | None = None) -> str:
        """Keep the typed name (`text`: that one); the name kept."""
        typed = self.name.text() if text is None else text
        if pref.one_line(typed) == pref.your_name():
            if text is not None:
                self.name.setText(pref.your_name())
            return pref.your_name()
        name = pref.set_your_name(typed)
        self.name.setText(name)
        if name:
            self.outcome.setText(S.PREF_OUT_NAME.format(name=name))
        else:
            login = pref.login_name() or S.PREF_NO_LOGIN
            self.outcome.setText(S.PREF_OUT_NAME_NONE.format(login=login))
        return name

    def ask_folder(self) -> Path | None:
        """The standards folder the person chooses (None: cancelled). Tests replace it."""
        name = QFileDialog.getExistingDirectory(
            self, S.PREF_STANDARDS_TITLE, str(standards_folder())
        )
        return Path(name) if name else None

    def change_standards(self) -> bool:
        folder = self.ask_folder()
        if folder is None:
            return False
        set_standards_folder(folder)
        self._standards_set()
        return True

    def default_standards(self) -> None:
        s = recent.settings()
        s.remove(SETTINGS_KEY)
        s.sync()
        self._standards_set()

    def _standards_set(self) -> None:
        folder = standards_folder()
        self.refresh()
        self.outcome.setText(S.PREF_OUT_STANDARDS.format(folder=folder))
        self.standards_changed.emit(folder)

    def copy_settings_path(self) -> str:
        path = str(settings_folder())
        QGuiApplication.clipboard().setText(path)
        self.outcome.setText(S.PREF_OUT_COPIED.format(path=path))
        return path

    def show_learn(self, shown: bool) -> None:
        self.set_learn_hidden(not shown)
        self.outcome.setText(S.PREF_OUT_LEARN_SHOWN if shown else S.PREF_OUT_LEARN_HIDDEN)

    def forget(self) -> list[str]:
        had = pref.forget_remembered()
        if not had:
            self.outcome.setText(S.PREF_OUT_FORGOT_NONE)
        elif len(had) == 1:
            self.outcome.setText(S.PREF_OUT_FORGOT_ONE)
        else:
            self.outcome.setText(S.PREF_OUT_FORGOT.format(n=len(had)))
        return had

    def restore_defaults(self) -> None:
        """Every preference of the window back to its default; the remembered choices stay."""
        name = pref.your_name()
        pref.set_colour_scheme("system")
        pref.set_text_scale(1.0)
        pref.set_your_name("")
        self.name.setText("")
        had_folder = recent.settings().contains(SETTINGS_KEY)
        if had_folder:
            self.default_standards()
        if self.learn_hidden():
            self.set_learn_hidden(False)
        self.refresh()
        text = S.PREF_OUT_RESTORED
        if name:
            text += S.PREF_OUT_RESTORED_NAME.format(name=name)
        self.outcome.setText(text)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        """A name typed and not left with Tab or Enter is kept too."""
        self.keep_name()
        super().closeEvent(event)

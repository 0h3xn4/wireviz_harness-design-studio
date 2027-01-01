# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The home screen of the Workbench: the start card on the empty Harness tab.

It gets a person back into their work quickly and stays out of the way (Burki's home screen
rules, 2026-12-16):

- What can stop the work comes first: a missing Graphviz `dot` (Preview and Export cannot draw)
  and the kept copy of unsaved work (Restore or Delete copy).
- The recent files are the largest item: a row each, the name on the first line and the date of
  the last change and the folder on the second; a file with an autosave copy says that its
  unsaved changes are kept, a file that is gone says "not found". A click or Enter opens a row,
  and the first row holds the keyboard focus, so Enter opens the last work. The menu of a row
  (right click) pins it to the top, unpins it, takes it off the list or clears the list.
- One row of start actions with one primary action: New harness… (primary), Open… and Block
  diagram…, with the texts, icons and keys of the File menu.
- At first start (no recent files) one instruction and the complete flatsat example, to open
  with one click, instead of an empty list.
- Under the list, what the folder of the selected file has (roadmap R75): its config folder,
  its connector library and its block diagram, with one button for what is missing (Config…,
  Set library…, Create diagram), or one line when it has all three. Read from the disk when a
  row is selected, never in the background (rule 7).
- A small row to learn (Open example…, User manual) that the person can hide; both stay in
  the File and Help menus.

The card only shows and asks: the main window does the work (`hds.gui.main_window`)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import NamedTuple

import yaml
from PySide6.QtCore import QModelIndex, QPersistentModelIndex, QPoint, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QFontMetrics, QKeySequence, QPainter, QResizeEvent
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from hds.adapter import HarnessError
from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.config import ConfigError, library_folder
from hds.files import autosave_paths
from hds.gui import strings as S
from hds.gui import untitled
from hds.gui.a11y import announce
from hds.gui.appicon import logo_pixmap
from hds.gui.icons import icon, pixmap
from hds.gui.recent import settings
from hds.gui.theme import current_theme, mark
from hds.gui.theme.tokens import LOGO_SIZE
from hds.meta import MetaError, meta_path_for
from hds.yaml_writer import DocError

#: What a harness file that cannot be read raises.
OPEN_ERRORS = (DocError, HarnessError, MetaError, OSError, yaml.YAMLError, UnicodeDecodeError)

#: The settings key of the hidden row to learn.
LEARN_HIDDEN_KEY = "start_card/learn_hidden"
#: The most rows that the recent list shows without a scroll bar.
ROWS_SHOWN = 6
#: The width of the recent list, in steps of the spacing grid (12 px at 100 %).
LIST_WIDTH = 46

# the data of a row of the recent list
PATH_ROLE = Qt.ItemDataRole.UserRole
NAME_ROLE = Qt.ItemDataRole.UserRole + 1
WHEN_ROLE = Qt.ItemDataRole.UserRole + 2  # the date and the notes: never shortened
FOLDER_ROLE = Qt.ItemDataRole.UserRole + 3  # shortened in the middle when the row is narrow
PINNED_ROLE = Qt.ItemDataRole.UserRole + 4
GONE_ROLE = Qt.ItemDataRole.UserRole + 5
KIND_ROLE = Qt.ItemDataRole.UserRole + 6  # the icon: "harness" or "blocks"


def recent_text(path: Path, n: int | None = None) -> str:
    """A file of the recent list as one line (`n` None) or as File > Open recent shows it
    (`n`: its number): a block diagram by its project folder, a harness by its name and folder."""
    if path.name == BLOCKS_FILE:
        if n is None:
            return S.RECENT_BLOCKS_ITEM.format(folder=path.parent)
        return S.RECENT_BLOCKS_MENU_ITEM.format(n=n, folder=path.parent)
    if n is None:
        return S.RECENT_ITEM.format(name=path.name, folder=path.parent)
    return S.RECENT_MENU_ITEM.format(n=n, name=path.name, folder=path.parent)


def recent_name(path: Path) -> str:
    """The first line of a row: the file name, or "Block diagram: <project folder>"."""
    if path.name == BLOCKS_FILE:
        return S.RECENT_BLOCKS_NAME.format(project=path.parent.name or str(path.parent))
    return path.name


def changed_text(when: datetime, now: datetime) -> str:
    """When a file was changed last, as a person says it: today 10:41, yesterday 16:02, or the
    date (ISO, the same in every country)."""
    day = when.date()
    if day == now.date():
        return S.CHANGED_TODAY.format(time=when.strftime("%H:%M"))
    if day == (now - timedelta(days=1)).date():
        return S.CHANGED_YESTERDAY.format(time=when.strftime("%H:%M"))
    return S.CHANGED_ON.format(date=day.isoformat())


def has_autosave(path: Path) -> bool:
    """True when the Workbench kept unsaved changes of the harness `path` in an autosave copy
    (opening the file offers them)."""
    if path.name == BLOCKS_FILE:
        return False  # the block diagram is saved at each change: it has no autosave copy
    return any(p.is_file() for p in autosave_paths(path, meta_path_for(path)))


def recent_item(path: Path, pinned: bool = False, now: datetime | None = None) -> QListWidgetItem:
    """The row of `path` in the recent list. It reads the date of the file (a quick look at the
    disk; nothing is opened)."""
    name = recent_name(path)
    try:
        when = changed_text(datetime.fromtimestamp(path.stat().st_mtime), now or datetime.now())
        gone = not path.is_file()
    except OSError:
        when, gone = "", True
    notes = [S.RECENT_NOT_FOUND] if gone else [when]
    if not gone and has_autosave(path):
        notes.append(S.RECENT_AUTOSAVED)
    if pinned:
        notes.insert(0, S.RECENT_PINNED)
    when_text = S.RECENT_SEP.join(n for n in notes if n)
    item = QListWidgetItem(S.RECENT_ROW.format(name=name, when=when_text, folder=path.parent))
    item.setData(PATH_ROLE, str(path))
    item.setData(NAME_ROLE, name)
    item.setData(WHEN_ROLE, when_text)
    item.setData(FOLDER_ROLE, str(path.parent))
    item.setData(PINNED_ROLE, pinned)
    item.setData(GONE_ROLE, gone)
    item.setData(KIND_ROLE, "blocks" if path.name == BLOCKS_FILE else "harness")
    item.setToolTip(str(path))
    return item


class Setup(NamedTuple):
    """What a project folder has, for the setup lines of the start card."""

    config: bool  # config/ is there
    library: str  # "set", "none", "gone" (the folder is not there) or "bad" (library.json)
    library_text: str  # the folder of the library, or why library.json cannot be read
    diagram: bool  # system.blocks.yaml is there
    # the folder above, when this folder has neither config/ nor a diagram and the folder above
    # has one of them: the harness is in a subfolder of that project (HF5-20)
    project_above: str = ""

    @property
    def complete(self) -> bool:
        return self.config and self.library == "set" and self.diagram


def setup_of(folder: Path) -> Setup:
    """Look at `folder`: is `config/` there, does `config/library.json` name a library folder
    that is there, is `system.blocks.yaml` there. Reads `library.json` only; writes nothing."""
    config = folder / "config"
    has_config = config.is_dir()
    library, text = "none", ""
    if has_config:
        try:
            lib = library_folder(config)
        except (ConfigError, OSError, UnicodeDecodeError) as exc:
            library, text = "bad", str(exc)
        else:
            if lib is not None:
                try:
                    shown = str(lib.resolve().relative_to(folder.resolve()))
                except ValueError:
                    # outside the folder: the path as config/library.json writes it, so that
                    # `../lib_moved` keeps its `../` (HF5-20)
                    shown = _written_library(config) or str(lib)
                library, text = ("set" if lib.is_dir() else "gone"), shown
    diagram = (folder / BLOCKS_FILE).is_file()
    above = ""
    up = folder.parent
    if not has_config and not diagram and up != folder:
        if (up / "config").is_dir() or (up / BLOCKS_FILE).is_file():
            above = up.name or str(up)
    return Setup(has_config, library, text, diagram, above)


def _written_library(config: Path) -> str:
    """The `folder` of `config/library.json` as written ("" when it cannot be read)."""
    try:
        data = json.loads((config / "library.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return ""
    folder = data.get("folder") if isinstance(data, dict) else None
    return str(folder).strip() if isinstance(folder, str) else ""


class RecentDelegate(QStyledItemDelegate):
    """Paints a row of the recent list on two lines: the kind icon and the name (bold; a pin at
    the right when pinned), then the date and notes and the folder (shortened in the middle)."""

    ICON = 20

    def _pad(self) -> int:
        return current_theme().space(8)

    def _fonts(self, base: QFont) -> tuple[QFont, QFont]:
        bold = QFont(base)
        bold.setWeight(QFont.Weight.DemiBold)
        return bold, QFont(base)

    def sizeHint(  # noqa: N802 (Qt name)
        self, option: QStyleOptionViewItem, index: QModelIndex | QPersistentModelIndex
    ) -> QSize:
        bold, small = self._fonts(option.font)
        pad = self._pad()
        top, below = QFontMetrics(bold), QFontMetrics(small)
        text = max(
            top.horizontalAdvance(str(index.data(NAME_ROLE) or "")) + self.ICON,
            below.horizontalAdvance(
                f"{index.data(WHEN_ROLE) or ''}{S.RECENT_SEP}{index.data(FOLDER_ROLE) or ''}"
            ),
        )
        height = top.height() + below.height() + pad // 2
        return QSize(self.ICON + 3 * pad + text, max(height, self.ICON) + 2 * pad)

    def paint(
        self,
        painter: QPainter,
        option: QStyleOptionViewItem,
        index: QModelIndex | QPersistentModelIndex,
    ) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.text = ""
        widget = opt.widget
        style = widget.style() if widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, widget)
        theme = current_theme()
        pad = self._pad()
        rect: QRect = opt.rect.adjusted(pad, pad, -pad, -pad)
        bold, small = self._fonts(opt.font)
        top, below = QFontMetrics(bold), QFontMetrics(small)
        gone = bool(index.data(GONE_ROLE))
        painter.save()
        kind = str(index.data(KIND_ROLE) or "harness")
        y_icon = rect.top() + (top.height() - self.ICON) // 2
        icon(kind, "text.muted" if gone else "text.secondary").paint(
            painter, QRect(rect.left(), y_icon, self.ICON, self.ICON)
        )
        x = rect.left() + self.ICON + pad
        width = rect.right() - x
        pin = 0
        if index.data(PINNED_ROLE):
            pin = self.ICON
            icon("pin", "accent").paint(
                painter, QRect(rect.right() - pin, y_icon, self.ICON, self.ICON)
            )
        painter.setFont(bold)
        painter.setPen(theme.color("text.muted" if gone else "text.primary"))
        name = top.elidedText(
            str(index.data(NAME_ROLE) or ""), Qt.TextElideMode.ElideRight, width - pin - pad
        )
        painter.drawText(
            QRect(x, rect.top(), width - pin, top.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            name,
        )
        painter.setFont(small)
        painter.setPen(theme.color("text.secondary"))
        when = str(index.data(WHEN_ROLE) or "")
        folder = str(index.data(FOLDER_ROLE) or "")
        head = f"{when}{S.RECENT_SEP}" if when else ""
        room = width - below.horizontalAdvance(head)
        line = head + below.elidedText(folder, Qt.TextElideMode.ElideMiddle, max(room, 0))
        painter.drawText(
            QRect(x, rect.top() + top.height() + pad // 2, width, below.height()),
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            line,
        )
        painter.restore()


class WrapLabel(QLabel):
    """A word-wrapped label of a fixed width whose height is that of its text at that width.
    Put into the card with an alignment, a plain QLabel was asked for its height at the width
    of the card, where the text fits on one line, and kept that height at its own narrower
    width: the second line of the first-start instruction was cut off (WALK-01: 552 x 16 for a
    text of 552 x 32)."""

    def heightForWidth(self, width: int) -> int:  # noqa: N802 (Qt name)
        return super().heightForWidth(min(width, self.maximumWidth()))


class RecentList(QListWidget):
    """The recent list: as tall as its rows (up to `ROWS_SHOWN`), and shorter, down to two rows,
    when the window is low (a laptop at 150 %): the start actions below it stay on the screen."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.rows_height = 0

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        hint = super().sizeHint()
        return QSize(hint.width(), self.rows_height or hint.height())


def _key(sequence: QKeySequence | QKeySequence.StandardKey | str) -> str:
    """The text of a key as this system writes it (Ctrl+N)."""
    return QKeySequence(sequence).toString(QKeySequence.SequenceFormat.NativeText)


def _button(name: str, text: str, key: str = "", *, ghost: bool = False) -> QPushButton:
    """A button of the start card; its key (if any) follows its text, its accessible name is
    the text alone."""
    button = QPushButton(icon(name), S.START_WITH_KEY.format(text=text, key=key) if key else text)
    button.setAccessibleName(text)
    if ghost:
        mark(button, "ghost")
    return button


class StartCard(QWidget):
    """Shown on the Harness tab while the document is empty."""

    # the menu of a row of the recent list
    pin_requested = Signal(Path, bool)  # the file, True: pin, False: unpin
    remove_requested = Signal(Path)
    clear_requested = Signal()
    # the buttons of the setup lines: the folder of the selected file
    config_requested = Signal(Path)
    library_requested = Signal(Path)
    diagram_requested = Signal(Path)
    learn_hidden_changed = Signal(bool)  # the row to learn was hidden (True) or shown again

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("start-card")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        theme = current_theme()
        width = theme.space(12) * LIST_WIDTH
        box = QVBoxLayout(self)
        box.setSpacing(theme.space(12))
        box.addStretch(1)
        logo = QLabel()
        logo.setPixmap(logo_pixmap(LOGO_SIZE, self.devicePixelRatioF()))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(logo)

        # what can stop the work: Graphviz is missing (checked after the window shows)
        self.status_box = QWidget()
        self.status_box.setObjectName("start_status")
        status = QHBoxLayout(self.status_box)
        status.setContentsMargins(0, 0, 0, 0)
        sign = QLabel()
        sign.setPixmap(pixmap("warning", 16, theme.color("status.caution")))
        self.status_label = WrapLabel(S.START_NO_DOT)
        self.status_label.setWordWrap(True)
        self.status_label.setFixedWidth(width - theme.space(8) * 4)
        status.addStretch(1)
        status.addWidget(sign, 0, Qt.AlignmentFlag.AlignTop)
        status.addWidget(self.status_label)
        status.addStretch(1)
        self.status_box.setVisible(False)
        box.addWidget(self.status_box)

        # unsaved work of an untitled harness that a Workbench kept (AUD-34): offered first,
        # restored only when the person asks
        self.kept_box = QWidget()
        self.kept_box.setObjectName("kept_work")
        kept = QVBoxLayout(self.kept_box)
        kept.setContentsMargins(0, 0, 0, 0)
        self.kept_label = WrapLabel()
        self.kept_label.setWordWrap(True)
        self.kept_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.kept_label.setFixedWidth(width)  # a fixed width: its height fits
        self.restore_button = QPushButton(icon("recent"), S.RESTORE_KEPT)
        self.delete_kept_button = QPushButton(icon("delete"), S.DELETE_KEPT)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self.restore_button)
        buttons.addWidget(self.delete_kept_button)
        buttons.addStretch(1)
        kept.addWidget(self.kept_label, 0, Qt.AlignmentFlag.AlignHCenter)
        kept.addLayout(buttons)
        box.addWidget(self.kept_box)
        # the windows whose typed text the last session end could not keep (CHKH-06)
        self.dropped_label = WrapLabel()
        self.dropped_label.setObjectName("dropped_drafts")
        self.dropped_label.setWordWrap(True)
        self.dropped_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dropped_label.setFixedWidth(width)
        self.dropped_label.setVisible(False)
        box.addWidget(self.dropped_label, 0, Qt.AlignmentFlag.AlignHCenter)

        # first start: one instruction and an example that works at once (no empty list)
        self.intro = WrapLabel(S.START_FIRST)
        self.intro.setObjectName("start_intro")
        self.intro.setWordWrap(True)
        self.intro.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.intro.setFixedWidth(width)
        box.addWidget(self.intro, 0, Qt.AlignmentFlag.AlignHCenter)
        self.sample_box = QWidget()
        self.sample_box.setObjectName("start_sample")
        sample = QVBoxLayout(self.sample_box)
        sample.setContentsMargins(0, 0, 0, 0)
        self.sample_label = WrapLabel()
        self.sample_label.setWordWrap(True)
        self.sample_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sample_label.setFixedWidth(width)  # a fixed width: its height fits
        mark(self.sample_label, "muted")
        self.sample_button = _button("example", S.START_SAMPLE)
        self.sample_button.setObjectName("start_open_sample")
        sample.addWidget(self.sample_label, 0, Qt.AlignmentFlag.AlignHCenter)
        sample.addWidget(self.sample_button, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.sample_box, 0, Qt.AlignmentFlag.AlignHCenter)
        self.has_sample = False

        # the recent files: the largest item; nothing opens until the person chooses one
        self.recent_label = QLabel(S.RECENT_FILES)
        mark(self.recent_label, "heading")
        self.recent_label.setFixedWidth(width)
        self.recent_list = RecentList()
        self.recent_list.setObjectName("recent_files")
        self.recent_list.setAccessibleName(S.RECENT_FILES)
        self.recent_list.setItemDelegate(RecentDelegate(self.recent_list))
        # a long path is shortened in the middle (whole in the tooltip): no sideways scroll bar
        # over the last row (VIS-10)
        self.recent_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.recent_list.setFixedWidth(width)
        self.recent_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.recent_list.customContextMenuRequested.connect(self._row_menu_at)
        box.addWidget(self.recent_label, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.recent_list, 0, Qt.AlignmentFlag.AlignHCenter)
        self._make_setup(box, width)
        self.recent_list.currentRowChanged.connect(lambda _row: self.show_setup())

        # the start actions: one primary, the others beside it, with the keys of the File menu
        sk = QKeySequence.StandardKey
        self.new_button = _button("new", S.START_NEW, _key(sk.New))
        self.new_button.setObjectName("start_new")
        mark(self.new_button, "primary")
        self.new_button.setIcon(icon("new", "accent.text"))
        self.open_button = _button("open", S.START_OPEN, _key(sk.Open))
        self.open_button.setObjectName("start_open")
        self.blocks_button = _button("blocks", S.START_BLOCKS, _key("Ctrl+Shift+B"))
        self.blocks_button.setObjectName("start_block_diagram")
        self.blocks_button.setToolTip(S.START_BLOCKS_TIP)
        actions = QHBoxLayout()
        actions.addStretch(1)
        for b in (self.new_button, self.open_button, self.blocks_button):
            actions.addWidget(b)
        actions.addStretch(1)
        box.addLayout(actions)

        # to learn: small, at the bottom, and it can be hidden (both stay in File and Help)
        self.learn_box = QWidget()
        self.learn_box.setObjectName("start_learn")
        learn = QHBoxLayout(self.learn_box)
        learn.setContentsMargins(0, 0, 0, 0)
        self.example_button = _button("example", S.START_EXAMPLE, ghost=True)
        self.example_button.setObjectName("start_open_example")
        self.example_button.setToolTip(S.START_EXAMPLE_TIP)
        self.help_button = _button("help", S.START_HELP, _key(sk.HelpContents), ghost=True)
        self.help_button.setObjectName("start_getting_started")
        self.hide_learn_button = QPushButton(S.START_HIDE_LEARN)
        self.hide_learn_button.setObjectName("start_hide_learn")
        self.hide_learn_button.setToolTip(S.START_HIDE_LEARN_TIP)
        mark(self.hide_learn_button, "ghost")
        mark(self.hide_learn_button, "muted")
        self.hide_learn_button.clicked.connect(lambda: self.set_learn_hidden(True))
        learn.addStretch(1)
        for b in (self.example_button, self.help_button, self.hide_learn_button):
            learn.addWidget(b)
        learn.addStretch(1)
        box.addWidget(self.learn_box)
        box.addStretch(2)
        self.learn_box.setVisible(not learn_hidden())
        self.set_recent([])
        self.set_kept([])

    # ---- what the card shows ------------------------------------------------------------------
    def set_graphviz(self, available: bool, why: str = "") -> None:
        """Say that Preview and Export cannot draw when Graphviz `dot` is missing, or `why`
        (a folder whose name Graphviz cannot read, R217)."""
        text = why or S.START_NO_DOT
        new = not available and (self.status_box.isHidden() or text != self.status_label.text())
        self.status_label.setText(text)
        self.status_box.setVisible(not available)
        if new:
            # said once when it shows: the label takes no focus, so a screen reader user never
            # heard that Preview and Export cannot draw (A11Y4-06)
            announce(self.status_label, text)

    def set_sample(self, about: str | None) -> None:
        """The example of the first start (`about`: what it is; None: there is none)."""
        self.has_sample = about is not None
        label = self.sample_label
        label.setText(S.START_SAMPLE_TEXT.format(about=about or ""))
        label.setMinimumHeight(label.heightForWidth(label.width()))
        self._first_start(self.recent_list.count() == 0)

    def set_kept(self, copies: list[untitled.Kept]) -> None:
        """Offer the newest kept copy of unsaved work (hidden when there is none)."""
        if copies:
            first = copies[0]
            try:
                n = len(first.load().connectors)
                what = S.KEPT_WHAT.format(n=n)
            except OPEN_ERRORS:
                what = first.copies[0].name
            if first.origin is not None:  # the file that the work belongs to (V645-E-04)
                what += S.KEPT_ORIGIN.format(name=first.origin.name, folder=first.origin.parent)
            if len(copies) > 1:
                more = len(copies) - 1
                what += S.KEPT_ONE_MORE if more == 1 else S.KEPT_MORE.format(n=more)
            when = first.when.strftime("%Y-%m-%d %H:%M")
            self.kept_label.setText(S.KEPT_TEXT.format(when=when, what=what))
            label = self.kept_label  # a wrapped text: the height its lines need
            label.setMinimumHeight(label.heightForWidth(label.width()))
        self.kept_box.setVisible(bool(copies))

    def set_dropped(self, names: list[str]) -> None:
        """Name the windows whose typed text the last session end could not keep (CHKH-06;
        hidden when none): the harness has its copy, these windows have none."""
        label = self.dropped_label
        label.setText(S.SESSION_DROPPED.format(names=", ".join(names)) if names else "")
        if names:
            label.setMinimumHeight(label.heightForWidth(label.width()))
        label.setVisible(bool(names))

    def set_recent(self, files: list[Path], pinned: list[Path] | None = None) -> None:
        """Show the recent files, the pinned ones marked (the list hides when there are none:
        the first start shows the example instead)."""
        pins = set(pinned or [])
        self.recent_list.clear()
        now = datetime.now()
        for f in files:
            self.recent_list.addItem(recent_item(f, f in pins, now))
        rows = max(1, min(len(files), ROWS_SHOWN))
        lst = self.recent_list
        frame, row = 2 * lst.frameWidth(), lst.sizeHintForRow(0)
        lst.rows_height = row * rows + frame
        lst.setMinimumHeight(row * min(rows, 2) + frame)
        lst.setMaximumHeight(lst.rows_height)
        lst.updateGeometry()
        for w in (self.recent_label, self.recent_list):
            w.setVisible(bool(files))
        self.recent_list.setCurrentRow(0 if files else -1)  # the last work: Enter opens it
        self._first_start(not files)
        self.show_setup()

    # ---- the setup lines ----------------------------------------------------------------------
    def _make_setup(self, box: QVBoxLayout, width: int) -> None:
        theme = current_theme()
        self.setup_box = QWidget()
        self.setup_box.setObjectName("start_setup")
        self.setup_box.setFixedWidth(width)
        lines = QVBoxLayout(self.setup_box)
        lines.setContentsMargins(0, 0, 0, 0)
        lines.setSpacing(theme.space(4))
        self.setup_head = QLabel()
        mark(self.setup_head, "muted")
        lines.addWidget(self.setup_head)
        self.setup_rows: dict[str, tuple[QLabel, QLabel, QPushButton | None]] = {}
        buttons = {
            "config": (S.START_SETUP_CONFIG_BUTTON, S.START_SETUP_CONFIG_TIP, "config"),
            "library": (S.START_SETUP_LIBRARY_BUTTON, S.START_SETUP_LIBRARY_TIP, "library"),
            "diagram": (S.START_SETUP_DIAGRAM_BUTTON, S.START_SETUP_DIAGRAM_TIP, "blocks"),
        }
        for key in ("all", "config", "library", "diagram"):
            row = QHBoxLayout()
            row.setSpacing(theme.space(8))
            sign = QLabel()
            text = QLabel()
            text.setWordWrap(True)
            row.addWidget(sign, 0, Qt.AlignmentFlag.AlignVCenter)
            row.addWidget(text, 1)
            button = None
            if key in buttons:
                label, tip, name = buttons[key]
                button = QPushButton(icon(name), label)
                button.setObjectName(f"start_setup_{key}")
                button.setToolTip(tip)
                mark(button, "ghost")
                button.clicked.connect(lambda _c=False, k=key: self._setup_clicked(k))
                row.addWidget(button, 0, Qt.AlignmentFlag.AlignVCenter)
            holder = QWidget()
            holder.setObjectName(f"start_setup_row_{key}")
            holder.setLayout(row)
            row.setContentsMargins(0, 0, 0, 0)
            lines.addWidget(holder)
            self.setup_rows[key] = (sign, text, button)
        # every line as tall as a line with its button, also when the button is hidden: even
        # gaps between the lines (VIS3-15)
        tall = 0
        for _sign, _text, button in self.setup_rows.values():
            if button is not None:
                button.ensurePolished()
                tall = max(tall, button.sizeHint().height())
        for _sign, text, _button in self.setup_rows.values():
            text.parentWidget().setMinimumHeight(tall)  # type: ignore[union-attr]
        self.setup_folder: Path | None = None
        self.setup_wanted = False  # a row is selected and its folder was read
        # the lines never make the window taller: they show when the card has room for them
        # with the recent list at its full height (`_fit_setup`), so a low window (a laptop at
        # 150 %) keeps the recent files and the start actions in sight
        self.setup_box.setMinimumHeight(1)
        self.setup_box.setVisible(False)
        # in a row of its own, so that the card asks the height of the wrapped lines at the
        # width of the box: asked at the width of the card, a long line got one text row and
        # was cut in half (seen on the 6.30 screenshot of the start card)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.setup_box)
        row.addStretch(1)
        box.addLayout(row)

    def show_setup(self) -> Setup | None:
        """Show what the folder of the selected recent file has (hidden with no row, or for a
        file that is gone). Returns what was found."""
        item = self.recent_list.currentItem()
        if item is None or item.data(GONE_ROLE):
            self.setup_folder = None
            self.setup_wanted = False
            self._fit_setup()
            return None
        path = Path(str(item.data(PATH_ROLE)))
        folder = path.parent
        state = setup_of(folder)
        self.setup_folder = folder
        name = folder.name or str(folder)
        self.setup_head.setText(self._head_text(name))
        self.setup_head.setToolTip(str(folder))
        self.setup_head.setVisible(not state.complete)
        theme = current_theme()
        good = pixmap("pass", 16, theme.color("status.normal"))
        missing = pixmap("not-checked", 16, theme.color("text.secondary"))
        caution = pixmap("warning", 16, theme.color("status.caution"))
        if state.project_above:
            # a harness in a subfolder of a project: offer nothing that would make a second
            # project here (HF5-20)
            self.setup_head.setVisible(False)
            for key, (sign, label, button) in self.setup_rows.items():
                if key == "all":
                    sign.setPixmap(caution)
                    text = S.START_SETUP_ABOVE.format(above=state.project_above, folder=name)
                    label.setText(text)
                    label.setToolTip(str(folder.parent))
                label.parentWidget().setVisible(key == "all")  # type: ignore[union-attr]
                if button is not None:
                    button.setVisible(False)
            self.setup_wanted = True
            self._fit_setup()
            return state
        if state.library == "set":
            library = (good, S.START_SETUP_LIBRARY.format(folder=state.library_text))
        elif state.library == "gone":
            library = (caution, S.START_SETUP_LIBRARY_GONE.format(folder=state.library_text))
        elif state.library == "bad":  # the error in the tooltip: one line like the others
            library = (caution, S.START_SETUP_LIBRARY_BAD)
        else:
            library = (missing, S.START_SETUP_NO_LIBRARY)
        shown = {
            "all": (good, S.START_SETUP_ALL.format(folder=name), state.complete),
            "config": (
                *(
                    (good, S.START_SETUP_CONFIG)
                    if state.config
                    else (missing, S.START_SETUP_NO_CONFIG)
                ),
                not state.complete,
            ),
            "library": (*library, not state.complete),
            "diagram": (
                *(
                    (good, S.START_SETUP_DIAGRAM)
                    if state.diagram
                    else (missing, S.START_SETUP_NO_DIAGRAM)
                ),
                not state.complete,
            ),
        }
        needed = {
            "config": not state.config,
            "library": state.library != "set",
            "diagram": not state.diagram,
        }
        tips = {"library": S.START_SETUP_LIBRARY_BAD_TIP.format(error=state.library_text)}
        for key, (sign_pm, text, visible) in shown.items():
            sign, label, button = self.setup_rows[key]
            sign.setPixmap(sign_pm)
            label.setText(text)
            label.setToolTip(tips[key] if key in tips and state.library == "bad" else text)
            label.parentWidget().setVisible(visible)  # type: ignore[union-attr]
            if button is not None:
                button.setVisible(needed[key])
        self.setup_wanted = True
        self._fit_setup()
        return state

    def _head_text(self, name: str) -> str:
        """ "In the folder <name>:" in one line of the setup box: a long name is shortened in
        the middle, so that the line keeps its colon (VIS3-14; the whole path is the tooltip)."""
        metrics = self.setup_head.fontMetrics()
        room = self.setup_box.width() - metrics.horizontalAdvance(
            S.START_SETUP_HEAD.format(folder="")
        )
        short = metrics.elidedText(name, Qt.TextElideMode.ElideMiddle, max(room, 0))
        return S.START_SETUP_HEAD.format(folder=short)

    def _fit_setup(self) -> None:
        """Show the setup lines when a row is selected and the card has room for them; else hide
        them (they never stretch the window). The room is counted with the recent list at its
        smallest (two rows): the layout first takes the space around the logo, then shortens
        the list, so that a laptop window of 1366×768 keeps the lines (VIS3-02)."""
        box = self.setup_box
        layout = self.layout()
        if not self.setup_wanted or layout is None:
            box.setVisible(False)
            return
        need = layout.sizeHint().height()
        lst = self.recent_list
        if lst.isVisible() or lst.isVisibleTo(self):
            need -= max(0, lst.sizeHint().height() - lst.minimumHeight())
        if not box.isVisible():
            need += layout.spacing() + box.sizeHint().height()
        box.setVisible(self.height() >= need)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self._fit_setup()

    def _setup_clicked(self, key: str) -> None:
        folder = self.setup_folder
        if folder is None:
            return
        {
            "config": self.config_requested,
            "library": self.library_requested,
            "diagram": self.diagram_requested,
        }[key].emit(folder)

    def _first_start(self, first: bool) -> None:
        self.intro.setVisible(first)
        sample = first and self.has_sample
        self.sample_box.setVisible(sample)
        # the example above takes the place of Open example… (one way to it, a small card), and
        # a new user keeps the row to learn: Hide comes with the first recent file
        self.example_button.setVisible(not sample)
        self.hide_learn_button.setVisible(not first)

    def focus_first(self) -> bool:
        """Give the keyboard focus to the recent list (its current row: the last work), so that
        Enter opens it. False when the list is empty."""
        if not self.recent_list.count():
            return False
        if self.recent_list.currentRow() < 0:
            self.recent_list.setCurrentRow(0)
        self.recent_list.setFocus(Qt.FocusReason.OtherFocusReason)
        return True

    # ---- the row to learn ---------------------------------------------------------------------
    def set_learn_hidden(self, hidden: bool) -> None:
        """Hide (or show again) the row to learn; the choice is remembered. Help > Example and
        manual on the start card shows it again (REC-20: Hide had no way back)."""
        s = settings()
        s.setValue(LEARN_HIDDEN_KEY, hidden)
        s.sync()
        self.learn_box.setVisible(not hidden)
        self.learn_hidden_changed.emit(hidden)

    # ---- the menu of a row --------------------------------------------------------------------
    def row_menu(self, row: int) -> QMenu | None:
        """The menu of the row `row` of the recent list: Pin to top or Unpin, Remove from list,
        Clear list (the pinned files stay)."""
        item = self.recent_list.item(row)
        if item is None:
            return None
        path = Path(str(item.data(PATH_ROLE)))
        menu = QMenu(self)
        menu.setObjectName("recent_row_menu")
        if item.data(PINNED_ROLE):
            unpin = menu.addAction(S.RECENT_UNPIN)
            unpin.triggered.connect(lambda _c=False: self.pin_requested.emit(path, False))
        else:
            pin = menu.addAction(icon("pin"), S.RECENT_PIN)
            pin.triggered.connect(lambda _c=False: self.pin_requested.emit(path, True))
        remove = menu.addAction(icon("delete"), S.RECENT_REMOVE)
        remove.triggered.connect(lambda _c=False: self.remove_requested.emit(path))
        menu.addSeparator()
        clear = menu.addAction(S.CLEAR_LIST_KEEP_PINS)
        clear.triggered.connect(lambda _c=False: self.clear_requested.emit())
        return menu

    def _row_menu_at(self, pos: QPoint) -> None:
        index = self.recent_list.indexAt(pos)
        if not index.isValid():
            return
        menu = self.row_menu(index.row())
        if menu is not None:
            menu.exec(self.recent_list.viewport().mapToGlobal(pos))


def learn_hidden() -> bool:
    """True when the person hid the row to learn of the start card."""
    value = settings().value(LEARN_HIDDEN_KEY, False)
    return value is True or str(value).lower() == "true"

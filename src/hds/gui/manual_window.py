# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Help > User manual (F1): the user manual inside the Workbench (roadmap R75).

A window with a search box, the contents list (the chapters and their sections) and the page.
The pages are the Markdown files of `hds.manual` (copies of `docs/` in the package), drawn by Qt
with no HTML (raw HTML of a page shows as text) and no network: a picture is read from the
package only, and a link to a web page is never opened (rule 6): a click copies its address and
the line under the page says so. A link to another page or section of the manual goes there;
Back and Forward (Alt+Left, Alt+Right) go back the way the person came.

F1 opens the manual at the part about where the person is: the tab of the main window
(`MainWindow.help_topic`), or the window in front (`window_topic`, through the F1 shortcut that
`HelpKey` gives each window of the main window, because a window of its own does not see the F1
key of the main window)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QFocusEvent,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QKeySequence,
    QMouseEvent,
    QPixmap,
    QResizeEvent,
    QShortcut,
    QShowEvent,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
    QTextOption,
    QTextTable,
    QWheelEvent,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTextEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds import manual
from hds.gui import strings as S
from hds.gui.a11y import announce, screen_reader_running
from hds.gui.dialogs import Dialog, note_label
from hds.gui.text_view import WINDOWS
from hds.gui.theme import current_theme

#: Markdown as GitHub writes it, with raw HTML shown as text: a page holds no HTML for Qt to
#: read (no <img src=...> that could name a remote file), and a word in angle brackets such as
#: `<project folder>` stays visible.
MARKDOWN = QTextDocument.MarkdownFeature(
    QTextDocument.MarkdownFeature.MarkdownDialectGitHub.value
    | QTextDocument.MarkdownFeature.MarkdownNoHTML.value
)
#: The pictures of `docs/images` are taken at a scale of 2 (docs-shots): drawn at half their
#: pixels they have the size of the real window, and stay sharp on a 200 % screen.
PICTURE_SCALE = 2.0
#: A page this many pixels wider than the view gets no sideways scroll bar (VIS3-18).
SIDEWAYS_SLACK = 2
#: Where an item of the contents list goes: (file, anchor).
TOPIC = Qt.ItemDataRole.UserRole
#: The deepest heading level that the contents list shows.
CONTENTS_DEPTH = 3
#: The page keeps room for this many characters beside the contents list (VIS6-14).
PAGE_CHARS = 60

Topic = tuple[str, str]  # (file of the chapter, anchor; "" for its top)

# ---- where F1 goes --------------------------------------------------------------------------
_GS = "GETTING_STARTED.md"
_BF = "BLOCKS_FORMAT.md"
_MF = "META_FORMAT.md"

#: The part of the manual for each tab of the main window (and the start card).
TAB_TOPICS: dict[str, Topic] = {
    "start": (manual.FIRST, ""),
    "system": (_GS, "part-c-the-block-diagram-for-systems-engineers"),
    "system_empty": (manual.FIRST, "plan-the-system"),  # no project on the System tab yet
    # the focus in Propose harnesses…, the panel beside the canvas (HF10-13)
    "propose": (_BF, "propose-harnesses"),
    "harness": (_GS, "part-a-the-workbench"),
    "overview": (_GS, "see-the-connection-overview"),  # View > Connection overview (HF6-22)
    "wires": (_GS, "add-the-wires"),
    "pin_matrix": (_GS, "review-the-pin-matrix"),
    "preview": (_GS, "export"),
}

#: The part of the manual for each window of the Workbench, by the name of its class (a
#: subclass takes the part of its base). A window that is not here opens the Quick start.
WINDOW_TOPICS: dict[str, Topic] = {
    "PreferencesDialog": (_GS, "start-the-workbench"),  # Edit > Preferences…, item 8 there
    "AddConnectorDialog": (_GS, "add-two-connectors"),
    "CheckDialog": (_GS, "check-the-rules"),
    "ConfigDialog": (_GS, "give-the-config-folder"),
    "FamilyPickDialog": (_GS, "give-the-config-folder"),  # Add MPNs to families (VIS4-14)
    "ValueEditor": (_GS, "give-the-config-folder"),  # Edit… of a list or mapping (REC-08)
    "PartListDialog": (_GS, "give-the-config-folder"),  # Parts list… (REC-06)
    "ConnectDialog": (_GS, "connect-two-connectors-by-signal-names"),
    "ConnectPinsDialog": (_GS, "add-the-wires"),
    "DeviceWindow": (_GS, "add-the-connectors-of-a-device"),
    "DevicePinsWindow": (_GS, "redundant-pairs-lines-and-link-sums"),  # Pins of OBC… (R155)
    # Pins of IF-5… (R202): its user page is the subsection See the pins of one link (R207)
    "LinkPinsWindow": (_GS, "see-what-the-harnesses-implement"),
    "ExampleDialog": ("EXAMPLES.md", "use-an-example"),
    "ExportDialog": (_GS, "export"),
    "FieldsDialog": (_BF, "your-own-fields"),
    "FindDialog": (_GS, "find-an-item-and-show-a-part-of-the-harness"),
    "GoToDialog": (_GS, "work-on-a-big-diagram"),
    "HarnessFieldsDialog": (_MF, "own-fields-of-a-harness"),
    "IcdDialog": (_GS, "check-against-the-icd"),
    "ImportListDialog": (_BF, "import-a-changed-list"),
    "KicadImportDialog": (_GS, "add-the-connectors-of-a-device"),
    "LibraryWindow": (_GS, "add-a-connector-from-the-library"),
    "ManyHarnessDialog": (_BF, "connect-the-dots-status-and-new-harnesses"),
    "CompareDialog": (_BF, "propose-harnesses"),  # of Propose harnesses… (R222)
    "NewDeviceDialog": (_GS, "add-the-connectors-of-a-device"),
    "NewHarnessDialog": (_GS, "start-the-workbench"),
    "PinTableDialog": (_GS, "edit-pins-cables-and-shields"),
    "ColumnPickDialog": (_GS, "edit-pins-cables-and-shields"),  # Paste with columns (R104)
    "ProjectPartsDialog": (_GS, "choose-a-part"),
    "SignalRenameDialog": (_GS, "give-the-pins-their-signals"),  # Edit > Rename signal… (R179)
    "ProjectReportDialog": (_GS, "write-the-project-report"),
    "RetestDialog": (_GS, "export"),  # File > Retest list… (R168), told under Export
    "ProjectDiffDialog": ("CLI.md", "harness-design-studio-diff"),  # R181, diff --project
    "ProjectUpdateDialog": (_GS, "keep-connectors-in-step-with-the-library"),
    "RequirementsDialog": (_GS, "list-the-requirements-of-the-project"),
    "ChangeRegisterDialog": (_GS, "record-what-changed"),  # HF7-19
    "JointDialog": (_GS, "add-a-solder-joint"),
    "StandardsDialog": (_GS, "save-and-apply-a-team-standard"),
    "TypesDialog": (_GS, "add-your-own-types"),
    "WaiveDialog": (_GS, "correct-or-waive-a-warning"),
    # HF5-21: the windows that opened the top of the Quick start
    "ProjectExportDialog": (_GS, "export-every-harness-of-the-project"),
    "CommandSearch": (_GS, "start-the-workbench"),  # Help > Find command… is described there
    "LinkHarnessDialog": (_GS, "build-the-harnesses-from-the-diagram-ait"),
    "CopiesDialog": (_BF, "draw-and-edit-on-the-system-tab"),
    "InsertSubsystemDialog": (_BF, "draw-and-edit-on-the-system-tab"),
    "PortDialog": (_BF, "ports-the-connectors-of-a-block"),
    "EntryDialog": (_GS, "add-your-own-types"),
    "FieldForm": (_BF, "your-own-fields"),
    "HarnessFieldForm": (_MF, "own-fields-of-a-harness"),
    "SaveForm": (_GS, "save-and-apply-a-team-standard"),
}

#: The part of the manual for a window of a class that many windows share (`TextDialog`,
#: `ReportDialog`), by its title.
TITLE_TOPICS: dict[str, Topic] = {
    S.BLK_CHECK_TITLE: (_GS, "see-what-the-harnesses-implement"),  # Check of the System tab
    S.ABOUT_TITLE: (manual.FIRST, ""),
}

#: The windows that need no part of their own: bases of other windows, the manual itself, and
#: the message box (F1 there opens the part of the window it asks for, `HelpKey.topic_of`).
#: A test holds every window class of `hds.gui` to `WINDOW_TOPICS` or this list (HF5-21).
NO_TOPIC = frozenset(
    {
        "Dialog",
        "ListSearch",
        "TextDialog",
        "ReportDialog",  # a part by its title, as TextDialog (A11Y-100: Check of the System tab)
        "ManualWindow",
        "PictureWindow",
        "_Ask",
        "MessageBox",
    }
)


def window_topic(window: QWidget) -> Topic:
    """The part of the manual about the window `window` (the Quick start for any other)."""
    if type(window).__name__ not in WINDOW_TOPICS and window.windowTitle() in TITLE_TOPICS:
        return TITLE_TOPICS[window.windowTitle()]
    for cls in type(window).__mro__:
        if cls.__name__ in WINDOW_TOPICS:
            return WINDOW_TOPICS[cls.__name__]
    return (manual.FIRST, "")


class Page(QTextEdit):
    """The page of the manual: Markdown with no HTML; pictures from the package only; a link
    goes to the window (`ManualWindow.follow`), never to the system.

    A read-only text field with a caret, not a `QTextBrowser`: Qt gives a text browser the role
    of a label (static text) with no caret, so NVDA said only "Page of the manual" and Orca
    "Page of the manual label", and the arrows read nothing (W422-01). A read-only text field
    is read line by line with the arrows, as the About text is (A11Y4-09). The browser's link
    keys are kept: Tab and Shift+Tab select the next and the previous link of the page (and
    leave the page after the last one), Enter follows the link at the caret; a click follows a
    link too. `anchorClicked` and `highlighted` are the signals of a text browser."""

    anchorClicked = Signal(QUrl)  # noqa: N815 (Qt name)
    highlighted = Signal(QUrl)

    def __init__(self, folder: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("manual_page")
        self.folder = folder
        self.setReadOnly(True)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextBrowserInteraction
            | Qt.TextInteractionFlag.TextSelectableByKeyboard
        )
        self.document().setUndoRedoEnabled(False)
        self._pictures: list[tuple[int, QImage]] = []  # (position, picture) of the page
        self._fitted = -1  # the width the pictures were fitted to
        self._hovered = ""  # the link under the mouse
        self._pressed = ""  # the link under the mouse when the button went down
        # the section shown at the top, until the person scrolls: a new width (the window
        # resized, the pictures fitted) moves the text, and the section stays in view
        self.pinned = ""
        self.verticalScrollBar().actionTriggered.connect(self._unpin)
        # a code line (a sample command output) wraps in the window instead of making the
        # whole page scroll sideways; a page 1 or 2 px too wide gets no scroll bar (VIS3-18)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.horizontalScrollBar().rangeChanged.connect(self._trim_sideways)
        self.viewport().setMouseTracking(True)
        self.picture_window: PictureWindow | None = None

    # ---- links, as a text browser has them -------------------------------------------------
    def link_at_cursor(self) -> str:
        """The address of the link at the caret, or of the link selected by Tab ("": none)."""
        cursor = self.textCursor()
        if cursor.hasSelection():
            probe = QTextCursor(self.document())
            probe.setPosition(cursor.selectionStart() + 1)
            href = probe.charFormat().anchorHref()
            if href:
                return href
        for position in (cursor.position() + 1, cursor.position()):
            probe = QTextCursor(self.document())
            probe.setPosition(min(position, self.document().characterCount() - 1))
            href = probe.charFormat().anchorHref()
            if href:
                return href
        return ""

    def _links(self) -> list[tuple[int, int, str]]:
        """Each link of the page: (start, end, address), in the order of the text."""
        out: list[tuple[int, int, str]] = []
        block = self.document().begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                fmt = frag.charFormat()
                href = fmt.anchorHref() if fmt.isAnchor() else ""
                if href:
                    start, end = frag.position(), frag.position() + frag.length()
                    if out and out[-1][1] == start and out[-1][2] == href:
                        out[-1] = (out[-1][0], end, href)  # one link in two fragments
                    else:
                        out.append((start, end, href))
                it += 1
            block = block.next()
        return out

    def focusNextPrevChild(self, next: bool) -> bool:  # noqa: N802, A002 (Qt names)
        """Tab and Shift+Tab: the next or the previous link of the page; past the last (the
        first) one, the focus leaves the page, as in a text browser."""
        cursor = self.textCursor()
        here_start, here_end = cursor.selectionStart(), cursor.selectionEnd()
        links = self._links()
        if next:
            ahead = [link for link in links if link[0] >= here_end and link[0] != here_start]
            target = ahead[0] if ahead else None
        else:
            behind = [link for link in links if link[1] <= here_start]
            target = behind[-1] if behind else None
        if target is None:
            if self.hasFocus():
                # the next Tab into the page starts again at the top or at the end
                cursor.clearSelection()
                self.setTextCursor(cursor)
            return super().focusNextPrevChild(next)
        selection = QTextCursor(self.document())
        selection.setPosition(target[0])
        selection.setPosition(target[1], QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(selection)
        self.ensureCursorVisible()
        self.pinned = ""
        return True

    def loadResource(self, kind: int, name: QUrl | str) -> object:  # noqa: N802 (Qt name)
        """A picture of the page from the folder of the pictures in the package; nothing else.
        A name with a scheme (http, file, …) or outside that folder gives nothing."""
        url = QUrl(name) if isinstance(name, str) else name
        if kind != QTextDocument.ResourceType.ImageResource.value or url.scheme():
            return None
        path = Path(url.path())
        if path.is_absolute() or manual.IMAGES not in path.parts:
            return None
        picture = self.folder / manual.IMAGES / path.name
        image = QImage(str(picture)) if picture.is_file() else QImage()
        return None if image.isNull() else image

    def set_markdown(self, text: str) -> None:
        doc = self.document()
        self._pictures = []  # before the new text: its scroll bars may resize the page
        doc.setMarkdown(text, MARKDOWN)
        block = doc.begin()
        while block.isValid():
            if block.blockFormat().nonBreakableLines():  # a code block: it wraps too
                code = block.blockFormat()
                code.setNonBreakableLines(False)
                QTextCursor(block).setBlockFormat(code)
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                fmt = frag.charFormat()
                if fmt.isImageFormat():
                    image = doc.resource(
                        QTextDocument.ResourceType.ImageResource.value,
                        QUrl(fmt.toImageFormat().name()),
                    )
                    if isinstance(image, QImage) and not image.isNull():
                        self._pictures.append((frag.position(), image))
                it += 1
            block = block.next()
        self._fitted = -1
        self.fit_pictures()

    def mark_headings(self, anchors: list[str]) -> None:
        """Give each heading of the page its anchor (in the order of `hds.manual.sections`),
        so that `scrollToAnchor` finds it. The text keeps its look: an anchor with no link."""
        doc = self.document()
        block = doc.begin()
        names = iter(anchors)
        while block.isValid():
            if block.blockFormat().headingLevel() > 0 and block.length() > 1:
                name = next(names, None)
                if name is None:
                    break
                cursor = QTextCursor(block)
                cursor.setPosition(
                    block.position() + block.length() - 1, QTextCursor.MoveMode.KeepAnchor
                )
                fmt = QTextCharFormat()
                fmt.setAnchor(True)
                fmt.setAnchorNames([name])
                cursor.mergeCharFormat(fmt)
            block = block.next()
        self.relayout()

    def relayout(self) -> None:
        """Lay out the whole page again. A format set after `setMarkdown` (a code block that
        wraps, a heading anchor, a picture size) lays out only its own block: the paragraphs and
        list items between them kept a layout with no lines and were not drawn (VIS6-01)."""
        doc = self.document()
        doc.markContentsDirty(0, doc.characterCount())

    def fit_pictures(self) -> None:
        """Draw each picture at its real size, or as wide as the page when that is less."""
        room = self.viewport().width() - 2 * int(self.document().documentMargin()) - 4
        if room <= 0 or room == self._fitted:
            return
        self._fitted = room
        for position, image in self._pictures:
            width = min(image.width() / PICTURE_SCALE, float(room))
            cursor = QTextCursor(self.document())
            cursor.setPosition(position)
            cursor.setPosition(position + 1, QTextCursor.MoveMode.KeepAnchor)
            fmt = cursor.charFormat().toImageFormat()
            if not fmt.isValid():
                continue
            fmt.setWidth(width)
            fmt.setHeight(width * image.height() / max(image.width(), 1))
            cursor.setCharFormat(fmt)
        if self._pictures:
            self.relayout()

    def _trim_sideways(self, _low: int, high: int) -> None:
        off = Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        self.setHorizontalScrollBarPolicy(
            off if high <= SIDEWAYS_SLACK else Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )

    # ---- a picture at its real size (VIS3-19) -----------------------------------------------
    def picture_at(self, pos: QPointF) -> QImage | None:
        """The picture of the page under the point `pos` of the viewport (None: none)."""
        layout = self.document().documentLayout()
        at = QPointF(
            pos.x() + self.horizontalScrollBar().value(),
            pos.y() + self.verticalScrollBar().value(),
        )
        name = layout.imageAt(at)
        if not name:
            return None
        image = self.document().resource(QTextDocument.ResourceType.ImageResource.value, QUrl(name))
        return image if isinstance(image, QImage) and not image.isNull() else None

    def show_picture(self, image: QImage) -> PictureWindow:
        """Show `image` at the size of the real window, in a window that scrolls."""
        if self.picture_window is None:
            self.picture_window = PictureWindow(self.window())
        self.picture_window.set_image(image)
        self.picture_window.present()
        return self.picture_window

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        super().mouseMoveEvent(event)
        if not event.buttons():
            href = self.anchorAt(event.position().toPoint())
            if href != self._hovered:
                self._hovered = href
                self.highlighted.emit(QUrl(href))
            over = bool(href) or self.picture_at(event.position()) is not None
            shape = Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.IBeamCursor
            self.viewport().setCursor(shape)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        self._pressed = ""
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = self.anchorAt(event.position().toPoint())
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 (Qt name)
        super().mouseReleaseEvent(event)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        href = self.anchorAt(event.position().toPoint())
        if href and href == self._pressed:  # pressed and let go on the same link: a click
            self._pressed = ""
            self.anchorClicked.emit(QUrl(href))
            return
        if not self.textCursor().hasSelection():
            image = self.picture_at(event.position())
            if image is not None:
                self.show_picture(image)

    def go_to(self, anchor: str) -> None:
        """Put the section `anchor` at the top ("" : the top of the page), and keep it there
        until the person scrolls."""
        self.pinned = anchor
        self.put_caret(self.anchor_position(anchor) if anchor else 0)
        if anchor:
            self.scrollToAnchor(anchor)
        else:
            self.verticalScrollBar().setValue(0)

    def anchor_position(self, anchor: str) -> int:
        """Where the section `anchor` starts in the text (0: no such section)."""
        block = self.document().begin()
        while block.isValid():
            it = block.begin()
            while not it.atEnd():
                if anchor in it.fragment().charFormat().anchorNames():
                    return block.position()
                it += 1
            block = block.next()
        return 0

    def put_caret(self, position: int) -> None:
        """The caret at `position`, with nothing selected, and no scrolling: a screen reader
        reads the page from there (the section shown, the top of the view)."""
        cursor = QTextCursor(self.document())
        cursor.setPosition(max(0, min(position, self.document().characterCount() - 1)))
        bar = self.verticalScrollBar().value()
        self.setTextCursor(cursor)
        self.verticalScrollBar().setValue(bar)

    def caret_to_view(self) -> None:
        """The caret at the first line in view, when the person scrolled it out of view (with
        the wheel or the scroll bar): Tab into the page reads what is shown. The top edge of the
        view often falls between two lines (the space of a paragraph or a heading), and the text
        at it is then the line above, out of view; and left of a table (the words of Quick start)
        the text is the heading above the table. Go down, and across, until a line is in view."""
        view = self.viewport().rect()
        for y in range(view.top(), view.bottom(), 4):
            for x in range(view.left(), view.right(), max(view.width() // 4, 1)):
                if view.intersects(self.cursorRect()):
                    return
                self.put_caret(self.cursorForPosition(QPoint(x, y)).position())

    def focusInEvent(self, event: QFocusEvent) -> None:  # noqa: N802 (Qt name)
        self.caret_to_view()
        super().focusInEvent(event)

    def _repin(self) -> None:
        if self.pinned:
            self.scrollToAnchor(self.pinned)

    def _unpin(self, _action: int) -> None:
        self.pinned = ""

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 (Qt name)
        self.pinned = ""
        super().wheelEvent(event)

    def by_paragraph(self) -> bool:
        """Whether Up and Down move by paragraph: on Windows, while a screen reader runs. Qt's UI
        Automation (6.12.1) gives the whole paragraph as the line at the caret, so NVDA read a
        paragraph of three screen lines three times, once at each Down (W422-01); a step of one
        paragraph is read once. Without a screen reader, and on Linux (Orca gets the screen
        line), the arrows move by screen line."""
        return WINDOWS and screen_reader_running()

    def step_paragraph(self, down: bool, keep: bool = False) -> None:
        """The caret at the start of the next paragraph (`down`), or of this one, or of the one
        before; `keep` selects from where it was (Shift)."""
        mode = QTextCursor.MoveMode.KeepAnchor if keep else QTextCursor.MoveMode.MoveAnchor
        cursor = self.textCursor()
        if down:
            if not cursor.movePosition(QTextCursor.MoveOperation.NextBlock, mode):
                cursor.movePosition(QTextCursor.MoveOperation.End, mode)
        elif cursor.positionInBlock() > 0:
            cursor.movePosition(QTextCursor.MoveOperation.StartOfBlock, mode)
        else:
            cursor.movePosition(QTextCursor.MoveOperation.PreviousBlock, mode)
        table = cursor.currentTable()
        before = cursor.block().previous()
        if table is None and not down and cursor.block().length() <= 1 and before.isValid():
            table = QTextCursor(before).currentTable()  # the empty line where a table ends
        if table is not None:
            # UI Automation gives a table with the paragraph before it as one line (no line
            # break between its cells): one step goes over the whole table, not cell by cell
            cursor.setPosition(self._past_table(table, down), mode)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _past_table(self, table: QTextTable, down: bool) -> int:
        """The start of the paragraph after the table `table` (`down`), or before it."""
        op = QTextCursor.MoveOperation
        if not down:
            edge = table.firstCursorPosition()
            if not edge.movePosition(op.PreviousBlock):
                return 0
            edge.movePosition(op.StartOfBlock)
            return edge.position()
        edge = table.lastCursorPosition()
        while edge.movePosition(op.NextBlock):
            if edge.currentTable() is None and edge.block().length() > 1:
                return edge.position()  # the empty line where the table ends is part of it
        return self.document().characterCount() - 1

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt name)
        self.pinned = ""
        mods = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if (
            event.key() in (Qt.Key.Key_Up, Qt.Key.Key_Down)
            and mods in (Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier)
            and self.by_paragraph()
        ):
            down = event.key() == Qt.Key.Key_Down
            self.step_paragraph(down, keep=mods == Qt.KeyboardModifier.ShiftModifier)
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            href = self.link_at_cursor()
            if href:
                self.anchorClicked.emit(QUrl(href))
                return
            image = self.picture_at_cursor()
            if image is not None:
                self.show_picture(image)
                return
        super().keyPressEvent(event)

    def picture_at_cursor(self) -> QImage | None:
        """The picture right after the text cursor (moved there with the arrow keys)."""
        cursor = QTextCursor(self.document())
        cursor.setPosition(self.textCursor().position())
        cursor.movePosition(
            QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor
        )
        fmt = cursor.charFormat()
        if not fmt.isImageFormat():
            return None
        image = self.document().resource(
            QTextDocument.ResourceType.ImageResource.value, QUrl(fmt.toImageFormat().name())
        )
        return image if isinstance(image, QImage) and not image.isNull() else None

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self.fit_pictures()
        if self.pinned:
            QTimer.singleShot(0, self, self._repin)


class PictureWindow(Dialog):
    """A picture of the manual at the size of the real window (half its pixels, as it was taken:
    `PICTURE_SCALE`), in a view that scrolls; Escape or Close closes it."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(S.MANUAL_PICTURE_TITLE, parent)
        self.setObjectName("manual_picture")
        self.label = QLabel()
        self.label.setObjectName("manual_picture_label")
        self.area = QScrollArea()
        self.area.setWidget(self.label)
        self.area.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.box.addWidget(self.area, 1)
        close = QPushButton(S.CLOSE)
        close.setAutoDefault(False)
        close.clicked.connect(self.close)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(close)
        self.box.addLayout(row)

    def set_image(self, image: QImage) -> None:
        picture = QPixmap.fromImage(image)
        picture.setDevicePixelRatio(PICTURE_SCALE)
        self.label.setPixmap(picture)
        self.label.adjustSize()
        size = self.label.size()
        frame = self.sizeHint() - self.area.sizeHint()
        width, height = size.width() + frame.width() + 4, size.height() + frame.height() + 4
        if (screen := self.screen()) is not None:
            room = screen.availableGeometry()
            width = min(width, room.width() * 9 // 10)
            height = min(height, room.height() * 9 // 10)
        self.resize(width, height)


def _children(item: QTreeWidgetItem) -> list[QTreeWidgetItem]:
    return [c for i in range(item.childCount()) if (c := item.child(i)) is not None]


def _item(title: str, topic: Topic) -> QTreeWidgetItem:
    """An entry of the contents list: a name cut in a narrow list shows whole as its tooltip
    (VIS6-14)."""
    item = QTreeWidgetItem([title])
    item.setData(0, TOPIC, topic)
    item.setToolTip(0, title)
    return item


class ManualWindow(Dialog):
    """Help > User manual: a search box, the contents list and the page. The Workbench makes it
    a window of its own, with no parent (HF5-16): a window that asks something (New harness…,
    Import list…, Add copies…) blocks only the main window and its windows, so the manual can
    still be scrolled and searched where F1 invites it, and it does not stay above the
    Workbench."""

    def __init__(self, parent: QWidget | None = None, folder: Path = manual.HELP_DIR) -> None:
        super().__init__(S.MANUAL_TITLE, parent)
        self.setObjectName("manual_window")
        self.folder = folder
        theme = current_theme()
        self.sections = manual.index(folder)
        self.current: Topic = ("", "")
        self._back: list[tuple[str, int]] = []
        self._forward: list[tuple[str, int]] = []

        self.search = QLineEdit()
        self.search.setObjectName("manual_search")
        self.search.setPlaceholderText(S.MANUAL_SEARCH)
        self.search.setAccessibleName(S.MANUAL_SEARCH)
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter)
        self.search.returnPressed.connect(self._open_first_hit)
        self.box.addWidget(self.search)

        self.contents = QTreeWidget()
        self.contents.setObjectName("manual_contents")
        self.contents.setHeaderHidden(True)
        self.contents.setAccessibleName(S.MANUAL_CONTENTS)
        self.contents.itemActivated.connect(self._open_item)
        self.contents.itemClicked.connect(self._open_item)
        self.page = Page(folder)
        self.page.setAccessibleName(S.MANUAL_PAGE)
        self.page.anchorClicked.connect(self.follow)
        self.page.highlighted.connect(self._hover)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(self.contents)
        split.addWidget(self.page)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        # in a small window the contents give way first: never more than a third of the width
        # (the page was 190 px beside 260 px of contents at 520 px: VIS3-20)
        self.contents.setMinimumWidth(theme.space(12) * 6)
        split.setSizes([theme.space(12) * 22, theme.space(12) * 60])
        self.split = split
        self.box.addWidget(split, 1)

        self.status = note_label(S.MANUAL_OFFLINE)
        self.status.setObjectName("manual_status")
        self.box.addWidget(self.status)
        self.back_button = QPushButton(S.MANUAL_BACK)
        self.back_button.setToolTip(QKeySequence(QKeySequence.StandardKey.Back).toString())
        self.back_button.clicked.connect(self.go_back)
        self.forward_button = QPushButton(S.MANUAL_FORWARD)
        self.forward_button.setToolTip(QKeySequence(QKeySequence.StandardKey.Forward).toString())
        self.forward_button.clicked.connect(self.go_forward)
        close = QPushButton(S.CLOSE)
        close.clicked.connect(self.close)
        for button in (self.back_button, self.forward_button, close):
            button.setAutoDefault(False)  # Enter in the search box opens a hit, not Back
        row = QHBoxLayout()
        row.addWidget(self.back_button)
        row.addWidget(self.forward_button)
        row.addStretch(1)
        row.addWidget(close)
        self.box.addLayout(row)
        for keys, slot in (
            (QKeySequence.StandardKey.Back, self.go_back),
            (QKeySequence.StandardKey.Forward, self.go_forward),
            (QKeySequence.StandardKey.Find, self._focus_search),
        ):
            QShortcut(QKeySequence(keys), self, slot)
        self.resize(theme.space(12) * 84, theme.space(12) * 60)
        self._fill_contents(None)
        self._sized = False
        self._update_buttons()
        if not self.sections:
            self.page.setPlainText(S.MANUAL_MISSING.format(folder=folder))
            self.status.setText(S.MANUAL_MISSING.format(folder=folder))

    # ---- showing a part -------------------------------------------------------------------
    def show_topic(self, file: str, anchor: str = "", *, remember: bool = True) -> bool:
        """Show the section `anchor` of the chapter `file` (its top for ""). An unknown section
        shows the top of the chapter. False when the chapter cannot be read."""
        if remember and self.current[0]:
            self._back.append((self.current[0], self.page.verticalScrollBar().value()))
            self._forward.clear()
        shown = self._load(file)
        if shown:
            self.current = (file, anchor)
            self._scroll_to(anchor)
            self._select_item(file, anchor)
        self._update_buttons()
        return shown

    def _load(self, file: str) -> bool:
        if file == self.current[0]:
            return True
        try:
            text = manual.read_page(file, self.folder)
        except (OSError, UnicodeDecodeError):
            self.status.setText(S.MANUAL_MISSING.format(folder=self.folder / file))
            return False
        self.page.set_markdown(text)
        self.page.mark_headings([s.anchor for s in manual.sections(file, text)])
        self.current = (file, "")
        return True

    def _scroll_to(self, anchor: str) -> None:
        self.page.go_to(anchor)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        self.fit_contents()

    def fit_contents(self) -> None:
        """Keep the room of the page: the contents list takes at most a third of the width
        (VIS3-20), or more in a wide window as long as the page keeps PAGE_CHARS characters
        (VIS6-14); a wider window leaves the sizes the person dragged to."""
        sizes = self.split.sizes()
        total = sum(sizes)
        most = max(total // 3, total - self._page_room())
        if len(sizes) == 2 and total > 0 and sizes[0] > most:
            self.split.setSizes([most, total - most])

    def _page_room(self) -> int:
        """The width the page keeps for PAGE_CHARS characters, its margins and scroll bar."""
        page = self.page
        margins = 2 * int(page.document().documentMargin()) + page.frameWidth() * 2
        scroll = page.verticalScrollBar().sizeHint().width()
        return PAGE_CHARS * page.fontMetrics().averageCharWidth() + margins + scroll

    def _contents_width(self) -> int:
        """The width that shows the name of each chapter and of its parts whole (VIS6-14);
        deeper names that do not fit have their whole name as tooltip."""
        tree = self.contents
        bold = QFont(tree.font())
        bold.setBold(True)
        strong, plain = QFontMetrics(bold), tree.fontMetrics()
        step = tree.indentation()
        widest = 0
        for top in _children(tree.invisibleRootItem()):
            widest = max(widest, strong.horizontalAdvance(top.text(0)) + step)
            for part in _children(top):
                widest = max(widest, plain.horizontalAdvance(part.text(0)) + 2 * step)
        frame = tree.frameWidth() * 2 + tree.verticalScrollBar().sizeHint().width()
        return max(tree.minimumWidth(), widest + frame + current_theme().space(8))

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        if not self._sized:  # the first show: the contents as wide as their names (VIS6-14)
            self._sized = True
            total = sum(self.split.sizes())
            width = self._contents_width()
            self.split.setSizes([width, max(total - width, 1)])
        self.fit_contents()
        # the page has its width only now: place the section again
        self.page.fit_pictures()
        if self.page.pinned:
            self.page.scrollToAnchor(self.page.pinned)

    # ---- links ----------------------------------------------------------------------------
    def follow(self, url: QUrl) -> None:
        """A click on a link: a place in the manual opens; a web address is copied to the
        clipboard and never opened (rule 6); a file of the source that is not a page says so."""
        target = manual.link_target(self.current[0], url.toString())
        if target.kind == "page":
            self.show_topic(target.file, target.anchor)
            if self.page.hasFocus() and not WINDOWS:
                # Enter on a link: the caret is at the section now; Orca said only "Text
                # unselected", not where the link went (W422-01)
                announce(self.page, self.page.textCursor().block().text())
        elif target.kind == "outside":
            QGuiApplication.clipboard().setText(target.address)
            self.status.setText(S.MANUAL_LINK_COPIED.format(address=target.address))
        else:
            self.status.setText(S.MANUAL_NOT_HERE.format(target=target.address))

    def _hover(self, url: QUrl) -> None:
        href = url.toString()
        if not href:
            return
        target = manual.link_target(self.current[0], href)
        if target.kind == "outside":
            self.status.setText(S.MANUAL_LINK_HOVER.format(address=target.address))

    # ---- history ---------------------------------------------------------------------------
    def go_back(self) -> None:
        if not self._back:
            return
        self._forward.append((self.current[0], self.page.verticalScrollBar().value()))
        self._go(self._back.pop())

    def go_forward(self) -> None:
        if not self._forward:
            return
        self._back.append((self.current[0], self.page.verticalScrollBar().value()))
        self._go(self._forward.pop())

    def _go(self, place: tuple[str, int]) -> None:
        file, value = place
        if self._load(file):
            self.current = (file, "")
            self.page.pinned = ""
            self.page.verticalScrollBar().setValue(value)
            self._select_item(file, "")
        self._update_buttons()

    def _update_buttons(self) -> None:
        self.back_button.setEnabled(bool(self._back))
        self.forward_button.setEnabled(bool(self._forward))

    # ---- contents and search ---------------------------------------------------------------
    def _fill_contents(self, hits: list[manual.Hit] | None) -> None:
        """The chapters with their sections (`hits` None), or the sections that hold every
        word of the search under their chapter."""
        tree = self.contents
        tree.clear()
        tops: dict[str, QTreeWidgetItem] = {}
        for c in manual.CHAPTERS:
            top = _item(c.title, (c.file, ""))
            font = top.font(0)
            font.setBold(True)
            top.setFont(0, font)
            tops[c.file] = top
        if hits is None:
            for c in manual.CHAPTERS:
                tree.addTopLevelItem(tops[c.file])
            parents: list[QTreeWidgetItem] = []
            for s in self.sections:
                if s.level == 1 or s.level > CONTENTS_DEPTH:
                    continue
                if s.title.lower() in manual.CONTENTS_HEADINGS:
                    continue
                item = _item(s.title, (s.file, s.anchor))
                if s.level == 2:
                    tops[s.file].addChild(item)
                    parents = [item]
                elif parents:
                    parents[-1].addChild(item)
                else:
                    tops[s.file].addChild(item)
            return
        for hit in hits:
            s = hit.section
            top = tops[s.file]
            if top.treeWidget() is None:
                tree.addTopLevelItem(top)
            top.addChild(_item(s.title, (s.file, s.anchor)))
        tree.expandAll()

    def _filter(self, text: str) -> None:
        if not text.strip():
            self._fill_contents(None)
            self._select_item(*self.current)
            self.status.setText(S.MANUAL_OFFLINE)
            return
        hits = manual.search(text, self.sections)
        self._fill_contents(hits)
        if hits:
            self.status.setText(S.MANUAL_HITS.format(n=len(hits), text=text.strip()))
        else:
            self.status.setText(S.MANUAL_NO_HITS.format(text=text.strip()))

    def _open_first_hit(self) -> None:
        """Enter in the search box: the first section found, with the first word marked."""
        first = self._first_leaf()
        if first is not None:
            self._open_item(first)

    def _first_leaf(self) -> QTreeWidgetItem | None:
        for i in range(self.contents.topLevelItemCount()):
            top = self.contents.topLevelItem(i)
            if top is not None and top.childCount():
                return top.child(0)
        return None

    def _open_item(self, item: QTreeWidgetItem) -> None:
        file, anchor = item.data(0, TOPIC)
        if self.show_topic(file, anchor):
            self._mark_word()

    def _mark_word(self) -> None:
        """Select the first word of the search after the start of the section shown."""
        words = self.search.text().split()
        if not words:
            return
        start = self.page.cursorForPosition(self.page.viewport().rect().topLeft())
        found = self.page.document().find(words[0], start.position())
        if not found.isNull():
            self.page.setTextCursor(found)
            self.page.ensureCursorVisible()

    def _select_item(self, file: str, anchor: str) -> None:
        tree = self.contents
        tree.blockSignals(True)
        try:
            for item in _items(tree):
                if tuple(item.data(0, TOPIC)) == (file, anchor):
                    tree.setCurrentItem(item)
                    tree.scrollToItem(item)
                    break
        finally:
            tree.blockSignals(False)

    def _focus_search(self) -> None:
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search.selectAll()


def _items(tree: QTreeWidget) -> list[QTreeWidgetItem]:
    out: list[QTreeWidgetItem] = []
    stack = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
    while stack:
        item = stack.pop(0)
        if item is None:
            continue
        out.append(item)
        stack[0:0] = [item.child(i) for i in range(item.childCount())]
    return out


class HelpKey(QObject):
    """F1 in a window of the Workbench (not the main window, whose Help > User manual has the
    key): opens the manual at the part about that window. A window of its own does not see the
    F1 key of the main window, so each window of this main window gets an F1 shortcut the first
    time one of its widgets has the focus. Not an event filter of the application: such a filter
    is called for every event of the program and made the whole program slower."""

    NAME = "hds-help-key"

    def __init__(self, main: QWidget, show: Callable[[Topic | None], object]) -> None:
        super().__init__(main)
        self.main = main
        self.show = show
        app = QApplication.instance()
        if isinstance(app, QApplication):
            app.focusChanged.connect(self.focus_changed)

    def focus_changed(self, _old: QWidget | None, now: QWidget | None) -> None:
        """The focus moved to `now`: give its window the F1 shortcut, once."""
        if now is None:
            return
        window = now.window()
        if window is self.main or isinstance(window, ManualWindow) or not self._ours(window):
            return
        if self.shortcut(window) is not None:
            return
        key = QShortcut(QKeySequence(Qt.Key.Key_F1), window)
        key.setObjectName(self.NAME)
        key.setContext(Qt.ShortcutContext.WindowShortcut)
        key.activated.connect(lambda: self.show(self.topic_of(window)))

    def topic_of(self, window: QWidget) -> Topic | None:
        """The part of the manual for F1 in `window`. A message or question box has no part of
        its own: the part about the window it asks for (HF6-22); for the main window None, so
        that the manual finds the part about the tab that shows."""
        while isinstance(window, QMessageBox) and (parent := window.parentWidget()) is not None:
            window = parent.window()
        return None if window is self.main else window_topic(window)

    @classmethod
    def shortcut(cls, window: QWidget) -> QShortcut | None:
        """The F1 shortcut of `window`, if it has one."""
        found = window.findChild(QShortcut, cls.NAME, Qt.FindChildOption.FindDirectChildrenOnly)
        return found if isinstance(found, QShortcut) else None

    def _ours(self, window: QWidget) -> bool:
        parent = window.parentWidget()
        while parent is not None:
            if parent is self.main:
                return True
            parent = parent.parentWidget()
        return False

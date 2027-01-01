# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Six small windows of the Workbench: New harness, Find, Open example, Connect by signal names,
Connect pins and Add solder joint.

- `NewHarnessDialog` (File > New…, and "New harness…" of the start card): one choice, the kind
  of the harness (FM, EM, QM, Flatsat, TVAC or not set; the sidecar `harness.kind`), then
  "Create". One dialog, no steps. The Workbench never opens it at start-up: it starts with an
  empty harness.
- `FindDialog` (Edit > Find, Ctrl+F): type a part of a name or a signal; the list shows the
  connectors, pins, cables and wires that hold it. Click a row (or press Enter) to select the
  item and show it on the canvas. Enter again shows the next one (Shift+Enter the one before);
  Down and Up in the field move in the list (UX-WIRES-07). It follows the shown tab: on the
  System tab the same window searches the block diagram (blocks, subsystems, links, types,
  requirement IDs, harnesses; roadmap R44) and Show selects the item on the diagram.
- `ExampleDialog` (File > Open example…): choose an example and a folder; "Copy and open" copies
  the `.yml`, its sidecar and the config folder into that folder (`hds.example_copy`) and opens
  the copy. One dialog, no steps.
- `ConnectDialog` (Insert > Connect by signal names…): for two connectors, the list of the wires
  between pins with the same signal name (or the two ends of one line, TX and RX). Clear the
  rows you do not want; "Add wires" adds the others in one undo step.
- `ConnectPinsDialog` (Insert > Connect pins…, also in the menu of the Wires tab): From connector
  and pins, a cable (one that exists, a new name, or empty for a cable for each wire) and its
  wires, To connector and pins. Pins and wires are lists and ranges (`1,2,5`, `1-4`, `24-19`,
  `1-3,7`; `hds.wires_io.parse_list`). The list below shows the wires before they are added;
  "Add wires" (or Enter in a field, as in Add connector) adds them all in one undo step; then
  the From pins field has the focus for the next ones. A wire next to a wire between the same
  pins is added, and the message says so (UX-WIRES-05, -06). The menu of a connector on the
  canvas (and its toolbar button) opens it too; `set_from` makes a connector its From connector.
- `JointDialog` (Insert > Add solder joint…): the number of inputs and of outputs (1 to 64 each,
  at least 3 pins in all), then "Add". Two fields, no steps.

Each dialog is non-modal (`hds.gui.dialogs.Dialog`)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QEvent, QObject, Qt, Signal
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QTreeWidget,
    QTreeWidgetItem,
    QWidget,
)

from hds.drc.parts import wireviz_part
from hds.example_copy import Example, ExampleError, copy_example, list_examples
from hds.gui import strings as S
from hds.gui.a11y import TypedCount, announce, field_help, status_hushed
from hds.gui.commands import DocStore, wire_id
from hds.gui.dialogs import (
    Dialog,
    EmptyNote,
    NoteLabel,
    _button_row,
    _FolderRow,
    fit_placeholders,
    note_label,
    part_details,
    part_item,
    parts_for,
)
from hds.gui.lookup import Found, Match, find_items, signal_matches
from hds.gui.theme import mark
from hds.gui.wires_table import parallel
from hds.signal_names import Naming
from hds.vocabulary import SHIPPED, Types
from hds.wires_io import PinLink, add_links, plan_links
from hds.yaml_writer import JOINT_INPUTS, JOINT_MIN_PINS, JOINT_OUTPUTS, DocError, HarnessDoc

ITEM = Qt.ItemDataRole.UserRole
WHAT = Qt.ItemDataRole.UserRole + 1  # `Found.what`: the words of the status bar for the row


def _to_add(n: int) -> str:
    return S.ONE_WIRE_TO_ADD if n == 1 else S.N_WIRES_TO_ADD.format(n=n)


def _added(n: int) -> str:
    return S.ADDED_ONE_WIRE if n == 1 else S.ADDED_WIRES.format(n=n)


def _added_between(n: int, a: str, b: str) -> str:
    if n == 1:
        return S.ADDED_WIRE_BETWEEN.format(a=a, b=b)
    return S.ADDED_WIRES_BETWEEN.format(n=n, a=a, b=b)


class NewHarnessDialog(Dialog):
    """Choose the kind of a new harness. "Create" calls `make(kind)` (None: not set); the
    dialog closes when it returns True (the person did not cancel the question about unsaved
    work)."""

    def __init__(
        self,
        create: Callable[[str | None], bool],
        parent: QWidget | None = None,
        kinds: Callable[[], Types] = lambda: SHIPPED,
    ) -> None:
        super().__init__(S.NEW_TITLE, parent)
        self.make = create
        self.types = kinds  # the harness kinds of the config folder (config/types.json)
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        head = self.add_header(S.NEW_TEXT, S.NEW_MORE)
        # a line of about 60 characters; a width in characters follows the font and the scale
        head.setMinimumWidth(head.line.fontMetrics().averageCharWidth() * 60)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.kind = QComboBox()
        self.fill_kinds()
        self.kind.setToolTip(S.KIND_TIP)
        form.addRow(S.FIELD_LABELS["harness_kind"], self.kind)
        self.box.addLayout(form)
        self.create_button = QPushButton(S.CREATE)
        mark(self.create_button, "primary")
        self.create_button.setDefault(True)
        cancel = QPushButton(S.CANCEL)
        self.create_button.clicked.connect(self.submit)
        cancel.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.create_button, cancel))

    def fill_kinds(self) -> None:
        """The kinds of the project: the shipped ones and those of `config/types.json`."""
        types = self.types()
        self.kind.clear()
        self.kind.addItem(S.NOT_SET, "")
        for k in types.offered_kinds():
            self.kind.addItem(S.KIND_ITEM.format(kind=k, name=types.kind_name(k) or k), k)

    def present(self) -> None:
        self.fill_kinds()  # the config folder may have changed
        self.kind.setCurrentIndex(0)  # each new harness starts with "not set"
        super().present()
        self.kind.setFocus()

    def chosen(self) -> str | None:
        """The kind chosen (None: not set)."""
        return str(self.kind.currentData() or "") or None

    def submit(self) -> bool:
        """Make the new harness. True when it was made (then the dialog closes)."""
        if not self.make(self.chosen()):
            return False
        self.close()
        return True


#: What Find searches: the open harness, the block diagram of the System tab, or nothing (the
#: System tab of a project with no diagram yet).
FIND_HARNESS, FIND_DIAGRAM, FIND_NO_DIAGRAM = "harness", "diagram", "none"


def overview_refused(key: str) -> str:
    """Why the Add of a window opened on the wire drawing changes nothing while the connection
    overview shows (FU-02), for its own note: the window the person looks at says it too, not a
    stale "Added XJ1." (HF9-15). `key`: the action, as in `S.OVERVIEW_REFUSED_WHAT`."""
    return S.OVERVIEW_REFUSED.format(what=S.OVERVIEW_REFUSED_WHAT[key])


class FindDialog(Dialog):
    """Find a connector, a pin (by its name or signal), a cable or a wire by name; on the System
    tab, a block, a subsystem or a link of the block diagram (roadmap R44). `scope` says which
    one the window shows now; `diagram_search` gives the items of the diagram for a text."""

    show_items = Signal(list)  # list[str] of selection ids of the harness
    # list[str] of keys of the block diagram (`block:OBC`), and what the status bar says was
    # selected when it is not the key's name ("port J2 of OBC", A11Y3-01; empty: the name)
    show_keys = Signal(list, str)

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        scope: Callable[[], str] = lambda: FIND_HARNESS,
        diagram_search: Callable[[str], list[Found]] = lambda _text: [],
    ) -> None:
        super().__init__(S.FIND_TITLE, parent)
        self.store = store
        self.scope = scope
        self.diagram_search = diagram_search
        self.mode = ""
        # Up or Down chose the current row since the last Enter: Enter shows that row (HF9-12)
        self.chosen = False
        self.text = QLineEdit()
        self.text.setAccessibleName(S.FIND)
        self.box.addWidget(self.text)
        self.count_said = TypedCount(self.text)  # once typing pauses (R-A11Y-96)
        self.results = QListWidget()
        self.results.setAccessibleName(S.FOUND_ITEMS)
        self.empty_note = EmptyNote(self.results, S.LIST_EMPTY)  # not a blank box (VIS10-07)
        self.box.addWidget(self.results, 1)
        self.note = NoteLabel()
        # the count is said by `typed` once typing pauses, the keys once in the window's
        # description, as Go to says them: the note repeated a 20-word hint with each letter
        # (A11Y3-06)
        self.note.say = False
        self.setAccessibleDescription(S.FIND_KEYS.strip())
        self.box.addWidget(self.note)
        self.show_button = QPushButton(S.SHOW)
        mark(self.show_button, "primary")
        close = QPushButton(S.CLOSE)
        self.show_button.clicked.connect(self.show_current)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.show_button, close))
        self.text.textChanged.connect(self.search)
        self.text.textChanged.connect(self._new_text)
        self.text.textChanged.connect(lambda _t: self.typed())
        self.text.installEventFilter(self)  # Enter, Shift+Enter, Down and Up step in the list
        self.results.itemActivated.connect(lambda _item: self.show_current())
        self.results.itemClicked.connect(lambda _item: self.show_current())
        store.changed.connect(self.search)
        self.search()

    def present(self) -> None:
        opened = not self.isVisible()
        super().present()
        if opened:
            # a Find opened again starts at the first row: Enter showed the row after the one
            # shown before the close (HF10-07: `ADCS_J2` again gave the pin, not the connector)
            self.results.setCurrentRow(-1)
            self.chosen = False
        self.search()  # the tab or the diagram may have changed while it was closed
        self.text.setFocus()
        self.text.selectAll()

    def _set_mode(self, mode: str) -> None:
        """The title, the example text and the hint of what the window searches now: the person
        sees at once whether a match is on the harness or on the diagram."""
        if mode == self.mode:
            return
        self.mode = mode
        harness = mode == FIND_HARNESS
        self.setWindowTitle(S.FIND_TITLE if harness else S.FIND_DIAGRAM_TITLE)
        self.text.setPlaceholderText(S.FIND_PLACEHOLDER if harness else S.FIND_DIAGRAM_PLACEHOLDER)
        fit_placeholders(self)  # the example is not cut ("… for example J1, CAN_H or …", VIS10-17)

    def found(self) -> list[Found]:
        """The matches of the text where the window searches now."""
        text = self.text.text()
        if self.mode == FIND_HARNESS:
            return find_items(self.store.doc, text)
        if self.mode == FIND_DIAGRAM:
            return self.diagram_search(text)
        return []

    def search(self) -> int:
        """List the items that hold the text. Returns how many there are. The current row stays
        on its item when the item is still found (an edit, another tab and back)."""
        self._set_mode(self.scope())
        current = self.results.currentItem()
        keep = None if current is None else current.data(ITEM)
        found = self.found()
        self.results.clear()
        for f in found:
            item = QListWidgetItem(f.text)
            item.setData(ITEM, f.item)
            item.setData(WHAT, f.what)
            self.results.addItem(item)
            if f.item == keep:
                self.results.setCurrentItem(item)
        if self.mode == FIND_NO_DIAGRAM:
            self.note.setText(S.FIND_NO_DIAGRAM)
        elif not self.text.text().strip():
            self.note.setText(S.FIND_HINT if self.mode == FIND_HARNESS else S.FIND_DIAGRAM_HINT)
        elif found:  # the keys too, as Go to and Find command say them (HF9-12)
            self.note.setText(S.N_FOUND.format(n=len(found)) + S.FIND_KEYS)
        else:
            self.note.setText(self._nothing_found())
        self.show_button.setEnabled(bool(found))
        return len(found)

    def typed(self) -> str:
        """Say what the typed letters found: "3 found." or why nothing (the note is not said by
        itself, A11Y3-06), once typing pauses (R-A11Y-96: after a burst of keys NVDA dropped
        the last count). Returns what will be said."""
        if not self.text.text().strip():
            self.count_said.cancel()  # the field was emptied: nothing found, nothing to say
            return ""
        n = self.results.count()
        text = S.N_FOUND.format(n=n) if n else self.note.text()
        self.count_said.later(text)
        return text

    def _nothing_found(self) -> str:
        """ "Nothing found.", or, when the other place holds matches (the open harness while the
        System tab shows, the diagram while a harness tab shows), how many and where (HF3-15):
        the person does not take "nothing here" for "nothing anywhere"."""
        text = self.text.text()
        if self.mode == FIND_HARNESS:
            other = len(self.diagram_search(text))
            return S.NOTHING_FOUND_DIAGRAM_HAS.format(n=other) if other else S.NOTHING_FOUND
        other = len(find_items(self.store.doc, text))
        return S.NOTHING_FOUND_HARNESS_HAS.format(n=other) if other else S.NOTHING_FOUND

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if watched is self.text and isinstance(event, QKeyEvent):
            if event.type() == QEvent.Type.KeyPress:
                key = event.key()
                back = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Down, Qt.Key.Key_Up):
                    self.count_said.cancel()  # the row or the selection is said instead
                if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                    self.enter(back)
                    return True
                if key in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                    self.chosen = self.move_in_list(1 if key == Qt.Key.Key_Down else -1) >= 0
                    self.say_current()
                    return True
        return super().eventFilter(watched, event)

    def _new_text(self) -> None:
        self.chosen = False  # Enter starts at the first match of the new text

    def enter(self, back: bool = False) -> str | None:
        """Enter in the field: the row chosen with Up or Down since the last Enter, as in Go to
        and Find command (HF9-12: it showed the row after it); else the next match (Shift+Enter:
        the one before)."""
        if self.chosen and self.results.currentItem() is not None:
            self.chosen = False
            return self.show_current()
        self.chosen = False
        return self.step(-1 if back else 1)

    def move_in_list(self, by: int) -> int:
        """Make the next (`by` 1) or the one before (-1) the current row; it wraps. Returns the
        row (-1: the list is empty)."""
        n = self.results.count()
        if not n:
            return -1
        row = self.results.currentRow()
        row = (0 if by > 0 else n - 1) if row < 0 else (row + by) % n
        self.results.setCurrentRow(row)
        return row

    def say_current(self) -> str:
        """Say the row that Up or Down chose, with its place ("Pin J1:3 RTN (2 of 3)"): the focus
        stays in the field, so a screen reader heard nothing, and Enter showed a row that the
        person had not heard (A11Y3-01). Returns what was said."""
        item = self.results.currentItem()
        if item is None:
            return ""
        text = S.ROW_OF.format(
            text=" ".join(item.text().split()),
            row=self.results.currentRow() + 1,
            n=self.results.count(),
        )
        announce(self.text, text)
        return text

    def step(self, by: int = 1) -> str | None:
        """Enter in the field: the first match, then the next one (Shift+Enter: the one before),
        selected and shown (UX-WIRES-07)."""
        if self.move_in_list(by) < 0:
            return None
        return self.show_current()

    def show_current(self) -> str | None:
        """Select the current item of the list and show it on the canvas."""
        item = self.results.currentItem()
        if item is None:
            return None
        target = str(item.data(ITEM))
        if self.mode == FIND_DIAGRAM:
            self.show_keys.emit([target], str(item.data(WHAT) or ""))
        else:
            self.show_items.emit([target])
        return target


class ExampleDialog(Dialog):
    """Copy an example into a folder and open the copy."""

    def __init__(
        self,
        open_copy: Callable[[Path, Path | None], bool],
        parent: QWidget | None = None,
        examples: list[Example] | None = None,
        base: Path | None = None,
    ) -> None:
        super().__init__(S.EXAMPLE_TITLE, parent)
        self.open_copy = open_copy
        # the proposed folder: `base/<example>`, until the person types or chooses another one
        # (UX-FILES-02); None: the person chooses
        self.base = base
        self._proposed = ""
        self.examples = examples if examples is not None else list_examples()
        self.box.addWidget(note_label(S.EXAMPLE_TEXT))
        self.list = QListWidget()
        self.list.setAccessibleName(S.EXAMPLES)
        # each example on wrapped lines: one long line was cut at the right (VIS-17)
        self.list.setWordWrap(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setResizeMode(QListWidget.ResizeMode.Adjust)
        for ex in self.examples:
            name = ex.label
            item = QListWidgetItem(
                S.EXAMPLE_ITEM.format(name=name, about=ex.about) if ex.about else name
            )
            item.setData(ITEM, ex.name)
            self.list.addItem(item)
        self.box.addWidget(self.list, 1)
        self.folder = _FolderRow(S.COPY_FOLDER)
        self.list.currentItemChanged.connect(lambda *_: self.propose_folder())
        # double-click or Enter on an example copies it (UX-FILES-03), Enter in the folder too
        self.list.itemActivated.connect(lambda _item: self.copy())
        self.folder.edit.returnPressed.connect(lambda: self.copy())
        if self.examples:
            self.list.setCurrentRow(0)
        form = QFormLayout()
        form.addRow(S.COPY_INTO, self.folder)
        self.box.addLayout(form)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.copy_button = QPushButton(S.COPY_AND_OPEN)
        mark(self.copy_button, "primary")
        close = QPushButton(S.CLOSE)
        self.copy_button.clicked.connect(self.copy)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, close))
        if not self.examples:
            self.outcome.setText(S.NO_EXAMPLES)
            self.copy_button.setEnabled(False)

    def propose_folder(self) -> None:
        """Fill in `base/<chosen example>` while the field is empty or still shows the folder
        proposed before."""
        example = self.chosen()
        if self.base is None or example is None:
            return
        if self.folder.edit.text() not in ("", self._proposed):
            return  # the person's own folder stays
        self._proposed = str(self.base / example.name)
        self.folder.edit.setText(self._proposed)

    def chosen(self) -> Example | None:
        item = self.list.currentItem()
        if item is None:
            return None
        name = item.data(ITEM)
        return next((e for e in self.examples if e.name == name), None)

    def copy(self) -> Path | None:
        """Copy the chosen example and open it. Returns the new `.yml`, or None."""
        example = self.chosen()
        folder = self.folder.folder()
        if example is None:
            self.outcome.setText(S.CHOOSE_EXAMPLE)
            return None
        if folder is None:
            self.outcome.setText(S.CHOOSE_COPY_FOLDER)
            return None
        try:
            yml, config = copy_example(example, folder)
        except ExampleError as exc:
            self.outcome.setText(str(exc))
            return None
        if not self.open_copy(yml, config):
            self.outcome.setText(S.COPIED_NOT_OPEN.format(folder=folder))
            return yml
        self.outcome.setText(S.COPIED.format(name=example.label, folder=folder))
        self.close()
        return yml


# the widest the Connect-by-signals table asks for, in characters: 40-character names scroll,
# so that the window fits a 1440 px screen at 200 % text
CONNECT_CHARS = 76


class ConnectDialog(Dialog):
    """The wires between two connectors by equal (or matching) signal names."""

    def __init__(
        self,
        store: DocStore,
        a: str,
        b: str,
        parent: QWidget | None = None,
        naming: Naming | None = None,
        refused: Callable[[], bool] = lambda: False,
    ) -> None:
        super().__init__(S.CONNECT_TITLE, parent)
        self.store = store
        self.refused = refused  # True (and the status bar says why): Add changes nothing now
        self.a, self.b = a, b
        self.naming = naming  # how the project writes its names (naming.json), as the rules
        self.box.addWidget(note_label(S.CONNECT_TEXT.format(a=a, b=b)))
        self.tree = QTreeWidget()
        pin_a, pin_b = S.CONNECT_PIN.format(cid=a), S.CONNECT_PIN.format(cid=b)
        self.tree.setHeaderLabels([pin_a, S.SIGNAL, pin_b, S.SIGNAL, S.MATCH])
        self.tree.setRootIsDecorated(False)
        # every column header shows (the last one was cut, with a scroll bar: VIS-18)
        self.tree.ensurePolished()  # the frame of the style sheet (2 px, A11Y-02), not Fusion's
        header = self.tree.header()
        width = sum(header.sectionSizeHint(i) for i in range(header.count()))
        cap = self.tree.fontMetrics().averageCharWidth() * CONNECT_CHARS  # long names scroll
        self.tree.setMinimumWidth(min(width, cap) + 2 * self.tree.frameWidth())
        self.tree.setAccessibleName(S.PROPOSED_WIRES)
        self.box.addWidget(self.tree, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.add_button = QPushButton(S.ADD_WIRES)
        mark(self.add_button, "primary")
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(self.add)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, close))
        self.matches: list[Match] = []
        store.changed.connect(self.fill)
        self.fill()

    def fill(self) -> list[Match]:
        """Show the proposal for the document as it is now."""
        self.tree.clear()
        doc = self.store.doc
        if self.a not in doc.connectors or self.b not in doc.connectors:
            self.matches = []
            self.outcome.setText(S.CONNECTOR_GONE)
        else:
            self.matches = signal_matches(doc, self.a, self.b, self.naming)
            for m in self.matches:
                word = S.MATCH_WORDS[m.relation]
                if not m.sure:
                    word = S.MATCH_EITHER_WAY.format(word=word)
                row = [m.pin_a, m.signal_a, m.pin_b, m.signal_b, word]
                item = QTreeWidgetItem(self.tree, row)
                # a partner name that reads both ways: the person chooses (HF2-05)
                item.setCheckState(0, Qt.CheckState.Checked if m.sure else Qt.CheckState.Unchecked)
            sure = sum(m.sure for m in self.matches)
            text = _to_add(sure) if self.matches else S.NO_MATCHES
            if sure < len(self.matches):
                text += " " + S.MATCH_CHOOSE.format(n=len(self.matches) - sure)
            self.outcome.setText(text)
        for col in range(self.tree.columnCount()):
            self.tree.resizeColumnToContents(col)
        self.add_button.setEnabled(bool(self.matches))
        return self.matches

    def chosen(self) -> list[Match]:
        out = []
        for i, m in enumerate(self.matches):
            item = self.tree.topLevelItem(i)
            if item is not None and item.checkState(0) == Qt.CheckState.Checked:
                out.append(m)
        return out

    def add(self) -> list[tuple[str, int]]:
        """Add the checked wires in one undo step. Returns the new wires (none while the
        connection overview shows: the window stays open from the drawing, FU-02)."""
        with status_hushed():  # the outcome line says it, the status bar shows it (A11Y3-04)
            refused = self.refused()
        if refused:  # the window says why too, not only the status bar (HF9-15)
            self.outcome.setText(overview_refused("connect_signals"))
            return []
        chosen = self.chosen()
        if not chosen:
            self.outcome.setText(S.CHECK_A_ROW)
            return []
        a, b = self.a, self.b

        def edit(doc: HarnessDoc) -> list[tuple[str, int]]:
            return [doc.add_wire((a, m.pin_a), (b, m.pin_b)) for m in chosen]

        made = self.store.apply_wiring(S.UNDO_CONNECT.format(a=a, b=b), edit)
        if made is None:
            return []
        self.store.select([wire_id(*w) for w in made])
        self.store.message.emit(_added_between(len(made), a, b))
        self.fill()
        self.outcome.setText(_added(len(made)) + self.outcome.text())
        return made


class ConnectPinsDialog(Dialog):
    """Wires between lists or ranges of pins of two connectors (see the module text). With a
    reviewed `parts.json`, the row Part offers its wire and cable parts, the generic ones of the
    materials list first (R98): the new wires get it as their sidecar `part_id`, and a cable
    that the wires make new gets its WireViz `pn`, `mpn` and `manufacturer`
    (`hds.drc.parts.wireviz_part`), so that the WireViz BOM lists it."""

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        parts: Callable[[], dict[str, dict[str, Any]]] = dict,
        refused: Callable[[], bool] = lambda: False,
    ) -> None:
        super().__init__(S.CONNECT_PINS_TITLE, parent)
        self.store = store
        self.refused = refused  # True (and the status bar says why): Add changes nothing now
        self.parts = parts
        self._parts: dict[str, dict[str, Any]] = {}
        self.part = QComboBox()
        self.part.setAccessibleName(S.PART)
        self.part.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.part.setMinimumContentsLength(24)
        self.part_note = note_label()
        self.part.currentIndexChanged.connect(self._show_part)
        self.add_header(S.CONNECT_PINS_TEXT)  # the one header (VIS10-04)
        self.from_cid = QComboBox()
        self.from_pins = QLineEdit()
        self.cable = QComboBox()
        self.cable.setEditable(True)
        self.cable.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.wires = QLineEdit()
        self.to_cid = QComboBox()
        self.to_pins = QLineEdit()
        for edit in (self.from_pins, self.to_pins):
            edit.setPlaceholderText(S.PIN_LIST_PLACEHOLDER)
            field_help(edit, S.PINS_COUNT_HELP)  # the intro is one sentence (A11YWIN-03)
        self.wires.setPlaceholderText(S.WIRES_PLACEHOLDER)
        field_help(self.wires, S.WIRES_HELP)
        field_help(self.cable, S.CABLE_HELP)
        line = self.cable.lineEdit()
        if line is not None:
            line.setPlaceholderText(S.CABLE_PLACEHOLDER)
        for box in (self.from_cid, self.to_cid, self.cable):
            box.setSizeAdjustPolicy(
                QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
            )
            box.setMinimumContentsLength(12)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.addRow(S.FROM_CONNECTOR, self.from_cid)
        form.addRow(S.FROM_PINS, self.from_pins)
        form.addRow(S.CABLE, self.cable)
        form.addRow(S.WIRES, self.wires)
        form.addRow(S.TO_CONNECTOR, self.to_cid)
        form.addRow(S.TO_PINS, self.to_pins)
        form.addRow(S.PART, self.part)
        form.addRow(self.part_note)
        self.form = form
        self.box.addLayout(form)
        self.preview = QTreeWidget()
        self.preview.setHeaderLabels(list(S.LINK_COLUMNS))
        self.preview.setRootIsDecorated(False)
        self.preview.setAccessibleName(S.WIRES_TO_ADD)
        self.box.addWidget(self.preview, 1)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.add_button = QPushButton(S.ADD_WIRES)
        mark(self.add_button, "primary")
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(self.add)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, close))
        self.links: list[PinLink] = []
        self._fill_names()
        conns = [i.split(":", 1)[1] for i in store.selection if i.startswith("conn:")]
        conns += [c for c in store.doc.connectors if c not in conns]  # then the others
        for box, cid in zip((self.from_cid, self.to_cid), conns, strict=False):
            box.setCurrentIndex(max(box.findText(cid), 0))
        for edit in (self.from_pins, self.wires, self.to_pins):
            edit.textChanged.connect(self.update_preview)
        for box in (self.from_cid, self.to_cid):
            box.currentIndexChanged.connect(self.update_preview)
        self.cable.currentTextChanged.connect(self.update_preview)
        # Enter in a field adds, as in Add connector (UX-WIRES-05)
        for field in (self.from_pins, self.wires, self.to_pins, self.cable.lineEdit()):
            if field is not None:
                field.returnPressed.connect(self.add)
        store.changed.connect(self._doc_changed)
        self.fill_parts()
        self.update_preview()

    def fill_parts(self) -> int:
        """The wire and cable parts of the reviewed parts.json, generic first; the Part row is
        hidden without one. The picked part stays picked when it is still there."""
        keep = str(self.part.currentData() or "")
        self._parts = parts_for(self.parts(), "wire")
        self.part.blockSignals(True)
        self.part.clear()
        self.part.addItem(S.NOT_GIVEN, "")
        for pid, rec in self._parts.items():
            self.part.addItem(part_item(pid, rec), pid)
            self.part.setItemData(
                self.part.count() - 1, part_details(pid, rec), Qt.ItemDataRole.ToolTipRole
            )
        self.part.setCurrentIndex(max(self.part.findData(keep), 0))
        self.part.blockSignals(False)
        self.form.setRowVisible(self.part, bool(self._parts))
        self._show_part()
        return len(self._parts)

    def _show_part(self) -> None:
        pid = str(self.part.currentData() or "")
        self.part_note.setText(part_details(pid, self._parts.get(pid)) if pid else "")
        self.form.setRowVisible(self.part_note, bool(pid))

    def present(self) -> None:
        if not self.isVisible():
            self.fill_parts()  # the parts list can have changed since the dialog was open
        super().present()
        # the connectors are chosen (from the selection): the pins are next (UX-WIRES-05)
        (self.from_pins if self.from_cid.count() else self.from_cid).setFocus()

    def set_from(self, cid: str) -> bool:
        """Make `cid` the From connector. When it was the To connector too, the To connector is
        the next other connector. False when the harness has no connector `cid`."""
        index = self.from_cid.findText(cid)
        if index < 0:
            return False
        self.from_cid.setCurrentIndex(index)
        if self.to_cid.currentText() == cid and self.to_cid.count() > 1:
            self.to_cid.setCurrentIndex((index + 1) % self.to_cid.count())
        self.from_pins.setFocus()
        return True

    def _fill_names(self) -> None:
        """The connectors and the cables of the document in the boxes; the choices stay."""
        doc = self.store.doc
        for box, names in (
            (self.from_cid, list(doc.connectors)),
            (self.to_cid, list(doc.connectors)),
            (self.cable, ["", *doc.cables]),
        ):
            text = box.currentText()
            box.blockSignals(True)
            box.clear()
            box.addItems(names)
            index = box.findText(text)
            if index >= 0:
                box.setCurrentIndex(index)
            elif box.isEditable():
                box.setEditText(text)
            box.blockSignals(False)

    def _doc_changed(self) -> None:
        self._fill_names()
        self.update_preview()

    def _plan(self, doc: HarnessDoc) -> list[PinLink]:
        return plan_links(
            doc,
            self.from_cid.currentText(),
            self.from_pins.text(),
            self.cable.currentText(),
            self.wires.text(),
            self.to_cid.currentText(),
            self.to_pins.text(),
        )

    def update_preview(self) -> list[PinLink]:
        """Show the wires that "Add wires" adds, or the reason why there are none."""
        self.preview.clear()
        self.links = []
        if not self.from_pins.text().strip() or not self.to_pins.text().strip():
            self.outcome.setText(S.TYPE_THE_PINS)
        else:
            try:
                self.links = self._plan(self.store.doc)
            except DocError as exc:
                self.outcome.setText(str(exc))
            else:
                self.outcome.setText(_to_add(len(self.links)))
        for k in self.links:
            cable = S.NEW_CABLE.format(cable=k.cable) if k.new_cable else k.cable
            row = [":".join(k.from_end), cable, str(k.wire), ":".join(k.to_end)]
            QTreeWidgetItem(self.preview, row)
        for col in range(self.preview.columnCount()):
            self.preview.resizeColumnToContents(col)
        self.add_button.setEnabled(bool(self.links))
        return self.links

    def add(self) -> list[tuple[str, int]]:
        """Add the wires of the preview in ONE undo step. Returns the new wires (none while the
        connection overview shows: the window stays open from the drawing, FU-02)."""
        with status_hushed():  # the outcome line says it, the status bar shows it (A11Y3-04)
            refused = self.refused()
        if refused:  # the window says why too, not only the status bar (HF9-15)
            self.outcome.setText(overview_refused("connect_pins"))
            return []
        if not self.update_preview():
            return []
        a, b = self.from_cid.currentText(), self.to_cid.currentText()
        n = len(self.links)
        before = self.store.wires()
        pairs = [
            f"{':'.join(k.from_end)} - {':'.join(k.to_end)}"
            for k in self.links
            if parallel(before, k.from_end, k.to_end)
        ]
        pid = str(self.part.currentData() or "") if self.form.isRowVisible(self.part) else ""
        fields = wireviz_part(pid, self._parts.get(pid)) if pid else {}

        def add_wires(doc: HarnessDoc) -> list[tuple[str, int]]:
            links = self._plan(doc)
            new = {k.cable for k in links if k.new_cable}
            out = add_links(doc, links)
            if pid:
                for cable, wire in out:
                    doc.set_wire(cable, wire, part_id=pid)
                for cable in sorted(new):
                    doc.set_cable(cable, **fields)
            return out

        made = self.store.apply_wiring(S.UNDO_CONNECT_PINS.format(n=n, a=a, b=b), add_wires)
        if made is None:
            return []
        self.store.select([wire_id(*w) for w in made])
        note = S.PARALLEL_ADDED.format(pairs=", ".join(pairs)) if pairs else ""
        self.store.message.emit(_added_between(len(made), a, b) + note)
        for edit in (self.from_pins, self.wires, self.to_pins):
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)
        self.update_preview()
        extra = note.strip() + " " if note else ""
        self.outcome.setText(_added(len(made)) + extra + self.outcome.text())
        self.from_pins.setFocus()  # the next pins (the Add button is off now)
        return made


class JointDialog(Dialog):
    """Add a solder joint: the number of inputs (default 2) and of outputs (default 1), 1 to 64
    each (`HarnessDoc.add_solder_joint`), then "Add" calls `add(inputs, outputs)` (the main
    window adds, places and selects it); the dialog closes when the joint was added. With one
    input, the outputs start at 2 (at least 3 pins in all: one input and one output is a
    splice)."""

    def __init__(
        self, add: Callable[[int, int], str | None], parent: QWidget | None = None
    ) -> None:
        super().__init__(S.JOINT_TITLE, parent)
        self.add_joint = add
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        head = self.add_header(S.JOINT_TEXT, S.JOINT_MORE)
        # a line of about 50 characters; a width in characters follows the font and the scale
        head.setMinimumWidth(head.line.fontMetrics().averageCharWidth() * 50)
        form = QFormLayout()
        self.inputs = QSpinBox()
        self.inputs.setRange(*JOINT_INPUTS)
        self.inputs.setToolTip(S.JOINT_INPUTS_TIP)
        self.outputs = QSpinBox()
        self.outputs.setRange(*JOINT_OUTPUTS)
        self.outputs.setToolTip(S.JOINT_OUTPUTS_TIP)
        # the counts fit each other once a number is typed in full, not after its first digit
        # ("14" read as 1 raised Outputs to 2: HF6-12)
        self.inputs.setKeyboardTracking(False)
        self.outputs.setKeyboardTracking(False)
        self._reset()
        self.inputs.valueChanged.connect(lambda _n: self._fit(self.outputs))
        self.outputs.valueChanged.connect(lambda _n: self._fit(self.inputs))
        form.addRow(S.JOINT_INPUTS, self.inputs)
        form.addRow(S.JOINT_OUTPUTS, self.outputs)
        self.box.addLayout(form)
        self.add_button = QPushButton(S.ADD)
        mark(self.add_button, "primary")
        self.add_button.setDefault(True)
        cancel = QPushButton(S.CANCEL)
        self.add_button.clicked.connect(self.submit)
        cancel.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, cancel))

    def _reset(self) -> None:
        self.inputs.setValue(2)  # each joint starts with 2 inputs and 1 output, as before R96
        self.outputs.setValue(1)

    def _fit(self, other: QSpinBox) -> None:
        """At least `JOINT_MIN_PINS` pins: the other count goes up when this one is too low."""
        short = JOINT_MIN_PINS - self.inputs.value() - self.outputs.value()
        if short > 0:
            other.setValue(other.value() + short)

    def present(self) -> None:
        self._reset()
        super().present()
        self.inputs.setFocus()
        self.inputs.selectAll()

    def submit(self) -> str | None:
        """Add the joint. Returns its name (then the dialog closes), or None."""
        self.inputs.interpretText()  # a number still being typed counts (HF6-12)
        self.outputs.interpretText()
        cid = self.add_joint(self.inputs.value(), self.outputs.value())
        if cid is not None:
            self.close()
        return cid

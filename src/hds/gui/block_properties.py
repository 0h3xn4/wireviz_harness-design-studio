# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Properties at the right of the block diagram editor on the System tab
(`hds.gui.block_editor`): one page per kind of selected item (the diagram, a block, a frame, an
interface, several items: `hds.gui.block_multi`), and the texts and icons of the block and
interface types in its choice boxes. A change is one undo step of the editor."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from hds import block_edit
from hds.block_outputs import link_sums_lines, models_text, reqs_text, sums_text, type_picture
from hds.block_verify import short
from hds.blocks import (
    LINE_STYLES,
    MODELS,
    BlocksError,
    Diagram,
    FieldValue,
    Interface,
    reqs_from_text,
    with_field,
)
from hds.free_pins import FreePins, pin_runs
from hds.gui import strings as S
from hds.gui.a11y import follow_rows, tab_readable
from hds.gui.block_canvas_items import kind_of, name_of
from hds.gui.block_fields import FieldRows, ReqCompleter, TypeBox, unknown_reqs_text
from hds.gui.block_multi import SeveralPage, parent_text, unfolded_text
from hds.gui.dialogs import note_label
from hds.gui.icons import swatch_icon
from hds.gui.theme import current_theme
from hds.vocabulary import BlockType, InterfaceType, Types

if TYPE_CHECKING:
    from hds.gui.block_editor import BlockEditor


def type_icon(types: Types, t: BlockType) -> QIcon:
    """The icon of a block type in a menu or a choice box: its colours and its picture (R36)."""
    pic = type_picture(types, t.key)
    if pic is None:
        return swatch_icon(t.fill, t.stroke)
    return swatch_icon(t.fill, t.stroke, pic.strokes, pic.filled)


def _link_choice(i: Interface) -> str:
    """A link in the list of Redundant with: `IF-7 28 V power (OBC-B - PCDU)`."""
    name = f" {i.name}" if i.name else ""
    return f"{i.id}{name} ({i.from_block} - {i.to_block})"


NBSP = "\u00a0"


def unbroken(runs: str) -> str:
    """The runs of pins with no-break spaces inside each run (`8 to 9` stays on one line), so
    that the wrapped side panel never breaks a range over two lines (CHK-C09)."""
    return ", ".join(run.replace(" ", NBSP) for run in runs.split(", ")) if runs else runs


def free_pins_text(f: FreePins) -> str:
    """One line of the side panel of a block: `J4 · 7 of 9 pins free: 2, 4 to 9 (spare 9)`,
    `J4 · 0 of 9 pins free, 1 spare wire (9 → CAMERA_J2:1 (CAMERA J2))`, or `J4 · pins not
    known` (R154)."""
    text = S.BLK_FREE_PINS_LINE.format(connector=f.box_connector or f.device, count=f.count_text())
    if f.known and f.free:
        text += S.BLK_FREE_PINS_RUNS.format(runs=unbroken(f.runs()))
    if f.spare:
        text += S.BLK_FREE_PINS_SPARE.format(runs=unbroken(pin_runs(f.pins, f.spare)))
    if f.spare_far:
        text += S.BLK_FREE_PINS_SPARE_WIRES.format(wires="; ".join(f.spare_far))
    if f.known and not f.harnesses and not f.near:  # a near name does reach it (CHK-04)
        text += S.BLK_FREE_PINS_NONE_YET
    if f.not_counted:
        text += S.BLK_FREE_PINS_NOT_COUNTED.format(who=", ".join(f.not_counted))
    if f.near:
        text += S.BLK_FREE_PINS_NEAR.format(who="; ".join(f.near))
    return text


def type_text(t: BlockType | InterfaceType) -> str:
    """The text of a block or interface type in a choice box; a type that no list of the
    project has says so."""
    return t.name if t.known else S.BLK_TYPE_UNKNOWN.format(type=t.key)


class Properties(QWidget):
    """The properties of the selection: one page per kind of item (see the module)."""

    def __init__(self, window: BlockEditor) -> None:
        super().__init__()
        self.editor = window
        self._filling = False
        self.refusal: str | None = None  # why the last value typed was refused (HF4-07)
        theme = current_theme()
        box = QVBoxLayout(self)
        box.setContentsMargins(theme.space(8), theme.space(8), theme.space(8), theme.space(8))
        heading = QLabel(S.BLK_PANEL)
        heading.setProperty("heading", True)
        box.addWidget(heading)
        self.pages = QStackedWidget()
        self.pages.setAccessibleName(S.BLK_PANEL)  # not "layered pane" (A11Y2-10)
        box.addWidget(self.pages, 1)
        # the diagram (nothing selected)
        page, form = self._page()
        self.title = QLineEdit()
        form.addRow(S.BLK_DIAGRAM_TITLE, self.title)
        self.lines = QComboBox()  # how the links are drawn: right-angle or straight
        for style in LINE_STYLES[::-1]:
            self.lines.addItem(S.BLK_LINES_CHOICES[style], style)
        self.lines.setToolTip(S.BLK_LINES_TIP)
        form.addRow(S.BLK_LINES, self.lines)
        self.counts = tab_readable(note_label())
        form.addRow(self.counts)
        self.sums = tab_readable(note_label())  # the sums of the whole diagram (R48)
        self.sums.setToolTip(S.BLK_SUMS_TIP)
        form.addRow(S.BLK_SUMS, self.sums)
        self.diagram_form = form
        self.hint = note_label(S.BLK_EMPTY_HINT)
        form.addRow(self.hint)
        self.diagram_page = page
        # a block
        page, form = self._page()
        self.block_name = QLineEdit()
        form.addRow(S.BLK_NAME, self.block_name)
        self.block_type = TypeBox()
        self.block_type.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.block_type.setToolTip(S.BLK_TYPE_TIP)
        form.addRow(S.BLK_TYPE, self.block_type)
        models = QWidget()
        self.models_row = QHBoxLayout(models)
        self.models_row.setContentsMargins(0, 0, 0, 0)
        self.models: dict[str, QCheckBox] = {}
        self._set_models(MODELS)
        form.addRow(S.BLK_MODELS, models)
        self.block_parent = QComboBox()
        form.addRow(S.BLK_SUBSYSTEM, self.block_parent)
        self.library = QComboBox()
        self.library.setEditable(True)
        self.library.setToolTip(S.BLK_LIBRARY_TIP)
        form.addRow(S.BLK_LIBRARY, self.library)
        self.block_reqs = QLineEdit()
        self.block_reqs.setToolTip(S.BLK_REQS_TIP)
        ReqCompleter(self.block_reqs, window.known_requirements)  # HF5-22
        form.addRow(S.BLK_REQS, self.block_reqs)
        # the own fields of its type (R48), as rows after Requirements
        self.block_fields = FieldRows(
            form, self.block_reqs, lambda n, v: self._field("block", n, v), self._refused
        )
        self.block_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.block_notes)
        self.block_links = tab_readable(note_label())  # read by Tab too (A11Y3-02)
        form.addRow(S.BLK_INTERFACES, self.block_links)
        # the interface fields added up over its links (R60)
        self.block_link_sums = tab_readable(note_label())
        self.block_link_sums.setToolTip(S.BLK_LINK_SUMS_TIP)
        form.addRow(S.BLK_LINK_SUMS, self.block_link_sums)
        # the free pins of each connector of its library device over all harnesses (R154)
        self.block_free = tab_readable(note_label())
        self.block_free.setToolTip(S.BLK_FREE_PINS_TIP)
        form.addRow(S.BLK_FREE_PINS, self.block_free)
        # every pin of the device and where it goes (R155): the window Pins of OBC…
        self.block_pins = QPushButton(S.BLK_ACTIONS["device_pins"][0])
        self.block_pins.setObjectName("block_device_pins")
        self.block_pins.setToolTip(S.BLK_ACTIONS["device_pins"][1])
        self.block_pins.clicked.connect(lambda: self.editor.show_device_pins())
        form.addRow("", self.block_pins)
        self.block_form = form
        follow_rows(form)
        self.block_page = page
        # a subsystem
        page, form = self._page()
        self.sub_name = QLineEdit()
        form.addRow(S.BLK_NAME, self.sub_name)
        self.sub_parent = QComboBox()
        form.addRow(S.BLK_PARENT, self.sub_parent)
        self.sub_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.sub_notes)
        self.sub_folded = QCheckBox(S.BLK_FOLDED_PROPERTY)  # R59: one box with its links
        self.sub_folded.setToolTip(S.BLK_FOLDED_PROPERTY_TIP)
        form.addRow("", self.sub_folded)
        self.sub_sums = tab_readable(note_label())  # the number fields over its blocks (R48)
        self.sub_sums.setToolTip(S.BLK_SUMS_TIP)
        form.addRow(S.BLK_SUMS, self.sub_sums)
        self.sub_form = form
        self.sub_page = page
        # an interface
        page, form = self._page()
        self.if_name = QLineEdit()
        form.addRow(S.BLK_NAME, self.if_name)
        self.if_id = QLineEdit()  # the id can be given and corrected (REC-09)
        self.if_id.setObjectName("block_link_id")
        self.if_id.setToolTip(S.BLK_LINK_ID_TIP)
        form.addRow(S.BLK_LINK_ID, self.if_id)
        self.if_type = TypeBox()
        self.if_type.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.if_type.setToolTip(S.BLK_TYPE_TIP)
        form.addRow(S.BLK_TYPE, self.if_type)
        self.if_redundant = QComboBox()  # the other link of a redundant pair (R72)
        self.if_redundant.setToolTip(S.BLK_REDUNDANT_TIP)
        form.addRow(S.BLK_REDUNDANT, self.if_redundant)
        self.if_redundant_also = tab_readable(note_label())
        form.addRow(self.if_redundant_also)
        self.if_reqs = QLineEdit()
        self.if_reqs.setToolTip(S.BLK_REQS_TIP)
        ReqCompleter(self.if_reqs, window.known_requirements)
        form.addRow(S.BLK_REQS, self.if_reqs)
        self.if_fields = FieldRows(
            form, self.if_reqs, lambda n, v: self._field("interface", n, v), self._refused
        )
        self.if_notes = QLineEdit()
        form.addRow(S.BLK_NOTES, self.if_notes)
        # the facts of the link after the fields, each a Tab stop, and Swap ends after its
        # ends: Enter on a link starts on Name, and Tab never reached them above it (A11Y3-02)
        self.ends = tab_readable(note_label())
        form.addRow(S.BLK_FROM_TO, self.ends)
        self.swap = QPushButton(S.BLK_SWAP)
        form.addRow(self.swap)
        self.needs = tab_readable(note_label())
        form.addRow(S.BLK_HARNESSES, self.needs)
        self.if_status = tab_readable(note_label())
        form.addRow(S.BLK_STATUS, self.if_status)
        # the lines of its type against its harnesses (R71)
        self.if_lines = tab_readable(note_label())
        self.if_lines.setToolTip(S.BLK_CARRIES_TIP)
        form.addRow(S.BLK_CARRIES, self.if_lines)
        self.if_shield = tab_readable(note_label())  # the shield that its type asks for (R145)
        self.if_shield.setToolTip(S.BLK_SHIELD_TIP)
        form.addRow(S.BLK_SHIELD, self.if_shield)
        self.if_form = form
        # the pins of the link as its harnesses build it (R202): the window Pins of IF-5…
        self.if_pins = QPushButton(S.BLK_ACTIONS["link_pins"][0])
        self.if_pins.setObjectName("block_link_pins")
        self.if_pins.setToolTip(S.BLK_ACTIONS["link_pins"][1])
        self.if_pins.clicked.connect(lambda: self.editor.show_link_pins())
        form.addRow(self.if_pins)
        self.new_button = QPushButton(S.BLK_ACTIONS["new_harness"][0])
        self.new_button.setToolTip(S.BLK_ACTIONS["new_harness"][1])
        form.addRow(self.new_button)
        self.implement_button = QPushButton(S.BLK_ACTIONS["implement"][0])
        self.implement_button.setToolTip(S.BLK_ACTIONS["implement"][1])
        form.addRow(self.implement_button)
        follow_rows(form)
        self.if_page = page
        # several items: the values they share, one change for all (R69)
        self.several_page = SeveralPage(window)
        self.pages.addWidget(self.several_page)

        self.title.editingFinished.connect(self._title)
        self.lines.activated.connect(lambda _i: self.editor.set_lines(self.lines.currentData()))
        self.block_name.editingFinished.connect(lambda: self._rename(self.block_name))
        self.sub_name.editingFinished.connect(lambda: self._rename(self.sub_name))
        self.block_type.activated.connect(lambda _i: self._block())
        self.block_parent.activated.connect(lambda _i: self._block())
        line = self.library.lineEdit()
        if line is not None:
            line.editingFinished.connect(self._block)
        self.library.activated.connect(lambda _i: self._block())
        self.block_reqs.editingFinished.connect(self._block)
        self.block_notes.editingFinished.connect(self._block)
        self.sub_parent.activated.connect(lambda _i: self._subsystem())
        self.sub_notes.editingFinished.connect(self._subsystem)
        self.sub_folded.toggled.connect(self._fold)
        self.if_name.editingFinished.connect(self._interface)
        self.if_id.editingFinished.connect(self._link_id)
        self.if_type.activated.connect(lambda _i: self._interface())
        self.if_redundant.activated.connect(lambda _i: self._redundant())
        self.if_reqs.editingFinished.connect(self._interface)
        self.if_notes.editingFinished.connect(self._interface)
        self.swap.clicked.connect(self._swap)
        self.new_button.clicked.connect(lambda: self.editor.new_harness())
        self.implement_button.clicked.connect(lambda: self.editor.implement())

    def _set_models(self, models: tuple[str, ...]) -> None:
        """One tick per model to choose from (the models of the project and those the block
        lists); the ticks are made again only when the models change."""
        if tuple(self.models) == models:
            return
        while self.models_row.count():
            item = self.models_row.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.deleteLater()
        self.models = {}
        for m in models:
            tick = QCheckBox(m)
            tick.setAccessibleName(f"{S.BLK_MODELS} {m}")
            tick.clicked.connect(lambda _on: self._block())
            self.models[m] = tick
            self.models_row.addWidget(tick)
        self.models_row.addStretch(1)
        form = getattr(self, "block_form", None)
        if form is not None:  # the new ticks between Type and Subsystem, as they show
            follow_rows(form)

    @staticmethod
    def _set_choices(combo: QComboBox, choices: list[tuple[str, str]], now: str) -> None:
        """Fill `combo` with (text, value) and choose `now`."""
        combo.clear()
        for text, value in choices:
            combo.addItem(text, value)
        combo.setCurrentIndex(max(0, combo.findData(now)))

    def _page(self) -> tuple[QWidget, QFormLayout]:
        page = QWidget()
        form = QFormLayout(page)
        form.setContentsMargins(0, 0, 0, 0)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.pages.addWidget(page)
        return page, form

    @property
    def diagram(self) -> Diagram:
        return self.editor.diagram

    def key(self) -> str | None:
        sel = self.editor.canvas.selected
        return sel[0] if len(sel) == 1 else None

    # ---- filling in ------------------------------------------------------------------------
    def fill(self) -> None:
        self._filling = True
        try:
            self._fill()
            for edit in self.findChildren(QLineEdit):  # the start of a long text (VIS-26)
                if not edit.hasFocus():
                    edit.setCursorPosition(0)
        finally:
            self._filling = False

    def _fill(self) -> None:
        d = self.diagram
        sel = self.editor.canvas.selected
        self.editor.show_lines(d.lines)
        if not sel:
            self.title.setText(d.title or "")
            self.lines.setCurrentIndex(self.lines.findData(d.lines))
            self.counts.setText(
                S.BLK_COUNTS.format(
                    blocks=len(d.blocks),
                    subsystems=len(d.subsystems),
                    interfaces=len(d.interfaces),
                )
            )
            sums = sums_text(d, None)
            self.sums.setText(sums)
            self.diagram_form.setRowVisible(self.sums, bool(sums))
            self.pages.setCurrentWidget(self.diagram_page)
            return
        if len(sel) > 1:
            self.several_page.fill(d, sel)
            self.pages.setCurrentWidget(self.several_page)
            return
        kind, name = kind_of(sel[0]), name_of(sel[0])
        block, sub, iface = d.block(name), d.subsystem(name), d.interface(name)
        if kind == "block" and block is not None:
            self.block_name.setText(block.name)
            types = d.types
            offered = types.offered_block_types([block.type])
            self._set_choices(self.block_type, [(type_text(t), t.key) for t in offered], block.type)
            for n, t in enumerate(offered):
                self.block_type.setItemIcon(n, type_icon(types, t))
            self._set_models(types.offered_models(block.models))
            has = d.has_models(block) or not types.is_block_type(block.type)
            for m, tick in self.models.items():
                tick.setChecked(m in block.models)
                tick.setEnabled(has or m in block.models)
            self._parents(self.block_parent, block.subsystem, ())
            self._fill_library(block.library)
            self.block_reqs.setText(reqs_text(block.reqs))
            self.block_fields.show(d.fields_of(block), block.fields, sel[0])
            self.block_notes.setText(block.notes or "")
            links = [
                S.BLK_LINK_STATE.format(
                    id=i.id,
                    other=i.other(block.name),
                    name=i.label,
                    type=i.type,
                    state=self.editor.state_text(i.id),
                )
                if self.editor.verification is not None
                else f"{i.id} {i.other(block.name)}: {i.label} ({i.type})"
                for i in d.interfaces_of(block.name)
            ]
            self.block_links.setText("\n".join(links) if links else S.BLK_NO_INTERFACE)
            link_sums = link_sums_lines(d, block.name)
            self.block_link_sums.setText("\n".join(link_sums))
            self.block_form.setRowVisible(self.block_link_sums, bool(link_sums))
            self._show_free(block.name)
            self.pages.setCurrentWidget(self.block_page)
        elif kind == "subsystem" and sub is not None:
            self.sub_name.setText(sub.name)
            self._parents(self.sub_parent, sub.parent, (sub.name, *d.inside(sub.name)))
            self.sub_notes.setText(sub.notes or "")
            self.sub_folded.setChecked(sub.folded)
            sums = sums_text(d, sub.name)
            self.sub_sums.setText(sums)
            self.sub_form.setRowVisible(self.sub_sums, bool(sums))
            self.pages.setCurrentWidget(self.sub_page)
        elif kind == "interface" and iface is not None:
            self.ends.setText(S.BLK_FROM_TO_TEXT.format(a=iface.from_block, b=iface.to_block))
            self.if_name.setText(iface.name or "")
            self.if_id.setText(iface.id)
            self._set_choices(
                self.if_type,
                [(type_text(t), t.key) for t in d.types.offered_interface_types([iface.type])],
                iface.type,
            )
            partners = d.redundant_partners(iface.id)
            self._set_choices(
                self.if_redundant,
                [(S.BLK_REDUNDANT_NONE, "")]
                + [(_link_choice(i), i.id) for i in d.interfaces if i.id != iface.id],
                partners[0] if partners else "",
            )
            self.if_redundant_also.setText(
                S.BLK_REDUNDANT_ALSO.format(ids=", ".join(partners[1:])) if partners[1:] else ""
            )
            self.if_form.setRowVisible(self.if_redundant_also, len(partners) > 1)
            self.if_reqs.setText(reqs_text(iface.reqs))
            self.if_fields.show(d.fields_of(iface), iface.fields, sel[0])
            self.if_notes.setText(iface.notes or "")
            self.needs.setText(models_text(d, iface))
            self.if_status.setText(self.editor.status_text(iface.id))
            carries = self.lines_text(iface.id, d.types.interface_lines(iface.type))
            self.if_lines.setText(carries)
            self.if_form.setRowVisible(self.if_lines, bool(carries))
            shield = d.types.interface_shield(iface.type)
            self.if_shield.setText(S.BLK_SHIELD_TEXT[shield] if shield else "")
            self.if_form.setRowVisible(self.if_shield, bool(shield))
            text = S.LINKPINS_BUTTON.format(iid=iface.id)
            self.if_pins.setText(text)
            self.if_pins.setAccessibleName(text.rstrip("…"))  # as it reads (CHK-C05)
            self.pages.setCurrentWidget(self.if_page)

    def _show_free(self, block: str) -> None:
        """The row Free pins of a block: one line per connector of its library device (R154);
        hidden when it has none. While a harness of the folder cannot be read, a block with
        ports says why nothing is counted, and keeps the button Pins of OBC… (CHK-05)."""
        free = [free_pins_text(f) for f in self.editor.free_pins_of(block)]
        problem = self.editor.views_error  # as `free_pins_of` read the harnesses just now
        if problem and self.editor.device_ports(block):
            free = [S.BLK_FREE_PINS_UNREADABLE.format(error=problem)]
        self.block_free.setText("\n".join(free))
        self.block_form.setRowVisible(self.block_free, bool(free))
        text = S.BLK_DEVICE_PINS_BUTTON.format(device=block)
        self.block_pins.setText(text)
        # the name as the button reads, without the ellipsis: a voice user says what is shown
        self.block_pins.setAccessibleName(text.rstrip("…"))  # (CHK-C05, WCAG 2.5.3)
        self.block_form.setRowVisible(self.block_pins, bool(free))

    def lines_text(self, iid: str, lines: tuple[str, ...]) -> str:
        """The lines of the type of the link `iid` and, per harness that builds it, which have
        a wire (R71); "" for a type without lines."""
        if not lines:
            return ""
        v = self.editor.verification
        p = None if v is None else v.planned_of(iid)
        checks = () if p is None else p.line_checks
        names = ", ".join(lines)
        if not checks:
            return S.BLK_CARRIES_WAITING.format(lines=names)
        out = []
        for c in checks:
            h = short(c.harness)
            if not c.missing:
                out.append(S.BLK_CARRIES_ALL.format(harness=h, n=len(lines), lines=names))
            elif c.found:
                out.append(
                    S.BLK_CARRIES_SOME.format(
                        harness=h, found=", ".join(c.found), missing=", ".join(c.missing)
                    )
                )
            else:
                out.append(S.BLK_CARRIES_NONE.format(harness=h, missing=", ".join(c.missing)))
            # a line found in a name that holds another line too: named, to judge (HF4-04)
            out += [S.BLK_CARRIES_SHARED.format(line=x, signal=s) for x, s in c.shared]
        return "\n".join(out)

    def _parents(self, combo: QComboBox, now: str | None, exclude: tuple[str, ...]) -> None:
        combo.clear()
        combo.addItem(S.BLK_TOP, None)
        for s in self.diagram.subsystems:
            if s.name not in exclude:
                combo.addItem(parent_text(self.diagram, s.name), s.name)
        index = combo.findData(now)
        combo.setCurrentIndex(max(0, index))

    def focus_name(self) -> None:
        page = self.pages.currentWidget()
        field = {
            id(self.block_page): self.block_name,
            id(self.sub_page): self.sub_name,
            id(self.if_page): self.if_name,
            id(self.diagram_page): self.title,
        }.get(id(page))
        if field is not None:
            field.setFocus()
            field.selectAll()

    def commit_pending(self) -> str | None:
        """Take each value still being typed in a field of the panel shown (no Enter, no Tab),
        as Enter would: before the Workbench closes or another project opens, so that nothing
        typed is lost without a word (HF4-07). Returns why a value was refused (the window then
        stays), else None."""
        page = self.pages.currentWidget()
        if page is None:
            return None
        before = self.editor.last_message
        self.editor.last_message = ""  # what the edits below say
        self.refusal = None
        for edit in list(page.findChildren(QLineEdit)):
            if not isValid(edit) or not edit.isModified() or edit.isReadOnly():
                continue
            edit.setModified(False)
            edit.editingFinished.emit()
            if self.refusal is None and isValid(edit) and edit.property("refused"):
                self.refusal = self.editor.last_message  # a field value (HF3-07)
        message = self.editor.last_message
        refused = S.BLK_REFUSED.split("{", 1)[0]
        if self.refusal is None and message and message.startswith(refused):
            self.refusal = message  # a name, requirement ID or other value the diagram refused
        if not message:
            self.editor.last_message = before
        return self.refusal

    # ---- edits -----------------------------------------------------------------------------
    def _apply(self, edit: Callable[[Diagram], Diagram], text: str, select: list[str]) -> None:
        if not self._filling:
            self.editor.apply(edit, text, select)

    def _apply_into(
        self, edit: Callable[[Diagram], Diagram], into: str | None, text: str, select: list[str]
    ) -> None:
        """`edit`, and when it moves the item into the subsystem `into` that is folded (or in a
        folded one), unfold it in the same undo step and say so in the status bar."""
        if self._filling:
            return
        hiding = block_edit.folded_holders(self.diagram, into)
        if not hiding:
            self.editor.apply(edit, text, select)
            return
        if self.editor.apply(lambda d: block_edit.unfold_into(edit(d), into), text, select):
            self.editor.show_message(unfolded_text(hiding).strip())

    def _title(self) -> None:
        title = self.title.text().strip() or None
        if title != self.diagram.title:
            self._apply(lambda d: replace(d, title=title), S.BLK_UNDO_TITLE, [])

    def _rename(self, field: QLineEdit) -> None:
        key = self.key()
        if key is None or self._filling:
            return
        old, new = name_of(key), field.text().strip()
        if new == old:
            return
        self.editor.rename(old, new, [f"{kind_of(key)}:{new}"])

    def _block(self) -> None:
        key = self.key()
        block = None if key is None else self.diagram.block(name_of(key))
        if key is None or block is None or self._filling:
            return
        kind = self.block_type.currentData()
        types = self.diagram.types
        ticked = tuple(m for m, tick in self.models.items() if tick.isChecked())
        has = types.has_models(kind, ticked) if types.is_block_type(kind) else True
        models = ticked if has else ()
        library = self.library.currentText().strip() or None
        reqs = self._reqs(self.block_reqs, f"blocks.{block.name}.reqs")
        if reqs is None:
            return
        new = replace(
            block,
            type=kind,
            models=models,
            subsystem=self.block_parent.currentData(),
            library=library,
            notes=self.block_notes.text().strip() or None,
            reqs=reqs,
        )
        if new != block:
            # into a folded frame: it unfolds in the same undo step (HF4-13)
            self._apply_into(
                lambda d: d.update_block(new),
                new.subsystem if new.subsystem != block.subsystem else None,
                S.BLK_UNDO_EDIT.format(name=block.name),
                [key],
            )
            now = self.diagram.block(block.name)
            if now is not None and now.type == kind != block.type:
                old, typ = types.block_type(block.type), types.block_type(kind)
                self._say_type(block.name, type_text(old), type_text(typ))
            self._note_unknown(block.reqs, reqs, block.name)
            if now is not None and library is not None and library != block.library:
                self._note_device(library)

    def _fill_library(self, device: str | None) -> None:
        """The Library device box: the devices of the library and the device of the block; the
        empty box says where a library comes from (WALK-04)."""
        self.library.clear()
        self.library.addItem("", None)
        known = self.editor.library_devices()
        for dev in known:
            self.library.addItem(dev, dev)
        self.library.setEditText(device or "")
        line = self.library.lineEdit()
        if line is not None:
            line.setPlaceholderText(S.BLK_LIBRARY_CHOOSE if known else S.BLK_LIBRARY_NONE)

    def _note_device(self, device: str) -> None:
        """Say at once when a library device just typed is not in the library of the project
        (or there is none): a name that matches nothing was taken without a word (WALK-04)."""
        known = self.editor.library_devices()
        if device in known:
            return
        text = S.BLK_LIBRARY_UNKNOWN if known else S.BLK_LIBRARY_NO_LIBRARY
        self.editor.show_message(f"{self.editor.last_message} {text.format(name=device)}")

    def _subsystem(self) -> None:
        key = self.key()
        sub = None if key is None else self.diagram.subsystem(name_of(key))
        if key is None or sub is None or self._filling:
            return
        new = replace(
            sub, parent=self.sub_parent.currentData(), notes=self.sub_notes.text().strip() or None
        )
        if new != sub:
            self._apply_into(
                lambda d: d.update_subsystem(new),
                new.parent if new.parent != sub.parent else None,
                S.BLK_UNDO_EDIT.format(name=sub.name),
                [key],
            )

    def _fold(self, on: bool) -> None:
        key = self.key()
        sub = None if key is None else self.diagram.subsystem(name_of(key))
        if sub is None or self._filling or sub.folded == on:
            return
        if on:
            self.editor.fold([sub.name])
        else:
            self.editor.unfold([sub.name])

    def _interface(self) -> None:
        key = self.key()
        iface = None if key is None else self.diagram.interface(name_of(key))
        if key is None or iface is None or self._filling:
            return
        reqs = self._reqs(self.if_reqs, f"{iface.id}.reqs")
        if reqs is None:
            return
        new = replace(
            iface,
            name=self.if_name.text().strip() or None,
            type=self.if_type.currentData(),
            notes=self.if_notes.text().strip() or None,
            reqs=reqs,
        )
        if new != iface and not self._filling:
            self.editor.rename_interface(iface, new, [key])
            now = self.diagram.interface(iface.id)
            if now is not None and now.type == new.type != iface.type:
                types = self.diagram.types
                old, typ = types.interface_type(iface.type), types.interface_type(new.type)
                self._say_type(iface.id, type_text(old), type_text(typ))
            self._note_unknown(iface.reqs, reqs, iface.id)

    def _link_id(self) -> None:
        """The ID of the link changed (REC-09): the diagram and, when the person says so, the
        sidecars that name the old id (`BlockEditor.set_link_id`)."""
        key = self.key()
        iface = None if key is None else self.diagram.interface(name_of(key))
        if key is None or iface is None or self._filling:
            return
        new = self.if_id.text().strip()
        if new != iface.id:
            self.editor.set_link_id(iface.id, new)

    def _redundant(self) -> None:
        """Redundant with changed (R72): the link is paired with the chosen link only (its other
        pairs go), or with none. One undo step."""
        key = self.key()
        iface = None if key is None else self.diagram.interface(name_of(key))
        if key is None or iface is None or self._filling:
            return
        chosen = self.if_redundant.currentData() or None
        now = self.diagram.redundant_partners(iface.id)
        if (chosen is None and not now) or (chosen is not None and now == (chosen,)):
            return

        def edit(d: Diagram) -> Diagram:
            d = d.unmark_redundant(iface.id)
            return d if chosen is None else d.mark_redundant(iface.id, chosen)

        text = (
            S.BLK_UNDO_UNPAIR.format(ids=iface.id)
            if chosen is None
            else S.BLK_UNDO_REDUNDANT.format(a=iface.id, b=chosen)
        )
        self._apply(edit, text, [key])

    def _field(self, kind: str, name: str, value: FieldValue | None) -> None:
        """One own field of the selected block or link changed (R48): one undo step."""
        key = self.key()
        if key is None or self._filling:
            return
        d = self.diagram
        if kind == "block":
            block = d.block(name_of(key))
            if block is None or with_field(block.fields, name, value) == block.fields:
                return
            new_block = replace(block, fields=with_field(block.fields, name, value))
            self._apply(
                lambda d: d.update_block(new_block), S.BLK_UNDO_EDIT.format(name=block.name), [key]
            )
            return
        iface = d.interface(name_of(key))
        if iface is None or with_field(iface.fields, name, value) == iface.fields:
            return
        new_iface = replace(iface, fields=with_field(iface.fields, name, value))
        self._apply(
            lambda d: d.update_interface(new_iface), S.BLK_UNDO_EDIT.format(name=iface.id), [key]
        )

    def _refused(self, reason: str) -> None:
        """A typed value that cannot be used: the status bar says why; the typed text stays in
        its field, marked, so that nobody takes the old value for the new one (HF3-07)."""
        self.refusal = reason
        self.editor.show_message(reason)

    def _say_type(self, name: str, old: str, new: str) -> None:
        """A type changed in the Properties: the status bar names the change (HF6-09)."""
        self.editor.show_message(S.BLK_TYPE_CHANGED.format(name=name, old=old, new=new))

    def _note_unknown(self, before: tuple[str, ...], after: tuple[str, ...], name: str) -> None:
        """Say at once when an ID just typed is not in `config/requirements.csv` (HF5-22),
        not only in the Check; any other saved change of the IDs says what was saved, so that
        the warning about a typo does not stay after its correction (HF6-18)."""
        if after == before or self._reqs_now() != after:  # unchanged, or not saved
            return
        added = [r for r in after if r not in before]
        text = unknown_reqs_text(added, self.editor.known_requirements()) if added else None
        if text is None:
            ids = ", ".join(after)
            text = S.BLK_REQS_SAVED.format(name=name, ids=ids) if ids else None
            text = text or S.BLK_REQS_CLEARED.format(name=name)
        self.editor.show_message(text)

    def _reqs_now(self) -> tuple[str, ...]:
        """The requirement IDs of the selected block or link as the diagram holds them now."""
        key = self.key()
        if key is None:
            return ()
        item = self.diagram.block(name_of(key)) or self.diagram.interface(name_of(key))
        return item.reqs if item is not None else ()

    def _reqs(self, field: QLineEdit, path: str) -> tuple[str, ...] | None:
        """The requirement IDs typed in `field`; None when they are refused (the status bar
        tells why, and the field shows the IDs of the diagram again)."""
        try:
            return reqs_from_text(path, field.text())
        except BlocksError as exc:
            self.editor.show_message(S.BLK_REFUSED.format(error=exc))
            self.fill()
            return None

    def _swap(self) -> None:
        key = self.key()
        iface = None if key is None else self.diagram.interface(name_of(key))
        if key is None or iface is None:
            return
        new = replace(
            iface, from_block=iface.to_block, to_block=iface.from_block, route=iface.route[::-1]
        )
        if self._filling:
            return
        what = S.BLK_UNDO_EDIT.format(name=iface.id)
        if self.editor.apply(lambda d: d.update_interface(new), what, [key]):
            # the direction is saved at once: the status bar says so (HF9-11)
            done = S.BLK_SWAPPED.format(name=iface.id, a=new.from_block, b=new.to_block)
            self.editor.show_message(done)

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Types of the project (Diagram > Types of the project… on the System tab, Design > Types of the
project… of the Workbench): the block types, models, interface types, harness kinds, pin
terminations and pigtail colour codes of a project (a code: its colours by pin, pin 1 first, and
its source; roadmap R94).

The shipped names are defaults, not a closed list: a person adds new ones, changes the text, the
colour, whether the blocks of a type have models, whether a termination is crimped, and hides a
shipped one that the project does not use. **Rename** changes the name everywhere in the project
(`hds.types_edit`): `config/types.json`, the block diagram, the `harness.kind` and the pin
`termination` values of each sidecar and the kind folder `config/kinds/<KIND>/`; onto a name
that is already there, the two become one. **Remove** takes a name out (a shipped one is
hidden); a name that a file still uses needs the name that takes its place. **Fields…** edits
the own fields of a block type or interface type (roadmap R48, `hds.gui.block_fields`); with
*Harness kinds* chosen, the own fields of the harnesses (roadmap R74,
`hds.gui.harness_fields`). An interface type lists the lines that its links must carry (roadmap
R71), in its form and in the column *Lines*. *New solder joints start with* sets the joint name
prefix (`joint_prefix`, R104 TPL-21: SJ names the next joints SJ1, SJ2, …) and the splice name
prefix (`splice_prefix`, R111). A harness kind has the tick *Takes a box connector alone*
(`alone_on_box`, roadmap R141) and the column *Box connector alone*: two harnesses of a ticked
kind on one box connector give the warning `box-connector-shared`. Each change shows what
it will write and asks first: the files are shared by the whole project."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import (
    QCloseEvent,
    QColor,
    QIcon,
    QPainter,
    QPen,
    QPixmap,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QCompleter,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds import types_edit
from hds.block_icons import (
    ICONS_DIR,
    SHIPPED_PICTURES,
    PictureError,
    check_icon,
    load_picture,
    picture_text,
    read_svg,
    team_pictures,
)
from hds.gui import strings as S
from hds.gui.a11y import TypedCount, name_controls, refill_rows, wrapped_tip
from hds.gui.block_fields import FieldsDialog
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    OutcomeLabel,
    _button_row,
    ask_typed,
    fit_placeholders,
)
from hds.gui.harness_fields import HarnessFieldsDialog
from hds.gui.icons import swatch_icon
from hds.gui.theme import current_theme, mark
from hds.gui.theme.vision import LOOK_ALIKE, is_hex, red_green_distance
from hds.vocabulary import (
    COLOUR_PATTERN,
    FIELD_SECTIONS,
    MAX_WIDTH,
    SECTIONS,
    SHIELDS,
    BlockType,
    ColourCode,
    InterfaceType,
    Item,
    Named,
    Termination,
    Types,
    TypesError,
    automatic_dashes,
    check_name,
    colours_from_text,
    fallback_block,
    fallback_interface,
    item,
    lines_from_text,
    load_types,
    put,
    read_category,
    with_alone_on_box,
    with_joint_prefix,
    with_splice_prefix,
)

COLUMNS = S.TYPES_COLUMNS
LIST_COLUMNS = (2, 6)  # the columns that hold lists (Lines, Pins, Fields): cut at LIST_CHARS
LIST_CHARS = 22  # average characters
FIELDS_CHARS = 40  # average characters of Fields that the window widens for (VIS7-09)
COLOUR_COLUMN = 3  # the column of the colour (hidden for a section without colours, VIS7-09)
LEAST_ROWS = 3  # the rows the window made small keeps in sight (VIS5-13)
FRAME_ROOM = 40  # px of the screen height kept for the title bar of the window


def _shield_choice(line: InterfaceType | None) -> QComboBox:
    """The choice of the shield that a link of an interface type must have (R145), first *Not
    checked*, set to the shield of `line`."""
    shield = line.shield if line is not None else None
    box = QComboBox()
    box.setToolTip(S.TYPES_SHIELD_TIP)
    box.addItem(S.TYPES_SHIELD_NONE, None)
    for value in SHIELDS:
        box.addItem(S.TYPES_SHIELD_WORDS[value], value)
    if shield:
        box.setCurrentIndex(box.findData(shield))
    return box


def _category_field(line: InterfaceType | None, kept: Sequence[str]) -> QLineEdit:
    """The category of the links of an interface type (D5), a name of config/segregation.json;
    empty: not said. `kept`: the categories that the file keeps apart, offered as the person
    types (PRW-14)."""
    field = QLineEdit((line.category if line is not None else None) or "")
    field.setPlaceholderText(S.TYPES_CATEGORY_PLACEHOLDER)
    field.setToolTip(S.TYPES_CATEGORY_TIP)
    if kept:
        completer = QCompleter(list(kept), field)
        completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        # filtered: the list closes when no category starts with the letters typed, so that a
        # screen reader does not say the whole list again at each letter of a word that is
        # none of them (A11Y4-08); the list has a name of its own, not that of the program
        completer.setCompletionMode(QCompleter.CompletionMode.PopupCompletion)
        popup = completer.popup()
        if popup is not None:
            popup.setAccessibleName(S.TYPES_CATEGORY_LIST)
        field.setCompleter(completer)
        field.setPlaceholderText(S.TYPES_CATEGORY_KEPT.format(names=", ".join(kept)))
    return field


def _line_cell(x: InterfaceType) -> str:
    """The cell of an interface type in the column Category, lines, shield: the category first,
    so that a long list of lines cut at the end of the cell does not hide it (PRW-22)."""
    parts = [S.TYPES_CATEGORY_CELL.format(name=x.category)] if x.category else []
    if x.lines:
        parts.append(", ".join(x.lines))
    if x.shield:
        parts.append(S.TYPES_SHIELD_CELL[x.shield])
    return "; ".join(parts)


def _plain(v: float) -> str:
    """A number as a person types it: 2, not 2.0."""
    return f"{v:g}"


def _dashes_text(line: InterfaceType | None) -> str:
    """The Dashes field of an interface type: empty for its automatic pattern (no `dashes` key),
    the word solid for a solid line, else the lengths (REC-18)."""
    if line is None or line.dashes == automatic_dashes(line.key):
        return ""
    if not line.dashes:
        return S.TYPES_DASHES_SOLID
    return " ".join(_plain(d) for d in line.dashes)


def items_of(types: Types, section: str) -> tuple[Item, ...]:
    """The entries of a section as the dialog lists them (harness kinds: every kind)."""
    if section == "block_types":
        return types.block_types
    if section == "interface_types":
        return types.interface_types
    if section == "models":
        return types.models
    if section == "terminations":
        return types.terminations
    if section == "colour_codes":
        return types.colour_codes
    return types.harness_kinds


def colour_of(x: Item) -> str:
    if isinstance(x, BlockType):
        return x.fill
    if isinstance(x, InterfaceType):
        return x.colour
    return ""


def picture_icon(fill: str, stroke: str, icon: str, config_dir: Path | None) -> QIcon:
    """The icon of a block type with the picture `icon` (a swatch alone when it has none or the
    picture cannot be used)."""
    if icon:
        try:
            pic = load_picture(icon, config_dir)
        except PictureError:
            return swatch_icon(fill, stroke)
        return swatch_icon(fill, stroke, pic.strokes, pic.filled)
    return swatch_icon(fill, stroke)


class EntryDialog(QDialog):
    """Add or edit one entry: its name (only when it is new), text, colour, picture (a block
    type), models (a block type), crimped (a pin termination), alone on a box connector (a
    harness kind, `alone`: its value now; R141), hidden. `pictures`: the SVG files chosen with
    *Add an SVG file…* (file name -> bytes), which the change copies into `config/icons/`."""

    def __init__(
        self,
        section: str,
        entry: Item | None,
        parent: QWidget | None = None,
        config_dir: Path | None = None,
        others: Sequence[InterfaceType] = (),
        alone: bool = False,
    ) -> None:
        super().__init__(parent)
        self.config_dir = config_dir
        # the other interface types, for the look-alike note (A11Y-18)
        self.others = [o for o in others if entry is None or o.key != entry.key]
        self.pictures: dict[str, bytes] = {}
        self.setWindowTitle(
            S.TYPES_ADD_TITLE if entry is None else S.TYPES_EDIT_TITLE.format(key=entry.key)
        )
        self.section = section
        form = QFormLayout(self)
        self.key = QLineEdit(entry.key if entry is not None else "")
        self.key.setEnabled(entry is None)  # a new name goes through Rename
        form.addRow(S.TYPES_KEY, self.key)
        self.text = QLineEdit(entry.name if entry is not None else "")
        self.text.setPlaceholderText(S.TYPES_TEXT_PLACEHOLDER)
        form.addRow(S.TYPES_TEXT, self.text)
        self.models = QCheckBox(S.TYPES_HAS_MODELS)
        self.models.setChecked(isinstance(entry, BlockType) and entry.models)
        if section == "block_types":
            form.addRow("", self.models)
        self.crimped = QCheckBox(S.TYPES_CRIMPED)
        self.crimped.setChecked(not isinstance(entry, Termination) or entry.crimped)
        if section == "terminations":
            form.addRow("", self.crimped)
        self.alone = QCheckBox(S.TYPES_ALONE)
        self.alone.setToolTip(S.TYPES_ALONE_TIP)
        self.alone.setChecked(alone)
        if section == "harness_kinds":
            form.addRow("", self.alone)
        self.colour = QLineEdit(colour_of(entry) if entry is not None else "")
        self.colour.setPlaceholderText(S.TYPES_COLOUR_PLACEHOLDER)
        if section in ("block_types", "interface_types"):
            form.addRow(S.TYPES_COLOUR, self.colour)
        # the border of a block, the width and dashes of a line (G2: every key of types.json)
        self.border = QLineEdit(entry.stroke if isinstance(entry, BlockType) else "")
        self.border.setPlaceholderText(S.TYPES_BORDER_PLACEHOLDER)
        if section == "block_types":
            form.addRow(S.TYPES_BORDER, self.border)
        line = entry if isinstance(entry, InterfaceType) else None
        self.width_field = QLineEdit(_plain(line.width) if line is not None else "")
        self.width_field.setPlaceholderText(S.TYPES_WIDTH_PLACEHOLDER)
        self.dashes_field = QLineEdit(_dashes_text(line))
        self.dashes_field.setPlaceholderText(S.TYPES_DASHES_PLACEHOLDER)
        # the lines that a link of the type must carry (R71), names with commas between them
        self.lines_field = QLineEdit(", ".join(line.lines) if line else "")
        self.lines_field.setPlaceholderText(S.TYPES_LINES_PLACEHOLDER)
        self.lines_field.setToolTip(S.TYPES_LINES_TIP)
        self.shield_field = _shield_choice(line)
        # the category of its links (D5), a name of config/segregation.json
        self._category_row(line, config_dir)
        # the line as the diagram draws it, and a note when it would look like another type
        # for a colour blind reader (A11Y-18)
        self.preview = QLabel()
        self.preview.setAccessibleName(S.TYPES_PREVIEW)
        self.look_alike = QLabel()
        self.look_alike.setWordWrap(True)
        self.look_alike.hide()
        if section == "interface_types":
            form.addRow(S.TYPES_WIDTH, self.width_field)
            form.addRow(S.TYPES_DASHES, self.dashes_field)
            form.addRow(S.TYPES_LINES, self.lines_field)
            form.addRow(S.TYPES_SHIELD, self.shield_field)
            form.addRow(S.TYPES_CATEGORY, self.category_field)
            form.addRow("", self.category_note)
            self._show_category_note(self.category_field.text())
            form.addRow(S.TYPES_PREVIEW, self.preview)
            form.addRow("", self.look_alike)
            for field in (self.colour, self.width_field, self.dashes_field, self.key):
                field.textChanged.connect(lambda _t: self.show_line())
            self.show_line()
        # the colours by pin and the source of a pigtail colour code (R94)
        code = entry if isinstance(entry, ColourCode) else None
        self.code_colours = QLineEdit(" ".join(code.colours) if code else "")
        self.code_colours.setPlaceholderText(S.TYPES_CODE_COLOURS_PLACEHOLDER)
        self.code_colours.setToolTip(S.TYPES_CODE_COLOURS_TIP)
        self.code_source = QLineEdit(code.source if code else "")
        self.code_source.setPlaceholderText(S.TYPES_CODE_SOURCE_PLACEHOLDER)
        if section == "colour_codes":
            form.addRow(S.TYPES_CODE_COLOURS, self.code_colours)
            form.addRow(S.TYPES_CODE_SOURCE, self.code_source)
        self.picture = QComboBox()
        self.picture.setToolTip(S.TYPES_PICTURE_TIP)
        side = current_theme().space(24)  # the pictures must be readable in the list
        self.picture.setIconSize(QSize(side, side))
        self.picture_note = QLabel()
        self.picture_note.setWordWrap(True)
        self.picture_note.hide()
        if section == "block_types":
            self.fill_pictures(entry.icon if isinstance(entry, BlockType) else "")
            self.picture.activated.connect(lambda _i: self.picture_chosen())
            form.addRow(S.TYPES_PICTURE, self.picture)
            form.addRow("", self.picture_note)
        self.hidden = QCheckBox(S.TYPES_HIDDEN)
        self.hidden.setChecked(bool(entry is not None and entry.hidden))
        form.addRow("", self.hidden)
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)
        fit_placeholders(self)
        name_controls(self)

    # ---- the line of an interface type (A11Y-18) ---------------------------------------------
    def _typed_line(self) -> tuple[str, float, tuple[float, ...]] | None:
        """The colour, width and dashes as typed (None while one of them is not readable)."""
        colour = self.colour.text().strip()
        if not is_hex(colour):
            return None
        try:
            return colour, self.line_width(2.0), self.line_dashes()
        except TypesError:
            return None

    def _category_row(self, line: InterfaceType | None, config_dir: Path | None) -> None:
        """The Category field, which offers the categories that config/segregation.json keeps
        apart, and the note under it (PRW-14)."""
        from hds.proposal import kept_categories

        kept, _why = kept_categories(config_dir)
        self.category_field = _category_field(line, kept or ())
        self.category_note = QLabel()
        self.category_note.setWordWrap(True)
        self.category_note.setObjectName("types_category_note")
        # the note is said once the person stops typing, and at once when they leave the
        # field: as a description only it was not heard while it mattered (A11Y4-07)
        self.category_said = TypedCount(self.category_field)
        self.category_field.editingFinished.connect(self.category_said.flush)
        self.category_field.textChanged.connect(self._show_category_note)

    def _show_category_note(self, category: str) -> None:
        """Under the Category field: why Propose harnesses may put the links of the type with any
        link (a category that config/segregation.json does not keep apart, a typo such as
        `sgnal`; PRW-14)."""
        from hds.proposal import category_note

        note = category_note(self.config_dir, category)
        changed = note != self.category_note.text()
        self.category_note.setText(note)
        self.category_note.setVisible(bool(note))
        self.category_field.setAccessibleDescription(note)  # read when the field gets focus
        if changed and self.category_field.hasFocus():
            self.category_said.later(note)  # an empty note: nothing waits to be said
        if note:
            self._room_for_notes()

    def _room_for_notes(self) -> None:
        """Grow the window when a note under a field needs more lines than it has: the last
        line of the Category note ("these links with any link.") was cut (VIS9-03)."""
        layout = self.layout()
        if layout is None or not self.isVisible():
            return
        layout.activate()
        need = (
            layout.totalHeightForWidth(self.width())
            if layout.hasHeightForWidth()
            else layout.totalSizeHint().height()
        )
        if need > self.height():
            self.resize(self.width(), need)

    def show_line(self) -> None:
        """Draw the typed line, and name the types that it would look like: the same dashes and
        a colour that a red-green colour blind eye can hardly tell apart."""
        typed = self._typed_line()
        theme = current_theme()
        side = theme.space(24)
        pic = QPixmap(side * 6, side)
        # on the background of the dialog: a lighter rectangle in the dark theme read as a
        # field (VIS5-05)
        pic.fill(Qt.GlobalColor.transparent)
        if typed is not None:
            colour, width, dashes = typed
            painter = QPainter(pic)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            pen = QPen(QColor(colour), width)
            if dashes:
                pen.setDashPattern([d / width for d in dashes] * (2 if len(dashes) % 2 else 1))
            painter.setPen(pen)
            painter.drawLine(theme.space(4), side // 2, pic.width() - theme.space(4), side // 2)
            painter.end()
        self.preview.setPixmap(pic)
        alike = self.look_alikes()
        text = S.TYPES_LOOK_ALIKE.format(types=", ".join(alike)) if alike else ""
        if text == self.look_alike.text() and self.look_alike.isHidden() != bool(alike):
            return
        self.look_alike.setText(text)
        self.look_alike.setVisible(bool(alike))
        self._fit_note()

    def _fit_note(self) -> None:
        """As high as the form needs with or without the look-alike note: the note was cut
        after two lines ("… Give it") and pushed OK and Cancel out of their box (VIS5-05)."""
        layout = self.layout()
        if layout is None or not self.isVisible():
            return  # the first show makes the window as big as its content
        layout.activate()
        need = layout.totalHeightForWidth(self.width())
        if need <= 0:
            need = layout.totalSizeHint().height()
        least = layout.totalMinimumSize().height()
        self.resize(self.width(), max(need, least))

    def look_alikes(self) -> list[str]:
        """The other interface types with the same dashes whose colour comes closer than
        `LOOK_ALIKE` (CIEDE2000) for a protan or deutan eye."""
        typed = self._typed_line()
        if typed is None:
            return []
        colour, _width, dashes = typed
        return [
            o.name or o.key
            for o in self.others
            if tuple(o.dashes) == dashes
            and is_hex(o.colour)
            and red_green_distance(colour, o.colour) < LOOK_ALIKE
        ]

    # ---- the picture of a block type (R36) ---------------------------------------------------
    ADD = "\x00add"  # the data of the entry "Add an SVG file…"

    def exec(self) -> int:
        """Modal to the main window only: the manual (F1, a window of its own) can still be
        scrolled and searched while this window asks (HF5-16)."""
        self.setWindowModality(Qt.WindowModality.WindowModal)
        return super().exec()

    def fill_pictures(self, now: str) -> None:
        """No picture, the shipped pictures, the team pictures of config/icons/ and the files
        chosen here, then Add an SVG file…; `now` is chosen (a picture that the list lacks, as a
        missing team file, is shown too, marked)."""
        c = self.picture
        c.clear()
        tokens = current_theme().tokens  # the pictures alone, in the colours of the theme
        fill, stroke = tokens["bg.surface"], tokens["text.primary"]
        c.addItem(S.TYPES_PICTURE_NONE, "")
        for key in SHIPPED_PICTURES:
            c.addItem(picture_icon(fill, stroke, key, None), picture_text(key), key)
        team = list(dict.fromkeys([*team_pictures(self.config_dir), *self.pictures]))
        if now and now not in SHIPPED_PICTURES and now not in team:
            team.append(now)
        for name in team:
            if name in self.pictures:
                pic = read_svg(self.pictures[name], name)
                c.addItem(swatch_icon(fill, stroke, pic.strokes), S.TYPES_PICTURE_TEAM.format(
                    name=name), name)  # fmt: skip
                continue
            try:
                load_picture(name, self.config_dir)
                c.addItem(picture_icon(fill, stroke, name, self.config_dir),
                          S.TYPES_PICTURE_TEAM.format(name=name), name)  # fmt: skip
            except PictureError:
                c.addItem(S.TYPES_PICTURE_BROKEN.format(name=name), name)
        c.addItem(S.TYPES_PICTURE_ADD, self.ADD)
        c.setCurrentIndex(max(0, c.findData(now)))
        self._now = str(c.currentData())

    def ask_svg_file(self) -> str | None:
        """The SVG file the person chooses (None: cancelled). Tests replace this."""
        path, _ = QFileDialog.getOpenFileName(
            self, S.TYPES_PICTURE_FILE_TITLE, "", S.TYPES_PICTURE_FILTER
        )
        return path or None

    def picture_chosen(self) -> None:
        """A choice of the Picture box: Add an SVG file… asks for the file and checks it at
        once; a refused file says why and the choice before stays."""
        if self.picture.currentData() != self.ADD:
            self._now = str(self.picture.currentData())
            self.picture_note.hide()
            return
        self.picture_note.hide()
        path = self.ask_svg_file()
        if path is not None:
            name = Path(path).name
            try:
                data = Path(path).read_bytes()
                bad = check_icon(name)
                if bad is not None:
                    raise PictureError(bad.rstrip("."))
                read_svg(data, name)
                there = Path(self.config_dir) / ICONS_DIR / name if self.config_dir else None
                if there is not None and there.is_file() and there.read_bytes() != data:
                    self.picture_note.setText(S.TYPES_PICTURE_THERE.format(name=name))
                    self.picture_note.show()
                else:
                    if there is None or not there.is_file():
                        self.pictures[name] = data
                    self.fill_pictures(name)
                    return
            except (PictureError, OSError) as exc:
                self.picture_note.setText(S.TYPES_PICTURE_REFUSED.format(name=name, error=exc))
                self.picture_note.show()
        self.picture.setCurrentIndex(max(0, self.picture.findData(self._now)))

    def chosen_picture(self) -> str:
        data = self.picture.currentData()
        return "" if data in (None, self.ADD) else str(data)

    def line_width(self, now: float) -> float:
        """The typed line width (`now` when the field is empty). Raises `TypesError`."""
        text = self.width_field.text().strip()
        if not text:
            return now
        try:
            width = float(text)
        except ValueError:
            raise TypesError(S.TYPES_BAD_WIDTH) from None
        if not 0 < width <= MAX_WIDTH:
            raise TypesError(S.TYPES_BAD_WIDTH)
        return width

    def line_dashes(self) -> tuple[float, ...]:
        """The typed dash pattern: empty is the automatic one of the type (its shipped pattern,
        else one of its own: nothing is written, REC-18), the word solid a solid line. Raises
        `TypesError`."""
        text = self.dashes_field.text().strip()
        if not text:
            return automatic_dashes(self.key.text().strip())
        if text.casefold() == S.TYPES_DASHES_SOLID:
            return ()
        try:
            dashes = tuple(float(t) for t in text.replace(",", " ").split())
        except ValueError:
            raise TypesError(S.TYPES_BAD_DASHES) from None
        if not all(0 < d <= 50 for d in dashes):
            raise TypesError(S.TYPES_BAD_DASHES)
        return dashes

    def entry(self, old: Item | None) -> Item:
        """The entry the fields give (`old`: the entry that is edited). Raises `TypesError`."""
        kind = self.section in ("models", "harness_kinds")
        key = check_name(S.TYPES_KEY, self.key.text().strip(), kind=kind)
        text = self.text.text().strip() or key
        colour = self.colour.text().strip().lower()
        if colour and not re.fullmatch(COLOUR_PATTERN, colour):
            raise TypesError(S.TYPES_BAD_COLOUR)
        hidden = self.hidden.isChecked()
        if self.section == "block_types":
            border = self.border.text().strip().lower()
            if border and not re.fullmatch(COLOUR_PATTERN, border):
                raise TypesError(S.TYPES_BAD_COLOUR)
            base = old if isinstance(old, BlockType) else fallback_block(key, known=True)
            new_name = base.new_name if base.shipped else text[:1].upper() + text[1:]
            return replace(
                base,
                key=key,
                name=text,
                models=self.models.isChecked(),
                fill=colour or base.fill,
                stroke=border or base.stroke,
                icon=self.chosen_picture(),
                new_name=new_name,
                hidden=hidden,
                known=True,
            )
        if self.section == "interface_types":
            line = old if isinstance(old, InterfaceType) else fallback_interface(key, known=True)
            return replace(
                line,
                key=key,
                name=text,
                colour=colour or line.colour,
                width=self.line_width(line.width),
                dashes=self.line_dashes(),
                lines=lines_from_text(self.lines_field.text()),
                shield=self.shield_field.currentData(),
                category=read_category(S.TYPES_CATEGORY, self.category_field.text()),
                hidden=hidden,
                known=True,
            )
        if self.section == "terminations":
            t = old if isinstance(old, Termination) else Termination(key, key)
            return replace(t, key=key, name=text, crimped=self.crimped.isChecked(), hidden=hidden)
        if self.section == "colour_codes":
            c = old if isinstance(old, ColourCode) else ColourCode(key, key)
            source = self.code_source.text().strip()
            return replace(
                c,
                key=key,
                name=text,
                colours=colours_from_text(self.code_colours.text()),
                source=source,
                hidden=hidden,
            )
        named = old if isinstance(old, Named) else Named(key, key)
        if self.section == "harness_kinds":  # the tick (R141); `with_alone_on_box` writes it
            named = replace(named, alone_on_box=self.alone.isChecked())
        return replace(named, key=key, name=text, hidden=hidden)


class TypesDialog(Dialog):
    """The types of the project folder `folder` with its config folder `config_dir` (see the
    module). `changed` is emitted after each change that was written."""

    changed = Signal()

    def __init__(self, folder: Path, config_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(S.TYPES_TITLE, parent)
        self.folder = Path(folder)
        self.config_dir = Path(config_dir)
        self.safe_plan = False  # the change asked now only adds or changes values (HF10-12)
        # the one header (VIS10-04): one sentence, the rest behind How this works (F1)
        self.add_header(S.TYPES_NOTE, S.TYPES_MORE.format(config=self.config_dir))
        # the joint and the splice name prefixes (R104 TPL-21, R111): fields of the file, not
        # sections; in a box of their own above the sections, so that they do not read as rows
        # of the table of the chosen section (the joint prefix showed under Block types: VIS4-19)
        grid = QGridLayout()
        grid.setColumnStretch(3, 1)
        self.joint_prefix, self.joint_prefix_button = self._prefix_row(
            grid, 0, S.TYPES_JOINT_PREFIX, S.TYPES_JOINT_PREFIX_TIP, self.set_joint_prefix
        )
        self.splice_prefix, self.splice_prefix_button = self._prefix_row(
            grid, 1, S.TYPES_SPLICE_PREFIX, S.TYPES_SPLICE_PREFIX_TIP, self.set_splice_prefix
        )
        self.harness_box = QGroupBox(S.TYPES_HARNESS_BOX)
        self.harness_box.setLayout(grid)
        self.box.addWidget(self.harness_box)
        self.section = QComboBox()
        for key in SECTIONS:
            self.section.addItem(S.TYPES_SECTIONS[key], key)
        self.section.setAccessibleName(S.TYPES_SECTION)
        self.box.addWidget(self.section)
        self.table = QTableWidget(0, len(COLUMNS))
        self.table.setHorizontalHeaderLabels(list(COLUMNS))
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAccessibleName(S.TYPES_TABLE)
        self.table.verticalHeader().setVisible(False)
        # the last column (Fields) takes the rest of the window (VIS-14); Name and Text keep the
        # width of their contents and long lists are cut at the right with the full text as a
        # tip, so that a long Lines list no longer squeezes Text to three letters (VIS2-09)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setWordWrap(False)
        self.box.addWidget(self.table, 1)
        # empty, it keeps no room: the table reaches down to the buttons (VIS5-13)
        self.outcome = OutcomeLabel()
        self.box.addWidget(self.outcome)
        self.add_button = QPushButton(S.TYPES_ADD)
        mark(self.add_button, "primary")  # the one main action of the window (VIS10-05)
        self.edit_button = QPushButton(S.TYPES_EDIT)
        self.rename_button = QPushButton(S.TYPES_RENAME)
        self.remove_button = QPushButton(S.TYPES_REMOVE)
        self.fields_button = QPushButton(S.TYPES_FIELDS)
        self.fields_button.setToolTip(S.TYPES_FIELDS_TIP)
        close = QPushButton(S.CLOSE)
        self.add_button.clicked.connect(lambda: self.add())
        self.edit_button.clicked.connect(lambda: self.edit())
        self.rename_button.clicked.connect(lambda: self.rename())
        self.remove_button.clicked.connect(lambda: self.remove())
        self.fields_button.clicked.connect(lambda: self.show_fields())
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(
                self.add_button,
                self.edit_button,
                self.rename_button,
                self.remove_button,
                self.fields_button,
                close,
            )
        )
        self.fields_dialog: FieldsDialog | HarnessFieldsDialog | None = None
        self.section.currentIndexChanged.connect(lambda _i: self.fill())
        self.table.doubleClicked.connect(lambda _i: self.edit())
        self.types = Types()
        self.new_pictures: dict[str, bytes] = {}  # the SVG files of the last form (R36)
        self._prefix_shown: dict[int, str] = {}  # the file value each prefix field showed
        self.reload()
        self._keep_rows_in_sight()
        self.resize(720, 460)
        name_controls(self)

    def _keep_rows_in_sight(self) -> None:
        """The table is never lower than its header and `LEAST_ROWS` rows, so that the window
        made small keeps three rows in sight (VIS5-13: less than one row, and blank room above
        the buttons)."""
        t = self.table
        row = t.verticalHeader().defaultSectionSize()
        least = t.horizontalHeader().sizeHint().height() + LEAST_ROWS * row + 2 * t.frameWidth()
        t.setMinimumHeight(least)

    def _fit_minimum(self) -> None:
        """The smallest height of the window for its width: the wrapped note, the prefix rows,
        the table with its `LEAST_ROWS` rows and the buttons all fit; made small (560 x 420) the
        buttons lay over the table rows and the prefix rows over each other (VIS6-10). Never
        higher than the screen."""
        layout = self.layout()
        if layout is None:
            return
        width = self.width() if self.isVisible() else max(self.width(), self.sizeHint().width())
        need = layout.totalMinimumHeightForWidth(width)
        screen = self.screen()
        if screen is not None:
            need = min(need, screen.availableGeometry().height() - FRAME_ROOM)
        if need > 0 and need != self.minimumHeight():
            self.setMinimumHeight(need)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        self._fit_minimum()
        self._fit_columns()

    def _fit_columns(self) -> None:
        """Wider, up to the screen, when the shown columns of the section do not fit the table:
        in Harness kinds the Fields column stood cut at the right edge above a scroll bar
        (VIS7-09). The window never gets narrower here."""
        t = self.table
        if not self.isVisible():
            return
        last = t.columnCount() - 1  # Fields: stretched over the room left
        most = t.fontMetrics().averageCharWidth() * FIELDS_CHARS  # a longer list is cut (tip)
        need = sum(t.columnWidth(c) for c in range(last) if not t.isColumnHidden(c))
        need += min(
            max(t.sizeHintForColumn(last), t.horizontalHeader().sectionSizeHint(last)), most
        )
        bar = t.verticalScrollBar()
        room = t.width() - 2 * t.frameWidth() - (bar.width() if bar.isVisible() else 0)
        need += 2  # the grid line and the rounding of the stretched column: no 1 px scroll bar
        if need <= room:
            return
        width = self.width() + need - room
        screen = self.screen()
        if screen is not None:
            width = min(width, int(screen.availableGeometry().width() * 0.9))
        if width > self.width():
            self.resize(width, self.height())

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():  # the note wraps anew
            self._fit_minimum()

    # ---- showing -----------------------------------------------------------------------------
    def current_section(self) -> str:
        return str(self.section.currentData())

    def follow_project(self, folder: Path, config_dir: Path) -> bool:
        """Show the types of the project folder `folder` (config folder `config_dir`): the
        open harness was saved into it, or opened from it, while the window was open, and a
        change wrote into the old project (V645-R-02). A prefix typed and not set yet keeps the
        window on its project (HF7-07), and the window says so. True when it follows."""
        if Path(folder) == self.folder and Path(config_dir) == self.config_dir:
            return True
        if self.typed_prefixes():
            self.outcome.setText(S.TYPES_OTHER_PROJECT.format(project=folder, folder=self.folder))
            return False
        self.folder, self.config_dir = Path(folder), Path(config_dir)
        if self.header is not None and self.header.help is not None:
            wrapped_tip(self.header.help, S.TYPES_MORE.format(config=self.config_dir))
        self.outcome.setText(S.TYPES_PROJECT_CHANGED.format(project=folder))
        self.reload()  # a types.json that cannot be read says so instead
        return True

    def reload(self) -> None:
        """Read the types again. A prefix typed and not set yet stays in its field: another
        change of the window wrote the file and reloads, which put the file value back over it
        (HF6-17)."""
        try:
            self.types = load_types(self.config_dir if self.config_dir.is_dir() else None)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_UNREADABLE.format(error=exc))
        for edit, value in self._prefix_values():
            shown = self._prefix_shown.get(id(edit), edit.text())
            if edit.text() == shown or edit.text().strip() == value:  # nothing typed, or set
                self._show_prefix(edit, value)
        self.fill()

    def _prefix_values(self) -> list[tuple[QLineEdit, str]]:
        """Each prefix field with its value in the file."""
        return [
            (self.joint_prefix, self.types.joint_prefix),
            (self.splice_prefix, self.types.splice_prefix),
        ]

    def _show_prefix(self, edit: QLineEdit, value: str) -> None:
        edit.setText(value)
        self._prefix_shown[id(edit)] = value

    # ---- a prefix typed and not set yet (HF6-17) ---------------------------------------------
    def typed_prefixes(self) -> list[tuple[QLineEdit, Callable[[str | None], bool]]]:
        """The prefix fields whose text differs from the file, with their Set."""
        sets = {id(self.joint_prefix): self.set_joint_prefix}
        sets[id(self.splice_prefix)] = self.set_splice_prefix
        return [
            (edit, sets[id(edit)])
            for edit, value in self._prefix_values()
            if edit.text().strip() != value
        ]

    def ask_typed(self, items: str) -> str:
        """The typed prefixes `items` are not set: "set", "discard" or "cancel" (the tests
        answer here)."""
        return ask_typed(self, S.TYPES_TYPED_TITLE, S.TYPES_TYPED_TEXT.format(items=items))

    def may_close(self) -> bool:
        """True when the window can go: no prefix typed and not set, or the person sets or
        drops it (Esc, Close, the window's X, closing the Workbench), as the Config window asks
        for a typed value."""
        typed = self.typed_prefixes()
        if self.asked or not self.isVisible() or not typed:
            return True
        self.present()
        items = "; ".join(f"{e.accessibleName()} {e.text().strip()!r}" for e, _set in typed)
        answer = self.ask_typed(items)
        if answer == "discard":
            for edit, value in self._prefix_values():
                self._show_prefix(edit, value)
            return True
        return answer == "set" and all(apply(edit.text()) for edit, apply in typed)

    def reject(self) -> None:
        if self.may_close():
            super().reject()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt name)
        if not self.may_close():
            event.ignore()
            return
        super().closeEvent(event)

    def fill(self) -> None:
        section = self.current_section()
        heads = list(COLUMNS)
        if section == "terminations":
            heads[2] = S.TYPES_CRIMPED_COLUMN
        elif section == "interface_types":
            heads[2] = S.TYPES_LINES_COLUMN  # the lines a link must carry (R71)
        elif section == "colour_codes":
            heads[2] = S.TYPES_CODE_COLUMN  # the colours by pin (R94)
        elif section == "harness_kinds":
            heads[2] = S.TYPES_ALONE_COLUMN  # takes a box connector alone (R141)
        self.table.setHorizontalHeaderLabels(heads)
        entries = items_of(self.types, section)
        # cleared first: a screen reader read the cells and row count of the fill before
        # (Qt keeps them in its cache when items are only set over them; A11Y3-03)
        refill_rows(self.table, len(entries))
        for r, x in enumerate(entries):
            models = (S.YES if x.models else S.NO) if isinstance(x, BlockType) else ""
            if isinstance(x, Termination):
                models = S.YES if x.crimped else S.NO
            elif isinstance(x, InterfaceType):
                models = _line_cell(x)
            elif isinstance(x, ColourCode):
                models = S.TYPES_CODE_PINS.format(n=len(x.colours), first=" ".join(x.colours))
            elif section == "harness_kinds":
                models = S.YES if self.types.alone_on_box(x.key) else S.NO
            if isinstance(x, (BlockType, InterfaceType)):
                fields = ", ".join(f.label for f in x.fields)
            elif section == "harness_kinds":  # the own harness fields of the kind (VIS2-10)
                fields = ", ".join(f.label for f in self.types.fields_of_kind(x.key))
            else:
                fields = ""
            cells = (
                x.key,
                x.name,
                models,
                colour_of(x),
                S.YES if x.shipped else "",
                S.YES if x.hidden else "",
                fields,
            )
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if c in LIST_COLUMNS and text:
                    item.setToolTip(text)
                if c == COLOUR_COLUMN and QColor.isValidColorName(text):  # also as a swatch
                    item.setData(Qt.ItemDataRole.DecorationRole, QColor(text))
                if c == 0 and isinstance(x, BlockType):  # its colours and its picture (R36)
                    item.setIcon(picture_icon(x.fill, x.stroke, x.icon, self.config_dir))
                    item.setToolTip(self.picture_tip(x))
                self.table.setItem(r, c, item)
        self._size_columns(section, len(entries))
        self.fields_button.setEnabled(section in (*FIELD_SECTIONS, "harness_kinds"))
        self.fields_button.setToolTip(
            S.TYPES_HARNESS_FIELDS_TIP if section == "harness_kinds" else S.TYPES_FIELDS_TIP
        )
        self._fit_columns()

    def _size_columns(self, section: str, rows: int) -> None:
        """The columns of the section shown: a section whose entries have no colour (the
        harness kinds) shows no Colour column, which stood empty in every row and pushed Fields
        out of view (VIS7-09). The stretched last column is sized to its contents too, then
        takes the room left: it kept the width of the section shown before, and a 1 or 2 px
        scroll bar stood under every section. Lists are cut at LIST_CHARS (their tip holds
        them whole)."""
        t = self.table
        colours = [t.item(r, COLOUR_COLUMN) for r in range(rows)]
        no_colour = rows > 0 and not any(i is not None and i.text() for i in colours)
        t.setColumnHidden(COLOUR_COLUMN, no_colour or section == "harness_kinds")
        header = t.horizontalHeader()
        header.setStretchLastSection(False)
        t.resizeColumnsToContents()
        cap = t.fontMetrics().averageCharWidth() * LIST_CHARS
        for c in LIST_COLUMNS:
            if t.columnWidth(c) > cap:
                t.setColumnWidth(c, cap)
        header.setStretchLastSection(True)

    def picture_tip(self, x: BlockType) -> str:
        """The picture of a block type in words: its name, or why it cannot be used."""
        if not x.icon:
            return f"{S.TYPES_PICTURE}: {S.TYPES_PICTURE_NONE.lower()}"
        try:
            load_picture(x.icon, self.config_dir)
        except PictureError as exc:
            return f"{S.TYPES_PICTURE}: {S.TYPES_PICTURE_REFUSED.format(name=x.icon, error=exc)}"
        return f"{S.TYPES_PICTURE}: {picture_text(x.icon)}"

    def selected(self) -> Item | None:
        row = self.table.currentRow()
        entries = items_of(self.types, self.current_section())
        return entries[row] if 0 <= row < len(entries) else None

    def select(self, key: str) -> None:
        for r, x in enumerate(items_of(self.types, self.current_section())):
            if x.key == key:
                self.table.selectRow(r)
                return

    # ---- asking (tests replace these) ----------------------------------------------------------
    def ask_entry(self, entry: Item | None) -> Item | None:
        """The entry of the form (None: cancelled). Raises `TypesError`."""
        form = EntryDialog(
            self.current_section(),
            entry,
            self,
            self.config_dir,
            others=self.types.interface_types,
            alone=entry is not None and self.types.alone_on_box(entry.key),
        )
        if form.exec() != QDialog.DialogCode.Accepted:
            return None
        got = form.entry(entry)
        self.new_pictures = form.pictures
        return got

    def ask_text(self, title: str, label: str, now: str = "") -> str | None:
        text, ok = QInputDialog.getText(self, title, label, QLineEdit.EchoMode.Normal, now)
        return text.strip() if ok and text.strip() else None

    def ask_replacement(self, key: str, choices: list[str], used: list[str]) -> str | None:
        text, ok = QInputDialog.getItem(
            self,
            S.TYPES_REMOVE_TITLE,
            S.TYPES_REPLACE_WITH.format(key=key, uses="\n".join(used)),
            choices,
            0,
            False,
        )
        return text if ok and text else None

    def confirm(self, lines: list[str]) -> bool:
        """True when the person chooses **Change**. While `safe_plan` is True the plan only adds
        or changes values (Add, Edit, Set prefix), so Enter takes **Change**, as Enter, Enter
        does in the other forms (HF10-12: it picked Cancel, and the change was dropped with one
        small line); a rename or a remove keeps Cancel as the default."""
        safe = self.safe_plan
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.TYPES_CONFIRM_TITLE)
        box.setText(S.TYPES_CONFIRM_TEXT)
        box.setInformativeText("\n".join(lines))
        go = box.addButton(S.TYPES_CONFIRM, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(go if safe else cancel)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    # ---- the changes -------------------------------------------------------------------------
    def _run(self, make: object, select: str | None = None, safe: bool = False) -> bool:
        """Make the plan (`make()`), show it, write it when the person says so (`safe`: the
        plan only adds or changes values, so **Change** is the default button)."""
        try:
            plan = make()  # type: ignore[operator]
        except (types_edit.TypesEditError, TypesError, OSError, ValueError) as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        if plan.empty:
            self.outcome.setText(S.TYPES_NOTHING)
            return False
        lines = list(types_edit.lines_of(plan))
        self.safe_plan = safe
        try:
            go = self.confirm(lines)
        finally:
            self.safe_plan = False
        if not go:
            self.outcome.setText(S.TYPES_CANCELLED)
            return False
        try:
            types_edit.apply(plan)
        except OSError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        self.outcome.setText(S.TYPES_DONE.format(lines="; ".join(lines)))
        self.reload()
        if select is not None:
            self.select(select)
        self.changed.emit()
        return True

    def add(self) -> bool:
        section = self.current_section()
        try:
            new = self.ask_entry(None)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        if new is None:
            return False
        if item(self.types, section, new.key) is not None or (
            section == "harness_kinds" and self.types.kind(new.key) is not None
        ):
            self.outcome.setText(S.TYPES_THERE.format(key=new.key))
            return False
        try:
            types = self._with_alone(put(self.types, section, self._bare(new)), new)
        except TypesError as exc:  # HF6-19: refuses `eqm` beside `EQM`
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        return self._run(self._change(types), new.key, safe=True)

    def _bare(self, new: Item, old: Item | None = None) -> Item:
        """`new` with the `alone_on_box` of `old` (none for a new entry): the tick of a harness
        kind is written by `_with_alone`, which keeps only what differs from the default."""
        if isinstance(new, Named) and self.current_section() == "harness_kinds":
            return replace(new, alone_on_box=old.alone_on_box if isinstance(old, Named) else None)
        return new

    def _with_alone(self, types: Types, new: Item) -> Types:
        """`types` with the tick *Takes a box connector alone* of the harness kind `new` (R141;
        the entry of a kind that is a model without its own kind entry: the model)."""
        if (
            isinstance(new, Named)
            and self.current_section() == "harness_kinds"
            and new.alone_on_box is not None
        ):
            return with_alone_on_box(types, new.key, new.alone_on_box)
        return types

    def set_joint_prefix(self, text: str | None = None) -> bool:
        """**Set prefix**: the first letters of the name of a new solder joint (`joint_prefix`
        of config/types.json, R104 TPL-21), shown and asked first like every change."""
        prefix = (self.joint_prefix.text() if text is None else text).strip()
        try:
            types = with_joint_prefix(self.types, prefix)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        # a cancelled or refused change keeps the typed text, so closing still asks about it;
        # a done Set shows the file value (reload), as a Discard does (HF7-16)
        return self._run(self._change(types), safe=True)

    def set_splice_prefix(self, text: str | None = None) -> bool:
        """**Set prefix** of splices: the first letters of the name of a new splice
        (`splice_prefix` of config/types.json, R111), shown and asked first like every change."""
        prefix = (self.splice_prefix.text() if text is None else text).strip()
        try:
            types = with_splice_prefix(self.types, prefix)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        # a cancelled or refused change keeps the typed text, so closing still asks about it;
        # a done Set shows the file value (reload), as a Discard does (HF7-16)
        return self._run(self._change(types), safe=True)

    def _prefix_row(
        self, grid: QGridLayout, row: int, label: str, tip: str, apply: Callable[[], bool]
    ) -> tuple[QLineEdit, QPushButton]:
        """One row of the box Harness: the label, the prefix field and its Set prefix button
        (Enter in the field sets it too)."""
        edit = QLineEdit()
        edit.setAccessibleName(label)
        edit.setToolTip(tip)
        edit.setMaximumWidth(edit.fontMetrics().averageCharWidth() * 14)
        edit.returnPressed.connect(lambda: apply())
        button = QPushButton(S.TYPES_JOINT_PREFIX_SET)
        button.setAutoDefault(False)
        button.setToolTip(tip)
        button.setAccessibleName(f"{S.TYPES_JOINT_PREFIX_SET}: {label}")
        button.clicked.connect(lambda: apply())
        text = QLabel(label)
        text.setBuddy(edit)
        grid.addWidget(text, row, 0)
        grid.addWidget(edit, row, 1)
        grid.addWidget(button, row, 2)
        return edit, button

    def _change(self, types: Types) -> object:
        """The plan maker of a change to `types`, with the SVG files of the form (R36): only
        the picture that the entry now has is copied."""
        icons = {t.icon for t in types.block_types}
        pictures = {k: v for k, v in self.new_pictures.items() if k in icons}
        self.new_pictures = {}
        return lambda: types_edit.plan_change(self.config_dir, types, pictures)

    def _own_section(self, x: Item) -> str:
        """The section that holds the entry `x` (a kind that is a model: the models)."""
        section = self.current_section()
        if section == "harness_kinds" and item(self.types, "harness_kinds", x.key) is None:
            return "models"
        return section

    def edit(self) -> bool:
        x = self.selected()
        if x is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        section = self._own_section(x)
        try:
            new = self.ask_entry(x)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        if new is None:
            return False
        if section == "models" and isinstance(new, Named) and self.current_section() != "models":
            base = item(self.types, "models", x.key)  # a kind that is a model: its hidden
            assert isinstance(base, Named)
            entry: Item = replace(base, hidden=new.hidden)
        else:
            entry = self._bare(new, item(self.types, section, x.key))
        try:
            types = self._with_alone(put(self.types, section, entry), new)
        except TypesError as exc:
            self.outcome.setText(S.TYPES_REFUSED.format(error=exc))
            return False
        return self._run(self._change(types), new.key, safe=True)

    def rename(self) -> bool:
        x = self.selected()
        if x is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        new = self.ask_text(S.TYPES_RENAME_TITLE, S.TYPES_RENAME_TEXT.format(key=x.key), x.key)
        if new is None or new == x.key:
            return False
        section = self._own_section(x)
        return self._run(
            lambda: types_edit.plan_rename(self.folder, self.config_dir, section, x.key, new), new
        )

    def show_fields(self) -> FieldsDialog | HarnessFieldsDialog | None:
        """**Fields…**: the own fields of the chosen block type or interface type (R48); with
        *Harness kinds* chosen, the own fields of the harnesses (R74)."""
        section = self.current_section()
        if section == "harness_kinds":
            if self.fields_dialog is not None:
                self.fields_dialog.close()
            self.fields_dialog = HarnessFieldsDialog(self)
            self.fields_dialog.present()
            return self.fields_dialog
        if section not in FIELD_SECTIONS:
            self.outcome.setText(S.TYPES_FIELDS_ONLY)
            return None
        x = self.selected()
        if x is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return None
        if self.fields_dialog is not None:
            self.fields_dialog.close()
        self.fields_dialog = FieldsDialog(self, section, x.key)
        self.fields_dialog.present()
        return self.fields_dialog

    def remove(self) -> bool:
        x = self.selected()
        if x is None:
            self.outcome.setText(S.TYPES_CHOOSE)
            return False
        section = self._own_section(x)
        used = types_edit.uses(self.folder, self.config_dir, section, x.key)
        replacement: str | None = None
        if used:
            choices = [
                y.key for y in items_of(self.types, self.current_section()) if y.key != x.key
            ]
            replacement = self.ask_replacement(x.key, choices, used)
            if replacement is None:
                self.outcome.setText(S.TYPES_CANCELLED)
                return False
        return self._run(
            lambda: types_edit.plan_remove(
                self.folder, self.config_dir, section, x.key, replacement
            )
        )

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The actions of the block diagram editor and where they show: the action table (text, key,
icon), the Diagram menu of the Workbench, the toolbar and how it fits its width; the Highlight
menu (roadmap R57); Export
(picture, subsystem picture, list, copy as picture) and Check (a layer of
`hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`)."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QGuiApplication, QImage, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QToolBar,
    QToolButton,
)

from hds import block_edit
from hds.block_highlight import changes_slug, highlight_slug
from hds.block_import import ListImport, plan_import, read_list
from hds.block_outputs import (
    DEFAULT_PAPER,
    DRAWING_SUFFIXES,
    ChangeMarks,
    Faint,
    LinkStatus,
    item_key,
    page_heading,
    png,
    shared_tracks,
    subsystem_stem,
    write_drawing,
    write_list,
    write_pdf,
)
from hds.block_tie import TieOffer
from hds.block_verify import Verification, short
from hds.blocks import BLOCK_TYPES, Diagram
from hds.files import disk_message
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_editor_base import STEM, TieStep
from hds.gui.block_file_commands import DiagramFileCommands
from hds.gui.block_highlight import (
    CHANGED,
    EMPTY_FIELD,
    HARNESS_KIND,
    NOT_BUILT,
    REDUNDANT,
    REQUIREMENT,
    TYPES,
    Highlight,
)
from hds.gui.block_properties import type_text
from hds.gui.carry_dialog import MAX_LINES
from hds.gui.dialogs import MessageBox, TextDialog
from hds.gui.icons import icon
from hds.gui.import_list_dialog import ask_import
from hds.gui.theme import current_theme

COMBO_CHARS = 6  # the toolbar choices when the window is narrow

QWIDGETSIZE_MAX = (1 << 24) - 1  # no maximum width (Qt's QWIDGETSIZE_MAX)

ALIGN = "@align"  # the place of the Align submenu in `EditorActions.MENU`
FOLD = "@fold"  # the place of the Fold submenu (Fold, Unfold, Unfold all; VIS2-11)
PORT = "@port"  # the place of the Port submenu (Add port…, Edit port…, Remove port; HF8-14)
LINK = "@link"  # the place of the Link submenu (Straighten link, the redundant pair; HF8-14)

ICONS = {
    "save": "save",
    "export": "export",
    "export_subsystem": "export-part",
    "export_changes": "export-changes",
    "export_list": "list",
    "import_list": "import-list",
    "copy_picture": "picture",
    "undo": "undo",
    "redo": "redo",
    "cut": "cut",
    "copy": "copy",
    "paste": "paste",
    "delete": "delete",
    "select_all": "select-all",
    "align_left": "align-left",
    "align_top": "align-top",
    "align_right": "align-right",
    "align_bottom": "align-bottom",
    "align_centre": "align-centre",
    "align_middle": "align-middle",
    "spread_across": "spread-across",
    "spread_down": "spread-down",
    "same_size": "same-size",
    "types": "types",
    "add_flight": "connector",
    "add_egse": "connector",
    "add_gse": "connector",
    "add_facility": "connector",
    "add_subsystem": "frame",
    "copies": "redundant",
    "redundant_pair": "redundant-pair",
    "unpair": "unpair",
    "insert_subsystem": "insert-frame",
    "fold": "fold",
    "unfold": "unfold",
    "unfold_all": "unfold-all",
    "link": "link",
    "link_selected": "link-selected",
    "next_block": "next-block",
    "previous_block": "previous-block",
    "keep_selected": "keep-selected",
    "zoom_in": "zoom-in",
    "zoom_out": "zoom-out",
    "fit": "fit",
    "check": "check",
    "new_harness": "harness",
    "new_harnesses": "harnesses",
    "implement": "implement",
    "refresh": "refresh",
    "open_harness": "open",
}

ICON_ONLY_FIRST = (
    "undo",
    "redo",
    "delete",
    "fit",
    "export",
    "check",
    "open_harness",
)  # well-known icons: text goes first


CHECK_HEAD_NAMED = 3  # the findings named in the first line of the Check, the rest counted


def check_head(found: Sequence[tuple[str, str]]) -> str:
    """The first line of the Check of the System tab (VIS3-08): how many errors and warnings
    were found, errors first, and the short names of the first ones ("1 warning:
    box-connector-shared PCDU J2"); that nothing was found when `found` is empty."""
    if not found:
        return S.BLK_CHECK_NOTHING
    errors = [name for sev, name in found if sev == "error"]
    warnings = [name for sev, name in found if sev != "error"]
    counts = []
    if errors:
        counts.append(S.BLK_CHECK_ERRORS.format(n=len(errors), s="" if len(errors) == 1 else "s"))
    if warnings:
        k = len(warnings)
        counts.append(S.BLK_CHECK_WARNINGS.format(n=k, s="" if k == 1 else "s"))
    names = [*errors, *warnings]
    text = ", ".join(names[:CHECK_HEAD_NAMED])
    if len(names) > CHECK_HEAD_NAMED:
        text += S.BLK_CHECK_HEAD_MORE.format(n=len(names) - CHECK_HEAD_NAMED)
    return S.BLK_CHECK_HEAD.format(counts=" and ".join(counts), names=text)


#: the suffix of each file type of the picture export dialog (HF7-13)
FILTER_SUFFIXES = {
    S.BLK_EXPORT_SVG: ".svg",
    S.BLK_EXPORT_PNG: ".png",
    S.BLK_EXPORT_PDF_A3: ".pdf",
    S.BLK_EXPORT_PDF_A4: ".pdf",
}


def picture_filter(name: str) -> str:
    """The file type of the picture export dialog that fits the suffix of `name`: SVG, PNG or
    the A3 PDF (`S.BLK_EXPORT_FILTER`); SVG for any other name."""
    suffix = Path(name).suffix.lower()
    return {".png": S.BLK_EXPORT_PNG, ".pdf": S.BLK_EXPORT_PDF_A3}.get(suffix, S.BLK_EXPORT_SVG)


class EditorActions(DiagramFileCommands):
    # ---- actions ---------------------------------------------------------------------------
    def _action(
        self,
        key: str,
        slot: Callable[[], object],
        keys: str | QKeySequence.StandardKey | None = None,
    ) -> QAction:
        text, tip = S.BLK_ACTIONS[key]
        act = QAction(text, self)
        act.setObjectName(f"block_action_{key}")
        if keys is not None:
            act.setShortcut(QKeySequence(keys))
        if tip:
            act.setToolTip(tip)
        if key in ICONS:
            act.setIcon(icon(ICONS[key]))
        act.triggered.connect(lambda _checked=False: slot())
        self.actions_[key] = act
        return act

    def _make_actions(self) -> None:
        """The actions of the diagram. Undo, Redo, Cut, Copy, Paste, Delete, Select all, Zoom
        and Check have no keys of their own: the keys of the Workbench act on the diagram while
        the System tab shows (`MainWindow`), so one key never means two things."""
        a = self._action
        a("save", self.save)
        a("export", lambda: self.export_picture())
        a("export_subsystem", lambda: self.export_subsystem_picture())
        a("export_changes", lambda: self.export_changes_picture())
        a("export_list", lambda: self.export_list())
        a("import_list", lambda: self.import_list())
        a("copy_picture", self.copy_picture)
        a("undo", self.undo)
        a("redo", self.redo)
        a("cut", self.cut)
        a("copy", self.copy)
        a("paste", self.paste)
        a("delete", self.delete_selection)
        a("select_all", self.select_all)
        for how in block_edit.ALIGNS:
            a(f"align_{how}", lambda h=how: self.align(h))  # type: ignore[misc]
        for how in block_edit.SPREADS:
            a(f"spread_{how}", lambda h=how: self.spread(h))  # type: ignore[misc]
        a("same_size", self.same_size)
        square = a("right_angle", lambda: self.set_lines(self._lines_wanted()))
        square.setCheckable(True)
        for kind in BLOCK_TYPES:
            a(f"add_{kind}", lambda k=kind: self.add_block(k))  # type: ignore[misc]
        # one key without a modifier: it acts on the canvas only, so that B and L can be typed
        # in a field of the Properties
        unit = self.actions_["add_flight"]
        unit.setShortcut(QKeySequence("B"))
        unit.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.canvas.addAction(unit)
        a("add_subsystem", self.add_subsystem)
        a("copies", lambda: self.add_copies()).setEnabled(False)  # one block selected: on
        a("insert_subsystem", lambda: self.insert_subsystem())
        a("fold", lambda: self.fold()).setEnabled(False)  # an unfolded frame selected: on
        a("unfold", lambda: self.unfold()).setEnabled(False)  # a folded frame selected: on
        a("unfold_all", lambda: self.unfold_all())
        a("add_port", lambda: self.add_port()).setEnabled(False)  # one block selected: on
        # the port of a right click, else one of the selected block (asked): HF8-14
        a("edit_port", lambda: self.edit_chosen_port()).setEnabled(False)  # a block with ports
        a("remove_port", lambda: self.remove_chosen_port()).setEnabled(False)
        a("add_bend", self.add_bend_at_menu)
        self.canvas.point_actions = [self.actions_["add_bend"]]  # needs a point: mouse only
        a("remove_bend", self.remove_bend_at_menu)
        a("straighten", self.straighten_selected)
        a("redundant_pair", lambda: self.mark_redundant()).setEnabled(False)  # two links: on
        a("unpair", lambda: self.unpair()).setEnabled(False)  # a link of a pair: on
        link = a("link", lambda: None, "L")
        link.setCheckable(True)
        link.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        link.toggled.connect(self.canvas.set_link_mode)
        self.canvas.addAction(link)
        # the keyboard of the canvas (R86): Tab and Shift+Tab walk the blocks; they act on the
        # canvas only and are greyed on a diagram without a block, so that Tab still moves the
        # focus then. Link selected blocks takes Ctrl+Shift+L: Ctrl+L opens the Library in the
        # whole Workbench, and one key never means two things
        for key, back, keys in (
            ("next_block", False, "Tab"),
            ("previous_block", True, "Shift+Tab"),
        ):
            walk = a(key, lambda b=back: self.canvas.walk(b), keys)  # type: ignore[misc]
            walk.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.canvas.addAction(walk)
        # Ctrl+Space keeps the walked item in the selection, so that two blocks, two links or a
        # group are selected by keyboard too (HF7-11), as Ctrl+Space in the lists of Qt
        keep = a("keep_selected", lambda: self.canvas.keep_walked(), "Ctrl+Space")
        keep.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.canvas.addAction(keep)
        pair = a("link_selected", lambda: self.link_selected(), "Ctrl+Shift+L")
        pair.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.addAction(pair)
        a("zoom_in", self.canvas.zoom_in)
        a("zoom_out", self.canvas.zoom_out)
        a("fit", self.canvas.fit)
        a("check", self.show_check)
        a("open_harness", lambda: self.open_selected())
        new = a("new_harness", lambda: self.new_harness(), "Ctrl+Shift+H")
        a("new_harnesses", lambda: self.new_harnesses())
        a("implement", lambda: self.implement())
        refresh = a("refresh", lambda: self.refresh_status(reread=True), "F5")
        for act in (new, refresh):
            act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.addAction(act)
        a("types", lambda: self.show_types())
        # Highlight (R57): the kinds that are not interface types; the types are filled in when
        # the menu opens (`fill_highlight_menu`), from the types of the project
        a("highlight_off", lambda: self.set_highlight(None))
        for key, kind in (
            ("highlight_not_built", NOT_BUILT),
            ("highlight_empty_field", EMPTY_FIELD),
            ("highlight_redundant", REDUNDANT),
        ):
            a(key, lambda k=kind: self.set_highlight(Highlight(k)))  # type: ignore[misc]
            self.actions_[key].setCheckable(True)
        a("highlight_requirement", lambda: self.highlight_requirement()).setCheckable(True)
        a("highlight_changed", lambda: self.highlight_changed()).setCheckable(True)
        self.highlight_menu = QMenu(S.BLK_MENU_HL, self)
        self.highlight_menu.setObjectName("block_menu_highlight")
        self.highlight_menu.setToolTipsVisible(True)
        self.highlight_menu.aboutToShow.connect(self.fill_highlight_menu)
        # Highlight > Harness kind (R156): the kinds of the project and of the harnesses, filled
        # in when the Highlight menu opens
        self.highlight_kind_menu = QMenu(S.BLK_HL_KINDS, self)
        self.highlight_kind_menu.setObjectName("block_menu_highlight_kind")
        self.highlight_kind_menu.setToolTipsVisible(True)
        self.fill_highlight_menu()
        self.fill_show_model()
        self.show_model.setAccessibleName(S.BLK_SHOW)
        self.show_model.setToolTip(S.BLK_SHOW_TIP)
        undo, redo = self.actions_["undo"], self.actions_["redo"]
        undo.setEnabled(False)
        redo.setEnabled(False)
        self.undo_stack.canUndoChanged.connect(undo.setEnabled)
        self.undo_stack.canRedoChanged.connect(redo.setEnabled)
        self.fill_link_types()
        self.link_type.setAccessibleName(S.BLK_LINK_TYPE)
        self.link_type.setToolTip(S.BLK_LINK_TYPE)
        # the menu twins of the two choices of the toolbar, so the keyboard reaches them from
        # the Diagram menu too (A11Y-05)
        self.show_menu = self._choice_menu(S.BLK_MENU_SHOW, self.show_model, "block_menu_show")
        self.link_type_menu = self._choice_menu(
            S.BLK_MENU_LINK_TYPE, self.link_type, "block_menu_link_type"
        )
        self.add_menu = QMenu(S.BLK_MENU_ADD, self)
        self.add_menu.setObjectName("block_menu_add")
        for key in (
            "add_flight",
            "add_egse",
            "add_gse",
            "add_facility",
            "add_subsystem",
            "link",
            "link_selected",
        ):
            self.add_menu.addAction(self.actions_[key])
        self.add_menu.setToolTipsVisible(True)  # a greyed Link selected blocks says why (R86)
        self.add_menu.addSeparator()
        self.add_menu.addAction(self.actions_["copies"])
        self.add_menu.addAction(self.actions_["add_port"])
        self.add_menu.addAction(self.actions_["insert_subsystem"])
        # Align, spread and same size (R58): one submenu in the Diagram menu and in the menu of
        # a block, so that the menus stay short
        self.align_menu = QMenu(S.BLK_MENU_ALIGN, self)
        self.align_menu.setObjectName("block_menu_align")
        for entry in self.ALIGN_MENU:
            if entry is None:
                self.align_menu.addSeparator()
            else:
                self.align_menu.addAction(self.actions_[entry])
        # Fold, Unfold and Unfold all: one submenu, so that the Diagram menu fits the height of
        # a laptop screen (it was 736 px tall on a 768 px screen: VIS2-11)
        self.fold_menu = QMenu(S.BLK_MENU_FOLD, self)
        self.fold_menu.setObjectName("block_menu_fold")
        for key in self.FOLD_MENU:
            self.fold_menu.addAction(self.actions_[key])
        # the ports of the selected block and the links by keyboard (HF8-14, D10): two
        # submenus, so that the Diagram menu still fits the height of a laptop screen (VIS2-11)
        self.port_menu = QMenu(S.BLK_MENU_PORT, self)
        self.port_menu.setObjectName("block_menu_port")
        for key in self.PORT_MENU:
            self.port_menu.addAction(self.actions_[key])
        self.link_menu = QMenu(S.BLK_MENU_LINK, self)
        self.link_menu.setObjectName("block_menu_link")
        for key in self.LINK_MENU:
            self.link_menu.addAction(self.actions_[key])

    #: the Fold submenu of the Diagram menu
    FOLD_MENU: tuple[str, ...] = ("fold", "unfold", "unfold_all")

    #: the Port submenu of the Diagram menu: the ports of the selected block (HF8-14)
    PORT_MENU: tuple[str, ...] = ("add_port", "edit_port", "remove_port")

    #: the Link submenu of the Diagram menu: what acts on the selected links (HF8-14)
    LINK_MENU: tuple[str, ...] = ("straighten", "redundant_pair", "unpair")

    #: the Align submenu (None: a line between groups)
    ALIGN_MENU: tuple[str | None, ...] = (
        "align_left",
        "align_centre",
        "align_right",
        None,
        "align_top",
        "align_middle",
        "align_bottom",
        None,
        "spread_across",
        "spread_down",
        None,
        "same_size",
    )

    #: the Diagram menu of the Workbench (None: a line between groups). Undo, Redo, Cut, Copy,
    #: Paste, Delete and Select all are not in it: the Edit menu acts on the diagram while the
    #: System tab shows, and the menu fits a 768 px screen in one column (VIS7-03)
    MENU: tuple[str | None, ...] = (
        "next_block",
        "previous_block",
        "keep_selected",
        ALIGN,
        FOLD,
        PORT,
        LINK,
        "right_angle",
        None,
        "check",
        "refresh",
        None,
        "open_harness",
        "new_harness",
        "new_harnesses",
        "implement",
        None,
        "export",
        "export_subsystem",
        "export_changes",
        "export_list",
        "import_list",
        "copy_picture",
        None,
        "types",
    )

    def fill_highlight_menu(self) -> None:
        """The Highlight menu: Nothing, the interface types of the project (and of the diagram)
        to tick, then not built yet, a field left empty and a requirement ID; the ticks say
        what the highlight shows now."""
        menu = self.highlight_menu
        menu.clear()
        hl = self.highlight
        off = self.actions_["highlight_off"]
        off.setEnabled(hl is not None)
        menu.addAction(off)
        menu.addSection(S.BLK_HL_TYPES)
        ticked = hl.types if hl is not None and hl.kind == TYPES else ()
        offered = self.types.offered_interface_types(i.type for i in self.diagram.interfaces)
        for t in offered:
            act = menu.addAction(type_text(t))
            act.setObjectName(f"block_highlight_type_{t.key}")
            act.setCheckable(True)
            act.setChecked(t.key in ticked)
            act.triggered.connect(lambda _c=False, k=t.key: self.toggle_highlight_type(k))
        if not offered:
            menu.addAction(S.BLK_HL_NO_TYPES).setEnabled(False)
        menu.addSeparator()
        for key, kind in (
            ("highlight_not_built", NOT_BUILT),
            (None, HARNESS_KIND),
            ("highlight_empty_field", EMPTY_FIELD),
            ("highlight_redundant", REDUNDANT),
            ("highlight_requirement", REQUIREMENT),
            ("highlight_changed", CHANGED),
        ):
            if key is None:
                self.fill_highlight_kind_menu()
                menu.addMenu(self.highlight_kind_menu)
                continue
            act = self.actions_[key]
            act.setChecked(hl is not None and hl.kind == kind)
            menu.addAction(act)

    def fill_highlight_kind_menu(self) -> None:
        """Highlight > Harness kind (R156): one tick per harness kind of the project (its own
        names, `config/types.json`; a hidden kind only when a harness of the folder has it) and
        each kind of a harness that the project does not list; the tick says which is on. A
        kind lights the links that its harnesses build, so that a test set-up shows alone."""
        menu = self.highlight_kind_menu
        menu.clear()
        hl = self.highlight
        on = hl.harness_kind if hl is not None and hl.kind == HARNESS_KIND else None
        views = getattr(self, "views", None) or ()  # read already: opening a menu reads nothing
        used = tuple(dict.fromkeys(k for _n, view in views if (k := view.meta.harness.kind)))
        for key in self.types.offered_kinds(used):
            name = self.types.kind_name(key)
            act = menu.addAction(S.BLK_HL_KIND_ITEM.format(kind=key, name=name) if name else key)
            act.setObjectName(f"block_highlight_kind_{key}")
            act.setToolTip(S.BLK_HL_KIND_TIP.format(kind=key))
            act.setCheckable(True)
            act.setChecked(key == on)
            act.triggered.connect(
                lambda _c=False, k=key: self.set_highlight(Highlight(HARNESS_KIND, harness_kind=k))
            )
        if menu.isEmpty():
            menu.addAction(S.BLK_HL_NO_KINDS).setEnabled(False)

    def _choice_menu(self, title: str, box: QComboBox, name: str) -> QMenu:
        """A submenu that offers the choices of `box` (filled when it opens) and picks one as
        the box would (`activated`, so the box's own reaction runs)."""
        menu = QMenu(title, self)
        menu.setObjectName(name)

        def fill() -> None:
            menu.clear()
            group = QActionGroup(menu)
            for i in range(box.count()):
                act = menu.addAction(box.itemText(i))
                act.setCheckable(True)
                act.setChecked(i == box.currentIndex())
                group.addAction(act)
                act.triggered.connect(lambda _on=False, k=i: self._choose(box, k))

        menu.aboutToShow.connect(fill)
        return menu

    @staticmethod
    def _choose(box: QComboBox, index: int) -> None:
        box.setCurrentIndex(index)
        box.activated.emit(index)

    def fill_menu(self, menu: QMenu) -> None:
        """Put the actions of the diagram into `menu` (the Diagram menu of the Workbench). Its
        entries act on the selection: the port and the bend point of the last right click do
        not count any more (HF8-14)."""
        self.canvas.menu_port, self.canvas.menu_bend = None, None
        menu.addMenu(self.add_menu)
        menu.addMenu(self.highlight_menu)
        menu.addMenu(self.show_menu)
        menu.addMenu(self.link_type_menu)
        menu.addSeparator()  # the submenus apart from Undo (VIS2-11)
        for key in self.MENU:
            if key is None:
                menu.addSeparator()
            elif key == ALIGN:
                menu.addMenu(self.align_menu)
            elif key == FOLD:
                menu.addMenu(self.fold_menu)
            elif key == PORT:
                menu.addMenu(self.port_menu)
            elif key == LINK:
                menu.addMenu(self.link_menu)
            else:
                menu.addAction(self.actions_[key])

    def _make_toolbar(self) -> None:
        tools = QToolBar(S.BLK_TOOLBAR)
        tools.setObjectName("block_toolbar")
        tools.setMovable(False)
        tools.setFloatable(False)
        tools.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        # Undo, Redo and Check are in the toolbar of the Workbench above the tabs, where they act
        # on the diagram while the System tab shows: not twice on one screen (POL-01)
        for key in ("add_flight", "add_egse", "add_gse"):
            tools.addAction(self.actions_[key])
        tools.addAction(self.actions_["add_facility"])
        tools.addAction(self.actions_["add_subsystem"])
        tools.addSeparator()
        tools.addAction(self.actions_["link"])
        tools.addWidget(self.link_type)
        tools.addAction(self.actions_["delete"])
        tools.addSeparator()
        tools.addAction(self.actions_["fit"])
        tools.addAction(self.actions_["export"])
        tools.addSeparator()
        show = QLabel(S.BLK_SHOW)
        show.setBuddy(self.show_model)
        tools.addWidget(show)
        tools.addWidget(self.show_model)
        # Highlight (R57): pressed, with what it shows, while a highlight is on
        self.highlight_button = QToolButton()
        self.highlight_button.setObjectName("block_highlight")
        self.highlight_button.setText(S.BLK_HL)
        self.highlight_button.setToolTip(S.BLK_HL_TIP)
        self.highlight_button.setAccessibleName(S.BLK_HL)
        self.highlight_button.setCheckable(True)
        self.highlight_button.setMenu(self.highlight_menu)
        self.highlight_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        tools.addWidget(self.highlight_button)
        tools.addAction(self.actions_["open_harness"])
        tools.addAction(self.actions_["new_harness"])
        self.actions_["fit"].setIconText(S.BLK_FIT_ICON_TEXT)
        self.actions_["export"].setIconText(S.BLK_EXPORT_ICON_TEXT)
        export_button = tools.widgetForAction(self.actions_["export"])
        if isinstance(export_button, QToolButton):  # the whole picture, or one subsystem
            export_menu = QMenu(export_button)
            export_menu.addAction(self.actions_["export"])
            export_menu.addAction(self.actions_["export_subsystem"])
            export_menu.addAction(self.actions_["export_changes"])
            export_menu.addAction(self.actions_["export_list"])
            export_menu.addAction(self.actions_["copy_picture"])
            export_button.setMenu(export_menu)
            export_button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.toolbar = tools

    def fit_toolbar(self) -> None:
        """Texts beside the icons when they fit the tab; else first the buttons with a
        well-known icon (Undo, Redo, Delete, Fit, Export) show their icon only, then all of them
        (the tooltips and the menus keep the texts): no button goes into the extension menu."""
        bar = self.toolbar
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for act in bar.actions():  # wider again: the texts come back
            button = bar.widgetForAction(act)
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        for box in (self.link_type, self.show_model):
            box.setMinimumWidth(0)
            box.setMaximumWidth(QWIDGETSIZE_MAX)
        if (layout := bar.layout()) is not None:
            layout.invalidate()
        if bar.sizeHint().width() <= self.width():
            return
        for key in ICON_ONLY_FIRST:
            button = bar.widgetForAction(self.actions_[key])
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        layout = bar.layout()
        if layout is not None:
            layout.invalidate()
        if bar.sizeHint().width() > self.width():
            bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        if layout is not None:
            layout.invalidate()
        if bar.sizeHint().width() > self.width():  # then the two choices get shorter (New
            for box in (self.link_type, self.show_model):  # harness went into the extension
                narrow = box.fontMetrics().averageCharWidth() * COMBO_CHARS  # menu: VIS-05)
                box.setFixedWidth(narrow + current_theme().space(32))

    def export_picture(
        self,
        path: str | Path | None = None,
        paper: str = DEFAULT_PAPER,
        highlighted: bool | None = None,
    ) -> Path | None:
        """Write the drawing: SVG, PNG or a PDF page (`paper` A3 or A4, the filter chosen in the
        file dialog) with the title line of the project. With a highlight on, the person chooses
        first: the highlighted picture (the rest faint, the highlight named under the title and
        in the file name offered) or the whole diagram (R140); `highlighted` gives the choice
        (None: ask, when no `path` is given; a given `path` alone writes the whole diagram, as
        before)."""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        faint = self.highlight_faint()
        if faint is not None and highlighted is None and path is None:
            highlighted = self.ask_highlighted_picture(faint.name, empty=not faint.keys)
            if highlighted is None:
                return None
        if not highlighted:
            faint = None
        marks = self._highlight_marks(faint)
        if path is None:
            title, start = S.BLK_EXPORT_TITLE, f"{STEM}.svg"
            if faint is not None:
                title = S.BLK_EXPORT_HIGHLIGHT_TITLE.format(what=faint.name)
                start = f"{STEM}.{self.highlight_file_part()}.svg"
            chosen = self._picture_file(title, start)
            if chosen is None:
                return None
            path, paper = chosen
        return self._write_picture(Path(path), None, paper, marks, faint)

    def highlight_file_part(self) -> str:
        """The part of the file name offered for a picture of the highlight on:
        `highlight-power`, `highlight-not-built-FM` (as `blocks export --highlight`)."""
        hl = self.highlight
        if hl is None:
            return ""
        return highlight_slug(hl, (self.model() or None) if hl.kind == NOT_BUILT else None)

    def ask_highlighted_picture(self, what: str, empty: bool = False) -> bool | None:
        """Export picture… with a highlight on (R140): True for the highlighted picture (the
        default button, as the canvas shows it), False for the whole diagram, None for
        Cancel. `empty`: the highlight holds nothing (not built yet with every link built): the
        question says so and the whole diagram is the default, so that Enter does not write a
        faint picture of nothing (A11Y3-16)."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_EXPORT_WHICH_TITLE)
        box.setText((S.BLK_EXPORT_WHICH_EMPTY if empty else S.BLK_EXPORT_WHICH).format(what=what))
        lit_one = box.addButton(S.BLK_EXPORT_HIGHLIGHTED, QMessageBox.ButtonRole.AcceptRole)
        whole = box.addButton(S.BLK_EXPORT_WHOLE, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(whole if empty else lit_one)
        name_controls(box)
        box.exec()
        clicked = box.clickedButton()
        if clicked is lit_one:
            return True
        if clicked is whole:
            return False
        return None

    def export_subsystem_picture(
        self,
        name: str | None = None,
        path: str | Path | None = None,
        paper: str = DEFAULT_PAPER,
        highlighted: bool | None = None,
    ) -> Path | None:
        """Write the picture of one subsystem with its partners (`blocks export --subsystem`):
        the subsystem `name`, else the selected frame, else the one the user picks. With a
        highlight on it asks first, as Export picture… does (HF9-22): the highlighted picture,
        whose row counts what is on the page (HF9-08), or the plain one; `highlighted` gives
        the choice (None: ask, when no `path` is given)."""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        names = [s.name for s in self.diagram.subsystems]
        if not names:
            self.show_message(S.BLK_NO_SUBSYSTEM)
            return None
        if name is None:
            name = self.selected_subsystem()
        if name is None:
            picked, ok = QInputDialog.getItem(
                self, S.BLK_PICK_SUBSYSTEM_TITLE, S.BLK_PICK_SUBSYSTEM, names, 0, False
            )
            if not ok or not picked:
                return None
            name = picked
        if self.diagram.subsystem(name) is None:
            return None
        faint = self.highlight_faint(name)
        if faint is not None and highlighted is None and path is None:
            highlighted = self.ask_highlighted_picture(faint.name, empty=not faint.keys)
            if highlighted is None:
                return None
        if not highlighted:
            faint = None
        marks = self._highlight_marks(faint)
        if path is None:
            title = S.BLK_EXPORT_SUBSYSTEM_TITLE.format(name=name)
            start = subsystem_stem(name)
            if faint is not None:
                title = S.BLK_EXPORT_HIGHLIGHT_TITLE.format(what=faint.name)
                start += "." + self.highlight_file_part()
            chosen = self._picture_file(title, f"{start}.svg")
            if chosen is None:
                return None
            path, paper = chosen
        return self._write_picture(Path(path), name, paper, marks, faint)

    def export_changes_picture(
        self, rev: str | None = None, path: str | Path | None = None, paper: str = DEFAULT_PAPER
    ) -> Path | None:
        """Write the drawing with the changes since a Git revision marked, for a review board
        (`blocks export --mark-changes`, roadmap R73): the revision `rev`, else that of the
        Changed since… highlight on, else the one the person chooses. Export picture… marks
        the changes only in the highlighted picture of Changed since…"""
        if (n := self._errors()) > 0:
            self.show_message(S.BLK_EXPORT_ERRORS.format(n=n))
            return None
        hl = self.highlight
        if rev is None and hl is not None and hl.kind == CHANGED:
            rev = hl.rev
        if rev is None:
            rev = self.ask_revision(S.BLK_EXPORT_CHANGES_REV_TITLE)
            if rev is None:
                return None
        marks = self.marks_since(rev)
        if marks is None:
            return None
        if path is None:
            title = S.BLK_EXPORT_CHANGES_TITLE.format(rev=rev)
            chosen = self._picture_file(title, f"{STEM}.{changes_slug(rev)}.pdf")
            if chosen is None:
                return None
            path, paper = chosen
        return self._write_picture(Path(path), None, paper, marks)

    def _picture_file(self, title: str, start: str) -> tuple[str, str] | None:
        """The file the user names for a picture, and the sheet of a PDF (the filter chosen:
        A4 only when the A4 filter was chosen). The file type shown at first is the one of the
        suffix of `start` (VIS3-06: a proposed .pdf with the SVG type let a dialog rewrite it).
        A name typed without a known suffix gets the one of the file type chosen (HF7-13: the
        A4 PDF filter and `review_board` wrote an SVG). The dialog asked about the name as
        typed; when the name with its suffix exists, the System tab asks itself (HF8-19, D1:
        `review1` again replaced the review PDF with no word). None: nothing chosen."""
        name, picked = QFileDialog.getSaveFileName(
            self, title, str(self.folder / start), S.BLK_EXPORT_FILTER, picture_filter(start)
        )
        if not name:
            return None
        if Path(name).suffix.lower() not in DRAWING_SUFFIXES:
            name += FILTER_SUFFIXES.get(picked, ".svg")
            if Path(name).exists() and not self.ask_replace_picture(Path(name)):
                self.show_message(S.BLK_PICTURE_NOT_REPLACED.format(name=Path(name).name))
                return None
        sheets = {S.BLK_EXPORT_PDF_A3: "A3", S.BLK_EXPORT_PDF_A4: "A4"}
        return name, sheets.get(picked, DEFAULT_PAPER)

    def ask_replace_picture(self, path: Path) -> bool:
        """HF8-19 (D1): True when the person replaces the picture `path` that no file dialog
        asked about (its suffix was added after the dialog). The default is Cancel."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.BLK_PICTURE_REPLACE_TITLE)
        box.setText(S.BLK_PICTURE_REPLACE_TEXT.format(name=path.name, folder=path.parent))
        go = box.addButton(S.REPLACE, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def picture_status(self) -> dict[str, LinkStatus] | None:
        """The status for an exported or copied picture: as on the canvas, but without the halo
        of the harness that happens to be open in the Workbench. Reviewers read a yellow line as
        flagged, and the picture must not depend on which harness was open (VIS2-05; as
        `blocks export`)."""
        if self.status is None:
            return None
        return {k: replace(v, highlight=False) for k, v in self.status.items()}

    def _write_picture(
        self,
        target: Path,
        subsystem: str | None,
        paper: str,
        marks: ChangeMarks | None = None,
        faint: Faint | None = None,
    ) -> Path | None:
        """Write the drawing (of `subsystem`, None for the whole) to `target`; a name with no
        known suffix becomes an SVG. A PDF gets the title line of the project folder. `marks`:
        the changes to mark (Export picture with changes marked…); None marks nothing. `faint`:
        the highlight to draw (R140); None draws every item as it is."""
        if target.suffix.lower() not in DRAWING_SUFFIXES:
            target = target.with_suffix(".svg")
        try:
            if target.suffix.lower() == ".pdf":
                reads = faint is not None and faint.harnesses  # HF9-05
                heading = page_heading(self.folder, subsystem, harnesses=reads)
                status = self.picture_status()
                page = write_pdf(
                    self.diagram, target, status, subsystem, paper, heading, marks, faint
                )
                self.show_message(
                    S.BLK_WROTE_PDF.format(path=page.path, paper=paper, mm=page.text_mm)
                )
                return page.path
            out = write_drawing(
                self.diagram,
                target,
                self.picture_status(),
                subsystem=subsystem,
                marks=marks,
                faint=faint,
            )
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, target)))
            return None
        self.show_message(S.BLK_WROTE.format(path=out))
        return out

    def export_list(self, path: str | Path | None = None) -> Path | None:
        if path is None:
            start = str(self.folder / f"{STEM}.ods")
            name, _ = QFileDialog.getSaveFileName(
                self, S.BLK_EXPORT_LIST_TITLE, start, S.BLK_EXPORT_LIST_FILTER
            )
            if not name:
                return None
            path = name
        target = Path(path)
        if target.suffix.lower() not in (".ods", ".csv", ".txt", ".json"):
            target = target.with_suffix(".ods")
        try:
            out = write_list(self.diagram, target)
        except OSError as exc:
            self.show_message(S.BLK_SAVE_FAILED.format(error=disk_message(exc, target)))
            return None
        self.show_message(S.BLK_WROTE.format(path=out))
        return out

    def import_list(self, path: str | Path | None = None) -> bool:
        """Read back a list of Export list changed in a spreadsheet (R62): the changes show
        first (`ask_import_list`), then they are one undo step, saved at once (with `.bak`)."""
        if path is None:
            name, _ = QFileDialog.getOpenFileName(
                self, S.BLK_IMPORT_LIST_TITLE, str(self.folder), S.BLK_IMPORT_LIST_FILTER
            )
            if not name:
                return False
            path = name
        source = Path(path)
        before = self.diagram
        try:
            rows = read_list(source)
            plan_import(before, rows, self.folder)
        except OSError as exc:
            why = disk_message(exc, source, writing=False)
            self.show_message(S.BLK_IMPORT_LIST_FAILED.format(error=why))
            return False
        except ValueError as exc:  # not a list of Export list (ListImportError)
            self.show_message(S.BLK_IMPORT_LIST_FAILED.format(error=exc))
            return False

        def built(_d: Diagram, ids: Sequence[str]) -> dict[str, tuple[str, ...]]:
            keys = [item_key("interface", i) for i in ids]  # named in the list (HF4-17)
            return {i: tuple(hs) for i, hs in self.built_links(keys).items()}

        def plan(remove: bool, carry: bool = True) -> ListImport:
            return plan_import(before, rows, self.folder, remove, built, carry)

        result = self.ask_import_list(plan)
        if result is None:
            return False
        done = self.apply(
            lambda _d: result.after,
            S.BLK_UNDO_IMPORT_LIST.format(file=source.name),
            [item_key("block", n) for n in result.added],
            files=result.files,  # a rename carried into the sidecars (HF6-11)
        )
        if done:
            text = S.BLK_IMPORT_LIST_DONE.format(file=source.name, counts=result.counts())
            self.show_message(text)
        self.canvas.setFocus()  # not a combo of the toolbar: Delete acts on the diagram (HF5-08)
        return done

    def ask_import_list(self, plan: Callable[[bool, bool], ListImport]) -> ListImport | None:
        """The import to apply after the person saw its changes (None: Cancel)."""
        result = plan(False, True)
        if not result.changed and not result.notes:
            self.show_message(S.BLK_IMPORT_LIST_NOTHING.format(file=result.source.name))
            return None
        return ask_import(self, plan)

    def copy_picture(self) -> bool:
        image = QImage.fromData(png(self.diagram, status=self.picture_status()))
        if image.isNull():
            return False
        QGuiApplication.clipboard().setImage(image)
        self.show_message(S.BLK_COPIED_PICTURE)
        return True

    # ---- undo and redo ---------------------------------------------------------------------
    def undo(self) -> None:
        """Undo, with what it took back in the status bar: the message of the step itself (such
        as "Removed port OUT … Undo brings it back") is not left there (HF3-23)."""
        if not self.undo_stack.canUndo():
            self.show_message(S.NOTHING_TO_UNDO)
            return
        what = self.undo_stack.undoText()
        self.undo_stack.undo()
        self.show_message(S.UNDONE.format(what=what))

    def redo(self) -> None:
        """Redo, with what it did again in the status bar (HF3-23)."""
        if not self.undo_stack.canRedo():
            self.show_message(S.NOTHING_TO_REDO)
            return
        what = self.undo_stack.redoText()
        self.undo_stack.redo()
        self.show_message(S.REDONE.format(what=what))

    # ---- the check -------------------------------------------------------------------------
    def check_text(self) -> str:
        """The problems of the diagram, then the harnesses of the folder against it, then the
        harnesses tied by name only that Tie by id… can tie by id (R54). The first line counts
        every error and warning found in all parts and names the first ones, so that a warning
        far down the list is not missed; "no problem" is said only when nothing was found
        (VIS3-08)."""
        self.ties = None
        library = self.library_devices() if self.diagram.library_links() else None
        known = self.known_requirements() if self.diagram.items_with_reqs() else None
        problems = self.diagram.check(library or None, known)
        # every finding of all parts as (severity, short name), for the first line
        found: list[tuple[str, str]] = [(p.severity, f"{p.code} {p.target}") for p in problems]
        lines = [S.BLK_CHECK_DIAGRAM]
        lines += [p.text() for p in problems] or [S.BLK_CHECK_CLEAN]
        lines += ["", S.BLK_CHECK_HARNESSES]
        folded = [s.name for s in self.diagram.subsystems if s.folded]
        if folded:  # a problem of a block that is not drawn is still listed above (R59)
            lines.insert(1, S.BLK_CHECK_FOLDED.format(names=", ".join(folded)))
        if any(p.severity == "error" for p in problems):
            lines.append(S.BLK_CHECK_NOT_VERIFIED)
        elif not any(self.folder.glob("*.yml")):
            lines.append(S.BLK_CHECK_NO_HARNESS)
        else:
            from hds.block_tie import offer_ties
            from hds.block_verify import verify

            try:
                views = self._view_cache.load(self.folder)
                result = verify(self.diagram, views)
            except (OSError, ValueError) as exc:
                lines.append(S.BLK_CHECK_UNREADABLE.format(error=exc))
                found.append(("warning", S.BLK_CHECK_HEAD_UNREAD))
            else:
                lines.append(result.text().rstrip("\n"))
                found += [(f.severity, f"{f.code} {f.target}") for f in result.findings]
                missing = self._ports_not_on_device(result)
                lines += missing
                found += [("warning", S.BLK_CHECK_HEAD_PORT)] * len(missing)
                self.ties = offer_ties(self.folder, self.diagram, views, result)
                lines += self._tie_lines(self.ties)
        shared = shared_tracks(self.diagram)
        if shared:
            lines += ["", *(S.BLK_CHECK_SHARED.format(a=a, b=b, at=at) for a, b, at in shared)]
            found += [("warning", S.BLK_CHECK_HEAD_SHARED.format(a=a, b=b)) for a, b, _ in shared]
        if not problems and found:  # the diagram is fine, the harnesses are not
            lines[lines.index(S.BLK_CHECK_CLEAN)] = S.BLK_CHECK_DIAGRAM_CLEAN
        return "\n".join([check_head(found), "", *lines])

    @staticmethod
    def _tie_lines(offer: TieOffer) -> list[str]:
        """What the Check window says about the harnesses tied by name only."""
        if offer.empty and not offer.left:
            return []
        out = [""]
        if offer.ties:
            names = ", ".join(t.harness for t in offer.ties)
            out.append(S.BLK_TIE_OFFER.format(n=len(offer.ties), harnesses=names))
        if offer.left:
            out.append(S.BLK_TIE_LEFT_HEAD)
            out += [f"  {x.text()}" for x in offer.left]
        return out

    def _ports_not_on_device(self, result: Verification) -> list[str]:
        """The lines of the harnesses that plug into a connector that the library device of the
        block does not have (HF3-23): the harness check reports it as library drift."""
        from hds.block_ports import block_ports, ports_not_on_device

        library = self.library()
        if library is None:
            return []
        ports = block_ports(self.diagram, library, result, None)
        return [
            S.BLK_CHECK_PORT_MISSING.format(
                harnesses=", ".join(short(h) for h in p.harnesses),
                block=p.block,
                port=p.connector,
                device=device,
            )
            for p, device in ports_not_on_device(self.diagram, library, ports)
        ]

    def show_check(self) -> TextDialog:
        text = self.check_text()
        if self.check_dialog is None:
            self.tie_button = QPushButton(S.BLK_TIE)
            self.tie_button.setToolTip(S.BLK_TIE_TIP)
            self.tie_button.clicked.connect(lambda: self.tie_by_id())
            self.check_dialog = TextDialog(S.BLK_CHECK_TITLE, text, self, [self.tie_button])
        else:
            self.check_dialog.text.setText(text)
        self._show_tie_button()
        self.check_dialog.present()
        return self.check_dialog

    def _show_tie_button(self) -> None:
        if self.tie_button is not None:
            self.tie_button.setVisible(self.ties is not None and not self.ties.empty)

    # ---- tie by id (R54) ---------------------------------------------------------------------
    def ask_tie(self, offer: TieOffer) -> bool:
        """True when the person writes the ties (*Tie by id*, the default); the question lists
        the sidecars that change first."""
        lines = offer.lines
        shown = lines[:MAX_LINES]
        if len(lines) > MAX_LINES:
            shown.append(S.CARRY_MORE.format(n=len(lines) - MAX_LINES))
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_TIE_TITLE)
        box.setText(S.BLK_TIE_TEXT.format(lines="\n".join(shown)))
        go = box.addButton(S.BLK_TIE_GO, QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(go)
        box.setEscapeButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def tie_by_id(self) -> bool:
        """Tie by id…: write `harness.implements` into the sidecars of the harnesses that the
        diagram ties by name only, after the list (one undo step). False: nothing written."""
        if self.read_only:
            self.show_message(S.SYS_READ_ONLY.format(holder=self.holder or "-"))
            return False
        self.check_text()  # the files can have changed since the Check window was filled
        offer = self.ties
        if offer is None or offer.empty:
            self.show_message(S.BLK_TIE_NOTHING)
            return False
        if not self.ask_tie(offer):
            self.show_message(S.BLK_TIE_KEPT)
            return False
        step = TieStep(self, self.diagram, self.diagram, S.BLK_UNDO_TIE, offer.plan)
        step.selected = list(self.canvas.selected)
        self.undo_stack.push(step)
        if self.check_dialog is not None and self.check_dialog.isVisible():
            self.check_dialog.text.setText(self.check_text())
            self._show_tie_button()
        return True

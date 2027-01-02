# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The actions of the main window and where they show: the action table (text, key, icon),
the menus, the toolbar and how it fits its width, View > a tab, and the state of Undo and Redo
(a layer of `hds.gui.main_window.MainWindow`, see `hds.gui.window_base`)."""

from __future__ import annotations

import contextlib
from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QLabel,
    QMenu,
    QStyle,
    QStyleOptionToolButton,
    QToolBar,
    QToolButton,
    QWidget,
)

from hds.gui import strings as S
from hds.gui import tool_import_gui
from hds.gui.a11y import first_stop, name_controls
from hds.gui.dialog_commands import DialogCommands
from hds.gui.dialogs import redo_keys
from hds.gui.icons import icon
from hds.gui.manual_window import HelpKey
from hds.gui.preview_pane import ZOOM_KEYS
from hds.gui.start_card import learn_hidden
from hds.gui.theme import current_theme, mark
from hds.gui.window_base import FileLabel

# action -> icon (hds.gui.icons)
ACTION_ICONS = {
    "new": "new",
    "open": "open",
    "save": "save",
    "save_as": "save-as",
    "export": "export",
    "export_project": "export-project",
    "close": "close",
    "quit": "quit",
    "undo": "undo",
    "redo": "redo",
    "add_connector": "connector",
    "add_splice": "splice",
    "library": "library",
    "wire": "wire",
    "delete": "delete",
    "select_all": "select-all",
    "next_connector": "next-block",  # the keys of the System tab do the same there (R86, R109)
    "previous_connector": "previous-block",
    "check": "check",
    "check_icd": "wires",  # a check against a wire list
    "config": "config",
    "types": "types",
    "standards": "standards",
    "preferences": "preferences",
    "project_parts": "parts",
    "help": "help",
    "about": "info",
    "learn_row": "start-row",
    "open_example": "example",
    "open_recent": "recent",
    "find": "search",
    "find_command": "command",
    "go_to": "go-to",
    "rename_signal": "rename-signal",  # Edit > Rename signal… (R179)
    "connect_signals": "connect",
    "connect_pins": "connect-pins",
    "zoom_in": "zoom-in",
    "zoom_out": "zoom-out",
    "fit": "fit",
    "arrange": "arrange",
    "connection_overview": "overview",
    "devices": "devices",
    "save_device": "save-device",
    "requirements": "requirements",
    "change_register": "change-register",
    "split_wire": "split",
    "copy": "copy",
    "cut": "cut",
    "paste": "paste",
    "add_solder_joint": "joint",
    "group_cable": "cable",
    "group_bundle": "bundle",
    "ungroup_cable": "ungroup",
    "import": "import",
    "import_tool": "import-tool",
    "import_templates": "templates",
    "block_diagram": "blocks",
    "project_report": "report",
    "retest": "retest",  # File > Retest list… (R168): the tests to repeat
    "project_diff": "project-changes",  # File > Changes in the project since… (R181)
    "compare_file": "compare-file",  # File > Compare with file… (REC-19)
    # View > a tab (R35): the icon of the tab
    "tab_system": "blocks",
    "tab_harness": "harness",
    "tab_wires": "wires",
    "tab_pin_matrix": "pin_matrix",
    "tab_preview": "preview",
}

#: The actions of View that show each tab, in the order of the tabs (Ctrl+1 to Ctrl+5, R35)
TAB_ACTIONS = ("tab_system", "tab_harness", "tab_wires", "tab_pin_matrix", "tab_preview")

#: The toolbar from left to right (None: a separator). Undo and Redo show their icon only (known
#: by their icon; the tooltip names what they undo): a pair, never one with a text and one
#: without (POL-02). Undo, Redo and Check stay in their place on every tab.
TOOLBAR: tuple[str | None, ...] = (
    "undo",
    "redo",
    None,
    "check",
    "export",
    None,
    "add_connector",
    "add_splice",
    "add_solder_joint",
    "wire",
    "connect_pins",
    None,
    "block_diagram",
)

ICON_ONLY_TOOLS = ("undo", "redo")

#: The tools of the harness: the System tab does not show them (the diagram has its own toolbar
#: under the tabs, and two "Export" buttons that do different things would sit on one screen).
HARNESS_TOOLS = (
    "export",
    "add_connector",
    "add_splice",
    "add_solder_joint",
    "wire",
    "connect_pins",
    "block_diagram",
)

#: The tools of the toolbar that act on the diagram on the System tab: there they are at the
#: right of the tab bar, and the toolbar steps aside (VIS10-02).
SYSTEM_TOOLS = ("undo", "redo", "check")

#: The toolbar buttons that show their icon only when the toolbar is too narrow for all texts, in
#: the order they lose their text: the least needed first.
COMPACT_TOOLS = ("add_splice", "add_solder_joint", "connect_pins", "block_diagram")


def _tool_width(button: QToolButton, text: bool) -> int:
    """The width `button.sizeHint()` has with its text beside the icon, or with its icon only
    (the computation of `QToolButton::sizeHint`), whatever it shows now."""
    opt = QStyleOptionToolButton()
    button.initStyleOption(opt)
    width = opt.iconSize.width()
    height = opt.iconSize.height()
    if text:
        fm = button.fontMetrics()
        size = fm.size(Qt.TextFlag.TextShowMnemonic, button.text())
        width += 4 + size.width() + 2 * fm.horizontalAdvance(" ")
        height = max(height, size.height())
        opt.toolButtonStyle = Qt.ToolButtonStyle.ToolButtonTextBesideIcon
    else:
        opt.toolButtonStyle = Qt.ToolButtonStyle.ToolButtonIconOnly
        opt.text = ""
    hint = button.style().sizeFromContents(
        QStyle.ContentsType.CT_ToolButton, opt, QSize(width, height), button
    )
    return hint.width()


class WindowActions(DialogCommands):
    # ---- actions ----------------------------------------------------------------------------
    def _action(
        self,
        key: str,
        slot: Callable[[], object],
        shortcut: QKeySequence.StandardKey | str | None = None,
    ) -> QAction:
        """The action `key`; its text and tooltip are those of `S.ACTIONS`."""
        text, tip = S.ACTIONS[key]
        act = QAction(text, self)
        act.setObjectName(f"action_{key}")
        if shortcut is not None:
            act.setShortcut(QKeySequence(shortcut))
        if tip:  # a tooltip only: a status tip would erase the message of the status bar
            act.setToolTip(tip)
        act.triggered.connect(lambda _checked=False: slot())
        if key in ACTION_ICONS:
            act.setIcon(icon(ACTION_ICONS[key]))
        self.actions_[key] = act
        return act

    def _make_actions(self) -> None:
        sk = QKeySequence.StandardKey
        a = self._action
        a("new", self.ask_new, sk.New)
        a("open", lambda: self.open_file(), sk.Open)
        a("open_example", self.show_examples)
        a("block_diagram", self.open_project_diagram, "Ctrl+Shift+B")
        a("save", self.save, sk.Save)
        a("save_as", lambda: self.save_as(), sk.SaveAs)
        a("export", self.show_export, "Ctrl+E")
        a("export_project", self.show_export_project)
        a("project_report", self.show_project_report)
        a("retest", self.show_retest)
        a("project_diff", self.show_project_diff)
        a("compare_file", lambda: self.compare_file())
        a("close", self.close_harness, sk.Close)
        a("quit", self.close, sk.Quit)
        a("undo", self.undo, sk.Undo)
        a("redo", self.redo).setShortcuts(redo_keys())  # Ctrl+Y too under xcb (CHK-B06)
        a("add_connector", self.add_connector, "Ctrl+K")
        a("add_splice", self.add_splice, "Ctrl+J")
        a("add_solder_joint", self.ask_solder_joint)
        a("split_wire", self.split_wire)
        a("library", self.show_library, "Ctrl+L")
        a("devices", self.show_devices)
        a("save_device", lambda: self.save_as_device())
        wire = a("wire", self.start_wire, "W")
        # one key without a modifier: it acts on the canvas only, so that W can be typed in a
        # table cell or a field
        wire.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.canvas.addAction(wire)
        # the button is pressed while wire mode is on: the mode is always visible (UX-CANVAS-03)
        wire.setCheckable(True)
        self.canvas.wire_mode_changed.connect(wire.setChecked)
        a("connect_signals", self.connect_by_signals)
        a("connect_pins", lambda: self.connect_pins())
        # Ctrl+G: the usual key of Group; it acts on the wires selected on the canvas or in the
        # Wires tab (two at least, else the status bar says so)
        a("group_cable", lambda: self.group_wires(bundle=False), "Ctrl+G")
        a("group_bundle", lambda: self.group_wires(bundle=True))
        a("ungroup_cable", self.ungroup_cable)
        # Copy, Cut and Paste: the keys act on the canvas only (and on what it holds); in a
        # text field or a table they keep their normal meaning
        for key, slot, keys in (
            ("copy", self.copy, sk.Copy),
            ("cut", self.cut, sk.Cut),
            ("paste", self.paste, sk.Paste),
        ):
            act = a(key, slot, keys)
            act.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.canvas.addAction(act)
            # the connection overview: Copy copies, Cut and Paste say why they change nothing
            # there (HF7-08), the same line as the menu
            self.overview.addAction(act)
            self.system.addAction(act)  # the block diagram of the System tab
        a("find", self.show_find, sk.Find)
        a("find_command", self.show_command_search, "Ctrl+Shift+P")
        # Ctrl+P: the key of "go to a file" of many editors; it works with no harness open too
        a("go_to", self.show_go_to, "Ctrl+P")
        a("rename_signal", self.show_rename_signal)
        a("delete", self.delete_selection, sk.Delete)
        a("select_all", self.select_all, sk.SelectAll)
        # the keyboard of the Harness tab (R109): Tab and Shift+Tab walk the connectors; they act
        # on the canvas only and are greyed without a connector, so that Tab still moves the
        # focus then (after the last connector it moves on from the canvas too)
        for key, back, walk_key in (
            ("next_connector", False, "Tab"),
            ("previous_connector", True, "Shift+Tab"),
        ):
            walk = a(key, lambda b=back: self.canvas.walk(b), walk_key)  # type: ignore[misc]
            walk.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self.canvas.addAction(walk)
        # zoom and fit of the canvas, from the keyboard too (AUD-60)
        zoom_in = a("zoom_in", lambda: self.zoom("in"), ZOOM_KEYS["zoom_in"])
        # Ctrl+= too: the + of many keyboards needs Shift
        zoom_in.setShortcuts([QKeySequence(ZOOM_KEYS["zoom_in"]), QKeySequence("Ctrl+=")])
        a("zoom_out", lambda: self.zoom("out"), ZOOM_KEYS["zoom_out"])
        a("fit", lambda: self.zoom("fit"), ZOOM_KEYS["fit"])
        # the blocks of the canvas in three columns, near, joints, far (R104 TPL-20)
        a("arrange", self.arrange_blocks, "Ctrl+Shift+A")
        # the connection overview in place of the wire canvas (R102): a check item, on or off
        a("connection_overview", self.show_overview).setCheckable(True)
        self._make_tab_actions()
        a("check", self.show_check, "Ctrl+R")
        a("check_icd", lambda: self.check_icd())
        a("config", self.show_config)
        a("types", lambda: self.show_types())
        a("standards", lambda: self.show_standards())
        # Ctrl+,: the key of Preferences of many programs on Linux and Windows
        a("preferences", lambda: self.show_preferences(), "Ctrl+,")
        a("requirements", lambda: self.show_requirements())
        a("change_register", lambda: self.show_change_register())
        a("project_parts", lambda: self.show_project_parts())
        a("help", lambda: self.show_manual(), sk.HelpContents)
        # F1 in the other windows of the Workbench: the manual at the part about that window
        HelpKey(self, self.show_manual)
        a("about", self.show_about)
        # REC-20: the row Open example… / User manual of the start card, hidden or shown again
        learn = a("learn_row", lambda: self.start_card.set_learn_hidden(not learn.isChecked()))
        learn.setCheckable(True)
        learn.setChecked(not learn_hidden())
        self.start_card.learn_hidden_changed.connect(lambda hidden: learn.setChecked(not hidden))
        a("import_tool", lambda: tool_import_gui.import_harness(self))
        a("import_templates", lambda: tool_import_gui.import_templates(self))
        self.import_menu = QMenu(S.MENU_IMPORT, self)
        self.import_menu.setObjectName("menu_import")
        for key in ("import_tool", "import_templates"):
            self.import_menu.addAction(self.actions_[key])
        imports = self.import_menu.menuAction()
        imports.setObjectName("action_import")
        imports.setIcon(icon(ACTION_ICONS["import"]))
        self.actions_["import"] = imports
        self.recent_menu = QMenu(S.OPEN_RECENT, self)
        self.recent_menu.setObjectName("menu_open_recent")
        recent = self.recent_menu.menuAction()
        recent.setObjectName("action_open_recent")
        recent.setIcon(icon(ACTION_ICONS["open_recent"]))
        self.actions_["open_recent"] = recent
        stack = self.store.undo_stack
        for signal in (
            stack.canUndoChanged,
            stack.canRedoChanged,
            stack.undoTextChanged,
            stack.redoTextChanged,
        ):
            signal.connect(lambda *_a: self._update_undo())
        self.diagram_menu = QMenu(S.MENU_DIAGRAM, self)
        self.diagram_menu.setObjectName("menu_diagram")
        self.diagram_menu.aboutToShow.connect(self._fill_diagram_menu)

    def _make_tab_actions(self) -> None:
        """View > System, Harness, Wires, Pin matrix and Preview, with Ctrl+1 to Ctrl+5 in the
        order of the tabs (roadmap R35, REQ-REACH-02 of 5.3): a tab can be reached from the
        menu bar, by a key and by Find command, not only by a click on the tab bar. The text and
        the icon are those of the tab, so a renamed tab renames its entry."""
        for n, key in zip(range(self.tabs.count()), TAB_ACTIONS, strict=True):
            page = self.tabs.widget(n)
            label = self.tabs.tabText(n)
            act = QAction(icon(ACTION_ICONS[key]), label, self)
            act.setObjectName(f"action_{key}")
            act.setShortcut(QKeySequence(f"Ctrl+{n + 1}"))
            act.setToolTip(S.TAB_ACTION_TIP.format(tab=label.replace("&", "")))
            act.triggered.connect(lambda _checked=False, p=page: self.go_to_tab(p))
            self.actions_[key] = act

    def show_preferences(self) -> QWidget:
        """Edit > Preferences…: the colour scheme, the text size, your name and the folders of
        the person on this computer (`hds.gui.preferences_dialog`); a new team standards folder
        reaches the Team standards window at once."""
        from hds.gui.preferences_dialog import PreferencesDialog

        def make() -> PreferencesDialog:
            d = PreferencesDialog(learn_hidden, self.start_card.set_learn_hidden, self)
            self.start_card.learn_hidden_changed.connect(lambda _h: d.refresh())
            d.standards_changed.connect(lambda _f: self._standards_follow())
            return d

        return self._dialog("preferences", make)

    def _standards_follow(self) -> None:
        standards = self.dialogs.get("standards")
        reload = getattr(standards, "reload", None)
        if callable(reload):
            reload()

    def go_to_tab(self, page: QWidget) -> None:
        """Show the tab `page` and put the keyboard focus into it (the canvas, the table, the
        diagram), so that the next key acts there and not on the tab bar (UX-CANVAS-01)."""
        self.tabs.setCurrentWidget(page)
        target: QWidget | None = None
        if page is self.system:
            canvas = self.system.canvas
            target = canvas if canvas is not None else self.system.note_button
        elif page is self.harness_page:
            if self.harness_page.currentWidget() is self.canvas:
                target = self.canvas
            elif self.harness_page.currentWidget() is self.overview:
                target = self.overview
            elif self.start_card.focus_first():
                return  # the recent list has it: Enter opens the last work
            else:
                # no recent work: its first button (New…), never the unnamed page (HF7-25)
                target = first_stop(self.start_card)
        elif page is self.wires:
            target = self.wires.view
        elif page is self.pin_matrix:
            target = self.pin_matrix.view
        elif page is self.preview:
            target = self.preview.svg_widget
        if target is None or not target.isVisible():
            target = page  # the Preview while it draws: it passes the focus on when it shows
        target.setFocus(Qt.FocusReason.ShortcutFocusReason)

    def focus_inspector(self) -> bool:
        """Enter on the canvas: the focus to the first field of the Inspector (R109); the status
        bar says so when the selection has none."""
        if self.inspector.isVisible() and self.inspector.focus_first():
            return True
        self.show_message(S.HKEY_NOTHING_TO_EDIT)
        return False

    def focus_work(self) -> None:
        """Esc in a field of the Inspector: back to the canvas (or the connection overview)
        of the Harness tab, or to the view of the tab that shows (R109)."""
        page = self.tabs.currentWidget()
        if page is not None:
            self.go_to_tab(page)

    def _make_menus(self) -> None:
        bar = self.menuBar()
        groups: dict[str, list[str | None]] = {
            S.MENU_FILE: [
                "new",
                "open",
                "open_example",
                "open_recent",
                "import",
                "block_diagram",
                "close",
                "save",
                "save_as",
                "export",
                "export_project",
                "project_report",
                "retest",
                "project_diff",
                "compare_file",
                None,
                "quit",
            ],
            # Edit: change what is there; Insert: add parts and wires; View: the zoom (POL-09,
            # Burki's choice 2026-12-16). The keys are the same in every menu.
            S.MENU_EDIT: [
                "undo",
                "redo",
                None,
                "cut",
                "copy",
                "paste",
                "delete",
                None,
                "select_all",
                "find",
                "go_to",
                "rename_signal",
                None,
                "next_connector",
                "previous_connector",
                None,
                "preferences",  # of the person, not of the project (Design > Config…)
            ],
            S.MENU_INSERT: [
                "add_connector",
                "add_splice",
                "add_solder_joint",
                None,
                "library",
                "devices",
                "save_device",
                None,
                "wire",
                "connect_signals",
                "connect_pins",
                None,
                "split_wire",
                "group_cable",
                "group_bundle",
                "ungroup_cable",
            ],
            # View: each tab (Ctrl+1 to Ctrl+5), then the zoom (R35, REQ-REACH-02)
            S.MENU_VIEW: [
                *TAB_ACTIONS,
                None,
                "connection_overview",
                None,
                "zoom_in",
                "zoom_out",
                "fit",
                None,
                "arrange",
            ],  # fmt: skip
            S.MENU_DESIGN: [
                *("check", "check_icd", "config", "types", "standards", "requirements"),
                "project_parts",
                "change_register",
            ],
            S.MENU_HELP: ["find_command", None, "help", "learn_row", "about"],
        }
        for title, keys in groups.items():
            if title == S.MENU_HELP:  # the block diagram of the System tab before Help
                bar.addMenu(self.diagram_menu)
            menu = bar.addMenu(title)
            for key in keys:
                if key is None:
                    menu.addSeparator()
                else:
                    menu.addAction(self.actions_[key])
        self.actions_["check"].setText(S.CHECK_MENU)
        self.actions_["check"].setIconText(S.CHECK_ICON_TEXT)

    def _make_toolbar(self) -> None:
        bar = QToolBar(S.TOOLBAR)
        bar.setObjectName("main_toolbar")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        theme = current_theme()
        self.file_label = FileLabel()
        self.file_label.setObjectName("file_label")
        self.file_label.setContentsMargins(theme.space(4), 0, theme.space(12), 0)
        mark(self.file_label, "heading")
        bar.addWidget(self.file_label)
        # the toolbar in its order; a separator is an action of the toolbar only
        self._tool_order = []
        for key in TOOLBAR:
            act = bar.addSeparator() if key is None else self.actions_[key]
            if key is not None:
                bar.addAction(act)
            self._tool_order.append(act)
        self.actions_["export"].setIconText(S.EXPORT_ICON_TEXT)
        self.actions_["block_diagram"].setIconText(S.BLOCKS_ICON_TEXT)
        self.actions_["add_solder_joint"].setIconText(S.JOINT_ICON_TEXT)
        self.actions_["connect_pins"].setIconText(S.CONNECT_PINS_ICON_TEXT)
        for key in ICON_ONLY_TOOLS:
            button = bar.widgetForAction(self.actions_[key])
            if isinstance(button, QToolButton):
                button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.addToolBar(bar)
        self.toolbar = bar
        bar.installEventFilter(self)
        # Undo, Redo and Check of the System tab at the right of the tab bar (VIS10-02)
        for key in SYSTEM_TOOLS:
            self.tab_corner.add_tool(self.actions_[key], key not in ICON_ONLY_TOOLS, bar.iconSize())
        name_controls(self.tab_corner.tools)

    def _fit_tools_to_tab(self) -> None:
        """The harness tools on the harness tabs only (POL-01). On the System tab the toolbar
        steps aside and Undo, Redo and Check, which act on the diagram there, are at the right
        of the tab bar (VIS10-02): the diagram gets the height of one bar. The actions stay in
        the menus and keep their keys; only their toolbar buttons step aside."""
        bar = getattr(self, "toolbar", None)
        if bar is None:
            return
        system = self.tabs.currentWidget() is self.system
        if bar.isVisibleTo(self) == system:
            bar.setVisible(not system)
        if self.tab_corner.tools.isVisibleTo(self.tab_corner) != system:
            self.tab_corner.tools.setVisible(system)
        hidden = {self.actions_[k] for k in HARNESS_TOOLS} if system else set()
        shown = set(bar.actions())
        changed = False
        for act in self._tool_order:
            if act in hidden and act in shown:
                bar.removeAction(act)
                shown.discard(act)
                changed = True
        # from the right: the action after each one is in the toolbar when it goes in
        for i in range(len(self._tool_order) - 1, -1, -1):
            act = self._tool_order[i]
            if act.isSeparator() or act in hidden or act in shown:
                continue
            after = next((a for a in self._tool_order[i + 1 :] if a in shown), None)
            if after is None:
                bar.addAction(act)
            else:
                bar.insertAction(after, act)
            shown.add(act)
            changed = True
        # a separator shows when a button shows on each side of it
        groups: list[list[QAction]] = [[]]
        seps: list[QAction] = []
        for act in self._tool_order:
            if act.isSeparator():
                seps.append(act)
                groups.append([])
            else:
                groups[-1].append(act)
        for i, sep in enumerate(seps):
            left = any(a not in hidden for g in groups[: i + 1] for a in g)
            right = any(a not in hidden for g in groups[i + 1 :] for a in g)
            sep.setVisible(left and right)
        if changed:
            name_controls(bar)
            self._fit_file_label()

    def _fit_file_label(self) -> int:
        """Leave the buttons of the toolbar their whole width; the file name gets the rest.
        When the buttons with their texts leave the name less than its whole width (a long name,
        a large text size, a small screen), the buttons of `COMPACT_TOOLS` but the last show
        their icon only, one after the other in that order, until the name fits; when even its
        shortest width does not fit, the last one too (the tooltip and the accessible name keep
        the text). Returns the width for the name."""
        bar = self.toolbar
        layout = bar.layout()
        if layout is None:
            return 0
        style = bar.style()
        m = layout.contentsMargins()
        fixed = layout.spacing() * len(bar.actions()) + m.left() + m.right()
        fixed += style.pixelMetric(QStyle.PixelMetric.PM_ToolBarExtensionExtent, None, bar)
        fixed += 2 * style.pixelMetric(QStyle.PixelMetric.PM_ToolBarFrameWidth, None, bar)
        compact = [
            b
            for k in COMPACT_TOOLS
            if isinstance(b := bar.widgetForAction(self.actions_[k]), QToolButton)
        ]
        # the width of each compact button with its text and with its icon only
        full = [_tool_width(b, text=True) for b in compact]
        bare = [_tool_width(b, text=False) for b in compact]
        others = sum(
            w.sizeHint().width()
            for a in bar.actions()
            if (w := bar.widgetForAction(a)) is not None
            and w is not self.file_label
            and w not in compact
        )
        room = bar.width() - fixed - others - sum(full)
        icon_only = 0  # how many of `compact` show their icon only
        # the whole file name first: all but the last of `compact` (Block diagram) may give their
        # text for it; then the shortest name: the last one too
        whole = QLabel.sizeHint(self.file_label).width()
        shortest = self.file_label.minimumSizeHint().width()
        for need, most in ((whole, len(compact) - 1), (shortest, len(compact))):
            while room < need and icon_only < most:
                room += full[icon_only] - bare[icon_only]
                icon_only += 1
        restyled = False
        for i, b in enumerate(compact):
            wanted = (
                Qt.ToolButtonStyle.ToolButtonIconOnly
                if i < icon_only
                else Qt.ToolButtonStyle.ToolButtonTextBesideIcon
            )
            if b.toolButtonStyle() != wanted:
                b.setToolButtonStyle(wanted)
                restyled = True
        used = fixed + sum(
            w.sizeHint().width()
            for a in bar.actions()
            if (w := bar.widgetForAction(a)) is not None and w is not self.file_label
        )
        room = max(bar.width() - used, 0)
        if room != self.file_label.room:
            self.file_label.room = room
            self.file_label.updateGeometry()
            restyled = True
        if restyled:  # place the buttons and the name now, not after more event passes
            layout.invalidate()
            layout.activate()
        return room

    def _update_undo(self) -> None:
        """Undo and Redo of the harness, or of the diagram while the System tab shows it."""
        with contextlib.suppress(RuntimeError):  # a stack that Qt is taking down at exit
            self._set_undo()

    def _set_undo(self) -> None:
        stack = self._undo_stack()
        undo, redo = self.actions_["undo"], self.actions_["redo"]
        undo.setEnabled(stack.canUndo())
        redo.setEnabled(stack.canRedo())
        undo.setToolTip(S.UNDO_TIP.format(what=stack.undoText()).strip())
        redo.setToolTip(S.REDO_TIP.format(what=stack.redoText()).strip())

    def _fill_diagram_menu(self) -> None:
        menu = self.diagram_menu
        menu.clear()
        if self.system.editor is not None:
            self.system.editor.fill_menu(menu)
        elif self.system.folder is not None:
            # a project with no diagram yet: the way to one, never an empty menu (HF4-21)
            create = menu.addAction(S.SYS_CREATE, self.system.create_diagram)
            create.setObjectName("menu_diagram_create")
            create.setToolTip(S.SYS_CREATE_MENU_TIP)
            menu.addSeparator()
            menu.addAction(self.actions_["types"])

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The windows that the menus of the main window open: Add connector, Check, Check against ICD,
Find, Find command, Go to, Project report, Export, Config, Types, Standards, the library, the
devices, the requirements, the user manual (F1) and About. Each opens through the registry of
`WindowBase._dialog`: one window per key, shown again when it is open (a layer of
`hds.gui.main_window.MainWindow`, see `hds.gui.window_base`)."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import QWidget

from hds import project_rename
from hds.block_outputs import item_key
from hds.blocks import FILE_NAME as BLOCKS_FILE
from hds.blocks import BlocksError, Diagram, blocks_path, load_blocks
from hds.config import ConfigError, library_folder
from hds.device_pins import ProjectPins
from hds.free_pins import block_names
from hds.gui import graphviz_check
from hds.gui import strings as S
from hds.gui.a11y import status_hushed
from hds.gui.add_connector_dialog import AddConnectorDialog
from hds.gui.check_dialog import CheckDialog
from hds.gui.command_search import CommandSearch
from hds.gui.commands import split_id
from hds.gui.config_dialog import ConfigDialog
from hds.gui.device_window import DeviceWindow
from hds.gui.dialogs import Dialog, ReportDialog, TextDialog, about_text, document_view
from hds.gui.edit_commands import EditCommands
from hds.gui.edit_dialogs import FIND_DIAGRAM, FIND_HARNESS, FIND_NO_DIAGRAM, FindDialog
from hds.gui.export_dialog import ExportDialog
from hds.gui.fill_count import window_goes_first
from hds.gui.go_to import GoToDialog, Target, harness_files, project_targets
from hds.gui.icd_dialog import IcdDialog, ask_icd_file
from hds.gui.library_window import LibraryWindow
from hds.gui.lookup import Found
from hds.gui.manual_window import TAB_TOPICS, ManualWindow, Topic
from hds.gui.project_export_dialog import ProjectExportDialog
from hds.gui.report_dialog import ProjectReportDialog
from hds.gui.start_card import OPEN_ERRORS
from hds.gui.window_header import AboutHeader
from hds.library import Library, load_library
from hds.meta import meta_path_for
from hds.reqs import KnownRequirements, RequirementsError, load_requirements
from hds.yaml_writer import rename_reqs

# The time limit of the start check of Graphviz (it runs in the window thread; asked twice at
# most, DOTSTOP-04)
GRAPHVIZ_CHECK_S = 2.0


class DialogCommands(EditCommands):
    def show_check(self) -> CheckDialog | ReportDialog:
        """Check (Ctrl+R): the rules of the harness, or the check of the block diagram while the
        System tab shows it."""
        if (editor := self.diagram_editor()) is not None:
            return editor.show_check()
        self.commit_edits()  # check what the person sees (a refused value is in the message)

        def make() -> CheckDialog:
            d = CheckDialog(self.store, lambda: self.config_dir, self)
            d.show_items.connect(self.show_items)
            self._main_keys(d, ("save", "go_to", "find"))
            return d

        dialog = self._dialog("check", make)
        assert isinstance(dialog, CheckDialog)
        return dialog

    def _main_keys(self, window: QWidget, keys: Sequence[str]) -> None:
        """HF6-16: the keys of the main window actions `keys` (Save, Go to, Find) work in the
        window `window` too, so that Ctrl+S after a waiver in the Check window saves it."""
        for key in keys:
            action = self.actions_[key]
            for keys_ in action.shortcuts():
                QShortcut(keys_, window, action.trigger)

    def check_icd(self, path: str | Path | None = None) -> IcdDialog | None:
        """Design > Check against ICD…: ask for the ICD file (`path` skips the question) and
        check the harness against it in the ICD window. None when the person cancels."""
        self.commit_edits()  # check what the person sees
        if path is None:
            start = self.store.path.parent if self.store.path is not None else None
            chosen = ask_icd_file(self, start)
            if chosen is None:
                return None
            path = chosen

        def make() -> IcdDialog:
            d = IcdDialog(self.store, lambda: self.config_dir, self)
            d.show_items.connect(self.show_items)
            return d

        dialog = self._dialog("check_icd", make)
        assert isinstance(dialog, IcdDialog)
        dialog.run(Path(path))
        return dialog

    def compare_file(self, path: str | Path | None = None) -> Dialog | None:
        """File > Compare with file… (REC-19): ask for the other harness file (`path` skips the
        question) and compare the open harness with it, as `diff` does. None on Cancel."""
        from hds.gui.compare_dialog import CompareDialog, ask_compare_file

        self.commit_edits()  # compare what the person sees
        if path is None:
            path = ask_compare_file(self, self.store.path.parent if self.store.path else None)
            if path is None:
                return None

        def make() -> CompareDialog:
            d = CompareDialog(self.store, lambda: self.config_dir, self)
            d.show_items.connect(self.show_items)
            return d

        dialog = self._dialog("compare_file", make)
        assert isinstance(dialog, CompareDialog)
        dialog.run(Path(path))
        return dialog

    def show_find(self) -> FindDialog:
        """Edit > Find (Ctrl+F): one window that follows the shown tab. It finds in the harness,
        or in the block diagram while the System tab shows (roadmap R44)."""

        def make() -> FindDialog:
            d = FindDialog(self.store, self, self.find_scope, self.find_in_diagram)
            d.show_items.connect(self.show_items)
            d.show_keys.connect(self.show_diagram_items)
            return d

        dialog = self._dialog("find", make)
        assert isinstance(dialog, FindDialog)
        return dialog

    def find_scope(self) -> str:
        """What Find searches now: the block diagram while the System tab shows (nothing while
        the project has no diagram yet), else the harness."""
        if self.tabs.currentWidget() is not self.system:
            return FIND_HARNESS
        return FIND_DIAGRAM if self.diagram_editor() is not None else FIND_NO_DIAGRAM

    def find_in_diagram(self, text: str) -> list[Found]:
        editor = self.diagram_editor()
        return [] if editor is None else editor.find_text(text)

    def show_diagram_items(self, keys: list[str], what: str = "") -> bool:
        """Select the items `keys` of the block diagram and show them (Find on the System tab).
        The System tab stays; an item that is gone says so in the status bar. `what`: the words
        for the first item when not its name (a port row selects its block: "port J2 of OBC",
        so that two ports of one block do not both sound like "Selected OBC.", A11Y3-01)."""
        editor = self.diagram_editor()
        said = editor.last_message if editor is not None else ""
        shown = [] if editor is None else editor.show_keys(keys)
        if not shown:
            self.show_message(S.NOT_IN_DIAGRAM)
            return False
        more = S.AND_MORE.format(n=len(shown) - 1) if len(shown) > 1 else ""
        first = what if what and shown[0] == keys[0] else shown[0].partition(":")[2]
        text = S.SELECTED.format(what=first, more=more)
        if editor is not None and editor.last_message != said:
            # what the editor said on the way (a folded subsystem unfolded): kept (HF5-24)
            text = f"{text} {editor.last_message}"
        self.show_message(text)
        return True

    def _refresh_find(self) -> None:
        """The open Find window follows the tab and the diagram that it shows."""
        dialog = getattr(self, "dialogs", {}).get("find")
        if isinstance(dialog, FindDialog) and dialog.isVisible():
            dialog.search()

    def show_command_search(self) -> CommandSearch:
        """Help > Find command… (Ctrl+Shift+P): every command of the menus by its name (POL-05).
        The commands are read from the menus each time it opens."""
        self.commit_edits()

        def make() -> CommandSearch:
            return CommandSearch(self.menuBar(), self)

        dialog = self._dialog("find_command", make)
        assert isinstance(dialog, CommandSearch)
        return dialog

    # ---- Edit > Go to… (Ctrl+P, roadmap R76) -----------------------------------------------
    def show_go_to(self) -> GoToDialog:
        """Edit > Go to… (Ctrl+P): a harness, block, link, subsystem or requirement ID of the
        project by its name. The list is read from the project folder each time it opens."""
        self.commit_edits()

        def make() -> GoToDialog:
            ways = [self.actions_[k] for k in ("open", "block_diagram") if k in self.actions_]
            return GoToDialog(
                self.go_to_index,
                self.go_to_target,
                self,
                ways,
                diagram_first=lambda: self.tabs.currentWidget() is self.system,
            )

        dialog = self._dialog("go_to", make)
        assert isinstance(dialog, GoToDialog)
        return dialog

    def window_project(self) -> Path | None:
        """The project of Go to…, Export project… and Project report… (one rule, HF5-26): the
        project of the System tab while it shows, else the folder of the open harness, else the
        project of the System tab (None: no project)."""
        if self.tabs.currentWidget() is self.system and self.system.folder is not None:
            return Path(self.system.folder)
        folder = self.project_folder() or self.system.folder
        return Path(folder) if folder is not None else None

    def go_to_folder(self) -> Path | None:
        """The project of Go to… (`window_project`, resolved)."""
        folder = self.window_project()
        return folder.resolve() if folder is not None else None

    def _shown_diagram(self, folder: Path) -> Diagram | None:
        """The block diagram of the System tab when it is the one of `folder` (as it is now,
        saved at each change)."""
        shown = self.system.folder
        if shown is None or Path(shown).resolve() != folder:
            return None
        editor = self.system.editor
        return editor.diagram if editor is not None else None

    def go_to_index(self) -> tuple[Path | None, list[Target]]:
        """The project folder of Go to… and its rows (`hds.gui.go_to.project_targets`)."""
        self._go_to_warm.wait()  # what a worker made is taken, one that did not start is off
        folder = self.go_to_folder()
        if folder is None:
            return None, []
        diagram = self._shown_diagram(folder)
        built: dict[str, tuple[str, ...]] = {}
        editor = self.system.editor
        # what the worker reads after a save is waited for (PR919-01)
        v = None
        if editor is not None and editor.verification is not None:
            v = editor.harness_verification()
        if diagram is not None and v is not None:
            built = {p.interface.id: tuple(p.harnesses) for p in v.planned}
        if diagram is None and blocks_path(folder).is_file():
            try:
                diagram = load_blocks(blocks_path(folder), self.types if self.config_dir else None)
            except (OSError, BlocksError):
                diagram = None  # the System tab says why; the harnesses are still listed
        known: KnownRequirements | None = None
        try:
            known = load_requirements(self.config_dir or folder / "config")
        except RequirementsError:
            known = None  # Design > Requirements… says why
        pins = self.project_pins(folder)
        cache = self._go_to_cache
        return folder, project_targets(folder, diagram, known, built, self.store.path, pins, cache)

    def warm_go_to(self) -> None:
        """The System tab read the harnesses of a big folder: a worker makes the pins of the
        project, reads the harnesses and makes the rows that Go to… asks next (SPD-01)."""
        editor = self.system.editor
        pins = editor.pins_work() if editor is not None else None
        if editor is None or pins is None:
            return
        folder, cache = Path(editor.folder), self._go_to_cache

        def work() -> None:
            made = pins()
            cache.harnesses(folder, harness_files(folder), between=window_goes_first)
            cache.pin_rows(folder, made)

        self._go_to_warm.start(work)

    def project_pins(self, folder: Path) -> ProjectPins | None:
        """The pins of every device of the project `folder` for Go to… (R155): those of the
        System tab when it shows the folder, else read here (a harness is read again only when
        it changed). None while a harness cannot be read: the System tab, Check and Pins of
        OBC… say why."""
        editor = self.system.editor
        if self._shown_diagram(folder) is not None and editor is not None:
            return editor.project_pins()
        try:
            views = self._pin_views.load(folder)
            key = tuple((name, id(view)) for name, view in views)
            return self._pin_cache.of(folder, views, block_names(folder), key)
        except (OSError, ValueError):
            return None

    def go_to_target(self, folder: Path, target: Target) -> bool:
        """Go to the row `target` of Go to… in the project folder `folder`: open its harness
        (with its items selected), show its items on the System tab, or open Design >
        Requirements… for a requirement that no item names; a device pin opens Pins of OBC…
        (R155), a row Pins of IF-5 the window of that link (R202)."""
        if len(target.pin) == 3 and self._go_to_pin(folder, target):
            return True  # else (no block diagram) the harness of the pin, as a connector row
        if target.link:  # Pins of IF-5… (R202): the link selected, then its window
            if not self._go_to_diagram(folder, list(target.keys)):
                return False
            editor = self.system.editor
            return editor is not None and editor.show_link_pins(target.link) is not None
        if target.path is not None and target.said:  # a signal or part row: say what it is,
            with status_hushed():  # not the long Opened line (A11Y-85)
                gone = self._go_to_harness(target.path, list(target.items))
            if gone:
                self.show_message(target.said)
            return gone
        if target.path is not None:
            return self._go_to_harness(target.path, list(target.items))
        if target.keys:
            return self._go_to_diagram(folder, list(target.keys))
        return self.show_requirements() is not None

    def _go_to_harness(self, path: Path, items: list[str]) -> bool:
        if not path.is_file():
            self.show_message(S.GO_TO_GONE.format(where=path.name))
            return False
        now = self.store.path
        if now is None or now.resolve() != path.resolve():
            if not self.open_file(path):
                return False
        else:
            self.show_message(S.GO_TO_IS_OPEN.format(name=path.name))
        if items:
            return self.show_items(items)
        self.store.select([])  # a row with no item: no item of a harness before (CHKG-13)
        self.tabs.setCurrentWidget(self.harness_page)
        self.canvas.setFocus()
        return True

    def _go_to_pin(self, folder: Path, target: Target) -> bool:
        """Pins of the device of `target` on the System tab of `folder`, with its pin chosen
        (False: the folder has no block diagram that can be shown)."""
        device, connector, pin = target.pin
        if self._shown_diagram(folder) is None and (
            not blocks_path(folder).is_file() or self.show_block_diagram(folder) is None
        ):
            return False
        self.tabs.setCurrentWidget(self.system)
        editor = self.system.editor
        if editor is None:
            return False
        if any(b.name == device for b in editor.diagram.blocks):
            editor.show_keys([item_key("block", device)])  # a device named only by a harness: none
        return editor.show_device_pins(device, (connector, pin)) is not None

    def show_in_harness(self, path: Path, items: list[str]) -> bool:
        """Open the harness `path` with `items` selected (a row of Pins of OBC…, R155), after
        the question about unsaved work."""
        return self._go_to_harness(Path(path), items)

    def _go_to_diagram(self, folder: Path, keys: list[str]) -> bool:
        before = self.system.folder
        if self._shown_diagram(folder) is None and self.show_block_diagram(folder) is None:
            self.show_message(S.GO_TO_NO_DIAGRAM.format(folder=folder))
            return False
        self.tabs.setCurrentWidget(self.system)
        if not self.show_diagram_items(keys):
            return False
        if before is not None and Path(before).resolve() != folder:
            # the System tab changed project: say so after what was selected (HF5-26)
            self.show_message(
                S.GO_TO_SWITCHED.format(
                    shown=self.statusBar().currentMessage(), now=folder.name, was=Path(before).name
                )
            )
        editor = self.system.editor
        if editor is not None:
            editor.canvas.setFocus()  # the next key acts on the diagram
        return True

    def check_graphviz(self) -> bool:
        """Ask whether Graphviz `dot` runs, here and now; the start card says so when it does
        not (Preview and Export cannot draw), or that it did not answer (DOTSTOP-04: not that it
        is missing). The start asks with `check_graphviz_later`."""
        self.graphviz_asked += 1  # an answer of a check asked before is old now
        found = graphviz_check.state(timeout=GRAPHVIZ_CHECK_S)
        # a folder whose name Graphviz cannot read is named on the card (R217)
        return self._graphviz_found(found, graphviz_check.start_text(found, GRAPHVIZ_CHECK_S))

    def check_graphviz_later(self) -> None:
        """The check of the start, in a worker (WIN42-02): the window answers while `dot` is
        asked (two tries of up to 2 s each when it does not answer). The card says nothing about
        Graphviz until the answer comes; the Preview checks for itself in its worker."""
        self.graphviz_asked += 1
        self.graphviz_jobs.start(self.graphviz_asked, GRAPHVIZ_CHECK_S)

    def _graphviz_answered(self, number: int, found: str, text: str) -> None:
        if number == self.graphviz_asked:  # else a check asked since has answered or will
            self._graphviz_found(found, text)

    def _graphviz_found(self, found: str, text: str) -> bool:
        ok = found == graphviz_check.READY
        self.graphviz_checked = ok
        self.start_card.set_graphviz(ok, text)
        return ok

    def show_project_report(self) -> ProjectReportDialog:
        """File > Project report…: one .ods file on all harnesses of a folder (works without an
        open harness too)."""
        dialog = self._dialog(
            "project_report",
            lambda: ProjectReportDialog(self.store, self, project=self.window_project),
        )
        assert isinstance(dialog, ProjectReportDialog)
        return dialog

    def show_retest(self) -> Dialog:
        """File > Retest list… (R168): the tests of the harness in the editor against the plan
        that people filled in (`hds.gui.retest_dialog`); it writes only the new list."""
        from hds.gui.retest_dialog import RetestDialog

        return self._dialog(
            "retest",
            lambda: RetestDialog(
                self.store, lambda: document_view(self.store, self.config_dir), self
            ),
        )

    def show_project_diff(self) -> Dialog:
        """File > Changes in the project since… (R181): what changed in the project folder since
        a Git revision (`hds.gui.project_diff_dialog`); it writes only an export that is asked
        for. The folder: `window_project` (HF5-26)."""
        from hds.gui.project_diff_dialog import ProjectDiffDialog

        return self._dialog(
            "project_diff", lambda: ProjectDiffDialog(self.store, self.window_project, self)
        )

    def show_export_project(self) -> ProjectExportDialog:
        """File > Export project…: every harness of a folder whose outputs are not current (works
        without an open harness too). The folder: `window_project` (HF5-26)."""
        self.commit_edits()
        dialog = self._dialog(
            "export_project", lambda: ProjectExportDialog(self.store, self.window_project, self)
        )
        assert isinstance(dialog, ProjectExportDialog)
        return dialog

    def show_export(self) -> ExportDialog:
        self.commit_edits()
        dialog = self._dialog(
            "export",
            lambda: ExportDialog(self.store, lambda: self.config_dir, self, save=self.save),
        )
        assert isinstance(dialog, ExportDialog)
        return dialog

    def show_config(self) -> ConfigDialog:
        def make() -> ConfigDialog:
            d = ConfigDialog(
                self.config_dir,
                self,
                current=lambda: self.config_dir,
                project=self.library_project,  # config/ of it, proposed (REC-03)
            )
            d.folder_changed.connect(self.set_config_dir)
            d.config_written.connect(self._config_written)
            return d

        dialog = self._dialog("config", make)
        assert isinstance(dialog, ConfigDialog)
        return dialog

    def show_types(self) -> Dialog | None:
        """Design > Types of the project…: the block types, models, interface types and harness
        kinds of the project folder of the open harness (`hds.gui.types_dialog`). A rename can
        change the sidecar of the open harness, so unsaved work is saved first."""
        from hds.gui.types_dialog import TypesDialog

        folder = self.project_folder()
        if folder is None:
            folder = self.ask_project_folder()
            if folder is None:
                return None
        if not self.store.is_saved and self.store.path is not None:
            if not self.save():
                self.show_message(S.TYPES_SAVE_HARNESS)
                return None
        config = self.config_dir or Path(folder) / "config"
        old = self.dialogs.get("types")
        if isinstance(old, TypesDialog) and (old.folder, old.config_dir) != (Path(folder), config):
            if not old.close():  # a prefix typed for the other folder stays (HF7-07)
                return old
            del self.dialogs["types"]

        def make() -> Dialog:
            d = TypesDialog(Path(folder), config, self)
            d.changed.connect(lambda: self.types_written(d.config_dir))  # it may follow (R-02)
            return d

        dialog = self._dialog("types", make)
        if isinstance(dialog, TypesDialog):
            dialog.reload()
        return dialog

    def show_standards(self) -> Dialog:
        """Design > Team standards…: save the config folder as a team standard, or apply one to
        it (`hds.gui.standards_dialog`); after an apply the config is read again."""
        from hds.gui.standards_dialog import StandardsDialog

        def make() -> Dialog:
            d = StandardsDialog(lambda: self.config_dir, self)
            d.applied.connect(self.standard_applied)
            return d

        dialog = self._dialog("standards", make)
        if isinstance(dialog, StandardsDialog):
            dialog.reload()
        return dialog

    def standard_applied(self, config: object) -> None:
        """A standard was written into the config folder `config`: use it and read it again."""
        self.set_config_dir(config)
        self.types_written()

    def types_written(self, config: object = None) -> None:
        """The types of the project changed (`config/types.json`, maybe sidecars, the diagram):
        read the types, the open harness and the block diagram of the System tab again.
        `config`: the config folder that was written; with no config folder in use, the rules
        use it from now on (REC-04: the open harness kept the shipped types, its joints were
        named S1 and not SJ1, until the next open)."""
        if config is None and self.config_dir is None:  # Types… of the System tab
            project = self.project_folder()
            config = self.config_next_to(project / S.DEFAULT_FILE_NAME) if project else None
        if config is not None and self.takes_config(Path(str(config))):  # not another project's
            self.config_dir = Path(str(config))  # load_parts below reads it
        path = self.store.path
        if path is not None and self.store.disk_changed():
            # the rename wrote the sidecar: its values go into the open work, under the unsaved
            # edits, which stay (E2E-H-03: a reload dropped them and Undo, without a word)
            saved = self.store.is_saved
            if self.store.follow_sidecar():
                if not saved:
                    self.show_message(S.TYPES_FOLLOWED_OPEN.format(name=path.name))
            elif not saved:
                self.check_disk()  # the .yml changed too: the person chooses
            else:
                try:
                    self.store.reload()
                except OPEN_ERRORS as exc:
                    self.store.accept_disk(unread=True)  # Save still asks (E2E-H-11)
                    self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
        self.load_parts()  # after the sidecar: a renamed harness kind picks its files
        self.inspector.rebuild()
        if self.system.editor is not None:
            self.system.editor.types_changed()
        self._check_again()

    def _check_again(self) -> None:
        """The open Check window shows the result of a config that is gone: grey it and check
        again, as after an edit (CHK-A01)."""
        check = self.dialogs.get("check")
        if isinstance(check, CheckDialog) and check.isVisible():
            check.config_changed()

    def _config_written(self, folder: object) -> None:
        """The Config window wrote files of the config folder `folder`: read them again when the
        rules use it. With no config folder in use, the rules use this one at once (REC-03: the
        first values of a blank project were not used until Use folder, and Team standards
        refused to save)."""
        written = Path(str(folder))
        if self.takes_config(written):  # V645-R-02: not the folder of another project
            self.set_config_dir(written)
            self._check_again()
        elif self.config_dir is not None and written.resolve() == self.config_dir.resolve():
            self.load_parts()
            self._check_again()
        self.update_setup()  # the setup lines of the start card

    # ---- the setup lines of the start card (R75) ---------------------------------------------
    def update_setup(self) -> None:
        """Read again what the folder of the selected recent file has (start card)."""
        self.start_card.show_setup()

    def setup_config(self, folder: Path, key: str = "") -> ConfigDialog:
        """A button of the start card: the Config window with `config/` of `folder` in its
        folder field (made only when the person writes), at `key` when given."""
        dialog = self.show_config()
        dialog.folder.edit.setText(str(folder / "config"))
        if key:
            dialog.key.setCurrentText(key)
            dialog.value.setFocus()
        return dialog

    def setup_diagram(self, folder: Path) -> None:
        """A button of the start card: an empty block diagram in `folder`, on the System tab."""
        self.create_project_diagram(folder)
        self.update_setup()

    # ---- Add connector and the connector library --------------------------------------------
    #: the library that Add connector lists: (folder, state of its files) and the library read
    _library_read: tuple[tuple[Path, tuple[tuple[str, int, int], ...]], Library] | None = None

    def add_connector(self) -> AddConnectorDialog | None:
        """Insert > Add connector: a new connector, or one of the connector library. None (no
        window) on the connection overview, which writes nothing (HF8-09)."""
        if self._refused_on_overview("add_connector"):
            return None

        def make() -> AddConnectorDialog:
            d = AddConnectorDialog(
                self.store,
                self,
                parts=lambda: self.parts,
                library=self.connector_library,
                refused=lambda: self._refused_on_overview("add_connector"),  # FU-02
            )
            d.library_requested.connect(self.show_library)
            return d

        dialog = self._dialog("add_connector", make)
        assert isinstance(dialog, AddConnectorDialog)
        return dialog

    def connector_library_folder(self) -> Path | None:
        """The folder of the connector library: the one of the Connector library window when
        the person chose one there, else the one of `config/library.json` (None: none)."""
        window = self.dialogs.get("library")
        if isinstance(window, LibraryWindow) and window.folder.folder() is not None:
            return window.folder.folder()
        try:
            return library_folder(self.config_dir)
        except ConfigError:
            return None  # the Connector library window tells why

    def connector_library(self) -> Library | None:
        """The connectors of the library folder for Add connector (None: no folder is set; an
        empty library when the folder cannot be read). It is read again only when a file of
        the folder changed."""
        folder = self.connector_library_folder()
        if folder is None:
            return None
        try:
            stats = [(p.name, p.stat()) for p in folder.iterdir() if p.is_file()]
            key = (folder, tuple(sorted((n, s.st_mtime_ns, s.st_size) for n, s in stats)))
        except OSError:
            return Library(folder)
        if self._library_read is not None and self._library_read[0] == key:
            return self._library_read[1]
        try:
            lib = load_library(folder)
        except (OSError, ValueError):
            return Library(folder)  # the Connector library window tells why
        self._library_read = (key, lib)
        return lib

    def library_project(self) -> Path | None:
        """The project whose library a library window can set (WALK-04): that of the open
        harness, else the folder of the block diagram on the System tab."""
        return self.project_folder() or self.system.folder

    def _library_written(self, config: object) -> None:
        """A library window made its folder the library of the project: `library.json` of the
        config folder `config` names it. With no config folder in use, the rules take `config`
        when it is that of the project (as they would at the next open); the System tab and the
        start card read the library again."""
        folder = Path(str(config))
        project = self.library_project()
        if self.config_dir is None and project is not None and folder == project / "config":
            self.set_config_dir(folder)
        self._config_written(folder)
        editor = self.system.editor
        if editor is not None:
            editor.library_changed()
            editor.properties.fill()

    def _library_folder_changed(self) -> None:
        dialog = self.dialogs.get("add_connector")
        if isinstance(dialog, AddConnectorDialog):
            dialog.fill_library()

    def show_library(self) -> LibraryWindow:
        def make() -> LibraryWindow:
            d = LibraryWindow(
                self.store, lambda: self.config_dir, self, project_folder=self.library_project
            )
            d.device_requested.connect(self.show_device)
            d.library_written.connect(self._library_written)
            d.folder.edit.textChanged.connect(self._library_folder_changed)
            self._main_keys(d, ("save", "go_to"))  # Ctrl+F there goes to the library search
            return d

        dialog = self._dialog("library", make)
        assert isinstance(dialog, LibraryWindow)
        return dialog

    def show_device(self, folder: str, name: str) -> DeviceWindow:
        """Insert > Devices… with the device `name` of the library `folder` selected."""
        dialog = self.show_devices()
        if folder and dialog.folder.folder() != Path(folder):
            dialog.folder.edit.setText(folder)
        dialog.select_device(name)
        return dialog

    def show_devices(self) -> DeviceWindow:
        def make() -> DeviceWindow:
            d = DeviceWindow(
                self.store, lambda: self.config_dir, self, project_folder=self.library_project
            )
            d.library_written.connect(self._library_written)
            return d

        dialog = self._dialog("devices", make)
        assert isinstance(dialog, DeviceWindow)
        return dialog

    def save_as_device(self) -> Dialog | None:
        """Insert > Save as device… (and the menu of a connector on the canvas): the connectors
        selected in the harness in a window, as the connectors of one device of the library,
        to check and save (`DeviceWindow.save_selection_as_device`). Without a selected
        connector the status bar says what to do and no window opens."""
        self.commit_edits()
        if not any(split_id(i)[0] in ("conn", "pin") for i in self.store.selection):
            self.show_message(S.SAVE_AS_DEVICE_NONE)
            return None
        return self.show_devices().save_selection_as_device()

    def show_requirements(self) -> Dialog | None:
        """Design > Requirements…: the known requirement IDs of the project
        (`config/requirements.csv` of the config folder; without one, `config/` in the project
        folder, made with the first requirement), saved at each change
        (`hds.gui.requirements_dialog`). None: no project folder was chosen."""
        from hds.gui.requirements_dialog import RequirementsDialog

        config = self.config_dir
        if config is None:
            folder = self.project_folder() or self.ask_project_folder()
            if folder is None:
                self.show_message(S.REQS_NO_FOLDER)
                return None
            config = Path(folder) / "config"
        old = self.dialogs.get("requirements")
        if isinstance(old, RequirementsDialog) and old.config_dir != config:
            old.close()
            del self.dialogs["requirements"]

        def make() -> Dialog:
            d = RequirementsDialog(config, self, project=self.project_folder)
            d.changed.connect(lambda: self._requirements_written(config))
            d.files_followed.connect(self.requirement_followed)
            return d

        fresh = "requirements" not in self.dialogs
        dialog = self._dialog("requirements", make)
        if isinstance(dialog, RequirementsDialog) and not fresh:
            dialog.reload()  # the file can have changed since the window was open
        return dialog

    def show_change_register(self) -> Dialog:
        """Design > Change register…: the changes of the open harness for the cable maker
        (roadmap R110, `hds.gui.change_register_dialog`): one undo step for each change, kept
        with File > Save. The version pattern is `plan.json` `change_version` of the config of
        the harness (else SV001, SV002 …); the window names it and where it comes from, or the
        config error when the default is used because of it (HF7-06)."""
        from hds.change_register import VersionPattern, version_pattern
        from hds.gui.change_register_dialog import ChangeRegisterDialog

        def pattern() -> VersionPattern:
            from hds.adapter import config_for

            return version_pattern(lambda: config_for(self.config_dir, self.store.doc.meta))

        def make() -> Dialog:
            return ChangeRegisterDialog(
                self.store, pattern, lambda: document_view(self.store, self.config_dir), self
            )

        return self._dialog("change_register", make)

    def show_project_parts(self) -> Dialog | None:
        """Design > Parts of the project… (R99): the part numbers in use in the harnesses of the
        project folder of the open harness, and their replacement in all of them
        (`hds.gui.project_parts_dialog`). The window reads the folder again each time it is
        shown; the open harness counts as it is now."""
        from hds.gui.project_parts_dialog import ProjectPartsDialog

        folder = self.project_folder()
        if folder is None:
            folder = self.ask_project_folder()
            if folder is None:
                self.show_message(S.PPARTS_NO_FOLDER)
                return None
        chosen = Path(folder)
        old = self.dialogs.get("project_parts")
        if isinstance(old, ProjectPartsDialog) and old.folder() != chosen:
            if not old.close():  # a replacement typed for the other folder stays (HF6-17)
                return old
            del self.dialogs["project_parts"]

        def make() -> Dialog:
            d = ProjectPartsDialog(self.store, lambda: self.project_folder() or chosen, self)
            d.replaced.connect(self._parts_replaced)
            return d

        fresh = "project_parts" not in self.dialogs
        dialog = self._dialog("project_parts", make)
        if isinstance(dialog, ProjectPartsDialog) and not fresh:
            dialog.reload()
        return dialog

    def show_rename_signal(self) -> Dialog | None:
        """Edit > Rename signal… (R179): rename a signal in every harness of the project of Go
        to (`window_project`), the list first (`hds.gui.signal_rename_dialog`). The old name is
        the signal of the selected pin or wire (a Go to signal row selects its wire)."""
        from hds.gui.signal_rename_dialog import SignalRenameDialog

        self.commit_edits()
        folder = self.window_project()
        if folder is None:
            folder = self.ask_project_folder()
            if folder is None:
                self.show_message(S.SIGREN_NO_FOLDER)
                return None
        chosen = Path(folder)

        def make() -> Dialog:
            d = SignalRenameDialog(self.store, lambda: self.window_project() or chosen, self)
            d.renamed.connect(self._parts_replaced)
            d.told.connect(self.show_message)  # a rename that ended after the window closed
            return d

        old = self.selected_signal()
        dialog = self._dialog("rename_signal", make)
        if isinstance(dialog, SignalRenameDialog):
            dialog.fill(old)
            dialog.present()  # the folder line, and the focus to the new name
        return dialog

    def selected_signal(self) -> str | None:
        """The signal of the one selected pin (its label) or wire (its label, else the label of
        a pin at its ends), or None."""
        items = self.store.selection
        if len(items) != 1:
            return None
        kind, *rest = split_id(items[0])
        doc = self.store.doc
        try:
            if kind == "pin":
                return doc.signals(rest[0]).get(rest[1]) or None
            if kind == "wire":
                cable, n = rest[0], int(rest[1])
                label = doc.wire_fields(cable, n).get("signal")
                if label:
                    return str(label)
                w = doc.wire(cable, n)
                for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                    if cid is not None and pin is not None and doc.signals(cid).get(str(pin)):
                        return doc.signals(cid)[str(pin)]
        except (KeyError, ValueError, IndexError):
            return None
        return None

    def _parts_replaced(self) -> None:
        """Harness files of the project were written by Parts of the project…: the System tab
        reads the harnesses again for the status."""
        editor = self.system.editor
        if editor is not None and self.system.folder is not None:
            editor.harnesses_changed()

    def requirement_followed(self, changes: list[project_rename.Change]) -> None:
        """Design > Requirements… renamed an ID in files of the project (or took it back,
        HF2-15). The sidecar of the open harness: saved work is read again, unsaved work gets
        the same IDs under its unsaved steps (`DocStore.follow`), so that Ctrl+Z here takes back
        the person's own last edit and not the rename, which is undone in that window (HF3-12).
        The System tab takes the new IDs into its diagram and its undo steps; only when the file
        changed in more is it read again, and then the status bar says that its undo history
        starts again (E2E-S-09)."""
        path = self.store.path
        meta = meta_path_for(path).resolve() if path is not None else None
        mine = [c for c in changes if meta is not None and c.path.resolve() == meta]
        message = ""
        if path is not None and mine and self.store.disk_changed():
            if self.store.is_saved:
                try:
                    self.store.reload()
                except OPEN_ERRORS as exc:
                    self.store.accept_disk()
                    self.show_message(S.CANNOT_RELOAD.format(name=path.name, error=exc))
            else:
                ids = {c.old: c.new for c in mine}
                self.store.follow(lambda d: rename_reqs(d, ids))
                self.store.accept_disk()
                renames = ", ".join(S.REQS_RENAME_PAIR.format(old=o, new=n) for o, n in ids.items())
                message = S.REQS_FOLLOWED_OPEN.format(name=path.name, renames=renames)
                message += " " + S.REQS_UNDO_THERE
        ids = {c.old: c.new for c in changes if c.path.name == BLOCKS_FILE}
        if ids:
            editor = self.system.editor
            steps = editor.undo_stack.count() if editor is not None else 0
            if editor is None or not editor.follow_requirements(ids):
                self.system.refresh(force=True)
                if steps:
                    message = f"{S.REQS_SYSTEM_UNDO_CLEARED} {message}".strip()
        if message:  # after the line of the block diagram, so that it is the one that shows
            self.show_message(message)

    def _requirements_written(self, config: Path) -> None:
        """The first requirement made the config folder of the project: the rules read it."""
        if self.config_dir is None and config.is_dir():
            self.set_config_dir(config)

    # ---- the user manual (R75) ------------------------------------------------------------
    def help_topic(self) -> Topic:
        """The part of the manual about where the person is in the main window: the start
        card, the connection overview, or the tab that shows (the System tab with no project:
        Plan the system)."""
        page = self.tabs.currentWidget()
        if page is self.system:
            editor = self.system.editor
            panel = None if editor is None else editor.proposal_panel
            held = self.focusWidget()
            if panel is not None and held is not None and panel.isAncestorOf(held):
                return TAB_TOPICS["propose"]  # Propose harnesses… beside the canvas (HF10-13)
            return TAB_TOPICS["system" if editor is not None else "system_empty"]
        if page is self.harness_page:
            shown = self.harness_page.currentWidget()
            if shown is self.overview:  # the connection overview has a part of its own (HF6-22)
                return TAB_TOPICS["overview"]
            return TAB_TOPICS["start" if shown is self.start_card else "harness"]
        if page is self.wires:
            return TAB_TOPICS["wires"]
        if page is self.pin_matrix:
            return TAB_TOPICS["pin_matrix"]
        return TAB_TOPICS["preview"]

    def show_manual(self, topic: Topic | None = None) -> ManualWindow:
        """Help > User manual (F1): the manual at `topic`, else at the part about the tab
        that shows. An open manual goes there and comes to the front. The manual has no parent
        (HF5-16): a window that asks something blocks only the main window and its windows, and
        the manual does not stay above the Workbench. The Workbench keeps it, closes it with
        its other windows and takes it down with itself."""

        def make() -> ManualWindow:
            window = ManualWindow(None)
            self.destroyed.connect(window.deleteLater)
            return window

        dialog = self._dialog("help", make)
        assert isinstance(dialog, ManualWindow)
        file, anchor = topic if topic is not None else self.help_topic()
        dialog.show_topic(file, anchor)
        return dialog

    def show_about(self) -> TextDialog:
        def make() -> TextDialog:
            about = TextDialog(S.ABOUT_TITLE, about_text(), self)
            about.box.insertWidget(
                0, AboutHeader(about_text(S.ABOUT_HEAD))
            )  # VIS10-14: logo, name, version line
            return about

        dialog = self._dialog("about", make)
        assert isinstance(dialog, TextDialog)
        return dialog

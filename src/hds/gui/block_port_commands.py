# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The ports of a block on the System tab: the connectors of its library device, added,
edited and removed (a new library and a new device when the block has none), each one undo step
that writes the device files back, the free pins of each of them over the harnesses of the
folder for the side panel (R154), the window Pins of OBC… with every pin of the device and
where it goes (R155) and the window Pins of IF-5… with the pins of one link as its harnesses
build it (R202); a rename of a block, a subsystem or a link and the sidecars that follow it,
Add copies… (R38) and Insert subsystem… (R39), each one undo step (moved from CanvasCommands by
R183) (a layer of `hds.gui.block_editor.BlockEditor`, see `hds.gui.block_editor_base`)."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from hds import block_edit, project_rename
from hds.block_harness import device_of
from hds.block_outputs import item_key
from hds.block_ports import Port, port_of
from hds.block_verify import same_name, short, verify
from hds.blocks import BlocksError, Diagram, Interface, load_blocks
from hds.connection_list import ProjectError
from hds.device_pins import DevicePin, ProjectPins, ProjectPinsCache, device_pins_summary
from hds.free_pins import FreePins, FreePinsCache
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.block_dialogs import CopiesDialog, InsertSubsystemDialog, PortDialog
from hds.gui.block_editor_base import PortStep, read_only_text
from hds.gui.block_harness_commands import HarnessCommands
from hds.gui.carry_dialog import files_text
from hds.gui.device_pins_window import DevicePinsWindow
from hds.gui.dialogs import MessageBox
from hds.gui.fill_count import window_needs_low
from hds.gui.link_check_job import LinkCheckJobs
from hds.gui.link_pins_window import LinkPinsWindow
from hds.library import (
    LibraryError,
    add_device_port,
    check_name,
    edit_device_port,
    make_library,
    remove_device_port,
    restore,
    snapshot,
)
from hds.link_pins import LinkCheck, LinkPins, link_pins


def device_name(block: str) -> str:
    """A device name for a block that has none: its name where that can be a file name, else
    its name with `_` for each run of other characters (`Battery simulator` ->
    `Battery_simulator`)."""
    name = re.sub(r"[^A-Za-z0-9_+.-]+", "_", block.strip()).strip("_.") or "Device"
    return name


class PortCommands(HarnessCommands):
    #: a harness of the folder (its path) to open with the items selected (`hds.gui.commands`
    #: ids): a row of Pins of OBC… (R155)
    show_in_harness_requested = Signal(object, list)
    #: the worker read the harnesses of a folder of many: Go to… gets ready (SPD-01)
    harnesses_ready = Signal()
    _free: FreePinsCache  # the free pins of the box connectors (R154), read when shown
    _pins: ProjectPinsCache  # the pins of every device of the folder (R155), read when shown
    pins_window: DevicePinsWindow | None  # Pins of OBC… (R155): made the first time
    link_window: LinkPinsWindow | None  # Pins of IF-5… (R202): made the first time
    # the check of the harnesses for Pins of a link, by (diagram, harness files): another link
    # reads only its rows (CHKH-11); and the rows read of each link since
    _link_check: tuple[tuple[object, ...], LinkCheck] | None
    _link_rows: dict[str, tuple[LinkPins | None, str]]
    # the check after a saved harness, made in a worker while the window is open (CHKH-11); the
    # key of a check that stopped there, which link_pins_of then makes here and says why
    _link_jobs: LinkCheckJobs
    _link_failed: tuple[object, ...] | None

    def _selection(self) -> None:
        """Pins of device… acts on one selected block and names it (R155), Pins of link… on
        one selected link (R202)."""
        block = self.selected_block()
        act = self.actions_["device_pins"]
        act.setEnabled(block is not None)
        text = S.BLK_DEVICE_PINS_BUTTON.format(device=block) if block else None
        act.setText(text or S.BLK_ACTIONS["device_pins"][0])
        link = self.selected_link()
        act = self.actions_["link_pins"]
        act.setEnabled(link is not None)
        text = S.LINKPINS_BUTTON.format(iid=link) if link else None
        act.setText(text or S.BLK_ACTIONS["link_pins"][0])
        super()._selection()

    def selected_link(self) -> str | None:
        """The link when exactly one link and nothing else is selected (None: else)."""
        links = self.selected_interfaces()
        return links[0] if len(links) == 1 and len(self.canvas.selected) == 1 else None

    def link_pins_of(self, iid: str) -> tuple[LinkPins | None, str]:
        """The pins of the link `iid` as the harnesses of the folder build it and the line
        above them (`hds.link_pins`); None and why while the diagram has errors or holds no
        such link. A harness that cannot be read is left out and named in the line (CHKH-10):
        the window of every link stayed empty while a colleague's harness was half edited."""
        self.read_harnesses()
        key = (self.diagram, self._views_key)
        if self._link_check is None or self._link_check[0] != key:
            if self._errors():
                return None, S.LINKPINS_NOT_CHECKED.format(iid=iid)
            # checked here, not taken from the status: that follows a saved harness only when
            # the System tab shows again, and the window must never show an old pin; once per
            # change of the harnesses, not per link (CHKH-11)
            self._link_check = (key, LinkCheck.of(self.diagram, self.folder, self.views_error,
                                                  self.views or []))  # fmt: skip
            self._link_rows = {}
        if iid not in self._link_rows:
            check = self._link_check[1]
            try:
                pins: LinkPins | None = link_pins(
                    self.diagram, check.verification, check.views, iid, check.pins, check.unread
                )
            except ProjectError as exc:
                pins, head = None, str(exc)
            else:
                head = pins.summary() if pins is not None else ""
            self._link_rows[iid] = (pins, head)
        return self._link_rows[iid]

    def link_pins_ready(self, iid: str) -> bool:
        """Whether `link_pins_of` answers at once. When a harness changed since the last check,
        the check runs in a worker and the window of the link reads again when it is done: in
        the window thread it held the Workbench for about 1 s on 150 harnesses after each save
        (CHKH-11)."""
        self.read_harnesses()
        key = (self.diagram, self._views_key)
        if self._link_check is not None and self._link_check[0] == key:
            return True
        if self._link_jobs.running(key):
            return False
        if key == self._link_failed or self._errors():
            return True  # link_pins_of says why at once
        self._link_jobs.start(key, self.diagram, self.folder, self.views_error, self.views or [])
        return False

    def _link_checked(self, key: object, check: object) -> None:
        """The check from the worker: kept while the harnesses are still as it read them."""
        if not isinstance(check, LinkCheck):
            self._link_failed = key if isinstance(key, tuple) else None
        elif key == (self.diagram, self._views_key):
            self._link_check, self._link_rows = (key, check), {}
        if self.link_window is not None:
            self.link_window.follow()

    def show_link_pins(self, iid: str | None = None) -> LinkPinsWindow | None:
        """Pins of IF-5…: the window of the pins of the link `iid` (the selected link when
        None) as the harnesses build it (R202). None when no link is given or selected."""
        iid = iid or self.selected_link()
        if iid is None:
            self.message.emit(S.LINKPINS_SELECT_LINK)
            return None
        if self.link_window is None:
            self.link_window = LinkPinsWindow(self.link_pins_of, self, self.link_pins_ready)
            self.link_window.open_requested.connect(
                lambda name, items: self.show_in_harness_requested.emit(self.folder / name, items)
            )
        self.link_window.folder = self.folder  # where Export… starts
        self.link_window.show_link(iid)
        self.link_window.present()
        return self.link_window

    def _harnesses_read(self) -> None:
        super()._harnesses_read()
        self.harnesses_ready.emit()

    def pins_work(self) -> Callable[[], ProjectPins] | None:
        """`project_pins` as a call that a worker can make (with `_pins`, as the window thread
        makes it, `hds.gui.go_to_warm`); None while the harnesses are not read, or a harness
        cannot be read."""
        if self.views is None or self.views_error is not None or self.reading_harnesses():
            return None
        pins, folder, views = self._pins, self.folder, list(self.views)
        names, key, devices = (
            [b.name for b in self.diagram.blocks],
            self._views_key,
            self._devices(),
        )
        return lambda: pins.of(folder, views, names, key, devices)

    def project_pins(self) -> ProjectPins | None:
        """The pins of every device over all harnesses of the folder (`hds.device_pins`); None
        while a harness cannot be read (a list without it could call a pin free that it uses)."""
        self.read_harnesses()
        if self.views_error is not None:
            return None
        names = [b.name for b in self.diagram.blocks]
        with window_needs_low():  # the Go to… warm-up that makes them gives way no more
            return self._pins.of(
                self.folder, self.views or [], names, self._views_key, self._devices()
            )

    def device_pins_of(self, device: str) -> tuple[list[DevicePin], str]:
        """The rows of Pins of `device` and the line above them."""
        found = self.project_pins()
        if found is None:
            return [], S.DEVPINS_UNREADABLE.format(error=self.views_error)
        rows = found.of(device)
        return rows, device_pins_summary(device, rows)

    def show_device_pins(
        self, block: str | None = None, select: tuple[str, str] | None = None
    ) -> DevicePinsWindow | None:
        """Pins of OBC…: the window of every pin of the device of `block` (the selected block
        when None) and where it goes, with the pin `select` (box connector, pin) chosen. None
        when no block is given or selected."""
        block = block or self.selected_block()
        if block is None:
            self.message.emit(S.DEVPINS_SELECT_BLOCK)
            return None
        if self.pins_window is None:
            self.pins_window = DevicePinsWindow(self.device_pins_of, self)
            self.pins_window.open_requested.connect(
                lambda name, items: self.show_in_harness_requested.emit(self.folder / name, items)
            )
        self.pins_window.folder = self.folder  # where Export… starts (R171)
        self.pins_window.show_device(block, select)
        self.pins_window.present()
        return self.pins_window

    def free_pins_of(self, block: str) -> list[FreePins]:
        """The free pins of each box connector of the library device of `block` over all the
        harnesses of the folder (R154, `hds.free_pins`): for the side panel of the block. Empty
        while a harness cannot be read (a count without it could call a taken pin free)."""
        self.read_harnesses()
        if self.views_error is not None:
            return []
        names = [b.name for b in self.diagram.blocks]
        return self._free.of(
            self.folder, self.views or [], names, self._views_key, block, self._devices()
        )

    def _devices(self) -> tuple[tuple[str, str], ...]:
        """The (name, Library device) of each block of the diagram shown: the pin lists follow
        it, also inside a change whose file is not written yet (CHKI-05)."""
        return tuple((b.name, b.library or "") for b in self.diagram.blocks)

    def free_pins_problem(self) -> str | None:
        """Why no pin is counted: the harness of the folder that cannot be read (None: they
        can all be read). The side panel says it instead of hiding the row (CHK-05)."""
        self.read_harnesses()
        return self.views_error

    def ask_make_library(self, folder: Path) -> bool:
        """True when the person makes the connector library of the project in `folder`."""
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(S.BLK_PORT_LIBRARY_TITLE)
        box.setText(S.BLK_PORT_LIBRARY_TEXT.format(folder=folder))
        go = box.addButton(S.BLK_PORT_LIBRARY_GO, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(go)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def ensure_library(self) -> Path | None:
        """The library folder; when the project has none, the person may make `library/` in
        the project folder (`config/library.json` then names it). None: no library."""
        known = self.library_dir()
        if known is not None:
            return known
        config = self.config_folder() or (self.folder / "config")
        if not self.ask_make_library(self.folder / "library"):
            self.show_message(S.BLK_PORT_NO_LIBRARY)
            return None
        try:
            rel = os.path.relpath(self.folder / "library", config)
            return make_library(config, Path(rel).as_posix())
        except (LibraryError, OSError, ValueError) as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return None

    def device_for(self, block: str) -> tuple[str, bool]:
        """The library device of `block` and True when it exists: its device (`library`, else
        a device of its name), else the name it gets (`library`, else from its name)."""
        device = device_of(self.diagram, block, self.library())
        if device is not None:
            return device.name, True
        b = self.diagram.block(block)
        if b is not None and b.library:
            return b.library, False
        return device_name(block), False

    def sharing(self, block: str, device: str) -> list[str]:
        """The other blocks with the same library device (copies of one unit)."""
        lib = self.library()
        out = []
        for b in self.diagram.blocks:
            if b.name == block:
                continue
            d = device_of(self.diagram, b.name, lib)
            if (d.name if d else b.library) == device:
                out.append(b.name)
        return out

    def port_choices(self, block: str, now: str | None = None) -> list[str]:
        """The interface names to choose for a port of `block`: the names of its links (and
        the interface of the port now)."""
        names = [i.name for i in self.diagram.interfaces_of(block) if i.name]
        return list(dict.fromkeys([*([now] if now else []), *names]))

    def _port_change(
        self,
        text: str,
        device: str,
        write: Callable[[Path], object],
        block: str,
        plan: project_rename.Plan | None = None,
    ) -> object | None:
        """Run `write(library folder)` on the device files as one undo step; a block without a
        `library` device gets it, also when the device has the name of the block (a rename or
        a copy then keeps the ports, HF2-09). `plan`: the sidecars that follow (a port rename).
        None: nothing changed (the status bar tells why)."""
        if self.read_only:
            self.show_message(read_only_text(self))
            return None
        folder = self.ensure_library()
        if folder is None:
            return None
        before = snapshot(folder, device)
        try:
            out = write(folder)
        except (LibraryError, OSError) as exc:
            restore(before)
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return None
        after_files = snapshot(folder, device)
        after = self.diagram
        b = self.diagram.block(block)
        if b is not None and not b.library:
            after = after.update_block(replace(b, library=device))
        step = PortStep(self, self.diagram, after, text, (before, after_files), plan)
        step.selected = [item_key("block", block)]
        self.undo_stack.push(step)
        return out

    def add_port(
        self, block: str | None = None, name: str | None = None, interface: str | None = None
    ) -> str | None:
        """Add port…: a new connector of the device of `block` (default: the selected block),
        named `name` with the interface `interface`; without both the window asks. The device
        (and the library) is made when there is none. Returns the port name."""
        block = block or self.selected_block()
        if block is None or self.diagram.block(block) is None:
            self.show_message(S.BLK_PORT_SELECT_BLOCK)
            return None
        device, exists = self.device_for(block)
        try:
            check_name(device)
        except LibraryError as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return None
        taken = tuple(p.connector for p in self.canvas.ports.get(block, ()) if p.device)
        if name is None and interface is None:
            free = 1
            while f"J{free}" in taken:
                free += 1
            dialog = PortDialog(
                block,
                device,
                f"J{free}",
                self._open_interface(block),
                self.port_choices(block),
                self.sharing(block, device),
                taken=taken,
                parent=self,
            )
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return None
            name, interface = dialog.values()
        made = self._port_change(
            S.BLK_UNDO_PORT_ADD.format(block=block, port=name or ""),
            device,
            lambda folder: add_device_port(folder, device, name, interface),
            block,
        )
        if made is None:
            return None
        where = "" if exists else " " + S.BLK_PORT_NEW_DEVICE.format(device=device)
        self.show_message(S.BLK_PORT_ADDED.format(port=made, block=block, device=device) + where)
        return str(made)

    def _open_interface(self, block: str) -> str | None:
        """The name of the first link of `block` that no port serves yet (a new port's best
        guess; the person changes it)."""
        served = {iid for p in self.canvas.ports.get(block, ()) for iid in p.links}
        for i in self.diagram.interfaces_of(block):
            if i.id not in served and i.name:
                return i.name
        return None

    def ask_port_built(self, port: Port, text: str) -> bool:
        """True when the person changes a port that harnesses plug into (their sidecar keeps
        the old connector name)."""
        harnesses = ", ".join(short(h) for h in port.harnesses)
        box = MessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(S.BLK_PORT_BUILT_TITLE)
        box.setText(
            S.BLK_PORT_BUILT_TEXT.format(
                port=port.connector, block=port.block, harnesses=harnesses, what=text
            )
        )
        go = box.addButton(S.BLK_PORT_BUILT_GO, QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is go

    def _device_port(self, block: str, connector: str) -> Port | None:
        port = port_of(self.canvas.ports, block, connector)
        if port is None:
            self.show_message(S.BLK_PORT_UNKNOWN.format(port=connector, block=block))
            return None
        if not port.device:
            harnesses = ", ".join(short(h) for h in port.harnesses)
            self.show_message(
                S.BLK_PORT_FROM_HARNESS.format(port=connector, block=block, harnesses=harnesses)
            )
            return None
        return port

    def chosen_port(self) -> tuple[str, str] | None:
        """The port that Edit port… and Remove port act on (HF8-14): the one of the right
        click, else a port of the selected block: its only one, or the one the person chooses.
        None: none chosen (the status bar says why)."""
        if self.canvas.menu_port is not None:
            return self.canvas.menu_port
        block = self.selected_block()
        if block is None:
            self.show_message(S.BLK_PORT_SELECT_ONE)
            return None
        names = self.device_ports(block)
        if not names:
            self.show_message(S.BLK_PORT_NONE.format(block=block))
            return None
        if len(names) == 1:
            return block, names[0]
        label = S.BLK_PORT_CHOOSE_LABEL.format(block=block)
        picked, ok = QInputDialog.getItem(self, S.BLK_PORT_CHOOSE_TITLE, label, names, 0, False)
        return (block, picked) if ok and picked in names else None

    def edit_chosen_port(self) -> str | None:
        """Edit port… from a menu: the port of `chosen_port`."""
        chosen = self.chosen_port()
        return None if chosen is None else self.edit_port(*chosen)

    def remove_chosen_port(self) -> bool:
        """Remove port from a menu: the port of `chosen_port`."""
        chosen = self.chosen_port()
        return chosen is not None and self.remove_port(*chosen)

    def edit_port(
        self,
        block: str,
        connector: str,
        name: str | None = None,
        interface: str | None = None,
    ) -> str | None:
        """Edit port…: the name and the interface of a port (a double-click on it); without
        both the window asks (it can also remove the port). Returns the name after it."""
        port = self._device_port(block, connector)
        if port is None:
            return None
        device, _exists = self.device_for(block)
        if name is None and interface is None:
            taken = tuple(p.connector for p in self.canvas.ports.get(block, ()) if p.device)
            dialog = PortDialog(
                block,
                device,
                connector,
                port.interface,
                self.port_choices(block, port.interface),
                self.sharing(block, device),
                edit=True,
                taken=taken,
                parent=self,
            )
            result = dialog.exec()
            if result == PortDialog.REMOVE:
                return None if not self.remove_port(block, connector) else ""
            if result != QDialog.DialogCode.Accepted:
                return None
            name, interface = dialog.values()
        renamed = name is not None and name.strip() != connector
        plan: project_rename.Plan | None = None
        if renamed and name is not None:
            blocks = [block, *self.sharing(block, device)]
            try:
                found = project_rename.plan_port(self.folder, blocks, device, connector, name)
            except ValueError:
                found = project_rename.Plan()
            if not found.empty:
                carry = self.ask_carry(found, connector, name.strip(), S.CARRY_WHY_PORT)
                if carry is None:  # Cancel (Esc): the port keeps its name (HF7-10)
                    self.show_message(S.CARRY_CANCELLED.format(old=connector))
                    return None
                if carry:
                    plan = found
                else:
                    self.show_message(
                        S.CARRY_KEPT.format(files=files_text(found.files), old=connector)
                    )
            elif port.harnesses and not self.ask_port_built(port, S.BLK_PORT_RENAMING):
                self.show_message(S.BLK_PORT_KEPT)
                return None
        done = self._port_change(
            S.BLK_UNDO_PORT_EDIT.format(block=block, port=connector),
            device,
            lambda folder: edit_device_port(
                folder, device, connector, name=name, interface=interface
            ),
            block,
            plan,
        )
        if done is None:
            return None
        self.show_message(S.BLK_PORT_CHANGED.format(port=done, block=block, device=device))
        return str(done)

    def remove_port(self, block: str, connector: str) -> bool:
        """Remove port: the connector goes from the device of `block` (asks first when
        harnesses plug into it). The last port leaves the device with no ports: the device
        file stays, so the block keeps its device (HF2-21, R54). Undo brings it back."""
        port = self._device_port(block, connector)
        if port is None:
            return False
        if port.harnesses and not self.ask_port_built(port, S.BLK_PORT_REMOVING):
            self.show_message(S.BLK_PORT_KEPT)
            return False
        device, _exists = self.device_for(block)
        done = self._port_change(
            S.BLK_UNDO_PORT_REMOVE.format(block=block, port=connector),
            device,
            lambda folder: remove_device_port(folder, device, connector),
            block,
        )
        if done is None:
            return False
        if done is True:
            self.show_message(
                S.BLK_PORT_REMOVED_LAST.format(port=connector, block=block, device=device)
            )
        else:
            self.show_message(S.BLK_PORT_REMOVED.format(port=connector, block=block, device=device))
        return True

    # ---- the library folder (moved from EditorBase by R172) ----------------------------------
    def library_dir(self) -> Path | None:
        """The connector library folder that `config/library.json` names (None: none). The
        folder need not exist yet."""
        from hds.config import ConfigError, library_folder

        config = self.config_folder() or (self.folder / "config")
        try:
            return library_folder(config) if config.is_dir() else None
        except ConfigError:
            return None

    # ---- a rename and the sidecars that follow it (moved from CanvasCommands by R183) ------------
    def rename(self, old: str, new: str, select: list[str] | None = None) -> bool:
        """Rename a block or a subsystem in one undo step. When sidecars of the folder name it
        (`mates_device`), the person sees the list first and chooses: *Change them too* writes
        them with the step (Undo writes them back), *Only here* leaves them (R43), *Cancel*
        (Esc) takes the rename back and writes nothing (HF7-10)."""
        text = S.BLK_UNDO_EDIT.format(name=old)

        def edit(d: Diagram) -> Diagram:
            return self.pinned(d, [old]).rename(old, new)

        try:
            self.diagram.rename(old, new)
            plan = project_rename.plan_device(self.folder, old, new)
        except (BlocksError, ValueError):  # the diagram says why
            return self.apply(edit, text, select)
        files: project_rename.Plan | None = None
        if not self.read_only and not plan.empty:
            if self._carrying:
                return False  # the question is open (the name field lost the focus to it)
            self._carrying = True
            try:
                carry = self.ask_carry(plan, old, new)
            finally:
                self._carrying = False
            if carry is None:
                return self.rename_cancelled(old)
            if carry:
                files = plan
            else:
                self.show_message(S.CARRY_KEPT.format(files=files_text(plan.files), old=old))
        return self.apply(edit, text, select, files=files)

    def rename_cancelled(self, old: str) -> bool:
        """Cancel (Esc) in the question of a rename: nothing changes; the Properties show the
        old name again and the status bar says so (HF7-10)."""
        self.properties.fill()
        self.show_message(S.CARRY_CANCELLED.format(old=old))
        return False

    def rename_interface(self, old: Interface, new: Interface, select: list[str]) -> bool:
        """Change a link (Properties). When its name changes and harnesses tied to it give the
        old name as the `interface:` of their connectors, the person sees the list first and
        chooses: *Change them too* writes them with the step (Undo writes them back), *Only
        here* leaves them (HF2-10), *Cancel* (Esc) changes nothing (HF7-10). The library
        devices are not changed: they are shared."""
        text = S.BLK_UNDO_EDIT.format(name=old.id)
        files: project_rename.Plan | None = None
        if not self.read_only and old.name and new.name and old.name != new.name:
            plan, shared = self.interface_plan(old, new.name)
            if shared:
                self.show_message(S.CARRY_IF_SHARED.format(files=files_text(shared), old=old.name))
            if not plan.empty:
                if self._carrying:
                    return False
                self._carrying = True
                try:
                    carry = self.ask_carry(plan, old.name, new.name, S.CARRY_WHY_INTERFACE)
                finally:
                    self._carrying = False
                if carry is None:
                    return self.rename_cancelled(old.name)
                if carry:
                    files = plan
                else:
                    self.show_message(
                        S.CARRY_KEPT.format(files=files_text(plan.files), old=old.name)
                    )
        return self.apply(lambda d: d.update_interface(new), text, select, files=files)

    def interface_plan(self, iface: Interface, new: str) -> tuple[project_rename.Plan, list[str]]:
        """The sidecars of the harnesses tied to `iface` (explicitly or by name) whose
        connectors at its two blocks give its old name (`project_rename.plan_interface`), and
        the harnesses left out because they are tied to another interface of the same name too
        (a rename of one of them cannot tell which connector is which)."""
        empty = project_rename.Plan()
        if not iface.name:
            return empty, []
        self.read_harnesses()
        views = self.views or []
        try:
            covers = verify(self.diagram, views).covers if views else {}
        except (BlocksError, ValueError):
            return empty, []
        twins = {
            i.id
            for i in self.diagram.interfaces
            if i.id != iface.id and same_name(i.name, iface.name)
        }
        tied = [h for h, ids in covers.items() if iface.id in ids]
        shared = [h for h in tied if twins & set(covers[h])]
        mine = [h.removesuffix(".yml") for h in tied if h not in shared]
        ends = (iface.from_block, iface.to_block)
        try:
            plan = project_rename.plan_interface(
                self.folder, mine, iface.name, new, ends, same_name
            )
        except ValueError:
            plan = empty
        return plan, shared

    # ---- Add copies… and Insert subsystem… (moved from CanvasCommands by R183) -------------------
    def ask_copies(
        self, block: str
    ) -> tuple[list[str], list[str]] | tuple[list[str], list[str], bool] | None:
        """Ask for the names of the copies of `block`, the links they get and whether the
        copied links are redundant with the originals (R72) (None: cancelled)."""
        dialog = CopiesDialog(self.diagram, block, self)
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.names():
            return None
        return dialog.names(), dialog.links(), dialog.redundant()

    def add_copies(self, block: str | None = None) -> list[str]:
        """Add copies… (roadmap R38, 5.3 REQ-EDIT-03): redundant copies of `block` (default: the
        selected block) with the links the person keeps ticked (`hds.block_edit.add_copies`),
        one undo step, written at once. The copies are selected and the status bar names them.
        Returns their names (empty: nothing added)."""
        block = block or self.selected_block()
        if block is None or self.diagram.block(block) is None:
            self.show_message(S.BLK_COPIES_SELECT)
            return []
        if self.read_only:
            self.show_message(read_only_text(self))
            return []
        answer = self.ask_copies(block)
        if answer is None:
            return []
        names, links = answer[0], answer[1]
        redundant = len(answer) > 2 and bool(answer[2])
        made: list[tuple[list[str], list[str]]] = []
        taken = self.taken_link_ids()  # no id that a harness builds (E2E-S-04)

        def edit(d: Diagram) -> Diagram:
            out, new, ids = block_edit.add_copies(
                self.pinned(d, [block]), block, names, links, redundant, taken
            )
            made.append((new, ids))
            return out

        if not self.apply(
            edit,
            S.BLK_UNDO_COPIES.format(block=block, names=", ".join(names)),
            [item_key("block", n) for n in names],
        ):
            return []
        new, ids = made[-1]
        self.show_message(S.BLK_COPIES_ADDED.format(names=", ".join(new), n=len(ids), block=block))
        return new

    def ask_subsystem_file(self) -> Path | None:
        """Ask for the block diagram file to insert a subsystem of (None: cancelled)."""
        name, _ = QFileDialog.getOpenFileName(
            self, S.BLK_INSERT_FILE_TITLE, str(self.folder.parent), S.BLK_INSERT_FILTER
        )
        return Path(name) if name else None

    def ask_insert(self, path: Path, source: Diagram) -> tuple[str, dict[str, str]] | None:
        """Ask which subsystem of `source` (the file `path`) to insert and the name of each of its
        items here (None: cancelled)."""
        library = self.library_devices() or None
        known = self.known_requirements()
        dialog = InsertSubsystemDialog(
            self.diagram, source, path, lambda d: d.check(library, known), self
        )
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.subsystem() is None:
            return None
        return str(dialog.subsystem()), dialog.renames()

    def insert_subsystem(self, path: str | Path | None = None) -> list[str]:
        """Insert subsystem… (roadmap R39, 5.3 REQ-LIB-05): a subsystem of the block diagram file
        `path` (None: ask), with its frames, blocks and the links between them, renamed where
        this diagram has the name (`hds.block_edit.insert_subsystem`). The file is only read; its
        requirement IDs are not copied. One undo step, written at once; the new items are
        selected. Returns their names (empty: nothing inserted)."""
        if self.read_only:
            self.show_message(read_only_text(self))
            return []
        chosen = Path(path) if path is not None else self.ask_subsystem_file()
        if chosen is None:
            return []
        try:
            source = load_blocks(chosen, self.diagram.types)
        except (BlocksError, OSError) as exc:
            self.show_message(S.BLK_INSERT_UNREADABLE.format(error=exc))
            return []
        if not source.subsystems:
            self.show_message(S.BLK_INSERT_NO_SUBSYSTEM.format(path=chosen))
            return []
        answer = self.ask_insert(chosen, source)
        if answer is None:
            return []
        subsystem, renames = answer
        try:
            ins = block_edit.insertion(self.diagram, source, subsystem)
            ins = block_edit.pin_devices(ins, self.library_devices())
            probe = block_edit.insert_subsystem(  # no id a harness builds (E2E-S-04)
                self.diagram, ins, renames, self.taken_link_ids()
            )
        except BlocksError as exc:
            self.show_message(S.BLK_REFUSED.format(error=exc))
            return []
        after, names, ids = probe
        keys = [
            item_key("subsystem" if after.subsystem(n) is not None else "block", n) for n in names
        ]
        if not self.apply(lambda _d: after, S.BLK_UNDO_INSERT.format(subsystem=subsystem), keys):
            return []
        blocks = sum(after.block(n) is not None for n in names)
        self.show_message(
            S.BLK_INSERTED.format(subsystem=subsystem, path=chosen, blocks=blocks, links=len(ids))
        )
        return names

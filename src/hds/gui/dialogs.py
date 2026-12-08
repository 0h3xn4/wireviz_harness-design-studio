# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The small windows of the Workbench.

Every dialog is non-modal: it opens with `present()` (show, raise) and never blocks the main
window. Layouts and word wrap give the size; no dialog has a fixed size, so each one fits the
screen at 100, 125 and 150 % scale, also with long names."""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from hds.gui.commands import EDIT_ERRORS, DocStore, conn_id
from hds.gui.icons import icon
from hds.gui.theme import current_theme, mark
from hds.meta import Point, Waiver
from hds.yaml_writer import HarnessDoc

# severity of a finding -> (icon, colour token); the word is in the row too, so colour is not the
# only carrier of the meaning
SEVERITY_ICONS = {
    "error": ("error", "status.critical"),
    "warning": ("warning", "status.caution"),
    "info": ("info", "status.standby"),
}

#: Space between two new blocks on the canvas (scene units).
BLOCK_STEP = 260.0

GETTING_STARTED = """\
1. Click "Add connector". Type a name and the pins, for example 1-8, A1-A8 or 1, 2, GND. \
Click "Add". The dialog stays open for the next connector.
2. Click "Add splice" to add a splice.
3. Click "Wire", then drag from one pin to a different pin. You can also drag from a pin \
without "Wire". Drag again from the same pin to add more wires to it.
4. On the Wires tab, you can paste a wire list from a spreadsheet. The columns are From, To, \
Cable, Signal, Colour, Gauge, Length, Part and Note. From and To are connector:pin, for \
example J1:3.
5. Select an item to change its values in the panel on the right. An empty field means \
"not given". The tool does not fill in values for you.
6. Click "Check" to apply the ECSS rules. A rule that needs a missing value shows as \
"not checked".
7. Click "Export" to write the diagram, the BOM, the harness plan (.ods) and the rule report.
8. "Save" writes a pure WireViz .yml file. Extra data goes to a .meta.yaml file next to it.
9. "File > Open example…" copies an example into a folder and opens it. "Edit > Find…" \
(Ctrl+F) finds an item by name or signal.

The Preview tab needs Graphviz (the "dot" program)."""


def place_new(doc: HarnessDoc, cid: str) -> None:
    """Put a new block to the right of the blocks that have a position."""
    if cid in doc.meta.layout:
        return
    xs = [p.x for k, p in doc.meta.layout.items() if k != cid]
    doc.meta.layout[cid] = Point(max(xs) + BLOCK_STEP if xs else 0.0, 0.0)


# ---- parts of a reviewed parts.json ------------------------------------------------------------
PART_KINDS = {"connector": ("connector",), "wire": ("wire", "cable")}


def parts_for(parts: dict[str, dict[str, Any]], kind: str) -> dict[str, dict[str, Any]]:
    """The parts that can be a `kind` ("connector" or "wire"): those whose category says so, and
    those with no category."""
    words = PART_KINDS.get(kind, ())
    out = {}
    for pid, rec in sorted(parts.items()):
        category = str(rec.get("category") or "").casefold()
        if not category or any(w in category for w in words):
            out[pid] = rec
    return out


def part_details(pid: str, rec: dict[str, Any] | None) -> str:
    """What a part of parts.json is, in one short text: description, maker, approval and
    ratings, as written. A value that the file does not give is "not given"; nothing is filled
    in."""
    if rec is None:
        return f"{pid} is not in the parts list (config/parts.json)."
    maker = rec.get("manufacturer") or "not given"
    if rec.get("part_number"):
        maker += f", part number {rec['part_number']}"
    approval = rec.get("approval") or "not recorded"
    parts = [
        f"{pid}: {rec.get('description') or 'no description'}.",
        f"Maker: {maker}.",
        f"Approval: {approval}.",
    ]
    if rec.get("unverified") is True:
        parts.append("Unverified example data.")
    ratings = rec.get("ratings")
    if isinstance(ratings, dict) and ratings:
        parts.append("Ratings: " + ", ".join(f"{k} {v}" for k, v in sorted(ratings.items())) + ".")
    else:
        parts.append("Ratings: not given.")
    return " ".join(parts)


def note_label(text: str = "") -> QLabel:
    """A label that wraps its words and whose text can be selected and copied."""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _button_row(*buttons: QPushButton) -> QHBoxLayout:
    row = QHBoxLayout()
    row.setSpacing(current_theme().space(8))
    row.addStretch(1)
    for b in buttons:
        b.setAutoDefault(False)
        row.addWidget(b)
    return row


class Dialog(QDialog):
    """Base of every hds dialog: non-modal, movable and resizable. Open it with `present()`."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(False)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setSizeGripEnabled(True)
        theme = current_theme()
        self.box = QVBoxLayout(self)
        gap = theme.space(16)
        self.box.setContentsMargins(gap, gap, gap, gap)
        self.box.setSpacing(theme.space(12))

    def present(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def exec(self) -> int:
        raise RuntimeError("hds dialogs do not block; call present().")


class TextDialog(Dialog):
    """A short text (Getting started, About)."""

    def __init__(self, title: str, text: str, parent: QWidget | None = None) -> None:
        super().__init__(title, parent)
        self.text = note_label(text)
        # plain text: Qt shows no HTML, so the text cannot load an image or open a link
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.text.setOpenExternalLinks(False)
        # a line of about 70 characters; a width in characters follows the font and the scale
        self.text.setMinimumWidth(self.text.fontMetrics().averageCharWidth() * 70)
        self.box.addWidget(self.text)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(close))


def about_text() -> str:
    import hds
    import wireviz

    return (
        f"Harness Design Studio {hds.__version__}\n"
        f"WireViz {wireviz.__version__}\n\n"
        "Harness Design Studio edits WireViz harness files.\n"
        "WireViz makes the diagram and the BOM.\n"
        "Licence: GNU General Public License version 3 (GPL-3.0). "
        "This program comes with no warranty."
    )


# ---- add a connector ----------------------------------------------------------------------------
class AddConnectorDialog(Dialog):
    """Name, pins (`8`, `1-8`, `A1-A8`, `1, 2, GND`), type, subtype and, when a reviewed
    `parts.json` is loaded, the part (the sidecar `part_id`). "Add" adds one connector in one
    undo step; the dialog stays open for the next one."""

    added = Signal(str)

    def __init__(
        self,
        store: DocStore,
        parent: QWidget | None = None,
        parts: Callable[[], dict[str, dict[str, Any]]] = dict,
    ) -> None:
        super().__init__("Add connector", parent)
        self.store = store
        self.parts = parts
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.name = QLineEdit()
        self.pins = QLineEdit()
        self.pins.setPlaceholderText("8, 1-8, A1-A8 or 1, 2, GND")
        self.type = QLineEdit()
        self.type.setPlaceholderText("not given")
        self.subtype = QLineEdit()
        self.subtype.setPlaceholderText("not given")
        self._parts: dict[str, dict[str, Any]] = {}
        self.part = QComboBox()
        self.part.setAccessibleName("Part")
        # a long description must not make the dialog wider than the screen
        self.part.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.part.setMinimumContentsLength(24)
        self.part.currentIndexChanged.connect(self._show_part)
        self.part_note = note_label()
        # about 60 characters a line: the text of a part stays short in height
        self.part_note.setMinimumWidth(self.part_note.fontMetrics().averageCharWidth() * 60)
        form.addRow("Name", self.name)
        form.addRow("Pins", self.pins)
        form.addRow("Type", self.type)
        form.addRow("Subtype", self.subtype)
        form.addRow("Part", self.part)
        self.form = form
        self.box.addLayout(form)
        self.box.addWidget(self.part_note)
        self.note = note_label()
        self.box.addWidget(self.note)
        self.add_button = QPushButton("Add")
        mark(self.add_button, "primary")
        self.close_button = QPushButton("Close")
        self.add_button.clicked.connect(self.submit)
        self.close_button.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.add_button, self.close_button))
        for edit in (self.name, self.pins, self.type, self.subtype):
            edit.returnPressed.connect(self.submit)
        self.reset()

    def reset(self) -> None:
        self.name.setText(self.store.doc.next_id("J"))
        for edit in (self.pins, self.type, self.subtype):
            edit.clear()
        self.fill_parts()
        self.name.setFocus()
        self.name.selectAll()

    def fill_parts(self) -> int:
        """The part list from the reviewed parts.json; the Part row is hidden without one."""
        parts = parts_for(self.parts(), "connector")
        self._parts = parts
        self.part.blockSignals(True)
        self.part.clear()
        self.part.addItem("not given", "")
        for pid, rec in parts.items():
            desc = rec.get("description")
            self.part.addItem(f"{pid}: {desc}" if desc else pid, pid)
            self.part.setItemData(
                self.part.count() - 1, part_details(pid, rec), Qt.ItemDataRole.ToolTipRole
            )
        self.part.blockSignals(False)
        self.form.setRowVisible(self.part, bool(parts))
        self._show_part()
        return len(parts)

    def _show_part(self) -> None:
        pid = self.part.currentData() or ""
        self.part_note.setText(part_details(pid, self._parts.get(pid)) if pid else "")
        self.part_note.setVisible(bool(pid))

    def present(self) -> None:
        if not self.isVisible():
            self.reset()
            self.note.clear()
        super().present()

    def submit(self) -> str | None:
        """Add the connector. Returns its name, or None (the reason is shown in the dialog)."""
        cid = self.name.text().strip()
        pins = self.pins.text()
        ctype = self.type.text().strip() or None
        subtype = self.subtype.text().strip() or None
        part = str(self.part.currentData() or "") if self.form.isRowVisible(self.part) else ""

        def edit(doc: HarnessDoc) -> list[str]:
            notes = doc.add_connector(cid, pins, type=ctype, subtype=subtype)
            place_new(doc, cid)
            if part:
                doc.meta.connectors[cid] = replace(doc.meta.connector(cid), part_id=part)
            return notes

        try:
            edit(self.store.doc.copy())
        except EDIT_ERRORS as exc:
            self.note.setText(str(exc).strip("'\""))
            return None
        notes = self.store.apply(f"Add connector {cid}", edit)
        if notes is None:
            return None
        self.store.select([conn_id(cid)])
        self.note.setText(" ".join([f"Added {cid}.", *notes]))
        self.store.message.emit(f"Added connector {cid}.")
        self.added.emit(cid)
        self.reset()
        return cid


# ---- the rule check -----------------------------------------------------------------------------
class WaiveDialog(Dialog):
    """Asks the written reason for a waiver (required). "Waive" adds it in one undo step."""

    waived = Signal()

    def __init__(
        self, store: DocStore, rule_id: str, target: str, parent: QWidget | None = None
    ) -> None:
        super().__init__("Waive a warning", parent)
        self.store = store
        self.rule_id = rule_id
        self.target = target
        # A target such as CONNECTOR:PIN is one long word; let the label break it after ":".
        shown = target.replace(":", ":\u200b")
        self.box.addWidget(note_label(f"Rule {rule_id} on {shown}. Write why it is acceptable."))
        self.reason = QLineEdit()
        self.reason.setPlaceholderText("Reason (required)")
        self.box.addWidget(self.reason)
        self.error = note_label()
        self.box.addWidget(self.error)
        self.ok_button = QPushButton("Waive")
        mark(self.ok_button, "primary")
        cancel = QPushButton("Cancel")
        self.ok_button.clicked.connect(self.submit)
        cancel.clicked.connect(self.close)
        self.reason.returnPressed.connect(self.submit)
        self.box.addLayout(_button_row(self.ok_button, cancel))

    def submit(self) -> bool:
        reason = self.reason.text().strip()
        if not reason:
            self.error.setText("Write a reason. A waiver without a reason is not permitted.")
            return False
        waiver = Waiver(self.rule_id, self.target, reason)

        def edit(doc: HarnessDoc) -> None:
            doc.meta.waivers.append(waiver)

        self.store.apply(f"Waive {self.rule_id} on {self.target}", edit)
        self.waived.emit()
        self.close()
        return True


def _drc() -> Any:
    """The rule check (`hds.drc`), imported when it is needed. Raises ImportError."""
    drc = importlib.import_module("hds.drc")
    if not callable(getattr(drc, "run_drc", None)):
        raise ImportError("hds.drc has no run_drc")
    return drc


def _fix_text(fix: str) -> str:
    return f"How to fix: {fix}" if fix else ""


class CheckDialog(Dialog):
    """Runs the ECSS rules (`hds.drc.run_drc`) on the document and lists the findings, the
    waived findings with their reason and the rules that are not checked. "Show" selects the
    target of the selected finding on the canvas (`show_items`)."""

    show_items = Signal(list)  # list[str] of selection ids

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Check ECSS rules", parent)
        self.store = store
        self.config_dir = config_dir
        self.report: Any = None
        self.summary = note_label()
        self.box.addWidget(self.summary)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Rule", "Target", "Text"])
        self.tree.setRootIsDecorated(True)
        self.tree.setWordWrap(True)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.box.addWidget(self.tree, 1)
        self.fix = note_label()  # how to fix the selected finding (the tool changes nothing)
        self.box.addWidget(self.fix)
        self.run_button = QPushButton(icon("check"), "Check again")
        self.show_button = QPushButton("Show")
        self.show_button.setToolTip("Select the target of the finding on the canvas")
        self.waive_button = QPushButton("Waive…")
        close = QPushButton("Close")
        self.run_button.clicked.connect(self.run)
        self.show_button.clicked.connect(self.show_selected)
        self.waive_button.clicked.connect(self.waive_selected)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.run_button, self.show_button, self.waive_button, close))
        self.waive_dialog: WaiveDialog | None = None
        self._findings: list[Any] = []
        store.changed.connect(self._stale)
        self._update_buttons()

    def present(self) -> None:
        self.run()
        super().present()

    def _stale(self) -> None:
        if self.report is not None:
            self.summary.setText('The harness changed. Click "Check again".')

    def run(self) -> Any:
        """Run the rules. Returns the report, or None when the check cannot run."""
        from hds.adapter import HarnessError, view_of
        from hds.config import ConfigError, load_config

        self.tree.clear()
        self._findings = []
        self.report = None
        self._update_buttons()
        try:
            drc = _drc()
        except ImportError:
            self.summary.setText("The rule check is not installed.")
            return None
        doc = self.store.doc
        try:
            view = view_of(doc.data, doc.meta, load_config(self.config_dir()))
            report = drc.run_drc(view)
        except (HarnessError, ConfigError, OSError) as exc:
            self.summary.setText(f"The check cannot run: {exc}")
            return None
        self.report = report
        self._fill(report)
        return report

    def _group(self, text: str) -> QTreeWidgetItem:
        item = QTreeWidgetItem(self.tree, [text])
        item.setFirstColumnSpanned(True)
        item.setExpanded(True)
        item.setFont(0, current_theme().font(weight=600))
        return item

    def _fill(self, report: Any) -> None:
        findings = list(report.findings)
        waived = list(report.waived)
        not_checked = list(report.not_checked)
        errors = sum(1 for f in findings if f.severity == "error")
        self.summary.setText(
            f"{errors} errors, {len(findings) - errors} warnings, {len(waived)} waived, "
            f"{len(not_checked)} rules not checked."
        )
        group = self._group(f"Findings ({len(findings)})")
        for f in findings:
            item = QTreeWidgetItem(group, [f"{f.severity}: {f.rule_id}", f.target, f.message])
            item.setIcon(0, icon(*SEVERITY_ICONS.get(f.severity, SEVERITY_ICONS["info"])))
            tip = (f.message, f.requirement, _fix_text(getattr(f, "fix", "")))
            item.setToolTip(2, "\n".join(x for x in tip if x))
            item.setData(0, Qt.ItemDataRole.UserRole, len(self._findings))
            self._findings.append(f)
        reasons = {(w.rule_id, w.target): w.reason for w in self.store.doc.meta.waivers}
        group = self._group(f"Waived ({len(waived)})")
        for f in waived:
            reason = reasons.get((f.rule_id, f.target), "")
            item = QTreeWidgetItem(group, [f.rule_id, f.target, f"Reason: {reason}"])
            item.setIcon(0, icon("pass", "status.normal"))
        group = self._group(f"Not checked ({len(not_checked)})")
        for n in not_checked:
            item = QTreeWidgetItem(group, [n.rule_id, "", n.reason])
            item.setIcon(0, icon("not-checked", "state.notchecked"))
            item.setToolTip(2, f"{n.reason}\n{n.requirement}")
        self._update_buttons()

    def selected_finding(self) -> Any:
        items = self.tree.selectedItems()
        if len(items) != 1:
            return None
        index = items[0].data(0, Qt.ItemDataRole.UserRole)
        return self._findings[index] if isinstance(index, int) else None

    def _update_buttons(self) -> None:
        f = self.selected_finding()
        self.waive_button.setEnabled(f is not None and f.severity == "warning")
        self.show_button.setEnabled(f is not None and bool(self.targets_of(f)))
        fix = getattr(f, "fix", "") if f is not None else ""
        self.fix.setText(_fix_text(fix) if fix else "Select a finding to see how to fix it.")

    def targets_of(self, finding: Any) -> list[str]:
        from hds.gui.lookup import target_items

        return target_items(self.store.doc, str(getattr(finding, "target", "")))

    def show_selected(self) -> list[str]:
        """Select the target of the selected finding on the canvas. Returns the selection ids."""
        f = self.selected_finding()
        ids = self.targets_of(f) if f is not None else []
        if not ids:
            self.fix.setText("The target of this finding is not on the canvas.")
            return []
        self.show_items.emit(ids)
        return ids

    def waive_selected(self) -> WaiveDialog | None:
        f = self.selected_finding()
        if f is None or f.severity != "warning":
            return None
        if self.waive_dialog is not None:
            self.waive_dialog.close()
            self.waive_dialog.deleteLater()
        self.waive_dialog = WaiveDialog(self.store, f.rule_id, f.target, self)
        self.waive_dialog.waived.connect(self.run)
        self.waive_dialog.present()
        return self.waive_dialog


# ---- export -------------------------------------------------------------------------------------
def export_all(
    store: DocStore, folder: Path, config_dir: Path | None = None
) -> tuple[list[Path], list[str]]:
    """What `hds export` writes, for the document of the editor: the `.yml` (and `.meta.yaml`),
    the WireViz outputs, the harness plan (.ods) and the rule report. Returns the files written
    and the steps that failed (each failed step is reported; the others are made)."""
    from hds.adapter import load_harness

    folder.mkdir(parents=True, exist_ok=True)
    stem = store.path.stem if store.path else "harness"
    yml = folder / f"{stem}.yml"
    written: list[Path] = []
    failed: list[str] = []
    if store.path is not None and yml.resolve() == store.path.resolve():
        store.save()
        written.append(yml)
    else:
        path, meta = store.doc.save(yml)
        written += [p for p in (path, meta) if p is not None]
    inputs = len(written)

    def step(name: str, fn: Callable[[], list[Path]]) -> None:
        try:
            written.extend(fn())
        except Exception as exc:  # report every step that fails, make the others
            failed.append(f"{name}: {exc}")

    def render() -> list[Path]:
        from hds.cli import DEFAULT_FORMATS, render_files

        return render_files(yml, folder, DEFAULT_FORMATS)

    view: list[Any] = []

    def get_view() -> Any:
        if not view:
            view.append(load_harness(yml, None, config_dir))
        return view[0]

    def plan() -> list[Path]:
        from hds.ods import verify_plan, write_plan

        out = write_plan(get_view(), folder / f"{stem}.ods")
        failed.extend(f"plan check: {p}" for p in verify_plan(out, get_view()))
        return [out]

    def drc() -> list[Path]:
        report = _drc().run_drc(get_view())
        txt = folder / f"{stem}.drc.txt"
        js = folder / f"{stem}.drc.json"
        txt.write_text(report.to_text().rstrip("\n") + "\n", encoding="utf-8", newline="\n")
        js.write_text(
            json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        return [txt, js]

    def provenance() -> list[Path]:
        from hds.provenance import write_provenance

        return [write_provenance(get_view(), folder, written[inputs:])]

    step("diagram and BOM", render)
    step("harness plan", plan)
    step("design rules", drc)
    step("provenance", provenance)
    return written, failed


def folder_state(store: DocStore, folder: Path | None, config_dir: Path | None = None) -> str:
    """One line on the outputs in `folder`, from its provenance file: current, or out of date
    against the document of the editor (as the export would write it) and the config folder.
    Empty when the folder holds no provenance file of this harness."""
    from hds.config import load_config
    from hds.provenance import (
        InputFile,
        check_outputs,
        input_files,
        provenance_path,
        sha256_bytes,
    )

    if folder is None:
        return ""
    stem = store.path.stem if store.path else "harness"
    prov = provenance_path(folder, stem)
    if not prov.is_file():
        return ""
    try:
        doc = [InputFile(f"{stem}.yml", "harness", sha256_bytes(store.doc.to_yaml().encode()))]
        meta = store.doc.to_meta()
        if meta is not None:
            doc.append(InputFile(f"{stem}.meta.yaml", "sidecar", sha256_bytes(meta.encode())))
        config = input_files(None, None, load_config(config_dir), base=folder)
        result = check_outputs(prov, [*doc, *config])
    except (OSError, ValueError) as exc:
        return f"The outputs in this folder cannot be checked: {exc}"
    if result.ok:
        return f"The {len(result.current)} outputs in this folder are current."
    first = (result.lines() or [""])[0]
    return f"The outputs in this folder are out of date ({first}). Export again."


class _FolderRow(QWidget):
    """A folder field with a "Choose…" button."""

    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Folder")
        self.button = QPushButton(icon("open"), "Choose…")
        self.button.setAutoDefault(False)
        self.button.clicked.connect(self.choose)
        row.addWidget(self.edit, 1)
        row.addWidget(self.button)

    def choose(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, self.title, self.edit.text())
        if folder:
            self.edit.setText(folder)

    def folder(self) -> Path | None:
        text = self.edit.text().strip()
        return Path(text) if text else None


class ExportDialog(Dialog):
    """Choose a folder and write the WireViz outputs, the plan (.ods) and the rule report."""

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__("Export", parent)
        self.store = store
        self.config_dir = config_dir
        self.box.addWidget(
            note_label(
                "Writes the .yml file, the diagram (SVG, PNG, HTML), the BOM (TSV), the "
                "harness plan (.ods), the rule report and the provenance file into the folder."
            )
        )
        self.folder = _FolderRow("Export folder")
        self.box.addWidget(self.folder)
        self.state = note_label()
        self.box.addWidget(self.state)
        self.folder.edit.textChanged.connect(self.check_folder)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.export_button = QPushButton("Export")
        mark(self.export_button, "primary")
        close = QPushButton("Close")
        self.export_button.clicked.connect(self.export)
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.export_button, close))

    def present(self) -> None:
        if not self.folder.edit.text() and self.store.path is not None:
            self.folder.edit.setText(str(self.store.path.parent))
        self.check_folder()
        super().present()

    def check_folder(self) -> str:
        """Show whether the outputs in the folder are current (from its provenance file)."""
        text = folder_state(self.store, self.folder.folder(), self.config_dir())
        self.state.setText(text)
        self.state.setVisible(bool(text))
        return text

    def export(self) -> list[Path]:
        folder = self.folder.folder()
        if folder is None:
            self.outcome.setText("Choose a folder.")
            return []
        if self.store.is_empty:
            self.outcome.setText("The harness is empty. Add a connector first.")
            return []
        try:
            written, failed = export_all(self.store, folder, self.config_dir())
        except (*EDIT_ERRORS, OSError) as exc:
            self.outcome.setText(f"Export stopped: {exc}")
            return []
        lines = [f"Wrote {len(written)} files to {folder}."]
        lines += [f"Not done: {f}" for f in failed]
        self.outcome.setText("\n".join(lines))
        self.check_folder()
        self.store.message.emit(lines[0] if not failed else "Export: some steps failed.")
        return written


# ---- config and parts ---------------------------------------------------------------------------
def _import_parts() -> Callable[[Path, Path], Any]:
    for name in ("hds.drc.parts", "hds.parts_import"):
        try:
            mod = importlib.import_module(name)
        except ImportError:
            continue
        fn = getattr(mod, "import_parts", None)
        if callable(fn):
            return fn  # type: ignore[no-any-return]
    raise ImportError("The parts import is not installed.")


def edit_targets() -> list[str]:
    """Each FILE.KEY that the Config window can set, as `config --set` takes it."""
    from hds.config import CONFIG_FILES, settable

    return [f"{name}.{key}" for name in CONFIG_FILES for key in settable(name)]


def import_summary(result: Any) -> str:
    """One short text for the result of a parts import."""
    counts = [
        f"{len(getattr(result, key))} {key}"
        for key in ("added", "updated", "unchanged")
        if isinstance(getattr(result, key, None), list)
    ]
    text = f"Parts: {', '.join(counts)}." if counts else str(result)
    problems = getattr(result, "problems", None) or []
    if problems:
        text += f" {len(problems)} rows were left out. First: {problems[0]}"
    return text


def library_text(folder: Path | None) -> str:
    """The parts library of `parts.json` (`_library`, typed by a person) and the last file that
    `import-parts` read (`_imports`), in one short text."""
    from hds.config import library_record

    lib, imports = library_record(folder)
    parts = [f"{k} {lib[k]}" for k in ("name", "version", "source", "date") if k in lib]
    text = "Parts library: " + (", ".join(parts) if parts else "not stated (_library)") + "."
    if imports:
        last = imports[-1]
        more = f" ({len(imports)} imports)" if len(imports) > 1 else ""
        text += f" Last import: {last['file']}, SHA-256 {last['sha256'][:12]}…{more}."
    return text


def _value_text(value: object) -> str:
    """A value as a person types it: a text as it is, anything else as JSON."""
    if value is None:
        return ""
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


class ConfigDialog(Dialog):
    """Choose the config folder, write the opt-in ECSS profile, import a parts list, set or unset
    one key (the planner of `config --set`)."""

    folder_changed = Signal(object)  # Path | None

    def __init__(self, folder: Path | None = None, parent: QWidget | None = None) -> None:
        super().__init__("Config and parts", parent)
        self.box.addWidget(
            note_label(
                "The config folder holds the values that the rules need (derating, EMC, "
                "segregation, parts) and the label format of the harness plan. The tool does "
                "not invent values: a rule without them is not checked."
            )
        )
        self.folder = _FolderRow("Config folder")
        if folder is not None:
            self.folder.edit.setText(str(folder))
        self.box.addWidget(self.folder)
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.use_button = QPushButton("Use folder")
        mark(self.use_button, "primary")
        self.profile_button = QPushButton("Write ECSS profile")
        self.profile_button.setToolTip(
            "Writes the ECSS-Q-ST-30-11C files as placeholders. A person must review them."
        )
        self.parts_button = QPushButton("Import parts…")
        close = QPushButton("Close")
        self.use_button.clicked.connect(self.use_folder)
        self.profile_button.clicked.connect(self.write_profile)
        self.parts_button.clicked.connect(self.choose_parts)
        close.clicked.connect(self.close)
        self.box.addLayout(
            _button_row(self.use_button, self.profile_button, self.parts_button, close)
        )
        self.key = QComboBox()
        self.key.addItems(edit_targets())
        self.key.setAccessibleName("Key")
        self.value = QLineEdit()
        self.value.setPlaceholderText("Value, for example 0.5, true or a text")
        self.value.setAccessibleName("Value")
        form = QFormLayout()
        form.addRow("Key", self.key)
        form.addRow("Value", self.value)
        self.box.addLayout(form)
        self.set_button = QPushButton("Set")
        self.set_button.setToolTip("Writes the value into the file, with the checks of the rules.")
        self.unset_button = QPushButton("Unset")
        self.set_button.clicked.connect(self.set_value)
        self.unset_button.clicked.connect(self.unset_value)
        self.key.currentTextChanged.connect(self.show_value)
        self.box.addLayout(_button_row(self.set_button, self.unset_button))
        self.library = note_label()
        self.box.addWidget(self.library)
        self.show_value()

    def _folder(self, create: bool) -> Path | None:
        folder = self.folder.folder()
        if folder is None:
            self.outcome.setText("Choose a folder.")
            return None
        if create:
            folder.mkdir(parents=True, exist_ok=True)
        elif not folder.is_dir():
            self.outcome.setText(f"There is no folder {folder}.")
            return None
        return folder

    def use_folder(self) -> Path | None:
        folder = self._folder(create=False)
        if folder is not None:
            self.folder_changed.emit(folder)
            self.outcome.setText(f"The rules use the config folder {folder}.")
            self.show_value()
        return folder

    def show_value(self) -> None:
        """The value of the chosen key in the folder, and the parts library."""
        from hds.config import current_value

        folder = self.folder.folder()
        self.value.setText(_value_text(current_value(folder, self.key.currentText())))
        self.library.setText(library_text(folder))

    def set_value(self) -> list[Path]:
        return self.edit(self.value.text())

    def unset_value(self) -> list[Path]:
        return self.edit(None)

    def edit(self, text: str | None) -> list[Path]:
        """Set (or with None remove) the chosen key: the same planner and checks as
        `config --set`. A refused value changes no file."""
        from hds.config import plan_edits

        folder = self._folder(create=True)
        if folder is None:
            return []
        try:
            plan = plan_edits(folder, [(self.key.currentText(), text)])
            written = plan.write()
        except (OSError, ValueError) as exc:
            self.outcome.setText(f"Not changed: {exc}")
            return []
        lines = [e.text()[:1].upper() + e.text()[1:] + "." for e in plan.edits]
        self.outcome.setText(" ".join(lines + plan.notes()))
        self.folder_changed.emit(folder)
        self.show_value()
        return written

    def write_profile(self) -> list[Path]:
        from hds import config

        writer = getattr(config, "write_profile", None)
        profiles = getattr(config, "PROFILES", ())
        if writer is None or not profiles:
            self.outcome.setText("The ECSS profile is not installed.")
            return []
        try:
            folder = self._folder(create=True)
            if folder is None:
                return []
            written = list(getattr(config, "init_config", lambda d: [])(folder))
            written += list(writer(folder, profiles[0], False))
        except (OSError, ValueError) as exc:
            self.outcome.setText(f"Cannot write the profile: {exc}")
            return []
        self.folder_changed.emit(folder)
        self.outcome.setText(
            f"Wrote {len(set(written))} files with placeholder values to {folder}. "
            "Review the values, then set placeholder to false."
        )
        return written

    def choose_parts(self) -> None:
        source, _ = QFileDialog.getOpenFileName(
            self,
            "Import parts",
            "",
            "Parts lists (*.csv *.tsv *.json *.xlsx);;All files (*)",
        )
        if source:
            self.import_parts(Path(source))

    def import_parts(self, source: Path) -> Any:
        folder = self._folder(create=True)
        if folder is None:
            return None
        try:
            result = _import_parts()(source, folder)
        except (ImportError, OSError, ValueError) as exc:
            self.outcome.setText(f"Cannot import the parts: {exc}")
            return None
        self.outcome.setText(import_summary(result))
        self.folder_changed.emit(folder)
        self.show_value()
        return result

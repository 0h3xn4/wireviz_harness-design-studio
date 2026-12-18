# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Export window: every output of the harness, written in a worker thread."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QMessageBox, QPushButton, QWidget

from hds.drc import run_drc
from hds.export import STEPS, ExportResult, export_harness, modified_outputs
from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.commands import EDIT_ERRORS, DocStore
from hds.gui.dialogs import Dialog, _button_row, _FolderRow, config_line, document_view, note_label
from hds.gui.theme import mark


# ---- export -------------------------------------------------------------------------------------
class _ExportRelay(QObject):
    step = Signal(str)
    done = Signal(object)  # ExportResult or the exception that stopped the export


class _ExportJob(QRunnable):
    """`hds.export.export_harness` in a worker thread: the window stays responsive (AUD-27)."""

    def __init__(self, relay: _ExportRelay, yml: Path, folder: Path, config: Path | None) -> None:
        super().__init__()
        self.relay = relay
        self.yml = yml
        self.folder = folder
        self.config = config

    def run(self) -> None:
        try:
            result: object = export_harness(
                self.yml,
                self.folder,
                config_dir=self.config,
                force=True,  # the window asked about changed outputs before
                progress=self.relay.step.emit,
            )
        except Exception as exc:  # shown in the window; the export of the CLI raises the same
            result = exc
        self.relay.done.emit(result)


def folder_state(store: DocStore, folder: Path | None, config_dir: Path | None = None) -> str:
    """One line on the outputs in `folder`, from its provenance file: current, or out of date
    against the document of the editor (as the export would write it) and the config folder.
    Empty when the folder holds no provenance file of this harness."""
    from hds.adapter import config_for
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
        kind_config = config_for(config_dir, store.doc.meta)  # the files of its kind too
        # the config files and the library files of library-drift (roadmap R12)
        config = input_files(None, None, kind_config, base=folder, meta=store.doc.meta)
        result = check_outputs(prov, [*doc, *config])
    except (OSError, ValueError) as exc:
        return S.OUTPUTS_UNCHECKED.format(error=exc)
    if result.ok:
        return S.OUTPUTS_CURRENT.format(n=len(result.current))
    first = (result.lines() or [""])[0]
    return S.OUTPUTS_OUT_OF_DATE.format(first=first)


class ExportDialog(Dialog):
    """Choose a folder and write the WireViz outputs, the plan (.ods), the rule report and the
    provenance file (`hds.export`, the same as the command line). The questions come first (open
    rule errors, outputs changed by hand, another harness file of the same name), then the
    harness is saved or copied, then the export runs in a worker thread."""

    finished = Signal(object)  # ExportResult, or None when the export stopped

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
        save: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(S.EXPORT_TITLE, parent)
        self.store = store
        self.config_dir = config_dir
        self.save = save or self._save
        self.exported: ExportResult | None = None
        self._lines: list[str] = []
        self._filled_for: Path | None = None
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._relay = _ExportRelay(self)
        self._relay.step.connect(self._step, Qt.ConnectionType.QueuedConnection)
        self._relay.done.connect(self._done, Qt.ConnectionType.QueuedConnection)
        self.config_line = note_label()
        self.box.addWidget(self.config_line)
        self.box.addWidget(note_label(S.EXPORT_TEXT))
        self.folder = _FolderRow(S.EXPORT_FOLDER)
        self.box.addWidget(self.folder)
        self.state = note_label()
        self.box.addWidget(self.state)
        self.folder.edit.textChanged.connect(self.check_folder)
        # Enter in the folder field exports, as the button (UX-FILES-01)
        self.folder.edit.returnPressed.connect(lambda: self.export())
        self.outcome = note_label()
        self.box.addWidget(self.outcome)
        self.export_button = QPushButton(S.EXPORT)
        mark(self.export_button, "primary")
        # the folder of the outputs on the clipboard, after an export (UX-FILES-04, rule 6)
        self.copy_button = QPushButton(S.COPY_FOLDER_PATH)
        self.copy_button.setVisible(False)
        self.copy_button.clicked.connect(self.copy_folder)
        close = QPushButton(S.CLOSE)
        self.export_button.clicked.connect(lambda _checked=False: self.export())
        close.clicked.connect(self.close)
        self.box.addLayout(_button_row(self.copy_button, self.export_button, close))

    def _save(self) -> bool:
        self.store.save()
        return True

    @property
    def busy(self) -> bool:
        return not self.export_button.isEnabled()

    def present(self) -> None:
        # the folder of this harness: a folder filled in for another harness is replaced (AUD-24)
        path = self.store.path
        if path != self._filled_for and not self.busy:
            self.folder.edit.setText(str(path.parent) if path is not None else "")
            self.outcome.setText("")
            self.copy_button.setVisible(False)
            self._filled_for = path
        self.check_folder()
        super().present()

    def copy_folder(self) -> str | None:
        """Put the folder of the last export on the clipboard. Returns it."""
        if self.exported is None:
            return None
        text = str(self.exported.folder)
        QGuiApplication.clipboard().setText(text)
        self.store.message.emit(S.PATH_COPIED.format(path=text))
        return text

    def check_folder(self) -> str:
        """Show whether the outputs in the folder are current (from its provenance file)."""
        self.config_line.setText(config_line(self.config_dir(), self.store.doc.meta.harness.kind))
        text = folder_state(self.store, self.folder.folder(), self.config_dir())
        self.state.setText(text)
        self.state.setVisible(bool(text))
        return text

    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go`."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle(title)
        box.setText(text)
        yes = box.addButton(go, QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Cancel)
        box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        name_controls(box)
        box.exec()
        return box.clickedButton() is yes

    def _show(self, lines: list[str]) -> None:
        self.outcome.setText("\n".join(lines))
        self.adjustSize()  # the text of the outcome can be longer than before (AUD-57)

    def _open_errors(self) -> int:
        """The open errors of the harness in the editor (the same check as Check)."""
        from hds.adapter import HarnessError
        from hds.config import ConfigError

        try:
            return len(run_drc(document_view(self.store, self.config_dir())).errors)
        except (HarnessError, ConfigError, OSError):
            return 0  # the export itself reports why the harness cannot be read

    @staticmethod
    def _changed_text(folder: Path, stem: str, changed: list[str]) -> str:
        """The replace question: the changed outputs, and how many written test results the
        plan holds and where the export keeps it (HF3-04)."""
        from hds.ods import copy_name, plan_path, written_results

        text = S.ASK_CHANGED_TEXT.format(files=", ".join(changed))
        plan = plan_path(folder, stem)
        written = written_results(plan) if plan.name in changed else 0
        if written:
            text = S.ASK_CHANGED_PLAN.format(
                plan=plan.name, n=written, copy=copy_name(plan).name
            ) + ("\n\n" + text if len(changed) > 1 else "")
        return text

    def export(self, wait: bool = False) -> ExportResult | None:
        """Ask, save or copy the harness, and start the export. With `wait`, block until it is
        done and return its result (tests); else the result comes with `finished`."""
        folder = self.folder.folder()
        if self.busy:
            return None
        if folder is None:
            self._show([S.CHOOSE_A_FOLDER])
            return None
        if self.store.is_empty:
            self._show([S.EXPORT_EMPTY])
            return None
        stem = self.store.path.stem if self.store.path else "harness"
        yml = folder / f"{stem}.yml"
        own = self.store.path is not None and yml.resolve() == self.store.path.resolve()
        try:
            changed = modified_outputs(folder, stem)
            if changed and not self.confirm(
                S.ASK_CHANGED_TITLE, self._changed_text(folder, stem, changed), S.ASK_CHANGED_GO
            ):
                self._show([S.EXPORT_CANCELLED])
                return None
            errors = self._open_errors()
            if errors and not self.confirm(
                S.ASK_ERRORS_TITLE,
                S.ASK_ERRORS_TEXT.format(n=errors, name=yml.name),
                S.ASK_ERRORS_GO,
            ):
                self._show([S.EXPORT_CANCELLED])
                return None
            self._lines = []
            if own:  # the Save of the window: it asks about a file changed on disk (AUD-26)
                if not self.store.is_saved or self.store.disk_changed():
                    if not self.save():
                        self._show([S.EXPORT_NOT_SAVED])
                        return None
                    self._lines.append(S.EXPORT_SAVED_FIRST.format(name=yml.name))
            else:
                text = self.store.doc.to_yaml()
                if (
                    yml.is_file()
                    and yml.read_text(encoding="utf-8") != text
                    and not self.confirm(
                        S.ASK_YML_TITLE, S.ASK_YML_TEXT.format(name=yml.name), S.ASK_YML_GO
                    )
                ):  # another harness of the same name (AUD-62)
                    self._show([S.EXPORT_CANCELLED])
                    return None
                folder.mkdir(parents=True, exist_ok=True)
                self.store.doc.copy().save(yml)  # an export: the document keeps its folder
                self._lines.append(S.EXPORT_COPIED.format(name=yml.name))
        except (*EDIT_ERRORS, OSError) as exc:
            self._show([S.EXPORT_STOPPED.format(error=exc)])
            return None
        self.exported = None
        self._busy(True)
        self._pool.start(_ExportJob(self._relay, yml, folder, self.config_dir()))
        if wait:
            self.wait()
        return self.exported

    def wait(self) -> None:
        """Block until the running export is done and its result is shown."""
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()

    def _busy(self, on: bool) -> None:
        self.export_button.setEnabled(not on)
        self.export_button.setText(S.EXPORT_BUSY if on else S.EXPORT)
        self.folder.setEnabled(not on)
        if on:
            self.copy_button.setVisible(False)  # the folder of the export before
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._show([*self._lines, S.EXPORT_RUNNING.format(step=STEPS[0])])
        else:
            self.unsetCursor()

    def _step(self, name: str) -> None:
        self._show([*self._lines, S.EXPORT_RUNNING.format(step=name)])
        self.store.message.emit(S.EXPORT_RUNNING.format(step=name))

    def _done(self, result: object) -> None:
        self._busy(False)
        if not isinstance(result, ExportResult):
            self._show([*self._lines, S.EXPORT_STOPPED.format(error=result)])
            self.store.message.emit(S.EXPORT_STOPPED.format(error=result))
            self.finished.emit(None)
            return
        self.exported = result
        self.copy_button.setVisible(True)
        folder = result.folder
        n = len(result.files)
        lines = [
            S.EXPORT_WROTE.format(n=n, folder=folder)
            if result.provenance is not None
            else S.EXPORT_WROTE_NO_PROVENANCE.format(n=n, folder=folder),
            *self._lines,
        ]
        if result.kept is not None:
            n, name = result.kept_written, result.kept.name
            lines.append(
                S.EXPORT_KEPT_PLAN.format(n=n, name=name)
                if n
                else S.EXPORT_KEPT_CHANGED.format(name=name)
            )
        if result.rules is not None:
            errors = result.open_errors
            lines.append(S.EXPORT_RULES_OPEN.format(n=errors) if errors else S.EXPORT_RULES_CLEAN)
        if any(f.endswith(".svg") for f in map(str, result.files)):  # the drawing was made
            lines.append(
                S.EXPORT_REVISION.format(revision=result.revision)
                if result.revision
                else S.EXPORT_NO_REVISION
            )
        lines += [S.EXPORT_NOT_DONE.format(step=f) for f in result.failed]
        lines += [
            S.EXPORT_NOT_DONE.format(step=S.PLAN_CHECK.format(problem=p))
            for p in result.plan_problems
        ]
        self._show(lines)
        self.check_folder()
        self.store.message.emit(lines[0] if result.ok else S.EXPORT_SOME_FAILED)
        self.finished.emit(result)

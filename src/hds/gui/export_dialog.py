# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Export window: every output of the harness, written in a worker thread."""

from __future__ import annotations

import contextlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QCoreApplication,
    QObject,
    QRunnable,
    QSignalBlocker,
    QSize,
    Qt,
    QThreadPool,
    Signal,
)
from PySide6.QtGui import QGuiApplication, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QWidget,
)

from hds.drc import run_drc
from hds.export import STEPS, ExportResult, export_harness, keeps_plan, modified_outputs
from hds.gui import strings as S
from hds.gui.a11y import field_help, name_controls, set_text, status_hushed
from hds.gui.commands import EDIT_ERRORS, DocStore
from hds.gui.dialogs import (
    Dialog,
    MessageBox,
    _button_row,
    _FolderRow,
    config_line,
    document_view,
    note_label,
)
from hds.gui.pdf_option import (
    LabelsOption,
    OverviewOption,
    PdfOption,
    labels_done_lines,
    line_up,
    overview_done_line,
    pdf_done_line,
)
from hds.gui.theme import mark


# ---- export -------------------------------------------------------------------------------------
class _ExportRelay(QObject):
    step = Signal(str)
    done = Signal(object)  # ExportResult or the exception that stopped the export


class _ExportJob(QRunnable):
    """`hds.export.export_harness` in a worker thread: the window stays responsive (AUD-27)."""

    def __init__(
        self,
        relay: _ExportRelay,
        yml: Path,
        folder: Path,
        config: Path | None,
        overview_pdf: bool = False,
        pdf: bool = False,
        paper: str = "A3",
        force: bool = True,
        overview_paper: str = "A3",
        labels: bool = False,
    ) -> None:
        super().__init__()
        self.labels = labels
        self.force = force
        self.overview_paper = overview_paper
        self.relay = relay
        self.yml = yml
        self.folder = folder
        self.config = config
        self.overview_pdf = overview_pdf
        self.pdf, self.paper = pdf, paper

    def run(self) -> None:
        try:
            result: object = export_harness(
                self.yml,
                self.folder,
                config_dir=self.config,
                force=self.force,  # the window asked about changed outputs before
                progress=self.relay.step.emit,
                overview_pdf=self.overview_pdf,  # the tick Connection overview (PDF), R102
                pdf=self.pdf,  # the tick PDF for print (R91)
                paper=self.paper,
                overview_paper=self.overview_paper,  # the paper beside the overview tick
                labels=self.labels,  # the tick Label list (.csv), R142
                dot_retry=True,  # a stopped dot is tried once more, as `export` does (R226)
            )
        except Exception as exc:  # shown in the window; the export of the CLI raises the same
            result = exc
        self.relay.done.emit(result)


def drawing_line(revision: str, sub_version: str | None) -> str:
    """The revision line of the result with the latest change of the register beside it, as the
    PDF title frame prints it: `Revision A (2026-12-15), Sub-Version SV002, P/N W201` (VIS5-09,
    decision D2). Unchanged when the register is empty."""
    if not sub_version:
        return revision
    head, sep, pn = revision.partition(", P/N ")
    return f"{head}, {S.EXPORT_SUB_VERSION.format(version=sub_version)}{sep}{pn}"


FRAME_ROOM = 40  # px of the screen height kept for the title bar of the window
RESULT_LEAST_LINES = 3  # a window made low keeps this many lines of the result; the rest scrolls


class _ResultArea(QScrollArea):
    """The result of the export: as high as its text when the window has the room, else it
    scrolls (VIS5-14: a narrow window cut the last lines). The label inside stays the outcome
    line of the window (a `NoteLabel`: hidden while empty, said aloud when it changes)."""

    def __init__(self, label: QLabel) -> None:
        super().__init__()
        self.label = label
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # the text is read, not a stop of Tab
        self.setWidget(label)
        label.clear()  # setWidget shows it: hidden again while it has no text

    def _text_height(self) -> int:
        if not self.label.text():
            return 0
        width = self.viewport().width() if self.isVisible() else self.label.sizeHint().width()
        return max(self.label.heightForWidth(max(width, 1)), self.label.sizeHint().height())

    def sizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        return QSize(self.label.sizeHint().width(), self._text_height())

    def minimumSizeHint(self) -> QSize:  # noqa: N802 (Qt name)
        least = self.label.fontMetrics().lineSpacing() * RESULT_LEAST_LINES
        return QSize(0, min(self._text_height(), least))


def folder_state(store: DocStore, folder: Path | None, config_dir: Path | None = None) -> str:
    """One line on the outputs in `folder`, from its provenance file: current, or out of date
    against the files that an export would read now and the config folder. A saved harness is
    the file on disk (the export reads it, HF5-01); a harness with unsaved edits, or one that
    has no file yet, is the document of the editor as the export would write it (HF5-14). The
    names are relative to the folder of the harness, as `export_harness` records them. Empty
    when the folder holds no provenance file of this harness."""
    from hds.adapter import config_for
    from hds.meta import meta_path_for
    from hds.project_status import checked_outputs
    from hds.provenance import (
        InputFile,
        input_files,
        provenance_path,
        sha256_bytes,
    )

    if folder is None:
        return ""
    path = store.path
    stem = path.stem if path else "harness"
    prov = provenance_path(folder, stem)
    if not prov.is_file():
        return ""
    try:
        kind_config = config_for(config_dir, store.doc.meta)  # the files of its kind too
        if path is not None and store.is_saved and not store.disk_changed():
            inputs = list(input_files(path, meta_path_for(path), kind_config, meta=store.doc.meta))
        else:
            inputs = [
                InputFile(f"{stem}.yml", "harness", sha256_bytes(store.doc.to_yaml().encode()))
            ]
            meta = store.doc.to_meta()
            if meta is not None:
                inputs.append(
                    InputFile(f"{stem}.meta.yaml", "sidecar", sha256_bytes(meta.encode()))
                )
            # the config files and the library files of library-drift (roadmap R12)
            base = path.parent if path is not None else folder
            inputs += input_files(None, None, kind_config, base=base, meta=store.doc.meta)
        result = checked_outputs(prov, inputs)  # also what the provenance lacks (V645-S-05)
    except (OSError, ValueError) as exc:
        return S.OUTPUTS_UNCHECKED.format(error=exc)
    if result.ok:
        return S.OUTPUTS_CURRENT.format(n=len(result.current))
    plan = f"{stem}.ods"
    others = result.reasons or result.failed or result.stale or result.missing or result.old
    if result.modified == [plan] and not others:  # filled in by the bench (CHK-C08)
        return S.OUTPUTS_PLAN_FILLED.format(file=plan)
    first = (result.lines() or [""])[0]
    if result.newer:  # an export here would replace newer outputs with older ones (UPG-14)
        return S.OUTPUTS_NEWER.format(first=first, version=result.newer)
    return S.OUTPUTS_OUT_OF_DATE.format(first=first)


def last_export_elsewhere(store: DocStore, folder: Path | None) -> str:
    """A line when the folder of the last export of the open harness (`outputs_folder`, the
    folder that `export --project`, `drc --project` and the trace matrix read) holds outputs and
    `folder` is another one (HF5-04); else empty."""
    from hds.ods import outputs_folder, plan_path, written_results
    from hds.provenance import provenance_path

    path = store.path
    if path is None or folder is None:
        return ""
    last = outputs_folder(path.parent, path.stem)
    if not provenance_path(last, path.stem).is_file():
        return ""
    try:
        if last.resolve() == folder.resolve():
            return ""
        shown = last.resolve().relative_to(path.parent.resolve()).as_posix() or "."
    except ValueError:
        shown = str(last)
    except OSError:
        return ""
    n = written_results(plan_path(last, path.stem)) or 0
    return S.EXPORT_LAST_ELSEWHERE.format(name=path.stem, folder=shown, n=n)


class ExportDialog(Dialog):
    """Choose a folder and write the WireViz outputs, the plan (.ods), the rule report and the
    provenance file (`hds.export`, the same as the command line); with the tick Connection
    overview (PDF) also `<harness>.overview.pdf` (R102, `export --overview-pdf`), with the tick
    Label list (.csv) also `<harness>.labels.csv` (R142, `export --labels`). The questions
    come first (open rule errors, outputs changed by hand), then the harness is saved and its own
    file is exported into the folder (HF5-01; a harness with no file yet is written into the folder,
    after a question when the folder holds another harness file of that name), then the export
    runs in a worker thread. The folder starts at the folder of the last export (HF5-04)."""

    finished = Signal(object)  # ExportResult, or None when the export stopped

    def __init__(
        self,
        store: DocStore,
        config_dir: Callable[[], Path | None] = lambda: None,
        parent: QWidget | None = None,
        save: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(S.EXPORT_TITLE, parent)
        self._running = False  # an export runs in the worker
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
        field_help(self.folder.edit, S.EXPORT_FOLDER_HELP)  # the intro is one sentence (A11YWIN-03)
        self.box.addWidget(self.folder)
        self.pdf_option = PdfOption()  # the PDF for the cable maker (R91), remembered
        self.box.addWidget(self.pdf_option)
        # the connection overview PDF next to the plan (R102, `export --overview-pdf`): off by
        # default, so an export writes what it wrote before; on the paper chosen beside it, A3
        # until another one is chosen (`--paper`, VIS4-07)
        self.overview_option = OverviewOption()
        self.overview_tick = self.overview_option.tick
        self.box.addWidget(self.overview_option)
        line_up(self.pdf_option, self.overview_option)  # the paper boxes in one column (VIS5-14)
        # the label list for the label printer (R142, `export --labels`): remembered
        self.labels_option = LabelsOption()
        self.box.addWidget(self.labels_option)
        self.state = note_label()
        self.box.addWidget(self.state)
        self.folder.edit.textChanged.connect(self.check_folder)
        # Enter in the folder field exports, as the button (UX-FILES-01)
        self.folder.edit.returnPressed.connect(lambda: self.export())
        self.outcome = note_label()
        self.result_area = _ResultArea(self.outcome)
        self.box.addWidget(self.result_area, 1)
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
        return self._running

    def present(self) -> None:
        # the folder of the last export of this harness (HF5-04), else its own folder; a folder
        # filled in for another harness is replaced (AUD-24)
        path = self.store.path
        if path != self._filled_for and not self.busy:
            from hds.ods import outputs_folder

            start = outputs_folder(path.parent, path.stem) if path is not None else None
            self.folder.edit.setText(str(start) if start is not None else "")
            self._tick_pdf_as_last(start, path.stem if path is not None else "")
            self.outcome.setText("")
            self.copy_button.setVisible(False)
            self._filled_for = path
        self.check_folder()
        super().present()

    def _tick_pdf_as_last(self, folder: Path | None, stem: str) -> bool:
        """The tick *PDF for print* of a harness filled in: on when the last export of this
        harness wrote its PDF (its provenance file in `folder` lists `<stem>.pdf`), as Export
        project exports a harness again for a missing PDF (HF10-11: the remembered tick of
        another harness left it off, and the delivery lost its PDF); else the remembered tick.
        The remembered tick is not changed by this. Returns the tick."""
        from hds.provenance import provenance_path, read_provenance

        on = self.pdf_option.remembered()
        if not on and folder is not None and stem:
            try:
                doc = read_provenance(provenance_path(folder, stem))
                on = any(
                    isinstance(o, dict) and o.get("file") == f"{stem}.pdf"
                    for o in doc.get("outputs") or ()
                )
            except (OSError, ValueError):
                pass
        with QSignalBlocker(self.pdf_option.tick):  # not remembered for the other harnesses
            self.pdf_option.tick.setChecked(on)
        return on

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
        kind = self.store.doc.meta.harness.kind
        self.config_line.setText(config_line(self.config_dir(), kind, harness=self.store.path))
        folder = self.folder.folder()
        lines = [folder_state(self.store, folder, self.config_dir())]
        lines.append(last_export_elsewhere(self.store, folder))
        text = "\n".join(line for line in lines if line)
        self.state.setText(text)
        self.state.setVisible(bool(text))
        return text

    def confirm(self, title: str, text: str, go: str) -> bool:
        """Ask one question; True when the person chooses `go`."""
        box = MessageBox(self)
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
        self.result_area.updateGeometry()
        self.adjustSize()  # the text of the outcome can be longer than before (AUD-57)
        self._fit_minimum()

    # ---- the least size (VIS6-11) -------------------------------------------------------------
    def _fit_minimum(self) -> None:
        """The smallest height of the window for its width: each wrapped text keeps the
        height its lines need and the result gives way (it scrolls); made small, the intro was
        cut through its last line. Never higher than the screen."""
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

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt name)
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():  # the texts wrap anew
            self._fit_minimum()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 (Qt name)
        super().showEvent(event)
        self._fit_minimum()

    def _open_errors(self) -> int:
        """The open errors of the harness in the editor (the same check as Check)."""
        from hds.adapter import HarnessError
        from hds.config import ConfigError

        try:
            # no drawing here, in the window thread: the rule that needs it is a warning, and a
            # `dot` that does not answer would hold the window (CHKH-03, A11Y-110)
            view = document_view(self.store, self.config_dir())
            return len(run_drc(view, drawing=False).errors)
        except (HarnessError, ConfigError, OSError):
            return 0  # the export itself reports why the harness cannot be read

    def _changed_text(self, folder: Path, stem: str, changed: list[str]) -> str:
        """The replace question: the changed outputs, and how many written test results the
        plan holds and where the export keeps it (HF3-04); when its tests changed, how many
        are new, changed and gone, and where the retest list is (R168)."""
        from hds.ods import copy_name, plan_path, written_results

        text = S.ASK_CHANGED_TEXT.format(files=", ".join(changed))
        plan = plan_path(folder, stem)
        written = written_results(plan) if plan.name in changed else 0
        if written:
            head = S.ASK_CHANGED_PLAN.format(plan=plan.name, n=written, copy=copy_name(plan).name)
            why = self._not_carried(folder)
            if why:  # the real reason, not only "changed" (V645-U-01)
                head += " " + S.ASK_CHANGED_WHY.format(reason=why)
            retest = self._retest_counts(plan)
            if retest:
                head += " " + S.ASK_CHANGED_RETEST.format(counts=retest)
            text = head + ("\n\n" + text if len(changed) > 1 else "")
        return text

    def _not_carried(self, folder: Path) -> str:
        """Why the export does not carry the written results of the plan over
        (`hds.ods.carry_reason`, V645-U-01); empty when it cannot tell."""
        from hds.adapter import HarnessError
        from hds.config import ConfigError
        from hds.ods import carry_reason

        try:
            return carry_reason(folder, document_view(self.store, self.config_dir()))
        except (HarnessError, ConfigError, OSError, ValueError):
            return ""

    def _retest_counts(self, plan: Path) -> str:
        """`1 new, 3 changed, 1 gone, 2 unchanged tests` of the harness in the editor against
        the filled plan, when a test is new, changed, renamed or gone (R168); else empty."""
        from hds.ods import read_retest

        try:
            found = read_retest(document_view(self.store, self.config_dir()), plan)
        except Exception:  # the question asks without the counts; the export reports why
            return ""
        return found.counts_text() if found.different else ""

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
        # A harness with a file is exported from that file (saved first) into any folder, as
        # `hds export FILE -o OUT`: the folder rules and the provenance read the project, not a
        # copy outside it (HF5-01). A harness with no file yet is written into the folder.
        own = self.store.path is not None
        stem = self.store.path.stem if self.store.path else "harness"
        yml = self.store.path if self.store.path is not None else folder / f"{stem}.yml"
        try:
            changed = modified_outputs(folder, stem)
            keep = None  # a filled plan of an unchanged, saved harness stays (HF6-03)
            if changed and own and self.store.is_saved and not self.store.disk_changed():
                keep = keeps_plan(yml, folder, self.config_dir())
            if (
                changed
                and keep is None
                and not self.confirm(
                    S.ASK_CHANGED_TITLE, self._changed_text(folder, stem, changed), S.ASK_CHANGED_GO
                )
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
        opt = self.pdf_option
        job = _ExportJob(
            self._relay,
            yml,
            folder,
            self.config_dir(),
            overview_pdf=self.overview_tick.isChecked(),
            pdf=opt.pdf,
            paper=opt.paper,
            overview_paper=self.overview_option.paper,
            force=keep is None,
            labels=self.labels_option.labels,
        )
        self._pool.start(job)
        if wait:
            self.wait()
        return self.exported

    def wait(self) -> None:
        """Block until the running export is done and its result is shown."""
        self._pool.waitForDone()
        QCoreApplication.sendPostedEvents(self._relay)
        QCoreApplication.processEvents()

    def _busy(self, on: bool) -> None:
        self._running = on
        # a button with the focus stays on while it runs (a press does nothing, its text says
        # Exporting…): greyed, it would hand the focus to Close, and a second Space or Enter
        # would close the window (A11Y-110, A11Y3-08); else it is greyed
        self.export_button.setEnabled(not on or self.export_button.hasFocus())
        set_text(self.export_button, S.EXPORT_BUSY if on else S.EXPORT)
        self.folder.setEnabled(not on)
        self.pdf_option.setEnabled(not on)
        self.overview_option.setEnabled(not on)
        self.labels_option.setEnabled(not on)
        if on:
            self.copy_button.setVisible(False)  # the folder of the export before
            self.setCursor(Qt.CursorShape.BusyCursor)
            self._show([*self._lines, S.EXPORT_RUNNING.format(step=STEPS[0])])
        else:
            self.unsetCursor()
            # Qt moved the focus to Close when the button was greyed out: back on the button,
            # so that Space or Enter after the result does not close the window (A11Y3-08)
            focus = QApplication.focusWidget()
            if focus is None or focus.window() is self:
                self.export_button.setFocus()

    def _step(self, name: str) -> None:
        self._show([*self._lines, S.EXPORT_RUNNING.format(step=name)])
        with status_hushed():  # the window's line says it (A11Y3-04)
            self.store.message.emit(S.EXPORT_RUNNING.format(step=name))

    def _done(self, result: object) -> None:
        self._busy(False)
        if not isinstance(result, ExportResult):
            self._show([*self._lines, S.EXPORT_STOPPED.format(error=result)])
            with self._hushed():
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
        if result.plan_kept is not None:
            lines.append(S.EXPORT_PLAN_KEPT.format(n=result.plan_kept, name=f"{result.stem}.ods"))
            if result.unnamed_overview:  # the bench must not look for it in the plan (FU-03)
                lines.append(
                    S.EXPORT_PLAN_NO_OVERVIEW.format(
                        name=f"{result.stem}.ods", file=result.unnamed_overview
                    )
                )
        if result.carried is not None:  # only the change register changed (HF7-04)
            lines += _carried_lines(result)
        if result.register_note:  # the harness changed, its change register did not (HF7-01)
            lines.append(result.register_note)
        # the rows of the register that name nothing of the harness and its plan (HF7-05)
        lines += [S.EXPORT_REGISTER_ROW.format(text=t) for t in result.register_problems]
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
                S.EXPORT_REVISION.format(revision=drawing_line(result.revision, result.sub_version))
                if result.revision
                else S.EXPORT_NO_REVISION
            )
        if result.sheet is not None:
            lines.append(pdf_done_line(result.sheet))
        if result.overview is not None:
            lines.append(overview_done_line(result.overview))
        lines += labels_done_lines(result)  # the list and the labels it left out (R142)
        if result.old_labels:  # printed from, an old list puts old labels on the harness
            lines.append(result.old_labels)
        lines += result.pdf_notes
        lines += [S.EXPORT_NOT_DONE.format(step=f) for f in result.failed]
        if result.old_drawing:  # the folder looks complete, but its drawing is old (CHKH-04)
            lines.append(result.old_drawing)
        lines += [
            S.EXPORT_NOT_DONE.format(step=S.PLAN_CHECK.format(problem=p))
            for p in result.plan_problems
        ]
        self._show(lines)
        if result.dot_stopped:  # the line says "Try again": the button that does it (R200)
            set_text(self.export_button, S.EXPORT_TRY_AGAIN)  # and a screen reader (A11Y-110)
        self.check_folder()
        with self._hushed():
            self.store.message.emit(lines[0] if result.ok else _failed_status(lines))
        self.finished.emit(result)

    def _hushed(self) -> Any:
        """`status_hushed` while the window shows the outcome; closed during the export, the
        status bar line says it aloud, as nothing else does (A11Y-110, R-PERF-33)."""
        return status_hushed() if self.isVisible() else contextlib.nullcontext()


def _failed_status(lines: list[str]) -> str:
    """The status bar line of an export with a step not done: it names the first one. With the
    window closed while it ran, that line is all a person hears (NVDA re-check of A11Y-110: only
    "Export: some steps failed." was said, not that Graphviz was stopped and Try again helps)."""
    prefix = S.EXPORT_NOT_DONE.format(step="")
    first = next((line for line in lines if line.startswith(prefix)), None)
    return S.EXPORT_SOME_FAILED if first is None else f"{S.EXPORT_SOME_FAILED} {first}"


def _carried_lines(result: Any) -> list[str]:
    """The lines of the export `result` (`hds.export.ExportResult`) on a plan written again with
    the typed cells carried over: for the change register (HF7-04, HF8-08) or by this version of
    HDS over a plan of another version (V645-U-01); never a cell dropped without a word."""
    import hds
    from hds.provenance import TOOL_NAME

    plan, old = f"{result.stem}.ods", result.carried_from
    now = f"{TOOL_NAME} {hds.__version__}"
    lines = []
    if result.carried or not result.carried_cells:
        if old:
            lines.append(
                S.EXPORT_PLAN_CARRIED_VERSION.format(n=result.carried, name=plan, now=now, old=old)
            )
        else:
            lines.append(S.EXPORT_PLAN_CARRIED.format(n=result.carried, name=plan))
    if result.carried_cells:  # the other cells the bench typed (HF8-08)
        text = S.EXPORT_PLAN_CARRIED_CELLS_VERSION if old else S.EXPORT_PLAN_CARRIED_CELLS
        lines.append(
            text.format(name=plan, n=result.carried_cells, sheets=result.carried_sheets, now=now)
        )
    if result.not_carried and result.kept is not None:
        text = S.EXPORT_NOT_CARRIED_VERSION if old else S.EXPORT_NOT_CARRIED
        lines.append(
            text.format(
                n=result.not_carried_count, cells=result.not_carried, copy=result.kept.name, old=old
            )
        )
    return lines

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tick *PDF for print* and its paper (roadmap R91) of the Export and Export project windows:
off by default; the choice is remembered (QSettings `export/pdf`, `export/pdf_paper`). The tick
*Connection overview (PDF)* of the Export window (R102) is the same row with its own paper
(`OverviewOption`, `export --overview-pdf --paper`): its paper is remembered
(`export/overview_paper`), its tick is not, so that an export writes what it wrote before. The
tick *Label list (.csv)* (R142, `export --labels`, `LabelsOption`) is remembered as the PDF for
print is (`export/labels`): a bench that prints its labels from the list gets it every time."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QWidget

from hds.gui import strings as S
from hds.gui.recent import settings
from hds.harness_pdf import DEFAULT_SHEET, SHEETS, SheetResult

if TYPE_CHECKING:
    from hds.export import ExportResult
    from hds.overview_pdf import OverviewPdf

PDF_KEY = "export/pdf"
PAPER_KEY = "export/pdf_paper"
OVERVIEW_PAPER_KEY = "export/overview_paper"
LABELS_KEY = "export/labels"


def _on(value: object) -> bool:
    return value is True or (isinstance(value, str) and value.lower() == "true")


class PdfOption(QWidget):
    """A tick and a paper list in one row; each change is remembered at once. `tick_key` None:
    the tick is not remembered (off when the window opens)."""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        label: str = S.EXPORT_PDF,
        tip: str = S.EXPORT_PDF_TIP,
        paper_name: str = S.EXPORT_PDF_PAPER,
        tick_key: str | None = PDF_KEY,
        paper_key: str = PAPER_KEY,
    ) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.tick = QCheckBox(label)
        self.tick.setObjectName("export_pdf")
        self.tick.setToolTip(tip)
        self.paper_box = QComboBox()
        self.paper_box.setObjectName("export_pdf_paper")
        self.paper_box.setAccessibleName(paper_name)
        self.paper_box.setToolTip(paper_name)
        self.paper_box.addItems(list(SHEETS))
        s = settings()
        self.tick_key = tick_key
        if tick_key is not None:
            self.tick.setChecked(_on(s.value(tick_key, False)))
            self.tick.toggled.connect(lambda on: settings().setValue(tick_key, bool(on)))
        paper = s.value(paper_key, DEFAULT_SHEET)
        self.paper_box.setCurrentText(paper if paper in SHEETS else DEFAULT_SHEET)
        self.paper_box.currentTextChanged.connect(lambda t: settings().setValue(paper_key, t))
        row.addWidget(self.tick)
        row.addWidget(self.paper_box)
        row.addStretch(1)

    @property
    def pdf(self) -> bool:
        return self.tick.isChecked()

    def remembered(self) -> bool:
        """The remembered tick (off when it is not remembered)."""
        return self.tick_key is not None and _on(settings().value(self.tick_key, False))

    @property
    def paper(self) -> str:
        return self.paper_box.currentText()


class OverviewOption(PdfOption):
    """The tick *Connection overview (PDF)* with its paper (VIS4-07 in the Workbench): A3 until
    another paper is chosen; the paper is remembered, the tick is off when the window opens."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            label=S.EXPORT_OVERVIEW,
            tip=S.EXPORT_OVERVIEW_TIP,
            paper_name=S.EXPORT_OVERVIEW_PAPER,
            tick_key=None,
            paper_key=OVERVIEW_PAPER_KEY,
        )
        self.tick.setObjectName("export_overview_pdf")
        self.paper_box.setObjectName("export_overview_pdf_paper")


class LabelsOption(QCheckBox):
    """The tick *Label list (.csv)* (R142): off until it is ticked once; the choice is
    remembered at once."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(S.EXPORT_LABELS, parent)
        self.setObjectName("export_labels")
        self.setToolTip(S.EXPORT_LABELS_TIP)
        self.setChecked(_on(settings().value(LABELS_KEY, False)))
        self.toggled.connect(lambda on: settings().setValue(LABELS_KEY, bool(on)))

    @property
    def labels(self) -> bool:
        return self.isChecked()


def labels_done_lines(result: ExportResult) -> list[str]:
    """The lines of the window on the written label list: its file and its count, then the
    labels it left out (not filled in). Empty without a label list."""
    labels = result.labels
    if labels is None or labels.path is None:
        return []
    n = len(labels.rows)
    lines = [S.EXPORT_LABELS_DONE.format(name=labels.path.name, n=n, s="" if n == 1 else "s")]
    note = labels.note(labels.path.name)
    return [*lines, note] if note else lines


def line_up(*options: PdfOption) -> None:
    """Give the ticks of `options` (rows one under the other) one width, so that their paper
    boxes stand in one column: the A3 box of *PDF for print* began at x 133, the one of
    *Connection overview (PDF)* at x 222 (VIS5-14)."""
    widest = max(o.tick.sizeHint().width() for o in options)
    for o in options:
        o.tick.setMinimumWidth(widest)


def pdf_done_line(sheet: SheetResult) -> str:
    """The line of the window on the written PDF."""
    return S.EXPORT_PDF_DONE.format(name=sheet.path.name, summary=sheet.summary())


def overview_done_line(written: OverviewPdf) -> str:
    """The line of the window on the written connection overview PDF: its file, its paper and
    its pages (VIS5-14: the result named the PDF for print only)."""
    n = written.pages
    return S.EXPORT_OVERVIEW_DONE.format(
        name=written.path.name, paper=written.paper, pages=n, s="" if n == 1 else "s"
    )

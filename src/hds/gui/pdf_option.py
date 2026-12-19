# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The tick *PDF for print* and its paper (roadmap R91) of the Export and Export project windows:
off by default; the choice is remembered (QSettings `export/pdf`, `export/pdf_paper`)."""

from __future__ import annotations

from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QWidget

from hds.gui import strings as S
from hds.gui.recent import settings
from hds.harness_pdf import DEFAULT_SHEET, SHEETS, SheetResult

PDF_KEY = "export/pdf"
PAPER_KEY = "export/pdf_paper"


def _on(value: object) -> bool:
    return value is True or (isinstance(value, str) and value.lower() == "true")


class PdfOption(QWidget):
    """A tick and a paper list in one row; each change is remembered at once."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        self.tick = QCheckBox(S.EXPORT_PDF)
        self.tick.setObjectName("export_pdf")
        self.tick.setToolTip(S.EXPORT_PDF_TIP)
        self.paper_box = QComboBox()
        self.paper_box.setObjectName("export_pdf_paper")
        self.paper_box.setAccessibleName(S.EXPORT_PDF_PAPER)
        self.paper_box.setToolTip(S.EXPORT_PDF_PAPER)
        self.paper_box.addItems(list(SHEETS))
        s = settings()
        self.tick.setChecked(_on(s.value(PDF_KEY, False)))
        paper = s.value(PAPER_KEY, DEFAULT_SHEET)
        self.paper_box.setCurrentText(paper if paper in SHEETS else DEFAULT_SHEET)
        self.tick.toggled.connect(lambda on: settings().setValue(PDF_KEY, bool(on)))
        self.paper_box.currentTextChanged.connect(lambda t: settings().setValue(PAPER_KEY, t))
        row.addWidget(self.tick)
        row.addWidget(self.paper_box)
        row.addStretch(1)

    @property
    def pdf(self) -> bool:
        return self.tick.isChecked()

    @property
    def paper(self) -> str:
        return self.paper_box.currentText()


def pdf_done_line(sheet: SheetResult) -> str:
    """The line of the window on the written PDF."""
    return S.EXPORT_PDF_DONE.format(
        name=sheet.path.name,
        paper=sheet.paper,
        pages=sheet.pages,
        s="" if sheet.pages == 1 else "s",
        mm=f"{sheet.text_mm:.1f}",
    )

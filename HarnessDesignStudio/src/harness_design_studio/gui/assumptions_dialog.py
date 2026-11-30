# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The Assumptions window (D-191, S2): what the tool assumes for this project.

    run_dialog(AssumptionsDialog(parent, theme, project))   # dialog_base: shown beside, no wait

Read-only, selectable text in a fixed-width font: the page that `harness-design-studio settings`
prints (`core.settings.render`): every setting with the value in force and where it comes from (the
project, the tool's own default, or not set), the assumptions built into the tool with the settings
that parameterise them, and the fixed definitions. Opened from **Help > Assumptions**. A line above
the text says how a setting is changed; the button *Change settings…* opens *Settings > All
settings* (5.2.0, design section 4.3), where every setting has a field.
"""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget

from harness_design_studio.core import settings
from harness_design_studio.core.model import Project
from harness_design_studio.gui import strings
from harness_design_studio.gui.dialog_base import Dialog
from harness_design_studio.gui.theme import ThemeManager, mark_mono
from harness_design_studio.gui.wrap_label import WrapLabel


class AssumptionsDialog(Dialog):
    blocks = False  # read-only: `run_dialog` shows it beside the window and does not wait

    def __init__(
        self,
        parent: QWidget | None,
        theme: ThemeManager,
        project: Project,
        *,
        change_settings: Callable[[], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("assumptions-dialog")
        self.setWindowTitle(strings.ASSUMPTIONS_TITLE)
        self.resize(theme.px(820), theme.px(600))
        lay = QVBoxLayout(self)
        # how a value is changed: the window itself is read-only (feature audit of 5.1.0, F3)
        self.how = WrapLabel(strings.ASSUMPTIONS_HOW_TO_CHANGE)
        self.how.setObjectName("assumptions-how-to-change")
        self.how.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.how)
        self.text = QPlainTextEdit()
        self.text.setObjectName("assumptions-text")
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.setAccessibleName(strings.ASSUMPTIONS_NAME)
        mark_mono(self.text)
        self.text.setPlainText(settings.render(project))
        lay.addWidget(self.text, 1)
        buttons = QHBoxLayout()
        buttons.addStretch(1)
        self.change = QPushButton(strings.ASSUMPTIONS_CHANGE)
        self.change.setObjectName("assumptions-change")
        self.change.setToolTip(strings.ASSUMPTIONS_CHANGE_TIP)
        self.change.setVisible(change_settings is not None)
        self._change_settings = change_settings
        self.change.clicked.connect(self._open_settings)
        buttons.addWidget(self.change)
        close = QPushButton(strings.CLOSE)
        close.setObjectName("assumptions-close")
        close.clicked.connect(self.accept)
        close.setDefault(True)
        buttons.addWidget(close)
        lay.addLayout(buttons)

    def _open_settings(self) -> None:
        self.accept()
        if self._change_settings is not None:
            self._change_settings()

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The note that the Workbench shows when it opens a harness whose files write words without
quotes that YAML reads as something else (roadmap R167, `hds.yaml_words`): the words with their
line, and *Quote them* or *Not now*. It is one offer the person can decline, never a block: the
file is open behind it either way, and Check lists the words as `yaml-reads-as`."""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtWidgets import QMessageBox, QWidget

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import MessageBox
from hds.yaml_words import MisreadWord

#: the most words that the note lists; Check lists them all
MAX_LINES = 12


def words_lines(words: Sequence[MisreadWord]) -> str:
    """The words, one per line (`relay.yml, line 3, column 22: X1 pinlabels: NO is read as
    false; write 'NO' (in quotes)`), at most `MAX_LINES` of them."""
    lines = [w.text for w in words[:MAX_LINES]]
    if len(words) > MAX_LINES:
        lines.append(S.QUOTE_MORE.format(n=len(words) - MAX_LINES))
    return "\n".join(lines)


def ask_quote_words(
    parent: QWidget, name: str, words: Sequence[MisreadWord], read_only: bool
) -> bool:
    """True when the person chooses Quote them. A read-only file gets the note with OK only."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(S.QUOTE_TITLE)
    text = S.QUOTE_TEXT_READ_ONLY if read_only else S.QUOTE_TEXT
    box.setText(text.format(name=name, n=len(words), lines=words_lines(words)))
    quote = None
    if read_only:
        box.addButton(QMessageBox.StandardButton.Ok)
    else:
        quote = box.addButton(S.QUOTE_THEM, QMessageBox.ButtonRole.AcceptRole)
        later = box.addButton(S.NOT_NOW, QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(quote)
        box.setEscapeButton(later)
    name_controls(box)
    box.exec()
    return quote is not None and box.clickedButton() is quote

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The note that the Workbench shows when it opens a harness whose files write words without
quotes that YAML reads as something else (roadmap R167, `hds.yaml_words`): the words with their
line, and *Quote them* or *Not now*. It is one offer the person can decline, never a block: the
file is open behind it either way, and Check lists the words as `yaml-reads-as`."""

from __future__ import annotations

import html
from collections.abc import Sequence
from functools import partial

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox, QWidget

from hds.gui import strings as S
from hds.gui.a11y import name_controls, plural
from hds.gui.dialogs import MessageBox
from hds.yaml_words import MisreadWord

#: the most words that the note lists; Check lists them all
MAX_LINES = 12
_LIST = "\0"  # where the list of the words goes in the text of the note


def _short(w: MisreadWord) -> str:
    """`X1 pinlabels: NO is read as false; Quote them writes 'NO'`: what YAML reads and what
    Quote them writes, without the longer advice of Check (VIS8-10); the note says that Quote
    them writes each word as its line says, so the line names it (HF10-10: `010 is read as 8`
    alone made people fear an 8); the message whole where the word is `false` itself
    (CHKF-04)."""
    if w.written.lower() == w.read and not w.number:
        return w.message
    return f"{w.place}: {w.written} is read as {w.read}; Quote them writes {w.replacement}"


def words_lines(words: Sequence[MisreadWord], short: bool = False) -> str:
    """The words, one per line (`line 3, col 22: X1 pinlabels: NO is read as false; write 'NO'
    (in quotes)`; `short`: without how to write it), at most `MAX_LINES` of them; with the file
    in front when they are in more than one file (the sentence above names the one file,
    VIS8-10)."""
    files = {w.file for w in words}
    lines = []
    for w in words[:MAX_LINES]:
        where = (
            f"{w.file}, line {w.line}, col {w.column}"
            if len(files) > 1
            else (f"line {w.line}, col {w.column}")
        )
        lines.append(f"{where}: {_short(w) if short else w.message}")
    if len(words) > MAX_LINES:
        lines.append(S.QUOTE_MORE.format(n=len(words) - MAX_LINES))
    return "\n".join(lines)


def note_html(text: str, lines: str) -> str:
    """The note as rich text: the paragraphs of `text` (`_LIST` where the words go), and the
    words as a table, the place in the first column and the word in the second, so that a word
    that wraps stays in its column instead of a wall of lines (VIS8-10)."""
    esc = partial(html.escape, quote=False)
    out = []
    for part in text.split("\n\n"):
        if part != _LIST:
            out.append(f"<p>{esc(part)}</p>")
            continue
        rows = []
        for line in lines.split("\n"):
            where, sep, what = line.partition(": ")
            if sep and ", col " in where:
                rows.append(
                    f'<tr><td style="white-space:pre; padding-right:8px">{esc(where)}</td>'
                    f"<td>{esc(what)}</td></tr>"
                )
            else:  # "… and 4 more"
                rows.append(f'<tr><td colspan="2">{esc(line)}</td></tr>')
        table = '<table cellspacing="0" cellpadding="1" style="margin-top:6px">'
        out.append(f"{table}{''.join(rows)}</table>")
    return "".join(out)


def ask_quote_words(
    parent: QWidget, name: str, words: Sequence[MisreadWord], read_only: bool
) -> bool:
    """True when the person chooses Quote them. A read-only file gets the note with OK only."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle(S.QUOTE_TITLE)
    text = S.QUOTE_TEXT_READ_ONLY if read_only else S.QUOTE_TEXT
    box.setTextFormat(Qt.TextFormat.RichText)
    text = text.format(name=name, words=plural(len(words), "word"), lines=_LIST)
    box.setText(note_html(text, words_lines(words, short=not read_only)))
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

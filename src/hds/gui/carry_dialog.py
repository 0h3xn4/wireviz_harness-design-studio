# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The question after a rename that other files of the project follow (roadmap R43): the list
of the values that would change (`hds.project_rename.Plan.lines`), then **Change them too** (the
default) or **Only here**. Nothing changes in the other files before the person has seen the
list. Esc is *Only here*: the other files are left as they are."""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget

from hds.gui import strings as S
from hds.gui.a11y import name_controls
from hds.gui.dialogs import MessageBox
from hds.project_rename import NAMING_DEVICES, Plan

MAX_LINES = 12  # more lines are summed up in one


def carry_text(plan: Plan, old: str, new: str, why: str) -> str:
    """The text of the question: the values that change (at most MAX_LINES), then why."""
    lines = plan.lines
    shown = lines[:MAX_LINES]
    if len(lines) > MAX_LINES:
        shown.append(S.CARRY_MORE.format(n=len(lines) - MAX_LINES))
    if any(c.key == NAMING_DEVICES for c in plan.changes):
        why = f"{why} {S.CARRY_WHY_NAMING}"  # HF3-21
    return S.CARRY_TEXT.format(old=old, new=new, lines="\n".join(shown), why=why)


def files_text(names: list[str]) -> str:
    """The file names of a message, joined."""
    return ", ".join(names)


def ask_carry(parent: QWidget, plan: Plan, old: str, new: str, why: str) -> bool:
    """True when the person changes the other files too (*Change them too*); False for *Only
    here* or Esc."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(S.CARRY_TITLE)
    box.setText(carry_text(plan, old, new, why))
    go = box.addButton(S.CARRY_GO, QMessageBox.ButtonRole.AcceptRole)
    only = box.addButton(S.CARRY_ONLY, QMessageBox.ButtonRole.RejectRole)
    box.setDefaultButton(go)
    box.setEscapeButton(only)
    name_controls(box)
    box.exec()
    return box.clickedButton() is go

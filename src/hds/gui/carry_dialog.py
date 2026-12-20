# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The question after a rename that other files of the project follow (roadmap R43): the list
of the values that would change (`hds.project_rename.Plan.lines`), then **Change them too** (the
default), **Only here** or **Cancel**. Nothing changes in the other files before the person has
seen the list. Esc is *Cancel*, as in every other question of the Workbench: the rename is taken
back and nothing is written (HF7-10); *Only here* is a button of its own. A question asked after
the change is already on disk (Save as under a new name) has no Cancel: Esc is *Only here*
there, which leaves the other files as they are."""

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


def ask_carry(
    parent: QWidget, plan: Plan, old: str, new: str, why: str, cancel: bool = True
) -> bool | None:
    """True when the person changes the other files too (*Change them too*); False for *Only
    here*; None for *Cancel* or Esc: the caller takes the rename back and writes nothing
    (HF7-10). `cancel` False (the change cannot be taken back): no Cancel, Esc is *Only here*."""
    box = MessageBox(parent)
    box.setIcon(QMessageBox.Icon.Question)
    box.setWindowTitle(S.CARRY_TITLE)
    box.setText(carry_text(plan, old, new, why))
    go = box.addButton(S.CARRY_GO, QMessageBox.ButtonRole.AcceptRole)
    only = box.addButton(S.CARRY_ONLY, QMessageBox.ButtonRole.RejectRole)
    stop = box.addButton(QMessageBox.StandardButton.Cancel) if cancel else only
    box.setDefaultButton(go)
    box.setEscapeButton(stop)
    name_controls(box)
    box.exec()
    clicked = box.clickedButton()
    if clicked is go:
        return True
    return None if cancel and clicked is not only else False

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The parts side of the Config window: the summary of a parts import, the parts library line
and Add MPNs to families… (`FamilyPickDialog`). Split from `hds.gui.config_dialog`."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialogButtonBox,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)

from hds.drc.parts import ImportResult
from hds.gui import strings as S
from hds.gui.dialogs import Dialog, note_label, widen

if TYPE_CHECKING:
    from hds.family_gaps import FamilyGap


def import_summary(result: ImportResult) -> str:
    """One short text for the result of a parts import: the counts, the columns that it read
    and those that it left out (R98: a list with other headings shows at once), and the first
    row that it left out."""
    counts = [
        S.IMPORT_COUNT.format(n=len(names), what=key)
        for key, names in (
            ("added", result.added),
            ("updated", result.updated),
            ("unchanged", result.unchanged),
        )
    ]
    text = S.IMPORT_SUMMARY.format(counts=", ".join(counts))
    taken = ", ".join(f"{heading} -> {key}" for heading, key in result.columns)
    left = ", ".join(result.left_out) or S.NO_COLUMNS
    text += S.IMPORT_COLUMNS.format(taken=taken or S.NO_COLUMNS, left=left)
    if result.problems:
        text += S.IMPORT_LEFT_OUT.format(n=len(result.problems), first=result.problems[0])
    if result.placeholder:
        text += S.IMPORT_STILL_PLACEHOLDER
    return text


def library_text(folder: Path | None) -> str:
    """The parts library of `parts.json` (`_library`, typed by a person) and the last file that
    `import-parts` read (`_imports`), in one short text."""
    from hds.config import library_record

    lib, imports = library_record(folder)
    parts = [f"{k} {lib[k]}" for k in ("name", "version", "source", "date") if k in lib]
    text = S.LIBRARY_RECORD.format(record=", ".join(parts) if parts else S.LIBRARY_NOT_STATED)
    if imports:
        last = imports[-1]
        more = S.N_IMPORTS.format(n=len(imports)) if len(imports) > 1 else ""
        text += S.LAST_IMPORT.format(file=last["file"], sha=last["sha256"][:12], more=more)
    return text


def unread_config(folder: Path | None) -> str:
    """Why the config folder `folder` cannot be read, for the top of the window ("" when it can,
    or when there is no such folder): the values written into it would not be used
    (V645-R-06: a wrong kind folder made by 6.43 took values without a word). When it can: the
    files of its kind folders that hide the base files (`empty_kinds`)."""
    from hds.config import ConfigError, check_config

    if folder is None or not folder.is_dir():
        return ""
    try:
        check_config(folder)
    except (ConfigError, OSError) as exc:
        return S.CONFIG_UNREAD.format(folder=folder, error=exc)
    return empty_kinds(folder)


def empty_kinds(folder: Path | None) -> str:
    """One line for each kind folder of the config folder `folder` whose files hold no value
    and hide the base files (`config --set` into a kind folder wrote them before 6.47.0); ""
    for none. Nothing is removed: the person unsets their `placeholder`."""
    from hds.config import empty_kind_files

    if folder is None or not folder.is_dir():
        return ""
    kinds: dict[str, list[str]] = {}
    for path in empty_kind_files(folder):
        kinds.setdefault(path.parent.name, []).append(path.name)
    return " ".join(
        S.CONFIG_EMPTY_KIND.format(files=", ".join(names), kind=kind)
        for kind, names in kinds.items()
    )


def kinds_case(folder: Path, kind: str | None) -> tuple[Path | None, str] | None:
    """For the folder `kinds` of a config folder: (its config folder, the outcome line), the
    chosen kind staying; for a folder inside a kind folder: (None, why it is refused); None for
    any other folder, a kind folder too (V645-R-01)."""
    from hds.config import KINDS_DIR, kind_of_folder, kinds_folder_problem

    if kind_of_folder(folder) is not None:
        return None
    if folder.name == KINDS_DIR:
        config = folder.parent
        if kind:
            return config, S.CONFIG_KINDS_CHOSEN.format(folder=folder, config=config, kind=kind)
        return config, S.CONFIG_KINDS_ALL.format(folder=folder, config=config)
    problem = kinds_folder_problem(folder)
    return (None, problem) if problem else None


class FamilyPickDialog(Dialog):
    """Add MPNs to families: the family of each MPN that no family of parts.json matches (R104
    TPL-28, VIS4-14). One row for each MPN with the connectors that carry it (a pattern of a
    family matches the MPN wherever it is used), what makes them look like a family member, and
    the choice of the family; every row starts at "leave out", so that pressing Add at once
    adds nothing. Add is the question: it names the file, and Cancel is the default."""

    def __init__(
        self,
        folder: Path,
        families: list[str],
        gaps: list[FamilyGap],
        no_mpn: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(S.FAMILY_GAPS_CONFIRM_TITLE, parent)
        self.folder = folder
        self.no_mpn = no_mpn  # the connectors without an MPN, named in the outcome
        rows: dict[str, list[FamilyGap]] = {}
        for g in gaps:
            if g.pattern is not None:
                rows.setdefault(g.pattern, []).append(g)
        self.patterns = list(rows)
        target = folder / "parts.json"
        self.box.addWidget(note_label(S.FAMILY_GAPS_PICK_TEXT.format(file=target)))
        self.table = QTableWidget(len(rows), len(S.FAMILY_GAPS_COLUMNS))
        self.table.setHorizontalHeaderLabels(list(S.FAMILY_GAPS_COLUMNS))
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setAccessibleName(S.FAMILY_GAPS_PICK_TABLE)
        self.choices: list[QComboBox] = []
        for n, (pattern, of) in enumerate(rows.items()):
            why = ", ".join(dict.fromkeys(g.why for g in of))
            for c, text in enumerate((", ".join(g.where for g in of), pattern, why)):
                item = QTableWidgetItem(text)
                item.setToolTip(text)
                self.table.setItem(n, c, item)
            combo = QComboBox()
            combo.addItem(S.FAMILY_GAPS_LEAVE_OUT, None)
            for family in families:
                combo.addItem(family, family)
            combo.setCurrentIndex(0)
            combo.setAccessibleName(S.FAMILY_GAPS_FAMILY_OF.format(mpn=pattern))
            combo.currentIndexChanged.connect(lambda _i: self._update())
            self.table.setCellWidget(n, len(S.FAMILY_GAPS_COLUMNS) - 1, combo)
            self.choices.append(combo)
        self.table.resizeColumnsToContents()
        self.table.horizontalHeader().setStretchLastSection(True)
        self.box.addWidget(self.table, 1)
        if no_mpn:
            self.box.addWidget(note_label(no_mpn))
        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.add_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.add_button.setText(S.FAMILY_GAPS_ADD)
        self.add_button.setAutoDefault(False)
        self.add_button.setDefault(False)
        cancel = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        cancel.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.box.addWidget(self.buttons)
        widen(self, 100)
        self._update()

    def _update(self) -> None:
        self.add_button.setEnabled(any(c.currentData() is not None for c in self.choices))

    def chosen(self) -> dict[str, list[str]]:
        """Family -> the MPNs chosen for it (an MPN left out is not in it)."""
        out: dict[str, list[str]] = {}
        for pattern, combo in zip(self.patterns, self.choices, strict=True):
            family = combo.currentData()
            if family is not None:
                out.setdefault(str(family), []).append(pattern)
        return out

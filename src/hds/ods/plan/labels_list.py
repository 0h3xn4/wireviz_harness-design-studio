# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The label list for a label printer (roadmap R142): `<stem>.labels.csv`, one row per label to
print, for the software of a label printer that imports a list, so that nobody types the labels
again from the sheet *Labels* of the plan (a `J2` for a `J12` puts a wrong label on a connector).

    labels = label_list(view)          # the rows and the labels that are not filled in
    labels.csv()                       # the text of the file
    write_label_list(view, path)       # the file; -> the LabelList with its path

The rows are the rows of *Labels* (`hds.ods.plan.part_sheets.label_rows`, the same builder), in
the same order and with the same text: the label of the harness, of each connector (in the label
format of the team, `plan.json` `label_format`) and of each end of each wire. The columns are
fixed, so that a template of the printer software maps them once: *Harness* (the harness file),
then the words of the sheet, *Item*, *Kind*, *End* (A or B for a wire), *At* (where the end is),
*Label* (the text to print), and *Count* (the labels of the row to print: 1). The row *harness
kind* of the sheet is not a label to print and is left out. A label that reads `to fill in` on the
sheet is left out of the list too (nobody prints `to fill in`) and named in `missing`, which the
export turns into a warning.

The file is UTF-8 with a byte order mark and CRLF line ends (RFC 4180), the form that the label
printer programs and spreadsheets of Windows read without asking; comma separated."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

from hds.adapter import HarnessView
from hds.files import atomic_write
from hds.ods.plan.base import HARNESS_KIND, TO_FILL
from hds.ods.plan.part_sheets import label_rows

LABEL_LIST_SUFFIX = ".labels.csv"
LABEL_LIST_HEAD = ("Harness", "Item", "Kind", "End", "At", "Label", "Count")
_BOM_MARK = "\ufeff"  # the byte order mark: Windows programs then read the file as UTF-8
_NAMED_MAX = 6  # the items a warning names; the others are counted
_NOT_FILLED = (
    "{file}: {n} label{s} {are} not filled in, so {it} {are} not in the label list: {items}. "
    "The Labels sheet of the plan shows {them} as to fill in; fill {them} in and export again."
)


@dataclass
class LabelList:
    """The rows of the label list (each the cells of `LABEL_LIST_HEAD`), the items whose label
    is not filled in (`missing`, each item once, in the order of the sheet) with the count of
    such labels (`missing_count`: a wire counts both ends), and the file once written."""

    rows: list[tuple[str, ...]] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    missing_count: int = 0
    path: Path | None = None

    def csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(LABEL_LIST_HEAD)
        w.writerows(self.rows)
        return _BOM_MARK + buf.getvalue()

    def note(self, file: str) -> str:
        """The warning on the labels left out, or "" when every label is filled in."""
        n = self.missing_count
        if not n:
            return ""
        items = ", ".join(self.missing[:_NAMED_MAX])
        if len(self.missing) > _NAMED_MAX:
            items += f" and {len(self.missing) - _NAMED_MAX} more"
        one = n == 1
        return _NOT_FILLED.format(
            file=file,
            n=n,
            s="" if one else "s",
            are="is" if one else "are",
            it="it" if one else "they",
            them="it" if one else "them",
            items=items,
        )


def label_list(view: HarnessView) -> LabelList:
    """The label list of the harness `view` (see the module)."""
    out = LabelList()
    for r in label_rows(view):
        if r.kind == HARNESS_KIND:
            continue
        if r.label == TO_FILL:
            out.missing_count += 1
            if r.item not in out.missing:
                out.missing.append(r.item)
            continue
        out.rows.append((view.name, r.item, r.kind, r.end, r.at, str(r.label), "1"))
    return out


def write_label_list(view: HarnessView, path: Path) -> LabelList:
    """Write the label list of `view` to `path` (safely, as every output). Returns it."""
    labels = label_list(view)
    atomic_write(Path(path), labels.csv(), backup=False)
    labels.path = Path(path)
    return labels


__all__ = [
    "LABEL_LIST_HEAD",
    "LABEL_LIST_SUFFIX",
    "LabelList",
    "label_list",
    "write_label_list",
]

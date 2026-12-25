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
sheet, or holds it in part (`EX-DS09S-BS [W101:OBC:to fill in]` for a connector whose
`mates_connector` is not given, HF9 LBL-01), is left out of the list too (nobody prints
`to fill in`) and named with its kind in `missing` (`connector OBC_J1`, LBL-06), which the export
turns into a warning that says where each kind is filled in.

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
    "The Labels sheet of the plan shows {them} as to fill in; fill {them} in and export again "
    "(the harness label in the Inspector with nothing selected, a wire label in the Inspector of "
    "the wire, a connector label from the fields of the label format: the device and the device "
    "connector it mates, its MPN or type)."
)
_LINE_BREAKS = (
    "{file}: the label of {items} holds a line break: some label printer programs read the list "
    "line by line and split that row. Check {them} after the import, or write the label on one "
    "line."
)
#: the words of an item in `missing`, by its kind on the sheet (LBL-06)
_ITEM_WORDS = {"harness": "harness label {item}", "connector": "connector {item}"}
_WIRE_WORDS = ("wire {item} (end {end})", "wire {item} (both ends)")


@dataclass
class LabelList:
    """The rows of the label list (each the cells of `LABEL_LIST_HEAD`), the items whose label
    is not filled in (`missing`, each item once, in the order of the sheet) with the count of
    such labels (`missing_count`: a wire counts both ends), and the file once written."""

    rows: list[tuple[str, ...]] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    missing_count: int = 0
    breaks: list[str] = field(default_factory=list)  # labels with a line break (HF9-29)
    path: Path | None = None

    def csv(self) -> str:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(LABEL_LIST_HEAD)
        w.writerows(self.rows)
        return _BOM_MARK + buf.getvalue()

    def note(self, file: str) -> str:
        """The warning on the labels left out and on the labels with a line break (HF9-29), or
        "" when every label is filled in and on one line."""
        out = []
        n = self.missing_count
        if n:
            one = n == 1
            out.append(
                _NOT_FILLED.format(
                    file=file,
                    n=n,
                    s="" if one else "s",
                    are="is" if one else "are",
                    it="it" if one else "they",
                    them="it" if one else "them",
                    items=_named(self.missing),
                )
            )
        if self.breaks:
            them = "it" if len(self.breaks) == 1 else "them"
            out.append(_LINE_BREAKS.format(file=file, items=_named(self.breaks), them=them))
        return " ".join(out)


def _named(items: list[str]) -> str:
    """The first `_NAMED_MAX` items, then how many more."""
    text = ", ".join(items[:_NAMED_MAX])
    if len(items) > _NAMED_MAX:
        text += f" and {len(items) - _NAMED_MAX} more"
    return text


def label_list(view: HarnessView) -> LabelList:
    """The label list of the harness `view` (see the module)."""
    out = LabelList()
    left: list[tuple[str, str]] = []  # (item, kind) of the labels left out, each item once
    ends: dict[str, list[str]] = {}  # the ends of each wire left out, for its words (LBL-06)
    broken: list[tuple[str, str]] = []  # (item, kind) of the labels with a line break (HF9-29)
    for r in label_rows(view):
        if r.kind == HARNESS_KIND:
            continue
        text = str(r.label)
        if TO_FILL in text:  # all of it, or a field of it (LBL-01)
            out.missing_count += 1
            if r.kind == "wire":
                ends.setdefault(r.item, []).append(r.end)
            if (r.item, r.kind) not in left:
                left.append((r.item, r.kind))
            continue
        out.rows.append((view.name, r.item, r.kind, r.end, r.at, text, "1"))
        if ("\n" in text or "\r" in text) and (r.item, r.kind) not in broken:
            broken.append((r.item, r.kind))
    out.breaks = [_words(item, kind, []) for item, kind in broken]
    out.missing = [_words(item, kind, ends.get(item, [])) for item, kind in left]
    return out


def _words(item: str, kind: str, ends: list[str]) -> str:
    """`harness label W201`, `connector OBC_J1`, `wire W1:1 (both ends)`, `wire W1:1 (end A)`."""
    if kind == "wire" and ends:
        return _WIRE_WORDS[len(ends) > 1].format(item=item, end=ends[0])
    if kind == "wire":
        return f"wire {item}"
    return _ITEM_WORDS.get(kind, "{item}").format(item=item)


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

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The change register of a harness (roadmap R110): the rows of the sidecar list `changes`
(`hds.meta.Change`: version, date, by, text, the WireViz revision it belongs to, the sheets),
the version of a new row, and the text that *Suggest from Git…* proposes for it.

    next_version(meta.changes, change_version(config))   # "SV004" after SV001..SV003
    meta.latest_change.line                              # "SV003, 2026-12-19"
    suggest_text(diff_views(old, now, "v1.2", "now"))    # "Since v1.2: added wire W3:1; ..."

The register is the team template's list of sub-versions (`SV001`, `SV002` …): what changed
since the last delivery, for the cable maker. The harness plan prints it on the sheet
*Change_Register* and the latest version on the *Cover*; the PDF title frame shows the latest
version (`hds.print_sheet`). Nothing is filled in for the person: a new row offers the next
version and the day in the window, and *Suggest from Git…* writes a text only when asked, for
the person to read and change before it is kept.

Human factors: the change typed by hand into an exported spreadsheet is lost at the next export,
and the bench then builds the old version or does not know what to rework. In the sidecar it is
part of the harness, in Git with it, and on every plan and PDF."""

from __future__ import annotations

import re
import string
from collections.abc import Sequence
from pathlib import Path

from hds.adapter import HarnessView
from hds.config import CHANGE_VERSION_DEFAULT, change_version_ok
from hds.diff import HarnessDiff, ObjectChange, diff_views, load_revision
from hds.meta import Change, read_changes

#: The kinds of the harness diff that a suggestion leaves out: the places on the canvas and the
#: register itself are no change of the harness.
NOT_SUGGESTED = frozenset({"layout", "change"})
#: The objects named for each of added, removed and changed; more are counted
MOST_NAMED = 6

_WORDS = {"added": "added", "removed": "removed", "changed": "changed"}


def _number_pattern(pattern: str) -> re.Pattern[str]:
    """The pattern of the versions as a regular expression: `{n}` (with any width) is a run of
    digits, every other character is itself."""
    out: list[str] = []
    for literal, name, _spec, _conv in string.Formatter().parse(pattern):
        out.append(re.escape(literal))
        if name is not None:
            out.append(r"(\d+)")
    return re.compile("".join(out))


def next_version(changes: Sequence[Change], pattern: str = CHANGE_VERSION_DEFAULT) -> str:
    """The version of a new row: the pattern (`plan.json` `change_version`) with the number one
    above the highest number of the versions that follow it, 1 when none does. A version that
    is taken by a row of another form is skipped, so the new version is never in the list."""
    if not change_version_ok(pattern):
        pattern = CHANGE_VERSION_DEFAULT
    rx = _number_pattern(pattern)
    numbers = [int(m.group(1)) for c in changes if (m := rx.fullmatch(c.version))]
    taken = {c.version for c in changes}
    n = max(numbers, default=0) + 1
    while pattern.format(n=n) in taken:
        n += 1
    return pattern.format(n=n)


#: The fields of a change in the order of the columns of Design > Change register…
COLUMNS = ("version", "date", "by", "text", "revision", "sheets")


def change_rows(changes: Sequence[Change]) -> list[list[str]]:
    """The register as rows of texts in the order of `COLUMNS` ("" for a field not given)."""
    return [[getattr(c, k) or "" for k in COLUMNS] for c in changes]


def changes_of_rows(rows: Sequence[Sequence[str]]) -> list[Change]:
    """The register of rows of texts (`change_rows`), read as the sidecar reads it: an empty
    cell is a field not given. Raises `MetaError` (with the path `changes[N].field`) for a row
    without a version, a version twice or a day not in the form 2026-12-31."""
    raw = [{k: v.strip() for k, v in zip(COLUMNS, row, strict=False) if v.strip()} for row in rows]
    return read_changes(raw)


def _object(c: ObjectChange) -> str:
    """One object of the diff in words: `wire W1:2`, `pin J1:3 (colour, length)`."""
    what = f"{c.kind} {c.id}"
    if c.change == "changed" and c.fields:
        what += f" ({', '.join(f.name for f in c.fields)})"
    return what


def suggest_text(diff: HarnessDiff, since: str) -> str:
    """The text that *Suggest from Git…* offers for a new row: what was added, removed and
    changed since the revision `since`, each group naming its first `MOST_NAMED` objects
    (`and 4 more`). The places on the canvas and the register itself are left out. An empty text
    when nothing else changed."""
    found = [c for c in diff.changes if c.kind not in NOT_SUGGESTED]
    if not found:
        return ""
    parts: list[str] = []
    for kind, word in _WORDS.items():
        items = [_object(c) for c in found if c.change == kind]
        if not items:
            continue
        shown = ", ".join(items[:MOST_NAMED])
        more = len(items) - MOST_NAMED
        if more > 0:
            shown += f" and {more} more"
        parts.append(f"{word} {shown}")
    return f"Since {since}: " + "; ".join(parts) + "."


def suggest_from_git(yml: Path, rev: str, now: HarnessView) -> str:
    """`suggest_text` for the harness file `yml` as it is `now` (the open document, unsaved
    changes too) against the same file of the Git revision `rev` (a tag, a branch, a commit),
    read with the local `git show` (`hds.diff.load_revision`). Raises `OSError`
    (`hds.git_show.GitError`: no Git, no repository, no such revision; `FileNotFoundError`: the
    revision has no such file) or `ValueError` (the file of the revision cannot be read)."""
    old = load_revision(rev, f"./{yml.name}", yml.parent)
    return suggest_text(diff_views(old, now, f"{rev}:{yml.name}", "now"), rev)


__all__ = [
    "COLUMNS",
    "MOST_NAMED",
    "NOT_SUGGESTED",
    "change_rows",
    "changes_of_rows",
    "next_version",
    "suggest_from_git",
    "suggest_text",
]

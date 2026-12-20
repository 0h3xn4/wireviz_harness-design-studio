# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The change register of a harness (roadmap R110): the rows of the sidecar list `changes`
(`hds.meta.Change`: version, date, by, text, the WireViz revision it belongs to, the sheets),
the version of a new row, and the text that *Suggest from Git…* proposes for it.

    next_version(meta.changes, change_version(config))   # "SV004" after SV001..SV003
    meta.latest_change.line                              # "SV003, 2026-12-19"
    suggest_text(diff_views(old, now, "v1.2", "now"))    # "Since v1.2: added wire W3:1; ..."
    add_change(Path("W201.yml"), "Pin 3 moved", by="A. Person", pattern="SV{n:03}")

The register is the team template's list of sub-versions (`SV001`, `SV002` …): what changed
since the last delivery, for the cable maker. The harness plan prints it on the sheet
*Change_Register* and the latest version on the *Cover*; the PDF title frame shows the latest
version (`hds.print_sheet`). Nothing is filled in for the person: a new row offers the next
version and the day in the window, and *Suggest from Git…* writes a text only when asked, for
the person to read and change before it is kept.

Human factors: the change typed by hand into an exported spreadsheet is lost at the next export,
and the bench then builds the old version or does not know what to rework. In the sidecar it is
part of the harness, in Git with it, and on every plan and PDF.

`add_change` is the row that `harness-design-studio changes --add` writes (roadmap R122): the
same strict sidecar check as the window, only the sidecar written (its `.bak` kept, the `.yml`
untouched), no day and no name filled in that were not given. Rows are changed and removed in
the window, where undo exists."""

from __future__ import annotations

import re
import string
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from hds.adapter import HarnessView
from hds.config import (
    CHANGE_VERSION_DEFAULT,
    Config,
    ConfigError,
    change_version,
    change_version_ok,
)
from hds.diff import HarnessDiff, ObjectChange, diff_views, load_revision
from hds.meta import Change, MetaError, read_changes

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


def follows_pattern(version: str, pattern: str) -> bool:
    """True when `version` has the form of `pattern` (`SV{n:03}`: `SV` and a number, so `SV003`
    and `SV1`, not `SV-3`, `Rev-A` or `sv1`). A version that does not is taken as typed; the
    window and `changes --add` say so (HF7-06)."""
    if not change_version_ok(pattern):
        pattern = CHANGE_VERSION_DEFAULT
    return _number_pattern(pattern).fullmatch(version) is not None


def off_pattern_note(version: str, pattern: str) -> str:
    """The note for a version typed off the pattern ("" when it follows it)."""
    if not version or follows_pattern(version, pattern):
        return ""
    return f"{version} does not follow the pattern {pattern}; it is kept as typed."


@dataclass(frozen=True)
class VersionPattern:
    """The pattern of a new version of the register, and a line for people that names it and
    where it comes from (HF7-06). `error` is the config error when the default is used because
    the config cannot be read."""

    pattern: str
    note: str
    error: str = ""


def version_pattern(load: Callable[[], Config]) -> VersionPattern:
    """The version pattern of the config that `load` gives (`plan.json` `change_version`), with
    the line that says where it comes from: the kind folder that replaces the base `plan.json`,
    the base file, or the default; when `load` raises (an invalid pattern, a config that cannot
    be read), the default and the error. Shared by Design > Change register… and `changes`."""
    try:
        config = load()
    except (ConfigError, OSError, ValueError) as exc:
        error = " ".join(str(exc).split())
        note = (
            f"New versions: {CHANGE_VERSION_DEFAULT}, the default, because the config folder "
            f"cannot be read: {error}"
        )
        return VersionPattern(CHANGE_VERSION_DEFAULT, note, error)
    pattern = change_version(config)
    f = config.file("plan")
    folder = config.directory
    replaces = bool(f.kind) and folder is not None and (folder / "plan.json").is_file()
    own = f"plan.json of config/kinds/{f.kind}/" if replaces else f.label
    if not f.present:
        where = "the default; plan.json change_version of the config folder gives another"
    elif f.placeholder:
        where = f"the default: {f.label} is not reviewed yet"
    elif f.values().get("change_version") != pattern:
        gives = "replaces config/plan.json and gives" if replaces else "gives"
        where = f"the default: {own} {gives} no change_version"
    else:
        where = f"{own}, which replaces config/plan.json" if replaces else own
    return VersionPattern(pattern, f"New versions: {pattern} ({where}).")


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


#: The words of a field of the harness diff in a suggestion: the labels of the Workbench, not
#: the keys of the files (HF7-18). A field not named here reads as its key with spaces.
FIELD_WORDS = {
    "color": "colour",
    "color_code": "colour code",
    "pincount": "pin count",
    "wirecount": "wire count",
    "mpn": "MPN",
    "spn": "supplier part number",
    "pn": "part number",
    "part_id": "part",
    "ignore_in_bom": "left out of the BOM",
    "hide_disconnected_pins": "free pins hidden",
    "additional_components": "additional parts",
    "strip_a_mm": "strip length A",
    "strip_b_mm": "strip length B",
    "depth_mm": "depth",
    "current_a": "current",
    "max_mating_cycles": "mating cycles",
    "reqs": "requirements",
    "icd_doc": "ICD document",
    "icd_version": "ICD version",
    "icd_link": "ICD link",
    "icd_order": "ICD pin order",
    "icd_note": "CON sheet note",
    "icd_copied_from": "CON sheet copied from",
    "icd_updated": "CON sheet update",
    "box_type": "box connector type",
    "box_gender": "box connector gender",
    "box_name": "box connector name",
    "library_hash": "library hash",
    "length_to": "length measured to",
    "mates_device": "mated device",
    "mates_harness": "mated harness",
    "mates_connector": "mated connector",
    "pigtail": "pigtail code",
    "pigtail_splice": "pigtail leads spliced",
    "pigtail_length": "pigtail lead length",
    "emc_class": "EMC class",
    "fields": "own fields",
}


#: the words of a part of a key that `FIELD_WORDS` does not name (a unit goes, a short form is
#: written as the Workbench writes it)
_TOKEN_WORDS = {"mm": "", "sha256": "hash", "icd": "ICD", "emc": "EMC", "bom": "BOM"}


def field_words(name: str) -> str:
    """A field of the diff in the words of the Workbench: `strip_b_mm` reads `strip length B`,
    `shield_end_a` reads `shield end A`."""
    if name in FIELD_WORDS:
        return FIELD_WORDS[name]
    words = [_TOKEN_WORDS.get(w, w.upper() if len(w) == 1 else w) for w in name.split("_")]
    return " ".join(w for w in words if w) or name


def _kind_words(kind: str) -> str:
    """The kind of an object in words: a record of the sidecar is a record of its connector,
    pin or wire for the person (no file word)."""
    return kind.removeprefix("sidecar ")


def _objects(found: Sequence[ObjectChange], change: str) -> list[str]:
    """The objects of one group (added, removed, changed) in words: `wire W1:2`, `pin J1:3
    (colour, label)`. A drawing object and its sidecar record are one entry (`wire W2:1
    (colour, strip length A)`); the harness record reads `harness`."""
    named: dict[str, list[str]] = {}
    for c in found:
        if c.change != change:
            continue
        kind = _kind_words(c.kind)
        what = kind if c.kind == "sidecar harness" else f"{kind} {c.id}"
        fields = named.setdefault(what, [])
        if change == "changed":
            fields += [w for f in c.fields if (w := field_words(f.name)) not in fields]
    return [f"{what} ({', '.join(fields)})" if fields else what for what, fields in named.items()]


def suggest_text(diff: HarnessDiff, since: str) -> str:
    """The text that *Suggest from Git…* offers for a new row: what was added, removed and
    changed since the revision `since`, each group naming its first `MOST_NAMED` objects
    (`and 4 more`), in the words of the Workbench (`field_words`, no file word such as
    `sidecar`: the cable maker reads it, HF7-18). The places on the canvas and the register
    itself are left out. An empty text when nothing else changed."""
    found = [c for c in diff.changes if c.kind not in NOT_SUGGESTED]
    if not found:
        return ""
    parts: list[str] = []
    for kind, word in _WORDS.items():
        items = _objects(found, kind)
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


_FIELD_PATH = re.compile(r"changes\[\d+\]\.(\w+)")
#: the argument of `changes --add` that gives each field, for a refused value
OPTION_OF = {
    "version": "VERSION",
    "date": "--date",
    "by": "--by",
    "text": "--text",
    "revision": "--revision",
    "sheets": "--sheets",
}


def add_change(
    yml: Path,
    text: str,
    *,
    version: str | None = None,
    date: str | None = None,
    by: str | None = None,
    revision: str | None = None,
    sheets: str | None = None,
    pattern: str = CHANGE_VERSION_DEFAULT,
) -> tuple[Change, Path | None]:
    """Add a row at the end of the change register of the harness `yml` and write its sidecar
    (`HarnessDoc.save_sidecar`: the `.yml` stays as it is, the old sidecar is kept as `.bak`).
    `version` None gives the next version of `pattern` (`next_version`); a day, a name, a
    revision and sheets are written only when given. Returns the row as written and the
    sidecar. Raises `MetaError` (nothing written) for an empty text, a version already in the
    register or a day not in the form 2026-12-31, naming the argument (`--date: ...`); the
    errors of `HarnessDoc.load` for a harness or sidecar that cannot be read."""
    from hds.yaml_writer import HarnessDoc

    if not text.strip():
        raise MetaError("--text: give the text of the change: what changed, for the cable maker.")
    doc = HarnessDoc.load(yml)
    changes = list(doc.meta.changes)
    given = (version or "").strip()
    if version is not None and not given:
        raise MetaError("VERSION: give a version, or leave it out for the next one.")
    for n, c in enumerate(changes, 1):
        if c.version == given:
            raise MetaError(
                f"VERSION: {given} is in the change register of {yml.name} already (row {n}); "
                f"give another version, or leave it out for the next one, "
                f"{next_version(changes, pattern)}."
            )
    row = [given or next_version(changes, pattern), date or "", by or "", text]
    row += [revision or "", sheets or ""]
    try:
        new = changes_of_rows([*change_rows(changes), row])
    except MetaError as exc:
        raise MetaError(
            _FIELD_PATH.sub(lambda m: OPTION_OF.get(m.group(1), m.group(1)), str(exc))
        ) from exc
    doc.meta.changes = new
    return new[-1], doc.save_sidecar(yml)


__all__ = [
    "COLUMNS",
    "FIELD_WORDS",
    "MOST_NAMED",
    "NOT_SUGGESTED",
    "OPTION_OF",
    "VersionPattern",
    "add_change",
    "change_rows",
    "changes_of_rows",
    "field_words",
    "follows_pattern",
    "next_version",
    "off_pattern_note",
    "suggest_from_git",
    "suggest_text",
    "version_pattern",
]

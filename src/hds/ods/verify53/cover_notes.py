# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""What the sheets *Cover*, *Change_Register* and *Notes* must hold, and all front sheets in their
order (`front_expected`)."""

from __future__ import annotations

import string
from typing import Any

from hds.adapter import ConnectorView, HarnessView, company_text
from hds.colours import COLOUR_NAMES
from hds.ods.verify53.base import (
    LEAD_LINE,
    LEGEND,
    Expect,
    _flat,
    _meta_text,
    _nat,
    _revisions,
    _spliced,
    harness_sheet,
)
from hds.ods.verify53.ends_and_labels import _con, _Mate, _mates, _plan_value
from hds.ods.verify53.harness_rows import _harness

COVER_FIELDS = ("harness", "kind", "pn", "revision", "title", "change")


def _cover_text(view: HarnessView, key: str) -> str | None:
    """A text of the cover from `plan.json` (a reviewed file), with the values of its fields in
    braces; None when it is not given, is no such text, or a field has no value."""
    f = view.config.file("plan")
    text = f.values().get(key) if f.usable else None
    if not isinstance(text, str) or not text.strip() or "\n" in text or text != text.strip():
        return None
    revs = _revisions(view)
    values = {
        "harness": view.name,
        "kind": view.meta.harness.kind or "",
        "pn": _meta_text(view, "pn"),
        "revision": revs[-1][0] if revs else "",
        "title": _meta_text(view, "title") or view.name,
        "change": view.meta.changes[-1].version if view.meta.changes else "",
    }
    out: list[str] = []
    for literal, name, spec, conv in _formatter_parts(text):
        out.append(literal)
        if name is None:
            continue
        if name not in COVER_FIELDS or spec or conv or not values[name]:
            return None
        out.append(values[name])
    return "".join(out)


def _cover_given(view: HarnessView, key: str) -> bool:
    """True when a reviewed plan.json gives the cover text `key` in a form that it takes."""
    text = _plan_value(view, key)
    if not isinstance(text, str) or not text.strip() or "\n" in text or text != text.strip():
        return False
    return all(
        n is None or (n in COVER_FIELDS and not s and not c)
        for _l, n, s, c in _formatter_parts(text)
    )


def _formatter_parts(text: str) -> list[tuple[str, str | None, str | None, str | None]]:
    try:
        return list(string.Formatter().parse(text))
    except ValueError:
        return [("", "\x00", None, None)]  # not a field: no text


def _cover(view: HarnessView, tool_line: str) -> Expect:
    e = Expect("Cover", landscape=False, print_range="A2:F40")
    revs = _revisions(view)
    doc_no = _cover_text(view, "cover_document_number")
    release = _cover_text(view, "cover_release")
    for r, label, value in ((1, "Doc.-No.", doc_no), (2, "Version", revs[-1][0] if revs else None),
                            (3, "Release", release)):  # fmt: skip
        e.set(r, 4, label)
        e.given(r, 5, value, label)
    kind = view.meta.harness.kind
    for r, label, value in (
        (4, "Part No.", _meta_text(view, "pn")),
        (5, "Harness label", view.meta.harness.label or ""),
        (
            6,
            "Harness kind",
            f"{kind} ({view.config.types.kind_name(kind) or kind})" if kind else "",
        ),
        (7, "Sub-Version", view.meta.changes[-1].version if view.meta.changes else ""),
    ):
        if value:
            e.set(r, 4, label)
            e.set(r, 5, value)
    last = _cover_fields(e, view)
    if last > 40:
        e.print_range = f"A2:F{last}"
    # A17 and A19 (TPL-24): plan.json cover_title and cover_plan_line when given, else the title
    # and the plan line; a field of them without a value: to fill in
    for r, key, default, what in (
        (16, "cover_title", _meta_text(view, "title") or view.name,
         "Cover title (plan.json cover_title: a field has no value)"),
        (18, "cover_plan_line", f"{view.name} Harness Plan",
         "Cover plan line (plan.json cover_plan_line: a field has no value)"),
    ):  # fmt: skip
        if _cover_given(view, key):
            e.given(r, 0, _cover_text(view, key), what)
        else:
            e.set(r, 0, default)
    if _meta_text(view, "description"):
        e.set(19, 0, _meta_text(view, "description"))
    company = company_text(_meta_text(view, "company"))  # a logo tag gives no text
    e.given(20, 0, company or _cover_text(view, "cover_company"), "Company")
    e.set(22, 0, tool_line)
    e.set(
        23,
        0,
        "This file is written by Harness Design Studio. An export overwrites it; work on a copy.",
    )
    e.set(24, 0, "Provided as is, without warranty (GPL-3.0). Verify before use.")
    e.set(35, 2, "Contact Information")
    e.given(36, 3, _cover_text(view, "cover_contact"), "Contact Information")
    return e


def _field_cell(value: str | int | float | None) -> str:
    """An own field of the harness as the cover shows it: the text, or the number (at most six
    decimals, no trailing zeros); its unit stands in the label (VIS5-19)."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    shown = ("%.6f" % round(float(value), 6)).rstrip("0").rstrip(".")  # noqa: UP031
    return "0" if shown in ("", "-0") else shown


def _cover_fields(e: Expect, view: HarnessView) -> int:
    """The own fields of the harness (R74): those of its kind, then the values of fields the
    project does not list; rows 9 to 16, then 27 to 35, then from row 39 on. Returns the last
    row (1-based; 0: none)."""
    kind = view.meta.harness.kind
    values = dict(view.meta.harness.fields)
    wanted = [f for f in view.config.types.harness_fields if not f.kinds or kind in f.kinds]
    # the unit once, in the label: "Mass measured [g]" over "96.5" (VIS5-19)
    rows = [(f"{f.name} [{f.unit}]" if f.unit else f.name, _field_cell(values.get(f.name)))
            for f in wanted]  # fmt: skip
    names = {f.name for f in wanted}
    rows += [(k, _field_cell(v)) for k, v in view.meta.harness.fields if k not in names]
    places = [*range(8, 16), *range(26, 35)]
    last = 0
    for n, (label, value) in enumerate(rows):
        r = places[n] if n < len(places) else 38 + n - len(places)
        e.set(r, 4, label)
        e.given(r, 5, value, label)
        last = r + 1
    return last


def _register(view: HarnessView, harness: str) -> Expect:
    e = Expect("Change_Register", landscape=True)
    e.set(1, 1, f"Change register of {view.name}")
    for k, t in enumerate(("Version", "Sub-Version", "Date", "Name", "Sheets", "Description")):
        e.set(3, 1 + k, t)
    heads = ("Version", "Sub-Version", "Date", "Name", "Sheets", "Description")
    rows: list[tuple[str | None, ...]] = []
    keys = []
    for key, rec in _revisions(view):
        keys.append(key)
        rows.append((key, "", _flat(rec.get("date")), _flat(rec.get("name")), harness,
                     _flat(rec.get("changelog"))))  # fmt: skip
        rows += [_change_row(c, harness) for c in view.meta.changes if c.revision == key]
    rows += [_change_row(c, harness) for c in view.meta.changes if c.revision not in keys]
    for n, row in enumerate(rows):
        for k, v in enumerate(row):
            if v is None:  # the change register (R110): a date, name or text nobody typed
                e.given(4 + n, 1 + k, None, f"{heads[k]} of {row[1]}")
            elif v != "":
                e.set(4 + n, 1 + k, v)
                if k >= 3:  # Name, Sheets and Description wrap (VIS5-02)
                    e.wrapped.add((4 + n, 1 + k))
    if not rows:
        e.set(4, 1, "No entry in the change register or the revisions of this harness yet "
                    "(Design > Change register…, WireViz metadata: revisions).")  # fmt: skip
    e.print_range = f"B4:G{4 + max(len(rows), 1)}"
    return e


def _change_row(c: Any, harness: str) -> tuple[str | None, ...]:
    """A row of the sidecar change register (R110) on the sheet Change_Register: revision,
    version, date, by, sheets (else the harness sheet), text."""
    by = _flat(c.by) if c.by else None
    text = _flat(c.text) if c.text else None
    return (c.revision or "", c.version, c.date or None, by, _flat(c.sheets) or harness, text)


def _team_notes(view: HarnessView) -> list[tuple[str | None, list[str]]]:
    """plan.json notes of a reviewed file: (None, [line]) for a text, (heading, lines) for a
    group; [] when the value is not such a list."""
    team = _plan_value(view, "notes")
    if not isinstance(team, list) or not team:
        return []
    out: list[tuple[str | None, list[str]]] = []
    for t in team:
        if isinstance(t, str) and t.strip():
            out.append((None, [t]))
            continue
        if not isinstance(t, dict) or sorted(t) != ["heading", "lines"]:
            return []
        head, said = t["heading"], t["lines"]
        if not (isinstance(head, str) and head.strip() and isinstance(said, list) and said):
            return []
        if not all(isinstance(x, str) and x.strip() for x in said):
            return []
        out.append((head, list(said)))
    return out


def _team_rows(e: Expect, team: list[tuple[str | None, list[str]]], r: int, col: int) -> int:
    """The team notes under "Team notes" from row `r` in column `col`; the row after them."""
    e.set(r, col, "Team notes")
    r += 1
    for k, (heading, said) in enumerate(team):
        if heading is not None:
            r += 1 if k else 0
            e.set(r, col, heading)
            r += 1
        for t in said:
            e.set(r, col, t)
            r += 1
    return r


def _code_table(e: Expect, view: HarnessView, name: str, cons: list[ConnectorView], r: int) -> int:
    """The table of one pigtail colour code from row `r` in B and C: the heading, Used by with
    the lead length of each connector (R111: as typed; to fill in for spliced leads without one;
    `not spliced` else), Pin and Color, then the source; the row after it."""
    e.set(r, 1, f"{name} pigtail colour code")
    e.set(r + 1, 1, "Used by")
    e.set(r + 1, 2, "Lead length")
    r += 2
    for c in cons:
        e.set(r, 1, c.id)
        if c.meta.pigtail_length:
            e.set(r, 2, str(c.meta.pigtail_length))
        elif c.meta.pigtail_splice:
            e.given(
                r, 2, None, f"the length of the pigtail leads of {c.id} (sidecar pigtail_length)"
            )
        else:
            e.set(r, 2, "not spliced")
        r += 1
    code = view.config.types.colour_code(name)
    if code is None:
        e.given(r, 1, None, f"the colours of the pigtail colour code {name} "
                "(config/types.json colour_codes)")  # fmt: skip
        return r + 1
    numbers = [int(p) for c in cons for p in c.pins if p.isascii() and p.isdigit()]
    top = max((n for n in numbers if n >= 1), default=0) or len(code.colours)
    top = min(top, len(code.colours))
    e.set(r, 1, "Pin")
    e.set(r, 2, "Color")
    for n in range(1, top + 1):
        colour = code.colours[n - 1]
        words = [colour[i : i + 2] for i in range(0, len(colour), 2)]
        e.set(r + n, 1, n)
        e.set(r + n, 2, "/".join(COLOUR_NAMES.get(w, w).capitalize() for w in words))
    r += top + 1
    e.given(r, 1, code.source, f"the source of the pigtail colour code {name}")
    return r + 1


def _notes(view: HarnessView) -> Expect:
    e = Expect("Notes", landscape=False, least_scale=80)  # one page tall down to 80 % (VIS4-18)
    e.set(1, 1, "Notes")
    lines = list(LEGEND)
    if any(_spliced(c) for c in view.connectors()):  # the lead columns (TPL-04)
        lines = [x.replace("M3 (Shielding)", "N3 (Shielding)") for x in lines]
        at = next(i for i, x in enumerate(lines) if x.startswith("Color: "))
        lines.insert(at + 1, LEAD_LINE)
    team = _team_notes(view)
    # the pigtail colour codes of the connectors (R94), in the natural order of first use
    users: dict[str, list[ConnectorView]] = {}
    for c in sorted(view.connectors(), key=lambda x: _nat(x.id)):
        if c.meta.pigtail:
            users.setdefault(c.meta.pigtail, []).append(c)
    if users and _plan_value(view, "notes_layout") != "stacked":
        # R111: the tables in B and C, the team notes beside them in E, the legend under both
        r = 4
        for name, cons in users.items():
            r = _code_table(e, view, name, cons, r) + 1
        if team:
            r = max(r, _team_rows(e, team, 4, 4) + 1)
        e.set(r, 1, "Legend of Harness Design Studio")
        for n, line in enumerate(lines):
            e.set(r + 1 + n, 1, line)
        return e
    # the team notes first (TPL-26): plain lines and headed groups, then the legend's heading
    r = 4
    if team:
        r = _team_rows(e, team, r, 1)
        e.set(r + 1, 1, "Legend of Harness Design Studio")
        r += 2
    for n, line in enumerate(lines):
        e.set(r + n, 1, line)
    r += len(lines) + 1
    for name, cons in users.items():
        r = _code_table(e, view, name, cons, r) + 1
    return e


def front_expected(view: HarnessView, tool_line: str, overview: str | None = None) -> list[Expect]:
    """The sheets of the 5.3 layout as they must be, in their order; `tool_line` is the line of
    the versions on the Cover ("Harness Design Studio X, WireViz Y"); `overview` the file of the
    connection overview PDF that the harness sheet names in H7 (R102), None for none."""
    name = harness_sheet(view)
    mates = _mates(view, name)
    sheets: dict[str, _Mate] = {}
    for m in mates.values():
        sheets.setdefault(m.sheet, m)
    cons = {s: _con(view, m) for s, m in sheets.items()}  # natural order of the device connectors
    return [
        _cover(view, tool_line),
        _register(view, name),
        _harness(view, name, mates, cons, overview),
        _notes(view),
        *(c.want for c in cons.values()),
    ]

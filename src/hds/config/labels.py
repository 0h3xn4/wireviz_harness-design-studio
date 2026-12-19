# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The connector label (R100), the cover fields of the plan, the block names, the signal colour
codes and dates of the config files."""

from __future__ import annotations

import datetime
import re
import string
from collections.abc import Container, Mapping, Sequence
from fnmatch import fnmatchcase
from typing import Any

from hds.config.base import (
    BLOCK_NAMES,
    BLOCK_NAMES_DEFAULT,
    CHANGE_VERSION_DEFAULT,
    COVER_FIELDS,
    COVER_KEYS,
    COVER_TITLE_KEYS,
    LABEL_DEFAULT,
    LABEL_FIELDS,
    LABEL_FORMATS,
    NOTES_LAYOUT_DEFAULT,
    NOTES_LAYOUTS,
    WIREVIZ_COLOURS,
    Config,
    _name,
)


def label_pattern_fields(v: object) -> tuple[str, ...] | None:
    """The fields of a label pattern (`LABEL_FIELDS` in braces, at least one, nothing else in
    braces, `{{` and `}}` for a brace), in order; None when `v` is no such pattern."""
    if not isinstance(v, str) or not v.strip() or "\n" in v or v in LABEL_FORMATS:
        return None
    try:
        parts = list(string.Formatter().parse(v))
    except ValueError:
        return None
    found: list[str] = []
    for _text, name, spec, conv in parts:
        if name is None:
            continue
        if name not in LABEL_FIELDS or spec or conv:
            return None
        found.append(name)
    return tuple(found) or None


def cover_pattern_fields(v: object) -> tuple[str, ...] | None:
    """The fields of a cover text (`COVER_FIELDS` in braces, none or more, nothing else in braces,
    `{{` and `}}` for a brace), in order; None when `v` is no such text (empty, more than one
    line, or a word in braces that is not a field)."""
    if not isinstance(v, str) or not v.strip() or "\n" in v or v != v.strip():
        return None
    try:
        parts = list(string.Formatter().parse(v))
    except ValueError:
        return None
    found: list[str] = []
    for _text, name, spec, conv in parts:
        if name is None:
            continue
        if name not in COVER_FIELDS or spec or conv:
            return None
        found.append(name)
    return tuple(found)


_NUMBER_SPEC = re.compile(r"0?[1-9]?d?")


def change_version_ok(v: object) -> bool:
    """True for a pattern of the change register version (`CHANGE_VERSION_DEFAULT`, roadmap
    R110): one line, the field `{n}` exactly once (a width such as `{n:03}` may follow it),
    nothing else in braces (`{{` and `}}` for a brace)."""
    if not isinstance(v, str) or not v.strip() or "\n" in v or v != v.strip():
        return False
    try:
        parts = list(string.Formatter().parse(v))
    except ValueError:
        return False
    fields = [(name, spec, conv) for _t, name, spec, conv in parts if name is not None]
    return (
        len(fields) == 1
        and fields[0][0] == "n"
        and not fields[0][2]
        and _NUMBER_SPEC.fullmatch(fields[0][1] or "") is not None
    )


def change_version(config: Config) -> str:
    """`plan.json` `change_version` (the pattern of a new change register version, R110) when a
    person has reviewed the file and gives a pattern that `change_version_ok` takes, else
    `CHANGE_VERSION_DEFAULT` (`SV{n:03}`, the team template)."""
    f = config.file("plan")
    v = f.values().get("change_version") if f.usable else None
    return v if isinstance(v, str) and change_version_ok(v) else CHANGE_VERSION_DEFAULT


def cover_texts(config: Config, values: Mapping[str, str]) -> dict[str, str | None]:
    """The cover of the harness plan: each key of `COVER_KEYS` -> its text with `values` for its
    fields, or None (the plan shows `to fill in`) when the key is not given, `plan.json` is a
    placeholder, or a field of the text has no value."""
    f = config.file("plan")
    given = f.values() if f.usable else {}
    out: dict[str, str | None] = {}
    for key in COVER_KEYS:
        text = given.get(key)
        names = cover_pattern_fields(text)
        if names is None or any(not values.get(n) for n in names):
            out[key] = None
            continue
        assert isinstance(text, str)
        out[key] = text.format_map({k: values.get(k, "") for k in COVER_FIELDS})
    return out


def cover_titles(config: Config, values: Mapping[str, str]) -> dict[str, str | None]:
    """The big lines of the cover that `plan.json` gives (`COVER_TITLE_KEYS`, R104 TPL-24): key
    -> its text with `values` for its fields, or None (the cover shows `to fill in`) when a
    field of the text has no value. A key that is not given (or a placeholder `plan.json`) is
    not in the result: the cover shows its default."""
    f = config.file("plan")
    given = f.values() if f.usable else {}
    out: dict[str, str | None] = {}
    for key in COVER_TITLE_KEYS:
        text = given.get(key)
        names = cover_pattern_fields(text)
        if names is None:
            continue
        assert isinstance(text, str)
        filled = not any(not values.get(n) for n in names)
        out[key] = text.format_map({k: values.get(k, "") for k in COVER_FIELDS}) if filled else None
    return out


def block_names(config: Config) -> str:
    """`plan.json` `block_names` (`BLOCK_NAMES`, R104 TPL-27) when a person has reviewed the
    file, else `connector`: the blocks of the 5.3 harness sheet are named by the connector name
    in the harness."""
    f = config.file("plan")
    v = f.values().get("block_names") if f.usable else None
    return v if isinstance(v, str) and v in BLOCK_NAMES else BLOCK_NAMES_DEFAULT


def notes_layout(config: Config) -> str:
    """`plan.json` `notes_layout` (`NOTES_LAYOUTS`, roadmap R111) when a person has reviewed the
    file, else `beside`: the pigtail tables in column B of the sheet Notes, the team notes beside
    them in column E."""
    f = config.file("plan")
    v = f.values().get("notes_layout") if f.usable else None
    return v if isinstance(v, str) and v in NOTES_LAYOUTS else NOTES_LAYOUT_DEFAULT


def format_label(pattern: str, values: Mapping[str, str]) -> str:
    """The label of a pattern (`label_pattern_fields`) with `values` for its fields; the spaces
    at the end go (an empty `{no}` at the end)."""
    return pattern.format_map({k: values.get(k, "") for k in LABEL_FIELDS}).rstrip()


LABEL_TO_FILL = "to fill in"


def connector_label_text(fmt: str, values: Mapping[str, str | None]) -> str | None:
    """The label of a connector in the label format `fmt` (`label_format`), from `values`: the
    fields of `LABEL_FIELDS`, None or "" for a field without a value (`no`: the text of
    `not_connected_text`). None when the format gives no label (`sidecar` without a label).

    The bracket formats name the harness, the device (`device`) and the device connector
    (`connector`), `to fill in` for the one of the two that is missing, and HARNESS:ID for a
    connector that plugs into nothing. The default (`LABEL_DEFAULT`) is the sidecar label when
    one is typed, else `mpn_harness_device_connector` followed by the field `no`."""

    def given(key: str) -> str:
        return values.get(key) or ""

    label = given("label")
    if fmt == "sidecar" or (fmt == LABEL_DEFAULT and label):
        return label or None
    if fmt == LABEL_DEFAULT:  # the MPN form with the lines left open on purpose (TPL-18)
        shown = connector_label_text("mpn_harness_device_connector", values)
        return f"{shown} {given('no')}".rstrip()
    if fmt not in LABEL_FORMATS and fmt != LABEL_DEFAULT:
        filled = {k: given(k) or LABEL_TO_FILL for k in LABEL_FIELDS}
        filled["no"] = given("no")
        return format_label(fmt, filled)
    device, plug = given("device"), given("connector")
    if not device and not plug:
        place = f"{given('harness')}:{given('id')}"
    else:
        place = f"{given('harness')}:{device or LABEL_TO_FILL}:{plug or LABEL_TO_FILL}"
    if fmt == "harness_device_connector":
        return place
    front = given("type") if fmt == "type_harness_device_connector" else given("mpn")
    return f"{front or LABEL_TO_FILL} [{place}]"


def not_connected_text(
    patterns: Sequence[str],
    pins: Sequence[str],
    signals: Mapping[str, str],
    wired: Container[str],
    roles: Mapping[str, str | None] | None = None,
    role_names: Mapping[str, str] | None = None,
) -> str:
    """The field `no` of a connector label, for the pins of `pins` that have no wire (not in
    `wired`), in pin order, each text once, joined by ", ": "no SGND" for a pin whose role
    (`roles`: pin -> role) has a short name in `role_names` (`label_not_connected_roles`), else
    "no SHIELD" for a pin whose signal matches one of `patterns` (`label_not_connected`,
    fnmatch, case matters); "" when there is none."""
    found: dict[str, None] = {}
    named = role_names or {}
    for pin in pins:
        if pin in wired:
            continue
        role = (roles or {}).get(pin)
        signal = signals.get(pin, "")
        if role and role in named:
            found[named[role]] = None
        elif signal and any(fnmatchcase(signal, p) for p in patterns):
            found[signal] = None
    return ", ".join(f"no {s}" for s in found)


def label_mpn(mpn: object, part_id: str | None, parts: Mapping[str, Mapping[str, Any]]) -> str:
    """The field `mpn` of a connector label: the WireViz `mpn` of the connector, else the
    `part_number` of its sidecar `part_id` in `parts` (`reviewed_parts`), else ""."""
    text = " ".join(str(mpn).split()) if mpn is not None else ""
    if text:
        return text
    number = parts.get(part_id or "", {}).get("part_number") if part_id else None
    return " ".join(str(number).split()) if isinstance(number, (str, int, float)) else ""


def _label_format(v: object) -> bool:
    return v in LABEL_FORMATS or label_pattern_fields(v) is not None


def _signal_map(v: object) -> bool:
    """Team name -> project name: names without spaces at the ends, and no chain (a project name
    that is also a team name), so that one rename is the whole rename."""
    return (
        isinstance(v, dict)
        and all(_name(k) and _name(x) for k, x in v.items())
        and not set(v.values()) & set(v)
    )


def _role_map(v: object) -> bool:
    """Signal-name pattern -> pin role: patterns and roles that are texts with no spaces at the
    ends."""
    return isinstance(v, dict) and all(_name(k) and _name(x) for k, x in v.items())


def colour_code(v: object) -> bool:
    """A WireViz colour code: one or more colours of two capital letters that WireViz knows
    (`RD`, `BK`, `GNYE`), as `wireviz.wv_colors` lists them."""
    return (
        isinstance(v, str)
        and bool(v)
        and len(v) % 2 == 0
        and all(v[i : i + 2] in WIREVIZ_COLOURS for i in range(0, len(v), 2))
    )


def _signal_colours(v: object) -> bool:
    """Signal-name pattern -> the allowed colour codes: patterns with no spaces at the ends, each
    with a list of one or more WireViz colour codes (no code twice)."""
    return (
        isinstance(v, dict)
        and bool(v)
        and all(
            _name(k)
            and isinstance(x, list)
            and bool(x)
            and all(colour_code(c) for c in x)
            and len(set(x)) == len(x)
            for k, x in v.items()
        )
    )


def day(v: object) -> str | None:
    """A day in the form 2026-12-31, else None."""
    if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        try:
            return datetime.date.fromisoformat(v).isoformat()
        except ValueError:
            return None
    return None


def _day(v: object) -> bool:
    return day(v) is not None

# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""A harness of the tool format made into pure WireViz with the sidecar (`import_tool_harness`):
parts, pins, names, pictures, the company logo and the notes of the import."""

from __future__ import annotations

import copy
import html
from collections.abc import Mapping, Sequence
from decimal import Decimal
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any

from hds.adapter import (
    HTML_TAG,
    IMG_TAG,
    LOGO_SUFFIXES,
    HarnessError,
    company_logos,
    company_text,
    logo_path,
    logo_paths,
)
from hds.meta import Meta, MetaError, PinMeta
from hds.tool_import.reading import (
    _ANY_TAG,
    _BAD_NAME,
    _LINK,
    _MISSING,
    _SCHEME,
    _SIZE,
    BARE_LENGTH_UNITS,
    CABLE_KEYS,
    CONNECTOR_KEYS,
    CONNECTOR_SECTIONS,
    FUNCTION_KEY,
    IMPORTED_HEADER,
    LEVEL_KEY,
    MAX_PICTURE_BYTES,
    PLACEHOLDERS,
    WIREVIZ_KEYS,
    ToolImportError,
    _load_harness,
    template_files,
)
from hds.yaml_writer import HarnessDoc, length_number, normalise
from wireviz.wv_helper import expand, is_arrow


# ---- notes --------------------------------------------------------------------------------------
class _Notes:
    """The notes for the person, in the order found; the same note once."""

    def __init__(self, by_position: bool = False, length_unit: str | None = None) -> None:
        self.lines: list[str] = []
        # the unit that the person gives to the lengths without a unit (None: kept as written)
        self.length_unit = length_unit
        self.bare: list[tuple[str, str]] = []  # (cable, length as written) without a unit
        self.dropped: dict[str, list[str]] = {}  # an unknown key -> the parts with it
        self.links: list[str] = []  # the parts with a link in a text
        self.moved: list[str] = []  # the parts whose pin levels or functions moved
        self.grouped: dict[str, list[str]] = {}  # a note -> the parts it is about
        # read a `pinlevel` or `pinfunction` list of another length than the pins by position
        # (the person confirmed it); else such a list is not written (AUD-52)
        self.by_position = by_position
        self.misaligned: list[str] = []  # the parts with such a list that was not written
        # (part, key, values, pins) of each such list
        self.misfits: list[tuple[str, str, int, int]] = []
        # a part whose template no file defines (new name -> name in the file, template)
        self.stand_ins: dict[str, tuple[str, str]] = {}
        self.unfound: list[str] = []  # the stand-ins that were imported

    def group(self, text: str, owner: str) -> None:
        """One note for each `text`, with the list of the parts (`owner`) it is about."""
        owners = self.grouped.setdefault(text, [])
        if owner not in owners:
            owners.append(owner)

    def add(self, text: str) -> None:
        if text not in self.lines:
            self.lines.append(text)

    def finish(self) -> list[str]:
        if self.unfound:  # first: these parts are not complete
            self.lines.insert(
                0,
                f"{_some(self.unfound)}: the template is not found, so "
                f"{'this part has' if len(self.unfound) == 1 else 'these parts have'} only "
                "the pins and wires that the harness uses, and no type or part number. The "
                "drawing says so. Import again with the templates file to get the full parts.",
            )
        for text, parts in self.grouped.items():
            self.add(f"{_some(parts)}: {text}")
        for key, parts in self.dropped.items():
            self.add(f"The key {key} is not a WireViz key: not written ({_some(parts)}).")
        if self.links:
            self.add(
                f"{_some(self.links)}: a text holds an HTML link (<a href=...>). It stays as "
                "text; hds does not open it."
            )
        if self.moved:
            self.add(
                f"The pin levels and functions (pinlevel, pinfunction) of {_some(self.moved)} "
                "are kept in the .meta.yaml file next to the harness."
            )
        self.dropped, self.links, self.moved, self.grouped = {}, [], [], {}
        self.unfound = []
        return list(self.lines)


def _some(items: Sequence[str], n: int = 5) -> str:
    """The first `n` names of `items`; a name with a comma in quotes, so that the list reads
    right ("Single wire, PTFE, red" is one cable)."""
    shown = [f'"{x}"' if "," in x else x for x in items[:n]]
    return ", ".join(shown) + (f" and {len(items) - n} more" if len(items) > n else "")


# ---- pictures -----------------------------------------------------------------------------------
class _Pictures:
    """The pictures of the parts: each relative `image.src` and the file it names in one of
    `bases` (the folders of the harness and of the templates files)."""

    def __init__(self, bases: Sequence[Path]) -> None:
        self.bases = list(dict.fromkeys(b.resolve() for b in bases))
        self.files: dict[str, Path] = {}

    def take(self, owner: str, image: object, notes: _Notes) -> dict[str, Any] | None:
        """The image of a part with its relative `src`, or None (with a note) when it cannot be
        kept."""
        src = image.get("src") if isinstance(image, Mapping) else None
        if not isinstance(src, str) or not src.strip():
            notes.add(f"{owner}: the image has no src (a picture file): not written.")
            return None
        rel = _relative(src)
        if rel is None:
            notes.add(
                f"{owner}: the picture {src} is not a path inside the folder of the files: not "
                "written."
            )
            return None
        if rel not in self.files:
            for base in self.bases:
                found = (base / rel).resolve()
                if found.is_relative_to(base) and found.is_file():
                    self.files[rel] = found
                    break
            else:
                notes.add(
                    f"{owner}: the picture {rel} is not next to the harness or the templates: "
                    "not written."
                )
                return None
        if self.files[rel].stat().st_size > MAX_PICTURE_BYTES:
            notes.add(f"{owner}: the picture {rel} is larger than 20 MB: not written.")
            del self.files[rel]
            return None
        assert isinstance(image, Mapping)
        return {**image, "src": rel}


def _relative(src: str) -> str | None:
    """`src` as a relative path in `/` form that stays inside its folder, or None."""
    text = src.strip().replace("\\", "/")
    if PurePosixPath(text).is_absolute() or PureWindowsPath(text).drive:
        return None
    parts = [p for p in PurePosixPath(text).parts if p not in ("", ".")]
    if not parts or ".." in parts:
        return None
    return "/".join(parts)


def _with_sources(data: Mapping[str, Any], files: Mapping[str, Path]) -> dict[str, Any]:
    """A copy of the WireViz data with each picture path replaced by its source file."""
    out = copy.deepcopy(dict(data))
    for section in ("connectors", "cables"):
        for attrs in (out.get(section) or {}).values():
            image = attrs.get("image") if isinstance(attrs, dict) else None
            if isinstance(image, dict) and image.get("src") in files:
                image["src"] = str(files[image["src"]])
    return out


def _pictures_of(data: Mapping[str, Any]) -> set[str]:
    out: set[str] = set()
    for section in ("connectors", "cables"):
        for attrs in (data.get(section) or {}).values():
            image = attrs.get("image") if isinstance(attrs, dict) else None
            if isinstance(image, dict) and isinstance(image.get("src"), str):
                out.add(image["src"])
    return out


def _target(folder: Path, rel: str) -> Path:
    target = (folder / rel).resolve()
    if not target.is_relative_to(folder.resolve()):
        raise ToolImportError(f"The picture {rel} would leave the folder {folder}.")
    return target


# ---- the parts ----------------------------------------------------------------------------------
def _is_placeholder(value: object) -> bool:
    return value is None or (
        isinstance(value, str) and value.strip().casefold() in {p.casefold() for p in PLACEHOLDERS}
    )


def _shown(value: object) -> str:
    return "empty" if value is None or str(value).strip() == "" else str(value).strip()


def _pins_text(pins: Sequence[str]) -> str:
    shown = ", ".join(pins[:12]) + (f" and {len(pins) - 12} more" if len(pins) > 12 else "")
    return f"pin {shown}" if len(pins) == 1 else f"pins {shown}"


def _has_link(value: object) -> bool:
    if isinstance(value, str):
        return bool(_LINK.search(value))
    if isinstance(value, Mapping):
        return any(_has_link(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_link(v) for v in value)
    return False


def _clean_part(
    owner: str,
    attrs: object,
    allowed: frozenset[str],
    notes: _Notes,
    pictures: _Pictures,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The WireViz attributes of a part, and its tool keys (`pinlevel`, `pinfunction`)."""
    if attrs is None:
        attrs = {}
    if not isinstance(attrs, Mapping):
        raise ToolImportError(f"{owner}: give the part as a mapping of keys.")
    out: dict[str, Any] = {}
    tool: dict[str, Any] = {}
    for key, value in attrs.items():
        k = str(key)
        if k in (LEVEL_KEY, FUNCTION_KEY, _MISSING):
            tool[k] = value
        elif k not in allowed:
            notes.dropped.setdefault(k, []).append(owner)
        elif k == "image":
            image = pictures.take(owner, value, notes)
            if image is not None:
                out[k] = image
        else:
            out[k] = value
    if _has_link(out) and owner not in notes.links:
        notes.links.append(owner)
    return out, tool


def _number(value: object) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            return None
    return None


def _num_text(value: object) -> str:
    n = _number(value)
    return str(value).strip() if n is None else (str(int(n)) if n.is_integer() else str(n))


def _cable_values(owner: str, attrs: dict[str, Any], notes: _Notes) -> None:
    """The length 0 of the tool is no length; a length without a unit gets the unit that the
    person gave (`notes.length_unit`), else it is not written, with a note that names it
    (HF3-05); a gauge without a unit is not written, with a note."""
    if "length" in attrs:
        n = _number(attrs["length"])
        if n == 0:
            del attrs["length"]
            notes.group("the length 0 is the empty value of the tool: not written.", owner)
        elif n is not None and "length_unit" not in attrs:
            shown = _shown(attrs["length"])
            notes.bare.append((owner, shown))
            if notes.length_unit is None:
                del attrs["length"]  # WireViz would read it in metres (HF3-05)
                notes.group(
                    f"the length {shown} has no unit: not written (WireViz would read it in "
                    "metres). Check reports the cable (length-missing) until you type the "
                    f"length with its unit, {shown} mm or {shown} m as the drawing of the tool "
                    "says.",
                    owner,
                )
            else:
                attrs["length"] = length_number(Decimal(repr(n)))
                attrs["length_unit"] = notes.length_unit
                notes.group(
                    "the length had no unit; it is written in "
                    f"{BARE_LENGTH_UNITS[notes.length_unit]}, as chosen. Check it.",
                    owner,
                )
    gauge = attrs.get("gauge")
    if "gauge" in attrs and _number(gauge) is not None and "gauge_unit" not in attrs:
        del attrs["gauge"]  # 24 may be 24 AWG or 24 mm2: not guessed (AUD-04)
        text = _num_text(gauge)
        notes.group(
            f"the gauge {text} has no unit: not written. Give it with its unit, for example "
            f"{text} AWG or {text} mm2.",
            owner,
        )


def _pin_values(
    owner: str, key: str, word: str, values: object, pins: Sequence[str], notes: _Notes
) -> dict[str, str]:
    """`pinlevel` or `pinfunction` of a part, read by position as the tool reads them: pin ->
    text. Placeholders and values that are not a text are left out, with a note."""
    if values is None:
        return {}
    if not isinstance(values, list):
        notes.add(f"{owner}: {key} is not a list of values (one for each pin): not written.")
        return {}
    if values and len(values) != len(pins):
        if not notes.by_position:  # decision D20: refused unless the person confirms (AUD-52)
            notes.add(
                f"{owner}: {key} has {len(values)} values for {len(pins)} pins, so it is left "
                "out: which value belongs to which pin is not sure. Correct the list in the "
                "file, or import again and use the list from pin 1 on."
            )
            notes.misaligned.append(owner)
            notes.misfits.append((owner, key, len(values), len(pins)))
            return {}
        notes.add(
            f"{owner}: {key} has {len(values)} values for {len(pins)} pins. They are read in "
            "the order of the pins, as asked; check them."
        )
    out: dict[str, str] = {}
    placeholders: list[str] = []
    shown: list[str] = []
    other: list[str] = []
    for pin, value in zip(pins, values, strict=False):
        if _is_placeholder(value):
            placeholders.append(pin)
            if _shown(value) not in shown:
                shown.append(_shown(value))
        elif isinstance(value, bool) or not isinstance(value, (str, int, float)):
            other.append(pin)
        else:
            out[pin] = str(value).strip()
    if placeholders:
        notes.add(
            f"{owner}: the {word} of {_pins_text(placeholders)} is a placeholder of the tool "
            f"({', '.join(shown)}), not data: not written."
        )
    if other:
        notes.add(
            f"{owner}: the {word} of {_pins_text(other)} is not a text (write it in quotes): "
            "not written."
        )
    if len(values) > len(pins):
        notes.add(f"{owner}: the {key} values after the last pin are not written.")
    return out


def _pin_meta(
    owner: str, tool: Mapping[str, Any], pins: Sequence[str], notes: _Notes
) -> dict[str, PinMeta]:
    levels = _pin_values(owner, LEVEL_KEY, "level", tool.get(LEVEL_KEY), pins, notes)
    functions = _pin_values(owner, FUNCTION_KEY, "function", tool.get(FUNCTION_KEY), pins, notes)
    out: dict[str, PinMeta] = {}
    for pin in pins:
        rec = {k: v for k, v in (("level", levels.get(pin)), ("function", functions.get(pin))) if v}
        if rec:
            try:
                out[pin] = PinMeta.read(f"pins.{pin}", rec)
            except MetaError as exc:  # not expected: the values are texts
                raise ToolImportError(f"{owner}: {exc}") from exc
    if out and owner not in notes.moved:
        notes.moved.append(owner)
    return out


# ---- names --------------------------------------------------------------------------------------
def _name_problem(name: object, sep: str) -> str | None:
    """Why `name` cannot be a connector or cable name in hds, or None."""
    if not isinstance(name, str):
        return "it is not a text"
    if not name.strip():
        return "it is empty"
    if name != name.strip():
        return "it has spaces at the ends"
    if sep and sep in name:
        return f"it holds '{sep}', which WireViz reads as a template"
    m = _BAD_NAME.search(name)
    if m:
        ch = m.group(0)
        return f"it holds '{ch}'" if ch.isprintable() else "it holds a control character"
    if name.startswith("__"):
        return "it starts with __"
    if is_arrow(name):
        return "WireViz reads it as an arrow"
    return None


def _new_name(name: object, sep: str, taken: set[str], prefix: str) -> str:
    base = _BAD_NAME.sub("_", str(name))
    if sep:
        base = base.replace(sep, "_")
    base = base.strip().lstrip("_").strip()
    if not base or is_arrow(base):
        base = prefix
    new, n = base, 2
    while new in taken or _name_problem(new, sep):
        new = f"{base}_{n}"
        n += 1
    return new


def _names(
    connectors: Sequence[object], cables: Sequence[object], sep: str, notes: _Notes, file: str
) -> tuple[dict[object, str], dict[object, str]]:
    """The new name of each connector and cable (the same name where it can stay)."""
    both = set(connectors) & set(cables)
    if both:
        raise ToolImportError(
            f"{file}: {sorted(map(str, both))[0]} is the name of a connector and of a cable. "
            "Give one of them another name in the tool."
        )
    taken = {str(n) for n in [*connectors, *cables] if _name_problem(n, sep) is None}
    maps: list[dict[object, str]] = []
    for names, prefix, word in ((connectors, "J", "connector"), (cables, "W", "cable")):
        rename: dict[object, str] = {}
        for name in names:
            why = _name_problem(name, sep)
            if why is None:
                rename[name] = str(name)
                continue
            new = _new_name(name, sep, taken, prefix)
            taken.add(new)
            rename[name] = new
            notes.add(f"The {word} name '{name}' cannot stay ({why}): it is {new} now.")
        maps.append(rename)
    return maps[0], maps[1]


def _hashable(value: object) -> bool:
    return isinstance(value, (str, int, float, bool)) or value is None


def _rename_item(item: object, rename: Mapping[object, str]) -> object:
    if isinstance(item, Mapping):
        return {(rename.get(k, k) if _hashable(k) else k): v for k, v in item.items()}
    if isinstance(item, list):
        return [_rename_item(x, rename) for x in item]
    if _hashable(item) and item in rename:
        return rename[item]
    return item


# ---- the harness --------------------------------------------------------------------------------
def _used_pins(connections: object) -> dict[str, list[Any]]:
    """The pins (of a connector) or wires (of a cable) that the connection sets use, by name, in
    the order of the file (WireViz ranges such as `1-4` expanded)."""
    used: dict[str, list[Any]] = {}
    for entry in connections if isinstance(connections, list) else []:
        for item in entry if isinstance(entry, list) else []:
            if not isinstance(item, dict):
                continue
            for name, pins in item.items():
                if not isinstance(name, str) or not isinstance(pins, (list, int, str)):
                    continue
                seen = used.setdefault(name, [])
                for x in expand(pins):
                    if x not in seen:
                        seen.append(x)
    return used


def _fill_stand_ins(raw: dict[str, Any], notes: _Notes) -> None:
    """The parts whose template no file defines (`without_templates`) with only what the
    harness file says: a connector without pins gets the pins that its wires use, a cable
    without wires as many wires as the highest wire number used (and a shield when `s` is
    used). A WireViz note on the part says that its template was not found, so the drawing
    shows it. A part that no wire uses is left out. Nothing else is filled in (rule 5)."""
    if not notes.stand_ins:
        return
    used = _used_pins(raw.get("connections"))
    connectors = raw.get("connectors") or {}
    cables = raw.get("cables") or {}
    for new, (owner, template) in notes.stand_ins.items():
        pins = used.get(new, [])
        part = connectors.get(new) if new in connectors else cables.get(new)
        if not isinstance(part, dict):
            continue
        if new in connectors and not any(
            part.get(k) for k in ("pincount", "pins", "pinlabels", "pincolors")
        ):
            numbers = sorted(x for x in pins if isinstance(x, int))
            pins = numbers + [x for x in pins if not isinstance(x, int)]
            if not pins:
                del connectors[new]
                notes.group(f"left out: template {template} not found and no wire uses it.", owner)
                continue
            part["pins"] = pins
        elif new in cables and not part.get("wirecount") and not part.get("colors"):
            wires = [x for x in pins if isinstance(x, int)]
            if not wires:
                del cables[new]
                notes.group(f"left out: template {template} not found and no wire uses it.", owner)
                continue
            part["wirecount"] = max(wires)
            if "s" in pins:
                part["shield"] = True
        text = f"Template {template} not found"
        old = part.get("notes")
        part["notes"] = f"{old}\n{text}" if isinstance(old, str) and old else text
        notes.unfound.append(owner)


class ToolHarnessDoc(HarnessDoc):
    """A harness imported from the tool. `pictures` maps each picture path of the `.yml`
    (relative, `/` form) to its source file; `check` finds them there and `save` copies them
    next to the file, as for each `HarnessDoc` (see `hds.yaml_writer`)."""

    def __init__(
        self,
        data: dict[str, Any] | None = None,
        meta: Meta | None = None,
        pictures: Mapping[str, Path] | None = None,
    ) -> None:
        super().__init__(data, meta, pictures=pictures)


def _logo_tag(rel: str, attrs: Mapping[str, str]) -> str:
    """A new `<img>` tag of the logo `rel`: only its picture, its size and its text, so that
    the HTML page of WireViz gets nothing else from the field."""
    out = f'<img src="{html.escape(rel, quote=True)}"'
    for key in ("width", "height"):
        value = attrs.get(key, "").strip()
        if _SIZE.fullmatch(value):
            out += f' {key}="{value}"'
    alt = attrs.get("alt", "").strip()
    if alt:
        out += f' alt="{html.escape(alt, quote=True)}"'
    return out + ">"


def _local_picture(src: str) -> bool:
    """True when `src` is the relative path of a picture file (`..` allowed), not a link, an
    absolute path or another kind of file."""
    text = src.strip().replace("\\", "/")
    if not text or _SCHEME.match(text) or PurePosixPath(text).is_absolute():
        return False
    return not PureWindowsPath(text).drive and text.lower().endswith(LOGO_SUFFIXES)


def _find_logo(src: str, pictures: _Pictures) -> Path | None:
    """The local picture file of the logo path `src` (relative to the harness or to a templates
    folder; `..` is allowed, as the tool writes it), or None."""
    if not _local_picture(src):
        return None
    text = src.strip().replace("\\", "/")
    for base in pictures.bases:
        found = (base / text).resolve()
        if found.is_file() and found.stat().st_size <= MAX_PICTURE_BYTES:
            return found
    return None


def _company(meta: dict[str, Any], notes: _Notes, pictures: _Pictures) -> None:
    """`metadata.company` with the logo of the tool kept as a local picture (a new `<img>` tag
    with a path in the folder of the harness; the save copies the file) and the other HTML
    removed. A link or a file that is no picture is not kept."""
    value = meta.get("company")
    if not isinstance(value, str) or not _ANY_TAG.search(value):
        return
    tags: list[str] = []
    for attrs in company_logos(value):
        src = attrs.get("src", "")
        found = _find_logo(src, pictures)
        rel = logo_path(src)
        if rel is None and not _local_picture(src):
            notes.add(
                f"metadata.company: the logo {src or '(no src)'} is not a picture file on this "
                "computer (a link, or another kind of file): not written. hds opens no link."
            )
            continue
        if rel is None:  # out of the folder of the harness: next to it, in logo/
            rel = f"logo/{PurePosixPath(src.strip().replace(chr(92), '/')).name}"
        if found is not None:
            if pictures.files.setdefault(rel, found) != found:
                notes.add(f"metadata.company: two logos are named {rel}: the first one is kept.")
                continue
            notes.add(
                f"metadata.company: the logo {src} is kept as {rel}; the save copies it next to "
                "the .yml, and the HTML page shows it in the title block."
            )
        else:
            notes.add(
                f"metadata.company: the logo file {src} is not there. Put the logo at {rel} "
                "next to the saved .yml: the HTML page shows it from there."
            )
        tags.append(_logo_tag(rel, attrs))
    others = IMG_TAG.sub(" ", value)
    text = company_text(others)
    if HTML_TAG.search(others):
        notes.add(
            "metadata.company held other HTML: only its text is kept (WireViz writes the field "
            "into its HTML page as it is)."
        )
    company = " ".join([*tags, text]).strip()
    if company:
        meta["company"] = company
    else:
        del meta["company"]


def _parts(
    data: Mapping[str, Any], own: set[str], file: str, notes: _Notes
) -> list[tuple[object, Any]]:
    """The connectors of the harness, also those of the other part sections of the tool
    (`devices`, `splices`, `ferrules`), in the order of the file."""
    out: list[tuple[object, Any]] = []
    for section in CONNECTOR_SECTIONS:
        if section not in own:
            continue
        parts = data.get(section)
        if parts is None:
            continue
        if not isinstance(parts, Mapping):
            raise ToolImportError(f"{file}: {section}: give a mapping of parts with their names.")
        if section != "connectors" and parts:
            notes.add(f"The {section} of the tool are WireViz connectors now.")
        out.extend(parts.items())
    return out


def _top_level(
    data: Mapping[str, Any], own: set[str], notes: _Notes, pictures: _Pictures
) -> dict[str, Any]:
    """The WireViz top-level keys of the harness file (not those of the templates), with a note
    for each other key; the HTML of `metadata.company` is made text."""
    for key in data:
        if key in own and key not in WIREVIZ_KEYS and key not in CONNECTOR_SECTIONS:
            notes.add(f"The top-level key {key} is not a WireViz key: not written.")
    raw: dict[str, Any] = {k: data[k] for k in WIREVIZ_KEYS if k in own and k in data}
    if isinstance(raw.get("metadata"), dict):
        raw["metadata"] = dict(raw["metadata"])
        _company(raw["metadata"], notes, pictures)
    return raw


def _separator(raw: Mapping[str, Any]) -> str:
    """The template separator of WireViz (`options.template_separator`, default `.`)."""
    options = raw.get("options")
    return str(options.get("template_separator", ".")) if isinstance(options, dict) else "."


def _harness_parts(
    data: Mapping[str, Any], own: set[str], file: str, notes: _Notes
) -> tuple[list[tuple[object, Any]], list[tuple[object, Any]]]:
    """The connectors (of all part sections) and the cables of the harness file, in the order of
    the file. A connector written twice is a `ToolImportError`."""
    conn_parts = _parts(data, own, file, notes)
    cab_src = data.get("cables") if "cables" in own else None
    if cab_src is not None and not isinstance(cab_src, Mapping):
        raise ToolImportError(f"{file}: cables: give a mapping of cables with their names.")
    cab_parts = list((cab_src or {}).items())
    seen: set[object] = set()
    for name, _ in conn_parts:
        if name in seen:
            raise ToolImportError(f"{file}: the connector {name} is written twice.")
        seen.add(name)
    return conn_parts, cab_parts


_ToolKeys = dict[str, tuple[str, dict[str, Any]]]  # new name -> (tool name, tool-only keys)


def _clean_harness_parts(
    conn_parts: Sequence[tuple[object, Any]],
    cab_parts: Sequence[tuple[object, Any]],
    names: tuple[Mapping[object, str], Mapping[object, str]],
    notes: _Notes,
    pictures: _Pictures,
) -> tuple[dict[str, Any], dict[str, Any], _ToolKeys]:
    """The WireViz connectors and cables under their new names, and the keys of the tool of each
    connector (pinlevel, pinfunction) for the sidecar. A key of the tool in a cable is dropped
    (a note)."""
    conn_names, cab_names = names
    connectors: dict[str, Any] = {}
    tool_keys: _ToolKeys = {}
    for name, attrs in conn_parts:
        new = conn_names[name]
        connectors[new], tool = _clean_part(str(name), attrs, CONNECTOR_KEYS, notes, pictures)
        if _MISSING in tool:
            notes.stand_ins[new] = (str(name), str(tool.pop(_MISSING)))
        tool_keys[new] = (str(name), tool)
    cables: dict[str, Any] = {}
    for name, attrs in cab_parts:
        new = cab_names[name]
        cables[new], tool = _clean_part(str(name), attrs, CABLE_KEYS, notes, pictures)
        if _MISSING in tool:
            notes.stand_ins[new] = (str(name), str(tool.pop(_MISSING)))
        for key in tool:
            notes.dropped.setdefault(key, []).append(str(name))
        _cable_values(str(name), cables[new], notes)
    return connectors, cables, tool_keys


def _harness_doc(raw: dict[str, Any], pictures: _Pictures, file: str) -> ToolHarnessDoc:
    """The document of the imported WireViz data in the normal form, with the relative picture
    paths of `raw` and the pictures that it uses."""
    try:
        normal = normalise(_with_sources(raw, pictures.files))
    except HarnessError as exc:
        raise ToolImportError(f"{file}: WireViz cannot read the imported harness: {exc}") from exc
    for section in ("connectors", "cables"):  # the relative picture paths again
        for name, attrs in normal[section].items():
            image = raw[section].get(name, {}).get("image")
            if image is not None and "image" in attrs:
                attrs["image"] = copy.deepcopy(image)
    used = _pictures_of(normal) | logo_paths(normal)
    return ToolHarnessDoc(normal, pictures={r: f for r, f in pictures.files.items() if r in used})


def import_tool_harness(
    path: str | Path,
    templates: Sequence[str | Path] = (),
    *,
    by_position: bool = False,
    misaligned: list[str] | None = None,
    misfits: list[tuple[str, str, int, int]] | None = None,
    without_templates: bool = False,
    length_unit: str | None = None,
    bare: list[tuple[str, str]] | None = None,
) -> tuple[ToolHarnessDoc, list[str]]:
    """A harness file of the tool as a pure WireViz document with its sidecar, and the notes
    for the person: keys moved and dropped, placeholders, names given anew, pictures, links.
    `templates` are templates files or folders (`template_files`); their text is put in front
    of the harness file, as the tool does, so that `<<: *name` finds its part. Raises
    `ToolImportError` (with the file and the line) when a file cannot be read, an anchor is not
    found, or WireViz refuses the result. Writes no file; `ToolHarnessDoc.save` writes the
    harness with its pictures. A `pinlevel` or `pinfunction` list with another number of values
    than the part has pins is not written (a note) unless `by_position`: then it is read in
    the order of the pins, as the tool reads it. `misaligned` (when given) gets the parts whose
    list was not written for that reason, so that a caller can ask the person (AUD-52), and
    `misfits` (when given) gets (part, key, values, pins) of each such list.
    `without_templates`: a part whose template no file defines is imported with only what the
    harness file says (`_fill_stand_ins`), with a note, instead of a `MissingTemplatesError`.
    `length_unit` (`m` or `mm`, `BARE_LENGTH_UNITS`): the unit of the cable lengths without a
    unit, written into the result; None leaves them out of the `.yml`, with a note that names
    each value (WireViz would read them in metres). `bare`
    (when given) gets (cable, length as written) of each such length, so that a caller can ask
    the person for their unit."""
    if length_unit is not None and length_unit not in BARE_LENGTH_UNITS:
        raise ToolImportError(
            f"'{length_unit}' is not a unit for the lengths without a unit; give m or mm."
        )
    path = Path(path)
    files = template_files(templates)
    data, own = _load_harness(path, files, without_templates)
    notes = _Notes(by_position, length_unit)
    pictures = _Pictures([path.parent, *(f.parent for f in files)])
    raw = _top_level(data, own, notes, pictures)
    sep = _separator(raw)
    conn_parts, cab_parts = _harness_parts(data, own, path.name, notes)
    names = _names([n for n, _ in conn_parts], [n for n, _ in cab_parts], sep, notes, path.name)
    raw["connectors"], raw["cables"], tool_keys = _clean_harness_parts(
        conn_parts, cab_parts, names, notes, pictures
    )
    rename = {**names[0], **names[1]}
    connections = raw.get("connections")
    if connections is not None:
        if not isinstance(connections, list):
            raise ToolImportError(f"{path.name}: connections: give a list of connection sets.")
        raw["connections"] = [_rename_item(entry, rename) for entry in connections]
    _fill_stand_ins(raw, notes)
    doc = _harness_doc(raw, pictures, path.name)
    for cid, (owner, tool) in tool_keys.items():
        if cid not in doc.connectors:
            continue
        pins = _pin_meta(owner, tool, doc.pins(cid), notes)
        if pins:
            doc.meta.pins[cid] = pins
    try:
        doc.check()
    except (HarnessError, MetaError) as exc:
        raise ToolImportError(
            f"{path.name}: WireViz cannot read the imported harness: {exc}"
        ) from exc
    shown = "".join(c if c.isprintable() else "_" for c in path.name)
    doc.header_yml = (
        f"{IMPORTED_HEADER}{shown} (the harness format of the tool).\n"
        "# Pure WireViz YAML; the pin levels and functions are in the sidecar .meta.yaml.\n"
    )
    if misaligned is not None:
        misaligned.extend(notes.misaligned)
    if misfits is not None:
        misfits.extend(notes.misfits)
    if bare is not None:
        bare.extend(notes.bare)
    return doc, notes.finish()

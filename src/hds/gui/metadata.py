# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The WireViz `metadata` block of the `.yml` file, as the Inspector edits it.

Only the keys that upstream WireViz reads or gives to its HTML templates
(`src/wireviz/wv_html.py`, `src/wireviz/templates`):
- the texts `title`, `pn` (part number), `company`, `description` and `notes`
  (`<!-- %title% -->`, ...);
- the tables `authors` (`{role: {name, date}}`) and `revisions`
  (`{revision: {name, date, changelog}}`) (`<!-- %authors_1_name% -->`, ...);
- `template`: `name` (an HTML template of WireViz: the files of `src/wireviz/templates`) and
  `sheetsize` (the sheet sizes that a template with `<!-- %template_sheetsize% -->` has as
  style classes: A4, A3 and A2 of din-6771).

The keys stay pure WireViz (rule 3). A value is written as the person typed it: the program
fills in no name and no date (rule 5). An empty value removes its key, and an empty table or an
empty block goes too. No Qt import."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path
from typing import Any

import wireviz
from hds.gui import strings as S
from hds.yaml_writer import DocError, HarnessDoc

#: the text keys of `metadata` that the templates of WireViz show
TEXT_KEYS = ("title", "pn", "company", "description", "notes")
#: the tables of `metadata`: item -> the keys of an entry (the first column is the entry key)
TABLES: dict[str, tuple[str, ...]] = {
    "authors": ("name", "date"),
    "revisions": ("name", "date", "changelog"),
}
TABLE_HEADERS = {"authors": S.AUTHOR_COLUMNS, "revisions": S.REVISION_COLUMNS}
_TEMPLATES = Path(wireviz.__file__).parent / "templates"
_SHEET_CLASS = re.compile(r"^\s*\.(A\d+)\b", re.M)


@cache
def templates() -> tuple[str, ...]:
    """The names of the HTML templates of WireViz (`simple`, `din-6771`)."""
    return tuple(sorted(p.stem for p in _TEMPLATES.glob("*.html")))


@cache
def sheet_sizes() -> tuple[str, ...]:
    """The sheet sizes of the templates that use `template.sheetsize`: their style classes
    (`.A4`, `.A3`, `.A2`), in the order of the files."""
    out: list[str] = []
    for path in sorted(_TEMPLATES.glob("*.html")):
        text = path.read_text(encoding="utf-8")
        if "<!-- %template_sheetsize% -->" in text:
            out += _SHEET_CLASS.findall(text)
    return tuple(dict.fromkeys(out))


def _block(doc: HarnessDoc) -> dict[str, Any]:
    block = doc.data.get("metadata")
    return block if isinstance(block, dict) else {}


def value(doc: HarnessDoc, path: tuple[str, ...]) -> Any:
    """The value at `path` of `metadata` (`("title",)`, `("template", "name")`), or None."""
    node: Any = _block(doc)
    for key in path:
        if not isinstance(node, dict):
            return None
        node = node.get(key)
    return node


def _own_block(doc: HarnessDoc) -> dict[str, Any]:
    """The `metadata` dict of `doc`, made as the first key of the file when there is none."""
    block = doc.data.get("metadata")
    if isinstance(block, dict):
        return block
    if block is not None:
        raise DocError(S.METADATA_NOT_A_BLOCK)
    doc.data = {"metadata": {}, **doc.data}
    return doc.data["metadata"]  # type: ignore[no-any-return]


def _drop_empty(doc: HarnessDoc) -> None:
    block = doc.data.get("metadata")
    if isinstance(block, dict) and not block:
        del doc.data["metadata"]


def set_value(doc: HarnessDoc, path: tuple[str, ...], text: str | None) -> None:
    """Set the text at `path` of `metadata`; None or "" removes the key (and a block that is
    empty then)."""
    text = (text or "").strip()
    if not text and value(doc, path) is None:
        return
    block = _own_block(doc)
    node = block
    for key in path[:-1]:
        child = node.get(key)
        if child is None:
            child = node[key] = {}
        elif not isinstance(child, dict):
            raise DocError(S.METADATA_NOT_TABLE.format(item=key))
        node = child
    if text:
        node[path[-1]] = text
    else:
        node.pop(path[-1], None)
        if len(path) > 1 and not node:
            block.pop(path[0], None)
    _drop_empty(doc)


#: The folder of a logo in the folder of the harness (as the import of the tool format keeps it).
LOGO_DIR = "logo"
LOGO_HEIGHT = 40  # the height of a new logo on the HTML page of WireViz, in pixels


def logo_of(doc: HarnessDoc) -> str | None:
    """The picture path of the first logo of `metadata.company`, or None."""
    from hds.adapter import company_logos

    for attrs in company_logos(value(doc, ("company",))):
        src = attrs.get("src", "").strip()
        if src:
            return src
    return None


def _company_parts(raw: object) -> tuple[list[str], str] | None:
    """The logo tags and the text of `metadata.company` `raw` when it holds no other markup,
    else None (VIS6-16)."""
    from hds.adapter import HTML_TAG, IMG_TAG

    if not isinstance(raw, str):
        return None
    rest = IMG_TAG.sub(" ", raw)
    if HTML_TAG.search(rest):
        return None
    return IMG_TAG.findall(raw), " ".join(rest.split())


def company_shown(doc: HarnessDoc) -> Any:
    """The value of the Company field of the Inspector: `metadata.company` without its logo tags
    (VIS6-16: the field showed `<img src="logo/..." ...>` and a person could break the path); a
    value with other markup as it is, so that an edit drops nothing unseen."""
    raw = value(doc, ("company",))
    parts = _company_parts(raw)
    if parts is None:
        return raw
    return parts[1] or None


def set_company(doc: HarnessDoc, text: str | None) -> None:
    """Set the company text that `company_shown` shows to `text`: the logo tags stay in front of
    it; a value with other markup takes `text` as it is."""
    parts = _company_parts(value(doc, ("company",)))
    tags = parts[0] if parts is not None else []
    set_value(doc, ("company",), " ".join([*tags, (text or "").strip()]).strip())


def logo_note(doc: HarnessDoc) -> str:
    """The line beside Logo… and No logo: the file name of the logo, or that there is none."""
    src = logo_of(doc)
    if src is None:
        return S.LOGO_NONE
    return S.LOGO_NOW.format(name=src.replace("\\", "/").rsplit("/", 1)[-1])


def set_logo(doc: HarnessDoc, file: Path | None) -> str | None:
    """Give the harness the logo picture `file` (None: no logo). The company text stays and the
    logo comes first: `metadata.company` reads `<img src="logo/NAME" height="40" alt="logo">
    TEXT`, as the HTML page of WireViz shows it. The picture goes into the folder `logo/` of the
    harness at the next save (`HarnessDoc.pictures`). Returns the new picture path. Raises
    `DocError` for a file that is no picture."""
    import html

    from hds.adapter import LOGO_SUFFIXES, company_text

    text = company_text(value(doc, ("company",)))
    old = logo_of(doc)
    if old is not None:
        doc.pictures.pop(old, None)
    if file is None:
        set_value(doc, ("company",), text)
        return None
    name = Path(file).name
    if not name.lower().endswith(LOGO_SUFFIXES) or not Path(file).is_file():
        raise DocError(S.LOGO_NOT_PICTURE.format(name=name, kinds=", ".join(LOGO_SUFFIXES)))
    src = f"{LOGO_DIR}/{name}"
    have = doc.picture_file(src)
    if have is not None and have.read_bytes() != Path(file).read_bytes():
        raise DocError(S.LOGO_TAKEN.format(src=src))
    if have is None:
        doc.pictures[src] = Path(file).absolute()
    tag = f'<img src="{html.escape(src, quote=True)}" height="{LOGO_HEIGHT}" alt="logo">'
    set_value(doc, ("company",), f"{tag} {text}".strip())
    return src


def _table(doc: HarnessDoc, item: str) -> dict[str, Any]:
    table = value(doc, (item,))
    if table is None:
        return {}
    if not isinstance(table, dict):
        raise DocError(S.METADATA_NOT_TABLE.format(item=item))
    return table


def _cell(v: Any) -> str:
    return "" if v is None else str(v)


def table_rows(doc: HarnessDoc, item: str) -> list[list[str]]:
    """The rows of table `item` (`authors`, `revisions`): the entry key, then the values of
    `TABLES[item]`. A value that is not a table shows as empty cells."""
    try:
        table = _table(doc, item)
    except DocError:
        return []
    rows = []
    for key, entry in table.items():
        values = entry if isinstance(entry, dict) else {}
        rows.append([_cell(key), *(_cell(values.get(k)) for k in TABLES[item])])
    return rows


def _new_entries(
    doc: HarnessDoc, item: str, row: int, column: int, text: str
) -> tuple[list[tuple[Any, Any]], str]:
    """The entries of table `item` after the edit of one cell, and the undo text. The document
    does not change."""
    text = text.strip()
    heads = TABLE_HEADERS[item]
    table_name = (S.AUTHORS if item == "authors" else S.REVISIONS).lower()
    entries = list(_table(doc, item).items())
    if not 0 <= row <= len(entries) or not 0 <= column < len(heads):
        raise DocError(S.METADATA_NOT_TABLE.format(item=item))
    first = heads[0]
    if row == len(entries):  # the new row
        if column != 0:
            raise DocError(S.ENTRY_KEY_FIRST.format(table=first, column=first.lower()))
        if any(str(k) == text for k, _ in entries):
            raise DocError(S.ENTRY_KEY_TAKEN.format(table=first, key=text))
        if text:
            entries.append((text, {}))
        return entries, S.UNDO_ADD_ROW.format(table=table_name, key=text)
    key, entry = entries[row]
    if column == 0:
        if not text:
            del entries[row]
            return entries, S.UNDO_REMOVE_ROW.format(table=table_name, key=key)
        if any(str(k) == text for i, (k, _) in enumerate(entries) if i != row):
            raise DocError(S.ENTRY_KEY_TAKEN.format(table=first, key=text))
        entries[row] = (text, entry)
        return entries, S.UNDO_SET_ROW.format(table=table_name, key=key, column=first.lower())
    if entry is None:
        entry = {}
    if not isinstance(entry, dict):
        raise DocError(S.METADATA_NOT_TABLE.format(item=f"{item} {key}"))
    entry = dict(entry)
    sub = TABLES[item][column - 1]
    if text:
        entry[sub] = text
    else:
        entry.pop(sub, None)
    entries[row] = (key, entry)
    what = S.UNDO_SET_ROW.format(table=table_name, key=key, column=heads[column].lower())
    return entries, what


def table_edit_text(doc: HarnessDoc, item: str, row: int, column: int, text: str) -> str:
    """The undo text of `set_table_cell`; raises `DocError` as it does. Nothing changes."""
    return _new_entries(doc, item, row, column, text)[1]


def set_table_cell(doc: HarnessDoc, item: str, row: int, column: int, text: str) -> None:
    """Set cell (`row`, `column`) of table `item` (`authors`, `revisions`). Row `len(rows)` is
    the new row: type its first cell (the key) first. An empty first cell removes the row; an
    empty other cell removes that key of the entry."""
    entries, _ = _new_entries(doc, item, row, column, text)
    block = _own_block(doc)
    if entries:
        block[item] = dict(entries)
    else:
        block.pop(item, None)
    _drop_empty(doc)

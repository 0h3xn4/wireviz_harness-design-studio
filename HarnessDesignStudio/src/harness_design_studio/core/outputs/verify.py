# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Output verifier v2: re-reads the finished artefacts (CSV, SVG, PDF, YAML, JSON, XLSX, manifest)
and compares them with the model. It does not import the table or drawing builders; it parses
the bytes and derives what they must contain straight from the project, so a bug in a builder
cannot hide itself.

The words of a loose cable end (role `loose`, D-201) are stated here a second time (`_OPEN_*`),
never imported from the builders: the part `TBD-CONNECTOR (loose end)`, the mate `open end`, the
label `ID open end`, the BOM line `(open end)`, the tests `(open end)`, the mass never counted,
the drawing's `part/` and `end/` texts and the head of the end in the build workbook.

The splices (role `splice`, format 3, M6a) are checked with this module's own nets (`_nets`, a third
copy beside `core/nets.py` and `core/verify.py`): the column *Via* of the wire list, the tests per
pair of ends of a net, no label for a splice, the splice block of the build workbook, the drawn
node and the WireViz style; their words are stated here again (`_SPLICE_*`).

The row layout of a connector (format 4, design of 4.0.0 section 7) is read with the verifier's
own copy of its resolution (`verify_plan.face_rows`, never `core/row_layout.py`): the column
*Pin row* of `box_pinouts.csv` while some box connector has a layout and of a harness's pinout
table while some connector of the harness has one; `export.json` carries `row_layout` of the parts
and the box connectors as the model does.

The text of a label follows the label format in force (`model.label_format`, D-198): `standard`,
`compact`, `descriptive` or `custom`, whose templates are filled in with the verifier's own copy
of the template rules (`verify_labels.py`: `_LABEL_*`, `_label_template_usable`, `_fill_label`,
never `core/label_format.py` or `tables.py`); `tests/test_label_format_outputs.py` reads the imports
and compares the copy with the core's. The labels table and the Labels sheet of the build workbook are
the only outputs that carry the texts.

The Production sheet of the build workbook (4.1.0) is worded a second time by
`verify_production.production_rows`, the verifier's own copy of its rows, and every sheet with
lengths ends with the sentences of `verify_production._length_lines`, a row each.

The Review sheet of the build workbook (4.3.0) is worded a second time by
`verify_review.review_rows`, the verifier's own copy of the review view, from the findings that
`verify_outputs` runs once (`checks.find` and `drc.run`, as for `system/drc_findings.csv`); the
open items of the checks of *Start here* are `verify_review.expected_items`, which both sheets
use."""

import csv
import hashlib
import html
import io
import json
import re
import zipfile
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

from harness_design_studio import __version__
from harness_design_studio.core import checks, configcheck, drc, settings
from harness_design_studio.core.checks import Finding
from harness_design_studio.core.deviations import (
    override_text,
    tests_band,
    tests_cell,
    uses_overrides,
    wire_marks,
)
from harness_design_studio.core.io.layout import model_hash
from harness_design_studio.core.model import Connector, Harness, Link, Pin, Project, Wire
from harness_design_studio.core.model.physical import LOOSE_ROLE
from harness_design_studio.core.verify import VerifyReport, link_issues

from .export_units import missing_units
from .stamp import parse_csv
from .verify_icd import check_icd
from .verify_labels import (
    _OPEN_END,
    _connector_label_text,
    _label_format,
    _open,
    _wire_label_texts,
)
from .verify_plan import face_rows, plan_stamp, row_numbers, verify_plans
from .verify_production import (
    _NO_DEPTHS,
    Depths,
    _end_depths,
    _face_ends,
    _from_rear,
    _landings,
    _length_lines,
    production_rows,
)
from .verify_production import HEADER as _PRODUCTION_HEADER
from .verify_review import LOOSE_CHECK as _LOOSE_CHECK
from .verify_review import SHEET as _REVIEW
from .verify_review import START_LINE as _REVIEW_LINE
from .verify_review import Review, block_rows, expected_items, head_rows, review_rows

# A loose cable end, worded independently of tables.py, drawing.py and buildsheet.py (D-201).
_OPEN_PART_TAG = " (loose end)"
_OPEN_BOM_PART = "(open end)"
_OPEN_BOM_TEXT = "Connector not chosen yet (loose end)"
_OPEN_TEST = "test when the end is decided"
# A splice, worded independently of tables.py, buildsheet.py and drawing.py (format 3).
_VIA = "Via"
_SPLICE_ISOLATION = "all other nets and shields"
_SPLICE_BLOCK = "Splices: each node joins the wires listed on it"
_JSON_VERSION = 2  # `format_version` of system/export.json since 4.0.0 (D-251, L4)


def _open_ends(h: Harness) -> set[str]:
    return {c.id for c in h.connectors if c.role == LOOSE_ROLE}


def _splice(c: Connector) -> bool:
    return c.role == "splice"


def _splice_set(h: Harness) -> set[str]:
    return {c.id for c in h.connectors if c.role == "splice"}


def _nets(h: Harness) -> list[tuple[frozenset[tuple[str, str]], frozenset[str]]]:
    """The nets of a harness as (pins, wire IDs): every wire starts as a net of its two pins, and
    nets that share a pin are merged until none do. The output check's own copy (the core has
    `core/nets.py`, the verifier `core/verify.py` `splice_nets`; a test compares the three)."""
    nets: list[tuple[set[tuple[str, str]], set[str]]] = []
    for w in h.wires:
        pins = {(w.from_connector, w.from_pin), (w.to_connector, w.to_pin)}
        ids = {w.id}
        keep = []
        for other in nets:
            if other[0] & pins:
                pins |= other[0]
                ids |= other[1]
            else:
                keep.append(other)
        nets = [*keep, (pins, ids)]
    return [(frozenset(p), frozenset(i)) for p, i in nets]


def _nat(text: str) -> tuple[tuple[int, int | str], ...]:
    return tuple((0, int(x)) if x.isdigit() else (1, x) for x in re.split(r"(\d+)", text) if x)


def _shield_groups(h: Harness) -> dict[str, str]:
    """The verifier's own word for the shield column: every group a wire is in, in natural ID
    order, joined by `;`."""
    out: dict[str, list[str]] = {}
    for s in sorted(h.shields, key=lambda x: _nat(x.id)):
        for wid in s.wire_ids:
            ids = out.setdefault(wid, [])
            if s.id not in ids:
                ids.append(s.id)
    return {wid: ";".join(ids) for wid, ids in out.items()}


def _pin_nat(pin: tuple[str, str]) -> tuple[tuple[tuple[int, int | str], ...], ...]:
    return _nat(pin[0]), _nat(pin[1])


def _shortest(h: Harness, ids: frozenset[str], a: tuple[str, str], b: tuple[str, str]) -> list[str]:
    """The wires of the shortest way from pin `a` to pin `b` over the wires `ids` (a tie: the wire
    with the smaller ID first), in order."""
    edges: dict[tuple[str, str], list[tuple[str, tuple[str, str]]]] = defaultdict(list)
    for w in sorted(h.wires, key=lambda x: x.id):
        if w.id in ids:
            x, y = (w.from_connector, w.from_pin), (w.to_connector, w.to_pin)
            edges[x].append((w.id, y))
            edges[y].append((w.id, x))
    paths: dict[tuple[str, str], list[str]] = {a: []}
    layer = [a]
    while layer and b not in paths:
        nxt = []
        for node in layer:
            for wid, far in edges[node]:
                if far not in paths:
                    paths[far] = [*paths[node], wid]
                    nxt.append(far)
        layer = nxt
    return paths.get(b, [])


MANIFEST = "manifest.json"
RUN_RECORD = "run_record.json"  # core.run_record: kept next to the outputs, outside the manifest
OPEN_DATA_FOLDER = (
    "data"  # the open data an export may add (JSON and CSV of every result): not listed
)
HARNESS_FILES = (
    "wirelist.csv",
    "pinouts.csv",
    "bom.csv",
    "mass_length.csv",
    "tests.csv",
    "labels.csv",
    "wireviz.yaml",
)  # plus accessories.csv for a harness that has accessories (D-170) and segments.csv for one
# that has a branch point (2.3.0, D-243 B7)
SYSTEM_FILES = (
    "bom.csv", "mass_length.csv", "mating_matrix.csv", "traceability.csv", "box_pinouts.csv",
    "drc_findings.csv", "drc_report.md", "changelog.csv", "version_report.md", "export.json", "provenance.json", "system.xlsx",
    "block_diagram.svg",
    "block_diagram.pdf", "harness_overview.svg", "harness_overview.pdf",
)  # fmt: skip
CONNECTION_FILES = ("connections.csv", "connections.xlsx")  # only for a project with links (W2)


def read_folder(folder: Path | str) -> dict[str, bytes]:
    """The files of an outputs folder by path. The folder `data/` (the open data an export may add
    beside the outputs, with no stamp and no place in the manifest) is not read: it is no output."""
    root = Path(folder)
    return {
        rel: p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and not p.is_symlink() and not p.name.endswith(".tmp")
        if not (rel := p.relative_to(root).as_posix()).startswith(f"{OPEN_DATA_FOLDER}/")
    }


def _table(files: dict[str, bytes], rel: str) -> list[list[str]] | None:
    return parse_csv(files[rel]) if rel in files else None


def _svg_text(data: bytes) -> str:
    return " ".join(re.findall(r"<text[^>]*>([^<]*)</text>", data.decode()))


def _pdf_pages(data: bytes) -> int:
    return len(re.findall(rb"/Type /Page /", data))


def _unescape(s: str) -> str:
    return s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")


DAMAGE = (
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    AttributeError,
    RecursionError,
    EOFError,
    OSError,
    zipfile.BadZipFile,
    NotImplementedError,  # zipfile: a damaged header names a zip version or method it lacks
    zlib.error,
    csv.Error,
)


def _guard(r: VerifyReport, what: str, fn: Callable[[], None]) -> None:
    """Damaged or unexpected file content is a finding, never a crash."""
    try:
        fn()
    except DAMAGE as exc:
        r.error(
            "out_unreadable",
            f"{what} could not be read ({type(exc).__name__}): it is damaged or not what the tool wrote.",
            what,
        )


def verify_outputs(project: Project, files: dict[str, bytes]) -> VerifyReport:
    r = VerifyReport()
    current = model_hash(project)
    short = current[:12]
    _guard(r, MANIFEST, lambda: _manifest(r, files, current))
    for rel in sorted(files):
        if rel != MANIFEST:
            _guard(r, rel, lambda rel=rel: _stamp(r, rel, files[rel], short))  # type: ignore[misc]
    found = [*checks.find(project), *drc.run(project)]  # once: the Review sheets and the DRC table
    for h in sorted(project.harnesses.values(), key=lambda x: x.id):
        _guard(r, f"harnesses/{h.id}", lambda h=h: _harness(r, project, h, files, found))  # type: ignore[misc]
    _guard(r, "system", lambda: _system(r, project, files, found))
    # the interface control document (5.3.0): written only with `export --icd`
    _guard(r, "system/icd.pdf", lambda: check_icd(project, files, r.error))
    # the harness plans (3.0.0, D-242): each plan the manifest lists, worked out on its own
    verify_plans(r, project, files, lambda what, fn: _guard(r, what, fn))
    # a harness made from a link must still carry the link's pairs: outputs of a harness that
    # drifted from its link would describe something else than the agreed pinout
    r.issues.extend(link_issues(project))
    return r


def _manifest(r: VerifyReport, files: dict[str, bytes], current: str) -> None:
    raw = files.get(MANIFEST)
    if raw is None:
        return  # an in-memory set has no manifest; a folder always does
    try:
        doc = json.loads(raw)
        listed = {f["path"]: (f["sha256"], f["bytes"]) for f in doc["files"]}
    except ValueError, KeyError, TypeError:
        r.error("out_manifest", "The manifest cannot be read.", MANIFEST)
        return
    if doc.get("model_hash") != current:
        r.error("out_stale", "The outputs were made from an older version of the design.", MANIFEST)
        r.stale = True
    for rel, (digest, size) in sorted(listed.items()):
        data = files.get(rel)
        if data is None:
            r.error("out_missing", f"{rel} is listed in the manifest but missing.", rel)
        elif hashlib.sha256(data).hexdigest() != digest or len(data) != size:
            r.error("out_modified", f"{rel} was changed after it was exported.", rel)
    for rel in sorted(set(files) - set(listed) - {MANIFEST, RUN_RECORD}):
        r.warning("out_unlisted", f"{rel} is not listed in the manifest.", rel)


def _stamp(r: VerifyReport, rel: str, data: bytes, short: str) -> None:
    if rel.endswith((".csv", ".yaml")):
        first = data.split(b"\n", 1)[0].decode()
        ok = first.startswith("# harness-design-studio ") and first.endswith(f"model {short}")
    elif rel.endswith(".md"):
        ok = (
            data.startswith(b"<!-- harness-design-studio ")
            and f"model {short}".encode() in data.split(b"\n", 1)[0]
        )
    elif rel.endswith(".svg"):
        ok = (
            re.search(
                rb"<desc>harness-design-studio [^<]* model " + short.encode() + rb"[^<]*</desc>",
                data,
            )
            is not None
        )
    elif rel.endswith(".pdf"):
        ok = f"model {short}".encode() in data
    elif rel.endswith(".json"):
        ok = f'"model_hash": "{short}'.encode() in data
    elif rel.endswith(".xlsx"):
        ok = _xlsx_hash(data) == short
    elif rel.endswith(".ods"):  # the harness plan: the model hash on its About sheet
        ok = plan_stamp(data) == short
    else:
        return
    if not ok:
        r.error("out_stamp", f"{rel} does not carry the current generator and model stamp.", rel)


def _xlsx_sheets(data: bytes) -> dict[str, list[list[str]]]:
    """Read the inline-string cells of a workbook straight from its XML (fast, no spreadsheet
    library): sheet name -> rows."""
    out: dict[str, list[list[str]]] = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = re.findall(r'<sheet [^>]*name="([^"]*)"', z.read("xl/workbook.xml").decode())
        for n, name in enumerate(names, start=1):
            xml = z.read(f"xl/worksheets/sheet{n}.xml").decode()
            rows = []
            for row in re.findall(r"<row [^>]*>(.*?)</row>", xml, flags=re.S):
                rows.append(
                    [
                        html.unescape("".join(re.findall(r"<t[^>]*>([^<]*)</t>", c)))
                        for c in re.findall(r"<c [^>]*?(?:/>|>.*?</c>)", row, flags=re.S)
                    ]
                )
            out[html.unescape(name)] = rows
    return out


def _xlsx_hash(data: bytes) -> str:
    rows = _xlsx_sheets(data).get("About", [])
    return rows[1][1][:12] if len(rows) > 1 and len(rows[1]) > 1 else ""


def _xlsx_rows(data: bytes, sheet: str) -> list[list[str]]:
    return _xlsx_sheets(data).get(sheet, [])


def _harness(
    r: VerifyReport,
    project: Project,
    h: Harness,
    files: dict[str, bytes],
    found: list[Finding] | None = None,
) -> None:
    base = f"harnesses/{h.id}"
    for name in HARNESS_FILES:
        if f"{base}/{name}" not in files:
            r.error("out_missing", f"{base}/{name} was not generated.", h.id)
    if h.accessories and f"{base}/accessories.csv" not in files:
        r.error("out_missing", f"{base}/accessories.csv was not generated.", h.id)
    if not h.accessories and f"{base}/accessories.csv" in files:
        r.error("out_accessories", f"{h.id} has no accessories but a file lists some.", h.id)
    wl = _table(files, f"{base}/wirelist.csv")
    if wl:
        expected = {w.id: w for w in h.wires}
        rows = wl[1:]
        got = Counter(row[0] for row in rows)
        for wid in sorted(expected):
            if got[wid] == 0:
                r.error("out_wire_missing", f"Wire {wid} is not in the wire list of {h.id}.", wid)
            elif got[wid] > 1:
                r.error(
                    "out_wire_duplicated",
                    f"Wire {wid} appears {got[wid]} times in the wire list of {h.id}.",
                    wid,
                )
        for wid in sorted(set(got) - set(expected)):
            r.error(
                "out_wire_extra",
                f"The wire list of {h.id} has {wid}, which is not in the design.",
                wid,
            )
        for row in rows:
            w = expected.get(row[0])
            if w is None:
                continue
            want = [
                w.from_connector,
                w.from_pin,
                w.to_connector,
                w.to_pin,
                "pending" if w.gauge_awg is None else str(w.gauge_awg),
            ]
            if row[3:8] != want:
                r.error(
                    "out_wire_differs",
                    f"Wire {w.id} in the wire list does not match the design (ends or gauge).",
                    w.id,
                )
            if w.length_m is not None and (not row[10] or abs(float(row[10]) - w.length_m) > 1e-9):
                r.error(
                    "out_wire_differs",
                    f"Wire {w.id} has a different length in the wire list.",
                    w.id,
                )
        r.wires_checked += len(h.wires)
    po = _table(files, f"{base}/pinouts.csv")
    if po:
        pins = {(row[0], row[4]) for row in po[1:]}
        want_pins = {(c.id, p.id) for c in h.connectors for p in c.pins}
        if pins != want_pins:
            r.error(
                "out_pinout",
                f"The pinout table of {h.id} lists different pins than the design.",
                h.id,
            )
        used: dict[tuple[str, str], set[str]] = defaultdict(set)
        for w in h.wires:
            used[(w.from_connector, w.from_pin)].add(w.id)
            used[(w.to_connector, w.to_pin)].add(w.id)
        for row in po[1:]:
            if set(filter(None, row[7].split(";"))) != used.get((row[0], row[4]), set()):
                r.error(
                    "out_pinout",
                    f"Pin {row[0]}.{row[4]} lists the wrong wires in the pinout table.",
                    h.id,
                )
                break
    ts = _table(files, f"{base}/tests.csv")
    if ts:
        cont = [row for row in ts[1:] if row[1] == "continuity"]
        iso = [row for row in ts[1:] if row[1] == "isolation"]
        spliced = bool(_splice_set(h))  # a net through a splice has a test per pair of its ends
        if not spliced and sorted(row[7] for row in cont) != sorted(w.id for w in h.wires):
            r.error(
                "out_tests", f"{h.id} does not have exactly one continuity test per wire.", h.id
            )
        if not spliced and len(iso) != len(h.wires) + len(h.shields):
            r.error(
                "out_tests", f"{h.id} does not have one isolation test per wire and shield.", h.id
            )
    lb = _table(files, f"{base}/labels.csv")
    plugs = sum(1 for c in h.connectors if not _splice(c))  # a splice has no label
    if lb and len(lb) - 1 != plugs + 2 * len(h.wires) + (1 if h.label else 0):
        r.error("out_labels", f"{h.id} has the wrong number of labels.", h.id)
    yml = files.get(f"{base}/wireviz.yaml")
    if yml is not None:
        text = yml.decode()
        if len(re.findall(r"^  - - ", text, flags=re.M)) != len(h.wires):
            r.error(
                "out_yaml", f"The WireViz file of {h.id} has the wrong number of connections.", h.id
            )
    x = files.get(f"{base}/{h.id}.xlsx")
    if x is not None:
        ids = [row[0] for row in _xlsx_rows(x, "Wire list")[1:]]
        if sorted(ids) != sorted(w.id for w in h.wires):
            r.error(
                "out_xlsx", f"The workbook of {h.id} lists different wires than the design.", h.id
            )
    _harness_cells(r, project, h, files)
    _harness_tables(r, project, h, files)
    _build_workbook(r, project, h, files, found)
    _routing(r, project, h, files)
    if _has_drawings(files):  # D-169: the drawings are optional, but all or none of the harnesses
        _drawings(r, project, h, files)


# ---- cell-level expectations, derived from the project alone ------------------------------------


def _length(h: Harness, wire_id: str) -> float | None:
    """A wire's own length, else the sum of the segments on the path between its connectors
    (worked out here, not imported from the table builders)."""
    return _length_of(h, next(x for x in h.wires if x.id == wire_id))


def _length_of(h: Harness, w: Wire, depths: Depths = _NO_DEPTHS) -> float | None:
    """A wire's own length, else its path less the depth of each face end (`depths`)."""
    if w.length_m is not None:
        return w.length_m
    return _from_rear(_path_of(h, w), w, depths)


def _path_of(h: Harness, w: Wire) -> float | None:
    adj: dict[str, list[tuple[str, float | None]]] = defaultdict(list)
    for s in h.segments:
        adj[s.from_node].append((s.to_node, s.length_m))
        adj[s.to_node].append((s.from_node, s.length_m))
    seen = {w.from_connector}
    stack: list[tuple[str, list[float | None]]] = [(w.from_connector, [])]
    while stack:
        node, trail = stack.pop()
        if node == w.to_connector:
            return None if any(x is None for x in trail) else sum(x for x in trail if x is not None)
        for nxt, ln in adj[node]:
            if nxt not in seen:
                seen.add(nxt)
                stack.append((nxt, [*trail, ln]))
    return None


def _saved_order(h: Harness) -> dict[str, Any]:
    """A harness as the JSON export shows it: its lists in ID order (as in the saved files)."""
    data = h.model_dump(mode="json")
    for key in (
        "connectors",
        "wires",
        "splices",
        "shields",
        "branch_points",
        "segments",
        "accessories",
    ):
        if key in data:  # a sparse list (accessories) is left out while it is empty
            data[key] = sorted(data[key], key=lambda x: x["id"])
    return data


def _same_number(cell: str, expected: float | None) -> bool:
    if expected is None:
        return cell == ""
    try:
        return abs(float(cell) - expected) <= 1e-5 * max(1.0, abs(expected))
    except ValueError:
        return False


def _mass(project: Project, h: Harness) -> tuple[float, bool]:
    """Mass of the parts whose mass is known, and whether every mass and length was known."""
    total, complete = 0.0, True
    for c in h.connectors:
        if _splice(c):
            continue  # a splice: only under the model full_bom
        part = None if _open(c) else project.parts.get(c.part_id)  # an open end is never counted
        if part is None or part.mass_g is None:
            complete = False
        else:
            total += part.mass_g
    depths = _end_depths(project, h)
    for w in h.wires:
        part = project.parts.get(w.part_id) if w.part_id else None
        length = _length_of(h, w, depths)
        if part is None or part.mass_per_m_g is None or length is None:
            complete = False
        else:
            total += part.mass_per_m_g * length / part.conductors
    return total, complete


def _margin(project: Project) -> float | None:
    cfg = project.config.get("generation")
    value = cfg.values.get("mass_margin_fraction") if cfg else None
    return float(value) if isinstance(value, int | float) and not isinstance(value, bool) else None


def _harness_cells(r: VerifyReport, project: Project, h: Harness, files: dict[str, bytes]) -> None:
    base = f"harnesses/{h.id}"
    shield_of = _shield_groups(h)
    depths = _end_depths(project, h)
    wl = wl_whole = _table(files, f"{base}/wirelist.csv")
    if wl and _splice_set(h):  # the very last column, only for a harness with a splice
        if wl[0][-1:] != [_VIA]:
            r.error("out_wire_differs", f"The wire list of {h.id} has no column {_VIA}, but {h.id} has a splice.", h.id)  # fmt: skip
        else:
            splices = _splice_set(h)
            via: dict[str, str] = {}
            for pins, ids in _nets(h):
                shown = ";".join(sorted({c for c, _p in pins if c in splices}, key=_nat))
                via.update(dict.fromkeys(ids, shown))
            for row in wl[1:]:
                if row[0] in via and row[-1] != via[row[0]]:
                    r.error("out_wire_differs", f"Wire {row[0]} in the wire list of {h.id} differs from the design: via.", row[0])  # fmt: skip
            wl = [row[:-1] for row in wl]
    elif wl and wl[0][-1:] == [_VIA]:
        r.error("out_wire_differs", f"The wire list of {h.id} has a column {_VIA}, but {h.id} has no splice.", h.id)  # fmt: skip
    if wl:
        by_id = {w.id: w for w in h.wires}
        has_over = uses_overrides(project)  # a last column, only when a wire has an override
        if (wl[0][-1:] == ["Overrides"]) != has_over:
            r.error(
                "out_wire_differs",
                f"The wire list of {h.id} has the wrong columns for the overrides.",
                h.id,
            )
        elif has_over:
            for row in wl[1:]:
                w = by_id.get(row[0])
                if w is not None and row[-1] != override_text(w):
                    r.error(
                        "out_wire_differs",
                        f"Wire {w.id} in the wire list of {h.id} differs from the design: overrides.",
                        w.id,
                    )
            wl = [row[:-1] for row in wl]
        has_strip = any(
            x.strip_a_mm is not None or x.strip_b_mm is not None
            for g in project.harnesses.values()
            for x in g.wires
        )
        if (len(wl[0]) >= 2 and wl[0][-2:] == _STRIP_HEADER) != has_strip:
            r.error(
                "out_wire_differs",
                f"The wire list of {h.id} has the wrong columns for the strip lengths.",
                h.id,
            )
        has_req = _uses_requirements(project)
        if ("Requirement" in wl[0]) != has_req:
            r.error(
                "out_wire_differs",
                f"The wire list of {h.id} has the wrong columns for the requirement IDs.",
                h.id,
            )
        for row in wl[1:]:
            w = by_id.get(row[0])
            if w is None or len(row) < 13:
                continue
            wrong = []
            has_emc = any(t.emc_class for t in project.interface_types.values())
            has_text = any(x.label or x.note for g in project.harnesses.values() for x in g.wires)
            if has_req:
                i = project.interfaces.get(w.interface_id or "")
                at = 13 + (1 if has_emc else 0)
                if len(row) <= at or row[at] != ((i.requirement_id if i else None) or ""):
                    wrong.append("requirement")
            if has_strip:
                at = 13 + (1 if has_emc else 0) + (1 if has_req else 0) + (2 if has_text else 0)
                if len(row) < at + 2 or not (
                    _same_number(row[at], w.strip_a_mm) and _same_number(row[at + 1], w.strip_b_mm)
                ):
                    wrong.append("strip length")
            if has_emc:
                i = project.interfaces.get(w.interface_id or "")
                t = project.interface_types.get(i.type_id) if i else None
                if len(row) < 14 or row[13] != ((t.emc_class if t else None) or ""):
                    wrong.append("EMC class")
            if has_text:
                at = 13 + (1 if has_emc else 0) + (1 if has_req else 0)
                if len(row) < at + 2 or (row[at], row[at + 1]) != (w.label or "", w.note):
                    wrong.append("label or note")
            if row[1] != (w.signal or ""):
                wrong.append("signal")
            if row[2] != (w.interface_id or ""):
                wrong.append("interface")
            if row[8] != (w.part_id or ""):
                wrong.append("part")
            if row[9] != (w.colour or ""):
                wrong.append("colour")
            if not _same_number(row[10], _length_of(h, w, depths)):
                wrong.append("length")
            if row[11] != shield_of.get(w.id, ""):
                wrong.append("shield group")
            if bool(row[12]) != w.locked:
                wrong.append("locked")
            if wrong:
                r.error(
                    "out_wire_differs",
                    f"Wire {w.id} in the wire list of {h.id} differs from the design: {', '.join(wrong)}.",
                    w.id,
                )
    ts = _table(files, f"{base}/tests.csv")
    if ts:
        by_id = {w.id: w for w in h.wires}
        ends = _open_ends(h)
        for row in ts[1:]:
            w = by_id.get(row[7]) if row[1] == "continuity" and " via " not in row[3] else None
            if w is not None and (
                row[2] != _test_end(ends, w.from_connector, w.from_pin)
                or row[3] != _test_end(ends, w.to_connector, w.to_pin)
            ):
                r.error(
                    "out_tests",
                    f"The continuity test of {w.id} in {h.id} tests the wrong pins.",
                    w.id,
                )
    lb = _table(files, f"{base}/labels.csv")
    if lb:
        want = {c.id for c in h.connectors if not _splice(c)}
        want |= {f"{w.id}-{s}" for w in h.wires for s in "AB"}
        if h.label:
            want.add(h.id)
        if {row[0] for row in lb[1:]} != want:
            r.error(
                "out_labels", f"The labels of {h.id} are not the connectors and wire ends.", h.id
            )
    ml = _table(files, f"{base}/mass_length.csv")
    if ml and len(ml) >= 2:
        _mass_row(r, project, h, ml[1], h.id)
    yml = files.get(f"{base}/wireviz.yaml")
    if yml is not None:
        text = yml.decode()
        listed = set(re.findall(r'^  "([^"]+)":$', text, flags=re.M))
        if listed != {c.id for c in h.connectors} | {w.id for w in h.wires}:
            r.error(
                "out_yaml",
                f"The WireViz file of {h.id} lists different parts than the design.",
                h.id,
            )
    x = files.get(f"{base}/{h.id}.xlsx")
    if x is not None and wl and _xlsx_rows(x, "Wire list") != wl_whole:
        r.error("out_xlsx", f"The workbook of {h.id} differs from its wire list.", h.id)


def _mass_row(r: VerifyReport, project: Project, h: Harness, row: list[str], what: str) -> None:
    if len(row) != 10:
        r.error(
            "out_mass", f"The mass and length row of {what} has the wrong number of columns.", what
        )
        return
    total, complete = _mass(project, h)
    depths = _end_depths(project, h)
    lengths = [_length_of(h, w, depths) for w in h.wires]
    known = sum(x for x in lengths if x is not None)
    unknown = sum(1 for x in lengths if x is None)
    margin = _margin(project)
    ok = (
        row[1] == str(len(h.wires))
        and row[2] == str(sum(1 for c in h.connectors if not _splice(c)))
        and _same_number(row[3], known)
        and row[4] == str(unknown)
        and _same_number(row[5], total)
        and _same_number(row[6], None if margin is None else total * margin)
        and _same_number(row[7], None if margin is None else total * (1 + margin))
        and row[8] == ("yes" if complete and unknown == 0 else "no")
        and row[9] == _missing_mass_data(project, h)
    )
    if not ok:
        r.error("out_mass", f"The mass and length of {what} do not match the design.", what)


def _drawings(r: VerifyReport, project: Project, h: Harness, files: dict[str, bytes]) -> None:
    base = f"harnesses/{h.id}"
    svgs = sorted(k for k in files if re.fullmatch(re.escape(base) + r"/drawing_A3_s\d+\.svg", k))
    if not svgs:
        r.error("out_missing", f"{h.id} has no drawing.", h.id)
        return
    nums = sorted(int(re.search(r"_s(\d+)\.svg", k).group(1)) for k in svgs)  # type: ignore[union-attr]
    if nums != list(range(1, len(nums) + 1)):
        r.error(
            "out_drawing", f"The drawing sheets of {h.id} are not numbered 1 to {len(nums)}.", h.id
        )
    text = " ".join(_svg_text(files[k]) for k in svgs)
    words = set(text.split())
    for wid in sorted(w.id for w in h.wires):
        if _unescape(wid) not in words:
            r.error("out_drawing", f"Wire {wid} is missing from the drawing of {h.id}.", wid)
    for c in h.connectors:
        if c.id not in words and c.id not in text:
            r.error("out_drawing", f"Connector {c.id} is missing from the drawing of {h.id}.", c.id)
    if "sheet" in configcheck.titleblock_fields(project):  # a title block may leave it out
        for k in svgs:
            sheet = re.search(r"_s(\d+)\.svg", k).group(1)  # type: ignore[union-attr]
            if f"{sheet} / {len(svgs)}" not in _svg_text(files[k]):
                r.error(
                    "out_drawing", f"The title block of {k} shows the wrong sheet number.", h.id
                )
    a3 = files.get(f"{base}/drawing_A3.pdf")
    if a3 is not None and _pdf_pages(a3) != len(svgs):
        r.error(
            "out_drawing",
            f"The A3 PDF of {h.id} has a different number of sheets than the SVG files.",
            h.id,
        )
    for size in ("A3", "A4"):
        pdf = files.get(f"{base}/drawing_{size}.pdf")
        if pdf is not None:
            for w in h.wires:
                if w.id.encode() not in pdf:
                    r.error(
                        "out_drawing",
                        f"Wire {w.id} is missing from the {size} PDF of {h.id}.",
                        w.id,
                    )
                    break
    _drawing_pins(r, project, h, svgs, files)
    _drawn_open_ends(r, h, svgs, files)
    _drawn_splices(r, h, svgs, files)
    for size in ("A3", "A4"):
        pdf = files.get(f"{base}/drawing_{size}.pdf")
        if pdf is not None:
            wired = {(w.from_connector) for w in h.wires} | {w.to_connector for w in h.wires}
            for c in h.connectors:
                # a connector with no wire is not drawn as a box: its pins are in the spare-pin line
                needle = b"(" + c.id.encode() + b") Tj" if c.id in wired else c.id.encode()
                if needle not in pdf:
                    r.error("out_drawing", f"Connector {c.id} is missing from the {size} PDF of {h.id}.", c.id)  # fmt: skip
                    break
    if a3 is not None:
        _pdf_matches_svgs(r, f"The A3 PDF of {h.id}", a3, [files[k] for k in svgs], h.id)
    if a3 is not None or files.get(f"{base}/drawing_A4.pdf") is not None:
        _unencodable(r, f"the PDF drawings of {h.id}", [files[k] for k in svgs], h.id)


_TEXT = re.compile(r"<text ([^>]*)>([^<]*)</text>")


def _svg_items(data: bytes) -> list[tuple[str, str]]:
    """(data-ref label or "", text) of every text element of a drawing."""
    out = []
    for attrs, content in _TEXT.findall(data.decode()):
        ref = re.search(r'data-ref="([^"]*)"', attrs)
        out.append((html.unescape(ref[1]) if ref else "", html.unescape(content)))
    return out


def _drawn_signal(project: Project, h: Harness, cid: str, pin: str) -> str:
    """The signal a pin row shows: the cable connector's, else the box connector's it mates with."""
    conn = next((c for c in h.connectors if c.id == cid), None)
    box = project.connectors.get(conn.mates_with or "") if conn else None
    for c in (conn, box):
        sig = next((p.signal for p in (c.pins if c else []) if p.id == pin and p.signal), None)
        if sig:
            return sig
    return ""


def _drawing_pins(
    r: VerifyReport, project: Project, h: Harness, svgs: list[str], files: dict[str, bytes]
) -> None:
    """Every pin row of the drawing shows the right pin number and signal, and every wire end is
    drawn. (The drawing labels each pin and signal text with `data-ref` so it can be found.)"""
    real = {(c.id, p.id) for c in h.connectors for p in c.pins}
    drawn: set[tuple[str, str]] = set()
    bad: list[str] = []
    for k in svgs:
        for ref, text in _svg_items(files[k]):
            kind, _s, rest = ref.partition("/")
            if kind not in ("pin", "sig"):
                continue
            cid, _s, pin = rest.partition("/")
            if (cid, pin) not in real:
                bad.append(f"{cid}.{pin} is not a pin of the design")
            elif kind == "pin":
                drawn.add((cid, pin))
                if text != pin:
                    bad.append(f"pin {cid}.{pin} is drawn as '{text}'")
            else:
                want = _drawn_signal(project, h, cid, pin)
                cut = text.endswith("~") and len(text) < len(want) and want.startswith(text[:-1])
                if text != want and not cut:
                    bad.append(f"the signal of {cid}.{pin} is drawn as '{text}'")
    for w in h.wires:
        for end in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if end not in drawn:
                bad.append(f"pin {end[0]}.{end[1]} of wire {w.id} is not drawn")
    for text in dict.fromkeys(bad[:3]):
        r.error("out_drawing", f"The drawing of {h.id} is wrong: {text}.", h.id)
    if len(bad) > 3:
        r.error("out_drawing", f"The drawing of {h.id} has {len(bad) - 3} more wrong pins.", h.id)


def _drawn_open_ends(r: VerifyReport, h: Harness, svgs: list[str], files: dict[str, bytes]) -> None:
    """A loose end with wires is drawn as an open end: its part line reads `PART (loose end),
    N-pin` (cut with `~` when it is too long) and its mate line `open end`, both labelled with
    `data-ref` (`part/ID`, `end/ID`); no other connector carries those labels."""
    ends = {c.id: c for c in h.connectors if _open(c)}
    wired = {w.from_connector for w in h.wires} | {w.to_connector for w in h.wires}
    seen: set[str] = set()
    bad: list[str] = []
    for k in svgs:
        for ref, text in _svg_items(files[k]):
            kind, _s, cid = ref.partition("/")
            if kind not in ("part", "end"):
                continue
            c = ends.get(cid)
            if c is None:
                bad.append(f"{cid} is drawn as an open end but is not a loose end")
                continue
            want = _OPEN_END if kind == "end" else f"{c.part_id}{_OPEN_PART_TAG}, {len(c.pins)}-pin"
            cut = text.endswith("~") and len(text) < len(want) and want.startswith(text[:-1])
            if text != want and not cut:
                bad.append(
                    f"the {'mate' if kind == 'end' else 'part'} of {cid} is drawn as '{text}'"
                )
            if kind == "end":
                seen.add(cid)
    bad += [f"the loose end {cid} is not drawn as an open end" for cid in sorted(set(ends) & wired - seen)]  # fmt: skip
    for text in dict.fromkeys(bad[:3]):
        r.error("out_drawing", f"The drawing of {h.id} is wrong: {text}.", h.id)


def _drawn_splices(r: VerifyReport, h: Harness, svgs: list[str], files: dict[str, bytes]) -> None:
    """A splice with wires is drawn as a node with its ID labelled `splice/ID`; no other connector
    carries that label, and a splice has no signal texts (`sig/`)."""
    splices = _splice_set(h)
    wired = {w.from_connector for w in h.wires} | {w.to_connector for w in h.wires}
    seen: set[str] = set()
    bad: list[str] = []
    for k in svgs:
        for ref, text in _svg_items(files[k]):
            kind, _s, rest = ref.partition("/")
            if kind == "splice":
                if rest not in splices:
                    bad.append(f"{rest} is drawn as a splice but is not one")
                elif text != rest:
                    bad.append(f"the splice {rest} is drawn as '{text}'")
                seen.add(rest)
            elif kind == "sig" and rest.partition("/")[0] in splices:
                bad.append(f"the splice {rest.partition('/')[0]} is drawn with a signal")
    bad += [f"the splice {cid} is not drawn as a splice" for cid in sorted(splices & wired - seen)]
    for text in dict.fromkeys(bad[:3]):
        r.error("out_drawing", f"The drawing of {h.id} is wrong: {text}.", h.id)


def _pdf_texts(data: bytes) -> list[bytes]:
    """The strings the pages of a PDF of this tool show (uncompressed content streams)."""
    found = re.findall(rb"\(((?:\\.|[^\\()])*)\) Tj", data)
    return sorted(re.sub(rb"\\(.)", rb"\1", t) for t in found)


def _pdf_matches_svgs(r: VerifyReport, what: str, pdf: bytes, svgs: list[bytes], obj: str) -> None:
    """A PDF drawing carries the same texts as the SVG sheets it was made with (as Windows-1252)."""
    want = sorted(
        text.encode("cp1252", "replace") for svg in svgs for _ref, text in _svg_items(svg)
    )
    if _pdf_texts(pdf) != want:
        r.error("out_drawing", f"{what} does not show the same texts as the SVG drawing.", obj)


def _unencodable(r: VerifyReport, what: str, svgs: list[bytes], obj: str) -> None:
    """PDF text is Windows-1252; other characters turn into '?'. Say which, once."""
    chars = sorted(
        {ch for svg in svgs for _ref, text in _svg_items(svg) for ch in text if _no_cp1252(ch)}
    )
    if chars:
        names = ", ".join(f"{c} (U+{ord(c):04X})" for c in chars[:8])
        more = f" and {len(chars) - 8} more" if len(chars) > 8 else ""
        r.warning(
            "out_pdf_chars",
            f"These characters cannot be shown in {what} and appear as '?' there: {names}{more}. "
            "The SVG drawings show them correctly.",
            obj,
        )


def _no_cp1252(ch: str) -> bool:
    try:
        ch.encode("cp1252")
    except UnicodeEncodeError:
        return True
    return False


def _provenance(r: VerifyReport, project: Project, files: dict[str, bytes]) -> None:
    """The provenance file must say which design it was made from and which settings were
    placeholders, derived here from the project and not from the builder."""
    raw = files.get("system/provenance.json")
    if raw is None:
        return
    try:
        doc = json.loads(raw)
    except ValueError:
        r.error("out_provenance", "system/provenance.json is not valid JSON.", "provenance")
        return
    if not isinstance(doc, dict) or doc.get("format") != "harness-design-studio-provenance":
        r.error("out_provenance", "system/provenance.json has the wrong format.", "provenance")
        return
    settings = doc.get("settings", {})
    placeholders = sorted(n for n, c in project.config.items() if c.placeholder)
    listed = (
        sorted(n for n, v in settings.items() if isinstance(v, dict) and v.get("placeholder"))
        if isinstance(settings, dict)
        else []
    )
    if listed != placeholders:
        r.error(
            "out_provenance",
            "system/provenance.json does not list the placeholder settings of the design.",
            "provenance",
        )
    approvals = Counter(p.approval for p in project.parts.values())
    info = project.library_info
    want: dict[str, object] = {
        "tool_version": __version__,
        "model_hash": model_hash(project),
        "project": project.meta.name,
        "library": {
            "name": info.name, "version": info.version, "source": info.source, "date": info.date,
            "parts": len(project.parts), "parts_by_approval": dict(sorted(approvals.items())),
            "unverified_parts": sum(p.unverified for p in project.parts.values()),
        },
        "settings": {
            name: {"placeholder": cfg.placeholder, "values_sha256_16": _values_hash(cfg.values)}
            for name, cfg in sorted(project.config.items())
        },
        "design": {
            "units": len(project.units),
            "interfaces": len(project.interfaces),
            "harnesses": len(project.harnesses),
            "wires": sum(len(h.wires) for h in project.harnesses.values()),
            "released_harnesses": sum(h.status == "released" for h in project.harnesses.values()),
        },
    }  # fmt: skip
    wrong = [key for key, value in want.items() if doc.get(key) != value]
    if wrong:
        r.error(
            "out_provenance",
            f"system/provenance.json differs from the design: {', '.join(wrong)}.",
            "provenance",
        )


def _asbuilt_files(r: VerifyReport, project: Project, files: dict[str, bytes]) -> None:
    """The as-built report (S9): written only for a project that has as-built records, and then
    the table is the report of `core.asbuilt` and the text names no pass."""
    names = ("system/asbuilt_report.md", "system/asbuilt_report.csv")
    if not project.asbuilt:
        if any(n in files for n in names):
            r.error("out_asbuilt", "The as-built report is written only for a project that has as-built records.", "asbuilt_report")  # fmt: skip
        return
    from harness_design_studio.core import asbuilt

    for n in names:
        if n not in files:
            r.error("out_missing", f"{n} was not generated.", "asbuilt_report")
    table = _table(files, names[1])
    if table is not None and table != asbuilt.report_rows(project):
        r.error("out_asbuilt", "system/asbuilt_report.csv differs from the as-built records of the project.", "asbuilt_report")  # fmt: skip


def _values_hash(values: dict[str, object]) -> str:
    text = json.dumps(values, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _system(
    r: VerifyReport, project: Project, files: dict[str, bytes], found: list[Finding] | None = None
) -> None:
    for name in SYSTEM_FILES:
        if f"system/{name}" not in files:
            r.error("out_missing", f"system/{name} was not generated.", name)
    for name in CONNECTION_FILES:
        there = f"system/{name}" in files
        if project.links and not there:
            r.error("out_missing", f"system/{name} was not generated.", name)
        elif there and not project.links:
            r.error("out_connections", f"system/{name} is written only for a project that has connections.", name)  # fmt: skip
    _asbuilt_files(r, project, files)
    wires = [w for h in project.harnesses.values() for w in h.wires]
    _provenance(r, project, files)
    ml = _table(files, "system/mass_length.csv")
    if ml and (ml[-1][0] != "TOTAL" or ml[-1][1] != str(len(wires))):
        r.error(
            "out_mass", "The system mass and length table does not count every wire.", "mass_length"
        )
    elif ml:
        _mass_total(r, project, ml[-1])
        by_h = {row[0]: row for row in ml[1:-1]}
        if set(by_h) != set(project.harnesses):
            r.error(
                "out_mass",
                "The system mass table does not list exactly the harnesses.",
                "mass_length",
            )
        for hid, row in sorted(by_h.items()):
            if hid in project.harnesses:
                _mass_row(r, project, project.harnesses[hid], row, hid)
    harnesses = sorted(project.harnesses.values(), key=lambda x: x.id)
    bm = _table(files, "system/bom.csv")
    if bm:
        _compare_rows(r, "out_bom", "The system BOM", bm, _BOM_HEADER,
                      _bom_rows(project, harnesses), (0, 7), "bom")  # fmt: skip
    mm = _table(files, "system/mating_matrix.csv")
    if mm:
        boxes = {row[0] for row in mm[1:]}
        if boxes != set(project.connectors):
            r.error(
                "out_matrix",
                "The mating matrix does not list exactly the box connectors.",
                "mating_matrix",
            )
        pairs = {(row[0], row[4]) for row in mm[1:] if row[4]}
        for h in project.harnesses.values():
            for c in h.connectors:
                if c.mates_with and (c.mates_with, c.id) not in pairs:
                    r.error("out_matrix", f"{c.id} is missing from the mating matrix.", c.id)
        _compare_rows(r, "out_matrix", "The mating matrix", mm, _MATING_HEADER,
                      _mating_rows(project), (0, 4, 7), "mating_matrix")  # fmt: skip
    tr = _table(files, "system/traceability.csv")
    if tr:
        routed = {w.interface_id for w in wires if w.interface_id}
        kinds = [row[-1] if project.links and row else "interface" for row in tr[1:]]
        shown = [row for row, kind in zip(tr[1:], kinds, strict=True) if kind == "interface"]
        if {row[0] for row in shown} != set(project.interfaces):
            r.error(
                "out_trace",
                "The traceability matrix does not list exactly the interfaces.",
                "traceability",
            )
        if project.links and {
            row[0] for row, kind in zip(tr[1:], kinds, strict=True) if kind == "connection"
        } != set(project.links):
            r.error(
                "out_trace",
                "The traceability matrix does not list exactly the connections.",
                "traceability",
            )
        for row in shown:
            if len(row) > 7 and (row[7] == "yes") != (row[0] in routed):
                r.error("out_trace", f"{row[0]} is marked wrongly as routed or not routed.", row[0])
        head = _trace_header(project)
        if project.links:
            given = {row[0]: row[2] for row in tr[1:] if len(row) > 2 and row[-1] == "connection"}
            _compare_rows(r, "out_trace", "The traceability matrix", tr, head,
                          _trace_rows(project, given), (0, len(head) - 1), "traceability")  # fmt: skip
        else:
            _compare_rows(r, "out_trace", "The traceability matrix", tr, head,
                          _trace_rows(project, {}), (0,), "traceability")  # fmt: skip
    bp = _table(files, "system/box_pinouts.csv")
    if bp:
        attached: dict[tuple[str, str], list[str]] = defaultdict(list)
        for h in project.harnesses.values():
            mates = {c.id: c.mates_with for c in h.connectors}
            for w in h.wires:
                for cid, pin in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
                    if mates.get(cid):
                        attached[(mates[cid] or "", pin)].append(w.id)
        boxes_sorted = sorted(project.connectors.values(), key=lambda c: c.id)
        faces = _faces(project, boxes_sorted)
        # the column Current (A) last, while some device pin states a current (format 5)
        amps = any(p.current_a is not None for c in boxes_sorted for p in c.pins)
        want = _pin_rows(boxes_sorted, attached, _uses_function(project), _uses_termination(project), _uses_contact(project), _uses_direction(project), None, faces)  # fmt: skip
        if amps:
            pins = [p for c in boxes_sorted for p in c.pins]
            want = [[*row, p.current_a] for row, p in zip(want, pins, strict=True)]
        _compare_rows(r, "out_box_pinouts", "The box connector pinouts", bp, [*_pinout_header(project, faces is not None), *(["Current (A)"] if amps else [])],
                      want, (0, 4), "box_pinouts")  # fmt: skip
    _system_workbook(r, project, files)
    _connections(r, project, files)
    ex = files.get("system/export.json")
    if ex is not None:
        try:
            doc = json.loads(ex)
            same = (
                doc["model_hash"] == model_hash(project)
                and len(doc["units"]) == len(project.units)
                and len(doc["interfaces"]) == len(project.interfaces)
                and ("links" in doc) == bool(project.links)
                and sum(len(h["wires"]) for h in doc["harnesses"]) == len(wires)
                and not missing_units(doc)  # a file from before 1.13 has no field_units: no demand
                # 2 since 4.0.0 (D-251, L4): each harness as saved, without the older name of
                # `version` that version 1 carried beside it in 3.0.x
                and doc["format_version"] == _JSON_VERSION
                and {h["id"]: h for h in doc["harnesses"]}
                == {h.id: _saved_order(h) for h in project.harnesses.values()}
                and all(
                    {o["id"]: o for o in doc[key]}
                    == {o.id: o.model_dump(mode="json") for o in objs}
                    for key, objs in (
                        ("units", project.units.values()),
                        ("interface_types", project.interface_types.values()),
                        ("interfaces", project.interfaces.values()),
                        ("box_connectors", project.connectors.values()),
                        ("parts", project.parts.values()),
                        *((("links", project.links.values()),) if project.links else ()),
                    )
                )
            )
        except ValueError, KeyError, TypeError:
            same = False
        if not same:
            r.error("out_json", "The JSON export does not match the design.", "export.json")
    for name, ids, what in (
        ("block_diagram", sorted(project.units), "unit"),
        ("harness_overview", sorted(project.harnesses), "harness"),
    ):
        svg = files.get(f"system/{name}.svg")
        if svg is not None:
            text = _svg_text(svg)
            words = set(text.split())
            missing = [i for i in ids if i not in words and name == "block_diagram"]
            if missing:
                r.error(
                    "out_diagram",
                    f"The {name.replace('_', ' ')} is missing {what} {missing[0]}.",
                    name,
                )
            if name == "block_diagram":  # a connection between two devices is drawn with its ID
                unseen = [i for i in _drawn_links(project) if i not in words]
                if unseen:
                    r.error("out_diagram", f"The block diagram does not show connection {unseen[0]}.", name)  # fmt: skip
    fd = _table(files, "system/drc_findings.csv")
    if fd:
        if found is None:
            found = [*checks.find(project), *drc.run(project)]
        want_rows = [
            [f.id, f.rule, f.severity, f.object_id or "", f.title, f.waived_mark,
             f.waiver.justification if f.waiver else "", " ".join(f.sources)]
            for f in found
        ]  # fmt: skip
        if fd[0] != _FINDING_HEADER or len(fd) - 1 != len(found):
            r.error(
                "out_drc", "The DRC findings table does not list every finding.", "drc_findings"
            )
        elif Counter(map(tuple, fd[1:])) != Counter(map(tuple, want_rows)):
            r.error(
                "out_drc",
                "The DRC findings table has a finding whose text, severity or waiver differs "
                "from the design.",
                "drc_findings",
            )
    cl = _table(files, "system/changelog.csv")
    if cl and sorted(row[0] for row in cl[1:]) != sorted(project.changelog):
        r.error(
            "out_changelog",
            "The change log table does not list exactly the change log entries.",
            "changelog",
        )
    rr = files.get("system/version_report.md")
    if rr is not None:
        words = set(rr.decode().replace("`", " ").replace("(", " ").split())
        for hid in sorted({b.harness_id for b in project.baselines.values()}):
            if hid not in words:
                r.error("out_changelog", f"The version report does not mention {hid}.", hid)
    md = files.get("system/drc_report.md")
    if md is not None and "Waived:" not in md.decode():
        r.error("out_drc", "The DRC report is incomplete.", "drc_report")


# ---- row-by-row comparison of the tables with the design --------------------------------------
# Every cell of every table is derived here from the project (the wording of the cells is the
# documented format in docs/OUTPUTS.md), then compared with what was written.

Cell = str | float | None  # a float (or None, meaning "no value") is compared as a number


def _cell_ok(got: str, want: Cell) -> bool:
    return got == want if isinstance(want, str) else _same_number(got, want)


def _compare_rows(
    r: VerifyReport,
    code: str,
    what: str,
    got: list[list[str]],
    header: list[str],
    want: list[list[Cell]],
    keycols: tuple[int, ...],
    obj: str,
) -> None:
    """Report the first differences between a written table and the rows the design requires:
    wrong column headings, missing, extra or repeated rows, and cells with the wrong content."""
    if got[0] != header:
        r.error(code, f"{what} has the wrong column headings.", obj)
        return
    expected = {tuple(str(row[i]) for i in keycols): row for row in want}
    seen: set[tuple[str, ...]] = set()
    problems: list[str] = []
    for row in got[1:]:
        if len(row) != len(header):
            problems.append("a row has the wrong number of cells")
            continue
        key = tuple(row[i] for i in keycols)
        name = "/".join(k for k in key if k) or "(empty key)"
        exp = expected.get(key)
        if exp is None:
            problems.append(f"{name} is not in the design")
        elif key in seen:
            problems.append(f"{name} appears twice")
        else:
            seen.add(key)
            cols = [
                header[i]
                for i, (g, e) in enumerate(zip(row, exp, strict=True))
                if not _cell_ok(g, e)
            ]
            if cols:
                problems.append(f"{name} ({', '.join(cols)})")
    problems += [
        f"{'/'.join(k for k in key if k)} is missing" for key in sorted(set(expected) - seen)
    ]
    if problems:
        more = f" and {len(problems) - 3} more" if len(problems) > 3 else ""
        r.error(code, f"{what} differs from the design: {'; '.join(problems[:3])}{more}.", obj)


_STRIP_HEADER = ["Strip A (mm)", "Strip B (mm)"]
_PINOUT_HEADER = [
    "Connector", "Role", "Mates with", "Part", "Pin", "Signal", "Interface", "Wires", "Spare",
]  # fmt: skip


_PIN_ROW = "Pin row"  # the last column while a connector of the table has a row layout


def _pinout_header(project: Project, pin_row: bool = False) -> list[str]:
    return [
        *_PINOUT_HEADER,
        *(["Function"] if _uses_function(project) else []),
        *(["Termination"] if _uses_termination(project) else []),
        *(["Contact"] if _uses_contact(project) else []),
        *(["Direction"] if _uses_direction(project) else []),
        *([_PIN_ROW] if pin_row else []),
    ]


def _faces(project: Project, connectors: list[Connector]) -> dict[str, dict[str, int]] | None:
    """connector -> (pin -> its row) for the connectors of a pinout table that have a row layout;
    None when none of them has one (the table then has no Pin row column)."""
    found = {c.id: face_rows(project, c) for c in connectors}
    if all(rows is None for rows in found.values()):
        return None
    return {cid: row_numbers(rows) for cid, rows in found.items() if rows is not None}


def _all_pins(project: Project) -> list[Pin]:
    return [p for c in project.connectors.values() for p in c.pins] + [
        p for h in project.harnesses.values() for c in h.connectors for p in c.pins
    ]


def _uses_function(project: Project) -> bool:
    return any(p.function for p in _all_pins(project))


def _uses_termination(project: Project) -> bool:
    return any(p.termination != "unspecified" for p in _all_pins(project))


def _uses_contact(project: Project) -> bool:
    return any(p.contact_part for p in _all_pins(project))


def _uses_direction(project: Project) -> bool:
    return any(p.direction for p in _all_pins(project))


_DIRECTION_TEXT = {"": "", "in": "in", "out": "out", "bidir": "bidirectional"}


def _pin_rows(
    connectors: list[Connector],
    attached: dict[tuple[str, str], list[str]],
    function: bool = False,
    termination: bool = False,
    contact: bool = False,
    direction: bool = False,
    carried: dict[tuple[str, str], tuple[str, str]] | None = None,
    faces: dict[str, dict[str, int]] | None = None,
) -> list[list[Cell]]:
    rows: list[list[Cell]] = []
    for c in connectors:
        face = (faces or {}).get(c.id, {})
        for p in c.pins:
            wires = sorted(attached.get((c.id, p.id), []))
            sig, itf = (carried or {}).get((c.id, p.id), ("", ""))
            loose = _open(c)
            rows.append([
                c.id, c.role, _OPEN_END if loose else (c.mates_with or ""),
                c.part_id + _OPEN_PART_TAG if loose else c.part_id, p.id, p.signal or sig,
                p.interface_id or itf, ";".join(wires),
                "no" if wires or p.interface_id or p.signal else "yes",
                *([p.function or ""] if function else []),
                *([p.termination] if termination else []),
                *([p.contact_part or ""] if contact else []),
                *([_DIRECTION_TEXT[p.direction]] if direction else []),
                *([str(face[p.id]) if p.id in face else ""] if faces is not None else []),
            ])  # fmt: skip
    return rows


def _harness_carried(h: Harness) -> dict[tuple[str, str], tuple[str, str]]:
    """(connector, pin) -> the signals and the interfaces of the wires that end there (sorted,
    different, non-empty values joined with `;`): what a cable pin without a signal of its own shows."""
    signals: dict[tuple[str, str], set[str]] = defaultdict(set)
    interfaces: dict[tuple[str, str], set[str]] = defaultdict(set)
    for w in h.wires:
        for end in ((w.from_connector, w.from_pin), (w.to_connector, w.to_pin)):
            if w.signal:
                signals[end].add(w.signal)
            if w.interface_id:
                interfaces[end].add(w.interface_id)
    return {
        end: (";".join(sorted(signals.get(end, ()))), ";".join(sorted(interfaces.get(end, ()))))
        for end in set(signals) | set(interfaces)
    }


def _harness_attached(h: Harness) -> dict[tuple[str, str], list[str]]:
    attached: dict[tuple[str, str], list[str]] = defaultdict(list)
    for w in h.wires:
        attached[(w.from_connector, w.from_pin)].append(w.id)
        attached[(w.to_connector, w.to_pin)].append(w.id)
    return attached


_BOM_HEADER = [
    "Part", "Category", "Manufacturer", "Part number", "Description", "Approval",
    "Quantity", "Unit", "Wires without length", "Used in",
]  # fmt: skip


def _bom_rows(project: Project, harnesses: list[Harness]) -> list[list[Cell]]:
    """One line per part and unit. Connector parts, the contact part of each pin in use (one per
    pin) and accessory parts without a length count `ea` (an accessory by its quantity); wire parts
    and accessory parts with a length add up metres (length_mm x quantity / 1000)."""
    counts: Counter[str] = Counter()
    metres: dict[str, float] = defaultdict(float)
    unknown: Counter[str] = Counter()
    used: dict[str, set[str]] = defaultdict(set)
    wire_parts: set[str] = set()
    acc_parts: set[str] = set()
    for h in harnesses:
        pins_used: set[tuple[str, str]] = set()
        for w in h.wires:
            pins_used |= {(w.from_connector, w.from_pin), (w.to_connector, w.to_pin)}
        for c in h.connectors:
            pid = _OPEN_BOM_PART if _open(c) else c.part_id  # the ends, not the placeholder part
            counts[pid] += 1
            used[pid].add(h.id)
            for p in c.pins:
                if p.contact_part and (c.id, p.id) in pins_used:
                    counts[p.contact_part] += 1
                    used[p.contact_part].add(h.id)
        for w in h.wires:
            pid = w.part_id or "(no part)"
            wire_parts.add(pid)
            used[pid].add(h.id)
            length = _length_of(h, w, _end_depths(project, h))
            if length is None:
                unknown[pid] += 1
            else:
                wire_part = project.parts.get(pid)
                metres[pid] += length / (wire_part.conductors if wire_part else 1)
        for a in h.accessories:
            if a.part_id:
                used[a.part_id].add(h.id)
                if a.length_mm is None:
                    counts[a.part_id] += a.quantity
                else:
                    acc_parts.add(a.part_id)
                    metres[a.part_id] += a.length_mm * a.quantity / 1000
    lines = sorted({*((p, "ea") for p in counts), *((p, "m") for p in wire_parts | acc_parts)})
    rows: list[list[Cell]] = []
    for pid, unit in lines:
        if pid == _OPEN_BOM_PART and unit == "ea":
            rows.append([pid, "connector", "", "", _OPEN_BOM_TEXT, _TO_FILL, str(counts[pid]), unit, "", ";".join(sorted(used[pid]))])  # fmt: skip
            continue
        part = project.parts.get(pid)
        approval = (
            "missing from parts list"
            if part is None
            else part.approval + (" (example data)" if part.unverified else "")
        )
        rows.append([
            pid, part.category if part else "unknown", (part.manufacturer or "") if part else "",
            (part.part_number or "") if part else "", (part.description or "") if part else "",
            approval, metres[pid] if unit == "m" else str(counts[pid]), unit,
            str(unknown[pid]) if unit == "m" and pid in wire_parts else "",
            ";".join(sorted(used[pid])),
        ])  # fmt: skip
    return rows


_ACCESSORY_HEADER = [
    "Accessory", "Kind", "Part", "Target", "Position", "Length (mm)", "Quantity", "Note",
]  # fmt: skip


def _accessory_rows(h: Harness) -> list[list[Cell]]:
    return [
        [a.id, a.kind, a.part_id or "", a.target or "", a.position or "", a.length_mm,
         str(a.quantity), a.note]
        for a in h.accessories
    ]  # fmt: skip


def _limit(project: Project, key: str, unit: str) -> str:
    cfg = project.config.get("generation")
    v = cfg.values.get(key) if cfg else None
    return (
        f"{v:g} {unit}"
        if isinstance(v, int | float) and not isinstance(v, bool)
        else "TBD (placeholder)"
    )


_TEST_HEADER = ["Test", "Type", "From", "To", "Expected", "Limit", "Test voltage", "Wire"]


def _test_rows(project: Project, h: Harness) -> list[list[Cell]]:
    cont = _limit(project, "test_continuity_max_ohm", "ohm max")
    iso = _limit(project, "test_isolation_min_mohm", "Mohm min")
    volts = _limit(project, "test_isolation_voltage_v", "V")
    wires = sorted(h.wires, key=lambda x: x.id)
    ends = _open_ends(h)
    splices = _splice_set(h)
    spliced: dict[str, tuple[frozenset[tuple[str, str]], frozenset[str]]] = {}
    if splices:  # a net through a splice: tests per pair of its ends, and of the net (format 3)
        for pins, ids in _nets(h):
            if any(c in splices for c, _p in pins):
                spliced.update(dict.fromkeys(ids, (pins, ids)))
    first = {ids: min(ids) for _pins, ids in spliced.values()}
    rows: list[list[Cell]] = []
    for w in wires:
        if w.id in spliced:
            pins, ids = spliced[w.id]
            if first[ids] != w.id:
                continue
            outer = sorted((p for p in pins if p[0] not in splices), key=_pin_nat)
            via = " via " + ", ".join(sorted({c for c, _p in pins if c in splices}, key=_nat))
            for k, x in enumerate(outer):
                for y in outer[k + 1 :]:
                    expect = _OPEN_TEST if {x[0], y[0]} & ends else "continuous"
                    rows.append(["", "continuity", _test_end(ends, *x), _test_end(ends, *y) + via, expect, cont, "", ";".join(_shortest(h, ids, x, y))])  # fmt: skip
            continue
        a, b = _test_end(ends, w.from_connector, w.from_pin), _test_end(ends, w.to_connector, w.to_pin)  # fmt: skip
        open_wire = w.from_connector in ends or w.to_connector in ends
        rows.append(["", "continuity", a, b, _OPEN_TEST if open_wire else "continuous", cont, "", w.id])  # fmt: skip
    for w in wires:
        if w.id in spliced:
            pins, ids = spliced[w.id]
            if first[ids] != w.id:
                continue
            shown = sorted((p for p in pins if p[0] not in splices), key=_pin_nat) or sorted(pins, key=_pin_nat)  # fmt: skip
            expect = _OPEN_TEST if {c for c, _p in shown} & ends else "isolated"
            rows.append(["", "isolation", " + ".join(_test_end(ends, *p) for p in shown), _SPLICE_ISOLATION, expect, iso, volts, ";".join(sorted(ids))])  # fmt: skip
            continue
        a = _test_end(ends, w.from_connector, w.from_pin)
        rows.append(["", "isolation", a, "all other wires and shields", _OPEN_TEST if w.from_connector in ends else "isolated", iso, volts, w.id])  # fmt: skip
    for s in sorted(h.shields, key=lambda x: x.id):
        rows.append(["", "isolation", f"shield {s.id}", "all wires", "isolated", iso, volts, ";".join(sorted(s.wire_ids))])  # fmt: skip
    for n, row in enumerate(rows, start=1):
        row[0] = f"T{n:03d}"
    marks = wire_marks(project, h)  # 1.13: a last column only when a test is about such a wire
    cells = [tests_cell(marks, str(row[7])) for row in rows]
    if any(cells):
        for row, cell in zip(rows, cells, strict=True):
            row.append(cell)
    return rows


def _test_end(ends: set[str], cid: str, pin: str) -> str:
    """A pin as the test list names it; a pin of a loose end says so."""
    return f"{cid}.{pin} ({_OPEN_END})" if cid in ends else f"{cid}.{pin}"


def _test_header(rows: list[list[Cell]]) -> list[str]:
    return [*_TEST_HEADER, *(["Deviations"] if rows and len(rows[0]) > 8 else [])]


_LABEL_HEADER = ["Label", "Kind", "Text", "Quantity"]


def _label_rows(project: Project, h: Harness) -> list[list[Cell]]:
    """The rows of the labels table by the label format in force (D-198)."""
    fmt = _label_format(project)
    rows: list[list[Cell]] = [[h.id, "harness", h.label, "1"]] if h.label else []
    for c in h.connectors:
        if _splice(c):
            continue  # no label for a splice
        rows.append([c.id, "connector", _connector_label_text(project, h, c, fmt), "1"])
    for w in h.wires:
        text_a, text_b = _wire_label_texts(project, h, w, fmt)
        rows.append([f"{w.id}-A", "wire", text_a, "1"])
        rows.append([f"{w.id}-B", "wire", text_b, "1"])
    return rows


def _missing_mass_data(project: Project, h: Harness) -> str:
    """The text of the "Missing data" column: what is needed to complete the mass."""
    missing: set[str] = set()
    for c in h.connectors:
        if _splice(c):
            continue
        if _open(c):  # no connector chosen: no mass, whatever the placeholder part says
            missing.add(f"mass of open end {c.id} (no connector chosen yet)")
            continue
        part = project.parts.get(c.part_id)
        if part is None or part.mass_g is None:
            missing.add(f"mass of connector part {c.part_id}")
    for w in h.wires:
        part = project.parts.get(w.part_id) if w.part_id else None
        if part is None or part.mass_per_m_g is None:
            missing.add(f"mass per metre of wire part {w.part_id or '(none)'}")
        elif _length_of(h, w, _end_depths(project, h)) is None:
            missing.add(f"length of wire {w.id}")
    return "; ".join(sorted(missing))


def _mating_rows(project: Project) -> list[list[Cell]]:
    mated: dict[str, list[tuple[str, Connector]]] = defaultdict(list)
    for h in project.harnesses.values():
        for c in h.connectors:
            if c.mates_with:
                mated[c.mates_with].append((h.id, c))
    rows: list[list[Cell]] = []
    for b in project.connectors.values():
        pairs = mated.get(b.id, [])
        if not pairs:
            rows.append([b.id, b.unit_id or "", b.part_id, b.gender, "", "", "", ""])
        for hid, c in pairs:
            rows.append([b.id, b.unit_id or "", b.part_id, b.gender, c.id, c.part_id, c.gender, hid])  # fmt: skip
    return rows


def _trace_rows(project: Project, given_types: dict[str, str]) -> list[list[Cell]]:
    """The rows of the traceability matrix. A connection's Type cannot be worked out here without
    repeating the builder's grouping, so what is written is checked to be possible (every ID is an
    interface type that holds the signals of a pair of the connection, and the cell is empty only
    when no type does) and then taken as it stands (`given_types`: connection -> written cell)."""
    carried: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for h in project.harnesses.values():
        for w in h.wires:
            if w.interface_id:
                carried[w.interface_id].append((h.id, w.id))
    kind: list[Cell] = ["interface"] if project.links else []
    req = _uses_requirements(project)
    rows: list[list[Cell]] = []
    for i in project.interfaces.values():
        ends = [f"{e.unit_id}/{e.connector_id or '-'}" for e in i.endpoints]
        wires = sorted(w for _h, w in carried.get(i.id, []))
        rows.append([
            i.id, i.name, i.type_id, ends[0] if ends else "", ends[1] if len(ends) > 1 else "",
            ";".join(sorted({hid for hid, _w in carried.get(i.id, [])})), ";".join(wires),
            "yes" if wires else "no", *([i.requirement_id or ""] if req else []), *kind,
        ])  # fmt: skip
    for link in project.links.values():
        possible = {t for pair in _pair_types(project, link).values() for t in pair}
        cell = given_types.get(link.id, "")
        ids = cell.split(";") if cell else []
        sound = set(ids) <= possible and bool(ids) == bool(possible) and ids == sorted(set(ids))
        wires = _link_wires(project, link)
        h_id = link.harness_id if link.harness_id in project.harnesses else ""
        rows.append([
            link.id, link.name or f"{link.a_connector} - {link.b_connector}",
            cell if sound else "?",
            f"{_device(project, link.a_connector) or '-'}/{link.a_connector}",
            f"{_device(project, link.b_connector) or '-'}/{link.b_connector}", h_id,
            ";".join(wires), "yes" if wires else "no", *([""] if req else []), "connection",
        ])  # fmt: skip
    return rows


# ---- connections (W2): the connection list, its workbook, the links in other files -----------

_CONN_HEADER = [
    "Connection", "Name", "From device", "From connector", "From pin", "From signal", "From role",
    "To device", "To connector", "To pin", "To signal", "To role", "Interface", "Harness", "Note",
]  # fmt: skip
_CONN_SUMMARY_HEADER = [
    "Connection", "Name", "From device", "From connector", "To device", "To connector", "Pairs",
    "Carries", "Harness", "Note",
]  # fmt: skip
_CONN_SHEETS = ["Connections", "Summary", "About"]


def _device(project: Project, connector_id: str) -> str:
    c = project.connectors.get(connector_id)
    return (c.unit_id or "") if c is not None else ""


def _pin_role(project: Project, c: Connector, pin: Pin) -> str:
    """What a pin is for: the role a person gave it, else "return" for RTN, "ground" for GND, the
    category of the interface type its signal belongs to ("power", "ground"), else "signal"; ""
    for a pin without a signal. Worked out here from the pin and the interface types."""
    if pin.role:
        return pin.role
    if not pin.signal:
        return ""
    name = pin.signal.strip().upper()
    if name in ("RTN", "GND"):
        return "return" if name == "RTN" else "ground"
    iface = project.interfaces.get(pin.interface_id or "")
    if iface is not None and iface.type_id in project.interface_types:
        types = [project.interface_types[iface.type_id]]
    else:
        types = [
            t
            for t in project.interface_types.values()
            if any(s.name == pin.signal for s in t.signals)  # fmt: skip
        ]
        if c.carries:
            types = [t for t in types if t.id in c.carries] or types
    meanings = {
        (s.direction, t.category)
        for t in types
        for s in [next((x for x in t.signals if x.name == pin.signal), None)]
        if s is not None
    }
    if len(meanings) == 1:
        category = next(iter(meanings))[1]
        if category in ("power", "ground"):
            return category
    return "signal"


def _pair_types(project: Project, link: Link) -> dict[tuple[str, str], list[str]]:
    """(pin, pin) -> the interface types whose signals include both signals of the pair."""
    a, b = project.connectors.get(link.a_connector), project.connectors.get(link.b_connector)
    out: dict[tuple[str, str], list[str]] = {}
    for pair in link.pairs:
        pa = next((p for p in a.pins if p.id == pair.a_pin), None) if a else None
        pb = next((p for p in b.pins if p.id == pair.b_pin), None) if b else None
        fits: list[str] = []
        if pa is not None and pb is not None and pa.signal and pb.signal:
            fits = sorted(
                t.id
                for t in project.interface_types.values()
                if {pa.signal, pb.signal} <= {s.name for s in t.signals}
            )
        out[(pair.a_pin, pair.b_pin)] = fits
    return out


def _link_wires(project: Project, link: Link) -> list[str]:
    """The wires of the link's harness that run between the two cable connectors plugged into
    the link's device connectors."""
    h = project.harnesses.get(link.harness_id or "")
    if h is None:
        return []
    plug: dict[str, str | None] = {link.a_connector: None, link.b_connector: None}
    for c in h.connectors:
        if c.mates_with in plug:
            plug[c.mates_with] = c.id
    ends = set(plug.values())
    if None in ends or len(ends) != 2:
        return []
    return sorted(w.id for w in h.wires if {w.from_connector, w.to_connector} == ends)


def _drawn_links(project: Project) -> list[str]:
    """The connections the block diagram must show: those between two different devices."""
    out = []
    for link in sorted(project.links):
        a = _device(project, project.links[link].a_connector)
        b = _device(project, project.links[link].b_connector)
        if a and b and a != b and a in project.units and b in project.units:
            out.append(link)
    return out


def _connection_rows(project: Project, given: dict[tuple[str, str, str], str]) -> list[list[Cell]]:
    """The rows the connection list must have. The Interface cell is checked to be possible and
    then taken as written (see `_trace_rows`)."""
    rows: list[list[Cell]] = []
    for link in project.links.values():
        a, b = project.connectors.get(link.a_connector), project.connectors.get(link.b_connector)
        fits = _pair_types(project, link)
        head: list[Cell] = [link.id, link.name, _device(project, link.a_connector), link.a_connector]  # fmt: skip
        mid: list[Cell] = [_device(project, link.b_connector), link.b_connector]
        tail: list[Cell] = [link.harness_id or "", link.note]
        if not link.pairs:
            rows.append([*head, "", "", "", *mid, "", "", "", "", *tail])
        for pair in link.pairs:
            pa = next((p for p in a.pins if p.id == pair.a_pin), None) if a else None
            pb = next((p for p in b.pins if p.id == pair.b_pin), None) if b else None
            names = {project.interface_types[t].name for t in fits[(pair.a_pin, pair.b_pin)]}
            cell = given.get((link.id, pair.a_pin, pair.b_pin), "")
            parts = cell.split(" or ") if cell else []
            sound = bool(parts) == bool(names) and set(parts) <= names
            rows.append([
                *head, pair.a_pin, (pa.signal or "") if pa else "",
                _pin_role(project, a, pa) if a and pa else "",
                *mid, pair.b_pin, (pb.signal or "") if pb else "",
                _pin_role(project, b, pb) if b and pb else "", cell if sound else "?", *tail,
            ])  # fmt: skip
    return rows


def _summary_rows(project: Project, carries: dict[str, str]) -> list[list[Cell]]:
    """One line for each link. What it carries is taken as written once its counts add up: the
    wires of all the groups must equal the pairs whose pins exist."""
    rows: list[list[Cell]] = []
    for link in project.links.values():
        a, b = project.connectors.get(link.a_connector), project.connectors.get(link.b_connector)
        pins_ok = sum(
            1
            for p in link.pairs
            if a
            and b
            and any(x.id == p.a_pin for x in a.pins)
            and any(x.id == p.b_pin for x in b.pins)  # fmt: skip
        )
        cell = carries.get(link.id, "")
        counts = [
            int(m.group(1))
            for part in cell.split("; ")
            if (m := re.search(r", (\d+) wires?$", part))  # fmt: skip
        ]
        rows.append([
            link.id, link.name, _device(project, link.a_connector), link.a_connector,
            _device(project, link.b_connector), link.b_connector, str(len(link.pairs)),
            cell if sum(counts) == pins_ok else "?", link.harness_id or "", link.note,
        ])  # fmt: skip
    return rows


def _connections(r: VerifyReport, project: Project, files: dict[str, bytes]) -> None:
    """The connection list and its workbook against the links of the project: every pair of pins
    once with its devices, connectors, signals and roles; one summary line for each link; the
    workbook sheets equal to the CSV rows."""
    csv_rows = _table(files, "system/connections.csv")
    if csv_rows:
        if [row[0] for row in csv_rows[1:]] != sorted(row[0] for row in csv_rows[1:]):
            r.error("out_connections", "The connection list is not in the order of the connection IDs.", "connections")  # fmt: skip
        given: dict[tuple[str, str, str], str] = {}
        for row in csv_rows[1:]:
            if len(row) == len(_CONN_HEADER):
                given[(row[0], row[4], row[9])] = row[12]
        want = _connection_rows(project, given)
        _compare_rows(r, "out_connections", "The connection list", csv_rows, _CONN_HEADER,
                      want, (0, 4, 9), "connections")  # fmt: skip
    x = files.get("system/connections.xlsx")
    if x is None:
        return
    sheets = _xlsx_values(x)
    if list(sheets) != _CONN_SHEETS:
        r.error("out_connections", f"The connection workbook does not have the sheets {', '.join(_CONN_SHEETS)}.", "connections.xlsx")  # fmt: skip
        return
    if csv_rows and sheets["Connections"] != csv_rows:
        r.error("out_connections", "The 'Connections' sheet of the workbook differs from connections.csv.", "connections.xlsx")  # fmt: skip
    summary = sheets["Summary"]
    carries = {row[0]: row[7] for row in summary[1:] if len(row) == len(_CONN_SUMMARY_HEADER)}
    _compare_rows(r, "out_connections", "The 'Summary' sheet of the connection workbook", summary,
                  _CONN_SUMMARY_HEADER, _summary_rows(project, carries), (0,), "connections.xlsx")  # fmt: skip


def _harness_tables(r: VerifyReport, project: Project, h: Harness, files: dict[str, bytes]) -> None:
    """Pinouts, BOM, tests and labels of one harness, cell by cell."""
    base = f"harnesses/{h.id}"
    po = _table(files, f"{base}/pinouts.csv")
    if po:
        conns = sorted(h.connectors, key=lambda c: c.id)
        faces = _faces(project, conns)
        _compare_rows(r, "out_pinout", f"The pinout table of {h.id}", po, _pinout_header(project, faces is not None),
                      _pin_rows(conns, _harness_attached(h), _uses_function(project), _uses_termination(project), _uses_contact(project), _uses_direction(project), _harness_carried(h), faces), (0, 4), h.id)  # fmt: skip
    bm = _table(files, f"{base}/bom.csv")
    if bm:
        _compare_rows(r, "out_bom", f"The BOM of {h.id}", bm, _BOM_HEADER,
                      _bom_rows(project, [h]), (0, 7), h.id)  # fmt: skip
    ac = _table(files, f"{base}/accessories.csv")
    if ac:
        if [row[0] for row in ac[1:]] != sorted(a.id for a in h.accessories):
            r.error("out_accessories", f"The accessories of {h.id} are not in ID order.", h.id)
        _compare_rows(r, "out_accessories", f"The accessories of {h.id}", ac, _ACCESSORY_HEADER,
                      _accessory_rows(h), (0,), h.id)  # fmt: skip
    ts = _table(files, f"{base}/tests.csv")
    if ts:
        want = _test_rows(project, h)
        _compare_rows(r, "out_tests", f"The test list of {h.id}", ts, _test_header(want),
                      want, (0,), h.id)  # fmt: skip
    lb = _table(files, f"{base}/labels.csv")
    if lb:
        _compare_rows(r, "out_labels", f"The labels of {h.id}", lb, _LABEL_HEADER,
                      _label_rows(project, h), (0,), h.id)  # fmt: skip
    yml = files.get(f"{base}/wireviz.yaml")
    if yml is not None:
        _yaml_values(r, h, yml.decode(), _end_depths(project, h))
    x = files.get(f"{base}/{h.id}.xlsx")
    if x is not None:
        sheets = _xlsx_sheets(x)
        for name, rel in (
            ("Pinouts", "pinouts.csv"), ("BOM", "bom.csv"), ("Mass and length", "mass_length.csv"),
            ("Tests", "tests.csv"), ("Labels", "labels.csv"), ("Accessories", "accessories.csv"),
        ):  # fmt: skip
            table = _table(files, f"{base}/{rel}")
            if table and sheets.get(name) != table:
                r.error("out_xlsx", f"The '{name}' sheet of the workbook of {h.id} differs from {rel}.", h.id)  # fmt: skip
        if ("Accessories" in sheets) != bool(h.accessories):
            r.error("out_xlsx", f"The workbook of {h.id} has an Accessories sheet only when the harness has accessories.", h.id)  # fmt: skip


def _has_drawings(files: dict[str, bytes]) -> bool:
    """True when the set was written with the harness drawings (decision D-169 makes them optional;
    a set either has the drawings of every harness or of none)."""
    return any(re.fullmatch(r"harnesses/[^/]+/drawing_A3_s\d+\.svg", k) for k in files)


# ---- the build workbook (decision D-169) --------------------------------------------------------

_PRODUCTION = "Production"
_BUILD_SHEETS = [
    "Start here", "Cut list", _PRODUCTION, "Connectors", "Parts", "Accessories", "Labels", "Tests",
    _REVIEW, "About",
]  # fmt: skip
_BUILD_CUT_HEADER = [
    "Cut (x)", "Wire", "Colour", "AWG", "Part", "Length (m), rear to rear", "Strip A (mm)",
    "Strip B (mm)", "From", "To", "Signal or label", "Shield group", "Note",
]  # fmt: skip
_BUILD_PRODUCTION_HEADER = [*_PRODUCTION_HEADER, "Done (x)"]
_BUILD_LENGTHS = "Lengths"  # the row of *Start here* that says what the lengths are measured from
_BUILD_CONNECTOR_HEADER = [
    "Pin", "Signal", "Function", "Wire", "Colour", "AWG", "Goes to", "Termination", "Contact size",
    "Contact", "Tool", "Terminated (x)", "Inserted (x)", "Checked (x)",
]  # fmt: skip
_BUILD_NO_ACCESSORIES = "No accessories entered."
_BUILD_HARNESS_TARGET = "(harness)"
_BUILD_TEST_TAIL = ["Measured", "Result", "Initials", "Date"]
_TO_FILL = "to fill in"


def _xlsx_values(data: bytes) -> dict[str, list[list[str]]]:
    """Every sheet of a workbook as rows of text, read with the spreadsheet library (the build
    workbook holds numbers and styles, which the plain reader of `_xlsx_sheets` does not see):
    numbers are written with `repr`, an empty cell is ''."""
    from .xlsx_env import load_workbook

    out: dict[str, list[list[str]]] = {}
    wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    for ws in wb.worksheets:
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append(
                ["" if v is None else repr(v) if isinstance(v, float) else str(v) for v in row]
            )
        out[ws.title] = rows
    wb.close()
    return out


def _cut_key(h: Harness, w: Wire, depths: Depths) -> tuple[int, int, str, int, float, str]:
    """The order of the cut list: thick before thin, then colour, then length; unknown last."""
    length = _length_of(h, w, depths)
    return (
        0 if w.gauge_awg is not None else 1,
        w.gauge_awg if w.gauge_awg is not None else 0,
        (w.colour or "~").lower(),
        0 if length is not None else 1,
        length if length is not None else 0.0,
        w.id,
    )


def _build_expected_checks(project: Project, h: Harness) -> dict[str, int]:
    """The open counts of the *Start here* sheet, worked out from the model alone: the number of
    the open items of each check (`verify_review.expected_items`, which the Review sheet names)."""
    return {label: len(items) for label, items in expected_items(project, h).items()}


def _build_workbook(
    r: VerifyReport,
    project: Project,
    h: Harness,
    files: dict[str, bytes],
    found: list[Finding] | None = None,
) -> None:
    """The build workbook of one harness against the design: the sheets, the cut list (every wire
    once, in cut order, with its values), the pins of every connector, the parts, labels and tests
    (the same rows as the CSV tables, plus empty columns to fill in) and the counts of *Start here*."""
    rel = f"harnesses/{h.id}/{h.id}_build.xlsx"
    data = files.get(rel)
    if data is None:
        r.error("out_missing", f"{rel} was not generated.", h.id)
        return
    what = f"The build workbook of {h.id}"
    sheets = _xlsx_values(data)
    wanted = list(_BUILD_SHEETS)
    branching = bool(h.branch_points)
    if branching:  # 2.3.0: only a harness with a branch point has the routing
        wanted.insert(wanted.index("Cut list") + 1, _ROUTING)
    if any(rec.harness_id == h.id for rec in project.asbuilt.values()):
        wanted.insert(wanted.index(_REVIEW), "As-built")  # S9: only for a harness with records
    if (_ROUTING in sheets) != branching:
        if branching:
            r.error("out_routing", f"{what} has no {_ROUTING} sheet, but {h.id} has a branch point.", h.id)  # fmt: skip
        else:
            r.error("out_routing", f"{what} has a {_ROUTING} sheet, but {h.id} has no branch point.", h.id)  # fmt: skip
        return
    if list(sheets)[-2:] != [_REVIEW, "About"]:  # 4.3.0: the reviewer's sheet, before About
        r.error("out_build", f"{what} has no {_REVIEW} sheet before About.", h.id)
        return
    if list(sheets) != wanted:
        r.error("out_build", f"{what} does not have the sheets {', '.join(wanted)}.", h.id)
        return
    listed = any(row[:1] == [_ROUTING] for row in sheets["Start here"])
    if listed != branching:
        r.error("out_routing", f"{what} (Start here) lists the {_ROUTING} sheet wrongly.", h.id)
    lines = _length_lines(project, h)
    if branching:
        _build_routing(r, project, h, what, sheets[_ROUTING], lines)
    if "As-built" in sheets:
        _build_asbuilt(r, project, h, what, sheets["As-built"])
    _build_cut(r, h, what, sheets["Cut list"], lines, _end_depths(project, h))
    _build_production(r, project, h, what, sheets[_PRODUCTION], lines)
    _build_connectors(r, project, h, what, sheets["Connectors"])
    parts = sheets["Parts"]
    _compare_rows(r, "out_build", f"{what} (Parts)", parts, _BOM_HEADER,
                  _bom_rows(project, [h]), (0, 7), h.id)  # fmt: skip
    _build_accessories(r, h, what, sheets["Accessories"])
    labels = sheets["Labels"]
    if labels and labels[0] == ["Done (x)", *_LABEL_HEADER]:
        _compare_rows(r, "out_build", f"{what} (Labels)", [row[1:] for row in labels], _LABEL_HEADER,
                      _label_rows(project, h), (0,), h.id)  # fmt: skip
        if any(row[0] for row in labels[1:]):
            r.error("out_build", f"{what} has ticks in the Labels sheet before anything was done.", h.id)  # fmt: skip
    else:
        r.error("out_build", f"{what} (Labels) has the wrong column headings.", h.id)
    _build_tests(r, project, h, what, sheets["Tests"])
    _build_start(r, project, h, what, sheets["Start here"], lines)
    if found is None:
        found = [*checks.find(project), *drc.run(project)]
    _build_review(r, project, h, what, sheets[_REVIEW], sheets["About"], found)


def _trimmed(row: list[str]) -> list[str]:
    """A row without its empty cells at the end."""
    return row[: max((n + 1 for n, cell in enumerate(row) if cell), default=0)]


def _without_sentence(rows: list[list[str]], lines: tuple[str, ...]) -> list[list[str]] | None:
    """The rows of a sheet with lengths without its last rows, which must be the sentences that say
    what the lengths are measured from, one cell a row, in their order (empty rows after them do
    not count); None when the last rows are not those sentences."""
    end = len(rows)
    while end and not any(rows[end - 1]):
        end -= 1
    start = end - len(lines)
    if start < 0 or [_trimmed(row) for row in rows[start:end]] != [[line] for line in lines]:
        return None
    rows = rows[:start]
    while rows and not any(rows[-1]):
        rows = rows[:-1]
    return rows


def _production_cell_ok(got: str, want: str | int | float) -> bool:
    if isinstance(want, float):
        return _same_number(got, want)
    return got == str(want)


def _build_production(
    r: VerifyReport,
    project: Project,
    h: Harness,
    what: str,
    rows: list[list[str]],
    lines: tuple[str, ...],
) -> None:
    """The Production sheet (4.1.0) against the verifier's own wording of it
    (`verify_production.production_rows`): the headings, then for each block (the cable connectors
    in natural ID order, the splices last under their own title) its heading row, its rows and an
    empty row, every cell compared; the tick column *Done (x)* empty; the last rows the sentences
    that say what the lengths are measured from."""
    what = f"{what} ({_PRODUCTION})"
    width = len(_BUILD_PRODUCTION_HEADER)
    if not rows or _trimmed(rows[0]) != _BUILD_PRODUCTION_HEADER:
        r.error("out_build", f"{what} has the wrong column headings.", h.id)
        return
    if any(len(row) > width and any(row[width:]) for row in rows):
        r.error("out_build", f"{what} has cells right of its columns.", h.id)
        return
    if any(len(row) >= width and row[width - 1] for row in rows[1:]):
        r.error("out_build", f"{what} has ticks in Done (x) before anything was done.", h.id)
        return
    body = _without_sentence(rows, lines)
    if body is None:
        r.error("out_build", f"{what} does not end with what the lengths are measured from.", h.id)
        return
    want: list[tuple[str, str, list[str | int | float]]] = []  # (connector, wire, cells)
    titled = False
    for block in production_rows(project, h):
        if block.splice and not titled:
            titled = True
            want += [(block.connector_id, "", [_SPLICE_BLOCK]), (block.connector_id, "", [])]
        want.append((block.connector_id, "", [block.heading]))
        for line in block.rows:
            values = list(line)
            while values and values[-1] == "":
                values.pop()
            want.append((block.connector_id, str(line[2]), values))
        want.append((block.connector_id, "", []))
    while want and not want[-1][2]:
        want.pop()
    got = [_trimmed(row) for row in body[1:]]
    if len(got) != len(want):
        r.error("out_build", f"{what} does not have the blocks and rows of the design.", h.id)
        return
    bad: dict[str, list[str]] = {}
    for cells, (cid, wire, values) in zip(got, want, strict=True):
        if len(cells) != len(values) or not all(
            _production_cell_ok(g, v) for g, v in zip(cells, values, strict=False)
        ):
            bad.setdefault(cid, []).append(wire or "the heading")
    for cid, where in bad.items():
        r.error("out_build", f"{what} does not match the design for {cid} ({', '.join(where[:3])}).", cid)  # fmt: skip


def _build_tests(
    r: VerifyReport, project: Project, h: Harness, what: str, rows: list[list[str]]
) -> None:
    """The Tests sheet: the rows of `tests.csv` plus the columns to fill in. A harness with an
    override or a deviation has a band above the headings (the title and one line each, as the
    drawing and *Start here* show them), and a last column *Deviations* when a test is about such
    a wire; a harness without has neither."""
    want = _test_rows(project, h)
    head = [
        *_TEST_HEADER,
        *_BUILD_TEST_TAIL,
        *(["Deviations"] if want and len(want[0]) > 8 else []),
    ]
    top = next((n for n, row in enumerate(rows) if row[:1] == ["Test"]), len(rows))
    band = [row[0] for row in rows[:top] if any(row)]
    lines = tests_band(project, h)
    if band != (["Overrides and deviations", *lines] if lines else []):
        r.error("out_build", f"{what} (Tests) does not show the overrides and deviations of the design.", h.id)  # fmt: skip
    rows = [[*row, *[""] * (len(head) - len(row))][: len(head)] for row in rows[top:]]
    if not rows or rows[0] != head:
        r.error("out_build", f"{what} (Tests) has the wrong column headings.", h.id)
        return
    shown = [[*row[:8], *row[12:]] for row in rows]
    _compare_rows(r, "out_build", f"{what} (Tests)", shown, _test_header(want),
                  want, (0,), h.id)  # fmt: skip
    if any(any(row[8:12]) for row in rows[1:]):
        r.error("out_build", f"{what} has results in the Tests sheet before any test was run.", h.id)  # fmt: skip


def _build_asbuilt(
    r: VerifyReport, project: Project, h: Harness, what: str, rows: list[list[str]]
) -> None:
    """The *As-built* sheet is the as-built report of the harness (`core.asbuilt`, the code the
    report file and the command use): the same rows."""
    from harness_design_studio.core import asbuilt

    want = asbuilt.report_rows(project, h.id)
    got = [[c.removeprefix("'") if c[:2] in ("'=", "'+", "'-", "'@") else c for c in row] for row in rows]  # fmt: skip
    if got != want:
        r.error("out_build", f"{what} (As-built) does not show the as-built records of the project.", h.id)  # fmt: skip


def _build_cut(
    r: VerifyReport,
    h: Harness,
    what: str,
    rows: list[list[str]],
    lines: tuple[str, ...],
    depths: Depths,
) -> None:
    over = any(w.overrides for w in h.wires)  # one more column, only for a harness with overrides
    if not rows or rows[0] != [*_BUILD_CUT_HEADER, *(["Override"] if over else [])]:
        r.error("out_build", f"{what} (Cut list) has the wrong column headings.", h.id)
        return
    kept = _without_sentence(rows, lines)  # the totals row, then the sentences (4.1.0)
    if kept is None:
        r.error("out_build", f"{what} (Cut list) does not end with what the lengths are measured from.", h.id)  # fmt: skip
        return
    rows = kept
    if over:
        mine = {w.id: w for w in h.wires}
        if any(row[1] in mine and row[13] != override_text(mine[row[1]]) for row in rows[1:-1] if any(row)):  # fmt: skip
            r.error("out_build", f"{what} (Cut list) does not show the overrides of the design.", h.id)  # fmt: skip
            return
        rows = [row[:13] for row in rows]
    body = [row for row in rows[1:-1] if any(row)]
    total_row = rows[-1] if len(rows) > 1 else []
    order = [w.id for w in sorted(h.wires, key=lambda w: _cut_key(h, w, depths))]
    if [row[1] for row in body] != order:
        r.error("out_build", f"{what} (Cut list) does not list the wires once each in cut order.", h.id)  # fmt: skip
        return
    shields = _shield_groups(h)
    by_id = {w.id: w for w in h.wires}
    bad: list[str] = []
    known = 0.0
    for row in body:
        w = by_id[row[1]]
        length = _length_of(h, w, depths)
        if length is not None:
            known += length
        colour_ok = row[2].startswith(w.colour) if w.colour else row[2] == _TO_FILL
        strip_ok = all(
            (cell == _TO_FILL) if v is None else _same_number(cell, v)
            for cell, v in ((row[6], w.strip_a_mm), (row[7], w.strip_b_mm))
        )
        gauge_ok = row[3] == _TO_FILL if w.gauge_awg is None else row[3] == str(w.gauge_awg)
        length_ok = row[5] == _TO_FILL if length is None else _same_number(row[5], length)
        part_ok = row[4] == (w.part_id or _TO_FILL)
        ends_ok = row[8] == f"{w.from_connector}.{w.from_pin}" and row[9] == f"{w.to_connector}.{w.to_pin}"  # fmt: skip
        name_ok = row[10] == (w.label or w.signal or "")
        extra_ok = row[11] == shields.get(w.id, "") and row[12] == w.note and row[0] == ""
        if not (
            colour_ok and gauge_ok and length_ok and strip_ok and part_ok and ends_ok and name_ok
            and extra_ok
        ):  # fmt: skip
            bad.append(w.id)
    if bad:
        more = f" and {len(bad) - 3} more" if len(bad) > 3 else ""
        r.error("out_build", f"{what} (Cut list) does not match the design for {', '.join(bad[:3])}{more}.", h.id)  # fmt: skip
    if (
        not total_row
        or total_row[1] != f"{len(h.wires)} wires"
        or not _same_number(total_row[5], known)
    ):
        r.error("out_build", f"{what} (Cut list) has the wrong totals.", h.id)


def _build_connectors(
    r: VerifyReport, project: Project, h: Harness, what: str, rows: list[list[str]]
) -> None:
    if not rows or rows[0] != _BUILD_CONNECTOR_HEADER:
        r.error("out_build", f"{what} (Connectors) has the wrong column headings.", h.id)
        return
    attached: dict[tuple[str, str], set[str]] = defaultdict(set)
    for w in h.wires:
        attached[(w.from_connector, w.from_pin)].add(w.id)
        attached[(w.to_connector, w.to_pin)].add(w.id)
    blocks: dict[str, list[list[str]]] = {}
    current: list[list[str]] | None = None
    for row in rows[1:]:
        if not any(row):
            current = None
            continue
        head = row[0].split("   ·   ")[0] if "   ·   " in row[0] else ""
        if head and not any(row[1:]):
            current = blocks.setdefault(head, [])
        elif current is not None:
            current.append(row)
    if set(blocks) != {c.id for c in h.connectors}:
        r.error("out_build", f"{what} (Connectors) has different connectors than the design.", h.id)
        return
    heads = {row[0].split("   ·   ")[0]: row[0].split("   ·   ")[1:] for row in rows[1:] if row and "   ·   " in row[0] and not any(row[1:])}  # fmt: skip
    for c in h.connectors:
        # a loose end: its part, then "open end, to fill in"; any other head never says open end
        want_open = [c.part_id + _OPEN_PART_TAG, f"{_OPEN_END}, {_TO_FILL}"]
        if (heads[c.id][:2] == want_open) != _open(c):
            r.error("out_build", f"{what} (Connectors) shows {c.id} wrongly as a loose end or not.", c.id)  # fmt: skip
        n = len(c.pins)
        want_splice = [c.part_id, "splice", f"{n} node{'s' if n != 1 else ''}"]
        if (heads[c.id] == want_splice) != _splice(c):
            r.error("out_build", f"{what} (Connectors) shows {c.id} wrongly as a splice or not.", c.id)  # fmt: skip
    splices = sorted(c.id for c in h.connectors if _splice(c))
    titles = [row[0] for row in rows[1:] if row[:1] == [_SPLICE_BLOCK]]
    order = [row[0].split("   ·   ")[0] for row in rows[1:] if row and "   ·   " in row[0]]
    plain = sorted(c.id for c in h.connectors if not _splice(c))
    if len(titles) != (1 if splices else 0) or order != [*plain, *splices]:
        r.error("out_build", f"{what} (Connectors) does not list the connectors and then the splices in a block of their own.", h.id)  # fmt: skip
    land = _landings(h)  # format 5: a pin a pigtail lands on says so under Goes to
    for c in h.connectors:
        pins = blocks[c.id]
        if [row[0] for row in pins] != [p.id for p in c.pins]:
            r.error("out_build", f"{what} (Connectors) lists different pins for {c.id}.", c.id)
            continue
        for row, p in zip(pins, c.pins, strict=True):
            want = attached.get((c.id, p.id), set())
            pigtails = ["pigtail of " + gid for gid in land.get((c.id, p.id), [])]
            listed = set(filter(None, row[3].split("; "))) - {"(spare)", "(no wire)"}
            spare = not want and not p.interface_id and not p.signal and not pigtails
            marker = "(spare)" if spare else "(no wire)"
            if listed != want or (not want and row[3] != marker):
                r.error("out_build", f"Pin {c.id}.{p.id} lists the wrong wires in the build workbook.", c.id)  # fmt: skip
                break
            said = [x for x in row[6].split("; ") if x.startswith("pigtail of ")]
            if said != pigtails:
                r.error("out_build", f"Pin {c.id}.{p.id} does not say which pigtail lands on it in the build workbook.", c.id)  # fmt: skip
                break
            if _splice(c):  # a node takes no contact; the tool is the splice part's
                part = project.parts.get(c.part_id)
                want_contact = ""
            else:
                part = project.parts.get(p.contact_part or "")
                want_contact = p.contact_part or (_TO_FILL if want else "")
            want_tool = (part.tool or "") if part is not None else ""
            if (row[9], row[10]) != (want_contact, want_tool):
                r.error("out_build", f"Pin {c.id}.{p.id} shows the wrong contact or tool in the build workbook.", c.id)  # fmt: skip
                break


def _build_accessories(r: VerifyReport, h: Harness, what: str, rows: list[list[str]]) -> None:
    """The Accessories sheet: a tick column and the rows of accessories.csv; with none, the header
    and one line that says so."""
    if not rows or rows[0] != ["Done (x)", *_ACCESSORY_HEADER]:
        r.error("out_build", f"{what} (Accessories) has the wrong column headings.", h.id)
        return
    body = rows[1:]
    if not h.accessories:
        if len(body) != 1 or body[0][0] != _BUILD_NO_ACCESSORIES or any(body[0][1:]):
            r.error("out_build", f"{what} (Accessories) should say that none are entered.", h.id)
        return
    want = [
        [*row[:3], row[3] or _BUILD_HARNESS_TARGET, *row[4:]]
        for row in sorted(_accessory_rows(h), key=lambda row: str(row[0]))
    ]
    _compare_rows(r, "out_build", f"{what} (Accessories)", [row[1:] for row in rows], _ACCESSORY_HEADER,
                  want, (0,), h.id)  # fmt: skip
    if [row[1] for row in body] != [str(row[0]) for row in want]:
        r.error("out_build", f"{what} (Accessories) is not in ID order.", h.id)
    if any(row[0] for row in body):
        r.error("out_build", f"{what} has ticks in the Accessories sheet before anything was done.", h.id)  # fmt: skip


def _build_start(
    r: VerifyReport,
    project: Project,
    h: Harness,
    what: str,
    rows: list[list[str]],
    lines: tuple[str, ...],
) -> None:
    at = [n for n, row in enumerate(rows) if row[:1] == [_BUILD_LENGTHS]]
    shown = [_trimmed(row) for row in rows[at[0] : at[0] + len(lines)]] if len(at) == 1 else []
    if shown != [[_BUILD_LENGTHS if not n else "", line] for n, line in enumerate(lines)]:
        r.error("out_build", f"{what} (Start here) does not say what the lengths are measured from.", h.id)  # fmt: skip
    named = [row[0] for row in rows if row[:1] in ([_PRODUCTION], ["Connectors"])]
    if named != [_PRODUCTION, "Connectors"]:
        r.error("out_build", f"{what} (Start here) does not list the {_PRODUCTION} sheet before Connectors.", h.id)  # fmt: skip
    review = [_trimmed(row)[:2] for row in rows if row[:1] in ([_REVIEW], ["About"])]
    if [line[0] for line in review] != [_REVIEW, "About"] or review[0] != [_REVIEW, _REVIEW_LINE]:
        r.error("out_build", f"{what} (Start here) does not list the {_REVIEW} sheet before About.", h.id)  # fmt: skip
    table = {row[0]: row for row in rows if len(row) >= 3 and row[2] in ("OK", "TO FIX", "NOTE")}
    want = _build_expected_checks(project, h)
    if _LOOSE_CHECK in table and _LOOSE_CHECK not in want:
        r.error("out_build", f"{what} (Start here) shows a check for a loose end the harness does not have.", h.id)  # fmt: skip
        return
    for label, open_n in want.items():
        row = table.get(label)
        if row is None or row[1] != str(open_n) or (row[2] == "OK") != (open_n == 0):
            r.error("out_build", f"{what} (Start here) shows a wrong count for '{label}'.", h.id)
            return
    ready = next((row[1] for row in rows if row and row[0] == "Ready to build"), None)
    blocking_labels = settings.names(project, "model", "readiness_blocking")
    blocking = sum(n for label, n in want.items() if label in blocking_labels or label == _LOOSE_CHECK)  # fmt: skip
    names = sorted(n for n, c in project.config.items() if c.placeholder)  # worked out here
    want_ready = "no" if blocking else "yes"
    if want_ready == "yes" and names:
        want_ready = f"yes (values rest on placeholder configuration: {', '.join(names)})"
        listed = next((row[1] for row in rows if row and row[0] == "Placeholder files"), None)
        if listed != ", ".join(f"config/{n}.json" for n in names):
            r.error("out_build", f"{what} (Start here) does not list the placeholder files.", h.id)
    if ready != want_ready:
        r.error("out_build", f"{what} (Start here) shows the wrong 'Ready to build' answer.", h.id)


# ---- the Review sheet of the build workbook (4.3.0, design of 4.3.0 section 4.6) ---------------


def _review_text(value: str) -> str:
    """A text as a workbook cell can hold it (the characters a sheet cannot store left out)."""
    from .xlsx_env import ILLEGAL_CHARACTERS_RE

    return str(ILLEGAL_CHARACTERS_RE.sub("", value))


def _review_blocks(rows: list[list[str]]) -> list[list[list[str]]]:
    """The rows after the head, cut into blocks at the empty rows, each row without the empty
    cells at its end."""
    blocks: list[list[list[str]]] = []
    for row in rows:
        cells = _trimmed(row)
        if not cells:
            blocks.append([])
        elif blocks:
            blocks[-1].append(cells)
        else:
            blocks.append([cells])
    return [b for b in blocks if b]


def _build_review(
    r: VerifyReport,
    project: Project,
    h: Harness,
    what: str,
    rows: list[list[str]],
    about: list[list[str]],
    found: list[Finding],
) -> None:
    """The Review sheet against the verifier's own wording of it (`verify_review.review_rows`): the
    five rows of the head (the stamp and notice as the About sheet of the workbook has them), then
    the six blocks after an empty row each, every heading, column name, row and sentence. A
    difference is reported in the words of the design (section 4.6), the object the harness."""
    what = f"{what} ({_REVIEW})"
    want = review_rows(project, h, found)
    stamp = {row[0]: row[1] for row in about if len(row) > 1}
    head = [_review_text(t) for t in head_rows(want, stamp.get("Generated by", ""), stamp.get("Notice", ""))]  # fmt: skip
    got_head = [_trimmed(row) for row in rows[: len(head)]]
    for n, text in enumerate(head):
        if got_head[n : n + 1] != [[text]]:
            if n == 2:
                r.error("out_review", f"{what} names the release of version {h.version} wrongly.", h.id)  # fmt: skip
            else:
                r.error("out_review", f"{what} does not have row {n + 1} of the design: '{text[:80]}'.", h.id)  # fmt: skip
    got = _review_blocks(rows[len(head) :])
    if len(got) != len(want.blocks):
        r.error("out_review", f"{what} does not have the {len(want.blocks)} blocks of the design.", h.id)  # fmt: skip
        return
    for block, have in zip(want.blocks, got, strict=True):
        _review_block(r, h, what, want, block, have)


def _review_block(
    r: VerifyReport, h: Harness, what: str, want: Review, block: Any, have: list[list[str]]
) -> None:
    """One block of the Review sheet: its heading, its column names and its rows."""
    expected = [[_review_text(c) for c in row] for row in block_rows(block)]
    if have[0] != expected[0]:
        r.error("out_review", f"{what} does not have the heading '{expected[0][0][:80]}'.", h.id)
    if not block.columns:
        if have[1:] != expected[1:]:
            r.error("out_review", f"{what} does not have the sentences of '{block.heading}'.", h.id)  # fmt: skip
        return
    body, heading = have[1:], expected[0][0][:80]
    if body == [[block.empty]]:  # no rows (right when the design has none)
        body = []
    elif body[:1] == [list(block.columns)]:
        body = body[1:]
    elif not block.rows:
        r.error("out_review", f"{what} does not say '{block.empty[:80]}'.", h.id)
        return
    else:
        r.error("out_review", f"{what} has the wrong column headings in '{heading}'.", h.id)
        return
    if any(len(row) > len(block.columns) for row in body):
        r.error("out_review", f"{what} has cells right of the columns of '{heading}'.", h.id)
        return
    wanted = expected[2:] if block.rows else []
    {
        "checklist": _review_checklist,
        "findings": _review_findings,
        "project": _review_findings,
        "open": _review_open,
        "sources": _review_sources,
    }[block.key](r, h, what, want, block, body, wanted)


def _cell_at(row: list[str], n: int) -> str:
    return row[n] if n < len(row) else ""


def _review_checklist(
    r: VerifyReport,
    h: Harness,
    what: str,
    want: Review,
    block: Any,
    body: list[list[str]],
    wanted: list[list[str]],
) -> None:
    if any(_cell_at(row, 2) for row in body):
        r.error("out_review", f"{what} has ticks before anyone reviewed it.", h.id)
        return
    if len(body) != len(wanted):
        listed = f"{len(want.points)} (list {want.list_hash})" if want.points else "none"
        r.error("out_review", f"{what} lists {len(body)} points, but config/naming.json has {listed}.", h.id)  # fmt: skip
        return
    for n, (row, line) in enumerate(zip(body, wanted, strict=True), start=1):
        if row != line:
            r.error("out_review", f"{what} gives point {n} as '{_cell_at(row, 1)}', but the project's checklist says '{_cell_at(line, 1)}'.", h.id)  # fmt: skip
            return


def _review_findings(
    r: VerifyReport,
    h: Harness,
    what: str,
    want: Review,
    block: Any,
    body: list[list[str]],
    wanted: list[list[str]],
) -> None:
    """Block 2 or 3: every finding once, by its ID (the column Finding), in the order of the
    design, each cell as the design has it."""
    key = block.columns.index("Finding")
    whose = h.id if block.key == "findings" else "the whole project"
    have = {_cell_at(row, key): row for row in body}
    expected = {row[key]: row for row in wanted}
    for fid in expected:
        if fid not in have:
            r.error("out_review", f"{what} does not list the finding {fid}.", h.id)
    for fid in have:
        if fid not in expected:
            r.error("out_review", f"{what} lists the finding {fid}, which is not about {whose}.", h.id)  # fmt: skip
    if set(have) != set(expected) or len(have) != len(body):
        return
    for fid, line in expected.items():
        row = have[fid]
        for n, column in enumerate(block.columns):
            mine, theirs = _cell_at(row, n), _cell_at(line, n)
            if mine == theirs:
                continue
            if column == "State":
                r.error("out_review", f"{what} gives the finding {fid} as '{mine}', but it is {theirs.rstrip('.')}.", h.id)  # fmt: skip
            else:
                r.error("out_review", f"{what} gives the finding {fid} with the {column} '{mine}', but the design has '{theirs}'.", h.id)  # fmt: skip
            break
    if [_cell_at(row, key) for row in body] != list(expected):
        r.error("out_review", f"{what} does not list the findings in the order of the design.", h.id)  # fmt: skip


def _review_open(
    r: VerifyReport,
    h: Harness,
    what: str,
    want: Review,
    block: Any,
    body: list[list[str]],
    wanted: list[list[str]],
) -> None:
    """Block 4: one row for each value still open, by what it is."""
    have = {_cell_at(row, 0): row for row in body}
    expected = {row[0]: row for row in wanted}
    for label in [*expected, *(x for x in have if x not in expected)]:
        row, line = have.get(label), expected.get(label)
        if row is None or line is None or _cell_at(row, 1) != _cell_at(line, 1):
            r.error("out_review", f"{what} shows a wrong count for '{label}'.", h.id)
        elif row != line:
            r.error("out_review", f"{what} does not give '{label}' as the design has it.", h.id)
    if set(have) == set(expected) and [_cell_at(row, 0) for row in body] != list(expected):
        r.error("out_review", f"{what} does not list the open values in the order of the design.", h.id)  # fmt: skip


def _review_sources(
    r: VerifyReport,
    h: Harness,
    what: str,
    want: Review,
    block: Any,
    body: list[list[str]],
    wanted: list[list[str]],
) -> None:
    """Block 5: each device connector and each part once, by its kind and ID, in their order."""
    have = {(_cell_at(row, 0), _cell_at(row, 1)): row for row in body}
    expected = {(row[0], row[1]): row for row in wanted}
    for ref in [*expected, *(x for x in have if x not in expected)]:
        if have.get(ref) != expected.get(ref):
            r.error("out_review", f"{what} does not name the source of {ref[1]} as the design has it.", h.id)  # fmt: skip
    if set(have) == set(expected) and [(_cell_at(row, 0), _cell_at(row, 1)) for row in body] != list(expected):  # fmt: skip
        r.error("out_review", f"{what} does not list the sources in the order of the design.", h.id)  # fmt: skip


# ---- the routing of a harness that branches (2.3.0, D-243 B7) -----------------------------------
# `segments.csv`, the sheet *Segments* of `<ID>.xlsx` and the sheet *Routing* of the build workbook,
# worked out here from the segments and wires alone: the route of each wire is walked here, and the
# wires per segment and the connectors beyond each side of a branch point are counted here.

_ROUTING = "Routing"
_SEGMENTS_SHEET = "Segments"
_SEGMENT_HEADER = ["Segment", "From", "To", "Length (m)", "Number of wires", "Wires"]
# the *Routing* sheet of the build workbook says what a segment's length runs between (4.1.0)
_ROUTING_HEADER = [*_SEGMENT_HEADER[:3], "Length (m), rear or branch centre", *_SEGMENT_HEADER[4:]]
_BRANCH_HEADER = ["Branch point", "Name", "Connectors beyond it, by segment"]


def _natural(text: str) -> tuple[list[int | str], str]:
    """`W001-L2` before `W001-L10`: the digits of an ID compared as numbers."""
    pieces = re.split(r"(\d+)", text)
    return [int(x) if n % 2 else x for n, x in enumerate(pieces)], text


def _route(links: dict[str, list[tuple[str, str]]], a: str, b: str) -> list[str] | None:
    """The segments of the one route between nodes `a` and `b`: a route found depth first, kept
    only when none of its segments can be gone round (a loop gives a wire no single route)."""

    def walk(avoid: str) -> list[str] | None:
        seen = {a}
        stack: list[tuple[str, list[str]]] = [(a, [])]
        while stack:
            node, trail = stack.pop()
            if node == b:
                return trail
            for nxt, sid in links.get(node, []):
                if sid != avoid and nxt not in seen:
                    seen.add(nxt)
                    stack.append((nxt, [*trail, sid]))
        return None

    trail = walk("")
    if trail is None or any(walk(sid) is not None for sid in trail):
        return None
    return trail


def _through(h: Harness) -> dict[str, list[str]]:
    """The wires through each segment, sorted: those whose route takes it."""
    links: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for s in h.segments:
        links[s.from_node].append((s.to_node, s.id))
        links[s.to_node].append((s.from_node, s.id))
    found: dict[str, list[str]] = {s.id: [] for s in h.segments}
    routes: dict[tuple[str, str], list[str] | None] = {}
    for w in h.wires:
        key = (w.from_connector, w.to_connector)
        if key not in routes:
            routes[key] = _route(links, *key)
        for sid in routes[key] or []:
            found[sid].append(w.id)
    return {sid: sorted(wids) for sid, wids in found.items()}


def _beyond(h: Harness, bid: str) -> str:
    """The sides of branch point `bid` as the sheet words them: one part per segment that meets it,
    `; ` between them, with the connectors reached through it without passing the branch point
    again."""
    near: dict[str, set[str]] = defaultdict(set)
    for s in h.segments:
        near[s.from_node].add(s.to_node)
        near[s.to_node].add(s.from_node)
    conns = {c.id for c in h.connectors}
    lines = []
    for s in sorted(h.segments, key=lambda x: _natural(x.id)):
        if bid not in (s.from_node, s.to_node):
            continue
        first = s.from_node if s.to_node == bid else s.to_node
        reached: set[str] = set()
        frontier = [first] if first != bid else []
        while frontier:
            node = frontier.pop()
            if node in reached:
                continue
            reached.add(node)
            frontier.extend(n for n in near[node] if n != bid and n not in reached)
        names = sorted(reached & conns, key=_natural)
        lines.append(f"{s.id}: {', '.join(names) if names else '(none)'}")
    return "; ".join(lines)


def _segment_rows(
    h: Harness, joiner: str, unknown: Cell, faces: tuple[str, ...] = ()
) -> list[list[Cell]]:
    """The segments in natural ID order: ID, ends, length (`unknown` while there is none), the
    number of wires and the wires joined by `joiner`. An end in `faces` (`_face_ends`, format 5) reads
    `W001-P1 (face)`."""
    through = _through(h)

    def node(n: str) -> str:
        return f"{n} (face)" if n in faces else n

    return [
        [s.id, node(s.from_node), node(s.to_node), unknown if s.length_m is None else s.length_m,
         float(len(through[s.id])), joiner.join(through[s.id])]
        for s in sorted(h.segments, key=lambda x: _natural(x.id))
    ]  # fmt: skip


def _ordered_rows(
    r: VerifyReport,
    what: str,
    got: list[list[str]],
    header: list[str],
    want: list[list[Cell]],
    obj: str,
) -> None:
    """Every cell, then the order of the rows (natural ID order), as `out_routing`."""
    _compare_rows(r, "out_routing", what, got, header, want, (0,), obj)
    if got and got[0] == header and [row[0] for row in got[1:]] != [str(row[0]) for row in want]:
        r.error("out_routing", f"{what} is not in the order of the IDs.", obj)


def _routing(r: VerifyReport, project: Project, h: Harness, files: dict[str, bytes]) -> None:
    """`segments.csv` and the *Segments* sheet: exactly for a harness with a branch point, with the
    rows worked out here."""
    base = f"harnesses/{h.id}"
    rel = f"{base}/segments.csv"
    branching = bool(h.branch_points)
    if branching and rel not in files:
        r.error("out_missing", f"{rel} was not generated.", h.id)
    if not branching and rel in files:
        r.error("out_routing", f"{h.id} has no branch point but {rel} was written.", h.id)
    table = _table(files, rel)
    want = _segment_rows(h, ";", None, _face_ends(project, h))
    if table and branching:
        _ordered_rows(r, f"The segments of {h.id}", table, _SEGMENT_HEADER, want, h.id)
    x = files.get(f"{base}/{h.id}.xlsx")
    if x is None:
        return
    sheets = _xlsx_sheets(x)
    if (_SEGMENTS_SHEET in sheets) != branching:
        r.error("out_routing", f"The workbook of {h.id} must have a {_SEGMENTS_SHEET} sheet exactly when the harness has a branch point.", h.id)  # fmt: skip
    elif branching:
        _ordered_rows(r, f"The '{_SEGMENTS_SHEET}' sheet of the workbook of {h.id}", sheets[_SEGMENTS_SHEET], _SEGMENT_HEADER, want, h.id)  # fmt: skip


def _build_routing(
    r: VerifyReport,
    project: Project,
    h: Harness,
    what: str,
    rows: list[list[str]],
    lines: tuple[str, ...],
) -> None:
    """The *Routing* sheet of the build workbook: the segments (a length or *to fill in*, the number
    of wires and the wires joined by `; `), an empty row, then the branch points with the
    connectors beyond each side, and last the sentences that say what the lengths are measured
    from."""
    kept = _without_sentence(rows, lines)
    if kept is None:
        r.error("out_routing", f"{what} ({_ROUTING}) does not end with what the lengths are measured from.", h.id)  # fmt: skip
        return
    trimmed = [_trimmed(row) for row in kept]
    blocks: list[list[list[str]]] = [[]]
    for row in trimmed:
        if row:
            blocks[-1].append(row)
        elif blocks[-1]:
            blocks.append([])
    blocks = [b for b in blocks if b]
    what = f"{what} ({_ROUTING})"
    if len(blocks) != 2:
        r.error("out_routing", f"{what} does not have a block of segments and a block of branch points.", h.id)  # fmt: skip
        return
    segs, points = (
        [[*row, *[""] * (len(header) - len(row))] for row in block]
        for block, header in zip(blocks, (_ROUTING_HEADER, _BRANCH_HEADER), strict=True)
    )
    _ordered_rows(r, what, segs, _ROUTING_HEADER, _segment_rows(h, "; ", _TO_FILL, _face_ends(project, h)), h.id)  # fmt: skip
    want_points: list[list[Cell]] = [
        [b.id, b.name, _beyond(h, b.id)] for b in sorted(h.branch_points, key=lambda x: _natural(x.id))
    ]  # fmt: skip
    _ordered_rows(r, what, points, _BRANCH_HEADER, want_points, h.id)


def _yaml_values(r: VerifyReport, h: Harness, text: str, depths: Depths) -> None:
    """The values in the WireViz file: pins of each connector, gauge, colour and length of each
    wire, and the two ends of every connection."""
    section, cur = "", ""
    blocks: dict[str, dict[str, dict[str, str]]] = {"connectors": {}, "cables": {}}
    links: list[list[str]] = []
    for line in text.splitlines()[1:]:
        if line in ("connectors:", "cables:", "connections:"):
            section = line[:-1]
        elif section in blocks:
            head = re.fullmatch(r'  ("(?:[^"\\]|\\.)*"):', line)
            item = re.fullmatch(r"    (\w+): (.*)", line)
            if head:
                cur = json.loads(head[1])
                blocks[section][cur] = {}
            elif item and cur in blocks[section]:
                blocks[section][cur][item[1]] = item[2]
        elif section == "connections":
            if line.startswith("  - - "):
                links.append([line[6:]])
            elif line.startswith("    - ") and links:
                links[-1].append(line[6:])
    wrong: list[str] = []

    def q(s: str) -> str:
        return json.dumps(s, ensure_ascii=False)

    for c in h.connectors:
        got = blocks["connectors"].get(c.id, {})
        if got.get("pincount") != str(len(c.pins)):
            wrong.append(f"pin count of {c.id}")
        if got.get("pinlabels") != "[" + ", ".join(q(p.id) for p in c.pins) + "]":
            wrong.append(f"pin names of {c.id}")
        if got.get("type") != q(c.part_id + _OPEN_PART_TAG if _open(c) else c.part_id):
            wrong.append(f"part of {c.id}")
        if got.get("style") != ("simple" if _splice(c) else None):
            wrong.append(f"style of {c.id}")
    for w in h.wires:
        got = blocks["cables"].get(w.id, {})
        if got.get("gauge") != (None if w.gauge_awg is None else q(f"{w.gauge_awg} AWG")):
            wrong.append(f"gauge of {w.id}")
        if got.get("colors") != (f"[{q(w.colour)}]" if w.colour else None):
            wrong.append(f"colour of {w.id}")
        length = _length_of(h, w, depths)
        shown = got.get("length")
        if length is None:
            if shown is not None:
                wrong.append(f"length of {w.id}")
        elif shown is None or not _same_number(shown, length):
            wrong.append(f"length of {w.id}")
    want = Counter(
        (q(w.from_connector), q(w.from_pin), q(w.id), q(w.to_connector), q(w.to_pin))
        for w in h.wires
    )
    got_links: Counter[tuple[str, ...]] = Counter()
    for link in links:
        m = [re.fullmatch(r'("(?:[^"\\]|\\.)*"): \[(.*)\]', x) for x in link]
        if len(link) == 3 and all(m):
            ends = [x for x in m if x is not None]
            got_links[(ends[0][1], ends[0][2], ends[1][1], ends[2][1], ends[2][2])] += 1
    if got_links != want:
        wrong.append("the connections")
    if wrong:
        r.error(
            "out_yaml",
            f"The WireViz file of {h.id} differs from the design: {', '.join(wrong[:3])}"
            + (f" and {len(wrong) - 3} more" if len(wrong) > 3 else "")
            + ".",
            h.id,
        )


_MATING_HEADER = [
    "Box connector", "Unit", "Part", "Gender", "Cable connector", "Cable part", "Cable gender",
    "Harness",
]  # fmt: skip
_TRACE_HEADER = ["Interface", "Name", "Type", "From", "To", "Harnesses", "Wires", "Routed"]
_TRACE_HEADER_LINKS = ["Interface or connection", *_TRACE_HEADER[1:], "Kind"]


def _uses_requirements(project: Project) -> bool:
    return any(i.requirement_id for i in project.interfaces.values())


def _trace_header(project: Project) -> list[str]:
    """The header the matrix must have: a Requirement column after Routed (before Kind) while any
    interface has a requirement ID."""
    head = list(_TRACE_HEADER_LINKS if project.links else _TRACE_HEADER)
    if _uses_requirements(project):
        head.insert(8, "Requirement")
    return head


_FINDING_HEADER = [
    "Finding", "Rule", "Severity", "Object", "Statement", "Waived", "Justification", "Requirement",
]  # fmt: skip


def _mass_total(r: VerifyReport, project: Project, row: list[str]) -> None:
    """The TOTAL row of the system mass and length table."""
    if not project.harnesses:
        return
    hs = list(project.harnesses.values())
    mass, all_complete = 0.0, True
    known, unknown = 0.0, 0
    for h in hs:
        m, complete = _mass(project, h)
        mass += m
        depths = _end_depths(project, h)
        lengths = [_length_of(h, w, depths) for w in h.wires]
        known += sum(x for x in lengths if x is not None)
        unknown += sum(1 for x in lengths if x is None)
        all_complete = all_complete and complete
    all_complete = all_complete and unknown == 0
    margin = _margin(project)
    ok = (
        len(row) == 10
        and row[2] == str(sum(1 for h in hs for c in h.connectors if not _splice(c)))
        and _same_number(row[3], known)
        and row[4] == str(unknown)
        and _same_number(row[5], mass)
        and _same_number(row[6], None if margin is None else mass * margin)
        and _same_number(row[7], None if margin is None else mass * (1 + margin))
        and row[8] == ("yes" if all_complete else "no")
        and row[9] == ("" if all_complete else "totals count only what is known")
    )
    if not ok:
        r.error("out_mass", "The TOTAL row of the system mass table does not match the design.", "mass_length")  # fmt: skip


def _system_workbook(r: VerifyReport, project: Project, files: dict[str, bytes]) -> None:
    """The system workbook carries the same tables as the CSV files; the PDFs of the system
    diagrams carry the texts of their SVGs."""
    x = files.get("system/system.xlsx")
    if x is not None:
        sheets = _xlsx_sheets(x)
        for name, rel in (
            ("BOM", "bom.csv"), ("Mass and length", "mass_length.csv"),
            ("Mating matrix", "mating_matrix.csv"), ("Traceability", "traceability.csv"),
            ("Box pinouts", "box_pinouts.csv"), ("DRC findings", "drc_findings.csv"),
            ("Change log", "changelog.csv"),
        ):  # fmt: skip
            table = _table(files, f"system/{rel}")
            if table and sheets.get(name) != table:
                r.error("out_xlsx", f"The '{name}' sheet of system.xlsx differs from {rel}.", "system.xlsx")  # fmt: skip
    for name in ("block_diagram", "harness_overview"):
        svg, pdf = files.get(f"system/{name}.svg"), files.get(f"system/{name}.pdf")
        if svg is not None and pdf is not None:
            _pdf_matches_svgs(r, f"The PDF of the {name.replace('_', ' ')}", pdf, [svg], name)
            _unencodable(r, f"the PDF of the {name.replace('_', ' ')}", [svg], name)

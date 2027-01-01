# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The rows that the sheets Test, Start here, Requirements, Workmanship and the provenance must
hold, worked out again from the view."""

from __future__ import annotations

import hashlib
import re
from collections import Counter, deque
from pathlib import Path

from hds import __version__ as HDS_VERSION
from hds.adapter import ConnectorView, HarnessView, WireView
from hds.config import ConfigError, library_entry_candidates, library_folder, pairs_names
from hds.drc import DrcReport
from hds.ods.verify.base import (
    FOR_MAKING,
    OPEN,
    OPEN_SHEETS,
    PLAN_INPUTS,
    SEP,
    SHEETS,
    TO_FILL,
    WORK_BAND,
    WORK_CHECKS,
    WORK_PROCESSES,
    WORK_TERMINATION,
    Rows,
    _at,
    _nat,
    _parts,
    _plugs,
    _wire_order,
)
from hds.ods.verify.wire_sheets import _contacts, _no_family, _open_ends, _unwired
from hds.ods.verify53 import _spliced as spliced_end
from hds.reqs import RequirementsError, load_requirements
from wireviz import __version__ as WIREVIZ_VERSION

_Node = tuple[str, str | None]  # a connector pin; (splice, None) for all the pins of a splice
_Net = tuple[list[_Node], list[str], list[str], bool]  # pins, splices, wires, has an open end


def _test_nets(
    wires: list[WireView], splice: set[str]
) -> tuple[list[_Net], dict[str, tuple[_Node | None, _Node | None]], dict[_Node, list[str]]]:
    """The nets of the Test sheet in their order, the two end nodes of each wire, and the wires
    at each node."""

    def node(cid: str | None, pin: str | None) -> _Node | None:
        return None if cid is None else (cid, None if cid in splice else pin)

    ends = {
        f"{w.cable}:{w.wire}": (node(w.from_connector, w.from_pin), node(w.to_connector, w.to_pin))
        for w in wires
    }
    order = [f"{w.cable}:{w.wire}" for w in wires]
    place = {wid: n for n, wid in enumerate(order)}
    at_node: dict[_Node, list[str]] = {}
    for wid in order:
        for e in ends[wid]:
            if e is not None:
                at_node.setdefault(e, []).append(wid)
    seen: set[str] = set()
    groups: list[_Net] = []
    for wid in order:
        if wid in seen:
            continue
        group: list[str] = []
        nodes: set[_Node] = set()
        todo = [wid]
        seen.add(wid)
        while todo:
            x = todo.pop()
            group.append(x)
            for e in ends[x]:
                if e is None or e in nodes:
                    continue
                nodes.add(e)
                for y in at_node[e]:
                    if y not in seen:
                        seen.add(y)
                        todo.append(y)
        group.sort(key=place.__getitem__)
        pins = sorted(
            (e for e in nodes if e[1] is not None), key=lambda e: (_nat(e[0]), _nat(str(e[1])))
        )
        spl = sorted((e[0] for e in nodes if e[1] is None), key=_nat)
        loose = any(e is None for x in group for e in ends[x])
        groups.append((pins, spl, group, loose))
    groups.sort(key=lambda g: (not g[0], (_nat(g[0][0][0]), _nat(str(g[0][0][1]))) if g[0] else ()))
    return groups, ends, at_node


def _test_way(
    ends: dict[str, tuple[_Node | None, _Node | None]],
    at_node: dict[_Node, list[str]],
    start: _Node,
    goal: _Node,
) -> str:
    """The wires from `start` to `goal` on the first way a walk in breadth finds."""
    back: dict[_Node, tuple[_Node, str]] = {}
    queue, reached = deque([start]), {start}
    while queue and goal not in reached:
        here = queue.popleft()
        for x in at_node.get(here, []):
            a, b = ends[x]
            for p, q in ((a, b), (b, a)):
                if p == here and q is not None and q not in reached:
                    reached.add(q)
                    back[q] = (here, x)
                    queue.append(q)
    steps: list[str] = []
    at = goal
    while at in back:
        at, x = back[at]
        steps.insert(0, x)
    return ", ".join(steps)


def _test(view: HarnessView, carried: dict[tuple[str, ...], tuple[str, str]] | None = None) -> Rows:
    """The Test sheet, worked out here again: the nets by a walk over the wires (all the pins of
    a splice are one node), a continuity row from the first connector pin of a net to each other
    one with the wires of the first way a walk in breadth finds, a row without a test for a net
    with one pin or none, and an isolation row per net with a pin when there are two nets.
    `carried`: the Result and Checked by that the export carried over from the plan it replaced
    (HF7-04), by the text of the first seven cells of the row."""
    rows = _test_rows(view)
    if not carried:
        return rows
    out: Rows = []
    for row in rows:
        got = carried.get(tuple(str(v) for v in row))
        out.append((*row, *got) if got is not None else row)
    return out


def _test_rows(view: HarnessView) -> Rows:
    splice = {c.id for c in view.connectors() if c.is_splice}
    wires = sorted(view.wires(), key=_wire_order)
    by_wid = {f"{w.cable}:{w.wire}": w for w in wires}
    groups, ends, at_node = _test_nets(wires, splice)

    def sig(*pins: _Node) -> str:
        for c, p in pins:
            if view.signal_of(c, p):
                return str(view.signal_of(c, p))
        return ""

    rows: Rows = []
    for k, (pins, spl, group, loose) in enumerate(groups, 1):
        net = f"N{k}"
        if len(pins) > 1:
            for goal in pins[1:]:
                rows.append((net, _test_way(ends, at_node, pins[0], goal), _at(*pins[0]),
                             _at(*goal), sig(pins[0], goal), "continuity"))  # fmt: skip
            for w in (by_wid[x] for x in group):
                for cid, pin, other in ((w.from_connector, w.from_pin, w.to_connector),
                                        (w.to_connector, w.to_pin, w.from_connector)):  # fmt: skip
                    if other is None and cid is not None:
                        rows.append((net, f"{w.cable}:{w.wire}", _at(cid, pin), OPEN,
                                     sig((cid, pin)), "no continuity test (open end)"))  # fmt: skip
        elif pins:
            far = OPEN if loose else ", ".join(f"{s} (splice)" for s in spl)
            why = "no continuity test (" + ("open end)" if loose else "one pin)")
            rows.append((net, ", ".join(group), _at(*pins[0]), far, sig(pins[0]), why))
        else:
            w = by_wid[group[0]]
            rows.append((net, ", ".join(group), _at(w.from_connector, w.from_pin),
                         _at(w.to_connector, w.to_pin), "",
                         "no continuity test (no connector pin)"))  # fmt: skip
    if len(groups) > 1:
        for k, (pins, _spl, _group, _loose) in enumerate(groups, 1):
            if pins:
                rows.append((f"N{k}", "", _at(*pins[0]), "every other net", sig(*pins),
                             "isolation"))  # fmt: skip
    return [(n, *row) for n, row in enumerate(rows, 1)]


def _sources(view: HarnessView) -> Rows:
    rows: Rows = []
    for c in _plugs(view):
        m = c.meta
        rows.append(
            (
                "source",
                c.id,
                "",
                "",
                f"ICD: {m.icd_doc or TO_FILL} version {m.icd_version or TO_FILL}, "
                f"link: {m.icd_link or TO_FILL}",
            )
        )
    named = {c.meta.part_id for c in view.connectors()} | {w.meta.part_id for w in view.wires()}
    named |= {part for part, _ in _contacts(view)}
    parts = _parts(view)
    for pid in sorted(filter(None, named), key=_nat):
        if pid in parts:
            link = parts[pid].get("link")
            text = "part link: " + (link if isinstance(link, str) and link else TO_FILL)
        else:
            text = "part: not in a reviewed config/parts.json"
        rows.append(("source", pid, "", "", text))
    return rows


def _review(view: HarnessView, report: DrcReport, open_cells: list[tuple[str, str, str]]) -> Rows:
    rows: Rows = [
        (f.severity, f.target, f.rule_id, f.requirement, f.message) for f in report.findings
    ]
    rows += [
        ("waived", f.target, f.rule_id, f.requirement, f"{f.message} Waived because: "
         f"{f.waiver_reason}")
        for f in report.waived
    ]  # fmt: skip
    rows += [
        ("waiver without effect", w.waiver.target, w.waiver.rule_id, "",
         f"{w.why} (reason given: {w.waiver.reason})")
        for w in report.ignored_waivers
    ]  # fmt: skip
    rows += [("not checked", "", n.rule_id, n.requirement, n.reason) for n in report.not_checked]
    rows += [
        ("note on the method", "", n.rule_id, n.requirement, n.text)
        for n in getattr(report, "notes", ())
    ]
    rows += _open_rows(open_cells)
    return rows + _sources(view)


def _open_rows(open_cells: list[tuple[str, str, str]]) -> Rows:
    """One row per sheet and heading of the `to fill in` cells, where the sheet and heading first
    come: the sheet with its cells (each column on its own, a run of rows as `E6:E9`) and the
    heading with the count (`Label: 368 cells`, LAG-08)."""
    order: list[tuple[str, str]] = []
    cells: dict[tuple[str, str], list[str]] = {}
    for s, cell, h in open_cells:
        if (s, h) not in cells:
            order.append((s, h))
            cells[s, h] = []
        cells[s, h].append(cell)
    rows: Rows = []
    for s, h in order:
        found = cells[s, h]
        noun = "cell" if len(found) == 1 else "cells"
        rows.append(
            ("values to fill in", f"{s} {_runs(found)}", "", "", f"{h}: {len(found)} {noun}")
        )
    return rows


def _runs(cells: list[str]) -> str:
    """`E6:E9, E11, F2`: the rows of each column, in the order the columns come."""
    columns: dict[str, list[int]] = {}
    for cell in cells:
        letters = cell.rstrip("0123456789")
        columns.setdefault(letters, []).append(int(cell[len(letters) :]))
    out = []
    for letters, numbers in columns.items():
        first = last = numbers[0]
        for n in numbers[1:]:
            if n != last + 1:
                out.append(letters + (f"{first}" if first == last else f"{first}:{letters}{last}"))
                first = n
            last = n
        out.append(letters + (f"{first}" if first == last else f"{first}:{letters}{last}"))
    return ", ".join(out)


def _register_rows(view: HarnessView, names: tuple[str, ...]) -> list[str]:
    """The rows of the change register whose revision is not a revision of the WireViz metadata,
    or whose sheets name a sheet that the plan (`names`) does not have (HF7-05)."""
    meta = view.harness.metadata
    revs = meta.get("revisions") if isinstance(meta, dict) else None
    keys = [str(k).strip() for k in revs] if isinstance(revs, dict) else []
    have = {n.casefold() for n in names}
    out = []
    for row in view.meta.changes:
        if row.revision is not None and row.revision.strip() not in keys:
            out.append(
                f"{row.version}: revision {row.revision} is not a revision of the harness "
                f"({', '.join(keys) if keys else 'it has none'})"
            )
        for part in (row.sheets or "").split(","):
            name = part.strip()
            if name and name.casefold() not in {"all", *have}:
                out.append(f"{row.version}: {name} is not a sheet of this plan")
    return out


def _start(
    view: HarnessView,
    report: DrcReport,
    open_cells: list[tuple[str, str, str]],
    front: tuple[str, ...] = (),
    work: bool = False,
    register_note: str = "",
    names: tuple[str, ...] = (),
) -> Rows:
    loose = _open_ends(view)
    sheets = (*front, *OPEN_SHEETS, *(("Workmanship",) if work else ()))

    def counted(cells: list[tuple[str, str, str]]) -> tuple[int, str]:
        per = [(s, [x[0] for x in cells].count(s)) for s in sheets]
        return len(cells), ", ".join(f"{s} {n}" for s, n in per if n)

    unwired = _unwired(view)
    rows: Rows = [("Ends not decided", len(loose), ", ".join(loose))]
    places = [f.target for f in report.findings if f.rule_id == "plan-ends"]
    if places:
        rows.append((
            "Near and far ends not clear", len(places),
            f"{', '.join(places)}: set Plan side (near or far) of their connectors; see the sheet "
            "Review",
        ))  # fmt: skip
    rows.append(("Parts without a wire", len(unwired), ", ".join(f"{n} ({k})" for k, n in unwired)))
    gaps = _no_family(view)
    if gaps:
        rows.append((
            "Connectors no family rates", len(gaps),
            f"{', '.join(gaps)}: add their MPN patterns to a family of config/parts.json (Config "
            "window: Add MPNs to families; or config --add-family-pattern)",
        ))  # fmt: skip
    if register_note:
        rows.append(("Change register without a new row", 1, register_note))
    wrong = _register_rows(view, names) if names else []
    if wrong:
        rows.append((
            "Change register rows to check", len(wrong),
            f"{'; '.join(wrong)}: correct them in Design > Change register…",
        ))  # fmt: skip
    rows += [
        ("Values to fill in for manufacture",
         *counted([x for x in open_cells if x[2] in FOR_MAKING])),
        ("Other values to fill in", *counted([x for x in open_cells if x[2] not in FOR_MAKING])),
    ]  # fmt: skip
    for what, n in (
        ("Open errors", sum(f.severity == "error" for f in report.findings)),
        ("Open warnings", sum(f.severity == "warning" for f in report.findings)),
        ("Waived warnings", len(report.waived)),
        ("Waivers without effect", len(report.ignored_waivers)),
        ("Not checked", len(report.not_checked)),
    ):
        rows.append((what, n, "see the sheet Review" if n else ""))
    if report.not_checked:
        by: Counter[str] = Counter()
        for x in report.not_checked:
            file = re.search(r"config/[\w./-]+?\.(?:json|csv)", x.reason)
            by[file.group(0) if file else "sidecar data" if "sidecar" in x.reason else "other"] += 1
        keys = sorted((k for k in by if k.startswith("config/")), key=_nat)
        keys += [k for k in ("sidecar data", "other") if k in by]
        text = "; ".join(f"{k}: {by[k]}" for k in keys)
        rows[-1] = ("Not checked", len(report.not_checked), f"{text}; see the sheet Review")
    return rows


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _name(path: Path, folder: Path | None) -> str:
    """The name of an input: relative to the harness folder, else its file name."""
    if folder is not None:
        try:
            return path.resolve().relative_to(folder.resolve()).as_posix()
        except ValueError:
            pass
    return path.name


def _library_rows(view: HarnessView, folder: Path | None) -> Rows:
    """The library files that the rule library-drift reads (roadmap R12): for each entry that a
    connector names, the entry files that can hold it (as the rule finds them) and their
    sidecars; sorted by file name. None without a library folder that exists."""
    names = {c.library for c in view.meta.connectors.values() if c.library}
    try:
        library = library_folder(view.config.directory) if names else None
    except ConfigError:
        library = None
    if library is None or not library.is_dir():
        return []
    files: set[Path] = set()
    for name in names:
        for path in library_entry_candidates(library, name):
            files.add(path)
            side = path.with_name(f"{path.stem}.meta.yaml")
            if side.is_file():
                files.add(side)
    ordered = sorted(files, key=lambda p: (p.name.casefold(), p.name))
    return [("Library file", _name(p, folder), _sha256(p)) for p in ordered]


def _requirements(view: HarnessView) -> Rows:
    """The sheet *Requirements*: each requirement ID of the sidecar (`reqs`) of the harness, of
    each connector, then of each wire, as the sidecar orders them (natural order of the keys),
    with its title in `config/requirements.csv`. Empty when no item names one: then the sheet is
    not there."""
    m = view.meta
    items: list[tuple[str, tuple[str, ...] | None]] = [("harness", m.harness.reqs)]
    items += [(f"connector {c}", m.connectors[c].reqs) for c in sorted(m.connectors, key=_nat)]
    for cable in sorted(m.wires, key=_nat):
        items += [
            (f"wire {cable}:{w}", m.wires[cable][w].reqs) for w in sorted(m.wires[cable], key=_nat)
        ]
    try:
        known = load_requirements(view.config.directory)
    except RequirementsError:
        known = None
    harness = view.path.name if view.path is not None else view.name
    rows: Rows = []
    for item, reqs in items:
        for rid in reqs or ():
            if known is None:
                title = ""
            elif rid in known:
                title = known.title(rid)
            else:
                title = "not in config/requirements.csv"
            rows.append((harness, rid, title, item))
    return rows


def _work_file(view: HarnessView) -> tuple[dict[str, str], list[str]] | None:
    """The references and the splice review list of `config/workmanship.json` when a person
    reviewed it and it gives references; else None (no sheet *Workmanship*)."""
    f = view.config.files.get("workmanship")
    if f is None or not f.present or f.placeholder:
        return None
    refs = f.data.get("references")
    if not isinstance(refs, dict) or not refs:
        return None
    checks = f.data.get("splice_checks")
    return {str(k): str(v) for k, v in refs.items()}, [str(c) for c in checks or []]


def _work_limit(view: HarnessView) -> int | None:
    """`max_wires_per_joint` of the reviewed `config/workmanship.json`, else None."""
    f = view.config.files.get("workmanship")
    value = f.data.get("max_wires_per_joint") if f is not None and f.present else None
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _work_terminations(plugs: list[ConnectorView], known: list[str]) -> list[tuple[str, str]]:
    """Each termination of a connector pin (not of a splice or joint) and its connectors."""
    used: dict[str, list[str]] = {}
    for c in plugs:
        if c.is_splice:
            continue
        for p in c.pins:
            term = c.pin_meta.get(p)
            name = term.termination if term is not None else None
            if name:
                at = used.setdefault(name, [])
                if c.id not in at:
                    at.append(c.id)
    names = [t for t in known if t in used]
    names += sorted((t for t in used if t not in known), key=_nat)
    return [(t, ", ".join(used[t])) for t in names]


def _work_bare(view: HarnessView, plugs: list[ConnectorView]) -> list[str]:
    """The connectors (not splices or joints) with a wired pin that has no termination."""
    ends = {(w.from_connector, w.from_pin) for w in view.wires() if w.from_pin is not None}
    ends |= {(w.to_connector, w.to_pin) for w in view.wires() if w.to_pin is not None}
    return [
        c.id
        for c in plugs
        if not c.is_splice
        and any(
            (c.id, p) in ends and not getattr(c.pin_meta.get(p), "termination", None)
            for p in c.pins
        )
    ]


def _work_processes(view: HarnessView, refs: dict[str, str]) -> list[tuple[str, str]]:
    """The processes of the harness and the item of each, connector by connector and cable by
    cable: the pin terminations, then the processes that the tool knows, then the team's own."""
    plugs = sorted(view.connectors(), key=lambda c: _nat(c.id))
    known = [t.key for t in view.config.types.terminations]
    found = _work_terminations(plugs, known)
    bare = _work_bare(view, plugs)
    if bare:
        found.append((WORK_TERMINATION, ", ".join(bare)))
    splices = [c.id for c in plugs if c.is_splice and not c.is_joint]
    joints = [c.id for c in plugs if c.is_joint]
    pigtails = [c.id for c in plugs if not c.is_splice and spliced_end(c)]
    nodes = [c for c in plugs if c.is_splice]
    shields = sorted((c.id for c in view.cables() if c.shield), key=_nat)
    for process, items in (
        ("splice", splices),
        ("joint", joints),
        ("pigtail_splice", pigtails),
        ("shield", shields),
        ("sleeving", [c.id for c in nodes]),
    ):
        if items:
            found.append((process, ", ".join(items)))
    if any(w.from_connector or w.to_connector for w in view.wires()):
        found.append(("stripping", "harness"))
    mating = ", ".join(c.id for c in plugs if not c.is_splice) or "harness"
    found += [("harness_identification", "harness"), ("connector_mating", mating)]
    found.append(("test", "harness"))
    seen = {p for p, _ in found} | set(known) | set(WORK_PROCESSES)
    seen |= {WORK_TERMINATION, "pigtail_splice"}
    return found + [(p, "harness") for p in refs if p not in seen]


def _workmanship(view: HarnessView) -> Rows:
    """The sheet *Workmanship*, worked out again: the processes of the harness, then a block per
    splice and joint. Empty without references."""
    got = _work_file(view)
    if got is None:
        return []
    refs, checks = got
    rows: Rows = [(WORK_BAND,)]
    for p, item in _work_processes(view, refs):
        ref = TO_FILL if p == WORK_TERMINATION else refs.get(p) or TO_FILL
        if p == "pigtail_splice":  # the reference of splice when none of its own; place open
            rows.append((item, p, refs.get(p) or refs.get("splice") or TO_FILL, TO_FILL, ""))
            continue
        rows.append((item, p, ref, "", ""))
    wires = view.wires()
    limit = _work_limit(view)
    found = sorted((c for c in view.connectors() if c.is_splice), key=lambda c: _nat(c.id))
    for c in found:
        kind = "joint" if c.is_joint else "splice"
        first = c.pin_meta.get(c.pins[0]) if c.pins else None
        term = (first.termination if first is not None else None) or TO_FILL
        n = sum((w.from_connector == c.id) + (w.to_connector == c.id) for w in wires)
        count = (
            f"wires: {n} (joint-wire-count not checked: no max_wires_per_joint)"
            if limit is None
            else f"wires: {n} (max_wires_per_joint {limit})"
        )
        rows.append((SEP.join((c.id, kind, f"termination: {term}", count)),))
        rows.append((c.id, kind, refs.get(kind) or TO_FILL, TO_FILL, ""))
    if found and checks:
        names = ", ".join(c.id for c in found)
        rows.append((WORK_CHECKS.format(names=names),))
        rows += [(names, text, "", "", "") for text in checks]
    return rows


def _sheets(view: HarnessView) -> tuple[str, ...]:
    """The work sheets of the plan of `view` in order: *Workmanship* after *Test* only when a
    reviewed `config/workmanship.json` gives references, *Requirements* before *Review* only
    when an item names a requirement ID."""
    out: tuple[str, ...] = SHEETS
    if _workmanship(view):
        at = out.index("Test") + 1
        out = (*out[:at], "Workmanship", *out[at:])
    if not _requirements(view):
        return out
    at = out.index("Review")
    return (*out[:at], "Requirements", *out[at:])


def _provenance(view: HarnessView) -> Rows:
    rows: Rows = [
        ("Made by", f"Harness Design Studio {HDS_VERSION}", ""),
        ("WireViz", f"WireViz {WIREVIZ_VERSION}", ""),
    ]
    folder = view.path.parent if view.path is not None else None
    if view.path is not None:
        rows.append(("Harness file", _name(view.path, folder), _sha256(view.path)))
    if view.meta_path is not None and view.meta_path.is_file():
        rows.append(("Sidecar", _name(view.meta_path, folder), _sha256(view.meta_path)))
    directory = view.config.directory
    kind = view.config.kind
    own: list[str] = []
    for name in PLAN_INPUTS:
        f = view.config.files.get(name)
        path = None
        if directory is not None:
            path = directory / f"{name}.json"
            if kind and f is not None and f.kind == kind:  # the file of the kind folder
                path = directory / "kinds" / kind / f"{name}.json"
                own.append(f"kinds/{kind}/{name}.json")
        if f is None or not f.present or path is None or not path.is_file():
            continue
        flag = " (placeholder)" if f.placeholder else ""
        rows.append(("Config file", _name(path, folder) + flag, _sha256(path)))
    naming = view.config.files.get("naming")  # read by the rules only for how names pair
    if directory is not None and naming is not None and pairs_names(naming):
        path = naming.path or directory / "naming.json"
        if path.is_file():
            flag = " (placeholder)" if naming.placeholder else ""
            rows.append(("Config file", _name(path, folder) + flag, _sha256(path)))
    known = directory / "requirements.csv" if directory is not None else None
    if known is not None and known.is_file():  # the known requirement IDs (rule req-unknown)
        rows.append(("Config file", _name(known, folder), _sha256(known)))
    rows += _library_rows(view, folder)
    if directory is not None:
        if not kind:
            text = "the base files (no harness kind)"
        elif not own:
            text = f"harness kind {kind}: no file in kinds/{kind}/, the base files"
        else:
            text = f"harness kind {kind}: {', '.join(own)} replace the base files"
        rows.append(("Config set", text, ""))
    return rows

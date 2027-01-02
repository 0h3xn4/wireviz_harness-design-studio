# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `library`: list, add, update, save and import the connectors, cables and devices
of a connector library."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import TYPE_CHECKING

from hds.cli.base import FAIL, OK, UsageError, _config_dir, _count_of, _err, _input, _out
from hds.meta import interface_text

if TYPE_CHECKING:
    from hds.library import Library, LibraryItem


def _library_dir(args: argparse.Namespace) -> Path:
    """The library folder: `--dir`, or the `folder` of `library.json` in the `--config` folder."""
    from hds.config import LIBRARY_FILE, library_folder

    if args.dir is not None:
        return Path(args.dir)
    folder = library_folder(_config_dir(args.config))
    if folder is None:
        raise UsageError(
            f"{LIBRARY_FILE} in {args.config} gives no library folder; give --dir DIR, or set "
            f"folder in {LIBRARY_FILE}."
        )
    return folder


def library_line(item: LibraryItem) -> str:
    """One line of `library list`: the kind (connector, cable or device), the name and what the
    entry is (type, count of pins or wires, part numbers)."""
    from hds.library import CableEntry, LibraryEntry

    e = item.item
    numbers: list[str] = []
    if isinstance(e, LibraryEntry):
        what = ", ".join(x for x in (e.type, e.subtype) if x) or "no type"
        data = ", pin data" if e.pin_meta else ""
        parts = [what, _count_of(len(e.pins), "pin") + data]
        names = interface_text(e.connector_meta.interface)
        if names:  # the links that the connector carries (PRW-23)
            parts.append(f"interface {names}")
        numbers = e.part_numbers()
    elif isinstance(e, CableEntry):
        parts = [e.type or "no type", _count_of(e.wirecount, "wire")]
        if e.gauge:
            parts.append(f"gauge {e.gauge}")
        numbers = e.part_numbers()
    else:  # a device
        parts = [_count_of(len(e.connectors), "connector")]
    if numbers:
        parts.append("part " + ", ".join(numbers))
    return f"{item.kind:<9} {item.name}: {'; '.join(parts)}"


def cmd_library(args: argparse.Namespace) -> int:
    from hds.library import (
        CableEntry,
        add_cable,
        add_entry,
        load_library,
        record_saved_entry,
        save_cable,
        save_entry,
        search_library,
    )
    from hds.yaml_writer import HarnessDoc

    if args.action == "import-kicad":
        return library_kicad(args)
    folder = _library_dir(args)
    if args.action == "import-templates":
        return library_templates(args, folder)
    if args.action in ("devices", "add-device", "import-device"):
        return library_devices(args, folder)
    if args.action == "save":
        yml = _input(args.file)
        doc = HarnessDoc.load(yml)
        save = save_cable if args.item in doc.cables else save_entry
        written = save(doc, args.item, folder, args.name, replace_entry=args.replace)
        for p in written:
            if p is not None:
                _out(f"wrote {p}")
        # Saved under the entry the connector names: the harness records its new hash (HF3-02)
        if save is save_entry and record_saved_entry(doc, args.item, written[0]):
            for p in doc.save(yml):
                if p is not None:
                    _out(f"wrote {p}")
        return OK
    lib = load_library(folder)
    if args.action in ("update", "used"):
        return library_update(args, lib)
    if args.action == "add":
        yml = _input(args.file)
        doc = HarnessDoc.load(yml)
        entry = lib.find_any(args.entry)
        if isinstance(entry, CableEntry):
            cid = add_cable(doc, entry)
            done = f"added the cable {cid} from the library entry {entry.name}"
        else:
            cid = add_entry(doc, entry)
            done = f"added {cid} from the library entry {entry.name}"
        saved = [*doc.save(yml), *doc.copied]  # a refused save says so and adds nothing
        _out(done)
        for p in saved:
            if p is not None:
                _out(f"wrote {p}")
        return OK
    if args.search and args.search_text:
        raise UsageError("give the search text once: SEARCH or --search TEXT.")
    text = args.search or args.search_text or ""
    exclude: tuple[str, ...] = ()
    if args.config is not None:
        from hds.config import library_exclude

        exclude = library_exclude(_config_dir(args.config))
    found = search_library(lib, text, exclude)
    for item in found:
        _out(library_line(item))
    if not lib.entries and not lib.cables:
        _out(f"{folder}: the library has no entries")
    elif not found:
        _out(f"{folder}: no entry matches {text}")
    for path, why in lib.problems:
        _err(f"{path.name}: cannot be read: {why}")
    for word in lib.words:  # a warning: the entry reads, with another value (R167)
        _err(f"warning yaml-reads-as: {word.text}")
    return FAIL if lib.problems else OK


def library_update(args: argparse.Namespace, lib: Library) -> int:
    """`library used` and `library update --project` (R68), see there. `library update`: each
    connector given (or, with `--all`, each connector whose sidecar
    names a library entry) takes the version of the library entry that its sidecar `library`
    names (rule library-drift); says what differed and writes the files once. A connector that
    was changed in the harness since the add needs `--force` (`ChangedHere`: exit 1, the list
    of what it would overwrite, nothing written). With `--merge` each connector takes only the
    lines that changed in the library and keeps those changed here (R147, `merge_entry`). All
    or nothing: when one connector cannot be updated, no file is written (HF3-25)."""
    from hds.library import LibraryError, merge_entry, update_entry
    from hds.yaml_writer import HarnessDoc

    if args.action == "used":
        return library_used(args, lib)
    if args.project is not None:
        return library_update_project(args, lib)
    yml = _input(args.file)
    doc = HarnessDoc.load(yml)
    if args.all and args.connector:
        raise UsageError("give the connectors or --all, not both.")
    if args.merge and args.force:
        raise UsageError("give --merge (keep the lines changed here) or --force, not both.")
    if args.all:
        cids = [c for c in doc.connectors if doc.meta.connector(c).library]
        if not cids:
            raise LibraryError(f"No connector of {yml.name} names a library entry.")
    elif args.connector:
        cids = list(dict.fromkeys(args.connector))
    else:
        raise UsageError("give a connector (or several), or --all.")
    before = (doc.to_yaml(), doc.to_meta())
    taken_all: list[tuple[str, str, list[str]]] = []
    kept_all: dict[str, list[str]] = {}
    for cid in cids:
        if cid not in doc.connectors:
            raise LibraryError(f"{yml.name} has no connector {cid}.")
        name = doc.meta.connector(cid).library
        if not name:
            raise LibraryError(
                f"{cid} names no library entry (sidecar connectors.{cid}.library); add the "
                "connector from the library, or write the entry name into the sidecar."
            )
        if args.merge:
            taken, kept_all[cid] = merge_entry(doc, cid, lib.find(name))
        else:
            taken = update_entry(doc, cid, lib.find(name), force=args.force)
        taken_all.append((cid, name, taken))
    for cid, name, taken in taken_all:
        kept = kept_all.get(cid, [])
        if not taken and not kept:
            _out(f"{cid} matches the library entry {name}; nothing to update")
            continue
        if taken:
            _out(f"updated {cid} from the library entry {name}:")
            for line in taken:
                _out(f"  {line}")
        if kept:
            _out(f"kept the lines of {cid} that were changed here:")
            for line in kept:
                _out(f"  {line}")
    if (doc.to_yaml(), doc.to_meta()) == before:  # a merge that took nothing records nothing new
        return OK
    for p in [*doc.save(yml), *doc.copied]:
        if p is not None:
            _out(f"wrote {p}")
    return OK


def library_used(args: argparse.Namespace, lib: Library) -> int:
    """`library used`: each connector of the harnesses of the project folder whose sidecar
    `library` names the entry (each entry without ENTRY), with its drift state (R68)."""
    import json

    from hds.library import LibraryError
    from hds.library_users import library_users

    folder = Path(args.project)
    if not folder.is_dir():
        raise LibraryError(f"There is no project folder {folder}.")
    users = library_users(folder, lib, args.entry)
    for path, why in users.problems:
        _err(f"{path.name}: cannot be read: {why}")
    if args.json:
        _out(json.dumps(users.to_dict(), indent=2))
        return FAIL if users.problems else OK
    entries = [args.entry] if args.entry else users.entries()
    shown = folder.resolve().name or str(folder)  # `.` names the folder (HF4-26)
    if not entries:
        _out(f"{shown}: no harness names a library entry")
    for name in entries:
        _out(f"{name}: {users.summary(name)} of {shown}")
        for u in users.of(name):
            _out(f"  {u.harness} {u.connector}: {u.state}")
            for line in u.found:  # what differs, as library update --dry-run says it
                _out(f"    {line}")
    return FAIL if users.problems else OK


def library_update_project(args: argparse.Namespace, lib: Library) -> int:
    """`library update --project DIR ENTRY`: the library version of the entry in each harness
    of the project folder that uses it (R68). A harness with a connector changed here keeps it
    unless `--force` is given; `--dry-run` writes nothing. Each harness is written once, with
    its `.bak`. Code 1 when a harness was left as it was or cannot be read."""
    from hds.library import LibraryError
    from hds.library_users import plan_update, write_update

    if args.connector or args.all:
        raise UsageError("with --project, give the entry only (no connectors, no --all).")
    folder = Path(args.project)
    if not folder.is_dir():
        raise LibraryError(f"There is no project folder {folder}.")
    entry = args.file
    plan = plan_update(folder, lib, entry)
    for path, why in plan.problems:
        _err(f"{path.name}: cannot be read: {why}")
    for harness in plan.same:
        _out(f"{harness}: matches the library entry {entry}; nothing to update")
    if not plan.updates:
        if not plan.same:
            _out(f"{folder}: no harness uses the library entry {entry}")
        return FAIL if plan.problems else OK
    if args.dry_run:
        for item in plan.updates:
            keep = item.ticked or args.force
            verb = "would update" if keep else f"would keep ({item.why}; give --force)"
            _out(f"{item.harness}: {verb} {', '.join(item.connectors)}:")
            for line in item.lines():
                _out(f"  {line}")
        return FAIL if plan.problems else OK
    result = write_update(plan, force=args.force)
    for harness, lines, written in result.updated:
        _out(f"{harness}: updated from the library entry {entry}:")
        for line in lines:
            _out(f"  {line}")
        for p in written:
            _out(f"wrote {p}")
    for harness, why in result.left:
        _out(f"{harness}: left as it was: {why}")
    if result.left:
        n = len(result.left)
        _out(
            f"{n} harness{'' if n == 1 else 'es'} left as {'it was' if n == 1 else 'they were'}; "
            "--force updates a harness changed here"
        )
    return FAIL if result.left or plan.problems else OK


def _import_device(args: argparse.Namespace, folder: Path) -> int:
    """`library import-device`: the device table into the library, with what each direction word
    became and a note for a table without signal names (WALKWIN-02)."""
    from hds.config import load_config, pin_table_words
    from hds.library import import_device

    words, aliases = pin_table_words(load_config(_config_dir(args.config)))
    report: list[str] = []
    notes: list[str] = []
    written = import_device(
        _input(args.table),
        folder,
        args.name,
        replace_device=args.replace,
        words=words,
        aliases=aliases,
        connector=args.connector,
        report=report,
        notes=notes,
    )
    for line in report:  # what each direction word of the team became (R104 TPL-05)
        _out(f"direction word {line}")
    for line in notes:  # signal names under function (WALKWIN-02)
        _err(f"note: {line}")
    for p in written:
        if p is not None:
            _out(f"wrote {p}")
    return OK


def library_devices(args: argparse.Namespace, folder: Path) -> int:
    """`library devices`, `library add-device` and `library import-device`."""
    from hds.config import library_exclude
    from hds.library import add_device, devices, find_device, load_library
    from hds.yaml_writer import HarnessDoc

    if args.action == "import-device":
        return _import_device(args, folder)
    exclude = library_exclude(_config_dir(args.config)) if args.config is not None else ()
    lib = load_library(folder)
    if args.action == "add-device":
        if args.all and args.connector:
            raise UsageError("give --connector or --all, not both.")
        yml = _input(args.file)
        doc = HarnessDoc.load(yml)
        device = find_device(lib, args.device, exclude)
        chosen = device.connectors if args.all else (args.connector or None)
        names = add_device(doc, device, chosen)
        left = [c for c in device.connectors if c in device.excluded and chosen is None]
        saved = [*doc.save(yml), *doc.copied]  # a refused save says so and adds nothing
        _out(f"added {', '.join(names)} from the device {device.name}")
        if left:
            _out(f"left out (exclude of library.json): {', '.join(left)}")
        for p in saved:
            if p is not None:
                _out(f"wrote {p}")
        return OK
    found = devices(lib, exclude)
    for d in found:
        count = f"{len(d.connectors)} connector" + ("" if len(d.connectors) == 1 else "s")
        _out(f"{d.name}: {count}" if d.connectors else f"{d.name}: no connector yet")
        for e in d.entries:
            what = ", ".join(x for x in (e.type, e.subtype) if x) or "no type"
            pins = f"{len(e.pins)} pin" + ("" if len(e.pins) == 1 else "s")
            interface = interface_text(e.connector_meta.interface)
            parts = [what, pins, *([f"interface {interface}"] if interface else [])]
            flag = " (excluded)" if e.connector in d.excluded else ""
            _out(f"  {e.connector}: {'; '.join(parts)}{flag}")
    if not found:
        _out(f"{folder}: the library has no devices")
    for path, why in lib.problems:
        _err(f"{path.name}: cannot be read: {why}")
    return FAIL if lib.problems else OK


def library_kicad(args: argparse.Namespace) -> int:
    """`library import-kicad`: list the connector parts of a KiCad netlist (`--list`), or write
    the chosen ones (`--connector`, `--all`, default: the parts that start ticked) as a device."""
    from hds.config import library_exclude, library_kicad
    from hds.library import (
        import_kicad,
        kicad_default_selection,
        kicad_unticked_reason,
        read_kicad_netlist,
    )

    if args.all and args.connector:
        raise UsageError("give --connector or --all, not both.")
    config = _config_dir(args.config)
    settings = library_kicad(config)
    exclude = library_exclude(config)
    netlist = _input(args.netlist)
    if args.list:
        board = read_kicad_netlist(netlist, settings)
        title = board.title or "no title"
        _out(f"{netlist.name}: {title}; {_count_of(len(board.connectors), 'connector part')}")
        for c in board.connectors:
            why = kicad_unticked_reason(c, settings, exclude)
            ticked = "yes" if why is None else f"no ({why})"
            _out(
                f"  {c.ref}: ticked {ticked}; value {c.value or '-'}; "
                f"footprint {c.footprint or '-'}; {_count_of(len(c.pins), 'pin')}"
            )
        return OK
    if not args.name:
        raise UsageError("give the device name: --name NAME.")
    if args.dir is None and args.config is None:
        raise UsageError("give the library folder: --dir DIR, or --config DIR with library.json.")
    folder = _library_dir(args)
    refs: list[str] | None = args.connector or None
    board = read_kicad_netlist(netlist, settings)
    if args.all:
        refs = [c.ref for c in board.connectors]
    written = import_kicad(
        netlist,
        folder,
        args.name,
        refs=refs,
        settings=settings,
        exclude=exclude,
        replace_device=args.replace,
    )
    chosen = refs if refs is not None else kicad_default_selection(board, settings, exclude)
    order = [c.ref for c in board.connectors if c.ref in chosen]
    _out(f"imported {', '.join(order)} from {netlist.name} as the device {args.name}")
    left = [c.ref for c in board.connectors if c.ref not in chosen]
    if left:
        _out(f"left out: {', '.join(left)}")
    for p in written:
        if p is not None:
            _out(f"wrote {p}")
    return OK


def library_templates(args: argparse.Namespace, folder: Path) -> int:
    """`library import-templates`: the part templates of the tool into the library."""
    from hds.tool_import import import_tool_templates

    source = Path(args.templates)
    if not source.exists():
        raise FileNotFoundError(f"There is no templates file or folder {source}.")
    notes: list[str] = []
    written = import_tool_templates(
        source, folder, replace=args.replace, notes=notes, by_position=args.by_position
    )
    for note in notes:
        _out(f"note: {note}")
    for p in written:
        _out(f"wrote {p}")
    return OK


def add_library_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `library` and its actions."""
    p = sub.add_parser(
        "library", help="list, add and save connectors and devices of a connector library"
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)

    def lib_args(q: argparse.ArgumentParser) -> None:
        g = q.add_mutually_exclusive_group(required=True)
        g.add_argument("--dir", metavar="DIR", help="the library folder")
        g.add_argument(
            "--config", metavar="DIR", help="the config folder; its library.json names the folder"
        )

    q = acts.add_parser("list", help="list the connectors, cables and devices of the library")
    q.add_argument("search", nargs="?", help="list only the entries that match these words")
    q.add_argument(
        "--search",
        dest="search_text",
        metavar="TEXT",
        help="the same as SEARCH: a name or a part number (pn, mpn, part_id)",
    )
    lib_args(q)
    q = acts.add_parser(
        "add", help="add a library connector or cable to a harness (next free name)"
    )
    q.add_argument("entry", help="the entry name (NAME, or NAME:ITEM)")
    q.add_argument("file", help="the WireViz .yml file to change")
    lib_args(q)
    q = acts.add_parser(
        "update",
        help="take the library version of a connector added from the library (library-drift)",
    )
    q.add_argument(
        "file",
        help="the WireViz .yml file to change; with --project, the library entry to update",
    )
    q.add_argument(
        "connector",
        nargs="*",
        help="the connectors; the sidecar library of each names its entry",
    )
    lib_args(q)
    q.add_argument(
        "--project",
        metavar="DIR",
        help="update the entry FILE in each harness of the project folder DIR that uses it",
    )
    q.add_argument(
        "--dry-run",
        action="store_true",
        help="with --project: say what the update would change and write nothing",
    )
    q.add_argument(
        "--all",
        action="store_true",
        help="update each connector whose sidecar names a library entry",
    )
    q.add_argument(
        "--force",
        action="store_true",
        help="take the library version also when the connector was changed in the harness "
        "since the add (sidecar library_hash); without it the update lists what it would "
        "overwrite and changes nothing",
    )
    q.add_argument(
        "--merge",
        action="store_true",
        help="take only the lines that changed in the library since the add and keep the lines "
        "changed in the harness (also where both sides changed); needs the sidecar "
        "library_sections, which an add or update since 6.38 writes",
    )
    q = acts.add_parser(
        "used", help="list the harnesses of a project that use a library entry, with their state"
    )
    q.add_argument("entry", nargs="?", help="the entry name (default: each entry used)")
    q.add_argument(
        "--project", metavar="DIR", default=".", help="the project folder (default: this folder)"
    )
    lib_args(q)
    q.add_argument("--json", action="store_true", help="print JSON")
    q = acts.add_parser("save", help="save a connector or cable of a harness to the library")
    q.add_argument("file", help="the WireViz .yml file")
    q.add_argument("item", help="the connector or cable to save")
    lib_args(q)
    q.add_argument("--name", help="the entry name (default: the connector name)")
    q.add_argument("--replace", action="store_true", help="replace an entry of that name")
    q = acts.add_parser("devices", help="list the devices of the library and their connectors")
    lib_args(q)
    q = acts.add_parser(
        "add-device", help="add the connectors of a device to a harness (DEVICE_CONNECTOR)"
    )
    q.add_argument("file", help="the WireViz .yml file to change")
    q.add_argument("device", help="the device name (the name of its entry file)")
    lib_args(q)
    q.add_argument(
        "--connector",
        action="append",
        metavar="ID",
        help="add this connector of the device, also an excluded one (repeatable)",
    )
    q.add_argument("--all", action="store_true", help="add every connector, also the excluded ones")
    q = acts.add_parser(
        "import-device", help="write a device from a table (CSV or .ods) to the library"
    )
    q.add_argument("table", help="the device table (.csv in UTF-8, or .ods: its first sheet)")
    q.add_argument("--name", required=True, help="the device name (the entry file name)")
    q.add_argument(
        "--connector",
        metavar="ID",
        help="the connector of a table without the column connector (one pin table per connector)",
    )
    lib_args(q)
    q.add_argument("--replace", action="store_true", help="replace a device of that name")
    q = acts.add_parser(
        "import-kicad", help="write the connectors of a KiCad netlist to the library as a device"
    )
    q.add_argument("netlist", help="the KiCad netlist (.net, S-expression, KiCad 5 to 9)")
    q.add_argument("--name", help="the device name (the entry file name)")
    q.add_argument(
        "--connector",
        action="append",
        metavar="REF",
        help="import this connector part (repeatable); default: the parts that start ticked",
    )
    q.add_argument("--all", action="store_true", help="import every connector part")
    q.add_argument("--list", action="store_true", help="list the connector parts and write nothing")
    q.add_argument("--replace", action="store_true", help="replace a device of that name")
    q.add_argument("--dir", "--library", dest="dir", metavar="DIR", help="the library folder")
    q.add_argument(
        "--config",
        metavar="DIR",
        help="the config folder: its library.json gives the folder, exclude and kicad",
    )
    q = acts.add_parser(
        "import-templates",
        help="write the part templates of the tool format (connectors, cables) to the library",
    )
    q.add_argument(
        "templates", metavar="FILE", help="a templates file of the tool, or its templates folder"
    )
    lib_args(q)
    q.add_argument("--replace", action="store_true", help="replace entries of the same name")
    q.add_argument(
        "--by-position",
        action="store_true",
        help="read a pinlevel or pinfunction list with another number of values than pins in "
        "the order of the pins (without it, such a list is not written)",
    )
    p.set_defaults(fn=cmd_library)

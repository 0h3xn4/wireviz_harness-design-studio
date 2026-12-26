# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command `wires`: the wire list of a harness, and the sheets of a project folder (the
connection list, the bench sheets, the trace matrix, the interface changes and the parts
list)."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from pathlib import Path

from hds.cli.base import FAIL, OK, PROG, USAGE, UsageError, _config_dir, _err, _input, _out


def cmd_project_wires(args: argparse.Namespace) -> int:
    """`wires --project DIR`: the connection list of the harnesses of a folder (the box pins
    that they reach), as TSV on the standard output or written with `--export`; `--format json`
    gives the interfaces between the devices (`hds.interfaces`) as JSON instead. An `.ods`
    export holds the sheets *Connections*, *Interfaces*, *Devices*, *Mate*, *Chain test* and *Free
    pins* (R154). Code 1 when a box pin is
    reached by two harness connectors. Writes nothing next to the harnesses."""
    from hds.connection_list import load_views
    from hds.free_pins import free_pins_summary
    from hds.interfaces import read_interfaces, write_project
    from hds.mate_sheet import chain_summary, mate_summary, unknown_mates

    if args.file is not None:
        raise UsageError("Give a harness file or --project DIR, not both.")
    if args.signal is not None or args.device is not None:
        return project_signal(args) if args.signal is not None else project_device(args)
    if args.link is not None:
        return project_link(args)
    if args.parts is not None:
        return project_parts(args)
    if args.model is not None and args.mate is None:
        raise UsageError(
            "--model goes with --mate or --parts (the sheet or the parts list of one model)."
        )
    if args.trace is not None:
        return project_trace(args)
    if args.import_ is not None or args.config is not None:
        raise UsageError("--project lists the connections; it goes with --export only.")
    if args.since is not None:
        if args.mate is not None:
            raise UsageError("--since lists the changes; it does not go with --mate.")
        return project_changes(args)
    if args.mate is not None:
        return project_mate(args)
    if args.export and args.format is not None:
        want = ".json" if args.format == "json" else ".tsv"
        if Path(args.export).suffix.lower() != want:
            raise UsageError(
                f"--format {args.format} goes with an --export file {want}, or with no --export "
                "(the suffix of the file chooses its format)."
            )
    result = read_interfaces(args.project)
    if args.export:
        written = _bench_write(args, lambda force: write_project(result, args.export, force))
        if written is None:
            return FAIL
        _out(f"wrote {written}")
        _out(result.summary())
        if Path(args.export).suffix.lower() == ".ods":
            _out(mate_summary(result.mate))
            _out(chain_summary(result.chain))
            _out(free_pins_summary(result.free))
            for line in unknown_mates(args.project, load_views(args.project)):
                _err(line)  # a mistyped mates_device is on no Mate sheet (HF4-20)
    else:
        sys.stdout.write(result.json() if args.format == "json" else result.connections.tsv())
        _err(result.summary())
    for claim in result.connections.claims:
        _err(f"claimed: {claim.text()}")
    return OK if result.ok else FAIL


def _bench_write(args: argparse.Namespace, write: Callable[[bool], Path]) -> Path | None:
    """Write a file with bench sheets (*Mate*, *Chain test*). A file that holds filled-in bench
    rows is replaced only with `--force`, and its old content is kept as
    `<stem>.results-<date>` (HF4-01). None when it was refused (the reason is printed)."""
    from hds.mate_sheet import BenchRecordsError, bench_records
    from hds.ods import copy_name

    out = Path(args.export)
    kept = copy_name(out) if bench_records(out) != 0 else None  # the name the writer keeps
    try:
        written = write(bool(args.force))
    except BenchRecordsError as exc:
        _err(f"{PROG} wires: {exc}")
        _err(
            f"{PROG} wires: give --force to replace it; the old file with its bench rows is "
            f"then kept as {exc.copy.name}."
        )
        return None
    if kept is not None and kept.is_file():
        _out(f"kept a copy of the old file as {kept}")
    return written


def project_mate(args: argparse.Namespace) -> int:
    """`wires --project DIR --mate DEVICE`: the safe-to-mate sheet of one unit
    (`hds.mate_sheet`, roadmap R52): each pin of each box connector of DEVICE that a harness
    reaches, with `Expected` left `to fill in`. TSV on the standard output, or written with
    `--export` (`.ods` with the one sheet *Mate*, `.tsv` or `.csv`). `--model MODEL`: only the
    harnesses of that kind and those without a kind (HF5-09). Code 1 when a box pin of DEVICE
    is reached by two harness connectors of one kind, 2 for a device that no box connector
    names."""
    from hds.connection_list import ProjectNets, connection_list, load_views
    from hds.mate_sheet import (
        box_pin_lists,
        mate_devices,
        mate_rows,
        mate_summary,
        mate_text,
        unknown_mates,
        write_mate,
    )

    if args.format is not None:
        raise UsageError("--mate writes TSV, or a .tsv, .csv or .ods file with --export.")
    suffix = Path(args.export).suffix.lower() if args.export else ""
    if args.export and suffix not in (".ods", ".tsv", ".csv"):
        raise UsageError(f"{Path(args.export).name}: --mate writes an .ods, .tsv or .csv file.")
    views = load_views(args.project)
    project = ProjectNets(views)
    result = connection_list(args.project, views, project)
    devices = mate_devices(result)
    if args.mate not in devices:
        known = ", ".join(devices) if devices else "none (no sidecar gives mates_device)"
        raise UsageError(
            f"No box connector of the folder mates the device {args.mate!r} (the names are "
            f"exact). The devices: {known}."
        )
    model = args.model
    rows = mate_rows(result, project, args.mate, model, box_pin_lists(args.project))
    unknown = unknown_mates(args.project, views)
    if args.export:
        title = f"Mate {args.mate}: {result.folder.resolve().name}"
        out = _bench_write(args, lambda force: write_mate(rows, title, args.export, force))
        if out is None:
            return FAIL
        _out(f"wrote {out}")
        _out(mate_summary(rows))
    else:
        sys.stdout.write(mate_text(rows))
        _err(mate_summary(rows))
    for line in unknown:  # a mistyped mates_device is on no Mate sheet (HF4-20)
        _err(line)
    claims = [
        k
        for k in result.claims
        if k.device == args.mate and (model is None or k.kind in (model, None))
    ]
    for claim in claims:
        _err(f"claimed: {claim.text()}")
    return FAIL if claims else OK


def _alone(args: argparse.Namespace, what: str, allowed: tuple[str, ...]) -> None:
    """Refuse the options that do not go with `what` (`--signal`, `--device`, `--link`)."""
    given = (
        ("--import", args.import_), ("--since", args.since), ("--trace", args.trace),
        ("--mate", args.mate), ("--parts", args.parts), ("--model", args.model),
        ("--config", args.config), ("--signal", args.signal), ("--device", args.device),
        ("--link", args.link),
        ("--export", args.export), ("--format", args.format),
        ("--force", args.force or None),
    )  # fmt: skip
    for name, value in given:
        if value is not None and name != what and name not in allowed:
            raise UsageError(f"{what} does not go with {name}.")


def project_signal(args: argparse.Namespace) -> int:
    """`wires --project DIR --signal NAME`: every wire of the harnesses of the folder that
    carries the signal NAME (`hds.signal_rows`, roadmap R169), case ignored, `*` for any text
    and `?` for one character: the signal, the harness and its kind, the wire and both ends
    (through matched inline pairs). TSV on the standard output, or JSON with `--format json`.
    Code 0 when a wire carries it, 1 when none does (or a harness cannot be read)."""
    from hds.connection_list import load_views
    from hds.signal_rows import (
        find_signal,
        signal_json,
        signal_near,
        signal_rows,
        signal_summary,
        signal_text,
    )

    _alone(args, "--signal", ("--format",))
    if not args.signal.strip():
        raise UsageError("--signal needs a name, such as +28V_OBC or 'CAN*'.")
    every = signal_rows(load_views(args.project))
    rows = find_signal(every, args.signal)
    if args.format == "json":
        sys.stdout.write(signal_json(args.signal, rows))
    elif rows:  # the heading row only above a row (CHKF-08)
        sys.stdout.write(signal_text(rows))
    near = signal_near(every, args.signal) if not rows else []
    _err(signal_summary(args.signal, rows, near))
    return OK if rows else FAIL


def project_device(args: argparse.Namespace) -> int:
    """`wires --project DIR --device OBC`: every pin of each box connector of the device and
    where it goes (`hds.device_pins`, the rows of the window Pins of OBC…, roadmap R171): TSV on
    the standard output (from the heading row), or written with `--export FILE`
    (`.ods` with the title line above the heading row; `.csv` or `.tsv` start with the heading
    row, CHKF-10). A device name in other case is taken when one device has it (CHKF-09).
    Code 0; 2 for a device that the folder does not know."""
    from hds.device_pins import (
        EXPORT_SUFFIXES,
        device_pins_summary,
        device_pins_text,
        device_pins_title,
        read_project_pins,
        write_device_pins,
    )

    _alone(args, "--device", ("--export",))
    if args.export and Path(args.export).suffix.lower() not in EXPORT_SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: --device writes an .ods, .csv or .tsv file.")
    pins = read_project_pins(args.project)
    devices = pins.devices()
    twins = [d for d in devices if d.casefold() == args.device.casefold()]
    if args.device not in devices and len(twins) == 1:
        _err(f"note: {args.device} is taken as the device {twins[0]} (the names are exact).")
        args.device = twins[0]
    if args.device not in devices:
        known = ", ".join(devices) if devices else "none (no block or sidecar names a device)"
        raise UsageError(
            f"The folder knows no device {args.device!r} (the names are exact). The devices: "
            f"{known}."
        )
    rows = pins.of(args.device)
    folder = Path(args.project).resolve().name
    title = device_pins_title(args.device, folder, len(rows), len(rows))
    if args.export:
        _out(f"wrote {write_device_pins(rows, title, args.device, args.export)}")
        _out(device_pins_summary(args.device, rows))
    else:
        sys.stdout.write(device_pins_text(rows))
        _err(device_pins_summary(args.device, rows))
    return OK


def project_link(args: argparse.Namespace) -> int:
    """`wires --project DIR --link IF-5`: the pins of one link of the block diagram as the
    harnesses build it (`hds.link_pins`, the rows of the window Pins of IF-5…, roadmap R202):
    per model, the box connector and pin at both blocks, the signal, the line of the interface
    type, the harness and the wires, and the lines that no wire carries. TSV on the standard
    output (from the heading row), JSON with `--format json`, or written with `--export FILE`
    (`.ods` with the title line above the heading row; `.csv` or `.tsv` start with the heading
    row, CHKF-10). `--model` keeps one model. An id in other case is taken when one link has
    it. Code 0; 2 for a link that the diagram does not hold; 1 for a folder without a diagram
    (or with errors in it), and 1 after the rows when a harness cannot be read: the rows of the
    others are written, and the summary names it, as a pin that it carries is missing (CHKH-10).
    """
    from hds.block_verify import verify
    from hds.connection_list import load_views, readable_views
    from hds.link_pins import (
        EXPORT_SUFFIXES,
        link_id,
        link_pins,
        link_pins_text,
        link_pins_title,
        read_diagram,
        write_link_pins,
    )

    _alone(args, "--link", ("--export", "--format", "--model"))
    if args.export and Path(args.export).suffix.lower() not in EXPORT_SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: --link writes an .ods, .csv or .tsv file.")
    if args.export and args.format is not None:
        raise UsageError("--format goes with no --export (the suffix of the file chooses).")
    diagram = read_diagram(args.project)
    iid = link_id(diagram, args.link)
    if iid is None:
        known = ", ".join(i.id for i in diagram.interfaces) or "none"
        raise UsageError(
            f"The block diagram has no link {args.link!r} (the ids are exact). The links: {known}."
        )
    if iid != args.link:
        _err(f"note: {args.link} is taken as the link {iid} (the ids are exact).")
    views, unread = readable_views(args.project)
    if not views and not unread:
        views = load_views(args.project)  # raises: no folder, or no .yml file in it
    pins = link_pins(diagram, verify(diagram, views), views, iid, unread=unread)
    pins = pins.of_model(args.model)
    rows = pins.rows
    code = 1 if unread else OK
    if args.export:
        folder = Path(args.project).resolve().name
        title = link_pins_title(pins, folder, len(rows), len(rows))
        _out(f"wrote {write_link_pins(pins, rows, title, args.export)}")
        _out(pins.summary())
        return code
    sys.stdout.write(pins.json() if args.format == "json" else link_pins_text(pins, rows))
    _err(pins.summary())
    return code


def project_parts(args: argparse.Namespace) -> int:
    """`wires --project DIR --parts FILE [--model MODEL]`: the parts list of the folder
    (`hds.project_parts`, roadmap R99): the WireViz BOM rows of all harnesses added up per part
    number, written to FILE (`.ods`, `.csv` or `.json`). Code 0 when it is written."""
    from hds.project_parts import SUFFIXES, read_parts, write_parts

    for value, name in ((args.import_, "--import"), (args.export, "--export"),
                        (args.since, "--since"), (args.format, "--format"),
                        (args.mate, "--mate"), (args.trace, "--trace"),
                        (args.config, "--config")):  # fmt: skip
        if value is not None:
            raise UsageError(f"--parts writes the parts list; it does not go with {name}.")
    if Path(args.parts).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.parts).name}: --parts writes an .ods, .csv or .json file.")
    result = read_parts(args.project, args.model)
    _out(f"wrote {write_parts(result, args.parts)}")
    _out(result.summary())
    for note in result.notes:
        _err(note)
    return OK


def project_trace(args: argparse.Namespace) -> int:
    """`wires --project DIR --trace FILE`: the requirement trace matrix of the harnesses of a
    folder (`hds.trace`), written to FILE (`.ods`, `.tsv` or `.csv`), with the known requirement
    IDs of `config/requirements.csv` (of `--config DIR`, default `config/` in the folder). Code 0
    when it is written; the summary says how many known requirements are not traced."""
    from hds.trace import SUFFIXES, read_trace, write_trace

    for value, name in ((args.import_, "--import"), (args.export, "--export"),
                        (args.since, "--since"), (args.format, "--format"),
                        (args.mate, "--mate")):  # fmt: skip
        if value is not None:
            raise UsageError(f"--trace writes the trace matrix; it does not go with {name}.")
    if Path(args.trace).suffix.lower() not in SUFFIXES:
        name = Path(args.trace).name
        raise UsageError(f"{name}: --trace writes an .ods, .tsv, .csv or .json file.")
    result = read_trace(args.project, _config_dir(args.config) if args.config else None)
    _out(f"wrote {write_trace(result, args.trace)}")
    _out(result.summary())
    return OK


def project_changes(args: argparse.Namespace) -> int:
    """`wires --project DIR --since REV`: the interfaces and the box pins of the folder that
    were added, removed or changed since the Git revision REV (`hds.interface_changes`), as text
    or written with `--export` (`.ods` or `.txt`). Code 0 when nothing changed, 1 for changes, 2
    for wrong use or a folder or revision that it cannot read (as `diff`)."""
    from hds.interface_changes import SUFFIXES, read_changes, write_changes

    if args.format is not None:
        raise UsageError(
            "--since writes text, or an .ods or .txt file with --export; not --format."
        )
    if args.export and Path(args.export).suffix.lower() not in SUFFIXES:
        raise UsageError(f"{Path(args.export).name}: --since writes an .ods or .txt file.")
    try:
        result = read_changes(args.project, args.since)
    except (OSError, ValueError) as exc:  # 1 means "changed", so a read error is 2
        _err(f"{PROG} wires: {exc}")
        return USAGE
    if args.export:
        _out(f"wrote {write_changes(result, args.export)}")
    sys.stdout.write(result.text())
    return FAIL if result.changed else OK


def cmd_wires(args: argparse.Namespace) -> int:
    from hds.config import load_config, signal_map
    from hds.wires_io import apply_rows, export_wires, read_wires, rename_signals
    from hds.yaml_writer import HarnessDoc

    if args.project is not None:
        return cmd_project_wires(args)
    if args.file is None:
        raise UsageError("Give the harness file, or --project DIR for the connection list.")
    if args.format is not None:
        raise UsageError("--format goes with --project only.")
    if args.since is not None:
        raise UsageError("--since goes with --project only (the interface changes of a folder).")
    if args.trace is not None:
        raise UsageError("--trace goes with --project only (the trace matrix of a folder).")
    if args.mate is not None or args.model is not None:
        raise UsageError("--mate goes with --project only (the safe-to-mate sheet of a unit).")
    if args.signal is not None:
        raise UsageError("--signal goes with --project only (a signal in every harness).")
    if args.device is not None:
        raise UsageError("--device goes with --project only (the pins of a device).")
    if args.link is not None:
        raise UsageError("--link goes with --project only (the pins of a link of the diagram).")
    if args.parts is not None:
        raise UsageError("--parts goes with --project only (the parts list of a folder).")
    if not (args.import_ or args.export):
        raise UsageError("Give --import FILE or --export FILE.")
    yml = _input(args.file)
    if args.export and args.config:
        raise UsageError("--config goes with --import (the signal map renames imported signals).")
    doc = HarnessDoc.load(yml)
    if args.export:
        out = export_wires(doc, args.export)
        _out(f"wrote {out} ({len(doc.wires())} wires)")
        return OK
    config = load_config(_config_dir(args.config), doc.meta.harness.kind)
    names = signal_map(config)
    rows, renames = rename_signals(read_wires(_input(args.import_)), names)
    for line in renames:
        _out(f"renamed: {line}")
    result = apply_rows(doc, rows, config.types)  # the pigtail colour codes (R94)
    if not result.ok:
        for p in result.problems:
            _err(p)
        _err(f"{yml.name} is not changed: fix the rows above and import again.")
        return FAIL
    _out(f"{result.added} wires added, {result.updated} changed")
    for line in result.cables:  # each wire of the cable takes it (CHK-B11)
        _out(f"cable {line} (all its wires)")
    if result.filled:
        _out(f"{result.filled} wire colours filled in from the pigtail colour codes")
    if not (result.added or result.updated or result.filled or result.cables):
        _out(f"{yml.name} is not changed: it already holds these values.")
        return OK
    for written in doc.save(yml):
        if written is not None:
            _out(f"wrote {written}")
    return OK


def add_wires_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `wires`: the wire list of a harness or of a project folder."""
    p = sub.add_parser(
        "wires",
        help="import or export the wire list of a harness; list the box pins of a folder",
    )
    p.add_argument("file", nargs="?", help="the WireViz .yml file")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--import", dest="import_", metavar="FILE", help=".csv, .tsv, .xlsx or .ods")
    g.add_argument(
        "--export", metavar="FILE", help=".csv or .tsv (with --project also .ods or .json)"
    )
    p.add_argument(
        "--project",
        metavar="DIR",
        help="list the box pins that the harnesses of this folder reach (connection list)",
    )
    p.add_argument(
        "--format",
        choices=("tsv", "json"),
        help="with --project: the connection list as TSV (default) or the interfaces between "
        "the devices as JSON",
    )
    p.add_argument(
        "--since",
        metavar="REV",
        help="with --project: list the interfaces and box pins that changed since this Git "
        "revision (a tag, branch or commit)",
    )
    p.add_argument(
        "--trace",
        metavar="FILE",
        help="with --project: write the requirement trace matrix (sidecar reqs, built by, test "
        "results) to .ods, .tsv, .csv or .json",
    )
    p.add_argument(
        "--mate",
        metavar="DEVICE",
        help="with --project: the safe-to-mate sheet of one device (its box pins with Expected "
        "left to fill in) as TSV, or written with --export to .ods, .tsv or .csv",
    )
    p.add_argument(
        "--signal",
        metavar="NAME",
        help="with --project: every wire of every harness that carries this signal (case "
        "ignored, * for any text, ? for one character) as TSV, or JSON with --format json",
    )
    p.add_argument(
        "--device",
        metavar="DEVICE",
        help="with --project: every pin of the device and where it goes (the rows of Pins of "
        "DEVICE…) as TSV, or written with --export to .ods, .csv or .tsv",
    )
    p.add_argument(
        "--link",
        metavar="ID",
        help="with --project: the pins of one link of the block diagram as the harnesses build "
        "it (the rows of Pins of ID…) as TSV, JSON with --format json, or written with --export "
        "to .ods, .csv or .tsv",
    )
    p.add_argument(
        "--parts",
        metavar="FILE",
        help="with --project: write the parts list (the WireViz BOM rows of all harnesses "
        "added up per part number, with Generic) to .ods, .csv or .json",
    )
    p.add_argument(
        "--model",
        metavar="MODEL",
        help="with --mate, --parts or --link: only the harnesses of this kind (FM, EM, "
        "Flatsat, ...) and those without a kind (default: all)",
    )
    p.add_argument(
        "--force",
        action="store_true",
        help="with --project --export: replace a file whose Mate or Chain test sheet holds "
        "filled-in rows (a dated copy of it is kept)",
    )
    p.add_argument(
        "--config",
        help="the config folder: its naming.json renames imported signals; with --trace its "
        "requirements.csv lists the known requirement IDs (default: config/ in DIR)",
    )
    p.set_defaults(fn=cmd_wires)

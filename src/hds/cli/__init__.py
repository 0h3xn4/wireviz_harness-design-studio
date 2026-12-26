# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The command line `harness-design-studio` (short alias: `hds`).

    harness-design-studio render <file.yml> [-o DIR] [--format svg,png,html,tsv]
    harness-design-studio drc <file.yml> [--meta PATH] [--config DIR] [--json]
                              [--connector-hash ID | --release [--since REV]]
    harness-design-studio drc --project DIR [--config DIR] [--outputs DIR] [--release]
                              [--json | --export FILE]
    harness-design-studio plan <file.yml> [--meta PATH] [--config DIR] [-o out.ods]
    harness-design-studio export <file.yml> [--meta PATH] [--config DIR] [-o DIR] [--check]
                                 [--strict] [--release] [--force] [--pdf] [--overview-pdf]
                                 [--labels] [--paper A0|A1|A2|A3|A4]
    harness-design-studio config <dir> [--apply-profile NAME [--reviewed]]
                                 [--add-family-pattern FAMILY PATTERN]...
    harness-design-studio config <dir> [--set FILE.KEY VALUE]... [--unset FILE.KEY]...
    harness-design-studio import-parts <file> --config <dir>
    harness-design-studio parts replace OLD NEW --project DIR [--manufacturer M] [--pn PN]
                                        [--dry-run]
    harness-design-studio rename-signal OLD NEW --project DIR [--dry-run]
    harness-design-studio wires <file.yml> (--import FILE [--config DIR] | --export FILE)
    harness-design-studio wires --project DIR [--export FILE] [--format tsv|json]
    harness-design-studio wires --project DIR --since REV [--export FILE.ods|FILE.txt]
    harness-design-studio wires --project DIR --trace FILE [--config DIR]
    harness-design-studio wires --project DIR --mate DEVICE [--export FILE]
    harness-design-studio wires --project DIR --parts FILE [--model MODEL]
    harness-design-studio schema [--out DIR]
    harness-design-studio diff OLD NEW | --rev REV <file.yml> [--format text|json]
    harness-design-studio diff --project DIR --rev REV [--format text|json]
                               [--export FILE.ods|FILE.csv|FILE.txt]
    harness-design-studio verify <file.yml> --against ICD [--meta PATH] [--config DIR]
                                 [--format text|json]
    harness-design-studio changes <file.yml> [--json] | --suggest REV
    harness-design-studio changes <file.yml> --add [VERSION] --text TEXT [--by NAME]
                                  [--date YYYY-MM-DD] [--revision REV] [--sheets SHEETS]
    harness-design-studio library list (--dir DIR | --config DIR) [SEARCH] [--search TEXT]
    harness-design-studio library add ENTRY <file.yml> (--dir DIR | --config DIR)
    harness-design-studio library update <file.yml> CONNECTOR (--dir DIR | --config DIR)
                                         [--force]
    harness-design-studio library update --project DIR ENTRY (--dir DIR | --config DIR)
                                         [--dry-run] [--force]
    harness-design-studio library used [ENTRY] [--project DIR] (--dir DIR | --config DIR)
                                       [--json]
    harness-design-studio library save <file.yml> ITEM (--dir DIR | --config DIR)
                                       [--name NAME] [--replace]
    harness-design-studio library devices (--dir DIR | --config DIR)
    harness-design-studio library add-device <file.yml> DEVICE (--dir DIR | --config DIR)
                                       [--connector ID]... [--all]
    harness-design-studio library import-device TABLE.csv|TABLE.ods --name NAME
                                       (--dir DIR | --config DIR) [--replace]
    harness-design-studio library import-kicad NETLIST.net --name NAME [--connector REF]...
                                       [--all] [--list] [--replace] [--dir DIR] [--config DIR]
    harness-design-studio library import-templates FILE|FOLDER (--dir DIR | --config DIR)
                                       [--replace] [--by-position]
    harness-design-studio import-tool HARNESS.yaml [--templates FILE|FOLDER]... -o OUT.yml
                                       [--without-templates] [--by-position] [--length-unit m|mm]
                                       [--dry-run] [--replace-sidecar]
    harness-design-studio import-tool HARNESS.yaml... | FOLDER -o OUT_FOLDER [options as above]
    harness-design-studio blocks check [DIR] [--config DIR] [--json]
    harness-design-studio blocks list [DIR] [--export FILE] [--json]
    harness-design-studio blocks export [DIR] [--svg] [--png] [--pdf] [--paper A3|A4] [-o OUT]
                                       [--subsystem NAME] [--mark-changes REV]
    harness-design-studio blocks verify [DIR] [--model MODEL] [--json] [--tie [--dry-run]]
    harness-design-studio blocks diff [DIR] --since REV [--export FILE.ods|FILE.txt]
    harness-design-studio gui [file]

Every diagram, BOM and HTML page comes from `wireviz.parse()`; the rules (`hds.drc`) and the
harness plan (`hds.ods`) read the harness through `hds.adapter`. The block diagram of a project
(`blocks`, `system.blocks.yaml`) is the one model that is not a harness (`hds.blocks`); it never
writes into a harness.

Exit codes: 0 done, 1 findings or an error, 2 wrong use of the command. `diff` gives 0 for
equal harnesses, 1 for different ones and 2 for wrong use or a file that it cannot read; `verify`
gives 0 when the harness matches the ICD, 1 for differences and 2 in the same cases. `wires
--project` gives 1 when a box pin is reached by two harness connectors (with `--mate`: a box pin
of that device); with `--since` it gives
0 when no interface or box pin changed, 1 for changes and 2 as `diff`. `drc --project` gives 1
when a harness has an open error (with `--release`: a release blocker) or cannot be read.
`blocks check` and `blocks verify` give 1 when the block diagram has an error; `blocks verify`
also when a harness of the folder cannot be read or a harness that implements an interface
(`harness.implements`) has a problem with it (an open interface is work to do, not a fault).
`blocks diff --since` gives 0 when no subsystem, block or interface changed, 1 for changes and 2
as `diff`. `diff --project` gives 0 when nothing in the project changed, 1 for changes and 2 as
`diff` (also for a folder that is not in a Git repository)."""

from __future__ import annotations

import argparse
import codecs
import importlib
import sys
from collections.abc import Sequence

import hds
from hds.cli.base import BARE_LENGTHS, FAIL, OK, PROG, USAGE, UsageError, _err, _input
from hds.cli.blocks_commands import add_blocks_parser
from hds.cli.changes_commands import add_changes_parser
from hds.cli.config_commands import add_config_parsers
from hds.cli.harness_commands import add_compare_parsers, add_harness_parsers
from hds.cli.import_commands import add_import_tool_parser
from hds.cli.library_commands import add_library_parser
from hds.cli.parts_commands import add_parts_parser
from hds.cli.signal_commands import add_rename_connector_parser, add_rename_signal_parser
from hds.cli.types_commands import add_standard_parser, add_types_parser
from hds.cli.wires_commands import add_wires_parser
from hds.export import DEFAULT_FORMATS, RENDER_FORMATS, render_files, use_local_dot, wireviz_problem
from hds.gui import QT_MISSING

# the exit codes and the names that scripts and tests import from `hds.cli`
__all__ = [
    "BARE_LENGTHS",
    "DEFAULT_FORMATS",
    "FAIL",
    "OK",
    "RENDER_FORMATS",
    "USAGE",
    "build_parser",
    "main",
    "render_files",
]


def _version() -> str:
    from wireviz import __version__ as wv

    return f"{PROG} {hds.__version__} (WireViz {wv})"


def cmd_gui(args: argparse.Namespace) -> int:
    argv: list[str] = []
    if args.file:
        argv.append(str(_input(args.file)))
    try:
        app = importlib.import_module("hds.gui.app")
    except ImportError as exc:
        _err(QT_MISSING.format(exc=exc))
        return USAGE
    gui_main = getattr(app, "main", None)
    if not callable(gui_main):
        _err("The Workbench cannot start: hds.gui.app has no main().")
        return USAGE
    return int(gui_main(argv) or 0)  # empty workspace unless a file is given


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog=PROG, description="Harness Design Studio on the WireViz core (works offline)."
    )
    ap.add_argument("--version", action="version", version=_version())
    sub = ap.add_subparsers(dest="command", metavar="command")
    add_harness_parsers(sub)
    add_config_parsers(sub)
    add_wires_parser(sub)
    add_compare_parsers(sub)
    add_changes_parser(sub)
    add_library_parser(sub)
    add_parts_parser(sub)
    add_import_tool_parser(sub)
    add_blocks_parser(sub)
    add_rename_connector_parser(sub)
    add_rename_signal_parser(sub)
    add_types_parser(sub)
    add_standard_parser(sub)

    p = sub.add_parser("gui", help="open the Workbench (empty unless a file is given)")
    p.add_argument("file", nargs="?", help="a WireViz .yml file to open")
    p.set_defaults(fn=cmd_gui)
    return ap


def _import_hint(exc: BaseException) -> str:
    """The command that imports a harness of the tool format (`ToolFormatError`), or the
    option that gives the templates file the import did not find (`MissingTemplatesError`)."""
    from hds.adapter import ToolFormatError
    from hds.tool_import import MissingTemplatesError

    if isinstance(exc, MissingTemplatesError):
        return (
            " Use --templates FILE (or the templates folder), or --without-templates to import "
            "these parts with only the pins and wires that the harness uses."
        )
    if not isinstance(exc, ToolFormatError):
        return ""
    templates = " --templates TEMPLATES.yaml" if exc.aliases else ""
    out = exc.path.with_suffix(".yml")
    if out.name == exc.path.name:
        out = exc.path.with_name(f"{exc.path.stem}-imported.yml")
    return f"\nTo import it: {PROG} import-tool {exc.path}{templates} -o {out}"


def _replace_unwritable_output() -> None:
    """Text that goes to a file or a pipe never ends the command with exit 1 because its
    encoding lacks a character (WALKWIN-01): a Windows console redirected to a file or a pipe
    uses code page 1252, which has no `↔`.

    The frozen programs (the packages) write UTF-8 there, as on Linux and in CI: the UTF-8 mode
    of the bootloader (tools/freeze.py) alone left the redirected output of the Windows package
    in code page 1252 (with `surrogateescape`), so the streams are set to UTF-8 here too. A pip
    install writes in the encoding of its output and a character that the encoding cannot hold
    as `?` (the error stream already writes it as `\\u2194`)."""
    frozen = bool(getattr(sys, "frozen", False))
    for name in ("stdout", "stderr") if frozen else ("stdout",):
        stream = getattr(sys, name, None)
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            if codecs.lookup(getattr(stream, "encoding", None) or "").name == "utf-8":
                continue
        except LookupError:
            pass
        if frozen:
            reconfigure(encoding="utf-8")
        elif name == "stdout":
            reconfigure(errors="replace")


def main(argv: Sequence[str] | None = None) -> int:
    _replace_unwritable_output()
    parser = build_parser()
    try:
        args, extra = parser.parse_known_args(list(argv) if argv is not None else None)
        if extra:
            if getattr(args, "items", None) is None or any(w.startswith("-") for w in extra):
                parser.error(f"unrecognized arguments: {' '.join(extra)}")
            args.items += extra  # blocks new-harness IF ... --dry-run DIR (HF4-26)
    except SystemExit as exc:  # argparse: --help / --version (0) or wrong use (2)
        return exc.code if isinstance(exc.code, int) else USAGE
    fn = getattr(args, "fn", None)
    if fn is None:
        parser.print_help(sys.stderr)
        return USAGE
    use_local_dot()  # WireViz starts this `dot`, never one of the current folder (AUD-43)
    problem = wireviz_problem()  # the PyPI wireviz in the same environment (AUD-68)
    if problem is not None:
        _err(f"{PROG}: warning: {problem}")
    try:
        return int(fn(args))
    except UsageError as exc:
        _err(f"{PROG} {args.command}: {exc}")
        return USAGE
    except ImportError as exc:
        _err(f"{PROG} {args.command}: this command is not available ({exc}).")
        return FAIL
    except (OSError, ValueError) as exc:  # HarnessError, DocError, MetaError, ConfigError, ...
        _err(f"{PROG} {args.command}: {exc}{_import_hint(exc)}")
        return FAIL
    except Exception as exc:  # a YAML syntax error that no loader caught: a message, no traceback
        if type(exc).__module__.split(".")[0] != "yaml":
            raise
        _err(f"{PROG} {args.command}: not valid YAML: {str(exc).splitlines()[0]}")
        return FAIL

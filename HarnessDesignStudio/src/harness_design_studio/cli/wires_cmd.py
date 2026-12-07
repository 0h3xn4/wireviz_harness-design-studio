# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`wires`: the wire list of a harness, pin to pin (design of 5.4.0, part E). Without an option
it lists the wires, one per line, in the form the editor's Paste wires window takes (`P1.3 P2.5
signal`). `--import FILE` adds the wires of such a list: it takes exactly what that window takes,
because both call `core.own_design.plan_wire_list`. A list with a line that cannot be a wire
changes nothing; the problems are listed. The wires go in as one undo step."""

import argparse
import sys
from pathlib import Path

from harness_design_studio.cli import blocked_text
from harness_design_studio.cli.jsonout import Report, add_json_flag
from harness_design_studio.core.commands import History
from harness_design_studio.core.edit import EditError
from harness_design_studio.core.errors import TransactionError
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project
from harness_design_studio.core.model import Harness, Project
from harness_design_studio.core.own_design import plan_wire_list

COMMANDS = ("wires",)


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser(
        "wires",
        help="list the wires of a harness pin to pin, or add a wire list from a file",
        description="The wires of a harness, one per line: the two ends and the signal, such as "
        "P1.3 P2.5 28V. An end is a connector (its name or ID) and a pin, written P1.3 or P1:3, "
        "or two columns of a spreadsheet. `--import FILE` adds the wires of such a list (a text "
        "or CSV file: columns separated by tabs, semicolons, commas or spaces); it takes exactly "
        "what the editor's Paste wires window takes. Empty lines, lines that start with # and a "
        "first line of column titles are skipped. When a line cannot be a wire (an unknown "
        "connector or pin, a wire with the same pin at both ends), nothing is changed and every "
        "such line is listed. The wires are added as one step. With one harness in the project, "
        "--harness can be left out.",
    )
    p.add_argument("project", type=Path, help="project folder")
    p.add_argument(
        "--harness",
        default=None,
        metavar="ID",
        help="the harness (its ID or name); needed when the project has more than one",
    )
    p.add_argument(
        "--import",
        dest="import_file",
        type=Path,
        default=None,
        metavar="FILE",
        help="add the wires of this list (one wire per line)",
    )
    add_json_flag(p)


def mutates(args: argparse.Namespace) -> bool:
    """Whether the command writes the project (it then takes the project lock)."""
    return args.import_file is not None


def _harness(project: Project, wanted: str | None) -> Harness:
    if wanted is None:
        if len(project.harnesses) == 1:
            return next(iter(project.harnesses.values()))
        if not project.harnesses:
            raise EditError("The project has no harness yet. Make one first (New harness)")
        names = ", ".join(sorted(project.harnesses))
        raise EditError(f"The project has several harnesses ({names}). Name one with --harness")
    found = project.harnesses.get(wanted) or next(
        (h for h in project.harnesses.values() if h.name.casefold() == wanted.casefold()), None
    )
    if found is None:
        raise EditError(f"Harness '{wanted}' does not exist")
    return found


def wire_lines(h: Harness) -> list[str]:
    """The wires of `h` in the form `--import` takes: `FROM TO [signal]`, sorted by wire ID. An
    end names its connector by name, or by ID when two connectors of the harness share a name."""
    names = [c.name.casefold() for c in h.connectors]
    label = {c.id: c.name if names.count(c.name.casefold()) == 1 else c.id for c in h.connectors}
    out = []
    for w in sorted(h.wires, key=lambda x: x.id):
        a = f"{label.get(w.from_connector, w.from_connector)}.{w.from_pin}"
        b = f"{label.get(w.to_connector, w.to_connector)}.{w.to_pin}"
        out.append(" ".join(x for x in (a, b, w.signal or "") if x))
    return out


def run(args: argparse.Namespace) -> int:
    rep = Report(args.json)
    return rep.finish(_run(args, rep))


def _fail(text: str) -> int:
    print(f"error: {text.rstrip('.')}.", file=sys.stderr)
    return 2


def _run(args: argparse.Namespace, rep: Report) -> int:
    project = load_project(args.project).project
    try:
        h = _harness(project, args.harness)
    except EditError as exc:
        return _fail(str(exc))
    added = 0
    if args.import_file is not None:
        try:
            text = args.import_file.read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError) as exc:
            return _fail(f"cannot read {args.import_file}: {exc}")
        ops, problems = plan_wire_list(project, h.id, text)
        if problems:
            rep.put(changed=False, harness=h.id, added=0, problems=problems)
            for line in problems:
                print(f"error: {line}", file=sys.stderr)
            print("Nothing was changed. Fix these lines and import again.", file=sys.stderr)
            return 2
        if not ops:
            return _fail(f"{args.import_file} has no wire (one line per wire: P1.3 P2.5)")
        before = len(h.wires)
        try:
            History(project).execute(f"Paste wires into {h.id}", ops)
        except TransactionError as exc:
            print(blocked_text(exc), file=sys.stderr)
            return 1
        save_project(project, args.project)
        h = project.harnesses[h.id]
        added = len(h.wires) - before
        rep.say(f"Added {added} wire(s) to {h.id}. Saved.")
    lines = wire_lines(h)
    if args.import_file is None:
        rep.say(f"Wires of {h.id} ({len(lines)}):" if lines else f"{h.id} has no wire yet.")
        for line in lines:
            rep.say(f"  {line}")
    rep.put(changed=bool(added), harness=h.id, added=added, problems=[], wires=lines)
    return 0

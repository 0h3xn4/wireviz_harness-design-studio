# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`icd`: write the interface control document of a project as a PDF (5.3.0).

The document is made from the design model (`core/outputs/icd.py`). The options give what the model
does not hold: the document number, the issue, the date and the status of this copy. The command
changes no project. `export --icd` writes the same document, without these options, into the
outputs as `system/icd.pdf`.
"""

import argparse
import re
import sys
from pathlib import Path

from harness_design_studio.cli.jsonout import Report, add_json_flag
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.model.base import Label
from harness_design_studio.core.outputs.icd import IcdOptions, icd_document
from harness_design_studio.core.outputs.stamp import stamp_of

COMMANDS = ("icd",)
DEFAULT_NAME = "icd.pdf"
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser(
        "icd",
        help="write the interface control document (ICD) of the project as a PDF",
        description="Write the interface control document of the project as a PDF: the cover "
        "with the approval table, the document control, the contents, the devices with their "
        "connectors and pins (signal, role, direction, level, current, far end, harness and wire), "
        "the interfaces and connections with their pin pairs and shields, the harnesses, the open "
        "items and the interface types. It is made from the design model alone: a value the "
        "design does not hold is written TBD and listed as an open item with what to set and "
        "where. --number, --issue, --date and --status give what the model does not hold; they "
        "are not stored in the project. Without --date the date is the day of the latest release "
        "record, else TBD. The same design and options give the same file. The command changes no "
        "project; export --icd writes the same document into the outputs (system/icd.pdf).",
    )
    p.add_argument("project", type=Path, help="project folder")
    p.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        metavar="FILE",
        help=f"the PDF file to write (default: {DEFAULT_NAME} in the project folder)",
    )
    p.add_argument("--number", default="", metavar="TEXT", help="the document number")
    p.add_argument("--issue", default="", metavar="TEXT", help="the issue, for example 1 or 1.A")
    p.add_argument("--date", default="", metavar="YYYY-MM-DD", help="the date of the issue")
    p.add_argument(
        "--status", default="", metavar="TEXT", help="the status of the issue (default: Draft)"
    )
    add_json_flag(p)


def _options(args: argparse.Namespace) -> IcdOptions:
    """The options as given (`ValueError` names one that is not right)."""
    from pydantic import TypeAdapter, ValidationError

    label = TypeAdapter(Label)
    for name in ("number", "issue", "status"):
        try:
            label.validate_python(getattr(args, name))
        except ValidationError as exc:
            raise ValueError(
                f"--{name} can have at most 200 characters and no control characters"
            ) from exc
    if args.date and not _DATE.fullmatch(args.date):
        raise ValueError("--date must be a date written YYYY-MM-DD")
    return IcdOptions(
        number=args.number.strip(),
        issue=args.issue.strip(),
        date=args.date,
        status=args.status.strip(),
    )


def run(args: argparse.Namespace) -> int:
    rep = Report(args.json)
    return rep.finish(_run(args, rep))


def _run(args: argparse.Namespace, rep: Report) -> int:
    try:
        options = _options(args)
    except ValueError as exc:
        print(f"error: {exc}.", file=sys.stderr)
        return 2
    target = args.output if args.output is not None else args.project / DEFAULT_NAME
    if target.suffix.lower() != ".pdf":
        print(f"error: the file must end with .pdf ({target.name}).", file=sys.stderr)
        return 2
    if not target.parent.is_dir():
        print(f"error: the folder {target.parent} does not exist.", file=sys.stderr)
        return 2
    project = load_project(args.project).project
    stamp = stamp_of(project)
    doc, items = icd_document(project, stamp, options)
    data = doc.build()
    try:
        target.write_bytes(data)
    except OSError as exc:
        print(f"error: the file could not be written ({exc.strerror}).", file=sys.stderr)
        return 2
    rep.say(
        f"Wrote {target} ({doc.page_count} pages, model {stamp.short}). "
        f"{len(items)} open item(s): see section 6 of the document."
    )
    rep.put(
        written=True,
        file=target.name,
        pages=doc.page_count,
        model_hash=stamp.short,
        open_items=len(items),
    )
    return 0


__all__ = ["COMMANDS", "register", "run"]

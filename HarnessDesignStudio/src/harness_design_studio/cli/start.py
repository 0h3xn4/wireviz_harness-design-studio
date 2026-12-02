# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""Commands for getting started: create a project from an example, copy the import templates."""

import argparse
import sys
from pathlib import Path

from harness_design_studio.cli import quoted
from harness_design_studio.cli.jsonout import Report, add_json_flag
from harness_design_studio.core import records, templates
from harness_design_studio.core.model import Project

COMMANDS = ("new", "templates", "schema")

# the heading line of each group of `new --list` (`core.templates.GROUPS`)
GROUP_HEADINGS = {
    templates.START: "Start:",
    templates.FEATURE: (
        "Feature examples (small projects, one feature each; the manual page Examples lists them):"
    ),
}


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    n = sub.add_parser(
        "new",
        help="create a new project from an example (`new --list` shows them)",
        description="Create a project folder from one of the bundled examples. "
        "`harness-design-studio new --list` shows them. The folder must not exist yet or be empty. "
        "The new project starts a change journal (journal.jsonl: who changed what, when and why) "
        "unless you give --no-journal.",
    )
    n.add_argument("folder", type=Path, nargs="?", help="the new project folder")
    n.add_argument("--template", default="blank", help="which example to start from")
    n.add_argument("--name", default=None, help="project name (default: the example's name)")
    n.add_argument("--list", action="store_true", help="list the examples and exit")
    n.add_argument(
        "--no-journal",
        action="store_true",
        help="do not start a change journal (journal.jsonl) for the new project",
    )
    n.add_argument(
        "--annotate-config",
        action="store_true",
        help="write the unit, range, source and use of every setting into the config files as comments (`_about`); off by default",
    )
    add_json_flag(n)
    t = sub.add_parser(
        "templates",
        help="copy the import templates (CSV files, netlist, scripts, checklist) to a folder",
        description="Copy the bundled templates for the imports, CI scripts and the review "
        "checklist. The folder must not exist yet or be empty.",
    )
    t.add_argument("folder", type=Path, help="where to put the templates")
    add_json_flag(t)
    sc = sub.add_parser(
        "schema",
        help="write JSON Schemas of the project files (for editors that complete and check JSON)",
        description="Write one JSON Schema per kind of project file, made from the program's own "
        "model, and a settings fragment that maps the files to them. For people who edit project "
        "files by hand. Nothing is downloaded. The folder must not exist yet or be empty.",
    )
    sc.add_argument(
        "folder", type=Path, help="where to put the schemas (for example my-design/schemas)"
    )
    add_json_flag(sc)


def run(args: argparse.Namespace) -> int:
    rep = Report(args.json)
    return rep.finish(_run(args, rep))


def _run(args: argparse.Namespace, rep: Report) -> int:
    if args.command == "schema":
        return _schema(args.folder, rep)
    if args.command == "templates":
        files = templates.copy_import_templates(args.folder)
        rep.say(
            f"{len(files)} files written to {args.folder}. Start with {args.folder / 'README.md'}."
        )
        rep.put(
            count=len(files), files=sorted(p.relative_to(args.folder).as_posix() for p in files)
        )  # one order on every platform (Windows sorts paths without regard to case)
        return 0
    if args.list:
        for line in list_lines():
            rep.say(line)
        rep.put(templates=[i.to_dict() for i in records.template_infos()])
        return 0
    if args.folder is None:
        print("error: give the folder for the new project (or use --list).", file=sys.stderr)
        return 2
    project = templates.create_project(
        args.folder,
        args.template,
        args.name,
        journal=not args.no_journal,
        annotate_config=args.annotate_config,
    )
    rep.say(
        f"Project '{project.meta.name}' created in {args.folder} "
        f"({len(project.units)} devices, {len(project.interfaces)} interfaces).\n"
        f"Next: {next_step(project, quoted(args.folder))}"
    )
    rep.put(
        name=project.meta.name,
        template=args.template,
        devices=len(project.units),
        interfaces=len(project.interfaces),
    )
    return 0


def next_step(project: Project, folder: str) -> str:
    """The step after `new` that gives a first result (5.3.0: not `validate`, which gives none)."""
    app = "or open it in the app (File > Open project)."
    if project.harnesses:
        return f"harness-design-studio export {folder}   {app}"
    if project.interfaces or project.links:
        return (
            f"harness-design-studio generate {folder}, then harness-design-studio export {folder}"
            f"   {app}"
        )
    return "open it in the app (File > Open project) and add the devices and their interfaces."


def list_lines() -> list[str]:
    """The text of `new --list`: a heading per group, then one line per example, the names padded
    to the longest name plus two, so that every summary starts in the same column."""
    width = max(len(t.name) for t in templates.TEMPLATES) + 2
    lines: list[str] = []
    for group in templates.GROUPS:
        members = templates.in_group(group)
        if not members:
            continue
        lines.append(GROUP_HEADINGS[group])
        lines += [f"{t.name:{width}}{t.summary}" for t in members]
    return lines


def _schema(folder: Path, rep: Report) -> int:
    from harness_design_studio.core import schemas

    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        print(f"error: {folder} exists and is not an empty folder.", file=sys.stderr)
        return 2
    folder.mkdir(parents=True, exist_ok=True)
    docs = schemas.schemas()
    for name, schema in docs.items():
        (folder / f"{name}.schema.json").write_text(schemas.dumps(schema), encoding="utf-8")
    (folder / "editor-settings.json").write_text(
        schemas.dumps(schemas.editor_settings()), encoding="utf-8"
    )
    rep.say(
        f'{len(docs)} schemas written to {folder}. In VS Code, copy the "json.schemas" entry of '
        f"{folder / 'editor-settings.json'} into the .vscode/settings.json of the project "
        "(the schemas folder must sit inside the project folder as schemas/)."
    )
    names = [f"{name}.schema.json" for name in docs]
    rep.put(count=len(docs), files=[*names, "editor-settings.json"])
    return 0

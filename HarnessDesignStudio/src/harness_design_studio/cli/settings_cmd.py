# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""`settings`: what the tool assumes for this project, and the values it uses (D-191, S2)."""

import argparse
import json
import sys
from pathlib import Path

from harness_design_studio.cli.jsonout import Report
from harness_design_studio.core import annotate, configcheck, settings
from harness_design_studio.core.commands import History, Op
from harness_design_studio.core.io.loader import load_project
from harness_design_studio.core.io.saver import save_project

COMMANDS = ("settings",)


def register(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    p = sub.add_parser(
        "settings",
        help="list every setting the results depend on, the assumptions built into the tool and where each value comes from",
        description="The Assumptions page on the command line. For every setting: the value in force, "
        "its unit, whether it is set by the project, the tool's own default (the behaviour before "
        "the setting existed) or not set, what depends on it and where the number comes from; then "
        "the assumptions built into the tool, each with the settings that parameterise it, and the "
        "fixed definitions, and the settings of the harness plans (config/harness_plan.json) in a "
        "section of their own. `--json` prints the same as data (the harness plans under `plan`). "
        "`--set FILE.KEY=VALUE` changes one value of any setting listed, the harness plans "
        "included: VALUE is JSON (model.service_loops_per_wire=0, naming.harness='\"H{n:03d}\"') or "
        "text as a person types it (a word, yes or no, names separated by commas); "
        "`FILE.KEY=@PATH` reads the value as JSON from a file (a long table, a colour code), and "
        "`@@` stands for a value that starts with @. `--unset FILE.KEY` takes a value out, so the "
        "tool's default applies again. All values of one run are checked together and set as one "
        "step; one that is refused (outside its range, a name pattern that Generate would not use, "
        "frozen by a release) changes nothing. `--annotate` writes the unit, range, source and "
        "use of every setting into the config files themselves, under the reserved key `_about` "
        "(comments for a person with an editor; opt-in; never a setting; outside every hash and "
        "every written output) and refreshes them; `--no-annotate` takes them out again. Neither "
        "creates a file. With `--json` they print the files written.",
    )
    p.add_argument("project", type=Path, help="project folder")
    p.add_argument("--json", action="store_true", help="print the settings as JSON")
    p.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="FILE.KEY=VALUE",
        help="set one value (VALUE as JSON or as text, @PATH for a JSON file, for example model.service_loops_per_wire=0); repeat for several",
    )
    p.add_argument(
        "--unset",
        action="append",
        default=[],
        metavar="FILE.KEY",
        help="take one value out, so the tool's default applies again; repeat for several",
    )
    p.add_argument(
        "--annotate",
        action="store_true",
        help="write (or refresh) the comments `_about` in every config file: unit, range, source and use of each setting",
    )
    p.add_argument(
        "--no-annotate",
        action="store_true",
        help="take the comments `_about` out of every config file",
    )


def _wanted(item: str, unset: bool) -> tuple[str, str, object] | str:
    """(file, key, value) of one `--set` or `--unset` item, or the error text (exit 2)."""
    target, sep, raw = (item, "=", "") if unset else item.partition("=")
    file, dot, key = target.strip().partition(".")
    if not ((sep or unset) and dot and settings.any_setting(file, key)):
        flag = "FILE.KEY" if unset else "FILE.KEY=VALUE"
        return f"'{item}' is not {flag} of a setting (see `settings`)."
    if unset:
        return file, key, None
    if raw.startswith("@@"):
        raw = raw[1:]
    elif raw.startswith("@"):
        path = Path(raw[1:])
        try:
            return file, key, json.loads(path.read_text(encoding="utf-8"))
        except OSError as exc:
            return f"{file}.{key}: cannot read {path}: {exc.strerror or exc}."
        except ValueError:
            return f"{file}.{key}: {path} does not hold a JSON value."
    try:
        value: object = json.loads(raw)
    except ValueError:
        value = raw  # a bare word or text as a person types it
    return file, key, value


def _set(project, args: argparse.Namespace) -> int:  # type: ignore[no-untyped-def]
    """Every item through `configcheck.plan_set_value` (5.2.0, design section 4.2), each planned on
    the project as the items before it left it; all of them as one step, or nothing."""
    from harness_design_studio.core.clone import clone_with

    wanted: list[tuple[str, str, object]] = []
    for item, unset in [(i, False) for i in args.set] + [(i, True) for i in args.unset]:
        got = _wanted(item, unset)
        if isinstance(got, str):
            print(f"error: {got}", file=sys.stderr)
            return 2
        wanted.append(got)
    trial = project
    ops: list[Op] = []
    lines: list[str] = []
    changed = 0
    for file, key, value in wanted:
        plan = configcheck.plan_set_value(trial, file, key, value)
        if not plan.ok:
            where = "" if (plan.error or "").startswith("config/") else f"{file}.{key}: "
            print(f"error: {where}{plan.error}", file=sys.stderr)
            print("Nothing was changed.", file=sys.stderr)
            return 1
        s = settings.any_setting(file, key)
        if s is not None and s.file == settings.PLAN_FILE:
            shown = settings.plan_display(s, plan.value)
        elif plan.value is None and s is not None:
            shown = f"not set (the tool's default: {settings.display_of(s, s.default)})"
        else:
            shown = settings.display_of(s, plan.value) if s is not None else str(plan.value)
        lines.append(f"{file}.{key} = {shown}" + ("" if plan.ops else "   (already set)"))
        if plan.ops:
            changed += 1
            ops.extend(plan.ops)
            trial = clone_with(trial, plan.ops)
    if ops:
        names = [f"{f}.{k}" for f, k, _ in wanted]
        History(project).execute(
            f"Set {names[0]}" if len(names) == 1 else f"Set {len(names)} settings", ops
        )
        save_project(project, args.project)
    for line in lines:
        print(line)
    print(f"{changed} value(s) set.")
    return 0


def _annotate(project, args: argparse.Namespace) -> int:  # type: ignore[no-untyped-def]
    rep = Report(args.json)
    result = annotate.annotate(project, remove=args.no_annotate)
    if result.changed:
        save_project(project, args.project)
    names = ", ".join(f"config/{n}.json" for n in result.files)
    if args.no_annotate:
        rep.say(f"Comments taken out of {names}." if result.changed else "No config file has comments.")  # fmt: skip
    else:
        rep.say(f"Comments written to {names}." if result.changed else "The comments of every config file are current.")  # fmt: skip
    rep.put(**result.to_dict())
    return rep.finish(0)


def run(args: argparse.Namespace) -> int:
    if args.annotate and args.no_annotate:
        print("error: --annotate and --no-annotate cannot be combined.", file=sys.stderr)
        return 2
    if (args.annotate or args.no_annotate) and (args.set or args.unset):
        print(
            "error: --set and --unset cannot be combined with --annotate or --no-annotate.",
            file=sys.stderr,
        )
        return 2
    project = load_project(args.project).project
    if args.annotate or args.no_annotate:
        return _annotate(project, args)
    if args.set or args.unset:
        code = _set(project, args)
        if code:
            return code
    if args.json:
        print(json.dumps(settings.to_dict(project), indent=2, ensure_ascii=False, sort_keys=False))
    elif not (args.set or args.unset):
        print(settings.render(project))
    return 0

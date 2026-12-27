# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The commands `types` (the types of config/types.json) and `standard` (a config folder saved
as a team standard)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from hds.cli.base import OK, PROG, UsageError, _err, _out


def _types_folders(args: argparse.Namespace) -> tuple[Path, Path]:
    folder = Path(args.folder)
    if not folder.is_dir():
        raise FileNotFoundError(f"There is no folder {folder}.")
    config_dir = Path(args.config) if args.config is not None else folder / "config"
    return folder, config_dir


def _types_list(config_dir: Path, as_json: bool) -> int:
    from dataclasses import replace

    from hds.block_icons import SHIPPED_PICTURES, PictureError, load_picture
    from hds.vocabulary import FieldDef, load_types, own_entries

    t = load_types(config_dir if config_dir.is_dir() else None)

    def picture(icon: str) -> str:
        if not icon:
            return ""
        try:
            load_picture(icon, config_dir)
        except PictureError as exc:
            return f"; picture {icon} (cannot be used: {exc})"
        return f"; picture {icon}"

    if as_json:
        data = {
            "block_types": [
                {"key": b.key, "name": b.name, "models": b.models, "icon": b.icon,
                 "fields": [f.to_dict() for f in b.fields],
                 "shipped": b.shipped, "hidden": b.hidden}
                for b in t.block_types
            ],
            "models": [
                {"key": m.key, "name": m.name, "shipped": m.shipped, "hidden": m.hidden}
                for m in t.models
            ],
            "interface_types": [
                {"key": i.key, "name": i.name, "fields": [f.to_dict() for f in i.fields],
                 "lines": list(i.lines), "shield": i.shield, "category": i.category,
                 "shipped": i.shipped, "hidden": i.hidden}
                for i in t.interface_types
            ],
            "harness_kinds": [
                {"key": k.key, "name": k.name, "alone_on_box": t.alone_on_box(k.key),
                 "shipped": k.shipped, "hidden": k.hidden}
                for k in t.harness_kinds
            ],
            "terminations": [
                {"key": x.key, "name": x.name, "crimped": x.crimped, "shipped": x.shipped,
                 "hidden": x.hidden}
                for x in t.terminations
            ],
            "colour_codes": [
                {"key": c.key, "name": c.name, "colours": list(c.colours), "source": c.source,
                 "shipped": c.shipped, "hidden": c.hidden}
                for c in t.colour_codes
            ],
            "joint_prefix": t.joint_prefix,
            "splice_prefix": t.splice_prefix,
            "own": own_entries(t),
            "pictures": list(SHIPPED_PICTURES),
        }  # fmt: skip
        _out(json.dumps(data, indent=2, ensure_ascii=False))
        return OK

    # the shipped interface types, to mark those the project changed beyond hiding them
    plain = [replace(i, hidden=False) for i in load_types(None).interface_types]

    def mark(shipped: bool, hidden: bool, changed: bool = False) -> str:
        """`(shipped)`, `(shipped, changed in config/types.json)` (PRW-22), `(hidden)`."""
        own = " (shipped, changed in config/types.json)" if shipped and changed else ""
        return (own or " (shipped)" * shipped) + " (hidden)" * hidden

    def fields(defs: tuple[FieldDef, ...]) -> str:
        """`; fields Part number, Power [W] (number, sum)`."""
        if not defs:
            return ""
        texts = [
            f.label + (f" ({'number, sum' if f.sum else 'number'})" if f.number else "")
            for f in defs
        ]
        return f"; fields {', '.join(texts)}"

    lines = [f"Types of {config_dir} (shipped, then config/types.json):", "Block types:"]
    lines += [
        f"  {b.key}: {b.name}; {'has models' if b.models else 'serves every model'}"
        f"{picture(b.icon)}{fields(b.fields)}{mark(b.shipped, b.hidden)}"
        for b in t.block_types
    ]
    lines.append("Models:")
    lines += [f"  {m.key}: {m.name}{mark(m.shipped, m.hidden)}" for m in t.models]
    lines.append("Interface types:")
    lines += [
        f"  {i.key}: {i.name}{fields(i.fields)}"
        f"{'; lines ' + ', '.join(i.lines) if i.lines else ''}"
        f"{'; shield ' + i.shield if i.shield else ''}"
        f"{'; category ' + i.category if i.category else ''}"
        f"{mark(i.shipped, i.hidden, replace(i, hidden=False) not in plain)}"
        for i in t.interface_types
    ]
    lines.append("Harness kinds:")
    lines += [
        f"  {k.key}: {k.name}{'; takes a box connector alone' * t.alone_on_box(k.key)}"
        f"{mark(k.shipped, k.hidden)}"
        for k in t.harness_kinds
    ]
    lines.append("Pin terminations:")
    lines += [
        f"  {x.key}: {x.name}; {'crimped' if x.crimped else 'not crimped'}"
        f"{mark(x.shipped, x.hidden)}"
        for x in t.terminations
    ]
    lines.append("Pigtail colour codes (pin 1 first):")
    lines += [
        f"  {c.key}: {c.name}; {len(c.colours)} pins: {' '.join(c.colours[:5])}"
        f"{' …' if len(c.colours) > 5 else ''}{mark(c.shipped, c.hidden)}"
        for c in t.colour_codes
    ]
    p = t.joint_prefix
    lines.append(f"Joint name prefix: {p} (new solder joints are named {p}1, {p}2, …)")
    p = t.splice_prefix
    lines.append(f"Splice name prefix: {p} (new splices are named {p}1, {p}2, …)")
    lines.append(
        "Pictures of the tool (icon of a block type; or an SVG file in config/icons/): "
        + ", ".join(SHIPPED_PICTURES)
    )
    _out("\n".join(lines))
    return OK


def _types_icon(value: str, pictures: dict[str, bytes]) -> str:
    """The `icon` of `--icon` / `types picture`: a path of an SVG file is copied into
    config/icons/ (added to `pictures`) and named by its file name; anything else is the name
    as given (checked by the types)."""
    from hds.block_icons import check_icon

    path = Path(value)
    if ("/" in value or "\\" in value) and path.suffix.lower() == ".svg":
        if not path.is_file():
            raise FileNotFoundError(f"There is no file {path}.")
        pictures[path.name] = path.read_bytes()
        return path.name
    bad = check_icon(value)
    if bad is not None:
        raise UsageError(f"{value}: {bad}")
    return value


def _types_field(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types field`: add the field to the type, or change its unit, kind and sum."""
    from hds import types_edit
    from hds.vocabulary import FieldDef, item, load_types

    types = load_types(config_dir if config_dir.is_dir() else None)
    x = item(types, args.section, args.key)
    if x is None:
        raise UsageError(
            f"{args.key}: no {args.section} entry of that name (types list shows them)."
        )
    old = next((f for f in getattr(x, "fields", ()) if f.name == args.name), None)
    number = args.number or args.sum or (old is not None and old.number and not args.text)
    new = FieldDef(
        args.name,
        args.unit if args.unit is not None else (old.unit if old else ""),
        number,
        args.sum or (old is not None and old.sum and number and not args.no_sum),
    )
    try:
        return types_edit.plan_field_change(
            _types_folders(args)[0], config_dir, args.section, args.key, new, args.all_types
        )
    except types_edit.TypesEditError as exc:
        raise UsageError(str(exc)) from None


def _types_lines(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types lines`: the lines that a link of the interface type must carry (R71)."""
    from hds import types_edit
    from hds.vocabulary import (
        InterfaceType,
        TypesError,
        item,
        lines_from_text,
        load_types,
        with_lines,
    )

    types = load_types(config_dir if config_dir.is_dir() else None)
    if not isinstance(item(types, "interface_types", args.key), InterfaceType):
        raise UsageError(f"{args.key}: no interface type of that name (types list shows them).")
    try:
        changed = with_lines(types, args.key, lines_from_text(args.lines))
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    return types_edit.plan_change(config_dir, changed)


def _types_shield(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types shield KEY overall|pairs|none`: the shield that every link of the
    interface type must have (R145; the rule interface-shield-missing)."""
    from hds import types_edit
    from hds.vocabulary import InterfaceType, TypesError, item, load_types, with_shield

    types = load_types(config_dir if config_dir.is_dir() else None)
    if not isinstance(item(types, "interface_types", args.key), InterfaceType):
        raise UsageError(f"{args.key}: no interface type of that name (types list shows them).")
    try:
        changed = with_shield(types, args.key, None if args.shield == "none" else args.shield)
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    return types_edit.plan_change(config_dir, changed)


def _types_category(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types category KEY NAME|none`: the category of the links of the interface
    type (decision D5: a name of config/segregation.json; Propose harnesses keeps the categories
    apart by it)."""
    from hds import types_edit
    from hds.vocabulary import InterfaceType, TypesError, item, load_types, with_category

    types = load_types(config_dir if config_dir.is_dir() else None)
    if not isinstance(item(types, "interface_types", args.key), InterfaceType):
        raise UsageError(f"{args.key}: no interface type of that name (types list shows them).")
    try:
        name = None if args.category == "none" else args.category
        changed = with_category(types, args.key, name)
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    from hds.proposal import category_note

    note = category_note(config_dir if config_dir.is_dir() else None, name)
    if note:  # a typo (`sgnal`) or a name the team's segregation.json lacks (PRW-14)
        _err(f"{PROG} types category: warning: {note}")
    return types_edit.plan_change(config_dir, changed)


def _types_code(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types code`: the colours (and source) of a pigtail colour code, added when it
    is new (R94)."""
    from hds import types_edit
    from hds.vocabulary import TypesError, colours_from_text, load_types, with_colours

    types = load_types(config_dir if config_dir.is_dir() else None)
    try:
        changed = with_colours(types, args.key, colours_from_text(args.colours), args.source)
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    return types_edit.plan_change(config_dir, changed)


def _types_joint_prefix(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types joint-prefix` (the first letters of the name of a new solder joint,
    R104 TPL-21) or of `types splice-prefix` (of a new splice, R111)."""
    from hds import types_edit
    from hds.vocabulary import (
        TypesError,
        load_types,
        prefix_case_twin,
        with_joint_prefix,
        with_splice_prefix,
    )

    types = load_types(config_dir if config_dir.is_dir() else None)
    setter = with_joint_prefix if args.action == "joint-prefix" else with_splice_prefix
    try:
        changed = setter(types, args.prefix)
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    what = "joint" if args.action == "joint-prefix" else "splice"
    twin = prefix_case_twin(types, changed, what)  # HF8-10: sj over SJ
    if twin is not None:
        _err(f"{PROG} types {args.action}: warning: {twin}")
    return types_edit.plan_change(config_dir, changed)


def _types_kind_alone(config_dir: Path, args: argparse.Namespace) -> Any:
    """The plan of `types kind-alone KIND yes|no`: whether the harnesses of the kind take a box
    connector alone (roadmap R141; `box-connector-shared` counts the kind)."""
    from hds import types_edit
    from hds.vocabulary import TypesError, load_types, with_alone_on_box

    types = load_types(config_dir if config_dir.is_dir() else None)
    try:
        changed = with_alone_on_box(types, args.key, args.alone == "yes")
    except TypesError as exc:
        raise UsageError(str(exc)) from None
    return types_edit.plan_change(config_dir, changed)


def _types_new(types: Any, args: argparse.Namespace, pictures: dict[str, bytes]) -> Any:
    """The new entry of `types add` (checked against the options of its section)."""
    from dataclasses import replace

    from hds.vocabulary import (
        BlockType,
        ColourCode,
        InterfaceType,
        Named,
        Termination,
        TypesError,
        colours_from_text,
        fallback_block,
        fallback_interface,
        item,
    )

    if item(types, args.section, args.key) is not None:
        raise UsageError(f"{args.key}: {args.section} already has it; use rename or edit.")
    if args.models and args.section != "block_types":
        raise UsageError("--models: only for a block type (block_types).")
    if args.not_crimped and args.section != "terminations":
        raise UsageError("--not-crimped: only for a pin termination (terminations).")
    if args.icon and args.section != "block_types":
        raise UsageError("--icon: only for a block type (block_types).")
    if args.alone_on_box and args.section != "harness_kinds":
        raise UsageError("--alone-on-box: only for a harness kind (harness_kinds).")
    if (args.colours is not None or args.source is not None) != (args.section == "colour_codes"):
        raise UsageError(
            "--colours (and --source): give them for a pigtail colour code (colour_codes), "
            "and only for one."
        )
    new: BlockType | InterfaceType | Named | Termination | ColourCode
    if args.section == "colour_codes":
        try:
            colours = colours_from_text(args.colours or "")
        except TypesError as exc:
            raise UsageError(str(exc)) from None
        new = ColourCode(args.key, args.key, colours, (args.source or "").strip())
    elif args.section == "block_types":
        new = replace(fallback_block(args.key, known=True), models=bool(args.models))
    elif args.section == "interface_types":
        new = fallback_interface(args.key, known=True)
    elif args.section == "terminations":
        new = Termination(args.key, args.key, crimped=not args.not_crimped)
    else:
        new = Named(args.key, args.key, alone_on_box=True if args.alone_on_box else None)
    if args.name:
        new = replace(new, name=args.name)
        if isinstance(new, BlockType):
            new = replace(new, new_name=args.name[:1].upper() + args.name[1:])
    if args.icon and isinstance(new, BlockType):
        new = replace(new, icon=_types_icon(args.icon, pictures))
    return new


def cmd_types(args: argparse.Namespace) -> int:
    """`types list|add|rename|remove|picture|lines|shield|category|code|joint-prefix|kind-alone|
    field|field-rename|field-remove`: the block types, models, interface types, harness kinds and
    pin terminations of a project (`config/types.json`), the lines that a link of an interface
    type must carry (R71), the shield it must have (R145) and the category of its links (D5),
    the joint name prefix (R104 TPL-21), whether the harnesses of a kind take a box connector
    alone (R141) and the own fields of the block and interface types (R48). A rename or a
    removal goes through the block diagram, the sidecars and the kind folders of the project
    folder."""
    from dataclasses import replace

    from hds import types_edit
    from hds.vocabulary import (
        BlockType,
        item,
        load_types,
        put,
    )

    folder, config_dir = _types_folders(args)
    if args.action == "list":
        return _types_list(config_dir, args.json)
    pictures: dict[str, bytes] = {}
    if args.action == "picture":
        types = load_types(config_dir if config_dir.is_dir() else None)
        old = item(types, "block_types", args.key)
        if not isinstance(old, BlockType):
            raise UsageError(f"{args.key}: no block type of that name (types list shows them).")
        icon = "" if args.icon == "none" else _types_icon(args.icon, pictures)
        plan = types_edit.plan_change(
            config_dir, put(types, "block_types", replace(old, icon=icon)), pictures
        )
    elif args.action == "add":
        types = load_types(config_dir if config_dir.is_dir() else None)
        new = _types_new(types, args, pictures)
        plan = types_edit.plan_change(config_dir, put(types, args.section, new), pictures)
    elif args.action == "lines":
        plan = _types_lines(config_dir, args)
    elif args.action == "shield":
        plan = _types_shield(config_dir, args)
    elif args.action == "category":
        plan = _types_category(config_dir, args)
    elif args.action == "code":
        plan = _types_code(config_dir, args)
    elif args.action in ("joint-prefix", "splice-prefix"):
        plan = _types_joint_prefix(config_dir, args)
    elif args.action == "kind-alone":
        plan = _types_kind_alone(config_dir, args)
    elif args.action == "field":
        plan = _types_field(config_dir, args)
    elif args.action == "field-rename":
        plan = types_edit.plan_field_rename(
            folder, config_dir, args.section, args.key, args.old, args.new, args.all_types
        )
    elif args.action == "field-remove":
        plan = types_edit.plan_field_remove(
            folder, config_dir, args.section, args.key, args.name, args.drop_values
        )
    elif args.action == "rename":
        plan = types_edit.plan_rename(folder, config_dir, args.section, args.old, args.new)
    else:
        plan = types_edit.plan_remove(folder, config_dir, args.section, args.key, args.replace_with)
    for line in types_edit.lines_of(plan, args.dry_run):
        _out(line)
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    types_edit.apply(plan)
    return OK


def cmd_standard(args: argparse.Namespace) -> int:
    """`standard list|save|apply`: the team standards (a config folder saved under a name) in the
    standards folder (`--standards`, `HDS_STANDARDS`, else the user's settings folder)."""
    from hds import standards as st

    top = Path(args.standards) if args.standards else st.default_folder()
    if args.action == "list":
        found = st.standards(top)
        if args.json:
            data = {
                "folder": str(top),
                "standards": [
                    {"name": s.name, "version": s.version, "description": s.description,
                     "saved_on": s.saved_on, "saved_with": s.saved_with}
                    for s in found
                ],
            }  # fmt: skip
            _out(json.dumps(data, indent=2, ensure_ascii=False))
            return OK
        lines = [f"Team standards in {top}:"]
        lines += [
            f"  {s.name}"
            + (f" (version {s.version})" if s.version else "")
            + (f", saved {s.saved_on}" if s.saved_on else "")
            + (f": {s.description}" if s.description else "")
            for s in found
        ] or ["  none yet; save one with: harness-design-studio standard save NAME"]
        _out("\n".join(lines))
        return OK
    config_dir = Path(args.config) if args.config else Path("config")
    if args.action == "save":
        plan = st.save_plan(
            config_dir,
            top,
            args.name,
            version=args.version or "",
            description=args.description or "",
            replace=args.replace,
        )
    else:
        plan = st.apply_plan(top, args.name, config_dir, replace=args.replace)
    for line in st.lines_of(plan):
        _out(line)
    if args.dry_run:
        _out("dry run: nothing written")
        return OK
    if not plan.empty:
        st.apply(plan, check=config_dir if args.action == "apply" else None)
    return OK


def add_types_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `types` and its actions."""
    from hds.vocabulary import SHIELDS

    p = sub.add_parser(
        "types",
        help="list, add, rename or remove the block types, models, interface types, harness "
        "kinds, pin terminations and pigtail colour codes of a project (config/types.json); a "
        "rename goes through every file that uses it",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)
    sections = (
        "block_types",
        "models",
        "interface_types",
        "harness_kinds",
        "terminations",
        "colour_codes",
    )

    def common(q: argparse.ArgumentParser) -> None:
        q.add_argument(
            "folder",
            nargs="?",
            default=".",
            metavar="DIR",
            help="the project folder (the harnesses and system.blocks.yaml; default: this folder)",
        )
        q.add_argument("--config", metavar="DIR", help="the config folder (default: DIR/config)")

    def writing(q: argparse.ArgumentParser) -> None:
        common(q)
        q.add_argument("--dry-run", action="store_true", help="show what would change only")

    q = acts.add_parser("list", help="the shipped types and those of config/types.json")
    common(q)
    q.add_argument("--json", action="store_true", help="the list as JSON")
    q = acts.add_parser(
        "add", help="add a new block type, model, interface type, kind or pin termination"
    )
    q.add_argument("section", choices=sections)
    q.add_argument("key", help="the name the files write (type: lab, models: [PFM])")
    q.add_argument("--name", help="the text a person reads (default: the key)")
    q.add_argument(
        "--models",
        action="store_true",
        help="a block type whose blocks have models (one harness per common model)",
    )
    q.add_argument(
        "--not-crimped",
        action="store_true",
        help="a pin termination that needs no crimp tool (as solder)",
    )
    q.add_argument(
        "--icon",
        metavar="PICTURE",
        help="the picture of a block type: a picture of the tool (types list shows them), the "
        "file name of an SVG picture in config/icons/, or the path of an SVG file to copy there",
    )
    q.add_argument(
        "--colours",
        metavar="CODES",
        help="a pigtail colour code: the WireViz colour of each pin, pin 1 first, such as "
        "'BK BN RD WHBK'",
    )
    q.add_argument("--source", metavar="TEXT", help="a pigtail colour code: where it comes from")
    q.add_argument(
        "--alone-on-box",
        action="store_true",
        help="a harness kind whose harnesses take a box connector alone (two of them on one box "
        "connector give box-connector-shared)",
    )
    writing(q)
    q = acts.add_parser(
        "picture",
        help="give a block type a picture (or none): a picture of the tool, an SVG picture in "
        "config/icons/, or the path of an SVG file to copy there",
    )
    q.add_argument("key", help="the block type (its name in the files)")
    q.add_argument("icon", metavar="PICTURE", help="the picture, or none to take it away")
    writing(q)
    q = acts.add_parser(
        "rename",
        help="rename a name everywhere: config/types.json, system.blocks.yaml, the sidecars "
        "(harness.kind, pin termination) and config/kinds/<KIND>/; onto an existing name, the "
        "two become one",
    )
    q.add_argument("section", choices=sections)
    q.add_argument("old")
    q.add_argument("new")
    writing(q)
    q = acts.add_parser(
        "remove",
        help="remove a name (a shipped one is hidden); a name in use needs --replace-with",
    )
    q.add_argument("section", choices=sections)
    q.add_argument("key")
    q.add_argument("--replace-with", metavar="NAME", help="the name that takes its place")
    writing(q)
    q = acts.add_parser(
        "lines",
        help="set the lines that every link of an interface type must carry (blocks verify "
        "warns link-line-missing when its harness has no wire for one); '' for none",
    )
    q.add_argument("key", help="the interface type (its name in the files)")
    q.add_argument(
        "lines", help="the line names with commas between them, such as 'TX+, TX-, RX+, RX-, GND'"
    )
    writing(q)
    q = acts.add_parser(
        "shield",
        help="set the shield that every link of an interface type must have (the rule "
        "interface-shield-missing warns when a cable of its wires has none); none: not checked",
    )
    q.add_argument("key", help="the interface type (its name in the files)")
    q.add_argument(
        "shield",
        choices=(*SHIELDS, "none"),
        help="overall: each cable of the wires of the link has a shield; pairs: each twisted "
        "group of the link runs in a shielded cable; none: not checked",
    )
    writing(q)
    q = acts.add_parser(
        "category",
        help="set the category of the links of an interface type, as config/segregation.json "
        "names it (power, signal): Propose harnesses keeps the categories apart by it; none: "
        "not said (the pin roles of the box connectors decide)",
    )
    q.add_argument("key", help="the interface type (its name in the files)")
    q.add_argument("category", help="the category, such as power or signal; none: not said")
    writing(q)
    q = acts.add_parser(
        "code",
        help="set the colours of a pigtail colour code (the WireViz colour of each pin, pin 1 "
        "first); a new name adds the code",
    )
    q.add_argument("key", help="the code (the name a sidecar pigtail gives, such as MIL-STD-681)")
    q.add_argument("colours", help="the colours, such as 'BK BN RD OG' or 'BK, BN, RD, OG'")
    q.add_argument("--source", metavar="TEXT", help="where the code comes from (a standard)")
    writing(q)
    q = acts.add_parser(
        "joint-prefix",
        help="set the first letters of the name of a new solder joint (SJ names the next joint "
        "SJ1, SJ2, ...); the joints of the harnesses keep their names",
    )
    q.add_argument(
        "prefix",
        help="the prefix, such as SJ (a letter first, no digit at the end); S is the shipped one",
    )
    writing(q)
    q = acts.add_parser(
        "splice-prefix",
        help="set the first letters of the name of a new splice (SP names the next splice SP1, "
        "SP2, ...); the splices of the harnesses keep their names",
    )
    q.add_argument(
        "prefix",
        help="the prefix, such as SP (a letter first, no digit at the end); S is the shipped one",
    )
    writing(q)
    q = acts.add_parser(
        "kind-alone",
        help="say whether the harnesses of a kind take a box connector alone: two harnesses of "
        "such a kind on one box connector give the warning box-connector-shared (default: yes "
        "for a model, no for another kind)",
    )
    q.add_argument("key", metavar="KIND", help="the harness kind (its name in the files)")
    q.add_argument("alone", choices=("yes", "no"), help="yes: counted; no: not counted")
    writing(q)
    typed = ("block_types", "interface_types")
    q = acts.add_parser(
        "field",
        help="add an own field to a block type or an interface type (the values go under "
        "fields: in system.blocks.yaml), or change its unit, kind or sum",
    )
    q.add_argument("section", choices=typed)
    q.add_argument("key", help="the type (its name in the files)")
    q.add_argument("name", help="the name of the field, such as 'Part number' or Power")
    q.add_argument("--unit", help="the unit of the value, such as W or kg ('' for none)")
    kind = q.add_mutually_exclusive_group()
    kind.add_argument("--number", action="store_true", help="the field holds a number")
    kind.add_argument("--text", action="store_true", help="the field holds a text (the default)")
    total = q.add_mutually_exclusive_group()
    total.add_argument(
        "--sum",
        action="store_true",
        help="a number field added up in the outputs: per subsystem (block type) or over the "
        "links of each block (interface type)",
    )
    total.add_argument("--no-sum", action="store_true", help="no longer add the field up")
    q.add_argument(
        "--all-types",
        action="store_true",
        help="change the field of this name of every other type of the section too",
    )
    writing(q)
    q = acts.add_parser(
        "field-rename",
        help="rename an own field of a type; the values in system.blocks.yaml follow",
    )
    q.add_argument("section", choices=typed)
    q.add_argument("key", help="the type (its name in the files)")
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument(
        "--all-types",
        action="store_true",
        help="rename the field of this name of every other type of the section too",
    )
    writing(q)
    q = acts.add_parser(
        "field-remove",
        help="remove an own field of a type; a field that holds values needs --drop-values",
    )
    q.add_argument("section", choices=typed)
    q.add_argument("key", help="the type (its name in the files)")
    q.add_argument("name")
    q.add_argument(
        "--drop-values",
        action="store_true",
        help="take the values of the field out of system.blocks.yaml too",
    )
    writing(q)
    p.set_defaults(fn=cmd_types)


def add_standard_parser(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    """The command `standard` and its actions."""
    p = sub.add_parser(
        "standard",
        help="save the config folder of a project as a team standard, list the standards, or "
        "apply one to a config folder (a new project starts from it)",
    )
    acts = p.add_subparsers(dest="action", metavar="action", required=True)

    def where(q: argparse.ArgumentParser) -> None:
        q.add_argument(
            "--standards",
            metavar="DIR",
            help="the standards folder (default: HDS_STANDARDS, else the user's settings folder)",
        )

    q = acts.add_parser("list", help="the standards of the standards folder")
    where(q)
    q.add_argument("--json", action="store_true", help="the list as JSON")
    q = acts.add_parser("save", help="save a config folder as the standard NAME")
    q.add_argument("name", metavar="NAME")
    q.add_argument("--config", metavar="DIR", help="the config folder (default: ./config)")
    q.add_argument("--version", help="a version text of the standard, such as 2 or 2026-12")
    q.add_argument("--description", metavar="TEXT", help="what the standard is for")
    q.add_argument("--replace", action="store_true", help="replace a standard of that name")
    q.add_argument("--dry-run", action="store_true", help="show what would be written only")
    where(q)
    q = acts.add_parser(
        "apply",
        help="copy the standard NAME into a config folder: new files are added, a file that "
        "differs stays unless --replace",
    )
    q.add_argument("name", metavar="NAME")
    q.add_argument("--config", metavar="DIR", help="the config folder (default: ./config)")
    q.add_argument(
        "--replace", action="store_true", help="also replace the files that differ (with .bak)"
    )
    q.add_argument("--dry-run", action="store_true", help="show what would change only")
    where(q)
    p.set_defaults(fn=cmd_standard)

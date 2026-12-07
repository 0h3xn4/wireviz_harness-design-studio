# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The registry of the user-visible features: where each is in the app and on the command line.

Release 5.2.0, part G (`docs/ait/DESIGN_5.2_EVERY_FEATURE_REACHABLE.md`, section 9; REQ-REACH-01).
Each `Feature` names its manual page, the example projects that show it, its entries in the app,
its commands and the functions of the scripting interface. Where a feature has no entry in the app
or no command, a reason says why, in words for a person: the manual page *Examples* prints the
reasons (`python -m tools.gen_feature_docs`). `tests/test_feature_reach.py` holds every command of
the parser, every `act-*` action of the window and every setting to this table, so a new one fails
the tests until its other half, or the reason, is written here.

An entry in the app is one of these:

- `act-NAME`: the object name of an action of the main window (its menu path goes on the page);
- `widget:NAME`: the object name of a widget in the window or in a window that the guard opens
  (the Engineering values window, the import wizard, the Export window);
- `string:NAME`: a text of `gui.strings` that the code of the app uses, for an entry that only
  exists in a state (a context menu, a button of a card, a tab of a selected harness);
- `setting:FILE.KEY`: a row of the page *Settings > All settings* (5.2.0, pull request 3), the
  widget `setting-FILE-KEY`.

While the later pull requests of 5.2.0 are open, each gap is a reason made by `later`, which names
the pull request that closes it. That pull request deletes the reason and names the entry or the
command. No Qt here.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# The pull requests of the design of 5.2.0 (section 17) that close a gap of this table.
PULL_REQUESTS: dict[int, str] = {
    2: "one planner for a setting; settings --set for every key",
    3: "the page Settings > All settings",
    4: "Release rules, Parts library and the run record",
    5: "fill from a standard profile",
    6: "waive and Take back",
    7: "import-interfaces",
    8: "the import wizard: build data, plug-in importers, the import templates",
    9: "every place from every role",
    10: "import-connections",
}

PLANNED = re.compile(r"Planned: 5\.2\.0, pull request (\d+)\.")


def later(pr: int, text: str) -> str:
    """A reason for a gap that pull request `pr` of 5.2.0 closes: the words, then the plan."""
    if pr not in PULL_REQUESTS:
        raise ValueError(f"no pull request {pr} in the design of 5.2.0")
    return f"{text} Planned: 5.2.0, pull request {pr}."


def planned_in(reason: str) -> tuple[int, ...]:
    """The pull requests of 5.2.0 that a reason names (none for a reason that stays)."""
    return tuple(int(n) for n in PLANNED.findall(reason))


@dataclass(frozen=True)
class Feature:
    id: str  # "waiver"
    title: str  # the words of the column *Feature* of the page *Examples*
    pages: tuple[str, ...]  # manual pages: "read-and-fix-problems.md", or "../RULES.md"
    templates: tuple[str, ...]  # the example projects that show it: ("overrides-and-deviations",)
    example: str  # the words of the column *Example*; "" when no example shows it
    editor: tuple[str, ...] = ()  # "act-…", "widget:…", "string:…", "setting:FILE.KEY"
    app: str = ""  # where the entries are, in words (for the entries that are not menu actions)
    commands: tuple[str, ...] = ()  # "waive", "config --apply-profile"
    api: tuple[str, ...] = ()  # names of `harness_design_studio.api`
    no_editor: str = ""  # why there is no entry in the app (or no entry for a part of it)
    no_command: str = ""  # why there is no command (or no command for a part of it)

    @property
    def gaps(self) -> tuple[int, ...]:
        """The pull requests of 5.2.0 that still owe this feature an entry or a command."""
        return tuple(sorted({*planned_in(self.no_editor), *planned_in(self.no_command)}))


# Reasons that stay after 5.2.0.
VIEW = "No command: this is a view of the app. It changes no project."
FILES = "No command for this edit. A script can write the project files; `schema` gives their form."
DRAWN = (
    "No command: the command line does not draw a harness, a wire, a splice, a loose end or a "
    "join (the known limit of the design of 5.2.0, section 10). A script can write the project "
    "files; `schema` gives their form."
)

FEATURES: tuple[Feature, ...] = (
    Feature(
        "new-project",
        "A new project, empty or from an example; the list of the examples",
        ("examples.md",),
        (),
        "every example",
        editor=("act-new", "act-new-example", "act-sample"),
        commands=("new", "new --list"),
        api=("create_project", "list_templates"),
    ),
    Feature(
        "roles",
        "The roles, the Next step page",
        ("choose-your-role.md",),
        ("first-steps",),
        "`first-steps` (each role shows the same data)",
        editor=("act-role-electrical", "act-role-systems", "act-role-ait", "act-go-next"),
        no_command=VIEW,
    ),
    Feature(
        "quick-diagram",
        "Quick mode, *Export diagram* (SVG, PDF, PNG)",
        ("quick-diagram.md",),
        ("first-steps", "minimal-satellite"),
        "`first-steps`, `minimal-satellite`",
        editor=("act-quick", "act-export-diagram"),
        no_command=(
            "No command: Quick mode is a view of the app, and *Export diagram* saves the picture "
            "that the window shows. `export` writes the drawings of the harnesses."
        ),
    ),
    Feature(
        "draw",
        "Devices, interfaces, lanes, Guided and Expert mode",
        ("draw-the-design.md",),
        ("first-steps", "minimal-satellite"),
        "`first-steps`, `minimal-satellite`",
        editor=(
            "act-add-device",
            "act-new-interface",
            "act-connect",
            "act-arrange",
            "act-guided",
            "act-expert",
        ),
        commands=("import-devices", "add-device", "import-interfaces"),
        no_command="The diagram has no command: a script can write the project files.",
    ),
    Feature(
        "ground-equipment",
        "Ground equipment in one step: power supplies, loads, testers, a TVAC chamber flange, "
        "inhibit and enable plugs",
        ("define-a-device.md",),
        (),
        "",
        editor=("act-add-ground", "act-add-plug", "string:GSE_ITEM"),
        app="*Start from* in the windows *Add device* and *New harness*; Ctrl+K *Add ground "
        "equipment*.",
        commands=("add-device --ground",),
        no_command="No command for a plug: the command line does not draw a harness (the known "
        "limit of the design of 5.2.0, section 10).",
    ),
    Feature(
        "device-looks",
        "The looks of the devices and their *Kind*",
        ("telling-devices-apart.md",),
        ("flatsat", "minimal-satellite"),
        "`flatsat`, `minimal-satellite`",
        editor=("string:FIELD_KIND",),
        app="The field *Kind* of a selected device in the Inspector.",
        no_command=FILES,
    ),
    Feature(
        "redundancy",
        "Redundant copies, `cross-strap`, zones and lanes",
        ("redundancy-and-zones.md",),
        ("small-satellite", "flatsat"),
        "`small-satellite`, `flatsat`",
        editor=("act-redundant", "act-add-zone"),
        no_command=FILES,
    ),
    Feature(
        "generate",
        "Generate: preview, apply, undo, the self-check; one harness per pair of connectors "
        "(`per_connector_pair`) or per pair of zones (`per_zone_pair`)",
        ("generate-harnesses.md",),
        ("first-steps", "flatsat"),
        "`first-steps`, `flatsat`",
        editor=("act-generate", "widget:settings-segmentation"),
        app="*Settings > Project*: *How interfaces are grouped into harnesses*.",
        commands=("generate", "settings --set"),
        api=("generate",),
    ),
    Feature(
        "per-connector-group",
        "One harness per device connector that branches (`per_connector_group`, the start of a "
        "new project)",
        ("generate-harnesses.md", "branching-harnesses.md"),
        ("branching-harness",),
        "`branching-harness`",
        editor=("widget:settings-segmentation",),
        app="*Settings > Project*: *How interfaces are grouped into harnesses*.",
        commands=("settings --set", "generate"),
    ),
    Feature(
        "findings",
        "Errors, warnings and notes, their fixes, `drc`",
        ("read-and-fix-problems.md",),
        (),
        "every example",
        editor=("act-check", "act-issues"),
        app="The Problems panel and the Checks area list the findings.",
        commands=("drc", "check", "validate"),
        api=("run_checks", "validate", "explain_finding"),
    ),
    Feature(
        "waiver",
        "A waiver of a warning",
        ("read-and-fix-problems.md",),
        ("overrides-and-deviations",),
        "`overrides-and-deviations`",
        editor=("string:WAIVE",),
        app="*Waive…* on a warning in the Problems list and on the Review page.",
        commands=("waive", "waive --reason"),
        api=("waive", "list_waivers"),
    ),
    Feature(
        "take-back",
        "Take back a waiver or a deviation",
        ("read-and-fix-problems.md", "override-and-keep-a-history.md"),
        ("overrides-and-deviations",),
        "`overrides-and-deviations`",
        editor=("string:TAKE_BACK",),
        app="*Take back…* under a waived line of the Problems list.",
        commands=("waive --remove", "deviation --remove"),
        api=("remove_waiver", "remove_deviation"),
    ),
    Feature(
        "mating-rules",
        "The rules of mating halves and look-alike connectors, spare pins, the gap between power "
        "and return pins",
        ("read-and-fix-problems.md", "../RULES.md"),
        ("full-connectors", "overrides-and-deviations"),
        "`full-connectors` (keyed; with a spare fraction or a pin gap set, "
        "`spare-pins-low` and `power-return-adjacent` give findings), "
        "`overrides-and-deviations` (a waived `connector-lookalike`)",
        editor=("act-check",),
        commands=("drc",),
        api=("list_rules",),
    ),
    Feature(
        "engineering-values",
        "Engineering values, `config`, the demo values",
        ("fill-in-engineering-values.md",),
        ("flatsat",),
        "`flatsat` and every feature example with *(EXAMPLE)* in its name",
        editor=("act-values", "act-import-values"),
        commands=("config", "config --ampacity-csv"),
        api=("get_config", "set_config"),
    ),
    Feature(
        "standard-profiles",
        "Standard profiles (`config --apply-profile`)",
        ("fill-in-engineering-values.md",),
        (),
        "",
        editor=("act-values", "widget:config-profile-fill"),
        app="*Design > Engineering values…*: *Fill…* under the introduction.",
        commands=("config --apply-profile",),
    ),
    Feature(
        "current-rules",
        "The current rules with values (`current-over-wire`, `voltage-drop`, `bundle-current`, "
        "`current-over-contact`)",
        ("fill-in-engineering-values.md",),
        ("flatsat", "overrides-and-deviations"),
        "`flatsat`, `overrides-and-deviations` (a `current-over-wire` and a `voltage-drop` error "
        "accepted)",
        editor=("act-values", "act-check"),
        commands=("config", "drc"),
    ),
    Feature(
        "settings",
        "Settings, assumptions, `explain`, the selectable models",
        ("see-what-the-tool-assumes.md",),
        ("lengths-to-the-face",),
        "`lengths-to-the-face` (the length model `path_loops_allowance_twist`)",
        editor=(
            "act-assumptions",
            "string:WHY_EXPLAIN_SHOW",
            "widget:settings-all",
            "setting:model.length_model",
        ),
        app="*Settings > All settings*: a row for every setting. *Show the calculation* on the Why "
        "tab of the Inspector.",
        commands=("settings", "settings --set", "settings --unset", "explain"),
        api=("get_settings", "set_config", "explain"),
    ),
    Feature(
        "explain-all",
        "Every calculation of a project in files (`explain --all`)",
        ("see-what-the-tool-assumes.md",),
        (),
        "every example",
        commands=("explain --all",),
        api=("explain_all", "write_derivations"),
        no_editor=(
            "No entry: `explain --all` writes one file per calculation for a review outside the "
            "app. The app shows one calculation at a time (*Show the calculation*)."
        ),
    ),
    Feature(
        "override",
        "`override`, `deviation`, the journal",
        ("override-and-keep-a-history.md",),
        ("overrides-and-deviations",),
        "`overrides-and-deviations`",
        editor=("act-journal", "string:DEVIATE"),
        app="*Accept as deviation…* on an error in the Problems list.",
        commands=("override", "deviation", "journal"),
        api=(
            "set_override",
            "clear_override",
            "get_overrides",
            "accept_deviation",
            "list_deviations",
            "get_journal",
            "start_journal",
        ),
    ),
    Feature(
        "imports",
        "Imports: interfaces, parts, lengths, build data; the import record, `imports`",
        ("import-data.md",),
        ("imports-from-files",),
        "`imports-from-files`",
        editor=("act-import", "act-import-parts", "act-import-lengths", "act-import-build-data"),
        commands=(
            "import-parts",
            "import-lengths",
            "import-build-data",
            "import-interfaces",
            "imports",
        ),
    ),
    Feature(
        "kicad",
        "A KiCad netlist, fixed pins, a signal map",
        ("import-kicad-pinouts.md",),
        ("imports-from-files", "names-and-ports"),
        "`imports-from-files`, `names-and-ports` (the signal map)",
        editor=("act-import-netlist", "widget:settings-signal-map"),
        app="*Settings > Project*: *Signal map*.",
        commands=("import-netlist", "import-netlist --signal-map", "config --signal-map"),
    ),
    Feature(
        "device",
        "A device: pins, signals, roles, directions, fixed pins, `import-pinout`, `export-pinout`",
        ("define-a-device.md",),
        ("full-connectors", "imports-from-files"),
        "`full-connectors`, `imports-from-files` (the pinout of GYRO1)",
        editor=("act-import-pinout", "string:DV_FILL", "string:DV_EXPORT"),
        app="*Fill…* and *Export pinout…* on the Devices tab.",
        commands=("import-pinout", "export-pinout"),
    ),
    Feature(
        "full-connectors",
        "Device connectors with a signal on every pin",
        ("define-a-device.md",),
        ("full-connectors",),
        "`full-connectors`",
        editor=("string:DV_ASSIGN",),
        app="*Assign…* on the Devices tab.",
        commands=("import-pinout",),
    ),
    Feature(
        "ports",
        "Ports (a named port, *Assign… Port*)",
        ("define-a-device.md",),
        ("full-connectors", "names-and-ports"),
        "`full-connectors`, `names-and-ports`",
        editor=("string:PORT_OK",),
        app="*Assign port* in the window *Choose port*.",
        commands=("import-pinout",),
    ),
    Feature(
        "far-device-names",
        "Ports named after the far device (`naming.far_device_names`), the project's signal map "
        "(`naming.signal_map`)",
        ("define-a-device.md",),
        ("names-and-ports",),
        "`names-and-ports`",
        editor=("widget:settings-far-device-names", "widget:settings-signal-map"),
        app="*Settings > Project*: *Pins named after devices*, *Signal map*.",
        commands=("config --far-device-names", "config --signal-map"),
    ),
    Feature(
        "pin-current",
        "A current per pin, the current of a wire from its pins",
        ("define-a-device.md",),
        ("splice-from-connection",),
        "`splice-from-connection`",
        editor=("string:DV_COL_CURRENT",),
        app="The column *Current (A)* of the pin table on the Devices tab.",
        commands=("import-pinout",),
    ),
    Feature(
        "pin-rows",
        "The rows of pins on the face of a connector, the column *Pin row*, `pin-rows`",
        ("pin-rows-of-a-connector.md",),
        ("full-connectors",),
        "`full-connectors`",
        editor=("string:DV_CARD_ROWS",),
        app="*Pin rows* on the card of a connector on the Devices tab.",
        commands=("pin-rows",),
        api=("row_layout_of", "set_row_layout", "clear_row_layout"),
    ),
    Feature(
        "connection",
        "A connection: pairing, *Check my connections*, *Create harness*, the connection list",
        ("connect-two-connectors.md",),
        ("splice-from-connection",),
        "`splice-from-connection`",
        editor=(
            "act-link-connectors",
            "act-link-edit",
            "act-link-rename",
            "act-link-harness",
            "act-link-show-harness",
            "act-link-delete",
            "act-check-connections",
        ),
        commands=(
            "import-connections",
            "import-connections --create-harness",
            "import-subsystem",
        ),
    ),
    Feature(
        "wires",
        "Wires drawn by hand, the gauge and colour of a wire; a generated wire changed by hand",
        ("edit-a-wire.md",),
        ("splice-by-hand", "overrides-and-deviations"),
        "`splice-by-hand`, `overrides-and-deviations`",
        editor=("act-bulk-wires", "string:HV_EDIT_TAB"),
        app="The tab *Edit wire* of a selected wire in the Drawings area.",
        commands=("override",),
        no_command=DRAWN,
    ),
    Feature(
        "wire-colours",
        "Wire colours",
        ("set-wire-colours.md",),
        ("flatsat", "splice-by-hand"),
        "`flatsat`, `splice-by-hand` (red and black on the wires drawn by hand)",
        editor=("act-wire-colours",),
        commands=("settings --set",),
    ),
    Feature(
        "harness-by-hand",
        "A harness built by hand",
        ("build-a-harness-by-hand.md",),
        ("splice-by-hand",),
        "`splice-by-hand`",
        editor=("act-new-harness",),
        no_command=DRAWN,
    ),
    Feature(
        "drawn-wire-rules",
        "The electrical rules of drawn wires (`wire-direction`, `level-conflict`)",
        ("build-a-harness-by-hand.md",),
        ("splice-by-hand",),
        "`splice-by-hand` (pin directions that agree, so no findings)",
        editor=("act-check",),
        commands=("drc",),
    ),
    Feature(
        "loose-end",
        "A cable with a loose end, a new leg, `release --accept-loose-ends`",
        ("build-a-harness-by-hand.md", "branching-harnesses.md"),
        ("loose-cable-end",),
        "`loose-cable-end`",
        editor=("act-leave-loose", "act-plug-loose", "act-unplug"),
        commands=("release --accept-loose-ends",),
        no_command=DRAWN,
    ),
    Feature(
        "routing",
        "Branch points, segments, the *Routing* table, `routing`",
        ("branching-harnesses.md",),
        ("branching-harness", "flatsat"),
        "`branching-harness`, `flatsat`",
        editor=("string:RT_TITLE",),
        app="The table *Routing* of a harness in the Drawings area.",
        commands=("routing",),
    ),
    Feature(
        "join",
        "*Join into one harness*",
        ("branching-harnesses.md",),
        (),
        "",
        editor=("string:JOIN_MENU",),
        app="*Join into one harness…* in the menu of a harness drawn by hand (right-click it).",
        no_command=DRAWN,
    ),
    Feature(
        "splice-by-hand",
        "A splice drawn by hand (a splice part, *Add splice*, *Splice this wire*, the column "
        "*Via*, the tests through a splice)",
        ("splices.md",),
        ("splice-by-hand",),
        "`splice-by-hand`",
        editor=("string:SP_ADD", "string:SP_SPLICE_WIRE"),
        app="*Add splice* and *Splice this wire* in the splice panel of a harness.",
        no_command=DRAWN,
    ),
    Feature(
        "splice-from-connection",
        "A splice from a connection (a junction)",
        ("splices.md", "connect-two-connectors.md"),
        ("splice-from-connection",),
        "`splice-from-connection`",
        editor=("act-link-edit", "act-link-harness"),
        commands=("import-connections --splice-part",),
    ),
    Feature(
        "lengths-to-the-face",
        "Lengths to the mating face, the depths of connector and backshell parts",
        ("lengths-to-the-face.md",),
        ("lengths-to-the-face",),
        "`lengths-to-the-face`",
        editor=("widget:settings-length-reference", "string:INS_PART_DEPTH"),
        app="*Settings > Project*: *Segments are measured to*; *Depth (mm)* of a part in the "
        "Inspector.",
        commands=("settings --set",),
        api=("set_length_reference",),
    ),
    Feature(
        "build-data",
        "Strip lengths, contacts and crimp tools, accessories",
        ("enter-the-build-data.md",),
        ("build-data-and-as-built",),
        "`build-data-and-as-built`",
        editor=("string:HV_EDIT_TAB", "string:HV_ACCESSORIES_TAB", "act-import-build-data"),
        app="The tabs *Edit wire* and *Accessories* of a harness in the Drawings area; "
        "*File > Import > Import build data…* for a table.",
        commands=("import-build-data",),
    ),
    Feature(
        "shields",
        "Shield groups, the grounding concept, where a shield end lands",
        ("enter-the-build-data.md",),
        ("shields-and-ends",),
        "`shields-and-ends`",
        editor=("string:GD_END_A",),
        app="*Shield end A* and *Shield end B* in the window *Change group*.",
        commands=("import-build-data",),
        api=("set_shield_end",),
    ),
    Feature(
        "outputs",
        "The build workbook, the PDF drawings, the system files",
        ("export-the-outputs.md",),
        ("build-data-and-as-built",),
        "every example (`export`); `build-data-and-as-built` (the build data in the workbook)",
        editor=("act-export",),
        commands=("export", "export --drawings", "verify", "verify --outputs"),
        api=("export", "verify"),
    ),
    Feature(
        "harness-plans",
        "The harness plans, `document` (the Cover), the colour code by pin, the *Production* sheet",
        ("export-the-harness-plans.md",),
        ("build-data-and-as-built",),
        "`build-data-and-as-built`",
        editor=("act-document", "act-plan-settings"),
        commands=("document", "export --harness-plan", "settings --set"),
        api=("set_config",),
    ),
    Feature(
        "icd",
        "The interface control document (PDF): `icd`, `export --icd`",
        ("export-the-icd.md",),
        ("full-connectors", "imports-from-files"),
        "`full-connectors`, `imports-from-files` (the source ICD and the levels of the pins)",
        editor=("widget:export-icd",),
        app="*Include the interface control document (PDF)* in the window *Export*.",
        commands=("icd", "export --icd"),
        api=("write_icd", "export"),
        no_editor=(
            "The editor writes the document with the export, without a number, an issue or a "
            "date; `icd --number --issue --date` gives them."
        ),
    ),
    Feature(
        "naming",
        "Name patterns, label formats, the title block",
        ("naming-and-title-block.md",),
        ("build-data-and-as-built", "released-harness"),
        "`build-data-and-as-built` (the label format, the title block), `released-harness` (the "
        "author, checker and approver)",
        editor=(
            "widget:settings-label-format",
            "setting:naming.harness",
            "setting:naming.wire",
            "setting:titleblock.fields",
        ),
        app="*Settings > Project*: *Label format*. *Settings > All settings*: the name patterns "
        "and the title block.",
        commands=("settings --set",),
    ),
    Feature(
        "release",
        "Review, release, the gates, the review checklist and its ticks, different people",
        ("release-a-harness.md",),
        ("released-harness",),
        "`released-harness`",
        editor=(
            "act-review",
            "act-release",
            "widget:settings-checklist",
            "widget:settings-distinct-roles",
        ),
        app="*Settings > Project*: *Review checklist*, *Release rules*.",
        commands=(
            "review",
            "release",
            "release --date",
            "config --review-checklist",
            "config --distinct-roles",
        ),
    ),
    Feature(
        "versions",
        "A new version, `diff`, `log`, the version report",
        ("change-a-released-harness.md", "versions.md"),
        ("released-harness",),
        "`released-harness`",
        editor=("act-revise", "act-history", "act-changes"),
        commands=("new-version", "revise", "diff", "log"),
    ),
    Feature(
        "compare",
        "`compare` of two project folders",
        ("change-a-released-harness.md",),
        (),
        "",
        commands=("compare",),
        no_editor="No entry: `compare` compares two project folders, and the app opens one.",
    ),
    Feature(
        "git-and-ci",
        "`.gitattributes`, `check`, a build script for CI",
        ("use-git-and-ci.md",),
        (),
        "every example",
        commands=("check",),
        no_editor=(
            "No entry: Git and a CI job work on the project folder outside the app. "
            "*Design > Run checks* runs the same rules in the app."
        ),
    ),
    Feature(
        "merge-fix",
        "`merge-fix`",
        ("use-git-and-ci.md",),
        (),
        "",
        commands=("merge-fix",),
        no_editor="No entry: `merge-fix` repairs a project after a Git merge, outside the app.",
    ),
    Feature(
        "device-library",
        "The device library: a library folder, `add-device`, `update-device`, `save-device`, a "
        "number of the same device, subsystems",
        ("use-the-library.md",),
        ("device-library",),
        "`device-library`",
        editor=("act-library", "act-library-folder", "act-project-libraries", "string:DV_LIB_SAVE"),
        app="*Save to library…* on the Devices tab.",
        commands=(
            "libraries",
            "add-device",
            "update-device",
            "save-device",
            "import-devices",
            "export-devices",
            "import-subsystem",
            "export-subsystem",
        ),
    ),
    Feature(
        "device-checked",
        "The checked state of a device (`device-checked`)",
        ("use-the-library.md",),
        ("device-library",),
        "`device-library`",
        editor=("string:DV_CHECK_MARK",),
        app="*Mark as checked…* on the Devices tab and in the library window.",
        commands=("device-checked",),
        api=("set_device_checked", "clear_device_checked"),
    ),
    Feature(
        "parts-library",
        "The approved parts and the parts library: its name, version, source and date",
        ("import-data.md",),
        ("imports-from-files",),
        "`imports-from-files`",
        editor=("act-import-parts", "widget:settings-parts-library"),
        app="*Settings > Project*: *Parts library*.",
        commands=("import-parts", "library", "import-parts --library-source"),
    ),
    Feature(
        "scripting",
        "`--json`, the Python interface",
        ("script-the-tool.md",),
        (),
        "every example; the scripts of [`examples/scripting/`](../examples/scripting/README.md)",
        commands=("check --json",),
        api=("load_project", "save_project", "validate", "run_checks", "generate", "export"),
        no_editor=(
            "No entry: `--json` and the Python interface are for scripts. The app does the same "
            "work by hand."
        ),
    ),
    Feature(
        "export-data",
        "`export-data`, the run record",
        ("export-the-data.md",),
        (),
        "every example; [`examples/open-data/`](../examples/open-data/)",
        editor=("widget:export-open-data", "widget:export-run-record"),
        app="*File > Export…*: *Include the open data*, *Write a run record*.",
        commands=("export-data", "export-data --run-record", "export --run-record"),
        api=("export_data",),
    ),
    Feature(
        "extensions",
        "Extensions: a data rule, a table, a Python plug-in, `extensions`, `trust`",
        ("extend-the-tool.md",),
        ("extensions",),
        "`extensions` (the plug-in stays untrusted)",
        editor=("act-extensions", "act-import"),
        app="*Help > Extensions…*; the importers of a trusted plug-in are kinds of the import "
        "wizard (*File > Import*), under *From extensions*.",
        commands=("extensions", "trust", "import-plugin"),
        api=("list_extensions",),
    ),
    Feature(
        "workflow",
        "`workflow`, the nine steps",
        ("follow-the-workflow.md",),
        (),
        "every example",
        editor=("act-go-next",),
        commands=("workflow",),
        api=("get_workflow",),
    ),
    Feature(
        "asbuilt",
        "The as-built record (`export-asbuilt`, `import-asbuilt`, `asbuilt`)",
        ("record-what-was-built.md",),
        ("build-data-and-as-built",),
        "`build-data-and-as-built`",
        editor=("act-export-asbuilt", "act-import-asbuilt"),
        commands=("export-asbuilt", "import-asbuilt", "asbuilt"),
        api=("get_asbuilt", "import_asbuilt", "write_asbuilt_sheet"),
    ),
    Feature(
        "asbuilt-gate",
        "The as-built gate of a release and the tolerances of the as-built report",
        ("record-what-was-built.md", "release-a-harness.md"),
        ("build-data-and-as-built",),
        "`build-data-and-as-built`",
        editor=("act-release", "widget:settings-asbuilt-gate", "widget:settings-cut-tolerance"),
        app="*Settings > Project*: *Release rules*. The Release window asks for a reason when the "
        "as-built records are not complete.",
        commands=("settings --set", "release --accept-asbuilt"),
    ),
    Feature(
        "signal-words",
        "The words of a signal pair and of the two ends of a line (`naming.pair_suffixes`, "
        "`naming.signal_counterparts`)",
        ("see-what-the-tool-assumes.md", "naming-and-title-block.md"),
        (),
        "every example",
        commands=("config --counterparts", "settings --set"),
        editor=("setting:naming.pair_suffixes", "widget:settings-counterparts"),
        app="*Settings > All settings*: the endings of a pair. *Settings > Project*: *Release "
        "rules*, the words of the two ends of a line.",
    ),
    Feature(
        "migrate",
        "`migrate`, the question of the app when a project is in an older format",
        ("upgrade-a-project.md",),
        (),
        "",
        editor=("string:UPGRADE",),
        app="*Upgrade* in the question *Older project format* when you open an older project.",
        commands=("migrate", "migrate --dry-run"),
    ),
    Feature(
        "files-and-templates",
        "`schema`, `templates`, `new --annotate-config`",
        ("../CLI.md",),
        (),
        "every example",
        commands=("schema", "templates", "new --annotate-config", "settings --annotate"),
        editor=("act-import-templates",),
        no_editor=(
            "No entry for `schema` and `--annotate-config`: they are for people who edit the "
            "project files in a text editor."
        ),
    ),
)

# Commands of the parser that are not a feature, with the reason (none today).
NOT_FEATURES: dict[str, str] = {}

# The actions of the main window that are not a feature of their own, by group, with the reason.
WINDOW_ACTIONS: dict[str, tuple[str, tuple[str, ...]]] = {
    "edit": (
        "Edits and selection on the diagram. The command line has no diagram; every command is "
        "one step of its own, and a script can write the project files.",
        (
            "act-undo",
            "act-redo",
            "act-delete",
            "act-delete-harness",
            "act-duplicate",
            "act-select",
            "act-select-all",
            "act-find",
            "act-align-left",
            "act-align-right",
            "act-align-top",
            "act-align-bottom",
            "act-align-hcenter",
            "act-align-vmiddle",
            "act-distribute-horizontal",
            "act-distribute-vertical",
        ),
    ),
    "view": (
        "How the diagram shows on the screen. It changes no project.",
        (
            "act-zoom-in",
            "act-zoom-out",
            "act-zoom-100",
            "act-zoom-selection",
            "act-fit",
            "act-minimap",
            "act-snap",
            "act-labels",
            "act-legend",
            "act-connection-ends",
            "act-problem-notices",
            "act-reduce-motion",
        ),
    ),
    "appearance": (
        "Choices of the person who uses the app (the theme and the size). A project does not "
        "hold them.",
        (
            "act-theme-light",
            "act-theme-dark",
            "act-theme-system",
            "act-dark",
            "act-scale-100",
            "act-scale-125",
            "act-scale-150",
            "act-scale-200",
        ),
    ),
    "panes": (
        "The panels of the window. They change no project.",
        ("act-next-pane", "act-prev-pane", "act-show-panels", "act-problems", "act-reset-layout"),
    ),
    "go": (
        "The Go menu moves between the areas of the window. It changes no project.",
        (
            "act-go-home",
            "act-go-settings",
            "act-go-asbuilt",
            "act-go-review",
            "act-go-diagram",
            "act-go-harness",
            "act-go-lists",
            "act-go-checks",
            "act-go-releases",
            "act-go-devices",
            "act-go-interfaces",
            "act-go-units",
        ),
    ),
    "files": (
        "Each command reads the project folder and writes its changes. The command line has "
        "nothing to open, save or close.",
        ("act-open", "act-save", "act-save-as", "act-quit"),
    ),
    "help": (
        "Help in the app. On the command line, `--help` of each command and `docs/CLI.md` give "
        "the help.",
        ("act-about", "act-guide", "act-glossary", "act-commands"),
    ),
    "jobs": (
        "It stops a check that runs in the app. Ctrl+C stops a command.",
        ("act-cancel-check",),
    ),
}

# Commands that pull requests of 5.2.0 add. While one is not in the parser, the feature that will
# name it holds a reason; the guard fails when it arrives, so that the reason goes.
PLANNED_COMMANDS: dict[str, int] = {}

# Settings with a field in the app today, but for the engineering values: the Engineering values
# window has a field `value-FILE-KEY` for each of `configcheck.NEEDS` and `OPTIONAL_NEEDS`.
SETTING_FIELDS: dict[str, str] = {
    "segmentation.mode": "widget:settings-segmentation",
    "model.label_format": "widget:settings-label-format",
    "model.length_reference": "widget:settings-length-reference",
    "naming.review_checklist": "widget:settings-checklist",
    "naming.far_device_names": "widget:settings-far-device-names",
    "naming.signal_map": "widget:settings-signal-map",
    "generation.wire_colour_by_signal": "act-wire-colours",
    # the group Release rules of Settings > Project (pull request 4)
    "naming.release_distinct_roles": "widget:settings-distinct-roles",
    "naming.release_requires_asbuilt": "widget:settings-asbuilt-gate",
    "naming.signal_counterparts": "widget:settings-counterparts",
    "generation.asbuilt_cut_tolerance_mm": "widget:settings-cut-tolerance",
    "generation.asbuilt_strip_tolerance_mm": "widget:settings-strip-tolerance",
}

# Settings whose one field is their row on *Settings > All settings* (pull request 3; every
# setting has a row there, `setting-FILE-KEY`, and these are edited in it). The five of the
# group Release rules (pull request 4) moved to `SETTING_FIELDS`.
ROW_ONLY: tuple[str, ...] = (
    "model.bundle_basis",
    "model.length_model",
    "model.cut_allowance_m",
    "model.twist_takeup_fraction",
    "model.drop_model",
    "model.resistivity_temperature_coefficient",
    "model.resistivity_reference_temperature_c",
    "model.mass_model",
    "model.pin_allocation_categories",
    "model.pin_fit_strategy",
    "model.connector_choice",
    "model.readiness_blocking",
    "model.return_path_categories",
    "model.return_path_conductors",
    "model.single_path_conductors",
    "model.service_loops_per_wire",
    "model.bom_wire_allowance_fraction",
    "model.bom_contact_spare_fraction",
    "model.label_wire_template",
    "model.label_connector_template",
    "naming.harness",
    "naming.box_connector",
    "naming.cable_connector",
    "naming.wire",
    "naming.shield",
    "naming.branch",
    "naming.segment",
    "naming.pair_suffixes",
    "titleblock.fields",
    "segregation.forbid_nominal_with_redundant",
    "segregation.forbid_pyro_with_other",
    "derating.contact_rating_key",
    "derating.rf_power_factor",
    "derating.partial_load_factor",
    "generation.default_gauge_awg",
    "generation.wire_part_by_construction",
    "emc.classes",
)

# The settings of the harness plans (`config/harness_plan.json`, `settings.PLAN_SETTINGS`): a field
# in the app (Settings > Harness plan); `settings --set` takes them since pull request 2.
PLAN_SETTINGS: dict[str, str] = {
    "harness_plan.colour_rule": "act-plan-settings",
    "harness_plan.colour_codes": "act-plan-settings",
    "harness_plan.notes": "act-plan-settings",
}


def feature(feature_id: str) -> Feature | None:
    return next((f for f in FEATURES if f.id == feature_id), None)


def window_actions() -> dict[str, str]:
    """Every action of `WINDOW_ACTIONS` with the reason of its group."""
    return {name: reason for reason, names in WINDOW_ACTIONS.values() for name in names}


def named_actions() -> set[str]:
    """The `act-*` names that features name."""
    return {e for f in FEATURES for e in f.editor if e.startswith("act-")}


def named_commands() -> set[str]:
    """The commands (first word) that features name."""
    return {c.split()[0] for f in FEATURES for c in f.commands}


def reasons() -> list[str]:
    """Every reason of the registry, in its order (for the checks of their form)."""
    out = [r for f in FEATURES for r in (f.no_editor, f.no_command) if r]
    out += [reason for reason, _ in WINDOW_ACTIONS.values()]
    out += [*NOT_FEATURES.values()]
    return out


def open_gaps() -> dict[int, list[str]]:
    """The pull requests of 5.2.0 that still owe something, with the features that wait for each.
    The preparation of 5.2.0 (pull request 11) expects this to be empty."""
    out: dict[int, list[str]] = {}
    for f in FEATURES:
        for pr in f.gaps:
            out.setdefault(pr, []).append(f.id)
    return dict(sorted(out.items()))

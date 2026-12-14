# Changelog

This page lists the changes of Harness Design Studio (`hds`). The changes of WireViz itself are in [`docs/CHANGELOG.md`](docs/CHANGELOG.md), the unchanged upstream file.

`harness-design-studio --version` (short: `hds --version`) shows the version of the tool and of WireViz, for example `harness-design-studio 6.7.0 (WireViz 0.4.1)`.

## 6.16.0

For systems engineers and AIT: the block diagram editor in the Workbench, the harnesses checked against the planned diagram and tied to its interfaces, requirement IDs with a trace matrix, a mass and length budget, and one project report in the Workbench. Every rule report and plan has two more rule lines, every plan has the new sheet *Budget*, and `drc --project` has a new column.

- **Block diagram editor.** *File > Block diagram…* (`Ctrl+Shift+B`) opens the block diagram `system.blocks.yaml` of the folder of the open harness, or of a chosen folder (an empty diagram when there is none yet), in a window of its own beside the harness, one window per folder. Click, Ctrl+click or drag a rubber band to select; drag to move (a block or a subsystem frame drops into the innermost frame under its centre, a frame moves with its contents and grows round them, positions snap to a grid of 10); drag from the edge of a block to another block, or use *Link* (`L`), to add an interface of the type chosen in the toolbar; double-click empty ground to add a unit. The toolbar has Save, Undo, Redo, Unit (`B`), EGSE, GSE, Facility, Subsystem (round the selection), Link with its type, Delete, Fit, Check and Export. *Properties* edits a block (name, type, the models FM, EM, QM and Flatsat of a flight unit, subsystem, library device, notes), a subsystem frame, an interface (name, type, notes, swap ends, harnesses needed per model) and the diagram title. Undo and redo take one step per change; cut, copy and paste go through the clipboard with free names and new interface ids; *Align left* and *Align top* line up the selection. *Export picture…* writes the same SVG or PNG as `blocks export`, *Export list…* writes `.ods`, `.csv`, `.txt` or `.json`, and *Copy as picture* copies it. The file is safe as a harness is: a lock file opens it read-only in a second Workbench, an autosave copy `system.blocks.yaml.autosave` is written once a minute and offered on the next open, and closing asks before unsaved work is lost.
- **Harnesses against the block diagram.** The new command `harness-design-studio blocks verify [DIR] [--model M] [--json]`, also the *Check* button of the editor, lists each planned interface and model as *done* (with its harnesses), *open* (no harness yet) or *problem*. A harness belongs to a planned interface when it names it in the new sidecar field `harness.implements`, or else when its ends mate the two blocks (`mates_device`) and name the interface (connector field `interface`, compared without case, spaces, `-` and `_`); the harness kind gives the model. Warnings: `not-planned`, `not-in-diagram`, `not-named`, `kind-not-model`, `no-kind`, `not-listed` (a tied harness joins a pair that its list leaves out) and `not-wired` (tied and both ends mated, but no wire yet). The command exits with code 1 when the diagram has an error, a harness cannot be read, or an explicit tie has a problem, else 0; an open interface does not fail it. The JSON has `problems` and a `problem` per interface. It only reads.
- **Harness tied to an interface of the block diagram.** The new optional sidecar field `harness.implements` lists the interface ids of the block diagram of the folder that the harness implements, for example `implements: [IF-1, IF-3]` (a strict list; an empty list is no key; in the JSON Schema). Files without it stay valid and unchanged. The new error rule `interface-tie` checks each id: it must be in the diagram, a connector of the harness must mate each of the two blocks (`mates_device`), the harness kind must be a model of both blocks (a link to an EGSE, GSE or facility block takes any kind), and no other harness of the folder of the same kind may implement it too. A harness without a kind is a warning. The rule is not checked without `implements` or for a harness that is not saved. **Because it is an error, an `interface-tie` finding blocks `drc --release` and `export --release` and is a blocker in `drc --project`.** The Inspector of a harness has the field *Implements* (ids separated by commas), which shows what each interface is (for example `IF-3: OBC ↔ Payload, RS422 data`), and *Show in block diagram*.
- **Link status in the block diagram window.** *Show* draws the plan or the state of the harnesses for all models or for FM, EM, QM or Flatsat (all models by default when the folder has harnesses): a solid line with the harness names when built, grey dashed when not built yet, red for a problem, pale when not needed, with a legend. The harness that is open in the Workbench is highlighted and named in the status bar, and the Properties of a block or interface show its state. *New harness…* (`Ctrl+Shift+H`) makes a harness from the selected links with only its end connectors: the library device connectors whose `interface` matches (others can be ticked), else one connector named after the block with one pin to fill in, each with `mates_device`, the chosen model as kind and `implements` set, but no cable and no wires. It opens unsaved in the Workbench. *Harness > Implement in open harness* adds a link to the open harness, and *View > Read harnesses again* (`F5`) reads them again; they are also read again after a save or a change on disk. *Export picture* and *Copy as picture* of the window write what it shows, with the status; `blocks export` always draws the plan, byte for byte as in 6.15.0.
- **Requirement IDs and trace matrix.** The new optional sidecar field `reqs` lists requirement IDs on the harness (`harness.reqs`), a connector (`connectors.<c>.reqs`) and a wire (`wires.<cable>.<wire>.reqs`), each ID once, without a comma, a line break or spaces at its ends. The optional file `config/requirements.csv` (heading `id` or `id,title`; comma, semicolon or tab; UTF-8 with or without BOM) lists the known requirements; `config DIR` checks it, and when present it is an input of the provenance, so `export --check` calls the outputs stale when it changes. The new waivable warning `req-unknown` lists the IDs that the list does not have; it is not checked without any `reqs` or without the list, and it does not block a release. The harness plan gets a sheet *Requirements* (harness, requirement, title, item) after *Test*, but only when an item names an ID; other plans keep their sheets. `harness-design-studio wires --project DIR --trace FILE` writes the trace matrix of a folder as `.ods`, `.tsv` or `.csv`: with the list, a known requirement that no item names reads `not traced`, and an unknown ID reads `not in config/requirements.csv`. In the Workbench, the Inspector has *Requirements* for a connector and for one or more wires and *Harness requirements* when nothing is selected, with the IDs separated by commas.
- **Mass and length budget.** `config/parts.json` takes two optional numbers per part, `mass_g` (one piece) and `mass_g_per_m` (one metre of one wire or shield); the config check and the JSON Schema check them, and `import-parts` reads them from columns `mass_g`, `Mass [g]` or `Weight [g]` and `mass_g_per_m`, `Mass [g/m]` or `Weight [g/m]` (a heading without a unit is not read). **Every harness plan has a new sheet *Budget* after *BOM*:** the length per gauge and per cable in mm, and one mass line per connector, contact part, wire part of a cable and shield, with exact decimals, and a total. A line without a part, without a mass of its part or without a length in mm, cm or m shows `to fill in` and says why, and the total then reads `incomplete: N lines without a mass`; its `to fill in` cells are counted on *Start here* and listed on *Review*. Not counted: the jacket of a cable, sleeving, ties, labels, potting and anything else that is not a part of the sidecar. No mass is invented, and the example `parts.json` has none.
- **Mass column in the project status.** `harness-design-studio drc --project DIR` has the new column `Mass [g]` between `Blockers` and `Outputs`: the total, `at least <total> (<n> lines without a mass)`, or `to fill in (<n> lines without a mass)`. **This changes the column order of the `.csv`, `.tsv` and `.ods` exports**; a script that reads the columns by position must be updated. The summary ends with the mass of the project (a harness that cannot be read is not counted), and the JSON gains the key `mass` at the top level and per harness (`hds-project-status` stays version 1; keys are only added).
- **Project report in the Workbench.** *File > Project report…* writes one `.ods` file on all harnesses of a folder, for those who do not use the command line: choose the folder (the folder of the open harness, or another one), click *Write report…* and choose where to save (`<folder>-project-report.ods` in the folder is offered). The sheets are the same as the commands write one by one: *Report* (what each sheet holds and one summary line per part), *Status* (`drc --project`, with the mass), *Interfaces*, *Devices* and *Connections* (`wires --project`), *Trace matrix* (`wires --project --trace`, when an item names a requirement or `config/requirements.csv` exists), and *Planned interfaces* and *Diagram findings* (`blocks verify`, when the folder has a block diagram without errors). A harness that cannot be read is a row of *Status*, the parts that need every harness are then left out, and *Report* says why. The report reads the saved files, names an open harness of the folder with unsaved changes, and writes only the chosen file. The interface changes since a revision (`wires --since`) stay a command.
- **Two more rule lines.** Every rule report and harness plan has the rule lines `req-unknown` and `interface-tie`; on a harness without `reqs` and `implements` both read *not checked*, so the *not checked* count goes up by 2. As after every update, `export --check` calls the outputs exported with 6.15.0 stale because the tool version changed; exported again, their plans have the sheet *Budget* and the two rule lines.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.15.0

For systems engineers: the interfaces between the devices of a project, what changed in them since a Git revision, a status table of all harnesses of a folder, and a system block diagram model with its own command. Also the current Qt, and the fix of the Git Bash test crash of 6.14.0.

- **Interfaces between devices.** `harness-design-studio wires --project DIR` now also gives the interfaces between the devices of a folder of harnesses. The project `.ods` gets two more sheets after *Connections*, which is unchanged: *Interfaces*, one row per pair of devices and interface name (device A and its connectors, device B and its connectors, interface, harnesses and a count of connector pairs), for example `OBC | J7 | Payload | J1 | RS422 data`; and *Devices*, one row per box pin with signal, direction, level, current, function, interface, ICD document and version, harness, connector, wires and the far end traced to `device : box connector : pin`. The interface name comes from the sidecar connector field `interface` (`not given` when no end names one). `--format json` or `--export FILE.json` writes both levels as JSON (`hds-interfaces` v1, schema `hds-interfaces.schema.json` from `harness-design-studio schema`). The `.tsv` and `.csv` exports are unchanged. Nothing is written next to the harnesses.
- **Interface changes since a revision.** `harness-design-studio wires --project DIR --since REV` lists the interfaces and box pins that were added, removed or changed since a Git tag, branch or commit, for change requests, as text or as `.ods` (`--export FILE.ods`, sheets *Interface changes* and *Pin changes*) or `.txt`. A renamed interface is one removed and one added row. Exit codes are those of `diff`: 0 no change, 1 changes, 2 wrong use or a read error.
- **Status table of a project.** `harness-design-studio drc --project DIR` prints one row per harness of a folder: kind, revision, open errors and warnings, rules not checked, release blockers and whether the outputs are current, stale, modified or missing. With `--release` it gives code 1 while any harness has a blocker. `--json` (format `hds-project-status` v1) and `--export FILE.ods|.csv|.tsv` write the same table; `--outputs DIR` names the output folder of `export`. The config folder is `--config`, else `config/` in the folder. A harness that cannot be read is a row with its problem. Nothing is stored.
- **System block diagram.** A project can hold one block diagram, `system.blocks.yaml` in the harness folder: blocks of type `flight`, `egse`, `gse` or `facility`, nested subsystems, the models of a flight block (`FM`, `EM`, `QM`, `Flatsat`) and typed interfaces between blocks (`data`, `power`, `discrete`, `analog`, `rf`, `other`), any number per pair, with no connectors, pins or wires. `harness-design-studio blocks check|list|export [DIR]` checks it (code 1 on an error; links to library devices are checked against `config/library.json`), lists its interfaces (text, `.csv`, `.ods`, JSON) and draws it as SVG and PNG, with the same bytes each time. The format is in `docs/BLOCKS_FORMAT.md`, and `harness-design-studio schema` writes `hds-blocks.schema.json`. A block diagram never writes into a harness. The Workbench editor follows in a later release.
- **Harness kinds QM and Flatsat.** The sidecar field `harness.kind` and the kind folders accept `QM` and `Flatsat` beside `FM`, `EM` and `TVAC`. Existing files stay valid.
- **Qt 6.12.1.** The Workbench and the packages use PySide6-Essentials 6.12.1 (was 6.11.2). The outputs are byte-identical.
- **Git Bash test crash fixed.** The known issue of 6.14.0 is fixed: on Windows, the offline audit test no longer crashes its pytest worker under Git Bash. The canary scan of the offline audit follows no symbolic link and no Windows junction, so it no longer loops through the `Application Data` junction. CI runs the two offline audit tests under Git Bash on Windows as well.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.14.0

The roadmap after 6.13: `.ods` wire lists and ICDs, the ICD check in the Workbench, library files in the provenance, Python 3.11 or later for the wheel and the source, a hunt for flaky tests, and the last complex functions of the core split.

- **Python 3.11 or later.** The wheel and the source now need Python 3.11 or later, because Python 3.10 reached its end of life in October 2026; pip refuses the wheel on 3.10. The packages (`.deb`, `.tar.gz`, Windows setup and `.zip`) bring their own Python and are unchanged.
- **`.ods` wire lists and ICDs.** `harness-design-studio wires --import` and `verify --against` read the first sheet of an `.ods` file, with the same columns and rules as `.csv` and `.xlsx`. Row numbers in messages are the rows of the sheet. The device table import, the wire list import and the ICD check share one hardened `.ods` reader, which now also refuses a sheet with more than 100 000 rows with text.
- **Check against an ICD in the Workbench.** *Design > Check against ICD…* asks for an ICD (`.csv`, `.tsv`, `.txt`, `.xlsx`, `.xlsm`, `.ods` or a KiCad `.net`) and shows the differences of `verify --against` for the harness as it is open, unsaved edits included: kind, ICD rows, harness wires and the full text. *Show* selects the wires of a difference on the canvas, *Copy* copies the same report as the command line, and *Check again* reads the ICD again. Nothing is written and the ICD path is not stored.
- **Library files in the provenance.** When a connector names a library entry (`connectors.<c>.library`), the provenance file, the stamp of the rule report and the plan sheet *Provenance* (new row *Library file*) list the library file that holds the entry and its sidecar, with the new input role `library`. `export --check` and the Export window now call the outputs stale when such a library file changes, and mark its line `(library)`. **After the upgrade, the outputs of a harness with a library-linked connector that 6.13 exported show as out of date; export them again.** The outputs of other harnesses are byte-identical.
- **Help scrolls.** The Getting started and Help window scrolls at large display scales instead of cutting its text off; the guide and the Help describe the ICD check, `library-drift` and *Update from library*.
- **Flaky tests.** A hunt of 160 test rounds on the four CI platforms found no flaky test. Tests no longer wait for a fixed time, and a guard test keeps it so. The weekly check of the installed program runs on Ubuntu 24.04 and 26.04 and Windows 2022 and 2025. The Windows package build tries again for up to 10 s when a virus scanner holds a temporary file, instead of failing a finished build. Known issue for developers: on Windows, one offline audit test crashes its pytest worker when the suite runs under Git Bash; it passes under PowerShell, which CI uses.
- **Code structure.** The clipboard code moves from `hds.yaml_writer` into its own module `hds.clipboard`, and the seven most complex functions left in the core are split; a test keeps every core function at a complexity of 30 or less. The outputs are byte-identical.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.13.0

The roadmap after the 5.3 backlog: a release readiness check, a check of a harness against its ICD wire list, a connection list across a folder of harnesses, a warning when a connector drifts from its library entry, an accessories editor in the Inspector, and CI and the release check on Ubuntu 26.04.

- **Release readiness check.** `harness-design-studio drc FILE --release` prints the rule report and then what still blocks handing the harness over, and gives code 1 while a blocker is open; `--since REV` also prints the difference from that Git revision. `export --release` makes the outputs as before and gives code 1 while a blocker is open. Blockers are an open error, an open `part-unapproved`, `wire-end-open` or `connector-check-stale` warning, and a config file that the outputs read and that is still a placeholder (`config-placeholder`) or missing (`config-missing`, also when there is no config folder). A waiver with a reason clears a blocking warning; a sidecar waiver with the rule ID `config-placeholder` or `config-missing` and the file as target clears a config blocker. The Check window shows one line, *Release check: no blocker.* or *not ready*, with each blocker in its tooltip. Nothing is stored.
- **Check against an ICD wire list.** `harness-design-studio verify FILE --against ICD` compares the harness with a from/to wire list (`.csv`, `.tsv`, `.xlsx`) or a KiCad netlist (`.net`). It compares nets, so a splice may be listed pin to pin or wire by wire, and reports missing, crossed, miswired, extra and duplicated wires and signal names that do not match, as text or JSON (`--format json`). Exit codes are those of `diff`: 0 match, 1 differences, 2 wrong use. The ICD is read for the check only; nothing is written.
- **Connection list of a project.** `harness-design-studio wires --project DIR [--export FILE]` reads every `.yml` file of a folder with its sidecar and writes one table of the box pins the harnesses reach: device, box connector, pin, harness, connector, wire, far end and signal, as TSV, `.csv` or `.ods`. A box pin that two harness connectors reach is flagged as claimed and gives code 1. A box connector is one whose sidecar gives `mates_device` and `mates_connector`; without `mates_connector` its pins are listed as not checked. Keep the FM and EM harnesses of one box in separate folders, or they flag each other. Nothing is written next to the harnesses.
- **Library drift.** A new sidecar field `connectors.<c>.library` names the library entry a connector came from; *Add to harness*, `library add` and `library add-device` write it. The new waivable warning `library-drift` lists what differs from that entry (type, part numbers, pins, part fields, and the pin labels and interface data the entry gives). Every rule report and harness plan has this one more rule line, which reads *not checked* when no connector names an entry. `harness-design-studio library update FILE CONNECTOR` and the new *Update from library* button of the library window take the library version and keep the connector's name, wires and check record. The field is not part of the connector check record, so existing checks stay valid.
- **Accessories in the Inspector.** The Inspector has an *Accessories* table below the pins of a connector and below the shield fields of a cable, for backshells, sleeving, heat shrink and labels: type, subtype, quantity, unit, multiplier, manufacturer, MPN, supplier, SPN and part number. It writes the WireViz `additional_components` list, which WireViz already puts in the BOM and the drawing.
- **Ubuntu 26.04.** CI runs the tests and the Workbench tests on Ubuntu 26.04 as well as 24.04, the package job installs the `.deb` on clean 24.04 and 26.04 machines, and the check of a published release runs on both. The offline audit allows the Ubuntu 26.04 `timeout` command to read its own message files.
- **Greyscale drawing test.** A new test renders wire colours that look alike in grey and checks that each wire still has its colour code written in black and black outlines in the greyscale image (REQ-OUT-03).
- **Code structure.** The most complex functions of the harness plan are split, and one module (`hds.colours`) reads the private colour tables of WireViz. The outputs are byte-identical.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.12.3

The drawing now shows the revision of the harness, and the Getting started guide and the Help text describe the Workbench changes of 6.12.0.

- **Revision on the drawing.** The drawing of `hds export` and `hds render` (`.svg`, `.png` and the diagram of the `.html` page) shows `Revision <key> (<date>), P/N <pn>` at its bottom right: the last entry of the WireViz `metadata.revisions`, its date and `metadata.pn`. WireViz draws it through its own `tweak.append`; the `.yml` file does not change. The output file names and the `.bom.tsv` table stay as they were, because other tools read them.
- **Warning without a revision.** When the harness has no revision, the command line and the Export window warn that the drawing shows none and name the WireViz template `din-6771`, which also shows the revisions in a title block. The exit code does not change.
- **Getting started and Help.** The guide and the in-app Help describe the Waive window (Waived by, waiver record), waivers that no longer apply, the questions of the Config window and Use folder, untitled autosave, the error log, zoom, the Preview drawing state and WireViz warnings, the *Wire label* column and the units to type (`0.25 mm2`, `450 mm`).
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.12.2

The first release with the changes of 6.12.0 and 6.12.1: the tags `v6.12.0` and `v6.12.1` were made, but their release workflow stopped before it built the packages, so neither has release files. 6.12.2 holds every change of 6.12.0 and 6.12.1 (see below) and this fix of the release workflow.

- **SBOM step of the release build.** The step finds the package of its platform without a command that fails on the other platform's name, and the CI package job now runs it on the real packages, so a release PR checks it before a tag is made.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.12.1

The first release with the changes of 6.12.0: the tag `v6.12.0` was made, but its release workflow stopped before it built the packages, so 6.12.0 has no release files. 6.12.1 holds every change of 6.12.0 (see below) and these two fixes of the release workflow.

- **Release gate waits.** The release workflow now waits while the CI of the `master` head still runs, instead of stopping at once.
- **Linux release build.** The build upgrades only the Ubuntu libraries that have an update, so `apt-get` no longer stops on library names that are not installed.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.12.0

The fixes of the December 2026 audit: split connection sets, lengths with units, new design rules and waiver records, a per-net test plan, one export pipeline for the command line and the Workbench, safer saves, and a stricter release gate.

- **Split connection sets.** A wire written in two connection sets (`J1 -> W1`, then `W1 -> J2`) now has both ends in the view that the rules, the plan and the outputs read, so the split file and the joined file give the same results. A wire with more than two loose ends is refused with its ends named.
- **Lengths, gauges and colours.** `set_wire`, the Inspector and the wire list accept `mm`, `cm` and `m` and keep the unit of the cable; "450 mm" no longer becomes "450 m". A gauge without a unit is refused on entry. Setting one wire colour writes the full colour list that WireViz draws. The wire list gains read-only *From signal*, *To signal* and *Printed label* columns, and the `Signal` column is now *Wire label*.
- **Pins field.** Add connector and Connect pins share one range rule; dash typos such as `1–8` or `1 - 8` are refused with the range to type.
- **New design rules.** `wire-signal-mismatch` (a crossed pair or a row shifted by one), `wire-end-open`, `part-unused`, `length-missing`, `gauge-unit-missing` and `wireviz-warning`, all waivable warnings. `level-conflict` also compares plain DC voltages (`+28 V`, `28VDC`). Skipped nets are listed as not checked.
- **Waiver records.** A waiver can hold `finding`, `waived_by` and `waived_on`; when the finding text changes, the finding opens again. Sidecar numbers must be finite, and depths and strip lengths 0 or more.
- **Harness plan.** *used Cable Types* counts wires per cable and the total length rear to rear; the *Test* sheet works per net with continuity and isolation tests; every length is in mm; the Direction columns use the device view; a pin without a wire reads `not connected`; *Start here* separates values to fill in for manufacture from other values.
- **One export pipeline.** `hds export` and the Export window both use `hds.export`. The provenance file records the rule and plan checks and the Graphviz and Python versions. An export refuses to replace outputs changed since the last export unless `--force`; `--strict` fails on open errors. The window exports in the background and saves the harness first.
- **Workbench.** The config folder follows the open harness, including `config/kinds/<KIND>/`; the Config window asks before it writes; the Preview zooms, shows WireViz warnings and says when it is out of date; untitled work is autosaved; the tool import asks before it reads a misaligned pin list by position.
- **Safer files.** Save writes the `.yml` and the sidecar as one step, the lock file is created atomically, and on Windows a replace is tried again while a virus scanner holds the file.
- **Core follow-ups.** One natural sort everywhere, refused duplicate pins (`1` and `"1"`), a limit on YAML alias expansion, clearer template instance names, and KiCad import that keeps the sheet path.
- **Release and packaging.** The release waits for passing `ci` and `offline-audit` runs of the `master` head; Graphviz is pinned per platform and called by full path; the Windows bundle holds only what `dot` loads, with licences; the SBOM and the vulnerability scan cover the native libraries.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.11.0

The Workbench part of the tenth wave, from the feedback of AIT engineers: copy and paste, groups of wires, solder joints, a quick review table, the pin table in the Inspector and the import of the tool format.

- **Copy, cut and paste.** Ctrl+C, Ctrl+X and Ctrl+V (and the Edit menu) copy the selected connectors with the wires between them and their pin data. A paste gives each taken name the next free one and selects the new blocks. In a text field or a table cell the keys keep their normal text meaning. A paste with a problem changes nothing and tells why.
- **Group wires.** In the Wires view and the context menu of a wire: *Group into one cable*, *Group into a bundle* and *Ungroup cable*.
- **Solder joints.** *Add solder joint…* (toolbar and Edit menu) asks for 2 to 16 inputs and adds a part with the pins IN1…INn and OUT. *Treat as solder joint* in the context menu of a connector marks an existing part, for example a lap splice from the team's library, as one node.
- **Connect pins** is now also a toolbar button and in the context menu of a connector, with that connector as *From*.
- **Several parts at once.** The Library window has a quantity (1 to 50) next to *Add*.
- **Pin matrix tab.** A new tab next to *Wires* shows the pin matrix of the plan: each pin, its wire, colour, gauge and length, and the far pin. It follows each edit. A double click selects the wire on the canvas.
- **Pin table in the Inspector.** When one connector is selected, the Inspector shows its pin table to edit in place (pin label, function, direction, level, role, description and the new *Notes*), and a *Notes* field of the connector. *Pin table…* still opens the large window.
- **File > Import.** *Harness from the tool format…* opens a harness of a team's own WireViz tool as a new document (the notes of the import are shown; the save copies the part pictures). *Part templates into the library…* puts its templates into a library folder.
- **The requirements of 5.3.0:** 131 of 187 are met (no change).

## 6.10.0

The tenth wave, from the feedback of AIT engineers: solder joints as parts, groups of wires, copy and paste, pin notes, the import of the tool format, the plan in the 5.3 layout, part pictures from the folder of the harness, and the (auto) pin role. The last two gaps of 5.3.0 are closed.

- **Solder joint part.** A solder joint is a WireViz connector `{type: Solder joint, pins: [IN1..INn, OUT]}` with 2 to 16 inputs (next free `S<n>`) and the sidecar key `joint: true`. An existing connector (for example a lap splice drawn as a part) can be marked as a solder or crimp joint. Every rule, net and plan heading that goes through a splice goes through a joint.
- **Group wires.** Single wires become one cable or a bundle, and a cable can be ungrouped again. The wires must share gauge and length (WireViz holds one of each for a cable); different values are refused, no value is invented. A shield moves only when all wires of its cable move together.
- **Copy and paste.** Connectors and cables, with their wires and the sidecar data of their connectors, pins and wires, copy as WireViz YAML with a mark line. A paste checks the mark, the size (5 MB), safe YAML without anchors, the keys and the names; a taken name becomes the next free one (`J3` -> `J7`).
- **Pin notes and connector notes.** The sidecar pin key `notes` (Inspector and pin table) and the WireViz `notes` of a connector. The library adds 1 to 50 copies of an entry in one step.
- **Import of the tool format.** `import-tool HARNESS.yaml [--templates FILE|FOLDER]... -o OUT.yml` reads a harness of a team's own WireViz tool (`pinlevel`, `pinfunction`, parts through anchors of a templates folder) into pure WireViz and the sidecar. `library import-templates` puts its part templates into the connector library. Placeholders, unknown keys, names that WireViz or Graphviz cannot take, links and missing pictures each give a note; nothing is guessed. Only safe YAML, at most 5 MB, and no file is written outside the output or library folder.
- **The plan starts with the 5.3 sheets.** The `.ods` plan starts with `Cover`, `Change_Register`, the harness sheet (named after the harness), `Notes` and one `CON_<device>-<connector>` sheet per box connector, in the layout of HDS 5.3.0, then the ten 6.x sheets, unchanged. Values that the harness does not hold read `to fill in`. The verifier works the new sheets out again from the harness.
- **Part pictures are found from the folder of the harness and the library.** A part with a relative WireViz `image.src` failed in `library add`, the Check window and the Workbench save when the working folder did not hold the picture. The document now keeps its folder; a save copies each picture it uses next to the new file (same relative path, never out of the folder, never over a different picture).
- **(auto) pin role.** The optional key `role_map` of `config/naming.json` maps signal-name patterns to pin roles. For a pin with no stated role, the Inspector and the pin table show the role as `(auto)`. It is a display hint only: the rules and the plan read only a stated role. No mapping is shipped.
- **Fix:** a harness without wires now gives a plan.
- **The requirements of 5.3.0:** 131 of 187 are met (103 `met`, 28 `met-wireviz-way`). REQ-GUI-19 is met; REQ-OUT-16 (a release journal in the plan) is `not-on-core` under rule 7. No `gap-fits` are left.

## 6.9.0

The ninth wave, from the feedback of AIT engineers: a device for the library from the KiCad netlist of a board, or from an `.ods` table.

- **A device from a KiCad netlist.** `library import-kicad BOARD.net --name NAME` and **Import table…** in the Devices window read a KiCad netlist (KiCad 5 to 9; schematic editor: File > Export > Netlist, or `kicad-cli sch export netlist`). Only the connector parts are read (references `J*`, `P*`, `X*`; resistors, ICs and the other nets of the board do not appear). For each pin: the net name as the function (an automatic net name gives none), the direction from the KiCad pin type (input, output, bidirectional; a passive pin stays not set), the pin name as the description, and `not connected on the board` for a pin with no net. The level stays `to fill in`. The `.yml` stays pure WireViz.
- **You choose the connectors that go off the board.** A netlist does not say which connectors leave the board. The Workbench shows each connector part with a tick box and a pin preview; `--list` shows them on the command line. A connector starts unticked when the `exclude` list of `config/library.json` names it (for example the interdeck connectors J1 and J2), when its footprint is in the new `kicad.exclude_footprints`, or, with `kicad.select_field`, when the symbol field is not set. Nothing is built in.
- **New config keys.** `config/library.json` has the optional object `kicad`: `references`, `exclude_footprints`, `select_field`, `interface_field`, `type_field` (default `Value`) and `pn_field` (the WireViz `pn` of the connector). `config DIR` checks them.
- **Device tables in `.ods`.** The device table import reads `.ods` (the first sheet) as well as `.csv`, with the same columns and checks.
- **Safe reading.** A netlist or table larger than 50 MB, a netlist nested deeper than 64 levels, and XML with a DOCTYPE or entities are refused. A schematic file or another netlist format is refused with a hint how to export the netlist.
- **Release check on Windows Server 2025.** The release check unpacks the portable `.zip` with Python, because the windows-2025 runner has no `unzip`. The files of 6.8.0 now pass it on all three systems.
- **The requirements of 5.3.0:** 130 of 187 are met (no change).

## 6.8.0

The seventh and eighth waves, from the feedback of AIT engineers: devices in the library, the harness kind (FM, EM, TVAC), solder joints and 2-to-1 connections, cables in the library, a Pin matrix sheet, and the PDF documents in the installer packages.

- **Devices in the library.** Each entry file of the connector library is a device. **Edit > Devices…** lists the devices and the connectors of the selected device with their ID, interface, type and pins; **Add to harness** adds the ticked connectors as `<DEVICE>_<CONNECTOR>` (for example `OBC_J101`). The optional `exclude` list of `config/library.json` leaves out connectors (for example the interdeck connectors) by default; there is no built-in list. On the command line: `library devices` and `library add-device`.
- **Add a device manually.** **New device…** in the devices window takes the device name, its connectors and a pin table (pin, function, direction, level, description) for each connector; a paste from a spreadsheet works. **Import table…** and `library import-device TABLE.csv` read the same data from a CSV table.
- **Harness kind.** **File > New…** and the new button **New harness…** ask for the kind: FM, EM/test/standalone, TVAC or not set. The program still starts with an empty workspace. The kind is in the sidecar (`harness.kind`) and in the Inspector. A file in `config/kinds/<KIND>/` replaces the base config file of the same name for a harness of that kind. No values per kind are shipped. The rule report, the plan and the Labels sheet name the kind and the config files used.
- **Solder joints and 2-to-1 connections.** **Split wire at a splice** (Edit menu and the context menu of a wire) puts a splice into a wire; more wires can then go to the splice. The Inspector sets its termination (crimp splice or solder joint), and the Production sheet shows it. The second part of a split wire gets no length (`to fill in`).
- **Shared by design.** A pin can have the mark *Shared by design* (sidecar `shared: true`). The rule `pin-shared` skips such a pin; the new warning `pin-shared-mark` finds a mark on a pin with fewer than two wire ends.
- **Pin fields.** The Inspector and the new **Pin table…** window edit the pin label, function, direction, level, role, description and the shared mark; a paste from a spreadsheet is one undo step. A connector has an interface name.
- **Connect pins.** **Edit > Connect pins…** adds many wires in one step from lists and ranges of pins (`1-4`, `24-19`, `A1-A3`), with a preview. One pin on one side gives a fan-in or a fan-out.
- **Drawing data.** When nothing is selected, the Inspector edits the WireViz `metadata`: title, part number, company, description, notes, authors, revisions, and the template with its sheet size.
- **Cables in the library.** The library holds cables too (pure WireViz). The library window lists devices, connectors and cables, searches by name or part number (also `library list --search`), and adds a cable as the next free `W<n>`.
- **Pin matrix sheet.** The `.ods` plan has a new sheet *Pin matrix*: one block per connector or splice, with the far pins of each wire and `not connected` for a pin with no wire. The verifier checks it.
- **Colour names.** Production, Pin matrix and Cut list have a column *Colour name* (for example GNYE = green/yellow), with the colour as the cell background.
- **Review rules.** New warnings `part-number-missing`, `level-missing` and `wire-colour`. `wire-colour` reads the new optional `config/colours.json`; without the file it is `not checked`.
- **The PDF documents are in the installer packages.** The `.deb` (`/usr/share/doc/harness-design-studio/`), the `.tar.gz` and the `.zip` (`docs/`) and the Windows setup (`docs\` and a Start-menu shortcut *Documentation*) hold the PDF documents. They are no longer separate release files, and the release bundle has no PDFs.
- **The requirements of 5.3.0:** 130 of 187 are met (no change).

## 6.8.0rc1 (release candidate)

The release candidate of 6.8.0, to test the changed release workflow (the PDF documents in the packages). The same content as 6.8.0.

## 6.7.0

The sixth wave of the 5.3.0 requirements: the Workbench stays responsive with a harness of 20,000 wires, and the Inspector edits the harness label.

- **Fast edits of a large harness.** An edit now changes only the items of the canvas and the rows of the Wires table that it touches. At 20,000 wires one edit takes less than 1 s (was about 9 s), undo and redo too, and a selection takes about 0.2 s (was about 1 s). A test compares the updated canvas and table with a full build after each edit, undo and redo.
- **Smaller undo steps.** Each undo step keeps a compressed copy of the document in memory, so the memory use does not grow fast with the number of steps.
- **Pin rows at small zoom.** Below 30 % zoom the canvas hides the pin rows, which cannot be read at that size. The connectors and wires stay.
- **Harness label in the Inspector.** When nothing is selected, the Inspector shows the field **Harness label** (sidecar `harness.label`). An empty field removes it.
- **The requirements of 5.3.0:** 130 of 187 are met now (was 129).

## 6.6.1

A fix of the uninstall script of the Linux archive.

- **`uninstall.sh` removes the settings.** `./uninstall.sh` of the `.tar.gz` now also removes the settings file of the Workbench (`~/.config/harness-design-studio/Workbench.ini`, the list of recent files), and the folder when it is empty. Other files in the folder stay.

## 6.6.0

The fifth wave of the 5.3.0 requirements: a Workbench that is easier to read and to use with a screen reader, more data on the labels and the cut list, and a time test of a large harness.

- **Colours for colour-blind users.** The canvas colours for the target and the drop stay apart for protan, deutan and tritan colour vision, in the light and the dark theme. A test simulates each type and measures the colour difference.
- **Screen readers.** Each control, dialog and question box of the Workbench has an accessible name, and the canvas tells its counts of connectors, cables and wires.
- **Large text sizes.** The toolbar, the tabs, the Inspector and the dialogs stay complete at a text scale of 100 to 200 %. A long file or cable name is shortened in the middle only when there is no room; the full name stays in the accessible name.
- **All texts in one place.** The texts of the Workbench are in one module (`hds.gui.strings`), ready for a translation. The texts did not change. The theme follows the colour scheme of the system while the program runs.
- **Harness label.** The new sidecar key `harness: {label: ...}` holds the label of the harness. The Labels sheet of the plan starts with it, or shows `to fill in`. `diff` shows a change of it.
- **EMC class on the labels.** The Labels sheet shows the EMC class of each wire that has one.
- **Cut length.** The Cut list has a new column *Cut length (rear to rear)*: the length less the `depth_mm` of each face end. When a value is missing, or the units do not agree, it shows `to fill in`. The plan check computes it again.
- **Faster plans.** A plan of 2,000 wires takes about 3 s (500 wires took about 40 s before).
- **Time test of a large harness.** `tools/make_large_harness.py` makes a harness of 20,000 wires, and a CI job times each step. The rules and the plan work at this size. One edit in the Workbench takes about 15 s, so this requirement stays open.
- **Usability test kit.** `tools/usability_kit.py` writes the task sheets of a usability test and computes the SUS score and the task success rate. It takes participant codes (`P01`), not names.
- **GUI tests on the real platforms.** CI runs the Workbench tests on X11 (Xvfb) on Ubuntu and on the Windows platform, in addition to the offscreen platform.
- **The requirements of 5.3.0:** 129 of 187 are met now (was 119).

## 6.5.0

The fourth wave of the 5.3.0 requirements: more editing in the Workbench, and evidence that the installed program works offline.

- **Find and read-only open.** **Edit > Find** (Ctrl+F) selects and shows a connector, a pin, a cable or a wire. A file that cannot be written opens read-only: the title says so, and **Save** goes to **Save as**.
- **Open an example.** **File > Open example…** copies an example (with its sidecar and config folder) into a folder that you choose and opens the copy. The examples are now in the program (`src/hds/examples`, was `examples/hds`), so the installed packages have them too.
- **Recent files.** The start card and **File > Open recent** list the files that you opened last, with **Clear list**. The Workbench still starts empty and opens nothing by itself.
- **Show filter.** A **Show** box on the Harness tab shows one pin role, connector or cable and fades the rest. It changes no file.
- **Part picker.** **Add connector** and the Inspector field **Part** list the parts of a reviewed `parts.json`.
- **Connect by signal names.** **Edit > Connect by signal names** proposes the wires between the pins of two connectors with equal or counterpart signal names, and adds the chosen wires in one undo step.
- **More editing.** Delete a pin (one undo step; the Workbench asks before it deletes its wires). A cable selection edits the shield, the shield ends and moves wires into another cable. **Show** in the check window selects the target of a finding. The status bar shows the name of the last Git author, read from `.git` without Git and without the network.
- **The offline audit of the installed program.** CI and the release audit the installed `.deb` with strace and with no network. Each file that the program opens outside the work folder must be on the allow-list with a reason. Canary strings in the design data must not show up outside the project. The report is in the release bundle (`offline-audit/`). A finding stops the release.
- **Windows evidence.** The Windows audit adds firewall block rules for the run and reads the network and process events of the Windows event log, and the loaded DLLs.
- **No network-capable files in the packages.** The packages leave out QtNetwork, the TLS plug-ins and the SSL modules, and the build stops if one is still there. Getting started and About are plain text with no links.
- **The requirements of 5.3.0:** 119 of 187 are met now (was 104).

## 6.4.0

The third wave of the 5.3.0 requirements: settings from the command line, JSON Schemas, a connector library, and pinned, reproducible and checked release packages.

- **Set one config key.** `harness-design-studio config DIR --set FILE.KEY VALUE` and `--unset FILE.KEY` change one key with the checks of the loader. A refused change writes nothing. The Config window of the Workbench has the same **Set** and **Unset**.
- **Config files are strict.** Each config file now refuses an unknown key when it is read, as `plan.json` did before. A misspelt key gives a message that names it; before, the key had no effect.
- **JSON Schemas.** `harness-design-studio schema` writes a JSON Schema of the sidecar and of each config file, and a settings file for VS Code. The schemas come from the code that reads the files. Nothing is downloaded.
- **Signal map.** The new optional `config/naming.json` renames the signal names of a team to the names of the project when you import or paste a wire list, and lists each rename.
- **The source of the parts list.** `parts.json` can record the parts library (`_library`: name, version, source and date, typed by a person). `import-parts` records each file that it reads, with its SHA-256 (`_imports`).
- **Connector library.** A library is a folder of pure WireViz `.yml` entries with their pin data in the sidecar. `harness-design-studio library list`, `add` and `save` use it, and **Edit > Connector library…** opens a window with search, a pin preview, **Add to harness** and **Save selection**. The optional `config/library.json` names the folder.
- **Pinned and reproducible packages.** The packages are built from the pinned versions of `packaging/constraints.txt`. Two builds of the same commit give the same `.tar.gz`, `.zip` and `.deb`.
- **A vulnerability scan in the release.** The release workflow scans the SBOM of each platform. A known vulnerability, or a scan that cannot run, stops the release.
- **The software configuration file.** The release bundle holds `harness-design-studio-<version>-configuration.json`: the versions of each part, the commit and the SHA-256 of each release file.
- **Start check on Ubuntu.** When an OpenGL or X11 library of the computer is missing, the Workbench names it and the line to type, for example `sudo apt install libegl1`, and does not start. The command line works without them.
- **A new README** with a picture of the Workbench, the install in one table, the first steps and what the tool can do.
- **The requirements of 5.3.0:** 104 of 187 are met now (was 93).

## 6.3.0

The second wave of the 5.3.0 requirements: a larger harness plan, more design rules and the rows of pins on a connector face.

- **The harness plan has nine sheets.** *Start here* lists the open items: the wire ends that are not decided, the count of the cells that show `to fill in`, and the counts of the rule report. *Cut list* has one row per wire with the strip length at each end. *Labels* has the label of each connector and of each wire end. *Review* lists the open, waived and not checked findings of the rules, each `to fill in` cell and the sources (the ICD of each connector, the link of each part). It has no release entry. The verifier checks each new sheet and column.
- **More data in the plan.** *Production* shows the strip length at each end, an empty column *Done* to tick by hand, the splices last, and a note line on what a length runs from. A page starts before a connector block that does not fit on the page. Under the WireViz BOM, the plan counts the contact parts of the sidecar and lists the open ends. *Pinout* shows the crimp tool of the contact part (new field `crimp_tool` of a part in `config/parts.json`).
- **Labels.** A connector can have a `label` in the sidecar. The new optional file `config/plan.json` selects the label format: `sidecar` (the default) or `harness_device_connector`, for example `W001:MTQ1:J01`.
- **Rows of pins on a connector face.** The new sidecar field `rows` gives the rows of pins on the face of a connector, in the text form of 5.3.0, for example `"1:3 / 4:6"`. The rule power-return-adjacent then also finds neighbours across the rows. The plan shows a column *Pin row*, and the wire list export shows *From pin row* and *To pin row*. The Workbench inspector edits it as *Pin rows*.
- **Each rule tells how to fix a finding.** The text and JSON report, the check window of the Workbench and `docs/ECSS_RULES.md` show it. The tool changes nothing: a person makes the change.
- **New rules.**
  - On WireViz pin mates: `link-unpaired`, `link-signal-mismatch` and `link-power-return`.
  - `pin-shared`: a pin with more than one wire.
  - `depth-missing`: a length to the face of a connector with no depth.
  - Shield ends: `shield-place-not-stated`, `shield-pin-missing` and `shield-pin-wired`.
  - Currents: `current-unbalanced`, and the error `voltage-drop`, from the wire resistance in `parts.json` and the limit in `derating.json`. The arithmetic is exact. Missing data gives `not checked`, never a default value.
  - `connector-check-stale`.
- **New sidecar fields.** A wire can have an `emc_class`; the rule `emc-mixed` then runs, and the plan and the wire list show the class. A connector can record its check against the ICD (`checked_by`, `checked_on`, `checked_sha256`). `harness-design-studio drc --connector-hash ID` prints the hash to record. The rule `connector-check-stale` tells when the connector changed after the check.
- **The offline audit** accepts the Windows version query of Python (`cmd /c ver`), and only that exact command. On Windows, Python sometimes starts it when it reads the Windows version.
- **The requirements of 5.3.0:** 93 of 187 are met now (was 70).

## 6.2.1

Fixes from the end-to-end test of 6.2.0.

- **A save keeps your comments at the top.** The Workbench, `wires --import` and the other commands that save a harness kept only the data: the comment lines at the top of the `.yml` and of the `.meta.yaml` (for example the EXAMPLE marking) were lost. They stay now, also through undo. Comments further down the file are still not kept.
- **`render` reads the file as strictly as the other commands.** A key written two times in the `.yml` (the second one wins in plain YAML) is now an error with the line and the column in `render` too, as it was already in `drc`, `plan` and `export`.
- **Release check.** The check of the published files installs Graphviz for the wheel (pip users install it themselves), after the checks that show the `.deb` and the `.tar.gz` need no Graphviz.

## 6.2.0

Complete release packages, and the first work packages of the 5.3.0 requirements.

- **The packages need nothing else.** The `.deb`, the Linux `.tar.gz`, the Windows setup and the Windows `.zip` now hold the complete program: Python, the Python packages, Qt and Graphviz. They need no Python, no PySide6 and no Graphviz on the computer, and the Workbench starts from the menu at once. In 6.1.0, `dpkg -i` stopped with "dependency problems" (the package needed `python3-graphviz` and other packages of Ubuntu universe), and the Workbench of the `.deb` could not start (Ubuntu has no PySide6 package). The wheel stays the package for pip users.
- **The Debian package** installs the program in `/opt/harness-design-studio`, with the five commands in `/usr/bin`, the menu entry and the logo. It depends only on base libraries of every Ubuntu desktop (`libc6`, `libstdc++6`, `libgcc-s1`, `libgl1`, `libegl1`, `libxcb1`), so `sudo dpkg -i` works as well as `sudo apt install ./…deb`. It replaces the 6.1.0 package. If `dpkg -i` of 6.1.0 left the package unconfigured, type `sudo apt --fix-broken install` first.
- **The Linux archive** has `install.sh` (for your user, no administrator rights: the commands in `~/.local/bin`, a menu entry, the logo) and `uninstall.sh`.
- **The Windows packages** have `harness-design-studio-gui.exe` (no console window, with the logo) and `harness-design-studio.exe`. The setup puts `bin\` with all five commands on the PATH of the user, as before.
- **Licences.** `LICENSES/` in each package holds the licence of Python, of each Python package, of Qt (LGPL-3.0), of Graphviz (EPL-1.0) and of each bundled Ubuntu library.
- **Safe files.** Each key of the sidecar must name a connector, pin, cable or wire of the `.yml`, on load and on save; a YAML key written two times is an error. A save goes through a temporary file and keeps the old file as `<file>.bak`; a full disk or a missing right is a message in plain words. The Workbench tells you when the same file is open in a second Workbench and when the file changed on disk. A message about a damaged file gives the file, the line and the column, and never quotes the file. Work that is not saved goes into `<file>.yml.autosave`; the Workbench offers it when you open that file (it still starts empty). Soak and fuzz tests check random edits and damaged input.
- **Compare harnesses.** `harness-design-studio diff OLD.yml NEW.yml` lists the added, removed and changed connectors, cables, wires, connections and sidecar data. `--rev REV` compares with a Git revision (a local `git show`, no network). Text or `--format json`.
- **Provenance.** `export` writes `<harness>.provenance.json`: the tool and WireViz versions and the SHA-256 of each input and output. The harness plan has a fifth sheet, *Provenance*, and the rule report carries the same stamp. `export --check` tells whether the outputs are current; the Export window of the Workbench says it too.
- **Examples.** `examples/hds/` holds four fictitious harnesses (marked EXAMPLE) with their sidecars and config. [`docs/EXAMPLES.md`](docs/EXAMPLES.md) shows each command with its Workbench entry.
- **Traceability.** [`docs/TRACEABILITY.md`](docs/TRACEABILITY.md) traces the requirements of the tool to code and tests, [`docs/COMPONENTS.md`](docs/COMPONENTS.md) lists each module with its inputs and outputs, `tools/metrics.py` measures the code, and [`docs/FAMILY_GROUPS.md`](docs/FAMILY_GROUPS.md) is the family-group worksheet. A test keeps the import layers of the code.
- **The requirements of 5.3.0:** 70 of 187 are met now (was 48).

## 6.1.0

The names, the look and the documentation of Harness Design Studio 5.3.0, on the WireViz core.

- **The names of 5.3.0.** The program is *Harness Design Studio* again. The commands are `harness-design-studio` and `harness-design-studio-gui`; `hds` and `hds-gui` stay as short names of the same commands. Install the wheel with `pip install "harness-design-studio[gui]"`. The Python package keeps the name `hds`.
- **Release files with the names of 5.3.0.** `harness-design-studio-<version>-linux-x86_64.tar.gz`, `harness-design-studio_<version>_amd64.deb`, `harness-design-studio-<version>-windows-x86_64-setup.exe` and `-windows-x86_64.zip`, the wheel and the sdist (`harness_design_studio-<version>…`), `SHA256SUMS` and `harness-design-studio-<version>-release-bundle.tar`. The release bundle holds the SBOMs and the installer script. The release title is *Harness Design Studio <version>*.
- **The Debian package `harness-design-studio`** replaces `wireviz-hds` (6.0.x) and an installed 5.3.0 package of the same name.
- **The Windows installer updates 5.3.0.** It has the id of the 5.3.0 installer, so Windows treats it as an update of that program: it removes the files of 5.3.0 and the two PATH entries that 5.3.0 added. It puts `bin\` on the PATH of the user, so `harness-design-studio` works in a new terminal, and takes it off on uninstall. Remove an installed 6.0.x ("WireViz with Harness Design Studio") in *Settings > Apps* first: it has a different id.
- **The look of 5.3.0.** The Workbench has the colours, fonts (Inter and JetBrains Mono, in the package), icons and logo of 5.3.0. It follows the light or dark scheme of the system. The text and the marks meet the WCAG 2.2 AA contrast in both schemes. There are no roles, side rails or extra pages: the window starts empty, as before.
- **The logo in the menus.** The Debian package adds *Harness Design Studio* to the application menu of Ubuntu, with the logo. The Windows Start menu entry, the setup and the entry in *Settings > Apps* show the logo.
- **The documentation as PDF.** The release bundle holds 11 PDF documents in the layout of 5.3.0: index, installation guide, user manual, command line reference, format specification, design rules, WireViz syntax and tutorial, developer guide, support and security, requirements traceability and release notes. `python tools/build_pdfs.py` makes them from the Markdown files.
- **The requirements of 5.3.0.** [`docs/REQUIREMENTS_5.3.md`](docs/REQUIREMENTS_5.3.md) and its table show how each of the 187 requirements of 5.3.0 maps onto this tool: 48 are met, 84 can be built in later versions, 42 cannot be met on the WireViz core and 13 do not apply. A test checks that each file and test named as evidence exists.

## 6.0.1

Fixes from the end-to-end test of the published 6.0.0 files:

- **Release page.** The release has its notes again: the release workflow copies them from this file. The wheel and the source archive now come from the Linux build. In 6.0.0 they came from the Windows build and had CRLF line ends.
- **YAML syntax errors.** A YAML syntax error in a harness or in its sidecar now gives one line with the file, the line and the column, and exit code 1. In 6.0.0, `hds drc`, `plan`, `export` and `wires` showed a Python traceback.
- **`hds-gui` without Qt.** Without PySide6, `hds-gui` now tells how to install it (`pip install "hds[gui]"`) and stops with exit code 2. In 6.0.0 it showed a traceback, and `hds gui` advised a developer command.
- **No network module.** The harness plan writer no longer loads `urllib`, `http`, `socket` and `ssl` (through `xml.sax.saxutils`). It did not use the network in 6.0.0 either.
- **Clean removal.** `apt remove wireviz-hds` and the Windows uninstaller now also remove the `__pycache__` folders that Python writes. The Debian package compiles its Python files after the install, as other Debian Python packages do.
- **Updates use the new code.** The files of each build have the same fixed time stamp. After an update over 6.0.0, Python could take the old byte code of a file that kept its size (for example `hds --version` still showed 6.0.0). The Debian package and the Windows installer now remove the old byte code before they install.

## 6.0.0

The same content as the release candidate 6.0.0rc1, plus one change of the release process:

- **Release with "Run workflow".** The release workflow can start from the Actions page: "Run workflow" on `master` with the version. It makes the tag `v<version>` only when the version is the one in `src/hds/__init__.py` and the tag does not exist yet. A tag push starts a release as before.

## 6.0.0rc1 (release candidate)

A new architecture: `hds` is now a thin, offline layer over WireViz.

- **One distribution named `hds`.** The wheel, the archives and the Windows installer are named `hds-6.0.0rc1-*`. The Debian package is `wireviz-hds` (file `wireviz-hds_6.0.0rc1_all.deb`) with the version `6.0.0~rc1` in its control file, so the final 6.0.0 replaces it. The wheel holds the two packages `hds` and `wireviz` (WireViz 0.4.1, unchanged).

- **WireViz is the core engine.** The package `hds` (`src/hds`) calls `wireviz.parse()` for each harness, diagram, BOM and HTML page. It has no second data model and no second renderer. The WireViz code in `src/wireviz` is unchanged; a test compares the hash of each upstream file.
- **Pure WireViz YAML.** A harness is a normal WireViz `.yml` file. `hds` writes no custom key into it.
- **Sidecar and config.** The extra data goes into the optional sidecar `<harness>.meta.yaml` (per connector, pin and wire; waivers; layout) and the optional `config/` folder (`derating.json`, `emc.json`, `segregation.json`, `parts.json`). See [`docs/META_FORMAT.md`](docs/META_FORMAT.md).
- **No invented values.** A rule without its values is listed as *not checked*. The harness plan shows *to fill in*. The ECSS-Q-ST-30-11C values are an opt-in profile that a person must review.
- **Design rule check.** 24 rules and 3 analyses that are always listed as not checked, with their requirement IDs of ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC 3901. Waivers accept warnings only, each with a written reason. See [`docs/ECSS_RULES.md`](docs/ECSS_RULES.md).
- **Harness plan.** One `.ods` for each harness (Production, BOM, Pinout, Test), with an independent verifier.
- **Command line.** `hds render`, `drc`, `plan`, `export`, `config`, `import-parts`, `wires` and `gui`. See [`docs/CLI.md`](docs/CLI.md).
- **Workbench.** A small Qt window (`hds-gui`) that always starts empty: one toolbar, the tabs Harness, Wires and Preview, and an Inspector.
- **Platforms.** Ubuntu 24.04 or later and Windows 10/11 (64-bit). Python 3.10 or later for `hds`. Licence GPL-3.0-only.

The standalone program of the earlier versions (HDS 5.3 and older, in the folder `HarnessDesignStudio/`) is no longer on this branch. Its code, documents and full change history are on the branch `archive/standalone-hds-5.3`.

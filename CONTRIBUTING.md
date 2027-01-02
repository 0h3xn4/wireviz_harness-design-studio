# Contributing

This page tells you how to propose a change to this repository.

> This is a free, non-commercial project. There is no support, no service level and no promise of updates. A pull request can be answered late, changed or declined.

## Your first change

1. Read [The rules](#the-rules) below. The two that surprise most people: `src/wireviz` is upstream code and is never changed, and a harness `.yml` file stays pure WireViz.
2. Set up a venv and run the checks once, as in [Set up and test](#set-up-and-test), so that you know they pass before you change anything.
3. Find where your change goes in [Where a change goes](#where-a-change-goes). [Components](docs/COMPONENTS.md) describes every module of `src/hds`.
4. Write a test that fails without your change, then make the change.
5. Update the page in `docs/` that describes what you changed.
6. Run the checks again and open a pull request on a branch of its own (see [Propose a change](#propose-a-change)).

## The parts of the repository

| Part | Folder | Rules |
| --- | --- | --- |
| WireViz, the core engine (upstream) | `src/wireviz/`, `docs/` (upstream files), `examples/`, `tutorial/` | Do not change these files. Changes to WireViz itself go to the [WireViz project](https://github.com/wireviz/WireViz). Its own guide is [`docs/CONTRIBUTING.md`](docs/CONTRIBUTING.md). |
| Harness Design Studio | `src/hds/`, `tests/`, `tools/` | This page. |

## Where a change goes

| You change | Put it into | Also |
| --- | --- | --- |
| A command or an option of the command line | The module of its group in `src/hds/cli/` (see [How the code is built](#how-the-code-is-built)) | [Command line reference](docs/CLI.md) |
| A command or window of the Workbench | The layer of its kind in `src/hds/gui/`; its texts into `src/hds/gui/strings.py` | [Texts, colours and names in the Workbench](#texts-colours-and-names-in-the-workbench), [Getting started](docs/GETTING_STARTED.md) |
| A design rule | `src/hds/drc/` | [ECSS rules](docs/ECSS_RULES.md) |
| A field of the sidecar `<harness>.meta.yaml` | Its record in `src/hds/meta/` | [Sidecar and config format](docs/META_FORMAT.md) |
| A key of a file of the `config/` folder | `src/hds/config/` | [Sidecar and config format](docs/META_FORMAT.md) |
| The harness plan (`.ods`) | `src/hds/ods/` | the golden files (see [Golden files](#golden-files)) |
| The block diagram file `system.blocks.yaml` | `src/hds/blocks/`; its drawing and lists in `src/hds/block_outputs/` | [Block diagram format](docs/BLOCKS_FORMAT.md) |
| The connection overview of a harness | `src/hds/overview.py` (its model and places), `src/hds/overview_pdf.py` (its PDF), `src/hds/gui/overview_view.py` (its view on the Harness tab), `src/hds/pin_face.py` (the pin face of a connector) | [The connection overview](docs/CLI.md#the-connection-overview) |
| A list of names that a project can extend (types, models, kinds) | `src/hds/vocabulary/` | [Your own types](docs/BLOCKS_FORMAT.md#your-own-types) |
| How a harness is read | `src/hds/adapter.py`, the only entry to a harness | |
| How a harness is written | `src/hds/yaml_writer/` | |
| A document | `docs/` | not the copies in `src/hds/help/`: the release makes them |

## The rules

The full rules are in [`CLAUDE.md`](CLAUDE.md). In short:

1. WireViz is the core engine. Harness Design Studio calls `wireviz.parse()`. Do not make a second harness model, generator or renderer. There are two exceptions. The first is the system block diagram (`src/hds/blocks/`, `system.blocks.yaml`): blocks, subsystems and interfaces, with no connectors, pins or wires. It never writes wires or pins into a harness. The second is the connection overview of a harness (`src/hds/overview.py`, `src/hds/overview_pdf.py`): one box per connector with its pin face, and the wires between the same two ends grouped into one line. It reads the harness through `adapter.py`, writes nothing into it and never draws single wires, the BOM or the WireViz drawing.
2. Do not change `src/wireviz`. `tests/test_wireviz_core.py` compares the hash of each upstream file.
3. Keep the WireViz `.yml` files pure. Put extra data into the sidecar `<harness>.meta.yaml` or the `config/` folder.
4. Do not invent engineering values. A missing value gives *not checked* or *to fill in*.
5. Work offline only. `tests/test_offline.py` checks the imports.
6. Keep the Workbench small and direct.
7. Support Ubuntu 24.04 or later and Windows 10/11 (64-bit) only.
8. Put no personal data and no person or company names into code, tests or fixtures. Mark fictitious example data with `EXAMPLE`.

One more rule of design: a list of names that a user sees (block types, models, interface types, harness kinds, pin terminations, label formats) is a set of defaults, not a closed list. A project must be able to add its own, rename and remove them later (see `src/hds/vocabulary/` and `config/types.json`), and a team must be able to keep them in its standard (`src/hds/standards.py`). Names in examples and documents (`OBC`, `RS422`, `FM`) are examples only.

## Set up and test

You need Python 3.11 or later to work on the code, the same version that the program needs. Graphviz `dot` must be on the `PATH`.

On a bare Ubuntu 24.04 (for example a container), install Graphviz and the system libraries of Qt first. Without them, the GUI tests stop before they start with `ImportError: libEGL.so.1`:

```
sudo apt-get update
sudo apt-get install graphviz libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3
```

A Ubuntu desktop has these libraries already. Then, from a clone of this repository:

```
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[gui,dev]"
ruff check src/hds tests tools packaging
ruff format --check src/hds tests tools
mypy src/hds
mypy --platform win32 src/hds
QT_QPA_PLATFORM=offscreen pytest -n auto
python tools/build_installer.py --selftest
```

Do not install the PyPI package `wireviz` into the same venv: it replaces the WireViz copy of this repository (see the [README](README.md#install-from-the-source)).

### What CI runs

The GUI tests use `QT_QPA_PLATFORM=offscreen`. CI runs the same steps (`.github/workflows/ci.yml`). On Ubuntu 24.04 the job `test` also checks the format of `packaging` (`ruff format --check src/hds tests tools packaging`), the types of the tools (`mypy tools packaging/frozen_entry.py`) and the licence lines of every file (`reuse lint`, after `pip install reuse`). CI runs the tests on Ubuntu 24.04 and 26.04 and on Windows (under PowerShell, and the offline audit tests under Git Bash too). The CI jobs `gui (ubuntu-24.04, xcb)`, `gui (ubuntu-26.04, xcb)` and `gui (windows-2022, windows)` also run `tests/gui` on the real Qt platforms: `xcb` on an X server on Ubuntu and `windows` on Windows. The job `test (ubuntu-24.04, system Python 3.12)` runs the whole test suite in a venv of the system Python of Ubuntu 24.04, and `wheel (ubuntu-24.04, Python 3.11)` installs the wheel into a venv of Python 3.11, the lowest Python that it accepts, and checks it with `tools/release_check.py`. To do the same on Linux, type:

```
QT_QPA_PLATFORM=xcb HDS_XVFB_PER_WORKER=1 xvfb-run -a -s "-screen 0 1920x1200x24" pytest -n auto tests/gui
```

With `HDS_XVFB_PER_WORKER=1` each pytest worker starts an Xvfb of its own (`tests/gui/conftest.py`). On one shared X server the windows of the workers take the active window and the focus from each other, and a window that another one covers paints nothing: focus and zoom tests then fail now and then. A test that needs a painted view waits with `qtbot.waitExposed(view)`.

The workflow `real-platform` builds the wheel each Monday, installs it into a fresh virtual environment and runs the installed commands (export, rules, an offscreen Workbench start) on Ubuntu 24.04 and 26.04 and on Windows 2022 and 2025. Start it by hand from the Actions page before a release that changes the packaging. Keep a probe or a temporary workflow on its branch: `tests/test_workflows.py` fails on a workflow file it does not know.

### Tests wait for an event

A test waits for an event, not for a fixed time. A busy CI runner starts a worker thread or a timer later than your computer does, so `time.sleep`, `qtbot.wait(ms)` or a loop of `processEvents` with a `break` makes a flaky test, and a flaky test on `master` stops a release. Wait with `qtbot.waitUntil(...)`, `qtbot.waitSignal(...)` or the end of the thread pool instead. `tests/test_no_fixed_waits.py` fails on a fixed wait in `tests/`.

### The timed tests

The timed test of a large harness (`tests/test_performance.py`, marker `slow`) is not in the default run. It makes a harness of 200 connectors, 2,000 cables and 20,000 wires with `tools/make_large_harness.py`, and times the parse, the rules, the plan and its check, and the Workbench (open, four edits, undo, redo, three selection changes, redraw). The CI job `performance` runs it. Each short Workbench step runs three times (the step is taken back between the runs) and the fastest run counts against its limit: a garbage collector pause in one run is noise, a step that is slow in every run is a real slowdown. The runners of the job are not equally fast, so before the first timed step the job times a fixed piece of work of the standard library alone (`tests/runner_speed.py`, no line of HDS in it) and compares it with its time on the usual runner (`SPEED_REFERENCE`); on a slower runner every limit grows by that factor (never below 1, at most 2), the job summary shows the speed and each grown limit, and a step that passes only with this allowance gives a warning on the job. A step that is really slower is slower than the runner, so it still fails. After a change of `tests/runner_speed.py` or of the Python of the job, take `SPEED_REFERENCE` again from the job summary of a few CI runs. To run it, type `pytest -m slow -s tests/test_performance.py`. To make a large harness of another size, type `python tools/make_large_harness.py big.yml --units 50 --cables 500 --meta`. The same file times a big project (roadmap R55): `tests/project_generator.py` writes 80 blocks in 8 subsystems, 150 harnesses of 20 to 200 wires with 10 inline pairs and a requirement list, and the plan of each harness is exported next to it; the test times `drc --project` (with the test results), the test results alone, `blocks verify`, `wires --project` with its `.ods`, the plan of `blocks rename`, the System tab with the status of all links (opened, and again after one harness was saved) and Find on it. On a copy of the project in a local Git repository (tagged with the plans of 20 harnesses filled in, then a commit that reworks 10 of them) it also times the project steps since 6.37.0 (roadmap R190): `drc --project --to-fill-in`, the project report, `plan --retest --project`, `diff --project --rev`, `parts used`, `blocks list --export` with the boundary sheets, `rename-signal` (with `--dry-run`, then in 30 harnesses), `export --project`, the count of the values to fill in in the head of the System tab, and Edit > Go to… with its pin, signal and part rows. To make such a project, type `python tests/project_generator.py big-project` (`--blocks`, `--subsystems`, `--harnesses` choose another size).

### Golden files

The golden-file tests (`tests/test_golden.py`) export three reference harnesses and compare the outputs with the files in `tests/fixtures/golden/`. If you change an output on purpose, refresh the golden files:

```
HDS_UPDATE_GOLDEN=1 pytest tests/test_golden.py
```

Then read the change with `git diff tests/fixtures/golden` and commit it with your change.

### The offline audit

The offline audit (`python tools/offline_audit.py --strace --netns`) runs the steps of a user with the network blocked, plants canaries in the design data and scans the files outside the project. The section [The offline audit](.github/SECURITY.md#the-offline-audit) tells how it works. When a change makes the program open a new file outside the work folder, add an entry with its reason to `tools/offline_audit_allow.json`, and say why in the pull request.

### The usability kit

For a usability test of the Workbench, `python tools/usability_kit.py sheets OUT_DIR` writes the task sheets and an empty table of answers of three sets of tasks: the Workbench tasks of [Getting started](docs/GETTING_STARTED.md) (Part A, and two block diagram tasks of Part C on the example project), an AIT day "a change after delivery" (`ait-day-` files) and a systems engineer's day by keyboard only (`se-day-` files), both on a copy of the flatsat example that the moderator sheet tells how to prepare; `--kit ait-day` writes one set. Each task has a start state, a criterion of success, what to watch for and the reference steps, copied from Getting started. `python tools/usability_kit.py score answers.csv` finds the set by the columns of the table and gives the SUS score and the success rate of each task. The table holds participant codes such as `P01` only, never names. The release bundle holds the sheets of all three sets, the script and a README in its folder `usability-kit`, written by `tools/release_bundle.py build` from the guide of the release, so that a moderator with only the installed program can run a session and score it (`python usability_kit.py score ait-day-answers.csv` in that folder); `tools/release_bundle.py check` fails when a file of the kit is missing.

### Documents, components and the requirement trace

When you change a command, a sidecar field, a config key or a rule, update the documents in `docs/`. `tests/test_docs_sync.py` checks that the documents name each command, option, field and rule.

When you add a module to `src/hds`, give it a layer and its inputs and outputs in `tools/components.py`. The page [Components](docs/COMPONENTS.md) is made again in the release PR (`python tools/components.py`), with the counts table of [Requirements of 5.3.0](docs/REQUIREMENTS_5.3.md) and the manual pages in `src/hds/help/`; a feature branch does not change them, so that parallel branches do not conflict on them. When you add a requirement, add a row to [`docs/traceability.csv`](docs/traceability.csv). The page [Requirement trace](docs/TRACEABILITY.md) tells how.

## How the code is built

Each part of the code has its place. Put a change into the module of its kind; `tests/test_architecture.py` checks the order of the layers and the size of each module.

Keep each function of `hds` (the core, the command line and the Workbench) at 30 decision points or fewer (cyclomatic complexity as `radon cc` counts it: rank D at most). Split a function that grows past that into helpers that keep the same order of checks and messages. `tests/test_architecture.py` checks it.

- The main window (`hds.gui.main_window.MainWindow`), the harness document (`hds.yaml_writer.HarnessDoc`) and the block diagram editor of the System tab (`hds.gui.block_editor.BlockEditor`) are built in layers, one class per module (see `hds.gui.window_base`, `hds.yaml_writer` and `hds.gui.block_editor_base`). Put a new command into the layer of its kind (files, project, edits, windows of the menus, actions; on the System tab: canvas edits, harnesses of the links, ports, the file and the types, actions). A layer calls only itself and the layers below it; `tests/test_architecture.py` checks that, and that no layer class grows past 900 lines.
- The Harness tab canvas (`hds.gui.harness_canvas.HarnessCanvas`, roadmap R108) is built the same way: `hds.gui.harness_canvas_base.CanvasBase` (the state, the routes of the wires, the cable tags), `hds.gui.harness_canvas_sync.CanvasSync` (the view and the sync from the document) and `HarnessCanvas` (what the user does: selection, wire drawing, mouse and keys, the menus); the items it draws are in `hds.gui.harness_canvas_items`.
- The head of the System tab (what the highlight shows, its state line, the line of its picture, the head text) is `hds.gui.block_editor_head`: functions of the editor that `EditorBase` calls under the same method names (roadmap R172), so that the base layer keeps room; put a new command group into the layer that uses it, not into `EditorBase`. Every layer of the editor keeps the same room, 750 lines (roadmap R183): the pictures (Export picture…, Copy as picture) are in `DiagramFileCommands`, and a rename with the sidecars that follow it, Add copies… and Insert subsystem… are in `PortCommands`; a layer that grows past the room moves a whole command group into a layer that uses it.
- The Inspector (`hds.gui.inspector.Inspector`, the panel on the right, roadmap R132) is built the same way: `hds.gui.inspector_base.InspectorBase` (the state, the selection, the focus, the values shown with `refresh`, the edits taken with `set_value`), `hds.gui.inspector_sections.InspectorSections` (the editor of a field, the pin table and pin face, the accessories, the tables of the harness, the buttons) and `Inspector` (the rebuild for a new selection and the title); its fields and their writes are in `hds.gui.inspector_fields` and its widgets in `hds.gui.inspector_widgets`.
- The System tab canvas (`hds.gui.block_canvas.BlockCanvas`, roadmap R137) is built the same way: `hds.gui.block_canvas_base.BlockCanvasBase` (the state and signals, the diagram drawn with its faint parts, ports and change marks, the selection, what a screen reader hears, the bend points of the selected link), `hds.gui.block_canvas_view.BlockCanvasView` (what lies under a point, zoom and fit, the edits a drag asks for, the walk by keyboard, the menus) and `BlockCanvas` (the mouse, the keys, the right click); its sizes, colours and items are in `hds.gui.block_canvas_items`.
- The device windows (roadmap R137) are a base and one module per window: `hds.gui.device_window_base` (the columns, the replace question, the connector tree), `hds.gui.new_device_dialog` (New device… and Edit device…), `hds.gui.kicad_import_dialog` (the KiCad import) and `hds.gui.device_window` (the devices window, which opens the other two).

- The command line is the package `hds.cli`: `hds.cli.base` holds the exit codes, the output and the checks of the arguments, and each group of commands has a module of its own (`harness_commands`, `config_commands`, `wires_commands`, `library_commands`, `parts_commands`, `signal_commands`, `import_commands`, `blocks_commands`, `types_commands`, `changes_commands`) with its part of the parser. Put a new command or action into the module of its group; a command module imports only `hds.cli.base` of the command line.
- The command `blocks` has parts (roadmap R183): `blocks_base` (what its actions share), `blocks_drawing` (`export`), `blocks_edits` (`rename`, `import-list`, `new-harness`) and `blocks_propose` (`propose`), each with the parser of its actions; a part imports only `hds.cli.base` and the parts before it, and only `blocks_commands` imports them.
- The same holds for `export`: it is `harness_export`, built on `harness_base` (what the commands on one harness file share), and only `harness_commands` imports them.
- The dialogs are built on `hds.gui.dialogs` (`Dialog`, `TextDialog`, the shared helpers); a larger window gets a module of its own (as `check_dialog` or `export_dialog`) that imports no other window module. `tests/test_architecture.py` checks both, and that no such module grows past 900 lines.

- The drawing and list of the block diagram (`hds.block_outputs`), the connector library (`hds.library`) and the import of the tool format (`hds.tool_import`) are packages of modules, each built only on the modules before it: `base`, `placement`, `lanes`, `router`, `routes`, `jumps`, `label_cells`, `labels`, `picture`, `render`, `pdf_writer`, `lists`; `reading`, `writing`, `device_data`, `device_import`; `reading`, `building`, `reimport_merge`, `batch`, `templates`. Put a change into the module of its kind (a line label into `labels`, the grid of cells that the labels keep off into `label_cells`, the way of a right-angle line into `routes`, `router` or `lanes`, a KiCad change into `device_import`). The package itself only re-exports the public names of its modules: import from `hds.block_outputs`, `hds.library` or `hds.tool_import`, not from a module inside them. `tests/test_architecture.py` checks the order, the re-exports and the 900-line limit.
- The configuration (`hds.config`, roadmap R108) is split the same way: `base` (the file names, the colours, the flags), `labels` (the label pattern), `value_checks` (the checked values, the names, the families, the kinds), `library_config`, `loading` (load the `config/` folder), `edits` (write it back); and so is the independent check of the harness plan (`hds.ods.verify`): `base` (the words and columns of the plan stated again, a wire and its ends), `wire_sheets` (Production to Labels), `other_sheets` (Test, Start here, Requirements, Workmanship, provenance), `reading` (what the plan must hold, the file read again), `checking` (the comparison, `verify_plan`).
- The harness plan (roadmap R120) is split the same way: `hds.ods.plan` into `base` (the words, columns and styles, cells, leads, open ends, row heights, page breaks), `wire_rows` (the connector label and heading, Production, Cut list), `part_sheets` (Pin matrix, BOM, Budget, Pinout, Labels), `labels_list` (the label list for a label printer), `net_sheets` (the nets, Test, Requirements, Workmanship), `workbook` (Review, Start here, Provenance, the whole plan); `hds.ods.layout53` into `base`, `connector_sheets` (the box connectors, the two ends, the `CON_` sheets), `sheet_frame` and `harness_sheet` (the harness sheet in two layers: the frame with the title, widths, part tables and sums, and the pin rows on it), `cover_notes` (Cover, Change_Register, Notes, `front_sheets`); and `hds.ods.verify53` into `base`, `ends_and_labels`, `harness_rows`, `cover_notes`.
- The block diagram model (`hds.blocks`, roadmap R132) is split the same way: `base` (the words and keys of `system.blocks.yaml`, `BlocksError`, single values, requirement IDs, own fields), `items` (`Box`, `Subsystem`, `Block`, `Interface`, `Problem`, `FieldSum`), `structure` (`_Structure`: the data of the diagram and what can be asked of it), `problems` (the parts of the check), `model` (`Diagram`, built on `_Structure`: reading the file data, the edits, `check`) and `files` (load and save the file). A new question about the diagram goes into `structure`, a new edit into `model`, a new check into `problems`.
- The names a project can extend (`hds.vocabulary`, roadmap R137) are split the same way: `base` (the words of `config/types.json`, `TypesError`, the entries, the shipped names, `Types`, the own entries), `reading` (the file read and checked, the joint and splice prefixes, `load_types`), `writing` (`dump_types`, the JSON schema) and `edits` (`put`, `remove`, `rename`, the colours, lines and own fields).
- The sidecar (`hds.meta`, roadmap R160) is split the same way: `base` (the words of `<harness>.meta.yaml`, `MetaError`, the readers of a single value, the schema of a value), `records` (`HarnessMeta`, `ConnectorMeta`, `PinMeta`, `WireMeta`, `AccessoryMeta`), `changes` (`Waiver`, `Change`), `document` (`Meta`, its text) and `loading` (the strict YAML reading, `load_meta`, `check_keys`); a new sidecar field goes into its record, a new kind of value into `base`.
- The canvas edits of the block diagram (`hds.block_edit`, roadmap R160) are split the same way: `base` (the grid, places, frames, drop, nudge, reading order, resize), `links` (new links, the links of a Cut, bend points), `folding` (fold and unfold), `placing` (new blocks and frames, align, spread, same size), `copies` (redundant copies, an inserted subsystem), `pasting` (where a paste goes, Paste after Cut), `many_edits` (one change on several items) and `merging` (a change put on a file that another program changed since).

### Texts, colours and names in the Workbench

- Put each text that the Workbench shows into `src/hds/gui/strings.py` as a constant. Use a `str.format` template for a text with a value. `tests/test_gui_strings.py` fails on literal text in a Qt text call outside this module. Do not add to its short list of exceptions without a reason in the pull request.
- Take each colour, font, type size and gap from the theme package (`src/hds/gui/theme/tokens.py`). Use `theme.space(n)` or 0 for a gap. Give the light and the dark theme the same tokens. `tests/test_theme_tokens.py` fails on a colour, a font, a style sheet or a gap number outside the theme package, on a contrast below WCAG 2.2 AA, and on canvas category colours that come closer than CIEDE2000 20 for colour-blind people.
- Give each new control an accessible name. A button, a check box and a field with a form label or a buddy label get it from `a11y.name_controls`. Set the other names by hand with a text from `strings.py`. `tests/gui/test_accessibility.py` fails on a control without a name and on text smaller than 10 px.
- Test a new dialog at 100 to 200 % in `tests/gui/test_dialogs_layout.py`, with 40-character names.

### Edits on a large harness

The Workbench must stay responsive at 20,000 wires. Obey these rules when you change the edit path:

- Do not change `store.doc` in place. Make each edit through `DocStore.apply`, which edits a copy and keeps the undo step as a compressed snapshot.
- Do not rebuild the canvas or reset the Wires model after an edit. `HarnessCanvas.sync` and `WiresModel.reload` compare the new document with the items and rows that they have, and change only those that are different. Use `DocStore.wires()`, not `doc.wires()`, in code that runs on each change.
- When you add a new item or column, add it to the comparison of `tests/gui/test_canvas_sync.py`. The test does each edit, undo and redo and compares the result with a full build.
- Run `pytest -m slow -s tests/test_performance.py` and give the times before and after in the pull request.

## Licence and sign-off

- Each contribution is accepted only under GPL-3.0-only, the licence of this repository ([`LICENSE`](LICENSE)).
- Sign off each commit with `git commit -s`. With the line `Signed-off-by:` you certify the [Developer Certificate of Origin](https://developercertificate.org/).
- Use a GitHub noreply address as the author address of your commits.
- If an AI assistant wrote parts of your change, say so in the pull request. Say which tool you used and that you read and tested the result.
- Code, text or data from another source must come with a licence that allows distribution under GPL-3.0-only. Name the source and the licence in the pull request.
- A new source file starts with the two SPDX lines: `SPDX-FileCopyrightText` with the year and the holder, and `SPDX-License-Identifier` with `GPL-3.0-only`. A file that cannot hold a comment gets its lines in `REUSE.toml`; `reuse lint` checks both.

## Propose a change

1. For a change that is more than a small fix, open an issue first.
2. Work on a branch, not on `master`.
3. Write the test first. Give each bug fix a test that fails without the fix.
4. Open a pull request. Say what changed, how you tested it and what you left out.

## Report a problem

Open an issue on GitHub. See [`.github/SUPPORT.md`](.github/SUPPORT.md). Report a vulnerability privately: see [`.github/SECURITY.md`](.github/SECURITY.md). Give the output of `harness-design-studio --version`, your system, what you did, what you expected and what happened.

The older standalone program (HDS 5.3) is on the branch `archive/standalone-hds-5.3`. It is not maintained on this branch.

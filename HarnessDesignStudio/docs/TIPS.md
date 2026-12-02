# Tips

This page collects shortcuts and habits that save time once you have finished [`GETTING_STARTED.md`](GETTING_STARTED.md), and says plainly how the tool exchanges data with other programs.

## Contents

- [Keyboard shortcuts](#keyboard-shortcuts)
- [The command palette (Ctrl+K)](#the-command-palette-ctrlk)
- [Reading a busy diagram](#reading-a-busy-diagram)
- [Keep a project in Git](#keep-a-project-in-git)
- [Run the checks in a script or CI](#run-the-checks-in-a-script-or-ci)
- [Compare two versions of a design](#compare-two-versions-of-a-design)
- [Engineering values: config, profiles and the ampacity table](#engineering-values-config-profiles-and-the-ampacity-table)
- [Choose how interfaces are grouped into harnesses](#choose-how-interfaces-are-grouped-into-harnesses)
- [Wire colours](#wire-colours)
- [Waivers](#waivers)
- [Small habits](#small-habits)
- [Working with other tools](#working-with-other-tools)

Every command on this page was run with the tool before it was written down (first with version `1.0.0`; the commands with quoted output, the file counts and the headers were run again with `1.11.0`, and the model hash is written `<hash>` because it changes with every version). Some of the options need examples that are not in the 0.1.0 packages; the page says so where it matters (see [`examples/README.md`](examples/README.md)).

## Keyboard shortcuts

These are the shortcuts the app defines (read from the program's source, `gui/main_window.py` and `gui/canvas.py`). Menus show the same keys, and the tooltip of a button names its key. **Settings > Keyboard shortcuts** lists every key of the window, with a filter; the keys are fixed.

| Keys | What it does |
| --- | --- |
| Ctrl+N | New project... (one window: folder, name, example) |
| Ctrl+O | Open project... |
| Ctrl+S | Save |
| Ctrl+Shift+S | Save as... |
| Ctrl+Shift+I | Import interfaces... (a CSV or XLSX table) |
| Ctrl+Q | Quit |
| Ctrl+Z | Undo |
| Ctrl+Y or Ctrl+Shift+Z | Redo |
| Ctrl+G | Generate harnesses (a preview comes first) |
| F5 | Run the design rule check now |
| Ctrl+E | Export... (the Export outputs window) |
| Ctrl+I | New interface... |
| Ctrl+1 to Ctrl+6 | The tabs Diagram, Harness, Lists, Checks, Versions, Devices |
| Ctrl+7 and Ctrl+, | Home and Settings (the rail of the Systems engineer role does not list Home, Drawings or Outputs, but Ctrl+7, **Go > Go to Home** and the other **Go** entries open them) |
| Ctrl+Shift+M | Show or hide the Problems panel at the bottom |
| Ctrl+Shift+O | Library… (the library window beside the editor: add devices and subsystems of your team's folder, or save to it) |
| Ctrl+Shift+N | Add a device (asks for its name and ID first, then an empty device is opened in the Devices tab) |
| Ctrl+Shift+H | New harness... (a harness made by hand; the Drawings area, then its Connectors tab) |
| Ctrl+Shift+B | Edit all wires of the harness... (the same gauge, type, colour and length on many wires) |
| Ctrl+Shift+T | The Interface table (the Interfaces tab of the left panel) |
| Ctrl+Shift+J | The Device list (the Device list tab of the left panel) |
| F6 and Shift+F6 | Move the keyboard focus to the next or previous panel |
| Delete | Delete the selection (it first shows what else goes with it); in the diagram, the Interface table and the Project tree |
| C | Start the Connect tool; then click the two devices: the window Link connectors joins two connectors pin by pin |
| Ctrl+Shift+K | Link connectors… (the same window, without clicking the devices first) |
| Drag from a port | Pick up a cable at a port (a connector in Expert mode, the device in Guided and Quick mode) and put it down on a port or a device; on empty ground it stays as a loose end (click it or drag it to plug it in); the plug at the end of a connection's line picks up that end to plug it in elsewhere |
| Esc | Puts away a cable in hand or a loose end; else back to the Select tool; also clears the selection and ends the focus on a device or link |
| Ctrl+= and Ctrl+- | Zoom in and out |
| F | Fit the whole diagram in the window (diagram has the focus) |
| Shift+F | Zoom to the selection (diagram has the focus) |
| Ctrl+0 | Zoom to 100 % |
| Ctrl+wheel | Zoom at the pointer; the wheel alone scrolls, Shift+wheel scrolls sideways, middle button or Space and drag pans |
| Ctrl+A, Ctrl+D, Ctrl+F | Select all, duplicate the selected devices, find in the diagram (diagram has the focus) |
| Ctrl+Shift+L | Arrange the diagram |
| Ctrl+K | Search and commands (the command palette, next section) |
| F1 | The user guide |
| Tab | Move between devices and links with the keyboard (F6 leaves the diagram) |
| Enter or Space | Select the device or link that has the keyboard focus (with the Connect tool active, a device with the focus is picked) |
| Shift+arrow keys | Move the focused device by one grid step (10 diagram devices), in the Select tool, when the project is not read-only |
| Ctrl+C in a table | Copy the selected cells as tab-separated text (Ctrl+Shift+C adds the header row) |
| Enter or F2, Esc, Ctrl+V in a table | Edit the selected cell, keep the old text, paste a block of cells copied from a spreadsheet (one undo step) |

Everything else is in the menus: **View > Arrange diagram** tidies the devices (they stay in their lanes; Undo restores the old positions), **View > Interface size** offers 100, 125, 150 and 200 % (the first size follows your screen), **View > Theme** (also **Settings > Appearance**) follows the system or is Light or Dark, **View > Reduce motion** turns off the fades and slides, and **Show overview map**, **Show legend**, **Snap to grid** and **Show all link labels** switch those on and off. Switching between **Guided** and **Expert** mode never changes data. **View > Role** (Systems engineer, Electrical engineer or AIT engineer; the **Role** button of the top bar does the same) chooses how much of the window is on screen; **View > Quick mode** shows only what a quick block diagram needs, and **File > Export diagram…** saves that diagram as SVG, PDF and PNG; **View > Show side panels** (Systems engineer only) opens or closes the project tree and the Inspector. Everything the Systems engineer role hides is still in a menu and in the command palette.

## The command palette (Ctrl+K)

Press **Ctrl+K**, type a few letters, press **Enter**. The list is one searchable collection of:

- every menu action that is enabled, with its shortcut written beside it;
- **Add device: ...** for each kind of device;
- **Connect with ...** for each interface type (17 ship with the tool);
- **Go to device** `OBC1 (Computer 1)` for every device, and **Go to interface** `IF-002 (...)` for every interface.

Type several words and every word must match, in any order (`go rw1` finds *Go to device RW1*). A name that starts with what you typed comes first. **Up** and **Down** move through the list, which has no length limit; keep typing to narrow it. The palette floats over the window instead of blocking it: **Esc**, a click anywhere else or **Ctrl+K** again closes it. The commands include Generate, Run checks, Export, Release, Start a new version, the imports, Engineering values and Reset layout. It is the quickest way to jump to one object in a project with dozens of devices.

## Reading a busy diagram

- **Click a device or a link**: its links stay in colour and everything else fades. Click the empty background or press **Esc** to see everything again.
- **Show** (the list at the right end of the Model tab bar) fades everything except one *signal class*, one *connector* or one *bundle (harness)*: choose **All interfaces**, **By signal class**, **By connector** or **By bundle (harness)**, then the value. It changes the picture only, never the project.
- The **Interfaces** tab (left panel, Ctrl+Shift+T) lists every interface as an editable table, and the **Project** tab beside it is a tree of every device, interface and more, with a filter (press `/`); Shift+arrows in the tree select several devices at once. They are the screen-reader friendly views, and also the fastest way to find one row in a large design.
- **Ctrl+F** finds devices and links by ID, name, connector or type and marks every match; **Shift+click**, **Ctrl+click** and a drag on the background select several items.
- Small marks tell the state: a badge with an icon and a count is a problem, a warning, a value still to enter or *not checked*; a lock with *W001 A* means a released harness holds the object.
- A voltage or current shows next to a link only when it was entered; **View > Show all link labels** shows them all.

## Keep a project in Git

A project is a folder of small, plain JSON files in a fixed format (sorted keys, two-space indent, lists sorted by ID), so a Git diff shows real changes only. Commit the whole folder. `harness-design-studio new` writes a `.gitignore` that already leaves out lock files, backups and the app's autosave, and a `.gitattributes` that keeps Git from writing conflict markers into `generated/generation.json`; if two people both pressed Generate, `harness-design-studio merge-fix DIR` resolves that one conflict. `outputs/` can be committed or ignored; it can always be deleted and made again. The format is in [`FILE_FORMAT.md`](FILE_FORMAT.md).

After a merge or a pull, run:

```
harness-design-studio check my-design
```

`check` is `validate` plus a search for leftover merge-conflict markers and for released harnesses that were edited. It ends with exit code 1 when it finds a problem (see [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md#checking)).

If you edit project files by hand, let your editor check them. The command writes one JSON Schema for each kind of file and a settings snippet:

```
harness-design-studio schema my-design/schemas
```

```
21 schemas written to my-design/schemas. In VS Code, copy the "json.schemas" entry of my-design/schemas/editor-settings.json into the .vscode/settings.json of the project (the schemas folder must sit inside the project folder as schemas/).
```

The folder must not exist yet or must be empty.

## Run the checks in a script or CI

`harness-design-studio templates my-templates` copies, among others, `ci/build.sh` and `ci/github-actions.yml`. The script stops at the first problem:

```
harness-design-studio templates my-templates
harness-design-studio new cib --template first-steps
sh my-templates/ci/build.sh cib
```

```
19 files written to my-templates. Start with my-templates/README.md.
Project 'First steps: reaction wheel link' created in cib (3 devices, 2 interfaces).
Next: harness-design-studio generate cib, then harness-design-studio export cib   or open it in the app (File > Open project).
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 9 connectors, 0 harnesses: 0 error(s), 0 warning(s).
2 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
2 interfaces and 6 wires checked: 0 error(s)
35 files written to cib/outputs (model <hash>).
2 interfaces and 6 wires checked: 0 error(s)
build ok: cib/outputs
```

What it runs: `check`, `generate`, `verify`, `drc` (it stops with the report if there is an open error), `export` and `verify --outputs`. `ci/github-actions.yml` is the same list as a GitHub Actions workflow for a design repository; it installs the `.deb` from a `tools/` folder and expects the project in a folder called `design`. Edit both files for your own repository before you use them. The exit codes that make this work are 0 (ok), 1 (errors or blocked), 2 (usage error or an unreadable or damaged project) and 130 (Ctrl-C), see [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md#exit-codes-what-0-1-and-2-mean).

A report you can attach to a review: `harness-design-studio drc my-design > drc-report.md`.

## Compare two versions of a design

`harness-design-studio compare OLD NEW` compares two project folders object by object. Use it for two Git checkouts, or for "before" and "after" copies:

```
cp -r my-design my-design-try
harness-design-studio compare my-design my-design-try
```

```
# Project comparison

Comparing my-design with my-design-try: 0 added, 0 removed, 0 changed.

No differences.
Not compared: the generation record, the contents of baselines (only their version, date, name, comment and hash), and the files of the outputs folders.
```

For a harness you have released, `harness-design-studio diff DIR W001` shows what changed since its baseline, and `harness-design-studio log DIR` prints the change log. `--from 1.0.0 --to 1.1.0` works between two **released** versions (an old letter of 2.x is read as its version, `A` as `1.0.0`) (see [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md#releasing) for the error you get otherwise).

## Engineering values: config, profiles and the ampacity table

`harness-design-studio config DIR` is the hand-over checklist: which engineering values are still missing, what depends on each, and which values that are set are invalid. It ends with exit code 1 while anything is missing, so it can also be a gate in a script. Its first line counts the values that are set; a new project says `Engineering values: 0 of 17 set.`

In the app, press **Supply value…** on a rule marked *Not checked* in the **Checks** tab, or choose **Design > Engineering values…**: one window lists every value by config file with its device, and **Apply** sets them as one undo step.

Two command-line shortcuts fill values in:

- **A current-by-gauge table from a file:** `harness-design-studio config DIR --ampacity-csv FILE` (two columns, `gauge,amperes`; the file `ampacity-DEMO-ONLY.csv` in the templates is a learning example). It is checked before anything is written: `Loaded 6 gauges into config/derating.json. Review it, then mark it reviewed when the file is complete: …` (the message names the command `config DIR --reviewed derating`).
- **Values from a named profile:** `harness-design-studio config DIR --apply-profile ecss-q-st-30-11c` (or `ecss-e-st-20-07c`) fills the values that are still empty, keeps every value you set, and prints which requirement of the supplied standard each value comes from. The files stay `"placeholder": true` until an engineer has reviewed them and marked them reviewed (`harness-design-studio config DIR --reviewed FILE`, since 5.3.0). This is a convenience for filling in numbers from a standard that you were given; it is not a statement that a design complies with it. See [`CONFIG.md`](CONFIG.md).

Remember that the settings live **inside** `"values": {...}` in each file; a key beside it is refused (see [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md#checking)), and a misspelled key inside it is silently ignored, so run `harness-design-studio config DIR` after every edit and check that the count went up.

## Choose how interfaces are grouped into harnesses

`config/segmentation.json` has one setting, `"mode"`. It decides what one harness (one drawing, one cable bundle) contains. The same `small-satellite` example (14 devices, 24 interfaces) gave:

| `"mode"` | One harness per... | Harnesses |
| --- | --- | --- |
| `per_connector_pair` (the example's mode) | pair of device connectors | 24 |
| `per_unit_pair` | pair of devices | 23 |
| `per_zone_pair` | pair of zones (lanes of the diagram) | 5 |

Edit the file (`"mode": "per_zone_pair"` inside `"values"`), run `harness-design-studio generate DIR`, and the report says `3 added, 2 changed, 0 unchanged, 22 removed` (harnesses keep their IDs where they can; five harnesses are left). Released harnesses are never touched. Which rule your company wants is an open decision of the owner (D-10, see [`OPEN_DECISIONS.md`](OPEN_DECISIONS.md)); the default is a placeholder. The `flatsat` example ships with `per_zone_pair`. A new project starts with `per_connector_group` since 2.4.0 (D-247): one harness that branches where a device connector has interfaces to several devices; a project with no such connector gets the same harnesses as with `per_connector_pair` (see [branching harnesses](user-manual/branching-harnesses.md)).

## Wire colours

The tool defines no wire colours. A wire has a colour only if you set one: on one wire in the **Edit wire** tab (Drawings area, new in 1.4.0), in the app with **Edit > Wire colours…** (one colour per signal name such as `PWR`, `RTN`, `CANH`; one undo step), or in `config/generation.json` under `"values"`:

```
"wire_colour_by_signal": {"PWR": "red", "RTN": "black"}
```

After `harness-design-studio generate`, the wire list has the colours and the drawings draw them (with the IEC 60757 code as text, so a black-and-white print loses nothing). Unset wires stay grey. Running this on `small-satellite` and comparing the two folders with `harness-design-studio compare` listed the changed configuration and 23 wires whose `colour` went from `(none)` to `red` or `black` (`Comparing sa with sb: 0 added, 0 removed, 24 changed.`). The colours are not in the 0.1.0 packages; see [`OUTPUTS.md`](OUTPUTS.md).

## Waivers

A warning of the design rule check can be fixed or **waived**: in the app, press **Waive...** on the finding in the **Problems** tab and write a reason of at least 10 characters. Errors cannot be waived. The waiver is stored in `waivers.json` at the top of the project folder, which is plain text and therefore shows up in Git review like any other change. This is the shape of the file for one waiver:

```
{
  "waivers": [
    {
      "id": "part-unapproved.EX-MICROD-15-F",
      "justification": "Example part, practice project only",
      "notes": "",
      "object_id": "EX-MICROD-15-F",
      "rule": "part-unapproved"
    }
  ]
}
```

`harness-design-studio drc` then counts it (`Open: 0 error(s), 9 warning(s), 8 note(s). Waived: 1.`) and lists it in a section *Waived findings*, with the reason, so a reviewer still sees it. The id is `<rule>.<object>`. (The app writes this file; the copy above was typed by hand to see what `harness-design-studio drc` does with it.) The app also records a `finding_hash` in each waiver: a short hash of the rule and the statement of the finding. While the finding says the same, nothing changes. When it says something else (a number or a name in its text changed), the waiver no longer applies and the finding is open again; `drc` lists it under *Waivers that no longer fit* with the old reason, and the Problems panel names that reason and says the waiver no longer applies. Waive it again if the reason still holds. A waiver without the field, such as the copy above, applies as before. Do not confuse this with *waived by the owner* in the compliance documents; the words differ in meaning (see [`GLOSSARY.md`](GLOSSARY.md#words-that-mean-two-things-here)).

## Small habits

- **Preview imports:** every `import-*` command accepts `--dry-run`; it shows each row and changes nothing. See [`IMPORTS.md`](IMPORTS.md).
- **Undo is cheap:** an import is applied as one undo step in the app, however many rows it has.
- **Look at the Why tab:** select a wire and read *Why is it like this?* before you override a choice.
- **Lock what you decided:** a wire or pin you set by hand and lock is kept by every later generation. For a wire, set its gauge, type, colour or length in the **Edit wire** tab (since 1.4.0); for a pin, use the *Mode* column of the **Devices** tab; both can also be set in the harness file (`"locked": true`). See [`user-manual/generate-harnesses.md`](user-manual/generate-harnesses.md#keep-a-choice-of-your-own).
- **Verify before you send:** `harness-design-studio verify DIR --outputs` re-reads the exported files and compares them with the design; the 12-character model hash in every file tells you which design printed it.
- **Too much on screen?** Choose **View > Role > Systems engineer**: the window then opens on the **Next step** page, which names one thing to do, and the side panels start closed (**Show panels** opens them). **Show everything** on that page, or **View > Role > Electrical engineer**, brings every area and panel back; each role remembers its own layout ([choose your role](user-manual/choose-your-role.md)).
- **Enter the build data once, import it again:** strip lengths, contacts and accessories with an `ID` can be imported again and again; the same file changes nothing the second time (`import-build-data`, new in 1.7.0).
- **Plan on paper first** with `design-worksheet.md` from the templates (not in the 0.1.0 packages).

## Working with other tools

**This repository contains no integration with SpaceMissionStudio, Requirements Studio, Budget Studio, AIT Logbook or ICD Studio.** The whole repository was searched, case-insensitively and with or without spaces, for all five names: the only files that contain them are the audit record [`../../docs/DOCS_AUDIT.md`](../../docs/DOCS_AUDIT.md), which says the same thing, and the UI brief [`ui/UI_OVERHAUL.md`](ui/UI_OVERHAUL.md), which names SpaceMissionStudio only as a sibling product whose look this tool follows. There is no code, no format, no command and no setting for any of them. The tool also makes no network connection (a test checks it), so nothing could talk to another program behind your back.

What does exist is **files**. The tool reads a few file formats in and writes several out. Anything you want to connect to another program has to go through these files, by hand or by a script you write.

### What the tool reads

| What | File type | Exact columns or fields | How |
| --- | --- | --- | --- |
| Interfaces between devices | CSV or XLSX (first sheet) | `id`, `type`, `from`, `to`, `redundancy` (the last is optional). Headers are matched by name; `from` is also read from `from device` (or `from unit`), `source` or `a`; `to` from `to device` (or `to unit`), `destination`, `target` or `b`; the type from `interface type`, `kind` or `protocol`. The devices must already exist; `type` is the name or ID of an interface type. | App only: **File > Import > Import interfaces…** (Ctrl+Shift+I, the import wizard; no `harness-design-studio` command). Starting file: `interfaces.csv` |
| Approved parts list | CSV, TSV, JSON or XLSX (also the export of InvenTree) | Matched by header: part ID or part number, manufacturer, description, category, specification, approval status, pin count, mass (g), mass per metre (g/m), mating part, and (since 1.7.0) `Tool` or `Crimp tool` for a contact part. The template has `part number,manufacturer,description,category,pin count,approval status`. You say what the approval values mean with `--approved`, `--pending` and `--rejected`. | `harness-design-studio import-parts DIR FILE ...` |
| Segment lengths | CSV or XLSX | `harness,segment,length`, read **by position** (this order); default unit millimetres; `--unit` can be `mm`, `cm`, `m`, `in` or `ft`; every accepted row shows the value read and the metres stored. | `harness-design-studio import-lengths DIR FILE` |
| Device connector pinouts | KiCad netlist (`.net`, S-expression or XML) | Components whose reference starts with the prefix (default `J`); the symbol fields `HarnessConnector` (connector ID) and `HarnessPart` (part); net names become signal names, optionally renamed with a signal map with the columns `net,signal`. | `harness-design-studio import-netlist DIR FILE --device DEVICE ...` ([`KICAD.md`](KICAD.md)) |
| One device's connectors and pins | CSV or XLSX | One pin per row. The columns are found by heading: *Connector*, *Pin*, *Signal*, *Mode*, *Contact size*, *Termination*, *Function*, *Cable contact*, *Direction* (`in`, `out` or `bidirectional`; since 1.9.0) and, if you have them, *Part* and *Gender*. | `harness-design-studio import-pinout DIR FILE --device DEVICE ...`, or **File > Import > Import device pinout…** ([define a device](user-manual/define-a-device.md#take-the-pinout-from-a-spreadsheet)) |
| Strip lengths, pin contacts, accessories, crimp tools (new in 1.7.0) | CSV, TSV, JSON or XLSX | The kind is found from the headings (any case, other columns ignored): `Wire`, `Strip A (mm)`, `Strip B (mm)` (and `Harness`); or `Harness`, `Connector`, `Pin`, `Contact` (and `Tool`); or `Harness`, `Kind`, `Part`, `Target`, `Position`, `Length (mm)`, `Quantity`, `Note` (and `ID`); or `Part`, `Tool`. | `harness-design-studio import-build-data DIR FILE` ([enter the build data](user-manual/enter-the-build-data.md)). Starting files: `strip-lengths.csv`, `pin-contacts.csv`, `accessories.csv` |
| Current by wire gauge | CSV | `gauge,amperes` (header optional) | `harness-design-studio config DIR --ampacity-csv FILE` |
| What was built and measured (as-built records) | CSV, TSV, JSON or XLSX | the sheet that `export-asbuilt` writes, with the as-built columns filled in | `harness-design-studio import-asbuilt DIR FILE`, or the As-built page ([`IMPORTS.md`](IMPORTS.md#as-built-records-s9)) |
| Other engineering values | the JSON files in `config/` | see [`CONFIG.md`](CONFIG.md) | edit by hand, check with `harness-design-studio config DIR` |

A device can come from a pinout table (`import-pinout --new-device NAME`) or from a device library file (`import-devices`, `import-subsystem`); otherwise you add devices in the app. The details of every column are in [`IMPORTS.md`](IMPORTS.md).

### What the tool writes

`harness-design-studio export DIR` writes everything into `DIR/outputs/`. For the `first-steps` example it writes 35 files (41 with `--drawings`, see below); these are the names (per harness, `W001` and `W002` here):

```
outputs/manifest.json
outputs/harnesses/W001/  W001.xlsx  W001_build.xlsx  bom.csv
                         labels.csv  mass_length.csv  pinouts.csv  tests.csv  wirelist.csv  wireviz.yaml
outputs/system/  block_diagram.pdf  block_diagram.svg  bom.csv  box_pinouts.csv  changelog.csv
                 drc_findings.csv  drc_report.md  export.json  harness_overview.pdf  harness_overview.svg
                 mass_length.csv  mating_matrix.csv  provenance.json  version_report.md
                 system.xlsx  traceability.csv
```

`W001_build.xlsx` is the build workbook, the file to build a harness from. A harness with accessories also gets `accessories.csv` (not in this project, which has none; [enter the build data](user-manual/enter-the-build-data.md)). The harness drawings (`drawing_A3.pdf`, `drawing_A4.pdf` and `drawing_A3_s1.svg` for each harness) are written only with `harness-design-studio export DIR --drawings` (new in 1.7.0: in 1.6.0 and earlier they were always written, and there was no build workbook). The `ci/build.sh` script does not pass `--drawings`.

| Format | Files | Header (first row after the `# ...` stamp line) |
| --- | --- | --- |
| CSV | `wirelist.csv` | `Wire,Signal,Interface,From connector,From pin,To connector,To pin,AWG,Part,Colour,Length (m),Shield group,Locked` (then `EMC class`, `Requirement`, `Label`, `Note`, `Strip A (mm)` and `Strip B (mm)` only where the project uses them) |
| CSV | `pinouts.csv`, `system/box_pinouts.csv` | `Connector,Role,Mates with,Part,Pin,Signal,Interface,Wires,Spare` (then `Function`, `Termination`, `Contact` and `Direction` only where a pin uses them). A cable pin without a signal of its own shows the signal and interface of the wires that end on it |
| CSV | `bom.csv` (per harness and `system/`) | `Part,Category,Manufacturer,Part number,Description,Approval,Quantity,Unit,Wires without length,Used in` |
| CSV | `mass_length.csv` (per harness and `system/`) | `Harness,Wires,Connectors,Wire length known (m),Wires without length,Mass of wires and cable connectors (g),Margin (g),Mass with margin (g),Complete,Missing data` (a wire part with `conductors` of 2 or more is counted once for the pair in the mass and in the `m` lines of `bom.csv`) |
| CSV | `tests.csv` | `Test,Type,From,To,Expected,Limit,Test voltage,Wire` |
| CSV | `labels.csv` | `Label,Kind,Text,Quantity` |
| CSV | `system/mating_matrix.csv` | `Box connector,Unit,Part,Gender,Cable connector,Cable part,Cable gender,Harness` |
| CSV | `system/traceability.csv` | `Interface,Name,Type,From,To,Harnesses,Wires,Routed` (a project with connections: the first heading is `Interface or connection` and a last column `Kind` is added; `Requirement` comes after `Routed` while any interface has a requirement ID) |
| CSV, XLSX | `system/connections.csv`, `system/connections.xlsx` | only a project with connections: `Connection,Name,From device,From connector,From pin,From signal,From role,To device,To connector,To pin,To signal,To role,Interface,Harness,Note` ([`OUTPUTS.md`](OUTPUTS.md#connection-list-systemconnectionscsv-and-xlsx)) |
| CSV | `system/drc_findings.csv` | `Finding,Rule,Severity,Object,Statement,Waived,Justification,Requirement` |
| CSV | `system/changelog.csv` | `Entry,Harness,Version,Event,By,Date,Comment` |
| XLSX | `<ID>_build.xlsx` per harness | the **build workbook**: the sheets *Start here*, *Cut list*, *Connectors*, *Parts*, *Accessories*, *Labels*, *Tests* and *About* ([export the outputs](user-manual/export-the-outputs.md#3-the-build-workbook-sheet-by-sheet)) |
| XLSX | `<ID>.xlsx` per harness, `system/system.xlsx` | all tables as sheets (data, no layout) |
| JSON | `system/export.json` | the whole model in one file: `box_connectors`, `field_units` (the unit of every number, since 1.13), `format`, `format_version`, `generator`, `harnesses`, `interface_types`, `interfaces`, `model_hash`, `parts`, `placeholder_config`, `project`, `units` |
| JSON | `manifest.json`, `system/provenance.json` | the list of files with checksums; which tool version and design made them |
| SVG and PDF | `system/block_diagram.*`, `system/harness_overview.*` | the system diagrams, always written |
| SVG and PDF | `drawing_A3_s<n>.svg` (A3 sheets), `drawing_A3.pdf`, `drawing_A4.pdf` per harness | the harness drawings, written only with `export DIR --drawings` |
| YAML | `wireviz.yaml` per harness | "WireViz-style" input: `metadata`, `connectors`, `cables`, `connections`. Written by this tool; **not validated against the WireViz program**. |
| Markdown | `system/drc_report.md`, `system/version_report.md` | reports |

Every CSV starts with a comment line (`# harness-design-studio 5.2.0 model <hash>`, with the version that made it) that a reader must skip. Details and limits: [`OUTPUTS.md`](OUTPUTS.md). The Inspector of an interface in the app has a field *Requirement ID (for traceability)*; its value is part of the interface in `system/export.json`.

### Ideas, not features

Each sentence below is an **idea, not a feature: not built, not tested**. It names which of the files above could carry data to or from one of your other tools, *if* that tool can read or write that kind of file. Nothing here has been tried, and nothing in this repository knows the formats of those tools.

- **SpaceMissionStudio** - idea, not a feature (not built, not tested): a list of devices and links could be turned into `interfaces.csv` (`id,type,from,to,redundancy`) and imported with **File > Import > Import interfaces…**, after the devices have been added by hand in the app.
- **Requirements Studio** - idea, not a feature (not built, not tested): `system/traceability.csv` (interface to harness to wires) and the `Requirement ID` of each interface in `system/export.json` could be read by a script and compared with a requirement list; note that the `Requirement` column of `drc_findings.csv` holds the IDs of the standard requirements a rule serves, not your programme's requirements.
- **Budget Studio** - idea, not a feature (not built, not tested): `system/mass_length.csv` (known wire length, mass with margin, and whether the data is `Complete`) could feed a mass or harness-length budget; its totals count only what is known, and in the `flatsat` example they include ground-equipment harnesses.
- **AIT Logbook** - idea, not a feature (not built, not tested): `tests.csv` (one continuity test per wire, isolation tests, limits that read `TBD (placeholder)` until set) and `labels.csv` could be used as the list of what to test and what to label (the *Tests* sheet of the build workbook has empty columns for the measured value, the result, the initials and the date); the tool has no way to read test results back.
- **ICD Studio** - idea, not a feature (not built, not tested): `system/box_pinouts.csv`, `pinouts.csv` and `wirelist.csv` (connector, pin, signal, interface, wire) are pin-level tables that could be an input to an interface document, and `interfaces.csv` is the format the other way; the tool does not read or write an interface control document itself.

If you decide that one of these exchanges is worth building, say so in an issue; until then this page describes files and nothing else.

Next: [`CHEATSHEET.md`](CHEATSHEET.md), [`user-manual/README.md`](user-manual/README.md)

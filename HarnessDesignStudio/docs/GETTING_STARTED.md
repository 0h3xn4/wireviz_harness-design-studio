# Getting started: your first harness in 45 minutes

This tutorial is for new users. You start from a small example, look at what the tool makes of it, answer a finding, export the build workbook and lists, and (optionally) see a release. Each step tells you what you see, and what to do if you do not see it.

## Contents

- [Part 1: create a practice project](#part-1-create-a-practice-project)
- [Part 2: look around](#part-2-look-around)
- [Part 3: generate the harnesses](#part-3-generate-the-harnesses)
- [Part 4: read what the tool made](#part-4-read-what-the-tool-made)
- [Part 5: read and answer the Problems](#part-5-read-and-answer-the-problems)
- [Part 6: export the build workbook and lists](#part-6-export-the-build-workbook-and-lists)
- [Part 7: fill in values, and see wires get sized](#part-7-fill-in-values-and-see-wires-get-sized)
- [Part 8: bring in your own data](#part-8-bring-in-your-own-data)
- [Optional: give the wires a colour](#optional-give-the-wires-a-colour)
- [Part 9 (optional, practice only): release a harness](#part-9-optional-practice-only-release-a-harness)
- [Part 10: build your own from blank](#part-10-build-your-own-from-blank)
- [Where to go next](#where-to-go-next)

- **You need** the tool, installed ([`INSTALL.md`](INSTALL.md), five minutes). You need no spacecraft data and no network.
- **Version.** This tutorial is for version 5.3.0 (`harness-design-studio --version`). Older versions: [`CHANGELOG.md`](../CHANGELOG.md).
- **Words** that you do not know: [`CONCEPTS.md`](CONCEPTS.md) (ten minutes) or [`GLOSSARY.md`](GLOSSARY.md). The full route: [`LEARNING_PATH.md`](LEARNING_PATH.md) (this tutorial is its step 2).
- **App or command line.** Do the steps in the app, on the command line, or both. They give the same results. `harness` is a short name of `harness-design-studio`.

## Part 1: create a practice project

The tool has five examples to start from (the group *Start*). It also has 14 small feature examples. Each one shows one feature. The user manual page [Examples](user-manual/examples.md) gives the feature example of each feature. List the examples:

```
harness-design-studio new --list
```

```
Start:
blank                     An empty project: starter parts and interface types, no devices.
first-steps               Three devices, a power link and an RS-422 link. Nothing is generated yet: start here.
minimal-satellite         Seven devices, nominal only: power, computer, radio, wheel and sun sensor. Adapt it.
small-satellite           14 devices with nominal and redundant chains. Generate it to see a realistic system.
flatsat                   A complete bench: 23 flight and ground devices, generated, with example numbers.
Feature examples (small projects, one feature each; the manual page Examples lists them):
full-connectors           Three devices whose connectors have a signal on every pin: fixed pinouts, ports and pin rows; generated.
names-and-ports           OBC1 talks to TTC1 and TTC2 on one connector; its ports are named after them, and a signal map reads the team's words.
splice-by-hand            A power line drawn by hand from one output to two devices through two splices of an EXAMPLE part.
splice-from-connection    A connection that joins one pin to two (a junction), with pin currents; its harness carries the splices.
branching-harness         Four devices; Generate makes harnesses that branch where one connector serves two devices.
loose-cable-end           A cable from a port with its far end loose, and a leg added to it; a release asks for a reason.
shields-and-ends          A grounding concept, shield groups, pigtails landed on pins and 360-degree ends on backshells.
lengths-to-the-face       Segments measured to the mating face; the depth of each connector and backshell is taken off each wire.
released-harness          A harness reviewed and released with a checklist, then its next version started: diff, log and the version report.
overrides-and-deviations  A value set by hand with its reason, a warning waived and two errors accepted as deviations.
device-library            Devices taken from a library folder in the project: one copy, one checked, one the library has changed.
build-data-and-as-built   Strip lengths, contacts, accessories, a pin colour code and a Cover for the plans; then a record of what was built.
imports-from-files        first-steps built from the import templates: parts, lengths, build data, a netlist and a pinout, each import recorded.
extensions                A rule and a table in data files, and a Python plug-in that stays off until you trust it.
```

If your list has fewer examples, your version is older (see [`CHANGELOG.md`](../CHANGELOG.md)).

Create a practice project from `first-steps`. Use a folder that does not exist yet:

```
harness-design-studio new wheel-link --template first-steps --name "Wheel link"
```

```
Project 'Wheel link' created in wheel-link (3 devices, 2 interfaces).
Next: harness-design-studio generate wheel-link, then harness-design-studio export wheel-link   or open it in the app (File > Open project).
```

Check the project:

```
harness-design-studio validate wheel-link
```

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 9 connectors, 0 harnesses: 0 error(s), 0 warning(s).
```

You must have 0 errors. The INFO line is normal: the engineering values are not filled in yet (Part 7).

**In the app:**

1. Start **Harness Design Studio**. It starts on **Home** with no project open. Your **Recent projects** are on Home. The app does not open the project of your last session.
2. Click **Open project…** (or **File > Open project…**) and select the folder `wheel-link`.
3. On the first start, Home asks which role you have (see Part 2). The project then opens on the **Next step** page (*What to do next*) for a Systems engineer or an AIT engineer, and on the diagram for an Electrical engineer.

To start a new practice project in the app, use **File > New project from an example…** (the same examples) or **File > New project…** (an empty project). Each opens one window, where you select the folder, the name and the example.

## Part 2: look around

![The main window in the Electrical engineer role: the navigation rail on the left with Next step first, the top bar with Generate, Check and Release, the project panel on the left, the diagram in the middle and the Inspector on the right](ux/qt/02-guided-main.png)

*(The screenshot shows the built-in sample of the app. Its IDs are a little different, for example `OBC` and `IF-PWR-RW1`. The layout is the same.)*

**Three roles.** On the first start, Home asks *Who are you working as?* (three large buttons on the page).

| Role | What the window shows |
| --- | --- |
| **Electrical engineer** | Each area and panel. The picture and the table below show this window. |
| **Systems engineer** | A smaller window. It opens on the **Next step** page, which tells you in plain words what to do now and has one button. The project tree, the Inspector and the Problems panel are closed. The rail lists only Next step, Model, Checks, Versions and Settings. The **problem notices** are off (see below). |
| **AIT engineer** | For the person who builds and tests: the build data, the outputs and the as-built records. It has no diagram editing. |

- To follow Part 2 as written, select **View > Role > Electrical engineer** (or click **Show everything** on the Next step page). As a Systems engineer, **Show panels** opens the project tree and the Inspector.
- The **Role** button in the top bar shows your role. Click it to change the role. If you had a settings file of an older version, you start as an Electrical engineer. The role is not the same as **Guided / Expert**.
- **Quick mode** (in the same menu) is a view for a quick block diagram, with a short rail and an **Export diagram** button ([make a block diagram in five minutes](user-manual/quick-diagram.md)).
- The **problem notices** are the status chip, the Problems count and the badges on the diagram. **View > Show problem notices** turns them on or off for each role. The **Check** button, the **Checks** area and the Problems panel always work.

The details: [choose your role](user-manual/choose-your-role.md).

| Where | What it is |
| --- | --- |
| Rail (left edge) | **Next step** (one thing to do now, in plain words; see [Choose your role](user-manual/choose-your-role.md)), **Home**, **Model**, **Checks**, **Drawings**, **Outputs**, **As-built**, **Review**, **Versions**, **Settings**. The rail of a Systems engineer does not list Home, Drawings, Outputs, As-built and Review; the rail of an AIT engineer does not list Model. **Go** and Ctrl+K open each area in each role. |
| Top bar | the project name, if it is saved, the versions of the harnesses (*v1.0.0*), a short model hash, where you are, **Undo**, **Redo**, **Guided / Expert**, **Search** (Ctrl+K), the steps **Generate** (the one blue button), **Check** and **Release…** (each shows what is done and what is next), **Export…**, the **Role** button and a status chip (*Up to date*, *Plans out of date* ...) |
| Tabs | **Diagram**, **Harness**, **Lists**, **Checks**, **Versions**, **Devices** (Ctrl+1 to Ctrl+6). Each area of the rail shows its tabs: Model has **Diagram** and **Devices**, Drawings has **Harness**, Outputs has **Lists**, Versions has **Versions** |
| Middle, **Diagram** | devices in lanes (*panel-A*, *panel-B*), and the links between them. Each device shows the picture of its kind. Each kind of link has its picture and colour. The legend (bottom left of the diagram) shows them (power is red in the light theme). Small badges show problems, values that you must enter, and locks |
| Left, **Project** | a tree of devices, interfaces, harnesses, parts, interface types, configuration files and imports. **Add** adds a device or an interface |
| Left, **Device list** and **Interfaces** | each device and each interface in a table. You can sort, filter, edit with the keyboard and paste from Excel (Ctrl+Shift+J, Ctrl+Shift+T) |
| Right, **Inspector** | the selected device or interface: names, **Max current (A)**, notes, and where it is used. The tabs **Why** and **Problems** (with a **To do** list above the problem cards) are next to it |
| Bottom | the status bar (the running job with **Cancel**, **Problems (n)** while the problem notices are on, *Offline*, the zoom; the Systems engineer role shows less). When you open it (Ctrl+Shift+M), the Problems panel with each open problem |
| Above the diagram | **Select** and **Connect** (the button joins two connectors pin by pin; the arrow next to it lists the interface types; you can also push on a port of a device and drag a cable to another device), **Delete**, zoom. As a Systems engineer: **Select**, **Connect**, **Add device** and a **More** menu with the other tools |
| Right end of the Model tab bar | **Arrange diagram** and the **Show** list (all interfaces, one class, one connector, one bundle) |

Try this:

1. Click the device `RW1`. The Inspector shows it.
2. Click the red link. It is the interface `IF-001`, power from `PCDU1` to `RW1`, with **Max current (A)** 2.
3. Open the **Interfaces** tab on the left (Ctrl+Shift+T). It shows each interface in a table (this view also works with a screen reader). The **Project** tab next to it shows the same objects as a tree.
4. Press **Ctrl+Z** after a change to undo it. You cannot cause damage here: the example is a practice copy.

## Part 3: generate the harnesses

**In the app:**

1. Click **Generate** in the top bar (the menu item is **Design > Generate harnesses**, Ctrl+G).
2. A preview lists what the tool will add. Read it.
3. Click **Apply**. The **Harness** tab opens.

**On the command line:**

```
harness-design-studio generate wheel-link
```

```
2 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

The tool made two harnesses, one for each pair of connectors that the interfaces use:

- `W001` carries the RS-422 link (four wires).
- `W002` carries power (two wires).

If you run the command again, nothing changes: the same design always gives the same harnesses.

Run the self-check. It uses no code of the generator:

```
harness-design-studio verify wheel-link
```

```
2 interfaces and 6 wires checked: 0 error(s)
```

## Part 4: read what the tool made

In the app, open the **Harness** tab (Ctrl+2, the **Drawings** area). Select `W002` in the list at the top left.

- **Wires** shows the two wires `PWR` and `RTN`. **Connectors and pins** shows each pin and its wire. The **Lists** tab shows the same data as tables that you can sort, filter and copy.
- **Why** gives the rule that decided the selected wire, connector or pin. Read some of them. This is the answer of the tool to the question "why is it like this?". For a wire, **Show the calculation** adds the equation, the inputs with their units and sources and, for the gauge, the gauges that the tool tried. This is the same text as `harness-design-studio explain wheel-link W002-001` after you add the values of Part 7.
- **Drawing** shows a preview of the drawing sheet. Use the wheel to zoom and the buttons to change the sheet. Export writes it as a PDF only when you ask for the drawings (Part 6).

The wire gauge shows **pending**. This is correct: Part 7 explains it.

## Part 5: read and answer the Problems

Open one of these:

- The **Problems** tab (right panel). As a Systems engineer, click **Show panels** first.
- The Problems panel at the bottom (Ctrl+Shift+M, or **View > Problems panel**). The button **Problems (n)** in the status bar is a problem notice, so it is not there while the notices are off (for example as a Systems engineer).
- The **Checks** tab, for all 46 rules and their results. The button **Show the problems** on the Next step page opens it.

Or run:

```
harness-design-studio drc wheel-link
```

```
# Design rule check: Wheel link

Model hash: `<hash>`. Rules run: 46.
Open: 0 error(s), 10 warning(s), 8 note(s). Waived: 0.

Placeholder configuration in use: derating, emc, generation, segmentation, segregation, titleblock. Results that depend on it are marked as not checked.
```

You see **0 errors**, 10 warnings and 8 notes.

**The warnings** are all of one kind: **`Part EX-MICROD-15-F is not approved yet but is used (2 place(s))`**, and nine more of the same kind (other Micro-D sizes, the Ethernet jack, the two wire parts). The starter library has *example* parts. No example part is approved, and only approved parts go into flight hardware. Part 8 imports an approved parts list, which removes some of these warnings.

You can fix a warning, or **waive** it. To waive one in the app:

1. In the Problems tab, click **Waive…** on one of the part warnings.
2. Type a reason of at least 10 characters (for example *Example part, practice project only*).
3. Confirm. The card moves to **Waived**. It stays in the report with your reason.

You cannot waive an error. A waiver is for one finding only. If the text of that finding changes later, the waiver stops. The card then shows your earlier reason and tells you this, and the finding is open again ([read and fix problems](user-manual/read-and-fix-problems.md)).

**The notes** say *not checked*: the tool did not check EMC separation, shield grounding and some other items, **because the engineering values are still placeholders**. A pass without data would be false, so the tool says that it did not check.

The **To do** list at the top of the **Problems** tab shows what is open. One item is *N auto-filled connector assignments to review*: the tool selected the connectors of `IF-001` and `IF-002`, and a person must confirm them. In the app, select an interface and click **Confirm auto-filled connectors** in the Inspector.

## Part 6: export the build workbook and lists

The main output of an export is a **build workbook** for each harness. It is an Excel file to build the harness from: a cut list, a block for each connector, the parts, the labels and a test sheet. The PDF drawings are optional (see below).

**In the app:**

1. Click **Export…** in the top bar (Ctrl+E). On the Next step page, **Export the build sheets** does the same.
2. Click **Export** in the window that opens. The window lists the files that it wrote.

- A project without a folder (for example the built-in sample) first gets a folder chooser: *Choose an empty folder to save the project in. The files are then exported next to it*. If you cancel it, nothing is exported. The tutorial project has a folder, so the window opens immediately.
- **Include the PDF drawings** is not ticked at the first export. **Include the open data (JSON and CSV of every result)** also writes the numbers behind the outputs into `outputs/data/` ([export the data](user-manual/export-the-data.md)).
- After the export, the **Lists** tab (Outputs) shows **Exported files** with the SHA-256 of each file, and if the file still agrees with the export.

**On the command line:**

```
harness-design-studio export wheel-link
```

```
35 files written to wheel-link/outputs (model <hash>).
Build workbooks: wheel-link/outputs/harnesses/W001/W001_build.xlsx, wheel-link/outputs/harnesses/W002/W002_build.xlsx.
```

A separate routine checks the files before the tool writes them. If that check fails, the tool writes nothing. Look in `wheel-link/outputs/`. The table shows the main files. The folder also holds `manifest.json` and more files in `system/` (for example `bom.csv`, `drc_findings.csv`, `provenance.json`, `system.xlsx`). [`OUTPUTS.md`](OUTPUTS.md) lists all of them.

| File (main files only) | What it is |
| --- | --- |
| `harnesses/W001/W001_build.xlsx` | the **build workbook**: the document to build the harness from |
| `harnesses/W001/wirelist.csv` | each wire: signal, interface, connectors, pins, gauge, part, length |
| `harnesses/W001/pinouts.csv` | each connector pin and its wire |
| `harnesses/W001/bom.csv`, `mass_length.csv` | parts list; mass and length, with what is not known yet |
| `harnesses/W001/tests.csv`, `labels.csv` | continuity and isolation tests; wire labels |
| `harnesses/W001/wireviz.yaml`, `W001.xlsx` | a description in the style of WireViz; all tables of the harness as an Excel workbook (data, not a build document) |
| `system/block_diagram.pdf` | the devices and their links |
| `system/harness_overview.pdf`, `box_pinouts.csv`, `mating_matrix.csv`, `traceability.csv` | all harnesses on one page; the pinout of each device connector; which cable mates with which device; which wires carry which interface |
| `system/drc_report.md`, `changelog.csv`, `version_report.md`, `export.json` | the Problems report; the change log; the version report; the full model as one JSON file |

Open `harnesses/W001/W001_build.xlsx` in Excel or LibreOffice Calc:

- The first sheet, **Start here**, says `Ready to build: no` and lists what is open.
- The four wires have no length, no gauge and no colour (marked `TO FIX`).
- Some pins have no termination, the wires have no strip lengths, the pins have no contact part and the example parts are not approved (marked `NOTE`). You enter strip lengths, contacts and accessories yourself: see [enter the build data](user-manual/enter-the-build-data.md).
- The **Cut list** shows `to fill in` on an amber cell where the design has no value. These are the same open questions that the lists show as `pending` and `n/a`.

Parts 7 and 8 answer gauge and length. The optional step after Part 8 gives the wires a colour. [`user-manual/export-the-outputs.md`](user-manual/export-the-outputs.md) explains the workbook sheet by sheet.

**The PDF drawings (optional).** `export` writes no harness drawings. Add `--drawings` to also write them (in the app: tick **Include the PDF drawings**):

```
harness-design-studio export wheel-link --drawings
```

```
41 files written to wheel-link/outputs (model <hash>).
```

The six new files are `harnesses/W001/drawing_A3.pdf`, `drawing_A4.pdf`, `drawing_A3_s1.svg` and the same three for `W002`. A later `export` without `--drawings` removes them and tells you. The harness drawing has a title block and the model hash at the bottom. The picture is the `W001` sheet of the first export of this tutorial. The version and the model hash at the bottom of your drawing come from your tool and your project, so they can be different:

![A harness drawing](img/w001-drawing.png)

The tool always writes the block diagram (`system/block_diagram.pdf`):

![The block diagram](img/block-diagram.png)

On the drawing, the cable block says `pending` for the wire gauge and `length n/a`. The wires are grey because no wire colour is set.

Can you release this harness now? Try it. A release needs a name and a comment of at least 10 characters:

```
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "First release of the wheel power harness"
```

```
blocked: [placeholder_config] These configuration files are still placeholders: derating, emc, generation, segmentation, segregation, titleblock. Have an engineer review the values, then mark the files reviewed (`harness-design-studio config DIR --reviewed derating,emc,generation,segmentation,segregation,titleblock`). Or release on placeholders with a written reason (command line: --accept-placeholders REASON); the reason is kept in the change log.
blocked: [parts_unapproved] 2 part(s) used by W002 are not approved (or are example data): EX-MICROD-9-M, EX-WIRE-SINGLE. Approve them in the parts list, or release with a written reason (command line: --accept-unapproved-parts REASON); the reason is kept in the change log.
blocked: [gauge_pending] 2 wire(s) have no gauge decided (first: W002-001). Why: derating values not set: ampacity_a_by_awg, bundle_derating, temperature_derating (2 wires). Fill in the derating values (the file config/derating.json; `harness-design-studio config DIR` lists what is missing) or set the gauge by hand. `harness-design-studio explain DIR WIRE` shows the search.
blocked: [length_unknown] 2 wire(s) have no length (first: W002-001). Enter the routing segment lengths (`harness-design-studio import-lengths DIR FILE` loads them from a table).
```

The tool refuses and gives the reasons in words. It changed nothing. The first two reasons (placeholders and parts that are not approved) stay until Part 9. Part 7 removes the other two.

## Part 7: fill in values, and see wires get sized

The gauge of a wire depends on the current, the derating factors, the length and the permitted voltage drop. The tool does not know the numbers of your programme, so it asks for them:

```
harness-design-studio config wheel-link
```

```
Engineering values: 0 of 17 set.
- MISSING config/derating.json ampacity_a_by_awg: current each wire gauge may carry, in amperes, as {"20": 5.0, ...}. Needed for: wire sizing, wire current check.
...
```

For learning, the tool has **demo values**. They are **not engineering data**. They only let you see how the tool works. Copy them over the configuration of the practice project, and import the segment lengths from a table:

```
harness-design-studio templates my-templates
cp my-templates/config-demo-values/*.json wheel-link/config/
harness-design-studio import-lengths wheel-link my-templates/segment-lengths.csv --unit mm
harness-design-studio generate wheel-link
harness-design-studio export wheel-link
```

Now `outputs/harnesses/W002/wirelist.csv` contains:

```
W002-001,PWR,IF-001,W002-P1,1,W002-P2,1,22,EX-WIRE-SINGLE,,1,W002-S1,
W002-002,RTN,IF-001,W002-P1,2,W002-P2,2,22,EX-WIRE-SINGLE,,1,W002-S1,
```

The gauge is 22 and the length is 1 m. The **Why** pane of the **Harness** tab now explains it:

```
wire-sizing: ampacity: AWG 22 carries 2.16 A derated (factor 0.72) for 2 A
wire-sizing: voltage drop: AWG 22 gives 0.211345 V over 2 conductor(s), limit 0.5 V
contact-check: not done for PCDU1-J01 (contact rating or derating factor is a placeholder)
contact-check: not done for RW1-J01 (contact rating or derating factor is a placeholder)
```

- The tool selected the smallest gauge in the table that carries 2 A after derating (0.8 for the bundle times 0.9 for temperature).
- Then it checked the voltage drop over the imported length.
- The last two lines show that the tool still does not check what it has no number for (the contacts of the two connectors at the ends of the wire).

Open `config/derating.json` to see where each number came from. `tests.csv` now also has the test limits from the demo values. Open `harnesses/W002/W002_build.xlsx` again: the cut list has the gauge and the length. On *Start here*, only the colour of the two wires is still marked `TO FIX`.

> **Important.** The files stay marked `"placeholder": true`, so each result that uses them still says that it uses placeholders. For a real design, the values of your programme replace the demo values. Set `"placeholder": false` only after an engineer has reviewed them. Never release a real design with demo values.

The CSV files in `my-templates/` (for example `interfaces.csv`, `approved-parts.csv` and `segment-lengths.csv`) are templates: copy one, put your data in it, and import it. `my-templates/README.md` lists all the templates. Part 8 does this for parts.

## Part 8: bring in your own data

Each import first shows what it will do. On the command line, add `--dry-run` to look and change nothing. Try the approved parts list of the templates. Tell the tool what the approval values in the file mean (the tool never decides that a part is approved):

```
harness-design-studio import-parts wheel-link my-templates/approved-parts.csv --approved Approved --pending Review --rejected Rejected --dry-run
harness-design-studio import-parts wheel-link my-templates/approved-parts.csv --approved Approved --pending Review --rejected Rejected
```

```
Imported 5 part(s). Project parts library (version 0), source: approved-parts.csv (sha256 b3e2067afea8), date: not recorded.
```

(The `row N: OK updated ...` lines come first. The dry run ends with `Dry run: nothing was changed.`)

Run the rules again:

```
harness-design-studio drc wheel-link
```

```
Open: 1 error(s), 7 warning(s), 6 note(s). Waived: 0.
```

There is one **error**: *The model changed after the harness plans were generated. Generate again before releasing.* The approved parts changed the library of the design, so the plans and outputs are out of date. This check finds exactly that. Make the plans and outputs current:

```
harness-design-studio generate wheel-link
harness-design-studio export wheel-link
```

```
harness-design-studio drc wheel-link
```

```
Open: 0 error(s), 7 warning(s), 6 note(s). Waived: 0.
```

Now there are 0 errors and 7 warnings: the three parts that you approved have no warning now. Other imports work in the same way:

| You have | Do |
| --- | --- |
| segment lengths from CAD or a spreadsheet | `harness-design-studio import-lengths wheel-link my-templates/segment-lengths.csv --unit mm --dry-run` |
| the interfaces as a table | in the app only (there is no command for it): **File > Import > Import interfaces…** with `my-templates/interfaces.csv` |
| the connector pinout of a device in KiCad | `harness-design-studio import-netlist wheel-link my-templates/wheel-connectors.net --device RW1 --prefix J --connector J1=RW1-J01 --connector J2=RW1-J02 --dry-run` |

Details and column names: [`IMPORTS.md`](IMPORTS.md), [`KICAD.md`](KICAD.md).

## Optional: give the wires a colour

You select the colour of a wire. The tool has no colours of its own, so the wires of `wheel-link` are grey.

**In the app:**

1. Select **Edit > Wire colours…**. The window lists each signal of the project (`PWR`, `RTN`, `TX+` and the others).
2. Select a colour from the IEC 60757 list for `PWR` (for example red) and for `RTN` (for example black). Confirm. The message *Wire colours saved. Generate the harnesses to apply them.* comes on.
3. Click **Generate**, **Apply** and **Export…**.

The colours are saved in `config/generation.json` as `wire_colour_by_signal`.

On the command line, the two commands below apply the colours that are already in `generation.json`. The command line has no command to set them; [`CONFIG.md`](CONFIG.md) shows the format:

```
harness-design-studio generate wheel-link
harness-design-studio export wheel-link
```

The results:

- The *Colour* column of the wire list has the colour (`red`, `black`).
- The harness drawing (if you export it with `--drawings`) shows the wires in these colours, with the IEC 60757 code as text.
- A wire between two different signals (`TX+/RX+`) gets the colour of the first signal.
- In the build workbook, the *Colour* cell of the cut list has the colour, its name and its code (`red (RD)`).
- *Start here* of `W002` says `Ready to build: yes (values rest on placeholder configuration: …)`. The harness is ready, but its values are still the placeholders of the example.

## Part 9 (optional, practice only): release a harness

With the demo values and the lengths of Part 7, the gauge and length reasons of Part 6 are gone. Two reasons stay: the configuration files are still marked `"placeholder": true`, and the parts are example parts that nobody approved. The tool refuses a release until a person reviews the values and approves the parts, or accepts both with a written reason:

```
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "First release of the wheel power harness"
```

```
blocked: [placeholder_config] These configuration files are still placeholders: derating, emc, generation, segmentation, segregation, titleblock. Have an engineer review the values, then mark the files reviewed (`harness-design-studio config DIR --reviewed derating,emc,generation,segmentation,segregation,titleblock`). Or release on placeholders with a written reason (command line: --accept-placeholders REASON); the reason is kept in the change log.
blocked: [parts_unapproved] 1 part(s) used by W002 are not approved (or are example data): EX-WIRE-SINGLE. Approve them in the parts list, or release with a written reason (command line: --accept-unapproved-parts REASON); the reason is kept in the change log.
```

For a real design, the engineer reviews the values and sets `"placeholder": false` in each file, and the parts list approves the parts. For this practice project, accept both and give the reasons. The change log and the baseline keep the reasons:

```
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "First release of the wheel power harness" --accept-placeholders "Practice project: demo values only" --accept-unapproved-parts "Practice project: example parts only"
```

```
Release W002 version 1.0.0: done.
Outputs re-exported with the released status (35 files).
```

`W002` is now **released (locked)**:

- You cannot edit `W002`, the interfaces that it carries or the pins that it uses.
- You cannot change the parts, interface types and configuration values that it uses. A later `harness-design-studio import-parts` or `harness-design-studio config --apply-profile` that changes them stops with `This change was blocked because it touches released items`.
- The tool stored a baseline and a change log entry.
- The build workbook (and the drawing, if the last export had drawings) says *released*. The release writes the outputs again with the same set of files as the last export, so it writes the drawings again only if that export had them.

To change the harness, start a new version: `harness-design-studio new-version wheel-link W002 --kind minor --by NAME --comment "..."` (major, minor or patch: [versions](user-manual/versions.md)). `harness-design-studio log wheel-link` prints the history, with the reasons for the release on placeholders and with parts that are not approved.

In the app, the same steps are **Release…** (also a step in the top bar), **New version…** in the **Versions** tab (or the **Harness** tab), and **Change log…** in the **More** menu of the **Harness** tab. The release window lists what the release locks. It asks for the reason when placeholders are in use.

Do this only in the practice project. A release on placeholders and example parts only shows you the steps. The change log records that the release used them.

## Part 10: build your own from blank

Now do it yourself. Create a blank project and make the wheel link again:

```
harness-design-studio new my-first-design --name "My first design"
```

In the app, open it with **File > Open project…**. The empty diagram tells you where to start: it has the button **Add a device** (until the first device exists) and the hint to use **Add** in the project panel. Then:

1. Click **Add** in the Project tab on the left (as a Systems engineer, click **Show panels** first). Add a **Power unit**, a **Computer** and an **Actuator (wheel)** from the list. (**Edit > Add device** has the same list.)
   - These kinds are added immediately and need no name.
   - For another device, select **Device…** at the top of the list (or press Ctrl+Shift+N, or click **Add a device**). The window **Add device** opens. Type a name, for example *Star tracker*. The tool suggests the ID `STAR1`. Click **Add device**. Then define the connectors and pins of the device in the **Devices** tab: see [`user-manual/define-a-device.md`](user-manual/define-a-device.md).
   - The devices come into the lanes. Drag them where you want them. Each gets an ID (`PCDU1`, `OBC1`, `RW1`) and some connectors. You can change the names in the Inspector.
2. Open the arrow next to **Connect** above the diagram (or **Edit > Connect with an interface type…**). Select **Primary power**, click `PCDU1`, then click `RW1`. Devices that cannot take this interface are grey, with the reason next to them. (The other way: push on the port of a device, the small square on its edge, and drag the cable onto a port or a device of another device. A port that cannot take it tells you why. See [draw the design](user-manual/draw-the-design.md).)
3. Select the new link and set **Max current (A)** to 2. Without a current, the gauge of a power wire stays pending.
4. Select **RS-422**, click `OBC1`, then click `RW1`.
5. Look at **Problems** and its **To do** list. Then click **Generate**, **Apply** and **Export…**. **Ctrl+S** saves. `harness-design-studio new` made a folder for the project, so **Export…** does not ask where to save.

You have now done each main step of the tool one time. Then select the wheel and click **Create redundant copy**. The tool makes the backup chain and gives a warning when something connects nominal to redundant.

There are two more ways to start:

- **From the pins.** Name the pins of two devices in the **Devices** tab. Click **Connect** and click the two devices (or use **Edit > Link connectors…**, Ctrl+Shift+K). The program proposes the pairs from the signal names. **Design > Check my connections** reviews them. **Create harness** makes a harness only when you ask. See [`user-manual/connect-two-connectors.md`](user-manual/connect-two-connectors.md).
- **A harness made by hand**, with no interface. Use **New harness…** in the **Drawings** area (Ctrl+Shift+H). See [`user-manual/build-a-harness-by-hand.md`](user-manual/build-a-harness-by-hand.md).

## Where to go next

| You want | Read |
| --- | --- |
| a procedure for one task (import, KiCad, release, Git, CI) | [`HOWTO.md`](HOWTO.md) |
| each command and option | [`CLI.md`](CLI.md) |
| the screen, shortcuts, glossary | the user guide ([`guide/USER_GUIDE.md`](guide/USER_GUIDE.md); **F1** in the app) |
| the full route from beginner to release | [`LEARNING_PATH.md`](LEARNING_PATH.md) |
| a summary of commands and keys on one page | [`CHEATSHEET.md`](CHEATSHEET.md) |
| a quick block diagram of a set-up, with no checks and no documents, saved as SVG, PDF and PNG | [`user-manual/quick-diagram.md`](user-manual/quick-diagram.md) (Quick mode and **File > Export diagram…**) |
| to see how the tool calculated a number, and what it assumes | `harness-design-studio explain` and `harness-design-studio settings`; [`user-manual/see-what-the-tool-assumes.md`](user-manual/see-what-the-tool-assumes.md) |
| a small but realistic spacecraft | `harness-design-studio new mini --template minimal-satellite`, then generate it |
| a large system with redundancy | `harness-design-studio new sat --template small-satellite`, then generate it |
| a full bench set-up with ground equipment | `harness-design-studio new bench --template flatsat`, then [`FLATSAT_EXAMPLE.md`](FLATSAT_EXAMPLE.md) |
| an example of one feature | the user manual page [Examples](user-manual/examples.md) |
| to plan a design on paper first | `design-worksheet.md` in the templates (`harness-design-studio templates my-templates`) |
| to keep devices and subsystems in a folder that your team shares | [`user-manual/use-the-library.md`](user-manual/use-the-library.md) |
| help with a problem | [`FAQ.md`](FAQ.md), [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md) |
| what the examples and templates contain | [`../src/harness_design_studio/resources/examples/templates/README.md`](../src/harness_design_studio/resources/examples/templates/README.md) |

Next: [user manual](user-manual/README.md), [`CONCEPTS.md`](CONCEPTS.md), [`LEARNING_PATH.md`](LEARNING_PATH.md).

![Harness Design Studio: design and check wiring harnesses, on the WireViz engine](docs/images/banner.svg)

# Harness Design Studio

[![CI](https://github.com/0h3xn4/wireviz_harness-design-studio/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/0h3xn4/wireviz_harness-design-studio/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/0h3xn4/wireviz_harness-design-studio?label=version)](https://github.com/0h3xn4/wireviz_harness-design-studio/releases/latest)
![WireViz 0.4.1](https://img.shields.io/badge/WireViz-0.4.1-informational)
![Licence GPL-3.0-only](https://img.shields.io/badge/licence-GPL--3.0--only-green)

**[Download](https://github.com/0h3xn4/wireviz_harness-design-studio/releases/latest)** ·
**[Quick start](docs/QUICK_START.md)** · **[Getting started](docs/GETTING_STARTED.md)** ·
**[All documents](docs/INDEX.md)** · **[Words used in the manual](docs/QUICK_START.md#words-used-in-this-manual)** ·
**[Contributing](CONTRIBUTING.md)** · **[Credits and sources](CREDITS.md)** ·
**[Disclaimer](DISCLAIMER.md)**

Harness Design Studio is an offline desktop app to plan, design and check the wiring harnesses
of a spacecraft and its test setup. It is made for three kinds of users:

- **Systems engineers** draw the block diagram of the system: the units, the EGSE, GSE and
  facility items, the subsystems and the interfaces between them ("OBC to payload, RS422 data").
  They tie requirement IDs to harnesses, connectors and wires, and read the interfaces between
  devices, their changes since a baseline and the mass budget.
- **Harness designers** draw each harness in the Workbench or write it as YAML, check it against
  the design rules of ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC 3901 and against its ICD wire
  list, and export the drawing, the BOM and the harness plan for production.
- **AIT engineers** use the block diagram as the map of the harnesses to build: they see which
  interface has its harness for each model (FM, EM, QM, Flatsat, or the models of the project),
  start a new harness from a link, and check that a folder of harnesses is ready for release.
- **Every list is yours to extend.** The shipped block types, models, interface types and
  harness kinds are defaults: add your own, rename, recolour, hide or remove them in
  `config/types.json` or in **Design > Types of the project…**; a rename goes through the block
  diagram, the sidecars and the kind folders. The pin terminations and the connector label
  pattern are yours too.
- **Your team's standard.** Save the config folder of a project as a team standard
  (**Design > Team standards…** or `standard save`) and start each new project from it, so the
  tool fits your team or company.

[WireViz](https://github.com/wireviz/WireViz), by Daniel Rojas and the WireViz contributors, is the engine: Harness Design Studio calls
`wireviz.parse()` for each harness, diagram, BOM and HTML page. This repository is a fork of
WireViz. The app is in [`src/hds/`](src/hds). WireViz is not changed: its README is
[below](#original-wireviz-readme). Your harness stays a pure WireViz `.yml` file, and standard
`wireviz` can read and render it. The data that WireViz does not hold goes into the sidecar file
`<harness>.meta.yaml` and the `config/` folder; the block diagram of a project is the file
`system.blocks.yaml`.

> **Important.** Harness Design Studio never invents engineering values. It holds no derating
> values, no ampacity tables, no strip lengths, no masses and no approved parts. When a value is
> missing, the rule check shows *not checked* and the harness plan shows *to fill in*. Qualified
> engineers must check each design before it is built.

![The Workbench with the example signal_pair.yml open: the menus File, Edit, Insert, View, Design, Diagram and Help, the toolbar with Undo, Redo, Check, Export, the tools to add parts and wires and Block diagram at its right, the System, Harness, Wires, Pin matrix and Preview tabs, two connectors with a twisted pair, the Inspector at the right with the harness label, kind, the interfaces it implements and the WireViz metadata, and the zoom at the right of the status bar](docs/images/workbench.png)

## Contents

- [Install](#install): the package for Ubuntu or Windows, or the source
- [Your first harness](#your-first-harness) and [your first block diagram](#your-first-block-diagram): step by step
- [What you can do](#what-you-can-do): every task, with the page that tells how
- [Where to go next](#where-to-go-next): the documents by question
- [What is where in this repository](#what-is-where-in-this-repository): the folders, and which of them are WireViz
- [Status and licence](#status-and-licence): the licence, the credits of every source and the disclaimer

## Install

| System | Get | Install |
|---|---|---|
| Ubuntu 24.04 or later | The `.deb` from the [releases page](https://github.com/0h3xn4/wireviz_harness-design-studio/releases) | `sudo apt install ./harness-design-studio_<version>_amd64.deb` |
| Ubuntu 24.04 or later, no administrator rights | The `.tar.gz` from the [releases page](https://github.com/0h3xn4/wireviz_harness-design-studio/releases) | Unpack it, then type `./install.sh` |
| Windows 10 or 11 | The setup program from the [releases page](https://github.com/0h3xn4/wireviz_harness-design-studio/releases) | Double-click `harness-design-studio-<version>-windows-x86_64-setup.exe` |
| Windows 10 or 11, no installation | The `.zip` from the [releases page](https://github.com/0h3xn4/wireviz_harness-design-studio/releases) | Unpack it, then start `harness-design-studio-gui.exe` |
| From source, Python 3.11 or later | A clone of this repository, and Graphviz (`dot`) | `pip install ".[gui]"` |

The packages hold Python, Qt and Graphviz. They need nothing else on the computer and no
internet. The Python wheel and the source need Python 3.11 or later and Graphviz. Use one way of
install on a computer: a package and a second copy from `pip` can be different versions, and a
different Graphviz can draw the diagrams in a different way.

- **The documentation as PDF** is in the `.deb`, the `.tar.gz`, the `.zip` and the Windows
  setup. The `.deb` puts it into `/usr/share/doc/harness-design-studio/`. The `.tar.gz` and the
  `.zip` have it in the `docs` folder of the program (after `./install.sh`:
  `~/.local/opt/harness-design-studio/docs`). The Windows setup puts it into the `docs` folder
  of the program and adds the Start menu shortcut *Documentation*. The wheel and the source do
  not hold the PDF documents.
- **Check the files** with `sha256sum -c SHA256SUMS`. The release bundle
  (`harness-design-studio-<version>-release-bundle.tar`) holds the SBOMs, the offline audit of
  the installed `.deb`, the installer script and the software configuration file
  `harness-design-studio-<version>-configuration.json`: the versions of each part, the commit
  and the SHA-256 of each release file. Its folder `usability-kit` holds the material of a
  usability test of the Workbench: the task sheets, the moderator sheets and the tables of
  answers, and the script that scores them (Python 3.11 or later).
- **The source code of the bundled parts** (Qt, Qt for Python, Graphviz and the libraries of
  the packages) is on the release page too, in the exact versions of the packages:
  `harness-design-studio-<version>-source-linux.tar` and
  `harness-design-studio-<version>-source-windows.tar`. Each holds a `MANIFEST.tsv` with the
  SHA-256 and the origin of every file. You do not need them to use the program.
- **On Windows, the setup and the programs are not signed.** Windows SmartScreen can show
  "Windows protected your PC" when the setup starts, and a managed computer can block the
  program. Check the file against `SHA256SUMS` first (`Get-FileHash` in PowerShell), then choose
  *More info* and *Run anyway*, or ask your IT department to allow the program. The steps for IT
  are in [The Windows programs are not signed](.github/SECURITY.md#the-windows-programs-are-not-signed).
- **On Ubuntu,** the Workbench needs the OpenGL and X11 libraries of the computer (`libgl1`,
  `libegl1`, `libxcb1`). Each Ubuntu desktop has them, and the `.deb` installs them. If one is
  missing, the Workbench names it and the line to type, for example `sudo apt install libegl1`.
  The command line works without them.
- **An older package** (6.1.0 or before): if `dpkg -i` stopped with "dependency problems", type
  `sudo apt --fix-broken install`, then install the new package.

### Install from the source

You need one of these computers:

- Ubuntu 24.04 or later, 64-bit.
- Windows 10 or 11, 64-bit.

You also need Python 3.11 or later and Graphviz (the `dot` program). macOS is not supported.

On Ubuntu, open a terminal in a clone of this repository:

```
sudo apt install graphviz python3-venv
python3 -m venv .venv
. .venv/bin/activate
pip install ".[gui]"
```

On Windows:

1. Install Python 3.11 or later (64-bit).
2. Install Graphviz (for example `winget install graphviz`). Make sure that its `bin` folder is on the `PATH`.
3. Open a terminal in a clone of this repository:

```
py -m venv .venv
.venv\Scripts\activate
pip install ".[gui]"
```

Make sure that the install is correct:

```
dot -V
harness-design-studio --version
```

Without `[gui]`, you get the command line only.

Do not install the PyPI package `wireviz` into the same environment. Harness Design Studio
brings its own copy of WireViz 0.4.1 under the same name, and the two replace each other's
files: `pip install wireviz` or `pip uninstall wireviz` breaks the install. When Python loads a
WireViz that is not the copy of Harness Design Studio, each command prints a warning first. Use
a venv of its own for Harness Design Studio, as above.

To work on the code, use Python 3.11 or later, as for the program itself. The steps are in [Contributing](CONTRIBUTING.md#set-up-and-test).

## Your first harness

1. Start the Workbench: `harness-design-studio-gui` (or `harness-design-studio gui`; the short
   names are `hds-gui` and `hds`). It opens on the start card, the home screen of the
   **Harness** tab (see [The start card](docs/QUICK_START.md#the-start-card)). The harness is
   empty: click **New harness…** on the card, or go straight on with step 2. To look at an
   example first, select **File > Open example…**.
2. Click **Add connector** (`Ctrl+K`). Add `J1` and `J2`, each with the pins `1-3`.
3. Click **Wire** (`W`). Click pin 1 of `J1`, then pin 1 of `J2`.
4. Select **File > Save as…** and save `demo.yml`. The extra data goes to `demo.meta.yaml`.
5. Click **Check** (`Ctrl+R`). The check window shows the findings and the rules that are *not checked*.

The same on the command line. First copy the folder `config` of
[`src/hds/examples/`](src/hds/examples) next to `demo.yml`, then type in that folder:

```
harness-design-studio render demo.yml                           # diagram (SVG, PNG), HTML page and BOM
harness-design-studio drc demo.yml --config config              # check the design rules
harness-design-studio export demo.yml -o out --config config    # all outputs in one go
```

The next steps (signals, waivers, the config folder and the export) are in
[Getting started](docs/GETTING_STARTED.md).

## Your first block diagram

A project is a folder of harnesses. Its block diagram is the file `system.blocks.yaml` in that
folder: blocks, nested subsystems and typed interfaces, with no connectors, pins or wires. The
shipped block types (`flight`, `egse`, `gse`, `facility`), models (`FM`, `EM`, `QM`, `Flatsat`)
and interface types (`data`, `power`, `discrete`, `analog`, `rf`, `other`) are only a start: add
your own in **Diagram > Types of the project…** (see [Your own types](docs/BLOCKS_FORMAT.md#your-own-types)).
You draw, change and use the diagram on the **System** tab of the Workbench: there is no second
window and no Save.

1. In the Workbench, click **Block diagram** on the toolbar (also **File > Block diagram…**,
   `Ctrl+Shift+B`). With a harness open, the **System** tab shows the diagram of its folder;
   otherwise choose the project folder. A folder without a diagram shows **Create diagram**:
   click it to start one.
2. Add the units with **Unit** (`B`) and the test equipment with **EGSE**, **GSE** and
   **Facility** (a block type of your own gets its own entry in the **Add** menu). Tick the
   models of each unit (`FM`, `EM`, `QM`, `Flatsat`, or the models of your project). A block
   stays a plain named box until you choose its library device.
3. Select blocks and click **Subsystem** to put a frame round them.
4. Drag from the edge of one block to another to add an interface, and give it a name, for
   example `RS422 data nominal`. The links are drawn with right-angle runs around the blocks;
   choose **Lines: Straight** in the Properties (nothing selected) for straight lines.
5. Type the requirement IDs of a block or an interface in **Requirements**, if you trace them.
6. Click **Check** (`Ctrl+R`). There is nothing to save: each change is written at once. When
   you open a diagram that exists, the first change keeps the file as it was in
   `system.blocks.yaml.bak`. `Ctrl+Z` takes any change back.

![The Workbench on the System tab: the head says Saved, 0 errors, 0 warnings; the diagram has a TVAC test setup and a spacecraft with the subsystem Avionics, the blocks Payload, OBC, PCDU and Bench power supply, two RS422 data interfaces and two power interfaces; the interface RS422 data nominal is selected and the Properties at the right show it](docs/images/block-diagram.png)

For AIT, the same block diagram is the canvas: click **Block diagram…** on the start card (or
open a harness of the project, or a `system.blocks.yaml` with **File > Open…**) and the
**System** tab shows the diagram with each interface coloured by its state for one model or for
all models: built (with the harness names), not built yet, or a problem. Double-click a built
interface to open its harness, or one not built yet to start it: the Workbench opens a new
harness with only its end connectors, its kind and the interfaces that it implements. **New harness…**
(`Ctrl+Shift+H`) starts one harness for several selected interfaces, and **Diagram > New harnesses…**
makes one harness file for each link not built yet. On the command line,
`harness-design-studio blocks verify DIR` lists each planned interface of the project folder
`DIR` as done, open or a problem, and `blocks diff DIR --since v2` lists what changed in the
plan since the tag `v2`. To see it all
on an example, select **File > Open example…** and choose `project/` (work in progress) or `flatsat/` (a finished project). The steps are in [Part C of Getting started](docs/GETTING_STARTED.md#part-c-the-block-diagram-for-systems-engineers).

![The System tab with the flatsat example: subsystems Power, Avionics, Payload and EGSE bench and the folded subsystem AOCS drawn as one box, every link solid with its harness name, the box connectors as ports on the block edges, and the legend of block and interface types](docs/images/system-tab.png)

## What you can do

Most tasks work in the Workbench and on the command line. [Examples](docs/EXAMPLES.md#every-command-and-its-workbench-entry)
lists each command with its Workbench entry, or the reason why it has none.

### Design a harness

| What | How-to |
|---|---|
| Draw connectors, splices, solder joints and wires; group wires into cables and bundles; edit the values in the Inspector, also the pin count of a connector, the name and shield part of a cable, and the supplier, colour, notes and extra parts list lines that the cable maker reads; undo and redo | [Getting started](docs/GETTING_STARTED.md#part-a-the-workbench), [Edit pins, cables and shields](docs/GETTING_STARTED.md#edit-pins-cables-and-shields) |
| Paste or import a wire list (CSV, TSV, XLSX or ODS); export it as CSV | [`wires`](docs/CLI.md#harness-design-studio-wires) |
| Review the pins of each connector and where they go in the *Pin matrix* tab | [Review the Pin matrix](docs/GETTING_STARTED.md#review-the-pin-matrix) |
| Keep connectors and the devices (units) with all their connectors in a library folder; make a device from a table or a KiCad netlist; add a library connector with **Add connector** (`Ctrl+K`, **From library**); warn when a connector drifts from its library entry, with the side that changed each line (`library changed`, `changed here`, `changed on both sides`), and take only the library's lines while keeping yours (**Take library changes only**, `library update --merge`) | [`library`](docs/CLI.md#harness-design-studio-library), [Library drift](docs/CLI.md#library-drift) |
| See which harnesses of the project use a library connector, and update it in all of them at once (`library used`, `library update --project`, **Update harnesses of the project…**) | [Where an entry is used](docs/CLI.md#where-an-entry-is-used) |
| Import a harness and the part templates of the tool format, one file or a whole folder; import a new revision over the harness and keep what you added in HDS | [`import-tool`](docs/CLI.md#harness-design-studio-import-tool) |
| Import a parts list (CSV, TSV, JSON, XLSX or ODS) into `parts.json`, with its source; mark generic parts, which **Add connector** and **Connect pins…** offer first | [`import-parts`](docs/CLI.md#harness-design-studio-import-parts), [Start with the team's materials list](docs/GETTING_STARTED.md#start-with-the-teams-materials-list) |
| Replace a generic part number by the actual part in every harness of the project at once (**Design > Parts of the project…**, `parts replace`) | [Replace generic parts](docs/GETTING_STARTED.md#replace-generic-parts), [`parts`](docs/CLI.md#harness-design-studio-parts) |
| Solder joints with several inputs and outputs (`IN1..INn`, `OUT1..OUTm`), one node on the drawing as on the bench; factory pigtails with their colour code (MIL-STD-681 and MIL-DTL-83513/3 shipped), their lead length and leads spliced to the harness wires | [Add a solder joint](docs/GETTING_STARTED.md#add-a-solder-joint), [Pigtail colour codes](docs/META_FORMAT.md#pigtail-colour-codes) |
| Rename a signal in every harness of the project in one step, with every place listed first, the labels of other case left as they are and the config files and library entries that still name it (**Edit > Rename signal…**, `rename-signal`) | [Give the pins their signals](docs/GETTING_STARTED.md#give-the-pins-their-signals), [`rename-signal`](docs/CLI.md#harness-design-studio-rename-signal) |
| Be told when a file writes a word that YAML reads as something else (a relay pin label `NO` read as *false*, a pin `010` read as 8), and quote those words in one step (**Quote them**, rule `yaml-reads-as`) | [Words that YAML reads as something else](docs/GETTING_STARTED.md#words-that-yaml-reads-as-something-else) |
| See the face of a connector in the Inspector, from the mating side or the wire side with the side always named, each pin marked with its class (`P`, `R`, `S`, `SH`) | [See the pin face of a connector](docs/GETTING_STARTED.md#see-the-pin-face-of-a-connector) |
| See the harness as AIT plans it (**View > Connection overview**): one box per connector with its label `MPN [harness:device:connector]`, the joints as circles, the wires between the same two ends grouped by role class into one line (`7 x power`) | [See the connection overview](docs/GETTING_STARTED.md#see-the-connection-overview) |
| Lay the blocks out from the near end to the far end (**View > Arrange blocks**, `Ctrl+Shift+A`), and move and walk them by keyboard | [Edit pins, cables and shields](docs/GETTING_STARTED.md#edit-pins-cables-and-shields) |
| Keep the change register of a harness for the cable maker (`SV001`, `SV002`, … with date, name and what changed; **Design > Change register…**, **Suggest from Git…**, or the command `changes` in a script); the export warns when the harness changed since its latest version was exported and the register has no new row, and a new row over a plan the bench filled in carries their results over | [Record what changed](docs/GETTING_STARTED.md#record-what-changed), [`changes`](docs/CLI.md#harness-design-studio-changes), [changes](docs/META_FORMAT.md#changes) |

### Check

| What | How-to |
|---|---|
| Check the design rules of ECSS-Q-ST-30-11C, ECSS-E-ST-20-07C and ESCC 3901; waive a warning with a reason; many findings of one rule fold into one row; what a rule does not calculate is listed as a *note on the method*, and a rule that lacks a value shows *not checked* | [ECSS rules](docs/ECSS_RULES.md) |
| Find a short of power to return through splices and joints, two outputs on one net, near and far ends the wiring does not tell, a box connector the project does not know and a joint that is not marked as one | [The rules](docs/ECSS_RULES.md#the-rules) |
| Check what still blocks handing a harness over: open errors, parts that are not approved, loose wire ends, missing config files | [The release check](docs/CLI.md#the-release-check) |
| Check a harness against its ICD wire list (`.csv`, `.tsv`, `.xlsx`, `.ods`) or a KiCad netlist: missing, crossed, extra and duplicated wires (**Design > Check against ICD…**) | [`verify`](docs/CLI.md#harness-design-studio-verify) |
| Compare two harnesses, or a harness with a Git revision; in the Workbench, compare the open harness with another file of it (**File > Compare with file…**) | [`diff`](docs/CLI.md#harness-design-studio-diff) |
| List the tests to repeat after a change: the new, changed and gone tests of the harness against the plan the bench filled in, with the results written before, in a new `.ods` file (**File > Retest list…**, `plan --retest`); for every harness of the project at once (`plan --retest --project`, sheet *Retest* of the project report) | [The tests to repeat after a change](docs/CLI.md#the-tests-to-repeat-after-a-change), [The tests to repeat in the whole project](docs/CLI.md#the-tests-to-repeat-in-the-whole-project) |

### Outputs

| What | How-to |
|---|---|
| The diagram (SVG, PNG), the HTML page and the BOM, made by WireViz, with the revision on the drawing | [`render`](docs/CLI.md#harness-design-studio-render) |
| The harness plan, an `.ods` file: open items, production, pin matrix, cut list, BOM, mass and length budget, pinout, labels, test, review and provenance; a plan with written test results is never replaced without `--force`, and then kept as a dated copy; after an update of Harness Design Studio, the results are carried over to the new plan when the harness and its tests are the same | [`plan`](docs/CLI.md#harness-design-studio-plan) |
| All outputs in one go, with a provenance file that shows if they are still current | [`export`](docs/CLI.md#harness-design-studio-export) |
| The drawing and the BOM on a print sheet with a title frame for the cable maker (`export --pdf`, **PDF for print** in the Export window): portrait for a tall drawing; shrunk a little to keep the BOM on page 1, never below 3 mm of text; over several sheets at 100 % with overlap marks in the margin rather than shrunk below its natural size; the fonts are embedded, so `Ω` and `µ` print as they are | [The PDF for print](docs/CLI.md#the-pdf-for-print) |
| The connection overview of each harness as a PDF with the pin face of each connector (`export --overview-pdf`, A0 to A4), with a text layer so that its names can be searched and copied | [The connection overview](docs/CLI.md#the-connection-overview) |
| The label list `<stem>.labels.csv` for the software of a label printer, so that nobody types the labels of the plan again; a label that is not filled in is left out (`export --labels`, **Label list (.csv)** in the Export and Export project windows) | [The label list](docs/CLI.md#the-label-list) |

### A project: a folder of harnesses

| What | How-to |
|---|---|
| Export every harness whose outputs are not current in one step, with the PDF for print and the connection overview (**File > Export project…**, `export --project`); a harness whose last export lacks a PDF you tick is ticked too; **Stop** ends it after the harnesses that are being exported | [Export every harness of the project](docs/GETTING_STARTED.md#export-every-harness-of-the-project), [Export every harness of a folder](docs/CLI.md#export-every-harness-of-a-folder) |
| Every part of the project in one list, wires counted by part ID and joints by sleeve (`wires --project --parts`, sheet *Parts* of the project report) | [The parts list of a project](docs/CLI.md#the-parts-list-of-a-project) |
| A status table of all harnesses: kind, revision, open findings, release blockers, mass, your own harness fields, whether the outputs are current, which test results are written in each plan (counted as passed and failed with your team's own words, `plan.json` `result_words`) and the latest Sub-Version of the change register (`drc --project`, with `--release` to stop while any harness has a blocker; in the Workbench, a sheet of the project report) | [The status table of a project](docs/CLI.md#the-status-table-of-a-project) |
| The connection list of the box pins that the harnesses reach, with box pins that two harnesses claim | [The connection list of a project](docs/CLI.md#the-connection-list-of-a-project) |
| The free pins of each box connector over all harnesses (`2, 4 to 9`), with the harnesses on it and its spare pins, so you know if a late signal still fits (sheet *Free pins*, the row **Free pins** in the side panel of a block) | [Free pins of each box connector](docs/CLI.md#free-pins-of-each-box-connector) |
| Every value still to fill in of the project in one list: each plan cell that reads *to fill in*, what waits on it and where it is filled in, and the rules not checked for a missing value (`drc --project harnesses --to-fill-in`, sheet *To fill in* of the project report, a count in the head of the System tab) | [The values still to fill in](docs/CLI.md#the-values-still-to-fill-in), [List what is still to fill in](docs/GETTING_STARTED.md#list-what-is-still-to-fill-in) |
| The safe-to-mate sheet of a unit (each box pin to measure before the first mating, with the pins of the box connector that no wire reaches from its library device) and the chain tests of the nets through inline pairs | [Safe-to-mate and chain test sheets](docs/CLI.md#safe-to-mate-and-chain-test-sheets) |
| The device interface tables: which device connects to which, by which interface and harness (*Interfaces*), and what each device exposes on each pin (*Devices*), as `.ods` or JSON | [The interfaces between devices](docs/CLI.md#the-interfaces-between-devices) |
| Every wire that carries a signal, in every harness of the project, with both ends (**Edit > Go to…** `+28V`, `wires --project --signal '+28V*'`) | [A signal in every harness](docs/CLI.md#a-signal-in-every-harness) |
| Every item of the project that holds a part number, for a failed connector batch or an obsolete part (**Edit > Go to…** `EX-DS09S-BS`, `parts used`) | [Find where a part is used](docs/GETTING_STARTED.md#find-where-a-part-is-used), [Where a part is used](docs/CLI.md#where-a-part-is-used) |
| One list of what changed in the project since a Git tag: the harnesses added, removed, renamed and changed, the block diagram changes, the change register rows added and the changed harnesses without a new row (**File > Changes in the project since…**, `diff --project --rev`) | [What changed in the project since a revision](docs/CLI.md#what-changed-in-the-project-since-a-revision) |
| The interfaces and box pins that changed since a Git tag, branch or commit, for change requests | [Interface changes since a Git revision](docs/CLI.md#interface-changes-since-a-git-revision) |
| Requirement IDs on a harness, a connector or a wire, checked against `config/requirements.csv`, and the trace matrix | [Requirement trace matrix](docs/CLI.md#requirement-trace-matrix) |
| The mass and length budget of each harness (sheet *Budget* of the plan) and the mass of the project, from the masses in `parts.json`, with the accessories (backshells, sleeving, ties, labels) that name a part (sidecar `accessories`) | [`plan`](docs/CLI.md#harness-design-studio-plan), [accessories](docs/META_FORMAT.md#accessories), [The status table of a project](docs/CLI.md#the-status-table-of-a-project) |
| Trace an interface through inline connectors (a panel break, a bulkhead or a separation connector) from box to box, over two or more harnesses | [Inline connectors](docs/META_FORMAT.md#inline-connectors) |
| One project report (`.ods`) with the status, the test results, the interfaces, the connections, the safe-to-mate and chain test sheets, the trace matrix, the planned interfaces and the own fields of the diagram, in one file (**File > Project report…** in the Workbench; on the command line, the commands above one by one) | [Write the project report](docs/GETTING_STARTED.md#write-the-project-report) |

### The block diagram

| What | How-to |
|---|---|
| Draw the system as blocks (flight units with their models, EGSE, GSE, facility, or block types of your own), nested subsystems and typed interfaces; export it as SVG, PNG, a PDF page for a review (its names can be searched and copied) or a list (`.ods`, `.csv`, `.txt`, `.json`) | [Block diagram format](docs/BLOCKS_FORMAT.md), [`blocks`](docs/CLI.md#harness-design-studio-blocks), [A PDF for a review](docs/BLOCKS_FORMAT.md#a-pdf-for-a-review) |
| Read back a unit and interface list changed in a spreadsheet (**Diagram > Import list…**), with the list of changes first | [Import a changed list](docs/BLOCKS_FORMAT.md#import-a-changed-list) |
| Keep a big diagram readable: highlight one interface type, the links not built yet, what one harness kind builds (the bench set-up), a requirement ID or what changed since a Git tag, and export a picture of just that part for a review board (**Diagram > Export picture…** with a highlight on, `blocks export harnesses --highlight power`); fold a subsystem into one box; align blocks; edit several blocks or links at once; jump to any item with **Edit > Go to…** (`Ctrl+P`) | [Draw and edit on the System tab](docs/BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab), [A picture of a highlight](docs/BLOCKS_FORMAT.md#a-picture-of-a-highlight), [Fold a subsystem](docs/BLOCKS_FORMAT.md#fold-a-subsystem) |
| Draw one subsystem with its partners, for a slide or a review (**Diagram > Export subsystem picture…** on the System tab) | [One subsystem with its partners](docs/BLOCKS_FORMAT.md#one-subsystem-with-its-partners) |
| See and list the interfaces that cross the edge of a subsystem, the ones to agree with the payload team or a unit supplier (**Highlight > Across the boundary of…**, `blocks list --boundary Payload`, a sheet *Boundary Payload* in the exported list and the project report) | [Interfaces across a subsystem boundary](docs/BLOCKS_FORMAT.md#interfaces-across-a-subsystem-boundary) |
| Allocate requirement IDs to blocks and interfaces before any harness exists | [Requirement IDs](docs/BLOCKS_FORMAT.md#requirement-ids) |
| Keep your own fields on blocks and links (part number, supplier, power, data rate), with sums per subsystem and over the links of each block | [Your own fields](docs/BLOCKS_FORMAT.md#your-own-fields) |
| Mark a nominal and a redundant link as a pair, and be warned when one harness or one box connector carries both | [Redundant pairs](docs/BLOCKS_FORMAT.md#redundant-pairs) |
| List the lines each link of an interface type must carry (`TX+, TX-, RX+, RX-, GND`), and be warned when a harness that builds it has no wire for one; the same for the shield the type asks for (an overall shield, or each twisted pair in a shielded cable) | [Lines a link must carry](docs/BLOCKS_FORMAT.md#lines-a-link-must-carry), [A shield a link must have](docs/BLOCKS_FORMAT.md#a-shield-a-link-must-have) |
| List what changed in the diagram since a Git tag, branch or commit, field by field, with a renamed block as one change (`renamed: OBC -> OBC-B`), and mark the changes on the exported picture | [Changes since a revision](docs/BLOCKS_FORMAT.md#changes-since-a-revision) |
| Compare the harnesses of the folder with the planned interfaces, per model | [Harnesses against the diagram](docs/BLOCKS_FORMAT.md#harnesses-against-the-diagram) |
| Let HDS propose which links not built yet go together into one harness, for the goals of your team in their order (power and signals apart, fewest harnesses, at most N plugs), beside the diagram, then create them and export the proposal for the review (**Diagram > Propose harnesses…**, `blocks propose`) | [Propose harnesses](docs/BLOCKS_FORMAT.md#propose-harnesses) |
| See which interfaces have a harness, start a new harness from one or more interfaces or one harness per link at once (an end connector without a library device gets one pin for each line of the link type, named after its line; the start of the link is on the left, its end on the right), and tie a harness to its interfaces (`harness.implements`, **Tie by id…** for harnesses tied by names only) | [Connect the dots](docs/BLOCKS_FORMAT.md#connect-the-dots-status-and-new-harnesses), [Harnesses against the diagram](docs/BLOCKS_FORMAT.md#harnesses-against-the-diagram) |
| Draw, change and use the diagram on the **System** tab of the Workbench (no second window, every change saved at once): the state of each link, a double-click opens or starts its harness | [Draw and edit on the System tab](docs/BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab), [From a link to its harness](docs/BLOCKS_FORMAT.md#from-a-link-to-its-harness) |
| See the connectors of each block as ports on its edge, and drag a link from port to port: it snaps to the port that fits | [Ports: the connectors of a block](docs/BLOCKS_FORMAT.md#ports-the-connectors-of-a-block) |
| See where every pin of a unit goes: its harness, wire and far end through splices and inline pairs, or *free* (**Pins of OBC…** from the menu of a block, **Diagram > Port > Pins of device…**; **Edit > Go to…** finds `OBC J4 3`), and export it for the unit team (**Export…**, `wires --project --device OBC --export OBC-pins.ods`) | [Draw and edit on the System tab](docs/BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab) |
| See the as-built pin table of one interface, the ICD for the unit supplier: every pair of box pins that the harnesses of the link join, per model, with the line of the interface type each wire carries and the lines that no wire carries (`missing`) (**Diagram > Link > Pins of link…**, **Pins of IF-8…** in the Properties of a link), and export it (**Export…**, `wires --project --link IF-8 --export IF-8-pins.ods`) | [See the pins of one link](docs/GETTING_STARTED.md#see-the-pins-of-one-link), [The pins of a link](docs/CLI.md#the-pins-of-a-link) |

### Settings and data

| What | How-to |
|---|---|
| Currents, levels, roles, shield ends, twisted groups, harness kind, requirement IDs and waivers in the sidecar | [The sidecar file](docs/META_FORMAT.md#the-sidecar-file) |
| Your team's own fields of each harness (serial number, cable maker, test house), in the Inspector, the status table and the plan cover | [Own fields of a harness](docs/META_FORMAT.md#own-fields-of-a-harness) |
| Derating, EMC, segregation, parts, masses, plan settings, naming and colours of the team in a config folder, also per harness kind | [The config folder](docs/META_FORMAT.md#the-config-folder) |
| Contact ratings given once per connector family, and the workmanship chapter of each process on the bench sheets (opt-in profile `nasa-std-8739.4a`) | [Contact ratings by connector family](docs/META_FORMAT.md#contact-ratings-by-connector-family), [workmanship.json](docs/META_FORMAT.md#workmanshipjson) |
| Set one config key from the command line or the Config window; add, change or remove one part of `parts.json` (**Parts list…** in the Config window); JSON Schemas for the editor | [`config`](docs/CLI.md#harness-design-studio-config), [`schema`](docs/CLI.md#harness-design-studio-schema) |
| Your own block types, models, interface types, harness kinds and pin terminations, with the harness kinds that take a box connector alone (test harnesses: two of them on one box connector are warned); rename, recolour, hide or remove them later, and the change goes through every file of the project (**Design > Types of the project…**) | [Your own types](docs/BLOCKS_FORMAT.md#your-own-types), [`types`](docs/CLI.md#harness-design-studio-types) |
| The connector label of your team on the harness plan, as a pattern such as `{harness}-{device}/{connector}` (by default `MPN [harness:device:connector]`), the cover of the plan (document number, release, company, contact, sub-version) and the notes of the cable maker beside the pigtail tables | [plan.json](docs/META_FORMAT.md#planjson) |
| Save the config folder as a team standard and start each new project from it (**Design > Team standards…**) | [`standard`](docs/CLI.md#harness-design-studio-standard) |
| Four example harnesses and a block diagram, with a shared config folder; an example project with work in progress (built, open and problem links); and `flatsat/`, a finished project with 14 harnesses that checks clean | [Examples](docs/EXAMPLES.md) |
| Work by keyboard and with a screen reader (checked with Orca on Linux and NVDA on Windows): the focus is always visible, Tab never gets caught in a table or on a canvas, Enter presses the focused button, typing in an open menu goes to its entry, on the System tab **Ctrl+Space** keeps the walked block or link selected and the `Menu` key opens its menu, and each control has a name; **Edit > Preferences…** (key `Ctrl+,`) sets the text size (100 % to 200 %, also on Windows) and the colour scheme, at once | [Work by keyboard and with a screen reader](docs/GETTING_STARTED.md#work-by-keyboard-and-with-a-screen-reader) |
| Nothing goes over a network; an audit checks each release | [Security](.github/SECURITY.md#what-hds-does-about-security) |

## Where to go next

| To | Read |
|---|---|
| Choose your way in (plan the system, build a harness) | [Quick start](docs/QUICK_START.md) (also **Help > User manual**, `F1`, in the Workbench: the manual opens at the part about the tab or window you are in, with a search box, and works offline) |
| Learn the app | [Getting started](docs/GETTING_STARTED.md) |
| Find out why a picture was not drawn (Graphviz `dot` stopped) | [Troubleshooting](docs/GETTING_STARTED.md#troubleshooting) |
| Use the command line | [Command line reference](docs/CLI.md) |
| Write a sidecar or a config file | [Sidecar and config format](docs/META_FORMAT.md) |
| Write or read a block diagram | [Block diagram format](docs/BLOCKS_FORMAT.md) |
| Know what each rule checks | [ECSS rules](docs/ECSS_RULES.md) |
| See all documents | [Documentation index](docs/INDEX.md) |
| See what changed | [Changelog](CHANGELOG.md) |
| Contribute | [Contributing](CONTRIBUTING.md) |

### Tutorial videos

Four short videos show the Workbench of Harness Design Studio 6.43 with the made-up flatsat example. Each has English subtitles (`.vtt`). They are in this repository, in [`docs/videos/`](docs/videos/), and are also files of the [6.43.1 release](https://github.com/0h3xn4/wireviz_harness-design-studio/releases/tag/v6.43.1). They are not in the program or its packages. The narrator is an AI voice (see [Credits](CREDITS.md#the-tutorial-videos) and [Disclaimer](DISCLAIMER.md#the-tutorial-videos)). The user manual (`F1`) stays the reference: a later version of the tool can look different from the videos.

1. [What HDS is, and a first tour (all roles, 9 min)](docs/videos/HDS-1-what-HDS-is-and-a-first-tour.mp4) ([subtitles](docs/videos/HDS-1-what-HDS-is-and-a-first-tour.vtt))
2. [The block diagram, for systems engineers (8 min)](docs/videos/HDS-2-the-block-diagram-for-systems-engineers.mp4) ([subtitles](docs/videos/HDS-2-the-block-diagram-for-systems-engineers.vtt))
3. [Design and check a harness, for electrical engineers (6 min)](docs/videos/HDS-3-design-and-check-a-harness-for-electrical-engineers.mp4) ([subtitles](docs/videos/HDS-3-design-and-check-a-harness-for-electrical-engineers.vtt))
4. [Build, test and rework, for AIT engineers (5 min)](docs/videos/HDS-4-build-test-and-rework-for-AIT-engineers.mp4) ([subtitles](docs/videos/HDS-4-build-test-and-rework-for-AIT-engineers.vtt))

## What is where in this repository

This repository is a fork of WireViz with Harness Design Studio on top of it. The folders of
Harness Design Studio:

| Path | What it is |
|---|---|
| [`src/hds/`](src/hds) | The app: the command line (`cli/`), the Workbench (`gui/`), the rules (`drc/`), the harness plan (`ods/`), the block diagram (`blocks/`) and the rest; [Components](docs/COMPONENTS.md) describes each module |
| [`src/hds/examples/`](src/hds/examples) | The example harnesses, with their sidecars and config folder, the example project and the `flatsat/` project (**File > Open example…**) |
| `docs/` (the files in [the index](docs/INDEX.md#harness-design-studio)) | The documents of the app; [`docs/README.md`](docs/README.md) is the way in |
| [`tests/`](tests) | The tests of the app, and the check that WireViz is not changed |
| [`tools/`](tools), [`packaging/`](packaging) | The package build, the release checks, the PDF documents, the offline audit |
| [`.github/`](.github) | CI, release and check workflows, the issue and pull request forms, support and security |

The folders of upstream WireViz, kept as they are:

| Path | What it is |
|---|---|
| [`src/wireviz/`](src/wireviz) | The WireViz engine. It is not changed: `tests/test_wireviz_core.py` holds the hash of each upstream file |
| [`examples/`](examples), [`tutorial/`](tutorial) | The example gallery and the tutorial of WireViz: plain harness files without sidecars. The examples of Harness Design Studio are in `src/hds/examples/` |
| [`docs/upstream/`](docs/upstream), `docs/syntax.md` and the other upstream pages | The WireViz documents (see [the index](docs/INDEX.md#upstream-wireviz-documentation)); `docs/syntax.md` is the reference of the harness file |

How the app uses WireViz is in
[WireViz in this repository](docs/WIREVIZ_IN_THIS_REPOSITORY.md).

## Status and licence

- **Version.** The [latest release](https://github.com/0h3xn4/wireviz_harness-design-studio/releases/latest) and the [changelog](CHANGELOG.md).
- **Platforms.** Ubuntu 24.04 or later and Windows 10 or 11, 64-bit. CI runs the tests on Ubuntu 24.04 and 26.04 and on Windows 10 and 11 (Windows Server 2022 and 2025), and the release workflow builds, installs and checks each package; the `.deb` is built once, on 24.04, and installed on a clean 24.04 and 26.04. macOS is not supported.
- **Builds.** The packages are built from pinned versions (`packaging/constraints.txt`). Two builds of the same commit give the same `.tar.gz`, `.zip` and `.deb`. Before each release, the release workflow scans the SBOM for known vulnerabilities; a known vulnerability, or a scan that cannot run, stops the release.
- **Licence.** This repository is licensed under the GNU General Public Licence, version 3 only (GPL-3.0-only). The full text is in [`LICENSE`](LICENSE). Copyright 2020-2026 Daniel Rojas and the WireViz contributors; 2026 0h3xn4 (as **Help > About** and the copyright file of the `.deb` say).
- **WireViz.** Harness Design Studio uses WireViz (GPL-3.0), by Daniel Rojas and the WireViz contributors, as its engine and does not change it. This project is not affiliated with the WireViz project.
- **Credits.** Harness Design Studio is built on the work of others: WireViz, Graphviz, Python, Qt and Qt for Python, the Python packages click, PyYAML, Pillow, graphviz, openpyxl, et-xmlfile, defusedxml and typing_extensions, the fonts Inter and JetBrains Mono (Inter is embedded in every PDF that the program writes) and the icons of Lucide and Feather. [Credits and sources](CREDITS.md) names each work with its authors and its licence, the libraries of the release packages, and the standards that the rules and the manuals refer to.
- **No warranty.** The software is provided as is, without warranty of any kind. See sections 15 and 16 of the GPL-3.0. Check all results before you use them.
- **Intended use.** Harness Design Studio supports harness design work. It makes no claim of compliance with a standard. Qualified engineers must check each design under their own processes.
- **Disclaimer.** Harness Design Studio is not certified or qualified for any use. Its outputs can be wrong: check every result. None of the authors of the works that it uses, and none of the bodies that publish the standards that it names, made, checked or endorsed it. The names of products, companies, agencies and standards belong to their owners. The example data is made up. The [Disclaimer](DISCLAIMER.md) gives the full text.
- **Status.** This is a free, non-commercial project. There is no support, no service level and no promise of updates.
- **How it was made.** An AI coding assistant generated most of the Harness Design Studio code, tests and documents. The owner of the repository set the requirements and reviewed the work.
- **Privacy.** Harness Design Studio works offline. It collects no personal data and sends nothing over a network.
- **The older program.** The standalone program HDS 5.3 is no longer on this branch. Its code and history are on the branch `archive/standalone-hds-5.3`. Its requirements on the new tool are in [Requirements of 5.3.0](docs/REQUIREMENTS_5.3.md).

---

<details>
<summary>Original WireViz README (this repository is a fork of WireViz)</summary>

# Original WireViz README

The text below is the README of [wireviz/WireViz](https://github.com/wireviz/WireViz), taken from `docs/README.md` at commit [`e4fe099`](https://github.com/wireviz/WireViz/commit/e4fe099f8c7b86736aee7b4227cc794b6e8b36f0) (2025-01-16, WireViz 0.4.1). Its text is the upstream text. **Its install steps (`pip3 install wireviz`, Python 3.7, Ubuntu 18.04) are for upstream WireViz: to install Harness Design Studio, see [Install](#install).** Its headings are one level lower and its relative links point to the right place in this repository. The known problems of that code, which this repository does not change, are listed under [Known problems](docs/WIREVIZ_IN_THIS_REPOSITORY.md#known-problems-in-the-bundled-upstream-wireviz-code-not-changed-in-this-repository). An untouched copy is in [`docs/upstream/README.upstream.md`](docs/upstream/README.upstream.md). The steps to refresh it are in [Refresh the embedded README](docs/WIREVIZ_IN_THIS_REPOSITORY.md#refresh-the-embedded-readme).

<!-- BEGIN UPSTREAM README -->

## WireViz


[![PyPI - Version](https://img.shields.io/pypi/v/wireviz.svg?colorB=blue)](https://pypi.org/project/wireviz/)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/wireviz.svg?)](https://pypi.org/project/wireviz/)
[![PyPI - Downloads](https://img.shields.io/pypi/dm/wireviz)](https://pypi.org/project/wireviz/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

### Summary

WireViz is a tool for easily documenting cables, wiring harnesses and connector pinouts. It takes plain text, YAML-formatted files as input and produces beautiful graphical output (SVG, PNG, ...) thanks to [GraphViz](https://www.graphviz.org/). It handles automatic BOM (Bill of Materials) creation and has a lot of extra features.


### Features

* WireViz input files are fully text based
  * No special editor required
  * Human readable
  * Easy version control
  * YAML syntax
  * UTF-8 input and output files for special character support
* Understands and uses color abbreviations as per [IEC 60757](https://en.wikipedia.org/wiki/Electronic_color_code#Color_band_system) (black=BK, red=RD, ...)
  <!-- * Optionally outputs colors as abbreviation (e.g. 'YE'), full name (e.g. 'yellow') or hex value (e.g. '#ffff00'), with choice of UPPER or lower case (#158) -->
* Auto-generates standard wire color schemes and allows custom ones if needed
  * [DIN 47100](https://en.wikipedia.org/wiki/DIN_47100) (WT/BN/GN/YE/GY/PK/BU/RD/BK/VT/...)
  * [IEC 60757](https://en.wikipedia.org/wiki/Electronic_color_code#Color_band_system)   (BN/RD/OR/YE/GN/BU/VT/GY/WT/BK/...)
  * [25 Pair Color Code](https://en.wikipedia.org/wiki/25-pair_color_code#Color_coding) (BUWH/WHBU/OGWH/WHOG/GNWH/WHGN/BNWH/...)
  * [TIA/EIA 568 A/B](https://en.wikipedia.org/wiki/TIA/EIA-568#Wiring)  (Subset of 25-Pair, used in CAT-5/6/...)
* Understands wire gauge in mm² or AWG
  * Optionally auto-calculates equivalent gauge between mm² and AWG
* Is suitable for both very simple cables, and more complex harnesses.
* Allows for easy-autorouting for 1-to-1 wiring
* Generates BOM (Bill of Materials)

_Note_: WireViz is not designed to represent the complete wiring of a system. Its main aim is to document the construction of individual wires and harnesses.


### Examples

#### Demo 01

[WireViz input file](examples/demo01.yml):

```yaml
connectors:
  X1:
    type: D-Sub
    subtype: female
    pinlabels: [DCD, RX, TX, DTR, GND, DSR, RTS, CTS, RI]
  X2:
    type: Molex KK 254
    subtype: female
    pinlabels: [GND, RX, TX]

cables:
  W1:
    gauge: 0.25 mm2
    length: 0.2
    color_code: DIN
    wirecount: 3
    shield: true

connections:
  -
    - X1: [5,2,3]
    - W1: [1,2,3]
    - X2: [1,3,2]
  -
    - X1: 5
    - W1: s
```

Output file:

![Sample output diagram](examples/demo01.png)

[Bill of Materials](examples/demo01.bom.tsv) (auto-generated)

#### Demo 02

![](examples/demo02.png)

[Source](examples/demo02.yml) - [Bill of Materials](examples/demo02.bom.tsv)

#### Syntax, tutorial and example gallery

Read the [syntax description](docs/syntax.md) to learn about WireViz' features and how to use them.

See the [tutorial page](tutorial/readme.md) for sample code, as well as the [example gallery](examples/readme.md) to see more of what WireViz can do.


### Usage

#### Installation

##### Requirements

WireViz requires Python 3.7 or later.

WireWiz requires GraphViz to be installed in order to work. See the [GraphViz download page](https://graphviz.org/download/) for OS-specific instructions.

_Note_: Ubuntu 18.04 LTS users in particular may need to separately install Python 3.7 or above, as that comes with Python 3.6 as the included system Python install.

##### Installing the latest release

The latest WireViz release can be downloaded from [PyPI](https://pypi.org/project/wireviz/) with the following command:
```
pip3 install wireviz
```

##### Installing the development version

Access to the current state of the development branch can be gained by cloning the repo and installing manually:

```
git clone <repo url>
cd <working copy>
git checkout dev
pip3 install -e .
```

If you would like to contribute to this project, make sure you read the [contribution guidelines](docs/CONTRIBUTING.md)!

#### How to run

```
$ wireviz ~/path/to/file/mywire.yml
```

Depending on the options specified, this will output some or all of the following files:

```
mywire.gv         GraphViz output
mywire.svg        Wiring diagram as vector image
mywire.png        Wiring diagram as raster image
mywire.bom.tsv    BOM (bill of materials) as tab-separated text file
mywire.html       HTML page with wiring diagram and BOM embedded
```

Wildcards in the file path are also supported to process multiple files at once, e.g.:
```
$ wireviz ~/path/to/files/*.yml
```

To see how to specify the output formats, as well as additional options, run:

```
$ wireviz --help
```


#### (Re-)Building the example projects

Please see the [documentation](docs/buildscript.md) of the `build_examples.py` script for info on building the demos, examples and tutorial.

### Changelog

See [CHANGELOG.md](docs/CHANGELOG.md)


### Status

This is very much a work in progress. Source code, API, syntax and functionality may change wildly at any time.


### License

[GPL-3.0](LICENSE)

<!-- END UPSTREAM README -->


</details>

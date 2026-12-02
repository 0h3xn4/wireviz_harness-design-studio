# Export the outputs

This page is for the person who makes the files to build and test a harness from. It tells you how to write the build workbook and the lists of a design (wire lists, pinouts, parts list, test tables, labels, block diagram) into the `outputs` folder, how to build a harness from the workbook, how to add the PDF drawings, and how to check that the files are current. Enter the build data first (strip lengths, contacts, crimp tools, accessories): [enter the build data](enter-the-build-data.md).

**Example** (practice project): `harness-design-studio new practice --template build-data-and-as-built` makes a finished example whose build workbook shows the build data: strip lengths on every wire, the contact EX-CONTACT-22 with its crimp tool, and sleeving, heat shrink, a label and a backshell on W001.

## Contents

- [Before you start](#before-you-start)
- [1. Export](#1-export)
- [2. What you get](#2-what-you-get)
  - [PDF and Excel files at a glance](#pdf-and-excel-files-at-a-glance)
- [3. The build workbook, sheet by sheet](#3-the-build-workbook-sheet-by-sheet)
- [4. Build a harness from the workbook](#4-build-a-harness-from-the-workbook)
- [What the build workbook holds, and what it does not](#what-the-build-workbook-holds-and-what-it-does-not)
- [5. The PDF drawings (optional)](#5-the-pdf-drawings-optional)
- [6. Read a file](#6-read-a-file)
- [7. Check that the outputs are current](#7-check-that-the-outputs-are-current)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a generated project ([generate harnesses](generate-harnesses.md)), or a project with connections ([connect two connectors](connect-two-connectors.md)). Export needs at least one harness or one connection. A project with connections and no harness exports the connection list only.
- Generate after each change of the design, then export. If the design changed after the last generate, the export still writes the files of that generate, but it warns you: the command line prints `warning: [plans_out_of_date]`, and the Export window shows the warning with a **Generate first** button. `harness-design-studio export DIR --generate` generates first and then exports (since 5.3.0).
- The tool makes all of `outputs/` from the design. Do not edit these files: change the design and export again. You can delete the `outputs` folder at any time and make it again.
- Placeholder values show in the outputs: gauges say `pending`, test limits say `TBD (placeholder)` ([fill in the engineering values](fill-in-engineering-values.md)). In the build workbook a missing value says `to fill in`.

## 1. Export

**In the app** (GUI, not run)

1. Press **Export…** in the top bar (or **File > Export…**, Ctrl+E). On the Next step page the button is **Export the build sheets**. The window **Export outputs** opens.
2. Tick **Include the PDF drawings** if you want the harness drawings ([section 5](#5-the-pdf-drawings-optional)).
3. Tick **Include the open data (JSON and CSV of every result)** if you want it ([export the data](export-the-data.md)).
4. Press **Export**. The window lists the files written, for example "36 files written to …".

![The Export outputs window before an export: the output folder, the tree of harnesses and documents with the build workbook of each harness, the check box Include the PDF drawings not ticked, and the Export button](../img/export-window.png)

- The export always writes all files of all harnesses. The two check boxes are the only choices. The ticks in the tree only choose which files the list shows and which files **Copy selection to folder…** copies.
- **Include the PDF drawings** is ticked at the start only when the last export into this folder had drawings.
- The window counts `manifest.json`, so it shows one file more than the command line (36 for the practice project).
- In the list, **Copy path** (or Enter, or a double-click) puts the path of the selected file on the clipboard. **Reveal in folder** (Ctrl+Enter) shows its folder in the file manager. The editor does not open a file: paste the path into the program that you choose.
- **Exported files** in the Outputs area lists the same files with their checksums ([section 7](#7-check-that-the-outputs-are-current)).

| The window says or does | Why |
| --- | --- |
| a folder chooser: *Choose an empty folder to save the project in. The files are then exported next to it* | The project has no folder yet (the sample, or a project that you did not save). The project is saved there, then exported. Cancel stops it. |
| why it cannot export, and up to five damaged files | The project is read-only or has damaged files. Save a copy to a new folder, or repair the files. |
| *There are no harnesses yet. Generate harnesses first.* | The project has no harness and no connection. |

**On the command line**

```
harness-design-studio export wheel-link
```

```
35 files written to wheel-link/outputs (model <hash>).
Build workbooks: wheel-link/outputs/harnesses/W001/W001_build.xlsx, wheel-link/outputs/harnesses/W002/W002_build.xlsx.
```

Add `--drawings` for the PDF drawings ([section 5](#5-the-pdf-drawings-optional)).

**The output check.** A separate routine checks the files before they are written. It compares the tables, the drawings, the PDF texts and the workbooks (cell by cell) with the design. If it finds a problem, nothing is written, and the window shows "The self-check found n problem(s) in the outputs, so nothing was written" with the first problems.

| Message | Why |
| --- | --- |
| "This project is read-only, so nothing was exported. Save a copy to a new folder first." | The project is read-only or has damaged files. |
| "The project was edited while this ran, so the result was dropped. Please try again." | You edited the project during the export. |

**Only the block diagram.** For a picture for a slide, a test plan or an e-mail, choose **File > Export diagram…** (also in Ctrl+K, in each role). It writes `<name>.svg`, `<name>.pdf` and `<name>.png`. It needs no project folder, no harness and no check, and it changes nothing in the project. A project with no device gives *Nothing to draw yet*.

## 2. What you get

The files of the practice project, which has no build data. The command line counts 35 files. With `--drawings` it counts 41: the six files marked *only with --drawings* are added. A harness with accessories also gets `accessories.csv`.

```
wheel-link/outputs/
  manifest.json                  tool version, model hash, a checksum of every file
  README.txt                     the notice, and where each kind of file carries it
  harnesses/W001/
    W001_build.xlsx              the build workbook: the file to build the harness from
    wirelist.csv  pinouts.csv  bom.csv  mass_length.csv  tests.csv  labels.csv
    accessories.csv              only for a harness that has accessories
    wireviz.yaml                 a WireViz-style description (best effort)
    W001.xlsx                    all tables of the harness as an Excel workbook (data)
    drawing_A3.pdf  drawing_A4.pdf  drawing_A3_s1.svg   the harness drawing (only with --drawings)
  harnesses/W002/ ...            the same for each further harness
  system/
    block_diagram.pdf  block_diagram.svg      the devices and their links
    harness_overview.pdf  harness_overview.svg
    bom.csv  mass_length.csv  box_pinouts.csv  mating_matrix.csv  traceability.csv
    drc_report.md  drc_findings.csv  changelog.csv  version_report.md
    export.json  provenance.json  system.xlsx
    connections.csv  connections.xlsx   the connection list: only when the project has connections
```

| File | What it is for |
| --- | --- |
| `<ID>_build.xlsx` | The build workbook of one harness ([section 3](#3-the-build-workbook-sheet-by-sheet)). |
| `<ID>_plan.ods` | Only with `--harness-plan`: the harness plan in the users' layout ([export the harness plans](export-the-harness-plans.md)). |
| `wirelist.csv` | Each wire: signal, interface, connectors, pins, gauge, part, colour, length. Columns added only when they apply: *EMC class*, *Requirement*, *Label*, *Note*, *Strip A (mm)* and *Strip B (mm)*. |
| `pinouts.csv`, `box_pinouts.csv` | Each pin of each cable connector, and of each device connector, with its wire and if it is spare. Columns added only when a pin has a value: *Function*, *Termination*, *Contact*, *Direction*; in `box_pinouts.csv` also *Current (A)*. |
| `bom.csv` | The bill of materials ([BOM](../GLOSSARY.md)): parts and quantities with approval status, also the contacts and the accessory parts. A wire part with `conductors` 2 (a twisted pair) counts the metres of the cable, not of each wire. Set `conductors` on your pair parts (a *Conductors* column in the [parts import](import-data.md#approved-parts-list)); the tool does not guess it. |
| `accessories.csv` | The accessories of a harness (sleeving, heat shrink, labels, backshells): kind, part, target, position, length, quantity, note. Only for a harness that has some ([enter the build data](enter-the-build-data.md)). |
| `mass_length.csv` | Wire length and mass, and what is still unknown. Totals count only what is known. |
| `tests.csv` | A continuity test for each wire, and an isolation test for each wire and shield. |
| `labels.csv` | One label for each connector, two for each wire, and one for the harness if it has a label. |
| `mating_matrix.csv` | Which cable connector mates with which device connector, with the gender of each. |
| `traceability.csv` | Which wires carry which interface (and which connection). With requirement IDs, a column *Requirement*. |
| `connections.csv`, `connections.xlsx` | The connection list (ICD style), only for a project with connections: one row for each pair of pins, with both ends, the interface type, the harness and the note. The workbook also has a summary sheet. It is the file to hand over ([`OUTPUTS.md`](../OUTPUTS.md#connection-list-systemconnectionscsv-and-xlsx)). |
| `<ID>.xlsx` | The tables of the harness as sheets, as data. It is not the build workbook. |
| `drc_report.md` | The same report as `harness-design-studio drc`. |
| `changelog.csv`, `version_report.md` | The change log and the history of each harness ([release a harness](release-a-harness.md)). |
| `export.json` | The full model in one JSON file, for other tools. |
| `provenance.json` | The tool version and design that made the outputs, the library, and each config file with its placeholder flag. |
| `README.txt` | The notice, for the JSON files that cannot hold a comment line. |

Only the A3 drawing is also an SVG. The full list and the limits: [`OUTPUTS.md`](../OUTPUTS.md). With **Include the open data**, the files of `harness-design-studio export-data` go into `outputs/data/`. `manifest.json` does not list them ([export the data](export-the-data.md)).

### PDF and Excel files at a glance

| You want | File | How you get it |
| --- | --- | --- |
| a harness to build from, as a spreadsheet | `harnesses/<ID>/<ID>_build.xlsx` | each export ([section 3](#3-the-build-workbook-sheet-by-sheet)) |
| the tables of one harness as a spreadsheet | `harnesses/<ID>/<ID>.xlsx` | each export |
| the tables of the system as a spreadsheet | `system/system.xlsx` | each export |
| the connection list (ICD style) as a spreadsheet | `system/connections.xlsx` | each export of a project with connections |
| the interface control document as a PDF | `system/icd.pdf` | only with **Include the interface control document (PDF)** or `export --icd`; or `icd` ([export the ICD](export-the-icd.md)) |
| the block diagram as a PDF | `system/block_diagram.pdf` | each export; or **File > Export diagram…** (PDF, SVG and PNG of the diagram only) |
| the overview of the harnesses as a PDF | `system/harness_overview.pdf` | each export |
| a harness drawing as a PDF | `harnesses/<ID>/drawing_A3.pdf` and `drawing_A4.pdf` | only with **Include the PDF drawings** or `export --drawings` ([section 5](#5-the-pdf-drawings-optional)) |

The same lists are also `.csv` files next to the workbooks.

## 3. The build workbook, sheet by sheet

`harnesses/<ID>/<ID>_build.xlsx` is the file to build a harness from.

- It holds only what the design holds. A missing value says `to fill in`, on an amber background. The tool does not put a default there.
- It has no formulas. The same design gives the same bytes.
- LibreOffice Calc opens and prints it. Nobody tried the drop-down lists and the green tick colour by hand in Excel or Calc.

The ten sheets are in the order of the work. A harness with a branch point also has **Routing** after **Cut list**. A harness with as-built records also has **As-built** before **Review**.

| Sheet | What it holds | What to do with it |
| --- | --- | --- |
| **Start here** | The harness, its version and status, `Ready to build` (yes or no), a table of checks, the author, checker, approver and release date, a row **Lengths** (what the lengths are measured from), a guide to the sheets, and a sign-off block. | Read it first. If the answer is no, fix what is marked. |
| **Cut list** | One row for each wire, in cut order: AWG, part, **Length (m), rear to rear**, **Strip A (mm)**, **Strip B (mm)**, from, to, signal or label, shield group, note. The colour is a coloured cell with its name and IEC 60757 code (`red (RD)`). The column **Cut (x)** is for a tick. | Cut the wires from top to bottom, and tick each one. |
| **Production** | One block for each connector (splices last): a heading row with the ID, part, gender, what it plugs into (`mates MTQ1-J01 (MTQ1:J01)`) and its label. Then one row for each pin: signal, wire, the other end, wire part, colour, AWG, **Length (m), rear to rear**, **Length from**, the label at this end, and the shield groups. Each wire is in two rows, one for each end. The column **Done (x)** is for a tick. | Use it at the bench, one connector at a time: which pin goes to which pin, with which wire, how long, with which label. |
| **Connectors** | One block for each connector, then one row for each pin: signal, function, wire, colour, AWG, where the wire goes, termination, contact size, **Contact**, **Tool**, and the tick columns **Terminated (x)**, **Inserted (x)** and **Checked (x)**. A pin with no wire is grey and says `(spare)`. | Work through one connector at a time. |
| **Parts** | The bill of materials of this harness, with the approval in colour and in words: green approved, amber pending, red other. | Take the parts from stock. You can easily see a part that is not approved. |
| **Accessories** | The accessories with the column **Done (x)**. With none: `No accessories entered.` | Install sleeving, heat shrink, labels and backshells, and tick each. |
| **Labels** | The labels of `labels.csv` with the column **Done (x)**. | Print and attach the labels, and tick each. |
| **Tests** | The continuity and insulation tests with the expected value, the limit and the test voltage (`TBD (placeholder)` until set). The columns **Measured**, **Result**, **Initials** and **Date** are empty. | Do the tests and write the results. **Result** offers `Pass` and `Fail`, and becomes green or red. |
| **Review** | For the reviewer: the release entry, the review checklist with **Done (x)**, each finding of the harness with its state and if it stops the release, the open values, the sources (the ICD of each device connector, the approval and link of each part), and how to explain an ID. | Review on a printout, or on a copy outside `outputs/`. |
| **About** | The tool version and the model hash. | Make sure that it is the design that you want. |

**The checks on Start here**

| Check | Status when something is open |
| --- | --- |
| Wires without a length | `TO FIX` |
| Wires without a gauge | `TO FIX` |
| Wires without a colour | `TO FIX` |
| Wires without a part | `TO FIX` |
| Pins in use without a termination | `NOTE` |
| Wires without strip lengths | `NOTE` |
| Pins in use without a contact part | `NOTE` |
| Parts that are not approved | `NOTE` |

- `Ready to build` says `yes` when no line is `TO FIX`. A `NOTE` does not stop it.
- While the config files are placeholders, it says `yes (values rest on placeholder configuration: …)`, and the line *Placeholder files* lists them. The gauges and limits then use values that nobody reviewed.
- Each open line tells what to do, for example import the lengths.

**The cut order.** Thick wires before thin ones (a smaller AWG number is a thicker wire), then by colour name, then the shorter wire first. A wire with no gauge, colour or length comes last in its group.

**Ticks and printing.**

- A tick column takes an `x` (the cell offers it in a list). A cell with an `x` becomes green.
- On **Cut list**, **Production**, **Connectors**, **Parts**, **Accessories**, **Labels** and **Tests**, the header row stays on screen and prints on each page.
- These sheets and **Start here** print on A4 landscape. The footer has the tool version and model hash, the sheet name and the page number.
- **Cut list**, **Parts**, **Accessories**, **Labels** and **Tests** have filters.

**Print the Production sheet.**

1. Open your copy of the workbook ([section 4](#4-build-a-harness-from-the-workbook), step 3).
2. Select the sheet **Production**.
3. Print this sheet only (**File > Print** in LibreOffice Calc or Excel).

The sheet is set to A4 landscape, one page wide, with the headings on each page. A connector block that does not fit starts on a new page. Nobody printed the sheet on a real printer yet.

**The Review sheet.** It holds, for one harness, what a reviewer looks at, in the order of a review:

1. the release entry (`Release: not released yet.`, or the date, the names and the comment);
2. the review checklist with **Done (x)**. Without a checklist, a sentence tells how to set one: `harness-design-studio config DIR --review-checklist FILE`, or *Settings > Project*;
3. each finding about the harness, open errors first, with its state (`open`, `waived: …`, `accepted as a deviation: …`) and, in **Release**, `stops the release` or `needs a written reason`;
4. the notes of the full project;
5. the open values, each with its count and the first five items;
6. the ICD of each device connector and the approval and link of each part;
7. how to get an explanation of each ID.

Do not tick the file in `outputs/`. A changed file there makes `verify DIR --outputs` report `out_modified` and `out_review`, and stops the release. The tool does not read the ticks: the person who releases says which points were ticked ([release a harness](release-a-harness.md#optional-a-review-checklist-and-its-ticks)).

## 4. Build a harness from the workbook

1. **Export** the project. Open `outputs/harnesses/<ID>/<ID>_build.xlsx`.
2. **Read Start here.** If `Ready to build` says `no`, fix the `TO FIX` lines in the design (for example [fill in the engineering values](fill-in-engineering-values.md), [import the lengths](import-data.md), [set the wire colours](set-wire-colours.md)). Then generate and export again. Read the `NOTE` lines and decide if they are important for this harness.
3. **Work on a copy.** Save a copy of the workbook outside `outputs/` (**Copy to folder…** in **Exported files**, or copy the file). Print or fill in the copy. The next export overwrites the file in `outputs/`. `verify DIR --outputs` reports a changed file there (`out_modified`, `out_build`).
4. **Take the parts** on **Parts** and the labels on **Labels**.
5. **Cut** the wires in the order of **Cut list**. Strip each end to **Strip A (mm)** and **Strip B (mm)**. Tick each row.
6. **Terminate.** For each connector, use its block on **Production** (where each wire goes, which label) and on **Connectors**. Install the **Contact** with the **Tool** that it names. Tick **Terminated**, **Inserted** and **Checked**.
7. **Install the accessories** on **Accessories**, and tick each.
8. **Test.** Write the measured value, the result, your initials and the date on **Tests**.
9. **Sign off** on **Start here** (five steps, with name, date and signature).
10. If the design changes later, export again. Compare the model hash in the footer with the hash of your copy. A different hash is a different design.

The tick columns and the sign-off block are for persons. The tool does not read them.

## What the build workbook holds, and what it does not

The workbook holds the build data **that you entered** ([enter the build data](enter-the-build-data.md)):

- the **strip length** of each wire end (*Strip A (mm)*, *Strip B (mm)* on **Cut list**);
- the **contact** of each pin and its **crimp tool** (*Contact*, *Tool* on **Connectors**);
- **sleeving, heat shrink, labels and backshells**, with the position in words, a length and a quantity (**Accessories**).

A value that you did not enter says `to fill in`. The two `NOTE` lines on **Start here** count them. The tool sets none of these values and checks none of them: it does not know if a contact fits a pin, if a strip length is correct, or which tool is correct. The position of a label is the *Position* of an accessory of the kind *label*. The workbook does not draw it.

## 5. The PDF drawings (optional)

The export writes the harness drawings (`drawing_A3.pdf`, `drawing_A4.pdf`, `drawing_A3_s<n>.svg`) only when you ask for them. It always writes the system diagrams (`block_diagram`, `harness_overview`, PDF and SVG).

**On the command line**, add `--drawings`:

```
harness-design-studio export wheel-link --drawings
```

```
41 files written to wheel-link/outputs (model <hash>).
```

The six more files are the three drawing files of `W001` and of `W002`. An export without `--drawings` into a folder with drawings removes them, and says: `The PDF drawings of the earlier export were removed; add --drawings to write them again.`

**In the app** (GUI, not run), tick **Include the PDF drawings** in the window **Export outputs** before you press **Export**. The tree then lists the drawing documents. An export with the box cleared removes the drawings of an earlier export.

![The Export outputs window after an export with Include the PDF drawings ticked: the number of files written, the list of files with their sizes, and the drawing documents in the tree of each harness](../img/export-window-done.png)

- **After a release**, the tool writes the outputs again with the same set as the export before it: with drawings if that export had them ([release a harness](release-a-harness.md)).
- The output check accepts a set with the drawings of each harness, and a set with none.

## 6. Read a file

Each file has the tool version and a **model hash** (a short fingerprint of the design). A CSV or YAML file starts with two comment lines:

```
# harness-design-studio 5.2.0 model <hash>
# harness-design-studio 5.2.0. Provided as is, without warranty. Verify before use.
```

- A program that reads the CSV must skip the lines that start with `# `.
- The Excel workbooks have the same stamp on the sheet **About**. The build workbook also has it in the footer and on **Start here**. You can find the design of a printed sheet from this hash.

The first rows of `harnesses/W002/pinouts.csv`:

```
Connector,Role,Mates with,Part,Pin,Signal,Interface,Wires,Spare
W002-P1,cable,PCDU1-J01,EX-MICROD-9-M,1,PWR,IF-001,W002-001,no
W002-P1,cable,PCDU1-J01,EX-MICROD-9-M,2,RTN,IF-001,W002-002,no
W002-P1,cable,PCDU1-J01,EX-MICROD-9-M,3,,,,yes
```

**The harness drawing** (only with `--drawings`) is a wiring diagram:

- The connectors are tables on the left and right, with each used pin and its signal. The wires go between them.
- Each cable has a block with its wires, the gauge ("pending" when not decided) and the length.
- The wire colours show only if you set them ([set wire colours](set-wire-colours.md)). Wires with no colour are grey.
- The title block shows "-" for author, checker, approver and date until the harness is reviewed and released. Its fields come from `config/titleblock.json` ([naming and title block](naming-and-title-block.md)).

**Numbers and cells.**

- The tables and the YAML keep all digits (1234.567 mm stays 1234.567). Only the text on the drawings is rounded.
- A CSV cell that starts with `=`, `+`, `-` or `@` and is not a number gets a `'` in front (`+5V` is written `'+5V`; `-12` stays `-12`). A spreadsheet then does not read it as a formula.
- The same design gives the same bytes of the Excel files on each computer.

## 7. Check that the outputs are current

**In the app**

- The status chip in the top bar and the header of the **Harness** tab show the state: *Up to date*, *Outputs out of date*, *Not exported* or *Outputs changed*. A banner offers **Export…** when the files are out of date.
- Hold the pointer on the outputs chip of the **Harness** tab to read the state in words, for example "Outputs: out of date, the design changed after the last export."
- The top-bar chip and the banner are problem notices. When they are off, the **Harness** tab header, the **Lists** tab and `verify --outputs` still show the state ([read and fix problems](read-and-fix-problems.md#turn-the-problem-notices-off)).

**Exported files.** Open the **Lists** tab (**Outputs** on the rail, Ctrl+3). Under the tables, **Exported files** lists each file of the `outputs` folder: document, harness, format, size, time written, **SHA-256** and state. The state compares the file with `manifest.json`:

| State | Meaning |
| --- | --- |
| *Matches export* | the file is as the export wrote it |
| *Changed since export* | the file was changed |
| *Missing* | the manifest lists it, the folder does not hold it |
| *Not in the export* | the folder holds it, the manifest does not list it |

**Copy path**, **Reveal in folder** and **Copy to folder…** work on the selected files. **Verify** reads the folder again. The list does not change a file.

**On the command line**

```
harness-design-studio verify wheel-link --outputs
```

```
2 interfaces and 6 wires checked: 0 error(s)
```

After you change the design and do not export again, the same command fails (exit code 1). The first lines are:

```
error: [outputs_outdated] The model changed after the harness plans were generated. Generate again before releasing.
error: [out_stale] The outputs were made from an older version of the design.
```

It also finds files that were edited or deleted after the export (`out_modified`; an edited build workbook also gives `out_build`). To fix: `harness-design-studio generate wheel-link`, then `harness-design-studio export wheel-link`.

## Common mistakes

| Problem | Cause and fix |
| --- | --- |
| Export opens a folder chooser first | The project has no folder (the sample, or a project that you did not save). Choose an empty folder: the project is saved there, and the files are exported next to it. On the Harness tab, the text next to **Export** says *Asks where to save first*; for a read-only project, *Read-only: save a copy first*. |
| "error: there are no harnesses to export; run `harness-design-studio generate` first, or `harness-design-studio export --generate`." | The project has interfaces, but no harness and no connection. Generate, or use `export --generate`. |
| "error: nothing to export: the project has no interfaces or connections yet. …" | The project has no interface and no connection. Add them in the app (or import them), or connect two connectors. |
| A file in `outputs/` was edited | The next export overwrites it, and `verify --outputs` reports it. Change the design instead. Tick the build workbook on a copy ([section 4](#4-build-a-harness-from-the-workbook)). |
| The drawing PDFs are not in `outputs/` | `export` writes them only with `--drawings` (in the app: **Include the PDF drawings**) ([section 5](#5-the-pdf-drawings-optional)). |
| `outputs/` went into Git | The `.gitignore` of the tool covers lock, backup and temporary files, not `outputs/`. Add `outputs/` if you do not want it in Git ([use Git and CI](use-git-and-ci.md)). |
| A CSV in a spreadsheet starts with lines that start with `#` | That is the stamp and the notice. They are correct. |
| `warning: [out_pdf_chars] These characters cannot be shown in the PDF ...` | A name or note has characters outside Windows-1252 (for example Ω). The PDF prints `?`. The SVG, the CSV files and the workbook keep them. The files are written ([troubleshooting](../TROUBLESHOOTING.md)). |

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [naming and title block](naming-and-title-block.md), [release a harness](release-a-harness.md), [set wire colours](set-wire-colours.md)

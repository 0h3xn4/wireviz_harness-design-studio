# Import data

This page tells you how to bring data that you already have into a project: interfaces, your approved parts list, segment lengths, build data and your team's signal names. Each import shows a preview first.

**Example** (practice project): `harness-design-studio new practice --template imports-from-files` makes a finished example: the devices of `first-steps` and the contents of the import templates (the approved parts list with each status read as *Review*, two interfaces, a KiCad netlist, a device pinout, the segment lengths, strip lengths and accessories), each import with [its record](#what-an-import-records). `--template names-and-ports` shows [your team's signal names](#your-teams-signal-names-since-440) renamed at the import.

## Contents

- [Before you start](#before-you-start)
- [Interfaces from a table](#interfaces-from-a-table)
- [Approved parts list](#approved-parts-list)
- [Segment lengths](#segment-lengths)
- [Build data: strip lengths, contacts, accessories, cable and shield ends](#build-data-strip-lengths-contacts-accessories-cable-and-shield-ends)
- [Other imports](#other-imports)
- [Your team's signal names](#your-teams-signal-names-since-440)
- [What an import records](#what-an-import-records)
- [Where the library data come from](#where-the-library-data-come-from)
- [Common mistakes](#common-mistakes)

## Before you start

1. Make a practice project: `harness-design-studio new wheel-link --template first-steps`.
2. Copy the start files of the imports (the templates):

   ```
   harness-design-studio templates my-templates
   ```

   ```
   22 files written to my-templates. Start with my-templates/README.md.
   ```

   In the app (since 5.2.0): **File > Import > Save the import templates…**, or the button with the same words on the first page of the import wizard. Choose a folder: the templates go into a new folder `import-templates` inside it (`import-templates-2` when that name is taken). The message names the folder and the `README.md`, and has **Open the folder**. It works with no project open, and it changes no project. The app has two templates in other places too: the review checklist (**Settings > Project**, *Use the template's points*) and the pigtail colour code (**Use the example colour code…** under **Settings > Harness plan**).

**How each import works:**

- **Preview first.** In the app, **File > Import** opens one wizard for six kinds of file: interfaces, approved parts, segment lengths, the ampacity table, a device pinout and a KiCad netlist. Select the file, match the columns, read each row with its reason, then import. On the command line, add `--dry-run`: the tool lists the rows and changes nothing. Then run the command again with no `--dry-run`.
- **File types.** CSV or TSV (commas, semicolons or tabs; UTF-8), JSON (a list of flat records, as a parts program exports it) or Excel (`.xlsx`). Of an Excel file, the tool reads the first **visible** sheet and says so: `Reading sheet 'Parts' (the first visible sheet of the workbook).` Put a number with a decimal comma in quotes (`"1,5"`) when commas separate the columns. The maximum is 20,000 rows and 8 MB. Details: [`IMPORTS.md`](../IMPORTS.md).
- **A quote that is not closed** (or is followed by other text in the cell) stops the import, with its line number and exit code 2: `error: Line 2: unbalanced quote. A " opens a text that is never closed, or is followed by other text. Remove the stray quote or write it twice ("") inside a quoted cell. Nothing was imported.`
- **What was read.** Each import first shows the file, the rows, the columns used and ignored (`warning: the column 'Notes' is not read; its values are not imported.`) and the unit, then each converted value. An applied import keeps a record ([what an import records](#what-an-import-records)).
- **Released items.** The tool blocks an import that changes something that a **release froze** (a part, an interface type or a configuration value of a released harness), in the preview and in the real run, with exit code 1 ([change a released harness](change-a-released-harness.md)).

## Interfaces from a table

You can import interfaces in the app (below) or on the command line (since 5.2.0, [at the end of this section](#on-the-command-line)).

1. Open the project. Select **File > Import > Import interfaces…** (Ctrl+Shift+I), or press Enter on **Interfaces** under **Imports** in the **Project** tab. (The Systems engineer role keeps that tab closed: use the menu, or **Show panels**.) The wizard **Import data** opens with *Interfaces* selected.
2. Click **Choose file…** and select a `.csv`, `.tsv`, `.json` or `.xlsx` file. To import text, click **Paste table text instead…**: a window with a box for CSV text opens. Try `my-templates/interfaces.csv`:

   ```
   id,type,from,to,redundancy
   IF-010,RS-422,OBC1,PCDU1,nominal
   IF-011,Primary power,PCDU1,OBC1,nominal
   ```

3. Click **Next**. On page 2, **Match the columns and check the first rows**, correct the guessed columns if necessary (Interface ID, Interface type, From device, To device, Redundancy; `redundancy` is optional). A file of more than 1,500 rows is read in the background, with **Cancel**.
4. Click **Next**. Page 3, **Conflicts and placeholders**, lists each row with its result and reason, for example *Skipped: Device 'RW9' does not exist*, and a summary such as *1 of 2 rows can be imported; 1 have problems. Rows with a problem are skipped; the others are imported.* **Only rows that need attention** hides the correct rows.
5. Click **Next**. Page 4, **Import**, tells what the tool will import. Click the button with the name of the import, for example **Import 1 row**. The tool skips the rows with problems and applies the correct rows in one undo step.

Rules for a row:

- The two devices must exist.
- `type` is the name or ID of an interface type (for example `RS-422`).
- Each device needs a free connector that can carry the type.

### On the command line

```
harness-design-studio import-interfaces DIR interfaces.csv --dry-run
harness-design-studio import-interfaces DIR interfaces.csv
```

- **Headings are required.** The command finds the columns by their headings: *Interface ID*, *Interface type*, *From device*, *To device* and the optional *Redundancy* (also *ID*, *Type*, *From*, *To*; any case). A file without these headings is refused. The command never takes a column by its position; the wizard can, and shows it to you.
- **All or nothing.** Each row is checked and listed (`row 3: ERROR Unknown interface type 'warp-link'`). A row with a problem stops the import, and nothing is changed (exit 1). `--skip-bad-rows` imports the good rows and lists the others, as the wizard does.
- **Adds, never changes.** An interface ID that is in use is refused.
- The import is recorded, as every import is ([what an import records](#what-an-import-records)). The template `interfaces.csv` (`harness-design-studio templates FOLDER`) is a file the command reads.

## Approved parts list

The starter library has only example parts, and none is approved. Import your approved parts list to replace them. You tell the tool what the approval values in your file mean. The tool never decides that a part is approved.

- **In the app:** **File > Import > Import approved parts…**. The wizard asks which words in the file mean approved, not decided and not approved.
- **On the command line:**

```
harness-design-studio import-parts wheel-link my-templates/approved-parts.csv --approved Approved --pending Review --rejected Rejected --dry-run
```

```
Read 5 row(s) of approved parts from approved-parts.csv (sha256 b3e2067afea8).
Columns read: part number -> part_number, manufacturer -> manufacturer, description -> description, category -> category, pin count -> pin_count, approval status -> approval
row 2: OK updated EX-MICROD-9-F
row 3: OK updated EX-MICROD-9-M
row 4: OK updated EX-MICROD-15-F
row 5: OK updated EX-RJ45-F
row 6: OK updated EX-DSUB-9-F
5 part(s) ready, 0 row(s) with problems.
Dry run: nothing was changed.
```

Run it again with no `--dry-run`:

```
harness-design-studio import-parts wheel-link my-templates/approved-parts.csv --approved Approved --pending Review --rejected Rejected
```

```
...
Imported 5 part(s). Project parts library (version 0), source: approved-parts.csv (sha256 b3e2067afea8), date: not recorded.
Import record: parts:approved-parts.csv written to imports/records.json.
```

**Columns.** The tool matches the columns by heading:

- part number, manufacturer, description, category, specification, approval status, pin count, mass, mass per metre, mating part,
- `Tool` or `Crimp tool`: the crimp tool of a part of the category *contact* ([enter the build data](enter-the-build-data.md#2-contacts-and-crimp-tools)),
- `Conductors`: the number of conductors in one metre of a wire part (2 for a twisted pair), so that the bill of materials counts the metres of cable,
- **ratings**: `contact_current_a`, `rated_voltage_v`, `dielectric_withstand_v`, `max_temp_c`, `mating_cycles`, `shield_insulated`, `conductive_finish` (`Contact current (A)` counts as `contact_current_a`). The rules read them. The rule for the current of a contact needs `contact_current_a` on the connector parts. An empty cell does not change a rating.

**From InvenTree.** Export the parts table of InvenTree as CSV, TSV, JSON or XLSX and import the file as it is:

- `IPN` is the part ID (the `ID` of InvenTree is a database number).
- `Name` or `Description` is the description. `MPN` is the part number. `Manufacturer`, `Weight` and `Category` are read with these names.
- A category path such as `Connectors/D-Sub` becomes `connector`. The tool refuses a row with a category that it does not have.
- The tool never connects to an InvenTree server or to the network. You still tell it what the approval values mean.

**Rules:**

- Each row needs a category: a `category` column, or `--category connector` for the full file.
- Masses are in grams. For kilograms, give `--mass-unit kg` (or `lb`, `oz`). The tool shows each conversion, for example `Converted, row 2 (ZZ-1): 0.25 kg = 250 g`. With no option, and a mass column, it prints `Unit: mass in g (assumed; --mass-unit says another).`
- You can give an option more than one time: `--approved Yes --approved Approved`.
- Numbers must be plain: digits with a point (`12.5`) or one decimal comma (`1,5`, in quotes when commas separate the columns). The tool refuses `1e3`, `1_0`, `-0` and `1,234` (1.234 or one thousand?). Each message names the field and the row: `row 3: ERROR Mass (g) '1,234' could mean 1.234 or a thousands separator; write it with a point`.
- A pin count is a whole number from 1 to 1000: `row 4: ERROR Pin count '0' is not a whole number from 1 to 1000`.
- A part ID can be in the file one time only: `row 3: ERROR 'P1' is already in row 2 of this file; each part may appear once`.
- The tool refuses a file with two columns of approval status (`error: Two columns of the file are both about the approval status; keep only one.`, exit code 2).
- After a release, the tool blocks the import of a part that a released harness uses: `error: This change was blocked because it touches released items.`, then one line for each part. You can import new parts and parts that no released harness uses.
- Imported parts are no longer marked as example data.

**A value that is not in your lists** is an error for its row, and the tool then writes **nothing**. The output without `--pending` and `--rejected` (exit code 1):

```
row 2: OK updated EX-MICROD-9-F
row 3: OK updated EX-MICROD-9-M
row 4: OK updated EX-MICROD-15-F
row 5: ERROR Approval status 'Review' is not in your approved, pending or rejected lists; say what it means
row 6: ERROR Approval status 'Rejected' is not in your approved, pending or rejected lists; say what it means
3 part(s) ready, 2 row(s) with problems.
Nothing was changed.
```

**After the import**, the harness plans and outputs are out of date, because the library changed. Check, then generate and export again:

```
harness-design-studio drc wheel-link
```

```
Open: 1 error(s), 7 warning(s), 8 note(s). Waived: 0.
```

```
harness-design-studio generate wheel-link
harness-design-studio export wheel-link
harness-design-studio drc wheel-link
```

```
Open: 0 error(s), 7 warning(s), 8 note(s). Waived: 0.
```

The error says *The model changed after the harness plans were generated.* After you generate and export again, it is gone. The three approved parts no longer give warnings (10 before the import, 7 now). (These numbers are for a `first-steps` project that was generated and exported before the import.)

## Segment lengths

Import lengths that you measured in a CAD program or a spreadsheet as a table. (A KiCad netlist has no lengths.) The start file `segment-lengths.csv`:

```
harness,segment,length
W001,W001-L1,850
W002,W002-L1,900
```

- **In the app:** **File > Import > Import segment lengths…**. Select the unit in the unit box.
- **On the command line:** `import-lengths`, with `--unit mm|cm|m|in|ft` (`mm` is the default).
- The tool reads the columns **by position**: harness, segment, length.
- Generate first: the segment IDs (`W001-L1`) belong to the generated harnesses. If not, each row fails with *Harness 'W001' does not exist*.
- To find the segment IDs, open the harness in the **Harness** tab, or look in `physical/harnesses/W001.json` under `segments`.

```
harness-design-studio generate wheel-link
harness-design-studio import-lengths wheel-link my-templates/segment-lengths.csv --unit mm --dry-run
```

```
Read 2 row(s) of segment lengths from segment-lengths.csv (sha256 117043908312).
Columns read: harness -> harness, segment -> segment, length -> length
Unit: length in mm (given with --unit).
row 2: OK W001 / W001-L1: 850 mm = 0.85 m
row 3: OK W002 / W002-L1: 900 mm = 0.9 m
2 length(s) ready, 0 row(s) with problems.
Dry run: nothing was changed.
```

Read the rows. Each row shows the value as in the file, the unit, and the metres that the tool stores. A file in metres that is read as millimetres shows at once: a bare `5.0` with no `--unit` shows `5.0 mm = 0.005 m`.

```
harness-design-studio import-lengths wheel-link my-templates/segment-lengths.csv --unit mm
harness-design-studio generate wheel-link
```

```
...
Lengths imported. Generate harnesses again to update the wire lengths.
Import record: lengths:segment-lengths.csv written to imports/records.json.
0 added, 2 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
```

A length is a plain number from 0 to 10000 m. One bad row stops the full import:

```
row 3: ERROR 'abc' is not a length (digits with a decimal point or comma)
1 length(s) ready, 1 row(s) with problems.
Nothing was changed.
```

## Build data: strip lengths, contacts, accessories, cable and shield ends

`harness-design-studio import-build-data DIR FILE` reads a table of the data that a technician needs. In the app (since 5.2.0), use **File > Import > Import build data…**: the wizard tells the kind of table from its headings, asks for the unit of the lengths, shows every row with *Will add*, *Will update*, *No change* or the reason it is refused, and imports all rows as one step. A row with a problem stops the whole import, as on the command line. The values also have their fields in the app. The column headings tell the kind of table (any case; the tool ignores other columns):

| Kind | Headings |
| --- | --- |
| Strip lengths | `Wire`, `Strip A (mm)`, `Strip B (mm)`; optional `Harness` |
| Pin contacts | `Harness`, `Connector`, `Pin`, `Contact`; optional `Tool` |
| Accessories | `Harness`, `Kind`, `Part`, `Target`, `Position`, `Length (mm)`, `Quantity`, `Note`; optional `ID` |
| Part tools | `Part`, `Tool` |
| Cable ends | `Connector`, `Lengths to`; optional `Harness` |
| Shield ends | `Shield group`, `End`, `Pin` and/or `Backshell`; optional `Harness` |

It works as the other imports:

- one line for each row, then the summary; `--dry-run` writes nothing,
- a refused row gives exit code 1, and the tool changes nothing,
- an empty cell does not change a value,
- the same file imported again changes nothing (`Already up to date.`, exit code 0).

The templates `strip-lengths.csv`, `pin-contacts.csv` and `accessories.csv` have example rows:

```
harness-design-studio import-build-data wheel-link my-templates/strip-lengths.csv --dry-run
```

```
Read 2 row(s) of strip lengths from strip-lengths.csv (sha256 4d5035702483).
Columns read: Harness -> harness, Wire -> wire, Strip A (mm) -> strip_a_mm, Strip B (mm) -> strip_b_mm
warning: the column 'Comment' is not read; its values are not imported.
Unit: length in mm (assumed; --unit says another).
Import strip lengths: 2 row(s) read.
row 2: OK strip A 6 mm, strip B 6 mm
row 3: OK strip A 6 mm, strip B 5 mm
2 added, 0 changed, 0 unchanged, 0 refused.
Dry run: nothing was changed.
```

The lengths are in millimetres. `--unit in` reads a file in inches and shows each converted value. Each case, with its output: [enter the build data](enter-the-build-data.md).

## Other imports

| You have | Do this |
| --- | --- |
| A current-by-gauge table | **File > Import > Import engineering values: ampacity table…**, or `harness-design-studio config DIR --ampacity-csv FILE` ([fill in the engineering values](fill-in-engineering-values.md#2-load-the-current-by-gauge-table)) |
| The connector pinout of a device in KiCad | **File > Import > Import KiCad netlist…**, or `harness-design-studio import-netlist` ([import KiCad pinouts](import-kicad-pinouts.md)) |
| The pinout of a device as a table | **File > Import > Import device pinout…**, or `harness-design-studio import-pinout` ([define a device](define-a-device.md#take-the-pinout-from-a-spreadsheet)) |
| Build data as a table | **File > Import > Import build data…**, or `harness-design-studio import-build-data DIR FILE` ([enter the build data](enter-the-build-data.md)) |
| A device from another project | **Add from library…** in the Devices tab, or `harness-design-studio import-devices` ([define a device](define-a-device.md#use-a-device-in-another-project)) |
| Values from a standard | `harness-design-studio config DIR --apply-profile NAME` ([fill in the engineering values](fill-in-engineering-values.md#values-from-a-standard-profiles)) |

## Your team's signal names (since 4.4.0)

A team often has its own words for a signal: `TXP` for the `TX+` of RS-422, `CAN_H` for `CANH`. The interface types use their own names, so a pin named `TTC1_TXP` matches no type, and nothing can connect to it. Give the project a **signal map** one time: a table of your words and the names of the type.

```
harness-design-studio templates my-templates
harness-design-studio config DIR --signal-map my-templates/signal-map.csv
```

```
Signal map: 6 name(s) in config/naming.json.
```

- The template `signal-map.csv` has six example pairs (`TXP,TX+`, `TXN,TX-`, `RXP,RX+`, `RXN,RX-`, `CAN_H,CANH`, `CAN_L,CANL`). Write your words into a copy. A CSV file of two columns or a JSON object both work.
- **In the app:** **Settings > Project**, section **Signal map**: one `TEAM NAME = SIGNAL` on each line, **Take the names of a file…**, then **Save** (one undo step).
- `--signal-map none`, or an empty box, removes the map. The tool supplies no map ([`CONFIG.md`](../CONFIG.md#the-teams-signal-names-since-440)).

Then `import-pinout`, `import-netlist` and the import wizard write the name of the type for your word (the full name, and a name in a port), and list each change after the rows:

```
OBC1-J01: OK added (8 pin(s))
Renamed by the project's signal map (config/naming.json signal_map): 8 signal(s)
  TTC1_TXP -> TTC1_TX+: OBC1-J01 pin 1
  TTC1_TXN -> TTC1_TX-: OBC1-J01 pin 2
  …
  TTC2_RXN -> TTC2_RX-: OBC1-J01 pin 8
OBC1-J01: Ethernet or RS-422 ports: TTC1 (pins 1-4), TTC2 (5-8)
```

- The port (`TTC1`) and its separator stay. A name with two meanings (`TXP_RXN`) does not change, and a warning tells you.
- `--json` lists the changes as `renamed_signals`. The import record keeps each one, so `imports DIR` counts them under *Converted*.
- `import-netlist --signal-map` works for one import, on full names, and has priority ([import KiCad pinouts](import-kicad-pinouts.md)).
- The map works only at the import. A change of the map changes nothing in the project: import the file again.
- The library imports (`import-devices`, `add-device`, `update-device`, `import-subsystem`) do not read the map. Apply the map when you import a pinout, before you save the device to a library.

## What an import records

An applied import writes a record into `imports/records.json` in the project:

- the kind and the name of the file, its SHA-256 and the number of rows read,
- the columns read and ignored, the rows dropped with the reason,
- the converted values (as written, the unit, as stored), the unit and the version of the tool.

The record has no time, no operator and no folder outside the project, so the same import gives the same bytes. It is not part of the design (not in the model hash or the outputs). One undo step removes the import and its record.

`imports` shows the records, and if a source changed after you imported it:

```
harness-design-studio imports wheel-link
```

```
2 import record(s) in imports/records.json.
Kind     Source               Read  Dropped  Converted  Unit  SHA-256       Status
lengths  segment-lengths.csv  2     0        2          mm    117043908312  not checked (no path)
parts    approved-parts.csv   5     0        0          -     b3e2067afea8  not checked (no path)
```

`not checked (no path)` is the status of a file outside the project folder: the record keeps its name and checksum, never its folder. Give its location with `--source`, and the command compares the checksums:

```
harness-design-studio imports wheel-link --check --source my-templates/segment-lengths.csv --source my-templates/approved-parts.csv
```

- A file that is the same shows `unchanged`.
- A file that was edited shows `source changed`, and `--check` ends with exit code 1, so a build can stop and ask for a new import.
- The tool finds a file in the project folder (for example `data/lengths.csv`) by its recorded path, with no `--source`.
- In the app, the first page of **File > Import** lists the earlier imports and marks a changed source with *source changed*. The Next step page says it one time.

Details and the format: [`IMPORTS.md`](../IMPORTS.md#what-an-import-records).

## Where the library data come from

`import-parts` records the file name and its SHA-256 as the **source** of the parts library. You can add more, and set the date of the data yourself (the tool does not read the clock for it). In the app (since 5.2.0), use the group **Parts library** of **Settings > Project**: four fields (*Name*, *Version*, *Source*, *Date of the data*) and **Save**, which saves them as one step. On the command line, use `library DIR --library-name/--library-version/--library-source/--library-date`, or the same options on `import-parts`. The import wizard of the app records only the file name and its checksum.

```
harness-design-studio library wheel-link
harness-design-studio library wheel-link --library-source "Programme parts list, issue 3" --library-date 2026-09-30
```

```
Project parts library (version 0), source: approved-parts.csv (sha256 b3e2067afea8), date: not recorded.
Project parts library (version 0), source: Programme parts list, issue 3, data of 2026-09-30.
```

Before an import, the first line shows *source: not recorded, date: not recorded.* The app shows the same line under the part picker, and each export has it in `system/provenance.json`.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| *Harness 'W001' does not exist* for each row of the lengths file. | The harnesses are not generated, or the columns are in a different order. |
| An approval value is not accepted. | Give each value of your file with `--approved`, `--pending` or `--rejected`. |
| *1,234* is refused. | Write `1.234` or `1234`. The tool does not guess. |
| *This change was blocked because it touches released items.* | A released harness uses the part. Start a new version first. |
| Errors after an import. | The library or the lengths changed, so the plans are out of date. Generate and export again. |
| The lengths are 1000 times too small or too large. | Read the rows of the preview: `5.0 mm = 0.005 m` shows the unit. Give `--unit` when the file is not in millimetres. |
| A column is ignored. | The import names each column that it does not read. Use a heading that the import knows (the lists are above). |

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [import KiCad pinouts](import-kicad-pinouts.md), [fill in the engineering values](fill-in-engineering-values.md), [enter the build data](enter-the-build-data.md), [export the outputs](export-the-outputs.md)

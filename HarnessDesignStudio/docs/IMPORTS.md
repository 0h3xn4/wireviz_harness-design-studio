# Importing outside data

Everything is previewed row by row and applied as one undo step (CLI: nothing is written if any row has a problem, and `--dry-run` shows the rows without changing anything). Every import says what it read, what it left out and which unit it used, and an import that is applied is recorded in the project: [what an import records](#what-an-import-records). An import that would change something a release froze is blocked: both the preview and the real run say what is blocked and exit with 1. The command line has imports for parts, segment lengths, device pinouts, KiCad netlists, device library files, (since 1.7.0) the build data, (since 1.8.0) subsystem library files and (since 1.12.0) the as-built sheet, and (since 5.2.0) interfaces (`import-interfaces`) and connections between connectors (`import-connections`). The ampacity table loads with `config --ampacity-csv`. `harness-design-studio imports` lists what was imported and whether a source file has changed since.

Starting files for every import below are in the templates (`harness-design-studio templates FOLDER`): `interfaces.csv`, `approved-parts.csv`, `segment-lengths.csv`, `strip-lengths.csv`, `pin-contacts.csv`, `accessories.csv` (the last three are new in 1.7.0), `wheel-connectors.net`, `signal-map.csv` and `ampacity-DEMO-ONLY.csv`. They are written for the `first-steps` example (`harness-design-studio new DIR --template first-steps`), so you can try each one before using your own data. Walk-through: [`GETTING_STARTED.md`](GETTING_STARTED.md), parts 7 and 8.

## Interfaces (CSV or XLSX)
App only: **File > Import > Import interfaces…** (Ctrl+Shift+I), also reached from the project tree. It opens the import wizard that the other kinds use (file, columns with a live preview, conflicts, apply); **Paste table text instead…** on its first page opens the older dialog, which takes CSV text that you paste. On the command line (since 5.2.0): `harness-design-studio import-interfaces DIR FILE`. Add `--dry-run` to see the rows and change nothing. Add `--skip-bad-rows` to import the good rows and list the bad rows; without it, one bad row stops the import. Columns: id, type, from, to, redundancy (optional), and (since 5.3.0) the optional `Max current (A)` (also `Current`; `Max current (mA)` in milliamperes; a cell may name its unit, `2 A` or `500 mA`) and `Voltage (V)` (`28` or `28 V`), which give the interface the current and the voltage the ICD states, so Generate can choose the gauge of its wires (a value that is not a number above 0 refuses its row; a current read in mA is stored in A and listed as converted; these two columns are read by their headings only, never by their position); headers are matched by name (`from` is also read from `from device` (or `from unit`), `source` or `a`; `to` from `to device` (or `to unit`), `destination`, `target` or `b`; the type from `interface type`, `kind` or `protocol`). The devices must exist; `type` is an interface type's name or ID. Each row needs a free connector on both devices that can carry the type; a row that cannot be placed says why and nothing is applied.

## The import wizard (app)

File > Import offers seven kinds, all through the same wizard: interfaces, approved parts, segment lengths, the ampacity table (engineering values), the build data, a device pinout and a KiCad netlist. Since 5.2.0, the wizard also offers each importer of a trusted Python plug-in as a kind of its own. Each ends with one undo step. A file with more than 1,500 rows is read in the background with a progress line and Cancel, so a table of 20,000 rows does not freeze the window (D-156).

## File formats
CSV files may use commas, semicolons or tabs between columns (the header line decides), UTF-8 with or without a byte order mark. A number with a decimal comma must be in quotes when commas separate the columns (`"1,5"`), or the file must use semicolons; a row with more columns than the header is refused rather than cut off. At most 20,000 rows and 8 MB; XLSX files are read from the first visible sheet (not the one that was active when the file was saved), and the import names the sheet it read. In a CSV file a quote that is never closed, or that is followed by other text in the cell, is refused with the line number and nothing is imported. Only regular files are read (not pipes or devices). The CSV and TSV files that the tool writes itself (`bom.csv`, `box_pinouts.csv` ...) start with a line `# harness-design-studio VERSION model HASH`; every reader skips that line, and gives back the text that the tool marked with a leading apostrophe so that a spreadsheet would not run it as a formula (`'+28V` is read as `+28V`), so what the tool exports can be imported again. A file that is not the tool's own is read exactly as it is.

## Approved parts list (D-12)
The file can be `.csv`, `.tsv`, `.json` (a list of records) or `.xlsx`, and can be the export of a parts program such as InvenTree: the `IPN` column is read as the part ID (the `ID` of InvenTree is a database number), `Name` or `Description` as the description, `MPN` as the part number, and a category path such as `Connectors/D-Sub` as `connector`. A category path is read by its deepest step that is a harness category, so `Electronics/Connectors/Contacts` is a *contact*, not a connector (since 5.3.0). Nothing connects to a server (D-165). What the approval values mean is still yours to say.

`harness-design-studio import-parts DIR FILE --approved A --approved Yes --pending Review --rejected X [--category connector] [--dry-run]`

- Every row needs a category (a `category` column or `--category`); a row without one is refused ("Category '(empty)' is not one of ...").
- **A row that is not a harness part is left out, not refused** (since 5.3.0). A parts program exports everything: resistors, screws, circuit boards. A row whose category names none of the harness categories is left out, and the import lists these rows by category: `4 rows left out: not a harness category (Capacitors 1, Fasteners 1, PCBs 1, Resistors 1).` The import record keeps them as rows that were not read. A part that is already in your library keeps its category: a non-harness category for it is an error.
- **Approval values.** When the approval column holds values that you have not given a meaning, the import names each value once with the number of rows and the options to use: `The column Status has values that you have not given a meaning: Approved (3), Review (1), Rejected (1). Say what each means with --approved VALUE, --pending VALUE or --rejected VALUE …` (since 5.3.0). A file without an approval column imports its new parts as *pending* and says so; a column headed `Approval`, `Status` or `EPPL` is read as the approval.
- One row with an error stops the import, and nothing is changed. `--skip-bad-rows` imports the good rows and lists the others (since 5.3.0, as for `import-interfaces`).
- Columns are matched by header: part ID or part number, manufacturer, description, category, specification, approval status, pin count, mass (g), mass per metre (g/m), mating part, ratings (below), and (since 1.7.0) `Tool` or `Crimp tool` (the crimp tool of a part of the category *contact*) and (since 1.11) `Conductors` (a whole number from 1 to 64: how many conductors one metre of a *wire* part carries, 2 for a twisted pair; the bill of materials and the mass count the metres of the cable, not of every conductor). Since 3.0.0 (format 3): `Link` (also `URL`, `Web link`, `Part link`), the part's web page, which the harness plan shows. It must start with `https://` or `http://` and hold no space (at most 2000 characters); any other link, such as a `file:` URL or a path on a share, refuses its row (`Link: must be a web link …`). An empty cell leaves the link as it is. InvenTree's own export names the column `Link`. Since 5.0.0 (format 5): `Depth (mm)` (also `Depth`, `Connector depth`), the depth of a *connector* or *backshell* part in millimetres (above 0 and at most 1000; a decimal comma is read as a point): for a connector from its mating face back to where the wires leave, for a backshell what it adds behind the rear of the connector. It is taken off the wires at a cable connector measured to its face ([wire length](models/wire-length.md#a-face-end-and-the-depth-of-a-connector)). A depth on a part of another category refuses its row; an empty cell leaves the depth as it is.
- **Ratings.** A column headed with the name of a rating is read into the ratings of the part (`Part.ratings`, the values the rules read): `contact_current_a` (the key `config/derating.json` calls `contact_rating_key` is read as well), `rated_voltage_v`, `dielectric_withstand_v`, `max_temp_c`, `mating_cycles`, `shield_insulated` and `conductive_finish`. Spaces, brackets and case do not matter (`Contact current (A)` is `contact_current_a`; so is `ratings.contact_current_a`). A cell is a plain number; an empty cell leaves the rating as it is; a rating that is not a number refuses its row. A file without such a column imports exactly as before.
- **Units.** The mass columns are read in grams (per metre: grams per metre). `--mass-unit kg|lb|oz` says that they are in another unit; the import converts, shows each converted value (`Converted, row 2 (ZZ-1): 0.25 kg = 250 g`) and records them. Without the option the unit is assumed to be grams, and the import says so (`Unit: mass in g (assumed; --mass-unit says another).`).
- **Columns that are not read** are named in a warning (`warning: the column 'Notes' is not read; its values are not imported.`); before, the import left them out without a word.
- **You say what the approval values mean** with `--approved`, `--pending`, `--rejected` (repeat for several values). A value in none of the lists is an error for that row. The tool never decides that something is approved.
- Numbers are plain: digits with a point (`12.5`), or one decimal comma (`1,5`). `1e3`, `1_0`, `-0` and `1,234` (thousands or decimals?) are refused with a message to write them with a point. The pin count is a whole number from 1 to 1000.
- A part ID may appear once in the file; a second row with the same ID is an error row. Two columns that both look like the approval status are refused.
- A row that cannot be used says which field is wrong (for example `Description: String should have at most 200 characters`).
- New parts are added; existing parts are updated with the columns that are filled in. Imported parts are no longer marked as example data.
- Parts that are used but not approved stay design rule warnings until the list marks them approved.
- A program-specific format (for example an EPPL or DCL export) can be added as a column mapping once you can show an example file.

## Engineering values (D-11)
`harness-design-studio config DIR` is the hand-over checklist: which derating, grounding, test-limit and separation values are still missing, what depends on each, and which values that are set are invalid (for example a factor above 1, or an ampacity table in which a thinner wire carries more). Invalid values are also rule errors in the editor.

`harness-design-studio config DIR --ampacity-csv FILE` loads the current-by-gauge table from a two-column CSV (gauge, amperes; header optional; decimal commas accepted). It is validated before anything is written. The other values are edited in `config/*.json` (see CONFIG.md); set `"placeholder": false` in a file once it is reviewed.

Until the values exist, wire gauges stay "pending", the affected checks say "not checked", and a harness cannot be released while a wire has no gauge or length. To see the machinery work first, the templates contain **demo** values (`config-demo-values/`, `ampacity-DEMO-ONLY.csv`); they are not engineering data and the files stay marked as placeholders.

## Segment lengths from a CAD or spreadsheet (D-13)
`harness-design-studio import-lengths DIR FILE [--unit mm|cm|m|in|ft] [--dry-run]` with three columns read **by position**: harness ID, segment ID, length (the headings are not matched, unlike the other imports; default unit millimetres, decimal commas accepted). A length is a plain number from 0 to 10000 m; a bad row (a minus sign, text, too large) stops the whole import. Run `harness-design-studio generate DIR` afterwards so the wire lengths follow.

The import **echoes every value it converts**: the value as written, the unit it was read in and the metres that were stored, on the line of its row (`row 2: OK W001 / W001-L1: 850 mm = 0.85 m`). A bare `5.0` in a file without `--unit` is read as millimetres and shows as `5.0 mm = 0.005 m`; the line `Unit: length in mm (assumed; --unit says another).` says that the unit was assumed, and `Unit: length in in (given with --unit).` that it was given. A row that is dropped says why (`row 3: ERROR Harness 'W009' does not exist`), and a column beyond the third is named in a warning, because the columns are read by position.

## Device pinouts and KiCad netlists

Device pinouts from a spreadsheet: `harness-design-studio import-pinout DIR FILE --device D [--new-device NAME] [--default-part PART] [--part J1=PART] [--column FIELD=HEADING] [--replace] [--dry-run]`, or **File > Import > Import device pinout…**. One row is one pin. The headings are matched by name (Connector, Pin, Signal, Mode or Fixed, Contact size, Termination, Function, Direction, Part, Gender); a column the project cannot hold (remarks, a voltage) is named in a warning and left out. A *Direction* column (also `Dir`, `Pin direction`, `IO mode`) is read since 1.9.0: `in`, `out` or `bidirectional` (also Input, Output, I/O, inout); an empty cell, `n/a` or `passive` leaves the direction unset; any other word (Power, Ground ...) stopped the whole import with the row named before 3.0.0, because a direction is never guessed; since 3.0.0 the users' words set the role, and any other word sets nothing and is recorded (below). A new connector needs a library part. A bad row stops the whole import. Every column that is not read is named in a warning. `harness-design-studio export-pinout DIR --device U` writes the pinout of a device in the same shape, and its CSV and XLSX can be read back (the comment line and the About sheet of the tool's own files are skipped). User manual: [define a device](user-manual/define-a-device.md). The heading *Cable contact* (or *Contact part*) names the contact part of the cable side of a pin (since 1.7.0).

**The users' words of the harness plan (since 3.0.0, decision D-242).** The `CON_…` sheets of the harness plan's template ([the design of 3.0.0](ait/DESIGN_3.0_HARNESS_PLAN.md#43-level-sgnd-and-the-direction-words)) have the headings *Pinout*, *Function*, *Direction*, *Level* and *Description*, and the import reads them:

| Heading | Read as |
| --- | --- |
| *Pinout* | the pin, with `--column pin=Pinout` (the heading is not taken as a pin by itself) |
| *Function* | the signal, when the sheet has no *Signal* column (as before) |
| *Description* | the function of the pin (it was a heading the import named and left out); at most 200 characters, a longer one refuses its row |
| *Level* (also *Signal level*, *Pin level*) | the level of the pin (`RS422-3V3`, `TTL-5V`, `18V`), free text; an empty cell leaves it empty |
| *Direction* | the users' words below |
| *Source* (also *ICD*), *Source version* (also *ICD version*), *Source link* (also *ICD link*) | where the pinout of the connector comes from: the interface control document, its version and a web link to it (`https://` or `http://` only). The rows of one connector give one value: an empty cell does not count, two different values refuse the second row. A column whose cells are all empty clears the value; a sheet without the column leaves it |

The Direction words: `PWR`, `PWR-RET`, `GND`, `SGND`, `SHIELD` and `SPARE` set the **role** of the pin (power, return, ground, signal ground, shield, spare) and leave its direction as it is; `IN`, `OUT` and `IN/OUT` (and the words above, such as `bidirectional`) set the **direction** and leave its role as it is. Case does not matter. Any other word, such as the template's `TEST`, sets neither: the row is imported, a warning names the row and the word, and the import record lists it under the converted values (`Converted, row 8 (DEV1-J01 pin 7): TEST Direction word = not set`). Before 3.0.0 such a word stopped the whole import.

**The rows of the pins on the face (since 4.0.0, format 4, decision D-251).** An optional *Pin row* column (also *Row* or *Contact row*) gives the row of each pin on the face of its connector: a whole number from 1 (row 1 is the top of the face, or the outer ring), the pins of a row in the order of the lines; an empty cell leaves the pin in no row, and any other value (`x`, `0`, `1.5`) refuses its row, so nothing is imported. For each connector of the sheet the import compares the rows with the ones the connector has now (its own, else its part's), row by row as sets of pins: when they are equal nothing changes, so a file read back is no change; when they differ, or the connector has none, they become the connector's **own rows**, keeping the ring mark of the rows it had. The import record lists such connectors under *Row layouts set* and, when the part has no rows, notes that the rows are stored on that connector only and how to use them for every connector of the part (*Use for every connector of this part* in the Devices tab, or `harness-design-studio pin-rows DIR --connector J1 --to-part`). Rows that leave a gap (1 and 3, no 2) are closed up and noted. A sheet without the column leaves every row layout as it is. `harness-design-studio pin-rows DIR --part ID` or `--connector ID` shows the rows and where they come from, and sets them in the short form (`--set "1–11 / 12–21"`) or by row lengths (`--lengths 11,10`).

**The current of a pin (since 5.0.0, format 5, design of 5.0.0 section 5.5).** A *Current* column (also *Current (A)*, *Pin current*, *Max current*; *Current (mA)* is in milliamperes) gives the current through the contact of each pin, from the ICD: a number, or a number followed by `A` or `mA` (`2`, `2 A`, `500 mA`), above 0 and at most 1000 A. An empty cell states no current; anything else (`2,5`, `two`, `0`) refuses its row, so nothing is imported. Each value read in milliamperes is listed under the converted values and kept in the import record (`Converted, row 2 (PCDU1-J01 pin 1): 1500 mA = 1.5 A`). Before 5.0.0 a *Current* column was named in a warning and left out; a sheet read again by 5.0.0 now writes the currents, and the preview shows them. `export-pinout` writes the column *Current (A)* while a pin of the device has a current, so the file reads back as no change.

`export-pinout` writes the columns *Level*, *Source*, *Source version* and *Source link* while a pin or a connector of the device has a value for them (each row carries the source of its connector), and `import-pinout` reads them back. It does not write the role of a pin: a pin whose role came from a Direction word keeps it when the file is read back, because its Direction cell is empty or a direction word.

**Ports in a pinout (since 2.1.0, decision D-237).** A connector can carry several interfaces of one type, one per port ([the design of 2.1.0](ait/DESIGN_2.1_PORTS.md)). A port is part of the signal name: `RS422_2_TX+` is the signal TX+ of the port RS422_2. An optional *Port* column (also *Port name*, *Port ID*, or `--column port=HEADING`) names the port of each pin, and the import writes it into the signal: port `RS422_2` and signal `TX+` give `RS422_2_TX+`. A row with an empty port keeps its signal as it is. Which interface type a port belongs to is read from the signal, against the types the connector can carry: the types it names (*Carries*), or every interface type of the project when it names none. The rule per row:

- The signal is a signal of one of these types (`TX+`): the pin gets `PORT_SIGNAL`. The port name must read back as that port for each such type, else the row is refused (`RX+` cannot be a port of RS-422: `RX+_TX+` reads as two signals).
- The signal already names this port (`RS422_2_TX+`, or `TX+.RS422_2`): it is kept as it is.
- The signal names another port (`RS422_1_TX+` with the port `RS422_2`): the row is refused.
- The signal is no signal of these types in any form (`HEATER`): it is imported as it is, as before 2.1.0, with a warning. The port is not added to a name the tool cannot read.

A row with a port and no signal is refused, and so is a composed name longer than 200 characters. A refused row stops the whole import, as any other bad row. Only fixed pins form ports, so give the pins the mode `fixed`; a warning names pins that name a port but are not fixed. The preview lists the ports of each connector, and `--json` has them under `ports` (per connector and type: each port with its pins, whether it can be used, the missing and doubled signals, and the notes):

```
GYRO1-J01: Ethernet or RS-422 ports: RS422_1 (pins 1-4), RS422_2 (5-8), RS422_3 (9-12)
```

Ethernet and RS-422 have the same signal names, so a connector that carries no type lists both; give the connector *Carries* to see one. An incomplete port (no `RX-`), a port with two pins for one signal and a pin that reads in two ways (`TX+_RX-`) are warnings: Generate does not use them. A file for a connector with three RS-422 ports:

```
Connector,Pin,Port,Signal,Mode
J1,1,RS422_1,TX+,fixed
J1,2,RS422_1,TX-,fixed
J1,3,RS422_1,RX+,fixed
J1,4,RS422_1,RX-,fixed
J1,5,RS422_2,TX+,fixed
J1,6,RS422_2,TX-,fixed
J1,7,RS422_2,RX+,fixed
J1,8,RS422_2,RX-,fixed
J1,9,RS422_3,TX+,fixed
J1,10,RS422_3,TX-,fixed
J1,11,RS422_3,RX+,fixed
J1,12,RS422_3,RX-,fixed
```

`export-pinout` writes the composed names (`RS422_2_TX+`) and no Port column, and `import-pinout` reads them back as they are. It writes no Mode column either, so the pins are imported as not fixed, and no ports form until you set them fixed (Mode *fixed*). The list of signals that match no interface type reads port names too: `RS422_2_TX+` is the RS-422 signal TX+ and is not listed. Before 2.1.0 a column headed *Port* was not read; now it is.

**The project's signal map (since 4.4.0, design of 4.4.0 part C).** A team that calls a signal by its own word (`TXP` for the `TX+` of RS-422) keeps a table of its words in the project: `harness-design-studio config DIR --signal-map FILE` takes a CSV of two columns (the team's name, the signal name of an interface type; an optional heading row) or a JSON object, the form `import-netlist --signal-map FILE` reads, and the template `signal-map.csv` is such a file ([`CONFIG.md`](CONFIG.md)). A project has no map until it takes one, and then `import-pinout` and `import-netlist` write the type's name for the team's name: the whole name (`TXP` becomes `TX+`), and a name inside a port, read by the rule of ports (`TTC1_TXP` becomes `TTC1_TX+`, `TXP.TTC2` becomes `TX+.TTC2`; the port and the separator are kept). `import-pinout` maps the *Signal* (or *Function*) cell before it writes the *Port* column in: the signal `RXP` with the port `TTC1` gives `TTC1_RX+`. A name that reads in two ways (`TXP_RXN`) is not renamed, and a warning says so. Each import lists what it renamed after its rows, and keeps each rename in its record (below), so `imports` and the record say later what a pin was called in the file:

```
Renamed by the project's signal map (config/naming.json signal_map): 4 signal(s)
  TTC1_TXP -> TTC1_TX+: RW1-J02 pin 1
  TTC1_TXN -> TTC1_TX-: RW1-J02 pin 2
  TTC1_RXP -> TTC1_RX+: RW1-J02 pin 3
  TTC1_RXN -> TTC1_RX-: RW1-J02 pin 4
warning: TXP_RXN on OBC1-J01 pin 9 can be read as TXP or RXN of the signal map, so it is not renamed.
```

`--json` of both commands has the same list as `renamed_signals` (`connector`, `pin`, `read`, `stored`; empty without a map). The import wizard's check page shows the same lines, and its preview the names as they are stored. `import-netlist --signal-map` keeps its meaning: whole names only, and a name it holds wins over the project's map. A row whose mapped name is longer than a signal name can be (200 characters) is refused, as a row with a long net name is. A file `export-pinout` wrote holds the type's names already, so it is read back unchanged. Only these two imports read the map: Generate, the rules, the verifier and the pairing of a connection read the names the import stored, and the library imports (`import-devices`, `import-subsystem`, `add-device`, `update-device`) take a device as its library holds it (map the names when you import the pinout, before you save the device to a library). Without a map every import says and stores what it did in 4.3.0.

KiCad: it is used for the electronics inside each device, so it is where each device connector's pinout comes from. It has no harness segment lengths; those come from a plain table as above. The connector pinouts are read from a KiCad netlist with `harness-design-studio import-netlist` (see `docs/KICAD.md`). The import record keeps what the netlist says that the pins have no field for: the KiCad **pin type** of every imported pin (`OBC1-J01.3` is `power_in`) and the name of the **schematic** the netlist was made from (the file name only; KiCad writes a path, which is not kept). The component value and the footprint are named as not imported. With `--pin-direction` the pin types `input`, `output` and `bidirectional` also fill the direction (`in`, `out`, `bidir`) of a pin that has none; the other types (`passive`, `power_in` ...) say nothing about a direction and set nothing.

### Reading an ICD

The tool has no importer of a team's own ICD format, and none of the README file that comes with an ICD (design of 4.4.0, part D, owner question N8). No example ICD has been given, and a format of the tool's own making would be one that no team uses. What works today:

- **A pinout table is the generic form.** `import-pinout` reads one row per pin with the columns above (connector, pin, signal or function, mode, port, direction, level, contact size, termination, the source and version of the ICD, its link, the pin row), from CSV or XLSX, with `--column FIELD=HEADING` for other headings. An ICD that is, or contains, such a table imports as it is. The `CON_…` sheets of the harness plan are read in their own words since 3.0.0.
- **The team's names** come through the project's signal map (above): `TTC1_TXP` in the ICD becomes `TTC1_TX+` in the project.
- **The README is not read.** Its facts go into the table's columns: the direction, the level, the name and version of the ICD.

An importer of a team's format waits for an example of it with its README, with made-up device and company names (`TTC1`, `Example Ltd`): which file types the ICDs are, which headings and words they use, and what the README holds beyond the table.

## Build data: strip lengths, contacts, accessories, crimp tools (1.7.0)
`harness-design-studio import-build-data DIR FILE [--dry-run]` reads a `.csv`, `.tsv`, `.json` or `.xlsx` table (the same readers as the other imports, first visible sheet). The kind is told by the column headings, in any case; other columns are ignored:

| Kind | Headings | What it sets |
| --- | --- | --- |
| Strip lengths | `Wire`, `Strip A (mm)`, `Strip B (mm)`; `Harness` optional while the wire ID is unique | the strip length at the From and the To end of a wire (0 to 100,000 mm) |
| Pin contacts | `Harness`, `Connector`, `Pin`, `Contact`; `Tool` optional | the contact part (category *contact*) of a pin of a cable connector of a harness made by hand; `Tool` sets the crimp tool of that contact part. A pin of a harness made by Generate is refused: its contact comes from the pin of the device |
| Accessories | `Harness`, `Kind`, `Part`, `Target`, `Position`, `Length (mm)`, `Quantity`, `Note`; `ID` optional | an accessory of a harness; `Kind` is sleeving, heat_shrink, label, backshell or other; `Target` is a connector or a wire of the harness, empty means the harness; without an `ID` the rows are numbered `ACC-001`, ... |
| Part tools | `Part`, `Tool` | the crimp tool of a part |
| Shield ends (5.0.0) | `Shield group`, `End` (`A` or `B`), `Pin` and/or `Backshell`; `Harness` optional while the group ID is unique | where a shield end lands: the pin of the cable connector at that end a pigtail lands on, the backshell (an accessory of kind backshell on that connector), or both; also on a group Generate made, which keeps it; refused for a released harness, a twisted pair, a floating end, a pin on a 360 degree backshell, a pin the connector lacks and a backshell not on it; an empty cell keeps what the place had |
| Cable ends (5.0.0) | `Connector`, `Lengths to`; `Harness` optional while the connector ID is unique | where the segments that end at a cable connector are measured to: `face`, `rear`, or `project` (back to the setting `model.length_reference`); only a cable connector, refused in a released harness |

The strip lengths and the accessory lengths are read as millimetres, as the headings say; `--unit cm|m|in|ft` says that a file has them in another unit (they are stored in millimetres), and a heading that names another unit than `--unit` (for example `Strip A (mm)` with `--unit in`) is named in a warning. A decimal comma is read as a decimal point (`"1,5"` is 1.5 mm; the importer cannot tell 1,234 from 1.234) and the import lists each such cell (`Converted, row 2: 1,5 mm = 1.5 mm`). It prints one line per row and `N added, N changed, N unchanged, N refused.` One refused row means exit code 1 and nothing is changed; `--dry-run` writes nothing. An empty cell leaves a value as it is (it never clears one), and the same file imported twice changes nothing. A table whose headings fit no kind is refused with exit code 2. In the app, use the kind *Build data* of the import wizard (since 5.2.0). User manual: [enter the build data](user-manual/enter-the-build-data.md).

## Connections between connectors (5.2.0)

`harness-design-studio import-connections DIR FILE` reads a table of connections, one row for each pair of pins: `from_connector`, `from_pin`, `to_connector`, `to_pin` and, optional, `connection` (the name of the connection). The file is CSV, TSV, JSON or XLSX. The tool adds each connection as the window *Link connectors* does. Add `--create-harness` to also make a harness for each new connection. Add `--splice-part PART` to give a part to the splices that the tool makes where one pin goes to two pins. Add `--dry-run` to see the result and change nothing. User manual: [connect two connectors](user-manual/connect-two-connectors.md).

## As-built records (S9)

`harness-design-studio import-asbuilt DIR FILE [--dry-run]` reads the sheet that `export-asbuilt` writes (or any table with the same headings; `.csv`, `.tsv`, `.json` or `.xlsx`) and keeps its records in `asbuilt/records.json`. Columns are found by their headings; the unit of a number column is the one in its heading and every converted value is listed; an empty cell never clears a value; a row the design cannot take is refused and then nothing is changed. The import is recorded in `imports/records.json` as kind `asbuilt`. [Record what was built](user-manual/record-what-was-built.md) has the columns, the units and an example.

## Devices from a device library file (1.4.0)
`harness-design-studio export-devices DIR FILE --device D [--device E ...]` saves devices with their connectors, pinouts, parts and interface types to a JSON file that lives outside any project (a file that exists is added to). `harness-design-studio import-devices DIR FILE [--device D] [--list] [--dry-run]` adds them to another project; a device never replaces one of the project (a taken ID becomes `GYRO1-2`). In the app: **Save to library…** and **Add from library…** on the Devices tab. This is not a kind of the import wizard. The file is described in [`FILE_FORMAT.md`](FILE_FORMAT.md#device-library-file-140-not-part-of-a-project); steps: [define a device](user-manual/define-a-device.md).

A subsystem library file (since 1.8.0: devices with their connectors and the connections between them) is written with `harness-design-studio export-subsystem DIR FILE --device D [--device E ...] --name NAME [--replace]` and added with `harness-design-studio import-subsystem DIR FILE [--show] [--dry-run]`, all or nothing and as one undo step. In the app: the library window (**File > Library…**). The file is described in [`FILE_FORMAT.md`](FILE_FORMAT.md#subsystem-library-file-m4-not-part-of-a-project).

## Devices from a device library folder (2.2.0)
A device library is a folder of `NAME.device.json` files, one device each, usually a Git repository of its own ([design](ait/DESIGN_2.2_DEVICE_LIBRARY.md), decision D-240; steps: [use the library](user-manual/use-the-library.md#5-set-up-a-device-library-as-a-git-repository)). A project names its libraries in `device-libraries.json` at its root (relative paths; outside the project format and outside undo). Every command below also takes `--library FOLDER` (repeatable), which replaces that list for the run; the command line never reads the editor's library folder.

- **List:** `harness-design-studio libraries DIR [--add FOLDER] [--remove FOLDER] [--devices]` lists the libraries with their names, their number of devices and their Git commit and branch (read from the `.git` folder; `git` is never run). `--add` and `--remove` write `device-libraries.json`; `--devices` lists every device with its state (*not in project*, *up to date*, *library changed*, *changed here*, *same ID, not from the library*, *source not found*, *in more than one library*).
- **Add:** `harness-design-studio add-device DIR NAME… [--count N] [--as ID] [--dry-run]` adds a device with its connectors, the parts and interface types the project lacks, and the import record of its file, as one undo step. A taken ID is refused with the choices (exit code 1): `--count` for copies of a device that follows the library, `--as ID` for a copy that does not, or `update-device DIR ID --apply --adopt`.
- **Update:** `harness-design-studio update-device DIR [NAME…|--all] [--apply] [--check] [--adopt]` shows one row per field that the library changes and what the change touches, and changes nothing. With `--apply` it takes the library's version, all or nothing per device and its copies, keeps the project's own fields (name, subsystem, zone, side, place; on each pin the interface, the lock and an allocated signal), and replaces the record. A change that a released harness locks is refused, and the message names the harness.
- **Check:** `update-device DIR --check` ends with exit code 1 while a device that follows a library differs from it; `imports DIR --check` ends with 1 while a library file differs from its record (below).
- **Save:** `harness-design-studio save-device DIR DEVICE [--library FOLDER] [--replace]` writes a device into the file of the library that holds it, else into `<ID>.device.json`, and records the written file, so the device follows the library at once. The program never commits.

**The record.** A device added or saved this way gets the import record `devices:<file name>` (kind `devices`, `source_name` the file name, `sha256` of the file, `rows_read` the devices in the file). `source_path` is written only for a library inside the project folder. Its `notes` are fixed-form lines, which the program writes and never reads back: `Library: <name>`, `Library file: <path in the library>`, then `Library commit: <commit> (branch <branch>)` (or `(detached)`, `Library commit: none yet`, `Library commit: not readable`) or `Library: not a Git repository`, and `Library file: not committed` (or `not readable`) when the file differs from the one of the commit. The record **links** the device: a project device follows the library device `D` when the project has the record of the file that holds `D` in one of its libraries, and the device's ID is `D` or a copy of it (`D-R`, `D-3`). The form of the record: [`FILE_FORMAT.md`](FILE_FORMAT.md#import-record-optional-schema-version-stays-1).

**How it differs from `import-devices`.** `import-devices DIR FILE` (above) is unchanged: it reads one file you name, not the project's libraries, gives a taken ID the next free one (`GYRO1-2`) without asking, and writes the same kind of record. A device it adds under its own ID with a file of a project library follows that library like one added by `add-device`; a device it renames does not. Use `add-device` and `update-device` for devices that should hear about changes.

## What an import records

Every import that is applied keeps a record of the file it read in `imports/records.json` of the project (a project that never imported has no such file). The record is the answer to "where did this data come from, and what did the tool do to it?":

```
{
  "imports": [
    {
      "columns_read": [{"column": "harness", "field": "harness"}, {"column": "segment", "field": "segment"}, {"column": "length", "field": "length"}],
      "converted_count": 2,
      "dropped_count": 0,
      "id": "lengths:segment-lengths.csv",
      "kind": "lengths",
      "rows_converted": [
        {"field": "length", "item": "W001 / W001-L1", "read": "850", "row": 2, "stored": "0.85 m", "unit": "mm"},
        {"field": "length", "item": "W002 / W002-L1", "read": "900", "row": 3, "stored": "0.9 m", "unit": "mm"}
      ],
      "rows_read": 2,
      "sha256": "117043908312d3e7ba3fa0ca5ab598d6ba831d6a63e0990df7bcf9c5eb514648",
      "source_name": "segment-lengths.csv",
      "source_path": "data/segment-lengths.csv",
      "tool_version": "5.2.0",
      "unit": "mm"
    }
  ]
}
```

| Field | Holds |
| --- | --- |
| `id`, `kind` | `<kind>:<file name>`; the kinds are `parts`, `interfaces`, `lengths`, `strip-lengths`, `pin-contacts`, `accessories`, `part-tools`, `pinout`, `netlist`, `ampacity`, `devices`, `subsystem`, `asbuilt`, and since 5.0.0 `cable-ends` and `shield-ends` (a 4.x tool sets aside a record of these two). Importing the same file again replaces its record; the same file name under another kind is another record |
| `source_name`, `source_path` | The file name. The path only when the file lies inside the project folder, relative to it (`data/segment-lengths.csv`); never an absolute path. `sheet` names the sheet of a workbook |
| `sha256` | The SHA-256 of the file's bytes |
| `rows_read` | Data rows of a table (the connectors of a netlist, the devices of a library file) |
| `columns_read`, `columns_ignored` | The column headings that were read, each with the field it was read as, and the headings that were left out |
| `dropped_count`, `rows_dropped` | Rows that were not imported, each with its row number (the heading row is row 1) and the reason |
| `converted_count`, `rows_converted` | Values that were converted: the cell as written, the unit it was read in, the value stored with its unit. A rename of the project's signal map (4.4.0) is one too: field `signal`, the name read, the unit `signal map`, the name stored and the pin (`OBC1-J01 pin 1`) |
| `unit`, `unit_given` | The unit the values were read in, and whether the person gave it (`true`) or the tool assumed it (left out) |
| `tool_version` | The version of the tool that imported |
| `notes`, `pin_types` | Other things read from the source: the schematic a KiCad netlist was made from, the pin type of each imported pin |

At most 200 rows are listed in `rows_dropped` and `rows_converted`; the counts are always the whole number. The file holds **no time and no operator** (the tool never reads a clock or a user name into project data, so the same import always gives the same bytes). The record is **not part of the design**: it is not in the model hash, not in any output file, and a project with and without it gives the same files. It is part of the project, so it is saved and loaded with it, written to the autosave journal, and one undo step takes the import and its record back together. The JSON schema of the file is exported by `harness-design-studio schema` (`import-records.schema.json`). The wizard shows the same facts on its pages: the columns that are not read and an assumed unit on the check page, and a line on the last page that the record is kept.

**As data.** With `--json` every import command prints one JSON document (see `docs/CLI.md`); its last key, `import`, holds this same record (kind, file name, SHA-256, rows read, columns read and left out, rows dropped, values converted, unit) and `record_written`, which is `true` when this run wrote the record (never in a dry run). `imports --json` lists the records with `status` and `current_sha256`. No time, user name or absolute path is in either.

**Has the source changed?** `harness-design-studio imports DIR` compares the SHA-256 of every source it can reach now with the recorded one: a source inside the project folder is found by its recorded path, the file of a device added from a device library in the project's libraries (those of `device-libraries.json`, or of `--library FOLDER`), any other by a file you name with `--source FILE` (matched by file name). The status is `unchanged`, `source changed`, `source not found` or `not checked (no path)`; `--check` ends with exit code 1 when a source has changed, so a build can stop on it, and `--json` prints the records and their status. In the app the first page of the import wizard lists the earlier imports and marks a source that changed with the words *source changed*, and the Next step page says it once in a quiet line; neither appears while the project has no record. To take the new content, import the file again; for a device library file, `update-device DIR` shows what changed and `--apply` takes it (the output of `imports` says so).

## Which export is read by which importer

What the tool writes can be read again where the importers know the shape. The files of `export-data` ([export the data](user-manual/export-the-data.md)) have no comment line.

| Written by | File | Read by |
| --- | --- | --- |
| `export-data DIR --out FOLDER` | `segment_lengths.csv` (or `.json`): harness, segment, length in metres, the nodes of the segment | `import-lengths DIR FILE --unit m` (the first three columns, by position; only segments that have a length are listed, because a row without one stops the import) |
| `export-data` | `parts.csv`: part, category, manufacturer, part number, description, specification, approval, pin count, mass, mass per metre, mates with, tool, conductors | `import-parts DIR FILE --approved approved --pending pending --rejected not_approved` (the `Ratings` and `Example data` columns are not read) |
| `export-pinout DIR --device D` | CSV or XLSX of the pins of a device, with Level, Current (A) and the source columns while used | `import-pinout` (the comment line and the About sheet are skipped) |
| `export-devices`, `export-subsystem` | a library file | `import-devices`, `import-subsystem` |
| `export-data` | the other tables (`wire_sizing`, `rule_results`, `bom`, `findings`, ...) | none: they are results, not inputs |

The CSV files of `export` (the wire list, the pinouts, the bill of materials ...) start with the line `# harness-design-studio VERSION model HASH`. Every importer skips that line, so an output file can be read back as it is, for example `system/bom.csv` by `import-parts` and a file of segment lengths with the line by `import-lengths`. The files of `export-data` have no such line. `provenance.json` of `export-data` lists the files the project imported (the record of each: kind, file name, SHA-256, rows read and dropped, values converted).

## Where the library data come from

`harness-design-studio import-parts` records the file name and its SHA-256 as the library's **source**. Say more with `--library-source`, `--library-version`, `--library-name` and `--library-date YYYY-MM-DD` (the date of the data, which you enter; the tool does not read the clock). The date is written exactly `YYYY-MM-DD`; any other field that is empty, too long or has control characters is named in the message. `harness-design-studio library DIR` shows what is recorded and `harness-design-studio library DIR --library-source "..." --library-date 2026-09-30` sets it without an import. The editor shows the same line under the part picker and every export carries it in `system/provenance.json`.

Next: [import data (user manual)](user-manual/import-data.md), [`KICAD.md`](KICAD.md).

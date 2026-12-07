# Pin rows of a connector

This page is for the person who enters where the pins of a connector are on its face: the rows of the insert. An example is a 21-pin Micro-D with the row 1 to 11 and, below it, the row 12 to 21. The page tells you where the tool keeps the rows. It tells you how to enter them in the editor, on the command line and from a pinout sheet. It also tells you what the checks and the rule of power and return pins then say, and what the written files show.

**Example** (practice project): `harness-design-studio new practice --template full-connectors` makes a finished example: the rows 1 to 5 over 6 to 9 on the parts `EX-MICROD-9-F` and `EX-MICROD-9-M`, so each of the six device connectors reads its rows from its part; `pin-rows practice --connector OBC1-J01` shows them, and `system/box_pinouts.csv` gives *Pin row* 1 or 2 on each of the 54 pins.

> **New in 4.0.0** (format 4, decision D-251, [`DESIGN_4.0_ROW_LAYOUT.md`](../ait/DESIGN_4.0_ROW_LAYOUT.md)). Upgrade a project of 3.x one time first ([upgrade a project](upgrade-a-project.md#8-from-format-3-to-format-4-400)). [`OUTPUTS.md`](../OUTPUTS.md#a-row-layout) tells what each written file holds for the rows. [`FILE_FORMAT.md`](../FILE_FORMAT.md#format-4-the-row-layout-of-a-connector-400) gives the keys of the files.

## Contents

- [What a row layout is](#what-a-row-layout-is)
- [Where the rows are kept](#where-the-rows-are-kept)
- [Before you start](#before-you-start)
- [1. Enter the rows in the editor](#1-enter-the-rows-in-the-editor)
- [2. Enter the rows on the command line](#2-enter-the-rows-on-the-command-line)
- [3. Bring the rows in from a pinout sheet](#3-bring-the-rows-in-from-a-pinout-sheet)
- [What the checks say](#what-the-checks-say)
- [Power and return pins on the face](#power-and-return-pins-on-the-face)
- [What the written files show](#what-the-written-files-show)
- [Older versions of the tool](#older-versions-of-the-tool)
- [What is not in 4.0.0](#what-is-not-in-400)
- [Common mistakes](#common-mistakes)

## What a row layout is

- The contacts of a connector have a fixed pattern in its insert. The datasheet and the interface control document (ICD) of a device show this pattern as a face view. A **row layout** is this pattern as data: the rows in sequence from the top of the face, and in each row the pin names in sequence along the row.
- A row is a **list of pin names**, not a range. For example, a header with odd and even numbers has the rows `1 3 5 7 9 / 2 4 6 8 10`. Pins with names such as `A1` keep their names.
- **Rings.** A circular insert has rings, not rows. The mark *rings* tells the tool that each row is a ring. The rings start at the outer ring and go inwards. The pins of a ring are in sequence around the ring, so the last pin of a ring is next to its first pin.
- **The short form.** The editor and the command line show and accept a layout as one line:
  - `/` between two rows;
  - spaces or commas between the pins of a row;
  - `1–11` (an en dash) or `1:11` for a run of numbered pins. A run can also count down (`5–1`);
  - `(rings)` at the end for the rings of a circular insert.

  `-` and `..` are part of a pin name, not a run: `1-11` is one pin.
- The tool supplies **no layout**. The starter parts have none. The rows on this page are examples of the form, not data from a datasheet. Enter the rows of your parts from their datasheets.

## Where the rows are kept

- **On a connector part.** All connectors of that part share the rows. For example, eleven identical Micro-D 9 connectors of a power unit have one face, which you enter one time. The rows of the part go with it into a device file and a subsystem file.
- **On a device connector, as its own rows.** Use this when the connector is different from its part. For example, the part is generic and the inserts are different. Or the pins have names that are not the numbers of the part. Or the rows come from the ICD of one device.
- **A connector of a harness** has no rows of its own. It takes the rows of its part. If its part has none, it takes the rows of the device connector that it plugs into. Pins mate by name, so the rows of the device connector are the rows of the plug, seen from the mating face.

Thus a device connector uses its own rows. If it has none, it uses the rows of its part. If the part has none, it has no rows.

- If a name in the rows is not a pin of the connector, the tool leaves it out for this connector. `check` tells you so.
- If a pin is in no row, the tool lists it after the rows, with no row.
- The rows are design data, as the pins are. A change of the rows is one undo step and goes into the change journal. It makes the outputs out of date until you generate and export again. A release does not lock the rows.

## Before you start

- The project is in format 4 (4.0.0) or later. To upgrade a project of 3.x one time, use `migrate` or the question of the editor ([upgrade a project](upgrade-a-project.md#8-from-format-3-to-format-4-400)).
- The examples use the practice project `wheel-link` (`harness-design-studio new wheel-link --template first-steps`), generated. Its connector `RW1-J02` has the part `EX-MICROD-21-F`. `PCDU1-J01`, `OBC1-J02` and `RW1-J01` have the part `EX-MICROD-9-F`. `OBC1-J03` has the part `EX-MICROD-15-F`.

## 1. Enter the rows in the editor

The app steps come from the code of the program. Nobody did them on a real display. The pictures `docs/ux/qt/29-devices-pin-rows.png` and `30-pin-rows-dialog.png` were made offscreen.

1. Open the **Devices** tab (Ctrl+6). Select the device and the connector. The line above the pin table tells where the rows come from, for example *Rows: 1–11 / 12–21, from part EX-MICROD-21-F*, or *own rows*, or *none*. If the pane is narrow, the text is cut. Its tooltip shows all of it.
2. Press **Edit rows…**. The window **Pin rows of RW1-J02** opens.
3. Type one row on each line: `1–11` on the first line, `12–21` on the second line. If the rows are numbered one after the other, use **Row lengths**: type `11, 10` and press **Fill**.
4. For a circular insert, select **Rings of a circular insert**.
5. If a line below the fields shows an error, correct the rows. **Set rows** stays off until you correct them. Examples:
   - *The rows cannot be stored on OBC1-J02: the row layout names pin 10; OBC1-J02 has no pin 10.*
   - *pin 7 is in row 1 and in row 2.*
6. Press one of these buttons:
   - **Set rows** keeps the rows as the own rows of the connector.
   - **Use for every connector of this part** moves the rows to the part. It also clears the same own rows of the other connectors of the part.
   - **Back to the part's rows** clears the own rows of the connector. The connector then takes the rows of its part again.
   - **Clear** empties the box. **Set rows** then removes the rows.

When a connector has rows, the pin table has a column **Pin row** next to **Pin**. It shows the row of each pin. It is empty for a pin in no row.

To enter the rows of a **part**, use the **Inspector** of the part (**Pin rows** and **Edit rows…**). The same window opens. It names the connectors of the part that do not have a pin of the rows. The Inspector of a **connector of a harness** shows the rows that it takes and where they come from. These rows are read-only.

Each change is one undo step. The journal records it when you save.

## 2. Enter the rows on the command line

`harness-design-studio pin-rows DIR --part ID` or `--connector ID` shows the rows and where they come from. To change them, add one of these options:

- `--set` with the short form;
- `--lengths` with the row lengths;
- `--clear` to remove the rows of a part or the own rows of a connector.

Give the rows to the part:

```
harness-design-studio pin-rows wheel-link --part EX-MICROD-21-F --lengths 11,10
```

```
Saved.
Pin rows of part EX-MICROD-21-F: 1–11 / 12–21
  Row 1: 1–11
  Row 2: 12–21
```

The plug of the harness `W001` on `RW1-J02` takes them. They are read-only there:

```
harness-design-studio pin-rows wheel-link --connector W001-P2
```

```
Pin rows of W001-P2: 1–11 / 12–21 (from RW1-J02, the device connector it plugs into)
  Row 1: 1–11
  Row 2: 12–21
  A connector of a harness has no rows of its own: set them on its part or on the device connector it plugs into.
```

Give rows to a part, then own rows to one device connector of that part:

```
harness-design-studio pin-rows wheel-link --part EX-MICROD-9-F --set "1–5 / 6–9"
```

```
Saved.
Pin rows of part EX-MICROD-9-F: 1–5 / 6–9
  Row 1: 1–5
  Row 2: 6–9
```

```
harness-design-studio pin-rows wheel-link --connector OBC1-J02 --set "1 2 / 3"
```

```
Saved.
Pin rows of OBC1-J02: 1 2 / 3 (own rows)
  Row 1: 1 2
  Row 2: 3
  In no row: 4–9 (listed after the rows)
```

Go back to the rows of the part:

```
harness-design-studio pin-rows wheel-link --connector OBC1-J02 --clear
```

```
Saved.
Pin rows of OBC1-J02: 1–5 / 6–9 (from part EX-MICROD-9-F)
  Row 1: 1–5
  Row 2: 6–9
```

More options:

- `--rings` and `--no-rings` set or clear the ring mark of the rows, for example `Pin rows of OBC1-J02: 1–5 (rings) (own rows)`.
- `--to-part` (with `--connector`) moves the own rows of a device connector to its part. It clears the same own rows of the other connectors of the part. If the part has other rows, the command refuses.
- `--json` prints `ok`, `changed`, `object`, `kind`, `rows`, `rings`, `source` (`own`, `part`, `mated` or `none`), `source_id` and `text` ([`CLI.md`](../CLI.md#harness-design-studio-pin-rows)).

If the rows have an error, the command gives the reason and exit code 2, and saves nothing:

```
error: The rows cannot be stored on EX-MICROD-9-F: the row layout names 10 pins; the part has 9.
```

A read-only project refuses the change. In a script, use `row_layout_of`, `set_row_layout` and `clear_row_layout` of `harness_design_studio.api` ([script the tool](script-the-tool.md)).

## 3. Bring the rows in from a pinout sheet

`import-pinout` reads an optional column **Pin row** (also *Row* or *Contact row*).

- Each cell holds a whole number from 1: the row of the pin on that line.
- The pins of a row are in the sequence of the lines.
- An empty cell leaves the pin out of the rows.
- If the rows are different from the rows of the connector, they become its own rows. The ring mark stays.

```
Connector,Pin,Signal,Pin row
OBC1-J03,1,,1
...
OBC1-J03,8,,1
OBC1-J03,9,,2
...
OBC1-J03,15,,2
```

```
harness-design-studio import-pinout wheel-link obc1-rows.csv --device OBC1
```

```
Read 15 row(s) of device pinout from obc1-rows.csv (sha256 a1727b807f79).
Columns read: Connector -> connector, Pin -> pin, Signal -> signal, Pin row -> pin_row
note: Row layouts set: OBC1-J03.
note: The rows are stored on OBC1-J03 only; to use them for every connector of part EX-MICROD-15-F, choose Use for every connector of this part in the Devices tab, or run `pin-rows --connector OBC1-J03 --to-part`.
OBC1-J03: OK updated (15 pin(s))
Imported 1 connector(s), 15 pin(s). Generate harnesses again to connect interfaces to the pins.
Import record: pinout:obc1-rows.csv written to imports/records.json.
```

If these rows are the rows of the part, move them to the part:

```
harness-design-studio pin-rows wheel-link --connector OBC1-J03 --to-part
```

```
Saved.
Pin rows of OBC1-J03: 1–8 / 9–15 (from part EX-MICROD-15-F)
  Row 1: 1–8
  Row 2: 9–15
```

- The import compares the rows row by row, as sets of pins. Thus a sheet with the rows that the connector has already changes nothing. The sequence in a row stays as stored.
- The import closes a gap in the numbers (rows 1 and 3, no row 2) and tells you so in a note.
- If a cell is not a whole number from 1, the import refuses the sheet, gives the row number and changes nothing.
- A sheet without the column does not change a layout.
- **`export-pinout`** writes the column *Pin row* when a connector of the device has rows. Thus `import-pinout` reads its file back with no change. The file starts with two comment lines (`# harness-design-studio …`), then:

  ```
  Connector,Role,Mates with,Part,Pin,Signal,Interface,Wires,Spare,Pin row
  RW1-J01,box,,EX-MICROD-9-F,1,PWR,IF-001,W002-001,no,1
  RW1-J01,box,,EX-MICROD-9-F,2,RTN,IF-001,W002-002,no,1
  ```

- **Device files and subsystem files** (`save-device`, `add-device`, `update-device`, `export-devices`, `import-devices`, `export-subsystem`, `import-subsystem`) carry the rows of the parts and the own rows of the device connectors.
  - A device library file with rows has version 3, or version 4 if it also holds a key of format 5.
  - A subsystem file with rows has version 2, or version 3 if it also holds a key of format 5.
  - Files without rows keep their version.
  - `update-device` shows a change of the own rows of a connector in its diff, in the short form.
- `import-parts` and `import-netlist` do not read rows.

## What the checks say

`validate`, `check` and the editor give these findings. They come from the rows of each connector. The warnings also show in the **Problems** panel under the design rule *Model consistency* (`model-inconsistent`). The note shows there as a row of severity Info. None of them is an error: a project with rows that do not agree still generates and exports.

| Code | Kind | When |
| --- | --- | --- |
| `row_layout_pin_missing` | warning | The rows name a pin that the connector does not have. These are the rows of a part, or of the device connector that a connector of a harness plugs into. The tool leaves the pin out of the rows. Usual cause: the pins have new names, or the part is used for an insert that it does not have. |
| `row_layout_pins_outside` | note | A connector has pins in no row. The tool lists them after the rows. The rule of power and return pins reads them in the sequence of the pin list. |
| `row_layout_mate_differs` | warning | Two connectors that mate both have rows, and a row of one holds other pins than the same row of the other. This applies to a connector of a harness and the device connector that it plugs into. It also applies to two parts that are the mating part of each other. The check does not compare the sequence in a row, because a mating face is seen mirrored. |

Example: the own rows `1 2 / 3` on `OBC1-J02`, and the rows `1–4 / 5–9` on the mating part `EX-MICROD-9-M`. `harness-design-studio check wheel-link` then gives (the line `placeholder_config` is not shown):

```
INFO    row_layout_pins_outside: Pins 4, 5, 6, 7, 8, 9 of OBC1-J02 are in no row of the own row layout of OBC1-J02; they are listed after the rows, without a row, and power-return-adjacent judges them in the order of the list of pins.
WARNING row_layout_mate_differs: The mating parts EX-MICROD-9-F and EX-MICROD-9-M have different row layouts: row 1 holds 1–5 on EX-MICROD-9-F and 1–4 on EX-MICROD-9-M. The order inside a row is not compared, since a mating face is seen mirrored.
WARNING row_layout_mate_differs: W002-P1 and the device connector PCDU1-J01 it plugs into have different row layouts (the row layout of part EX-MICROD-9-M; the row layout of part EX-MICROD-9-F): row 1 holds 1–4 on W002-P1 and 1–5 on PCDU1-J01. The order inside a row is not compared, since a mating face is seen mirrored.
WARNING row_layout_mate_differs: W002-P2 and the device connector RW1-J01 it plugs into have different row layouts (the row layout of part EX-MICROD-9-M; the row layout of part EX-MICROD-9-F): row 1 holds 1–4 on W002-P2 and 1–5 on RW1-J01. The order inside a row is not compared, since a mating face is seen mirrored.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 3 warning(s).
```

In the Problems list, click one of these findings to go to the connector. The menu of the row has **Edit the pin rows of …** for the place where the rows come from.

## Power and return pins on the face

The design rule *Power and return pins* (`power-return-adjacent`, ECSS-Q-ST-30-11C 6.11.3 a) examines two power or ground pins of different signals on one connector. It gives a warning when they have fewer free contacts between them than `generation.power_return_gap_pins`. On a connector without rows, *between* means in the pin list. **On a connector with rows, the rule reads the face:**

- **In one row**, it counts the free contacts between the two pins along the row. On a ring, it counts the shorter way.
- **In two adjacent rows**, two pins are neighbours on the face when their positions differ by one position or less. The rule takes the rows as centred on each other. There is no contact between two neighbours, so the rule gives a warning when a gap is set. For a 21-pin Micro-D with the rows `1–11 / 12–21`, pin 12 is between pins 1 and 2, and pin 21 is between pins 10 and 11. Rows of equal length give the pin straight across and the two diagonal pins. This can be one pin more than the real face has: the rule gives more warnings than a face of centred rows, not fewer.
- **A pair with a pin in no row**: the rule reads the pin list, as before.
- **Pins of different rings**: the rule does not examine them, because the rows do not tell which contacts of two rings face each other. The note `unchecked-config` names these pairs for each connector, so the gap is recorded.

Example: an ICD puts `RTN` on pin 6 of the Micro-D 9 `PCDU1-J01` and `PWR` on pin 1, and `generation.power_return_gap_pins` is 1. In the pin list, four free pins are between them. On the face with the rows `1–5 / 6–9`, pin 6 is below pins 1 and 2:

```
harness-design-studio drc wheel-link
```

```
- **PCDU1-J01: PWR (pin 1) and RTN (pin 6) are neighbours on the face of the connector (rows 1 and 2), with no unassigned contact between them** (`power-return-adjacent.PCDU1-J01.1_6.5e3ac225`)
  Power and return on neighbouring contacts raise the risk of a short circuit. To fix it: Leave at least one contact unassigned between them (regenerate the harness). On a connector with a row layout, a neighbour in the next row counts too; move one pin or lock the pins (Generate does not read the rows). Requirement: ECSS-Q-ST-30-11_0140052.
```

**Generate does not read the rows** (owner answer L2). Its pin assignment keeps the sequence of the pin list. Thus on a connector with rows, it can put a power pin and a return pin in adjacent rows. The rule then gives a warning about a real pair of contacts. Move one pin, or lock the pins.

- The rule ID, its setting and its finding IDs did not change. **A project without rows gives the same findings as at 3.0.x.**
- `explain` of a finding of this rule tells where the pins are on the face.
- `settings` and `docs/RULES.md` give the assumptions *A-RETURN-GAP* (neighbours on the face, rows centred on each other) and *A-PIN-ORDER* (the sequence of Generate, which does not read the rows).

`explain` of a connector with rows names its rows and where they come from:

```
harness-design-studio explain wheel-link RW1-J02
```

```
    Pin rows = 1–11 / 12–21   [part EX-MICROD-21-F: row_layout (the rows of its part)]
```

## What the written files show

Only a project in which a connector has rows writes different files. All other projects write the same files as before.

- **`system/box_pinouts.csv`** (and *Pinout as exported* in the Devices tab) gets a last column **Pin row** when a device connector of the project has rows. It holds the row of each pin, and is empty for a pin in no row. The lines stay in pin sequence. After the two comment lines:

  ```
  Connector,Role,Mates with,Part,Pin,Signal,Interface,Wires,Spare,Pin row
  OBC1-J01,box,,EX-MICROD-25-F,1,TX+,IF-002,W001-001,no,
  ...
  PCDU1-J01,box,,EX-MICROD-9-F,1,PWR,IF-001,W002-001,no,1
  ...
  PCDU1-J01,box,,EX-MICROD-9-F,6,RTN,IF-001,W002-002,no,2
  ```

  If a pin of the project has a direction, the column *Direction* comes before *Pin row*.
- **`harnesses/<ID>/pinouts.csv`** and its sheet in `<ID>.xlsx` get the same column when a connector of that harness has rows. A plug takes the rows of its part, or else the rows of the device connector that it plugs into.
- **The harness plan** (`export --harness-plan`, [export the harness plans](export-the-harness-plans.md)):
  - The `CON_…` sheet of a device connector with rows has **Pin row** in column F, after *Description*.
  - The near block of such a connector lists its pins row by row, in the sequence of the rows. Then it lists the pins in no row, in pin sequence. It has **Pin row** in column A, left of *Pin No.*. Each cell is a formula that copies column F of the `CON_…` sheet. Column A is outside the print range of the template.
- **The interface control document** (`icd`, `export --icd`, since 5.3.0) gives *Face rows* for each device connector with rows, for example `Face rows 1–5 / 6–9 (of part EX-MICROD-9-F)`.
- **`system/export.json`** holds `row_layout` of the parts and the device connectors that have rows, as in the project files.
- **The findings** (`drc_findings.csv`, `drc_report.md`) hold the rule of the face, as above.

`verify --outputs` reads the rows again with its own code. It refuses a wrong row, a missing or extra column, and a wrong sequence in the plan. The drawings, the build workbook, the labels, the BOM, the mass and length tables, the connection list and the WireViz file do not show rows.

## Older versions of the tool

The rows are saved in format 4. Versions 3.x open a format 4 project read-only. A part or a connector with rows is not a correct file of format 3. Thus versions 3.0.0 to 3.1.0 put it aside (*quarantined: … row_layout: Extra inputs are not permitted*), and the connectors of such a part lose their part. Then `validate` lists errors, and `generate`, `export` and `drc` refuse the project (*the project has damaged files*) and write nothing. Upgrade the tool of all the team together ([upgrade a project](upgrade-a-project.md#8-from-format-3-to-format-4-400)).

## What is not in 4.0.0

- **No picture of the face.** The drawings keep their connector pictures. The tool draws no face view.
- **No positions.** No pitch, no offset of a row, no clocking of a circular insert. The rule takes the rows as centred on each other.
- **Generate does not put pins by the face** (L2).
- **No rows in the starter library** (L3), and `import-parts` reads none. The feature example `full-connectors` has rows on its parts.
- **The far side of the harness plan** and its reference pinouts keep their columns. The `CON_…` sheet of the far connector shows the rows.

## Common mistakes

- **`row_layout_pin_missing` on many connectors after `--lengths`.** The rows of the part name pins that its connectors do not have. An example is rows of nine pins on connectors with three pins. Give the part the rows of its insert, or give the connector its own rows.
- **"pin 7 is in row 1 and in row 2".** A pin can be in one row only. The tool compares names without regard to case.
- **"the row layout names 10 pins; the part has 9".** The rows of a part can name only as many pins as the part has.
- **Rows on a connector of a harness.** It has no rows of its own. Set them on its part, or on the device connector that it plugs into.
- **You entered the rows of each connector of a part one by one from the ICDs.** If these rows are the rows of the part, use **Use for every connector of this part**, or `pin-rows --connector ID --to-part`.
- **The finding stays after you entered the rows.** Generate does not read the rows. Move one pin or lock the pins, then generate again.

Next: [define a device](define-a-device.md), [export the harness plans](export-the-harness-plans.md), [read and fix problems](read-and-fix-problems.md)

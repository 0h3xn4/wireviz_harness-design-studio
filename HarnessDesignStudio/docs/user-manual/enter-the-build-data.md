# Enter the build data

This page tells you how to enter the data that a technician needs to build a harness and that the design does not give: strip lengths, contacts and crimp tools, accessories, cable ends and shield ends.

**Examples** (practice projects): `harness-design-studio new practice --template build-data-and-as-built` makes a finished example: EXAMPLE strip lengths on each wire, the EXAMPLE contact EX-CONTACT-22 with its crimp tool on the device pins, and sleeving, heat shrink, a label and a backshell on W001. `--template shields-and-ends` makes an example of [shield ends](#3a-cable-ends-and-shield-ends-since-500): an EXAMPLE grounding concept, backshells of the EXAMPLE part EX-BACKSHELL-MICROD, a pigtail on a pin, a pigtail on the lug of a backshell, 360 degree bonds in backshells, and one end with no place.

## Contents

- [What it is for](#what-it-is-for)
- [Before you start](#before-you-start)
- [1. Strip lengths](#1-strip-lengths)
- [2. Contacts and crimp tools](#2-contacts-and-crimp-tools)
- [3. Accessories](#3-accessories)
- [3a. Cable ends and shield ends](#3a-cable-ends-and-shield-ends-since-500)
- [4. What the outputs then show](#4-what-the-outputs-then-show)
- [What Generate does with it](#what-generate-does-with-it)
- [Common mistakes](#common-mistakes)

## What it is for

The person who cuts, strips, crimps and sleeves the harness needs the **build data**. Each item is optional and is **your** value:

| Item | What it is | Where it is kept |
| --- | --- | --- |
| **Strip length** | Millimetres of insulation to remove at the From end (**Strip A**) and the To end (**Strip B**) of a wire. | The wire. |
| **Contact** | A library part of the category *contact*: the contact on the cable side of a pin. | The pin. |
| **Crimp tool** | The crimp tool, or its setting, for a contact part, in your words. | The contact part. |
| **Accessory** | Sleeving, heat shrink, a label, a backshell or other, with its position in words, the length of one piece and the quantity. | The harness. |

The tool **calculates nothing from these values, checks nothing and sets no default**. An empty value shows `to fill in` in the build workbook. Terms: [the glossary](../GLOSSARY.md).

## Before you start

- You need a generated project with a harness that is not released. A release locks the harness and its accessories: start a new version first ([change a released harness](change-a-released-harness.md)). The practice project of this page:

  ```
  harness-design-studio new wheel-link --template first-steps
  harness-design-studio generate wheel-link
  ```

- The templates have start files for three tables: `strip-lengths.csv`, `pin-contacts.csv` and `accessories.csv` (`harness-design-studio templates my-templates`, see [import data](import-data.md#before-you-start)). Their rows are **examples with example numbers**. Replace them with your values.
- A contact or an accessory names a **part of the library**. Add the part first with the parts import ([import data](import-data.md#approved-parts-list)). The starter library has no contact part.

## 1. Strip lengths

**In the app:**

1. Select **Drawings** on the rail. (The rail of a Systems engineer does not list it: use **Go > Go to Harness**, or press Ctrl+2.)
2. Select one or more wires and open the **Edit wire** tab.
3. Type **Strip A (mm)** (From end) and **Strip B (mm)** (To end). A decimal comma is accepted.
4. Click **Apply**. The change is one undo step, with the other fields that you changed.

- For many wires, a field with different values shows *various*. An empty field removes the value.
- **Apply strip lengths to all wires of this harness** gives the two values to each wire of the harness.
- Strip lengths do **not** lock the wire. Generate always keeps them.

**From a file, in the app (since 5.2.0):** **File > Import > Import build data…** opens the import wizard for this kind. Choose the file, then the unit of the lengths. The wizard names the kind of table and lists every row; **Import** applies all rows as one step. A row with a problem stops the whole import.

**From a file, on the command line:** `harness-design-studio import-build-data DIR FILE` reads a table (`.csv`, `.tsv`, `.json` or `.xlsx`). The column headings tell the kind of data:

- Strip lengths: `Wire`, `Strip A (mm)` and `Strip B (mm)`, and optionally `Harness`. Any case works. The tool ignores other columns, with a warning.
- The lengths are in millimetres. For another unit, give `--unit cm|m|in|ft`.

The file `strip-lengths.csv`:

```
Wire,Strip A (mm),Strip B (mm)
W001-001,6,6
W001-002,6,5
W001-003,6,6
W001-004,6,5
```

1. Do a dry run first:

   ```
   harness-design-studio import-build-data wheel-link strip-lengths.csv --dry-run
   ```

   ```
   Read 4 row(s) of strip lengths from strip-lengths.csv (sha256 8b47c809ee8a).
   Columns read: Wire -> wire, Strip A (mm) -> strip_a_mm, Strip B (mm) -> strip_b_mm
   Unit: length in mm (assumed; --unit says another).
   Import strip lengths: 4 row(s) read.
   row 2: OK strip A 6 mm, strip B 6 mm
   row 3: OK strip A 6 mm, strip B 5 mm
   row 4: OK strip A 6 mm, strip B 6 mm
   row 5: OK strip A 6 mm, strip B 5 mm
   4 added, 0 changed, 0 unchanged, 0 refused.
   Dry run: nothing was changed.
   ```

2. Run it again with no `--dry-run`. It ends with `Build data imported. Generate keeps it; the build sheets show it.` and `Import record: strip-lengths:strip-lengths.csv written to imports/records.json.`

- The summary counts the rows: *added* (the value was empty), *changed* or *unchanged*. The same file imported again gives `0 added, 0 changed, 4 unchanged, 0 refused.` and `Already up to date.`, with exit code 0.
- An empty cell **does not change the value**. To remove a strip length, use the app.
- A strip length is a number from 0 to 100,000 mm (a limit against typing mistakes, not a design limit).

**One bad row stops the full import.** The command ends with exit code 1 and changes nothing:

```
Import strip lengths: 2 row(s) read.
row 2: ERROR The strip length at the To end must be a number of millimetres, for example 6.
row 3: ERROR Wire 'W009-001' does not exist.
0 added, 0 changed, 0 unchanged, 2 refused.
Nothing was changed.
```

## 2. Contacts and crimp tools

A contact is a library part of the category *contact*. The crimp tool belongs to that part, so you write it one time for all the pins that use the contact.

**Add the contact parts to the library** with the parts import. It reads the column `Tool` or `Crimp tool` as the crimp tool:

```
part number,description,category,crimp tool,approval status
EX-CONTACT-22,Socket contact for 22 AWG (example),contact,EXAMPLE crimp tool and setting 4,Approved
EX-CONTACT-24,Pin contact for 24 AWG (example),contact,EXAMPLE crimp tool and setting 3,Approved
```

```
harness-design-studio import-parts wheel-link contact-parts.csv --approved Approved
```

```
...
row 2: OK added EX-CONTACT-22
row 3: OK added EX-CONTACT-24
2 part(s) ready, 0 row(s) with problems.
Imported 2 part(s). Project parts library (version 0), source: contact-parts.csv (sha256 582037e5ed65), date: not recorded.
Import record: parts:contact-parts.csv written to imports/records.json.
```

Give in `--approved` the words of your file that mean approved ([import data](import-data.md#approved-parts-list)).

**Where you set the contact depends on who made the harness:**

| Harness | Where to set the contact |
| --- | --- |
| Made by Generate | On the pin of the **device**. Generate copies it to the cable connector, as it copies the termination and the function. |
| Made by hand ([build a harness by hand](build-a-harness-by-hand.md)) | On the pin of the cable connector, in the **Connectors** tab of the harness. |

**A generated harness, in the app:**

1. Open **Model** > **Devices** (Ctrl+6, or **Go > Go to Devices**).
2. Click **Contact** to show the contact columns.
3. Fill the column **Cable contact** (between **Termination** and **Function**). It lists the contact parts of the library. Tooltip: `The contact the cable side uses on this pin. Generate copies it to the cable connector.`
4. To give one contact to many pins, select them and click **Cable contact…** (also in the context menu). This is one undo step.
5. Generate again.

When you paste, the headings `Cable contact`, `Contact part` and `Cable contact part` mean this column. `Contact` alone means the contact size. In the **Connectors** tab of a generated harness, the contact controls are off and tell you why.

**A harness made by hand, in the app:** in the **Connectors** tab, the pin form has **Contact**. **Contact for all pins of this connector** gives the selected contact to each pin of the selected connector.

**A generated harness, from a file:** give the contact on the pins of the device. The pinout import reads the column `Cable contact` ([define a device](define-a-device.md#take-the-pinout-from-a-spreadsheet)):

```
Connector,Pin,Cable contact
OBC1-J01,1,EX-CONTACT-22
OBC1-J01,2,EX-CONTACT-22
OBC1-J01,3,EX-CONTACT-22
OBC1-J01,4,EX-CONTACT-22
```

A second file, `unit-contacts-rw1.csv`, does the same for pins 1 to 4 of `RW1-J02` (the other end of `W001`) with `EX-CONTACT-24`. Import the two files, then generate again:

```
harness-design-studio import-pinout wheel-link unit-contacts.csv --device OBC1
harness-design-studio import-pinout wheel-link unit-contacts-rw1.csv --device RW1
harness-design-studio generate wheel-link
```

```
...
OBC1-J01: OK updated (4 pin(s))
Imported 1 connector(s), 4 pin(s). Generate harnesses again to connect interfaces to the pins.
...
RW1-J02: OK updated (4 pin(s))
Imported 1 connector(s), 4 pin(s). Generate harnesses again to connect interfaces to the pins.
...
0 added, 1 changed, 1 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

Generate changed `W001` (its cable pins now have the contacts) and did not change `W002`.

**A harness made by hand, from a file:** `import-build-data` reads the contact of each cable pin. The headings are `Harness`, `Connector`, `Pin` and `Contact`. `Tool` is optional and sets the crimp tool of the contact part. The file `pin-contacts.csv`:

```
Harness,Connector,Pin,Contact,Tool
W001,W001-P1,1,EX-CONTACT-22,
W001,W001-P1,2,EX-CONTACT-22,
W001,W001-P2,1,EX-CONTACT-24,
W001,W001-P2,2,EX-CONTACT-24,
```

```
harness-design-studio import-build-data heater pin-contacts.csv --dry-run
```

```
...
Import pin contacts: 4 row(s) read.
row 2: OK contact EX-CONTACT-22
row 3: OK contact EX-CONTACT-22
row 4: OK contact EX-CONTACT-24
row 5: OK contact EX-CONTACT-24
4 added, 0 changed, 0 unchanged, 0 refused.
Dry run: nothing was changed.
```

(`heater` is a project with one harness made by hand, `W001`, with two D-sub connectors and two wires.)

The tool refuses a contact that is not a part of the category *contact* (`row 2: ERROR 'EX-WIRE-SINGLE' is not a contact part of the library (category contact).`). It refuses the same file on the generated harness `W001` of `wheel-link`:

```
Import pin contacts: 2 row(s) read.
row 2: ERROR W001 is made by Generate, which copies the contact from the pin of the device. Set it on the device's pin in the Devices tab (column Cable contact), then Generate again.
row 3: ERROR W001 is made by Generate, which copies the contact from the pin of the device. Set it on the device's pin in the Devices tab (column Cable contact), then Generate again.
0 added, 0 changed, 0 unchanged, 2 refused.
Nothing was changed.
```

**The crimp tool, in the app:**

1. In the project tree, click a part of the category contact. (As a Systems engineer, click **Show panels** first.)
2. The **Inspector** shows the part with **Crimp tool**. Type the tool or its setting (for example `Tool X, setting 4`).
3. Click **Set tool**. You cannot edit parts in other places.

**The crimp tool, from a file:** a table with the headings `Part` and `Tool` (`part-tools.csv`):

```
Part,Tool
EX-CONTACT-22,EXAMPLE crimp tool and setting 5
```

```
harness-design-studio import-build-data wheel-link part-tools.csv
```

```
...
Import part tools: 1 row(s) read.
row 2: OK tool EXAMPLE crimp tool and setting 5
0 added, 1 changed, 0 unchanged, 0 refused.
Build data imported. Generate keeps it; the build sheets show it.
Import record: part-tools:part-tools.csv written to imports/records.json.
```

The row is *changed* because the parts file above gave `EX-CONTACT-22` a different tool.

## 3. Accessories

An accessory is an item on a harness that is not a wire or a connector. It has these fields:

| Field | What it is |
| --- | --- |
| **ID** | The name in the harness, for example `ACC-001`. You cannot change it after you add the accessory. |
| **Kind** | sleeving, heat shrink, label, backshell or other. |
| **Part** | A part of the library, or none. |
| **On** | A connector or a wire of this harness, or the harness. |
| **Position** | Where it goes, in your words, for example `50 mm from the P1 end`. The tool calculates nothing from it. |
| **Length (mm)** | The length of one piece. Optional. |
| **Quantity** | The number of pieces, a whole number from 1 to 9999. |
| **Note** | Your remark. |

**In the app:**

1. In the **Drawings** area, select the harness.
2. Open the **Accessories** tab (after **Connectors**, on the right of the harness view). A table lists the accessories, with a form below it. A harness with no accessories shows `No accessories yet`.
3. Fill the form and click **Add accessory**. The tool fills the **ID** with the next free ID (`ACC-001`, `ACC-002`, ...).

![The Drawings area with the Accessories tab open: a table of two accessories of harness W001, a sleeving on a wire and a heat shrink on a connector, and below it the form with ID, Kind, Part, On, Position, Length, Quantity and Note, and the buttons Add accessory and Change accessory](../img/accessories-tab.png)

- To change an accessory, select its row, change the form and click **Change accessory**.
- **Delete accessory** removes the selected row. **New accessory** clears the form and the selection.
- Each is one undo step. For a released harness, the tab is off and tells you why.

**From a file:** the headings are `Harness`, `Kind`, `Part`, `Target`, `Position`, `Length (mm)`, `Quantity` and `Note`, and optionally `ID`.

- `Target` is a connector or a wire of the harness. **Empty means the harness.**
- A row with no `ID` gets the next free number (`ACC-001`, ...). With an `ID`, you can import the file again: the row finds its accessory and does not add one.
- The kind is one of `sleeving`, `heat_shrink`, `label`, `backshell` and `other`.

The file `accessories.csv`:

```
ID,Harness,Kind,Part,Target,Position,Length (mm),Quantity,Note
ACC-001,W001,sleeving,EX-SLEEVE,W001-001,whole wire,,1,
ACC-002,W001,heat_shrink,,W001-P1,50 mm from the P1 end,30,2,part not chosen yet
```

```
harness-design-studio import-build-data wheel-link accessories.csv --dry-run
```

```
...
Import accessories: 2 row(s) read.
row 2: OK sleeving on W001-001
row 3: OK heat shrink on W001-P1
2 added, 0 changed, 0 unchanged, 0 refused.
Dry run: nothing was changed.
```

The tool refuses a target that is not a connector or a wire of the harness:

```
Import accessories: 1 row(s) read.
row 2: ERROR 'W001-P9' is not a connector or a wire of W001.
0 added, 0 changed, 0 unchanged, 1 refused.
Nothing was changed.
```

## 3a. Cable ends and shield ends (since 5.0.0)

`import-build-data` reads two more tables. They need a project in format 5: upgrade an older project first ([upgrade a project](upgrade-a-project.md#9-from-format-4-to-format-5-500)). As for the other tables, a row with a problem stops the full import, and an empty cell does not change a value.

**Cable ends** tell where the routing segments that end at a cable connector are measured to.

- The headings are `Connector` and `Lengths to`: `face`, `rear`, or `project` (the project setting `model.length_reference`). `Harness` is optional while the connector ID is unique.
- At a face end, the tool subtracts the depth of the connector and its backshell from each wire ([lengths to the face](lengths-to-the-face.md)).
- Generate keeps the choice.

```
Connector,Lengths to
W002-P2,rear
```

```
Read 1 row(s) of cable ends from ends.csv (sha256 86329f8f72f6).
Columns read: Connector -> connector, Lengths to -> length_to
Import cable ends: 1 row(s) read.
row 2: OK lengths to rear
1 added, 0 changed, 0 unchanged, 0 refused.
Build data imported. Generate keeps it; the build sheets show it.
```

**Shield ends** tell where an end of a shield group lands.

- The headings are `Shield group`, `End` (`A` or `B`), and `Pin` or `Backshell` or both. `Harness` is optional while the group ID is unique.
- `Pin` is the pin of the cable connector at that end where a pigtail lands.
- `Backshell` is the ID of an accessory of the kind backshell on that connector ([section 3](#3-accessories)), for a 360 degree bond or a pigtail to its lug.
- The group gives the kind of the end (pigtail, backshell 360, floating): the grounding concept of the project (`generation.shield_end_a`, `shield_end_b`) or **Change group…** ([edit a wire](edit-a-wire.md)).
- Only a pigtail lands on a pin. A floating end and a twisted pair get no place.

```
Shield group,End,Pin,Backshell
W002-S1,A,5,
W002-S1,B,5,
```

```
Import shield ends: 2 row(s) read.
row 2: OK lands on pin 5
row 3: ERROR End B of W002-S1 is a 360 degree backshell: only a pigtail lands on a pin.
1 added, 0 changed, 0 unchanged, 1 refused.
Nothing was changed.
```

With no second row, and with end B of `W002-S2` on the backshell `W002-A1`:

```
Shield group,End,Pin,Backshell
W002-S1,A,5,
W002-S2,A,5,
W002-S2,B,,W002-A1
```

```
Import shield ends: 3 row(s) read.
row 2: OK lands on pin 5
row 3: OK lands on pin 5
row 4: OK lands on backshell W002-A1
3 added, 0 changed, 0 unchanged, 0 refused.
Build data imported. Generate keeps it; the build sheets show it.
```

- The Production sheet then shows *here pigtail to pin 5* and *here backshell 360 (W002-A1)* in the shield cell. Pin 5 gets a row *pigtail* (*W002-S1 shielded pair: pigtail lands here*).
- Generate keeps a place while it makes the group again with the same wires, kind and end.
- The two tables are recorded as imports of the kinds `cable-ends` and `shield-ends` (`harness-design-studio imports DIR`).

(These outputs come from `tests/test_e2e_500.py`.)

## 4. What the outputs then show

Export as usual ([export the outputs](export-the-outputs.md)). The build data does not change a project that does not use it: the practice project with no build data writes 35 files. With the accessories above, `export` writes one more file, `accessories.csv` of the harness:

```
harness-design-studio export wheel-link
```

```
36 files written to wheel-link/outputs (model <hash>).
```

The model hash depends on the project and the tool version.

**The tables show the data only where it is used:**

| File | What it gets |
| --- | --- |
| `wirelist.csv` | The columns `Strip A (mm)` and `Strip B (mm)` at the end, when **one or more** wires of the project have a strip length. The wires of the other harnesses then have empty cells. |
| `pinouts.csv`, `box_pinouts.csv` | The column `Contact` after `Function` and `Termination`, when a pin of the project has a contact. |
| `accessories.csv` (a harness with accessories) | `Accessory, Kind, Part, Target, Position, Length (mm), Quantity, Note`, sorted by ID. An empty `Target` means the harness. |
| `bom.csv` | The contact parts and the accessory parts ([`OUTPUTS.md`](../OUTPUTS.md#tables)). |

`harnesses/W001/accessories.csv` (after the two `#` stamp lines):

```
Accessory,Kind,Part,Target,Position,Length (mm),Quantity,Note
ACC-001,sleeving,EX-SLEEVE,W001-001,whole wire,,1,
ACC-002,heat_shrink,,W001-P1,50 mm from the P1 end,30,2,part not chosen yet
```

**The bill of materials** has one line for each part **and unit**. `ea` counts connector parts, contact parts (one for each pin with a wire) and accessory parts with no length. `m` counts wire parts and accessory parts with a length (mm × quantity / 1000); a wire part with 2 `conductors` counts the metres of cable. An accessory with no part (`ACC-002`) adds no line. With one more sleeving of 100 mm, quantity 3, on a wire, the BOM of `W001` has:

```
EX-SLEEVE,sleeving,,,Braided sleeving (example),pending (example data),1,ea,,W001
EX-SLEEVE,sleeving,,,Braided sleeving (example),pending (example data),0.3,m,,W001
```

**The build workbook always shows the build data.** A missing value shows `to fill in` ([the build workbook sheet by sheet](export-the-outputs.md#3-the-build-workbook-sheet-by-sheet)):

| Sheet | What it shows |
| --- | --- |
| **Cut list** | The columns **Strip A (mm)** and **Strip B (mm)** after **Length (m)**. |
| **Connectors** | The columns **Contact** and **Tool** after **Contact size**: the contact part of the pin and its crimp tool. A pin in use with no contact shows `to fill in`. |
| **Accessories** (between **Parts** and **Labels**) | **Done (x)** and the columns of `accessories.csv`. A target on the harness shows as `(harness)`. With no accessories: `No accessories entered.` |
| **Production** | An accessory of the kind **label** on a connector puts its **Position** at the end of the block heading of that connector: `label at 50 mm from the P1 end`. Two labels are joined by `; `. A label with no position shows `label, position to fill in`. A label on a wire is only on the **Accessories** sheet. |
| **Start here** | The `NOTE` lines **Wires without strip lengths** and **Pins in use without a contact part**, each with the open number and what to do. A `NOTE` does not stop `Ready to build`. |

In the practice project, `W001` has strip lengths and contacts (`0`, `OK`). `W002` has neither:

| Check | Open | Status | What to do |
| --- | --- | --- | --- |
| Wires without strip lengths | 2 | `NOTE` | Enter the strip length at both ends in the Edit wire tab (or with import-build-data). |
| Pins in use without a contact part | 4 | `NOTE` | Name the contact part of each pin (Devices tab, or Connectors tab of a harness made by hand). |

`verify --outputs` reads the new columns, the sheet and the file cell by cell. It reports a file changed after the export as `out_modified`, and a wrong `accessories.csv` (or one for a harness with no accessories) as `out_accessories`.

## What Generate does with it

- **Strip lengths** always stay. They do not lock the wire.
- **The contact** is copied from the pin of the device. Generate does not change a harness made by hand.
- **Accessories** stay while their connector or wire stays. Else the finding `locked_data_lost` names them before you apply, for example `the accessory ACC-001 (sleeving on W001-001)`.
- **A release** locks the harness, its accessories and the parts that it uses ([release a harness](release-a-harness.md)).

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| The import of the contacts of a generated harness is refused. | Set the contact on the pin of the device (Devices tab, or `import-pinout` with a column `Cable contact`) and generate again. |
| A part is not a contact. | A contact must be a part of the category *contact*. Import the part first. |
| An empty cell did not remove a value. | An empty cell does not change a value. Remove it in the app. |
| `validate` ends with exit code 1: `dangling_accessory`. | An accessory names a connector or wire that its harness does not have (for example after you edited a file, or after a Git merge): `Accessory 'ACC-001' in harness 'W001' belongs to 'W001-P9', which is not a connector or a wire of this harness.` Change the target in the **Accessories** tab or the file, or delete the accessory ([troubleshooting](../TROUBLESHOOTING.md)). |
| The export is out of date. | After an import, generate and export again. `harness-design-studio verify DIR --outputs` tells you if the files are out of date. |

More: [`OUTPUTS.md`](../OUTPUTS.md), [`FILE_FORMAT.md`](../FILE_FORMAT.md).

Next: [export the outputs](export-the-outputs.md), [import data](import-data.md)

# Export the harness plans

This page is for the person who makes the harness plans of a project. The harness plan of a harness is a spreadsheet in the layout of the users' harness plan template. This page tells you how to write the plans from the command line and in the editor. It also tells you how to fill in the data of the Cover.

**Example** (practice project): `harness-design-studio new practice --template build-data-and-as-built` makes a finished example: the Cover filled in (system code, title, company, two contact lines and the document number of W001), and the ends coloured [by pin number](#4-colour-the-ends-by-pin-number) with the example colour code. `harness-design-studio export practice --harness-plan` writes the plans.

> What each sheet contains is in [`OUTPUTS.md`](../OUTPUTS.md#harness-plan). The design is in [`DESIGN_3.0_HARNESS_PLAN.md`](../ait/DESIGN_3.0_HARNESS_PLAN.md).

## Contents

- [Before you start](#before-you-start)
- [1. Fill in the Cover](#1-fill-in-the-cover)
- [2. Export the plans](#2-export-the-plans)
- [3. Check the plans](#3-check-the-plans)
- [4. Colour the ends by pin number](#4-colour-the-ends-by-pin-number)
- [5. A release, and an export without the plans](#5-a-release-and-an-export-without-the-plans)
- [6. In the editor](#6-in-the-editor)
- [A harness with splices](#a-harness-with-splices)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a generated project ([generate harnesses](generate-harnesses.md)). The commands below use the practice project `wheel-link`: `harness-design-studio new wheel-link --template first-steps`, then `harness-design-studio generate wheel-link`.
- You build a harness from the build workbook ([export the outputs](export-the-outputs.md)). The plan shows the same design in the form of the users. It has formulas: a mirrored direction, a colour from the pin number, a sum of lengths.
- The tool does not read a plan back. An export writes over it, also over the changes that you typed. Work on a copy.
- To import a pinout in the words of the users, use `import-pinout` ([import data](../IMPORTS.md#device-pinouts-and-kicad-netlists)). It reads the headings *Pinout*, *Function*, *Direction*, *Level* and *Description*, and the words `PWR`, `PWR-RET`, `GND` and `SGND`. Add `--column pin=Pinout` to read the *Pinout* column as the pin.

## 1. Fill in the Cover

The system code, the title, the company and the contact lines are the same in all plans of the project:

```
harness-design-studio document wheel-link --set system=EX --set company="Example Ltd" --contact E-mail=plans@example.org
```

```
Saved. The harness plans show it from the next `export --harness-plan`.
Document data of the harness plans:
  System code: EX
  Title: (empty: the plans show 'First steps: reaction wheel link Harness Plan')
  Company: Example Ltd
  Contact lines:
    E-mail: plans@example.org
```

The document number, the version of the plan document, the release and the title are data of the plan of one harness:

```
harness-design-studio document wheel-link --harness W001 --set number=HP-W001
```

- `harness-design-studio document wheel-link` shows what is set. For an empty field, it shows what the Cover shows instead (for example the harness version for the plan document version).
- `--clear FIELD` empties a field. `--clear contact` removes all contact lines. `--contact LABEL=` removes one line. A project has eight contact lines or less.
- Each change is one step. If the project keeps a change journal, the journal records it.
- A release does not lock this data. Thus you can fill in the Release cell of the plan of a released harness.

**Privacy.** The tool saves the document data in `project.json`. Thus a name, a phone number or an e-mail address goes into the Git history of the project. If your team prefers, use a role address, for example a shared mailbox, instead of the address of a person.

## 2. Export the plans

```
harness-design-studio export wheel-link --harness-plan
```

```
37 files written to wheel-link/outputs (model <hash>).
Build workbooks: wheel-link/outputs/harnesses/W001/W001_build.xlsx, wheel-link/outputs/harnesses/W002/W002_build.xlsx.
```

- Each harness gets `outputs/harnesses/<ID>/<ID>_plan.ods`, next to its build workbook.
- The option is one choice for all harnesses, as `--drawings` is. Without it, the export writes no plan.
- With `--json`, the result lists the plans under `harness_plans`.
- The plan opens in LibreOffice Calc and in other programs that read OpenDocument spreadsheets. Each formula also contains its value. Thus a program that does not calculate again shows the same values.

**The Production sheet.** After the harness sheet, the sheet *Production* is the sheet to print for the bench.

- It has one block for each cable connector (also the far connectors). Thus each wire is in two rows, one at each end.
- Each row gives where the wire goes, its part, colour, gauge, and length in mm with its source. It also gives the label printed at that end, and the shield groups with their end here and at the far end.
- A sequence of spare pins is one row (`3 to 9`).
- When the plan colours the ends by pin code ([section 4](#4-colour-the-ends-by-pin-number)), a column *Pigtail colour* shows the colour of the code at that end.
- Each length of the plan is from the rear of a connector to the rear of the other connector (*Length [mm] rear to rear*). Row 2 of *Production* and cell `H9` of the harness sheet say this in words, with the service loops of your settings.

**Print.**

- The harness sheet prints on A4 landscape, one page wide, at a fixed scale that is as large as possible. For W001 of `flatsat`, which has nine far connectors, the scale is 61 %. Each far connector makes the sheet 22 mm wider and the scale a little smaller.
- Rows 6 to 9 print at the top of each page. A connector block that does not fit on a page starts on a new page.
- *Production* prints at 100 %, with its title, the length note and the headings on each page.
- The tool calculates the page breaks from the column widths and the length of the texts. A program can break a long text at a different position.
- The other sheets print on one page each.

**Search a column.** On the harness sheet, above the table, you can mark the cells that contain a text:

1. Type a text into `I3` (Function) or `M3` (Shielding), instead of `#`.
2. Each Function or Shielding cell of the rows of the near connectors that contains the text shows in red bold. The search ignores upper and lower case.

- For example, `tx` marks `RS422_TX+` and `TX`. An empty cell marks nothing.
- LibreOffice reads the text as you type it. Excel reads `*`, `?` and `~` in it as wildcards.
- A plan that you save with a search text is a changed plan. Search in a copy, or close the plan without saving it.

## 3. Check the plans

```
harness-design-studio verify wheel-link --outputs
```

The check makes each plan again from the design and compares each sheet and cell, the formulas and their values. It also compares the print set-up of the harness sheet and of *Production*: the scale, the rows on each page, the print range and the page breaks. If somebody changed a plan after the export, the check fails. Export again.

## 4. Colour the ends by pin number

By default, each end shows the colour of the wire. A connector with pigtails often has wires coloured by pin position. Then `config/harness_plan.json` can give an end the colour of its pin from a colour code (`"colour_rule": "pin_code"`).

- The templates contain the colour code of the users as an example, `pigtail-colour-code-EXAMPLE.csv` (`harness-design-studio templates FOLDER` copies it).
- This is an example, not a standard and not a table of a supplier. Compare it with the pigtail code of the supplier of your connector.
- While a code is marked `"example": true`, the plan shows its table as an example, and `harness-design-studio check` gives the note `plan_colour_example`.
- A pin that is not in the code reads `to fill in` in the plan. `check` gives one warning for each such connector (`plan_colour_missing`).
- These notes do not stop generation or an export.

**How to change it.** Set the colour rule, the colour codes and the notes in the editor (**Settings > Harness plan**, [section 6](#6-in-the-editor)), or on the command line:

```
harness-design-studio settings wheel-link --set harness_plan.colour_rule=pin_code
harness-design-studio settings wheel-link --set harness_plan.colour_codes=@codes.json
harness-design-studio settings wheel-link --set 'harness_plan.notes=["Cut lengths include the service loops."]'
```

- The colour codes are JSON: a list of codes, each `{"name": NAME, "parts": [PART, ...], "pins": {"1": COLOUR, ...}}`. `@codes.json` reads them from a file.
- The command checks the codes as the editor does. It refuses a part that is in two codes, and a name that is used two times. Then nothing changes.
- `--unset harness_plan.colour_rule` sets the default `wire` again.
- When all values are the defaults, the tool removes the file `config/harness_plan.json`.

## 5. A release, and an export without the plans

A release writes the outputs again with the released status. It keeps the choice of the export before it: it writes the plans again only if that export had them. The register and the `VERSION:` cell of the plan show the release. A new version (`new-version --kind minor`) and its release show in the register as rows of their own.

If you export without `--harness-plan` into a folder whose last export had the plans, the export removes the plans and says so:

```
The harness plans of the earlier export were removed; add --harness-plan to write them again.
```

## 6. In the editor

(GUI, not run)

**Export the plans.**

1. Press **Export…** (Ctrl+E).
2. Tick **Include the harness plans (.ods), one per harness**. The box is ticked at the start if the last export into the folder had the plans.
3. Press **Export**.

- If you untick the box, the export removes the plans of the earlier export, and the window says so.
- While the box is ticked, a line under it counts the notes of `check` on the plans.

**The Cover.**

- **Settings > Document** (also **Design > Document data of the plans…**) contains the system code, the title, the company and the contact lines.
- The Inspector of a harness has **Plan document**: the document number, the plan document version, the release and the title of the plan of that harness. Press **Set** to save them.
- Each change is one undo step.

**The colours and the notes.** **Settings > Harness plan** (also **Design > Harness plan settings…**) contains:

- the colour rule;
- the colour codes: the parts, the table of pins and colours with **Paste pins and colours**, and the mark **Example**;
- the note lines;
- **Use the example colour code…**, which asks for the connector parts that the code is for;
- the notes of `check` on the plans.

**Pins, connectors and parts.**

- In the **Devices** tab, the pin table has the column **Level** and the role **Signal ground**. A cable pin has no level: the level is a property of the device pin.
- The connector card has **Source**, **Source version** and **Source link**, with **Copy**.
- The Inspector of a part has **Link**, with **Copy link**. The library window lists the parts of a device with their links.
- The editor does not open a browser. **Copy** and **Copy link** put the link on the clipboard. A double-click on a part in the library window does the same.

## A harness with splices

A harness that you drew can join wires at a splice ([splices](splices.md)). Its plan follows the wires through the splices:

- **The two ends.** The tool divides the connectors into the near end and the far end, as for all harnesses, without the splices. Two connectors whose wires meet at a splice are at opposite ends. A Y harness through a splice has its two branches at one end and the trunk at the other end.
- **The rows.** A near row lists each far pin that its wire reaches through a splice. A row that reaches two far connectors has a pin in each far column. Two pins of one far connector read `3 + 4`. The far *Cable / Type*, *Color*, *Direction* and *Function* list the values of each far wire, joined by ` + `.
- ***Further wires*** lists the wires after a splice, and the other wires that end on no near pin. Thus each wire of the harness is in one row only, and the sums for each cable type count the two groups.

A harness without a splice gets the same plan as before. `verify --outputs` follows the splices with its own copy of the rule.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| The plans are not there after an export. | The export was made without `--harness-plan`. Add it and export again. |
| A Direction word such as `TEST` did not set anything. | `import-pinout` reads only `PWR`, `PWR-RET`, `GND`, `SGND`, `SHIELD`, `SPARE`, `IN`, `OUT` and `IN/OUT` (and the older words such as `bidirectional`). Another word does not change the role or the direction of the pin. The import record lists it. |
| `document --harness W009` says *Error: harness W009 does not exist.* | You set the plan of a harness by its ID. The **Harness** tab and the folders in `outputs/harnesses/` show the IDs. |

Next: [export the outputs](export-the-outputs.md), [splices](splices.md), [import data](import-data.md)

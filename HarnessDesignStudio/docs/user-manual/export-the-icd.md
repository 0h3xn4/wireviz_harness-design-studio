# Export the interface control document

This page is for the person who writes the interface control document (ICD) of a project. It tells you how to write the ICD as a PDF, from the command line and in the editor. It also tells you how to read and close its open items.

**Example** (practice project): `harness-design-studio new practice --template full-connectors` makes a project with three devices, six device connectors and fourteen interfaces. `harness-design-studio icd practice` writes `practice/icd.pdf`, with 20 pages.

> What each section contains is in [`OUTPUTS.md`](../OUTPUTS.md#interface-control-document-systemicdpdf).

## Contents

- [Before you start](#before-you-start)
- [1. Write the document](#1-write-the-document)
- [2. Give the number, the issue and the date](#2-give-the-number-the-issue-and-the-date)
- [3. Read the document](#3-read-the-document)
- [4. Close the open items](#4-close-the-open-items)
- [5. Export it with the outputs](#5-export-it-with-the-outputs)
- [6. In the editor](#6-in-the-editor)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a project with devices and connectors. Interfaces or connections, and harnesses ([generate harnesses](generate-harnesses.md)), make the document more complete: each pin then has a far end, a harness and a wire.
- The tool makes the document from the design model only. It does not add a value of its own. A value that is not in the design shows as **TBD** and is an open item in section 6 of the document.
- The command does not change the project. You can make the document again at any time.

## 1. Write the document

```
harness-design-studio icd practice
```

```
Wrote practice/icd.pdf (20 pages, model <hash>). 14 open item(s): see section 6 of the document.
```

- `--output FILE` writes the file to a different location. The folder must exist. If not, the command stops with `error: the folder … does not exist.` (exit code 2).
- `--json` prints the result as data (`ok`, `written`, `file`, `pages`, `model_hash`, `open_items`).

## 2. Give the number, the issue and the date

The design model contains no document number, issue or date for the ICD. Give them when you make the document:

```
harness-design-studio icd practice --number ICD-EX-001 --issue 1 --date 2026-11-30 --status "For review"
```

```
Wrote practice/icd.pdf (20 pages, model <hash>). 11 open item(s): see section 6 of the document.
```

- The project does not keep these options. Give them each time.
- Without `--date`, the date is the day of the latest release record of a harness. If there is no release record, the date is TBD.
- Without `--status`, the status is *Draft*.
- An empty number, issue or date is an open item.

## 3. Read the document

The document has these parts:

1. **Cover**: the title, the project, the document number, the issue, the date, the status, and the model that it was made from. The approval table has empty lines for the names, the signatures and the dates. A design with example data gets the note *EXAMPLE data*.
2. **Document control**: the issue record, the review and release records of the harnesses, and the tool version and model hash that made the document.
3. **Contents**, with page numbers. Each line is a link. The PDF also has bookmarks.
4. **1 Introduction**: purpose, scope, the source documents of the device connectors and the datasheets of their parts, terms, conventions.
5. **2 System overview**: the devices, the block diagram on a landscape page, and one line for each interface and connection.
6. **3 Device interfaces**: for each device, its properties and its connectors. For each connector, a table of its pins: signal, role, direction, level, current, interface, far end, harness and wire. Three or more spare pins in a sequence are one line.
7. **4 Interfaces and connections**: for each interface, its type, ends, chain, current and voltage, its pin pairs with the wire and the harness, and its shields with the two shield ends. For each connection, its ends and its pin pairs.
8. **5 Harnesses**: which harness makes which interfaces and connections, its version and its release state.
9. **6 Open items**: each TBD value and each open error of the checks, with a number and what to do.
10. **Annex A**: the interface types that the design uses: signals, pairs, construction, shielding and impedance.

**Conventions.**

- A direction is as seen from the device.
- A role or a direction in *italic* is not stated on the pin. The tool found it from the signal name and the interface type.
- **TBD** (bold and orange in a table) marks a value that is not in the design.
- A dash marks a value that is not stated and that the pin does not need.
- These pins need a value:
  - each pin with a signal needs a level;
  - each power and return pin needs a current;
  - each signal pin that is not on a power or ground interface needs a direction.

## 4. Close the open items

Each open item tells you what is missing and what to do. These are items of the example:

| Open item | What to do |
| --- | --- |
| *54 pins with a signal on 6 connectors have no level* | Set the column **Level** of the pin table in the **Devices** tab, or import the pinout with a column Level (`import-pinout`). |
| *6 connectors do not name the source ICD of their pinout (document and version)* | Set **Source** and **Source version** on the connector card of the **Devices** tab, or the columns Source and Source version of `import-pinout`. |
| *The device is not checked against its ICD.* | Check the device against its ICD. Then press **Mark as checked…** in the **Devices** tab, or run `harness-design-studio device-checked practice OBC1 --by "A. Example"`. |

- If more than five objects have the same gap, the document gives one item for all of them and names the objects.
- After a change, make the document again. A closed item is not listed any more.

## 5. Export it with the outputs

```
harness-design-studio export practice --icd
```

- The export writes `outputs/system/icd.pdf` with the other files.
- This document has no number, issue or date (TBD), because the export has no options for them.
- `harness-design-studio verify practice --outputs` makes the document again from the design and compares the bytes. A changed or damaged file gives the finding `out_icd`.
- If you export without `--icd` into a folder that had the document, the export removes it.

## 6. In the editor

(GUI, not run)

1. Press **Export…** in the top bar (or **File > Export…**).
2. Tick **Include the interface control document (PDF)**.
3. Press **Export**. The list of files written shows `system/icd.pdf`.

The box is ticked at the start if the last export into the folder had the document. To give the number, the issue and the date, use the command `icd`.

## Common mistakes

| You see | Cause | What to do |
| --- | --- | --- |
| Many open items of the same kind | The design has no levels, currents or source ICDs yet (the examples have none). | Import the pinouts of the devices with these columns (`import-pinout`). |
| `out_icd` from `verify --outputs` | The file was changed, or the design changed after the export. | Export again. |
| `TBD` as the document number | The document was made without `--number`. | Make it with `icd --number`. |
| A role *signal* in italic on a power pin | The tool found the role from the signal name, and the name is not one of a power type. | Set the role of the pin in the **Devices** tab. |

Next: [export the outputs](export-the-outputs.md), [define a device](define-a-device.md)

# Export the interface control document

This page shows how to write the interface control document (ICD) of a project as a PDF, from the command line and in the editor, and how to read and close its open items.

**Example** (practice project): `harness-design-studio new practice --template full-connectors` makes a project with three devices, six device connectors and fourteen interfaces. `harness-design-studio icd practice` writes `practice/icd.pdf`, about 20 pages.

> **New in 5.3.0.** What each section holds is in [`OUTPUTS.md`](../OUTPUTS.md#interface-control-document-systemicdpdf).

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

- You have a project with devices and connectors. The document is better with interfaces or connections, and with harnesses ([generate harnesses](generate-harnesses.md)), because then each pin has a far end, a harness and a wire.
- The tool makes the document from the design model alone. It does not invent a value. A value that the design does not hold is written **TBD** and is an open item in section 6 of the document.
- The command changes no project. You can make the document again at any time.

## 1. Write the document

```
harness-design-studio icd practice
```

The command writes `practice/icd.pdf` and prints the number of pages and of open items. `--output FILE` writes the file to another place; the folder must exist. `--json` prints the result as data (`file`, `pages`, `model_hash`, `open_items`).

## 2. Give the number, the issue and the date

The design model holds no document number, issue or date for the ICD. Give them when you make the document:

```
harness-design-studio icd practice --number ICD-EX-001 --issue 1 --date 2026-11-30 --status "For review"
```

The options are not stored in the project. Without `--date` the date is the day of the latest release record of a harness, else TBD. Without `--status` the status is *Draft*. An empty number, issue or date is an open item.

## 3. Read the document

The document has these parts:

1. **Cover**: the title, the project, the document number, the issue, the date, the status and the model it was made from. The approval table has empty lines for the names, the signatures and the dates. A design with example data gets the note *EXAMPLE data*.
2. **Document control**: the issue record, the review and release records of the harnesses, and the tool version and model hash that made the document.
3. **Contents**, with page numbers. Each line is a link. The PDF also has bookmarks.
4. **1 Introduction**: purpose, scope, the source documents of the device connectors and the datasheets of their parts, terms, conventions.
5. **2 System overview**: the devices, the block diagram on a landscape page, and one line for each interface and connection.
6. **3 Device interfaces**: for each device its properties and its connectors, and for each connector a table of its pins: signal, role, direction, level, current, interface, far end, harness and wire. Three or more spare pins in a row are one line.
7. **4 Interfaces and connections**: for each interface its type, ends, chain, current and voltage, its pin pairs with the wire and the harness, and its shields with the two shield ends. For each connection its ends and its pin pairs.
8. **5 Harnesses**: which harness makes which interfaces and connections, its version and its release state.
9. **6 Open items**: each value that is TBD and each open error of the checks, numbered, with what to do.
10. **Annex A**: the interface types that the design uses: signals, pairs, construction, shielding and impedance.

Conventions: a direction is seen from the device. A role or a direction in *italic* is worked out by the tool from the signal name and the interface type; the pin does not state it. **TBD** (bold and orange in a table) marks a value the design does not hold. A dash marks a value that is not stated and is not needed for that pin. A level is needed for each pin with a signal, a current for each power and return pin, and a direction for each signal pin that is not on a power or ground interface.

## 4. Close the open items

Each open item says what is missing and what to do. For example:

- *No level on 9 pins*: set the column **Level** of the pin table in the Devices tab, or import the pinout with a Level column (`import-pinout`).
- *The source ICD of the pinout is not named*: set **Source** and **Source version** on the connector card of the Devices tab.
- *The device is not checked against its ICD*: press **Mark as checked…** in the Devices tab, or run `harness-design-studio device-checked practice OBC1 --by "A. Example"`.

When more than five objects have the same gap, the document gives one item for all of them and names the objects. Make the document again after a change: an item that is closed is no longer listed.

## 5. Export it with the outputs

```
harness-design-studio export practice --icd
```

The export writes `outputs/system/icd.pdf` with the other files. It has no number, issue or date (TBD), because the export has no options for them. `harness-design-studio verify practice --outputs` makes the document again from the design and compares the bytes; a changed file is the finding `out_icd`. An export without `--icd` into a folder that had the document removes it.

## 6. In the editor

(GUI, not run)

1. Press **Export…** in the top bar (or **File > Export…**).
2. Tick **Include the interface control document (PDF)**.
3. Press **Export**. The list of files written shows `system/icd.pdf`.

The tick is set at the start when the last export into the folder had the document. To give the number, the issue and the date, use the command `icd`.

## Common mistakes

| You see | Why | What to do |
| --- | --- | --- |
| Many open items of the same kind | The design holds no levels, currents or source ICDs yet (the examples hold none) | Import the pinouts of the devices with these columns (`import-pinout`) |
| `out_icd` from `verify --outputs` | The file was changed, or the design changed after the export | Export again |
| `TBD` as the document number | The document was made without `--number` | Make it with `icd --number` |
| A role *signal* on a power pin, in italic | The tool works the role out from the signal name; the name is not one of a power type | Set the role of the pin in the Devices tab |

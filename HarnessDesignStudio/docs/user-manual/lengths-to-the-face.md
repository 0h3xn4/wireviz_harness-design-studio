# Lengths to the face

This page tells you how to measure the segment lengths to the **mating face** of a cable connector, not to its rear. It tells you how to give each connector part and backshell part its **depth**. It also tells you what the lengths, the checks and the written files then show. A length from a mechanical model of the boxes often goes to the face of the connectors. The cut length of a wire goes from rear to rear.

**Example** (practice project): `harness-design-studio new practice --template lengths-to-the-face` makes a finished example: segments measured to the mating face, W002-P2 measured to its rear, EXAMPLE depths on the connector parts and on the backshell of W001-P1, and the length model with a cut allowance and the take-up of twisting.

> **Since 5.0.0** (format 5, decision D-264, decided with D-266; [`DESIGN_5.0_FORMAT_5.md`](../ait/DESIGN_5.0_FORMAT_5.md) part A). Upgrade a project of 4.x one time first ([upgrade a project](upgrade-a-project.md#9-from-format-4-to-format-5-500)). [Wire length](../models/wire-length.md#a-face-end-and-the-depth-of-a-connector) gives the model and its equation. [`FILE_FORMAT.md`](../FILE_FORMAT.md#lengths-to-the-face-part-a) gives the keys of the files. [`OUTPUTS.md`](../OUTPUTS.md#a-face-end) tells what each written file holds. The examples on this page come from the practice project above. Its depths are not real data.

## Contents

- [What a face end is](#what-a-face-end-is)
- [Before you start](#before-you-start)
- [1. Say where the segments are measured to](#1-say-where-the-segments-are-measured-to)
- [2. Give the parts their depths](#2-give-the-parts-their-depths)
- [3. Generate and read the lengths](#3-generate-and-read-the-lengths)
- [What the checks say](#what-the-checks-say)
- [What the written files show](#what-the-written-files-show)
- [Older versions of the tool](#older-versions-of-the-tool)
- [Common mistakes](#common-mistakes)

## What a face end is

- A routing segment that ends at a cable connector goes to the **rear** of the connector. The rear is where the wires leave the connector body or its backshell. Before 5.0.0, each length had this meaning. It is still the default.
- A **face end** is a cable connector whose segments go to its **mating face**.
  - The project sets this for all cable connectors with the setting `model.length_reference` (`rear` or `face`).
  - One connector can have a different value: `length_to` in its harness file (`face` or `rear`). If `length_to` is not set, the connector uses the setting of the project.
  - Only a cable connector has a face. A splice, a branch point or a loose end has no face.
- The **depth** of a face end is the sum of two values:
  - the depth of the connector part, from the mating face back to where the wires leave;
  - the depth of the part of each backshell on that connector, which is what the backshell adds behind the rear.
- At a face end, the tool subtracts the depth from the path of each wire. The length of a wire is thus still a length from **rear to rear**: the cut length. The tool adds the service loops as before.
- **The tool does not assume a depth** (assumption `A-LENGTH-TO`). If a face end has no depth, its wires have no length, and `check` gives the reason.

## Before you start

- The project is in format 5 (5.0.0 or later).
- The segments have lengths ([branching harnesses](branching-harnesses.md#how-lengths-are-measured), `import-lengths`).
- The tool supplies no depth. The starter parts have no depth. Get the depths of your connector parts and backshell parts from their datasheets.

## 1. Say where the segments are measured to

**For all cable connectors of the project.**

- In the editor, open **Settings > Project**. For *Segments are measured to*, select **rear** or **mating face**. This is one undo step. The setting is off in a read-only project and when a release froze the value.
- On the command line:

  ```
  harness-design-studio settings DIR --set model.length_reference=face
  ```

**For one cable connector.**

- In the editor, select the cable connector. In the Inspector, set **Lengths measured to**: *the project's (face)*, *rear* or *face*. This is one undo step. It also works on a harness that Generate made, and Generate keeps the choice. It is off for a released harness.
- From a file, use a table of cable ends with `import-build-data` ([enter the build data](enter-the-build-data.md#3a-cable-ends-and-shield-ends-since-500)):

  ```
  Connector,Lengths to
  W002-P2,rear
  ```

  The value `project` gives a connector back to the setting of the project.

## 2. Give the parts their depths

**In the editor.**

1. Select a connector part or a backshell part.
2. In the Inspector, type the **Depth (mm)**, for example `22` or `25,5`.
3. Click **Set**. This is one undo step.

An empty field removes the depth. The tool refuses a change while a released harness uses the part. A part of a different category has no depth.

**From a file.** `import-parts` reads a column *Depth (mm)* (also *Depth* or *Connector depth*) in millimetres. It refuses a row with a depth on a part that is not a connector or a backshell.

```
part number,manufacturer,description,category,approval status,Depth (mm)
EX-MICROD-25-M,Example Ltd,Micro-D 25 plug (example),connector,Approved,22
EX-BACKSHELL-25,Example Ltd,Backshell for a 25-way Micro-D (example),backshell,Approved,30
```

```
harness-design-studio import-parts DIR parts.csv --approved Approved --dry-run
```

`--approved Approved` tells the tool what the value `Approved` means. The tool does not guess an approval ([import data](import-data.md#approved-parts-list)).

A backshell counts only when it is an accessory of kind backshell on the connector. Its part must have a depth ([enter the build data](enter-the-build-data.md#3-accessories)). If a backshell has no part, the depth of that end is not known.

## 3. Generate and read the lengths

1. Generate again.
2. Show how the tool made the length of a wire, for example `W001-001` of the practice project:

   ```
   harness-design-studio explain DIR W001-001
   ```

   ```
   Wire W001-001. Length: 1.28868 m
     Equation: L = sum of the routing segments between its connectors − depth of each face end + 2 × service loop (× (1 + take-up of twisting) for a twisted construction) + cut allowance
     Inputs:
       Segment W001-L1 = 1.2 m   [routing segment W001-L1 of harness W001]
       Depth of part EX-MICROD-9-M (W001-P1, measured to its face) = 18 mm   [part EX-MICROD-9-M: depth_mm]
       Depth of backshell part EX-BACKSHELL-MICROD (W001-P1, backshell W001-A1) = 30 mm   [part EX-BACKSHELL-MICROD: depth_mm]
       Depth of part EX-MICROD-9-M (W001-P2, measured to its face) = 18 mm   [part EX-MICROD-9-M: depth_mm]
       Service loop = 0.05 m   [config/generation.json: service_loop_m]
     Steps:
       Path through the segments: 1.2 = 1.2 m
       Path from rear to rear: 1.2 − 0.066 = 1.134 m
       Service loops, one at each end: 2 × 0.05 = 0.1 m
       Take-up of twisting (twisted_pair): 1.234 × 0.02 = 0.02468 m
       Cut allowance: 0.03 = 0.03 m
       Generated length: 1.134 + loops + take-up + allowance = 1.28868 m
   ...
   ```

Both ends of W001-001 are face ends. The tool subtracts 18 + 30 mm at W001-P1 and 18 mm at W001-P2: 0.066 m in total. It then adds the service loops, the take-up of twisting and the cut allowance of the length model.

The face end changes only the lengths that the tool calculates from the segments. A length that you typed on a wire, or a length locked against Generate, does not change. A pin current, a check of a device or the place of a shield end does not change a length.

## What the checks say

- **A face end without a depth.** `check` gives a warning, one line for each connector. The wires at that end have no length. This is the warning when the part EX-MICROD-15-M of the practice project has no depth:

  ```
  WARNING length_depth_missing: W002-P1 is measured to its face, but part EX-MICROD-15-M has no depth (library: depth_mm), so the wires there have no length
  ```

  Click the finding in the Problems list. The Inspector of that cable connector opens, with *Lengths measured to* and its part.
- **Segments that are shorter than the depths.** The tool subtracts the depths from the segments of a wire. If the segments are not longer than the depths, the length is not known (`length_below_depth`).
- Both are warnings of `check`. The design rule check gives them as `model-inconsistent`. There is no new design rule: *Rules run* is still 43.

## What the written files show

- The length note gets a fifth sentence. The length note is in the build workbook (*Start here*, *Cut list*, *Production*, *Routing*) and in the harness plan. In the practice project, the sentence is: *The segments run to the mating face of each connector (model.length_reference), but at W002-P2; the depth of the connector and its backshell is taken off each wire.* The headings *rear to rear* do not change, because the lengths are still from rear to rear.
- For a harness with a branch point, `segments.csv` and the *Segments* and *Routing* sheets mark a face end, for example `W001-P1 (face)`.
- In the drawing, the caption of the connector says *lengths to the face*.
- `system/export.json` holds `length_to` on the cable connectors that have it and `depth_mm` on the parts, with the unit in `field_units`.
- A project without a face end writes the same files as before.

## Older versions of the tool

A 4.x tool opens a project of format 5 read-only. It sets aside each harness that has a `length_to` and each part that has a `depth_mm` as a damaged file (*Extra inputs are not permitted*). Its commands then refuse the project.

The upgrade to format 5 writes no `length_to`. If your team measured lengths to the face before 5.0.0, read the length note after the upgrade, and set the setting yourself.

## Common mistakes

- **You expect a default depth.** There is no default. Give a depth to each connector part, and to each backshell on a face end.
- **A backshell without a part on a face end.** Its depth is not known, so the wires at that end have no length. Select its part in the **Accessories** tab.
- **You measure to the face two times.** A length that does not include the connectors is a length to the rear. Keep the setting at *rear*.
- **You set the face on a released harness.** The tool refuses it. Start a new version first ([change a released harness](change-a-released-harness.md)).

Next: [wire length](../models/wire-length.md), [enter the build data](enter-the-build-data.md), [branching harnesses](branching-harnesses.md)

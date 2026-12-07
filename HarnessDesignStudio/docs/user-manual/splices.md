# Splices

This page tells you how to join several wires inside a harness with a splice. An example is a power line from one device to two other devices. The page tells you what a splice is and how to add one. It also tells you what the checks say, and what the outputs and the harness plan show.

**Examples** (practice projects): `harness-design-studio new practice --template splice-by-hand` makes a finished example: a power line, drawn by hand, from PCDU1 to OBC1 and TTC1 through two splices; `--template splice-from-connection` makes a connection with a junction, and its harness gets its splices, with pin currents.

What each output file holds for a splice: [`OUTPUTS.md`](../OUTPUTS.md#a-splice).

## Contents

- [What a splice is](#what-a-splice-is)
- [Before you start](#before-you-start)
- [1. Bring in a splice part](#1-bring-in-a-splice-part)
- [2. Add a splice and splice a wire](#2-add-a-splice-and-splice-a-wire)
- [3. Delete a splice](#3-delete-a-splice)
- [What the checks say](#what-the-checks-say)
- [What the written files show](#what-the-written-files-show)
- [Read a splice: routing and explain](#read-a-splice-routing-and-explain)
- [Older versions of the tool](#older-versions-of-the-tool)
- [What the tool cannot do](#what-the-tool-cannot-do)
- [Common mistakes](#common-mistakes)

## What a splice is

- A **splice** is a joint inside a harness. In the project, it is a connector of the harness with the role `splice`. Its part is a library part of the category `splice`. A splice does not plug into a device connector.
- Each pin of a splice is a **node**. A node joins all the wires that end on it.
- A **net** is the set of pins that the wires of a harness join, through all the splices on the way. The pins of a net that are not on a splice are its **ends**. A technician can probe the ends.
- A splice is a node of the routing tree, as a connector is. A segment can end at a splice. The wires get their lengths from the segments ([branching harnesses](branching-harnesses.md#branch-points-and-segments)).
- Generate makes no splice. You add a splice to a harness that you drew ([build a harness by hand](build-a-harness-by-hand.md)). You cannot add a splice to a harness that Generate made, or to a harness made from a connection.
- A harness made from a connection gets its splices from the connection: one splice for each junction (one pin paired with more than one pin). You select the splice part at **Create harness** ([connect two connectors](connect-two-connectors.md#a-junction-one-pin-to-several-since-500)). The outputs on this page apply to that harness too.

## Before you start

- The project is in the current format (format 5). If the project is in an older format, upgrade it one time ([upgrade a project](upgrade-a-project.md)).
- You have a harness that you drew, with its cable connectors. The example `splice-by-hand` has such a harness: **Power Y**, `W001`, from `PCDU1-J01` to `OBC1-J01` and `TTC1-J01`.
- The harness is not released. A released harness is locked. Start a new version first ([change a released harness](change-a-released-harness.md)).

## 1. Bring in a splice part

The tool has no splice part of its own. The templates hold one example row, `splice-parts-EXAMPLE.csv`. It is not a real part: replace it with the part that your project uses. The number of pins of a splice part is its number of nodes.

1. Copy the templates:

   ```
   harness-design-studio templates tpl
   ```

2. Import the splice part:

   ```
   harness-design-studio import-parts wheel-link tpl/splice-parts-EXAMPLE.csv --pending Review
   ```

   ```
   Read 1 row(s) of approved parts from splice-parts-EXAMPLE.csv (sha256 <hash>).
   Columns read: part number -> part_number, manufacturer -> manufacturer, description -> description, category -> category, pin count -> pin_count, approval status -> approval
   row 2: OK added EX-SPLICE-1
   1 part(s) ready, 0 row(s) with problems.
   Imported 1 part(s). Project parts library (version 0), source: splice-parts-EXAMPLE.csv (sha256 <hash>), date: not recorded.
   Import record: parts:splice-parts-EXAMPLE.csv written to imports/records.json.
   ```

The library keeps splice parts in `library/splice.json`. This file is there only when the library has a splice part.

## 2. Add a splice and splice a wire

**In the app:**

1. Open the **Harness** tab (**Drawings** on the rail, Ctrl+2) and select the harness. Under the **Routing** table, the **Splices** list shows one row for each node of each splice. The columns are **Splice**, **Node**, **Part**, **Joined by** (crimp, solder, or empty) and **Wires**.
2. Select the part in **Splice part** and click **Add splice**. The splice gets the next free ID, for example `W001-X1`, with one node, node 1.
3. Draw the wire from the first cable connector to the second in the **Edit wire** tab, as for all wires.
4. Select the wire in the wire table. Select node 1 of the splice in the **Splices** list. Click **Splice this wire**.
5. The tool cuts the wire in two at the node. The first wire now ends on the node. A new wire goes from the node to the old end of the wire. It has the same signal, gauge, part and colour.
6. Draw a wire from the node to the third cable connector (**New wire** in **Edit wire**, with the splice and node 1 as one end). A node can have as many wires as necessary.

- If the wire has its own length, the tool refuses to splice it. Clear the length first. Each piece then gets the length of its path.
- Each step is one undo step and goes into the change journal.
- To set how a node is joined (crimp or solder), use the termination of the pin in the **Connectors** tab.

The example `splice-by-hand` shows the result. Each splice has one node with three wires.

The app steps come from the code of the program. Nobody did them on a screen.

## 3. Delete a splice

1. Select a node of the splice in the **Splices** list.
2. Click **Delete splice**.

- If a node has two wires, the tool joins them into one wire again.
- If a node has one wire, or three or more wires, the tool refuses. Delete or move the wires first.
- If a segment or an accessory names the splice, the tool refuses. The message names them. Delete or move them first.

## What the checks say

`validate`, `check` and the editor show these findings. They come from the integrity check of the project. In the **Problems** panel, the warnings show under the design rule *Model consistency* (`model-inconsistent`).

| Code | Kind | When |
| --- | --- | --- |
| `splice_unused` | warning | A node has no wire. |
| `splice_one_wire` | warning | A node has one wire, so it joins nothing. |
| `splice_signals_mixed` | warning | A node joins wires of different signals. |
| `splice_stub` | warning | The harness file has an entry of the old list `splices`. No tool reads this list. The tool keeps the entry. |
| `splice_mated` | error | A splice says that it mates with a connector. A splice does not plug into a connector. |
| `splice_in_generated_harness` | error | A splice is in a harness that Generate makes. Generate would replace it. |

The design rule *Several wires on one pin* (`pin-shared`) does not look at the nodes, because a splice joins its wires there. The independent check of the harnesses counts one connection of an interface for each pair of ends of a net.

## What the written files show

A splice changes only the files of its harness. All harnesses without a splice keep the same files, byte for byte.

- **Tests** (`tests.csv` and the *Tests* sheets): one continuity test for each pair of ends of a net through a splice, and one isolation test for each net. These tests replace the tests of its wires. The example `splice-by-hand` gives:

  ```
  T001,continuity,W001-P1.1,W001-P2.1 via W001-X1,continuous,TBD (placeholder),,W001-001;W001-002
  T002,continuity,W001-P1.1,W001-P3.1 via W001-X1,continuous,TBD (placeholder),,W001-001;W001-003
  T003,continuity,W001-P2.1,W001-P3.1 via W001-X1,continuous,TBD (placeholder),,W001-002;W001-003
  ...
  T007,isolation,W001-P1.1 + W001-P2.1 + W001-P3.1,all other nets and shields,isolated,TBD (placeholder),TBD (placeholder),W001-001;W001-002;W001-003
  ```

- **Wire list:** the last column, *Via*, gives the splices of the net of the wire.
- **Pinouts:** a splice shows as a connector of the role `splice`.
- **Labels:** a splice has no label.
- **BOM:** the splice part is a line of the BOM.
- **Mass:** the mass of a splice counts only with the mass model `full_bom`.
- **Build workbook:** the *Connectors* sheet has one block for each splice, under the heading *Splices: each node joins the wires listed on it*. Each node has one row with its wires, the end of each wire and how it is joined.
- **Drawing** (with `--drawings`): a splice is a small bar with one dot for each node. It is not a connector table.
- **Harness plan** (with `--harness-plan`, [export the harness plans](export-the-harness-plans.md#a-harness-with-splices)): the tool finds the two ends of the plan through the splices. A row lists each far pin that its wire goes to through a splice. The wires after a splice are under *Further wires*.

`verify --outputs` calculates the nets with its own code and checks each of these files.

## Read a splice: routing and explain

`routing` lists the splices of a harness with the wires on each node. With `--json`, the key is `splices`.

```
harness-design-studio routing practice W001
```

```
...
Splices (nodes of the routing tree; the wires each node joins):
  W001-X1 (EX-SPLICE-1)
    node 1, crimp: W001-001, W001-002, W001-003
  W001-X2 (EX-SPLICE-1)
    node 1, crimp: W001-004, W001-005, W001-006
```

`explain` shows the nets of a splice. The first line is:

```
harness-design-studio explain practice W001-X1
```

```
Splice W001-X1 of harness W001. The nets of the splice: node 1: W001-P1.1, W001-P2.1, W001-P3.1
```

## Older versions of the tool

A splice needs format 3 or later. A tool of version 2.x opens such a project read-only and changes nothing. Thus all the team must upgrade at the same time ([versions](versions.md)).

## What the tool cannot do

- **Generate makes no splice.** Draw the harness by hand.
- **No command-line edits of splices in a harness drawn by hand.** You add, use and delete such a splice in the app. The command line reads it (`routing`, `explain`, the checks, the outputs). `import-connections --create-harness --splice-part PART` makes the harness of a connection with a junction, with its splices ([`CLI.md`](../CLI.md#harness-design-studio-import-connections)).
- **The Inspector** shows a splice as a connector.
- **A kind of branch point, and backshells as their own objects** ([branching harnesses](branching-harnesses.md#what-is-not-in-230)).

## Common mistakes

- **Add splice is off, and the list says that the library has no splice part.** Import a part with the category `splice` ([step 1](#1-bring-in-a-splice-part)).
- **"W002 is made by Generate, which makes no splice."** Draw a harness for the joint ([build a harness by hand](build-a-harness-by-hand.md)).
- **"W001-001 has a length of its own".** Clear the length of the wire, then splice it. Each piece then gets the length of its path.
- **`splice_signals_mixed`.** Two signals meet at one node. Examine the wires: a node joins one signal.

Next: [branching harnesses](branching-harnesses.md), [export the harness plans](export-the-harness-plans.md), [export the outputs](export-the-outputs.md)

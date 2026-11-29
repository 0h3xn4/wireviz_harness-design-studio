# Branching harnesses

This page tells you how to make a harness that **branches**: one cable assembly with more than two connectors, where wires leave the main bundle at a branch point. Use it when one device connector serves many devices. Generate can make the harness, or you can draw it by hand.

**Examples** (practice projects): `harness-design-studio new practice --template branching-harness` makes four devices whose two generated harnesses branch at W001-B1 and W002-B2, with EXAMPLE segment lengths. `--template loose-cable-end` makes a cable drawn by hand with a new leg and a branch point.

The [worked example](#a-worked-example-on-the-command-line) is the test `tests/test_e2e_branching.py`.

## Contents

- [When a harness branches](#when-a-harness-branches)
- [Branch points and segments](#branch-points-and-segments)
- [How lengths are measured](#how-lengths-are-measured)
- [1. Let Generate make the harness](#1-let-generate-make-the-harness)
- [A worked example on the command line](#a-worked-example-on-the-command-line)
- [2. Enter the lengths](#2-enter-the-lengths)
- [3. Draw the tree of a harness by hand](#3-draw-the-tree-of-a-harness-by-hand)
- [4. Add a leg](#4-add-a-leg)
- [5. Join two harnesses into one](#5-join-two-harnesses-into-one)
- [Move a branch point on the diagram](#move-a-branch-point-on-the-diagram)
- [Shields across a branch](#shields-across-a-branch)
- [The warnings](#the-warnings)
- [What the written files show](#what-the-written-files-show)
- [Read the tree: routing and explain](#read-the-tree-routing-and-explain)
- [Older versions of the tool](#older-versions-of-the-tool)
- [What is not in 2.3.0](#what-is-not-in-230)
- [Common mistakes](#common-mistakes)

## When a harness branches

- One device connector connects to many far devices. A connector takes one plug, so the wires start in one plug and split on the way.
- Two devices on one side connect to two devices on the other side, and the wires run together most of the way (*DEV2 + DEV3 to DEV1 + DEV4*).
- You drew a cable and want a second cable from the same plug.

## Branch points and segments

A harness that branches has a **routing tree** in its harness file:

- A **branch point** is where wires leave the main bundle. It has an ID such as `W001-B1` and a name such as *Branch X*.
- A **segment** is the bundle between two nodes. A node is a connector of the harness or a branch point. A segment has an ID such as `W001-L3` and a length.
- The segments make a **tree**: one path between two connectors. The app does not let you close a loop; the design rule `segment-loop` reports a loop in a file that you edited.
- The trunk is the segment between the two branch points.

A wire runs from pin to pin along the path of segments. No wire ends at a branch point.

## How lengths are measured

- A segment is measured from the **rear of a connector** (where the wires leave the connector body or its backshell) to the **centre of a branch point**, or between the **centres of two branch points**.
- The length of a wire is its own length, if it has one. Else it is the sum of the segments on its path.
- Generate adds service loops to each wire that it makes (`service_loop_m` in `config/generation.json`; the number of loops is `service_loops_per_wire` in `config/model.json`, 2 by default; assumption `A-SERVICE-LOOP`). When `service_loop_m` is not set, it adds nothing. A wire of a harness that you drew gets no loops: set its length yourself.
- The segments that end at a cable connector can go to its **mating face**, for the project (`model.length_reference`) or for one connector (*Lengths measured to*). The tool then subtracts the depth of the connector part and of each backshell from each wire, so the wire length stays a length from rear to rear. With no depth, the wire has no length ([lengths to the face](lengths-to-the-face.md)).

Example (the worked example below): the wire from DEV1 to DEV2 runs along 0.3 m from DEV1-J01 to *Branch X*, 1.5 m of trunk and 0.25 m from *Branch Y* to DEV2-J01. It is 2.05 m long.

## 1. Let Generate make the harness

The mode `per_connector_group` of `segmentation.mode` joins the harnesses that plug into one device connector into one harness that branches: one plug on each device connector, a branch point on an end with more than one connector, a trunk and a segment to each plug ([how links become harnesses](generate-harnesses.md#how-links-become-harnesses)). Example: a 21-pin Micro-D with RS-422, RS-485 and CAN to three devices gets one harness with one plug, one branch point and four segments.

**Which projects use it:**

- A new project starts with `per_connector_group`: `new FOLDER`, **File > New project** (the empty project) and `create_project` of the scripting interface. The examples `branching-harness` and `names-and-ports` also use it.
- A project made before 2.4.0 and most examples (for example `first-steps`, `minimal-satellite` and `small-satellite`) keep `per_connector_pair`: one harness for each pair of device connectors. The tool never changes the mode of a project by itself.

**In a project with `per_connector_pair`**, a device connector with links to many far connectors gets one plug for each harness. After **Generate**, the app tells you one time: *OBC-J01 has the plugs of several harnesses (W001, W002 and W003), and a connector takes one plug.*

- Click **Make one harness that branches** (one undo step), then **Generate again**. Or close the notice to keep `per_connector_pair` (the app remembers this on this computer).
- The warning in the **Problems** panel has **Use per_connector_group**, which opens Settings at the choice.

**To set the mode in the app:** in **Settings > Project**, set **How interfaces are grouped into harnesses** to **Per connector group** (one undo step), then click **Generate**.

**On the command line:**

```
harness-design-studio settings DIR --set segmentation.mode="per_connector_group"
harness-design-studio generate DIR
```

What Generate does:

- **It finds the two ends** by a walk from the first connector in ID order. The first connector is end X, the connectors that it is wired to are end Y, and so on. The harness gets the name of its ends: *DEV1-J01 + DEV4-J01 to DEV2-J01 + DEV3-J01*. An end with more than one connector gets a branch point, *Branch X* or *Branch Y*.
- **It keeps your drafts.** The harness with the lowest ID keeps its ID and plug numbers, and the other drafts of the group go. Locked wires, labels, notes, strip lengths and edited cable connectors move to it. The warning `locked_data_lost` names what cannot move.
- **It does not join a ring** of three connectors. Generate gives the warning `branch_not_built`. Draw that harness by hand.
- **It never joins the nominal and the redundant chain, or a released harness.** A new interface on the connector of a released harness keeps the warning `box_connector_shared`.
- A project with no shared connector gets the same harnesses in the two modes.

`explain DIR W001` tells why the interfaces share the harness ([read the tree](#read-the-tree-routing-and-explain)). The assumption `A-SEGMENT-MODE` and [the model page of the segmentation](../models/segmentation.md#one-harness-that-branches) describe the mode.

## A worked example on the command line

The harness *DEV2 + DEV3 to DEV1 + DEV4*: four devices, each with one connector with two RS-422 ports. DEV2 and DEV3 each connect to DEV1 and to DEV4.

1. Make a blank project and import the four pinouts. The file `dev.csv` holds one connector J1 with the ports RS422_1 on pins 1-4 and RS422_2 on pins 5-8 ([a connector with several ports](define-a-device.md#a-connector-with-several-ports-since-210)). To show a project with the older mode, this example first sets `per_connector_pair`:

   ```
   harness-design-studio new branching --template blank
   harness-design-studio settings branching --set segmentation.mode="per_connector_pair"
   harness-design-studio import-pinout branching dev.csv --device DEV1 --new-device "Device 1" --subsystem avionics --default-part EX-MICROD-25-F --gender female
   ```

   Do the same for DEV2, DEV3 and DEV4. Then, in the app, connect DEV2 to DEV1, DEV2 to DEV4, DEV3 to DEV1 and DEV3 to DEV4 with RS-422 (Guided mode selects the connector and the port of each).

2. Generate in `per_connector_pair`. Each connector gets two plugs, and Generate gives four warnings:

   ```
   $ harness-design-studio generate branching
   warning: [box_connector_shared] DEV1-J01 has more than one cable plug on it: W001-P1 (W001), W002-P1 (W002). A connector takes one plug. For one harness with one plug on it, put the far devices in one zone and set segmentation.mode to per_zone_pair, use different connectors, or set segmentation.mode to per_connector_group for one harness that branches.
   ...
   4 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   4 interfaces and 16 wires checked: 0 error(s)
   ```

3. Set the mode and generate again. W001 takes the place of the other three drafts:

   ```
   $ harness-design-studio settings branching --set segmentation.mode="per_connector_group"
   1 value(s) set.
   $ harness-design-studio generate branching
   0 added, 1 changed, 0 unchanged, 3 removed, 0 frozen (released); 0 locked pin(s) kept
   4 interfaces and 16 wires checked: 0 error(s)
   ```

4. Examine the tree. Each segment lists the wires through it:

   ```
   $ harness-design-studio routing branching W001
   Harness W001: DEV1-J01 + DEV4-J01 to DEV2-J01 + DEV3-J01
   It branches at 2 branch points and has 5 segments.

   Segments (from, to, length, where the length came from; the wires through it):
     W001-L1: W001-B1 (Branch X) to W001-B2 (Branch Y), no length, not set
       16 wires: W001-001, W001-002, W001-003, W001-004, W001-005, W001-006, W001-007, W001-008, W001-009, W001-010, W001-011, W001-012, W001-013, W001-014, W001-015, W001-016
     W001-L2: W001-P1 (DEV1-J01) to W001-B1 (Branch X), no length, not set
       8 wires: W001-001, W001-002, W001-003, W001-004, W001-009, W001-010, W001-011, W001-012
     W001-L3: W001-P3 (DEV4-J01) to W001-B1 (Branch X), no length, not set
       8 wires: W001-005, W001-006, W001-007, W001-008, W001-013, W001-014, W001-015, W001-016
     W001-L4: W001-P2 (DEV2-J01) to W001-B2 (Branch Y), no length, not set
       8 wires: W001-001, W001-002, W001-003, W001-004, W001-005, W001-006, W001-007, W001-008
     W001-L5: W001-P4 (DEV3-J01) to W001-B2 (Branch Y), no length, not set
       8 wires: W001-009, W001-010, W001-011, W001-012, W001-013, W001-014, W001-015, W001-016

   Branch points (the connectors beyond it, by segment):
     W001-B1 (Branch X)
       W001-L1: W001-P2, W001-P4
       W001-L2: W001-P1
       W001-L3: W001-P3
     W001-B2 (Branch Y)
       W001-L1: W001-P1, W001-P3
       W001-L4: W001-P2
       W001-L5: W001-P4

   Segments without a length: W001-L1, W001-L2, W001-L3, W001-L4, W001-L5.
   ```

5. Import the lengths that you measured on the mock-up, in millimetres. Generate again to give the lengths to the wires:

   ```
   $ cat lengths.csv
   harness,segment,length
   W001,W001-L1,1500
   W001,W001-L2,300
   W001,W001-L3,450
   W001,W001-L4,250
   W001,W001-L5,350
   $ harness-design-studio import-lengths branching lengths.csv --unit mm
   ...
   row 2: OK W001 / W001-L1: 1500 mm = 1.5 m
   ...
   5 length(s) ready, 0 row(s) with problems.
   $ harness-design-studio generate branching
   0 added, 1 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   ```

6. Export and check the files:

   ```
   $ harness-design-studio export branching
   27 files written to branching/outputs (model <hash>).
   $ harness-design-studio verify branching --outputs
   4 interfaces and 16 wires checked: 0 error(s)
   ```

   `branching/outputs/harnesses/W001/segments.csv` holds the tree (after the two lines of the stamp):

   ```
   Segment,From,To,Length (m),Number of wires,Wires
   W001-L1,W001-B1,W001-B2,1.5,16,W001-001;W001-002;W001-003;W001-004;W001-005;W001-006;W001-007;W001-008;W001-009;W001-010;W001-011;W001-012;W001-013;W001-014;W001-015;W001-016
   W001-L2,W001-P1,W001-B1,0.3,8,W001-001;W001-002;W001-003;W001-004;W001-009;W001-010;W001-011;W001-012
   W001-L3,W001-P3,W001-B1,0.45,8,W001-005;W001-006;W001-007;W001-008;W001-013;W001-014;W001-015;W001-016
   W001-L4,W001-P2,W001-B2,0.25,8,W001-001;W001-002;W001-003;W001-004;W001-005;W001-006;W001-007;W001-008
   W001-L5,W001-P4,W001-B2,0.35,8,W001-009;W001-010;W001-011;W001-012;W001-013;W001-014;W001-015;W001-016
   ```

A second Generate changes no file, and a second export writes the same bytes. The plug numbers come from the kept draft (W001 had W001-P1 on DEV1-J01 and W001-P2 on DEV2-J01). In a project that has the mode before its first Generate, the plugs are numbered in the order of the ends.

## 2. Enter the lengths

Enter a segment length in one of three ways:

- **Import a table** of harness, segment and length: **File > Import > Import segment lengths…**, or `import-lengths` ([import data](import-data.md#segment-lengths)). Then generate again.
- **Type it in the Routing table:**
  1. In the **Drawings** area, open the **Harness** tab of the harness.
  2. Under the wire table, find **Routing**: one row for each segment (segment, from, to, length, wires) and one row for each branch point (name, segments, lengths).
  3. Double-click a length, type it in metres and press Enter. Each length is one undo step. An empty cell removes the length. A segment with no length shows *to fill in*.
- **Edit the harness file** (`length_m` of the segment).

- On a generated harness, Generate keeps an entered or imported length by the two ends of its segment. A warning names a length whose segment is gone.
- A released harness locks its segments until a new version.
- `routing` and `explain` tell where each length came from: *imported from lengths.csv, row 2*, *entered*, *not set*, and *kept by Generate*.

## 3. Draw the tree of a harness by hand

A harness that you made ([build a harness by hand](build-a-harness-by-hand.md), or a cable that you drew on the diagram) gets its tree in the **Routing** table of its **Harness** tab:

| Button | What it does |
| --- | --- |
| **Add branch point** | Adds a branch point with the next free ID (`W001-B1`) and the name *Branch 1*. |
| **Add segment…** | Select the two nodes (**From** and **To**: a connector or a branch point of this harness) and, if you know it, the **Length (m)**. The window refuses a segment that closes a loop, and tells why. |
| **Rename…** | Gives the selected branch point another name. Two branch points of one harness cannot have the same name. |
| **Delete** | Deletes the selected segment, or the selected branch point with its segments. It refuses a branch point on the only path of a wire, and names the wires. |

Each is one undo step. A generated harness does not show these buttons: Generate makes its tree again each time, so only its lengths are yours. Click a branch point in the table to see it in the **Inspector**: its harness, its segments and their lengths.

## 4. Add a leg

A **leg** is a new branch from a plug that your harness has.

1. On the diagram, push on a port that a harness you drew plugs into.
2. Drag a cable to empty ground. The cable becomes a **new leg of that harness**: a new loose end, with one wire from each pin of the plug that has a signal and no wire.
3. If a leg already leaves the plug, the tool adds a branch point next to it. The old leg moves to the branch point and keeps its length. The new leg runs from the branch point to the loose end.
4. Plug the loose end into a port, or give it a connector part ([loose end](build-a-harness-by-hand.md#a-cable-with-a-loose-end)).

This is one undo step. The message says *A new leg of W001: the loose end W001-P3 from DEV2-J01. Choose its part, or plug it in.*

The tool refuses, with the reason:

- A plug with no free pin with a signal: *W001-P1 has no free pin with a signal for a new leg. Choose the pins.*
- A pin that has a wire. Two wires on one pin need a splice ([splices](splices.md)).
- A port of a harness made from a connection or by Generate (the connection or Generate owns its pairs), and a port with the plugs of many harnesses. Such a port refuses a second cable.

## 5. Join two harnesses into one

Two harnesses that you drew and that plug into the same device connector give that connector two plugs, and the warning `box_connector_mated_twice`. To join them:

- In the **Problems** panel, click **Join into one harness** on the warning (the row menu of the Problems list has the same entry), or
- On the diagram in Expert mode, right-click the device connector or a plug on it, and select **Join into one harness…**. The window asks which other harness joins the one that you clicked.

The harness with the lowest ID (Problems panel) or the harness that you clicked (diagram) stays. The two plugs on the shared connector become one, and all other contents of the other harness move over with their IDs. The tool deletes the other harness and keeps its notes. The join is one undo step.

The tool refuses the join, with the reason, when:

- the two harnesses wire the same pin of the shared connector,
- the two plugs have different parts (give them the same part first),
- the harnesses share no device connector, or more than one (that closes a loop),
- one of them is generated, made from a connection, or released,
- the harness to delete has a release history.

## Move a branch point on the diagram

The diagram draws a harness that you drew from its first plug, through each branch point, to its other ends. A branch point is a small diamond with its name, at the middle of the connectors that it joins. Drag it to move it. The lines of its harness follow. A move changes no written file.

The position is the mark `branch:<branch point ID>` in `diagram/marks.json` ([file format](../FILE_FORMAT.md#branching-harnesses-230-format-2-unchanged)), outside the model hash. `merge-fix` renames it with its harness ([use Git and CI](use-git-and-ci.md)).

## Shields across a branch

A shield group (a twisted pair, a shielded pair, an overall shield) has two ends, A and B. It runs between **two connectors**.

- A group whose wires all run between the same two connectors keeps this meaning through branch points: the shield runs the full path.
- A group whose wires end on **different far connectors** would have more than two ends. **Group** in the **Edit wire** tab refuses it: *W001-001 and W001-005 end on different connectors (DEV1-J01, DEV4-J01); a shield group runs between two connectors.*
- Such a group in a file that you edited by hand gives the warning `shield_across_branch`.

Generate makes only groups of one interface, which has two ends.

## The warnings

Three integrity warnings examine the tree. They are warnings, not errors: the project opens and each edit works. The design rule `model-inconsistent` reports them, so they show in the **Problems** panel and in `drc`.

| Warning | Meaning | What to do |
| --- | --- | --- |
| `segment_tree_split` | A harness with branch points has segments that do not reach each connector. The wires to a connector that is not reached have no length. | Add the missing segment. |
| `branch_point_unused` | A branch point has fewer than two segments. | Join it to the tree, or delete it. |
| `shield_across_branch` | The wires of a shield group end on different connectors. | Split the group, one for each far connector. |

`box_connector_mated_twice` and `box_pin_wired_twice` stop when you join the plugs.

## What the written files show

Only a harness with one or more branch points gets the files and sheets below. A straight harness does not. The full list: [Outputs](../OUTPUTS.md#a-harness-that-branches).

| Output | Contents |
| --- | --- |
| `harnesses/<ID>/segments.csv` | One row for each segment: segment, from, to, length in metres (empty when not set), number of wires and the wires. |
| Sheet *Segments* of `<ID>.xlsx` (the last sheet) | The same rows. |
| Sheet *Routing* of the build workbook `<ID>_build.xlsx`, after *Cut list* | One row for each segment, with the length or *to fill in* on an amber cell, then one row for each branch point with the connectors beyond it on each segment. **Start here** lists the sheet. A segment with no length also shows as *Wires without a length*. |
| The drawing (with `--drawings`) | A routing sketch of the tree, up to 14 nodes, and the segments with their lengths. |

The wire list, pinouts, labels, bill of materials, mass and tests stay the same. With no splice, each wire runs pin to pin, so the tool makes one continuity test and one isolation test for each wire.

`verify --outputs` calculates the rows again and reports `out_routing` when a cell, a sheet or a `segments.csv` is wrong, missing or extra. The export of the example `flatsat` writes six `segments.csv` files.

## Read the tree: routing and explain

| Command | What it shows |
| --- | --- |
| `harness-design-studio routing DIR HARNESS` | The tree ([the worked example](#a-worked-example-on-the-command-line)). It changes nothing. A harness with no branch point shows its segments and says that it does not branch. `--json` gives each segment with `id`, `from`, `to`, `length_m`, `source`, `kept_by_generate`, `source_text` and `wires`, then the branch points and their sides, the segments with no length and the wires with no single path ([CLI](../CLI.md)). |
| `harness-design-studio explain DIR W001-L1` | A segment: its two nodes, its length and where it came from, and the wires through it. |
| `harness-design-studio explain DIR W001-B2` | A branch point: for each of its segments, the connectors beyond it. |
| `harness-design-studio explain DIR W001-001` | The path of a wire: *Path through the segments: 0.3 + 1.5 + 0.25 = 2.05 m*. |
| `harness-design-studio explain DIR W001` | Why the interfaces share the harness: *IF-001, IF-002, IF-003 and IF-004 share a harness because they plug into DEV1-J01, DEV2-J01, DEV3-J01 and DEV4-J01; mode per_connector_group; ends X: DEV1-J01, DEV4-J01, Y: DEV2-J01, DEV3-J01*. |

The equations: the model page [wire length](../models/wire-length.md#segments-and-branch-points).

## Older versions of the tool

- Projects are in format 5. A tool older than 5.0.0 opens them read-only, so all of the team must use 5.0.0 or later ([upgrade a project](upgrade-a-project.md)).
- When you upgrade a project, nothing changes on open or on Generate. A harness with two plugs on one connector stays as it is until you set `per_connector_group` or join the harnesses.
- What tools older than 2.3.0 did with branching harnesses: [`CHANGELOG.md`](../../CHANGELOG.md).

## What is not in 2.3.0

The tool cannot do these yet:

- **A kind of branch point** (a breakout, a boot, a transition) and **backshells** as their own objects. Enter a boot or a transition at a branch point as an accessory of the harness, with its position in words (*at W001-B1*).
- **A shield or a jacket that ends at a branch point.** This needs a list of the segments that it covers, which is a new field of the file format.
- **Joining in `per_unit_pair` and `per_zone_pair`.** These modes keep their warning when the interfaces of one connector fall into two groups.
- **Labels for the legs** (*to STR2-J01* at the branch).
- **Command-line versions of the edits.** Edit the tree, the legs and the join in the app.

Splices are a node of the routing tree, as a connector is ([splices](splices.md)). Without a splice, a joint can only be an inline connector with many wires on one pin; the design rule `pin-shared` reports it.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| The Routing table has no buttons. | Generate made the harness. Only its lengths are yours. To change its tree, select `per_connector_group` or change the design. |
| A wire has no length. | A segment on its path has no length, or the tree does not reach its connector (`segment_tree_split`). `routing` lists the segments with no length. |
| A dragged cable does not become a leg. | The port has the plugs of many harnesses, or of a harness made by Generate or from a connection. Join the harnesses first, or draw a new harness. |
| The imported lengths are gone after a change of the mode. | A change of the mode makes the drafts again. A length whose two ends changed cannot stay, and Generate names it. Import the lengths again after the first Generate in the new mode. |
| A colleague cannot save the project. | The tool of the colleague is older than 5.0.0 ([older versions](#older-versions-of-the-tool)). |

Next: [generate harnesses](generate-harnesses.md), [build a harness by hand](build-a-harness-by-hand.md), [export the outputs](export-the-outputs.md)

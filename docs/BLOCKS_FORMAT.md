# Block diagram format

A project of Harness Design Studio can have one block diagram: the file `system.blocks.yaml` in the project folder, next to the harnesses. A systems engineer writes in it what the system is made of and how its parts connect: "the OBC connects to the payload via RS422 for data, the payload connects to the PCDU via a 28 V power line". AIT engineers get that map and build one harness per link, the usual way.

The block diagram works at interface level. It holds blocks, subsystems and interfaces between blocks. It holds no connectors, no pins and no wires, and nothing in it is written into a harness. The connector and pin detail stays in the harnesses and their sidecars.

There is one block diagram per project, to keep it clean, clear and simple. Test setups (TVAC, EMC, Flatsat) are parts of the same diagram: their EGSE and facility blocks sit in their own subsystems. The command line and the Workbench find the file by its name in the project folder; you never pick it.

Draw, edit and use it on the **System** tab of the Workbench: **Block diagram** on the toolbar, or **Block diagram…** on the start card (see [Draw and edit on the System tab](#draw-and-edit-on-the-system-tab)). To check, list, draw, verify and compare it on the command line, see [harness-design-studio blocks](CLI.md#harness-design-studio-blocks). The example folder of the tool holds one: `src/hds/examples/system.blocks.yaml`, a small satellite and its TVAC setup.

## Contents

- [The file](#the-file)
- [blocks](#blocks)
- [subsystems](#subsystems)
- [Fold a subsystem](#fold-a-subsystem)
- [interfaces](#interfaces)
- [Redundant pairs](#redundant-pairs)
- [Places on the canvas](#places-on-the-canvas)
- [Right-angle or straight lines](#right-angle-or-straight-lines)
- [Your own types](#your-own-types)
- [Harness per model](#harness-per-model)
- [Requirement IDs](#requirement-ids)
- [Your own fields](#your-own-fields)
- [Lines a link must carry](#lines-a-link-must-carry)
- [A shield a link must have](#a-shield-a-link-must-have)
- [The check](#the-check)
- [Draw and edit on the System tab](#draw-and-edit-on-the-system-tab)
- [Rename a block, a connector or a harness](#rename-a-block-a-connector-or-a-harness)
- [Harnesses against the diagram](#harnesses-against-the-diagram)
- [Connect the dots: status and new harnesses](#connect-the-dots-status-and-new-harnesses)
- [From a link to its harness](#from-a-link-to-its-harness)
- [Ports: the connectors of a block](#ports-the-connectors-of-a-block)
- [One subsystem with its partners](#one-subsystem-with-its-partners)
- [Interfaces across a subsystem boundary](#interfaces-across-a-subsystem-boundary)
- [A PDF for a review](#a-pdf-for-a-review)
- [Changes since a revision](#changes-since-a-revision)
- [A picture of a highlight](#a-picture-of-a-highlight)
- [Import a changed list](#import-a-changed-list)
- [The list as JSON](#the-list-as-json)
- [JSON Schema](#json-schema)

## The file

```yaml
format: 1
title: Small satellite (EXAMPLE)
lines: right-angle
subsystems:
  Spacecraft: {}
  Avionics: {parent: Spacecraft}
  TVAC test setup: {}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, reqs: [REQ-OBC-001]}
  Payload: {type: flight, models: [FM, EM], subsystem: Spacecraft}
  PCDU: {type: flight, models: [FM, EM, QM], subsystem: Spacecraft}
  Bench power supply: {type: egse, subsystem: TVAC test setup}
interfaces:
- {id: IF-1, from: OBC, to: Payload, name: RS422 data nominal, type: data, reqs: [REQ-COM-012]}
- {id: IF-2, from: OBC, to: Payload, name: RS422 data redundant, type: data}
- {id: IF-3, from: PCDU, to: Payload, name: 28 V power, type: power}
- {id: IF-4, from: Bench power supply, to: PCDU, name: Bench power, type: power}
```

The file is strict, as the sidecar is: an unknown key, a value of the wrong kind or a key written twice is an error with the file, the line and the column. The file is not a WireViz file (it is not a `.yml` file), so WireViz never reads it.

| Key | Value | Meaning |
| --- | --- | --- |
| `format` | `1` | The version of the format. You must give it. A later change of the format raises it. |
| `title` | text | The title of the diagram. The drawing shows it at the top. |
| `lines` | `right-angle` or `straight` | How the interface lines are drawn. `right-angle`: horizontal and vertical runs that go around the blocks. `straight`: from block to block. Without the key, the lines are straight, so a file of an older version draws as before; a diagram that the Workbench creates starts with `right-angle`. See [Right-angle or straight lines](#right-angle-or-straight-lines). |
| `subsystems` | mapping | The subsystems, by name. See [subsystems](#subsystems). |
| `blocks` | mapping | The blocks, by name. See [blocks](#blocks). |
| `interfaces` | list | The interfaces between blocks. See [interfaces](#interfaces). |

Blocks and subsystems share one set of names: a block and a subsystem cannot have the same name. A name is a text that is not empty and has no spaces at its ends.

## blocks

A block is a device of the system: a flight box, an EGSE, a GSE or a facility item. The block name is the device name. It is the name that the harness connectors give in the sidecar field `mates_device`.

| Field | Value | Meaning |
| --- | --- | --- |
| `type` | name | The type of the device. You must give it. Shipped: `flight` (a flight unit), `egse` (electrical ground support equipment: a power supply, a communication interface tester), `gse` (other ground support equipment) and `facility` (an item of the test facility: a TVAC chamber, a chamber feedthrough). Any other name works too: give it a text, a colour and whether its blocks have models in [Your own types](#your-own-types). |
| `models` | list of names | The models of a device in the project, for example `[FM, EM]`. Each model once. Shipped: `FM`, `EM`, `QM`, `Flatsat`; add your own (`PFM`, `STM`) in [Your own types](#your-own-types). A block whose type serves every model (EGSE, GSE, facility) leaves `models` out. See [Harness per model](#harness-per-model). |
| `subsystem` | name | The subsystem that holds the block. Without it, the block is at the top of the diagram. |
| `library` | name | The device entry of the block in the connector library (`library devices`). It gives AIT the box connectors of the device. `blocks check` checks that the library has it. |
| `reqs` | list of requirement IDs | The requirements allocated to the device, for example `[REQ-OBC-001]`. See [Requirement IDs](#requirement-ids). |
| `fields` | mapping | The values of your own fields of the block, for example `{Part number: OBC-100, Power: 12.5}`. Its type says which fields it has. See [Your own fields](#your-own-fields). |
| `notes` | text | Free text. |
| `x`, `y`, `width`, `height` | numbers | The place of the block on the canvas. See [Places on the canvas](#places-on-the-canvas). |

## subsystems

A subsystem is a named frame around blocks and other subsystems. Subsystems nest to any depth (system > subsystem > unit group). A block or a subsystem is in at most one subsystem.

| Field | Value | Meaning |
| --- | --- | --- |
| `parent` | name | The subsystem that holds this subsystem. Without it, the subsystem is at the top of the diagram. A subsystem cannot be inside itself. |
| `notes` | text | Free text. |
| `folded` | `true` or `false` | `true`: the subsystem is drawn as one box, on the System tab and in the exported pictures (see [Fold a subsystem](#fold-a-subsystem)). Without it, or `false`, the frame is drawn with all it holds. |
| `x`, `y`, `width`, `height` | numbers | The place of the frame on the canvas; of a folded subsystem, the place of its box. |

A subsystem with no fields is `{}`.

### Fold a subsystem

A review board wants the system level first: the subsystems and the links between them, not every unit. A subsystem with `folded: true` is drawn as one box at the top left corner of its frame: its name, the number of blocks inside (*6 blocks inside*) and, when the lines show the harnesses, the worst state of its links (*1 problem*, else *3 links not built yet*; a problem also draws the border of the box in the problem colour). What it holds is not drawn, nor are the links between two blocks inside it. A link from a block inside it to a block outside ends at the box, and the links between the same two drawn items of one interface type are one line, named after the type and the count (*power (3 links)*) and drawn in the worst state of them. A subsystem inside a folded one is folded with it. The legend says what a folded box is.

The blocks and links of a folded subsystem stay in the plan as they are: `blocks check`, `blocks verify`, `blocks list`, the harnesses and their status are the same as for the unfolded diagram, and `blocks diff` does not count a fold as a change (it is a look, as the places are). The blocks inside keep their places and move with the box; when the subsystem unfolds, its frame grows round them again. The picture of one subsystem (`blocks export --subsystem`) draws that subsystem unfolded.

On the System tab, select one or more frames and choose **Fold** (in **Diagram > Fold**, the menu of a right-click on a frame, or the tick **Folded** in the side panel of a subsystem). **Unfold**, a double-click on the box or **Diagram > Fold > Unfold all** bring the frames back. Each is one undo step, saved at once. Nothing can be dropped into a folded box. The links between a folded box and one block are drawn as one line (*power (2 links)*): its tooltip names the links, and a click selects them all. A highlighted link behind a folded frame lights that line and the box. **Find** and a link that the Workbench shows (such as from the plan) unfold the frames that hide the item, as one undo step, and the status bar says which; **Check** lists the problems of every block, drawn or not, and names the folded subsystems.

## interfaces

An interface joins two blocks. One pair of blocks can have any number of interfaces, and a block can have interfaces with any number of other blocks. Two interfaces with the same name between one pair are two interfaces.

| Field | Value | Meaning |
| --- | --- | --- |
| `id` | text | The stable identifier of the interface, for example `IF-1`. You must give it, and each interface has its own. Letters, digits, `-`, `_`, `.` and `:`. Harness Design Studio gives a new interface the next free `IF-<n>`: one above the highest id of the diagram, of a Cut that a Paste can bring back, and of the ids that harnesses of the folder name in `harness.implements`, so a new link never takes the id that a harness builds; keep the id when you rename the interface, because a harness will refer to it. |
| `from`, `to` | block names | The two blocks. You must give them. They are two different blocks, not subsystems. The order does not matter for the harness. |
| `name` | text | The name of the interface, for example `RS422 data nominal` or `28 V power`. |
| `type` | name | The type of the interface. You must give it. Shipped: `data`, `power`, `discrete`, `analog`, `rf`, `other`; add your own (`optical`, `spacewire`, `pyro`) in [Your own types](#your-own-types). The drawing gives each type its colour and line pattern. |
| `redundant_with` | interface id | The other link of a redundant pair, for example `IF-7` on the nominal link when IF-7 is its redundant side. Give it on one of the two links; the pair is read both ways. See [Redundant pairs](#redundant-pairs). |
| `reqs` | list of requirement IDs | The requirements allocated to the interface, for example `[REQ-COM-012]`. See [Requirement IDs](#requirement-ids). |
| `fields` | mapping | The values of your own fields of the interface, for example `{Data rate: 2}`. Its type says which fields it has. See [Your own fields](#your-own-fields). |
| `notes` | text | Free text. |
| `route` | list of points | The bend points of its line on the canvas, for example `[[300, 120], [300, 240]]`. Used only when every block and subsystem has its place. With `lines: right-angle`, the points are joined by horizontal and vertical runs. |

Harness Design Studio puts no engineering values into the block diagram: currents, lengths and parts of a harness stay in the harness, its sidecar and the config folder. What your team keeps about a unit or an interface (part number, supplier, power, data rate) goes into [your own fields](#your-own-fields), as people type it; nothing judges it.

## Redundant pairs

A nominal and a redundant link (OBC-A to PCDU and OBC-B to PCDU) must not depend on one harness or one connector: one connector failure would take both sides out. The optional key `redundant_with` of an interface names the other link of the pair:

```yaml
format: 1
title: Redundant pair (EXAMPLE)
blocks:
  OBC-A: {type: flight, models: [FM]}
  OBC-B: {type: flight, models: [FM]}
  PCDU: {type: flight, models: [FM]}
interfaces:
- {id: IF-2, from: OBC-A, to: PCDU, name: 28V power nominal, type: power, redundant_with: IF-7}
- {id: IF-7, from: OBC-B, to: PCDU, name: 28V power redundant, type: power}
```

- The key on one of the two links is enough: the pair is read both ways. A link can be in more than one pair (a cold spare of each side).
- `blocks check` warns (`redundant-unknown`) when `redundant_with` names the link itself or an id that the diagram does not have.
- `blocks verify`, **Check** on the System tab and `drc --project` give the warning `redundant-shared` when both links of a pair are built in the same harness (for the same model), or pass the same box connector (`mates_connector`) of a block: `IF-2 / IF-7: IF-2 and IF-7 are a redundant pair and both pass PCDU J3 in W104 (FM)`. Nothing else is judged: no distance, segregation value or routing rule is added.
- On the System tab, select the two links and choose **Diagram > Link > Mark as redundant pair** (also in the menu of a right-click on a link), or choose the partner in **Redundant with** in the **Properties** of a link (**none** takes the pair apart). **Add copies…** has a tick *Mark the copied links as redundant with the original* (off by default). **Highlight > Redundant pairs** keeps the links of the pairs and their blocks as they are and draws the rest faint.
- When a link is deleted, the link that named it as its partner no longer does. Delete and Cut on the System tab say so in their question and in the status bar: `IF-14 is no longer marked as redundant (its pair IF-12 goes).` A pasted pair stays a pair of the pasted links; a pasted copy of a link is not paired with an original. The Paste after a Cut marks the pairs of the cut links again, where the partner is there and has no other pair.

A file without `redundant_with` is the same file as before; `format` stays `1`. (A Workbench older than 6.33 refuses a file that uses `redundant_with`, as it refuses any key it does not know.)

## Places on the canvas

A block or a subsystem can carry its place on the canvas: `x` and `y` (the top left corner) and `width` and `height`, in canvas units (pixels at 100 %). Give all four or none. The System tab of the Workbench writes them.

When every block and every subsystem has its place, the drawing uses the places as they are. Otherwise Harness Design Studio places all of them itself: each subsystem is a frame around what it holds, in rows. It tries a few orders of the items in each frame and keeps the one that leaves the fewest lines behind blocks and the shortest lines. The same file always gives the same drawing.

## Right-angle or straight lines

`lines: right-angle` draws each interface line with horizontal and vertical runs only, as on a systems engineering block diagram. Harness Design Studio finds the way of each line itself: one straight run when the two blocks face each other, else an L, a Z through the gap between them or a U around them, and, when each of those passes behind a block, a way along lanes beside the blocks. A line never passes behind a block when there is a way around it; it keeps off the names of the frames and does not run along another line or a border. Two lines never share a track: a run on the same line as a run of another line would read as one link with T-junctions, so the router moves it aside. Lines drawn through bend points of the file (`route`) are drawn where the points say; when two of them share a track, `blocks export` and **Check** on the System tab give a notice (*IF-1 and IF-2 share a line at …*) to move a block or a bend point. The ends of the lines on one side of a block are kept apart, and so are the lines between the same two blocks. The same file always gives the same drawing. `lines: straight` (or no `lines` key) draws each line straight from block to block, as before.

On the System tab, choose **Lines** in the **Properties** when nothing is selected, or tick **Diagram > Right-angle lines** (also in the menu of a right-click on empty ground). The choice is one undo step and is written at once (a value typed in the Properties without Enter is taken too when the Workbench closes or another project opens; a value that is refused keeps them open and says why); the canvas, **Export picture…**, **Copy as picture** and `blocks export` all follow it. It is a look of the whole diagram, not a part of the plan: `blocks diff` does not compare it.

**Line jumps.** Where two lines cross, one of them jumps over the other with a small half circle, so a crossing is never read as a junction of two links. This is so for right-angle and straight lines alike, on the canvas and in every exported picture. The horizontal run jumps over the vertical one (to the top of the page); a solid line jumps over a dashed or dotted one, whose gaps could hide the jump (a vertical jump bulges to the left). Two crossings close together on one run make one wider jump. Line labels keep off the crossings, so no label hides a jump. Lines that only meet at a block do not jump.

**Line labels.** A line label never covers a block or another label. It sits on its line where there is room. Where there is none, for example on a short line between two blocks side by side, it goes just above or below the line, clear of the blocks, on the side where no other line runs between the label and its own line. This is so on the canvas and in every exported picture.

## Your own types

The shipped block types, models, interface types, harness kinds, pin terminations and pigtail colour codes are defaults, not a closed list. A project adds its own, changes them and removes them in the optional file `config/types.json` of its config folder, or in the Workbench with **Diagram > Types of the project…** on the System tab (and **Design > Types of the project…**), or with the command [`types`](CLI.md#harness-design-studio-types).

```json
{
  "block_types": {
    "lab": {"name": "lab instrument", "models": false, "fill": "#f6e3ef", "stroke": "#8a2f5d"},
    "wheel": {"name": "reaction wheel", "models": true, "icon": "reaction_wheel"},
    "pcdu": {"name": "power unit", "models": true, "icon": "pcdu.svg"},
    "flight": {"name": "spacecraft unit"}
  },
  "models": {"PFM": {"name": "protoflight model"}},
  "interface_types": {"optical": {"name": "optical fibre", "colour": "#0b7285", "width": 2, "dashes": [4, 2]}},
  "harness_kinds": {"Vibration": {"name": "vibration test harness"}},
  "terminations": {"IDC": {"name": "insulation displacement", "crimped": false}},
  "colour_codes": {"EX-MAKER-9": {"name": "EXAMPLE maker 9-way", "colours": ["BK", "BN", "RD", "OG", "YE", "GN", "BU", "VT", "GY"], "source": "EXAMPLE data sheet"}}
}
```

| Section | Fields of an entry (each optional) |
| --- | --- |
| `block_types` | `name` (the text a person reads; default: the key), `models` (`true`: its blocks have models, as a flight unit; `false`, the default: it serves every model, as an EGSE), `fill` and `stroke` (`#rrggbb`), `icon` (the picture of its blocks, see [Pictures of block types](#pictures-of-block-types)), `fields` (the own fields of its blocks, see [Your own fields](#your-own-fields)), `hidden` |
| `models` | `name`, `hidden`. Each model is also a harness kind. |
| `interface_types` | `name`, `colour` (`#rrggbb`), `width` (above 0, at most 12), `dashes` (a list of lengths; `[]` is a solid line), `fields` (the own fields of its interfaces), `lines` (the lines that each link of the type must carry, see [Lines a link must carry](#lines-a-link-must-carry)), `shield` (`overall` or `pairs`: the shield that each link of the type must have, see [A shield a link must have](#a-shield-a-link-must-have)), `hidden` |
| `harness_kinds` | `name`, `hidden`: a kind that is no model (a test harness). `alone_on_box` (`true` or `false`): whether the harnesses of the kind take a box connector alone, so that two of them on one box connector give the warning `box-connector-shared` ([A box connector taken twice](#harnesses-against-the-diagram)). Default: `true` for a model (an entry with the key of a model, such as `FM`, sets it for the harnesses of that model), `false` for another kind. A team that plans its bench set-up as one fixed set of cables sets `"Bench": {"alone_on_box": true}`; a team that mates its FM harnesses one at a time on purpose sets `"FM": {"alone_on_box": false}`. In the Workbench: section *Harness kinds*, column *Box connector alone*, **Edit…** or **Add…**, tick *Takes a box connector alone*; on the command line `types kind-alone Bench yes` or `types add harness_kinds Bench --alone-on-box`. A rename of the kind and a team standard carry it. A rename onto another kind (the two become one) takes the value of that kind; when the two differ, the change list says so (`Bench took a box connector alone and TVAC does not: box-connector-shared no longer counts its 7 harnesses (tick Takes a box connector alone on TVAC to keep it)`). The change list of a tick or untick names what it does (`Flatsat: two Flatsat harnesses on one box connector no longer give the warning box-connector-shared (the rule reports it as not checked)`), and every change of `config/types.json` names the entries it changes (`config/types.json: harness_kinds.Flatsat.alone_on_box: (not set) -> false`) and says when the rest of the file is written again in the standard layout, so that the one change can be found in a comparison of the file. Put on an entry of `models`, the key is refused with the place where it goes (`harness_kinds.Flatsat`). |
| `harness_fields` | Not a section of names but a list: the own fields of the harnesses (serial number, cable maker, test house …), each `name`, `unit`, `kind` (`text` or `number`) and `kinds` (the harness kinds that have it; none: every kind). The values go under `harness.fields` of the sidecar. See [Own fields of a harness](META_FORMAT.md#own-fields-of-a-harness). |
| `terminations` | `name`, `crimped` (`true`, the default: the harness plan shows the crimp tool of the contact part from `parts.json`; `false`: no crimp tool, as `solder`), `hidden`. The shipped ones are `crimp` and `solder`. A termination is the sidecar `termination` of a pin (and the kind of a splice or a joint). |
| `colour_codes` | `name`, `colours` (the WireViz colour code of the lead of each pin, pin 1 first; `WHBKBN` is white with black and brown stripes; needed for a new code), `source` (where the list comes from), `hidden`. The shipped one is `MIL-STD-681`, pins 1 to 100 (Glenair, *MIL-STD-681 Color Code Chart for Micro-D Connectors*); an entry `MIL-STD-681` with `colours` changes it. A code is the sidecar `pigtail` of a connector: see [Pigtail colour codes](META_FORMAT.md#pigtail-colour-codes). In the Workbench: section *Pigtail colour codes*, **Add…** or **Edit…** (*Colours by pin*, *Source*); on the command line `types add colour_codes NAME --colours 'BK BN RD' --source TEXT` and `types code NAME 'BK BN RD'`. |
| `joint_prefix` | Not a section but one text: the first letters of the name of a new solder joint (**Insert > Add solder joint…**). `"SJ"` names the next joints `SJ1`, `SJ2`, …; the shipped `S` names them `S1`, `S2`, … as before. A letter first, then letters, digits, `_`, `+` or `-`, and no digit at the end. The joints of a harness keep their names, and a new joint takes a number that is free in either case (`sj` beside `SJ1` and `SJ2` gives `sj3`, never a second `sj1`; `types joint-prefix` warns about a prefix that differs from the one before or from `splice_prefix` only in case). In the Workbench: **New solder joints start with** in the box **Harness** above the sections, **Set prefix** (a prefix typed and not set yet stays when you change something else or press **Cancel** in the list of changes, and closing the window or the Workbench asks whether to set it or discard it; this holds for **Design > Types…** of the Harness tab too); on the command line `types joint-prefix SJ`. |
| `splice_prefix` | Not a section but one text: the first letters of the name of a new splice (**Insert > Add splice**, **Split wire at a splice**). `"SP"` names the next splices `SP1`, `SP2`, …; the shipped `S` names them `S1`, `S2`, … as before. The same rules as `joint_prefix`. The splices of a harness keep their names, and a splice that a wire list names keeps the name of the list. In the Workbench: **New splices start with** in the box **Harness** above the sections, **Set prefix**; on the command line `types splice-prefix SP`. |

The key of an entry is the name that the files write (`type: lab`, `models: [PFM]`, `harness.kind: Vibration`, `termination: IDC`): a text that is not empty, with no spaces at the ends, no comma and no line break; a model or a kind is a folder name too (`config/kinds/<KIND>/`), so it has none of `/ \ : * ? " < > |`. An entry with the key of a shipped name changes its text or colour; `hidden: true` keeps it out of the choices of the Workbench (a file that uses it still works). An unknown key or a wrong value is an error that names the file and the value. The file holds names and colours only, no engineering values.

A name that a file uses and no list has still reads and draws, with a colour of its own: `blocks check` warns about it (`unknown-type`, `unknown-model`, `unknown-interface-type`), so a typing mistake shows. A block of an unknown type has models when it lists some. A pin termination that the project does not know gives the warning of the design rule `termination-unknown`; the harness plan then shows the crimp tool of the contact part when `parts.json` gives one.

### Pictures of block types

A block type can carry a picture, so that the units of a crowded diagram are told apart at a glance: the batteries, the wheels, the EGSE racks. Each block of the type shows the picture in front of its name, in the outline colour of the block, on the System tab, in **Export picture…** and in `blocks export` (SVG and PNG); the legend shows it after the colour of the type. The picture is a second cue: the name stays the main label, and a block that is too narrow for its name and the picture (made narrow on the canvas) shows only its name, as before. Widen the block to see the picture. The shipped types (`flight`, `egse`, `gse`, `facility`) have no picture, so a diagram draws as before until the project gives one.

`icon` is one of two things:

- **A picture of the tool:** `computer`, `interface_unit`, `battery`, `solar_array`, `power_unit`, `reaction_wheel`, `magnetorquer`, `thruster`, `star_tracker`, `sun_sensor`, `gyro`, `sensor`, `transceiver`, `antenna`, `payload` (a camera), `heater`, `pyro`, `mechanism` (a gear), `ground_support` (a terminal), `device` (a plain box), `power_supply`, `test_rack` and `chamber` (a test chamber). `types list` lists them.
- **A picture of the team:** the file name of an SVG file in the folder `config/icons/` (`"icon": "pcdu.svg"` is `config/icons/pcdu.svg`). A [team standard](CLI.md#harness-design-studio-standard) takes the pictures of `config/icons/` along with the rest of the config. The picture is drawn as lines in the colour of the block, like the pictures of the tool: the outlines of its `path`, `line`, `polyline`, `polygon`, `rect`, `circle` and `ellipse` elements, fitted into a square by its `viewBox`. Its own colours, fills, texts and embedded images are not drawn. So draw it as a simple line picture.

The tool works offline: a picture of the team is read as a file and nothing else. A file that refers to anything outside itself (a link to a web address or to another file, `@import`, `url(...)` that is not a `#` reference in the file), that holds a script, a DOCTYPE or an entity, that is larger than 256 KB or that has nothing to draw is refused with the reason. A missing or refused file never stops the work: its blocks are drawn without a picture, and `blocks check` says why (warning `picture-unusable`).

Choose the picture in **Types of the project…** (**Edit…** of a block type, **Picture**): the pictures of the tool, those in `config/icons/`, or **Add an SVG file…**, which checks the file at once and copies it into `config/icons/` when the change is written (a different file of the same name there is never replaced). The table of the window shows each block type with its colour and its picture, and the **Add** menu and the **Type** box of a block show them too. On the command line: `types add block_types wheel --models --icon reaction_wheel`, `types picture egse test_rack`, `types picture pcdu ~/pictures/pcdu.svg` (copies the file into `config/icons/`) and `types picture pcdu none`. A Workbench older than 6.24 refuses a `config/types.json` that uses `icon`, as it refuses any key it does not know.

**Rename and remove carry through.** `types rename` (or **Rename…** in the Workbench) changes a name everywhere in the project folder: `config/types.json`, `system.blocks.yaml`, the `harness.kind`, the pin `termination` and the connector `pigtail` values of each sidecar (only those values change; comments and layout stay) and the kind folder `config/kinds/<KIND>/`. A shipped name stays hidden and its copy takes the new name. Onto a name that is already there, the two become one. `types remove` takes a name out (a shipped one is hidden); a name that a file still uses needs `--replace-with`, which takes its place everywhere. The harness `.yml` files never change: WireViz holds none of these names. Another project folder that shares the config folder keeps the old name; the command says so.

## Harness per model

A flight device can exist as several models in one project: `FM` (flight model), `EM` (engineering model), `QM` (qualification model), `Flatsat` and the models of [Your own types](#your-own-types). An interface between two blocks that have models (flight units) needs one harness for each model that both blocks have. The OBC with `[FM, EM, Flatsat]` and the payload with `[FM, EM]` need an FM harness and an EM harness for each of their interfaces.

An interface to an EGSE, GSE or facility block needs one harness of any kind (usually `EM`, `TVAC` or `Flatsat`).

The harness kinds of the sidecar (`harness.kind`) hold the models too: `FM`, `EM`, `QM`, `Flatsat`, `TVAC` and the models and kinds of `config/types.json`. See [harness](META_FORMAT.md#harness).

`blocks list` shows the harnesses that each interface needs in the column *Harness per model*.

## Requirement IDs

A systems engineer allocates requirements to the units and the interfaces ("REQ-COM-012: the OBC talks to the payload over RS422, nominal and redundant"), before any harness exists. The optional field `reqs` of a block and of an interface holds them: a list of requirement IDs, as the team's requirement tool writes them. It follows the rules of the sidecar field `reqs` of a harness (see [Requirement IDs](META_FORMAT.md#requirement-ids)):

- each ID is a text that is not empty, with no spaces at its ends, no comma and no line break;
- each ID once in the list;
- `reqs: []` is the same as no `reqs`.

The IDs are plain text: nothing is looked up or opened. When the project has `config/requirements.csv`, the requirement fields of the **Properties** offer its IDs while you type, and an ID that the file does not hold is named in the status bar at once (`Saved, but REQ-FS-01 is not in config/requirements.csv …`); the Check names it too (`req-unknown`). A file without `reqs` is the same file as before; `format` stays `1`. (A Workbench older than 6.17 refuses a file that uses `reqs`, as it refuses any key it does not know.)

- `blocks check` gives the warning `req-unknown` for an ID that the known list of the project, `config/requirements.csv`, does not have. Without that file the IDs are not checked, and the summary says so.
- `wires --project DIR --trace FILE` and the sheet *Trace matrix* of the project report list each ID of the block diagram with `system.blocks.yaml` in the column *Harness* and the item `block OBC` or `interface IF-1 (OBC ↔ Payload, RS422 data nominal)`, before the rows of the harnesses. The column *Built by* names the harnesses that build each link of the row per model (and the models not built yet), and *Test results* what their plans hold. See [Requirement trace matrix](CLI.md#requirement-trace-matrix).
- `blocks list` shows the IDs of each interface in the column *Requirements* (a block without an interface: its own IDs), the text list shows them after each block and interface, and the JSON list has the key `reqs`.
- The System tab edits them in **Requirements** of a block or an interface: the IDs with a comma between them.

A harness that implements an interface does **not** take the IDs of the interface. The trace matrix lists both: the row of the interface, from the systems engineer, and the rows of the harness, its connectors and wires, from AIT. Copying the IDs would show a requirement as traced by a harness that no one tied to it on purpose.

## Your own fields

Systems engineers keep more about a unit or an interface than the diagram shows: a part number, a supplier, the power, the mass, a data rate. Kept in a spreadsheet beside the diagram, it drifts. Instead, each block type and each interface type of `config/types.json` can list its own fields, and each block or interface of that type carries their values under `fields:`. No field is built in: the team chooses them.

```json
{
  "block_types": {
    "flight": {"fields": [
      {"name": "Part number"},
      {"name": "Supplier"},
      {"name": "Power", "unit": "W", "kind": "number", "sum": true}
    ]}
  },
  "interface_types": {
    "data": {"fields": [{"name": "Data rate", "unit": "Mbit/s", "kind": "number"}]},
    "power": {"fields": [{"name": "Power", "unit": "W", "kind": "number", "sum": true}]}
  }
}
```

```yaml
format: 1
title: Own fields (EXAMPLE)
subsystems:
  Avionics: {}
blocks:
  OBC: {type: flight, models: [FM, EM], subsystem: Avionics, fields: {Part number: OBC-100, Power: 12.5}}
  Payload: {type: flight, models: [FM, EM], fields: {Part number: PL-7}}
interfaces:
  - {id: IF-1, from: OBC, to: Payload, name: RS422 data nominal, type: data, fields: {Data rate: 2}}
```

| Key of a field | Meaning |
| --- | --- |
| `name` | The name of the field: the key under `fields:` in `system.blocks.yaml`. You must give it. No comma, no line break, no spaces at the ends; each name once per type. |
| `unit` | The unit of the value, as the outputs show it (`W`, `kg`, `Mbit/s`). Optional. |
| `kind` | `text` (the default) or `number`. |
| `sum` | `true`: a number field that is added up. For a block type: per subsystem (for example the power of a subsystem). For an interface type: over the links of each block (for example the power delivered over all power links of the PCDU, or the data rate of all data links of the OBC). |

- A value is a text or a number. A block or interface without a value of a field is fine: the outputs leave the cell empty. A sum over a subsystem that has a block without a value reads *at least 25 W*; with no value at all it reads *to fill in*. The sum of a subsystem holds the blocks of its subsystems too, and the list also gives the sum of the whole diagram.
- A sum over the links of a block (*link sum*) adds up the links of the block whose interface type has the field, apart for the links drawn from the block and those drawn to it (the `from` and `to` of the file; no physics is guessed), so the power a unit receives is not added to the power it delivers (a link without a value makes the sum *at least …*). It reads *Power: from PCDU at least 30.7 W over 5 links; to PCDU 100 W over 2 links*: the number of links shows which links were added up.
- No limit is checked and no value is judged: the fields hold what people type.
- `blocks check` warns about a value of a field that the type of its block or interface does not list (`unknown-field`: a typing mistake, or a field taken out of the type) and about a text in a number field (`field-not-number`). The value stays in the file.
- `blocks list` shows them: the text list after each block and interface (and the sums after each subsystem and at the end), the CSV and the sheet *Interfaces* with one more column per field of the interfaces (`Data rate [Mbit/s]`), the `.ods` file with the sheets *Block fields*, *Interface fields*, *Field sums* and *Link sums* (one row per block with a link sum), and the JSON list with the keys `fields`, `sums` and `link_sums` (of each block). **File > Project report…** has the same sheets. A diagram without fields gives the same columns as before.
- On the System tab, the side panel of a block or a link shows one field per own field of its type (*Power [W]*); a value of a field that its type does not list shows as *(not a field of its type)*, and clearing it takes it out. A number field takes only a number (`12.5` or `12,5`, also with the unit of the field, `12.5 W`). A text that may hold a thousands separator (`1,200`: 1.2 or 1200?; also `1.200` and `2.000`, a point with three digits that end in 0, as a German data sheet writes 1200 W) is refused with its two readings, never guessed (`0.125` and `12.5` stay); a refused text stays in the field, framed in red, until it is corrected or another item is shown. The side panel of a subsystem and of the diagram shows the sums. The side panel of a block shows its link sums (*Link sums*).
- **Diagram > Types of the project…**: choose a block type or an interface type and **Fields…** to add, change, rename or remove its fields. A rename takes the values of the diagram along; a removal of a field that holds values says so first and takes them out too. When other types have a field of the same name, a change or a rename asks: **This type only** or **All types with …**. No value is converted: the question names each value whose meaning a new unit or kind changes. The command line does the same: `types field`, `types field-rename`, `types field-remove` (see [`types`](CLI.md#harness-design-studio-types)).

A file without `fields` is the same file as before; `format` stays `1`. (A Workbench older than 6.28 refuses a file that uses `fields`, as it refuses any key it does not know; a Workbench older than 6.29 refuses `sum` on a field of an interface type in `config/types.json`.)

## Lines a link must carry

An interface type of `config/types.json` may list its `lines`: the lines that each link of the type must carry, named as your team names them. None is built in, and a type without `lines` is not checked.

```json
{
  "interface_types": {
    "data": {"lines": ["TX+", "TX-", "RX+", "RX-", "GND"]},
    "can": {"name": "CAN bus", "lines": ["CAN_H", "CAN_L", "GND"]},
    "power": {"lines": ["+28V", "RTN"]}
  }
}
```

Each name is a text that is not empty, with no spaces at the ends, no comma and no line break; a name twice (case left out) is an error. In the Workbench: **Diagram > Types of the project…** (or **Design > Types of the project…**), choose *Interface types*, **Edit…**, and type the names with commas between them in **Lines it must carry**; the column *Lines* of the window shows them. On the command line: [`types lines`](CLI.md#harness-design-studio-types).

`blocks verify`, **Check** on the System tab and `drc --project` compare, for each harness that builds a link of such a type, the signal names of its wires between the two blocks with the lines: the names of the pins at both ends (the pin label, else the sidecar `function`, else the wire labels), on the connectors that carry the interface (those with its name, else those that carry no other planned interface of the pair, as for the box connectors). A signal name carries a line when it is the same name, with the endings and prefixes of `config/naming.json` for the two devices (`TX_P` and `RS422_TXA` with the endings of the wheel maker carry `TX+`), or when it starts or ends with the words of the line (`TC_TX+` carries `TX+`, `RTN_OBC` carries `RTN`). One signal name carries at most one line: the same names count first, and a name that starts with one line of the type and goes on with another is that other line, so `+28V_RTN` is the return `RTN` and never also `+28V` (the side panel names such a line: *RTN counted for +28V_RTN, a name that holds another line too*). A line that no name carries is the warning `link-line-missing`, which names the signal names it saw: `IF-8: RS422 TM/TC (data): no wire for SYNC in W105 (signal names seen: TC_TX+, ...)`. It is a warning, not an error, but the link is not *done*: its state is *lines missing* (`FM: W105.yml (OBC J3 - TRX J2) (lines missing: SYNC)`), it counts as open and under "with a problem", the drawing draws it as a problem and the trace matrix names its harness with `(lines missing: SYNC)` (HF6-06): one wire of a four-line bus does not build the link. A link that no harness builds yet, and a harness without a wire between the two blocks (`not-wired`), are not checked.

The side panel of a link on the System tab shows the row **Lines**: the lines of its type and, for each harness that builds it, which have a wire (`W105: all 5 found`, `W101: +28V found; missing RTN`), or, while no harness builds it, the lines to build. The lines are only compared: **New harness…** does not create wires from them, and nothing is written into a harness (rule 1).

## A shield a link must have

An interface type of `config/types.json` may say the `shield` that each link of the type must have. Your team decides which types need one: no type ships with a shield, and a type without the key is not checked.

```json
{
  "interface_types": {
    "data": {"lines": ["TX+", "TX-", "RX+", "RX-", "GND"], "shield": "pairs"},
    "can": {"name": "CAN bus", "shield": "overall"}
  }
}
```

- `overall`: each cable that carries a wire of the link has a shield (WireViz `shield` of the cable).
- `pairs`: the wires of the link are twisted in groups (sidecar `twisted_group`, such as `TP1`), and each group runs in a cable with a shield. WireViz has no shield per pair inside a cable, so to have each pair shielded on its own, draw each pair as a cable of its own with a shield. A wire outside a group (a ground) is not judged.

In the Workbench: **Diagram > Types of the project…** (or **Design > Types of the project…**), choose *Interface types*, **Edit…**, and pick **Shield it must have**: *Not checked*, *Overall shield on its cables* or *Each twisted pair in a shielded cable*; the column *Lines and shield* of the window shows it (`TX+, TX-, RX+, RX-, GND; shielded pairs`). On the command line: [`types shield`](CLI.md#harness-design-studio-types). A rename of the type carries the key, and a [team standard](CLI.md#harness-design-studio-standard) takes it along with the rest of `types.json`.

The rule `interface-shield-missing` (a warning, [ECSS_RULES.md](ECSS_RULES.md)) checks each harness that builds a link of such a type, in the **Check** of the harness, `drc FILE`, `drc --project` and the **Check** on the System tab, which counts the warnings of the harnesses. A harness builds a link when its sidecar names the interface id (`harness.implements`), or, without that list, when a connector at one of the two blocks has the name of the interface. Its wires of the link are those between the connectors that mate the two blocks and carry the interface (those with its name, else those that carry no other planned interface of the block), through splices; a connector to another harness (`mates_harness`) stands for the far block, so each harness of an inline chain is checked for its own part. The warning names the cable without a shield, the link and its wires: `Cable W1 has no shield, but it carries IF-5 (PCDU - CAMERA, 28 V power camera), whose interface type power asks for shielded twisted pairs (wires W1:1 and W1:2).` For `pairs`, a link without a twisted wire gives one warning on the interface id. When the link is shielded another way (an overall braid over the bundle), waive the warning with the reason.

The side panel of a link on the System tab shows the row **Shield** with what its type asks for (*Each twisted pair in a shielded cable (checked in each harness)*). Nothing is drawn into a harness and no cable is made shielded by the tool (rule 1).

## The check

`harness-design-studio blocks check` reads the file and checks what the values mean together. An error gives code `1`; `blocks export` draws nothing while the diagram has an error.

| Code | Severity | What it finds |
| --- | --- | --- |
| `name-twice` | error | A block and a subsystem have the same name. |
| `unknown-subsystem` | error | The `subsystem` of a block or the `parent` of a subsystem names no subsystem. |
| `subsystem-loop` | error | A subsystem is inside itself (directly or through other subsystems). |
| `models-not-flight` | error | A block whose type serves every model (EGSE, GSE, facility, or a type of `config/types.json` without `models: true`) lists models. |
| `id-twice` | error | Two interfaces have the same `id`. |
| `unknown-block` | error | The `from` or `to` of an interface names no block (or names a subsystem). |
| `self-link` | error | The `from` and `to` of an interface are the same block. |
| `unknown-device` | error | The `library` of a block names no device of the connector library. Checked only when the config folder gives a library folder; otherwise the summary says *library links not checked*. |
| `no-models` | warning | A block whose type has models (a flight unit) lists no models. |
| `no-interface` | warning | A block has no interface. |
| `no-name` | warning | An interface has no name. |
| `no-common-model` | warning | An interface joins two flight blocks that have no model in common, so no harness can implement it. When a block has no model ticked yet, the message says so instead (`OBC and PL have no models yet: tick them in the Properties`); **New harnesses…** gives the same note on the row. |
| `redundant-unknown` | warning | The `redundant_with` of an interface names the interface itself or an id that is no interface of the diagram (see [Redundant pairs](#redundant-pairs)). |
| `unknown-type` | warning | The `type` of a block is not a block type of the project (shipped or `config/types.json`). |
| `unknown-model` | warning | A block lists a model that is not a model of the project. A harness of that kind cannot be read until the model is in `config/types.json`. |
| `unknown-interface-type` | warning | The `type` of an interface is not an interface type of the project. |
| `picture-unusable` | warning | The picture of a block type that the diagram uses cannot be used: its file in `config/icons/` is missing or refused (see [Pictures of block types](#pictures-of-block-types)). Its blocks are drawn without a picture. |
| `req-unknown` | warning | A block or an interface names a requirement ID that `config/requirements.csv` does not list: a typing error, or a requirement that was withdrawn or renamed. Checked only when the file exists; otherwise the summary says *requirement IDs not checked*. |
| `unknown-field` | warning | A block or an interface has a value of a field that its type does not list (see [Your own fields](#your-own-fields)). |
| `field-not-number` | warning | A number field of a block or an interface holds a text. A sum leaves it out. |

`--config DIR` names the config folder of the library (`library.json`) and of `requirements.csv` (default: `config/` in the project folder). `--json` writes `file`, `errors`, `warnings`, `library` and `requirements` (`checked`, or `not checked` with the reason) and `problems`.

## Draw and edit on the System tab

The block diagram is drawn, changed and used on the **System** tab of the Workbench, the first tab. There is no second window and no **Save**. **Block diagram** on the toolbar (also **File > Block diagram…**, `Ctrl+Shift+B`) shows the System tab of the project folder: the folder of the open harness, or a folder that you choose when no harness is open. Its tooltip says what a click shows: the diagram of the folder, the diagram with the interfaces that the open harness implements selected, or a folder that has no diagram yet. **Block diagram…** on the start card, **File > Open…**, **File > Open recent** (the recent list keeps the block diagrams you opened, by their folder) and `harness-design-studio-gui system.blocks.yaml` show a project on the System tab too, and the harness that is open stays. When you open a harness whose folder has a block diagram, the status bar says so. The Workbench still starts empty, on the Harness tab.

A folder without `system.blocks.yaml` shows **Create diagram**. Only this click makes a diagram: it writes an empty `system.blocks.yaml`. With no project open, the tab offers **Open project…** and **Create diagram…** (you choose the folder first). A diagram that cannot be read says why; fix the file and click **Read again**.

The tab has a head (the title, the folder and the state: *Saved*, the problems of the diagram, the findings of the harnesses against it when there are any (`0 errors, 0 warnings in the diagram · 1 harness warning (Check)`) and the status counts), a toolbar, the canvas and the **Properties** at the right. While the System tab shows, the Properties take the place of the Inspector, and **Undo**, **Redo**, **Cut**, **Copy**, **Paste**, **Delete**, **Select all**, the zoom, **Check** and **Find…** of the Workbench (and their keys) act on the diagram. The **Diagram** menu of the Workbench holds the actions of the diagram: the **Add** submenu (the block types, **Subsystem**, **Link**, **Link selected blocks**, **Add copies…**, **Add port…** and **Insert subsystem…**), the **Highlight**, **Show** and **Type of a new link** submenus, **Next block**, **Previous block**, **Keep in selection**, the **Align** submenu (see below), the **Fold** submenu (**Fold**, **Unfold**, **Unfold all**), the **Port** submenu (**Add port…**, **Edit port…**, **Remove port** and **Pins of device…** of the selected block), the **Link** submenu (**Straighten link**, **Mark as redundant pair** and **Take redundant pair apart** of the selected links), **Right-angle lines**, **Check**, **Read harnesses again**, **Open harness**, **New harness…**, **New harnesses…**, **Implement in open harness**, **Export picture…** (with a highlight on, it offers the picture of the highlight, see [A picture of a highlight](#a-picture-of-a-highlight)), **Export subsystem picture…**, **Export picture with changes marked…**, **Export list…**, **Import list…**, **Copy as picture** and **Types of the project…**.

The canvas shows exactly the drawing of `blocks export`: **Export picture…** and the command write the same SVG and PNG. The canvas adds the ports of the blocks on top (see [Ports](#ports-the-connectors-of-a-block)); the pictures do not show them.

| To do this | Do this |
| --- | --- |
| Add a block | **Unit**, **EGSE**, **GSE** or **Facility** on the toolbar (`B` adds a unit), a type of the project in the **Add** menu, or double-click empty ground. The block gets a free name ("Unit 2"); type its name in **Name** at the right. A new block is a plain named box until you choose its **Library device**. |
| Add redundant copies of a block | Right-click the block and choose **Add copies…** (also **Diagram > Add > Add copies…** with one block selected). Choose the number of copies (1 to 9) and how they are named: the first copy `{name}-R`, the next ones `{name}-{n}` (`OBC-R`, `OBC-3`, `OBC-4`), where `{name}` is the name of the block and `{n}` the number of the unit (the block is 1). Write any other pattern, such as `{name} B`. A name the diagram has already is skipped: a second **Add copies…** on OBC after `OBC-R` proposes `OBC-3`. The window shows the names it adds and lists each link of the block with a tick: untick a link that the copies do not share, such as a cross-strapped one. Each copy is a plain block of the same type, models, subsystem and library device, next to the block (below first) on free ground of its frame, with each ticked link to the same partner (same name and type, new id). The notes, the requirement IDs and the bend points stay with the block. One **Undo** takes all copies and their links away. Nothing in the file marks a copy: rename or change it as any block. |
| Mark two links as a redundant pair | Select the two links (Ctrl+click, or by keyboard: Tab to the first link, **Ctrl+Space**, Tab to the second) and choose **Diagram > Link > Mark as redundant pair** (also in the menu of a right-click on a link), or choose the other link in **Redundant with** in the **Properties** of a link. **Check** then warns (`redundant-shared`) when both are built in one harness or pass one box connector. **Diagram > Link > Take redundant pair apart**, or **Redundant with** *none*, removes it. Each is one undo step. **Add copies…** can mark the copied links as redundant with the original (a tick, off by default). See [Redundant pairs](#redundant-pairs). |
| Add a subsystem | **Subsystem**: a frame round the selected blocks, or an empty frame. Subsystems nest. |
| Insert a subsystem of another diagram | **Diagram > Add > Insert subsystem…** (also in the menu of a right-click on empty ground): choose any `system.blocks.yaml` (another project, a standard on a shared drive, a team standard, or this diagram for a second copy) and one of its subsystems. A window lists each frame and block it adds with the name it gets here: a name this diagram has already is renamed (`PCDU` becomes `PCDU 2`), never merged, and you can change every name. It also lists the links it adds (new ids), the links to blocks outside the subsystem that it leaves out, and what the check will say after the insert (such as a block type or a library device this project does not know). Requirement IDs are not copied: they belong to the project of the file. **Insert** adds it right of the diagram with the layout of the file, as one undo step, and selects it. The file is only read. |
| Put a block into a subsystem | Drag it into the frame: it goes into the innermost frame under its centre. Drag it out to take it out. The frame grows to hold what it holds; drag the frame to move it with all it holds. |
| Add an interface | Drag from the edge of a block to another block (or press **Link** or `L`, then drag from anywhere on a block). The type of the new line is the one next to **Link**. Name it at the right. Several interfaces between two blocks are drawn side by side. A drop a few pixels beside a block still goes to that block. |
| Add a block with its link | Drag a link from a block (its edge, a port, or anywhere in Link mode) and let go on empty ground: a dashed outline shows the new block, and the release adds a plain block there (the type of a double-click, a free name such as "Unit 2", in the frame under it) with the link to it, named after the port when the drag started at one. The new block is selected with the cursor in **Name**; one **Undo** (`Ctrl+Z`) takes the block and its link away. Esc during the drag adds nothing. |
| Link two connectors | Drag from a port of a block to another block: the ports of that block that fit light up, and the link snaps to the port under the mouse, else to the one with the same interface name. The new interface takes the interface name of the port, so both ports serve it. Any port can go to any block. |
| Add a port to a block | Right-click the block and choose **Add port…** (also **Diagram > Add > Add port…** with one block selected). Give the connector name (a free `J<n>` is proposed) and the interface it serves: a link name of the block, or any name you type. The port is a new connector of the block's device in the connector library (see [Ports](#ports-the-connectors-of-a-block)). |
| Change or remove a port | Double-click the port (or right-click it, **Edit port…**): rename it, change its interface, or **Remove port**. **Remove port** is also in the menu of a right-click on the port. By keyboard: select the block and choose **Diagram > Port > Edit port…** or **Remove port** (also in the menu of the block, `Menu` key or `Shift+F10`); a block with more than one port asks which one. **Diagram > Port** holds **Add port…** too. Undo takes each change back. |
| Bend a link | Select the link: each bend point shows a small square. Drag the selected link to add a bend point where you let go (or right-click it, **Add bend point**), drag a square to move it, double-click a square to take it away. **Straighten link** (in the menu of a link or of a square, and in **Diagram > Link** for the selected link) takes all bend points away. Adding and moving a bend point needs a point of the canvas, so it is done with the mouse; by keyboard, **Straighten link** and **Diagram > Right-angle lines** draw the links without one. Each is one undo step, written at once as `route` in the file. |
| Edit a block | Select it (a double-click puts the cursor in **Name**). At the right: **Name**, **Type**, **Models** (`FM`, `EM`, `QM`, `Flatsat` and the models of the project; for a type that has models), **Subsystem**, **Library device** (the device entry of the connector library, which gives the AIT engineer the box connectors), **Requirements** (the IDs with a comma between them) and **Notes**. Its interfaces are listed below. |
| See the free pins of a unit | Select its block. The row **Free pins** of the side panel has one line per connector of its library device, counted over all harnesses of the folder: *J1 · 7 of 9 pins free: 2, 4 to 9*, with spare pins and spare wires named, *pins not known* when the library does not give the pins. The sheet *Free pins* of the project report and of the `.ods` that `wires --project --export` writes list them for the whole project (see [Free pins of each box connector](CLI.md#free-pins-of-each-box-connector)). |
| See where every pin of a unit goes | Right-click its block and choose **Pins of OBC…** (also **Diagram > Port > Pins of device…** and the button under **Free pins**). One row per pin and harness: connector, pin, signal, harness with its kind, wire and far end (through splices, joints and inline pairs), or *free*, *spare* or *pins not known*. Type in the filter (`J4`, `CAN`); Enter or a double click opens the harness with the wire of the pin selected. **Export…** writes the rows shown to `.ods`, `.csv` or `.tsv` (with a filter, only those rows, and the title line says so); on the command line `wires --project DIR --device OBC --export OBC-pins.ods`. It only reads the files. **Edit > Go to…** finds a device pin too (`OBC J4 3`). |
| Edit an interface | Select its line or its label. At the right: **Name**, **Type**, **Redundant with**, **Requirements**, its own fields, **Notes**, then the blocks it is **Between** with **Swap ends**, the **Harnesses needed** per model, its **Status**, the **Lines** and the **Shield** its type asks for (only when the type gives them), **New harness…** and **Implement in open harness** (see [Connect the dots](#connect-the-dots-status-and-new-harnesses)). |
| Add or change a type | **Diagram > Types of the project…**: the block types, models, interface types, harness kinds, pin terminations and pigtail colour codes of the project, and in its box **Harness** the first letters of new solder joints and splices (**Set prefix**). **Add…**, **Edit…** (text, colour, has models, hidden), **Rename…** and **Remove…** (both change every file of the project that uses the name, after you saw the list). See [Your own types](#your-own-types). |
| Resize | Drag the square at the bottom right corner of the one selected block or frame. |
| Select several | Ctrl+click, or drag a band round them on empty ground. By keyboard: Tab to the first item, **Ctrl+Space** (**Diagram > Keep in selection**), Tab to the next (see the next row). Ctrl+Space never presses a button of the System tab: when Tab went on to a button of the **Properties** (for example **Swap ends**), Ctrl+Space changes nothing and the status bar says so; Space alone presses the button. **Swap ends** says what it did (`IF-16: ends swapped, now OBC to JTAG-PROBE. Ctrl+Z takes it back.`). |
| Work with the keyboard | Click the canvas (the keys act only while it has the focus, never in a field of the **Properties**). **Tab** and **Shift+Tab** (**Diagram > Next block**, **Previous block**) select the next or the previous block from top to bottom and left to right, the blocks of a frame where the frame stands, then the links in the order of the file, and bring it into view; a folded frame is one stop. **Ctrl+Space** (**Diagram > Keep in selection**) keeps the block or link you walked to selected, so the next Tab adds the next one to it: Tab to OBC, Ctrl+Space, Tab to PCDU, and both are selected for **Link selected blocks**, **Align** or **Spread**; two links the same way for **Mark as redundant pair**. The item you walked to has a solid frame (a link a solid outline), the kept ones a dashed one; Enter edits the solid one. A link that goes into a folded frame is drawn to its box, and the status bar says which end is inside it (`28 V power ADCS (PCDU to ADCS; ADCS is inside the folded AOCS)`). Ctrl+Space on a kept item takes it out again; a click or Esc starts a new selection. After the last link, Tab moves on from the canvas to the next control (Shift+Tab before the first block), so the keyboard is never caught there: Shift+Tab comes back, and **Esc**, then Tab starts again at the first block. **Diagram > Show** and **Diagram > Type of a new link** offer the choices of the toolbar boxes **Show** and **Link**, so they are in reach of the menu keys (`Alt+G` opens **Diagram**); in the toolbar box **Link** the arrow keys open its list and change nothing until you pick a type. After **Create diagram** the keys go to the new, empty canvas. The `Menu` key or `Shift+F10` opens the menu of the selected block or link at it (the menu of empty ground when nothing is selected), as a right-click on it does; the menu of a block also holds **Edit port…** and **Remove port**. **Enter** puts the cursor in the **Name** of the selection, **Esc** in a field of the **Properties** goes back to the canvas (what you typed is kept, as with a click on the canvas). In the **Type** box of the Properties the arrow keys open its list and change nothing until you pick a type, and the wheel changes it only while the box has the focus; a type changed there says so in the status bar (`OBC: type On-board computer → Transceiver. Ctrl+Z (Undo) takes it back.`). Each saved change of the requirement IDs says what was saved, so a warning about an unknown ID does not stay after you correct it. The **arrow keys** move the selected blocks and frames by one grid step (10), **Shift+arrow** by five; the status bar says what moved and how far in all. One run of presses is one undo step, and it is written when the keys stop (a moment after the last press, another key, a click or a field). The arrow keys never change a subsystem: drag a block to move it into a frame. With nothing selected the arrow keys scroll. **Link selected blocks** (`Ctrl+Shift+L`, in **Diagram > Add** and in the menu of a right-click on a block) links the first selected block to the second (select one, Ctrl+click the other, or Tab, Ctrl+Space, Tab), of the type next to **Link**, as a drag does; with another selection it is greyed and says what to select. (`Ctrl+L` stays the **Library**.) |
| Edit several at once | Select several blocks or several links. The **Properties** show the values they share: **Type**, **Models**, **Subsystem**, **Requirements**, the own fields of their type (when they all have one type) and **Notes**; for blocks and links together only **Requirements** and **Notes**, with a frame in the selection only **Notes**. A value that differs shows *several values* and stays as it is on each item until you type or choose one: leaving the field changes nothing, and neither does typing and erasing again. To take the value away from each item, right-click the field and choose **Clear on all selected**. The **Subsystem** choice marks a folded subsystem (*AOCS (folded)*); a move into it unfolds it in the same undo step, so that the blocks stay in view (also on the Properties of one block). A model tick is ticked when each block that can have models has it, a square when only some have it; a click adds it to each block (a block whose type has no models is left out), a click on a ticked model takes it away. **Requirement ID** with **Add to all** or **Take from all** adds or removes one ID (or several, with a comma between them) and keeps the other IDs of each item. Each change is one undo step, and the status bar names each item it changed and each item it left as it is. |
| Line them up | Select two or more blocks or frames, then **Diagram > Align** (also in the menu of a right-click on one of them): **Align left**, **Align centres in a column**, **Align right**, **Align top**, **Align centres in a row**, **Align bottom** (the outermost edge of the selection, or the centre line of the box round them, on the grid of 10). **Spread evenly across** and **Spread evenly down** (three or more) keep the outer two where they are and give the ones between the same gap. **Same size** gives them the width and height of the first one you selected. Each is one undo step. A frame moves with all it holds, and nothing changes its subsystem: a block lined up over another frame stays where it belonged (its own frame grows round it); drag it to move it into a frame. With too few selected, or nothing to change, the status bar says so. |
| Right-angle or straight lines | **Lines** in the **Properties** (nothing selected), or **Diagram > Right-angle lines**. See [Right-angle or straight lines](#right-angle-or-straight-lines). |
| Copy | **Edit > Cut**, **Copy** and **Paste** (`Ctrl+X`, `Ctrl+C`, `Ctrl+V`), which act on the diagram while the System tab shows. A pasted copy gets free names and new interface ids; it never takes the id of a link. It goes a few grid steps down and right of what you copied, to the first place where it lies on no block and cuts across no frame, so each Paste of the same copy lands in a new place (to the right of the whole diagram when no place near it is free); the view scrolls to it. Cut removes a block with its links, as Delete does, and a frame with all it holds: when a harness builds one of these links, Cut asks first (*Cut links that harnesses build?*), and the status bar names the links that went (`Cut BOB and 2 links (IF-13, IF-14). Paste brings them back with the same IDs while the blocks at their other end are there; Ctrl+Z (Undo) brings back all.`). The Paste of the cut items is a move: they keep their names and go back to their old places (when another block stands there now, to the nearest free place, as a copy) and into their frame, and each cut link comes back whose blocks are all in the diagram, **with the same id** when that id is free, so the harnesses that build it (`implements`) and its requirement IDs still match; a link whose id was taken in the meantime gets the next free id, and a link to a block that was deleted since stays away. The status bar names each case (`Pasted 1 item. Links back with their IDs: IF-13, IF-14. IF-14 and IF-12 are marked as redundant again.`). One Ctrl+Z takes the Paste back. A second Paste of the same items, or a Paste after Undo of the Cut, is a copy. The Cut waits while you look at another project: open the project again and Paste brings the links back. When another project opens, the status bar names the cut links that come back only there, and a Paste in that other project is a copy that says so (`Not pasted here: the 2 links cut with BOB (IF-13, IF-14), which belong to …`). |
| Delete | **Delete** (`Del`). A deleted block takes its interfaces with it; what a deleted frame held moves to its parent. Deleting a link that a harness builds (also through its block or frame) asks first: the harness stays, but it no longer matches the plan. With the cursor in a field of the Properties or the toolbar, Delete deletes nothing (the status bar says to click the diagram first), so a Delete meant for the field never removes the selected block. |
| Zoom | `Ctrl` + wheel, **View > Zoom in**, **Zoom out**, **Fit to window** (**Fit** on the toolbar). The middle button pans. |
| Check | **Check** (`Ctrl+R`): the problems of the diagram ([The check](#the-check)) and the harnesses of the folder against it ([Harnesses against the diagram](#harnesses-against-the-diagram)). |
| Share | **Diagram > Export picture…** (`.svg`, `.png` or a PDF page for a review, see [A PDF for a review](#a-pdf-for-a-review); also the arrow of **Export** on the toolbar), **Export subsystem picture…** (one subsystem with its partners, see [One subsystem with its partners](#one-subsystem-with-its-partners)), **Export picture with changes marked…** (for a review board, see [Changes since a revision](#changes-since-a-revision)), with a highlight on **Export picture…** offers the highlighted picture (see [A picture of a highlight](#a-picture-of-a-highlight)), **Export list…** (`.ods`, `.csv`, `.txt`, `.json`; the `.ods` has one sheet *Boundary NAME* per subsystem that a link crosses, see [Interfaces across a subsystem boundary](#interfaces-across-a-subsystem-boundary)), **Copy as picture** (for slides). |

**Edit > Find…** (`Ctrl+F`) searches the diagram while the System tab shows; the window says *Find in the block diagram*. Type a part of a block or subsystem name (`PCDU`), a link ID or name (`IF-3`, `CAN bus`), a block or interface type (`power`), a requirement ID (`REQ-12`) or the name of a harness file that builds a link (`W003`). Case does not count. Each row names what it is: the type and the subsystem of a block; the two ends, the name and the type of a link; the requirement IDs and the harnesses that matched. Click a row, or push Enter, to select the item, see it in the **Properties** and scroll the canvas to it (the zoom stays); Enter again shows the next match, Shift+Enter the one before. It is the same window as Find on the Harness tab: go to another tab and it finds there, with the text you typed. The list follows the edits of the diagram.

**Edit > Go to…** (`Ctrl+P`) finds across the whole project, harnesses included: a block, link, subsystem, harness, device pin (`OBC J4 3`) or requirement ID, and once a word is typed each wire that carries a signal (`+28V`, with its harness and both ends) and each item that holds a part number (`EX-DS09S-BS`). A block, link or subsystem is selected on the canvas; a signal or a part opens its harness with the wire or the item selected. See [Go to a harness, block or requirement](GETTING_STARTED.md#go-to-a-harness-block-or-requirement).

Every change is written to `system.blocks.yaml` at once, undo and redo too; the head says *Saved*. A write that fails says *NOT SAVED* in the head and in the status bar. The first write of a session keeps the file as it was opened in `system.blocks.yaml.bak`, a way back after the session. A diagram that did not change is not written again (a step that changes nothing in the file, the closing of the Workbench), so a change that another Workbench wrote stays. Each change is one undo step (`Ctrl+Z`, `Ctrl+Y` while the System tab shows, or **Edit > Undo**); the tooltip of the head names what Undo takes back. A change that the model refuses (a name that is taken, a subsystem in itself) changes nothing, and the status bar tells why.

Everyone may edit: there is no edit mode. While a Workbench shows the diagram, a lock file `.system.blocks.yaml.lock` is next to the file. A second Workbench shows the diagram read-only, with a line that says who has it, and **Edit anyway**; while it is read-only it reads the file again within two seconds when the other one writes it. A write-protected `system.blocks.yaml` is shown read-only too, with a line that says so and **Make writable**, which gives you write permission on the file and goes on; a project folder that you may not write in is shown read-only with no button. The comment lines at the top of the file stay when the Workbench or a command writes it. A file changed by another program (Git, a text editor) is read again when the Workbench comes back to the front. When the file changed on the disk since the Workbench read or wrote it (another Workbench after **Edit anyway**, `blocks rename`, a synced folder), a change made here is put on the file as it is then, block by block, link by link (by `id`) and field by field, so that the changes of the other one stay; Undo then starts again from there. When both changed the same item in different ways, nothing is written over the newer file, the status bar names the item, and the change stays in the window as not saved until you come back to the window and the file is read again. `blocks rename`, `import-list` and `new-harness` add a note when a Workbench has the diagram open.

The System tab writes the places of every block and subsystem (`x`, `y`, `width`, `height`) into the file. A file without places opens with the automatic layout; the first change writes it.

## Rename a block, a connector or a harness

Names stay editable (blocks, ports, links, connectors and harnesses): when OBC becomes `OBC-A` because a redundant copy comes in, or a connector gets a new name, the harnesses that name it follow. A harness names what it plugs into in its sidecar: `mates_device` (a block, by name), `mates_harness` (another harness of the folder, by its file name without `.yml`) and `mates_connector` (the connector of that harness). Before anything changes, a window lists every value of the other sidecars that names the old name, one line each (`W001.meta.yaml: J1 mates_device OBC -> OBC-A`), with three buttons:

- **Change them too** (the default): those values get the new name. Each sidecar keeps a `.bak` copy; only those values change, so its comments and its layout stay. The harness `.yml` files never change.
- **Cancel** (also Esc): nothing changes, the old name stays, and no file is written. **Edit > Redo** does not bring the cancelled rename back.
- **Only here**: only the name you typed changes. The other sidecars keep the old name: `blocks verify` then shows those harnesses as `not-in-diagram`, and `drc --project` reports an inline pair as `inline-pair`.

No window comes when no other sidecar names the old name.

| You rename | Where | The other sidecars that follow |
| --- | --- | --- |
| A block or a subsystem | **Name** in the Properties of the System tab; `blocks rename OLD NEW` | Each `mates_device: OLD`, and the key `OLD` of `devices` in `config/naming.json` (and `config/kinds/<KIND>/naming.json`), so that its own endings and prefixes follow it; a key that the file has for the new name already is left and listed. When the open harness has unsaved changes, its values change under those changes: `Ctrl+Z` in the main window takes back only your own edits, and the rename is undone with `Ctrl+Z` on the System tab. They change at once, with the diagram, as one undo step: `Ctrl+Z` writes them back, value by value, so a later save of the same sidecar (a new label) does not stop it. A value that was changed since is left as it is, and a message box names its file. A block whose ports come from a device of its old name keeps them: the rename writes `library: <device>` into the block. |
| A port of a block | **Edit port…** on the System tab (a double-click on the port) | Each `mates_connector: OLD` beside a `mates_device` of a block of that device (its copies too), and each `library: DEVICE:OLD`. They change with the device file, as one undo step. |
| A link (an interface) | **Name** in the Properties of the System tab | The `interface:` of the connectors at the two blocks of the link, in each harness tied to it (by `implements` or by name). The connector library is not changed: a device is shared. A harness tied to another link of the same name too is left as it is, and the status bar names it. |
| A connector | **Name** in the Inspector; `rename-connector HARNESS OLD NEW` | Each `mates_connector: OLD` beside `mates_harness` naming this harness (the other half of an inline pair). In the Workbench they change when you save the harness, so the files on disk always agree; **Undo** of the rename before the save leaves them. |
| A harness | **File > Save as…** under a new name in the same folder | Each `mates_harness` naming the old file name (and the `mates_connector` of a connector renamed before the save). The old file stays on disk, so the window asks each time. A save into another folder changes nothing. |

When the harness open in the Workbench follows a block rename, saved work is read again; unsaved work gets the new value as one undo step, so its save keeps it. Only the sidecars of the project folder itself are read (the same folder as `blocks verify`, not subfolders). A sidecar that cannot be read is listed and left as it is.

## Harnesses against the diagram

`harness-design-studio blocks verify` (and **Check** on the System tab) compares the harnesses of the project folder with the planned interfaces. It reads every `.yml` file of the folder with its sidecar, and writes nothing.

- A harness that names the interfaces it implements (sidecar `harness.implements: [IF-1, IF-3]`, see [Implements](META_FORMAT.md#implements)) implements **exactly those**, whatever the interface names of its connectors say. Each one must be a real tie: the interface is in the diagram, a connector of the harness mates each of its two blocks (`mates_device`), the harness kind is a model of both blocks, and no other harness of the same kind implements it too. Otherwise the interface has a **problem** (an error, the same as the rule `interface-tie` of the harness). A link of such a harness between two blocks that its list leaves out is the warning `not-listed`.
- A harness without `implements` **implements** a planned interface when its end connectors mate the two blocks (`mates_device`, the block name) and one of them names the interface (`interface` of the connector sidecar, see [META_FORMAT.md](META_FORMAT.md)). The names compare without case, spaces, `-` and `_`: `28V power` is `28 V power`.
- A harness link between the two blocks without an interface name implements the planned interface of that pair when only one of them is still open (finding `not-named`).
- **Tie by id.** A tie by name breaks without a word when a name changes on one side only (a link renamed, a typo in an imported harness). **Check** on the System tab says which harnesses are tied by interface name only and offers **Tie by id…**: after the list of sidecars, it writes the ids of the links each one builds into its `harness.implements`, as one undo step (each sidecar keeps a `.bak`; a sidecar saved since is left by Undo and Redo, and a message box says so). The same on the command line: `blocks verify --tie` lists the sidecars first and writes them, `--dry-run` only lists. A harness is tied only when its names tie it without doubt: each link it counts for carries its interface name, no other link of the same pair has that name, and the tie by id would hold (no error of the rule `interface-tie`, for example a kind that is no model of both blocks). Every other harness tied by name is listed with the reason and left as it is. The sidecar keeps its comments and layout: only the line `implements: [IF-n]` is added.
- **Per model:** an interface between two flight blocks needs one harness per model that both blocks have (see [Harness per model](#harness-per-model)); the harness kind (`harness.kind`) says which model a harness is for. An interface to an EGSE, GSE or facility block needs one harness of any kind (`any`).
- **Inline connectors:** an interface that a panel break, a bulkhead or a separation connector splits into two or more harnesses is one link when the inline pairs match (sidecar `mates_harness` and `mates_connector` in both harnesses, see [Inline connectors](META_FORMAT.md#inline-connectors)). The harnesses of the chain implement it together: by name, the link counts for all of them (`FM: W010.yml, W011.yml (OBC J2 - Payload J1)`); with `implements`, each harness of the chain may name the interface, the devices that the chain mates count for each of them, and they are no second claim on it. A pair that does not match leaves each half `inline, not traced`; `drc --project` lists it as the warning `inline-pair`.

For each planned interface and model the state is *done* (with the harnesses), *started* (its harnesses name it in `harness.implements` and mate both blocks, but none has a wire between them yet, as **Diagram > New harnesses…** makes them: `FM: W002.yml (OBC J1 - TRX J1) (no wire yet)`), *lines missing* (built without a wire for some lines of its interface type, see [Lines a link must carry](#lines-a-link-must-carry)), *open* (no harness yet) or *problem*. A link with lines missing is not done: it counts as open and as one with a problem. A started link is not done: the summary counts it apart (`1 done, 2 started (no wire yet) and 0 open`), the System tab head too, the drawing does not draw it as built, **Highlight > Not built yet** lights it and the trace matrix names its harness with `(no wire yet)`. An open interface is work to do, not a fault. A problem is an error: `blocks verify` then gives code `1`. A harness whose kind is no model of both blocks and that names the interface in `implements` (the error `kind-not-model`) has no model to hold its problem: the line is magenta in every view that shows the interface, and the interface counts as one problem there (`problems` of the summary and of the JSON).

**Box connectors.** For each model that a harness builds, `blocks verify` also names the box connectors at both ends of the link, in the direction of the interface: `OBC J5 - PCDU J1`. They are the `mates_connector` of the harness connectors that carry the link: those of its links between the two blocks with the name of the interface, else those that carry no other planned interface of the pair. A harness that has no wire between the two blocks yet gives its connectors that mate each block. A connector without `mates_connector` reads `not given`; several connectors at one end read `J2, J3`. The text gives them after the harnesses (`FM: W001.yml (OBC J5 - PCDU J1)`), the project report in the column *Box connectors* of *Planned interfaces*, and the JSON in `connectors`.

**A box connector taken twice.** A box connector takes one plug. When two or more harnesses of the same kind name the same box connector (sidecar `mates_device: PCDU`, `mates_connector: J3`), only one of them can be mated: `blocks verify` and **Check** on the System tab give the warning `box-connector-shared` once for the box connector (the first line of the **Check** window counts every error and warning of the diagram and of the harnesses and names the first three: *Found 1 warning: box-connector-shared PCDU J3. Read them below.*; it says *Nothing found* only when nothing was found), `PCDU J3: PCDU J3 takes W104 and W117, both FM: a box connector takes one plug, so only one of them can be mated.` The rule of the same name gives it in the rule report of each of the harnesses (the **Check** of the harness in the Workbench, `drc FILE`), so it shows while the harness is made, and `drc --project` counts it with the other warnings of each harness ([ECSS_RULES.md](ECSS_RULES.md)). Only harnesses of the same kind count, and only kinds that take a box connector alone: an FM and an EM harness on PCDU J3 are for two units. By default the models of the project count, and a test harness of a kind that is no model (such as `TVAC`) does not: it replaces the flight harness on the bench. A team says otherwise in `config/types.json` with `alone_on_box` on a kind (**Types of the project…**, *Takes a box connector alone*): ticked on its *Bench* kind, two bench harnesses planned onto one flight connector give the warning; unticked on `FM`, FM harnesses mated one at a time do not (see [Your own types](#your-own-types)). A box connector of a block without models (EGSE, GSE, facility) is not counted. The names compare as written; a name that is no block or no connector of the library device is the warning `box-connector-unknown` of the harness (`not-in-diagram`, `port-not-on-device` in `blocks verify`), with a case-only near match named. Nothing else is judged: no pin, wire or value. To fix it, pick a free box connector of the device (**Mates connector** in the Inspector) or set the right kind; when the harnesses are mated one at a time on purpose, waive the warning of the rule with the reason in each of the harnesses: each rule report keeps its own warning until its harness waives it. When every harness that takes the box connector waived it, `blocks verify` lists it as waived (`WAIVED box-connector-shared PCDU J3: ...`, JSON `waived`) and does not count it. A kind whose *Takes a box connector alone* is unticked (its own `alone_on_box: false`, such as a model the team unticked) is not checked, and that is said, never passed in silence: the rule report of each of its harnesses lists `box-connector-shared` under *not checked* with the reason (and the box connectors that another harness of that kind names too: `; PCDU J2 is also named by W101`), and `blocks verify` lists each box connector that two harnesses of that kind take as `NOT CHECKED box-connector-shared PCDU J2: PCDU J2 takes W101 and W102, both Flatsat; not checked, ...` (JSON `not_checked`), not counted. A kind that is no model and has no word of its own (`TVAC`) is not counted by default and passes, as before.

| Code | Severity | What it finds |
| --- | --- | --- |
| `unknown-interface` | error | A harness implements an interface id that the diagram does not have. |
| `not-joined` | error | A harness implements an interface, but no connector of it mates one of the two blocks. |
| `kind-not-model` | error (warning for a harness tied by name) | The kind of a harness that implements an interface is not a model that both blocks have. |
| `claimed-twice` | error | Two harnesses of the same kind implement the same interface. |
| `not-wired` | warning | A harness implements an interface and mates both blocks, but no wire joins them yet. |
| `link-line-missing` | warning | A harness builds a link whose interface type lists `lines`, but has no wire for one of them between the two blocks (see [Lines a link must carry](#lines-a-link-must-carry)). |
| `not-listed` | warning | A harness with `implements` joins two blocks, but its list names no interface of that pair. |
| `not-planned` | warning | A harness joins two blocks with an interface that the diagram does not plan between them. |
| `not-in-diagram` | warning | A harness connector mates a device that is no block of the diagram. A block whose name differs only in case is named (`did you mean PCDU?`). |
| `port-not-on-device` | warning | A harness names a box connector (`mates_connector`) of a block that the library device of the block does not have (the device of its `library`, else of its name; `config/library.json` of the folder). A connector whose name differs only in case is named (`did you mean PCDU J2?`). The rule `box-connector-unknown` of the harness gives the same in **Check** and `drc FILE` (HF5-06). |
| `not-named` | warning | A harness joins two blocks without an interface name. |
| `no-kind` | warning | A harness that implements an interface has no kind, so it counts for no model. |
| `redundant-shared` | warning | The two links of a redundant pair (`redundant_with`) are built in the same harness, or pass the same box connector of a block, for one model. See [Redundant pairs](#redundant-pairs). |
| `box-connector-shared` | warning | Two or more harnesses of the same kind (a model, or a kind marked `alone_on_box`) name the same box connector (`mates_device` and `mates_connector`), not one of a block without models. See [A box connector taken twice](#harnesses-against-the-diagram).

While the diagram has an error ([The check](#the-check)), nothing is compared. A link that ends at an inline connector (not traced to a box) is left out.

`--json` writes one object: `format` (`"hds-blocks-verify"`), `version` (`1`), `file`, `model` (the `--model`, or `null`), `harnesses` (the file names), `done`, `started`, `open` and `problems` (the counts), `interfaces` (one object per planned interface: `id`, `from`, `to`, `name`, `type`, `harnesses`, `problem` (true or false) and `models`, a list of `model`, `state` (`done`, `started`, `lines-missing`, `open` or `problem`), `harnesses`, `connectors`, the box connectors `{"from": ["J5"], "to": ["J1"]}`, with `null` for a connector that is not given and empty lists while no harness builds it, and for `lines-missing` also `missing`, the lines that a harness of the model has no wire for; for a type with `lines` also `lines`: `wanted`, the lines of the type, and `harnesses`, one object per harness with a wire between the two blocks, with `harness`, `missing` and `seen`, the signal names it saw) and `findings` (`severity`, `code`, `target`, `message`), and `waived` (the same keys, for the warnings that every harness involved waived), and `not_checked` (the same keys, severity `note`, for the box connectors that two harnesses of a kind with *Takes a box connector alone* unticked take; not counted).

## Connect the dots: status and new harnesses

The AIT engineer uses the diagram as the map of the harnesses to build, on the same System tab:

| To do this | Do this |
| --- | --- |
| See which interfaces have a harness | **Show** on the toolbar: *All models*, or one model (`FM`, `EM`, `QM`, `Flatsat`). Each line then shows its state: **solid**, in the colour of its type, with the harness names on its label (`RS422 data: W101`); **grey and dashed**, *not built yet*; **magenta**, a problem; pale and dotted, not needed for the model shown. With *All models* a line is solid only when every model it needs has its harness (`28 V power: FM W001; EM not built yet`). A built line has the **box connector** at each end, inside the block where the line meets it, like a port (`J5`), a little higher or lower along that side when the picture of the block is in the way, or on the line next to the block when the block has no room for the name. In an exported picture, the label of a line shorter than its label (two blocks side by side) that has to sit off the line is tied to it by a thin line. With *All models* the names are shown only when every model uses the same connectors; choose a model to see its own. *Plan* shows the plan without harnesses or connectors. The head of the tab counts the interfaces done, open and with a problem. When the folder has harnesses, the tab opens with *All models*, else with *Plan*. |
| Look at one kind of link among many | **Highlight** beside **Show** (also in the **Diagram** menu): tick one or more **interface types** of the project (`Power`, `Data`, …, from `config/types.json`), or choose **Not built yet** (the links with no harness for the model that Show shows; a link that the model does not need is not counted), **A field left empty** (blocks and links with an own field of their type that has no value), **Redundant pairs** (the links of each [redundant pair](#redundant-pairs) and the blocks at their ends), **Across the boundary of…** (the links with one block inside a subsystem and one outside, see [Interfaces across a subsystem boundary](#interfaces-across-a-subsystem-boundary)), **Harness kind** (one tick per harness kind of the project, such as `Bench`: the links that the harnesses of that kind build, tied by id or by name as **Check** ties them, and the blocks at their ends, so that a test set-up shows alone, whatever **Show** shows; a kind that builds no link says so: *Highlight: harness kind TVAC, 0 of 16 links (no harness of this kind builds a link)*) or **Requirement ID…** (blocks and links that name it; the IDs of the diagram and of `config/requirements.csv` are offered) or **Changed since…** (what was added or changed since a Git revision, see [Changes since a revision](#changes-since-a-revision)). The matching links and blocks, the blocks at the ends of matching links and the frames that hold them stay as they are; the rest is drawn faint. The button stays pressed (its tooltip names what it shows), and the head and the status bar count it: *Highlight: Power, 14 of 52 links*. **Nothing**, or **Esc** on the canvas when nothing is selected, draws every item as it is again. A highlight is a view only: it is not saved and Find still finds and selects a faint item. **Export picture…** with a highlight on asks first: the highlighted picture or the whole diagram (see [A picture of a highlight](#a-picture-of-a-highlight)). |
| See the harness that is open in the Workbench | Its lines have a yellow halo on the canvas, and the status bar names it. Exported and copied pictures have no halo: they do not depend on which harness is open. |
| See the state of one block or interface | Select it: the Properties list the interfaces of a block with their state, and the state per model with the box connectors at both ends (`FM: W001 (OBC J5 - PCDU J1)`) and the findings of an interface. |
| Make the harnesses of many links at once | Select the links (none selected: every link) and choose **Diagram > New harnesses…**. One row per link: a tick, the **Harness name** (the next free name of the series of the harnesses of that kind, such as `W108`), the **Kind** and **Built already**. A link that a harness of the kind builds already starts unticked and names that harness. **For model** fills the rows again for one model (or, per link, a model not built yet). **Create** writes one harness file pair per ticked link at once in the project folder, each made as **New harness…** makes one (end connectors from the library devices, `harness.kind`, `harness.implements`, no wires); a name that a file of the folder has is refused in the window, and no file is overwritten. The lines turn built; double-click one to open its harness. Command: `blocks new-harness IF ... \| --not-built [--model MODEL] [--dry-run]`. |
| Build a harness for one or more interfaces | Select the interfaces (Ctrl+click for several, for example data and power to the payload) and click **New harness…** (`Ctrl+Shift+H`). Choose the kind (the model the harness is for) and, for each block with a library device, its connectors (those whose `interface` is the name of the interface are ticked). The Workbench opens a new harness, not saved, with **only its end connectors**: the connectors of the library device (with `mates_device`, `mates_connector` and the library data), or one connector named after the block, with one pin, to fill in. The sidecar gets `harness.kind` and `harness.implements`. Add the cable and the wires as for any harness, then **Save**: it suggests the project folder. |
| Tie the open harness to interfaces | Select them and click **Diagram > Implement in open harness** (also in the Properties of an interface): their ids go into `harness.implements` of the harness in the Workbench (one undo step there). |
| Go from a harness to the diagram | In the Inspector of the harness (click an empty place of the canvas), **Implements** shows what each interface is ("IF-3: OBC ↔ Payload, RS422 data"); **Show in block diagram** shows the System tab with them selected. |

The System tab reads the harnesses of the folder when the status is shown, and again after a harness is saved or changed on disk (**Diagram > Read harnesses again**, `F5`, forces it). **Export picture…** and **Copy as picture** write what the canvas shows, with the status; `blocks export` always draws the plan.

The diagram never writes wires, pins or cables into a harness (CLAUDE.md rule 1): **New harness…** and **New harnesses…** write only end connectors and sidecar fields, on your click.

## From a link to its harness

The System tab is also the canvas of the harness work. The project is the folder of the open harness; with no harness open, the last project that you opened, and the next new harness belongs to that folder.

| To do this | Do this |
| --- | --- |
| Open the harness of a link | Double-click the link, or select it and click **Open harness** (toolbar or **Diagram** menu). A link with several harnesses for the model shown asks which one. The harness opens on the Harness tab. |
| Start the harness of a link | Double-click a link that has no harness for the model shown, or select links and click **New harness…**: the dialog (kind and end connectors), then a new harness with only its end connectors, not saved, in the project folder. |
| Start it from two ports | Drag from a port to the other block of a planned link that the port serves: that link, as a double-click on it, and a new harness starts with the dragged ports as its end connectors. With several planned links between the two blocks, they are selected: double-click the one to build. A drag from a port to any other block adds a link (see [Draw and edit on the System tab](#draw-and-edit-on-the-system-tab)). |

The tab reads the diagram and the harnesses of the folder again after a harness is saved and when the Workbench comes back to the front.

## Ports: the connectors of a block

On the canvas of the System tab, a block shows its box connectors as **ports**: small tabs on its edge, like the pieces of a puzzle, with the connector name beside them. The ports are not stored in `system.blocks.yaml` (the diagram holds no connectors, CLAUDE.md rule 1); the Workbench finds them each time:

- the connectors of the **library device** of the block (**Library device**, else a device of the block's name), each with the interface name of its library entry (`interface` of the connector sidecar);
- the box connectors that **built harnesses** mate at the ends of a link (`mates_connector`), for the model shown, also when the library does not have them.

A port **serves** a link when a harness builds the link through it, or when its interface name is the name of the link (compared as `blocks verify` compares them: without case, spaces, `-` and `_`). A port sits where the line of its link meets the block; a port that serves no link waits on the bottom edge.

| The port | Means |
| --- | --- |
| Filled in the colour of the link type | A harness builds the link through this connector. |
| Outlined in the colour of the link type | The link is planned through this connector (same interface name), not built yet for the model shown. |
| Grey, dashed | Free: it serves no link. |

The tooltip of a port says its interface, the links it serves and the harnesses that build them. A block without a library device and without built harnesses has no ports and works as before. A link never needs ports: name a link, give a block its library device, or build a harness, and the ports follow.

**Make the ports on the canvas.** You can also draw the ports yourself, so every port of an example can be made again in the tool. **Add port…** (the menu of a right-click on a block) writes one connector into the library device of the block: the device of **Library device**, else the device of the block's name. When the library has no such device, it is made (`<device>.yml` and its sidecar in the library folder), and a block without **Library device** gets it. When the project has no connector library yet, the Workbench asks to make `library/` in the project folder, and `config/library.json` then names it. The new connector has its name, its interface name and one pin `1` to fill in: the tool gives it no connector type, part or pin list. Give it those in **Insert > Devices…**. The device file stays pure WireViz. All blocks with the same device (copies of one unit) get the port, and the window says which blocks those are.

A double-click on a port renames it or changes its interface, and **Remove port** takes it away. The last port of a device leaves the device with no ports: its file stays in the library (`connectors: {}`, still pure WireViz, the file before in `<device>.yml.bak`), so the block keeps its **Library device** and **Add port…** puts a port on the same device again. A device goes only in **Insert > Devices… > Remove device…**, which asks first and names the harnesses of the folder that use it (the files keep their `.bak`). `library add-device` refuses a device with no ports and says how to give it some. Renaming a port that a harness plugs into (`mates_connector`) lists the harness sidecars that name it, with **Change them too** and **Only here** (see [Rename](#rename-a-block-a-connector-or-a-harness)). Removing such a port asks first: the harness keeps the old name and then names a connector that the device does not have, so change the harness too. A port that only a harness gives (no connector of the device) is changed in that harness. Each change is one undo step: Undo writes the device files back as they were, and Redo as they were after it, but only when a device file still holds what the step left. A device edited since (in **Devices…**, **Edit device…** or a text editor) is left as it is, and a message box says so. Each device file that Undo or Redo replaces or removes keeps a `.bak` copy.

## One subsystem with its partners

A document often needs a figure of one part of the system: "the power subsystem and everything it connects to". `harness-design-studio blocks export [DIR] --subsystem NAME` draws it as `system.blocks.NAME.svg` and `.png`; on the System tab, **Diagram > Export subsystem picture…**, the menu of a frame (right click) and the arrow of the **Export** button do the same.

| The picture holds | How it is drawn |
| --- | --- |
| The subsystem `NAME` with all it holds, nested subsystems too | As in the whole drawing, in its frame. |
| Each block outside the subsystem that has an interface with a block inside it (a *partner*) | Outside the frame, pale, with the name of its own subsystem above its name (nothing above it for a block at the top of the diagram). |
| Each interface with at least one end inside the subsystem | As in the whole drawing. An interface between two partners is left out. |

The title is the title of the diagram followed by "NAME and its partners"; the legend explains the pale blocks. The picture is always laid out automatically (the places of the file are for the whole diagram), so the same file always gives the same bytes. Nothing is stored: the file keeps one diagram, and the whole drawing of `blocks export` does not change. The command draws the plan; the System tab draws what its canvas shows, with the status of the links when **Show** is set. A diagram with an error is not drawn.

## Interfaces across a subsystem boundary

A systems engineer agrees the interfaces between the teams: the platform and the payload, a unit supplier and the integrator. These are the links that cross the edge of one subsystem: one block inside it and one outside. A link from a block of a subsystem inside it (`Flatsat table > Power > PCDU` for the boundary of `Flatsat table`) crosses it too, which a list made by hand easily leaves out; a link between two blocks inside, or two blocks outside, does not.

| To do this | Do this |
| --- | --- |
| See them on the canvas | On the System tab, **Highlight > Across the boundary of…** (also in the menu of a frame, right click) and choose the subsystem; with one frame selected it takes that one. The links across, the blocks at their ends and the frame of the subsystem stay as they are; the rest is faint. The frame of the subsystem is drawn with a thick line in the accent colour and its name in that colour, so it stands out from the frames that stay as they are only because they hold a lit block (on the canvas and in the picture). The head counts them: *Highlight: across the boundary of Payload, 2 of 16 links*; a subsystem that no link crosses says *(no link crosses it)*. A folded subsystem lights its bundle lines. A view only, as every highlight. |
| Give them to the other team as a list | `harness-design-studio blocks list [DIR] --boundary NAME` prints one row per link; `--export payload-icd.ods` (or `.csv`, `.txt`, `.json`) writes it. **Diagram > Export list…** of the System tab, `blocks list --export FILE.ods` and **File > Project report…** add one sheet *Boundary NAME* per subsystem that a link crosses. Each sheet has a name of its own: when two subsystems give the same sheet name (`Power/Data` and `Power-Data`, as a sheet name takes no `/`, or `Power` and `power`, which a spreadsheet reads as one), the later one gets `(2)` (`Boundary Power-Data (2)`), and the page header of a sheet whose name does not show the subsystem as it is names it in full (`… boundary of Power/Data`). |
| Put them in a picture for a review | **Export picture…** with the highlight on (`system.blocks.highlight-boundary-Payload.svg`), or `blocks export [DIR] --highlight boundary:Payload` (see [A picture of a highlight](#a-picture-of-a-highlight)). |

The columns of the list and of a sheet *Boundary NAME*: *ID*, *Interface* (its name), *Interface type*, *Inside block*, *Inside at* (its subsystems, outermost first), *Outside block*, *Outside at* (`top level` for a block in no subsystem), *Link drawn from* (the block the line is drawn from, its `from` in the file: a drawing direction, not the direction of a signal or of power), *Lines* (the [lines its type must carry](#lines-a-link-must-carry)), *Requirements*, *Built by* (per model, the harnesses that build it, as **Check** ties them: `Flatsat W103; EM not built yet`, `W207` for a link to an EGSE block; `not known` while the diagram has an error; while a harness of the folder cannot be read, the others are still read, and only a model that they leave open reads `not known (W103.yml cannot be read)`, because that harness could build it: `Flatsat W107` stays) and *Notes*, then one column per [own field](#your-own-fields) of the interfaces (in a sheet, only the fields that a link of that sheet has a value for, so that it prints large enough on A4; the `.csv` and the `.json` keep every field). Nothing is stored in `system.blocks.yaml`: the boundary is worked out from the subsystems each time.

`blocks list --boundary NAME --json` writes one JSON object: `format` `"hds-blocks-boundary"`, `version` `1`, `file`, `subsystem`, `path` (the subsystems that hold it), `inside` (its blocks, at any depth), `built_by_known` (`false` while *Built by* of a link is not known), `unread` (the harnesses of the folder that cannot be read) and `links`, one object per link: `id`, `name`, `type`, `inside`, `inside_path`, `outside`, `outside_path`, `drawn_from` (the block the line is drawn from), `lines`, `reqs`, `fields`, `notes`, `built_by` (the text of *Built by*, `null` while the harnesses were not checked) and `built_by_known` (`false` when it holds `not known`).

## A PDF for a review

A review board reads the block diagram on paper or as a PDF, and a PNG shrunk into a slide makes the labels unreadable. **Diagram > Export picture…** (and **Export subsystem picture…**) offer *PDF for a review, A3 landscape* and *PDF for a review, A4 landscape* beside SVG and PNG (a name typed without `.pdf`, `.svg` or `.png` gets the ending of the file type chosen: `review_board` with the A4 filter writes `review_board.pdf` on A4, and when `review_board.pdf` exists already it asks before it replaces it); on the command line it is `harness-design-studio blocks export [DIR] --pdf [--paper A4]` (default A3).

The PDF is one landscape page. At the top is a title line, so that nobody comments on an old picture:

```
Project flatsat  ·  system.blocks.yaml  ·  Git 1a2b3c4d5e  ·  2026-12-18
```

It names the project (the folder), the file (and the subsystem of a subsystem picture), the Git revision of the file (`+ changes not committed` when the file differs from that commit; `not in Git` outside a repository), the date of the export and, when subsystems are drawn folded, their names (`folded: AOCS`), so that a review board knows that their units and links are not on the page. Under it is the same drawing as **Export picture…** gives as PNG (on the System tab with the status of the links, from the command line the plan), fitted to the sheet and printed at 300 dpi with Pillow. It is a picture in the PDF (lossless), with an invisible layer of text over it: the title line and every label of the drawing at its place, so that a reviewer can search for a unit, copy a name into a comment or have the page read aloud; the picture is the same with or without it (HF7-28). Characters beyond the Western European set are `?` in that text layer; the picture shows them. The message after the export says how high the smallest text prints, for example *smallest text 2.0 mm* on A4: when that is too small to read, take A3 or export one subsystem. A small diagram grows to at most twice its size on the screen. The file holds no date of its own besides the title line, so the same diagram and title line give the same bytes. Harness drawings are not changed: they print from the HTML page of WireViz.

## Changes since a revision

The block diagram is the baseline of the system. For a change request or a review board, `harness-design-studio blocks diff [DIR] --since REV` lists what changed in the plan since a Git revision (a tag such as `v2`, a branch or a commit): blocks, subsystems and interfaces added, removed or changed, field by field. It reads the file of the revision with the local `git show`; it never reaches a remote.

| Item | The same item when | Compared fields |
| --- | --- | --- |
| Title | — | `title` |
| Subsystem | it has the same name | `parent`, `notes` |
| Block | it has the same name | `type`, `models`, `subsystem`, `library`, `notes` |
| Interface | it has the same `id` | `from`, `to`, `name`, `type`, `notes` |

Every other field that the file gives is compared too. The places on the canvas (`x`, `y`, `width`, `height` and the `route` of an interface) are not: moving a box or a line is not a change of the plan. A renamed block is one change, `renamed: TRX -> TRX-A`, when each interface of the block that went away now ends on the new one at the same end; its interfaces show `from` or `to` changed. The link ends decide: a block renamed and changed in one go (a new letter and a note) is still one renamed block, with the fields that changed listed under it (`renamed: OBC -> OBC-B`, then `notes: … -> …`), and the review picture says `renamed: OBC -> OBC-B (notes changed)`. A block without any interface tells nothing by its ends: it counts as renamed only when it is the same except its name. An interface with a new `id` and nothing else changed is `renamed: IF-9 -> IF-17` too. When two items would fit (two new blocks with the same links or values), or a link did not move with the block, they stay one removed and one added item: nothing is guessed from a similar name. A renamed subsystem is one removed and one added subsystem, and its blocks show `subsystem` changed (HF7-26).

The changes are printed as text, and with `--export` also written to `.ods` (one sheet *Block diagram changes*, one row for each changed field: `Change`, `Item`, `Name or ID`, `Interface` (the blocks and the name of an interface), `What`, `Before`, `After`) or `.txt`. See [harness-design-studio blocks](CLI.md#harness-design-studio-blocks) for the exit codes.

For the harnesses and the diagram together (one list for a review board: the harnesses added, removed, renamed and changed, the diagram changes and the change register rows added), use **File > Changes in the project since…** or `harness-design-studio diff --project DIR --rev REV` (see [What changed in the project since a revision](CLI.md#what-changed-in-the-project-since-a-revision)).

**See the changes on the diagram.** Reviewers who compare two printouts by eye miss a changed interface. Two views show the same changes on the drawing:

- On the System tab, **Highlight > Changed since…** asks for the revision: the tags of the repository are offered, the latest first, and any revision can be typed (a branch, a commit, `HEAD~1`). The blocks, links and frames added or changed since then stay as they are, with the blocks at the ends of a changed link so that the link reads; the rest is drawn faint. The added or changed items carry the marks of the exported picture (a dashed blue outline round each block and frame, a pale blue band under each link, and the line under the title), so that the unchanged blocks at the ends of a changed link do not look changed. The head counts them and names what was renamed and what was removed: *Highlight: changed since v2, 2 blocks and 3 links outlined, renamed: TRX -> TRX-A, removed: IF-9 (OBC - STR)* (three names of each, then *and 4 more*). An edit made now counts at once. It is a view only, as every highlight: nothing is saved. **Export picture…** asks, as with every highlight, whether to write the highlighted picture (with these marks) or the whole diagram (no marks). Without Git, outside a repository or with a revision that Git does not know, the status bar says why and the highlight stays as it was. A revision that has no `system.blocks.yaml` in the folder counts every item as added.
- **Export picture with changes marked…** (in the Export menu of the System tab) and `blocks export --mark-changes REV` write the picture for the review board: SVG, PNG or the PDF page, with a dashed blue outline round each added or changed block and frame (and round a folded subsystem that holds one), a pale blue band under each added or changed link, and a line under the title that says what the outlines are, how many the picture shows, what was renamed (`renamed: TRX -> TRX-A`; the block is outlined under its new name) and what was removed. The Workbench takes the revision of the Changed since… highlight when that is on, else it asks, and offers the file name `system.blocks.changes-since-REV.pdf`. The command writes `system.blocks.changes-since-REV.svg` and `.png` (with `--pdf`, the `.pdf`) into the project folder or the folder of `-o`, for example `system.blocks.changes-since-v2.svg`. So the marked picture never replaces the plain picture `system.blocks.svg`, `.png` or `.pdf`. A plain export never carries marks. When the folder had no block diagram at the revision (it was moved or renamed in Git since), every item is outlined and the legend and the command say why: `v1 has no block diagram in this folder: every item is new`. To see what changed in the harnesses (the interfaces and box pins they build), use `harness-design-studio wires --project DIR --since REV`.

## A picture of a highlight

Systems engineers show a review board one part of the system: the power tree, the data links, what is not built yet. **Highlight** shows it on the canvas, and a picture of it keeps the title line, the Git revision and a size that prints, which a screenshot of the canvas does not.

- On the System tab, choose a **Highlight** and then **Diagram > Export picture…** (or **Export** on the toolbar). It asks: *A highlight is on (power). Export the highlighted picture (power), with the rest drawn faint and the highlight named under the title, or the whole diagram?* **Highlighted picture** is the default button (Enter), **Whole diagram** writes the plain picture, **Cancel** writes nothing. The file name offered names the highlight (`system.blocks.highlight-power.svg`, `system.blocks.highlight-not-built-FM.svg` with **Show** FM, `system.blocks.highlight-kind-Bench.svg`), so that the plain picture is not replaced. The picture is what the canvas shows: the same items faint, with the status of **Show**; with **Changed since…** on, the changed items carry their marks. Not built yet names the model of **Show** (`not built yet for FM`; `for every model` with **Plan** or **All models**); a model that no block is planned for gets no count (*no block is planned for FM*). **Export subsystem picture…** asks the same, and its row counts what is on its page. Without a highlight nothing is asked.
- On the command line: `harness-design-studio blocks export [DIR] --highlight WHAT` with the choices of the menu: an interface type (`power`, `power,data`, `type:KEY`), `not-built` (with `--model MODEL` for one model), `field-empty`, `redundant`, `req:ID`, `changed:REV` (the picture of **Changed since…**: the changes outlined and the rest faint), `kind:KIND` (the picture of **Harness kind**: `kind:Bench` writes `system.blocks.highlight-kind-Bench.svg`) or `boundary:NAME` (the picture of **Across the boundary of…**: `boundary:Payload` writes `system.blocks.highlight-boundary-Payload.svg`). `--model` for a model that no block of the diagram is planned for gives code `2`. It writes SVG and PNG, or `--pdf`; `--subsystem NAME` and `--mark-changes REV` go with it (`--mark-changes` not with `changed:REV`, which marks the changes itself). See [the command line](CLI.md#harness-design-studio-blocks).

What the highlight leaves out is drawn pale, as on the canvas (its lines, fills and pictures 60 % of the way to the paper, like the opacity 0.4 of the canvas; its names and labels only as far as they stay readable on paper, at a contrast of at least 3.5:1, so a printed review can still read which link or block a faint item is), and a row under the title names the highlight and counts it, then says what faint means: `Highlight: power, 8 of 16 links · faint: not in the highlight (nothing is removed)`, with a dark and a pale box in front of it. A faint link is in the plan; it is only outside the highlight. For **Changed since…** the row says `faint: unchanged since v2 (still in the diagram)`; what was removed is named once, in the row of the marks above it. The picture of one subsystem counts what is on its page and then the whole diagram: `Highlight: power, 2 of 4 links on this page (8 of 16 in the diagram)`. A lit link with both ends inside a folded subsystem has no line of its own, so the row names it: `1 of 16 links, 1 inside folded AOCS (on its subsystem picture)`. The title line of a PDF ends with `highlight: power`, so a printed page says that it is not the whole diagram. Not built yet shows what the harnesses of the folder build, so its PDF title line adds `+ changes not committed` to the Git revision when a harness file (`.yml`, `.meta.yaml`) differs from that revision, not only when `system.blocks.yaml` does. Nothing is stored in `system.blocks.yaml`: the project keeps one diagram and no saved views; export the picture again after a change.

## Import a changed list

Systems engineers keep unit and interface lists in spreadsheets. **Diagram > Import list…** on the System tab (and `harness-design-studio blocks import-list FILE [DIR]`, see [the command line](CLI.md#harness-design-studio-blocks)) reads back a list that **Export list…** wrote (`.ods` or `.csv`) after it was changed in a spreadsheet, so that the changes need not be typed again. Only the layout of Export list is read; it is no drawing import.

- **What is read:** the sheet *Interfaces* (the `.csv`): one row per interface and one row per block without an interface; and the sheets *Block fields* and *Interface fields* of the `.ods`. The sheets of sums are worked out and not read.
- **New rows:** a block name that the diagram does not have adds a block of the type of its row (`From type`, `To type`: the name of the type, as the list writes it, or its key), in its subsystem (a subsystem of the path that the diagram does not have is added). On the canvas the new block gets a free place in its frame, or a free column right of the drawing. A row without an `ID` adds an interface (with the next free id); a row with an `ID` the diagram does not have adds the interface under that id. A row without a known `ID` that joins the same two blocks with the same name as one link of the diagram adds nothing (`same as IF-1 …; not added (give it the ID IF-1 to change IF-1)`), so a list whose ID column was cleared or retyped does not double every link. IDs are compared without case (`if-3` is read as `IF-3`, with a note). A new block name that differs from a block of the diagram only by case or spaces (`Trx` and `TRX`) is added, and the list says `check: Trx is added, but the diagram has TRX …`.
- **Changed cells** change the type or the subsystem of a block, and the ends, name, type, requirement IDs, notes and own fields of an interface. An empty `From type`, `To type` or subsystem cell of a known block changes nothing. A column that the file does not have (deleted, or renamed to another heading) changes nothing: the list names it (`the file has no column Requirements: the requirement IDs of the interfaces stay as they are`). An empty cell of the columns `Interface`, `Requirements` or `Notes` that the file has takes the value away; such values are listed first, in their own group (`cleared (16): …`). A number cell is read as in the Properties of the System tab: `6,5` and `12.5 W` are read; `1,200 W` (1.2 or 1200?), `1.200 W` and `2.000` (a point with three digits that end in 0, as a spreadsheet in a German locale writes 1200) are refused and listed under *Not read* with their two readings, by the same rule as the Properties. A row that swaps `From` and `To` of a link turns its direction: the list says `From and To swapped (PL -> OBC): the harnesses still match; the link sums count IF-1 the other way now`, and names no harness as not matching (only a link that now joins other blocks does). When a block is in several rows, the rows that change a value must agree; else it stays and the list says why.
- **Renames:** a block is renamed only through rows that keep their `ID`: when every row of an interface of `OBC` gives `OBC-A` in its place and no row names `OBC` any more. Without the IDs, `OBC-A` is a new block. A row that gives From and To the other way round still counts: the name beside the other block of the link is the new name. A block that harness sidecars name (`mates_device`) is offered for the rename: **Rename and change the sidecars too** (on when the window opens; `--carry-renames` on the command line) renames it and gives those sidecars the new name in the same undo step, as a rename in **Name** or `blocks rename` does, and the list names each sidecar value that changes. Off, the old block stays, the new name is not added, and the list says `rename offered`.
- **Harnesses:** when the import moves a link to other blocks or removes it, and a harness of the folder builds that link, the list names it under the change (`built by W105.yml: the harness no longer matches the plan`).
- **What the file does not list stays,** unless **Remove what the file does not list** is ticked (`--remove`). It is off each time: an old copy of the list must not take newer blocks and links away. Subsystems are never removed.
- **Not added:** a block type, an interface type or a field column that the project does not have ([Your own types](#your-own-types), [Your own fields](#your-own-fields)) is reported with its sheet and row. *Harness per model* is worked out from the models of the blocks, which the list does not hold: a cell that differs from what the import works out is reported, and a new flight block has its models to fill in.
- **The text of a `.csv`** must be UTF-8 ("CSV UTF-8" in a spreadsheet program); another text, such as the plain "CSV" of Excel on Windows, is refused with that advice.

The window shows every change first (added, changed, removed, renamed, what stays and what was not read); nothing changes before **Apply changes**. The import is one undo step, saved at once (the old file stays in `system.blocks.yaml.bak`). The flatsat example has such a list: `inputs/blocks-list.csv` adds a second reaction wheel with its two links.

## The list as JSON

`harness-design-studio blocks list --json` (and `--export FILE.json`) writes the list as one JSON object. Every key is always there; a value that the file does not give is `null`.

| Key | Value |
| --- | --- |
| `format` | `"hds-blocks-list"` |
| `version` | `1` |
| `file` | `"system.blocks.yaml"` |
| `title` | The title, or `null`. |
| `subsystems` | One object per subsystem: `name`, `parent`, `path` (the subsystems that hold it, outermost first), `notes`, `sums` (the sums of its blocks, see below). |
| `blocks` | One object per block: `name`, `type`, `models`, `subsystem`, `path`, `library`, `reqs` (a list, empty when none), `fields` (field name to value, `{}` when none), `notes`, `interfaces` (the ids of its interfaces), `partners` (the blocks it has an interface with) and `link_sums` (the sums over its links, see below; `[]` when none). |
| `interfaces` | One object per interface: `id`, `from`, `to`, `name`, `type`, `reqs`, `fields`, `notes` and `models`: the models that need a harness, or `null` when one harness of any kind will do. |
| `fields` | `blocks` and `interfaces`: the field columns (`name`, and `unit`, `kind`, `sum` when given), in the order of the types. |
| `sums` | The sums of the whole diagram. Each sum: `name`, `unit`, `total`, `given` (the blocks with a number), `missing` (the blocks of a type with the field and no number) and `text` (`25 W`, `at least 25 W`, `to fill in`). |
| `link_sums` (of a block) | The sums over the links of the block, with the keys of a sum (`given` and `missing` count links), `links`, the number of links added up, and `direction`: `from` for the links drawn from the block, `to` for those drawn to it (one entry per field and direction). |

## JSON Schema

`harness-design-studio schema` also writes `hds-blocks.schema.json`, the JSON Schema of `system.blocks.yaml`, and gives it to each `system.blocks.yaml` in the settings fragment for VS Code (`yaml.schemas`). See [harness-design-studio schema](CLI.md#harness-design-studio-schema).

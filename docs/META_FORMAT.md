# Sidecar and config format

Harness Design Studio keeps the WireViz `.yml` file pure. It writes no custom key into it. The data that WireViz does not hold goes into two optional places:

- The sidecar `<harness>.meta.yaml`, next to `<harness>.yml`. It holds data per connector, pin and wire, the waivers and the layout.
- The `config/` folder. It holds the team values that the rules need.

Both are optional. A missing value is never replaced by a default. A rule that needs it is *not checked*, and the harness plan shows *to fill in*.

## Contents

- [The sidecar file](#the-sidecar-file)
- [harness](#harness)
- [Implements](#implements)
- [Own fields of a harness](#own-fields-of-a-harness)
- [connectors](#connectors)
- [Inline connectors](#inline-connectors)
- [pins](#pins)
- [wires](#wires)
- [accessories](#accessories)
- [waivers](#waivers)
- [changes](#changes)
- [layout](#layout)
- [Requirement IDs](#requirement-ids)
- [The config folder](#the-config-folder)
- [Config files of a harness kind](#config-files-of-a-harness-kind)
- [derating.json](#deratingjson)
- [emc.json](#emcjson)
- [segregation.json](#segregationjson)
- [parts.json](#partsjson)
- [plan.json](#planjson)
- [naming.json](#namingjson)
- [colours.json](#coloursjson)
- [workmanship.json](#workmanshipjson)
- [library.json](#libraryjson)
- [requirements.csv](#requirementscsv)
- [JSON Schemas](#json-schemas)

## The sidecar file

The name of the sidecar is the name of the `.yml` file with `.meta.yaml` in place of `.yml`: `bench.yml` has the sidecar `bench.meta.yaml`. The commands `drc`, `plan` and `export` read it automatically. To use another file, give `--meta PATH`.

The schema is strict:

- An unknown key is an error. The message gives the path of the key, for example `pins.J1.1.colour: unknown field 'colour'`.
- A value of the wrong type is an error. The message gives the path of the value.
- A key that is written two times in one mapping is an error. This applies to the `.yml` file too.
- Each key must name an object of the `.yml` file: a connector ID under `connectors`, `pins` and `layout`, a pin of that connector, a cable ID under `wires`, and a wire of that cable (`s` is the shield), and a connector or cable ID under `accessories` with the row of one of its accessories. A key that names nothing is an error, also when you save. Remove the key, or add the object to the `.yml` file. Waivers are not checked this way: the rule report lists a waiver that matches no finding.
- A number must be finite: `.nan` and `.inf` are errors. A depth and a strip length must be 0 or more.
- Each field is optional. `null` is the same as a missing field.
- Pin keys and wire keys are text. Pin `1` and pin `"1"` are the same pin. So `1` and `"1"` in one mapping (the pins of one connector under `pins`, or the wires of one cable under `wires`) are one key written twice, and that is an error too: no record is dropped without a word. Each command that reads the sidecar (`drc`, `plan`, `export` and the others) stops with code `1`, and the Workbench does not open the harness (*Cannot open ...*). The message gives the file and the path of the key, names the pin or wire and says that it is written twice; for pin keys it quotes both keys as the file writes them, with the line of the first (`pins.J1.1: the pin 1 is written twice in pins.J1 (as 01 on line 3 and as "1"; the keys are text, so both name the pin 1)`), so you find `01` and not a `1:` that the file does not have. Keep one of the two keys and move the fields of the other one into it. In the same way the pin keys `01` and `1` of one connector (YAML reads both as the number 1) are one pin written twice, and the message names both (`pins.J1.1: the pin 1 is written twice in pins.J1 (as 01 on line 3 and as 1; YAML reads both as 1)`). A pin key such as `010` is refused as well: YAML reads a number with a leading 0 as an octal number (`010` is pin 8); write `10`, or quote it as `'010'`. Only the pin keys of the sidecar are judged this way.

Each error message gives the file, the line and the column, then the path of the key and the problem. The message does not quote the value of the file. For example:

```
bench.meta.yaml, line 3, column 5: pins.J1.7: connector J1 has no pin 7 in bench.yml. Remove the key from the sidecar, or add the object to the .yml.
```

When Harness Design Studio writes the sidecar, it writes only the fields that hold a value. The top keys come in the order of this page (`harness`, `connectors`, `pins`, `wires`, `accessories`, `waivers`, `changes`, `layout`), the connector and cable IDs sorted, the pins and wires in natural order (`2` before `10`), the fields of a record in the order of the tables below, and the waivers and the changes in the order of the file. If no value is left, it removes the sidecar.

Harness Design Studio writes the `.yml` file and the sidecar safely:

1. It writes a temporary file in the same folder.
2. It replaces the file in one step. If the disk fails, the old file stays as it was.
3. It keeps the old file as `<file>.bak`, for example `bench.yml.bak` and `bench.meta.yaml.bak`. There is one backup: the next save replaces it. A save that changes nothing does not touch the files or the backup.
4. A sidecar with no value left goes to `<file>.bak` too.

A config file has its own message for a JSON error, with the line and the column, for example `emc.json, line 4, column 1: not valid JSON: Expecting value.`

The file has these top keys:

| Key | Type | Contents |
| --- | --- | --- |
| `harness` | a record | Data of the harness itself. |
| `connectors` | mapping: connector ID to a record | Data of a connector. |
| `pins` | mapping: connector ID to a mapping of pin to a record | Data of a pin. |
| `wires` | mapping: cable ID to a mapping of wire number to a record | Data of a wire. |
| `accessories` | mapping: connector or cable ID to a mapping of row to a record | Data of an accessory (WireViz `additional_components`) of a connector or a cable. |
| `waivers` | list of records | Warnings that a person accepted, each with a reason. |
| `changes` | list of records | The change register of the harness: one record per version, the oldest first. |
| `layout` | mapping: connector ID to a position | The position of each block in the Workbench. |

### harness

`harness` holds the data of the harness itself. It names no object of the `.yml` file.

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `label` | text | any | The label printed on the harness. The sheet *Labels* of the harness plan shows it in its first row. When the sidecar has no label, the plan shows *to fill in*. The label format of [plan.json](#planjson) applies to connector labels only. |
| `kind` | text | `FM`, `EM`, `QM`, `Flatsat`, `TVAC`, or a kind of the project | The kind of the harness. Shipped: `FM` (a flight model harness), `EM` (an EM, test or standalone harness), `QM` (a qualification model harness), `Flatsat` (a flatsat harness) and `TVAC` (a thermal vacuum test harness). A project adds its own kinds and models in `config/types.json` ([Your own types](BLOCKS_FORMAT.md#your-own-types)); each model is a kind too. A kind that the project does not know is an error when the config of the harness is read (a typing mistake shows). A command that reads a harness without a config folder (`blocks verify`, `wires --project`, `diff`) has no project to know the kinds from and takes the kind as it is. The models are also those of the blocks of the [block diagram](BLOCKS_FORMAT.md#harness-per-model). A kind is also a folder name, so it has none of `/ \ : * ? " < > |`. The sheet *Labels* of the harness plan shows it in its second row (*harness kind*); without a kind, the plan shows *to fill in*. The kind chooses the config files of the kind. See [Config files of a harness kind](#config-files-of-a-harness-kind). |
| `implements` | list of texts | interface ids of the block diagram, each once | The planned interfaces that this harness implements: ids of the block diagram `system.blocks.yaml` of its folder, for example `[IF-1, IF-3]`. See [Implements](#implements). |
| `reqs` | list of texts | requirement IDs: not empty, no spaces at the ends, no comma, no line break, each once | The requirements that the harness as a whole serves. See [Requirement IDs](#requirement-ids). |
| `fields` | mapping | field name -> a text or a number | The own fields of the harness that the team keeps (serial number, cable maker, test house …), for example `{Serial number: SN-0042, Mass measured: 412.5}`. See [Own fields of a harness](#own-fields-of-a-harness). |

To set the label and the kind, write them in the sidecar, for example `harness: {label: "W001 EXAMPLE", kind: FM}`. In the Workbench, **File > New…** asks for the kind of a new harness. To change them later, click an empty place of the canvas and use **Harness label** and **Harness kind** in the Inspector.

#### Implements

`harness.implements` ties a harness explicitly to the interfaces of the [block diagram](BLOCKS_FORMAT.md) of its project that it implements: `harness: {kind: FM, implements: [IF-1, IF-3]}`. The ids are those of the one `system.blocks.yaml` in the folder of the harness. One harness may implement several interfaces (data and power to the payload); one pair of blocks can have several interfaces, so the tie is by id, not by name.

- The rule `interface-tie` checks each id: the block diagram has it, a connector of the harness mates each of its two blocks (`mates_device` is the block name; for an interface split at inline connectors, a connector of a harness of the chain, see [Inline connectors](#inline-connectors)), the harness kind is a model of both blocks (for a link between two flight blocks; a link to an EGSE, GSE or facility block takes any kind), and no other harness of the folder of the same kind implements it too. A problem is an error, so it blocks `drc --release` and `drc --project --release`. A harness without a kind is a warning.
- `blocks verify` counts a harness with `implements` for exactly those interfaces, whatever the interface names of its connectors say. A harness without `implements` is still matched by device pair and interface name.
- **Tie by id…** of the System tab Check window and `blocks verify --tie` write it for the harnesses that are tied by interface name only, after the list (roadmap R54).
- In the Workbench, **New harness…** of the block diagram writes it, with the kind; **Implement in open harness** adds the selected interfaces; the Inspector shows it as **Implements** (ids separated by commas) with what each interface is, and **Show in block diagram**.
- Without `implements`, the rule is not checked. An empty list is no list: the key is left out.

#### Own fields of a harness

AIT teams keep more about a harness than WireViz has a key for: the serial number, the cable maker, the test house, a drawing number of the customer. Kept in a side spreadsheet, the number of the FM harness W101 can be typed into an older copy, and the delivery paper names the wrong harness. Instead, the team lists its own fields of the harnesses once in `config/types.json` ([Your own types](BLOCKS_FORMAT.md#your-own-types)), for example `"harness_fields": [{"name": "Serial number"}, {"name": "Test house", "kinds": ["FM", "QM"]}, {"name": "Mass measured", "unit": "g", "kind": "number"}]`, and each harness keeps its values in its sidecar, next to the harness:

```yaml
harness: {label: "W101 EXAMPLE", kind: FM, fields: {Serial number: SN-0042, Mass measured: 412.5}}
```

- A field has a `name` (the key under `harness.fields`; no comma, no line break, no spaces at the ends; each name once), an optional `unit`, a `kind` (`text`, the default, or `number`) and optional `kinds`: the harness kinds whose harnesses have the field (each a kind of the project; none: every kind). A field is never added up.
- A value is a text (not empty, no line break) or a finite number, as typed; a YAML date is the text it reads as. No field is built in and no value is checked or judged.
- The Workbench shows one row per field of the kind of the harness in the Inspector when nothing is selected; a value of a field that the kind does not have shows marked (clear it to take it out). **Design > Types of the project…**, *Harness kinds*, **Fields…** adds, changes, renames and removes the fields; a rename takes the values of the sidecars of the folder along (only the key changes; comments stay), and a removal of a field that holds values asks first and takes them out.
- The status table of `drc --project` (and the *Status* sheet of the project report) has one column per field before *Note*, the unit once, in the heading (`Mass measured [g]` over `412.5`); in the `.ods`, a field that the kind of a harness has and no value gives reads *to fill in*. The JSON lists `fields` of each harness that has values.
- The *Cover* of the harness plan lists the fields of the kind of the harness below the harness kind, with the value or *to fill in*; the unit stands once, in the label (`Mass measured [g]`, `412.5`).
- The `.yml` file never changes (rule 3). An older Workbench refuses a sidecar or `config/types.json` with these keys, as it refuses any key it does not know.

### connectors

`connectors.<connector ID>` holds these fields:

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `mates_device` | text | any | The device that the connector plugs into. |
| `mates_harness` | text | a file name of a harness in the same folder, without `.yml`; not with `mates_device` | For an inline, bulkhead or separation connector: the harness that the connector plugs into, for example `W011` for `W011.yml`. `mates_connector` names the connector of that harness. See [Inline connectors](#inline-connectors). |
| `mates_connector` | text | any | The connector that this connector plugs into: of the device (`mates_device`), of the other harness (`mates_harness`), else of the same harness. When it names a connector of the same harness, the rules compare the two. |
| `interface` | text or list of texts | any; in a list, each name once and none empty | The name of the interface of the connector, for example `UART1`. A device of the connector library gives it (see [Devices](CLI.md#devices)). A connector that carries several interfaces (one box connector that feeds two units) lists their names: `interface: [28 V power OBC, 28 V power TRX]`. A link of the block diagram then matches the connector by any one of the names (**New harness…**, **Propose harnesses…**, `blocks verify`, the rule `interface-tie`); sheets and lists show the names separated by commas. In the Inspector and in the device window, type the names separated by commas (so a single name with a comma becomes several names: the Workbench says so, and Undo keeps it one name; the device window leaves a connector whose cell you did not edit as it is). A list of one name is that name. A list needs HDS 6.41 or later on every seat. |
| `icd_doc` | text | any | The interface control document (ICD). |
| `icd_version` | text | any | The version of the ICD. |
| `icd_link` | text | any | A link to the ICD, as text. Harness Design Studio does not open it. |
| `icd_copied_from` | text | any | Where the `CON_...` sheet of the harness plan was copied from, for example another harness plan (as text). The sheet shows it as *CON sheet copied from*; without it the cell shows *to fill in*. Inspector: **CON sheet copied from**. |
| `icd_updated` | day | `2026-12-31` | The day of the last update of the `CON_...` sheet of the connector. The sheet shows it as *This subsheet entry's last update*; without it the cell shows *to fill in*. Inspector: **CON sheet last update**. |
| `icd_order` | list of pins | pin names of the connector, each once, for example `[8, 9, 11, 12, 28]` | The pins in the order of the pin table of the ICD. The `CON_...` sheet of the harness plan and the near block of the harness sheet list the pins in this order, and the pins it leaves out after it in the order of the harness; without it the sheet keeps the pin order of the harness (the near block: the rows of `rows`). Inspector: **ICD pin order** (typed `8, 9, 11`; a pin that the connector does not have is refused). In the sidecar, a pin that the connector does not have is an error, as in `rows`: the message gives the file, the line and the column, the path `connectors.<ID>.icd_order` and the pin, and says to name only pins of the connector or to add the pin to the `.yml`. |
| `icd_note` | text | any | A note of your team on the connector, for example why a default connector ID is used because the ICD names none. The `CON_...` sheet shows it beside the *Connector ID* (C2). Inspector: **CON sheet note**. |
| `box_type` | text | any | The type of the connector of the device itself (the box side that this connector plugs into), in the words of your team, for example `D-sub 9` (EXAMPLE). A device of the connector library gives it. The `CON_...` sheet of the harness plan shows it as *Connector Type*; without it the cell shows *to fill in*. |
| `box_gender` | text | any | The gender of the connector of the device itself, in the words of your team, for example `male`, `female`, `plug`, `socket` or `hermaphroditic` (there is no fixed list). A device of the connector library gives it. The `CON_...` sheet of the harness plan shows it as *Gender*; without it the cell shows *to fill in*. |
| `box_name` | text | any | The *Connector Name/Part Number* of the `CON_...` sheet as the ICD writes it, for example the MPN of the box connector (`EX-DS09-F`). The sheet then types it into B9; without it B9 is the formula that joins `box_type`, the pin count and `box_gender`. Inspector: **Box connector name/part number**. |
| `depth_mm` | number | 0 or more | The depth of the connector, in millimetres: the length of a wire inside the connector, from its rear to its mating face. |
| `length_to` | text | `rear`, `face` | The point of the connector that the wire length is measured to. With `face` and no `depth_mm`, the rule `depth-missing` gives a warning. With `face` and `depth_mm`, the sheet *Cut list* of the harness plan takes the depth off the length. See [The cut length](#the-cut-length). |
| `part_id` | text | any | The part ID of the connector in `config/parts.json`. |
| `max_mating_cycles` | whole number | 0 or more | The rated number of mating cycles. |
| `manufacturer` | text | any | The manufacturer of the connector. |
| `label` | text | any | The label printed on the connector. The sheet *Labels* of the harness plan shows it. See [plan.json](#planjson) for the other label format. |
| `rows` | text | the text form below | The rows of pins on the face of the connector. See [Pin rows](#pin-rows). |
| `checked_by` | text | any | The person who checked the connector against its ICD. See [The check of a connector](#the-check-of-a-connector). |
| `checked_on` | text | a day, `2026-12-31` | The day of the check. |
| `checked_sha256` | text | 64 hexadecimal characters, in quotes | The hash of what the person checked. |
| `joint` | true or false | `true`, `false` | `true`: the connector is a joint. All its pins are one electrical node, as the one pin of a splice. See [Joints](#joints). Write `true` or `false` without quotes. |
| `library` | text | an entry name, not empty, no spaces at the ends | The connector library entry that the connector came from: `NAME`, or `NAME:ITEM` for a file with more items (`OBC:J101`). *Add to harness*, `library add` and `library add-device` write it; the rule `library-drift` compares the connector with the entry. See [Library drift](#library-drift). |
| `library_hash` | text | 16 hexadecimal characters, in quotes | A short hash of the library entry as it was when the connector was added or last updated from it. *Add to harness*, `library add`, `library add-device`, `library update` and a save of the connector under its own entry name write it; do not type it. With it, the rule `library-drift` says which side changed: the library, this harness, or both. See [Library drift](#library-drift). |
| `library_sections` | mapping | section name → 8 hexadecimal characters, in quotes; the sections are `part`, `fields`, `pins` and `pin <name>` | The short hash of each section of the library entry as it was when the connector was added or last updated from it: the part (WireViz part attributes and sidecar part fields), the interface fields, the pin names in order, and each pin with a label or pin data. The same actions as `library_hash` write it; do not type it. With it, each line of a `library-drift` warning says which side changed it, and the update can take the library's lines and keep the harness's own. See [Library drift](#library-drift). |
| `reqs` | list of texts | requirement IDs: not empty, no spaces at the ends, no comma, no line break, each once | The requirements that the connector serves, for example `[REQ-PWR-010]`. See [Requirement IDs](#requirement-ids). |
| `pigtail` | text | a name of a pigtail colour code: `MIL-STD-681`, `MIL-DTL-83513/3` or a code of `config/types.json` `colour_codes` | The connector has a factory pigtail whose leads follow this colour code by pin number. A wire put on pin *n* gets colour *n* of the code; the rule `pigtail-colour` warns about a wire in another colour. A field of the part: a save to the connector library keeps it, and an add from the library brings it. See [Pigtail colour codes](#pigtail-colour-codes). |
| `pigtail_splice` | `true` or `false` | | The bench splices the factory leads of the pigtail to the harness wires (a solder splice between the lead and the wire). The harness wire then has the colour of your team: the rule `pigtail-colour` does not compare it at this end, `wire-colour` checks it, **Apply pigtail colours** changes no wire on the connector, and a new wire on its pin gets no colour from the code. The harness sheet of the plan prints the colour of each factory lead in the column *Pigtail lead* next to the wire colour, and so do *Production* and *Cut list*; the PDF for print (`export --pdf`) has a table of the spliced leads after the BOM, and the sheet *Workmanship* has a row `pigtail_splice` for these connectors. Needs `pigtail`. Not a field of the part: how this harness is built. Inspector: **Pigtail leads spliced**. See [Pigtail colour codes](#pigtail-colour-codes). |
| `pigtail_length` | text | a number above 0 and its unit: `mm`, `cm`, `m` or `in`, for example `150 mm` or `18 in` (`150mm` is read too; a bare number is refused, because mm and inch cannot be told apart) | The length that the bench cuts the factory leads of the pigtail to, as your team gives it. Nothing is worked out from it. The plan prints it after each lead colour (`Brown (BN), 150 mm`) in the column *Pigtail lead* of the harness sheet, *Production* and *Cut list*, in *Pigtail leads* of *Further wires* and in the table of spliced leads of the PDF for print, and in the column *Lead length* of the pigtail table on the sheet *Notes*. A connector with spliced leads (`pigtail_splice: true`) and no length reads `to fill in` there; leads that are the harness wires themselves read `not spliced`. Not a field of the part: how this harness is built. Inspector: **Pigtail lead length**. |
| `plan_side` | text | `near`, `far` | The end of the harness that the connector is on in the harness sheet of the plan (the near blocks, the far columns) and in the connection overview (left or right). Without it the wiring decides. Set it where the rule `plan-ends` says that the ends cannot be told. **New harness…** of the block diagram sets it on the new end connectors: `near` at the block where the chosen links start, `far` at the block where they end (a block where one chosen link starts and another ends gets none). Inspector: **Plan side** (not on a splice or a joint). See [Near and far ends](#near-and-far-ends). |

#### Pigtail colour codes

The AIT bench buys micro-D connectors with factory pigtails: each lead is already crimped, and its colour says its pin by a colour code: the MIL-STD-681 chart of the maker (pin 1 black, pin 2 brown, … pin 11 white with a black stripe, pin 20 white with black and brown stripes), or the code of MIL-DTL-83513/3 note 5 (pin 1 black … pin 10 white, then again from pin 11 black). The bench finds a lead by its colour, not by its pin number, so a wrong colour in the drawing makes them cut or solder the wrong lead. Give such a connector its code in the sidecar:

```yaml
connectors:
  J1: {pigtail: MIL-STD-681}   # EXAMPLE: a micro-D 9 with a factory pigtail
```

- **The code.** A code is a list of WireViz colour codes, pin 1 first, in `config/types.json` `colour_codes` ([Your own types](BLOCKS_FORMAT.md#your-own-types)). Two codes are shipped, both for pins 1 to 100. `MIL-STD-681` (*MIL-STD-681 Table I order, as printed by Glenair*) takes the codes of MIL-STD-681F Table I in order, one per pin, as the micro-D makers print it (Glenair, *MIL-STD-681 Color Code Chart for Micro-D Connectors*): pin 11 is white with a black stripe. `MIL-DTL-83513/3` (*note 5*) is the code of the pigtail leads of MIL-DTL-83513/3 parts: the colour of the cavity number minus 1, repeating every 10 pins (MIL-DTL-83513/3K w/Amendment 1, note 5), so pin 11 and pin 21 are black and pin 77 is blue. Pins 1 to 10 are the same in both. Check which code your maker's pigtail follows, and pick that code for the connector (Inspector **Pigtail code**). A project changes its colours, renames or hides it, or adds its own code of a maker; a team keeps them in its team standard.
- **The pin.** The place of a pin in the code is its **name read as a whole number**: pin `7` takes colour 7, whatever its place in the WireViz pin list. A pin whose name is not a whole number (`A`, `S1`) has no colour; the rule lists its wire as *not checked*.
- **The colour.** A lead of several colours is the WireViz colour code of the base colour and its stripes, one after the other (`WHBKBN`: white with black and brown stripes). Standard WireViz knows it and draws a striped wire, so the `.yml` stays pure WireViz (`colors` of the cable); the name of the code stays in the sidecar.
- **The Workbench** gives a new wire on pin *n* of such a connector colour *n* (a wire drawn on the canvas, Connect pins…, Connect by signal names…, a row typed or pasted into the Wires table without a colour); a wire end moved onto the pin in the Wires table takes the colour too. A colour typed in the same action stays. **Apply pigtail colours** (the Inspector of the connector, or the menu of its block) recolours every wire on it in one undo step, and the status line names the wires it changed. The Inspector field **Pigtail code** offers the codes of the project.
- **`wires --import`** fills the colour of a row without one (no Colour column, or an empty cell) from the code; the command says how many. The codes are those of `--config` (the shipped `MIL-STD-681` without it).
- **The rule `pigtail-colour`** (warning) names the wire, the connector and pin, the colour found, the colour of the code and the code. A wire between two pigtail connectors whose codes ask for two colours is one finding that names both. A connector that names a code the project does not have is a finding of its own. `wire-colour` (`colours.json`) leaves a wire on a pigtail pin to `pigtail-colour`: the factory lead cannot follow the colour code of the signals.
- **The plan.** The *Notes* sheet prints the table of each code that a connector of the harness names: the heading `<code> pigtail colour code`, its source, the connectors that use it and one row per pin (*Pin*, *Color* in words, such as `White/Black/Brown`), up to the highest pin number of those connectors.
- **Leads spliced to the harness wires.** Where the bench solders each factory lead to a harness wire at a splice, the harness wire keeps the colour of the team (for example red for power, black for ground) and the lead keeps its factory colour. Mark the connector `pigtail_splice: true` (Inspector: **Pigtail leads spliced**):

  ```yaml
  connectors:
    J1: {pigtail: MIL-STD-681, pigtail_splice: true}   # EXAMPLE: leads spliced to the wires
  ```

  The rule `pigtail-colour` then leaves the wire colour at that end alone (a wire between two spliced pigtail connectors gives no "the two codes ask for different colours"), and `wire-colour` checks the wire against `colours.json`. **Apply pigtail colours** changes no wire on the connector and says why. The harness sheet of the plan gets a column *Pigtail lead* after the near *Color* and after the far *Color*: the colour of the factory lead of each spliced end, in words with the code in brackets (`White/Black (WHBK)`), `to fill in` when the code gives the pin no colour. The columns after them move one to the right (the Shielding search box to `N3`); a harness without a spliced pigtail keeps the columns of the team template. *Further wires* name the lead of each spliced end in *Pigtail leads* (`J1.9: Grey (GY)`). The bench sheets name the leads too, so that nobody matches a lead to a wire by colour: *Production* gets a column *Pigtail lead* after *Colour name* (the lead colour on the rows of the spliced connector, empty at the other ends), *Cut list* the same column with each spliced end (`ADCS_J2.2: Brown (BN)`), and the PDF for print a table *Pigtail leads* after the BOM (connector, pin, lead colour, the harness wire and its colour). With a reviewed `config/workmanship.json` the sheet *Workmanship* lists the connectors under the process `pigtail_splice`, with the reference of `pigtail_splice` (else that of `splice`) and the location `to fill in`. `pigtail_splice` without `pigtail` is a finding of `pigtail-colour`.

#### Near and far ends

The harness sheet of the harness plan reads like the team template: one block per connector of the **near** end, row by row, each row naming the far connector and pin in a column per **far** connector. The connection overview draws the near end on the left and the far end on the right. One rule decides the ends for both (and for the rule `plan-ends`):

- A wire between two connectors puts them on opposite ends.
- A solder joint made with **Add solder joint…** has the pins `IN1` … and `OUT` or `OUT1` …: the connectors on its inputs are near, the connectors on its outputs far. A wire from an output of one joint to an input of the next keeps the direction.
- A splice (WireViz `style: simple`), or a joint with other pin names, takes its direction from its wires: WireViz reads a connection from left to right, so the connectors on wires that end at the splice are on one end and those on wires that start there on the other (a normal fan-out is clear). A splice whose wires all end there (or all start there) joins its connectors two by two on opposite ends: with three or more connectors on it, the split is not clear.
- Without a joint with `IN`/`OUT` pins (splices tell which connectors are apart, not which end is near), the end with more connectors is near.
- `plan_side: near` or `plan_side: far` decides over all of these. **New harness…** of the block diagram writes it on the end connectors it makes, so a harness made from a link has its two ends before its first wire (see [Connect the dots](BLOCKS_FORMAT.md#connect-the-dots-status-and-new-harnesses)).

When the wiring gives no clear split (an odd ring of connectors on a splice, a connector on an input and on an output of a joint, two `plan_side` that the wiring contradicts), the rule `plan-ends` warns at the joint, splice or wire, and *Start here* of the plan has the row *Near and far ends not clear*. Give the connectors there a `plan_side`; a place whose connectors all have one is decided.

```yaml
connectors:
  EX_EGSE_A: {plan_side: near}   # EXAMPLE: the two EGSE plugs on the left
  EX_EGSE_B: {plan_side: near}
  EX_UNIT_J1: {plan_side: far}
```

#### Inline connectors

A spacecraft harness is often split at a panel break, a bulkhead or a separation connector, so that one interface from box to box runs over two or three harnesses. Give both halves of such a pair in the sidecars of their harnesses, each naming the other:

```yaml
# W010.meta.yaml (EXAMPLE)
connectors:
  J2: {mates_device: OBC, mates_connector: J2, interface: RS422 data}
  P5: {mates_harness: W011, mates_connector: J5}
# W011.meta.yaml (EXAMPLE)
connectors:
  J5: {mates_harness: W010, mates_connector: P5}
  J1: {mates_device: Payload, mates_connector: J1, interface: RS422 data}
```

- A pair **matches** when both harnesses are in the same folder, each connector names the other (`mates_harness` and `mates_connector`), and the two connectors have the same pin names. Pins are joined by pin name, as a WireViz mate joins them: pin 3 of `P5` is pin 3 of `J5`.
- The project views follow a pin through any number of matched pairs to a box: `wires --project` (the sheets *Connections*, *Interfaces* and *Devices*, and the JSON), `wires --project --since`, `blocks verify` and the project report. The link above is one interface `OBC J2 - Payload J1` over the harnesses `W010.yml, W011.yml`. A far end reads `J1:3 (Payload J1) via W011.yml` in the connection list (the text and the sheet *Connections*), and `Payload : J1 : 3 via W011.yml` on the sheet *Devices*. The JSON gives the harnesses of the chain in the list `via` of the far end.
- The rule `interface-tie` counts the devices that the harnesses of the chain mate together: `W010.yml` and `W011.yml` can both name `implements: [IF-1]`, and they are not a second claim on it.
- A pair that does not match (no `mates_connector`, the other harness or connector is not there, it does not name this one back, or the pins differ) is the warning `inline-pair` of `drc --project`. It is not a release blocker, because the other harness may not be drawn yet. The link then stays `inline, not traced`.
- With the label formats of [plan.json](#planjson), the harness name takes the place of the device: `W010:W011:J5`. The heading of the connector in the harness plan reads `mates: harness W011 / J5`.
- The `.yml` files stay pure WireViz: each harness draws only its own half.
- A rename keeps the pair: renaming `P5` (Inspector, `rename-connector`) or saving `W010` under a new name in the same folder lists the `mates_connector` or `mates_harness` of the other half and changes it too, when you say so. Renaming a block changes the `mates_device` values that name it the same way. See [Rename a block, a connector or a harness](BLOCKS_FORMAT.md#rename-a-block-a-connector-or-a-harness).

#### Joints

A splice of WireViz (`style: simple`) has one pin, and WireViz draws it as a small node. A solder joint with several inputs and one or more outputs is a normal WireViz connector, so that WireViz draws each input pin and each output pin:

- In the `.yml`: the pins `IN1`, `IN2`, ... and `OUT` for one output, for example `S2: {type: Solder joint, pins: [IN1, IN2, OUT]}`, or `OUT1`, `OUT2`, ... for several outputs, for example `S3: {type: Solder joint, pins: [IN1, IN2, IN3, OUT1, OUT2]}`. The `.yml` stays pure WireViz.
- In the sidecar: `connectors.S2.joint: true`, and the `termination` of each pin (`solder` or `crimp`).

The mark `joint: true` makes all pins of the connector one electrical node:

- The rules follow a net through a joint as through a splice. Two wire ends on one pin of a joint are by design: the rule `pin-shared` leaves the pins of a joint out. The connector rules (part number, mates, depth) leave a joint out, as a splice.
- The harness plan gives a joint the heading of a splice, with the termination of its first pin.

A new solder joint has 1 to 64 inputs, 1 to 64 outputs and at least 3 pins, and the next free name of the `joint_prefix` of `config/types.json` (`S<n>` without it, `SJ<n>` with `"joint_prefix": "SJ"`; see [Your own types](BLOCKS_FORMAT.md#your-own-types)) (`HarnessDoc.add_solder_joint`). A joint with one output keeps the pin `OUT`, so a file written before HDS had several outputs stays the same. `HarnessDoc.add_joint_pin` and `remove_joint_pin` add or remove one input or output; a second output renames `OUT` to `OUT1` (with its wires, its sidecar pin data and its waivers), and a pin with wires is not removed. The mark can also be set on a connector that is drawn as a part, for example a lap splice of 1 or 2 pins from a template (`HarnessDoc.set_joint`). The mark has no effect on a WireViz splice (`style: simple`), which is one node already.

Example (EXAMPLE data):

```yaml
connectors:
  S2: {joint: true}
pins:
  S2:
    IN1: {termination: solder}
    IN2: {termination: solder}
    OUT: {termination: solder}
```

#### The cut length

WireViz holds one length for a cable. The sidecar says where the length is measured to at each connector (`length_to`). The sheet *Cut list* of the harness plan gives the length from rear to rear in the column *Cut length [mm] (rear to rear)*:

- cut length = length − the depth of end A − the depth of end B.
- An end with `length_to: rear` takes nothing off. An open end (a wire end on no connector) takes nothing off.
- An end with `length_to: face` takes its `depth_mm` off.
- The plan gives the cut length in mm, as every length of the plan. The tool takes the depth off for a length in `mm`, `cm` or `m` only. The arithmetic uses exact decimals.

The cell shows *to fill in* when the length is missing, when an end has no `length_to`, when a face end has no `depth_mm` (the rule `depth-missing` reports it), or when a depth is to be taken off a length in another unit. It shows *not longer than the depths* when the result is 0 or less. The tool never guesses a depth.

Example (EXAMPLE data): a cable of `1.5 m` from J1 (`length_to: face`, `depth_mm: 12.5`) to J2 (`length_to: rear`) has the cut length 1487.5 mm.

#### Pin rows

WireViz holds the pins of a connector as a list. It does not hold where each contact is on the face. The field `rows` gives the rows of the face. Write it in quotes, for example `rows: "1:11 / 12:21"` for a 21-way connector with a row of 11 contacts above a row of 10 contacts.

The text form:

- Write the rows as seen on the mating face of the pin (male) insert, from the front: the pins of a row from left to right (for a circular insert, each ring clockwise from the top). The pin face view of the Workbench mirrors them for the socket face and the wire side. See [See the pin face of a connector](GETTING_STARTED.md#see-the-pin-face-of-a-connector).
- Separate the rows with `/`. Start at the top of the face (for a circular insert, at the outer ring).
- Separate the pins of a row with spaces or commas. Write them in their order along the row.
- Write a run of whole-number pins as `1:11` or `1–11` (an en dash). A run can count down, for example `11:1`. A hyphen `-` is a part of a pin name: `1-11` is the pin named `1-11`, not a run.
- Write `(rings)` at the end when each row is a ring of a circular insert. Then the last pin of a ring is next to its first pin.
- The face is drawn with the rows one pitch apart and staggered by half a pitch, each row centred on the longest row. A row that centring would not put half a pitch from the row above (a row as long as the row above, or two pins shorter) moves half a pitch aside: to the left for the rows of the high-density D-sub inserts of MIL-DTL-24308 (arrangement 2: exactly 5, 5 and 5; 9, 9 and 8; 15, 15 and 14; or 21, 21 and 20 pins), so that `1:5 / 6:10 / 11:15` (DE-15), `1:9 / 10:18 / 19:26` (DA-26), `1:15 / 16:30 / 31:44` (DB-44) and `1:21 / 22:42 / 43:62` (DC-62) give the faces of the standard; to the right for any other layout, as before (the rows text does not say whether such rows are staggered or in line, as on a two-row header). `1:5 / 6:9` (DE-9) and `1:20 / 21:39 / 40:59 / 60:78` (DD-78) centre by themselves and do not move.
- A row is not empty. A pin is in one row only. Each name must be a pin of the connector. There are at most 64 rows and 1000 pins.
- A pin of the connector can be in no row.

The checks give the file, the line and the column, for example:

```
h.meta.yaml, line 3, column 11: connectors.J1.rows: pin 3 is in rows 1 and 2; a pin is in one row only.
h.meta.yaml, line 3, column 11: connectors.J1.rows: connector J1 has no pin 22 in h.yml. Name only pins of the connector in rows, or add the pin to the .yml.
```

Harness Design Studio never guesses the rows. Without `rows`:

- The rule `power-return-adjacent` reads the order of the pin list and says that the neighbours across the rows were *not checked*. With `rows`, it reads the face. See [ECSS rules](ECSS_RULES.md).
- The harness plan has no column *Pin row*. When one connector of the harness has `rows`, the sheet *Pinout* has the last column *Pin row*: the row of each pin, from 1. The cell is empty for a pin in no row and for a connector without `rows`.
- The wire list of `harness-design-studio wires --export` has no row columns. When one connector has `rows`, it has the columns `From pin row` and `To pin row`. An import does not change the rows. See [harness-design-studio wires](CLI.md#harness-design-studio-wires).
- The Inspector of the Workbench shows no pin face for the connector: it says *No face rows given*, with **Set rows…**. With `rows`, it draws the face, titled with the side it shows.

When you rename a pin in the Workbench, the pin keeps its place in `rows`.

#### The check of a connector

A person who checks a connector against its interface control document (ICD) records the check in the sidecar: `checked_by`, `checked_on` and `checked_sha256`, next to `icd_doc` and `icd_version`. No tool writes these three fields. Only a person types them, in the sidecar or in the Workbench inspector.

The hash `checked_sha256` covers the interface of the connector as an ICD states it:

- From the `.yml`: the `type`, the `subtype`, and each pin with its pin label, in order.
- From the sidecar: the record of each pin of the connector (`pins.<connector ID>.<pin>`), and the connector fields `icd_doc`, `icd_version`, `part_id`, `mates_device`, `mates_connector` and `rows`.

The hash does not cover the name of the connector, its wires, its place on the canvas, the build data (`depth_mm`, `length_to`, `manufacturer`, `max_mating_cycles`, `icd_link`), the box side (`box_type`, `box_gender`: a record made before they were given stays valid) or the check record itself. The hash is the SHA-256 of these values as compact JSON with sorted keys.

To print the hash of a connector now, type:

```
harness-design-studio drc harness.yml --connector-hash J1
```

The command prints the line to copy into the sidecar, for example `connectors.J1.checked_sha256: 3f9c...`. In the Workbench, select the connector and click **Copy check hash** in the inspector, then paste the hash into **Check hash**. When a person changes what the hash covers, the rule `connector-check-stale` gives a warning: the check is stale. The record stays as it is. Check the connector again and record the new hash, the day and your name. The rule also gives a warning for a record that is not complete. Example (EXAMPLE data):

```yaml
connectors:
  J1:
    icd_doc: ICD-EXAMPLE-001
    icd_version: "2"
    checked_by: EXAMPLE
    checked_on: 2026-12-01
    checked_sha256: "3f9c000000000000000000000000000000000000000000000000000000000000"
```

#### Library drift

A connector that comes from the connector library remembers its entry in the sidecar field `library`. When the entry changes later (an ICD update, for example), or the connector is edited in the harness, the rule `library-drift` gives a warning that lists what differs. The rule reads the library folder of [library.json](#libraryjson). It compares:

- both ways: the WireViz `type`, `subtype`, `pn`, `mpn` and `manufacturer`, the pins (the same names in the same order), and the sidecar part fields `part_id`, `manufacturer`, `depth_mm`, `length_to`, `max_mating_cycles` and `rows`;
- only where the entry gives a value: each pin label, the interface fields `interface`, `icd_doc`, `icd_version` and `icd_link`, the box side fields `box_type` and `box_gender`, and each field of the pin data (`level`, `direction`, `function`, ...). A pin label or a level that the harness adds where the entry gives none is the harness's own data, not drift.

The fields of one place in one harness (`mates_device`, `mates_connector`, `label`, the check record) and the look of the connector in the drawing (notes, colours, picture) are not compared. Without a connector that names an entry, or without a library folder, the rule is not checked. An entry that the library no longer has is a warning; an entry file that cannot be read is listed as not checked. The provenance file, the rule report and the plan list the entry files that the rule reads, so `export --check` finds the outputs out of date when an entry changes (see [Library files](CLI.md#library-files)).

The add also records a short hash of the entry as it was, in the sidecar field `library_hash`. The connector keeps that hash as long as nobody edits it, and the entry keeps it as long as the library does not change. So the warning says which side changed:

- *the library entry changed since the add; the connector was not edited here*: an ICD update, for example. Take the library version.
- *the connector was changed in this harness; the library entry is as it was at the add*: a fix made in the harness. To make it the library version, save the connector to the library under its entry name (*Save selection* in the library window, or `library save … --name ENTRY --replace`): that also records the new hash in the harness. Or waive the warning with a reason.
- *the library entry changed since the add, and the connector was changed in this harness*: both. Each line of the list then says which side changed it (see below), so you can take the library's lines and keep your own.

The add also records a short hash of each section of the entry in `library_sections` (since 6.38): the part (`part`: the WireViz part attributes and the sidecar part fields), the interface fields (`fields`), the pin names in order (`pins`), and each pin with a label or pin data (`pin 1`, `pin 2`, ...; a spare pin with neither adds nothing). Each line of the warning then ends with the side that changed its section: *(library changed)*, *(changed here)* or, when both sides changed that section, the section by name: *(pin 3 changed on both sides)*, *(the part changed on both sides)*, *(the interface fields changed on both sides)*. The hashes are kept per section, so such a line itself may have changed on one side only. **Take library changes only** in the question of the Workbench, or `library update … --merge`, takes the sections marked *library changed* and keeps the others, also the ones changed on both sides; it then records the entry as it is now, so a kept line reads as *changed here*. A sidecar with `library_hash` and no `library_sections` (a connector added before 6.38) works as before: the lines say no side, the question offers *Show the library entry* to compare, and the next update records the sections.

Only what the entry gives counts as a change here: an own pin label or pin data of the harness where the entry gives none (a signal name on a spare pin, for example) is the harness's own and the update keeps it, so an ICD update then reads as a change of the library alone. A label that the library took away since the add, while the harness kept it, reads as a change here. A sidecar without `library_hash` (a harness made before 6.28) works as before: the warning says that it cannot tell which side changed, and the next update records the hash.

To take the library version, type `harness-design-studio library update harness.yml J1 --config config` (several connectors, or `--all` for each connector that names an entry, in one go) (see [harness-design-studio library](CLI.md#harness-design-studio-library)), or select the connectors and click *Update from library* in the library window of the Workbench (one undo step for all of them). The update keeps the name, the wires, the mates, the label and the check record of the connector, and the pin labels and pin data that the entry does not give. A pin with a wire that the entry does not have stops the update: move or delete the wire first. When the connector was changed in this harness since the add, the update would undo that change, so it asks first: the command lists what it would overwrite, changes nothing and needs `--force`; the Workbench shows the list and asks *Take library version* or *Keep my edit* (the default). The update records the hash of the entry it took (and of each section). To keep the harness's own version, waive the warning with a reason. A harness made before the field existed has no `library` field: write the entry name into the sidecar to link a connector to its entry. Example (EXAMPLE data):

```yaml
connectors:
  J1:
    library: dsub9_female
    library_hash: '3f1c0a9b5d2e4f60'
    library_sections:
      part: 1a2b3c4d
      fields: 5e6f7a8b
      pins: 9c0d1e2f
      pin 1: 3a4b5c6d
    part_id: EX-CONN-09
```

### pins

`pins.<connector ID>.<pin>` holds these fields:

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `direction` | text | `in`, `out`, `bidir`, `passive` | The direction of the signal at this pin. A stated direction is a fact for the rules. `passive` is a pin that never drives, such as a contact of a switch or of a loop: the rule `wire-direction` counts it as no output, so an output and a passive pin, or two passive pins, on one net are no error. The 5.3 plan prints it as `PASSIVE`, and a pin of role `power` with the direction `in` or `out` as `PWR-IN` or `PWR-OUT`. |
| `level` | text | any | The signal level, for example `28V` or `3V3`. The rules read a voltage only from a plain voltage such as `28V`, `+28 V` or `5VDC`. |
| `current_a` | number | a finite number | The current at this pin, in amperes. |
| `role` | text | any | The interface category, for example `power`, `return`, `ground` or `signal`. |
| `termination` | text | `crimp`, `solder` or a termination of the project | How the wire is attached to the contact. A project adds its own (such as `IDC` or `weld`) in `config/types.json` `terminations`, with whether it is crimped; see [Your own types](BLOCKS_FORMAT.md#your-own-types). The rule `termination-unknown` warns about one that the project does not know. |
| `contact_part` | text | any | The part ID of the contact in `config/parts.json`. The sheet *BOM* of the harness plan counts each contact part. |
| `function` | text | any | The function of the pin, in words. |
| `description` | text | any | A description of the pin, for example from the pinout table of a device. |
| `shared` | true or false | `true`, `false` | `true`: several wires on this pin by design (for example one pin wired to two pins of another device). The rule `pin-shared` leaves the pin out. When fewer than two wire ends land on a pin with `shared: true`, the rule `pin-shared-mark` gives a warning: the mark is stale. Write `true` or `false` without quotes. |
| `notes` | text | any | Notes on the pin, in words. |

The pin of a splice (a WireViz connector with `style: simple`) has the name `1`. Its `termination` tells the kind of the splice: `crimp` for a crimp splice, `solder` for a solder joint, or a termination of the project. The sheet *Production* of the harness plan shows it in the heading of the splice (*to fill in* when it is not given). A joint (`joint: true`) has the termination on each of its pins; the heading shows the termination of its first pin.

### wires

`wires.<cable ID>.<wire number>` holds these fields. The wire number is the WireViz wire number (`1`, `2`, ...). The key `s` is the shield of the cable.

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `part_id` | text | any | The part ID of the wire in `config/parts.json`. |
| `strip_a_mm` | number | 0 or more | The strip length at end A (the `from` end), in millimetres. The sheets *Production* and *Cut list* of the harness plan show it. |
| `strip_b_mm` | number | 0 or more | The strip length at end B (the `to` end), in millimetres. The sheets *Production* and *Cut list* of the harness plan show it. |
| `shield_end_a` | text | any, for example `backshell_360`, `pigtail`, `floating` | How the shield ends at end A. |
| `shield_end_b` | text | any, for example `backshell_360`, `pigtail`, `floating` | How the shield ends at end B. |
| `shield_pin_a` | text | any | The pin that the shield goes to at end A. The rules check that the connector at end A has the pin and that no wire ends on it. A `pigtail` end without a pin gives a warning. |
| `shield_pin_b` | text | any | The pin that the shield goes to at end B (checked as for end A). |
| `twisted_group` | text | any | A name. Wires with the same name are twisted together. |
| `label` | text | any | The label printed on the wire. The sheet *Labels* of the harness plan shows it at each end. |
| `note` | text | any | A note. |
| `emc_class` | text | a name, not empty, no spaces at the ends | The EMC class of the wire, for example `EXAMPLE-A`. The project names the classes. The rule `emc-mixed` compares the classes of the wires with `conflicting_class_pairs` in `config/emc.json`. When a wire has a class, the wire list has the column `EMC class`, and the sheets *Production* and *Labels* of the plan have the last column *EMC class*. When no wire has a class, these columns are not there. |
| `reqs` | list of texts | requirement IDs: not empty, no spaces at the ends, no comma, no line break, each once | The requirements that the wire serves, for example `[REQ-EMC-020]`. See [Requirement IDs](#requirement-ids). |

#### Groups of wires and the clipboard

These edits move the sidecar records with the wires and the connectors:

- **Group wires** (`HarnessDoc.group_wires`) puts single wires into one new cable, or into a WireViz bundle (`category: bundle`). Each wire keeps its ends, colour, signal and sidecar record; the record moves to the new cable and wire number, and a waiver of the wire follows it. WireViz holds one gauge and one length for each cable: the wires must have the same gauge and length, else the edit is refused. The part data of the old cables (WireViz `pn`, `manufacturer`, ...) is not copied. An old cable with no connection left is removed. Twisted groups are names: they keep their meaning.
- A shielded cable that keeps wires keeps its shield. When all wires of a shielded cable go into a new cable of their own, the shield goes with them (also `wires.<cable>.s`). The edit is refused when the shield would cover wires of other cables or a bundle: set the shield to no first.
- **Ungroup cable** (`HarnessDoc.ungroup_cable`) makes each wire a one-wire cable of its own, with its colour, signal, the gauge and length of the cable and its sidecar record. A shielded cable is refused: a shield cannot be split over single wires.
- **Copy and paste** writes the selected connectors as plain text: the first line `# hds clipboard 1`, then YAML with the keys `connectors`, `cables`, `connections` (WireViz data) and `meta` (the sidecar keys `connectors`, `pins`, `wires` and `accessories`). It holds the wires whose ends are all on selected connectors, with their cables. It holds no positions and no waivers. A paste reads only such a text, at most 5 MB, safe YAML without aliases, with the same strict checks as the files; WireViz must read it. A name that is taken becomes the next free name with the same letters (`J3` to `J7`). A paste is all or nothing.

### accessories

`accessories.<connector or cable ID>.<row>` holds the sidecar data of one accessory of that connector or cable: one item of its WireViz `additional_components` (a backshell, sleeving, a tie, a label). The row is the place of the accessory in that list, from 1, as the table **Accessories** of the Inspector numbers it: `1` is the first item in the `.yml`. A row is a whole number of 1 or more; another key is an error.

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `part_id` | text | any | The part ID of the accessory in `config/parts.json`. The Inspector shows it in the column **Part** of the table **Accessories** (the column **Part number** is the WireViz `pn`, a text of the `.yml`). The sheet *Budget* of the harness plan and `drc --project` count its mass. |

```yaml
# W001.meta.yaml (EXAMPLE)
accessories:
  J1:
    "1": {part_id: BACKSHELL-EX}   # the first accessory of J1
  W1:
    "2": {part_id: SLEEVE-EX}      # the second accessory of W1
```

The mass of an accessory in the budget: it is a length when its multiplier is `length` or `total_length` (the length of the cable, or of all its wires) or its unit is `mm`, `cm`, `m`, `km`, `in` or `ft` (exact factors: 1 in = 25.4 mm, 1 ft = 304.8 mm, the same units as the rule `voltage-drop`), and its mass is that length times the `mass_g_per_m` of its part. Else it is counted in pieces: its BOM quantity (`qty` times the value of its multiplier, as WireViz counts it in the BOM) times the `mass_g` of its part. An accessory without a `part_id`, or whose part has no such mass, reads `to fill in` and makes the total incomplete. The jacket of a cable is no accessory: give it in the `mass_g_per_m` of the cable part.

The records follow their accessories: when you clear the type of an accessory in the Inspector, its record goes, and the records of the rows below move up one row with their accessories. A rename of a connector renames its key; a connector or cable that you remove takes its records along; copy and paste carry them. When you change the list in the `.yml` outside the Workbench (an editor), check the parts of the rows on the sheet *Budget*: each line names the row and the type of its accessory (`W1 accessory 2: Sleeving`). When the Workbench saves, it drops the record of a row that no longer exists.

### waivers

`waivers` is a list. Each item has the fields `rule_id`, `target` and `reason`, and may have the record of what was accepted: `finding`, `waived_by` and `waived_on`.

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `rule_id` | text | a rule ID, see [ECSS rules](ECSS_RULES.md), `config-placeholder` or `config-missing` | The rule of the finding. `config-placeholder` and `config-missing` accept a placeholder or missing config file for the release check (see [The release check](CLI.md#the-release-check)); the `target` is the file, for example `config/plan.json`, or `config` for a harness without a config folder. |
| `target` | text | the target of a finding | What the finding is about: a wire `W1:1`, a pin `J1:3`, a pair `C1:1+C1:2`, a connector `J1`, two mated connectors `J1+P1`, a cable `C1`, a shield end `C1:s/a`, two roles or classes `power+signal`, or a part ID. Copy it from the rule report. |
| `reason` | text | not empty | Why the finding is acceptable. A waiver without a reason is an error. |
| `finding` | text | the text of the finding, not empty | The text of the finding as it was accepted, copied from the rule report. When the text of the finding is not the same any more, the waiver has no effect: the finding is open again. Optional; without it, the waiver covers any finding of its rule on its target. |
| `waived_by` | text | a name, not empty | Who accepted the finding. Optional. |
| `waived_on` | date | a day in the form `2026-12-31` | The day the finding was accepted. Optional. |

A waiver accepts a **warning** only. A waiver on an error has no effect: the error stays open, and the report lists the waiver under *Waivers without effect*. A waiver that matches no finding is also listed there (a rule ID that no rule has is named as such, with the closest rule ID: `no rule is called lenght-missing (did you mean length-missing?)`), and so is a waiver whose `finding` is not the text of the finding now ("the finding changed since it was waived"). The report shows `waived_by` and `waived_on` with each waived finding, and says when a waiver records no `finding`.

Example (EXAMPLE data):

```yaml
waivers:
  - rule_id: level-missing
    target: J1
    reason: "EXAMPLE: pin 6 is a spare return of the bench lead"
    finding: "J1: pin 6 has a wire but no level in the sidecar (pins.J1.<pin>.level)"
    waived_by: "A. Person"
    waived_on: 2026-12-11
```

### changes

`changes` is the change register of the harness: what changed from one delivery to the next, for the cable maker, as the team template lists its sub-versions (`SV001`, `SV002` …). It is a list, the oldest change first; the last item is the latest change. Each item has a `version` and may have the other fields. Each version is in the list once; letters count without case (`sv002` is `SV002`).

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `version` | text | not empty, no spaces at the ends, each version once (without case) | The version of the change, for example `SV003`. **Change register…** gives a new row the next version of the pattern `plan.json` `change_version` (`SV{n:03}` without it). |
| `date` | date | a day in the form `2026-12-31` | The day of the change. Optional. |
| `by` | text | a name, not empty | Who made the change. Optional. |
| `text` | text | not empty | What changed, in words the cable maker understands. Optional. |
| `revision` | text | a key of the WireViz `metadata.revisions`, not empty | The revision the change belongs to. Optional. |
| `sheets` | text | not empty, for example `all` or `W001, CON_PSU-J1` | The sheets the change touches. Optional; without it the plan names the harness sheet. |

Where it shows:

- The sheet *Change_Register* of the harness plan: after each WireViz revision the changes that belong to it (`Version` the revision, `Sub-Version` the version, `Date`, `Name` from `by`, `Sheets`, `Description` from `text`), then the changes of no revision of the harness, in the order of the file. A missing date, name or text reads *to fill in* and is listed on *Start here*. A long name, sheet list or text wraps in its cell and prints whole.
- The sheet *Cover*: `Sub-Version`, the version of the latest change (only when the register has one). A cover text of `plan.json` can name it as the field `{change}`.
- The harness sheet of the plan: its heading names the latest version after the revision, `VERSION: A, SV002` (only when the register has one).
- The PDF of the drawing (`export --pdf`): the title frame shows `Sub-Version`, the latest version and its day (`SV003, 2026-12-19`), only when the register has one. Nothing is stamped that was not typed.
- `diff`: a change of the register is a change of kind `change`, by its version.
- `export`: a row whose `revision` is not a key of `metadata.revisions`, or whose `sheets` names a sheet that the plan does not have (`all` is every sheet; several sheets are separated by commas), is a warning and a row *Change register rows to check* on *Start here*. When the harness changed after its latest version was exported and the register has no new row, or its latest row is not newer than the version exported or the rows before it by the pattern (or does not follow the pattern), the export warns and *Start here* has the row *Change register without a new row* (see [harness-design-studio export](CLI.md#harness-design-studio-export)). When only the register changed over a plan that people filled in, the export writes the plan again and carries the written results and the other typed cells that match a row of the new plan over; it names the typed cells it does not carry.
- `drc --project` and the project report: the column `Sub-Version`, the latest version (`-` without a register).

In the Workbench, **Design > Change register…** edits it: a table of the columns Version, Date, By, What changed, Revision and Sheets. **Add change** adds a row with the next version, today's date and your name from **Edit > Preferences…** (without one, the name of the row before it), and starts the edit of its text. Type in a cell to change it, type in the empty last row to add a row (it gets the next version when you type none), and paste rows of an old register from a spreadsheet with Ctrl+V (a pasted row gets no date or name that it does not hold). Clear a version, or press **Remove change**, to take its row out. **Suggest from Git…** asks for a Git tag or revision (the newest tag that holds the harness first; `HEAD` without tags), compares the harness as it is in the Workbench with the file of that revision (as `diff REV:FILE FILE` does), and adds a row whose text names what was added, removed and changed since then (`Since v1.2: added wire W3:1; changed pin J1:2 (level).`); read the text and change it. In a folder that is not in a Git repository it asks nothing and says so. The places of the blocks and the register itself are left out. It writes only when you press it. Each change is one step of **Undo** (Ctrl+Z works in the window too) and is kept with **File > Save**.

From the command line, `harness-design-studio changes W201.yml` lists the register, `--add --text TEXT` adds a row with the next version (a day and a name only when you give `--date` and `--by`) and `--suggest REV` prints the text of **Suggest from Git…**. See [harness-design-studio changes](CLI.md#harness-design-studio-changes).

Example (EXAMPLE data):

```yaml
changes:
  - {version: SV001, date: 2026-12-15, by: "A. Person", text: "First issue", revision: A,
     sheets: all}
  - {version: SV002, date: 2026-12-19, by: "A. Person", text: "J1 pin 3 and 4 swapped",
     revision: A}
```

### layout

`layout.<connector ID>` holds the position of a block in the Workbench:

| Field | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `x` | number | a finite number | The horizontal position. |
| `y` | number | a finite number | The vertical position. |

Both fields are necessary. A connector without a position is placed by the Workbench: when no connector of the harness has one, in the three columns of **View > Arrange blocks** (near end left, splices and joints in the middle, far end right); else to the right of the others. Arrange, and a block dragged by hand, write the positions; when you drag one block of a harness that the Workbench placed, the others are written at the places you see. **+ pin** and **Pins** in the Inspector of a connector move the blocks under it down as far as the new pin rows need, and write their positions too, so a block never grows over the block below it.

### Requirement IDs

The verification matrix of a project traces each requirement to the design items that meet it. The field `reqs` of the harness, of a connector and of a wire lists the requirement IDs that the item serves, copied from the requirement tool of the team. Harness Design Studio does not look the IDs up and opens no link to a requirement tool. The IDs are text: a number is read as its text. An empty list is the same as no list.

```yaml
harness:
  reqs: [REQ-HAR-001]
connectors:
  J1:
    reqs: [REQ-PWR-010]
wires:
  C1:
    "1": {reqs: [REQ-EMC-020]}
    "2": {reqs: [REQ-EMC-020]}
```

- In the Workbench, the Inspector has the field **Requirements** for a connector and for one or more wires, and **Harness requirements** when nothing is selected. Type the IDs with a comma between them: `REQ-PWR-010, REQ-EMC-020`.
- The harness plan has the sheet *Requirements* (harness, requirement, title, item) when an item names a requirement ID. Without one, the sheet is not there.
- `harness-design-studio wires --project DIR --trace FILE` writes the trace matrix of all the harnesses of a folder. See [Requirement trace matrix](CLI.md#requirement-trace-matrix).
- The block diagram `system.blocks.yaml` takes the same field on a block and an interface, for the requirements that the systems engineer allocates to a unit or an interface. See [Requirement IDs](BLOCKS_FORMAT.md#requirement-ids).
- With [requirements.csv](#requirementscsv) in the config folder, the rule `req-unknown` gives a warning for an ID that the file does not list, and the plan and the trace matrix show the title of each requirement. Without the file the rule is not checked.

### Example

This example is fictitious (EXAMPLE). It is `bench.meta.yaml` for the harness `bench.yml`.

```yaml
# EXAMPLE data only. It is not a real design.
harness: {label: "bench lead EXAMPLE", kind: EM}
connectors:
  J1: {mates_device: OBC (EXAMPLE), mates_connector: J5, icd_doc: ICD-0001, icd_version: "1",
       length_to: rear, part_id: CONN-EX-01}
pins:
  J1:
    "1": {direction: out, level: 28V, current_a: 1.0, role: power, termination: crimp}
    "2": {direction: in, role: return, termination: crimp}
  J2:
    "1": {direction: in, level: 28V, role: power}
wires:
  W1:
    "1": {part_id: WIRE-EX-01, label: W1-1}
  C1:
    "1": {twisted_group: TP1}
    "2": {twisted_group: TP1}
    s: {shield_end_a: backshell_360, shield_end_b: backshell_360}
waivers:
  - {rule_id: wire-direction, target: "C1:1", reason: "Bench lead for a test only (EXAMPLE)."}
layout:
  J1: {x: 0, y: 0}
  J2: {x: 400, y: 0}
```

## The config folder

The config folder holds the values that the rules need. No tool may invent them. To make the folder, type `harness-design-studio config config`. `drc`, `plan` and `export` use the folder `config/` next to the harness when it exists, and so does the Workbench (**Design > Config and parts…** shows it). Give `--config DIR` for another folder, and `--config none` for no config folder.

The folder has these seven files, and the optional `workmanship.json`. Each file holds one JSON object.

| File | Contents |
| --- | --- |
| `derating.json` | Derating factors, temperature margins, ampacity tables. |
| `emc.json` | The grounding concept of shields, and the signals that need a shield. |
| `segregation.json` | Roles and levels that must stay apart, and the gap between power and return pins. |
| `parts.json` | The parts list, with approval status and ratings. |
| `plan.json` | The settings of the harness plan: the label format. |
| `naming.json` | The signal map of the project (team signal names and the project names that replace them at a wire import), its role map and how its devices write signal names (line ends, endings, prefixes). |
| `colours.json` | The colour code of the project: the WireViz colours that a wire of a signal may have (rule `wire-colour`). |
| `workmanship.json` | Optional. The workmanship reference of each process (crimp, splice, test …), a review list for each splice and joint, and the limits of the rules `joint-wire-count` and `shield-splice-count`. |

The folder can also hold `library.json`: the folder of the connector library. It is optional. `harness-design-studio config` does not write it, but checks it when it is there. See [library.json](#libraryjson). The same holds for `requirements.csv`, the requirement IDs of the project. See [requirements.csv](#requirementscsv). `types.json` holds the own block types, models, interface types, harness kinds, pin terminations and pigtail colour codes of the project, the own fields of its harnesses and the first letters of new solder joints and splices (see [Your own types](BLOCKS_FORMAT.md#your-own-types)); the folder `icons/` holds the pictures of the team for its block types (see [Pictures of block types](BLOCKS_FORMAT.md#pictures-of-block-types)). `proposal.json` holds the goals of the team for **Propose harnesses…**, in their order, and the most plugs (see [Propose harnesses](CLI.md#propose-harnesses)); no rule reads it.

**Team standards.** A team keeps its config folder as a standard and starts each project from it: `harness-design-studio standard save NAME` (or **Design > Team standards…**) saves the config files, `types.json`, `proposal.json`, the pictures of `icons/`, `library.json`, the kind folders and an inner connector library, but not `requirements.csv`; `standard apply NAME` copies them into the config folder of a project. A config folder that took a standard holds `standard.json`: the name and version of the standard and the hash of each file it took. The rules do not read it. See [harness-design-studio standard](CLI.md#harness-design-studio-standard).

Rules for all files:

- A missing file is the same as a file with no values.
- `"placeholder": true` means that a person has not reviewed the values yet. The rules do not use a placeholder file. Each rule that needs it is *not checked* and names the file.
- `"placeholder": false` (or no `placeholder` key) means that a person has reviewed the file. `placeholder` must be `true` or `false`.
- Each file can hold only the keys of its table below, `placeholder` and `_sources`. Another key is an error that names the file and the key, for example `derating.json: contact_curent_factor: unknown key; the keys are ...`.
- `_sources` is a mapping of key to the requirement ID and the note of a value. The profile writes it. The rules do not read it.
- A value that is not correct (for example a factor above 1) is not used. The rule is *not checked* and the report gives the reason.

Harness Design Studio writes the files with `placeholder` first, then the keys sorted, in UTF-8.

To set or remove one key, type `harness-design-studio config config --set FILE.KEY VALUE` or `--unset FILE.KEY`, or use **Set** and **Unset** in **Design > Config and parts…** of the Workbench. Both use the checks of the rules and refuse a value that the rules cannot use. See [Set one key](CLI.md#set-one-key).

### Config files of a harness kind

A team can give other values for each kind of harness (sidecar `harness.kind`: `FM`, `EM`, `QM`, `Flatsat`, `TVAC` or a kind of `config/types.json`). Put them in the optional folder `kinds/<KIND>/` of the config folder, for example `config/kinds/FM/derating.json`.

- A kind folder can hold only files with the names of the config files above: the seven files and `workmanship.json`. A kind folder has the name of a kind of the project (`FM`, `EM`, `QM`, `Flatsat`, `TVAC` or a kind of `config/types.json`). Another file or folder is an error. `types rename` renames the kind folder with the kind. A name that starts with a dot (for example `.gitkeep`) is left out.
- For a harness of a kind, a reviewed file of its kind folder changes only the keys that it holds. Each key that it leaves out keeps the value of the base file of the same name. A key is taken whole: a kind file with `ampacity_a_by_awg` or `families` replaces that whole table, not single rows of it. The sources under `_sources` of both files are kept, those of the kind file first. A base file that is still a placeholder gives no value under a kind file. (Before 6.48.0 a kind file replaced its base file as a whole.)
- A key set to `null` in a file of a kind folder has no value for that kind: the base value does not count, and the rule that needs it shows *not checked* (for example `"release_blockers": null` in `kinds/Bench/plan.json`). Type `config config/kinds/Bench --set plan.release_blockers null`; `--unset plan.release_blockers` takes the `null` out, and the base value counts again.
- A file of a kind folder that is still a placeholder (`"placeholder": true`) is not used: the base file counts for the kind, and the rule report names the kind file as a placeholder that is not used. Review it and set `placeholder` to `false` to use it.
- **Projects of an earlier version.** Since 6.48.0 the base values hold for every kind where the kind file does not set them. A project with kind files can therefore show more release blockers (a `release_blockers` entry of the base `plan.json` now holds for the kind) and more checked rules (a base limit now counts for the kind) than before. Set a key to `null` in the kind file where a base value must not hold for that kind.
- A harness without a kind, a kind without a folder, and a file that the kind folder does not have: the base file is used.
- Each file of a kind folder has the rules of all files (above).
- The tool has no values for a kind. It writes no kind folder by itself.
- `config --set` and the Config window (**For harness kind**) write into `kinds/<KIND>/` only for a kind of the project: a folder for another name is refused, with the kind of the project when only the case differs (`kinds/flatsat`: *Did you mean kinds/Flatsat?*). Make a new kind in **Design > Types of the project…** (or `types add harness_kinds NAME`) first. They refuse the folder `kinds` itself and any folder inside a kind folder as the folder to write into, and a key of `library.json` in a kind folder. They write only the file of the key into a kind folder, never placeholder copies of the other files. When an Unset leaves a file of a kind folder with no value (a key set to `null` is a value), the file goes, and so do the kind folder and `kinds` when that leaves them empty.
- The placeholder files with no value that `config --set` wrote into a kind folder before 6.47.0 no longer hide the base files: they are not used. You can remove one with `config config/kinds/<KIND> --unset FILE.placeholder`.

The rule report (`drc`), `plan` and `export` print which files they used, for example:

```
Config files (harness kind FM: a file of kinds/FM/ changes the keys that it holds; the other keys come from the base file of the same name):
  derating.json: kinds/FM/derating.json (kind FM) over derating.json (base)
  emc.json: emc.json (base); kinds/FM/emc.json is a placeholder and not used
  segregation.json: none
```

The JSON report holds the same data as `config`, with `over` (the base file under each kind file) and `unused` (each kind file that is a placeholder) when there are any. The sheet *Provenance* of the harness plan lists each config file that it read (`config/kinds/FM/derating.json` and `config/derating.json` under it) and the row *Config set*. The provenance file of `export` lists the file of the kind and the base file under it as inputs, so `export --check` sees a change of either. `harness-design-studio config DIR` checks every file of the folder and of each kind folder.

### derating.json

| Key | Type | Allowed values | Used by |
| --- | --- | --- | --- |
| `contact_current_factor` | number | above 0, at most 1 | `current-over-contact`: above the rating x this factor is a warning, above the rating itself an error. Without it only the rating is checked, and the report says that the derating was not. |
| `contact_rating_key` | text | the name of a part rating | `current-over-contact`. The rating of the contact part that holds its current. When it is not set, the rule reads the rating `contact_current_a`. |
| `connector_voltage_factor_withstand` | number | above 0, at most 1 | `connector-voltage` |
| `connector_voltage_factor_rated` | number | above 0, at most 1 | `connector-voltage` |
| `connector_temperature_margin_c` | number | 0 or more | `temperature-margin` |
| `wire_voltage_factor` | number | above 0, at most 1 | `wire-voltage` |
| `wire_temperature_margin_c` | number | 0 or more | `temperature-margin` |
| `max_ambient_temperature_c` | number | above -273.15 | `temperature-margin` |
| `max_mating_cycles` | whole number | 1 or more | `mating-cycles` |
| `temperature_derating` | number | above 0, at most 1 | `current-over-wire`, `bundle-current` |
| `bundle_factor_by_count` | mapping: wire count to factor K | counts 1 or more; factors above 0, at most 1; factors do not rise as the count rises | `bundle-current`; `current-over-wire` |
| `bundle_derating` | number | above 0, at most 1 | `current-over-wire`, when `bundle_factor_by_count` is not usable |
| `ampacity_a_by_awg` | mapping: AWG to amperes | AWG 0 to 40 (whole numbers); amperes above 0 | `current-over-wire`, `bundle-current` (wires with an AWG gauge) |
| `ampacity_a_by_mm2` | mapping: cross-section in mm² to amperes | cross-section above 0; amperes above 0 | `current-over-wire`, `bundle-current` (wires with a mm² gauge) |
| `max_voltage_drop_v` | number | above 0 | `voltage-drop`. The largest drop over one wire, in volts. No profile writes it: the project sets it. |
| `rf_power_factor` | number | above 0, at most 1 | No rule uses it now. The profile writes it. |
| `partial_load_factor` | mapping | `below_25_percent`, `25_to_50_percent` and `above_50_percent` (each optional, at least one) to factors L above 0 | No rule uses it now: `bundle-current` does not apply the factor L (a note on the method says so). The profile writes it. |

### emc.json

| Key | Type | Allowed values | Used by |
| --- | --- | --- | --- |
| `shield_bonding` | text | `both_ends_backshell` | `shield-bonding`, `shield-parts` |
| `shield_end_a` | text | a shield end, for example `backshell_360`, `pigtail`, `floating` | `shield-wrong-end` |
| `shield_end_b` | text | a shield end, for example `backshell_360`, `pigtail`, `floating` | `shield-wrong-end` |
| `shielded_signals` | list of text | signal names, not empty | `signal-unshielded` |
| `same_class_one_bundle` | `true` or `false` | `true`, `false` | No rule uses it now. |
| `conflicting_class_pairs` | list of pairs of text | two different EMC classes in each pair, for example `[["EXAMPLE-A", "EXAMPLE-B"]]` | `emc-mixed`. The classes are compared without case. No profile writes it: the project sets it. |

### segregation.json

| Key | Type | Allowed values | Used by |
| --- | --- | --- | --- |
| `power_return_gap_pins` | whole number | 1 to 1000 | `power-return-adjacent` |
| `category_pairs_to_separate` | list of pairs of text | two different roles in each pair, for example `[["power", "signal"]]` | `category-mixed` |
| `level_pairs_to_separate` | list of pairs of text | two different levels in each pair, for example `[["28V", "3V3"]]` | `level-conflict` |

### parts.json

`parts.json` holds `{"placeholder": ..., "parts": {<part ID>: <record>}}`, the optional contact ratings by connector family (`families`), and two optional records of the source of the parts:

| Key | Type | Meaning |
| --- | --- | --- |
| `parts` | mapping of part ID to record | The parts. The keys of a record are below. |
| `generic_without_part_number` | `true` or `false` | `true`: a part with no `part_number` (and no `generic` of its own) is a generic part. Default: only the parts with `"generic": true` are. Another value is an error. Set it with `config --set parts.generic_without_part_number true`. |
| `families` | mapping of family name to record | Ratings by connector family, for the contacts whose part has no rating of its own. See [Contact ratings by connector family](#contact-ratings-by-connector-family). |
| `_library` | mapping | The parts library: `name`, `version` and `source` (texts that are not empty) and `date` (a day such as `2026-12-31`). Each key is optional. Another key is an error. A person types them, for example with `config --set parts._library.version 3`. No tool fills them in. |
| `_imports` | list of mappings | Each file that `import-parts` read: `{"file": <file name>, "sha256": <SHA-256 of the file, 64 hexadecimal characters in lower case>}`, in the order of the imports. `import-parts` writes it. A record has exactly these two keys. |

The Workbench shows `_library` and the last record of `_imports` in **Design > Config and parts…**.

Each part record can hold these keys:

| Key | Type | Meaning |
| --- | --- | --- |
| `category` | text | The kind of part. No rule reads it. The part pickers of the Workbench offer a part for a connector, a wire or a shield when its category holds `connector`, `wire` or `cable`, or `shield` (case left out), and every part without a category. |
| `manufacturer` | text | The manufacturer. |
| `part_number` | text | The part number of the manufacturer. |
| `description` | text | A short description. |
| `specification` | text | The specification of the part. `wire-specification` reads it. |
| `approval` | text | The approval status. Only `approved` (not case-sensitive) is approved. `part-unapproved` and `part-number-unapproved` read it. |
| `mates_with` | text | The part ID of the mating connector. `mate-mismatch` reads it. |
| `link` | text | A link to the data sheet. The sheet *Review* of the harness plan lists it as a source. |
| `crimp_tool` | text | The crimp tool of a contact part. It is not empty. The sheet *Pinout* of the harness plan shows it for the contact part of each pin. |
| `mass_g` | number, 0 or more | The mass of one piece of the part, in grams. The sheet *Budget* of the harness plan and `drc --project` read it for a connector, a contact part and an accessory counted in pieces. |
| `mass_g_per_m` | number, 0 or more | The mass of one metre of a wire part (one wire, or the shield of a cable), in grams per metre. The sheet *Budget* reads it for the wires and shields of a cable, over the length of the cable, and for an accessory that is a length (see [accessories](#accessories)). |
| `plan_no` | whole number, 1 or more | The number of the part in the tables of the 5.3 harness sheet: the *Cable / Type* number of a wire part as your team numbers its cable types by hand (*used Cable Types*, the Cable / Type columns and the sums). Each number once in `parts.json`. The cable types of a harness without one take the next numbers that no part takes, in the order of their part IDs; without any `plan_no` the numbers follow the part IDs (1, 2, 3, ...), so a new part renumbers the rows after it. **Import parts…** reads it from a column `Plan No.`. |
| `unverified` | `true` or `false` | `true` marks example data that nobody has verified. `part-unapproved` and `part-number-unapproved` report such a part. |
| `generic` | `true` or `false` | `true` marks a generic part: a default of the team's materials list (for example "Micro-D 9 socket" or "Wire AWG24 red" without a part number) that stands in until the actual part number is chosen. The part pickers of the Workbench list the generic parts first and mark them. Another value than `true` or `false` is an error. |
| `ratings` | mapping of name to number | The ratings of the part: `contact_current_a`, `rated_voltage_v`, `dielectric_withstand_v`, `max_temp_c`, `mating_cycles`, `shield_insulated` (1 for yes, 0 for no), `conductive_finish` (1 for yes, 0 for no), `resistance_ohm_per_km` (the resistance of a wire conductor in ohms per kilometre, for `voltage-drop`). |

When you pick a part in **Insert > Add connector** or **Insert > Connect pins…**, the Workbench writes the part ID into the sidecar (`part_id` of the connector, of each new wire) and the part into the WireViz part fields: `pn` the part ID, `mpn` the `part_number` and `manufacturer` the `manufacturer` of the record, each only when the record gives it (Connect pins…: on a cable that the pick makes new). So the WireViz BOM lists the part.

The keys of a part record are free, except `crimp_tool`, `generic`, `plan_no`, `mass_g` and `mass_g_per_m` (a `plan_no` that is not a whole number of 1 or more, or the same `plan_no` on two parts, is an error that names the parts): a `crimp_tool` that is not a text, or that is empty, is an error with the part ID, for example `parts.json: parts.C-EX-01.crimp_tool: give a text that is not empty.` A `mass_g` or `mass_g_per_m` that is not a number of 0 or more is an error too (`parts.json: parts.W-EX-01.mass_g_per_m: give a number of 0 or more.`). No tool fills in a mass: a part without one has no mass in the budget, which then reads `to fill in` and is marked incomplete. The harness plan reads `parts.json` only when a person has reviewed it (`"placeholder": false`).

#### Contact ratings by connector family

A team that thinks "a Micro-D contact takes 3 A" does not have to list every part number. `families` gives the ratings of a family of connectors once:

```json
{
  "placeholder": false,
  "families": {
    "Micro-D (MIL-DTL-83513)": {
      "match": ["M83513/*"],
      "ratings": {"contact_current_a": 3},
      "description": "Optional text"
    }
  }
}
```

The record of a family:

- `match` (list of texts, not empty): patterns (`fnmatch`: `*` any text, `?` one character; upper and lower case are the same). A pattern matches the contact part of the pin (sidecar `contact_part`), the WireViz `mpn` of the connector, its WireViz `type` or its sidecar `part_id`.
- `ratings` (mapping of name to number, not empty): the ratings of the family, numbers of 0 or more. `current-over-contact` reads `contact_current_a` (or the rating that `derating.json` `contact_rating_key` names).
- `description` (text): optional.

- **Which rating counts.** The rating of the contact part (sidecar `contact_part`, else the connector `part_id`) in `parts` comes first. Only when that part has no such rating does a family count: the first family, in the order of the file, that has the rating and matches the pin. When more families match, the finding names the family that was used and the others.
- **Only the contact current.** The other rules (`connector-voltage`, `temperature-margin`, `mating-cycles` and the others) read the ratings of the part only.
- **Strict.** A family that is not as above is an error that names the place, for example `parts.json: families.Micro-D.match: give a list of patterns (fnmatch), for example ["M83513/*"].` The command `config --set parts.families ...` and the Config window refuse such a value and write nothing. They also refuse a rating name that no tool reads, with the nearest known name (*Did you mean contact_current_a?*): a rating must be one of the ratings of a part (see the table above), the rating that `derating.json` `contact_rating_key` names, or a name that the families of the file use already.
- **A shipped family.** The opt-in profile `mil-dtl-83513` (`config --apply-profile mil-dtl-83513`, or the Config window) writes the family `Micro-D (MIL-DTL-83513)` with the pattern `M83513/*` and `contact_current_a` 3, with its source under `_sources` (`families.Micro-D (MIL-DTL-83513)`). It writes no maker's pattern (such as a maker's own Micro-D part numbers): add your own patterns to `match`. See [ECSS rules](ECSS_RULES.md#the-opt-in-profile).
- **Connectors that no family rates.** A connector with a pigtail code (sidecar `pigtail`), or whose WireViz `type` or `subtype` holds the first words of a family name (`Micro-D` of `Micro-D (MIL-DTL-83513)`, letters and digits only, so `Micro D socket` counts), and that no pattern of any family matches, is named: on *Start here* of the plan (row *Connectors no family rates*), after `config --apply-profile` (a `note:` line with the command that adds its MPN) and in the Config window (after **Write profile**, and **Add MPNs to families…**). Without a pattern its contact current stays `not checked`. **Add MPNs to families…** adds the WireViz `mpn` of each such connector (else its `part_id`) to the family that you choose for it: one row for each MPN, with its connectors and why they look like a family member, and every row at *(leave out)* until you choose; `config DIR --add-family-pattern FAMILY PATTERN` does the same on the command line. Only a family that the file has gets a pattern: no family and no rating is made up, and the rating of the family counts only after you added the pattern. Widen a pattern later if you like (`MDM-*`).
- A family is written by a person: `config --set parts.families <JSON>` or **Design > Config and parts…** (key `parts.families`). Save `parts.json` in your team standard to start each new project with it.

To fill `parts.json` from a parts list, use `harness-design-studio import-parts`. See [Command line reference](CLI.md#harness-design-studio-import-parts). A new `parts.json` from an import has `"placeholder": false`, because each value comes from the named source.

### Example

This example is fictitious (EXAMPLE). The values are not real ratings.

```json
{
  "placeholder": false,
  "parts": {
    "CONN-EX-01": {
      "category": "connector",
      "manufacturer": "EXAMPLE",
      "approval": "approved",
      "mates_with": "CONN-EX-02",
      "ratings": {"contact_current_a": 5, "max_temp_c": 150, "mating_cycles": 500}
    }
  }
}
```

### plan.json

`plan.json` holds the settings of the harness plan. It can hold only these keys (and `placeholder` and `_sources`). Another key is an error.

| Key | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `label_format` | text | `sidecar`, `harness_device_connector`, `type_harness_device_connector`, `mpn_harness_device_connector`, or a pattern of your own | The text of a connector label on the harness plan and on the Harness tab. Leave it out for the default: the typed sidecar `label`, else `mpn_harness_device_connector`. |
| `release_blockers` | list of rule IDs | rule IDs in lower case, for example `["part-generic"]` | The rules whose open warnings block a release too, besides `part-unapproved`, `wire-end-open` and `connector-check-stale` (`drc --release`, `export --release`, the release line of **Check**). A waiver with a written reason clears such a warning, as any warning. Set it with `config --set plan.release_blockers '["part-generic"]'`. Each entry must be the ID of a rule of [ECSS rules](ECSS_RULES.md). `config --set` refuses an ID that is no rule (a typing error such as `part-generc`): code `1`, nothing written. A file that holds one still opens, and the rest of the project keeps working, but that entry blocks nothing: `config DIR` prints a `warning:` line, the rule report lists it under *Not checked* (`release-blockers`), and the release check (`drc --release`, `export --release`, the release line of **Check**) under *Warnings (they block nothing)*. Each names the file, the entry and the closest rule ID. Correct the ID, or take it out. |
| `result_words` | mapping of `passed` and `failed` to lists of words | both keys, each at least one word without spaces, no word twice (in any case), for example `{"passed": ["PASS", "OK"], "failed": ["FAIL", "NOK"]}` (your team's words; none is built in) | The words of your team for a passed and a failed test. A *Result* cell of the sheet *Test* of a plan counts as passed or failed when its first word, in any case and without a `.`, `,`, `;`, `:` or `!` at its end, is one of them (`PASS: 0.2 Ohm` passed); any other written text counts as other. The test results of `drc --project`, the System tab head and the project report then say `6 passed, 1 failed, 1 other ("TBD" 1), 2 not written of 10`. A test written in several rows counts with the result written lowest in the sheet. Without the key the tool lists each written text and judges none. |
| `label_not_connected` | list of texts | signal-name patterns (`*`, `?`, `[...]`; case matters), for example `["SGND*"]` | The signals that a connector leaves open on purpose: the field `{no}` of a label pattern names each one that a pin of the connector has and that no wire reaches (`no SHIELD`). |
| `label_not_connected_roles` | mapping of pin role to text | role -> short name, texts with no spaces at the ends, for example `{"signal_ground": "SGND"}`; `{}` for none | The pin roles whose open pins a label names by one short name: when a pin of the connector has the role (sidecar `pins.<connector>.<pin>.role`) and no wire reaches it, the field `{no}` (and the default label) says `no SGND` once, in place of the signal names of those pins. Without the key the default is `{"signal_ground": "SGND"}`; give other short names, more roles (`{"signal_ground": "SGND", "spare": "SPARE"}`) or `{}`. |
| `pdf_min_text_mm` | number | above 0, for example `1.8` (your team's value; none is built in) | The smallest text height in mm that your team reads on a printed harness drawing. `export --pdf` shrinks the drawing down to it and no further: a drawing that would get smaller text is split over several sheets instead. Without the key the drawing is not shrunk below its natural size at all. When the drawing's own text is smaller than the limit (a `tweak` sets a small font), `export --pdf` warns, and the rule `pdf-text-size` gives the same warning on **Check** and on *Start here* for the default paper A3. Without the key it is not checked. |
| `notes` | list of texts and of headed groups | at least one entry; a text, or `{"heading": text, "lines": [texts]}` with exactly these two keys and at least one line | The team notes, for example the labelling rule or the level words of the team (`["Labelling: a label says when a line is left open on purpose (no SGND).", {"heading": "Level", "lines": ["28V power", "3V3 data"]}]`). The sheet *Notes* of the harness plan prints them first, under the heading *Team notes*: a text as one line, a group as its heading in bold with its lines under it (an empty row before each heading but the first). The legend of Harness Design Studio follows under its own heading. Without team notes the legend starts in B5 as before. |
| `block_names` | text | `connector` (the default) or `device` | How the 5.3 harness sheet names its blocks: the title (H8, `near <–> far`), the title of each near block and of each far device side and reference pinout. `connector`: the connector name in the harness (the WireViz connector ID, as the team template names its CON blocks, for example `EX_PWR`). `device`: the device and its connector of the `CON_...` sheet (`PSU-J1`; H8 then names the device of the `CON_...` sheets, as a text), as Harness Design Studio 6.32 and before. |
| `notes_layout` | text | `beside` (the default) or `stacked` | The layout of the sheet *Notes* of the harness plan. `beside`, as the team template: the table of each pigtail colour code in columns B and C, the team notes (`notes`) beside them in column E, and the legend under both across the page. `stacked`: the team notes, the legend and the tables one under the other in column B, as Harness Design Studio 6.33 and before. A harness without a pigtail colour code always has the stacked sheet. |
| `cover_document_number` | text of one line, may hold fields | any | The document number on the sheet *Cover* of the harness plan (`Doc.-No.`). |
| `cover_release` | text of one line, may hold fields | any | The release on the sheet *Cover* (`Release`). |
| `cover_company` | text of one line, may hold fields | any | The company on the sheet *Cover*. The WireViz `metadata.company` of a harness comes first. |
| `cover_contact` | text of one line, may hold fields | any | The contact information on the sheet *Cover*. |
| `cover_title` | text of one line, may hold fields | any | The big title of the sheet *Cover* (A17), for example the project name (`PROJECT EXAMPLE`). Without it the cover shows the WireViz `metadata.title` (else the harness name); the harness sheet keeps `metadata.title` in H6 either way. |
| `cover_plan_line` | text of one line, may hold fields | any | The line under the title of the sheet *Cover* (A19), for example `EX-100-{title}-{harness}`. Without it the cover shows `<harness> Harness Plan`. |
| `change_version` | text of one line | the running number `{n}` once, which may have a width such as `{n:03}`; nothing else in braces | The version that a new row of the change register (sidecar [`changes`](#changes)) gets in **Design > Change register…**: the number one above the highest number of the versions that follow the pattern. Without the key `SV{n:03}` (`SV001`, `SV002` …, the team template); for example `C-{n}` gives `C-1`, `C-2`. |

The label formats:

- No `label_format` (the default, also when the file is missing or a placeholder): the `label` of the connector in the sidecar when one is typed, else the label of `mpn_harness_device_connector` followed by the field `{no}`, for example `EX-MD25S-01 [H1:CDH:J3]`, or `EX-MD25S-01 [H1:CDH:J3] no SGND` when a pin of role `signal_ground` has no wire. A typed label is never replaced. Earlier versions had `sidecar` as the default; a team that wants that back writes `"label_format": "sidecar"`.
- `sidecar`: the `label` of the connector in the sidecar. When the sidecar has no label, the plan shows *to fill in*.
- `harness_device_connector`: the harness name, the device and the device connector, with `:` between them, for example `W001:MTQ1:J01` for the harness `W001.yml` and a connector with `mates_device: MTQ1` and `mates_connector: J01`. A connector without `mates_device` and `mates_connector` plugs into nothing: its label is the harness name and the connector ID, for example `W001:P3`. When only one of the two is given, the other shows *to fill in*. An inline connector gives its `mates_harness` in place of the device: `W010:W011:J5` (see [Inline connectors](#inline-connectors)). The `label` of the sidecar is not used in this format: the form is fixed, so that the bench can rely on it.

- `type_harness_device_connector`: the WireViz `type` of the connector, then the label of `harness_device_connector` in square brackets, for example `CONN-EX-25 [H1:CDH:J3]` for the harness `H1.yml` and a connector with `type: CONN-EX-25`, `mates_device: CDH` and `mates_connector: J3` (EXAMPLE). A connector without a `type` shows *to fill in* in its place: `to fill in [H1:CDH:J3]`. The rest is as in `harness_device_connector`.

- `mpn_harness_device_connector`: the manufacturer part number (MPN) of the connector, then the label of `harness_device_connector` in square brackets, for example `EX-MD25S-01 [H1:CDH:J3]` (EXAMPLE), the form many AIT teams write on the sleeve. The MPN is the WireViz `mpn` of the connector; without one, the `part_number` of its sidecar `part_id` in `parts.json` (only when `parts.json` is reviewed); else *to fill in*: `to fill in [H1:CDH:J3]`. A connector that plugs into nothing: `EX-MD25S-01 [H1:P3]`. The rest is as in `harness_device_connector`; the sidecar `label` is not used.

- A pattern of your own: any text with at least one of the fields `{harness}`, `{device}`, `{connector}`, `{id}`, `{type}`, `{label}`, `{mpn}` and `{no}` in braces, for example `"{harness}-{device}/{connector}"` gives `W001-MTQ1/J01`. `{harness}` is the harness name, `{device}` the device (or the `mates_harness` of an inline connector), `{connector}` the device connector, `{id}` the name of the connector in the harness, `{type}` its WireViz type, `{label}` its sidecar `label`, `{mpn}` its MPN (as in `mpn_harness_device_connector`) and `{no}` the lines it leaves open on purpose: first the short name of each role of `label_not_connected_roles` that an open pin has (`no SGND`), then the signals of `label_not_connected` on its other open pins (`no SHIELD`): `no SGND`, or `no SGND, no SHIELD` for two, or nothing. A field without a value shows *to fill in*; `{no}` is then empty, and the spaces at the end of the label go. For example `"{mpn} [{harness}:{device}:{connector}] {no}"` gives `EX-MD25S-01 [H1:CDH:J3] no SGND` when pins 5 and 9 of the connector have the role `signal_ground` (signals `SGND_A`, `SGND_B`) and no wire reaches them. Write `{{` and `}}` for a brace. A word in braces that is not a field, or a text with no field, is an error that names the fields.

Where the label shows: the sheet *Labels*, the heading of each connector block of *Production* and *Pinout*, the *Harness Side* heading of each connector on the harness sheet of the 5.3 layout (without a label it keeps the 5.3 text `TYPE [HARNESS:DEVICE:CONNECTOR]`), and the Harness tab of the Workbench, as a second line of the block title (a long label is shortened in the middle; the tooltip of the block holds all of it).

The cover keys: each one is optional. Without it, or while the file is a placeholder, the cell reads *to fill in* as before (`cover_title` and `cover_plan_line`: the cover shows its default). A text may hold the fields `{harness}` (the harness name), `{kind}` (the harness kind), `{pn}` (WireViz `metadata.pn`), `{revision}` (the latest key of `metadata.revisions`), `{title}` (`metadata.title`, else the harness name) and `{change}` (the version of the latest row of the change register, sidecar [`changes`](#changes)), for example `"DOC-{harness}-{revision}"` gives `DOC-W001-B` (EXAMPLE). When a field of the text has no value, the cell reads *to fill in*. Write `{{` and `}}` for a brace. A word in braces that is not a field, or a text of more than one line, is an error that names the fields. A kind folder (`config/kinds/<KIND>/plan.json`) gives a kind its own cover, for example its own document numbers; a team standard carries them like every config file.

The wire labels are the same in all formats: the `label` of the wire in the sidecar, else the WireViz wire label.

This example is fictitious (EXAMPLE):

```json
{
  "placeholder": false,
  "label_format": "harness_device_connector"
}
```

### naming.json

`naming.json` holds the signal map, the role map and the naming styles of the project. It can hold only `signal_map`, `role_map`, `line_ends`, `same_endings`, `prefixes`, `devices`, `direction_words` and `pin_columns` (and `placeholder` and `_sources`). A value that is not correct is an error.

| Key | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `signal_map` | mapping of text to text | team signal name to project signal name; names that are not empty and have no spaces at the ends; a project name must not also be a team name (no chains) | The wire import (`wires --import --config`) and a paste into the **Wires** tab rename each `Signal` cell that is a team name to its project name, and list each rename. |
| `role_map` | mapping of text to text | a signal-name pattern (`*`, `?`, `[...]`; case matters) to a pin role; texts that are not empty and have no spaces at the ends | For a pin with no role in the sidecar, the Inspector and the **Role** column of the pin table show the role that the patterns propose for its signal name, as `return? (proposed, not stated)`. When patterns that match give different roles, nothing is shown. The role is not written: type it to state it. |
| `line_ends` | list of pairs of texts | pairs of two different words of letters, such as `[["CMD", "RSP"]]` | More words that are the two ends of one line, for the rules `wire-signal-mismatch` and `link-signal-mismatch` and **Connect by signal names**. `TX`/`RX`, `TXD`/`RXD`, `TXP`/`RXP`, `TXN`/`RXN`, `DOUT`/`DIN`, `MOSI`/`MISO` and `SDO`/`SDI` are built in. They do not change the directions that `wire-direction` reads from a name. |
| `same_endings` | list of pairs of texts | pairs of two different endings (one letter, a number, `+` or `-`), such as `[["A", "P"], ["B", "N"]]` | Endings that are the same line at the two ends, for the same rules: a device that writes `TXA` where the far device writes `RX_P`. `+` = `P` and `-` = `N` are built in. Endings that would make the two lines of a pair the same (`P` and `N`, `+` and `-`, `H` and `L`, `A` and `B`) are refused. No A/B rule is built in, because makers differ on whether `A` is the + or the - line of RS-422 and RS-485: check both ICDs. |
| `prefixes` | list of texts | names of letters and digits, such as `["RS422"]` | Words in front of a signal name that the far end may leave out (an interface or bus name): `RS422_TXA` and `TXA` are the same name. A prefix is taken off one end or off both ends: with `["RS422", "UART"]`, `RS422_TX` and `UART_RX` are the two ends of one line (two devices that each put their own interface name in front). Without `prefixes` nothing is taken off. **Connect by signal names** reads the same: it proposes the pins that pair with a prefix off at most one end first, then those that pair only with a prefix off each end. |
| `devices` | mapping of device name to `same_endings` and `prefixes` | `{"VRWD6": {"same_endings": [["A", "P"]], "prefixes": ["RS422"]}}` | The endings and prefixes of one device only: they count when a pin of a connector whose `mates_device` is that device is compared (case is left out, and each run of separators (a space, `_`, `.`, `-`) is one separator: `RW-1` and `rw_1` are the same device, `RW1` is another). A key that names no device of the project (no block or subsystem of the block diagram and no `mates_device` of a sidecar of the folder) is a finding of `wire-signal-mismatch` with the target `naming.json devices.<name>`. A block rename (`blocks rename`, or **Name** on the System tab with **Change them too**) renames the key too. Use it for one maker's way of writing names, so that a crossed pair at a device of another maker is still found; `same_endings` and `prefixes` at the top hold for every device. The same checks as for those keys. Endings that would make the two lines of a pair the same together with the top-level ones are left out. |
| `direction_words` | mapping of text to a mapping | a word of your team (no spaces at the ends) to `direction` (`in`, `out`, `bidir` or `passive`) and/or `role` (a text with no spaces at the ends); `{}` reads as nothing | The direction words of your team's pin tables, for `library import-device` and the **Direction** column of the pin table (typed or pasted). They add to the built-in words (`IN`, `OUT`, `BIDIR`, `IN-OUT`, `IN/OUT`, `I/O`, `IO`, `PASSIVE`, `PWR`, `PWR-IN`, `PWR-OUT`, `PWR-RET`, `GND`, `SGND`, `SHIELD`, `-`) or give a built-in word another meaning, for example `{"STBY": {"direction": "in"}, "PWR": {"direction": "out", "role": "power"}}`. A word that is not a plain direction is kept in the pin `notes` (`direction word: PWR-IN`). |
| `pin_columns` | mapping of text to text | a heading of your team's pin tables to the column it is (`pin`, `signal`, `function`, `direction`, `level`, `role`, `description`, `notes`, ... as the device table and the pin table name them) | More headings for `library import-device` and a paste with a row of headings into the pin table. `Pinout`, `Pin no`, `Pin number` (`pin`) and `Signal name` (`signal`) are built in. |

Without the file, or when the file is a placeholder, nothing is renamed. The import compares the whole cell, with case. The export does not rename back.

The rules compare signal names as words: case and the separators (a space, `_`, `.`, a `-` between two words) are left out, the last word is compared as an ending, and a line-end word with one more letter is the word and an ending (`TXA` is `TX` and `A`). Without the file, or when the file is a placeholder, only the built-in words count. When the reviewed file has `line_ends`, `same_endings` or `prefixes`, it is an input of the rule report and the export (the provenance lists it), and a change of it makes the outputs stale. A release does not need the file. When `naming.json` could pair two names that do not pair, the warning says what to add: for the device that writes its names its own way when the pins name their devices (`mates_device`), for example `add {"devices": {"VRWD6": {"same_endings": [["A", "P"]]}}} to config/naming.json (for VRWD6 only)`, else `add ["A", "P"] to same_endings and "RS422" to prefixes in config/naming.json (for every device of the project)`; for two names that each have their own words in front (`EXAMPLE_CMD_TX_P` and `UART_RX_P`) it offers a prefix for each name (`add "EXAMPLE_CMD" and "UART" to prefixes ...`). When nothing would pair them, the warning names the keys to use (`line_ends`, `same_endings`, `prefixes`, `devices`) and asks to check the wire for a crossed pair or a row shifted by one. It never offers endings that make the two lines of a pair the same, so a crossed pair is not hidden.

The tool has no built-in role map. Without the file, when the file is a placeholder, or without `role_map`, the Workbench shows no role from a signal name. A role from `role_map` is only a hint for the person: the rules, the harness plan and the other outputs read only the role in the sidecar (`pins.<connector>.<pin>.role`). The Workbench reads the base `naming.json` of the config folder, as it reads `parts.json` for the part picker.

This example is fictitious (EXAMPLE):

```json
{
  "placeholder": false,
  "signal_map": {"EXAMPLE_CANH": "CAN_H", "EXAMPLE_CANL": "CAN_L"},
  "role_map": {"EXAMPLE_PWR_*": "power", "*_EXAMPLE_RTN": "return"},
  "same_endings": [["A", "P"], ["B", "N"]],
  "prefixes": ["EXAMPLE422"]
}
```

### colours.json

`colours.json` holds the colour code of the project for the rule `wire-colour`. It can hold only `signal_colours` (and `placeholder` and `_sources`). A value that is not correct is an error: the file is strict.

| Key | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `signal_colours` | mapping of text to list of texts | a signal-name pattern (`*`, `?`, `[...]`; not empty, no spaces at the ends) to a list of one or more WireViz colour codes, each one time (`RD`, `BK`, `GNYE`: colours of two capital letters that WireViz knows) | A wire whose pin signal at either end matches a pattern must have a colour of its list. Case matters in a pattern. When a signal matches more than one pattern, the colour must be in each list. |

The tool has no built-in colour code of signals. Without the file, when the file is a placeholder, or without `signal_colours`, the rule `wire-colour` is *not checked*. A wire on a pin of a connector with a pigtail colour code (sidecar `pigtail`) is left to the rule `pigtail-colour`, unless its leads are spliced to the harness wires (`pigtail_splice: true`): see [Pigtail colour codes](#pigtail-colour-codes). `harness-design-studio config` writes the file as a placeholder. A file of a kind folder (`kinds/FM/colours.json`) changes the keys that it holds over the base file for a harness of that kind (`signal_colours` is one key: a kind file that holds it replaces the whole table). The rule compares the colour of the wire as WireViz holds it (`colors`, or the colour of `color_code`).

This example is fictitious (EXAMPLE). It is not a colour code of a real project:

```json
{
  "placeholder": false,
  "signal_colours": {
    "PWR": ["RD"],
    "PWR-RET": ["BK"],
    "GND": ["BK", "GNYE"],
    "*_P": ["WH", "RD"]
  }
}
```

### workmanship.json

`workmanship.json` says which reference the bench follows for each process of a harness: a chapter of a workmanship standard or a work instruction of your team. It is optional: `harness-design-studio config` does not write it, and without it nothing changes (no sheet *Workmanship* in the plan, no input file in the provenance, no release blocker). The file is strict: a value that is not correct is an error that names the key. A file of a kind folder (`kinds/FM/workmanship.json`) changes the keys that it holds over the base file for a harness of that kind (`references` is one key: a kind file that holds it replaces all the references).

| Key | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `references` | mapping of text to text | process name (not empty, no spaces at the ends) to a reference (a text that is not empty), at least one | The reference of each process. The processes: each pin termination of the project (`crimp`, `solder` and those of `types.json`), `splice`, `joint`, `pigtail_splice` (factory pigtail leads spliced to the harness wires; without a reference of its own it takes that of `splice`), `shield`, `sleeving`, `stripping`, `harness_identification`, `connector_mating`, `test`, and any process of your own (such as `lacing`). |
| `splice_checks` | list of texts | texts that are not empty, none twice | The review list of the splices and joints, a row each on the sheet *Workmanship*, to tick by hand. The list is the same for each splice and joint, so the sheet prints it once and names them all. |
| `max_wires_per_joint` | whole number | 1 to 10000 | Rule `joint-wire-count`: the most wire ends (shields too) on one splice or joint. No profile sets it. |
| `max_shield_wires_per_splice` | whole number | 1 to 10000 | Rule `shield-splice-count`: the most cable shields on one splice; the drain wire is not counted. The profile `nasa-std-8739.4a` writes 4 (NASA-STD-8739.4A 11.3.2). |

- **The sheet *Workmanship*.** When a person has reviewed the file (`"placeholder": false`) and it holds `references`, the harness plan has the sheet *Workmanship* after *Test*. It lists the processes that this harness uses, each with the connectors, splices or cables that use it and its reference: the pin terminations of its connectors, `connector termination` (the connectors with a pin that a wire reaches and that has no sidecar `termination`; its reference always reads `to fill in`, so the missing termination shows and counts on *Start here*), `splice`, `joint`, `pigtail_splice` (the connectors whose factory pigtail leads are spliced to the harness wires, sidecar `pigtail_splice`; the reference of `pigtail_splice`, else of `splice`, and a *Location* that always reads `to fill in`), `shield` (a cable with a shield), `sleeving` (when it has a splice or a joint), `stripping` (when it has a wire on a connector), and always `harness_identification`, `connector_mating` and `test`; then each process of your own in the file. A process of the harness without a reference reads `to fill in`. Then each splice and joint has a block: its termination and its count of wires in the heading, with the limit of your team (`wires: 48 (max_wires_per_joint 24)`, or `wires: 48 (joint-wire-count not checked: no max_wires_per_joint)` when the file gives none), and a row with its reference and its *Location*, which always reads `to fill in` (WireViz holds no place along the harness; the bench writes it in). Then the review list once: a heading that names all the splices and joints, and a row for each item of `splice_checks` with them all as its item and an empty column *Done*. *Start here* counts the locations with the values for manufacture and the missing references with the other values.
- **One reference at a time.** `config --set workmanship.references.crimp TEXT` sets one reference, `--set workmanship._sources.references.crimp TEXT` its source. In **Design > Config and parts…** choose `workmanship.references.crimp` (or another process) in **Key**, or `workmanship.references` for all of them as JSON.
- **The profile.** `config --apply-profile nasa-std-8739.4a` writes the chapter numbers of NASA-STD-8739.4A with Change 4 for each process, its review list for splices and `max_shield_wires_per_splice` 4. It keeps each reference that you wrote. See [The opt-in profile](ECSS_RULES.md#nasa-std-87394a).
- Save the file in your team standard to start each project with it.

This example is fictitious (EXAMPLE):

```json
{
  "placeholder": false,
  "references": {
    "crimp": "EXAMPLE WI-12 crimping",
    "splice": "EXAMPLE WI-14 splices",
    "lacing": "EXAMPLE WI-20 lacing"
  },
  "splice_checks": ["Location marked on the drawing (EXAMPLE)"],
  "max_wires_per_joint": 6
}
```

### library.json

`library.json` tells where the connector library is, which connectors of a device are left out by default, and how a KiCad netlist is read. The command `harness-design-studio library --config DIR`, the library and device windows of the Workbench and `harness-design-studio config DIR` (a check only) read it. The rule `library-drift` reads its `folder` to find the library entries of the connectors (see [Library drift](#library-drift)); the provenance file lists the entry files that the rule reads, but not `library.json` (see [Library files](CLI.md#library-files)). It can hold only these keys. Another key is an error.

| Key | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `folder` | text | a folder | The library folder. A relative path is relative to the config folder. |
| `exclude` | list of texts | connector names or patterns (`*`, `?`, `[...]`), not empty, no spaces at the ends | The connectors of a device that `library add-device` and the Workbench leave out when you do not name the connectors, for example the interdeck connectors `["J1", "J2"]`. Case matters. The tool has no default list. |
| `kicad` | object | the keys below | How `library import-kicad` reads a KiCad netlist. Each key is optional. |
| `placeholder` | true or false | `true`, `false` | With `true`, the file gives no folder, no `exclude` and no `kicad`. |

The keys of `kicad`. Another key is an error. None of them is a value of a design: they only find the connector parts and pre-set the ticks. See [A device from a KiCad netlist](CLI.md#a-device-from-a-kicad-netlist).

| Key | Type | Allowed values | Meaning |
| --- | --- | --- | --- |
| `references` | list of texts | patterns (`*`, `?`, `[...]`), at least one, not empty, no spaces at the ends | The reference designators of the connector parts. Case matters. Default: `["J*", "P*", "X*"]`. |
| `exclude_footprints` | list of texts | patterns, not empty, no spaces at the ends | A connector part with a footprint that matches starts unticked. Default: none. |
| `select_field` | text | a symbol field name | When set, only the connector parts that have this field set (not empty, not `no`, `false` or `0`) start ticked. Default: none. |
| `interface_field` | text | a symbol field name | The symbol field that gives the interface name. Default: none. |
| `type_field` | text | `Value`, `Footprint` or a symbol field name | What gives the WireViz `type` of a connector. Default: `Value`. |
| `pn_field` | text | a symbol field name | The symbol field that gives the WireViz `pn` of a connector. Default: none. |

When the file is missing, has no `folder` or is a placeholder, there is no library folder: give `--dir DIR`, or choose the folder in the window. The tool has no default library folder. The format of the library is in [harness-design-studio library](CLI.md#harness-design-studio-library).

This example is fictitious (EXAMPLE):

```json
{
  "placeholder": false,
  "folder": "../library",
  "exclude": ["J1", "J2"],
  "kicad": {
    "references": ["J*", "P*"],
    "exclude_footprints": ["EXAMPLE:TestPoint*"],
    "select_field": "Offboard",
    "interface_field": "Interface",
    "pn_field": "PN"
  }
}
```

### requirements.csv

`requirements.csv` lists the requirement IDs that the project knows, copied from the requirement tool of the team. It is optional. `harness-design-studio config DIR` does not write it, but checks it when it is there. The rule `req-unknown` reads it, the harness plan and the trace matrix take the title of each requirement from it, and the provenance lists it as an input. See [Requirement IDs](#requirement-ids).

- UTF-8 text. A byte order mark, as a spreadsheet writes it, is allowed.
- The first row is the heading: `id`, or `id` and `title` (any case). Another column is an error.
- The separator is the one of the heading row: a comma, a semicolon or a tab.
- One requirement for each row: its ID and, when the heading has `title`, its title (it may be empty). The ID follows the rules of `reqs`: not empty, no spaces at the ends, no comma, no line break. Each ID once.
- An empty row is left out.

An error names the file and the line, for example `config/requirements.csv, line 4: the requirement ID is in the file twice.`

In the Workbench, **Design > Requirements…** makes and changes the file: a table of the ID and the title, where you type in the empty last row to add a requirement, clear the ID to remove one, and paste the ID and title columns from a spreadsheet (Ctrl+V; a heading row `id`, `title` at the top is left out). Each change is saved at once, with the file before in `requirements.csv.bak`, and keeps the separator of the file. A change that the file cannot take (an ID twice, an ID with a comma) changes nothing and the window says why. A file that cannot be read is shown with its error and not written. Without a config folder, the first requirement makes `config/` in the folder of the harness.

This example is fictitious (EXAMPLE):

```text
id;title
REQ-HAR-001;Each harness has a label (EXAMPLE)
REQ-PWR-010;Redundant power lines on separate connectors (EXAMPLE)
REQ-EMC-020;HK bus twisted and shielded (EXAMPLE)
```

## JSON Schemas

`harness-design-studio schema` writes a JSON Schema (draft 2020-12) of the sidecar and of each config file, and a settings file for VS Code. The schemas come from the code that reads the files. An editor then marks an unknown key or a value of the wrong type while you type. See [harness-design-studio schema](CLI.md#harness-design-studio-schema).

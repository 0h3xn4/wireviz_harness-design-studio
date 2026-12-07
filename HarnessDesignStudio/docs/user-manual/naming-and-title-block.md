# Naming and title block

This page tells you how the tool makes the IDs of devices, connectors, interfaces, connections, harnesses and wires. It tells you where you see these IDs and what text a label shows. It then tells you how to change the IDs that the tool gives to harnesses, connectors and wires. Last, it tells you which fields the title block of a drawing shows.

**Examples** (practice projects): `harness-design-studio new practice --template released-harness` makes a harness released with an author (Designer 1), a checker (Checker 1) and an approver (Releaser 1), kept in its baseline 1.0.0; the title block shows the people of the version that you export, so the draft 1.1.0 shows its author until it is released. `--template build-data-and-as-built` has the label format `harness_device_connector` (`W001:OBC1:J01`) and a title block without the sheet number.

## Contents

- [Connector IDs and tags](#connector-ids-and-tags)
  - [How the IDs are made](#how-the-ids-are-made)
  - [The tags you can give](#the-tags-you-can-give)
  - [Where you see them](#where-you-see-them)
  - [What a label prints](#what-a-label-prints)
- [Before you start](#before-you-start)
- [1. Name patterns: `config/naming.json`](#1-name-patterns-confignamingjson)
- [2. Title block: `config/titleblock.json`](#2-title-block-configtitleblockjson)
- [Common mistakes](#common-mistakes)

## Connector IDs and tags

Each object of a design has an **ID**. The tool makes the ID, and an ID occurs only one time in a project. Some objects also have a **name** or a **label** that you write. These are the "tags". The files, the tables and the checks use the ID. The name and the label are for persons.

### How the IDs are made

| Example | What it is | How the tool makes the ID | Can you change it? |
| --- | --- | --- | --- |
| `PCDU1` | a device | the letters of its kind and the next free number, or the text that you type in the window *Add device* | Yes: **ID** in the Inspector (see the note below) |
| `PCDU1-J01` | a connector on a device (a *box connector*) | the device ID, `-J` and the next free number of that device, with two digits. Its short **name** is `J01`. | The name, yes (Devices tab). The ID, no. |
| `IF-002` | an interface: a connection of a type between two devices | `IF-` and the next free number, with three digits. An imported interface table can bring its own IDs. | No. Its **name** (`RS-422 OBC1 to RW1`), yes. |
| `L7` | a connection made pin by pin in the window *Link connectors* | `L` and the next free number | No. **Rename…** gives it a name. |
| `W001` | a harness | the pattern `harness` of `config/naming.json` | Yes, with the pattern ([below](#1-name-patterns-confignamingjson)) |
| `W001-P1` | a connector on a harness (a *cable connector*: the plug that mates with a box connector) | the pattern `cable_connector`: the harness ID, `-P` and a number in the harness | Yes, with the pattern |
| `W001-001` | a wire | the pattern `wire` | Yes, with the pattern |
| `W001-S1`, `W001-L1` | a shield, a routing segment | the patterns `shield` and `segment` | Yes, with the pattern |
| `1`, `A1` | a pin | the part or the pinout of the device | Yes, in the Devices tab ([define a device](define-a-device.md)) |

The numbers are the first free numbers. Thus an ID that you deleted can come back for a new object. When you generate again, the harnesses and wires that stay keep their IDs.

**When you rename a device, its connector IDs do not change.** If you rename `RW1` to `RW7`, its connectors stay `RW1-J01` and `RW1-J02`. They now belong to `RW7`. (This was checked with the rename step of the program on the practice project.) For the same reason, the old ID `RW1` is not free for a new device while these connectors exist.

### The tags you can give

| Tag | On | Where you set it | What it does |
| --- | --- | --- | --- |
| **Name** | a device, an interface, a connection, a device connector (`J01`) | the Inspector, **Rename…** of a connection, the Devices tab | The diagram and the tables show it. It does not change the ID. |
| **Label** | a wire, a cable connector, a harness, a device connector | the **Edit wire** tab, the card of the connector in the Devices tab ([edit a wire](edit-a-wire.md)) | The labels show it ([below](#what-a-label-prints)). |
| **Signal** | a pin | the Devices tab, a pinout import or a KiCad import | Fixed pins agree with signals by this name. A wire label shows it when the wire has no label. |
| **Function** | a pin | the Devices tab | Free text in the pinouts and in the build workbook. |
| **Kind** | a device | the Inspector | The picture of the device ([telling devices apart](telling-devices-apart.md)). |

### Where you see them

- **On the diagram:** each device card shows its ID in bold. In Guided mode, it also shows the name. In Expert mode, the connectors of a device are ports. Put the pointer on a port to see the connector name and its free pins. Select an interface line to see its ID and name in the Inspector.
- **In the tables** (`outputs/`, [export the outputs](export-the-outputs.md)):
  - the wire list gives the cable connectors and pins of each wire;
  - `pinouts.csv` gives each cable connector with the box connector that it mates with;
  - `mating_matrix.csv` puts each box connector next to its cable connector and harness;
  - `traceability.csv` gives the ends of each interface as `DEVICE/CONNECTOR`.

  These are the heading and one line of `system/mating_matrix.csv` and of `system/traceability.csv` for the practice project, after the two comment lines:

  ```
  Box connector,Unit,Part,Gender,Cable connector,Cable part,Cable gender,Harness
  OBC1-J01,OBC1,EX-MICROD-25-F,female,W001-P1,EX-MICROD-25-M,male,W001
  ```

  ```
  Interface,Name,Type,From,To,Harnesses,Wires,Routed
  IF-002,RS-422 OBC1 to RW1,rs422,OBC1/OBC1-J01,RW1/RW1-J02,W001,W001-001;W001-002;W001-003;W001-004,yes
  ```

- **On the drawings** (`export --drawings`): the harness drawing shows each cable connector with the box connector that it mates with. The title block shows the harness ID.
- **On the labels:** `labels.csv` and the **Labels** sheet of the build workbook.

### What a label prints

`harnesses/<ID>/labels.csv` has one row for each cable connector and two rows for each wire (one for each end). It also has one row for the harness when the harness has a label. This is the start of the file for the practice project after `generate` and `export`:

```
Label,Kind,Text,Quantity
W001-P1,connector,W001-P1 mates OBC1-J01,1
W001-P2,connector,W001-P2 mates RW1-J02,1
W001-001-A,wire,W001-001 TX+/RX+ to W001-P2.3,1
W001-001-B,wire,W001-001 TX+/RX+ to W001-P1.1,1
```

- **A cable connector** shows its label. If it has no label, it shows the label of the box connector that it plugs into. Then it shows `(W001-P1 mates OBC1-J01)`. With no label, the text is `W001-P1 mates OBC1-J01`.
- **A wire** shows, at each end:
  - its ID;
  - its label, or its signal if it has no label (here `TX+/RX+`);
  - `to` and the connector and pin at the **other** end;
  - the EMC class in brackets, when its interface type has one.
- **A harness** shows its label as it is. It has no row while it has no label.

This is the label format `standard`. The setting `model.label_format` selects `compact`, `descriptive`, `harness_device_connector` or `custom` (a template of your own) ([labels and colours](../models/labels-and-colours.md)). `harness-design-studio explain DIR W001-P1` shows how the tool made one label.

**Select the format in the app** (since 4.3.0):

1. Open **Settings > Project**.
2. Select the *Label format*. The list holds the five formats. It marks `harness_device_connector` as *(a new project's choice)*. The line below the list tells what the format shows.

A change is one undo step. The Labels table and the Labels sheet change at the next export. For `custom`, the page tells you to set the two templates on the command line: `harness-design-studio settings DIR --set model.label_wire_template=…` and `--set model.label_connector_template=…`.

On the command line, set the format with `settings`:

```
harness-design-studio settings DIR --set model.label_format=compact
```

**A project that you start with 4.1.0 or later** uses the format `harness_device_connector`. The label of a cable connector is the harness, the device and the name that the device gives its connector: `W001:OBC1:J01`. A loose end is `W001:W001-P2 open end`. A connector that plugs into nothing is `W001:W001-P3`. The wire labels are as above.

- This format does not show the label that you give a connector. To show both, select `custom` with the connector template `{name} {harness}:{device}:{mates_name}`.
- In the harness plan, the `CON_…` sheet then has *Connector Name* in row 4, and the header of a near block is `[W001:OBC1:J01]`.
- A project made before 4.1.0, or made from one of the other templates, keeps its format.
- A 4.0.x tool refuses a project in this format. Update the tool of all the team at the same time.

## Before you start

- The two settings are files in the `config/` folder of the project. They have the usual shape (`name`, `placeholder`, `values`; see [the shape of a config file](fill-in-engineering-values.md#the-shape-of-a-config-file)).
- Change them **before** you release a harness. The IDs of a released harness do not change.
- The layout of the title block is a placeholder. The decision D-15 of the owner (the company format) is open. The tool shows a general title block, and you select its fields. See [`OPEN_DECISIONS.md`](../OPEN_DECISIONS.md).
- Use one of these methods to change the settings:
  - In the editor, open **Settings > All settings** (since 5.2.0). The group `config/naming.json` has a row for each name pattern. The group `config/titleblock.json` has a row for the fields.
  - On the command line, use `harness-design-studio settings DIR --set` (examples in sections 1 and 2).

  The two methods check the value as the configuration check does. They refuse a name pattern that Generate cannot use.
- If you edit the files in a text editor, close the project in the app first, or click **Reload** in the app after the edit.
- These patterns make the **IDs**. To show a different text on the labels, give a *label* to a wire, a connector or the harness in the app (since 1.4.0). Give the label of a wire and of the harness in the **Edit wire** tab. Give the label of a box connector on its card in the **Devices** tab. The ID does not change, and `labels.csv` shows the label ([edit a wire](edit-a-wire.md)).

## 1. Name patterns: `config/naming.json`

The tool writes this file in a new project:

```
{
  "name": "naming",
  "placeholder": false,
  "values": {
    "box_connector": "{unit}-J{n:02d}",
    "cable_connector": "{harness}-P{n}",
    "harness": "W{n:03d}",
    "wire": "{harness}-{n:03d}"
  }
}
```

| Key | Used for | Default |
| --- | --- | --- |
| `harness` | a harness ID (`n` counts 1, 2, ...) | `W{n:03d}`, gives `W001` |
| `cable_connector` | the connectors on a harness | `{harness}-P{n}`, gives `W001-P1` |
| `wire` | a wire | `{harness}-{n:03d}`, gives `W001-001` |
| `shield` | a shield | `{harness}-S{n}` (not in the file; the tool uses the default) |
| `branch` | a branch point | `{harness}-B{n}` |
| `segment` | a routing segment | `{harness}-L{n}` |

To change `shield`, `branch` or `segment`, add the key to the file. The key `box_connector` is in the file, but the program does not read it. The connectors on a device always have names like `OBC1-J01`.

**Other settings in the same file.** These settings are not name patterns. No file has them until you set them.

- `signal_counterparts` (since 1.9.0): the words that pair a transmit pin with a receive pin. Set it with `harness-design-studio config DIR --counterparts`.
- `release_distinct_roles` (since 1.9.0): a release needs three different persons as author, checker and person who releases. Set it with `harness-design-studio config DIR --distinct-roles`. In the editor, the two settings above are in the group **Release rules** of **Settings > Project** (since 5.2.0). See [`CONFIG.md`](../CONFIG.md#namingjson).
- `review_checklist` (since 4.3.0): the list of points that a reviewer reads before a release. Set it with `harness-design-studio config DIR --review-checklist FILE`, or in **Settings > Project** ([release a harness](release-a-harness.md#optional-a-review-checklist-and-its-ticks)).
- `far_device_names` (since 4.4.0): a pin name or port name such as `TTC1_TX+` names the device at the other end. Generate then gives an interface the port with the name of its far device. The pairing of a connection reads the device name from the pin name. Set it with `harness-design-studio config DIR --far-device-names on` ([generate harnesses](generate-harnesses.md#ports-named-after-the-far-device-since-440)). In **Settings > Project**, it is the check box *Signal names name the far device*.
- `signal_map` (since 4.4.0): a table of the signal names of your team and the names of the interface types. `import-pinout` and `import-netlist` apply it. Set it with `harness-design-studio config DIR --signal-map FILE` ([import data](import-data.md#your-teams-signal-names-since-440)). In **Settings > Project**, it is the section *Signal map*.

**Example.** Set `"harness": "HN-{n:02d}"` and generate:

```
harness-design-studio settings wheel-link --set 'naming.harness="HN-{n:02d}"'
harness-design-studio generate wheel-link
```

The harnesses are now `HN-01` and `HN-02` (folders `outputs/harnesses/HN-01/` and so on), and their wires are `HN-01-001` and so on.

**A pattern that is not valid.** A pattern must give a different valid ID for each harness and each number. Since 5.2.0, `settings --set` checks a pattern when you set it. If Generate cannot use the pattern, the command gives the reason and changes nothing:

```
harness-design-studio settings wheel-link --set 'naming.harness="HN"'
```

```
error: naming.harness: Name of a harness: 'HN' gives the same ID for two numbers; put {n} in it, for example W{n:03d}.
Nothing was changed.
```

The tool does not refuse a pattern that is already in the file (written by hand, or by an older version). `harness-design-studio validate` gives the warning `naming_pattern` for it. Generate then uses the default and gives this warning:

```
warning: [naming] The naming template 'naming.harness' is not valid; the default was used.
```

A pattern applies only to the IDs that Generate makes after you set it. The harnesses that exist keep their IDs.

A valid ID starts with a letter and has only letters, digits and `_ - .`. Generate also uses the default, with the same warning, in these conditions:

- the pattern causes an error (for example `{x}`, which does not exist);
- the pattern gives a reserved name such as `COM1`;
- the pattern gives the same name two times;
- the pattern gives a name that is too long for the harness. The warning comes after the names are made.

## 2. Title block: `config/titleblock.json`

The tool writes all ten fields in a new project, in this sequence:

```
"fields": ["project", "harness_id", "title", "version", "date",
           "author", "checker", "approver", "sheet", "status"]
```

On the command line, set the full list. This example removes author, checker, approver and sheet:

```
harness-design-studio settings wheel-link --set 'titleblock.fields=["project", "harness_id", "title", "version", "date", "status"]'
```

- To hide a field, remove it from the list. You can also remove the sheet number. The output check then does not look for it.
- To change the sequence of the fields, change the sequence in the list.
- An empty list means the default fields.

**A list that is not valid.** These are configuration errors: a name that is not a field, a name two times, or a value that is not text. `settings --set` refuses it and changes nothing:

```
error: config/titleblock.json: fields names a field that does not exist ('sheet2'). The fields are: project, harness_id, title, version, date, author, checker, approver, sheet, status.
Nothing was changed.
```

If such a list is already in the file, `config`, `validate`, `check` and `drc` give the same text. `generate` stops with `error: [config_invalid] ...` and does not save. Until you correct the list, `export --drawings` shows the default fields: `project`, `harness_id`, `title`, `version`, `status` and `sheet`.

After a release, the title block fields are frozen with the rest of the configuration ([change a released harness](change-a-released-harness.md)).

With `["project", "harness_id", "version", "status", "sheet"]`, the title block of `HN-01` shows:

```
PROJECT         First steps: reaction wheel link
HARNESS ID      HN-01
VERSION         1.0.0
STATUS          draft
SHEET           1 / 1
```

These are the texts in the SVG of a test run: the label and the value. This page does not show the layout on the sheet.

The title block is part of the harness drawing. Only `export --drawings` writes the drawing ([export the outputs](export-the-outputs.md#5-the-pdf-drawings-optional)). Date, author, checker and approver come from the harness. They show "-" until the harness is reviewed and released ([release a harness](release-a-harness.md)). The build workbook has no title block. It shows the author, checker, approver and release date on its **Start here** sheet (`not set` until the release).

## Common mistakes

- **You rename after a release.** The IDs of a released harness do not change. Start from a project that is not released, or start a new project.
- **A pattern without `{n}`.** All harnesses get the same ID. `settings --set` refuses the pattern. In a file edited by hand, Generate uses the default and gives a warning.
- **You expect a company title block.** The format is open (D-15). You can only select the fields and their sequence.

More: [`CONFIG.md`](../CONFIG.md), [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [export the outputs](export-the-outputs.md), [release a harness](release-a-harness.md)

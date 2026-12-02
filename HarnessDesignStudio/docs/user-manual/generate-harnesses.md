# Generate harnesses

This page is for the person who makes the harnesses of a design. It tells you how to change your devices and links into harnesses (connectors, pins and wires), how to check the result, and how to read why the tool made each choice.

**Examples** (practice projects): `harness-design-studio new practice --template first-steps` makes a project to generate yourself (one harness per pair of connectors, `per_connector_pair`); `--template flatsat` is shipped generated (`per_zone_pair`); `--template branching-harness` is generated with `per_connector_group`, the start of a new project, so its two harnesses branch at W001-B1 and W002-B2 ([branching harnesses](branching-harnesses.md)).

## Contents

- [Before you start](#before-you-start)
- [1. Generate](#1-generate)
- [2. Check the result on its own](#2-check-the-result-on-its-own)
- [3. Read why a wire is the way it is](#3-read-why-a-wire-is-the-way-it-is)
- [How links become harnesses](#how-links-become-harnesses)
- [How auto-linking and the checks work](#how-auto-linking-and-the-checks-work)
- [Keep a choice of your own](#keep-a-choice-of-your-own)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a project with devices and links, for example from `harness-design-studio new wheel-link --template first-steps` ([draw the design](draw-the-design.md)).
- A **harness** is a bundle of wires with connectors. You do not draw it: the tool makes it from your design, and can make it again at any time. To make a harness with no interface, see [build a harness by hand](build-a-harness-by-hand.md).
- The wire gauges stay *pending* until the engineering values exist. This is normal ([fill in the engineering values](fill-in-engineering-values.md)).

## 1. Generate

**In the app** (GUI, not run)

1. Press **Generate** in the top bar (**Design > Generate harnesses**, Ctrl+G). On the Next step page the button is **Generate the harnesses**.
2. Read the **preview** of what Generate adds, changes and removes. Nothing changes until you press **Apply**. **Cancel** keeps the project as it was.
3. The **Harness** tab (the **Drawings** area) opens on the result. One **Undo** (Ctrl+Z) takes back the full generation.

Generate always makes all harnesses. The **Generate** step in the top bar shows *not generated yet*, *the harness plans match the design* or *the design changed after the last generation*. In the last case the status chip shows *Plans out of date*, and a banner offers **Generate**.

| The app says | Why |
| --- | --- |
| "There is nothing to generate yet. Add devices and connect them with interfaces first." | The project has no interface. |
| "Harnesses are already up to date. Nothing to change." | The harnesses agree with the design. |
| "Some harnesses could not be generated (N problem(s)). Fix the connectors or interfaces named in the list, then generate again." | Generate found errors, for example an interface with no free pins. The preview lists them. |
| "The project changed while the plan was being made, so nothing was applied. Press Generate again." | You edited the project during the generation. |

**On the command line**

```
harness-design-studio generate wheel-link
```

```
2 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

Generate made two harnesses: `W001` carries the RS-422 link (four wires) and `W002` carries power (two wires). The project is saved. If the result has errors, nothing is saved.

Run the same command again:

```
harness-design-studio generate wheel-link
```

```
0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

Generate keeps the IDs and does not touch a released harness. The same design gives the same bytes, so a Git diff shows only real changes.

**Bad input is reported, not used.** Generate checks `config/*.json` first. An impossible value is an error, and Generate uses no value in its place, so the gauge stays *pending*. Examples: a derating factor above 1, an ampacity table where a thinner wire carries more, a gauge outside AWG 0 to 40, a number written as text.

```
error: [config_invalid] config/generation.json: default_gauge_awg must be a whole number from 0 to 40.
0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
Not saved: fix the errors above first.
```

The exit code is then 1. Other findings of Generate:

| Finding | What happened |
| --- | --- |
| `warning: [naming] ...` | A naming pattern failed, gave a reserved name such as `COM1`, or repeated a name. Generate uses the default ([naming and title block](naming-and-title-block.md)). |
| `interface_skipped` | An interface has its two ends on one connector, has fewer than two ends, or its type repeats a signal name. Generate does not wire it. |
| `locked_data_lost` | A locked wire or a segment length cannot go into the new plan, for example `locked_data_lost: W002: W002-001 cannot be carried over and will be lost.` Read it before you apply. |

## 2. Check the result on its own

The tool checks its result with a second program path that shares no code with the generator.

- **In the app**, the header of the **Harness** tab shows a chip: *Self-check passed*, *Self-check passed; n design checks failed* or *Self-check found n problem(s)*. Hold the pointer on the chip to see the time it took. (The **Check** step in the top bar runs the design rules: [read and fix problems](read-and-fix-problems.md).)
- **On the command line:**

```
harness-design-studio verify wheel-link
```

```
2 interfaces and 6 wires checked: 0 error(s)
```

Exit code 0: no errors. 1: the project has errors. 2: a usage error, or a folder that cannot be read.

## 3. Read why a wire is the way it is

Open the **Harness** tab (Ctrl+2; **Drawings** on the rail) and select a harness, for example `W002`, in the list at the top left.

| Part of the tab | What it shows |
| --- | --- |
| **Connectors and pins** | each pin with its signal and wire. A **Pending** chip: gauge or length not known. An **Auto-filled** chip: the tool chose it, and nobody reviewed it. **Show spare pins** shows the spare pins. |
| **Wires** | each wire with its signal, ends, **Gauge**, **Length**, **Colour** and **Locked** |
| **Why** | the rule behind the selected wire, connector or pin. **Show in Why panel** shows the same in the **Why** tab of the right panel. |
| **Drawing** | a preview of the drawing sheet. The wheel zooms, a drag pans, **Previous sheet** and **Next sheet** change the sheet. A wire that you point at in the drawing or the table is marked in the other. |

**Show the calculation** (in the **Why** tab of a wire or a harness) shows how a number was made: the equation, each input with its unit and source, the steps and the limit. For a wire: its length, the current its gauge can carry, its voltage drop and its mass. For a harness: its mass. A last line, for example *Model page: docs/models/wire-sizing.md*, names the page that describes the model.

The tabs **Edit wire**, **Connectors** and **Accessories** change the harness: [edit a wire](edit-a-wire.md), [build a harness by hand](build-a-harness-by-hand.md), [enter the build data](enter-the-build-data.md).

**On the command line**

- `harness-design-studio explain DIR WIRE` shows the same text for a wire: the segments of its path, the gauges tried and the first that passes, the current after derating, the voltage drop and the mass. It also takes a harness, a part (why the bill of materials has its quantity), a connector, a pin, or `INTERFACE.CONNECTOR` (the limit of the contacts). Add `--json` for data; the key `model_page` names the model page.
- `harness-design-studio explain DIR --all --out FOLDER` writes each derivation of the project to `derivations.json` and `derivations.csv` ([every derivation as files](../models/README.md#every-derivation-as-files)).
- The models: [wire length](../models/wire-length.md), [wire sizing](../models/wire-sizing.md), [mass](../models/mass.md), [bill of materials](../models/bom.md), [contact current](../models/contact-current.md).

The project keeps the reasons of the **Why** pane in `generated/generation.json`, under `provenance`.

## How links become harnesses

The setting is `mode` in `config/segmentation.json`. A new project (`new FOLDER`, or **File > New project** with the empty project) starts with `per_connector_group`:

```
{
  "name": "segmentation",
  "placeholder": true,
  "values": {
    "mode": "per_connector_group"
  }
}
```

| `mode` | One harness for each ... |
| --- | --- |
| `per_connector_group` | group of device connectors joined by links: one harness that branches, with one plug on each device connector ([branching harnesses](branching-harnesses.md)) |
| `per_connector_pair` | pair of device connectors. This is the mode of a project made before 2.4.0, and of a file with no mode. |
| `per_unit_pair` | pair of devices |
| `per_zone_pair` | pair of zones (links between the same two lanes) |

- A project keeps the mode that it has. The examples `first-steps`, `minimal-satellite` and `small-satellite` use `per_connector_pair`; `flatsat` uses `per_zone_pair`.
- When no device connector has links to different connectors, `per_connector_pair` and `per_connector_group` give the same harnesses.
- In `per_connector_pair`, when a device connector has the plugs of several harnesses, the editor offers **Make one harness that branches** after **Generate** ([branching harnesses](branching-harnesses.md#1-let-generate-make-the-harness)).

**Example.** `minimal-satellite` (11 links, `per_connector_pair`) gives 11 harnesses. Change `mode` to `per_unit_pair` and generate again. The report is `1 added, 9 changed, 0 unchanged, 2 removed`: ten harnesses replace eleven. Harnesses that keep a pair of devices keep their IDs, the new one gets the next free ID (`W012`), and the files of the old ones stay in `physical/harnesses/` with the ending `.json.bak`.

In each mode:

- Nominal and redundant chains do not share a harness. Pyro lines (firing circuits) do not share a harness with other lines.
- This setting is a placeholder until the owner decides it (decision D-10 in [`DECISIONS.md`](../DECISIONS.md)). The file keeps `"placeholder": true`.
- Generate does not make an interface between more than two devices (a bus, D-116). It skips it with the note "multi-drop interfaces (more than two devices) are not generated yet".
- The setting is under `values`. A key at the top level is refused ([the shape of a config file](fill-in-engineering-values.md#the-shape-of-a-config-file)).

## How auto-linking and the checks work

This section follows one design from the devices to a checked harness. For each step it tells what the tool does and what you decide. Three words:

- an **interface** (`IF-002`) is a connection of a type, for example RS-422, between two devices;
- a **connection** (`L7`) joins two connectors pin by pin;
- a **harness** (`W001`) is the cable that the tool makes.

The IDs: [connector IDs and tags](naming-and-title-block.md#connector-ids-and-tags).

| Step | What the tool does | What you decide |
| --- | --- | --- |
| 1. Devices | Gives each device an ID, and each connector an ID from the device ID (`PCDU1`, `PCDU1-J01`). A KiCad import puts the signal names on the pins and makes them *fixed*. | The devices, their connectors and parts, their pinouts ([define a device](define-a-device.md), [import KiCad pinouts](import-kicad-pinouts.md)). |
| 2. Interfaces | Chooses at each device the first free connector that carries the type (if none is free, a connector with a free port of the type), and marks it *auto-filled*. | The type and the two devices. You confirm the connectors, or choose others in Expert mode. |
| 2a. Connections | In the window *Link connectors*, proposes pairs of pins from the signal names, not from the pin numbers. | You read and change the pairs, and press **Apply**. **Create harness** makes a harness from the connection. |
| 3. Generate | Puts the interfaces into harnesses (the setting `mode`, [above](#how-links-become-harnesses)) and makes the cable connectors, pins and wires. | You press **Generate**, read the preview and press **Apply**. |
| 4. Pins | Gives a fixed pin the signal of its name. Gives a port to each interface when the names name ports. The pin allocator gives free pins: power first, then the other signals. | You can lock a pin, fix a pinout, or change the order and the gaps in the settings. |
| 5. Checks | Runs the quick checks on each edit, the design rules after you stop editing, and the self-check on the harnesses. | You fix a finding, waive a warning with a reason, or enter the missing values. The tool does not waive or approve. |

### 1 and 2: devices, interfaces and auto-filled connectors

A new device gets an ID from its kind (`PCDU1`, `OBC1`) and connectors named `<device>-J01`, `<device>-J02` and so on. When you connect two devices with an interface type, the tool reads the connectors of each device in ID order. It takes the first free one that carries the type. It writes `"auto": true` on that end of the interface, the diagram marks it *auto-filled*, and the design rules list it until a person confirms it:

```
harness-design-studio drc wheel-link
```

```
- **IF-001 uses connectors the tool chose for you** (`unconfirmed.IF-001`)  
- **IF-002 uses connectors the tool chose for you** (`unconfirmed.IF-002`)  
```

- To confirm, press **Confirm auto-filled connectors** in the Inspector of the link, or the fix button of the card ([read and fix problems](read-and-fix-problems.md#2-in-the-app)).
- `harness-design-studio explain wheel-link RW1-J02` tells why the tool took a connector: *Connectors of RW1 that carry rs422: in ID order: RW1-J02; the tool takes the first one that is free*.
- The setting `model.connector_choice` changes the order ([pin allocation](../models/pin-allocation.md#the-choice-of-a-connector)).

**Several interfaces on one connector** (decisions D-233 and D-237 in [`DECISIONS.md`](../DECISIONS.md)). A device connector can carry several interfaces while it has room. The tool calculates the room with the pin assignment of Generate, so the two always agree.

- **Expert mode.** You can connect another interface to a connector that already carries some. A full connector is refused with the reason, for example *RW1-J02 cannot take another RS-422: too few free pins for TX+, TX- (1 free, 2 needed)*.
- **Guided mode.** The tool first takes a free connector. Only if no connector is free, it takes a connector with a fixed pinout that has a free complete port of the type (pins named `RS422_2_TX+` ...). It does not share a connector whose pins the device keeps free.
- **Notes.** If the other interfaces of the connector go to another far connector, the editor tells you what Generate does: a second harness with its own plug and the warning `box_connector_shared`, or, in `per_connector_group`, a branch of the harness on that connector. If a released harness plugs into the connector, the new interface is wired only after a new version of that harness ([change a released harness](change-a-released-harness.md)).

On screen:

- **The diagram** (Expert mode). A connector in use that has room shows like a free one. A full one stays grey; click it to see why.
- **The Inspector of an interface.** The list of an end shows the shared connectors with room. A full connector shows as *J1: Full*, with the reason in its tooltip. On a fixed pinout with named ports, each end has a line such as *Port RS422_2 (pins 5-8), chosen by Generate* (*locked* when a person chose it; *Generate will choose it* before Generate). **Choose port…** lists the complete ports of the connector. Your choice locks the pins of the port to the interface in one undo step, and the next Generate keeps it.
- **The Inspector of a device** (Expert mode) has one **Confirm** for each interface that the tool chose a connector for, for example *Confirm IF-012*.

### 2a: connections made pin by pin

A connection needs no interface type. In the window *Link connectors* the tool proposes pairs from the signal names: equal names (`PWR` with `PWR`) and the two ends of one line (`TX+` with `RX+`, words set in `naming.signal_counterparts`). It pairs by position only when you press **Pair by pin number**. Nothing is saved until you press **Apply**. **Create harness** makes the harness. **Design > Check my connections** reviews the pairs and changes nothing ([connect two connectors](connect-two-connectors.md)).

### 3: from interfaces to harnesses

**Generate** reads each interface and puts it into a harness (the setting `segmentation.mode`). For each device connector it makes a cable connector of the mating part. For each signal it makes a wire between the two cable connectors. It does not change a harness made by hand, a released harness or a locked wire ([keep a choice of your own](#keep-a-choice-of-your-own)).

### 4: pins, fixed by name or given by the allocator

On each device connector the tool decides which pin carries which signal:

- **A fixed pin** (from KiCad, or a pin that you made *fixed*) gets the signal of its name. The signal `RX+` goes to the free pin named `RX+`. If no such pin is free, Generate stops with an error for that interface ([what "fixed" means](import-kicad-pinouts.md#what-fixed-means)).
- **A free pin** comes from the **pin allocator**. Power and ground come first, as one block, then the other interfaces in ID order. Each group (a pair, a power block, a single signal) takes the first free pins. A locked pin stays. An earlier choice stays while it is valid ([pin allocation](../models/pin-allocation.md)).

`explain` tells which of the two applied to a pin. After the KiCad import of [import KiCad pinouts](import-kicad-pinouts.md) and a new `generate`:

```
harness-design-studio explain wheel-link RW1-J02.3
```

```
Pin 3 of RW1-J02. Pin allocation: RX+ of IF-002 on pin 3
...
    Pin is locked = no   [pin 3: Locked (a locked pin is never moved)]
    Pinout is fixed by the device design = yes   [pin 3: Fixed (a fixed pinout gives the signal the free pin of its name)]
...
```

Without the import, the line says `Pinout is fixed by the device design = no`: the allocator chose the pin. The **Why** tab of a pin shows the same text.

**A connector with several ports.** On a fixed pinout whose pin names name ports (`RS422_1_TX+`, `RS422_2_TX+` ...), each interface gets all the pins of one port. Generate does not mix the pins of two ports. The order:

1. a port that you chose with **Choose port…**;
2. the port that the interface had at the last Generate;
3. the pins of the signal names without a port;
4. the first free complete port in name order (`RS422_2` before `RS422_10`).

If the pins have the same signal names more than one time (`TX+` three times) and several interfaces need them, the tool cannot find the ports. Each signal takes the first free pin of its name, interfaces in ID order, and Generate gives the warning `pin_port_unknown`. Name the ports, or lock the pins of each port. The full rule: [pin allocation](../models/pin-allocation.md#ports-on-a-fixed-pinout).

### Worked example: three RS-422 links on one connector (since 2.1.0)

An on-board computer OBC1 has three RS-422 links to three star trackers, all on its one connector J1. The pinout of J1 names a port for each link.

1. **Make an empty project:**

   ```
   harness-design-studio new obc-demo --template blank
   ```

2. **Import the pinout of OBC1** with a *Port* column (or with names such as `RS422_2_TX+`):

   ```
   Connector,Pin,Port,Signal,Mode
   J1,1,RS422_1,TX+,fixed
   J1,2,RS422_1,TX-,fixed
   …
   J1,12,RS422_3,RX-,fixed
   ```

   Save it as `obc1.csv` (the twelve rows are in [define a device](define-a-device.md#a-connector-with-several-ports-since-210)), then:

   ```
   harness-design-studio import-pinout obc-demo obc1.csv --device OBC1 --new-device "On-board computer" --default-part EX-MICROD-25-F
   ```

   ```
   …
   OBC1-J01: OK added (12 pin(s))
   OBC1-J01: Ethernet or RS-422 ports: RS422_1 (pins 1-4), RS422_2 (5-8), RS422_3 (9-12)
   Imported 1 connector(s), 12 pin(s).
   …
   ```

3. **Import the star trackers** STR1, STR2 and STR3. Use a file `str.csv` with the columns *Pin*, *Signal* and *Mode* and the four fixed pins `TX+`, `TX-`, `RX+` and `RX-`:

   ```
   harness-design-studio import-pinout obc-demo str.csv --device STR1 --new-device "Star tracker 1" --default-part EX-MICROD-9-F
   ```

   Do the same for STR2 and STR3. `EX-MICROD-9-F` is a part of the blank template.

4. **Connect OBC1 to each star tracker in the editor.** The command line has no command to add an interface. Open `obc-demo`. In Guided mode, connect OBC1 to STR1, STR2 and STR3 with the type RS-422 (**Ctrl+I**). Save. The first link takes J1, the only connector of OBC1. The second and third take J1 again, because it has a free complete port. The Inspector shows for the end of IF-002 at OBC1: *Port RS422_2 (pins 5-8), Generate will choose it*.

5. **Generate** (in the editor, or `harness-design-studio generate obc-demo`). IF-001 gets the port RS422_1 (pins 1-4), IF-002 RS422_2 and IF-003 RS422_3: ports in name order, interfaces in ID order. A new project uses `per_connector_group`, so Generate makes one harness W001, *OBC1-J01 to STR1-J01 + STR2-J01 + STR3-J01*. It has one plug on J1, one on each star tracker, and the branch point *Branch Y*:

   ```
   1 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   3 interfaces and 12 wires checked: 0 error(s)
   ```

   In `per_connector_pair` (a project made before 2.4.0, or after `harness-design-studio settings obc-demo --set segmentation.mode=per_connector_pair`), each link gets its own harness with its own plug on J1. A real connector takes one plug, so Generate gives a warning:

   ```
   warning: [box_connector_shared] OBC1-J01 has more than one cable plug on it: W001-P1 (W001), W002-P1 (W002), W003-P1 (W003). A connector takes one plug. For one harness with one plug on it, put the far devices in one zone and set segmentation.mode to per_zone_pair, use different connectors, or set segmentation.mode to per_connector_group for one harness that branches.
   3 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   3 interfaces and 12 wires checked: 0 error(s)
   ```

   The design rules give the same as `model-inconsistent` (*The device connector OBC1-J01 has 3 cable plugs on it*). To get one plug, do one of these ([how the groups are joined](../models/segmentation.md#one-harness-that-branches)):
   - Set `segmentation.mode` to `per_connector_group` and generate. W002 and W003 go into W001, and the warning goes away.
   - Set `segmentation.mode` to `per_zone_pair` and put the three star trackers in one zone. Generate makes one harness with one plug on J1 and one on each star tracker.

6. **Check.** `harness-design-studio verify obc-demo` says `3 interfaces and 12 wires checked: 0 error(s)`. After `harness-design-studio export obc-demo`, `obc-demo/outputs/system/box_pinouts.csv` lists each pin with its port name and its interface: `OBC1-J01,box,,EX-MICROD-25-F,5,RS422_2_TX+,IF-002,W001-005,no`.
   - `harness-design-studio explain obc-demo OBC1-J01.5` names the port: *Port of the pin: RS422_2_TX+ is the TX+ of port RS422_2 of OBC1-J01; …*.
   - `harness-design-studio explain obc-demo OBC1-J01` gives the choice of the connector for the three links: *Connectors of OBC1 that carry rs422, for IF-001, IF-002, IF-003: in ID order: OBC1-J01; the tool takes the first one that is free, else the first with a free complete port of the type*.
   - A second Generate changes nothing.

7. **Choose a port yourself**, for example IF-003 on RS422_1.
   1. If Generate has run, the port is held by IF-001 (*Pin 1 carries IF-001; unassign it first.*). In the **Devices** tab, select pins 1 to 4 of OBC1-J01 and press **Unassign from interface**. On a fixed pinout this keeps the pin names, so the port stays complete.
   2. In the Inspector of IF-003, press **Choose port…** on the end at OBC1 and select *RS422_1 (pins 1-4)*. Its pins become *Locked* to IF-003 in one undo step. The pins that Generate gave IF-003 before become free.
   3. Generate. IF-003 stays on RS422_1. IF-001 and IF-002 get the free ports in name order. **Assign…** with its **Port** list in the **Devices** tab does the same.

8. **When J1 is full**, a fourth link cannot use it. In Expert mode the connection is refused: *OBC1-J01 cannot take another RS-422: its RS-422 ports RS422_1, RS422_2, RS422_3 are used by IF-001, IF-002, IF-003.* The Inspector shows *J1: Full*. In Guided mode the message is *OBC1 has no free RS-422 connector. Use a device template that has one …*. Add a connector, or add a port to the pinout.

### Ports named after the far device (since 4.4.0)

Some teams name a port after the device at its other end. For example, connector J1 of OBC1 has the pins `TTC1_TX+`, `TTC1_TX-`, `TTC1_RX+`, `TTC1_RX-` (pins 1 to 4) for the transceiver TTC1, and `TTC2_TX+` … `TTC2_RX-` (pins 5 to 8) for TTC2. The import reads two ports:

```
OBC1-J01: Ethernet or RS-422 ports: TTC1 (pins 1-4), TTC2 (5-8)
```

Ports go in name order and interfaces in ID order. If the link to TTC2 is IF-001 and the link to TTC1 is IF-002, Generate gives IF-001 the port TTC1. `generate`, `verify` and `drc` find no problem. Only the wire list and `system/box_pinouts.csv` show `TTC1_TX+` on IF-001.

**Tell the tool that your port names name devices.** In the editor, tick **Signal names name the far device** in **Settings > Project** (one undo step). On the command line:

```
harness-design-studio config DIR --far-device-names on
```

In a generated project, the output starts with:

```
Generate reads this setting, so the harness plans are now out of date. Run `harness-design-studio generate` again, then export again.
Signal names name the far device: on (config/naming.json, far_device_names).
```

The setting writes `"far_device_names": true` in `config/naming.json`. `--far-device-names off`, or the box cleared, removes the key ([`CONFIG.md`](../CONFIG.md#signal-names-name-the-far-device-since-440)).

**What it changes.** A name names a device when it starts with the device ID and `_`, `.` or `-` (`TTC2_TX+`), or ends with one of them and the ID (`TX+.TTC2`). A port named `TTC2` names it too. The ID must agree exactly, with case. The longest ID wins (`OBC1-R_TX` names `OBC1-R`, not `OBC1`).

- **Generate** gives an interface the port named after the device at its other end first, and never a port named after another device. In the example, IF-001 gets pins 5 to 8 and IF-002 pins 1 to 4. If an interface finds only ports of other devices, Generate stops with an error that names them, for example *IF-003: OBC1-J01 has a fixed pinout and no free pin named TX+, TX-, RX+, RX-, and no free complete RS-422 port for unit TTC3 (port TTC1 is named after unit TTC1; port TTC2 is named after unit TTC2).* Any interface can take a port whose name names no device (`RS422_2`).
- **The verifier** reports a port named after another device. In a project generated before you turned the setting on, `verify` says, until you generate again:

  ```
  error: [port_far_device] Interface IF-001 goes to unit TTC2 but uses port TTC1 of OBC1-J01, which is named after unit TTC1 (naming.far_device_names). Regenerate, or choose the port of TTC2.
  ```

  The design rules list it as `verify-mismatch`, so it stops a release. If a person locked the pins with **Choose port…**, or the harness is released, it is a warning that ends with *It is kept because a person locked the pins.* or *It is kept because harness W001 is released; a new version takes the port of TTC2.*
- **`explain DIR OBC1-J01.5`** says *Port of the pin: TTC2_TX+ is the TX+ of port TTC2 of OBC1-J01; the port named after TTC2, the device at the other end of IF-001, comes first (naming.far_device_names), then ports in name order, interfaces in ID order*.
- **The editor.** **Choose port…** lists the ports of the far device first (*TTC2 (pins 5-8), named after TTC2 at the other end*) and marks a port named after another device (*TTC1 (pins 1-4), named after TTC1*). You can still choose it. Guided mode does not use a connector whose free ports are all named after other devices.
- **Connections** read the names too: [connect two connectors](connect-two-connectors.md#pins-named-after-a-device-since-440).

If you turn the setting off, the ports stay where they are. The model: [`docs/models/pin-allocation.md`](../models/pin-allocation.md#ports-named-after-the-far-device).

**Swap two ports by hand**, with or without the setting:

1. In the **Devices** tab, select pins 5 to 8 of OBC1-J01 and press **Unassign from interface** (the pins keep their names).
2. In the Inspector of IF-001, press **Choose port…** and select *TTC2*.
3. Generate. IF-002 takes the other port. The report says `4 locked pin(s) kept`.

### 5: when the checks run

| Check | When it runs | Where you see it |
| --- | --- | --- |
| **Quick checks** (a link with no connector, a device with no link, auto-filled connectors, a link across the chains) | on each edit | the **Problems** tab and the marks on the diagram |
| **Design rules** (all 43, [`RULES.md`](../RULES.md)) | 1.2 seconds after you stop editing, and when a project opens. They run in a separate process, so the editor does not wait. A run that does not end in three minutes is stopped and run again in the editor. **Check** (F5) runs them now. | the status line (*Design rules: checking…*, then the counts), the **Checks** tab, the **Problems** panel ([read and fix problems](read-and-fix-problems.md)) |
| **Self-check** (a second program path) | in the background when the **Harness** tab is open and the design changed, and after an export; at the end of each `generate` | the chip in the header of the **Harness** tab |
| **Output check** | before `export` writes a file | if it fails, nothing is written, and the reason shows ([export the outputs](export-the-outputs.md#1-export)) |

On the command line you choose the check:

| Command | What it checks | Exit code 1 when |
| --- | --- | --- |
| `harness-design-studio validate DIR` | errors and inconsistencies in the files of the folder; no design rules | an error is found |
| `harness-design-studio check DIR` | the same as `validate`, and what a Git merge can leave ([use Git and CI](use-git-and-ci.md)) | an error is found |
| `harness-design-studio drc DIR` | the 43 design rules, with the report | an error is not waived |
| `harness-design-studio verify DIR` | the self-check of the harnesses; `--outputs` also checks the written files | an error is found |

With the practice project after `generate`:

```
harness-design-studio check wheel-link
```

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 0 warning(s).
```

```
harness-design-studio drc wheel-link
```

```
# Design rule check: First steps: reaction wheel link

Model hash: `<hash>`. Rules run: 43.
Open: 0 error(s), 10 warning(s), 8 note(s). Waived: 0.
```

**What the checks do not decide.** A rule that needs a value that nobody entered says *not checked*, never *passed*. A report with no findings means that the tool found nothing that it can check. It does not mean that the harness is correct. The persons who build and fly it check it ([using HDS in your organisation](use-hds-in-your-organisation.md#what-you-must-verify)).

## Keep a choice of your own

Generate can change a wire or a pin that you edited. To keep a value, lock it.

| What | How | Generate then |
| --- | --- | --- |
| a wire | select it in the **Drawings** area and set its gauge, type, colour or length in the **Edit wire** tab ([edit a wire](edit-a-wire.md)) | keeps those values. **Reset to generated** gives the wire back. |
| many wires | **Edit all wires…**: all wires of the harness, the selected ones, or those of one signal ([edit a wire](edit-a-wire.md#10-edit-all-wires)) | keeps them, as for one wire |
| a connector of a generated harness | in the **Connectors** tab, change its part, gender or keying, or the signal, role, function, termination or contact size of a pin. Its entry in `physical/harnesses/<ID>.json` gets `"locked": true` ([build a harness by hand](build-a-harness-by-hand.md#change-a-connector-and-its-pins)) | keeps those values. The name, the pins and the contact of each pin still follow the device. **Give back to Generate** gives it back. |
| a group of wires | **Change group…**: its kind, wires and shield ends ([edit a wire](edit-a-wire.md#9-change-a-group)) | keeps the group |
| where a shield end lands | the pin of a pigtail and the backshell, with **Change group…**, also on a group that Generate made | keeps it while the wires and ends of the group stay the same. Generate does not fill it. |
| a pin | the *Mode* column of the **Devices** tab: *locked* keeps the pin where it is; *fixed* also fixes its signal | counts them: "0 locked pin(s) kept" |
| in the file | `"locked": true` on a wire or a pin in `physical/harnesses/<ID>.json` | the same as in the app |

- Generate always keeps a label, a note and the strip lengths of a wire (they do not lock it), a wire that you drew, and the groups that you made.
- Generate keeps the accessories of a harness while the connector or wire that they are on stays. It copies the contact of each pin from the device pin to the cable connector ([enter the build data](enter-the-build-data.md)).
- If Generate cannot keep something (for example, its interface is gone), it gives the finding `locked_data_lost`.
- In `per_unit_pair` mode, a device that you rename keeps its harness IDs, locked wires and lengths if its interfaces stay the same.
- Edit a file only while the project is not open in the app. If it is open, the app shows "Project changed on disk" and offers to reload.

## Common mistakes

| Problem | Cause and fix |
| --- | --- |
| "there are no harnesses to export; run `harness-design-studio generate` first, or `harness-design-studio export --generate`." | You did not generate. Generate first, or use `export --generate`. "nothing to export: the project has no interfaces or connections yet" means that generate cannot help: add interfaces first. A project with connections made with **Link connectors…** exports the connection list without a harness. |
| A blank project generates nothing | The project has no devices and links. The command line can bring devices from a file (`import-pinout --new-device`, `import-devices`, `import-subsystem`), but it cannot add an interface. Draw the links in the app ([draw the design](draw-the-design.md)), or start from an example. |
| The gauge is *pending* | A value is missing. Run `harness-design-studio config DIR` ([fill in the engineering values](fill-in-engineering-values.md)). A power link also needs its **Max current (A)**. |
| "The model changed after the harness plans were generated." | You changed the design after you generated. Generate again. |

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [read and fix problems](read-and-fix-problems.md), [fill in the engineering values](fill-in-engineering-values.md), [export the outputs](export-the-outputs.md)

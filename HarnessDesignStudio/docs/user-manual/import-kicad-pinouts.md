# Import KiCad pinouts

This page tells you how to read the connector pinout of a device from a KiCad netlist. A pinout tells which signal is on which pin. When you import it, you do not type it again.

**Examples** (practice projects): `harness-design-studio new practice --template imports-from-files` makes a finished example: the fixed pins of RW1, read from `wheel-connectors.net` with the options of this page, and the record of the import; `--template names-and-ports` has the signal map of the project from `signal-map.csv`, which read the names of the team inside a port (`TTC1_TXP` became `TTC1_TX+`).

## Contents

- [Before you start](#before-you-start)
- [1. Get the practice files](#1-get-the-practice-files)
- [2. Try it without changing anything](#2-try-it-without-changing-anything)
- [3. Read the rows, then apply](#3-read-the-rows-then-apply)
- [What "fixed" means](#what-fixed-means)
- [Common mistakes](#common-mistakes)

## Before you start

- **KiCad** is a program to draw electronics. Here, you use it only for the electronics inside each device. KiCad knows which signal is on which pin of the connectors of the device ([glossary: pinout](../GLOSSARY.md)).
- You need a **netlist** from KiCad, in one of two forms:
  - the S-expression `.net` file that the schematic editor writes by default. In the schematic editor of KiCad, use the netlist export. The menu name changes with the KiCad version, and this page does not give it.
  - the XML file: `kicad-cli sch export netlist --format kicadxml -o unit.net.xml unit.kicad_sch`. The input file is the last item.
- The tool does **not** accept a `.kicad_sch` schematic file. It reads the connections that KiCad calculated, not the drawing.
- You do not need KiCad for this page. The templates contain a small netlist for practice. The KiCad commands above were not run for this page. The netlist import was checked with the template file.
- The device must be in your project, with the connectors that you import into.

## 1. Get the practice files

```
harness-design-studio new wheel-link --template first-steps
harness-design-studio templates my-templates
```

- `my-templates/wheel-connectors.net` is a small netlist for the two connectors of the wheel `RW1`: `RW1-J01` for power and `RW1-J02` for the RS-422 link.
- `my-templates/signal-map.csv` changes KiCad net names to signal names.

## 2. Try it without changing anything

Add `--dry-run` to see the result before the import changes the project:

```
harness-design-studio import-netlist wheel-link my-templates/wheel-connectors.net --device RW1 --prefix J --connector J1=RW1-J01 --connector J2=RW1-J02 --dry-run
```

```
Read 2 connector(s) of KiCad netlist from wheel-connectors.net (sha256 64fa05ae778c).
warning: the component field 'value' is not read; its values are not imported.
note: KiCad design source: wheel.kicad_sch
J1: OK updated RW1-J01 (2 signal pin(s))
J2: OK updated RW1-J02 (4 signal pin(s))
Dry run: nothing was changed.
```

The options:

- `--device RW1` is the device that the connectors belong to.
- `--prefix J` tells that a KiCad part is a connector when its reference starts with `J` (`J` is the default). To give the connectors one by one, use `--ref J1 --ref J2`.
- `--connector J1=RW1-J01` tells which connector of the device a KiCad reference becomes. A field `HarnessConnector` on the KiCad symbol does the same. The practice netlist has this field, so `--connector` is optional there.
- `--part J1=PART-ID` selects the library part of a new connector. A KiCad field `HarnessPart` does the same.
- `--signal-map` changes KiCad net names to the signal names of the interface type. Give pairs (`--signal-map CAN_H=CANH --signal-map CAN_L=CANL`) or a file of pairs (`--signal-map my-templates/signal-map.csv`). The import lists the names that agree with no signal. It does not guess them.
- `--pin-function` uses the pin names of the symbol (for example `CAN_H`) as the signals, in place of the net names.
- `--pin-direction` also sets the direction of a pin that has no direction, from the KiCad pin type:
  - `input` becomes `in`, `output` becomes `out`, `bidirectional` becomes `bidir`;
  - the other types (`passive`, `power_in`, `open_collector` ...) do not tell which way a signal goes, so they set nothing;
  - a direction that is already set does not change.

  Without this option, the import sets no direction. The review of connections reads the direction of a pin. The design rule *Directions of drawn wires* (`wire-direction`, since 4.2.0) also reads it ([build a harness by hand](build-a-harness-by-hand.md#6-check-list-and-release)).

**Net names that name a port** (since 2.1.0). A net name such as `RS422_2_TX+` is the signal TX+ of the port RS422_2. The import does not list it as a name that agrees with no signal. Do not change it to `TX+` with `--signal-map`. Generate needs the port to give each interface the pins of one port.

**Keep the signal map in the project** (since 4.4.0). Load the file one time:

```
harness-design-studio config wheel-link --signal-map my-templates/signal-map.csv
```

After this, each `import-netlist` and `import-pinout` reads the map without an option. The map of the project also reads a name inside a port, which `--signal-map` does not do. With the pair `TXP,TX+`, the net `/TTC1_TXP` becomes `TTC1_TX+`, so the port `TTC1` stays. The import lists each change and keeps it in the import record. This is the result for a netlist that has the nets `/TTC1_TXP`, `/TTC1_TXN`, `/TTC1_RXP` and `/TTC1_RXN` on `RW1-J02`:

```
Renamed by the project's signal map (config/naming.json signal_map): 4 signal(s)
  TTC1_TXP -> TTC1_TX+: RW1-J02 pin 1
...
```

If `--signal-map` and the map of the project both hold a name, `--signal-map` has priority ([import data](import-data.md#your-teams-signal-names-since-440)).

## 3. Read the rows, then apply

1. Read each row of the dry run. A row gives the connector and the number of pins that got a signal.
2. Make sure that each connector and each number is what you expect.
3. Run the same command without `--dry-run`:

   ```
   harness-design-studio import-netlist wheel-link my-templates/wheel-connectors.net --device RW1 --prefix J --connector J1=RW1-J01 --connector J2=RW1-J02
   ```

   ```
   J1: OK updated RW1-J01 (2 signal pin(s))
   J2: OK updated RW1-J02 (4 signal pin(s))
   Imported 2 connector(s). Generate harnesses again to connect interfaces to the fixed pins.
   Import record: netlist:wheel-connectors.net written to imports/records.json.
   ```

   The `Read`, `warning` and `note` lines of the dry run come first, before the connector rows.

4. Generate again:

   ```
   harness-design-studio generate wheel-link
   ```

   ```
   2 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   2 interfaces and 6 wires checked: 0 error(s)
   ```

The import cleans the net names: `/io/TX+` becomes `TX+`. A net without a name gives no signal to its pin.

The import is all or nothing. If the netlist has a problem, the import changes nothing.

**What the import keeps.** KiCad has more data about a pin than the project has fields for. The import record, `imports/records.json`, keeps:

- the **pin type** that KiCad gave each imported pin (`RW1-J01.1` is `passive`);
- the **name of the schematic** that the netlist comes from (`wheel.kicad_sch`). KiCad writes a path. The record keeps only the file name.

The warning names the fields of the components that the import does not read, here `value`. To find out later if the netlist file changed after the import, use:

```
harness-design-studio imports wheel-link --source my-templates/wheel-connectors.net --check
```

If the file changed, export it from KiCad again and import it again.

**In the app** (GUI, not run for this page):

1. Select **File > Import > Import KiCad netlist…**. The import wizard opens with *KiCad netlist* selected.
2. Select the file.
3. On page 2, select **Device the connectors belong to**. The optional fields are the options of the command:
   - **References that mark connectors** (`--prefix`);
   - **Only these references** (`--ref`);
   - **Connector IDs**: one `REF=ID` on each line, for example `J1=RW1-J01` (`--connector`);
   - **Part for each connector**: one `REF=PART` on each line (`--part`);
   - **Net name to signal** (`--signal-map`).
4. On page 3, read the row of each connector and its reason.
5. On page 4, import the connectors. The import is one undo step.

## What "fixed" means

Imported pins are **fixed**. Generate connects an interface signal to the pin that has the same name, and it does not move it. Generate fills a connector with fixed pins only by name. It does not put signals on other pins. If a necessary signal has no free pin, Generate gives an error for that interface. It does not use a different pin.

This is the result with a netlist that has no `RX-` net:

```
error: [pin_allocation] IF-002: RW1-J02 has a fixed pinout and no free pin named RX-.
1 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 2 wires checked: 4 error(s)
Not saved: fix the errors above first.
```

The numbers change with the project. The command exits with 1.

To correct it:

1. Correct the netlist or the signal map.
2. Import again.
3. Generate again.

## Common mistakes

- **"The file is not a KiCad netlist (no (export ...) at the top)."** You gave a `.kicad_sch` file. Export a netlist from the schematic editor.
- **No `--device`.** The command needs it: `error: the following arguments are required: --device/--unit`. `--unit` is the older name of the same option.
- **A connector that has more pins in KiCad than in the library part.** The import refuses it. Select a larger part with `--part`.
- **`kicad-cli` cannot load a library.** This is a problem of the KiCad installation. Export the netlist from the schematic editor.
- **An import that nobody checks.** The reader was checked with one real KiCad 10.0.6 file and with small files made by hand. Nobody tried hierarchical sheets or symbols with more than one unit on a real project. Read the rows of each device.

More: [`KICAD.md`](../KICAD.md), [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [define a device](define-a-device.md), [generate harnesses](generate-harnesses.md), [import data](import-data.md)

# Import KiCad pinouts

This page shows how to read the connector pinout of a device (which signal is on which pin) from a KiCad netlist, so that you do not type it again.

**Examples** (practice projects): `harness-design-studio new practice --template imports-from-files` makes a finished example: the fixed pins of RW1 read from `wheel-connectors.net` with the options of this page, and the import recorded; `--template names-and-ports` has the project's signal map of `signal-map.csv`, which read the team's names inside a port (`TTC1_TXP` became `TTC1_TX+`).

## Before you start

- **KiCad** is a program for drawing electronics. Here it is used only for the electronics inside each device. It knows which signal is on which pin of the device's connectors ([glossary: pinout](../GLOSSARY.md)).
- You need a **netlist** from KiCad, in one of two forms:
  - the S-expression `.net` file that the schematic editor writes by default (in KiCad's schematic editor, the netlist export; the menu name depends on the KiCad version and was not checked here), or
  - the XML file: `kicad-cli sch export netlist --format kicadxml -o unit.net.xml unit.kicad_sch` (the input file goes last).
- A `.kicad_sch` schematic file is **not** accepted. The tool reads KiCad's own computed connections, not the drawing.
- KiCad is not needed to follow this page. The templates contain a small netlist to practice with. The KiCad commands above were not run for this page; the netlist import was checked with the template file.
- The device must exist in your project and have the connectors you import into.

## 1. Get the practice files

```
harness-design-studio new wheel-link --template first-steps
harness-design-studio templates my-templates
```

`my-templates/wheel-connectors.net` is a small netlist for the two connectors of the wheel `RW1` (`RW1-J01` for power, `RW1-J02` for the RS-422 link). `my-templates/signal-map.csv` renames KiCad net names to signal names.

## 2. Try it without changing anything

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

What the options mean:

- `--device RW1` is the device the connectors belong to.
- `--prefix J` says that KiCad parts whose reference starts with `J` are connectors. (Or name them one by one with `--ref J1 --ref J2`.)
- `--connector J1=RW1-J01` says which connector of the device a KiCad reference becomes. A field called `HarnessConnector` on the KiCad symbol does the same; the practice netlist has it, so `--connector` is optional there.
- `--part J1=PART-ID` chooses the library part of a new connector. A KiCad field `HarnessPart` does the same.
- `--signal-map` renames KiCad net names to the signal names of the interface type. Either pairs (`--signal-map CAN_H=CANH --signal-map CAN_L=CANL`) or a file of pairs (`--signal-map my-templates/signal-map.csv`). Names that match nothing are listed. They are never guessed.
- Keep net names that name a port, such as `RS422_2_TX+` (since 2.1.0). It is the signal TX+ of the port RS422_2, so it is not listed as a name that matches nothing. Do not map it to `TX+` with `--signal-map`: Generate needs the port to give each interface the pins of one port.
- **Keep the map in the project** (since 4.4.0): `harness-design-studio config DIR --signal-map my-templates/signal-map.csv` takes the same file once, and every later `import-netlist` (and `import-pinout`) reads it with no option. Unlike `--signal-map`, the project's map also reads a name inside a port: with `TXP,TX+` the net `/TTC1_TXP` becomes `TTC1_TX+`, so the port `TTC1` stays. The import lists each rename (`Renamed by the project's signal map (config/naming.json signal_map): 4 signal(s)`, then `  TTC1_TXP -> TTC1_TX+: RW1-J02 pin 1` …) and keeps it in the import record. A name `--signal-map` holds is taken from `--signal-map` first ([import data](import-data.md#your-teams-signal-names-since-440)).
- `--pin-function` takes the pin names of the symbol (for example `CAN_H`) as the signals, in place of the net names.
- `--pin-direction` also sets the direction of a pin that has none from the KiCad pin type: `input` becomes `in`, `output` becomes `out`, `bidirectional` becomes `bidir`. The other types (`passive`, `power_in`, `open_collector` ...) do not say which way a signal runs, so they set nothing. A direction that is set already is kept. Without the option no direction is set. A direction set this way is what the review of connections and, since 4.2.0, the design rule *Directions of drawn wires* (`wire-direction`) read for the pin ([build a harness by hand](build-a-harness-by-hand.md#6-check-list-and-release)).

## 3. Read the rows, then apply

Read each line. It names the connector and how many pins got a signal. Net names are cleaned (`/io/TX+` becomes `TX+`). Nets without a name leave the pin without a signal.

Run the same command without `--dry-run`:

```
harness-design-studio import-netlist wheel-link my-templates/wheel-connectors.net --device RW1 --prefix J --connector J1=RW1-J01 --connector J2=RW1-J02
```

```
J1: OK updated RW1-J01 (2 signal pin(s))
J2: OK updated RW1-J02 (4 signal pin(s))
Imported 2 connector(s). Generate harnesses again to connect interfaces to the fixed pins.
Import record: netlist:wheel-connectors.net written to imports/records.json.
```

(The `Read`, `warning` and `note` lines of the dry run come first, before the connectors.) KiCad tells more about a pin than the project has a field for. Nothing of it is lost silently: the import record, `imports/records.json`, keeps the **pin type** KiCad gave every imported pin (`RW1-J01.1` is `passive`) and the **name of the schematic** the netlist was made from (`wheel.kicad_sch`; KiCad writes a path, only the file name is kept), and the warning names what is not imported (the value and the footprint of the components). `harness-design-studio imports wheel-link --source my-templates/wheel-connectors.net --check` tells you later whether the netlist file has changed since you imported it, so that you know when to export it from KiCad and import it again.

The import is all or nothing: a netlist with a problem changes nothing.

**In the app** (GUI, not run): choose **File > Import > Import KiCad netlist…**. The import wizard opens with *KiCad netlist* chosen. Choose the file, then on page 2 choose **Device the connectors belong to**; the optional fields are **References that mark connectors**, **Only these references**, **Connector IDs** (one `REF=ID` per line, for example `J1=RW1-J01`), **Part for each connector** (one `REF=PART` per line) and **Net name to signal**. Page 3 lists each connector with its reason, and page 4 imports them as one undo step. The fields are the options of the command above.

Now generate:

```
harness-design-studio generate wheel-link
```

```
2 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

## What "fixed" means

Imported pins are **fixed**: generation connects an interface signal to the pin that has the same name and never moves it. A connector with fixed pins is filled by name only; there is no automatic placement. If a needed signal has no free pin, generation reports an error for that interface instead of using another pin. With a netlist that lacks the `RX-` net:

```
error: [pin_allocation] IF-002: RW1-J02 has a fixed pinout and no free pin named RX-.
1 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 2 wires checked: 4 error(s)
Not saved: fix the errors above first.
```

(The numbers depend on the project. Here the netlist had no `RX-` net.) The command exits with 1.

Fix the netlist (or the signal map), import again, generate again.

## Common mistakes

- **"The file is not a KiCad netlist (no (export ...) at the top)."** You gave it a `.kicad_sch` file. Export a netlist from the schematic editor.
- **`--device` missing.** The command needs it: `error: the following arguments are required: --device/--unit` (`--unit` is the older name of the same option).
- **A connector with more pins in KiCad than in the library part.** It is refused. Choose a bigger part with `--part`.
- **`kicad-cli` fails to load a library.** That is a KiCad install problem. Export the netlist from the schematic editor instead.
- **Trusting the import blindly.** The reader was checked against one real KiCad 10.0.6 file and small hand-made ones. Hierarchical sheets and multi-unit symbols were not tried on a real project. Check the printed rows for each device.

More: [`KICAD.md`](../KICAD.md), [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [define a device](define-a-device.md), [generate harnesses](generate-harnesses.md), [import data](import-data.md)

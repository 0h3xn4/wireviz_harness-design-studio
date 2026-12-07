# Define a device

This page is for the person who enters the pinout of a device. It tells you how to define a device down to each pin: its connectors, the name of each pin, the signal on it, and which interface uses which pins. Do it in the **Devices** tab, or load the pinout from a spreadsheet.

**Examples** (practice projects): `harness-design-studio new practice --template full-connectors` makes three devices with a fixed, named signal on every pin and each interface on its port; `--template names-and-ports` shows [ports named after a device](#ports-named-after-a-device-since-440) and a signal map; `--template splice-from-connection` shows [the current of a pin](#the-current-of-a-pin-since-500); `--template imports-from-files` makes the device GYRO1 from the template `device-pinout-EXAMPLE.csv` ([take the pinout from a spreadsheet](#take-the-pinout-from-a-spreadsheet)).

## Contents

- [Before you start](#before-you-start)
- [1. Add the device](#1-add-the-device)
- [2. Add its connectors](#2-add-its-connectors)
- [3. Name the pins and give them signals](#3-name-the-pins-and-give-them-signals)
- [4. Put an interface on pins](#4-put-an-interface-on-pins)
- [Take the pinout from a spreadsheet](#take-the-pinout-from-a-spreadsheet)
- [Check the result and write it out](#check-the-result-and-write-it-out)
- [Start from ground equipment](#start-from-ground-equipment)
- [Use a device in another project](#use-a-device-in-another-project)
- [Change a device later](#change-a-device-later)
- [What a pin can hold](#what-a-pin-can-hold)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a project, for example from `harness-design-studio new wheel-link --template first-steps`.
- The **Devices** tab (Ctrl+6) is in the **Model** area, next to **Diagram**. It shows the device that you select on the diagram or in the project tree.
- The tool does not decide what is approved. A connector part or an interface type that you make here is *pending* or *unverified*. A harness that uses it tells you so at release.
- Each change is one undo step with a name, for example *Undo Edit pin GYRO1-J01.A2*.

The app steps come from the code and tests of the program. Nobody did them on a screen.

## 1. Add the device

1. Choose **Edit > Add device > Device…** (Ctrl+Shift+N). The button **Add a device** of an empty diagram or of the **Next step** page, and the **Add device** tool of the Systems engineer, do the same. The window **Add device** opens:

   ![The Add device window with the name Star tracker typed, the ID STAR1 suggested, the number of devices and the optional first connector](../img/add-device-dialog.png)

2. Type the **Name** (necessary), for example *Star tracker*.
3. Read the **ID**. The window makes it from the first word of the name: letters and digits, upper case, up to 8 characters, then the first free number. *Star tracker* gives `STAR1`, the next one `STAR2`. If you type another ID, the ID no longer follows the name.
4. Select or type the **Subsystem**. A new project offers *general*.
5. Set **Number of these devices** if necessary. The default is 1. With 2 the window also makes the redundant twin `STAR1-R`; with more, also `STAR1-3` and so on ([use the library](use-the-library.md#4-a-number-of-the-same-device)).
6. Set **First connector** if you want one: the kind (for example *Micro-D* or *D-sub*), the number of pins and, if the library has both, the gender. The pins get the numbers `1` to `N` and no signals. The default is *No connector yet*.
7. Press **Add device**. The button stays off while a line under the fields tells why the device cannot be added, for example *A device needs a name.* or *ID STAR1 is already used by another device.*

The device shows in a free position of the diagram. As an Electrical engineer, the **Devices** tab opens. You can change the name, the ID and the subsystem later in the **Devices** tab. The **Chain** box sets nominal, redundant or none.

The kinds in **Edit > Add device** (computer, power unit ...) do not open the window. They add a device with its own ID, name and connectors ([draw the design](draw-the-design.md#2-add-devices)).

The chip next to the name shows **Draft** (no interface ends on the device), **In use** (an interface ends on it) or **Locked** (a released harness uses it).

## 2. Add its connectors

1. Open the part picker under the connector list (Ctrl+Shift+C). Type to find a part of the library.
2. If the part is not there, select **New part…** (the first entry). Type an ID, the number of pins, the gender and, if you know them, the maker and the part number. It can also make the **mating half**. Both parts are *pending* and *unverified*.
3. Press Enter or **Add connector**. The connector gets the pins `1` to `N` of the part and its gender.
4. On the card of the connector, change the **part**, the **gender**, the **keying** or what it **Carries** if necessary. A part with another number of pins asks if you want to resize the pins. If the pins carry each signal of an interface type, the card offers *Complete for: CAN*.

**Delete connector** first shows what it changes. An interface that ends on the connector keeps its device and loses the connector.

## 3. Name the pins and give them signals

Click a cell and type, or press F2 or Enter. Enter keeps the value and goes down. Esc cancels. A pin name can have letters, digits, `_`, `-` and `.`, up to 16 characters. Two pin names must not differ only in case.

| Key (pin table) | What it does |
| --- | --- |
| F2, Enter | edit the cell |
| Tab, Shift+Tab | next and previous cell |
| Insert | add a pin after the current one, with the next free number |
| Delete | clear the signal of the selected pins |
| Shift+Delete | delete the selected pins (it first tells what they change) |
| Space | change the **Mode** of the selected pins: *Free*, *Fixed*, *Locked* |
| Ctrl+V | paste cells copied from a spreadsheet |
| Ctrl+L | fill the selected pins from an interface type |
| Ctrl+Enter | assign the selected pins to an interface |

| Column | What it holds |
| --- | --- |
| **Signal** | a signal of the interface types of the project, or free text. Nothing can connect to a signal that no interface type has; the notes tell you. |
| **Role** | what the pin is for: *Power*, *Return*, *Ground*, *Signal*, *Shield* or *Spare*. Without a role, the cell shows the role from the signal name with *(auto)*. *Automatic* gives the choice back to the name. The connection check reads it ([connect two connectors](connect-two-connectors.md#what-a-pin-is-for-power-return-and-ground)). |
| **Mode** | *Fixed*: the device defines the pin; the interface connects to the pin of its signal name, and the pin does not move. *Locked*: Generate does not move the pin. *Free*: Generate decides. |
| **Contact** | the contact size and the termination. No design rule reads them. |
| **Cable contact** | the contact part that the cable side uses on this pin (a library part of the category *contact*). Generate copies it to the cable connector. |

- **One fixed pin with a signal makes the connector a fixed pinout.** Then each signal of each interface on it needs a pin with that name. Pins with no name are not used. The card tells you so.
- **Paste.** A column of signals pastes from the current cell down, one pin for each row. A table with the headings *Pin*, *Signal*, *Mode*, *Contact size*, *Termination* names the pins and adds the pins that do not exist. One paste is one undo step.
- **Cable contact for many pins.** Select the pins and press **Cable contact…** to give them the same contact in one step. The contact part and its crimp tool: [enter the build data](enter-the-build-data.md).

## 4. Put an interface on pins

- **Fill…** (Ctrl+L). Select the pins, choose an interface type, read the preview and press **Fill pins**. The signals of the type go on the pins in order (`CANH`, `CANL`). The pins become *Fixed*. If the type is not there, **New interface type…** makes one (one line for each signal: name, direction `out`, `in`, `bidir` or `passive`, and a pair name for twisted signals). It is *unverified*.
- **Assign…** (Ctrl+Enter). Select the pins, choose an interface that ends on this device, choose the pin for each signal, and press **Assign pins**. The pins become *Locked* to that interface. An interface end with no connector gets this connector.
- **A port.** On a fixed pinout whose pin names name ports (`RS422_1_TX+`, `RS422_2_TX+` ...), **Assign…** also has a **Port** list, for example *RS422_2 (pins 5-8)*. A port puts the interface on all its pins. The pins become *Locked* to the interface and keep their names. The pins that Generate gave the interface before become free. A port that another interface holds is refused, for example *Pin 5 carries IF-011; unassign it first.*

More columns of the pin table:

- **Port** shows the named port of the pin and its interface: *RS422_2 (IF-012)*. The tool reads it from the pin names. A port that cannot be used gets a note under the table, for example *Port RS422_2 of OBC1-J1 has no pin for RX-, so it is not offered for RS-422.*
- **Direction** and **Class** come from the interface type of the signal. If nothing is known, they are empty, with the reason in the tooltip. A pin can also have its own direction (*in*, *out* or *bidirectional*) from a spreadsheet import. Then the tooltip says *Direction set on the pin.* A direction on the pin comes before the signal name when connectors are paired and checked ([connect two connectors](connect-two-connectors.md#2-how-the-pairs-are-proposed)).

![The Devices tab for the device BAT1: the connector list, the card with the part, a Label field, the pin table with the columns Signal, Port, Role, Mode, Interface, Direction, Class, Wire, Function and State, Number of these devices with Add copies, and the buttons Add from library, Save to library, Duplicate and Export pinout](../img/devices-tab.png)

*The Devices tab of the `flatsat` example. The Port column is empty: the example has no named ports.*

## Take the pinout from a spreadsheet

Save the table as CSV or XLSX, one pin for each row. The import finds the columns by their headings:

| Heading | What it gives the pin |
| --- | --- |
| *Connector*, *Pin* | the connector and the pin |
| *Signal* (or *Net*) | the signal |
| *Mode* (or *Fixed*, with yes and no) | the mode |
| *Contact size*, *Termination* | the contact size and the termination |
| *Function* | the function of the pin. Without a *Signal* column, it is read as the signal. |
| *Cable contact* (or *Contact part*) | a library part of the category *contact* |
| *Direction* | *in*, *out* or *bidirectional* (also *input*, *output*, *I/O*). Empty, *n/a* and *passive* give no direction. Another word stops the import. |
| *Level* (or *Signal level*, *Pin level*) | the level, as the ICD writes it (`RS422-3V3`, `18V`) |
| *Pin row* (or *Row*, *Contact row*) | the row on the face of the connector ([pin rows of a connector](pin-rows-of-a-connector.md#3-bring-the-rows-in-from-a-pinout-sheet)) |
| *Current* ([below](#the-current-of-a-pin-since-500)) | the current through the contact |
| *Port* ([below](#a-connector-with-several-ports-since-210)) | the port, written into the signal name |
| *Part*, *Gender* | the part and the gender of a new connector |

- Two design rules read *Direction* and *Level* on the pins at the ends of a wire drawn by hand: `wire-direction` (two outputs, or only inputs, on one wire) and `level-conflict` (a wire that joins two levels that `config/segregation.json` `level_pairs_to_separate` keeps apart) ([build a harness by hand](build-a-harness-by-hand.md#6-check-list-and-release)).
- The import names the columns that the project cannot keep (a description, remarks, a voltage) in a warning, and leaves them out.
- The import records the file (name, SHA-256, rows, columns) in the project: [what an import records](import-data.md#what-an-import-records).

**In the app.** Choose **File > Import > Import device pinout…**. Select the file, the device (or **New device…** with a name) and the library part for the new connectors, and read the preview. If a row has a problem, the preview tells the reason, and nothing is imported. **Import** is one undo step.

**On the command line.** The examples use this file, `gyro-pinout.csv`. Its *Remarks* column has no field in the project:

```
Connector,Pin,Signal,Remarks
J01,A1,PWR,main
J01,A2,RTN,
J01,3,CANH,
J01,4,CANL,
J01,5,HEATER_ENABLE,
J01,6,,
```

```
harness-design-studio import-pinout wheel-link gyro-pinout.csv --device GYRO1 --new-device "Gyro unit" --default-part EX-MICROD-9-F --dry-run
```

```
Read 6 row(s) of device pinout from gyro-pinout.csv (sha256 4f50a1fd0fca).
Columns read: Connector -> connector, Pin -> pin, Signal -> signal
GYRO1-J01: OK added (6 pin(s))
warning: Column 'Remarks' is not imported: a pin has no field for it.
Signals that match no interface type (nothing can connect to them until a type has them):
  HEATER_ENABLE: GYRO1-J01 pin 5
Dry run: nothing was changed.
```

To import, run the command again without `--dry-run`. Other options:

- `--part J1=PART` gives a part to one connector.
- `--column pin=Contact` tells which column is which, if the import does not know the heading.
- `--replace` removes the pins of an existing connector that the table does not name.

One bad row stops the import. The same command without `--default-part` gives an error on each row, and changes nothing (exit code 1):

```
Read 6 row(s) of device pinout from gyro-pinout.csv (sha256 4f50a1fd0fca).
Columns read: Connector -> connector, Pin -> pin, Signal -> signal
row 2: ERROR No part for the new connector J01: give one for it (--part J01=PART) or one for all
row 3: ERROR No part for the new connector J01: give one for it (--part J01=PART) or one for all
row 4: ERROR No part for the new connector J01: give one for it (--part J01=PART) or one for all
row 5: ERROR No part for the new connector J01: give one for it (--part J01=PART) or one for all
row 6: ERROR No part for the new connector J01: give one for it (--part J01=PART) or one for all
row 7: ERROR No part for the new connector J01: give one for it (--part J01=PART) or one for all
warning: Column 'Remarks' is not imported: a pin has no field for it.
Nothing was changed.
```

A signal that no interface type has stays as free text. The import lists it, so that you can add the type or correct the name.

### A connector with several ports (since 2.1.0)

A connector can carry several interfaces of one type, one on each port. For example, an on-board computer has three RS-422 links on one connector. Generate gives each interface the pins of one port.

The port is part of the signal name: `RS422_2_TX+` is the signal TX+ of the port RS422_2. Write the names that way, or add a *Port* column (also *Port name* or *Port ID*; `--column port=HEADING` for another heading) and keep the signal names short. The import then writes `RS422_2_TX+` from the port `RS422_2` and the signal `TX+`.

```
Connector,Pin,Port,Signal,Mode
J1,1,RS422_1,TX+,fixed
J1,2,RS422_1,TX-,fixed
J1,3,RS422_1,RX+,fixed
J1,4,RS422_1,RX-,fixed
J1,5,RS422_2,TX+,fixed
J1,6,RS422_2,TX-,fixed
J1,7,RS422_2,RX+,fixed
J1,8,RS422_2,RX-,fixed
J1,9,RS422_3,TX+,fixed
J1,10,RS422_3,TX-,fixed
J1,11,RS422_3,RX+,fixed
J1,12,RS422_3,RX-,fixed
```

- Only fixed pins make ports. Give the pins the mode *fixed*.
- The preview lists the ports of each connector. Ethernet and RS-422 have the same signal names: set *Carries* on the connector to see only the type that you want.
- Generate does not use a port that has no pin for a signal, a port with two pins for one signal, or a pin name that can be read in two ways. The import lists them as warnings.
- The import refuses a row, and imports nothing, if the row has a port and no signal, if the port name cannot be read back (`RX+` as a port gives `RX+_TX+`), if the signal already names another port, or if the name has more than 200 characters.
- A signal that no interface type of the connector has (`HEATER`) is imported without the port, with a warning.
- `export-pinout` writes the names with the port and no Port column. It writes no Mode column: set the pins to *fixed* again after you import such a file, or no ports form.

The full rule: [`IMPORTS.md`](../IMPORTS.md#device-pinouts-and-kicad-netlists). With the table above saved as `obc1.csv`, in a project `obc-demo` made with `--template blank`:

```
harness-design-studio import-pinout obc-demo obc1.csv --device OBC1 --new-device "On-board computer" --default-part EX-MICROD-25-F
```

```
Read 12 row(s) of device pinout from obc1.csv (sha256 06980d7f7416).
Columns read: Connector -> connector, Pin -> pin, Port -> port, Signal -> signal, Mode -> mode
OBC1-J01: OK added (12 pin(s))
OBC1-J01: Ethernet or RS-422 ports: RS422_1 (pins 1-4), RS422_2 (5-8), RS422_3 (9-12)
Imported 1 connector(s), 12 pin(s).
Import record: pinout:obc1.csv written to imports/records.json.
```

**After the import.** Connect OBC1 to three devices with RS-422 in Guided mode. J1 is the only connector of OBC1, so the three interfaces go on it, one for each port. Generate gives IF-001 the port RS422_1, IF-002 RS422_2 and IF-003 RS422_3 (ports in name order, interfaces in ID order).

- To choose the port yourself, use **Choose port…** in the Inspector of the interface, or **Assign…** with its **Port** list.
- When all ports are used, the connector is full. A fourth interface is refused with the reason.
- With the default segmentation, each interface gets its own harness with its own plug on J1, and Generate gives the warning `box_connector_shared`. `segmentation.mode` = `per_connector_group` gives one harness that branches.

The full example: [three RS-422 links on one connector](generate-harnesses.md#worked-example-three-rs-422-links-on-one-connector-since-210).

### Ports named after a device (since 4.4.0)

Your pin names can name the device at the other end: `TTC1_TX+` … for the transceiver TTC1, `TTC2_TX+` … for TTC2. The import reads the ports `TTC1` and `TTC2`. In name order, the interface to TTC2 can get the port `TTC1`. To prevent this:

1. Tick **Signal names name the far device** in **Settings > Project**, or run `harness-design-studio config DIR --far-device-names on`.
2. Generate. Each interface gets the port named after its far device ([ports named after the far device](generate-harnesses.md#ports-named-after-the-far-device-since-440)).

If the pinout uses your team's own words (`TTC1_TXP` for the `TX+` of port TTC1), give the project a signal map before you import: `harness-design-studio config DIR --signal-map signal-map.csv`, or **Signal map** in **Settings > Project**. The import then writes `TTC1_TX+` and lists each change ([import data](import-data.md#your-teams-signal-names-since-440)).

### The current of a pin (since 5.0.0)

A pin of a device connector can have the current through its contact in operation, in amperes, from the ICD of the device. A project of an older format must be upgraded first ([upgrade a project](upgrade-a-project.md#9-from-format-4-to-format-5-500)).

**In the app.** The pin table has the column **Current (A)** when a pin of the connector has a current. To show it before the first current, right-click a column heading and tick **Current (A)**. Type `2`, `2 A` or `500 mA`. An empty cell gives no current.

**In a pinout sheet.** The heading is *Current* (also *Current (A)*, *Pin current*, *Max current*) or *Current (mA)*. A cell holds a number, or a number with `A` or `mA`, above 0 and up to 1000 A. A cell that is not a current (a decimal comma, a word) stops the import. The import lists each value in mA:

```
Converted, row 2 (RW1-J01 pin 1): 2500 mA = 2.5 A
```

What the tool does with the currents ([the current of a wire](../models/wire-current.md)):

- **The currents of a net add up** (a net is the pins that a wire, or the wires joined at a splice, connect). Each wire of the net then carries the current of its pins. The current rules (`current-over-wire`, `bundle-current`, `voltage-drop`) and `explain DIR WIRE` use it in place of the *Max current* of the interface. `voltage-drop` checks such a wire only if it has an interface type; else a note tells *Voltage drop was not checked for … wire(s) without an interface type to count the conductors of*.
- **The currents do not add up.** The wires of the net are not checked for current. `check` gives the warning `current_unbalanced`, for example *The pin currents of the net of W001-001 do not add up: 2.5 A at RW1-J01.1; 2 A at PCDU-J01.1. Its wires were not checked for current. Correct the currents of the pins.*
- `current-over-contact` checks each pin that has a current. It compares the current of the interface only with the pins of that connector that have none.
- Generate does not read a pin current. The gauge still comes from the interface.

`system/box_pinouts.csv`, the Box pinouts sheet and `export-pinout` get a last column *Current (A)* when a pin has a current. `import-pinout` reads it back. A tool older than 5.0.0 reads a connector with a pin current as a damaged file, so the whole team must update together.

## Check the result and write it out

- **The notes** under the pin table list what is unusual on the connector, with the pin: two pin names that differ only in case, fewer pins than the part has, a signal on two pins, a signal that no interface type has, half of an interface type on a fixed pinout (`CANH` without `CANL`), a locked pin whose interface does not end on this connector, a gender that nobody gives. The notes do not change the design rules or Generate.
- **Pinout as exported** shows the rows of `system/box_pinouts.csv` for this device. **Export pinout…** saves them as CSV or Excel, to compare with the interface control document.

The command line does the same:

```
harness-design-studio export-pinout wheel-link --device GYRO1
```

```
# harness-design-studio 5.3.0 model <hash>
# harness-design-studio 5.3.0. Provided as is, without warranty. Verify before use.
Connector,Role,Mates with,Part,Pin,Signal,Interface,Wires,Spare
GYRO1-J01,box,,EX-MICROD-9-F,A1,PWR,,,no
GYRO1-J01,box,,EX-MICROD-9-F,A2,RTN,,,no
GYRO1-J01,box,,EX-MICROD-9-F,3,CANH,,,no
GYRO1-J01,box,,EX-MICROD-9-F,4,CANL,,,no
GYRO1-J01,box,,EX-MICROD-9-F,5,HEATER_ENABLE,,,no
GYRO1-J01,box,,EX-MICROD-9-F,6,,,,yes
```

- The first two lines are the stamp (the tool version and the model hash) and the notice.
- `-o file.csv` or `-o file.xlsx` writes a file. `import-pinout` can read it again. It has no Mode column: for a fixed pinout, set the pins to *fixed* again.
- When a pin has a direction, the table gets a last column *Direction* (`in`, `out` or `bidirectional`).

Then connect the device (**Ctrl+I**) and **Generate**. Generate uses the pins as you defined them. A second Generate changes nothing.

## Start from ground equipment

Test set-ups need ground equipment: power supplies, electronic loads, testers, a TVAC chamber
flange. The program ships thirteen generic items to start from, so you do not type them from
nothing:

| ID letters | Item |
|---|---|
| `CIT` | Communication interface tester (RS-422 / RS-485, CAN, SpaceWire, MIL-STD-1553 bus A and B, UART) |
| `BOB` | Breakout box, with a test point for each pin |
| `PIT` | Power interface tester, with test points and a current shunt |
| `PSU` | Laboratory power supply, two outputs with sense lines |
| `ELOAD` | Electronic load, with sense lines |
| `BATSIM` | Battery simulator, with temperature sensor simulation |
| `SASIM` | Solar array simulator, four sections |
| `FL` | TVAC chamber flange (connector sluice): four connectors outside, four inside |
| `UMB` | Umbilical connector (flight hardware with a ground side) |
| `SAVER` | Connector saver |
| `PP` | EGSE rack patch panel, four connectors front and rear |
| `SCOPE` | Oscilloscope, four channels |
| `DMM` | Multimeter |

1. Click **Add device** (on the Workbench) or choose **Edit > Add device > Ground equipment…**. Ctrl+K
   *Add ground equipment* does the same.
2. In **Start from**, choose the item. The window shows its connectors and pins. Change the name
   if you want.
3. Click **Add device**. The device, its connectors and pins come in one step (Undo takes them
   back). Its kind is *Ground support*.

The pins carry typical names (`OUT1+`, `SNS1+`, `TX+`) and, where it is clear, their role and
direction. A voltage or a current limit is never filled in: the program cannot know your
equipment. Every item is EXAMPLE data: check the pinout against the manual of your equipment and
change the pins in the Devices tab. The connectors use the part `GSE-EXAMPLE-N`, pending and
unverified; replace it with your real connector part.

A flange, a breakout box, a power interface tester, a connector saver, a patch panel and an
umbilical pass their pins through from one connector to another. The device's notes say which
connectors pair up.

On the command line:

    harness-design-studio add-device DIR --ground list
    harness-design-studio add-device DIR --ground PSU --name "Bench supply A"

**A plug.** **New harness** has the same **Start from** list with two plugs: a *inhibit plug (red
tag)* and an *enable plug (green tag)*. Choose the device connector it plugs into and type the jumpers
as pin pairs, `1-2, 3-4`. The harness name starts with the words of the plug. In the full window,
**Edit > Add device > Inhibit or enable plug…** opens the same window.

## Use a device in another project

Keep a device in a **device library file**: a JSON file that you can keep anywhere, share, or put in Git.

**Save the device**

1. In the **Devices** tab, select the device and press **Save to library…**.
2. Select a file. If the file exists, the device is added and the other devices stay.
3. If the file has a different device with the same ID, choose **Replace**, **Save as** a new ID (for example `RW1-2`), or **Cancel**.

The file holds the device, its connectors with each pin (signal, function, contact size, termination, fixed, cable contact, role, direction), the connector parts, the interface types and the contact parts. It does not hold the zone or what Generate allocated.

**Add the device to another project**

1. In the other project, press **Add from library…** in the **Devices** tab.
2. Select the file and tick the devices. Read the sentence under the list: the ID of each device and what is kept.
3. Press **Add devices** (one undo step). A device with a problem is named with the reason; the others are added.

- The tool does not replace a device of your project. If the ID is used, the editor asks: add copies, adopt it, or add the device of the file with another ID ([use the library](use-the-library.md#7-add-a-device-from-a-device-library)). `import-devices` adds it as `GYRO1-2`.
- A part or interface type that the project has stays as it is. The sentence tells you if the file has a different one.
- Parts from the file keep the approval status of the file. The tool tells you when it is not *approved*: the file is not a decision of your project.
- On the command line: `harness-design-studio export-devices DIR FILE --device GYRO1`, then `harness-design-studio import-devices DIR FILE --list`, `--device GYRO1 --dry-run`, and the same without `--dry-run`.

A folder of devices, and subsystems (devices with their connections), are in the library window: [use the library](use-the-library.md).

## Change a device later

Each edit is one step. **Undo** takes it back. When a released harness uses the device:

- a banner names the harness, with **Start a new version…**;
- on a connector that a released cable plugs into, the pin names, the number of pins, the part, the gender and the keying are frozen. Each cell of a pin with a released interface is off, with the reason in its tooltip;
- you can still give the **spare** pins of that connector a signal, a contact size or a termination, and change the names, the notes and the **Kind** of the device.

If a harness made by hand has a wire on a pin, you cannot delete or rename the pin. Delete that harness or start a new version of it first. A generated harness only becomes out of date: the next Generate makes it again.

**The kind of a device.** The card of a device shows the picture and colour of its kind, from its name. If the kind is wrong, select the device and set **Kind** in the Inspector ([telling devices apart](telling-devices-apart.md#setting-the-kind-by-hand)). The kind that you select in **Edit > Add device** is a different thing: it sets the connectors of a new device.

**A device that you checked.** When you checked the device against its ICD, press **Mark as checked…** in the Devices tab. It records who, the date and the ICD ([use the library](use-the-library.md#10-mark-a-device-as-checked)). A later change of its kind, connectors or pins keeps the record and marks it *changed since the check*. A change of a note or a label does not.

## What a pin can hold

| Field | What it is |
| --- | --- |
| name or number | the pin ID |
| signal | the signal on the pin |
| mode | *Free*, *Fixed* or *Locked* |
| contact size, termination | for the pinout tables and the build workbook |
| cable contact | a library part: the contact of the cable side |
| function | your words for what the pin does ("Battery voltage sense"). The tool copies it to the pinout tables and the cable end. It decides nothing with it. |
| role | empty: from the signal name |
| direction | *in*, *out* or *bidirectional*; empty: not set |
| current | in amperes ([the current of a pin](#the-current-of-a-pin-since-500)) |
| interface | after Generate or **Assign…** |

A pin has no field for remarks or a voltage. Keep your interface control document next to the project for them.

## Common mistakes

| Problem | Cause and fix |
| --- | --- |
| *has a fixed pinout and no free pin named …* | One pin is fixed with a signal, so the connector is a fixed pinout. Add the pin with that name, or fill it from the interface type. |
| A second interface does not go on a connector | The connector is full: *J01 cannot take another RS-422: its RS-422 ports RS422_1, RS422_2 are used by IF-010, IF-011*. The Inspector shows *J01: Full*. Use a second connector, or add pins. On a fixed pinout, name the pins of each port (`RS422_1_TX+`, `RS422_2_TX+` ...). To choose the port, use **Choose port…** in the Inspector of the interface ([generate harnesses](generate-harnesses.md#1-and-2-devices-interfaces-and-auto-filled-connectors)). |
| A signal typed differently (`canh` for `CANH`) | It is free text, and nothing connects to it. The note says *Did you mean CANH?* |
| A part with no gender in its description | The tool cannot check that the cable end fits. Set the gender on the card. |
| You cannot change a part of a released device | Start a new version first ([change a released harness](change-a-released-harness.md)). |

Next: [generate harnesses](generate-harnesses.md), [import data](import-data.md), [edit a wire](edit-a-wire.md), [enter the build data](enter-the-build-data.md)

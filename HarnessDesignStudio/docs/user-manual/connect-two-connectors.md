# Connect two connectors

This page tells you how to join a connector of one device to a connector of another device, pin by pin, from the signal names of the pins. Use it when you have the pinouts and want the harness to follow them.

**Example** (practice project): `harness-design-studio new practice --template splice-from-connection` makes a finished example. The connection L1 joins pin 1 of PCDU1-J01 to pins 1 and 2 of OBC1-J01, and pin 2 to pins 3 and 4 (two junctions). The connection L2 pairs the four data pins by name. The harness W001, made from L1, has the splices W001-X1 and W001-X2 ([splices](splices.md)). After `export`, `outputs/system/connections.csv` lists the pairs.

## Contents

- [When to connect connectors](#when-to-connect-connectors)
- [Before you start](#before-you-start)
- [1. Link the connectors](#1-link-the-connectors)
- [Pick up a cable and plug it in](#pick-up-a-cable-and-plug-it-in)
- [2. How the pairs are proposed](#2-how-the-pairs-are-proposed)
- [Pins named after a device](#pins-named-after-a-device-since-440)
- [3. Look at the pairs and change them](#3-look-at-the-pairs-and-change-them)
- [Pair by pin number and paste a pairing](#pair-by-pin-number-and-paste-a-pairing)
- [What a pin is for: power, return and ground](#what-a-pin-is-for-power-return-and-ground)
- [4. See your connections](#4-see-your-connections)
- [5. Check my connections](#5-check-my-connections)
- [6. Create the harness](#6-create-the-harness)
- [A junction: one pin to several](#a-junction-one-pin-to-several-since-500)
- [7. Hand over the connection list](#7-hand-over-the-connection-list)
- [Change, rename or delete a connection](#change-rename-or-delete-a-connection)
- [Connect in one click: Quick mode](#connect-in-one-click-quick-mode)
- [Connect on the command line (since 5.2.0)](#connect-on-the-command-line-since-520)
- [What the program never does](#what-the-program-never-does)
- [Common mistakes](#common-mistakes)

## When to connect connectors

- **Connect connectors** when you know the signal on each pin (a supplier pinout or your own table) and the harness must follow it. You get one wire for each pair of pins, and the tool reports a pin left over, two outputs on one wire or power with no return.
- **Use an interface and Generate** when you know only *what* to connect (an RS-422 link, a power supply) and the tool must select the pins ([draw the design](draw-the-design.md), [generate harnesses](generate-harnesses.md)). In the app: **Edit > Connect with an interface type…**.

You can use the two ways in one project.

## Before you start

- You need two devices. Each device needs the connector to join, with a signal name on each pin that you use. Enter them in the **Devices** tab ([define a device](define-a-device.md)) or load them from a spreadsheet ([define a device](define-a-device.md#take-the-pinout-from-a-spreadsheet)). The tool never proposes or asks about a pin with no signal.
- The example on this page: a computer `OBC` with the connector `OBC-J01` (pins 1 to 4: `TX+`, `TX-`, `RX+`, `RX-`) and a reaction wheel `RW1` with `RW1-J02` (the same four names). These are example data.
- The steps work in all three roles. In the Systems engineer role the tree and the Inspector are closed: click **Show panels** in the top bar to open them.

## 1. Link the connectors

Open the window **Link connectors** in one of these ways:

- **Edit > Link connectors…** (Ctrl+Shift+K).
- The **Connect** button above the diagram, or the key **C**. Click the first device, then the second device.
- Right-click the group **Connections** in the project tree, then **Link connectors…**. Or right-click a device on the diagram, then **Link connectors from here…**.
- Drag a cable from a port to a port ([Pick up a cable and plug it in](#pick-up-a-cable-and-plug-it-in)). The window opens with the two connectors filled in.

![The window Link connectors: OBC and RW1 with their connectors OBC-J01 and RW1-J02, four pairs proposed (TX+ with RX+, TX- with RX-, RX+ with TX+, RX- with TX-), the roles Signal, the buttons Add a connector…, Pair by pin number and Paste a pairing…, and the line Every pin that has a signal is paired](../img/link-connectors-window.png)

1. Select the **First device** and its **Connector**. Then select the **Second device** and its connector. The two devices must be different.
2. Examine the table **Pairs of pins**: the pin, the signal and the role on each connector.
3. Optional: type a **Name**. With no name, the connection gets the names of its two connectors, for example `OBC-J01 - RW1-J02`.
4. Click **Link connectors**. The connection is one undo step (Ctrl+Z).

Limits:

- A connector can be in many connections. A pin can be in one connection only. In that connection, one pin can pair with many pins ([a junction](#a-junction-one-pin-to-several-since-500)).
- The window refuses, with the reason, a connector that has the cable plug of a harness on it, and a pin that an interface uses (Generate wires that pin).

## Pick up a cable and plug it in

On the diagram, you can take a cable at one device and put it down at another device. This works in each role and mode, with the Select tool (not the Connect tool), at a zoom of about 45 % or more. At a smaller zoom the devices have no ports: zoom in, or press **F**.

**Ports:**

- In **Expert** mode, each connector has a port: a small square on the edge of the device card.
- In **Guided** mode and in Quick mode, the card has one port for the device. The tool selects the connectors, as it does when you click two devices.
- The tooltip of a port shows the connector, its kind and its free pins. A small ring at each end of a connection line is its plug.

**Take a cable:**

1. Push the mouse button on a port and drag. A cable follows the pointer. The devices and ports that can take it light up.
2. Follow the status bar: *Drop on a port to connect, on a device to let the tool choose. Esc to cancel.* Near a port, the plug snaps to it. Near the edge, the window scrolls.

**Put the cable down:**

| Where | Result |
| --- | --- |
| On a port | Quick mode: the tool connects the two connectors at once (the message *Connected A and B.* has **Undo** and **Edit pairs**). Other modes: the window **Link connectors** opens with the two connectors filled in. |
| On a device, not on a port | The tool selects the connector of that device whose signal names fit best, then continues as above. |
| On empty ground | You get a **cable with a loose end**: a harness drawn by hand (not a connection), with one end in the port and one end marked *open end*. The tool saves it with the project. **Undo** removes it. In Guided and Quick mode, it goes into the first connector of the device that has no cable. Next steps: [build a harness by hand](build-a-harness-by-hand.md#a-cable-with-a-loose-end). |
| On a port that cannot take it | A message tells why (a connector of the same device, no free pin, a cable plug of a harness on it). Nothing changes. |

**Esc** while you hold the cable makes nothing.

**Move one end of a connection:**

1. Push on the plug at one end of a connection line and drag. The connection shows as a faint ghost.
2. Put the end down on another port or device. The connection (same ID, same name) moves in one undo step. The tool pairs the pins again: by signal name, else by pin number, else none.
3. If you put the end down on empty ground, it waits there (not saved). Drag it to a port, or click it and then a port. A click on empty ground, **Esc** or a save drops it.

- **Esc** during the drag keeps the connection where it was.
- You cannot move a connection that a harness was made from (delete that harness first) or a locked connection. A message tells why.
- On a port that has a connection, a drag from the **inner** half of the square starts a new cable. The plug on the line, just outside the card, picks up the end of the connection.

A drag on the card, a label, a line or empty ground does what it did before (move or select). A click on a port selects its device.

## 2. How the pairs are proposed

The tool reads the **signal names** of the pins. It never pairs by position. Case does not matter.

| Rule | Example |
| --- | --- |
| The same name pairs with the same name. | `PWR` with `PWR`, `RTN` with `RTN`, `CANH` with `CANH`. |
| Transmit pairs with receive (the two ends of one line). | `TX` with `RX`, `TXD` with `RXD`, `TX+` with `RX+`, `TX-` with `RX-`, `TXP` with `RXP`, `TXN` with `RXN`. In the picture, pin 1 (`TX+`) of the computer pairs with pin 3 (`RX+`) of the wheel. |
| Two equal transmit names do not pair. | `TX` and `TX`, or `MOSI` and `MOSI`, look like transmit to transmit. The notes tell you. If the names are from the point of view of the other device, pair the pins yourself. The same applies to two equal receive names. |
| The directions must fit. | A direction set on a pin (*in*, *out* or *bidirectional*, [define a device](define-a-device.md#take-the-pinout-from-a-spreadsheet)) decides first, also for equal names: `TX` *out* pairs with `TX` *in*. With no direction on the pin, the interface type gives the direction. An output pairs with an input, with a bidirectional pin or with a pin that has no direction. Two outputs or two inputs do not pair. |
| A pin is used once. | The tool does not offer a pin that another connection pairs or that an interface uses. The notes tell you. |
| A pin with no counterpart is left out and listed. | *Not paired on OBC-J01: 4.* A pin with no signal, or with the role Spare, is not listed. |

The proposal is the same each time for the same pins. The tool saves nothing until you click **Link connectors**.

### Pins named after a device (since 4.4.0)

One connector can hold the lines to many devices, with pin names that start with the device name. Example: the computer OBC1 has `TTC1_TX`, `TTC1_RX`, `TTC1_PPS` for the transceiver TTC1 and `TTC2_TX`, `TTC2_RX`, `TTC2_PPS` for TTC2. Each transceiver has `TX`, `RX`, `PPS`.

**With the setting off**, `TTC1_TX` pairs with `RX`, but the tool does not know which device the prefix names. A connection from OBC1 to **TTC2** then gets the pins of TTC1 (`TTC1_TX=RX`, `TTC1_RX=TX`).

**With the setting on**, the tool reads the device name in the pin name before it pairs. To set it:

- **Settings > Project**, tick **Signal names name the far device**, or
- `harness-design-studio config DIR --far-device-names on`.

How a name names a device: [generate harnesses](generate-harnesses.md#ports-named-after-the-far-device-since-440).

In a connection from OBC1 to TTC2:

- `TTC2_TX` is read as `TX`.
- A name of OBC1 itself (`OBC1_TX`), or a name that is not a device name, stays as it is.
- The tool does not offer the pins that name a third device. The window tells you under the table:

```
Pins 1, 2 and 3 of OBC1-J01 name device TTC1, so they are not offered in a link to TTC2 (Settings > Project: Signal names name the far device).
```

So OBC1 to TTC2 gets `TTC2_TX=RX, TTC2_RX=TX, TTC2_PPS=PPS` in each order (with `OBC1_RX` and `OBC1_TX` on TTC2: `TTC2_TX=OBC1_RX`, `TTC2_RX=OBC1_TX`). The pins keep their names. If you pair a pin of a third device by hand, *Check my connections* reports it.

## 3. Look at the pairs and change them

- **Change pair:** select a row, select another pin on one side under the table, click **Change pair**.
- **Add pair:** select a pin on each side, click **Add pair**.
- **Remove pair:** select a row, click **Remove pair**.

The window refuses only three things, with the reason under the table: a pin that another connection pairs, no pair, and the same device two times. **Link connectors** stays off until you correct it.

Under the table, the window also shows what looks wrong (the review of [step 5](#5-check-my-connections)). You can make the connection all the same.

## Pair by pin number and paste a pairing

The tool cannot propose pairs for pins with no signal names (for example, a new connector). Use these three buttons in the window. Each button shows a proposal and waits for you.

| Button | What it does |
| --- | --- |
| **Add a connector…** (under each device) | Adds a connector when the device has none (*Device … has no connector yet. Press Add a connector under it.*) or has the wrong one. Select the family, the pins and the gender, and optionally a name. The pins are `1` to `N`, with no signal names. The connector is made in the same undo step as the connection, and not at all if you cancel. Not available when you edit the pairs of a connection that exists. |
| **Pair by pin number** | Pairs pin 1 with pin 1, pin 2 with pin 2, and so on (the same pin number or name, case ignored). It lists the pins with no partner. |
| **Paste a pairing…** | Reads two columns from a table: a pin of the first connector, a tab, a pin of the second connector. One line is one pair. The tool skips a heading line and more columns. Commas, semicolons and spaces also work. It names and skips a line it cannot use (a pin that does not exist, a pin used two times). |

1. Examine the proposal in the box under the buttons.
2. Click **Accept the pairs** (nothing is paired before) or **Discard**. Accepted pairs are added to the table; they do not replace it.
3. Click **Link connectors**.

A change of device or connector removes a proposal that waits.

## What a pin is for: power, return and ground

Each pin has a **role**. Set it with **Role (first)** and **Role (second)**. **Automatic** takes the role from the signal name. Set the role yourself when the name does not tell it, for example a heater return named `HTR-`.

| Role | Meaning |
| --- | --- |
| **Power** | The pin supplies power. A signal of a power interface type, such as `PWR`, is power. |
| **Return** | The current of a signal or of the power comes back on this line. A pin named `RTN` is a return. |
| **Ground** | The common reference, usually the structure of the spacecraft. A pin named `GND` is ground. |
| **Signal ground** | The ground reference of a signal interface (SGND). A person or an import sets it; the tool never takes it from a pin name. The checks of connections read it as ground. |
| **Signal** | A data or control line. Each other named pin is a signal. |
| **Shield** | The screen of a cable. |
| **Spare** | A pin that is not used. The review does not ask about it or report it as not paired. |

A power pair with no return pair on the same connection is reported (*Check my connections*). The roles are saved on the pins of the devices, so each connection that uses the pin has the same role.

## 4. See your connections

- **On the diagram:** a connection is a dash-dotted line (an interface is a solid line). The label shows the two connectors and what the pairs carry, for example *Ethernet or RS-422, 4 wires* (two interface types with the same signals) or *CAN, 2 wires*.
- **In the project tree:** the group **Connections** lists them. Double-click one to edit its pairs. Right-click for the actions. The tooltip shows the pairs, the harness (or *No harness yet.*) and the result of the check.
- **Edit > Selected connection:** **Edit the pairs…**, **Rename…**, **Create harness**, **Show the harness**, **Delete connection**. The right-click menu of a line has the same entries. A disabled entry tells why.
- **The connectors at the ends:** in Expert mode, or in Guided mode with **View > Show connectors on connections** ticked, a box at each end names the connector and its paired pins, for example `J01` and `4 of 5 pins`.
- **The harness:** when a harness was made from the connection, the tooltip has a row **Path**, for example `OBC-J01 - W001-P1 - W001-P2 - RW1-J02`. **Show the harness** opens the Harness tab on it.

![The diagram in Guided mode with View > Show connectors on connections ticked: the connection L1 between OBC-J01 and RW1-J02 has a box at each end, J01 with 4 of 5 pins and J02 with 4 of 5 pins](../img/connections-ends.png)

![The diagram in Expert mode with two connections drawn as dash-dotted lines, OBC-J01 to RW1-J02 (Ethernet or RS-422, 4 wires) and PCDU-J01 to RW1-J01 (Primary power or Secondary power, 2 wires), and the project tree with its group Connections listing L1 and L2](../img/connections-diagram.png)

## 5. Check my connections

**Design > Check my connections** reviews each connection and **changes nothing**.

It opens the Problems panel, filtered to **Connections**, and says *Every connection looks fine.* or the number of things to look at. **Show** on a card goes to the connection ([read and fix problems](read-and-fix-problems.md)).

Four design rules read connections ([`RULES.md`](../RULES.md)):

| Rule | Kind | What it finds | What to do |
| --- | --- | --- | --- |
| `link-unpaired` | warning (waivable) | A pin with a signal that no pair uses. | Pair the pin, or set its role to Spare. |
| `link-direction` | error | Two outputs or two inputs on one pair. A direction set on a pin decides before the interface type, also for analog, discrete, LVDS, pyro and I2C clock signals (otherwise not checked). | Pair the pin with one that fits, or correct the signal or the direction. |
| `link-signal-mismatch` | warning (waivable) | A pair whose signal names differ and are not the two ends of one line, or a pin with no name. | Check the pairing, or rename a signal. |
| `link-power-return` | warning (waivable) | A power pair and no return pair on the same connection. | Pair the return pin, or set its role to Return. |

With **Signal names name the far device** on, the review reads the names the same way as the proposal:

- `link-signal-mismatch` compares the names after it removes the device name, so `TTC2_PPS` and `PPS` match in a connection to TTC2. It reports a pin that names a third device: *Link L1 pairs pin 1 of OBC1-J01 with pin 2 of TTC2-J01, but TTC1_TX names unit TTC1, not TTC2. Pair it in a link to TTC1, or rename the pin.*
- `link-unpaired` reports a pin of a third device that no connection pairs: *Pin 3 of OBC1-J01 is named TTC1_PPS (unit TTC1) but no link pairs it. Link OBC1-J01 to a connector of TTC1, or set its role to Spare if it is not used.*
- A connection made before you set it on shows these findings. Delete it and connect again to get the new proposal.

*Check my connections* reads the pairing only. It does not check a current ([step 6](#6-create-the-harness)).

The integrity checks also report, as errors, what cannot be correct: a connector or pin that does not exist, a pin in two connections, two connectors on one device.

## 6. Create the harness

A connection tells which pins go together. It is not a harness. To make the harness:

1. Click **Create harness**: in **Edit > Selected connection**, in the project tree, or on the Next step page (which shows it when there is a connection, no harness and no interface).
2. Read the window: *This adds the harness … with 2 cable connectors and 4 wires, one wire for each pair of OBC-J01 - RW1-J02.* Lengths, gauges and colours stay empty until you enter them.
3. Click **Create harness**. The harness is one undo step, and the Harness tab opens on it.
4. Enter the lengths, gauges and colours in **Edit wire** ([edit a wire](edit-a-wire.md), [enter the build data](enter-the-build-data.md)).

If you cannot click **Create harness**, it tells you why: no pairs, a harness already made, or a junction and no splice part in the library. A connection whose harness is released is locked with it ([change a released harness](change-a-released-harness.md)).

The harness is yours. **Generate** does not change it. The tool checks, lists, exports and releases it as the other harnesses ([build a harness by hand](build-a-harness-by-hand.md#what-generate-does-with-it)).

**Currents.** The wires have no interface, so their current comes from the device pins ([the current of a pin](define-a-device.md#the-current-of-a-pin-since-500)):

- When each pin at the ends of a net states its current and the currents add up, `current-over-wire`, `bundle-current` and `current-over-contact` run. The Splices list and `explain DIR WIRE` show the currents.
- Otherwise these checks do not run, and the Checks area says so: *Current, voltage-drop and bundle checks did not run for 4 wire(s) of harness W003: they have no interface to take a current from*.
- The voltage drop of these wires is never checked (*Voltage drop was not checked for … wire(s) without an interface type to count the conductors of*).

**Other checks on the harness.** A wire that you add and that the connection does not pair is an error of the verifier. Three design rules read the wires through the device pins at their ends:

| Rule | Kind | What it finds | What to do |
| --- | --- | --- | --- |
| `pair-untwisted` (*Twisted pairs*) | warning | The two wires of a pair, for example `TX+` and `TX-`, are not twisted together. | Select the two wires and use **Group wires** ([edit a wire](edit-a-wire.md#6-twist-or-shield-wires-together)). |
| `signal-unshielded` (*Shielded signals*) | warning | Each interface type that has the signal shields it (RS-422 shields each pair), and the wire is in no shield. | For an RS-422 pair, one **Shielded pair** answers both warnings. |
| `level-conflict` (*Signal levels*) | error; you can accept it as a deviation | A wire joins two pins whose **Level** ([define a device](define-a-device.md#take-the-pinout-from-a-spreadsheet)) is a pair in `config/segregation.json` `level_pairs_to_separate`. The list is empty in a new project, so a note says that the levels were not checked. | Move the wire. |

Example: an RS-422 harness of four wires with no group gives two *Twisted pairs* and four *Shielded signals* warnings (`harness-design-studio drc DIR`; what each rule read: `explain DIR --all --out FOLDER`).

### A junction: one pin to several (since 5.0.0)

A **junction** is one line split over many contacts, or many lines joined into one.

1. Pair the one pin with each of the other pins by hand: click **Add pair** again with the same pin. (The proposal pairs each pin one time only.)
2. The window names the junction under the table: *Pin 1 of PCDU1-J01 is joined to pins 1, 2 and 3 of OBC1-J01 (a junction); the harness made from the link joins them in a splice.*
3. When many pins of each side meet in one junction, pair each pin of one side with each pin of the other side. A missing pair, or a pair given two times in a junction, is an error, and the tool makes no harness from it.

The same pair given two times outside a junction is a **parallel pair**: two wires between the same two pins.

To make the harness of a connection with a junction:

1. Add a part of the category `splice` to your library first. The tool supplies none ([splices](splices.md#before-you-start)).
2. Click **Create harness** and select the **Splice part**.
3. The harness gets one splice of that part for each junction (`W003-X1`, `W003-X2` …), with a wire from each pin of the junction to the splice. A parallel pair gets two wires on the same two cable pins; *Several wires on one pin* (`pin-shared`) reports them.

- You cannot add or delete a splice by hand in this harness: the connection owns its pins.
- The *Splices* list of the Harness tab shows the splices. When the device pins state their currents, it also shows the currents of each net and if they add up.
- Where the splice is along the harness is the routing that you draw ([branching harnesses](branching-harnesses.md#branch-points-and-segments)).
- A tool older than 5.0.0 reads such a connection as an error (a pin in two pairs). Update the tool of all the team at the same time.

## 7. Hand over the connection list

The connection list is an output of its own. It needs no harness.

1. Click **Export…** (Ctrl+E), or **Export the connection list…** in the empty Outputs area. A project that was never saved first asks where to save it.
2. The tool writes `system/connections.csv` and `system/connections.xlsx` in the folder `outputs` next to the project.

On the command line: `harness-design-studio export DIR`. Run `generate` first only if the project also has interfaces.

| File | Contents |
| --- | --- |
| `connections.csv` | One row for each pair of pins: the connection, the name, then for each end the device, connector, pin, signal and role; then the interface type of the pair (*CAN*; *RS-422 or Ethernet* when two fit equally; empty when none fits), the harness made from the connection, and its note. |
| `connections.xlsx` | The same rows on a sheet to print or send, a **Summary** with one line for each connection (*Pairs*, *Carries*, for example *CAN, 2 wires*) and the stamp of the design. |

- `system/block_diagram` and `system/traceability.csv` also show the connections.
- The tool writes the files only for a project that has connections. Columns and rules: [`OUTPUTS.md`](../OUTPUTS.md#connection-list-systemconnectionscsv-and-xlsx).

## Change, rename or delete a connection

- **Edit the pairs…** opens the same window with the connectors fixed. Change the pairs and the roles, then click **Save the pairs**. To use other connectors, delete the connection and link again.
- **Rename…** asks for a name. An empty name removes the name.
- **Delete connection** removes the connection. A harness made from it stays and is yours. When you delete a device, you delete its connections.
- When you change the pairs, a harness already made from the connection does **not** change. Edit its wires in **Edit wire**.
- In the **Devices** tab, you cannot delete or rename a pin that a connection pairs. Change the connection first.

## Connect in one click: Quick mode

With **Quick mode** on ([choose your role](choose-your-role.md)), **Connect** does not open the window **Link connectors**. The tool makes the connection at once, in **one undo step**. Do one of these:

- Click **Connect**, then the first device, then the second device.
- Press Ctrl+Shift+K when the project has exactly two devices.
- Drag a cable from a port to a port or a device ([Pick up a cable and plug it in](#pick-up-a-cable-and-plug-it-in)).

What the tool does:

1. A device with no connector gets a starter connector (a 9-pin D-sub) in the same step.
2. It selects the two connectors whose signal names fit best. With no signal names, it selects the first free connectors.
3. It pairs the pins by signal name ([section 2](#2-how-the-pairs-are-proposed)). If no name fits, by pin number. If no number fits, it pairs **no pin**. A connection with no pairs is correct: it shows on the diagram and in the connection list.
4. It uses only pins that no other connection uses. It sets no length, gauge or colour.
5. The message *Connected A and B.* tells how the pins were paired. It has **Undo** and **Edit pairs**. **Edit pairs** opens the window of [step 3](#3-look-at-the-pairs-and-change-them).

## Connect on the command line (since 5.2.0)

`harness-design-studio import-connections DIR FILE` adds connections from a table. One row is one pair:

```
From connector,From pin,To connector,To pin,Connection
OBC1-J01,1,RW1-J02,1,Wheel data
OBC1-J01,2,RW1-J02,2,Wheel data
```

- The rows of one pair of connectors (and one name in *Connection*) are one connection. A pin can stand in several rows: that is a junction or a parallel pair, as in the Link window.
- The command checks every row as the Link window does. A row with a problem stops the import, and nothing is changed (exit 1).
- `--create-harness` also makes the harness of each connection, as **Create harness** does. A connection with a junction needs `--splice-part PART`, a part of category `splice`.
- `--dry-run` shows the rows and changes nothing. The import has no import record.
- A harness drawn by hand, its wires, splices, loose ends and joins stay edits of the app ([script the tool](script-the-tool.md#devices-connections-and-the-known-limit)).

## What the program never does

- It never makes a harness or saves a pairing by itself. You click **Create harness** or **Link connectors**.
- It never changes your pinout. **Generate** keeps your pins and signals.
- It never sets a length, a gauge or a colour.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| No pairs are proposed. | The pins have no signal names, the names have no counterpart (`SIGNAL-A` and `SIGNAL-B`), or another connection pairs the pins. Name the pins in the **Devices** tab, or add the pairs by hand. |
| The two devices are the same. | A connection joins two different devices. Select another second device. |
| A device has no connector. | The window says *Device … has no connector yet. Press Add a connector under it.* Click **Add a connector…**, or add one in the **Devices** tab. |
| **Create harness** does nothing. | Read the reason at the button: no pairs, or a harness already made. Open that harness, or delete it first. |
| Power is reported with no return. | Pair the `RTN` pin, or set the role of the return pin to **Return**. |
| You cannot find the interface-first way. | **Edit > Connect with an interface type…**, or the arrow next to the **Connect** button. The Systems engineer and AIT engineer roles do not list it in the menu; use **Search** (Ctrl+K). |

Next: [Enter the build data](enter-the-build-data.md), [edit a wire](edit-a-wire.md), [read and fix problems](read-and-fix-problems.md)

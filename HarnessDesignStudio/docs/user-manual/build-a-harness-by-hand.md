# Build a harness by hand

This page is for the person who makes a harness without interfaces and without Generate. It tells you how to make the harness, add its connectors, set its pins and draw its wires. After that, the harness is like all other harnesses: the tool checks it, draws it and lists it, and you can review and release it.

**Examples** (practice projects): `harness-design-studio new practice --template splice-by-hand` makes a finished harness drawn by hand, *Power Y* (W001): a plug on each of three device connectors, and six wires through two splices. The pin directions agree, so the rule `wire-direction` finds nothing. `--template loose-cable-end` makes a finished example of [a cable with a loose end](#a-cable-with-a-loose-end): the *Bench cable* W002 from the port OBC1-J03, with two loose ends. `release` blocks it until you give a reason with `--accept-loose-ends`.

> The steps in the app come from the code of the program and its tests (GUI, not run).

## Contents

- [When to build by hand](#when-to-build-by-hand)
- [Before you start](#before-you-start)
- [1. Start with nothing](#1-start-with-nothing)
- [2. Make the harness](#2-make-the-harness)
- [3. Add its connectors](#3-add-its-connectors)
- [4. Say what each pin does](#4-say-what-each-pin-does)
- [Change a connector and its pins](#change-a-connector-and-its-pins)
- [5. Draw the wires](#5-draw-the-wires)
- [6. Check, list and release](#6-check-list-and-release)
- [A cable with a loose end](#a-cable-with-a-loose-end)
- [What Generate does with it](#what-generate-does-with-it)
- [Common mistakes](#common-mistakes)

## When to build by hand

- You design a harness for which there are no devices and interfaces yet (a test cable, a heater harness, a breakout).
- You describe a harness that exists, and you want its build workbook and its lists.
- You want the full design in the tool, from an empty project, before an interface table exists.

If devices and interfaces describe the system, let Generate make the harnesses ([generate harnesses](generate-harnesses.md)). Then change what you need with [edit a wire](edit-a-wire.md).

## Before you start

- A project is open. To start a new one, see [step 1](#1-start-with-nothing).
- The **parts library** has the connector parts that you need. An empty project has the starter parts. To add your own parts, use **New part…** in the **Devices** tab, or import a parts list ([import data](import-data.md)).
- Do not add connectors by hand to a harness that Generate made. Generate replaces its connectors. Build by hand only in a harness that you made with **New harness…**.

## 1. Start with nothing

1. Choose **File > New project…**.
2. Choose an empty folder and type a name.
3. In **Start from**, keep **Empty project**. Press **Create project**.
4. Choose **Drawings** on the rail (Ctrl+2). The **Harness** tab says *No harnesses yet* and shows the button **New harness…**.

In the Systems engineer role, the rail does not list **Drawings** and the **Edit** menu does not list **New harness…**. Use **Go > Go to Harness** (Ctrl+2) to open the area. In an empty project, the Next step page shows *or make a harness by hand* with the button **New harness…**. Ctrl+Shift+H and the command palette (Ctrl+K) also work in that role.

## 2. Make the harness

1. Press **New harness…** (or **Edit > New harness…**, Ctrl+Shift+H).
2. Type a name, for example `Heater harness`. The harness gets the next free ID of the naming pattern: `W001`, then `W002` ([naming and title block](naming-and-title-block.md)).
3. The empty harness opens, and the **Connectors** tab opens beside the drawing.

The harness is a draft. Undo (Ctrl+Z) removes it.

## 3. Add its connectors

1. In the **Connectors** tab, go to **Add connector**.
2. In **Part**, choose a connector part of the library. The connector gets the pins `1` to the pin count of the part. It gets its gender from the description of the part.
3. In **Plugs into**, choose the device connector that the new connector mates with. For a connector that plugs into no device, choose *nothing (free-standing)*.
4. In **Name**, type a name, or leave it empty. If it is empty, the tool uses the next free name (`P1`, `P2`, …).
5. In **Pins**, type the pin names with commas between them (`A1, A2, B1`), or leave it empty.
6. Press **Add connector**.
7. Add the second connector in the same way.

Each connector gets an ID of the naming pattern (`W001-P1`).

If you choose a device connector in **Plugs into**, the tool copies these items from it:

- the mating part from the library (if there is none, the same part);
- the opposite gender and the keying;
- all the pins, with their function, contact size, termination and cable contact.

Fill in **Pins** for a part that has no pin count, or to give the pins your own names.

## 4. Say what each pin does

1. Under **Pin of a connector**, choose the connector and the pin.
2. Type a **Function** in your own words, for example `HEATER +`.
3. Choose the **Termination**: crimp, solder or *not said*.
4. Type a **Contact size** and choose a **Contact**.
5. Press **Set pin**.

- The function and the termination show in the pinout tables. The labels print the function.
- **Contact** is a part of the library with the category *contact*. It is the contact that the wire uses on this pin. It shows as `Contact` in the pinout tables and in the build workbook.
- **Contact for all pins of this connector** gives the contact in **Contact** to all pins of the connector, in one undo step.
- The crimp tool is a property of the contact part, not of the pin ([enter the build data](enter-the-build-data.md)).
- On a connector of a harness that Generate made, these controls are off. There, you set the contact on the pin of the device.
- A cable pin can have no signal of its own. Then `pinouts.csv` shows the signal and the interface of the wires that end on it. If the values are different, the tool sorts them and joins them with `;`.

**Delete connector** removes the selected connector if it has no wires. If it has wires, the form names them. Delete the wires first.

## Change a connector and its pins

You can change all the values that you set when you added a connector.

1. In the **Connectors** tab, go to **Edit connector** and choose the connector.
2. Change the fields (see the list below).
3. Press **Apply to connector**. This is one undo step. If a value is wrong, a message shows under the form and nothing changes.

The fields:

- **Part**: another connector part of the library. If the description of the part says male or female, **Gender** changes to agree with it. Correct it if it is wrong. The pins do not change. A part can have a different number of pins. Then a line under the fields says so, for example *The part has 15 pins and the connector 9. Add or delete pins below.* The design rule **Mating halves** also shows it.
- **Gender**: male, female or *not said*. The design rule **Mating halves** (`mate-mismatch`) reads it. It finds two mated halves of the same gender, a different keying, or a different pin count.
- **Keying**: the key or the coding, in words.
- **Name**: the name in the harness (`P1`). Two connectors of one harness cannot have the same name.

**The pins.** Under **Pin of a connector**, the pin form also has these fields:

- **Signal**: what the pin carries. The pinout prints it.
- **Role**: power, return, ground, signal, shield or spare. The tool keeps it in the file. On a cable pin, the tool does not calculate anything from it.
- **Pin ID** with **Add pin**: adds pins. Type several IDs with commas between them. The pin count of the part is the maximum.
- **Rename pin**: the wires on the pin stay on it.
- **Delete pin**: if a wire uses the pin, the tool does not delete it and names the wires.

**A connector of a harness that Generate made.** You can change only some values of it. The **Connectors** tab says that Generate made the harness, and you cannot add a connector. You can set these values:

- **Part**, **Gender** and **Keying** of the connector;
- **Signal**, **Role**, **Function**, **Termination** and **Contact size** of its pins.

After such a change, the connector is yours. Generate keeps the part, the gender, the keying and those pin values, as it keeps the gauge of a locked wire. The tab then says *Edited by you* and shows the button **Give back to Generate**. After that button, the next Generate takes all the values from the device again.

Some items stay with the device, because the wires use them. These items are the name of the connector, its pins (their IDs and their number) and the contact of each pin. To add, rename or delete a pin, change the device in the **Devices** tab. If the device connector is removed, Generate names the edited connector in the warning `locked_data_lost`.

## 5. Draw the wires

Draw the wires as in [edit a wire](edit-a-wire.md), section 4:

1. In the **Edit wire** tab, go to **New wire**.
2. Choose the connector and the pin at each end.
3. Type a signal name.
4. Press **Add wire**.

Then set the gauge, the type, the colour and the length, or twist wires together ([edit a wire](edit-a-wire.md), sections 2 and 6).

![The Drawings area with a harness made by hand: the drawing of its two connectors and three wires, the pin and wire tables, and the Connectors tab on the right.](../img/connectors-tab.png)

## 6. Check, list and release

**The checks.** **Checks** shows the design checks. A harness made by hand has no interface. Thus the checks that need an interface (for example the current of a link) cannot run on its wires. A note tells you that the current, voltage-drop and bundle checks did not run for those wires. The other checks apply. If you set no gauge, the gauge stays *pending*: the tool does not select a gauge for you.

**The electrical checks of the wires that you drew.** Your wires have no interface type. Thus four design rules read the device pins at the ends of your wires ([`RULES.md`](../RULES.md)):

| Rule | Severity | What it finds |
| --- | --- | --- |
| *Twisted pairs* (`pair-untwisted`) | warning | Two of your wires carry the two signals of a pair between the same two connectors. No twisted pair, shielded pair or quad holds them together. The tool finds a pair from the interface types that have those signals (`TX+` and `TX-`). It also finds a pair from names that are different only by `+`/`-`, `P`/`N` or `H`/`L`. |
| *Shielded signals* (`signal-unshielded`) | warning | A wire carries a signal, and all interface types with that signal shield it (for example, RS-422 shields each pair). The wire is in no shield. A twisted pair is not a shield. |
| *Signal levels* (`level-conflict`) | error | A wire joins two device pins whose **Level** values are a pair that your project keeps apart. Wires joined on one pin or at a splice count as one wire. |
| *Directions of drawn wires* (`wire-direction`) | error | Your wires join two outputs, or only inputs. The tool reads the **Direction** of the device pins. If a pin has no direction, it reads the interface types of its signal. |

- *Signal levels*: you write the list of pairs in the setting *Signal levels kept apart* (`segregation.level_pairs_to_separate` in `config/segregation.json`). In a new project the list is empty. Until you fill it in, the rule finds nothing, and a note says that the levels were not checked. If a level shifter joins two such levels, accept the finding as a deviation ([override a value and keep a history](override-and-keep-a-history.md#5-accept-an-error-as-a-deviation)).
- *Directions of drawn wires*: the rule does not examine a wire with a loose end (an end that plugs into no device). A note names the wires whose pins have no direction.
- To correct the first two findings, use **Group** in the **Edit wire** tab ([edit a wire](edit-a-wire.md#6-twist-or-shield-wires-together)). To correct the last two, move the wire to a pin that agrees. Or correct the level or the direction of the pin in the **Devices** tab.

**Strip lengths and accessories.** Enter them as for all harnesses ([enter the build data](enter-the-build-data.md)):

- the strip lengths in the **Edit wire** tab;
- the sleeving, heat shrink, labels and backshells in the **Accessories** tab.

`harness-design-studio import-build-data` can read the contacts of this harness from a table.

**The outputs.** As for all harnesses, the export writes the build workbook, the wire list, the pinouts, the bill of materials, the labels and the tests. It writes the drawings only if you ask for them ([export the outputs](export-the-outputs.md#5-the-pdf-drawings-optional)). `harness-design-studio verify DIR --outputs` compares the files with the design.

**A twisted pair in the bill of materials.** A wire part that is a twisted pair has `conductors` 2. The starter part `EX-WIRE-TWISTED-SHIELDED` has this value. The bill of materials and the mass then count the metres of the cable: the sum of the lengths of its wires, divided by 2. For your own pair parts, add a *Conductors* column to the parts import ([import data](import-data.md)).

**Review and release.** **Review**, **Release** and **New version…** work as for a harness that Generate made ([release a harness](release-a-harness.md)).

## A cable with a loose end

A cable can end in a **loose end**. A loose end is the far end of a cable drawn from a port: it has no connector part and plugs into nothing. It is a connector of the harness like the others, with these properties:

- the role *loose*;
- the placeholder part `TBD-CONNECTOR` (the part lists do not show it);
- the pins and wires that you drew: one wire from each pin of the port that has a signal. If no pin has a signal, one wire from each pin. The loose pins carry the same signal names.

**Make a loose end.** Each of these ways is one undo step. Each makes a new harness (*Cable 1*, *Cable 2* …) whose **Origin** in the inspector is *Drawn by hand*.

- On the diagram, press on a port and drag the cable to an empty area ([connect two connectors](connect-two-connectors.md#pick-up-a-cable-and-plug-it-in)).
- Without the mouse: select the device, choose **Edit > Cable ends > Leave a loose end…**, then choose the port.
- In Expert mode, right-click a connector of a device and choose **Leave a loose end from J01**.

**Where you see the loose end.**

- **On the diagram**: the end hangs on a line from its port. It shows as a plug with a dashed outline and the words *open end*. The tooltip says *Open end of W001 (Cable 1): no connector chosen yet.* The end moves with its device. Drag it to move it: only its position on the diagram changes, not the design. To put it back, right-click it and choose **Put the end back where the tool puts it**.
- **In the project tree**: it shows under its harness, with the chip *Open end*. Click it to select it.
- **In the inspector** (click the end): you see its harness, the origin of the harness and its pins. You also see *Connector part: TBD-CONNECTOR (loose end), Not chosen yet* and *Plugged into: Nothing: open end*. The inspector has the buttons **Rename**, **Use this part**, **Plug into…** and **Unplug**. The inspector also shows the **Origin** of each harness: *Interfaces (made by Generate)*, *Connection L1* or *Drawn by hand*.

**Decide the loose end.**

- **Plug it in.** Drag the end to a port. You can also drag it to a device: the tool then uses the connector whose pin names agree. Or press **Plug into…** in the inspector, or choose **Edit > Cable ends > Plug loose end into…**, and choose the port.
  - The tool pairs its pins with the pins of the port by signal name (TX with RX included), else by pin number.
  - If the names do not agree, the tool does not plug in the end and names the pins. Thus no pin is paired incorrectly without a message.
  - The diagram then shows the cable as a line between the two ports.
- **Give it a connector part.** Choose the part in the inspector and press **Use this part**. Or choose it in the **Connectors** tab of the **Harness** tab. The end becomes a usual cable connector that plugs into nothing.
- **Unplug a connector.** Use one of these: **Unplug** in the inspector, **Edit > Cable ends > Unplug a cable end…**, or the right-click menu of the device connector. A connector of a harness that you drew then becomes a loose end again. Its pins and wires stay, and its part changes back to `TBD-CONNECTOR`.
  - A harness made from a connection keeps its two ends plugged in. The menu item is grey, and its tooltip gives the reason.
  - The diagram does not show a cable that has no plugged-in end. The project tree still shows it.

Each of these actions is one undo step.

**What the other parts of the tool do with a loose end:**

- **Checks**: the design rule *Approved parts* says *N cable end(s) have no connector chosen yet (loose end)*. This is a decision that you must make, not a part to approve.
- **Build workbook**: a harness with a loose end gets a ninth check, *Ends not decided*. *Ready to build* stays *no* until you decide the end, also when all other items are complete.
- **Release**: the blocker `loose_end_unresolved` stops it ([release a harness](release-a-harness.md#optional-a-cable-with-a-loose-end)).
- **Written files**: they call the end an **open end**.
  - The part reads `TBD-CONNECTOR (loose end)`, and what it mates with reads `open end` (pinout table, drawing, build workbook).
  - The label reads `W009-P2 open end`.
  - The bill of materials has one line `(open end)` with the approval *to fill in* and the number of ends. It has no line for `TBD-CONNECTOR`.
  - The mass does not count the end and lists it as missing.
  - The tests at the end say `(open end)` and *test when the end is decided*.
  - The drawing shows the end with a dashed line. The Connectors sheet of the build workbook says *open end, to fill in*.
  - The full list is in [Outputs](../OUTPUTS.md#a-loose-cable-end).

**Branches.** A harness that you drew can have branches. A second cable from a port that the harness plugs into becomes a new leg of it. The **Routing** table in the **Harness** tab adds branch points and segments with their lengths. You can join two harnesses that you drew on one device connector into one harness. See [branching harnesses](branching-harnesses.md).

## What Generate does with it

Nothing. **Generate** does not change a harness that you made, its connectors or its wires. It does not report them as removed. To delete the harness, choose **More > Delete harness** in the **Harness** tab, or **Design > Delete harness…**. You can delete a draft or a harness in review.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| The **Connectors** tab says that Generate made the harness, and you cannot add a connector. | That harness takes its connectors from the design. Make a new harness with **New harness…**, or change the design. You can still edit a connector of it ([above](#change-a-connector-and-its-pins)). |
| **Name**, the pins or **Contact** are grey on a harness that Generate made. | They follow the device. Change them in the **Devices** tab. |
| You cannot draw a wire. | A wire joins two pins of the connectors of its harness. Add the connectors first. |
| A connector has no pins. | The pins come from the pin count of the part. A part without a pin count gives no pins. Type the pin names in **Pins**. |
| You cannot change a released harness. | A released harness is locked. Start a new version ([change a released harness](change-a-released-harness.md)). |

Next: [edit a wire](edit-a-wire.md), [enter the build data](enter-the-build-data.md), [export the outputs](export-the-outputs.md)

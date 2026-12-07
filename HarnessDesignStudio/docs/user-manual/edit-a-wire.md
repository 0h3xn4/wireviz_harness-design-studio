# Edit a wire

This page is for the person who changes the wires of a harness. It tells you how to change a wire after Generate made it: its gauge, type, colour, length, strip lengths, label and note. It also tells you how to draw a wire of your own and how to put several wires on one pin. Then it tells you how to twist or shield wires together and how to change such a group. Last, it tells you how to set the same values on many wires, and how to label the harness and its connectors. To change a connector of a harness or its pins, see [build a harness by hand](build-a-harness-by-hand.md#change-a-connector-and-its-pins).

**Examples** (practice projects): `harness-design-studio new practice --template splice-by-hand` makes six wires drawn by hand. Each has its gauge (AWG 22 to a splice, AWG 24 after it) and its colour (red or black); `--template overrides-and-deviations` makes a generated wire whose gauge is overridden with a reason (W002-001). The columns *Locked* and *Overrides* of the wire list show it.

> The steps in the app come from the code of the program and its tests (GUI, not run).

![The Drawings area with the Edit wire tab beside Why: wire W001-003 is selected and its gauge, type, colour and length are filled in](../img/edit-wire-tab.png)

*The **Edit wire** tab (on the right of the wire table) on the `flatsat` example. The window is 1760 pixels wide. In a narrower window, the form scrolls.*

To make a full harness yourself, with its own connectors, see [build a harness by hand](build-a-harness-by-hand.md).

## Contents

- [Before you start](#before-you-start)
- [1. Pick the wires](#1-pick-the-wires)
- [2. Change the fields](#2-change-the-fields)
- [3. Give a wire back to generation](#3-give-a-wire-back-to-generation)
- [What shows up in the outputs](#what-shows-up-in-the-outputs)
- [4. Draw a wire yourself](#4-draw-a-wire-yourself)
- [5. Several wires on one pin](#5-several-wires-on-one-pin)
- [6. Twist or shield wires together](#6-twist-or-shield-wires-together)
- [7. Labels on the harness and its connectors](#7-labels-on-the-harness-and-its-connectors)
- [8. Function and soldering](#8-function-and-soldering)
- [9. Change a group](#9-change-a-group)
- [10. Edit all wires](#10-edit-all-wires)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a generated project with a harness that is not released. A released harness is locked. To change it, start a new version first ([change a released harness](change-a-released-harness.md)).
- Generate makes the wires again each time that you press **Generate**. A value that you type for a wire stays. The other values follow the design.
- The tool sets **no gauge or colour of its own**. The tool keeps the value that you type.
- On a **generated** wire, a change of gauge, type, colour or length is an **override** and needs a **reason**. A **Reason** box shows when you change one of these values. **Apply** stays off until you fill it in. See [override a value and keep a history](override-and-keep-a-history.md).

## 1. Pick the wires

1. Choose **Drawings** on the rail (Ctrl+2), then the harness. In the Systems engineer role, the rail does not list **Drawings**: choose **Go > Go to Harness**.
2. Click a wire in the **Wires** table or on the drawing. To change several wires, select several rows (Ctrl+click or Shift+click).
3. Open the **Edit wire** tab beside **Why**. The tabs are **Why**, **Edit wire**, **Connectors** and **Accessories**.

The tab names the wire and the two pins that it joins. For several wires, it shows how many wires are selected. If a field is different between the wires, it is empty and shows *various*.

## 2. Change the fields

| Field | What it is | Does Generate keep it? |
| --- | --- | --- |
| **Gauge (AWG)** | A whole number, for example `22`. | Yes: the wire is locked. |
| **Type** | A wire part of the parts library of the project. | Yes: the wire is locked. |
| **Colour** | A colour of the IEC 60757 list (black, brown, red, ...), or your own text. The drawing shows a colour that the tool does not know in grey. | Yes: the wire is locked. |
| **Length (m)** | The length in metres, for example `1.5`. A comma is also correct. | Yes: the wire is locked. |
| **Strip A (mm)** | The insulation to strip at the **From** end, in millimetres, for example `6`. A comma is also correct. | Yes, always. It does not lock the wire. |
| **Strip B (mm)** | The same at the **To** end. | Yes, always. It does not lock the wire. |
| **Label** | The text that the wire labels print instead of the signal name. | Yes, always. |
| **Note** | Your remark. It shows in the wire list. | Yes, always. |

1. Change the fields that you need. Only these fields change. The other fields stay as they are on each selected wire.
2. Press **Apply** (or Ctrl+Enter). The change is one undo step (Ctrl+Z).

If a value is wrong, a message shows under the form and nothing changes. Examples of wrong values: a gauge that is not a whole number, a length that is not a number, or a type that is not a wire part.

**Strip lengths.**

- If **Strip A (mm)** or **Strip B (mm)** is different between the selected wires, it shows *various*. An empty field clears the value.
- **Apply strip lengths to all wires of this harness** gives all wires of the harness the two values in the fields. It says, for example, `Strip lengths changed on 4 of 4 wires of W001.` This is one undo step.
- The form also says: `Strip lengths do not lock the wire against Generate: they are always kept, like the note.`
- You can also read the strip lengths from a table ([enter the build data](enter-the-build-data.md)).

**Locked wires.**

- Gauge, type, colour and length lock the wire. The **Locked** column of the wire table shows it.
- On a generated wire, fill in the **Reason** box first. The **Locked** column then says *Overridden*, and the line under the fields names the values and the reason. Generate keeps the overridden values. The other values follow the design.
- A wire that was locked before the tool kept reasons says *Locked, no reason recorded*.
- A label, a note or a strip length does not lock the wire.

## 3. Give a wire back to generation

1. Select the wires.
2. Press **Reset to generated**.

- The wires are unlocked, and the tool forgets their overrides. The next **Generate** sets their gauge, type, colour and length from the design again. With placeholder values, the gauge is *pending* again.
- The label and the note stay.
- To give back one value only, use `override … --clear` ([override a value and keep a history](override-and-keep-a-history.md#3-give-a-value-back-to-the-design)).

You cannot clear the gauge, type, colour or length of one wire in the fields. Use **Reset to generated**.

## What shows up in the outputs

- The **wire list** gets the columns **Label** and **Note** when a wire of the project has a label or a note. A project without labels and notes keeps the same wire list.
- The **wire list** gets the columns **Strip A (mm)** and **Strip B (mm)** when a wire of the project has a strip length. The **Cut list** of the build workbook always shows them (`to fill in` while a wire has none).
- The **wire list** gets a last column **Overrides** (the fields and their reasons) when a wire of the project has an override. The cut list of the build workbook and the lines below the drawing show the overrides of their harness.
- The **wire labels** (`labels.csv`) print the label instead of the signal name, for example `W001-003 Heater supply to W001-P3.1`.
- The self-check (`harness-design-studio verify DIR --outputs`) compares these values with the design.

## 4. Draw a wire yourself

Generate makes the wires that the interfaces need. For a wire that no interface needs (a heater supply, a test wire, a jumper), draw it:

1. In the **Edit wire** tab, go to **New wire**, below the **Group** controls.
2. Under **From** and **To**, choose a connector of the harness and a pin of that connector. You can type a **Signal** name.
3. Press **Add wire**. The wire gets the next free wire ID. It is marked as yours and is selected.
4. Set its gauge, colour and the other values as in [section 2](#2-change-the-fields).

A wire that you drew has these properties:

- Generate keeps it as it is. If its connector or pin is removed (for example, the interface was deleted, so the harness is removed), Generate tells you which wire it lost.
- You can move its ends. Select it, change the connector and the pin in **From** and **To**, then press **Apply**. These two fields show only for a wire that you drew.
- **Delete wire** deletes it (one undo step).
- It has no interface. Thus the checks that need an interface (signal directions, the current of a link) cannot examine it.

To remove a **generated** wire, change the design: delete its interface, or change the pin in the **Devices** tab, then press **Generate**. The pins of a generated wire follow its interface and the pin assignment of the devices. Change them in the **Devices** tab ([define a device](define-a-device.md)), not here.

## 5. Several wires on one pin

You can put two wires on one pin. Draw the second wire to a pin that has a wire.

- The design rule **Several wires on one pin** (`pin-shared`, a warning) names each such pin. If the design needs it, waive the warning with a reason.
- The pinout table lists all the wires of a pin.
- The self-check (`harness-design-studio verify`) gives the warning *pin_shared* when one of the wires is a wire that you drew.
- Two **generated** wires on one pin are an error (*pin_reused*). This is a fault in the generation.

## 6. Twist or shield wires together

1. Select the wires.
2. Choose a kind in **Kind of group**.
3. Press **Group**.

| Kind | Wires |
| --- | --- |
| Twisted pair | 2 |
| Shielded pair | 2 |
| Quad | 4 |
| Coax | 1 |
| Overall shield | 2 or more |

- The wires must be in one harness and in no group. A generated twisted pair is also a group.
- The group gets the next free shield ID. It shows in the **Shield group** column of the wire list and as a sleeve on the drawing. **Generate** keeps it.
- Its shield ends are those of the generation settings. While these settings are placeholders, the ends are floating, and the rule **Shield termination** shows this. A coax is different: it always gets a 360 degree backshell at the two ends.
- To take a group apart, select one of its wires and press **Ungroup**. You can take apart only the groups that you made. A generated group follows the construction of the interface type.
- To change a group (its kind, its wires, its shield ends), press **Change group…** ([section 9](#9-change-a-group)).

**Which group a pair needs.** Two design rules find the wires that you drew and that need a group:

- *Twisted pairs* (`pair-untwisted`): the two wires of a signal pair that no twisted pair, shielded pair or quad holds together.
- *Shielded signals* (`signal-unshielded`): a wire whose interface types shield its signal. The wire is in no shielded pair, overall shield, coax or quad.

What to do:

- A pair that must be twisted **and** shielded (for example an RS-422 pair) is one **Shielded pair**. Generate puts a twisted pair in an overall shield. Here, a wire that is in a group cannot go into a second group, so use the shielded pair.
- For a wire in a twisted pair that also needs a shield, press **Change group…** and choose the kind *Shielded pair*.
- You can keep a pair as it is on purpose, for example a short run in a box. Then waive the finding with a reason ([read and fix problems](read-and-fix-problems.md#4-fix-one-waive-one)).
- On a harness that Generate made, the groups follow the interface type. Give the type a twisted or shielded construction and generate again.

## 7. Labels on the harness and its connectors

1. Go to **Labels** at the bottom of the **Edit wire** tab.
2. Type a **Harness label**.
3. Choose a **Cable connector** and type its **Connector label**.
4. Press **Apply labels** (one undo step).

- A device connector gets its label on its card in the **Devices** tab (the field **Label**).
- `labels.csv` prints the labels. A connector label reads, for example, `Power unit end (W001-P1 mates PCDU1-J01)`.
- A cable end without its own label prints the label of the device connector that it plugs into.
- A harness with a label gets a row of the kind `harness`.
- Generate keeps all labels.

## 8. Function and soldering

- A **function** is your own words for what a pin does. Type it in the **Function** column of the pin table in the **Devices** tab ([define a device](define-a-device.md)). It shows as a column in the pinout tables.
- The **Termination** of a pin (crimp or solder) is a column of the same table. Press **Contact** to show it. **Cable contact** (the contact part that the cable side uses on the pin) is also in this group ([enter the build data](enter-the-build-data.md)).
- When a pin has a termination, the pinout tables get a **Termination** column. The build workbook shows the termination for each pin in use (`to fill in` while it is not set).

## 9. Change a group

You can change a group that you made ([section 6](#6-twist-or-shield-wires-together)), or a group with a shield that Generate made.

1. Select one of its wires.
2. Press **Change group…**. A window opens.
3. Change the fields (see the list below).
4. Press **Change group**. It stays off until the group is valid and different. This is one undo step.

The fields:

- **Kind**: twisted pair, shielded pair, quad, coax or overall shield.
- **Shield end A** and **Shield end B**: how the shield ends at the From end and at the To end of the wires: *360 degree backshell*, *pigtail* or *floating*. The design rule **Shield termination** and the standard rules read them.
- **End A lands on pin** and **End B lands on pin**: only for an end *pigtail*. The pin of the cable connector at that end into which the pigtail is crimped or soldered. This is often the pin that mates with a shield pin of the device. *not stated* leaves it open.
- **End A backshell** and **End B backshell**: not for an end *floating*. The backshell on that connector in which the end is bonded (360 degrees), or to whose lug a pigtail goes. **Add a backshell…** adds one in the same step (an accessory of the kind backshell, with the part to fill in).
- **Wires of the group**: a tick for each wire of the harness. The window does not show a wire of another group. Tick or untick a wire to move it into or out of the group.

A line under the fields tells you what is wrong, for example *A quad is made of 4 wires, not 2.* **Generate** keeps the group as it is.

**A generated group.** It follows the interface type and the grounding concept. For it, you can change only where the ends land. Its kind, wires and ends show, but are off. Generate keeps the places while it makes the group again with the same wires and ends. Generate does not fill in a place.

- The line *In shielded pair W001-S1* of the **Edit wire** tab then adds, for example, *end A pigtail to pin 9 at W001-P1*.
- The build workbook, the plan and the drawing show where each end lands ([outputs](../OUTPUTS.md#the-place-of-a-shield-end)).
- If a place does not agree any more, `check` gives a warning, for example *W001-S2: end A is now at W001-P2 …*.
- If you delete a backshell, the tool removes it from the places that named it.
- A twisted pair has no shield. Thus the button does not show for a twisted pair that Generate made.
- The files do not change until you change a group.

From a file: use `import-build-data` with the headings `Shield group`, `End`, `Pin` and `Backshell` ([imports](../IMPORTS.md)).

## 10. Edit all wires

To give many wires the same gauge, type, colour or length:

1. Press **Edit all wires…** in the **Edit wire** tab. Or choose **Edit > Edit all wires of the harness…** (Ctrl+Shift+B). This opens the **Harness** tab first.
2. In **Wires**, choose which wires get the values:
   - *The N selected wires* (shown first when you selected two or more wires);
   - *All N wires of W001*;
   - *All wires of one signal*, and then the signal.
3. Fill in **Gauge (AWG)**, **Type**, **Colour** and **Length (m)** as necessary. A field that you leave empty stays as it is on each wire.
4. If necessary, tick **Only wires that have no value yet**. The tool then fills in a field only where it is empty. A wire with its own value does not change.
5. Press **Apply to wires** (one undo step).

![The window Edit all wires of W001: all 4 wires, a gauge of 22 and the colour red typed, and the line under the fields saying gauge, colour on 4 of 4 wires](../img/edit-all-wires-window.png)

- A line under the fields tells you what will occur (*gauge, colour on 4 of 4 wires.*), or what is wrong. The messages are the same as for one wire, for example *The wire gauge (AWG) must be a whole number, for example 22.*
- After the change, the wires are yours, as after an edit of one wire. The table shows **Locked**. **Generate** keeps the gauge, type, colour and length. **Reset to generated** gives them back.
- You set the label, the note and the ends on one wire, not here. The strip lengths have their own button ([section 2](#2-change-the-fields)).

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| You typed a gauge, and now the wire is locked. | This is correct: a value that you type is yours. To give it back, press **Reset to generated**. |
| The label does not show on the drawing. | The label is for the wire labels and the lists. The column *Signal or label* of the cut list in the build workbook shows it. The drawing shows the signal name. |
| You cannot change the pins of a generated wire. | They follow the interface. Change them in the **Devices** tab, or draw a wire of your own. |
| The form is off for a wire of a released harness. | The form tells you why. Start a new version. |

More: [`FILE_FORMAT.md`](../FILE_FORMAT.md) (the fields `Wire.label` and `Wire.note`), [`OUTPUTS.md`](../OUTPUTS.md).

Next: [set wire colours](set-wire-colours.md), [build a harness by hand](build-a-harness-by-hand.md), [enter the build data](enter-the-build-data.md)

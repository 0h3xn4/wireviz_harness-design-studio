# Edit a wire

This page shows how to change a wire after the tool has generated it (its gauge, type, colour, length, the strip length at each end, a label for the wire labels, and a note), how to draw a wire of your own, how to put several wires on one pin, how to twist or shield wires together and change such a group, how to set the same values on many wires at once, and how to label the harness and its connectors. To change a connector of a harness or its pins see [build a harness by hand](build-a-harness-by-hand.md#change-a-connector-and-its-pins).

**Examples** (practice projects): `harness-design-studio new practice --template splice-by-hand` makes six wires drawn by hand, each with its gauge (AWG 22 to a splice, AWG 24 beyond it) and its colour (red or black); `--template overrides-and-deviations` makes a generated wire whose gauge is overridden with a reason (W002-001), shown in the columns *Locked* and *Overrides* of the wire list.

> **Since 1.4.0.** Before 1.4.0 the app had no way to change or draw a single wire (only the colour of a whole signal, see [set wire colours](set-wire-colours.md)). The steps in the app are described from the program's code and its tests; the program was not watched on a screen while this page was written.

![The Drawings area with the Edit wire tab beside Why: wire W001-003 is selected and its gauge, type, colour and length are filled in](../img/edit-wire-tab.png)

*The Edit wire tab (right of the wire table) on the `flatsat` example; the window is 1760 pixels wide. In a narrower window the form scrolls.*

To make a whole harness yourself, with its own connectors, see [build a harness by hand](build-a-harness-by-hand.md).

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

- You have a generated project with a harness that is not released. A released harness is locked: start a new revision first ([change a released harness](change-a-released-harness.md)).
- The tool generates the wires, and generates them again whenever you press **Generate**. A value that you type for a wire stays; the rest follows the design.
- The tool sets **no gauge or colour of its own** on your behalf: what you type is what is kept.
- Since stage S4, a gauge, type, colour or length you change on a **generated** wire is an **override** and needs a **reason** (a box that appears when you change one; Apply stays off until it is filled in). See [override a value and keep a history](override-and-keep-a-history.md).

## 1. Pick the wires

1. Choose **Drawings** on the rail (a Systems engineer's rail does not list it: choose **Go > Go to Harness**, or press Ctrl+2), then the harness.
2. Click a wire in the **Wires** table or on the drawing. To change several wires at once, select several rows (Ctrl or Shift and click).
3. Open the **Edit wire** tab beside **Why** (the tabs are **Why**, **Edit wire**, **Connectors** and **Accessories**). It names the wire and the two pins it joins. For several wires it says how many are selected, and a field that differs between them is empty and says *various*.

## 2. Change the fields

| Field | What it is | Kept when you generate again? |
| --- | --- | --- |
| **Gauge (AWG)** | A whole number, for example `22`. | Yes: the wire is locked. |
| **Type** | A wire part of the project's parts library. | Yes: the wire is locked. |
| **Colour** | A colour of the IEC 60757 list (black, brown, red, ...) or your own text. A colour the tool does not know is drawn grey. | Yes: the wire is locked. |
| **Length (m)** | The length in metres, for example `1.5` (a comma works too). | Yes: the wire is locked. |
| **Strip A (mm)** | Insulation stripped at the **From** end, in millimetres, for example `6` (a comma works too). Since 1.7.0. | Always: it does not lock the wire. |
| **Strip B (mm)** | The same at the **To** end. Since 1.7.0. | Always: it does not lock the wire. |
| **Label** | Text that the wire labels print instead of the signal name. | Always. |
| **Note** | Your remark. It appears in the wire list. | Always. |

Only the fields you touch change; the others stay as they are on every selected wire. Press **Apply** (or Ctrl+Enter). The change is one step in the undo list (Ctrl+Z).

A mistake is said in words under the form (a gauge that is not a whole number, a length that is not a number, a type that is not a wire part of the library) and nothing is changed.

For **Strip A (mm)** and **Strip B (mm)** a field that differs between the selected wires says *various*, and an empty field clears the value. **Apply strip lengths to all wires of this harness** gives every wire of the harness the two values in the fields and says, for example, `Strip lengths changed on 4 of 4 wires of W001.` (one undo step). The form says it too: `Strip lengths do not lock the wire against Generate: they are always kept, like the note.` Strip lengths can also be read from a table ([enter the build data](enter-the-build-data.md)).

Gauge, type, colour and length lock the wire, so the **Locked** column of the wire table shows it. On a generated wire the **Reason** box must be filled in first; the column then says *Overridden*, and the line under the fields names the values and the reason. A wire that was locked before reasons were kept says *Locked, no reason recorded*. Generate keeps the values that are overridden; the others follow the design. A label, a note or a strip length alone does not lock the wire.

## 3. Give a wire back to generation

Select the wires and press **Reset to generated**. They are unlocked and their overrides are forgotten: the next **Generate** sets their gauge, type, colour and length from the design again (with placeholder values the gauge is *pending* again). Their label and note stay. To give back one value only, use `override … --clear` ([override a value and keep a history](override-and-keep-a-history.md#3-give-a-value-back-to-the-design)).

You cannot clear a gauge, type, colour or length on one wire; use **Reset to generated** instead.

## What shows up in the outputs

- The **wire list** gets two columns, **Label** and **Note**, as soon as any wire in the project has one. A project without labels and notes keeps the wire list it had before.
- The wire list gets **Strip A (mm)** and **Strip B (mm)** as soon as any wire in the project has a strip length, and the **Cut list** of the build workbook always shows them (`to fill in` while a wire has none).
- The wire list gets a last column **Overrides** (the fields and their reasons) as soon as any wire in the project has an override; the cut list of the build workbook and the lines beneath the drawing show them for the harness that has them.
- The **wire labels** (`labels.csv`) print the label in place of the signal name: `W001-0003 Heater supply to J2.4`.
- The self-check (`harness-design-studio verify DIR --outputs`) compares both with the design.

## 4. Draw a wire yourself

Generation makes the wires the interfaces need. For a wire that no interface asks for (a heater supply, a test wire, a jumper), draw it:

1. In the **Edit wire** tab, find **New wire**, below the **Group** controls.
2. Under **From** and **To** choose a connector of the harness and a pin of that connector, and type a **Signal** name if you like.
3. Press **Add wire**. The wire gets the next free wire ID, is marked as yours and is selected, so you can now set its gauge, colour and the rest as above.

A wire you drew:

- is kept exactly as it is when you press **Generate** again. If its connector or pin is gone (the interface was deleted, so the harness goes), Generate says which wire it lost.
- can have its ends moved: select it and change the **From** and **To** connector and pin under **Ends**, then **Apply**.
- can be deleted with **Delete wire** (one undo step). A generated wire is removed by changing the design: delete its interface, or change the pin in the **Devices** tab, then **Generate**.
- has no interface, so the checks that need an interface (signal directions, the current of a link) have nothing to say about it.

The pins of a **generated** wire follow its interface and the pin assignment of the devices, so you change them in the **Devices** tab (see [define a device](define-a-device.md)), not here.

## 5. Several wires on one pin

You may put two wires on one pin: draw the second wire to a pin that already has one. The design rule **Several wires on one pin** (`pin-shared`, a warning) names every such pin, so nobody finds it by surprise; waive it with a reason if the design needs it. The pinout table lists all the wires of a pin, and the self-check (`harness-design-studio verify`) says *pin_shared* as a warning when a wire you drew is one of them. Two **generated** wires on one pin are still an error (*pin_reused*): that is a fault in the generation.

## 6. Twist or shield wires together

Select the wires, choose a kind in **Kind of group** and press **Group**:

| Kind | Wires |
| --- | --- |
| Twisted pair | exactly 2 |
| Shielded pair | exactly 2 |
| Quad | exactly 4 |
| Coax | exactly 1 |
| Overall shield | 2 or more |

The wires must be in one harness and in no group yet (a generated twisted pair is a group too). The group gets the next free shield ID, shows in the **Shield group** column of the wire list and as a sleeve in the drawing, and is kept by **Generate**. Its shield ends are those of the generation settings (floating while they are still placeholders, which the rule **Shield termination** then points out); a coax is the exception: it gets a 360 degree backshell at both ends, whatever the settings say (since 1.10). To take a group apart select one of its wires and press **Ungroup**; only groups you made can be taken apart, because a generated group follows the construction of the interface type. To change a group (its kind, its wires, its shield ends) press **Change group…** ([section 9](#9-change-a-group)).

**Which group a pair needs** (since 4.2.0). Two design rules point at the wires you drew that need a group: *Twisted pairs* (`pair-untwisted`) at the two wires of a signal pair that no twisted pair, shielded pair or quad holds together, and *Shielded signals* (`signal-unshielded`) at a wire whose signal its interface types shield but that is in no shielded pair, overall shield, coax or quad. A pair that must be twisted **and** shielded, as an RS-422 pair, is one **Shielded pair**: Generate puts a twisted pair inside an overall shield, but a wire that is in a group already cannot go into a second one here, so the shielded pair is the way to say both. A wire in a twisted pair that also needs a shield gets one with **Change group…** (kind *Shielded pair*). A pair you leave as it is on purpose (a short run inside a box) is waived with a reason ([read and fix problems](read-and-fix-problems.md#4-fix-one-waive-one)). On a harness Generate made, the groups follow the interface type: give the type a twisted or shielded construction and generate again.

## 7. Labels on the harness and its connectors

At the bottom of the **Edit wire** tab, **Labels** has a **Harness label**, a list of the cable connectors of the harness and a **Connector label**. Type the texts and press **Apply labels** (one undo step). A box connector gets its label on its card in the **Devices** tab (the **Label** field). `labels.csv` prints them: a connector label reads `Rate sensor end (W001-P1 mates GYRO1-J01)`, a cable end without a label of its own prints the label of the box connector it plugs into, and a harness with a label gets a row of the kind `harness`. Generate keeps all of them.

## 8. Function and soldering

- A **function** is your own words for what a pin does; type it in the **Function** column of the pin table in the **Devices** tab (see [define a device](define-a-device.md)). It appears as a column in the pinout tables.
- The **Termination** of a pin (crimp or solder) is a column of the same table, hidden until you press **Contact**, and so is **Cable contact**, the contact part the cable side uses on the pin ([enter the build data](enter-the-build-data.md)). When any pin has one, the pinout tables get a **Termination** column too, and the build workbook shows it for every pin in use (`to fill in` while it is not set). What more the lists should say about soldering is still open; tell the owner what you need.

## 9. Change a group

For a group you made ([section 6](#6-twist-or-shield-wires-together)), or a group Generate made with a shield (since 5.0.0): select one of its wires and press **Change group…**. A window opens with:

- **Kind**: twisted pair, shielded pair, quad, coax or overall shield.
- **Shield end A** and **Shield end B**: how the shield ends at the From and the To end of the wires, *360 degree backshell*, *pigtail* or *floating*. The design rule **Shield termination** and the standard rules read them.
- **End A lands on pin** and **End B lands on pin** (5.0.0, format 5): the pin of the cable connector at that end that a pigtail is crimped or soldered into, often the one that mates with a shield pin of the device; *not stated* leaves it open. Only for an end *pigtail*.
- **End A backshell** and **End B backshell**: the backshell on that connector that the end is bonded in (360 degrees) or whose lug a pigtail goes to; **Add a backshell…** adds one (an accessory of kind backshell, part to fill in) in the same step. Not for an end *floating*.
- **Wires of the group**: a tick for each wire of the harness (a wire of another group is not offered). Tick or untick to move wires in and out.

A line under the fields says what is wrong (*A quad is made of 4 wires, not 2.*) and the button **Change group** stays off until the group is valid and different. One undo step; **Generate** keeps the group as it is. A generated group follows the interface type and the grounding concept, so for it only the places of the ends can be changed (its kind, wires and ends are shown but off); Generate keeps them while it makes the group again with the same wires and ends, and never fills one in. The line *In shielded pair W001-S1* of the Edit wire tab then adds *end A pigtail to pin 9 at W001-P1*. The build workbook, the plan and the drawing show where each end lands ([outputs](../OUTPUTS.md#the-place-of-a-shield-end)); `check` warns when a place no longer fits (*W001-S2: end A is now at W001-P2 …*), and deleting a backshell takes it out of the places that named it. A twisted pair has no shield, so the button does not show for one Generate made. Nothing in the files changes until you change a group. From a file: `import-build-data` with the headings `Shield group`, `End`, `Pin`, `Backshell` ([imports](../IMPORTS.md)).

## 10. Edit all wires

To give many wires the same gauge, type, colour or length, press **Edit all wires…** in the **Edit wire** tab (or **Edit > Edit all wires of the harness…**, Ctrl+Shift+B, which opens the Harness tab first). The window has:

- **Wires**: *The N selected wires* (offered first when you selected two or more), *All N wires of W001*, or *All wires of one signal* with the signal to choose.
- **Gauge (AWG)**, **Type**, **Colour**, **Length (m)**: fill in what the wires should have; a field left empty stays as it is on every wire.
- **Only wires that have no value yet**: a field is filled in only on the wires that have nothing there, so a wire with its own value is left alone.

![The window Edit all wires of W001: all 4 wires, a gauge of 22 and the colour red typed, and the line under the fields saying gauge, colour on 4 of 4 wires](../img/edit-all-wires-window.png)

A line under the fields says what will happen (*gauge, colour on 4 of 4 wires.*) or what is wrong, in the words of the single edit (*The wire gauge (AWG) must be a whole number, for example 22.*). **Apply to wires** is one undo step. The wires become yours exactly as after an edit of one wire: **Locked** shows in the table, **Generate** keeps the gauge, type, colour and length, **Reset to generated** gives them back. Label, note and ends are set on one wire, not here; the strip lengths have their own button ([section 2](#2-change-the-fields)).

## Common mistakes

- **Typing a gauge and finding the wire "locked".** That is intended: a value you type is yours. Use **Reset to generated** to hand it back.
- **Expecting a label to change the drawing.** The label is for the wire labels and the lists (the column *Signal or label* of the build workbook's cut list shows it); the drawing shows the signal name.
- **Looking for the pins of a generated wire.** They follow the interface; change them in the **Devices** tab, or draw a wire of your own.
- **Editing a wire of a released harness.** The form is off and says why. Start a new version.

More: [`FILE_FORMAT.md`](../FILE_FORMAT.md) (the fields `Wire.label` and `Wire.note`), [`OUTPUTS.md`](../OUTPUTS.md).

Next: [set wire colours](set-wire-colours.md), [build a harness by hand](build-a-harness-by-hand.md), [enter the build data](enter-the-build-data.md)

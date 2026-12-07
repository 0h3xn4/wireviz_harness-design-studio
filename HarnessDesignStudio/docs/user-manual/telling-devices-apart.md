# Telling devices apart

This page tells you how a device looks on the block diagram. Each device card has a picture of the kind of equipment (a battery, a reaction wheel, a computer ...). It also has a colour for the family of that kind, and a shape for the badge around the picture. Usually you set nothing: the tool reads the kind from the name of the device. If the tool reads the kind incorrectly, set the **Kind** by hand. The block diagram that `export` writes and the pictures of **Export diagram** show the same looks.

**Examples** (practice projects): `harness-design-studio new practice --template flatsat` makes a bench of 23 flight and ground devices of 14 kinds; `--template minimal-satellite` makes seven devices of a small spacecraft. [Examples](examples.md) lists the example of each feature.

## Contents

- [Before you start](#before-you-start)
- [What you see](#what-you-see)
- [The key to the pictures](#the-key-to-the-pictures)
- [How the tool decides what a device is](#how-the-tool-decides-what-a-device-is)
- [Setting the kind by hand](#setting-the-kind-by-hand)
- [In the written block diagram and the exported picture](#in-the-written-block-diagram-and-the-exported-picture)
- [Where the words are](#where-the-words-are)
- [What it does not do](#what-it-does-not-do)
- [Common mistakes](#common-mistakes)

## Before you start

- You have a project with some devices on the diagram ([draw the design](draw-the-design.md)). The `flatsat` example has 23 devices, with one or more kinds of each family. It has no plain device.
- The app steps come from the texts and the code of the program. Nobody did them on a screen. The pictures on this page are offscreen images of the real editor.

## What you see

- **A card** (zoomed in) has a **badge** with a picture at the left of its header. A **band** in the colour of the family goes down its left edge. The ID, the name, the row of connectors and the marks (problems, locks) do not move.
- **The full diagram** (zoomed out) shows each device as a box with its ID. A project opens zoomed out. The box has the same band and the same badge, and a light tint of the family colour. Thus you can tell 23 devices apart without reading their IDs.
- If the tool cannot find a kind for a device, the device is a plain box with an outline and a grey picture.
- The colour is never the only sign. The picture shows the kind. The **shape** of the badge (square, circle, hexagon or octagon) shows the family again. The tooltip, the Inspector and the legend give the words.

![A close-up of four cards of the flatsat: TRX1, OBC1, RW1 and RW2, each with its badge and the band on its left edge](../img/device-looks-close.png)

## The key to the pictures

The legend in the corner of the diagram (**View > Show legend**) lists the kinds of device of the project, with their pictures. Then it lists the kinds of link and connector. In the Systems engineer and AIT engineer roles, the View menu does not show **Show legend**: find it with Ctrl+K. This is the full set:

![The pictures of all kinds of device with their names](../img/device-looks-kinds.png)

| Family | Colour | Shape | Kinds |
| --- | --- | --- | --- |
| Control and data | blue | square | Computer, Interface unit |
| Power | orange | hexagon | Battery, Solar array, Power distribution |
| Attitude actuators | green | circle | Reaction wheel, Magnetorquer, Thruster |
| Sensors | teal | octagon | Star tracker, Sun sensor, Gyro / inertial unit, Sensor |
| Communication | purple | hexagon | Transceiver, Antenna |
| Payload | rose | square | Payload |
| Thermal | brown | octagon | Heater and thermal |
| Mechanisms and pyro | olive | circle | Pyro unit, Mechanism |
| Ground support | slate | square | Ground support equipment |
| Other device | none (outline only) | square | Device |

The colours are different in the light theme and in the dark theme (lighter in the dark theme). Thus you can read each colour on the card. Nine colours cannot stay different for all kinds of colour blindness: green and rose, and blue and purple, are near. For this reason, the picture and the shape are also there.

## How the tool decides what a device is

If you did not set a kind by hand ([next section](#setting-the-kind-by-hand)), the tool reads the kind each time it draws the diagram. It uses these clues in this order, and stops at the first clue that fits:

1. **The words of the name**: `Reaction wheel 1`, `S-band transceiver`, `Solar array simulator`. A word must be the full word, the word with digits after it (`OBC1`), or the word with an ending (`wheels`). Thus `simulator` does not give `imu`.
2. **The letters of the ID** before the first digit. For example: `BAT1` is a battery, `PCDU1` and `PDU2` are power distribution, `RW1` is a reaction wheel. `ST1` is a star tracker, `SS1` is a sun sensor, `OBC1-R` is a computer. The tool uses the ID when the name gives no clue. Thus a device that you rename to `Unit 7` keeps its look.
3. **The words of the subsystem** (`power`, `comms`, `thermal` ...), as a general clue.
4. **The kinds of link that the device carries**: a spark line, RF, mostly power, data. The tool uses this clue only when no other clue fits.
5. If no clue fits, the device is a plain **Device**.

In each step, the more specific kind comes first: a star tracker before a sensor, a battery before power distribution, and ground support before power. Thus a `Ground power supply` is ground support. The devices that **Edit > Add device** makes (for example the name `Battery 1` and the ID `BAT1`) always get the correct look. The table is `KINDS` in `core/device_kinds.py`. The window and the written files use the same table.

To change the look of a device, do one of these:

- **Rename the device** in the Inspector or in the **Device list** tab. The picture and the colour change at once. **Undo** cancels the change, as for all edits.
- **Set the kind by hand** ([next section](#setting-the-kind-by-hand)).

## Setting the kind by hand

1. Select a device.
2. In the Inspector, open the list **Kind (picture and colour in the diagram)**, under **Subsystem**.
3. Select an entry:
   - **Automatic** is the first entry. It shows the kind that the tool reads, for example *Automatic: Battery*.
   - The 19 kinds follow, by name.
   - **Device (plain box)** is the last entry. It gives the plain box with an outline and no colour.
4. The card, the tooltip, the legend and the written diagram change at once. The change is one **Undo** step. The Inspector shows *Looks like: Battery (set by hand)*.

To read the kind from the name again, select **Automatic**.

- The project keeps the kind on the device, in `logical/units/<subsystem>.json`, field `kind`. The value is one of `computer`, `interface_unit`, `battery`, `solar_array`, `power_unit`, `reaction_wheel`, `magnetorquer`, `thruster`, `star_tracker`, `sun_sensor`, `gyro`, `sensor`, `transceiver`, `antenna`, `payload`, `heater`, `pyro`, `mechanism`, `ground_support` or `device`.
- The tool writes the field **only when you set it**. A device without a kind keeps the same file and the same model hash. A kind that you set is part of the model hash, as the name of a device is.
- If the file has a kind that the tool does not know, the tool shows an error. It shows the error when it opens the project and when you make an edit. The message lists the permitted values.
- A released harness does not lock the kind. The kind, as the name and the notes, is a look and not wiring. Thus you can change it after a release.
- The kind goes with the device in a device library file and in a subsystem file (`export-devices`, `import-devices`, `import-subsystem`). `system/export.json` gives it for a device that has a kind.
- No command edits one device, so the command line has no `--kind`. Set the kind in the editor, or in the file of the device.

## In the written block diagram and the exported picture

`harness-design-studio export` writes the block diagram (`system/block_diagram.svg` and `.pdf`). **Export diagram** writes pictures (SVG, PDF and PNG). Both draw each card as the window does. Each card has a **band** in the colour of the family on its left edge. Then it has a **badge** with the picture of the kind in the shape of the family, then the ID and the name. The file is for paper, so it always uses the colours of the **light theme**. Below the diagram, next to the key to the lines, a **key to the kinds** lists the kinds of the project, each with its picture. If all devices are plain boxes, there is no key to the kinds.

- The looks come from the model only: the name, the ID, the subsystem, the links and the kind set by hand. The window, its theme, its zoom and its marks do not change them. The same design gives the same bytes each time and on each system.
- The tool never cuts the ID. If the ID is too long for the space next to the badge, the tool writes it smaller. The tool cuts a long **name** and puts `~` at its end.
- The **harness overview** (`system/harness_overview.svg`) keeps its plain boxes. The looks do not change the tables, the harness drawings or the numbers.
- When the looks came into the block diagram, `system/block_diagram.svg` and `.pdf` changed for all projects. [What changed](../changes.md#2026-11-05-the-written-block-diagram-shows-the-looks-of-the-devices-a-written-file-changes-on-purpose-for-every-project) shows the file before and after.

## Where the words are

- **Tooltip.** Put the pointer on a card. The first line is `ID: name`. The second line is, for example, `Looks like: Battery (from the name Battery)`.
- **Inspector.** Select a device. Under **Subsystem**, a line shows the badge and, for example, `Looks like: Battery (from the name Battery)`. Its tooltip tells you how to change the look.
- **Legend.** The legend shows the kinds of the diagram, each with its picture and its name.

The line also tells you the source of the look. It is one of these: *from the name …*, *from the ID …*, *from the subsystem …*, *from the links it carries*, *set by hand*, *nothing in its name, ID, subsystem or links says what it is*.

## What it does not do

- It changes no number and no table. Only the written block diagram (`system/block_diagram.svg` and `.pdf`) and the pictures of **Export diagram** show the looks.
- It does not read a part number or the library. It reads only the name, the ID, the subsystem and the links of the device.
- It has no effect on the checks. Two devices with the same look are not related, and an incorrect look is not an error. To correct a look, rename the device or set its kind.

## Common mistakes

- **"Why is my device a battery?"** Its ID starts with `BAT`, or its name has a word of the battery kind. The tooltip tells you which, for example *from the ID BAT7*.
- **"My device is a plain box."** Its name, ID, subsystem and links do not match the table. Put the kind in the name (`Gyro 2`), or set its **Kind**.
- **Two devices have the same colour.** They are in the same family. For example, a reaction wheel and a magnetorquer are both attitude actuators. The picture and the name tell them apart.

Next: [draw the design](draw-the-design.md), [redundancy and zones](redundancy-and-zones.md)

# Draw the design

This page is for the person who draws the design in the app. It tells you how to start a project, add devices and connect them with interfaces. Only you can do this part of the work: the tool makes the harnesses from it.

**Examples** (practice projects): `harness-design-studio new practice --template first-steps` makes the project this page draws (three devices, a power link and an RS-422 link); `--template minimal-satellite` makes a small spacecraft of seven devices to adapt. [Examples](examples.md) lists the example of each feature.

## Contents

- [Before you start](#before-you-start)
- [1. Start a project](#1-start-a-project)
- [2. Add devices](#2-add-devices)
- [3. Connect two devices](#3-connect-two-devices)
- [4. Set the current and voltage of a link](#4-set-the-current-and-voltage-of-a-link)
- [5. Guided or Expert](#5-guided-or-expert)
- [6. Tidy the diagram and find things](#6-tidy-the-diagram-and-find-things)
- [7. Change your mind: delete, undo, save](#7-change-your-mind-delete-undo-save)
- [Common mistakes](#common-mistakes)

## Before you start

- Install the tool ([`INSTALL.md`](../INSTALL.md)). Start **Harness Design Studio** from the application menu, or run `harness-design-studio-gui`.
- Know two words. A **device** is a box with connectors, for example the on-board computer. An **interface** is one connection between two devices, for example a data link. More words: [`CONCEPTS.md`](../CONCEPTS.md), [glossary](../GLOSSARY.md).
- You draw devices and interfaces. The tool makes the connectors, pins and wires ([generate harnesses](generate-harnesses.md)). To make a harness yourself, with no interfaces, see [build a harness by hand](build-a-harness-by-hand.md).
- **Where you work.** As a Systems engineer, a project opens on the **Next step** page. To draw, press **Model** in the rail (or Ctrl+1). This role keeps the **Project** tab and the **Inspector** closed: press **Show panels** in the top bar when a step needs them ([choose your role](choose-your-role.md)).

The app steps come from the texts and code of the program. Nobody did them on a screen (GUI, not run).

## 1. Start a project

A project is a folder of small JSON files. The app and the command line make the same project.

**In the app**

1. Choose **File > New project from an example…** and select an example. The list has the groups **Start** and **Feature examples**. For an empty project, choose **File > New project…**.
2. Select an empty folder. Type a project name.

To open a project, choose **File > Open project…** (Ctrl+O), or press **Open** next to it in **Recent projects** on **Home** (Ctrl+7).

- The program starts on **Home** with no project open.
- **Home** has the buttons **New project…**, **Open project…**, **New from an example…** and **Open the sample project**.
- **Try the flatsat example** opens a copy of that example in your Documents folder.
- **Recent projects** shows the newest first. **Clear list** empties the list after a question. It does not change your project folders.

**On the command line**

`harness-design-studio new --list` lists the 19 examples ([Examples](examples.md)). Make a copy of one in a folder that does not exist yet:

```
harness-design-studio new wheel-link --template first-steps --name "Wheel link"
```

```
Project 'Wheel link' created in wheel-link (3 devices, 2 interfaces).
Next: harness-design-studio generate wheel-link, then harness-design-studio export wheel-link   or open it in the app (File > Open project).
```

Then open the folder `wheel-link` with **File > Open project…**. The copy is yours: you cannot break the example.

| Example | Use it for |
| --- | --- |
| `blank` | a real design: starter parts and 17 interface types, no devices |
| `first-steps` | learning: three devices, a power link and an RS-422 link |
| `minimal-satellite` | a small spacecraft of seven devices to adapt |
| `small-satellite` | a realistic system with redundancy: 14 devices |
| `flatsat` | a complete test bench of 23 devices |
| the 14 feature examples | one feature, finished ([Examples](examples.md)) |

**File > Open the sample project** opens example data. Before you change it, press **Save a copy…** in the banner.

## 2. Add devices

1. Choose **Edit > Add device** and select a kind: **Computer**, **Power unit**, **Actuator (wheel)**, **Sensor (star tracker)**, **Payload**, **Transceiver**, **Pyro unit**, **Computer (many interfaces)**, **Power distribution unit**, **Battery**, **Solar array**, **Sun sensor**, **Magnetorquer** or **Heater panel**. **Add > Device…** in the **Project** tab and the command palette (Ctrl+K, type "add") show the same list.
2. The device shows immediately, with connectors. It gets an ID and a name, for example `PCDU1` and "Power unit 1".
3. To change the ID or the name, select the device and edit **ID** or **Name** in the **Inspector**.
4. Drag the device to a new position. You can put it anywhere, also past the edge or on top of another device. The diagram becomes larger to hold it. A move is one undo step.

The lane of a device is its **zone** (a panel or compartment of the spacecraft). A blank project has the lanes `panel-A` and `panel-B`. To add a lane, choose **Edit > Add zone…** and type a zone name.

To look around the diagram:

| To | Do |
| --- | --- |
| pan | drag with the middle mouse button, or hold **Space** and drag |
| scroll | the wheel (Shift+wheel: sideways) |
| zoom | Ctrl+wheel |
| fit all | **F** |

**A device with your own connectors.** Use this when no kind agrees with your device.

1. Choose **Edit > Add device > Device…** (Ctrl+Shift+N). An empty diagram also has the button **Add a device**. The Systems engineer has the tool **Add device** above the diagram.
2. In the window **Add device**, type the **Name** (for example *Star tracker*). The window gives an **ID** (`STAR1`). You can change it.
3. If necessary, set **Subsystem**, **Number of these devices** ([use the library](use-the-library.md#4-a-number-of-the-same-device)) and **First connector**.
4. Press **Add device**. As an Electrical engineer, the **Devices** tab opens. There you define the connectors and pins ([define a device](define-a-device.md#1-add-the-device)).

In **Quick mode** the window asks only for a name and, if you want, a kind. The device gets a starter connector ([make a block diagram in five minutes](quick-diagram.md)).

## 3. Connect two devices

There are two ways to connect:

- **Pin by pin.** The **Connect** button, the key **C**, or a cable that you drag from a port of a device to another device. The window **Link connectors** joins two connectors from the names on the pins ([connect two connectors](connect-two-connectors.md)). A cable that you release on empty ground stays as a cable with a loose end ([build a harness by hand](build-a-harness-by-hand.md#a-cable-with-a-loose-end)).
- **By interface type** (this section). The tool chooses the connectors and pins when it generates.

1. Open the arrow next to the **Connect** button above the diagram. Select an interface type, for example **RS-422** or **Primary power**. **Edit > Connect with an interface type…** has the same list. **Ctrl+I** (or **Add > Interface…**) opens a form where you select the type and the two devices.
2. Click the first device, then the second device. A device that cannot take the type is grey, with the reason next to it.
3. The tool draws the link. It gets an ID (`IF-001`) and a name, for example "Primary power PCDU1 to RW1". The tool chooses the connectors and marks them **auto-filled** until you confirm them ([read and fix problems](read-and-fix-problems.md)).
4. The tool stays on for more links. To stop, press **Esc** or **Select**.

**A backup chain.** Select a device and press **Create redundant copy** (above the diagram, in the **Inspector** or in the **Edit** menu; for the Systems engineer under **More**). The tool adds the twin device (`PCDU1-R`) and copies its links ([redundancy and zones](redundancy-and-zones.md)).

## 4. Set the current and voltage of a link

1. Click the link. The **Inspector** shows its fields.
2. Type **Max current (A)** and, if you know it, **Voltage (V)**. Use a number above 0, for example `2` or `2.5`. The field refuses 0, a negative number and text.
3. Set **Chain (nominal / redundant)**: the main chain or the backup.

If a power link has no current, the wire gauge stays *pending*. The tool does not guess it.

## 5. Guided or Expert

Use the **Guided** and **Expert** buttons in the top bar (also in the **View** menu and in **Settings > Editing**).

- **Guided** (default): you work with devices and links. The tool chooses the connectors and pins.
- **Expert**: you also see each connector, and you can choose the connector at each end of a link.

This choice does not change your data. It is not the role (**View > Role**).

## 6. Tidy the diagram and find things

| To | Do |
| --- | --- |
| put the devices in order | **View > Arrange diagram**. **Undo** puts them back. |
| move the label of a link or a connection | drag the label (the small pill) along its line. It stays on the line. |
| put a label and its line back | right-click the line, then **Reset label and line positions** |
| see only the links of one device or link | click it. Press **Esc** or click the background to see all again. |
| see one signal class, connector or bundle | the **Show** list at the right of the Model tab bar (Systems engineer: **More > Show only**) |
| go to a command or an ID | **Ctrl+K** (**Search**) |
| find a device or link | **Ctrl+F** |
| zoom | **Ctrl+=**, **Ctrl+-**, Ctrl+wheel; **F** fits all, **Shift+F** fits the selection, **Ctrl+0** is 100 % |
| show voltages and currents on each link | **View > Show all link labels** (or **Settings > Editing > Show every link label**) |
| select more than one item | Shift+click, Ctrl+click, or drag on the background; Ctrl+A selects all |
| align, space or copy the selection | **Edit > Align**, **Space evenly**, **Duplicate** (Ctrl+D) |

- **Labels and lines.** In a connection you can also slide the connector box at each end and drag the vertical part of the line. A label that you moved keeps its position on the line. The project keeps it in `diagram/marks.json`. This file is not the design: it does not change the model hash or an output file.
- **Pictures.** Each device has a picture and a colour for its kind (battery, wheel, computer ...). The tool reads the kind from the name, or you set it in the **Kind** list of the Inspector ([telling devices apart](telling-devices-apart.md)).
- **Badges.** A badge on a device or link counts its problems, warnings and values still to enter. A lock with *W001 A* shows what a released harness holds. The problem badges are *problem notices*: **View > Show problem notices** turns them off ([read and fix problems](read-and-fix-problems.md#turn-the-problem-notices-off)).
- **Tables.** The **Project** tab shows each device and link as a tree. The **Interfaces** tab (Ctrl+Shift+T) and the **Device list** tab (Ctrl+Shift+J) show them as tables. In a table, Enter edits a cell and Esc cancels. **Ctrl+V** pastes a block copied from Excel (one Ctrl+Z undoes the paste). An edit with more than one row selected changes all of them. Right-click the header to choose the columns. To add a device, use **Add**; to add a link, use **Ctrl+I**.

## 7. Change your mind: delete, undo, save

- **Delete** removes the selected device or link. A window first lists what else it removes. You cannot delete a device that a harness drawn by hand plugs into: change that harness first.
- **Undo** is Ctrl+Z. **Redo** is Ctrl+Y. When you cannot undo a step, the Undo button is off and its tooltip tells why. For example, after you save a release: "This release was saved; it cannot be undone. Start a new version to change the harness."
- **Ctrl+S** saves. The status bar shows "All changes saved" or "Unsaved changes (autosaved to the recovery journal)". For the sample, or a project with no folder, it shows "Unsaved changes (not kept anywhere until you save)".
- **File > Save as…** (Ctrl+Shift+S) saves a copy in another empty folder.
- **If the app closes before you save**, it offers **Restore** at the next start. If the project files changed after your edits (for example after a Git pull), the window tells you first: a restore puts back the old state, and a save then replaces the newer files. **Discard changes** removes the recovery journal.
- **If the project changed on disk** (for example after a Git pull), the window offers **Reload** or **Keep my version**.
- **If a save fails** because of text that cannot be written to a file (an unpaired special character), the message starts "Nothing was saved: the project contains text that cannot be written to a file". Type that text again and save.

## Common mistakes

| Problem | Cause and fix |
| --- | --- |
| A device is grey when you connect | It has no free connector of that type. The reason is next to it. Select another device, or add a device with that connector. |
| Nothing happens when you click a device | The connect tool is on and waits for the second device. Press **Esc**. |
| "A name is one line. Remove the line break." | You typed a line break in a name. Remove it. |
| A long ID ends in "..." | The diagram makes long IDs shorter. Select the device and read the full text in the **Inspector**. |
| A "Read-only" banner | A newer tool saved the project, it is open in another window, or its folder cannot be locked. See [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md). |
| The folder is refused | `harness-design-studio new` and **New project…** need a folder that does not exist or is empty. The tool does not overwrite files. |

Next: [redundancy and zones](redundancy-and-zones.md), [generate the harnesses](generate-harnesses.md)

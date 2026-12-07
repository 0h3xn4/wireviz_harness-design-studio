# Make a block diagram in five minutes

This page is for the person who wants a block diagram of a set-up. Examples are a test bench, a flatsat or a sketch for a meeting. This person does not need the checks, the harness plans and the records of the tool. The page uses **Quick mode**, a short layout that you can use in each role. The result is a picture for a slide or a document.

**Examples** (practice projects): `harness-design-studio new practice --template first-steps` (three devices, two interfaces) and `--template minimal-satellite` (seven devices) have devices and interfaces and nothing generated. Each is a quick diagram, ready for **Export diagram**. [Examples](examples.md) lists the example of each feature.

## Contents

- [Before you start](#before-you-start)
- [The five steps](#the-five-steps)
- [What Quick mode hides](#what-quick-mode-hides)
- [How to leave Quick mode](#how-to-leave-quick-mode)
- [Go on from the picture](#go-on-from-the-picture)
- [Common mistakes](#common-mistakes)

## Before you start

- The tool is installed ([`INSTALL.md`](../INSTALL.md)) and started. You do not have to know what a harness, a rule check or a version is.
- A test did the five steps one after the other in the real window, with no screen (offscreen). The names on this page are the names that the window showed. Nobody did the steps on a real display (GUI, not run on a screen).

## The five steps

1. **Turn on Quick mode.** Press the **Role** button in the top bar. Select **Quick mode** (below the three roles). You keep your role.
   - The rail on the left shows only **Home**, **Model** and **Settings**.
   - The top bar keeps the project name, Undo and Redo, the **Role** button, a **Quick** marker, the search and one button: **Export diagram**.
2. **Make a new project.** Choose **File > New project…** (Ctrl+N), or press **New project…** on the **Home** page. Select an empty folder and type a name. The diagram opens.
3. **Add a device.** In a new project, press **Add a device** in the middle of the empty diagram. After the first device, choose **Edit > Add device > Device…** (Ctrl+Shift+N). In the Systems engineer role, you can also press **Add device** above the diagram. The window **Add device** opens:
   - Type the **Name**, for example *Power supply*.
   - If you want, select a kind in **Kind (optional)**. A kind gives the device the connectors that this kind usually has. *No particular kind* gives one starter connector. If the project has device libraries, the list also shows their devices (*From library: …*).
   - Press **Add**.

   The tool makes the ID (*Power supply* gives `POWER1`) and puts the device in a free position. The device gets a connector, so you can connect it immediately. Add the second device in the same way.
4. **Connect the two devices.** Do one of these:
   - Put the pointer on the port of a device (the small square on its edge). Hold the mouse button and drag the cable to the other device.
   - Press **Connect** (or the key C). Click the first device, then the second device.

   The tool connects the two devices immediately, with no window. A message tells you what it did, for example *Connected FLIGHT1 and POWER1. 9 pin pairs, matched by pin number.* The message has two buttons:
   - **Undo** removes the connection.
   - **Edit pairs** opens the window **Link connectors**, where you select the pins by hand.

   If a device had no connector, it gets a starter connector in the same step. A connection with no pin pair is permitted: the diagram shows the two devices as connected. If you release the cable on an empty area, it becomes a cable with a loose end (a harness drawn by hand). **Undo** removes it, or you can drag it onto a device later. If you press **Esc** while you hold the cable, the tool makes nothing ([connect two connectors](connect-two-connectors.md#pick-up-a-cable-and-plug-it-in)).
5. **Export the diagram.** Press **Export diagram** in the top bar. You can also choose **File > Export diagram…**, or press Ctrl+K and type *Export diagram*. Select a file name. The tool writes three files next to each other:
   - `<name>.svg` and `<name>.pdf`: vector pictures;
   - `<name>.png`: a picture for a slide.

   The message *Diagram saved as … in …* has a **Show folder** button. The export does not need a project folder, a Generate or a check. It writes nothing into the project. If the project has no device, the message is *Nothing to draw yet. Add a device first, then export the diagram.*

To change the picture, move the devices on the diagram, or add and connect more devices. To rename a device, use the **Devices** tab of the **Model** area. Then export again.

## What Quick mode hides

Quick mode changes what the window shows and what it asks. It does not change a project file, the model hash or a file that the tool writes. Quick mode does not lock or delete anything.

| Hidden while Quick mode is on | Where you find it |
| --- | --- |
| the rail areas **Next step**, **Checks**, **Drawings**, **Outputs**, **Review**, **Versions** and **As-built** | the **Go** menu (one entry for each area, **Go to Next step** too since 5.1.0) and Ctrl+K. The rail shows the open area until you leave it. |
| the top bar buttons **Generate**, **Check**, **Release** and **Export…**, the model hash, the version and the status chip | the **Design** and **File** menus, Ctrl+K, and the keys Ctrl+G, F5 and Ctrl+E |
| the problem notices: the **Problems** count, the badges on the diagram and the *out of date* banner. Your choice in **Show problem notices** comes back when you leave Quick mode. | **Run checks** (F5) and the **Checks** area |
| the *Checking the design rules* progress in the status bar, and the *N pending* chips of the **Configuration** rows in the project tree. The check still runs in the background. A check that you start with **Check** shows its progress. | the **Checks** area, which tells what is pending, and the tooltip of a **Configuration** row |
| the question about your role at the first start | **View > Role** and the **Role** button |
| the window **Link connectors** when you connect, and the questions about ID, subsystem and connector when you add a device | **Edit pairs** in the message after Connect; **Edit > Link connectors…** (Ctrl+Shift+K), which opens the window when the project has more than two devices; the **Devices** tab |

The banner of the sample project stays, in a shorter form.

## How to leave Quick mode

Do one of these:

- Press the **Quick** marker in the top bar.
- Select **Quick mode** again in the menu of the **Role** button.
- Choose **View > Quick mode**.
- Clear **Quick mode** on the **Settings** page.

The layout of your role comes back immediately, as it was before. The tool remembers Quick mode between sessions, as it remembers your role. Quick mode is not part of a project.

## Go on from the picture

All the functions of the other pages are still available. To make wire lists, a build workbook and the checks from the same devices, turn off Quick mode. Then read [Draw the design](draw-the-design.md), [Connect two connectors](connect-two-connectors.md) and [Export the outputs](export-the-outputs.md). [Choose your role](choose-your-role.md) explains the roles.

## Common mistakes

- **The rail shows no Checks.** Quick mode hides it. Choose **Go > Go to Checks**, or turn off Quick mode.
- **Connect asks which devices.** The project has more than two devices, and you pressed Ctrl+Shift+K or the menu entry without two selected devices. Use the **Connect** tool and click the two devices.
- **A drag from a port does nothing.** Possible causes:
  - The zoom is too small. Below approximately 45 %, the diagram shows devices as boxes with no ports. Zoom in, or press **F**.
  - The Connect tool is on. Press **Esc** or **Select**.
  - The project is read-only.
- **The picture is smaller than a page.** Export diagram cuts the sheet to the devices, the lane titles, the links and the legend, plus a margin. Thus a small set-up gives a small picture. The normal export (`system/block_diagram.svg` and `.pdf` in the outputs folder) keeps its fixed sheet and does not change.

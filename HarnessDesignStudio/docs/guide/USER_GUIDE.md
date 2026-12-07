# Harness Design Studio: user guide

This guide is for systems engineers who have never used the tool. It works offline. Press **F1** in the app to show it in a window of the program, beside the editor: the links of its table of contents move within that window, and **Back** returns. The editor opens no browser; a web link in the guide is copied to the clipboard.

New here? Read sections 1 to 4 (about fifteen minutes). Section 3 gives you a ready-made practice project to play with. If all you want is a quick block diagram of a set-up as a picture, with no checks and no paperwork, use **Quick mode** (section 5, *Quick mode*).

## 1. What the tool does

You draw devices (computer, power unit, wheels ...) and the interfaces between them. The tool turns that into harnesses: which wires, on which pins, in which connectors. It checks the result, writes a build workbook and lists for every harness, and keeps a record of every release.

Your design is the source of truth. Everything else (harnesses, build workbooks, lists, drawings) is generated from it and can be generated again at any time.

Seven words carry most of the meaning:

| Word | What it is |
| --- | --- |
| **Device** | A box with connectors on it: the computer `OBC1`, the power unit `PCDU1`, the wheel `RW1`. |
| **Interface** | One connection between two devices, of a type such as RS-422 or primary power. You can add one, or join two connectors pin by pin without a type (a connection, section 4). |
| **Connector, pin** | A plug or socket, and one contact of it. A pin carries one signal. |
| **Harness** | A bundle of wires with connectors that carries interfaces between devices. Generated; its wires can be edited and wires of your own added. You can also make one by hand, with no interface (section 7). |
| **Wire** | One conductor between two pins, with a gauge, a part and a length. |
| **Zone** | A lane of the diagram (a panel or compartment) that devices sit in. |
| **Placeholder** | A value nobody has entered yet. The tool never invents engineering numbers. |

The starter library follows one baseline:

| For | Baseline |
| --- | --- |
| Communication | RS-422, RS-485 and CAN |
| High data rates (for example a payload) | Ethernet, on an RJ45 connector, as the alternative |
| Power and data connectors | Micro-D 9, 15, 21, 25 and 31 pin (power: 9 pin; for data the size follows the number of interface types the connector carries) |
| RF | SMA |

Other interface types and older connector parts stay in the library for projects that need them. All parts are examples with fictional part numbers, none approved; your approved parts list replaces them.

## 2. Install and start

The steps below are for Ubuntu 24.04 or newer. There are also packages for Windows 10 and 11 (from version 1.2.0); `docs/INSTALL.md` in the repository (way D) describes them. macOS is not supported (removed in 1.6.0).

1. Install the package: `sudo apt install ./harness-design-studio_<version>_amd64.deb`. Or unpack the `.tar.gz` anywhere and run `./harness-design-studio/install.sh` (no administrator rights needed; it installs for your user).
2. Check it: `harness-design-studio --version` prints the version. If the command is not found after `install.sh`, add `~/.local/bin` to your PATH (the installer prints how).
3. Start **Harness Design Studio** from the application menu, or run `harness-design-studio`.
4. The command line tool is `harness-design-studio`; `harness` works as a short alias (see section 10, Command line).

No network access is needed or used. On a minimal Ubuntu the app may need a few system libraries; the installer lists them.

## 3. Start from an example

The tool ships five practice projects (examples) in the group *Start*, and since 5.1.0 a second group, *Feature examples*: 14 small projects that show one feature each. List them and create one in a new folder:

```
harness-design-studio new --list
harness-design-studio new wheel-link --template first-steps
```

Then **File > Open project…** and pick the folder. You cannot break anything: it is your own copy. As a Systems engineer the editor opens it on the **Next step** page (section 5); as an Electrical engineer it stays where the window was. Press **Model** in the rail on the left to see the diagram.

Versions 1.0.0 to 5.0.0 have the five examples of the group *Start*. If `harness-design-studio new --list` shows only `blank`, `first-steps` and `small-satellite`, you have the 0.1.0 packages, which have those three; `minimal-satellite`, `flatsat` and the wire colours of section 7 came with 1.0.0.

| Example | What it is |
| --- | --- |
| `blank` | An empty project with the starter parts and interface types and no devices. Use it for a real design: the empty diagram has the button **Add a device**. |
| `first-steps` | Three devices, a power link and an RS-422 link. Nothing is generated yet: start here. |
| `minimal-satellite` | Seven devices, nominal only: power, computer, radio, wheel and sun sensor. Adapt it. |
| `small-satellite` | 14 devices with nominal and redundant chains. Generate it to see a realistic system. |
| `flatsat` | A complete bench: 23 flight and ground devices, generated, with example numbers. |

**Feature examples** (since 5.1.0). Each is a small finished project of two to four devices that shows one feature, with EXAMPLE numbers and parts that are not engineering data: `full-connectors` (a signal on every pin), `names-and-ports`, `splice-by-hand`, `splice-from-connection`, `branching-harness`, `loose-cable-end`, `shields-and-ends`, `lengths-to-the-face`, `released-harness`, `overrides-and-deviations`, `device-library`, `build-data-and-as-built`, `imports-from-files` and `extensions`.

In the app, **File > New project from an example…** lists them under the heading **Feature examples**, and **Home** ends with the line *14 feature examples, one per feature* and the button **Show the feature examples…**. Which example shows which feature is on the manual page `docs/user-manual/examples.md` in the repository.

`harness-design-studio templates my-templates` copies templates for your own data: CSV files for interfaces, parts and lengths, a KiCad netlist, a CI script and a review checklist. The demo engineering values in it are for learning only.

## 4. The window and your first project

The window has these parts. Everything is also reachable with the keyboard (section 14).

| Part | What it holds |
| --- | --- |
| **Navigation rail** | Down the left edge: **Next step**, **Home**, **Model**, **Checks**, **Drawings**, **Outputs**, **As-built** (Electrical and AIT engineer; the Electrical engineer since 5.1.0), **Review** (Electrical and AIT engineer; since 4.3.0), **Versions** and, at the bottom, **Settings**. It opens the area you choose; the button at its foot shows icons only. **Next step**, **Home**, **As-built**, **Review** and **Settings** are pages of their own. The Systems engineer role (section 5) lists only Next step, Model, Checks, Versions and Settings; Ctrl+7 and **Go > Go to Home** still open Home, and the keys (Ctrl+2 and Ctrl+3) and Ctrl+K still open the Harness and Lists tabs of Drawings and Outputs. |
| **Top bar** | The project name, *Saved* or *Unsaved changes*, the versions of the harnesses (*v1.0.0*, or the lowest and the highest, *v1.0.0-2.1.0*), a short model hash, where you are, **Undo** and **Redo**, the **Role** button (*Role: Systems engineer*: who the window is set up for; click it to change the role or to turn **Quick mode** on), **Guided** and **Expert**, **Show panels** (Systems engineer only), **Search** (Ctrl+K), the three steps **Generate** (the one blue button), **Check** and **Release…**, then **Export…** and a status chip. The tooltip of a step says what is done and what comes next. With Quick mode on, the bar keeps only the project name, **Undo** and **Redo**, the **Role** button, a **Quick** marker, **Search** and **Export diagram**. |
| **Banner** | Appears under the top bar when something needs you: the plans or the exported files are out of date (buttons **Generate** and **Export…**), or a generate, export or check failed (**Try again**). A change that is refused because a harness is released stays on screen as a message over the diagram, with **Start a new version…**, until the next change goes through. |
| **Tabs** | **Diagram**, **Harness**, **Lists**, **Checks**, **Versions**, **Devices** (Ctrl+1 to Ctrl+6). Each area shows its own: Model has Diagram and Devices; Checks, Drawings (the Harness tab), Outputs (the Lists tab) and Versions (the Versions tab) have one each. |
| **Left panel** | Closed for the Systems engineer until you press **Show panels**. The **Project** tab: a tree of devices, interfaces, harnesses, parts, interface types, configuration files and imports, with a filter and an **Add** button. The **Device list** tab (Ctrl+Shift+J) and the **Interfaces** tab (Ctrl+Shift+T): every device and every interface as a table that works like a spreadsheet (see below). |
| **Right panel** | Closed for the Systems engineer too. **Inspector** (the fields of what you selected, and where it is used), **Why** (the reasons for a choice; for a wire or a harness, **Show the calculation** shows how its length, current limit, voltage drop and mass were made) and **Problems** (the problem cards, with a **To do** list above them). |
| **Problems panel** | Closed until you press **Problems (n)** in the status bar (when that button is shown) or choose **View > Problems panel** (Ctrl+Shift+M): every open problem with its severity, rule, object and message; click one to go to the object. |
| **Status bar** | What runs in the background (with **Cancel**) or the last check, the project folder, **Problems (n)**, *Offline*, a link *n values pending · n rules not checked*, and the zoom level (the button, the count and the link are problem notices, see below). The model hash, the rule count and *Generated at model …* are in the tooltip of the counts. The Systems engineer role shows only the save state, the running job, *Offline* and the project path. |

The status chip in the top bar says one thing: *Up to date*, *Plans out of date* (the diagram changed after Generate), *Outputs out of date* (the design changed after the last export), *Outputs changed* (files in `outputs` were changed outside the tool), *Not generated*, *Made by hand* (harnesses from connections or by hand), or the running job (*Generating…*, *Exporting…*, *Checking…*). Colour is never the only sign: every state has an icon and a word, and the two states for "nothing known yet" have a pattern. **Pending** (dotted) is a value nobody has entered; **Not checked** (hatched) is a rule that could not run. Neither is a pass, and neither is empty.

**Show problem notices** (View menu, and Settings > Editing) switches off, in one step, what shows problems without being asked: **Problems (n)**, the count on the Problems tab, the status chip, the chip and badges on the diagram, the pending-values link and the *out of date* banner. It is on for the Electrical engineer and off for the Systems engineer, for each role. **Check**, the Checks tab, the Problems panel and the read-only, locked, damaged-file and sample banners always stay.

Panels you hide or move are remembered for each project; **View > Reset layout** puts them back. In a small or narrow window the tool hides panels so the diagram stays large, and says so.

### Home, the three steps and the tables

**Home** (Ctrl+7; not in the rail of the Systems engineer role) shows the open project with its counts, four buttons (**New project…**, **Open project…**, **New from an example…**, **Open the sample project**), your **Recent projects**, newest first, with how many harnesses are draft, in review or released (**Open**, **Remove from the list**, and **Clear list**, which asks first and then empties the list without touching a project folder) and the **Examples**. **Try the flatsat example** opens a copy of that example in your Documents folder.

**The program starts on Home** (decision D-223). It opens no project by itself, not even the one that was open when you closed it: Home shows *Nothing is open* with the ways to start and your recent projects, without the panels, the top bar and the status bar around it. A project you open or make there opens on the diagram (as an Electrical engineer) or on the Next step page (as a Systems or AIT engineer). Going to another area or an edit ends the start page; the **Model** area then shows the built-in sample until you open a project. Closing the window releases the project and keeps only the window's own settings and the recent list.

**Windows move on their own.** Every window the editor opens (the library, the review of a library change, the export window, the edit windows, a question) stays in front of the main window and can be moved apart from it. A window that asks something waits for the answer: until you answer it, the main window takes no clicks or keys, and a click on it brings the question to the front. The glossary, the assumptions and a change log do not wait: you can go on working beside them.

The three steps in the top bar go in order. **Generate** builds the harnesses, **Check** (F5) runs the design rules, **Release…** locks a harness as a numbered version. A step that has to wait says what to do first, for example *generate the harnesses first* or *check the design first*. When you look at part of a released harness, a banner says so and offers **Start a new version…**.

The **Device list** and **Interfaces** tables work like a spreadsheet:

- **Enter** or **F2** edits the selected cell, **Esc** keeps the old text, and **Ctrl+C** copies the selected cells.
- **Ctrl+V** pastes a block of cells copied from Excel. It is one undo step; cells that cannot take a value (a read-only column, or past the end of the table) are left out and counted in the message.
- An edit made with several rows selected applies to all of them.
- A right-click on the header chooses the columns. Numbers are right-aligned and the unit is in the header.
- The tables edit the rows that exist. A new interface comes from **New interface…** (Ctrl+I) or the import.

The **Problems panel** (Ctrl+Shift+M, or **Problems (n)** in the status bar) lists every open problem: severity, rule, object and message. Filter it with **All**, **Error** or **Warning**. Click a row to go to the object; **Details and fixes** (right-click, or Shift+Enter) opens the problem as a card in the Inspector.

### Settings

Press **Settings** on the rail (Ctrl+,). The page lists eight sections. Every setting takes effect at once and is kept for the next start; the page follows the View menu and Ctrl+K, which change the same settings.

- **Appearance**: **Theme** (*Follow the system*, *Light* or *Dark*), **Interface size** (100, 125, 150 or 200 %; it takes about a second to apply) and **Reduce motion**, which turns off the fades and slides of menus, lists and tooltips. The interface uses the bundled fonts Inter and JetBrains Mono.
- **Editing**: **Role** (*Systems engineer*, *Electrical engineer* or *AIT engineer*), **Mode** (*Guided* or *Expert*), **Snap devices to the grid**, **Show every link label**, **Show connectors on connections**, **Quick mode** and **Show problem notices**.
- **Project**: **Open the engineering values…**, the window of section 6, and the **Library folder** (since 1.8.0: **Choose…**, **Clear** and **Open the library…**; the folder that your team shares, see "The library" below). Since 4.3.0 also the **Label format** of the wire and connector labels (one undo step) and the project's **Review checklist**: one point per line, **Use the template's points**, **Take the points of a file…** and **Save** (section 9). Since 4.4.0 also the check box **Signal names name the far device** (a pin or port name such as `TTC1_TX+` names the device at the other end, so Generate gives an interface the port named after its far device and the pairing of a connection reads the name; one undo step) and the section **Signal map**: one `TEAM NAME = SIGNAL` per line (`TXP = TX+`), **Take the names of a file…** and **Save**; the device pinout and KiCad imports then write the type's name for your team's word, also inside a port (`TTC1_TXP` becomes `TTC1_TX+`), and list each rename.
- **Document** and **Harness plan** (since 3.0.0): what the Cover of every harness plan shows, and how the plans colour the ends of the wires; see "Export the harness plans" in section 8.
- **Keyboard shortcuts**: every key of the window, with a box **Filter the shortcuts…**. They are fixed and cannot be changed.
- **About**: the version, the Python, Qt and PySide6 versions, and where your settings are kept. **Help > About** opens this section.
- **Licences**: the fonts, the icons and Qt, with their licence texts.

### Your first project in ten steps

As a Systems engineer a project opens on the **Next step** page (section 5); as an AIT engineer it opens there too; as an Electrical engineer it opens where it opened before. Press **Model** in the rail (or Ctrl+1) to get to the diagram, and, as a Systems engineer, **Show panels** in the top bar for the Project tab and the Inspector. The steps below work in both roles.

1. Start the app. It starts on **Home** with nothing open. The first time, Home also asks *Who are you working as?*: press one of the three roles (you can change it later in **View > Role**); Home stays, still with nothing open.
2. **File > New project…** opens one window: choose an empty folder, give the project a name, and optionally pick an example (section 3; `first-steps` has three devices, start there). A problem with the folder or the name is written under the field. **File > New project from an example…** is the same window with the first example ticked.
3. Add devices: press **Add** in the Project tab, or use **Edit > Add device** (the Project tab is closed for the Systems engineer, so use the menu there). Pick *Computer*, then add a *Power unit* and an *Actuator (wheel)*. In a project with no device the empty diagram also has the button **Add a device**, which asks for a name first and adds a device whose connectors you define yourself (see The Devices tab).
4. Connect them. Press on a port of a device (the small square on its edge) and drag the cable to a port or a device of another one, or press **C** (or the **Connect** button above the diagram) and click the first device and the second: the window **Link connectors** proposes which pins go together from the signal names on the pins (see below). A cable let go on empty ground is kept as a cable with a **loose end** (a harness drawn by hand; see below); **Esc** while you hold the cable makes nothing; the plug on a connection's line picks up that end to plug it in elsewhere. The older way, by interface type, is in the arrow beside **Connect** and under **Edit > Connect with an interface type…**: pick a type such as *RS-422*, then click two devices; devices that cannot take it are greyed out, with the reason beside them. **Ctrl+I** (or **Add > Interface…**) opens a form for that way.
5. Look at **Problems** (right panel, or the Problems panel at the bottom, Ctrl+Shift+M). Each card says what is wrong, why it matters and how to fix it. Many have a one-click **Fix**. The **Checks** tab lists all 43 design rules with their result (section 6).
6. The top of the **Problems** tab has a **To do** list of what is left to do; a click on a line shows the device or interface.
7. Press **Generate** in the top bar (**Generate harnesses**, Ctrl+G). A preview shows what will be added; nothing changes until you press **Apply**. **Undo** takes it all back. The **Harness** tab opens (the Drawings area).
8. In the **Harness** tab pick a harness: its connectors and pins, its wires, a drawing (zoom with the wheel, change sheet with **Previous sheet** and **Next sheet**) and *Why* for the selected wire, connector or pin. The **Lists** tab (the Outputs area) shows the wire list, pinouts, BOM and test tables.
9. Save with **Ctrl+S**.
10. Press **Export…** in the top bar (Ctrl+E): choose what to look at and press **Export** to write the build workbooks and lists into the project's `outputs` folder (section 8). Tick **Include the PDF drawings** if you also want the harness drawings.

On a power interface set **Max current (A)** in the Inspector; without it the wire gauge stays pending.

**A cable with a loose end.** Drag a cable from a port and let it go on empty ground, or choose **Edit > Cable ends > Leave a loose end…**: a new harness drawn by hand gets a cable whose one end is plugged into the port and whose other end is **loose** (no connector chosen yet), drawn as a plug with a dashed outline and the words *open end*. It is saved with the project and listed under its harness in the Project tab (chip *Open end*); one **Undo** takes it back.

Drag the end to move it, or onto a port (or a device) to plug it in: its pins are paired with the port's by signal name, else by number. Click it and the Inspector shows its harness, the harness's **Origin** (*Interfaces (made by Generate)*, *Connection L1* or *Drawn by hand*), its pins and part, and **Rename**, **Use this part** (a connector part decides the end), **Plug into…** and **Unplug**.

**Unplug** makes a plugged end of a harness you drew loose again (its pins and wires stay); a harness made from a connection refuses and says why. A harness with a loose end cannot be released without a written reason (section 9).

**Connecting by the pinout** (new in 1.8.0). **Edit > Link connectors…** (Ctrl+Shift+K), or **Connect** and two devices, opens **Link connectors**. The program pairs the pins by signal name, never by position (`TX+` meets `RX+`, `PWR` meets `PWR`; an output is not paired with an output); you change, add or remove pairs and give a pin a role (Power, Return, Ground, Signal, Shield, Spare), then press **Link connectors**. With **Signal names name the far device** on (since 4.4.0), a pin named after the other device is compared without that name (`TTC2_TX` meets `RX` in a connection to TTC2), and the pins named after a third device are not offered; a note under the table says which.

Since 1.9 the window also has **Add a connector…** under each device (for a device with no connector yet; it is made together with the connection), **Pair by pin number** and **Paste a pairing…** (two columns from a table). Each shows a proposal and waits for **Accept the pairs**; nothing is paired before you accept it.

The connection is a dash-dotted line on the diagram and an entry under **Connections** in the Project tab. **Design > Check my connections** reviews them and changes nothing. **Create harness** makes a harness with one wire for each pair, only when you press it and agree; the program never makes one on its own. In Expert mode, or with **View > Show connectors on connections**, a small box at each end of the line names the connector and the pins the connection pairs; the tooltip names the way through the harness once one exists, and **Show the harness** (right-click on the line) opens the Harness tab on it.

### The Devices tab

The **Devices** tab (Ctrl+6) shows one device down to each pin. Pick the device on the diagram or in the project tree, or in the box at the top of the tab. The header gives its state (*Draft*: no interface ends on it, *In use*, *Locked* by a released harness, or *Read-only*), the number of connectors, pins and signals, and two buttons: **Duplicate** (the same as Edit > Duplicate) and **Export pinout…**.

Left, the list of the device's connectors; right, the connector's part, gender, keying and what it carries, and how its pins are allocated: *Automatic* (Generate puts the signals on free pins) or *Fixed pinout* (the signals go to the pins of their own name).

Below, the pin table: pin, signal, mode (*Free*, *Fixed*, *Locked*), interface, direction and class (taken from the interface type of the signal, empty when no type has that signal), the wire and a state. The *Function* column is free text for what the pin does (since 1.4.0). **Contact** adds the contact size and the termination (*crimp* or *solder*). The connector card has a *Label* field: text that `labels.csv` prints for the connector.

With **Contact** on there is one more column, **Cable contact** (since 1.7.0): the contact part of the library that the cable side uses on this pin. Generate copies it to the cable connector. **Cable contact…** (also in the context menu) sets it for the selected pins in one undo step. Pasted headers *Cable contact*, *Contact part* and *Cable contact part* fill it; *Contact* alone is still the contact size.

A pin can also say which way its signal runs (`in`, `out` or `bidirectional`; since 1.9.0): `import-pinout` reads a *Direction* column for it. Where it is set, **Check my connections** and the pairing proposal use it before any name. The *Direction* column of the table above is still the one of the interface type.

The **Port** column (since 2.1.0) shows the complete named port of a fixed pinout that the pin is in, and the interface on it, for example *RS422_2 (IF-012)*. A pin named `RS422_2_TX+` is the signal TX+ of the port RS422_2. The tool works the column out from the pin names; it is not stored and not exported.

**Pin rows** (since 4.0.0, format 4). The line over the pin table says where the pins sit on the face of the connector, in rows from the top: *Pins of RW1-J02  Rows: 1–11 / 12–21, from part EX-MICROD-21-F* (or *own rows*, or *none*). **Edit rows…** opens the window **Pin rows of RW1-J02**: one row per line (`1–11`, `12–21`), or **Row lengths** (`11, 10`) and **Fill**, and **Rings of a circular insert** for a circular insert. A mistake is said under the fields and keeps **Set rows** off (*pin 7 is in row 1 and in row 2*).

**Use for every connector of this part** moves the rows to the part, **Back to the part's rows** clears the connector's own rows, **Clear** empties the box. While the connector has rows, the pin table has a column **Pin row**. The rows of a part are edited in its Inspector; a connector of a harness takes those of its part, else those of the device connector it plugs into, and its Inspector shows them read-only.

The pinouts and the harness plan then show the row of each pin, and the check of power and return pins counts the neighbours on the face (Generate does not read the rows). The tool ships no rows: enter those of your parts from their datasheets. On the command line: `pin-rows`, and the *Pin row* column of `import-pinout` and `export-pinout` (section 10).

Under it the notes about the connector, for example a signal that no interface type has, *CANH* without *CANL* on a fixed pinout, or a port that misses a signal; a double-click selects the pin the note is about.

At the bottom, **Pinout as exported** shows the rows of `system/box_pinouts.csv` for this device; **Export pinout…** saves them as a CSV file or an Excel workbook.

**Save to library…** writes the device with its connectors, pinouts, parts and interface types to a *device library file* (JSON; an existing file is added to), and **Add from library…** adds devices from such a file to this project (since 1.4.0). Nothing in the project is replaced: since 2.2.0 a taken ID asks what to do (see *A device library of a project* below), and a part or interface type the project already has stays as it is. Adding is one undo step.

#### The library (new in 1.8.0)

The **library** is a folder that your team shares, on a shared drive or in a Git repository. It holds **device files** (the *device library file* above) and **subsystem files**: a subsystem is a set of devices with the connections between them, added to a project in one step. A blank project holds no subsystem. The program only reads the folder, never uses a network, and writes into it only when you press **Save**.

- **File > Library folder…** (also **Settings > Project**) chooses the folder. It is a setting of you, on this computer.
- **File > Library…** (Ctrl+Shift+O, also **Library…** on the Home page) opens the **library window**, a window of its own beside the editor that does not block it. On the left a search field (Ctrl+F) and a filter *Devices and subsystems / Devices / Subsystems* over the list; on the right a preview, the connectors and pins of a device or the devices and connections of a subsystem. **Refresh** (F5) reads the folder again. A folder that is missing or cannot be read, and a file that is damaged, are said in words in the window.
- **Add to project** (or Enter in the list) adds the chosen device or subsystem as one undo step. Nothing of the project is replaced: a device whose ID is taken asks what to do (since 2.2.0), a device of a subsystem whose ID is taken gets the next free one (`OBC-2`), a subsystem sets the subsystem of each device to its name and adds the connections between them, and it is all or nothing. **Number of these devices** beside it adds a device in that number (see below).
- **Save selection to library…** saves the devices selected in the project, as devices or as a subsystem with a name and a description. A subsystem file is never replaced: a name that is taken is refused under the field. A connection with one end on a device that is not selected is left out, and the window says how many.
- On the command line: `export-subsystem` and `import-subsystem` (section 10).

**A device library of a project** (new in 2.2.0, D-240). A project can name its device libraries in `device-libraries.json`: **File > Device libraries of this project…** (also **Settings > Project**) with **Add library…** and **Remove**. The file is written at once, outside undo, and **Save As** copies it with its paths rewritten. Without it the editor uses your library folder. A library is best a Git repository of its own, with a `library.json` that gives it a name and a `.gitignore` with `*.bak`. A device added from a library keeps a record of its file, and that record links the device (and its copies) to the library:

- **Edit > Add device**, **Add here** on the diagram, Ctrl+K and the Quick mode **Add device** window have a **From library** section. A taken ID asks: add copies of the project's device, adopt it (link it to the library and take the library's version), or add the library's device under another ID (a copy that does not follow the library).
- The Inspector and the **Devices** tab show where the device comes from and its state (*From ACME devices, PCDU00.device.json, up to date*); the library window lists the devices of the project's libraries (the line *Libraries of this project* names each with its path) and of your library folder, with a **Library** and a **Status** column, and names the source (library, Git commit, file, *not committed*).
- When a project opens and a library has a newer version of one of its devices, a notice says so (*1 device has a newer version in the library: PCDU00.*). It never changes anything.
- **Review…** (on the notice or the device) and **Review changes…** (library window) show one row per field. **Take the library's version** is one undo step with the record; a refusal says why and changes nothing. **Keep this project's** stores nothing. **Save this project's to the library…** writes the library file after you confirm.
- What the library owns: the connectors and pins, the kind, mass relevance and notes of the device. What the project owns: the name, subsystem, zone, chain and place, and on each pin its interface, its lock and an allocated signal; taking the library's version never changes them. A change that a released harness locks is refused and the harness named.
- Limits: a device renamed in the project does not follow the library (only the library's ID and its copies do); when both sides changed a device, the review shows both and you choose; a 2.1 tool may save `<ID>.json` beside `<ID>.device.json`, and then the device is offered from neither file, so update the team.
- On the command line: `libraries`, `add-device`, `update-device` and `save-device` (section 10). The command line never reads your library folder.

**A number of the same device** (new in 1.8.0). *Number of these devices* in the **Add device** window and in the **Devices** tab (with **Add copies**) says how many of a device the design has, in place of choosing a nominal and a redundant chain. Two are `ID` and `ID-R`, exactly what **Create redundant copy** makes (so a project does not change whichever way you did it); three add `ID-3`, and so on up to 10, each with the connectors of the device and its links mirrored where the other end has a free connector. It is one undo step. The number is counted from the devices that exist: it only grows, so to have fewer you delete a copy.

#### Defining a device

- **Edit > Add device > Device…** (Ctrl+Shift+N; also **Add** in the Project tab, and the button **Add a device** on an empty diagram) opens the window **Add device**: type the **Name** (for example *Star tracker*), accept or change the **ID** it suggests (`STAR1`; once you edit it, it stops following the name) and pick the **Subsystem**, and optionally a **First connector** (kind, pins, gender). **Add device** adds the device in a free slot and opens the Devices tab (the Systems engineer stays on the Next step page or the diagram). The kinds in **Edit > Add device** need no name.
- Under the connector list pick a part (type to search; the first entry is **New part…**, which also makes the mating half) and press **Add connector** (Ctrl+Shift+C goes to the picker; Enter adds). The pins are numbered from the part's pin count. **Delete connector** shows what it touches first.
- Click a cell and type, or press F2 or Enter. Enter keeps the value and goes down; Esc cancels. A pin name is checked while you type. **Add pin** (Insert) adds a pin after the current one; Delete clears the signal of the selected pins; **Delete** (Shift+Delete) deletes pins after a line that says what they touch; Space cycles the mode (*Free*, *Fixed*, *Locked*); Ctrl+V pastes cells copied from a spreadsheet, either a column from the current cell down or a table with a header row (*Pin*, *Signal*, *Mode*, *Contact size*, *Termination*, *Cable contact*).
- **Fill…** (Ctrl+L) puts the signals of an interface type on the selected pins in order (for example *CANH*, *CANL*). **Assign…** (Ctrl+Enter) locks the selected pins to an interface that ends on this device. On a fixed pinout with named ports its **Port** list puts the interface on a whole port (*Assign port RS422_2 to IF-012*). Both are one undo step; **New interface type…** is in the dialog.
- On the card, a part with another pin count asks on one line whether to resize the pins and set the gender; both happen in one step. A fixed pinout is a promise that each interface signal has a pin of its name (the card says so).
- A part or interface type made here is marked *pending* or *unverified*. The tool never approves a part. A released device shows a banner with **Start a new version…**; its spare pins stay editable, its pin names and count do not.

## 5. Guided and Expert mode

**Next step.** The first item of the rail, **Next step**, shows one page, *What to do next*: one card with one button, and the six steps of the work, each with an icon and a word (*done*, *next*, *to do*). It looks at the project and names the first step that is not done. When a check fails, a second card shows the first open problem with what to do and the buttons that apply (**Show it**, **Waive…**, **Approve …** for an unapproved part); a warning never holds the page. For the Systems engineer there are two link buttons, **Library…** and **Show everything**, which switches to the Electrical engineer role.

**Engineering values still to set.** A quiet line on the Next step page says how many there are, with the button **Set the values…**, in every role (the status bar's link is off for the Systems engineer).

**What this step uses and makes.** Under the steps, a disclosure (closed until you open it) shows the project files and outputs the step uses and makes, what you can look at, and where the project stands in all nine steps of the work; it is the table of `docs/user-manual/follow-the-workflow.md` and the command `workflow`.

**As-built records.** The AIT engineer has a button **As-built records…**, which opens the **As-built** page: the values that were recorded about the build, what is missing and what is out of its limit, with **Import the filled-in sheet…** and **Save the sheet to fill in…** (`import-asbuilt`, `export-asbuilt`, `asbuilt`; the page never says that anything passed).

A project that has connections between connectors but no harness and no interface is offered **Create harness** (it shows what it will add and asks first, see section 4); a project with no device is also offered **New harness…**, to make a harness by hand.

**Your role.** The editor has three roles: *Systems engineer* (devices, the connections between them, subsystems, the library, the checks), *Electrical engineer* (connectors, pinouts, harnesses, wires, the engineering values, the models) and *AIT engineer* (the build data, the build sheets, the outputs, the as-built records and the workflow; since S9). The *Electrical engineer* is the role that was called *Electrical / AIT engineer*. They replace the *Simple* and *Full* workspaces of version 1.7.0.

At the first start Home asks once, *Who are you working as?*, with the three roles as big buttons on the page itself (no window of its own); until you answer you are an *Electrical engineer*, and a choice in **View > Role** answers it too. After that the role is a setting in **View > Role** and under **Settings > Editing**, and it takes effect at once.

A settings file that already holds values and no role is an *Electrical engineer*, which opens a project where it opened before and shows everything. A role is a view, never a permission: it locks nothing and is not stored in the project.

The Systems engineer sees less. The project tree, the inspector and the Problems panel start closed (**Show panels** in the top bar opens the tree and the inspector together), the minimap and the legend are off, the status bar keeps the save state, the running job, *Offline* and the path, and the tools above the diagram are **Select**, **Connect**, **Add device** and **More**. The rail lists **Next step**, **Model**, **Checks**, **Versions** and **Settings**; **Home**, **Drawings** and **Outputs** are not listed (the area you are in always is).

The Systems engineer's menus leave out the entries for wires, harnesses, zones, alignment, the interface-first way (with the import of interfaces), the imports of segment lengths, the ampacity table and KiCad netlists, the diagram's drawing options, the versions of a harness, the engineering values, and the Go entries for the Harness, Lists, Interface table and Device list. Nothing is removed: each item keeps its shortcut, and Ctrl+K finds it. Each role keeps its own layout. The problem notices are off for the Systems engineer.

**Quick mode** (since 1.14.0) is not a fourth role but a short layout on top of any role, for a quick block diagram of a set-up with no checks and no paperwork. Turn it on in the **Role** button's menu (below the three roles), in **View > Quick mode**, on the **Settings** page or with Ctrl+K. The rail then lists only **Model**, **Home** and **Settings**; the top bar keeps the project name, **Undo** and **Redo**, the **Role** button, a **Quick** marker (click it to leave Quick mode), **Search** and one button, **Export diagram**; problem notices are off. Nothing is locked, no project file changes, and every hidden thing is still in the menus and in Ctrl+K. The five steps:

1. **File > New project…**, choose an empty folder and type a name.
2. Press **Add a device** (the empty diagram, or **Edit > Add device > Device…**, Ctrl+Shift+N) and type a name; a kind is optional. The tool makes the ID, a free place and a connector. Add a second device the same way.
3. **Connect** the two: press on a port of one device and drag the cable to the other, or press **C** and click both. The two are joined at once, as one undo step, with the message *Connected A and B* and the buttons **Undo** and **Edit pairs**.
4. Press **Export diagram** (**File > Export diagram…**) and choose a file name: the tool writes `<name>.svg`, `<name>.pdf` and `<name>.png`. It needs no project folder, no Generate and no check.
5. To go back to the full layout of your role, click the **Quick** marker.

The same steps, with what Quick mode hides, are on the manual page `docs/user-manual/quick-diagram.md`.

The role is not the mode. Guided and Expert change only how much the diagram shows:

- **Guided** (default): you work with devices and interfaces. The tool chooses connectors and pins and marks its choices as *auto-filled* until you confirm them.
- **Expert**: you also see each connector of a device and can choose the exact connector for every end of an interface.

**Several interfaces on one connector** (since 2.1.0). In Expert mode a connector that already carries interfaces takes one more while it has room; the tool counts the room the way Generate places the pins. A full connector is refused with the reason, and a list of an end shows it as *J1: Full*. A note says when Generate will make a second harness with its own plug on the connector (the segmentation `per_connector_group`, since 2.3.0, joins it as a branch instead), or when a released harness plugs into it. In Guided mode the tool first takes a free connector; only when none is free does it take a free complete port of a fixed pinout.

In the Inspector each end on a fixed pinout with named ports shows its port, for example *Port RS422_2 (pins 5-8), chosen by Generate*; **Choose port…** locks the interface to the port you pick, in one undo step, and frees the pins Generate gave it before. Generate gives the other interfaces the free ports in name order (`RS422_2` before `RS422_10`), one port each. A device's Inspector has one **Confirm** for each interface whose connector the tool chose.

Since 4.4.0 **Unassign from interface** in the Devices tab keeps the names of the pins of a fixed pinout, so a port it frees can be chosen next. With **Signal names name the far device** on (Settings > Project, since 4.4.0), Generate gives an interface the port named after the device at its other end first (`TTC2` for the interface to TTC2) and never a port named after another device.

**Choose port…** then lists the far device's port first (*TTC2 (pins 5-8), named after TTC2 at the other end*) and marks the others (*TTC1 (pins 1-4), named after TTC1*). When an end uses another device's port, the Inspector says so under it (*IF-001 goes to device TTC2 but uses port TTC1 of OBC1-J01 …*), as `verify` does (`port_far_device`).

Switching modes never changes your data.

### Reading a dense diagram

A system with many devices has many links. The editor makes them readable in these ways:

- **Pictures tell the kinds apart.** A link carries the picture of its kind: a bolt for power, a ground symbol, a bus with end stops for CAN, two arrows for a differential pair (RS-422, LVDS), a bus with drops for RS-485, a node with branches for SpaceWire, two boxes for Ethernet, a sine wave for an analog signal, a square wave for a discrete signal, a spark for a pyro line, a ring for RF coax. A link with twisted-pair signals is drawn as two lines, a redundant link is dashed. The legend (button at the bottom left of the diagram; **View > Show legend**) shows the pictures the project uses.
- **Devices look like what they are.** A device carries the picture of its kind in a badge at the left of its header (a cell for a battery, a wheel, a chip for a computer, a star for a star tracker, a dish for an antenna, a plug for ground support ...), a band of the colour of its family down its left edge, and a badge shape (square, circle, hexagon or octagon) for the family; zoomed out, a box has the same band and badge and a faint tint, so a diagram of 23 devices can be told apart at a glance. The tool reads the kind from the name of the device, then its ID (`BAT1`), its subsystem and the links it carries; a device it cannot place stays a plain outlined box. The tooltip and the Inspector say it in words (*Looks like: Battery (from the name Battery)*), and the legend lists the kinds in the diagram; to change a look, rename the device or set its **Kind** by hand in the Inspector (*Automatic: Battery* is the first entry; the kind is stored on the device only when you set it). The block diagram that `export` writes and the pictures of **Export diagram** draw the same looks, in the light colours, with a key to the kinds (`docs/user-manual/telling-devices-apart.md`).
- **Connectors are drawn as they look**: a flange with screw holes and the shell in front of it: a tapered D for a D-sub, a rounded block for a Micro-D, a round shell, an RJ45 plug, a coax ring. The size and the dots follow the pin count, which is also written as a number. **Gender is black or white**: a male connector (pins) is drawn solid, a female connector (sockets) as an outline, and a connector whose gender is not set with a dashed outline; the legend says so. The harness drawings and the mating matrix state the gender of every cable connector in words. In Expert mode a dashed line splits the device into a left side and a darker right side (ports sit on the edge of their side), and every port reads from its edge inwards: the designator (J01), the connector picture and the pin count. In Guided mode a device shows its connectors as small pictures. What a link carries is drawn on the link.
- **Numbers appear when they exist.** A power link shows e.g. `28 V · 5 A` beside its picture, but only what somebody entered; nothing is filled in. In a diagram of more than 30 links the numbers show for the selected, focused or hovered link; *View > Show all link labels* shows them everywhere. Hover a link to read its name, type, values and ends in words.
- **Labels slide along their line** (since 1.16.0). The pill of an interface, the label of a connection and the connector box at each end of a connection can be dragged when they hide something; each one follows the pointer along its own line, round the corners too, and stops short of the devices at the ends. It keeps its place when you move the devices; **Undo** puts it back, and **Reset label and line positions** in the right-click menu returns the label and the line to the places the tool chose. The places are kept in `diagram/marks.json`, which is not the design: it changes no hash and no written file. The vertical piece of a connection line, and of an interface line, can be dragged sideways.
- **Click a device or a link.** Only its links stay in full colour; everything else fades. Click the empty background or press Escape to see everything again. This is the quickest way to answer "what is connected to this?".
- **Show** (the list at the right end of the Model tab bar, *All interfaces* by default; **More > Show only** for the Systems engineer) fades everything except one signal class, one connector or one bundle. It can be combined with a selection.
- **Links run in lines.** Each link leaves on the edge that faces the device at its other end, goes sideways into the gutter between lanes, runs up or down in its own track, and enters the other device sideways. Links between the same two lanes run side by side, ordered so that they cross as little as possible.
- **Arrange diagram** (View menu, Ctrl+Shift+L, or the button at the right end of the Model tab bar; **More** for the Systems engineer) puts the devices in order and keeps room for each one: a device with many connectors is tall in Expert mode, and the devices around it make way. One undo step restores the old positions.

Zoomed far out, a device shows its ID and each kind of link its own dash pattern and a small picture; zoom in to see pictures and numbers.

### Marks on the diagram

- **Problems, warnings, values to enter, not checked.** A device or link that has open findings shows a small badge with an icon and a count: problems, warnings, values still to enter (*V ? · A ?* on a power link), and *not checked*. Click a badge to select the object; its problems are in the Problems list. Hover a badge to read what it counts. Before the first check has finished every object shows *not checked*, so a clean card is never mistaken for a passed one.
- **Locks.** An object that a released harness holds shows a lock and the harness and its version (*W001 1.0.0*), and a faint tint. The tooltip says who locks it and what stays editable.
- **Auto-filled.** A card with connectors the tool chose shows a dashed *n auto* chip, in Guided mode too; hover it to read why they were chosen and that nobody has confirmed them yet.
- **State of the harnesses.** A chip in the top left of the diagram says *Harnesses out of date*, *not generated yet*, *Outputs out of date*, *not exported yet* or *up to date*.
- **Card pictures and tags.** A card shows a picture of its kind of device and the number of connectors (*12 conn*). FLIGHT or GROUND tags are a viewer setting: right-click a device and choose **Tag zone … as**; they are not saved in the project.

### Moving around and selecting

- **Click** selects one item. **Shift+click** or **Ctrl+click** adds or removes, a **drag on the background** draws a rectangle, **Ctrl+A** selects all. With several devices selected the Inspector shows what they have in common; **Delete**, **Duplicate** (Ctrl+D), **Align** and **Space evenly** (Edit menu) act on all of them as one undo step.
- **Drag a device anywhere** (since 1.16.0): past the edge of the diagram, above the first lane or to the left of it. The diagram grows to hold it, the scroll bars follow, and the view scrolls by itself when a device or a cable nears the edge of the window. Nothing snaps back, and nothing keeps one device from lying over another; a move is one undo step.
- **Ctrl+wheel** zooms at the pointer, the wheel scrolls, **Shift+wheel** scrolls sideways, the **middle button** or **Space** with a drag pans. **F** fits everything, **Shift+F** zooms to the selection, **Ctrl+0** shows 100 %. The zoom level is at the right of the status bar.
- **Ctrl+F** finds a device or link by ID, name, connector or type and marks every match; Enter goes to the next. **Double-click** a link or device (or press Enter on it) opens it in the **Harness** tab; a connection line opens the window to edit its pairs.
- **Right-click** shows a menu with the same actions as the menus; an entry that cannot be used stays in the menu, greyed out, with the reason.
- **View > Show legend**, **Show overview map** and **Snap to grid** switch overlays and the grid; hold **Alt** while dragging to place a device freely.

## 6. Problems, checks and waivers

- **Error**: must be fixed. Errors cannot be waived.
- **Warning**: fix it, or **Waive** it with a reason of at least 10 characters. Waived warnings stay visible in the report with their reason. A waiver belongs to the finding it was made for (since 1.11.0): if that finding later says something else, the waiver no longer applies and the problem is open again. Its card names the earlier reason, the *Waiver* column of the **Checks** tab reads *Waiver no longer fits*, and the DRC report lists it under *Waivers that no longer fit*. Waive it again if the reason still holds.
- **Note**: information, for example *not checked because a value is still a placeholder*.

The quick checks run on every edit. The design rules (43 of them, four of which review the connections between connectors: **Design > Check my connections** shows only those) run in the background a moment after you stop editing, or when you press **Check** (F5); the top bar says *Checking…* while they run, and the status bar shows the job with **Cancel**. The **Problems** cards say when they are checking, and a header such as *43 rules: 20 passed, 2 failed, 12 not checked* says how it went.

**The electrical checks of wires you drew** (since 4.2.0). Four of the rules read the device pins at the ends of the wires of a harness you drew or made from a connection, since such wires have no interface type:

- *Twisted pairs* (a warning): two wires of a signal pair, such as `TX+` and `TX-`, that no twisted pair, shielded pair or quad holds together.
- *Shielded signals* (a warning): a wire whose signal its interface types shield, in no shield. Select the two wires of a pair and **Group** them as a shielded pair to answer both warnings at once.
- *Signal levels* (an error that may be accepted as a deviation): a wire that joins two pin **Levels** your project keeps apart. The list of levels to keep apart is yours, empty in a new project: *Settings > Engineering values*, *Signal levels kept apart* (`28V + 3V3`). Until you fill it in the rule says nothing, and a note says that the levels were not checked.
- *Directions of drawn wires* (an error): two outputs, or only inputs, on one wire.

The **Checks** tab (Ctrl+4) has one row for each rule:

- A strip on top counts the rules *passed*, *failed*, *not checked* and the *pending values*; each count is a button that filters the table. The status-bar link *n values pending · n rules not checked* opens the same tab. When the design changes, the tab says *Out of date* until the rules have run again; **Check again** runs them now.
- **Result** is a chip with an icon and a word: *Pass*, *Fail*, *Not checked* (the rule could not run) or *Pending*. *Pass (placeholder values)* means the rule passed on values nobody has reviewed. Click the **Result** header to put the worst first.
- **Fix all (n)** (top right of the tab) applies the one-click fix of every open problem that has one, as one undo step; n is how many there are, and its tooltip says which kinds of fix (for example *Choose connectors automatically (2)*). It never confirms a connector the tool chose: confirming says that a person looked at it, so those stay open for you (the *Confirm connectors* button on the problem itself does it). It is greyed out, with the reason in its tooltip, when n is 0 or the project is read-only. A fix that a released harness locks is left out and named in the message; the rest are done. Connectors the tool chooses this way are marked *auto* until you confirm them.
- Select a rule to see what it found, what it needs, and the requirement IDs it serves. Press Enter on an offending object, or double-click it, to show it on the diagram. Ctrl+F filters the rules.
- A rule that is *not checked* names the value it waits for and has **Supply value…**. It opens **Engineering values**: every value the rules need, grouped by config file, with its device, a *placeholder* toggle and the reason when a value is refused. **Apply** (Ctrl+Enter) sets all your changes as one undo step and the checks run again. Values locked by a released harness are shown disabled with the reason. The tool never supplies a number itself. **Design > Engineering values…** opens the same window.

## 7. Generating harnesses

- **Wire colours**: *Edit > Wire colours…* sets one colour for each signal (PWR, RTN, CANH ...), from the IEC 60757 colours. The wires take them the next time you generate, the *Colour* column of the wire table in the **Harness** tab and of the wire list in **Lists** shows them, and the drawings draw them with the colour code as text. Nothing is preset: a signal with no colour is drawn grey. A wire between two different signals (`TX+/RX+`) takes the colour of the first.

- **Shield ends** (since 1.10.0): a coax group gets a 360 degree backshell at both ends, whatever the grounding concept says, also when you group wires as a coax. Twisted pairs, shielded pairs, quads and overall shields follow the concept (`shield_end_a`, `shield_end_b`).

- By default one harness is made for each pair of device connectors. Nominal and redundant chains, and pyro lines, never share a harness.
- Pins are chosen by rules (power first, pairs side by side, pins you locked in the harness file never moved). **Why is it like this?** shows the reason for each choice.
- Generating again keeps IDs, the wires you edited and the pins you locked, never touches released harnesses, and shows a report of what was added, changed and removed.
- **Edit wire** (since 1.4.0): in the **Drawings** area pick one or several wires and open the **Edit wire** tab beside **Why**. It sets the gauge, type (a wire part of the library), colour and length, the strip length at each end (**Strip A (mm)**, **Strip B (mm)**; since 1.7.0), a label that the wire labels print instead of the signal name, and a note. **Apply** (Ctrl+Enter) changes only the fields you touched; gauge, type, colour and length lock the wire so Generate keeps them, strip lengths, label and note are always kept. **Reset to generated** gives the wires back to generation. The same tab draws wires of your own (**New wire**: a connector and pin at each end; Generate keeps them, and you can move their ends or delete them), allows several wires on one pin (the design rule *Several wires on one pin* names them) and twists or shields selected wires together (**Group**: twisted pair, shielded pair, quad, coax or overall shield; **Ungroup** takes a group you made apart; **Change group…** changes its kind, wires and shield ends). **Edit all wires…** (also Edit > Edit all wires of the harness…, Ctrl+Shift+B) sets the same gauge, type, colour and length on all wires of the harness, the selected wires or the wires of one signal in one step, and locks them like an edited wire. At the bottom the **Labels** section gives the harness and a cable connector a label for `labels.csv` (a box connector has a **Label** field on its card in the **Devices** tab), and the **Devices** pin table has a **Function** column for your own words about what a pin does. A released harness cannot be edited.

- **New harness** (since 1.5.0): a harness needs no interface. In the **Drawings** area press **New harness…** (or Edit > New harness…, Ctrl+Shift+H) and type a name. The **Connectors** tab beside the drawing adds its cable connectors (a part of the library, optionally plugging into a connector of a device, optionally with pin names of your own), sets the function, termination, contact size and contact of a pin, and deletes a connector that has no wires. Under **Edit connector** you change a connector later (part, gender, keying, name) and under **Pin of a connector** the signal and role of a pin; **Add pin**, **Rename pin** and **Delete pin** change the pin set. Draw its wires in **Edit wire**. Generate leaves such a harness as it is. One that Generate made takes no new connector, but its connectors can be edited (part, gender, keying, the details of a pin): the connector then belongs to you and Generate keeps it, until **Give back to Generate** (its name, pins and contacts keep following the device).

- **Build data** (since 1.7.0): what a technician needs and the design does not give. The strip length of each wire end is in the **Edit wire** tab; **Apply strip lengths to all wires of this harness** fills a whole harness. The contact on a pin of a generated harness is set on the device's pin (**Devices** tab, **Cable contact**); on a harness made by hand it is the **Contact** of the pin form in the **Connectors** tab (**Contact for all pins of this connector** sets a whole connector). The crimp tool belongs to a contact part: click the part in the project tree and use **Crimp tool** and **Set tool** in the Inspector.
- The **Accessories** tab (right of **Connectors**) lists the sleeving, heat shrink, labels and backshells of a harness with ID, kind, part, what they go on, position in words, length of one piece, quantity and note. **Add accessory** takes the next free ID (ACC-001, ...); **Change accessory**, **Delete accessory** and **New accessory** do what they say. It is off for a released harness. Nothing is computed from any of these values and the tool sets none of its own; `harness-design-studio import-build-data` reads them from a table.
- A wire gauge stays **pending** until the derating values exist and the lengths are known (section 11, What an engineer must fill in). The tool never guesses an engineering value.

### Branching harnesses

Since 2.3.0 a harness can branch: one plug on each device connector, and the wires leave the main bundle at a **branch point**. A **segment** is the bundle between two nodes (a connector or a branch point); it is measured from the rear of a connector to the centre of a branch point. A wire is as long as the segments on its path; Generate adds its service loops.

- **Generate:** a new project starts with **Per connector group** (since 2.4.0): Generate makes one harness for the interfaces of one device connector, with one plug on it, and branches to the far connectors. A project made before keeps its choice; in **Settings > Project**, **How interfaces are grouped into harnesses**, choose **Per connector group**, and the next Generate joins the harnesses that plug into one device connector into one harness that branches. When a project that groups per connector pair has a device connector with plugs of several harnesses, a notice after Generate offers **Make one harness that branches** once (one undo step, then **Generate again**). Connectors wired in a ring are not joined (`branch_not_built`).
- **Routing table:** in the **Harness** tab, under the wires, one row per segment and one per branch point. Double-click a length to type it in metres; Generate keeps it. For a harness you drew, **Add branch point**, **Add segment…**, **Rename…** and **Delete** change the tree.
- **Diagram:** a cable dragged from a port that a harness you drew plugs into is a new leg of that harness. Drag a branch point to move it; no output goes out of date. **Join into one harness…** (Expert mode, the menu of a connector) joins two harnesses you drew on one device connector; the **Problems** panel offers **Join into one harness** or **Use per_connector_group** on a connector with two plugs.
- A shield group runs between two connectors: a group across a branch is refused. More: `docs/user-manual/branching-harnesses.md` in the repository.
- **Lengths to the face** (since 5.0.0, format 5): the segments that end at a cable connector run to its rear unless **Settings > Project**, *Segments are measured to*, says the mating face, or the Inspector of the connector (*Lengths measured to*) says it for that connector. At a face end the depth of the connector part and of each backshell on it (*Depth (mm)* in the Inspector of the part, or the column *Depth (mm)* of `import-parts`) is taken off each wire, so a length stays a length from rear to rear; a face end without a depth leaves its wires without a length (`length_depth_missing`). More: `docs/user-manual/lengths-to-the-face.md` in the repository.
- **Splices** (since 3.0.0, format 3): a splice joins several wires inside a harness you drew, for example a power line from one device to two others. In the **Harness** tab, under the routing, **Splices** lists every node of each splice with its wires: choose a splice part (a part of the category *splice*; import one first, the template `splice-parts-EXAMPLE.csv` has an example) and press **Add splice**; choose a wire in the wire table and a node in the list and press **Splice this wire** to cut the wire there; **Delete splice** removes a splice and joins two wires on a node back into one. Each is one undo step. A wire can also be drawn to a node that has wires already. The tests of the harness follow the nets through the splice (one continuity test per pair of ends, one isolation test per net), the wire list gets a column **Via**, and the design rule *Several wires on one pin* leaves the nodes out. `explain DIR W001-X1` shows the nets of a splice and `routing` lists the splices. The harness plan follows the splices too: the ends of the plan are found through them, a row lists every far pin its wire reaches, and the wires beyond a splice are under *Further wires*. More: `docs/user-manual/splices.md` in the repository.

## 8. Outputs

`outputs/` contains, for every harness: the build workbook (`<ID>_build.xlsx`, see below), wire list, pinouts, BOM, mass and length, continuity and isolation tests, labels, a WireViz-style YAML file and an Excel workbook of the data tables. The PDF and SVG drawings of the harnesses (SVG for the A3 sheets, PDF for A3 and A4) are written only when you ask for them.

For the whole system: block diagram, harness overview, BOM and mass and length, box pinouts, mating and traceability matrices, DRC report and findings, change log, version report, a system workbook, and one JSON file with the whole model.

Every file carries the tool version and a model hash. The status chip in the top bar and the header of the **Harness** tab show whether the outputs are up to date. Details are in `docs/OUTPUTS.md` in the repository (it is not installed with the app).

A project that has connections (**Link connectors…**) also gets the **connection list** (`system/connections.csv` and `connections.xlsx`: one row for each pair of pins, with the device, connector, pin, signal and role at both ends, the interface type, the harness and a note); the connections are drawn with their IDs in the block diagram and listed in the traceability matrix. The list needs no harness: **Export…** works for a project with connections and no harness.

The **build workbook** is the file to build a harness from. **Start here** says whether the harness is ready to build and what is missing; **Cut list** lists the wires in cut order, with their colours and strip lengths; **Connectors** has one block per connector, pin by pin, with the contact, the crimp tool and tick columns; **Parts**, **Accessories**, **Labels** and **Tests** follow, with empty columns for the result; **About** names the version and design. A missing value reads *to fill in*. Work on a copy: a changed file in `outputs/` fails the output check.

Since 4.3.0 the build workbook ends with a sheet **Review**, before **About**: the release entry of the version, the project's review checklist with a column **Done (x)**, every finding about the harness with its state and whether it stops the release, the values still open and the sources to look at (the ICD of each device connector, the page of each part). Tick a printout, or a copy saved outside `outputs/`.

A harness with a branch point also gets `segments.csv`, a **Routing** sheet in its build workbook after **Cut list** (the segments with their lengths and wires, then the branch points) and a **Segments** sheet in `<ID>.xlsx` (since 2.3.0). A straight harness keeps its files.

The build data shows in the tables only where it is used: the wire list gets *Strip A (mm)* and *Strip B (mm)*, the pinouts get *Contact*, a harness with accessories gets `accessories.csv`, and the bill of materials counts the contacts used on pins and the accessory parts (pieces as *ea*, parts with a length as metres *m*).

In the pinouts, a cable pin with no signal of its own shows the *Signal* and *Interface* of the wires that end on it (different values joined with `;`; since 1.10.0). While any interface has a requirement ID, the wire list gets a *Requirement* column and so does the traceability matrix.

A wire part can say how many conductors one metre of it carries (`conductors`, 2 for a twisted pair; the *Conductors* column of the parts import). The BOM and the mass then count the metres of the cable, not of every wire (since 1.11.0). The tool does not guess it: set it on your pair parts.

**Export…** (top bar, File menu or Design menu, Ctrl+E) opens the **Export outputs** window; a project that has harnesses or connections but no folder yet first asks where to save it, with a folder chooser. The window shows the output folder, a tree of harnesses and documents, the check box **Include the PDF drawings**, the check box **Include the open data (JSON and CSV of every result)** (the files of `export-data`, written into `outputs/data/`; off until you tick it) and, once the export has run, the list of files written with **Copy path**, **Reveal in folder**, a picture of the selected drawing and **Copy selection to folder…**.

The editor opens no file: **Copy path** (or Enter, or a double-click) puts the full path of the selected file on the clipboard, to open it where you choose; **Reveal in folder** (Ctrl+Enter) shows its folder in the file manager.

The export always writes the complete set; the ticks in the tree choose what the list shows and what is copied.

**File > Export diagram…** writes only the block diagram of the devices and their connections, as `<name>.svg`, `<name>.pdf` and `<name>.png` in a place you choose. It needs no project folder, no harness and no check, and writes nothing into the project (since 1.14.0). The picture shows the looks of the devices (since 1.16.0).

The harness drawings are written only while **Include the PDF drawings** is ticked; it starts ticked when the last export into the folder had them. A problem found by the self-check, or a write error, stays in a notice in the window and nothing is written. The project must be saved to a folder first.

### Export the harness plans

Since 3.0.0 the export can also write a **harness plan** for each harness, `harnesses/<ID>/<ID>_plan.ods`: a spreadsheet in the layout of the users' harness plan template, with formulas, next to the build workbook. Tick **Include the harness plans (.ods), one per harness** in the Export window. The box starts ticked when the last export into the folder had the plans.

An export with the box unticked into a folder whose last export had plans removes them, and the window says so: *The harness plans of the earlier export were removed; tick Include the harness plans to write them again.* To open a plan in a spreadsheet program such as LibreOffice Calc, use **Copy path** and paste the path into its *Open* window, or **Reveal in folder**. A harness with a splice gets a plan too: its rows follow the wires through the splice, and the wires beyond it are under *Further wires*. A plan changed after the export fails the output check, so work on a copy.

Since 3.1.0 the harness sheet of a plan has the template's two search boxes: type a text into `I3` (Function) or `M3` (Shielding) in place of `#`, and the cells of that column in the rows of the near connectors that contain it, without regard to case, show in red bold. An empty box marks nothing. Search in a copy, or close the plan without saving.

What the Cover shows is set in **Settings > Document**: the system code, the title, the company and up to eight contact lines (**Add line**, **Remove line**, **Move up**, **Move down**; double-click a cell to edit it). An empty field shows what the Cover takes instead. The data is saved in `project.json`, so a name, a phone number or an e-mail address goes into the project's Git history; a role address can stand in for a person.

The number, version, release and title of one harness's plan are in the Inspector of that harness, under **Plan document**: type them and press **Set** (one undo step). The *Plan document version* is the document's own version; while it is empty, the Cover shows the harness version. A release does not lock these fields.

**Settings > Harness plan** sets how the plans colour the ends of the wires. By default each end shows the wire's colour. *By pin number, from a colour code* gives an end the colour of its pin from a code that names the connector part of that end, as for a connector with pigtails. **Add code…** makes an empty code; type its parts and paste its table with **Paste pins and colours** (two columns, pin and colour, from a spreadsheet or a CSV file).

**Use the example colour code…** adds the code of the users' template (pins 1 to 37) for the connector parts you tick. It is an example, not a standard and not a supplier's table: check it against your supplier's pigtail code, then untick **Example**. The section also lists the note lines of the plans' Notes sheet and the notes of `check` on the plans: a pin a code does not list, a code still marked as an example, a plan of a harness that is gone. The settings are saved in `config/harness_plan.json`, which is removed when every value is back to its default.

In the **Devices** tab, the pin table has a **Level** column (the level from the device's interface control document, such as `RS422-3V3`), the **Role** list has **Signal ground** (the word `SGND` of the plan), and the connector card has **Source**, **Source version** and **Source link** for the document the pinout comes from. The Inspector of a part has **Link**, a web page such as a datasheet, with **Copy link**; the library window lists the parts of a device with their links. The editor opens no browser: **Copy link** and the source link's **Copy** put the link on the clipboard, to paste where you choose.

The **Lists** tab (Ctrl+3) shows the same tables on screen for one harness: **Wire list**, **Pinouts**, **BOM**, **Mass and length**, **Test tables**, **Labels** and the **System BOM**. Click a header to sort, type in the filter box, press Ctrl+C to copy the selected cells as text, and **Export table** writes the rows you see as CSV or Excel. **Only pending or not checked** keeps the rows whose value is still open.

Under the lists, **Exported files** (the Outputs area) shows every file of the `outputs` folder: file, document, harness, format, size, time written, SHA-256 and a state. The state is *Matches export*, *Changed since export*, *Missing* or *Not in the export*, compared with the `manifest.json` the export wrote. The checksums are worked out in the background from the files on disk. **Copy path**, **Reveal in folder** and **Copy to folder…** act on the selected files (the editor opens no file; Reveal shows only the folder); **Verify** reads the folder again. Nothing in this list changes a file.

Outputs are checked a second time by a separate routine before they are written (every cell of the tables, the pins and signals in the drawings, the PDF texts and the sheets of the workbooks are compared with the design). If that check fails, nothing is written. Export is refused for a project that is read-only or has damaged files. The PDF drawings use the Windows-1252 character set: a character outside it (for example the ohm sign) shows as `?` in the PDF, and the export warns and names each such character; the SVG keeps it. The `outputs` folder is always safe to delete and make again.

## 9. Review, release and versions

1. Make the design pass: no errors, plans current, every wire sized and measured.
2. **Export…** and review the outputs.
3. Open the **Versions** tab (Ctrl+5), or the **Harness** tab, and pick the harness. **Submit for review** (optional; **Open in review** in the Harness tab), then **Release…**. Type your name and a comment (at least 10 characters). A harness with a loose cable end asks for a **reason for releasing with a loose end** too (at least 10 characters; it is kept in the change log). Anything that blocks the release is listed in plain words, and under the form a line says what is still missing for the button to work. The window lists **What this release locks** (for example *18 wires, 198 pins, 9 interfaces, 3 parts, 1 interface type, 5 config files*) as a tree you can open; a config file that is still a placeholder is marked *Pending*. While a configuration file is still marked as a placeholder, the window also asks for a written reason (at least 10 characters); it is kept in the change log and the baseline. Once an engineer has reviewed the values and cleared the mark, no reason is asked. The same holds for the parts: while the harness uses parts that are not approved (or are example data), the window asks for a second written reason.
4. The harness is now **Released** (locked): it, the interfaces it carries and the pins it uses cannot be edited, and neither can the parts, interface types and configuration values it uses (importing parts or applying a profile that would change them is refused). A lock shows on the diagram, in the tree and in the Inspector, and a refused change says why and offers **Start a new version…**. A baseline (frozen snapshot) and a change log entry are stored. Once you have saved a release, **Undo** is off for that step; to change the harness start a new version.
5. To change it: **New version…** (in the Versions tab and the Harness tab). Choose the kind: **Major** (not compatible with the versions before it), **Minor** (adds something and stays compatible) or **Patch** (a fix that stays compatible); none is chosen at the start, and each choice shows the version it gives (*1.0.0 → 1.1.0*). Choosing **Major** shows a note: the harness plan template gives an incompatible harness a new ID instead (TH01 becomes TH02); you can go on. The window says what happens (the next version becomes a draft, the released one stays as a baseline) and lists what becomes editable and what stays locked because another released harness uses it. The old version stays available.
6. Until the review starts you can choose the kind again: **New version…** on the draft opens **Choose the kind of version of W001 again**, works the version out again from the released one and records *version changed* in the change log.
7. When the version is minor or patch and the change moves a pin at a device (a cable connector's part, gender, keying or the device connector it mates with, or a wire added, removed or moved at such a connector), the review and release windows show a note: *This version changes the pinout at a device …*. The note blocks nothing.

**The Review page** (since 4.3.0; **Review** on the rail of the Electrical and AIT engineer, **Open the Review page** on the Next step page, **Review page** in the Versions tab, **Go > Go to Review**) shows one harness at a time, from the same rows as the Review sheet: the project's review checklist with a box to tick for each point (**Tick all**, **Clear**), the findings of the harness with **Show**, **Explain**, **Waive…** and **Accept as deviation…**, the findings of the whole project, the values still open and the sources with **Copy link** and the library state of each device.

The ticks stay on this computer and go when the checklist or the design changes. **Release…** on the page opens the release window, which shows the note it adds to the comment (*Added to the comment: [Review checklist (26 points, list 8b3d7a5b), recorded by …]*); `release --ticked` does the same on the command line. No point stops a release: the note names the points not ticked. The tool ticks nothing and says of no point that it passed. A project without a checklist shows a sentence that says how to set one (Settings > Project).

Before 3.0.0 a harness had revision letters (A, B, C). The upgrade to format 3 made them versions, the Nth letter N.0.0: A is 1.0.0, B is 2.0.0.

Who changed the design last: when the project folder is inside a Git repository, a line under the buttons names the last commit of that repository (who, when, its first line, short id and branch). The tool reads it from the repository's files; it does not run Git, needs no network and keeps no e-mail address. It is the last commit of the whole repository, and changes made since are not shown.

A project can require three different people for a release: the author, the checker and the person who releases it. It is off unless you switch it on with `harness-design-studio config DIR --distinct-roles on` (the editor has no switch for it). The review and release windows then say so and ask for the checker.

The **Versions** tab shows one timeline of every review, release and new version, with a filter for one harness and chips for the event and the baseline. Under it, **Compare version … with …** lists what differs between two versions, or a version and the working design, grouped by kind with counts; **Mark on diagram** marks the changed devices and interfaces and **Clear marks** removes the marks. In the differences, each row is tinted by the kind of change, and a line says what the released harness locks.

The **More** menu of the **Harness** tab (Drawings) has **Changes…**, **Change log…** and **Delete harness** (not possible once the harness is released; a generated harness comes back the next time you generate); the same three are in the Design menu and in the context menu of a harness in the Project tree.

Export the outputs again after a release so the build workbook (and the drawings, if you export them) show *released*. The release check looks at the harness (gauges, lengths, open errors) and at whether the configuration files are still marked as placeholders. It cannot judge whether the values are right; that stays a decision for a person.

## 10. Command line

All commands take the project folder. Exit code 0 means success, 1 means the project has errors or a step is blocked, 2 means usage error or unreadable project (this includes a project with damaged files, which every command except `validate` and `check` refuses), 130 means interrupted with Ctrl-C. Commands that import data take `--dry-run`: they show what they would do and change nothing.

| Command | What it does |
| --- | --- |
| `harness-design-studio new FOLDER [--template NAME] [--name TEXT]` | create a project from an example (`harness-design-studio new --list` shows them) |
| `harness-design-studio templates FOLDER` | copy the import templates, CI scripts and the review checklist to a new folder |
| `harness-design-studio library DIR [--library-name NAME] [--library-version V] [--library-source TEXT] [--library-date YYYY-MM-DD]` | show or record where the parts library comes from |
| `harness-design-studio schema FOLDER` | write JSON Schemas of the project files for editors that complete and check JSON |
| `harness-design-studio validate DIR` | check a project for errors |
| `harness-design-studio check DIR` | validate, plus problems left by Git merges (including released harnesses that were edited) |
| `harness-design-studio migrate DIR [--dry-run] [--set-version HARNESS:OLD=VERSION]` | upgrade an old-format project (originals are kept in `.migration-backup-v<N>/`; add `--dry-run` to look first, it writes nothing); from format 2 each revision letter becomes a version, the Nth letter N.0.0, and `--set-version` gives the version of a revision that is not a letter; from format 3 to format 4 only the number in `project.json` changes |
| `harness-design-studio merge-fix DIR` | after a Git merge stopped on `generated/generation.json` (two people both pressed Generate): keep this side, run `generate` and `check`; refuses, and changes nothing, when another file is in conflict too |
| `harness-design-studio generate DIR` | generate harnesses and save (not saved if errors) |
| `harness-design-studio verify DIR [--outputs]` | self-check of the harnesses, and of `outputs/` |
| `harness-design-studio drc DIR` | design rule report (Markdown); exit 1 on unwaived errors |
| `harness-design-studio explain DIR OBJECT [--json]` or `explain DIR --all --out FOLDER` | how the numbers and decisions of one wire (its length, the current its gauge may carry after derating, its voltage drop, its share of the mass, its label and colour, its shield group, the pins at its ends), one harness (its mass, whether it is ready to build and which wires or pins are open, its test limits, why its interfaces share it), one interface, connector or pin (`CONNECTOR.PIN`: why the signal is on that pin), one test (`HARNESS.T001`), one part (why the bill of materials has its quantity), one segment of the routing (`W001-L3`: its nodes, its length and where the length came from, the wires through it), one branch point (`W001-B2`: the connectors beyond it on each segment), one splice (`W001-X1`: the ends of the net of each node) or the contacts of an interface at a connector (`INTERFACE.CONNECTOR`, the object of a *Contact current* finding: their limit) were made, or, for the ID of a finding as `drc --json` and the Review sheet give it (`part-unapproved.EX-WIRE-SINGLE`; since 4.3.0), what the rule checked, each with the equation, the inputs with units and sources, the steps and the assumptions it rests on; names what is not set; changes nothing; with `--all --out` it writes every derivation of the project as `derivations.json` and `derivations.csv` |
| `harness-design-studio routing DIR HARNESS [--json]` | the routing tree of one harness: each segment with its two nodes, its length, where the length came from (entered, imported with the file and the row, not set; kept by Generate on a harness Generate made) and the wires through it, then each branch point with the connectors beyond it on each segment and each splice with the wires on each node; the same rows as `segments.csv` and the sheet *Routing*; a harness with no branch point prints its segments and says it does not branch; changes nothing |
| `harness-design-studio override DIR WIRE FIELD VALUE --reason TEXT` or `override DIR WIRE --clear FIELD` | sets the gauge (`gauge_awg`), wire type (`part_id`), colour or length (`length_m`) of a generated wire in place of the design's value; a reason is required and an empty one is refused; generation keeps the value and the wire is flagged in the wire table, the wire list, the build workbook, the drawing and the explanation; prints the value the design would give and what the set value does to the current limit and the voltage drop; `--clear` gives one value back to generation; see *Override a value and keep a history* in the user manual |
| `harness-design-studio waive DIR [FINDING --reason TEXT] [--remove]` | lists the waivers (and says *no longer fits* where the finding changed since), or waives an open warning with a reason, as **Waive…** does in the app, or takes a waiver back (the finding is open again); an error of an electrical rule takes `deviation` |
| `harness-design-studio deviation DIR [FINDING --reason TEXT] [--remove]` | lists the deviations, or accepts an error of an electrical rule (wire current, voltage drop, contact current, bundle current, working voltage, temperature margin, signal levels) as a recorded deviation: it stays on every list and output marked DEVIATION with its reason and no longer blocks a release; it does not meet the requirement |
| `harness-design-studio journal DIR [--json] [--since SEQ] [--object ID] [--start]` | prints the change journal (`journal.jsonl`): who changed what, when, from what to what and why; `--start` begins a journal for a project that has none (`new` starts one); the journal is append-only and a damaged one is reported by `validate`; the global option `--author NAME` names the author |
| `harness-design-studio settings DIR [--json] [--set FILE.KEY=VALUE]` | every setting the results depend on with the value in force and where it comes from (the project, the tool's own default or not set), the assumptions built into the tool with the settings that parameterise them, and the fixed definitions; `--set` changes one value and refuses one outside its range; see *See what the tool assumes* in the user manual |
| `harness-design-studio extensions DIR [--all] [--docs] [--enable NAME] [--disable NAME]` | list what the extensions of the project add (rules, tables and lookup tables written as data files, and Python plug-ins) with their version, SHA-256 and whether each is enabled and trusted; `--all` adds the built-in items; nothing in `extensions/` runs unless `extensions/enabled.json` lists it |
| `harness-design-studio trust DIR [NAME] [--revoke] [--yes]` | show what a Python plug-in is (name, version, file, SHA-256, lines) and trust that exact code, after typing its name; a plug-in runs with your rights and the tool has no sandbox; a changed file is not trusted any more |
| `harness-design-studio import-plugin DIR NAME FILE [--dry-run]` | read a file with an importer that a trusted plug-in adds |
| `harness-design-studio export DIR [--drawings] [--harness-plan] [--icd] [--out FOLDER] [--run-record]` | write and verify all outputs; the PDF and SVG drawings of the harnesses only with `--drawings`; the harness plan of each harness (`harnesses/<ID>/<ID>_plan.ods`, a spreadsheet with formulas in the users' layout) only with `--harness-plan`; the interface control document (`system/icd.pdf`) only with `--icd`; an export without an option into a folder whose last export had those files removes them and says so; to `FOLDER` instead of `DIR/outputs` with `--out` |
| `harness-design-studio document DIR [--harness ID] [--set FIELD=VALUE] [--contact LABEL=VALUE] [--clear FIELD]` | show or set what the Cover of the harness plans shows: the system code, title, company and contact lines of the project; with `--harness` the number, version, release and title of that harness's plan. The data goes into `project.json` and so into the Git history |
| `harness-design-studio icd DIR [--output FILE] [--number TEXT] [--issue TEXT] [--date YYYY-MM-DD] [--status TEXT]` | write the interface control document (ICD) of the project as a PDF (default `DIR/icd.pdf`): the devices, connectors and pins, the interfaces and connections, the harnesses and the open items; a value the design does not hold is TBD and an open item; `export --icd` writes it as `system/icd.pdf` with the outputs |
| `harness-design-studio export-data DIR --out FOLDER [--run-record]` | write every intermediate and final result (wire sizing with the cross-section in mm², rule results, lengths, mass, bill of materials, findings, settings and more) as JSON and CSV, so that a number can be checked from the files alone; with `--run-record` also `run_record.json` (time, operator, versions), outside every hash |
| `harness-design-studio review DIR HARNESS --by NAME` | submit a draft for review |
| `harness-design-studio release DIR HARNESS --by NAME --comment TEXT [--checker NAME] [--accept-placeholders REASON] [--accept-unapproved-parts REASON] [--accept-asbuilt REASON] [--ticked POINTS]` | release (blocked while checks fail, or while values are placeholders or parts are not approved and no reason is given; in a project that sets `release_requires_asbuilt`, also while the as-built records are incomplete or a recorded length is out of its tolerance) and re-export; `--ticked all`, `none` or `1-20` records which points of the review checklist were ticked, as a note at the end of the comment (no point stops a release) |
| `harness-design-studio new-version DIR HARNESS --kind major\|minor\|patch --by NAME --comment TEXT` | start a new version of a released harness; on a draft after a release, before its review, choose the kind again (`harness-design-studio revise` is its older name) |
| `harness-design-studio diff DIR HARNESS [--from VERSION] [--to VERSION]` | what changed since a baseline; an old letter is read as its version (B is 2.0.0) |
| `harness-design-studio compare OLD NEW` | compare two project folders (for example two Git checkouts); the last line names what is not compared |
| `harness-design-studio log DIR [HARNESS]` | print the change log |
| `harness-design-studio config DIR [--ampacity-csv FILE] [--apply-profile NAME] [--counterparts WORDS] [--distinct-roles on\|off] [--review-checklist FILE\|none] [--far-device-names on\|off] [--signal-map FILE\|none]` | list missing or invalid engineering values; load a current-by-gauge table; fill unset values from a standard profile; set the transmit and receive words of the connection review (`TX=RX, MOSI=MISO`); require three different people for a release (`on`) or take the setting out (`off`); take the list items of a file as the project's review checklist (`none` takes it out); say that pin names name the far device (`on`; `off` takes the key out); take the pairs of a file as the project's signal map (`none` takes it out) |
| `harness-design-studio import-parts DIR FILE --approved VALUE ... [--mass-unit g]` | import an approved-parts list; you say what the approval values mean; a column named like a rating (`contact_current_a` ...) is read into the ratings of the part; masses are grams unless `--mass-unit` says another |
| `harness-design-studio import-lengths DIR FILE [--unit mm\|cm\|m\|in\|ft]` | import routing segment lengths from a table; every row echoes the value read, the unit and the metres stored |
| `harness-design-studio import-netlist DIR FILE --device D [--prefix J] [--connector J1=ID] [--part J1=PART] [--signal-map NAME=SIGNAL\|FILE] [--pin-direction]` | read connector pinouts of a device from a KiCad netlist (.net or .xml); the pins become fixed; the pin types and the name of the schematic are kept in the import record; since 4.4.0 a name `--signal-map` does not hold is read against the project's signal map, also inside a port, and each rename is listed (`--json`: `renamed_signals`) |
| `harness-design-studio import-connections DIR FILE [--create-harness [--splice-part PART]] [--dry-run]` | adds connections between device connectors from a table, one row per pair (From connector, From pin, To connector, To pin, Connection), as the Link window does; `--create-harness` also makes the harness of each connection; all or nothing |
| `harness-design-studio import-interfaces DIR FILE [--skip-bad-rows] [--dry-run]` | adds interfaces from a table read by its headings (Interface ID, Interface type, From device, To device, Redundancy), as the import wizard does; a row with a problem stops the import unless `--skip-bad-rows`; the import is recorded |
| `harness-design-studio import-build-data DIR FILE [--unit mm] [--dry-run]` | import strip lengths, pin contacts, accessories or the crimp tool of parts from a table (CSV, TSV, JSON or XLSX); the kind is told by the column headings; one refused row stops the whole import (exit 1, nothing changed) |
| `harness-design-studio import-pinout DIR FILE --device D [--new-device NAME] [--default-part PART] [--part J1=PART] [--column FIELD=HEADING] [--replace]` | define the connectors and pins of a device from a table (CSV or XLSX), one pin per row; an optional *Pin row* column gives the row of each pin on the face of its connector; since 4.4.0 the project's signal map renames a team's names, also inside a port, and the import lists each rename |
| `harness-design-studio pin-rows DIR (--part ID \| --connector ID) [--set TEXT \| --lengths N,N \| --clear] [--rings \| --no-rings] [--to-part]` | show or set the rows of pins on the face of a connector part or a device connector (`--set "1–11 / 12–21"`, `--lengths 11,10`), and where a connector's rows come from; `--to-part` gives a device connector's own rows to its part |
| `harness-design-studio wires DIR [--harness ID] [--import FILE]` | list the wires of a harness pin to pin (`P1.3 P2.5 28V`, one per line), or add the wires of such a list from a text or CSV file; it takes what the Paste wires window takes, and a list with a bad line changes nothing |
| `harness-design-studio export-pinout DIR --device D [-o FILE]` | write one device's pinout (the rows of `system/box_pinouts.csv` for it, and the columns Level, Source, Source version and Source link while the device uses them) as CSV on the screen, or to a .csv or .xlsx file |
| `harness-design-studio export-devices DIR FILE --device D [--device D2 ...] [--replace]` | save devices with their connectors, pinouts, parts and interface types to a device library file (added to when it exists; a different device of the same ID in the file is replaced only with `--replace`) |
| `harness-design-studio import-devices DIR FILE [--device D] [--list] [--dry-run]` | add devices from a device library file; a taken ID gets the next free one, nothing in the project is replaced |
| `harness-design-studio export-subsystem DIR FILE --device D [--device D2 ...] --name NAME [--description TEXT] [--replace]` | save devices and the connections between them as a subsystem library file (a file that exists is replaced only with `--replace`) |
| `harness-design-studio import-subsystem DIR FILE [--show] [--dry-run]` | add a subsystem from a subsystem library file in one step: the devices (a taken ID gets the next free one) and their connections; all or nothing |
| `harness-design-studio imports DIR [--json] [--check] [--source FILE] [--library FOLDER]` | list what each import read, dropped and converted (`imports/records.json`) and whether the source file has changed since (`source changed`); the file of a device added from a device library is looked for in the project's libraries; `--check` ends with 1 when one has |
| `harness-design-studio libraries DIR [--add FOLDER] [--remove FOLDER] [--devices]` | list the device libraries of the project (`device-libraries.json`): name, number of devices, Git commit and branch; `--add` and `--remove` change the file at once, outside undo; `--devices` lists every device with its state (*up to date*, *library changed*, *changed here* ...) |
| `harness-design-studio add-device DIR NAME [--count N] [--as ID] [--dry-run]` | add a device of the project's device libraries with the import record that links it; a taken ID is refused with the choices (`--count` for copies, `--as` for an unlinked copy, `update-device --adopt`) |
| `harness-design-studio update-device DIR [NAME ...\|--all] [--apply] [--check] [--adopt]` | show what the library changes, one row per field, and change nothing; `--check` ends with 1 while a device differs; `--apply` takes the library's version, all or nothing per device; a change a released harness locks is refused and the harness named |
| `harness-design-studio save-device DIR DEVICE [--library FOLDER] [--replace]` | write a device into a device library folder (`<ID>.device.json`) and link it; the tool never commits |
| `harness-design-studio device-checked DIR DEVICE --by NAME [--icd TEXT] [--date YYYY-MM-DD]`, `... --clear` | mark a device as checked against its ICD (who, the day, default today, and the ICD, default the one its connectors name) with a fingerprint of what was checked; `check` warns `device_check_stale` when the device changes later; `save-device` carries the check to the library (format 5) |
| `harness-design-studio workflow DIR [--outputs FOLDER] [--json]` | the nine steps of the work, what each uses and makes, the intermediate results you can look at and change, and where the project stands in each step (done, to do, pending, out of date, needs attention, blocked) |
| `harness-design-studio asbuilt DIR [--complete] [--json]` | what was recorded about the build (`asbuilt/records.json`): what is missing, what is out of its test limit (actual, limit, margin), what differs from the design; exit 1 when a value is out of its limit; it never says that a harness passed |
| `harness-design-studio import-asbuilt DIR FILE [--dry-run] [--json]` | read the filled-in as-built sheet (CSV, TSV or XLSX) and keep its records; the units are those of the headings, each converted value is echoed, a refused row changes nothing |
| `harness-design-studio export-asbuilt DIR FILE [--harness ID] [--json]` | write the sheet a technician fills in (`.csv` or `.xlsx`): the designed values are there, the as-built columns are empty |

Every command that has a result in data form takes `--json`: it then prints one JSON document instead of the text, with the same exit code. The document has no time, no user name and no absolute path, and the same design gives the same bytes. The keys of each document are in `docs/CLI.md`.

From Python, `harness_design_studio.api` does the same as the commands (open and create a project, generate, check, explain a number, read and set engineering values, export) and returns the results as plain data; it needs no Qt. The user manual page "Script the tool" shows how, and `docs/examples/scripting/` has a batch, a trade study and a script that writes every derivation as files.

A script that builds everything: `harness-design-studio check DIR`, `harness-design-studio generate DIR`, `harness-design-studio verify DIR`, `harness-design-studio drc DIR`, `harness-design-studio export DIR`. `harness-design-studio templates FOLDER` copies the templates, and `ci/build.sh` in that folder is this script.

## 11. What an engineer must fill in

Some values must come from your program's standards. Until they are filled in, results say so and the affected checks say *not checked*. The list: derating factors and ampacity table (`config/derating.json`), resistivity, service loop, pin gap, mass margin, shield grounding concept and test limits (`config/generation.json`), separation rules (`config/segregation.json`), EMC rules (`config/emc.json`), title block fields (`config/titleblock.json`), part masses and ratings in the library. `harness-design-studio config DIR` prints this list for your project, with what depends on each value; the same list is in `docs/PLACEHOLDERS.md` in the repository (not installed with the app).

In the app, press **Supply value…** on a rule in the **Checks** tab (section 6) to type values in; the window also lets you clear the *placeholder* mark once the values are reviewed.

On the command line, run `harness-design-studio config DIR` to see what is missing and what depends on it, load a current-by-gauge table from a CSV with `--ampacity-csv`, edit the rest in the JSON file (the keys go inside its `values` object), and set `"placeholder": false` once reviewed.

If you work to ECSS-Q-ST-30-11C or ECSS-E-ST-20-07C you can start from the values of those standards with `--apply-profile ecss-q-st-30-11c` or `ecss-e-st-20-07c`: only unset values are filled, each is printed with the requirement it comes from, and the files stay placeholders until you review them (`harness-design-studio config DIR` lists the keys; `docs/CONFIG.md` in the repository describes them and the part ratings the new rules need).

To see the machinery work before you have real values, copy the demo values from the templates (`config-demo-values/`) over a practice project. They are not engineering data, and the files stay marked as placeholders so every result built on them says so. Never release a real design with them.

## 12. Bring in your own data

Every import first shows what it would do. A bad row stops the whole import, so nothing is half applied; only in an interface table is a bad row skipped and the rest imported. Each import is one undo step called *Import n rows*.

| You have | Do |
| --- | --- |
| Interfaces as a table | **File > Import > Import interfaces…** (Ctrl+Shift+I; CSV or XLSX with the columns id, type, from, to and optionally redundancy), or **Paste table text instead…** in the wizard for CSV text |
| An approved-parts list (CSV, TSV, JSON or XLSX; an InvenTree export file works too: its `IPN` column is the part ID) | **File > Import > Import approved parts…**, or `harness-design-studio import-parts`, saying what your approval values mean |
| Segment lengths | **File > Import > Import segment lengths…**, or `harness-design-studio import-lengths`, then generate again |
| A device's pinout as a table (connector, pin, signal ...) | **File > Import > Import device pinout…**, or `harness-design-studio import-pinout`; a new connector needs a library part; a column the project cannot store is named and left out; a *Port* column writes the port into the signal name (`RS422_2` and `TX+` give `RS422_2_TX+`) |
| A device's connector pinout in KiCad | export a netlist, then **File > Import > Import KiCad netlist…**, or `harness-design-studio import-netlist`; the pins become fixed |
| A current-by-gauge table | **File > Import > Import engineering values: ampacity table…**, or `harness-design-studio config DIR --ampacity-csv FILE` |
| Strip lengths, pin contacts, accessories, crimp tools, cable ends or shield ends as a table | `harness-design-studio import-build-data` (command line only; templates `strip-lengths.csv`, `pin-contacts.csv`, `accessories.csv`; cable ends: `Connector`, `Lengths to`; shield ends: `Shield group`, `End`, `Pin`, `Backshell`, since 5.0.0) |

The six imports above the last row open the same **Import data** wizard, in four steps: **1 Choose what and which file** (the six kinds are *Interfaces*, *Approved parts*, *Segment lengths*, *Engineering values: ampacity table*, *Device pinout* and *KiCad netlist*), **2 Match the columns and check the first rows** (a live preview shows the rows), **3 Conflicts and placeholders** (every row with its reason, and what stays pending afterwards) and **4 Import**. A file of more than 1,500 rows is read in the background with a progress line and **Cancel**. The same imports are in the Project tab: press Enter on an entry under **Imports**.

Every import is recorded in the project: the file name, its SHA-256, the rows and columns read, the rows dropped with the reason, the values converted and the unit (no time, no folder name). The record is not part of the design, so it changes no hash and no output file. The first page of the wizard lists the earlier imports and marks one whose file has changed since with *source changed*; `harness-design-studio imports DIR --check` does the same for a build.

The build data (last row) has no window: it is read with the command line (section 10). Example files for every one of these are in the templates folder (`harness-design-studio templates FOLDER`).

## 13. When something goes wrong

| You see | Meaning and what to do |
| --- | --- |
| *Read-only* banner | The project was saved by a newer version of the tool, is open in another window, or its folder cannot be locked for editing (for example read-only media). Install the newer tool, close the other window, or copy the project to a folder you can write to. Nothing was changed. |
| *Project already open* | Another window or session has the project open. Close it there, or choose **Open read-only**. A lock left by a crashed session or from before a restart is taken over; a lock from another computer is respected (the message names the lock file). |
| *This project has problems* (recovery view) | Some files could not be loaded. Everything else loaded. **Save salvaged copy** writes a clean copy; the original is protected. |
| *Unsaved changes found* at start | The last session ended before saving. **Restore** brings back your last edits; if the files changed since (a Git pull), the window says so first. A project that was open read-only stays read-only. |
| *Project changed on disk* | Someone (or Git) changed the files. Reload to see them, or keep your version (asked once per state of the files). A project that was deleted while open is reported when you return to the window. |
| *Outputs out of date* (status chip or banner) | The design changed since the last export. Export again. |
| *Blocked because it touches released items* | The harness is released, and so are the parts, interface types and configuration values it uses. Start a new version. |
| A Git merge stopped on `generated/generation.json` | Two people both pressed Generate. Run `harness-design-studio merge-fix DIR` (section 10), then commit. It changes nothing if another file is in conflict too. |
| A wire gauge says *pending* | A value is missing: `harness-design-studio config DIR` says which. A gauge also needs the interface's Max current and the segment lengths. |
| `harness-design-studio` is not found | `~/.local/bin` is not on your PATH. Add it, or log out and in. |

## 14. Keyboard and menus

| Keys | Action |
| --- | --- |
| Ctrl+N, Ctrl+O | new project, open project |
| Ctrl+S, Ctrl+Shift+S | save, save as |
| Ctrl+Shift+I | import interfaces from a table |
| Ctrl+Shift+O | open the library window (new in 1.8.0) |
| Ctrl+Q | quit |
| Ctrl+K | command palette (it floats over the window; Esc or a click elsewhere closes it): type a command, an ID or a name; every command of the menus is in it |
| Ctrl+G, F5, Ctrl+E | generate harnesses, run the checks, export |
| Ctrl+I | new interface |
| Ctrl+Shift+K | Link connectors (join two connectors pin by pin; new in 1.8.0) |
| Ctrl+1 to Ctrl+6 | the tabs Diagram, Harness, Lists, Checks, Versions, Devices |
| Ctrl+7, Ctrl+, | Home, Settings |
| Ctrl+Shift+T, Ctrl+Shift+J | the Interface table and the Device list (left panel) |
| Ctrl+Shift+M | show or hide the Problems panel |
| Ctrl+Shift+H | new harness by hand (the Connectors tab opens) |
| Ctrl+Shift+B | edit all wires of the harness (the same gauge, type, colour and length on many wires) |
| Ctrl+Shift+N | add a device (asks for its name first; then the Devices tab opens) |
| F6, Shift+F6 | next and previous panel (diagram, project panel, inspector) |
| Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z | undo, redo (the menu names the step, for example *Undo Move PDU2*) |
| Ctrl+=, Ctrl+-, Ctrl+0 | zoom in, zoom out, real size (100 %) |
| F, Shift+F | fit the whole diagram, zoom to the selection (when the diagram has the keyboard focus) |
| Ctrl+wheel | zoom at the pointer; the wheel alone scrolls (Shift+wheel sideways); middle button or Space and drag pan |
| Ctrl+A, Ctrl+D, Ctrl+F | select everything, duplicate the selected devices, find in the diagram (in the diagram) |
| Ctrl+Shift+L | arrange the diagram |
| C, Esc | start the Connect tool, back to Select (Esc also clears the selection; it also puts away a cable in hand) |
| Drag from a port | pick up a cable at a port of a device and put it down on a port or a device; a cable let go on empty ground is kept as a cable with a loose end (a harness drawn by hand); drag the loose end onto a port to plug it in |
| Edit > Cable ends | **Leave a loose end…**, **Plug loose end into…** and **Unplug a cable end…**: the same without dragging |
| Tab, Enter or Space | move between devices and links; Space selects, Enter also shows the item in the Harness tab (on a connection line, Enter opens the window to edit its pairs) |
| Shift+click, Ctrl+click, drag on the background | add to the selection, take out of it, rubber band (the Project tree takes Shift and Ctrl too: Shift+arrows select several devices or interfaces without the mouse) |
| Shift+arrows | move the selected devices |
| Delete | delete the selected items (after showing what it affects; only in the diagram, the Interface table and the Project tree) |
| Ctrl+C, Ctrl+Shift+C in a table | copy the selected cells as text, with the header row |
| Enter or F2, Esc, Ctrl+V in a table | edit the cell, keep the old text, paste a block of cells |
| `/` in the project tree | go to the filter; Enter selects, Ctrl+Enter or double-click opens |
| Ctrl+F in Checks or Lists | filter the rules or the rows |
| F1 | this guide |

Every command is in a menu. The keys above are shown next to the items, and the tooltip of a button names its key. **Settings > Keyboard shortcuts** lists every key of the window and can be filtered. Tab visits every device and link in the diagram, so use **F6** to leave it.

| Menu | Item | What it does |
| --- | --- | --- |
| File | New project… (Ctrl+N) | one window: an empty folder, a name, and optionally an example |
| File | New project from an example… | the same window with the first example ticked |
| File | Open project… (Ctrl+O) | opens a project folder |
| File | Open the sample project | opens the built-in sample (example data); **Save as…** keeps your changes |
| File | Save (Ctrl+S), Save as… (Ctrl+Shift+S) | saves the project; save as writes a copy to a new folder |
| File | Import | Import interfaces… (Ctrl+Shift+I), Import approved parts…, Import segment lengths…, Import engineering values: ampacity table…, Import device pinout…, Import KiCad netlist…: the import wizard (section 12) |
| File | Export… (Ctrl+E) | the Export outputs window (section 8) |
| File | Export diagram… | the block diagram as SVG, PDF and PNG, no project folder needed (section 8) |
| File | Import > Import as-built sheet…, Save the as-built sheet… | the filled-in sheet of what was built, and the sheet to fill in (listed in the Electrical and the AIT engineer's menus; Ctrl+K finds them in every role) |
| File | Library… (Ctrl+Shift+O), Library folder… | the library window and the choice of the library folder (section 4, "The library") |
| File | Quit (Ctrl+Q) | closes the app |
| Edit | Undo, Redo | steps back and forward through your changes |
| Edit | Select all, Duplicate, Delete, Find in diagram | work on the selection; Duplicate copies a device with its connectors but not its links; Delete shows what else goes with it |
| Edit | Create redundant copy | builds a redundant (backup) copy of the selected device and its chain |
| Edit | New interface… (Ctrl+I), Link connectors… (Ctrl+Shift+K), Connect (C) | a form for a new interface; the window that joins two connectors pin by pin; the Connect tool, which opens that window after two devices |
| Edit | Align, Space evenly | line up or space out the selected devices |
| Edit | Add zone… | adds a lane to the diagram; asks for its name |
| Edit | Wire colours… | chooses the wire colour of each signal (section 7) |
| Edit | Add device | one item for each kind of device (computer, power unit, wheel ...), and Device… (Ctrl+Shift+N); **New harness…** (Ctrl+Shift+H) is an item of the Edit menu |
| Edit | Connect with an interface type… | one item for each interface type (the arrow beside the Connect button lists the same); then click two devices |
| Edit | Selected connection | Edit the pairs…, Rename…, Create harness, Show the harness, Delete connection: for the connection picked in the Project tab or on the diagram |
| View | Show side panels (Systems engineer only) | opens or closes the Project tab and the Inspector together (the **Show panels** button of the top bar) |
| View | Role > Systems engineer, Electrical engineer, AIT engineer | the role (section 5): a project opens on **Next step** and less is on screen, or it opens where it opened before and everything is there |
| View | Quick mode | the short layout for a quick block diagram (section 5); also in the **Role** button's menu |
| View | Show problem notices | shows or hides the Problems count, status chip, badges and *out of date* banner; on for the Electrical engineer, off for the Systems engineer |
| View | Guided, Expert | the two modes of section 5 |
| View | Theme | Follow the system (the default), Light or Dark (also under **Settings > Appearance**) |
| View | Show overview map, Show legend, Snap to grid | overlays and the grid |
| View | Reduce motion | turns off the fades and slides of menus, lists and tooltips |
| View | Show connectors on connections | draws the connector and its paired pins at both ends of every connection (always in Expert mode) |
| View | Show all link labels | shows the values (such as `28 V · 5 A`) on every link, not only on the selected one |
| View | Interface size | makes text and controls larger: 100, 125, 150 or 200 %; the first size follows your screen |
| View | Zoom in, Zoom out, Fit all, Zoom to 100 %, Zoom to selection | zooms the diagram (Ctrl+=, Ctrl+-, F, Ctrl+0, Shift+F) |
| View | Arrange diagram | tidies the devices inside their lanes; Undo restores them |
| View | Project, Inspector, Problems panel (Ctrl+Shift+M) | shows or hides each panel |
| View | Reset layout | puts the panels back where they were at the start |
| Design | Generate harnesses (Ctrl+G) | builds the harness plans after a preview |
| Design | Run checks (F5), Cancel the running check | runs the design rules now |
| Design | Check my connections | reviews every connection (four design rules) and changes nothing; the Problems panel shows only the connections |
| Design | Export… (Ctrl+E) | the Export outputs window |
| Design | Submit harness for review…, Release harness…, Start a new version… | change control for the harness in view (section 9) |
| Design | Show changes of harness…, Show change log of harness…, Delete harness… | the harness in view: what changed since a baseline, who changed what, delete a draft |
| Design | Engineering values… | the window where you type the values the rules wait for (section 6) |
| Go | Go to Diagram, Harness, Lists, Checks, Versions, Devices (Ctrl+1 to Ctrl+6) | shows that tab |
| Go | Go to Next step | opens the Next step page (new in 5.1.0; every role's Go menu has an entry for every area) |
| Go | Go to Home (Ctrl+7), Go to Settings (Ctrl+,) | opens that page |
| Go | Go to As-built | opens the As-built page (listed in every role's menu since 5.1.0) |
| Go | Go to Review | opens the Review page of the harness you are looking at (section 9; listed in every role) |
| Go | Go to Interface table (Ctrl+Shift+T), Go to Device list (Ctrl+Shift+J) | opens the Interfaces or Device list tab of the left panel with the keyboard in the table |
| Go | Next panel, Previous panel (F6, Shift+F6) | moves the keyboard focus between the panels |
| Help | User guide (F1) | shows this guide in a window of the program |
| Help | Search and commands (Ctrl+K) | the command palette |
| Help | Glossary | the list of words the tool uses |
| Help | Assumptions… | what the tool assumes for this project: every setting with its value and where it comes from, the assumptions built into the tool and the fixed definitions (read-only; the text of `harness-design-studio settings`) |
| Help | Extensions… | what the extensions of the project add (rules, tables and Python plug-ins) and where you trust a Python plug-in |
| Help | Change history | the change journal of the project: who changed what, when and why, with a filter; **Start a journal** for a project that has none |
| Help | Show project problems | lists what could not be loaded, for a project with problems |
| Help | About | opens **Settings > About**: the version, the Python, Qt and PySide6 versions and where your settings are kept |

The **Show** list at the right end of the Model tab bar (**More > Show only** for the Systems engineer) fades everything except one signal class (power, data, analog, RF ...), one connector or one bundle (harness), so a large diagram can be read one piece at a time; choose *All interfaces* to see everything again. It changes nothing in the project. The **Interfaces** and **Device list** tabs of the left panel list every interface and device as text, and every control has an accessible name, so they are meant for a screen reader; nobody has tested the tool with a screen reader yet.

## 15. Glossary

- **Harness**: a bundle of wires with connectors that carries signals between devices.
- **Interface**: a logical connection between two devices, for example RS-422 from the computer to a wheel.
- **Connection**: two connectors joined pin by pin, with the pairs proposed from the signal names on the pins and confirmed by you (new in 1.8.0). It needs no interface type.
- **Pin role**: what a pin is for: Power, Return, Ground, Signal, Shield or Spare. *Return* (`RTN`) is the line the current comes back on. The **Role** column of the Devices tab shows it and changes it (*Power (auto)* is taken from the signal name; *Automatic* gives that back).
- **Nominal / redundant**: the main chain and its backup. They never share a connector or harness.
- **Auto-filled**: a connector the tool chose; unconfirmed until a person looks at it.
- **Pending**: a value nobody has entered yet, for example a wire gauge that waits for a derating value. Shown with a dotted chip, never as a number.
- **Not checked**: a design rule that could not run because a value it needs is missing. It is not a pass.
- **Signal pair**: the two wires of one differential signal (`TX+` and `TX-`); the rule *Twisted pairs* asks for them to be twisted together.
- **Level**: the signal level of a device pin as its ICD writes it (`RS422-3V3`, `18V`), from the **Level** column of the pinout; the tool compares the words and reads no number out of them.
- **Out of date**: the harness plans or the exported files no longer match the design; generate or export again.
- **Baseline**: a frozen snapshot made when a harness is released.
- **Waiver**: a recorded decision to accept a warning, with a reason.
- **Placeholder**: a value nobody has entered yet; the tool never invents one.
- **Model hash**: a fingerprint of the design; every output carries it.
- **Build workbook**: the Excel file `<ID>_build.xlsx` of a harness, to build it from: what is ready, the cut list, one block per connector, parts, accessories, labels and tests.
- **Cut list**: the sheet that lists the wires in the order they are cut, with their strip lengths and a column to tick.
- **Accessory**: sleeving, heat shrink, a label or a backshell on a harness, with where it goes in words, a length and a quantity (since 1.7.0).
- **Contact part** and **crimp tool**: the library part (category contact) a pin uses, and the tool or setting for crimping it, in your words. The tool does not check either.
- **Row layout**: the rows of pins on the face of a connector, from the top (`1–11 / 12–21` for a 21-pin Micro-D), kept on its part or on a device connector (since 4.0.0); the *Pin row* of a pin is its row.
- **Fixed pin**: a pin whose signal the device itself defines (imported from KiCad); generation never moves it.

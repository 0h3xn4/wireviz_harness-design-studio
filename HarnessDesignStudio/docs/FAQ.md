# Questions and troubleshooting

This page gives short answers to frequent questions and problems. The exact error messages: [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md). Procedures: [`HOWTO.md`](HOWTO.md).

## Contents

- [Start](#start)
- [The window](#the-window)
- [Values and placeholders](#values-and-placeholders)
- [Design and generate](#design-and-generate)
- [Devices, parts and the library](#devices-parts-and-the-library)
- [Outputs](#outputs)
- [Files, Git and settings](#files-git-and-settings)
- [Problems](#problems)
- [Still stuck](#still-stuck)

## Start

**Where do I start?** Install the tool ([`INSTALL.md`](INSTALL.md)). Then follow [`LEARNING_PATH.md`](LEARNING_PATH.md): nine short steps, each with the example or template to use and how you know that you are done. A summary of commands and keys on one page: [`CHEATSHEET.md`](CHEATSHEET.md).

**Which example do I start with?**

| Example | Use it to |
| --- | --- |
| `first-steps` | do the tutorial (three devices) |
| `minimal-satellite` | see a small but realistic spacecraft, and adapt it |
| `small-satellite` | see redundancy and a larger diagram |
| `flatsat` | see a full bench set-up with ground equipment, already generated ([`FLATSAT_EXAMPLE.md`](FLATSAT_EXAMPLE.md)) |
| `blank` | start your own design |
| a feature example | see one feature finished (a splice, full connectors, a release, a device library ...). The user manual page [Examples](user-manual/examples.md) gives the example of each feature. |

`harness-design-studio new --list` shows all examples, in the groups *Start* and *Feature examples*. An older version shows fewer examples ([`CHANGELOG.md`](../CHANGELOG.md)).

**I have no data yet. Can I use the tool?** Yes. Fill in `design-worksheet.md` from the templates (`harness-design-studio templates my-templates`) to decide your devices and interfaces on paper. Then enter them. Each missing number shows as *pending* or *not checked* until you supply it. The tool invents nothing.

**Do I need to know how the tool works inside?** No. [`CONCEPTS.md`](CONCEPTS.md) tells you enough, and [`GETTING_STARTED.md`](GETTING_STARTED.md) shows you each step.

**Can I make a project from nothing, with no example and no interface table?** Yes.

1. Select **File > New project…** with the example *blank*. You get an empty project with starter parts and no device.
2. Add devices: click **Add a device** (Ctrl+Shift+N) on the empty diagram, or **Add** in the project panel, or select a kind of device in **Edit > Add device**.
3. Then connect the devices ([draw the design](user-manual/draw-the-design.md)), or define devices down to each pin ([define a device](user-manual/define-a-device.md)).
4. Or make a harness with no interface: **New harness…** (Ctrl+Shift+H), its connectors in the **Connectors** tab and its wires in **Edit wire** ([build a harness by hand](user-manual/build-a-harness-by-hand.md)). Generate does not change a harness that you made.

## The window

**Why does the app start on Home and not on my last project?** This is intentional (decision D-223): the app starts on **Home** with no project open, so you select what to work on. Home has **New project…**, **Open project…**, the examples and your **Recent projects** (newest first). Click **Open** next to a project to continue. The app does not keep which project was open. **Clear list** on Home clears the list of recent projects (it asks first and changes no project folder).

**Who am I working as? How do I change my role?** On the first start, the app asks *Who are you working as?* (Systems engineer, Electrical engineer or AIT engineer). Change the role at any time in **View > Role** or in **Settings > Editing**. The change is immediate. Each role keeps its own layout. Nothing is locked, and nothing goes into the project. If you used an older version before, you are an Electrical engineer ([choose your role](user-manual/choose-your-role.md)).

**Why does the app open on "What to do next" and show so little?** You work as a **Systems engineer** (or an AIT engineer). The **Next step** page names one thing to do, with one button. The project tree, the Inspector and the Problems panel are closed at the start.

- **Show panels** in the top bar opens the tree and the Inspector.
- **Show everything** on the page (or **View > Role > Electrical engineer**) shows each area and panel.
- **View > Role > Systems engineer** goes back.

Nothing is removed ([choose your role](user-manual/choose-your-role.md)).

**Where are Home, Drawings and Outputs?** The rail of the Systems engineer lists only Next step, Model, Checks, Versions and Settings. The **Go** menu opens each area in each role: for example **Go > Go to Home** (Ctrl+7), **Go > Go to Harness**, **Go > Go to Lists**, **Go > Go to As-built** and **Go > Go to Review**. The command palette (Ctrl+K) also opens them.

**I only want a block diagram. Is there a short way?** Yes: **Quick mode** (the menu of the Role button, **View > Quick mode**, or **Settings**). The window then shows only Home, Model and Settings and an **Export diagram** button. **File > Export diagram…** writes the picture as SVG, PDF and PNG, with no project folder, no harness and no checks. Quick mode works with each role and changes nothing in the project ([make a block diagram in five minutes](user-manual/quick-diagram.md)).

**The Problems count and the red and yellow badges disturb me. Can I hide them?** Yes. **View > Show problem notices** turns off the count, the status chip, the badges and the *out of date* banner. The Systems engineer role starts with them off. The **Check** button and the Checks area still work ([read and fix problems](user-manual/read-and-fix-problems.md#turn-the-problem-notices-off)).

**What do the pictures on the devices mean? Can I change one?** Each device shows the picture of its kind, a band in the colour of its family and a badge shape. The tool finds the kind from the name, the ID, the subsystem and the links. If the kind is wrong, set **Kind** in the **Inspector**, under **Subsystem** (Undo works). The written block diagram and the exported picture use the same looks ([telling devices apart](user-manual/telling-devices-apart.md)).

**Can I move a label or a device?** The labels of an interface or a connection, and the connector boxes at its ends, move only along their line. **Reset label and line positions** (right-click) puts them back. You can drag devices past the edge of the panel: the diagram becomes larger.

**What does "Offline" in the status bar mean?** Nothing goes out of this computer. There is no account and no update check.

**How do I get the dark theme?** Open **Settings** (Ctrl+,), section **Appearance**, and select **Theme**: *Follow the system*, *Light* or *Dark*. **View > Theme** does the same. The window changes immediately.

**The animations disturb me.** Tick **Reduce motion** in **Settings > Appearance** (or **View > Reduce motion**). Menus, lists and tooltips then do not fade or slide.

**Where is the user guide?** In the app: **F1**. As a file: [`guide/USER_GUIDE.md`](guide/USER_GUIDE.md).

## Values and placeholders

**Why does it say "pending" and "not checked" in many places?** A new project has no engineering numbers in its configuration. Derating factors, wire ratings, EMC rules and part approvals come from your programme. Until you enter them, the results say so. `harness-design-studio config DIR` lists what is missing. The optional `config --apply-profile` writes ECSS table values, but they stay marked as placeholders until an engineer reviews them. See "Placeholders" in [`CONCEPTS.md`](CONCEPTS.md).

**Can I use the demo values?** For learning, yes. `harness-design-studio templates DIR` copies them ([`GETTING_STARTED.md`](GETTING_STARTED.md), Part 7). They are not engineering data. Never release a real design with them. The tool refuses a release while the configuration files are marked as placeholders, unless you give a written reason. The change log keeps the reason.

**How can I see how a number was calculated?** Select a wire and click **Show the calculation** in the **Why** tab. Or run `harness-design-studio explain DIR WIRE`. You see the equation, the inputs with units and sources, and the steps. `harness-design-studio settings DIR` (and **Help > Assumptions…**) lists each setting that a result uses and each assumption of the tool ([see what the tool assumes](user-manual/see-what-the-tool-assumes.md)).

## Design and generate

**How do I connect two devices? What is the cable that I pick up?**

1. Push on a port of a device (the small square on its edge) and drag. A cable follows the pointer, and the ports that can take it light up.
2. Release it on a port, or on a device (the tool selects the connector that fits).
3. If you release it on empty ground, the tool keeps it as a cable with a **loose end**: a harness drawn by hand, saved with the project. Later, drag the end onto a port, or use **Undo** ([build a harness by hand](user-manual/build-a-harness-by-hand.md#a-cable-with-a-loose-end)).

A port that cannot take the cable tells you why. In Expert mode, each connector has a port; in Guided and Quick mode, each device has one port. To connect one end of a connection to a different port, drag the ring at that end (one undo step). The **Connect** button (or **C**) and two clicks do the same ([draw the design](user-manual/draw-the-design.md), [connect two connectors](user-manual/connect-two-connectors.md)).

**Can I edit a generated harness by hand?** Not as a drawing. You change the design (devices, interfaces, connectors, values) and generate again. To keep a value that you set:

| To keep | Do this |
| --- | --- |
| the gauge, type, colour or length of a wire | set it in the **Edit wire** tab (Drawings area). This locks the wire, and Generate keeps it ([edit a wire](user-manual/edit-a-wire.md)). On the command line, `harness-design-studio override` sets one of these values with a reason ([override a value](user-manual/override-and-keep-a-history.md)). |
| the part, gender, keying and pin details of a cable connector | **Edit connector** in the **Connectors** tab |
| a group that you made | **Change group…** |
| one value on many wires | **Edit all wires…** |
| a pin choice | lock the pin in the **Devices** tab |

A released harness is locked. Start a new version to change it.

**What happens when I generate again?** Generate keeps:

- the IDs, the locked wires and the locked pins;
- the wires that you drew or edited in the **Edit wire** tab;
- your wire, connector and harness labels, strip lengths and accessories (while their connector or wire stays);
- the cable contact of a pin of a device, your groups and the cable connectors that you edited.

Generate never touches a released harness. A report tells what was added, changed and removed. If Generate cannot keep something because its interface is gone, the report names it as *locked_data_lost*. Two runs of Generate give the same result.

**Can two wires go to one pin?** Yes. Draw the wire in the **Edit wire** tab. The design rule *Several wires on one pin* (`pin-shared`, a warning) names each such pin, so that a reviewer sees it. The self-check gives the warning *pin_shared* and does not fail when one of the wires is a wire that you drew ([edit a wire](user-manual/edit-a-wire.md)).

**Can three or more devices share one link (a bus)?** Not as an interface: Generate skips an interface between more than two devices and gives a warning (D-116 in [`DECISIONS.md`](DECISIONS.md)). To join one pin to two pins, use a splice: a connection with a junction, or a harness that you draw by hand with splices. Examples: `splice-from-connection`, `splice-by-hand` ([splices](user-manual/splices.md)).

**What is the direction of a pin?** An optional word: `in`, `out` or `bidirectional` (empty means not set). It tells which way the signal goes at the pin. Where it is set, it decides before a name does:

- **Check my connections** reports an output on an output, and an input on an input.
- The pairing proposal pairs two equal `TX` names when the pins say `out` and `in`.
- The Devices tab shows it, `import-pinout` reads a *Direction* column, and the pinout tables get a *Direction* column when a pin has a direction ([connect two connectors](user-manual/connect-two-connectors.md)).

**Why is a waived problem open again?** A waiver is for one finding only. It records a short hash of the rule and the text of the finding. If the text of the finding changes later (a number or a name), the waiver stops. The Problems panel names your earlier reason and tells you this. The *Waiver* column of the Checks panel shows *Waiver no longer fits*, and the design rule report lists it under *Waivers that no longer fit*. If the reason is still correct, waive it again. A waiver without a hash (written by hand or by an old version) applies as before ([waivers](TIPS.md#waivers)).

**What is RTN?** The return line of a signal or of power: the current comes back on it. `PWR` goes with an `RTN`. `GND` is ground. See the [glossary](GLOSSARY.md).

**Which interface types are there? Can I add my own?** The tool has 17:

- communication: RS-422, RS-485 and CAN (the baseline), Ethernet (for high data rates), SpaceWire, MIL-STD-1553B, LVDS, I2C;
- power: primary and secondary;
- other: analog, thermistor, heater, discrete, pyro, RF coax and ground.

They are in the file `logical/interface_types.json` of the project. To add one in the app, use **New interface type…** (in the **Devices** tab, from the Fill dialog). Or add an entry to that file in the same format (see [`FILE_FORMAT.md`](FILE_FORMAT.md)).

**Which connectors does the tool use?** Micro-D with 9, 15, 21, 25 and 31 pins for power and data, RJ45 for Ethernet and SMA for RF (see "The standards the tool starts from" in [`CONCEPTS.md`](CONCEPTS.md)). The library also has D-sub, MDM, circular and TNC parts. All are example parts. Import your approved list to replace them.

## Devices, parts and the library

**Why does the app ask for a name when I add a device? What is the ID?** **Edit > Add device > Device…** (Ctrl+Shift+N) opens the window **Add device** before the device exists. Type the **Name** (for example *Star tracker*). The tool suggests the **ID** from it (`STAR1`, then `STAR2`; *Gyro 3* gives `GYRO3`). You can type a different ID. You can change the name, the ID and the subsystem later in the **Devices** tab ([define a device](user-manual/define-a-device.md#1-add-the-device)).

**How do I ask for a redundant device?** Give the number: **Number of these devices** in the Add device window or in the Devices tab. Two give `ID` and `ID-R`. Three also add `ID-3` ([use the library](user-manual/use-the-library.md#4-a-number-of-the-same-device)).

**Can I use a device again in another project?** Yes. In the **Devices** tab, **Save to library…** writes the device, with its connectors, pinouts, parts and interface types, to a device library file (JSON). In the other project, **Add from library…** adds it. It never replaces something: a used ID gets the next free one (`GYRO1-2`). On the command line: `export-devices` and `import-devices` ([define a device](user-manual/define-a-device.md#use-a-device-in-another-project)).

**Where do the subsystems of my team go?** Into the library: a folder on a shared drive or in a Git repository. Each person selects it with **File > Library folder…**. A subsystem is a set of devices with the connections between them. **File > Library…** (Ctrl+Shift+O) adds it to a project in one undo step. A blank project has no subsystem ([use the library](user-manual/use-the-library.md)).

**Can I give a pin a name for what it does, and put a label on a connector or a harness?** Yes. A pin has a free-text *function* (Devices tab, column *Function*; the pinout import reads a *Function* column). A box connector has a *Label* on its card in the Devices tab. The harness and its cable connectors have a label in the *Labels* section of the **Edit wire** tab. `labels.csv` prints them. The pinout lists get *Function* and *Termination* columns only when a pin has one.

**Can I load a parts list that InvenTree exported?** Yes, as a file. The parts import reads the `.csv`, `.tsv`, `.json` or `.xlsx` export of InvenTree (the `IPN` column becomes the part ID). There is no live connection to a server: the tool never uses the network. You must still tell the tool what the approval values mean ([import data](user-manual/import-data.md)).

**Why does the bill of materials count a twisted pair once, and why do my pairs show two times the length?** A wire part tells how many conductors one metre of it has (`conductors`, 2 for a twisted pair). Each wire that names the part is one conductor of it. Thus the BOM and the mass use the sum of the wire lengths divided by that number: the metres of the cable. The tool does not guess this value. Set `conductors` on your pair parts (a *Conductors* column in the parts import, [import data](user-manual/import-data.md)). A part without the field counts as before. The starter part `EX-WIRE-TWISTED-SHIELDED` has 2.

**Why is the contact of a pin of a generated harness grey?** Generate copies it from the pin of the device. Set it in the *Devices* tab, column *Cable contact* (click **Contact** to show the column). Then generate again. On a harness that you made by hand, set it on the pin of the cable connector.

**Can I paste from Excel?** Yes, into the **Device list** and **Interfaces** tables of the left panel (Ctrl+Shift+J, Ctrl+Shift+T; as a Systems engineer, these keys open the panel). Select the first cell and press Ctrl+V. The paste fills the rows that exist, in one undo step. A paste does not add a device or an interface: use the **Add** button, **Ctrl+I**, or **File > Import > Import interfaces…**.

## Outputs

**What do I build a harness from?** From the build workbook: `outputs/harnesses/<ID>/<ID>_build.xlsx`, one Excel file for each harness. Its first sheet tells if the harness is ready to build and what is missing. The other sheets are the cut list, one block for each connector, the parts, the labels and a test sheet with empty columns for the results. Work on a copy of it, not on the file in `outputs/`. See [export the outputs](user-manual/export-the-outputs.md).

**Where are the PDF drawings of the harnesses?** `harness-design-studio export DIR` writes them only when you add `--drawings` (in the app: tick **Include the PDF drawings** in the Export window). The block diagram and the harness overview are always written.

**Does the build workbook give the strip length, the contact and the crimp tool?** Yes, when you entered them: the strip length of each wire end on the cut list, the contact and the crimp tool of each pin on the connector blocks, and a sheet *Accessories* for sleeving, heat shrink, labels and backshells. A value that you did not enter shows `to fill in`. The tool sets none of these values and checks none ([enter the build data](user-manual/enter-the-build-data.md), [what the workbook holds](user-manual/export-the-outputs.md#what-the-build-workbook-holds-and-what-it-does-not)).

**How do I enter strip lengths for many wires?** Select the wires in the *Edit wire* tab and type **Strip A (mm)** and **Strip B (mm)**. Or click **Apply strip lengths to all wires of this harness**. Or import a table with `harness-design-studio import-build-data DIR strip-lengths.csv --dry-run` ([enter the build data](user-manual/enter-the-build-data.md#1-strip-lengths)).

**Can I export when I have connections and no harness?** Yes. A project with connections (made with **Link connectors…**) exports without a harness. It gets the connection list, `system/connections.csv` and `system/connections.xlsx`, with one row for each pair of pins. The block diagram shows the connections with their IDs, and `traceability.csv` lists them. A project with no harness and no connection cannot be exported ([outputs](OUTPUTS.md#connection-list-systemconnectionscsv-and-xlsx)).

**How do I know that a printed sheet or drawing agrees with the design?** Each output has the tool version and a *model hash* (12 characters). The build workbook has it in the footer of each printed sheet. `harness-design-studio verify DIR --outputs` compares the files with the design.

## Files, Git and settings

**Does the tool use the internet?** Never. A test checks this.

**Where do I put the project in Git?** The project folder is the repository (or a folder in it). All files in it are plain JSON in a fixed format, so diffs show only real changes. The tool writes the `.gitignore` for you. See [`HOWTO.md`](HOWTO.md) section 15.

**What do I commit?** Commit the full project folder. You can commit `outputs/` or ignore it: the tool can always make it again.

**Where does the app keep my settings?** **Settings > About** names the file. It holds the theme, the interface size and your other choices, never design data. On Ubuntu it is `~/.config/HarnessDesigner/HarnessDesigner.ini`.

## Problems

| You see | Why, and what to do |
| --- | --- |
| `harness: command not found` after `install.sh` | `~/.local/bin` is not on your PATH. Run `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc && . ~/.bashrc`, or log out and log in again. |
| On Ubuntu the app does not start; a message about `xcb`, `libEGL` or `libxkbcommon` | System libraries are missing. The packaged app names the missing library and gives the `sudo apt install` line (`harness-design-studio-gui --check-system` does only that check). On a source install, run `sudo apt install libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0`. |
| The window is tiny, or the text is too small or too large | Use **Settings > Appearance > Interface size** or **View > Interface size**. The first size follows your screen. A change takes about a second. To reset, delete the settings file (**Settings > About** names it; on Ubuntu `~/.config/HarnessDesigner/HarnessDesigner.ini`). |
| *Read-only* banner | A newer version of the tool saved the project, or it is open in another window, or its folder cannot be locked for editing (for example read-only media). Install the newer tool, close the other window, or copy the project to a folder where you can write. Nothing was changed. |
| *Project already open* | Another window or session has it open. Close it there, or select **Open read-only**. The tool takes over a lock that a crashed session left on the same computer, also after a restart. It does not take over a lock from another computer: the message names the lock file that you can delete if you are sure that nobody has the project open. |
| *Older project format* (*This project is in format N. Upgrade?*) | An older version saved the project. **Upgrade** copies the original files to `.migration-backup-vN` in the project folder and upgrades the project. Then it checks that the model hash, the findings, the released baselines and a full export are the same. If something is different, it puts back each file. **Open read-only** lets you look and changes nothing; its note says *Upgrade it to edit it.* An older version of the tool opens an upgraded project read-only. To see what changes before you upgrade, run `harness-design-studio migrate DIR --dry-run`: it writes nothing ([upgrade a project](user-manual/upgrade-a-project.md)). |
| *This project has problems* (recovery view) | Some files could not be loaded. All other files were loaded. **Save salvaged copy** writes a clean copy. The original is protected and the tool never writes over it. |
| *Unsaved changes found* at the start | The last session stopped before it saved. **Restore** brings back your last edits. |
| `harness-design-studio new` says that the folder is not empty | Use a folder that does not exist yet (or is empty). The command never writes over files. |
| `harness-design-studio generate` says *not saved* | The project has errors. Run `harness-design-studio validate DIR` and fix what it shows. |
| A wire gauge says *pending* | A value is missing. `harness-design-studio config DIR` tells which. A gauge also needs the **Max current** of the interface and the segment lengths. |
| `harness-design-studio release` says *blocked* | Each reason is in words. Usually: a gauge or a length is missing; an error is open; the configuration files are still placeholders (review them and set `"placeholder": false`, or give a reason with `--accept-placeholders`); or a part is not approved (approve it in the parts list, or give a reason with `--accept-unapproved-parts`). |
| *Outputs out of date* (status chip or banner) | The design changed after the last export. Export again. (The chip and the banner are problem notices: **View > Show problem notices** hides them. The Systems engineer role starts with them off.) |
| *Windows protected your PC* when you start the setup program or the editor | The Windows packages have no Windows code-signing certificate. Compare the checksum first ([`INSTALL.md`](INSTALL.md)). Then select **More info** and **Run anyway**. |
| **Export…** opens a folder chooser first, or does nothing | The project has no folder yet (the sample, or a project that you did not save), so it asks where to save it first. If you cancel the chooser, the export stops. See [Troubleshooting](TROUBLESHOOTING.md#in-the-app-export-opens-a-folder-chooser-or-does-nothing). |
| *Blocked because it touches released items* | The harness is released, and also the parts, interface types and configuration values that it uses. The tool refuses an edit, `harness-design-studio import-parts` or `harness-design-studio config` that changes them. Start a new version (`harness-design-studio new-version --kind ...`), make the change and release again. |
| `import-netlist` says that a file is not a netlist | Use the `.net` (S-expression) or XML export of KiCad, not a `.kicad_sch` file. |
| `kicad-cli` cannot load a library | This is a problem of the KiCad installation. Export the netlist from the schematic editor (File > Export > Netlist). |
| An import says that *row N* has a problem | The import applied nothing. Fix the row; the message tells what is wrong. Use `--dry-run` to check first. |
| A merge conflict in a project file | Open the file and resolve the markers as in other text files. Then `harness-design-studio check DIR` finds markers that stay. If the file is `generated/generation.json` (two persons both clicked Generate), or a harness or `logical/links.json` that both branches added with the same ID, run `harness-design-studio merge-fix DIR`. |
| Exit code 2 from `harness-design-studio` | A usage error, or a project that the tool cannot read (also a project with damaged files: `harness-design-studio validate DIR` lists them). The message tells which. Exit code 1 means that the project has errors or that a step is blocked. 0 is success. 130 means that you pressed Ctrl-C. |

## Still stuck

Run `harness-design-studio validate DIR` and `harness-design-studio drc DIR` and read the messages. Each message tells what is wrong and how to fix it. Include their output when you ask for help. The messages name devices, interfaces and parts: read them first if the project is confidential.

Next: [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md), [`GLOSSARY.md`](GLOSSARY.md), [user manual](user-manual/README.md).

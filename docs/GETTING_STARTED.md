# Getting started

This page shows the first steps with Harness Design Studio. You make a small harness, save it, check the rules, accept a warning with a reason, and export the outputs. Part A uses the Workbench (the GUI). Part B does the same on the command line. Part C is the block diagram of a project, for systems engineers and AIT. Part D makes the tool fit your team: your own types, harness fields, labels and a team standard.

The names on this page (`OBC`, `RS422 data nominal`, `FM`, `TVAC` and so on) are examples. Every list of names in the tool is yours to extend: see [Part D](#part-d-make-the-tool-fit-your-team).

All the data on this page is fictitious (EXAMPLE).

If you like to watch first: four short tutorial videos show the same steps in the Workbench, one for all roles and one each for systems, electrical and AIT engineers. They are files of the [6.43.1 release](https://github.com/0h3xn4/wireviz_harness-design-studio/releases/tag/v6.43.1), with subtitles; the [README](../README.md#tutorial-videos) lists them.

## Before you start

1. Check how Harness Design Studio is installed on your computer:
   - **From a release package** (the `.deb`, the `.tar.gz`, the Windows setup or the `.zip`): there is nothing more to install. The package holds Python, Qt and Graphviz. Do not install Python, Graphviz or Harness Design Studio with `pip` as well: a second copy can be another version, and its Graphviz can draw the diagrams in a different way.
     To update from the `.zip`: unpack the new `.zip`, point your PATH entry at its `bin\` folder and your shortcuts at the new folder, then delete the old folder. Each `.zip` unpacks into a folder of its own, so a PATH entry of the old one keeps starting the old version.
   - **From the source or the wheel**: you need Python 3.11 or later. Install it with the Workbench (`pip install ".[gui]"`) and install Graphviz. Make sure that `dot -V` works. The steps are in the [README](../README.md#install-from-the-source).
2. Type `harness-design-studio --version`. It shows the version of Harness Design Studio and of WireViz. Give this line when you report a problem.
3. Make an empty folder for your work, for example `demo`.

## Part A: the Workbench

### Start the Workbench

1. Type `harness-design-studio-gui` (or `harness-design-studio gui`).
2. The window opens with an empty harness on the **Harness** tab. The tab shows the start card, the home screen of the Workbench. The Inspector is hidden while it shows.
3. **Recent files** come first: the harnesses and block diagrams that you opened or saved last, one row each. A row shows the file name (a block diagram as *Block diagram: <project folder>*), then when the file was changed last (*changed today 10:41*, *changed yesterday 16:02* or the date) and its folder. A row says *unsaved changes kept* when the Workbench kept changes that you did not save (opening the file offers them), and *not found* when the file is no longer there. Click a row to open it. The first row has the keyboard focus, so **Enter** opens your last work; the arrow keys go to the others. Right-click a row to **Pin to top** (a pinned file stays at the top and never falls off the list), **Unpin**, **Remove from list** (the file stays on the disk) or **Clear list** (the pinned files stay). The same list is in **File > Open recent**. A file on a mapped network drive keeps its drive letter (`P:\…`), as you opened it. The Workbench never opens a file by itself.
4. Below the list are the start actions, with the texts and keys of the **File** menu: **New harness…** (`Ctrl+N`, the main action), **Open…** (`Ctrl+O`) and **Block diagram…** (`Ctrl+Shift+B`: the block diagram of a project folder on the **System** tab, see [Part C](#build-the-harnesses-from-the-diagram-ait)). A small row below has **Open example…** (copies a shipped example into a folder of yours and opens the copy, as **File > Open example…**) and **User manual** (`F1`). Once a file is on the list, **Hide** hides that row; both stay in the **File** and **Help** menus, and **Help > Example and manual on the start card** shows the row again. Under the list, the card says what the folder of the selected file has: its config folder, its connector library and its block diagram, with **Config…**, **Set library…** or **Create diagram** for what is missing, or one line when it has all three (see [The start card](QUICK_START.md#the-start-card)). In a low window these lines step aside, so that the list and the start actions stay in sight.
5. At the first start, when the list is still empty, the card shows one instruction and the complete **flatsat** example instead: click **Open the example** to copy it into `Documents/Harness Design Studio examples/flatsat` and open its block diagram. When that folder already holds a changed copy, the **Open example** window opens and says why; the Workbench never writes over a file.
6. When Graphviz is not installed, the card says so at the top: **Preview** and **Export** cannot draw the harness without it. When Graphviz is there but does not answer the short start check (on Windows a `dot` can hang after its work), it is asked once more; when it does not answer again, the card says *Graphviz did not answer within 2 s, also on a second try*, not that it is missing: **Preview** and **Export** still try it when they draw. The start check runs beside the window: the Workbench takes keys and clicks while Graphviz is asked, and the card says nothing about Graphviz until the answer comes. The **Preview** checks Graphviz once, at its first drawing, not before each drawing. Work that a Workbench kept and did not save is offered at the top too (see [If the Workbench stopped](#if-the-workbench-stopped)).
7. **File > Close** (`Ctrl+W`) closes the harness and goes back to the start card. It asks first when there are changes that are not saved.
8. The window follows the light or dark colour scheme of your system. It uses the fonts that come with it (Inter and JetBrains Mono, SIL Open Font License 1.1). **Edit > Preferences…** (key `Ctrl+,`) holds what you choose for yourself on this computer. Each change is saved and shown at once; there is no OK button. Preferences never change a project, a check or an exported file, so a colleague with other preferences makes the same files from the same project (the settings of a project are in **Design > Config and parts…**).
   - **Colour scheme**: **Follow the system** (the default; it names the scheme the system asks for now), **Light** or **Dark**.
   - **Text size**: 100 % (the default), 115, 130, 150, 175 or 200 %. It makes the text of every window larger, on top of the display scaling of the system. Use it on Windows, whose own text size does not reach the Workbench (see [Work by keyboard and with a screen reader](#work-by-keyboard-and-with-a-screen-reader)).
   - **Your name**: the first value of *By* in a new row of **Design > Change register…** and of **Waived by** when you waive a finding. You can still change it there. When it is empty, a new change takes the name of the row before it and a waiver your login name.
   - **Team standards**: the folder of your team's standards, the same setting as **Change folder…** in **Design > Team standards…**. **Use default** goes back to the default folder.
   - **Settings folder**: the folder of these preferences, the recent files, the error log `workbench-errors.log` and the copies of unsaved work. **Copy path** copies it to the clipboard.
   - **Start card**: shows or hides the row **Open example…** and **User manual**, as **Help > Example and manual on the start card** does.
   - **Forget remembered choices**: Export remembers whether you ticked the PDF and the label list and which paper you chose, the pin face the side you looked from, and **Import tool files** the templates. After this they start with their first choices the next time they open.
   - **Restore defaults** sets every preference above back to its default (the remembered choices stay) and names the name it cleared, so that you can type it again.
9. The window works with a screen reader and by keyboard alone: each button, field and list has a name, the canvas tells how many connectors, splices and wires it shows, and the keyboard focus is always framed (see [Work by keyboard and with a screen reader](#work-by-keyboard-and-with-a-screen-reader)). At a large text size of the system, a long file name in the toolbar and a long cable name in the Inspector are shortened in the middle (`…`). Hold the pointer on the file name to see all of it.

![The start card on the Harness tab: Recent files with a pinned block diagram of the flatsat example and three harnesses, each with when it was changed and its folder; under the list one line that says the folder of the selected file has its config folder, connector library and block diagram; below them New harness… (Ctrl+N), Open… (Ctrl+O) and Block diagram… (Ctrl+Shift+B), and a small row with Open example…, User manual (F1) and Hide](images/home-screen.png)

The window has these parts:

- The toolbar: the file name, **Undo** and **Redo** (icons only), **Check**, **Export**, **Add connector**, **Add splice**, **Solder joint**, **Wire**, **Connect pins** and **Block diagram**. On the **System** tab it keeps only **Undo**, **Redo** and **Check**, which act on the block diagram there; the diagram has its own toolbar under the tabs. Hold the pointer on the file name to see its full path. The window title names the file and its last two folders, for example *bench.yml (projB/rev_B)*, so that two files of the same name do not look the same. In a narrow window, the toolbar drops the texts of the less used buttons first and keeps their icons.
- Five tabs: **System** (the block diagram of the project, see [Part C](#part-c-the-block-diagram-for-systems-engineers)), **Harness** (the canvas), **Wires** (one row for each wire), **Pin matrix** (the review table of the pins) and **Preview** (the WireViz diagram). The Workbench starts on the Harness tab.
- The **Inspector** on the right. It shows the values of the selected item. When nothing is selected, it shows the fields **Harness label**, **Harness kind**, **Implements** (the interfaces of the block diagram that the harness builds, with **Show in block diagram**) and **Harness requirements**, and the WireViz metadata of the harness. On the System tab, the **Properties** of the block diagram take its place.

The mouse wheel scrolls the Inspector, the **Properties** and every window, wherever the pointer rests: it never changes a drop-down, a number field or a cell of a table, so a value cannot change while you only scroll to a field lower down. To change a value, click the box and choose, or use the keys: the arrow keys choose in a box that has the focus, and `Alt+Down` opens its list (the wheel scrolls an open list as before).
- The menus **File**, **Edit**, **Insert**, **View**, **Design**, **Diagram** and **Help**. **Diagram** is there only while the System tab shows a project (before its diagram exists, with **Create diagram**), so the start card of an empty window has six menus. **Edit** changes what is there (Undo, Cut, Copy, Paste, Delete, Find, Go to) and, at its end, holds your **Preferences…**. **Undo** and **Redo** select again what they change, for example the parts that come back after a delete, and scroll to them when they are out of view. **Redo** is `Ctrl+Shift+Z` or `Ctrl+Y`, on Linux and on Windows. `Ctrl+Z` and `Ctrl+Shift+Z` (`Ctrl+Y`) also work in the windows that add to the harness: **Devices**, **Library**, **Add connector**, **Connect pins**, **Connect**, **Solder joint** and **Change register**. **Insert** adds parts and wires (connectors, splices, solder joints, the library, the devices, wires, grouping into cables). **View** shows each tab (**System** `Ctrl+1`, **Harness** `Ctrl+2`, **Wires** `Ctrl+3`, **Pin matrix** `Ctrl+4`, **Preview** `Ctrl+5`, with the keyboard focus in it, so the next key acts there) and zooms. **File** also shows the block diagram of the project (**Block diagram…**), exports every harness of the project that is not current (**Export project…**) and writes the project report (**Project report…**). **File > New…** while the System tab shows a project makes the new harness in that project: its config and library, and Save starts in its folder. **Design** holds the rule check, the check against an ICD, the config folder, the types of the project, the team standards, the requirements, the parts of the project and the change register of the harness (**Change register…**, see [Record what changed](#record-what-changed)). **Diagram** holds the actions of the block diagram on the System tab (see [Part C](#draw-the-diagram)). **Edit > Go to…** (`Ctrl+P`) jumps to a harness, block, link, subsystem, connector of a harness (by its name or what it plugs into: `PCDU J2`) or requirement ID of the project by a part of its name: type `W104`, `OBC`, `IF-6` or `REQ-PWR`, or two words from a review comment such as `W104 IF-6`, then press Enter. A harness opens (Go to asks about unsaved work first, as **Open** does), with the connector or wire of a requirement selected; a block, link or subsystem is selected on the System tab; a requirement that nothing names opens **Design > Requirements…**. The window names the project folder and each row its file in that folder, so a harness of the same name in an old copy of the project is never offered. Go to, **Export project…** and **Project report…** take one project: the one of the System tab while it shows, else the folder of the open harness; when Go to shows a link of another project, the status bar says that the System tab now shows it. On the System tab, of the rows that match equally well, the links, blocks and subsystems come before the harnesses, so Enter on the first row stays on the tab. A row whose name is the text you typed still comes first: `W201` lists the harness W201 first. A harness whose sidecar cannot be read says so on its row, and a requirement is then *not traced in the files that can be read*. Once you type a word, Go to also lists the wires that carry a signal in every harness of the project (`+28V` lists `+28V_OBC · W101 (Flatsat) W1:1 · PCDU J2 1 → OBC J1 1` and the other supplies), and Enter opens the harness with that wire selected. A wire without a signal name is found with **Edit > Find…** in the open harness. A part number lists every item of the project that holds it (`EX-DS09S-BS` lists the six D-sub sockets of the flatsat, `Part EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector) · also FS-DS09-F`; `EX-DS09*` takes the whole series), and Enter opens the harness with that item selected. **Help > Find command…** (`Ctrl+Shift+P`) finds any menu command by a part of its name: type `zoom` or `connector`, then press Enter to run it. **Help > User manual** (`F1`) shows this manual inside the Workbench, with a contents list and a search box: `F1` opens it at the part about the tab or window you are in (the **Wires** tab at [Add the wires](#add-the-wires), the **Types** window at [Add your own types](#add-your-own-types)). It opens no web page: a click on a web address copies it to the clipboard. Its first chapter is the [Quick start](QUICK_START.md). Each window starts with one header: its title, one sentence on what it is for and **How this works (F1)** at the right, which opens the same part of the manual; hold the pointer over it to read the rest of the notes of the window. **Help > About** shows the logo, the name and the version above its text.
- The status bar. It shows messages. At its right it always shows the mode while one is on (*Wire mode*, *Link mode*), what is selected (for example *2 connectors, 3 wires selected*) and the zoom (*100 %*). When the folder of the file is in a Git repository, it also shows the author of the last commit, for example *Last commit: EXAMPLE Author*. The Workbench reads the files of `.git` for this. It does not start Git, and it does not use the network. It shows the name only, not the e-mail address.

To start a new harness, select **File > New…** (or click **New harness…** on the start card). The dialog has one field, **Harness kind**: `not set`, the shipped kinds `FM`, `EM`, `QM`, `Flatsat` and `TVAC`, and the models and harness kinds of your project (`config/types.json`, see [Part D](#add-your-own-types)). Click **Create**. The kind goes into the sidecar (`harness.kind`) and chooses the config files of the kind. The Workbench never shows this dialog by itself: at start, the harness is empty and has no kind.

To start from an example, select **File > Open example…**. Select an example, click **Choose…** and select an empty folder. Click **Copy and open**. The Workbench copies the example, its sidecar and its config folder into the folder, and opens the copy. The rules then use the copied config folder. The Workbench never writes over a file, and it does not copy into a folder whose `config/` holds files of your own: the invented parts and limits of the example must not join the config of your project.

### Add two connectors

1. Click **Add connector** (Ctrl+K).
2. In **Name**, keep `J1`. In **Pins**, type `1-3`. In **Type**, type `D-sub`. In **Subtype**, type `female`.
3. Click **Add**. The dialog stays open for the next connector.
4. In **Name**, keep `J2`. In **Pins**, type `1-3`. In **Type**, type `D-sub`. In **Subtype**, type `male`.
5. Click **Add**, then click **Close**.

A name is one that no connector, joint, splice or cable of the harness has, also in other case: `j1` beside `J1` (or `sas_out` beside `SAS_OUT`) is refused and the Workbench names the one that is there, since a label read in capitals would not tell the two apart. This holds for every new name and every rename (**Name** in the Inspector); a rename that only changes the case of the same item (`SJ1` to `sj1`) is fine. A free name that the Workbench gives (the next `J`, `S`, `W` number) is free in either case too. A harness that holds such a pair already still opens, and no rule reports it.

The field **Pins** accepts a count (`8`), a range (`1-8`, `A1-A8`, or from high to low `8-1`) or a list (`1, 2, GND`). The field must not be empty. Type a range with a plain hyphen and no spaces. The dialog refuses a range that is typed in another way and tells you how to write it: `1–8` (an en dash, often copied from a datasheet), `1 - 8`, `-3`, `1-`, `A1-B3` (two prefixes) and `5.5`. A word that cannot be a pin name, for example `+5V`, becomes the signal of the next free pin, and the dialog tells you so. **Connect pins** uses the same rule for ranges. The Workbench never fills in a value for you.

### Add a connector from the library

When the project has a connector library (a folder that `config/library.json` names, see [Give the config folder](#give-the-config-folder)), **Add connector** lists its connectors in the first field, **From library**.

1. Click **Add connector** (Ctrl+K).
2. In **From library**, pick a connector, or type a part of its name, type or part number (for example `micro-d`) and pick it from the list.
3. The fields **Pins**, **Type** and **Subtype** show the values of the library and are greyed: they come from the library, with the pin labels and the part data. The text below them names the library file, the part and the pin labels. **Name** shows the next free name, for example `J3`; type another name if you need one.
4. Click **Add**. The connector is one step of **Undo**, and it keeps the name of its library entry, so that **Check** tells you when the entry changes later (see [Keep connectors in step with the library](#keep-connectors-in-step-with-the-library)). The pick stays for the next connector of the same kind.

Pick **New connector** at the top of the list to type the pins yourself again. Without a library, the dialog says so: click **Library…** to choose its folder. **Library…** opens **Insert > Connector library…**, where you also see the devices, the cables and the pins of each entry.

### Give the pins their signals

1. On the canvas, click the dot of pin 1 of `J1`. The Inspector shows the pin.
2. In **Signal**, type `TX+`.
3. Do the same for the other pins: `J1` pin 2 is `TX-`, pin 3 is `GND`. `J2` pin 1 is `RX+`, pin 2 is `RX-`, pin 3 is `GND`.

You can also double-click the space after a pin name on the canvas to set its signal.

To rename a signal later in every harness of the project (an ICD revision renames `VBAT` to `+28V_BAT`), select a pin or wire that carries it and choose **Edit > Rename signal…**. Type the new name and press **List places** (or Enter): the window lists each pin label and wire label of that name per harness, the labels that differ only in case (they are not changed), and the config files and library entries that name the signal (change them there). Where the new name is already a signal of another harness, the list names those places: the two become one signal, which is right for a chain and wrong for two feeds. **Rename** writes the harnesses as one step, each with its `.bak`, and changes only the label words in each file; the open harness changes in one undo step, and Ctrl+Z takes back that harness only (rename back to take the whole rename back). When the new name is a signal of a harness that holds the old one, nothing is renamed, so that two signals of one harness never become one. See [rename-signal](CLI.md#harness-design-studio-rename-signal).

![The window Rename signal of the flatsat example, under its header with How this works (F1), with the old name +BAT taken from the selected pin of W202 and the new name +28V_BAT typed: List places lists the two pin labels of W202 and the two of W203 that change, then the four library entries that still give pin 1 the label +BAT and are not changed, and the line 4 labels in 2 harnesses above the buttons List places, Rename and Close](images/rename-signal.png)

A plan that the bench filled in before the rename keeps its results: the list names each harness that changes and has one (*With a filled-in plan: W202. Their tests of this signal become renamed (same pins), not tests to repeat.*), and **File > Retest list…** counts a test whose only change is the signal name as *renamed*, not as a test to repeat (see [Export](#export)).

### Add the wires

To draw a wire:

1. Click **Wire** (W).
2. Click pin 1 of `J1`, then click pin 1 of `J2`.

You can also drag from a pin dot to another pin dot without **Wire**.

To paste a wire list:

1. Open the **Wires** tab.
2. Copy rows from a spreadsheet, with the columns `From`, `To`, `Cable`, `Wire label`, `Colour`, `Gauge`, `Length`, `Part` and `Note`. `Wire label` is the WireViz wire label, not the signal of a pin. A heading `Signal` is read as the same column.
3. Click in the table and push Ctrl+V.

```
From	To	Cable	Colour	Gauge	Length
J1:1	J2:1	W1	WH	0.25 mm2	0.5 m
J1:2	J2:2	W1	BU	0.25 mm2	0.5 m
J1:3	J2:3	W1	BK	0.25 mm2	0.5 m
```

To find your way in a long wire list, click a column heading of the **Wires** tab: the wires are sorted by that column (`J1:2` before `J1:10`). Click it again to sort down, a third time for the order of the file. Type in **Filter wires** above the table to show only the wires with that text in a cell; the line under the field says how many wires are hidden, and Esc shows all again. Sort and filter change only what you see, never the file. With a filter, Ctrl+A selects the rows that show, and Delete, Ctrl+G and **Ungroup cable** act on those rows only: a selected wire that the filter hides stays, and the status bar says so. The new line and pasted rows that wait always stay at the bottom.

Write each gauge and each length with its unit. A gauge without a unit (`24`) is refused: write `24 AWG` or `0.25 mm2`. A length can be in `mm`, `cm` or `m`. The Workbench converts it into the unit that the cable has already, so `450 mm` on a cable in metres is stored as `0.45`. A number without a unit is in the unit of the cable. For a cable that is not in metres, a number without a unit is refused, and the message asks you to write the unit.

A gauge and a length are values of the whole cable, not of one wire. A pasted row that gives a gauge or a length for a cable that exists already changes it for all wires of that cable, and the status bar says so. To give one wire another length, put it in a cable of its own.

The paste is all or nothing. If one row has a problem, no row is added. The rows stay below the wires. The bad row is red, its row header shows `!`, and the line under the table gives the reason. A row that only waits for the others shows `…`. Correct a cell, and the rows are tried again. Push Delete to remove rows that are not added. The Workbench asks before rows that wait are lost (**New**, **Open** or **Close**), and **Save** tells you that they are not in the file.

To connect many pins in one step:

1. Select **Insert > Connect pins…**, or click **Connect pins** in the toolbar. You can also right-click the **Wires** table and select **Connect pins…**. When two connectors are selected, they are the **From connector** and the **To connector**. To start from one connector, right-click its block on the canvas and select **Connect pins…**: that connector is the **From connector**.
2. Type the pins in **From pins** and **To pins** as a list (`1,2,5`), a range (`1-4`), a range from high to low (`24-19`) or a mixture (`1-3,7`). For example, `1-4` to `24-21` connects 1 to 24, 2 to 23, 3 to 22 and 4 to 21. Type a range with a plain hyphen and no spaces, as in **Add connector**: `1 - 4` and `1–4` are refused.
3. Leave **Cable** empty to give each wire a cable of its own. Or type a cable name: a name that exists adds the wires to that cable, and a new name makes a new cable. In **Wires**, type the wire numbers of the cable in the same way, or leave it empty to use the first free wires.
4. The list below shows each wire before it is added. The two lists must have the same count, or one side has one pin (all wires then go to that pin). An unknown pin, a wire number in use or a count that does not match shows its reason, and **Add wires** stays off.
5. Click **Add wires**. All the wires come in one step of **Undo**.

### Copy, cut and paste connectors

1. On the canvas, select the connectors (click, Ctrl+click or drag a frame around them).
2. Push Ctrl+C, or select **Edit > Copy**. The connectors, their sidecar data and the wires between them go to the clipboard as text. A selected cable goes with them.
3. Push Ctrl+V, or select **Edit > Paste**. The copies come in with free names (`J1` becomes `J4` when `J1` to `J3` are taken), near the blocks that you copied, where they cover no block. If you copied in a different window, they come in the middle of the view. The new blocks are selected.
4. Ctrl+X, or **Edit > Cut**, copies the connectors and then removes them with their wires.

Each paste and each cut is one step of **Undo**. Paste uses only a text that the Workbench copied. Another text, or a text that is damaged, changes nothing, and the status bar gives the reason. If a copied part has a picture and the folder of the target harness does not have that picture, WireViz does not find it: copy the picture into that folder first. In a text field or in a cell, Ctrl+C, Ctrl+X and Ctrl+V copy, cut and paste the text, as usual. On the **Wires** tab, Ctrl+V of copied connectors adds them too.

### Group wires into one cable

1. Select two or more wires: Ctrl+click them on the canvas, or select their rows on the **Wires** tab.
2. Push Ctrl+G, or right-click a selected wire (or a row) and select **Group into one cable**. To make a WireViz bundle (`category: bundle`), select **Group into a bundle**. The same entries are in the **Insert** menu. **Group into a bundle** also takes one wire: a wire that is a cable of its own becomes a one-wire bundle under its own name, with all its data (a loose single wire with its own part number); one wire of a bigger cable goes into a new one-wire bundle.
3. The wires go into one new cable, for example `W5`. Each wire keeps its ends, colour, gauge, length, signal and sidecar data. A cable that has no wire left goes. Wires that all come from bundles go into a bundle. The new cable gets the part data that the wires share (type, part number, manufacturer, MPN, supplier); a bundle gets the part of each wire. Part data that the wires do not share is left out, and the status bar names it.
4. The wires of one cable must have the same gauge and length. If they do not, or a shield does not fit, nothing changes, and the status bar gives the reason. Group, **Ungroup cable**, Cut, Paste, **Add splice** and Delete of harness items work on the **Harness** and **Wires** tabs; on the other tabs they change nothing. Cut of a connector says which of its wires go to other connectors: Paste brings back only the wires between pasted connectors, Undo brings back all.

To ungroup a cable, select it or one of its wires, then select **Ungroup cable**. Each wire then gets a cable of its own. The wires of a bundle keep their part number, manufacturer, MPN and type, and stay bundles; the part data of a plain cable names the whole cable, so the single wires do not get it, and the status bar names it. A shielded cable cannot be ungrouped. Each of these edits is one step of **Undo**.

### Add a solder joint

1. Click **Solder joint** in the toolbar, or select **Insert > Add solder joint…**.
2. In **Inputs**, type the number of wires that go into the joint (the default is 2). In **Outputs**, type the number of wires that leave it (the default is 1). Each is 1 to 64, and a joint has at least 3 pins: one input and one output is a splice of two wires, so use **Add splice** for that (when the counts give fewer than 3 pins, the other count goes up once the number is typed). Click **Add**.
3. The joint comes in selected, for example `S1`. Its name starts with the joint name prefix of the project: `S` unless your team set another one, for example `SJ` (**Design > Types of the project…**, **New solder joints start with**; see [Your own types](BLOCKS_FORMAT.md#your-own-types)). Its pins are `IN1`, `IN2`, … and then `OUT` for one output, or `OUT1`, `OUT2`, … for several outputs. The canvas shows them, so you can draw a wire to each pin. The rules and the harness plan take all the pins of the joint as one electrical node, so one joint with 14 inputs and 2 outputs is one node, as on the bench. The undo text and the status bar name both counts.
4. In the Inspector, **Termination** of the joint is `solder joint`. Select `crimp splice` for a crimped joint, or a termination of your project.

One joint is one net. When a plan of your team writes one joint name on two nets (for example the same `SJ3` on a LOW run and on a HIGH run), add two joints (`SJ3` and `SJ3B`): one joint would join the two nets into one, and the rules, the test sheet and the overview would show them as one node.

To change the count later, right-click the block of the joint: **Add input**, **Add output**, **Remove input** and **Remove output**. The Inspector of the joint has **Add input** and **Add output** under its pin table. Each change is one step of **Undo**. A new input comes after the last input; a new output comes at the end. When a joint with the one pin `OUT` gets a second output, `OUT` becomes `OUT1` (its wires and its sidecar data go with it) and the new pin is `OUT2`; when one output is left again, it becomes `OUT`. Remove takes the last input or output away, but only when it has no wires: otherwise the status bar names the wires to delete first. A joint keeps at least one input, one output and 3 pins.

A part that joins wires but came in as a connector (for example an imported lap splice) can be a joint too: right-click its block and select **Treat as solder joint**. All its pins are then one electrical node, and the block keeps its pins. Select the item again to make it a connector again. Each change is one step of **Undo**.

### Add several connectors of one kind

1. Select **Insert > Connector library…** and select a connector of the library.
2. In **Quantity**, next to **Add to harness**, type how many you need (1 to 50), for example `4`.
3. Click **Add to harness**. The connectors come in a row with the next free names, for example `X1` to `X4`. They are selected, and they are one step of **Undo**.

A quantity above 1 works only for a library connector that belongs to no device, for example one that you saved with **Save selection**. A connector of a device is added once, as `<DEVICE>_<CONNECTOR>` (for example `ADCS_J2`): a larger quantity is refused, and the status bar says so. All the connectors of the flatsat library belong to a device.

### Keep connectors in step with the library

A connector that you add from the library (**Insert > Connector library…** or **Insert > Devices…**) keeps the name of its library entry in the sidecar field `library`. When the entry changes later, for example a pin label in the library file, the rule `library-drift` of **Check** gives a warning that names what differs, and which side changed, for example *J1 differs from its library entry dsub9_female (the library entry changed since the add; the connector was not edited here): pin label of pin 1: PWR in the harness, PWR_28V in the library*. When the connector was changed in the harness, **Update from library** asks before it overwrites that change (**Keep my edit** is the default). When both sides changed, each line says which side changed it, and **Take library changes only** takes the library's lines and keeps yours. The rule reads the library folder of `config/library.json`. See [Library drift](CLI.md#library-drift).

1. Select the connector on the canvas.
2. Select **Insert > Connector library…**.
3. Click **Update from library**. The connector takes the library version: the type, the pins, the pin labels, the part fields and the pin data that the entry gives. Its name, wires, mates and label stay. The change is one step of **Undo**.

When the connector matches its entry, the window says *nothing to update* and changes nothing. A connector that names no library entry cannot be updated: the window says so.

Under a selected connector entry, the window shows which harnesses of the folder use it, with their state, for example *Used in 2 harnesses of flatsat (1 changed here): W101 OBC_J1 (library changed); W102 OBC_J1 (library changed and changed here)*. To update the entry in all of them, click **Update harnesses of the project…**: tick the harnesses (a harness changed here starts unticked, so that its edit is not lost by mistake) and click **Update ticked harnesses**. Each file is saved once, with a `.bak` copy. See [Where an entry is used](CLI.md#where-an-entry-is-used).

### Save the harness

1. Select **File > Save as…**.
2. Type `demo.yml` in your work folder and save.

The Workbench writes two files:

- `demo.yml`: a pure WireViz file. Standard `wireviz` can read it.
- `demo.meta.yaml`: the sidecar with the extra data (for example the positions of the blocks). The Workbench writes it only when it holds a value.

The format of the sidecar is in [Sidecar and config format](META_FORMAT.md).

Windows keeps the names CON, PRN, AUX, NUL, COM1 to COM9 and LPT1 to LPT9 for devices, also with an extension (`con.yml`), and does not open a file of such a name. The Workbench and the command line therefore refuse these names for every new file, also on Linux, so that the project opens on every computer: a harness, a library device or part, a new harness made from the block diagram, a harness kind or model (it is also a folder name) and a team standard. The message says why and offers another name (`CON_1.yml`). A file of such a name that was made before still opens and saves.

**Save**, **Save as…**, **Check** and **Export** first take the value that you are still typing in the Inspector or in a cell. If the Workbench refuses that value, the save stops, the message gives the reason, and the file does not change. The refused text stays in its field with a red frame and a warning sign, and the reason is in its tooltip, so you can correct it; a field of the **Properties** on the System tab does the same. Select another item, or type a value that is taken, and the field shows the value of the file again. Once the Workbench said why, the next **Save** goes on and keeps the value of the file, and its message names the field each time (`Saved W101.yml. Depth (mm) keeps 9.5: '12,5' was not taken.`); a close (or opening another file) asks each time: **Cancel** keeps the typed text in its field to correct it, **Discard the typed value** goes on.

Each save keeps each file that it rewrites as a backup first: `demo.yml.bak` and `demo.meta.yaml.bak`. A file that did not change is not written, so it gets no new backup. **Save** with no change since you opened or saved the harness writes nothing and says so (*Nothing to save: demo.yml has no change since it was opened or saved*), so a file written by hand keeps its comments and its layout, and Git shows no change. The first save after a change writes the whole `.yml` in the layout of the Workbench: one connection set per wire, block style, the comments at the top kept, the comments at the end of a line gone. The command line edits the same file in another way: `rename-signal`, for example, changes only the lines of the signal and keeps the layout of the file. So the same change made once in the Workbench and once on the command line gives two files that differ in layout, though WireViz draws the same harness and the same BOM from both. In Git, or in **Changes in the project since…** and `diff --rev`, the first Workbench save of a file written by hand then shows many rewritten connection lines where no wire changed. To keep later diffs short, let the first Workbench save of a file written by hand carry only a small change (a note, for example), and commit it on its own with a message that says it rewrites the layout. After that, a Workbench save changes only the lines of the change. A connector that the file places alone, with no wire (`- [J1]` under `connections`, as in a library device), stays so, and WireViz still draws it and lists it in the BOM. If the disk is full or you cannot write to the folder, the status bar tells you in plain words. The old file then stays as it was.

**Save as…** refuses a name that Windows cannot hold, on Ubuntu too, so that the project still opens on a Windows PC: a name with one of `< > : " / \ | ? *`, or a name that ends in a dot or a space (`W101.yml.`). The error box says which character it is. **Save as…** adds `.yml` to a name that you type without it. If a harness of that name is already there (you typed `W102` and `W102.yml` exists), the Workbench asks *W102.yml already exists. Replace it with a copy of this harness?* before it writes; the default is **Cancel**, and then nothing is written. It asks the same when only the sidecar of a removed harness is there. After you replace a harness, the status bar names the backup that keeps the replaced file (`W102.yml.bak`). **Save** without a change after that writes nothing, so that the backup stays until you save a change.

### Files that the Workbench keeps next to the harness

While `demo.yml` is open, the Workbench writes some small files into the same folder:

- `.demo.yml.lock`: the lock. It tells another Workbench that the file is open. If you open the file a second time, the Workbench asks first. **Cancel** is the default button, so `Enter` opens nothing; select **Open anyway** only when you are sure that nobody works on the file. The question before **Save** writes over a file that changed on disk has **Cancel** as its default button too. When you close the file, the lock goes. A lock of a Workbench that stopped on this computer is removed automatically.
- `demo.yml.autosave` and `demo.meta.yaml.autosave`: a copy of the work that you did not save. The Workbench writes it one minute after a change. A save removes it. `demo.yml.base.autosave` records which state of `demo.yml` and its sidecar the copy was made from, so that the Workbench can tell when the file changed after the copy. A harness without a file name gets its copy in the settings folder of the Workbench (`unsaved/`) once you changed anything in it, a title alone too; when the Workbench stopped without a save, the start card of the next Workbench offers it (**Restore** or **Delete copy**).

### If the file changes on disk

Another program can change `demo.yml` while it is open. When you come back to the Workbench window, it compares the files with the disk:

1. If they changed, the Workbench asks: *demo.yml changed on disk. Reload it?* The question names the file that changed: when only the sidecar changed, it reads *demo.meta.yaml changed on disk: another program changed the change register or other details of demo.yml.*
2. Select **Reload** to read the files again. Your changes that are not saved go.
3. Select **Keep mine** to keep your version. The next save writes it over the files on disk.

When only the sidecar was removed, the question says so: *demo.meta.yaml was removed from the disk …*. If **Reload** cannot read the files (another program is still writing them, or left them broken), your version stays open, a box says why, and the next save asks before it writes over the files on disk.

If you save and the file changed on disk, the Workbench asks before it writes over it.

When another program only added rows to the change register (`harness-design-studio changes demo.yml --add ...`), the Workbench does not ask: it takes the new rows into the open harness and keeps your edits, and the status bar names the rows (*demo.meta.yaml changed on disk: another program added to the change register (SV003). Taken in; your edits stay.*). The next save writes both. Ctrl+Z takes back your own edits, not the new rows. If you changed the change register in the Workbench too, it asks as above.

### Words that YAML reads as something else

A harness file written by hand or by another tool can hold words that YAML reads as something else when they are written without quotes: a relay pin label `NO` (normally open) is read as *false* and is gone, `ON` and `YES` are read as *true*, `OFF` as *false*, a pin `010` is the octal number 8, a pin `08` is a text while `07` is the number 7, `1:20` is 80, a version `1.10` is 1.1 and a part number `0123` is 83 in the BOM. Nothing on the drawing looks wrong except a missing label or a pin number that moved.

When the Workbench opens such a file, it shows one note that lists each word with its line and column and what YAML reads (for example *line 3, col 22   X1 pinlabels: NO is read as false*; with several files, the file name comes first). **Check** and the note of a read-only file also say how to write each word (*write 'NO' (in quotes)*):

1. Select **Quote them** to write the same files with these words in quotes. A pin or a wire number such as `010` is written as the number it says (`10`), because WireViz reads a pin of a connection set as a whole number. Nothing else in the files changes, their comments and layout stay, and the files before are kept as `.bak`. **Edit > Undo** takes it back in the open harness. When a connection already uses such a pin as read (`010` is the pin 8, and a connection names the pin 8), nothing is changed and the message names that connection: change its pin first.
2. Select **Not now** to leave the files as they are. **Check** lists the words as `yaml-reads-as` warnings, and `harness-design-studio drc` lists them too. When you save the harness later, the save writes these words as the file wrote them, in quotes (`'NO'`), where the harness still has the value read; a pin or a wire number is saved as the number the harness used (`010` as 8).

A read-only file gets the note with **OK** only. When such a word makes WireViz refuse the file (`ON` among the pin labels is the pin 1 to WireViz: *X1:1 is defined both in pinlabels and pins*), the message names the word and how to write it. `harness-design-studio library list` and the library window name such words in the entry files, and `harness-design-studio blocks check FOLDER` names them in the texts of the `system.blocks.yaml` of the project folder.

![The note that the Workbench shows when it opens W301.yml, a relay lead whose pin labels NO and ON are written without quotes: a table of each word with its line and column and what YAML reads it as and what Quote them writes for it (K1 pinlabels: NO is read as false; Quote them writes 'NO', S1 pinlabels: ON is read as true; Quote them writes 'ON'), what Quote them does (each word written as its line says, in quotes or a number without its leading zeros) and what Not now does, and the buttons Quote them and Not now](images/yaml-words.png)

### Texts with &, < or >

WireViz puts the texts of a connector or cable (its name, type, manufacturer, part numbers, notes, pins, pin labels, wire labels and accessories) into the drawing as Graphviz markup. An `&`, `<` or `>` there (`Smith & Sons`, `D-sub <9>`, `keep > 5 mm`) stops the drawing, in upstream WireViz as in HDS. The Workbench therefore refuses such a text when you type it, and says what to type instead: *and* for `&`, words or brackets for `<` and `>` (`Smith and Sons`, `D-sub (9)`). The commands that write a harness refuse it too: `library add` of a library part whose maker is `Smith & Sons`, for example, stops with the same message and writes nothing. A file written by hand that holds such a text still opens, can be edited and saved; **Check** lists each such text as a `text-not-drawable` error with its connector or cable and field, and the Preview and the export name the text instead of the Graphviz error. A link `<a href=...>Molex</a>`, the Graphviz text tags (`<b>`, `<i>`, `<br/>`) and a character reference such as `&amp;` still draw. The lines of the parts list are not drawn, but the HTML page of the WireViz BOM reads them as HTML: an `&`, `<` or `>` there (`Tape <black>`) is kept, with a note, and **Check** lists it as a `bom-text-markup` warning, because that page drops or breaks the text (the `.bom.tsv`, the plan and the PDF show it as written).

A hand-written file that WireViz cannot read at all gets a message with the connector or cable and the line: a connector with nothing under its name, a key that WireViz does not know (*did you mean pincolors?*), `pins: 3` where a list is meant (write `pincount: 3`), or a connection set that uses a wire number that the cable does not have. A sidecar key that YAML reads as something else (`NO:` is false) is named with its line and how to write it in quotes: keep the key, it holds the pin data.

### If the Workbench stopped

The Workbench always starts with an empty harness. It does not restore anything at the start. To get your work back:

1. Open `demo.yml` with **File > Open…** (or click its row on the start card: the row says *unsaved changes kept*).
2. If an autosave copy holds changes that are not saved, the Workbench asks: *An autosave copy of demo.yml from (time) holds changes that were not saved. Restore it?*
3. Select **Restore** to load the copy. The harness then shows as not saved. **Undo** goes back to the file on disk.
4. Select **Delete the copy** to remove it. Select **Not now** to keep it for later: it stays until you open the file again and restore or delete it. Opening another harness, **New**, **Close**, a save or closing the Workbench does not remove it. While it waits, the copy of new unsaved work on that file goes into the folder `unsaved` of the settings folder (see below), so the kept copy is not written over.
5. Save the harness to keep the restored work.

If `demo.yml` changed on disk after the copy was made (a colleague saved it, or `harness-design-studio changes --add` wrote the sidecar), the question says so and names the time: *demo.yml changed on disk after this copy was made (last written …). Restore puts the copy in place of those later changes; Save then asks before it writes over them.* Its default button is then **Not now**. After **Restore**, the status bar says that the copy is older, and the next save asks *demo.yml changed on disk since you opened it. Save your version over it?* (the default is **Cancel**). A copy that an older Workbench (6.43 or before) wrote has no record of its file state: the Workbench then calls it older when the file was written after the copy.

A harness that has no file name yet is not lost either. Its copy is in the folder `unsaved` of the settings folder of the Workbench. When the next Workbench starts, the start card offers it: click **Restore** to load it, or **Delete copy** to remove it. The Workbench still starts with an empty harness. When that copy is of work on a file (a read-only file, or a file whose kept copy waits), the start card names the file, and after **Restore** **Save** offers that file, with the config folder next to it.

When Windows closes the Workbench (you sign out or restart, or the setup of a new version closes it) or the Ubuntu desktop session ends, the Workbench first puts the unsaved changes into the autosave copy, at once. A value that you were still typing in the Inspector or a table goes into the copy too. Then it comes to the front and asks as at every close, with one sentence before the question that says why it comes now (*Windows or a setup asked to close Harness Design Studio.*, on Ubuntu *The desktop session is ending and asked to close Harness Design Studio.*): **Save** writes your file, **Discard** drops the changes and the copy, **Cancel** calls the sign-out off and you go on working. It also asks about text typed in another window and not saved or set yet (the pin tables of **Edit device…** or **New device…**, a waiver reason, a value in **Config and parts…**, a prefix in **Types…**, a part in **Parts of the project**). The setup wizard waits on *Closing applications* until you answer; a setup that runs without its windows does not wait: it stops with exit code 5 and changes nothing, so run it again after the answer. When the Workbench still runs about 10 seconds after your answer, its status line says so (*Harness Design Studio was not closed after all: … run the setup again.*). Windows may still end the Workbench when nobody answers (*Shut down anyway* at a sign-out), and the Ubuntu desktop may allow no question at all. Then your file is not changed and the copy holds the work: open the file again as above, the start card says *unsaved changes kept* on its row, and the Workbench offers **Restore**. A harness without a file name gets the copy in the folder `unsaved`, as above. The block diagram needs no copy: each change is saved at once. The text typed in another window has no copy: when a session end allowed no question, the start card of the next Workbench names those windows once (*When a sign-out, a restart or a setup ended the last Workbench, the text typed in these windows was not kept: …*). When the sign-out is called off (another program held it up) after an answer, your next key or click makes the Workbench ask again at the close, as always. Before you install a new version, save your work and close the Workbench anyway.

If the Workbench meets an error that it does not expect, it shows one box that names the log file `workbench-errors.log` in its settings folder, and you can go on working. Save your work, and give the log when you report the problem. When the settings file of the Workbench is damaged, the status bar names it once at the start: the settings that cannot be read (the recent files, the export choices) use their defaults, and each setting that you make again is saved.

### Find an item and show a part of the harness

1. Select **Edit > Find…** (Ctrl+F).
2. Type a part of a name, a signal or a part, for example `J2`, `J1:3`, `CAN_H`, `W1`, a part number, an MPN, a manufacturer, an interface, an ICD document, a wire colour (`RD`) or a gauge (`22 AWG`). The row says which field matches. A signal also finds the wires that end on its pins, after the pins, with their two ends (`Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3`).
3. Click a row, or push Enter. The Workbench selects the connector, pin, cable or wire and scrolls the canvas to it. Up and Down in the text field choose a row, and Enter shows that row; Enter again shows the next match, Shift+Enter the one before. The line under the list says these keys.

On the System tab, the same **Find…** searches the block diagram: blocks, subsystems, ports, links, types, requirement IDs, field values (`6,5` finds 6.5), notes and the harnesses that build a link. When nothing is found where Find searches but the other place has matches (the open harness, or the diagram), the line under the list says how many and on which tab (see [Draw and edit on the System tab](BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab)).

To see one part of the harness, use the box **Show** at the right of the tabs. Select a pin role (from the sidecar), a connector or a cable. The canvas fades all the other items. Select **All** to show everything again. The box does not change the file.

### Go to a harness, block or requirement

To open another harness of the project, or to find a block, a link or a requirement, without a search through folders:

1. Select **Edit > Go to…** (`Ctrl+P`).
2. Type a part of a name: a harness (`W201`), a block or a link (`OBC`, `IF-8`), a connector by what it plugs into (`PCDU J7`) or a requirement ID (`REQ-FS-030`). Two words narrow the list (`W104 IF-6`).
3. Push Enter to take the first row, or press Down to another row first (a click on a row takes it too). When a link and a harness both fit, for example the requirement `REQ-FS-030`, the **System** tab lists the link first: press Down to the row of the harness (`harness W105`), then Enter, to open it. A harness opens on the **Harness** tab (Go to asks about unsaved work first, as **Open** does); a block, a link or a subsystem is selected on the **System** tab, and the focus goes back to the canvas.

Go to takes one project: the one of the System tab while it shows, else the folder of the open harness. On the System tab, a double-click on a solid line opens its harness too.

Once you type a word, Go to also looks into the harnesses of the project, without opening them:

- **Signals.** `+28V` lists each wire that carries a signal of that name in every harness, with both ends (`Signal +28V_OBC · W101 (Flatsat) W1:1 · PCDU J2 1 → OBC J1 1`), so that one harness of a chain is not missed. Enter opens the harness with the wire selected, and the status bar says its ends. A word with `*` or `?` is a pattern of the whole name (`+28V*`), as for `wires --signal`.
- **Parts.** A part number (an MPN, a part ID or a supplier number) lists each connector, cable, wire, accessory and harness part that holds it, harness by harness (`Part EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector) · also FS-DS09-F`), for a batch that failed incoming inspection or a part that is no longer made. `EX-DS09*` takes the whole series. Enter opens the harness with the item selected. See [Find where a part is used](#find-where-a-part-is-used).

To find every wire of a signal, or every item of a part, in all harnesses of the project:

1. Select **Edit > Go to…** (`Ctrl+P`) and type the signal (`+BAT`) or the part number (`EX-DS09S-BS`). A word with `*` or `?` is a pattern of the whole name (`+28V*`, `EX-DS09*`).
2. Read the rows, harness by harness: a signal row names the harness, the wire and both ends (`Signal +BAT · W202 (Bench) W1:1 · BATSIM OUT 1 → BOB J1 1`), and the device pins of the signal follow; a part row names the harness and the item (`Part EX-DS09S-BS · W101 (Flatsat) OBC_J1 (connector)`). Every harness of the project counts, not only the open one.
3. Press Down to a row and push Enter: its harness opens on the **Harness** tab with the wire or the item selected.

![Edit > Go to… on the flatsat project with +28V typed: five signal rows, each with the signal, its harness and kind, the wire and both ends such as PCDU J3 1 to ADCS J1 1, then the device pins whose signal holds the word, with the icon of Pins of device, each with its harness file in the column File](images/go-to-signal.png)

![Edit > Go to… on the flatsat project with the pattern EX-DS09* typed: eleven part rows, the D-sub plugs EX-DS09P-BS and the sockets EX-DS09S-BS, each with its harness and kind, the connector that holds it and its part ID FS-DS09-M or FS-DS09-F](images/go-to-part.png)

### Change a wire

When the bench reports a change of a delivered harness (another colour, a new length), change the wire in the harness first:

1. Select the wire: click it on the canvas, or its row on the **Wires** tab. **Edit > Find…** finds it by its name, for example `W1:3`, by its colour (`BK`), or by the signal that the bench names, for example `RTN_SA`: the name of the pins at its ends. Find then lists those pins first (`Pin SAS_OUT:4  RTN_SA`) and the wire below them, with the signal and its two ends (`Wire W1:3  RTN_SA  SAS_OUT:4 - PCDU_J7:3`). Select the row of the wire, not a pin: a pin has no **Colour**.
2. In the Inspector, type the new value: **Colour** (for example `BU`), or **Gauge (cable W1)** and **Length (cable W2)** with the unit (`150 mm`, `0.75 mm2`). The gauge and the length belong to the whole cable.
3. Push Enter or click the canvas. Each change is one step of **Undo**. To move an end to another connector on the **Wires** tab, type `connector:pin` in **From** or **To** (`J2:3`); a connector alone (`J2`) keeps the pin number of the old end, and the status line names the pin.
4. Save the harness (`Ctrl+S`), then **Check** it (see [Check the rules](#check-the-rules)) and record the change for the cable maker (see [Record what changed](#record-what-changed)).

### Edit pins, cables and shields

- To add pins to a connector, click **+ pin** at the bottom of its block (one pin with the next number each click), or type the count of pins in **Pins** in the Inspector (`8` gives a connector of 4 pins the pins 5 to 8). Each is one step of **Undo**. The blocks under the connector move down by as much as the new rows need, so the block never grows over the block below it. A smaller count is refused: delete a pin as below. A splice has no **Pins** field; a solder joint changes its pins with **Add input** and **Add output**.
- To delete a pin, select it (click its dot) and push Delete. If wires use the pin, the Workbench asks first; the wires then go with the pin. A splice keeps its pin, and a connector keeps at least one pin. A pin of a mate or of the pin rows of the face is not deleted: change the mate or the rows first.
- To move wires into a cable, select the wires. In the Inspector, type the cable name in **Cable**. A new name makes a new cable. A cable that exists keeps its gauge and length. When the cable that the wires left has no wire any more, the Workbench asks whether to remove it (**Remove** or **Keep**): an empty cable would stay in the file, the BOM and the plan. The removal is a step of **Undo** of its own. The **Cable** column of the **Wires** tab asks the same.
- To name or rename a cable, select it (or click **Edit cable** under the fields of its wires) and type the new name in **Name**, for example `W1`. The name goes into the connections, the sidecar (`wires.<cable>`, `accessories.<cable>`) and the waivers that name the cable or one of its wires. A name that a connector or another cable has is refused.
- The gauge and the length belong to the whole cable. The Inspector labels them with the cable, for example **Gauge (cable W1)** and **Length (cable W1)**, and shows the length with its unit (`300 mm`, `1.2 m`). A change applies to all the wires of the cable, and the status bar says so, for example *Gauge of all 2 wires of C1 set to 20 AWG.* Type a gauge with its unit (`0.25 mm2`, `24 AWG`) and a length with its unit (`450 mm`, `1.2 m`). The rules for units are those of the [wire list paste](#add-the-wires).
- To edit a cable, select one of its wires and click **Edit cable** in the Inspector. Set **Shield** to `yes` or `no` (the WireViz `shield`). **Shield part** (the braid or foil of the shield, a part of `config/parts.json`: the list offers the parts of category `shield`), **Shield end A**, **Shield end B**, **Shield pin A** and **Shield pin B** go into the sidecar (`wires.<cable>.s`). The mass budget counts the shield part on the shield line of the cable. When you set **Shield** to `no`, the shield ends go too.
- A pin with no **Direction** in the sidecar shows the direction that the rules read from its signal name, for example `out (auto)` for `UART_TX`. The Workbench does not write this value. Select `out` to state it.
- To give the harness its label, click an empty place of the canvas, so that nothing is selected. In the Inspector, type the label in **Harness label**, for example `W001 (EXAMPLE)`. The label goes into the sidecar (`harness.label`) and into the first row of the sheet *Labels* of the plan. To remove the label, clear the field.
- To change the kind of the harness, click an empty place of the canvas. In the Inspector, select the **Harness kind**. Select `not set` to remove it from the sidecar.
- A connector has the field **Interface**, for example `UART1 (EXAMPLE)`, and the fields **Box connector type** and **Box connector gender**: the connector of the device that it plugs into, in the words of your team (for example `D-sub 9`, `male`). A device of the library fills them in; the sheets `CON_…` of the 5.3 plan show them. A pin has the field **Description** and the check box **Shared by design**. Tick it when several wires go to the pin by design: the sidecar gets `shared: true`, and the rule `pin-shared` leaves the pin out.
- A splice has the field **Termination**: `crimp splice`, `solder joint`, a termination of your project (see [Part D](#add-your-own-types)) or `not set`. The last entry of **Termination** and of **Harness kind**, **Add… (Types of the project)**, opens **Design > Types of the project…** at that list, to add a termination or kind of your own (for example `IDC` or `Bench`); the list in the Inspector offers it afterwards. A pin has the same field **Termination** (`crimp`, `solder` or one of the project). After **Add splice** (named with the splice name prefix of the project: `S1` unless your team set another one, for example `SP` in **Design > Types of the project…**, **New splices start with**), the new splice is selected, so you can set it at once.
- To split a wire at a splice, right-click the wire on the canvas or on the **Wires** tab, and select **Split wire at a splice** (also in the **Insert** menu). The wire then goes to a new splice, and a new wire goes from the splice to the other end. The new wire has no length: check the length of both parts. The Workbench selects the new splice, so you can set its **Termination**.
- To edit the pins of a connector, select the connector. Below **Notes**, the Inspector shows its pin table at once, with all its rows (the Inspector scrolls, not the table): one row for each pin, with **Pin label** (the WireViz `pinlabels`) and the sidecar fields **Function**, **Direction**, **Level**, **Role**, **Description**, **Shared** (`true` or `false`) and **Notes** (the pin notes). Double-click a cell to change it. Delete empties the selected cell. To paste from a spreadsheet, copy a block of cells, click the first cell in the table and push Ctrl+V. The paste is one step of **Undo**. If the block does not fit the table or a value is not permitted (for example a direction that is not `in`, `out` or `bidir`), nothing changes and the line below the table gives the reason. To rename a pin, use the canvas. For a larger view of the same table, click **Pin table…**.
- To take over a pin table of your team as it is, copy it with its row of headings (for example `Pinout`, `Function`, `Direction`, `Level`, `Description`) and paste it into any cell: each column goes into the column of its heading, and each row to the pin that it names, in any order (an ICD order such as 8, 9, 11, 2 is fine). A block without headings that you paste into the column **Pin** goes to the pins it names too. When the headings are missing or the columns are in another order, click **Pin table…**, then **Paste with columns…**: pick the column of the pin table for each pasted column (or leave it out), then **Paste**. Each column starts at *(leave out)*, unless its values say what it is: a first column of pin names is **Pin**, a column of direction words (also those of `naming.json`) is **Direction**, a column of `true` and `false` is **Shared**. A line under the choices shows what the first row becomes. While two pasted columns go to the same column of the table, the window names them and **Paste** is off, so that one does not overwrite the other; **Paste** is off too while nothing would be pasted. A heading that is no column of the table changes nothing and is named; add it to `pin_columns` of `naming.json` when your team always writes it so.
- The **Direction** column reads your team's direction words: `PWR-IN` becomes direction `in` and role `power`, `PWR-RET` role `return`, `GND` role `ground`, `SGND` role `signal_ground`, `SHIELD` role `shield`, `IN-OUT`, `I/O` and `IO` direction `bidir`, `PASSIVE` direction `passive` (a contact of a switch or a loop, which never drives: the rule `wire-direction` counts it as no output), `-` nothing (a role that you paste in the **Role** column comes first). The word itself is kept in the pin **Notes** (`direction word: PWR-IN`). The line below the table says what each word became. These words are defaults: `direction_words` of `naming.json` adds your own words or gives a built-in word another meaning (see [naming.json](META_FORMAT.md#namingjson)). A word that the table does not hold changes nothing and is named.
- To list the accessories of a connector or a cable (backshell, sleeving, heat shrink, labels), select it. The Inspector shows the table **Accessories** below the pin table of a connector and below the shield fields of a cable. Type the type of an accessory in the empty last row, for example `Backshell (EXAMPLE)`, then fill in **Subtype**, **Qty**, **Unit**, **Multiplier**, the part fields **Manufacturer**, **MPN**, **Supplier**, **SPN** and **Part number**, and **Part**, the part ID of the accessory in `config/parts.json` for the mass budget (it goes into the sidecar, not the `.yml`). **Multiplier** is empty or one of the words of WireViz: `pincount`, `populated` or `unpopulated` for a connector, `wirecount`, `terminations`, `length` or `total_length` for a cable; the BOM quantity is **Qty** times that value. By keyboard, F2 on the **Multiplier** cell opens its choice box: the arrow keys (or the first letter) choose a word, and Enter or Tab sets it; `Alt+Down` opens the list, where Enter sets the word at once. To remove an accessory, clear its type. You can paste a block of cells from a spreadsheet. Each change is one step of **Undo**. The accessories go into the `.yml` file as the WireViz `additional_components`, so standard WireViz reads them and lists each one in the BOM.
- The field **Notes** of a connector is the WireViz `notes`: WireViz draws them below the connector. To remove them, clear the field.
- **BOM part number**, **BOM manufacturer**, **BOM manufacturer part number**, **BOM supplier** and **BOM supplier part number** of a connector or a cable are the WireViz `pn`, `manufacturer`, `mpn`, `supplier` and `spn`: the drawing and the BOM show them. The sidecar has its own **Part** and **Manufacturer** for the rules and the plan. For a bundle, type one value for each wire, with commas: `FS-W22, FS-W22`. **Type** of a cable is the WireViz `type`.
- **Colour** of a connector or a cable is the WireViz `color`: the colour of the connector body or of the cable jacket, as a colour code (`BK`, `GNYE`), drawn beside its name. **Notes** of a cable are the WireViz `notes`, drawn below the cable.
- To add a part that belongs to the whole harness and to no connector or cable (cable ties, lacing cord, labels), click an empty place of the canvas. Below the tables **Authors** and **Revisions**, the Inspector shows the table **Parts list lines** (the WireViz `additional_bom_items`). Type the description in the empty last row, then **Qty**, **Unit**, **Designators** (the parts it goes with, such as `J1, J2`) and the part fields. WireViz adds each line to the BOM as it is written. Clear the description to remove a line; you can paste a block from a spreadsheet. Each change is one step of **Undo**.
- To record the check of a connector against its ICD, select it, click **Copy check hash** below **Check hash**, paste the hash into **Check hash** and type **Checked by** and **Checked on**. See [The check of a connector](META_FORMAT.md#the-check-of-a-connector).
- To put a logo in front of the company on the HTML page and the plan, click an empty place of the canvas and click **Logo…** below **Company**. Choose a picture of your own (PNG, SVG, ...): a save copies it into the folder `logo/` next to the harness. **No logo** takes it away and keeps the company text. The **Company** field shows the company text only and the line under the buttons names the logo file (`Logo: example-logo.png`); the picture tag stays in the file when you change the text.
- When the config folder has a reviewed `naming.json` with a `role_map`, a pin with no role shows the role that the map proposes for its signal name in grey, for example `return? (proposed, not stated)`, in the Inspector and in the **Role** column of the pin table. It is not saved, and the rules, the plan and the values to fill in do not read it: they still ask for the role. To keep it, type the role. See [naming.json](META_FORMAT.md#namingjson).

Each of these edits is one step of **Undo**.

A large harness stays fast: an edit changes only the items on the canvas and the rows of the **Wires** tab that it touches. To zoom, use Ctrl+wheel or **View > Zoom in** (Ctrl++), **View > Zoom out** (Ctrl+-) and **View > Fit to window** (Ctrl+0). With the mouse over the canvas, the zoom keeps the point under it; zoomed by key or menu with the mouse elsewhere, it keeps the selection in view: the connector you chose with Tab, or the wire, cable or pin that **Go to**, **Find** or the **Wires** tab selected (a long wire stays where a piece of it shows). When you zoom out far, the blocks show only their names, because the pin rows are too small to read. Zoom in to see the pins again. A cable of two or more wires shows its name as a tag on the canvas. A selected wire has a dashed outline, so it does not look like a blue wire.

**Arrange the blocks.** **View > Arrange blocks** (Ctrl+Shift+A) puts the connectors of the near end on the left, the splices and solder joints in the middle and the connectors of the far end on the right, in the order of the connection overview, so that fewer wires cross. The ends are those of the plan and the overview: the inputs of a solder joint are near, its outputs far, or the end that you chose with **Plan side** in the Inspector. Arrange is one step of **Undo**, and the places are saved in the sidecar `layout`, as when you drag a block. A harness that has no saved places (an import, a file written by hand) opens arranged in the same way; when you drag a block of it, the other blocks keep the places that you see, so the file opens again as you left it. A wire between two connectors that a splice or joint stands between is led round that block, through the free space next to it: a wire drawn over a block would look as if it ended on the pins of that block. A wire never goes round a connector that you dragged into its way; drag the block aside, or use Arrange.

![The Harness tab with W201.yml of the flatsat example after View > Arrange blocks: the screw terminal SAS_OUT of the near end on the left, the solder joint S1 with its pins IN1, IN2, OUT1 and OUT2 in the middle, the D-sub PCDU_J7 of the far end on the right, the return wire led round the joint, and the status bar saying Blocks arranged: near connectors left, splices and joints in the middle, far connectors right](images/arrange-blocks.png)

**Work with the keyboard.** Click the canvas first: the keys act only while it has the focus, never in a field of the Inspector or in the box of a pin name. **Tab** and **Shift+Tab** (**Edit > Next connector**, **Previous connector**) select the next or the previous block in the order of **Arrange blocks**: the connectors of the near end, then the splices and solder joints, then the connectors of the far end, each from top to bottom as they stand now. The block comes into view, and the status bar names it, where it is in the order and on which end (`EX_PWR (2 of 8, near end): …`). After the last block, Tab moves on from the canvas to the next control (Shift+Tab before the first one), so the keyboard is never caught on the canvas; Shift+Tab comes back, and **Esc**, then Tab starts again at the first block. **Enter** puts the cursor in the first field of the Inspector for the selection; **Esc** in a field goes back to the canvas, and what you typed is kept, as with a click on the canvas. The **arrow keys** move the selected connectors, splices and joints by 10, **Shift+arrow** by 50, and the wires follow at once, so a block can be moved off a crossing without a drag that could catch a pin or a wire end. The status bar says how far the run moved (`Moved EX_PWR: 2 right, 5 down (steps of 10)`). One run of presses is one step of **Undo**, saved in the sidecar `layout` like a drag when the keys stop: a moment after the last press, at another key or click, or before anything else changes, saves or closes the harness. With no block selected the arrow keys scroll. In the box of a pin name or signal, **Enter** and **Tab** keep the text and go back to the canvas, **Esc** drops it. A screen reader hears what is selected (`Selected: connector EX_PWR.`) each time the selection changes.

### See the pin face of a connector

When a connector has pin rows (the field **Pin rows**, for example `1:5 / 6:9`; see [Pin rows](META_FORMAT.md#pin-rows)), select it: below **Notes**, the Inspector shows **Face**, a picture of the face of the connector. Select a pin, and the same face is on top of its fields. In the flatsat example, open `W102.yml` and select `PCDU_J3` (a pin connector) or `ADCS_J1` (a socket).

![W102.yml of the flatsat example with the socket ADCS_J1 selected: the Inspector shows Face with View set to Mating face, socket side, the title ADCS_J1 (socket insert), nine pins in two staggered rows mirrored as the socket face, pin 1 red with the mark P for power, pin 3 black with the mark R for return, hollow pins without a wire, and the legend under the picture; above Face the connector fields run from Type, Subtype and Pins (9) to BOM supplier, BOM supplier part number, Colour and Notes](images/pin-face.png)

- **View** names the side that the picture shows: **Mating face, pin side**, **Mating face, socket side** or **Wire side**; choose another side there. The title of the picture names the connector and its insert, for example *ADCS_J1 (socket insert)*.
- The pin rows are written as the mating face of the pin (male) insert, seen from the front: row 1 at the top, each row from left to right. The socket face is that face mirrored left to right. The wire side is the rear of this connector, where you solder or insert the contacts: the mirror of its own mating face. So the wire side of a pin insert is mirrored, and the wire side of a socket insert looks like the pin face. Read the title before you solder.
- The insert comes from the **Subtype** (WireViz has no gender field), without regard to case: `female`, `socket`, `receptacle` or `F` is a socket insert; `male`, `pin`, `plug` or `M` a pin insert (as in MIL-DTL-83513, where a receptacle carries sockets; give a receptacle with pin contacts the subtype `male`). A connector first shows the mating face of its own insert. With any other subtype, or none, the insert is not known: the title says *insert not known: set the subtype*, and **Wire side** cannot be chosen, because it depends on the insert. The Workbench remembers your choice of **View** relative to the insert (own face, mating partner's face or wire side).
- Rows are staggered by half a pitch (a D-type insert): each row is centred on the longest row, and a row that centring would not put half a pitch from the row above moves half a pitch aside. For the rows of a high-density D-sub (`1:5 / 6:10 / 11:15`, `1:9 / 10:18 / 19:26`, `1:15 / 16:30 / 31:44`, `1:21 / 22:42 / 43:62`) it moves to the left, as in MIL-DTL-24308 (arrangement 2): on the pin face, pin 6 half a pitch left of pin 1 and pin 11 under pin 1. Any other such layout, such as a two-row header of 5 and 5, moves to the right: the rows do not say whether such rows are staggered or in line, so check the face against the drawing of the connector. With `(rings)`, the pins are on rings, clockwise from the top on the pin face.
- Each pin shows its pin name. A pin whose net has a role class has the colour of that class, the same as in the connection overview and its PDF: power red, return black (light grey in the dark theme), signal green, shield grey. The class is that of the stated roles of the net (see [The connection overview](#see-the-connection-overview)); a role that the `role_map` only proposes colours nothing, as in the overview. A pin with no class has a colour of its signal name, and no colour stands for two signal names: from the seventh name on, the pins have the neutral fill with a dashed outline, and the legend lists these names in one entry. Point at a pin to see its signal. A wired pin with no role and no signal has the neutral fill. The colours are not engineering values. A pin without a wire is hollow: a thick ring in the colour of its class (grey with no class). Each symbol of the legend is drawn as the pins it names, so *hollow: no wire* is the grey ring and *no role or signal* the neutral disc; a face whose pins without a role all have no wire shows only the ring.
- Beside each pin a small mark repeats its group without colour, for a print in grey or a colour vision deficiency: the letter of its class (`P` power, `R` return, `S` signal, `SH` shield, as on the overview PDF), the number of its signal group (`1`, `2`, … in the order of the face), or `?` for a wired pin with no role and no signal. The legend under the picture names the groups with the same marks.
- Point at a pin to see its pin, signal, role and far ends. Click a pin to select it (the Harness tab marks its dot); Ctrl+click adds a pin of the same connector or takes it out. A pin selected on the canvas is ringed in the picture.
- By keyboard: Tab to the picture, then the arrow keys move a dashed ring from pin to pin (left and right in reading order, up and down to the next row). The status bar says the pin as its tooltip does (a screen reader reads the same). Enter shows the pin's row in the **Pins** table below; when the Inspector shows a pin, Enter selects the pin.
- Pins of the connector that are in no row are named under the picture.
- A connector without pin rows shows *No face rows given* and **Set rows…**. **Set rows…** takes you to the field **Pin rows**. Type the rows of the insert (from its maker drawing; nothing guesses them). The check of the text form names a mistake, and the change is one step of **Undo**.

### See the connection overview

Choose **View > Connection overview** (while it is on, its icon in the menu has a frame). The Harness tab shows the harness as AIT plans and checks it: not every wire, but what goes from where to where.

- One box for each connector, with its connector label (by default `MPN [Harness:Device:Connector]`; see [Give the connector labels your team's form](#give-the-connector-labels-your-teams-form)) and, in a circle, its item number: the row of *used Connectors* on the harness sheet of the plan, not the BOM Id of the PDF for print. A line under the picture and in the legend of the PDF says so.
- Each splice and solder joint is a circle: all its pins are one node, so a joint with 14 inputs and 2 outputs is one circle with its lines.
- The wires between the same two ends of the same **role class** are one line, labelled with the count and the class, for example `7 x power`, and under it, smaller, their signals (`VBUS`; a long list ends with `… (+5)`, and the tooltip lists every wire). The signal of a wire is the pin label of its end on a connector (the from end first).
- The role class comes from the roles in the sidecar (**Role** of the pins): `power` is power; `return`, `ground` and `signal_ground` are return; `shield` is shield; any other role is a signal. A wire takes the class of its whole net, through every joint, so one net keeps one colour from end to end. A net with no role is *no role*.
- The colours follow the bench: power red, return and ground black (light in the dark theme), signal green, shield grey, *no role* indigo (violet in the dark theme) and dashed. Every label names its class, so you do not need to tell the colours apart; the legend of the PDF lists the classes.
- Every line is labelled beside each box it reaches, so a line that arrives at a box always says what it carries. The ports of a box are in the order of the ports at their far ends, and the far boxes in the order of the near boxes they reach, so lines cross only where they must; a line that does not go into a joint keeps clear of its circle.
- The near end of the harness is on the left, the far end on the right (as on the harness sheet of the plan), the joints in the middle. The connectors on the inputs (`IN…`) of a solder joint are near, those on its outputs (`OUT…`) far. When the wiring does not tell the ends, **Check** warns `plan-ends`: set **Plan side** (near or far) of the connectors in the Inspector. See [Near and far ends](META_FORMAT.md#near-and-far-ends).
- Point at a line: its wires and their ends (the first 12, then how many more; the **Wires** tab lists all). Click a line (or its label): its wires are selected, and the **Wires** tab and the canvas show them selected. Click a box: the connector is selected, and the Inspector shows it with its pin face. Ctrl+click adds to the selection.
- By keyboard: Tab to the overview, then Tab, Shift+Tab or the arrow keys walk the boxes and lines in reading order (each box, then the lines that leave it to the right), with a dashed ring around the current one (around a line and its labels). The walk starts at the selected box, or at the line of the selected wires. The ring shows only while you use the keyboard: when the overview opens or after a click, only the selection is marked, and the first key shows the ring on the selected one before the next keys walk on. The status bar names it, for example *power, 1 wire +28V_OBC, OBC_J1 to PCDU_J2 (2 of 7)* in `W101.yml`, and a screen reader reads the same. Enter selects it, as a click does. Tab after the last one goes on to the next field.
- **View > Zoom in**, **Zoom out** and **Fit to window**, and Ctrl+wheel, zoom the overview.
- The overview changes nothing in the harness: **Delete**, **Cut** (`Ctrl+X`) and **Paste** (`Ctrl+V`) there change nothing and say so, and so do **Add connector**, **Add splice**, **Add solder joint**, **Connect by signal names**, **Connect pins**, **Split wire at a splice**, **Group into one cable**, **Group into a bundle** and **Ungroup cable** of the **Insert** menu and the toolbar (hide the overview to use them); **Wire** and **Arrange blocks** show the wire canvas first; **Copy** (`Ctrl+C`) copies the selected connectors, to paste them on the wire canvas. To delete a connector or wires, show the wire canvas. `F1` opens this part of the manual.
- Choose **View > Connection overview** again (or **Insert > Wire**) to show the wire canvas.

The overview is made from the harness each time, so it cannot disagree with it, and the file does not change. In the flatsat example, open `W201.yml`: `2 x power` (`+SA`) runs from the solder joint `S1` to `PCDU_J7`, and `1 x return` (`RTN_SA`) straight from `SAS_OUT`.

![The connection overview of W101.yml of the flatsat example on the Harness tab: the boxes OBC_J1 and TRX_J1 of the near end on the left, each with its label of part number and place (EX-DS09S-BS, W101:OBC:J1) and its item number in a circle, the box PCDU_J2 on the right, and between them lines labelled 1 x power (+28V_OBC, +28V_TRX) in red and 1 x return (RTN_OBC, RTN_TRX) in black, each label beside the box it reaches](images/connection-overview.png)

To hand the overview over, tick **Connection overview (PDF)** in the **Export** window (see [Export](#export)) or, for every harness of the project at once, in **File > Export project…**, or type `export --overview-pdf` (with `--paper A1`, for example, on another sheet from A0 to A4). The PDF has one A3 page per harness, laid out for the room of the page so that it fills its height as well as its width (the pin faces sit beside the boxes or under them, whichever prints larger): the overview, and beside each connector the picture of its pin face with the pin numbers, each pin filled in the colour of its class (hollow without a wire), and its side named (*Mating face, pin side* or *Mating face, socket side*, the connector's own mating face). Beside each wired pin a letter names its class (`P`, `R`, `S`, `SH`, `?` for no role), and a legend line says so. When the subtype names no insert, the face reads *Insert not known* and shows the rows as written. A connector without pin rows reads *Pin face: rows not given*. A legend in columns names the classes. The letters beside the pins print at least 2 mm high on the chosen sheet and touch no other pin: each sits in a free corner of its pin (all letters of a face one size), and where a dense face has no room for a letter of that height, the letter sits just outside the face with a thin line to its pin. The signal names under each line print at least 2 mm high too: on a small sheet (A4) they are drawn larger and the picture gets the room for them. So do the pin numbers of the faces: on A4 each face is drawn larger, as far as the smallest text of the page grows with it (a wide harness on A4 may not print every text at 2 mm; the export says the smallest text, and A3 prints it larger). At its foot the page has the title frame of the PDF for print, in the same layout and type (logo and company, title, harness, part number, revision and the latest Sub-Version of the change register, `SV002` in `W201.yml`, the Git revision of the file, the date, the page and the smallest text), so the overview and the PDF for print of a harness read as one document.

### Review the Pin matrix

Click the tab **Pin matrix**. It is the quick review table of the harness, with the same content as the sheet *Pin matrix* of the harness plan:

- One block for each connector or splice where a wire starts (the A end). The heading row of a block names the far ends.
- One row for each wire at its A end: the pin, the pin label, the wire, the colour and its name, the gauge and the length. The pin and the pin label at the far end are in the two columns of that far connector.
- A pin without a wire reads `not connected`. A pin where wires only end reads `B end:` and the wires; their rows are in the block of their A end. A value that the harness does not hold reads `to fill in`.

The table is read only, and it changes after each edit, **Undo** and **Redo**. Double-click the row of a wire (or select it and push Enter): the Workbench selects the wire on the canvas and shows it.

### Import a harness or part templates of the tool format

The tool format is WireViz YAML with the pin keys `pinlevel` and `pinfunction`, and parts through YAML anchors (`<<: *name`) of a separate templates file, the file that `wireviz --prepend` reads (see [the tool format](CLI.md#the-tool-format)).

**File > Open…** opens such a file at once through the import. Your file stays as it is; the result is a new harness that is not saved.

1. Select **File > Open…** (or **File > Import > Harness from the tool format…**) and select the harness file (`.yaml`).
2. If the harness uses parts of the templates file of your tool, the Workbench looks for that file itself: in the folder of the harness, in a `templates` folder in it, in a `templates` folder next to it, and then the file you chose last time (only for the parts that the files next to the harness do not have, so a file of another project never wins). If it finds the file, it asks nothing, and the message with the notes names the file it used in its first lines. When two templates files next to the harness define a part differently (an old and a new revision side by side), it picks none: a window names the files and the parts, **Choose file…** selects the one to use, and **Cancel** (the default) opens nothing. If it does not find it, one window names the parts that are missing and offers:
   - **Choose file…**: select the templates file, or several files (for example all files of the templates folder). If they still miss a part, the window asks again.
   - **Open without it**: the parts open with only the pins and wires that the harness uses, and no type or part number. Each of them gets a WireViz note on the drawing ("Template … not found"), so nobody takes the drawing for complete. Open the harness again with the templates file to get the full parts.
   - **Cancel**: nothing opens.

   A harness without templates asks for nothing.
   If cables have a length without a unit (`length: 100.0`), the Workbench names them with their lengths and asks which unit they have: **Millimetres (mm)**, **Metres (m)** (the unit WireViz reads) or **Cancel** (the default: nothing opens). Look at the drawing of your tool before you choose: a length in mm taken as m makes the bill of materials and the cut list 1000 times too long. The unit you choose is written into the harness.
3. The harness opens as a new harness that is not saved. It uses the config folder next to the harness file, or none; once you save it, it uses the `config/` folder of the folder you saved it into. The same holds when you use **File > Save as…** to save an open harness into the folder of another project: the Workbench takes the `config/` folder of the new folder (or none), as **File > Open…** would, and the status bar says so. A harness imported with `import-tool` without `--length-unit` has no length for a cable whose length had no unit (`100.0`): the notes of the import name the value, and **Check** reports the cable (`length-missing`) until you type the length with its unit. `pinlevel` and `pinfunction` are now the fields **Level** and **Function** of each pin (in the `.meta.yaml` file next to the harness). One message lists the notes of the import: keys that are moved or not written, placeholder values (such as `NC` or `-`) that are not written, names that changed, pictures. Read them.

   If a `pinlevel` or `pinfunction` list has more or fewer values than the part has pins, which value belongs to which pin is not sure. The Workbench first names each such list with its counts (for example "VRWD6 [J1] has 25 pins, but its pinlevel list has 24 values") and asks. **Leave out** (the default) writes no level or function for them; **Use from pin 1** puts the first value on pin 1, the next on the next pin, and so on. Then check the levels and functions of these parts.
4. Select **File > Save as…** to keep the harness. The save also copies the pictures of the parts next to the `.yml` file. **Undo** removes the import.

If the files cannot be read, a message gives the reason, and nothing changes.

**Save as…** offers the name of the harness file with `.yml`, next to it.

#### Import a new revision from the tool

When you keep editing a harness in your tool, import each new revision over the harness you made from it. The import keeps what you added in HDS: the links the harness builds (`implements`), mates, requirement IDs, connector check records, library links, waivers and the places on the canvas. It takes only the harness itself and the pin **Level** and **Function** from the new file.

1. Select **File > Import > Harness from the tool format…** (or **File > Open…**) and select the new revision of the file.
2. If that harness is open, or its `.yml` (the file **Save as…** offers) is there, a window shows the change list first: how many HDS values are kept, replaced and dropped, and in the box what is dropped (data of a connector, pin or wire that the new file no longer has) and what is replaced (levels and functions that changed). **Show Details…** holds the whole list: the harness changes and each kept value.
3. **Import** (the default) opens the harness with the import as one undo step. Unsaved work in an open harness stays under it. **Cancel** changes nothing.
4. Check the drawing, then **File > Save**. The old files stay as `.bak` files. **Undo** takes the import back.

A check record of a connector that changed stays, and **Check** says that the connector changed since it was checked. The command line does the same (`import-tool`; `--dry-run` shows the list only, `--replace-sidecar` writes a new sidecar).

To import many harness files at once, select them all in the file window of **File > Import > Harness from the tool format…**:

1. Choose the folder to write them into. Each file becomes `<name>.yml` there, with its `.meta.yaml` file and pictures. The open harness does not change.
2. The Workbench finds the templates files of each file. For the files whose templates file it does not find, it asks once: **Choose file…**, **Import without it** or **Cancel**.
3. Pin lists that do not fit the pins, and lengths without a unit, are asked once for all files, before anything is written. For lengths, **Choose per file…** asks the same question for each file, with its name in the title, when the files were written with different units. If a `.yml` of that name is in the folder already, it asks before it replaces it (the old file stays as a `.bak` file); the HDS data of its sidecar is kept, as above, and the summary says how many values were kept and dropped for each file.
4. One window lists each file with its count of notes and the templates files it used, or why it was not imported. A file that fails does not stop the others. **Show Details…** holds the notes of every file. Read them, then open each `.yml` with **File > Open…**.

To put the part templates into your library:

1. Select **File > Import > Part templates into the library…**.
2. Select the templates folder of the tool, then the library folder. The second window starts at the folder of `config/library.json`.
3. Each connector template becomes a library connector, and each cable template a library cable, named as its anchor. A list of another length is asked about first, as for a harness, before anything is written. One message lists the files written and the notes.
4. If an entry of the same name is in the library already, the Workbench asks first. **Replace** writes the entries again; **Cancel** writes nothing.

### Give the harness its drawing data

Click an empty place of the canvas, so that nothing is selected. Below **Harness label**, the Inspector shows the WireViz metadata. WireViz writes these values into its HTML page (**Export**). They go into the `metadata` block of the `.yml` file, so standard WireViz reads them too.

1. Type **Title**, **Part number**, **Company**, **Description** and **Notes**.
2. Select the HTML **Template** of WireViz: `simple` (also when it is empty) or `din-6771`. For `din-6771`, select the **Sheet size**: `A4`, `A3` or `A2`.
3. In **Authors**, type the role (for example `Created` or `Approved`) in the empty last row, then the name and the date. In **Revisions**, type the revision (for example `A`), then the name, the date and the changes.
4. To remove a value, clear its field or cell. To remove a row, clear its first cell.

The Workbench does not fill in a name or a date: you type each value. Each change is one step of **Undo**. To tell the cable maker what changed from one delivery to the next, keep the change register (next part).

### Record what changed

Before you send a new version to the cable maker, write down what changed in the change register of the harness: select **Design > Change register…**.

![The window Change register of W201.yml of the flatsat example: the header Change register of W201 with one sentence on what the register is for and How this works (F1) at its right, the line Harness: W201 with 2 changes, the latest SV002, and the WireViz revision A that the sheet Change_Register prints before the rows, the line A new row gets SV003 (then SV004, …) with the pattern SV{n:03} and where it comes from, the table with the columns Version, Date, By, What changed, Revision and Sheets holding the rows SV001 First issue for the flatsat and SV002 Remote sense line joined to +SA at the solder joint S1, an empty last row to type in, and the buttons Add change, Suggest from Git…, Remove change and Close](images/change-register.png)

1. Click **Add change**. The new row gets the next version (`SV001`, `SV002` …, or your team's pattern `plan.json` `change_version`), today's date, your name from **Edit > Preferences…** (without one, the name of the row before it) and the latest WireViz revision of the harness in *Revision*.
2. Type what changed in *What changed*, in words the cable maker understands. Change the date, the name or the revision in place when they are not right. *Revision* (the WireViz revision the change belongs to) and *Sheets* may stay empty.
3. Or click **Suggest from Git…** when the harness is in Git: choose the tag of the last delivery (the newest tag first), and the window adds a row whose text names what was added, removed and changed since then, with the field names of the Workbench (`changed wire W1:3 (colour), wire W2:2 (strip length B)`). Read it and change it; it is a proposal. When the folder of the harness is not in a Git repository, the window says so and asks nothing. When the text names the same changes as the latest row (you clicked it again with nothing new in between, perhaps with another tag), the window asks before it adds a second row; the default keeps the row that is there and selects it.

The line under the harness line names the version a new row gets, then the pattern and where it comes from: `A new row gets SV004 (then SV005, …). New versions: SV{n:03} (config/plan.json)`. A harness kind with its own `plan.json` in `config/kinds/<kind>/` takes the pattern of that file when it holds a `change_version`, and else the pattern of the base file; the line says which (`config/plan.json; plan.json of config/kinds/Bench/ holds none`). When `change_version` is not a valid pattern, the line gives the default and the reason. A version that you type in another form (`SV-3` where the pattern is `SV{n:03}`) is kept as typed, and the window says that it does not follow the pattern. A version whose number is not above the rows before it (`SV000` or `sv002` after `SV002`) is kept too, so that you can type an old register in order, and the window gives a note that names the next version: the cable maker would read it as the same or an older version.

Type in the empty last row to add a row, paste the rows of an old register from a spreadsheet (Ctrl+V), and clear a version or click **Remove change** to take a row out. A paste never removes a row: a blank version cell pasted over a row keeps the version of that row, and a new row without a version gets the next one. After a paste the window names the rows it wrote (`Pasted 2 rows: SV000, SV003. Ctrl+Z takes them back.`). A block that would replace filled cells of rows there (the rows of an old register pasted at the top instead of into the empty last row) asks first: **Add at the end** (the default) adds the pasted rows after the last row and leaves the rows there as they are; **Replace** writes over them, and the window names the rows pasted over and what was replaced (`Pasted over SV001: "Date", "By" and "What changed" replaced. No row added. Ctrl+Z takes the paste back.`). One cell pasted into a cell replaces it as typing would, and the window names it the same way. Each change is one step of **Undo** (Ctrl+Z in the window too); **File > Save** keeps them in the sidecar (`changes`, see [changes](META_FORMAT.md#changes)). The harness plan prints them on its sheet *Change_Register* and the latest version on its *Cover* (`Sub-Version`) and in the heading of the harness sheet (`VERSION: A, SV002`); the PDF for print shows the latest version and its day in the title frame. A row without a date, name or text reads *to fill in* on the plan. The sheet *Change_Register* prints the WireViz revisions of the harness (**Inspector > Revisions**) before these rows; the line above the table names them, so that you do not add a row that repeats one. *What changed* takes the free width of the window and wraps its words. The window opens no higher than the screen, with its buttons in sight; a long register scrolls in the table.

Add the row before the export that you send. When the harness changed since its latest version was exported and the register has no new row, the export warns (in the Export window, on the command line and on the sheet *Start here* of the plan): `W201 changed since SV003 was exported, but the change register has no new row`. Otherwise the cable maker would get two different harnesses with the same Sub-Version. The export warns too when the latest row does not move forward: a version whose number is not above the highest one of the register and of the version exported (`SV000` or `sv002` after `SV002`; letters count without case), or a version that does not follow the pattern. The command `changes --add` refuses such a version and names the next one. A row whose *Revision* is not a revision of the harness, or whose *Sheets* names a sheet that the plan does not have, is a warning of the export too. When you add the row after the bench filled in the plan, the export writes the plan again with the new row and carries over the written results and the other cells the bench typed (the *Done* ticks and joint locations of *Workmanship*, labels, cover fill-ins; *Plan rewritten for the change register*); it keeps a copy of the old plan and names any typed cell it did not carry. The warning about a missing row stays in the status (`drc --project`) and in `export --check` until you add the row. **File > Project report…** and `drc --project` show the latest version of each harness in the column *Sub-Version*.

To review a change before it goes out (a merge request, a second pair of eyes), compare the harness with the delivery: `harness-design-studio diff delivered-1:./W201.yml W201.yml` (short `hds diff REV:FILE FILE`, see [diff](CLI.md#harness-design-studio-diff)) lists only what changed: connectors, pins, wires, sidecar values and register rows. A Git diff of the files can be long after the first Workbench save of a harness written by hand or imported: that save writes the files in the layout of the Workbench (one list item per line, the sidecar in its own order), and later saves keep it. Each save also keeps the files before as `.bak`; add the line `*.bak` to the `.gitignore` of the project, so that the copies do not go into Git with the harness.

### Connect two connectors by signal names

1. Select two connectors (Ctrl+click on the canvas).
2. Select **Insert > Connect by signal names…**.
3. The list shows the proposed wires: pins with the same signal name, or with the names of the two ends of one line (for example `UART_TX` and `UART_RX`). Pins that a wire joins already are not in the list. Then, for the pins still free, it reads the partner's name: when a connector gives the device it plugs into (`mates_device`, for example `PL`), a pin name of the other connector that starts or ends with that name and `_`, `.` or `-` is compared without it, so `PL_TX` on the OBC side pairs with `TX` on the payload side. The **Match** column says how each row matched (*same name*, *two ends of a line*, *partner name*); check the *partner name* rows before you add them. A partner name says whose line it is, not which way it goes: when `PL_TX` pairs with `TX` as the same line and with `RX` as the far end of the line, both rows come, marked *reads both ways: choose*, and neither is ticked. Tick the one the ICDs mean. The rules read no direction from such a name either. The device names are those of your project: there is no list built in. When your devices write names in two styles (`RS422_TXA` on one, `RX_P` on the other), say so in the reviewed `naming.json` of the config folder (`same_endings`, `prefixes`, `line_ends`; see [naming.json](META_FORMAT.md#namingjson)): the list and the rules then pair them in the same way. A prefix comes off one end or off both ends, so `RS422_TX` and `UART_RX` pair when both `RS422` and `UART` are in `prefixes`; the list proposes the pins that pair with a prefix off at most one end first. When only one device writes its names its own way, give its endings and prefixes under `devices` with the name of that device, so that they do not hold for the other devices.
4. Clear the rows that you do not want. Click **Add wires**. All the wires come in one step of **Undo**.

### Add the connectors of a device

A device is a file of the connector library with the connectors of one unit, for example a board. See [Devices](CLI.md#devices).

1. Select **Insert > Devices…**. The window reads the library folder of `config/library.json`, or click **Choose…** to select the folder. When the project does not use that folder yet, the window asks once: **Use for the project** writes `folder` (relative to the config folder, for example `../library`) into `library.json` of the config folder of the project (`config/` in the project folder when the rules use none), so that the System tab, **New harnesses…** and every harness find its devices; **Only in this window** writes nothing. In **Config and parts**, a `library.folder` that is not there is not written without a question: **Choose…** picks the folder and writes it relative to the config folder.
2. Select a device. The list at its right shows its connectors with the interface and the type. Each connector has a tick box. A connector that `exclude` of `library.json` names starts unticked and has the note *excluded (library.json)*.
3. Select a connector to see its pins: pin, signal, function, direction, level, role, current and description. The list of connectors also shows the box connector (the connector of the device itself).
4. Tick the connectors that you want. Click **Add to harness**. The connectors come in one step of **Undo**, with the names `<DEVICE>_<CONNECTOR>`, for example `OBC_J101`. If a name is taken in the harness, nothing is added and the window gives the reason.

To make a device by hand, click **New device…**. Type the **Device name**. In the first table, type the connectors: the name, the interface, the type and subtype of the harness connector that plugs in, the box connector type and gender (the connector of the device itself), the part number, manufacturer and MPN, the part ID of `config/parts.json`, the ICD document, version and link, the depth (mm), the point a length is measured to (`front` or `rear`), the max mating cycles, the pin rows (such as `1:5 / 6:9`) and the pigtail code of a connector with flying leads (such as `MIL-STD-681`; each harness that adds the device takes it). Select a connector, then type its pins in the second table: the pin, the signal, the function, the direction, the level, the role, the current (A), the description, the contact part, the colour code and notes. The tables scroll to the right; a header shows what its column is for when you point at it. Type in the empty last row to add a row. Clear the first cell of a row to remove it (the window names a removed connector and its pins). Ctrl+Z and Ctrl+Shift+Z undo and redo each change of the tables. You can paste a block from a spreadsheet (Ctrl+V). An empty cell means "not given". Click **Save to library**. A value that the sidecar does not take (a depth that is not a number) is named and nothing is written.

To change a device, select it and click **Edit device…**. The same window opens with all the data of the device. **Save to library** writes it again under its name without a question; under another name it is saved as a copy and the device stays as it is. What the device holds beyond the columns (a picture, notes) is kept. If the device was changed since the window opened it (a port added on the System tab, another window), Save asks first and lists what changed on disk (connector, value, old → new): **Read again** shows the device as it is now, and Ctrl+Z in the window brings back what you typed; **Replace anyway** saves the window and names the `.bak` copy that keeps the other change. After a save, the window names the harnesses of the folder that use the device. When you close the window (Close, Esc) or the Workbench while its tables hold changes that are not saved, it asks first: **Save to library**, **Discard the changes** or **Cancel**. **New device…** keeps what you typed while its window is hidden; closing the Workbench asks about it too. **Remove device…** takes the selected device out of the library. It asks first, names the harnesses of the folder that use it and says that the blocks of the block diagram that use it lose their ports; its files keep a `.bak` copy.

To make a device from connectors that you drew in a harness, select them on the canvas (Ctrl+click adds one) and choose **Insert > Save as device…**, or right-click one of them. The window opens with the selected connectors and all their data: their name in the device (the connector of the device they mate, else their name in the harness), the part, the box side, the ICD and the pins. What belongs to the place in the harness (the mating device, the label, the check record, the requirement IDs) stays in the harness. Check the name and the data, then click **Save to library**. The harness does not change. If the library has a device of that name with other connectors, the question names them: **Update J1 in OBC** (the default) writes the selected connectors into the device and keeps the others; **Replace the whole device** removes them.

To import a device table (a `.csv` or `.ods` file, see [Devices](CLI.md#devices)), type the device name in the field below the lists (empty: the file name), then click **Import table…**. If a row has a problem, the window names the row and writes nothing. If the library has a device of that name, the Workbench asks before it replaces it.

To import a device from KiCad:

1. Export the netlist of the board in KiCad. In the schematic editor, select **File > Export > Netlist**, and use the format **KiCad**. Or type `kicad-cli sch export netlist -o board.net board.kicad_sch`.
2. In **Insert > Devices…**, click **Import table…** and select the `.net` file. The window **Import from KiCad** opens.
3. Check the **Device name**. The default is the title of the board, else the file name (or the name that you typed below the lists).
4. The list shows the connector parts of the netlist: the connector, the interface, the type and the number of pins. A netlist has all the parts of the board, but only some connectors go off the board. Interdeck connectors, debug headers and test connectors do not. Tick the connectors that go off the board.
5. Select a connector to see its pins as the device gets them: the pin, the function (the net name), the direction (from the KiCad pin type) and the description. A netlist has no level: the level shows *to fill in*. Fill it in later.
6. Click **Import**. If the library has a device of that name, the Workbench asks before it replaces it. If the netlist has a problem, the window gives the reason and writes nothing. **Import** is off while no connector is ticked.

The first ticks come from `config/library.json`, not from a guess:

- The connectors that `exclude` names start unticked, with the note *excluded (library.json)*.
- The key `kicad` sets the rest (all optional): `references` (the reference patterns of the connector parts; default `J*`, `P*`, `X*`), `exclude_footprints` (footprint patterns that start unticked, note *footprint excluded (library.json)*), `select_field` (a symbol field; when set, only the parts with that field set start ticked; for example, with `Offboard` the others have the note *no Offboard field*), `interface_field` (the symbol field of the interface), `type_field` (`Value`, `Footprint` or a symbol field; default `Value`) and `pn_field` (the symbol field of the part number).

You can tick or untick each connector before you click **Import**.

### Choose a part

When the config folder holds a reviewed `parts.json` (see [Give the config folder](#give-the-config-folder)), **Add connector** and **Insert > Connect pins…** have a field **Part**, and the field **Part** of the Inspector lists the parts. The text below the field tells what the part is: the description, the maker, the approval and the ratings, as `parts.json` gives them. A part that is not in the list can still be typed in the Inspector. Without a reviewed `parts.json`, there is no list: the Workbench does not offer parts that nobody reviewed.

Pick the part from the list instead of typing its number: a typed number with one wrong character orders the wrong part.

- **Add connector** lists the connector parts. The part that you pick goes into the sidecar (`part_id`) and into the WireViz part fields of the connector: **P/N** the part ID, **MPN** the part number and **Manufacturer** the maker of the part, each only when `parts.json` gives it. So the WireViz BOM lists the part.
- **Connect pins…** lists the wire and cable parts. Each new wire gets the part in the sidecar (`part_id`). A cable that the new wires make gets the WireViz part fields of the part, as above. A cable that exists keeps its own.

#### Start with the team's materials list

Many teams keep a list of the materials to use: default parts such as "Micro-D 9 socket" or "Wire AWG24 red", often without a part number yet. Import it, and pick from it while you draw:

1. In the list, mark the default parts in a column **Generic** (also **Default** or **Placeholder**) with `yes`.
2. Select **Design > Config and parts…** and click **Import parts…**. Choose the list: `.ods`, `.xlsx`, `.csv`, `.tsv` or `.json`. Of a workbook, the first visible sheet is read.
3. The window says which columns it read (for example *Item -> id, Default -> generic*) and which it left out. A column that was left out has a heading that the import does not know: rename the heading in the list and import again.
4. The part lists show the generic parts first, marked *(generic)*. The text below the field says *Generic part*.

A part without the mark is not generic. If your list marks nothing and a missing part number means "generic", set the key `parts.generic_without_part_number` to `true` in the Config window (or `config --set parts.generic_without_part_number true`). The Workbench never decides that by itself.

The flatsat example has such a list: `inputs/materials-list.ods`, with the generic parts `FS-GEN-*`.

#### Replace generic parts

Once the buy has chosen the actual parts, replace each generic part in all harnesses of the project in one go:

1. Select **Design > Parts of the project…**. The table lists the part numbers that the harnesses of the project folder use, added up from their WireViz bills of materials: **Part number**, **Kind**, **Description**, **Count**, **Where** (the harnesses) and **Generic**. The generic parts come first. The open harness counts as it is in the Workbench, unsaved changes too.
2. Choose the row of the generic part.
3. In **Actual part**, pick the part from the parts list of the project (the list offers the parts of the kind of the row, never a generic one), or type a manufacturer part number. A picked part writes its part ID (**P/N**), its **MPN**, its **Manufacturer** and the sidecar `part_id`; a typed number writes the **MPN** and removes the part ID that named the old part. When the row is a part number (an **MPN**), a **P/N** and a sidecar `part_id` whose record in the parts list has that number named the old part too: they are removed as well (a picked part writes its own), and the list of changes names them (*cable W1: pn FS-W075, FS-W075 -> (removed)*), so that the BOM and the Production sheet never name two parts for one wire. **Manufacturer** is written when you fill it in.
4. Click **Replace…**. The window lists the changes per harness, item by item (*connector J1: pn FS-GEN-MD09-F -> FS-MD09-F*), and writes nothing before you click **Replace**.
5. Each harness file is written once, with the file before in `.bak`. The open harness changes in the Workbench in one undo step: Ctrl+Z there takes it back. It is saved when it was saved before; with unsaved changes it stays unsaved. A file that cannot be written is not touched, and the window names it.

An actual part typed for a chosen row and not replaced yet is not dropped: **Close**, `Esc` and closing the Workbench first ask whether to replace it (the list of changes comes first) or discard it.

Swapping 40 generic connectors by hand in 12 files misses some, and a typed part number with one wrong character orders the wrong part. The list of changes first, the pick from the team's list and one undo step per harness make the swap safe.

The rule `part-generic` (a warning) names each generic part that a harness still uses. It does not block a release, unless your team lists it in `plan.json` `release_blockers` (Config window: the key `plan.release_blockers`, the value `["part-generic"]`). On the command line, `parts replace OLD NEW --project DIR --dry-run` lists the same changes, and without `--dry-run` writes them; `wires --project DIR --parts parts.ods` writes the parts list (see [CLI.md](CLI.md#the-parts-list-of-a-project)). The project report has it as the sheet **Parts**.

#### Find where a part is used

When a batch of a connector fails incoming inspection, or a part is no longer made, find every item that holds it before anything is built: choose **Edit > Go to…** (`Ctrl+P`) and type its part number (`EX-DS09S-BS`, or `EX-DS09*` for the series). Each row names the harness with its kind and the item (`W101 (Flatsat) OBC_J1 (connector)`); Enter opens the harness with the item selected. The part numbers of the WireViz BOM of each harness count (the MPN, the part ID and the supplier number) and the part IDs of the sidecars, so a part typed in as a bare MPN is found as surely as one picked from the list. Go to also finds a part by a word of its description (`heat-shrink`). A part that holds no item gives no row. A row is one item, with no count of pieces: the sheet *Parts* of the project report has the quantities. On the command line, `parts used EX-DS09S-BS --project harnesses` writes the same rows (see [List the items that use a part](#list-the-items-that-use-a-part)). Replace it with **Design > Parts of the project…** as above.

### Read-only files

If the Workbench cannot write a file (a read-only file or folder), it opens the file read-only. The title shows *(read-only)*, and the status bar says so. **File > Save** then asks for a new name, as **Save as…** does. The Workbench writes no lock file and no autosave copy next to a read-only file; the copy of your unsaved work goes into the folder `unsaved` of the settings folder instead, and the start card offers it after a crash. It never replaces a write-protected file: a save or a rename that would change one stops before it writes anything and names the file, so you can make it writable (its file properties, or `chmod u+w`) or choose another file. A sidecar (`.meta.yaml`) whose data did not change is not written again, so its comments, layout and date stay.

### Check the rules

1. Click **Check** (Ctrl+R). The dialog **Check ECSS rules** opens.
2. The line at the top names the config folder that the rules use and the harness kind, for example *Config: demo/config (kind FM)*, or *no config folder next to the harness*. See [Which config folder the Workbench uses](#which-config-folder-the-workbench-uses).
3. The summary line gives the number of errors, warnings, waived findings and rules that are not checked. When the config sets a team limit for the printed text (`plan.json` `pdf_min_text_mm`), Graphviz first draws the harness for the rule `pdf-text-size`. While it draws, the line says *Checking… Graphviz draws the harness for the rule on the printed text size.*, and the Workbench can still be used. The list comes when the drawing is done.
4. The release line says *Release check: no blocker.*, or *Release check: not ready (...)* with the blockers by kind: open errors, parts not approved, open wire ends, stale connector checks, and placeholder or missing config files. Point at the line to see each blocker. The command `harness-design-studio drc demo.yml --release` gives the same check. See [The release check](CLI.md#the-release-check).
5. The list has the groups **Findings**, **Waived** and **Not checked**. When there are some, it also has **Waivers that no longer apply**, **Config files that block a release** and **Notes on the method** (how a rule judged, for example that `voltage-drop` adds no drop over the return wire; nothing to fill in or waive).
6. In **Findings** the errors come first, then the design rules, then the review of the plan data (part numbers, generic parts, levels, colours, lengths). More than 5 warnings of one rule and one part or connector are one closed row, for example *warning: length-missing* with *115 findings of Cable length: W1, W2, W3 and 112 more*. Open the row to see each finding and to waive one; **Show** on the row selects all of them on the canvas. A row that you opened stays open when the list checks again.

For the harness of the pasted wire list, the findings are warnings. One of them is `pair-untwisted` on `W1:1+W1:2`: the wires carry `TX+` and `TX-`, but they are not twisted together. The others ask for values that you did not give yet: the part numbers (`part-number-missing`) and the levels of the pins (`level-missing`). The harness has no config folder yet, so the release line says *not ready (missing config: 1)*, and the group **Config files that block a release** names it (`config-missing`). This is correct: see [Give the config folder](#give-the-config-folder).

When you change the harness while the dialog is open, the findings are old. The list is then grey and cannot be selected, **Show** and **Waive…** are off, and the dialog says *The harness changed. Click "Check again".*

Many rules show as **Not checked**. They need values that you did not give yet (for example a current or a config file). This is correct: Harness Design Studio does not invent values. Each line gives the reason.

The rules are in [ECSS rules](ECSS_RULES.md).

### Correct or waive a warning

You can correct the design:

1. Select the wires `W1:1` and `W1:2` (Ctrl+click).
2. In the Inspector, type `TP1` in **Twisted group**.
3. Click **Check again**.

Or you can accept the warning with a written reason (a waiver):

1. In the check dialog, select the warning.
2. Click **Waive…**.
3. Type the reason, for example `Short bench lead. Noise is not a concern (EXAMPLE).`
4. Check **Waived by**: who accepts the warning. The field starts with your name from **Edit > Preferences…**, or your login name when you gave none.
5. Click **Waive**.

The warning moves to the group **Waived**, with its reason, for example *Reason: Short bench lead. … (waived by A. Person on 2026-12-11)*. The waiver goes into the sidecar with the text of the finding, the name and the date (see [waivers](META_FORMAT.md#waivers)). Save the harness again.

You cannot waive an error. The button **Waive…** is available for warnings only. A waiver needs a reason and a name. A typed reason is not lost: **Esc**, **Cancel**, **Waive…** on another finding and closing the Workbench first ask whether to waive with it or discard it. A waiver is in the open harness until you save it: `Ctrl+S` in the Check window saves the harness as it does in the main window (`Ctrl+P` and `Ctrl+F` work there too), and the message after **Waive** says *Not saved yet*.

When the text of a waived finding changes later (for example because a wire moved to another pin), the waiver no longer covers it: the warning is open again. The group **Waivers that no longer apply** lists such waivers, and waivers that name an error or match no finding. Read them, then waive the new finding, or select the old waiver and click **Remove waiver**: it is taken out of the sidecar and the finding is open again (**Edit > Undo** brings it back). **Remove waiver** also takes back a waiver in the group **Waived**.

To find the item of a finding, select the finding and click **Show**. The Workbench selects the connector, pin, wire or cable on the canvas. **Show** is not available for a finding whose target is not on the canvas, for example two roles.

### Check against the ICD

Compare the harness with the ICD (interface control document) that it was drawn from: a from/to pin list or the netlist of the interconnect schematic.

1. Select **Design > Check against ICD…**.
2. Select the ICD file: a wire list in `.csv`, `.tsv`, `.xlsx` or `.ods` (the columns of the wire list that you paste in [Add the wires](#add-the-wires)), or a KiCad netlist (`.net`). The file dialog starts in the folder of the harness.
3. The window **Check against ICD** opens. The summary says *The harness matches the ICD: 4 connections, no difference.*, or gives the number of differences by kind.

Each row of the list is one difference: its kind, the rows of the ICD, the wires of the harness and the text. The kinds are `missing`, `extra`, `crossed` (two pins swapped), `miswired` (a pin wired to the wrong pin), `duplicated` (more wires than the ICD lists) and `signal` (a signal name that differs). They are the kinds of [harness-design-studio verify](CLI.md#harness-design-studio-verify), and the check is the same.

- Select a difference to read its whole text below the list. Click **Show** to select its wires on the canvas. A connection that the harness does not have names no wire, so **Show** is off.
- Click **Copy** to put the report on the clipboard, as `harness-design-studio verify --against` prints it.
- The window checks the harness as you see it, also before you save. When you change the harness, the list is grey: click **Check again**. Click **Choose ICD…** to check against another file.
- With a reviewed `naming.json` in the config folder, the signal names of the ICD are renamed with its `signal_map` first. The window lists each rename.

The Workbench reads the ICD for this check only. It stores nothing, remembers no file, and does not change the harness.

### Give the config folder

The rules need team values: derating factors, ampacity tables, the shield concept, the parts list. These values go into a config folder.

1. Select **Design > Config and parts…**.
2. Choose a folder. When the rules use no config folder yet, the window proposes the folder `config` in the project folder (for example `demo/config`) and says so; it is made with the first value you write. Keep it there, next to the harness files, so that **Open** finds it the next time. When you choose the project folder itself (or another folder with harness files in it), the window asks first, because the Workbench would not find those values again at the next open: **Use demo/config** takes the proposed folder, **Write here anyway** writes there.
3. Choose a profile in the list and click **Write profile** to write its opt-in values as placeholders: `ecss-q-st-30-11c` (derating and segregation values of ECSS-Q-ST-30-11C), `mil-dtl-83513` (the contact rating of Micro-D connectors, 3 A from a maker's catalogue, as a family in `parts.json`) or `nasa-std-8739.4a` (the workmanship references of NASA-STD-8739.4A in `workmanship.json`, see [Give the bench its workmanship references](#give-the-bench-its-workmanship-references)). When the rules used no config folder, they use the folder just written at once. For a folder that you filled in before, click **Use folder**.
4. Click **Import parts…** to merge a parts list (CSV, TSV, JSON, XLSX or ODS) into `parts.json`. The window names the columns that it read and those that it left out. See [Start with the team's materials list](#start-with-the-teams-materials-list). To add, change or remove one part without a list from another program, click **Parts list…**: choose a row to change the part, or **New part**; type its part ID, category, part number, manufacturer, approval as your approved parts list states it, ratings, masses, plan number, the marks **Unverified** and **Generic** and the **Source** of the values, then click **Save part…** or **Remove part…**. Each asks first and names the file; an empty field is left out, and nothing is filled in for you. A new `parts.json` made here is a placeholder until a person reviews it (key `parts.placeholder`, value `false`).
5. After **Write profile**, the window names each connector of the project with a pigtail code or a Micro-D type whose MPN no family matches (another maker's micro-D): its contact current is not checked. Click **Add MPNs to families…** to add their MPNs to a family. A small table lists each MPN with its connectors and why they look like a family member; choose the family of each MPN, or leave it out. Every row starts at *(leave out)*, so **Add** at once adds nothing; nothing is added before you click **Add**, and no rating is typed for you. See [Contact ratings by connector family](META_FORMAT.md#contact-ratings-by-connector-family).
6. To change one value, choose the key in **Key** (for example `derating.contact_current_factor`), type the value in **Value** and click **Set**. Click **Unset** to remove the key. A value that the rules cannot use is refused, and the window says why: a slip in a list or mapping is named with its line and column (*JSON: Expecting ',' delimiter, line 1, column 17*), and a rating of a family that no tool reads with the nearest name (*Did you mean contact_current_a?*). A value typed and not set yet is not dropped: choosing another key, **Close**, `Esc` and closing the Workbench first ask whether to set it or discard it. The question names the value you typed; **Set** writes it, and **Cancel** keeps it in **Value** with the window open.
7. A list or a mapping (the signal colours, the segregation pairs, the bundle derating table, the signal map, the release blockers, ...) need not be typed as one line: click **Edit…** next to **Value**. The value shows as rows (one entry, a pair, or a name and its value per row; the colours of a pattern separated by commas), with **Add row** and **Remove row**; a value of another form (the notes with headings, the families) shows as JSON on several lines. **Set…** sets it with the same checks and question as **Set**. For a key that takes `true` or `false`, **Value** offers both as you type.
8. Type where a value comes from in **Source** (for example `ECSS-Q-ST-30-11C Table 6-10`) before you click **Set**: it goes into `_sources` of the file, next to the value. The keys of `parts.json` (`parts.families`, `parts.generic_without_part_number`) have a source too, and so has each workmanship process: **Key** lists `workmanship.references.<process>` for each pin termination of the project (`IDC`, `ferrule` of your `types.json`), each fixed process, `forming` and each process the file already has. The keys of `library.json` (the library folder, the connectors that **Devices…** leaves out, the KiCad settings) are in **Key** too.

To give one harness kind its own values (for example `plan.label_format` of the bench cables), choose the kind in **For harness kind**: the values then go into `config/kinds/<KIND>/` and change only those keys for the harnesses of that kind, while every other key keeps the value of the file of the same name in the config folder; the list marks a kind that has its own files already. **All harnesses** is the config folder itself. The list holds the kinds of the project, so make a new kind in **Design > Types of the project…** first: a folder in `kinds` of another name stops the config of every harness from loading, so the window (and `config --set`) refuses it and names the kind when only the case differs (`kinds/flatsat` for `Flatsat`). The folder `kinds` itself and a folder inside a kind folder are refused too. A kind folder typed in the folder field becomes its config folder with the kind chosen, and **Use folder** never makes a kind folder the config of every harness. To say that a base value does not hold for a kind, set the key to `null` for that kind (**Value** `null`); **Unset** takes the `null` out, and the base value holds again. **Unset** of the last value of a kind file removes the file (and the kind folder when it is empty).

The config files are shared by every harness that uses the folder. So **Set**, **Unset**, **Write profile**, **Import parts…** and **Parts list…** ask before they write. The question names the file and the old and the new value, and says when a change marks a file as reviewed. A folder that does not exist is made only after you click **Create folder**. While the rules use a config folder, only **Use folder** changes it; when they use none, the first folder you write into is used at once (**Design > Types of the project…** does the same for the `config` folder it makes). When you write into another folder, the window says which folder the rules still use. An open Config window (and an open **Types of the project** window) follows **Open**, **New** and **Save as…** into another project, and it takes only the project's own `config` folder (or the project folder) as the config of the open harness without **Use folder**.

A file with `"placeholder": true` is not reviewed yet. The rules do not use it. Review the values, then set `placeholder` to `false` (for example the key `derating.placeholder` with the value `false`). **Set** for a harness kind writes only the file of that key into the kind folder. A file of a kind folder that is still a placeholder is not used either: the harnesses of the kind use the base file until a person reviews it.

Since 6.48.0 a project with kind files can show more release blockers and more checked rules than before, because the base values now hold for each kind where its kind file does not set them (before, a kind file replaced its base file as a whole). The **Check** window and `harness-design-studio drc --release` show them; the line *Config files* of the rule report names each kind file over its base file.

#### Which config folder the Workbench uses

- **File > Open…** uses the folder `config` next to the harness file when it exists. Else the harness has no config folder. The Workbench never keeps the config folder of the harness that was open before. The status bar names the folder after the open.
- **File > New…** starts with no config folder.
- **File > Save as…** into another folder uses the folder `config` there, but only when no config folder is set. A folder that you chose stays.
- The first save of a new or imported harness uses the folder `config` next to the new file, or none, as a later **File > Open…** of that file does; the status bar says so when that changes the config folder.
- **File > Open example…** uses the config folder of the copied example.
- The files of the harness kind (`config/kinds/<KIND>/`) change the keys that they hold over the base files, as on the command line. When you change the harness kind, the Workbench reads the files of the new kind.
- The **Check** and **Export** windows show the folder and the kind in one line at the top. **Design > Config and parts…** shows the folder in use each time it opens.

### Export

1. Click **Export** (Ctrl+E).
2. Check the export folder. It starts in the folder of the last export of the open harness (the folder of the harness, or a subfolder such as `out` that holds its provenance file), the folder that `export --project`, `drc --project` and the trace matrix read. A folder that you chose for another harness is replaced. When you choose another folder, the window names the folder of the last export and the written test results of its plan, so that one harness does not get two sets of outputs.
3. To send the drawing to the cable maker, tick **PDF for print** and choose the paper (A3 unless you choose another size from A0 to A4). The tick is off at first, and the window remembers it.
4. To get the connection overview as a PDF too, tick **Connection overview (PDF)** (off by default) and choose its paper beside it (A3 until you choose another one; the window remembers it, as `--paper` with `export --overview-pdf`). The export then writes `<stem>.overview.pdf`, and the harness sheet of the plan names it in H7. When the plan holds written test results and the harness did not change, the export keeps that plan as people filled it in, so it does not name the overview; the result then says *The kept plan W201.ods does not name the connection overview W201.overview.pdf*: hand the overview to the bench with the plan.
5. To print the labels on a label printer, tick **Label list (.csv)** (off at first; the window remembers it, as `export --labels`). The export then writes `<stem>.labels.csv`: one row per label of the *Labels* sheet of the plan with exactly its text, for the software of the label printer to import (see [The label list](CLI.md#the-label-list)), so that nobody types the labels again. The result names the list and how many labels it holds (*Label list: W201.labels.csv, 13 labels to print.*), and the labels that are not filled in, which the list leaves out. An export without the tick names a label list of an earlier export in the folder: delete it before anyone prints from it.
6. Click **Export**.

With **PDF for print**, the export also writes `<stem>.pdf`: the WireViz drawing on page 1 and the BOM rows under it or on the pages after it, on the chosen paper (portrait for a drawing taller than wide) with a title frame on every page (title, part number, revision, the latest version of the change register, the own fields of the kind, the Git revision, page *n of m* and the height of the drawing's text). A drawing that would shrink below its natural size (or below your team's `pdf_min_text_mm`) is split over several sheets at 100 %, with blue ticks and a light band in the margin where the sheets overlap (never a line across the drawing; the note above each part says *Put each edge on the blue ticks of its neighbour*); those sheets have a lower title frame, so that more of each sheet holds the drawing. A drawing on one sheet shrinks a little to keep the BOM and the table of spliced pigtail leads on page 1, never below 3 mm of text or your team's `pdf_min_text_mm`; the leads follow the BOM on the same page when they fit. The window names its pages, how far the drawing was shrunk and the height of its text: print it at 100 % (actual size), and look at these before you send it. The PDFs of Harness Design Studio (the PDF for print, the connection overview and the picture of the block diagram) embed the font Inter, so they print the same on every computer, and letters and signs such as `Ω`, `µ`, `±` and `Č` print as they are. A character that Inter does not hold (a Chinese character, for example) prints as `?`, and the export names it. See [The PDF for print](CLI.md#the-pdf-for-print).

![Page 1 of the PDF for print of W201.yml of the flatsat example: the WireViz drawing of SAS_OUT, the wire bundles W1 and W2, the solder joint S1 and PCDU_J7 shrunk to 57 % so that the drawing and the BOM fit one A3 landscape sheet, the BOM rows under it, and the title frame at the bottom with the made-up example logo, the title, harness, label, part number, revision A, the sub-version SV002 of the change register, the kind Bench, the own fields serial number and mass measured, the Git revision, page 1 of 1 and Print: A3 landscape, print at 100 % (actual size), the drawing scale and the drawing text 2.9 mm, and right above the title frame the line Made with Harness Design Studio: no warranty, not certified for any use](images/harness-pdf.png)

The Workbench saves the harness first (with the questions of **Save**; if you do not save, nothing is exported) and exports its file, as `hds export FILE -o FOLDER` does: the rules read the project of the harness (its block diagram, its config folder), so the rule report holds what **Check** showed, whatever folder you choose. It writes the diagram (SVG, PNG, HTML), the BOM (TSV), the harness plan (`.ods`), the rule report (`.drc.txt`, `.drc.json`) and the provenance file (`.provenance.json`) into the folder. While it works, the button shows *Exporting…* and the window shows each step. If a step fails, the window shows it, and the Workbench makes the other files, but it writes no provenance file: the outputs are not called current (the harness reads *not exported*) until an export finishes without a failed step. Only one export writes into a folder at a time: while another window or command exports into it (it holds the file `.hds-export.lock` there), the export writes nothing and says *Export stopped: Another export writes into … now*; export again when the other one has ended. When Graphviz `dot` does not finish the picture in time, the export tries it once more by itself; when that stops too, the window names the harness, the button says **Try again**, and the outputs are not called current until an export finishes (see [Graphviz dot did not finish](#graphviz-dot-did-not-finish)). At the end, the window gives the count, for example *Exported 7 outputs and the provenance file to …*, and the line *Design rules: no open error.* or the count of open errors. It names the revision that the drawing shows with the latest version of the change register, as the title frame of the PDF prints it (*On the drawing: Revision A (2026-12-15), Sub-Version SV002, P/N W201.*), and each PDF it wrote with its paper and pages (*Connection overview: W201.overview.pdf, A4, 1 page.*). In a low window the result scrolls.

Before it writes anything, the Workbench asks when:

- the design rules find open errors (*Export with open errors?*). The outputs could reach manufacturing with these errors. Click **Check** to see them first.
- outputs in the folder were changed after the last export, for example a harness plan that people filled in (*Replace changed outputs?*). The export replaces them. A harness plan that holds written results or was changed after the export is kept first as `<stem>.results-<date>.ods`; save a copy of any other changed output first if you need it. For a plan with written results, the question says why its results are not carried into the new plan (*Its results are not carried over: config/derating.json changed after the export that wrote this plan.*): the harness changed, a config or library file changed, the tests differ, or a typed cell cannot be matched.
- a harness that has no file yet (File > New, never saved) is written into the folder as `harness.yml`, and the folder holds a different harness file of that name (*Replace the harness file?*).

After an update of Harness Design Studio, a plan that the bench filled in is not lost and not asked about: when the harness, its sidecar, every config and library file and the tests are the same as at the export that wrote the plan, the export writes the plan again as this version writes it and carries each *Result* and *Checked by* to the same test, with the other cells the bench typed and a new change register row. The result says so (*Plan rewritten by Harness Design Studio 6.47.0: W201.ods carries over its 3 written test result(s); Harness Design Studio 6.43.1 wrote it, and the harness and its tests are the same.*), and the old plan is still kept as `<stem>.results-<date>.ods`. A cell it cannot carry is named, with the kept copy that holds it. When anything else changed, the results are not carried and the export asks as above.

When the tests of a filled-in plan changed (a wire, a pin or a signal), the question gives their counts (`1 new, 3 changed, 1 gone, 2 unchanged tests`). **File > Retest list…** says which tests to repeat, before or after the export: it compares the harness in the editor with the plan of the last export (or, once the export replaced it, with the copy `<stem>.results-<date>.ods` that it kept; **Choose…** takes another plan), lists the new, changed, gone and unchanged tests, and **Write retest list** writes `<stem>.retest-<date>.ods` next to the plan: the tests to repeat with *Result* and *Checked by* empty, then the unchanged and gone tests with the results written before. Nothing is carried over: whether the rework disturbed the unchanged tests is for the team to decide. The command line does the same with `plan FILE --retest` (see [CLI](CLI.md#the-tests-to-repeat-after-a-change)).

![File > Retest list… of the flatsat W201.yml after its return wire moved from PCDU_J7 pin 3 to pin 4: the filled-in plan W201.ods with Choose…, the line Against W201.ods: 2 new, 1 changed, 2 gone, 3 unchanged tests, the list of each new, changed and gone test with its row, net, ends and the result written before (a long line wraps under its text), the two notes, and the buttons Write retest list and Close](images/retest-list.png)

A test whose only change is its signal name (after **Edit > Rename signal…**) is listed as *renamed*: the same pins, measured against the same value, so it is not a test to repeat and the retest list puts it under the unchanged ones. For every harness of the project at once, **File > Project report…** has the sheet *Retest*, and the command line `plan --retest --project DIR` (see [List the tests to repeat in the project](#list-the-tests-to-repeat-in-the-project)).

When the folder holds a provenance file, the **Export** window tells you if the outputs are current. It compares them with the files that the export would read: the saved harness file, or the harness of the editor when it has unsaved changes. If you change the harness after the export, the window shows that the outputs are out of date. Then export again.

The **Preview** tab shows the WireViz diagram. It needs Graphviz. While WireViz draws, the tab says *Drawing the diagram…*, and over an old diagram a line says that it is out of date. A switch to the tab shows the last diagram at once; it is drawn again only when the harness changed since. A very large diagram can show an empty view for a moment before it appears. Zoom with Ctrl+wheel or the zoom entries of the **View** menu, and drag to move the diagram. What WireViz warns about while it draws (an unknown colour, an ignored unit) is shown under the diagram. The rule `wireviz-warning` of the rule report lists the same warnings. When Graphviz `dot` does not finish the picture in time, it is stopped and tried once more; when that stops too, the tab says *Picture not drawn: Graphviz dot did not finish in 30 s and was stopped, also on a second try.*; the next change draws it again (see [Graphviz dot did not finish](#graphviz-dot-did-not-finish)).

### Repeat the tests after a rework

After a rework of a harness whose plan the bench filled in, give the bench the list of the tests to repeat:

1. Make the change in the harness and save it. For a wire end that moved to another pin, type the new end in **From** or **To** on the **Wires** tab (for example `PCDU_J8:2`) and push Enter. When the old pin keeps a signal name or pin data (role, level, termination and so on) and nothing else is on it (no other wire, no shield, no mate and no loop), and the new pin has none, the Workbench asks *Move the pin data too?*: **Move to PCDU_J8:2** takes them to the new pin, **Keep on PCDU_J8:3** (Esc) leaves them where they are. When another wire already ends on the new pin, the question says so: that wire is then read with the moved signal too. Move is the default (Enter), but Keep is the default when the connector came from the library and the library entry gives the old pin its data, because the mating box still has that signal on its old pin; PCDU_J8 is such a connector, so here Enter keeps. The move is one more step of **Undo**.
2. Select **File > Retest list…**. It compares the harness with the plan of its last export (or with the copy `<stem>.results-<date>.ods` that an export kept; **Choose…** takes another plan), and the window counts the tests: `Against W203.ods: 1 new, 2 changed, 1 gone, 1 unchanged tests.` The new and the changed tests are the ones to repeat.
3. Click **Write retest list**. It writes `<stem>.retest-<date>.ods` next to the plan: the tests to repeat with *Result* and *Checked by* empty, then the unchanged and gone tests with the results written before. Give it to the bench.

For every harness of the project at once, write the project report and read its sheet *Retest* (see [Write the project report](#write-the-project-report)). What the list holds is in [Export](#export).

### Fill in the values still to fill in

The tool never makes up a value: a value that a harness does not hold reads `to fill in` on its plan.

To find these values in the whole project and fill them in:

1. Click **Block diagram…** and choose the project folder. The head of the **System** tab counts the values to fill in of all harnesses of the folder (`10 values to fill in (3 on the printed plan)`: the values that only the printed plan can take are counted apart); while it counts, it says `values to fill in: counting (40 of 150)`. When the head is short of room, point at it: its tooltip holds the count.
2. To see which values they are, type `harness-design-studio drc --project . --to-fill-in` in the project folder (see [List what is still to fill in](#list-what-is-still-to-fill-in)), or write the project report and open its sheet *To fill in* (see [Write the project report](#write-the-project-report)). Each line names the harness, the sheet and column of its plan, the items and where the value is filled in, for example `Pinout: Level, 1 (PCDU_J8.2); waits: Pinout of the plan. Fill in at: Inspector of the connector: Pin data, Level`.
3. Open the harness (**Edit > Go to…**, `Ctrl+P`), select the item (a pin: click it on the canvas, or find it with **Edit > Find…**) and type the value in the Inspector, for example the **Signal** `RTN_BAT` and the **Level** `0V` of the pin. A value whose line says *Fill in at: by hand on the printed plan*, such as the *Location* of a splice on the sheet *Workmanship*, has no field in the Workbench: write it on the printed plan.
4. Save the harness (`Ctrl+S`). The head counts again (`8 values to fill in`), and the command and the report give the same number.

### Work by keyboard and with a screen reader

Every task of the Workbench can be done without a mouse, and the keyboard focus is always shown: a blue frame round the canvas, the overview, the table or the tab that has it, and a frame round the current cell of a table.

- **Menus.** `Alt` and the underlined letter opens a menu: **File** `Alt+F`, **Edit** `Alt+E`, **Insert** `Alt+I`, **View** `Alt+V`, **Design** `Alt+D`, **Diagram** `Alt+G` and **Help** `Alt+H`. In an open menu, type the first letters of an entry to go to it (`Ex` for **Export…**), then press Enter; the entry does not run before Enter, and a submenu opens with the Right arrow. The underlined letter of an entry with a submenu, followed by a letter of that submenu, opens it and goes on into it: `Alt+G`, `T`, `D` goes to **data** under **Type of a new link** (`Hi` still goes to **Highlight**). The same letter again goes to the next entry that starts with it, and a whole name goes to the entry of that name (`wire` to **Wire**, also when **Wires** comes first). When no entry starts with the letters you typed, or only a greyed one (**Undo** with nothing to undo), no entry is selected, a tip beside the menu says so, and Enter runs nothing; after a short pause you can type again. The letters you type in an open menu go to the menu only, never to the canvas behind it (`B` does not add a block, `W` does not start wire mode). **Help > Find command…** (`Ctrl+Shift+P`) finds any command by a part of its name.
- **Tabs.** `Ctrl+1` to `Ctrl+5` (**View > System**, **Harness**, **Wires**, **Pin matrix**, **Preview**) show a tab and put the focus into it, so the next key acts there.
- **Forms and tables.** Tab and Shift+Tab go from field to field in the order of the rows, also in the Inspector and the **Properties**. In a table of a form (the pin table and the accessories of the Inspector, the tables of a window), Tab leaves the table: the arrow keys move between its cells, and typing or `F2` edits a cell; Tab or Enter in the cell sets the value and stays on that cell. The editing sheets keep Tab between their cells, as a spreadsheet does: the **Wires** tab, the **Pin matrix** and the **Pin table** window; there Tab sets the value and edits the next cell. A screen reader names each cell editor by its column and row (`Function of Pin 1`). `Ctrl+Tab` and `Ctrl+Shift+Tab` leave them.
- **Buttons and windows.** Enter presses the button that has the focus, as Space does: Tab to **Export**, then Enter. Enter in a field presses no button, so nothing is written by a stray Enter. A window that only shows a text closes on Enter. Esc closes a window without its action.
- **The canvases.** On the **Harness** tab, Tab walks the connectors, splices and joints, Enter goes to the Inspector, the arrow keys move the selection (see **Work with the keyboard** under [Edit pins, cables and shields](#edit-pins-cables-and-shields)). On the **System** tab, Tab walks the blocks, then the links, **Ctrl+Space** keeps the walked one selected so the next Tab adds to it (two blocks to link, two links to pair), Enter goes to the **Properties**, and the `Menu` key or `Shift+F10` opens the menu of the selected block or link (see [Draw and edit on the System tab](BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab)); **Diagram > Show** and **Diagram > Type of a new link** offer the choices of its toolbar. The [connection overview](#see-the-connection-overview) and the [pin face](#see-the-pin-face-of-a-connector) are walked with Tab or the arrow keys too. After the last item, Tab moves on to the next control (Shift+Tab before the first), so the keyboard is never caught on a canvas.
- **A screen reader** hears the name of each control, what is selected on both canvases (`Selected: connector EX_PWR.`), the messages of the status bar (the same message again too, when a key is pressed a second time), the result lines of the windows, how many rows **Go to**, **Find command**, **Find** and the windows **Pins of OBC…** and **Pins of IF-8…** list once you stop typing for a moment (`3 found.`: said once after the last key, not after each key, so that a fast typist hears the count of the whole word; the count on the screen follows each key), the current row when Tab comes to a list or a table of any window (in those two windows the row that Enter opens; in **Check** the finding you chose; in the contents of the **User manual** the page you read), the page of the **User manual** line by line with the arrow keys (a read-only text field; Tab selects its links, Enter follows one; on Windows, while a screen reader runs, the arrow keys move by paragraph, because Qt gives the screen reader a whole paragraph as one line), and each row of the **Check** window as one sentence (`Findings (2). error: wire-gauge on W1:1: …`). **Help > About** says its first line, the version, when it opens, and its blank lines are read as blank. The header of a window is read as before: the title is the title of the window, the sentence is the text of the window, and **How this works (F1)** is the last Tab stop, after **Close**, with the rest of the notes of the window as its description. The **Check** window of the System tab says its first line (the counts) when it opens; the whole report is in a read-only field below it, read line by line with the arrow keys. A cell of a far end in the **Pin matrix** is read with its connector (`PCDU_J7: pin 3`). This was checked with Orca on Linux and NVDA on Windows; Orca does not say the key of a menu item, so **Help > Find command…** (Ctrl+Shift+P) lists each command with its key.
- **Never by colour alone.** A value that a field of the **Properties** refuses gets a red frame and a warning sign, and its reason is in the tooltip, in the status bar and read by the screen reader. The lines of the connection overview name their class, and the pins of a pin face carry the letter of their class. The **Types** window draws the line of an interface type and warns when it looks like another type for a red-green colour blind reader: give it other dashes or a colour further apart.
- **Text size.** The Workbench follows the display scaling of the system (for example 150 % or 200 %) and the text scale of the Ubuntu desktop. On Windows, make the text larger with the display scaling: **Settings > System > Display > Scale** (Windows 10: **Change the size of text, apps, and other items**). The Windows text size (**Settings > Accessibility > Text size**, Windows 10: **Ease of Access > Display > Make text bigger**) does not reach the Workbench, because Qt, the window toolkit of the Workbench, does not pass it on. **Text size** in **Edit > Preferences…** (up to 200 %) makes the text of the Workbench larger on any system, at once and without a larger display scaling.

## Part B: the command line

### Write the harness

Work in a new folder, for example `demo-cli`: Part A wrote `demo.yml` and `demo.meta.yaml` in its folder, and the files of Part B have the same names. Write `demo.yml` with a text editor. It is a normal WireViz file:

```yaml
metadata:
  title: Demo lead (EXAMPLE)
connectors:
  J1:
    type: D-sub
    subtype: female
    pins: [1, 2, 3]
    pinlabels: [TX+, TX-, GND]
  J2:
    type: D-sub
    subtype: male
    pins: [1, 2, 3]
    pinlabels: [RX+, RX-, GND]
cables:
  W1:
    wirecount: 3
    colors: [WH, BU, BK]
    gauge: 0.25 mm2
    length: 0.5
connections:
  - - J1: [1-3]
    - W1: [1-3]
    - J2: [1-3]
```

### Render it

```
harness-design-studio render demo.yml
```

The command writes `demo.svg`, `demo.png`, `demo.html` and `demo.bom.tsv`. WireViz makes each file.

It also says that the WireViz metadata has no revision, so the drawing shows none. This is a reminder, not an error: the code stays `0`, and `export` says the same. To show a revision on the drawing, add `revisions` under `metadata`, see [The revision on the drawing](CLI.md#the-revision-on-the-drawing).

### Check the rules

```
harness-design-studio drc demo.yml
```

The first lines of the report:

```
Design rule check of demo: 0 error(s), 6 warning(s), 0 waived, 34 not checked. No open error.

Findings:
  WARNING pair-untwisted W1:1+W1:2: Wires W1:1 (TX+) and W1:2 (TX-) are a pair by their names but are not twisted together (no common twisted_group in the sidecar)
  WARNING part-number-missing J1: J1 has no part number: no WireViz pn or mpn, and no part_id in the sidecar
```

The other warnings ask for the part numbers of `J2` and `W1` and for the levels of the pins. The part *How to fix* tells what to change for each rule. The exit code is `0`, because there is no open error. For a JSON report, add `--json`. In a project folder the command reads the folder `config` next to the harness and names it on its first line, as the Workbench does; give `--config DIR` for another one, or `--config none` for none.

### Waive the warning

Write `demo.meta.yaml` next to `demo.yml`:

```yaml
# EXAMPLE data only.
waivers:
  - rule_id: pair-untwisted
    target: "W1:1+W1:2"
    reason: "Short bench lead. Noise is not a concern (EXAMPLE)."
    finding: "Wires W1:1 (TX+) and W1:2 (TX-) are a pair by their names but are not twisted together (no common twisted_group in the sidecar)"
    waived_by: "A. Person (EXAMPLE)"
    waived_on: 2026-12-11
```

Copy `rule_id`, `target` and the text of the finding (`finding`) from the report. With `finding`, the waiver has no effect when the text of the finding changes later, for example because a wire was moved: the warning is then open again. `waived_by` and `waived_on` record who accepted it and when. Only `rule_id`, `target` and `reason` are necessary. See [waivers](META_FORMAT.md#waivers).

Run the check again:

```
harness-design-studio drc demo.yml
```

The warning is now in the part `Waived`, with its reason, the name and the date.

### List the requirements of the project

Select **Design > Requirements…**. The table holds the requirement IDs that the project knows and their titles, as your requirement tool lists them (`config/requirements.csv`). Type in the empty last row to add one, clear the ID to remove one, or copy the ID and title columns from a spreadsheet and press Ctrl+V. Each change is saved at once, and Ctrl+Z takes it back (Ctrl+Shift+Z does it again). When you remove an ID that a harness or a block still names, the window names them. When you change an ID that the project names, the Workbench lists the harnesses and blocks and offers to change them too, as for a renamed block. The harness open in the Workbench gets the new ID too, under your unsaved changes: Ctrl+Z in the main window takes back only your own edits, and Ctrl+Z in the Requirements window takes back the rename everywhere. The System tab keeps its undo steps too: they take the new ID, so Ctrl+Z there still takes back your last drawing step (only when the diagram file changed in more than the ID is it read again, and the status bar says that its Undo starts again). A file that was changed since the rename is left as it is by that Ctrl+Z, and a message box names it and the ID it still names. The rule `req-unknown` then names an ID in a harness or in the block diagram that is not in the list, and the trace matrix lists each requirement. See [requirements.csv](META_FORMAT.md#requirementscsv).

### Make a config folder

```
harness-design-studio config config
```

The command writes the seven files `derating.json`, `emc.json`, `segregation.json`, `parts.json`, `plan.json`, `naming.json` and `colours.json`, each with `{"placeholder": true}`. Fill in the values of your project. The keys are in [Sidecar and config format](META_FORMAT.md#the-config-folder).

To start from the opt-in ECSS profile:

```
harness-design-studio config config --apply-profile ecss-q-st-30-11c
```

To give every Micro-D contact (MPN `M83513/*`) a rating of 3 A without listing each part number (a maker's rating: Glenair, *Micro-D Performance Specifications*, page A-12, Rev. 12.07.20; MIL-DTL-83513 itself gives no contact current rating, so check the rating of your maker):

```
harness-design-studio config config --apply-profile mil-dtl-83513
```

It writes the family `Micro-D (MIL-DTL-83513)` into `families` of `parts.json`. Add the part numbers of your makers to its `match` (key `parts.families`). See [Contact ratings by connector family](META_FORMAT.md#contact-ratings-by-connector-family).

To import a parts list (to try it, copy `inputs/parts-list.csv` of the flatsat example as `parts.csv`):

```
harness-design-studio import-parts parts.csv --config config
```

The import says that `parts.json` is still a placeholder: the rules and the plan use it only after a person checks the parts and types `harness-design-studio config config --set parts.placeholder false`.

After a person reviews the profile values:

```
harness-design-studio config config --apply-profile ecss-q-st-30-11c --reviewed
```

This marks only the files of the profile (`derating.json`, `segregation.json`) as reviewed, not `parts.json`.

### Export

```
harness-design-studio export demo.yml --config config -o out
```

The command writes these files into `out`: `demo.svg`, `demo.png`, `demo.html`, `demo.bom.tsv`, `demo.ods`, `demo.drc.txt`, `demo.drc.json` and `demo.provenance.json`. The provenance file holds the versions of the tool, WireViz, Graphviz and Python, the result of the rule check and of the plan check, and the SHA-256 hash of each input and output file.

- Open rule errors do not stop the export. The command prints `design rules: <n> open error(s), see demo.drc.txt (export goes on)` and gives code `0`. Add `--strict` to get code `1` in that case, or `--release` to get code `1` while a release blocker is open. Read `demo.drc.txt` before you hand the outputs over.
- When an output in `out` was changed after the last export (for example a harness plan that people filled in), the command writes nothing and gives code `1`. With `--force` it replaces it; a plan with test results is kept first as `demo.results-<date>.ods`. Save a copy of any other changed file first. It says why the results are not carried over (the harness changed, a config file changed, ...). After an update of the program alone, or a new row of the change register, the export writes the plan again and carries the results over without `--force` (see [CLI](CLI.md#harness-design-studio-export)).
- Add `--pdf` (and `--paper A4` for a smaller sheet) to also write `demo.pdf` for the cable maker: the drawing and the BOM on A3 (portrait for a drawing taller than wide) with a title frame. The command prints its pages, how far the drawing was shrunk (or enlarged, for a small drawing) and the height of its text, for example `wrote out/demo.pdf (A3 landscape, 1 page, drawing at 93 % of its natural size, drawing text 4.6 mm)`.

To find outputs that are out of date, type the same command with `--check`:

```
harness-design-studio export demo.yml --config config -o out --check
```

The command writes nothing. It lists each stale, modified or missing output and gives code `1`. When all outputs are current, it gives code `0`.

### List the tests to repeat after a change

Once the bench has written its results into the sheet *Test* of `out/demo.ods`, a later change of a wire or a pin makes some of those tests old. Before the bench measures again, list which:

```
harness-design-studio plan demo.yml --retest
```

The command compares the tests of the harness now with the test rows of the filled-in plan of the last export (`out/demo.ods`, or the copy `demo.results-<date>.ods` that `export --force` kept), prints the new, changed, renamed and gone tests (`retest: 1 new, 3 changed, 1 gone, 2 unchanged tests`) and writes `out/demo.retest-<date>.ods` next to the plan: the tests to repeat with *Result* empty, then the unchanged and gone tests with the results written before. It never writes the plan, and nothing is carried over. `--plan FILE` names another plan. A plan of another harness is refused. See [The tests to repeat after a change](CLI.md#the-tests-to-repeat-after-a-change).

### Compare with a baseline

Keep the harness in Git. Then you can see what changed since a commit or a tag. To try it, commit the files of the `demo` folder and give the commit the tag `v1` (the next part uses it):

```
git init
git add demo.yml demo.meta.yaml config
git commit -m "First issue (EXAMPLE)"
git tag v1
```

Change the harness, for example the `length` of `W1`, and type:

```
harness-design-studio diff --rev HEAD demo.yml
```

The command lists the connectors, pins, cables, wires, connections and sidecar fields that are added, removed or changed. It gives code `0` when nothing changed and `1` when something changed. It compares harness files only: a sidecar (`demo.meta.yaml`), `system.blocks.yaml` or another file that holds no harness is refused with the reason (*demo.meta.yaml is the sidecar of a harness: choose the .yml file of a harness.*), code `2`. In the Workbench, **File > Compare with file…** does the same with the open harness (see [See what changed since a baseline](#see-what-changed-since-a-baseline)).

### Record what changed from a script

The change register of a harness (**Design > Change register…** in the Workbench, see [Record what changed](#record-what-changed)) can be kept from a script too, for example by a nightly export of a team that keeps its harnesses in Git:

```
harness-design-studio changes demo.yml
harness-design-studio changes demo.yml --suggest v1
harness-design-studio changes demo.yml --add --text "Since v1: changed cable W1 (length)." --by "A. Person" --date 2026-12-20
```

The first command lists the rows, the oldest first, with the latest and the next version (`--json` for a script). `--suggest v1` prints the text that **Suggest from Git…** would propose for the changes since the tag `v1` and writes nothing: read it first. `--add` adds one row at the end with the next version of your team's pattern (`SV003` after `SV002`), or the version you give after it. A name or a day is written only when you give it. Only the sidecar is written (the old one kept as `.bak`); the `.yml` file stays as it is.

The command refuses a version that is in the register already or that is not newer than the highest one (`sv002` after `SV002`, `SV000`) and a wrong day: it writes nothing, names the version to take and gives code `1`. A text without `--add` is wrong use, code `2`. An empty text is wrong use too, code `2`. To change or remove a row, use the window, where each step can be undone.

When the harness changed since its latest version was exported and the register has no new row, `export` warns: `W201 changed since SV003 was exported, but the change register has no new row`. `drc --project` and `export --check` keep the warning until you add the row. See [harness-design-studio changes](CLI.md#harness-design-studio-changes).

### Check against the ICD wire list

Check the drawn harness against the ICD it was drawn from, as a from/to pin list (`.csv`, `.tsv`, `.xlsx` or `.ods`, the columns of the wire list) or as a KiCad netlist:

```
harness-design-studio verify demo.yml --against icd.csv
```

To try it without an ICD of your own, write the wire list of the harness as one (`harness-design-studio wires demo.yml --export icd.csv`) and change a cell, for example swap `J2:1` and `J2:2` in the column `To`.

The command lists each connection that is missing, extra, crossed (two pins swapped), wired to the wrong pin or duplicated, and each signal name that differs. It writes nothing. It gives code `0` when the harness matches the ICD and `1` when it does not. See [harness-design-studio verify](CLI.md#harness-design-studio-verify).

### List the box pins of all harnesses

The next steps work on a project folder with several harnesses and box connectors, which `demo.yml` does not have. To try them, copy the flatsat example into a folder `harnesses` next to the `demo` folder: in the Workbench choose **File > Open example…**, select `flatsat/` and choose an empty folder `harnesses`. Without the Workbench, copy the folder `flatsat` from the examples of the installed program: `/opt/harness-design-studio/_internal/hds/examples/flatsat` (`.deb`), `~/.local/opt/harness-design-studio/_internal/hds/examples/flatsat` (`.tar.gz`), `_internal\hds\examples\flatsat` in the program folder (Windows setup and `.zip`), or `hds/examples/flatsat` in the `site-packages` folder of the wheel. Copy it: do not work in the program folder. Type the commands in the folder that holds `harnesses`. `harnesses` stands for the folder of your project and `PCDU` for one of its devices.

When a folder holds the harnesses of a project, list which harness reaches which pin of which box:

```
harness-design-studio wires --project harnesses --export connections.ods
```

A box connector is a connector whose sidecar gives `mates_device` and `mates_connector` (`library add-device` writes both). The list has one row for each box pin with a wire: the box, the pin, the harness, the wire, the far end and the signal. A box pin that two harness connectors reach is flagged, and the code is then `1`. See [The connection list of a project](CLI.md#the-connection-list-of-a-project).

The `.ods` export also has the sheets *Interfaces* (which device connects to which, by which interface and harness) and *Devices* (what each device exposes on each pin). See [The interfaces between devices](CLI.md#the-interfaces-between-devices).

### Find a signal in every harness

A signal is named in each harness on its own. To see every wire that carries it, in every harness of the folder:

```
harness-design-studio wires --project harnesses --signal '+28V*'
```

The command prints one row per wire: the signal, the harness and its kind, the wire (`W1:1`) and both ends (`PCDU J2 1`, `OBC J1 1`; an end on an inline pair is followed into the next harness). Case does not count, `*` stands for any text and `?` for one character; without them the whole name must match, and when none does the summary names the signals that contain the text. `--format json` writes JSON. The code is `1` when no wire carries the signal. In the Workbench, **Edit > Go to…** lists the same rows. See [A signal in every harness](CLI.md#a-signal-in-every-harness). To rename the signal in every harness, see [Rename a signal of the project](#rename-a-signal-of-the-project).

### List the pins of a device

The unit team or the bench asks for the pin-out of one unit with what each pin is wired to:

```
harness-design-studio wires --project harnesses --device PCDU --export PCDU-pins.ods
```

The file has one row per pin of each box connector of the device and harness connector on it: connector, pin, signal, harness, harness connector, wire, far end, state (`wired`, `free`, `spare`, …) and notes. Without `--export` the rows go to the screen. The window **Pins of PCDU…** of the System tab shows the same rows, and its **Export…** writes the rows it shows. See [The pins of a device](CLI.md#the-pins-of-a-device).

### List the pins of a link

The unit supplier asks for the pin table of one interface, as the harnesses build it. `IF-8` stands for a link of the block diagram of the folder:

```
harness-design-studio wires --project harnesses --link IF-8 --export IF-8-pins.ods
```

The file has one row per pair of box pins that a wire of a harness of the link joins, per model: the two blocks with their connector and pin, the signal, the line of the interface type, the harness, the wire, the state (`wired`, `missing`, `no wire yet`, `open`) and notes. `missing` is a line of the type that no wire carries. Without `--export` the rows go to the screen and the summary of the link to the standard error (`IF-8 (OBC ↔ TRX, RS422 TM/TC), type data: Flatsat: 5 pin pairs, 5 wires in W105, every line of the type carried.`); `--model FM` keeps one model. The window **Pins of IF-8…** of the System tab shows the same rows (see [See the pins of one link](#see-the-pins-of-one-link)). See [The pins of a link](CLI.md#the-pins-of-a-link).

### Check a connector before you mate it

Before you mate a harness to a flight unit for the first time, print the safe-to-mate sheet of the unit:

```
harness-design-studio wires --project harnesses --mate PCDU --export pcdu-mate.ods
```

It has one block of rows for each harness connector that mates a box connector of the unit, one row per pin, with the signal, the wire, the far end and the sidecar pin data as a hint. Under the wired pins come the pins of the box connector that the harness leaves unwired (`not wired`, from the library device of the unit): measure them too, for a stray voltage. When the library does not give the pins of a box connector, one row `pins not known` says that only the wired pins are listed. Write your expected values (the column `Expected` reads `to fill in`), measure at the harness connector, and write `Measured`, `Checked by` and `Mated on`. The column `Also on this box connector` names any second harness that reaches the same box connector. The project `.ods` (`--export project.ods`) has the sheet *Mate* for all units and the sheet *Chain test* for the nets that run through inline pairs, end to end. See [Safe-to-mate and chain test sheets](CLI.md#safe-to-mate-and-chain-test-sheets).

### Follow a link through an inline connector

When a panel break, a bulkhead or a separation connector splits a link into two harnesses, tell each harness which harness its inline connector plugs into. In `W010.meta.yaml`, give the connector `J5` the fields `mates_harness: W011` and `mates_connector: P5`, and in `W011.meta.yaml` the connector `P5` the fields `mates_harness: W010` and `mates_connector: J5`. Both connectors need the same pin names. `wires --project` then traces each box pin through the pair to the far box: one interface row with both harnesses. A pair that does not match is the warning `inline-pair` of `drc --project`. See [Inline connectors](META_FORMAT.md#inline-connectors). When you rename `J5` later in the Inspector, or save `W010` under a new name, the Workbench lists the sidecar of the other half and offers to change it too, so that the pair keeps matching.

### Check a whole project before release

```
harness-design-studio drc --project harnesses --release
```

The command prints one row for each harness of the folder: its kind, revision, open errors and warnings, rules not checked, release blockers, mass, whether its outputs are current and how many test results are written in its plan (`12 of 40 written: "PASS" 11, "FAIL" 1`, counted from the `Result` cells you fill in on the sheet *Test*, with each text you wrote; the tool does not judge pass or fail). When your team sets its words for a passed and a failed test (**Design > Config and parts…**, file `plan.json`, key `plan.result_words`, for example `{"passed": ["PASS"], "failed": ["FAIL"]}`), each test counts by the first word of its result: `6 passed, 1 failed, 2 not written of 9`, here, on the System tab and in the project report. A plan of an older revision of the harness reads `(plan of rev A)` and is not counted. A note under the table says what the next export does with the results of a filled plan: after an update of the program alone, `written by Harness Design Studio 6.43.1; the harness and its tests are the same, so the next export carries the results over`; otherwise why it does not (`the next export does not carry the results over: config/derating.json changed after the export that wrote this plan; …`), and a plan without results names the kept copy that holds the earlier ones (`earlier results are in the kept copy W101.results-2027-01-02.ods`). With `--release` it gives code `1` while any harness has a blocker. The last column, `Sub-Version`, is the latest version of the change register of each harness. The first line names the config folder and the outputs folder (`outputs: harnesses`, where the search for the last export of each harness starts: a harness exported into `out/` is still found, and its note names that folder). See [The status table of a project](CLI.md#the-status-table-of-a-project).

### List what is still to fill in

```
harness-design-studio drc --project harnesses --to-fill-in
harness-design-studio drc --project harnesses --to-fill-in to-fill-in.ods
```

The tool never makes up a value, so the open values of a young project are spread over the plans and the rule reports. `--to-fill-in` lists them in one place, harness by harness: each cell of a plan that reads `to fill in` with its sheet and row, what waits on it and where it is filled in (*W104.yml: 0 values to fill in, 1 only on the printed plan, 0 rules not checked for a missing value* and the line *Workmanship: Location, 1 (ADCS_J2); waits: Workmanship of the plan, for manufacture. Fill in at: by hand on the printed plan*), and each rule that is *not checked* because a value is missing. The last line counts them over the folder. A value that only the printed plan can take, such as the *Location* of a splice, is listed but counted apart (*0 values to fill in; 3 values only on the printed plan*), so a project with nothing left to give in the Workbench counts 0. The last line also names what it leaves out, such as the *Expected* values of the Mate sheet that you write from your procedure. With a file name it writes the list to `.ods`, `.csv` or `.tsv`; the project report has the same list as its sheet *To fill in*. See [The values still to fill in](CLI.md#the-values-still-to-fill-in).

### List the tests to repeat in the project

A rework at a unit connector touches several harnesses. Before the bench day, list the tests to repeat in each of them:

```
harness-design-studio plan --retest --project harnesses
harness-design-studio plan --retest --project harnesses --write
```

The command prints one line for every harness, also for those that need nothing, so that the list is complete: its counts (`1 new, 3 changed, 1 gone, 22 unchanged tests`), `plan up to date`, `signals renamed, same pins`, `no plan with results` or `cannot be read`, with a note that names the plan compared. The last line counts the harnesses and the tests to repeat. With `--write` it also writes the retest list of each changed harness next to its plan. Nothing is carried over. The project report has the same list as its sheet *Retest*. See [The tests to repeat in the whole project](CLI.md#the-tests-to-repeat-in-the-whole-project).

### Export every harness of a folder

```
harness-design-studio export --project harnesses --check
harness-design-studio export --project harnesses --pdf --overview-pdf
```

With `--check` the command writes nothing: it names each harness whose outputs are not current and why. Without it, it exports those harnesses, each as `export FILE` does and into the folder of its last export, and skips the current ones. `--pdf` and `--overview-pdf` add the PDF for print and the connection overview; the line of each harness names the PDFs it wrote with their paper and pages. A plan with written test results is not replaced without `--force`, as for one file. A harness whose plan holds written test results and did not change keeps that plan as it is, so an export that only adds the overview says that the plan does not name it. Only one export writes into a folder at a time: while another command or window exports into it, the command writes nothing there and says *Another export writes into … now*. Ctrl+C stops the export cleanly: the harnesses that are being exported are finished, no other starts, each one left reads *not exported, stopped before its turn*, the last line counts them (*Stopped (Ctrl+C): 5 of 12 harnesses not exported; …*) and the code is `130`. The Workbench has **File > Export project…**. See [Export every harness of a folder](CLI.md#export-every-harness-of-a-folder).

### List the items that use a part

For a nonconformance on a connector batch, a shortage or an obsolete part, list every item of the folder that holds it:

```
harness-design-studio parts used EX-DS09S-BS --project harnesses
harness-design-studio parts used 'EX-DS09*' --project harnesses --format json
```

The command prints one row per harness and item, from the WireViz BOM of each harness and the part IDs of the sidecars: the part, the harness and its kind, the item (`OBC_J1`, `W1`, `W1:2`), what it is (`connector`, `cable`, `wires of the bundle`, `accessory`, …), the MPN, P/N, SPN, part ID, manufacturer and description. Case does not count, and `*` and `?` make a pattern. Only part numbers are searched; when none matches, the summary names the numbers that contain the text and a pattern to try. The code is `1` when no item holds the part. There is no quantity column: a row is one item, so a recall counts the items, not the pieces. For the number of pieces, see the column *Qty* of the parts list (`wires --project harnesses --parts parts.ods`, sheet *Parts* of the project report). See [Where a part is used](CLI.md#where-a-part-is-used).

### Reuse a connector

Keep connectors that you use again in a library folder. Each entry is a pure WireViz `.yml` file, with its pin data in the sidecar next to it:

```
harness-design-studio library save demo.yml J1 --dir library --name my_connector
harness-design-studio library add my_connector other.yml --dir library
```

`add` gives the connector the next free name, for example `J3`. In the Workbench, click **Insert > Connector library…**. The list shows the devices, the connectors and the cables of the library, with their kind. Type a name or a part number in the search box to find an item. **Add to harness** adds a connector, or a cable with the next free name `W<n>` (it has no wires yet). For a device, it opens **Insert > Devices…**. **Save selection** saves the selected connector, or the selected cable. See [harness-design-studio library](CLI.md#harness-design-studio-library).

All commands and options are in the [Command line reference](CLI.md).

## Next steps

These steps go on with the harness `demo.yml` of Parts A and B.

- Add more data to the sidecar: currents, levels, directions, roles, part IDs. Then more rules can run.
- Read the rule report. Each item under *Not checked* tells you which value is missing.
- Open the harness plan (`demo.ods`). Each cell that shows `to fill in` needs a value from you.
- For the mass budget, add `mass_g` (per piece) and `mass_g_per_m` (per metre of wire) to the parts in `parts.json`. The sheet *Budget* of the harness plan adds up the mass of the harness and the length of its wires per gauge and per cable; `harness-design-studio drc --project harnesses` gives the mass of each harness and of the project. The accessories of the connectors and cables count too, with the part in their column **Part**: sleeving typed with the unit `m` or the multiplier `length` counts by its length (`mass_g_per_m`), a tie or a label counts in pieces (`mass_g`). A part without a mass, or an accessory without a part, shows `to fill in`, and the total says it is incomplete.
- Open the [examples](EXAMPLES.md). They show the sidecar, the config folder, a splice and a waiver.

## Part C: the block diagram, for systems engineers

A systems engineer does not work at connector level. They say: "the OBC connects to the payload via RS422 for data, and the payload connects to the PCDU via a 28 V power line". The block diagram of a project holds exactly that, and the AIT engineers build one harness for each interface. A project has one block diagram, the file `system.blocks.yaml` in the folder of its harnesses.

### Open the example project

The example project shows what a project looks like when some harnesses are built: a block diagram with five interfaces and three harnesses, all EXAMPLE data.

1. Click **File > Open example…**.
2. Select `project/`. Click **Choose…** and select an empty folder.
3. Click **Copy and open**. The Workbench copies the block diagram, the harnesses `W001.yml`, `W002.yml` and `W003.yml` and the folder `config`, and shows the block diagram on the **System** tab. **Show** is *All models*.
4. Read the lines. *Bench power* is solid and names `W002`: a link to EGSE needs one harness of any kind. *RS422 data nominal* is grey and dashed: the FM harness `W001` is built, the EM harness is not. The two other lines to the payload are grey and dashed: nothing is built yet. *28 V power* between the PCDU and the OBC is magenta, the colour of a problem: `W003` is a QM harness, and the OBC has no QM.
5. Choose `FM` under **Show**. *RS422 data nominal* is now solid, with the box connectors `J3` and `J1` at its ends. Select the magenta line: **Properties** tell why it is a problem.

![The Workbench on the System tab with the example project and Show set to All models: the head says Saved, 0 errors, 0 warnings in the diagram, 1 harness error (Check), 2 done, then Tests: none counted and 359 values to fill in; the dashed grey RS422 data lines between OBC and Payload, the selected 28 V power line between PCDU and OBC drawn as a problem, the solid Bench power line named W002, and the Properties at the right with the name 28 V power, the ID IF-4, the type power, Redundant with none, the requirement REQ-EX-002, then Between PCDU and OBC with Swap ends, and the status that says W003.yml is a QM harness, but the models that PCDU and OBC both have are FM and EM](images/block-diagram-status.png)

The same on the command line: copy the folder `src/hds/examples/project` and type `harness-design-studio blocks verify project` and `harness-design-studio drc --project project`. See [The example project](EXAMPLES.md#the-example-project).

To see a finished project, open the example `flatsat/` the same way: 12 blocks in 6 subsystems, 16 interfaces, 14 harnesses (power, CAN, RS422, SpaceWire, bench harnesses with an inline pair, a JTAG ribbon, RF coax), a library with one device per block and a config with its own types, kind folder, terminations, masses and label pattern. Every interface is built, and every harness is ready for release. See [The flatsat project](EXAMPLES.md#the-flatsat-project).

### Draw the diagram

1. Click **Block diagram** on the toolbar (or **Block diagram…** on the start card, or **File > Block diagram…**, `Ctrl+Shift+B`). With a harness open, the **System** tab shows the diagram of its folder; otherwise choose the project folder. You draw on the System tab itself: there is no second window. There the toolbar of the Workbench steps aside, so the diagram has more room: **Undo**, **Redo** and **Check** are at the right of the tab bar, where the Harness tab has its **Show** box. The diagram opens at a zoom where its names can be read (75 % or more); **Fit** shows the whole drawing with its legend. A folder without a diagram shows **Create diagram** (also in the **Diagram** menu, next to **Types of the project…**): click it to start `system.blocks.yaml`. For a new project, choose an empty folder. The Workbench never makes a diagram by itself. While the diagram is empty, the entries that have nothing to act on (Cut, Copy, Delete, Align, Unfold all, the pictures, New harnesses…, Highlight) are greyed until there is something to select. Next time, open the project from **File > Open recent** or the start card.
2. Click **Unit** (or press `B`, or double-click the canvas) to add a flight unit. Type its name at the right, for example `OBC`: the name that harness connectors give in `mates_device`. You can rename it later: when harnesses name it, a window lists them first, and **Change them too** renames it in their sidecars as well (see [Rename a block, a connector or a harness](BLOCKS_FORMAT.md#rename-a-block-a-connector-or-a-harness)). Tick its models (`FM`, `EM`, `QM`, `Flatsat`, and the models of your project). The block stays a plain named box until you choose its **Library device**. A double-click on a block puts the cursor in its **Name**.
3. Add the payload and the PCDU the same way. Add test equipment with **EGSE**, **GSE** and **Facility** (a power supply, an RS422 tester, a chamber feedthrough). They serve every model, so their model ticks are greyed: there is nothing to tick. A block type of your own (for example `lab instrument`) has its own entry in the **Add** menu; see [Add your own types](#add-your-own-types).
4. Select the OBC and the payload and click **Subsystem**: a frame round them. Name it `Avionics`. Drag blocks into or out of a frame; frames nest. To reuse a subsystem drawn before, such as a standard power subsystem of another project, choose **Diagram > Add > Insert subsystem…**, pick its `system.blocks.yaml` and the subsystem: a window shows what it adds and how names that this diagram has already are renamed.
5. Choose the type `data` next to **Link**, then drag from the edge of the OBC to the payload: a new interface. Name it `RS422 data nominal`; its **ID** (`IF-1`) is in the **Properties** too, where you can correct it (when harnesses name the old ID, the window lists them first and **Change them too** changes their sidecars as well). Choose `power` and drag from the PCDU to the payload: `28 V power`. A device can have any number of interfaces to any number of partners, and two blocks can have several interfaces. A block with a library device shows its connectors as ports on its edge: drag from a port, and the ports that fit (the same interface name first) light up; a drop near one snaps to it and names the link after its interface. A drop that fits no port still makes a link. See [Ports](BLOCKS_FORMAT.md#ports-the-connectors-of-a-block). When the partner is not known yet ("the OBC talks to something on RS422, decide later"), let the link go on empty ground: a new plain block appears there with the link, selected with the cursor in its **Name**. Type its name, or press `Ctrl+Z` once to take block and link away. For a redundant unit, right-click the OBC and choose **Add copies…**: `OBC-R` (and `OBC-3`, `OBC-4` for more copies; the name pattern is yours to change) appears below it with the links that you leave ticked. The interface types (`data`, `power`, `discrete`, `analog`, `rf`, `other`) are the shipped ones: add your own, such as `optical` or `SpaceWire`, with **Diagram > Types of the project…**.
6. Choose how the links are drawn: click empty ground and pick **Lines** at the right, **Right-angle** (horizontal and vertical runs around the blocks; a new diagram starts with it) or **Straight** (from block to block). **Diagram > Right-angle lines** does the same. The exported pictures follow the canvas. Where two links cross, one jumps over the other with a small arc, so a crossing never looks like a junction. When you move a block on a right-angle diagram, its own lines and the lines near it change; the lines away from it stay where they were. Leave a gap between blocks: a line never passes behind a block when there is a way round it, but two blocks that touch can close the way, and **Check** then lists the line that passes behind a block and warns `blocks-touch` (`blocks-one-place` for two blocks on the very same place, for example after **Align left** on two blocks in one row). See [Right-angle or straight lines](BLOCKS_FORMAT.md#right-angle-or-straight-lines).
7. Allocate requirements: select a block or an interface and type its requirement IDs in **Requirements**, with a comma between them, for example `REQ-COM-012, REQ-COM-013` on `RS422 data nominal`. The trace matrix lists them before any harness exists (see [Requirement IDs](BLOCKS_FORMAT.md#requirement-ids)).
8. Keep what your team tracks about a unit or a link in its own fields, not in a spreadsheet beside the diagram: in **Diagram > Types of the project…**, choose the type (for example `flight`), click **Fields…** and add `Part number`, `Supplier` and `Power` (unit `W`, *Holds a number*, *Add it up per subsystem*). Each block of that type now has these rows in its side panel; type the values there. A subsystem shows the power of its blocks, *at least …* while a block has no value. The block list and the project report show the fields and sums. See [Your own fields](BLOCKS_FORMAT.md#your-own-fields).
9. There is nothing to save: each change is written to `system.blocks.yaml` at once, and the head of the tab says *Saved*. `Ctrl+S` saves the open harness; with no harness open and nothing typed in one, it says so in the status bar and offers no empty harness file. When you open a diagram that exists, the first change of the session keeps the file as it was opened in `system.blocks.yaml.bak`. A diagram that you start with **Create diagram** gets no `.bak` in that session: there was no file before.

Each change can be undone (`Ctrl+Z` while the System tab shows, or **Edit > Undo**). Undo selects again what it brings back, for example a deleted block, and scrolls to it. On the System tab, the keys of the Workbench (`Ctrl+Z`, `Ctrl+C`, `Ctrl+V`, Delete, `Ctrl+A`, `Ctrl+R`) act on the diagram. Deleting a link that a harness builds asks first. When another Workbench has the diagram open, it shows read-only, with **Edit anyway**. A change made with **Edit anyway** is put on the file as the other one last saved it, so neither loses the other's blocks; a change of the same block or link in both is not written here, and the status bar says so.

The **Diagram** menu holds the actions of the diagram. **Diagram > Export picture…** writes the drawing as SVG, PNG or a PDF page for a review board (A3 or A4 landscape, with a title line that names the project, the Git revision and the date), **Copy as picture** puts it on the clipboard for slides, and **Export list…** writes the interfaces as a table. **Diagram > Export subsystem picture…** draws one subsystem with all it holds and the blocks outside it that it has an interface with (`blocks export harnesses --subsystem Avionics` on the command line). For a system-level picture, select a frame and choose **Diagram > Fold > Fold**: it is drawn as one box with its links to the outside, also in the exported pictures; double-click the box to unfold it. All actions are in [Draw and edit on the System tab](BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab).

### Work on the diagram by keyboard

The diagram can be drawn without a mouse. The keys of the canvas are in **Work with the keyboard** of [Draw and edit on the System tab](BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab), those of the whole Workbench in [Work by keyboard and with a screen reader](#work-by-keyboard-and-with-a-screen-reader).

To add a unit:

1. Press `Ctrl+1` (**View > System**): the System tab shows, with the focus in it.
2. Press `B` while the canvas has the focus, or choose **Diagram > Add > Unit** (`Alt+G` opens **Diagram**). The new unit is selected, with the cursor in its **Name** at the right. It goes on a free place: to the right of the selected block when that block is in view (`B`, name, Esc, `B` again makes a row), else in the middle of the view; it never covers another block or lands in a frame that does not hold it.
3. Type the name, for example `GPS`, and push Enter.
4. Tab to the other fields of the **Properties**: Space ticks a model. The **Subsystem** shows the frame the unit was put in (that of the block it went next to, the one in the middle of the view, or none); the arrow keys change it (for example to `Avionics`).
5. Press Esc to go back to the canvas. The arrow keys move the unit by one grid step, Shift+arrow by five.

To link two blocks:

1. On the canvas, press Tab (or Shift+Tab) until the first block of the link is selected; the status bar names it.
2. Press `Ctrl+Space` (**Diagram > Keep in selection**) to keep it selected, then Tab (or Shift+Tab) to the second block; the status bar says 2 selected.
3. Choose the type in **Diagram > Type of a new link**, for example `data`.
4. Press `Ctrl+Shift+L` (**Diagram > Add > Link selected blocks**). The new link goes from the first block to the second and is selected, with the cursor in its **Name**: type the name, for example `RS422 GPS data`, and push Enter. When two blocks are not selected, no link is made and the status bar says what to select; the name you type at once after it is not taken as keys of the canvas (the `B` of *Bench power* adds no block), and the status bar says so.

To give a block or a link its requirement IDs:

1. Select it with **Edit > Go to…** (`Ctrl+P`): type its name or ID and push Enter. The focus is back on the canvas.
2. Push Enter: the cursor is in its **Name**. Tab to **Requirements**.
3. Type the IDs with a comma between them, for example `REQ-FS-001`, and push Enter. The status bar says what was saved, or warns about an ID that `config/requirements.csv` does not list.

### Work on a big diagram

A diagram of a whole spacecraft with its test setup holds dozens of blocks and links. These tools keep it readable; none of them changes what the diagram says, and each change is one undo step.

- **Highlight** (beside **Show** on the toolbar, also in the **Diagram** menu) keeps one kind of link as it is and draws the rest faint: tick the interface type `power` to see the power tree, or choose **Not built yet**, **Harness kind** (for example **Bench**: the links that the bench cables build, so that the test set-up shows alone), **A field left empty**, **Redundant pairs**, **Across the boundary of…** (for example **Payload**: the links between the payload and the rest, the interfaces to agree with the payload team; `blocks list --boundary Payload` lists them), **Requirement ID…** or **Changed since…**. The head and the status bar count what is lit (*Highlight: power, 8 of 16 links*). **Nothing**, or Esc, ends it. It is a view only: nothing is saved. **Export picture…** with a highlight on asks whether to write the highlighted picture (the rest faint, the highlight named under the title and in the file name, `system.blocks.highlight-power.svg`) or the whole diagram; on the command line it is `blocks export harnesses --highlight power` (`--highlight kind:Bench` for a harness kind). **Export subsystem picture…** asks the same, and its row counts what is on the page (*power, 2 of 4 links on this page (8 of 16 in the diagram)*).
- **Diagram > Fold** draws a subsystem as one box with its block count; its links to the outside of one type become one line, `power (2 links)`. Double-click the box, or **Unfold**, to open it again.
- **Diagram > Align** lines up the selected blocks and frames (left, right, top, bottom, the centres), spreads three or more evenly, or gives them the same size.
- Select several blocks or several links to change them together in the **Properties**: a field that reads *several values* changes nothing until you type a value; **Add to all** and **Take from all** add or remove one requirement ID (Enter in the field adds nothing); a right-click on a field offers **Clear on all selected**.
- **Edit > Go to…** (`Ctrl+P`) finds a block, link, subsystem, harness, device pin, signal or requirement ID of the project by any words of its name (`OBC IF-6`, `OBC J4 3`, `+28V`; a word with `*` or `?` is a pattern of a whole name, `+28V*`, as for `wires --signal`) and selects or opens it. A device pin opens **Pins of OBC…** with that pin chosen; a signal row names each wire that carries it in every harness, with both ends, and opens its harness with the wire selected; a part number (`EX-DS09S-BS`) lists each item that holds it and opens its harness with the item selected.

![The System tab with the flatsat example, Highlight set to the interface type power: the power links from the PCDU to the OBC, the transceiver, the camera and the folded AOCS subsystem, from the solar array simulator, and the battery lines through the breakout box stay as they are, the data, RF, JTAG and umbilical links and the EGSE they reach are faint; the status bar and the short head line say Highlight: power, 8 of 16 links, the head also says Saved, 0 errors, 0 warnings, links built 16 of 16, the tests and 0 values to fill in (3 on the printed plan), Undo, Redo and Check sit at the right end of the tab bar, and the Properties of the selected PCDU show its type, models, subsystem, library device, requirement, part number, supplier, power and notes](images/system-highlight.png)

To see one kind of link, for example the power tree:

1. Choose **Diagram > Highlight** (`Alt+G`) and tick an interface type, for example `power`, or choose **Not built yet**, **Harness kind > Bench**, **A field left empty**, **Redundant pairs**, **Across the boundary of…**, **Requirement ID…** or **Changed since…**.
2. Read the count in the head of the tab, for example *Highlight: power, 8 of 16 links*.
3. Choose **Diagram > Highlight > Nothing**, or press Esc on the canvas with nothing selected, to see the whole diagram again.

The flatsat example shows each of them: the subsystem AOCS is folded, `Power [W]` is an own field of its units and of its power links, the battery line and the solar array input to the PCDU are a redundant pair, and its interface types list the lines they must carry. See [Draw and edit on the System tab](BLOCKS_FORMAT.md#draw-and-edit-on-the-system-tab).

### Agree the interfaces with another team

The interfaces that two teams agree (the platform and the payload, a unit supplier and the integrator) are the links that cross the edge of one subsystem: one block inside it and one outside. A link from a block deep inside it crosses it too, which a list made by hand easily misses.

1. On the System tab, choose **Diagram > Highlight > Across the boundary of…** and pick the subsystem in the list, for example `Payload`, then push Enter (or right-click its frame; with one frame selected it takes that one). The links across it and the blocks at their ends stay as they are, the rest is faint, and the frame of the subsystem is drawn with a thick line in the accent colour. The head counts them: *Highlight: across the boundary of Payload, 2 of 16 links*.
2. **Diagram > Export picture…** offers the picture of just that part for the meeting with the other team.
3. Give them the list: **Diagram > Export list…** (`.ods`) and **File > Project report…** add one sheet *Boundary Payload* per subsystem that a link crosses, with each link's interface type, the block inside and the block outside, the lines, the requirements and the harnesses that build it.

On the command line:

```
harness-design-studio blocks list harnesses --boundary Payload
harness-design-studio blocks list harnesses --boundary Payload --export payload-icd.ods
```

![The System tab with the flatsat example and Highlight set to Across the boundary of Payload: the frame Payload has a thick blue outline, the 28 V power link from the PCDU and the SpaceWire link from the OBC to the camera inside it stay as they are, every other link and block is faint, and the Highlight button is pressed and the status bar says Highlight: across the boundary of Payload, 2 of 16 links, while the short head line says Saved, the problems, the links built, the tests and the values to fill in; the diagram opens at 75 %, so the right edge of the camera and the bottom row of the EGSE bench are reached by scrolling](images/system-boundary.png)

See [Interfaces across a subsystem boundary](BLOCKS_FORMAT.md#interfaces-across-a-subsystem-boundary).

### Redundant pairs, lines and link sums

Three checks of the plan come from what your team writes, never from values built into the tool, and the free pins come from your library:

- **Redundant pairs.** Select the nominal and the redundant link (Ctrl+click, or Tab, Ctrl+Space, Tab) and choose **Diagram > Link > Mark as redundant pair** (or pick the partner in **Redundant with** in the Properties). **Check** then warns `redundant-shared` when both links of one model are built in one harness or pass one box connector, so a single cable cut or connector fault cannot take both. **Add copies…** can mark the copied links of a redundant unit at once. See [Redundant pairs](BLOCKS_FORMAT.md#redundant-pairs).
- **The lines a link must carry.** In **Diagram > Types of the project…**, *Interface types*, **Edit…**, type the lines of a type in **Lines it must carry**, for example `TX+, TX-, RX+, RX-, GND` for your RS422 type (`types lines` on the command line). **Check** compares each harness that builds such a link with them, by the signal names of its wires and the naming styles of `config/naming.json`, and warns `link-line-missing` with the lines it did not find. The side panel of the link lists the lines per harness. See [Lines a link must carry](BLOCKS_FORMAT.md#lines-a-link-must-carry).
- **Free pins.** The side panel of a block shows a row **Free pins** with one line per connector of its library device, counted over all harnesses of the folder: *J1 · 7 of 9 pins free: 2, 4 to 9*. An unwired pin with the library role `spare` counts as free and is named; a pin wired as a spare is not free and reads as a spare wire with its far end (*0 of 9 pins free, 1 spare wire (9 → CAMERA_J2:1 (CAMERA J2))*); *pins not known* when the library does not give the pins of the connector, and *not counted: W103.yml …* while a harness of the folder cannot be read. Use it before you promise a late signal on a unit connector; the sheet *Free pins* of the project report names the harnesses on each connector. See [Free pins of each box connector](CLI.md#free-pins-of-each-box-connector).
- **Pins of a device.** At the bench, to learn where a pin of a unit goes, right-click its block and choose **Pins of OBC…** (also **Diagram > Port > Pins of device…**, named for the selected block, and the button under *Free pins* in the side panel). The window lists every pin of each connector of the device, one row per pin and harness: connector, pin, signal, harness (with its kind), wire and far end, with the splices, joints and the harnesses passed through inline pairs (*OBC_J5:1 (OBC J5) via W205.yml*), or *free*, *spare* or *pins not known*. Type in the filter to narrow the rows (`J4`, `CAN`); Up and Down choose a row. Enter or a double click opens the harness on the Harness tab with the wire of the pin selected, and the window stays open for the next pin. **Export…** writes the rows shown to a `.ods`, `.csv` or `.tsv` file for the unit team or the bench; with a filter only those rows are written, and the title line of the `.ods`, the line under the list and the file name suggested (`OBC-J4-pins.ods`) say so (`Pins of OBC (flatsat): 9 of 66 rows, only the connector J4`). A filter that is a connector name of the device (`J4`) lists that connector only; type `any J4` to find it in every column, far ends included. A `.csv` or `.tsv` starts with its heading row. The window only reads the files; while a harness of the folder cannot be read it lists nothing, because a list without that harness could call a used pin free.
- **Link sums.** A number field of an interface type with **Add it up over the links of each block** (for example `Power [W]` of the type `power`) gives each block a row **Link sums** in its side panel: what it delivers and what it receives over its links (*Power: from PCDU at least 30.7 W over 5 links*). The block list and the project report have a sheet *Link sums*. See [Your own fields](BLOCKS_FORMAT.md#your-own-fields).

![The System tab with the flatsat example and Highlight set to the harness kind Bench: the status bar says Highlight: harness kind Bench, 6 of 16 links; the bench links from the solar array simulator, the breakout box, the RF tester, the SCOE and the JTAG probe stay as they are and the flight links are faint; the OBC is selected, and its side panel shows Interfaces, Link sums, the row Free pins with one line per connector, such as J1 · 7 of 9 pins free: 2, 4 to 9 and J4 · 0 of 9 pins free, and the button Pins of OBC… under it](images/system-free-pins.png)

![The window Pins of OBC of the flatsat example: the line OBC: 6 connectors, 66 pins: 33 wired, 33 free, the filter box, and the list with the columns Connector, Pin, Signal, Harness, Wire, Far end and Notes, where pin 1 of DBG carries JTAG_TCK in W206.yml OBC_DBG (Bench) on wire W1:1 to JTAG-PROBE_J1:4, pin 8 goes via the splice SP1 to three pins of the probe, on two lines of the Far end column, the unused pins read free, and the buttons Open harness, Export… and Close](images/device-pins.png)

### Bring back a list changed in a spreadsheet

Systems engineers often review the unit and interface lists in a spreadsheet. **Diagram > Export list…** writes them (`.ods` or `.csv`); change names, types, models, requirement IDs or own fields there, then choose **Diagram > Import list…** and pick the file. The window lists every change first (added, changed, renamed, what stays, each row or cell it could not read, and the harnesses that build a link that moves), and **Import** writes it as one undo step, with a `.bak` copy. Nothing is removed unless you tick it, and subsystems are never removed. When the list renames a block that harness sidecars name, **Rename and change the sidecars too** renames it there too, in the same undo step. On the command line: `harness-design-studio blocks import-list interfaces.ods harnesses --dry-run`. See [Import a changed list](BLOCKS_FORMAT.md#import-a-changed-list).

### See what the harnesses implement

Click **Check** (`Ctrl+R`) on the System tab, or type:

```
harness-design-studio blocks verify harnesses
```

For each planned interface, you see per model which harness implements it, with the box connectors at both ends, or that it is still open: `IF-1  OBC - Payload: RS422 data nominal (data): FM: W101.yml (OBC J2 - Payload J1); EM: open`. A harness implements an interface when it names the interface id in its sidecar (`harness.implements`, see below), or else when its end connectors mate the two devices and name the interface (`interface` in the connector sidecar); its kind (`harness.kind`) is the model. A harness link that the diagram does not plan, or a device that is not in the diagram, is a warning. See [Harnesses against the diagram](BLOCKS_FORMAT.md#harnesses-against-the-diagram).

#### See the pins of one link

The pin table of one interface, as the harnesses build it, is what a systems engineer sends to the unit supplier and what the bench checks a mate against. Do not copy it from the pins of the two devices: a pin that only one harness of the link carries, or a line of the type that no wire carries, is easily left out. Let the Workbench list it:

1. On the System tab, select the link, for example `IF-8` from the OBC to the TRX (click it, or press Tab until it is selected).
2. Choose **Diagram > Link > Pins of link…** (`Alt+G` opens **Diagram**). The right-click menu of the link has the same entry, and the **Properties** of the link have the button **Pins of IF-8…**. **Edit > Go to…** (`Ctrl+P`) finds it too: type `IF-8 pins` and push Enter.
3. The window **Pins of IF-8…** names the link and its state in the first line (`IF-8 (OBC ↔ TRX, RS422 TM/TC), type data: Flatsat: 5 pin pairs, 5 wires in W105, every line of the type carried.`). Under it, each model that the link needs (`Flatsat`, `EM`, `FM`, or `any` for a link to an EGSE, GSE or facility block) has a line of its own, and under that comes one row for each pair of box pins that a wire of a harness of that model joins: the connector and pin at the first block, the signal, the line of the interface type that the wire carries, the connector and pin at the second block, the harness with its kind, the wire and the notes. The headings name the two blocks (`OBC connector`, `TRX pin`, `Signal (OBC / TRX)`).
4. Read the rows that need you: `missing` is a line of the type (**Lines it must carry**, see [Redundant pairs, lines and link sums](#redundant-pairs-lines-and-link-sums)) that no wire of the harness carries, `other` is a wire that carries none of them (the supply wire of a power link, for example), `no wire yet` is a harness that names the link but has no wire between the two blocks, `problem` is a harness that names the link but does not mate its blocks as the diagram names them (the notes say what the check found, for example `did you mean CAMERA?`), and `open` is a model that no harness builds yet. A signal that the two ends name differently reads `TC_TX+ / TC_RX+`: the name at the first block, then the name at the second, as the heading says. The line is the one at the first block. A wire with a finding of the rules of a wire (a power pin on a return, two inputs joined, names that do not belong together) names the rules in the notes (`Check: power-return-short`), and the line of its model counts those rows (`2 rows with rule findings (see Check)`): a crossed power and return pair looks like two clean rows otherwise. A link through an inline pair lists every harness of the chain, and a splice is named in the notes (`via S1`).
5. Type in the filter to narrow the rows (`GND`, `J3`, `W105`); Up and Down choose a row. Enter or a double click opens the harness of the row on the Harness tab with its wire selected, and the window stays open for the next row.
6. Click **Export…** to write the rows shown to a `.ods`, `.csv` or `.tsv` file for the unit supplier or the bench. With a filter, only those rows are written, and the title line of the file and the file name say so (`IF-8-GND-pins.ods`).

![The window Pins of IF-8 of the flatsat example: the line IF-8 (OBC ↔ TRX, RS422 TM/TC), type data: Flatsat: 5 pin pairs, 5 wires in W105, every line of the type carried, the filter box, the line of the model Flatsat and five rows with the columns OBC connector, OBC pin, Signal (OBC / TRX), Line, TRX connector, TRX pin, Harness, Wire and Notes, where pin 1 of J3 carries TC_TX+ / TC_RX+ on the line TX+ to pin 3 of J2 in W105.yml (Flatsat) on wire C1:1, and the buttons Open harness, Export… and Close](images/link-pins.png)

The window only reads the files, and it follows a harness that you save: on a big project it reads again in the background, and until it is done a line under the list says *A harness changed: reading the pins again. The rows above may be old.* The Workbench answers your keys meanwhile. While a harness of the folder cannot be read, it lists the rows of the others and names that harness in the first line (*Not counted, it cannot be read: W103.yml … A pin that it carries is missing here.*), and the title line of an exported file names it too. While the block diagram has errors, it lists nothing and says why. On the command line it is `wires --project harnesses --link IF-8` (see [List the pins of a link](#list-the-pins-of-a-link)).

### Rename a signal of the project

When an ICD revision renames a signal (`+BAT` becomes `+28V_BAT`), rename it in every harness of the project in one step, so that no harness of a chain keeps the old name:

```
harness-design-studio rename-signal +BAT +28V_BAT --project harnesses --dry-run
harness-design-studio rename-signal +BAT +28V_BAT --project harnesses
```

`--dry-run` lists each pin label and wire label that changes, harness by harness, the labels that differ only in case (left as they are), the labels of other harnesses that already carry the new name (the two become one signal: right for a chain, wrong for two feeds), and the config files and library entries that name the signal (change them there). Without it, every harness that changes is written as one step, each with its `.bak`, and only the label words change in each file. Nothing is renamed when the new name is already a signal of a harness that holds the old one, or when Graphviz cannot draw it (`RTN & GND`, see *Texts with &, < or >* in Part A): the command says what to type instead, writes nothing and gives code `2`. In the Workbench it is **Edit > Rename signal…** (see [Give the pins their signals](#give-the-pins-their-signals)). See [rename-signal](CLI.md#harness-design-studio-rename-signal).

To rename it in the Workbench, also by keyboard:

1. Choose **Edit > Rename signal…** (`Alt+E` opens **Edit**). A selected pin or wire fills in **Old name**; else type the old name there, for example `+BAT`, and press Tab.
2. Type the new name in **New name**, for example `+28V_BAT`, and push Enter (**List places**). The list names each pin label and wire label that changes, harness by harness, and the window counts them (`+BAT -> +28V_BAT: 4 labels in 2 harnesses`); under *Named elsewhere, not changed* come the library entries and config files that still name the signal: change them there. On a big project the list takes some seconds: the window says *Listing the places of +BAT…* once, a quiet line under it follows the work (*Reading harness 12 of 150…*, *Reading the test plans…*), and **List places** and **Rename** stay greyed until the list is there. The fields stay open; when you type over a name while it lists, the window says *The names changed since the list: List places again, then Rename.*
3. Read the list, then Tab to **Rename** and press Space. Every harness that changes is written as one step, each with its `.bak`. The window says *Renaming +BAT to +28V_BAT…*, and the quiet line reads each harness again before it writes (*Reading harness 12 of 150 again before writing…*). When a harness changed since the list, nothing is written and the window says *The project changed since the list. The list is new now: check it, then Rename again.* The window can be closed while it renames: the rename goes on, and the status bar of the Workbench says how it ended (*Renamed +BAT to +28V_BAT in W101.yml, W201.yml.*). You can go on working while it renames. When you close the open harness or open another one meanwhile, the harness that was open is renamed in its file at the end, with its `.bak`, and the window says so (*W202 was closed while the rename ran: its file was renamed too, with its .bak.*). When its file changed in the meantime (you saved or discarded a change at the close), it is left as it is and the window names it as keeping the old name: open it, then **List places** and **Rename** again, so that the chain has one name. *Renamed … in* names only the harnesses that hold the new name.

### See what changed since a baseline

When the diagram is in Git and the baseline has a tag (for example `v2`), list what changed in the plan since then, for a change request or a review board:

```
harness-design-studio blocks diff harnesses --since v2 --export changes.ods
```

You see the blocks, subsystems and interfaces added, removed or changed, field by field (`models: FM, EM -> FM, EM, QM`). A block that you renamed (its links still end on it) is one change, `renamed: OBC -> OBC-B`, with the fields you changed with it, not a removed and an added block. Moving a box on the canvas is not a change. See [Changes since a revision](BLOCKS_FORMAT.md#changes-since-a-revision).

To see the changes on the diagram itself and give them to the review board:

1. Choose **Diagram > Highlight > Changed since…** on the System tab and pick the tag (the latest comes first), for example `v2`: what was added or changed stays, the rest goes faint, and the head names what was renamed and what was removed.
2. Choose **Diagram > Export picture with changes marked…**. Choose *PDF for a review, A3 landscape* (or A4), keep the name it offers (`system.blocks.changes-since-v2.pdf`) and save. The PDF has the changes outlined and a legend line under the title; the message says how high its smallest text prints.

On the command line it is `blocks export harnesses --pdf --mark-changes v2`. It writes `system.blocks.changes-since-v2.pdf` (without `--pdf`, `system.blocks.changes-since-v2.svg` and `.png`), so the plain picture `system.blocks.pdf` stays as it is. With **Changed since…** on, **Export picture…** offers the highlighted picture too: the changes outlined and the rest faint (`blocks export harnesses --pdf --highlight changed:v2`); the whole diagram carries no marks.

To list the changes of the whole project, the harnesses with the diagram:

1. Choose **File > Changes in the project since…** (`Alt+F` opens **File**). The project folder is that of the System tab, or of the open harness.
2. Press Tab twice to **Since** (the first Tab goes to **Choose…** beside the folder): it holds the newest tag. Pick another with the arrow keys, or type a branch or a commit, and push Enter (**List changes**). The window counts the harnesses added, removed, renamed, changed and unchanged, and the line *Without a new change register row* names the changed harnesses that have no new row (`W202.yml, W203.yml`), so that the change board sees them. On a big project the list takes some seconds: a quiet line says what is read (*Reading harness 12 of 150…*, *Reading REV-A from Git…*, *Comparing…*), and the fields and **List changes** stay greyed until the list is there. When you change the folder or **Since** afterwards, the list greys until you list again.
3. Read the list: the harnesses added, removed, renamed and changed, with each field that changed, the changes of the block diagram and the change register rows added since the tag. A harness that cannot be read is named and the rest is still listed.
4. Tab to **Export…** and press Space to write the list to `.ods`, `.csv` or `.txt` for a review board, a delivery note to the bench or a change note. The window only reads.

The window needs Git, which Windows does not have by default. Without it, the window says *Git is not installed* when you list. If you install Git (Git for Windows) while the Workbench runs, close the Workbench and start it again: a running program keeps the PATH that it started with. When you open the window again, it reads the tags again and shows no old message.

![File > Changes in the project since… of a flatsat copy in Git with the tag REV-A: the project folder, Since REV-A, the line 0 added, 0 removed, 0 renamed, 3 changed, 11 unchanged and Without a new change register row: W202.yml, W203.yml, and the list, which starts with Since REV-A:, with the moved wire W1:3 of W201.yml from PCDU_J7:3 to PCDU_J7:4 and its new change register row SV003, then the renamed pin label of W202.yml, above the buttons Export…, List changes and Close](images/project-changes.png)

On the command line:

```
harness-design-studio diff --project harnesses --rev v2
harness-design-studio diff --project harnesses --rev v2 --export changes-since-v2.ods
```

See [What changed in the project since a revision](CLI.md#what-changed-in-the-project-since-a-revision).

To compare the open harness with another file of it, such as a copy that came back from the cable maker or a colleague, choose **File > Compare with file…** and choose the file. The window lists each connector, pin, cable, wire and sidecar record that was added (only in the other file), removed (only in the open harness) or changed, field by field. It compares what you see, with the unsaved changes, and lists again after an edit. **Show** selects the row on the canvas, **Copy** gives the report of `harness-design-studio diff W204.yml returned/W204.yml`. The window only reads. The file dialog offers `.yml` files. A sidecar (`W204.meta.yaml`), the block diagram `system.blocks.yaml` or another file that holds no harness is refused with the reason (*The comparison cannot run: W204.meta.yaml is the sidecar of a harness: choose the .yml file of a harness.*).

### Propose harnesses for the links not built yet

When several links are not built yet, let HDS propose which of them go together into one harness (see [Propose harnesses](BLOCKS_FORMAT.md#propose-harnesses)). The proposal opens beside the diagram, in the place of the Properties, so that you see the links it groups. It writes nothing until you create the harnesses.

![The System tab with the flatsat example before any harness is made: the canvas at the left shows every link dashed as not built yet, with the two 28 V power links of the first row selected; in the place of the Properties the panel Propose harnesses for hds-example-flatsat-plan with the goals of the team ticked in their order (Power and signals apart, One link type per harness, At most N plugs per harness, Fewest harnesses), For model, First name W101, Most plugs per harness 4, Same harnesses for every model and Source of the team goals (the made-up team meeting of the example), the order said in words, then the proposal table with the rows W101 to W105 in sight, each with its kind Flatsat, its links, its plugs and why its links are together (W101: IF-1 and IF-2 both pass PCDU J2), the score line 12 harnesses; Power and signals apart: met, and the buttons Create 12, Change…, Compare…, Export… and Close](images/propose-panel.png)

To propose and create them, also by keyboard:

1. On the **System** tab press `Alt+G` (**Diagram**), type `propose` and push Enter (**Propose harnesses…**). The panel opens beside the canvas. The focus is in **Goals**: the goals of the team (`config/proposal.json`) are ticked in their order, and the line under the list says so.
2. Press Down or Up to a goal and Space to tick or untick it: a goal you tick goes below the goals ticked before it. `Ctrl+Up` and `Ctrl+Down` move the selected goal; the first counts most. The line under the list says the order in words.
3. Read the score under the proposal. A goal that is *met as far as known* names each link it could not judge and why, for example *not judged: IF-19 (discrete): no category, and a box connector to choose or to fill in*: give the type a category (see [Add your own types](#add-your-own-types)) or choose the box connector. **Built already, left as it is** names the links that have a harness.
4. Read the rows: each gives the harness name, its links, its plugs and **Why and notes** (*together: for fewer harnesses (all at GPS, OBC)*). The canvas selects the links of the row you are on, so that you see them in the diagram. A box connector that HDS cannot tell is under **Box connectors to choose**: Tab to its list and press Down to choose one, or leave *(choose)* for a connector to fill in. `Esc` goes to the canvas and keeps the panel; **Diagram > Propose harnesses…** brings the focus back to the goals.
5. Press `Alt+C` (**Create n**; Enter never creates). While box connectors are still to choose, it asks first: push Enter (**Yes**) to write those ends as connectors to fill in. Each ticked row becomes a harness file with its end connectors, `harness.kind` and `harness.implements`, and no wires. The proposal stays in the panel, with a line that names the harnesses created from it.
6. Press `Alt+X` (**Export…**), type the file name `proposal.txt` and push Enter: the file keeps the goal order, the harnesses with why their links are together, the score and the harnesses created, for the review. Press `Alt+O` (**Close**) to bring the Properties back; the next **Propose harnesses…** starts from the same goals. To name a link while the panel is open, select it and press Enter: the Properties show, the panel stays open behind them, and **Diagram > Propose harnesses…** brings it back.

### Build the harnesses from the diagram (AIT)

The AIT engineer gets the map and connects the dots:

![The System tab with the flatsat example: every link solid with its harness name, the box connectors as ports on the block edges, Undo, Redo and Check at the right end of the tab bar, the short head line with the state, the diagram toolbar, the Properties and, after Fit to window, the legend under the drawing](images/system-tab.png)

1. Click **Block diagram…** on the start card and choose the project folder (or open one of its harnesses). The **System** tab shows the block diagram: a line with its harness is solid and names it, a line without one is grey and dashed (*not built yet*), a problem is magenta. Choose one model under **Show** (`FM`, `EM`, ...) to see what is left for it.
2. Double-click a grey line (or drag from a port of one device to the other device): the window **New harness from the block diagram** asks the **Harness kind (model)** and, under **End at** *block*, the library connectors of each end. A block without a library device gets one connector named after it, with one pin for each line of the link type, named after its line (**Lines it must carry**, see [Redundant pairs, lines and link sums](#redundant-pairs-lines-and-link-sums); one unnamed pin when the type lists none): the field **Pins of** *block* shows them (`1-5`), and you can type others as in **Add connector** (`1-8`, `A, B, GND`). A pin typed as a line (`TX+`) gets that line, the other lines go in order to the other pins, and a pin left over stays unnamed. The connectors of a library device keep the pin names of the library. Click **Create**. The Workbench opens a new harness with only its end connectors, the kind and `harness.implements`. The connectors of the block where the link starts have **Plan side** *near* and stand on the left, those of the block where it ends *far*, on the right, so the plan, the connection overview and **Arrange blocks** use the same ends. To give a connector more pins later, click **+ pin** on its block or type the count in **Pins** in the Inspector (see [Edit pins, cables and shields](#edit-pins-cables-and-shields)). For several interfaces in one harness, Ctrl+click them and click **New harness…**. For a harness per link at the start of AIT (30 links waiting), choose **Diagram > New harnesses…**: every link not built yet for the model is ticked, each gets its own file with the next free name, and links already built stay unticked with their harness named. In a folder with no numbered harness yet, type the **First name** (for example `W101`): the other new harnesses take the next numbers, each beside its link. To let HDS propose which links share a harness, choose **Diagram > Propose harnesses…**, tick what *optimal* means for you (fewest harnesses, power and signals apart, at most N plugs, one link type, inside one subsystem) and put the goals in order: the first counts most (see [Propose harnesses](BLOCKS_FORMAT.md#propose-harnesses)). A double-click on a solid line opens its harness.
3. Add the cable and the wires, as in Part A, and save it in the project folder. The diagram shows the new harness on its lines, with a yellow halo on the canvas while it is open.
4. A harness that you built before: open it, select its interfaces in the diagram and click **Diagram > Implement in open harness**. In the Inspector of the harness, **Implements** lists them and **Show in block diagram** goes back to the diagram.
5. Harnesses that are tied to their links only by names (the interface names of their connectors) lose the tie when a name changes on one side. **Check** on the System tab lists them and offers **Tie by id…**: it writes the ids of their links into their sidecars, as one undo step with a `.bak` per file (`blocks verify harnesses --tie --dry-run` shows the list first). A harness that the names do not tie without doubt is listed with the reason and left as it is.

The rule `interface-tie` of the rule report checks each tie: the harness mates both blocks, its kind is a model of both, and no other harness of the same kind implements the interface. An error blocks the release (`drc --release`). See [Implements](META_FORMAT.md#implements).

### Export every harness of the project

Before a delivery or a review:

1. Click **File > Export project…**. The harnesses whose outputs are not current are ticked.
2. Tick **PDF for print**, **Connection overview (PDF)** and **Label list (.csv)** under the list when the bench needs them. The harnesses whose last export did not write that file are ticked too. After the export, the box names the label list of each harness with its count and, under its line, the labels it left out and a label list of an earlier export left in the folder, as **File > Export…** does. A harness with such an old list (or an old PDF) beside its outputs is not called current until you delete it or export it with the tick.
3. Click **Export** (it names how many).
4. Read the line under the list and its ticks: it says that all outputs are current only when they all are, and the box under it names each harness.

![The window Export project with a copy of the flatsat example exported before with the PDF for print: the project folder, the list of the 14 harnesses with the columns Harness, Outputs, Output folder and Why, W105.yml stale because it changed since the export, W203.yml current and not ticked because its last export wrote the overview too, the 12 other current harnesses ticked with the reason its last export wrote no connection overview, the tick PDF for print off and the tick Connection overview (PDF) on, each with its paper A3, the tick Label list (.csv) off, the line 1 of 14 harnesses is not current and is ticked, 12 current harnesses are ticked too, and the buttons Export 13 harnesses and Close](images/export-project.png)

The window lists the harnesses of the project folder (the folder of the System tab, else the folder of the open harness, or choose one) with the state of their outputs: `current`, `stale`, `missing`, `modified` or `not exported`, from the provenance file of their last export, and why. The harnesses that are not current are ticked; a row whose export will stop to ask (outputs changed by hand, or a plan with written test results) has a warning mark, and *(project folder)* stands for outputs next to the harness. The window opens as high as its list needs, up to two thirds of the screen. The keyboard focus is in the list when the window opens and again when the list has been read (after you typed a folder, it goes back to the folder field). While it reads the folder, the line under the ticks says *Reading the harnesses of …* and **Export** names no count yet. Tick or untick, then click **Export** (it names how many): each ticked harness is exported as **File > Export…** does, into the folder of its last export. The line under the ticks counts what happened (*Exported 2 of 14 harnesses; 12 not chosen.*) and says how many still need an export after the list is read again; the box under it names each harness: what was written, what was current and skipped, and what failed. A harness that is open with changes that are not saved is not exported and is named: save it first. The window looks at that again at **Export** and when you come back to it, so an edit made in the Workbench while the window is open is never exported from the old file. The line under the ticks says that all outputs are current only when they all are; otherwise it counts them (*The outputs of 13 of 15 harnesses are current.*) and names the harnesses that cannot be read and the one with unsaved changes. Under the list are the ticks **PDF for print** and **Connection overview (PDF)**, each with its paper, as in the **Export** window (the papers are the same remembered choices; the overview tick is off when the window opens). When you tick one, the harnesses whose outputs are current but whose last export did not write that PDF are ticked too, and **Why** says so (*its last export wrote no connection overview*), so the folder you send never lacks it; untick the PDF and those rows are unticked again, while your own ticks stay. A row ticked for a PDF that you untick stays unticked when you change the other PDF tick, until the list is read again. A harness whose plan holds written test results and did not change keeps its plan as people filled it in: an export that only adds the overview does not write that plan again, so the plan does not name the overview PDF. **Why** says so while the overview is ticked (*its filled plan is kept as it is and will not name the overview*), and the line of the harness in the box after the export says *the kept plan does not name the overview W201.overview.pdf: hand the overview to the bench with the plan*; tell the bench that the overview is beside the plan. Before the export replaces an output that was changed by hand or a plan with written test results, one question names those files: **Replace and keep copies** (a filled-in plan is kept as `<name>.results-<date>.ods`), **Export the others** or **Cancel**. The command line does the same with `harness-design-studio export --project DIR`.

While the export runs, **Stop** stands beside **Close**. It finishes the harnesses that are being exported (none is left half written) and starts no other; closing the window does the same. The box then names each harness that was not exported (*W107.yml: not exported, stopped before its turn*), and the line counts them (*5 not exported, stopped*). Only one export writes into a folder at a time: while another window or command exports into it, **Export** says *The export stopped: Another export writes into … now*, and writes nothing. A harness whose export failed in a step is not called current afterwards: it reads *not exported* until it is exported again (see [Export every harness of a folder](CLI.md#export-every-harness-of-a-folder)).

### Write the project report

1. Click **File > Project report…**.
2. Check the project folder (the folder of the open harness, or choose one).
3. Click **Write report…** and choose where to save.
4. Wait for the line *Wrote …*. On a big project the report takes most of a minute: the line under *Reading the harnesses of …* says what it reads now (*Checking harness 12 of 150…*, *Counting the values to fill in: harness 40 of 150…*, then *Writing the .ods file…*). A screen reader says the first line once, not each harness. Meanwhile the button reads *Writing…* and is greyed, and the folder cannot be changed.

The Workbench writes one `.ods` file on all harnesses of the folder, the same tables that the command line writes one by one:

- *Report*: one line per part (how many harnesses have release blockers, how many interfaces, the requirement trace, the planned interfaces that are done or open) and what each sheet holds;
- *Status*: the rules, release blockers, outputs, test results, mass and your own harness fields of each harness (`drc --project`);
- *Test results*: each *Result* text written in the plans of the harnesses, with its count (the tool counts, it does not judge; with your team's words of `plan.json` `result_words`, the column *Counts as* says passed, failed or other for each text), when a plan holds a written result;
- *Retest*: for every harness of the folder, the tests to repeat since the filled-in plan of its last export, as `plan --retest --project DIR` lists them: the new, changed, gone and unchanged tests and the plan read, `plan up to date` or `no plan with results`, so that a harness that mates a reworked box connector is not forgotten (nothing is carried over), when a plan holds a written result;
- *Interfaces*, *Devices* and *Connections*: the interfaces between devices, the box pins and the connection list (`wires --project`);
- *Mate* and *Chain test*: the safe-to-mate sheet of every box connector and the end-to-end tests of the nets through inline pairs (`wires --project`), with the cells for your values left empty;
- *To fill in*: the values still to fill in of the harnesses, as `drc --project DIR --to-fill-in` lists them: the cells of the plans that read `to fill in`, one row per harness, sheet and column, with the items, what waits on them and where each is filled in, and the rules not checked for a missing value. It is a plain list: it suggests no value and blocks nothing. The head of the System tab counts the same values (`359 values to fill in`; its tooltip says where the list is) while it shows the status of the links; while it counts, it says `values to fill in: counting (40 of 150)`, so an empty place is never read as none;
- *Free pins*: the pins of each box connector that no wire of any harness reaches, as runs (`2, 4 to 9`), with the harnesses on it, spare pins named and `pins not known` where the library does not give the pins (`wires --project`);
- *Parts*: the part numbers of all harnesses, added up from their WireViz bills of materials, with the harnesses, the harness kinds, *at least* when a cable has no length, and *Generic* (`wires --project DIR --parts parts.ods`; no spare factor);
- *Trace matrix*: the requirement IDs of the sidecars and of the blocks and interfaces of `system.blocks.yaml` (`wires --project DIR --trace trace.ods`), when an item names one or the project has `config/requirements.csv`;
- *Planned interfaces* and *Diagram findings*: the harnesses against `system.blocks.yaml` (`blocks verify`), with the box connectors at both ends of each built link, when the folder has a block diagram without errors; *Diagram findings* only when `blocks verify` finds something that does not match;
- *Boundary …*: one sheet per subsystem that a link crosses (*Boundary Payload*), the links with one block inside it and one outside, with their lines, requirements and the harnesses that build them: the interfaces to agree with the other teams (`blocks list --boundary NAME`);
- *Block fields*, *Interface fields*, *Field sums* and *Link sums*: the own fields of the blocks and links and their sums (`blocks list`), when the diagram has own fields.

The report reads the saved files and the `config/` folder of the project folder. A harness that cannot be read is a row of *Status* with its problem; the sheets that need every harness are then left out, and *Report* says why. The report changes no harness.

## Part D: make the tool fit your team

Harness Design Studio ships names as defaults, not as closed lists: the block types, the models, the interface types, the harness kinds, the pin terminations and the pigtail colour codes. Your project adds its own, renames them and removes them later, and a team saves its whole config folder as a standard for the next project. The tool never adds engineering values for you: the types hold names and colours only.

### Add your own types

1. Select **Design > Types of the project…** (on the System tab also **Diagram > Types of the project…**). The window names the file that holds the types: `config/types.json` of the config folder.
2. Choose the **Section**: *Block types*, *Models*, *Interface types*, *Harness kinds*, *Pin terminations* or *Pigtail colour codes*. The table shows the shipped names and your own, with their text, colour and whether they are hidden.
3. Click **Add…**. Type the **Name in the files**, for example `PFM` (a model), `lab` (a block type), `optical` (an interface type), `Vibration` (a harness kind) or `IDC` (a pin termination), and the **Text** that a person reads. A block type can have models (one harness per common model, as a flight unit); a termination is crimped or not (the harness plan then shows the crimp tool of the contact, or none); a harness kind can take a box connector alone (**Takes a box connector alone**: two harnesses of that kind on one box connector then give a warning). A block type and an interface type have a **Colour**: give it as `#rrggbb`, or leave it empty for a colour of its own. A block type also has a **Border colour**; an interface type has a **Line width** (above 0, at most 12) and **Dashes** (dash and gap lengths, such as `6 3`; `solid` for a solid line; empty: automatic, the pattern of a shipped type or one of its own), and may name the **Lines it must carry** and the **Shield it must have** (an overall shield, or each twisted pair in a shielded cable): each harness that builds a link of the type is then checked for them (see [A shield a link must have](BLOCKS_FORMAT.md#a-shield-a-link-must-have)).
4. Click **Edit…** to change the text, the colour or **Hidden** of a name, also of a shipped one. A hidden name is no longer offered; files that use it still work.
5. A pigtail colour code has its **Colours by pin**, pin 1 first (`BK BN RD …`; `WHBKBN` is white with black and brown stripes), and its **Source**. The shipped `MIL-STD-681` (MIL-STD-681 Table I in order, as Glenair prints it) and `MIL-DTL-83513/3` (note 5: the cavity number minus 1, repeating every 10 pins) give pins 1 to 100; change them, hide them or add the code of your connector maker. See [Pigtail colour codes](#pigtail-colour-codes) below.
6. Above the **Section**, the group **Harness** has **New solder joints start with** and **New splices start with**: type the first letters of the names of new joints or splices, for example `SJ`, and click **Set prefix**. **Fields…** gives the blocks, links or harnesses of the chosen type their own fields (see [Give harnesses your team's own fields](#give-harnesses-your-teams-own-fields)).
7. A block type can have a **Picture**: a battery, a reaction wheel, a computer, a test rack and so on (23 pictures ship with the tool), or an SVG picture of your team (**Add an SVG file…**: it is checked and copied into `config/icons/`). Each block of the type shows the picture in front of its name, on the System tab and in the exported pictures; the name stays the main label. See [Pictures of block types](BLOCKS_FORMAT.md#pictures-of-block-types).

![The window Types of the project: the header Types of the project with one sentence on the shipped names and How this works (F1) at its right, the group Harness with New solder joints start with and New splices start with, each S with Set prefix; the section Block types with the shipped types flight, egse, gse and facility and the columns Name, Text, Has models, Colour, Shipped, Hidden and Fields; and the buttons Add, Edit, Rename, Remove, Fields and Close](images/types.png)

The new names are offered at once: in the **Add** menu and the **Link** box of the System tab, in **File > New…** and the **Harness kind** of the Inspector, in the **Termination** of a pin or a splice, and in the **Pigtail code** of a connector. On the command line:

```
harness-design-studio types add models PFM --name "protoflight model"
harness-design-studio types add terminations IDC --not-crimped
harness-design-studio types add block_types wheel --name "reaction wheel" --models --icon reaction_wheel
harness-design-studio types add colour_codes EX-MAKER-9 --colours "BK BN RD OG YE GN BU VT GY" --source "EXAMPLE data sheet"
harness-design-studio types list
```

A name that a file uses and no list has still works: `blocks check` warns about it (`unknown-type`, `unknown-model`, `unknown-interface-type`; a picture file that is missing or refused: `picture-unusable`), and the design rule `termination-unknown` warns about an unknown pin termination, so a typing mistake shows. See [Your own types](BLOCKS_FORMAT.md#your-own-types).

To mark an interface type as power or signal, also by keyboard:

1. On the **System** tab press `Alt+G` (**Diagram**), type `types` and push Enter (**Types of the project…**).
2. Press Tab until **Section** has the focus (four times) and type `I` (*Interface types*). Press Tab to the table and Down to the type, for example `discrete`.
3. Press Tab twice to **Edit…** and press Space. Press Tab until **Category** has the focus and type `signal` or `power`, as `config/segregation.json` `category_pairs_to_separate` names them (see [The category of a link type](BLOCKS_FORMAT.md#the-category-of-a-link-type)). When that file keeps no category apart, the window says so: **Propose harnesses** then does not use the category.
4. Push Enter (**OK**). The window lists the change of `config/types.json` (`interface_types.discrete.category: (not set) -> "signal"`) and asks: push Enter (**Change**, the default here; `Alt+C` too). The row of the type then shows *category signal*. A rename or a remove asks with **Cancel** as the default, so Enter there changes nothing.

### Rename or remove a type later

Select the name in **Design > Types of the project…** and click **Rename…** or **Remove…**. The window first lists every file that will change, and asks. A rename goes through the whole project folder: `config/types.json`, `system.blocks.yaml`, the `harness.kind` and pin `termination` values of each sidecar, and the kind folder `config/kinds/<KIND>/`. The harness `.yml` files never change. A name that a file still uses is removed only with a name that takes its place. The open harness gets the new name too: when it holds changes that are not saved, the new name goes in under them, so your changes and **Undo** stay, and the status bar says so (*W101.yml: the rename is in your unsaved work too; your edits and Undo stay. Save to keep it.*). A value that you changed yourself keeps your value. Save the block diagram first.

```
harness-design-studio types rename models FM PFM --dry-run
harness-design-studio types remove interface_types rf --replace-with data
```

`--dry-run` prints what would change and writes nothing. See [harness-design-studio types](CLI.md#harness-design-studio-types).

### Pigtail colour codes

A micro-D with a factory pigtail comes with its leads already crimped, each in the colour of its pin by a colour code: the MIL-STD-681 chart of the maker, or for a MIL-DTL-83513/3 part the code of its note 5, which repeats every 10 pins (pin 11 is black again). Pins 1 to 10 are the same in both; from pin 11 on they differ, so check the code on the data sheet of the part. The bench finds a lead by its colour, so the drawing must show that colour.

1. Select the connector. In the Inspector, choose **Pigtail code** `MIL-STD-681` or `MIL-DTL-83513/3` (or a code of your team).
2. Draw the wires as usual. A wire on pin 7 gets colour 7 of the code (`BU`, blue); pin 20 gets `WHBKBN` (white with black and brown stripes), which WireViz draws striped. A colour that you type in the same action stays. The place of a pin in the code is its name read as a whole number; a pin named `A` gets no colour.
3. For the wires that were there before, click **Apply pigtail colours** in the Inspector (or right-click the block). One undo step recolours every wire on the connector; the status line says how many wires changed and which.
4. **Design > Check ECSS rules** warns `pigtail-colour` about a wire whose colour differs: it names the wire, the pin, the colour found, the colour of the code and the code. The *Notes* sheet of the harness plan prints the table of the code (pin and colour in words).

When the bench solders the factory leads to the harness wires at a splice (the wires keep the colours of your team), tick **Pigtail leads spliced** under the Pigtail code. The Check then does not compare the wire colours with the code, **Apply pigtail colours** leaves the wires alone, and the harness sheet of the plan prints the factory colour of each lead in its own column *Pigtail lead* next to the wire colour, so the bench finds the lead by its colour. *Production* and *Cut list* have the same column, the PDF for print lists the leads in a table after the BOM, and *Workmanship* lists the splices of the leads (`pigtail_splice`) with their location to fill in.

To give the length the bench cuts those leads to:

1. Select the connector. In the Inspector, type **Pigtail lead length** with its unit (`150 mm` or `18 in`; a bare number is refused, because millimetres and inches cannot be told apart, and the status bar says why with the name of the field).
2. Save the harness and export it. Every *Pigtail lead* cell of the plan then reads `Brown (BN), 150 mm`, and the pigtail table on the sheet *Notes* lists each connector with its *Lead length*.

Without a length, spliced leads read `to fill in` there, so a lead is not cut by guess. Nothing is worked out from the length.

`wires --import` fills a missing colour from the code too. The code name stays in the sidecar (`connectors.<c>.pigtail`), the colours in the `.yml`. A connector library entry can carry the code, so that a connector added from it brings it. See [Pigtail colour codes](META_FORMAT.md#pigtail-colour-codes).

### Give harnesses your team's own fields

AIT teams keep more about each harness than WireViz has a key for: a serial number, the cable maker, the test house, a drawing number of the customer. Keep them in the sidecar, not in a side spreadsheet where the number of one harness can land on an older copy:

1. Select **Design > Types of the project…** and choose the section *Harness kinds*.
2. Click **Fields…** and add the fields, for example `Serial number`, `Test house` (only for the kinds `FM` and `QM`) and `Mass measured` (unit `g`, *Holds a number*).
3. Click an empty place of the canvas of a harness. The Inspector shows one row per field of the kind of the harness; type the values there. They go into the sidecar as `harness.fields`; the `.yml` never changes.

The status table of `drc --project`, the *Status* sheet of the project report and the *Cover* of the harness plan show one entry per field, with *to fill in* where a value is missing. A rename in **Fields…** takes the values of every sidecar of the folder along. See [Own fields of a harness](META_FORMAT.md#own-fields-of-a-harness).

### Give the connector labels your team's form

The harness plan writes a label for each connector, and the Harness tab shows it as the second line of each block title. Without a `label_format` the label is the one typed in the sidecar, else `MPN [HARNESS:DEVICE:DEVICE CONNECTOR]` and the lines left open on purpose, for example `EX-MD25S-01 [W001:MTQ1:J01]`, or `EX-MD25S-01 [W001:MTQ1:J01] no SGND` when a pin of role `signal_ground` (**Role** in the pin table) has no wire: the MPN is the WireViz `mpn` of the connector (**BOM manufacturer part number** in the Inspector), else the part number of its part in a reviewed `parts.json`. Besides the four named formats (`sidecar`, `harness_device_connector`, `type_harness_device_connector`, `mpn_harness_device_connector`; the Config window lists them with an example text under the value), `label_format` in `config/plan.json` takes a pattern of your own with the fields `{harness}`, `{device}`, `{connector}`, `{id}`, `{type}`, `{label}`, `{mpn}` and `{no}`. `{no}` names the lines that the connector leaves open on purpose: an open pin of role `signal_ground` reads `no SGND` (one short name for all such pins; `plan.label_not_connected_roles` gives other short names or other roles, for example `{"signal_ground": "SGND", "spare": "SPARE"}`, or `{}` for none), and an open pin whose signal `plan.label_not_connected` lists (`["SHIELD"]`) reads `no SHIELD`: type `{mpn} [{harness}:{device}:{connector}] {no}` so that the sleeve says that the line is not connected. In **Design > Config and parts…**, choose the key `plan.label_format`, type for example `{harness}-{device}/{connector}` and click **Set**: a connector of `W001.yml` that mates `MTQ1` `J01` gets the label `W001-MTQ1/J01`. Or type:

```
harness-design-studio config config --set plan.label_format "{harness}-{device}/{connector}"
```

The cover of the harness plan takes your team's document number, release, company and contact from the same file: the keys `plan.cover_document_number`, `plan.cover_release`, `plan.cover_company` and `plan.cover_contact`. They may hold the fields `{harness}`, `{kind}`, `{pn}`, `{revision}` and `{title}`, for example:

```
harness-design-studio config config --set plan.cover_document_number "DOC-{harness}-{revision}"
```

See [plan.json](META_FORMAT.md#planjson).

### Give the bench its workmanship references

The technician reads the harness plan, not a workmanship standard of a hundred pages. `config/workmanship.json` names, for each process, the reference to follow: a chapter of a standard or a work instruction of your team. The harness plan then has the sheet *Workmanship*: the processes that this harness uses (its crimp and solder pins, splices, joints, shields, sleeving, stripping, and always harness identification, connector mating and test), each with its reference, and the short review list of the splices and joints (once, naming them all) with an empty column *Done*. A connector whose wired pins have no termination gets the row `connector termination` with `to fill in`, and the heading of each splice and joint gives its count of wires, with `joint-wire-count not checked` while your team has set no `max_wires_per_joint`. The location of each splice and joint reads `to fill in`: WireViz holds no place along the harness, and a splice without a type or a place is a known cause of rework.

To start from NASA-STD-8739.4A (with Change 4), write its profile and review it:

1. Select **Design > Config and parts…**, choose `nasa-std-8739.4a` in the list next to **Write profile** and click **Write profile**. The file gets the chapter numbers and short titles of each process, the review list of the design practice for splices (7.2.32 to 7.2.41) and `max_shield_wires_per_splice` 4 (11.3.2). It copies no text of the standard.
2. Add the references of your own processes: choose the key `workmanship.references.crimp` (or `workmanship.references` for all of them as JSON), type the value and click **Set**. A termination of your project, such as `ferrule`, needs its own reference.
3. When the file fits, choose `workmanship.placeholder`, type `false` and click **Set**.

On the command line:

```
harness-design-studio config config --apply-profile nasa-std-8739.4a
harness-design-studio config config --set workmanship.references.ferrule "EXAMPLE WI-07 ferrules"
harness-design-studio config config --apply-profile nasa-std-8739.4a --reviewed
```

Two rules use the file: `joint-wire-count` warns about a splice or joint with more wires than `max_wires_per_joint` (your team's number; the standard gives none), and `shield-splice-count` about more cable shields on one splice than `max_shield_wires_per_splice`. The rule `splice-undefined` warns about a splice or joint without a termination type, with or without the file. See [workmanship.json](META_FORMAT.md#workmanshipjson) and [The opt-in profile](ECSS_RULES.md#the-opt-in-profile).

### Save and apply a team standard

When a config folder fits your team (its rule values, parts, types, kind folders and library settings), save it as a standard and start each new project from it:

1. Select **Design > Team standards…**. The window shows the standards folder. Click **Change folder…** to choose the folder of your team, for example on a shared drive or in a Git working copy. **Edit > Preferences…** shows and changes the same folder.
2. Click **Save this config as standard…**. Type a **Name**, a **Version** (for example `2026-12`) and a **Description**. The window saves the standard and names the files it wrote (*Saved the standard Flight harness in …: library.json, proposal.json, …*). It asks first only when the folder has a standard of that name, which it would replace.
3. In a new project, choose its config folder in **Design > Config and parts…**, then open **Design > Team standards…**, select the standard and click **Apply to this config…**. New files are added. A file that the project has and that differs stays, unless you tick **Replace the files that differ too** (each replaced file keeps its `.bak`). When the standard's `types.json` lacks a harness kind, a termination or a type that the project still uses, the list names it with where it is used, before you replace the file.

![The window Team standards: the header Team standards with one sentence on what a standard is and How this works (F1) at its right, the standards folder, one standard Flight harness (EXAMPLE) with its version, date and description, and the buttons Change folder, Save this config as standard, Apply to this config and Close](images/team-standards.png)

To give the goals of **Propose harnesses** to the team, also by keyboard:

1. Open **Propose harnesses…** (`Alt+G`, type `propose`, Enter), tick and order the goals (Space, `Ctrl+Up`) and type the number in **Most plugs per harness**. Press `Alt+T` (**Save for team**): it asks before it replaces the goals of `config/proposal.json`; press `Alt+Y` (**Yes**; the default is **No**). Press Escape to close the window.
2. Press `Alt+D` (**Design**), type `team` and push Enter (**Team standards…**). Press Tab to **Change folder…** and press Space, type the folder of the team and push Enter.
3. Press Tab to **Save this config as standard…** and press Space. Type the **Name**, press Tab, type the **Version** (`2026-12`), press Tab, type the **Description** and push Enter. The standard holds `proposal.json` with the goals.
4. In the other project, open its block diagram and **Team standards…** as in step 2, press Down to the standard in the table, Tab to **Apply to this config…** and press Space. The window lists the files it will write (`proposal.json: new`): push Enter (**Write**, the default; `Alt+W` too). **Write** adds only the new files; **Replace the files that differ too** is never the default. **Propose harnesses** of that project then says *These are the goals of the team (config/proposal.json)*.

On the command line:

```
harness-design-studio standard save "ACME flight" --config config --version 2026-12
harness-design-studio standard apply "ACME flight" --config ../new-project/config
```

A standard holds the config files, `types.json`, `library.json`, the kind folders and an inner connector library, but not `requirements.csv`: the requirements belong to one project. The config folder records which standard it took in `standard.json`. Nothing goes over a network: a shared standards folder is a folder that your computer already reaches. See [harness-design-studio standard](CLI.md#harness-design-studio-standard).

## Troubleshooting

### Graphviz dot did not finish

Each picture of a harness (the Preview, the diagram of an export, the PDF for print) is drawn by Graphviz `dot`. When `dot` does not finish a picture in time, Harness Design Studio stops that `dot` process (and no other program) and tries the picture once more by itself: a second try usually finishes, and you need not do anything. On Windows, `dot` sometimes writes the whole picture and then does not end. When the picture is complete (an SVG to its last line, a PNG to its last block), `dot` wrote no error and used no more processor time for 2 seconds, Harness Design Studio ends that `dot` and uses the picture as `dot` wrote it, without waiting for the time limit. A picture that is cut off, an error of `dot` or a `dot` that still works is never taken: then the time limit and the second try apply as below. Only when the second try stops too does it say so, with the name of the harness. The time grows with the size of the harness: half a minute for a usual harness, up to ten minutes for the largest supported one (20,000 wires), which draws in about half a minute. So for a usual harness you wait at most a minute in all:

- **Check**: the rule `pdf-text-size` is *not checked: the drawing was stopped (Graphviz dot did not finish in 30 s)*. The Workbench can be used while it waits, because the drawing is made in the background. **Check again** draws once more.
- **Export** and **Export project**: when the second try finishes, the result has the line `Graphviz dot did not finish in 30 s and was stopped. Trying W101.yml once more.` among its warnings, and the export is complete. When the second try stops too, the line `W101.yml: Graphviz dot did not finish in 30 s and was stopped. It was stopped on a second try too; ...` is in the result, the other outputs are made, and the button says **Try again**. In Export project the harness is ticked again; after two harnesses that stopped on both tries, each of the rest is tried once only. Click **Try again** to draw it again. If you closed the **Export** window while it ran, the status bar names the step it did not do (*Export: some steps failed. Not done: diagram and BOM: W101.yml: Graphviz dot did not finish…*), and a screen reader reads it; open **Export** again for **Try again**. The rule `pdf-text-size` of the same export is *not checked* (it does not wait for the drawing a second time), and when the folder still holds the drawing, BOM and HTML page of an earlier export, a warning names them: they do not show the harness, so do not hand them over.
- **Preview**: the tab says `Picture not drawn: Graphviz dot did not finish in 30 s and was stopped, also on a second try.` The next change draws it again.
- **Command line** (`export`, `export --project`): the same: the command tries the harness once more by itself and says so. See [When Graphviz dot does not finish](CLI.md#when-graphviz-dot-does-not-finish).

The limit is about ten times the slowest picture of a harness of 20,000 wires on a slow computer, and six times the first picture of a fresh computer (which reads its fonts first), so a normal harness never comes near it. If the same harness stops on both tries again and again:

1. Check in a terminal that the `dot` that Harness Design Studio uses prints the Graphviz version. The packages bring their own Graphviz and use it, not a `dot` on the PATH, so a plain `dot -V` can answer while the program's `dot` does not. Type `/opt/harness-design-studio/graphviz/bin/dot -V` (`.deb`), `~/.local/opt/harness-design-studio/graphviz/bin/dot -V` (`.tar.gz`), or `graphviz\bin\dot.exe -V` in the program folder (Windows setup and `.zip`). From the source or the wheel, `dot -V` checks the right one: the program uses the `dot` on the PATH.
2. Close programs that use much of the memory of the computer, and try again.
3. Keep the harness file as it is (with its `.meta.yaml`), so that the people who look after your installation can try it on another computer.

Outputs of an export that stopped are not current: Export project lists the harness again until an export finishes.

### Graphviz cannot read the name of its folder

On Windows, Graphviz `dot` reads file and folder names in the code page of Windows (1252 on a German or English Windows), not in Unicode. Letters that this code page does not hold, such as Č, Ł, Ş, Ω or Cyrillic letters, reach it changed. Umlauts are in it. Harness Design Studio works around this:

- A harness file name with such a letter (`W101 Č Ω.yml`) is drawn as usual: `dot` gets the Graphviz source directly instead of its file name, and every output keeps the name of the harness (`W101 Č Ω.svg`, `W101 Č Ω.pdf`). Nothing else stays in the folder, also when the drawing fails.
- The same happens in a folder too long for Windows to start a program in (with long paths switched on, a folder of more than about 250 characters, as deep OneDrive or SharePoint folders can be): the drawing is made, where before every export said *The directory name is invalid*.
- When Harness Design Studio is in a folder with such a letter (for example a setup for one user under the account name `Łukasz`, or the `.zip` unpacked into `C:\Alati Č Ω`), it starts `dot` by the short name that Windows keeps for that folder.

Only on a disk that keeps no short names (Windows can switch them off; `fsutil 8dot3name query C:` says so) does every drawing fail. The home screen of the Workbench and the Preview then say *Graphviz cannot read the name of its folder …*, and so does an export, after the text of Graphviz (*There is no layout engine support for "dot"*). Install Harness Design Studio in a folder whose name has none of these letters, for example `C:\HDS` (the setup lets you choose the folder), or for all users in `C:\Program Files`.

### Windows: cannot save in a deep folder

Windows takes paths of at most 259 characters unless long paths are turned on (the setting *Enable Win32 long paths*, often set by the IT department). In a folder deeper than that, the Workbench says `Windows refused the path of W101.yml: it has 262 characters, and Windows takes at most 259 while long paths are off.` and saves nothing; the file on the disk stays as it was. Move the project to a shorter folder (or give it a shorter name), or ask for long paths to be turned on. A save needs a few characters more than the file itself (its temporary file is 14 characters long), so a file name that just fits can still be refused.

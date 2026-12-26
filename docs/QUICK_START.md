# Quick start

Harness Design Studio has two ways in. Choose the one that fits the work in front of you. Both end in the same project folder, so a systems engineer and an AIT engineer can work on one project.

- **I plan the system.** You draw the devices and the links between them, for example "the OBC talks RS422 to the payload, the PCDU feeds the payload with 28 V". See [Plan the system](#plan-the-system).
- **I build a harness.** You make the harness of a link, with the connectors of the connector library, check it and export it. See [Build a harness](#build-a-harness).

To look round first, click **Open the example** on the start card (or **File > Open example…** and **flatsat/**). It is a finished project: its block diagram, its connector library, its config folder and 14 harnesses. You work on a copy; the shipped files stay as they are.

**Preview** and **Export** need Graphviz (the `dot` program). The installer packages bring it; with a wheel, install it yourself. The start card says so at the top when it is missing.

The names on this page (`OBC`, `RS422 data`, `FM`) are examples. Every list of names in the tool is yours to extend (see [Part D of Getting started](GETTING_STARTED.md#part-d-make-the-tool-fit-your-team)).

## The start card

When no harness is open, the **Harness** tab shows the start card. It lists the files you opened last; click one to go on with it. Its buttons start the two ways in: **Block diagram…** for a project and its diagram, **New harness…** for a harness.

Below the list, the card says what the folder of the selected file has, with one button for what is missing:

| Line | What it means | The button |
| --- | --- | --- |
| *Config folder* | The `config/` folder of the project: the limits of the rules, the parts, the types of the project. Without it, many rules show *not checked*. | **Config…** opens the Config window with `config/` of that folder. |
| *Connector library* | The folder of the library connectors and devices (`config/library.json`). Without it, **Add connector** cannot offer library connectors, and a new harness of a link cannot take the box connectors of its devices. | **Set library…** opens the Config window at `library.folder`. |
| *Block diagram* | The file `system.blocks.yaml` of the project: the devices and the links. | **Create diagram** makes an empty one on the **System** tab. |

When the folder has all three, the card says so in one line. The card reads these three things only when you select a row; it writes nothing until you click a button.

## Plan the system

1. Click **Block diagram…** on the start card (`Ctrl+Shift+B`). Choose an empty folder for a new project, or the folder of a project you have. The folder is the project: the block diagram, the harnesses and the config folder go into it.
2. The **System** tab shows **Create diagram**. Click it. Nothing is written before this click.
3. Add a device with **Unit** on the toolbar of the diagram (or press `B`, or double-click empty ground). Type its name at the right, for example `OBC`, and tick its models (FM, EM, … or your own): a harness is made for one model, and a link needs a harness for each model that both its devices have. **EGSE**, **GSE** and **Facility** add test equipment such as a bench power supply; they serve every model, so their model ticks are greyed.
4. Drag from the edge of one block to another block to add a link. The type of the new link is the one next to **Link** on the toolbar; change it and the name at the right.
5. Select some blocks and click **Subsystem** to put a frame round them, for example `Avionics`.
6. Your own block types, interface types and models: **Diagram > Types of the project…**.
7. Every change is saved at once in `system.blocks.yaml`. `Ctrl+Z` takes a change back.
8. Give each block its **Library device** (the device entry of the connector library) when you know it: the AIT engineer then gets its box connectors.
9. **Check** (`Ctrl+R`) lists the problems of the diagram and compares the harnesses of the folder with it: each link is *done*, *open* (no harness yet) or has a problem.
10. By keyboard: Tab walks the blocks, then the links; **Ctrl+Space** keeps the walked one selected, so that the next Tab adds to it (two blocks to link), and the `Menu` key or `Shift+F10` opens its menu.
11. In a big diagram, **Highlight** on the toolbar keeps one interface type (or the links not built yet, or what one harness kind such as the bench builds) as it is and draws the rest faint (**Diagram > Export picture…** then offers a picture of just that part for the review board), and **Edit > Go to…** (`Ctrl+P`) finds any block, link or harness by its name.
12. To agree the interfaces with another team, choose **Highlight > Across the boundary of…** and the subsystem (for example `Payload`): the links that cross its edge stay, the rest goes faint, and **Diagram > Export list…** has a sheet *Boundary Payload* with them.
13. Before you promise one more signal on a unit, select its block: the row **Free pins** of the side panel counts the free pins of each of its connectors over all harnesses. **Pins of OBC…** in the menu of the block lists where every pin goes.
14. When the ICD renames a signal, choose **Edit > Rename signal…**: it lists every place in every harness first, then renames them in one step. **File > Changes in the project since…** lists what changed in the harnesses and the diagram since a Git tag, for the review board.

Next: [Part C of Getting started](GETTING_STARTED.md#part-c-the-block-diagram-for-systems-engineers) and the [Block diagram format](BLOCKS_FORMAT.md).

## Build a harness

1. Open the project: click its row on the start card, or click **Block diagram…** and choose the project folder. The **System** tab shows the devices and their links. A grey dashed link has no harness yet.
2. Choose the model you build in **Show** on the toolbar (for example **FM**), then double-click the link whose harness you build (or select it and choose **Diagram > New harness…**, `Ctrl+Shift+H`, which asks the kind). While **Show** is the plan or all models, a double-click on a link that is built for one model but not for another offers a small menu: open the harness that is there (*Open W101 (Flatsat)*) or start the missing one (*New harness (FM)…*). Choose the harness kind and the library connector of each end. To start the harnesses of many links at once, choose **Diagram > New harnesses…**: one file per link, each with the next free name.
3. The new harness opens on the **Harness** tab with its two end connectors from the library, their mates and the link it implements. Save it into the project folder (`Ctrl+S`; Save offers the next free number in the series of the harnesses of its kind, such as `W108.yml` for a Flatsat harness of the flatsat example, as **Diagram > New harnesses…** does): it then uses the config folder and the connector library of the project.
4. Add the wires: click **Wire** (`W`) and drag from a pin to a pin, or paste a wire list on the **Wires** tab.
5. Another connector from the library: **Add connector** (`Ctrl+K`), then **From library**.
6. **Check** (`Ctrl+R`) runs the rules. A rule that needs a value nobody gave shows *not checked*: the tool never makes up a value.
7. To see what goes from where to where, choose **View > Connection overview**: one box per connector, the joints as circles and the wires between the same two ends in one line (`7 x power`). Select a connector to see its pin face in the Inspector, and use **View > Arrange blocks** (`Ctrl+Shift+A`) to put the near end left and the far end right.
8. Before a delivery, write what changed in **Design > Change register…** (`SV001`, `SV002`, …; a script uses the command `changes`). When the harness changed since its latest version was exported and the register has no new row, the export warns, so that the cable maker never gets two harnesses with one Sub-Version.
9. **Export** writes the drawing, the BOM, the harness plan (`.ods`) and the rule report. Tick **PDF for print** for the drawing of the cable maker, **Connection overview (PDF)** for the overview and **Label list (.csv)** for the software of a label printer.
10. Before a delivery of the whole project, **File > Export project…** exports every harness whose outputs are not current. Tick the same two PDFs under its list: a harness whose last export did not write a PDF you tick is ticked too.
11. To see what still waits on a value, look at the head of the **System** tab (*3 values to fill in*; its tooltip says where the list is; *values to fill in: counting (5 of 14)* while it counts) or type `harness-design-studio drc --project . --to-fill-in` in the project folder: one list of every cell that reads *to fill in* and every rule not checked for a missing value, with where to fill it in.
12. After a rework, **File > Retest list…** says which tests of the plan the bench filled in to repeat (the new, changed and gone ones) and writes them to a new `.ods` file; the unchanged ones keep their results. **Edit > Go to…** with a part number (`EX-DS09S-BS`) lists each harness and item that holds the part.

No block diagram in the project? Click **New harness…** (`Ctrl+N`) on the start card, add the connectors with **Add connector**, and save into the project folder.

Next: [Part A of Getting started](GETTING_STARTED.md#part-a-the-workbench).

## Help in every window

Press `F1` in any window or tab: this manual opens at the part about it. **Help > User manual** opens it too, and its search box finds the sections with all the words you type (at the start of a word; the sections with the whole phrase first). The manual is a window of its own: it can be read and searched while another window asks something. **Help > Find command…** (`Ctrl+Shift+P`) finds any command by a part of its name.

Every window works by keyboard alone and with a screen reader: see [Work by keyboard and with a screen reader](GETTING_STARTED.md#work-by-keyboard-and-with-a-screen-reader).

The manual opens no web page. A link to one is copied when you click it; paste it into your web browser. The installer packages hold the same text as PDF documents: the `.deb` in `/usr/share/doc/harness-design-studio/`, the `.tar.gz`, the `.zip` and the Windows setup in the `docs` folder of the program.

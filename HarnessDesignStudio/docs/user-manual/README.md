# User manual

This manual has one page for each task in Harness Design Studio. Each page gives the steps in the app, the commands to copy and the output that you see.

## Contents

- [Which page do I need?](#which-page-do-i-need)
- [The pages](#the-pages)
- [How to read the pages](#how-to-read-the-pages)
- [If you are new](#if-you-are-new)

## Which page do I need?

| I want to ... | Read |
| --- | --- |
| install the tool | [`INSTALL.md`](../INSTALL.md) |
| get one step at a time, in plain words | [Choose your role](choose-your-role.md) |
| see the whole work in one table: what each step uses and makes, and where my project is | [Follow the workflow](follow-the-workflow.md) |
| make a quick block diagram, with no checks, and save it as a picture | [Make a block diagram in five minutes](quick-diagram.md) |
| start a project and draw devices and links | [Draw the design](draw-the-design.md) |
| open a small finished project that shows one feature, or find the example of a feature | [Examples: one project per feature](examples.md) |
| join a connector of one device to a connector of another, pin by pin | [Connect two connectors](connect-two-connectors.md) |
| understand the pictures and colours of the devices on the diagram | [Telling devices apart](telling-devices-apart.md) |
| add a backup chain, or put devices in other lanes | [Redundancy and zones](redundancy-and-zones.md) |
| let the tool make the connectors, pins and wires | [Generate harnesses](generate-harnesses.md) |
| know what the tool does by itself, when the checks run, and what I decide | [How auto-linking and the checks work](generate-harnesses.md#how-auto-linking-and-the-checks-work) |
| understand an error or a warning, or waive one | [Read and fix problems](read-and-fix-problems.md) |
| enter derating factors, wire current ratings and test limits | [Fill in the engineering values](fill-in-engineering-values.md) |
| see what the tool assumes, and where each value comes from | [See what the tool assumes](see-what-the-tool-assumes.md) |
| set a generated value myself with a reason, accept an error as a deviation, or read the change history | [Override a value and keep a history](override-and-keep-a-history.md) |
| change a wire, draw a wire, put two wires on one pin, or twist wires | [Edit a wire](edit-a-wire.md) |
| make a harness by hand, with no interfaces | [Build a harness by hand](build-a-harness-by-hand.md) |
| make one harness that branches to several devices | [Branching harnesses](branching-harnesses.md) |
| join several wires of a harness that I drew at a splice | [Splices](splices.md) |
| measure segment lengths to the mating face, and give parts their depths | [Lengths to the face](lengths-to-the-face.md) |
| enter strip lengths, contacts, crimp tools, sleeving, heat shrink and labels | [Enter the build data](enter-the-build-data.md) |
| load an interface table, an approved parts list, segment lengths or build data | [Import data](import-data.md) |
| define a device down to each pin, or load its pinout from a spreadsheet | [Define a device](define-a-device.md) |
| keep devices and subsystems in a shared folder, or set how many of a device there are | [Use the library](use-the-library.md) |
| enter the rows of pins on the face of a connector | [Pin rows of a connector](pin-rows-of-a-connector.md) |
| take the pinout of a device from KiCad | [Import KiCad pinouts](import-kicad-pinouts.md) |
| write the build workbook, the wire lists, the test tables and, if necessary, the PDF drawings | [Export the outputs](export-the-outputs.md) |
| write the harness plan of each harness and fill in its Cover | [Export the harness plans](export-the-harness-plans.md) |
| write the interface control document (ICD) of the project as a PDF | [Export the interface control document](export-the-icd.md) |
| find each PDF and Excel file that the tool writes | [PDF and Excel files at a glance](export-the-outputs.md#pdf-and-excel-files-at-a-glance) |
| give the wires colours | [Set wire colours](set-wire-colours.md) |
| understand IDs such as `PCDU1-J01`, `W001-P1`, `L7` and `IF-002`, and the text on a label | [Connector IDs and tags](naming-and-title-block.md#connector-ids-and-tags) |
| change the harness, connector and wire IDs, or the title block | [Naming and title block](naming-and-title-block.md) |
| freeze a harness with a name, a comment and a record | [Release a harness](release-a-harness.md) |
| change a harness that is released | [Change a released harness](change-a-released-harness.md) |
| know what the version of a harness means (major, minor, patch) | [Versions](versions.md) |
| keep a project in Git, check it after a merge, or run it in CI | [Use Git and CI](use-git-and-ci.md) |
| upgrade a project of an older version to format 5 | [Upgrade a project](upgrade-a-project.md) |
| add a rule, a table or a reader of my own, with a data file or a Python plug-in | [Extend the tool](extend-the-tool.md) |
| run the tool from a script: JSON results, the Python interface, a batch | [Script the tool](script-the-tool.md) |
| record what was built and measured, and compare it with the design and the limits | [Record what was built](record-what-was-built.md) |
| write each intermediate and final result as JSON and CSV | [Export the data](export-the-data.md) |
| decide if my organisation can use the tool (safety, quality, IT) | [Using HDS in your organisation](use-hds-in-your-organisation.md) |
| fix something that does not work | [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), then [`FAQ.md`](../FAQ.md) |
| find a command or an option | [`CLI.md`](../CLI.md) |
| find a word | [`GLOSSARY.md`](../GLOSSARY.md) |

## The pages

The numbers follow the order of the work.

1. [Choose your role](choose-your-role.md): the three roles, the **Role** button, Quick mode and the Next step page.
1a. [Make a block diagram in five minutes](quick-diagram.md): Quick mode and **Export diagram** (SVG, PDF and PNG).
2. [Draw the design](draw-the-design.md): start a project, add and connect devices, tidy the diagram, Guided and Expert, save.
2a. [Telling devices apart](telling-devices-apart.md): the picture, colour and shape of each kind of device, and the **Kind** list.
3. [Redundancy and zones](redundancy-and-zones.md): redundant copies, links between the chains, lanes.
4. [Generate harnesses](generate-harnesses.md): preview, apply and undo, the self-check, the **Why** pane, how links become harnesses, when the checks run.
5. [Read and fix problems](read-and-fix-problems.md): errors, warnings and notes, fixes, waivers, `drc`.
6. [Fill in the engineering values](fill-in-engineering-values.md): `config`, the file shape, the gauge table, demo values, profiles.
6a. [See what the tool assumes](see-what-the-tool-assumes.md): `settings`, the assumptions and where each value comes from.
6b. [Override a value and keep a history](override-and-keep-a-history.md): `override`, `deviation`, `journal`.
7. [Import data](import-data.md): the import wizard, approved parts, segment lengths, build data.
8. [Import KiCad pinouts](import-kicad-pinouts.md): `import-netlist` and fixed pins.
9. [Define a device](define-a-device.md): the Devices tab, pins and signals, ports, pin currents, `import-pinout` and `export-pinout`.
9a. [Pin rows of a connector](pin-rows-of-a-connector.md): **Edit rows…**, `pin-rows`, the *Pin row* column.
10. [Connect two connectors](connect-two-connectors.md): the window *Link connectors*, cables from a port, pairs by signal name or pin number, *Check my connections*, *Create harness*, the connection list.
11. [Edit a wire](edit-a-wire.md): the *Edit wire* tab, wires you draw, several wires on one pin, twists, labels.
12. [Set wire colours](set-wire-colours.md): *Edit > Wire colours…* and the file setting.
13. [Build a harness by hand](build-a-harness-by-hand.md): *New harness*, the *Connectors* tab, wires between the new connectors.
13a. [Branching harnesses](branching-harnesses.md): branch points, segments, `per_connector_group`, the **Routing** table, legs, *Join into one harness*.
13b. [Splices](splices.md): splice parts, **Add splice**, **Splice this wire**, nets, the tests through a splice.
13c. [Lengths to the face](lengths-to-the-face.md): lengths to the mating face, *Depth (mm)*, `length_depth_missing`.
14. [Enter the build data](enter-the-build-data.md): strip lengths, contacts, crimp tools, accessories, `import-build-data`.
15. [Export the outputs](export-the-outputs.md): the build workbook sheet by sheet, the PDF drawings, each file, the check that the files are current.
15a. [Export the harness plans](export-the-harness-plans.md): `export --harness-plan`, `document` for the Cover.
15b. [Export the interface control document](export-the-icd.md): `icd`, `export --icd`, the open items.
16. [Naming and title block](naming-and-title-block.md): connector IDs and tags, name patterns, title block fields.
17. [Release a harness](release-a-harness.md): review, release, the gates, the change log.
18. [Change a released harness](change-a-released-harness.md): `new-version`, `diff`, `log`, `compare`.
18a. [Versions](versions.md): MAJOR.MINOR.PATCH, the kind of a new version, the revision letters of older projects.
19. [Use Git and CI](use-git-and-ci.md): Git habits, `check`, `merge-fix`, a build script, a workflow.
20. [Use the library](use-the-library.md): the library folder, devices and subsystems, a number of the same device.
21. [Script the tool](script-the-tool.md): `--json`, `export --out`, `harness_design_studio.api`, a batch.
22. [Export the data](export-the-data.md): `export-data`, the files, the run record (`--run-record`).
23. [Extend the tool](extend-the-tool.md): data rules and tables, Python plug-ins, `extensions`, `trust`, `import-plugin`.
24. [Follow the workflow](follow-the-workflow.md): the nine steps, `workflow`.
25. [Record what was built](record-what-was-built.md): the as-built sheet, `export-asbuilt`, `import-asbuilt`, `asbuilt`.
26. [Upgrade a project](upgrade-a-project.md): the upgrade question, `migrate --dry-run`, `migrate`, the backup, how to go back.
27. [Using HDS in your organisation](use-hds-in-your-organisation.md): for safety, quality and IT: what the tool checks, what you must check, the evidence.
28. [Examples: one project per feature](examples.md): each feature with its example and its page.

What is new in each version: [`CHANGELOG.md`](../../CHANGELOG.md).

## How to read the pages

- **Version.** The pages are for version 5.1.2 (`harness-design-studio --version`). Projects are in format 5.
- **The practice project.** Most commands use `wheel-link`, made with `harness-design-studio new wheel-link --template first-steps`. Use your own folder where you see `wheel-link` or `DIR`.
- **Output.** Output blocks are real output of the tool. A model hash is shown as `<hash>`. Your hashes and some numbers can be different.
- **Command names.** The command line tool is `harness-design-studio`. `harness` is a short name for the same program. The app is `harness-design-studio-gui` (or `harness-gui`) from a terminal.
- **App steps.** The menu, button and tab names are the texts of the program (`gui/strings.py`). They were checked in the window started without a screen, in the three roles. Nobody watched the steps on a screen. Where this is important, a page says "GUI, not run".
- **The rail.** The rail on the left opens an area: **Next step**, **Home**, **Model** (the **Diagram** and **Devices** tabs), **Checks**, **Drawings** (the **Harness** tab), **Outputs** (the **Lists** tab), **As-built**, **Review**, **Versions** and **Settings**. The pages name the tab.
- **The Go menu.** In each role, the **Go** menu has an entry for each area. Ctrl+1 to Ctrl+6 open the tabs **Diagram**, **Harness**, **Lists**, **Checks**, **Versions** and **Devices**. Ctrl+7 opens Home. Ctrl+, opens Settings. Ctrl+K finds each command.
- **Roles.** The role (**Systems engineer**, **Electrical engineer** or **AIT engineer**) sets what the window shows first. It does not lock a feature. Each page works in each role. If a step needs a panel that is closed, press **Show panels** in the top bar. See [Choose your role](choose-your-role.md).
- **Guided and Expert.** This mode sets only how much of a device and a link the diagram shows. It is not the role.
- **Status and limits.** No person other than the owner has reviewed the tool, and it makes no claim of compliance with any standard. The results use placeholders and example parts until you supply your own values. Read [Status, licence and limits](../../README.md#status-licence-and-limits) and [the status](../STATUS.md#status).

## If you are new

1. Do the 45-minute tutorial: [`GETTING_STARTED.md`](../GETTING_STARTED.md).
2. Read the words in [`CONCEPTS.md`](../CONCEPTS.md) and the [glossary](../GLOSSARY.md).
3. Follow the route from beginner to release: [`LEARNING_PATH.md`](../LEARNING_PATH.md).

- The app has a user guide (**F1**). It is the same text as [`guide/USER_GUIDE.md`](../guide/USER_GUIDE.md).
- To see a feature finished, open its example: [Examples](examples.md).
- For a quick picture only: [Make a block diagram in five minutes](quick-diagram.md).

Next: [Choose your role](choose-your-role.md), [Draw the design](draw-the-design.md), [Generate harnesses](generate-harnesses.md)

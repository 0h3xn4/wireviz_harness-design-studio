# Cheat sheet

One page. Every command is explained in [`CLI.md`](CLI.md); `harness-design-studio COMMAND --help` prints the same in a terminal. `harness` is a short alias of `harness-design-studio`.

## The loop

```
harness-design-studio new my-design --template first-steps  # start a project that has devices (harness-design-studio new --list shows the examples)
harness-design-studio generate my-design                    # make harnesses, connectors, pins, wires
harness-design-studio check my-design                       # validate, plus leftovers of Git merges and edits to released harnesses
harness-design-studio drc my-design                         # the full design rule check, as a report
harness-design-studio export my-design                      # build workbook per harness, wire lists, pinouts, BOM, test tables
harness-design-studio export my-design --drawings           # the same, and the PDF drawings of the harnesses
harness-design-studio export my-design --harness-plan       # the same, and the harness plan of each harness (.ods, users' layout)
harness-design-studio document my-design --set company="Example Ltd"   # what the Cover of the harness plans shows
harness-design-studio verify my-design --outputs            # an self-check of the exported files
```

The build workbook, `outputs/harnesses/<ID>/<ID>_build.xlsx`, is the file to build a harness from; the PDF drawings are written only with `--drawings` (new in 1.7.0). Run the loop again after every change. Generating twice without a change changes nothing (the second run prints "0 added").

The command line has no command to draw a single device or interface by hand; devices come in from a file (`import-pinout --new-device`, `import-devices`, and `import-subsystem`, which brings its connections too; see [`CLI.md`](CLI.md)). The loop works on a project that already has interfaces: an example such as `first-steps`, or your own design after you added the devices in the app (on the empty diagram, the button **Add a device**, which asks for the name first, or **Add** in the project panel; or make a harness with no interface at all with **New harness…**, Ctrl+Shift+H). On a `blank` project `generate` finds 0 interfaces and `export` stops with ``error: nothing to export: the project has no interfaces or connections yet. Add them (in the app, or with import-interfaces), then generate.``

## Bring in data

| You have | Command |
| --- | --- |
| the example import files, demo values and CI scripts | `harness-design-studio templates my-templates` (the folder must be new or empty) |
| interfaces in a table | app only: **File > Import > Import interfaces…** |
| a parts list (CSV, TSV, JSON or XLSX; also an InvenTree export) | `harness-design-studio import-parts DIR parts.csv --approved Approved` |
| segment lengths | `harness-design-studio import-lengths DIR lengths.csv --unit mm` (mm, cm, m, in or ft; every row shows the metres stored) |
| device connectors in KiCad | `harness-design-studio import-netlist DIR file.net --device RW1 --prefix J --connector J1=RW1-J01 --dry-run` |
| a device's pins from a table | `harness-design-studio import-pinout DIR gyro.csv --device GYRO1 --new-device "Gyro unit" --default-part MY-HD-9-F --dry-run` |
| a device's pinout as a file | `harness-design-studio export-pinout DIR --device GYRO1 -o gyro.xlsx` |
| a device from another project (a device library file) | `harness-design-studio import-devices DIR devices.json --list`, then `--device GYRO1 --dry-run` |
| a subsystem (devices and their connections) to keep for other projects (new in 1.8.0) | `harness-design-studio export-subsystem DIR wheel-drive.json --device OBC1 --device RW1 --name "Wheel drive"`; added with `import-subsystem DIR wheel-drive.json --dry-run` or **File > Library…** (Ctrl+Shift+O) |
| a device to keep for other projects | `harness-design-studio export-devices DIR devices.json --device GYRO1` (or **Save to library…** in the Devices tab) |
| strip lengths, pin contacts, accessories or crimp tools (new in 1.7.0) | `harness-design-studio import-build-data DIR strip-lengths.csv --dry-run` (the kind is read from the headings; templates `strip-lengths.csv`, `pin-contacts.csv`, `accessories.csv`) |
| engineering values | edit `config/*.json`, see [`CONFIG.md`](CONFIG.md); `harness-design-studio config DIR` lists what is missing |
| what was imported, and whether the file changed since | `harness-design-studio imports DIR --check` (the record is `imports/records.json`) |

Add `--dry-run` to any import to see what it would do first. Other commands (`compare`, `schema`, `library`, `migrate`, and options such as `config --ampacity-csv`) are in [`CLI.md`](CLI.md).

## Edit what was generated (app, since 1.4.0)

In the **Drawings** area, select a harness and open the **Edit wire** tab beside *Why*: set the gauge, type, colour, length, strip lengths (**Strip A (mm)**, **Strip B (mm)**), label and note of the selected wires (gauge, type, colour and length lock the wire, so Generate keeps them; the rest it keeps anyway), **New wire** draws a wire between two pins, **Group** twists or shields selected wires, **Labels** names the harness and its cable connectors. In the **Devices** tab: a pin's *Function*, its *Cable contact* (press **Contact** to show the column), a connector's *Label*, **Save to library…** and **Add from library…**. The **Accessories** tab of the Harness view lists sleeving, heat shrink, labels and backshells. Details: [`user-manual/edit-a-wire.md`](user-manual/edit-a-wire.md), [`user-manual/define-a-device.md`](user-manual/define-a-device.md), [`user-manual/enter-the-build-data.md`](user-manual/enter-the-build-data.md) (strip lengths, contacts, crimp tools and accessories; new in 1.7.0).

## Release and change

```
harness-design-studio review  DIR W001 --by "Name"                                  # submit for review
harness-design-studio release DIR W001 --by "Name" --comment "why, 10+ characters"  # baseline, change log entry, lock
harness-design-studio new-version DIR W001 --kind minor --by "Name" --comment "why, 10+ characters"  # a new version: major, minor or patch
harness-design-studio diff    DIR W001                                              # what changed against the baseline
harness-design-studio log     DIR                                                   # the change log
```

The comment must have at least 10 characters. A release is blocked while checks fail, while a configuration file is a placeholder, or while the harness uses parts that are not approved. You can release anyway with `--accept-placeholders REASON` and `--accept-unapproved-parts REASON`; the reason is kept in the change log. A project that sets `release_requires_asbuilt` also blocks a release until the as-built records are complete (`--accept-asbuilt REASON` releases anyway). In a project that has `harness-design-studio config DIR --distinct-roles on`, a release also needs `--checker NAME`, and the author, the checker and the person who releases must be three different people.

## Understand a number, keep a record (since 1.12.0)

```
harness-design-studio explain DIR W001-001               # how the length, gauge, current limit, voltage drop and mass of a wire were made, and the Model page behind each
harness-design-studio settings DIR                       # every setting and assumption a result depends on, and where each value comes from
harness-design-studio export-data DIR --out data         # every intermediate and final result as JSON and CSV (also a box in the Export window)
harness-design-studio override DIR W001-001 gauge_awg 20 --reason "why, 10+ characters"   # your value instead of the generated one, with a reason
harness-design-studio journal DIR                        # who changed what, when and why
harness-design-studio export-asbuilt DIR sheet.csv       # the sheet a technician fills in; read it back with import-asbuilt, then asbuilt
```

In the app: the **Why** tab (**Show the calculation**), **Help > Assumptions…**, **Help > Change history…** and the **As-built** page. Details: [`user-manual/follow-the-workflow.md`](user-manual/follow-the-workflow.md).

## Exit codes

`0` success (warnings allowed), `1` the project has errors or a step is blocked, `2` usage error or an unreadable project (also a project with damaged files), `130` interrupted with Ctrl-C.

## In the app

The window: a rail on the left (Next step, Home, Model, Checks, Drawings, Outputs, Versions, Settings), a top bar (the steps **Generate**, **Check**, **Release…**, then **Export…** and a status chip, which **View > Show problem notices** can hide), the tabs of the area you are in (Diagram and Devices under Model), the project tree on the left, the Inspector, Why and Problems on the right, and a Problems panel at the bottom (Ctrl+Shift+M). That is the window of the **Electrical engineer** role (the **AIT engineer** role lists the as-built records and leaves out the editing of the diagram). A **Systems engineer** (the first start asks which you are) has a leaner window: it opens on the **Next step** page (one thing to do, one button), the tree, the Inspector and the Problems panel are closed, and the rail lists only Next step, Model, Checks, Versions and Settings. The **Role** button in the top bar (or **View > Role**) switches at once; **Show everything** on the Next step page gives the Electrical engineer window, **Show panels** (top bar) opens the tree and the Inspector. **View > Show problem notices** (also in **Settings > Editing**) shows or hides the Problems count, the status chip, the badges and the *out of date* banner; it is on for the Electrical engineer and the AIT engineer and off for the Systems engineer. **Quick mode** (in the **Role** button's menu) is a short layout for a quick block diagram on top of any role: [make a block diagram in five minutes](user-manual/quick-diagram.md); **File > Export diagram…** saves the block diagram as SVG, PDF and PNG. **Settings** holds the role, the theme, the interface size, Reduce motion, the list of all keys, About and the licences.

| Keys | Action |
| --- | --- |
| Ctrl+N, Ctrl+O | new project, open project |
| Ctrl+S, Ctrl+Shift+S | save, save as |
| Ctrl+Shift+I | import interfaces (a table) |
| Ctrl+G, F5, Ctrl+E | generate harnesses, run the checks, export |
| Ctrl+I | new interface |
| Ctrl+1 to Ctrl+6 | the tabs: Diagram, Harness, Lists, Checks, Versions, Devices |
| Ctrl+7, Ctrl+, | Home (also for the Systems engineer, whose rail does not list it), Settings |
| Ctrl+Shift+M | show or hide the Problems panel |
| Ctrl+Shift+H | new harness by hand (Drawings area: then add its connectors in the Connectors tab) |
| Ctrl+Shift+B | Edit all wires of the harness… (the same gauge, type, colour and length on many wires) |
| Ctrl+Shift+N | add a device (the window **Add device** asks for the name, the ID and the subsystem first; then in the Devices tab: F2 or Enter edits a cell, Insert adds a pin, Shift+Delete deletes pins, Ctrl+L fills from an interface type, Ctrl+Enter assigns to an interface) |
| Ctrl+Shift+T | the Interface table |
| Ctrl+Shift+J | the Device list |
| F6, Shift+F6 | next and previous panel |
| Ctrl+Q | quit |
| Ctrl+K | Search and commands (the command palette): type a command or an ID |
| Enter or F2, Esc, Ctrl+V in a table | edit a cell, keep the old text, paste a block of cells from a spreadsheet |
| Ctrl+Z, Ctrl+Y or Ctrl+Shift+Z | undo, redo |
| Ctrl+=, Ctrl+-, Ctrl+0 | zoom in, out, 100 % |
| F, Shift+F | fit everything, zoom to the selection |
| Ctrl+A, Ctrl+D, Ctrl+F | select all, duplicate, find (in the diagram) |
| C, Esc | start the Connect tool (click two devices to link their connectors), back to Select (Esc also clears the selection) |
| Ctrl+Shift+K | Link connectors… (join two connectors pin by pin) |
| Drag from a port, Esc | pick up a cable at a port of a device and put it down on a port or a device (a loose end stays until you plug it in or drop it); Esc puts the cable away |
| Middle mouse or Space, then drag | pan the diagram; Ctrl+wheel zooms |
| Ctrl+Shift+O | Library… (the library window: devices and subsystems of your team's folder) |
| Tab, Enter or Space | move between devices and links, select |
| Shift+arrows | move the selected device |
| Delete | delete the selected item (after showing what it affects) |
| F1 | the user guide |

## What is where

```
my-design/
  project.json        name and description
  .gitattributes      makes Git treat generated/generation.json as a binary file in a merge (see merge-fix below)
  config/             engineering values (rules you or your programme supply)
  library/            parts (connectors, wires, sleeving, labels)
  logical/            units (the devices), interfaces (what you draw), interface_types.json and, when you have joined connectors, links.json
  physical/           connectors and harnesses (what the tool generates)
  generated/          how the last generation was made (for explanations)
  outputs/            build workbooks and lists (can be deleted and regenerated)
  changelog.json      release history
  baselines/          the frozen copy of each released harness (written at release)
```

Put the folder in Git. Everything except `outputs/` is meant to be reviewed as text. After a merge, `harness-design-studio check my-design`; if the merge stopped on `generated/generation.json` (two people both pressed Generate), `harness-design-studio merge-fix my-design`.

## Words you will meet

| Word | Meaning |
| --- | --- |
| device | a box: computer, power unit, wheel, sensor |
| interface | a connection need between two devices: power, RS-422, CAN, ... |
| harness | a bundle of wires with connectors that carries interfaces |
| *pending* | a value is missing; nothing was invented |
| *not checked* | a rule could not run because its numbers are not supplied |
| placeholder | a configuration file nobody has reviewed yet |
| baseline | the frozen copy stored at release |
| accessory | sleeving, heat shrink, a label or a backshell on a harness (1.7.0) |

More: [`CONCEPTS.md`](CONCEPTS.md) and the glossary in the user guide.

Next: [user manual](user-manual/README.md), [`CLI.md`](CLI.md), [`TROUBLESHOOTING.md`](TROUBLESHOOTING.md).

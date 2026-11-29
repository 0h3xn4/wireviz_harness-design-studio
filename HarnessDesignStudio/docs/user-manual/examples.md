# Examples: one project per feature

This page is for each user who wants to see a feature finished before using it. It lists each feature with the example project that shows it and the manual page that explains it. It also tells how to make a project from an example, and what the numbers and parts of an example are.

**In one minute.** The tool has 19 example projects in two groups:

- *Start*: five projects to begin with. `first-steps` is the project of the tutorial.
- *Feature examples*: 14 small projects of two to four devices, one feature each.

`harness-design-studio new practice --template splice-by-hand` makes your own copy of one, in a new folder. The example itself does not change. The numbers and parts of the examples are EXAMPLE data for learning, not engineering data.

## Contents

- [Make a project from an example](#make-a-project-from-an-example)
- [The two groups](#the-two-groups)
- [Every feature and its example](#every-feature-and-its-example)
- [What no example shows](#what-no-example-shows)
- [EXAMPLE values and parts are not engineering data](#example-values-and-parts-are-not-engineering-data)
- [What a copy holds](#what-a-copy-holds)
- [Common mistakes](#common-mistakes)

## Make a project from an example

**On the command line**

1. List the examples:

   ```
   harness-design-studio new --list
   ```

   It prints a heading line for each group (*Start:* and *Feature examples (small projects, one feature each; the manual page Examples lists them):*) and one line for each example: its name and what it holds.
2. Make a copy of one in a folder that does not exist (or is empty):

   ```
   harness-design-studio new practice --template splice-by-hand
   ```

   ```
   Project 'Splice by hand (EXAMPLE)' created in practice (3 devices, 0 interfaces).
   Next: harness-design-studio validate practice   or open it in the app (File > Open project).
   ```

- `--name TEXT` gives the copy another name.
- `new --list --json` gives each example with its `group` (`start` or `feature`), for a script ([script the tool](script-the-tool.md)).
- All options: [`CLI.md`](../CLI.md#harness-design-studio-new).

**In the app**

1. Choose **File > New project from an example…**. The window *New project* opens with `first-steps` selected. The list has the headings **Start** and **Feature examples**; you cannot select a heading.
2. Select an example. Its summary shows under the list.
3. Select an empty folder, type a name and press **Create project**.

**From Home.** **Home** lists the group *Start*, then the line *14 feature examples, one per feature: File > New project from an example…* and the button **Show the feature examples…**. The button opens the same window with `full-connectors` selected. Home is also **Go > Go to Home** (Ctrl+7).

**Then look at it.** Each example with an interface is generated, so the Harness tab has content and `generate` has nothing to do. On each feature example, `check` gives 0 errors and 0 warnings, `drc` gives no open error, and `verify --outputs` gives 0 errors after `export`:

```
harness-design-studio check practice
harness-design-studio drc practice
harness-design-studio export practice
harness-design-studio verify practice --outputs
```

The last line of `check practice` is `3 devices, 0 interfaces, 8 connectors, 1 harnesses: 0 error(s), 0 warning(s).` What `drc` still names on each example: [below](#example-values-and-parts-are-not-engineering-data). The app steps come from the texts and code of the program. Nobody did them on a screen.

## The two groups

**Start**: the five projects to begin with.

| Example | What it is |
| --- | --- |
| `blank` | an empty project with starter parts and interface types: for your own design |
| `first-steps` | three devices, a power link and an RS-422 link, not generated: the tutorial ([`GETTING_STARTED.md`](../GETTING_STARTED.md)) and most pages of this manual |
| `minimal-satellite` | seven devices, nominal only: a small spacecraft to adapt |
| `small-satellite` | 14 devices with nominal and redundant chains |
| `flatsat` | a complete bench of 23 flight and ground devices, generated, with EXAMPLE numbers ([`FLATSAT_EXAMPLE.md`](../FLATSAT_EXAMPLE.md)) |

What each of the five prints: [examples page](../examples/README.md).

**Feature examples**: small projects in the order of this manual. The line *Example* under the title of each page tells what to look at.

| Example | What it shows | Page |
| --- | --- | --- |
| `full-connectors` | three devices with six nine-way connectors: a fixed, named signal on each of the 54 pins, named ports, pin rows 1 to 5 over 6 to 9, keyed connectors, no spare pin | [Define a device](define-a-device.md), [Pin rows of a connector](pin-rows-of-a-connector.md) |
| `names-and-ports` | one connector of OBC1 to TTC1 and TTC2, with ports named after them; pinouts read through a signal map | [Define a device](define-a-device.md), [Import data](import-data.md) |
| `splice-by-hand` | a power line drawn by hand from PCDU1 to OBC1 and TTC1 through two splices (`EX-SPLICE-1`) | [Splices](splices.md), [Build a harness by hand](build-a-harness-by-hand.md) |
| `splice-from-connection` | a connection that joins one pin to two (a junction), with pin currents; its harness has the splices | [Connect two connectors](connect-two-connectors.md), [Splices](splices.md) |
| `branching-harness` | four devices; Generate makes two harnesses that branch | [Branching harnesses](branching-harnesses.md) |
| `loose-cable-end` | a cable with a loose far end and an added leg; a release asks for a reason | [Build a harness by hand](build-a-harness-by-hand.md), [Branching harnesses](branching-harnesses.md) |
| `shields-and-ends` | a grounding concept, shield groups, pigtails on pins and on the lug of a backshell, 360-degree ends, one end with no place | [Enter the build data](enter-the-build-data.md) |
| `lengths-to-the-face` | segments measured to the mating face, connector and backshell depths, a length model with a cut allowance | [Lengths to the face](lengths-to-the-face.md) |
| `released-harness` | a harness reviewed and released with a checklist by three persons, then its next version | [Release a harness](release-a-harness.md), [Versions](versions.md) |
| `overrides-and-deviations` | a gauge set by hand with its reason, a waived warning, two errors accepted as deviations | [Override a value and keep a history](override-and-keep-a-history.md) |
| `device-library` | devices from a library folder in the project: one checked, one with a copy, one changed in the library; a subsystem | [Use the library](use-the-library.md) |
| `build-data-and-as-built` | strip lengths, a contact and its crimp tool, accessories, a colour code by pin, a Cover; an as-built record with one value outside its limit | [Enter the build data](enter-the-build-data.md), [Record what was built](record-what-was-built.md) |
| `imports-from-files` | `first-steps` made from the import templates, each import with its record | [Import data](import-data.md) |
| `extensions` | a rule and a table in data files, and a Python plug-in that stays off until you trust it | [Extend the tool](extend-the-tool.md) |

## Every feature and its example

*Every example*: each example shows the feature when you open it (and generate it, if Generate has something to make). For a feature with no example, do the steps of its page ([what no example shows](#what-no-example-shows)).

| Feature | Example | Page |
| --- | --- | --- |
| The roles, the Next step page | `first-steps` (each role shows the same data) | [Choose your role](choose-your-role.md) |
| Quick mode, *Export diagram* (SVG, PDF, PNG) | `first-steps`, `minimal-satellite` | [Make a block diagram in five minutes](quick-diagram.md) |
| Devices, interfaces, lanes, Guided and Expert mode | `first-steps`, `minimal-satellite` | [Draw the design](draw-the-design.md) |
| The looks of the devices and their *Kind* | `flatsat`, `minimal-satellite` | [Telling devices apart](telling-devices-apart.md) |
| Redundant copies, `cross-strap`, zones and lanes | `small-satellite`, `flatsat` | [Redundancy and zones](redundancy-and-zones.md) |
| Generate: preview, apply, undo, the self-check; one harness per pair of connectors (`per_connector_pair`) or per pair of zones (`per_zone_pair`) | `first-steps`, `flatsat` | [Generate harnesses](generate-harnesses.md) |
| One harness per device connector that branches (`per_connector_group`, the start of a new project) | `branching-harness` | [Generate harnesses](generate-harnesses.md), [Branching harnesses](branching-harnesses.md) |
| Errors, warnings and notes, their fixes, `drc` | every example | [Read and fix problems](read-and-fix-problems.md) |
| A waiver of a warning | `overrides-and-deviations` | [Read and fix problems](read-and-fix-problems.md) |
| The rules of mating halves and look-alike connectors, spare pins, the gap between power and return pins | `full-connectors` (keyed; with a spare fraction or a pin gap set, `spare-pins-low` and `power-return-adjacent` give findings), `overrides-and-deviations` (a waived `connector-lookalike`) | [Read and fix problems](read-and-fix-problems.md), [`RULES.md`](../RULES.md) |
| Engineering values, `config`, the demo values | `flatsat` and every feature example with *(EXAMPLE)* in its name | [Fill in the engineering values](fill-in-engineering-values.md) |
| The current rules with values (`current-over-wire`, `voltage-drop`, `bundle-current`, `current-over-contact`) | `flatsat`, `overrides-and-deviations` (a `current-over-wire` and a `voltage-drop` error accepted) | [Fill in the engineering values](fill-in-engineering-values.md) |
| Settings, assumptions, `explain`, the selectable models | `lengths-to-the-face` (the length model `path_loops_allowance_twist`) | [See what the tool assumes](see-what-the-tool-assumes.md) |
| `override`, `deviation`, the journal | `overrides-and-deviations` | [Override a value and keep a history](override-and-keep-a-history.md) |
| Imports: interfaces, parts, lengths, build data; the import record, `imports` | `imports-from-files` | [Import data](import-data.md) |
| A KiCad netlist, fixed pins, a signal map | `imports-from-files`, `names-and-ports` (the signal map) | [Import KiCad pinouts](import-kicad-pinouts.md) |
| A device: pins, signals, roles, directions, fixed pins, `import-pinout`, `export-pinout` | `full-connectors`, `imports-from-files` (the pinout of GYRO1) | [Define a device](define-a-device.md) |
| Device connectors with a signal on every pin | `full-connectors` | [Define a device](define-a-device.md) |
| Ports (a named port, *Assign… Port*) | `full-connectors`, `names-and-ports` | [Define a device](define-a-device.md) |
| Ports named after the far device (`naming.far_device_names`), the project's signal map (`naming.signal_map`) | `names-and-ports` | [Define a device](define-a-device.md) |
| A current per pin, the current of a wire from its pins | `splice-from-connection` | [Define a device](define-a-device.md) |
| The rows of pins on the face of a connector, the column *Pin row*, `pin-rows` | `full-connectors` | [Pin rows of a connector](pin-rows-of-a-connector.md) |
| A connection: pairing, *Check my connections*, *Create harness*, the connection list | `splice-from-connection` | [Connect two connectors](connect-two-connectors.md) |
| Wires drawn by hand, the gauge and colour of a wire; a generated wire changed by hand | `splice-by-hand`, `overrides-and-deviations` | [Edit a wire](edit-a-wire.md) |
| Wire colours | `flatsat`, `splice-by-hand` (red and black on the wires drawn by hand) | [Set wire colours](set-wire-colours.md) |
| A harness built by hand | `splice-by-hand` | [Build a harness by hand](build-a-harness-by-hand.md) |
| The electrical rules of drawn wires (`wire-direction`, `level-conflict`) | `splice-by-hand` (pin directions that agree, so no findings) | [Build a harness by hand](build-a-harness-by-hand.md) |
| A cable with a loose end, a new leg, `release --accept-loose-ends` | `loose-cable-end` | [Build a harness by hand](build-a-harness-by-hand.md), [Branching harnesses](branching-harnesses.md) |
| Branch points, segments, the *Routing* table, `routing` | `branching-harness`, `flatsat` | [Branching harnesses](branching-harnesses.md) |
| A splice drawn by hand (a splice part, *Add splice*, *Splice this wire*, the column *Via*, the tests through a splice) | `splice-by-hand` | [Splices](splices.md) |
| A splice from a connection (a junction) | `splice-from-connection` | [Splices](splices.md), [Connect two connectors](connect-two-connectors.md) |
| Lengths to the mating face, the depths of connector and backshell parts | `lengths-to-the-face` | [Lengths to the face](lengths-to-the-face.md) |
| Strip lengths, contacts and crimp tools, accessories | `build-data-and-as-built` | [Enter the build data](enter-the-build-data.md) |
| Shield groups, the grounding concept, where a shield end lands | `shields-and-ends` | [Enter the build data](enter-the-build-data.md) |
| The build workbook, the PDF drawings, the system files | every example (`export`); `build-data-and-as-built` (the build data in the workbook) | [Export the outputs](export-the-outputs.md) |
| The harness plans, `document` (the Cover), the colour code by pin, the *Production* sheet | `build-data-and-as-built` | [Export the harness plans](export-the-harness-plans.md) |
| Name patterns, label formats, the title block | `build-data-and-as-built` (the label format, the title block), `released-harness` (the author, checker and approver) | [Naming and title block](naming-and-title-block.md) |
| Review, release, the gates, the review checklist and its ticks, different people | `released-harness` | [Release a harness](release-a-harness.md) |
| A new version, `diff`, `log`, the version report | `released-harness` | [Change a released harness](change-a-released-harness.md), [Versions](versions.md) |
| `.gitattributes`, `check`, a build script for CI | every example | [Use Git and CI](use-git-and-ci.md) |
| The device library: a library folder, `add-device`, `update-device`, `save-device`, a number of the same device, subsystems | `device-library` | [Use the library](use-the-library.md) |
| The checked state of a device (`device-checked`) | `device-library` | [Use the library](use-the-library.md) |
| `--json`, the Python interface | every example; the scripts of [`examples/scripting/`](../examples/scripting/README.md) | [Script the tool](script-the-tool.md) |
| `export-data`, the run record | every example; [`examples/open-data/`](../examples/open-data/) | [Export the data](export-the-data.md) |
| Extensions: a data rule, a table, a Python plug-in, `extensions`, `trust` | `extensions` (the plug-in stays untrusted) | [Extend the tool](extend-the-tool.md) |
| `workflow`, the nine steps | every example | [Follow the workflow](follow-the-workflow.md) |
| The as-built record (`export-asbuilt`, `import-asbuilt`, `asbuilt`) | `build-data-and-as-built` | [Record what was built](record-what-was-built.md) |
| `schema`, `templates`, `new --annotate-config` | every example | [`CLI.md`](../CLI.md) |

## What no example shows

Some features need another project, another person, or a step that an example cannot hold. Do the steps of the page on a copy:

| Feature | Why no example shows it | Page |
| --- | --- | --- |
| Standard profiles (`config --apply-profile`) | a profile writes the values of a standard; no example has them | [fill in the engineering values](fill-in-engineering-values.md) |
| *Join into one harness* | it needs two harnesses drawn by hand on one device connector: draw a second cable on a copy of `loose-cable-end` and join the two | [branching harnesses](branching-harnesses.md) |
| `compare` | it compares two folders: compare a copy of `released-harness` with a copy that you changed | [change a released harness](change-a-released-harness.md) |
| `merge-fix` | it needs two Git branches that both generated | [use Git and CI](use-git-and-ci.md) |
| `migrate` | `new` writes the current format, so no example has an older one | [upgrade a project](upgrade-a-project.md) |
| A trusted plug-in | a trust is kept in your settings folder, not in a project, so the plug-in of `extensions` is not trusted; `trust` is the exercise | [extend the tool](extend-the-tool.md) |
| An open error | no example has one (`drc` would exit with 1). `overrides-and-deviations` has two errors accepted as deviations. The page makes `wire-direction` find an error on a copy. | [build a harness by hand](build-a-harness-by-hand.md) |
| Safety, quality and IT | not a feature of a project | [using HDS in your organisation](use-hds-in-your-organisation.md) |

## EXAMPLE values and parts are not engineering data

- **Each engineering number in an example is an EXAMPLE.** The values come from the demo files of the templates (`config-demo-values/`, see [`PLACEHOLDERS.md`](../PLACEHOLDERS.md)). A feature example adds its own EXAMPLE numbers only where its feature needs one (a depth, a pin current, a contact rating, a segment length, a tolerance). Its page tells which. They do not come from a standard or a supplier.
- **Each configuration file stays `"placeholder": true`.** So `check` names the placeholders, and a release asks for a written reason.
- **Each part is an example part.** Its number starts with `EX-` (or it is the `TBD-CONNECTOR` of a loose end). The parts that a feature example adds (`EX-SPLICE-1`, `EX-BACKSHELL-MICROD`, `EX-CONTACT-22`) say *EXAMPLE ONLY: not a real part* and are unverified. No example approves a part. `imports-from-files` reads each status of its parts list as *Review*.
- **The name tells you.** The title of an example with an engineering number ends with *(EXAMPLE)*, so the title block of each drawing and plan says it too. `flatsat` says *EXAMPLE numbers, not engineering data*.
- **The persons, companies, devices and documents are not real**: *Designer 1*, *Checker 1*, *Releaser 1*, *Reviewer 1*, *Example Ltd*, *ICD-OBC EXAMPLE Issue 2*.
- **What `drc` names on each example**: one `part-unapproved` warning for each `EX-` part in use, and one note `unchecked-config` for each placeholder value that a rule needs. A feature example names nothing else that is open, except what its page names (`extensions`: the plug-in that is not trusted). This is correct: the tool does not treat EXAMPLE data as checked.

Do not copy a number of an example into a real design. Use the values and approved parts of your programme ([fill in the engineering values](fill-in-engineering-values.md), [import data](import-data.md)).

## What a copy holds

| The copy has | Details |
| --- | --- |
| the project, in the current format | `new` writes the model of the example into your folder, with a `.gitattributes` ([use Git and CI](use-git-and-ci.md)) |
| a journal from the first step | the examples have no journal; `new` starts `journal.jsonl` unless you give `--no-journal`. So a deviation of `overrides-and-deviations` shows *who and when* as not recorded. |
| the files next to the model, for two examples | the folder `extensions/` (`extensions`), and `device-libraries.json` with the library folders that it names (`device-library`). A plug-in is not trusted in the copy. |
| no outputs | no example has `outputs/`: run `export` |
| the records of the example | releases, waivers, deviations, import and as-built records, with fixed EXAMPLE dates |

## Common mistakes

| Problem | Cause and fix |
| --- | --- |
| `error: Unknown template 'splice-by-hand'. …` | The name is not correct, or the tool is older and does not have that example. `harness-design-studio new --list` shows the names of your version ([`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md#creating-a-project)). |
| `error: practice already exists and is not an empty folder; choose a new one.` | `new` writes only into a new or empty folder (exit code 2). Use another name. |
| `extensions practice` exits with 1 | The plug-in of `extensions` is not trusted until you trust it. That is the exercise ([extend the tool](extend-the-tool.md)). |
| `asbuilt practice` exits with 1 on `build-data-and-as-built` | One measured length is outside its EXAMPLE tolerance, on purpose ([record what was built](record-what-was-built.md)). |

Next: [choose your role](choose-your-role.md), [draw the design](draw-the-design.md), [`GETTING_STARTED.md`](../GETTING_STARTED.md)

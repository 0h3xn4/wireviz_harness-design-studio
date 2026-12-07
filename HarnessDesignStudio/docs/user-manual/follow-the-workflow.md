# Follow the workflow

This page shows all the work of the tool in one table. The table gives the nine steps, from the devices to the as-built records. For each step, it gives what the step **uses** and what it **makes**: project files, configuration and output files. The page also shows the intermediate results that you can look at, and change where the tool lets you. It also tells you how to see the status of your project. Use the page to find why an output is out of date, which file a step reads, or where the tool made a number.

**Example** (practice project): use any example. `harness-design-studio new practice --template flatsat` makes a project that is already generated, and `--template first-steps` makes one that is not. `workflow practice` shows a different status for each. [Examples](examples.md) gives the example of each feature.

> **Since the transparency work, stage S9** (decisions D-191, D-193; requirement R6). The tables below come from one place in the program, `core/workflow.py`. The Next step page, the command `workflow` and the function `api.get_workflow` read the same place. A test fails if this page and the program are different. A test also fails if a step names a file, an output, a table or a command that the tool does not have.

## Contents

- [The steps](#the-steps)
- [What you can look at, and change](#what-you-can-look-at-and-change)
- [See where your project stands](#see-where-your-project-stands)
- [On the Next step page](#on-the-next-step-page)
- [What the states mean](#what-the-states-mean)
- [What this does not do](#what-this-does-not-do)

## The steps

In a name, `<...>` is the part that changes:

- `<subsystem>` is the subsystem of a device.
- `<harness>` is the ID of a harness (`W001`).
- `<category>` is a part category (`connector`, `wire`, `contact` ...).
- `<baseline>` is the ID of a baseline.

In the column *Uses*, a text in italics is a file that you bring in, for example *a device or subsystem file*.

<!-- workflow-table:start -->
| Step | What it does | Uses | Makes | Command | On screen |
| --- | --- | --- | --- | --- | --- |
| **Define the devices** | Put the devices of the system in the project, each with its connectors and pins. | `library/<category>.json`<br>*a device or subsystem file (import-devices, import-subsystem)* | `logical/units/<subsystem>.json`<br>`physical/connectors/<subsystem>.json` | `harness-design-studio import-devices` | Devices; Edit > Add device |
| **Connect them** | Say which devices talk to each other: interfaces of a type, or connections pin to pin. | `logical/units/<subsystem>.json`<br>`logical/interface_types.json` | `logical/interfaces/<subsystem>.json`<br>`logical/links.json` | - | Model; Edit > Connect |
| **Set the engineering values** | Give the project its derating, grounding, test limits and the choices of the models. | `library/<category>.json` | `config/derating.json`<br>`config/generation.json`<br>`config/segmentation.json`<br>`config/model.json`<br>`config/naming.json`<br>`config/titleblock.json` | `harness-design-studio config` | Design > Engineering values |
| **Generate the harnesses** | Allocate the pins, group the interfaces into harnesses, size and route the wires. | `logical/units/<subsystem>.json`<br>`logical/interfaces/<subsystem>.json`<br>`logical/links.json`<br>`physical/connectors/<subsystem>.json`<br>`config/derating.json`<br>`config/generation.json`<br>`config/segmentation.json`<br>`config/model.json`<br>`config/naming.json` | `physical/harnesses/<harness>.json`<br>`generated/generation.json` | `harness-design-studio generate` | Design > Generate harnesses |
| **Check the design** | Run the design rules and see what is open; accept a finding with a reason only where the tool allows it. | `physical/harnesses/<harness>.json`<br>`config/derating.json`<br>`config/model.json` | `system/drc_findings.csv`<br>`system/drc_report.md`<br>`waivers.json` | `harness-design-studio drc` | Checks |
| **Enter the build data** | Give the wires strip lengths and the pins their termination, contact and crimp tool, and add accessories. | `physical/harnesses/<harness>.json`<br>`library/contact.json`<br>*a strip-length, contact, accessory or tool sheet (import-build-data)* | `physical/harnesses/<harness>.json`<br>`library/contact.json` | `harness-design-studio import-build-data` | Drawings; the wire and connector editors |
| **Write the outputs** | Write the build workbook, the tables and the exports, and check them against the design. | `physical/harnesses/<harness>.json`<br>`config/generation.json`<br>`config/titleblock.json`<br>`config/naming.json`<br>`library/<category>.json` | `harnesses/<harness>/<harness>_build.xlsx`<br>`harnesses/<harness>/tests.csv`<br>`harnesses/<harness>/wirelist.csv`<br>`system/bom.csv`<br>`system/provenance.json`<br>`manifest.json` | `harness-design-studio export` | Design > Export |
| **Review and release** | Submit a harness for review, then release it: the release freezes what it was made from. | `physical/harnesses/<harness>.json`<br>`manifest.json`<br>`waivers.json` | `baselines/<harness>/<baseline>.json`<br>`changelog.json`<br>`system/version_report.md`<br>`system/changelog.csv` | `harness-design-studio release` | Versions |
| **Record what was built** | Write down serial and lot numbers, cut and strip lengths, tools and the measured test results, and compare them with the design and the test limits. | `harnesses/<harness>/<harness>_build.xlsx`<br>*the as-built sheet (export-asbuilt) filled in*<br>`config/generation.json` | `asbuilt/records.json`<br>`imports/records.json`<br>`system/asbuilt_report.md`<br>`system/asbuilt_report.csv` | `harness-design-studio import-asbuilt` | As-built |
<!-- workflow-table:end -->

`export` also writes the files of the steps *Check the design* and *Review and release* (the findings and the version report). `drc` shows the same report on the screen. The table gives only the important files of each step, not all files. [The outputs](../OUTPUTS.md) tells what each output file holds.

## What you can look at, and change

The tool shows the results that it makes on the way. The table below gives these intermediate results, where to look at them, and how to change them. A change in this table is kept: the next *Generate* does not overwrite it. It is an override with a reason ([override and keep a history](override-and-keep-a-history.md)), or a setting of the project.

<!-- workflow-inspect:start -->
| Step | Intermediate | Look at it | Change it |
| --- | --- | --- | --- |
| Define the devices | The pins of a device | Devices tab | edit them in the Devices tab |
| Connect them | The interfaces and their endpoints | Interface table | edit them in the table |
| Set the engineering values | Every setting, its value, its unit and where it comes from | settings DIR | config DIR --apply-profile, or the Engineering values window |
| Set the engineering values | What is still pending | config DIR | set the value; the file stays a placeholder until reviewed |
| Generate the harnesses | The candidates and the limits that sized each wire | explain DIR WIRE; export-data table wire_sizing | override DIR WIRE FIELD VALUE --reason TEXT |
| Generate the harnesses | The groups of the segmentation and why | explain DIR HARNESS; export-data tables segmentation_groups, segmentation_interfaces | the segmentation settings (settings DIR) |
| Generate the harnesses | The allocation of the signals to the pins | explain DIR CONNECTOR.PIN; export-data table pin_allocation | lock a pin in the Devices tab |
| Generate the harnesses | The derived lengths of the wires | explain DIR WIRE; export-data tables lengths, segment_lengths | import-lengths, or override a length |
| Check the design | The limit or comparison behind each finding | explain DIR --all; export-data tables rule_results, findings | the settings the rule reads (settings DIR) |
| Enter the build data | What is ready to build and what is open | explain DIR HARNESS; export-data table readiness | enter the missing data; settings DIR names the checks that block |
| Write the outputs | Every number as a table | export-data DIR --out FOLDER | - |
| Write the outputs | The test limits printed on the Tests sheet | explain DIR HARNESS.T001; export-data table test_limits | the three test limits in config/generation.json |
| Review and release | What a release froze, and what changed since | diff DIR HARNESS; log DIR HARNESS | start a new version (new-version) |
| Record what was built | What is missing, out of its limit or different from the design | asbuilt DIR; explain DIR HARNESS.T001 | import the sheet again with the corrected values |
<!-- workflow-inspect:end -->

`export-data DIR --out FOLDER` writes all of these results as tables, with the unit in each heading ([export the data](export-the-data.md)). `explain DIR OBJECT` shows how the tool made one number ([see what the tool assumes](see-what-the-tool-assumes.md), and the pages of [the models](../models/README.md)).

## See where your project stands

```
harness-design-studio workflow my-design
harness-design-studio workflow my-design --json
```

For each step, the command shows:

- a state and one sentence;
- the steps before it that block it;
- what it uses and what it makes;
- the intermediate results.

The first lines for a new `first-steps` project are:

```
1. Define the devices: done. 3 devices.
   Does: Put the devices of the system in the project, each with its connectors and pins.
...
3. Set the engineering values: pending. 17 engineering values still to set.
```

The command reads the project and the folder `my-design/outputs`. Use `--outputs FOLDER` to give a different output folder. The command does not change the project. In a script, use `api.get_workflow("my-design")`.

## On the Next step page

1. Open **Next step**.
2. Below the steps, click **What this step uses and makes**.

This part of the page is closed until you open it, so that the page stays short. It shows the step that you are on: what it uses, what it makes, and what you can look at. It also shows one line for each of the nine steps, with its state. The three steps of the top bar (Generate, Check, Release) and the six steps of the page take their names from the same table.

When the next step is *Review and release*, the button of the page is **Open the Review page** (since 4.3.0). It opens the **Review** page of the first harness that is not released, in ID order. This page shows:

- the review checklist of the project, with a box to tick for each point;
- the findings of the harness;
- the values that are still open, and the sources to look at;
- **Release…**, which records your ticks in the release comment ([release a harness](release-a-harness.md#optional-a-review-checklist-and-its-ticks)).

The table above gives **Versions** as the place of this step. The Versions tab has a **Review page** button for the harness that you select in it.

## What the states mean

| State | Meaning |
| --- | --- |
| done | The step is done, and what it made agrees with the design. |
| to do | The step is not done yet. |
| pending | A person must enter missing data: engineering values, strip lengths, terminations, contacts or as-built values. |
| out of date | What the step made is older than the design (generated plans, written outputs). |
| needs attention | A check found an error, or an as-built value is out of its limit. |
| blocked | A step before it must be done first. The command and the page give that step. |

*Done* does not mean approved or compliant. It only means that the step is done and that what it made agrees with the design.

## What this does not do

- It does not change the project. It does not do a step for you. It does not decide the order: you can do the steps in any order that the tool allows. *Blocked* only tells you what a step needs.
- It does not list all files of a project. [The file format](../FILE_FORMAT.md) gives the format of the files, and [the outputs](../OUTPUTS.md) gives the outputs.
- It does not tell you that a design is ready to release. The check and the review do that.

Next: [choose your role](choose-your-role.md), [record what was built](record-what-was-built.md), [export the data](export-the-data.md), [the models](../models/README.md).

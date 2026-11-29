# Choose your role

This page is for each user of the app. It tells you how to choose a **role**, which sets what the window shows first, and how to use the **Next step** page, which tells you the one thing to do now.

**Example** (practice project): `harness-design-studio new practice --template first-steps` makes a small project to open in each role: the roles show the same data of any project, so every example will do. [Examples](examples.md) lists the example of each feature.

**In one minute.** Choose the role that agrees with your work. The **Role** button in the top bar changes it at any time. A role does not lock a feature: it only changes what you see first. For a quick block diagram only, turn on **Quick mode** with the same button ([Make a block diagram in five minutes](quick-diagram.md)).

## Contents

- [What it is for](#what-it-is-for)
- [The three roles](#the-three-roles)
- [What each role lists](#what-each-role-lists)
- [Choose and change your role](#choose-and-change-your-role)
- [What the Systems engineer role shows less](#what-the-systems-engineer-role-shows-less)
- [Quick mode: a short layout on top of any role](#quick-mode-a-short-layout-on-top-of-any-role)
- [The Next step page](#the-next-step-page)
- [What it says, step by step](#what-it-says-step-by-step)
- [Where the buttons go](#where-the-buttons-go)

## What it is for

Test users said that the window shows too much at one time. Different persons work with different things:

- A **Systems engineer** works with devices and the connections between them.
- An **Electrical engineer** works with connectors, pins and wires.
- An **AIT engineer** (assembly, integration and test) builds and tests the harnesses.

Each role starts with the things of that person. The other things are one step away.

## The three roles

| | **Systems engineer** | **Electrical engineer** | **AIT engineer** |
|---|---|---|---|
| Works with | devices, connections, subsystems, the library, the checks | connectors, pinouts, harnesses, wires, engineering values, models | build data, build sheets, outputs, as-built records, the workflow |
| A project opens on | the **Next step** page | the diagram (**Model**) | the **Next step** page |
| Rail | Next step, Model, Checks, Versions, Settings | Next step, Home, Model, Checks, Drawings, Outputs, As-built, Review, Versions, Settings | Next step, Home, Checks, Drawings, Outputs, As-built, Review, Versions, Settings |
| Side panels (project tree, Inspector) | closed (**Show panels** opens them) | open | open |
| Minimap, legend, status counts | off | on | on |
| Tools above the diagram | **Select**, **Connect**, **Add device**, **More** | all | all |
| Problem notices | off until you turn them on | on | on |
| Menus do not list | 40 engineering entries (below) and the two files of the as-built sheet | nothing | 28 entries that edit the diagram |
| Has for its work | the **Connections** group of the project tree, **File > Library…**, the **Library…** button of the Next step page | everything | the **As-built records…** button of the Next step page, **Go > Go to As-built**, **File > Import > Import as-built sheet…**, **Go > Go to Devices** (to enter the cable contact of each pin) |

A role hides tools, never places. In each role, Quick mode or not, the **Go** menu has an entry for each area, **Go > Go to Next step** included. The command palette (Ctrl+K) runs each command, and the keys work in each role.

## Choose and change your role

**At the first start** (a settings file with no values), the program opens **Home** with no project open. Home asks **Who are you working as?**, with three large buttons.

1. Press the button of your role. The program keeps the choice, and the question goes away.
2. To change it later, use one of these:
   - the **Role** button in the top bar (for example *Role: Systems engineer*);
   - **View > Role**;
   - the row **Role** in the Editing section of the **Settings** page.

![Home at the first start: the line Nothing is open, the section Who are you working as? with three big buttons, Systems engineer (I think in devices, the connections between them, subsystems and the library), Electrical engineer (I work with connectors, pinouts, harnesses, wires, the engineering values and the models) and AIT engineer (I build and test the harnesses: build data, build sheets, as-built records and the workflow), the line You can change this later in View > Role, and below it the buttons to start, the recent projects and the examples](../img/role-question.png)

- Until you answer, the window is set up as an Electrical engineer.
- The change occurs immediately. You do not restart. The next project that you open starts on the first page of the role.
- Each role keeps its own layout: the panels, the minimap, the legend, the problem notices, and the open area of each project.
- A settings file of an older version with values and no role gives the **Electrical engineer** role, with no question. A stored `electrical_ait` is read as `electrical`.
- The command line has no role. A role is not part of the project: two persons can open the same project in different roles.
- The role is not **Guided** or **Expert** in the top bar. That choice only sets how much the diagram shows.

The **View** menu with **Role** open. The picture is older and shows two roles; the menu now has three:

![The View menu with the entry Role open: the checkable entries Systems engineer and Electrical engineer, with the second one ticked](../img/role-menu.png)

The same project as a Systems engineer: no side panels, no minimap, no legend, no problem notices, a rail of five areas, and **Show panels** in the top bar:

![The tutorial project as a Systems engineer: the rail with Next step, Model, Checks, Versions and Settings, the top bar with a Show panels button and no status chip, the diagram of three devices without problem badges and with the tools Select, Connect, Add device and More above it, and a short status bar](../img/systems-engineer.png)

The same project as an Electrical engineer. The picture is older: the rail now also lists As-built and Review.

![The tutorial project as an Electrical engineer: the rail with Next step, Home, Model, Checks, Drawings, Outputs, Versions and Settings, the project tree on the left, the diagram of three devices with the legend and the minimap, the Inspector on the right, and the status bar with the Problems button and the counts](../img/electrical-engineer.png)

## What each role lists

A role is a set of rail areas and menu entries. If a role does not list an area, the **Go** menu and the command palette (Ctrl+K) still open it. A test (`tests/test_ui_role_pages.py`) opens the window in each role and fails if an area is hidden in every role.

| Area (rail) | Systems engineer | Electrical engineer | AIT engineer |
|---|---|---|---|
| Next step | listed | listed | listed |
| Home | **Go > Go to Home** (Ctrl+7) | listed | listed |
| Model (diagram, devices) | listed | listed | **Go > Go to Diagram** (Ctrl+1), **Go > Go to Devices** (Ctrl+6) |
| Checks | listed | listed | listed |
| Drawings | **Go > Go to Harness** (Ctrl+2) | listed | listed |
| Outputs | **Go > Go to Lists** (Ctrl+3), the Next step buttons | listed | listed |
| As-built | **Go > Go to As-built** | listed | listed |
| Review | **Go > Go to Review**, **Open the Review page** on the Next step page | listed | listed |
| Versions | listed | listed | listed |
| Settings | listed | listed | listed |

The rail also lists the area that is open. When you go to another area, the rail removes it again.

**Engineering values in each role.** The Next step page shows a line while values are still to set: *n engineering values are still to set. Until they are set, some rules cannot be checked.* The button **Set the values…** opens the engineering values. The Systems engineer menus do not list **Design > Engineering values…**; this button, Ctrl+K and the Settings page open the same window.

## What the Systems engineer role shows less

The Systems engineer role starts with these things closed or off. The **View** menu and the command palette (Ctrl+K) still open each of them.

| Thing | Systems engineer | Electrical engineer |
|---|---|---|
| Project tree and Interfaces tab (left) | closed | open |
| Inspector (right) | closed | open |
| Problems panel (bottom) | closed | closed until you open it |
| Problem notices | off | on |
| Minimap and legend of the diagram | off | on |
| Status bar | the save state, the running job, *Offline*, the project path | all, with the counts, the **Problems** button and the zoom |
| Tools above the diagram | **Select**, **Connect**, **Add device**, **More** | all |
| Rail | Next step, Model, Checks, Versions, Settings | the same, and Home, Drawings, Outputs, As-built and Review |

- **The menus list less.** They do not list the entries for wires, harnesses, zones, alignment, the interface-first way (**Connect with an interface type…**, **New interface…**), the drawing options of the diagram, the versions of a harness, the engineering values and the two side lists. Each entry stays in the command palette and on its key.
- **You stay where you are.** After you add a device, generate, create a harness from a connection or add library devices, you stay on the Next step page or the diagram.
- **More** holds the other tools: *Create redundant copy*, *Delete*, *Zoom out*, *Zoom in*, *Fit all*, *Arrange diagram* and **Show only** (all interfaces, a signal class, a connector, a bundle).
- **Show panels** (top bar; **View > Show side panels**) opens or closes the project tree and the Inspector together. Only the Systems engineer has it.
- **Show everything**, on the Next step page, changes to the Electrical engineer role and opens the Model area.
- **The library** is **File > Library…** (Ctrl+Shift+O), the **Library…** button of the Next step page, or the command palette.
- If you select something while the Inspector is closed, a message with a **Show panels** button shows one time for each window. A problem that you open from the Problems panel or a check opens the Inspector.
- **Problem notices are off.** The window shows no problem count, no status chip and no badges. To see the problems, press **Check** (F5), open the **Checks** area (**Show the problems** on the Next step page), or open the Problems panel (Ctrl+Shift+M). To turn the notices on, choose **View > Show problem notices**. Each role keeps its own choice. Messages that tell why you cannot do something (read-only, locked, damaged files, the sample project) are not problem notices and stay. See [read and fix problems](read-and-fix-problems.md#turn-the-problem-notices-off).

The **View** menu with **Show problem notices** ticked (Electrical engineer; the Systems engineer has **Show side panels** above it):

![The View menu with Show problem notices ticked, below the Role entry and above Guided and Expert](../img/problem-notices-setting.png)

## Quick mode: a short layout on top of any role

Quick mode is for a person who only draws devices and their connections, for a test or a meeting. It is not a fourth role. It works with each role.

To turn it on or off, use one of these:

- the **Role** button in the top bar, below the three roles;
- **View > Quick mode**;
- the check box on the **Settings** page, next to *Show problem notices*;
- Ctrl+K, then *Quick mode*.

It is off until you turn it on. It changes the window immediately, and the program keeps the choice. While it is on:

- **The rail** lists **Home**, **Model** and **Settings**. The rail also lists the area that is open.
- **The top bar** keeps the project name, the save marker, Undo and Redo, the **Role** button, a **Quick** marker (click it to stop Quick mode), Search and **Export diagram**. It does not show Generate, Check, Release, Export, the model hash, the version and the status chip.
- **Problem notices** are off. Your own choice comes back when you stop Quick mode. Messages that tell why you cannot do something stay.
- **The first-start question** about the role does not show. A project opens on the diagram.

Quick mode changes only the window. It never changes a project file, the model hash or an output file. The **Go**, **View**, **File** and **Design** menus, the command palette and the keys (Ctrl+G, F5, Ctrl+E) still work.

The quickest way to a picture: [Make a block diagram in five minutes](quick-diagram.md).

## The Next step page

Open it with **Next step**, the first item of the rail, or **Go > Go to Next step**. It is the same in each role. It has:

- the heading **What to do next**;
- one card: a title, one sentence that tells why, and one main button. On an empty project the card also has *or make a harness by hand* with **New harness…**;
- the six steps of the work, each with an icon and a word: *done*, *next*, *to do*, or *not possible* (read-only project);
- for the Systems engineer, the buttons **Library…** and **Show everything**; for the AIT engineer, **As-built records…**;
- while engineering values are still to set, one line with **Set the values…**;
- **What this step uses and makes**, closed until you open it: the files that the step uses and makes, the results that you can look at, and the state of each step. It is the table of [follow the workflow](follow-the-workflow.md).

An empty project. The card says *Start with a device*:

![The Next step page of an empty project, as a Systems engineer: the card Start with a device with the buttons Add a device and New harness, the six steps with the first one marked next, and the links Library and Show everything](../img/next-step-new-project.png)

**When a check fails.** The card says *Fix what is marked* and has **Show the problems**. A second card shows the first open problem (errors first): what is wrong, *What to do*, and these buttons:

- **Show it** goes to the item of the problem.
- **Waive…** asks for a written reason. It shows only where the rule lets you waive (warnings, not errors).
- **Approve …** shows for a part that is not approved. It asks first (*Approve part X?*). It marks the part approved and not example data, as one undo step. It is refused for a part marked *not approved* or locked by a release. Use it only for a part that you or your team checked.

**A warning does not stop the page.** When only warnings are open, the page goes to the next step and says *n warnings are left. They do not stop you.* The second card shows the first warning. The tutorial project after Generate, with parts not approved:

![The Next step page of a generated project whose parts are not approved yet: the card Get the build sheets with the note that one warning is left, the card of the first open problem with the buttons Show it, Waive… and Approve, and the list of steps](../img/next-step-fix-problems.png)

**When no check fails.** The card says *Get the build sheets* and has **Export the build sheets**. If some checks wait for engineering values, the card says so in one sentence. This does not stop you, because the build workbook marks what is open:

![The Next step page of a checked project: the card Get the build sheets with the button Export the build sheets and a sentence that some checks wait for engineering values, and the first four steps marked done](../img/next-step-export.png)

## What it says, step by step

The page names the first step that is not done. It reads the rows in this order.

| When the project ... | Title | Button |
|---|---|---|
| has a job that runs | Working… | none |
| is read-only (saved by a newer version, or open in another window) | You can only look at this project | none; **Save a copy** is in the banner |
| has no device and no harness | Start with a device | **Add a device** |
| has no connection (an interface, or two connectors joined pin by pin) and no harness | Connect your devices | **Connect two devices** |
| has connections between connectors, but no harness and no interface | Make the harness of your connection | **Create harness** |
| has no harness, or its plans are out of date (not when all harnesses were made by hand) | Generate the harnesses (again) | **Generate the harnesses** |
| is not checked | Check the design | **Check the design** |
| has failed checks | Fix what is marked | **Show the problems** |
| has output files that are not up to date | Get the build sheets | **Export the build sheets** |
| has a harness that is not released | Review and release | **Open the Review page** |
| has all harnesses released | Everything is released | **Open the Outputs** |

## Where the buttons go

| Button | What it does |
|---|---|
| **Add a device** | Opens the window **Add device**, the same as **Edit > Add device > Device…** ([define a device](define-a-device.md#1-add-the-device)). |
| **New harness…** | Opens the same window as in the Drawings area ([build a harness by hand](build-a-harness-by-hand.md)). |
| **Connect two devices** | Opens the diagram with the Connect tool. After you click two devices, the window **Link connectors** opens ([connect two connectors](connect-two-connectors.md)). |
| **Create harness** | Shows what the harness of the first connection without a harness will hold. It makes the harness only when you agree. |
| **Generate the harnesses**, **Check the design**, **Export the build sheets** | Do the same as their menu entries. If the project has no folder, **Export** first asks where to save it (the page says *Export first asks where to save the project.*). |
| **Show the problems** | Opens the Checks area with the failed rules. |
| **Open the Review page** | Opens **Review** on the first harness, in ID order, that is not released: the review checklist, the findings, the open values, the sources and **Release…** ([release a harness](release-a-harness.md#optional-a-review-checklist-and-its-ticks)). |
| **Open the Outputs** | Opens the Outputs area. |

The window **Add device** (also the **Add device** tool of the Systems engineer):

![The Add device window: Name Star tracker, ID STAR1, Subsystem aocs, Number of these devices, the optional First connector with Connector, Pins and Gender, the note that name, ID and subsystem can be changed later in the Devices tab, and the buttons Cancel and Add device](../img/add-device-dialog.png)

Next: [follow the workflow](follow-the-workflow.md), [record what was built](record-what-was-built.md), [generate harnesses](generate-harnesses.md), [read and fix problems](read-and-fix-problems.md), [export the outputs](export-the-outputs.md).

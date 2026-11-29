# Use the library

This page tells a team how to keep its devices and subsystems in a **library**, a folder of files that all of the team can reach. It tells you how to save to the library, add from it, follow its changes and record that a device was checked.

**Example** (practice project): `harness-design-studio new practice --template device-library` makes a finished example:

- The library folder `team-library/` is in the project, and `device-libraries.json` names it (`new` copies both).
- OBC1 is [marked as checked](#10-mark-a-device-as-checked) by Reviewer 1 against *ICD-OBC EXAMPLE Issue 2*, and saved back to the library with its check.
- TTC1 has [a copy](#4-a-number-of-the-same-device), TTC1-R, on the redundant chain. The link of OBC1 to it is a `cross-strap`, waived with its reason.
- PCDU1 comes from the subsystem file `subsystem-power.json`.
- The library changed a pin function of TTC1 after it was added. So `libraries practice --devices` shows *library changed* for TTC1 and TTC1-R, and `update-device practice TTC1` shows the difference (add `--apply` to take it).

## Contents

- [When to use the library](#when-to-use-the-library)
- [What a device library is](#what-a-device-library-is)
- [Before you start](#before-you-start)
- [1. Choose the library folder](#1-choose-the-library-folder)
- [2. Save devices or a subsystem to the library](#2-save-devices-or-a-subsystem-to-the-library)
- [3. Add a device or a subsystem to a project](#3-add-a-device-or-a-subsystem-to-a-project)
- [4. A number of the same device](#4-a-number-of-the-same-device)
- [5. Set up a device library as a Git repository](#5-set-up-a-device-library-as-a-git-repository)
- [6. Point a project to its device libraries](#6-point-a-project-to-its-device-libraries)
- [7. Add a device from a device library](#7-add-a-device-from-a-device-library)
- [8. Review and update a device](#8-review-and-update-a-device)
- [9. Save a device to a device library](#9-save-a-device-to-a-device-library)
- [10. Mark a device as checked](#10-mark-a-device-as-checked)
- [A worked example on the command line](#a-worked-example-on-the-command-line)
- [Subsystems on the command line](#subsystems-on-the-command-line)
- [Share the library: a drive or a Git repository](#share-the-library-a-drive-or-a-git-repository)
- [Limits](#limits)
- [What the program never does](#what-the-program-never-does)
- [Common mistakes](#common-mistakes)

## When to use the library

Use the library when many projects or people use the same devices ([define a device](define-a-device.md)), when a device can change after you use it, or when a set of devices always comes with the same connections. Such a set is a **subsystem** ([concepts](../CONCEPTS.md)); you add it in one step. A blank project has no subsystem.

## What a device library is

A **device library** is a folder of **device files**, one device in each file. `OBC1.device.json` holds `OBC1` with its connectors, its pins, and the parts and interface types they name. The folder can also hold subsystem files and older files with many devices.

A project **names** its device libraries in `device-libraries.json` at its root, with paths relative to the project folder (`../acme-devices`). This file is not part of the design: it is not in undo or in the change journal. A project without it opens and generates as usual.

When you add a device from a library, the project keeps an **import record** of the file in `imports/records.json` (for example `devices:OBC1.device.json`): its SHA-256, the library name, the file and the Git commit. The record **links** the device and its copies (`OBC1-R`, `OBC1-3`) to the library file. From the record the tool knows the **state** of the device:

| State | Meaning |
|---|---|
| *not in project* | The library has the device. The project does not. |
| *up to date* | The device is the same as in the library. |
| *library changed* | The library has a newer version. |
| *changed here* | The project changed the device. The library did not. |
| *same ID, not from the library* | The project has a device with this ID, but not from the library (no record). |
| *source not found* | No library of the project has the file of the record now. |
| *in more than one library* | Two libraries of the project have the ID. The tool uses neither. |

| Owner | Fields |
| --- | --- |
| **The library** | The connectors and their pins (signal, fixed, function, contact size, termination, contact part, role, direction), the kind of the device, its mass relevance and its notes. |
| **The project** | The name, subsystem, zone, side (chain) and place of the device; on each pin, its interface, its lock and an allocated signal. An update never changes them. |

## Before you start

- You need a folder that your team can reach, which can be empty: a Git repository that all of the team cloned (best for a device library), or a shared drive ([share the library](#share-the-library-a-drive-or-a-git-repository)).
- To add, you need an open project that is not read-only.

## 1. Choose the library folder

Your **library folder** is a setting of the app, for you on this computer. The library window saves to it. It is also the library of a project that names no library.

1. Select **File > Library folder…** (or **Settings > Project > Choose…**).
2. Select the folder. Each person selects the folder on his or her own computer, because a shared drive can have a different name on each computer.

To stop using it, click **Clear** on the Settings page.

The tool looks for `.json` files in the folder and two levels below it (not in links or in folders such as `.git`). A file is a library file only when its `format` field says so:

- `harness-device-library`: a **device file** ([define a device](define-a-device.md#use-a-device-in-another-project)).
- `harness-subsystem-library`: a **subsystem file** ([`FILE_FORMAT.md`](../FILE_FORMAT.md#subsystem-library-file-m4-not-part-of-a-project)).

The tool ignores each other `.json` file, such as `package.json`.

## 2. Save devices or a subsystem to the library

1. Open the library window: **File > Library…** (Ctrl+Shift+O), or **Library…** on the Home page.
2. In the project, select the devices to save, on the diagram or in the project tree (Ctrl+click for more).
3. Click **Save selection to library…**. It stays off until you choose a library folder and select a device. The tooltip tells you which.
4. Select how to save:
   - **Devices:** each device is saved with its connectors and pins, to add one by one later. A device goes into the file of the folder that has it, else into a new file `<ID>.device.json`. The list shows the file of each entry.
   - **A subsystem:** the devices **and the connections between them**, to add together later. Type a **Subsystem name** and, optionally, a **Description**. The file is `subsystem-<name>.json`. A connection with one end on a device that you did not select is left out; the window shows how many.
5. Click **Save**. The new entry shows in the list.

- If the file has a different device with the same ID, the tool asks: **Replace**, **Save as** a new ID, or **Cancel**. A part never gets a lower approval than the file has.
- The tool never replaces a subsystem file. If the name is used, the window says *The library has a subsystem file … already. Choose another name, or delete that file if it is out of date.*

![The library window: your library folder, the line of the project's libraries, the search field, the list with two devices and a subsystem with the Status and the Library of each, the preview of the subsystem Wheel drive, and the buttons Review changes, Save selection to library and Add to project](../img/library-window.png)

![The window Save to library: the three selected devices, Save as a subsystem, the name and the description, and the file that will be written](../img/library-save-window.png)

## 3. Add a device or a subsystem to a project

1. Open the library window. It lists the devices and subsystems of the **libraries of this project** and of **your library folder**. The column **Library** shows where each entry comes from.
2. Find the entry with the search field (each word must be found) and the filter **Devices and subsystems / Devices / Subsystems**. Click **Refresh** (F5) to read the folders again.
3. Select an entry and examine the preview.
4. Click **Add to project** (or press Enter). This is one step. **Edit > Undo** removes all of it.

What the tool does when it adds:

- **It replaces nothing in the project.** In a subsystem, a device whose ID is used gets the next free ID (`OBC` becomes `OBC-2`, with `OBC-2-J01`), and a note names it. For a single device, the tool asks ([section 7](#7-add-a-device-from-a-device-library)).
- **It adds a subsystem in full, or not at all.** The devices get the subsystem name of the file, its connections and one lane of the diagram. If one device or connection cannot be added, the tool adds nothing and tells you why.
- **It adds the parts and interface types** that the project does not have, with the status of the file. A part that the project has stays as it is; a note tells you if the file is different.

The Devices tab also has **Save to library…** and **Add from library…**. They work with one file ([define a device](define-a-device.md#use-a-device-in-another-project)). The library window works with whole folders.

## 4. A number of the same device

To make redundant devices, set how many of a device the design has. You do not have to select a nominal and a redundant chain first.

| Where | What to do |
| --- | --- |
| A new device | **Edit > Add device > Device…** (Ctrl+Shift+N): set **Number of these devices**. 1 gives the device. 2 gives `STAR1` and `STAR1-R` (*Star tracker (redundant)*, on the redundant chain). 3 also gives `STAR1-3` (*Star tracker (copy 3)*), and so on to 10. This is one undo step. |
| A device in the project | In the **Devices** tab, increase **Number of these devices** and click **Add copies**. The copies get the connectors of the device. The tool copies the links of the device where the device at the other end has a free connector of the correct type. The message names the links that it could not copy. |
| From the library | Set the number next to **Add to project** (for a device; a subsystem is added one time), or use `add-device --count N`. Copies of a device that follows a library also follow it. |

The second device is the same as **Edit > Create redundant copy** makes (`PCDU1-R`, `PCDU1-R-J01`, links that end in `-R`); see [redundancy and zones](redundancy-and-zones.md).

The tool does not save the number. It counts the devices that exist (`ID`, `ID-R`, `ID-3` ...). So the number can only increase (to have fewer, delete a copy), a copy has no number of its own, and a gap is filled first.

## 5. Set up a device library as a Git repository

A Git repository is the best place for a device library. Each change is a commit, the record of a project names the commit, and a colleague's change comes with a pull.

1. Make a folder, for example `acme-devices`. Put a file `library.json` at its root with the name of the library. The name stays the same in each clone, whatever the name of the folder:

   ```json
   {"format": "harness-device-library-folder", "version": 1, "name": "ACME devices", "description": "The devices of the example team"}
   ```

   With no `library.json`, the library has the name of the folder.
2. Add a `.gitignore` with the line `*.bak`. When the tool replaces a device file, it keeps the old file as a `.bak` file next to it.
3. Save the devices into the folder ([section 9](#9-save-a-device-to-a-device-library)).
4. Commit: `git init`, `git add -A`, `git commit`. The tool never commits and never starts Git. It reads the commit and the branch from the `.git` folder.

Rules of the folder ([`FILE_FORMAT.md`](../FILE_FORMAT.md#device-library-file-140-not-part-of-a-project)): one device in each `NAME.device.json`, where `NAME` is the ID. A device in two files is offered from neither. Two device files with the same name in two subfolders are refused. The message names the files.

## 6. Point a project to its device libraries

The project names its libraries in `device-libraries.json`, with paths relative to the project folder, written with `/`. The tool writes the file at once, outside undo, and tells you. Commit it with the project.

- **In the app:** **File > Device libraries of this project…** (or **Settings > Project**). Click **Add library…** and select the folder. To remove one, select it and click **Remove**. **File > Save As…** copies the file and changes its paths for the new folder.
- **On the command line:** `harness-design-studio libraries DIR --add ../acme-devices` (or `--remove`). `libraries DIR` lists the libraries with their names, number of devices and Git commit. Add `--devices` to list each device with its state.

**Which libraries a project uses**, in this order:

1. On the command line: the folders of `--library FOLDER` (you can give it more than one time). For that run, they replace the others.
2. The libraries of `device-libraries.json`.
3. In the app only, when the project names no library: your library folder. The command line never reads your library folder.

## 7. Add a device from a device library

- **In the app:** the library window (**Add to project**), **Edit > Add device** (section *From library*), right-click empty ground on the diagram and **Add device here** (section *From library*), or Ctrl+K and type *Add from library*. In Quick mode, the window **Add device** lists the library devices after the kinds.
- **On the command line:** `harness-design-studio add-device DIR NAME… [--count N] [--as ID] [--dry-run]`. NAME is the device ID, or a device name that only one device has.

The device comes with its connectors, its pins, the parts and interface types that the project does not have, a place on the diagram and the import record of its file. This is one step that **Undo** removes.

**If the ID is used**, the tool changes nothing until you select one of these:

- **Add copies** of the device of the project (`PCDU00-R`, `PCDU00-3` …; `--count`). Copies of a device that follows the library also follow it.
- **Adopt:** link the device of the project to the library and take the version of the library (`update-device DIR ID --apply --adopt`). The app offers it only when the device does not follow the library.
- **Add the library's device under another ID** (`--as ID`). This copy does not follow the library and gets no record.

## 8. Review and update a device

When the library has a newer version of a device, the tool shows the difference. It **changes nothing until you tell it to**.

**See the state:**

- The Inspector and the Devices tab show a line such as *From ACME devices, PCDU00.device.json, up to date*. The library window has a column **Status**.
- When you open a project and a device has a newer version, a notice tells you: *1 device has a newer version in the library: PCDU00.*
- On the command line: `libraries DIR --devices`, and `explain DIR DEVICE`.

**See the difference:** click **Review…** on the notice or on the line of the device, or **Review changes…** in the library window. On the command line: `update-device DIR [NAME…]`. Each changed field is a row. The review also shows the interfaces, wires and links that the change affects, and the harnesses to generate again. The ICD of a connector and the level of a pin are library fields, so a new issue of an ICD shows as a change.

**Take it or keep yours:**

- **Take the library's version** (`update-device DIR NAME --apply`, or `--all`). This is one step that **Undo** removes, with a new record. The library fields change. The project fields stay (name, subsystem, zone, chain, place, the interfaces on the pins). The tool adds the missing parts and interface types. For a device and its copies, the update is all or nothing. The tool refuses the device, names the reason and changes nothing for:
  - a change that a released harness locks (start a new version with `new-version`),
  - a pin that a link pairs,
  - a part of a different category or pin count.
- **Keep this project's.** The tool saves nothing. The device stays *changed here* or *library changed*.
- **Save this project's to the library…** writes the version of the project into the library file ([section 9](#9-save-a-device-to-a-device-library)).

**In a build:**

- `update-device DIR --check` ends with exit code 1 while a device that follows a library is different from it.
- `imports DIR --check` ends with exit code 1 while a library file is different from its record.
- Generate, export, verify and the checks never read a library. A project generates the same with or without it.

## 9. Save a device to a device library

- **On the command line:** `harness-design-studio save-device DIR DEVICE [--library FOLDER] [--replace]`. With no `--library`, the device goes to the library of the project that has it, else to the only library of the project.
- **In the app:** *Save this project's to the library…* in the review window, or **Save selection to library…** in the library window (it writes into your library folder).

The device goes into the file that has it, else into `<ID>.device.json` at the root of the library. The tool refuses a different device with the same ID unless you give `--replace` (in the app: **Replace**). The project then gets the record of the file, so the device follows the library at once. The record shows *not committed* until you commit. The message ends with *Commit the library to share it.* The tool never commits.

## 10. Mark a device as checked

When you checked a device against its ICD, record who checked it, the date and the ICD with its version.

- **In the app:** click **Mark as checked…** in the Devices tab or the library window. Type your name. The date is today. The tool proposes the ICD when all connectors name the same document and issue. **Clear the check** removes the check. **Undo** removes each.
- **On the command line:** `harness-design-studio device-checked DIR DEVICE --by "A. Example" [--icd "ICD-TTC Issue 3"] [--date 2026-11-23]`. To remove: `device-checked DIR DEVICE --clear`.
  - `--by` is necessary. The tool takes no name from the computer.
  - With no `--icd`, the tool uses the ICD that the connectors name. If they name none or more than one, the command tells you to give `--icd`.

The check keeps a fingerprint (SHA-256) of what you checked: the kind of the device and its connectors and pins as the library has them (not its notes or labels). If the device changes later:

- The check stays. The Devices tab shows *changed since the check*, and `check` gives a warning: *TTC1 was checked by A. Example on 2026-11-23 against ICD-TTC Issue 3; its connectors or pins changed since*.
- Check the device again. The journal and **Review…** show what changed.

A release does not lock the check.

**Share the check through the library:**

1. Save the device to its library with `--replace` ([section 9](#9-save-a-device-to-a-device-library)). The library file then holds the check.
2. **Add** brings the check with the device. **Review** shows the field *checked* and takes the value of the library (also *not checked*).
3. The library window has a column **Checked**. When a device of the project is checked, the Review page and the sheet *Review* of each harness list the devices that the harness connects to, with their check.

## A worked example on the command line

`tests/test_e2e_device_library.py` runs these steps. A source project defines an on-board computer `OBC1` (connector J1 with RS-422 and a ground) and a star tracker `STR1` (RS-422) from two pinout tables. It saves the two devices into the library `acme-devices`, which has the `library.json` and `.gitignore` of [section 5](#5-set-up-a-device-library-as-a-git-repository):

```
harness-design-studio new source --template blank
harness-design-studio import-pinout source obc1.csv --device OBC1 --new-device "On-board computer" --subsystem avionics --default-part EX-MICROD-25-F --gender female
harness-design-studio import-pinout source str1.csv --device STR1 --new-device "Star tracker" --subsystem aocs --default-part EX-MICROD-9-M --gender male
harness-design-studio save-device source OBC1 --library acme-devices
harness-design-studio save-device source STR1 --library acme-devices
```

```
...
Saved OBC1 to the library ACME devices: OBC1.device.json.
Import record: devices:OBC1.device.json (SHA-256 c2796c07f477) written to imports/records.json.
  Library: ACME devices
  Library file: OBC1.device.json
  Library: not a Git repository
Commit the library to share it.
...
```

Commit the library (in `acme-devices`: `git init -b main`, `git add -A`, `git commit -m "OBC1 and STR1"`). A new project names the library and adds the two devices:

```
harness-design-studio new orbiter --template blank
harness-design-studio libraries orbiter --add ../acme-devices
harness-design-studio libraries orbiter --devices
harness-design-studio add-device orbiter OBC1 STR1
```

```
device-libraries.json written: 1 device library.
This change is outside undo and the change journal: device-libraries.json is not part of the design. Commit it with the project.
Device libraries of this project (from device-libraries.json):
  ../acme-devices: ACME devices, 2 devices, Git commit da36a44 on main

  Device  State           Library       File
  OBC1    not in project  ACME devices  OBC1.device.json
  STR1    not in project  ACME devices  STR1.device.json
Added OBC1, STR1 from the library ACME devices (OBC1.device.json, STR1.device.json).
Import record: devices:OBC1.device.json (SHA-256 c2796c07f477) written to imports/records.json.
  Library: ACME devices
  Library file: OBC1.device.json
  Library commit: da36a4448071789630bc6b3e16499b8b7af68f7c (branch main)
...
```

The commit IDs depend on the author and the time of the commit, so yours are different. Add an interface from `OBC1` to `STR1` in the app (Guided mode; no command adds an interface). Then run `generate orbiter`, `export orbiter` and `verify orbiter --outputs` (*1 interfaces and 4 wires checked: 0 error(s)*).

A colleague now gives pin 1 of J1 the function *Telemetry out, positive*, adds a fixed pin 6 *SYNC*, and commits. The project sees the change, and nothing changes yet:

```
harness-design-studio libraries orbiter --devices
harness-design-studio imports orbiter --check
harness-design-studio update-device orbiter OBC1
```

```
  Device  State            Library       File
  OBC1    library changed  ACME devices  OBC1.device.json
  STR1    up to date       ACME devices  STR1.device.json
...
devices:OBC1.device.json: the file now has SHA-256 d97c12941133, it was c2796c07f477 when it was imported. `update-device orbiter` shows what the library changed, and `--apply` takes it.
1 source(s) changed since they were imported.
OBC1: library changed. Library ACME devices, OBC1.device.json.
  Device  Connector  Pin  Field     In this project  In the library           Locked by
  OBC1    OBC1-J01   1    function  -                Telemetry out, positive  -
  OBC1    OBC1-J01   6    pin       no               yes                      -
  Generate again: W001 is a draft on a changed connector and will be out of date.
1 device differs from the library. Nothing was changed; add --apply to take the library's version.
```

`imports orbiter --check` and `update-device orbiter --check` end with exit code 1. `update-device` with no `--check` ends with 0 and changes no file. Take the change, then generate again:

```
harness-design-studio update-device orbiter OBC1 --apply
harness-design-studio update-device orbiter --check
harness-design-studio generate orbiter
```

```
...
Took the library's version of OBC1: 2 changes.
Import record: devices:OBC1.device.json (SHA-256 d97c12941133) written to imports/records.json.
  Library: ACME devices
  Library file: OBC1.device.json
  Library commit: c0ced3b10d1454034439aebb9d3d969cfb9ca962 (branch main)
OBC1: up to date. Library ACME devices, OBC1.device.json.
STR1: up to date. Library ACME devices, STR1.device.json.
Every device that follows a library is up to date.
0 added, 1 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
1 interfaces and 4 wires checked: 0 error(s)
```

Pin 1 keeps its interface IF-001, because that field belongs to the project. A second `generate` changes no file. The same steps in another folder give the same project files.

**After a release.** When W001 is released (`release orbiter W001 …`), the tool refuses a library change of a pin that W001 uses, and changes nothing of the device:

```
harness-design-studio update-device orbiter OBC1 --apply
```

```
OBC1: library changed. Library ACME devices, OBC1.device.json.
  Device  Connector  Pin  Field     In this project          In the library  Locked by
  OBC1    OBC1-J01   1    function  Telemetry out, positive  Telemetry +     W001
error: OBC1: Pin 1 of OBC1-J01 cannot change. Connector OBC1-J01 is used by W001, which is released. W001 is released (version 1.0.0); start a new version to change it. Nothing of OBC1 was changed.
```

The exit code is 1. Start a new version of W001 (`new-version`), then apply.

## Subsystems on the command line

The command line can also save and add subsystems ([`CLI.md`](../CLI.md)). With the practice project `wheel-link` (`harness-design-studio new wheel-link --template first-steps`):

```
mkdir library
harness-design-studio export-subsystem wheel-link library/wheel-drive.json --device PCDU1 --device RW1 --name "Wheel drive" --description "A power unit and a reaction wheel"
harness-design-studio export-devices wheel-link library/devices.json --device OBC1
```

```
Saved subsystem 'Wheel drive' (2 device(s), 5 connector(s), 0 connection(s)) to library/wheel-drive.json.
Saved 1 device(s) (4 connector(s)) to library/devices.json.
```

- The folder of the file must exist. If not, the command stops with *the folder library does not exist; make it first or choose another place.*
- The subsystem has 0 connections because `first-steps` joins its devices with interfaces.
- The tool does not replace a subsystem file that exists unless you give `--replace`. `export-devices` adds to a device file. It needs `--replace` only to replace a different device with the same ID.

In another project:

```
harness-design-studio new second --template blank
harness-design-studio import-subsystem second library/wheel-drive.json --show
harness-design-studio import-subsystem second library/wheel-drive.json --dry-run
harness-design-studio import-subsystem second library/wheel-drive.json
```

```
Wheel drive: 2 device(s), 5 connector(s), 0 connection(s)
A power unit and a reaction wheel
PCDU1: Power unit 1
RW1: Actuator (wheel) 1
Read 2 device(s) of subsystem library from wheel-drive.json (sha256 44bf055efff5).
PCDU1: OK as PCDU1 (3 connector(s), 33 pin(s))
RW1: OK as RW1 (2 connector(s), 30 pin(s))
0 connection(s) between the new devices.
Dry run: nothing was changed.
Read 2 device(s) of subsystem library from wheel-drive.json (sha256 44bf055efff5).
PCDU1: OK as PCDU1 (3 connector(s), 33 pin(s))
RW1: OK as RW1 (2 connector(s), 30 pin(s))
0 connection(s) between the new devices.
Added subsystem 'Wheel drive': 2 device(s), 0 connection(s).
Import record: subsystem:wheel-drive.json written to imports/records.json.
```

If you run the last command again, the devices come in as `PCDU1-2` and `RW1-2`, with a `note:` line for each.

`import-devices DIR FILE` reads any device library file ([define a device](define-a-device.md#use-a-device-in-another-project)). It is different from `add-device`:

- It reads the one file that you name, not the libraries of the project.
- It gives a used ID the next free ID (`GYRO1-2`) and does not ask. This copy does not follow the library.

Use `add-device` for a device that must follow the changes of the library.

## Share the library: a drive or a Git repository

The library is files, so each way to share files shares it.

- **A Git repository** (best for a device library, [section 5](#5-set-up-a-device-library-as-a-git-repository)). The tool writes sorted files, so Git shows only what changed. A colleague saves, commits and pushes. The others pull, then click **Refresh** in the library window or run `update-device` ([use Git and CI](use-git-and-ci.md)). A library in the project folder (for example a Git submodule) also works.
- **A shared drive.** Each person selects the folder on the drive. The tool does not lock the folder, so two people who save at the same time can overwrite a file. Agree who saves, or save one device in each file and let the owner of the library do the saving.
- **The drive is not connected or the folder moved.** The window says *The folder … does not exist. Is the drive connected?* Your project does not change. The window names a file that it cannot read, under the folder line, and lists the other files.

## Limits

- **Only a device with the same ID as in the library follows it.** If you renamed a device in the project (`PCDU1` from `PCDU00` of the library), it is not linked: the tool cannot know that it came from the library. Its copies (`PCDU00-R`, `PCDU00-3`) follow.
- **No common base.** The tool compares the device of the project with the version of the library today. It does not keep the version that you added. When the project and the library both changed a device, the tool cannot tell which side changed a field. The review shows the two sides, and you select.
- **A tool older than 2.2.0 can save `<ID>.json`** next to `<ID>.device.json`. This tool then finds the device in two files and offers it from neither; the message names the two files. Update the tool of all the team, or delete the older file.
- **A hand-edited `imports/records.json`** can break a link. The device then shows *same ID, not from the library*, never a wrong update. `update-device DIR ID --apply --adopt` links it again.

## What the program never does

- It never uses a network, and never copies or sends the library folder.
- It never writes into the library folder unless you click **Save** or run `save-device`. It never commits.
- It never takes a newer version of a device by itself.
- It never decides the approval of a part. It adds the status of the file, and an update does not change it.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| The list is empty, and the folder is correct. | The `format` field of the files must be `harness-device-library` or `harness-subsystem-library`. The files must be not more than two levels below the folder. Click **Refresh**. |
| A file is listed as a problem. | The line under the folder tells why (not valid JSON, a newer version, no devices, a device in two files). Open it in a text editor. Usually the file was copied only partly from a drive. |
| A subsystem has no connections. | When you saved, a connection with an end on a device that you did not select was left out (the Save window shows how many). Select each device of the subsystem before you save. |
| The devices came in with other IDs. | The IDs were used in the project. The devices of a subsystem get the next free ID. For a single device, you selected *Add the library's device under another ID*. You can rename them in the Devices tab, but a renamed device does not follow the library ([limits](#limits)). |
| No notice and no line on the device. | The project names no library, or the device does not come from one (no record). Name the library in **Settings > Project**, then review the device and select **Take the library's version** to adopt it. |
| The command line does not see the library that the app sees. | The command line never reads your library folder. Name the library in `device-libraries.json`, or give `--library FOLDER`. |
| `.bak` files show in Git. | Add `*.bak` to the `.gitignore` of the library. |
| **Add copies** is off. | The number is not more than the number of devices that exist, the device is a copy, or the project is read-only. |

Next: [define a device](define-a-device.md), [redundancy and zones](redundancy-and-zones.md), [connect two connectors](connect-two-connectors.md)

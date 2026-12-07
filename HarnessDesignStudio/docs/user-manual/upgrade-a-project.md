# Upgrade a project

This page tells you how to upgrade a project that an older version of the tool saved. The tool saves projects in **format 5** (since 5.0.0; format 5 is frozen). A project in format 1, 2, 3 or 4 must get one upgrade. This page tells you what changes in the folder, and what the older versions of the tool do with the project after the upgrade.

| Tool versions | Project format | Upgrade to format 5 |
| --- | --- | --- |
| 1.17.1 and older | 1 | all the steps ([7](#7-from-format-2-to-format-3-300), [8](#8-from-format-3-to-format-4-400), [9](#9-from-format-4-to-format-5-500)), and the journal file changes |
| 2.x | 2 | all the steps from [7](#7-from-format-2-to-format-3-300) |
| 3.x | 3 | the steps [8](#8-from-format-3-to-format-4-400) and [9](#9-from-format-4-to-format-5-500) |
| 4.x | 4 | the step [9](#9-from-format-4-to-format-5-500) |
| 5.x | 5 | no upgrade |

The tool does all the steps in one upgrade.

## Contents

- [Before you start](#before-you-start)
- [1. See whether a project needs the upgrade](#1-see-whether-a-project-needs-the-upgrade)
- [2. Upgrade in the editor](#2-upgrade-in-the-editor)
- [3. Upgrade on the command line](#3-upgrade-on-the-command-line)
- [4. What changed in the folder](#4-what-changed-in-the-folder)
- [5. What the older versions do](#5-what-the-older-versions-do)
- [6. Go back](#6-go-back)
- [7. From format 2 to format 3 (3.0.0)](#7-from-format-2-to-format-3-300)
- [8. From format 3 to format 4 (4.0.0)](#8-from-format-3-to-format-4-400)
- [9. From format 4 to format 5 (5.0.0)](#9-from-format-4-to-format-5-500)

## Before you start

- **The upgrade changes no design data.** It writes the new format number. From format 1 or 2, it also changes the revision letters into versions ([7](#7-from-format-2-to-format-3-300)). From format 1, it also moves the change journal from `journal.json` to `journal.jsonl`.
- **The upgrade checks itself.** After the write, it reads the project again and compares the model hash, the findings, the released baselines and a full export. If one of them is different, it puts all the files back.
- **After the upgrade, the older versions cannot edit the project.** They open it read-only ([section 5](#5-what-the-older-versions-do)). If other persons edit the project, agree first that all of them use 5.0.0 or later.
- **With Git,** commit your work before you upgrade. Then the upgrade is one commit of its own.

The commands below use the folder `wheel-link`. Put the name of your folder in its place.

## 1. See whether a project needs the upgrade

A command that saves (`generate`, an import, `override`, `release` and the others) refuses a project in an older format, and writes nothing:

```
harness-design-studio generate wheel-link
```

```
0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
error: This project is in format 1, older than this tool writes (format 5), so nothing was saved. Upgrade it first: `harness-design-studio migrate DIR` (`--dry-run` shows what changes), or open it in the editor and choose Upgrade.
```

- The exit code is 2. No file changed.
- The `error:` line goes to the error output. The other lines go to the standard output. In a terminal they show in this order. In a log file (`> log.txt 2>&1`), the `error:` line can come first.
- `validate`, `check`, `drc` and `export` read a project in an older format and do not upgrade it. `validate` and `check` show:

  ```
  INFO    migrated: The project is in format 1; this tool read it as format 5 in memory. Nothing was changed on disk. To edit it, upgrade it first: `harness-design-studio migrate DIR` (`--dry-run` shows what changes), or open it in the editor and choose Upgrade. [project.json]
  ```

- A project in format 5 needs no upgrade. `harness-design-studio migrate wheel-link` then shows `Already up to date.`

## 2. Upgrade in the editor

1. Open the project (**Open project…** on Home, or **File > Open project…**).
2. The editor asks one time, in the window **Older project format**: *This project is in format 1. Upgrade? A copy of the original stays in .migration-backup-v1. Older tools can no longer edit it.* The format and the folder name are those of your project.
3. Click one of the buttons:
   - **Upgrade** upgrades the project and checks it. Then the app shows *Upgraded from format 1 to 5. The original files are in .migration-backup-v1.* If the outputs come from an older version, the message adds: *The outputs were written by version … : export them again once with this version.*
   - **Open read-only** opens the project and changes nothing. The banner above the diagram shows *This project is in format 1, so it is open read-only. Upgrade it to edit it.* Its button **Upgrade…** asks the question again.
   - **Cancel** opens nothing. **Cancel** is the default button.

If the upgrade fails, the app shows *The project was not upgraded:* and the reason, and the files stay as they were.

The app steps come from the code and the tests of the program (`tests/test_gui_upgrade.py`). Nobody did them on a real screen.

## 3. Upgrade on the command line

1. Look first. `--dry-run` writes nothing. For a project of 1.17.1:

   ```
   harness-design-studio migrate wheel-link --dry-run
   ```

   ```
   Project format 1; this tool writes format 5.
   Files that would change (6):
     changed  config/titleblock.json
     removed  journal.json
     new      journal.jsonl
     changed  physical/harnesses/W001.json
     changed  physical/harnesses/W002.json
     changed  project.json
   Objects by kind, before and after:
     box connectors: 9 -> 9
     ...
     journal entries: 4 -> 5
     ...
   Model hash: not comparable before; after <hash>.
   Harness revisions that become versions (format 3):
     W001: revision A → version 1.0.0
     W002: revision A → version 1.0.0
   Only the versions change (each read as its place: the same design, findings and released harnesses): yes.
   Each version is the mapping of its revision: yes.
   The journal gets one entry: "migrated from format 1".
   Note: Format 1 cannot be read as it is by this version: its harness revisions become versions, which changes the model hash once. The step is checked on the files instead, with each version read as its place (the same design, findings and released harnesses) and each version against the mapping; the exports are not compared with the old reading.
   Nothing is lost. Nothing was written.
   ```

   The dry run lists the files that change, the objects of each kind before and after, and the values that the tool cannot carry over. It ends with exit code 0 only if nothing is lost.

2. Upgrade:

   ```
   harness-design-studio migrate wheel-link
   ```

   ```
   Migrated; the original files are kept in a .migration-backup-* folder.
   Format 1 to 5. Record: .migration-backup-v1/MIGRATION.json.
   Checked: only the harness revisions changed, into versions (the same design, findings and released harnesses with each version read as its place; each version the mapping of its revision); after the write the same model hash, findings and export as the upgrade in memory.
     W001: revision A → version 1.0.0
     W002: revision A → version 1.0.0
   ```

3. Read the lines that follow, if there are some:
   - If `.gitattributes` did not have the line for the journal, the tool adds it and shows: ``The journal is now journal.jsonl (one entry per line); .gitattributes says `journal.jsonl merge=union`, so Git keeps both sides' entries of a merge. Commit both files.``
   - If an older version wrote the files in `outputs/`, the tool shows, for example: ``The outputs in outputs/ were written by version 4.4.0: export them again once with this version (`harness-design-studio export DIR`), because `verify --outputs` compares them with the version that runs.`` Export again ([section 4](#4-what-changed-in-the-folder)).
4. If the check after the write finds a difference, or if the write fails, the tool puts all the files back from the backup. It tells you so and ends with exit code 1.

## 4. What changed in the folder

- `project.json` has `"schema_version": 5` and the version of the tool that saved it.
- The journal gets one entry *migrated from format N*. From format 1, the journal moves from `journal.json` to `journal.jsonl` (one entry on each line), with all its entries. A save adds lines only at the end. Thus Git can merge the journal of two branches ([use Git and CI](use-git-and-ci.md#the-change-journal-after-a-merge)).
- `.gitattributes` has the line `journal.jsonl merge=union`. Git then keeps the lines that both sides of a merge added.
- From format 1 or 2, the harnesses, the baselines and the change log have versions in place of revision letters ([7](#7-from-format-2-to-format-3-300)).
- `.migration-backup-v<N>/` (N is the old format) holds the original files and the record `MIGRATION.json`. The record gives the formats, the tool version, the SHA-256 of each file before and after, the model hash and the counts. Git ignores this folder and the `.bak` files (they are in the `.gitignore` of the project). Keep the folder until you have examined the upgraded project. Then you can delete it.

The upgrade does not change the files in `outputs/`. If an older version wrote them, export them again with the new version:

```
harness-design-studio export wheel-link
```

The reason: `outputs/system/provenance.json` gives the version of the tool that wrote the outputs. `harness-design-studio verify wheel-link --outputs` compares it with the version that runs. On outputs of 4.4.0, it fails before and after the upgrade:

```
error: [out_provenance] system/provenance.json differs from the design: tool_version.
2 interfaces and 6 wires checked: 1 error(s)
```

After the export, `verify --outputs` passes again.

With Git, commit the result:

```
git add -A
git commit -m "Upgrade the project to format 5"
```

## 5. What the older versions do

After the upgrade, an older version opens the project read-only. These results come from 1.17.1, 2.4.0, 3.1.0 and 4.4.0 on an upgraded project.

- `validate` shows, for example with 4.4.0:

  ```
  WARNING newer_version: This project was saved by a newer version of the tool (format 5; this tool understands up to 4). It is opened read-only. [project.json]
  ```

- `generate` and `export` refuse the project with exit code 2:

  ```
  error: this project is read-only (saved by a newer tool version).
  ```

- Versions 1.x and 2.x do not know versions of a harness. They put aside each harness that has a version as a damaged file (*version: Extra inputs are not permitted*). Then `generate`, `export`, `drc` and `journal` refuse the project with exit code 2 (*error: the project has damaged files (first: …)*).
- Version 4.x puts aside each object that has a key of format 5 ([section 9](#9-from-format-4-to-format-5-500)).

Thus all the team must upgrade at the same time.

## 6. Go back

- **With Git:** go back to the commit before the upgrade.
- **Without Git:**
  1. Copy the files of `.migration-backup-v<N>/` back into the project folder.
  2. Delete `MIGRATION.json` from the project folder.
  3. Delete each file that the upgrade made new. The dry run lists these files as `new`. Examples: `journal.jsonl` from format 1, and each baseline under its new name from format 1 or 2 (`baselines/W001/W001.1.0.0.json`, next to `W001.A.json`).

The project is then in its old format again, and the old version can edit it. All data that you entered after the upgrade is lost. The line `journal.jsonl merge=union` in `.gitattributes` can stay. It has no effect on a project without that file.

## 7. From format 2 to format 3 (3.0.0)

**What changes.** A harness has a version MAJOR.MINOR.PATCH in place of a revision letter. The step gives each letter its version by its position: **the Nth letter is N.0.0** (A is `1.0.0`, B is `2.0.0`, AA is `27.0.0`). This applies to the harness, to each of its baselines and to each change-log entry. The keys `revision` become `version` ([versions](versions.md#the-letters-of-2x)). Nothing else of the design changes.

- The dry run lists each mapping (`W001: revision A → version 1.0.0`). It cannot compare the model hash before and after (`Model hash: not comparable before`), so it checks that only the versions change.
- If a revision is not a letter (`A1`, `-`), the tool does not guess. The dry run names it and ends with exit code 1:

  ```
  Could not be carried over:
    harness W002: revision 'A1' is not a letter, so its version is not guessed. Give it with --set-version W002:A1=VERSION.
  Nothing was written, and the upgrade is refused while this stands.
  ```

  Give the version with `--set-version`, then upgrade:

  ```
  harness-design-studio migrate wheel-link --set-version W002:A1=1.1.0
  ```

  ```
  Migrated; the original files are kept in a .migration-backup-* folder.
  Format 2 to 5. Record: .migration-backup-v2/MIGRATION.json.
  ...
    W001: revision A → version 1.0.0
    W002: revision A1 → version 1.1.0
  ```

- The record `MIGRATION.json` gives each mapping.
- A file that an older version wrote has *Revision* in place of *Version*, and `system/revision_report.md` in place of `system/version_report.md`. Export again.
- **Git branches.** Upgrade the main branch first. If you merge a branch in format 2 later, `merge-fix` corrects the old keys and letters ([versions](versions.md#after-a-merge-with-a-branch-of-2x)).

## 8. From format 3 to format 4 (4.0.0)

**What changes.** Format 4 can hold the rows of pins on the face of a connector ([pin rows of a connector](pin-rows-of-a-connector.md)). The step writes the number in `project.json` and nothing else. No project has rows before format 4, and the tool does not write the new key while it has no value. Thus this step changes no model hash, no finding and no output file:

```
harness-design-studio migrate wheel-link --dry-run
```

```
Project format 3; this tool writes format 5.
Files that would change (2):
  changed  journal.jsonl
  changed  project.json
Objects by kind, before and after:
  ...
Model hash: <hash> -> <hash> (equal).
A full export before and after: identical.
The journal gets one entry: "migrated from format 3".
Nothing is lost. Nothing was written.
```

A project without a change journal has only `project.json` in the list.

- **The outputs.** Since 4.0.0, `system/export.json` has `format_version` 2 and no key `revision`. Thus `verify --outputs` fails on the outputs of 3.x until you export again.
- **Older versions.** Once a part or a connector has rows, version 3.x puts each of them aside as a damaged file (*row_layout: Extra inputs are not permitted*).
- **Git branches.** The files of a branch in format 3 are correct in format 4 (no key changed its name). Thus a merge needs no rewrite. Upgrade the main branch first, then update the other branches before you merge them.

## 9. From format 4 to format 5 (5.0.0)

**What changes.** Format 5 can hold these fields:

- where the lengths of a cable connector are measured to, and how deep a connector is ([lengths to the face](lengths-to-the-face.md));
- the current through each device pin ([define a device](define-a-device.md#the-current-of-a-pin-since-500));
- a junction in a connection and the splice in its harness ([connect two connectors](connect-two-connectors.md#a-junction-one-pin-to-several-since-500));
- where a shield end lands ([edit a wire](edit-a-wire.md), [enter the build data](enter-the-build-data.md#3a-cable-ends-and-shield-ends-since-500));
- the checked state of a device ([use the library](use-the-library.md#10-mark-a-device-as-checked)).

The step writes the number in `project.json` and nothing else. No project has a key of format 5 before format 5, and the tool does not write a new key while it has no value. Thus this step changes no model hash, no finding and no output file:

```
harness-design-studio migrate wheel-link --dry-run
```

```
Project format 4; this tool writes format 5.
Files that would change (2):
  changed  journal.jsonl
  changed  project.json
Objects by kind, before and after:
  ...
Model hash: <hash> -> <hash> (equal).
A full export before and after: identical.
The journal gets one entry: "migrated from format 4".
Nothing is lost. Nothing was written.
```

```
harness-design-studio migrate wheel-link
```

```
Migrated; the original files are kept in a .migration-backup-* folder.
Format 4 to 5. Record: .migration-backup-v4/MIGRATION.json.
Checked after the write: same model hash, same findings, baselines untouched, identical export.
```

In the editor, if you click **Open read-only**, **Settings > Project** and all other edits stay off until you upgrade.

- **The outputs.** A project without data of format 5 writes the same files as 4.x, but with the new version stamp. Export again.
- **Older versions.** When the project holds data of format 5, version 4.x puts aside some objects as damaged files. These are the objects with a key that it does not know. Examples: a harness with a face end or a shield place, a part with a depth, a device connector with a pin current, a checked device. 4.4.0 reads a connection with a junction as the error `link_pin_reused` (*Link 'L1' pairs pin '1' of connector 'PCDU1-J01' more than once. A pin belongs to one pair.*). `validate` then lists these errors with exit code 1. `generate`, `export` and `drc` refuse the project with exit code 2 (*error: the project has damaged files (first: …); nothing was checked. Run `harness-design-studio validate` to see them.*).
- **The library files.** Some keys of format 5 can be in a library file: a depth, a pin current or a check. The tool writes a device library file with such a key as version 4. A subsystem file with such a key is written as version 3. A tool of version 4.x refuses such a file (*The file is version 4; this program reads version …*) and reads the other files. Thus a `save-device` of a device with such a key cuts the library off from the team members who did not update.
- **Lengths to the face.** The step writes no `length_to`: each length stays a length to the rear, as 4.x calculated it. If your segment lengths go to the mating faces, set `model.length_reference` to `face` after the upgrade. Then give the parts their depths ([lengths to the face](lengths-to-the-face.md)). The length note of the build workbook tells you which ends are faces.
- **Git branches.** The files of a branch in format 4 are correct in format 5 (no key changed its name). Thus a merge needs no rewrite. Upgrade the main branch first, then update the other branches before you merge them.

Next: [use Git and CI](use-git-and-ci.md), [override a value and keep a history](override-and-keep-a-history.md) (the change journal), [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md#this-project-is-in-format-n-older-than-this-tool-writes-format-5-so-nothing-was-saved)

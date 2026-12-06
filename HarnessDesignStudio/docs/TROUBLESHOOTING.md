# Troubleshooting

This page is for each user who gets an error message. It gives the exact text of the message, the cause and the fix, in the sequence in which you usually meet them.

## Contents

- [How this page was made](#how-this-page-was-made)
- [Exit codes: what 0, 1 and 2 mean](#exit-codes-what-0-1-and-2-mean)
- [Installing](#installing)
- [Starting](#starting)
- [Creating a project](#creating-a-project)
- [Generating](#generating)
- [Checking](#checking)
- [Importing](#importing)
- [Exporting](#exporting)
- [Releasing](#releasing)
- [Where do my files go, and how do I start over?](#where-do-my-files-go-and-how-do-i-start-over)

## How this page was made

The tool printed each message below; most were made again with 5.1.1 on Ubuntu 24.04. `<hash>` is a model hash (it changes with each version). Where the page says *not run*, the text comes from [`INSTALL.md`](INSTALL.md) or from the message list of the app. Other versions can use other words ([changelog](../CHANGELOG.md)). Questions that are not errors: [`FAQ.md`](FAQ.md). Words: [`GLOSSARY.md`](GLOSSARY.md).

## Exit codes: what 0, 1 and 2 mean

Each `harness-design-studio` command ends with a number. Read it with `echo $?`. Scripts and CI use it. The full table is in [`CLI.md`](CLI.md).

| Code | Meaning | Example to try |
| --- | --- | --- |
| 0 | The command worked. Warnings are permitted. | `harness-design-studio validate demo` |
| 1 | The project has errors, or a step is **blocked** (a release, an import with bad rows, an export with nothing to export). The tool understood your command: the design or the data is the problem. | `harness-design-studio export demo` before `harness-design-studio generate demo` |
| 2 | **Usage error**: a wrong word, a missing argument, a folder that is not a project, a file that the tool cannot read, or a project with **damaged files**. Each command that reports on a project or changes it refuses a damaged project, except `validate` and `check`: they list the damage and end with 1. | `harness-design-studio generate notproj` |
| 130 | **Interrupted** with Ctrl-C. The command prints `interrupted. If it was saving, run `harness-design-studio validate` to check the project.` and no Python traceback. | press Ctrl-C during a long `harness-design-studio export` |

```
harness-design-studio validate demo
echo $?
```

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 9 connectors, 0 harnesses: 0 error(s), 0 warning(s).
0
```

Two commands use 1 in a way that can surprise you:

- `harness-design-studio drc` ends with 1 when an **error** is open. Warnings still give 0.
- `harness-design-studio config` ends with 1 while an engineering value is missing. This is normal for a new project.

If a reader closes the pipe (`harness-design-studio generate demo | head -1`), the command does not stop: it finishes and saves. Only its output is lost.

## Installing

### `harness-design-studio: command not found`

```
bash: line 1: harness-design-studio: command not found
```

(In a terminal where you type, the part `line 1:` is not there.) The shell does not find the program `harness-design-studio`, or its short name `harness`. The cause depends on how you installed:

- **`.tar.gz` install (way B of [`INSTALL.md`](INSTALL.md)):** `~/.local/bin` is not on your `PATH`. Fix it one time: `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc`, then `. ~/.bashrc` (or log out and log in again).
- **Source install or pip install into a virtual environment (way C):** the environment is not active in this terminal. Run `. .venv/bin/activate` in the folder where you made it.
- **Nothing installed yet:** start at [`INSTALL.md`](INSTALL.md).

Check with `harness-design-studio --version`. It prints the version, for example `harness 5.3.0`.

### I am on Windows or a Mac

The tool runs on **Ubuntu 24.04 or newer, 64-bit x86**, and on **Windows 10 and 11 (64-bit)** only (decision D-149).

- Ubuntu: [`INSTALL.md`](INSTALL.md), way A or B. Check your system with `lsb_release -rs` (it must print 24.04 or higher).
- Windows: [`INSTALL.md`](INSTALL.md), way D. The Windows packages have no Windows code-signing certificate, so Windows SmartScreen shows *Windows protected your PC*. Select **More info**, then **Run anyway**.
- **macOS is not supported** (decision D-168). There is no package, and nothing is built or tested for it. The old releases 1.2.0 to 1.5.0 have macOS disk images on GitHub, but nobody maintains them. If you use them, the risk is yours.
- Other Linux distributions and Ubuntu 22.04 and older are not supported.

### `E: Unable to locate package ./harness-design-studio_...` or `dpkg: dependency problems`

Not run for this page; the text comes from [`INSTALL.md`](INSTALL.md).

- Run `sudo apt install ./harness-design-studio_<version>_amd64.deb` in the folder that holds the file. Keep the `./` in front of the name.
- For `dpkg: dependency problems`, run `sudo apt install -f`. It installs the missing system libraries from your normal Ubuntu sources.

### `install.sh` says there is nothing to install

Not run for this page. You ran `install.sh` from the source tree. Run it from the folder of the unpacked `.tar.gz`. See [`INSTALL.md`](INSTALL.md).

## Starting

### Qt cannot load the "xcb" platform plugin

The app printed this on a computer without the Qt system libraries and without a screen:

```
qt.qpa.plugin: From 6.5.0, xcb-cursor0 or libxcb-cursor0 is needed to load the Qt xcb platform plugin.
qt.qpa.plugin: Could not load the Qt platform plugin "xcb" in "" even though it was found.
This application failed to start because no Qt platform plugin could be initialized. Reinstalling the application may fix this problem.
```

The command ended with exit code 134 (aborted). **Cause:** a system library that Qt needs is missing, or there is no screen. A normal Ubuntu desktop has these libraries. A container or a server image does not. **Fix** (from [`INSTALL.md`](INSTALL.md)):

```
sudo apt install libegl1 libgl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0
```

- The packaged app checks for the three libraries that it cannot bring with it (`libgl1`, `libegl1`, `libxcb1`) before it starts. It names the missing library and gives the `sudo apt install` line, in the terminal and, when you started it from the menu, in a small window. `harness-design-studio-gui --check-system` does only this check.
- Messages about `libEGL` or `libxkbcommon` have the same fix.
- Over SSH, the app has no screen. Use the command line tool `harness-design-studio` over SSH, or start the app on the computer itself. The command line tool never needs these libraries.

### `harness-design-studio-gui --selftest` does not print `selftest ok`; it opens the app

Only the **packaged** editor (`harness-design-studio-gui` of the `.deb` and `.tar.gz` installs) has `--selftest`. The editor of a source or pip install has the same name, but it does not know the option and starts the app. Run offscreen (`QT_QPA_PLATFORM=offscreen harness-gui --selftest`, the old name of that program), it printed

```
This plugin does not support propagateSizeHints()
```

and then continued to run until it was stopped after 15 seconds.

- To check a source install, use `harness-design-studio --version` and, for developers, `pytest`.
- To check a packaged install, use `harness-design-studio-gui --selftest`. It must print `selftest ok` (not run for this page).

### The window is blank, tiny, or closes immediately

- Run `harness-design-studio-gui --selftest` in a terminal (packaged install) and read the message. If it names `xcb`, `libEGL` or `libxkbcommon`, install the libraries above.
- If the window is tiny or the text is too small, use **Settings > Appearance > Interface size** (or **View > Interface size**).
- To reset the scale, theme, layout and the list of recent projects, delete the settings file: `~/.config/HarnessDesigner/HarnessDesigner.ini` on Ubuntu (**Settings > About** names the file on each system). The file holds no device, interface or part data.

### The app shows problems in many places, or no problems at all

This is not an error. The **problem notices** (the button **Problems (n)**, the counts, the status chip, the badges, the *out of date* banner) are on for the Electrical engineer and the AIT engineer, and off for the Systems engineer and in Quick mode. **View > Show problem notices** (also **Settings > Editing**) turns them on or off for each role. With them off, the **Check** button, the **Checks** area and the Problems panel (Ctrl+Shift+M) still show each problem. Banners that tell why you cannot do something (read-only, locked, damaged files, sample project) always stay.

See [read and fix problems](user-manual/read-and-fix-problems.md#turn-the-problem-notices-off).

### The app opens on "What to do next" and the tree, the Inspector and the Problems panel are not there

This is not an error. You work as a **Systems engineer** (an AIT engineer opens on the same page). The tree, the Inspector and the Problems panel are closed at the start, and the rail lists only Next step, Model, Checks, Versions and Settings.

- **Show panels** opens the tree and the Inspector. **Show everything**, or **View > Role > Electrical engineer**, shows each area and panel. The **Role** button and **Settings** (*Role*) also change the role.
- The **Go** menu opens each area in each role, for example **Go > Go to Home** (Ctrl+7). The Problems panel is **Ctrl+Shift+M**.
- If the rail has only *Home*, *Model* and *Settings* and the top bar shows a **Quick** marker, **Quick mode** is on. Click the marker, or select **View > Quick mode**.

See [choose your role](user-manual/choose-your-role.md).

### A banner says "Read-only: ..."

The banner tells the cause:

| Banner | Cause |
| --- | --- |
| *Read-only: this project was saved by a newer version of the tool. You cannot change it here.* | A newer tool saved the project (cause 1 below). |
| *Read-only: this project is open in another window. You cannot change it here.* | Cause 2 below. |
| *Read-only: this project cannot be locked for editing here (a read-only folder or no permission). You cannot change it here.* | Cause 3 below. |
| *Read-only: this project was saved by a newer version of the tool, or is open in another window. You cannot change it here.* | Cause 1 or 2 (the words of 1.17.1 and older). |
| *This project is in format N, so it is open read-only. Upgrade it to edit it.*, with the button **Upgrade…** | An older version saved the project, and you selected **Open read-only**. **Upgrade…** asks the question again ([upgrade a project](user-manual/upgrade-a-project.md#2-upgrade-in-the-editor)). |

Nothing was changed. The three causes:

1. **A newer tool saved the project.** On the command line, `validate` gives a warning and the commands that change the project refuse. This is the output for a project marked as format 99 (`project.json` was edited for the test):

   ```
   harness-design-studio validate newer
   ```

   ```
   INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
   WARNING newer_version: This project was saved by a newer version of the tool (format 99; this tool understands up to 5). It is opened read-only. [project.json]
   3 devices, 2 interfaces, 9 connectors, 0 harnesses: 0 error(s), 1 warning(s).
   ```

   ```
   harness-design-studio generate newer
   ```

   ```
   error: this project is read-only (saved by a newer tool version).
   ```

   The exit code is 2. `harness-design-studio migrate newer` gives the same error. **Fix:** install the newer tool (see [`INSTALL.md`](INSTALL.md)). `harness-design-studio validate` of the older tool can still read the project. Do not edit `project.json` by hand to remove the warning.

   A 4.x tool shows *format 5; this tool understands up to 4* for a project in format 5. When the project holds data of format 5 (a face end, a depth, a pin current, a shield place, a checked device), 4.x also sets each object with such a key aside as a damaged file (*Extra inputs are not permitted*) and refuses `generate`, `export` and `drc` ([upgrade a project](user-manual/upgrade-a-project.md#9-from-format-4-to-format-5-500)). A 3.x tool does the same with format 4 (*row_layout: Extra inputs are not permitted*).
2. **The project is open in another window.** See ["Project already open"](#project-already-open--this-project-is-already-open-in-another-instance-of-the-tool).
3. **The folder cannot be locked for editing here** (read-only media, a folder where you cannot write). The editor opens the project read-only and says so in a note ("This project was opened read-only because it cannot be locked for editing here: ..."). Copy the project to a folder where you can write, or use **Save As**. A journal restore and a reload after a change on disk keep a read-only window read-only. **Discard** or **Save As** in that window never deletes the autosave journal of another window.

### "This project is in format N, older than this tool writes (format 5), so nothing was saved"

You ran a command that saves (`generate`, an import, `override`, `release` and the others) on a project that an older version saved. The command does not upgrade the project. It prints, for example for a project in format 4:

```
error: This project is in format 4, older than this tool writes (format 5), so nothing was saved. Upgrade it first: `harness-design-studio migrate DIR` (`--dry-run` shows what changes), or open it in the editor and choose Upgrade.
```

The exit code is 2, and no file changes. **Fix:**

1. Look first: `harness-design-studio migrate DIR --dry-run`.
2. Upgrade: `harness-design-studio migrate DIR`. It keeps the original files in `.migration-backup-vN/` (N is the old format) and checks itself ([Use Git and CI](user-manual/use-git-and-ci.md#other-helpers)).

After the upgrade, an older version opens the project read-only. `validate`, `check`, `drc` and `export` read an older project and do not upgrade it. The full procedure for each format, with the output: [Upgrade a project](user-manual/upgrade-a-project.md).

### "Project already open" / "This project is already open in another instance of the tool"

The dialog of the app says: *This project is already open in another window or session. Close it there first, or open this copy read-only.* with the button **Open read-only**. On the command line, while another session holds the lock:

```
harness-design-studio generate lk
```

```
error: This project is already open in another instance of the tool (process 4242). Close it there first (lock file: 'lk/.harness.lock').
```

The exit code is 1. Commands that only read (for example `harness-design-studio validate lk`) still work.

**Cause:** the app and each command that changes a project take the same lock (`.harness.lock` in the project folder), so they never write at the same time.

**Fix:** close the other window, or wait until the other command ends.

- The tool takes over a lock that a crashed session left on the same computer, also after a restart.
- The tool cannot check a lock from another computer (a shared drive) or another user account, so it treats the lock as alive. The error then is: `error: This project is already open on another computer or in another user account, or one of them (or an older version of the tool) left it locked. That cannot be checked from here. If you are sure nobody has it open, delete the lock file 'lk/.harness.lock' and try again.` If you are sure that nobody has the project open, delete that `.harness.lock` file.
- If the editor cannot take the lock at all (for example on read-only media), it opens the project **read-only**, with a note.

### "This project has problems" (the recovery view)

The banner of the app:

```
Parts of this project could not be loaded. Everything else was loaded. The original folder is protected.
```

In the window: *Some parts could not be loaded. Everything else was loaded. The original folder is protected: it cannot be overwritten.* One or more files are damaged. The app shows what it could read.

**Fix:**

1. Click **Save salvaged copy…** to write a clean copy to a new folder. The parts that could not be loaded go word for word into `quarantine.json` and `quarantine/files/` next to it, so nothing is lost.
2. Repair the original, or get it back from Git.

On the command line, the same damage looks like this (a device file cut in the middle, for the test):

```
harness-design-studio validate dmg
```

```
ERROR   invalid_json: The file is not valid JSON at line 6, column 15: Unterminated string starting at. [logical/units/aocs.json]
ERROR   unknown_unit: Box connector 'RW1-J01' does not belong to an existing device.
ERROR   unknown_unit: Box connector 'RW1-J02' does not belong to an existing device.
ERROR   unknown_unit: Interface 'IF-001' refers to device 'RW1', which does not exist.
ERROR   unknown_unit: Interface 'IF-002' refers to device 'RW1', which does not exist.
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
WARNING orphan_placement: A diagram position exists for 'RW1', which is not a device.
2 devices, 2 interfaces, 9 connectors, 0 harnesses: 5 error(s), 1 warning(s).
```

- Read the **first** error: it names the file, the line and the column. The other errors come from it (the wheel is missing, so each item that names it is wrong).
- The message never shows the content of the file, because the content can be confidential.
- Fix the file (an editor that knows JSON shows the position; `git diff` shows what changed) and run `harness-design-studio validate` again.

`harness-design-studio generate` (like the other commands) refuses a project with damaged files and changes nothing (exit code 2):

```
error: the project has damaged files (first: ERROR   invalid_json: The file is not valid JSON at line 6, column 15: Unterminated string starting at. [logical/units/aocs.json]); nothing was generated. Run `harness-design-studio validate` to see them.
```

### "Unsaved changes found" at start

```
The last session ended before its changes were saved. Restore them?
```

Click **Restore** to get your last edits back from the autosave (`.harness-recovery/` in the project folder).

### A cable that I dragged does not connect, or stays loose on the diagram

This is not an error.

- A port that cannot take the cable tells you why: *Pick a port on another device than ...* (a connection joins two devices), *... has no free pin: every pin is in a connection already*, or *... has a cable plug of a harness on it already. Pick another connector.*
- A cable released on empty ground stays as a cable with a **loose end** (a harness drawn by hand). Drag the end onto a port, or click **Undo**.
- The end of a *connection* released on empty ground stays only on the screen. Click it and then click a port, or press **Esc**.
- To move one end of a connection, drag the ring at that end onto another port.
- In Guided and Quick mode, a device has one port. In Expert mode, each connector has a port.

See [draw the design](user-manual/draw-the-design.md).

## Creating a project

### `error: Unknown template 'satellite'. Choose one of: ...`

```
harness-design-studio new x1 --template satellite
```

```
error: Unknown template 'satellite'. Choose one of: blank, first-steps, minimal-satellite, small-satellite, flatsat, full-connectors, names-and-ports, splice-by-hand, splice-from-connection, branching-harness, loose-cable-end, shields-and-ends, lengths-to-the-face, released-harness, overrides-and-deviations, device-library, build-data-and-as-built, imports-from-files, extensions.
```

Exit code 2. The name after `--template` must be one of the names in the message. `harness-design-studio new --list` prints them with a description of one line, in two groups: *Start* (the five projects to begin with) and *Feature examples*. See [`examples/README.md`](examples/README.md), and the user manual page [Examples](user-manual/examples.md) for the example of each feature.

### The same error for `minimal-satellite` or `flatsat`, on the 0.1.0 packages

A tool from the 0.1.0 `.deb` or `.tar.gz` has only three examples. The examples `minimal-satellite` and `flatsat`, and the template `design-worksheet.md`, came in 1.0.0 (see [`../CHANGELOG.md`](../CHANGELOG.md)). This is the output of the source of the tag `v0.1.0`:

```
harness-design-studio new --list
```

```
blank            An empty project: starter parts and interface types, no devices.
first-steps      Three devices, a power link and an RS-422 link. Nothing is generated yet: start here.
small-satellite  14 devices with nominal and redundant chains. Generate it to see a realistic system.
```

```
harness-design-studio new old1 --template minimal-satellite
```

```
error: Unknown template 'minimal-satellite'. Choose one of: blank, first-steps, small-satellite.
```

**Fix:** use `first-steps` or `small-satellite`, or install a newer version (see [`INSTALL.md`](INSTALL.md)). On 0.1.0, `harness-design-studio templates DIR` also writes fewer files (14; version 5.1.1 writes 22).

### `error: demo already exists and is not an empty folder; choose a new one.`

```
harness-design-studio new demo --template first-steps
```

```
error: demo already exists and is not an empty folder; choose a new one.
```

Exit code 2. `harness-design-studio new` never writes over files. Use a folder name that does not exist yet, or an empty folder. To delete the old project and start again, see [the last section](#where-do-my-files-go-and-how-do-i-start-over).

### `error: give the folder for the new project (or use --list).`

You ran `harness-design-studio new` with no folder name. Give one: `harness-design-studio new my-design --template first-steps`.

## Generating

### `error: 'notproj' is not a harness project folder (no project.json).`

```
harness-design-studio generate notproj
```

```
error: 'notproj' is not a harness project folder (no project.json).
```

Exit code 2. A project folder always has a `project.json` at its top. You are in the wrong folder, you typed the wrong name, or you gave a folder **in** the project (`demo/outputs`). `ls demo/project.json` must find the file. Each command that takes a project gives this message. If the folder does not exist: `error: 'does-not-exist' is not a folder.`

### Generating a blank project makes nothing

```
harness-design-studio new demo-blank --template blank
harness-design-studio generate demo-blank
```

```
0 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
0 interfaces and 0 wires checked: 0 error(s)
```

This is not an error. The blank project has no devices and no interfaces. The command line has no command to draw them, but devices can come from a file: `import-pinout --new-device`, `import-devices`, `import-subsystem`. Add devices and interfaces in the app (the empty diagram has the button **Add a device**; see Part 10 of [`GETTING_STARTED.md`](GETTING_STARTED.md)), or start from `first-steps`.

### `Not saved: fix the errors above first.` with `[contact_overload]` or `[wire_sizing]`

The output after the maximum current of the power link *Feed of the AOCS distribution unit* (`IF-009`) of the example `flatsat` was set to 8 A in its project file:

```
error: [contact_overload] W002-001: 8 A exceeds the derated contact rating of PCDU1-J09.
error: [contact_overload] W002-001: 8 A exceeds the derated contact rating of PDU2-J01.
error: [contact_overload] W002-002: 8 A exceeds the derated contact rating of PCDU1-J09.
error: [contact_overload] W002-002: 8 A exceeds the derated contact rating of PDU2-J01.
error: [wire_sizing] W002-001: no listed gauge carries 8 A after derating (factor 0.54).
error: [wire_sizing] W002-002: no listed gauge carries 8 A after derating (factor 0.54).
0 added, 1 changed, 7 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
44 interfaces and 103 wires checked: 0 error(s)
Not saved: fix the errors above first.
```

Exit code 1. **Cause:** after derating, the current is more than the connector contact (or the largest wire in your ampacity table) can carry. The line `44 interfaces and 103 wires checked: 0 error(s)` is the self-check that `harness-design-studio verify` also prints. The `error:` lines above it stopped the save. Nothing was written.

**Fix:** decrease the current, or use a connector or a wire that can carry it. Then run `harness-design-studio generate` again. If you think that the derating values are wrong, ask the engineer who owns them (`harness-design-studio config DIR` lists them). Do not decrease them only to remove the error.

### A wire gauge says `pending`

This is not an error. A gauge stays *pending* until the interface has a **Max current (A)**, the ampacity and derating values exist, and the segment lengths are known. `harness-design-studio config DIR` lists what is missing and why it is necessary. See [`CONFIG.md`](CONFIG.md) and [`PLACEHOLDERS.md`](PLACEHOLDERS.md).

## Checking

### `ERROR quarantined: ... Extra inputs are not permitted` (a setting in the wrong place)

The settings of the configuration files in `config/` are **not** at the top level. Each file has the shape `{"name": ..., "placeholder": ..., "values": {...}}`, and the settings go **in `values`**. This is `config/derating.json` of a new project:

```
{
  "name": "derating",
  "placeholder": true,
  "values": {
    "ampacity_a_by_awg": null,
    "bundle_derating": null,
    "contact_current_factor": null,
    "contact_rating_key": "contact_current_a",
    "max_ambient_temperature_c": null,
    "max_voltage_drop_v": null,
    "spare_pin_fraction": null,
    "temperature_derating": null
  }
}
```

If you put `"bundle_derating": 0.8` next to `"values"` (a usual mistake, because the key tables in [`CONFIG.md`](CONFIG.md) do not show the wrapper), the tool refuses the file and uses the built-in placeholder:

```
harness-design-studio validate q
```

```
ERROR   quarantined: A configuration could not be loaded and was set aside: bundle_derating: Extra inputs are not permitted [config/derating.json]
INFO    config_defaulted: Configuration 'derating' is missing or unreadable; the built-in placeholder is used. [config/derating.json]
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 9 connectors, 0 harnesses: 1 error(s), 0 warning(s).
```

Exit code 1. **Fix:** move the key into `"values"`:

```
{
  "name": "derating",
  "placeholder": true,
  "values": {
    "ampacity_a_by_awg": null,
    "bundle_derating": 0.8,
    "contact_current_factor": null,
    "contact_rating_key": "contact_current_a",
    "max_ambient_temperature_c": null,
    "max_voltage_drop_v": null,
    "spare_pin_fraction": null,
    "temperature_derating": null
  }
}
```

Then `harness-design-studio validate` has no error, and `harness-design-studio config DIR` counts the value as set (`Engineering values: 1 of 17 set.`).

- A key with a spelling error **in** `values` is not reported: `validate` says nothing and the tool ignores the key. `config DIR` then still lists the correct key as `MISSING`. Run `harness-design-studio config DIR` after each edit of a configuration file, and check that the count of set values increased.
- Set `"placeholder": false` only after an engineer reviewed the full file.
- A library part gives the same kind of message (`A library part could not be loaded and was set aside: conductors: Extra inputs are not permitted ... [library/wire.json]`) when a tool older than 1.11.0 opens a project whose wire parts have `conductors`. Open such a project with a newer tool.
- To get a file back to its start state, copy it from a new project: `harness-design-studio new fresh --template blank`, then copy `fresh/config/derating.json` over yours.

### `ERROR merge_conflict: The file contains unresolved Git merge conflict markers.`

```
harness-design-studio check mc
```

```
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [logical/interfaces/power.json]
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 1 interfaces, 9 connectors, 0 harnesses: 1 error(s), 0 warning(s).
```

A Git merge left `<<<<<<<`, `=======` and `>>>>>>>` lines in a project file.

1. Open the file named in the brackets. Decide which side to keep, and delete the three marker lines.
2. Run `harness-design-studio check` again. After a merge, use `check` and not `validate`: `check` also finds these markers and released harnesses that were edited.

Special cases:

- If the file is `generated/generation.json`, do not edit it. Run `harness-design-studio merge-fix DIR`: it keeps one side, runs `generate` and then `check`. It refuses and changes nothing when another file also has a conflict ([how](user-manual/use-git-and-ci.md#when-generatedgenerationjson-conflicts)).
- If the file is a harness (`physical/harnesses/W003.json`) or `logical/links.json`, and both branches made a new harness or connection with the same ID, also run `merge-fix`. It keeps the item of your branch under the ID and gives the item of the other branch the next free ID ([how](user-manual/use-git-and-ci.md#when-both-branches-made-the-same-harness-or-connection-id)).

### `error: the project has damaged files (first: ...)`, exit code 2

```
harness-design-studio drc dmg
```

```
error: the project has damaged files (first: ERROR   quarantined: A harness could not be loaded and was set aside: wires.0.gauge_awg: Input should be less than or equal to 40; wires.1.length_m: Input should be greater than or equal to 0 (line 452) [physical/harnesses/W001.json]); nothing was checked. Run `harness-design-studio validate` to see them.
```

`drc`, `verify`, `export`, `generate`, `config`, `library`, `log`, `diff`, `compare`, `review`, `release`, `new-version`, `migrate` and the imports refuse a project with damaged files. They do not print a result that looks correct, and they do not save over the files. The editor opens such a project in the recovery view.

A file is damaged when it is not valid JSON, has a wrong structure, is a link, is larger than 64 MB, cannot be read, or holds a **number outside its range**:

| Value | Range |
| --- | --- |
| wire gauge (AWG) | 0 to 40 |
| wire length | 0 to 10000 m |
| current and voltage | more than 0 |
| pin count of a part | 1 to 1000 |
| masses and ratings | 0 or more |
| harness number and schema version | 1 or more |

The tool keeps such a value aside and never uses it. The message names the field and the limit.

**Fix:**

1. Run `harness-design-studio validate DIR` (or `harness-design-studio check DIR`). It lists the damage with the file and the line.
2. Correct the value in the file that it names.
3. Run the command again.

While the project is in this state, the tool never writes over the original files. In the app, **Save salvaged copy…** writes the rest to a new folder.

### `ERROR released_modified: ... it no longer matches its baseline`

```
harness-design-studio check rel
```

```
ERROR   released_modified: W002 was changed after its release (version 1.0.0) (part EX-MICROD-9-M it uses was changed); it no longer matches its baseline. Undo the change, or start a new version of the harness and make it there.
```

Exit code 1. A person edited (or merged) a file by hand after the release. The tool compares a released harness, its links, devices and box connectors, **and the parts, interface types and configuration values that it uses** with the baseline of the release. The second brackets tell what changed (for a configuration file: `configuration derating it depends on was changed`).

**Fix:** undo the edit (`git checkout` the file). Or run `harness-design-studio new-version DIR W002 --kind minor --by NAME --comment TEXT`, make the change in the new version and release it. A baseline that version 0.1.0 made holds no parts, interface types and configuration, so the tool does not compare them for it.

### `ERROR dangling_accessory: Accessory 'ACC-001' in harness 'W001' belongs to ...`

```
harness-design-studio validate demo
```

```
ERROR   dangling_accessory: Accessory 'ACC-001' in harness 'W001' belongs to 'W001-P9', which is not a connector or a wire of this harness.
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 1 error(s), 0 warning(s).
```

`validate` ends with exit code 1. The other commands (`drc`, `generate`, `export` and the others) refuse the project like each project with damaged files, with exit code 2 (`error: the project has damaged files (first: ERROR   dangling_accessory: ...)`).

**Cause:** an accessory of a harness names a connector or wire (`target`) that the harness does not have, for example after a hand edit of `physical/harnesses/W001.json` or a Git merge.

**Fix:** in the file, set the target to a connector or a wire of the harness, or make it empty (the accessory then belongs to the harness), or delete the accessory. Then run `validate` again. Generate keeps an accessory only while its connector or wire exists. If it cannot keep one, it names it in a `locked_data_lost` warning.

### A waived problem is open again, or the report lists "Waivers that no longer fit"

This is not an error. A waiver records a short hash of the rule and the text of the finding (`finding_hash` in `waivers.json`). When the text of the finding changes later (a number or a name), the waiver stops and the finding is open again. `harness-design-studio drc DIR` lists it under its own heading, with your reason:

```
## Waivers that no longer fit

These findings were waived, but the finding has changed since. They are open again; read them and waive them again if the reason still holds.

- **Part EX-MICROD-15-F is not approved yet but is used (2 place(s))** (`part-unapproved.EX-MICROD-15-F`): was “Example part, practice project only”
```

(Made by giving the waiver of the [tips](TIPS.md#waivers) a `finding_hash` that does not agree.) In the app, the card in the Problems panel says *A waiver was made for an earlier version of this problem, so it no longer applies* and names the earlier reason. The *Waiver* column of the Checks panel shows *Waiver no longer fits*.

**Fix:** read the finding. If the reason is still correct, waive it again (this records the new hash). A waiver without the field applies as before.

### `harness-design-studio drc` ends with exit code 1

An **error** of the design rule check is open. The summary line tells how many, for example:

```
Open: 5 error(s), 28 warning(s), 47 note(s). Waived: 0.
```

You cannot waive errors: fix them. Read the section `## Errors` of the report (`harness-design-studio drc DIR`). Each finding tells why it is important and how to fix it. You can fix warnings, or waive them in the app with a written reason. [`RULES.md`](RULES.md) explains the rules.

### `harness-design-studio verify DIR` or `--outputs` prints `[outputs_outdated]`, `[out_stale]`, `[out_stamp]` or `[out_modified]`

You changed the design (here: you changed the name of a device in a project that was generated and exported), or you edited an exported file:

```
harness-design-studio verify so --outputs
```

```
error: [outputs_outdated] The model changed after the harness plans were generated. Generate again before releasing.
error: [out_stale] The outputs were made from an older version of the design.
error: [out_stamp] harnesses/W001/W001.xlsx does not carry the current generator and model stamp.
...
```

(Many `out_stamp` lines follow, one for each file.) And after a line was added by hand to `system/bom.csv`:

```
error: [out_modified] system/bom.csv was changed after it was exported.
```

- If you filled in the build workbook in `outputs/` (ticks, measured values), `verify --outputs` also prints `error: [out_build] The build workbook of W001 (Cut list) does not match the design for W001-001.` (the sheet and the wire depend on what you typed). Work on a copy of the workbook.
- If you typed into a harness plan (`<ID>_plan.ods`) in `outputs/`, you get `[out_modified]` and `[out_plan]` (or `[out_plan_formula]` for a changed formula).

Exit code 1. **Fix:** never edit files in `outputs/`. The tool makes them from the design, and you can delete them. Run `harness-design-studio generate DIR`, then `harness-design-studio export DIR`, then `harness-design-studio verify DIR --outputs`.

## Importing

Each import first shows a preview. With `--dry-run`, nothing changes. Without it, **the import writes nothing if a row has a problem**. The exit code is then 1. Fix the file and run the import again. The columns and their other names are in [`IMPORTS.md`](IMPORTS.md). Start files: `harness-design-studio templates DIR`.

### `import-lengths`: `row N: ERROR ...`

The file `bad-lengths.csv` (made for the test, on the project `imp`, made from `first-steps` and generated):

```
harness,segment,length
W001,W001-L1,850
W001,W001-L9,900
W007,W007-L1,abc
W002,W002-L1,-5
```

```
harness-design-studio import-lengths imp bad-lengths.csv --dry-run
```

```
Read 4 row(s) of segment lengths from bad-lengths.csv (sha256 8dc6963f4510).
Columns read: harness -> harness, segment -> segment, length -> length
Unit: length in mm (assumed; --unit says another).
row 2: OK W001 / W001-L1: 850 mm = 0.85 m
row 3: ERROR Harness 'W001' has no segment 'W001-L9'
row 4: ERROR Harness 'W007' does not exist
row 5: ERROR '-5' is not a length (digits with a decimal point or comma)
1 length(s) ready, 3 row(s) with problems.
Nothing was changed.
```

- Row numbers count the header as row 1. A row with two problems shows only the first (row 4 also has the length `abc`).
- Use the harness and segment IDs of your project (`W001-L1` and so on). The drawing and `wirelist.csv` show them.
- A length has digits, with a decimal point or comma, no minus sign, and is not more than 10000 m.
- The default unit is millimetres (the line `Unit: length in mm (assumed...)` shows it). For another unit, add `--unit m`, `--unit cm`, `--unit in` or `--unit ft`.

If **each** row fails on the harness name, the columns are in the wrong sequence:

```
row 2: ERROR Harness 'W001-L1' does not exist
0 length(s) ready, 1 row(s) with problems.
Every row failed on the harness name. The columns are read by position: harness, segment, length. The headings of the file read: segment, length, harness. If they are in another order, reorder the columns and try again.
Nothing was changed.
```

This import reads the columns **by position**: harness, segment, length. After the import, run `harness-design-studio generate DIR` to update the wire lengths. A file that does not exist gives `error: The file could not be read (No such file or directory).` (exit code 2).

### `import-parts`: `Approval status 'Approved' is not in your approved, pending or rejected lists; say what it means`

```
harness-design-studio import-parts imp approved-parts.csv --dry-run
```

```
row 2: ERROR Approval status 'Approved' is not in your approved, pending or rejected lists; say what it means
...
0 part(s) ready, 5 row(s) with problems.
Nothing was changed.
```

The tool never decides what "approved" means in **your** file. Tell it: `--approved Approved --pending Review --rejected Rejected` (repeat an option for more values). Then the same file gives `5 part(s) ready, 0 row(s) with problems.`

Other messages of this command:

```
row 3: ERROR Category 'widget' is not one of connector, contact, backshell, wire, sleeving, label, splice
row 5: ERROR The row has no part ID or part number
```

Give each row a `category` from that list (or one `--category` for the file) and a part number. Numbers must be plain numbers:

```
row 2: ERROR Mass (g) '1e3' is not a plain number (digits, with a point for decimals)
row 3: ERROR Mass (g) '1,234' could mean 1.234 or a thousands separator; write it with a point
row 4: ERROR Pin count '0' is not a whole number from 1 to 1000
row 3: ERROR 'P1' is already in row 2 of this file; each part may appear once
```

- The tool refuses `1e3`, `1_0`, `-0` and `1,234`.
- Two approval columns give `error: Two columns of the file are both about the approval status; keep only one.` (exit code 2).
- A double quote without its pair in a CSV file gives `error: Line 2: unbalanced quote. A " opens a text that is never closed, ... Nothing was imported.`, and the tool imports nothing.
- The tool reads an Excel file from its first **visible** sheet. The first output line names it (`Reading sheet 'Parts' (the first visible sheet of the workbook).`).
- After a release, the tool blocks an import that changes a part that a released harness uses (see [Releasing](#releasing)).

### `import-build-data`: `row N: ERROR ...`

`harness-design-studio import-build-data DIR FILE` reads one of six kinds of build data: strip lengths, pin contacts, accessories, part tools, cable ends or shield ends. It finds the kind from the column headings. A row with a problem stops the full import (exit code 1, `Nothing was changed.`). The messages tell what to do:

```
Import strip lengths: 2 row(s) read.
row 2: ERROR The strip length at the To end must be a number of millimetres, for example 6.
row 3: ERROR Wire 'W009-001' does not exist.
0 added, 0 changed, 0 unchanged, 2 refused.
Nothing was changed.
```

Other messages:

| Message | Fix |
| --- | --- |
| `'EX-NOPE' is not a contact part of the library (category contact).` | Import the part first, with the category *contact*. |
| `'W001-P9' is not a connector or a wire of W001.` | Correct the `Target` of the accessory. |
| `W001 is made by Generate, which copies the contact from the pin of the device. Set it on the device's pin in the Devices tab (column Cable contact), then Generate again.` | Set the contact on the pin of the device, not on the harness. |
| `error: The column headings are not those of any kind of build data. Expected strip lengths: Wire, Strip A (mm), ...`, followed by the headings that the file has (exit code 2) | Use the headings of one kind. |

All kinds, with examples: [enter the build data](user-manual/enter-the-build-data.md).

### `import-netlist`: `The file is not a KiCad netlist`

```
harness-design-studio import-netlist imp bad.kicad_sch --device RW1
```

```
error: The file is not a KiCad netlist (no (export ...) at the top).
```

Exit code 2. The tool reads the **netlist** that KiCad exports (File > Export > Netlist), not the schematic file `.kicad_sch`. See [`KICAD.md`](KICAD.md). Other messages:

```
-: ERROR Device 'RW9' does not exist
```

The `--device` must be a device of the project (check the ID in the app or in `logical/units/`).

```
J1: ERROR Connector RW1-J77 has no library part: set the field HarnessPart or use --part J1=PART
```

`--connector J1=RW1-J77` named a connector that does not exist yet. The tool must make it, but it does not know which part to use. Correct the ID (`RW1-J01` exists), or add `--part J1=EX-MICROD-9-F`: the line then shows `J1: OK added RW1-J77 (2 signal pin(s))`.

`J9: ERROR 'J9' is not in the netlist` means that `--ref J9` names a part that is not in the file.

### Interfaces: a row cannot be placed

You import interfaces (**File > Import > Import interfaces…**, Ctrl+Shift+I, CSV or XLSX) only in the app. There is no `harness-design-studio` command for it.

- Page 3 of the import wizard lists each row. A row that the tool cannot place has the mark *Skipped* and the reason (a device that does not exist, no free connector on a device that can carry the type).
- The tool imports the other rows, and the summary tells how many it skipped.
- Nothing is applied until you click the import button on page 4.

See [`IMPORTS.md`](IMPORTS.md). These messages were not run for this page, because they need the app window.

## Exporting

### There are no harnesses to export

```
harness-design-studio export demo
```

```
error: there are no harnesses to export; run `harness-design-studio generate` first, or `harness-design-studio export --generate`.
```

Exit code 1. The project has interfaces, but no harness and no connection yet. Run `harness-design-studio export demo --generate`: it generates, then exports.

A project with no interfaces and no connections (a `blank` project) says this instead:

```
error: nothing to export: the project has no interfaces or connections yet. Add them (in the app, or with import-interfaces), then generate.
```

Add devices and interfaces in the app (or import them), or make a harness by hand with **New harness…**. A project with connections (made with **Link connectors…**) exports without a harness: it gets the connection list.

### In the app: Export opens a folder chooser, or does nothing

Not run on a screen; checked in an offscreen window of the editor. **Export…** (top bar, **File** menu, Ctrl+E, the **Harness** tab or the button of the **Next step** page) does one of four things:

| What you see | Cause and fix |
| --- | --- |
| **A folder chooser opens first**, with the title *Choose an empty folder to save the project in. The files are then exported next to it* | The project has harnesses but no folder yet: it is the built-in sample, or a project that you did not save. Select an empty folder. The tool saves the project there, and the Export window opens on its new `outputs` folder. If you cancel, nothing is exported and nothing else occurs: this is the case "does nothing". On the **Harness** tab, *Asks where to save first* next to the button means this case. |
| The window says *There are no harnesses yet. Generate harnesses first.* | The project has no harness and no connection. Click **Generate** first, or join two connectors with **Link connectors…**: a project with connections exports the connection list without a harness. A blank project has neither until you add devices and links (or make a harness by hand). |
| The window says that the project is read-only | The tool cannot write into it. The **Export** button of the **Harness** tab says *Read-only: save a copy first*. Save a copy to a new folder. |
| The window says *Parts of this project could not be loaded, so nothing was exported*, and lists up to five of the damaged files, then *and N more* | Open the files that it names, or click **Save salvaged copy…** ([this project has problems](#this-project-has-problems-the-recovery-view)). |

### `warning: [out_pdf_chars] These characters cannot be shown in the PDF ...`

```
harness-design-studio export demo
```

```
warning: [out_pdf_chars] These characters cannot be shown in the PDF of the block diagram and appear as '?' there: Δ (U+0394), Ω (U+03A9). The SVG drawings show them correctly.
warning: [out_pdf_chars] These characters cannot be shown in the PDF of the harness overview and appear as '?' there: Δ (U+0394), Ω (U+03A9). The SVG drawings show them correctly.
35 files written to demo/outputs (model <hash>).
```

(Made from `first-steps`, after the names of two devices were changed to "Computer Δ 1" and "Wheel Ω 1" in `logical/units/`. A name on a harness drawing gives a line for that harness, for example `... in the PDF drawings of W001 ...`. The tool writes the harness drawings only with `export --drawings`, so that line comes only then.)

This is not an error (exit code 0). The PDF drawings use the Windows-1252 character set, so a character outside it (Ω, Greek letters) shows as `?` in the PDF. The SVG drawing, the CSV files and the workbook keep the characters. The warning names up to eight characters, then "and N more". `verify DIR --outputs` shows it again.

**Fix:** if you send the PDF, write the name with letters of Windows-1252 (for example "ohm"). If not, use the SVG.

### The drawing PDFs are not in `outputs/`

`harness-design-studio export DIR` writes no harness drawings: no `drawing_A3.pdf`, `drawing_A4.pdf` or `drawing_A3_s<n>.svg`. The build workbook is the main output. Add `--drawings` to also write them (in the app, tick **Include the PDF drawings** in the Export window):

```
harness-design-studio export demo --drawings
```

An export without `--drawings` into a folder whose last export had the drawings removes them and prints `The PDF drawings of the earlier export were removed; add --drawings to write them again.` The tool always writes the system diagrams (`system/block_diagram.pdf` and the others).

### No outputs folder

```
harness-design-studio verify demo --outputs
```

```
error: no outputs folder; run `harness-design-studio export` first.
```

Exit code 1. `--outputs` checks the files in `demo/outputs`, and there are no files yet.

### The build workbook says `to fill in`, or `Start here` has `NOTE` lines about strip lengths and contacts

This is not an error.

- `to fill in` (on an amber cell) shows a value that the design does not have.
- Two `NOTE` lines of **Start here** count the build data that you did not enter: **Wires without strip lengths** (a wire without the strip length at one or both ends) and **Pins in use without a contact part** (a pin with a wire and no contact). They do not stop `Ready to build`.
- Enter the values (strip lengths in the *Edit wire* tab; the contact in the *Devices* tab, column *Cable contact*; or with `import-build-data`). Generate if necessary, and export again ([enter the build data](user-manual/enter-the-build-data.md)). The tool sets none of these values itself.
- If the lines stay after you entered the values, the export is older than the values. Export again (`harness-design-studio verify DIR --outputs` shows `[out_stale]` or `[outputs_outdated]`).

### Which file is what?

[`OUTPUTS.md`](OUTPUTS.md) lists the files. A project of the example `first-steps` without build data gives `35 files written to demo-first-steps/outputs (model <hash>).` (41 with `--drawings`).

## Releasing

The tool refuses a release (exit code 1) until each check passes. Each reason is on a line `blocked: [code] words`. Read all lines and fix them one by one. This is the output of a first try on the example `first-steps`:

```
harness-design-studio release rel W001 --by "Ada" --comment "short"
```

```
blocked: [comment_short] --comment: The comment needs at least 10 characters: say what changed or why.
blocked: [placeholder_config] These configuration files are still placeholders: derating, emc, generation, segmentation, segregation, titleblock. Have an engineer review the values, then mark the files reviewed (`harness-design-studio config DIR --reviewed derating,emc,generation,segmentation,segregation,titleblock`). Or release on placeholders with a written reason (command line: --accept-placeholders REASON); the reason is kept in the change log.
blocked: [parts_unapproved] 3 part(s) used by W001 are not approved (or are example data): EX-MICROD-21-M, EX-MICROD-25-M, EX-WIRE-TWISTED-SHIELDED. Approve them in the parts list, or release with a written reason (command line: --accept-unapproved-parts REASON); the reason is kept in the change log.
blocked: [gauge_pending] 4 wire(s) have no gauge decided (first: W001-001). Why: interface IF-002 has no Max current (set Max current on the interface) (4 wires). `harness-design-studio explain DIR WIRE` shows the search.
blocked: [length_unknown] 4 wire(s) have no length (first: W001-001). Enter the routing segment lengths (`harness-design-studio import-lengths DIR FILE` loads them from a table).
blocked: [outputs_missing] Outputs have not been exported yet. Export them, review them, then release.
```

| Code | Cause | Fix |
| --- | --- | --- |
| `comment_short` | `--comment` has fewer than 10 characters. | Tell what changed or why, in at least 10 characters. |
| `placeholder_config` | A configuration file is still marked `"placeholder": true`: nobody reviewed the engineering values. | An engineer reviews the files and sets `"placeholder": false` in each. Or release with `--accept-placeholders "reason"`. The change log and the baseline keep the reason. |
| `parts_unapproved` | The harness uses a part that is not on the approved list, or is example data. | Approve the parts (`harness-design-studio import-parts`, see [`IMPORTS.md`](IMPORTS.md)). Or release with `--accept-unapproved-parts "reason"`. |
| `gauge_pending` | A wire has no gauge. | Enter the derating and ampacity values (`harness-design-studio config DIR`) and the currents of the interfaces, then generate again. |
| `length_unknown` | A wire has no length. | `harness-design-studio import-lengths DIR FILE`, then `harness-design-studio generate DIR`. |
| `outputs_missing` | You did not export yet. | `harness-design-studio export DIR`. (`outputs_stale` and `outputs_modified` mean that the outputs do not agree with the design now: export again.) |
| `author_missing`, `same_person` | Only when the project requires different persons for a release (`harness-design-studio config DIR --distinct-roles on`): nobody is recorded as the author, or two of the author, the checker (`--checker`) and the person who releases (`--by`) are the same person. | Submit the harness for review under the name of the author (`harness-design-studio review`). Then release with a different `--checker` and `--by`. See [`CONFIG.md`](CONFIG.md). |

The two reasons for placeholders and for parts that are not approved also need at least 10 characters:

```
blocked: [placeholder_reason_short] The reason for releasing on placeholders (derating, emc, generation, segmentation, segregation, titleblock) needs at least 10 characters.
blocked: [parts_reason_short] The reason for releasing with parts that are not approved needs at least 10 characters.
```

A release on placeholders or example parts only shows you the steps. The change log records that it used them. Do this only in a practice project. Part 9 of [`GETTING_STARTED.md`](GETTING_STARTED.md) shows all steps. This is the output of a practice release on the example `flatsat` (after an export):

```
Release W003 version 1.0.0: done.
Outputs re-exported with the released status (95 files).
```

Other release messages:

```
blocked: [no_harness] Harness W999 does not exist.
```

(Exit code 2: the harness ID is wrong. The IDs are in the Harness tab, in the Project tree and in the folder names of `outputs/`.)

```
blocked: [not_released] W003 is not released, so it can be edited directly.
```

(Exit code 1: you asked `harness-design-studio new-version` for a harness that is not released. A new version is only for a released harness, or, to select the kind again, for a draft after a release and before its review.)

### `error: This change was blocked because it touches released items.`

After a release, the parts, interface types and configuration of the harness are also frozen (see [`FILE_FORMAT.md`](FILE_FORMAT.md#what-a-release-freezes)). A command that changes one of them stops before it writes:

```
harness-design-studio import-parts rel approved-parts.csv --approved Approved --pending Review --rejected Rejected
```

```
row 2: OK updated EX-MICROD-9-F
...
5 part(s) ready, 0 row(s) with problems.
error: This change was blocked because it touches released items.
  - Part EX-MICROD-9-F is used by W002, which is released. W002 is released (version 1.0.0); start a new version to change it.
  - Part EX-MICROD-9-M is used by W002, which is released. W002 is released (version 1.0.0); start a new version to change it.
```

Exit code 1. With `--dry-run`, the output ends with `Dry run: this import would be blocked. Nothing was changed.`

- `harness-design-studio config rel --apply-profile NAME` is refused in the same way, for example with `Configuration 'derating' is used by the checks of the released harness(es) W002. Start a new version of them to change it.` A configuration applies to each harness, so with more than one released harness, each one needs a new version.
- **Fix:** `harness-design-studio new-version DIR W002 --kind minor --by NAME --comment TEXT`. Make the change, then generate, export and release again ([change a released harness](user-manual/change-a-released-harness.md)).
- Not blocked: new parts, parts that no released harness uses, notes and names, `harness-design-studio library`, and the naming, segmentation and other `generation` settings.

### `blocked: [outputs_linked] The outputs folder (or a folder in it) is a link ...`

The tool blocks a release before it starts when the `outputs` folder is a link or cannot be written. Replace the link with a real folder and run `harness-design-studio export DIR`.

- If the export after the release fails *after* the release was saved, the release stays. The message says `The release was recorded (see `harness-design-studio log`); only the outputs still show the old status. Fix the problem, then run `harness-design-studio export` to re-stamp them.`
- A name, checker, comment or reason with control characters or too much text also gives a `blocked:` line that names the option (`--by`, `--comment`), for example `blocked: [by_invalid] --by: The name must not contain control characters or line breaks.`

### `harness-design-studio diff ... --from 1.0.0 --to 2.0.0`: `error: W003 has no baseline for version 2.0.0.`

After `harness-design-studio release` (version 1.0.0) and `harness-design-studio new-version --kind major` (version 2.0.0), this fails:

```
harness-design-studio diff fs W003 --from 1.0.0 --to 2.0.0
```

```
error: W003 has no baseline for version 2.0.0.
```

Exit code 2. The tool writes a baseline (the frozen copy that `diff` compares) **when a version is released**. Version 2.0.0 is only a draft until you release it, so it has no baseline. Compare version 1.0.0 with the working design instead (this is the default: do not give `--to`). An old letter of format 2 is read as its version, so `--from A` is `--from 1.0.0`:

```
harness-design-studio diff fs W003 --from 1.0.0
```

```
# W003: working design against version 1.0.0

Comparing before with after: 0 added, 0 removed, 1 changed.

## Changed (1)

- Harness `W003`
  - approver: Ada -> (none)
  - released_on: 2026-10-21 -> (none)
  - status: released -> draft
  - version: 1.0.0 -> 2.0.0
```

For a harness that was never released: `error: W001 has no baseline yet; release it first.` (exit code 2). `harness-design-studio log DIR` prints the history, with the reasons for each release on placeholders and example parts.

## Where do my files go, and how do I start over?

**A project is a folder.** `harness-design-studio new demo --template first-steps` makes the folder `demo` **in the folder where you are** (a path such as `~/projects/demo` makes it there). The tool keeps nothing in other places. The project holds:

```
demo/
  project.json            name and the tool version that last saved it
  journal.jsonl           the change journal: who changed what, when and why
  config/                 seven rule files (derating.json, generation.json, ...)
  library/                the parts list
  logical/                units (the devices), interface types, interfaces, diagram layout
  physical/               connectors (and, after generating, harnesses/)
  generated/              the record of the last generation (after generating)
  outputs/                build workbooks, tables, exports (after harness-design-studio export)
  imports/                the records of the imports (after an import)
  baselines/, changelog.json   written when you release
  waivers.json            written when you waive a finding
  .gitignore              written once; lists files that Git should ignore
  .gitattributes          written once; keeps Git from writing conflict markers into generated/generation.json
```

The files are plain text (JSON). You can copy, zip, e-mail or keep a project folder in Git. The format: [`FILE_FORMAT.md`](FILE_FORMAT.md).

| What | Where |
| --- | --- |
| Your design | the project folder that you named |
| Build workbooks, wire lists, BOM, exports (and the drawings, with `--drawings`) | `<project>/outputs/` (made by `harness-design-studio export`; you can delete it and make it again) |
| Autosave of the app | `<project>/.harness-recovery/` (the app offers it for restore after a crash; Git ignores it) |
| App settings: theme, scale, window layout and the recent projects (the name and folder of each; **Clear list** on Home clears the list) | `~/.config/HarnessDesigner/HarnessDesigner.ini` (no device, interface or part data) |
| Lock file while a project is open | `<project>/.harness.lock` (removed when you close the project). Next to it, an empty `.harness.lock.takeover` stays: it has no data, Git ignores it, and you can delete it when the project is closed. |
| Copies of the import templates | the folder that you gave to `harness-design-studio templates` |

**To start over:**

- *Delete the full project and begin again:* delete the folder and make it again. This removes **all** files in it, also your edits.

  ```
  rm -r demo
  harness-design-studio new demo --template first-steps
  ```

- *Make the generated harnesses and outputs again:* you can run `harness-design-studio generate demo` again (two runs give the same result). `rm -r demo/outputs` and `harness-design-studio export demo` make the outputs again.
- *Put one configuration file back to its start state:* copy it from a new project (`harness-design-studio new fresh --template blank`, then copy `fresh/config/derating.json` over yours).
- *Reset the look and scale of the app:* delete `~/.config/HarnessDesigner/HarnessDesigner.ini` (on Ubuntu; **Settings > About** names the file).
- *Undo a mistake in the app:* **Ctrl+Z**. A released harness is locked: start a new version with `harness-design-studio new-version`. Do not edit it.
- *Two copies to try different ideas:* copy the folder (`cp -r demo demo-try`). `harness-design-studio compare demo demo-try` shows the differences.

Still stuck? Run `harness-design-studio validate DIR` and `harness-design-studio drc DIR` and read the messages. Each message tells what is wrong and how to fix it. The messages name devices, interfaces and parts: if the project is confidential, read the output before you send it to a person. More answers: [`FAQ.md`](FAQ.md).

Next: [`FAQ.md`](FAQ.md), [`GLOSSARY.md`](GLOSSARY.md)

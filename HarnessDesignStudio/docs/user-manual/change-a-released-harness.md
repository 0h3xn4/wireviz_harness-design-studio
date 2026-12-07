# Change a released harness

This page is for the engineer who changes a harness after its release. It tells you how to start a new version, how to see what changed, and how to see who changed it. What the three numbers of a version mean, and what became of the revision letters of 2.x, is on the page [versions](versions.md).

**Example** (practice project): `harness-design-studio new practice --template released-harness` makes a finished example: W002 released as version 1.0.0, then its minor version 1.1.0 started with one change (the segment W002-L1 is 0.1 m longer). `log` and `diff` show the history and the change.

## Contents

- [Before you start](#before-you-start)
- [1. Start a new version](#1-start-a-new-version)
- [2. Make the change](#2-make-the-change)
- [3. See what changed](#3-see-what-changed)
- [4. Release version 1.1.0](#4-release-version-110)
- [5. Read the history](#5-read-the-history)
- [Compare two copies of a project](#compare-two-copies-of-a-project)
- [Common mistakes](#common-mistakes)

## Before you start

- A harness is released and locked ([release a harness](release-a-harness.md)). This page uses the practice project of that page: the harness `W002`, version 1.0.0, released.
- Do not edit a released harness. Start a **new version**, and choose its kind:

  | Kind | Meaning | From `1.0.0` |
  | --- | --- | --- |
  | **major** | not compatible with the versions before it | `2.0.0` |
  | **minor** | adds something and stays compatible | `1.1.0` |
  | **patch** | a fix that stays compatible | `1.0.1` |

- The old version stays available. You can make it again at any time.
- The tool refuses an edit of a locked harness, of a link that it carries, or of a pin that it uses. It gives the reason.
- The tool also refuses a change to these items, if the harness uses them:
  - a **part**: the parts of its connectors and wires, its contact and accessory parts, and the parts of the device connectors that it plugs into;
  - an **interface type**;
  - the **configuration** that its checks read: derating, EMC, segregation, title block, and the electrical and test values in the generation file.
- For example, an import of parts or a change of a derating value can be refused. You can always edit notes and names. You can also edit all items that no released harness uses: new parts, other parts, and the naming and segmentation settings. The full list is in [`FILE_FORMAT.md`](../FILE_FORMAT.md#what-a-release-freezes).
- If somebody changes the files by hand, `harness-design-studio check` reports it ([release a harness](release-a-harness.md#4-after-the-release)).

## 1. Start a new version

**On the command line**

```
harness-design-studio new-version wheel-link W002 --kind minor --by "A. Engineer" --comment "Add wire colours, nothing else changes"
```

```
New version 1.1.0 of W002: done.
```

- `--kind` is necessary. `revise` is the older name of `new-version` and takes the same options.
- With `--kind major`, the command adds a note: *A major version says that this harness is not compatible with its earlier versions. The harness plan template gives such a harness a new ID instead (TH01 becomes TH02, not TH01 2.0.0).* You can continue. The tool does not enforce the note.

**In the app** (GUI, not run)

1. Select `W002` in the **Versions** tab (or in the **Harness** tab).
2. Press **New version…**.
3. Choose the kind. Each option shows the version that it gives, for example *Minor: adds something and stays compatible (1.0.0 → 1.1.0)*. At the start, no option is selected.
4. Type your name and a comment of 10 or more characters.
5. Press **Start new version**.

- The window first tells you what occurs: the next version becomes a draft, and the released version stays as a baseline. It lists what becomes editable, and what stays locked because another released harness uses it.
- If the tool refuses an edit on the diagram or in the Inspector, it also shows **Start a new version…**.
- The app says *New version of W002 started; it can be edited again.*

Version 1.1.0 is a `draft` that you can edit. Version 1.0.0 and its baseline stay. If the change is only a fix, choose the kind again before the review. For example, `new-version wheel-link W002 --kind patch ...` changes it to `1.0.1` and records *version changed* ([choose the kind again](versions.md#choose-the-kind-again)).

## 2. Make the change

Edit the design as usual. For example, give the two power signals colours, then generate. Use **Edit > Wire colours…** ([set wire colours](set-wire-colours.md)), or the command line:

```
harness-design-studio settings wheel-link --set 'generation.wire_colour_by_signal={"PWR": "red", "RTN": "black"}'
harness-design-studio generate wheel-link
```

```
generation.wire_colour_by_signal = PWR: red, RTN: black
1 value(s) set.
0 added, 1 changed, 1 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

## 3. See what changed

**On the command line**

```
harness-design-studio diff wheel-link W002
```

```
# W002: working design against version 1.0.0

Comparing before with after: 0 added, 0 removed, 3 changed.

## Changed (3)

- Harness `W002`
  - approver: A. Engineer -> (none)
  - checker: B. Checker -> (none)
  - released_on: 2026-12-07 -> (none)
  - status: released -> draft
  - version: 1.0.0 -> 1.1.0
- Wire `W002-001`
  - colour: (none) -> red
- Wire `W002-002`
  - colour: (none) -> black
```

- Without `--from` and `--to`, the command compares the working design with the latest baseline.
- The lines of the harness (approver, status, version) are the release records that a new version resets. The lines of the wires are your change.
- `--from` and `--to` take a version. The command also reads an old letter of 2.x as its version (`--from A` is `1.0.0`), and says so in its first line.

**In the app**

1. Open the **Versions** tab and select the harness.
2. Use **Compare version … with …**. Choose a baseline, another version or the working design.

- The differences are in groups by kind, with counts. The colour of each row shows the kind of change. An added object says *(did not exist)*, a removed object says *(removed)*.
- A line tells you what the released harness locks.
- **Mark on diagram** marks the changed devices and interfaces on the diagram. **Clear marks** removes the marks.
- **Changes…** in the **More** menu of the **Harness** tab opens the window *Changes in W002* with the same marks. **Design > Show changes of harness…** does the same.

## 4. Release version 1.1.0

Export, then release as before. As on [release a harness](release-a-harness.md), a review before the release is optional:

```
harness-design-studio export wheel-link
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "Version 1.1.0 with wire colours" --accept-placeholders "Practice project: demo values only" --accept-unapproved-parts "Practice project: example parts only"
```

```
35 files written to wheel-link/outputs (model <hash>).
Build workbooks: wheel-link/outputs/harnesses/W001/W001_build.xlsx, wheel-link/outputs/harnesses/W002/W002_build.xlsx.
Release W002 version 1.1.0: done.
Outputs re-exported with the released status (35 files).
```

**The note on the pinout.** A minor or patch version can change an end that plugs into a device. Examples are a change of the part, gender or keying of a cable connector, or of the device connector that it mates with. A wire added, removed or moved at such a connector is also an example. Then `review` and `release` add this line: `Note: This version changes the pinout at a device (...). The harness plan template calls that an incompatible change.` The colours of this example change no pinout, so there is no note. The note blocks nothing ([the notes](versions.md#the-notes-on-the-kind)).

Now the two versions have a baseline, and you can compare them:

```
harness-design-studio diff wheel-link W002 --from 1.0.0 --to 1.1.0
```

```
# W002: version 1.0.0 to 1.1.0

Comparing before with after: 0 added, 0 removed, 3 changed.

## Changed (3)

- Harness `W002`
  - checker: B. Checker -> (none)
  - version: 1.0.0 -> 1.1.0
- Wire `W002-001`
  - colour: (none) -> red
- Wire `W002-002`
  - colour: (none) -> black
```

Before the release of version 1.1.0, `--to 1.1.0` fails with `Error: W002 has no baseline for version 1.1.0.` (exit code 2). Compare with the working design instead, as in step 3.

## 5. Read the history

```
harness-design-studio log wheel-link
```

```
Entry | Harness | Version | Event | By | Date | Comment
C0001 | W002 | 1.0.0 | submitted for review | A. Engineer | 2026-12-07 | 
C0002 | W002 | 1.0.0 | released | A. Engineer | 2026-12-07 | First release of the wheel power harness [Released on placeholder configuration (...); accepted by A. Engineer: Practice project: demo values only] [...]
C0003 | W002 | 1.1.0 | new version started | A. Engineer | 2026-12-07 | Add wire colours, nothing else changes
C0004 | W002 | 1.1.0 | released | A. Engineer | 2026-12-07 | Version 1.1.0 with wire colours [Released on placeholder configuration (...); ...] [...]
```

- In this text, `...` replaces long parts of the comment column. The dates are the days of your entries.
- If you choose the kind again, the log shows *version changed*.
- To see one harness, add its ID: `harness-design-studio log wheel-link W002`.
- In the app, use the timeline of the **Versions** tab, or **Change log…** in the **More** menu of the **Harness** tab. **Design > Show change log of harness…** does the same.
- You cannot delete the entries. The outputs also contain them: `system/changelog.csv` and `system/version_report.md`.

## Compare two copies of a project

Use `compare` to see the differences between two project folders. Examples: two Git checkouts, or a copy that you made before the change with `cp -r wheel-link wheel-link-1.0.0`.

```
harness-design-studio compare wheel-link-1.0.0 wheel-link
```

```
# Project comparison

Comparing wheel-link-1.0.0 with wheel-link: 3 added, 0 removed, 4 changed.

## Added (3)

- Baseline `W002.1.1.0`
- Change log entry `C0003`
- Change log entry `C0004`

## Changed (4)

- Configuration `generation`
  - values: {'conductor_resistivity_ohm_m': 1.72e-08, 'default_gauge_awg': None, 'mass_ma... -> {'conductor_resistivity_ohm_m': 1.72e-08, 'default_gauge_awg': None, 'mass_ma...
- Harness `W002`
  - checker: B. Checker -> (none)
  - version: 1.0.0 -> 1.1.0
- Wire `W002-001`
  - colour: (none) -> red
- Wire `W002-002`
  - colour: (none) -> black
Not compared: the generation record, the contents of baselines (only their version, date, name, comment and hash), and the files of the outputs folders.
```

- The command does not change the two folders.
- It compares these items: the devices, interfaces, connectors, harnesses, wires, parts, interface types, configuration and waivers. It also compares the project name and description, the zones, the library information, the diagram positions, the baselines and the change log.
- The last line tells you what it does not compare. If the folders are equal, it prints `No differences.` and then that line.
- See also [use Git and CI](use-git-and-ci.md).

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| You edited the JSON of a released harness, or of a part, interface type or configuration value that it uses. | Start a new version instead. `harness-design-studio check` finds the edit (`released_modified`). |
| *This change was blocked because it touches released items* when you import parts or apply a profile. | A released harness uses those parts or values. Start a new version of that harness, make the change, and release again. The command stops with exit code 1 and changes nothing. With `--dry-run`, it says that the import would be blocked. |
| *Configuration 'derating' is used by the checks of the released harness(es) W002* when you change a value with `settings --set`. | The configuration applies to all harnesses. Start a new version of each released harness, then change the value. Nothing was changed (exit code 1). |
| The outputs show the old version. | `harness-design-studio release` exports for you. After a new version, export again before the next release. |
| *W002 has no baseline for version 1.1.0.* | Version 1.1.0 is not released yet. |
| *the following arguments are required: --kind* | `new-version` needs the kind. The tool does not choose it for you. |
| You cannot delete a released harness. | The app does not permit it. Start a new version and change it. |

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), [`CLI.md`](../CLI.md#harness-design-studio-new-version).

Next: [versions](versions.md), [use Git and CI](use-git-and-ci.md), [release a harness](release-a-harness.md)

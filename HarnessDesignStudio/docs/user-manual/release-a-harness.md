# Release a harness

This page tells the engineer who releases a harness how to review and release it. A release freezes the harness, the links that it carries, the pins that it uses, and the parts, interface types and configuration values that it uses, and keeps a record.

**Example** (practice project): `harness-design-studio new practice --template released-harness` makes a finished example: the power harness W002, reviewed by Designer 1, checked by Checker 1 and released as version 1.0.0 by Releaser 1, with [different people](#optional-three-different-people), [the review checklist and its ticks](#optional-a-review-checklist-and-its-ticks) and the two reasons for the EXAMPLE values and parts. Its version 1.1.0 is started.

> This page is about the release of a **harness** of your design. The release of the **tool** (a new version of Harness Design Studio) is a task for the developers: [`developer/release.md`](../developer/release.md) and [`RELEASE.md`](../RELEASE.md).

## Contents

- [Before you start](#before-you-start)
- [1. Make the design ready](#1-make-the-design-ready)
- [2. Submit for review (optional)](#2-submit-for-review-optional)
- [3. Release](#3-release)
- [Optional: three different people](#optional-three-different-people)
- [Optional: as-built records before a release](#optional-as-built-records-before-a-release)
- [Optional: a cable with a loose end](#optional-a-cable-with-a-loose-end)
- [Optional: a review checklist and its ticks](#optional-a-review-checklist-and-its-ticks)
- [4. After the release](#4-after-the-release)
- [Common mistakes](#common-mistakes)

## Before you start

- You need a generated and exported project. This page uses the practice project of [fill in the engineering values](fill-in-engineering-values.md#practice-with-demo-values) (demo values and segment lengths loaded, generated, exported). You release `W002`, the power harness.
- A release needs a **name** and a **comment of 10 or more characters**. The name goes into the change log and the title block.
- **The tool is not a person.** It checks that the harness is complete and has no open errors. It cannot tell if your values are correct, and a release does not mean that a harness complies with a standard. The engineer who releases decides.

## 1. Make the design ready

The tool blocks a release until you correct each blocker. It lists the blockers in words.

| Blocker | What to do |
| --- | --- |
| An open error | Correct it ([read and fix problems](read-and-fix-problems.md)). |
| `gauge_pending`: a wire has no gauge | The message says why, for each group of wires (since 5.3.0): an interface without a Max current (set it on the interface), or derating values that are not set ([fill in the engineering values](fill-in-engineering-values.md)). Or set the gauge by hand. |
| `length_unknown`: a wire has no length | Import the segment lengths ([import data](import-data.md#segment-lengths)). |
| `generation_stale`: the harness plans are out of date | Generate again ([generate harnesses](generate-harnesses.md)). |
| `outputs_missing` / `outputs_stale` / `outputs_modified` | Export, then release ([export the outputs](export-the-outputs.md)). `outputs_modified`: a file in `outputs/` was changed or removed after the export. |
| `outputs_linked`: the `outputs` folder (or a folder in it) is a link, or you cannot write to it | Replace the link with a real folder, make the folder writable, and export again. The release must write the released status into the outputs. |
| `placeholder_config`: a config file is still marked `"placeholder": true` | An engineer reviews the values, then marks the files reviewed: `harness-design-studio config DIR --reviewed FILE,FILE` (since 5.3.0), or in the app, in the **Engineering values** window. A value set with `settings --set` does not change the mark. Or release with a written reason (below). |
| `parts_unapproved`: the harness uses a part that is not approved, or is example data | Import your approved parts list ([import data](import-data.md#approved-parts-list)). Or release with a written reason (below). |
| `asbuilt_incomplete` / `asbuilt_length_out`: only when the project sets `release_requires_asbuilt` (off by default) | Record what was built ([record what was built](record-what-was-built.md)). Or release with a written reason ([below](#optional-as-built-records-before-a-release)). |
| `loose_end_unresolved`: the harness has a loose end | Plug the end in, or give it a part. Or release with a written reason ([below](#optional-a-cable-with-a-loose-end)). |

Try it. With the demo values and the lengths, two blockers stay:

```
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "First release of the wheel power harness"
```

```
blocked: [placeholder_config] These configuration files are still placeholders: derating, emc, generation, segmentation, segregation, titleblock. Have an engineer review the values, then mark the files reviewed (`harness-design-studio config DIR --reviewed derating,emc,generation,segmentation,segregation,titleblock`). Or release on placeholders with a written reason (command line: --accept-placeholders REASON); the reason is kept in the change log.
blocked: [parts_unapproved] 2 part(s) used by W002 are not approved (or are example data): EX-MICROD-9-M, EX-WIRE-SINGLE. Approve them in the parts list, or release with a written reason (command line: --accept-unapproved-parts REASON); the reason is kept in the change log.
```

Nothing changed. The exit code is 1. A project without the demo values also shows `gauge_pending`, `length_unknown` and `outputs_missing`.

## 2. Submit for review (optional)

A harness is `draft`, then optionally `in_review`, then `released`.

**In the app:**

1. Open the **Versions** area (on the rail, or Ctrl+5).
2. Select the harness and click **Submit for review** (in the **Harness** tab: **Open in review**).
3. Confirm your name.

In a Git repository, a line at the top of the tab names the last commit. It is for information, not a signature ([use Git and CI](use-git-and-ci.md)).

**On the command line:**

```
harness-design-studio review wheel-link W002 --by "A. Engineer"
```

```
Submit W002 for review: done.
```

## 3. Release

**On the command line**

For a real design, the release then needs only a name and a comment. For this **practice project**, accept the two blockers with a reason. The change log and the baseline keep the reasons:

```
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "First release of the wheel power harness" --accept-placeholders "Practice project: demo values only" --accept-unapproved-parts "Practice project: example parts only" --checker "B. Checker"
```

```
Release W002 version 1.0.0: done.
Outputs re-exported with the released status (35 files).
```

- The release writes the outputs again with the same set of files as the last export. It writes the PDF drawings only if that export had them ([export the outputs](export-the-outputs.md#5-the-pdf-drawings-optional)).
- `--checker` is optional and goes in the title block.
- Each reason needs 10 or more characters.
- A name is one line of 200 characters or less. A comment with its reasons is 2,000 characters or less. Control characters are not permitted. If not, the blocker names the option, for example `blocked: [by_invalid] --by: The name must not contain control characters or line breaks.` Line breaks in a comment are permitted; the change log and the version report show them as spaces.
- Leave out `--date` for today (`--date ""` is an error). The tool refuses a date before the last change-log entry of the same harness (`blocked: [date_before_last] --date: ...`), so a release cannot have a date before its own review.

If the export after the release fails (for example, the disk is full), the release stays. The command says `The release was recorded (see `harness-design-studio log`); only the outputs still show the old status. Fix the problem, then run `harness-design-studio export` to re-stamp them.` and ends with exit code 1 or 2.

**In the app**

1. In the **Versions** tab (or the **Harness** tab), select `W002` and click **Release…**. (**Release…** in the top bar and **Design > Release harness…** do the same for the harness in view.)
2. The window **Release W002** opens. It lists the blockers in words (*Blocked until these are fixed:*), or says *Nothing blocks this release.*
3. Examine the tree **What this release locks** (*This release locks: n wires, n pins, n interfaces, n parts, n interface types, n config files.*). Open a group to see each object. A placeholder config file shows *Pending*. A value that is not set shows *not set (pending)*.
4. Fill in **Your name**, optionally **Checked by (optional)**, and **Comment (what changed or why)**.
5. Fill in the reason fields that the window shows (for a practice release, the two first ones):
   - **Reason for releasing on placeholder values (kept in the change log)**
   - **Reason for releasing with parts that are not approved (kept in the change log)**
   - **Reason for releasing without complete as-built records (at least 10 characters)**
   - **Reason for releasing with a loose end (at least 10 characters)**
6. Click **Release**. It stays off until nothing blocks the release and the fields are complete. A line under the form tells what is missing (for example *write at least 10 characters in the comment (3 more to go)*).
7. The app says *W002 released. Export the outputs again so they show the released status.*

## Optional: three different people

By default, one name can submit, check and release a harness, and the tool accepts each date that is not before the last entry of the harness. To use the four-eyes principle, tick *Different people in a release* in the group **Release rules** of **Settings > Project** (since 5.2.0), or set it on the command line (the Release window shows a note while it is on):

```
harness-design-studio config wheel-link --distinct-roles on
```

Then, in that project:

- Three different people are necessary:
  - the **author**: the person who submitted the harness for review (step 2 is then necessary),
  - the **checker**: `--checker` (**Checked by** in the window, now *required*),
  - the person who releases.
- The tool refuses two of them with the same name, for example `blocked: [same_person] --by: The checker and the person who releases it must be different people, but both are 'B. Checker'.` In the window, **Release** stays off, and the line under the form names the two. Capital letters and extra spaces do not make a different person.
- A review, release or new version cannot have a date before the latest entry of the change log or the latest baseline of **any** harness of the project, or more than one day after today. The messages tell you which date to use.
- `--by` is necessary. The tool takes no name from Git or from the computer. In the window, **Your name** starts empty, or with the name that you typed last time.

`--distinct-roles off` removes the setting, and `config/naming.json` is then as it was before. The names are only text: the tool cannot know that `A. Engineer` and `a.engineer@example.org` are one person, so agree in the team how to write a name. More: [`CONFIG.md`](../CONFIG.md#different-people-in-a-release-since-190).

## Optional: as-built records before a release

By default, a release does not read the as-built records. To release only after the build is recorded, set `release_requires_asbuilt` in `config/naming.json` ([the setting](../CONFIG.md#release-needs-as-built-records-optional)). In the app, tick *Release needs complete as-built records* in the group **Release rules** of **Settings > Project** (since 5.2.0). On the command line:

```
harness-design-studio settings DIR --set naming.release_requires_asbuilt=true
```

(`=false` removes it.) Then `release` is blocked:

- with `asbuilt_incomplete` while the harness has no records or values are missing,
- with `asbuilt_length_out` while a recorded length is out of the tolerance of the project.

To release all the same:

- **On the command line:** `--accept-asbuilt REASON` (10 or more characters).
- **In the app:** the **Release** window tells what is open and asks for **Reason for releasing without complete as-built records (at least 10 characters)**. **Release** stays off until you write it.

The change log and the baseline keep the reason and what was open. The release does **not** freeze the records. What the gate reads: [as-built results](../models/asbuilt.md#the-release-gate-optional).

## Optional: a cable with a loose end

A **loose end** is an end of a cable that is not on a connector yet ([build a harness by hand](build-a-harness-by-hand.md#a-cable-with-a-loose-end)). A harness with a loose end **cannot be released**: `release` is blocked with `loose_end_unresolved` and names the ends. Plug the end into a device, or give it a connector part.

To release all the same:

- **On the command line:** `--accept-loose-ends REASON` (10 or more characters). This is a separate reason: `--accept-unapproved-parts` does not cover a loose end.
- **In the app:** the **Release** window names the loose ends and asks for **Reason for releasing with a loose end (at least 10 characters)**.

The change log and the baseline keep the reason, with the open ends. A loose end does not block the review.

## Optional: a review checklist and its ticks

A project can hold a list of points that a reviewer examines before a release. The tool supplies no points and judges none. It shows the list, keeps your ticks, and writes the ticked points into the release comment.

**Set the list:**

1. Copy the template `design-review-checklist.md` with `templates`.
2. Remove the points that do not apply to your project (nine of its 26 points are for the ECSS profiles).
3. Give it to `config`:

```
harness-design-studio templates my-templates
harness-design-studio config wheel-link --review-checklist my-templates/design-review-checklist.md
```

```
Review checklist: 26 points in config/naming.json (list 8b3d7a5b).
```

- The exit code of `config` is 1 while an engineering value is missing, but the list is saved.
- Each list item of the file (a line that starts with `- [ ] `, `- `, `* `, `+ ` or a number and a full stop) is a point of 1 to 300 characters. Each point can be in the list one time, and the maximum is 100 points.
- The list hash (`8b3d7a5b`) names the list in the release comment and on the Review sheet. `--review-checklist none` removes the list.
- **In the app:** **Settings > Project**, *Review checklist*: **Use the template's points** or **Take the points of a file…**, edit the box (one point on each line), then **Save**.
- The list is part of the design, so export again before a release.

**Review:**

- The build workbook of each harness has a sheet **Review**: the list with a column **Done (x)**, each finding about the harness with what it means for the release, the open values and the sources to examine ([export the outputs](export-the-outputs.md#3-the-build-workbook-sheet-by-sheet)).
- Tick a printout of it, or a copy outside `outputs/`. A file in `outputs/` that you change after the export blocks the release (`outputs_modified`).
- In the app, the page **Review** shows the same for one harness, with a box to tick for each point. Open it with **Go > Go to Review** (each role), the rail (Electrical engineer and AIT engineer), **Open the Review page** on the Next step page, or **Review page** in the Versions tab.
- The ticks of the page stay on this computer. When the list or the design changes, they go, and the page says *The checklist or the design changed after these points were ticked; tick them again.*

**Release with the ticks.** On the command line, give the ticked points with `--ticked`: `all`, `none`, or point numbers and ranges such as `1-20` or `1-5,7`:

```
harness-design-studio release wheel-link W002 --by "A. Engineer" --comment "First release of the wheel power harness" --accept-placeholders "Practice project: demo values only" --accept-unapproved-parts "Practice project: example parts only" --ticked 1-20
```

The comment then ends with one note:

```
[Review checklist (26 points, list 8b3d7a5b), recorded by A. Engineer: ticked 1-20; not ticked 21 (Drawing: connectors, pins and signals match the device do...), 22 (Wire list, pinouts and BOM agree with the drawing.), 23 (Mass and length tables look plausible.), 24 (Test tables list the limits your programme requires.), 25 (The release comment says what this version is for, and th...) and 1 more]
```

In the app, click **Release…** on the Review page. The **Release** window shows the note under the comment (*Added to the comment: [Review checklist …]*) and has **Open the Review page** to tick more first.

- **No point stops a release.** Points not ticked, or no ticks (`[Review checklist (26 points, list 8b3d7a5b): no ticks recorded]`), go into the comment, and the release continues.
- **A tick is a statement.** The note says *recorded by* the person who releases, never *checked*. The tool cannot know who examined what.
- The tool refuses `--ticked` in a project with no list (`blocked: [ticked_no_checklist] This project has no review checklist, so there is nothing to tick (config/naming.json: review_checklist).`) and a number that is not a point (`blocked: [ticked_invalid] --ticked must be all, none, or point numbers from 1 to 26 such as 1-5,7 (got '27').`).
- The note is in each place that shows a release comment: `log`, the Versions tab, the baseline, `system/changelog.csv` and `system/version_report.md`. The third row of the Review sheet names the release after the outputs are written again (the command line does this after the release; in the app, click **Export…** again).

## 4. After the release

**What you see:**

- `W002` is **released (locked)**. The **Versions** tab lists the release with a *Released* chip. The header of the **Harness** tab says *Released · v1.0.0*. The objects that it holds show a lock and *W002 1.0.0* in the **Project** tree and on the diagram.
- When you look at an object of a released harness, a banner under the top bar says *Harness W002 is released (version 1.0.0) and locked. To change it, start a new version.* and has **Start a new version…**. The tooltip of the **Release** step in the top bar counts the released harnesses (*1 of 2 released*).
- The build workbook shows `status released` on **Start here**, with the release date, the author and approver (the name that you gave) and the checker. If the last export had the PDF drawings, the drawing and its title block show the same. The release command exports again. In the app, click **Export…** again.

**What is locked:** you cannot edit the harness, the links that it carries or the pins that it uses. The app refuses the edit and gives the reason. A release also freezes:

- the pins of the device connectors where its wires end (for each harness, also one made from a connection or by hand). The other pins of the same connector stay editable. `import-pinout --replace` refuses a change to a used pin and names the harness.
- the parts of its connectors, wires, contacts and accessories, and of the device connectors that it plugs into,
- the interface types of its links,
- the configuration that its checks and outputs read: all of `derating`, `emc`, `segregation` and `titleblock`, and eight keys of `generation`.

The app and the commands `import-parts` and `config` (also `--apply-profile` and `--ampacity-csv`) refuse a change to these, with the reason and what to do. `harness-design-studio library` only records where the parts data come from, so it is not affected. Example: the parts list of [import data](import-data.md#approved-parts-list), imported after the release:

```
harness-design-studio import-parts wheel-link my-templates/approved-parts.csv --approved Approved --pending Review --rejected Rejected
```

```
...
row 2: OK updated EX-MICROD-9-F
row 3: OK updated EX-MICROD-9-M
row 4: OK updated EX-MICROD-15-F
row 5: OK updated EX-RJ45-F
row 6: OK updated EX-DSUB-9-F
5 part(s) ready, 0 row(s) with problems.
error: This change was blocked because it touches released items.
  - Part EX-MICROD-9-F is used by W002, which is released. W002 is released (version 1.0.0); start a new version to change it.
  - Part EX-MICROD-9-M is used by W002, which is released. W002 is released (version 1.0.0); start a new version to change it.
```

The exit code is 1. `--dry-run` says the same (*Dry run: this import would be blocked. Nothing was changed.*).

**What stays open:** new parts, parts and interface types that no released harness uses, notes and names, and the settings of `segmentation`, `naming` and the other keys of `generation`. The configuration applies to each harness, so while a harness is released, a change to it needs a new version of each released harness. The full list: [`FILE_FORMAT.md`](../FILE_FORMAT.md#what-a-release-freezes).

**The records:**

- After you save a release or a new version, you cannot undo it. The Undo button is off, with the tooltip *This release was saved; it cannot be undone. Start a new version to change the harness.* Before you save, you can undo it.
- The tool keeps a **baseline** (a frozen copy) in `baselines/W002/W002.1.0.0.json`, and an entry in `changelog.json`.
- Show the history:

```
harness-design-studio log wheel-link W002
```

```
Entry | Harness | Version | Event | By | Date | Comment
C0001 | W002 | 1.0.0 | submitted for review | A. Engineer | 2026-10-22 | 
C0002 | W002 | 1.0.0 | released | A. Engineer | 2026-10-22 | First release of the wheel power harness [Released on placeholder configuration (derating, emc, generation, segmentation, segregation, titleblock); accepted by A. Engineer: Practice project: demo values only] [Released with parts that are not approved (EX-MICROD-9-M, EX-WIRE-SINGLE); accepted by A. Engineer: Practice project: example parts only]
```

(The date is the day that you run it.)

**A released file edited by hand:** `harness-design-studio check` reports `released_modified: W002 was changed after its release (version 1.0.0); it no longer matches its baseline.` and ends with exit code 1. It also compares the devices and box connectors, and the parts, interface types and configuration values in the baseline.

To change a released harness, start a new version: [change a released harness](change-a-released-harness.md). What the version number means: [versions](versions.md).

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| A release on placeholders with a short or vague reason. | Reviewers read the reason. Tell what the release is for. |
| You think that the release means the values are correct. | The check examines the harness and the placeholder mark. It cannot judge the numbers. |
| *The comment needs at least 10 characters.* | Write a real comment. |
| *Harness W999 does not exist.* | Check the ID in the **Harness** tab or the **Project** tree (exit code 2). |
| The comment is too long. | With the reasons, it must be 2,000 characters or less. |
| *This change was blocked because it touches released items* when you import parts or change a derating value. | A released harness uses them. Start a new version ([change a released harness](change-a-released-harness.md)). |

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), [`CLI.md`](../CLI.md#harness-design-studio-release).

Next: [change a released harness](change-a-released-harness.md), [use Git and CI](use-git-and-ci.md)

# Use Git and CI

This page tells you how to keep a project in Git, and how to check the project after a merge. It also tells you how to run the full build in a script or on a build server (CI, continuous integration: a server that runs your checks after each push).

**Example** (practice project): all the examples apply; `harness-design-studio new practice --template first-steps` writes the project with its `.gitattributes`, and `check practice` ends with exit code 0 on each example. [Examples](examples.md) lists the example of each feature.

## Contents

- [Before you start](#before-you-start)
- [1. Put a project in Git](#1-put-a-project-in-git)
- [2. After a merge](#2-after-a-merge)
- [3. Compare two checkouts](#3-compare-two-checkouts)
- [4. Run it in a script](#4-run-it-in-a-script)
- [5. Run it on a build server](#5-run-it-on-a-build-server)
- [Other helpers](#other-helpers)
- [Common mistakes](#common-mistakes)

## Before you start

- Git is installed (`sudo apt install git`).
- A project is a **folder of small JSON files** in a fixed format: sorted keys, and the same bytes for the same design. Thus, if two persons edit different devices, parts or config files, Git merges these files without a conflict. A Git diff shows only real changes.
- One file conflicts when two persons both run Generate: `generated/generation.json`, the record of the last Generate. It holds a hash of the full design. The command `harness-design-studio merge-fix` solves this conflict ([how](#when-generatedgenerationjson-conflicts)).
- The format of the files: [`FILE_FORMAT.md`](../FILE_FORMAT.md).

## 1. Put a project in Git

The project folder can be a repository, or a folder in a repository. Example with a practice project:

```
mkdir gitdemo && cd gitdemo
git init -b main .
harness-design-studio new design --template first-steps
git add -A
git commit -m "Start from first-steps"
```

**The `.gitignore` of the project.** The tool wrote `design/.gitignore`. It ignores backup files (`*.bak`), lock files, temporary files, the recovery folder and the backup folders of an upgrade. It does not ignore `outputs/`. You decide if the exports go into the repository. The tool can always make the folder again. To keep the exports out, add `outputs/` to your `.gitignore`.

**The `.gitattributes` of the project.** `harness-design-studio new` also wrote `design/.gitattributes`. It has two effects:

- Git treats `generated/generation.json` as a binary file. If two persons both ran Generate, the merge stops on that file, but Git writes no conflict markers into it ([why and what to do](#when-generatedgenerationjson-conflicts)).
- Git merges the change journal, `journal.jsonl`, with `merge=union`. Git keeps the lines that both sides added, so the journal does not conflict ([the journal after a merge](#the-change-journal-after-a-merge)).

All other files are text, and Git merges them line by line. A project can get its journal file later (`journal --start`, or the upgrade from format 1). Then the tool adds the line of the journal to its `.gitattributes`. If a project has no `.gitattributes`, copy `ci/gitattributes` from the templates (`harness-design-studio templates my-templates`) to `design/.gitattributes`.

**Generate and commit.** Generate one time and commit the result:

```
harness-design-studio generate design
git add -A
git commit -m "Generate harnesses"
```

A second Generate changes nothing:

```
harness-design-studio generate design
git status --short
```

```
0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

`git status` shows no line: no file changed. A real change shows as a real change. For example, change `service_loop_m` from `null` to `0.1` in `design/config/generation.json`:

```
git diff
```

```
-    "service_loop_m": null,
+    "service_loop_m": 0.1,
```

If you then run `harness-design-studio generate design`, the tool also changes `design/generated/generation.json`, because the model changed. Commit the two files before you continue.

**The last commit in the app.** If the project folder is in a Git repository, the **Versions** area of the app shows the last commit of the repository. The line gives who, when, its first line, the short ID and the branch. The app reads the files of the repository. It does not start `git` and does not use the network. The line gives the last commit of the full repository, not only of the project. It does not show changes that you did not commit. The change log of a harness (`harness-design-studio log`) stays the record of who reviewed or released a harness, or started a new version of it.

## 2. After a merge

If Git stops on a conflict in a project file, it puts markers (`<<<<<<<`, `=======`, `>>>>>>>`) in the file. Solve the conflict as for all text files. Then let the tool check the folder:

```
harness-design-studio check design
```

If a file still has markers, `check` shows, for example:

```
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [generated/generation.json]
```

and ends with exit code 1. Other errors can follow, because the tool cannot read the file. After you correct the file:

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 0 warning(s).
```

`harness-design-studio check` does all that `harness-design-studio validate` does. It also finds merge markers, and released harnesses that changed after their release (`released_modified`).

### When `generated/generation.json` conflicts

If two persons each ran Generate on their own branch, the merge stops on `generated/generation.json`. This occurs also when the files that they edited merge without a conflict. Do not edit that file by hand. Use `merge-fix`:

1. Look first. `--dry-run` writes nothing:

   ```
   harness-design-studio merge-fix design --dry-run
   ```

   ```
   generated/generation.json is in conflict. Keeping this branch's version of it; generate writes the record again for the merged design and check tests it.
   Then it would run generate and check.
   Dry run: nothing was written.
   ```

2. Run it:

   ```
   harness-design-studio merge-fix design
   ```

   ```
   generated/generation.json is in conflict. Keeping this branch's version of it; generate writes the record again for the merged design and check tests it.
   0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   2 interfaces and 6 wires checked: 0 error(s)
   --- check
   INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
   3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 0 warning(s).
   Done. The record is written again for the merged design. Commit the merge now: `git add -A`, then `git commit` (or `git merge --continue`).
   ```

3. Commit:

   ```
   git add -A
   git commit
   ```

What `merge-fix` does:

- It finds the files of the project that are in conflict: the files with conflict markers, and the files that Git lists as not merged. It reads the files of the repository and does not start `git`.
- If the record is the only file in conflict, it keeps the version of this branch, then runs `generate` and `check`.
- If both persons made a harness or a connection with the same ID, it solves this too ([how](#when-both-branches-made-the-same-harness-or-connection-id)).
- If another file is in conflict, it refuses, names the files and changes nothing. An example is a line of a device that both persons changed. Solve these conflicts yourself, then run it again.
- It writes only the record (and the files of the renames). `generate` then writes what it always writes. It does not change a harness that a person made by hand.
- If `generate` or `check` is blocked, it puts the record back as it was.
- If the merged design needs a new harness, `generate` makes it. Commit these files too.
- It does not change the Git index. You must run `git add -A`.

With the `.gitattributes` of a new project, the record stays a correct JSON file during the conflict (the version of your branch, no markers). `check` and the app can read the project, and `verify` tells you that the record is out of date (`outputs_outdated`). Without the `.gitattributes`, the file has markers, and `check` shows `merge_conflict` until `merge-fix` has run. `merge-fix` works the same in the two cases.

The same by hand (`merge-fix` does these steps):

```
git checkout --ours design/generated/generation.json
harness-design-studio generate design
harness-design-studio check design
git add -A
git commit
```

You can also use `--theirs`. The side that you keep is not important, because `generate` writes the record again from the merged design. From the side that you keep, it takes only the *Why* texts of released harnesses and the number of the next harness. `check` must end with `0 error(s)`.

Another procedure: keep `generated/` out of Git (a line `generated/` in the `.gitignore` of the repository) and run `generate` after each checkout. Then the record cannot conflict. But the record also holds the reasons that the **Why** tab shows and the number of the next harness. Thus each checkout starts these again from what `generate` finds.

Some other files can conflict when two persons change them on two branches. `merge-fix` does not solve these conflicts:

- `changelog.json` and `baselines/`, when two persons release. Keep the two entries.
- `layout.json`, because all positions of the diagram are in one file.
- Each file in which two persons changed the same object in different ways.
- Files in `outputs/`, if you keep them in Git. The tool makes them from the design. After a merge, run `export` again, or keep the folder out of Git.

A harness or a connection that both persons made with the same ID is in the next section.

### When both branches made the same harness or connection ID

A new harness gets the next free number (`W003`). A new connection (a link) gets the next free `L1`, `L2` … Two persons can each make one on their own branch. Then they get the same ID for two different things. Git then stops on the files: both branches added `physical/harnesses/W003.json`, and both added a link `L1` to `logical/links.json` (Git shows `CONFLICT (add/add)`). `check` shows `merge_conflict` for each file. The app opens the project in recovery mode, without the harness of that file.

In this example, designer A and designer B each made a connection and its harness (with `import-connections --create-harness`). Designer B merges the branch of designer A:

```
harness-design-studio check design
```

```
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [logical/links.json]
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [physical/harnesses/W003.json]
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 2 error(s), 0 warning(s).
```

1. Look first. `--dry-run` writes nothing:

   ```
   harness-design-studio merge-fix design --dry-run
   ```

   ```
   logical/links.json is in conflict: both branches changed it.
   physical/harnesses/W003.json is in conflict: both branches added it.
   Renamed (the other branch's; this branch's keep their IDs):
     harness W003 -> W004
       W003-001 -> W004-001
       W003-002 -> W004-002
       W003-P1 -> W004-P1
       W003-P2 -> W004-P2
     link L1 -> L2
   Note: Harnesses W003 and W004 are both called 'OBC1 to PCDU1'. Give one of them another name.
   Then it would run check.
   Dry run: nothing was written.
   ```

2. Run it, then commit:

   ```
   harness-design-studio merge-fix design
   git add -A
   git commit
   ```

   ```
   logical/links.json is in conflict: both branches changed it.
   physical/harnesses/W003.json is in conflict: both branches added it.
   Renamed (the other branch's; this branch's keep their IDs):
     harness W003 -> W004
       W003-001 -> W004-001
       W003-002 -> W004-002
       W003-P1 -> W004-P1
       W003-P2 -> W004-P2
     link L1 -> L2
   Note: Harnesses W003 and W004 are both called 'OBC1 to PCDU1'. Give one of them another name.
   journal.jsonl holds the entries of 2 lines of work: one merge entry that names them is added.
   journal.jsonl: one entry that names the renames is added.
   --- check
   INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
   3 devices, 2 interfaces, 17 connectors, 4 harnesses: 0 error(s), 0 warning(s).
   Done. Commit the merge now: `git add -A`, then `git commit` (or `git merge --continue`).
   ```

What it does:

- The harness or link of the branch that you are on (that of designer B, the branch that you merge into) keeps its ID. The harness or link of the other branch (that of designer A) gets the next free ID: for a harness, the next free number of the naming pattern; for a link, the next free `L<n>`. The IDs in the renamed harness that start with its ID (its connectors, wires, shields and others) change with it.
- Each entry of the other branch that names a renamed ID changes too. These are the link that a harness was made from, and the place of a loose cable end or a branch point on the diagram (`pos:W003-P2` in `diagram/marks.json`). They are also the label marks of a link, and a waiver or a deviation (`waivers.json`). If the finding of a waiver or deviation names the old ID, the waiver or deviation no longer applies after the rename. `merge-fix` tells you so, and `check` shows the finding until you give it again.
- If both branches made the same harness with the same content, it keeps the harness one time and renames nothing. (Git merges an identical file without a conflict, so usually you see nothing.)
- It shows each rename (`old -> new`). It adds one journal entry, kind `edit`, that names the renames (`harness-design-studio journal design` shows it last). The journal entries from before the merge keep their IDs.
- With `--json`, the renames are under `renamed`.
- It reads from the files of Git (the index and the commit that you are on) which branch added what. It does not start `git`. It does not change your files outside the project, or the Git index.

It refuses, tells you the reason and changes nothing in these conditions:

- The harness has a release history on one of the branches: it is in review or released, or a baseline, a change-log entry or an as-built record names it. Or a baseline holds the link. Released IDs never change. Solve it by hand: rename the draft of the other branch yourself, or keep one of the two.
- Both branches let Generate make a harness for the same group (the same pair of connectors, devices or zones). Keep one of the two versions, then run `generate`.
- Both branches changed an existing harness or link in different ways. This is a real conflict, not a new ID.
- The project folder is not in a Git repository that it can read.
- Another file of the project is in conflict.

One case to know: two new interfaces get the same ID (`IF-003`) on two branches. If they belong to devices of different subsystems, they are in two different files, and Git merges them without a conflict. The project then holds `IF-003` two times, and `check` shows `quarantined: ... duplicate ID 'IF-003'`. Give one of the two interfaces a different ID by hand (in its file in `logical/interfaces/`, and in the wires and pins that name it). Or delete it and add it again. Then run `merge-fix`.

The editor does not show these renames. Use the command line for this step.

### The change journal after a merge

The change journal is the file `journal.jsonl`, with one entry on each line ([format](../FILE_FORMAT.md#overrides-and-the-change-journal-transparency-work-stage-s4-schema-version-stays-1)). Each entry names the entry before it on its own branch. Thus, if two persons each saved changes on their own branch, the entries of the two branches stay correct after Git joins their lines. With the line `journal.jsonl merge=union` in `.gitattributes`, the merge does not stop on the journal.

To record the merge in the journal:

```
harness-design-studio merge-fix design
git add -A
git commit
```

- If both branches added journal entries, `merge-fix` adds one entry of kind `merge` that names the last entry of each branch (`journal.jsonl holds the entries of 2 lines of work: one merge entry that names them is added.`). If no file is in conflict, it writes nothing else.
- If you do not run it, the journal can still be read, and `validate` passes. The entry only records that two lines of work met.
- If the journal is in conflict because the `.gitattributes` line is missing, `merge-fix` keeps the lines of the two sides (as `merge=union` does). Then it adds the entry.
- The journal shows the entries by time, then by author. Thus the number in front of an entry (`#7`) can change after a merge.
- If an entry was changed or removed, `validate` shows `journal_damaged`, for the entries of the two branches.

**Not examined:** if the *Merge* button of a pull request on the GitHub web site obeys `merge=union`. Git on your computer and on a build server obeys it. If a web merge shows a conflict in `journal.jsonl`, merge on your computer and run `merge-fix`.

In the app, the project can change on disk, for example after a `git pull`. Then the window **Project changed on disk** opens with **Reload** and **Keep my version**.

## 3. Compare two checkouts

```
harness-design-studio compare OLD NEW
```

`compare` lists what was added, removed and changed between two project folders, for example two checkouts of different commits. It changes nothing. For two equal folders it shows:

```
# Project comparison

Comparing c1 with c2: 0 added, 0 removed, 0 changed.

No differences.
Not compared: the generation record, the contents of baselines (only their version, date, name, comment and hash), and the files of the outputs folders.
```

An example with changes is in [change a released harness](change-a-released-harness.md#compare-two-copies-of-a-project).

## 4. Run it in a script

Each `harness-design-studio` command gives an exit code:

| Code | Meaning |
| --- | --- |
| 0 | success |
| 1 | the project has errors, or a step is blocked |
| 2 | a usage error, or a project that the tool cannot read |
| 130 | you pressed Ctrl-C |

All commands refuse a project with damaged files with exit code 2, but `validate` and `check` list the damage and end with exit code 1. Thus `&&` stops at the first problem:

```
harness-design-studio validate design && harness-design-studio generate design && harness-design-studio drc design && harness-design-studio export design
```

The templates contain a script for this. Copy the templates and run the script:

```
harness-design-studio templates my-templates
sh my-templates/ci/build.sh design
```

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 0 warning(s).
0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
2 interfaces and 6 wires checked: 0 error(s)
35 files written to design/outputs (model <hash>).
Build workbooks: design/outputs/harnesses/W001/W001_build.xlsx, design/outputs/harnesses/W002/W002_build.xlsx.
2 interfaces and 6 wires checked: 0 error(s)
build ok: design/outputs
```

This is the output for the project above, which was generated before. On a project that was never generated, the first count line shows `9 connectors, 0 harnesses`, and the next line starts with `2 added`. The model hash is different for each project.

The script runs `check`, `generate`, `verify`, `drc`, `export` and `verify --outputs`. If `drc` finds errors that are not waived, the script shows the report and stops with exit code 1. At the end it shows `build ok`.

You can also import data in a script, for example interfaces with `import-interfaces` and connections with `import-connections` ([`CLI.md`](../CLI.md)).

## 5. Run it on a build server

`my-templates/ci/github-actions.yml` is a GitHub Actions workflow. It does the same steps after each push, with the step `harness-design-studio drc`. If an error is not waived, the build fails, and the workflow keeps `drc-report.md` as a download.

1. Copy the file to `.github/workflows/` in your design repository.
2. Put the `.deb` package of the tool in the repository, under `tools/`. The workflow installs it, runs the checks and keeps `design/outputs` as a download.
3. Change the folder name `design` and the path of the package to agree with your repository.

The build server needs no network access for the tool, because the tool does not use the network.

Nobody ran this file on a build server for this page. The script `ci/build.sh` was run (above).

## Other helpers

- **Upgrade a project.** `harness-design-studio migrate design` upgrades a project that an older version of the tool saved. On a current project it shows `Already up to date.`
  - Look first with `harness-design-studio migrate design --dry-run`. It writes nothing. It shows the files that would change and the objects of each kind before and after. It also shows the model hash and a full export before and after, and the values that it cannot carry over. It ends with exit code 0 only if nothing is lost.
  - The upgrade copies the original files to `.migration-backup-v<N>/` (N is the old format) and writes a record there (`MIGRATION.json`). Then it reads the project again and checks that the model hash, the findings, the released baselines and a full export are the same. If one of them is different, or the write fails, it puts all the files back, tells you so and ends with exit code 1.
  - Git ignores the backup folder (`.migration-backup-v*/` is in the `.gitignore` of the project). Keep it until you have examined the upgraded project.
  - The editor asks one time when you open a project in an older format (**Upgrade**, **Open read-only** or **Cancel**).
  - A command that saves (`generate`, the imports, `override`, `release` and the others) does not upgrade a project. It refuses it and writes nothing. `validate`, `check`, `drc` and `export` still read it.
  - After the upgrade, an older version of the tool cannot edit the project.
  - The procedure, with the output: [upgrade a project](upgrade-a-project.md).
- **JSON Schemas.** `harness-design-studio schema design/schemas` writes JSON Schemas of the project files, for editors that complete and check JSON. The command tells you how to use them in VS Code.
- **The review checklist.** `design-review-checklist.md` in the templates is a list for the person who releases a harness. The project can hold it:
  1. Edit the file first, and remove the points that do not apply.
  2. Run `harness-design-studio config design --review-checklist my-templates/design-review-checklist.md`. The tool puts the points of the list into `config/naming.json` (key `review_checklist`).
  3. Commit the file. Then all colleagues see the same points on the **Review** page and on the Review sheet.

  A release records the points ticked with `release --ticked` in its comment, with the hash of the list. Thus a later reader can tell which list it was ([release a harness](release-a-harness.md#optional-a-review-checklist-and-its-ticks)). The ticks of the **Review** page stay on each computer, and you do not commit them.

## Common mistakes

- **You merge by taking one side of a full file.** Run `harness-design-studio check` after the merge.
- **You edit a released harness in a text editor.** `check` shows it (`released_modified`). Start a new version ([change a released harness](change-a-released-harness.md)).
- **You commit the lock file.** The `.gitignore` that the tool writes ignores `.harness.lock`. If you copied the project without the `.gitignore`, add the lines yourself.
- **CI fails with exit code 1 and the drc report.** There are errors that are not waived. The report tells you which.

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), [`CLI.md`](../CLI.md).

Next: [release a harness](release-a-harness.md), [user manual index](README.md)

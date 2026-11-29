# Use Git and CI

This page shows how to keep a project in Git, how to check it after a merge, and how to run the whole build in a script or on a build server (CI, continuous integration: a server that runs your checks on every push).

**Example** (practice project): every example will do; `harness-design-studio new practice --template first-steps` writes the project with its `.gitattributes`, and `check practice` ends with exit code 0 on every example. [Examples](examples.md) lists the example of each feature.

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
- A project is a **folder of small JSON files**, written in a fixed format (sorted keys, the same bytes for the same design). So two people who edit different parts of the design (different devices, different parts, different config files) get a clean merge of those files, and a Git diff shows only real changes. The one file that does not merge cleanly is `generated/generation.json`, the record of the last Generate: it holds a hash of the whole design, so when both people ran Generate it conflicts every time. The command `harness-design-studio merge-fix` resolves exactly that conflict ([how](#when-generatedgenerationjson-conflicts)). The format is in [`FILE_FORMAT.md`](../FILE_FORMAT.md).

## 1. Put a project in Git

The project folder can be a repository, or a folder inside one. Example, with a practice project:

```
mkdir gitdemo && cd gitdemo
git init -b main .
harness-design-studio new design --template first-steps
git add -A
git commit -m "Start from first-steps"
```

The tool wrote a `.gitignore` inside the project (`design/.gitignore`). It ignores backup files (`*.bak`), lock files, temporary files and the recovery folders. It does not ignore `outputs/`. Decide for yourself whether the exports belong in the repository; the folder can always be made again. To leave them out, add `outputs/` to your own `.gitignore`.

`harness-design-studio new` also wrote a `.gitattributes` (`design/.gitattributes`, since version 1.9). It has two effects. Git treats `generated/generation.json` as a binary file, so a merge in which two people both pressed Generate stops on that file without writing conflict markers into it ([why and what to do](#when-generatedgenerationjson-conflicts)). And Git merges the change journal, `journal.jsonl`, with `merge=union`: it keeps the lines that both sides added, so the journal does not conflict ([the journal after a merge](#the-change-journal-after-a-merge)). Every other file stays text and merges line by line. A project that gets its journal file later (`journal --start`, or the upgrade from format 1) gets the journal's line added to its `.gitattributes`. A project made before 1.9 does not have the file: copy `ci/gitattributes` from the templates (`harness-design-studio templates my-templates`) to `design/.gitattributes`.

Work as usual, then commit. Generate once and commit the result:

```
harness-design-studio generate design
git add -A
git commit -m "Generate harnesses"
```

A second generation changes nothing:

```
harness-design-studio generate design
git status --short
```

```
0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
2 interfaces and 6 wires checked: 0 error(s)
```

(No line from `git status`: nothing changed.) A real change shows as a real change. After setting `service_loop_m` from `null` to `0.1` in `design/config/generation.json`:

```
git diff
```

```
-    "service_loop_m": null,
+    "service_loop_m": 0.1,
```

Running `harness-design-studio generate design` then also changes `design/generated/generation.json`, because the model changed. Commit both before you go on.

**Who made the last change.** When the project folder is inside a Git repository, the **Versions** area of the app shows a line with the last commit of that repository: who, when, its first line, the short id and the branch (since 1.4.0). The app reads the repository's own files; it does not run `git` and needs no network. It names the last commit of the whole repository, not of the project alone, and it does not see changes you have not committed yet. The change log of a harness (`harness-design-studio log`) stays the record of who reviewed, released or gave it a new version.

## 2. After a merge

If Git stops on a conflict inside a project file, it leaves markers (`<<<<<<<`, `=======`, `>>>>>>>`) in the file. Resolve it like any text conflict. Then let the tool check the folder:

```
harness-design-studio check design
```

Before the conflict is resolved, this prints:

```
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [generated/generation.json]
```

and exits with 1. Other errors may follow, because the broken file could not be read (for example unknown devices). After the fix:

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 0 warning(s).
```

`harness-design-studio check` does everything `harness-design-studio validate` does, and also finds merge markers and released harnesses that were edited after their release (`released_modified`).

### When `generated/generation.json` conflicts

When two people each pressed Generate on their own branch, the merge stops on `generated/generation.json` (the line `"input_hash"`), although the files they edited merged without a conflict. Nobody should edit that file by hand. One command lets the tool write the record again for the merged design:

```
harness-design-studio merge-fix design
git add -A
git commit
```

`merge-fix` first looks at which files of the project are in conflict, the files with conflict markers and the files Git still lists as unmerged (it reads the repository's own files; it does not start `git`). If the record is the only one, it keeps this branch's version of it, runs `generate` and then `check`, and prints what they print. A harness or a connection that both people made with the same ID it also resolves ([how](#when-both-branches-made-the-same-harness-or-connection-id)). If any other file is in conflict (for example both people changed the same line of a device), it refuses, names the files and changes nothing; resolve those yourself, then run it again. It writes nothing itself except that record (and the files of the renames); `generate` then writes what it always writes, and a harness that a person made by hand is never touched. If `generate` or `check` is blocked, the record is put back as it was found. When the merged design needs no new harness, `generate` prints `0 added, 0 changed, ... unchanged`; if it does, `generate` builds it and you commit those files too. `git add -A` is still yours to run: `merge-fix` does not change the Git index.

With the `.gitattributes` of a new project, the record is a valid JSON file during the conflict (our side, no markers), so `check` and the app can read the project and `verify` says that the record is out of date. Without it, the file holds the markers and `check` reports `merge_conflict` until `merge-fix` has run. `merge-fix` works the same way in both cases.

The same by hand (this is what `merge-fix` does):

```
git checkout --ours design/generated/generation.json
harness-design-studio generate design
harness-design-studio check design
git add -A
git commit
```

(`--theirs` works as well. Which side you keep hardly matters, because `generate` writes the record again from the merged design: it takes over only the *Why* texts of released harnesses and the number of the next harness from the side you keep.) `check` must end with `0 error(s)`.

Another way is to keep `generated/` out of Git (a line `generated/` in the `.gitignore` of the repository) and to run `generate` after every checkout. Then the record can never conflict, but it also holds the reasons that the Why tab shows and the number of the next harness, so each checkout starts those from what `generate` finds.

By design, a few other files can conflict when two people change them on two branches, and `merge-fix` leaves them to you: `changelog.json` and `baselines/` when two people release (keep both entries), `layout.json` (all positions of the diagram are in one file), and any file in which both people changed the same object in different ways. A harness or a connection that both people made with the same ID is the next section. Files in `outputs/`, if you keep them in Git, are made from the design: after a merge run `export` again, or leave the folder out of Git.

### When both branches made the same harness or connection ID

A new harness gets the next free number (`W003`), and a new connection (a link) the next free `L1`, `L2` ... Two people who each make one on their own branch get the same ID for two different things. Git then stops on the files: both branches added `physical/harnesses/W003.json` (Git says `CONFLICT (add/add)`), and both added a link `L1` to `logical/links.json`. `check` reports `merge_conflict` for each file, and the app opens the project in recovery mode without the harness of that file. Here Ann and Bob each made a connection and a harness from it, and Bob merges Ann's branch:

```
harness-design-studio check design
```

```
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [logical/links.json]
ERROR   merge_conflict: The file contains unresolved Git merge conflict markers. Resolve the conflict first. [physical/harnesses/W003.json]
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 2 error(s), 0 warning(s).
```

Look first at what `merge-fix` would do; `--dry-run` writes nothing:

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

Then run it, and commit:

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

- The harness or link of the branch you are on (Bob's, the branch you merge into) keeps its ID. The other branch's (Ann's) gets the next free ID: a harness the next free number of the naming pattern, a link the next free `L<n>`. The IDs inside the renamed harness that start with its ID (its connectors, wires, shields and so on) change with it.
- Every entry of the other branch that names a renamed ID is changed too: the link a harness was made from, the place of a loose cable end on the diagram (`pos:W003-P2` in `diagram/marks.json`), the label marks of a link, and a waiver or a deviation (`waivers.json`). A waiver or deviation whose finding names the old ID no longer applies after the rename; `merge-fix` says so, and `check` shows the finding until you give it again.
- When both branches made the same harness with the same content, it is kept once and nothing is renamed. (Git merges an identical file without a conflict, so usually you see nothing at all.)
- It prints every rename (`old -> new`) and adds one entry to the journal, kind `edit`, that names them (`harness-design-studio journal design` shows it last). The journal entries written before the merge keep the IDs they had.
- `--json` lists the renames under `renamed`.
- It reads which branch added what from Git's own files (the index and the commit you are on); it does not start `git`. Your files outside the project and the Git index are not changed.

It refuses, names the reason and changes nothing:

- when the harness has a release history on either branch (it is in review or released, or a baseline, a change-log entry or an as-built record names it), or a baseline holds the link. Released IDs never change. Resolve it by hand: rename the other branch's draft yourself, or keep one of the two;
- when both branches let Generate make a harness for the same group (the same pair of connectors, devices or zones). Keep one of the two versions, then run `generate`;
- when both branches changed an existing harness or link in different ways (a real conflict, not a new ID);
- when the project folder is not in a Git repository it can read;
- when another file of the project is in conflict. One case to know: two new interfaces get the same ID (`IF-003`) on two branches. When they belong to devices of different subsystems they are kept in two different files and Git merges them without a conflict; the project then holds `IF-003` twice, `check` reports `quarantined: ... duplicate ID 'IF-003'`, and `merge-fix` puts every file back. Give one of the two interfaces another ID by hand (in its file in `logical/interfaces/` and in the wires and pins that name it) or delete it and add it again, then run `merge-fix`.

The editor does not show these renames; use the command line for this step.

### The change journal after a merge

The change journal is the file `journal.jsonl`, one entry per line ([format](../FILE_FORMAT.md#overrides-and-the-change-journal-transparency-work-stage-s4-schema-version-stays-1)). Each entry names the entry before it on its own branch, so when two people each saved changes on their own branch, both branches' entries stay valid after Git has put their lines together. With the line `journal.jsonl merge=union` in `.gitattributes`, the merge does not stop on the journal at all. Then record the merge in the journal:

```
harness-design-studio merge-fix design
git add -A
git commit
```

`merge-fix` adds one entry of kind `merge` that names the last entry of each branch, and writes nothing else when no file is in conflict. If you do not run it, the journal still reads and `validate` passes; the entry only records that two lines of work met. When the journal is in conflict because the `.gitattributes` line is missing, `merge-fix` keeps the lines of both sides (what `merge=union` would have done) before it adds the entry. The journal shows the entries by time, then author, so the number in front of an entry (`#7`) can change after a merge. A changed or removed entry is still found: `validate` reports `journal_damaged`, on either branch's entries.

**Not verified:** whether the *Merge* button of a pull request on the GitHub web site honours `merge=union`. Git on your computer and on a build server does. If a web merge reports a conflict in `journal.jsonl`, merge on your computer and run `merge-fix`.

In the app, a project that changes on disk (for example after a `git pull`) shows "Project changed on disk" with **Reload** and **Keep my version**.

## 3. Compare two checkouts

```
harness-design-studio compare OLD NEW
```

lists what was added, removed and changed between two project folders, for example two checkouts of different commits. It changes nothing. Equal folders print `No differences.` The last line names what is not compared (the generation record, the contents of baselines and the files of the outputs folders). An example with output is in [change a released harness](change-a-released-harness.md#compare-two-copies-of-a-project).

## 4. Run it in a script

Every `harness-design-studio` command returns an exit code: **0** success, **1** the project has errors or a step is blocked, **2** a usage error or a project that cannot be read (a project with damaged files is refused with 2 by every command except `validate` and `check`, which list the damage and end with 1), **130** you pressed Ctrl-C. So `&&` stops at the first problem:

```
harness-design-studio validate design && harness-design-studio generate design && harness-design-studio drc design && harness-design-studio export design
```

The templates contain a ready script. Copy the templates and run it:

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
2 interfaces and 6 wires checked: 0 error(s)
build ok: design/outputs
```

(This is the output for the project above, which was generated before. On a project that was never generated, the connectors line reads `9 connectors, 0 harnesses` and the next line reads `2 added`. The model hash differs from project to project.)

The script runs `check`, `generate`, `verify`, `drc` (it stops if there are unwaived errors), `export` and `verify --outputs`. It ends with `build ok`.

Importing interfaces is not part of a script: it works in the app only ([import data](import-data.md)).

## 5. Run it on a build server

`my-templates/ci/github-actions.yml` is a GitHub Actions workflow that does the same on every push, including the `harness-design-studio drc` step (it fails the build when an error is not waived and keeps `drc-report.md` as a download). Copy it to `.github/workflows/` in your design repository. It expects the `.deb` package of the tool in the repository (under `tools/`), installs it, runs the checks and keeps `design/outputs` as a download. Change the folder name `design` and the package path to match your repository. The build server needs no network access to the tool itself, because the tool never uses the network.

This file was not run on a build server for this page. The `ci/build.sh` script was run (above).

## Other helpers

- `harness-design-studio migrate design` upgrades a project saved by an older tool version. On a current project it says `Already up to date.` Look first with `harness-design-studio migrate design --dry-run`: it writes nothing and prints the files that would change, the objects of each kind before and after, the model hash before and after (they must be equal), a full export before and after (it must be identical) and anything that could not be carried over; it exits 0 only if nothing would be lost. The upgrade itself copies every original file to `.migration-backup-v<N>/`, writes a record there (`MIGRATION.json`: the formats, the tool version, the SHA-256 of every file before and after, the model hash and the counts), reloads the project and checks that the hash, the findings of `validate` and `check`, the released baselines and a full export are the same as before. If any differs, or the write fails, it puts every file back from the backup, says so and exits 1. The backup folder is ignored by Git (`.migration-backup-v*/` is in the project's `.gitignore`); keep it until you have looked at the upgraded project. The editor asks once when you open a project in an older format (*Upgrade*, *Open read-only* or *Cancel*) and does not upgrade it before you answer; after an upgrade a tool of an older version can no longer edit the project. Since format 2 (after 1.17.1, D-226) a command that saves (`generate`, the imports, `override`, `release` and the others) does not upgrade a project of an older format on the way: it says *This project is in format 1, ... Upgrade it first* and writes nothing; `validate`, `check`, `drc` and `export` still read it. A tool of version 1.x opens a format 2 project read-only. The steps, with the output to expect: [Upgrade a project to format 2](upgrade-a-project.md).
- `harness-design-studio schema design/schemas` writes JSON Schemas of the project files, for editors that complete and check JSON. The command tells you how to use them in VS Code.
- `design-review-checklist.md` in the templates is a list for the person who releases a harness. Since 4.3.0 the project can hold it: `harness-design-studio config design --review-checklist my-templates/design-review-checklist.md` takes its list items into `config/naming.json` (key `review_checklist`; edit the file first and take out what does not apply), so the list is committed with the design and every colleague sees the same points on the Review page and the Review sheet. A release records the points ticked with `release --ticked` in its comment, with the list hash, so a later reader can tell which list it was ([release a harness](release-a-harness.md#optional-a-review-checklist-and-its-ticks)). The ticks of the Review page stay on each computer and are not committed. A 4.2.x tool keeps the key when it saves, but shows no Review page and writes no Review sheet, and its `verify --outputs` refuses the outputs of 4.3.0; update the team together.

## Common mistakes

- **Merging by taking one side of a whole file.** Check with `harness-design-studio check` afterwards.
- **Editing a released harness in an editor.** The check reports it. Start a new revision instead ([change a released harness](change-a-released-harness.md)).
- **Committing the lock file.** `.harness.lock` is ignored by the `.gitignore` the tool writes. If you copied the project without it, add the lines yourself.
- **CI fails with exit code 1 and the drc report.** There are unwaived errors. The report says which.

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), [`CLI.md`](../CLI.md).

Next: [release a harness](release-a-harness.md), [user manual index](README.md)

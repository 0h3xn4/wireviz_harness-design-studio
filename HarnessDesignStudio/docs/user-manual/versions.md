# Versions

A harness has a **version** of three numbers, MAJOR.MINOR.PATCH: `1.0.0`, `1.1.0`, `2.0.0`. This page tells you what the numbers mean and how the tool calculates the next version. It also tells you what the tool says about your selection, and what became of the revision letters of 2.x.

**Example** (practice project): `harness-design-studio new practice --template released-harness` makes a finished example: W002 has the baseline `W002.1.0.0` and is the draft of its minor version 1.1.0.

## Contents

- [The three numbers](#the-three-numbers)
- [Start a new version](#start-a-new-version)
- [Choose the kind again](#choose-the-kind-again)
- [The notes on the kind](#the-notes-on-the-kind)
- [Where the version shows](#where-the-version-shows)
- [The letters of 2.x](#the-letters-of-2x)
- [After a merge with a branch of 2.x](#after-a-merge-with-a-branch-of-2x)
- [Common mistakes](#common-mistakes)

## The three numbers

- A new harness starts at `1.0.0`. This applies to a harness that Generate makes and to a harness that you make by hand.
- The status tells you the state of the harness: *draft*, *in review* or *released*. The version does not. After **New version**, a draft already has the version that it will get at its release (`1.1.0`, draft).
- The tool puts versions in order by their numbers, not as text: `1.10.0` comes after `1.9.0`.
- A version has no leading zero and no prefix: `1.10.2`, not `01.10.2` or `v1.10.2`. The screen shows the short form `v1.1.0` in the top bar and in the chips of the **Harness** tab (*Released · v1.1.0*). The files and the commands write `1.1.0`.
- A baseline has the name `<harness>.<version>` (`W002.1.1.0`). The tool keeps it in `baselines/W002/W002.1.1.0.json`.

## Start a new version

A released harness is locked. To change it, start its next version and select the **kind**. The tool calculates the version from the released version:

| Kind | Meaning (the words of the harness plan template) | From `1.4.2` |
| --- | --- | --- |
| major | not compatible with the versions before it | `2.0.0` |
| minor | adds something and stays compatible | `1.5.0` |
| patch | a fix that stays compatible | `1.4.3` |

**On the command line:**

```
harness-design-studio new-version practice W002 --kind minor --by "Designer 1" --comment "Add wire colours, nothing else changes"
```

In the practice project, after you release version 1.1.0 ([release a harness](release-a-harness.md)), the output is:

```
New version 1.2.0 of W002: done.
```

- `--kind` is necessary. The tool does not suggest a kind, because the draft is still the released design at this step.
- `revise` is the older name of `new-version`. It takes the same options.

**In the app:**

1. Click **New version…** in the **Versions** tab or in the **Harness** tab. Or select **Start a new version…** on a banner or in the **Design** menu.
2. The window **New version of W002** opens. It lists the three kinds, with no kind selected. Each kind shows the version that it gives, for example *Minor: adds something and stays compatible (1.0.0 → 1.1.0)*.
3. Select a kind. **Start new version** stays off until you select one.
4. Click **Start new version**.

The full procedure is on [change a released harness](change-a-released-harness.md).

A new version must be higher than all baselines of the harness. If it is not, the tool refuses it with `version_not_higher`. This also applies when a merge brought in a higher baseline.

## Choose the kind again

Often you know the kind only after the change. You can select the kind again while the harness is a draft after a release, before its review starts. Run `new-version` again with the other kind. In the practice project (the draft 1.1.0 after the release of 1.0.0):

```
harness-design-studio new-version practice W002 --kind patch --by "Designer 1" --comment "Only the label text changed after all"
```

```
Version 1.1.0 of W002 becomes 1.0.1 (patch): done.
```

- The tool calculates the version again from the released version (`1.0.0`). Nothing else of the draft changes. The change log gets one entry *version changed*.
- In the app, **New version…** on such a draft opens the window **Choose the kind of version of W002 again**.
- If you select the kind that the draft already has, the tool refuses it (`kind_unchanged`):

  ```
  blocked: [kind_unchanged] --kind: W002 is already version 1.0.1, the patch version after 1.0.0; choose another kind to change it.
  ```

- After the review starts, you cannot change the kind (`in_review`). Release the harness, then start the next version.

## The notes on the kind

The tool gives two notes. The notes do not change a version and do not block anything. The decision stays with you.

- **A major version.** When you select major, the command and the window show: *A major version says that this harness is not compatible with its earlier versions. The harness plan template gives such a harness a new ID instead (TH01 becomes TH02, not TH01 2.0.0).* The tool does not apply this naming rule.
- **A pinout change in a minor or patch version.** At `review` and `release`, the tool compares the draft with the last baseline. Their windows do this too. If the version is minor or patch and the change is at an end that plugs into a device, the tool shows, for example: *This version changes the pinout at a device (cable connector W002-P1). The harness plan template calls that an incompatible change.*
  - The tool counts a cable connector that mates with a device connector whose part, gender or keying changed.
  - It counts a cable connector that mates with a different device connector.
  - It counts a wire that was added, removed or moved at such a connector.
- Between minor and patch the tool says nothing. That difference is about intent, and a diff cannot show intent.

With `--json`, both notes are in the list `notes`.

## Where the version shows

- **Screen:**
  - the top bar (*v1.0.0*, or the lowest and the highest, *v1.0.0-2.1.0*);
  - the **Versions** tab (the column *Version*, **Compare version … with …**);
  - the Inspector (*Version*) and the chips of the **Harness** tab;
  - the tooltip of a harness in the project tree, and the lock on a device (*W002 1.0.0*).
- **Files:**
  - the title block of the drawings (*VERSION*) and their header (`Version 1.1.0  status draft`);
  - *Start here* of the build workbook;
  - `system/changelog.csv` and the *Change log* sheet of `system/system.xlsx` (column *Version*, events *new version started* and *version changed*);
  - `system/version_report.md` and `system/export.json`.
- **For scripts:** `system/export.json` and `log --json` write `version`. The `format_version` of `system/export.json` is 2. It has no key `revision` (3.0.x had this key with the same value; 4.0.0 removed it). In an expression field, write `harness.version` (`harness.revision` of 3.0.x is not available).

## The letters of 2.x

Up to 2.x, the tool used the word **revision** and counted letters: A, B … Z, AA. The upgrade to format 3 (`migrate`, or the question of the editor) changes each letter into a version by its position: **the Nth letter is N.0.0**. A is `1.0.0`, B is `2.0.0`, Z is `26.0.0`, AA is `27.0.0`. This rule applies to the harness, to each of its baselines and to each change-log entry.

If a value is not a letter and not a version (`A1`, `-`), the tool does not guess:

1. Run `migrate --dry-run`. It lists the value.
2. Give the version with `--set-version`, for example `migrate DIR --set-version W002:A1=1.1.0`.

`diff` still accepts an old letter and tells you the version:

```
harness-design-studio diff practice W002 --from A
```

```
A is read as version 1.0.0: the letters of format 2 became versions at the upgrade to format 3, the Nth letter N.0.0.
# W002: working design against version 1.0.0
...
```

These still say *revision*: the journal entries from before the upgrade (they record what occurred), files that 2.x exported, printed drawings, and the migration record. The migration record gives both words (`W002: revision B → version 2.0.0`).

## After a merge with a branch of 2.x

Upgrade the main branch first. Then update the other branches before you merge them. You can merge a branch in format 2 into a branch in format 3. Then the merge can bring the key `revision` and a letter into a file of format 3: a harness, a change-log entry or a baseline. `check` and the editor then put that object aside and show, for example:

```
ERROR   quarantined: A harness could not be loaded and was set aside: revision: Extra inputs are not permitted (line 200) [physical/harnesses/W002.json]
ERROR   revision_not_version: harness W002 holds the revision 'A' of format 2; in format 3 that is version 1.0.0. A branch in format 2 was merged into a project in format 3: `harness-design-studio merge-fix DIR` rewrites the key and the letter. [physical/harnesses/W002.json]
```

To correct it:

1. Run `harness-design-studio merge-fix DIR --dry-run`. It shows each change and writes nothing:

   ```
   A branch in format 2 was merged: its versions are rewritten for format 3:
     physical/harnesses/W002.json: harness W002: revision 'A' -> version 1.0.0
   Then it would run check.
   Dry run: nothing was written.
   ```

2. Run `harness-design-studio merge-fix DIR`. It changes each key and letter by the same rule (A is `1.0.0`), moves a baseline to its new name, and runs `check`.
3. Commit the result.

If a value is not a letter, `merge-fix` does not guess. Write its version by hand. See [use Git and CI](use-git-and-ci.md).

## Common mistakes

- **`--kind` is missing.** `new-version` and `revise` need it. The tool does not select a kind for you.
- **"W002 is not released, so it can be edited directly."** A draft that was never released has no version to start from. Edit it, then release it as `1.0.0`.
- **"W002 is in review, so the kind of its version can no longer be chosen again".** Release it, then start the next version.
- **"Version 1.1.0 of W002 is not higher than its baseline 1.1.0".** A merge brought in a baseline of the same version. Select a larger kind.
- **A script reads a version as text.** A script that puts `1.10.0` before `1.9.0` sorts as text. Sort by the three numbers.

More: [release a harness](release-a-harness.md), [change a released harness](change-a-released-harness.md), [`CLI.md`](../CLI.md#harness-design-studio-new-version), [the glossary](../GLOSSARY.md).

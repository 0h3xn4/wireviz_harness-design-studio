# Cut a release of the tool

This page walks through releasing a new version of Harness Design Studio in plain words; the exact checklist, step by step, is [`../RELEASE.md`](../RELEASE.md).

**Two things are called "release" here.** A *product release* is a new version of the tool (this page). A *harness release* is what a user does inside a project to lock a harness; that is in the [user manual](../user-manual/release-a-harness.md). Do not mix them up.

## Contents

- [Who does what](#who-does-what)
- [Before you start](#before-you-start)
- [1. Prepare the version](#1-prepare-the-version)
- [2. Run the automatic checks](#2-run-the-automatic-checks)
- [3. The steps only a person can do](#3-the-steps-only-a-person-can-do)
- [4. After the release](#4-after-the-release)
- [If a check fails](#if-a-check-fails)

## Who does what

| Part | Who | Where it is described |
| --- | --- | --- |
| Steps 1 to 11 (with 7a, 8a and 11a): version, lint, verifiers, performance, fuzzing, soak, tests, SBOM, vulnerability scan, reproducible build, packages, checksums | The release check program, run by a developer | `python -m tools.release_check` |
| Steps 12 to 14: a test on a clean machine, usability sessions, the owner's sign-off | People. The owner waived 12 and 13 for 0.1.0 (T-30, T-27) and waived the condition of 14 (T-31); the publication records of 1.0.0 to 5.3.0 and of 1.17.1rc2 and 2.0.0rc1 in `compliance/SIGNOFF.md` say that these waivers stand, and nobody has signed off 1.1.0 to 5.3.0, 1.17.1rc2 or 2.0.0rc1 as the owner. | [`../RELEASE.md`](../RELEASE.md), [`../../compliance/DEVIATIONS.md`](../../compliance/DEVIATIONS.md) |
| Step 15: tag the merge commit | A person | [`../RELEASE.md`](../RELEASE.md) step 15 |
| Building the packages and publishing the release page | The workflow `.github/workflows/release.yml`, started by pushing the tag | [`../RELEASE.md`](../RELEASE.md) step 15 |

Pushing the tag `vX.Y.Z` (or publishing a release that creates the tag on GitHub) starts `.github/workflows/release.yml`. It checks that the tag matches the version and the changelog. Then one job for each platform builds its packages and runs a smoke test on the finished files: Linux (the `.tar.gz` and the `.deb`, with the packaged self-test) and Windows (the setup program and the portable `.zip`). The last job, which alone publishes, signs the packages and the SBOMs (Sigstore, without a key), puts everything that is not a package into one release bundle, `harness-design-studio-<version>-release-bundle.tar` (the sources of the LGPL and GPL components, the SBOMs, the inventories, the notices, the offline-audit report and those signatures; `tools/release_bundle.py`, D-232), writes one `SHA256SUMS` over the four packages and the bundle, signs it, and creates the GitHub release page with seven files: the four packages, `SHA256SUMS`, `SHA256SUMS.sigstore.json` and the bundle (with `workflow_dispatch` and the tag name you can run it again; it then replaces the files). Up to 2.0.0 every file was attached on its own (221 files for 2.0.0); 2.0.1 was the first release with the seven files, 2.1.0 the second, 2.1.1 the third, 2.2.0 the fourth, 2.3.0 the fifth, 2.3.1 the sixth, 2.4.0 the seventh, 3.0.0 the eighth, 3.0.1 the ninth, 3.1.0 the tenth, 4.0.0 the eleventh, 4.0.1 the twelfth, 4.1.0 the thirteenth, 4.2.0 the fourteenth, 4.3.0 the fifteenth, 4.4.0 the sixteenth, 4.4.1 the seventeenth, 5.0.0 the eighteenth, 5.1.0 the nineteenth, 5.1.2 the twentieth, 5.2.0 the twenty-first and 5.3.0 the twenty-second (5.1.1 has no page: its release runs failed at the source step). A failed build or smoke test on any platform, a missing package kind, a missing bundle or a bundle that lacks a file it must hold stops the release before anything is published. The tag is still a person's step. The Windows packages have no Authenticode signature: that step runs only when the certificate secrets exist (`../RELEASE.md`, *Windows packages*), and none exist.

"Step 14" means the owner's sign-off. "14 steps" in the evidence reports means the number of automatic checks. They are not the same.

## Before you start

- You need Ubuntu 24.04 for `tools.release_check` (the Windows packages are built by the release workflow, see [`RELEASE.md`](../RELEASE.md), [D-149](../DECISIONS.md)), the development environment from [`setup-and-tests.md`](setup-and-tests.md), and network access for the SBOM and the vulnerability scan (or a wheelhouse made with `python -m tools.vendor`).
- Every change since the last release is in `HarnessDesignStudio/CHANGELOG.md` under `## Unreleased`.
- The pull request with the changes is merged, or you are working on the branch that will be.

## 1. Prepare the version

1. Choose the new number (semantic versioning). Change it in `pyproject.toml` and `src/harness_design_studio/__init__.py`.
2. In `CHANGELOG.md`, rename the `## Unreleased` heading to the new version and date, say there what changed and what is still open, and put a fresh empty `## Unreleased` above it. The release check compares the changelog with the version, skips the *Unreleased* section and fails while it has text.
3. Check the documents that quote the version or the release state: the root [`README.md`](../../../README.md), [`../../README.md`](../../README.md) (it only links to the status), [`../STATUS.md`](../STATUS.md) (the status and the release history: add the new release here, and the line about the latest release in the root README), [`../../CLAUDE.md`](../../CLAUDE.md) (the status section: latest published release; the long history goes to [`CLAUDE_HISTORY.md`](CLAUDE_HISTORY.md)), [`../../compliance/SIGNOFF.md`](../../compliance/SIGNOFF.md), [`../OPEN_DECISIONS.md`](../OPEN_DECISIONS.md), and the pages that print the version (`harness 1.17.0` in [`../INSTALL.md`](../INSTALL.md), [`../TROUBLESHOOTING.md`](../TROUBLESHOOTING.md), [`../examples/README.md`](../examples/README.md) and [`setup-and-tests.md`](setup-and-tests.md); the version of the tutorial in [`../GETTING_STARTED.md`](../GETTING_STARTED.md); the stamp in [`../IMPORTS.md`](../IMPORTS.md) and [`../TIPS.md`](../TIPS.md); the *releases* link of the [documentation index](../README.md); a few lines of the user manual and [`../ARCHITECTURE.md`](../ARCHITECTURE.md)). A search for the old number finds them all. Search all the documents for the old version number and read each hit; the dated records (changelog, decisions, release pages, audits) keep their old numbers on purpose. A change of the interface must leave the written files alone: run `python -m tools.output_hashes --check docs/ui/OUTPUT_HASHES_BASELINE.json`. It maps the current version stamp to `BASE_VERSION` (the version that wrote the baseline) only when both strings have the same length, so a release whose version string changes its length (as 1.9.0 to 1.10.0 did) needs the baseline written again (`--write`) and `BASE_VERSION` set, with the reason in `CHANGELOG.md` and `DECISIONS.md` (D-183). A release candidate carries `rcN` in its version until the owner signs off (D-113).

**Why this matters for the documents:** until you do this, `master` prints the version of the last release. Pages that describe something that is only under `## Unreleased` should say so; remove those notes when the new version ships. The tool version is part of every project's model hash, so the transcripts show `<hash>` (D-186) and the hash needs no renewing at a release; the version number itself is printed in the pages listed above, which is why they are on the list. Other 12-character values in the documents (the SHA-256 prefix of an imported CSV) belong to the file and do not change with the version.

## 2. Run the automatic checks

From `HarnessDesignStudio/`:

```
python -m tools.release_check
```

It runs steps 1 to 11 in order and writes `dist/release-docs/release-report.md`. A quicker run for a change in progress:

```
python -m tools.release_check --quick
```

The quick run does only steps 1 to 3 (versions, lint and types, the verifiers). It skips the rest, writes `release-report-quick.md` and says it is not a release check.

The full run builds the installer and the `.deb`, so it takes a long time and needs the Qt libraries (see [`../INSTALL.md`](../INSTALL.md)). With Docker, use the build container in `packaging/ubuntu/container/`.

Read `release-report.md`. It lists each step with its result and keeps the numbers (tests passed, packages scanned). Those numbers belong in the report, not in other documents.

## 3. The steps only a person can do

1. Run the packaged self-test on a clean Ubuntu 24.04 machine with the network switched off (step 12; waived for 0.1.0, and not done for any release since).
2. Hold usability sessions if the owner wants them (step 13; waived for 0.1.0, and not held for any release since).
3. The owner signs off (step 14). Record the sign-off in [`../../compliance/SIGNOFF.md`](../../compliance/SIGNOFF.md) in the owner's words, and record any waiver in [`../../compliance/DEVIATIONS.md`](../../compliance/DEVIATIONS.md). A waiver accepts that a requirement is not met; it does not meet it.
4. After the pull request is merged and CI is green on the merge commit (step 15): create the annotated tag `vX.Y.Z` on the merge commit and push it. That starts the release workflow, which builds the packages and publishes the release page. Or run the workflow *harness-design-studio tag* (`.github/workflows/harness-tag.yml`, D-227) with the version and the full SHA of the merge commit: it checks the commit, makes the annotated tag, pushes it and starts the release workflow on the tag (first used for 2.0.0rc1, run 43175667119: it worked, and no ruleset refused the tag; used again for 2.0.0, run 43743416529, for 2.0.1, run 43903141934, for 2.1.0, run 43993872749, for 2.1.1, run 44042970611, for 2.2.0, run 44137315323, for 2.3.0, run 44238883189, for 2.3.1, run 44274980246, for 2.4.0, run 44314858198, for 3.0.0, run 44444461651, for 3.0.1, run 44545687219, for 3.1.0, run 44605378969, for 4.0.0, run 44699479126, for 4.0.1, run 44741420907, for 4.1.0, run 44845357892, for 4.2.0, run 44895952490, for 4.3.0, run 45045461615, for 4.4.0, run 45121731874, for 4.4.1, run 45257507524, for 5.0.0, run 45367163869, for 5.1.0, run 45508740437, for 5.1.1, run 46362799481, a tag without a release page, and for 5.1.2, run 46402946826, and for 5.2.0, run 46731788106, and for 5.3.0, run 47703134196). **If you cannot push a tag from where you work** (HTTP 403 on tag pushes: the assistant's working session got it for 1.0.0 and for 1.3.0 to 1.7.0, as the publication records in `compliance/SIGNOFF.md` say), the owner creates the release on the GitHub page instead: GitHub > Releases > Draft a new release > *Choose a tag*: type `vX.Y.Z` and select *Create new tag on publish* > target `master` > Publish. The tag push starts `release.yml`, which fills in the files and notes (the tag is then a plain tag without a message; `../RELEASE.md` step 15 describes it, and [`../../compliance/SIGNOFF.md`](../../compliance/SIGNOFF.md) records how each version was published). When the workflow has finished, open the release page and check that all four packages and `SHA256SUMS` are attached: `harness-design-studio_X.Y.Z_amd64.deb`, `harness-design-studio-X.Y.Z-linux-x86_64.tar.gz`, `harness-design-studio-X.Y.Z-windows-x86_64-setup.exe`, and `harness-design-studio-X.Y.Z-windows-x86_64.zip`; from 2.0.1 also `SHA256SUMS.sigstore.json` and `harness-design-studio-X.Y.Z-release-bundle.tar`, seven files and no other. Compare the checksums with the ones in `compliance/evidence/release_X.Y.Z_SHA256SUMS` (a build on another machine can differ in bytes; the release notes say so).

## 4. After the release

- Copy the checksum list that is on the release page into `compliance/evidence/` as `release_X.Y.Z_SHA256SUMS` (for 1.0.0 to 5.3.0 that is the only evidence file that was kept, none for 5.1.1, which has no release page, rebuilt for 1.8.1, 1.9.0 and 1.10.0 from the digests that GitHub shows and downloaded from the release page for 1.11.0, 1.11.1, 1.12.0, 1.13.0, 1.14.0, 1.15.0, 1.16.0, 1.17.0, the release candidate 1.17.1rc2, 1.17.1, the release candidate 2.0.0rc1, 2.0.0, 2.0.1, 2.1.0, 2.1.1, 2.2.0, 2.3.0, 2.3.1, 2.4.0, 3.0.0, 3.0.1, 3.1.0, 4.0.0, 4.0.1, 4.1.0, 4.2.0, 4.3.0, 4.4.0, 4.4.1, 5.0.0, 5.1.0, 5.1.2, 5.2.0 and 5.3.0, see their sections in `SIGNOFF.md`; the release report `release_X.Y.Z_report.md` and the vulnerability report `release_X.Y.Z_vulnerability_report.txt` exist for 0.1.0 and its candidates, for 1.7.0 the full `release_check` was not run (its section in `SIGNOFF.md` says that the checks were those of the pull requests and of the workflow run), and for 1.8.0 to 5.3.0 the repository does not say whether it was run). From 2.0.1, check the release bundle instead of counting the files of the page: download `harness-design-studio-X.Y.Z-release-bundle.tar` and `SHA256SUMS`, run `sha256sum -c SHA256SUMS --ignore-missing` (it prints `OK` for the bundle), then `python -m tools.release_bundle check harness-design-studio-X.Y.Z-release-bundle.tar --version X.Y.Z` (it prints `complete` and the number of files; it checks every source file against `SOURCES.txt` and that the SBOMs, the inventories, the notices, the audit report and the signatures are there). Add a section *Publication of X.Y.Z* to [`../../compliance/SIGNOFF.md`](../../compliance/SIGNOFF.md) that says who made the tag and when, which run built the packages, the checksums, and what the bundle check printed. It is a record, not a statement of compliance.
- Replace the PDF documents in `docs/pdf/` with the folder `docs/` of the downloaded release bundle (`tar x --strip-components=2 -f harness-design-studio-X.Y.Z-release-bundle.tar harness-design-studio-X.Y.Z-release-bundle/docs`, after `git rm docs/pdf/*.pdf`), and change the version, the tag and the date in `docs/pdf/README.md` (D-275; `tests/test_pdf_folder.py` checks the set; first for 5.2.0).
- Keep the empty `## Unreleased` section at the top of `CHANGELOG.md` for the next changes.
- Update the install page ([`../INSTALL.md`](../INSTALL.md)): the sentence that names the newest published release (tag, commit, workflow run), the table of the four packages and `SHA256SUMS` in *Get the package* and the SHA-256 table below it; and the package name and the line about the latest release in the root [`README.md`](../../../README.md). The pages say "the latest release" and name a number only where they must, and until the release is published they name the one before it.

## If a check fails

Fix the cause and run the check again. Never skip or disable a test to pass a release. [`setup-and-tests.md`](setup-and-tests.md) lists what to do when a test fails, and [`../RELEASE.md`](../RELEASE.md) says what each step proves.

Next: [`tools.md`](tools.md), [`docs-maintenance.md`](docs-maintenance.md).

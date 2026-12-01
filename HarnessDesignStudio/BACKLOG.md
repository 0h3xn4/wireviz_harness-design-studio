# Backlog

The backlog and release procedure is in the root [`CLAUDE.md`](../CLAUDE.md).

## Next release

- **In progress** (an interactive session, for 5.3.0; the owner's instruction of 2026-12-01: *"The users don't want headaches, want to be able to use the tool fast and easy and get quick results. That applies to the tool generally."*). **Fast and easy, from the usability audit of 2026-12-01** (the top ten, by impact and effort):
  1. An InvenTree parts export is imported in one step: rows outside the harness categories (resistors, screws, boards) are skipped with one summary line, not refused as a whole (`import-parts` and the import wizard).
  2. A category path takes its most specific step: `Connectors/Contacts` is a contact and `Connectors/Backshells` a backshell, not a connector; a path the tool cannot place is named.
  3. `export` does not write outputs from plans that are out of date: it says to run `generate`, or generates first, and never ends with 0 on stale plans.
  4. The approval values of a parts list: a refusal names `--approved`, `--pending` and `--rejected` and lists the values found, and the project keeps the meaning that a person gave.
  5. The release gate of a missing gauge names the real cause (a missing interface current), as `explain` does, not the derating values.
  6. A configuration file can be marked reviewed with a command and in the app; no message asks for an "owner decision" that a user cannot make.
  7. `import-interfaces` reads *Max current* and *Voltage*, and the command line can set the current of an interface.
  8. A note *not checked* names the setting it needs and the command or place that sets it.
  9. After a profile fill the checklist counts the keys the profile supplies, and a fill that worked ends with 0.
  10. `new` and `export` say what to do next and where the build workbook is; the first result from an example takes fewer steps.
- **In progress** (an interactive session, for 5.3.0). **The interface control document of a project as a PDF**: the command `icd`, `export --icd` and the box in the Export window (branch `feat/530-pdf-icd`); the number, issue, date and status are options of the command (the owner's answer of 2026-11-30).

## Done

## Needs human

# Backlog

The backlog and release procedure is in the root [`CLAUDE.md`](../CLAUDE.md).

## Next release

- **In progress** **5.4.0, free and simple** (the owner's feedback of 2026-12-07; design `docs/ait/DESIGN_5.4_FREE_AND_SIMPLE.md`, decision D-278). Worked by an interactive session, one pull request per part:
  - 0. The program starts with an empty project, never with the sample (D-277): pull request 417.
  - B. The Workbench: the default screen, the *Full tool* switch, Quick mode merged in, the screen budget.
  - C. Your own device or your own harness, either one first: one window with typed pins, generic connectors of any size.
  - D1. The harness editor: connector blocks with pin rows, drag from pin to pin, every wire field at hand.
  - D2. The Wire tool, the Wires tab with paste, the test harness made for you, splices in the editor.
  - E. Checks on request, the Export window, directions read from names as warnings, `wires --import`.
  - F. *Getting started*, the screenshots, the bench test in 15 actions.
- **In progress** **5.5.0, GSE and EGSE** (the owner's request of 2026-12-07; design `docs/ait/DESIGN_5.5_GSE.md`, decision D-280; after 5.4.0). Worked by an interactive session, one pull request per part:
  - A. The design, D-280, this item.
  - B. Ground marks: `core/ground.py`, *Mark as ground equipment*, *Make test harness*, the GSE look and dashed test harness lines, *Device under test* no longer read as ground support.
  - C. Pass-through and trace: the setting `model.pass_through`, `core/trace.py`, *Passes through to*, *Goes to*, the rule `pass-through-mismatch`, the verifier's own trace.
  - D. Electrical checks on the trace: `net-power-return`, `net-outputs`, `sense-far-end`; the pin table shows role, direction, level and current where filled.
  - E. Ground equipment templates: a shipped device library, *Start from* in *Add device* and *New harness*, `add-device --ground`.
  - F. Flight rules on ground items: the setting `model.ground_rules` and the list `FLIGHT_ONLY`.
  - G. Outputs: `system/test_equipment.csv`, `system/test_setup.svg`, `system/end_to_end.csv`, mass totals, `export --only flight|test`, their verifier.
  - H. A feature example *TVAC test set-up (EXAMPLE)*, the `flatsat` ground devices marked, a manual page.
  - I. Release of 5.5.0 (a minor release, no format change).

## Done

- **5.3.0, fast and easy** (the owner's instruction of 2026-12-01; decision D-276), in version 5.3.0:
  1. and 2. A parts export from InvenTree or another parts program imports at once; a category path takes its most specific step: pull request 403, `ebc4ec2`.
  3. `export` warns about out-of-date plans; `export --generate`: pull request 405, `d305861`.
  4. The approval values of a parts list get one line that names the options: pull request 404, `6180528`.
  5. The release gate names the real cause of a missing gauge: pull request 406, `bfe9637`.
  6. `config --reviewed`; no message asks for an owner decision: pull request 407, `d2f94db`.
  7. `import-interfaces` reads the current and the voltage: pull request 408, `6936a05`.
  8. `drc` names the command for each check that did not run: pull request 409, `a654134`.
  9. A profile fill ends with 0 and the checklist counts what it set: pull request 410, `28db554`.
  10. `new` and `export` say where the result is: pull request 411, `e10acc8`.
- **The interface control document of a project as a PDF** (`icd`, `export --icd`, the box in the Export window; the owner's answer of 2026-11-30), in version 5.3.0: pull request 412, `aaca70d`.

## Needs human

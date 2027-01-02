# Validation

This page says what the results of Harness Design Studio (HDS) were compared with, on how many
cases, and what came out. It is meant for the engineers who use HDS and for the people who review
their work.

**What this page is not.** Nothing here is a certification, a qualification or an endorsement. No
standards body, agency or tool maker named on this page has reviewed or approved HDS. "Agrees"
means that HDS gave the same answer as the named reference on the cases listed here, nothing
more. HDS checks a harness *design*: it does not replace the review of a qualified engineer, the
project's own requirements, or the inspection and test of the real harness. See
[DISCLAIMER](../DISCLAIMER.md).

## Summary

- **Calculations.** Every calculation of HDS that we could compare gave the same result as an
  established tool on every case: voltage drop (140 of 140 cases, ngspice), current balance in a
  net (65 of 65, ngspice), wire and contact derating (386 of 386, LibreOffice Calc), mass budget
  (60 of 60, LibreOffice Calc), short circuits and open ends in nets (500 of 500 generated
  harnesses, ngspice and NetworkX), the continuity and isolation rows of the test plan (300 of
  300, ngspice).
- **Values taken from standards.** The derating values and tables of the ECSS profile equal
  ECSS-Q-ST-30-11C Rev.2. Every requirement ID HDS cites exists, in the revision stated below.
  One value of the MIL-DTL-83513 profile (3 A per contact) is credited to the MIL specification,
  which does not give it. Since 6.46.0 HDS names the maker catalogue it comes from.
- **Rules.** The pin direction rules agree with the electrical rules check of KiCad 7.0.11 on all
  96 combinations that both define. Power/return spacing agrees with the MIL-DTL-24308K contact
  layout on 1181 of 1181 pin pairs. Connector faces agree with MIL-DTL-24308K and MIL-DTL-83513
  for every listed connector except the high-density D-sub faces, which were drawn mirrored
  from version 6.31.0 to 6.45.0 (fixed in 6.46.0).
- **Offline.** No HDS command and no Workbench session opened a network connection, with or
  without a network (checked with strace in a Linux network namespace).
- **Drawings and documents.** WireViz inside HDS is unchanged upstream WireViz 0.4.1 (all 14
  files identical to PyPI). The bills of materials equal what upstream WireViz makes, byte for
  byte, on 45 example harnesses. The plan, CSV, JSON, provenance, diff and KiCad import outputs
  agree with LibreOffice, Python's csv reader, jq, jsonschema, sha256sum, git and kicad-cli on
  every case. From 6.47.0 on, the fonts of the PDF files are embedded (checked on the published
  6.47.0 files).
- **Found and fixed:** 40 issues (2 high, 11 medium, 27 low), listed below. None of them gave a
  wrong calculation result. The two high ones were mirrored high-density D-sub faces and a block
  diagram edit that stopped all later saves of the diagram. 38 are fixed in 6.46.0 and were
  checked again on the published 6.46.0 files; the PDF fonts are fixed in 6.47.0 and were checked
  again on its published files; one is a
  problem of the upstream WireViz HTML page.
- **No established counterpart.** Some checks are conventions of HDS itself (signal name
  matching, data completeness rules, exit codes). For those, the reference is a truth table
  written from the HDS documentation before the run. This shows that HDS does what its manual
  says, not that an outside tool agrees.
- **Not verified.** ESCC 3901 (cited by the part approval rules) could not be read: its official
  site (escies.org) was down on every try (1 and 2 January 2027). The 3 A contact rating of the
  MIL-DTL-83513 profile is a maker value that this validation could not read. The import of KiCad
  5 netlists was not checked. All three are stated as not verified below.

## How to read the results

Each check has one of these evidence classes:

| Class | Meaning |
| --- | --- |
| Agrees with a tool | HDS and an established, independent tool (named, with its version) were given the same inputs. Their answers were compared case by case against a pass criterion written before the run. |
| Agrees with a standard | HDS values or drawings were compared with the text or the tables of a standard (named, with its edition). |
| Cross-check | A second method that is not a recognised reference (for example a units library), used next to the main one. |
| No established counterpart | No established tool does the same thing. The reference is a truth table written from the HDS manual before the run. |
| Not verified | The reference could not be reached or read. Nothing was guessed. |

The reference is never HDS's own code, tests or stored results. The inputs were generated
harnesses and the shipped examples. No customer data was used.

## Results by area

Version checked: HDS 6.45.0 (tag v6.45.0), 1 January 2027. Every row that failed was run again on
the published files of 6.46.0 (tag v6.46.0), 2 January 2027, and the PDF font rows on those of
6.47.0 (tag v6.47.0). *Fixed in* names the version that
holds the fix; "-" means nothing had to be fixed.

### Calculations and electrical rules

| What HDS does | Compared with | Cases | Result | Fixed in |
| --- | --- | --- | --- | --- |
| Voltage drop over a wire (`voltage-drop`), all length units, the exact limit, wrong inputs | ngspice 42 (operating point) and the definitions of the units | 140 + 8 wrong inputs | Agrees on all | - |
| Current balance in a net (`current-unbalanced`) | ngspice 42 (Kirchhoff's current law) | 65 | Agrees on all | - |
| Wire current with bundle factor K, contact current, connector and wire voltage, temperature margin (`current-over-wire`, `bundle-current`, `current-over-contact`, `connector-voltage`, `wire-voltage`, `temperature-margin`) | LibreOffice Calc 24.2 formulas with the values of ECSS-Q-ST-30-11C Rev.2 | 386 | Agrees on all | - |
| Rule status of `voltage-drop` and `bundle-current` | The runs above | 140 + 386 | 6.45.0 showed "not checked" also when every wire passed (VAL1-04). 6.46.0 shows pass or fail, with the standing notes apart | 6.46.0 |
| One overloaded wire | The runs above | 56 | 6.45.0 gave two errors for it (VAL1-14); 6.46.0 gives one | 6.46.0 |
| Short circuits between power and return, open wire ends, shared pins (nets) | ngspice 42 and NetworkX 3.7 (both agree with each other) | 500 generated harnesses | Agrees on all | - |
| Continuity and isolation rows of the test sheet of the harness plan | ngspice 42 | 300 plans | Agrees on all | - |
| Pin directions (`wire-direction`, `link-direction`) | KiCad 7.0.11 electrical rules check (its pin conflict table and its "input not driven" check) | 96 stated combinations | Agrees on all. By design, HDS does not judge a pin without a direction (KiCad warns) and does not treat return nets and parallel contacts as a conflict. | - |
| Power and return contacts next to each other (`power-return-adjacent`) | MIL-DTL-24308K w/Amd 1 contact layouts (DE-9, DA-15, DB-25, DC-37) | 1181 pin pairs | Agrees on all | - |
| Level texts (`level-conflict`) | Documented table; Pint 0.26 as cross-check | 25 | Agrees on all | - |
| Mass budget | LibreOffice Calc 24.2 | 60 + 40 | Agrees on all. 6.45.0 left lengths in in, ft and km "to fill in" (VAL1-11); 6.46.0 takes them (40 of 40) | 6.46.0 |
| Print text size of the PDF (`pdf-text-size`) on A4, A3 and A0 | Upstream WireViz SVG font sizes and the image size on the page read with pdfplumber 0.11 | 42 | Agrees on all | - |

### Values and references taken from standards

| What HDS ships | Compared with | Result | Fixed in |
| --- | --- | --- | --- |
| ECSS profile: 11 derating values, Table 6-41 (bundle factor K), Table 6-42 (factor L) | ECSS-Q-ST-30-11C Rev.2 (23 June 2021) | Equal. Between two counts of Table 6-41, HDS takes the next larger count (the standard doesn't say; this is the more cautious reading). | - |
| Requirement IDs cited by the rules | ECSS-Q-ST-30-11C Rev.2; ECSS-E-ST-20-07C Rev.2 (3 January 2022) | All exist with a matching subject. 6.45.0 had four citations to correct (revisions not named, one clause number, one clause range, one loose fit; VAL1-07 to VAL1-10); 6.46.0 names the editions and the right clauses ([ECSS rules](ECSS_RULES.md)) | 6.46.0 |
| NASA workmanship profile (chapter and paragraph numbers; splice and shield rules) | NASA-STD-8739.4A with Change 4 (2022-04-13) | All references correct. 6.45.0 named Change 2 (Changes 3 and 4 are editorial; VAL1-07); 6.46.0 names Change 4 | 6.46.0 |
| MIL-DTL-83513 profile: 3 A per contact | MIL-DTL-83513H w/Amd 2, /1J w/Amd 3, /3K w/Amd 1 | The specifications give no contact current rating (VAL1-01). 6.46.0 names the maker catalogue as the source. The value itself is **not verified** here: the catalogue could not be read | 6.46.0 (source) |
| Pigtail colour code "MIL-STD-681", pins 1 to 100 | MIL-STD-681F w/Change 1, Table I (still valid by Notice 2, 04 June 2026) | Equal to Table I in order (100 of 100) | - |
| Pigtail colour code "MIL-DTL-83513/3", pins 1 to 100 | MIL-DTL-83513/3K w/Amd 1, note 5 (cavity number minus 1, repeating every 10 pins) | 6.45.0 had only the Table I code, which differs from these parts from pin 11 on (VAL1-05). 6.46.0 adds this code: 100 of 100, and the rule `pigtail-colour` with it 6 of 6 | 6.46.0 |
| Part approval rules citing ESCC 3901 clause 4.4 | ESCC 3901 | **Not verified**: escies.org was down | - |

### Data, naming and report rules

| What HDS does | Compared with | Cases | Result | Fixed in |
| --- | --- | --- | --- | --- |
| Words that YAML reads as something else (`yaml-reads-as`) | PyYAML 6.0 (YAML 1.1, as WireViz reads it) and upstream WireViz 0.4.1 | 540 | Agrees for labels, pins, part texts and the sidecar. 6.45.0 refused a connector or cable named `12`, `ON` or `1:20` with a raw error (VAL1-03). 6.46.0 names it and says to write the name in quotes (upstream WireViz stops on such a name) | 6.46.0 |
| Texts that Graphviz cannot draw (`text-not-drawable`) | Upstream WireViz 0.4.1 with Graphviz 2.43 | 340 | 6.45.0 missed a link in a pin label or a wire label (VAL1-02); 6.46.0 agrees on 340 of 340 | 6.46.0 |
| Gauge forms and missing gauge units | Upstream WireViz 0.4.1 bill of materials | 11 forms + 24 | Agrees on all | - |
| Signal name matching (`wire-signal-mismatch`, `link-signal-mismatch`, `pair-untwisted`, `link-unpaired`) | No established counterpart: truth table from the manual | 53 | Agrees. 6.45.0 differed on `CLKP` vs `CLK+` (VAL1-06) | 6.46.0 |
| 22 data rules: joints, splices, lengths, look-alike connectors, segregation, mating cycles, terminations, depths, shields, wire and pigtail colours, mates, levels and the rules that are always "not checked" | No established counterpart: truth table from the manual (one correct, one wrong and one missing-value case each) | 82 | Agrees on all. No rule reports "pass" when its data is missing. | - |
| Exit codes and waivers of `drc` | No established counterpart: the documented contract | 16 | Agrees. 6.46.0 says plainly when a waiver names no rule (VAL1-12) | 6.46.0 |
| Offline (no network use) | strace 6.8 and a Linux network namespace (util-linux `unshare`) | 18 commands + the Workbench, with and without network | No network socket at all; same exit codes and same outputs | - |

### Block diagrams, connector faces, proposals and the Workbench

| What HDS does | Compared with | Cases | Result | Fixed in |
| --- | --- | --- | --- | --- |
| Lines of the block diagram (right-angle) | Shapely 2.2 geometry on the exported SVG | 8 diagrams | 6.45.0 ran some lines hidden behind blocks on 150 and 400 links, with no notice (VAL3-01 to VAL3-03). 6.46.0: no line behind a block on 16, 150 and 400 links; blocks that touch get a warning | 6.46.0 |
| Connector pin faces (Inspector, connection overview and its PDF) | MIL-DTL-24308K w/Amd 1; MIL-DTL-83513/1J and /2H | DE-9 to DD-78, MDM-9 to MDM-100 | Agrees for every listed connector (72 of 72 in 6.46.0). 6.31.0 to 6.45.0 drew the high-density D-sub faces (DE-15, DA-26, DB-44, DC-62) mirrored (VAL3-04, high) | 6.46.0 |
| Harness proposals ("Propose harnesses") | Google OR-Tools CP-SAT 9.15 (exact optimiser) | 47 instances | Same optimum on all 47. 6.46.0 also gives how far each goal is broken (`breach`, VAL3-09) and leaves a harness unticked when a redundant pair must share it (VAL3-10) | 6.46.0 |
| Workbench edits vs the same command-line edits | No established counterpart; the drawings and BOM compared with upstream WireViz | 5 actions | Same results; Rename signal writes the file in another form, with an identical drawing and BOM (VAL3-12, explained in Getting started) | 6.46.0 (text) |
| Harness edits with Undo and Redo | Upstream WireViz BOM and .gv | 12 edits | Redo and the drawings agree on all; after Undo and Save the file keeps the same harness but in another form (VAL3-12) | 6.46.0 (text) |
| Block diagram edits (add, link, subsystem, align, copy, fold) | The two published schemas and a NetworkX graph | 12 edits + 9 wrong inputs | Agrees. In 6.45.0, aligning two linked blocks onto one place stopped every later save of the diagram (VAL3-13, high); 6.46.0 saves it and the edits after it | 6.46.0 |
| Check window vs `drc --release`, Check against ICD vs `verify`, Config window vs `config --set` | The command-line results | 24 + 5 + 28 | Agrees. For template parts, 6.46.0 gives the Workbench name beside the WireViz name (VAL3-14) | 6.46.0 |
| Connection overview view and the harness preview | pdftotext of the overview PDF; the upstream WireViz SVG drawn by the same renderer | 10 + 11 | Agrees | - |
| Workbench settings file | Python configparser (strict) | 8 round trips + a damaged file | Round trips agree. 6.46.0 names a damaged file in the status bar (VAL3-15) | 6.46.0 |
| Types, standards and library commands | The published schemas; upstream WireViz render | 21 commands | All files valid, all harnesses render | - |
| Drawings with two Graphviz versions | Graphviz 2.43 (Ubuntu) and 16.1.2 (built from the release's source archive) | 45 harnesses | Identical BOM, .gv and texts | - |
| Screen reader use | Orca 46.1 (Linux) and NVDA 2026.1 (Windows) | the changed windows | Earlier findings closed. In 6.45.0 one button was announced with the wrong name (VAL3-11); in 6.46.0 its accessible name is its text (read through Qt's accessibility interface), and on the published 6.47.0 Orca says "Create diagram push button" | 6.46.0 |

### Packages and licences

| What was checked | Compared with | Result | Fixed in |
| --- | --- | --- | --- |
| Wheel and sdist | twine 7 (`check --strict`), check-wheel-contents 0.6, pip check, a rebuild from the sdist | Pass; the rebuilt wheel is identical | - |
| .deb package | lintian 2.117, desktop-file-validate | 6.45.0 had avoidable lintian errors (VAL3-05). 6.46.0: no lintian error or warning of the package itself | 6.46.0 |
| Software bills of materials and licence records | CycloneDX 1.5 schema, SPDX licence list, REUSE (`reuse lint` 6.3) | SBOMs valid and complete. 6.45.0 had 46 Linux licence fields that were not SPDX or empty, no bootloader licence text, and was not REUSE compliant (VAL3-06 to VAL3-08). 6.46.0: every licence field filled (valid SPDX expressions or `LicenseRef-`), the text in the packages, `reuse lint` compliant | 6.46.0 |
| Same program in every package | File-by-file comparison of .zip, .tar.gz and .deb | Same files | - |
| Windows setup (.exe) content | A silent install on a Windows runner, files compared by SHA-256 | The same 379 program files as the .zip, plus the uninstaller | - |

### WireViz drawings and documents

| What HDS does | Compared with | Cases | Result | Fixed in |
| --- | --- | --- | --- | --- |
| The WireViz inside HDS is unchanged | WireViz 0.4.1 sdist and wheel from PyPI (published sha256) | repository, wheel, .deb, .zip | All 14 upstream files identical | - |
| Every .yml that HDS ships or writes is pure WireViz | Upstream WireViz 0.4.1 in a clean venv with Graphviz; PyYAML and ruamel.yaml as readers | 132 files; 105 edit steps | In 6.45.0, `rename-signal` and `wires --import` could write `&` in a way WireViz cannot draw (VAL2-01). 6.46.0 refuses it there too and leaves the file unchanged | 6.46.0 |
| Drawing, BOM and HTML equal what WireViz makes | Upstream WireViz 0.4.1 on the same file with the same Graphviz | 45 harnesses | BOM byte-equal on all. The drawings differ only by the revision line HDS adds. 6.45.0 moved a user's own graph label (VAL2-05); 6.46.0 keeps it | 6.46.0 |
| Tool format with templates (`import-tool`) | `wireviz --prepend` | 2 + wrong inputs | Equal | - |
| SVG, PNG and HTML files are valid | xmllint with the SVG 1.1 DTD, rsvg-convert, pngcheck, W3C Nu checker, html5lib | 301 files | 270 of 301; all 31 errors are one error of the upstream din-6771 HTML page (VAL2-07). It needs a change in upstream WireViz | upstream |
| Harness PDF for print | qpdf, Poppler, MuPDF | 100 PDFs, A0 to A4 | Valid, paper sizes and BOM rows right. 6.45.0 cut words and numbers in the BOM beside a tall drawing (VAL2-03, fixed in 6.46.0). Up to 6.46.0 the fonts were not embedded, so some characters could print as `?` (VAL2-04). 6.47.0: fonts embedded in 63 of 63 PDFs (A4, A3, A0), and `Ü ↔ ß` and `Ω µ` print | 6.46.0; fonts 6.47.0 |
| Print text limit (`pdf_min_text_mm`) and the printed "smallest text" figure | MuPDF (image placement), Poppler, SVG font sizes | 84 PDFs + one harness of 1480 wires | Kept on all 84. In 6.45.0 a drawing over 32767 px was shrunk by Graphviz to 59.5 % while the PDF said 100 % (VAL2-02), and the figure showed the title frame's text (VAL2-11). 6.46.0: limit kept on 90 of 90 with the big harness, printed figure = measured size on 90 of 90 | 6.46.0 |
| Connection overview PDF | As above; groups recounted from the upstream parse | 23 PDFs | All counts and ends agree. Fonts not embedded up to 6.46.0 (VAL2-04); 6.47.0: embedded in 18 of 18 | 6.47.0 (fonts) |
| Harness plan (.ods) | ODF validator 0.13, LibreOffice 24.2 | 23 | Agrees on all | - |
| Reading a plan a person filled in (`verify`, retest) | LibreOffice Calc fills in and saves the plan | 4 | Agrees. 6.46.0 says that an .xlsx is an Excel workbook and how to save it as .ods (VAL2-08) | 6.46.0 |
| Reading tables (wire import, parts import) | Tables saved by LibreOffice (.ods, .xlsx, .csv) | 6 + parts | Agrees. 6.46.0 gives the row of the sheet, empty rows counted (VAL2-09) | 6.46.0 |
| CSV outputs (labels, connections, parts, interfaces, trace matrix) and label formats | Python csv (RFC 4180), LibreOffice, gLabels 3.4 merge, upstream parse | 168 + 536 labels + 4 formats | Agrees on all | - |
| JSON outputs and schemas | jq 1.7, jsonschema 4.26 (Draft 2020-12) | 240 | Agrees on all | - |
| Provenance hashes and `export --check` | GNU sha256sum | 151 | Agrees on all | - |
| `diff`, `diff --rev`, project diff | git and DeepDiff 9.3 on both revisions | 41 | Agrees on all | - |
| Device import from a KiCad netlist | kicad-cli 7.0.11 on the KiCad demo projects | 42 | Agrees. 6.46.0 leaves parts with no pin unticked (VAL2-10). KiCad 5 netlists **not verified** | 6.46.0 |
| Block diagram files (SVG, PNG, PDF, lists) and project report counts | As above; counts from the upstream parse | 99 + 27 | Agrees on all | - |

## What failed, and where it is fixed

| ID | Severity | What | Fixed in |
| --- | --- | --- | --- |
| VAL3-04 | high | High-density D-sub pin faces mirrored (6.31.0 to 6.45.0) | 6.46.0 |
| VAL3-13 | high | Aligning two linked blocks onto one place stopped every later diagram save | 6.46.0 |
| VAL1-01 | medium | MIL-DTL-83513 profile credited 3 A per contact to the specification | 6.46.0 (source named; value not verified) |
| VAL1-02 | medium | `text-not-drawable` missed links in pin and wire labels | 6.46.0 |
| VAL1-03 | medium | Connector or cable names read as numbers gave a raw error | 6.46.0 |
| VAL1-04 | medium | `voltage-drop` and `bundle-current` always showed "not checked" | 6.46.0 |
| VAL1-05 | medium | Pigtail colours of MIL-DTL-83513/3 parts from pin 11 | 6.46.0 |
| VAL3-01 | medium | Block diagram lines hidden behind blocks on large diagrams | 6.46.0 |
| VAL3-06 | medium | Linux SBOM licence fields | 6.46.0 |
| VAL3-11 | medium | Empty System tab button read with the wrong name | 6.46.0 |
| VAL2-01 | medium | `rename-signal` and `wires --import` could write text WireViz cannot draw | 6.46.0 |
| VAL2-02 | medium | Very large drawings printed smaller than stated, with no warning | 6.46.0 |
| VAL2-03 | medium | PDF BOM beside a tall drawing cut words and numbers | 6.46.0 |
| VAL2-04 | low | Fonts not embedded in the PDF files | 6.47.0 |
| VAL2-07 | low | One HTML error of the upstream din-6771 page | upstream WireViz |
| VAL1-06 to VAL1-14, VAL2-05, VAL2-06, VAL2-08 to VAL2-11, VAL3-02, -03, -05, -07 to -10, -12, -14, -15 | low | Wording, references, report clarity, package records | 6.46.0 |

One small rest of VAL2-01 is open: the internal document layer of the Workbench can still keep a
connector note with `&`. No command and no Workbench action was found that writes such a note.

The full findings, with the file and line, how each was confirmed and the fix, are in the
validation records (see "Repeat it yourself").

## Limits of this validation

- It checks what HDS computes and writes, from the design data you give it. It cannot check that
  your data (currents, ratings, part numbers, lengths) is right.
- The standards were read in the editions named here. A new edition may change a value: check
  the edition your project applies.
- The Windows setup was installed once on a Windows runner and its files compared. Running the
  program on Windows was checked by other tests of the project, not in this validation.
- ESCC 3901, the 3 A maker value of the MIL-DTL-83513 profile and KiCad 5 netlists are not
  verified.
- The .deb was checked with lintian in a container that stores some links as files; 6 messages
  about those links are of the container, not of the package.

## Tools and standards used

HDS is not affiliated with any of them. Each is named with the version used and its licence.

| Tool | Version | Licence | Used for |
| --- | --- | --- | --- |
| ngspice | 42 (Ubuntu 24.04) | BSD-3-Clause (parts CC-BY-SA-4.0, public domain) | circuit simulation reference |
| LibreOffice Calc | 24.2.7.2 | MPL-2.0 | spreadsheet formula reference |
| KiCad | 7.0.11 (electrical rules check tables from its source) | GPL-3.0-or-later | pin direction reference |
| NetworkX | 3.7 | BSD-3-Clause | graph reference for nets |
| WireViz (upstream, PyPI) | 0.4.1 | GPL-3.0 | drawing and BOM reference |
| Graphviz | 2.43.0 (Ubuntu package 2.42.2), 16.1.2 | EPL-1.0 | drawing |
| PyYAML | 6.0 | MIT | YAML 1.1 reference |
| Pint | 0.26 | BSD-3-Clause | units cross-check |
| pdfplumber | 0.11 | MIT | PDF measurement |
| strace | 6.8 | LGPL-2.1-or-later | network use |
| util-linux (`unshare`) | 2.39 | GPL-2.0-or-later | network namespace |
| Shapely | 2.2.0 | BSD-3-Clause | diagram geometry |
| Google OR-Tools (CP-SAT) | 9.15 | Apache-2.0 | proposal optimum |
| Orca | 46.1 | LGPL-2.1-or-later | screen reader |
| Qt accessibility interface (PySide6) | as shipped | LGPL-3.0-only | accessible names (6.46.0 re-run) |
| twine; check-wheel-contents | 7.0.0; 0.6.3 | Apache-2.0; MIT | package checks |
| lintian; desktop-file-utils | 2.117; Ubuntu 24.04 | GPL-2.0-or-later | .deb checks |
| CycloneDX Python library; REUSE tool | 11.14; 6.3 | Apache-2.0; GPL-3.0-or-later | SBOM and licence checks |
| qpdf; Poppler; MuPDF | 11.9; 24.02; Ubuntu 24.04 | Apache-2.0; GPL-2.0 or GPL-3.0; AGPL-3.0-or-later | PDF checks |
| xmllint (libxml2); rsvg-convert (librsvg); pngcheck | 2.9.14; Ubuntu 24.04 | MIT; LGPL-2.1-or-later; permissive (own licence) | SVG and PNG checks |
| W3C Nu HTML checker (vnu.jar); html5lib | 20.6.30; Ubuntu/PyPI | MIT; MIT | HTML checks |
| ODF Toolkit validator | 0.13.0 | Apache-2.0 | .ods check |
| ruamel.yaml; jq; jsonschema; DeepDiff | PyPI; 1.7.1; 4.26; 9.3 | MIT; MIT; MIT; MIT | YAML, JSON and diff checks |
| gLabels | 3.4.1 | GPL-3.0-or-later | label list merge |
| GNU coreutils (sha256sum); git | 9.4; 2.43 | GPL-3.0-or-later; GPL-2.0 | hashes, revisions |
| NVDA | 2026.1 | GPL-2.0-or-later | screen reader (Windows) |

| Standard | Edition | Publisher |
| --- | --- | --- |
| ECSS-Q-ST-30-11C, Derating – EEE components | Rev.2, 23 June 2021 | ECSS (ESA) |
| ECSS-E-ST-20-07C, Electromagnetic compatibility | Rev.2, 3 January 2022 | ECSS (ESA) |
| NASA-STD-8739.4A, Crimping, interconnecting cables, harnesses and wiring | with Change 4, 13 April 2022 | NASA |
| MIL-DTL-24308K | with Amendment 1, 5 December 2022 | US DoD (DLA), distribution A |
| MIL-DTL-83513H; /1J; /2H; /3K | w/Amd 2 (13 Sep 2023); w/Amd 3 (25 Jun 2026); w/Amd 4 (17 Dec 2025); w/Amd 1 (27 Jul 2026) | US DoD (DLA), distribution A |
| MIL-STD-681F | with Change 1, 22 May 2014; Notice 2, 4 June 2026 | US DoD (DLA), distribution A |
| ESCC 3901 | not read (escies.org down, 1 and 2 January 2027) | ESA (ESCC) |

The ECSS standards are cited, not copied: get them from ecss.nl. HDS ships values and
requirement IDs from them, with their source named.

## Repeat it yourself

The quick checks run on every pull request and every Monday, in the workflow `validation` of the
repository. A later version that no longer agrees with a reference fails that check. You can run
them yourself from a copy of the repository:

```
sudo apt-get install graphviz ngspice
python -m venv upstream && upstream/bin/pip install "wireviz==0.4.1"
python tools/validation/quick.py all results --wireviz upstream/bin/wireviz
```

| Check | Reference | Cases |
| --- | --- | --- |
| `voltage-drop` | ngspice operating point, exact unit factors (NIST SP 811) | 60 in CI, every length unit, limits below, at and above the drop |
| `pigtail` | MIL-STD-681F Table I; MIL-DTL-83513/3K note 5 (the reference data is in `tools/validation/reference/`) | 200 pins and 8 rule cases |
| `upstream-bom` | Upstream WireViz 0.4.1 from PyPI, in a venv of its own | every shipped example harness |

Keep the upstream WireViz in its own venv: installed next to HDS it replaces the WireViz inside
HDS. Each check writes a `results.csv` with one row per case. The other checks of this page
(LibreOffice, KiCad, Shapely, OR-Tools, the PDF, package and screen reader checks) were run by
hand for 6.45.0 and 6.46.0; their scripts, inputs and raw results are kept by the project.

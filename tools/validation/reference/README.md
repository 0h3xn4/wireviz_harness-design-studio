<!--
SPDX-FileCopyrightText: 2027 0h3xn4
SPDX-License-Identifier: GPL-3.0-only
-->

# Reference data of the quick validation checks

These files hold the values of the standards that `tools/validation/quick.py` compares with. They
are facts taken from the standards, not the standards themselves. Get the standards from their
publishers to check them.

| File | Taken from | How |
| --- | --- | --- |
| `mil-std-681f-table-1.csv` | MIL-STD-681F with Change 1 (22 May 2014), Table I "Preferred color sequence for single wires"; still valid by Notice 2 (4 June 2026). US DoD, distribution A, from quicksearch.dla.mil (PDF sha256 starts `8fb88cf1ea35bfb5`). | The 139 rows of Table I in their order: position, identification number, colour words. Read with `pdftotext -layout`; each row was checked: its colour digits make its identification number. |
| `mil-dtl-83513-3k-note-5.csv` | MIL-DTL-83513/3K with Amendment 1 (27 July 2026), note 5: the lead colour of a pin is MIL-STD-681 system I with "the individual contact cavity number minus 1 for contact positions 1 through 10 only, 11 through 20, etc." | The rule of note 5 written out for pins 1 to 100. The script also checks the examples that the note gives (pin 21, 77 and 100). |

No file here comes from Harness Design Studio's own code, tests or results.

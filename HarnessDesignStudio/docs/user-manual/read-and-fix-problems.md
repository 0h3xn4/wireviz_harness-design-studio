# Read and fix problems

This page is for each user who checks a design. It tells you how to read the findings of the tool (errors, warnings and notes), how to fix them or waive them with a reason, and how to run the same check on the command line.

**Examples** (practice projects): `harness-design-studio new practice --template overrides-and-deviations` makes a finished example of a waived warning (`connector-lookalike.PCDU1-J01`) and two errors accepted as deviations; `drc` says `Waived: 1. Deviations: 2.` and exits with 0. `--template full-connectors` has keyed connectors, so no `connector-lookalike`, and no spare pin: after `settings practice --set derating.spare_pin_fraction=0.1` and `generate practice`, `spare-pins-low` names each of its six device connectors.

## Contents

- [Before you start](#before-you-start)
- [1. The three kinds of finding](#1-the-three-kinds-of-finding)
- [2. In the app](#2-in-the-app)
- [2a. The Checks tab](#2a-the-checks-tab)
- [2b. The findings of one harness](#2b-the-findings-of-one-harness)
- [Turn the problem notices off](#turn-the-problem-notices-off)
- [3. On the command line](#3-on-the-command-line)
- [4. Fix one, waive one](#4-fix-one-waive-one)
- [What the notes mean](#what-the-notes-mean)
- [Good to know](#good-to-know)
- [Common mistakes](#common-mistakes)

## Before you start

- The examples use `wheel-link` from `harness-design-studio new wheel-link --template first-steps`, generated with `harness-design-studio generate wheel-link` ([generate harnesses](generate-harnesses.md)).
- The tool checks the design at two speeds:
  - **Quick checks** run on each edit: a link with no connector, a device with no link, connectors that the tool chose and nobody confirmed, a link between the nominal and the redundant chain.
  - The **design rules** (46, listed in [`RULES.md`](../RULES.md)) run in the background after you stop editing.

## 1. The three kinds of finding

| Kind | In the app it starts with | What you do |
| --- | --- | --- |
| **Error** | ✕ Error: | Fix it. You cannot waive an error. |
| **Warning** | ⚠ Warning: | Fix it, or **waive** it with a written reason of 10 characters or more. A waived warning stays in the report with its reason. |
| **Note** | ⓘ Info: | Information, for example "not checked because a value is still a placeholder". |

## 2. In the app

GUI, not run: this section comes from the texts and code of the program.

1. Open the **Problems** tab (in the right panel). As a Systems engineer, press **Show panels** in the top bar first, or press **Show the problems** on the Next step page (it opens the **Checks** area).
2. Read the cards. Each card tells what is wrong and why it is important. It has some of these buttons:
   - **Show** goes to the device, link or harness of the finding.
   - A fix button, named after the fix, for example **Choose connectors automatically**, **Confirm connectors** or **Connect to a redundant copy of OBC1**.
   - **Waive…** (warnings only).
3. Click a card or a to-do line to go to the item.
4. In the **Inspector** of a link, press **Confirm auto-filled connectors** after you looked at the connectors that the tool chose.

- The tab title shows the open errors and warnings, for example "Problems (10)".
- While the design rules run, the status line shows "Design rules: checking…", then for example "Design rules: 46 rules, 20 passed, 2 failed, 12 not checked." A rule that could not run because a value is missing is *not checked*, never passed.
- Three or more errors or notes of the same rule on the same item show as one card with a list. Each warning has its own card, because you waive each one.
- The **To do** list at the top of the Problems tab tells what is left to do, for example "2 auto-filled connector assignments to review".

**The Problems panel.** Press **Problems (n)** in the status bar, or Ctrl+Shift+M (**View > Problems panel**). It lists each open problem at the bottom of the window.

- It has the columns Severity, Rule, Object and Message, and the filters **All**, **Error**, **Warning** and **Connections**. **Design > Check my connections** opens it with **Connections** on.
- Click a row to go to the item: a device, a link, a harness, a parts file or a value file.
- **Details and fixes** (right-click a row, or Shift+Enter) shows the problem as a card in the Inspector.
- When the problem notices are off, the status bar has no **Problems (n)** button. Use Ctrl+Shift+M ([below](#turn-the-problem-notices-off)).

**The numbers are different.**

| Where | What it counts |
| --- | --- |
| the Problems panel: *Problems (24)*, or *Problems (14 of 24)* with a filter | each finding |
| the title of the **Problems** tab of the Inspector | errors and warnings only (its tooltip tells you) |
| the Next step page | failed checks (rules). One check can have several findings. |

On the Next step page an error holds the page on *Fix what is marked*. A warning does not ([choose your role](choose-your-role.md#the-next-step-page)).

**Connections.** Four design rules read the connections between connectors ([connect two connectors](connect-two-connectors.md)). A project with no connections gets none of them.

| Rule | Kind | What it finds |
| --- | --- | --- |
| `link-unpaired` | warning | a pin with a signal that no pair uses. If the pin is not used, set its role to Spare. |
| `link-direction` | error | two outputs, or two inputs, on one pair |
| `link-signal-mismatch` | warning | the two names of a pair are different |
| `link-power-return` | warning | a power pair and no return pair. Pair the return pin, or set its role to Return. |

A connection whose connector or pin is gone, a pin in two pairs, and two connectors on one device are errors of the quick checks. **Show** goes to the connection on the diagram.

## 2a. The Checks tab

The **Checks** tab (Ctrl+4) has one row for each design rule: its ID, name, severity, a **Result** chip, and the number of open or waived findings.

- The result is **Pass**, **Fail**, **Not checked** or **Pending**. **Pass (placeholder values)** means that the rule passed on values that nobody reviewed. The counts above the table are buttons that filter the table.
- Select a rule to read what it found, what it needs and the requirements it serves. **Enter** or a double-click on an item shows it on the diagram.
- The column *Waiver* shows the reason of a waived finding. It shows "Waiver no longer fits" when the finding changed after the waiver ([common mistakes](#common-mistakes)).
- **Explain** (next to **Show**) opens how the limit of the selected finding was calculated: the equation, the inputs with units and sources, the steps, the actual value, the limit and the margin. A rule with no number says *this rule is a yes/no check: it compares ...*. It is the same text as `harness-design-studio explain`. The last line, *Model page: docs/models/….md*, names the model page ([rule limits](../models/rule-limits.md), [wire sizing](../models/wire-sizing.md), [contact current](../models/contact-current.md)).
- A rule that is *not checked* names the value it needs, and has **Supply value…**. This opens **Engineering values** ([fill in the engineering values](fill-in-engineering-values.md)). **Apply** sets the values in one undo step, and the checks run again.
- **Check** in the top bar (F5) runs the rules now. When the design changes, the tab shows *Out of date* until the rules run again (**Check again**).

The **Why** tab also explains a harness (is it ready to build, its test limits, why these interfaces share it), a wire, an interface, a connector and a pin. The models: [readiness](../models/readiness.md), [test limits](../models/test-limits.md), [pin allocation](../models/pin-allocation.md), [segmentation](../models/segmentation.md), [labels and colours](../models/labels-and-colours.md), [shields](../models/shields.md).

## 2b. The findings of one harness

The **Problems** panel and the **Checks** tab list the findings of the full project. To see the findings of one harness:

1. Open the page **Review**: on the rail, with **Go > Go to Review** in each role, or with **Open the Review page** on the Next step page.
2. Select the harness.

- A finding is about a harness when it is on the harness, its connectors, wires or shields, on a device connector that it plugs into, on an interface that it carries, or on a part that it uses.
- Each row shows its state (`open`, `waived: …`, `accepted as a deviation: …`) and, in **Release**, if it stops the release (an open error) or needs a written reason (a part that is not approved).
- **Show**, **Explain**, **Waive…** and **Accept as deviation…** work on the selected row.
- A second table holds the notes of the full project, for example *EMC class separation was not checked*.
- The release uses the same selection: what the page marks *stops the release* is what `release` refuses. The sheet **Review** of the build workbook has the same rows ([export the outputs](export-the-outputs.md#3-the-build-workbook-sheet-by-sheet)).

## Turn the problem notices off

**Problem notices** are the problem signs that the tool shows without a request:

- the **Problems (n)** button in the status bar, and the count on the **Problems** tab of the Inspector;
- the status chip of the top bar and the chip in the corner of the diagram;
- the badges for problems, warnings, values to enter and *not checked* on devices and links;
- the link *n values pending · n rules not checked*;
- the banner that says that the plans or the outputs are *out of date*.

To turn them all off or on, choose **View > Show problem notices** (or **Show problem notices** in **Settings > Editing**).

![The View menu with Show problem notices ticked](../img/problem-notices-setting.png)

- **Each role keeps its own choice.** The notices are on for the Electrical engineer and the AIT engineer, and off for the Systems engineer until you turn them on.
- **The checks still work.** **Check** (F5), the **Checks** area, the **Problems** panel (Ctrl+Shift+M), the **Next step** page and the error texts in windows stay. The banners that tell why you cannot do something (read-only, locked, damaged files, the sample project) also stay.
- The picture is the View menu of the Electrical engineer. The Systems engineer has one more entry at the top, **Show side panels**.

## 3. On the command line

```
harness-design-studio drc wheel-link
```

```
# Design rule check: First steps: reaction wheel link

Model hash: `<hash>`. Rules run: 46.
Open: 0 error(s), 10 warning(s), 8 note(s). Waived: 0.

Placeholder configuration in use: derating, emc, generation, segmentation, segregation, titleblock. Results that depend on it are marked as not checked.
```

- Then come the lists "Errors" (if there are errors), "Warnings" and "Not checked / note". Each item has a title, the rule name, why it is important and how to fix it. An item that serves a requirement of a standard names it ("Requirement: ESCC3901-4.4").
- The exit code is 0 when there are no errors that are not waived, and 1 when there is one. Warnings and notes do not change it.

**Explain one finding.** Give its ID to `explain`. `drc --json` and the *Finding* column of the Review sheet give the IDs:

```
harness-design-studio explain wheel-link part-unapproved.EX-WIRE-SINGLE
```

It shows the same as **Explain** in the editor: the limit and how it was calculated or, for a yes/no rule, what it compares, the statement of the finding and what the rule saw. An ID that is not an item and not a finding is an error (exit code 2).

**Check only the folder** (no design rules):

```
harness-design-studio validate wheel-link
```

```
INFO    placeholder_config: Placeholder rule configuration still in use: derating, emc, generation, segmentation, segregation, titleblock. An engineer must review these before results are trusted.
3 devices, 2 interfaces, 13 connectors, 2 harnesses: 0 error(s), 0 warning(s).
```

The INFO line is normal until an engineer reviews the engineering values ([fill in the engineering values](fill-in-engineering-values.md)).

**Waive a warning on the command line (since 5.2.0).** `waive` does the same as **Waive…**:

```
harness-design-studio waive DIR                                   # list the waivers
harness-design-studio waive DIR FINDING --reason "TEXT"           # waive an open warning
harness-design-studio waive DIR FINDING --remove                  # take the waiver back
```

FINDING is the finding ID that `drc` prints, for example `spare-pins.OBC1-J01`. The reason has at least 10 characters. The list says `no longer fits` for a waiver whose finding changed since: that waiver does not apply, and a new `waive` replaces it. The exit code is 2 for an unknown finding or a missing reason, and 1 when the waiver is refused. An error of an electrical rule is accepted with `deviation`, not `waive` ([override and keep a history](override-and-keep-a-history.md)).

**Take a waiver back in the app (since 5.2.0).** Each line under *Waived* in the Problems list has **Take back…**. Click it, then **Yes**. The finding is open again, as one step that **Edit > Undo** takes back. The journal keeps the waiver and adds the removal. A deviation is taken back the same way.

## 4. Fix one, waive one

**Make an error, then fix it.**

1. After you generate, change a value in `config/generation.json`, inside `values`: for example `service_loop_m` from `null` to `0.1`.
2. Run the check:

   ```
   harness-design-studio drc wheel-link
   ```

   ```
   Open: 1 error(s), 10 warning(s), 8 note(s). Waived: 0.
   ```

   ```
   - **The model changed after the harness plans were generated. Generate again before releasing.** (`verify-mismatch.outputs_outdated.design.83e4b6`)
   ```

   The command exits with 1.
3. Fix it: generate again.

   ```
   harness-design-studio generate wheel-link
   ```

   ```
   0 added, 0 changed, 2 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept
   2 interfaces and 6 wires checked: 0 error(s)
   ```

4. The report then shows `Open: 0 error(s), 10 warning(s), 8 note(s).` Export again (`harness-design-studio export wheel-link`) if you want current outputs.

**Waive a warning.** In a practice project, the example parts give warnings such as "Part EX-MICROD-15-F is not approved yet but is used (2 place(s))".

1. In the **Problems** tab, press **Waive…** on that card.
2. Type a reason, for example *Example part, practice project only*. A reason of fewer than 10 characters is refused: "Please explain why this is acceptable (at least 10 characters)."
3. Press **Waive with justification**. The card moves to **Waived**, and the reason goes into the report.

To clear a part warning correctly, import the approved parts list ([import data](import-data.md#approved-parts-list)).

## What the notes mean

A note such as "Current and derating limits were not checked: the derating values are still placeholders" means that the rule could not run: a number is missing. The tool tells you, and does not pass the rule. To clear these notes, fill in the values ([fill in the engineering values](fill-in-engineering-values.md)). You cannot waive a note.

The notes also name what could not be checked on a wire or a harness: the current or voltage drop (no bundle factor for that many wires, no gauge, no length), temperature margins that are not set, and parts with no `max_temp_c` rating.

Where a check compares a number with a limit (contact current, wire current, voltage drop, voltage, temperature, bundle current, spare pins), a value exactly at the limit passes, with a relative tolerance of 1e-9.

## Good to know

- **A failed check shows as failed.** If the background check cannot run, the status line shows "Design rule check failed: ..." and the Problems panel adds an error. A check that does not end in three minutes is stopped and run again in the editor.
- **Each problem has its own ID.** If one item has several problems (the two ends of a dangling wire), each finding has its own ID. A waiver covers one problem only.
- **Routing segments must make a tree.** The error `segment-loop` means that two routes join two times, so the route and length of a wire are not clear. Remove or merge a segment ([`RULES.md`](../RULES.md)).
- **A wire from a pin to the same pin** is an error: `validate` reports `wire_to_itself`, the self-check `wire_same_pin`.

## Common mistakes

| Problem | Cause and fix |
| --- | --- |
| You waive all warnings | A waiver says "a person accepted this". Reviewers read the reasons. Waive only what you examined. |
| A waiver stops working | A waiver keeps a short fingerprint of its finding. If the text of the finding changes (a value or a name), the waiver does not apply, and the finding is open again. The card shows the old reason. `drc` lists it under *Waivers that no longer fit*, and the *Waiver* column of the **Checks** tab shows "Waiver no longer fits". Read it, and waive it again if the reason is still correct. A waiver with no fingerprint (made by an old version) applies as before. |
| You read "0 errors" as "correct" | The tool checks only what it has numbers for. The notes list what it did not check. |
| You use the word *waiver* for the compliance records | There, "waived by the owner" means that the owner accepts that a process requirement is not met. See the [glossary](../GLOSSARY.md). |
| Errors after an import | The library changed, so the plans are out of date. Generate and export again. |

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [fill in the engineering values](fill-in-engineering-values.md), [import data](import-data.md)

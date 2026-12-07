# Fill in the engineering values

This page is for the engineer who supplies the numbers of a project. The tool does not make up these numbers. They are the derating factors, the current of each wire gauge, the voltage drop limit and the test limits. When you supply them, the tool can decide the wire gauges, and the checks that said "not checked" can run.

**Examples** (practice projects): `harness-design-studio new practice --template flatsat` makes a generated project with EXAMPLE values, so it shows wire gauges, voltage drops and the results of the current rules; `--template overrides-and-deviations` holds the errors `current-over-wire.W002-001` and `voltage-drop.W002-001`, accepted as deviations. Each feature example with *(EXAMPLE)* in its name holds the demo values of the templates, still marked as placeholders ([Examples](examples.md)).

## Contents

- [Before you start](#before-you-start)
- [1. See what is missing](#1-see-what-is-missing)
- [The shape of a config file](#the-shape-of-a-config-file)
- [2. Load the current-by-gauge table](#2-load-the-current-by-gauge-table)
- [3. Edit the other values](#3-edit-the-other-values)
- [4. Generate again](#4-generate-again)
- [5. Mark a file as reviewed](#5-mark-a-file-as-reviewed)
- [Practice with demo values](#practice-with-demo-values)
- [Values from a standard (profiles)](#values-from-a-standard-profiles)
- [Common mistakes](#common-mistakes)

## Before you start

- Out of the box, the configuration of a project holds **no engineering numbers**. Your programme decides them. Two optional profiles can fill the values that are not set. They use the table values of ECSS-Q-ST-30-11C or ECSS-E-ST-20-07C (`config --apply-profile`, see [values from a standard](#values-from-a-standard-profiles)). The files stay placeholders until an engineer reviews them.
- Until you enter a value, it is a **placeholder**. Wire gauges stay *pending*. A check that needs a missing number says *not checked*. It does not show a pass ([glossary](../GLOSSARY.md)).
- An engineer of your programme supplies the numbers, for example from the derating standard of your programme. *Derating* means that a wire or a contact is used below its maximum rating ([glossary](../GLOSSARY.md)). This page does not tell you which numbers to use.
- You need a generated project. For example: `harness-design-studio new wheel-link --template first-steps`, then `harness-design-studio generate wheel-link`.

## 1. See what is missing

```
harness-design-studio config wheel-link
```

```
Engineering values: 0 of 17 set.
- MISSING config/derating.json ampacity_a_by_awg: current each wire gauge may carry, in amperes, as {"20": 5.0, ...}. Needed for: wire sizing, wire current check.
- MISSING config/derating.json bundle_derating: factor (above 0, at most 1) for wires in a bundle. Needed for: wire sizing, wire current check.
...
Files still marked as placeholder: derating, emc, generation, segregation. After a person has reviewed them: `harness-design-studio config DIR --reviewed derating,emc,generation,segregation`.
Not reviewed yet: config/segmentation.json is a placeholder until the rule for how interfaces are grouped into harnesses is confirmed. Review it, then mark it reviewed: `harness-design-studio config DIR --reviewed segmentation`.
Not reviewed yet: config/titleblock.json is a placeholder until the title block fields are confirmed. Review it, then mark it reviewed: `harness-design-studio config DIR --reviewed titleblock`.
Values from a standard you were given fill the empty ones: harness-design-studio config DIR --apply-profile ecss-e-st-20-07c | ecss-q-st-30-11c.
```

The list shows each missing value and what needs it. It also shows each value that is set but not valid. For example: `INVALID config/derating.json: bundle_derating must be a number above 0 and at most 1.` The command exits with 1 while a value is missing or not valid. Use the list as your hand-over checklist. [`CONFIG.md`](../CONFIG.md) and [`PLACEHOLDERS.md`](../PLACEHOLDERS.md) give all files and keys.

**In the app** (GUI, not run for this page):

1. Read the status bar. It shows how many values are pending, for example "4 values pending · 12 rules not checked".
2. Click this text. The **Checks** tab opens and shows only the rules that could not run.
3. Click **Supply value…** on one of these rules. The **Engineering values** window opens. You can also open it with **Design > Engineering values…** or with **Open the engineering values…** in **Settings > Project**.
4. Type the values that you have. For each value, the window shows what needs it.
5. Click **Apply** (Ctrl+Enter). The tool sets all the values in one undo step and runs the checks again.

If the tool refuses a value, the window shows the reason below the field. If a released harness locks a value, the field is off and shows the reason. The window changes the same files as the steps below.

The status bar text is hidden when **View > Show problem notices** is off. The Systems engineer role starts with this setting off, and Quick mode hides the notices. In that case, open **Checks** from the rail or the **Go** menu.

## The shape of a config file

Each file in the `config/` folder of the project has the same three keys: `name`, `placeholder` and `values`. Put the numbers **inside `values`**. This is `config/derating.json` as the tool writes it:

```
{
  "name": "derating",
  "placeholder": true,
  "values": {
    "ampacity_a_by_awg": null,
    "bundle_derating": null,
    "contact_current_factor": null,
    "contact_rating_key": "contact_current_a",
    "max_ambient_temperature_c": null,
    "max_voltage_drop_v": null,
    "spare_pin_fraction": null,
    "temperature_derating": null
  }
}
```

`null` means "not decided". If you write a key at the top level, outside `values`, the tool refuses the file. This is what `harness-design-studio validate` shows when `"bundle_derating": 0.8` is next to `values`:

```
ERROR   quarantined: A configuration could not be loaded and was set aside: bundle_derating: Extra inputs are not permitted [config/derating.json]
INFO    config_defaulted: Configuration 'derating' is missing or unreadable; the built-in placeholder is used. [config/derating.json]
```

If the file holds only `{"bundle_derating": 0.8}`, the first line is `... name: Field required; placeholder: Field required; values: Field required (+1 more) [config/derating.json]`.

The tool then uses its built-in placeholder in place of your file, and your values have no effect. Put them inside `values`.

## 2. Load the current-by-gauge table

This table gives the current in amperes that each wire gauge (AWG) can carry. Your programme supplies it.

1. Make a CSV file with two columns: the gauge and the amperes. A header line is optional. The tool accepts decimal commas.

   ```
   gauge,amperes
   22,3
   20,5
   ```

2. Load the file. The command checks the file before it writes anything:

   ```
   harness-design-studio config wheel-link --ampacity-csv amp.csv
   ```

   ```
   Read 2 row(s) of ampacity table from amp.csv (sha256 <hash>).
   Columns read: gauge -> gauge (AWG), amperes -> current (A)
   Unit: current in A (assumed).
   Loaded 2 gauges into config/derating.json. Review it, then mark it reviewed when the file is complete: `harness-design-studio config DIR --reviewed derating`.
   Import record: ampacity:amp.csv written to imports/records.json.
   Engineering values: 1 of 17 set.
   - MISSING config/derating.json bundle_derating: factor (above 0, at most 1) for wires in a bundle. Needed for: wire sizing, wire current check.
   ...
   ```

3. Write down where the table comes from, in the place where your team keeps its sources. The table does not say for which temperature, bundle or insulation the amperes apply.

The numbers 3 and 5 only show the format. They are not engineering data. The import record keeps the name and the SHA-256 of the file. Later, `harness-design-studio imports wheel-link` shows if the file changed after you loaded it ([what an import records](import-data.md#what-an-import-records)).

## 3. Edit the other values

Use one of these three methods:

- **In the app:** use the **Engineering values** window ([step 1](#1-see-what-is-missing)).
- **On the command line:** set one value with `settings`. The command refuses a value that is not valid and changes nothing.

  ```
  harness-design-studio settings wheel-link --set derating.bundle_derating=0.8
  ```

  `harness-design-studio drc` ends with one such `settings DIR --set` line for each check that did not run, with the keys that it needs (since 5.3.0). It does not suggest a value.
- **In a text editor:** open the file that the list names, for example `config/derating.json`, and set the values inside `values`. Close the project in the app first, or reload it after the edit.

Then check the values:

```
harness-design-studio config wheel-link
harness-design-studio validate wheel-link
```

A thinner wire must not carry more current than a thicker wire. A factor must be above 0 and at most 1. If a value breaks such a rule, the check tells you. The app shows the same problems as errors (rule `config-invalid`).

For the test limits (`test_continuity_max_ohm`, `test_isolation_min_mohm`, `test_isolation_voltage_v`) and the other keys of `generation.json`, see [`CONFIG.md`](../CONFIG.md). Wire colours are set in a different way: [set wire colours](set-wire-colours.md).

## 4. Generate again

To decide a gauge, the tool needs more than the table. It also needs the current of the link and the length of the wire, because it checks the voltage drop over the length.

1. Set **Max current (A)** on each power link in the app ([draw the design](draw-the-design.md#4-set-the-current-and-voltage-of-a-link)). If you import the interfaces from a table, the import reads the column `Max current (A)` (since 5.3.0, [import data](import-data.md)).
2. Import the segment lengths ([import data](import-data.md#segment-lengths)).
3. Generate again:

   ```
   harness-design-studio generate wheel-link
   ```

## 5. Mark a file as reviewed

When an engineer has reviewed all the values in a file, mark the file as reviewed:

```
harness-design-studio config wheel-link --reviewed derating,generation
```

```
Marked reviewed: config/derating.json, config/generation.json.
```

The command sets `"placeholder": false` in each file that it names, in one undo step (since 5.3.0). It then shows the checklist again.

- `--reviewed all` marks each file that is a placeholder now.
- `--placeholder derating` marks a file as a placeholder again.
- In the app, clear *Values in this file are placeholders (not reviewed)* in the **Engineering values** window.
- In a text editor, set `"placeholder": false` at the top level, next to `name`.

Do this only after the review. The release check reads this mark ([release a harness](release-a-harness.md)). The mark does not tell if the values are correct. A person decides that.

## Practice with demo values

The templates contain demo values. Use them to see how the tool works before you have real values. Generate the project first, because the lengths go to the harnesses that `generate` makes. They are **not engineering data**. Do not release a real design with them.

```
harness-design-studio generate wheel-link
harness-design-studio templates my-templates
cp my-templates/config-demo-values/*.json wheel-link/config/
harness-design-studio import-lengths wheel-link my-templates/segment-lengths.csv --unit mm
harness-design-studio generate wheel-link
harness-design-studio export wheel-link
```

```
35 files written to wheel-link/outputs (model <hash>).
Build workbooks: wheel-link/outputs/harnesses/W001/W001_build.xlsx, wheel-link/outputs/harnesses/W002/W002_build.xlsx.
```

The model hash changes with the project and the tool version. After two comment lines and the line of column headings, the first two wires in `outputs/harnesses/W002/wirelist.csv` are:

```
W002-001,PWR,IF-001,W002-P1,1,W002-P2,1,22,EX-WIRE-SINGLE,,1,W002-S1,
W002-002,RTN,IF-001,W002-P1,2,W002-P2,2,22,EX-WIRE-SINGLE,,1,W002-S1,
```

The gauge is 22 and the length is 1 m. In the app, the **Why** tab of the wire `W002-001` (area **Drawings**) gives the reasons:

```
wire-sizing: ampacity: AWG 22 carries 2.16 A derated (factor 0.72) for 2 A
wire-sizing: voltage drop: AWG 22 gives 0.211345 V over 2 conductor(s), limit 0.5 V
contact-check: not done for PCDU1-J01 (contact rating or derating factor is a placeholder)
contact-check: not done for RW1-J01 (contact rating or derating factor is a placeholder)
```

The files stay marked `"placeholder": true`, so each result that uses them says so. The last two lines show that the tool does not check the contacts of the two connectors, because it has no number for them.

## Values from a standard (profiles)

Your programme can use ECSS-Q-ST-30-11C or ECSS-E-ST-20-07C. In that case, you can start from the values of these standards. The tool holds them from the text of the standards, as supplied to this project:

```
harness-design-studio config wheel-link --apply-profile ecss-q-st-30-11c
```

```
set derating.contact_current_factor = 0.5  (ECSS-Q-ST-30-11_0140051: Table 6-10 current 50 %)
...
Profile ecss-q-st-30-11c: 11 value(s) set, 0 kept. These values come from the supplied standard and still need an engineer's review.
Files marked "placeholder": true now: config/derating.json, config/emc.json, config/generation.json, config/segmentation.json, config/segregation.json, config/titleblock.json. When a person has reviewed the values of a file, mark it reviewed: `harness-design-studio config DIR --reviewed FILE`.
Engineering values: 2 of 17 set.
...
```

- The profile fills only the values that are not set. Each line gives the requirement that the value comes from.
- The command exits with 0 when the fill worked, and it lists the values that are still missing (since 5.3.0).
- The profile sets a table of bundle factors by wire count (`bundle_factor_by_count`). Wire sizing uses this table in place of the single bundle factor, so the checklist does not ask for `bundle_derating` when the table is set.
- The other profile is `ecss-e-st-20-07c`.
- A profile does not fill the current-by-gauge table.
- A profile does not make a design compliant with a standard.

**In the app (since 5.2.0):**

1. Open **Design > Engineering values…**.
2. Below the introduction, select the profile in the list, for example *ECSS-Q-ST-30-11C: derating of connectors, wires and bundles*.
3. Click **Fill…**. A question shows:
   - the values that the profile sets, each with its requirement;
   - the values that it keeps because you set them (*kept: you set 0.6, the profile says 0.5*);
   - the files that become placeholders.

   Two values of the profile are not in this window (`rf_power_factor`, `partial_load_factor`). The list marks them with *(shown in Settings > All settings)*.
4. Click **Yes**. The tool fills the values in one step. **Edit > Undo** removes this step. The fields show the new values, still marked as placeholders.

**Fill…** is off while the window has changes that you did not apply. Apply or cancel them first. If each value of the profile is already set, the window says so and makes no step. If a release froze a file, the tool refuses the fill, and the line below the profile row gives the reason. If the profile changes a value that Generate reads, the line tells you to generate and export again.

## Common mistakes

- **Values at the top level of the file.** See [the shape of a config file](#the-shape-of-a-config-file).
- **`"placeholder": false` set to remove a warning.** The mark means "an engineer reviewed this file". Do not use it for a different purpose.
- **Gauges still pending after all values are set.** The link has no **Max current (A)**, or the wire has no length. `harness-design-studio release` gives the reason for each group of wires ([release a harness](release-a-harness.md)).
- **Demo values in a real design.** They only show the steps.

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [import data](import-data.md), [release a harness](release-a-harness.md)

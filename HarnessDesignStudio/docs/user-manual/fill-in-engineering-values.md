# Fill in the engineering values

This page shows how to supply the numbers the tool does not invent (derating factors, wire current ratings, voltage drop, test limits), so that wire gauges get decided and the checks that said "not checked" can run.

**Examples** (practice projects): `harness-design-studio new practice --template flatsat` makes a generated project with EXAMPLE values, so wire gauges, voltage drops and the current rules show up; `--template overrides-and-deviations` holds the errors `current-over-wire.W002-001` and `voltage-drop.W002-001`, accepted as deviations. Every feature example with *(EXAMPLE)* in its name holds the demo values of the templates, still marked as placeholders ([Examples](examples.md)).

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

- Out of the box a project's configuration holds **no engineering numbers**. Your programme decides them. (Optional profiles, `config --apply-profile`, write the ECSS-Q-ST-30-11C or ECSS-E-ST-20-07C table values into the unset values; see [the end of this page](#values-from-a-standard-profiles). The files stay placeholders until an engineer has reviewed them.) Until you enter them they are **placeholders**: wire gauges stay *pending*, and checks that need a number say *not checked* instead of passing silently ([glossary](../GLOSSARY.md)).
- Who supplies the numbers: an engineer on your programme, for example from your programme's derating standard (*derating* means using a wire or contact below its maximum for safety; see the [glossary](../GLOSSARY.md)). This page does not tell you which numbers to use.
- You have a generated project, for example `harness-design-studio new wheel-link --template first-steps` then `harness-design-studio generate wheel-link`.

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
```

The command exits with 1 while values are missing. It lists every missing value, what depends on it, and any value that is set but invalid (for example `INVALID config/derating.json: bundle_derating must be a number above 0 and at most 1.`). Use it as your hand-over checklist. The full list of files and keys is in [`CONFIG.md`](../CONFIG.md) and [`PLACEHOLDERS.md`](../PLACEHOLDERS.md).

**In the app** (GUI, not run here): the status bar says how many values are pending, for example "4 values pending · 12 rules not checked"; pressing it opens the **Checks** tab filtered to the rules that could not run (the Systems engineer role leaves this link out of its status bar; open **Checks** in the rail instead). Press **Supply value…** on one of them, or choose **Design > Engineering values…** (or **Open the engineering values…** under **Settings > Project**), to open the **Engineering values** window. It lists every value by config file with its device and what it is needed for. Type the values you have and press **Apply** (Ctrl+Enter): all of them are set as one undo step and the checks run again. A refused value is explained under its field, and a value that a released harness locks is disabled with the reason. The window changes the same files as the steps below.

## The shape of a config file

Every file in the project's `config/` folder has the same three keys: `name`, `placeholder` and `values`. The numbers go **inside `values`**. This is `config/derating.json` as the tool writes it:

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

`null` means "not decided". If you write a key at the top level, outside `values`, the file is refused. This is what `harness-design-studio validate` prints when `"bundle_derating": 0.8` stands next to `values`:

```
ERROR   quarantined: A configuration could not be loaded and was set aside: bundle_derating: Extra inputs are not permitted [config/derating.json]
INFO    config_defaulted: Configuration 'derating' is missing or unreadable; the built-in placeholder is used. [config/derating.json]
```

If the file holds only `{"bundle_derating": 0.8}`, the first line reads `... name: Field required; placeholder: Field required; values: Field required (+1 more) [config/derating.json]` instead.

The built-in placeholder replaces your file, so your values do not count. Put them inside `values`.

## 2. Load the current-by-gauge table

The table says how many amperes each wire gauge (AWG) may carry. It comes from your programme. Make a two-column CSV file, gauge and amperes (a header is optional, decimal commas are accepted):

```
gauge,amperes
22,3
20,5
```

Load it. The command checks it before it writes anything:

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

(The numbers 3 and 5 are only an example of the format. They are not engineering data.) The import record keeps the name and the SHA-256 of the file, so that `harness-design-studio imports wheel-link` shows later whether the table you loaded has been edited since ([what an import records](import-data.md#what-an-import-records)); the table does not say for which temperature, bundle or insulation the amperes are, so write that where your team keeps the source of the table.

## 3. Edit the other values

Open the file named in the list, for example `config/derating.json`, in a text editor and set the values inside `values` (or use the **Engineering values** window of the app, see above). Close the project in the app first, or reload it afterwards. Then check:

```
harness-design-studio config wheel-link
harness-design-studio validate wheel-link
```

A thinner wire must not carry more than a thicker one; a factor must be above 0 and at most 1. The check says so if you break such a rule. The same problems appear as errors in the app (rule `config-invalid`).

For the test limits (`test_continuity_max_ohm`, `test_isolation_min_mohm`, `test_isolation_voltage_v`) and the other keys of `generation.json`, see [`CONFIG.md`](../CONFIG.md). The wire colours are set in a different way: [set wire colours](set-wire-colours.md) (not in the 0.1.0 packages).

## 4. Generate again

A gauge needs more than the table. It also needs the current of the link and the length of the wire, because the voltage drop is checked over the length.

1. Set **Max current (A)** on each power link in the app ([draw the design](draw-the-design.md#4-set-the-current-and-voltage-of-a-link)).
2. Import the segment lengths ([import data](import-data.md#segment-lengths)).
3. Generate again:

```
harness-design-studio generate wheel-link
```

## 5. Mark a file as reviewed

When an engineer has reviewed all the values in a file, mark the file reviewed:

```
harness-design-studio config wheel-link --reviewed derating,generation
```

The command sets `"placeholder": false` in each file it names, as one undo step (since 5.3.0). `--reviewed all` marks every file that is a placeholder now, and `--placeholder derating` marks a file as a placeholder again. Do it only after the review (in the app, untick *Values in this file are placeholders (not reviewed)* in the **Engineering values** window; or edit the file: `"placeholder": false` at the top level, next to `name`). The mark is what the release check looks at ([release a harness](release-a-harness.md)). It cannot tell whether the values are right. That stays a decision for a person.

## Practice with demo values

To see the machinery work before you have real values, the templates contain demo values. They are **not engineering data**. Never release a real design with them.

```
harness-design-studio templates my-templates
cp my-templates/config-demo-values/*.json wheel-link/config/
harness-design-studio import-lengths wheel-link my-templates/segment-lengths.csv --unit mm
harness-design-studio generate wheel-link
harness-design-studio export wheel-link
```

```
35 files written to wheel-link/outputs (model <hash>).
```

(The model hash depends on the project; yours may differ.) After two header lines, the first two wires in `outputs/harnesses/W002/wirelist.csv` read:

```
W002-001,PWR,IF-001,W002-P1,1,W002-P2,1,22,EX-WIRE-SINGLE,,1,W002-S1,
W002-002,RTN,IF-001,W002-P1,2,W002-P2,2,22,EX-WIRE-SINGLE,,1,W002-S1,
```

Gauge 22 and length 1 m. In the app, the **Why** pane of the **Harness** tab for `W002` explains it:

```
wire-sizing: ampacity: AWG 22 carries 2.16 A derated (factor 0.72) for 2 A
wire-sizing: voltage drop: AWG 22 gives 0.211345 V over 2 conductor(s), limit 0.5 V
contact-check: not done for PCDU1-J01 (contact rating or derating factor is a placeholder)
contact-check: not done for RW1-J01 (contact rating or derating factor is a placeholder)
```

The files stay marked `"placeholder": true`, so every result built on them still says so. The last two lines show the tool still refusing to check what it has no number for (the contacts of both connectors the wire ends on).

## Values from a standard (profiles)

If your programme works to ECSS-Q-ST-30-11C or ECSS-E-ST-20-07C, you can start from the values the tool holds from the text of those standards as supplied to this project:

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

Only values that are still unset are filled; each is printed with the requirement it comes from. The command exits 0 when the fill worked, and lists the values that are still missing (since 5.3.0). The profile sets the table of bundle factors by wire count (`bundle_factor_by_count`), which wire sizing uses instead of the single bundle factor, so the checklist no longer asks for `bundle_derating` once the table is set. The other profile is `ecss-e-st-20-07c`. Applying a profile does not make a design compliant with anything, and it does not fill the current-by-gauge table.

**In the app (since 5.2.0):**

1. Open **Design > Engineering values…**.
2. Under the introduction, choose the profile in the list, for example *ECSS-Q-ST-30-11C: derating of connectors, wires and bundles*.
3. Click **Fill…**. A question lists the values that the profile sets, each with the requirement it comes from; the values that it keeps because you set them (*kept: you set 0.6, the profile says 0.5*); and the files that become placeholders. Two values of the profile are not in this window (`rf_power_factor`, `partial_load_factor`); the list names them with *(shown in Settings > All settings)*.
4. Click **Yes**. The values are filled as one step: **Edit > Undo** takes it back. The fields show the new values, still marked as placeholders.

**Fill…** is off while the window has changes that are not applied: apply or cancel them first. When every value of the profile is set already, the window says so and makes no step. A release that froze a file refuses the fill, and the line under the row gives the reason. When the profile changes a value that Generate reads, the line says to generate again and to export again.

## Common mistakes

- **Values at the top level of the file.** See [the shape of a config file](#the-shape-of-a-config-file).
- **Setting `"placeholder": false` to make a warning go away.** The mark means "an engineer reviewed this". Do not use it for anything else.
- **Gauges still pending after all values are set.** The link has no **Max current (A)**, or the wire has no length. `harness-design-studio release` lists which ([release a harness](release-a-harness.md)).
- **Using the demo values for a real design.** They exist only to show the flow.

More: [`TROUBLESHOOTING.md`](../TROUBLESHOOTING.md).

Next: [import data](import-data.md), [release a harness](release-a-harness.md)

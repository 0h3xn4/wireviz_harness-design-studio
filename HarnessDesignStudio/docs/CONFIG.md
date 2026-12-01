# Configuration reference

Rules live in `config/*.json` inside the project, not in code. There are seven files, and two more that are optional: `model.json` (see [`model.json`](#modeljson)) and `harness_plan.json` (see [the settings of the harness plans](#the-settings-of-the-harness-plans)). Every file except `naming.json` has `"placeholder": true` until an engineer has reviewed it; set it to `false` afterwards. (`naming.json` ships with `"placeholder": false`, because name patterns are a style choice, not an engineering value.) Values shown as `null` are placeholders: results say so and the affected checks say *not checked*. Which standard to take values from is for you to decide; the tool ships none. `harness-design-studio config DIR` lists what is missing and checks what is set (ranges, table order); see IMPORTS.md. Generation runs the same check: a value that is set but invalid is reported as an error in the generation result and treated as unset (the gauge stays *pending*); the tool never uses it.

## Contents

- [The shape of a file](#the-shape-of-a-file)
- [Comments in the files: `_about`](#comments-in-the-files-about)
- [What is checked (ranges)](#what-is-checked-ranges)
- [`segmentation.json`](#segmentationjson)
- [`segregation.json`](#segregationjson)
- [`derating.json`](#deratingjson)
- [`generation.json`](#generationjson)
- [`emc.json`](#emcjson)
- [`naming.json`](#namingjson), with [`signal_counterparts`](#the-words-for-the-two-ends-of-a-line-since-190), [`pair_suffixes`](#the-endings-of-a-signal-pair-since-420), [`release_distinct_roles`](#different-people-in-a-release-since-190), [`release_requires_asbuilt`](#release-needs-as-built-records-optional), [`review_checklist`](#the-review-checklist-since-430), [`far_device_names`](#signal-names-name-the-far-device-since-440) and [`signal_map`](#the-teams-signal-names-since-440)
- [`titleblock.json`](#titleblockjson)
- [`model.json`](#modeljson)
- [The settings of the harness plans (`harness_plan.json`)](#the-settings-of-the-harness-plans)
- [Optional values from the supplied standards (D-131)](#optional-values-from-the-supplied-standards-d-131)

## The shape of a file

Every file is a wrapper with three fields: `name` (the file's name without `.json`), `placeholder` and `values`. **The keys of the tables below go inside `values`**, never at the top level. A complete `config/derating.json` with four keys set (the numbers are the demo values of the templates, for learning only, not engineering data):

```json
{
  "name": "derating",
  "placeholder": true,
  "values": {
    "ampacity_a_by_awg": {
      "20": 5.0,
      "22": 3.0
    },
    "bundle_derating": 0.8,
    "max_voltage_drop_v": 0.5,
    "temperature_derating": 0.9
  }
}
```

Keys that are left out stay unset (`null`). `harness-design-studio validate` accepts this file, and `harness-design-studio config DIR` counts the four keys as set. Put a key outside `values` and the file is rejected: `harness-design-studio validate` prints `ERROR quarantined: ... bundle_derating: Extra inputs are not permitted`, sets the file aside and falls back to the built-in placeholder for that file. A new project already contains all seven files with every key; edit those instead of writing one from scratch.

<a id="comments-in-the-files-about"></a>

## Comments in the files: `_about`

JSON has no comments, so a person who opens `config/derating.json` in an editor sees `"max_voltage_drop_v": 0.5` and nothing else: not the unit, the range, where the number comes from or what uses it. The reserved top-level key **`_about`** carries that text in the file itself. It is **opt-in** and a project does not have it unless you ask for it:

```
harness-design-studio settings my-design --annotate        # write or refresh _about in every config file
harness-design-studio settings my-design --no-annotate     # take it out again
harness-design-studio new my-design --annotate-config      # start a new project with it
```

```json
{
  "_about": {
    "max_voltage_drop_v": {
      "default": null,
      "label": "Largest voltage drop",
      "range": "above 0",
      "source": "the engineer, from the program's standard (placeholder until reviewed)",
      "unit": "V",
      "used_by": "wire sizing, voltage drop check",
      "what": "The most a wire path may drop."
    }
  },
  "name": "derating",
  "placeholder": true,
  "values": { "max_voltage_drop_v": 0.5 }
}
```

- **What an entry holds.** One entry for every setting of the file, set in it or not (so you see the range of a key before you add it), made from the registry of the tool (`core/settings.py`, the table `settings` prints): `label`, `unit` (left out when the value has none), `range`, `source`, `what`, `used_by`, `default` (`null`: the tool has no default, the value stays undecided and what depends on it is excluded) and `assumption` (the ID of the assumption the setting parameterises, `A-...`, left out when there is none). The keys are written in alphabetical order, like every key of every file; `_about` comes first.
- **It is a comment, not a setting.** Loading ignores it for values; `validate` and `generate` never check it as a value; `settings --set` refuses it. An entry for a key the tool does not know (a setting that was removed, or a typo) is only a warning. An `_about` that is not an object with one object per key is ignored with a warning (`config_about_ignored`) and your values are kept.
- **It changes no result.** It is left out of the model hash, of the inputs that tell whether the harnesses are out of date, of the numbers and of every written output (the outputs, the data files and `configuration.json` are byte for byte the same with and without it; a test compares them), and a save of the project writes it back unchanged. Annotating therefore never makes an export out of date, and the change journal records no row for it.
- **A project without it is written exactly as before.** Nothing is added to a file unless you ask; opening and saving an old project changes no file.
- **It can go stale.** When a later version of the tool words a range or a source differently, `validate` and `config` print a warning for each file and key that differs (`config_about_stale`: *config/derating.json: _about for 'bundle_derating' differs from what the tool says now (range)*) and for a setting that has no entry yet. They never make a command fail. `settings --annotate` writes the current text again.
- **What `--annotate` writes.** Only config files that already exist; it creates no file and changes no value, and `config/model.json` is annotated only when the project has it. It saves only when a file changes. `--json` prints the files written. The scripting interface has `annotate_config(folder, remove=False)`.
- **Hand edits.** You may edit an entry; the next `--annotate` replaces it with the text of the tool, and until then `validate` says that it differs. `_about` is for the text of the tool; it is not a place for notes of your own.
- **The JSON Schemas** (`harness-design-studio schema`) allow `_about`, so an editor that uses them does not underline it.

## What is checked (ranges)

`harness-design-studio config DIR`, `harness-design-studio validate`, the editor (rule `config-invalid`) and generation all use the same checks. A value that is set but outside its range is an error that names the file, the key and the limit (`config/generation.json: default_gauge_awg must be a whole number from 0 to 40.`); generation reports it and treats the value as unset, and never uses it. `null` (not decided) is never an error.

| Value | Allowed |
| --- | --- |
| `bundle_derating`, `temperature_derating`, `contact_current_factor`, `connector_voltage_factor_withstand`, `connector_voltage_factor_rated`, `rf_power_factor`, `wire_voltage_factor` | a number above 0 and at most 1 |
| `bundle_factor_by_count` | a table of wire count (1 or more) to K, each K above 0 and at most 1, not rising as the count grows |
| `partial_load_factor` | `below_25_percent`, `25_to_50_percent` and `above_50_percent`, each above 0 and at most 2 |
| `ampacity_a_by_awg` | gauges are whole numbers 0 to 40, amperes above 0, and a thinner wire (higher AWG number) never carries more than a thicker one |
| `spare_pin_fraction` | 0 or more, below 1 |
| `max_voltage_drop_v`, `conductor_resistivity_ohm_m`, `test_continuity_max_ohm`, `test_isolation_min_mohm`, `test_isolation_voltage_v` | above 0 |
| `asbuilt_cut_tolerance_mm`, `asbuilt_strip_tolerance_mm` | 0 or more (a tolerance of 0 accepts no difference); not set means no tolerance |
| `service_loop_m`, `mass_margin_fraction`, `connector_temperature_margin_c`, `wire_temperature_margin_c` | 0 or more |
| `power_signal_gap_pins`, `power_return_gap_pins` | a whole number, 0 or more |
| `default_gauge_awg` | a whole number from 0 to 40 |
| `max_mating_cycles` | a whole number, 1 or more |
| `max_ambient_temperature_c` | a temperature in degC above -273.15 |
| `shield_end_a`, `shield_end_b` | `backshell_360`, `pigtail` or `floating` (not for a coax: its outer conductor is always bonded at both ends, `backshell_360`, since 1.10) |
| `category_pairs_to_separate`, `conflicting_class_pairs` | a list of pairs of two different names, each pair once (`["A","B"]` and `["B","A"]` are the same pair) |
| `level_pairs_to_separate` | a list of pairs of two different words, each pair once, each word at most 200 characters, compared without case and outer spaces (`["3V3","3v3"]` is one word twice); not set, `null` or `[]`: the rule `level-conflict` is silent |
| `forbid_nominal_with_redundant`, `forbid_pyro_with_other` | `true` or `false` |
| `classes` (emc) | a list of non-empty class names |
| `contact_rating_key` | the name of a part rating |
| `titleblock.fields` | known field names, each at most once, written as text (see below) |
| `signal_counterparts` (naming) | a list of pairs of two different words made of letters, no word in two pairs; an empty list is allowed (see below) |
| `pair_suffixes` (naming) | a list of pairs of two different endings of 1 to 3 characters (letters, digits, `+` and `-`), compared exactly, no ending in two pairs; an empty list is allowed (see below) |
| `release_distinct_roles` (naming) | `true` or `false` (see below) |
| `release_requires_asbuilt` (naming) | `true` or `false` (see below) |
| `review_checklist` (naming) | a list of points, each one line of 1 to 300 characters (the spaces around it left out), each point once (compared after trimming and folding the case), at most 100 points; an empty list is allowed (see below) |
| `far_device_names` (naming) | `true` or `false` (see below) |
| `signal_map` (naming) | a table (a JSON object) of a team's signal name to the signal name of an interface type, each 1 to 200 characters, no name mapped to itself, no signal name that is also a team name, at most 1000 entries; an empty table is allowed (see below) |

Numbers are written as numbers, not as text (`"0.5"` is not accepted). The limits of the project data itself (a wire gauge 0 to 40, a length 0 to 10000 m, a pin count 1 to 1000, ...) are in [`FILE_FORMAT.md`](FILE_FORMAT.md#number-ranges). While a harness is released, most of these files are frozen: see [`FILE_FORMAT.md`](FILE_FORMAT.md#what-a-release-freezes).

**Name patterns** (`naming.json`: `harness`, `cable_connector`, `wire`, `shield`, `branch`, `segment`; since 5.2.0). A pattern must give a valid and different ID for every number (and every harness). `settings --set` and `api.set_config` refuse a pattern that does not, with the reason. A pattern that is already in the file gives the warning `naming_pattern` from `validate`; Generate uses the default for it and warns (`naming`). The warning does not change the exit code of `check`.


## `segmentation.json`
| Key | Meaning |
| --- | --- |
| `mode` | how interfaces are grouped into harnesses: `per_connector_pair` (default of a file that names no mode, and the mode of a project made before 2.4.0), `per_unit_pair`, `per_zone_pair`, `per_connector_group` (since 2.3.0: the interfaces whose device connectors are joined by interfaces share one harness that branches; a new project starts with it since 2.4.0, D-247; see [segmentation](models/segmentation.md#one-harness-that-branches)) |

## `segregation.json`
| Key | Meaning |
| --- | --- |
| `forbid_nominal_with_redundant` | nominal and redundant chains never share a harness or connector (default true) |
| `forbid_pyro_with_other` | pyro lines never share a harness or connector (default true) |
| `category_pairs_to_separate` | list of category pairs that must not share a harness, for example `[["power", "analog"]]` |
| `level_pairs_to_separate` | optional, absent by default (since 4.2.0): list of pairs of signal level words that a wire, a net or a pair of a connection must not join, for example `[["28V", "3V3"], ["VBUS", "RS422-3V3"]]`; see below |

### Signal levels kept apart (since 4.2.0)

The design rule `level-conflict` (design of 4.2.0, section 5) reads the *Level* of the device pins (`Pin.level`, as the device's ICD writes it: the Devices tab, or the *Level* column of `import-pinout`) and this table. Two levels **meet** when one net of a harness (one wire, or the wires joined by a splice or on one pin) has device pins of both at its ends, or when one pair of a connection that has no harness joins a pin of each; neighbouring pins, one connector and one bundle are not looked at. The words are compared whole, with the case and the spaces around them left out (`RS422-3V3` is `rs422-3v3`), and **no number is read out of a word**: `3V3` and `3.3V` are two words, and `RS422-3V3` is not `3V3`, so write the words your ICDs use (assumption A-LEVEL-WORDS, [rule limits](models/rule-limits.md#the-assumptions-it-rests-on)).

The tool ships no level word (D-11): the key is in no file of the examples, the templates or a new project, and while it is not set (or `null`, or an empty list) the rule is silent and *Checks not run* says *Signal levels were not checked: 9 pin(s) have a level (18V, RS422-3V3), but no pairs of levels to keep apart are set* wherever a pin has a level. A pair is two different words, each pair once (`["3V3", "3v3"]` is one word twice, and `["A", "B"]` and `["B", "A"]` are the same pair), each word at most 200 characters; a value that is not valid is an error of the check (`config/segregation.json: level_pairs_to_separate ...`, rule `config-invalid`) and the rule stays silent until it is corrected. *Settings > Engineering values* has the field *Signal levels kept apart* (`28V + 3V3, VBUS + RS422-3V3`); a word that holds `+` or `,` cannot be typed there, and `harness-design-studio settings DIR --set 'segregation.level_pairs_to_separate=[["+5V", "3V3"]]'` takes any word. A finding is an error that can be accepted as a deviation, for a level shifter in the device or a pin that tolerates the level. A 4.1 tool reads a project with the key, keeps it on save and says nothing about it.

## `derating.json`
| Key | Meaning |
| --- | --- |
| `contact_current_factor` | fraction of the contact rating that may be used |
| `bundle_derating` | factor for wires in a bundle |
| `temperature_derating` | factor for the maximum ambient temperature |
| `max_ambient_temperature_c` | hottest ambient temperature; the `temperature-margin` rule compares it with the part ratings |
| `max_voltage_drop_v` | allowed voltage drop over a wire path |
| `spare_pin_fraction` | share of pins that must stay spare |
| `ampacity_a_by_awg` | current in amperes per gauge, for example `{"20": 5.0}` |
| `contact_rating_key` | which entry of a connector part's `ratings` is the contact current (default `contact_current_a`) |

## `generation.json`
| Key | Meaning |
| --- | --- |
| `wire_part_by_construction` | library wire part used for each construction (example parts by default) |
| `default_gauge_awg` | gauge when none is decided |
| `service_loop_m` | extra length added at each end |
| `conductor_resistivity_ohm_m` | for the voltage drop calculation |
| `power_signal_gap_pins` | empty pins between power and signal pins |
| `mass_margin_fraction` | margin added to masses |
| `shield_end_a`, `shield_end_b` | grounding concept: `backshell_360`, `pigtail` or `floating` for each end (a coax is the exception: its outer conductor is bonded at both ends, so the rule `shield-wrong-end` does not compare it with the concept) |
| `wire_colour_by_signal` | optional, absent by default: colour of the wire for each signal name, for example `{"PWR": "red", "RTN": "black"}`. Used when a wire has no colour of its own. The build workbook shows the wire in that colour with its name and IEC 60757 code (BK, RD, ...), and the harness drawing, when it is written, draws it in that colour. The tool defines no colours of its own. **Edit > Wire colours…** in the editor sets it from a list (undoable); a wire between two different signals (labelled `TX+/RX+`) takes the colour of the first |
| `test_continuity_max_ohm`, `test_isolation_min_mohm`, `test_isolation_voltage_v` | limits printed in the test tables |
| `asbuilt_cut_tolerance_mm`, `asbuilt_strip_tolerance_mm` | optional, absent by default (the same as not set: no tolerance, every difference listed): how far, in millimetres, a recorded cut length or strip length may differ from the designed one, too long or too short alike. With one set, the as-built report, `asbuilt` and `explain` mark a length within it as *within limit* and a larger difference as *out of limit* (actual, limit, margin, source; assumption A-ASBUILT-TOLERANCE). The tool supplies no value. Not read by generation, so setting or changing one does not make the harness plans out of date; a release does not freeze it. See [as-built results](models/asbuilt.md) |

## `emc.json`
| Key | Meaning |
| --- | --- |
| `classes` | a list of the EMC class names your project uses, kept for reference. No rule reads it. The class of an interface is the `emc_class` of its interface type, and the rules compare those with `conflicting_class_pairs` |
| `conflicting_class_pairs` | pairs of EMC classes that must not share a harness, for example `[["A", "B"]]` |

## `naming.json`
| Key | Default | Meaning |
| --- | --- | --- |
| `harness` | `W{n:03d}` | name of a harness (`W001`) |
| `box_connector` | `{unit}-J{n:02d}` | in the shipped file, but the generator does not read it: a device's connectors are always named `<unit>-Jnn` (`RW1-J01`) |
| `cable_connector` | `{harness}-P{n}` | cable connector of a harness (`W001-P1`) |
| `wire` | `{harness}-{n:03d}` | wire (`W001-001`) |
| `shield` | `{harness}-S{n}` | shield (`W001-S1`) |
| `branch` | `{harness}-B{n}` | branch point |
| `segment` | `{harness}-L{n}` | routing segment |

### The words for the two ends of a line (since 1.9.0)

Not a name pattern but a style choice of the same kind: the words that are the two ends of one line. The review of connections and the pairing proposal split a signal name into words (`UART_TX` is UART, TX; `SPW_DOUT+` is SPW, DOUT, +) and pair a transmit word with its receive word when everything else in the two names is the same, with or without a prefix (`UART_TX` and `RX`, `SPW_DOUT+` and `SPW_DIN+`, `MOSI` and `MISO`). Two equal names that both carry a transmit word (or both a receive word) are never paired by the proposal and are warned about in the review.

| Key | Default | Meaning |
| --- | --- | --- |
| `signal_counterparts` | not set: `[["TX","RX"], ["TXD","RXD"], ["TXP","RXP"], ["TXN","RXN"], ["DOUT","DIN"], ["MOSI","MISO"], ["SDO","SDI"]]` | a list of pairs of words; the first word of a pair is the transmit word, the second the receive word; case does not matter |

Example for a program that also names its lines `OUT` and `IN`: `"signal_counterparts": [["TX","RX"], ["MOSI","MISO"], ["OUT","IN"]]` (a list replaces the default table, so repeat the pairs you still want). Each word is made of letters only (digits and signs such as `+`, `-` and `_` are separators in a name, not parts of a word), and a word is in one pair only. An empty list `[]` means no counterparts at all: only equal names are paired. The key is left out of new projects and out of the shipped file, so the files of an existing project do not change. A value that is not valid is an error of the check (`config/naming.json: signal_counterparts ...`, rule `config-invalid`, also reported by generation) and the default table is used until it is corrected. `harness-design-studio config DIR --counterparts "TX=RX, MOSI=MISO, OUT=IN"` writes it (`default` takes the key out again, `none` writes `[]`); `config DIR` then lists it. A pin can also say which way it runs (`Pin.direction`, [`FILE_FORMAT.md`](FILE_FORMAT.md#links-and-pin-roles-m2-schema-version-stays-1)); where it does, the directions decide before the names.

### The endings of a signal pair (since 4.2.0)

Also a style choice: the endings by which the names of the two signals of a pair differ. The design rule `pair-untwisted` (design of 4.2.0, section 3) pairs two wires that have no interface (a harness made from a connection, or drawn by hand) by the interface types of the signals at their ends; where no interface type has both signals, two signals whose names differ only by the two endings of a row of this table are a pair: `1PPS+` and `1PPS-`, `TX_P` and `TX_N`, `CANH` and `CANL` (assumption A-PAIR-NAMES, [shields](models/shields.md#the-assumptions-it-rests-on)).

| Key | Default | Meaning |
| --- | --- | --- |
| `pair_suffixes` | not set: `[["+","-"], ["P","N"], ["H","L"]]` | a list of pairs of endings; two names that are the same apart from the two endings of one pair, with something left in front of them, are a pair; the comparison is exact (`p` is not `P`) |

Example for a program that names a high and a low side of one heater `HEATER_H` and `HEATER_L`, which are no signal pair: `"pair_suffixes": [["+","-"], ["P","N"]]` (a list replaces the default table, so repeat the pairs you still want). An ending is 1 to 3 characters long, made of letters, digits, `+` and `-`, and is in one pair only. An empty list `[]` means that no two signals are a pair by their names; the pairs that the interface types give stay. The key is left out of new projects and out of the shipped file, so the files of an existing project do not change, and a 4.1 tool reads a project that has it, keeps it on save and says nothing about it. A value that is not valid is an error of the check (`config/naming.json: pair_suffixes ...`, rule `config-invalid`), and no two signals are a pair by their names until it is corrected (the tool does not fall back to the default table). `harness-design-studio settings DIR --set 'naming.pair_suffixes=[["+","-"],["P","N"]]'` writes it; in the editor it has a row on *Settings > All settings* (since 5.2.0; type `+ -, P N`).

The shipped file lists only the first four keys; `shield`, `branch` and `segment` use the defaults above until you add them. A pattern that does not give a different valid ID for every number (tried up to 200; a reserved name such as COM1 is not valid) is reported and the default is used. IDs are stable once released.

### Different people in a release (since 1.9.0)

Off unless a project switches it on, and then a release works exactly as it did: one name can author, check and release a harness, and the dates are only compared with the last entry of the same harness. The setting is for a project that wants the four-eyes principle of change control written down.

| Key | Default | Meaning |
| --- | --- | --- |
| `release_distinct_roles` | not set (the same as `false`) | `true`: the author, the checker and the person who releases a harness are three different people |

While it is `true`:

- **Three different people.** The author is the person who put the harness into review (`harness-design-studio review`, **Submit for review** in the editor); a harness that was never submitted has no author and is refused with the sentence *Nobody is recorded as the author of W001 ...*. The checker (`--checker`, *Checked by*) must be named. The person who releases (`--by`, *Your name*) is the approver. Two of the three with the same name are refused with *The checker and the person who releases it must be different people, but both are 'Z'.* Names are compared without regard to letter case, width and extra spaces (`ada  LOVELACE` is `Ada Lovelace`); the tool cannot know that two different spellings are one person, so a team that wants more must agree on one spelling.
- **The date.** The date of a review, a release and a new version may not be earlier than the latest date in the change log or in a baseline of the **whole project** (not only of the same harness: `The date 2026-03-01 is earlier than the latest entry of the project's change log (2026-03-05, W002). Use that date or a later one.`), and not more than one day after today (a day, because two places do not have the same clock: `The date 2027-01-01 is more than 1 day after today (2026-10-28). Use today's date.`). The rule that a date may not be earlier than the last entry of the same harness holds with or without the setting. The other two parts of the rule are not applied without the setting, because a project may have recorded its releases in another order or may state a release date in the future on purpose.
- **Every name is typed.** `--by` is required, and in the editor the name field starts empty (or with the name typed there last time). Until 2026-11-10 a missing name was taken from Git (`user.name`) while the setting was on; the owner decided that no name is looked up any more, from Git or from the computer (decision D-222).

`harness-design-studio config DIR --distinct-roles on` writes the key and `--distinct-roles off` takes it out again, so a project that switches it on and off again has its file back byte for byte; `config DIR` lists it while it is on. `naming.json` is not frozen by a release, so the setting can be switched at any time; it never changes a harness that is released already. It does not make the harness plans out of date. A value that is not `true` or `false` is an error of the check (`config/naming.json: release_distinct_roles must be true or false.`, rule `config-invalid`) and the setting stays off. The editor has no switch for it yet: in the editor the dialogs follow the file, and the file is edited with the command or by hand.

### Release needs as-built records (optional)

Off unless a project switches it on, and then a release works exactly as it did.

| Key | Default | Meaning |
| --- | --- | --- |
| `release_requires_asbuilt` | not set (the same as `false`) | `true`: a harness is released only when its as-built records are complete and no recorded length is out of tolerance, or the person releasing gives a written reason |

While it is `true`, `release` is blocked with `asbuilt_incomplete` while the harness has no as-built records or the values the sheet asks of it are not all recorded (the *needed values* of [as-built results](models/asbuilt.md): serial number, who built and inspected it, the lot of each part, every cut length, the crimp tool of every crimped pin, the result and the measured value of every test), and with `asbuilt_length_out` while a recorded cut or strip length is out of the tolerance the project sets (`asbuilt_cut_tolerance_mm`, `asbuilt_strip_tolerance_mm`, above; without a tolerance no length is ever out). A test value out of its limit is shown by the as-built report but is not part of this gate. `release DIR HARNESS --accept-asbuilt REASON` releases anyway: the reason (at least 10 characters) is added to the comment of the release in the change log and the baseline, with what was open at that time, like `--accept-placeholders`. A release does not freeze the as-built records in this step: they can be recorded and changed after it, and the gate looks at the records as they are when you release. In the editor the release window says what is open and asks for **Reason for releasing without complete as-built records (at least 10 characters)**; the reason is kept exactly as `--accept-asbuilt` keeps it. The editor has no control to switch the setting on or off: `harness-design-studio settings DIR --set naming.release_requires_asbuilt=true` (or `=false`). A value that is not `true` or `false` is an error of the check (`config/naming.json: release_requires_asbuilt must be true or false.`, rule `config-invalid`) and the gate stays off. Setting it does not make the harness plans out of date; `naming.json` is not frozen by a release.

### The review checklist (since 4.3.0)

What a reviewer of the project checks before a harness is released, in the order they go through it (design of 4.3.0, `docs/ait/DESIGN_4.3_REVIEW_VIEW.md`, part A). The tool invents no review content (D-11): the key is not set in a new project, an example or a template, and the tool ships no point.

| Key | Default | Meaning |
| --- | --- | --- |
| `review_checklist` | not set: the project has no checklist | a list of points; a point is one line of text; its number is its place in the list (1 to N) |

Example: `"review_checklist": ["harness-design-studio check DIR prints no error.", "Wire list, pinouts and BOM agree with the drawing."]`. A point is 1 to 300 characters long (the spaces around it do not count) and has no line break; the same point is there once (`Wire list` and ` wire list ` are the same point); a list has at most 100 points. Not set, `null` or `[]`: the project has no checklist. A value that is not valid is an error of the check (`config/naming.json: review_checklist must be a list of points, each one line of 1 to 300 characters, each once, at most 100.`, rule `config-invalid`, which, as any refused value, stops every release), and the project has no checklist until it is corrected. The list is the start of the review view of 4.3.0: the points of the Review page and the Review sheet, and which were ticked at a release; in this version no screen and no written file shows them yet.

`harness-design-studio config DIR --review-checklist FILE` sets it from a text or Markdown file (UTF-8, at most 64 KiB): when the file has list items (lines that start with `- [ ] `, `- [x] `, `- `, `* `, `+ ` or a number and `. `), each list item is a point and every other line is skipped (headings, a line such as *Project: ____*); else each line that is not empty and does not start with `#` is a point. The list mark, `**` and backticks are taken away; nothing else of the text changes. The template `design-review-checklist.md` that `harness-design-studio templates FOLDER` copies is such a file: it gives 26 points, the 9 of *If you use the ECSS profiles* among them; take out what does not apply to your project. The command prints the number of points and the list hash (`list 1a2b3c4d`: the first 8 hexadecimal characters of the SHA-256 of the list as canonical JSON, which names the list, because `naming.json` is not frozen by a release), and refuses a file whose points the check refuses, with the same text, or a file that has no point. `--review-checklist none` takes the key out, so the file is as it was before. `harness-design-studio settings DIR --set 'naming.review_checklist=["One point.", "Another point."]'` writes it as JSON. It is not on the hand-over list, so `config DIR` and its exit code do not change. Changing it does not make the harness plans out of date (generation does not read it), but it is part of the design, so the outputs are out of date until the next export. The key is new in `config/naming.json` only: the project format stays 4, and a 4.2 tool reads a project that has it, keeps it on save and says nothing about it.

### Signal names name the far device (since 4.4.0)

Whether a pin or port name that names a device of the project belongs to the interface or the connection to that device (design of 4.4.0, `docs/ait/DESIGN_4.4_NAMES_PORTS.md`, part A and B; assumption A-FAR-DEVICE). Off unless a project switches it on, and then every name is read as in 4.3.0.

| Key | Default | Meaning |
| --- | --- | --- |
| `far_device_names` | `false` | `true`: a name that names a device (`TTC1_TX+`, `TTC1_PPS`) belongs to that device's interface or connection |

How a name names a device: it is `D<sep>rest` or `rest<sep>D`, with D the ID of a device of the project (compared exactly, with case; the name of a device is not read), sep one of `_`, `.` and `-` (the separators of ports) and rest not empty; a port name also names D when it is D itself (port `TTC1`). When several IDs fit, the longest wins (`OBC1-R_TX` names `OBC1-R`, not `OBC1`); a name that names two devices (`TTC1_TX_TTC2`) names neither, and a note says so. While it is `true`, Generate gives an interface on a fixed pinout the port named after the device at its other end (`TTC2_TX+` … for the interface to TTC2) before the port it held before and before the first free port in name order, and never a port named after another device; the pairing of a connection reads the other device's name off a pin name (`TTC2_TX` on OBC1 is `TX` in a link to TTC2) and leaves out the pins that name a third device; a pin that names its own device is read by its whole name. The independent verifier checks the ports (`port_far_device`), and *Settings > Project* has the check box *Signal names name the far device*; the walk is in [`user-manual/generate-harnesses.md`](user-manual/generate-harnesses.md#ports-named-after-the-far-device-since-440).

`harness-design-studio config DIR --far-device-names on` writes `true` and `--far-device-names off` takes the key out again, so a project that tried it and went back has its file back byte for byte; `harness-design-studio settings DIR --set naming.far_device_names=true` writes it too. Generate reads it: switching it on (or setting it to another value) makes the harness plans out of date until the next `generate`. It is not on the hand-over list, so `config DIR` and its exit code do not change. A value that is not `true` or `false` is an error of the check (`config/naming.json: far_device_names must be true or false.`, rule `config-invalid`) and the setting stays off. The key is new in `config/naming.json` only: the project format stays 4, and a 4.3 tool reads a project that has it, keeps it on save and says nothing about it (its `settings --set` refuses the key).

### The team's signal names (since 4.4.0)

A team's own signal name and the signal name of an interface type it stands for (design of 4.4.0, part C). The tool ships no name (D-11): the key is not set in a new project, an example or a template.

| Key | Default | Meaning |
| --- | --- | --- |
| `signal_map` | not set: the project has no map | a table of a team name to the signal name of an interface type |

Example: `"signal_map": {"TXP": "TX+", "TXN": "TX-", "RXP": "RX+", "RXN": "RX-", "CAN_H": "CANH"}`. Each name is 1 to 200 characters long and is a valid signal name; no name maps to itself (`{"TX+": "TX+"}`); no signal name is also a team name, so there are no chains (`{"A": "B", "B": "C"}`); a table has at most 1000 entries. It does not ask that a signal name is one of the project's interface types: types change. Not set, `null` or `{}`: the project has no map. A value that is not valid is an error of the check (`config/naming.json: signal_map must be a table of a team's signal name to the signal name of an interface type, each 1 to 200 characters, no name mapped to itself and no signal name that is also a team name.`, rule `config-invalid`), and the project has no map until it is corrected.

What it does: `import-pinout` and `import-netlist` write the type's name for a team's name, the whole name (`TXP` becomes `TX+`) and also inside a port (`TTC1_TXP` becomes `TTC1_TX+`, `TXP.TTC1` becomes `TX+.TTC1`, the port and the separator kept); a name that can be read in two ways (`TXP_RXN`) is not renamed. `import-netlist --signal-map` keeps reading whole names and wins per name. Nothing else reads the map: not Generate, the rules, the verifier, the pairing of a connection or the library imports. Each import lists and records what it renamed ([`IMPORTS.md`](IMPORTS.md)); *Settings > Project* has a section *Signal map*.

`harness-design-studio config DIR --signal-map FILE` sets it from a file that `import-netlist --signal-map FILE` reads: a CSV of two columns (team name, signal name) with an optional heading row whose first cell is `net`, `name`, `kicad`, `from` or `net name`, or a JSON object of text to text (a file ending in `.json`). The template `signal-map.csv` that `harness-design-studio templates FOLDER` copies is such a file. The command prints `Signal map: 6 name(s) in config/naming.json.`, and refuses a table the check refuses, with the same text, or a file with no pair. `--signal-map none` takes the key out, so the file is as it was before. `harness-design-studio settings DIR --set 'naming.signal_map={"TXP": "TX+"}'` writes it as JSON. It is not on the hand-over list, so `config DIR` and its exit code do not change. Changing it does not make the harness plans out of date (generation does not read it), but it is part of the design, so the outputs are out of date until the next export. The key is new in `config/naming.json` only: the project format stays 4, and a 4.3 tool reads a project that has it, keeps it on save and says nothing about it.

## `titleblock.json`
| Key | Meaning |
| --- | --- |
| `fields` | which title block fields appear, in order: `project`, `harness_id`, `title`, `version`, `date`, `author`, `checker`, `approver`, `sheet`, `status`. None is mandatory (leave `sheet` out to hide the sheet number). A name that is not in this list, a name twice, or an entry that is not text is a configuration error; the default fields are drawn until it is fixed. Empty or missing means the default: `project`, `harness_id`, `title`, `version`, `status`, `sheet` |

## `model.json`

Optional, and absent from a new project: a project that does not have it behaves exactly as before. It holds the choices that were built into the program before version 1.12 and are now settings, each with **the value the program used then as its default**, so setting nothing changes nothing. The page that lists what is in force for a project is `harness-design-studio settings DIR` (see [see what the tool assumes](user-manual/see-what-the-tool-assumes.md)). The file is not an engineering value that needs review: it ships with `"placeholder": false` when you create it.

| Key | Default | Meaning |
| --- | --- | --- |
| `return_path_categories` | `["power", "ground"]` | the interface categories whose wires count the current going out **and** coming back in the voltage drop (assumption A-ROUND-TRIP) |
| `return_path_conductors` | 2 | the conductors the drop of such a wire counts: a whole number 1 to 4 |
| `single_path_conductors` | 1 | the conductors the drop of every other wire counts: a whole number 1 to 4 |
| `service_loops_per_wire` | 2 | the service loops added to the length of a generated wire, one at each end, each as long as `service_loop_m` (assumption A-SERVICE-LOOP): a whole number 0 to 4 |
| `bundle_basis` | `all_wires` | how many wires the bundle factor K is looked up for: `all_wires` (every wire of the harness), `loaded_wires` (only wires with a current) or `busiest_segment` (the most wires of any segment of the wire's own path); assumption A-BUNDLE-ALL |
| `length_model` | `path_plus_loops` | `path_plus_loops` (the path plus the service loops) or `path_loops_allowance_twist` (that plus `cut_allowance_m` and the take-up of twisting) |
| `length_reference` | `rear` | where a routing segment that ends at a cable connector is measured to (format 5, since 5.0.0): `rear` (where the wires leave the body or backshell, the meaning of every length of formats 1 to 4) or `face` (the mating face; the depth of the connector part and of each backshell on it, `depth_mm` of the library, is taken off each wire). A cable connector may say otherwise (*Lengths measured to*, `length_to`); assumption A-LENGTH-TO |
| `cut_allowance_m` | 0 | metres added to every generated wire by the length model `path_loops_allowance_twist`: 0 to 10 |
| `twist_takeup_fraction` | 0 | the extra length of a wire of a twisted construction (`twisted_pair`, `twisted_shielded_pair`, `quad`, `twinax`) as a fraction of its length, in the length model `path_loops_allowance_twist`: 0 to 0.5 |
| `drop_model` | `dc_solid` | `dc_solid` (the resistivity as given) or `dc_at_ambient` (the resistivity corrected to `derating.max_ambient_temperature_c`); assumption A-DC-SOLID |
| `resistivity_temperature_coefficient` | 0.00393 | 1/K, for `dc_at_ambient`: 0 to 0.01 (the usual value for annealed copper) |
| `resistivity_reference_temperature_c` | 20 | degC, for `dc_at_ambient`: the temperature `generation.conductor_resistivity_ohm_m` is valid at: -100 to 200 |
| `mass_model` | `connectors_and_wires` | `connectors_and_wires` or `full_bom` (every part of the bill of materials, with the mass of contacts and accessories where the library has it); assumption A-MASS-SCOPE |
| `pin_allocation_categories` | `["power", "ground"]` | the interface categories allocated first, in this order, and counted as the power group for the gap to the signal pins |
| `pin_fit_strategy` | `first_fit` | which free run of pins a group of signals takes on a device connector: `first_fit` (from pin 1 up), `last_fit` (from the last pin down, power at the end, the signals below it) or `spread` (a free pin between one interface and the next when there is room, else first fit); assumption A-PIN-FIRST-FIT |
| `connector_choice` | `first_free` | which connector the tool takes for an interface when nobody picked one, in two tiers (since 2.1.0, D-237): first the free connectors of the device that carry the type; only when there is none, the connectors with a fixed pinout that have a free complete port of the type (A-PORTS). Each tier is put in this order: `first_free` (the first one, in ID order), `fewest_spare_pins` (best fit: of those with enough pins, the one with the fewest pins left over; on a shared connector the pins of the other interfaces count as used) or `most_spare_pins` (the one with the most left over); assumption A-CONNECTOR-CHOICE |
| `label_format` | `standard` | the text on the labels of wires and cable connectors: `standard` (ID, name, far end, EMC class), `compact` (ID and far end; a connector `ID mates DEVICE-CONNECTOR`), `descriptive` (with the interface of the wire and the device of a connector) `custom` (the two templates below) or `harness_device_connector` (since 4.1.0: a connector `HARNESS:DEVICE:NAME` of the device connector, `W001:MTQ1:J01`, without the label of the connector; a wire the standard text). A new project is written with `harness_device_connector` (`new`, the blank template, the editor's *New project*, `create_project`); a file that names no format is read as `standard`, so an existing project keeps its labels. A 4.0.x tool refuses the value (`config_invalid`); assumption A-LABEL-FORMAT |
| `label_wire_template` | not set | for `label_format` `custom`: text with the places `{harness}`, `{wire}`, `{signal}`, `{name}`, `{interface}`, `{emc}`, `{end}` (A or B), `{from}` (this end, connector and pin) and `{to}` (the far end), at most 200 characters; `{{` and `}}` are braces; a place that does not exist is an error that names it; not set: the standard text |
| `label_connector_template` | not set | for `label_format` `custom`: text with the places `{harness}`, `{connector}`, `{name}`, `{mates}`, `{device}` and `{mates_name}` (the name of the device connector, `J01`; since 4.1.0); the same rules; not set: the standard text |
| `readiness_blocking` | the first four checks of the build workbook | the names of the checks of the build workbook whose open items mean *Ready to build: no*; the others are notes |
| `bom_wire_allowance_fraction` | 0 | the fraction of the wire metres added to every wire part in the bill of materials (cut allowance, waste): 0 to 1; 0 adds nothing, as before; assumption A-BOM-NO-ALLOWANCE |
| `bom_contact_spare_fraction` | 0 | the fraction of the contacts used that is added as spares, for each harness and contact part, rounded up to a whole contact: 0 to 1; 0 adds none, as before; assumption A-BOM-CONTACTS |

A key that is not in this table is an error that names it, so a typo is not silent. The same tables and ranges are in `core/settings.py`, from which `settings` and the explanations (`explain`) read; a test checks that every key of every file is described there and here.

## Optional values from the supplied standards (D-131)

None of these is set by default. `harness-design-studio config DIR --apply-profile ecss-q-st-30-11c` (and `ecss-e-st-20-07c`) fills the ones that are still unset and keeps what you set; each value cites the requirement it comes from in the command output and in `src/harness_design_studio/core/standard_profiles.py`. A file the profile changes is set to `"placeholder": true` again, even if you had reviewed it before, because the new values are not reviewed; set it back to `false` after your review. A rule that needs one of these values or a part rating stays silent without it, and the rule `unchecked-config` says what was not checked.

### `derating.json`, additional keys
| Key | Meaning | Source (requirement ID) |
| --- | --- | --- |
| `connector_voltage_factor_withstand` | working voltage as a fraction of the connector's dielectric withstanding voltage (0.25) | ECSS-Q-ST-30-11_0140051 |
| `connector_voltage_factor_rated` | working voltage as a fraction of the rated voltage (0.75); the lower of the two limits applies | ECSS-Q-ST-30-11_0140051 |
| `connector_temperature_margin_c` | degrees below the maximum rating (30) | ECSS-Q-ST-30-11_0140051 |
| `rf_power_factor` | RF power as a fraction of the rating (0.75); recorded, no rule yet (no RF power on interfaces) | ECSS-Q-ST-30-11_0140058 |
| `wire_voltage_factor` | working voltage as a fraction of the wire's rated voltage (0.5) | ECSS-Q-ST-30-11_0140213 |
| `wire_temperature_margin_c` | degrees below the manufacturer's maximum for the wire surface (50); only the ambient part is checked (`max_ambient_temperature_c`), self-heating needs a thermal analysis | ECSS-Q-ST-30-11_0140213 |
| `bundle_factor_by_count` | table: number of wires to factor K (above 0, at most 1, not rising with the count). A bundle uses the next listed count; replaces `bundle_derating` in sizing and in the rules `current-over-wire` and `bundle-current`, which use one limit (the ampacity times K times `temperature_derating`; `bundle-current` takes an unset `temperature_derating` as 1). The single wire current is your `ampacity_a_by_awg`. | ECSS-Q-ST-30-11_0140218 |
| `partial_load_factor` | table L for partly loaded bundles; recorded, not applied (the report says so) | ECSS-Q-ST-30-11_0140220 |
| `max_mating_cycles` | mating cycles a connector may be used for (50) | ECSS-Q-ST-30-11_0140056 |

### `generation.json`, additional key
`power_return_gap_pins`: unassigned contacts left between the supply and the return pin of a power interface (1). Default (unset): they sit side by side, as before. ECSS-Q-ST-30-11_0140052.

### `emc.json`, additional keys
| Key | Meaning |
| --- | --- |
| `shield_bonding` | `both_ends_backshell`: every shield must be bonded at both ends through a 360 degree backshell (ECSS-E-ST-20-07_0080041, 0080042) |
| `same_class_one_bundle` | `true`: interfaces of one EMC class between two devices should run in one harness (ECSS-E-ST-20-07_0080035) |

### Part ratings used by the rules (keys of `ratings` in the parts library)
`rated_voltage_v`, `dielectric_withstand_v`, `max_temp_c`, `mating_cycles` (connectors and wires as stated above), and for the rule `shield-parts` `conductive_finish` (connector parts) and `shield_insulated` (wire parts), each 1 for yes. A part without the rating the rule needs is listed under *not checked*. The part fields `manufacturer` and `specification` are used by the rules `connector-manufacturer` and `wire-specification`.

Next: [`PLACEHOLDERS.md`](PLACEHOLDERS.md), [fill in engineering values](user-manual/fill-in-engineering-values.md).

## The settings of the harness plans

The file `harness_plan.json` is optional, and absent from a new project (format 3, since 3.0.0). It holds three settings of the harness plans (`export --harness-plan`):

| Key | Default | Meaning |
| --- | --- | --- |
| `colour_rule` | `wire` | where the colour of a wire in the plan comes from: `wire` (the colour of the wire) or `pin_code` (a colour code by pin, from `colour_codes`) |
| `colour_codes` | none | the colour codes by pin, which the rule `pin_code` uses: each code has a name, the connector parts that it applies to (a part in one code only) and a colour for each pin (at most 500 pins) |
| `notes` | none | lines of text for the sheet *Notes* of each plan |

Set them with `harness-design-studio settings DIR --set harness_plan.KEY=VALUE`, or in the app on **Settings > All settings**. `check` reports a key or a value that it does not know. The file format is in [`FILE_FORMAT.md`](FILE_FORMAT.md#format-3-versions-and-the-fields-of-the-harness-plan-300).

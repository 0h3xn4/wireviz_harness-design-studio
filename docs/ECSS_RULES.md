# ECSS rules

This page lists each design rule of Harness Design Studio (the design rule check, DRC). To run the rules, type `harness-design-studio drc <file.yml> --config <dir>`, or click **Check** in the Workbench.

The rules serve requirements of these standards:

- ECSS-Q-ST-30-11C (requirement IDs that start with `ECSS-Q-ST-30-11_`).
- ECSS-E-ST-20-07C (requirement IDs that start with `ECSS-E-ST-20-07_`).
- ESCC 3901 (requirement ID `ESCC3901-4.4`).

Some rules serve no requirement ID. They are good practice for electrical design. Their requirement column shows `—`.

The worksheet [Family-group codes](FAMILY_GROUPS.md) maps the family-group codes of ECSS-Q-ST-30-11C to the part classes of `parts.json`.

> **Important.** Harness Design Studio makes no claim of compliance with a standard. The rules help a person to find problems. A person must check each design.

## Contents

- [How the rules work](#how-the-rules-work)
- [The rules](#the-rules)
- [Checks that are never done by the tool](#checks-that-are-never-done-by-the-tool)
- [The opt-in profile](#the-opt-in-profile)

## How the rules work

- A rule reads the WireViz harness, the sidecar `<harness>.meta.yaml` and the `config/` folder. The format of the sidecar and the config files is in [Sidecar and config format](META_FORMAT.md).
- A rule never uses a default for an engineering value. When a value is missing, not correct, or in a placeholder file, the rule says nothing about it. The report lists the rule under **Not checked**, with the reason. Silence in the findings is not a pass.
- Each finding has a severity: `error` or `warning`.
- An open error makes `harness-design-studio drc` stop with exit code `1`. Warnings and not-checked rules do not change the exit code.
- Each finding has a target: a wire `W1:1`, a pin `J1:3`, a pair `C1:1+C1:2`, a connector `J1`, a cable `C1`, a part ID, or two roles `power+signal`.
- **Waivers.** A person can accept a warning with a waiver in the sidecar: the rule ID, the target and a written reason. A waiver cannot accept an error. The column *Waivable* shows this.
- Each rule has a status in the JSON report: `pass` (it ran and found nothing), `fail` (an open finding) or `not_checked` (some or all of it could not run).

## The rules

The rules are in the order of the report.

| Rule ID | Requirement ID(s) | Severity | What it checks | Data it needs | Waivable |
| --- | --- | --- | --- | --- | --- |
| `mate-mismatch` | ECSS-Q-ST-30-11_0140054 | error | Two connectors that plug into each other do not fit: both have the same gender, the pin counts are different, or a part is not the `mates_with` part of the other. | Mates: a WireViz mate (`-->`, `==>`) or a sidecar `mates_connector` that names a connector of the same harness. Gender: WireViz `subtype` `male` or `female`. Optional: `part_id` and `parts.json` `mates_with`. A mate outside the harness is not checked. | no |
| `pair-untwisted` | — | warning | Two wires join the same two connectors and carry the two signals of a pair (names that differ only by the endings `+` and `-`, `P` and `N`, or `H` and `L`), but have no common twisted group. | Signal names (WireViz `pinlabels`). Sidecar `twisted_group` of the wires. | yes |
| `signal-unshielded` | — | warning | A wire carries a signal that must have a shield, but its cable has no shield. | `emc.json` `shielded_signals`. Signal names. WireViz `shield` of the cable. | yes |
| `level-conflict` | — | error | A net (wires joined at pins and splices) or a pin mate joins two signal levels that the project keeps apart. | `segregation.json` `level_pairs_to_separate`. Sidecar pin `level`. | no |
| `wire-direction` | — | error (warning when a direction comes from a signal name) | A net joins two outputs, or only inputs. A direction that the sidecar states is a fact: a conflict of stated directions is an error. Where a pin states no direction, a transmit or receive word in its signal name (TX, RX, TXD, RXD, DOUT, DIN, MOSI, MISO, SDO, SDI) gives the direction: a conflict that comes from such a name is a warning. | Sidecar pin `direction`, or signal names. | only the warning |
| `current-over-contact` | ECSS-Q-ST-30-11_0140050 | error | The current at a pin is more than the contact rating multiplied by the derating factor. | Sidecar pin `current_a`. Sidecar `contact_part` (or the connector `part_id`). `parts.json` rating `contact_current_a` (or the rating that `contact_rating_key` names). `derating.json` `contact_current_factor`. | no |
| `current-over-wire` | ECSS-Q-ST-30-11_0140217 | error | The current of a wire is more than its ampacity multiplied by the bundle factor and the temperature factor. The current of a wire is the largest `current_a` at its two ends. | Sidecar pin `current_a`. WireViz `gauge` of the cable. `derating.json`: `ampacity_a_by_awg` or `ampacity_a_by_mm2`, `temperature_derating`, and `bundle_factor_by_count` (K for the number of wires in the harness) or `bundle_derating`. | no |
| `shield-wrong-end` | ECSS-E-ST-20-07_0080041, ECSS-E-ST-20-07_0080042 | warning | The shield ends of a shielded cable are not the ends that the grounding concept gives. | WireViz `shield` of the cable. Sidecar `shield_end_a` and `shield_end_b` of its wires (the wires must agree). `emc.json` `shield_end_a` and `shield_end_b`. | yes |
| `category-mixed` | ECSS-E-ST-20-07_0080034 | warning | The harness holds wired pins with two roles that the project keeps apart (for example power and signal). | `segregation.json` `category_pairs_to_separate`. Sidecar pin `role`. | yes |
| `emc-mixed` | ECSS-E-ST-20-07_0080034 | warning | EMC classes that must stay apart in one harness. This rule is always *not checked*: a WireViz harness and its sidecar hold no EMC class for each wire. | — | yes |
| `connector-lookalike` | ECSS-Q-ST-30-11_0140054 | warning | Two or more connectors plug into the same device and are identical (same part, type, gender and pin count). They could be plugged into the wrong place. | Sidecar `mates_device` and `part_id`. WireViz `type`, `subtype` and `pins`. | yes |
| `part-unapproved` | ESCC3901-4.4 | warning | A part that the harness uses is not in `parts.json`, has no approval status, is not `approved`, or is marked `unverified`. | Sidecar `part_id` (connector, wire) and `contact_part`. `parts.json` `approval` and `unverified`. | yes |
| `connector-voltage` | ECSS-Q-ST-30-11_0140051, ECSS-Q-ST-30-11_0140058 | error | The working voltage of a pin is more than the connector allows after derating: the lower of the withstand voltage multiplied by its factor and the rated voltage multiplied by its factor. | Sidecar pin `level` as a plain voltage (for example `28V`). Connector `part_id`. `parts.json` ratings `dielectric_withstand_v` and/or `rated_voltage_v`. `derating.json` `connector_voltage_factor_withstand` and/or `connector_voltage_factor_rated`. | no |
| `wire-voltage` | ECSS-Q-ST-30-11_0140213 | error | The working voltage of a wire is more than its rated voltage multiplied by the derating factor. The voltage of a wire is the highest plain voltage at its two ends. | Sidecar pin `level`. Wire `part_id`. `parts.json` rating `rated_voltage_v`. `derating.json` `wire_voltage_factor`. | no |
| `temperature-margin` | ECSS-Q-ST-30-11_0140051, ECSS-Q-ST-30-11_0140213 | error | The highest ambient temperature is above the maximum rated temperature of a connector or wire part less the margin. Self-heating of the conductor is not included. | Connector and wire `part_id`. `parts.json` rating `max_temp_c`. `derating.json` `max_ambient_temperature_c`, `connector_temperature_margin_c`, `wire_temperature_margin_c`. | no |
| `mating-cycles` | ECSS-Q-ST-30-11_0140056, ECSS-Q-ST-30-11_0140061 | warning | A connector is rated for fewer mating cycles than the programme may use. The real number of matings is a record that people keep; the tool does not count it. | Sidecar `max_mating_cycles`, or `part_id` and `parts.json` rating `mating_cycles`. `derating.json` `max_mating_cycles`. | yes |
| `connector-manufacturer` | ECSS-Q-ST-30-11_0140055 | warning | A connector and its mate come from different manufacturers. | Mates (as for `mate-mismatch`). Manufacturer: sidecar `manufacturer`, else WireViz `manufacturer`, else the `manufacturer` of the part in `parts.json`. | yes |
| `wire-specification` | ESCC3901-4.4 | warning | An approved wire part cites no specification. | Wire `part_id`. `parts.json` `approval` and `specification`. | yes |
| `shield-bonding` | ECSS-E-ST-20-07_0080041, ECSS-E-ST-20-07_0080042 | warning | A shield is not bonded at both ends through the connector body or backshell (`backshell_360` at both ends). | `emc.json` `shield_bonding` set to `both_ends_backshell`. WireViz `shield`. Sidecar `shield_end_a` and `shield_end_b`. | yes |
| `shield-parts` | ECSS-E-ST-20-07_0080039, ECSS-E-ST-20-07_0080040 | warning | A connector part has no conductive finish, or a wire part in a shielded cable has no insulating sheath over the shield. | `emc.json` `shield_bonding`. Connector and wire `part_id`. `parts.json` ratings `conductive_finish` and `shield_insulated` (1 for yes, 0 for no). | yes |
| `emc-class-split` | ECSS-E-ST-20-07_0080035 | warning | Wires of one EMC class are spread over several bundles. This rule is always *not checked*: it compares all harnesses between two units, and Harness Design Studio checks one harness at a time. | — | yes |
| `power-return-adjacent` | ECSS-Q-ST-30-11_0140052 | warning | Two named pins with the role `power`, `return` or `ground` and different signals have fewer unassigned contacts between them than the gap. When the sidecar gives the `rows` of the connector and both pins are in rows, the rule reads the face: along a row (the shorter way round a ring) it counts the unassigned contacts between them; in rows next to each other, two neighbours (the rows centred on each other, the pin straight across and the diagonal pins) have no contact between them. Pins in two rings are not checked. In all other cases the order is the order of the pin list, and without `rows` the neighbours across the rows are not checked. | `segregation.json` `power_return_gap_pins`. Sidecar pin `role`. Sidecar connector `rows`. Signal names. | yes |
| `bundle-current` | ECSS-Q-ST-30-11_0140217, ECSS-Q-ST-30-11_0140218 | error | The current of a wire is more than its ampacity multiplied by K for a bundle of all the wires of the harness and by the temperature factor. The factor L for partially loaded bundles (Table 6-42) is not applied: the check is the conservative one. | Sidecar pin `current_a`. WireViz `gauge`. `derating.json` `bundle_factor_by_count`, `temperature_derating`, and `ampacity_a_by_awg` or `ampacity_a_by_mm2`. | no |
| `link-direction` | — | error (warning when a direction comes from a signal name) | A WireViz pin mate (`-->`) pairs two outputs or two inputs. A whole-connector mate (`==>`) pairs no pins and is not checked. | WireViz pin mates. Sidecar pin `direction`, or signal names (as for `wire-direction`). | only the warning |

## Checks that are never done by the tool

These items need an analysis or data outside the tool. The report always lists them under **Not checked**.

| ID | Requirement ID(s) | What is not checked |
| --- | --- | --- |
| `thermal-analysis` | ECSS-Q-ST-30-11_0140215, ECSS-Q-ST-30-11_0140221 | The wire surface temperature under load. It needs a thermal analysis (ECSS-Q-ST-30-11C 6.32.4 b, c). |
| `bundle-separation` | ECSS-E-ST-20-07_0080036 | The separation of bundles of different categories (5 cm or a metallic screen), the DC resistance of shield and housing bonds, and individual shields on external cables. The harness holds no routing geometry and no measurements (ECSS-E-ST-20-07C 4.2.13.1 c, 4.2.13.2 a, d, e). |
| `multipactor` | ECSS-Q-ST-30-11_0140060 | The RF power and the 6 dB margin before multipactor. It needs an RF analysis (ECSS-Q-ST-30-11C 6.12.3 b). |

The rules `emc-mixed` and `emc-class-split` are also always *not checked* (see the table above).

## The opt-in profile

Harness Design Studio has one standard profile: `ecss-q-st-30-11c`. It holds values that ECSS-Q-ST-30-11C states. Harness Design Studio never applies it automatically.

To write the profile into a config folder:

```
harness-design-studio config config --apply-profile ecss-q-st-30-11c
```

In the Workbench, use **Design > Config and parts…** and click **Write ECSS profile**.

What the profile does:

- It writes a value only where the key is missing or `null`. It keeps each value that a person set, also when that value is different from the standard. The command lists each kept value.
- It records the requirement ID of each value under `_sources`.
- It marks each file that gets a value with `"placeholder": true`. The rules do not use these values until a person reviews them.
- It writes no ampacity table, no ambient temperature, no shield concept and no parts. You must supply them.

After you review the files, type:

```
harness-design-studio config config --apply-profile ecss-q-st-30-11c --reviewed
```

This sets `"placeholder": false` in the profile files that exist and hold values. It writes no value.

The values of the profile:

| File | Key | Value | Requirement ID | Source in the standard |
| --- | --- | --- | --- | --- |
| `derating.json` | `contact_current_factor` | 0.5 | ECSS-Q-ST-30-11_0140051 | Table 6-10: current 50 % |
| `derating.json` | `connector_voltage_factor_withstand` | 0.25 | ECSS-Q-ST-30-11_0140051 | Table 6-10: working voltage 25 % of the dielectric withstanding voltage |
| `derating.json` | `connector_voltage_factor_rated` | 0.75 | ECSS-Q-ST-30-11_0140051 | Table 6-10: working voltage 75 % of the rated voltage, whichever is lower |
| `derating.json` | `connector_temperature_margin_c` | 30 | ECSS-Q-ST-30-11_0140051 | Table 6-10: maximum operating temperature 30 °C below the maximum rating |
| `derating.json` | `rf_power_factor` | 0.75 | ECSS-Q-ST-30-11_0140058 | Table 6-11: RF power 75 % |
| `derating.json` | `wire_voltage_factor` | 0.5 | ECSS-Q-ST-30-11_0140213 | 6.32.4 a.1: voltage 50 % |
| `derating.json` | `wire_temperature_margin_c` | 50 | ECSS-Q-ST-30-11_0140213 | 6.32.4 a.2: wire surface temperature 50 °C below the maximum |
| `derating.json` | `bundle_factor_by_count` | the table below | ECSS-Q-ST-30-11_0140218 | Table 6-41: K for a full bundle; n wires use the next listed count |
| `derating.json` | `partial_load_factor` | `below_25_percent`: 1.2, `25_to_50_percent`: 1.1, `above_50_percent`: 1 | ECSS-Q-ST-30-11_0140220 | Table 6-42: L for partially loaded bundles (not applied automatically) |
| `derating.json` | `max_mating_cycles` | 50 | ECSS-Q-ST-30-11_0140056 | 6.11.3 e and 6.12.3 c: at most 50 mating and de-mating cycles |
| `segregation.json` | `power_return_gap_pins` | 1 | ECSS-Q-ST-30-11_0140052 | 6.11.3 a: power and return separated by at least one unassigned contact |

`bundle_factor_by_count` (Table 6-41). For a number of wires that is not in the table, the rule uses the next larger count. A bundle of more than 300 wires is not checked.

| Wires | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 15 | 25 | 50 | 100 | 200 | 300 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| K | 1 | 0.9 | 0.81 | 0.76 | 0.71 | 0.66 | 0.62 | 0.6 | 0.59 | 0.57 | 0.49 | 0.4 | 0.29 | 0.21 | 0.15 | 0.12 |

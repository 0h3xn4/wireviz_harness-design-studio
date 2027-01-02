# Family-group codes and part classes

ECSS-Q-ST-30-11C Rev.2 gives each derating table for a set of *family-group codes*. A family-group code names a family of parts, for example `02-05`. This worksheet maps the codes that the standard names to the part classes that you write as `category` in `config/parts.json`.

The worksheet states only what the standard says. The standard does not say which connector style is in which code. That is in a document that is not part of this repository. A parts engineer must fill in the last column for the parts of a project.

> **Important.** Harness Design Studio does not read family-group codes. The rules do not read the `category` of a part either (only the part pickers of the Workbench use it, to offer connector, wire and shield parts). The rules apply the factors of the config folder to every connector part and every wire part. This is conservative when a part is in the family of the table. It is not justified when a part is outside it.
>
> The `families` of `parts.json` are something else: connector families that give a contact rating (for example `Micro-D (MIL-DTL-83513)`), matched by part number. They are not the family-group codes of this worksheet.

## The worksheet

| Part class (`category`) | Family-group codes in the standard | Requirement ID(s) | What the standard states | What the tool does | Family-group code of your part |
| --- | --- | --- | --- | --- | --- |
| `connector` (not RF) | 02-01, 02-02, 02-03, 02-07, 02-09 | ECSS-Q-ST-30-11_0140050, ECSS-Q-ST-30-11_0140051 | Table 6-10 applies to these five codes. It gives the derating of the contact current, the working voltage and the temperature. | `current-over-contact`, `connector-voltage` and `temperature-margin` use the Table 6-10 values of `derating.json` for every connector part. | to fill in |
| `connector` (RF) | 02-05 | ECSS-Q-ST-30-11_0140058 | Table 6-11 applies to RF connectors. It gives the derating of the RF power and of the working voltage. | `connector-voltage` serves this requirement. No rule uses `rf_power_factor`. The multipactor margin is never checked (`multipactor`). | to fill in |
| `contact` | none | ECSS-Q-ST-30-11_0140055 | The standard gives no family-group code for contacts. | `current-over-contact` reads the rating of the contact part (the sidecar `contact_part`, else the connector `part_id`), else of a matching entry of `families` in `parts.json` (see [Contact ratings by connector family](META_FORMAT.md#contact-ratings-by-connector-family)). `connector-manufacturer` serves this requirement. | to fill in |
| `wire` | 13-01 to 13-03 | ECSS-Q-ST-30-11_0140213 | 6.32.4 a gives the same two rules to the three codes: voltage 50 %, and the wire surface temperature 50 °C below the maximum. | `wire-voltage` and `temperature-margin` use these values of `derating.json` for every wire part. | to fill in |
| Other parts (backshell, sleeving, label, splice) | none | — | Clauses 6.11, 6.12 and 6.32 name no derating table for these parts. | No rule. | to fill in |

## How to use the worksheet

1. Find the family-group code of each part of your project in the document that defines the codes.
2. Write the code in the last column of a copy of this worksheet.
3. When a connector style is outside the codes of Table 6-10 and Table 6-11, write *outside the standard*. The derating rules then give a conservative result for that part. Review each finding of the part.
4. Keep the filled worksheet with the design review records of the project.

The requirement IDs are those of the rules in [ECSS rules](ECSS_RULES.md). The values of the tables are in [the opt-in profile](ECSS_RULES.md#the-opt-in-profile).

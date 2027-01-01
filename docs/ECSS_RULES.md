# ECSS rules

This page lists each design rule of Harness Design Studio (the design rule check, DRC). To run the rules, type `harness-design-studio drc <file.yml> --config <dir>`, or click **Check** in the Workbench.

The rules serve requirements of these standards:

- ECSS-Q-ST-30-11C (requirement IDs that start with `ECSS-Q-ST-30-11_`).
- ECSS-E-ST-20-07C (requirement IDs that start with `ECSS-E-ST-20-07_`).
- ESCC 3901 (requirement ID `ESCC3901-4.4`).

The rules `splice-undefined` and `shield-splice-count` serve paragraphs of the workmanship standard NASA-STD-8739.4A (with Change 2). They name the paragraph in their reason, not in the requirement column. See [Workmanship references](GETTING_STARTED.md#give-the-bench-its-workmanship-references).

Some rules serve no requirement ID. Their requirement column shows `—`, and [Requirement IDs of the rules](#requirement-ids-of-the-rules) gives the reason for each of them.

The worksheet [Family-group codes](FAMILY_GROUPS.md) maps the family-group codes of ECSS-Q-ST-30-11C to the part classes of `parts.json`.

> **Important.** Harness Design Studio makes no claim of compliance with a standard. The rules help a person to find problems. A person must check each design.

## Contents

- [How the rules work](#how-the-rules-work)
- [The rules](#the-rules)
- [How to fix a finding](#how-to-fix-a-finding)
- [Requirement IDs of the rules](#requirement-ids-of-the-rules)
- [Checks that are never done by the tool](#checks-that-are-never-done-by-the-tool)
- [The opt-in profile](#the-opt-in-profile)

## How the rules work

- A rule reads the WireViz harness, the sidecar `<harness>.meta.yaml` and the `config/` folder. The format of the sidecar and the config files is in [Sidecar and config format](META_FORMAT.md).
- A rule never uses a default for an engineering value. When a value is missing, not correct, or in a placeholder file, the rule says nothing about it. The report lists the rule under **Not checked**, with the reason. Silence in the findings is not a pass.
- Each finding has a severity: `error` or `warning`.
- An open error makes `harness-design-studio drc` stop with exit code `1`. Warnings and not-checked rules do not change the exit code.
- Each finding has a target: a wire `W1:1`, a pin `J1:3`, a pair `C1:1+C1:2`, a connector `J1`, two mated connectors `J1+P1`, a cable `C1`, a shield end `C1:s/a`, a part ID, or two roles or classes `power+signal`.
- **Waivers.** A person can accept a warning with a waiver in the sidecar: the rule ID, the target and a written reason. A waiver cannot accept an error. The column *Waivable* shows this. A waiver should also record the text of the finding it accepts (`finding`), who accepted it (`waived_by`) and the day (`waived_on`). When the text of the finding is not the same any more (for example a new pin without a level on a connector whose finding was waived), the waiver has no effect: the finding is open again, and the report lists the waiver as changed since it was waived. A waiver without `finding` still covers any finding of its rule on its target; the report says so for each finding it waives. See [waivers](META_FORMAT.md#waivers).
- **Groups.** The report lists the errors first, then the warnings of the design rules, then the warnings of the review of the plan data. More than 5 warnings of one rule and one part or connector are one line of the text report and one closed row of the Check window, with the count and the first targets; the JSON report keeps each finding and lists the groups (`groups`, with all targets). `part-generic` groups its findings by the generic part, `pigtail-colour` by the pigtail connector, every other rule as a whole. A waiver still names one finding (its rule and target).
- Each rule has a status in the JSON report: `pass` (it ran and found nothing), `fail` (an open finding) or `not_checked` (some or all of it could not run).

## The rules

The rules are in the order of the report.

| Rule ID | Requirement ID(s) | Severity | What it checks | Data it needs | Waivable |
| --- | --- | --- | --- | --- | --- |
| `pin-shared` | — | warning | More than one wire end lands on one pin of a connector (the shield of a cable counts too). The finding names the pin and the wires. A splice is left out: it joins wires by design. A pin that the sidecar marks as shared by design (`shared: true`) is left out too, for example one pin wired to two pins of another device. | WireViz connections. Sidecar pin `shared`. | yes |
| `pin-shared-mark` | — | warning | A pin has the sidecar mark `shared: true`, but fewer than two wire ends land on it: the mark is stale. A pin of a connector without wires counts too. | Sidecar pin `shared`. WireViz connections. | yes |
| `mate-mismatch` | ECSS-Q-ST-30-11_0140054 | error | Two connectors that plug into each other do not fit: both have the same gender, the pin counts are different, or a part is not the `mates_with` part of the other. | Mates: a WireViz mate (`-->`, `==>`) or a sidecar `mates_connector` that names a connector of the same harness. Gender: WireViz `subtype` `male` or `female`. Optional: `part_id` and `parts.json` `mates_with`. A mate outside the harness is not checked. | no |
| `pair-untwisted` | — | warning | Two wires join the same two connectors and carry the two signals of a pair (names that differ only by the endings `+` and `-`, `P` and `N`, or `H` and `L`), but have no common twisted group. | Signal names (WireViz `pinlabels`). Sidecar `twisted_group` of the wires. | yes |
| `signal-unshielded` | — | warning | A wire carries a signal that must have a shield, but its cable has no shield. | `emc.json` `shielded_signals`. Signal names. WireViz `shield` of the cable. | yes |
| `level-conflict` | — | error | A net (wires joined at pins and splices) or a pin mate joins two signal levels that the project keeps apart. A pin level is one of the levels of a pair when it is the same word (case and outer spaces left out) or the same plain DC voltage: `+28 V`, `28VDC` and `28 Vdc` are all `28V`; `-15V` is not `15V`. A level that is neither a word of the pairs nor a plain voltage (for example `3V3`, `±15V`, `28 Volt`) is not compared, and the report lists its pins as not checked. | `segregation.json` `level_pairs_to_separate`. Sidecar pin `level`. | no |
| `power-return-short` | — | error | A net (wires joined at pins, splices and solder joints) joins a pin of role `power` with a pin of role `return`, `ground` or `signal_ground` (case and outer spaces left out): a short of the supply, or a wire moved to the neighbouring pin behind a joint. Only the roles that the sidecar states count; a role that `naming.json` `role_map` shows in the Workbench is not read. Without a wired pin of role `power` the rule is listed as not checked. A box connector that looks like a solder joint but is not marked as one (see `joint-unmarked`) stops its nets at its pins, so the rule lists it as not checked rather than pass. | Sidecar pin `role`. WireViz connections. | no |
| `joint-unmarked` | — | warning | A box connector looks like a solder joint but has no sidecar `joint`: its WireViz `type` or `subtype` names a solder joint or a splice (case left out), or its pins are all `IN<n>` and `OUT<n>` with at least one of each. The rules then take it for a box connector: `power-return-short` and `wire-direction` do not join its pins into one net, and the plan puts it on an end. One finding for each such connector. Mark it with `joint: true` (Inspector: **Treat as solder joint**), or write `joint: false` for a connector that only looks like one. | WireViz `type`, `subtype` and `pins` of the connector. Sidecar `joint`. | yes |
| `wire-direction` | — | error (warning when a direction comes from a signal name) | A net joins two outputs, or only inputs. A passive pin (sidecar `direction: passive`, a contact of a switch or of a loop) never drives: it is no output, and a net with a passive pin is never "only inputs", so an output and a passive pin, or two passive pins, on one net are no finding. A direction that the sidecar states is a fact: a conflict of stated directions is an error. Where a pin states no direction, a transmit or receive word in its signal name (TX, RX, TXD, RXD, DOUT, DIN, MOSI, MISO, SDO, SDI) gives the direction: a conflict that comes from such a name is a warning. A name that carries the name of another device of the harness (`PL_TX` on the OBC, when a connector mates `PL`) gives no direction: it says whose line it is, not which way it goes. Two outputs count as one when they are pins of one box connector with the same signal name (two contacts of one supply wired in parallel), and a net with a pin of role `return`, `ground` or `signal_ground` is not judged for two outputs: a return collects the returns of many loads (a return joint). Two different outputs (two names, or two connectors) on one net stay an error. | Sidecar pin `direction` and `role`, or signal names. | only the warning |
| `wire-signal-mismatch` | — | warning | A wire joins two pins that both have a signal name, and the names are not the same and not the two ends of one line (`UART_TX` and `UART_RX`, `DOUT` and `DIN`; the words of `wire-direction`). Case and separators are ignored; `+` and `P`, `-` and `N` are the same ending, and a line-end word with one more letter is the word and an ending (`TXA` is `TX` `A`). The line ends, endings and prefixes of a reviewed `naming.json` count too (`RS422_TXA` and `RX_P` with `["A", "P"]` in `same_endings` and `RS422` in `prefixes`). A prefix of `prefixes` (also one that `devices` gives for a device) is taken off one end or off both ends, so `RS422_TX` and `UART_RX` are the two ends of one line when the team lists both `RS422` and `UART`; without prefixes in `naming.json` nothing is taken off. So does the name of the far device in a pin name (`PL_TX` and `TX` when the connector mates `PL`), as in **Connect by signal names**. When `naming.json` could pair the two names, the message says what to add (endings, a prefix of one name, or a prefix of each name); it never offers endings that make the two lines of a pair the same. Otherwise the message names the keys of `naming.json` that pair two names (`line_ends`, `same_endings`, `prefixes`, `devices`) and asks to check the wire for a crossed pair or a shifted row. It finds a crossed pair, a neighbouring pin or a pasted row shifted by one. A wire with an end that has no signal name is listed as not checked. A net through a splice or a solder joint is judged as a whole: the names of all its box pins must be one line (one name, or the two ends of one line, compared as above, also through a third pin); otherwise one finding on the first splice or joint of the net lists the names and their pins. A net through a splice with a box pin that has no name is listed as not checked. | Signal names (WireViz `pinlabels`). WireViz connections. | yes |
| `wire-end-open` | — | warning | A wire (not a shield) has an end on no connector: a flying lead, or an end that is not wired yet. The rules `wire-direction` and `current-unbalanced` list each net with an open end, or with fewer than two pins at its ends, as not checked. | WireViz connections. | yes |
| `current-over-contact` | ECSS-Q-ST-30-11_0140050 | error (warning above the derated limit only) | The current at a pin is more than the rating of its contact: an error. The current is more than the derated limit (the rating multiplied by `contact_current_factor`) but not more than the rating: a warning (caution). The rating is the one of the contact part in `parts.json`; when that part has none, it is the one of the first connector family of `parts.json` that matches the pin (`families`: patterns on the contact part, the WireViz `mpn`, the WireViz `type` or the part ID). The finding names the pin, the current, the rating, the factor and where the rating comes from (`part CT-EX-01` or `family Micro-D (MIL-DTL-83513)`). Without a factor the rating alone is checked, and the report lists the derating as not checked. A pin with no rating from a part or a family is listed as not checked. | Sidecar pin `current_a`. Sidecar `contact_part` (or the connector `part_id`). `parts.json` rating `contact_current_a` (or the rating that `contact_rating_key` names) of the part, or of a family (`families`). `derating.json` `contact_current_factor` for the warning. | only the warning |
| `current-over-wire` | ECSS-Q-ST-30-11_0140217 | error | The current of a wire is more than its ampacity multiplied by the bundle factor and the temperature factor. The current of a wire is the largest `current_a` at its two ends. | Sidecar pin `current_a`. WireViz `gauge` of the cable. `derating.json`: `ampacity_a_by_awg` or `ampacity_a_by_mm2`, `temperature_derating`, and `bundle_factor_by_count` (K for the number of wires in the harness) or `bundle_derating`. | no |
| `voltage-drop` | — | error | The voltage drop over a wire is more than the limit. The drop is the current of the wire (the largest `current_a` at its two ends) multiplied by the resistance of its wire part and by its length. The arithmetic is exact: a drop at the limit passes. Each wire is judged alone: the drop over the wire that carries the current back is not added, and the report says so. | Sidecar pin `current_a`. Sidecar wire `part_id`. `parts.json` rating `resistance_ohm_per_km`. WireViz `length` and `length_unit` of the cable (`m`, `cm`, `mm`, `km`, `in`, `ft`). `derating.json` `max_voltage_drop_v`. | no |
| `current-unbalanced` | — | warning | The pin currents at the ends of a net (wires joined at pins and splices) do not add up: the largest is not the sum of the others. The arithmetic is exact. A net in which a pin at an end states no current is not worked out, and the report lists it as not checked. | Sidecar pin `current_a`. | yes |
| `shield-wrong-end` | ECSS-E-ST-20-07_0080041, ECSS-E-ST-20-07_0080042 | warning | The shield ends of a shielded cable are not the ends that the grounding concept gives. | WireViz `shield` of the cable. Sidecar `shield_end_a` and `shield_end_b` of its wires (the wires must agree). `emc.json` `shield_end_a` and `shield_end_b`. | yes |
| `shield-place-not-stated` | — | warning | A shield end of kind `pigtail` has no pin: the sidecar does not say where the pigtail lands. The target is the shield end, `C1:s/a` (the `from` end) or `C1:s/b`. | WireViz `shield`. Sidecar `shield_end_a`, `shield_end_b`, `shield_pin_a` and `shield_pin_b` of the wires of the cable (they must agree). | yes |
| `shield-pin-missing` | — | warning | The pin of a shield end (`shield_pin_a` or `shield_pin_b`) is not a pin of the connector at that end. An end at no connector or at more than one connector is not checked. | As for `shield-place-not-stated`. WireViz connections and `pins`. | yes |
| `shield-pin-wired` | — | warning | A wire ends on the pin of a shield end as well. The shield of the cable itself and the shields of other cables do not count. | As for `shield-pin-missing`. | yes |
| `category-mixed` | ECSS-E-ST-20-07_0080034 | warning | The harness holds wired pins with two roles that the project keeps apart (for example power and signal). | `segregation.json` `category_pairs_to_separate`. Sidecar pin `role`. | yes |
| `emc-mixed` | ECSS-E-ST-20-07_0080034 | warning | EMC classes that must stay apart in one harness: the harness holds wires of the two classes of a pair. The rule is opt-in: when no wire has an EMC class, it is *not checked*. Wires without a class are left out, and the report says so. | Sidecar wire `emc_class`. `emc.json` `conflicting_class_pairs`. | yes |
| `connector-lookalike` | ECSS-Q-ST-30-11_0140054 | warning | Two or more connectors plug into the same device and are identical (same part, type, gender and pin count). They could be plugged into the wrong place. | Sidecar `mates_device` and `part_id`. WireViz `type`, `subtype` and `pins`. | yes |
| `part-unapproved` | ESCC3901-4.4 | warning | A part that the harness uses is not in `parts.json`, has no approval status, is not `approved`, or is marked `unverified`. Also a connector or wire whose sidecar `part_id` has a record in `parts.json` with another `part_number` than the WireViz `mpn` of the item: the BOM and the Production sheet name two different parts (one finding per connector, and per cable for its wires; the finding says what the BOM number is in `parts.json`; a cable with several wires, or one wire and a shield (a coax), and one `mpn` is not compared: its `mpn` names the cable). A part number typed without a part ID is judged by `part-number-unapproved`. | Sidecar `part_id` (connector, wire) and `contact_part`. `parts.json` `approval`, `unverified` and `part_number`. WireViz `mpn` of an item with a `part_id`. | yes |
| `part-number-unapproved` | ESCC3901-4.4 | warning | A connector or wire that has no `part_id` and names its part only by a WireViz `mpn` (a manufacturer part number typed in **Replace…**, `parts replace`): it is judged by the records of `parts.json` with that `part_number` (or that part ID), and is a finding when no such record is an approved part, or when there is none (`Part number INV-DS09S-X is used (6 place(s): ...) with no part ID and is in no record of config/parts.json: ...`); the `mpn` of a cable with several wires names the cable and is not judged (HF9-04). Also the BOM number of an item whose `part_id` names another part number (see `part-unapproved`): a BOM part that is not approved, or in no record, is a finding of its own, so that a waiver of the two-part finding does not waive it (CHK-A02). Unlike `part-unapproved`, this rule blocks no release, unless the team lists it in `plan.json` `release_blockers`. Without `parts.json`, or with no typed part number, it says nothing. | WireViz `mpn` of the connector, of a one-wire cable without a shield, or the element of the wire in a bundle. Sidecar `part_id`. `parts.json` `approval`, `unverified` and `part_number`. | yes |
| `depth-missing` | — | warning | The lengths at a connector are measured to its face (`length_to: face`), but the sidecar gives no `depth_mm`. The tool never guesses a depth. A connector with wires and no `length_to` is listed as not checked. | Sidecar connector `length_to` and `depth_mm`. | yes |
| `termination-unknown` | — | warning | A pin states a termination (sidecar `termination`) that the project does not know: not the shipped `crimp` or `solder` and not in `config/types.json` (`terminations`). It is a typing mistake or an old name, and the harness plan cannot tell whether the pin is crimped. One finding for each connector and termination. A pin without a termination is not judged (the plan asks for it). See [Your own types](BLOCKS_FORMAT.md#your-own-types). | Sidecar pin `termination`. `config/types.json`. | yes |
| `splice-undefined` | — | warning | A splice or a joint has no termination type: the sidecar `termination` of its first pin (a crimp splice, a solder joint or a termination of the project) is not given. The heading of its block on the plan then reads `termination: to fill in`. It serves NASA-STD-8739.4A 7.2.38 (a splice is fully defined on the drawing, with its type and its location; the plan asks for the location on the sheet *Workmanship*). | Sidecar pin `termination` of the splice or joint. | yes |
| `joint-wire-count` | — | warning | More wire ends (shields too) end on one splice or joint than `config/workmanship.json` `max_wires_per_joint` allows. The finding names the wires. Without the value (no file, a placeholder file, no key) the rule is not checked; a harness without a splice or joint is not listed. No profile sets this value: NASA-STD-8739.4A gives no general count of wires in a splice. | WireViz connections. Sidecar `joint`. `workmanship.json` `max_wires_per_joint`. | yes |
| `shield-splice-count` | — | warning | More cable shields end on one splice or joint than `config/workmanship.json` `max_shield_wires_per_splice` allows; the drain wire (a wire, not a shield) is not counted. It serves NASA-STD-8739.4A 11.3.2 (group grounding of shields: at most four conductors and a drain wire in one splice; the profile `nasa-std-8739.4a` writes 4). Without the value the rule is not checked; a harness without a shield on a splice is not listed. | WireViz connections (the shields, `s`). `workmanship.json` `max_shield_wires_per_splice`. | yes |
| `pdf-text-size` | — | warning | The smallest text of the WireViz drawing on the PDF for print (`export --pdf`) is below the team limit `config/plan.json` `pdf_min_text_mm`: on the paper of the PDF that the same export writes (`--paper`, the paper of the Export window), else (**Check**, `drc`, an export without `--pdf`) on the default paper A3. The finding names the paper. The rule has WireViz draw the harness as the export does (Graphviz, a moment on a large harness). The finding gives the text on that paper (two decimals when one would round it up to the limit: `1.96 mm`), names the larger papers (A2, A1, A0) that reach the limit and suggests grouping the wires that run between the same two connectors into one cable or bundle. Without the value (no file, a placeholder file, no key) the rule is not checked; no height is built in. A harness without wires is not listed. | WireViz drawing (the PNG and its smallest font). `plan.json` `pdf_min_text_mm`. | yes |
| `connector-check-stale` | — | warning | The check record of a connector (`checked_by`, `checked_on`, `checked_sha256`) is not complete, or its hash is not the hash of the connector now: something that the check covers changed. See [The check of a connector](META_FORMAT.md#the-check-of-a-connector). Without a check record, the rule is not checked. | Sidecar connector check record. The `.yml` and the sidecar data that the hash covers. | yes |
| `library-drift` | — | warning | A connector whose sidecar names its library entry (`library`) differs from that entry now: the part, the pins, a pin label or pin data that the entry gives, a part field or an interface field. One finding for each connector lists what differs and, with the sidecar `library_hash`, which side changed: the library, this harness or both. An entry that the library no longer has is a finding too. Without a connector that names an entry, or without a library folder in `library.json`, the rule is not checked. See [Library drift](META_FORMAT.md#library-drift). | Sidecar connector `library` and `library_hash`, part fields, interface fields and pin data. WireViz `type`, `subtype`, `pn`, `mpn`, `manufacturer`, `pins` and `pinlabels`. The library entry in the folder of `library.json`. | yes |
| `interface-tie` | — | error | A harness that names the interfaces of the block diagram it implements (sidecar `harness.implements`) is not their harness: an id that the block diagram `system.blocks.yaml` of its folder does not have, no connector that mates one of the two blocks (`mates_device`), a harness kind that is not a model of both blocks (a link between two flight blocks), or another harness of the folder of the same kind that implements it too. A harness without a kind is a warning. One finding for each interface and problem. Without `implements`, or for a harness that is not saved, the rule is not checked. See [Implements](META_FORMAT.md#implements). | Sidecar `harness.implements`, `harness.kind`, connector `mates_device`. The block diagram of the folder. The `implements` and `kind` of the sidecars of the other harnesses of the folder. | only the warning |
| `box-connector-shared` | — | warning | A connector of the harness names a box connector (`mates_device` and `mates_connector`) that a connector of another harness of the folder names too, and both harnesses are of the same kind: a box connector takes one plug, so only one of them can be mated. One finding for each such connector names the other harnesses and their connectors. An FM and an EM harness are for two units. Only kinds that take a box connector alone count: by default the models of the project (`FM`, `EM`, a model of `config/types.json`); a test harness of a kind that is no model (`TVAC`) replaces the flight harness on the bench, so it is not counted and the rule passes for it. A team changes that with `alone_on_box` on a kind in `config/types.json` (**Types of the project…**, *Takes a box connector alone*): `true` on its *Bench* kind counts the bench harnesses, `false` on a model stops counting it (roadmap R141); a kind with its own `false` is then reported as not checked with the reason, and the box connectors that another harness of that kind names too, never as passed (HF9-03). A box connector of a block without models of the block diagram of the folder (EGSE, GSE, facility) is not counted. A harness without a kind, without a box connector or not saved is not checked. No pin, wire or value is judged. `blocks verify` and **Check** on the System tab give the same warning once for each box connector. | Sidecar connector `mates_device` and `mates_connector`, `harness.kind` of each harness of the folder. `config/types.json` `models` and `alone_on_box`. The block types of `system.blocks.yaml`. | yes |
| `box-connector-unknown` | — | warning | A connector of the harness names a device it mates (`mates_device`) that is no block of the block diagram of the folder, or a box connector (`mates_connector`) that the library device of that block (its `library`, else the device of its name, in the library folder of `config/library.json`) does not have. A name that differs from a block or a connector of the device only in case is named as a question (`pcdu is no block of the block diagram (did you mean PCDU?)`, `the library device PCDU has no connector j2 (did you mean PCDU J2?)`), never taken as the same, so `box-connector-shared` and the Mate sheet do not compare it with nothing. A harness that is not saved, in a folder without a block diagram, or without `mates_device` is not checked. A device that is no block is a finding for a harness of the project (it implements a link, or another connector mates a block); a loose harness of the folder that mates no block is only told about a case slip; without a library or a device of that name, the connector is not compared. `blocks verify` gives `not-in-diagram` and `port-not-on-device` for the same slips (HF5-06). | Sidecar connector `mates_device` and `mates_connector`. The blocks of `system.blocks.yaml` and their `library`. The device files of the library of `config/library.json`. | yes |
| `interface-shield-missing` | — | warning | The harness builds a link of the block diagram of its folder whose interface type (`config/types.json`) has `shield`, tied by id (`harness.implements`) or, without that list, by the interface name of a connector at one of the two blocks. Its wires between the two blocks are the nets, through splices, between the connectors that mate each block and carry the link (those with its name, else those that carry no other planned interface of the block; a connector to another harness, `mates_harness`, stands for the far block of a chain). `shield: overall`: each cable that carries such a wire has a shield (one warning for each cable without one, naming the link and its wires). `shield: pairs`: the link has twisted groups (sidecar `twisted_group`) and each of them runs in a shielded cable (one warning for each cable of a group without a shield; one warning on the interface id when no wire of the link is twisted). WireViz has no shield per pair inside a cable, so a team that wants each pair shielded on its own draws each pair as a cable of its own; a wire outside a group (a ground) is not judged. A cable that carries two such links gets one warning that names both. No interface type ships with a shield, so a project without the key lists the rule as not checked (*No interface type of the project asks for a shield*); a harness that is not saved, in a folder without a block diagram, or with no wire between the two blocks yet is not checked either. The names of the types are the team's own: the rule reads only the key (roadmap R145). | `shield` of the interface types in `config/types.json`. The interfaces of `system.blocks.yaml`. Sidecar `harness.implements`, connector `mates_device`, `mates_harness` and `interface`, wire `twisted_group`. WireViz `shield` of the cables. | yes |
| `part-number-missing` | — | warning | A connector (not a splice) or a cable has no part number: no WireViz `pn` or `mpn`, and no sidecar `part_id`. A cable also passes when each of its wires has a sidecar `part_id`. This rule is new: `part-unapproved` checks only the parts that the harness names, `connector-manufacturer` compares the manufacturers of two mating halves, and `wire-specification` checks approved wire parts. None of them finds an item with no part number. | WireViz `pn` and `mpn` of the connector or cable. Sidecar `part_id` of the connector and of the wires. | yes |
| `part-generic` | — | warning | A connector, a cable or the wires of a cable use a generic part of the reviewed `parts.json`: a default of the team's materials list that stands in until the actual part is chosen (`generic: true`, or no part number with `generic_without_part_number: true`). The part is found by the sidecar `part_id` (of the connector, of each wire), the WireViz `pn` (a part ID) or the WireViz `mpn` (the part number of a generic part). One finding for each connector and cable; the wires of one cable are named in one finding. Without a reviewed `parts.json` the rule is not checked; without a generic part it passes. It does not block a release, unless `plan.json` `release_blockers` lists it. Replace the part with **Design > Parts of the project…** or `parts replace`. | Sidecar `part_id` (connector, wire). WireViz `pn` and `mpn`. `parts.json` `generic`, `part_number`, `generic_without_part_number`. | yes |
| `level-missing` | — | warning | A pin with a wire (not a shield, not a splice) has no `level` in the sidecar. One finding for each connector names its pins. The rule `level-conflict` cannot compare such a pin. The severity is a warning: the report has no severity below a warning. | WireViz connections. Sidecar pin `level`. | yes |
| `wire-colour` | — | warning | The pin signal at an end of a wire matches a pattern of `colours.json` `signal_colours`, but the WireViz colour of the wire is not in the list of that pattern (or the wire has no colour). A wire on a pin of a pigtail connector is left to `pigtail-colour`, unless the connector's leads are spliced to the harness wires (sidecar `pigtail_splice: true`). When the signals match more than one pattern, the colour must be in the list of each. One finding for each wire. Without `colours.json`, with a placeholder file or with no `signal_colours`, the rule is not checked: the tool has no built-in colour code. See [colours.json](META_FORMAT.md#coloursjson). | `colours.json` `signal_colours`. Signal names (WireViz `pinlabels`). WireViz `colors` or `color_code` of the cable. | yes |
| `pigtail-colour` | — | warning | A wire on a pin of a connector with a pigtail colour code (sidecar `pigtail`) has another colour than the code gives that pin: pin *n* (the pin name read as a whole number) takes colour *n* of the code. The finding names the wire, the connector and pin, the colour found, the colour of the code (also in words) and the code. A wire between two pigtail connectors whose codes ask for two colours is one finding that names both. A connector that names a code the project does not have is a finding of its own. A pin whose name is no whole number, or whose number the code does not reach, is listed as not checked. An end on a connector whose leads are spliced to the harness wires (sidecar `pigtail_splice: true`) is not compared: the plan prints the lead colour and the wire colour is free; `pigtail_splice` without `pigtail` is a finding. See [Pigtail colour codes](META_FORMAT.md#pigtail-colour-codes). | Sidecar `connectors.<c>.pigtail` and `pigtail_splice`. `config/types.json` `colour_codes` (the shipped `MIL-STD-681`). WireViz `colors` of the cable. | yes |
| `plan-ends` | — | warning | The near and the far end of the harness (the two ends of the harness sheet of the plan and of the connection overview) cannot be told from the wiring: an odd ring of connectors on splices, a connector both on an input and on an output of a solder joint, or a sidecar `plan_side` that the wiring contradicts. The connectors on the `IN` pins of a solder joint are near and those on its `OUT` pins far; a wire between two connectors and a splice put connectors on opposite ends. One finding for each joint, splice or wire where the split fails; a place whose connectors all have a `plan_side` is decided by the person. *Start here* of the plan says it too (*Near and far ends not clear*). See [Near and far ends](META_FORMAT.md#near-and-far-ends). | WireViz connections and pin names of the joints. Sidecar `connectors.<c>.plan_side` and `joint`. | yes |
| `part-unused` | — | warning | A connector or cable is in the `.yml`, but no connection set uses it. WireViz leaves it out of the drawing and the BOM, so no other rule and no output sees it. A connector or cable that serves as a template (`X.J1`, `X.`) is not reported. | The `connectors`, `cables` and `connections` of the `.yml` as written. | yes |
| `length-missing` | — | warning | A cable has no length, or a length of 0 or less. The BOM then orders 0 m (or less) of it, and the cut list has no length to cut. | WireViz `length` and `length_unit` of the cable. | yes |
| `gauge-unit-missing` | — | warning | The gauge of a cable in the `.yml` is a number with no unit and no `gauge_unit` (`gauge: 24`). WireViz reads it as mm², also when AWG is meant. The Workbench and the wire list import refuse a gauge without a unit; this rule finds one in a file written by hand. | The `gauge` and `gauge_unit` of the cable in the `.yml` as written (or of its template). | yes |
| `yaml-reads-as` | — | warning | A word of the `.yml` or of its sidecar, written without quotes where a name is meant, that YAML (1.1, as WireViz reads it) reads as something else: a pin label `NO` (normally open) is false and gone, `ON` is true (the pin 1), the pin `010` is the octal number 8, `1:20` is 80, a version `1.10` is 1.1. Judged: connector and cable names, pin labels, pins and loops of a connector, wire labels, the names, pins and wire numbers of the connection sets, the texts of each part that the BOM lists (`pn`, `mpn`, `spn`, `manufacturer`, `supplier`, `type`, `subtype`, `notes`, `description` of a connector, a cable, their `additional_components` and the lines of `additional_bom_items`: a part number `0123` is 83 in the BOM), the keys of the sidecar and its text fields (a part ID, a level, an ICD version) and the own fields of the harness (`harness.fields`, except a field of the kind number). A value where a number is meant (a length, a gauge, a quantity, a current) is not judged; a plain decimal number such as `01` (pin 1) is no finding. A pin `08` or `09` is: YAML reads it as a text while `07` is the number 7, so a connection to the pin 8 finds no pin (write `8`). One finding for each word, with the file, line and column and how to write it; the target is the connector or cable of the place, else the file. The Workbench offers *Quote them* when it opens such a file (roadmap R167). | The `.yml` and the sidecar as written. | yes |
| `wireviz-warning` | — | warning | WireViz warned about the harness while reading it: it ignores a `gauge_unit` or `length_unit` that contradicts the unit written with the value, or it does not know a colour code and draws it in its default colour, or a connector or cable of the `.yml` is in no connection set (the rule `part-unused` names it too). One finding for each warning, in WireViz's own words, also when WireViz prints it over two lines; the target is the cable or connector it names (the harness when one warning names several), or `colour <code>`. | The warnings that WireViz prints for the `.yml`, and its own colour lookup for each colour code. | yes |
| `text-not-drawable` | — | error | A text of a connector or cable of the `.yml` holds an `&`, `<` or `>` that Graphviz reads as markup: its name, type, subtype, manufacturer, part numbers, notes, pins, pin labels, wire labels or accessories (`Smith & Sons`, `D-sub <9>`, `keep > 5 mm`). WireViz puts these texts into the drawing without escaping them, so neither upstream WireViz nor the Preview and Export can draw the harness. One finding for each text, naming the connector or cable, the field and the character. A link `<a href=...>text</a>` (WireViz takes it out of the drawing), the Graphviz text tags (`<b>`, `<i>`, `<u>`, `<o>`, `<s>`, `<sub>`, `<sup>`, `<font>`, closed in order, and `<br/>`) and a character reference (`&amp;`, `&#38;`, `&nbsp;`) still draw and are no finding. The parts list items (`additional_bom_items`) are not drawn and not read. The Workbench refuses such a text when it is typed. | The texts of the connectors and cables of the `.yml` as written. | no |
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
| `link-unpaired` | — | warning | A pin with a signal name, on a connector that has WireViz pin mates (`-->`), is not in a pin mate. A pin with the role `spare` is left out. | WireViz pin mates and `pinlabels`. Sidecar pin `role`. | yes |
| `link-direction` | — | error (warning when a direction comes from a signal name) | A WireViz pin mate (`-->`) pairs two outputs or two inputs. A whole-connector mate (`==>`) pairs no pins and is not checked. | WireViz pin mates. Sidecar pin `direction`, or signal names (as for `wire-direction`). | only the warning |
| `link-signal-mismatch` | — | warning | A WireViz pin mate pairs a pin with a signal name and a pin without one, or two names that are not the same and not the two ends of one line (`UART_TX` and `UART_RX`, `DOUT` and `DIN`; the words of `wire-direction`). The names are compared as `wire-signal-mismatch` compares them. A whole-connector mate (`==>`) is not checked. | WireViz pin mates and `pinlabels`. | yes |
| `link-power-return` | — | warning | The pin mates of two connectors pair a pin of role `power` but no pin of role `return` or `ground`. Two power pins whose signals are the two ends of a pair (`HTR+` and `HTR-`) are a loop with their own return. Without a role on a mated pin, the mate is not checked. | WireViz pin mates. Sidecar pin `role`. Signal names. | yes |
| `req-unknown` | — | warning | A harness, connector or wire names a requirement ID in the sidecar (`reqs`) that `config/requirements.csv` does not list: a typing error, or a requirement that was withdrawn or renamed. One finding for each item lists its unknown IDs. Without an item that names a requirement, or without `config/requirements.csv`, the rule is not checked; a file that cannot be read is listed as not checked with the line. See [Requirement IDs](META_FORMAT.md#requirement-ids). | Sidecar `reqs` of the harness, the connectors and the wires. `config/requirements.csv`. | yes |

## How to fix a finding

The tool never changes the harness to fix a finding. This table tells a person what to change by hand. The text report and the JSON report give the same text for each finding (`fix`), and the Workbench check window shows it for the selected finding.

| Rule ID | How to fix |
| --- | --- |
| `pin-shared` | Move one wire to a spare pin, or join the wires in a splice; waive the warning with a reason if the design needs it. |
| `pin-shared-mark` | Remove shared from the pin in the sidecar, or add the wires that the design shares on the pin. |
| `mate-mismatch` | Choose the mating part: the opposite gender (WireViz subtype), the same pin count and the part that parts.json gives as mates_with. |
| `pair-untwisted` | Twist the two wires together: give them the same twisted_group in the sidecar, or use a twisted pair. |
| `signal-unshielded` | Put the wire into a cable with a shield (WireViz shield), or take the signal off emc.json shielded_signals if it needs no shield. |
| `level-conflict` | Move the wire or the mate to a pin of a level that fits, or correct the level of the pin in the sidecar. |
| `power-return-short` | Move the wire to the pin of the right role, or correct the role of the pin in the sidecar (pins.<connector>.<pin>.role). |
| `joint-unmarked` | Mark the connector as a solder joint (sidecar joint: true; Inspector: Treat as solder joint), or set joint: false in the sidecar when it really is a connector; waive the warning with a reason otherwise. |
| `wire-direction` | Move the wire to a pin that fits, or correct the direction of the pin in the sidecar (passive for a contact of a switch or a loop, which never drives). |
| `wire-signal-mismatch` | Move the wire to the pin with the matching signal, or rename a signal so that the two names are the same or the two ends of one line (TX and RX); when the two devices write names in two styles (TXA and RX_P), add their endings and prefixes to config/naming.json; waive the warning with a reason when the two devices name the line differently. |
| `wire-end-open` | Connect the end to a pin, a splice or a ferrule (a connector of style simple); waive the warning with a reason for a flying lead. |
| `current-over-contact` | Use a contact with a higher current rating, or split the load over more pins. When the rating is surprising, check where it comes from (the part or the family named in the finding) in `parts.json`. A warning (above the derated limit, not above the rating) can be waived with a reason. |
| `current-over-wire` | Choose a larger gauge, or lower the current. |
| `voltage-drop` | Choose a larger gauge or a wire part with a lower resistance, or make the wire shorter. |
| `current-unbalanced` | Correct current_a of the pins of the net in the sidecar, so that one end carries the sum of the others. |
| `shield-wrong-end` | Terminate the shield as the grounding concept (emc.json) says, and set shield_end_a and shield_end_b of the cable in the sidecar to match. |
| `shield-place-not-stated` | Enter in the sidecar the pin on which the pigtail lands (shield_pin_a or shield_pin_b), or change the shield end. |
| `shield-pin-missing` | Correct shield_pin_a or shield_pin_b in the sidecar, or add the pin to the connector in the .yml. |
| `shield-pin-wired` | Land the shield on a free pin, or move the wire; waive the warning with a reason if the design joins them. |
| `category-mixed` | Put the pins of the two roles into separate harnesses. |
| `emc-mixed` | Put the wires of the two EMC classes into separate harnesses. |
| `connector-lookalike` | Use a different keying, insert or part on one of the connectors. |
| `part-unapproved` | Approve the part in parts.json, or choose an approved part. When the part ID and the part number name two parts, replace the part again (Design > Parts of the project…) or correct the part ID. |
| `part-number-unapproved` | Add the part to parts.json with its approval and pick it by its part ID (Design > Parts of the project…), or correct the part number. The rule blocks a release only when plan.json lists it in release_blockers. |
| `depth-missing` | Enter depth_mm of the connector in the sidecar (from its data sheet), or set length_to to rear if the lengths are measured to the rear. |
| `termination-unknown` | Correct the termination of the pin in the sidecar, or add it to the project (Design > Types of the project…, or config/types.json terminations). |
| `splice-undefined` | Give the splice or joint its termination (Inspector: Termination of the splice, or the sidecar termination of its pin), for example crimp or solder. |
| `joint-wire-count` | Split the splice or joint into two, or move wires to another one; waive the warning with a reason when the process allows it. |
| `shield-splice-count` | Ground the shields over two splices, each with its own drain wire; waive the warning with a reason when the process allows it. |
| `pdf-text-size` | Print on a larger paper (export --pdf --paper A1 or A0, or the paper in the Export window), or group the wires that run between the same two connectors into one cable or bundle so that WireViz draws them as one block; waive the warning with a reason when the team prints the harness on a larger paper. |
| `connector-check-stale` | Check the connector against its ICD again. Then record your name, the day and the hash that 'harness-design-studio drc FILE --connector-hash ID' prints in the sidecar. |
| `library-drift` | When the library changed, take the library version with 'harness-design-studio library update FILE CONNECTOR' (or Update from library in the library window). When the connector was changed here on purpose, save it to the library (Save to library under the entry name) or waive the warning with a reason; the update asks first (--force) and would undo the edit. The harness's own pin labels and pin data, where the entry gives none, are not an edit: the update keeps them. |
| `interface-tie` | Add the missing end connector (with mates_device), set the harness kind, or correct harness.implements (Inspector: Implements; block diagram: Implement in open harness). |
| `box-connector-shared` | Pick a free box connector of the device (Inspector: Mates connector), or set the right kind when the harnesses are for different units. When the harnesses are mated one at a time on purpose, waive the warning with the reason, or untick Takes a box connector alone for the kind when all its harnesses are mated that way. |
| `box-connector-unknown` | Correct mates_device or mates_connector (Inspector: Mates device, Mates connector), or add the block or the connector of the device. |
| `interface-shield-missing` | Use a shielded cable for the wires of the link (Inspector: cable Shield), twist its pairs (twisted_group), or waive the warning with the reason when the link is shielded another way (an overall braid of the bundle). The team sets what a type needs in Types of the project (Shield it must have). |
| `part-number-missing` | Enter the part number: pn or mpn of the connector or cable in the .yml, or part_id in the sidecar (of the connector, or of each wire of the cable). |
| `part-generic` | Choose the actual part: Design > Parts of the project… (Replace…) or parts replace OLD NEW --project DIR replaces it in every harness; waive the warning with a reason while the buy is open. |
| `level-missing` | Enter the level of the pin in the sidecar (pins.<connector>.<pin>.level), for example from the ICD of the device. |
| `wire-colour` | Give the wire a colour that colours.json allows for its signal, or correct the pattern in colours.json. |
| `pigtail-colour` | Give the wire the colour of its pin in the pigtail colour code (Apply pigtail colours on the connector in the Workbench), or correct the code or the pigtail of the connector in the sidecar. When the bench splices the factory leads to the harness wires, tick Pigtail leads spliced (pigtail_splice) on the connector: the plan then prints the lead colours and the wire colour is free. |
| `plan-ends` | Set Plan side (near or far) of the connectors that the finding names, in the Inspector (sidecar plan_side), or correct the wiring (connectors on the IN pins of a solder joint are near, on its OUT pins far). |
| `part-unused` | Wire the connector or cable in a connection set, or remove it from the .yml; waive the warning with a reason for a part that stays unwired by design. |
| `length-missing` | Give the cable a length above 0 (WireViz length and length_unit). |
| `gauge-unit-missing` | Write the unit with the gauge: 24 AWG or 0.5 mm2. |
| `yaml-reads-as` | Write the word in quotes ('NO', '010'), or the number as meant (10). The Workbench offers Quote them when it opens such a file. |
| `wireviz-warning` | Correct the .yml as the warning says: one unit for the gauge or the length, the WireViz colour codes (for example RD, GNYE), and a connection set for each connector and cable of the .yml (or remove the one that no connection set uses). |
| `text-not-drawable` | Change the text that the finding names: write and for &, and words or brackets for < and > (Smith and Sons, D-sub (9)). A link <a href=...>text</a>, the Graphviz text tags <b>, <i>, <br/> and a character reference such as &amp; still draw. |
| `connector-voltage` | Use a connector with a higher voltage rating, or lower the working voltage. |
| `wire-voltage` | Use a wire with a higher voltage rating, or lower the working voltage. |
| `temperature-margin` | Use a part with a higher temperature rating, or lower the ambient temperature. |
| `mating-cycles` | Choose a connector rated for at least the permitted number of mating cycles. |
| `connector-manufacturer` | Use mating halves from the same manufacturer. |
| `wire-specification` | Enter in parts.json the detail specification that the wire is bought to. |
| `shield-bonding` | Terminate the shield with a 360 degree backshell at both ends (backshell_360). |
| `shield-parts` | Choose a connector with a conductive finish and a wire with an insulated shield. |
| `emc-class-split` | Carry the wires of one EMC class between two units in one harness. |
| `power-return-adjacent` | Move one of the two pins, so that the required number of unassigned contacts is between them. |
| `bundle-current` | Choose a larger gauge, or split the bundle. |
| `link-unpaired` | Mate the pin in the .yml (-->), or set its role to spare in the sidecar if it is not used. |
| `link-direction` | Mate the pin with a pin that fits, or correct the direction or the signal of a pin. |
| `link-signal-mismatch` | Check the pin mate, or rename a signal so that the two names are the same or the two ends of one line (TX and RX); when the two devices write names in two styles (TXA and RX_P), add their endings and prefixes to config/naming.json. |
| `link-power-return` | Mate the return pin too, or set the role of the return pin to return in the sidecar. |
| `req-unknown` | Correct the ID in the sidecar (reqs), or add the requirement to config/requirements.csv from the requirement tool; waive the warning with a reason when the ID is right and the list is not yet up to date. |

## Requirement IDs of the rules

A rule names only requirement IDs of the design assessment of Harness Design Studio 5.3.0. These are the allowed IDs. `tests/test_drc_report.py` refuses a rule that names another ID.

- `ECSS-Q-ST-30-11_0140002`
- `ECSS-Q-ST-30-11_0140050`
- `ECSS-Q-ST-30-11_0140051`
- `ECSS-Q-ST-30-11_0140052`
- `ECSS-Q-ST-30-11_0140053`
- `ECSS-Q-ST-30-11_0140054`
- `ECSS-Q-ST-30-11_0140055`
- `ECSS-Q-ST-30-11_0140056`
- `ECSS-Q-ST-30-11_0140057`
- `ECSS-Q-ST-30-11_0140058`
- `ECSS-Q-ST-30-11_0140059`
- `ECSS-Q-ST-30-11_0140060`
- `ECSS-Q-ST-30-11_0140061`
- `ECSS-Q-ST-30-11_0140179`
- `ECSS-Q-ST-30-11_0140213`
- `ECSS-Q-ST-30-11_0140214`
- `ECSS-Q-ST-30-11_0140215`
- `ECSS-Q-ST-30-11_0140216`
- `ECSS-Q-ST-30-11_0140217`
- `ECSS-Q-ST-30-11_0140218`
- `ECSS-Q-ST-30-11_0140219`
- `ECSS-Q-ST-30-11_0140220`
- `ECSS-Q-ST-30-11_0140221`
- `ECSS-Q-ST-30-11_0140222`
- `ECSS-Q-ST-30-11_0140223`
- `ECSS-E-ST-20-07_0080018`
- `ECSS-E-ST-20-07_0080021`
- `ECSS-E-ST-20-07_0080033`
- `ECSS-E-ST-20-07_0080034`
- `ECSS-E-ST-20-07_0080035`
- `ECSS-E-ST-20-07_0080036`
- `ECSS-E-ST-20-07_0080037`
- `ECSS-E-ST-20-07_0080038`
- `ECSS-E-ST-20-07_0080039`
- `ECSS-E-ST-20-07_0080040`
- `ECSS-E-ST-20-07_0080041`
- `ECSS-E-ST-20-07_0080042`
- `ECSS-E-ST-20-07_0080167`
- `ECSS-E-ST-20-07_0080232`
- `ESCC3901-4.4`
- `ESCC3901-4.5`

### Rules without a requirement ID

A rule that names no requirement ID gives a written reason why it is a rule. A test refuses a rule without an ID and without a reason.

| Rule ID | Why it is a rule |
| --- | --- |
| `pin-shared` | One wire in each contact is good practice for crimp and solder contacts; the design assessment has no requirement for it. |
| `pin-shared-mark` | It keeps the mark that turns pin-shared off for a pin true; the design assessment has no requirement for it. |
| `pair-untwisted` | Good practice of electrical design; the design assessment has no requirement for it. |
| `signal-unshielded` | It applies the project's own list of signals to shield (emc.json); the design assessment has no requirement for it. |
| `level-conflict` | Good practice of electrical design; the design assessment has no requirement for it. |
| `power-return-short` | Good practice of electrical design; the design assessment has no requirement for it. |
| `joint-unmarked` | Good practice of electrical design; the design assessment has no requirement for it. |
| `wire-direction` | Good practice of electrical design; the design assessment has no requirement for it. |
| `wire-signal-mismatch` | Good practice of electrical design; the design assessment has no requirement for it. |
| `wire-end-open` | Good practice of electrical design; the design assessment has no requirement for it. |
| `voltage-drop` | The project sets the limit (derating.json max_voltage_drop_v); the design assessment has no requirement for it. |
| `current-unbalanced` | It checks that the pin currents that the current rules read are consistent; the design assessment has no requirement for it. |
| `shield-place-not-stated` | The harness plan shows this build data; a value that is missing or names nothing cannot be built. The design assessment has no requirement for it. |
| `shield-pin-missing` | The harness plan shows this build data; a value that is missing or names nothing cannot be built. The design assessment has no requirement for it. |
| `shield-pin-wired` | The harness plan shows this build data; a value that is missing or names nothing cannot be built. The design assessment has no requirement for it. |
| `depth-missing` | The harness plan shows this build data; a value that is missing or names nothing cannot be built. The design assessment has no requirement for it. |
| `termination-unknown` | The harness plan shows this build data; a value that is missing or names nothing cannot be built. The design assessment has no requirement for it. |
| `splice-undefined` | NASA-STD-8739.4A with Change 2 7.2.38: a splice is identified and fully defined on the drawings, with its type and location. The design assessment has no requirement for it. |
| `joint-wire-count` | The limit of the team in config/workmanship.json max_wires_per_joint. The design assessment has no requirement for it. |
| `shield-splice-count` | NASA-STD-8739.4A with Change 2 11.3.2 (group grounding of shields), through config/workmanship.json max_shield_wires_per_splice. The design assessment has no requirement for it. |
| `pdf-text-size` | The limit of the team in config/plan.json pdf_min_text_mm. The design assessment has no requirement for it. |
| `connector-check-stale` | It keeps the record of a person's check of a connector against its ICD true. The design assessment has no requirement for it. |
| `library-drift` | It keeps a connector in step with the library entry it came from (REQ-LIB-07 and REQ-LIB-09 of 5.3). The design assessment has no requirement for it. |
| `interface-tie` | It keeps a harness in step with the block diagram of its project, the plan of the systems engineer (roadmap R26). The design assessment has no requirement for it. |
| `box-connector-shared` | It finds two harnesses of one unit planned onto one box connector at design time, not on the bench the day they are mated (roadmap R85). The design assessment has no requirement for it. |
| `box-connector-unknown` | It finds a box connector typed by hand with a slip (a case slip, an old name after a device change) at design time, where box-connector-shared and the mate sheets would compare it with nothing (HF5-06). The design assessment has no requirement for it. |
| `interface-shield-missing` | A team rule: the team says in config/types.json which interface types need a shield (roadmap R145), so the shield that the systems engineer plans reaches the harness that AIT builds. No standard value is built in; the design assessment has no requirement for it. |
| `part-number-missing` | A part without a part number cannot be bought, checked against the list of approved parts (part-unapproved) or built as designed. The design assessment has no requirement for it. |
| `part-generic` | A generic part (a default of the team's materials list) stands in for a part that is not chosen yet: it cannot be ordered as such. The design assessment has no requirement for it. |
| `level-missing` | The rule level-conflict compares the levels at the two ends of a wire; a pin without a level is not compared. The design assessment has no requirement for it. |
| `wire-colour` | It applies the project's own colour code of signals (colours.json); the design assessment has no requirement for it. |
| `pigtail-colour` | It applies the pigtail colour code of the connector (sidecar pigtail, config/types.json colour_codes, such as MIL-STD-681): the bench matches a factory lead by its colour. The design assessment has no requirement for it. |
| `plan-ends` | The harness sheet of the team template is read row by row from the near end to the far end: a wrong split names wrong far connectors. The design assessment has no requirement for it. |
| `part-unused` | Good practice of harness design: the BOM, the cut list and the other rules need it. The design assessment has no requirement for it. |
| `length-missing` | Good practice of harness design: the BOM, the cut list and the other rules need it. The design assessment has no requirement for it. |
| `gauge-unit-missing` | Good practice of harness design: the BOM, the cut list and the other rules need it. The design assessment has no requirement for it. |
| `yaml-reads-as` | Good practice of harness design: the BOM, the cut list and the other rules need it. The design assessment has no requirement for it. |
| `wireviz-warning` | Good practice of harness design: the BOM, the cut list and the other rules need it. The design assessment has no requirement for it. |
| `text-not-drawable` | Good practice of harness design: the BOM, the cut list and the other rules need it. The design assessment has no requirement for it. |
| `link-unpaired` | Good practice of electrical design; the design assessment has no requirement for it. |
| `link-direction` | Good practice of electrical design; the design assessment has no requirement for it. |
| `link-signal-mismatch` | Good practice of electrical design; the design assessment has no requirement for it. |
| `link-power-return` | Good practice of electrical design; the design assessment has no requirement for it. |
| `req-unknown` | It keeps the trace from a harness to the requirements of the project correct: an ID that the project does not know cannot be verified. The design assessment has no requirement for it. |

## Checks that are never done by the tool

These items need an analysis or data outside the tool. The report always lists them under **Not checked**.

| ID | Requirement ID(s) | What is not checked |
| --- | --- | --- |
| `thermal-analysis` | ECSS-Q-ST-30-11_0140215, ECSS-Q-ST-30-11_0140221 | The wire surface temperature under load. It needs a thermal analysis (ECSS-Q-ST-30-11C 6.32.4 b, c). |
| `bundle-separation` | ECSS-E-ST-20-07_0080036 | The separation of bundles of different categories (5 cm or a metallic screen), the DC resistance of shield and housing bonds, and individual shields on external cables. The harness holds no routing geometry and no measurements (ECSS-E-ST-20-07C 4.2.13.1 c, 4.2.13.2 a, d, e). |
| `multipactor` | ECSS-Q-ST-30-11_0140060 | The RF power and the 6 dB margin before multipactor. It needs an RF analysis (ECSS-Q-ST-30-11C 6.12.3 b). |

The rule `emc-class-split` is also always *not checked*. The rule `emc-mixed` is *not checked* when no wire has an EMC class (see the table above).

## The opt-in profile

Harness Design Studio has three standard profiles: `ecss-q-st-30-11c` holds values that ECSS-Q-ST-30-11C states, `mil-dtl-83513` holds the contact rating of the Micro-D family (MIL-DTL-83513), and `nasa-std-8739.4a` holds the workmanship references of NASA-STD-8739.4A (`workmanship.json`). Harness Design Studio never applies a profile automatically.

To write a profile into a config folder:

```
harness-design-studio config config --apply-profile ecss-q-st-30-11c
```

In the Workbench, use **Design > Config and parts…**, choose the profile in the list next to **Write profile** and click **Write profile**.

What the profile does:

- It writes a value only where the key is missing or `null`. It keeps each value that a person set, also when that value is different from the standard. The command lists each kept value.
- It records the requirement ID (or the specification, or the standard and its paragraph) of each value under `_sources`.
- It marks each file that gets a value with `"placeholder": true`. The rules do not use these values until a person reviews them.
- It writes no ampacity table, no ambient temperature, no shield concept and no parts. You must supply them.
- `mil-dtl-83513` writes into `parts.json`, and the whole file then becomes a placeholder: the rules use none of its parts until a person reviews it (`--reviewed`, or `parts.placeholder false`).

After you review the files, type:

```
harness-design-studio config config --apply-profile ecss-q-st-30-11c --reviewed
```

This sets `"placeholder": false` in the profile files that exist and hold values. It writes no value.

### `ecss-q-st-30-11c`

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

### `mil-dtl-83513`

The profile adds one family to `families` of `parts.json` (see [Contact ratings by connector family](META_FORMAT.md#contact-ratings-by-connector-family)). It does not touch the parts or the other families, and it keeps a family of the same name that a person wrote. It writes no maker's pattern: add the part numbers of your makers to `match` yourself. After the profile, `config --apply-profile` prints a `note:` for each connector of the project with a pigtail code or a Micro-D type that the family does not match, with the command that adds its MPN (`--add-family-pattern`), and the Config window offers **Add MPNs to families…**. See [Contact ratings by connector family](META_FORMAT.md#contact-ratings-by-connector-family).

| File | Key | Value | Requirement ID | Source in the standard |
| --- | --- | --- | --- | --- |
| `parts.json` | `families.Micro-D (MIL-DTL-83513)` | `match` `["M83513/*"]`, `ratings` `contact_current_a`: 3 | MIL-DTL-83513 performance specification | current rating 3 A per contact |

With `derating.json` `contact_current_factor` 0.5 (the profile `ecss-q-st-30-11c`), a Micro-D contact above 1.5 A is a warning and above 3 A an error.

### `nasa-std-8739.4a`

The profile writes the workmanship references of **NASA-STD-8739.4A with Change 2** (approved 2016-06-30), *Workmanship Standard for Crimping, Interconnecting Cables, Harnesses, and Wiring*, into `workmanship.json`: for each process the chapter or paragraph numbers and a short title in our own words. It copies no text of the standard: get the standard itself from the NASA Technical Standards System. Each reference is one key (`references.<process>`), so the profile keeps a reference that your team wrote and adds the others.

- `splice_checks`: a short review list for each splice and joint, from the design practice 7.2.32 to 7.2.41. The harness plan shows it on the sheet *Workmanship*, to tick by hand.
- `max_shield_wires_per_splice` 4: the one number that the standard gives for a splice. 11.3.2 allows at most four conductors plus a drain wire in one splice when shield grounding wires are grounded as a group. The key counts the cable shields that end on a splice; the drain wire is not counted (rule `shield-splice-count`).
- It writes no `max_wires_per_joint`: the standard gives no general count of wires in a splice. A team that has one sets it (rule `joint-wire-count`).
- The references name the edition of the copy that was used. A team that works to another edition (for example with Change 3) checks the numbers and changes the references.

| File | Key | Value | Requirement ID | Source in the standard |
| --- | --- | --- | --- | --- |
| `workmanship.json` | `references.crimp` | NASA-STD-8739.4A with Change 2, chapter 12, 13.2 (crimp connections; crimp-type connectors) | NASA-STD-8739.4A with Change 2 | chapter 12, 13.2 |
| `workmanship.json` | `references.solder` | NASA-STD-8739.4A with Change 2, 13.3, 13.4 (solder-type connectors; non-removable solder cups) | NASA-STD-8739.4A with Change 2 | 13.3, 13.4 |
| `workmanship.json` | `references.splice` | NASA-STD-8739.4A with Change 2, chapter 19, 7.2.32 to 7.2.41 (splicing; design of splices) | NASA-STD-8739.4A with Change 2 | chapter 19, 7.2.32 to 7.2.41 |
| `workmanship.json` | `references.joint` | NASA-STD-8739.4A with Change 2, chapter 19, 19.3, 7.2.32 to 7.2.41 (splicing, soldered splices) | NASA-STD-8739.4A with Change 2 | chapter 19, 19.3, 7.2.32 to 7.2.41 |
| `workmanship.json` | `references.shield` | NASA-STD-8739.4A with Change 2, chapter 11 (cable shielding and shield termination) | NASA-STD-8739.4A with Change 2 | chapter 11 |
| `workmanship.json` | `references.sleeving` | NASA-STD-8739.4A with Change 2, 9.8 to 9.11 (insulation and heat-shrinkable sleeving) | NASA-STD-8739.4A with Change 2 | 9.8 to 9.11 |
| `workmanship.json` | `references.stripping` | NASA-STD-8739.4A with Change 2, chapter 10 (stripping insulation) | NASA-STD-8739.4A with Change 2 | chapter 10 |
| `workmanship.json` | `references.forming` | NASA-STD-8739.4A with Change 2, chapter 9 (forming wires into cables and harnesses) | NASA-STD-8739.4A with Change 2 | chapter 9 |
| `workmanship.json` | `references.harness_identification` | NASA-STD-8739.4A with Change 2, chapter 14 (harness identification) | NASA-STD-8739.4A with Change 2 | chapter 14 |
| `workmanship.json` | `references.connector_mating` | NASA-STD-8739.4A with Change 2, chapter 17 (connector mating) | NASA-STD-8739.4A with Change 2 | chapter 17 |
| `workmanship.json` | `references.test` | NASA-STD-8739.4A with Change 2, chapter 18 (testing and inspection) | NASA-STD-8739.4A with Change 2 | chapter 18 |
| `workmanship.json` | `splice_checks` | the review list: 7.2.32: the splice is needed (splices are kept to a minimum); 7.2.33: the sleeving over the splice is protected from cold flow and abrasion; 7.2.34: one layer of heat-shrinkable sleeving (or insulation) covers it, with the isolation that the drawing asks for; 7.2.35: staggered with the other splices (bundle diameter); 7.2.36: not where the cable flexes, not in a bend; 7.2.37: not within two harness diameters of a breakout; 7.2.38: type and location are on the drawing; 7.2.39: no solder sleeve near sensors, optics or parts that contamination harms; 7.2.40: alloy and flux of a solder sleeve suit the wire; 7.2.41: the parts around are protected from the heat while it is made | NASA-STD-8739.4A with Change 2 | 7.2.32 to 7.2.41, design practice for splices, in short |
| `workmanship.json` | `max_shield_wires_per_splice` | 4 | NASA-STD-8739.4A with Change 2 | 11.3.2: at most four conductors plus a drain wire in one splice (group grounding of shields; the drain wire is not counted) |

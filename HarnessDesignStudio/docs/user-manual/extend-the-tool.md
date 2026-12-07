# Extend the tool

This page is for the person who adds a rule, a table or a reader to a project without a change to the tool. It tells you how to do it with a data file, which runs no code. If a data file cannot do what you need, it tells you how to do it with a Python plug-in. The two are off until the project enables them. Python code also does not run until you say that you trust that exact code.

**Example** (practice project): `harness-design-studio new practice --template extensions` makes a finished example: the devices of `first-steps`, generated with the EXAMPLE values and lengths, and the folder `extensions/` with the files of [`docs/examples/extensions/`](../examples/extensions/README.md) (`new` copies it). These commands show the result:

- `extensions practice` lists the two data files as *enabled, applied* and the plug-in as *not trusted*. While the plug-in is not trusted, the command ends with exit code 1.
- `drc practice` says `Rules run: 45`. The two data rules find nothing on the power wires (AWG 22 at 2 A). The gauge is at the limit of `x-min-gauge-power`. The current is less than the 7 A of the table of `x-own-ampacity`. The warning `x-extension-problem.duplicate-signal-wires` says that the plug-in was not loaded.
- `export practice` writes `system/extensions/power-wires.csv`.
- `trust practice duplicate-signal-wires` is the exercise. `new` does not copy a trust.

## Contents

- [Before you start](#before-you-start)
- [1. Look at what the project has](#1-look-at-what-the-project-has)
- [2. Add a rule with a data file](#2-add-a-rule-with-a-data-file)
- [3. Add a table or a lookup table](#3-add-a-table-or-a-lookup-table)
- [4. Turn it on](#4-turn-it-on)
- [5. See the finding and its explanation](#5-see-the-finding-and-its-explanation)
- [6. A Python plug-in](#6-a-python-plug-in)
- [7. Trust a plug-in, or take the trust back](#7-trust-a-plug-in-or-take-the-trust-back)
- [What an extension changes, and what it leaves alone](#what-an-extension-changes-and-what-it-leaves-alone)
- [Security: what the tool does and does not do](#security-what-the-tool-does-and-does-not-do)
- [Common mistakes](#common-mistakes)

## Before you start

- An **extension** is in the folder `extensions/` of the project, beside `project.json`. The tool writes only `enabled.json` in this folder. A save of the project does not change the folder.
- A **data file** (`extensions/NAME.json`) describes rules, tables and lookup tables. Its conditions use a small expression language. This language can read documented values and do arithmetic, and nothing more. It cannot run a program.
- A **Python plug-in** (`extensions/plugins/NAME.py`, or an installed package) is code. Use it for what a data file cannot do, for example to compare the wires of a harness with each other.
- `extensions/enabled.json` lists the files and the plug-ins that the project uses. **A file that is not in this list does nothing.**
- The names of the extra rules start with `x-`. For example, the rule `min-gauge-power` of a file is `x-min-gauge-power`. Thus you can see the difference from the 46 rules of the tool. A finding of such a rule tells you where it comes from.

The examples below are in [`docs/examples/extensions/`](../examples/extensions/README.md). To try them, copy that folder into a project as `extensions/`.

## 1. Look at what the project has

```
harness-design-studio extensions my-design
```

- Without options, the command lists what the extensions of the project add:
  - the data files, with their name, version, SHA-256, and if they are enabled;
  - the plug-ins, with their state, and if they are enabled and trusted;
  - the items that they add (rules, tables, lookup tables, fields, importers).
- `--all` also lists the items of the tool itself, so you see the rules of the tool in the same table.
- `--json` prints the same as data.
- In the editor, **Help > Extensions…** shows the same list.

For a project without an `extensions/` folder, the command says *This project has no extensions folder. Nothing is added to the tool.*

## 2. Add a rule with a data file

Write `extensions/minimum-wire-gauge-power.json`:

```json
{
  "format": "harness-design-studio-extension",
  "format_version": 1,
  "name": "minimum-wire-gauge-power",
  "version": "1.0.0",
  "parameters": {
    "thinnest_awg": { "value": 22, "unit": "AWG", "source": "your standard or your decision" }
  },
  "rules": [
    {
      "id": "min-gauge-power",
      "title": "Minimum wire gauge for power",
      "severity": "warning",
      "applies_to": "wire",
      "when": "wire.category == 'power'",
      "condition": "wire.gauge_awg <= param('thinnest_awg')",
      "unit": "AWG",
      "message": "Wire {object} ({wire.signal}) is AWG {actual}, thinner than the AWG {limit} allowed for power",
      "why": "A thin wire in a power line heats up and drops more voltage than the line was planned for.",
      "how": "Choose a gauge with a number at or below the limit (a thicker wire) for this wire."
    }
  ]
}
```

The rule means: *for each wire whose category is power, the gauge must be at most the parameter*. The rule finds a problem where the **condition is false**.

- `applies_to` is the kind of object that the rule examines: `wire`, `connector`, `interface` or `harness`. `when` (optional) selects the objects.
- `condition` is an expression ([the list of fields and functions](../developer/extensions.md#the-expression-language)). If it is a comparison, the tool takes from it:
  - the **actual value** (the left side);
  - the **limit** (the right side);
  - the **margin**: the remaining margin. It is positive when the rule is satisfied and negative when it is not.

  The message (`{actual}`, `{limit}`, `{margin}`, `{over}`) and the explanation show these values.
- Put a number that is a limit in `parameters`, with its unit and its source, not in the condition. The explanation shows it.
- A value that is not known (for example a wire without a gauge) makes the condition *not known*. The rule then says nothing about that wire. The **Checks** tab shows the rule as *not checked*, with the names of those wires. No finding is not the same as a pass.
- `severity` is `error`, `warning` or `info`. You can waive a warning as all others. You can waive an error only if the rule says `"waivable": true`.

## 3. Add a table or a lookup table

A **table** is an extra output file. `export` writes it as `system/extensions/NAME.csv`, with one row for each object, and columns made from fields and expressions:

```json
"tables": [
  {
    "name": "power-wires",
    "title": "The power wires with their cross-section and current",
    "applies_to": "wire",
    "where": "wire.category == 'power'",
    "sort": "wire.id",
    "columns": [
      { "header": "Wire", "value": "wire.id" },
      { "header": "Gauge", "value": "wire.gauge_awg", "unit": "AWG" },
      { "header": "Cross-section", "value": "round(wire.mm2, 3)", "unit": "mm2" },
      { "header": "Table ampacity", "value": "lookup('ampacity-example', wire.gauge_awg)", "unit": "A" }
    ]
  }
]
```

A value that is not known shows as `unknown`. The file has the same version and model stamp as the other tables, and the manifest lists it.

A **lookup table** contains values of your own, for example an ampacity table. An expression reads it with `lookup('name', key)`:

```json
"lookups": [
  {
    "name": "ampacity-example", "key": "AWG gauge", "unit": "A",
    "source": "where the numbers come from", "mode": "exact",
    "values": { "20": 11.0, "22": 7.0, "24": 5.0 }
  }
]
```

`mode` tells the tool what to do when the key is not in the table:

| `mode` | Result |
| --- | --- |
| `exact` | nothing is found |
| `next_up` | the first listed key at or above |
| `next_down` | the last listed key at or below |
| `interpolate` | a straight line between the two adjacent keys, never outside the table |

## 4. Turn it on

A file does nothing until the project lists it. Do one of these two steps:

- Write `extensions/enabled.json`:

  ```json
  {
    "format": "harness-design-studio-extensions-enabled",
    "format_version": 1,
    "declarative": ["minimum-wire-gauge-power.json"],
    "plugins": []
  }
  ```

- Or run:

  ```
  harness-design-studio extensions my-design --enable minimum-wire-gauge-power.json
  ```

`--disable NAME` removes it from the list again.

Then check that the file is correct:

```
harness-design-studio validate my-design
```

A problem in a file shows with the file, the line, the path in the file and the key. For example, with `wire.gauge` instead of `wire.gauge_awg` in the condition:

```
WARNING extension_problem: extensions/minimum-wire-gauge-power.json:16: rules[0].condition: column 1: unknown field 'wire.gauge' (did you mean wire.gauge_awg?) [extensions/minimum-wire-gauge-power.json]
```

- `harness-design-studio schema my-design/schemas` writes the JSON Schema of the two files (`extension.schema.json` and `extensions-enabled.schema.json`). An editor such as VS Code then completes the keys and checks them while you type.
- The tool does not apply a file that has a problem. It applies the other files.
- A file with a problem does not stop `generate`, `drc` or `export`. The check gives its own finding (`x-extension-problem`): it says that an enabled file was not applied. Thus no finding of that file is not read as a pass.

## 5. See the finding and its explanation

```
harness-design-studio drc my-design
harness-design-studio explain my-design W001-001
```

- `drc` lists the findings of the extension rules with the other findings. Its report says `Rules run: 47` instead of 46, and names each extension that applies, with its hash.
- In the editor, the **Checks** tab shows the rule in its own row. Its details say *This rule is not part of the tool* and name the file, its version and its hash.
- **Explain** on a finding opens the same derivation as for a rule of the tool: the equation, the inputs, the actual value, the limit and the margin. Each input has its unit and its source: a field of the design, a parameter of the file, a setting of the project, or a lookup table.
- `harness-design-studio extensions my-design --docs` prints the rules that the project enables as a Markdown table, in the form of [`RULES.md`](../RULES.md). The table gives why, how to correct, the requirement IDs, and the file or plug-in of each rule.
- `explain --all --out FOLDER` writes their derivations to files.

## 6. A Python plug-in

A plug-in is a Python file with a declaration and a function `register`. The file `plugins/duplicate-signal-wires.py` of the examples adds a rule: two wires of a harness must not carry the same signal between the same two connectors.

```python
PLUGIN = {"name": "duplicate-signal-wires", "version": "1.0.0", "api": 1, "kinds": ["rule"]}


def register(api):
    def check(project):
        for harness in project.harnesses.values():
            # yield api.Hit(harness.id, "one sentence about this problem") for each problem
            yield from ()

    api.rule(
        "x-duplicate-signal-wires",
        title="Duplicate signal wires",
        severity="warning",
        why="...",
        how="...",
        compares="the signal and the two connectors of each wire ...",
        check=check,
    )
```

- The tool reads the declaration **without running the file**. Thus you can see what the code is before you trust it.
- A rule needs `why`, `how` and `compares`. `compares` is one sentence that tells what the rule compares. This sentence is its explanation.
- A plug-in can add only rules, fields (values that an expression can read), tables and importers. [The developer page](../developer/extensions.md#python-plug-ins) lists the calls.
- To use the plug-in, put its name in `plugins` of `enabled.json`. It is then listed as *untrusted* and is not loaded.
- An installed package can also be a plug-in. It declares an entry point in the group `harness_design_studio.plugins` that names its module. The tool lists it, calculates its hash and controls it in the same way.

## 7. Trust a plug-in, or take the trust back

```
harness-design-studio trust my-design duplicate-signal-wires
```

1. Read the file of the plug-in first. The command does not run it. Nothing runs it until you trust it.
2. Run the command. It shows what the code is (name, version, kinds, file, SHA-256, number of lines) and the sentence about the risk.
3. Type the name of the plug-in to confirm. For a script, `--yes` confirms without a question.

In the editor, open a project that enables a plug-in that is not trusted. A window then shows the same data and a button *Show the code*. **Help > Extensions…** has *Trust…* and *Take back trust* for the selected plug-in.

- The tool keeps the trust **in your own settings folder**, not in the project: `~/.config/harness-design-studio/trusted_plugins.json` on Linux, `%APPDATA%\HarnessDesignStudio\trusted_plugins.json` on Windows. A project that you clone from somebody else cannot say that its code is trusted. The trust of your colleague does not go to your computer.
- The trust is for the **name and the SHA-256 of the code**. If one byte of the file changes (an edit, a Git merge, an update of a package), the trust is gone. The plug-in is then listed as *untrusted* again and is not loaded until you trust the new code.
- `harness-design-studio trust my-design NAME --revoke` takes the trust back.
- `harness-design-studio trust my-design` lists the plug-ins of the project and if each one is trusted.
- The tool may not load a plug-in, for example because of an error in the file, an incorrect declaration, or a name that is already used. It then lists the plug-in with the reason. The tool continues. The check says in `x-extension-problem` that an enabled item was not applied.

**A reader for a file.** A plug-in can also add a reader (an importer) for a file.

- `harness-design-studio import-plugin my-design NAME FILE --dry-run` runs the reader `NAME` (as `extensions` lists it) and shows what it would change.
- In the app, the import wizard (**File > Import**) lists the reader under **From extensions**, by its name and its description. It shows the reader only when the plug-in is enabled and trusted (**Help > Extensions…**).
- The wizard shows what the reader says for each row. **Import** applies its changes as one step. **Edit > Undo** reverses this step.
- If the reader stops with an error, the tool reports the error in the words of the reader, and the project does not change.
- An import with a plug-in has no import record.

## What an extension changes, and what it leaves alone

- A project that enables nothing does **not change**: the same findings, the same output files byte for byte, and `Rules run: 46`.
- A project that enables extensions shows this in `drc` and its report, and in the **Checks** tab. `system/provenance.json` and the manifest of the outputs give the name, version and SHA-256 of each enabled file and each loaded plug-in.
- An extension cannot replace or change a rule, a table or a number of the tool. Its names are its own (`x-` for rules), and the tool refuses a name that is already used. An extension adds checks and tables. The generation of wires, the sizing and the mass stay those of the tool.
- A finding of an extension rule is a statement of the rule that you wrote. The tool does not say that the rule is correct. An extension is not a part of the tool, and it was not tested with the tool. The person who writes the rule decides if the rule applies to the design.

## Security: what the tool does and does not do

- The tool only reads a data file. The expression language cannot call a program, open a file or use the network. It has fields, arithmetic and a fixed list of functions. The tool does not give the expression to the evaluator of Python.
- A Python plug-in is code. **A trusted plug-in runs with the rights of the person who trusted it.** It can read and write the files that this person can, and it can use the network of the computer. **The tool has no sandbox and does not claim one.** The tool controls only *when* the code runs. The code runs only if the project enables it, and only if you trusted that exact code. The tool keeps the trust in a store that a cloned project cannot write.
- The hash shows that the code is the code that you trusted. It does not show that the code is good. Read a plug-in before you trust it, or trust only code from a source that you trust. Treat a changed plug-in as a new one.
- The trust is for the computer, not for the project. A plug-in that you trust is trusted for each project on that computer that enables it.

## Common mistakes

| Problem | Cause and correction |
| --- | --- |
| A file in `extensions/` does nothing. | It is not in `enabled.json`. `harness-design-studio extensions` shows it as *not enabled*. |
| A plug-in is enabled but not loaded. | It is not trusted yet, or it changed after you trusted it. The command and the window tell you which. |
| A rule never gives a finding. | A value that it reads may be unknown (for example a wire without a gauge). The **Checks** tab then shows the rule as *not checked* and names the wires. Or its `when` is false for all objects. |
| A limit is in the condition. | Put numbers that have a meaning in `parameters`, with a unit and a source. The explanation then shows where they come from. |
| The extensions are not there after **File > Save as…**. | **Save as…** writes the project files. It does not copy `extensions/`. Copy the folder yourself (with `enabled.json`). |
| An extension does not change the generated wires. | An extension adds checks and tables only. To change what Generate does, change the settings ([see what the tool assumes](see-what-the-tool-assumes.md)). |

Next: [the developer page for extensions](../developer/extensions.md), [read and fix problems](read-and-fix-problems.md), [see what the tool assumes](see-what-the-tool-assumes.md), [the command reference](../CLI.md)

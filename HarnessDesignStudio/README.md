# Harness Design Studio

This folder holds Harness Design Studio, an offline desktop tool for the electrical harnesses of a spacecraft. It is for systems engineers and for electrical and AIT engineers.

- You enter the **devices** (computer, power unit, reaction wheel ...) and the **interfaces** between them.
- The tool makes the harnesses: connectors, pins and wires. It gives the reason for each choice.
- The tool checks the harnesses and writes a build workbook, wire lists and test tables.
- The same design always gives the same bytes. Git diffs show only real changes.
- The tool never uses the network. To check this yourself in 30 minutes, read [`docs/VERIFY_OFFLINE.md`](docs/VERIFY_OFFLINE.md).

> **Important.** The tool supplies no engineering values. Until your project supplies them, the results say *pending* or *not checked*. Read [Status, licence and limits](#status-licence-and-limits) before you use the results.

## The 10-minute tour

Install the tool first: [`docs/INSTALL.md`](docs/INSTALL.md). A test runs each command below in this order and compares the quoted lines with the real output.

1. **Make a practice project** (2 minutes). The project is a folder of small JSON files; put it in Git ([`docs/FILE_FORMAT.md`](docs/FILE_FORMAT.md)). It has three devices and two interfaces (power and RS-422). The first command prints the version. `harness` is a short name for `harness-design-studio`.

   ```
   harness-design-studio --version
   harness-design-studio new wheel-link --template first-steps
   harness-design-studio validate wheel-link
   ```

2. **Generate the harnesses** (1 minute). The first command prints `2 added, 0 changed, 0 unchanged, 0 removed, 0 frozen (released); 0 locked pin(s) kept`. The second command prints `0 added, 0 changed, 2 unchanged`, because the same design gives the same result.

   ```
   harness-design-studio generate wheel-link
   harness-design-studio generate wheel-link
   ```

3. **Let the tool check its own work** (2 minutes). `verify` reads the harnesses again without the generator. `drc` prints the design rule report: errors, warnings, and the checks that cannot run because a value is missing.

   ```
   harness-design-studio verify wheel-link
   harness-design-studio drc wheel-link
   ```

4. **Write the outputs** (1 minute). The command prints `35 files written to wheel-link/outputs`. The files are the build workbook of each harness (`harnesses/W001/W001_build.xlsx`), wire lists, pinouts, the bill of materials, test tables and the report of step 3. Add `--drawings` to also get the PDF drawings.

   ```
   harness-design-studio export wheel-link
   ```

5. **Open it in the app** (4 minutes). Start **Harness Design Studio**. Select **File > Open project…** and select `wheel-link`. On the first start, **Home** asks *Who are you working as?* (change it later with the **Role** button or **View > Role**). A Systems engineer lands on the **Next step** page, which names one thing to do (an AIT engineer too), and an Electrical engineer lands on the diagram. Look at **Model** (the diagram) and **Checks** (what passed, what is *not checked*, and why). As an Electrical engineer, look at **Drawings** and its **Why** tab: it gives the reason for each choice.

The full tutorial, with the output of each command: [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md) (45 minutes). The route in nine steps: [`docs/LEARNING_PATH.md`](docs/LEARNING_PATH.md).

## Documentation

| You want to | Read |
| --- | --- |
| Do one task (a block diagram, draw, generate, edit a wire, import, export, release, Git, CI) | [User manual](docs/user-manual/README.md), one page for each task; a picture in five minutes: [quick diagram](docs/user-manual/quick-diagram.md) |
| Find a command, a key or a word | [`CLI.md`](docs/CLI.md), [user guide](docs/guide/USER_GUIDE.md) (**F1** in the app), [`CHEATSHEET.md`](docs/CHEATSHEET.md), [`GLOSSARY.md`](docs/GLOSSARY.md) |
| See an example of each feature | [Examples](docs/user-manual/examples.md) (14 feature examples), [`docs/examples/README.md`](docs/examples/README.md); `harness-design-studio new --list` lists them; the CSV and script templates: `harness-design-studio templates my-templates` |
| Fix a problem | [`TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md), [`FAQ.md`](docs/FAQ.md) |
| Upgrade a project that an older version saved | [Upgrade a project](docs/user-manual/upgrade-a-project.md) |
| Follow the workflow, or record what was built and measured | [Follow the workflow](docs/user-manual/follow-the-workflow.md), [record what was built](docs/user-manual/record-what-was-built.md), [`asbuilt.md`](docs/models/asbuilt.md) |
| Supply engineering values, or review | [`CONFIG.md`](docs/CONFIG.md), [`PLACEHOLDERS.md`](docs/PLACEHOLDERS.md), [`RULES.md`](docs/RULES.md), [`OUTPUTS.md`](docs/OUTPUTS.md) |
| See what changed, and the status of each release | [`CHANGELOG.md`](CHANGELOG.md), [`docs/STATUS.md`](docs/STATUS.md) |
| Find all documents | [`docs/README.md`](docs/README.md), [`../docs/INDEX.md`](../docs/INDEX.md) |

## For developers

Do not copy code from `../src/wireviz` (GPL-3.0) and do not import it. Start with [`../CONTRIBUTING.md`](../CONTRIBUTING.md), [`docs/developer/`](docs/developer/README.md) and [`CLAUDE.md`](CLAUDE.md). The release procedure: [`docs/RELEASE.md`](docs/RELEASE.md).

```
python3.14 -m venv .venv && . .venv/bin/activate && pip install -e ".[gui,dev]"
pytest -n auto -m "not perf" && pytest -m perf   # tests; add --cov for the 90% core coverage gate
ruff format . && ruff check . && mypy
python -m tools.release_check --quick
```

## Status, licence and limits

> **Disclaimer.** Provided as is, without warranty of any kind. Check all results before you rely on them. See sections 15 and 16 of the GPL-3.0.
>
> **Intended use.** Harness Design Studio supports harness design work. Every harness design must be checked by qualified engineers under your own processes before it is built or flown.
>
> **Status.** Free, non-commercial personal project. No support, no service levels, and no commitment to maintenance or updates. No person other than the owner has reviewed the tool, and it makes no claim of compliance with any standard.
>
> **Authorship.** Most of the code, tests and documentation were generated by Claude (Anthropic) through Claude Code, under the direction of the owner. The owner set the requirements, selected, directed, reviewed and approved the work. Copyright is claimed only to the extent the applicable law allows; purely AI-generated material may not be protected by copyright in some countries. The GPL-3.0-only licence applies to all parts in which copyright exists.
>
> **Licence.** Harness Design Studio is licensed under the GNU General Public Licence, version 3 only (GPL-3.0-only). The full text is in the file LICENSE. ([`LICENSE`](LICENSE), [`NOTICE`](NOTICE))

- **Engineering values.** A new project has no engineering values. The optional standard profiles (`config --apply-profile`) write ECSS table values. These stay placeholders until an engineer reviews them.
- **Compliance records.** The records in [`compliance/`](compliance/README.md) are a self-assessment, not a claim of compliance ([`DEVIATIONS.md`](compliance/DEVIATIONS.md)). The legal texts, and where each is used: [`texts.md`](compliance/legal/texts.md).
- **WireViz.** Harness Design Studio does not copy or import WireViz code. It is in a fork of [WireViz](https://github.com/wireviz/WireViz) ([`../README.md`](../README.md#original-wireviz-readme)).
- **Names.** Harness Design Studio is a personal project. It is not affiliated with or endorsed by the WireViz project, Anthropic or any other company or project named here. All product names and trademarks belong to their owners and are used only to describe compatibility or facts.
- **Privacy.** The app collects no personal data and sends nothing over the network. All files stay on your computer. A name is written into a file only when you type it (as the author of a change, a run or a release); the app looks up no user name and no computer name. The settings file of the app keeps a list of your recent projects (the name and the folder of each) for the Home page. **Clear list** on Home removes them. The app does not keep which project was open last.

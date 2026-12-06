# The documentation as PDF documents

This folder holds the 22 PDF documents of the **latest published release**, version **5.3.0**
(tag `v5.3.0`, 2026-12-06). They are the same files, byte for byte, as the folder `docs/` of the
release bundle `harness-design-studio-5.3.0-release-bundle.tar` on the release page (decision
D-275).

Start with [`HDS-IDX_Documentation-Index.pdf`](HDS-IDX_Documentation-Index.pdf). It lists all
documents and says which one to read for which task.

| Number | Document |
| --- | --- |
| HDS-IDX | [Documentation Index](HDS-IDX_Documentation-Index.pdf) |
| HDS-ICD | [Interface Control Document](HDS-ICD_Interface-Control-Document.pdf) |
| HDS-INS | [Installation Guide](HDS-INS_Installation-Guide.pdf) |
| HDS-GSG | [Getting Started Guide](HDS-GSG_Getting-Started-Guide.pdf) |
| HDS-UM | [User Manual](HDS-UM_User-Manual.pdf) |
| HDS-UG | [User Guide](HDS-UG_User-Guide.pdf) |
| HDS-HTG | [How-to Guide and Tips](HDS-HTG_How-to-Guide-and-Tips.pdf) |
| HDS-TRB | [Troubleshooting Guide and FAQ](HDS-TRB_Troubleshooting-Guide-and-FAQ.pdf) |
| HDS-EXG | [Examples Guide](HDS-EXG_Examples-Guide.pdf) |
| HDS-CLI | [Command-Line Reference](HDS-CLI_Command-Line-Reference.pdf) |
| HDS-CFG | [Configuration Reference](HDS-CFG_Configuration-Reference.pdf) |
| HDS-FMT | [Project File Format Specification](HDS-FMT_Project-File-Format-Specification.pdf) |
| HDS-IMP | [Import Reference](HDS-IMP_Import-Reference.pdf) |
| HDS-OUT | [Output Reference](HDS-OUT_Output-Reference.pdf) |
| HDS-RUL | [Design Rules Reference](HDS-RUL_Design-Rules-Reference.pdf) |
| HDS-MOD | [Engineering Models](HDS-MOD_Engineering-Models.pdf) |
| HDS-GLO | [Glossary](HDS-GLO_Glossary.pdf) |
| HDS-SRS | [Software Requirements Specification](HDS-SRS_Software-Requirements-Specification.pdf) |
| HDS-ARC | [Architecture Description](HDS-ARC_Architecture-Description.pdf) |
| HDS-DEV | [Developer Guide](HDS-DEV_Developer-Guide.pdf) |
| HDS-SEC | [Security Description](HDS-SEC_Security-Description.pdf) |
| HDS-RN | [Release Notes 5.3.0](HDS-RN_Release-Notes-5-3-0.pdf) |

## What to know

- **The Markdown files are the source.** The PDF documents are made from the Markdown files of
  `docs/` by `python -m tools.build_pdfs`. Do not edit a PDF document. Change the Markdown file.
- **These files show the release, not `master`.** A change to the Markdown files on `master` gets
  into this folder only with the next release. For the documents of `master`, make them yourself:
  `python -m playwright install chromium`, then `python -m tools.build_pdfs --out dist/docs-pdf`
  (from `HarnessDesignStudio/`). Each pull request also has them as the CI artifact
  `documentation-pdf`.
- **The publication record of each release replaces them.** It copies the folder `docs/` of the
  new release bundle into this folder and removes the files of the release before
  (`docs/developer/release.md`, *After the release*). Git keeps the old ones in its history.
- `tests/test_pdf_folder.py` fails when this folder does not hold exactly one complete set of the
  documents of `tools/build_pdfs.py`.

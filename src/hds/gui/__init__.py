"""The hds desktop editor (PySide6). It edits a pure WireViz document (`HarnessDoc`) and its
`.meta.yaml`; WireViz renders the preview."""

QT_MISSING = (
    "The Workbench needs the Qt binding PySide6-Essentials 6.11.2. Install it with: "
    'pip install "harness-design-studio[gui]" (or: pip install PySide6-Essentials==6.11.2). '
    "It cannot start: {exc}."
)

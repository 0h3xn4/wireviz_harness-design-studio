# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan (`.ods`) and its independent verifier.

    write_plan(view, Path("bench_plan.ods"))   # -> the path
    verify_plan(Path("bench_plan.ods"), view)  # -> [] when the file holds what the view says

The writer is `hds.ods.plan` (on `hds.ods.odf`); the verifier `hds.ods.verify` imports neither.
`table_ods` writes one plain table as an `.ods` sheet (`hds.ods.table`); `table_sheet` makes one
such `Sheet` and `tables_ods` writes several in one file. `plan_results` counts the written
*Result* cells of the *Test* sheet of a filled-in plan (`hds.ods.results`, roadmap R49);
`read_retest` lists which of its tests to repeat after a change (`hds.ods.retest`, R168), and
`read_project_retest` does so for each harness of a folder (R180). The
columns and the words of the *Test* sheet (`TEST_HEAD`, `CONTINUITY`, ...) are public, so that
the chain test of a project (`hds.mate_sheet`) writes the same layout. `write_label_list` writes
the label list for a label printer from the rows of the *Labels* sheet (`<stem>.labels.csv`,
roadmap R142)."""

from hds.ods.carry import (
    PlanCarry,
    carries_plan,
    carry_over,
    carry_reason,
    changed_outputs,
    plan_carry,
)
from hds.ods.layout53 import (
    MANUFACTURE_53,
    OVERVIEW_LINE,
    item_numbers,
    latest_revision,
    plan_sides,
    used_connectors,
)
from hds.ods.odf import Sheet, cell_runs
from hds.ods.plan import (
    CONTINUITY,
    ISOLATION,
    LABEL_LIST_HEAD,
    LABEL_LIST_SUFFIX,
    MANUFACTURE,
    NO_TEST,
    NO_TEST_ONE,
    ON_PAPER,
    OPEN_END,
    TEST_HEAD,
    TEST_WIDTHS,
    TO_FILL,
    LabelList,
    connector_label,
    label_list,
    lead_rows,
    plan_value_count,
    plan_value_counts,
    plan_values,
    register_problems,
    write_label_list,
    write_plan,
)
from hds.ods.results import (
    PlanResults,
    carried_results,
    copy_name,
    keep_old_plan,
    output_places,
    outputs_folder,
    plan_path,
    plan_results,
    results_head,
    results_short,
    results_summary,
    texts_note,
    written_results,
)
from hds.ods.retest import (
    HarnessRetest,
    ProjectRetest,
    Retest,
    RetestRow,
    default_plan,
    kept_copies,
    plan_harness,
    read_project_retest,
    read_retest,
    retest_name,
    with_filled_plan,
    write_retest,
)
from hds.ods.table import (
    empty_noted,
    forget_kept_texts,
    table_ods,
    table_sheet,
    tables_ods,
    titled_sheet,
)
from hds.ods.verify import verify_plan

__all__ = [
    "HarnessRetest",
    "ProjectRetest",
    "Retest",
    "RetestRow",
    "default_plan",
    "kept_copies",
    "plan_harness",
    "read_project_retest",
    "read_retest",
    "retest_name",
    "with_filled_plan",
    "write_retest",
    "lead_rows",
    "MANUFACTURE",
    "MANUFACTURE_53",
    "ON_PAPER",
    "plan_value_count",
    "plan_value_counts",
    "plan_values",
    "CONTINUITY",
    "ISOLATION",
    "LABEL_LIST_HEAD",
    "LABEL_LIST_SUFFIX",
    "LabelList",
    "NO_TEST",
    "NO_TEST_ONE",
    "OPEN_END",
    "OVERVIEW_LINE",
    "TEST_HEAD",
    "TEST_WIDTHS",
    "TO_FILL",
    "PlanCarry",
    "PlanResults",
    "Sheet",
    "carried_results",
    "cell_runs",
    "carries_plan",
    "carry_over",
    "carry_reason",
    "changed_outputs",
    "connector_label",
    "copy_name",
    "item_numbers",
    "keep_old_plan",
    "label_list",
    "latest_revision",
    "output_places",
    "outputs_folder",
    "plan_carry",
    "plan_path",
    "plan_results",
    "plan_sides",
    "register_problems",
    "results_head",
    "results_short",
    "results_summary",
    "table_ods",
    "table_sheet",
    "tables_ods",
    "titled_sheet",
    "empty_noted",
    "forget_kept_texts",
    "texts_note",
    "used_connectors",
    "verify_plan",
    "write_label_list",
    "write_plan",
    "written_results",
]

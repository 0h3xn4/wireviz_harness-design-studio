# SPDX-FileCopyrightText: 2026 0h3xn4
# SPDX-License-Identifier: GPL-3.0-only
"""The harness plan (`.ods`) and its independent verifier.

    write_plan(view, Path("bench_plan.ods"))   # -> the path
    verify_plan(Path("bench_plan.ods"), view)  # -> [] when the file holds what the view says

The writer is `hds.ods.plan` (on `hds.ods.odf`); the verifier `hds.ods.verify` imports neither."""

from hds.ods.plan import TO_FILL, write_plan
from hds.ods.verify import verify_plan

__all__ = ["TO_FILL", "verify_plan", "write_plan"]

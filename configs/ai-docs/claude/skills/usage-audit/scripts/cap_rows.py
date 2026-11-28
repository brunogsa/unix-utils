"""Write a run's capped measures to the counts file.

Importable module, not a CLI. A run with no PR has no per-PR
record, so its capped measures get a cap row of their own,
keyed by the run's opaque id.
"""

import importlib

defect_blame = importlib.import_module("defect_blame")
review_runs = importlib.import_module("review_runs")


def write_cap_row(counts_path, run, period_start):
    """Merge the run's cap row into the committed counts file.

    run_id must already be the run's 12-hex opaque id, and
    period_start the UTC time the run's period begins. The
    counts store refuses any key or value outside its fixed
    set, so no skill name or path gets in."""
    store = review_runs.learning_store()
    row = {key: getattr(run, key) for key in store.CAP_ROW_KEYS
           if key != "period_start"}
    row["period_start"] = period_start
    defect_blame.write_defect_rows(counts_path, {run.run_id: row})

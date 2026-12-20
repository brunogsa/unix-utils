import hashlib
from pathlib import Path

from quality_metrics.declaration import SOFT_METRIC_KEYS
from quality_metrics.mutation_policy import read_private_json
from quality_metrics.tools import ToolError


def file_digest(path):
    try:
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()
    except OSError as error:
        raise ToolError(f"cannot read report input {path}: {error}") from error


def measurement_inputs(options):
    return {
        "declaration_digest": options.declaration_digest,
        "layers_digest": file_digest(options.layers) if options.layers else None,
        "coverage_commit": options.coverage_commit,
        "coverage_reports": [[root, file_digest(path)] for path, root in options.coverage_lcov or []],
        "mutation_requested": options.mutation,
        "session_id": options.session_id,
        "map_dir": str(options.map_dir),
    }


def _has_report_shape(report):
    required_lists = (
        "measurements", "violations", "gate_input_violations", "asks", "sources",
        "resolved", "not_applicable", "unclaimed_files", *SOFT_METRIC_KEYS.values(),
    )
    if not all(isinstance(report.get(key), list) for key in required_lists):
        return False
    records = (*SOFT_METRIC_KEYS.values(), "mutants_not_run", "measurements", "violations",
               "gate_input_violations", "asks", "sources", "resolved", "not_applicable")
    valid_records = all(_is_record_list(report.get(key, [])) for key in records)
    return valid_records and type(report.get("holds_commit")) is bool and isinstance(report.get("debt"), dict)


def _is_record_list(rows):
    return isinstance(rows, list) and all(isinstance(row, dict) for row in rows)


def matching_report(filename, checkout, inputs):
    if not filename:
        return None
    try:
        report = read_private_json(filename, checkout, {})
        if report.get("report_inputs") == inputs and _has_report_shape(report):
            return report
    except (ToolError, RuntimeError, ValueError):
        pass
    return None

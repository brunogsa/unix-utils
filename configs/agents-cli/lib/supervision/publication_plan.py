from pathlib import Path
import runpy

from .activation import is_active
from .recovery import require


PARSER = Path(__file__).resolve().parents[2] / "scripts/plan_tasks/parse-pr-breakdown.py"


def _breakdown(section: dict, content: str) -> list[str]:
    lines = content.split("\n")
    unclosed = section["FENCES"]["find_unclosed_fence"](
        lines, closing_whitespace=section["FENCE_CLOSER_WHITESPACE"],
    )
    require(unclosed is None, "unclosed_plan_fence")
    headings = section["heading_rows"](lines, fence_lines=lines, prefix="## ")
    starts = [index for index in headings if lines[index].rstrip() == "## PR Breakdown"]
    require(len(starts) == 1, "expected_one_pr_breakdown")
    end = next((index for index in headings if index > starts[0]), len(lines))
    return lines[starts[0] + 1:end]


def _entries(parser: dict, content: str) -> dict:
    section = parser["PLAN_SECTION"]
    lines = _breakdown(section, content)
    try:
        entries = parser["parse_pr_rows"](lines)
    except section["PlanSectionError"] as error:
        raise ValueError("invalid_pr_breakdown") from error
    by_label = {entry.label: entry for entry in entries}
    require(len(by_label) == len(entries), "duplicate_pr_label")
    return by_label


def publication_parents(*, content: str, label: str, tasks: list[str]) -> dict:
    require(is_active(publication_plan=True), "verify_plan_parser")
    parser = runpy.run_path(str(PARSER))
    entries = _entries(parser, content)
    child = entries[label]
    planned = parser["read_task_list"](child.tasks)
    units = [unit.strip() for unit in planned.split(",")]
    require(sorted(units) == sorted(tasks), "plan_task_mismatch")
    parents = child.deps.split(",") if child.deps else []
    require(len(set(parents)) == len(parents) and label not in parents, "invalid_parents")
    return {parent: entries[parent].branch for parent in parents}

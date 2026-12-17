"""Whitebox tests: the spec template and the plan template hold
one criterion entry shape, read through the shared criterion
grammar module.

Usage:
  ./run-tests.py <this file>
"""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from plan_tasks import criterion_grammar as grammar
from quality_metrics.python_test_selection import checkout_scripts_dir

AGENTS_CLI = checkout_scripts_dir().parent
CRITERIA_SECTION = "Testable Acceptance Criteria"
SHARED_PARTS = ("title", "scenario", "proofs")
TEMPLATES = {
    "spec-template.md": AGENTS_CLI / "skills" / "spec-standards" / "assets" / "spec-template.md",
    "plan-template.md": AGENTS_CLI / "skills" / "plan-standards" / "assets" / "plan-template.md",
}


def _read_template(name):
    return TEMPLATES[name].read_text(encoding="utf-8")


def _entries(text):
    return grammar.read_entries(text, section=CRITERIA_SECTION)


def _shared_part_gaps(name, text):
    """One line per shared part a template's criterion entry
    lacks, naming the template, the entry and the part."""
    entries = _entries(text)
    if not entries:
        return [f"{name}: no criterion entry under '{CRITERIA_SECTION}'"]
    return [
        f"{name}: {entry.id} lacks its {part}"
        for entry in entries
        for part in SHARED_PARTS
        if part not in grammar.entry_shape(entry)
    ]


@pytest.mark.parametrize("kind", ["plan", "spec"])
def test_should_print_the_canonical_authoring_template_path_for_the_requested_kind(kind):
    script = AGENTS_CLI / "scripts" / "get-authoring-template.py"
    result = subprocess.run([str(script), kind], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [str(TEMPLATES[f"{kind}-template.md"])]


def test_should_parse_both_templates_criterion_entries_with_the_shared_grammar_module_and_find_the_same_title_scenario_and_proofs_parts():
    for name in TEMPLATES:
        text = _read_template(name)

        assert _shared_part_gaps(name, text) == []
        for entry in _entries(text):
            shared = tuple(part for part in grammar.entry_shape(entry) if part != "automated_tests")
            assert shared == SHARED_PARTS, f"{name}: {entry.id} holds {shared}"


@pytest.mark.parametrize("name", sorted(TEMPLATES))
def test_should_fail_naming_the_part_one_templates_criterion_entry_lacks(name):
    mutated = _read_template(name).replace(grammar.PROOFS_MARKER, "")

    gaps = _shared_part_gaps(name, mutated)

    assert gaps
    assert all(f"{name}: " in gap and gap.endswith("lacks its proofs") for gap in gaps)


def test_should_find_an_automated_tests_tree_in_the_plan_templates_entry_and_none_in_the_spec_templates():
    spec_shapes = [grammar.entry_shape(entry) for entry in _entries(_read_template("spec-template.md"))]
    plan_shapes = [grammar.entry_shape(entry) for entry in _entries(_read_template("plan-template.md"))]

    assert spec_shapes
    assert plan_shapes
    assert all("automated_tests" not in shape for shape in spec_shapes)
    assert all("automated_tests" in shape for shape in plan_shapes)

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quality_metrics.mutation_diff import changed_variant

PATH = "checkout.py"
HEADERS = f"--- {PATH}\n+++ {PATH}\n"
MULTI_HUNK = HEADERS + (
    "@@ -2,3 +2,3 @@\n"
    "     subtotal = price * quantity\n"
    "-    tax = subtotal * 0.08\n"
    "-    total = subtotal + tax\n"
    "+    tax = subtotal * 0.10\n"
    "+    total = subtotal - tax\n"
    "@@ -7 +7 @@\n"
    "-    return total\n"
    "+    return subtotal\n"
)


@pytest.mark.parametrize("ranges, expected", [
    pytest.param([(12, 12)], (12, "tax = subtotal * 0.10\n    total = subtotal - tax"), id="first-removed-line"),
    pytest.param([(13, 13)], (13, "tax = subtotal * 0.10\n    total = subtotal - tax"), id="last-removed-line"),
    pytest.param([(16, 16), (12, 13)], (12, "tax = subtotal * 0.10\n    total = subtotal - tax"),
                 id="earliest-of-multiple-ranges"),
    pytest.param([(16, 16)], (16, "return subtotal"), id="later-hunk"),
    pytest.param([(11, 11), (14, 15), (17, 18)], None, id="only-context-and-gaps"),
])
def test_maps_removed_lines_to_the_original_file_and_changed_ranges(ranges, expected):
    assert changed_variant(MULTI_HUNK, PATH, 10, ranges) == expected


def test_maps_a_removed_line_with_no_replacement():
    diff = HEADERS + "@@ -3 +2,0 @@\n-    validate(total)"

    assert changed_variant(diff, PATH, 10, [(12, 12)]) == (12, "")


def test_counts_context_after_a_replacement_before_the_next_removed_line():
    diff = HEADERS + (
        "@@ -2,4 +2,4 @@\n"
        "-    tax = subtotal * 0.08\n"
        "+    tax = subtotal * 0.10\n"
        "     validate(tax)\n"
        "-    return subtotal + tax\n"
        "+    return subtotal - tax\n"
        "     # end\n"
    )

    assert changed_variant(diff, PATH, 10, [(13, 13)]) == (13, "return subtotal - tax")


def test_an_identical_variant_has_no_changed_source_line():
    assert changed_variant("", PATH, 10, [(12, 12)]) is None


@pytest.mark.parametrize("diff, diagnostic", [
    pytest.param("--- total.py\n+++ total.py\n@@ -3 +3 @@\n-return tax\n+return total", f"diff headers do not match {PATH}", id="wrong-file"),
    pytest.param(HEADERS, "diff has no hunks", id="missing-hunk"),
    pytest.param(HEADERS + "unexpected\n@@ -3 +3 @@\n-return tax\n+return total", "unexpected diff line", id="preamble"),
    pytest.param(HEADERS + "@@ -3 +3 @@\nunexpected\n-return tax\n+return total", "unexpected diff line", id="invalid-hunk-body"),
    pytest.param(HEADERS + "@@ broken @@\n-return tax", "invalid diff hunk header", id="invalid-header"),
    pytest.param(HEADERS + "@@ -0 +1 @@\n-return tax\n+return total", "invalid diff hunk start", id="invalid-old-start"),
    pytest.param(HEADERS + "@@ -1 +0 @@\n-return tax\n+return total", "invalid diff hunk start", id="invalid-new-start"),
    pytest.param(HEADERS + "@@ -2,0 +3 @@\n+validate(total)", "insertion has no removed source line", id="insertion-only"),
    pytest.param(MULTI_HUNK + "@@ -9 +9,2 @@\n-return tax\n+return total", "diff hunk length does not match its header", id="later-hunk-truncated"),
    pytest.param(HEADERS + "@@ -2,2 +2 @@\n-return tax\n+return total", "diff hunk length does not match its header", id="old-count-too-large"),
])
def test_rejects_malformed_diff_even_if_an_earlier_hunk_overlaps(diff, diagnostic):
    with pytest.raises(ValueError) as error:
        changed_variant(diff, PATH, 10, [(12, 12)])
    assert str(error.value) == diagnostic

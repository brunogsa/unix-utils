"""Blackbox CLI tests for get-confirmed-findings.py.

Every case writes the legs' confirmed findings as JSON in
tmp_path, runs the script, and reads stdout, the rewritten
verdict file and the exit code back.

Usage:
  ./run-tests.py <this file>
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "get-confirmed-findings.py"
APPLY_LIST_SCRIPT = Path(__file__).parents[2] / "get-fix-apply-list.py"


def _finding(title, confidence, line=1, content="const a = 1;",
             severity="Nit"):
    return {
        "title": title,
        "severity": severity,
        "confidence": confidence,
        "sites": [{"path": "src/a.ts", "line": line, "content": content}],
    }


def _in_file(finding, path):
    finding["sites"][0]["path"] = path
    return finding


def _run(tmp_path, legs, skipped=(), verdict_text=None):
    legs_path = tmp_path / "legs.json"
    legs_path.write_text(json.dumps({"legs": legs, "skipped": list(skipped)}))
    command = [sys.executable, str(SCRIPT), str(legs_path)]
    if verdict_text is not None:
        verdict_path = tmp_path / "verdict.md"
        verdict_path.write_text(verdict_text)
        command += ["--verdict", str(verdict_path)]
    return subprocess.run(command, capture_output=True, text=True)


def _result(completed):
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def _titles(findings):
    return [finding["title"] for finding in findings]


def test_should_keep_the_4_ranked_highest_and_move_each_other_nit_to_the_dropped_section_when_the_merged_findings_carry_more_than_4_nits(tmp_path):
    leg = [
        _finding("Nit one", 0.95, line=1),
        _finding("Nit two", 0.90, line=2),
        _finding("Nit three", 0.88, line=3),
        _finding("Nit four", 0.86, line=4),
        _finding("Nit five", 0.82, line=5, content="return fifth;"),
    ]

    result = _result(_run(tmp_path, [leg]))

    assert _titles(result["findings"]) == [
        "Nit one", "Nit two", "Nit three", "Nit four",
    ]
    assert len(result["dropped"]) == 1
    dropped = result["dropped"][0]
    assert dropped["title"] == "Nit five"
    assert (dropped["path"], dropped["line"]) == ("src/a.ts", 5)
    assert dropped["stage"] == "nit cap"
    assert "Nit five" in dropped["text"]
    assert "src/a.ts:5" in dropped["text"]
    assert "nit cap" in dropped["text"]


def test_keeps_new_nits_ahead_of_more_confident_pre_existing_nits_when_the_cap_binds(tmp_path):
    new_nits = [_finding(f"New nit {n}", 0.85, line=n) for n in range(1, 4)]
    inherited_nits = [
        dict(_finding("Higher confidence inherited nit", 0.99, line=4), pre_existing=True),
        dict(_finding("Lower confidence inherited nit", 0.95, line=5), pre_existing=True),
    ]
    inherited_recommendation = dict(
        _finding("Inherited recommendation", 0.93, line=6, severity="Recommended"),
        pre_existing=True,
    )
    leg = inherited_nits + [inherited_recommendation] + new_nits

    result = _result(_run(tmp_path, [leg]))

    assert result["findings"] == [inherited_nits[0], inherited_recommendation, *new_nits]
    assert [(item["title"], item["stage"]) for item in result["dropped"]] == [
        ("Lower confidence inherited nit", "nit cap"),
    ]


def test_should_rank_only_findings_the_confirmation_pass_kept_when_the_legs_findings_merge(tmp_path):
    first_leg = [_finding("Nit a", 0.95, line=1), _finding("Nit b", 0.92, line=2),
                 _finding("Nit c", 0.90, line=3)]
    second_leg = [_finding("Nit d", 0.85, line=4),
                  _finding("Doubted nit", 0.60, line=5, content="doubted();")]

    result = _result(_run(tmp_path, [first_leg, second_leg]))

    assert _titles(result["findings"]) == ["Nit a", "Nit b", "Nit c", "Nit d"]
    assert [d["title"] for d in result["dropped"]] == ["Doubted nit"]
    assert result["dropped"][0]["stage"] == "confirmation"
    expected_hash = hashlib.sha256(b"doubted();").hexdigest()[:12]
    assert result["dropped"][0]["line_hash"] == expected_hash
    assert expected_hash in result["dropped"][0]["text"]


def test_should_write_them_under_a_dropped_heading_after_the_last_finding_when_the_verdict_file_carries_dropped_or_item_skipped_lines(tmp_path):
    verdict_text = (
        "## Findings\n"
        "\n"
        "### 3. 🟡 [Recommended][auto-review] Retry reuses the cached record\n"
        "\n"
        "The retry reads the stale record.\n"
    )
    leg = [_finding("Doubted nit", 0.50, line=7, content="stale();")]
    skipped = ["SKIPPED (already fixed) Side #9 - Rename the helper"]

    completed = _run(tmp_path, [leg], skipped=skipped, verdict_text=verdict_text)

    assert completed.returncode == 0, completed.stderr
    written = (tmp_path / "verdict.md").read_text()
    lines = written.splitlines()
    heading_index = lines.index("## Dropped")
    assert heading_index > lines.index(
        "### 3. 🟡 [Recommended][auto-review] Retry reuses the cached record"
    )
    section = lines[heading_index + 1:]
    assert any("Doubted nit" in line for line in section)
    assert any(line.endswith("SKIPPED (already fixed) Side #9 - Rename the helper")
               for line in section)
    finding_lines = lines[:heading_index]
    assert not any("Doubted nit" in line or "SKIPPED" in line
                   for line in finding_lines)
    apply_list = subprocess.run(
        [sys.executable, str(APPLY_LIST_SCRIPT), str(tmp_path / "verdict.md")],
        capture_output=True, text=True,
    )
    assert apply_list.stdout.split() == ["3"]


def test_should_make_its_dropped_line_name_the_stage_that_dropped_it_when_the_review_drops_a_finding(tmp_path):
    leg = [
        _finding("Nit one", 0.95, line=1),
        _finding("Nit two", 0.92, line=2),
        _finding("Nit three", 0.90, line=3),
        _finding("Nit four", 0.88, line=4),
        _finding("Nit over the cap", 0.85, line=5, content="over();"),
        _finding("Finding at seventy", 0.70, line=6, content="seventy();",
                 severity="Recommended"),
    ]
    skipped = ["Candidate at sixty-five - dropped by the protect self-drop"]

    completed = _run(tmp_path, [leg], skipped=skipped, verdict_text="## Findings\n")

    assert completed.returncode == 0, completed.stderr
    section = (tmp_path / "verdict.md").read_text().split("## Dropped")[1]
    stage_by_title = {}
    for title, stage in [("Nit over the cap", "nit cap"),
                         ("Finding at seventy", "confirmation"),
                         ("Candidate at sixty-five", "protect self-drop")]:
        lines = [line for line in section.splitlines() if title in line]
        assert len(lines) == 1
        stage_by_title[title] = stage in lines[0]
    assert all(stage_by_title.values()), stage_by_title


def test_should_keep_all_4_and_add_no_dropped_line_when_the_merged_findings_carry_exactly_4_nits(tmp_path):
    leg = [_finding(f"Nit {n}", 0.9 - n / 100, line=n) for n in range(1, 5)]

    completed = _run(tmp_path, [leg], verdict_text="## Findings\n")

    result = _result(completed)
    assert len(result["findings"]) == 4
    assert result["dropped"] == []
    section = (tmp_path / "verdict.md").read_text().split("## Dropped")[1]
    assert [line for line in section.splitlines() if line.strip()] == [
        "- 0 off-diff issues not raised"
    ]


def test_should_keep_the_nit_covering_more_sites_when_nits_tie_on_confidence_at_the_fourth_slot(tmp_path):
    one_site = _finding("One-site nit", 0.85, line=5, content="one();")
    three_sites = _finding("Three-site nit", 0.85, line=6, content="three();")
    three_sites["sites"] += [
        {"path": "src/b.ts", "line": 1, "content": "x"},
        {"path": "src/c.ts", "line": 1, "content": "y"},
    ]
    leg = [
        _finding("Nit 95", 0.95, line=1),
        _finding("Nit 90", 0.90, line=2),
        _finding("Nit 88", 0.88, line=3),
        one_site,
        three_sites,
    ]

    first = _result(_run(tmp_path, [leg]))
    second = _result(_run(tmp_path, [leg]))

    for result in (first, second):
        assert _titles(result["findings"]) == [
            "Nit 95", "Nit 90", "Nit 88", "Three-site nit",
        ]
        assert [d["title"] for d in result["dropped"]] == ["One-site nit"]


@pytest.mark.parametrize(
    "winner, loser",
    [
        (("src/a.py", 10, "Magic number"), ("src/b.py", 4, "Magic number")),
        (("src/B.py", 4, "Magic number"), ("src/a.py", 10, "Magic number")),
        (("src/a.py", 9, "Magic number"), ("src/a.py", 10, "Magic number")),
        (("src/a.py", 10, "Alpha rename"), ("src/a.py", 10, "Beta rename")),
    ],
    ids=["path order", "uppercase before lowercase", "line as a number",
         "title order"],
)
def test_should_keep_the_one_whose_first_site_s_path_sorts_first_by_unicode_codepoint_then_its_line_as_a_number_then_its_title_by_codepoint_when_nits_tie_on_confidence_and_sites_at_the_fourth_slot(tmp_path, winner, loser):
    top_three = [
        _in_file(_finding("Nit 95", 0.95, line=1), "src/z.py"),
        _in_file(_finding("Nit 90", 0.90, line=2), "src/z.py"),
        _in_file(_finding("Nit 88", 0.88, line=3), "src/z.py"),
    ]
    loser_first = [
        _in_file(_finding(title, 0.85, line=line, content="tied();"), path)
        for path, line, title in (loser, winner)
    ]

    result = _result(_run(tmp_path, [top_three + loser_first]))

    kept = result["findings"][3]
    assert (kept["sites"][0]["path"], kept["sites"][0]["line"],
            kept["title"]) == winner
    assert [(d["path"], d["line"], d["title"]) for d in result["dropped"]] == [loser]


def test_should_keep_it_when_the_confirmation_pass_rates_a_finding_at_exactly_80_percent_confidence(tmp_path):
    leg = [_finding("Finding at eighty", 0.8, severity="Recommended")]

    result = _result(_run(tmp_path, [leg], verdict_text="## Findings\n"))

    assert _titles(result["findings"]) == ["Finding at eighty"]
    assert result["dropped"] == []
    section = (tmp_path / "verdict.md").read_text().split("## Dropped")[1]
    assert [line for line in section.splitlines() if line.strip()] == [
        "- 0 off-diff issues not raised"
    ]


def test_should_keep_that_nit_dropped_and_cap_only_the_run_s_new_nits_when_a_re_run_leaves_a_dropped_nit_s_lines_unchanged(tmp_path):
    earlier_line = (
        "- Unused prop - ui/form.tsx:12 - dropped by the nit cap - line "
        + hashlib.sha256(b"<Form legacy />").hexdigest()[:12]
    )
    verdict_text = "## Findings\n\n## Dropped\n\n" + earlier_line + "\n"
    earlier_nit = _in_file(
        _finding("Unused prop", 0.99, line=12, content="<Form legacy />"),
        "ui/form.tsx",
    )
    new_nits = [_finding(f"New nit {n}", 0.9 - n / 100, line=n)
                for n in range(1, 5)]

    result = _result(_run(tmp_path, [[earlier_nit] + new_nits],
                          verdict_text=verdict_text))

    assert _titles(result["findings"]) == [f"New nit {n}" for n in range(1, 5)]
    assert result["dropped"] == []
    written = (tmp_path / "verdict.md").read_text()
    assert written.count(earlier_line) == 1


def test_should_make_the_dropped_section_hold_one_count_line_for_them_and_no_per_item_line_when_the_review_leaves_off_diff_issues_unraised(tmp_path):
    legs_path = tmp_path / "legs.json"
    off_diff_items = [
        {"title": "Legacy helper naming", "path": "billing/tax.py", "line": 88},
        {"title": "Old retry loop", "path": "billing/retry.py", "line": 14},
        {"title": "Stale comment", "path": "billing/notes.py", "line": 3},
        {"title": "Unchecked cast", "path": "ui/legacy.tsx", "line": 40},
        {"title": "Dead branch", "path": "ui/legacy.tsx", "line": 77},
    ]
    legs_path.write_text(json.dumps({"legs": [[]], "off_diff": off_diff_items}))
    verdict_path = tmp_path / "verdict.md"
    verdict_path.write_text("## Findings\n")

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(legs_path),
         "--verdict", str(verdict_path)],
        capture_output=True, text=True,
    )

    assert completed.returncode == 0, completed.stderr
    written = verdict_path.read_text()
    section = written.split("## Dropped")[1]
    assert section.splitlines().count("- 5 off-diff issues not raised") == 1
    assert len([line for line in section.splitlines() if line.strip()]) == 1
    for item in off_diff_items:
        assert item["title"] not in written
        assert item["path"] not in written


@pytest.mark.parametrize("off_diff", [None, []])
def test_should_write_the_dropped_section_with_a_zero_off_diff_count_line_when_the_review_raises_no_finding_and_drops_nothing(tmp_path, off_diff):
    legs_path = tmp_path / "legs.json"
    payload = {"legs": [[]]}
    if off_diff is not None:
        payload["off_diff"] = off_diff
    legs_path.write_text(json.dumps(payload))
    verdict_path = tmp_path / "verdict.md"
    verdict_path.write_text("## Findings\n")

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(legs_path),
         "--verdict", str(verdict_path)],
        capture_output=True, text=True,
    )

    result = _result(completed)
    assert result["findings"] == []
    section = verdict_path.read_text().split("## Dropped")[1]
    assert [line for line in section.splitlines() if line.strip()] == [
        "- 0 off-diff issues not raised"
    ]


def test_should_keep_a_leg_s_two_findings_with_one_title_and_first_site_distinct_when_an_earlier_leg_raised_the_same_finding(tmp_path):
    legs = [
        [_finding("Unused prop", 0.9)],
        [_finding("Unused prop", 0.85), _finding("Unused prop", 0.95)],
    ]

    result = _result(_run(tmp_path, legs))

    assert sorted(f["confidence"] for f in result["findings"]) == [0.9, 0.95]


def test_should_give_it_one_slot_at_the_higher_of_the_two_confidences_when_two_legs_raise_the_same_nit(tmp_path):
    shared_in_security_leg = _in_file(
        _finding("Unused prop", 0.85, line=12, content="<Form legacy />"),
        "ui/form.tsx",
    )
    shared_in_bug_leg = _in_file(
        _finding("Unused prop", 0.92, line=12, content="<Form legacy />"),
        "ui/form.tsx",
    )
    other_nits = [_finding(f"Other nit {n}", 0.9 - n / 100, line=n)
                  for n in range(1, 4)]

    result = _result(_run(tmp_path, [[shared_in_security_leg] + other_nits,
                                      [shared_in_bug_leg]]))

    assert len(result["findings"]) == 4
    shared = [f for f in result["findings"] if f["title"] == "Unused prop"]
    assert len(shared) == 1
    assert shared[0]["confidence"] == 0.92
    assert result["dropped"] == []


def test_should_drop_the_finding_whatever_its_confidence_when_the_confirmation_returns_a_drop_verdict(tmp_path):
    doubted = _finding("Retry reuses the cached record", 0.95, line=9,
                       content="cache.get(id);", severity="Recommended")
    doubted["verdict"] = "drop"

    result = _result(_run(tmp_path, [[doubted]], verdict_text="## Findings\n"))

    assert result["findings"] == []
    assert [d["title"] for d in result["dropped"]] == [
        "Retry reuses the cached record"
    ]
    assert result["dropped"][0]["stage"] == "confirmation"
    written = (tmp_path / "verdict.md").read_text()
    dropped_lines = [line for line in written.split("## Dropped")[1].splitlines()
                     if "Retry reuses the cached record" in line]
    assert len(dropped_lines) == 1
    assert "dropped by the confirmation" in dropped_lines[0]


def test_should_drop_it_never_rounding_the_confidence_up_to_0_80_if_the_confirmation_pass_rates_a_finding_at_0_795(tmp_path):
    borderline = _finding("Retry reuses the cached record", 0.795, line=9,
                          content="cache.get(id);", severity="Recommended")

    result = _result(_run(tmp_path, [[borderline]], verdict_text="## Findings\n"))

    assert result["findings"] == []
    assert [d["stage"] for d in result["dropped"]] == ["confirmation"]
    written = (tmp_path / "verdict.md").read_text()
    dropped_lines = [line for line in written.split("## Dropped")[1].splitlines()
                     if "Retry reuses the cached record" in line]
    assert len(dropped_lines) == 1
    assert "dropped by the confirmation" in dropped_lines[0]
    assert "0.795" in dropped_lines[0]


def test_should_match_the_dropped_line_by_title_path_and_line_content_and_keep_the_nit_dropped_when_a_re_run_shifts_a_dropped_nit_s_cited_line_without_changing_its_content(tmp_path):
    earlier_line = (
        "- Unused prop - ui/form.tsx:12 - dropped by the nit cap - line "
        + hashlib.sha256(b"<Form legacy />").hexdigest()[:12]
    )
    verdict_text = "## Findings\n\n## Dropped\n\n" + earlier_line + "\n"
    shifted = _in_file(
        _finding("Unused prop", 0.99, line=15, content="<Form legacy />"),
        "ui/form.tsx",
    )
    changed = _in_file(
        _finding("Unused prop", 0.99, line=15, content="<Form modern />"),
        "ui/form.tsx",
    )

    kept_dropped = _result(_run(tmp_path, [[shifted]], verdict_text=verdict_text))
    raised_again = _result(_run(tmp_path, [[changed]], verdict_text=verdict_text))

    assert kept_dropped["findings"] == []
    assert kept_dropped["dropped"] == []
    assert _titles(raised_again["findings"]) == ["Unused prop"]


def test_should_keep_the_one_its_leg_emitted_first_and_keep_both_as_distinct_findings_below_the_cap_when_two_distinct_nits_tie_on_confidence_sites_path_line_and_title_at_the_fourth_slot(tmp_path):
    others = [_finding(f"Other nit {n}", 0.95 - n / 100, line=20 + n)
              for n in range(1, 4)]
    first = _finding("Magic number", 0.85, line=10, content="x = 42")
    second = _finding("Magic number", 0.85, line=10, content="y = 42")

    capped = [_result(_run(tmp_path, [others + [first, second]]))
              for _ in range(2)]
    below_cap = _result(_run(tmp_path, [[first, second]]))

    for result in capped:
        kept = [f for f in result["findings"] if f["title"] == "Magic number"]
        assert [f["sites"][0]["content"] for f in kept] == ["x = 42"]
        assert [d["title"] for d in result["dropped"]] == ["Magic number"]
        assert result["dropped"][0]["stage"] == "nit cap"
    assert [f["sites"][0]["content"] for f in below_cap["findings"]] == [
        "x = 42", "y = 42",
    ]
    assert below_cap["dropped"] == []


def test_should_give_it_a_dropped_line_carrying_the_item_s_item_line_when_a_confirmation_returns_a_drop_verdict_on_an_item_derived_finding_whatever_its_confidence(tmp_path):
    from_item = _finding("Stale cache read", 0.95, line=9,
                         content="cache.get(id);", severity="Important")
    from_item["verdict"] = "drop"
    from_item["item"] = "#30"
    plain = _finding("Other doubt", 0.5, line=3, content="other();",
                     severity="Important")

    result = _result(_run(tmp_path, [[from_item, plain]],
                          verdict_text="## Findings\n"))

    by_title = {d["title"]: d for d in result["dropped"]}
    assert "**Item**: #30" in by_title["Stale cache read"]["text"]
    assert "**Item**" not in by_title["Other doubt"]["text"]
    written = (tmp_path / "verdict.md").read_text()
    section = written.split("## Dropped")[1].splitlines()
    item_lines = [line for line in section if "**Item**: #30" in line]
    assert len(item_lines) == 1
    assert "Stale cache read" in item_lines[0]
    assert "dropped by the confirmation at 0.95" in item_lines[0]


def test_should_drop_it_and_add_one_dropped_line_for_it_if_the_confirmation_pass_rates_a_finding_under_80_percent_confidence(tmp_path):
    doubted = _finding("Retry reuses the cached record", 0.7, line=9,
                       content="cache.get(id);", severity="Recommended")
    kept = _finding("Solid finding", 0.9, line=2, content="run();",
                    severity="Recommended")

    result = _result(_run(tmp_path, [[doubted, kept]],
                          verdict_text="## Findings\n"))

    assert _titles(result["findings"]) == ["Solid finding"]
    written = (tmp_path / "verdict.md").read_text()
    dropped_lines = [line for line in written.split("## Dropped")[1].splitlines()
                     if line.startswith("- ")
                     and "off-diff issues not raised" not in line]
    assert len(dropped_lines) == 1
    assert "Retry reuses the cached record" in dropped_lines[0]
    assert "src/a.ts:9" in dropped_lines[0]
    assert "dropped by the confirmation at 0.7" in dropped_lines[0]


def test_should_treat_every_finding_as_new_if_no_prior_verdict_file_exists_on_a_re_run(tmp_path):
    leg = [_finding(f"Nit {n}", 0.95 - n / 100, line=n,
                    content=f"line_{n}();") for n in range(1, 7)]
    legs_path = tmp_path / "legs.json"
    legs_path.write_text(json.dumps({"legs": [leg]}))
    missing_verdict = tmp_path / "deleted-verdict.md"

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(legs_path),
         "--verdict", str(missing_verdict)],
        capture_output=True, text=True,
    )

    result = _result(completed)
    assert _titles(result["findings"]) == [f"Nit {n}" for n in range(1, 5)]
    assert [d["title"] for d in result["dropped"]] == ["Nit 5", "Nit 6"]
    assert all(d["stage"] == "nit cap" for d in result["dropped"])
    written = missing_verdict.read_text()
    assert written.count("dropped by the nit cap") == 2


def test_should_separate_each_dropped_line_from_the_next_by_exactly_one_blank_line_when_two_findings_are_dropped(tmp_path):
    leg = [
        _finding("Retry reuses the cached record", 0.6, line=9, content="cache.get(id);"),
        _finding("Totals round the remainder cent early", 0.5, line=31, content="round(total);"),
    ]

    result = _result(_run(tmp_path, [leg], verdict_text="## Findings\n"))

    section = (tmp_path / "verdict.md").read_text().split("## Dropped\n")[1]
    first, second = [entry["text"] for entry in result["dropped"]]
    assert section == f"\n{first}\n\n{second}\n\n- 0 off-diff issues not raised\n"


def test_should_exit_2_naming_the_file_when_the_legs_file_is_not_json(tmp_path):
    legs_path = tmp_path / "legs.json"
    legs_path.write_text("not json")

    completed = subprocess.run(
        [sys.executable, str(SCRIPT), str(legs_path)],
        capture_output=True, text=True,
    )

    assert completed.returncode == 2
    assert str(legs_path) in completed.stderr

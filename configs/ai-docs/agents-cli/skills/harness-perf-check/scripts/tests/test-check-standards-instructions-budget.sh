#!/usr/bin/env bash
# test-check-standards-instructions-budget.sh - Tests
# check.sh's instructions-budget gates for *-standards
# skills: every one must declare the key, and the declared
# values must sum within the shared budget.
#
# A zero-padded value such as 090 counts as decimal, not
# octal, and a skill lists as over once its count passes
# its own value.
#
# Usage:
#   bash test-check-standards-instructions-budget.sh
#
# These assert the missing-instructions-budget section, the
# declared-budget total row, the over-budget listing, AND
# the exit code.
#
# The exit code is only this gate's own signal while the
# fixture trips no other budget, so new_fixture() writes a
# CLAUDE.md that already satisfies every other check.
#
# A future budget change that dirties it fails the
# exits-zero assertions loudly, rather than quietly turning
# the exits-non-zero ones into tautologies.
#
# check.sh always audits $HOME/.claude/agents, so an
# unrelated edit anywhere in the live agents dir (e.g.
# another session mid-edit) used to flip the exits-zero
# assertions.
#
# lib-fake-home.sh builds and tears down the fake HOME these
# run under; see that file for the full reasoning.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CHECK="$SCRIPT_DIR/../check.sh"

source "$SCRIPT_DIR/lib-fake-home.sh"
source "$SCRIPT_DIR/lib-report.sh"

passed=0
failed=0

assert_eq() {
    local label=$1 expected=$2 actual=$3
    if [ "$expected" = "$actual" ]; then
        passed=$((passed + 1))
        echo "  ✓ $label"
    else
        failed=$((failed + 1))
        echo "  ✗ $label"
        echo "      expected: [$expected]"
        echo "      actual:   [$actual]"
    fi
}

# Build a fixture tree and return its path.
#
# `skills/` must exist or check.sh hard-fails before it ever
# reaches the check under test.
new_fixture() {
    local d
    d=$(mktemp -d)
    mkdir -p "$d/skills"
    cat > "$d/CLAUDE.md" <<'EOF'
# Principles

- [Instruction] Highlight every assumption you make.
  - [Why] Unspoken assumptions silently drive the wrong outcome.
EOF
    echo "$d"
}

# Write a SKILL.md under the fixture, content from stdin.
write_skill() {
    local dir=$1 name=$2
    mkdir -p "$dir/skills/$name"
    cat > "$dir/skills/$name/SKILL.md"
}

# Write a standards skill declaring the given budget line
# (empty string = no line) with one [Instruction].
write_standards() {
    local dir=$1 name=$2 budget_line=$3
    {
        echo "---"
        echo "name: $name"
        echo 'description: "Demo standards skill."'
        [ -n "$budget_line" ] && echo "$budget_line"
        echo "---"
        echo
        echo "- [Instruction] Never bundle unrelated changes into one commit."
        echo "  - [Why] A mixed commit cannot be reverted without losing the unrelated half."
    } | write_skill "$dir" "$name"
}

# Run check.sh on the fixture and echo the
# missing-instructions-budget section's bullet lines.
run_check() {
    local dir=$1
    HOME="$FAKE_HOME" bash "$CHECK" "$dir" 2>/dev/null \
        | report_section_lines '^## \*-standards skills with no `instructions-budget`'
}

# Run check.sh on the fixture and echo its exit code.
run_check_status() {
    local dir=$1
    HOME="$FAKE_HOME" bash "$CHECK" "$dir" >/dev/null 2>&1
    echo $?
}

it_should_flag_a_standards_skill_that_declares_no_instructions_budget() {
    echo "it_should_flag_a_standards_skill_that_declares_no_instructions_budget"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" ""
    assert_eq "flags the skill" "- foo-standards" "$(run_check "$d")"
    assert_eq "exits non-zero" "1" "$(run_check_status "$d")"
    rm -rf "$d"
}

it_should_stay_silent_when_a_standards_skill_declares_its_instructions_budget() {
    echo "it_should_stay_silent_when_a_standards_skill_declares_its_instructions_budget"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 5"
    assert_eq "no findings" "" "$(run_check "$d")"
    assert_eq "exits zero" "0" "$(run_check_status "$d")"
    rm -rf "$d"
}

it_should_ignore_an_ordinary_skill_that_declares_no_instructions_budget() {
    echo "it_should_ignore_an_ordinary_skill_that_declares_no_instructions_budget"
    local d; d=$(new_fixture)
    write_skill "$d" "plain-skill" <<'EOF'
---
name: plain-skill
description: "Demo ordinary skill."
---

- [Instruction] Never bundle unrelated changes into one commit.
  - [Why] A mixed commit cannot be reverted without losing the unrelated half.
EOF
    assert_eq "no findings" "" "$(run_check "$d")"
    assert_eq "exits zero" "0" "$(run_check_status "$d")"
    rm -rf "$d"
}

# Run check.sh on the fixture and echo the declared-budget
# total row's measured and status cells, e.g. "200 OK".
run_total_row() {
    local dir=$1
    HOME="$FAKE_HOME" bash "$CHECK" "$dir" 2>/dev/null | awk -F'|' '
        /declared instructions-budget total/ {
            gsub(/^ +| +$/, "", $3); gsub(/^ +| +$/, "", $5)
            print $3 " " $5
        }
    '
}

# Run check.sh on the fixture and echo the over-budget
# listing's bullet lines.
run_over_budget_list() {
    local dir=$1
    HOME="$FAKE_HOME" bash "$CHECK" "$dir" 2>/dev/null \
        | report_section_lines '^## Skills over their `instructions-budget`'
}

it_should_report_the_declared_budget_total_as_ok_when_the_standards_skills_declare_exactly_200() {
    echo "it_should_report_the_declared_budget_total_as_ok_when_the_standards_skills_declare_exactly_200"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 120"
    write_standards "$d" "bar-standards" "instructions-budget: 80"
    assert_eq "total row" "200 OK" "$(run_total_row "$d")"
    assert_eq "exits zero" "0" "$(run_check_status "$d")"
    rm -rf "$d"
}

it_should_enforce_the_measured_standards_budget_at_200() {
    local d name report status
    d=$(new_fixture)
    for name in one two three four; do
        write_standards "$d" "$name-standards" "instructions-budget: 50"
        awk 'BEGIN { for (i=1; i<=49; i++) print "- [Instruction] Verify case " i ".\n  - [Why] Each case exercises a distinct input." }' \
            >> "$d/skills/$name-standards/SKILL.md"
    done
    report=$(HOME="$FAKE_HOME" bash "$CHECK" "$d")
    status=$?
    assert_eq "measured 200 passes" "0" "$status"
    assert_eq "measured 200 reported" "| 200 | 200 | OK |" \
        "$(printf '%s\n' "$report" | grep -F '| *-standards [Instruction] total' | cut -d'|' -f3- | sed 's/^/|/')"
    echo "- [Instruction] Verify the additional case." >> "$d/skills/one-standards/SKILL.md"
    report=$(HOME="$FAKE_HOME" bash "$CHECK" "$d")
    status=$?
    assert_eq "measured 201 fails" "1" "$status"
    assert_eq "measured 201 reported" "| 201 | 200 | OVER |" \
        "$(printf '%s\n' "$report" | grep -F '| *-standards [Instruction] total' | cut -d'|' -f3- | sed 's/^/|/')"
    rm -rf "$d"
}

it_should_exclude_specialized_standards_from_both_totals_and_check_their_own_budgets() {
    echo "it_should_exclude_specialized_standards_from_both_totals_and_check_their_own_budgets"
    local d; d=$(new_fixture)
    local excluded="skill-standards agent-standards agents-md-standards glossary-standards plan-authoring-standards spec-authoring-standards"
    write_standards "$d" "foo-standards" "instructions-budget: 200"
    write_standards "$d" "skill-standards" "instructions-budget: 90"
    write_standards "$d" "agent-standards" "instructions-budget: 90"
    write_standards "$d" "agents-md-standards" "instructions-budget: 1"
    write_standards "$d" "glossary-standards" "instructions-budget: 4"
    write_standards "$d" "plan-authoring-standards" "instructions-budget: 1"
    write_standards "$d" "spec-authoring-standards" "instructions-budget: 1"
    cat >> "$d/skills/agents-md-standards/SKILL.md" <<'EOF'

- [Instruction] Document exact commands for important workflows.
  - [Why] A plausible substitute can skip the required check.
EOF
    local report
    report=$(HOME="$FAKE_HOME" bash "$CHECK" "$d")
    assert_eq "declared subtotal" "| *-standards declared instructions-budget total (excl. $excluded) | 200 | 200 | OK |" \
        "$(printf '%s\n' "$report" | grep -F '| *-standards declared instructions-budget total (')"
    assert_eq "measured subtotal" "| *-standards [Instruction] total (excl. $excluded) | 1 | 200 | OK |" \
        "$(printf '%s\n' "$report" | grep -F '| *-standards [Instruction] total (')"
    assert_eq "glossary budget" "| glossary-standards [Instruction] count | 1 | 4 | OK |" \
        "$(printf '%s\n' "$report" | grep -F '| glossary-standards [Instruction] count |')"
    assert_eq "plan budget" "| plan-authoring-standards [Instruction] count | 1 | 1 | OK |" \
        "$(printf '%s\n' "$report" | grep -F '| plan-authoring-standards [Instruction] count |')"
    assert_eq "spec budget" "| spec-authoring-standards [Instruction] count | 1 | 1 | OK |" \
        "$(printf '%s\n' "$report" | grep -F '| spec-authoring-standards [Instruction] count |')"
    assert_eq "individual overage" "- agents-md-standards: 2 [Instruction] (>1 budget)" \
        "$(printf '%s\n' "$report" | grep -F -- '- agents-md-standards: 2 [Instruction] (>1 budget)')"
    rm -rf "$d"
}

it_should_keep_the_declared_budget_total_ok_when_a_subtotal_excluded_standards_skill_declares_no_budget() {
    echo "it_should_keep_the_declared_budget_total_ok_when_a_subtotal_excluded_standards_skill_declares_no_budget"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 200"
    write_standards "$d" "skill-standards" ""
    assert_eq "total row" "200 OK" "$(run_total_row "$d")"
    rm -rf "$d"
}

it_should_report_the_declared_budget_total_as_over_when_the_standards_skills_declare_201() {
    echo "it_should_report_the_declared_budget_total_as_over_when_the_standards_skills_declare_201"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 121"
    write_standards "$d" "bar-standards" "instructions-budget: 80"
    assert_eq "total row" "201 OVER" "$(run_total_row "$d")"
    assert_eq "exits non-zero" "1" "$(run_check_status "$d")"
    rm -rf "$d"
}

it_should_report_the_declared_budget_total_as_over_when_a_standards_skill_declares_no_budget() {
    echo "it_should_report_the_declared_budget_total_as_over_when_a_standards_skill_declares_no_budget"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 50"
    write_standards "$d" "bar-standards" ""
    assert_eq "total row" "50 OVER" "$(run_total_row "$d")"
    rm -rf "$d"
}

it_should_report_the_declared_budget_total_as_over_when_a_standards_skills_budget_is_not_a_whole_number() {
    echo "it_should_report_the_declared_budget_total_as_over_when_a_standards_skills_budget_is_not_a_whole_number"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 50"
    write_standards "$d" "bar-standards" "instructions-budget: 12.5"
    assert_eq "total row" "50 OVER" "$(run_total_row "$d")"
    rm -rf "$d"
}

it_should_read_a_zero_padded_standards_budget_as_decimal_and_report_the_total_as_over() {
    echo "it_should_read_a_zero_padded_standards_budget_as_decimal_and_report_the_total_as_over"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 120"
    write_standards "$d" "bar-standards" "instructions-budget: 090"
    assert_eq "total row" "210 OVER" "$(run_total_row "$d")"
    assert_eq "exits non-zero" "1" "$(run_check_status "$d")"
    rm -rf "$d"
}

it_should_keep_a_standards_skill_off_the_over_budget_list_while_its_count_sits_at_its_own_declared_budget() {
    echo "it_should_keep_a_standards_skill_off_the_over_budget_list_while_its_count_sits_at_its_own_declared_budget"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 1"
    assert_eq "no listing" "" "$(run_over_budget_list "$d")"
    rm -rf "$d"
}

it_should_list_a_standards_skill_as_over_budget_once_its_count_passes_its_own_declared_budget() {
    echo "it_should_list_a_standards_skill_as_over_budget_once_its_count_passes_its_own_declared_budget"
    local d; d=$(new_fixture)
    write_standards "$d" "foo-standards" "instructions-budget: 0"
    assert_eq "lists the skill" "- foo-standards: 1 [Instruction] (>0 budget)" "$(run_over_budget_list "$d")"
    rm -rf "$d"
}

it_should_flag_a_standards_skill_that_declares_no_instructions_budget
it_should_stay_silent_when_a_standards_skill_declares_its_instructions_budget
it_should_ignore_an_ordinary_skill_that_declares_no_instructions_budget
it_should_report_the_declared_budget_total_as_ok_when_the_standards_skills_declare_exactly_200
it_should_enforce_the_measured_standards_budget_at_200
it_should_exclude_specialized_standards_from_both_totals_and_check_their_own_budgets
it_should_keep_the_declared_budget_total_ok_when_a_subtotal_excluded_standards_skill_declares_no_budget
it_should_report_the_declared_budget_total_as_over_when_the_standards_skills_declare_201
it_should_report_the_declared_budget_total_as_over_when_a_standards_skill_declares_no_budget
it_should_report_the_declared_budget_total_as_over_when_a_standards_skills_budget_is_not_a_whole_number
it_should_read_a_zero_padded_standards_budget_as_decimal_and_report_the_total_as_over
it_should_keep_a_standards_skill_off_the_over_budget_list_while_its_count_sits_at_its_own_declared_budget
it_should_list_a_standards_skill_as_over_budget_once_its_count_passes_its_own_declared_budget

echo
echo "$passed passed, $failed failed"
[ "$failed" -eq 0 ]

#!/usr/bin/env bash
# test-extract-md-sections.sh - plain-bash test file for
# extract-md-sections.py.
#
# Usage:
#   bash test-extract-md-sections.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.
# No bats dependency by design, matching the other scripts in
# this skill's test suite.
#
# Fixtures cover the reshaped doc layout: a human body, then a
# literal H1 "# Appendix" line, then AI-only "## " sections.
#
# A separate fixture covers a plain doc with no Appendix marker
# at all, proving the un-reshaped extract-to-EOF behavior still
# holds.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/extract-md-sections.py"

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT

pass_count=0
fail_count=0

# assert_eq - inline assert helper: compares expected vs actual,
# prints ok/not-ok.
assert_eq() {
  local description="$1" expected="$2" actual="$3"
  if [ "$expected" = "$actual" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  expected: %s\n  actual:   %s\n' "$description" "$expected" "$actual"
  fi
}

# assert_contains - inline assert helper: fails unless haystack
# contains needle verbatim.
assert_contains() {
  local description="$1" haystack="$2" needle="$3"
  if [[ "$haystack" == *"$needle"* ]]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  needle not found: %s\n' "$description" "$needle"
  fi
}

# assert_not_contains - inline assert helper: fails when
# haystack contains needle.
assert_not_contains() {
  local description="$1" haystack="$2" needle="$3"
  if [[ "$haystack" != *"$needle"* ]]; then
    pass_count=$((pass_count + 1))
    printf 'ok - %s\n' "$description"
  else
    fail_count=$((fail_count + 1))
    printf 'not ok - %s\n  unwanted needle found: %s\n' "$description" "$needle"
  fi
}

reshaped_doc="$work_dir/plan_fixture.md"
cat > "$reshaped_doc" <<'EOF'
# plan_fixture

## Open Questions

- none

Here is the closing line of the last human-body section.

# Appendix

## Task Details

- appendix-only content that must never leak into Open Questions

## Technical Decisions

- another appendix-only section
EOF

out=$("$SCRIPT" "$reshaped_doc" "Open Questions")
assert_not_contains \
  "should stop the wanted section at the literal '# Appendix' line, not bleed into appendix content" \
  "$out" "appendix-only content"
assert_not_contains \
  "should never print the literal '# Appendix' boundary line itself" \
  "$out" "# Appendix"
assert_contains \
  "should still keep the wanted section's own body up to the Appendix boundary" \
  "$out" "Here is the closing line"

fenced_doc="$work_dir/plan_fenced.md"
cat > "$fenced_doc" <<'EOF'
# plan_fixture

## General Flow

```bash
# a bash comment, not a markdown heading
echo "still inside the fenced block"
```

More prose after the fence, still in General Flow.

# Appendix

## Task Details

- appendix-only content
EOF

out=$("$SCRIPT" "$fenced_doc" "General Flow")
assert_contains \
  "should not treat a '# comment' line inside a fenced code block as the Appendix boundary" \
  "$out" "# a bash comment, not a markdown heading"
assert_contains \
  "should keep fenced-block content after the bash comment line" \
  "$out" 'echo "still inside the fenced block"'
assert_contains \
  "should keep prose after the fence, still stopping before the real Appendix boundary" \
  "$out" "More prose after the fence"
assert_not_contains \
  "should still stop at the real Appendix boundary once the fence has closed" \
  "$out" "appendix-only content"
assert_not_contains \
  "should never print the literal '# Appendix' boundary line itself, even after a fenced block" \
  "$out" "# Appendix"

fenced_heading_doc="$work_dir/plan_fenced_heading.md"
cat > "$fenced_heading_doc" <<'EOF'
# plan_fixture

## Wanted Section

Body line one.

```markdown
## Not Wanted Section
```

Body line two, still inside Wanted Section.

## Not Wanted Section

Real section content that must never appear.
EOF

out=$("$SCRIPT" "$fenced_heading_doc" "Wanted Section")
assert_contains \
  "should not end the wanted section at a '## ' line that only appears inside a fenced code block" \
  "$out" "Body line two, still inside Wanted Section."
assert_not_contains \
  "should never pull in the real (non-fenced) Not Wanted Section that follows" \
  "$out" "Real section content that must never appear."

tilde_fenced_heading_doc="$work_dir/plan_tilde_fenced_heading.md"
cat > "$tilde_fenced_heading_doc" <<'EOF'
# plan_fixture

## Wanted Section

Body line one.

~~~markdown
## Not Wanted Section
~~~

Body line two, still inside Wanted Section.

## Not Wanted Section

Real section content that must never appear.
EOF

out=$("$SCRIPT" "$tilde_fenced_heading_doc" "Wanted Section")
assert_contains \
  "should not end the wanted section at a '## ' line that only appears inside a ~~~-fenced code block" \
  "$out" "Body line two, still inside Wanted Section."
assert_not_contains \
  "should never pull in the real (non-fenced) Not Wanted Section that follows, even past a ~~~ fence" \
  "$out" "Real section content that must never appear."

no_appendix_doc="$work_dir/plan_no_appendix.md"
cat > "$no_appendix_doc" <<'EOF'
# plan_fixture

## Task Design

- row one
- row two
EOF

out=$("$SCRIPT" "$no_appendix_doc" "Task Design")
assert_contains \
  "should keep extracting to EOF on a doc with no '# Appendix' marker at all" \
  "$out" "row two"

unclosed_backtick_doc="$work_dir/plan_unclosed_backtick.md"
cat > "$unclosed_backtick_doc" <<'EOF'
# plan_fixture

## Wanted Section

Body line one.

```
Unclosed fence content.
EOF

"$SCRIPT" "$unclosed_backtick_doc" "Wanted Section" >/dev/null 2>"$work_dir/stderr-backtick.txt"
rc_backtick=$?
assert_eq "should fail closed when a \`\`\` fence is left open at EOF (exit code)" "1" "$rc_backtick"
assert_contains "should name the fence in the diagnostic" "$(cat "$work_dir/stderr-backtick.txt")" "unclosed code fence"

unclosed_tilde_doc="$work_dir/plan_unclosed_tilde.md"
cat > "$unclosed_tilde_doc" <<'EOF'
# plan_fixture

## Wanted Section

Body line one.

~~~
Unclosed fence content.
EOF

"$SCRIPT" "$unclosed_tilde_doc" "Wanted Section" >/dev/null 2>"$work_dir/stderr-tilde.txt"
rc_tilde=$?
assert_eq "should fail closed when a ~~~ fence is left open at EOF (exit code)" "1" "$rc_tilde"

nested_longer_doc="$work_dir/plan_nested_longer.md"
cat > "$nested_longer_doc" <<'EOF'
# plan_fixture

## Wanted Section

Before the nested block.

`````markdown
````mermaid
## Heading quoted as sample markup inside the nested block
````
`````

After the nested block.

## Other Section

Not wanted.
EOF

nested_longer_out=$("$SCRIPT" "$nested_longer_doc" "Wanted Section" 2>/dev/null)
assert_eq "should keep the whole section when a five-backtick fence wraps a four-backtick sample that quotes a '## ' line (exit code)" "0" "$?"
assert_contains "should keep the body after a nested four-backtick sample inside a five-backtick fence" "$nested_longer_out" "After the nested block."
assert_not_contains "should still stop at the next real heading after the nested fences" "$nested_longer_out" "Not wanted."

info_string_doc="$work_dir/plan_info_string.md"
cat > "$info_string_doc" <<'EOF'
# plan_fixture

## Wanted Section

```
```mermaid
## Heading quoted as sample markup inside the fence
```

After the info-string line.

## Other Section

Not wanted.
EOF

info_string_out=$("$SCRIPT" "$info_string_doc" "Wanted Section" 2>/dev/null)
assert_contains "should not close a fence on an inner line that carries an info string" "$info_string_out" "After the info-string line."

(
  cd "$script_dir/.." &&
    env -i PATH="$PATH" CDPATH=. scripts/extract-md-sections.py \
      "$no_appendix_doc" "Task Design"
) >"$work_dir/relative.out"
assert_eq "should exit successfully for a scripts-relative command when CDPATH is exported" \
  "0" "$?"
printf '%s\n' '## Task Design' '' '- row one' '- row two' >"$work_dir/relative.expected"
cmp -s "$work_dir/relative.expected" "$work_dir/relative.out"
assert_eq "should print exact section bytes for a scripts-relative command when CDPATH is exported" \
  "0" "$?"

printf '%s\n' '## Wanted' 'Literal filename' >"$work_dir/-fixture.md"
literal_out=$(
  cd "$work_dir" &&
    env -i PATH="$PATH" "$SCRIPT" "-fixture.md" "Wanted"
)
assert_eq "should extract a document whose filename begins with a hyphen" \
  $'## Wanted\nLiteral filename' "$literal_out"

partial_out=$("$SCRIPT" "$no_appendix_doc" "Missing" "Task Design" 2>"$work_dir/partial.err")
assert_eq "should return success when only one requested section exists" "0" "$?"
assert_eq "should print the matching section on a partial match" \
  $'## Task Design\n\n- row one\n- row two' "$partial_out"
assert_eq "should warn about the absent title on a partial match" \
  "warning: section not found: '## Missing'" "$(cat "$work_dir/partial.err")"

expected_usage="$script_dir/tests/fixtures/extract-md-sections-usage.txt"
env -i PATH="$PATH" "$SCRIPT" --help >"$work_dir/help.out" 2>"$work_dir/help.err"
assert_eq "should exit successfully for help without a document" "0" "$?"
diff -u "$expected_usage" "$work_dir/help.out"
assert_eq "should print the complete usage for help" "0" "$?"
assert_eq "should write help to stdout only" "" "$(cat "$work_dir/help.err")"

assert_extraction_failure() {
  local description="$1" expected_status="$2" expected_stderr="$3"
  shift 3
  (
    cd "$work_dir" &&
      env -i PATH="$PATH" "$SCRIPT" "$@"
  ) >"$work_dir/failure.out" 2>"$work_dir/failure.err"
  assert_eq "$description (exit status)" "$expected_status" "$?"
  cmp -s /dev/null "$work_dir/failure.out"
  assert_eq "$description (empty stdout)" "0" "$?"
  diff -u "$expected_stderr" "$work_dir/failure.err"
  assert_eq "$description (exact stderr)" "0" "$?"
}

{
  printf '%s\n' 'error: missing <file> argument'
  cat "$expected_usage"
} >"$work_dir/no-file-argument.expected"
assert_extraction_failure "should print the missing file argument error and usage" \
  "1" "$work_dir/no-file-argument.expected"

printf '%s\n' 'error: file not found: missing.md' >"$work_dir/missing-file.expected"
assert_extraction_failure "should name the document when it does not exist" \
  "1" "$work_dir/missing-file.expected" "missing.md" "Context"

printf '%s\n' '## Context' 'Release overview' >"$work_dir/draft.md"
{
  printf '%s\n' 'error: name at least one section title to extract'
  cat "$expected_usage"
} >"$work_dir/no-title-argument.expected"
assert_extraction_failure "should print the missing section title error and usage" \
  "1" "$work_dir/no-title-argument.expected" "draft.md"

cat >"$work_dir/no-matching-section.expected" <<'EOF'
warning: section not found: '## context'
warning: section not found: '## Unknown'
warning: no requested section matched in draft.md
hint: list sections with  grep -n '^## ' "draft.md"
EOF
assert_extraction_failure "should warn in request order when none of the titles match" \
  "2" "$work_dir/no-matching-section.expected" "draft.md" "context" "Unknown"

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]

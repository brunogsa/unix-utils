#!/usr/bin/env bash
set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-pr-template-headings.py"

work_dir=$(mktemp -d)
trap 'rm -rf "$work_dir"' EXIT

pass_count=0
fail_count=0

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

run_script_in_locale() {
  local locale_setting="$1"
  shift
  local out_file="$work_dir/stdout.txt"
  local err_file="$work_dir/stderr.txt"
  VERDICT_EXIT=0
  env -i PATH="$PATH" "$locale_setting" "$SCRIPT" "$@" >"$out_file" 2>"$err_file" || VERDICT_EXIT=$?
  VERDICT_ERR=$(cat "$err_file")
  VERDICT_OUT=$(cat "$out_file")
}

run_script() {
  run_script_in_locale LC_ALL=C "$@"
}

write_md() {
  local name="$1" content="$2"
  local path="$work_dir/$name.md"
  printf '%s\n' "$content" > "$path"
  printf '%s' "$path"
}

TEMPLATE='### Link do Linear

- [ACME-XXX](https://linear.app/acme/issue/ACME-XXX/)

### Contexto do PR

<!--
Use esse espaço para explicar brevemente aos revisores o que eles precisam saber
-->

#### Lista do que foi feito:

#### Sobre a solução

### Checklist

- [ ] Foi testado localmente

### Imagens, PrintScreens, vídeos

### Referências: artigos, documentação'

it_should_pass_a_body_holding_every_template_heading_in_order_with_extra_headings_between() {
  local template body
  template=$(write_md "template" "$TEMPLATE")
  body=$(write_md "body-in-order" '### Link do Linear

- [ACME-1042](https://linear.app/acme/issue/ACME-1042/)

### Contexto do PR

Adds a dependency failures alarm.

#### Lista do que foi feito:

- Adds the alarm

#### Sobre a solução

##### Funcionais

##### Técnicas

### Checklist

- [x] Foi testado localmente

### Evidências

12 tests added.

### Imagens, PrintScreens, vídeos

### Referências: artigos, documentação

## Apêndice - leitura opcional

### Technical Decisions')
  run_script "$body" "$template"
  assert_eq "should pass a body holding every template heading in template order, with extra headings between them (exit code)" "0" "$VERDICT_EXIT"
  assert_eq "should report the required heading count on stdout" "PASS: all 7 template headings present, in template order" "$VERDICT_OUT"
}

it_should_fail_a_body_missing_one_template_heading_and_name_it() {
  local template body
  template=$(write_md "template" "$TEMPLATE")
  body=$(write_md "body-missing" '### Link do Linear

### Contexto do PR

#### Lista do que foi feito:

### Checklist

### Imagens, PrintScreens, vídeos

### Referências: artigos, documentação')
  run_script "$body" "$template"
  assert_eq "should fail a body missing one template heading (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the missing template heading on stderr" "1" "$(printf '%s\n' "$VERDICT_ERR" | grep -c 'missing.*#### Sobre a solução')"
}

it_should_fail_a_body_with_template_headings_out_of_order_and_name_the_first_misplaced_one() {
  local template body
  template=$(write_md "template" "$TEMPLATE")
  body=$(write_md "body-out-of-order" '### Link do Linear

### Contexto do PR

#### Lista do que foi feito:

#### Sobre a solução

### Imagens, PrintScreens, vídeos

### Checklist

### Referências: artigos, documentação')
  run_script "$body" "$template"
  assert_eq "should fail a body holding every template heading but out of template order (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the first template heading found out of order on stderr" "1" "$(printf '%s\n' "$VERDICT_ERR" | grep -c 'out of order.*### Imagens, PrintScreens, vídeos')"
}

it_should_not_require_a_heading_that_sits_inside_a_fenced_code_block_of_the_template() {
  local template body
  template=$(write_md "template-with-fence" '### Link do Linear

```markdown
### Exemplo de seção
```

### Checklist')
  body=$(write_md "body-without-fenced-heading" '### Link do Linear

### Checklist')
  run_script "$body" "$template"
  assert_eq "should not require a heading that sits inside a fenced code block of the template (exit code)" "0" "$VERDICT_EXIT"
}

it_should_report_a_missing_copy_of_a_repeated_heading() {
  local template body
  template=$(write_md "template-repeated-heading" '### Notes
### Checklist
### Notes')
  body=$(write_md "body-one-heading-copy" '### Notes
### Checklist')
  run_script "$body" "$template"
  assert_eq "should exit 1 when the body lacks a required second copy of a heading" "1" "$VERDICT_EXIT"
  assert_eq "should report the absent second copy as missing" 'missing: "### Notes"' "$VERDICT_ERR"
  assert_eq "should report a template mismatch on stdout" 'FAIL: the body does not hold the 3 template headings in order' "$VERDICT_OUT"
}

it_should_report_repeated_headings_with_enough_copies_as_out_of_order() {
  local template body
  template=$(write_md "template-separated-copies" '### Notes
### Checklist
### Notes')
  body=$(write_md "body-adjacent-copies" '### Notes
### Notes
### Checklist')
  run_script "$body" "$template"
  assert_eq "should exit 1 when repeated headings appear in the wrong order" "1" "$VERDICT_EXIT"
  assert_eq "should report the second copy as out of order" 'out of order: "### Notes" must come after "### Checklist", as in the template' "$VERDICT_ERR"
}

it_should_not_count_a_template_heading_that_appears_only_inside_a_fenced_code_block_of_the_body() {
  local template body
  template=$(write_md "template-two-headings" '### Link do Linear

### Checklist')
  body=$(write_md "body-heading-only-in-fence" '### Link do Linear

```markdown
### Checklist
```')
  run_script "$body" "$template"
  assert_eq "should fail a body whose only copy of a template heading sits inside a fenced code block (exit code)" "1" "$VERDICT_EXIT"
  assert_eq "should name the heading found only inside a fence as missing on stderr" "1" "$(printf '%s\n' "$VERDICT_ERR" | grep -c 'missing.*### Checklist')"
}

it_should_exit_2_when_the_body_file_does_not_exist() {
  local template
  template=$(write_md "template" "$TEMPLATE")
  run_script "$work_dir/does-not-exist.md" "$template"
  assert_eq "should exit 2 when the body file does not exist" "2" "$VERDICT_EXIT"
}

it_should_keep_a_shorter_fence_marker_inside_the_body_code_example() {
  local template body
  template=$(write_md "template-checklist" '### Checklist')
  body=$(write_md "body-with-shorter-inner-marker" '````markdown
```
### Checklist
````')
  run_script "$body" "$template"
  assert_eq "should fail when a required heading follows a shorter marker inside a fence" "1" "$VERDICT_EXIT"
  assert_eq "should report the required heading inside the longer fence as missing" 'missing: "### Checklist"' "$VERDICT_ERR"
}

it_should_keep_the_other_fence_marker_inside_the_template_code_example() {
  local template body
  template=$(write_md "template-with-other-inner-marker" '   ~~~markdown
```
### Example only
  ~~~
### Checklist')
  body=$(write_md "body-with-checklist" '### Checklist')
  run_script "$body" "$template"
  assert_eq "should ignore a template example heading after a different fence marker" "0" "$VERDICT_EXIT"
  assert_eq "should count the required heading after the tilde fence closes" 'PASS: all 1 template headings present, in template order' "$VERDICT_OUT"
}

it_should_reject_a_directory_as_the_body() {
  local template
  template=$(write_md "directory-body-template" '### Checklist')
  run_script "$work_dir" "$template"
  assert_eq "should exit 2 when the body path is a directory" "2" "$VERDICT_EXIT"
  assert_eq "should name the invalid body path" "error: file not found or unreadable: $work_dir" "$VERDICT_ERR"
}

it_should_reject_a_directory_as_the_template() {
  local body
  body=$(write_md "directory-template-body" '### Checklist')
  run_script "$body" "$work_dir"
  assert_eq "should exit 2 when the template path is a directory" "2" "$VERDICT_EXIT"
  assert_eq "should name the invalid template path" "error: file not found or unreadable: $work_dir" "$VERDICT_ERR"
  assert_eq "should leave stdout empty when the template cannot be read" "" "$VERDICT_OUT"
}

it_should_exit_2_when_called_without_the_template_argument() {
  local body
  body=$(write_md "body-alone" '### Link do Linear')
  run_script "$body"
  assert_eq "should exit 2 when called without the template argument" "2" "$VERDICT_EXIT"
}

it_should_use_utf8_locale_whitespace_after_hashes_and_at_end_of_heading() {
  local body template separator_heading
  separator_heading=$'###\342\200\203Notes'
  body=$(write_md "plain-body" '### Notes')
  template=$(write_md "utf8-separator-template" "$separator_heading")
  run_script_in_locale LC_ALL=C.UTF-8 "$body" "$template"
  assert_eq "should require a heading with a U+2003 separator in C.UTF-8" "1" "$VERDICT_EXIT"
  assert_eq "should report one required heading in C.UTF-8" 'FAIL: the body does not hold the 1 template headings in order' "$VERDICT_OUT"
  assert_eq "should preserve the separator bytes in the missing heading" "missing: \"$separator_heading\"" "$VERDICT_ERR"

  template=$(write_md "utf8-trailing-space-template" $'### Notes\342\200\203')
  run_script_in_locale LC_ALL=C.UTF-8 "$body" "$template"
  assert_eq "should trim trailing U+2003 in C.UTF-8" "0" "$VERDICT_EXIT"
  assert_eq "should find the heading after trimming U+2003" 'PASS: all 1 template headings present, in template order' "$VERDICT_OUT"
  assert_eq "should report no missing heading after trimming U+2003" "" "$VERDICT_ERR"
}

it_should_keep_utf8_bytes_outside_the_c_locale_whitespace_class() {
  local locale_setting="$1" body template trailing_heading
  trailing_heading=$'### Notes\342\200\203'
  body=$(write_md "plain-body" '### Notes')
  template=$(write_md "c-separator-template" $'###\342\200\203Notes')
  run_script_in_locale "$locale_setting" "$body" "$template"
  assert_eq "should ignore a U+2003 separator with $locale_setting" "0" "$VERDICT_EXIT"
  assert_eq "should report zero required headings with $locale_setting" 'PASS: all 0 template headings present, in template order' "$VERDICT_OUT"
  assert_eq "should report no missing heading with a U+2003 separator and $locale_setting" "" "$VERDICT_ERR"

  template=$(write_md "c-trailing-space-template" "$trailing_heading")
  run_script_in_locale "$locale_setting" "$body" "$template"
  assert_eq "should preserve trailing U+2003 with $locale_setting" "1" "$VERDICT_EXIT"
  assert_eq "should report one required heading with $locale_setting" 'FAIL: the body does not hold the 1 template headings in order' "$VERDICT_OUT"
  assert_eq "should preserve the trailing bytes in the missing heading with $locale_setting" "missing: \"$trailing_heading\"" "$VERDICT_ERR"
}

it_should_close_a_fence_only_when_its_tail_is_blank_in_the_locale() {
  local locale_name="$1" body template fence_tail expected_exit expected_out expected_err
  fence_tail=$'\342\200\203'
  body=$(write_md "locale-fence-body" $'```\ncode\n```'"$fence_tail"$'\n### Notes')
  template=$(write_md "locale-fence-template" '### Notes')
  if env -i PATH="$PATH" LC_ALL="$locale_name" bash -c '[[ $1 =~ ^[[:blank:]]$ ]]' _ "$fence_tail"; then
    expected_exit=0
    expected_out='PASS: all 1 template headings present, in template order'
    expected_err=
  else
    expected_exit=1
    expected_out='FAIL: the body does not hold the 1 template headings in order'
    expected_err='missing: "### Notes"'
  fi

  run_script_in_locale "LC_ALL=$locale_name" "$body" "$template"
  assert_eq "should follow the $locale_name blank class when closing a fence" "$expected_exit" "$VERDICT_EXIT"
  assert_eq "should report the $locale_name verdict for the heading after the fence" "$expected_out" "$VERDICT_OUT"
  assert_eq "should report a missing heading only if the fence stays open in $locale_name" "$expected_err" "$VERDICT_ERR"
}

it_should_pass_a_body_holding_every_template_heading_in_order_with_extra_headings_between
it_should_fail_a_body_missing_one_template_heading_and_name_it
it_should_fail_a_body_with_template_headings_out_of_order_and_name_the_first_misplaced_one
it_should_report_a_missing_copy_of_a_repeated_heading
it_should_report_repeated_headings_with_enough_copies_as_out_of_order
it_should_not_require_a_heading_that_sits_inside_a_fenced_code_block_of_the_template
it_should_not_count_a_template_heading_that_appears_only_inside_a_fenced_code_block_of_the_body
it_should_keep_a_shorter_fence_marker_inside_the_body_code_example
it_should_keep_the_other_fence_marker_inside_the_template_code_example
it_should_exit_2_when_the_body_file_does_not_exist
it_should_reject_a_directory_as_the_body
it_should_reject_a_directory_as_the_template
it_should_exit_2_when_called_without_the_template_argument
it_should_use_utf8_locale_whitespace_after_hashes_and_at_end_of_heading
it_should_keep_utf8_bytes_outside_the_c_locale_whitespace_class LC_ALL=C
it_should_keep_utf8_bytes_outside_the_c_locale_whitespace_class LANG=C
it_should_close_a_fence_only_when_its_tail_is_blank_in_the_locale C
it_should_close_a_fence_only_when_its_tail_is_blank_in_the_locale C.UTF-8

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]

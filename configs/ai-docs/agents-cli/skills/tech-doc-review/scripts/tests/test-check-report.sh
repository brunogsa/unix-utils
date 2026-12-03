#!/usr/bin/env bash
# test-check-report.sh - plain-bash tests for the checker.
#
# Usage:
#   bash test-check-report.sh
#
# stdin: unused
# stdout: one PASS/FAIL line per case, then a summary
# exit: 0 when every case passes, 1 when any case fails

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/../check-report.py"
WORKDIR="$(mktemp -d)"
trap 'rm -rf "$WORKDIR"' EXIT

failures=0

run_checker() {
  env -i PATH="$PATH" LANG="${LANG-}" LC_ALL="${LC_ALL-}" LC_CTYPE="${LC_CTYPE-}" \
    "$SCRIPT" "$@"
}

# build_report <file> <target-words> <tier-heading>...
# Writes the fixed report preamble and one finding per tier
# heading, then pads with filler words until `wc -w` reports
# exactly target-words.
build_report() {
  local file="$1" target="$2"
  shift 2
  {
    echo "# Revisão técnica: Guia de exemplo"
    echo
    echo "**Fonte revisada:** documento-exemplo.md"
    echo
    echo "Olá, time! Segue a revisão do documento."
    echo
    echo "## Resumo executivo"
    echo
    echo "Veredito de exemplo."
    local tier
    for tier in "$@"; do
      echo
      echo "## $tier"
      echo
      echo "### Achado de exemplo"
      echo
      echo "- **Lacuna:** falta descrever o formato da resposta."
    done
  } > "$file"
  local current need
  current=$(wc -w < "$file" | tr -d ' ')
  need=$((target - current))
  if [ "$need" -lt 0 ]; then
    echo "fixture preamble already has $current words, over target $target" >&2
    exit 1
  fi
  {
    local i
    for ((i = 0; i < need; i++)); do printf 'palavra '; done
    echo
  } >> "$file"
}

# assert_case <name> <want-exit> <want-stdout> <report-file>
assert_case() {
  local name="$1" want_exit="$2" want_out="$3" file="$4"
  local got_out got_exit
  got_out=$(run_checker "$file" 2>/dev/null)
  got_exit=$?
  if [ "$got_exit" = "$want_exit" ] && [ "$got_out" = "$want_out" ]; then
    echo "PASS: $name"
  else
    echo "FAIL: $name (exit want=$want_exit got=$got_exit; stdout want='$want_out' got='$got_out')"
    failures=$((failures + 1))
  fi
}

build_report "$WORKDIR/ordered.md" 120 "Bloqueia" "Gera dúvida" "Boa prática"
assert_case "should exit 0 and print the word count when the report has at most 2,400 words and tiers in order" \
  0 "words=120" "$WORKDIR/ordered.md"

build_report "$WORKDIR/no-middle-tier.md" 90 "Bloqueia" "Boa prática"
assert_case "should exit 0 when a tier heading is absent because that tier has no finding" \
  0 "words=90" "$WORKDIR/no-middle-tier.md"

build_report "$WORKDIR/at-cap.md" 2400 "Bloqueia" "Gera dúvida" "Boa prática"
assert_case "should exit 0 when the report has exactly 2,400 words" \
  0 "words=2400" "$WORKDIR/at-cap.md"

build_report "$WORKDIR/just-over-cap.md" 2401 "Bloqueia" "Gera dúvida" "Boa prática"
assert_case "should exit 1 and print words=2401 when the report has 2,401 words" \
  1 "words=2401" "$WORKDIR/just-over-cap.md"

build_report "$WORKDIR/far-over-cap.md" 2600 "Bloqueia"
assert_case "should exit 1 and print words=2600 when the report has 2,600 words, whatever its tiers" \
  1 "words=2600" "$WORKDIR/far-over-cap.md"

build_report "$WORKDIR/accented-only.md" 100 "Gera dúvida" "Boa prática"
assert_case "should recognize the accented headings Gera dúvida and Boa prática" \
  0 "words=100" "$WORKDIR/accented-only.md"

# "### Bloqueia" contains "## Bloqueia" as a substring.
# A substring match would count a second Bloqueia heading.
build_report "$WORKDIR/tier-in-body.md" 100 "Bloqueia" "Gera dúvida"
{
  echo
  echo "Veja a Boa prática descrita abaixo."
  echo "Bloqueia"
  echo "### Bloqueia"
} >> "$WORKDIR/tier-in-body.md"
words=$(wc -w < "$WORKDIR/tier-in-body.md" | tr -d ' ')
assert_case "should ignore a tier name written in body text rather than as a heading" \
  0 "words=$words" "$WORKDIR/tier-in-body.md"

build_report "$WORKDIR/boa-before-bloqueia.md" 100 "Boa prática" "Bloqueia"
assert_case "should exit 2 when Boa prática precedes Bloqueia" \
  2 "words=100" "$WORKDIR/boa-before-bloqueia.md"

build_report "$WORKDIR/duplicate-tier.md" 100 "Bloqueia" "Gera dúvida" "Bloqueia"
assert_case "should exit 2 when a tier heading appears twice" \
  2 "words=100" "$WORKDIR/duplicate-tier.md"

build_report "$WORKDIR/wrong-order-over-cap.md" 2600 "Boa prática" "Bloqueia"
assert_case "should exit 2 on a wrong tier order even when the report is over the cap" \
  2 "words=2600" "$WORKDIR/wrong-order-over-cap.md"

build_report "$WORKDIR/foreign-heading.md" 100 "Bloqueia" "Gera Duvida"
assert_case "should exit 2 on a ## heading outside the template's set, such as ## Gera Duvida" \
  2 "words=100" "$WORKDIR/foreign-heading.md"

# append_resolved_line <file> <line-words>
# Appends a resolvidos line of exactly line-words words (wc -w).
# The literal prefix contributes 5 of those words.
append_resolved_line() {
  local file="$1" line_words="$2" i
  {
    printf '\n**Resolvidos desde o último relatório:**'
    for ((i = 0; i < line_words - 5; i++)); do printf ' item'; done
    echo
  } >> "$file"
}

build_report "$WORKDIR/resolved-30.md" 100 "Bloqueia"
append_resolved_line "$WORKDIR/resolved-30.md" 30
words=$(wc -w < "$WORKDIR/resolved-30.md" | tr -d ' ')
assert_case "should exit 2 when the resolvidos line has 30 or more words by wc -w" \
  2 "words=$words" "$WORKDIR/resolved-30.md"

build_report "$WORKDIR/resolved-29.md" 100 "Bloqueia"
append_resolved_line "$WORKDIR/resolved-29.md" 29
words=$(wc -w < "$WORKDIR/resolved-29.md" | tr -d ' ')
assert_case "should exit 0 when the resolvidos line has 29 words by wc -w" \
  0 "words=$words" "$WORKDIR/resolved-29.md"

# No file exists to count on a usage error.
# Stdout must therefore stay empty.
got_out=$(run_checker 2>/dev/null)
got_exit=$?
if [ "$got_exit" = 3 ] && [ -z "$got_out" ]; then
  echo "PASS: should exit 3 and print nothing on stdout when no argument is given"
else
  echo "FAIL: should exit 3 and print nothing on stdout when no argument is given (exit want=3 got=$got_exit; stdout got='$got_out')"
  failures=$((failures + 1))
fi

assert_case "should exit 3 and print nothing on stdout when the file does not exist" \
  3 "" "$WORKDIR/no-such-report.md"

for suffix in / /.; do
  path="$WORKDIR/ordered.md$suffix"
  path_out=$(run_checker "$path" 2>"$WORKDIR/path-stderr")
  path_exit=$?
  if [ "$path_exit" = 3 ] && [ -z "$path_out" ] &&
    grep -Fq -- "'$path'" "$WORKDIR/path-stderr"; then
    echo "PASS: should reject regular-file path ending in '$suffix' and report its original spelling"
  else
    echo "FAIL: regular-file path '$path' (exit=$path_exit; stdout='$path_out'; stderr='$(cat "$WORKDIR/path-stderr")')"
    failures=$((failures + 1))
  fi
done

# A last line with no trailing newline must still be checked.
printf '## Resumo executivo\n## Boa prática\n## Bloqueia' > "$WORKDIR/no-trailing-newline.md"
assert_case "should exit 2 when the defect is on a last line with no trailing newline" \
  2 "words=8" "$WORKDIR/no-trailing-newline.md"

# A path that is not a readable regular file is a usage error.
printf '## Bloqueia\n' > "$WORKDIR/unreadable.md"
chmod 000 "$WORKDIR/unreadable.md"
assert_case "should exit 3 and print nothing on stdout when the file is unreadable" \
  3 "" "$WORKDIR/unreadable.md"
chmod 600 "$WORKDIR/unreadable.md"

mkdir "$WORKDIR/a-directory"
assert_case "should exit 3 and print nothing on stdout when the path is a directory" \
  3 "" "$WORKDIR/a-directory"

printf '## Resumo executivo\n## Bloqueia\r\n' > "$WORKDIR/crlf-heading.md"
assert_case "should count a tier heading ending with CRLF as that tier" \
  0 "words=5" "$WORKDIR/crlf-heading.md"

printf '## Resumo executivo\n## Bloqueia \n' > "$WORKDIR/trailing-space-heading.md"
assert_case "should count a tier heading with trailing whitespace as that tier" \
  0 "words=5" "$WORKDIR/trailing-space-heading.md"

printf '## Resumo executivo\342\200\203\n' > "$WORKDIR/summary-with-em-space.md"
lang_out=$(env -i PATH="$PATH" LANG=C "$SCRIPT" "$WORKDIR/summary-with-em-space.md")
lang_exit=$?
if [ "$lang_exit" = 2 ] && [ "$lang_out" = words=3 ]; then
  echo "PASS: should reject a summary ending in an em space with only LANG=C"
else
  echo "FAIL: summary with only LANG=C (exit want=2 got=$lang_exit; stdout want='words=3' got='$lang_out')"
  failures=$((failures + 1))
fi
LC_ALL=C assert_case "should reject a summary ending in an em space under the C locale" \
  2 "words=3" "$WORKDIR/summary-with-em-space.md"
utf8_locale=$(locale -a | awk 'tolower($0) ~ /^(en_us|c)\.utf-?8$/ { print; exit }')
if [ -n "$utf8_locale" ]; then
  LANG=C LC_ALL= LC_CTYPE="$utf8_locale" \
    assert_case "should accept a summary ending in an em space with LC_CTYPE=$utf8_locale" \
    0 "words=3" "$WORKDIR/summary-with-em-space.md"
else
  echo "SKIP: em-space acceptance requires an installed en_US or C UTF-8 locale"
fi

# Executive summary rules.
printf 'Olá.\n\n## Bloqueia\n\n### Achado\n' > "$WORKDIR/no-summary.md"
assert_case "should exit 2 when the report has no Resumo executivo heading" \
  2 "words=5" "$WORKDIR/no-summary.md"

printf '## Resumo executivo\n\nUm.\n\n## Resumo executivo\n\nDois.\n\n## Bloqueia\n' > "$WORKDIR/summary-twice.md"
assert_case "should exit 2 when the Resumo executivo heading appears twice" \
  2 "words=10" "$WORKDIR/summary-twice.md"

printf '## Bloqueia\n\n## Resumo executivo\n\nUm.\n' > "$WORKDIR/summary-after-tier.md"
assert_case "should exit 2 when the Resumo executivo comes after a tier heading" \
  2 "words=6" "$WORKDIR/summary-after-tier.md"

printf '## Resumo executivo\n\nUm.\n\n## Bloqueia\n' > "$WORKDIR/summary-once.md"
assert_case "should exit 0 when the Resumo executivo appears once before the tiers" \
  0 "words=6" "$WORKDIR/summary-once.md"

fence_="\`\`\`"
printf '%smarkdown\n## Resumo executivo\n%s\n\n## Resumo executivo\n\nUm.\n\n## Bloqueia\n' "$fence_" "$fence_" > "$WORKDIR/fenced-summary.md"
assert_case "should ignore a Resumo executivo heading inside a fenced code block" \
  0 "words=11" "$WORKDIR/fenced-summary.md"

printf '## Resumo Executivo\n\nUm.\n\n## Bloqueia\n' > "$WORKDIR/summary-capital-e.md"
assert_case "should exit 2 on Resumo Executivo with a capital E and no correct heading" \
  2 "words=6" "$WORKDIR/summary-capital-e.md"

build_report "$WORKDIR/bulleted-resolved-46.md" 100 "Bloqueia"
{
  printf '\n- **Resolvidos desde o último relatório:**'
  for ((i = 0; i < 41; i++)); do printf ' item'; done
  echo
} >> "$WORKDIR/bulleted-resolved-46.md"
words=$(wc -w < "$WORKDIR/bulleted-resolved-46.md" | tr -d ' ')
assert_case "should exit 2 when a bulleted resolvidos line has more than 29 words" \
  2 "words=$words" "$WORKDIR/bulleted-resolved-46.md"

build_report "$WORKDIR/quoted-prefix.md" 100 "Bloqueia"
{
  printf '\nO texto cita **Resolvidos desde o último relatório:**'
  for ((i = 0; i < 41; i++)); do printf ' item'; done
  echo
} >> "$WORKDIR/quoted-prefix.md"
words=$(wc -w < "$WORKDIR/quoted-prefix.md" | tr -d ' ')
assert_case "should not count the resolvidos prefix quoted mid-sentence" \
  0 "words=$words" "$WORKDIR/quoted-prefix.md"

build_report "$WORKDIR/fenced-heading.md" 100 "Bloqueia"
fence="\`\`\`"
printf '\n%smarkdown\n## Pedidos\n%s\n' "$fence" "$fence" >> "$WORKDIR/fenced-heading.md"
words=$(wc -w < "$WORKDIR/fenced-heading.md" | tr -d ' ')
assert_case "should exit 0 when a finding quotes a ## heading inside a fenced code block" \
  0 "words=$words" "$WORKDIR/fenced-heading.md"

build_report "$WORKDIR/indented-fence.md" 100 "Bloqueia"
printf '\n   %smarkdown\n## Pedidos\n   %s\n' "$fence" "$fence" >> "$WORKDIR/indented-fence.md"
words=$(wc -w < "$WORKDIR/indented-fence.md" | tr -d ' ')
assert_case "should treat a fence indented by up to 3 spaces as a fence" \
  0 "words=$words" "$WORKDIR/indented-fence.md"

build_report "$WORKDIR/heading-after-fence.md" 100 "Bloqueia"
printf '\n%s\ncodigo\n%s\n\n## Pedidos\n' "$fence" "$fence" >> "$WORKDIR/heading-after-fence.md"
words=$(wc -w < "$WORKDIR/heading-after-fence.md" | tr -d ' ')
assert_case "should exit 2 when a foreign ## heading follows a closed fence" \
  2 "words=$words" "$WORKDIR/heading-after-fence.md"

build_report "$WORKDIR/unclosed-fence.md" 100 "Bloqueia"
printf '\n%s\ncodigo\n\n## Pedidos\n' "$fence" >> "$WORKDIR/unclosed-fence.md"
words=$(wc -w < "$WORKDIR/unclosed-fence.md" | tr -d ' ')
assert_case "should treat everything after an unclosed fence as fenced" \
  0 "words=$words" "$WORKDIR/unclosed-fence.md"

printf '## Resumo executivo\n    %smarkdown\n## Pedidos\n' "$fence" > "$WORKDIR/four-space-indent.md"
assert_case "should reject a foreign heading after backticks indented by four spaces" \
  2 "words=6" "$WORKDIR/four-space-indent.md"

printf '## Resumo executivo\n%s`markdown\n%s\n## Pedidos\n%s`\n' \
  "$fence" "$fence" "$fence" > "$WORKDIR/short-closer.md"
assert_case "should ignore a quoted heading after three backticks inside a four-backtick fence" \
  0 "words=8" "$WORKDIR/short-closer.md"

printf '## Resumo executivo\n%s`markdown\n%s\n%s`` \t\r\n## Pedidos' \
  "$fence" "$fence" "$fence" > "$WORKDIR/long-closer.md"
assert_case "should reject a foreign heading at EOF after a longer closer with trailing spaces and CRLF" \
  2 "words=8" "$WORKDIR/long-closer.md"

printf '## Resumo executivo\n%smarkdown\n%smesmo\n## Pedidos' \
  "$fence" "$fence" > "$WORKDIR/info-on-closer.md"
assert_case "should ignore a foreign heading at EOF when backticks with info text leave a fence open" \
  0 "words=7" "$WORKDIR/info-on-closer.md"

printf '## Resumo executivo\n%sexample%s\n## Pedidos\n' "$fence" "$fence" > "$WORKDIR/inline-span.md"
assert_case "should reject a foreign heading after an inline backtick span" \
  2 "words=6" "$WORKDIR/inline-span.md"

printf '## Resumo executivo\n~~~markdown\n## Pedidos\n~~~\n' > "$WORKDIR/tilde-delimiter.md"
assert_case "should reject a foreign heading between tilde delimiters" \
  2 "words=7" "$WORKDIR/tilde-delimiter.md"

if [ "$failures" -gt 0 ]; then
  echo "$failures case(s) failed"
  exit 1
fi
echo "all cases passed"

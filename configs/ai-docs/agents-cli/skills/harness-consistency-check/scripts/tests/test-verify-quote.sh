#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERIFY="$SCRIPT_DIR/../verify-quote.py"
STDERR_FILE="$(mktemp)"
trap 'rm -f "$STDERR_FILE"' EXIT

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

assert_status() {
    local label=$1 expected=$2 actual=$3
    assert_eq "$label" "$expected" "$actual"
}

write_file() {
    local path=$1
    cat > "$path"
}

verify() {
    env -i PATH="$PATH" LC_ALL=C "$VERIFY" "$@"
}

it_should_pass_a_single_line_quote_present_verbatim() {
    echo "verify-quote.py > happy > should pass a single line quote present verbatim"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    write_file "$f" <<'EOF'
First line of the file.
The exact line we will quote back.
Last line of the file.
EOF
    printf '%s' "The exact line we will quote back." | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits 0" "0" "$status"
    rm -rf "$d"
}

it_should_pass_a_quote_that_is_a_fragment_of_a_longer_line() {
    echo "verify-quote.py > happy > should pass a quote that is a fragment of a longer line"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"

    write_file "$f" <<'EOF'
Intro line.
- [Instruction] Prefer CLI scripts + skills over MCP servers - use MCP only for capabilities CLI + skills can't provide.
Outro line.
EOF
    printf '%s' "Prefer CLI scripts + skills over MCP servers" | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits 0 for a substring fragment of a longer line" "0" "$status"
    rm -rf "$d"
}

it_should_pass_a_newline_terminated_fragment_inside_a_longer_line() {
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    printf 'prefix middle suffix\n' > "$f"
    printf 'middle\n' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "accepts a newline-terminated fragment inside a line" "0" "$?"
    rm -rf "$d"
}

it_should_pass_a_multi_line_quote_present_as_a_contiguous_block() {
    echo "verify-quote.py > happy > should pass a multi line quote present as a contiguous block"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    write_file "$f" <<'EOF'
Intro line.
Block line one.
Block line two.
Block line three.
Outro line.
EOF
    printf '%s\n%s\n%s' "Block line one." "Block line two." "Block line three." \
        | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits 0" "0" "$status"
    rm -rf "$d"
}

it_should_normalize_trailing_whitespace_before_comparing() {
    echo "verify-quote.py > corner > should normalize trailing whitespace before comparing"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    printf 'Intro line.\nLine with trailing spaces.   \nOutro line.\n' > "$f"
    printf 'Line with trailing spaces.' | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits 0 despite differing trailing whitespace" "0" "$status"
    rm -rf "$d"
}

verify_with_locale() {
    local locale_setting=$1 target=$2
    env -i PATH="$PATH" "$locale_setting" "$VERIFY" "$target"
}

it_should_normalize_whitespace_using_the_callers_locale() {
    local d; d=$(mktemp -d)
    local f="$d/notes.md" utf8_locale
    utf8_locale=$(LC_ALL=C locale -a | grep -Eix 'C\.utf-?8|en_US\.utf-?8' | sed -n '1p')

    printf 'first\342\200\203\nsecond\n' > "$f"
    printf 'first\nsecond\n' | verify_with_locale LC_ALL=C "$f" 2>"$STDERR_FILE"
    assert_status "keeps a trailing EM SPACE in the C locale" "1" "$?"
    printf 'first\nsecond\n' | verify_with_locale LANG=C "$f" 2>"$STDERR_FILE"
    assert_status "keeps an EM SPACE when LANG alone selects the C locale" "1" "$?"

    printf 'first\nsecond\n' > "$f"
    printf 'first\342\200\203\nsecond\n' | verify_with_locale LC_ALL=C "$f" 2>"$STDERR_FILE"
    assert_status "keeps a trailing quote EM SPACE in the C locale" "1" "$?"
    assert_eq "reports a literal quote mismatch" \
        "ERROR: quote not found verbatim (as a contiguous block) in $f" "$(cat "$STDERR_FILE")"

    if [ -z "$utf8_locale" ]; then
        echo "  skipped UTF-8 locale cases because C.UTF-8 and en_US.UTF-8 are unavailable"
        rm -rf "$d"
        return
    fi

    printf 'first\342\200\203\nsecond\n' > "$f"
    printf 'first\nsecond\n' | verify_with_locale "LC_ALL=$utf8_locale" "$f" 2>"$STDERR_FILE"
    assert_status "ignores a trailing source EM SPACE in the UTF-8 locale" "0" "$?"
    printf 'first\nsecond\n' | verify_with_locale "LANG=$utf8_locale" "$f" 2>"$STDERR_FILE"
    assert_status "inherits UTF-8 whitespace handling from LANG" "0" "$?"
    printf 'first\nsecond\n' | verify_with_locale "LC_CTYPE=$utf8_locale" "$f" 2>"$STDERR_FILE"
    assert_status "inherits UTF-8 whitespace handling from LC_CTYPE" "0" "$?"

    printf 'first\nsecond\n' > "$f"
    printf 'first\342\200\203\nsecond\n' | verify_with_locale "LC_ALL=$utf8_locale" "$f" 2>"$STDERR_FILE"
    assert_status "ignores a trailing quote EM SPACE in the UTF-8 locale" "0" "$?"
    printf '\342\200\203\n' | verify_with_locale "LC_ALL=$utf8_locale" "$f" 2>"$STDERR_FILE"
    assert_status "rejects a quote made of locale whitespace" "1" "$?"
    assert_eq "explains the empty quote" "ERROR: empty quote given on stdin" "$(cat "$STDERR_FILE")"

    printf 'first\377\342\200\203\nsecond\n' > "$f"
    printf 'first\377\nsecond\n' | verify_with_locale "LC_ALL=$utf8_locale" "$f" 2>"$STDERR_FILE"
    assert_status "preserves invalid UTF-8 bytes as literal text" "0" "$?"
    rm -rf "$d"
}

it_should_treat_the_quote_as_a_literal_substring_not_a_regex() {
    echo "verify-quote.py > corner > should treat the quote as a literal substring not a regex"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"

    write_file "$f" <<'EOF'
Intro line.
This looks like it could match a regex: aYc
Outro line.
EOF
    printf 'a.c[x]*' | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "fails since a.c[x]* is absent literally (a regex would wrongly match aYc)" "1" "$status"
    rm -rf "$d"
}

it_should_match_literal_bytes_when_only_the_system_supports_the_locale() {
    local armenian_locale='hy_AM.ARMSCII-8'
    if ! env -i PATH="$PATH" LC_ALL=C locale -a | grep -Fxi "$armenian_locale" >/dev/null; then
        echo "  skipped ARMSCII-8 cases because $armenian_locale is unavailable"
        return
    fi

    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    printf 'first \t\nsecond\n' > "$f"
    printf 'first\nsecond\n' | verify_with_locale "LC_ALL=$armenian_locale" "$f" 2>"$STDERR_FILE"
    assert_status "ignores trailing ASCII whitespace in ARMSCII-8" "0" "$?"

    printf 'first\262 \t\nsecond\n' > "$f"
    printf 'first\262\nsecond\n' | verify_with_locale "LC_ALL=$armenian_locale" "$f" 2>"$STDERR_FILE"
    assert_status "matches an identical high byte in ARMSCII-8" "0" "$?"
    printf 'first\263\nsecond\n' | verify_with_locale "LC_ALL=$armenian_locale" "$f" 2>"$STDERR_FILE"
    assert_status "rejects a different high byte in ARMSCII-8" "1" "$?"
    assert_eq "reports the byte mismatch" \
        "ERROR: quote not found verbatim (as a contiguous block) in $f" "$(cat "$STDERR_FILE")"
    rm -rf "$d"
}

it_should_fail_a_quote_absent_from_the_file() {
    echo "verify-quote.py > failure > should fail a quote absent from the file"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    write_file "$f" <<'EOF'
First line of the file.
Second line of the file.
EOF
    printf 'This text does not exist anywhere in the file.' | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits 1" "1" "$status"
    assert_eq "prints a diagnostic to stderr" "1" "$([ -s "$STDERR_FILE" ] && echo 1 || echo 0)"
    rm -rf "$d"
}

it_should_fail_a_quote_whose_lines_appear_but_not_contiguously() {
    echo "verify-quote.py > failure > should fail a quote whose lines appear but not contiguously"
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    write_file "$f" <<'EOF'
Block line one.
Unrelated line in between.
Block line two.
EOF
    printf '%s\n%s' "Block line one." "Block line two." | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits 1 for lines separated by an unrelated line" "1" "$status"

    printf '%s\n%s' "Block line two." "Block line one." | verify "$f" >/dev/null 2>"$STDERR_FILE"
    status=$?
    assert_status "exits 1 for lines present but reordered" "1" "$status"
    rm -rf "$d"
}

it_should_fail_loud_when_the_target_file_does_not_exist() {
    echo "verify-quote.py > failure > should fail loud when the target file does not exist"
    local d; d=$(mktemp -d)
    local f="$d/does-not-exist.md"
    printf 'anything' | verify "$f" >/dev/null 2>"$STDERR_FILE"
    local status=$?
    assert_status "exits nonzero" "1" "$status"
    assert_eq "prints a clear diagnostic to stderr" "1" "$([ -s "$STDERR_FILE" ] && echo 1 || echo 0)"
    rm -rf "$d"
}

it_should_require_a_source_blank_line_for_each_claimed_terminal_blank() {
    local d; d=$(mktemp -d)
    local f="$d/notes with spaces.md"

    printf 'prefix first\nnext line\n' > "$f"
    printf 'first\n\n' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "rejects an explicit blank before source text" "1" "$?"
    assert_eq "identifies the quoted file on stderr" \
        "ERROR: quote not found verbatim (as a contiguous block) in $f" \
        "$(cat "$STDERR_FILE")"

    printf 'prefix first\n' > "$f"
    printf 'first\n \t' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "rejects an unterminated blank claim at source EOF" "1" "$?"

    printf 'prefix first\r\n \v' > "$f"
    printf 'first\r\n \t' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "accepts an unterminated blank source record" "0" "$?"
    printf 'first\r\n\r\n\r\n' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "rejects a claim for two blanks when the source has one" "1" "$?"

    printf 'prefix first \r\n\r\nnext line\r\n' > "$f"
    printf 'first\t\r\n\r\n' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "accepts a blank before source text" "0" "$?"
    assert_eq "writes no bytes to stdout on a match" "0" "$([ -s "$d/stdout" ] && echo 1 || echo 0)"
    assert_eq "writes no bytes to stderr on a match" "0" "$([ -s "$STDERR_FILE" ] && echo 1 || echo 0)"
    rm -rf "$d"
}

it_should_accept_a_quote_for_two_terminal_source_blank_lines() {
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    printf 'first\n\n\n' > "$f"
    printf 'first\n\n\n' | verify "$f" >"$d/stdout" 2>"$STDERR_FILE"
    assert_status "accepts two terminal quote blanks when the source contains both" "0" "$?"
    rm -rf "$d"
}

it_should_keep_literal_multiline_fragments_and_whitespace() {
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    printf 'prefix a.c[x]* \r\n\r\n  second line suffix\r\n' > "$f"

    printf 'a.c[x]*\t\r\n\r\n  second line\r\n' | verify "$f" 2>"$STDERR_FILE"
    assert_status "accepts literal fragments with interior blanks and a final separator" "0" "$?"
    printf 'a.c[x]*\n\nsecond line\n' | verify "$f" 2>"$STDERR_FILE"
    assert_status "rejects different leading indentation on the last line" "1" "$?"
    printf ' \t\r\n\r\n' | verify "$f" 2>"$STDERR_FILE"
    assert_status "rejects a whitespace-only claim" "1" "$?"
    assert_eq "explains the empty claim" "ERROR: empty quote given on stdin" "$(cat "$STDERR_FILE")"

    printf 'prefix a.cx suffix\n' > "$f"
    printf '%s' 'a.c[x]*' | verify "$f" 2>"$STDERR_FILE"
    assert_status "rejects a source line that matches only as a glob" "1" "$?"
    rm -rf "$d"
}

it_should_reject_an_old_quote_after_the_file_changes() {
    local d; d=$(mktemp -d)
    local f="$d/notes.md"
    printf 'initial wording\n' > "$f"
    printf 'initial wording\n' | verify "$f" 2>"$STDERR_FILE"
    assert_status "accepts the initial wording when present" "0" "$?"
    printf 'edited wording\n' > "$f"
    printf 'initial wording\n' | verify "$f" 2>"$STDERR_FILE"
    assert_status "rejects the initial wording after an edit" "1" "$?"
    printf 'edited wording\n' | verify "$f" 2>"$STDERR_FILE"
    assert_status "accepts the edited wording" "0" "$?"
    rm -rf "$d"
}

it_should_use_the_current_target_after_stdin_closes() {
    local check="$SCRIPT_DIR/verify_quote_while_stdin_open.py" status
    env -i PATH="$PATH" LC_ALL=C python3 "$check" "$VERIFY" missing
    status=$?
    assert_status "rejects a missing target before stdin closes" "0" "$status"
    env -i PATH="$PATH" LC_ALL=C python3 "$check" "$VERIFY" edited
    status=$?
    assert_status "rejects a quote removed while stdin is open" "0" "$status"
}

verify_fifo_with_deadline() {
    env -i PATH="$PATH" LC_ALL=C python3 -c '
import os
import subprocess
import sys

try:
    result = subprocess.run([sys.argv[1], sys.argv[2]], timeout=5,
                            env={"PATH": os.environ["PATH"], "LC_ALL": "C"})
except subprocess.TimeoutExpired:
    print("verifier timed out waiting on the FIFO", file=sys.stderr)
    sys.exit(124)
sys.exit(result.returncode)
' "$VERIFY" "$1"
}

it_should_reject_invalid_arguments_and_nonregular_targets() {
    local d; d=$(mktemp -d)
    local fifo="$d/quotes.pipe"
    mkfifo "$fifo"
    verify </dev/null 2>"$STDERR_FILE"
    assert_status "rejects a call without a file" "1" "$?"
    assert_eq "explains how to pass the quote" "ERROR: usage: ${VERIFY##*/} <file> (quote piped via stdin)" \
        "$(cat "$STDERR_FILE")"

    printf 'quote\n' | verify "$d" 2>"$STDERR_FILE"
    assert_status "rejects a directory" "1" "$?"
    assert_eq "names the directory it rejected" "ERROR: target file not found: $d" "$(cat "$STDERR_FILE")"
    printf 'quote\n' | verify_fifo_with_deadline "$fifo" 2>"$STDERR_FILE"
    assert_status "rejects a FIFO without waiting for a writer" "1" "$?"
    assert_eq "names the FIFO it rejected" "ERROR: target file not found: $fifo" "$(cat "$STDERR_FILE")"
    rm -rf "$d"
}

it_should_print_complete_help_for_both_flags() {
    local flag result status
    for flag in -h --help; do
        result=$(verify "$flag" 2>"$STDERR_FILE")
        status=$?
        assert_status "exits 0 for $flag" "0" "$status"
        assert_eq "prints usage on stdout for $flag" "Usage:" "$(printf '%s\n' "$result" | grep -x 'Usage:')"
        assert_eq "prints help through its final diagnostic line for $flag" \
            "      (diagnostic printed to stderr)" "$(printf '%s\n' "$result" | tail -n 1)"
        assert_eq "writes nothing to stderr for $flag" "" "$(cat "$STDERR_FILE")"
    done
}

it_should_pass_a_single_line_quote_present_verbatim
it_should_pass_a_quote_that_is_a_fragment_of_a_longer_line
it_should_pass_a_newline_terminated_fragment_inside_a_longer_line
it_should_pass_a_multi_line_quote_present_as_a_contiguous_block
it_should_normalize_trailing_whitespace_before_comparing
it_should_normalize_whitespace_using_the_callers_locale
it_should_match_literal_bytes_when_only_the_system_supports_the_locale
it_should_treat_the_quote_as_a_literal_substring_not_a_regex
it_should_fail_a_quote_absent_from_the_file
it_should_fail_a_quote_whose_lines_appear_but_not_contiguously
it_should_fail_loud_when_the_target_file_does_not_exist
it_should_require_a_source_blank_line_for_each_claimed_terminal_blank
it_should_accept_a_quote_for_two_terminal_source_blank_lines
it_should_keep_literal_multiline_fragments_and_whitespace
it_should_reject_an_old_quote_after_the_file_changes
it_should_use_the_current_target_after_stdin_closes
it_should_reject_invalid_arguments_and_nonregular_targets
it_should_print_complete_help_for_both_flags

echo
echo "$passed passed, $failed failed"
[ "$failed" -eq 0 ]

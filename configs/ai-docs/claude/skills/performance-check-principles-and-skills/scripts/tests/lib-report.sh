#!/usr/bin/env bash
# lib-report.sh - Shared report-section reader, sourced by
# the check.sh suites in this directory.
#
# Sourced, not run: run-tests.py only globs test-*.sh, so
# this file never runs alone.

# Print the lines matching ERE <line> (default "^- ") under
# the report heading matching ERE <heading>, from stdin.
#
# ENVIRON, not awk -v, so backslashes reach the regex as is.
report_section_lines() {
    HEADING="$1" LINE="${2:-^- }" awk '
        $0 ~ ENVIRON["HEADING"] { in_section = 1; next }
        /^## / { in_section = 0 }
        in_section && $0 ~ ENVIRON["LINE"] { print }
    '
}

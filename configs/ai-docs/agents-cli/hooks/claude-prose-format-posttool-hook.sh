#!/bin/bash
# claude-prose-format-posttool-hook - check Markdown after
# a Write or Edit.
#
# Usage (Claude Code hooks):
#   PostToolUse matcher Write|Edit -> read the stdin
#   payload, check the file(s) just written, report or stay
#   silent.
#
# PostToolUse surfaces findings to the author through stderr
# with exit 2.
#
# Scope: only lines this session itself added
# (--changed-only on every checker), never pre-existing
# content - "I just dont wanna us fixing what is already
# there."
#
# A file outside any git work tree has no baseline to diff
# against, so every line counts as new: it is checked whole,
# without --changed-only.
#
# Fail-open is the safety property this hook lives or dies
# by: a missing file, a missing checker, a checker that
# errors (e.g. a non-UTF-8 file), or a missing python3
# must all read as "no signal" and exit 0, never as a block.
#
# Any checker exit code other than 0 (clean) or 1
# (violations) is treated exactly that way, one checker at a
# time, so one broken checker never silences the others.
#
# Examples:
#   jq -n '{tool_name:"Write",
#     tool_input:{file_path:"/tmp/x.md"}}' \
#     | bash claude-prose-format-posttool-hook.sh
#
#   jq -n '{tool_name:"Read",
#     tool_input:{file_path:"a.md"}}' \
#     | bash claude-prose-format-posttool-hook.sh
#     # not a write -> silent

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
doc_scripts_dir="$script_dir/../tools/doc-format"

# shellcheck source=lib/prose-format-extensions.sh
. "$script_dir/lib/prose-format-extensions.sh" 2>/dev/null

VIOLATION_THRESHOLD=10

INPUT=$(cat)

TOOL_NAME=$(printf '%s' "$INPUT" | jq -r '.tool_name // empty' 2>/dev/null)

# is_ephemeral_temp_file - succeeds for a file under the system
# temp directory that sits outside every git work tree.
#
# The user's convention puts throwaway scratch (the session
# scratchpad, debug dumps) in temp precisely because it is not
# held to the standards repo content is held to.
#
# The roots are /tmp, /private/tmp (macOS resolves the first to
# the second) and $TMPDIR.
#
# Each is compared by physical path, as a whole directory
# component, so a repo directory that merely contains "tmp" in
# its name never matches.
#
# A file inside a git work tree is never skipped, even under
# temp: it has a baseline and is real tracked content, which is
# also why this hook's own fixture repos under TMPDIR stay
# checked.
#
# An unset, empty or "/" TMPDIR adds no root - "/" would exempt
# every file on the machine.
is_ephemeral_temp_file() {
  local file_dir physical_dir root physical_root

  # why: claude-bash-write-guard.sh sets this to check a scratch
  # file before letting a `cat` copy it into a repo file.
  [ "${CLAUDE_PROSE_FORMAT_CHECK_SCRATCH:-}" = "1" ] && return 1
  file_dir="$(dirname -- "$1")"
  git -C "$file_dir" rev-parse --is-inside-work-tree >/dev/null 2>&1 && return 1
  physical_dir=$(cd -P -- "$file_dir" 2>/dev/null && pwd -P) || return 1

  for root in /tmp /private/tmp "${TMPDIR:-}"; do
    [ -n "$root" ] || continue
    physical_root=$(cd -P -- "$root" 2>/dev/null && pwd -P) || continue
    [ "$physical_root" = "/" ] && continue
    case "$physical_dir" in
      "$physical_root"|"$physical_root"/*) return 0 ;;
    esac
  done
  return 1
}

description_for_label() {
  case "$1" in
    density) echo "line over its cap (prose 512c/64w, bullet 256c/32w)" ;;
    hard-wrap) echo "paragraph split across physical lines" ;;
    bullet-gap) echo "bullet missing its blank line" ;;
    dangling-colon) echo "bullet ends in a colon but introduces no deeper item" ;;
    dangling-dash) echo "bullet ends in a dash and the next bullet continues its sentence" ;;
    staircase) echo "3+ single-child bullets, each a level deeper" ;;
    *) echo "" ;;
  esac
}

# check_file - run one file's checkers and print its report on
# stderr, returning 2 when it found anything and 0 when clean.
check_file() {
  local FILE_PATH="$1"
  [ -f "$FILE_PATH" ] || return 0
  is_ephemeral_temp_file "$FILE_PATH" && return 0

local base
base="$(basename -- "$FILE_PATH")"

# tasklist.md bodies are TaskGet text kept verbatim by the
# sweeper, so no edit may fix them. Exact basename only.
[ "$base" = "tasklist.md" ] && return 0

local checker_names=(check-density.sh check-hard-wrap.py check-bullet-gap.py check-bullet-structure.py)
local scope_flag rows_file hit_checkers_file name chk out rc total

# scope_flag is --changed-only only for a file inside a git
# work tree, resolved from the FILE's own directory - never
# the hook's cwd, which sits in a repo while the file may not.
#
# Outside a work tree get-changed-lines.sh has no baseline and
# exits 2, which every checker passes on as exit 2 and this
# hook reads as "no signal". With no baseline every line is
# this write's own, so the whole file is the honest scope.
#
# Deciding here, not by retrying on exit 2, keeps a transient
# failure inside a work tree from widening to a whole-file
# check.
scope_flag="--changed-only"
git -C "$(dirname -- "$FILE_PATH")" rev-parse --is-inside-work-tree >/dev/null 2>&1 || scope_flag=""

rows_file=$(mktemp)
hit_checkers_file=$(mktemp)

for name in "${checker_names[@]}"; do
  chk="$doc_scripts_dir/$name"
  [ -x "$chk" ] || continue

  case "$FILE_PATH" in
    -*) out=$("$chk" ${scope_flag:+"$scope_flag"} -- "$FILE_PATH" 2>/dev/null) ;;
    *) out=$("$chk" ${scope_flag:+"$scope_flag"} "$FILE_PATH" 2>/dev/null) ;;
  esac
  rc=$?

  # 0 = clean, anything but 0/1 = no signal from this checker -
  # never treated as a violation and never as a block.
  [ "$rc" -eq 1 ] || continue

  case "$name" in
    check-density.sh)
      printf '%s\n' "$out" | awk -F: '/^== / {next} NF>=3 {print "density\t" $1 "\t" $2 "c/" $3 "w"}' >> "$rows_file"
      ;;
    check-hard-wrap.py)
      printf '%s\n' "$out" | awk -F: '/^== / {next} NF>=1 {print "hard-wrap\t" $1 "\t"}' >> "$rows_file"
      ;;
    check-bullet-gap.py)
      printf '%s\n' "$out" | awk -F: '/^== / {next} NF>=2 {print "bullet-gap\t" $1 "\t" (NF>=3 ? $3 : "")}' >> "$rows_file"
      ;;
    check-bullet-structure.py)
      printf '%s\n' "$out" | awk -F: '/^== / {next} NF>=2 {print $2 "\t" $1 "\t"}' >> "$rows_file"
      ;;
  esac

  echo "$name" >> "$hit_checkers_file"
done

total=$(wc -l < "$rows_file" | tr -d ' ')
if [ "$total" -eq 0 ]; then
  rm -f "$rows_file" "$hit_checkers_file"
  return 0
fi

  print_markdown_report "$FILE_PATH" "$total" "$scope_flag" "$rows_file" "$hit_checkers_file" >&2
  rm -f "$rows_file" "$hit_checkers_file"
  return 2
}

print_markdown_report() {
  local file_path="$1" total="$2" scope_flag="$3" rows_file="$4" hit_checkers_file="$5"
  local labels_seen=() lines_for_label=()
  local base label seen l label_width count desc name_width name extra_flag quoted_path row_label line detail joined
  base="$(basename -- "$file_path")"

  local PROSE_RULES='Prose: small paragraphs of 1-4 sentences, blank line between each.
Bullets + sub-bullets: 1-2 sentences each.
One paragraph = one physical line - never hard-wrap. Never drop information.
Colon-ended bullet: nest the items it introduces under it, or end it with a period. Single-child chain 3+ levels deep: flatten it into siblings under the shared parent.
Dash-ended bullet whose next bullet continues its sentence: rewrite the pair as two full sentences, or rejoin them into one bullet. Before flattening a chain, rewrite as a full sentence any line that continues the sentence above it.'
  local FIX_LINE='Fix these by re-issuing Write/Edit with the corrected text. Never bypass this hook by writing or editing the file through Bash (sed, heredoc, redirect, tee, scripts).'
  local RULE_BLOCK="$PROSE_RULES"$'\n'"$FIX_LINE"

  printf 'prose-format: %s - %s violation%s\n\n' "$base" "$total" "$([ "$total" -eq 1 ] && echo "" || echo "s")"

  # labels_seen preserves first-appearance order across
  # checkers, matching the fixed run order above.
  while IFS=$'\t' read -r label _; do
    seen=0
    for l in "${labels_seen[@]:-}"; do
      [ "$l" = "$label" ] && seen=1 && break
    done
    [ "$seen" -eq 1 ] || labels_seen+=("$label")
  done < "$rows_file"

  # label_width is the widest label among this report's rows, so
  # every row's value column lines up under it.
  label_width=0
  for label in "${labels_seen[@]}"; do
    [ "${#label}" -gt "$label_width" ] && label_width="${#label}"
  done

  if [ "$total" -gt "$VIOLATION_THRESHOLD" ]; then
    for label in "${labels_seen[@]}"; do
      count=$(awk -F'\t' -v label="$label" '$1 == label {count++} END {print count+0}' "$rows_file")
      desc=$(description_for_label "$label")
      printf '  %-*s %3d  %s\n' "$((label_width + 2))" "$label" "$count" "$desc"
    done
    printf '\n%s\n\n' "$RULE_BLOCK"

    # name_width is the longest hit checker's basename, so every
    # printed command's flag-or-path lines up in one column
    # regardless of which checker names ran.
    name_width=0
    while IFS= read -r name; do
      [ "${#name}" -gt "$name_width" ] && name_width="${#name}"
    done < "$hit_checkers_file"

    while IFS= read -r name; do
      extra_flag=""
      case "$file_path" in
        -*) extra_flag="-- " ;;
      esac
      quoted_path=$(printf '%q' "$file_path")
      printf '  ~/unix-utils/configs/ai-docs/agents-cli/tools/doc-format/%-*s   %s%s%s\n' \
        "$name_width" "$name" "${scope_flag:+$scope_flag }" "$extra_flag" "$quoted_path"
    done < "$hit_checkers_file"
  else
    for label in "${labels_seen[@]}"; do
      # Only density rows carry a per-line c/w detail - it tells
      # the model how far over the cap a line is, which decides
      # one split vs four.
      #
      # hard-wrap/bullet-gap rows stay bare line numbers; a
      # flood of detail on every label defeats the
      # under-threshold regime's whole point.
      lines_for_label=()
      while IFS=$'\t' read -r row_label line detail; do
        [ "$row_label" = "$label" ] || continue
        if [ "$label" = "density" ] && [ -n "$detail" ]; then
          lines_for_label+=("L$line $detail")
        else
          lines_for_label+=("L$line")
        fi
      done < "$rows_file"
      joined=""
      for l in "${lines_for_label[@]}"; do
        if [ -z "$joined" ]; then
          joined="$l"
        else
          joined="$joined, $l"
        fi
      done
      printf '  %-*s %s\n' "$((label_width + 2))" "$label" "$joined"
    done
    printf '\n%s\n' "$RULE_BLOCK"
  fi
}

case "$TOOL_NAME" in
  Write|Edit) ;;
  *) exit 0 ;;
esac

FILE_PATH=$(printf '%s' "$INPUT" | jq -r '.tool_input.file_path // empty' 2>/dev/null)
[ -n "$FILE_PATH" ] || exit 0

# macOS Bash 3.2 lacks the lowercase expansion `${var,,}`.
ext="$(printf '%s' "${FILE_PATH##*.}" | tr '[:upper:]' '[:lower:]')"
case " ${PROSE_FORMAT_MARKDOWN_EXTENSIONS:-} " in
  *" $ext "*) ;;
  *) exit 0 ;;
esac

# LOCATE_EDITED_LINES_PY prints the line numbers an Edit's
# new_string occupies in the post-edit file, every occurrence,
# space-separated; nothing when new_string is empty or absent.
#
# Every occurrence, even without replace_all: the payload
# never says which copy the Edit wrote. The match is a
# substring one, so a short new_string also marks any other
# line containing it, re-reporting that line's old violations.
LOCATE_EDITED_LINES_PY='
import json, sys
new = json.load(sys.stdin).get("tool_input", {}).get("new_string")
if not isinstance(new, str) or not new:
    sys.exit(0)
with open(sys.argv[1], encoding="utf-8", errors="surrogateescape", newline="") as f:
    text = f.read()
written = new[:-1] if new.endswith("\n") else new
line_count = written.count("\n") + 1
lines = set()
start = text.find(new)
while start != -1:
    first = text.count("\n", 0, start) + 1
    lines.update(range(first, first + line_count))
    start = text.find(new, start + len(new))
print(" ".join(str(n) for n in sorted(lines)))
'

# why: an untracked or staged-new file has no git baseline, so
# without the Edit's own lines every pre-existing violation in
# it gets reported. get-changed-lines.sh applies the set to
# such files only, so a file in HEAD keeps its git-diff scope.
#
# A new_string not found, a python3 failure, or a Write leaves
# the set unset, which checks the whole untracked file.
unset DOC_STANDARDS_EDITED_LINES
if [ "$TOOL_NAME" = "Edit" ] && [ -f "$FILE_PATH" ]; then
  edited_lines=$(printf '%s' "$INPUT" | python3 -c "$LOCATE_EDITED_LINES_PY" "$FILE_PATH" 2>/dev/null) || edited_lines=""
  [ -n "$edited_lines" ] && export DOC_STANDARDS_EDITED_LINES="$edited_lines"
fi

check_file "$FILE_PATH" || exit 2
exit 0

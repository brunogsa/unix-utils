#!/usr/bin/env bash
# Tests for lateral-session.sh. Runs against a private tmux
# server so the live tmux is never touched, with a stub
# `claude` and `codex` on PATH so a real one can never start.

set -u

unset CODEX_THREAD_ID CODEX_SESSION_ID CODEX_VERSION CLAUDE_CODE_ENTRYPOINT

HERE="$(cd "$(dirname "$0")" && pwd)"
SCRIPT="$HERE/../lateral-session.sh"

WORK="$(mktemp -d)"
STUB_DIR="$WORK/bin"
OUT_DIR="$WORK/out"
mkdir -p "$STUB_DIR" "$OUT_DIR"

# The stub records what claude was started with, then sleeps
# so the window stays up until cleanup kills the server.
cat > "$STUB_DIR/claude" <<STUB
#!/usr/bin/env bash
pwd > "$OUT_DIR/pwd"
echo "\$#" > "$OUT_DIR/argc"
printf '%s' "\${1-}" > "$OUT_DIR/arg1"
printf '%s' "\${2-}" > "$OUT_DIR/arg2"
exec cat
STUB
chmod +x "$STUB_DIR/claude"

# The codex stub also records the hand-off tasklist it finds
# when it starts, proving the copy landed before the launch.
HANDOFF_DEST="$WORK/dest/session"
cat > "$STUB_DIR/codex" <<STUB
#!/usr/bin/env bash
pwd > "$OUT_DIR/codex-pwd"
echo "\$#" > "$OUT_DIR/codex-argc"
printf '%s' "\${1-}" > "$OUT_DIR/codex-arg1"
[ -f "$HANDOFF_DEST/tasklist.md" ] &&
  cp "$HANDOFF_DEST/tasklist.md" "$OUT_DIR/codex-tasklist-seen"
printf '%s' "\${2-}" > "$OUT_DIR/codex-arg2"
printf '%s' "\${3-}" > "$OUT_DIR/codex-arg3"
exec cat
STUB
chmod +x "$STUB_DIR/codex"

# PATH must hold the stubs BEFORE the tmux server starts: a
# window's command inherits the server's global environment,
# not the client's.
export PATH="$STUB_DIR:$PATH"

SOCK="lateral-session-test-$$-${RANDOM}"
tmux -f /dev/null -L "$SOCK" new-session -d -s t cat 2>/dev/null
SOCKET_PATH=$(tmux -L "$SOCK" display-message -p '#{socket_path}')
PANE=$(tmux -L "$SOCK" display-message -p '#{pane_id}')

cleanup() {
  tmux -L "$SOCK" kill-server 2>/dev/null
  rm -rf "$WORK"
}
trap cleanup EXIT

PASS=0
FAIL=0

# check <description> <expected> <actual>
check() {
  if [ "$2" = "$3" ]; then
    PASS=$((PASS + 1))
  else
    FAIL=$((FAIL + 1))
    echo "FAIL: $1 - expected [$2], got [$3]" >&2
  fi
}

windows() { tmux -L "$SOCK" list-windows -F x | wc -l | tr -d ' '; }

REPO_DIR="$WORK/repo"
mkdir -p "$REPO_DIR"
REPO_DIR="$(cd "$REPO_DIR" && pwd -P)"
PROMPT_FILE="$WORK/prompt.txt"
printf -- '-- starts with dashes\nsecond line' > "$PROMPT_FILE"

# wait_for <file> - polls up to 5s for the file to be non-empty.
wait_for() {
  local _
  for _ in $(seq 1 50); do
    [ -s "$1" ] && return 0
    sleep 0.1
  done
  return 1
}

# should open one window in the given repo dir running claude
# with `--` then the prompt as its only 2 args, leave
# automatic-rename at 1 with no window name, and exit 0 with
# no stdout
test_inherits_claude_with_double_dash_and_prompt() {
  local before out rc last
  before=$(windows)
  out=$(CLAUDE_CODE_ENTRYPOINT=cli TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" "$REPO_DIR" "$PROMPT_FILE" 2>"$WORK/stderr")
  rc=$?
  wait_for "$OUT_DIR/arg2"
  last=$(tmux -L "$SOCK" list-windows -F '#{window_id}' | tail -1)
  check "exit code" "0" "$rc"
  check "stdout is empty" "" "$out"
  check "one new window" "$((before + 1))" "$(windows)"
  check "claude cwd is the repo dir" "$REPO_DIR" \
    "$(cat "$OUT_DIR/pwd" 2>/dev/null)"
  check "claude gets exactly 2 args" "2" \
    "$(cat "$OUT_DIR/argc" 2>/dev/null)"
  check "first arg is --" "--" "$(cat "$OUT_DIR/arg1" 2>/dev/null)"
  check "second arg is the prompt" "$(cat "$PROMPT_FILE")" \
    "$(cat "$OUT_DIR/arg2" 2>/dev/null)"
  check "automatic-rename stays on (no window name)" "1" \
    "$(tmux -L "$SOCK" display-message -t "$last" \
      -p '#{automatic-rename}')"
}

# should exit 2 with a `lateral-session: refused` stderr prefix
# and open no window when TMUX is unset
test_refuses_when_tmux_unset() {
  local before err rc
  before=$(windows)
  # TMUX_TMPDIR points at an empty dir so a regressed guard
  # finds no server instead of reaching the user's live tmux.
  err=$(env -u TMUX TMUX_TMPDIR="$WORK/no-tmux-server" \
    bash "$SCRIPT" "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  check "exit code when TMUX unset" "2" "$rc"
  check "stderr prefix when TMUX unset" \
    "lateral-session: refused" "${err:0:24}"
  check "no window opened when TMUX unset" "$before" "$(windows)"
}

# should exit 2, name the missing repo path on stderr and open
# no window when the repo dir does not exist
test_refuses_when_repo_dir_missing() {
  local before err rc missing="$WORK/does-not-exist"
  before=$(windows)
  err=$(TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" "$missing" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  check "exit code when repo dir missing" "2" "$rc"
  check "stderr prefix when repo dir missing" \
    "lateral-session: refused" "${err:0:24}"
  case "$err" in
    *"$missing"*) check "stderr names the missing path" ok ok ;;
    *) check "stderr names the missing path" "$missing" "$err" ;;
  esac
  check "no window opened when repo dir missing" \
    "$before" "$(windows)"
}

# should deliver a 30,000-byte prompt with quotes, $HOME,
# $(date), a backtick, a blank line, ação and a first line
# starting with a dash, from a path holding a space and a
# single quote, intact minus trailing newlines
test_delivers_hostile_30000_byte_prompt_from_awkward_path() {
  local dir="$WORK/dir with a 'quote" file expected got body
  mkdir -p "$dir"
  file="$dir/prompt file's.txt"
  body="- starts with a dash"$'\n'
  body+="say \"hi\" and 'bye' \$HOME \$(date) \`id\`"$'\n\n'
  body+="ação: preço R\$ 10"$'\n'
  while [ "${#body}" -lt 30000 ]; do
    body+="0123456789abcdefghij ação 0123456789 \$X \"q\""$'\n'
  done
  printf '%s\n\n' "$body" > "$file"
  expected="${body%$'\n'}"
  rm -f "$OUT_DIR/arg1" "$OUT_DIR/arg2"
  TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" "$REPO_DIR" "$file"
  wait_for "$OUT_DIR/arg2"
  got=$(cat "$OUT_DIR/arg2" 2>/dev/null)
  check "prompt is at least 30000 bytes" "ok" \
    "$([ "$(wc -c < "$file")" -ge 30000 ] && echo ok || echo short)"
  check "first arg is --" "--" "$(cat "$OUT_DIR/arg1" 2>/dev/null)"
  check "prompt arrives intact" "$expected" "$got"
}

# should exit non-zero with tmux's own error and no refusal
# prefix when tmux new-window fails
test_passes_through_tmux_failure() {
  local err rc
  err=$(TMUX="$WORK/missing-socket,0,0" \
    TMUX_TMPDIR="$WORK/no-tmux-server" \
    bash "$SCRIPT" "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  check "exit code is tmux's own 1" "1" "$rc"
  case "$err" in
    "error connecting to"*) check "tmux's own error" ok ok ;;
    *) check "tmux's own error" "error connecting to ..." "$err" ;;
  esac
  case "$err" in
    *"lateral-session: refused"*)
      check "no refusal prefix" "absent" "present" ;;
    *) check "no refusal prefix" ok ok ;;
  esac
}

test_inherits_codex_through_a_symlinked_skill_directory() {
  local rc
  ln -s "$HERE/../.." "$WORK/lateral-skill"
  rm -f "$OUT_DIR"/codex-* "$OUT_DIR/arg1" "$OUT_DIR/arg2"
  CODEX_THREAD_ID=codex-parent TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$WORK/lateral-skill/scripts/lateral-session.sh" "$REPO_DIR" "$PROMPT_FILE"
  rc=$?
  wait_for "$OUT_DIR/codex-arg3"
  check "exit code when inheriting codex" "0" "$rc"
  check "codex cwd is the repo dir" "$REPO_DIR" \
    "$(cat "$OUT_DIR/codex-pwd" 2>/dev/null)"
  check "codex gets exactly 3 args" "3" \
    "$(cat "$OUT_DIR/codex-argc" 2>/dev/null)"
  check "codex first arg is --no-daemon" "--no-daemon" \
    "$(cat "$OUT_DIR/codex-arg1" 2>/dev/null)"
  check "codex second arg is --" "--" \
    "$(cat "$OUT_DIR/codex-arg2" 2>/dev/null)"
  check "codex third arg is the prompt" "$(cat "$PROMPT_FILE")" \
    "$(cat "$OUT_DIR/codex-arg3" 2>/dev/null)"
  check "claude did not start" "absent" \
    "$([ -e "$OUT_DIR/arg1" ] && echo present || echo absent)"
}

# make_handoff_sources - writes a tasklist, a notes file and a
# scratchpad holding a file and a nested file under $WORK/src
make_handoff_sources() {
  mkdir -p "$WORK/src/scratchpad/findings"
  printf '1. [Task] finish the parser\n' > "$WORK/src/tasklist.md"
  printf '## Decisions\n- keep the cache - cheaper\n' \
    > "$WORK/src/notes.md"
  printf 'diff of ação\n' > "$WORK/src/scratchpad/diff.txt"
  printf 'deep finding\n' \
    > "$WORK/src/scratchpad/findings/a.txt"
}

# should copy the tasklist, notes and scratchpad files into the
# receiving session's folders before the receiving tool starts
test_copies_handoff_and_honors_explicit_tool_with_both_vendor_markers() {
  local rc
  make_handoff_sources
  rm -f "$OUT_DIR"/codex-*
  CODEX_THREAD_ID=codex-parent CLAUDE_CODE_ENTRYPOINT=cli \
    TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --tool codex --handoff-dest "$HANDOFF_DEST" \
      --tasklist "$WORK/src/tasklist.md" \
      --notes "$WORK/src/notes.md" \
      --scratchpad "$WORK/src/scratchpad" \
      "$REPO_DIR" "$PROMPT_FILE"
  rc=$?
  wait_for "$OUT_DIR/codex-arg2"
  check "exit code with hand-off" "0" "$rc"
  check "tasklist is in the session folder" \
    "$(cat "$WORK/src/tasklist.md")" \
    "$(cat "$HANDOFF_DEST/tasklist.md" 2>/dev/null)"
  check "notes land in the session scratchpad" \
    "$(cat "$WORK/src/notes.md")" \
    "$(cat "$HANDOFF_DEST/scratchpad/notes.md" 2>/dev/null)"
  check "scratchpad file is copied" "diff of ação" \
    "$(cat "$HANDOFF_DEST/scratchpad/diff.txt" 2>/dev/null)"
  check "nested scratchpad file is copied" "deep finding" \
    "$(cat "$HANDOFF_DEST/scratchpad/findings/a.txt" 2>/dev/null)"
  check "tasklist was already there when codex started" \
    "$(cat "$WORK/src/tasklist.md")" \
    "$(cat "$OUT_DIR/codex-tasklist-seen" 2>/dev/null)"
}

# should exit 2 naming the missing notes file, open no window
# and create no session folder when a hand-off file is missing
test_refuses_before_window_when_handoff_file_missing() {
  local before err rc missing="$WORK/src/gone-notes.md"
  make_handoff_sources
  rm -rf "$WORK/dest"
  before=$(windows)
  err=$(TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --tool codex --handoff-dest "$HANDOFF_DEST" \
      --tasklist "$WORK/src/tasklist.md" \
      --notes "$missing" \
      --scratchpad "$WORK/src/scratchpad" \
      "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  check "exit code when hand-off file missing" "2" "$rc"
  check "stderr prefix when hand-off file missing" \
    "lateral-session: refused" "${err:0:24}"
  case "$err" in
    *"$missing"*) check "stderr names the missing file" ok ok ;;
    *) check "stderr names the missing file" "$missing" "$err" ;;
  esac
  check "no window opened when hand-off file missing" \
    "$before" "$(windows)"
  check "no session folder created" "absent" \
    "$([ -e "$HANDOFF_DEST" ] && echo present || echo absent)"
}

# assert_refused <label> <window-count-before> <stderr>
# <exit-code> - checks the refusal contract: exit 2, the
# `lateral-session: refused` prefix and no new window.
assert_refused() {
  check "exit code for $1" "2" "$4"
  check "stderr prefix for $1" \
    "lateral-session: refused" "${3:0:24}"
  check "no window opened for $1" "$2" "$(windows)"
}

test_refuses_ambiguous_nested_vendor_without_an_explicit_tool() {
  local before err rc
  before=$(windows)
  err=$(CODEX_THREAD_ID=codex-parent CLAUDE_CODE_ENTRYPOINT=cli \
    TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  assert_refused "ambiguous nested vendor" "$before" "$err" "$rc"
  case "$err" in
    *"--tool"*) check "refusal names the tool override" ok ok ;;
    *) check "refusal names the tool override" "--tool" "$err" ;;
  esac
}

# should exit 2 and open no window when the target tool is
# unknown
test_refuses_unknown_target_tool() {
  local before err rc
  before=$(windows)
  err=$(TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --tool gemini "$REPO_DIR" "$PROMPT_FILE" \
    2>&1 >/dev/null)
  rc=$?
  assert_refused "unknown tool" "$before" "$err" "$rc"
}

# should exit 2 and open no window when --handoff-dest is
# given with a missing tasklist file
test_refuses_when_handoff_tasklist_missing() {
  local before err rc
  make_handoff_sources
  before=$(windows)
  err=$(TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --handoff-dest "$WORK/dest-a" \
      --tasklist "$WORK/src/gone-tasklist.md" \
      --notes "$WORK/src/notes.md" \
      --scratchpad "$WORK/src/scratchpad" \
      "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  assert_refused "missing tasklist" "$before" "$err" "$rc"
}

# should exit 2 and open no window when --handoff-dest is
# given with a missing scratchpad dir
test_refuses_when_handoff_scratchpad_missing() {
  local before err rc
  make_handoff_sources
  before=$(windows)
  err=$(TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --handoff-dest "$WORK/dest-b" \
      --tasklist "$WORK/src/tasklist.md" \
      --notes "$WORK/src/notes.md" \
      --scratchpad "$WORK/src/gone-scratchpad" \
      "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?
  assert_refused "missing scratchpad" "$before" "$err" "$rc"
}

# should exit 2 and open no window when the hand-off copy
# fails because the destination sits under a regular file
test_refuses_when_handoff_copy_fails() {
  local before err rc
  make_handoff_sources
  printf 'not a dir' > "$WORK/blocker"
  before=$(windows)
  err=$(TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --handoff-dest "$WORK/blocker/session" \
      --tasklist "$WORK/src/tasklist.md" \
      --notes "$WORK/src/notes.md" \
      --scratchpad "$WORK/src/scratchpad" \
      "$REPO_DIR" "$PROMPT_FILE" 2>&1 >/dev/null)
  rc=$?

  # mkdir's own error precedes the refusal line, so match
  # the refusal line itself.
  err=$(printf '%s\n' "$err" | grep -m1 '^lateral-session: refused')
  assert_refused "failed copy" "$before" "$err" "$rc"
}

# should exit 2 with a `lateral-session: refused` stderr prefix
# within 3 seconds when a value flag is the last argument,
# instead of looping on it forever
test_refuses_value_flag_without_value() {
  local err rc pid
  TMUX="$SOCKET_PATH,0,0" TMUX_PANE="$PANE" \
    bash "$SCRIPT" --tool 2>"$WORK/flag-stderr" >/dev/null &
  pid=$!
  for _ in $(seq 1 30); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 0.1
  done
  if kill -0 "$pid" 2>/dev/null; then
    kill -9 "$pid" 2>/dev/null
    wait "$pid" 2>/dev/null
    rc="hung"
  else
    wait "$pid" 2>/dev/null
    rc=$?
  fi
  err=$(cat "$WORK/flag-stderr")
  check "exit code for a flag with no value" "2" "$rc"
  check "stderr prefix for a flag with no value" \
    "lateral-session: refused" "${err:0:24}"
}

test_refuses_when_tmux_unset
test_refuses_value_flag_without_value
test_refuses_unknown_target_tool
test_refuses_when_handoff_tasklist_missing
test_refuses_when_handoff_scratchpad_missing
test_refuses_when_handoff_copy_fails
test_refuses_when_repo_dir_missing
test_inherits_claude_with_double_dash_and_prompt
test_delivers_hostile_30000_byte_prompt_from_awkward_path
test_passes_through_tmux_failure
test_inherits_codex_through_a_symlinked_skill_directory
test_copies_handoff_and_honors_explicit_tool_with_both_vendor_markers
test_refuses_before_window_when_handoff_file_missing
test_refuses_ambiguous_nested_vendor_without_an_explicit_tool

echo "lateral-session: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]

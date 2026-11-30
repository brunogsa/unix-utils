#!/usr/bin/env bash

# test-statusline-tier.sh - plain-bash test file for
# statusline-tier.sh, the tier-read and pacing-arithmetic
# segment behind the ccstatusline Custom Command widget.
#
# That widget is the only custom code the
# claude-cost-controls plan adds.

# Usage:
#   bash test-statusline-tier.sh

# No bats dependency by design - same precedent as these
# sibling suites under configs/ai-docs/agents-cli/:
#
# - hooks/tests/test-claude-implement-compact-reminder.sh
# - tests/test-global-config-invariants.sh

# Every fixture below runs under a scratch $HOME plus explicit
# STATUSLINE_* path overrides, and PATH is prepended with a
# fake `security` binary per test.
#
# The real ~/.claude/.credentials.json, the real login
# Keychain, and the real ~/.claude/.statusline-tier-cache are
# never touched.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT_UNDER_TEST="$script_dir/../statusline-tier.sh"
repo_root="$(cd "$script_dir/../../../../.." && pwd)"
SETTINGS_JSON="$repo_root/configs/ai-docs/agents-cli/settings.json"
CCSTATUSLINE_CONFIG_SRC="$repo_root/configs/ai-docs/agents-cli/ccstatusline/settings.json"

# snapshot_statusline_command - copy <src>'s
# statusLine.command into <dest>, the file every later read
# in this suite is served from.
#
# Usage:
#   snapshot_statusline_command <src> <dest>
#
# stdout: none
# exit: 0 once <dest> holds the command, 1 without writing
#   <dest> when <src> carries no readable statusLine.command
#
# Why a snapshot rather than a read per assertion: this
# settings.json is rewritten under the suite by every
# concurrent Claude Code session, because /model, /effort
# and /advisor each write it mid-session.
#
# Re-reading it nine times made the render assertions depend
# on whether a sibling session happened to be mid-write - three
# failed inside one full run and the same three passed in an
# isolated re-run seconds later.
snapshot_statusline_command() {
  local src="$1" dest="$2" statusline_command
  statusline_command="$(jq -r '.statusLine.command // empty' "$src" 2>/dev/null)"

  # Empty covers both halves of the rename window a writer
  # opens: the path resolving to nothing, and a file that
  # parses but has no statusLine yet.
  #
  # Failing here turns either into one startup error rather
  # than a dozen render assertions comparing against an empty
  # command.
  [ -n "$statusline_command" ] || return 1
  printf '%s\n' "$statusline_command" >"$dest"
}

# configured_statusline_command - the snapshotted
# statusLine.command.
#
# Snapshotting the working tree rather than HEAD keeps what
# the live read was there for: the StatusLineRender tests go
# RED before the wiring commit lands and GREEN right after
# the Edit, with no commit in between.
configured_statusline_command() {
  cat "$SETTINGS_COMMAND_SNAPSHOT"
}

SETTINGS_COMMAND_SNAPSHOT="$(mktemp "${TMPDIR:-/tmp}/statusline-tier-command.XXXXXX")"
if ! snapshot_statusline_command "$SETTINGS_JSON" "$SETTINGS_COMMAND_SNAPSHOT"; then
  printf 'no readable .statusLine.command in %s\n' "$SETTINGS_JSON" >&2
  exit 1
fi

pass_count=0
fail_count=0

# assert_eq - inline assert helper: compares expected vs
# actual, prints ok/not-ok.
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

# fresh_sandbox - a scratch dir for one test's $HOME,
# cache, credentials file and fake-binary PATH prepend,
# torn down by the caller when done.
fresh_sandbox() {
  mktemp -d "${TMPDIR:-/tmp}/statusline-tier-test.XXXXXX"
}

it_should_keep_serving_the_snapshotted_statusline_command_after_the_source_settings_file_is_rewritten() {
  local sandbox source_settings snapshot
  sandbox="$(fresh_sandbox)"
  source_settings="$sandbox/settings.json"
  snapshot="$sandbox/statusline-command"
  printf '{"statusLine":{"command":"echo snapshotted-command"}}\n' >"$source_settings"

  snapshot_statusline_command "$source_settings" "$snapshot"

  # What a concurrent Claude Code session does to this file
  # mid-suite: /model, /effort and /advisor each rewrite
  # settings.json.
  #
  # One landed between two assertions is what turned three
  # StatusLineRender tests red inside a full run that passed
  # on its isolated re-run.
  printf '{"statusLine":{"command":"echo a-sibling-sessions-command"}}\n' >"$source_settings"

  assert_eq \
    "SettingsSnapshot > should keep serving the snapshotted statusline command after the source settings file is rewritten" \
    "echo snapshotted-command" \
    "$(SETTINGS_COMMAND_SNAPSHOT="$snapshot" configured_statusline_command)"
  rm -rf "$sandbox"
}

it_should_report_failure_and_write_no_snapshot_when_the_source_settings_file_is_unreadable() {
  local sandbox snapshot status snapshot_state
  sandbox="$(fresh_sandbox)"
  snapshot="$sandbox/statusline-command"

  # Every settings.json writer swaps the file in by rename,
  # so the path resolves to nothing for the width of that
  # swap.
  #
  # Serving an empty command from that window is what made
  # the flake read as a dozen wrong render assertions instead
  # of one unreadable-source error.
  snapshot_statusline_command "$sandbox/never-written.json" "$snapshot"
  status=$?
  snapshot_state=absent
  [ -e "$snapshot" ] && snapshot_state=present

  assert_eq \
    "SettingsSnapshot > should report failure when the source settings file is unreadable" \
    "1" "$status"
  assert_eq \
    "SettingsSnapshot > should write no snapshot when the source settings file is unreadable" \
    "absent" "$snapshot_state"
  rm -rf "$sandbox"
}

it_should_keep_serving_the_snapshotted_statusline_command_after_the_source_settings_file_is_rewritten
it_should_report_failure_and_write_no_snapshot_when_the_source_settings_file_is_unreadable

# One `security` fake serves every test, symlinked into
# each sandbox, because an endpoint-security agent
# (SentinelOne on this machine) scans a newly written
# script the FIRST time it is executed.
#
# Measured here: 7.8-12.3s for a fresh shell script,
# against 0.04s for every exec after it, and 0.05s through
# a symlink to an already-scanned one.
#
# The scan keys on the file, not its bytes, so writing the
# same fake into a fresh sandbox per test pays full price
# every time (measured: 8.5s for a byte-identical copy).
#
# That matters because the production Keychain read is
# bounded at 3s (STATUSLINE_KEYCHAIN_TIMEOUT_SECS): a
# per-test fake gets scanned INSIDE that window, so the
# watchdog kills it before it ever prints.
#
# Five tests failed exactly that way - four on an empty
# read, one on elapsed=5s - and the suite spent ~1m50s of
# its runtime being scanned.
#
# Production never pays this: the real `security` is a
# Mach-O binary macOS scanned long ago (measured: 0.03s).
SHARED_FAKE_BIN_DIR="$(mktemp -d "${TMPDIR:-/tmp}/statusline-tier-shared-fakes.XXXXXX")"

# One EXIT trap serves every suite-scoped temp path, because
# a second `trap ... EXIT` would replace this one rather than
# run beside it.
trap 'rm -rf "$SHARED_FAKE_BIN_DIR" "$SETTINGS_COMMAND_SNAPSHOT"' EXIT

# The per-test fixture is read from the directory the fake
# was invoked THROUGH rather than baked into its text,
# which is what lets a single scanned file serve every
# test.
#
# $0 is the symlink PATH resolved to, not its target, so
# dirname lands on the calling test's own sandbox.
#
# Fields are read positionally, one per line, so a JSON
# secret carrying quotes needs no escaping on either side.
cat >"$SHARED_FAKE_BIN_DIR/security" <<'SHARED_FAKE_SECURITY'
#!/usr/bin/env bash
{
  read -r fake_mdat
  read -r fake_kill_parent
  read -r fake_delay_after_secret_secs
  read -r fake_secret_read_sentinel
  read -r fake_mode
} < "$(dirname "$0")/security-fixture"

case "$*" in
  *" -w"*)
    if [ "$fake_mode" = "hang" ]; then
      exec sleep 999999
    fi
    [ -n "$fake_secret_read_sentinel" ] && touch "$fake_secret_read_sentinel"
    printf '%s' "$fake_mode"
    if [ "$fake_kill_parent" = "kill-parent" ]; then
      kill -TERM "$PPID" 2>/dev/null
      # Wait for the parent to die, at most 1s.
      for _ in $(seq 1 100); do
        kill -0 "$PPID" 2>/dev/null || break
        sleep 0.01
      done
    fi
    if [ "$fake_delay_after_secret_secs" != "0" ]; then
      sleep "$fake_delay_after_secret_secs"
    fi
    ;;
  *)
    printf 'keychain: "Claude Code-credentials"\nclass: "genp"\nattributes:\n    "cdat"<timedate>=%s\n    "mdat"<timedate>=%s\n' "$fake_mdat" "$fake_mdat"
    ;;
esac
SHARED_FAKE_SECURITY
chmod +x "$SHARED_FAKE_BIN_DIR/security"

# Pay the scan once, here, outside any bounded read.
#
# The warm-up argument must not contain " -w", so it takes
# the attribute branch and runs none of the mode-specific
# paths a real test selects.
printf '\n\n0\n\n\n' >"$SHARED_FAKE_BIN_DIR/security-fixture"
"$SHARED_FAKE_BIN_DIR/security" warm-up >/dev/null 2>&1 </dev/null

# write_fake_security - points "$bin_dir/security" at the
# shared fake above, ahead of PATH, so tests never shell
# out to the real macOS Keychain.
#
# $mdat is the attribute-read fixture value
# (YYYYMMDDHHMMSSZ format matching real
# `security find-generic-password` output).
#
# $mode selects the -w (secret) response: a literal JSON
# blob, or "hang" to simulate a blocking Keychain
# password-prompt dialog.
#
# $kill_parent, when passed the literal "kill-parent",
# makes the fake send SIGTERM to its own parent PID right
# after writing the secret to stdout, then sleep briefly
# before exiting.
#
# This deterministically simulates an external kill
# (e.g. ccstatusline's own execSync timeout).
#
# The kill lands on the reading process after the secret
# has already left `security` but before any cleanup on
# the caller's side has run.
#
# No sleep-based race is needed, since the signal is sent
# while the fake is still alive (sleeping), guaranteeing
# delivery precedes its own exit.
#
# $delay_after_secret_secs, when non-zero, keeps the fake
# alive (and its stdout pipe open) for that many seconds
# right after handing over the secret, before it exits
# normally.
#
# This widens the window a concurrent watcher gets to observe
# filesystem state while the read is still in flight, rather
# than only after it returns - existing callers omit it and
# see no behavior change (default 0 = no delay).
#
# $secret_read_sentinel, when non-empty, is touched on the
# -w read only, so a test can prove whether a cache hit
# reached the secret read at all - the attribute read
# happens either way and must not be mistaken for it.
write_fake_security() {
  local bin_dir="$1" mdat="$2" mode="$3" kill_parent="${4:-}" delay_after_secret_secs="${5:-0}" secret_read_sentinel="${6:-}"
  printf '%s\n%s\n%s\n%s\n%s\n' \
    "$mdat" "$kill_parent" "$delay_after_secret_secs" "$secret_read_sentinel" "$mode" \
    >"$bin_dir/security-fixture"
  ln -sf "$SHARED_FAKE_BIN_DIR/security" "$bin_dir/security"
}

# write_fake_mktemp_scoped_to_tmpdir - installs a fake
# `mktemp` binary at "$bin_dir/mktemp" ahead of PATH,
# forwarding to the real one but forcing a no-template call
# into $TMPDIR.
#
# This works around a real discovery made while testing the
# F7 fix: BSD mktemp on macOS (unlike GNU mktemp) ignores
# the $TMPDIR env var for a bare `mktemp` call and always
# resolves the OS-assigned per-user temp dir instead.
#
# So a test that scopes TMPDIR to a sandbox and then greps
# that sandbox for a leaked file would silently miss it on
# macOS, passing for the wrong reason.
write_fake_mktemp_scoped_to_tmpdir() {
  local bin_dir="$1"
  cat >"$bin_dir/mktemp" <<'EOF'
#!/usr/bin/env bash
if [ "$#" -eq 0 ]; then
  exec /usr/bin/mktemp "${TMPDIR:-/tmp}/tmp.XXXXXXXXXX"
fi
exec /usr/bin/mktemp "$@"
EOF
  chmod +x "$bin_dir/mktemp"
}

# The ccburn, ccstatusline and stat fakes never vary per
# test, so each is written once here and linked into every
# sandbox; a per-test copy would pay the first-exec scan
# described above again.
cat >"$SHARED_FAKE_BIN_DIR/ccburn" <<'SHARED_FAKE_CCBURN'
#!/usr/bin/env bash
cat
SHARED_FAKE_CCBURN
chmod +x "$SHARED_FAKE_BIN_DIR/ccburn"
"$SHARED_FAKE_BIN_DIR/ccburn" </dev/null >/dev/null 2>&1

# write_fake_ccburn - installs a fake `ccburn` binary that
# mirrors the real one's confirmed contract.
#
# That contract: `ccburn collect` reads Claude Code's stdin
# JSON, side-effects a usage snapshot, and passes the same
# JSON through on stdout unchanged.
#
# The fake is reduced to the pass-through half, since the
# snapshot write is ccburn's own tested behavior, not this
# repo's.
write_fake_ccburn() {
  local bin_dir="$1"
  ln -sf "$SHARED_FAKE_BIN_DIR/ccburn" "$bin_dir/ccburn"
}

# write_usage_cache_fixture - seeds ccstatusline's own
# usage cache inside a sandbox $HOME, so the spend row
# renders from fixture data instead of the live API.
#
# ccstatusline fetches /api/oauth/usage for any configured
# extra-usage widget, because `extra_usage` never appears
# in the rate_limits the statusline JSON carries.
#
# Its fetch reads this file first and returns early when
# the file is newer than the 180s cache age, which writing
# it here satisfies.
#
# That early return only happens when the caller also
# installs a fake `security`.
#
# The cache is accepted only if the CURRENT token is null,
# and on macOS the token is read from the real login
# Keychain no matter what $HOME says.
#
# $used_cents and $limit_cents are the API's own units -
# `extra_usage.used_credits` and `extra_usage.monthly_limit`
# are both cents.
#
# The file name is `usage-<hash>.json`, where <hash> is the
# first 16 hex digits of the SHA-256 of the resolved Claude
# config dir ($sandbox/.claude here).
#
# That is ccstatusline 2.2.34's `getUsageFilePath`, which
# keeps one cache per config dir.
#
# A plain `usage.json` is never read, and the widget then
# renders "[No credentials]".
write_usage_cache_fixture() {
  local sandbox="$1" used_cents="$2" limit_cents="$3"
  local config_dir config_hash
  mkdir -p "$sandbox/.cache/ccstatusline" "$sandbox/.claude"
  config_dir="$(cd "$sandbox/.claude" && pwd)"
  config_hash="$(printf '%s' "$config_dir" | shasum -a 256 | cut -c1-16)"
  cat >"$sandbox/.cache/ccstatusline/usage-$config_hash.json" <<EOF
{"sessionUsage":0,"weeklyUsage":0,"extraUsageEnabled":true,
 "extraUsageLimit":$limit_cents,"extraUsageUsed":$used_cents,
 "extraUsageCurrency":"USD"}
EOF
}

cat >"$SHARED_FAKE_BIN_DIR/ccstatusline" <<'SHARED_FAKE_CCSTATUSLINE'
#!/usr/bin/env bash
payload="$(cat)"
config_file="$HOME/.config/ccstatusline/settings.json"
out=""
while IFS= read -r widget; do
  type=$(printf '%s' "$widget" | jq -r '.type')
  case "$type" in
    custom-command)
      marker=$(printf '%s' "$widget" | jq -r '.id')
      cmd=$(printf '%s' "$widget" | jq -r '.commandPath')
      val=$(printf '%s' "$payload" | eval "$cmd" 2>/dev/null)
      status=$?
      [ "$status" -ne 0 ] && val="[Exit: ${status}]"
      ;;
    custom-text)
      marker="text"
      val=$(printf '%s' "$widget" | jq -r '.customText')
      ;;
    model)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.model.display_name // .model // empty')
      ;;
    thinking-effort)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.effort.level // empty')
      ;;
    context-length)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.context_window.context_window_size // empty')
      ;;
    context-percentage)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.context_window.used_percentage // empty')
      ;;
    session-cost)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.cost.total_cost_usd // empty')
      ;;
    session-usage)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.five_hour.used_percentage // empty')
      ;;
    reset-timer)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.five_hour.resets_at // empty')
      ;;
    weekly-usage)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.seven_day.used_percentage // empty')
      ;;
    weekly-reset-timer)
      marker="$type"
      val=$(printf '%s' "$payload" | jq -r '.rate_limits.seven_day.resets_at // empty')
      ;;
    *)
      marker="$type"
      val=""
      ;;
  esac
  [ -n "$val" ] && out="${out}[${marker}:${val}]"
done < <(jq -c '.lines[][]' "$config_file")
printf '%s\n' "$out"
SHARED_FAKE_CCSTATUSLINE
chmod +x "$SHARED_FAKE_BIN_DIR/ccstatusline"

# The fake reads its widgets from the calling test's own
# $HOME, so the warm-up needs no settings file: it execs
# the fake; jq finds no settings file, so the fake prints
# an empty line, and the exec alone is what the scan needs.
HOME=/nonexistent "$SHARED_FAKE_BIN_DIR/ccstatusline" </dev/null >/dev/null 2>&1

# write_fake_ccstatusline - installs a fake `ccstatusline`
# binary that reads the SAME config shape the real one
# reads from "$HOME/.config/ccstatusline/settings.json"
# (confirmed via ccstatusline.js's DEFAULT_SETTINGS_PATH).
#
# It also reads the same stdin JSON payload a Custom
# Command widget receives (confirmed via
# CustomCommand.tsx's render(): the full payload piped to
# item.commandPath's stdin).
#
# For each configured widget it either execs the real
# commandPath or extracts a fixed jq path.
#
# The exec branch covers custom-command widgets - that is
# what actually proves our config wires statusline-tier.sh
# correctly.
#
# The jq branch covers the handful of built-in widget types
# this repo's config uses, a stand-in for ccstatusline's
# own, out-of-scope rendering.
#
# Each present value is emitted as "[id-or-type: value]".
#
# For custom-command widgets specifically, this branches on
# EXIT STATUS, matching ccstatusline's own
# CustomCommandWidget.render().
#
# A non-zero exit makes the real widget's execSync() throw,
# and its catch block renders a visible "[Exit: N]" token
# regardless of any stdout the process produced.
#
# Only an exit-zero run with empty stdout reaches the real
# widget's "return output || null" omission path (AC-11
# auto-review finding F3).
#
# Branching on stdout emptiness alone let a script that
# exits non-zero on the unavailable path pass tests while
# the real widget would still render "[Exit: N]" on screen.
write_fake_ccstatusline() {
  local bin_dir="$1"
  ln -sf "$SHARED_FAKE_BIN_DIR/ccstatusline" "$bin_dir/ccstatusline"
}

# marker_value - extracts "value" from one "[marker:value]"
# chunk in a render_status_line output string, or prints
# nothing if the marker is absent (an omitted segment).
marker_value() {
  local output="$1" marker="$2"
  printf '%s' "$output" | grep -oE "\[${marker}:[^]]*\]" | sed -E "s/\[${marker}:([^]]*)\]/\1/"
}

# ============================================================
# describe("FakeCcstatuslineExitStatus")
# ============================================================

# Isolated, fast, synthetic-command proofs that
# write_fake_ccstatusline itself branches on the
# custom-command widget's EXIT STATUS the way the real
# ccstatusline widget does.
#
# The branch is on exit status, not on stdout emptiness
# (auto-review#F3).
#
# These are deliberately independent of statusline-tier.sh:
# they exercise only the fake's own branching logic, so a
# regression here is diagnosed without also needing to
# reason about Keychain timeouts or caching.

it_should_render_an_exit_n_token_when_a_custom_command_widget_exits_non_zero() {
  local sandbox bin_dir output
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.config/ccstatusline"
  write_fake_ccstatusline "$bin_dir"
  printf '{"lines":[[{"type":"custom-command","id":"broken","commandPath":"exit 3"}]]}' \
    >"$sandbox/.config/ccstatusline/settings.json"

  output=$(printf '{}' | HOME="$sandbox" PATH="$bin_dir:/usr/bin:/bin" ccstatusline)

  assert_eq \
    "FakeCcstatuslineExitStatus > failure > should render an [Exit: N]-shaped token when a custom-command widget exits non-zero, matching ccstatusline's real execSync catch behavior" \
    "[broken:[Exit: 3]]" "$output"
  rm -rf "$sandbox"
}

it_should_omit_a_custom_command_widget_that_exits_zero_with_empty_stdout() {
  local sandbox bin_dir output
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.config/ccstatusline"
  write_fake_ccstatusline "$bin_dir"
  printf '{"lines":[[{"type":"custom-command","id":"quiet","commandPath":"exit 0"}]]}' \
    >"$sandbox/.config/ccstatusline/settings.json"

  output=$(printf '{}' | HOME="$sandbox" PATH="$bin_dir:/usr/bin:/bin" ccstatusline)

  assert_eq \
    "FakeCcstatuslineExitStatus > happy > should omit a custom-command widget that exits zero with empty stdout, matching ccstatusline's real 'return output || null' path" \
    "" "$output"
  rm -rf "$sandbox"
}

it_should_render_an_exit_n_token_when_a_custom_command_widget_exits_non_zero
it_should_omit_a_custom_command_widget_that_exits_zero_with_empty_stdout

# ============================================================
# describe("StatusLineRender")
# ============================================================

it_should_render_tier_model_effort_context_window_advisor_context_percent_cost_duration_and_both_windows() {
  local sandbox bin_dir now resets_5h resets_7d payload output
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"
  printf '{"subscriptionType":"max"}' >"$sandbox/.claude/.credentials.json"
  printf '{"advisorModel":"opus"}' >"$sandbox/.claude/settings.json"
  write_fake_ccburn "$bin_dir"
  write_fake_ccstatusline "$bin_dir"

  now=$(date +%s)

  # elapsed 12960s of an 18000s window -> expected 72%
  resets_5h=$((now + 5040))

  # elapsed 151200s of a 604800s window -> expected 25%
  resets_7d=$((now + 453600))
  payload=$(cat <<JSON
{
  "model": {"display_name": "Sonnet 5"},
  "effort": {"level": "high"},
  "context_window": {"context_window_size": 200000, "used_percentage": 34},
  "cost": {"total_cost_usd": 1.23, "total_duration_ms": 7500000},
  "rate_limits": {
    "five_hour": {"used_percentage": 40, "resets_at": $resets_5h},
    "seven_day": {"used_percentage": 55, "resets_at": $resets_7d}
  }
}
JSON
  )

  output=$(
    printf '%s' "$payload" | HOME="$sandbox" PATH="$bin_dir:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)"
  )

  local tier advisor duration builtins_present marker
  tier=$(marker_value "$output" "tier")
  advisor=$(marker_value "$output" "advisor")
  duration=$(marker_value "$output" "duration")

  builtins_present=true
  for marker in model thinking-effort context-length context-percentage \
    session-cost session-usage reset-timer weekly-usage weekly-reset-timer; do
    [ -n "$(marker_value "$output" "$marker")" ] || builtins_present=false
  done

  # Only tier/advisor/duration are asserted by value here.
  #
  # The expected-pace percentages this config once rendered
  # via two custom-command widgets are now drawn by the
  # built-in usage widgets' own cursor, so no custom-command
  # marker carries them any more.
  #
  # Their real values are pinned where they are now visible:
  # the cursor-position assertion in StatusLineRealRender.
  assert_eq \
    "StatusLineRender > happy > should render tier, model, effort, context window, advisor, context percent, cost, duration and both windows" \
    "Max opus · ⏱ 2h true" "$tier $advisor $duration $builtins_present"
  rm -rf "$sandbox"
}

it_should_render_the_literal_none_for_the_advisor_field_when_no_advisormodel_is_configured() {
  local sandbox bin_dir payload output advisor
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"
  printf '{"subscriptionType":"max"}' >"$sandbox/.claude/.credentials.json"

  # Deliberately no $sandbox/.claude/settings.json at all:
  # read_advisor_field falls back to "none" when the file is
  # missing.
  write_fake_ccburn "$bin_dir"
  write_fake_ccstatusline "$bin_dir"

  payload='{"model":{"display_name":"Sonnet 5"},"cost":{"total_duration_ms":0}}'
  output=$(
    printf '%s' "$payload" | HOME="$sandbox" PATH="$bin_dir:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)"
  )
  advisor=$(marker_value "$output" "advisor")

  assert_eq \
    "StatusLineRender > happy > should render the literal none for the advisor field when no advisorModel is configured" \
    "none" "$advisor"
  rm -rf "$sandbox"
}

it_should_render_the_remaining_segments_when_the_cost_segment_has_no_data_yet() {
  local sandbox bin_dir payload output tier cost_present
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"
  printf '{"subscriptionType":"max"}' >"$sandbox/.claude/.credentials.json"
  write_fake_ccburn "$bin_dir"
  write_fake_ccstatusline "$bin_dir"

  # No "cost" key at all: the session-cost segment's data
  # is unavailable.
  payload='{"model":{"display_name":"Sonnet 5"},"effort":{"level":"high"}}'
  output=$(
    printf '%s' "$payload" | HOME="$sandbox" PATH="$bin_dir:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)"
  )
  tier=$(marker_value "$output" "tier")
  cost_present=no
  [ -n "$(marker_value "$output" "session-cost")" ] && cost_present=yes

  assert_eq \
    "StatusLineRender > corner > should render the remaining segments when the cost segment has no data yet" \
    "Max no" "$tier $cost_present"
  rm -rf "$sandbox"
}

it_should_render_nothing_and_exit_zero_when_ccstatusline_or_ccburn_is_not_installed() {
  local output status
  output=$(
    printf '{}' | PATH="/usr/bin:/bin" \
      bash -c "$(configured_statusline_command)"
  )
  status=$?

  assert_eq \
    "StatusLineRender > failure > should render nothing and exit zero when ccstatusline or ccburn is not installed" \
    " 0" "$output $status"
}

# The integration-level proof for AC-11/AC-12
# (auto-review#F3).
#
# It drives the committed config and the real
# statusline-tier.sh through the (now exit-status-aware)
# fake ccstatusline, with the Keychain read forced past its
# timeout so the tier segment's data is unavailable.
#
# Before the F3 fix, resolve_tier's internal failure
# propagated all the way out to the script's own exit
# status.
#
# So the fixed fake would render "[tier:[Exit: 1]]" here -
# exactly the "[Exit: 1]" the maintainer's screenshot
# showed on screen.
#
# This is what proves the production fix, not just the fake
# fix: the CLI-boundary test below already proves the
# script's own exit code/stdout contract in isolation.
#
# This test proves that contract is what the real
# widget-composition pipeline actually renders.
it_should_omit_the_tier_segment_rather_than_surface_an_exit_n_token_when_tier_data_is_unavailable() {
  local sandbox bin_dir payload output tier_marker model_marker
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"

  # No credentials file: forces the Keychain branch.
  #
  # The fake `security` hangs on the -w (secret) read, so
  # resolve_tier only succeeds if the bounded timeout below
  # is honored.
  #
  # It fails either way, exercising the code path AC-12
  # requires the tier segment to be omitted for.
  write_fake_security "$sandbox" "20260730082118Z" "hang"
  write_fake_ccburn "$bin_dir"
  write_fake_ccstatusline "$bin_dir"

  payload='{"model":{"display_name":"Sonnet 5"}}'
  output=$(
    printf '%s' "$payload" | HOME="$sandbox" STATUSLINE_KEYCHAIN_TIMEOUT_SECS=1 \
      PATH="$bin_dir:$sandbox:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)"
  )

  tier_marker="absent"
  printf '%s' "$output" | grep -q '\[tier:' && tier_marker="present:$(marker_value "$output" tier)"

  assert_eq \
    "StatusLineRender > failure > should omit the tier segment rather than surface an [Exit: N] token when tier data is unavailable" \
    "absent" "$tier_marker"

  # AC-11 is two-sided: "omitted while the rest of the line
  # still renders".
  #
  # The assertion above only pins the omission half - it
  # would also pass on a totally empty render (e.g. the
  # whole pipeline crashing), which is a regression AC-11
  # forbids just as much as an [Exit: N] token.
  #
  # This sibling assertion pins the other half: an unrelated
  # widget (model, fed from the payload above and never
  # touching the unavailable Keychain path) must still
  # render.
  model_marker="absent"
  printf '%s' "$output" | grep -q '\[model:' && model_marker="present:$(marker_value "$output" model)"

  assert_eq \
    "StatusLineRender > failure > should still render the model segment while the tier segment is omitted" \
    "present:Sonnet 5" "$model_marker"
  rm -rf "$sandbox"
}

it_should_render_tier_model_effort_context_window_advisor_context_percent_cost_duration_and_both_windows
it_should_render_the_literal_none_for_the_advisor_field_when_no_advisormodel_is_configured
it_should_render_the_remaining_segments_when_the_cost_segment_has_no_data_yet
it_should_render_nothing_and_exit_zero_when_ccstatusline_or_ccburn_is_not_installed
it_should_omit_the_tier_segment_rather_than_surface_an_exit_n_token_when_tier_data_is_unavailable

# ============================================================
# describe("StatusLineRealRender")
# ============================================================

# Unlike StatusLineRender above, this test drives the REAL,
# installed `ccstatusline` npm binary against the committed
# config.
#
# StatusLineRender instead drives a FAKE ccstatusline that
# extracts one raw value per widget into "[marker:value]"
# markers.
#
# The fake binary models widget composition rather than
# performing it, so it cannot catch a bug IN composition.
#
# Such a bug would be a built-in widget rendering its own
# label (e.g. "Ctx: ") alongside this config's custom-text
# label, or a padding "merge" landing on the wrong widget.
#
# Only the real binary's actual stdout proves those are
# absent.
#
# ccburn is still faked (pass-through) per this repo's hard
# rule: `ccburn collect` reads and writes the maintainer's
# real usage-history file, so no test may invoke it for
# real.
#
# The synthetic payload below supplies rate_limits directly
# on stdin, which the real ccstatusline widgets read
# straight from that JSON with no network fetch.
#
# Confirmed by reading ccstatusline's own
# extractUsageDataFromRateLimits() and
# prefetchUsageDataIfNeeded().
#
# The network path only runs when a rate_limits field is
# still missing after this check.

# real_ccstatusline_dir - the directory holding the
# actually-installed ccstatusline binary (from install.sh's
# `npm install -g ccstatusline`), or empty when it is not
# on PATH.
#
# Resolved once at file load, not inside the test, so every
# use sees the same value.
real_ccstatusline_dir() {
  local bin
  bin="$(command -v ccstatusline 2>/dev/null)" || return 0
  dirname "$bin"
}
REAL_CCSTATUSLINE_DIR="$(real_ccstatusline_dir)"

it_should_render_each_builtin_widget_raw_with_no_duplicate_label_and_no_stray_padding() {
  if [ -z "$REAL_CCSTATUSLINE_DIR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - StatusLineRealRender > happy > should render each builtin widget raw with no duplicate label and no stray padding # SKIP ccstatusline is not installed (run install.sh)\n'
    return
  fi

  local sandbox bin_dir now resets_5h resets_7d payload raw_output output line2
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"
  printf '{"subscriptionType":"max"}' >"$sandbox/.claude/.credentials.json"
  printf '{"advisorModel":"opus"}' >"$sandbox/.claude/settings.json"
  write_fake_ccburn "$bin_dir"
  write_fake_security "$bin_dir" "20260730082118Z" \
    '{"claudeAiOauth":{"subscriptionType":"max"}}'

  # Seeded even though this account's spend row gets
  # dropped, so assertion 12 proves the filter drops a row
  # that HAD data to render.
  #
  # Without the fixture the row would render empty anyway
  # and the assertion would pass for the wrong reason.
  write_usage_cache_fixture "$sandbox" 20901 100000

  now=$(date +%s)

  # elapsed 12960s of an 18000s window -> expected 72%
  resets_5h=$((now + 5040))

  # elapsed 151200s of a 604800s window -> expected 25%
  resets_7d=$((now + 453600))
  payload=$(cat <<JSON
{
  "model": {"display_name": "Sonnet 5"},
  "effort": {"level": "high"},
  "context_window": {"context_window_size": 200000, "used_percentage": 47.86},
  "cost": {"total_cost_usd": 1.23, "total_duration_ms": 21600000},
  "rate_limits": {
    "five_hour": {"used_percentage": 40, "resets_at": $resets_5h},
    "seven_day": {"used_percentage": 55, "resets_at": $resets_7d}
  }
}
JSON
  )

  raw_output=$(
    printf '%s' "$payload" | HOME="$sandbox" \
      PATH="$bin_dir:$REAL_CCSTATUSLINE_DIR:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)"
  )
  # Strip ANSI color/style codes (colorLevel:3 in the
  # committed config), then normalize ccstatusline's own
  # padding character down to a plain space.
  #
  # That padding character was confirmed via a raw byte dump
  # to be U+00A0 NO-BREAK SPACE (UTF-8 0xC2 0xA0), not a
  # plain ASCII space.
  #
  # A real terminal renders both identically, but a
  # byte-literal " " pattern below would silently never
  # match the actual output without this normalization.
  output=$(
    printf '%s\n' "$raw_output" \
      | sed -E 's/\x1b\[[0-9;]*m//g' \
      | sed $'s/\xc2\xa0/ /g'
  )
  line2=$(printf '%s\n' "$output" | sed -n '2p')

  local doubled_labels stray_percent_space stray_duration_space six_h_present

  # Each of these is a built-in widget's own label,
  # rendered only when the widget lacks rawValue:true.
  #
  # None may appear: this config supplies its own
  # custom-text labels ("Ctx ", "⏱ ", "5h", "7d", ...)
  # instead.
  doubled_labels=$(printf '%s' "$output" | grep -cE \
    'Ctx: |Ctx Used: |Ctx Left: |Cost: |Session: |Weekly: |Reset: |Weekly Reset: ')
  # A digit followed by 1+ spaces then "%" is the
  # merge:"no-padding"-is-missing symptom on
  # expected5h/expected7d (e.g. the reported "29 %").
  stray_percent_space=$(printf '%s' "$output" | grep -cE '[0-9][[:space:]]+%')
  # A digit followed by 2+ spaces then "h" at end of line
  # is the merge:"no-padding" flag sitting on the wrong
  # widget (duration-unit, a no-op there, instead of
  # duration) - the reported "6  h".
  #
  # Anchored to end-of-line so this doesn't false-positive
  # on unrelated "<digit>  h..." text elsewhere on the line
  # (e.g. "Sonnet 5  high").
  stray_duration_space=$(printf '%s' "$output" | grep -cE '[0-9][[:space:]]{2,}h[[:space:]]*$')
  six_h_present=no
  printf '%s' "$output" | grep -qF '6h' && six_h_present=yes

  assert_eq \
    "StatusLineRealRender > happy > should render each builtin widget raw with no duplicate label and no stray padding" \
    "0 0 0 yes" "$doubled_labels $stray_percent_space $stray_duration_space $six_h_present"

  # ---- maintainer-reviewed formatting fixup (six exact
  # changes) ----

  # Extended in place, on the same captured $output, rather
  # than as separate it_ functions.
  #
  # This test is the only one that pays the cost of spinning
  # up the real ccstatusline binary.
  #
  # Every assertion below reads that one already-captured
  # render, so a second function would only duplicate the
  # expensive setup for free extra assertions.
  local line1 no_decimal_percent rounds_up_correctly max_tight ctx_shape \
    duration_label_shape no_redundant_dollar_label token_count_untouched \
    cost_untouched pacing_5h_shape pacing_7d_shape line1_closes_clean \
    line2_closes_clean no_redundant_advisor_label single_spaced edges_clean \
    line
  line1=$(printf '%s\n' "$output" | sed -n '1p')

  # 1. No "<digits>.<digits>%" survives anywhere: every
  # percentage widget's ccstatusline toFixed(1) output must
  # have gone through the awk rounding filter appended to
  # statusLine.command.
  no_decimal_percent=$(printf '%s' "$output" | grep -cE '[0-9]+\.[0-9]+%')
  assert_eq \
    "StatusLineRealRender > happy > no <digits>.<digits>% survives anywhere" \
    "0" "$no_decimal_percent"

  # 2. Rounding is real, not truncation:
  # context_window.used_percentage is fed as 47.86, which
  # ccstatusline's own toFixed(1) turns into "47.9".
  #
  # Only a real round-half-up filter prints "48%"; a
  # truncating one would print "47%".
  #
  # The token count sits between the Ctx label and the
  # percentage, matched by shape (see assertion 7) so the
  # fixture's exact value stays free to change.
  rounds_up_correctly=no
  printf '%s' "$output" \
    | grep -qE 'Ctx [0-9]+\.[0-9]+k[[:space:]]+48%' \
    && rounds_up_correctly=yes
  assert_eq \
    "StatusLineRealRender > happy > rounding is real (a .5+ fixture rounds up, not truncates)" \
    "yes" "$rounds_up_correctly"

  # 3. [Max] replaces "[ max ]": capitalized, no padding
  # inside the brackets.
  max_tight=no
  printf '%s' "$output" | grep -qF '[Max]' && max_tight=yes
  assert_eq \
    "StatusLineRealRender > happy > [Max] renders capitalized with no internal padding" \
    "yes" "$max_tight"

  # 4. Ctx replaces the Context label, tight single space
  # before the value it now leads: the token count.
  #
  # One literal space in the pattern, so the doubled
  # padding a missing merge:"no-padding" would produce
  # fails this.
  ctx_shape=no
  printf '%s' "$output" | grep -qE 'Ctx [0-9]+\.[0-9]+k' && ctx_shape=yes
  assert_eq \
    "StatusLineRealRender > happy > Ctx replaces Context with a tight single space" \
    "yes" "$ctx_shape"

  # 5. Duration gains a tight "⏱ " label ahead of it.
  duration_label_shape=no
  printf '%s' "$output" | grep -qF '⏱ 6h' && duration_label_shape=yes
  assert_eq \
    "StatusLineRealRender > happy > duration gains a tight ⏱ label" \
    "yes" "$duration_label_shape"

  # 6. The redundant "$" custom-text label is gone -
  # session-cost's own "$" prefix is the only one left, so
  # "$" is never followed by whitespace then another "$".
  no_redundant_dollar_label=yes
  printf '%s' "$output" | grep -qE '\$[[:space:]]+\$' && no_redundant_dollar_label=no
  assert_eq \
    "StatusLineRealRender > happy > the redundant \$ custom-text label is gone" \
    "yes" "$no_redundant_dollar_label"

  # 7. The token count (a "<digits>.<digits>k" shape, e.g.
  # "95.7k") and the 2-decimal cost survive the % filter
  # untouched.
  #
  # The filter must only ever match "<digits>.<digits>%",
  # never a bare decimal with no percent sign.
  #
  # Matched by shape rather than a literal number: the exact
  # token count is a function of this fixture's
  # context_window_size/used_percentage, not a value the
  # filter itself produces.
  token_count_untouched=no
  printf '%s' "$output" | grep -qE '[0-9]+\.[0-9]+k' && token_count_untouched=yes
  cost_untouched=no

  # literal grep -F pattern, not a shell expansion
  # shellcheck disable=SC2016
  printf '%s' "$output" | grep -qF '$1.23' && cost_untouched=yes
  assert_eq \
    "StatusLineRealRender > happy > the token-count decimal and the 2-decimal cost survive the % filter untouched" \
    "yes yes" "$token_count_untouched $cost_untouched"

  # 8. Each pacing segment renders "<usage>% <bar> in
  # <reset>".
  #
  # The bar fills one cell per 10% used and draws a cursor
  # at the window's elapsed percentage, so fill short of
  # the cursor reads as under pace and fill past it as
  # over pace.
  #
  # Pinned as exact bars rather than a loose shape: the
  # cursor position is the whole feature, and it comes
  # from ccstatusline's own window resolution - a second
  # implementation of what statusline-tier.sh computes.
  #
  # This fixture is 40% used at 72% elapsed on 5h, and 55%
  # used at 25% elapsed on 7d, so a drift between the two
  # implementations moves a cursor and fails here.
  pacing_5h_shape=no
  printf '%s' "$output" | grep -qF '5h 40% ▓▓▓▓░░░│░░ in ' && pacing_5h_shape=yes
  pacing_7d_shape=no
  printf '%s' "$output" | grep -qF '7d 55% ▓▓│▓▓▓░░░░ in ' && pacing_7d_shape=yes
  assert_eq \
    "StatusLineRealRender > happy > each pacing segment renders usage% then a bar whose cursor marks the expected pace" \
    "yes yes" "$pacing_5h_shape $pacing_7d_shape"

  # 9. Neither line is truncated at a realistic width: each
  # ends on its actual last widget instead of being cut
  # mid-token by ccstatusline's own flex/compact mode.
  #
  # Line 2's last widget is the weekly reset countdown, so
  # its clean close is a whole duration unit rather than a
  # number stripped of its unit.
  line1_closes_clean=no
  [[ "$line1" == *6h ]] && line1_closes_clean=yes
  line2_closes_clean=no
  [[ "$line2" =~ [0-9]+(d|hr|m)$ ]] && line2_closes_clean=yes
  assert_eq \
    "StatusLineRealRender > happy > neither line is truncated at a realistic width" \
    "yes yes" "$line1_closes_clean $line2_closes_clean"

  # 10. The redundant "Advisor" custom-text label is gone -
  # advisor sits inside the tier/model/effort run, which
  # reads without per-field labels.
  #
  # Same defect class assertion 6 guards for "$": a label
  # duplicating what its neighbour already conveys. Both
  # were caught by maintainer eyeball, not by the widget-
  # label loop above, which only knows built-in labels.
  no_redundant_advisor_label=yes
  printf '%s' "$output" | grep -qF 'Advisor' && no_redundant_advisor_label=no
  assert_eq \
    "StatusLineRealRender > happy > the redundant Advisor custom-text label is gone" \
    "yes" "$no_redundant_advisor_label"

  # 11. Widgets are separated by exactly one space, and
  # neither line is padded at its own edges.
  #
  # ccstatusline pads every widget on both sides by default,
  # which doubles every separator and leaves one pad hanging
  # off each end.
  #
  # defaultPaddingSide:"left" halves it; the
  # statusLine.command filter strips the edge pad it leaves.
  single_spaced=yes
  printf '%s' "$output" | grep -qE '[^[:space:]][[:space:]]{2,}[^[:space:]]' \
    && single_spaced=no
  edges_clean=yes
  for line in "$line1" "$line2"; do
    [[ "$line" == [[:space:]]* || "$line" == *[[:space:]] ]] && edges_clean=no
  done
  assert_eq \
    "StatusLineRealRender > happy > widgets are single-spaced and neither line is edge-padded" \
    "yes yes" "$single_spaced $edges_clean"

  # 12. The monthly-spend row is dropped, leaving the tier
  # row and the pacing row.
  #
  # A plan billed against 5h/7d windows has no
  # pay-as-you-go cap to spend against, so that row is dead
  # weight here - the mirror of the Enterprise case, where
  # the pacing row is the dead one.
  #
  # The fixture above gave the row real data, so a surviving
  # row would carry the cap and fail this.
  local spend_row_dropped line_count
  spend_row_dropped=yes

  # literal grep -F pattern, not a shell expansion
  # shellcheck disable=SC2016
  printf '%s' "$output" | grep -qF 'of $1000' && spend_row_dropped=no
  line_count=$(printf '%s\n' "$output" | wc -l | tr -d ' ')
  assert_eq \
    "StatusLineRealRender > happy > the monthly-spend row is dropped for a plan billed against 5h/7d windows" \
    "yes 2" "$spend_row_dropped $line_count"

  printf '# line1 (%d chars): %s\n' "${#line1}" "$line1" >&2
  printf '# line2 (%d chars): %s\n' "${#line2}" "$line2" >&2
  rm -rf "$sandbox"
}

it_should_render_each_builtin_widget_raw_with_no_duplicate_label_and_no_stray_padding

it_should_omit_the_pacing_row_for_an_enterprise_account() {
  if [ -z "$REAL_CCSTATUSLINE_DIR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - StatusLineRealRender > enterprise > should omit the 5h/7d pacing row for an Enterprise account # SKIP ccstatusline is not installed (run install.sh)\n'
    return
  fi

  local sandbox bin_dir payload raw_output output
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"
  printf '{"subscriptionType":"enterprise"}' >"$sandbox/.claude/.credentials.json"
  printf '{"advisorModel":"opus"}' >"$sandbox/.claude/settings.json"
  write_fake_ccburn "$bin_dir"
  write_fake_security "$bin_dir" "20260730082118Z" \
    '{"claudeAiOauth":{"subscriptionType":"enterprise"}}'

  # $209.01 of $1000 - the live account's own shape, kept
  # because both halves exercise a branch a round number
  # would skip.
  #
  # The spend is non-round, so a lost cent shows up, and the
  # cap divides evenly, so the whole-dollar path is the one
  # under test.
  write_usage_cache_fixture "$sandbox" 20901 100000

  # rate_limits is omitted deliberately: an Enterprise plan
  # has no 5h/7d budget, so Claude Code sends no such key.
  #
  # That absence is exactly what makes the row worth
  # dropping - every widget on it renders a zeroed bar
  # beside a reset timer that never resolves.
  payload=$(cat <<'JSON'
{
  "model": {"display_name": "Sonnet 5"},
  "effort": {"level": "high"},
  "context_window": {"context_window_size": 200000, "used_percentage": 47.86},
  "cost": {"total_cost_usd": 1.23, "total_duration_ms": 21600000}
}
JSON
  )

  raw_output=$(
    printf '%s' "$payload" | HOME="$sandbox" \
      PATH="$bin_dir:$REAL_CCSTATUSLINE_DIR:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)"
  )
  output=$(
    printf '%s\n' "$raw_output" \
      | sed -E 's/\x1b\[[0-9;]*m//g' \
      | sed $'s/\xc2\xa0/ /g'
  )

  local line_count pacing_tokens tier_rendered spend_rendered line2

  # 1. The pacing row is gone, leaving the tier row and the
  # spend row.
  #
  # Both halves are checked because either alone would pass
  # against a broken filter: a line count of 2 could also
  # come from dropping the wrong line, and an absent "5h"
  # could come from the row rendering empty but present.
  line_count=$(printf '%s\n' "$output" | wc -l | tr -d ' ')
  pacing_tokens=$(printf '%s' "$output" | grep -cE '5h|7d|Loading')
  assert_eq \
    "StatusLineRealRender > enterprise > should omit the 5h/7d pacing row for an Enterprise account" \
    "2 0" "$line_count $pacing_tokens"

  # 2. The first surviving line is the tier/model/cost row,
  # not a stray fragment of the row that was dropped.
  tier_rendered=no
  printf '%s' "$output" | grep -qF '[Enterprise]' && tier_rendered=yes
  assert_eq \
    "StatusLineRealRender > enterprise > the tier row survives when the pacing row is dropped" \
    "yes" "$tier_rendered"

  # 3. The spend row reads "<spent> of <monthly cap>".
  #
  # Pinned as the exact rendered string rather than a loose
  # shape, because the two halves come from different
  # sources and only their agreement is worth asserting.
  #
  # "$209.01" is ccstatusline's own extra-usage-used widget
  # formatting the cache's used_credits, while "$1000" is
  # this repo's spend-limit subcommand formatting the same
  # file's monthly_limit.
  #
  # A shape-only match would pass while one side silently
  # read a different field or dropped the cents.
  line2=$(printf '%s\n' "$output" | sed -n '2p')
  spend_rendered=no

  # literal dollar signs, not a shell expansion
  # shellcheck disable=SC2016
  [ "$line2" = '$209.01 of $1000' ] && spend_rendered=yes
  assert_eq \
    "StatusLineRealRender > enterprise > the spend row renders the month's extra usage against its cap" \
    "yes" "$spend_rendered"

  printf '# enterprise render:\n%s\n' "$output" >&2
  rm -rf "$sandbox"
}

it_should_omit_the_pacing_row_for_an_enterprise_account

it_should_show_5h_not_applicable_through_the_statusline_command_for_an_account_with_no_five_hour_limit() {
  if [ -z "$REAL_CCSTATUSLINE_DIR" ]; then
    pass_count=$((pass_count + 1))
    printf 'ok - StatusLineRealRender > ultra > should show 5h n/a through the statusline command for an account with no five-hour limit # SKIP ccstatusline is not installed (run install.sh)\n'
    return
  fi

  local sandbox bin_dir resets_7d payload line2
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir" "$sandbox/.claude/scripts" "$sandbox/.config/ccstatusline"
  ln -s "$SCRIPT_UNDER_TEST" "$sandbox/.claude/scripts/statusline-tier.sh"
  cp "$CCSTATUSLINE_CONFIG_SRC" "$sandbox/.config/ccstatusline/settings.json"
  printf '{"subscriptionType":"max"}' >"$sandbox/.claude/.credentials.json"
  printf '{"advisorModel":"opus"}' >"$sandbox/.claude/settings.json"
  write_fake_ccburn "$bin_dir"
  write_fake_security "$bin_dir" "20260730082118Z" \
    '{"claudeAiOauth":{"subscriptionType":"max"}}'

  # An Ultra account's payload: the weekly window only, with
  # no five_hour key at all, which ccstatusline renders as a
  # fake "5h 0%" with a block-timer countdown.
  resets_7d=$(($(date +%s) + 6 * 86400))
  payload=$(printf '{"model":{"display_name":"Opus 5.5"},"rate_limits":{"seven_day":{"used_percentage":34,"resets_at":%s}}}' "$resets_7d")

  line2=$(
    printf '%s' "$payload" | HOME="$sandbox" \
      PATH="$bin_dir:$REAL_CCSTATUSLINE_DIR:/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c "$(configured_statusline_command)" \
      | sed -n '2p' \
      | sed -E 's/\x1b\[[0-9;]*m//g' \
      | sed $'s/\xc2\xa0/ /g'
  )

  # Only the "5h n/a · 7d 34%" prefix is pinned: the bar and
  # the weekly timer after it move with the clock.
  local prefix_rendered=no
  case "$line2" in
    "5h n/a · 7d 34% "*) prefix_rendered=yes ;;
  esac
  assert_eq \
    "StatusLineRealRender > ultra > should show 5h n/a through the statusline command for an account with no five-hour limit" \
    "yes" "$prefix_rendered"
  printf '# ultra render line 2: %s\n' "$line2" >&2
  rm -rf "$sandbox"
}

it_should_show_5h_not_applicable_through_the_statusline_command_for_an_account_with_no_five_hour_limit

# A real-binary proof for AC-11/AC-12 (driving the actual
# installed npm ccstatusline, not the fake) was attempted
# here and dropped.
#
# It drove the tier segment's unavailable path (fake
# `security -w` simulating a hung Keychain prompt) through
# the real `execSync()` pipeline and hung indefinitely.
#
# The fake's `sleep 999999` grandchild kept node's stdout
# pipe held open after being SIGTERM'd, so the downstream
# `perl` stage never saw EOF.
#
# A bounding timeout can't rescue this test either - its
# assertion is "no [Exit: N] token present".
#
# A timeout-killed, empty pipeline also satisfies that
# assertion, so it would go green whether or not the
# production fix is correct.
#
# Filed as a Scout (run_with_timeout leaves an orphaned
# grandchild that outlives its SIGTERM) rather than fixed
# here - out of scope for F3, and unproven against the real
# `security` binary, only against this test's fake.
#
# The StatusLineRender-level test above (via the corrected
# fake) and the CLI-boundary test below already prove both
# AC-11/AC-12 halves without touching the real npm binary.

# ============================================================
# describe("StatusLineTierSegment")
# ============================================================

it_should_read_subscriptiontype_from_the_credentials_file_when_one_exists() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"
  printf '{"subscriptionType":"enterprise"}' >"$sandbox/credentials.json"

  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      PATH="/usr/bin:/bin:/opt/homebrew/bin" \
      bash -c 'source "$0"; read_subscription_tier' "$SCRIPT_UNDER_TEST"
  )

  assert_eq \
    "StatusLineTierSegment > happy > should read subscriptionType from the credentials file when one exists" \
    "enterprise" "$actual"
  rm -rf "$sandbox"
}

it_should_read_subscriptiontype_from_the_login_keychain_when_no_credentials_file_exists() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"
  write_fake_security "$sandbox" "20260730082118Z" '{"claudeAiOauth":{"subscriptionType":"max"}}'

  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; read_subscription_tier' "$SCRIPT_UNDER_TEST"
  )

  assert_eq \
    "StatusLineTierSegment > happy > should read subscriptionType from the login Keychain when no credentials file exists" \
    "max" "$actual"
  rm -rf "$sandbox"
}

it_should_invalidate_the_cached_tier_against_the_keychain_mdat_attribute_on_macos() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"

  # No credentials file at all: this forces the Keychain/mdat
  # code path.
  #
  # Branching on the file's existence (not `uname`) means
  # absence alone forces this path on any host - a `uname`
  # guard would need the host OS faked too.
  write_fake_security "$sandbox" "20260730082118Z" '{"claudeAiOauth":{"subscriptionType":"max"}}'
  printf '100 stale-tier\n' >"$sandbox/tier-cache"

  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; resolve_tier' "$SCRIPT_UNDER_TEST"
  )

  assert_eq \
    "StatusLineTierSegment > corner > should invalidate the cached tier against the Keychain mdat attribute on macOS" \
    "max" "$actual"
  rm -rf "$sandbox"
}

it_should_invalidate_the_cached_tier_against_the_credentials_file_mtime_on_linux() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"

  # This exercises the credentials-file/mtime branch via a
  # faked file, not a live Linux run (this dev host is macOS) -
  # the branch is existence-based, not `uname`-based, so
  # faking file presence is enough to force it on any host.
  printf '{"claudeAiOauth":{"subscriptionType":"pro"}}' >"$sandbox/credentials.json"
  printf '100 stale-tier\n' >"$sandbox/tier-cache"
  touch -t "203001010000" "$sandbox/tier-cache" >/dev/null 2>&1
  touch "$sandbox/credentials.json"

  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      PATH="/usr/bin:/bin" \
      bash -c 'source "$0"; resolve_tier' "$SCRIPT_UNDER_TEST"
  )

  assert_eq \
    "StatusLineTierSegment > corner > should invalidate the cached tier against the credentials file mtime on Linux" \
    "pro" "$actual"
  rm -rf "$sandbox"
}

it_should_treat_a_missing_cache_as_infinitely_stale_and_perform_a_fresh_read() {
  local sandbox actual cache_contents
  sandbox="$(fresh_sandbox)"
  printf '{"subscriptionType":"team"}' >"$sandbox/credentials.json"

  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/nonexistent-cache" \
      PATH="/usr/bin:/bin" \
      bash -c 'source "$0"; resolve_tier' "$SCRIPT_UNDER_TEST"
  )
  cache_contents=$(awk '{print $2}' "$sandbox/nonexistent-cache" 2>/dev/null)

  assert_eq \
    "StatusLineTierSegment > corner > should treat a missing ~/.claude/.statusline-tier-cache as infinitely stale and perform a fresh read" \
    "team team" "$actual $cache_contents"
  rm -rf "$sandbox"
}

it_should_re_read_subscriptiontype_when_the_invalidation_timestamp_is_newer_than_the_cache() {
  local sandbox first second
  sandbox="$(fresh_sandbox)"
  printf '{"subscriptionType":"old-tier"}' >"$sandbox/credentials.json"
  touch -t "202001010000" "$sandbox/credentials.json"

  # Cache epoch equal to the credentials file's own mtime:
  # NOT older, so a correct implementation must serve the
  # cache unchanged rather than re-read.
  #
  # The cache holds a tier the credentials file does not, so
  # the first call's output shows which source answered: only
  # a cache hit returns cached-tier. That proves the
  # comparison is conditional, not an unconditional re-read.
  printf '%s cached-tier\n' "$(stat -c %Y "$sandbox/credentials.json" 2>/dev/null || stat -f %m "$sandbox/credentials.json")" \
    >"$sandbox/tier-cache"

  first=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      PATH="/usr/bin:/bin" \
      bash -c 'source "$0"; resolve_tier' "$SCRIPT_UNDER_TEST"
  )

  # Now advance the credentials file's mtime strictly past
  # the cached epoch, and change its content: a correct
  # implementation must re-read.
  printf '{"subscriptionType":"new-tier"}' >"$sandbox/credentials.json"
  touch -t "202001010001" "$sandbox/credentials.json"

  second=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      PATH="/usr/bin:/bin" \
      bash -c 'source "$0"; resolve_tier' "$SCRIPT_UNDER_TEST"
  )

  assert_eq \
    "StatusLineTierSegment > corner > should re-read subscriptionType when the invalidation timestamp is newer than the cache" \
    "cached-tier new-tier" "$first $second"
  rm -rf "$sandbox"
}

it_should_serve_the_cached_tier_without_re_reading_the_credential_store_when_the_cache_is_not_stale() {
  local sandbox secret_read_sentinel actual
  sandbox="$(fresh_sandbox)"
  secret_read_sentinel="$sandbox/secret-read-sentinel"

  # No credentials file: forces the Keychain branch, same
  # fixture shape as the macOS-invalidation test above.
  #
  # The sentinel is touched on the -w secret read only, not
  # on the plain mdat attribute read that
  # credential_store_timestamp() performs on every call,
  # cache hit or not.
  #
  # So its absence proves the cache-hit branch never
  # reached read_subscription_tier_from_keychain.
  write_fake_security "$sandbox" "20260730082118Z" \
    '{"claudeAiOauth":{"subscriptionType":"max"}}' "" "0" "$secret_read_sentinel"

  # Cache epoch set far in the future: guaranteed not older
  # than the Keychain mdat above (2026-07-30).
  #
  # So resolve_tier's "$store_ts" -le "$cached_epoch"
  # comparison must take the cache-hit branch regardless of
  # exact mdat-to-epoch parsing.
  printf '9999999999 cached-tier\n' >"$sandbox/tier-cache"

  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; resolve_tier' "$SCRIPT_UNDER_TEST"
  )

  if [ -f "$secret_read_sentinel" ]; then
    actual="CACHE-BYPASSED:$actual"
  fi

  assert_eq \
    "StatusLineTierSegment > corner > should serve the cached tier without re-reading the credential store when the cache is not stale" \
    "cached-tier" "$actual"
  rm -rf "$sandbox"
}

it_should_omit_the_tier_segment_rather_than_block_on_a_password_prompt() {
  local sandbox start end elapsed actual status
  sandbox="$(fresh_sandbox)"
  write_fake_security "$sandbox" "20260730082118Z" "hang"

  start=$(date +%s)
  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      STATUSLINE_KEYCHAIN_TIMEOUT_SECS=1 \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; read_subscription_tier_from_keychain; echo "status=$?"' "$SCRIPT_UNDER_TEST"
  )
  end=$(date +%s)
  elapsed=$((end - start))
  status=$(printf '%s\n' "$actual" | grep -o 'status=[0-9]*')

  if [ "$elapsed" -le 3 ] && [ "$status" != "status=0" ]; then
    actual="bounded-and-failed"
  else
    actual="elapsed=${elapsed}s $status"
  fi

  assert_eq \
    "StatusLineTierSegment > failure > should omit the tier segment rather than block when the Keychain read would prompt for a password" \
    "bounded-and-failed" "$actual"
  rm -rf "$sandbox"
}

# The direct CLI-boundary proof for AC-11/AC-12
# (auto-review#F3).
#
# The test above only checks that the internal
# read_subscription_tier_from_keychain helper is bounded
# and fails - that helper returning non-zero to its own
# caller is fine and was never the bug.
#
# What ccstatusline actually observes is this script's own
# process exit status when invoked as
# `statusline-tier.sh tier`, which is what this test
# executes (not sources).
#
# So a `return 1` anywhere inside main's "tier" case would
# fail it exactly as it would fail against the real widget.
it_should_exit_zero_with_no_output_when_the_tier_is_unavailable() {
  local sandbox output status
  sandbox="$(fresh_sandbox)"
  write_fake_security "$sandbox" "20260730082118Z" "hang"

  output=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/nonexistent-cache" \
      STATUSLINE_KEYCHAIN_TIMEOUT_SECS=1 \
      PATH="$sandbox:/usr/bin:/bin" \
      "$SCRIPT_UNDER_TEST" tier
  )
  status=$?

  assert_eq \
    "StatusLineTierSegment > failure > should exit zero with no output when the tier segment's data is unavailable (AC-11/AC-12 omission contract)" \
    " 0" "$output $status"
  rm -rf "$sandbox"
}

it_should_never_write_the_raw_credential_value_anywhere() {
  local sandbox marker sentinel watch_pid captured
  local observed_during_run leaked_in_output leaked_in_tmp
  sandbox="$(fresh_sandbox)"
  marker="RAW-SECRET-MARKER-do-not-leak-9f31"

  # A post-hoc scan of TMPDIR after the read returns
  # only proves "absent after cleanup" - the exact
  # shape of the historical F7 bug: it wrote the secret
  # to a mktemp file and cleaned up on the return path.
  #
  # That cleanup runs fine on an uninterrupted read, so
  # a scan taken only after the read completes would
  # have stayed green through F7 too.
  #
  # This test instead watches the scoped TMPDIR
  # while the read is in flight:
  # write_fake_mktemp_scoped_to_tmpdir forces any
  # reintroduced bare `mktemp` into a known directory.
  #
  # The fake `security`'s delay_after_secret_secs
  # keeps its stdout pipe open for 0.3s after handing
  # over the secret, so the read can't return until
  # that pipe closes.
  #
  # That gives a concurrent poller many chances to
  # observe a transient file before cleanup removes it.
  write_fake_security "$sandbox" "20260730082118Z" \
    "{\"claudeAiOauth\":{\"subscriptionType\":\"max\",\"raw\":\"$marker\"}}" "" "0.3"
  write_fake_mktemp_scoped_to_tmpdir "$sandbox"

  mkdir -p "$sandbox/scoped-tmp"
  sentinel="$sandbox/observed-marker-on-disk"
  rm -f "$sandbox/read-done" "$sentinel"

  (
    while [ ! -f "$sandbox/read-done" ]; do
      grep -rl "$marker" "$sandbox/scoped-tmp" >/dev/null 2>&1 && touch "$sentinel"
      sleep 0.01
    done
  ) &
  watch_pid=$!

  captured=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      TMPDIR="$sandbox/scoped-tmp" \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; read_subscription_tier_from_keychain' "$SCRIPT_UNDER_TEST" 2>&1
  )
  touch "$sandbox/read-done"
  wait "$watch_pid" 2>/dev/null

  observed_during_run="no"
  [ -f "$sentinel" ] && observed_during_run="yes"

  leaked_in_output="no"
  printf '%s' "$captured" | grep -q "$marker" && leaked_in_output="yes"

  leaked_in_tmp="no"
  grep -rl "$marker" "$sandbox/scoped-tmp" >/dev/null 2>&1 && leaked_in_tmp="yes"

  assert_eq \
    "StatusLineTierSegment > failure > should never write the raw credential value to disk, even transiently, at any point during the read" \
    "max no no no" "$captured $observed_during_run $leaked_in_output $leaked_in_tmp"
  rm -rf "$sandbox"
}

# The test above only proves the happy/failure paths never
# write the secret to disk; it says nothing about a read
# that gets interrupted partway through.
#
# auto-review flagged that the prior implementation wrote
# the secret to a mktemp file and relied on explicit
# `rm -f` cleanup on each return path.
#
# That cleanup never runs if the process itself is killed
# first (the realistic trigger: ccstatusline's own execSync
# sends SIGTERM on its own timeout).
#
# This test reproduces exactly that: the fake `security`
# sends SIGTERM to its own parent right after handing over
# the secret, then the test checks whether anything under
# the scoped TMPDIR ever held the marker.
it_should_never_leave_the_raw_credential_on_disk_when_the_reading_process_is_killed_mid_read() {
  local sandbox marker leaked_in_tmp
  sandbox="$(fresh_sandbox)"
  marker="RAW-SECRET-MARKER-do-not-leak-interrupted-4f2c"
  write_fake_security "$sandbox" "20260730082118Z" \
    "{\"claudeAiOauth\":{\"subscriptionType\":\"max\",\"raw\":\"$marker\"}}" \
    "kill-parent"
  write_fake_mktemp_scoped_to_tmpdir "$sandbox"

  mkdir -p "$sandbox/scoped-tmp"

  # Backgrounded + waited inside its own subshell, rather
  # than run directly.
  #
  # A directly-run foreground command that dies by signal
  # makes bash print an unsuppressable "Terminated: 15"
  # job-control notice to the CALLING shell's own stderr,
  # which no redirect on the command itself can catch.
  #
  # Wrapping in `( cmd & wait $! ) 2>/dev/null` makes the
  # subshell (not this test function's shell) the one that
  # waits, so its own redirect catches the notice instead.
  (
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      TMPDIR="$sandbox/scoped-tmp" \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; read_subscription_tier_from_keychain' \
      "$SCRIPT_UNDER_TEST" &
    wait $!
  ) >/dev/null 2>&1

  leaked_in_tmp="no"
  grep -rl "$marker" "$sandbox/scoped-tmp" >/dev/null 2>&1 && leaked_in_tmp="yes"

  assert_eq \
    "StatusLineTierSegment > failure > should never leave the raw credential on disk when the reading process is killed mid-read (e.g. ccstatusline's own execSync timeout)" \
    "no" "$leaked_in_tmp"
  rm -rf "$sandbox"
}

# Discovered while verifying the fix above
# (auto-review#F7): piping `security ... -w` straight into
# `jq` (instead of writing it to a temp file first) exposed
# a latent bug in run_with_timeout's watchdog subshell.
#
# That subshell inherited this function's stdout
# unredirected.
#
# On the success path, `kill "$watchdog_pid"` kills the
# subshell but not its own `sleep "$timeout_secs"`
# grandchild, which is left orphaned still holding the
# pipe's write end open.
#
# So `jq` never saw EOF until the orphaned sleep elapsed,
# and a routine successful Keychain read (rendered on every
# prompt) silently took the full configured timeout instead
# of returning immediately.
#
# This test proves a successful read stays fast regardless
# of how large the configured timeout is.
#
# It is the same bounded-elapsed-time pattern already used
# above for the password-prompt-hang test, just asserting
# the opposite direction (fast-on-success rather than
# bounded-on-hang).
it_should_return_well_under_the_timeout_on_a_successful_keychain_read() {
  local sandbox start end elapsed actual
  sandbox="$(fresh_sandbox)"
  write_fake_security "$sandbox" "20260730082118Z" '{"claudeAiOauth":{"subscriptionType":"max"}}'

  start=$(date +%s)
  actual=$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/nonexistent-credentials.json" \
      STATUSLINE_KEYCHAIN_TIMEOUT_SECS=5 \
      PATH="$sandbox:/usr/bin:/bin" \
      bash -c 'source "$0"; read_subscription_tier_from_keychain' "$SCRIPT_UNDER_TEST"
  )
  end=$(date +%s)
  elapsed=$((end - start))

  if [ "$elapsed" -le 2 ] && [ "$actual" = "max" ]; then
    actual="fast-and-correct"
  else
    actual="elapsed=${elapsed}s value=$actual"
  fi

  assert_eq \
    "StatusLineTierSegment > happy > should return well under the configured timeout on a successful Keychain read" \
    "fast-and-correct" "$actual"
  rm -rf "$sandbox"
}

it_should_read_subscriptiontype_from_the_credentials_file_when_one_exists
it_should_read_subscriptiontype_from_the_login_keychain_when_no_credentials_file_exists
it_should_invalidate_the_cached_tier_against_the_keychain_mdat_attribute_on_macos
it_should_invalidate_the_cached_tier_against_the_credentials_file_mtime_on_linux
it_should_treat_a_missing_cache_as_infinitely_stale_and_perform_a_fresh_read
it_should_re_read_subscriptiontype_when_the_invalidation_timestamp_is_newer_than_the_cache
it_should_serve_the_cached_tier_without_re_reading_the_credential_store_when_the_cache_is_not_stale
it_should_omit_the_tier_segment_rather_than_block_on_a_password_prompt
it_should_exit_zero_with_no_output_when_the_tier_is_unavailable
it_should_never_write_the_raw_credential_value_anywhere
it_should_never_leave_the_raw_credential_on_disk_when_the_reading_process_is_killed_mid_read
it_should_return_well_under_the_timeout_on_a_successful_keychain_read

# ============================================================
# describe("StatMtimeEpoch")
# ============================================================

# stat_mtime_epoch tries GNU's `stat -c %Y` before BSD's
# `stat -f %m`.
#
# On GNU coreutils, `-f` is not a format flag - it means the
# boolean `--file-system` flag.
#
# GNU therefore reads `%m` as a second file operand: it
# prints the filesystem dump for the real file, complains
# about `%m` on stderr, and exits 1.
#
# So trying `stat -f %m path` first would still run the `||`
# fallback to `stat -c %Y`, but the capture would be the
# dump followed by the epoch: multi-line garbage.
#
# BSD rejects `-c`, so GNU-first falls through to `-f %m`
# there.
#
# write_fake_gnu_stat reproduces that divergence on this
# BSD/macOS dev host via a fake `stat` shim.

cat >"$SHARED_FAKE_BIN_DIR/stat" <<'SHARED_FAKE_STAT'
#!/usr/bin/env bash
if [ "$1" = "-f" ]; then
  cat <<'DUMP'
  File: "%m"
    ID: 0        Namelen: 255     Type: fakefs
Block size: 4096       Fundamental block size: 4096
Blocks: Total: 100     Free: 50      Available: 50
Inodes: Total: 100     Free: 50
DUMP
  printf "stat: cannot read file system information for '%%m': No such file or directory\n" >&2
  exit 1
elif [ "$1" = "-c" ] && [ "$2" = "%Y" ]; then
  printf '1700000000\n'
  exit 0
fi
exit 1
SHARED_FAKE_STAT
chmod +x "$SHARED_FAKE_BIN_DIR/stat"
"$SHARED_FAKE_BIN_DIR/stat" -c %Y warm-up >/dev/null 2>&1 </dev/null

# write_fake_gnu_stat - installs a fake `stat` binary at
# "$bin_dir/stat" that mirrors GNU coreutils' own argument
# parsing.
#
# `-f` is the boolean --file-system flag (a multi-line dump
# on stdout, an error on stderr, exit 1) while `-c %Y` is
# the real mtime-epoch format read.
write_fake_gnu_stat() {
  local bin_dir="$1"
  ln -sf "$SHARED_FAKE_BIN_DIR/stat" "$bin_dir/stat"
}

it_should_return_a_single_line_integer_epoch_when_the_hosts_stat_treats_dash_f_as_a_gnu_boolean_flag() {
  local sandbox bin_dir target_file actual
  sandbox="$(fresh_sandbox)"
  bin_dir="$sandbox/bin"
  mkdir -p "$bin_dir"
  write_fake_gnu_stat "$bin_dir"
  target_file="$sandbox/some-file"
  printf 'irrelevant' >"$target_file"

  actual=$(
    PATH="$bin_dir:/usr/bin:/bin" \
      bash -c 'source "$0"; stat_mtime_epoch "$1"' "$SCRIPT_UNDER_TEST" "$target_file"
  )

  assert_eq \
    "StatMtimeEpoch > corner > should return a single-line integer epoch when the host's stat treats -f as a GNU boolean flag" \
    "1700000000" "$actual"
  rm -rf "$sandbox"
}

it_should_return_a_single_line_integer_epoch_from_the_real_stat() {
  local sandbox target_file expected actual
  sandbox="$(fresh_sandbox)"
  target_file="$sandbox/some-file"
  printf 'irrelevant' >"$target_file"
  expected=$(stat -c %Y "$target_file" 2>/dev/null || stat -f %m "$target_file" 2>/dev/null)

  actual=$(
    PATH="/usr/bin:/bin" \
      bash -c 'source "$0"; stat_mtime_epoch "$1"' "$SCRIPT_UNDER_TEST" "$target_file"
  )

  assert_eq \
    "StatMtimeEpoch > happy > should return a single-line integer epoch from the real stat" \
    "$expected" "$actual"
  rm -rf "$sandbox"
}

it_should_return_a_single_line_integer_epoch_when_the_hosts_stat_treats_dash_f_as_a_gnu_boolean_flag
it_should_return_a_single_line_integer_epoch_from_the_real_stat

# ============================================================
# describe("StatusLinePacingSegment")
# ============================================================

it_should_compute_expected_percent_as_elapsed_divided_by_window_length() {
  local actual
  actual=$(bash -c 'source "$0"; compute_expected_percent 12960 18000' "$SCRIPT_UNDER_TEST")
  assert_eq \
    "StatusLinePacingSegment > should compute expected percent as elapsed window time divided by total window length" \
    "72" "$actual"
}

it_should_report_expected_percent_as_zero_at_a_rolling_window_reset() {
  local actual
  actual=$(bash -c 'source "$0"; compute_expected_percent 0 18000' "$SCRIPT_UNDER_TEST")
  assert_eq \
    "StatusLinePacingSegment > should report expected percent as zero at the instant a rolling window resets" \
    "0" "$actual"
}

it_should_report_session_duration_in_whole_hours_from_the_session_start_time() {
  local start now actual
  now=1785400000
  start=$((now - 2 * 3600 - 1500))
  actual=$(bash -c 'source "$0"; compute_session_duration_hours "$1" "$2"' "$SCRIPT_UNDER_TEST" "$start" "$now")
  assert_eq \
    "StatusLinePacingSegment > should report session duration in whole hours from the session start time" \
    "2" "$actual"
}

it_should_compute_expected_percent_as_elapsed_divided_by_window_length
it_should_report_expected_percent_as_zero_at_a_rolling_window_reset
it_should_report_session_duration_in_whole_hours_from_the_session_start_time

# ============================================================
# describe("StatusLineFiveHourLimit")
# ============================================================

# An Ultra account has no 5-hour limit, so Claude Code's
# statusline JSON carries rate_limits.seven_day and no
# five_hour key; a Max account carries both.

# five_hour_absent_status - five_hour_limit_absent's exit
# status for <payload>, printed as "status=<N>".
#
# The status is printed rather than folded into true/false,
# so a missing function (127) can never read as "false".
five_hour_absent_status() {
  local payload="$1"
  STATUSLINE_PAYLOAD="$payload" \
    bash -c 'source "$0"; five_hour_limit_absent; echo "status=$?"' "$SCRIPT_UNDER_TEST"
}

it_should_report_no_five_hour_limit_when_the_payload_carries_only_the_weekly_window() {
  local actual
  actual="$(five_hour_absent_status \
    '{"rate_limits":{"seven_day":{"used_percentage":34,"resets_at":1796277600}}}')"
  assert_eq \
    "StatusLineFiveHourLimit > happy > should report no five-hour limit when the payload carries only the weekly window" \
    "status=0" "$actual"
}

it_should_report_a_five_hour_limit_when_the_payload_carries_both_windows() {
  local actual
  actual="$(five_hour_absent_status \
    '{"rate_limits":{"five_hour":{"used_percentage":42,"resets_at":1796220000},"seven_day":{"used_percentage":34,"resets_at":1796277600}}}')"
  assert_eq \
    "StatusLineFiveHourLimit > happy > should report a five-hour limit when the payload carries both windows" \
    "status=1" "$actual"
}

it_should_not_report_the_limit_absent_when_the_payload_carries_no_rate_limits() {
  local actual
  actual="$(five_hour_absent_status \
    '{"model":{"display_name":"Opus 5.5"},"cost":{"total_cost_usd":1.23}}')"
  assert_eq \
    "StatusLineFiveHourLimit > corner > should not report the limit absent when the payload carries no rate limits (Enterprise, or before the first API response)" \
    "status=1" "$actual"
}

it_should_not_report_the_limit_absent_when_the_payload_is_empty() {
  local actual
  actual="$(five_hour_absent_status '')"
  assert_eq \
    "StatusLineFiveHourLimit > failure > should not report the limit absent when the payload is empty" \
    "status=1" "$actual"
}

it_should_not_report_the_limit_absent_when_the_payload_is_not_valid_json() {
  local actual
  actual="$(five_hour_absent_status '{"rate_limits":{"seven_day":')"
  assert_eq \
    "StatusLineFiveHourLimit > failure > should not report the limit absent when the payload is cut off mid-JSON" \
    "status=1" "$actual"
}

it_should_report_no_five_hour_limit_when_the_payload_carries_only_the_weekly_window
it_should_report_a_five_hour_limit_when_the_payload_carries_both_windows
it_should_not_report_the_limit_absent_when_the_payload_carries_no_rate_limits
it_should_not_report_the_limit_absent_when_the_payload_is_empty
it_should_not_report_the_limit_absent_when_the_payload_is_not_valid_json

# ============================================================
# describe("StatusLineSpendLimit")
# ============================================================

# read_monthly_spend_limit reads the pay-as-you-go cap out of
# ccstatusline's own usage cache and renders it as dollars.
#
# The cache stores it in cents, so every case below is
# expressed in the API's own units.
#
# STATUSLINE_USAGE_CACHE overrides the cache path so each
# test drives a fixture instead of the maintainer's live
# account data.

# write_spend_limit_fixture - writes a usage cache carrying
# just the two fields read_monthly_spend_limit consults.
write_spend_limit_fixture() {
  local path="$1" enabled="$2" limit_cents="$3"
  cat >"$path" <<EOF
{"extraUsageEnabled":$enabled,"extraUsageLimit":$limit_cents}
EOF
}

it_should_render_a_whole_dollar_cap_without_cents() {
  local sandbox cache actual
  sandbox="$(fresh_sandbox)"
  cache="$sandbox/usage.json"
  write_spend_limit_fixture "$cache" true 100000

  actual=$(
    STATUSLINE_USAGE_CACHE="$cache" \
      bash -c 'source "$0"; read_monthly_spend_limit' "$SCRIPT_UNDER_TEST"
  )

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSpendLimit > happy > should render a whole-dollar cap with no trailing cents" \
    '$1000' "$actual"
  rm -rf "$sandbox"
}

it_should_render_a_cap_that_does_not_divide_evenly_with_both_cents() {
  local sandbox cache actual
  sandbox="$(fresh_sandbox)"
  cache="$sandbox/usage.json"
  write_spend_limit_fixture "$cache" true 123456

  actual=$(
    STATUSLINE_USAGE_CACHE="$cache" \
      bash -c 'source "$0"; read_monthly_spend_limit' "$SCRIPT_UNDER_TEST"
  )

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSpendLimit > corner > should keep both cents on a cap that does not divide evenly into dollars" \
    '$1234.56' "$actual"
  rm -rf "$sandbox"
}

it_should_render_nothing_when_the_account_has_extra_usage_disabled() {
  local sandbox cache actual status
  sandbox="$(fresh_sandbox)"
  cache="$sandbox/usage.json"

  # A disabled account still carries a limit value, so
  # omitting the segment has to key off the enabled flag
  # rather than off a missing cap.
  write_spend_limit_fixture "$cache" false 100000

  actual=$(
    STATUSLINE_USAGE_CACHE="$cache" \
      bash -c 'source "$0"; read_monthly_spend_limit' "$SCRIPT_UNDER_TEST"
  )
  status=$?

  assert_eq \
    "StatusLineSpendLimit > corner > should render nothing and exit zero when the account has extra usage disabled" \
    " 0" "$actual $status"
  rm -rf "$sandbox"
}

it_should_render_nothing_when_the_usage_cache_has_not_been_written_yet() {
  local sandbox actual status
  sandbox="$(fresh_sandbox)"

  # ccstatusline writes this file only once it has fetched
  # usage, so a first render on a cold cache must omit the
  # segment instead of surfacing an "[Exit: N]" token.
  actual=$(
    STATUSLINE_USAGE_CACHE="$sandbox/never-written.json" \
      bash -c 'source "$0"; read_monthly_spend_limit' "$SCRIPT_UNDER_TEST"
  )
  status=$?

  assert_eq \
    "StatusLineSpendLimit > failure > should render nothing and exit zero when the usage cache has not been written yet" \
    " 0" "$actual $status"
  rm -rf "$sandbox"
}

it_should_render_a_whole_dollar_cap_without_cents
it_should_render_a_cap_that_does_not_divide_evenly_with_both_cents
it_should_render_nothing_when_the_account_has_extra_usage_disabled
it_should_render_nothing_when_the_usage_cache_has_not_been_written_yet

# ============================================================
# describe("StatusLineSubagentCost")
# ============================================================

# render_subagent_cost reports what this session's sub-agents
# have spent, as an addendum to the main-session figure
# ccstatusline's own Session Cost widget renders.
#
# Each test drives a whole fake project directory, so the
# maintainer's live transcripts are never read.

# FIXTURE_CATALOG_RELATIVE / MODEL_RATES_CACHE_RELATIVE - the
# per-sandbox paths every render_*_for helper points
# STATUSLINE_CLAUDE_BINARY / STATUSLINE_MODEL_RATES_CACHE at.
#
# So no test here ever reads the real installed Claude Code
# or writes the real ~/.cache/statusline-tier.
FIXTURE_CATALOG_RELATIVE="claude-fixture-binary"
MODEL_RATES_CACHE_RELATIVE="model-rates-cache.json"

# SANDBOX_SCAN_TIMEOUT_SECS - the transcript-scan and
# rate-extraction timeouts every render_*_for helper pins.
#
# The script's 3s default is sized for a live render, and a
# full-suite run on a loaded machine outlives it, turning a
# priced row into "+ ?" with no code change.
SANDBOX_SCAN_TIMEOUT_SECS=60

# write_fixture_catalog - a synthetic catalog file, in the
# same marker-plus-minified-JS shape extract-claude-model-
# rates.py parses out of a real Claude Code binary.
#
# Rates mirror the real installed catalog's current values
# for the three models these tests actually run transcripts
# on.
#
# claude-opus-9 is invented, priced through an inline object
# rather than a named tier, standing in for a model that ships
# in a newer catalog with no edit to this script.
write_fixture_catalog() {
  local path="$1"
  {
    printf '//! synthetic catalog fixture\n'
    printf 'schema_version:1,pricing_tiers:'
    printf '{tier_sonnet:{input:2,output:10,cache_write_5m:2.5,cache_write_1h:4,cache_read:0.2},'
    printf 'tier_haiku:{input:1,output:5,cache_write_5m:1.25,cache_write_1h:2,cache_read:0.1},'
    printf 'tier_opus55:{input:4,output:20,cache_write_5m:5,cache_write_1h:8,cache_read:0.2}},'
    printf 'models:['
    printf '{id:"claude-sonnet-5",pricing:"tier_sonnet"},'
    printf '{id:"claude-haiku-4-5",pricing:"tier_haiku"},'
    printf '{id:"claude-opus-5-5",pricing:"tier_opus55"},'
    printf '{id:"claude-opus-9",pricing:{input:6,output:30,cache_write_5m:7.5,cache_write_1h:12,cache_read:0.6}}'
    printf ']\n'
  } >"$path"
}

# write_session_fixture - lays out one session's transcript
# path, the sub-agent directory that belongs to it, and this
# sandbox's own fixture catalog, then prints the main
# transcript path for the caller to feed in.
write_session_fixture() {
  local sandbox="$1"
  mkdir -p "$sandbox/projects/a-project/a-session/subagents"
  : >"$sandbox/projects/a-project/a-session.jsonl"
  write_fixture_catalog "$sandbox/$FIXTURE_CATALOG_RELATIVE"
  printf '%s\n' "$sandbox/projects/a-project/a-session.jsonl"
}

# model_rates_cache_key_for - the exact cache key
# read_model_rates computes for a given binary path, read
# back through the script's own helpers rather than
# reimplemented here.
#
# That way a seeded cache test never drifts from what the
# script actually checks.
model_rates_cache_key_for() {
  local binary_path="$1"
  STATUSLINE_CLAUDE_BINARY="$binary_path" \
    bash -c 'source "$0"; bp="$(claude_binary_path)" && printf "%s@%s" "$bp" "$(stat_mtime_epoch "$bp")"' \
    "$SCRIPT_UNDER_TEST"
}

# statusline_json - the fields the two cost subcommands read
# out of the payload Claude Code pipes into the status line.
#
# The reported cost stays in the payload because
# render_session_cost falls back to it whenever the
# transcript cannot be priced.
statusline_json() {
  local main_cost="$1" transcript_path="$2"
  jq -nc --argjson c "$main_cost" --arg t "$transcript_path" \
    '{cost: {total_cost_usd: $c}, transcript_path: $t}'
}

# write_subagent_transcript - one sub-agent's transcript,
# repeating the same reply shape under distinct message ids.
#
# Repeating a realistic reply is what lets a fixture reach a
# realistic session total, rather than inventing a single
# reply larger than any model could actually return.
write_subagent_transcript() {
  local path="$1" model="$2" usage_json="$3" reply_count="$4" i
  : >"$path"
  for ((i = 1; i <= reply_count; i++)); do
    printf '{"type":"assistant","message":{"id":"msg_%s_%02d","model":"%s","usage":%s}}\n' \
      "$(basename "$path" .jsonl)" "$i" "$model" "$usage_json" >>"$path"
  done
}

# write_main_transcript - the session's own transcript, in
# the same priced-reply shape a sub-agent's carries.
#
# Named apart from the sub-agent helper because which file a
# fixture lands in is the whole distinction the two disjoint
# scans rest on, and a call site reading "subagent" at the
# main transcript's path would hide that.
write_main_transcript() {
  write_subagent_transcript "$@"
}

# ADVISOR_CONSULT_ON_OPUS_9 - one advisor-tool consult, as the
# usage.iterations[] element Claude Code logs for it.
#
# claude-opus-9 is priced differently from claude-sonnet-5 on
# every rate, so a consult billed at the executor's rate would
# land on a different figure.
ADVISOR_CONSULT_ON_OPUS_9='{"type":"advisor_message","model":"claude-opus-9","input_tokens":114090,"output_tokens":7139,"cache_read_input_tokens":0,"cache_creation_input_tokens":0}'

# advisor_consult_entry - one claude-sonnet-5 reply whose turn
# escalated to the advisor tool mid-way, carrying the given
# consult between two executor iterations.
#
# The top-level usage is the sum of the two "message"
# iterations only, because the API bills the consult as a
# separate sub-inference and keeps it out of the top-level
# totals.
#
# That executor spend prices at $0.090720 on the fixture
# catalog, whatever consult the caller passes in.
advisor_consult_entry() {
  local message_id="$1" consult_json="$2"
  printf '{"type":"assistant","message":{"id":"%s","model":"claude-sonnet-5","usage":{%s,"iterations":[%s,%s,%s]}}}\n' \
    "$message_id" \
    '"input_tokens":3,"output_tokens":4213,"cache_read_input_tokens":190000,"cache_creation_input_tokens":2646,"cache_creation":{"ephemeral_1h_input_tokens":2646,"ephemeral_5m_input_tokens":0}' \
    '{"type":"message","input_tokens":1,"output_tokens":26,"cache_read_input_tokens":95000,"cache_creation_input_tokens":1073,"cache_creation":{"ephemeral_1h_input_tokens":1073,"ephemeral_5m_input_tokens":0}}' \
    "$consult_json" \
    '{"type":"message","input_tokens":2,"output_tokens":4187,"cache_read_input_tokens":95000,"cache_creation_input_tokens":1573,"cache_creation":{"ephemeral_1h_input_tokens":1573,"ephemeral_5m_input_tokens":0}}'
}

# render_subagent_cost_for - runs subagent-cost against this
# sandbox's own fixture catalog and rate cache by default, or
# against `binary_override` when the caller passes one (a
# missing path, to force a catalog-read failure).
render_subagent_cost_for() {
  local main_cost="$1" transcript_path="$2" binary_override="${3:-}"
  local sandbox="${transcript_path%/projects/*}"
  local binary="${binary_override:-$sandbox/$FIXTURE_CATALOG_RELATIVE}"
  statusline_json "$main_cost" "$transcript_path" \
    | STATUSLINE_CLAUDE_BINARY="$binary" \
      STATUSLINE_MODEL_RATES_CACHE="$sandbox/$MODEL_RATES_CACHE_RELATIVE" \
      STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS="$SANDBOX_SCAN_TIMEOUT_SECS" \
      STATUSLINE_MODEL_RATES_TIMEOUT_SECS="$SANDBOX_SCAN_TIMEOUT_SECS" \
      bash "$SCRIPT_UNDER_TEST" subagent-cost
}

it_should_report_every_subagents_spend_as_one_addendum() {
  local sandbox transcript subagents actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  subagents="$sandbox/projects/a-project/a-session/subagents"

  write_subagent_transcript "$subagents/agent-aa11.jsonl" claude-sonnet-5 \
    '{"input_tokens":137,"output_tokens":4213,"cache_creation_input_tokens":38093,"cache_read_input_tokens":55125}' 6
  write_subagent_transcript "$subagents/agent-bb22.jsonl" claude-haiku-4-5 \
    '{"input_tokens":89,"output_tokens":1247,"cache_creation_input_tokens":17032,"cache_read_input_tokens":21908}' 4

  actual="$(render_subagent_cost_for 1.37 "$transcript")"

  # The two sub-agents are summed into one term, kept apart
  # from the $1.37 Claude Code reports for the orchestrator.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > happy > should report every sub-agent's spend as a single addendum term" \
    '+ $1.01' "$actual"
  rm -rf "$sandbox"
}

it_should_bill_a_streamed_reply_once_at_its_final_token_count() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-cc33.jsonl"

  # Claude Code appends a reply once per flush while it
  # streams, so the same message id lands several times with
  # a growing output count and unchanged cache counts.
  printf '%s\n' \
    '{"type":"assistant","message":{"id":"msg_stream","model":"claude-sonnet-5","usage":{"cache_read_input_tokens":190000,"output_tokens":8}}}' \
    '{"type":"assistant","message":{"id":"msg_stream","model":"claude-sonnet-5","usage":{"cache_read_input_tokens":190000,"output_tokens":4213}}}' \
    >"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # Billing both flushes would double the cache read and
  # reach $0.12 instead.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should bill a streamed reply once, at its final token count" \
    '+ $0.08' "$actual"
  rm -rf "$sandbox"
}

it_should_price_a_dated_model_alias_at_its_base_models_rate() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-dd44.jsonl"

  write_subagent_transcript "$agent" claude-haiku-4-5-20251001 \
    '{"output_tokens":2800,"cache_read_input_tokens":190000}' 4

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # Sonnet's rate would double this to $0.26, and no rate at
  # all would report $0.00 with a floor marker.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should price a dated model alias at its base model's rate" \
    '+ $0.13' "$actual"
  rm -rf "$sandbox"
}

it_should_mark_the_total_as_a_floor_when_a_model_has_no_known_rate() {
  local sandbox transcript subagents actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  subagents="$sandbox/projects/a-project/a-session/subagents"

  write_subagent_transcript "$subagents/agent-ee55.jsonl" claude-sonnet-5 \
    '{"output_tokens":4213,"cache_read_input_tokens":55125}' 2
  write_subagent_transcript "$subagents/agent-ff66.jsonl" a-model-the-installed-catalog-has-never-heard-of \
    '{"output_tokens":4213,"cache_read_input_tokens":55125}' 3

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # Reporting a bare $0.11 would read as the whole truth,
  # which is how a model absent from the installed catalog
  # hides a whole sub-agent's spend behind a confident-looking
  # number.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should mark the total as a floor when a sub-agent ran on a model with no known rate" \
    '+ ~$0.11' "$actual"
  rm -rf "$sandbox"
}

it_should_bill_only_the_subagents_belonging_to_this_session() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  write_subagent_transcript \
    "$sandbox/projects/a-project/a-session/subagents/agent-1177.jsonl" \
    claude-sonnet-5 '{"output_tokens":31000}' 2

  # Every session in a project shares this directory, so
  # anything found here belongs to sibling sessions.
  mkdir -p "$sandbox/projects/a-project/subagents"
  write_subagent_transcript \
    "$sandbox/projects/a-project/subagents/agent-2288.jsonl" \
    claude-sonnet-5 '{"output_tokens":31000}' 2

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should bill only the sub-agents belonging to this session, not a sibling session's" \
    '+ $0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_skip_a_request_that_came_back_as_an_api_error() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-3399.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2
  printf '%s\n' \
    '{"type":"assistant","isApiErrorMessage":true,"message":{"id":"msg_failed","model":"claude-sonnet-5","usage":{"output_tokens":31000}}}' \
    >>"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should skip a request that came back as an API error" \
    '+ $0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_keep_summing_when_a_live_transcripts_last_line_is_half_written() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-44aa.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2

  # The status line renders while a sub-agent is still
  # writing, so it can catch a reply mid-append.
  printf '%s' '{"type":"assistant","message":{"id":"msg_partial","mod' >>"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should keep summing when a live transcript's last line is only half written" \
    '+ $0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_render_nothing_when_the_session_spawned_no_subagents() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  actual="$(render_subagent_cost_for 2.25 "$transcript")"
  status=$?

  # The main figure is the Session Cost widget's to render,
  # so a session that never fanned out shows it alone rather
  # than trailing a "+ $0.00" that reports no spend.
  assert_eq \
    "StatusLineSubagentCost > happy > should render nothing when the session spawned no sub-agents" \
    " 0" "$actual $status"
  rm -rf "$sandbox"
}

it_should_render_nothing_when_priced_subagents_cost_under_a_cent() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-66cc.jsonl"

  # A single short reply, priced but far below the cent the
  # row can actually show.
  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":100}' 1

  actual="$(render_subagent_cost_for 2.25 "$transcript")"

  assert_eq \
    "StatusLineSubagentCost > corner > should render nothing when every sub-agent is priced and together they cost under a cent" \
    "" "$actual"
  rm -rf "$sandbox"
}

it_should_price_subagents_whatever_scan_timeout_the_caller_environment_carries() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-77dd.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2

  # A full-suite run loads the machine until a real scan
  # outlives the script's 3s default and the row degrades
  # to "+ ?".
  #
  # A zero-second timeout stands in for that load: the
  # helper must pin its own generous timeouts, so the
  # environment it inherits cannot decide the result.
  actual="$(
    STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS=0 \
      STATUSLINE_MODEL_RATES_TIMEOUT_SECS=0 \
      render_subagent_cost_for 2.25 "$transcript"
  )"

  assert_eq \
    "StatusLineSubagentCost > corner > should price sub-agents whatever scan timeout the caller's environment carries" \
    "+ \$0.62" "$actual"
  rm -rf "$sandbox"
}

it_should_still_report_a_floor_when_unpriced_subagents_cost_under_a_cent() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-77dd.jsonl"

  write_subagent_transcript "$agent" a-model-the-installed-catalog-has-never-heard-of \
    '{"output_tokens":31000}' 2

  actual="$(render_subagent_cost_for 2.25 "$transcript")"

  # Suppressing this would read as "no sub-agents ran", when
  # what actually happened is that none of them could be
  # priced - the one case the marker exists to report.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should still report a floor when the only sub-agents that ran had no known rate" \
    '+ ~$0.00' "$actual"
  rm -rf "$sandbox"
}

it_should_render_no_addendum_when_the_session_has_no_transcript_to_price() {
  local actual status

  # The addendum needs a transcript path to locate the
  # sub-agent directory at all, and a non-zero exit would
  # render an "[Exit: N]" token in its place.
  #
  # This is also what keeps the addendum from rendering in
  # front of an empty main figure, since render_session_cost
  # is silent on the same missing field.
  actual="$(printf '{}' | bash "$SCRIPT_UNDER_TEST" subagent-cost)"
  status=$?

  assert_eq \
    "StatusLineSubagentCost > failure > should render nothing and exit zero when the session has no transcript to price" \
    " 0" "$actual $status"
}

it_should_not_raise_the_floor_marker_for_a_turn_that_spent_no_tokens() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-55bb.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2

  # Claude Code logs a placeholder for a turn that never
  # reached the API, under a model name no installed catalog
  # can carry and with every token count at zero.
  printf '%s\n' \
    '{"type":"assistant","message":{"id":"msg_synthetic","model":"<synthetic>","usage":{"input_tokens":0,"output_tokens":0,"cache_creation_input_tokens":0,"cache_read_input_tokens":0}}}' \
    >>"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # Marking this total a floor would report a complete
  # figure as incomplete, and a marker that cries wolf is one
  # the reader learns to skip.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should not raise the floor marker for a turn that spent no tokens" \
    '+ $0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_bill_a_1hour_cache_write_at_double_the_5minute_rate() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-1h88.jsonl"

  # The flat field carries 87 tokens above the nested 1-hour
  # bucket, mirroring the live transcript's own residue - the
  # untyped remainder still has to enter the sum, billed at
  # the 5-minute rate.
  printf '%s\n' \
    '{"type":"assistant","message":{"id":"msg_1h","model":"claude-sonnet-5","usage":{"input_tokens":53,"output_tokens":612,"cache_read_input_tokens":9188,"cache_creation_input_tokens":48300,"cache_creation":{"ephemeral_1h_input_tokens":48213,"ephemeral_5m_input_tokens":0}}}}' \
    >"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # A 1-hour cache write bills at 4e-6 (2x sonnet's input
  # rate). Billing it at the 5-minute rate (2.5e-6) instead
  # would under-price this entry to $0.13.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should bill a 1-hour cache write at double the 5-minute rate" \
    '+ $0.20' "$actual"
  rm -rf "$sandbox"
}

it_should_bill_a_5minute_cache_write_at_its_own_lower_rate() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-5m77.jsonl"

  printf '%s\n' \
    '{"type":"assistant","message":{"id":"msg_5m","model":"claude-sonnet-5","usage":{"input_tokens":41,"output_tokens":389,"cache_read_input_tokens":6720,"cache_creation_input_tokens":22150,"cache_creation":{"ephemeral_1h_input_tokens":0,"ephemeral_5m_input_tokens":22150}}}}' \
    >"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # SC2016 is reporting a literal currency amount this
  # expected value needs rather than an expansion that
  # goes missing.
  #
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should bill a 5-minute cache write at its own lower rate" \
    '+ $0.06' "$actual"
  rm -rf "$sandbox"
}

it_should_bill_a_legacy_entrys_flat_cache_field_at_the_5minute_rate() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-leg66.jsonl"

  # An older entry with no nested cache_creation breakdown at
  # all - the whole flat field has to land in the sum, or a
  # pre-TTL-split transcript's cache writes silently vanish.
  write_subagent_transcript "$agent" claude-sonnet-5 \
    '{"input_tokens":19,"output_tokens":274,"cache_read_input_tokens":5031,"cache_creation_input_tokens":15820}' 1

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # SC2016 is reporting a literal currency amount this
  # expected value needs rather than an expansion that
  # goes missing.
  #
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should bill a legacy entry's flat cache field at the 5-minute rate when it carries no TTL breakdown" \
    '+ $0.04' "$actual"
  rm -rf "$sandbox"
}

it_should_price_an_opus_5_5_subagent_at_its_catalog_rate() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-o55.jsonl"

  # This is the regression this whole change fixes: before
  # it, claude-opus-5-5 had no row in the hand-kept rate
  # table and rendered "~$0.00" no matter how much it spent.
  write_subagent_transcript "$agent" claude-opus-5-5 \
    '{"output_tokens":1000,"cache_read_input_tokens":5000}' 1

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > happy > should price an Opus 5.5 sub-agent at its catalog rate, with no floor marker" \
    '+ $0.02' "$actual"
  rm -rf "$sandbox"
}

it_should_price_a_model_the_script_has_never_been_edited_to_know_about() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-o9.jsonl"

  # claude-opus-9 exists only in this sandbox's fixture
  # catalog, never in statusline-tier.sh itself - proving a
  # model that first appears in a newer Claude Code catalog
  # prices correctly with no edit to this script at all.
  write_subagent_transcript "$agent" claude-opus-9 \
    '{"output_tokens":2000}' 1

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > happy > should price a model that first appears in a newer catalog with no script edit" \
    '+ $0.06' "$actual"
  rm -rf "$sandbox"
}

it_should_render_a_bare_question_mark_when_no_catalog_can_be_read() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-nocat.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2

  # "$sandbox/no-such-binary" never exists, so
  # claude_binary_path fails and read_model_rates can never
  # produce a rate to price this sub-agent transcript with.
  actual="$(render_subagent_cost_for 0 "$transcript" "$sandbox/no-such-binary")"

  assert_eq \
    "StatusLineSubagentCost > failure > should render a bare question mark when sub-agents ran but no catalog can be read" \
    '+ ?' "$actual"
  rm -rf "$sandbox"
}

it_should_reuse_a_cached_rate_instead_of_re_reading_the_catalog() {
  local sandbox transcript agent binary cache_key injected_rates actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-cache.jsonl"
  binary="$sandbox/$FIXTURE_CATALOG_RELATIVE"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":1000}' 1

  # A rate this sandbox's own fixture catalog would never
  # produce (real sonnet output is $10/MTok) - only a cache
  # hit could make this the rendered figure.
  cache_key="$(model_rates_cache_key_for "$binary")"
  injected_rates='{"claude-sonnet-5":{"input":0,"output":0.0009,"cache_write_5m":0,"cache_write_1h":0,"cache_read":0}}'
  jq -nc --arg key "$cache_key" --argjson rates "$injected_rates" '{key: $key, rates: $rates}' \
    >"$sandbox/$MODEL_RATES_CACHE_RELATIVE"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should reuse a cached rate instead of re-reading the catalog on every render" \
    '+ $0.90' "$actual"
  rm -rf "$sandbox"
}

it_should_re_read_the_catalog_after_the_binary_is_upgraded() {
  local sandbox transcript agent binary cache_key stale_rates actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-upgrade.jsonl"
  binary="$sandbox/$FIXTURE_CATALOG_RELATIVE"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":1000}' 1

  # Take the REAL key (resolved path + real mtime) and swap
  # only its epoch for a wrong one, so the resolved-path half
  # still matches and only the mtime half is stale.
  #
  # That's the same state a Claude Code upgrade leaves behind,
  # since an upgrade changes the binary's mtime without
  # changing its path - a wrong path would make this test pass
  # for a reason that has nothing to do with mtime.
  cache_key="$(model_rates_cache_key_for "$binary")"
  cache_key="${cache_key%@*}@1"
  stale_rates='{"claude-sonnet-5":{"input":0,"output":0.0009,"cache_write_5m":0,"cache_write_1h":0,"cache_read":0}}'
  jq -nc --arg key "$cache_key" --argjson rates "$stale_rates" '{key: $key, rates: $rates}' \
    >"$sandbox/$MODEL_RATES_CACHE_RELATIVE"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # $0.01, the real fixture catalog's own rate (1000 x
  # $10/MTok), proves the stale cache was rejected and the
  # catalog was re-read rather than trusted.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should re-read the catalog once the cached key no longer matches the binary's mtime" \
    '+ $0.01' "$actual"
  rm -rf "$sandbox"
}

it_should_report_the_main_sessions_advisor_consults_even_when_no_subagent_ran() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  rm -rf "$sandbox/projects/a-project/a-session/subagents"

  advisor_consult_entry msg_main_consult "$ADVISOR_CONSULT_ON_OPUS_9" >"$transcript"

  actual="$(render_subagent_cost_for 0 "$transcript")"
  status=$?

  # The consult is escalation spend on a stronger model, the
  # same kind a sub-agent is, so it belongs in the addendum
  # even for a session that never fanned out.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > happy > should report the main session's advisor consults even when no sub-agent ran" \
    '+ $0.90 0' "$actual $status"
  rm -rf "$sandbox"
}

it_should_add_every_advisor_consult_to_the_subagents_spend() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-adv1.jsonl"

  advisor_consult_entry msg_main_consult "$ADVISOR_CONSULT_ON_OPUS_9" >"$transcript"

  # A sub-agent can consult the advisor too, here on a model
  # priced apart from the main session's advisor.
  advisor_consult_entry msg_subagent_consult \
    '{"type":"advisor_message","model":"claude-opus-5-5","input_tokens":114090,"output_tokens":7139}' \
    >"$agent"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # $0.90 main-session consult + $0.09 sub-agent reply + $0.60
  # sub-agent consult. Dropping either consult reads $0.69 or
  # $0.99, and the sub-agent reply alone reads $0.09.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > happy > should add every advisor consult, the main session's and each sub-agent's, to the sub-agents' spend" \
    '+ $1.59' "$actual"
  rm -rf "$sandbox"
}

it_should_mark_the_addendum_a_floor_when_only_an_advisor_consult_has_no_known_rate() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-adv2.jsonl"

  advisor_consult_entry msg_main_consult \
    '{"type":"advisor_message","model":"a-model-the-installed-catalog-has-never-heard-of","input_tokens":114090,"output_tokens":7139}' \
    >"$transcript"
  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # Every sub-agent is priced, so only the consult can raise
  # the floor marker here.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should mark the addendum a floor when only the main session's advisor consult ran on a model with no known rate" \
    '+ ~$0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_keep_the_main_models_own_spend_out_of_the_addendum() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  write_main_transcript "$transcript" claude-sonnet-5 '{"output_tokens":31000}' 2

  actual="$(render_subagent_cost_for 0 "$transcript")"
  status=$?

  # The main model's $0.62 is the Session Cost widget's
  # figure, so repeating it here would bill it twice across
  # the row.
  assert_eq \
    "StatusLineSubagentCost > happy > should render nothing when the main session consulted no advisor and spawned no sub-agents" \
    " 0" "$actual $status"
  rm -rf "$sandbox"
}

# make_unscannable - turns a transcript path into a directory,
# which "[ -r ]" still passes but jq cannot read.
#
# That fails the scan deterministically on macOS and Linux,
# where chmod 000 would still read fine under root.
make_unscannable() {
  local path="$1"
  rm -f "$path"
  mkdir -p "$path"
}

it_should_mark_the_addendum_a_floor_when_a_subagent_transcript_cannot_be_scanned() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  advisor_consult_entry msg_main_consult "$ADVISOR_CONSULT_ON_OPUS_9" >"$transcript"
  make_unscannable "$sandbox/projects/a-project/a-session/subagents/agent-a.jsonl"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # Only the $0.90 consult could be priced, so the figure is a
  # floor: a sub-agent ran whose spend is missing from it.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > failure > should mark the addendum a floor when a sub-agent's transcript cannot be scanned" \
    '+ ~$0.90' "$actual"
  rm -rf "$sandbox"
}

it_should_mark_the_addendum_a_floor_when_the_main_transcript_cannot_be_scanned() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-ok.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2
  make_unscannable "$transcript"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # The main session's consults are missing from the $0.62
  # the sub-agent priced to, so the figure is a floor.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > failure > should mark the addendum a floor when the main session's transcript cannot be scanned" \
    '+ ~$0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_render_a_bare_question_mark_when_only_the_main_transcript_ran_and_cannot_be_scanned() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  rm -rf "$sandbox/projects/a-project/a-session/subagents"

  make_unscannable "$transcript"

  actual="$(render_subagent_cost_for 0 "$transcript")"
  status=$?

  assert_eq \
    "StatusLineSubagentCost > failure > should render a bare question mark when no sub-agent ran and the main session's transcript cannot be scanned" \
    '+ ? 0' "$actual $status"
  rm -rf "$sandbox"
}

it_should_report_the_subagents_spend_as_complete_when_the_main_transcript_is_missing() {
  local sandbox transcript agent actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  agent="$sandbox/projects/a-project/a-session/subagents/agent-ok.jsonl"

  write_subagent_transcript "$agent" claude-sonnet-5 '{"output_tokens":31000}' 2
  rm -f "$transcript"

  actual="$(render_subagent_cost_for 0 "$transcript")"

  # A main transcript that isn't there has no consults to
  # miss, so nothing is unpriced and no floor marker belongs.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSubagentCost > corner > should report the sub-agents' spend as complete when the main session's transcript is missing" \
    '+ $0.62' "$actual"
  rm -rf "$sandbox"
}

it_should_report_the_main_sessions_advisor_consults_even_when_no_subagent_ran
it_should_add_every_advisor_consult_to_the_subagents_spend
it_should_mark_the_addendum_a_floor_when_only_an_advisor_consult_has_no_known_rate
it_should_keep_the_main_models_own_spend_out_of_the_addendum
it_should_mark_the_addendum_a_floor_when_a_subagent_transcript_cannot_be_scanned
it_should_mark_the_addendum_a_floor_when_the_main_transcript_cannot_be_scanned
it_should_render_a_bare_question_mark_when_only_the_main_transcript_ran_and_cannot_be_scanned
it_should_report_the_subagents_spend_as_complete_when_the_main_transcript_is_missing
it_should_price_an_opus_5_5_subagent_at_its_catalog_rate
it_should_price_a_model_the_script_has_never_been_edited_to_know_about
it_should_render_a_bare_question_mark_when_no_catalog_can_be_read
it_should_reuse_a_cached_rate_instead_of_re_reading_the_catalog
it_should_re_read_the_catalog_after_the_binary_is_upgraded
it_should_report_every_subagents_spend_as_one_addendum
it_should_bill_a_1hour_cache_write_at_double_the_5minute_rate
it_should_bill_a_5minute_cache_write_at_its_own_lower_rate
it_should_bill_a_legacy_entrys_flat_cache_field_at_the_5minute_rate
it_should_render_nothing_when_the_session_spawned_no_subagents
it_should_bill_a_streamed_reply_once_at_its_final_token_count
it_should_not_raise_the_floor_marker_for_a_turn_that_spent_no_tokens
it_should_price_a_dated_model_alias_at_its_base_models_rate
it_should_mark_the_total_as_a_floor_when_a_model_has_no_known_rate
it_should_render_nothing_when_priced_subagents_cost_under_a_cent
it_should_price_subagents_whatever_scan_timeout_the_caller_environment_carries
it_should_still_report_a_floor_when_unpriced_subagents_cost_under_a_cent
it_should_bill_only_the_subagents_belonging_to_this_session
it_should_skip_a_request_that_came_back_as_an_api_error
it_should_keep_summing_when_a_live_transcripts_last_line_is_half_written
it_should_render_no_addendum_when_the_session_has_no_transcript_to_price

# ============================================================
# describe("StatusLineSessionCost")
# ============================================================

# render_session_cost prices this session's own transcript,
# because the figure Claude Code reports is an in-process
# counter that restarts at zero on "claude --continue" and
# then reads $0.00 for a session that has already spent.
#
# The transcript is the durable record of that spend, so
# pricing it is what makes the number survive a resume.

# render_session_cost_for - runs session-cost against this
# sandbox's own fixture catalog and rate cache by default, or
# against `binary_override` when the caller passes one (a
# missing path, to force a catalog-read failure).
render_session_cost_for() {
  local main_cost="$1" transcript_path="$2" binary_override="${3:-}"
  local sandbox="${transcript_path%/projects/*}"
  local binary="${binary_override:-$sandbox/$FIXTURE_CATALOG_RELATIVE}"
  statusline_json "$main_cost" "$transcript_path" \
    | STATUSLINE_CLAUDE_BINARY="$binary" \
      STATUSLINE_MODEL_RATES_CACHE="$sandbox/$MODEL_RATES_CACHE_RELATIVE" \
      STATUSLINE_TRANSCRIPT_SCAN_TIMEOUT_SECS="$SANDBOX_SCAN_TIMEOUT_SECS" \
      STATUSLINE_MODEL_RATES_TIMEOUT_SECS="$SANDBOX_SCAN_TIMEOUT_SECS" \
      bash "$SCRIPT_UNDER_TEST" session-cost
}

it_should_price_the_sessions_own_transcript_rather_than_trust_the_reported_figure() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  write_main_transcript "$transcript" claude-sonnet-5 '{"output_tokens":31000}' 2

  actual="$(render_session_cost_for 0 "$transcript")"
  status=$?

  # The payload reports 0 - exactly what a resumed session
  # sends - so anything but the transcript's own $0.62 means
  # the reset counter won.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSessionCost > happy > should price the session's own transcript so a resumed session keeps its spend" \
    '$0.62 0' "$actual $status"
  rm -rf "$sandbox"
}

it_should_mark_the_session_total_as_a_floor_when_a_model_has_no_known_rate() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  write_main_transcript "$transcript" claude-sonnet-5 '{"output_tokens":31000}' 2
  printf '%s\n' \
    '{"type":"assistant","message":{"id":"msg_main_unrated","model":"a-model-the-installed-catalog-has-never-heard-of","usage":{"output_tokens":31000}}}' \
    >>"$transcript"

  actual="$(render_session_cost_for 0 "$transcript")"
  status=$?

  # The installed catalog can still lag a model shipped after
  # it, so the total has to say "at least this much" rather
  # than quietly bill the new model at nothing.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSessionCost > corner > should mark the session total as a floor when the session ran on a model with no known rate" \
    '~$0.62 0' "$actual $status"
  rm -rf "$sandbox"
}

it_should_fall_back_to_the_reported_cost_when_no_catalog_can_be_read() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  write_main_transcript "$transcript" claude-sonnet-5 '{"output_tokens":31000}' 2

  # "$sandbox/no-such-binary" never exists, so pricing the
  # transcript fails and the widget falls back to Claude
  # Code's own reported total_cost_usd instead.
  actual="$(render_session_cost_for 4.75 "$transcript" "$sandbox/no-such-binary")"

  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSessionCost > failure > should fall back to Claude Code's reported cost when no catalog can be read" \
    '$4.75' "$actual"
  rm -rf "$sandbox"
}

it_should_report_the_cost_claude_code_sent_when_the_transcript_cannot_be_read() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"

  actual="$(render_session_cost_for 4.75 "$sandbox/a-session-that-was-never-written.jsonl")"

  # Falling back keeps the widget on screen through a failed
  # scan. Dropping to nothing would be worse than the reset
  # figure this pricing replaces, because the reader cannot
  # tell a vanished widget from a free session.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSessionCost > failure > should report the cost Claude Code sent when the session transcript cannot be read" \
    '$4.75' "$actual"
  rm -rf "$sandbox"
}

it_should_render_no_session_cost_when_neither_the_transcript_nor_the_payload_has_one() {
  local actual status

  # Claude Code omits the cost block until the first reply
  # lands, and a non-zero exit would render an "[Exit: N]"
  # token in its place.
  actual="$(printf '{}' | bash "$SCRIPT_UNDER_TEST" session-cost)"
  status=$?

  assert_eq \
    "StatusLineSessionCost > failure > should render nothing and exit zero when neither the transcript nor Claude Code offers a cost" \
    " 0" "$actual $status"
}

it_should_price_nothing_rather_than_wait_on_stdin_when_given_no_transcripts() {
  local actual status

  # jq reads stdin when it is handed no file arguments, so an
  # empty transcript list would hang the widget until its
  # timeout rather than fail fast.
  actual="$(printf '' | bash -c 'source "$0"; price_transcripts' "$SCRIPT_UNDER_TEST")"
  status=$?

  assert_eq \
    "StatusLineSessionCost > failure > should price nothing rather than wait on stdin when asked to price no transcripts at all" \
    "1 " "$status $actual"
}

it_should_leave_advisor_consults_out_of_the_main_models_session_cost() {
  local sandbox transcript actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  advisor_consult_entry msg_main_consult "$ADVISOR_CONSULT_ON_OPUS_9" >"$transcript"

  actual="$(render_session_cost_for 0 "$transcript")"
  status=$?

  # The consult's $0.90 belongs to the sub-agent addendum, so
  # this figure stays the main model's own spend and reads the
  # same whichever model the advisor runs on.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSessionCost > happy > should leave advisor consults out of the main model's own session cost" \
    '$0.09 0' "$actual $status"
  rm -rf "$sandbox"
}

it_should_not_mark_the_session_cost_a_floor_when_only_an_advisor_consult_has_no_known_rate() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  advisor_consult_entry msg_main_consult \
    '{"type":"advisor_message","model":"a-model-the-installed-catalog-has-never-heard-of","input_tokens":114090,"output_tokens":7139}' \
    >"$transcript"

  actual="$(render_session_cost_for 0 "$transcript")"

  # The unpriced consult is the addendum's to flag, and this
  # figure's own spend is fully priced.
  #
  # literal dollar sign, not a shell expansion
  # shellcheck disable=SC2016
  assert_eq \
    "StatusLineSessionCost > corner > should not mark the session cost a floor when only an advisor consult ran on a model with no known rate" \
    '$0.09' "$actual"
  rm -rf "$sandbox"
}

it_should_price_the_sessions_own_transcript_rather_than_trust_the_reported_figure
it_should_mark_the_session_total_as_a_floor_when_a_model_has_no_known_rate
it_should_fall_back_to_the_reported_cost_when_no_catalog_can_be_read
it_should_report_the_cost_claude_code_sent_when_the_transcript_cannot_be_read
it_should_render_no_session_cost_when_neither_the_transcript_nor_the_payload_has_one
it_should_price_nothing_rather_than_wait_on_stdin_when_given_no_transcripts
it_should_leave_advisor_consults_out_of_the_main_models_session_cost
it_should_not_mark_the_session_cost_a_floor_when_only_an_advisor_consult_has_no_known_rate

# ============================================================
# describe("StatusLineTranscriptPricing")
# ============================================================

# price_transcripts reports the executor's spend and the
# advisor's spend as two separate figures.
#
# The API bills an advisor consult as its own sub-inference
# at the advisor model's rate, never in the top-level usage.

# price_transcripts_for - prices one transcript against this
# sandbox's own fixture catalog, printed as "<executor
# dollars> <executor unpriced> <advisor dollars> <advisor
# unpriced>".
#
# Dollars are rounded to six places so a float's last-digit
# noise never decides a test, and any other shape prints as
# itself so a missing figure fails loudly.
price_transcripts_for() {
  local transcript_path="$1"
  local sandbox="${transcript_path%/projects/*}"
  STATUSLINE_CLAUDE_BINARY="$sandbox/$FIXTURE_CATALOG_RELATIVE" \
    STATUSLINE_MODEL_RATES_CACHE="$sandbox/$MODEL_RATES_CACHE_RELATIVE" \
    STATUSLINE_MODEL_RATES_TIMEOUT_SECS="$SANDBOX_SCAN_TIMEOUT_SECS" \
    bash -c 'source "$0"; price_transcripts "$1"' "$SCRIPT_UNDER_TEST" "$transcript_path" \
    | awk 'NF == 4 { printf "%.6f %d %.6f %d\n", $1, $2, $3, $4; next } { print "not four figures: " $0 }'
}

it_should_price_an_advisor_consult_apart_from_the_executor_at_the_advisors_own_rate() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  advisor_consult_entry msg_consult "$ADVISOR_CONSULT_ON_OPUS_9" >"$transcript"

  actual="$(price_transcripts_for "$transcript")"

  # Executor: the top-level usage at claude-sonnet-5's rates.
  # Advisor: 114090 input x $6/MTok + 7139 output x $30/MTok,
  # claude-opus-9's rates.
  assert_eq \
    "StatusLineTranscriptPricing > happy > should price an advisor consult apart from the main model's reply, at the advisor model's own rate" \
    "0.090720 0 0.898710 0" "$actual"
  rm -rf "$sandbox"
}

it_should_count_an_advisor_consult_on_a_model_with_no_known_rate_as_unpriced() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  advisor_consult_entry msg_consult \
    '{"type":"advisor_message","model":"a-model-the-installed-catalog-has-never-heard-of","input_tokens":114090,"output_tokens":7139}' \
    >"$transcript"

  actual="$(price_transcripts_for "$transcript")"

  assert_eq \
    "StatusLineTranscriptPricing > corner > should count an advisor consult on a model with no known rate as unpriced, still pricing the main model's reply" \
    "0.090720 0 0.000000 1" "$actual"
  rm -rf "$sandbox"
}

it_should_price_an_advisor_consults_cache_traffic_at_the_advisors_cache_rates() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  advisor_consult_entry msg_consult \
    '{"type":"advisor_message","model":"claude-opus-9","input_tokens":100,"output_tokens":1000,"cache_read_input_tokens":200000,"cache_creation_input_tokens":10000,"cache_creation":{"ephemeral_1h_input_tokens":10000,"ephemeral_5m_input_tokens":0}}' \
    >"$transcript"

  actual="$(price_transcripts_for "$transcript")"

  # 200000 cache reads x $0.6/MTok + 10000 1-hour cache writes
  # x $12/MTok on top of the plain tokens. Billing the write at
  # the 5-minute rate instead would read 0.225600.
  assert_eq \
    "StatusLineTranscriptPricing > corner > should price an advisor consult's cache reads and 1-hour cache writes at the advisor model's cache rates" \
    "0.090720 0 0.270600 0" "$actual"
  rm -rf "$sandbox"
}

it_should_bill_a_streamed_replys_advisor_consult_once() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  # Claude Code re-appends a streamed reply once per flush, and
  # each copy carries the same iterations[] again.
  advisor_consult_entry msg_consult "$ADVISOR_CONSULT_ON_OPUS_9" >"$transcript"
  advisor_consult_entry msg_consult "$ADVISOR_CONSULT_ON_OPUS_9" >>"$transcript"

  actual="$(price_transcripts_for "$transcript")"

  assert_eq \
    "StatusLineTranscriptPricing > corner > should bill a streamed reply's advisor consult once, not once per flush" \
    "0.090720 0 0.898710 0" "$actual"
  rm -rf "$sandbox"
}

it_should_report_no_advisor_spend_for_a_reply_logged_before_iterations_existed() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  write_main_transcript "$transcript" claude-sonnet-5 '{"output_tokens":31000}' 2

  actual="$(price_transcripts_for "$transcript")"

  assert_eq \
    "StatusLineTranscriptPricing > corner > should report no advisor spend and an unchanged main figure for a reply logged with no iterations at all" \
    "0.620000 0 0.000000 0" "$actual"
  rm -rf "$sandbox"
}

it_should_price_an_advisor_consult_apart_from_the_executor_at_the_advisors_own_rate
it_should_count_an_advisor_consult_on_a_model_with_no_known_rate_as_unpriced
it_should_price_an_advisor_consults_cache_traffic_at_the_advisors_cache_rates
it_should_bill_a_streamed_replys_advisor_consult_once
it_should_report_no_advisor_spend_for_a_reply_logged_before_iterations_existed

# ============================================================
# describe("StatusLineSessionDuration")
# ============================================================

# The duration subcommand reads the session's start from its
# transcript for the same reason the cost does: the elapsed
# figure Claude Code reports sits in the same in-process
# block and restarts at zero on "claude --continue".

# iso8601_utc - an epoch second as the fractional-second UTC
# stamp Claude Code writes into a transcript entry.
#
# Both date flavours are tried because BSD date takes -r and
# GNU date takes -d, and the suites run on macOS and Linux.
iso8601_utc() {
  local epoch="$1"
  date -u -r "$epoch" '+%Y-%m-%dT%H:%M:%S.123Z' 2>/dev/null \
    || date -u -d "@$epoch" '+%Y-%m-%dT%H:%M:%S.123Z' 2>/dev/null
}

# write_timestamped_transcript - a transcript carrying one
# entry per given ISO-8601 stamp, in the order given.
#
# The literal "-" writes a file-history-snapshot entry
# instead. A real transcript often opens with one, and it
# carries no timestamp at all, so reading the first line
# rather than the earliest would find nothing there.
write_timestamped_transcript() {
  local path="$1" stamp
  shift
  : >"$path"
  for stamp in "$@"; do
    if [ "$stamp" = "-" ]; then
      printf '{"type":"file-history-snapshot","messageId":"msg_snapshot","snapshot":{}}\n' >>"$path"
    else
      printf '{"type":"assistant","timestamp":"%s","message":{"id":"msg_%s"}}\n' \
        "$stamp" "$stamp" >>"$path"
    fi
  done
}

render_duration_for() {
  local duration_ms="$1" transcript_path="$2"
  jq -nc --argjson d "$duration_ms" --arg t "$transcript_path" \
    '{cost: {total_duration_ms: $d}, transcript_path: $t}' \
    | bash "$SCRIPT_UNDER_TEST" duration
}

it_should_report_hours_since_the_transcripts_first_entry() {
  local sandbox transcript now start actual status
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  now="$(date +%s)"
  start=$((now - 3 * 3600 - 900))

  write_timestamped_transcript "$transcript" "$(iso8601_utc "$start")"

  actual="$(render_duration_for 0 "$transcript")"
  status=$?

  # The payload reports 0 ms - exactly what a resumed session
  # sends - so anything but 3h means the reset counter won.
  assert_eq \
    "StatusLineSessionDuration > happy > should render the decorated segment · ⏱ Nh with hours since the session's first transcript entry so a resumed session keeps its age" \
    "· ⏱ 3h 0" "$actual $status"
  rm -rf "$sandbox"
}

it_should_report_hours_from_the_earliest_entry_when_the_transcript_is_out_of_order() {
  local sandbox transcript now start actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  now="$(date +%s)"
  start=$((now - 3 * 3600 - 900))

  write_timestamped_transcript "$transcript" \
    "$(iso8601_utc $((start + 7200)))" \
    "$(iso8601_utc "$start")" \
    "$(iso8601_utc $((start + 3600)))"

  actual="$(render_duration_for 0 "$transcript")"

  # Concurrent sub-agent writes interleave entries, so the
  # first line is not reliably the earliest one.
  assert_eq \
    "StatusLineSessionDuration > corner > should render the decorated segment from the earliest entry when the transcript's entries are out of chronological order" \
    "· ⏱ 3h" "$actual"
  rm -rf "$sandbox"
}

it_should_report_hours_from_the_earliest_entry_when_the_transcript_opens_untimestamped() {
  local sandbox transcript now start actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"
  now="$(date +%s)"
  start=$((now - 3 * 3600 - 900))

  write_timestamped_transcript "$transcript" \
    "-" \
    "$(iso8601_utc "$start")" \
    "$(iso8601_utc $((start + 7200)))"

  actual="$(render_duration_for 0 "$transcript")"

  # A file-history-snapshot opening line carries no timestamp
  # field, so reading line 1 would find no start at all and
  # fall back to the reset counter.
  assert_eq \
    "StatusLineSessionDuration > corner > should render the decorated segment from the earliest timestamped entry when the transcript opens with an entry carrying none" \
    "· ⏱ 3h" "$actual"
  rm -rf "$sandbox"
}

it_should_report_the_duration_claude_code_sent_when_the_transcript_cannot_be_read() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"

  actual="$(render_duration_for 21600000 "$sandbox/a-session-that-was-never-written.jsonl")"

  assert_eq \
    "StatusLineSessionDuration > failure > should render the decorated segment using the duration Claude Code sent when the session transcript cannot be read" \
    "· ⏱ 6h" "$actual"
  rm -rf "$sandbox"
}

it_should_render_no_duration_when_neither_the_transcript_nor_the_payload_has_one() {
  local actual status

  # Claude Code omits the cost block until the first reply
  # lands, and a non-zero exit would render an "[Exit: N]"
  # token in its place.
  actual="$(printf '{}' | bash "$SCRIPT_UNDER_TEST" duration)"
  status=$?

  # Regression guard: the whole decorated segment (separator,
  # clock label, figure, unit) must be absent, not merely the
  # figure.
  #
  # ccstatusline has no cross-widget dependency, so a
  # decoration-only widget left rendering on its own would
  # strand "· ⏱  h" on the line even though this figure is
  # gone.
  assert_eq \
    "StatusLineSessionDuration > failure > should render the whole decorated segment as absent, not merely the figure, when neither the transcript nor Claude Code offers a duration" \
    " 0" "$actual $status"
}

it_should_report_hours_since_the_transcripts_first_entry
it_should_report_hours_from_the_earliest_entry_when_the_transcript_is_out_of_order
it_should_report_hours_from_the_earliest_entry_when_the_transcript_opens_untimestamped
it_should_report_the_duration_claude_code_sent_when_the_transcript_cannot_be_read
it_should_render_no_duration_when_neither_the_transcript_nor_the_payload_has_one

# ============================================================
# describe("StatusLineAdvisorSegment")
# ============================================================

# The advisor field reports the advisor that actually ran on
# this session's newest turn, read out of the session
# transcript rather than the advisorModel setting.
#
# Each test drives a whole fake project directory plus an
# explicit settings-file override, so the maintainer's live
# transcripts and real settings.json are never read.

# read_advisor_for - the advisor field as ccstatusline would
# render it, for one transcript and one settings file.
read_advisor_for() {
  local transcript_path="$1" settings_file="$2"
  jq -nc --arg t "$transcript_path" '{transcript_path: $t}' \
    | STATUSLINE_SETTINGS_FILE="$settings_file" bash "$SCRIPT_UNDER_TEST" advisor
}

it_should_report_the_advisor_that_ran_on_the_most_recent_turn() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  printf '%s\n' \
    '{"type":"user","isSidechain":false,"message":{"role":"user"}}' \
    '{"type":"assistant","isSidechain":false,"advisorModel":"claude-opus-5","message":{"id":"msg_014Qk"}}' \
    '{"type":"assistant","isSidechain":false,"advisorModel":"claude-opus-5","message":{"id":"msg_015Rm"}}' \
    >"$transcript"

  # Deliberately a settings file carrying a different value:
  # a stale settings read would surface "sonnet" here.
  printf '{"advisorModel":"sonnet"}' >"$sandbox/settings.json"

  actual="$(read_advisor_for "$transcript" "$sandbox/settings.json")"

  assert_eq \
    "StatusLineAdvisorSegment > happy > should report the advisor that ran on the session's most recent turn" \
    "opus" "$actual"
  rm -rf "$sandbox"
}

it_should_report_no_advisor_after_the_advisor_is_turned_off_mid_session() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  # The turns before the operator ran /advisor off still carry
  # their advisor, and only the newest turn reports the state
  # the field is meant to show.
  printf '%s\n' \
    '{"type":"assistant","isSidechain":false,"advisorModel":"claude-opus-5","message":{"id":"msg_016Sn"}}' \
    '{"type":"assistant","isSidechain":false,"message":{"id":"msg_017To"}}' \
    >"$transcript"

  printf '{"advisorModel":"opus"}' >"$sandbox/settings.json"

  actual="$(read_advisor_for "$transcript" "$sandbox/settings.json")"

  assert_eq \
    "StatusLineAdvisorSegment > corner > should report no advisor once the operator turns the advisor off mid-session" \
    "none" "$actual"
  rm -rf "$sandbox"
}

it_should_report_the_main_sessions_advisor_rather_than_a_subagents() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  # A sub-agent's turns land in this same transcript and can
  # be the newest entries in it, while running an advisor of
  # their own that says nothing about the main session.
  printf '%s\n' \
    '{"type":"assistant","isSidechain":false,"advisorModel":"claude-opus-5","message":{"id":"msg_018Up"}}' \
    '{"type":"assistant","isSidechain":true,"advisorModel":"claude-sonnet-5","message":{"id":"msg_019Vq"}}' \
    >"$transcript"

  actual="$(read_advisor_for "$transcript" "$sandbox/absent-settings.json")"

  assert_eq \
    "StatusLineAdvisorSegment > corner > should report the main session's own advisor rather than a sub-agent's" \
    "opus" "$actual"
  rm -rf "$sandbox"
}

it_should_fall_back_to_the_configured_advisor_before_the_first_reply_lands() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  # A session's whole first turn has no reply in its
  # transcript yet, so the configured value is the only answer
  # available.
  printf '%s\n' \
    '{"type":"user","isSidechain":false,"message":{"role":"user"}}' \
    >"$transcript"

  printf '{"advisorModel":"opus"}' >"$sandbox/settings.json"

  actual="$(read_advisor_for "$transcript" "$sandbox/settings.json")"

  assert_eq \
    "StatusLineAdvisorSegment > corner > should fall back to the configured advisor before the session's first reply lands" \
    "opus" "$actual"
  rm -rf "$sandbox"
}

it_should_keep_reading_the_advisor_when_the_live_transcripts_last_line_is_half_written() {
  local sandbox transcript actual
  sandbox="$(fresh_sandbox)"
  transcript="$(write_session_fixture "$sandbox")"

  # The status line re-renders while Claude Code is appending,
  # so the tail can be a fragment.
  #
  # Aborting on it would drop the field to the settings value
  # for exactly as long as the write is in flight.
  printf '%s\n' \
    '{"type":"assistant","isSidechain":false,"advisorModel":"claude-opus-5","message":{"id":"msg_020Wr"}}' \
    >"$transcript"
  printf '{"type":"assistant","isSidechain":false,"advis' >>"$transcript"

  actual="$(read_advisor_for "$transcript" "$sandbox/absent-settings.json")"

  assert_eq \
    "StatusLineAdvisorSegment > corner > should keep reading the advisor when the live transcript's last line is half-written" \
    "opus" "$actual"
  rm -rf "$sandbox"
}

it_should_report_the_advisor_that_ran_on_the_most_recent_turn
it_should_report_no_advisor_after_the_advisor_is_turned_off_mid_session
it_should_report_the_main_sessions_advisor_rather_than_a_subagents
it_should_fall_back_to_the_configured_advisor_before_the_first_reply_lands
it_should_keep_reading_the_advisor_when_the_live_transcripts_last_line_is_half_written

# ============================================================
# describe("StatusLinePacingRowFilter")
# ============================================================

# The rows below are recorded from the real ccstatusline
# 2.2.27 for the committed config, byte for byte: each widget
# is "ESC[0m<color><text>ESC[39mESC[0m", widgets are joined
# by a no-break space, and "·" is the 5h/7d separator.
#
# A recorded row rather than a live render, because the live
# "in <timer>" text moves with the clock.
PACING_ESC=$'\x1b'
PACING_NBSP=$'\xc2\xa0'
PACING_LABEL_COLOR="${PACING_ESC}[38;2;211;215;207m"
PACING_VALUE_COLOR="${PACING_ESC}[38;2;114;159;207m"
PACING_FIVE_HOUR_BAR='░░░░░░░░░│░'
PACING_WEEKLY_BAR='│▓▓░░░░░░░░'

# pacing_widget - one rendered widget: <color> <text>.
pacing_widget() {
  printf '%s[0m%s%s%s[39m%s[0m' "$PACING_ESC" "$1" "$2" "$PACING_ESC" "$PACING_ESC"
}

# pacing_weekly_segment - the rendered "· 7d <pct> <bar> in
# <timer>" half of the row, from the separator onwards.
pacing_weekly_segment() {
  local weekly_percent="$1"
  printf '%s%s%s%s%s%s%s%s%s%s%s' \
    "$(pacing_widget "$PACING_LABEL_COLOR" '·')" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_LABEL_COLOR" '7d')" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_VALUE_COLOR" "$weekly_percent")" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_VALUE_COLOR" "$PACING_WEEKLY_BAR")" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_LABEL_COLOR" 'in')" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_VALUE_COLOR" '6d 14hr 52m')"
}

# pacing_five_hour_segment - the rendered "5h <pct> <bar> in
# <timer>" half of the row, up to the separator.
pacing_five_hour_segment() {
  local five_hour_percent="$1" timer="$2"
  printf '%s%s%s%s%s%s%s%s%s' \
    "$(pacing_widget "$PACING_LABEL_COLOR" '5h')" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_VALUE_COLOR" "$five_hour_percent")" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_VALUE_COLOR" "$PACING_FIVE_HOUR_BAR")" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_LABEL_COLOR" 'in')" "$PACING_NBSP" \
    "$(pacing_widget "$PACING_VALUE_COLOR" "$timer")"
}

# pacing_row - the whole pacing row, with the leading pad
# widget ccstatusline's `defaultPaddingSide: left` emits.
pacing_row() {
  local five_hour_percent="$1" timer="$2" weekly_percent="$3"
  printf '%s[0m%s%s%s%s' "$PACING_ESC" "$PACING_NBSP" \
    "$(pacing_five_hour_segment "$five_hour_percent" "$timer")" "$PACING_NBSP" \
    "$(pacing_weekly_segment "$weekly_percent")"
}

PACING_ULTRA_PAYLOAD='{"rate_limits":{"seven_day":{"used_percentage":34,"resets_at":1796277600}}}'
PACING_MAX_PAYLOAD='{"rate_limits":{"five_hour":{"used_percentage":42,"resets_at":1796220000},"seven_day":{"used_percentage":34,"resets_at":1796277600}}}'

# filter_three_rows <tier> <pacing-row> [<payload>] - runs
# the tier/pacing/spend rows through filter_rendered_lines
# as a <tier> account, with STATUSLINE_PAYLOAD set to
# <payload> when one is given and unset otherwise.
filter_three_rows() {
  local tier="$1" row="$2" sandbox
  sandbox="$(fresh_sandbox)"
  printf '{"subscriptionType":"%s"}' "$tier" >"$sandbox/credentials.json"
  {
    printf '[Max] Opus 5.5 $1.23\n'
    printf '%s\n' "$row"
    printf '$209.01 of $1000\n'
  } | if [ "$#" -ge 3 ]; then
    STATUSLINE_PAYLOAD="$3" \
      STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      bash -c 'source "$0"; filter_rendered_lines' "$SCRIPT_UNDER_TEST"
  else
    env -u STATUSLINE_PAYLOAD \
      STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      bash -c 'source "$0"; filter_rendered_lines' "$SCRIPT_UNDER_TEST"
  fi
  rm -rf "$sandbox"
}

# visible_text - strips ANSI colors and turns no-break
# spaces into plain ones, leaving what the user reads.
visible_text() {
  sed -E 's/\x1b\[[0-9;]*m//g' | sed $'s/\xc2\xa0/ /g'
}

it_should_show_the_five_hour_figures_as_not_applicable_on_an_account_with_no_five_hour_limit() {
  local actual
  actual="$(filter_three_rows max "$(pacing_row '0.0%' '52m' '34.0%')" "$PACING_ULTRA_PAYLOAD" \
    | sed -n '2p' | visible_text)"
  assert_eq \
    "StatusLinePacingRowFilter > happy > should show 5h n/a in place of the fake 0% bar and timer on an account with no five-hour limit" \
    "5h n/a · 7d 34% $PACING_WEEKLY_BAR in 6d 14hr 52m" "$actual"
}

it_should_keep_the_5h_label_color_when_showing_not_applicable() {
  local actual colored=no
  actual="$(filter_three_rows max "$(pacing_row '0.0%' '52m' '34.0%')" "$PACING_ULTRA_PAYLOAD" | sed -n '2p')"
  case "$actual" in
    *"${PACING_LABEL_COLOR}5h n/a"*) colored=yes ;;
  esac
  assert_eq \
    "StatusLinePacingRowFilter > happy > should print 5h n/a in the 5h label's own color" \
    "yes" "$colored"
}

it_should_leave_the_weekly_segment_byte_for_byte_when_showing_not_applicable() {
  local actual expected_tail untouched=no
  actual="$(filter_three_rows max "$(pacing_row '0.0%' '52m' '34.0%')" "$PACING_ULTRA_PAYLOAD" | sed -n '2p')"
  expected_tail="n/a${PACING_ESC}[39m${PACING_ESC}[0m$PACING_NBSP$(pacing_weekly_segment '34%')"
  case "$actual" in
    *"$expected_tail") untouched=yes ;;
  esac
  assert_eq \
    "StatusLinePacingRowFilter > happy > should leave the 7d segment and the space before its separator byte for byte" \
    "yes" "$untouched"
}

it_should_keep_the_five_hour_figures_on_an_account_with_a_five_hour_limit() {
  local actual
  actual="$(filter_three_rows max "$(pacing_row '42.0%' '52m' '34.0%')" "$PACING_MAX_PAYLOAD" \
    | sed -n '2p' | visible_text)"
  assert_eq \
    "StatusLinePacingRowFilter > happy > should keep the 5h percent, bar and timer on an account with a five-hour limit" \
    "5h 42% $PACING_FIVE_HOUR_BAR in 52m · 7d 34% $PACING_WEEKLY_BAR in 6d 14hr 52m" "$actual"
}

it_should_follow_a_plan_switch_on_the_very_next_render() {
  local sandbox actual
  sandbox="$(fresh_sandbox)"
  printf '{"subscriptionType":"max"}' >"$sandbox/credentials.json"

  # Both renders run in one shell through the same sourced
  # function, so any state left by the Ultra render would
  # leak into the Max one.
  actual="$(
    STATUSLINE_CREDENTIALS_FILE="$sandbox/credentials.json" \
      STATUSLINE_TIER_CACHE="$sandbox/tier-cache" \
      bash -c '
        source "$0"
        printf "%s\n" "$1" | STATUSLINE_PAYLOAD="$2" filter_rendered_lines | sed -n 2p
        printf "%s\n" "$3" | STATUSLINE_PAYLOAD="$4" filter_rendered_lines | sed -n 2p
      ' "$SCRIPT_UNDER_TEST" \
      "$(printf 'tier\n%s' "$(pacing_row '0.0%' '52m' '34.0%')")" "$PACING_ULTRA_PAYLOAD" \
      "$(printf 'tier\n%s' "$(pacing_row '42.0%' '52m' '34.0%')")" "$PACING_MAX_PAYLOAD" \
      | visible_text
  )"
  assert_eq \
    "StatusLinePacingRowFilter > corner > should show 5h n/a on an Ultra render and the real 5h figures on the Max render right after it" \
    "5h n/a · 7d 34% $PACING_WEEKLY_BAR in 6d 14hr 52m
5h 42% $PACING_FIVE_HOUR_BAR in 52m · 7d 34% $PACING_WEEKLY_BAR in 6d 14hr 52m" "$actual"
  rm -rf "$sandbox"
}

it_should_keep_the_five_hour_figures_when_no_payload_reaches_the_filter() {
  local actual
  actual="$(filter_three_rows max "$(pacing_row '0.0%' '52m' '34.0%')" | sed -n '2p' | visible_text)"
  assert_eq \
    "StatusLinePacingRowFilter > failure > should keep the 5h figures unchanged when no statusline payload reaches the filter" \
    "5h 0% $PACING_FIVE_HOUR_BAR in 52m · 7d 34% $PACING_WEEKLY_BAR in 6d 14hr 52m" "$actual"
}

it_should_keep_a_pacing_row_with_no_separator_unchanged() {
  local row actual
  row="$(printf '%s[0m%s%s' "$PACING_ESC" "$PACING_NBSP" "$(pacing_five_hour_segment '0.0%' '52m')")"
  actual="$(filter_three_rows max "$row" "$PACING_ULTRA_PAYLOAD" | sed -n '2p' | visible_text)"
  assert_eq \
    "StatusLinePacingRowFilter > failure > should leave a pacing row with no 5h/7d separator unchanged rather than guess where the 5h figures end" \
    "5h 0% $PACING_FIVE_HOUR_BAR in 52m" "$actual"
}

it_should_still_drop_the_pacing_row_for_an_enterprise_account() {
  local actual
  actual="$(filter_three_rows enterprise "$(pacing_row '0.0%' '52m' '34.0%')" "$PACING_ULTRA_PAYLOAD" \
    | visible_text)"
  assert_eq \
    "StatusLinePacingRowFilter > corner > should still drop the pacing row for an Enterprise account" \
    '[Max] Opus 5.5 $1.23
$209.01 of $1000' "$actual"
}

it_should_show_the_five_hour_figures_as_not_applicable_on_an_account_with_no_five_hour_limit
it_should_keep_the_5h_label_color_when_showing_not_applicable
it_should_leave_the_weekly_segment_byte_for_byte_when_showing_not_applicable
it_should_keep_the_five_hour_figures_on_an_account_with_a_five_hour_limit
it_should_follow_a_plan_switch_on_the_very_next_render
it_should_keep_the_five_hour_figures_when_no_payload_reaches_the_filter
it_should_keep_a_pacing_row_with_no_separator_unchanged
it_should_still_drop_the_pacing_row_for_an_enterprise_account

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]

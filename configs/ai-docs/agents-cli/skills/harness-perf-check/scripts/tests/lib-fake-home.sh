#!/usr/bin/env bash
# lib-fake-home.sh - Shared fake-$HOME builder, sourced by
# the check.sh suites in this directory.
#
# check.sh always audits $HOME/.claude/agents, so a bare
# checkout with no installed ~/.claude, or an unrelated edit
# in the live agents dir, would flip these suites' own
# assertions for reasons unrelated to the gate under test.
#
# Sourced, not run: the caller keeps its own `set -uo
# pipefail`; pass HOME="$FAKE_HOME" only on each check.sh
# call below, never exported.
_LIB_FAKE_HOME_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
_LIB_FAKE_HOME_SKILLS_DIR="$(cd "$_LIB_FAKE_HOME_DIR/../../.." && pwd)"

FAKE_HOME=$(mktemp -d)
mkdir -p "$FAKE_HOME/.claude/agents" "$FAKE_HOME/.claude/skills" "$FAKE_HOME/.claude/scripts"
ln -s "$_LIB_FAKE_HOME_SKILLS_DIR/../tools" "$FAKE_HOME/.claude/tools"
for helper in check-agent-contract.sh check-doc-format.py check-skill-boundaries.py; do
    ln -s "$_LIB_FAKE_HOME_SKILLS_DIR/../scripts/$helper" "$FAKE_HOME/.claude/scripts/$helper"
done
trap 'rm -rf "$FAKE_HOME"' EXIT

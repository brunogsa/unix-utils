#!/usr/bin/env bash
# Plain-bash test file for check-reviewer-writes.sh.
#
# Usage:
#   bash test-check-reviewer-writes.sh
#
# Exits 0 when every assertion passes, non-zero otherwise.

set -uo pipefail

script_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT="$script_dir/check-reviewer-writes.sh"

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

# run_hook - feeds a Write payload for one path and the
# session cwd; prints the exit code and whether the output
# auto-approves.
run_hook() {
  local path="$1" cwd="${2:-/work/repo}" output code
  output=$(printf '{"cwd":"%s","tool_input":{"file_path":"%s"}}' "$cwd" "$path" | bash "$SCRIPT" 2>/dev/null)
  code=$?
  if [[ "$output" == *'"permissionDecision":"allow"'* ]]; then
    printf '%s allow' "$code"
  else
    printf '%s no-allow' "$code"
  fi
}

assert_eq "allows the inferred layer map written to the working directory" \
  "0 allow" "$(run_hook "/work/repo/layers_inferred_2026-11-16_01-19.yaml")"

assert_eq "blocks the inferred layer map under a CI workflow directory" \
  "2 no-allow" "$(run_hook "/work/repo/.github/workflows/layers_inferred_x.yaml")"

assert_eq "blocks the inferred layer map reached through a parent-directory hop" \
  "2 no-allow" "$(run_hook "/work/repo/sub/../layers_inferred_x.yaml")"

assert_eq "blocks the inferred layer map in a directory other than the working one" \
  "2 no-allow" "$(run_hook "/work/other/layers_inferred_x.yaml")"

assert_eq "allows a bare relative inferred layer map name" \
  "0 allow" "$(run_hook "layers_inferred_x.yaml")"

assert_eq "blocks a relative inferred layer map name that has a slash" \
  "2 no-allow" "$(run_hook "sub/layers_inferred_x.yaml")"

assert_eq "still allows a verdict markdown file" \
  "0 allow" "$(run_hook "/work/repo/verdict_metrics_2026-11-16_01-19.md")"

assert_eq "still allows scratch under /tmp" \
  "0 allow" "$(run_hook "/tmp/auto-review.abc123/wave2.json")"

assert_eq "blocks an unrelated yaml name in the working directory" \
  "2 no-allow" "$(run_hook "/work/repo/config.yaml")"

assert_eq "blocks a layers_inferred name with a non-yaml extension" \
  "2 no-allow" "$(run_hook "/work/repo/layers_inferred_2026-11-16.sh")"

assert_eq "blocks a write whose path is missing" \
  "2 no-allow" "$(run_hook "")"

assert_eq "allows a verdict file at the working directory top level" \
  "0 allow" "$(run_hook "/work/repo/verdict_x.md")"

assert_eq "allows a bare relative verdict file name" \
  "0 allow" "$(run_hook "verdict_x.html")"

assert_eq "blocks a verdict file under a CI workflow directory" \
  "2 no-allow" "$(run_hook "/work/repo/.github/verdict_x.md")"

assert_eq "blocks a relative verdict file name that has a slash" \
  "2 no-allow" "$(run_hook "sub/verdict_x.md")"

assert_eq "blocks a verdict file in a directory other than the working one" \
  "2 no-allow" "$(run_hook "/work/other/verdict_x.md")"

assert_eq "blocks a verdict file reached through a parent-directory hop" \
  "2 no-allow" "$(run_hook "/work/repo/sub/../verdict_x.md")"

# A reviewer dispatched from a subdirectory is told to save
# its verdict "in the repo path", so the repo root is a
# second allowed spot. The fixture is a real git repo, since
# the hook asks git where the root is.
repo_root="$(mktemp -d)"
trap 'rm -rf "$repo_root"' EXIT
git -C "$repo_root" init -q
mkdir -p "$repo_root/sub/dir" "$repo_root/other"
non_repo_root="$(mktemp -d)"
worktree_parent="$(mktemp -d)"
unrelated_repo_root="$(mktemp -d)"
trap 'rm -rf "$repo_root" "$non_repo_root" "$worktree_parent" "$unrelated_repo_root"' EXIT
mkdir -p "$non_repo_root/sub"

assert_eq "allows a verdict file at the repo root when the working directory is a subdirectory" \
  "0 allow" "$(run_hook "$repo_root/verdict_x.md" "$repo_root/sub/dir")"

assert_eq "allows an html verdict file at the repo root when the working directory is a subdirectory" \
  "0 allow" "$(run_hook "$repo_root/verdict_x.html" "$repo_root/sub/dir")"

assert_eq "blocks a verdict file in a repo directory that is neither the root nor the working one" \
  "2 no-allow" "$(run_hook "$repo_root/other/verdict_x.md" "$repo_root/sub/dir")"

assert_eq "blocks a repo-root verdict file reached through a parent-directory hop" \
  "2 no-allow" "$(run_hook "$repo_root/sub/dir/../../verdict_x.md" "$repo_root/sub/dir")"

assert_eq "blocks an inferred layer map at the repo root when the working directory is a subdirectory" \
  "2 no-allow" "$(run_hook "$repo_root/layers_inferred_x.yaml" "$repo_root/sub/dir")"

assert_eq "blocks a non-verdict file at the repo root when the working directory is a subdirectory" \
  "2 no-allow" "$(run_hook "$repo_root/config.md" "$repo_root/sub/dir")"

assert_eq "blocks a verdict file one level up when the working directory is outside any git repo" \
  "2 no-allow" "$(run_hook "$non_repo_root/verdict_x.md" "$non_repo_root/sub")"

# A quality-gate run reviews a branch checked out in a sibling
# worktree of the session's repo, and its judge annotates the
# verdict at that worktree's top level.
#
# The worktree sits under its own mktemp dir, whose unresolved
# /var path checks that the hook compares directories
# physically.
git -C "$repo_root" -c user.name=fixture -c user.email=fixture@example.com \
  -c commit.gpgsign=false commit -q --allow-empty -m "fixture base"
git -C "$repo_root" worktree add -q "$worktree_parent/sibling"
mkdir -p "$worktree_parent/sibling/core"
git -C "$unrelated_repo_root" init -q

assert_eq "allows a verdict file at the top level of a sibling worktree of the working directory's repo" \
  "0 allow" "$(run_hook "$worktree_parent/sibling/verdict_x.md" "$repo_root")"

assert_eq "allows an html verdict file at the top level of a sibling worktree of the working directory's repo" \
  "0 allow" "$(run_hook "$worktree_parent/sibling/verdict_x.html" "$repo_root")"

assert_eq "allows a verdict file at the main checkout's top level when the working directory is a linked worktree" \
  "0 allow" "$(run_hook "$repo_root/verdict_x.md" "$worktree_parent/sibling")"

assert_eq "blocks a verdict file in a subdirectory of a sibling worktree" \
  "2 no-allow" "$(run_hook "$worktree_parent/sibling/core/verdict_x.md" "$repo_root")"

assert_eq "blocks a sibling-worktree verdict file reached through a parent-directory hop" \
  "2 no-allow" "$(run_hook "$worktree_parent/sibling/core/../verdict_x.md" "$repo_root")"

assert_eq "blocks a verdict file at the top level of a git repo unrelated to the working directory's repo" \
  "2 no-allow" "$(run_hook "$unrelated_repo_root/verdict_x.md" "$repo_root")"

assert_eq "blocks a non-verdict file at the top level of a sibling worktree" \
  "2 no-allow" "$(run_hook "$worktree_parent/sibling/config.md" "$repo_root")"

assert_eq "blocks an inferred layer map at the top level of a sibling worktree" \
  "2 no-allow" "$(run_hook "$worktree_parent/sibling/layers_inferred_x.yaml" "$repo_root")"

# run_bash- feeds a Bash payload with one command and the
# session cwd; prints the exit code.
run_bash() {
  local command="$1" cwd="${2:-/work/repo}" code
  jq -n --arg c "$cwd" --arg m "$command" \
    '{cwd:$c,tool_name:"Bash",tool_input:{command:$m}}' \
    | bash "$SCRIPT" >/dev/null 2>&1
  code=$?
  printf '%s' "$code"
}

assert_eq "blocks a Bash redirect into a repo source file" \
  "2" "$(run_bash 'echo x > src/a.py')"

assert_eq "blocks a Bash append redirect into a repo file" \
  "2" "$(run_bash 'git diff >> /work/repo/notes.txt')"

assert_eq "blocks tee into a repo file" \
  "2" "$(run_bash 'echo x | tee src/a.py')"

assert_eq "blocks an in-place sed edit" \
  "2" "$(run_bash 'sed -i s/a/b/ src/a.py')"

assert_eq "blocks a redirect that traverses out of /tmp" \
  "2" "$(run_bash 'echo x > /tmp/../work/repo/a.py')"

assert_eq "allows a Bash redirect into the /tmp run directory" \
  "0" "$(run_bash 'git diff > /tmp/auto-review.abc123/d.txt')"

assert_eq "allows tee into the /tmp run directory" \
  "0" "$(run_bash 'git diff | tee /tmp/auto-review.abc123/d.txt')"

# Bash splits tee's arguments on a tab as well as a space, so
# a repo file glued to another word by a tab is still a target.
tab_tee_writes=($'echo x | tee /tmp/x\tsrc/a.py'
  $'echo x | tee -a\tsrc/a.py')
allowed_tab_tee=""
for c in "${tab_tee_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_tab_tee="$allowed_tab_tee [$(printf '%q' "$c")]"
done
assert_eq "blocks tee into a repo file separated from the word before it by a tab" \
  "" "$allowed_tab_tee"

assert_eq "allows tee into two /tmp files separated by a tab" \
  "0" "$(run_bash $'echo x | tee /tmp/a\t/tmp/b')"

# The shell runs tee whether it is named bare, by a path, after
# a backslash or as the first word of a subshell.
prefixed_tee_writes=('echo x | /usr/bin/tee src/a.py'
  'echo x | ./tee src/a.py' 'echo x | \tee src/a.py'
  'echo x | (tee src/a.py)')
allowed_prefixed_tee=""
for c in "${prefixed_tee_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_prefixed_tee="$allowed_prefixed_tee [$c]"
done
assert_eq "blocks tee into a repo file when tee is named by a path, a backslash or a subshell" \
  "" "$allowed_prefixed_tee"

assert_eq "blocks an in-place sed edit when sed is named by its path" \
  "2" "$(run_bash '/usr/bin/sed -i s/a/b/ src/a.py')"

assert_eq "allows tee named by its path into a /tmp file" \
  "0" "$(run_bash 'echo x | /usr/bin/tee /tmp/x')"

# Bash drops a backslash inside an unquoted word, so `t\ee`
# runs tee and `se\d` runs sed.
escaped_word_writes=('echo x | t\ee src/a.py'
  'se\d -i s/a/b/ src/a.py' 'echo x | \t\ee src/a.py'
  'echo x | /usr/bin/t\ee src/a.py')
allowed_escaped_word=""
for c in "${escaped_word_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_escaped_word="$allowed_escaped_word [$c]"
done
assert_eq "blocks tee or sed -i into a repo file when a backslash sits inside the command name" \
  "" "$allowed_escaped_word"

escaped_flag_writes=('sed -\i s/a/b/ src/a.py'
  's\ed --in-plac\e s/a/b/ src/a.py')
allowed_escaped_flag=""
for c in "${escaped_flag_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_escaped_flag="$allowed_escaped_flag [$c]"
done
assert_eq "blocks an in-place sed edit when a backslash sits inside its in-place flag" \
  "" "$allowed_escaped_flag"

# Bash drops a backslash-newline outside single quotes before
# it splits words, so `te\<newline>e` runs tee.
joined_word_writes=($'echo x | te\\\ne src/a.py'
  $'echo x | "te\\\ne" src/a.py' $'sed -\\\ni s/a/b/ src/a.py'
  $'s\\\ned -i s/a/b/ src/a.py' $'echo x >\\\nsrc/a.py')
allowed_joined_word=""
for c in "${joined_word_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_joined_word="$allowed_joined_word [$(printf '%q' "$c")]"
done
assert_eq "blocks tee, sed -i or a redirect into a repo file when a backslash-newline splits the word" \
  "" "$allowed_joined_word"

# Inside single quotes a backslash-newline is literal text, so
# the quote is still open at a line break.
assert_eq "blocks a write whose single-quoted text holds a backslash before a line break" \
  "2" "$(run_bash $'echo \'x\\\n\' > /tmp/y')"

# A comment ends at the line break and a backslash inside it
# is literal, so bash runs the next line as its own command.
commented_line_writes=($'echo ok #x\\\ntee src/a.py'
  $'echo ok #x\\\nsed -i s/a/b/ src/a.py'
  $'echo ok # note\\\necho x > src/a.py')
allowed_commented_line=""
for c in "${commented_line_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_commented_line="$allowed_commented_line [$(printf '%q' "$c")]"
done
assert_eq "blocks a write on the line after a comment that ends in a backslash" \
  "" "$allowed_commented_line"

# GNU sed takes any unambiguous prefix of a long option, so
# `--i`, `--in` and `--in-pl` all mean --in-place.
prefixed_flag_writes=('gsed --in-pl s/a/b/ src/a.py'
  'sed --in s/a/b/ src/a.py' 'sed --i s/a/b/ src/a.py'
  'sed --i=.bak s/a/b/ src/a.py')
allowed_prefixed_flag=""
for c in "${prefixed_flag_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_prefixed_flag="$allowed_prefixed_flag [$c]"
done
assert_eq "blocks an in-place sed edit spelled as a shortened --in-place option" \
  "" "$allowed_prefixed_flag"

# GNU sed reads options after its file operands too, and a
# shell operator ends the option word with no blank.
operator_flag_writes=('sed s/a/b/ src/a.py --in-place&'
  'sed s/a/b/ src/a.py --i;' 'sed s/a/b/ src/a.py --i|cat'
  '(sed s/a/b/ src/a.py --i)' 'sed s/a/b/ src/a.py --i>/dev/null'
  'sed s/a/b/ src/a.py --i</dev/null')
allowed_operator_flag=""
for c in "${operator_flag_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_operator_flag="$allowed_operator_flag [$c]"
done
assert_eq "blocks an in-place sed edit whose --in-place option ends at a shell operator" \
  "" "$allowed_operator_flag"

# sed writes a file through its w and W commands and the s
# command's w flag, and runs a shell command through its e
# command and the s command's e flag, with no -i at all.
script_writes=('sed -n s/a/b/w\ src/a.py f'
  "sed -n 's/a/b/w src/a.py' f" "sed -n 'w src/a.py' f"
  "sed -n '1W src/a.py' f" "sed '1e touch src/a.py' f"
  "sed 's/x/touch src.py/e' f" "sed -n -e p -e 'w src/a.py' f"
  'sed -n -f script.sed f' "sed -n '/A\\/p'\\/'w src/p' f")
allowed_script_write=""
for c in "${script_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_script_write="$allowed_script_write [$c]"
done
assert_eq "blocks a sed script that writes a file or runs a command, or that the hook cannot read" \
  "" "$allowed_script_write"

read_only_sed=('sed -n 1,5p f' "sed -n '/x/p' f"
  'sed --posix -n 1p f' 'sed --silent 1p f' 'sed --debug -n 1p f'
  "git diff | sed -n '1,200p'" "sed '/^\$/d' f" "sed 's/^/  /' f"
  "sed --sandbox -n 'w src/a.py' f")
denied_read_only_sed=""
for c in "${read_only_sed[@]}"; do
  [ "$(run_bash "$c")" = "0" ] \
    || denied_read_only_sed="$denied_read_only_sed [$c]"
done
assert_eq "allows a sed call that only prints or substitutes to stdout, and any sed call opened with --sandbox" \
  "" "$denied_read_only_sed"

# A quoted backslash stays in the path, so this writes the
# repo-relative `\/tmp/x`, never /tmp/x.
assert_eq "blocks tee into a repo path that starts with a quoted backslash before /tmp" \
  "2" "$(run_bash "echo x | tee '\\'/tmp/x")"

escaped_reads=("grep -n 'a\\.b' f" "printf 'a\\n'"
  'echo x > /tmp/ok.txt' "grep 'a\\.b' f | tee /tmp/x"
  'echo x | \tee /tmp/x')
denied_escaped_reads=""
for c in "${escaped_reads[@]}"; do
  [ "$(run_bash "$c")" = "0" ] \
    || denied_escaped_reads="$denied_escaped_reads [$c]"
done
assert_eq "allows escaped grep patterns, a printf escape, a leading-backslash tee and /tmp writes" \
  "" "$denied_escaped_reads"

assert_eq "allows a plain grep" \
  "0" "$(run_bash 'grep -rn foo src')"

assert_eq "allows stderr merged into stdout and discarded output" \
  "0" "$(run_bash 'git log 2>&1 >/dev/null')"

assert_eq "allows a quoted angle bracket that is not a redirect" \
  "0" "$(run_bash 'grep "a > b" src/a.py')"

assert_eq "blocks a verdict redirect in Bash even at the working directory top level" \
  "2" "$(run_bash 'echo done > /work/repo/verdict_x.md')"

assert_eq "blocks a verdict redirect that follows a cd into a source directory" \
  "2" "$(run_bash 'cd src && echo x > verdict_a.md')"

assert_eq "blocks an inferred layer map redirect in Bash" \
  "2" "$(run_bash 'echo x > layers_inferred_a.yaml')"

assert_eq "blocks a clobber redirect into repo source" \
  "2" "$(run_bash 'echo x >| src/a.py')"

assert_eq "blocks an stdout-and-stderr redirect into repo source" \
  "2" "$(run_bash 'echo x &> src/a.py')"

assert_eq "blocks an stdout-and-stderr append redirect into repo source" \
  "2" "$(run_bash 'echo x &>> src/a.py')"

assert_eq "allows a clobber redirect into /tmp" \
  "0" "$(run_bash 'echo x >| /tmp/a.txt')"

assert_eq "allows an stdout-and-stderr redirect into /tmp" \
  "0" "$(run_bash 'echo x &> /tmp/a.txt')"

assert_eq "blocks a redirect with no target" \
  "2" "$(run_bash 'echo x >')"

assert_eq "blocks a redirect whose target is missing before a pipe" \
  "2" "$(run_bash 'echo x > | cat')"

assert_eq "blocks a verdict redirect in a subdirectory" \
  "2" "$(run_bash 'echo done > .github/verdict_x.md')"

# run_bash_output - like run_bash, but prints the exit code and
# whether stdout carried any approval output.
run_bash_output() {
  local command="$1" output code
  output=$(jq -n --arg c "/work/repo" --arg m "$command" \
    '{cwd:$c,tool_name:"Bash",tool_input:{command:$m}}' \
    | bash "$SCRIPT" 2>/dev/null)
  code=$?
  if [ -z "$output" ]; then printf '%s no-output' "$code"; else printf '%s output' "$code"; fi
}

assert_eq "allows a quoted redirect target with a space under /tmp" \
  "0" "$(run_bash 'echo x > "/tmp/a b.txt"')"

assert_eq "allows tee into a quoted /tmp path with a space" \
  "0" "$(run_bash 'cat a | tee "/tmp/x y"')"

assert_eq "blocks a quoted redirect target that is repo source" \
  "2" "$(run_bash 'echo x > "src/a.py"')"

assert_eq "blocks a quoted /tmp target with a space that hops out of /tmp" \
  "2" "$(run_bash 'echo x > "/tmp/a b/../../x"')"

assert_eq "passes a quoted angle bracket in grep with no output" \
  "0 no-output" "$(run_bash_output 'grep "a > b" src/a.py')"

assert_eq "passes a quoted angle bracket in a git log format with no output" \
  "0 no-output" "$(run_bash_output 'git log --format="%h > x"')"

assert_eq "passes a quoted work_dir variable redirect target with no output" \
  "0 no-output" "$(run_bash_output 'git diff > "$work_dir/diff.txt"')"

assert_eq "passes an unquoted variable redirect target with no output" \
  "0 no-output" "$(run_bash_output 'python3 x.py > $RUN_DIR/out.md')"

assert_eq "passes a braced variable redirect target with no output" \
  "0 no-output" "$(run_bash_output 'echo x > ${RUN_DIR}/x')"

assert_eq "blocks a bare variable that is not a known mktemp scratch dir" \
  "2" "$(run_bash 'echo x > "$f"')"

assert_eq "blocks a literal repo source redirect target" \
  "2" "$(run_bash 'echo x > src/a.py')"

assert_eq "blocks a literal append redirect into README.md" \
  "2" "$(run_bash 'echo x >> README.md')"

# A variable the hook cannot prove is a /tmp scratch dir may
# point anywhere, so only the pipelines' mktemp dirs pass.
assert_eq "blocks a redirect into the home directory variable" \
  "2" "$(run_bash 'echo x > $HOME/x')"

assert_eq "blocks a braced working-directory variable redirect into source" \
  "2" "$(run_bash 'echo x > ${PWD}/src/a.py')"

assert_eq "blocks a quoted previous-directory variable redirect" \
  "2" "$(run_bash 'echo x > "$OLDPWD/README.md"')"

assert_eq "blocks tee into an unknown variable directory" \
  "2" "$(run_bash 'echo x | tee $X/a')"

assert_eq "blocks an ANSI-C quoted redirect target" \
  "2" "$(run_bash "echo x > \$'foo'")"

assert_eq "blocks a locale-quoted redirect target" \
  "2" "$(run_bash 'echo x > $"foo"')"

assert_eq "blocks a command substitution inside a scratch dir target" \
  "2" "$(run_bash 'echo x > "$work_dir/`id`"')"

assert_eq "blocks a redirect into a home-relative tilde path" \
  "2" "$(run_bash 'echo x > ~/x')"

assert_eq "allows tee into the quoted auto-review scratch dir" \
  "0" "$(run_bash 'git diff | tee "$work_dir/d.txt"')"

assert_eq "allows an append redirect into the braced quality-gate run dir" \
  "0" "$(run_bash 'echo x >> "${RUN_DIR}/x.md"')"

assert_eq "blocks a scratch dir target that hops out with a parent-directory step" \
  "2" "$(run_bash 'echo x > $work_dir/../src/a.py')"

assert_eq "blocks a variable whose name only starts with a scratch dir name" \
  "2" "$(run_bash 'echo x > $work_dir2/x')"

assert_eq "blocks a braced scratch dir name glued to more text" \
  "2" "$(run_bash 'echo x > ${work_dir}x')"

assert_eq "allows stderr discarded to /dev/null" \
  "0" "$(run_bash 'echo x 2>/dev/null')"

assert_eq "blocks a quoted /tmp target that hops out to /etc" \
  "2" "$(run_bash 'echo x > "/tmp/a/../../etc/x"')"

# A quote can sit anywhere inside a target word, so a parent
# step hidden in a quoted part must still be denied.
assert_eq "blocks a scratch dir target whose double-quoted part hops out to source" \
  "2" "$(run_bash 'echo x > $work_dir/"../../src/a.py"')"

assert_eq "blocks a /tmp target whose double-quoted part hops out to /etc" \
  "2" "$(run_bash 'echo x > /tmp/"../../etc/x"')"

assert_eq "blocks a /tmp target whose single-quoted part is a parent step" \
  "2" "$(run_bash "echo x > /tmp/'..'/x")"

assert_eq "blocks a /tmp target whose parent step is split across a quote" \
  "2" "$(run_bash 'echo x > /tmp/."."/x')"

assert_eq "blocks a /tmp target whose parent step is split by an empty quote" \
  "2" "$(run_bash "echo x > /tmp/.''./x")"

assert_eq "blocks tee into a quoted /tmp prefix followed by an unquoted hop out" \
  "2" "$(run_bash 'echo x | tee "/tmp/a/"../../x')"

assert_eq "blocks a /tmp target whose parent step is ANSI-C quoted" \
  "2" "$(run_bash "echo x > /tmp/\$'..'/x")"

assert_eq "blocks a /tmp target whose parent step hides a backslash escape" \
  "2" "$(run_bash 'echo x > /tmp/.\./x')"

# A redirect after a quoted string ending in `>` is still a
# redirect, and a single-quoted `$` is a literal dollar sign.
assert_eq "blocks a repo source redirect that follows a quoted angle bracket" \
  "2" "$(run_bash 'echo "a >" > "src/x"')"

assert_eq "blocks a single-quoted scratch dir name, which is a literal directory" \
  "2" "$(run_bash "echo x > '\$work_dir'/x")"

# A lone `"$"` is a literal dollar sign, and a quote inside a
# name ends that name, so neither target is the scratch dir.
lone_dollar_writes=('echo x > "$"work_dir/x' 'echo x > "$"{RUN_DIR}/x'
  'echo x | tee "$"work_dir/x' 'echo x > $work_"dir"/x'
  'echo x > "$work"_dir/x' "echo x > \$RUN_''DIR/x")
allowed_lone_dollar=""
for c in "${lone_dollar_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_lone_dollar="$allowed_lone_dollar [$c]"
done
assert_eq "blocks a scratch dir name split by a quote or written after a lone double-quoted dollar sign" \
  "" "$allowed_lone_dollar"

# `..` inside a file name is not a parent step, but only a
# plain literal name can show that before the shell runs.
assert_eq "allows a quoted scratch dir file whose name holds two dots" \
  "0" "$(run_bash 'echo x > "$work_dir/a..b.txt"')"

assert_eq "allows a /tmp target with a quoted part holding a space" \
  "0" "$(run_bash 'echo x > /tmp/"x y".txt')"

assert_eq "blocks a /tmp segment that starts with two dots then a variable" \
  "2" "$(run_bash 'echo x > /tmp/..$E/x')"

assert_eq "blocks a /tmp segment that starts with two dots then a glob" \
  "2" "$(run_bash 'echo x > /tmp/..*/x')"

assert_eq "allows a /tmp redirect with stderr merged into it" \
  "0" "$(run_bash 'git diff > /tmp/x.txt 2>&1')"

# `>&word` duplicates a descriptor only when the word is a
# number or `-`; any other word, digits first or not, is a
# file the shell writes.
fd_word_writes=('echo x >&2src' 'echo x 2>&1src' 'echo x >&2-x'
  'echo x >&2"src"')
allowed_fd_word=""
for c in "${fd_word_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_fd_word="$allowed_fd_word [$c]"
done
assert_eq "blocks a redirect into a file whose name starts with digits after the descriptor-duplication form" \
  "" "$allowed_fd_word"

fd_dups=('echo x >&2' 'echo x >&2; ls' 'echo x 2>&1|cat'
  'echo x 2>&1&& ls' 'exec 3>&-' 'echo x 1>&2-')
denied_fd_dup=""
for c in "${fd_dups[@]}"; do
  [ "$(run_bash "$c")" = "0" ] \
    || denied_fd_dup="$denied_fd_dup [$c]"
done
assert_eq "allows a descriptor duplication or close ending at a blank, the end or a shell operator" \
  "" "$denied_fd_dup"

# A target holding an expansion or glob character becomes a
# path only when the shell runs, so it is denied even with no
# parent step in sight.
expanding_targets=('/tmp/a$P' '/tmp/a`id`' '/tmp/a*' '/tmp/a?'
  '/tmp/[ab]' '/tmp/{a,b}' '/tmp/~a')
allowed_expanding=""
for t in "${expanding_targets[@]}"; do
  [ "$(run_bash "echo x > $t")" = "2" ] \
    || allowed_expanding="$allowed_expanding $t"
done
assert_eq "blocks a /tmp target holding a variable, command substitution, glob, brace or tilde" \
  "" "$allowed_expanding"

assert_eq "blocks a scratch dir target holding a glob" \
  "2" "$(run_bash 'echo x > $work_dir/*.json')"

assert_eq "blocks a /tmp target holding an extended glob that can spell a parent step" \
  "2" "$(run_bash 'echo x > /tmp/@(..)/x')"

# Escapes and nested quotes can pair a quote differently from
# the hook's reading, so a command that writes is denied when
# it holds either.
assert_eq "blocks a write in a command holding an ANSI-C quoted string" \
  "2" "$(run_bash "echo \$'\\x41' > /tmp/x.txt")"

assert_eq "blocks a write in a command holding a command substitution inside double quotes" \
  "2" "$(run_bash 'echo "$(id)" > /tmp/x.txt')"

assert_eq "blocks a write in a command holding a backtick substitution inside double quotes" \
  "2" "$(run_bash 'echo "`id`" > /tmp/x.txt')"

# A quote the hook cannot pair on its own line may be paired
# with the wrong partner, hiding a redirect between the two.
assert_eq "blocks a write after a comment holding an apostrophe" \
  "2" "$(run_bash $'# don\'t\necho x > src/a.py')"

assert_eq "blocks a write in a command whose quote stays open across a line break" \
  "2" "$(run_bash $'echo \'a\nb\' > /tmp/x.txt')"

assert_eq "blocks a write in a command whose quote is never closed" \
  "2" "$(run_bash "echo x > /tmp/x.txt '")"

# Bash reads a carriage return, vertical tab, form feed or a
# Unicode space as part of a word, while the hook may end a
# target word there, so a parent step after one goes unseen.
odd_blank_writes=($'echo x > /tmp/a\r/../../src/a.py'
  $'echo x > /tmp/a\v/../../src/a.py'
  $'echo x > /tmp/a\f/../../src/a.py'
  $'echo x > /tmp/a\xe3\x80\x80/../../src/a.py' $'echo x >&2\rsrc')
allowed_odd_blank=""
for c in "${odd_blank_writes[@]}"; do
  [ "$(run_bash "$c")" = "2" ] \
    || allowed_odd_blank="$allowed_odd_blank [$(printf '%q' "$c")]"
done
assert_eq "blocks a write in a command holding a blank other than space, tab or newline" \
  "" "$allowed_odd_blank"

assert_eq "blocks a write in a command holding a heredoc" \
  "2" "$(run_bash $'cat <<EOF > /tmp/x.txt\nhello\nEOF')"

# Every redirect or tee line in the review pipeline's own
# references must pass the hook, or the pipeline breaks on its
# first scratch write. Lines are derived by grep at test time:
# fenced code lines plus inline code spans.
pipeline_dir="$script_dir/../skills/code-review-pipeline"
pipeline_files=(
  "$pipeline_dir/SKILL.md"
  "$pipeline_dir/references/wave1-context-prep.md"
  "$pipeline_dir/references/wave2-fan-out.md"
  "$pipeline_dir/references/wave5-emit-github.md"
  "$pipeline_dir/references/wave1-repo-wide-checks.md"
)
redirect_line_regex='(^|[[:space:]0-9])>>?[[:space:]]*["$]|(^|[|;&[:space:]])tee[[:space:]]'
pipeline_lines=$(for f in "${pipeline_files[@]}"; do
  awk '/^[[:space:]]*```/{inside=!inside; next} inside' "$f"
  grep -o '`[^`]*`' "$f" | tr -d '`'
done | grep -E "$redirect_line_regex" | sed -E 's/<[a-z_ -]+>//g')

line_count=0
denied_lines=""
while IFS= read -r line; do
  [ -z "$line" ] && continue
  line_count=$((line_count + 1))
  [ "$(run_bash "$line")" = "0" ] || denied_lines="$denied_lines
$line"
done <<< "$pipeline_lines"

assert_eq "denies none of the review pipeline's own redirect and tee lines" \
  "" "$denied_lines"

assert_eq "finds at least 10 redirect or tee lines in the pipeline references" \
  "yes" "$([ "$line_count" -ge 10 ] && echo yes || echo "no ($line_count)")"

printf '\n%d passed, %d failed\n' "$pass_count" "$fail_count"
[ "$fail_count" -eq 0 ]

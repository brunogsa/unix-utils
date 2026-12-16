"""Tests for check-reviewer-writes.py, the PreToolUse guard that
keeps every reviewer agent read-only.

Each test feeds the guard a fake Write, Edit or Bash payload on
stdin, the way Claude Code and Codex do, and reads the verdict
from the exit code and output: 0 with an allow decision
auto-approves, 0 with no output leaves the normal permission
flow to decide, 2 blocks. No test performs the write.

Usage:
  ./run-tests.py <this file>
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables

HOOKS_DIR = Path(__file__).resolve().parent.parent
GUARD = HOOKS_DIR / "check-reviewer-writes.py"
SHIM = HOOKS_DIR / "check-reviewer-writes.sh"
ALLOWED = 0
BLOCKED = 2
SESSION_CWD = "/work/repo"
HOOK_SCRATCH_ROOTS = ("/tmp/", "/private/tmp/")
SCRATCH_FREE_TEMP_ROOT = "/dev/shm"
WRITE_TARGET_DENIAL = (
    "Blocked: this reviewer may write only verdict_*.md or verdict_*.html at the top level of a git worktree "
    "of this repo, verdict_*.md, verdict_*.html or layers_inferred_*.yaml in the working directory, or scratch "
    "under /tmp (attempted: {})\n"
)
BASH_TARGET_DENIAL = "Blocked: this reviewer's Bash may write only to /dev/null or scratch under /tmp (attempted: {})\n"
UNREADABLE_QUOTING_DENIAL = (
    "Blocked: this reviewer's Bash command writes and holds quoting the hook cannot read safely (an ANSI-C quote, "
    "a substitution inside double quotes, a quote left open at a line break or the end, a heredoc, or a blank "
    "other than space, tab or newline); write with a plain one-line command instead\n"
)
ESCAPED_TEE_DENIAL = "Blocked: this reviewer's Bash names tee with a backslash inside the name; spell tee plainly\n"
SED_IN_PLACE_DENIAL = "Blocked: this reviewer may not edit files in place with sed -i\n"
SED_SCRIPT_DENIAL = (
    "Blocked: this reviewer's sed call may write a file or run a command (a w, W or e command or flag, a script "
    "file, or a script or option the hook does not read); print with a plain sed such as sed -n 1,5p file, or "
    "spell a search for the word sed as [s]ed\n"
)


def private_env(home):
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})


def write_payload(path, cwd=SESSION_CWD, *, codex=False):
    payload = {"cwd": cwd, "tool_name": "Write", "tool_input": {"file_path": path, "content": "# Verdict\n"}}
    if codex:
        payload["turn_id"] = "019a3f2e-turn-7"
    return json.dumps(payload)


def bash_payload(command, cwd=SESSION_CWD, *, codex=False):
    payload = {"cwd": cwd, "tool_name": "Bash", "tool_input": {"command": command}}
    if codex:
        payload["turn_id"] = "019a3f2e-turn-7"
    return json.dumps(payload)


def run_raw(stdin, cwd, home, argv=None, *, pwd=None):
    env = private_env(home)
    if pwd is not None:
        env["PWD"] = str(pwd)
    return subprocess.run(
        argv or [sys.executable, str(GUARD)],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=str(cwd),
        env=env,
    )


def allow_reason(result):
    assert result.stdout, f"expected an allow decision on stdout, got exit {result.returncode}: {result.stderr}"
    output = json.loads(result.stdout)["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == "allow"
    return output["permissionDecisionReason"]


def git(repo, *args):
    subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True)


def init_repo(repo):
    git(repo, "init", "-q")
    git(repo, "config", "user.name", "Ana Souza")
    git(repo, "config", "user.email", "ana.souza@example.com")
    git(repo, "config", "commit.gpgsign", "false")


@pytest.fixture
def home(tmp_path):
    path = tmp_path / "home"
    path.mkdir()
    return path


@pytest.fixture
def guard(tmp_path, home):
    def run(stdin):
        return run_raw(stdin, tmp_path, home)
    return run


class TestWriteToolTargets:
    @pytest.mark.parametrize("path", [
        "/work/repo/layers_inferred_2026-11-16_01-19.yaml",
        "layers_inferred_x.yaml",
        "/work/repo/verdict_metrics_2026-11-16_01-19.md",
        "/work/repo/verdict_x.md",
        "verdict_x.html",
        "/tmp/auto-review.abc123/wave2.json",
        "/tmp/agent-cli/codex/run/scratchpad/quality-gate/verdict_correctness-review.md",
        "/private/tmp/agent-cli/codex/run/scratchpad/quality-gate/merged-findings.md",
    ])
    def test_auto_approves_a_verdict_layer_map_or_scratch_write_in_the_working_directory_or_under_tmp(
            self, guard, path):
        result = guard(write_payload(path))

        assert result.returncode == ALLOWED
        assert allow_reason(result)

    @pytest.mark.parametrize("path", [
        "/work/repo/.github/workflows/layers_inferred_x.yaml",
        "/work/repo/sub/../layers_inferred_x.yaml",
        "/work/other/layers_inferred_x.yaml",
        "sub/layers_inferred_x.yaml",
        "/work/repo/merged-findings.md",
        "/work/repo/context.json",
        "/work/repo/config.yaml",
        "/work/repo/layers_inferred_2026-11-16.sh",
        "/work/repo/.github/verdict_x.md",
        "sub/verdict_x.md",
        "/work/other/verdict_x.md",
        "/work/repo/sub/../verdict_x.md",
        "/tmp/../work/repo/src/a.py",
    ])
    def test_blocks_a_write_outside_the_verdict_layer_map_and_scratch_spots(self, guard, path):
        result = guard(write_payload(path))

        assert result.returncode == BLOCKED
        assert result.stderr == WRITE_TARGET_DENIAL.format(path)
        assert result.stdout == ""

    def test_names_the_verdict_file_when_auto_approving_it(self, guard):
        result = guard(write_payload("/work/repo/verdict_metrics.md"))

        assert allow_reason(result) == "this reviewer may persist its verdict to its verdict file (verdict_metrics.md)"

    def test_names_the_layer_map_when_auto_approving_it(self, guard):
        result = guard(write_payload("layers_inferred_x.yaml"))

        assert allow_reason(result) == "this reviewer may persist its inferred layer map (layers_inferred_x.yaml)"

    def test_names_the_scratch_path_when_auto_approving_it(self, guard):
        result = guard(write_payload("/tmp/auto-review.abc123/wave2.json"))

        assert allow_reason(result) == "this reviewer may write scratch under /tmp (/tmp/auto-review.abc123/wave2.json)"

    def test_blocks_a_write_whose_path_is_missing(self, guard):
        result = guard(write_payload(""))

        assert result.returncode == BLOCKED
        assert result.stderr == WRITE_TARGET_DENIAL.format("<no path>")

    def test_ignores_one_trailing_slash_on_the_working_directory(self, guard):
        result = guard(write_payload("/work/repo/verdict_x.md", cwd="/work/repo/"))

        assert result.returncode == ALLOWED

    def test_auto_approves_an_edit_of_a_verdict_file_sent_in_the_codex_payload_shape(self, guard):
        result = guard(write_payload("/work/repo/verdict_x.md", codex=True))

        assert allow_reason(result) == "this reviewer may persist its verdict to its verdict file (verdict_x.md)"


def is_under_hook_scratch_roots(path):
    return any(str(candidate).startswith(HOOK_SCRATCH_ROOTS) for candidate in (path, path.resolve()))


@pytest.fixture
def repo_base(tmp_path):
    if not is_under_hook_scratch_roots(tmp_path):
        yield tmp_path
        return
    try:
        base = Path(tempfile.mkdtemp(prefix="reviewer-writes-repos.", dir=SCRATCH_FREE_TEMP_ROOT))
    except OSError as error:
        pytest.skip(f"NOT PROVEN: pytest tmp_path {tmp_path} sits under the hook's /tmp scratch roots, which the "
                    f"hook allows, and {SCRATCH_FREE_TEMP_ROOT} is not writable ({error})")
    yield base
    shutil.rmtree(base, ignore_errors=True)


@pytest.fixture
def repos(repo_base):
    """A repo with a linked sibling worktree, an unrelated repo
    and a plain directory. Each sits under its own mktemp-style
    dir, whose unresolved /var path on macOS checks that
    directories are compared physically."""
    repo = repo_base / "repo"
    (repo / "sub" / "dir").mkdir(parents=True)
    (repo / "other").mkdir()
    init_repo(repo)
    git(repo, "commit", "-q", "--allow-empty", "-m", "fixture base")
    sibling = repo_base / "worktrees" / "sibling"
    sibling.parent.mkdir()
    git(repo, "worktree", "add", "-q", str(sibling))
    (sibling / "core").mkdir()
    unrelated = repo_base / "unrelated"
    unrelated.mkdir()
    init_repo(unrelated)
    plain = repo_base / "plain"
    (plain / "sub").mkdir(parents=True)
    return {"repo": repo, "sibling": sibling, "unrelated": unrelated, "plain": plain}


class TestRepoAndWorktreeTopLevels:
    @pytest.mark.parametrize(("target", "cwd"), [
        ("repo/verdict_x.md", "repo/sub/dir"),
        ("repo/verdict_x.html", "repo/sub/dir"),
        ("sibling/verdict_x.md", "repo"),
        ("sibling/verdict_x.html", "repo"),
        ("repo/verdict_x.md", "sibling"),
    ])
    def test_auto_approves_a_verdict_file_at_the_top_level_of_any_worktree_of_the_working_directorys_repo(
            self, guard, repos, target, cwd):
        result = guard(write_payload(resolve(repos, target), cwd=resolve(repos, cwd)))

        assert result.returncode == ALLOWED
        assert allow_reason(result).startswith("this reviewer may persist its verdict")

    @pytest.mark.parametrize(("target", "cwd"), [
        ("repo/other/verdict_x.md", "repo/sub/dir"),
        ("repo/sub/dir/../../verdict_x.md", "repo/sub/dir"),
        ("repo/layers_inferred_x.yaml", "repo/sub/dir"),
        ("repo/config.md", "repo/sub/dir"),
        ("plain/verdict_x.md", "plain/sub"),
        ("sibling/core/verdict_x.md", "repo"),
        ("sibling/core/../verdict_x.md", "repo"),
        ("unrelated/verdict_x.md", "repo"),
        ("sibling/config.md", "repo"),
        ("sibling/layers_inferred_x.yaml", "repo"),
    ])
    def test_blocks_a_file_that_is_no_verdict_at_a_worktree_top_level_of_the_working_directorys_repo(
            self, guard, repos, target, cwd):
        path = resolve(repos, target)

        result = guard(write_payload(path, cwd=resolve(repos, cwd)))

        assert result.returncode == BLOCKED
        assert result.stderr == WRITE_TARGET_DENIAL.format(path)

    # Intended difference from the Bash hook: `cd ""` stayed in
    # the hook's own directory, so a verdict at the filesystem
    # root passed whenever the hook ran from a worktree top.
    def test_blocks_a_verdict_file_at_the_filesystem_root_even_when_the_hook_runs_from_a_worktree_top(
            self, repos, home):
        result = run_raw(write_payload("/verdict_x.md", cwd=str(repos["repo"])), repos["repo"], home)

        assert result.returncode == BLOCKED


def resolve(repos, spec):
    name, _, rest = spec.partition("/")
    return f"{repos[name]}/{rest}" if rest else str(repos[name])


BLOCKED_BASH_WRITES = [
    "echo x > src/a.py",
    "git diff >> /work/repo/notes.txt",
    "echo x | tee src/a.py",
    "sed -i s/a/b/ src/a.py",
    "echo x > /tmp/../work/repo/a.py",
    "echo x | tee /tmp/x\tsrc/a.py",
    "echo x | tee -a\tsrc/a.py",
    "echo x | /usr/bin/tee src/a.py",
    "echo x | ./tee src/a.py",
    "echo x | \\tee src/a.py",
    "echo x | (tee src/a.py)",
    "/usr/bin/sed -i s/a/b/ src/a.py",
    "echo x | t\\ee src/a.py",
    "se\\d -i s/a/b/ src/a.py",
    "echo x | \\t\\ee src/a.py",
    "echo x | /usr/bin/t\\ee src/a.py",
    "sed -\\i s/a/b/ src/a.py",
    "s\\ed --in-plac\\e s/a/b/ src/a.py",
    "echo x | te\\\ne src/a.py",
    'echo x | "te\\\ne" src/a.py',
    "sed -\\\ni s/a/b/ src/a.py",
    "s\\\ned -i s/a/b/ src/a.py",
    "echo x >\\\nsrc/a.py",
    "echo 'x\\\n' > /tmp/y",
    "echo ok #x\\\ntee src/a.py",
    "echo ok #x\\\nsed -i s/a/b/ src/a.py",
    "echo ok # note\\\necho x > src/a.py",
    "gsed --in-pl s/a/b/ src/a.py",
    "sed --in s/a/b/ src/a.py",
    "sed --i s/a/b/ src/a.py",
    "sed --i=.bak s/a/b/ src/a.py",
    "sed s/a/b/ src/a.py --in-place&",
    "sed s/a/b/ src/a.py --i;",
    "sed s/a/b/ src/a.py --i|cat",
    "(sed s/a/b/ src/a.py --i)",
    "sed s/a/b/ src/a.py --i>/dev/null",
    "sed s/a/b/ src/a.py --i</dev/null",
    "sed -n s/a/b/w\\ src/a.py f",
    "sed -n 's/a/b/w src/a.py' f",
    "sed -n 'w src/a.py' f",
    "sed -n '1W src/a.py' f",
    "sed '1e touch src/a.py' f",
    "sed 's/x/touch src.py/e' f",
    "sed -n -e p -e 'w src/a.py' f",
    "sed -n -f script.sed f",
    "sed -l 5 -n 1p f",
    "sed --expression=p f",
    "ls | xargs sed -n 'w src/a.py'",
    "find . -name f -exec sed -n 'w src/a.py' {} +",
    "sed -n '/A\\/p'\\/'w src/p' f",
    "echo x | tee '\\'/tmp/x",
    "echo done > /work/repo/verdict_x.md",
    "cd src && echo x > verdict_a.md",
    "echo x > layers_inferred_a.yaml",
    "echo x >| src/a.py",
    "echo x &> src/a.py",
    "echo x &>> src/a.py",
    "echo x >",
    "echo x > | cat",
    "echo done > .github/verdict_x.md",
    'echo x > "src/a.py"',
    'echo x > "/tmp/a b/../../x"',
    'echo x > "$f"',
    "echo x >> README.md",
    "echo x > $HOME/x",
    "echo x > ${PWD}/src/a.py",
    'echo x > "$OLDPWD/README.md"',
    "echo x | tee $X/a",
    "echo x > $'foo'",
    'echo x > $"foo"',
    'echo x > "$work_dir/`id`"',
    "echo x > ~/x",
    "echo x > $work_dir/../src/a.py",
    "echo x > $work_dir2/x",
    "echo x > ${work_dir}x",
    'echo x > "/tmp/a/../../etc/x"',
    'echo x > $work_dir/"../../src/a.py"',
    'echo x > /tmp/"../../etc/x"',
    "echo x > /tmp/'..'/x",
    'echo x > /tmp/."."/x',
    "echo x > /tmp/.''./x",
    'echo x | tee "/tmp/a/"../../x',
    "echo x > /tmp/$'..'/x",
    "echo x > /tmp/.\\./x",
    'echo "a >" > "src/x"',
    "echo x > '$work_dir'/x",
    'echo x > "$"work_dir/x',
    'echo x > "$"{RUN_DIR}/x',
    'echo x | tee "$"work_dir/x',
    'echo x > $work_"dir"/x',
    'echo x > "$work"_dir/x',
    "echo x > $RUN_''DIR/x",
    "echo x > /tmp/..$E/x",
    "echo x > /tmp/..*/x",
    "echo x >&2src",
    "echo x 2>&1src",
    "echo x >&2-x",
    'echo x >&2"src"',
    "echo x > /tmp/a$P",
    "echo x > /tmp/a`id`",
    "echo x > /tmp/a*",
    "echo x > /tmp/a?",
    "echo x > /tmp/[ab]",
    "echo x > /tmp/{a,b}",
    "echo x > /tmp/~a",
    "echo x > $work_dir/*.json",
    "echo x > /tmp/@(..)/x",
    "echo $'\\x41' > /tmp/x.txt",
    'echo "$(id)" > /tmp/x.txt',
    'echo "`id`" > /tmp/x.txt',
    "# don't\necho x > src/a.py",
    "echo 'a\nb' > /tmp/x.txt",
    "echo x > /tmp/x.txt '",
    "echo x > /tmp/a\r/../../src/a.py",
    "echo x > /tmp/a\v/../../src/a.py",
    "echo x > /tmp/a\f/../../src/a.py",
    "echo x > /tmp/a\u3000/../../src/a.py",
    "echo x >&2\rsrc",
    "cat <<EOF > /tmp/x.txt\nhello\nEOF",
]

ALLOWED_BASH_COMMANDS = [
    "git diff > /tmp/auto-review.abc123/d.txt",
    "git diff | tee /tmp/auto-review.abc123/d.txt",
    "echo x | tee /tmp/a\t/tmp/b",
    "echo x | /usr/bin/tee /tmp/x",
    "sed -n 1,5p f",
    "sed -n '/x/p' f",
    "sed --posix -n 1p f",
    "sed --silent 1p f",
    "sed --debug -n 1p f",
    "git diff | sed -n '1,200p'",
    "sed '/^$/d' f",
    "sed 's/^/  /' f",
    "sed --sandbox -n 'w src/a.py' f",
    "grep -n 'a\\.b' f",
    "printf 'a\\n'",
    "echo x > /tmp/ok.txt",
    "grep 'a\\.b' f | tee /tmp/x",
    "echo x | \\tee /tmp/x",
    "grep -rn foo src",
    "git log 2>&1 >/dev/null",
    'grep "a > b" src/a.py',
    "echo x >| /tmp/a.txt",
    "echo x &> /tmp/a.txt",
    'echo x > "/tmp/a b.txt"',
    'cat a | tee "/tmp/x y"',
    'git log --format="%h > x"',
    'git diff > "$work_dir/diff.txt"',
    "python3 x.py > $RUN_DIR/out.md",
    "echo x > ${RUN_DIR}/x",
    'git diff | tee "$work_dir/d.txt"',
    'echo x >> "${RUN_DIR}/x.md"',
    "echo x 2>/dev/null",
    'echo x > "$work_dir/a..b.txt"',
    'echo x > /tmp/"x y".txt',
    "git diff > /tmp/x.txt 2>&1",
    "echo x >&2",
    "echo x >&2; ls",
    "echo x 2>&1|cat",
    "echo x 2>&1&& ls",
    "exec 3>&-",
    "echo x 1>&2-",
    "git diff > /private/tmp/review/d.txt",
]


class TestBashWrites:
    @pytest.mark.parametrize("command", BLOCKED_BASH_WRITES)
    def test_blocks_a_bash_write_that_can_reach_anything_but_dev_null_or_tmp_scratch(self, guard, command):
        result = guard(bash_payload(command))

        assert result.returncode == BLOCKED
        assert result.stderr.startswith("Blocked: this reviewer")

    @pytest.mark.parametrize("command", ALLOWED_BASH_COMMANDS)
    def test_leaves_a_read_or_a_tmp_scratch_write_to_the_normal_permission_flow(self, guard, command):
        result = guard(bash_payload(command))

        assert result.returncode == ALLOWED
        assert result.stdout == ""
        assert result.stderr == ""

    @pytest.mark.parametrize(("command", "denial"), [
        ("echo x > src/a.py", BASH_TARGET_DENIAL.format("src/a.py")),
        ("echo x >", BASH_TARGET_DENIAL.format("<empty target>")),
        ('echo x > "/tmp/a b/../../x"', BASH_TARGET_DENIAL.format("/tmp/a b/../../x")),
        ("echo x | tee /tmp/x src/a.py", BASH_TARGET_DENIAL.format("src/a.py")),
        ("echo x | tee /tmp/x > src/a.py", BASH_TARGET_DENIAL.format("src/a.py")),
        ("echo x | tee /tmp/x >> /tmp/y", BASH_TARGET_DENIAL.format(">>")),
        ("echo $'\\x41' > /tmp/x.txt", UNREADABLE_QUOTING_DENIAL),
        ("cat <<EOF > /tmp/x.txt\nhello\nEOF", UNREADABLE_QUOTING_DENIAL),
        ("echo x | t\\ee src/a.py", ESCAPED_TEE_DENIAL),
        ("sed --i s/a/b/ src/a.py", SED_IN_PLACE_DENIAL),
        ("sed -n 'w src/a.py' f", SED_SCRIPT_DENIAL),
    ])
    def test_names_the_write_form_it_blocked(self, guard, command, denial):
        result = guard(bash_payload(command))

        assert result.returncode == BLOCKED
        assert result.stderr == denial

    def test_checks_a_trailing_line_break_free_command_as_the_shell_reads_it(self, guard):
        result = guard(bash_payload("echo x > /tmp/ok.txt\n\n"))

        assert result.returncode == ALLOWED

    def test_blocks_a_bash_write_sent_in_the_codex_payload_shape(self, guard):
        assert guard(bash_payload("echo x > src/a.py", codex=True)).returncode == BLOCKED


class TestPayloadShapes:
    @pytest.mark.parametrize("stdin", ["", "echo x > src/a.py", "[1, 2]", '"verdict_x.md"'])
    def test_blocks_stdin_that_is_no_json_object(self, guard, stdin):
        result = guard(stdin)

        assert result.returncode == BLOCKED
        assert "hook stdin is not a JSON object" in result.stderr

    @pytest.mark.parametrize("stdin", [
        json.dumps({"cwd": SESSION_CWD, "tool_name": "Write"}),
        json.dumps({"cwd": SESSION_CWD, "tool_name": "Bash", "tool_input": {}}),
        json.dumps({"cwd": SESSION_CWD, "tool_name": "Bash", "tool_input": {"command": ""}}),
        json.dumps({"cwd": SESSION_CWD, "tool_name": "Bash", "tool_input": "echo x > /tmp/ok.txt"}),
    ])
    def test_blocks_a_payload_with_neither_a_command_nor_a_path(self, guard, stdin):
        result = guard(stdin)

        assert result.returncode == BLOCKED
        assert result.stderr == WRITE_TARGET_DENIAL.format("<no path>")

    def test_judges_a_relative_verdict_name_against_the_hooks_own_directory_when_the_payload_has_no_cwd(
            self, guard):
        stdin = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "verdict_x.md"}})

        assert guard(stdin).returncode == ALLOWED

    def test_judges_an_absolute_verdict_path_against_the_hooks_own_directory_when_the_payload_has_no_cwd(
            self, repo_base, home):
        base = repo_base.resolve()
        stdin = json.dumps({"tool_name": "Write", "tool_input": {"file_path": f"{base}/verdict_x.md"}})

        assert run_raw(stdin, base, home).returncode == ALLOWED

    def test_ignores_a_pwd_naming_another_directory_when_the_payload_has_no_cwd(self, repo_base, home):
        base = repo_base.resolve() / "hook-dir"
        stale_pwd = repo_base.resolve() / "stale-pwd"
        base.mkdir()
        stale_pwd.mkdir()
        stdin = json.dumps({"tool_name": "Write", "tool_input": {"file_path": f"{base}/verdict_x.md"}})

        result = run_raw(stdin, base, home, pwd=stale_pwd)

        assert result.returncode == ALLOWED


def test_prints_its_usage_without_reading_stdin_when_asked_for_help(tmp_path, home):
    result = run_raw("", tmp_path, home, argv=[sys.executable, str(GUARD), "--help"])

    assert result.returncode == ALLOWED
    assert "exit: 0 to allow, 2 to block" in result.stdout


class TestLegacyShellRegistration:
    """Sessions started before the port still run the .sh name
    from their loaded agent definitions, so it must reach the
    guard."""

    def test_blocks_a_repo_write_through_the_shim(self, tmp_path, home):
        result = run_raw(bash_payload("echo x > src/a.py"), tmp_path, home, argv=["bash", str(SHIM)])

        assert result.returncode == BLOCKED
        assert result.stderr == BASH_TARGET_DENIAL.format("src/a.py")

    def test_auto_approves_a_verdict_file_through_the_shim(self, tmp_path, home):
        result = run_raw(write_payload("/work/repo/verdict_x.md"), tmp_path, home, argv=["bash", str(SHIM)])

        assert allow_reason(result) == "this reviewer may persist its verdict to its verdict file (verdict_x.md)"

    # Claude Code blocks only on exit 2, so a guard crash
    # (python exits 1) must still block the call.
    def test_blocks_keeping_the_error_when_the_python_guard_crashes(self, tmp_path, home):
        shim = tmp_path / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (tmp_path / GUARD.name).write_text("raise RuntimeError('jq choked on the payload')\n", encoding="utf-8")

        result = run_raw(write_payload("/work/repo/src/a.py"), tmp_path, home, argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "jq choked on the payload" in result.stderr

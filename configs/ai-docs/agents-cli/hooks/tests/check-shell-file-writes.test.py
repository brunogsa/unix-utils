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
GUARD = HOOKS_DIR / "check-shell-file-writes.py"
SHIM = HOOKS_DIR / "check-shell-file-writes.sh"
ALIAS = HOOKS_DIR / "claude-bash-write-guard.sh"
EXTENSION_LIST_NAME = "prose_format_extensions.py"
ALLOWED = 0
BLOCKED = 2

HOOK_SCRATCH_ROOTS = ("/tmp/", "/private/tmp/")
SCRATCH_FREE_TEMP_ROOT = "/dev/shm"
WRITE_ATOMICALLY = "~/.claude/scripts/write-atomically.py"

HARD_WRAPPED_PROSE = "This paragraph was typed by hand and\nhard-wrapped across two lines.\n"
FINDINGS_PROSE = "### 1. [metrics] Function over its size limit\n- The function spans\n80 lines.\n- Split it in two.\n"
CLEAN_BATCH = "### 1. [Task] Offloaded task\n"
CONFIG_JSON = '{"name": "old-name"}\n'

GUARDED_PATHS_HEADER = (
    "bash write guard blocked this command - these paths must be written through the Edit or Write tool:"
)
ALLOWED_PLACES_LINE = "Scratch under /tmp, git-ignored paths, and anything outside a git work tree are allowed."
FORMAT_REPORT_HEADER = "File copies require readable sources and may require Markdown format checks:"
GIT_MV_ADVICE = "To rename a tracked file, use `git mv` instead: it is always allowed and rewrites no text."
DIRECTORY_COPY_ADVICE = (
    "A directory copy (a directory source, or cp -r, -R or -a) into a git work tree always blocks, since its "
    "files cannot be checked one by one - copy each file by name instead."
)
MISSING_EXTENSION_LIST_LINE = (
    "Every extension is guarded because the shared extension list could not be read: {}"
)
SCRIPT_SHAPE_MESSAGE = (
    "bash write guard blocked this in-place sed/perl edit - its script is not one literal text replaced across "
    "the whole file:\n"
    "  - {}\n"
    "Line ranges, conditions, several statements, regex patterns and eval can silently change the wrong lines, "
    "with no diff or mismatch error.\n"
    "Use the Edit tool instead: replace_all for one text replaced everywhere, or an old_string extended with "
    "surrounding lines until it is unique.\n"
    "Only a single `s/<literal>/<literal>/g` passes; scratch under /tmp and files outside a git work tree are "
    "allowed.\n"
)
UNREADABLE_PROGRAM_MESSAGE = (
    "bash write guard blocked this inline {} program - it writes a file whose path or mode the guard cannot "
    "read off the program, so it may be a guarded file.\n"
    "Use the Edit or Write tool for repo files. For scratch, name the path as a string literal under /tmp, or "
    "assign that literal to a variable exactly once.\n"
)


def private_env(home):
    return with_coverage_collector_variables({"PATH": os.environ["PATH"], "HOME": str(home), "LANG": "C.UTF-8"})


def bash_payload(command):
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})


def guarded_paths_message(*paths):
    listed = "".join(f"  - {path}\n" for path in paths)
    return f"{GUARDED_PATHS_HEADER}\n{listed}{ALLOWED_PLACES_LINE}\n"


def git(repo, *args):
    subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True)


def is_under_hook_scratch_roots(path):
    return any(str(candidate).startswith(HOOK_SCRATCH_ROOTS) for candidate in (path, path.resolve()))


class Sandbox:
    def __init__(self, base, scratch):
        self.base = base
        self.repo = base / "repo"
        self.plain = base / "plain"
        self.home = base / "home"
        self.scratch = scratch

    def expand(self, command):
        return (command.replace("<repo>", str(self.repo))
                .replace("<plain>", str(self.plain))
                .replace("<scratch>", str(self.scratch)))

    def run_stdin(self, stdin, *, cwd=None, home=None, argv=None):
        return subprocess.run(
            argv or ["python3", str(GUARD)],
            input=stdin,
            capture_output=True,
            text=True,
            timeout=60,
            cwd=str(cwd or self.repo),
            env=private_env(home or self.home),
        )

    def run(self, command, *, cwd=None, home=None, argv=None):
        return self.run_stdin(bash_payload(self.expand(command)), cwd=cwd, home=home, argv=argv)


def write_files(root, files):
    for relative, text in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


@pytest.fixture
def scratch_free_base(tmp_path):
    if not is_under_hook_scratch_roots(tmp_path):
        yield tmp_path.resolve()
        return
    try:
        base = Path(tempfile.mkdtemp(prefix="shell-file-writes-repos.", dir=SCRATCH_FREE_TEMP_ROOT))
    except OSError as error:
        pytest.skip(f"NOT PROVEN: pytest tmp_path {tmp_path} sits under the guard's /tmp scratch roots, which "
                    f"the guard allows, and {SCRATCH_FREE_TEMP_ROOT} is not writable ({error})")
    yield base.resolve()
    shutil.rmtree(base, ignore_errors=True)


@pytest.fixture
def scratch_dir():
    path = Path(tempfile.mkdtemp(prefix="check-shell-file-writes-scratch.", dir="/tmp"))
    write_files(path, {
        "batch.md": HARD_WRAPPED_PROSE,
        "draft": HARD_WRAPPED_PROSE,
        "notes/batch.md": HARD_WRAPPED_PROSE,
        "config.json": CONFIG_JSON,
        "findings.md": FINDINGS_PROSE,
        "source.sh": "# " + "word " * 30 + "\necho hi\n",
    })
    yield path
    shutil.rmtree(path, ignore_errors=True)


@pytest.fixture
def sandbox(scratch_free_base, scratch_dir):
    box = Sandbox(scratch_free_base, scratch_dir)
    box.home.mkdir()
    write_files(box.repo, {
        "src/index.ts": "export const x = 1;\n",
        ".gitignore": "build/\n",
        "README.md": "# Readme\n",
        "config.json": CONFIG_JSON,
        "build/settings.json": '{"cache": "old-dir"}\n',
        "docs/wrapped.md": HARD_WRAPPED_PROSE,
    })
    git(box.repo, "init", "-q")
    write_files(box.plain, {
        "batch.md": CLEAN_BATCH,
        "config.json": CONFIG_JSON,
        "existing.ts": "const a = 1;\n",
    })
    return box


class TestRedirectsTeeAndInPlaceEdits:
    @pytest.mark.parametrize("command", [
        "cat > notes.md <<'EOF'\nsome prose\nEOF\n",
        "printf 'export const y = 2;' > src/new.ts",
        "echo 'one more line' >> README.md",
        "echo hello | tee docs/out.md",
        "sed -i '' 's/const/let/' src/index.ts",
        "sed -i.bak 's/const/let/' src/index.ts",
        "printf 'retries: 3' > config.yaml",
        "perl -0pi -e 's/old-name/new-name/g' README.md",
    ])
    def test_blocks_a_redirect_tee_or_in_place_edit_onto_a_guarded_repo_file(self, sandbox, command):
        assert sandbox.run(command).returncode == BLOCKED

    def test_names_the_absolute_repo_path_a_redirect_would_write(self, sandbox):
        result = sandbox.run("printf 'export const y = 2;' > src/new.ts")

        assert result.stderr == guarded_paths_message(sandbox.repo / "src" / "new.ts")
        assert result.stdout == ""

    @pytest.mark.parametrize("command", [
        "cat src/index.ts",
        "printf 'scratch' > /tmp/check-shell-file-writes-scratch.md",
        "printf '{}' > data.json",
        "printf 'compiled' > build/bundle.js",
        "git checkout -- src/index.ts",
        "git stash",
        "./run-tests.sh > /tmp/check-shell-file-writes-out.txt 2>&1",
        'printf "notes" > "$dir/notes.md"',
        "ls src > /dev/null 2>&1",
        'grep -rn "write > notes.md" src',
        "sed -n '1,5p' src/index.ts",
        "git mv README.md docs/README.md",
    ])
    def test_allows_reads_scratch_ignored_unguarded_and_unresolvable_targets(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED

    def test_allows_a_write_outside_any_git_work_tree(self, sandbox):
        assert sandbox.run("printf 'loose' > loose.md", cwd=sandbox.plain).returncode == ALLOWED

    def test_allows_a_relative_write_after_a_cd_into_scratch(self, sandbox):
        assert sandbox.run('cd "<scratch>"; printf wall > wall.md').returncode == ALLOWED

    def test_blocks_a_quote_split_tee_that_the_old_bash_hook_let_through(self, sandbox):
        result = sandbox.run("echo hello | t''ee docs/out.md")

        assert result.returncode == BLOCKED
        assert result.stderr == guarded_paths_message(sandbox.repo / "docs" / "out.md")


class TestHomeRelativeTargets:
    @pytest.mark.parametrize("command", [
        "printf 'probe' > ~/probe.md",
        "printf 'probe' >> ~/probe.md",
        "echo probe | tee ~/probe.md",
        "sed -i.bak 's/const/let/' ~/existing.ts",
    ])
    def test_allows_a_tilde_path_when_home_sits_outside_any_git_work_tree(self, sandbox, command):
        assert sandbox.run(command, home=sandbox.plain).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        "sed -i.bak 's/const/let/' ~/src/index.ts",
        "printf 'probe' > ~/probe.md",
    ])
    def test_blocks_a_tilde_path_when_home_is_the_repo(self, sandbox, command):
        assert sandbox.run(command, home=sandbox.repo).returncode == BLOCKED

    def test_blocks_another_users_tilde_path_read_as_relative_to_the_repo(self, sandbox):
        assert sandbox.run("printf 'probe' > ~someone/probe.md", home=sandbox.plain).returncode == BLOCKED


class TestCatCopies:
    @pytest.mark.parametrize("command", [
        "cat <plain>/batch.md >> README.md",
        "cat README.md <plain>/batch.md > docs/combined.md",
        "cp <plain>/batch.md docs/copy.md",
        "cat <scratch>/batch.md >> docs/tasklist.md",
    ])
    def test_allows_a_system_cat_or_cp_of_existing_files_whose_markdown_passes_its_checks(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        "cat >> README.md <<'EOF'\n### 1. [Task] typed\nEOF\n",
        "echo 'typed line' | cat >> README.md",
        "cat <plain>/batch.md - >> README.md",
        "cat <plain>/missing.md >> README.md",
        'cat "$(ls docs)" >> README.md',
        "cat -n <plain>/batch.md >> README.md",
        "PATH=/tmp:$PATH cat <plain>/batch.md >> README.md",
    ])
    def test_blocks_a_cat_copy_that_may_carry_typed_or_generated_text(self, sandbox, command):
        assert sandbox.run(command).returncode == BLOCKED

    def test_blocks_a_cat_that_is_not_the_system_binary(self, sandbox):
        assert sandbox.run("./cat batch.md >> <repo>/README.md", cwd=sandbox.plain).returncode == BLOCKED

    def test_blocks_a_cat_copy_of_hard_wrapped_prose_and_reports_the_source_findings(self, sandbox):
        result = sandbox.run("cat <scratch>/batch.md >> README.md")

        assert result.returncode == BLOCKED
        assert result.stderr.startswith(guarded_paths_message(sandbox.repo / "README.md"))
        assert f"{FORMAT_REPORT_HEADER}\n{sandbox.scratch / 'batch.md'}:\n" in result.stderr


class TestWriteAtomically:
    @pytest.mark.parametrize("command", [
        f"cat README.md <plain>/batch.md | {WRITE_ATOMICALLY} docs/verdict.md",
        f"{WRITE_ATOMICALLY} README.md < <plain>/batch.md",
        f"echo hi | {WRITE_ATOMICALLY} /tmp/x.md",
        f"echo hi | {WRITE_ATOMICALLY} build/x.md",
        f"git diff | {WRITE_ATOMICALLY} split.diff",
    ])
    def test_allows_stdin_from_checked_files_or_a_target_that_is_not_guarded(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        f"cat README.md <scratch>/findings.md | {WRITE_ATOMICALLY} docs/verdict.md",
        f"{WRITE_ATOMICALLY} docs/verdict.md < <scratch>/findings.md",
        f"{WRITE_ATOMICALLY} docs/verdict.md <<scratch>/findings.md",
        f"{WRITE_ATOMICALLY} < <scratch>/findings.md docs/verdict.md",
    ])
    def test_blocks_stdin_from_a_file_whose_markdown_fails_its_checks(self, sandbox, command):
        assert sandbox.run(command).returncode == BLOCKED

    @pytest.mark.parametrize("command", [
        f"{WRITE_ATOMICALLY} docs/verdict.md < <plain>/missing.md",
        f"echo hi | {WRITE_ATOMICALLY} docs/verdict.md",
        f"{WRITE_ATOMICALLY} docs/verdict.md <<'EOF'\nsome prose\nEOF\n",
        f"{WRITE_ATOMICALLY} docs/verdict.md <<< 'some prose'",
        f"cat README.md | grep x | {WRITE_ATOMICALLY} docs/verdict.md",
        f"{WRITE_ATOMICALLY} docs/verdict.md",
    ])
    def test_blocks_stdin_no_check_can_read(self, sandbox, command):
        assert sandbox.run(command).returncode == BLOCKED


class TestFileCopiers:
    @pytest.mark.parametrize("command", [
        "cp <scratch>/batch.md README.md",
        "cp <scratch>/source.sh src/source.sh",
        "cp <scratch>/batch.md docs",
        "cp -t docs <scratch>/batch.md",
        "mkdir docs/new && cp <scratch>/batch.md <scratch>/draft docs/new",
        "cp -S <scratch>/batch.md docs/README.md",
        "cp -S .bak <plain>/batch.md docs/",
        "install -m 644 <plain>/batch.md README.md",
        "mv <plain>/batch.md README.md",
        "install <plain>/batch.md docs/installed.md",
        "cp <scratch>/batch.md <scratch>/copy.md",
        "cp <scratch>/batch.md <plain>/copy.md",
        "cp <scratch>/batch.md build/copy.md",
    ])
    def test_allows_a_copy_that_lands_checked_text_or_lands_outside_guarded_paths(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED

    @pytest.mark.parametrize("command", [
        "mv <scratch>/batch.md README.md",
        "install <scratch>/batch.md README.md",
        "install -m 644 <scratch>/draft README.md",
        "install -B .bak <scratch>/draft README.md",
    ])
    def test_blocks_an_mv_or_install_landing_hard_wrapped_prose_on_a_markdown_file(self, sandbox, command):
        assert sandbox.run(command).returncode == BLOCKED

    def test_points_a_failed_rename_inside_the_repo_to_git_mv(self, sandbox):
        result = sandbox.run("mv docs/wrapped.md docs/renamed.md")

        assert result.returncode == BLOCKED
        assert GIT_MV_ADVICE in result.stderr.splitlines()


class TestDirectoryCopies:
    @pytest.mark.parametrize("command", [
        "cp -r <scratch>/notes docs",
        "mv <scratch>/notes docs/notes",
        "cp -a $NOTES_DIR docs",
        "mkdir <scratch>/fresh && cp -r <scratch>/fresh docs/",
    ])
    def test_blocks_a_directory_copy_into_the_work_tree(self, sandbox, command):
        result = sandbox.run(command)

        assert result.returncode == BLOCKED
        assert DIRECTORY_COPY_ADVICE in result.stderr.splitlines()

    @pytest.mark.parametrize("command", [
        "cp -r <scratch>/notes build/",
        "cp -R <scratch>/notes <scratch>/notes-copy",
    ])
    def test_allows_a_directory_copy_into_an_ignored_path_or_scratch(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED


class TestInPlaceScriptShape:
    @pytest.mark.parametrize("command", [
        "sed -i '' '195,418s/old-name/new-name/' config.json",
        "perl -i -pe '195..418 and s/old-name/new-name/' config.json",
        "perl -0pi -e 'if ($. >= 195 && $. <= 418) { s/old-name/new-name/ }' config.json",
        "perl -pi -e 's/old-name/new-name/g; s/old-dir/new-dir/g' config.json",
        "sed -i '' -e 's/old-name/new-name/g' -e 's/old-dir/new-dir/g' config.json",
        "perl -pi -e 's/(\\d+)/$1+1/ge' config.json",
        "sed -i '' 's/^{.*$/{}/g' config.json",
    ])
    def test_blocks_an_in_place_edit_whose_script_is_not_one_literal_replace_all(self, sandbox, command):
        result = sandbox.run(command)

        assert result.returncode == BLOCKED
        assert result.stderr == SCRIPT_SHAPE_MESSAGE.format(sandbox.repo / "config.json")

    def test_blocks_a_line_range_edit_of_a_git_ignored_file(self, sandbox):
        result = sandbox.run("sed -i '' '1,2s/old-dir/new-dir/' build/settings.json")

        assert result.stderr == SCRIPT_SHAPE_MESSAGE.format(sandbox.repo / "build" / "settings.json")

    @pytest.mark.parametrize("command", [
        "sed -i '' 's/old-name/new-name/g' config.json",
        "gsed -i 's/old-name/new-name/g' config.json",
        "sed -Ei '' 's/old-name/new-name/g' config.json",
        "perl -pi -e 's/old-name/new-name/g' config.json",
        "sed -i '' '1,2s/old-name/new-name/' <scratch>/config.json",
        "sed -i '' '1,2s/old-name/new-name/' <plain>/config.json",
    ])
    def test_allows_one_literal_replace_all_or_any_script_outside_the_work_tree(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED


class TestInlinePrograms:
    @pytest.mark.parametrize("command", [
        "python3 -c \"open('src/new.ts', 'w').write('export const y = 2;')\"",
        "python3 -c \"open('README.md', mode='a').write('one more line')\"",
        "python3 - <<'EOF'\np = 'src/index.ts'\ns = open(p).read()\nopen(p, 'w').write(s.replace('const', 'let'))\nEOF\n",
        "python3 -c \"import pathlib; pathlib.Path('src/new.ts').write_text('export const y = 2;')\"",
        "python3 -c \"from pathlib import Path; Path('docs/new.md').write_bytes(b'# Title')\"",
        "node -e \"require('fs').writeFileSync('src/new.ts', 'export const y = 2;')\"",
        "node -e \"const fs = require('fs'); fs.appendFileSync('README.md', 'one more line')\"",
        "python3 -c \"p='docs/notes.md'; open(p,'w').write('# Notes')\"",
    ])
    def test_blocks_an_inline_program_writing_a_literal_guarded_repo_path(self, sandbox, command):
        assert sandbox.run(command).returncode == BLOCKED

    @pytest.mark.parametrize(("command", "language"), [
        ("python3 -c \"import os; open(os.path.join('src', 'new.ts'), 'w').write('x')\"", "python3"),
        ("python3 -c \"import pathlib, sys; p = sys.argv[1]; pathlib.Path(p).write_text('# Notes')\" docs/notes.md",
         "python3"),
        ("python3 -c \"import sys; open(sys.argv[1], 'w').write('x')\" docs/notes.md", "python3"),
        ("node -e \"const fs = require('fs'); const p = process.argv[1]; fs.writeFileSync(p, '# Notes')\" "
         "docs/notes.md", "node"),
    ])
    def test_blocks_an_inline_program_whose_written_path_cannot_be_read_off_it(self, sandbox, command, language):
        result = sandbox.run(command)

        assert result.returncode == BLOCKED
        assert result.stderr == UNREADABLE_PROGRAM_MESSAGE.format(language)

    def test_blocks_an_open_whose_mode_is_a_variable(self, sandbox):
        result = sandbox.run("python3 -c \"import sys; m = sys.argv[1]; open('README.md', m).write('x')\" w")

        assert result.stderr == guarded_paths_message(sandbox.repo / "README.md")

    @pytest.mark.parametrize("command", [
        "python3 -c \"print(open('src/index.ts').read(), open('src/index.ts', 'r').read())\"",
        "python3 -c \"open('<scratch>/new.ts', 'w').write('x')\"",
        "python3 -c \"import pathlib; pathlib.Path('<plain>/new.md').write_text('x')\"",
        "python3 -c \"open('build/bundle.js', 'w').write('compiled')\"",
        "python3 -c \"open('config.json', 'w').write('{}')\"",
        "node -e \"require('fs').writeFileSync('<scratch>/new.ts', 'x')\"",
        "python3 -c \"import json; print(json.load(open('config.json')))\"",
        "python3 -c \"import os; os.chdir('docs'); open('<scratch>/notes.md', 'w').write('# Notes')\"",
        "python3 -c \"open('$TMPDIR/out.json', 'w').write('{}')\"",
    ])
    def test_allows_a_program_that_only_reads_or_writes_scratch_unguarded_or_outside_paths(self, sandbox, command):
        assert sandbox.run(command).returncode == ALLOWED

    def test_blocks_a_relative_write_after_a_chdir_inside_the_program(self, sandbox):
        result = sandbox.run("python3 -c \"import os; os.chdir('docs'); open('notes.md', 'w').write('# Notes')\"")

        assert result.stderr == guarded_paths_message("notes.md (relative to a directory the guard cannot resolve)")

    @pytest.mark.parametrize("target", [
        "$TARGET",
        "SKILL.${E}",
        "notes.`echo md`",
        "$(printf docs/SKILL.md)",
    ])
    def test_blocks_a_written_path_holding_a_shell_expansion(self, sandbox, target):
        result = sandbox.run(f"python3 -c \"open('{target}', 'w').write('x')\"")

        assert result.stderr == guarded_paths_message(f"{target} (a shell expansion the guard cannot read)")

    def test_names_the_edit_and_write_tools_when_blocking_a_program_write(self, sandbox):
        result = sandbox.run("python3 -c \"open('src/new.ts', 'w').write('x')\"")

        assert result.stderr == guarded_paths_message(sandbox.repo / "src" / "new.ts")


class TestCdTracking:
    def test_blocks_a_program_rewriting_a_markdown_file_after_a_home_relative_cd(self, sandbox):
        command = "cd ~/repo/docs && python3 - <<'E'\np='SKILL.md'; s=open(p).read()\ns=s.replace(\"a\",\"b\",1)\nopen(p,'w').write(s)\nE\n"

        result = sandbox.run(command, home=sandbox.base)

        assert result.stderr == guarded_paths_message(sandbox.repo / "docs" / "SKILL.md")

    def test_allows_a_program_that_only_reads_a_markdown_file_after_a_home_relative_cd(self, sandbox):
        command = "cd ~/repo && python3 - <<'E'\np='README.md'; s=open(p).read()\nprint(s.count('Readme'))\nE\n"

        assert sandbox.run(command, home=sandbox.base).returncode == ALLOWED

    def test_blocks_a_guarded_program_write_after_a_cd_the_guard_cannot_follow(self, sandbox):
        command = "cd \"$SKILL_DIR\" && python3 - <<'E'\nq='references/scout-leg.md'; t=open(q).read()\nopen(q,'w').write(t)\nE\n"

        result = sandbox.run(command)

        assert result.stderr == guarded_paths_message(
            "references/scout-leg.md (relative to a directory the guard cannot resolve)")

    def test_allows_an_unguarded_program_write_after_a_cd_the_guard_cannot_follow(self, sandbox):
        command = "cd \"$SKILL_DIR\" && python3 - <<'E'\nopen('settings.json','w').write('{}')\nE\n"

        assert sandbox.run(command).returncode == ALLOWED

    def test_allows_a_redirect_after_a_cd_the_guard_cannot_follow(self, sandbox):
        assert sandbox.run("cd \"$SKILL_DIR\" && printf x > notes.md").returncode == ALLOWED

    def test_resolves_a_bare_cd_to_home(self, sandbox):
        result = sandbox.run("cd && printf x > notes.md", home=sandbox.repo)

        assert result.stderr == guarded_paths_message(sandbox.repo / "notes.md")


def install_guard_copy_with_lib_and_prose_checker(sandbox):
    copy = sandbox.base / "hooks-copy"
    (copy / "scripts").mkdir(parents=True)
    shutil.copytree(HOOKS_DIR / "lib", copy / "hooks" / "lib", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    shutil.copy2(GUARD, copy / "hooks" / GUARD.name)
    shutil.copy2(HOOKS_DIR.parent / "scripts" / "check-prose-file.py", copy / "scripts" / "check-prose-file.py")
    return copy / "hooks"


class TestMissingExtensionList:
    @pytest.fixture
    def broken_guard(self, sandbox):
        hooks = install_guard_copy_with_lib_and_prose_checker(sandbox)
        (hooks / "lib" / EXTENSION_LIST_NAME).unlink()
        return hooks

    def test_guards_every_extension_and_names_the_missing_list(self, sandbox, broken_guard):
        result = sandbox.run("printf '{}' > data.json", argv=["python3", str(broken_guard / GUARD.name)])

        assert result.returncode == BLOCKED
        assert result.stderr == (
            f"{GUARDED_PATHS_HEADER}\n  - {sandbox.repo / 'data.json'}\n{ALLOWED_PLACES_LINE}\n"
            + MISSING_EXTENSION_LIST_LINE.format(broken_guard / "lib" / EXTENSION_LIST_NAME) + "\n"
        )

    def test_blocks_a_cat_copy_since_its_markdown_cannot_be_checked(self, sandbox, broken_guard):
        result = sandbox.run("cat <plain>/batch.md >> README.md", argv=["python3", str(broken_guard / GUARD.name)])

        assert result.returncode == BLOCKED
        assert f"could not check {sandbox.plain / 'batch.md'}: no shared extension list" in result.stderr


class TestUnrunnableProseChecker:
    def test_blocks_a_markdown_copy_and_reports_the_checker_error(self, sandbox):
        hooks = install_guard_copy_with_lib_and_prose_checker(sandbox)
        checker = hooks.parent / "scripts" / "check-prose-file.py"
        checker.chmod(0o644)

        result = sandbox.run("mv <plain>/batch.md README.md", argv=["python3", str(hooks / GUARD.name)])

        assert result.returncode == BLOCKED
        assert f"could not check {sandbox.plain / 'batch.md'}: " in result.stderr


class TestPayloadShapes:
    def test_blocks_stdin_that_is_not_a_json_object_where_the_old_bash_hook_failed_open(self, sandbox):
        result = sandbox.run_stdin("echo hi > notes.md")

        assert result.returncode == BLOCKED
        assert result.stderr == "hook stdin is not a JSON object, call blocked: 'echo hi > notes.md'\n"

    @pytest.mark.parametrize("payload", [
        {"tool_input": {"command": ""}},
        {"tool_input": {"command": "   \n"}},
        {"tool_input": {}},
        {"tool_input": "printf x > notes.md"},
        {"tool_input": {"command": None}},
        {"tool_input": {"command": False}},
        {},
    ])
    def test_allows_a_payload_without_a_command(self, sandbox, payload):
        assert sandbox.run_stdin(json.dumps(payload)).returncode == ALLOWED


def test_prints_its_usage_without_reading_stdin_when_asked_for_help(sandbox):
    result = sandbox.run_stdin("", argv=["python3", str(GUARD), "--help"])

    assert result.returncode == ALLOWED
    assert "exit: 0 to allow, 2 to block" in result.stdout


class TestLegacyShellEntryPointsReachTheGuard:
    @pytest.mark.parametrize("entry_point", [SHIM, ALIAS])
    def test_blocks_a_repo_write_through_the_old_entry_point(self, sandbox, entry_point):
        result = sandbox.run("printf x > notes.md", argv=["bash", str(entry_point)])

        assert result.returncode == BLOCKED
        assert result.stderr == guarded_paths_message(sandbox.repo / "notes.md")

    def test_allows_a_scratch_write_through_the_shim(self, sandbox):
        assert sandbox.run("printf x > /tmp/notes.md", argv=["bash", str(SHIM)]).returncode == ALLOWED

    def test_exits_with_the_blocking_code_keeping_the_error_when_the_python_guard_crashes(self, sandbox):
        shim = sandbox.base / SHIM.name
        shim.write_text(SHIM.read_text(encoding="utf-8"), encoding="utf-8")
        (sandbox.base / GUARD.name).write_text("raise RuntimeError('the guard choked on the payload')\n",
                                               encoding="utf-8")

        result = sandbox.run("printf x > /tmp/notes.md", argv=["bash", str(shim)])

        assert result.returncode == BLOCKED
        assert "the guard choked on the payload" in result.stderr


if __name__ == "__main__":
    sys.exit(pytest.main([__file__]))

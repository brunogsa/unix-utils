"""check-read-receipt fails a consistency shard whose child report does not
carry a [READ] line for every file in that shard, so a skimmed shard reads
INCOMPLETE, never clean."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "check-read-receipt.py"
CLI_SCRIPT = SCRIPT.parent.parent / SCRIPT.name if SCRIPT.parent.name == "mutants" else SCRIPT
PROCESS_TIMEOUT = 5
SKILLS_ROOT = "/home/dev/unix-utils/configs/ai-docs/agents-cli/skills"
DEMO_SHARD = [
    f"{SKILLS_ROOT}/demo-skill/SKILL.md",
    f"{SKILLS_ROOT}/demo-skill/references/notes.md",
    f"{SKILLS_ROOT}/demo-skill/assets/flowchart.md",
    f"{SKILLS_ROOT}/demo-skill/scripts/helper.py",
]
OTHER_SHARD = [
    f"{SKILLS_ROOT}/other-skill/SKILL.md",
    f"{SKILLS_ROOT}/other-skill/references/guide.md",
]
REPORT_PROSE = (
    "## Shard demo-skill\n"
    "[KEY] demo-skill/SKILL.md:12 - pointer names a missing reference\n"
    "No other inconsistencies found.\n"
)


def write_manifest(tmp_path, shards):
    blocks = ["\n".join([f"[SHARD] {slug}", *paths]) for slug, paths in shards.items()]
    manifest = tmp_path / "shards.txt"
    manifest.write_text("\n\n".join(blocks) + "\n")
    return manifest


def write_report(tmp_path, text):
    report = tmp_path / "child-report.md"
    report.write_text(text)
    return report


def read_lines(paths):
    return "".join(f"[READ] {path}\n" for path in paths)


@pytest.fixture
def check(capsys):
    spec = importlib.util.spec_from_file_location("check-read-receipt", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def run(*args):
        argv = list(map(str, args))
        status = module.main(argv)
        output = capsys.readouterr()
        return subprocess.CompletedProcess(argv, status, output.out, output.err)

    return run


@pytest.fixture
def check_cli(child_process_env):
    def run(*args):
        return subprocess.run(
            [sys.executable, str(CLI_SCRIPT), *map(str, args)],
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            env=child_process_env({"PATH": os.environ.get("PATH", os.defpath)}),
            timeout=PROCESS_TIMEOUT,
            check=False,
        )

    return run


def verdict(result):
    return result.returncode, result.stdout, result.stderr


def incomplete(slug, read_count, total, missing_paths):
    missing = "".join(f"MISSING {path}\n" for path in missing_paths)
    return 1, f"INCOMPLETE {slug}: {read_count}/{total} files read\n{missing}", ""


@pytest.fixture
def manifest(tmp_path):
    return write_manifest(tmp_path, {"other-skill": OTHER_SHARD, "demo-skill": DEMO_SHARD})


class TestCompleteReceipt:
    def test_should_pass_the_shard_when_every_shard_file_has_a_read_line(
        self, tmp_path, manifest, check_cli,
    ):
        report = write_report(tmp_path, REPORT_PROSE + read_lines(reversed(DEMO_SHARD)))

        assert verdict(check_cli(manifest, "demo-skill", report)) == (
            0, "OK demo-skill: 4/4 files read\n", "",
        )

    def test_should_match_a_read_path_written_with_dot_segments_to_its_normalized_shard_path(
        self, tmp_path, manifest, check,
    ):
        unnormalized = [
            f"{SKILLS_ROOT}/demo-skill/./SKILL.md",
            f"{SKILLS_ROOT}/demo-skill/assets/../references/notes.md",
            f"{SKILLS_ROOT}//demo-skill/assets/flowchart.md",
            f"{SKILLS_ROOT}/demo-skill/scripts/helper.py",
        ]
        report = write_report(tmp_path, read_lines(unnormalized))

        assert verdict(check(manifest, "demo-skill", report)) == (
            0, "OK demo-skill: 4/4 files read\n", "",
        )


class TestIncompleteReceipt:
    def test_should_list_each_unread_shard_file_in_manifest_order(self, tmp_path, manifest, check):
        report = write_report(tmp_path, REPORT_PROSE + read_lines([DEMO_SHARD[2], DEMO_SHARD[0]]))

        assert verdict(check(manifest, "demo-skill", report)) == incomplete(
            "demo-skill", 2, 4, [DEMO_SHARD[1], DEMO_SHARD[3]],
        )

    @pytest.mark.parametrize(
        "report_text",
        [
            pytest.param(REPORT_PROSE, id="prose-without-read-lines"),
            pytest.param("", id="empty-report"),
        ],
    )
    def test_should_list_every_shard_file_as_missing_when_the_report_has_no_read_lines(
        self, tmp_path, manifest, report_text, check,
    ):
        report = write_report(tmp_path, report_text)

        assert verdict(check(manifest, "demo-skill", report)) == incomplete(
            "demo-skill", 0, 4, DEMO_SHARD,
        )

    def test_should_not_count_a_read_file_from_another_shard_toward_this_shard(
        self, tmp_path, manifest, check,
    ):
        report = write_report(tmp_path, read_lines([*OTHER_SHARD, *DEMO_SHARD[:3]]))

        assert verdict(check(manifest, "demo-skill", report)) == incomplete(
            "demo-skill", 3, 4, [DEMO_SHARD[3]],
        )

    def test_should_count_a_shard_file_read_twice_as_one_file_read(
        self, tmp_path, manifest, check,
    ):
        report = write_report(tmp_path, read_lines([DEMO_SHARD[0]] * 4))

        assert verdict(check(manifest, "demo-skill", report)) == incomplete(
            "demo-skill", 1, 4, DEMO_SHARD[1:],
        )


class TestUsageErrors:
    @staticmethod
    @pytest.mark.parametrize(
        ("slug", "has_manifest", "has_report"),
        [
            pytest.param("unknown-skill", True, True, id="unknown-shard-slug"),
            pytest.param("demo", True, True, id="slug-prefix-of-a-real-shard"),
            pytest.param("demo-skill", False, True, id="missing-manifest-file"),
            pytest.param("demo-skill", True, False, id="missing-report-file"),
        ],
    )
    def test_should_exit_with_a_usage_error_on_stderr_when_an_input_cannot_be_resolved(
        tmp_path, slug, has_manifest, has_report, check,
    ):
        manifest = (
            write_manifest(tmp_path, {"demo-skill": DEMO_SHARD})
            if has_manifest else tmp_path / "absent-shards.txt"
        )
        report = (
            write_report(tmp_path, read_lines(DEMO_SHARD))
            if has_report else tmp_path / "absent-report.md"
        )

        result = check(manifest, slug, report)

        assert (result.returncode, result.stdout, result.stderr != "") == (2, "", True)

    def test_should_print_usage_on_help(self, check):
        result = check("--help")

        assert (result.returncode, result.stderr) == (0, "")
        assert "check-read-receipt.py <manifest-path> <shard-slug> <report-path>" in result.stdout

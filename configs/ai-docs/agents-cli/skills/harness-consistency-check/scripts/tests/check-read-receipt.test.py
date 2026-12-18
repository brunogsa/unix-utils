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
    manifest.write_text("\n\n".join(blocks) + "\n", encoding="utf-8")
    return manifest


def write_report(tmp_path, text):
    report = tmp_path / "child-report.md"
    report.write_text(text, encoding="utf-8")
    return report


def read_lines(paths):
    return "".join(f"[READ] {path}\n" for path in paths)


@pytest.fixture
def receipt_script():
    spec = importlib.util.spec_from_file_location("check-read-receipt", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def check(capsys, receipt_script):
    def run(*args):
        argv = list(map(str, args))
        status = receipt_script.main(argv)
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

    def test_should_read_accented_shard_names_and_paths_with_an_ascii_system_default(
        self, tmp_path, check, receipt_script, monkeypatch,
    ):
        def open_with_ascii_default(path, *, encoding=None):
            return open(path, encoding="ascii" if encoding is None else encoding)

        monkeypatch.setattr(receipt_script, "open", open_with_ascii_default, raising=False)
        path = f"{SKILLS_ROOT}/revisão/references/configuração.md"
        manifest = write_manifest(tmp_path, {"revisão": [path]})
        report = write_report(tmp_path, read_lines([path]))

        assert verdict(check(manifest, "revisão", report)) == (
            0, "OK revisão: 1/1 files read\n", "",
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

    def test_should_limit_the_receipt_to_file_entries_in_the_requested_shard(
        self, tmp_path, manifest, check,
    ):
        report = write_report(tmp_path, read_lines([*DEMO_SHARD, OTHER_SHARD[0]]))

        assert verdict(check(manifest, "other-skill", report)) == incomplete(
            "other-skill", 1, 2, [OTHER_SHARD[1]],
        )

    def test_should_count_a_shard_file_read_twice_as_one_file_read(
        self, tmp_path, manifest, check,
    ):
        report = write_report(tmp_path, read_lines([DEMO_SHARD[0]] * 4))

        assert verdict(check(manifest, "demo-skill", report)) == incomplete(
            "demo-skill", 1, 4, DEMO_SHARD[1:],
        )


class TestUsageErrors:
    @pytest.mark.parametrize(
        "slug",
        [
            pytest.param("unknown-skill", id="unknown-shard-slug"),
            pytest.param("demo", id="slug-prefix-of-a-real-shard"),
        ],
    )
    def test_should_identify_the_requested_slug_and_manifest_when_the_shard_is_unknown(
        self, tmp_path, manifest, slug, check,
    ):
        report = write_report(tmp_path, read_lines(DEMO_SHARD))

        assert verdict(check(manifest, slug, report)) == (
            2, "", f"Shard slug {slug!r} not found in manifest {manifest}\n",
        )

    @pytest.mark.parametrize("missing_input", ["shards.txt", "child-report.md"])
    def test_should_identify_the_unreadable_input_path_when_a_file_is_missing(
        self, tmp_path, missing_input, check,
    ):
        missing_path = tmp_path / missing_input
        if missing_input == "shards.txt":
            manifest = missing_path
            report = write_report(tmp_path, read_lines(DEMO_SHARD))
        else:
            manifest = write_manifest(tmp_path, {"demo-skill": DEMO_SHARD})
            report = missing_path

        result = check(manifest, "demo-skill", report)

        assert (result.returncode, result.stdout) == (2, "")
        assert result.stderr.startswith("Cannot read input: ")
        assert str(missing_path) in result.stderr

    def test_should_print_expected_arguments_and_help_hint_when_the_report_argument_is_missing(
        self, manifest, check,
    ):
        assert verdict(check(manifest, "demo-skill")) == (
            2, "", "Expected <manifest-path> <shard-slug> <report-path>. See --help.\n",
        )

    def test_should_print_usage_on_help(self, check):
        result = check("--help")

        assert (result.returncode, result.stderr) == (0, "")
        assert "check-read-receipt.py <manifest-path> <shard-slug> <report-path>" in result.stdout

import os
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest


GITHUB_REPO = "https://github.com/acme/review-app.git"
NON_GITHUB_REPO = "https://example.com/acme/review-app.git"
CLONE_OPTIONS = [
    "--no-checkout", "--template=", "--no-recurse-submodules",
    "-c", "core.hooksPath=/dev/null", "-c", "core.fsmonitor=false",
]
PULL_REF = "refs/pull/2875/head:refs/pinned/head"
BASE_REF = "refs/heads/feat/parent:refs/pinned/base"
REVIEW_DIRECTORY_REQUIRED = (
    "isolated Git commands after clone require an absolute review clone path", None
)
REVIEW_COMMAND_REQUIRED = ("isolated Git configuration is limited to PR review commands", None)


@pytest.fixture(autouse=True)
def clean_git_environment(monkeypatch):
    for name in tuple(os.environ):
        if name.startswith("GIT_"):
            monkeypatch.delenv(name)


@pytest.fixture
def review_policy(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parent))
    from git_review_policy import get_review_git_violation

    return get_review_git_violation


def _git_config_value(value):
    escaped = value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    return f'"{escaped}"'


def _create_review_checkout(
    path, *, hooks_paths=("/dev/null",), fsmonitors=("false",), origins=(GITHUB_REPO,), include_sections=(),
):
    environment = {
        **{name: value for name, value in os.environ.items() if not name.startswith("GIT_")},
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
    }
    subprocess.run(["git", "init", "-q", "--template=", str(path)], env=environment, check=True)
    include_path = _git_config_value(str(path / "review.gitconfig"))
    config_lines = [
        "[core]",
        *(f"\thooksPath = {_git_config_value(value)}" for value in hooks_paths),
        *(f"\tfsmonitor = {_git_config_value(value)}" for value in fsmonitors),
        '[remote "origin"]',
        *(f"\turl = {_git_config_value(value)}" for value in origins),
    ]
    for section in include_sections:
        config_lines.extend((f"[{section}]", f"\tpath = {include_path}"))
    with (path / ".git" / "config").open("a", encoding="utf-8") as config:
        config.write("\n".join(config_lines) + "\n")
    return str(path)


@pytest.fixture
def review_checkout(tmp_path):
    def create(**settings):
        return _create_review_checkout(tmp_path, **settings)

    return create


@pytest.fixture(scope="module")
def review_directory(tmp_path_factory):
    return _create_review_checkout(tmp_path_factory.mktemp("review-checkout"))


@pytest.mark.parametrize("credentials", [[], ["-c", "credential.helper=!gh auth git-credential"]])
def test_accepts_the_isolated_clone_of_a_github_repository(review_policy, tmp_path, credentials):
    args = [*CLONE_OPTIONS, *credentials, GITHUB_REPO, str(tmp_path / "review")]

    assert review_policy(subcommand="clone", args=args, git_dir=None) is None


@pytest.mark.parametrize(("options", "extra_args", "use_git_directory"), [
    pytest.param(["--no-checkout"], [], False, id="missing-safety-options"),
    pytest.param(CLONE_OPTIONS, ["extra"], False, id="extra-operand"),
    pytest.param(CLONE_OPTIONS, [], True, id="directory-override"),
])
def test_requires_the_isolated_clone_options_and_one_destination(
    review_policy, tmp_path, options, extra_args, use_git_directory,
):
    args = [*options, GITHUB_REPO, str(tmp_path / "review"), *extra_args]
    directory = str(tmp_path) if use_git_directory else None

    assert review_policy(subcommand="clone", args=args, git_dir=directory) == (
        "isolated git clone requires the PR review options and an explicit destination", "clone"
    )


@pytest.mark.parametrize(("url", "destination"), [
    pytest.param(NON_GITHUB_REPO, "/tmp/review", id="other-host"),
    pytest.param(GITHUB_REPO, "review", id="relative-destination"),
])
def test_requires_a_github_https_url_and_absolute_clone_destination(review_policy, url, destination):
    args = [*CLONE_OPTIONS, url, destination]

    assert review_policy(subcommand="clone", args=args, git_dir=None) == (
        "isolated git clone requires a GitHub HTTPS URL and an absolute destination", "clone"
    )


def test_rejects_review_git_commands_when_git_cannot_start(review_policy, monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))

    assert review_policy(subcommand="log", args=["--oneline"], git_dir=str(tmp_path)) == REVIEW_DIRECTORY_REQUIRED


def test_reads_review_configuration_without_inherited_global_or_system_config(review_policy, monkeypatch, tmp_path):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "user.gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "0")
    local_config = f"core.hookspath\n/dev/null\0core.fsmonitor\nfalse\0remote.origin.url\n{GITHUB_REPO}\0"
    git_command = ["git", "-C", str(tmp_path), "config", "--local", "--no-includes", "--null", "--list"]
    read_config = Mock(return_value=subprocess.CompletedProcess(git_command, 0, stdout=local_config))
    monkeypatch.setattr(subprocess, "run", read_config)

    assert review_policy(subcommand="status", args=[], git_dir=str(tmp_path)) is None

    assert read_config.call_args.args[0] == git_command
    environment = read_config.call_args.kwargs["env"]
    assert environment["GIT_CONFIG_GLOBAL"] == os.devnull
    assert environment["GIT_CONFIG_NOSYSTEM"] == "1"


def test_rejects_review_commands_when_reading_local_git_config_exceeds_two_seconds(review_policy, monkeypatch, tmp_path):
    read_config = Mock(side_effect=subprocess.TimeoutExpired(["git", "config"], 2))
    monkeypatch.setattr(subprocess, "run", read_config)

    assert review_policy(subcommand="status", args=[], git_dir=str(tmp_path)) == REVIEW_DIRECTORY_REQUIRED

    assert 0 < read_config.call_args.kwargs["timeout"] <= 2


@pytest.mark.parametrize("directory", [None, "review"])
def test_requires_an_absolute_repository_directory_for_inspection(review_policy, directory):
    assert review_policy(subcommand="status", args=[], git_dir=directory) == REVIEW_DIRECTORY_REQUIRED


def test_rejects_inspecting_a_directory_git_does_not_recognize_as_a_repository(review_policy, tmp_path):
    assert review_policy(subcommand="status", args=[], git_dir=str(tmp_path)) == REVIEW_DIRECTORY_REQUIRED


@pytest.mark.parametrize("settings", [
    pytest.param({"hooks_paths": ("hooks",)}, id="hooks-enabled"),
    pytest.param({"fsmonitors": ("true",)}, id="fsmonitor-enabled"),
    pytest.param({"origins": ()}, id="no-origin"),
    pytest.param({"origins": (GITHUB_REPO, GITHUB_REPO)}, id="multiple-origin-urls"),
    pytest.param({"origins": (NON_GITHUB_REPO,)}, id="other-host"),
    pytest.param({"include_sections": ("include",)}, id="config-include"),
    pytest.param({"include_sections": ('includeIf "gitdir:/tmp/review/"',)}, id="conditional-config-include"),
])
def test_requires_local_configuration_that_isolates_the_review_checkout(review_policy, review_checkout, settings):
    directory = review_checkout(**settings)

    assert review_policy(subcommand="status", args=[], git_dir=directory) == REVIEW_DIRECTORY_REQUIRED


def test_rejects_a_second_origin_url_even_when_its_value_spans_lines(review_policy, review_checkout):
    directory = review_checkout(origins=(GITHUB_REPO, f"{GITHUB_REPO}\narchive"))

    assert review_policy(subcommand="status", args=[], git_dir=directory) == REVIEW_DIRECTORY_REQUIRED


def test_accepts_fetching_the_pull_request_head_and_base_into_pinned_refs(review_policy, review_directory):
    args = ["--no-recurse-submodules", "origin", PULL_REF, BASE_REF]

    assert review_policy(subcommand="fetch", args=args, git_dir=review_directory) is None


@pytest.mark.parametrize("args", [
    pytest.param(["--no-recurse-submodules", "origin", PULL_REF], id="missing-base"),
    pytest.param(["--no-recurse-submodules", "upstream", PULL_REF, BASE_REF], id="other-remote"),
])
def test_requires_the_two_review_refs_to_be_fetched_from_origin(review_policy, review_directory, args):
    assert review_policy(subcommand="fetch", args=args, git_dir=review_directory) == (
        "isolated git fetch takes only the two PR review refspecs from origin", None
    )


@pytest.mark.parametrize("refs", [
    pytest.param(["refs/pull/2875/head:refs/heads/feat/review", BASE_REF], id="head-target"),
    pytest.param([PULL_REF, "refs/heads/feat/parent:refs/heads/feat/parent"], id="base-target"),
])
def test_rejects_fetching_into_refs_other_than_the_pinned_head_and_base(review_policy, review_directory, refs):
    args = ["--no-recurse-submodules", "origin", *refs]

    assert review_policy(subcommand="fetch", args=args, git_dir=review_directory) == (
        "isolated git fetch writes only the pinned PR head and base refs", None
    )


@pytest.mark.parametrize("args", [["--stat"], ["-"], ["--", "--output=review.patch"]])
def test_accepts_read_only_diff_options_and_literal_path_operands(review_policy, review_directory, args):
    assert review_policy(subcommand="diff", args=args, git_dir=review_directory) is None


@pytest.mark.parametrize(("arg", "option"), [
    pytest.param("--output=review=monthly.patch", "--output", id="unabbreviated-option"),
    pytest.param("--out=review.patch", "--out", id="abbreviated-option"),
])
def test_rejects_options_that_write_diff_output_to_a_file(review_policy, review_directory, arg, option):
    assert review_policy(subcommand="diff", args=[arg], git_dir=review_directory) == (
        f"option {option} is not allowed", "diff"
    )


def test_accepts_switching_to_the_review_branch_from_the_pinned_head(review_policy, review_directory):
    args = ["-c", "pr-2875", "refs/pinned/head"]

    assert review_policy(subcommand="switch", args=args, git_dir=review_directory) is None


@pytest.mark.parametrize(("command", "args"), [
    pytest.param("branch", ["pr-2875"], id="branch-command"),
    pytest.param("switch", ["pr-2875"], id="no-pinned-starting-point"),
    pytest.param("switch", ["-C", "pr-2875", "refs/pinned/head"], id="reset-branch"),
    pytest.param("switch", ["-c", "pr-2875", "refs/pinned/base"], id="base-starting-point"),
    pytest.param("switch", ["-c", "feat/review", "refs/pinned/head"], id="non-review-branch"),
])
def test_rejects_creating_branches_outside_the_pinned_review_flow(review_policy, review_directory, command, args):
    assert review_policy(subcommand=command, args=args, git_dir=review_directory) == REVIEW_COMMAND_REQUIRED

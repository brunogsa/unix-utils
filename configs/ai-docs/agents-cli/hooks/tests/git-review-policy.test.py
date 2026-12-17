from pathlib import Path


def test_rejects_review_git_commands_when_git_cannot_start(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "lib"))
    from git_review_policy import get_review_git_violation

    monkeypatch.setenv("PATH", str(tmp_path))

    assert get_review_git_violation(
        subcommand="log", args=["--oneline"], git_dir=str(tmp_path)
    ) == ("isolated Git commands after clone require an absolute review clone path", None)

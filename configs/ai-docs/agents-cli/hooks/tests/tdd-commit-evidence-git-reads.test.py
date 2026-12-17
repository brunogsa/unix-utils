from pathlib import Path


def test_requires_an_absolute_directory_for_a_leading_cd(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "lib"))
    from tdd_commit_evidence.git_reads import get_lone_reads

    assert get_lone_reads("cd review && git log", str(tmp_path)) is None
    assert get_lone_reads(f"cd {tmp_path} && git log", None) == [(str(tmp_path), "log")]

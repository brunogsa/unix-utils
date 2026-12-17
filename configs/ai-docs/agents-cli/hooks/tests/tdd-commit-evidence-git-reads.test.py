from importlib import import_module
from pathlib import Path


def test_requires_an_absolute_directory_for_a_leading_cd(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    git_reads = import_module("lib.tdd_commit_evidence.git_reads")

    assert git_reads.get_lone_reads("cd review && git log", str(tmp_path)) is None
    assert git_reads.get_lone_reads(f"cd {tmp_path} && git log", None) == [(str(tmp_path), "log")]

import json
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest


SKILLS = Path(__file__).resolve().parents[3]
GUIDE = SKILLS / "code-review-guide"
HEAD = "1" * 40
OLD = "2" * 40
BASE = "4" * 40
EXAMPLE = (GUIDE / "references/evidence-section.md").read_text(encoding="utf-8")
EVIDENCE = EXAMPLE.split("\x60\x60\x60markdown\n", 1)[1].split("\x60\x60\x60", 1)[0]
CHECK = runpy.run_path(str(GUIDE / "scripts/check-evidence-section.py"))["check_evidence"]
STAMP = runpy.run_path(str(SKILLS / "quality-gate/scripts/pr-review-stamp.py"))
PUBLISH = runpy.run_path(str(GUIDE / "scripts/publish-review-guide.py"))["publish"]


def test_authored_and_comment_modes_share_one_valid_evidence_section():
    CHECK("## Contexto do PR\n\nMudança de compra.\n\n" + EVIDENCE, "Medium")
    CHECK(EVIDENCE + f"\n<!-- quality-gate-reviewed-commit: {OLD} -->\n", "Medium")


@pytest.mark.parametrize(
    ("old", "replacement", "violation"),
    [
        ("<details>\n<summary>Testes", "<details open>\n<summary>Testes", "collapsed"),
        ("#### Preexistentes", "#### Outros", "both test groups"),
        ("Commit: \x600123456789abcdef0123456789abcdef01234567\x60", "", "title, level and commit"),
        ("Cenários sem cobertura", "Guia de review", "coverage|Cenários"),
        ("Nível 2 de 6", "validado", "delivery category"),
        ("Risco: Médio", "Risco: Baixo", "Risco: Médio"),
    ],
)
def test_invalid_evidence_is_rejected(old, replacement, violation):
    with pytest.raises(ValueError, match=violation):
        CHECK(EVIDENCE.replace(old, replacement, 1), "Medium")


def test_low_guide_cannot_recommend_files():
    with pytest.raises(ValueError, match="cap of 0 files"):
        CHECK(EVIDENCE.replace("Risco: Médio", "Risco: Baixo"), "Low")


def test_manual_claim_without_verified_commit_stays_at_step_one():
    manual = "<summary>Evidências manuais</summary>\n\n- Nenhum."
    claim = "<summary>Evidências manuais</summary>\n\n- Claim · Commit: desconhecido · Nível 1"
    CHECK(EVIDENCE.replace(manual, claim), "Medium")
    with pytest.raises(ValueError, match="step-1"):
        CHECK(EVIDENCE.replace(manual, claim.replace("Nível 1", "Nível 6")), "Medium")


def test_legacy_review_migrates_without_using_an_evidence_or_snapshot_commit():
    body = [
        f"Snapshot do PR: \x60{HEAD}\x60",
        f"- Claim · Commit: \x60{HEAD}\x60",
        "## Unreviewed commits",
        "",
        f"Reviewed commit: {OLD}",
        "- follow-up",
        "<!-- linear-review-link -->",
        "<p><a href=\"https://example.org\">Review in Linear</a></p>",
    ]
    hidden, legacy = STAMP["review_metadata"](body)
    commit = STAMP["find_commit"](body, hidden, legacy)
    migrated = STAMP["render_body"](body, hidden, legacy, commit)
    assert commit == OLD
    assert "Unreviewed commits" not in migrated
    assert "linear-review-link" in migrated
    assert f"<!-- quality-gate-reviewed-commit: {OLD} -->" in migrated


def test_marker_inside_a_fenced_artifact_does_not_count_as_a_review():
    body = ["\x60\x60\x60text", f"<!-- quality-gate-reviewed-commit: {HEAD} -->", "\x60\x60\x60"]
    hidden, legacy = STAMP["review_metadata"](body)
    assert STAMP["find_commit"](body, hidden, legacy) is None


class GitHub:
    def __init__(self):
        self.sha = HEAD
        self.base = BASE
        self.saved = None
        self.fail_post = False
        self.move_after_post = False
        self.move_base_after_post = False
        self.posts = 0

    def request(self, command, *, input=None, text):
        assert command[:2] == ["gh", "api"]
        if "--method" in command:
            self.posts += 1
            if self.fail_post:
                raise OSError("post failed")
            body = json.loads(input)["body"]
            self.saved = {"id": 3, "user": {"id": 4}, "body": body, "html_url": "comment-url"}
            if self.move_after_post:
                self.sha = OLD
            if self.move_base_after_post:
                self.base = OLD
            return json.dumps(self.saved)
        if command[-1] == "user":
            return '{"id": 4}'
        if "--paginate" in command:
            return json.dumps([[self.saved]] if self.saved else [[]])
        if command[-1].endswith("/comments/3"):
            return json.dumps(self.saved)
        return json.dumps({"state": "open", "head": {"sha": self.sha}, "base": {"sha": self.base}})


@pytest.fixture
def github(monkeypatch):
    fake = GitHub()
    monkeypatch.setattr("subprocess.check_output", fake.request)
    return fake


def publish_guide(base=None):
    args = SimpleNamespace(repo="owner/repo", number=1, head=HEAD, base=base, basis="3" * 64)
    return PUBLISH(args, f"Snapshot do PR: \x60{HEAD}\x60\n\n{EVIDENCE}")


def test_publication_reads_back_and_reuses_the_existing_snapshot(github):
    first = publish_guide()
    retry = publish_guide()
    assert github.posts == 1
    assert first == retry
    assert retry["url"] == "comment-url"
    assert retry["body"] == github.saved["body"]
    CHECK(retry["body"], "Medium")


def test_publication_failure_does_not_return_a_verified_guide(github):
    github.fail_post = True
    with pytest.raises(OSError, match="post failed"):
        publish_guide()


def test_head_movement_before_or_during_post_stops_publication(github):
    github.sha = OLD
    with pytest.raises(ValueError, match="expected open"):
        publish_guide()
    assert github.posts == 0

    github.sha = HEAD
    github.move_after_post = True
    with pytest.raises(ValueError, match="expected open"):
        publish_guide()
    assert github.posts == 1


def test_base_movement_before_or_during_post_stops_pinned_snapshot_publication(github):
    github.base = OLD
    with pytest.raises(ValueError, match="PR base"):
        publish_guide(base=BASE)
    assert github.posts == 0

    github.base = BASE
    github.move_base_after_post = True
    with pytest.raises(ValueError, match="PR base"):
        publish_guide(base=BASE)
    assert github.posts == 1

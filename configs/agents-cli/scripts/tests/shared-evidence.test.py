import json
import runpy
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest


SCRIPTS = Path(__file__).resolve().parents[1]
CHECKOUT_SCRIPTS = SCRIPTS.parent if SCRIPTS.name == "mutants" else SCRIPTS
SKILLS = CHECKOUT_SCRIPTS.parent / "skills"
GUIDE = SKILLS / "code-review-guide"
HEAD = "1" * 40
OLD = "2" * 40
BASE = "4" * 40
LIVE_BASE = "5" * 40
EXAMPLE = (SKILLS / "pr-proof-section/references/evidence-section.md").read_text(encoding="utf-8")
EVIDENCE = EXAMPLE.split("\x60\x60\x60markdown\n", 1)[1].split("\x60\x60\x60", 1)[0]
SCALE = "Nível 2 (inspeção de código) / Nível 6 (execução com o provedor real)"
LEGACY_SCALE = "Nível 2 de 6 · Inspeção de código rumo à execução em ambiente real."
GAP_REASON = "**Falta para o nível exigido** Falta executar o fluxo com o provedor real."
MANUAL_STAMP = f"Commit: `{HEAD}` · Nível 5"
MANUAL_RUN = f"<details>\n<summary>Consulta ao provedor</summary>\n{MANUAL_STAMP}\n</details>"
EVIDENCE_CHECKER = runpy.run_path(
    str(SCRIPTS / "check-proof-section.py"), run_name="check-proof-section",
)
CHECK = EVIDENCE_CHECKER["check_evidence"]
COMMENT_CONTENT = EVIDENCE_CHECKER["comment_content"]
PUBLISH = runpy.run_path(str(GUIDE / "scripts/publish-review-guide.py"))["publish"]


def test_authored_and_comment_modes_share_one_valid_evidence_section():
    CHECK(COMMENT_CONTENT(wrapped_guide(), HEAD), "Medium")
    CHECK(EVIDENCE + f"\n<!-- quality-gate-reviewed-commit: {OLD} -->\n", "Medium")


@pytest.mark.parametrize(
    ("old", "replacement", "violation"),
    [
        ("<details>\n<summary>Resultados", "<details open>\n<summary>Resultados", "collapsed"),
        ("#### Preexistentes", "#### Outros", "both test groups"),
        ("Commit: \x600123456789abcdef0123456789abcdef01234567\x60", "", "title, level and commit"),
        ("### Lacunas de verificação", "### Guia de review", "evidence headings"),
        (SCALE, "validado", "delivery category"),
        (SCALE, "Nível 2 () / Nível 6 ()", "delivery category"),
        ("Risco: Médio", "Risco: Baixo", "Risco: Médio"),
    ],
)
def test_invalid_evidence_is_rejected(old, replacement, violation):
    with pytest.raises(ValueError, match=violation):
        CHECK(EVIDENCE.replace(old, replacement, 1), "Medium")


@pytest.mark.parametrize(
    ("next_line", "entry"),
    [
        pytest.param(
            "#### Novos ou alterados",
            "- rejects a used quote (Nível 2)",
            id="missing-quoted-title",
        ),
        pytest.param(
            "#### Novos ou alterados",
            "- `rejects a used quote`",
            id="missing-proof-level",
        ),
        pytest.param(
            "##### [checkout.spec.ts]",
            f"- `rejects a used quote` (Nível 2) · Commit: `{HEAD}`",
            id="stamped-test-without-file",
        ),
    ],
)
def test_automated_evidence_requires_a_file_quoted_title_and_level_for_every_test(next_line, entry):
    evidence = EVIDENCE.replace(next_line, f"{entry}\n\n{next_line}", 1)
    with pytest.raises(ValueError, match="test needs a file, quoted title, level and commit"):
        CHECK(evidence, "Medium")


def test_low_guide_cannot_recommend_production_files():
    with pytest.raises(ValueError, match="cap of 0 files"):
        CHECK(EVIDENCE.replace("Risco: Médio", "Risco: Baixo"), "Low")


def guide_with_recommendations(label, recommendations):
    before, guide = EVIDENCE.split("<summary>Arquivos recomendados</summary>\n\n", 1)
    return (
        before.replace("Risco: Médio", f"Risco: {label}")
        + "<summary>Arquivos recomendados</summary>\n\n"
        + "\n".join(recommendations)
        + "\n\n</details>"
        + guide.split("</details>", 1)[1]
    )


def recommend_file(path, label=None):
    return f"- [{label or path}:42](https://github.com/owner/repo/blob/abc1234/{path}#L42) Verificar o fluxo de compra."


def recommendation_error(evidence, tier):
    try:
        CHECK(evidence, tier)
    except ValueError as error:
        return str(error)
    return None


@pytest.fixture
def check_draft(tmp_path):
    def run(evidence):
        body = tmp_path / "draft.md"
        body.write_text(evidence, encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "check-proof-section.py"), "--risk", "Unknown", str(body)],
            capture_output=True,
            encoding="utf-8",
        )

    return run


def test_unknown_risk_accepts_four_production_files_labeled_nao_avaliado(check_draft):
    paths = ["checkout.ts", "provider.ts", "orders.ts", "billing.py"]
    evidence = guide_with_recommendations("Não avaliado", [recommend_file(path) for path in paths])

    result = check_draft(evidence)

    assert result.returncode == 0, result.stderr


def test_unknown_risk_rejects_a_fifth_production_file(check_draft):
    paths = ["checkout.ts", "provider.ts", "orders.ts", "billing.py", "payments.py"]
    evidence = guide_with_recommendations("Não avaliado", [recommend_file(path) for path in paths])

    result = check_draft(evidence)

    assert result.returncode == 1
    assert "cap of 4 files" in result.stderr


def test_unknown_risk_rejects_a_draft_labeled_alto(check_draft):
    result = check_draft(EVIDENCE.replace("Risco: Médio", "Risco: Alto"))

    assert result.returncode == 1
    assert "Risco: Não avaliado" in result.stderr


@pytest.mark.parametrize(
    ("tier", "risk_label", "code_files"),
    [
        ("Low", "Baixo", []),
        ("Medium", "Médio", ["checkout.ts", "provider.ts"]),
        ("High", "Alto", ["checkout.ts", "provider.ts", "orders.ts", "billing.py"]),
    ],
)
def test_test_recommendations_do_not_use_the_code_file_allowance(tier, risk_label, code_files):
    test_files = [
        "src/checkout.spec.ts",
        "tests/checkout.test.py",
        "src/provider.integration.spec.ts",
        "src/checkout.e2e.test.ts",
        "integration/checkout.integration.spec.ts",
        "e2e/checkout.e2e.test.ts",
    ]
    recommendations = [recommend_file(path) for path in test_files + code_files]
    evidence = guide_with_recommendations(risk_label, recommendations)
    assert recommendation_error(evidence, tier) is None


@pytest.mark.parametrize(
    ("path", "label"),
    [
        ("orders.ts", "orders.test.ts"),
        ("checkout.test.ts/orders.ts", "orders.ts"),
        ("orders.ts?name=orders.test.ts", "orders.ts"),
        ("integration/orders.ts", "orders.ts"),
    ],
    ids=["misleading-label", "test-like-parent", "test-like-query", "integration-directory-only"],
)
def test_one_excess_production_file_still_fails_with_tests_in_the_guide(path, label):
    recommendations = [
        recommend_file("checkout.spec.ts"),
        recommend_file("checkout.ts"),
        recommend_file("provider.ts"),
        recommend_file(path, label),
    ]
    evidence = guide_with_recommendations("Médio", recommendations)
    assert recommendation_error(evidence, "Medium") == "review guide exceeds the Medium cap of 2 files"


def test_high_risk_rejects_a_fifth_production_file_even_with_test_recommendations():
    paths = [
        "checkout.spec.ts",
        "tests/billing.test.py",
        "checkout.ts",
        "provider.ts",
        "orders.ts",
        "billing.py",
        "payments.py",
    ]
    evidence = guide_with_recommendations("Alto", [recommend_file(path) for path in paths])
    assert recommendation_error(evidence, "High") == "review guide exceeds the High cap of 4 files"


def test_a_test_file_recommendation_still_needs_its_paragraph():
    link = "- [checkout.spec.ts:42](https://github.com/owner/repo/blob/abc1234/checkout.spec.ts#L42)"
    evidence = guide_with_recommendations("Baixo", [link])
    assert recommendation_error(evidence, "Low") == "a file recommendation needs a link followed by a paragraph"


def test_recommended_file_needs_a_paragraph_next_to_its_link():
    link = "[checkout.ts:42](https://github.com/owner/repo/blob/abc1234/checkout.ts#L42)"
    without_description = EVIDENCE.replace(link + " ", link + "\n")
    with pytest.raises(ValueError, match="recommendation needs a link followed by a paragraph"):
        CHECK(without_description, "Medium")


def test_manual_claim_without_verified_commit_stays_at_step_one():
    manual = "### Evidências manuais\n\n- Nenhum."
    claim = "### Evidências manuais\n\n- Claim · Commit: desconhecido · Nível 1"
    CHECK(EVIDENCE.replace(manual, claim), "Medium")
    with pytest.raises(ValueError, match="step-1"):
        CHECK(EVIDENCE.replace(manual, claim.replace("Nível 1", "Nível 6")), "Medium")


def evidence_with_manual_runs(*runs):
    heading = "### Evidências manuais\n\n"
    return EVIDENCE.replace(heading + "- Nenhum.", heading + "\n\n".join(runs), 1)


def test_each_manual_run_requires_its_own_proof_stamp():
    unstamped = "<details>\n<summary>Reenvio ao provedor</summary>\n</details>"
    with pytest.raises(ValueError, match="manual run needs a commit and proof level"):
        CHECK(evidence_with_manual_runs(MANUAL_RUN, unstamped), "Medium")


def test_a_stamped_manual_run_can_contain_nested_evidence():
    nested = "<details>\n<summary>Resposta do provedor</summary>\nCotação recebida.\n</details>"
    run = MANUAL_RUN.replace(MANUAL_STAMP, f"{MANUAL_STAMP}\n{nested}\nConsulta concluída.")
    CHECK(evidence_with_manual_runs(run), "Medium")


def test_a_manual_run_rejects_a_second_proof_stamp():
    run = MANUAL_RUN.replace(MANUAL_STAMP, f"{MANUAL_STAMP}\nCommit: `{OLD}` · Nível 5")
    with pytest.raises(ValueError, match="manual run has more than one commit stamp"):
        CHECK(evidence_with_manual_runs(run), "Medium")


class GitHub:
    def __init__(self):
        self.sha = HEAD
        self.base = BASE
        self.live_base = LIVE_BASE
        self.saved = None
        self.fail_post = False
        self.move_after_post = False
        self.move_base_after_post = False
        self.move_live_base_after_post = False
        self.posts = 0

    def request(self, command, *, input=None, text):
        assert command[:2] == ["gh", "api"]
        if "--method" in command:
            return self._post_comment(input)
        if command[-1] == "user":
            return '{"id": 4}'
        if "--paginate" in command:
            return json.dumps([[self.saved]] if self.saved else [[]])
        if command[-1].endswith("/comments/3"):
            return json.dumps(self.saved)
        if command[-1].endswith("/git/ref/heads/main"):
            return json.dumps({"ref": "refs/heads/main", "object": {"type": "commit", "sha": self.live_base}})
        return json.dumps({
            "state": "open",
            "head": {"sha": self.sha},
            "base": {"sha": self.base, "ref": "main"},
        })

    def _post_comment(self, request_body):
        self.posts += 1
        if self.fail_post:
            raise OSError("post failed")
        assert isinstance(request_body, str)
        body = json.loads(request_body)["body"]
        self.saved = {"id": 3, "user": {"id": 4}, "body": body, "html_url": "comment-url"}
        if self.move_after_post:
            self.sha = OLD
        if self.move_base_after_post:
            self.base = OLD
        if self.move_live_base_after_post:
            self.live_base = OLD
        return json.dumps(self.saved)


@pytest.fixture
def github(monkeypatch):
    fake = GitHub()
    monkeypatch.setattr("subprocess.check_output", fake.request)
    return fake


def wrapped_guide():
    return (
        f"<details>\n<summary>Snapshot do PR: <code>{HEAD}</code></summary>\n\n"
        f"## Contexto do PR\n\nMudança de compra.\n\n{EVIDENCE.rstrip()}\n\n</details>"
    )


def test_comment_needs_one_closed_wrapper_at_the_pinned_snapshot():
    with pytest.raises(ValueError, match="snapshot"):
        COMMENT_CONTENT(wrapped_guide(), OLD)
    with pytest.raises(ValueError, match="collapsed|wrapper"):
        COMMENT_CONTENT(wrapped_guide().replace("<details>", "<details open>", 1), HEAD)
    with pytest.raises(ValueError, match="wrapper|unclosed"):
        COMMENT_CONTENT(wrapped_guide().removesuffix("</details>"), HEAD)


def test_proof_shortfall_needs_a_visible_reason():
    with pytest.raises(ValueError, match="shortfall"):
        CHECK(EVIDENCE.replace(GAP_REASON, ""), "Medium")


def test_required_level_met_has_two_described_levels_and_needs_no_gap_reason():
    met = SCALE.replace("Nível 2 (inspeção de código)", "Nível 6 (resposta do provedor em QA)")
    CHECK(EVIDENCE.replace(SCALE, met).replace(GAP_REASON, ""), "Medium")


def test_unknown_evidence_level_preserves_the_target_and_gap_reason():
    unknown = SCALE.replace("Nível 2 (inspeção de código)", "Nível não aferido")
    CHECK(EVIDENCE.replace(SCALE, unknown), "Medium")
    with pytest.raises(ValueError, match="shortfall"):
        CHECK(EVIDENCE.replace(SCALE, unknown).replace(GAP_REASON, ""), "Medium")


def test_legacy_evidence_remains_readable():
    CHECK(EVIDENCE.replace(SCALE, LEGACY_SCALE), "Medium")


def test_scaled_evidence_rejects_binary_labels_in_authored_gaps():
    old_gap = "- Recusa pelo provedor · Nível 2 (inspeção de código) / Nível 6 (execução em QA)"
    for label in ("NOT PROVEN", "PROVEN"):
        binary = EVIDENCE.replace(old_gap, f"- {label}: recusa pelo provedor real.")
        with pytest.raises(ValueError, match="binary proof label"):
            CHECK(binary, "Medium")


def test_scaled_evidence_preserves_binary_labels_in_captured_output():
    evidence = "\n".join((
        '<a id="scenario-1"></a>',
        "<details>",
        "<summary>Scenario 1 - Consulta ao provedor</summary>",
        "",
        f"Commit: `{HEAD}` · Nível 5",
        "",
        "```text",
        "NOT PROVEN: legacy command output",
        "```",
        "",
        "</details>",
    ))
    CHECK(EVIDENCE.replace("### Evidências manuais\n\n- Nenhum.", f"### Evidências manuais\n\n{evidence}"), "Medium")


def test_pending_deploy_evidence_keeps_the_owner_and_timing():
    pending = (
        "#### Após o deploy\n\n"
        "- Leitura da regra no Stage · Nível não aferido / Nível 6 (leitura no Stage) "
        "· Responsável: Integrações · Quando: após o deploy.\n\n"
    )
    section = EVIDENCE.replace("### Nível de risco", pending + "### Nível de risco")
    CHECK(section, "Medium")
    for field in (" · Responsável: Integrações", " · Quando: após o deploy."):
        with pytest.raises(ValueError, match="owner and timing"):
            CHECK(section.replace(field, ""), "Medium")


def publish_guide(base=None):
    args = SimpleNamespace(
        repo="owner/repo", number=1, head=HEAD, base=base, basis="3" * 64, snapshot=None
    )
    return PUBLISH(args, wrapped_guide())


def test_publication_reads_back_and_reuses_the_existing_snapshot(github):
    first = publish_guide()
    retry = publish_guide()
    assert github.posts == 1
    assert first == retry
    assert retry["url"] == "comment-url"
    assert retry["body"] == github.saved["body"]
    CHECK(COMMENT_CONTENT(retry["body"], HEAD), "Medium")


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


@pytest.mark.parametrize("move_before_post", [True, False])
def test_live_target_movement_stops_publication_even_with_unchanged_pr_base(
    move_before_post, github, tmp_path
):
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({
        "repository": "owner/repo",
        "number": 1,
        "head_sha": HEAD,
        "reported_base_sha": BASE,
        "base_sha": LIVE_BASE,
        "base_ref": "main",
    }))
    args = SimpleNamespace(
        repo="owner/repo", number=1, head=HEAD, base=None, basis="3" * 64, snapshot=snapshot
    )
    if move_before_post:
        github.live_base = OLD
    else:
        github.move_live_base_after_post = True

    with pytest.raises(ValueError, match="live target"):
        PUBLISH(args, wrapped_guide())

    assert github.posts == (0 if move_before_post else 1)

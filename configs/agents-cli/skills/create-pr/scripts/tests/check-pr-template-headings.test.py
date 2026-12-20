import os
import subprocess
from pathlib import Path

import pytest
from child_process_env import with_coverage_collector_variables


CHECKER = Path(__file__).resolve().parents[1] / "check-pr-template-headings.py"
EM_SPACE = "\u2003"
TEMPLATE = """### Link do Linear

- [ACME-XXX](https://linear.app/acme/issue/ACME-XXX/)

### Contexto do PR

<!--
Use esse espaço para explicar brevemente aos revisores o que eles precisam saber
-->

#### Lista do que foi feito:

#### Sobre a solução

### Checklist

- [ ] Foi testado localmente

### Imagens, PrintScreens, vídeos

### Referências: artigos, documentação"""


def local_env(**locale: str) -> dict[str, str]:
    return with_coverage_collector_variables({"PATH": os.environ.get("PATH", os.defpath), **locale})


def write_markdown(path: Path, content: str) -> Path:
    path.write_bytes((content + "\n").encode())
    return path


def run_checker(*paths: Path, env: dict[str, str]) -> tuple[int, bytes, bytes]:
    result = subprocess.run([CHECKER, *paths], env=env, capture_output=True, check=False)
    return result.returncode, result.stdout, result.stderr


def passed(count: int) -> tuple[int, bytes, bytes]:
    return 0, b"PASS: all %d template headings present, in template order\n" % count, b""


def mismatch(count: int, diagnostic: str) -> tuple[int, bytes, bytes]:
    output = b"FAIL: the body does not hold the %d template headings in order\n" % count
    return 1, output, (diagnostic + "\n").encode()


@pytest.mark.parametrize(
    ("body", "template", "expected"),
    [
        pytest.param(
            """### Link do Linear

- [ACME-1042](https://linear.app/acme/issue/ACME-1042/)

### Contexto do PR

Adds a dependency failures alarm.

#### Lista do que foi feito:

- Adds the alarm

#### Sobre a solução

##### Funcionais

##### Técnicas

### Checklist

- [x] Foi testado localmente

### Evidências

12 tests added.

### Imagens, PrintScreens, vídeos

### Referências: artigos, documentação

## Apêndice - leitura opcional

### Technical Decisions""",
            TEMPLATE,
            passed(7),
            id="extra-headings",
        ),
        pytest.param(
            """### Link do Linear

### Contexto do PR

#### Lista do que foi feito:

### Checklist

### Imagens, PrintScreens, vídeos

### Referências: artigos, documentação""",
            TEMPLATE,
            mismatch(7, 'missing: "#### Sobre a solução"'),
            id="missing-heading",
        ),
        pytest.param(
            """### Link do Linear

### Contexto do PR

#### Lista do que foi feito:

#### Sobre a solução

### Imagens, PrintScreens, vídeos

### Checklist

### Referências: artigos, documentação""",
            TEMPLATE,
            mismatch(
                7,
                'out of order: "### Imagens, PrintScreens, vídeos" '
                'must come after "### Checklist", as in the template',
            ),
            id="out-of-order",
        ),
        pytest.param(
            "### Notes\n### Checklist",
            "### Notes\n### Checklist\n### Notes",
            mismatch(3, 'missing: "### Notes"'),
            id="missing-repeat",
        ),
        pytest.param(
            "### Notes\n### Notes\n### Checklist",
            "### Notes\n### Checklist\n### Notes",
            mismatch(
                3,
                'out of order: "### Notes" must come after "### Checklist", as in the template',
            ),
            id="misplaced-repeat",
        ),
        pytest.param(
            "### Link do Linear\n\n### Checklist",
            "### Link do Linear\n\n```markdown\n### Exemplo de seção\n```\n\n### Checklist",
            passed(2),
            id="template-fence",
        ),
        pytest.param(
            "### Link do Linear\n\n```markdown\n### Checklist\n```",
            "### Link do Linear\n\n### Checklist",
            mismatch(2, 'missing: "### Checklist"'),
            id="body-fence",
        ),
        pytest.param(
            "````markdown\n```\n### Checklist\n````",
            "### Checklist",
            mismatch(1, 'missing: "### Checklist"'),
            id="shorter-fence-marker",
        ),
        pytest.param(
            "### Checklist",
            "   ~~~markdown\n```\n### Example only\n  ~~~\n### Checklist",
            passed(1),
            id="other-fence-marker",
        ),
    ],
)
def test_heading_verdict(tmp_path, body, template, expected):
    body_path = write_markdown(tmp_path / "body.md", body)
    template_path = write_markdown(tmp_path / "template.md", template)

    assert run_checker(body_path, template_path, env=local_env(LC_ALL="C")) == expected


@pytest.mark.parametrize(
    ("body_name", "template_name", "invalid_name", "template"),
    [
        pytest.param(
            "does-not-exist.md", "template.md", "does-not-exist.md", TEMPLATE, id="missing-body"
        ),
        pytest.param(".", "template.md", ".", "### Checklist", id="body-is-directory"),
        pytest.param("body.md", ".", ".", "### Checklist", id="template-is-directory"),
    ],
)
def test_unreadable_input(tmp_path, body_name, template_name, invalid_name, template):
    write_markdown(tmp_path / "body.md", "### Checklist")
    write_markdown(tmp_path / "template.md", template)
    invalid_path = os.fsencode(tmp_path / invalid_name)
    body_path = tmp_path / body_name
    template_path = tmp_path / template_name

    assert run_checker(body_path, template_path, env=local_env(LC_ALL="C")) == (
        2,
        b"",
        b"error: file not found or unreadable: %s\n" % invalid_path,
    )


def test_missing_template_argument(tmp_path):
    body = write_markdown(tmp_path / "body.md", "### Link do Linear")

    assert run_checker(body, env=local_env(LC_ALL="C")) == (
        2,
        b"",
        b"error: expected <body-file> <template-file>, got 1 argument(s)\n",
    )


@pytest.mark.parametrize(
    ("env", "heading", "expected"),
    [
        pytest.param(
            local_env(LC_ALL="C.UTF-8"),
            f"###{EM_SPACE}Notes",
            mismatch(1, f'missing: "###{EM_SPACE}Notes"'),
            id="utf8-separator",
        ),
        pytest.param(
            local_env(LC_ALL="C.UTF-8"), f"### Notes{EM_SPACE}", passed(1), id="utf8-trailing"
        ),
        pytest.param(
            local_env(LC_ALL="C"), f"###{EM_SPACE}Notes", passed(0), id="c-lc-all-separator"
        ),
        pytest.param(
            local_env(LC_ALL="C"),
            f"### Notes{EM_SPACE}",
            mismatch(1, f'missing: "### Notes{EM_SPACE}"'),
            id="c-lc-all-trailing",
        ),
        pytest.param(local_env(LANG="C"), f"###{EM_SPACE}Notes", passed(0), id="c-lang-separator"),
        pytest.param(
            local_env(LANG="C"),
            f"### Notes{EM_SPACE}",
            mismatch(1, f'missing: "### Notes{EM_SPACE}"'),
            id="c-lang-trailing",
        ),
    ],
)
def test_heading_whitespace(tmp_path, env, heading, expected):
    body = write_markdown(tmp_path / "body.md", "### Notes")
    template = write_markdown(tmp_path / "template.md", heading)

    assert run_checker(body, template, env=env) == expected


@pytest.mark.parametrize("locale_name", ["C", "C.UTF-8"])
def test_fence_tail_blank_class(tmp_path, locale_name):
    body = write_markdown(tmp_path / "body.md", f"```\ncode\n```{EM_SPACE}\n### Notes")
    template = write_markdown(tmp_path / "template.md", "### Notes")
    env = local_env(LC_ALL=locale_name)

    # Bash gives an independent answer for the host locale's
    # POSIX blank class.
    blank = subprocess.run(
        ["/bin/bash", "-c", "[[ $1 =~ ^[[:blank:]]$ ]]", "_", EM_SPACE],
        env=env,
        capture_output=True,
        check=False,
    )
    assert blank.returncode in (0, 1), blank.stderr
    expected = passed(1) if blank.returncode == 0 else mismatch(1, 'missing: "### Notes"')

    assert run_checker(body, template, env=env) == expected

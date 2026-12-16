import os
import pwd
import shutil
import subprocess
import sys
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from child_process_env import with_coverage_collector_variables


CHECKER = Path(__file__).resolve().parents[1] / "check-report.py"
C_LOCALE = {"LC_ALL": "C"}
SUMMARY = "## Resumo executivo\n"
FENCE = "```"
RESOLVED = "**Resolvidos desde o último relatório:**"


@pytest.fixture(scope="module")
def run_checker(tmp_path_factory):
    interpreter_directory = tmp_path_factory.mktemp("report-checker-python")
    (interpreter_directory / "python3").symlink_to(sys.executable)
    cli_path = os.pathsep.join((str(interpreter_directory), os.defpath))

    def run(*args, locale=C_LOCALE):
        return subprocess.run(
            [CHECKER, *args],
            env=with_coverage_collector_variables({"PATH": cli_path, **locale}),
            capture_output=True,
            check=False,
            timeout=10,
        )

    return run


def write_report(directory, content):
    report = directory / "review.md"
    report.write_bytes(content.encode("utf-8"))
    return report


def report_with_words(target, tiers):
    report = (
        "# Revisão técnica: Guia de exemplo\n\n"
        "**Fonte revisada:** documento-exemplo.md\n\n"
        "Olá, time! Segue a revisão do documento.\n\n"
        f"{SUMMARY}\n"
        "Veredito de exemplo.\n"
    )
    for tier in tiers:
        report += f"\n## {tier}\n\n### Achado de exemplo\n\n"
        report += "- **Lacuna:** falta descrever o formato da resposta.\n"
    padding = target - len(report.split())
    assert padding >= 0
    return report + "palavra " * padding + "\n"


def assert_report(result, status, words):
    assert (result.returncode, result.stdout, result.stderr) == (
        status,
        f"words={words}\n".encode("ascii"),
        b"",
    )


def assert_usage_error(result):
    assert (result.returncode, result.stdout) == (3, b"")


@pytest.mark.parametrize(
    ("target", "tiers", "status"),
    [
        pytest.param(120, ("Bloqueia", "Gera dúvida", "Boa prática"), 0,
                     id="ordered-tiers-within-budget"),
        pytest.param(90, ("Bloqueia", "Boa prática"), 0,
                     id="absent-middle-tier"),
        pytest.param(2400, ("Bloqueia", "Gera dúvida", "Boa prática"), 0,
                     id="exactly-at-budget"),
        pytest.param(2401, ("Bloqueia", "Gera dúvida", "Boa prática"), 1,
                     id="one-word-over-budget"),
        pytest.param(2600, ("Bloqueia",), 1,
                     id="over-budget-with-one-tier"),
        pytest.param(100, ("Gera dúvida", "Boa prática"), 0,
                     id="accented-tier-headings"),
        pytest.param(100, ("Boa prática", "Bloqueia"), 2,
                     id="tier-out-of-order"),
        pytest.param(100, ("Bloqueia", "Bloqueia"), 2,
                     id="duplicate-tier"),
        pytest.param(100, ("Bloqueia", "Gera dúvida", "Bloqueia"), 2,
                     id="first-tier-repeated-after-another-tier"),
        pytest.param(2600, ("Boa prática", "Bloqueia"), 2,
                     id="wrong-order-takes-precedence-over-word-budget"),
        pytest.param(100, ("Bloqueia", "Gera Duvida"), 2,
                     id="foreign-second-level-heading"),
    ],
)
def test_report_status_reflects_tier_order_and_word_budget(run_checker, tmp_path, target, tiers, status):
    report = write_report(tmp_path, report_with_words(target, tiers))
    assert_report(run_checker(report), status, target)


@pytest.mark.parametrize(
    ("body", "status"),
    [
        pytest.param("\nVeja a Boa prática descrita abaixo.\nBloqueia\n### Bloqueia\n", 0,
                     id="tier-name-and-third-level-heading-in-body"),
        pytest.param(f"\n{RESOLVED}" + " item" * 25 + "\n", 2,
                     id="resolved-summary-at-thirty-words"),
        pytest.param(f"\n{RESOLVED}" + " item" * 24 + "\n", 0,
                     id="resolved-summary-at-twenty-nine-words"),
        pytest.param(f"\n- {RESOLVED}" + " item" * 41 + "\n", 2,
                     id="overlong-bulleted-resolved-summary"),
        pytest.param(f"\nO texto cita {RESOLVED}" + " item" * 41 + "\n", 0,
                     id="resolved-prefix-quoted-mid-sentence"),
        pytest.param(f"\n{FENCE}markdown\n## Pedidos\n{FENCE}\n", 0,
                     id="quoted-heading-inside-fence"),
        pytest.param(f"\n   {FENCE}markdown\n## Pedidos\n   {FENCE}\n", 0,
                     id="fence-with-three-space-indentation"),
        pytest.param(f"\n{FENCE}\ncodigo\n{FENCE}\n\n## Pedidos\n", 2,
                     id="foreign-heading-after-closed-fence"),
        pytest.param(f"\n{FENCE}\ncodigo\n\n## Pedidos\n", 0,
                     id="unclosed-fence-hides-heading-through-eof"),
    ],
)
def test_report_shape_checks_only_relevant_body_lines(run_checker, tmp_path, body, status):
    report = write_report(tmp_path, report_with_words(100, ("Bloqueia",)) + body)
    assert_report(run_checker(report), status, 100 + len(body.split()))


@pytest.mark.parametrize(
    ("content", "status", "words"),
    [
        pytest.param(f"{SUMMARY}## Boa prática\n## Bloqueia", 2, 8,
                     id="out-of-order-tier-on-unterminated-final-line"),
        pytest.param(f"{SUMMARY}## Bloqueia\r\n", 0, 5, id="crlf-tier-heading"),
        pytest.param(f"{SUMMARY}## Bloqueia \n", 0, 5, id="tier-with-trailing-space"),
        pytest.param("Olá.\n\n## Bloqueia\n\n### Achado\n", 2, 5,
                     id="summary-heading-absent"),
        pytest.param(f"{SUMMARY}\nUm.\n\n{SUMMARY}\nDois.\n## Bloqueia\n", 2, 10,
                     id="duplicate-summary-heading"),
        pytest.param(f"## Bloqueia\n\n{SUMMARY}\nUm.\n", 2, 6,
                     id="summary-heading-after-tier"),
        pytest.param(f"{SUMMARY}\nUm.\n\n## Bloqueia\n", 0, 6,
                     id="one-summary-heading-before-tier"),
        pytest.param(f"{FENCE}markdown\n{SUMMARY}{FENCE}\n\n{SUMMARY}\nUm.\n## Bloqueia\n",
                     0, 11, id="summary-in-code-block-is-ignored"),
        pytest.param("## Resumo Executivo\n\nUm.\n\n## Bloqueia\n", 2, 6,
                     id="summary-heading-with-wrong-capitalization"),
        pytest.param(f"{SUMMARY}    {FENCE}markdown\n## Pedidos\n", 2, 6,
                     id="four-space-indentation-does-not-open-fence"),
        pytest.param(f"{SUMMARY}{FENCE}`markdown\n{FENCE}\n## Pedidos\n{FENCE}`\n", 0, 8,
                     id="three-backticks-do-not-close-four-backtick-fence"),
        pytest.param(f"{SUMMARY}{FENCE}`markdown\n{FENCE}\n{FENCE}`` \t\r\n## Pedidos", 2, 8,
                     id="longer-closer-with-crlf-reenables-heading-check"),
        pytest.param(f"{SUMMARY}{FENCE}markdown\n{FENCE}mesmo\n## Pedidos", 0, 7,
                     id="info-text-prevents-fence-from-closing"),
        pytest.param(f"{SUMMARY}{FENCE}example{FENCE}\n## Pedidos\n", 2, 6,
                     id="inline-backticks-do-not-open-fence"),
        pytest.param(f"{SUMMARY}~~~markdown\n## Pedidos\n~~~\n", 2, 7,
                     id="tilde-delimiters-do-not-open-backtick-fence"),
    ],
)
def test_report_shape_handles_headings_line_endings_and_fences(run_checker, tmp_path, content, status, words):
    assert_report(run_checker(write_report(tmp_path, content)), status, words)


def test_no_argument_prints_exact_usage_on_stderr(run_checker):
    result = run_checker()
    assert_usage_error(result)
    assert result.stderr == (
        b"usage: check-report.py <report-file> (argument missing, or the path is "
        b"missing, not a regular file, or unreadable: '')\n"
    )


def test_missing_report_prints_usage(run_checker, tmp_path):
    assert_usage_error(run_checker(tmp_path / "missing.md"))


def test_report_directory_prints_usage(run_checker, tmp_path):
    assert_usage_error(run_checker(tmp_path))


@pytest.mark.parametrize("suffix", [pytest.param("/", id="slash"), pytest.param("/.", id="slash-dot")])
def test_regular_file_path_with_directory_suffix_prints_original_spelling(run_checker, tmp_path, suffix):
    report = write_report(tmp_path, report_with_words(120, ("Bloqueia", "Gera dúvida", "Boa prática")))
    spelling = f"{report}{suffix}"
    result = run_checker(spelling)
    assert_usage_error(result)
    assert os.fsencode(f"'{spelling}'") in result.stderr


def test_unreadable_regular_report_prints_usage(run_checker, tmp_path):
    if os.geteuid() == 0:
        assert_unreadable_as_nobody()
        return

    report = write_report(tmp_path, "## Bloqueia\n")
    report.chmod(0o000)
    assert_usage_error(run_checker(report))


def assert_unreadable_as_nobody():
    try:
        nobody = pwd.getpwnam("nobody")
    except KeyError:
        pytest.skip("root needs an unprivileged nobody account to exercise mode 000")

    assert nobody.pw_uid != 0
    run_as_nobody = partial(
        subprocess.run,
        user=nobody.pw_uid,
        group=nobody.pw_gid,
        extra_groups=[],
        env={"PATH": os.defpath, "PYTHONCOERCECLOCALE": "0", **C_LOCALE},
        capture_output=True,
        timeout=10,
    )
    try:
        run_as_nobody(["/usr/bin/true"], check=True)
    except PermissionError as error:
        pytest.skip(f"cannot set nobody credentials: {error}")

    with TemporaryDirectory(dir="/tmp") as directory:
        isolated = Path(directory)
        isolated.chmod(0o755)
        checker = Path(shutil.copy2(CHECKER, isolated))
        report = write_report(isolated, "## Bloqueia\n")
        report.chmod(0o644)
        command = [Path(sys.executable).resolve(), checker, report]
        readable = run_as_nobody(command, check=False)
        assert_report(readable, 2, 2)
        report.chmod(0o000)
        denied = run_as_nobody(command, check=False)
        assert_usage_error(denied)


@pytest.mark.parametrize(
    "locale",
    [
        pytest.param({"LANG": "C"}, id="lang-only"),
        pytest.param(C_LOCALE, id="lc-all"),
    ],
)
def test_c_locale_rejects_summary_ending_in_em_space(run_checker, tmp_path, locale):
    report = write_report(tmp_path, "## Resumo executivo\u2003\n")
    assert_report(run_checker(report, locale=locale), 2, 3)


def test_installed_utf8_locale_accepts_summary_ending_in_em_space(run_checker, tmp_path):
    installed = subprocess.run(
        ["locale", "-a"],
        env={"PATH": os.defpath, **C_LOCALE},
        capture_output=True,
        text=True,
        check=True,
        timeout=10,
    )
    locale = preferred_utf8_locale(installed.stdout.splitlines())
    report = write_report(tmp_path, "## Resumo executivo\u2003\n")
    assert_report(run_checker(report, locale={"LANG": "C", "LC_CTYPE": locale}), 0, 3)


def preferred_utf8_locale(installed):
    for supported in ("en_us.utf8", "c.utf8"):
        for locale in installed:
            if locale.lower().replace("-", "") == supported:
                return locale
    pytest.skip("em-space acceptance requires an installed en_US or C UTF-8 locale")


@pytest.mark.parametrize(
    ("installed", "expected"),
    [
        pytest.param(["C.utf8", "en_US.UTF-8"], "en_US.UTF-8", id="prefer-en-us-utf8"),
        pytest.param(["C", "C.utf8", "POSIX"], "C.utf8", id="retain-installed-c-utf8-spelling"),
    ],
)
def test_utf8_locale_selection_preserves_installed_spelling(installed, expected):
    assert preferred_utf8_locale(installed) == expected


def test_missing_utf8_locale_reports_explicit_skip():
    with pytest.raises(pytest.skip.Exception, match="requires an installed en_US or C UTF-8 locale"):
        preferred_utf8_locale(["C", "POSIX"])

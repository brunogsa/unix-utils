#!/usr/bin/env python3

import argparse
import re
import runpy
import sys
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import urlsplit


RISK = {
    "Low": ("Baixo", 0),
    "Medium": ("Médio", 2),
    "High": ("Alto", 4),
    "Unknown": ("Não avaliado", 4),
}
COMMIT = re.compile(r"Commit: (\x60[0-9a-f]{40}\x60|desconhecido)")
LEVEL = re.compile(r"\bNível [1-7]\b")
TITLE = re.compile(r"^- (\x60+).+\1(?=\s|$)")
FILE = re.compile(r"^##### \[[^]]+\]\(https://[^)]+\)$")
RECOMMENDATION = re.compile(r"^- \[[^]]+\]\((https://[^)]+)\) \S.*$")
CATEGORY_PREFIX = r"^\*\*Categoria de entrega\*\* .+? · "
PROOF_SCALE = (
    r"(?:Nível (?P<achieved>[1-7]) \(\S(?:.*\S)?\)|Nível não aferido) / "
    r"Nível (?P<required>[1-7]) \(\S(?:.*\S)?\)"
)
CATEGORY = re.compile(CATEGORY_PREFIX + PROOF_SCALE)
LEGACY_CATEGORY = re.compile(
    CATEGORY_PREFIX +
    r"(?:Nível (?P<achieved>[1-7]) de |Sem prova de Nível )"
    r"(?P<required>[1-7]) · \S.*$"
)
BINARY_LABEL = re.compile(r"^\s*(?:- )?(?:\*\*)?(?:NOT PROVEN|PROVEN)\b")
AFTER_DEPLOY = re.compile(r"- \S.* · Responsável: \S.* · Quando: \S.*")
PROOF_GAP = "**Falta para o nível exigido** "
SCRIPTS = Path(__file__).resolve().parent
TOGGLE_FENCE = runpy.run_path(str(SCRIPTS / "parse-fences.py"))["toggle_fence"]
HEADINGS = (
    "### Testes automatizados",
    "### Evidências manuais",
    "### Lacunas de verificação",
    "### Nível de risco",
    "### Guia de review",
)
GAP_HEADINGS = ("#### Antes do merge", "#### Após o deploy")
TEST_GROUPS = ("#### Preexistentes", "#### Novos ou alterados")
EMPTY = "- Nenhum."


def without_guide_marker(text):
    return re.sub(r"\n\n<!-- review-guide-inputs: [0-9a-f]{64} -->\n?\Z", "", text)


def markdown_lines(text):
    fence = (False, "", 0)
    for line in text.splitlines():
        was_in_fence = fence[0]
        fence = TOGGLE_FENCE(line.lstrip(), *fence)
        if was_in_fence or fence[0] or not line.strip():
            continue
        yield line


def evidence_lines(text):
    lines = []
    started = False
    for line in markdown_lines(without_guide_marker(text)):
        if line.startswith("## "):
            if started:
                break
            started = line == "## Evidências"
        elif started and not line.startswith("<!-- quality-gate-reviewed-commit: "):
            lines.append(line)
    return lines


def collapsed_block(lines, start, label):
    summary = f"<summary>{label}</summary>"
    if lines[start : start + 2] != ["<details>", summary]:
        raise ValueError(f"expected collapsed {label}")
    depth = 1
    for index in range(start + 2, len(lines)):
        line = lines[index]
        depth += int(line.startswith("<details")) - int(line == "</details>")
        if depth == 0:
            if index == start + 2:
                raise ValueError(f"empty {label}")
            return lines[start + 2 : index], index + 1
    raise ValueError(f"unclosed {label}")


def comment_content(text, snapshot):
    if not re.fullmatch(r"[0-9a-f]{40}", snapshot):
        raise ValueError("comment needs a full snapshot SHA")
    label = f"Snapshot do PR: <code>{snapshot}</code>"
    raw = without_guide_marker(text).rstrip().splitlines()
    if raw[:3] != ["<details>", f"<summary>{label}</summary>", ""]:
        raise ValueError("comment needs a collapsed wrapper with the matching snapshot")
    visible = list(markdown_lines("\n".join(raw)))
    _, end = collapsed_block(visible, 0, label)
    if end != len(visible) or raw[-2:] != ["", "</details>"]:
        raise ValueError("comment wrapper must contain the entire visible guide")
    if raw[3:4] != ["## Contexto do PR"]:
        raise ValueError("comment needs Contexto do PR before the evidence")
    return "\n".join(raw[3:-2])


def check_test_group(lines):
    file_seen = False
    group_commit = None
    if lines == [EMPTY]:
        return
    if not any(TITLE.match(line) for line in lines):
        raise ValueError("test group needs test titles or an empty marker")
    for line in lines:
        if FILE.fullmatch(line):
            file_seen = True
            group_commit = None
        elif line.startswith("Commit: "):
            group_commit = COMMIT.fullmatch(line)
            if not file_seen or group_commit is None:
                raise ValueError(f"invalid test file commit: {line}")
        elif line.startswith("- "):
            check_test_entry(line, file_seen=file_seen, group_commit=group_commit)


def check_test_entry(line, *, file_seen, group_commit):
    stamp = COMMIT.search(line) or group_commit
    has_title_and_level = TITLE.match(line) and LEVEL.search(line)
    if not stamp or not file_seen or not has_title_and_level:
        raise ValueError(f"test needs a file, quoted title, level and commit: {line}")
    if stamp.group(1) == "desconhecido":
        raise ValueError(f"test needs an inspected or execution commit: {line}")


def check_tests(lines):
    headings = tuple(line for line in lines if line.startswith("#### "))
    if headings != TEST_GROUPS or lines[0] != TEST_GROUPS[0]:
        raise ValueError("automated tests need both test groups in order")
    split = lines.index(TEST_GROUPS[1])
    check_test_group(lines[1:split])
    check_test_group(lines[split + 1 :])


def check_manual_stamp(line, *, claim):
    stamp = COMMIT.search(line)
    if not stamp or not LEVEL.search(line):
        raise ValueError(f"manual evidence needs a commit and proof level: {line}")
    if stamp.group(1) == "desconhecido" and not (
        claim and re.search(r"\bNível 1\b", line)
    ):
        raise ValueError("unknown provenance can only be rendered as a step-1 claim")


def check_manual(lines):
    depth = 0
    stamped = False
    for line in lines:
        if line.startswith("<details"):
            depth += 1
            if line != "<details>":
                raise ValueError("manual run must be collapsed")
            stamped = stamped and depth != 1
        elif line == "</details>":
            depth -= 1
            if depth == 0 and not stamped:
                raise ValueError("manual run needs a commit and proof level")
        elif depth == 1:
            stamped = check_manual_run_line(line, stamped=stamped)
        elif depth == 0:
            check_manual_claim(line)


def check_manual_run_line(line, *, stamped):
    if not line.startswith("Commit: "):
        return stamped
    if stamped:
        raise ValueError("manual run has more than one commit stamp")
    check_manual_stamp(line, claim=False)
    return True


def check_manual_claim(line):
    if line == EMPTY or line.startswith('<a id="scenario-'):
        return
    if not line.startswith("- "):
        raise ValueError(f"expected a stamped manual claim or captured run: {line}")
    check_manual_stamp(line, claim=True)


def evidence_sections(lines):
    headings = [line for line in lines if line.startswith("### ")]
    if headings[:len(HEADINGS)] != list(HEADINGS) or lines[:1] != list(HEADINGS[:1]):
        raise ValueError("expected the evidence headings in order, including Lacunas de verificação")
    boundaries = [index for index, line in enumerate(lines) if line.startswith("### ")]
    boundaries.append(len(lines))
    return [lines[start + 1:end] for start, end in zip(boundaries, boundaries[1:])][:len(HEADINGS)]


def check_coverage_gaps(lines, *, scaled):
    if lines == [EMPTY]:
        return
    headings = [line for line in lines if line.startswith("#### ")]
    expected = [heading for heading in GAP_HEADINGS if heading in headings]
    if not headings or headings != expected or lines[0] != headings[0]:
        raise ValueError("coverage gaps need Antes do merge or Após o deploy headings in order")
    if scaled and GAP_HEADINGS[1] in headings:
        pending = lines[lines.index(GAP_HEADINGS[1]) + 1 :]
        tasks = [line for line in pending if line.startswith("- ")]
        if not tasks or any(not AFTER_DEPLOY.fullmatch(task) for task in tasks):
            raise ValueError("after-deploy checks need an owner and timing")


def check_risk(lines, label):
    index = 0
    scaled = False
    while index < len(lines):
        category = CATEGORY.fullmatch(lines[index])
        scaled |= category is not None
        category = category or LEGACY_CATEGORY.fullmatch(lines[index])
        if category is None:
            break
        index += 1
        achieved = int(category["achieved"] or 0)
        if achieved >= int(category["required"]):
            continue
        reason = lines[index] if index < len(lines) else ""
        if not reason.startswith(PROOF_GAP) or not reason[len(PROOF_GAP):].strip():
            raise ValueError("proof shortfall needs a visible Falta para o nível exigido reason")
        index += 1
    if index == 0:
        raise ValueError("risk needs a delivery category and an explanation of achieved/required proof")
    _, end = collapsed_block(lines, index, f"Risco: {label}")
    if end != len(lines):
        raise ValueError("unexpected content after the collapsed risk rating")
    return scaled


def is_test_recommendation(url):
    filename = Path(urlsplit(url).path).name
    return fnmatchcase(filename, "*.spec.*") or fnmatchcase(filename, "*.test.*")


def check_recommendations(guide, tier, cap):
    urls = []
    for line in guide:
        if not line.startswith("- ["):
            continue
        match = RECOMMENDATION.fullmatch(line)
        if match is None:
            raise ValueError("a file recommendation needs a link followed by a paragraph")
        urls.append(match.group(1))
    code_files = [url for url in urls if not is_test_recommendation(url)]
    if len(code_files) > cap:
        raise ValueError(f"review guide exceeds the {tier} cap of {cap} files")


def check_evidence(text, tier):
    lines = evidence_lines(text)
    automated, manual, gaps, risk, recommendations = evidence_sections(lines)
    tests, end = collapsed_block(automated, 0, "Resultados por arquivo")
    if end != len(automated):
        raise ValueError("unexpected content after the collapsed automated tests")
    check_tests(tests)
    if not manual:
        raise ValueError("manual evidence needs an entry or an empty marker")
    check_manual(manual)
    label, cap = RISK[tier]
    scaled = check_risk(risk, label)
    if scaled and any(BINARY_LABEL.match(line) for line in lines):
        raise ValueError("use the evidence scale instead of a binary proof label")
    check_coverage_gaps(gaps, scaled=scaled)
    guide, end = collapsed_block(recommendations, 0, "Arquivos recomendados")
    check_recommendations(guide, tier, cap)
    if end != len(recommendations):
        raise ValueError("unexpected content after the review guide")


def main():
    parser = argparse.ArgumentParser(description="Check the shared Evidências section.")
    parser.add_argument("--risk", required=True, choices=RISK)
    parser.add_argument("--snapshot")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        text = args.file.read_text(encoding="utf-8")
        if args.snapshot:
            text = comment_content(text, args.snapshot)
        check_evidence(text, args.risk)
    except (OSError, UnicodeError, ValueError) as error:
        print(f"{args.file}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

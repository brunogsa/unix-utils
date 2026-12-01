#!/usr/bin/env python3

import argparse
import re
import runpy
import sys
from pathlib import Path


RISK = {"Low": ("Baixo", 0), "Medium": ("Médio", 2), "High": ("Alto", 4)}
COMMIT = re.compile(r"Commit: (\x60[0-9a-f]{40}\x60|desconhecido)")
LEVEL = re.compile(r"\bNível [1-7]\b")
TITLE = re.compile(r"^- (\x60+).+\1(?=\s|$)")
FILE = re.compile(r"^##### \[[^]]+\]\(https://[^)]+\)$")
CATEGORY = re.compile(
    r"^\*\*Categoria de entrega\*\* .+ · (Nível [1-7] de [1-7]|Sem prova de Nível [1-7])$"
)
SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
TOGGLE_FENCE = runpy.run_path(str(SCRIPTS / "parse-fences.py"))["toggle_fence"]
BLOCKS = ("Testes automatizados", "Evidências manuais", "Cenários sem cobertura")
TEST_GROUPS = ("#### Preexistentes", "#### Novos ou alterados")
EMPTY = "- Nenhum."


def without_guide_marker(text):
    return re.sub(r"\n\n<!-- review-guide-inputs: [0-9a-f]{64} -->\Z", "", text)


def evidence_lines(text):
    lines = []
    started = False
    fence = (False, "", 0)
    for line in without_guide_marker(text).splitlines():
        was_in_fence = fence[0]
        fence = TOGGLE_FENCE(line.lstrip(), *fence)
        if was_in_fence or fence[0] or not line.strip():
            continue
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
            stamp = COMMIT.search(line) or group_commit
            if not (file_seen and TITLE.match(line) and LEVEL.search(line) and stamp):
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
            if depth == 1:
                stamped = False
        elif line == "</details>":
            depth -= 1
            if depth == 0 and not stamped:
                raise ValueError("manual run needs a commit and proof level")
        elif depth == 1 and line.startswith("Commit: "):
            if stamped:
                raise ValueError("manual run has more than one commit stamp")
            check_manual_stamp(line, claim=False)
            stamped = True
        elif depth == 0 and line.startswith("- ") and line != EMPTY:
            check_manual_stamp(line, claim=True)
        elif depth == 0 and not line.startswith('<a id="scenario-'):
            if line != EMPTY:
                raise ValueError(f"expected a stamped manual claim or captured run: {line}")


def check_evidence(text, tier):
    lines = evidence_lines(text)
    sections = []
    index = 0
    for label in BLOCKS:
        section, index = collapsed_block(lines, index, label)
        sections.append(section)
    check_tests(sections[0])
    check_manual(sections[1])
    if lines[index : index + 1] != ["### Nível de risco"]:
        raise ValueError("expected the risk heading after coverage gaps")
    start = index + 1
    index = start
    while index < len(lines) and CATEGORY.fullmatch(lines[index]):
        index += 1
    if index == start:
        raise ValueError("risk needs a delivery category and achieved/required proof")
    label, cap = RISK[tier]
    _, index = collapsed_block(lines, index, f"Risco: {label}")
    guide, index = collapsed_block(lines, index, "Guia de review")
    if sum(line.startswith("- [") for line in guide) > cap:
        raise ValueError(f"review guide exceeds the {tier} cap of {cap} files")
    if index != len(lines) and not lines[index].startswith("### "):
        raise ValueError("unexpected content after the review guide")


def main():
    parser = argparse.ArgumentParser(description="Check the shared Evidências section.")
    parser.add_argument("--risk", required=True, choices=RISK)
    parser.add_argument("--snapshot")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        text = args.file.read_text(encoding="utf-8")
        check_evidence(text, args.risk)
        if args.snapshot and not (
            re.fullmatch("[0-9a-f]{40}", args.snapshot)
            and text.splitlines().count(f"Snapshot do PR: \x60{args.snapshot}\x60") == 1
        ):
            raise ValueError("comment needs exactly one matching full snapshot SHA")
    except (OSError, UnicodeError, ValueError) as error:
        print(f"{args.file}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env -S PYTHONCOERCECLOCALE=0 python3
import os
import subprocess
import sys
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parent
SHARED_SCRIPTS = SKILL_SCRIPTS.parents[2] / "scripts"
TEMPLATE_LOOKUP = SHARED_SCRIPTS / "get-authoring-template.py"
FORMAT_CHECKER = SHARED_SCRIPTS / "check-doc-format.py"
PLAN_READER = SHARED_SCRIPTS / "read-plan-tasks.py"
LENGTH_COUNTER = SHARED_SCRIPTS / "count-doc-length.py"

USAGE = "usage: check-deterministic-gates.py <plan-file> [<spec-file>] | --spec-only <spec-file>"

# A prose gate's exit 1 is a style finding to fix, not a broken
# document, so it warns instead of failing the run.
PROSE, GATE = "prose", "gate"
PROSE_RULES = (
    ("check-density.py", "density"),
    ("check-bullet-gap.py", "bullet-gap"),
    ("check-bullet-structure.py", "bullet-structure"),
    ("check-hard-wrap.py", "hard-wrap"),
)


class Docs:
    def __init__(self, *, plan, spec, plan_template, spec_template):
        self.plan = plan
        self.spec = spec
        self.plan_template = plan_template
        self.spec_template = spec_template


class Gate:
    def __init__(self, *, kind, label, name, argv):
        self.kind = kind
        self.label = label
        self.name = name
        self.argv = argv


def main(args):
    if "-h" in args or "--help" in args:
        print(USAGE)
        return 0
    paths = parse_paths(args)
    if paths is None:
        return 2
    plan, spec = paths
    for path in (plan, spec):
        if path and not os.path.isfile(path):
            print(f"error: file not found: {path}", file=sys.stderr)
            return 2

    plan_template = read_template("plan") if plan else ""
    spec_template = read_template("spec") if spec else ""
    if plan_template is None or spec_template is None:
        return 2
    if not os.access(FORMAT_CHECKER, os.X_OK):
        print(f"error: cannot execute document format checker: {FORMAT_CHECKER}", file=sys.stderr)
        return 2

    docs = Docs(plan=plan, spec=spec, plan_template=plan_template, spec_template=spec_template)
    statuses = [run_gate(gate) for gate in list_gates(docs)]
    return 1 if "FAIL" in statuses else 0


def parse_paths(args):
    """Return (plan, spec), "" for an absent doc, or None after
    writing the usage error."""
    is_spec_only = bool(args) and args[0] == "--spec-only"
    options = [arg for arg in args[1 if is_spec_only else 0:] if arg.startswith("-")]
    if options:
        print(f"error: unknown option: {options[0]}", file=sys.stderr)
        print(USAGE, file=sys.stderr)
        return None
    if is_spec_only:
        is_valid = len(args) == 2
        paths = ("", args[1]) if is_valid else None
    else:
        is_valid = len(args) in (1, 2)
        paths = (args[0], args[1] if len(args) == 2 else "") if is_valid else None
    if paths is None:
        print(USAGE, file=sys.stderr)
    return paths


def read_template(kind):
    """Return the authoring template's path for kind, or None
    once the lookup has failed and written its own
    diagnostic."""
    try:
        result = subprocess.run([str(TEMPLATE_LOOKUP), kind], stdout=subprocess.PIPE, check=False)
    except OSError as error:
        print(f"error: cannot run {TEMPLATE_LOOKUP}: {error.strerror}", file=sys.stderr)
        return None
    if result.returncode != 0:
        return None
    return os.fsdecode(result.stdout).rstrip("\n")


def list_gates(docs):
    """Return every gate in run order; a gate whose document is
    absent carries argv None and is skipped."""
    plan, spec = docs.plan, docs.spec
    gates = [
        doc_gate(GATE, "plan", "check-mermaid-renders.py", plan, [script("check-mermaid-renders.py"), plan]),
        doc_gate(GATE, "spec", "check-mermaid-renders.py", spec, [script("check-mermaid-renders.py"), spec]),
        *prose_gates("plan", plan),
        *prose_gates("spec", spec),
        doc_gate(GATE, "plan", "check-sections.py", plan, [script("check-sections.py"), plan, docs.plan_template]),
        doc_gate(GATE, "spec", "check-sections.py", spec, [script("check-sections.py"), spec, docs.spec_template]),
        doc_gate(GATE, "plan", "check-document-links.py", plan, [script("check-document-links.py"), plan]),
        doc_gate(GATE, "spec", "check-document-links.py", spec, [script("check-document-links.py"), spec]),
        doc_gate(GATE, "plan", "check-test-distribution.py", plan, [script("check-test-distribution.py"), plan]),
        doc_gate(GATE, "plan", "check-plan-entries.py", plan, [script("check-plan-entries.py"), plan]),
        doc_gate(GATE, "plan", "check-pr-dag.py", plan, [str(PLAN_READER), "validate-prs", plan]),
        doc_gate(GATE, "plan", "check-tasks-dag.py", plan, [str(PLAN_READER), "validate-tasks", plan]),
        doc_gate(GATE, "plan", "check-pr-task-projection.py", plan, [str(PLAN_READER), "validate-projection", plan]),
        doc_gate(GATE, "plan", "check-files-union.py", plan, [script("check-files-union.py"), plan]),
        doc_gate(GATE, "plan", "check-ac-task-consistency.py", plan, [script("check-ac-task-consistency.py"), plan]),
        doc_gate(
            GATE,
            "plan+spec" if spec else "plan",
            "check-ac-coverage.py",
            plan,
            [script("check-ac-coverage.py"), plan, *([spec] if spec else [])],
        ),
        doc_gate(GATE, "spec", "check-coverage-checklists.py", spec, [script("check-coverage-checklists.py"), spec]),
        doc_gate(GATE, "plan", "check-ac-item-coverage.py", plan, [script("check-ac-item-coverage.py"), plan]),
        doc_gate(GATE, "spec", "check-ac-item-coverage.py", spec, [script("check-ac-item-coverage.py"), spec]),
        doc_gate(GATE, "plan", "check-ac-references.py", plan, [script("check-ac-references.py"), plan]),
        doc_gate(GATE, "spec", "check-ac-references.py", spec, [script("check-ac-references.py"), spec]),
        doc_gate(GATE, "plan", "check-tac-shape.py", plan, [script("check-tac-shape.py"), plan]),
        doc_gate(GATE, "spec", "check-tac-shape.py", spec, [script("check-tac-shape.py"), spec]),
        doc_gate(GATE, "plan", "check-section-limits.py", plan, [script("check-section-limits.py"), plan]),
        doc_gate(GATE, "spec", "check-section-limits.py", spec, [script("check-section-limits.py"), spec]),
        doc_gate(GATE, "plan", LENGTH_COUNTER.name, plan, [str(LENGTH_COUNTER), plan]),
        doc_gate(GATE, "spec", LENGTH_COUNTER.name, spec, [str(LENGTH_COUNTER), spec]),
    ]
    return gates


def prose_gates(label, doc):
    return [doc_gate(PROSE, label, name, doc, [str(FORMAT_CHECKER), rule, doc]) for name, rule in PROSE_RULES]


def doc_gate(kind, label, name, doc, argv):
    return Gate(kind=kind, label=label, name=name, argv=argv if doc else None)


def script(name):
    return str(SKILL_SCRIPTS / name)


def run_gate(gate):
    if gate.argv is None:
        print(f"SKIP exit=- {gate.name} ({gate.label})", flush=True)
        return "SKIP"
    status_code, output = run_command(gate.argv)
    if status_code == 0:
        status = "PASS"
    elif gate.kind == PROSE and status_code == 1:
        status = "WARN"
    else:
        status = "FAIL"
    print(f"{status} exit={status_code} {gate.name} ({gate.label})", flush=True)
    if output and (status != "PASS" or gate.name == LENGTH_COUNTER.name):
        indented = b"".join(b"  " + line + b"\n" for line in output.removesuffix(b"\n").split(b"\n"))
        sys.stdout.buffer.write(indented)
        sys.stdout.buffer.flush()
    return status


def run_command(argv):
    """Return (shell-style exit status, combined stdout and
    stderr)."""
    try:
        result = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False)
    except PermissionError as error:
        return 126, os.fsencode(f"{argv[0]}: {error.strerror}\n")
    except OSError as error:
        return 127, os.fsencode(f"{argv[0]}: {error.strerror}\n")
    status_code = result.returncode if result.returncode >= 0 else 128 - result.returncode
    return status_code, result.stdout


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

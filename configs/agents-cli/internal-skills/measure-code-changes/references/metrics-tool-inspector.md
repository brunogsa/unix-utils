# Metrics Tool Inspector

Give this prompt to a read-only `Explore` agent. Report repository measurement tools that no detector matches. Leave source files, declarations and detector rules untouched.

## What the detectors match

`~/unix-utils/configs/agents-cli/scripts/quality_metrics/tool_map.py` reads the detection rules in `~/unix-utils/configs/agents-cli/scripts/quality-metrics-detectors.yaml`.

- A rule matches a named config file at the repository root at the base ref. Nested files also match when the rule sets `config_in_any_folder: true`.
- Read the rules file now. It lists every tool the rules recognize, which metric it measures, and its configuration filenames. Do not rely on a list in this prompt.

## What to do

1. Read the detector rules file and note each tool and config name.

2. Search the repo at the base ref (`git ls-tree -r --name-only <BASE>`, `git show <BASE>:<path>`) for tools that measure a metric declared in `quality-metrics.yaml`. Check both groups below.
   - config files at the root or in a package directory,
   - `package.json` scripts and dev dependencies, `pyproject.toml`, `Makefile`, CI workflow files.

3. Report each tool the rules miss, whether the tool lacks a rule or its rule omits the config name or location.

4. For each tool, cite the file and quote the line that shows the tool in use.

## Report

Give each tool one entry with all four details.

- tool name and the metric it would measure (a metric name from `quality-metrics.yaml`, such as `coverage`, `crap`, `cognitive_complexity`, `code_duplication` or `dependency_direction`)
- the evidence at `<path>:<line>` with the quoted text
- whether the detector lacks a rule for the tool or the rule omits the config name or location
- the proposed detector edit, with the exact rule entry to add or config name to append

Say plainly when every tool you found is already matched.

## Boundaries

- Never write a file, run an install, or run a measuring tool.

- Leave detector edits to the main session. It verifies your report against the repository and commits confirmed edits to the global config.

- Only the human can change limits or a language's metric list. Never propose changes to either.

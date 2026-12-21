---
name: script-standards
description: Use when writing, reviewing, converting, renaming or testing a standalone script or hook. Read these rules before changing command-line behavior. This skill writes no files.
user-invocable: false
instructions-budget: 5
---

# Script standards


AI!: It seems to me the reference below should be inlined here, since it always load, basically.

Before creating, converting, renaming or testing a script, read [script authoring](references/script-authoring.md). It covers shell arguments, language choice, conversion, naming and tests.

AI!: Do we need this one below?

The [conversion report](references/conversion-verdicts.md) records the original shell script inventory.

See [skill-standards](../skill-standards/SKILL.md) for ownership and placement of scripts in the agent tools. Keep tests with the script, including `scripts/tests/` inside a skill.

## Scripts

### Help and exit codes

- [Instruction] Give every script a `--help` option.
  - [Why] Users need to know how to run the script, what input it accepts and what it prints.

- [Instruction] Give the script a dedicated help function. Put the help string in that function and print it directly.
  - [Why] An editor can reformat comments and docstrings, which would change help text taken from them.

- [Instruction] Print help to stdout and exit 0. Report bad input to stderr and exit 1. If exit 1 reports a result, use exit 2 for bad input.
  - [Why] Callers need distinct exit codes for success, a finding and a failed check.

  - [Example] `diff` exits 0 for identical files, 1 for differences and 2 for trouble.

  - [Example] This command extracts one field from each JSON line.

```python
#!/usr/bin/env python3
import fileinput
import json
import sys

def print_help():
    usage = """extract-field.py - Extract a field from JSON lines

Usage:
  extract-field.py <field> [file]
  cat data.jsonl | extract-field.py .name

stdin: JSON lines, when no file argument is given
stdout: the extracted field value, one per line
exit: 0 on success, 1 on bad input"""
    print(usage)

def main(args):
    if args == ["--help"]:
        print_help()
        return 0
    if len(args) not in (1, 2) or args[0].startswith("-"):
        print("Expected a field and optional file. See --help.", file=sys.stderr)
        return 1

    field = args[0].removeprefix(".")
    try:
        with fileinput.input(files=args[1:] or ("-",), encoding="utf-8") as lines:
            for line in lines:
                print(json.dumps(json.loads(line)[field]))
    except (KeyError, OSError, TypeError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

### Unix pipelines

- [Instruction] Give each script one job and support Unix pipelines through stdin and stdout.
  - [Why] Callers can combine single-purpose scripts in new pipelines without adapting a private API.

- [Instruction] Let callers choose behavior through parameters instead of hardcoding it.
  - [Why] Parameters let callers reuse a script without maintaining separate copies.

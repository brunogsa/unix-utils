---
name: script-standards
description: Use when writing, reviewing, converting, renaming or testing standalone scripts, or choosing a hook script's name or language. This skill writes no files.
user-invocable: false
instructions-budget: 12
---

# Script standards

For client events and responses, use [hook-standards](../hook-standards/SKILL.md). The help, exit code and pipeline rules below apply to standalone commands.

See [skill-standards](../skill-standards/SKILL.md) for ownership and placement of scripts in the agent tools. For a skill’s scripts, put tests in `scripts/tests/`.

Check names against the [naming lexicon](scripts/naming-rule-lexicon.json). For migration decisions, use the [conversion classifier](scripts/classify-conversion.py) and its [test cases](scripts/tests/).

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

## Shell arguments

- [Instruction] Check which shell splits the arguments. A nonempty `$ZSH_VERSION` identifies zsh. `$SHELL` names the login shell and may differ from the running shell.
  - [Why] Shells split unquoted values differently. A command can receive the wrong number of arguments.

- [Instruction] In zsh, pass paths as separate quoted arguments or a quoted array expansion.
  - [Why] By default, zsh passes an unquoted string of space-separated paths as one argument.
  - [Example] Replace `git add $FILES` with `files=("one file.md" b.md)` followed by `git add "${files[@]}"`.

## Language and conversion

- [Instruction] Use Python by default. Choose `.js` only when `# Requires-npm: <package> - <stdlib gap>` names a package Python's standard library cannot replace.
  - [Why] A second language adds maintenance work that only a missing Python capability can justify.

- [Instruction] Convert a `.sh` script if it exceeds 128 lines or embeds `awk`, `jq`, `sed -E` or a here-doc. Use the language rule above.
  - [Why] Long shell scripts and embedded languages can be hard for new engineers to follow.

- [Instruction] Exempt scripts with a measurable startup delay on every run, such as hooks for each tool call or ccstatusline widget commands. Always exclude `install.sh`.
  - [Why] Startup delays add up across repeated calls. `install.sh` installs the interpreters a conversion would need.

## Naming

- [Instruction] Use kebab-case `<verb>-<object>[-<qualifier>]` for every script. Read the verbs, forbidden categories and allowed abbreviations from `scripts/naming-rule-lexicon.json`. Never copy them here.
  - [Why] Keeping each list in one place lets you update a rule once without leaving outdated copies.

## Tests

- [Instruction] Test every `.py` script with `pytest` and every `.js` script with `node:test`, in a `<stem>.test.<ext>` file inside a `tests/` directory beside the script.
  - [Why] The test runner can discover each suite without a custom shell script.

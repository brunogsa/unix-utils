# Script authoring - language, conversion, naming and tests

Read this before you create, convert, rename or add tests for a standalone script. See `SKILL.md` for help text, exit codes and how to combine scripts.

## Shell arguments

- [Instruction] Identify the running shell before relying on how it splits words into arguments. Check for a nonempty `$ZSH_VERSION` to detect zsh. Never assume `$SHELL` identifies the current interpreter.
  - [Why] A tool can run commands in a shell other than your login shell.

- [Instruction] In zsh, pass paths as separate quoted arguments or a quoted array expansion.
  - [Why] By default, zsh passes an unquoted string of space-separated paths as one argument.
  - [Example] Replace `git add $FILES` with `files=("one file.md" b.md)` followed by `git add "${files[@]}"`.

## Language and conversion

- [Instruction] Use Python by default. Choose `.js` only when `# Requires-npm: <package> - <stdlib gap>` names a package Python's standard library cannot replace.
  - [Why] A second language adds maintenance work that only a missing Python capability can justify.

- [Instruction] Convert a `.sh` script to its target language if it embeds `awk`, `jq`, `sed -E` or a here-doc. Even without these, convert it if it exceeds 128 lines.
  - [Why] Junior readers may struggle with either case. The rule flagged 54 of 82 repo scripts.

- [Instruction] Exempt scripts with a measurable startup delay on every run, such as hooks for each tool call or ccstatusline widget commands. Always exclude `install.sh`.
  - [Why] Startup delays add up across repeated calls. `install.sh` installs the interpreters a conversion would need.

## Naming

- [Instruction] Use kebab-case `<verb>-<object>[-<qualifier>]` for every script. Read the verbs, forbidden categories and allowed abbreviations from `scripts/naming-rule-lexicon.json`. Never copy them here.
  - [Why] Keeping each list in one place lets you update a rule once without leaving outdated copies.

## Tests

- [Instruction] Test every `.py` script with `pytest` and every `.js` script with `node:test`, in a `<stem>.test.<ext>` file inside a `tests/` directory beside the script.
  - [Why] A common runner and filename pattern for each language let the repo retire its custom bash test runners.

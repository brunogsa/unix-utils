# Script authoring - language, conversion, naming and tests

Read this before you create, convert, rename, or add tests for a standalone script. The help, exit-code and composition rules stay in `SKILL.md`.

## Language and conversion

- [Instruction] Use Python by default. Choose `.js` only when `# Requires-npm: <package> - <stdlib gap>` names a package Python's standard library cannot replace.
  - [Why] A named stdlib gap justifies the cost of maintaining a second script language.

- [Instruction] Convert a `.sh` script to its target language when it embeds `awk`, `jq`, `sed -E`, or a here-doc, or when it exceeds 128 lines with none of those four.
  - [Why] Either condition suggests junior readers may struggle to follow the script. The rule flagged 54 of 82 repo scripts.

- [Instruction] Exempt scripts with a measurable cold start per invocation, such as per-tool-call hooks or ccstatusline widget commands. Always exclude `install.sh`.
  - [Why] Repeated invocations incur startup costs each time. `install.sh` installs interpreters a conversion would need.

## Naming

- [Instruction] Use kebab-case `<verb>-<object>[-<qualifier>]` for every script. Read the verb list, category denylist and abbreviation allowlist from `scripts/naming-rule-lexicon.json`. Never copy them here.
  - [Why] With one lexicon, changing a naming rule requires one edit and leaves no stale copies.

## Tests

- [Instruction] Test every `.py` script with `pytest` and every `.js` script with `node:test`, in a `<stem>.test.<ext>` file inside a `tests/` directory beside the script.
  - [Why] A standard runner and filename pattern per language replace the repo's custom bash test runners.

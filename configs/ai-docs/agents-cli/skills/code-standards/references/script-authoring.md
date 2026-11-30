# Script authoring - language, conversion, naming and tests

Read this before you create, convert, rename, or add tests for a standalone script. The help, exit-code, header and composition rules stay in `SKILL.md`.

## Language and conversion

- [Instruction] Default every script's target language to Python; pick `.js` only when its header carries a `# Requires-npm: <package> - <stdlib gap>` line naming an npm package Python's stdlib cannot substitute.
  - [Why] Python's stdlib covers this, so unstated npm reach forks the toolchain for nothing; the header names the exception.

- [Instruction] Convert a `.sh` script to its target language when it embeds `awk`, `jq`, `sed -E`, or a here-doc, or when it exceeds 128 lines with none of those four.
  - [Why] Either signal marks a script unreadable end-to-end by a junior - flagging 54 of 82 repo scripts for conversion.

- [Instruction] Exempt a script from that verdict when a per-invocation cold start is measurable - a per-tool-call hook, or a ccstatusline widget command; exclude `install.sh` from the bar entirely.
  - [Why] A script re-entered per call pays that cold start each time; `install.sh` bootstraps interpreters a conversion needs.

## Naming

- [Instruction] Name every script `<verb>-<object>[-<qualifier>]` in kebab-case, sourcing the verb list, category denylist, and abbreviation allowlist from `scripts/naming-rule-lexicon.json` - never restate them here.
  - [Why] A lexicon file keeps the verb list, denylist, allowlist one edit, not a prose rewrite scattered across every change.

## Tests

- [Instruction] Test every `.py` script with `pytest` and every `.js` script with `node:test`, in a `<stem>.test.<ext>` file inside a `tests/` directory beside the script.
  - [Why] A shared runner and filename convention retire this repo's hand-rolled bash harnesses, one framework instead of many.

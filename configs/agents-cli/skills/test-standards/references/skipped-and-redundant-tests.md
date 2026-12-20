# Skipped and redundant tests

## Question every skipped test

- [Instruction] **Every `.skip` - yours or someone else's, old or new - owes a written justification (inline comment or linked ticket).**
  - [Why] Skipped tests are silent debt that grows quietly, and a tell for AI slop - scaffolding that never lands.

- [Instruction] Delete dead skips - a stale one (old, no follow-up commits, referenced code gone or changed), or the whole file when 100% of its tests are skipped.
  - [Why] Stale skips pad the count with tests mapping to no code; a fully-skipped file is pure audit cost.

- [Instruction] When the answer is "delete," capture the investigation (what was tried, why the skip is dead, what code it would have guarded) in the commit body.
  - [Why] The next reader who wonders why that coverage vanished needs the reasoning, or they re-litigate the same dead skip.

## Delete or combine redundant tests

- [Instruction] When deleting or collapsing a redundant test, quote the surviving title that states each rule the dropped title stated, or keep that test.

  - [Why] A collapse that loses a rule's only title keeps the coverage but erases the documentation of that rule.

  - [Example] Bad: deleting "...so a CNPJ held by two accounts returns both rows" because "deleting it loses no assertion". Good: quoting the surviving title that states the two-accounts rule.

# Skipped and redundant tests

## Question every skipped test

- [Instruction] **Justify every `.skip` in an inline comment or linked ticket, regardless of who added it or when.**
  - [Why] Unexplained skips can hide unfinished AI-generated tests and leave gaps indefinitely.

- [Instruction] Delete stale skips when the code changed or disappeared and no follow-up commits addressed the old skip. Delete the entire file when every test is skipped.
  - [Why] Stale skips inflate counts without testing code. A fully skipped file adds review work without coverage.

- [Instruction] When the answer is "delete," capture the investigation (what was tried, why the skip is dead, what code it would have guarded) in the commit body.
  - [Why] Without a record, the next reader must repeat the investigation to understand why coverage disappeared.

## Delete or combine redundant tests

- [Instruction] Before deleting or combining a redundant test, quote the surviving title for each rule in the old title. Keep the test if any rule lacks one.

  - [Why] A collapse that loses a rule's only title keeps the coverage but erases the documentation of that rule.

  - [Example] Bad: deleting "...so a CNPJ held by two accounts returns both rows" because "deleting it loses no assertion". Good: quoting the surviving title that states the two-accounts rule.

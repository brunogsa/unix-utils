# Skipped and redundant tests

## Question every skipped test

- [Instruction] **Justify every `.skip` in an inline comment or linked ticket, regardless of who added it or when.**
  - [Why] Unexplained skips can hide unfinished AI-generated tests and leave gaps indefinitely.

- [Instruction] Delete stale skips when the code changed or disappeared and no follow-up commits addressed the old skip. Delete the entire file when every test is skipped.
  - [Why] Stale skips inflate counts without testing code. A fully skipped file adds review work without coverage.

- [Instruction] When deleting a skipped test, explain in the commit body what you tried, why the skip is obsolete and what code the test would have protected.
  - [Why] Without a record, the next reader must repeat the investigation to understand why coverage disappeared.

## Delete or combine redundant tests

- [Instruction] Before deleting or combining a redundant test, quote a remaining title for each rule the old title names. Keep the test if any rule lacks one.

  - [Why] Combining tests can preserve coverage while erasing the only title that explains a rule.

  - [Example] For "...so a CNPJ held by two accounts returns both rows", "deleting it loses no assertion" falls short. Quoting another title stating the two-account rule shows it survives.

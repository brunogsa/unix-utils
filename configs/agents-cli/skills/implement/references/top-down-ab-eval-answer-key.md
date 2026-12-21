# A/B eval answer-key format

Read this only when setting up a fixture's answer key for the [top-down A/B eval](top-down-ab-eval.md).

Save 10 to 15 questions about the spec in `~/ab-eval/<fixture>/answer-key.md` alongside the fixture. Use two kinds of questions.

- **Behavior questions** ask what the spec requires, such as the return value or exception for a given input. Include the expected answer.

- **Location questions**, such as "where would you change the retry limit?". The key states only what the change is.
  - The right place differs per run, so the comprehension judge grades each answer against that label's diff.

Write one block per question. Number them consecutively from `Q1` to `Qn`, without gaps or duplicates.
Start with `### Q<n> (behavior)` or `### Q<n> (location)`, then write the question and exactly one answer line.
Prefix behavior answers with `Answer:` and location answers with `Change:`.

```markdown
### Q1 (behavior)
What does `merge_contracts` return when both inputs are empty?
Answer: an empty list.

### Q2 (location)
Where would you change the retry limit?
Change: the constant or argument that caps retries.
```

The packer refuses a malformed key and then writes no pack. Never edit the key after a fixture's first run.

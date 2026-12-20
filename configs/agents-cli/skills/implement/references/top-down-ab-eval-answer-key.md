# A/B eval answer-key format

Read this only when setting up a fixture's answer key for the [top-down A/B eval](top-down-ab-eval.md).

Store it with the fixture at `~/ab-eval/<fixture>/answer-key.md`. It holds 10 to 15 questions about the spec, of two kinds:

- **Behavior questions**, whose answer the spec fixes, such as what the code returns or raises for a given input. The key states the expected answer.

- **Location questions**, such as "where would you change the retry limit?". The key states only what the change is.
  - The right place differs per run, so the comprehension judge grades each answer against that label's diff.

Write each question as one block, numbered `Q1` to `Qn` with no gap or repeat: a `### Q<n> (behavior)` or `### Q<n> (location)` heading, the question text, then exactly one answer line. A behavior question's line starts with `Answer:`, a location question's with `Change:`.

```markdown
### Q1 (behavior)
What does `merge_contracts` return when both inputs are empty?
Answer: an empty list.

### Q2 (location)
Where would you change the retry limit?
Change: the constant or argument that caps retries.
```

The packer refuses a malformed key and then writes no pack. Never edit the key after a fixture's first run.

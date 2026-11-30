## 3. Exception claims

A claimed exception says a function stays over its limit because splitting it reads worse.

For each claim you were given:

1. Judge the split diff the claim names.
   - Never regenerate it from the range diff, which holds only unsplit code.
   - A claim naming no saved split is rejected.

2. Rule whether the split reads worse.
   - Worse: the exception stands.
   - Better: the claim is rejected, and the function renders as an open violation you rule (§6).

3. Give the evidence: helper names, what each hides, what a reader must jump between.

4. Write the rulings as a JSON list to `<RUN_DIR>/metrics-exceptions.json`, one object per claim with the keys `file`, `function`, `metric`, `diff_path`, `split_value`, `rejected`.
   - `rejected` is true for a rejected claim, false when the exception stands.
   - [Why] The render exits 2 on a missing key.

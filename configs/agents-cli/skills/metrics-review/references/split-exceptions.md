## 3. Exception claims

An exception claim argues that splitting a function to meet its limit would make it harder to read.

For each claim you were given:

1. Review the split diff named in the claim.
   - Never regenerate it from the range diff, which holds only unsplit code.
   - Reject a claim that names no saved split.

2. Decide whether the split makes the code harder to read.
   - If the split reads worse, accept the exception.
   - If the split reads better, reject the claim. The report shows the function as an open violation for you to judge (§6).

3. Name the helpers, explain what each hides, and identify the places readers must switch between.

4. Write the rulings as a JSON list to `<RUN_DIR>/metrics-exceptions.json`, one object per claim with the keys `file`, `function`, `metric`, `diff_path`, `split_value`, `rejected`.
   - `rejected` is true for a rejected claim, false when the exception stands.
   - [Why] The render exits 2 on a missing key.

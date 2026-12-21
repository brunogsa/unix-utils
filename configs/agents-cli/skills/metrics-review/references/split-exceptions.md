## 3. Exception claims

An exception claim argues that splitting a function to meet its limit would make it harder to read.

Review each claim separately.

1. Review the split diff named in the claim.
   - Never recreate the split from the original diff. That diff shows only the code before the split.
   - Reject a claim that names no saved split.

2. Decide whether the split makes the code harder to read.
   - If the split reads worse, accept the exception.
   - If the split reads better, reject the claim. The report shows the function as an open violation for you to judge (§6).

3. Name each helper, explain what it hides and point out where readers have to jump between pieces of code.

4. Write the rulings as a JSON list to `<RUN_DIR>/metrics-exceptions.json`, one object per claim with the keys `file`, `function`, `metric`, `diff_path`, `split_value`, `rejected`.
   - `rejected` is true for a rejected claim, false when the exception stands.
   - [Why] The renderer exits with code 2 if any key is missing.

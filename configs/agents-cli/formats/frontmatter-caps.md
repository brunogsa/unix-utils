# Cost and time caps

Each optional cap sets a threshold for one run. The YAML frontmatter accepts one field per line. Values are positive numbers without quotes, signs or units.

| Field | Meaning | Value |
|---|---|---|
| `cap-usd` | Cost in US dollars | Up to two decimal places |
| `cap-developer-minutes` | Developer time | Whole minutes |
| `cap-developer-minutes-runs` | Runs used to set the developer time limit | Whole number |
| `cap-harness-minutes` | Harness time | Whole minutes |
| `cap-harness-minutes-runs` | Runs used to set the harness time limit | Whole number |

Each time limit and its matching `-runs` field appear together or both stay absent. The dollar limit stands alone.

In review runs, waits for a developer message or question response count as developer time when each wait lasts 30 minutes or less. Harness time excludes all such waits, including longer breaks.

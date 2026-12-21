# Changes Digest Format

The step 1 gathering subagent returns this digest.

1. **Planned vs discovered**. Group bullets under `Planned:` and `Discovered along the way:`. Name the affected files in each bullet.
2. **Decision list**. For each non-obvious choice, title the entry with what might surprise users. Explain how it works in a nested note and what would change if reversed.

3. **Other information for the writer**
    - Business context from commit messages.
    - New API and method names and how they differ from existing ones.
    - Operational risks that deserve a `WARNING:` prefix.
    - Unplanned changes to shared documentation, conventions or infrastructure.

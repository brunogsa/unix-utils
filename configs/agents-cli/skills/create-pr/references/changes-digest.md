# Changes Digest Format

The step 1 gathering subagent returns this digest.

1. **Planned vs discovered**. Group bullets under `Planned:` and `Discovered along the way:`. Tag each bullet with the files it touches.
2. **Decision list**. For each non-obvious decision, title the entry with the user-visible surprise. Explain the mechanism in a sub-note and state what reversing the decision would change.
3. **Other authoring inputs**:
    - Business-context signals from commit bodies.
    - New API/method names with how they differ from existing ones.
    - Operational-risk items worth a `WARNING:` prefix.
    - Incidentals that changed shared state (docs/conventions/infra).

# Structure rubric

Propose changes within the reviewed scope that preserve behavior. Cite the exact lines and describe the simpler structure callers would use. Report behavioral defects through the appropriate review skill.

- **Layer boundaries.** Use the prepared layer map and label inferred layers. Flag I/O in business rules and state or responsibilities in the wrong layer.

- **Reuse.** Find existing helpers, types, or library facilities before recommending extraction. For nontrivial duplicates, name the shared behavior and list each path and line.

- **Structural clarity.** Flag unclear responsibilities, deep branching, dense expressions, misleading names, and interchangeable positional arguments. Name the path that becomes easier to follow.

- **Dead and speculative code.** Check reachability and callers. Flag dead branches, unused declarations, empty wrappers, and abstractions with no second use or current boundary.

- **Split conventions.** Compare the two naming or layout conventions. Limit your suggestion to changed code. Return a Scout with counts and paths showing where the other convention appears.

- **Measured thresholds.** When a metric supports a structural suggestion, cite its value and label from the supplied measurements. Threshold violations and runtime cost findings belong to `metrics-review`.

- **Suppressed checks.** Route the finding according to the defect the suppression hides.

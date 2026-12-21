---
words-budget: off
lines-budget: off
---

# Code review guide

[Code review guide](../SKILL.md) prepares the evidence section for a PR description or publishes a guide in Brazilian Portuguese as a PR comment.

## Glossary

- **Evidence section** is the shared `## Evidências` section used in both outputs.

- **Intent sources** explain why the change is needed and how to tell when it is complete.

- **Pinned snapshot** records the exact PR head, base, full patch and metadata.

- **Render-only** returns the verified evidence section to the caller.

- **Risk receipt** records the risk tier for the entire patch in that snapshot.

## Flowchart

~~~mermaid
flowchart TD
  start(["1. Prepare a guide or evidence section"]):::start
  ready{"2. Caller supplied the snapshot and inputs?"}:::gate
  reuse["3. Reuse the pinned snapshot, intent, CI and risk"]
  prepare["4. Resolve pinned source and gather the required inputs"]
  rating[["5. Call /rate-change-risk when a usable receipt is absent"]]:::skill
  render[["6. Call pr-proof-section with the prepared sources"]]:::skill
  verified{"7. Guide and evidence checks pass?"}:::gate
  fragment{"8. Render-only?"}:::gate
  live{"9. Live PR still matches under lock?"}:::gate
  publish["10. Reuse or post the exact verified comment"]
  back{"11. GitHub readback matches?"}:::gate
  done(["12. Return the fragment path or comment URL"])
  stop(["13. Report the diagnostic and local output path"])

  start --> ready
  ready -->|"Yes"| reuse --> render
  ready -->|"No"| prepare --> rating --> render
  render --> verified
  verified -->|"No"| stop
  verified -->|"Yes"| fragment
  fragment -->|"Yes"| done
  fragment -->|"No"| live
  live -->|"No"| stop
  live -->|"Yes"| publish --> back
  back -->|"No"| stop
  back -->|"Yes"| done

  classDef start fill:#fef3c7,stroke:#d97706,stroke-width:2px
  classDef gate fill:#fee2e2,stroke:#dc2626,stroke-width:2px
  classDef skill fill:#f3e8ff,stroke:#9333ea,stroke-width:2px
~~~

## Pseudo-code

~~~python
def code_review_guide(args):                                              # 1
    if args.has_prepared_snapshot_and_inputs:                             # 2
        inputs = reuse_prepared_inputs(args)                              # 3
    else:
        inputs = resolve_snapshot_and_collect_inputs(args)                # 4
        if not inputs.has_usable_risk_receipt:
            inputs.risk = call_review_risk(inputs.snapshot)               # 5

    artifact = render_evidence_and_comment_context(inputs, args)          # 6
    if not checks_pass_against_pinned_snapshot(artifact, inputs):         # 7
        return report_diagnostic_and_output_path(artifact)                 # 13
    if args.render_only:                                                  # 8
        return artifact.path                                              # 12

    with publication_lock(inputs.snapshot):
        if not live_pr_matches(inputs.snapshot):                          # 9
            return report_diagnostic_and_output_path(artifact)             # 13
        comment = reuse_or_post_verified_comment(artifact)                # 10
        if not exact_body_readback_matches(comment, artifact):            # 11
            return report_diagnostic_and_output_path(artifact)             # 13
    return comment.url                                                    # 12
~~~

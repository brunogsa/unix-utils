---
name: design-checks
description: Check a proposed design for unnecessary work and failure cases before implementation or during a design interview. Return the scope and recovery decisions without writing files.
user-invocable: false
---

# Design checks

Start with the requested behavior and the proposed design. Keep only the features, abstractions, configuration, tests and documentation that meet a requirement or address a specific risk.

For each user flow, script, process or integration, identify what can fail, which inputs sit at the limits and which unexpected states can arise.

Before settling on the design, describe how the system should respond and recover in each case. Include any decision still needed from the user.

For example, if a batch stops after saving one order, decide how a retry will recognize that order and avoid charging it twice.

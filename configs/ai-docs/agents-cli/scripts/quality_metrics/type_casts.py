"""Counts the TypeScript type assertions a change adds.

An assertion (`x as T`, `<T>x`) tells the compiler to stop
checking a value's shape, so the error it hides surfaces at
runtime instead of at build, and each one counts as a defect.
The fix settles the type where the value is parsed, or
validates it and throws. `as const` and `satisfies` keep the
compiler checking, so they are no finding.

Only a cast on a line the change touched counts: an older cast
elsewhere in the file belongs to code the change left alone.
"""

from quality_metrics.functions import measurement
from quality_metrics.unused_code import NODE_TOOLS, eslint_messages

METRIC = "type_casts"
TYPE_CASTS_LIMIT = 0
CASTS_ESLINT_CONFIG = NODE_TOOLS / "eslint.casts.config.mjs"


def measure_type_casts(target):
    """The file's `type_casts` record, with each counted cast's
    line and rule.

    A cast counts when the change touched any line it spans, so
    an `as` added on the last line of an older multi-line
    expression still counts, though eslint reports its first.

    Raises ToolError when eslint is missing, crashes, skips the
    file or cannot parse it.
    """
    messages = eslint_messages(CASTS_ESLINT_CONFIG, target.path)
    findings = [
        {"line": message["line"], "rule": message["ruleId"]}
        for message in messages
        if target.touches(message["line"], message["endLine"])
    ]
    record = measurement(target, METRIC, len(findings), TYPE_CASTS_LIMIT)
    record["findings"] = findings
    return [record]

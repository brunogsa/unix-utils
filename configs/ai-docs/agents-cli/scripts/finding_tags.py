"""finding_tags.py - shared tags for finding headings.

Usage:
  from finding_tags import NEVER_APPLIED_TAGS

stdin: none
stdout: none
exit: not a command; imported by get-fix-apply-list.py
  and get-test-sdd-dispatch-list.py
"""

# These findings require separate ownership or a human's
# evidence.
# Keep the legacy verification tag readable in saved verdicts.
NEVER_APPLIED_TAGS = frozenset({
    "Pre-Existing", "Harness", "Intent", "proof-review", "verification-evidence",
})

VERDICT_SELECTION_MARK = (
    r"\[(?:AI!(?:[: ][^\]]*)?|AI\??:[ \t]*[^\s\]][^\]]*)\]"
)

"""finding_tags.py - shared tags for finding headings.

Usage:
  from finding_tags import NEVER_APPLIED_TAGS

stdin: none
stdout: none
exit: not a command; imported by get-fix-apply-list.py
  and get-test-sdd-dispatch-list.py
"""

# A [Pre-Existing], [Harness] or [Intent] finding from any
# leg is never applied: the branch did not introduce it, or
# it is routed to the harness backlog or the author.
NEVER_APPLIED_TAGS = frozenset({"Pre-Existing", "Harness", "Intent"})

VERDICT_SELECTION_MARK = (
    r"\[(?:AI!(?:[: ][^\]]*)?|AI\??:[ \t]*[^\s\]][^\]]*)\]"
)

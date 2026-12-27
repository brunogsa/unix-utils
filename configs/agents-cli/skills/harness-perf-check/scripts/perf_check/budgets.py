"""The budgets check.py measures against; SKILL.md's budget
table documents each one."""

# See references/research-claudemd-budgets.md#claudemd-length
CLAUDE_LINES_BUDGET = 260

# See references/research-claudemd-budgets.md#claudemd-chars
CLAUDE_CHARS_BUDGET = 40000

# See references/research-claudemd-budgets.md#claudemd-imports
CLAUDE_IMPORTS_BUDGET = 0
CLAUDE_WORDS_PER_LINE_BUDGET = 32
SKILLS_COUNT_BUDGET = 128
SKILL_LINES_BUDGET = 500
SKILL_WORDS_BUDGET = 2048
SKILL_WORDS_BUDGET_CEILING = 4096
SKILL_DESC_BUDGET = 250
SKILL_NAME_BUDGET = 64
BUNDLED_WORDS_BUDGET = 1024
BUNDLED_LINES_BUDGET = 256
BUNDLED_HEADINGS_THRESHOLD = 512

# See references/research-instruction-load-budgets.md
CLAUDE_INSTRUCTIONS_BUDGET = 100
STANDARDS_INSTRUCTIONS_BUDGET = 200
COMBINED_INSTRUCTIONS_BUDGET = 200
CRITICAL_RATIO_BUDGET = 16
WHY_BYTES_BUDGET = 128

STANDARDS_SUBTOTAL_EXCLUDED = (
    "skill-standards",
    "agent-standards",
    "agents-md-standards",
    "doc-sections-standards",
    "slack-standards",
    "script-standards",
    "hook-standards",
    "reviewer-standards",
)
EXCLUDED_LABEL = " ".join(STANDARDS_SUBTOTAL_EXCLUDED)


def status_of(measured, budget):
    return "OK" if measured <= budget else "OVER"

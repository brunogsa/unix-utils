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
SKILL_DESC_BUDGET = 250
SKILL_NAME_BUDGET = 64
BUNDLED_WORDS_BUDGET = 1024
BUNDLED_LINES_BUDGET = 256
BUNDLED_HEADINGS_THRESHOLD = 512

# See references/research-instruction-load-budgets.md
CLAUDE_INSTRUCTIONS_BUDGET = 64
STANDARDS_INSTRUCTIONS_BUDGET = 200
COMBINED_INSTRUCTIONS_BUDGET = 512
AGENTS_BUDGET = 31
MODEL_INVOCABLE_SKILLS_BUDGET = 90
PRINCIPLES_BUDGET = 16
CRITICAL_RATIO_BUDGET = 16
WHY_BYTES_BUDGET = 128

# Names only. Each skill's own cap is the `instructions-budget` in its
# SKILL.md frontmatter, which is the single source of truth.
SHARED_STANDARDS = (
    "code-standards",
    "test-standards",
    "debug-standards",
    "task-standards",
    "doc-standards",
    "commit-standards",
    "logging-standards",
    "code-comment-standards",
    "proof-standards",
)
SPECIALIZED_STANDARDS = (
    "skill-standards",
    "agent-standards",
    "agents-md-standards",
    "doc-sections-standards",
    "slack-standards",
    "script-standards",
    "hook-standards",
    "reviewer-standards",
)
STANDARD_NAMES = SHARED_STANDARDS + SPECIALIZED_STANDARDS
EXCLUDED_LABEL = " ".join(SPECIALIZED_STANDARDS)


def status_of(measured, budget):
    return "OK" if measured <= budget else "OVER"


def critical_ratio_status(source):
    return status_of(source.criticals * 100, source.instructions * CRITICAL_RATIO_BUDGET)


def count_overages(limits):
    return [
        f"- {label} measured {count} over limit {limit} (+{count - limit})"
        for label, count, limit in limits if count > limit
    ]

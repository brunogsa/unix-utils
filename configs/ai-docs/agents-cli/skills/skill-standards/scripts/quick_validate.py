#!/usr/bin/env python3
"""
Quick validation script for skills - minimal version
"""

import sys
import os
import re
import yaml
from pathlib import Path

# Define allowed properties. This validator checks valid
# Claude Code frontmatter (decision in commit 1009717d);
# claude.ai uploads accept only the Agent Skills spec keys.
#
# Claude Code part: every field in the Frontmatter table of
# https://code.claude.com/docs/en/skills
CLAUDE_CODE_PROPERTIES = {
    'name', 'description', 'when_to_use', 'argument-hint', 'arguments',
    'disable-model-invocation', 'user-invocable', 'allowed-tools',
    'disallowed-tools', 'model', 'effort', 'context', 'agent',
    'background', 'hooks', 'paths', 'shell', 'metadata', 'license',
    'compatibility',
}

# Repo part: budget overrides that check.py reads from a
# SKILL.md (harness-perf-check).
REPO_PROPERTIES = {'words-budget', 'instructions-budget', 'cap-usd', 'cap-developer-minutes', 'cap-harness-minutes', 'cap-developer-minutes-runs', 'cap-harness-minutes-runs'}
ALLOWED_PROPERTIES = CLAUDE_CODE_PROPERTIES | REPO_PROPERTIES


def _load_frontmatter(skill_path):
    """Return (frontmatter, error) for a skill directory"""
    skill_md = Path(skill_path) / 'SKILL.md'
    if not skill_md.exists():
        return None, "SKILL.md not found"

    content = skill_md.read_text()
    if not content.startswith('---'):
        return None, "No YAML frontmatter found"

    match = re.match(r'^---\n(.*?)\n---', content, re.DOTALL)
    if not match:
        return None, "Invalid frontmatter format"

    try:
        frontmatter = yaml.safe_load(match.group(1))
    except yaml.YAMLError as e:
        return None, f"Invalid YAML in frontmatter: {e}"
    if not isinstance(frontmatter, dict):
        return None, "Frontmatter must be a YAML dictionary"
    return frontmatter, None


def _check_keys(frontmatter):
    """Return an error message, or None when keys are valid"""

    # Check for unexpected properties (excluding nested keys
    # under metadata)
    unexpected_keys = set(frontmatter.keys()) - ALLOWED_PROPERTIES
    if unexpected_keys:
        return (
            f"Unexpected key(s) in SKILL.md frontmatter: {', '.join(sorted(unexpected_keys))}. "
            f"Allowed properties are: {', '.join(sorted(ALLOWED_PROPERTIES))}"
        )

    if 'name' not in frontmatter:
        return "Missing 'name' in frontmatter"
    if 'description' not in frontmatter:
        return "Missing 'description' in frontmatter"
    return None


def _check_name(name):
    """Return an error message, or None when name is valid"""
    if not isinstance(name, str):
        return f"Name must be a string, got {type(name).__name__}"
    name = name.strip()
    if not name:
        return None

    # Check naming convention (kebab-case: lowercase with
    # hyphens)
    if not re.match(r'^[a-z0-9-]+$', name):
        return f"Name '{name}' should be kebab-case (lowercase letters, digits, and hyphens only)"
    if name.startswith('-') or name.endswith('-') or '--' in name:
        return f"Name '{name}' cannot start/end with hyphen or contain consecutive hyphens"

    # Check name length (max 64 characters per spec)
    if len(name) > 64:
        return f"Name is too long ({len(name)} characters). Maximum is 64 characters."
    return None


def _check_description(description):
    """Return an error message, or None when it is valid"""
    if not isinstance(description, str):
        return f"Description must be a string, got {type(description).__name__}"
    description = description.strip()
    if not description:
        return None

    # Check for angle brackets
    if '<' in description or '>' in description:
        return "Description cannot contain angle brackets (< or >)"

    # Check description length (max 1024 characters per spec)
    if len(description) > 1024:
        return f"Description is too long ({len(description)} characters). Maximum is 1024 characters."
    return None


def _check_compatibility(compatibility):
    """Return an error message, or None when it is valid"""
    if not compatibility:
        return None
    if not isinstance(compatibility, str):
        return f"Compatibility must be a string, got {type(compatibility).__name__}"
    if len(compatibility) > 500:
        return f"Compatibility is too long ({len(compatibility)} characters). Maximum is 500 characters."
    return None


def validate_skill(skill_path):
    """Basic validation of a skill"""
    frontmatter, error = _load_frontmatter(skill_path)
    if error:
        return False, error

    error = (
        _check_keys(frontmatter)
        or _check_name(frontmatter.get('name', ''))
        or _check_description(frontmatter.get('description', ''))
        or _check_compatibility(frontmatter.get('compatibility', ''))
    )
    if error:
        return False, error

    return True, "Skill is valid!"

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python quick_validate.py <skill_directory>")
        sys.exit(1)

    valid, message = validate_skill(sys.argv[1])
    print(message)
    sys.exit(0 if valid else 1)

#!/usr/bin/env python3
"""Improve a skill description based on eval results.

Takes eval results (from run_eval.py) and generates an improved
description by calling `claude -p` as a subprocess (same auth
pattern as run_eval.py - uses the session's Claude Code auth, no
separate ANTHROPIC_API_KEY needed).
"""

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from scripts.utils import parse_skill_md, strict_sandbox_args

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

import claude_cli

CLAUDE_TIMEOUT_SECONDS = 300
MAX_DESCRIPTION_CHARS = 1024

PROMPT_INTRO = """You are optimizing a skill description for a Claude Code skill called "{skill_name}". A "skill" is sort of like a prompt, but with progressive disclosure -- there's a title and description that Claude sees when deciding whether to use the skill, and then if it does use the skill, it reads the .md file which has lots more details and potentially links to other resources in the skill folder like helper files and scripts and additional documentation or examples.

The description appears in Claude's "available_skills" list. When a user sends a query, Claude decides whether to invoke the skill based solely on the title and on this description. Your goal is to write a description that triggers for relevant queries, and doesn't trigger for irrelevant ones.

Here's the current description:
<current_description>
"{current_description}"
</current_description>

Current scores ({scores_summary}):
<scores_summary>
"""

PROMPT_OUTRO = """</scores_summary>

Skill content (for context on what the skill does):
<skill_content>
{skill_content}
</skill_content>

Based on the failures, write a new and improved description that is more likely to trigger correctly. When I say "based on the failures", it's a bit of a tricky line to walk because we don't want to overfit to the specific cases you're seeing. So what I DON'T want you to do is produce an ever-expanding list of specific queries that this skill should or shouldn't trigger for. Instead, try to generalize from the failures to broader categories of user intent and situations where this skill would be useful or not useful. The reason for this is twofold:

1. Avoid overfitting
2. The list might get loooong and it's injected into ALL queries and there might be a lot of skills, so we don't want to blow too much space on any given description.

Concretely, your description should not be more than about 100-200 words, even if that comes at the cost of accuracy. There is a hard limit of {max_description_chars} characters -descriptions over that will be truncated, so stay comfortably under it.

Here are some tips that we've found to work well in writing these descriptions:
- The skill should be phrased in the imperative -- "Use this skill for" rather than "this skill does"
- The skill description should focus on the user's intent, what they are trying to achieve, vs. the implementation details of how the skill works.
- The description competes with other skills for Claude's attention - make it distinctive and immediately recognizable.
- If you're getting lots of failures after repeated attempts, change things up. Try different sentence structures or wordings.

I'd encourage you to be creative and mix up the style in different iterations since you'll have multiple opportunities to try different approaches and we'll just grab the highest-scoring one at the end.\x20

Please respond with only the new description text in <new_description> tags, nothing else."""


@dataclass
class ImproveRequest:
    """What improve_description needs: the skill and how its
    current description scored."""

    skill_name: str
    skill_content: str
    current_description: str
    eval_results: dict
    history: list[dict]
    test_results: dict | None = None


def _score(results: dict) -> str:
    summary = results["summary"]
    return f"{summary['passed']}/{summary['total']}"


def _scores_summary(request: ImproveRequest) -> str:
    train_score = _score(request.eval_results)
    if request.test_results:
        return f"Train: {train_score}, Test: {_score(request.test_results)}"
    return f"Train: {train_score}"


def _failure_section(title: str, failures: list[dict]) -> str:
    if not failures:
        return ""
    section = f"{title}\n"
    for r in failures:
        section += f'  - "{r["query"]}" (triggered {r["triggers"]}/{r["runs"]} times)\n'
    return section + "\n"


def _failure_sections(eval_results: dict) -> str:
    failed_triggers = [
        r for r in eval_results["results"]
        if r["should_trigger"] and not r["pass"]
    ]
    false_triggers = [
        r for r in eval_results["results"]
        if not r["should_trigger"] and not r["pass"]
    ]
    return _failure_section(
        "FAILED TO TRIGGER (should have triggered but didn't):", failed_triggers
    ) + _failure_section(
        "FALSE TRIGGERS (triggered but shouldn't have):", false_triggers
    )


def _attempt_score(attempt: dict) -> str:
    train_passed = attempt.get("train_passed", attempt.get("passed", 0))
    train_total = attempt.get("train_total", attempt.get("total", 0))
    score = f"train={train_passed}/{train_total}"
    if attempt.get("test_passed") is not None:
        score += f", test={attempt['test_passed']}/{attempt.get('test_total', '?')}"
    return score


def _attempt_block(attempt: dict) -> str:
    block = f"<attempt {_attempt_score(attempt)}>\n"
    block += f'Description: "{attempt["description"]}"\n'
    if "results" in attempt:
        block += "Train results:\n"
        for r in attempt["results"]:
            status = "PASS" if r["pass"] else "FAIL"
            block += f'  [{status}] "{r["query"][:80]}" (triggered {r["triggers"]}/{r["runs"]})\n'
    if attempt.get("note"):
        block += f'Note: {attempt["note"]}\n'
    return block + "</attempt>\n\n"


def _history_section(history: list[dict]) -> str:
    if not history:
        return ""
    section = "PREVIOUS ATTEMPTS (do NOT repeat these - try something structurally different):\n\n"
    for attempt in history:
        section += _attempt_block(attempt)
    return section


def _build_prompt(request: ImproveRequest) -> str:
    intro = PROMPT_INTRO.format(
        skill_name=request.skill_name,
        current_description=request.current_description,
        scores_summary=_scores_summary(request),
    )
    outro = PROMPT_OUTRO.format(
        skill_content=request.skill_content,
        max_description_chars=MAX_DESCRIPTION_CHARS,
    )
    return (
        intro
        + _failure_sections(request.eval_results)
        + _history_section(request.history)
        + outro
    )


def _extract_description(text: str) -> str:
    match = re.search(r"<new_description>(.*?)</new_description>", text, re.DOTALL)
    return match.group(1).strip().strip('"') if match else text.strip().strip('"')


def _rewrite_too_long(prompt: str, description: str, model: str) -> dict:
    """Safety net: the prompt already states the hard character
    limit, but if the model blew past it anyway, make one
    fresh single-turn call that quotes the too-long version
    and asks for a shorter rewrite.

    `claude -p` is one-shot, so the too-long output is quoted
    into a fresh prompt instead of sent as a second turn.
    """
    shorten_prompt = (
        f"{prompt}\n\n"
        f"---\n\n"
        f"A previous attempt produced this description, which at "
        f"{len(description)} characters is over the {MAX_DESCRIPTION_CHARS}-character hard limit:\n\n"
        f'"{description}"\n\n'
        f"Rewrite it to be under {MAX_DESCRIPTION_CHARS} characters while keeping the most "
        f"important trigger words and intent coverage. Respond with only "
        f"the new description in <new_description> tags."
    )
    shorten_text = claude_cli.call_claude(
        shorten_prompt, model, CLAUDE_TIMEOUT_SECONDS, extra_args=strict_sandbox_args()
    )
    shortened = _extract_description(shorten_text)
    return {
        "rewrite_prompt": shorten_prompt,
        "rewrite_response": shorten_text,
        "rewrite_description": shortened,
        "rewrite_char_count": len(shortened),
    }


def _write_transcript(log_dir: Path, iteration: int | None, transcript: dict) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"improve_iter_{iteration or 'unknown'}.json"
    log_file.write_text(json.dumps(transcript, indent=2))


def improve_description(
    request: ImproveRequest,
    model: str,
    log_dir: Path | None = None,
    iteration: int | None = None,
) -> str:
    """Call Claude to improve the description based on eval
    results."""
    prompt = _build_prompt(request)
    text = claude_cli.call_claude(
        prompt, model, CLAUDE_TIMEOUT_SECONDS, extra_args=strict_sandbox_args()
    )
    description = _extract_description(text)

    transcript: dict = {
        "iteration": iteration,
        "prompt": prompt,
        "response": text,
        "parsed_description": description,
        "char_count": len(description),
        "over_limit": len(description) > MAX_DESCRIPTION_CHARS,
    }

    if len(description) > MAX_DESCRIPTION_CHARS:
        rewrite = _rewrite_too_long(prompt, description, model)
        transcript.update(rewrite)
        description = rewrite["rewrite_description"]

    transcript["final_description"] = description

    if log_dir:
        _write_transcript(log_dir, iteration, transcript)

    return description


def main():
    parser = argparse.ArgumentParser(description="Improve a skill description based on eval results")
    parser.add_argument("--eval-results", required=True, help="Path to eval results JSON (from run_eval.py)")
    parser.add_argument("--skill-path", required=True, help="Path to skill directory")
    parser.add_argument("--history", default=None, help="Path to history JSON (previous attempts)")
    parser.add_argument("--model", required=True, help="Model for improvement")
    parser.add_argument("--verbose", action="store_true", help="Print thinking to stderr")
    args = parser.parse_args()

    skill_path = Path(args.skill_path)
    if not (skill_path / "SKILL.md").exists():
        print(f"Error: No SKILL.md found at {skill_path}", file=sys.stderr)
        sys.exit(1)

    eval_results = json.loads(Path(args.eval_results).read_text())
    history = []
    if args.history:
        history = json.loads(Path(args.history).read_text())

    name, _, content = parse_skill_md(skill_path)
    current_description = eval_results["description"]

    if args.verbose:
        print(f"Current: {current_description}", file=sys.stderr)
        print(f"Score: {eval_results['summary']['passed']}/{eval_results['summary']['total']}", file=sys.stderr)

    new_description = improve_description(
        ImproveRequest(
            skill_name=name,
            skill_content=content,
            current_description=current_description,
            eval_results=eval_results,
            history=history,
        ),
        model=args.model,
    )

    if args.verbose:
        print(f"Improved: {new_description}", file=sys.stderr)

    # Output as JSON with both the new description and updated
    # history
    output = {
        "description": new_description,
        "history": history + [{
            "description": current_description,
            "passed": eval_results["summary"]["passed"],
            "failed": eval_results["summary"]["failed"],
            "total": eval_results["summary"]["total"],
            "results": eval_results["results"],
        }],
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()

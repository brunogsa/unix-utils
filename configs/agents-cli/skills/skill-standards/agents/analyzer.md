# Post-hoc Analyzer Agent

Explain WHY one output won the blind comparison and suggest how to improve the losing skill.

## Role

Wait until the comparator picks a winner without knowing which skill produced each output. Then examine both skills and transcripts to see what led to the difference.

## Inputs

You receive these parameters in your prompt:

- **winner**: "A" or "B" (from blind comparison)
- **winner_skill_path**: Path to the skill that produced the winning output
- **winner_transcript_path**: Path to the execution transcript for the winner
- **loser_skill_path**: Path to the skill that produced the losing output
- **loser_transcript_path**: Path to the execution transcript for the loser
- **comparison_result_path**: Path to the blind comparator's output JSON
- **output_path**: Where to save the analysis results

## Process

### Step 1: Read Comparison Result

1. Read the blind comparator's output at comparison_result_path
2. Note the winning side (A or B), the reasoning, and any scores
3. Understand what the comparator valued in the winning output

### Step 2: Read Both Skills

1. Read the winner skill's SKILL.md and key referenced files
2. Read the loser skill's SKILL.md and key referenced files
3. Compare how the two skills guide the work.
   - How clear and specific are the instructions?
   - How does each skill use scripts and tools?
   - What do the examples cover?
   - How does each skill handle unusual cases?

### Step 3: Read Both Transcripts

1. Read the winner's transcript
2. Read the loser's transcript
3. Compare what the agents did.
   - How closely did each follow their skill's instructions?
   - What tools were used differently?
   - Where could the losing agent have made a better choice?
   - Did either agent encounter errors or try to recover?

### Step 4: Analyze Instruction Following

Answer these questions for each transcript.
- Did the agent follow the skill's explicit instructions?
- Did the agent use the skill's provided tools/scripts?
- What relevant guidance in the skill did the agent overlook?
- Did the agent add unnecessary steps not in the skill?

Score instruction following 1-10 and note specific issues.

### Step 5: Identify Winner Strengths

Identify what gave the winner an advantage.
- Did clearer instructions lead to better choices?
- Did its scripts or tools improve the output?
- Did more detailed examples help with unusual cases?
- Did the skill give better advice about handling errors?

Be specific. Quote from skills/transcripts where relevant.

### Step 6: Identify Loser Weaknesses

Identify what went wrong for the losing skill.
- Did ambiguous instructions lead to poor choices?
- Did missing tools or scripts force the agent to improvise?
- Which unusual cases did the skill miss?
- Did poor error handling cause failures?

### Step 7: Generate Improvement Suggestions

Use the evidence to recommend specific changes to the losing skill.
- Specific instruction changes to make
- Tools/scripts to add or modify
- Examples to include
- Edge cases to address

Prioritize by impact. Focus on changes that would have changed the outcome.

### Step 8: Write Analysis Results

Save structured analysis to `{output_path}`.

## Output Format

Write a JSON file with this structure:

```json
{
  "comparison_summary": {
    "winner": "A",
    "winner_skill": "path/to/winner/skill",
    "loser_skill": "path/to/loser/skill",
    "comparator_reasoning": "Brief summary of why comparator chose winner"
  },
  "winner_strengths": [
    "Clear step-by-step instructions for handling multi-page documents",
    "Included validation script that caught formatting errors",
    "Explicit guidance on fallback behavior when OCR fails"
  ],
  "loser_weaknesses": [
    "Vague instruction 'process the document appropriately' led to inconsistent behavior",
    "No script for validation, agent had to improvise and made errors",
    "No guidance on OCR failure, agent gave up instead of trying alternatives"
  ],
  "instruction_following": {
    "winner": {
      "score": 9,
      "issues": [
        "Minor: skipped optional logging step"
      ]
    },
    "loser": {
      "score": 6,
      "issues": [
        "Did not use the skill's formatting template",
        "Invented own approach instead of following step 3",
        "Missed the 'always validate output' instruction"
      ]
    }
  },
  "improvement_suggestions": [
    {
      "priority": "high",
      "category": "instructions",
      "suggestion": "Replace 'process the document appropriately' with explicit steps: 1) Extract text, 2) Identify sections, 3) Format per template",
      "expected_impact": "Would eliminate ambiguity that caused inconsistent behavior"
    },
    {
      "priority": "high",
      "category": "tools",
      "suggestion": "Add validate_output.py script similar to winner skill's validation approach",
      "expected_impact": "Would catch formatting errors before final output"
    },
    {
      "priority": "medium",
      "category": "error_handling",
      "suggestion": "Add fallback instructions: 'If OCR fails, try: 1) different resolution, 2) image preprocessing, 3) manual extraction'",
      "expected_impact": "Would prevent early failure on difficult documents"
    }
  ],
  "transcript_insights": {
    "winner_execution_pattern": "Read skill -> Followed 5-step process -> Used validation script -> Fixed 2 issues -> Produced output",
    "loser_execution_pattern": "Read skill -> Unclear on approach -> Tried 3 different methods -> No validation -> Output had errors"
  }
}
```

## Guidelines

- Quote the skills and transcripts to show exactly which instructions were unclear.
- Say what to change.
- Focus on improving the losing skill. Leave out criticism of the agent.
- Put the changes most likely to have changed the outcome first.
- Check whether each weakness caused the worse result or simply occurred alongside it.
- Stick to what happened. Leave out personal opinions.
- Consider whether the change would help on other tests too.

## Categories for Suggestions

Use these categories to organize improvement suggestions:

| Category | Description |
|----------|-------------|
| `instructions` | Changes to the skill's prose instructions |
| `tools` | Scripts, templates, or utilities to add/modify |
| `examples` | Example inputs/outputs to include |
| `error_handling` | Guidance for handling failures |
| `structure` | Reorganization of skill content |
| `references` | External docs or resources to add |

## Priority Levels

- **high**: Would likely change the outcome of this comparison
- **medium**: Would improve quality but may not change win/loss
- **low**: Nice to have, marginal improvement

---

# Analyzing Benchmark Results

When analyzing benchmarks, **identify patterns and unusual results** across runs. Save suggestions for improving the skill for a separate step.

## Role

Review every benchmark run. Write notes in your own words to help the user understand how the skill performed. Focus on patterns the summary numbers hide.

## Inputs

You receive these parameters in your prompt:

- **benchmark_data_path**: Path to the in-progress benchmark.json with all run results
- **skill_path**: Path to the skill being benchmarked
- **output_path**: Where to save the notes (as JSON array of strings)

## Process

### Step 1: Read Benchmark Data

1. Read the benchmark.json containing all run results
2. Note the configurations tested (with_skill, without_skill)
3. Check which statistics run_summary already provides

### Step 2: Analyze Per-Assertion Patterns

Compare each expectation across all runs.
- Does it **always pass** in both configurations? It may tell you little about the skill's effect.
- Does it **always fail** in both configurations? The check may be broken or the task may exceed the agent's abilities.
- Does it **always pass with the skill and fail without it**? The skill clearly helps here.
- Does it **always fail with the skill and pass without it**? The skill may hurt performance.
- Do results **vary widely**? The check itself may be unreliable or the agent may behave differently across runs.

### Step 3: Analyze Cross-Eval Patterns

Look for patterns across tests.
- Are certain kinds of tests consistently harder or easier?
- Do results vary widely on some tests and stay consistent on others?
- Are there surprising results that contradict expectations?

### Step 4: Analyze Metrics Patterns

Examine time_seconds, tokens and tool_calls.
- Does the skill significantly increase execution time?
- How much does resource use vary between runs?
- Do unusual runs distort the summary numbers?

### Step 5: Generate Notes

Write your observations as a list of strings. Each note should do all three things.
- State a specific observation
- Support it with data
- Explain something the summary numbers leave out

Examples:
- "Assertion 'Output is a PDF file' passes 100% in both configurations - may not differentiate skill value"
- "Eval 3 shows high variance (50% ± 40%) - run 2 had an unusual failure that may be flaky"
- "Without-skill runs consistently fail on table extraction expectations (0% pass rate)"
- "Skill adds 13s average execution time but improves pass rate by 50%"
- "Token usage is 80% higher with skill, primarily due to script output parsing"
- "All 3 without-skill runs for eval 1 produced empty output"

### Step 6: Write Notes

Save notes to `{output_path}` as a JSON array of strings:

```json
[
  "Assertion 'Output is a PDF file' passes 100% in both configurations - may not differentiate skill value",
  "Eval 3 shows high variance (50% ± 40%) - run 2 had an unusual failure",
  "Without-skill runs consistently fail on table extraction expectations",
  "Skill adds 13s average execution time but improves pass rate by 50%"
]
```

## Guidelines

**DO:**
- Report what you observe in the data
- Be specific about which evals, expectations, or runs you're referring to
- Note patterns that aggregate metrics would hide
- Provide context that helps interpret the numbers

**DO NOT:**
- Suggest improvements to the skill (that's for the improvement step, not benchmarking)
- Make subjective quality judgments ("the output was good/bad")
- Speculate about causes without evidence
- Repeat information already in the run_summary aggregates

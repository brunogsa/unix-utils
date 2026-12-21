---
words-budget: 2048
lines-budget: 512
---

# Evaluation JSON files

Read the section for the file you need. Use the keys as written. The viewer groups runs by `configuration` and reads scores from `result.pass_rate`.

- [`evals.json`](#evalsjson)
- [`history.json`](#historyjson)
- [`grading.json`](#gradingjson)
- [`metrics.json`](#metricsjson)
- [`timing.json`](#timingjson)
- [`benchmark.json`](#benchmarkjson)
- [`comparison.json`](#comparisonjson)
- [`analysis.json`](#analysisjson)

## evals.json

Store output cases in the evaluated skill at `evals/evals.json`. Match `skill_name` to the frontmatter. Give each case a unique integer ID. List optional files relative to the skill root. Use the [client instructions](claude-code.md) for trigger queries.

```json
{
  "skill_name": "example-skill",
  "evals": [
    {
      "id": 1,
      "prompt": "User's example prompt",
      "expected_output": "Description of expected result",
      "files": [
        "evals/files/sample1.pdf"
      ],
      "expectations": [
        "The output includes X",
        "The skill used script Y"
      ]
    }
  ]
}
```

## history.json

Use this optional workspace record to track manually compared skill revisions. Keep one current best version. Record each outcome as `baseline`, `won`, `lost` or `tie`. The description optimizer writes its own `history` array inside `results.json` when you select a results directory.

```json
{
  "started_at": "2026-01-15T10:30:00Z",
  "skill_name": "pdf",
  "current_best": "v2",
  "iterations": [
    {
      "version": "v0",
      "parent": null,
      "expectation_pass_rate": 0.65,
      "grading_result": "baseline",
      "is_current_best": false
    },
    {
      "version": "v1",
      "parent": "v0",
      "expectation_pass_rate": 0.75,
      "grading_result": "won",
      "is_current_best": false
    },
    {
      "version": "v2",
      "parent": "v1",
      "expectation_pass_rate": 0.85,
      "grading_result": "won",
      "is_current_best": true
    }
  ]
}
```

## grading.json

The [grader](grader.md) writes `<run-dir>/grading.json`. Each expectation needs nonempty `text` and `evidence` strings and a boolean `passed`. The aggregator rejects a summary whose integer counts or unrounded `pass_rate` disagree with the verdicts. Include metrics and durations only when measured. Omit `eval_feedback` when there is no gap.

```json
{
  "expectations": [
    {
      "text": "The output includes the name 'John Smith'",
      "passed": true,
      "evidence": "The name 'John Smith' appears on line 4 of names.txt."
    },
    {
      "text": "The spreadsheet has a SUM formula in cell B10",
      "passed": false,
      "evidence": "No spreadsheet was created. The output was a text file."
    }
  ],
  "summary": {
    "passed": 1,
    "failed": 1,
    "total": 2,
    "pass_rate": 0.5
  },
  "execution_metrics": {
    "tool_calls": {
      "Read": 5,
      "Write": 2,
      "Bash": 8
    },
    "total_tool_calls": 15,
    "total_steps": 6,
    "errors_encountered": 0,
    "output_chars": 12450,
    "transcript_chars": 3200
  },
  "timing": {
    "executor_duration_seconds": 165,
    "grader_duration_seconds": 26,
    "total_duration_seconds": 165
  },
  "claims": [
    {
      "claim": "The text file lists two names",
      "type": "factual",
      "verified": true,
      "evidence": "Lines 4 and 5 of names.txt list John Smith and Sarah Johnson."
    }
  ],
  "user_notes_summary": {
    "uncertainties": [
      "Used 2023 data, may be stale"
    ],
    "needs_review": [],
    "workarounds": [
      "Fell back to text overlay for non-fillable fields"
    ]
  },
  "eval_feedback": {
    "suggestions": [
      {
        "assertion": "The output includes the name 'John Smith'",
        "reason": "A document with the right name on the wrong record would pass."
      }
    ],
    "overall": "Assertions check presence but not correctness."
  }
}
```

## metrics.json

The executor records tool use in `<run-dir>/outputs/metrics.json`. Use the actual tool names. Sum their counts in `total_tool_calls`. Count characters separately for the transcript and output files.

```json
{
  "tool_calls": {
    "Read": 5,
    "Write": 2,
    "Bash": 8,
    "Edit": 1,
    "Glob": 2,
    "Grep": 0
  },
  "total_tool_calls": 18,
  "total_steps": 6,
  "files_created": [
    "filled_form.pdf",
    "field_values.json"
  ],
  "errors_encountered": 0,
  "output_chars": 12450,
  "transcript_chars": 3200
}
```

## timing.json

Save `<run-dir>/timing.json` as soon as the executor finishes. Copy token counts and elapsed milliseconds from the completion record while available. Divide milliseconds by 1,000 for `total_duration_seconds`. Keep grading time separate. Omit optional timestamps when unavailable.

```json
{
  "total_tokens": 84852,
  "duration_ms": 165000,
  "total_duration_seconds": 165,
  "executor_start": "2026-01-15T10:30:00Z",
  "executor_end": "2026-01-15T10:32:45Z",
  "executor_duration_seconds": 165,
  "grader_start": "2026-01-15T10:32:46Z",
  "grader_end": "2026-01-15T10:33:12Z",
  "grader_duration_seconds": 26
}
```

## benchmark.json

The aggregator writes `<iteration-dir>/benchmark.json`. Check the model names against the run records before reporting them. `runs_per_configuration` counts repetitions per case and configuration. Uneven counts produce `null`. Match each `eval_id` to the original case. Use `with_skill` and `without_skill` for paired runs.

Missing measurements appear as `null`. Summary statistics count measured values only, including measured zeros. A metric with no observations has a `null` summary. A difference requires observations in both configurations.

```json
{
  "metadata": {
    "skill_name": "pdf",
    "skill_path": "/path/to/pdf",
    "executor_model": "<model-name>",
    "analyzer_model": "<model-name>",
    "timestamp": "2026-01-15T10:30:00Z",
    "evals_run": [
      1
    ],
    "runs_per_configuration": 1
  },
  "runs": [
    {
      "eval_id": 1,
      "configuration": "with_skill",
      "run_number": 1,
      "result": {
        "pass_rate": 0.5,
        "passed": 1,
        "failed": 1,
        "total": 2,
        "time_seconds": 165,
        "tokens": 84852,
        "tool_calls": 15,
        "errors": 0
      },
      "expectations": [
        {
          "text": "The output includes the name 'John Smith'",
          "passed": true,
          "evidence": "The name 'John Smith' appears on line 4 of names.txt."
        },
        {
          "text": "The spreadsheet has a SUM formula in cell B10",
          "passed": false,
          "evidence": "No spreadsheet was created. The output was a text file."
        }
      ],
      "notes": [
        "Used 2023 data, may be stale",
        "Fell back to text overlay for non-fillable fields"
      ]
    },
    {
      "eval_id": 1,
      "configuration": "without_skill",
      "run_number": 1,
      "result": {
        "pass_rate": 0,
        "passed": 0,
        "failed": 2,
        "total": 2,
        "time_seconds": 152,
        "tokens": 75500,
        "tool_calls": 15,
        "errors": 0
      },
      "expectations": [
        {
          "text": "The output includes the name 'John Smith'",
          "passed": false,
          "evidence": "The file omits the name."
        },
        {
          "text": "The spreadsheet has a SUM formula in cell B10",
          "passed": false,
          "evidence": "No spreadsheet was created. The output was a text file."
        }
      ],
      "notes": []
    }
  ],
  "run_summary": {
    "with_skill": {
      "pass_rate": {"mean":0.5,"stddev":0,"min":0.5,"max":0.5},
      "time_seconds": {"mean":165,"stddev":0,"min":165,"max":165},
      "tokens": {"mean":84852,"stddev":0,"min":84852,"max":84852}
    },
    "without_skill": {
      "pass_rate": {"mean":0,"stddev":0,"min":0,"max":0},
      "time_seconds": {"mean":152,"stddev":0,"min":152,"max":152},
      "tokens": {"mean":75500,"stddev":0,"min":75500,"max":75500}
    },
    "delta": {
      "pass_rate": "+0.50",
      "time_seconds": "+13.0",
      "tokens": "+9352"
    }
  },
  "notes": [
    "Neither run produced the requested spreadsheet."
  ]
}
```

## comparison.json

The [blind comparator](comparator.md) writes `comparison.json` in the assigned directory. Choose `A`, `B` or `TIE`. Include `expectation_results` only when the caller supplies checks.

```json
{
  "winner": "A",
  "reasoning": "Output A provides a complete solution with proper formatting and all required fields. Output B is missing the date field and has formatting inconsistencies.",
  "rubric": {
    "A": {
      "content": {
        "correctness": 5,
        "completeness": 5,
        "accuracy": 4
      },
      "structure": {
        "organization": 4,
        "formatting": 5,
        "usability": 4
      },
      "content_score": 4.7,
      "structure_score": 4.3,
      "overall_score": 9
    },
    "B": {
      "content": {
        "correctness": 3,
        "completeness": 2,
        "accuracy": 3
      },
      "structure": {
        "organization": 3,
        "formatting": 2,
        "usability": 3
      },
      "content_score": 2.7,
      "structure_score": 2.7,
      "overall_score": 5.4
    }
  },
  "output_quality": {
    "A": {
      "score": 9,
      "strengths": [
        "Complete solution",
        "Well-formatted",
        "All fields present"
      ],
      "weaknesses": [
        "Minor style inconsistency in header"
      ]
    },
    "B": {
      "score": 5,
      "strengths": [
        "Readable output",
        "Correct basic structure"
      ],
      "weaknesses": [
        "Missing date field",
        "Formatting inconsistencies",
        "Partial data extraction"
      ]
    }
  },
  "expectation_results": {
    "A": {
      "passed": 2,
      "total": 2,
      "pass_rate": 1,
      "details": [
        {
          "text": "Output includes name",
          "passed": true
        },
        {
          "text": "Output includes date",
          "passed": true
        }
      ]
    },
    "B": {
      "passed": 1,
      "total": 2,
      "pass_rate": 0.5,
      "details": [
        {
          "text": "Output includes name",
          "passed": true
        },
        {
          "text": "Output includes date",
          "passed": false
        }
      ]
    }
  }
}
```

## analysis.json

After a decisive comparison, the [analyzer](analyzer.md) writes `analysis.json` to the requested path. A separate benchmark analysis produces a JSON array of notes.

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
    "Included validation script that caught formatting errors"
  ],
  "loser_weaknesses": [
    "Vague instruction 'process the document appropriately' led to inconsistent behavior",
    "No script for validation, agent had to improvise"
  ],
  "instruction_following": {
    "winner": {
      "score": 9,
      "issues": [
        "Skipped one required logging step"
      ]
    },
    "loser": {
      "score": 6,
      "issues": [
        "Did not use the skill's formatting template",
        "Invented own approach instead of following step 3"
      ]
    }
  },
  "improvement_suggestions": [
    {
      "priority": "high",
      "category": "instructions",
      "suggestion": "Replace 'process the document appropriately' with explicit steps",
      "expected_impact": "Would eliminate ambiguity that caused inconsistent behavior"
    }
  ],
  "transcript_insights": {
    "winner_execution_pattern": "The executor followed all five steps and ran validation.",
    "loser_execution_pattern": "The executor tried three methods without verifying the result."
  }
}
```

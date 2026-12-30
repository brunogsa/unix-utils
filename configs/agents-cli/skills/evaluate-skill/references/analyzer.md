# Analyze evaluation results

Use the comparison procedure after a blind decision. Use the benchmark procedure when the caller wants patterns across runs. Keep the two outputs separate.

Apply [reviewer standards](../../reviewer-standards/SKILL.md) when checking a completed comparison against the transcripts.

## Explain a blind decision

Read `comparison_result_path` before inspecting either skill. Check that its winner matches the caller's `winner` of `A` or `B`. If the comparison ended in a tie, report the tie without assigning winning and losing roles. Stop on conflicting results.

Read both skill versions at `winner_skill_path` and `loser_skill_path`, then both transcripts at `winner_transcript_path` and `loser_transcript_path`. Compare the instructions, examples, scripts and handling of failures. Identify where the two runs diverged and cite the relevant instructions and transcript steps.

Score each run's adherence to its instructions from 1 to 10. Record skipped requirements, overlooked tools and unnecessary steps. Distinguish missing guidance from guidance the executor ignored. Identify evidence for each strength and weakness, including any recovery after an error.

Recommend specific changes to the losing skill. Explain the expected effect of each change. Use one category per suggestion.

| Category | Change |
| --- | --- |
| `instructions` | Clarify directions. |
| `tools` | Add or change scripts or templates. |
| `examples` | Show inputs and expected outputs. |
| `error_handling` | Explain how to handle failure. |
| `structure` | Reorganize related steps. |
| `references` | Supply missing background material. |

Use `high` for changes likely to reverse the result, `medium` for improvements that may leave the result unchanged and `low` for minor improvements. Write [analysis.json](schemas.md#analysisjson) to `output_path`.

## Explain benchmark patterns

Read [benchmark.json](schemas.md#benchmarkjson) at `benchmark_data_path` and the skill at `skill_path`. Check the configurations, individual results and existing summary before drawing conclusions.

- Flag expectations that always pass or always fail for both configurations.

- Identify checks that distinguish the variants and checks that vary across repetitions.

- Compare tasks. Identify recurring failures, unexpected differences and cases where one unusual run changes the conclusion.

- Compare elapsed time, tokens and tool calls across runs. Report missing measurements and exclude unsupported comparisons.

Write a JSON array of strings to `output_path`. Each note should identify an evaluation, expectation or run and give the counts or measurements behind an observation the summary omits. For example, "All 3 baseline runs for case 1 produced empty files."

Reserve recommendations for the improvement step. Omit subjective judgments and unsupported explanations.

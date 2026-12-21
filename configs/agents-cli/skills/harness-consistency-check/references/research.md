# Research backing - consistency-check

These papers inform which checks `SKILL.md` runs, how reviewers rate confidence and how to compare independent reviews.

## Conflict detection in instructions

- **ConInstruct** (arXiv:[2511.14342](https://arxiv.org/abs/2511.14342)) tests whether models detect conflicts. Claude-4.5-Sonnet scored 87.3% F1 and missed about one in eight conflicts at runtime. That supports checking instructions before use.

- **Control Illusion** (arXiv:[2502.15851](https://arxiv.org/html/2502.15851v1)) found that models followed system and user prompt priorities unpredictably. Only explicit rules for resolving conflicts reliably helped.
- **Reasoning Up the Instruction Ladder** (arXiv:[2511.04694](https://arxiv.org/abs/2511.04694)) treats priority resolution as a constraint satisfaction problem. The model excludes untagged constraints.

## LLM-judge calibration & over-flagging

- **Same Verdict, Different Reasons** (arXiv:[2604.16383](https://arxiv.org/html/2604.16383v1)) attributed about 77% of false positives in a medical chatbot study to "over-flagging non-essential gaps." Giving judges a few examples amplified the bias.

- **I-CALM** (arXiv:[2604.03904](https://arxiv.org/pdf/2604.03904)) reduced errors by rewarding models for withholding answers on error-prone cases according to confidence. It informs the confidence rubric and the check that challenges each finding.

- **Conformal Abstention** (arXiv:[2405.01563](https://arxiv.org/pdf/2405.01563)) uses conformal prediction to decide when to withhold an answer. It supports the "default state is silence" rule.
- **Behaviorally Calibrated RL** (arXiv:[2512.19920](https://arxiv.org/pdf/2512.19920)) finds that reinforcement learning from human feedback makes models less willing to withhold answers. Explicit calibration counters that bias.
- **The Silent Judge** (arXiv:[2509.26072](https://arxiv.org/pdf/2509.26072)) describes shortcuts LLM judges take. It supports the report-only default and adversarial check.

## Sycophancy / over-criticism in code review

- **Linear Probe Penalties Reduce LLM Sycophancy** (arXiv:[2412.00967](https://arxiv.org/abs/2412.00967)) supports requiring a minimum confidence level to reduce unwarranted agreement.

- **Systematic Overcorrection in Requirement Conformance Judgement** (arXiv:[2603.00539](https://arxiv.org/pdf/2603.00539)) found that adversarial wording reversed Claude Code’s judgments in 88% of cases. This supports challenging draft findings.

- **Challenging the Evaluator: Sycophancy Under User Rebuttal** ([ResearchGate](https://www.researchgate.net/publication/397419704_Challenging_the_Evaluator_LLM_Sycophancy_Under_User_Rebuttal)) found that judges changed their minds when users disagreed.

  Hiding metadata and using neutral prompts restored 94% accuracy.

## Instruction-load decay

- **IFScale - Jaroslawicz 2025** (arXiv:[2507.11538](https://arxiv.org/abs/2507.11538)) measures how much less reliably models follow instructions as the number of rules grows.
  - Across frontier models, adherence drops after about 200 instructions. This supports heuristic #4 on merging duplicate rules.

## Prompt quality / linting

- **PromptDoctor** (arXiv:[2501.12521](https://arxiv.org/abs/2501.12521)) uses evidence from experiments to check prompts for problems. It supports using this skill to check what instructions mean.
- **CNL-P** (arXiv:[2508.06942](https://arxiv.org/pdf/2508.06942)) describes Constrained Natural Language for prompts. Two arguments apply here.
  - The *grammar-precision argument* supports heuristic 7 on using the same term consistently across prompts.
  - The *testable-predicate argument* supports heuristic 2. An `UNLESS X` clause can resolve conflicting rules only if the reader can test X.

- **PromptPrism** (arXiv:[2505.12592](https://arxiv.org/pdf/2505.12592)) uses linguistics to classify prompts. It supports checking how instructions are structured.

# Research backing - consistency-check

The linked papers inform the heuristics, judge calibration and self-consistency guidance in `SKILL.md`.

## Conflict detection in instructions

- **ConInstruct** (arXiv:[2511.14342](https://arxiv.org/abs/2511.14342)) - benchmark of LLM conflict-detection ability. Claude-4.5-Sonnet F1 = 87.3%; ~1-in-8 conflicts missed at runtime. Argues for static detection upstream.
- **Control Illusion** (arXiv:[2502.15851](https://arxiv.org/html/2502.15851v1)) - system/user prompt hierarchies fail unpredictably. Explicit arbitration clauses are the only reliable intervention.
- **Reasoning Up the Instruction Ladder** (arXiv:[2511.04694](https://arxiv.org/abs/2511.04694)) treats priority resolution as a constraint satisfaction problem. The model excludes untagged constraints.

## LLM-judge calibration & over-flagging

- **Same Verdict, Different Reasons** (arXiv:[2604.16383](https://arxiv.org/html/2604.16383v1)) - medical-chatbot judge study: ~77% of false positives are "over-flagging non-essential gaps." Few-shot prompting amplifies the bias.

- **I-CALM** (arXiv:[2604.03904](https://arxiv.org/pdf/2604.03904)) rewards abstention on error-prone cases according to confidence, reducing false answers. It informs the confidence rubric and adversarial check.

- **Conformal Abstention** (arXiv:[2405.01563](https://arxiv.org/pdf/2405.01563)) uses conformal prediction to calibrate abstention. It supports the "default state is silence" rule.
- **Behaviorally Calibrated RL** (arXiv:[2512.19920](https://arxiv.org/pdf/2512.19920)) finds that RLHF makes models less willing to abstain. Explicit calibration counters that bias.
- **The Silent Judge** (arXiv:[2509.26072](https://arxiv.org/pdf/2509.26072)) describes shortcuts LLM judges take. It supports the report-only default and adversarial check.

## Sycophancy / over-criticism in code review

- **Linear Probe Penalties Reduce LLM Sycophancy** (arXiv:[2412.00967](https://arxiv.org/abs/2412.00967)) - confidence floors counter sycophancy.

- **Systematic Overcorrection in Requirement Conformance Judgement** (arXiv:[2603.00539](https://arxiv.org/pdf/2603.00539)) - adversarial framing flips Claude Code judgments in 88% of cases. Justifies adversarial sanity-check before shipping findings.

- **Challenging the Evaluator: Sycophancy Under User Rebuttal** ([ResearchGate](https://www.researchgate.net/publication/397419704_Challenging_the_Evaluator_LLM_Sycophancy_Under_User_Rebuttal)) - judges flip under disagreement; debiasing via metadata redaction + neutral prompting restores 94% accuracy.

## Instruction-load decay

- **IFScale - Jaroslawicz 2025** (arXiv:[2507.11538](https://arxiv.org/abs/2507.11538)) - measures instruction-following degradation as the constraint count grows.
  - Across frontier models, adherence drops after about 200 instructions. This supports heuristic #4 on merging duplicate rules.

## Prompt quality / linting

- **PromptDoctor** (arXiv:[2501.12521](https://arxiv.org/abs/2501.12521)) - empirically-grounded prompt linter; supports a "semantic linter" framing for this skill.
- **CNL-P** (arXiv:[2508.06942](https://arxiv.org/pdf/2508.06942)) - Constrained Natural Language for prompts. Two aspects cited:
  - The *grammar-precision argument* supports heuristic 7 on using the same term consistently across prompts.
  - The *testable-predicate argument* supports heuristic 2. An `UNLESS X` clause can resolve conflicting rules only if the reader can test X.

- **PromptPrism** (arXiv:[2505.12592](https://arxiv.org/pdf/2505.12592)) - linguistically-inspired prompt taxonomy; supports structural heuristics.

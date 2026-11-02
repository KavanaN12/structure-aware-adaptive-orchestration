# Experimental Protocol: Structure-Aware Adaptive Multi-Agent Orchestration

## 1. Overview & Research Objectives

This document establishes the formal, reproducible experimental protocol for evaluating **Structure-Aware Adaptive Multi-Agent Orchestration** against conventional fixed-topology multi-agent and single-agent software engineering baselines.

> [!IMPORTANT]
> **Exploratory Pilot Scope Notice**: This protocol defines an **exploratory pilot evaluation** (15 curated tasks) designed to test operational feasibility, measure initial effect sizes, and establish reproducible instrumentation on a standard local developer machine (16 GB RAM laptop with local Ollama `qwen2.5-coder:1.5b`). It is **not** a generalizable macro-benchmark representing full real-world software engineering distributions (such as SWE-bench or Defects4J). Broader claims of generalizability require macro-benchmark evaluation.

The goal is to empirically investigate whether gating multi-agent workflow topologies based on deterministic static structure metrics (Tree-sitter AST metrics and repository dependency graphs) yields measurable advantages in:
1. **Computational Efficiency**: Reduction in prompt/completion tokens and wall-clock latency.
2. **Reliability & Signature Preservation**: Maintenance of high task completion accuracy (`pass@1`) while detecting and preventing breaking interface regressions on heavily coupled components.
3. **Explanation Faithfulness**: Generation of accurate architectural rationales objectively aligned with deterministic AST structural diffs.

---

## 2. Research Questions & Hypotheses

### RQ1: Computational & Token Efficiency
*Does structure-aware adaptive workflow routing significantly reduce total token expenditure, model calls, and latency compared to a fixed heavy multi-agent workflow, without compromising functional accuracy?*
- **Hypothesis $H_1$ (Efficiency Target Effect Size)**: On low- and medium-complexity tasks, adaptive routing is hypothesized to achieve target reductions of approximately 40% in total token consumption and 35% in wall-clock execution time compared to a uniform 4-subtask multi-agent baseline, while maintaining parity in functional pass rate (`pass@1`). These percentages are target effect sizes to be tested empirically, not guaranteed outcomes.

### RQ2: Structural Safety & Signature Preservation on Coupled Tasks
*Does structure-aware multi-agent orchestration improve functional correctness and reduce signature regressions on high-complexity, highly-coupled tasks compared to a fixed single-agent baseline?*
- **Hypothesis $H_2$ (Coupling Robustness)**: On high-complexity tasks characterized by significant fan-in ($\ge 4$) and blast radius ($\ge 6$), structure-aware orchestration (activating impact analysis and AST signature verification) is hypothesized to achieve a higher functional pass rate and lower signature-regression rate ($R_{\text{reg}}$) than a single-agent baseline.
- **Operational Definition of Signature Regression**:
  A modification induces a signature regression if AST extraction of the target callable before and after modification reveals:
  1. Removal of an existing parameter that callers depend upon.
  2. Addition of a new parameter without a default value (breaking existing positional/keyword callers).
  3. Reordering of positional parameters.
  4. Incompatible change to return type annotations.
  *Note: AST signature verification checks interface compatibility, but does not guarantee that semantic behavioral assumptions (e.g. expected value ranges or invariants) are never violated.*

### RQ3: Structural Signal Ablation
*What are the relative empirical contributions of local Tree-sitter AST metrics ($S_{\text{local}}$) versus global repository call-graph metrics ($S_{\text{structural}}$) in routing decisions and workflow efficacy?*
- **Hypothesis $H_3$ (Orthogonal Synergy)**: Local AST metrics alone fail to distinguish isolated complex functions from architectural bottlenecks, while repository graph metrics alone fail to detect algorithmic branching in leaf functions. The convex combination ($0.35 \cdot S_{\text{local}} + 0.65 \cdot S_{\text{structural}}$) is hypothesized to yield superior tier separation compared to either metric in isolation.

### RQ4: Explanation Grounding & Objective Faithfulness
*Does conditioning code explanation agents on deterministic AST structural diffs increase factual alignment with actual code changes compared to unconditioned natural language explanations?*
- **Hypothesis $H_4$ (Explanation Faithfulness)**: Architectural explanations generated with explicit AST structural diff conditioning achieve higher precision and recall in reporting modified symbols than unconditioned baseline explanations.
- **Objective Faithfulness Rubric**:
  - **Ground Truth Entities ($E_{\text{true}}$)**: The exact set of functions, methods, and classes modified, added, or removed as computed by `ASTAnalyzer.compute_ast_diff()`.
  - **Claimed Entities ($E_{\text{claimed}}$)**: The set of code symbols explicitly identified as modified, added, or removed in the generated explanation text.
  - **True Positives ($TP$)**: $E_{\text{true}} \cap E_{\text{claimed}}$.
  - **False Positives ($FP$)**: $E_{\text{claimed}} \setminus E_{\text{true}}$ (hallucinated modifications).
  - **False Negatives ($FN$)**: $E_{\text{true}} \setminus E_{\text{claimed}}$ (omitted modifications).
  - **Faithfulness Precision**: $\frac{|TP|}{|TP| + |FP|}$.
  - **Faithfulness Recall**: $\frac{|TP|}{|TP| + |FN|}$.
  *Note: Perfect 100% precision is not assumed a priori; empirical precision and recall will be measured and reported directly.*

---

## 3. Experimental Baselines

To rigorously measure comparative performance, three configurations will be evaluated across identical tasks using identical models (`ollama/qwen2.5-coder:1.5b`), identical prompts where roles overlap, identical inputs, identical 90-second timeouts, and identical evaluation criteria:

```
+------------------------------------------------------------------------------------+
| 1. Baseline: Single-Agent (Direct Code Modification)                               |
|    [ CodeModifierAgent ]                                                           |
+------------------------------------------------------------------------------------+
| 2. Baseline: Fixed Heavy Multi-Agent (Uniform 4-Subtask Pipeline)                 |
|    [ ImpactAnalysis ] -> [ CodeModifier ] -> [ StructureVerify ] -> [ Explainer ] |
+------------------------------------------------------------------------------------+
| 3. Proposed: Structure-Aware Adaptive Orchestrator                                 |
|    Target Code & Repo Graph -> ComplexityEngine (C in [0.0, 1.0])                  |
|    |- LOW    (C < 0.35):          [ CodeModifier ]                                 |
|    |- MEDIUM (0.35 <= C < 0.65):    [ CodeModifier ] -> [ Explainer ]              |
|    \- HIGH   (C >= 0.65):         [ ImpactAnalysis ] -> [ Modifier ] ->            |
|                                   [ StructureVerify ] -> [ Explainer ]             |
+------------------------------------------------------------------------------------+
```

1. **`Single-Agent` (Minimal Baseline)**:
   - Dispatches only `CodeModifierAgent` regardless of task complexity or repository coupling.
   - Represents the fastest and least token-intensive configuration, but lacks impact awareness and post-modification verification.
2. **`Fixed-MultiAgent` (Heavy Committee Baseline)**:
   - Dispatches the complete 4-subtask sequence for every task: `ImpactAnalysisAgent` $\rightarrow$ `CodeModifierAgent` $\rightarrow$ `StructureVerificationAgent` $\rightarrow$ `CodeExplainerAgent`.
   - Uses the identical agent implementations, prompts, and parameters as the adaptive workflow.
3. **`Adaptive-Orchestrator` (Proposed System)**:
   - Automatically computes $C = 0.35 \cdot S_{\text{local}} + 0.65 \cdot S_{\text{structural}}$ (or local AST fallback).
   - Routes dynamically to LOW, MEDIUM, or HIGH workflow.

---

## 4. Quantitative Evaluation Metrics

For every task run:

| Metric | Symbol | Unit / Type | Definition / Measurement Method |
|:---|:---|:---|:---|
| **Functional Pass** | `pass@1` | Boolean (0/1) | Whether modified code satisfies 100% of deterministic unit test assertions in an isolated namespace. |
| **Syntax Validity** | `syn@1` | Boolean (0/1) | Whether output parses cleanly without Tree-sitter `ERROR` or `MISSING` nodes. |
| **Signature Preserved** | `sig_ok` | Boolean (0/1) | Whether target interface conforms to the pre-modification signature criteria. |
| **Structural Regression Rate** | $R_{\text{reg}}$ | Percentage (%) | Percentage of tasks where the modification introduces a signature regression. |
| **Prompt Tokens** | $T_{\text{in}}$ | Integer or `null` | Cumulative prompt tokens reported by LLM response metadata. Recorded as `null` if unavailable from local Ollama. |
| **Completion Tokens** | $T_{\text{out}}$ | Integer or `null` | Cumulative completion tokens reported by LLM response metadata. Recorded as `null` if unavailable from local Ollama. |
| **Total Tokens** | $T_{\text{total}}$ | Integer or `null` | $T_{\text{in}} + T_{\text{out}}$, or `null` if token usage is unreturned by the provider. |
| **Wall-Clock Latency** | $t_{\text{elapsed}}$ | Seconds (s) | High-resolution elapsed execution time via `time.perf_counter()`. |
| **Peak Memory (RSS)** | $M_{\text{peak}}$ | Megabytes (MB) | Resident Set Size of the evaluation process via `psutil.Process().memory_info().rss`. |
| **Model Invocations** | $K_{\text{calls}}$ | Integer count | Number of LLM generation calls dispatched per task. |
| **Execution Status** | `status` | Categorical | `success`, `failure`, `timeout`, or `error`. All failures and errors are preserved in results. |

---

## 5. Ablation Study Configurations

To evaluate individual architectural components, four variants will be tested on the HIGH complexity subset:

1. **Full Adaptive System**:
   - $w_{\text{local}} = 0.35, w_{\text{structural}} = 0.65$, complete verification pipeline.
2. **Ablation 1 (Local-Only, $w_{\text{structural}} = 0.0, w_{\text{local}} = 1.0$)**:
   - Scores complexity purely on Tree-sitter AST metrics.
3. **Ablation 2 (Graph-Only, $w_{\text{local}} = 0.0, w_{\text{structural}} = 1.0$)**:
   - Scores complexity purely on blast radius, fan-in, fan-out, depth, and cycle detection.
4. **Ablation 3 (No AST Verification)**:
   - HIGH workflow executed without `StructureVerificationAgent`.

---

## 6. Exploratory Pilot Dataset & Workload Sizing

### A. Hardware & Environmental Constraints
- **Target Hardware**: 16 GB RAM laptop, Windows 11, multicore CPU.
- **Inference Engine**: Local Ollama instance (`http://localhost:11434`) running `qwen2.5-coder:1.5b`.
- **Local-Only Enforcement**:
  - `LITELLM_LOCAL_MODEL_COST_MAP="True"` set.
  - LiteLLM telemetry and remote analytics disabled (`litellm.telemetry = False`).
  - Base URL strictly targeted to `http://localhost:11434`.
- **Execution Mode**: Strictly sequential execution with a 1-second cooldown between tasks to prevent Windows socket exhaustion.

### B. Exploratory Pilot Tasks (15 Curated Scenarios)

#### Tier 1: LOW Complexity (5 Tasks, Isolated Leaf Functions)
- **Task L1 (`math_square`)**: Fix buggy arithmetic power logic in leaf math utility.
- **Task L2 (`str_slugify`)**: Add hyphen normalization to a standalone text utility function.
- **Task L3 (`validate_email`)**: Fix regex boundary check in an isolated validation helper.
- **Task L4 (`celsius_to_fahr`)**: Correct conversion constant in a single temperature conversion function.
- **Task L5 (`clamp_range`)**: Fix boundary comparison operators in an isolated clamping utility.
- *Structural Characteristics*: 1–15 LOC, cyclomatic complexity = 1–2, Fan-in = 0, Blast radius = 0. Expected $C < 0.35$.

#### Tier 2: MEDIUM Complexity (5 Tasks, Branch-Heavy Functions)
- **Task M1 (`filter_and_scale`)**: Change scaling operation from addition to multiplication in a branched filtering loop.
- **Task M2 (`paginate_records`)**: Implement boundary clamping and page slicing over nested dictionary collections.
- **Task M3 (`parse_query_params`)**: Refactor nested type-casting logic with fallback defaults in a request parser.
- **Task M4 (`merge_sorted_intervals`)**: Correct interval overlap condition in a multi-branch interval merger.
- **Task M5 (`compute_levenshtein`)**: Implement matrix initialization bounds in a string distance calculator.
- *Structural Characteristics*: 20–45 LOC, cyclomatic complexity = 3–6, Fan-in = 0–1, Blast radius = 0–1. Expected $0.35 \le C < 0.65$.

#### Tier 3: HIGH Complexity (5 Tasks, Multi-File Coupled Repositories)
- **Task H1 (`base_transformer`)**: Modify value scaling in `BaseTransformer.transform` called across 12 downstream service modules; preserve signature.
- **Task H2 (`event_dispatcher`)**: Refactor dispatch event payload structure in a central event bus inherited by 8 specialized handlers.
- **Task H3 (`cache_backend`)**: Update key hashing and TTL calculation in a core cache interface with 6 caller modules and 2 subclasses.
- **Task H4 (`config_resolver`)**: Update inheritance override logic in a central configuration loader referenced by 10 service modules.
- **Task H5 (`auth_authenticator`)**: Add claims validation in a central token validator with circular import safeguards and 7 dependent route handlers.
- *Structural Characteristics*: Multi-file fixtures, Fan-in = 4–12, Blast radius = 6–12, cyclomatic complexity = 3–6. Expected $C \ge 0.65$.

---

## 7. Execution Protocol & Result Logging

### A. Pilot Phases
1. **Pilot A (Smoke Verification)**:
   - 3 representative tasks (1 LOW: L1, 1 MEDIUM: M1, 1 HIGH: H1) $\times$ 3 configurations $\times$ 1 repetition = **9 runs**.
   - Validates end-to-end runner stability, token availability, memory footprint, and error capture.
2. **Pilot B (Full Exploratory Evaluation)**:
   - 15 tasks $\times$ 3 configurations $\times$ 3 repetitions = **135 runs**.
   - Initiated only after Pilot A results are thoroughly reviewed and approved.

### B. Result Data Schema (JSONL)
All results are appended to `experiments/results/pilot_results.jsonl`:
```json
{
  "trial_id": "pilotA_001",
  "task_id": "H1_base_transformer",
  "tier": "HIGH",
  "configuration": "Adaptive-Orchestrator",
  "repetition": 1,
  "complexity_score": 0.6993,
  "selected_workflow": "HIGH",
  "status": "success",
  "execution_time_sec": 29.15,
  "peak_memory_mb": 142.8,
  "prompt_tokens": 3148,
  "completion_tokens": 810,
  "total_tokens": 3958,
  "token_data_available": true,
  "model_calls": 2,
  "ast_syntax_valid": true,
  "behavioral_test_passed": true,
  "signature_preserved": true,
  "error_msg": null
}
```

---

## 8. Risk Management & Experimental Safeguards

1. **Strict Local Execution**:
   - Only local Ollama at `http://localhost:11434` is queried.
   - LiteLLM remote cost calculation and telemetry are disabled.
2. **Token Availability Verification**:
   - If local Ollama does not supply token counters in response metadata, token values are explicitly recorded as `null` and `token_data_available: false`. Synthetic token estimates are strictly prohibited.
3. **Process & Socket Isolation**:
   - Clean sequential execution avoids event loop contention.
   - Each trial creates isolated ephemeral directories (`tempfile.TemporaryDirectory`) dismantled immediately upon completion.
4. **Execution Guardrails & Error Capture**:
   - Strict 90-second timeout per individual run.
   - If a run fails or times out, the error is recorded in the result schema with full error message, and the harness cleanly advances to the next task.
5. **Zero Production Mutation**:
   - Benchmark tasks operate on isolated fixture files; zero core files in `evoagentx/` are modified.

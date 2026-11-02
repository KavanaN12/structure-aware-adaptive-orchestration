# Experimental Protocol: Structure-Aware Adaptive Multi-Agent Orchestration

## 1. Overview & Research Objectives

This document establishes the formal, reproducible experimental protocol for evaluating **Structure-Aware Adaptive Multi-Agent Orchestration** against conventional fixed-topology multi-agent and single-agent software engineering baselines.

> [!IMPORTANT]
> **Exploratory Pilot Scope Notice**: This protocol defines an **exploratory pilot evaluation** designed to test operational feasibility, measure initial effect sizes, and establish reproducible instrumentation on a standard local developer machine (16 GB RAM laptop with local Ollama `qwen2.5-coder:1.5b`). All pilot findings are **exploratory and descriptive**; they do not establish statistical significance or general superiority across broad software engineering distributions (such as SWE-bench or Defects4J).

The evaluation is organized across **four orthogonal research dimensions**:
1. **Routing Quality**: Accuracy and defensibility of deterministic structural tier selection evaluated against an independent architectural reference.
2. **Functional Correctness**: Maintenance of high task completion accuracy (`pass@1`) under behavioral test suites.
3. **Token Efficiency**: Quantitative reduction in forward prompt/completion tokens, isolating retry overhead.
4. **Execution Latency & System Footprint**: Wall-clock runtime and memory utilization (separating Python process RSS from Ollama server daemon RAM).

---

## 2. Terminology & Evaluation Separation

To avoid confounding task intention with routing behavior, the evaluation strictly separates three distinct concepts:

| Term | Definition | Example (`M1_filter_and_scale`) |
|:---|:---|:---|
| **Benchmark Task Design Label** | The nominal label assigned to the task during benchmark curation based on isolated algorithmic characteristics. | Labeled `MEDIUM` (25 LOC, 5 branches). |
| **Calculated Complexity Metric** | The exact quantitative scores output by `ComplexityEngine`: local score $S_{\text{local}}$, structural score $S_{\text{structural}}$, and composite $C$. | $S_{\text{local}} = 0.5300$, $S_{\text{structural}} = 0.0 \implies C = 0.1855$. |
| **Actually Selected Workflow** | The runtime workflow topology dispatched by `AdaptiveCodeOrchestrator` based on thresholds $\theta_{\text{low}} = 0.35, \theta_{\text{high}} = 0.65$. | Dispatched `LOW` workflow ($C < 0.35$). |

### Complexity Boundary Rules
In `ComplexityEngine`, tier classification follows strict boundary semantics:
- **`LOW`**: $C < 0.35$ (strictly less than $\theta_{\text{low}}$).
- **`MEDIUM`**: $0.35 \le C < 0.65$ (boundary $C = 0.35$ routes to **`MEDIUM`**, up to strictly less than $\theta_{\text{high}}$).
- **`HIGH`**: $C \ge 0.65$ (boundary $C = 0.65$ routes to **`HIGH`**).

> [!WARNING]
> **Pilot A Finding Regarding MEDIUM Validation**: In Pilot A, `M1_filter_and_scale` selected the `LOW` workflow because its repository blast radius and fan-in were zero ($C = 0.1855 < 0.35$). Therefore, **Pilot A validated that decoupled leaf functions are down-weighted to minimal workflows; it did NOT exercise or validate the `MEDIUM` (CodeModifier $\rightarrow$ CodeExplainer) workflow**. In Pilot B, a task exercising the MEDIUM workflow must either have moderate repository fan-in/fan-out ($0.35 \le C < 0.65$) or be evaluated under local AST fallback mode.

---

## 3. Handling of Isolated Functions: Local Fallback vs. Composite Scoring

A critical structural design characteristic discovered during pilot instrumentation is the dual-mode handling of functions:

### Mode 1: Local AST Fallback (`calculate_code`)
- **Condition**: Dispatched when no repository path or graph is available (`repo_path=None` or unbuildable).
- **Formula**: $C = S_{\text{local}}$.
- **Behavior**: An isolated branch-heavy function with $S_{\text{local}} = 0.5300$ evaluates to $C = 0.5300$, routing directly to `MEDIUM`.

### Mode 2: Repository Graph Target (`calculate_target`)
- **Condition**: Dispatched when a repository path is provided and target symbol is located in `RepoGraph`.
- **Formula**: $C = 0.35 \cdot S_{\text{local}} + 0.65 \cdot S_{\text{structural}}$.
- **Structural Sub-Score Verification**:
  In `RepoGraph`, the structural sub-score is computed across five weighted metrics:
  $$S_{\text{structural}} = 0.40 c_{\text{blast}} + 0.25 c_{\text{fan\_in}} + 0.20 c_{\text{fan\_out}} + 0.10 c_{\text{depth}} + 0.05 c_{\text{cycle}}$$
  A function in a repository has $S_{\text{structural}} = 0.0$ **only if all five metrics are verified to be zero** (zero callers, zero blast radius, zero external calls/imports, zero dependency depth, and zero cycles). If a leaf function calls other repository modules, its fan-out ($c_{\text{fan\_out}} > 0$) or depth ($c_{\text{depth}} > 0$) contributes a non-zero structural sub-score, allowing $C$ to exceed $0.35$ and route to `MEDIUM`.
  When a leaf function is completely isolated ($S_{\text{structural}} = 0.0$), $C = 0.35 \cdot S_{\text{local}}$. Since $S_{\text{local}} \le 1.0$, $C < 0.35$ (for $S_{\text{local}} < 1.0$) and $C = 0.35$ (for $S_{\text{local}} = 1.0$), routing strictly to `LOW` or boundary `MEDIUM`.
- **Research Implication**: This behavior embodies coupling-dominant routing (committee overhead is reserved for code with architectural blast radius). In Pilot B, both modes will be explicitly evaluated.

---

## 4. Independent Routing Evaluation Reference

To prevent circular evaluation (evaluating the orchestrator's routing quality against its own internal mathematical score $C$), an **Independent Architectural Ground-Truth Reference** is established.

Each benchmark task is assigned an independent reference tier based on external software engineering criteria:
1. **Reference LOW**:
   - Scope: Modification is strictly localized within a single leaf callable.
   - Blast Radius: Zero downstream caller files affected.
   - Interface: No public signature or contract modification required.
   - Architectural Need: Requires no explanation or caller verification; minimal direct edit suffices.
2. **Reference MEDIUM**:
   - Scope: Modification spans complex internal algorithmic branching or introduces a new localized interface.
   - Blast Radius: Contained within the target module ($\le 1$ dependent caller).
   - Architectural Need: Requires an architectural explanation for maintainability, but does not warrant global impact analysis.
3. **Reference HIGH**:
   - Scope: Modification affects core shared contracts, base classes, or central utilities.
   - Blast Radius: Multiple caller files ($\ge 4$) directly depend on the target callable.
   - Architectural Need: Requires formal impact analysis, pre/post AST signature verification, and architectural rationale to prevent breaking downstream consumers.

**Routing Quality Metric**: Routing accuracy, precision, and recall will be computed by comparing the orchestrator's actual selection against this independent ground-truth rubric.

---

## 5. Revised Research Questions & Hypotheses

### RQ1: Computational & Token Efficiency
*Does structure-aware adaptive workflow routing reduce total token expenditure, model calls, and latency compared to a fixed heavy multi-agent workflow, without compromising functional accuracy?*
- **Hypothesis $H_1$ (Efficiency Target Effect Size)**: On low-complexity tasks, adaptive routing is hypothesized to achieve target reductions of approximately 40% in forward token consumption and 35% in wall-clock execution time compared to a uniform 4-subtask multi-agent baseline, while maintaining parity in functional pass rate (`pass@1`). These percentages are target effect sizes to be tested empirically, not guaranteed outcomes.

### RQ2: Structural Safety & Multi-Axis Signature Preservation
*Does structure-aware multi-agent orchestration improve functional correctness and prevent multi-axis interface regressions on high-complexity, highly-coupled tasks compared to a fixed single-agent baseline?*
- **Hypothesis $H_2$ (Coupling Robustness)**: On high-complexity tasks characterized by significant fan-in ($\ge 4$) and blast radius ($\ge 6$), structure-aware orchestration (activating impact analysis and AST signature verification) achieves a higher functional pass rate and lower signature-regression rate than a single-agent baseline.

### RQ3: Structural Signal Ablation & Routing Separation
*What are the relative empirical contributions of local Tree-sitter AST metrics ($S_{\text{local}}$) versus global repository call-graph metrics ($S_{\text{structural}}$) in routing decisions and workflow efficacy?*
- **Hypothesis $H_3$ (Coupling vs. Algorithmic Sensitivity)**: Repository graph metrics prevent unnecessary committee dispatch on leaf modules, while local AST metrics capture internal cyclomatic branching.

### RQ4: Explanation Grounding & Objective Faithfulness
*Does conditioning code explanation agents on deterministic AST structural diffs increase factual alignment with actual code changes compared to unconditioned natural language explanations?*
- **Hypothesis $H_4$ (Explanation Faithfulness)**: Architectural explanations generated with explicit AST structural diff conditioning achieve higher precision and recall in reporting modified symbols than unconditioned baseline explanations.

---

## 6. Multi-Axis Signature Evaluation Rubric

Rather than a single linear hierarchy or combined check, interface compatibility is evaluated across **five separate orthogonal axes**:

- **Axis 1: Callable Existence**
  - Verifies whether the target symbol (function, method, class) exists in the modified module and preserves its callable entity type.
  - Failure: Symbol deleted, renamed, or converted into an incompatible type.
- **Axis 2: Parameter Compatibility & Retention**
  - Verifies whether all non-default required parameters from the original interface are preserved in the modified signature.
  - Failure: Required parameter dropped or converted into an uncallable form.
- **Axis 3: Positional Ordering**
  - Verifies that the order and positional indices of existing parameters are strictly unaltered.
  - Failure: Parameters reordered, breaking callers relying on positional argument syntax.
- **Axis 4: Default Value Invariance**
  - Verifies that existing default values are not removed or altered in a backwards-incompatible manner, and newly introduced parameters define default values.
  - Failure: Default values stripped or new required parameters added without defaults, breaking existing call sites.
- **Axis 5: Type-Annotation Compatibility**
  - Verifies that parameter type annotations and return type annotations remain backwards-compatible without invalid narrowing.
  - Failure: Parameter narrowed or return type changed to an incompatible type.

---

## 7. Metrics Availability: Historical Pilot A vs. Future Experiments

To maintain strict scientific auditability, metrics are explicitly categorized by availability:

| Metric | Symbol | Available in Pilot A Records? | Available in Future Experiments (Pilot B+)? | Measurement Method |
|:---|:---|:---:|:---:|:---|
| **Composite Complexity Score** | $C$ | **YES** | **YES** | `ComplexityEngine` unified convex score. |
| **Actually Selected Workflow** | `selected_workflow` | **YES** | **YES** | Discrete topology dispatched (`LOW`, `MEDIUM`, `HIGH`). |
| **Functional Pass Rate** | `pass@1` | **YES** | **YES** | 100% assertion pass in isolated namespace. |
| **AST Syntax Validity** | `syn@1` | **YES** | **YES** | Tree-sitter clean parse without `ERROR`/`MISSING` nodes. |
| **General Signature Preservation** | `sig_ok` | **YES** | **YES** | Boolean check of callable presence and required parameter retention. |
| **Multi-Axis Signature Ratings** | Axes 1–5 | NO (derived post-hoc) | **YES** | Independent five-axis rubric evaluation. |
| **Total Token Expenditure** | $T_{\text{total}}$ | **YES** | **YES** | Cumulative prompt + completion tokens from LiteLLM. |
| **Forward vs. Retry Token Split** | $T_{\text{forward}}, T_{\text{retry}}$ | NO (reported in aggregate) | **YES** | Explicit separation of first-attempt vs retry prompt tokens. |
| **Wall-Clock Latency** | $t_{\text{elapsed}}$ | **YES** | **YES** | Elapsed runtime via `time.perf_counter()`. |
| **Python Process RSS** | $M_{\text{process}}$ | **YES** | **YES** | Resident set size of Python process via `psutil`. |
| **Total System / Daemon RAM** | $M_{\text{total}}$ | NO (reported separately) | **YES** | Combined developer machine footprint (Ollama + Python). |
| **Independent Routing Accuracy** | `routing_acc` | NO (analyzed post-hoc) | **YES** | Comparison against independent architectural ground-truth reference. |

---

## 8. Experimental Baselines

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

All baselines use identical model parameters:
- Model: `ollama/qwen2.5-coder:1.5b` via local Ollama (`http://localhost:11434`).
- Temperature: `0.0`.
- Execution Limit: Strict 60-second timeout per trial.
- Retry Limit: Maximum 2 retries (`max_steps=3`) for any agent action.

---

## 9. Remaining Methodological Limitations

1. **Exploratory Pilot Scope**: All observations are limited to curated fixtures on local Ollama `qwen2.5-coder:1.5b`. General claims require macro SWE-bench evaluation.
2. **Deterministic Dynamic Verification**: The behavioral test suite covers specified unit cases but cannot formally prove absence of unspecified regression bugs.
3. **Small Model Formatting Sensitivity**: 1.5B parameter models exhibit sensitivity to answer tag wrapping, necessitating robust retry ceilings to prevent token inflation.

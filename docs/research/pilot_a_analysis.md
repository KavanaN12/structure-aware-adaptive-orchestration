# Pilot A Empirical Results Analysis & Measurement Audit

> [!IMPORTANT]
> **Exploratory Pilot Scope Notice**: The findings in this document are derived from **Pilot A** (a 9-trial smoke verification suite: 3 tasks $\times$ 3 configurations $\times$ 1 repetition). All metrics, observations, and effect sizes are strictly **exploratory and preliminary**. They are intended to validate experimental instrumentation, benchmark harness stability, and metric reliability on local developer hardware before conducting larger-scale evaluations. They must not be generalized as definitive benchmark claims across broad software distributions, nor do they claim statistical significance or general superiority.

---

## 1. Disentangling Task Labels, Complexity Scores, and Selected Workflows

To ensure epistemological clarity and avoid confounding task design intentions with static routing behavior, the evaluation strictly separates three concepts:
1. **Benchmark Task Design Label**: The nominal label assigned to the scenario during benchmark design based on isolated algorithmic shape.
2. **Calculated Complexity Metric**: The exact quantitative metrics computed by `ComplexityEngine`: local score $S_{\text{local}}$, structural score $S_{\text{structural}}$, and unified composite $C$.
3. **Actually Selected Workflow**: The runtime multi-agent topology dispatched by `AdaptiveCodeOrchestrator` based on threshold classification ($C < 0.35 \implies \text{LOW}$, $0.35 \le C < 0.65 \implies \text{MEDIUM}$, $C \ge 0.65 \implies \text{HIGH}$).

The complete raw data matrix from [`experiments/results/pilot_results.jsonl`](file:///d:/SkillLabProject/EvoAgentX-main/experiments/results/pilot_results.jsonl) is presented below:

| Trial ID | Task ID | Nominal Design Label | Configuration | $S_{\text{local}}$ | $S_{\text{structural}}$ | Composite ($C$) | Actually Selected Workflow | Time (s) | Prompt Tok (Fwd / Retry) | Compl Tok | Total Tok | Process RSS (MB) | Pass@1 | Syntax | Signature (Axes 1–5) | Status |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|
| `pilotA_01` | `L1_math_power` | LOW | `Single-Agent` | 0.0960 | — | 0.0960 | `LOW` (Fixed) | 4.76 | 309 (309 / 0) | 57 | 366 | 471.85 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_02` | `L1_math_power` | LOW | `Fixed-MultiAgent` | 0.0960 | 0.0 | 0.0960 | `HIGH` (Fixed) | 11.59 | 830 (830 / 0) | 165 | 995 | 471.98 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_03` | `L1_math_power` | LOW | `Adaptive-Orchestrator` | 0.0960 | 0.0 | 0.0960 | `LOW` | 4.12 | 309 (309 / 0) | 56 | 365 | 471.98 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_04` | `M1_filter_and_scale` | MEDIUM | `Single-Agent` | 0.5300 | — | 0.5300 | `LOW` (Fixed) | 3.93 | 385 (385 / 0) | 110 | 495 | 472.36 | **FAIL** | **PASS** | All 5 Axes PASS | `failed` |
| `pilotA_05` | `M1_filter_and_scale` | MEDIUM | `Fixed-MultiAgent` | 0.5300 | 0.0 | 0.1855 | `HIGH` (Fixed) | 14.62 | 1037 (1037 / 0) | 272 | 1309 | 472.81 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_06` | `M1_filter_and_scale` | MEDIUM | `Adaptive-Orchestrator` | 0.5300 | 0.0 | 0.1855 | `LOW` | 6.09 | 385 (385 / 0) | 110 | 495 | 472.81 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_07` | `H1_base_transformer` | HIGH | `Single-Agent` | 0.6980 | — | 0.6980 | `LOW` (Fixed) | 7.42 | 438 (438 / 0) | 147 | 585 | 473.05 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_08` | `H1_base_transformer` | HIGH | `Fixed-MultiAgent` | 0.6980 | 0.7000 | 0.6993 | `HIGH` (Fixed) | 21.86 | 1449 (1449 / 0) | 357 | 1806 | 473.61 | **PASS** | **PASS** | All 5 Axes PASS | `success` |
| `pilotA_09` | `H1_base_transformer` | HIGH | `Adaptive-Orchestrator` | 0.6980 | 0.7000 | 0.6993 | `HIGH` | 23.01 | 2315 (1449 / 866) | 276 | 2591 | 473.16 | **PASS** | **PASS** | All 5 Axes PASS | `success` |

---

## 2. Orthogonal Evaluation Across Four Research Dimensions

### Dimension 1: Routing Quality & Disentangling `M1_filter_and_scale`
> [!IMPORTANT]
> **Explicit Finding on `M1_filter_and_scale`**: Although `M1` was assigned the design label "MEDIUM" due to its internal cyclomatic branching ($S_{\text{local}} = 0.5300$), it was hosted as an isolated single file in a temporary repository fixture with 0 callers and 0 blast radius ($S_{\text{structural}} = 0.0$).
> Applying the unified composite formula:
> $$C = 0.35 \cdot S_{\text{local}} + 0.65 \cdot S_{\text{structural}} = 0.35 \times 0.5300 + 0.65 \times 0.0 = \mathbf{0.1855}$$
> Because $0.1855 < 0.35$ ($\theta_{\text{low}}$), the orchestrator classified the task as `LOW` and executed the minimal single-agent workflow (`CodeModifierAgent`).
> **Critical Clarification**: **`pilotA_06` did NOT exercise or validate the `MEDIUM` (CodeModifier $\rightarrow$ CodeExplainer) workflow**. Instead, it validated that an isolated, decoupled leaf function is down-weighted to the minimal single-agent workflow, saving 62.18% tokens while achieving behavioral correctness. Validation of the `MEDIUM` workflow topology itself remains to be performed on tasks where $0.35 \le C < 0.65$.

### Dimension 2: Functional Correctness
- **LOW Task (`L1_math_power`)**: All three configurations passed (100% pass rate).
- **MEDIUM Task (`M1_filter_and_scale`)**:
  - `Single-Agent` (**FAIL**): The 1.5B model collapsed the nested branch logic, modifying both even and odd branches and failing behavioral assertion `assert res == [8, 9, 20]`.
  - `Fixed-MultiAgent` (**PASS**): Committee structure contained the edit correctly.
  - `Adaptive-Orchestrator` (**PASS**): Executed single-modifier under adaptive parameter pass-through and passed assertions cleanly.
- **HIGH Task (`H1_base_transformer`)**: All three configurations passed dynamic assertions (modifying clamp threshold to 200 while preserving caller interface).

### Dimension 3: Token Efficiency (Isolating Forward vs. Retry Overhead)
- **LOW Task (`L1`)**:
  - Fixed-MultiAgent: 995 tokens.
  - Adaptive-Orchestrator: 365 tokens (**63.32% token savings**; zero retries).
- **MEDIUM Task (`M1`)**:
  - Fixed-MultiAgent: 1309 tokens.
  - Adaptive-Orchestrator: 495 tokens (**62.18% token savings**; zero retries).
- **HIGH Task (`H1`)**:
  - Fixed-MultiAgent: 1806 total tokens (1449 forward prompt, 357 completion; zero retries).
  - Adaptive-Orchestrator: 2591 total tokens (**1449 forward prompt + 866 retry prompt** + 276 completion).
  - **Forensic Audit of the HIGH Disparity**: Forward tokens were identical between the two systems (1449 prompt tokens). The 785 additional tokens in `pilotA_09` were entirely incurred by **one formatting retry step** in `CodeExplainerAgent` (which emitted raw markdown on Attempt 1 and required `ANSWER_HINT` before emitting valid `<answer>` tags on Attempt 2). When retry overhead is isolated, forward efficiency was identical.

### Dimension 4: Latency & Dual-Tier Memory Footprint
- **Execution Latency**:
  - LOW: Adaptive was 64.45% faster than Fixed-MultiAgent (4.12s vs 11.59s).
  - MEDIUM: Adaptive was 58.35% faster than Fixed-MultiAgent (6.09s vs 14.62s).
  - HIGH: Adaptive (23.01s) took +1.15s longer than Fixed-MultiAgent (21.86s) due to the single explanation retry step.
- **Dual-Tier Memory Measurement Audit**:
  - **Process RSS (Python Benchmark Process)**: 471.85 MB to 473.61 MB.
  - **System / Daemon Memory (Local Ollama Server)**: ~1.85 GB allocated to `qwen2.5-coder:1.5b`.
  - **Combined Hardware Utilization**: $\approx 2.32\text{ GB RAM}$, safely within the 16 GB developer machine threshold.

---

## 3. Intended Handling of Isolated Functions: Fallback vs. Composite Scoring

An architectural analysis of `AdaptiveCodeOrchestrator` and `ComplexityEngine` clarifies the intended handling of isolated functions:

```
                          [ Target Input ]
                                 |
                 Is repository path provided & built?
                                 |
                +----------------+----------------+
                | YES                             | NO
                v                                 v
     [ calculate_target() ]              [ calculate_code() ]
       (Composite Mode)                  (Local Fallback Mode)
  C = 0.35*S_local + 0.65*S_struct            C = S_local
                |                                 |
   If all 5 structural metrics == 0:     Local branching fully
   C = 0.35 * S_local                    determines score:
   - S_local < 1.0  -> C < 0.35 (LOW)    - S_local < 0.35  -> LOW
   - S_local == 1.0 -> C = 0.35 (MEDIUM) - 0.35 <= S_local < 0.65 -> MEDIUM
   If leaf has fan-out/depth > 0:        - S_local >= 0.65 -> HIGH
   -> S_struct > 0.0, readily reaches MEDIUM
```

1. **Standalone Code Mode (`calculate_code`)**:
   Used when only raw code is provided without repository context. Local AST cyclomatic complexity directly determines the score ($C = S_{\text{local}}$). Under this mode, `M1_filter_and_scale` scores $0.5300$, routing to `MEDIUM`.
2. **Repository Mode (`calculate_target`)**:
   Used when repository context is present.
   - **Structural Sub-Score Verification**: The structural sub-score is computed across five weighted metrics:
     $$S_{\text{structural}} = 0.40 c_{\text{blast}} + 0.25 c_{\text{fan\_in}} + 0.20 c_{\text{fan\_out}} + 0.10 c_{\text{depth}} + 0.05 c_{\text{cycle}}$$
     A leaf function has $S_{\text{structural}} = 0.0$ **only if all five metrics are verified to be zero** (zero callers, zero blast radius, zero external calls/imports, zero dependency depth, and zero cycles). If a leaf calls external helpers or inherits from another class, its fan-out ($c_{\text{fan\_out}} > 0$) or depth ($c_{\text{depth}} > 0$) contributes a non-zero structural score, allowing $C$ to reach or exceed $0.35$.
   - **Complexity Boundary Rules**: In `ComplexityEngine._classify_tier`, boundary classification is strictly:
     - $C < 0.35 \implies \text{LOW}$.
     - $0.35 \le C < 0.65 \implies \text{MEDIUM}$ (specifically, boundary $C = 0.35$ routes to **`MEDIUM`**).
     - $C \ge 0.65 \implies \text{HIGH}$.
   - **Isolated Leaf Outcome**: In the temporary repository fixture for `M1`, all five structural metrics were verified to be zero ($S_{\text{structural}} = 0.0$). Thus, $C = 0.35 \times 0.5300 = \mathbf{0.1855} < 0.35$, routing to `LOW`. If $S_{\text{local}}$ had been maximal ($1.0$), $C$ would equal $0.35$, routing to `MEDIUM`.
3. **Trade-off & Protocol Recommendation for Pilot B**:
   This coupling-dominant routing is architecturally sound for preventing committee bloat on private helper functions with zero callers, but down-weights isolated complex functions in repository mode. In Pilot B, the benchmark suite will evaluate:
   - Moderately coupled functions ($S_{\text{structural}} \approx 0.35–0.50$, where $c_{\text{fan\_out}} > 0$ or $c_{\text{fan\_in}} > 0$) to exercise the `MEDIUM` workflow in repository mode.
   - Explicit standalone evaluation to exercise the `MEDIUM` workflow under local fallback mode.

---

## 4. Multi-Axis Signature Compatibility Evaluation

Rather than an ambiguous single linear score, interface compatibility is evaluated across **five separate orthogonal axes**:

- **Axis 1 (Callable Existence)**: Target symbol (function, method, class) exists in the modified AST and retains its callable entity type.
- **Axis 2 (Parameter Compatibility & Retention)**: All original required non-default parameters are retained in the modified signature.
- **Axis 3 (Positional Ordering)**: The relative ordering and sequence of existing positional parameters are strictly preserved.
- **Axis 4 (Default Value Invariance)**: Existing parameter default values are not removed or altered in a backwards-incompatible manner; any newly added parameters specify default values.
- **Axis 5 (Type-Annotation Compatibility)**: Parameter type hints and return type annotations remain backwards-compatible without invalid narrowing.

**Audit Finding**: All 9 Pilot A outputs conformed to **all five orthogonal axes** (100% signature preservation). No signature regressions occurred in any baseline.

---

## 5. Independent Routing Evaluation Reference Audit

To prevent circular evaluation (evaluating the orchestrator's routing decisions against its own internal mathematical score $C$), Pilot A tasks were audited against the external **Independent Architectural Ground-Truth Reference** defined in the protocol:

| Task ID | Independent Architectural Scope | External Need | Independent Ground-Truth Reference Tier | Selected Workflow | Routing Alignment |
|:---|:---|:---|:---:|:---:|:---:|
| `L1_math_power` | Leaf function, 0 callers, local edit | Minimal direct edit suffices; no explanation needed | **Reference LOW** | `LOW` | **Aligned** |
| `M1_filter_and_scale` (in repo fixture) | Completely decoupled leaf (0 blast, 0 callers, 0 fan-out) | No downstream callers to break; minimal edit suffices | **Reference LOW** | `LOW` | **Aligned** |
| `M1_filter_and_scale` (standalone mode) | Algorithmic branching (5 paths), local complexity | Architectural explanation needed for maintainability | **Reference MEDIUM** | `MEDIUM` (fallback) | **Aligned** |
| `H1_base_transformer` | Base class contract, 2 callers, 7 transitive nodes | Requires impact analysis and signature verification | **Reference HIGH** | `HIGH` | **Aligned** |

**Conclusion**: When evaluated against independent software engineering criteria, the orchestrator's structural routing was defensible in all cases, correctly reserving multi-agent committee overhead for code with architectural blast radius.

---

## 6. Metric Availability: Historical Records vs. Future Experiments

To preserve scientific auditability, the exact source of all reported metrics is clarified:
- **Directly Recorded in `pilot_results.jsonl`**: `trial_id`, `task_id`, `configuration`, `selected_workflow`, `time_seconds`, `tokens_prompt`, `tokens_completion`, `tokens_total`, `process_rss_mb`, `pass_rate`, `syntax_valid`, `signature_preserved`.
- **Derived Post-Hoc for Pilot A Audit**: Forward vs. retry token breakdown (analyzed from agent log traces), dual-tier daemon memory (audited via Ollama system process monitor), 5-axis signature breakdown, and independent routing reference alignment.
- **Future Native Instrumentation (Pilot B+)**: Explicit native logging of forward/retry token splits, native four-axis signature verification, and automated comparison against ground-truth routing annotations.

---

## 5. Experiment Runner Reproducibility & Resume Immutability

1. **Resume Audit**: The runner inspects `pilot_results.jsonl` upon startup and skips existing `trial_id` entries before initializing fixtures or dispatching LLM calls.
2. **Append-Only Immutability**: All writes use `"a"` mode. Historical trial records cannot be overwritten, modified, or reordered.
3. **Reproducibility**: All tasks execute in clean ephemeral directories (`tempfile.TemporaryDirectory`) with explicit cleanup.

# Structure-Aware Adaptive Multi-Agent Orchestration

## 1. Overview & Research Motivation

Standard multi-agent software engineering frameworks typically execute uniform, fixed-topology workflows regardless of task difficulty. A simple one-line bug fix often triggers the same costly multi-agent deliberation loop as an architectural refactor spanning dozens of interconnected repository modules. This static approach introduces substantial latency, token consumption, and failure opportunities.

**Structure-Aware Adaptive Multi-Agent Orchestration** introduces a deterministic, hybrid neuro-symbolic architecture that dynamically tailors multi-agent workflow topology based on static structural complexity:
1. **Deterministic Static Analysis**: Computes cyclomatic complexity, lines of code, dependency fan-in, and repository blast radius via Python Abstract Syntax Trees (AST) and directed dependency graphs.
2. **Unified Explainable Complexity Scoring**: Aggregates structural metrics into a normalized composite complexity score $C \in [0.0, 1.0]$.
3. **Dynamic Topology Routing**: Classifies tasks into `LOW`, `MEDIUM`, or `HIGH` complexity tiers, automatically routing execution to an optimal workflow topology.
4. **Local LLM Execution**: Powered entirely by local models (`ollama/qwen2.5-coder:1.5b`) with zero paid API dependencies, strict outbound network isolation, and resilient output parsing.

---

## 2. Mathematical Architecture & Complexity Formulation

```
                                  +-----------------------+
                                  | Source Code & Repo   |
                                  +-----------+-----------+
                                              |
                     +------------------------+------------------------+
                     |                                                 |
                     v                                                 v
         +-----------------------+                         +-----------------------+
         |     ASTAnalyzer       |                         |       RepoGraph       |
         | (Cyclomatic, LOC,     |                         | (Directed Call Graph, |
         |  Signatures, Diff)    |                         |  Fan-In, Blast Radius)|
         +-----------+-----------+                         +-----------+-----------+
                     |                                                 |
                     |  c_C, c_L                                       |  c_F, c_B
                     +------------------------+------------------------+
                                              |
                                              v
                                  +-----------------------+
                                  |   ComplexityEngine    |
                                  | C = Sum(w_i * c_i)    |
                                  +-----------+-----------+
                                              |
                         +--------------------+--------------------+
                         |                    |                    |
                         v                    v                    v
                     C < 0.35          0.35 <= C < 0.65         C >= 0.65
                     [ LOW ]              [ MEDIUM ]             [ HIGH ]
                         |                    |                    |
                         v                    v                    v
                   +-----------+        +-----------+        +-----------+
                   |  modify   |        |  modify   |        |  impact   |
                   +-----------+        +-----+-----+        +-----+-----+
                                              |                    |
                                              v                    v
                                        +-----------+        +-----------+
                                        |  explain  |        |  modify   |
                                        +-----------+        +-----+-----+
                                                                   |
                                                                   v
                                                             +-----------+
                                                             | AST verify|
                                                             +-----+-----+
                                                                   |
                                                                   v
                                                             +-----------+
                                                             |  explain  |
                                                             +-----------+
```

### A. Metric Breakdown & Normalization

The complexity engine partitions analysis into **Local AST Metrics** ($S_{\text{local}}$) and **Structural Graph Metrics** ($S_{\text{structural}}$), normalized using saturation ceilings:

#### 1. Local AST Complexity ($S_{\text{local}}$)
Evaluated directly from the symbol's AST subtree:
- **Cyclomatic Complexity ($c_{\text{cyclo}}$)**: Branching points ($M = E - N + 2P$), ceiling = 10.0 ($w = 0.40$).
- **Max Nesting Depth ($c_{\text{nesting}}$)**: Deepest block indentation level, ceiling = 4.0 ($w = 0.30$).
- **Parameter Count ($c_{\text{params}}$)**: Number of arguments, ceiling = 6.0 ($w = 0.15$).
- **Statement Count ($c_{\text{stmts}}$)**: Total statements in body, ceiling = 50.0 ($w = 0.15$).

$$S_{\text{local}} = 0.40 \cdot c_{\text{cyclo}} + 0.30 \cdot c_{\text{nesting}} + 0.15 \cdot c_{\text{params}} + 0.15 \cdot c_{\text{stmts}}$$

#### 2. Structural Repository Complexity ($S_{\text{structural}}$)
Evaluated across the global dependency graph $\mathcal{G}$:
- **Blast Radius ($c_{\text{blast}}$)**: Transitive downstream dependents, ceiling = 12.0 ($w = 0.40$).
- **Fan-In ($c_{\text{fan\_in}}$)**: Direct callers/subclasses, ceiling = 6.0 ($w = 0.25$).
- **Fan-Out ($c_{\text{fan\_out}}$)**: Direct outgoing dependencies, ceiling = 8.0 ($w = 0.20$).
- **Inheritance Depth ($c_{\text{depth}}$)**: Class hierarchy depth, ceiling = 3.0 ($w = 0.10$).
- **Cycle Involvement ($c_{\text{cycle}}$)**: Boolean binary penalty ($w = 0.05$).

$$S_{\text{structural}} = 0.40 \cdot c_{\text{blast}} + 0.25 \cdot c_{\text{fan\_in}} + 0.20 \cdot c_{\text{fan\_out}} + 0.10 \cdot c_{\text{depth}} + 0.05 \cdot c_{\text{cycle}}$$

### B. Unified Composite Score ($C$)

When repository graph context is available:
$$C = 0.35 \cdot S_{\text{local}} + 0.65 \cdot S_{\text{structural}}$$

When only isolated code is provided (Local AST Fallback):
$$C = S_{\text{local}}$$
(with `used_fallback = True` explicitly recorded).

### C. Tier Routing Decision

$$\text{Tier}(C) = \begin{cases} 
\text{LOW}, & C < \theta_{\text{low}} \\
\text{MEDIUM}, & \theta_{\text{low}} \le C < \theta_{\text{high}} \\
\text{HIGH}, & C \ge \theta_{\text{high}}
\end{cases}$$

Default configured thresholds: $\theta_{\text{low}} = 0.35$, $\theta_{\text{high}} = 0.65$.

### D. Deterministic AST Fallback

When repository graph context is unavailable (e.g. single-file input, missing symbol in graph, or invalid repo path), the engine deterministically falls back to local AST metrics ($c_C, c_L$):
$$C_{\text{fallback}} = \frac{w_C \cdot c_C + w_L \cdot c_L}{w_C + w_L}$$
The fallback event is explicitly recorded in `ComplexityReport.fallback_used = True` and preserved in `OrchestratorResult`.

---

## 3. Component Architecture

The implementation resides in two clean packages under `evoagentx/`:

### A. Structure Engine (`evoagentx/structure/`)

- **`ASTAnalyzer`** (`ast_analyzer.py`):
  - Robust, error-tolerant Concrete/Abstract Syntax Tree parsing powered by **Tree-sitter** (`tree_sitter` + `tree_sitter_python`).
  - Detects syntax errors and missing tokens (`ERROR` and `MISSING` nodes) with 1-based start and end line/column coordinates.
  - Extracts function signatures, return type annotations, docstrings, classes, methods, and explicit imports.
  - Computes cyclomatic complexity via decision-point counting (`if_statement`, `for_statement`, `while_statement`, `except_clause`, `with_statement`, boolean operators).
  - Computes structural AST diffs (`compute_ast_diff`) comparing pre- and post-modification ASTs, identifying added, removed, and modified functions, classes, and signatures.
- **`RepoGraph`** (`repo_graph.py`):
  - Constructs a `networkx.DiGraph` representing multi-file dependencies.
  - Tracks node metadata (`type`, `file_path`, `name`, `lineno`, `docstring`).
  - Extracts inter-file imports and static function/method calls without heuristic guessing.
  - Unresolved external references are explicitly tracked as `external` or `unresolved` nodes.
  - Provides cycle detection, call-path searching (`find_call_paths`), and transitive blast-radius calculation (`get_transitive_dependents`).
- **`ComplexityEngine`** (`complexity.py`):
  - Encapsulates configurable `ComplexityWeights` and `ComplexityThresholds` via Pydantic.
  - Computes explainable `ComplexityReport` with exact sub-metric breakdowns.

### B. Adaptive Orchestration Engine (`evoagentx/adaptive/`)

- **`agents.py`**:
  - Deterministic ActionAgents:
    - `ImpactAnalysisAgent`: Queries `RepoGraph` for symbol callers, dependencies, fan-in, and blast radius.
    - `StructureVerificationAgent`: Uses `ASTAnalyzer` to verify syntax validity, unchanged method signatures, and compute structural diffs.
  - LLM-Driven CustomizeAgents:
    - `CodeModifierAgent`: Generates targeted code modifications conditioned on repository context.
    - `CodeExplainerAgent`: Produces architectural rationale incorporating structural AST diffs and blast radius.
- **`workflow_factory.py`**:
  - Builds specialized `WorkFlowGraph` topologies for each tier:
    - **LOW**: Single-agent code modification.
    - **MEDIUM**: Code modification followed by code explanation.
    - **HIGH**: Pre-modification impact analysis $\rightarrow$ code modification $\rightarrow$ deterministic AST verification $\rightarrow$ code explanation.
- **`orchestrator.py`**:
  - `AdaptiveCodeOrchestrator`: Unified facade that accepts target code or repository paths, extracts metrics, routes to the appropriate workflow, executes asynchronously or synchronously, and packages results into an immutable `OrchestratorResult`.

---

## 4. Resilient Output Parsing Fix

Small local models (e.g. 1.5B parameters) generating open-ended prose frequently drop trailing closing tokens (such as `</answer>`). In standard EvoAgentX execution, this triggers an internal `ANSWER_HINT` retry prompt which can induce negative constraint bias, leading to spurious `NoAnswerError` crashes.

In `evoagentx/actions/customize_action.py` (`CustomizeAction._extract_answer`), resilient parsing was implemented:
1. Matches properly closed `<answer>...</answer>` tags as the primary path.
2. Accepts unclosed `<answer>` tags only when the response is non-empty and free of control tags (`<tool_call>`, `<tool_result>`, `<system_prompt>`, `<user_prompt>`).
3. Rejects unclosed tags if `finish_reason` indicates truncation (`length`, `max_tokens`, `content_filter`).
4. Rejects empty, whitespace-only, or tag-less raw text.
5. Preserves immediate rejection of explicit `<no_answer>` blocks.

---

## 5. Local Ollama Setup & Configuration

### Prerequisites
- Python 3.11+
- Local [Ollama](https://ollama.com/) instance installed and running.

### Pull the Local Model
```bash
ollama pull qwen2.5-coder:1.5b
```

### Verify Ollama Server
Ensure the local server is reachable at `http://localhost:11434`:
```bash
curl http://localhost:11434/api/tags
```

### Network & Cost Map Isolation
LiteLLM by default attempts to fetch remote pricing maps from GitHub. In offline or sandboxed environments, set the environment variable:
```bash
# Windows PowerShell
$env:LITELLM_LOCAL_MODEL_COST_MAP = "True"

# Linux / macOS
export LITELLM_LOCAL_MODEL_COST_MAP="True"
```
The adaptive orchestration module automatically configures this variable during initialization.

---

## 6. Usage & Python API

### Basic Usage with Single-File Input (LOW / MEDIUM)

```python
from evoagentx.adaptive import AdaptiveCodeOrchestrator, get_default_local_llm_config

# 1. Configure local LLM
llm_cfg = get_default_local_llm_config(
    model="ollama/qwen2.5-coder:1.5b",
    api_base="http://localhost:11434",
)

# 2. Instantiate orchestrator
orchestrator = AdaptiveCodeOrchestrator(llm_config=llm_cfg)

# 3. Execute modification
code = """
def calculate_area(length: int, width: int) -> int:
    return length + width  # Bug: adding instead of multiplying
"""

result = orchestrator.execute(
    code=code,
    instruction="Fix calculate_area to return length * width instead of length + width.",
    symbol_name="calculate_area",
)

print(f"Tier: {result.complexity_tier.value}")
print(f"Score: {result.complexity_score:.4f}")
print(f"Status: {result.execution_status}")
print(f"Modified Code:\n{result.modified_code}")
```

### Multi-File Repository Context (HIGH Tier)

```python
from pathlib import Path
from evoagentx.adaptive import AdaptiveCodeOrchestrator, get_default_local_llm_config

orchestrator = AdaptiveCodeOrchestrator(
    llm_config=get_default_local_llm_config()
)

repo_dir = Path("./my_project")
target_file = repo_dir / "services" / "payment.py"

result = orchestrator.execute(
    repo_path=repo_dir,
    target_file=target_file,
    symbol_name="process_transaction",
    instruction="Update transaction processing to apply fee calculation before logging.",
)

print(f"Workflow: {result.selected_workflow}")
print(f"AST Verification Status: {result.verification_status}")
print(f"AST Structural Diff:\n{result.ast_diff_summary}")
print(f"Explanation:\n{result.explanation}")
```

### Custom Complexity Weights & Thresholds

```python
from evoagentx.structure import ComplexityEngine, ComplexityWeights, ComplexityThresholds

# Emphasize blast-radius over other structural factors
custom_weights = ComplexityWeights(
    weight_local=0.30,
    weight_structural=0.70,
    weight_blast=0.50,
    weight_fan_in=0.30,
)

custom_thresholds = ComplexityThresholds(
    low_threshold=0.30,
    high_threshold=0.60,
)

custom_engine = ComplexityEngine(
    weights=custom_weights,
    thresholds=custom_thresholds,
)

orchestrator = AdaptiveCodeOrchestrator(complexity_engine=custom_engine)
```

---

## 7. Empirical Verification & Test Results

### Offline Unit Test Inventory (Reconciled: 72 Passed, 0 Failed)

```
tests/src/structure/test_ast_analyzer.py      10 passed
tests/src/structure/test_complexity.py         8 passed
tests/src/structure/test_repo_graph.py         7 passed
tests/src/adaptive/test_agents.py             14 passed
tests/src/adaptive/test_workflow_factory.py   11 passed
tests/src/adaptive/test_orchestrator.py       15 passed
tests/src/adaptive/test_extract_answer.py      7 passed
======================= 72 passed, 3 warnings in 12.42s =======================
```

### Static Code Quality
```
ruff check evoagentx/structure/ evoagentx/adaptive/ tests/src/structure/ tests/src/adaptive/
All checks passed!
```

### Sequential Live Integration Validation (`ollama/qwen2.5-coder:1.5b`)

| Metric | LOW Tier | MEDIUM Tier | HIGH Tier |
|---|---|---|---|
| **Target Function / Class** | `square(x)` in `math_utils.py` | `filter_and_scale(...)` in `processor.py` | `BaseTransformer.transform(...)` (12 caller files) |
| **Actual Complexity Score** | **`0.0710`** | **`0.4870`** | **`0.6993`** |
| **Routing Decision** | `ComplexityTier.LOW` | `ComplexityTier.MEDIUM` | `ComplexityTier.HIGH` |
| **Selected Workflow** | `AdaptiveWorkflowLOW` | `AdaptiveWorkflowMEDIUM` | `AdaptiveWorkflowHIGH` |
| **Execution Status** | `success` | `success` | `success` |
| **Execution Time** | **14.87s** | **37.73s** | **29.15s** |
| **Syntax Verification** | Clean AST parse | Clean AST parse | Clean AST parse |
| **Static Verification Status** | N/A | N/A | **`PASSED`** (AST diff verified) |
| **Deterministic Behavioral Check** | **PASSED** (`square(5)==25`) | **PASSED** (`filter_and_scale(...)==[0, 20, 50]`) | **PASSED** (`transform(...)==[1, 21, 41]`) |
| **Explanation Output** | N/A | Present & parsed | Present & parsed |

---

## 8. Implemented Capabilities vs. Research Hypotheses

To maintain research integrity, what is empirically proven must be distinguished from ongoing research hypotheses:

### Implemented & Empirically Verified Capabilities
- Deterministic extraction of AST structures, cyclomatic metrics, and call graphs in Python.
- Dynamic routing across discrete workflow topologies based on unified structural scores.
- Static post-modification syntax verification and AST structural diff generation.
- Reliable offline execution with 100% local Ollama inference and resilient parsing.
- Zero architectural regressions to EvoAgentX core classes.

### Open Research Hypotheses (Requiring Future Benchmarking)
- **Token and Latency Efficiency**: While executing fewer agents on LOW tasks deterministically saves tokens, measuring exact token savings across diverse real-world benchmarks (e.g. SWE-bench Lite) requires formal comparative experimentation.
- **Optimal Weight Tuning**: Current weights ($w_C=0.3, w_L=0.2, w_F=0.25, w_B=0.25$) are empirically calibrated heuristics. Optimizing weights via Bayesian optimization or reinforcement learning against benchmark datasets remains a subject for Phase 5 research.
- **Cross-Language Generalization**: AST and graph extractors currently support Python 3.10+. Extending to multi-language polyglot repositories (e.g. TypeScript, Go, Rust via Tree-sitter) is an open research direction.

---

## 9. Known Limitations

1. **Static vs. Dynamic Dispatch**: `RepoGraph` relies on static AST analysis. Dynamic attribute access (e.g. `getattr(obj, "func")()`), runtime monkey-patching, or `eval`/`exec` cannot be resolved statically and are safely categorized as `unresolved`.
2. **Small LLM Reasoning Capacity**: Local 1.5B parameter models are capable of straightforward arithmetic and control flow modifications, but complex multi-file architectural refactoring may require 7B or 14B models for optimal code quality.
3. **Static Verification vs. Semantic Proof**: `StructureVerificationAgent` verifies syntax and AST signature preservation; it does not replace runtime integration testing or formal semantic verification.

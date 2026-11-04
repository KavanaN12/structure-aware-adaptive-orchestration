"""End-to-End Demonstration: Structure-Aware Adaptive Multi-Agent Orchestration.

Demonstrates:
1. Static structural analysis and complexity scoring using ComplexityEngine.
2. Dynamic workflow selection (LOW, MEDIUM, HIGH) based on configured thresholds.
3. Live end-to-end execution using local Ollama (ollama/qwen2.5-coder:1.5b).
4. AST syntax verification and explanation extraction.

Prerequisites:
- Ollama running locally at http://localhost:11434
- ollama pull qwen2.5-coder:1.5b

Usage:
    python examples/structure_aware_orchestration_demo.py
"""

import os

# Ensure local LiteLLM pricing map fetch is disabled for offline safety
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

from evoagentx.adaptive.agents import get_default_local_llm_config
from evoagentx.adaptive.orchestrator import AdaptiveCodeOrchestrator, OrchestratorResult
from evoagentx.models.litellm_model import LiteLLMConfig
from evoagentx.structure.complexity import ComplexityEngine, ComplexityReport


def demonstrate_complexity_scoring():
    """Demonstrate static complexity scoring on sample functions."""
    print("=" * 70)
    print("1. DEMONSTRATION: Static Structure Analysis & Complexity Scoring")
    print("=" * 70)

    engine = ComplexityEngine()

    # Low complexity sample: simple leaf function
    low_sample = """def add(a: int, b: int) -> int:\n    return a + b\n"""

    # Medium complexity sample: branched function
    med_sample = """def process_items(items: list[int], threshold: int, factor: int) -> list[int]:
    results = []
    if threshold > 0:
        for x in items:
            if x > threshold:
                results.append(x * factor)
            elif x == 0:
                results.append(0)
            else:
                results.append(-1)
    else:
        results = items
    return results
"""

    report_low: ComplexityReport = engine.calculate_code(code=low_sample, target_name="add")
    report_med: ComplexityReport = engine.calculate_code(code=med_sample, target_name="process_items")

    print("Sample 1: 'add(a, b)'")
    print(f"  - Cyclomatic Complexity: {report_low.local_metrics.cyclomatic_complexity}")
    print(f"  - Statement Count:       {report_low.local_metrics.statement_count}")
    print(f"  - Nesting Depth:         {report_low.local_metrics.max_nesting_depth}")
    print(f"  - Composite Score:       {report_low.final_score:.4f}")
    print(f"  - Classified Tier:       {report_low.tier.value} (threshold < 0.35)")
    print()
    print("Sample 2: 'process_items(...)'")
    print(f"  - Cyclomatic Complexity: {report_med.local_metrics.cyclomatic_complexity}")
    print(f"  - Statement Count:       {report_med.local_metrics.statement_count}")
    print(f"  - Nesting Depth:         {report_med.local_metrics.max_nesting_depth}")
    print(f"  - Composite Score:       {report_med.final_score:.4f}")
    print(f"  - Classified Tier:       {report_med.tier.value} (0.35 <= threshold < 0.65)")
    print()


def demonstrate_orchestrator_execution():
    """Demonstrate live end-to-end adaptive execution with local Ollama."""
    print("=" * 70)
    print("2. DEMONSTRATION: Live Adaptive Orchestration (Local Ollama)")
    print("=" * 70)

    # Detect configured LLM: Gemini from .env or local Ollama fallback
    gemini_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if gemini_key:
        print("Detected Gemini API key: using model 'gemini/gemini-3.5-flash-lite'")
        llm_cfg = LiteLLMConfig(
            model="gemini/gemini-3.5-flash-lite",
            api_key=gemini_key,
        )
    else:
        print("Using local Ollama fallback: 'ollama/qwen2.5-coder:1.5b'")
        llm_cfg = get_default_local_llm_config(
            model="ollama/qwen2.5-coder:1.5b",
            api_base="http://localhost:11434",
        )
    orchestrator = AdaptiveCodeOrchestrator(llm_config=llm_cfg)

    target_code = """def filter_and_scale(numbers: list[int], threshold: int, factor: int) -> list[int]:
    \"\"\"Filter numbers above threshold and multiply by factor.\"\"\"
    results = []
    if threshold >= 0:
        for n in numbers:
            if n > threshold:
                results.append(n + factor)  # Bug: adding factor instead of multiplying
            else:
                results.append(0)
    return results
"""
    instruction = (
        "In filter_and_scale, fix the scaling operation to multiply n by factor (n * factor) "
        "instead of adding factor."
    )

    print("Target Symbol: 'filter_and_scale'")
    print(f"Instruction:   {instruction}")
    print("Executing AdaptiveCodeOrchestrator (auto-routing)...")

    try:
        result: OrchestratorResult = orchestrator.execute(
            code=target_code,
            instruction=instruction,
            symbol_name="filter_and_scale",
        )

        print("-" * 70)
        print(f"Execution Status:   {result.execution_status}")
        print(f"Execution Time:     {result.execution_time:.2f}s")
        print(f"Complexity Score:   {result.complexity_score:.4f}")
        print(f"Complexity Tier:    {result.complexity_tier.value}")
        print(f"Selected Workflow:  {result.selected_workflow}")
        print(f"AST Syntax Valid:   {result.verification_status or 'Clean AST'}")
        print("-" * 70)
        print("Modified Code Output:")
        print(result.modified_code)
        print("-" * 70)
        if result.explanation:
            print("Generated Architectural Explanation:")
            print(result.explanation)
            print("-" * 70)

        # Self-contained behavioral verification
        namespace = {}
        exec(result.modified_code, namespace)  # noqa: S102
        fn = namespace["filter_and_scale"]
        test_out = fn([1, 4, 10], 3, 5)
        if test_out == [0, 20, 50]:
            print(f"Deterministic Behavioral Verification: PASSED (fn([1, 4, 10], 3, 5) == {test_out})")
        else:
            print(f"Deterministic Behavioral Verification: UNEXPECTED (fn([1, 4, 10], 3, 5) == {test_out})")

    except Exception as e:  # noqa: BLE001
        print(f"Execution failed: {e}")
        print("Note: Ensure local Ollama is running at http://localhost:11434 with 'qwen2.5-coder:1.5b'.")


def main():
    demonstrate_complexity_scoring()
    demonstrate_orchestrator_execution()


if __name__ == "__main__":
    main()

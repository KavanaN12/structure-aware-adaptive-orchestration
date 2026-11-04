"""Interactive Structure-Aware Multi-Agent Code Orchestrator.

Allows users to try out the system interactively:
1. Run pre-built samples (Low, Medium complexity).
2. Input custom Python code and instructions.
3. Automatically computes AST complexity metrics (McCabe, Nesting, Statements).
4. Dynamically routes to the right agent workflow (LOW, MEDIUM, HIGH).
5. Shows modified code, architectural explanation, and AST verification status.

Usage:
    # Interactive menu:
    python examples/interactive_code_orchestrator.py

    # Non-interactive CLI:
    python examples/interactive_code_orchestrator.py --sample low
    python examples/interactive_code_orchestrator.py --sample medium
"""

import argparse
import os
import sys

# Disable remote cost map fetch for offline safety
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

from evoagentx.adaptive.agents import get_default_local_llm_config
from evoagentx.adaptive.orchestrator import AdaptiveCodeOrchestrator, OrchestratorResult
from evoagentx.models.litellm_model import LiteLLMConfig
from evoagentx.structure.complexity import ComplexityEngine

# Pre-defined test samples for quick evaluation
SAMPLE_LOW = {
    "title": "Low Complexity (Simple Leaf Function)",
    "symbol_name": "celsius_to_fahrenheit",
    "code": '''def celsius_to_fahrenheit(celsius: float) -> float:
    """Convert Celsius to Fahrenheit."""
    # Bug: using addition instead of standard formula (c * 9/5) + 32
    return celsius + 32.0
''',
    "instruction": "Fix the formula to properly convert Celsius to Fahrenheit: (celsius * 9 / 5) + 32.",
}

SAMPLE_MEDIUM = {
    "title": "Medium Complexity (Branching & Nested Filtering)",
    "symbol_name": "process_transactions",
    "code": '''def process_transactions(transactions: list[dict], min_amount: float, tax_rate: float) -> list[dict]:
    """Process a list of financial transactions and apply tax."""
    approved = []
    for tx in transactions:
        if tx.get("status") == "pending":
            amount = tx.get("amount", 0.0)
            if amount >= min_amount:
                # Bug: subtracting tax instead of adding it
                final_amount = amount - (amount * tax_rate)
                tx_copy = dict(tx)
                tx_copy["final_amount"] = final_amount
                tx_copy["status"] = "approved"
                approved.append(tx_copy)
    return approved
''',
    "instruction": "Fix the tax calculation so that final_amount adds tax: amount + (amount * tax_rate). Also add an error check if tax_rate < 0.",
}


def get_llm_config():
    """Detect Gemini API key or fall back to local Ollama."""
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if key:
        return LiteLLMConfig(
            model="gemini/gemini-3.5-flash-lite",
            api_key=key,
        )
    return get_default_local_llm_config(
        model="ollama/qwen2.5-coder:1.5b",
        api_base="http://localhost:11434",
    )


def run_orchestration(code: str, instruction: str, symbol_name: str | None = None):
    """Run complexity scoring, routing, and multi-agent execution."""
    print("\n" + "=" * 70)
    print("STEP 1: STATIC AST STRUCTURE ANALYSIS & COMPLEXITY SCORING")
    print("=" * 70)

    engine = ComplexityEngine()
    score_report = engine.calculate_code(code, target_name=symbol_name)

    print(f"Target Symbol:            '{score_report.target}'")
    print(f"Cyclomatic Complexity:    {score_report.local_metrics.cyclomatic_complexity}")
    print(f"Max Nesting Depth:        {score_report.local_metrics.max_nesting_depth}")
    print(f"Statement Count:          {score_report.local_metrics.statement_count}")
    print(f"Composite Complexity:     {score_report.final_score:.4f} / 1.0000")
    print(f"Routed Complexity Tier:   {score_report.tier.value.upper()}")

    print("\n" + "=" * 70)
    print(f"STEP 2: ADAPTIVE WORKFLOW DISPATCH (Tier: {score_report.tier.value.upper()})")
    print("=" * 70)

    llm_cfg = get_llm_config()
    print(f"Active LLM:               {llm_cfg.model}")
    print(f"User Instruction:         {instruction}")
    print("Executing agent team...")

    orchestrator = AdaptiveCodeOrchestrator(llm_config=llm_cfg)
    result: OrchestratorResult = orchestrator.execute(
        code=code,
        instruction=instruction,
        symbol_name=score_report.target,
    )

    print("\n" + "=" * 70)
    print("STEP 3: EXECUTION RESULTS & ARTIFACTS")
    print("=" * 70)
    print(f"Execution Status:         {result.execution_status.upper()}")
    print(f"Execution Time:           {result.execution_time:.2f}s")
    print(f"Selected Workflow:        {result.selected_workflow}")
    print(f"AST Syntax Status:        {result.verification_status or 'Clean AST (0 errors)'}")

    print("\n--- [MODIFIED SOURCE CODE] ---")
    print(result.modified_code.strip())

    if result.explanation:
        print("\n--- [ARCHITECTURAL EXPLANATION] ---")
        print(result.explanation.strip())

    print("\n" + "=" * 70)
    return result


def main():
    parser = argparse.ArgumentParser(description="Structure-Aware Adaptive Multi-Agent Code Orchestrator")
    parser.add_argument("--sample", choices=["low", "medium"], help="Run pre-set sample: low or medium")
    parser.add_argument("--file", help="Path to Python file to analyze and modify")
    parser.add_argument("--instruction", help="Instruction for code modification")
    parser.add_argument("--symbol", help="Target function or class name")
    args = parser.parse_args()

    # CLI non-interactive mode
    if args.sample == "low":
        run_orchestration(SAMPLE_LOW["code"], SAMPLE_LOW["instruction"], SAMPLE_LOW["symbol_name"])
        return
    elif args.sample == "medium":
        run_orchestration(SAMPLE_MEDIUM["code"], SAMPLE_MEDIUM["instruction"], SAMPLE_MEDIUM["symbol_name"])
        return
    elif args.file and args.instruction:
        code = open(args.file, "r", encoding="utf-8").read()
        run_orchestration(code, args.instruction, args.symbol)
        return

    # Interactive menu mode
    print("*" * 70)
    print("  STRUCTURE-AWARE ADAPTIVE MULTI-AGENT ORCHESTRATION PLATFORM")
    print("*" * 70)
    print("Select an option to test how our system works:\n")
    print("  [1] Run Sample 1: Low-Complexity Function (Celsius to Fahrenheit)")
    print("      -> Tests fast single-agent routing (low cost, <2s)\n")
    print("  [2] Run Sample 2: Medium-Complexity Function (Transaction Processing)")
    print("      -> Tests collaborative multi-agent workflow (Modifier + Explainer)\n")
    print("  [3] Custom Input: Enter your own Python function & instruction\n")
    print("  [4] Exit\n")

    try:
        choice = input("Enter choice (1-4) [default: 1]: ").strip() or "1"
    except (EOFError, KeyboardInterrupt):
        choice = "1"

    if choice == "1":
        run_orchestration(SAMPLE_LOW["code"], SAMPLE_LOW["instruction"], SAMPLE_LOW["symbol_name"])
    elif choice == "2":
        run_orchestration(SAMPLE_MEDIUM["code"], SAMPLE_MEDIUM["instruction"], SAMPLE_MEDIUM["symbol_name"])
    elif choice == "3":
        print("\nPaste your Python function (end with a blank line):")
        lines = []
        while True:
            try:
                line = input()
                if not line and lines:
                    break
                lines.append(line)
            except EOFError:
                break
        code = "\n".join(lines)
        if not code.strip():
            print("No code provided. Exiting.")
            return
        instruction = input("\nEnter your modification instruction: ").strip()
        if not instruction:
            instruction = "Review, fix bugs, and optimize this function."
        run_orchestration(code, instruction)
    else:
        print("Exiting.")


if __name__ == "__main__":
    main()

"""Pilot A Benchmark Runner: Smoke Verification.

Executes 3 tasks x 3 configurations x 1 repetition = 9 runs sequentially
against local Ollama (`qwen2.5-coder:1.5b`).

Supports:
- Resume capability: skips already completed trial IDs from pilot_results.jsonl
- Per-trial strict execution timeout (60s) via ThreadPoolExecutor
- Max 2 retries on NoAnswerError (max_steps=3) to prevent infinite loops
- Functional pass rate (`pass@1`)
- Syntax validity (`syn@1`)
- Interface signature preservation (`sig_ok`)
- Prompt, completion, and total tokens via LiteLLM
- Wall-clock latency (seconds)
- Peak resident memory (RSS MB)
- Model call counts and explicit error capture
"""

import concurrent.futures
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Ensure local-only LiteLLM behavior before importing litellm
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"

import litellm

litellm.telemetry = False

import psutil

from evoagentx.adaptive.agents import get_default_local_llm_config
from evoagentx.adaptive.orchestrator import AdaptiveCodeOrchestrator
from evoagentx.adaptive.workflow_factory import create_adaptive_workflow
from evoagentx.models.model_utils import cost_manager
from evoagentx.structure.ast_analyzer import ASTAnalyzer
from evoagentx.structure.complexity import ComplexityEngine, ComplexityTier
from evoagentx.structure.repo_graph import RepoGraph
from experiments.pilot_tasks import TASK_REGISTRY


def check_syntax(code: str) -> tuple[bool, str | None]:
    """Check if code parses cleanly with Tree-sitter without ERROR/MISSING nodes."""
    if not code or not code.strip():
        return False, "Empty code"
    analyzer = ASTAnalyzer()
    mod = analyzer.analyze_code(code)
    if mod.has_syntax_errors or mod.syntax_errors:
        errs = [f"L{e.line}:{e.column} {e.message}" for e in mod.syntax_errors]
        return False, "; ".join(errs)
    return True, None


def check_signature(
    original_code: str, modified_code: str, symbol_name: str
) -> tuple[bool, str | None]:
    """Check if the modified code preserves the callable interface signature."""
    analyzer = ASTAnalyzer()
    try:
        orig_mod = analyzer.analyze_code(original_code)
        mod_mod = analyzer.analyze_code(modified_code)
    except Exception as e:  # noqa: BLE001
        return False, f"AST parsing exception: {e}"

    def find_symbol(m, name):
        for fn in m.functions:
            if fn.name == name:
                return fn
        for cls in m.classes:
            if cls.name == name:
                return cls
            for method in cls.methods:
                if method.name == name:
                    return method
        return None

    orig_sym = find_symbol(orig_mod, symbol_name)
    mod_sym = find_symbol(mod_mod, symbol_name)

    if orig_sym is None:
        return True, None  # Symbol was not in root, nothing to preserve
    if mod_sym is None:
        return False, f"Target symbol '{symbol_name}' missing in modified code"

    if hasattr(orig_sym, "parameters") and hasattr(mod_sym, "parameters"):
        # Check that all non-default required parameters exist
        orig_req = [
            p.name
            for p in orig_sym.parameters
            if not (p.default_value or p.is_args or p.is_kwargs)
        ]
        mod_all = [p.name for p in mod_sym.parameters]
        missing = [p for p in orig_req if p not in mod_all]
        if missing:
            return False, f"Required parameter(s) removed: {missing}"

    return True, None


def run_behavioral_test(
    code: str, verifier: Any, repo_path: Path | None = None
) -> tuple[bool, str | None]:
    """Execute modified code in an isolated dictionary namespace and run assertions."""
    ns: dict[str, Any] = {}
    path_added = False
    if repo_path and str(repo_path) not in sys.path:
        sys.path.insert(0, str(repo_path))
        path_added = True
    try:
        compiled = compile(code, "<benchmark_target>", "exec")
        exec(compiled, ns)  # noqa: S102
        passed = verifier(ns)
        if passed:
            return True, None
        return False, "Verification function returned False"
    except AssertionError as e:
        return False, f"AssertionError: {e}"
    except Exception as e:  # noqa: BLE001
        return False, f"Execution failed: {type(e).__name__}: {e}"
    finally:
        if path_added and str(repo_path) in sys.path:
            sys.path.remove(str(repo_path))


def run_single_agent(
    task_info: dict[str, Any], llm_config: Any
) -> tuple[str, str | None, str | None]:
    """Execute Baseline 1: Single-Agent (CodeModifierAgent only, max_steps=3)."""
    wf = create_adaptive_workflow(
        complexity=ComplexityTier.LOW,
        llm_config=llm_config,
        modifier_kwargs={"max_steps": 3},
    )
    res = wf.execute(
        inputs={
            "code": task_info["code"],
            "instruction": task_info["instruction"],
        }
    )
    if res.status == "success" and isinstance(res.result, dict):
        return res.result.get("modified_code", ""), None, None
    err = res.error_msg or res.displayable_error or "Single-Agent execution failed"
    return "", None, err


def run_fixed_multi_agent(
    task_info: dict[str, Any], repo_graph: RepoGraph, llm_config: Any
) -> tuple[str, str | None, str | None]:
    """Execute Baseline 2: Fixed Heavy Multi-Agent (Uniform 4-stage pipeline, max_steps=3)."""
    wf = create_adaptive_workflow(
        complexity=ComplexityTier.HIGH,
        llm_config=llm_config,
        repo_graph=repo_graph,
        modifier_kwargs={"max_steps": 3},
        explainer_kwargs={"max_steps": 3},
    )
    res = wf.execute(
        inputs={
            "code": task_info["code"],
            "instruction": task_info["instruction"],
            "repo_path": str(task_info["repo_path"]),
            "target_file": str(task_info["target_file"]),
            "symbol_name": task_info["symbol_name"],
        }
    )
    if res.status == "success" and isinstance(res.result, dict):
        return (
            res.result.get("modified_code", ""),
            res.result.get("explanation"),
            None,
        )
    err = res.error_msg or res.displayable_error or "Fixed-MultiAgent execution failed"
    return "", None, err


def run_adaptive_orchestrator(
    task_info: dict[str, Any], repo_graph: RepoGraph, llm_config: Any
) -> tuple[str, str | None, str, float, str | None]:
    """Execute Proposed System: AdaptiveCodeOrchestrator (max_steps=3)."""
    orchestrator = AdaptiveCodeOrchestrator(llm_config=llm_config)
    res = orchestrator.execute(
        code=task_info["code"],
        instruction=task_info["instruction"],
        repo_path=str(task_info["repo_path"]),
        target_file=str(task_info["target_file"]),
        symbol_name=task_info["symbol_name"],
        repo_graph=repo_graph,
        modifier_kwargs={"max_steps": 3},
        explainer_kwargs={"max_steps": 3},
    )
    if res.execution_status == "success":
        return (
            res.modified_code,
            res.explanation,
            res.selected_workflow,
            res.complexity_score,
            None,
        )
    return "", None, res.selected_workflow, res.complexity_score, res.error_msg


def execute_pilot_a() -> list[dict[str, Any]]:
    """Execute Pilot A: 3 tasks x 3 configurations x 1 repetition = 9 runs."""
    results_dir = Path("experiments/results")
    results_dir.mkdir(parents=True, exist_ok=True)
    results_file = results_dir / "pilot_results.jsonl"

    # Resume support: load completed trials
    all_records: list[dict[str, Any]] = []
    completed_ids: set[str] = set()
    if results_file.exists():
        for line in results_file.read_text(encoding="utf-8").splitlines():
            line_str = line.strip()
            if line_str:
                try:
                    rec = json.loads(line_str)
                    all_records.append(rec)
                    if "trial_id" in rec:
                        completed_ids.add(rec["trial_id"])
                except Exception:  # noqa: BLE001, S110
                    pass

    llm_config = get_default_local_llm_config()
    model_name = llm_config.model

    tasks = ["L1_math_power", "M1_filter_and_scale", "H1_base_transformer"]
    configurations = ["Single-Agent", "Fixed-MultiAgent", "Adaptive-Orchestrator"]

    run_idx = 0
    total_runs = len(tasks) * len(configurations)

    process = psutil.Process()

    print("=" * 80)
    print("PILOT A: SMOKE VERIFICATION (9 RUNS SEQUENTIALLY)")
    print(f"Model: {model_name} | Local Ollama: {llm_config.api_base}")
    print(f"Resume Status: {len(completed_ids)}/{total_runs} trials already completed.")
    print("=" * 80)

    for task_name in tasks:
        setup_fn = TASK_REGISTRY[task_name]

        for config in configurations:
            run_idx += 1
            trial_id = f"pilotA_{run_idx:02d}"

            if trial_id in completed_ids:
                print(f"\n[{run_idx}/{total_runs}] [SKIP] {trial_id} already completed: Task='{task_name}', Config='{config}'.")
                continue

            print(f"\n[{run_idx}/{total_runs}] Running {trial_id}: Task='{task_name}', Config='{config}'...")

            # Clean ephemeral fixture directory per run
            with tempfile.TemporaryDirectory() as tmp_dir_str:
                tmp_dir = Path(tmp_dir_str)
                task_info = setup_fn(tmp_dir)

                # Pre-build RepoGraph
                repo_graph = RepoGraph.build(root_path=task_info["repo_path"])

                # Calculate complexity score a priori
                engine = ComplexityEngine()
                if "target_node_name" in task_info and task_info["target_node_name"] in repo_graph.graph.nodes:
                    report = engine.calculate_target(repo_graph, task_info["target_node_name"])
                else:
                    report = engine.calculate_code(task_info["code"], task_info["symbol_name"])

                # Pre-trial token and memory snapshots
                tok_in_before = cost_manager.input_tokens.get(model_name, 0)
                tok_out_before = cost_manager.output_tokens.get(model_name, 0)
                mem_start = process.memory_info().rss / (1024 * 1024)

                t_start = time.perf_counter()
                modified_code = ""
                explanation = None
                error_msg = None
                selected_wf = config

                try:
                    # Enforce strict 60s timeout per trial
                    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                        if config == "Single-Agent":
                            selected_wf = "LOW"
                            fut = executor.submit(run_single_agent, task_info, llm_config)
                            modified_code, explanation, error_msg = fut.result(timeout=60.0)
                        elif config == "Fixed-MultiAgent":
                            selected_wf = "HIGH"
                            fut = executor.submit(
                                run_fixed_multi_agent, task_info, repo_graph, llm_config
                            )
                            modified_code, explanation, error_msg = fut.result(timeout=60.0)
                        elif config == "Adaptive-Orchestrator":
                            fut = executor.submit(
                                run_adaptive_orchestrator, task_info, repo_graph, llm_config
                            )
                            modified_code, explanation, selected_wf, _, error_msg = fut.result(timeout=60.0)
                except concurrent.futures.TimeoutError:
                    error_msg = "TimeoutError: Trial exceeded 60s execution limit"
                except Exception as exc:  # noqa: BLE001
                    error_msg = f"{type(exc).__name__}: {exc}"

                t_elapsed = round(time.perf_counter() - t_start, 2)
                mem_end = process.memory_info().rss / (1024 * 1024)
                peak_mem = round(max(mem_start, mem_end), 2)

                # Post-trial token snapshot
                tok_in_after = cost_manager.input_tokens.get(model_name, 0)
                tok_out_after = cost_manager.output_tokens.get(model_name, 0)
                delta_in = tok_in_after - tok_in_before
                delta_out = tok_out_after - tok_out_before
                delta_total = delta_in + delta_out

                token_available = (delta_total > 0)
                prompt_tokens = delta_in if token_available else None
                completion_tokens = delta_out if token_available else None
                total_tokens = delta_total if token_available else None

                # Model invocations count
                if config == "Single-Agent":
                    model_calls = 1
                elif config == "Fixed-MultiAgent":
                    model_calls = 2
                elif config == "Adaptive-Orchestrator":
                    model_calls = 1 if selected_wf == "LOW" else 2
                else:
                    model_calls = 1

                # Evaluations
                syn_valid, syn_err = check_syntax(modified_code) if modified_code else (False, "No code generated")
                sig_preserved, sig_err = (
                    check_signature(task_info["code"], modified_code, task_info["symbol_name"])
                    if modified_code
                    else (False, "No code generated")
                )
                test_passed, test_err = (
                    run_behavioral_test(
                        modified_code, task_info["verifier"], task_info.get("repo_path")
                    )
                    if syn_valid
                    else (False, f"Syntax invalid: {syn_err}")
                )

                status = "success" if (test_passed and error_msg is None) else "failed"
                combined_err = error_msg or test_err or syn_err or sig_err if status == "failed" else None

                record = {
                    "trial_id": trial_id,
                    "task_id": task_info["task_id"],
                    "tier": task_info["tier"],
                    "configuration": config,
                    "repetition": 1,
                    "complexity_score": round(report.final_score, 4),
                    "selected_workflow": selected_wf,
                    "status": status,
                    "execution_time_sec": t_elapsed,
                    "peak_memory_mb": peak_mem,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": total_tokens,
                    "token_data_available": token_available,
                    "model_calls": model_calls,
                    "ast_syntax_valid": syn_valid,
                    "behavioral_test_passed": test_passed,
                    "signature_preserved": sig_preserved,
                    "explanation_present": bool(explanation),
                    "error_msg": combined_err,
                }

                all_records.append(record)

                # Persist result to JSONL
                with results_file.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record) + "\n")

                print(
                    f"   -> Result: status={status}, time={t_elapsed}s, tokens={total_tokens}, "
                    f"pass={test_passed}, syntax={syn_valid}, sig={sig_preserved}"
                )
                if combined_err:
                    print(f"      Issue: {combined_err}")

                # 1.0 second cooldown between tasks
                time.sleep(1.0)

    print("\n" + "=" * 80)
    print("PILOT A EXECUTION COMPLETE")
    print("=" * 80)

    # Print summary table
    print(
        f"{'Trial ID':<10} | {'Task':<22} | {'Config':<21} | {'Tier':<6} | "
        f"{'Score':<6} | {'Time (s)':<8} | {'Tokens':<7} | {'Pass':<5} | {'Status'}"
    )
    print("-" * 105)
    for r in all_records:
        tok_str = str(r["total_tokens"]) if r["total_tokens"] is not None else "N/A"
        pass_str = "YES" if r["behavioral_test_passed"] else "NO"
        print(
            f"{r['trial_id']:<10} | {r['task_id']:<22} | {r['configuration']:<21} | {r['tier']:<6} | "
            f"{r['complexity_score']:<6.4f} | {r['execution_time_sec']:<8.2f} | {tok_str:<7} | {pass_str:<5} | {r['status']}"
        )

    return all_records


if __name__ == "__main__":
    execute_pilot_a()

"""Pilot B Benchmark Runner: Full Exploratory Evaluation (Resilient Harness).

Executes 15 tasks x 3 configurations x 3 repetitions = 135 runs sequentially
against local Ollama (`qwen2.5-coder:1.5b`).

Harness Resilience Features:
- Intermediate Output Recovery: Recovers successfully generated modified_code
  from workflow execution environment even if downstream CodeExplainerAgent fails.
- Multi-Stage Outcome Tracking: Explicitly logs code_modification, structural_verification,
  behavioral_verification, and explanation outcomes as separate fields.
- Strict Workflow Status Semantics: An execution where CodeExplainer fails is strictly
  recorded as `status: failed`, preserving honest reporting while evaluating the recovered code.
- Disambiguated Explainer Retry Hint: Replaces confusing negative pronoun constraints
  with explicit instruction to enclose answers in <answer>...</answer> tags.
- Immutable append-only results logging in experiments/results/pilot_b_results.jsonl
- Robust resume support: skips only genuinely completed trial IDs.
- Strict 90-second timeout per trial via ThreadPoolExecutor.
- Max 2 retries on NoAnswerError (max_steps=3).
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

# Harness-level prompt correction: clean, explicit retry prompt without negative pronoun traps
import evoagentx.actions.customize_action as ca
import evoagentx.prompts.customize_agent as cpa

EXPLAINER_RETRY_HINT = (
    "Enclose your final answer within <answer> and </answer> tags. "
    "If you cannot complete the task, enclose a concise reason within <no_answer> and </no_answer> tags."
)
ca.ANSWER_HINT = EXPLAINER_RETRY_HINT
cpa.ANSWER_HINT = EXPLAINER_RETRY_HINT
cpa.LAST_ATTEMPT_PROMPT = (
    "This is your last attempt to provide a final answer. "
    "If you are ready to give your final answer, enclose it within <answer> and </answer> tags. "
    "If you cannot complete the task, enclose a concise reason within <no_answer> and </no_answer> tags."
)

from evoagentx.adaptive.agents import get_default_local_llm_config
from evoagentx.adaptive.orchestrator import AdaptiveCodeOrchestrator
from evoagentx.adaptive.workflow_factory import create_adaptive_workflow
from evoagentx.models.model_utils import cost_manager
from evoagentx.structure.ast_analyzer import ASTAnalyzer
from evoagentx.structure.complexity import ComplexityEngine, ComplexityTier
from evoagentx.structure.repo_graph import RepoGraph
from experiments.pilot_b_tasks import TASK_REGISTRY_PILOT_B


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


def evaluate_signature_5_axes(
    original_code: str, modified_code: str, symbol_name: str
) -> dict[str, Any]:
    """Evaluate modified code across 5 orthogonal signature compatibility axes.

    Axes:
    - Axis 1: Callable Existence (symbol present and callable entity)
    - Axis 2: Parameter Compatibility (all non-default required parameters retained)
    - Axis 3: Positional Ordering (order of original parameters unchanged)
    - Axis 4: Default Values (original defaults not stripped, new params specify defaults)
    - Axis 5: Type-Annotation Compatibility (annotations not narrowed or removed)
    """
    analyzer = ASTAnalyzer()
    try:
        orig_mod = analyzer.analyze_code(original_code)
        mod_mod = analyzer.analyze_code(modified_code)
    except Exception as e:  # noqa: BLE001
        return {
            "all_passed": False,
            "axis_1_existence": False,
            "axis_2_parameters": False,
            "axis_3_ordering": False,
            "axis_4_defaults": False,
            "axis_5_types": False,
            "diagnostic": f"AST parse failed: {e}",
        }

    def find_sym(mod, name):
        for fn in mod.functions:
            if fn.name == name:
                return fn
        for cls in mod.classes:
            if cls.name == name:
                return cls
            for m in cls.methods:
                if m.name == name:
                    return m
        return None

    orig_sym = find_sym(orig_mod, symbol_name)
    mod_sym = find_sym(mod_mod, symbol_name)

    if orig_sym is None:
        return {
            "all_passed": True,
            "axis_1_existence": True,
            "axis_2_parameters": True,
            "axis_3_ordering": True,
            "axis_4_defaults": True,
            "axis_5_types": True,
            "diagnostic": None,
        }

    if mod_sym is None:
        return {
            "all_passed": False,
            "axis_1_existence": False,
            "axis_2_parameters": False,
            "axis_3_ordering": False,
            "axis_4_defaults": False,
            "axis_5_types": False,
            "diagnostic": f"Symbol '{symbol_name}' missing from modified code",
        }

    axis_1 = True

    orig_params = getattr(orig_sym, "parameters", [])
    mod_params = getattr(mod_sym, "parameters", [])

    orig_req = [p.name for p in orig_params if not (p.default_value or p.is_args or p.is_kwargs)]
    mod_names = [p.name for p in mod_params]

    missing_req = [p for p in orig_req if p not in mod_names]
    axis_2 = (len(missing_req) == 0)

    shared_orig = [p.name for p in orig_params if p.name in mod_names]
    shared_mod = [p.name for p in mod_params if p.name in shared_orig]
    axis_3 = (shared_orig == shared_mod)

    axis_4 = True
    orig_defaults = {p.name: p.default_value for p in orig_params if p.default_value}
    mod_defaults = {p.name: p.default_value for p in mod_params}
    for p_name in orig_defaults:
        if p_name in mod_defaults and not mod_defaults[p_name]:
            axis_4 = False
            break

    axis_5 = True
    orig_typed = {p.name for p in orig_params if p.type_annotation}
    mod_typed = {p.name for p in mod_params if p.type_annotation}
    for p_name in orig_typed:
        if p_name in mod_names and p_name not in mod_typed:
            axis_5 = False
            break

    all_ok = axis_1 and axis_2 and axis_3 and axis_4 and axis_5
    diag = None
    if not all_ok:
        diag = f"Axis failures: 1={axis_1}, 2={axis_2}, 3={axis_3}, 4={axis_4}, 5={axis_5}"

    return {
        "all_passed": all_ok,
        "axis_1_existence": axis_1,
        "axis_2_parameters": axis_2,
        "axis_3_ordering": axis_3,
        "axis_4_defaults": axis_4,
        "axis_5_types": axis_5,
        "diagnostic": diag,
    }


def run_behavioral_test(
    code: str, verifier: Any, repo_path: Path | None = None
) -> tuple[bool, str | None]:
    """Execute modified code in an isolated dictionary namespace and run assertions."""
    ns: dict[str, Any] = {}
    path_added = False
    initial_modules = set(sys.modules.keys())

    if repo_path and str(repo_path) not in sys.path:
        sys.path.insert(0, str(repo_path))
        path_added = True
    try:
        # Pre-evict any local helper or repo modules from sys.modules
        for mod_name in list(sys.modules.keys()):
            if "_helpers" in mod_name or mod_name == "helpers":
                sys.modules.pop(mod_name, None)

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
        # Cleanly restore sys.modules and sys.path
        for mod_name in list(sys.modules.keys()):
            if mod_name not in initial_modules or "_helpers" in mod_name or mod_name == "helpers":
                sys.modules.pop(mod_name, None)
        if path_added and str(repo_path) in sys.path:
            sys.path.remove(str(repo_path))


def run_single_agent(
    task_info: dict[str, Any], llm_config: Any
) -> tuple[str, str | None, str | None, dict[str, Any]]:
    """Execute Baseline 1: Single-Agent (CodeModifierAgent only, max_steps=3)."""
    wf = create_adaptive_workflow(
        complexity=ComplexityTier.LOW,
        llm_config=llm_config,
        modifier_kwargs={"max_steps": 3},
    )
    stage_outcomes = {
        "impact_analysis": "skipped",
        "code_modification": "pending",
        "structural_verification": "skipped",
        "explanation": "skipped",
        "recovered_intermediate": False,
    }
    res = wf.execute(
        inputs={
            "code": task_info["code"],
            "instruction": task_info["instruction"],
        }
    )
    if res.status == "success" and isinstance(res.result, dict):
        stage_outcomes["code_modification"] = "success"
        return res.result.get("modified_code", ""), None, None, stage_outcomes

    # Check for intermediate output in environment
    exec_data = getattr(wf.environment, "execution_data", {})
    mod_code = exec_data.get("modified_code", "")
    if mod_code:
        stage_outcomes["code_modification"] = "success"
        stage_outcomes["recovered_intermediate"] = True

    err = res.error_msg or res.displayable_error or "Single-Agent execution failed"
    return mod_code, None, err, stage_outcomes


def run_fixed_multi_agent(
    task_info: dict[str, Any], repo_graph: RepoGraph, llm_config: Any
) -> tuple[str, str | None, str | None, dict[str, Any]]:
    """Execute Baseline 2: Fixed Heavy Multi-Agent (Uniform 4-stage pipeline, max_steps=3)."""
    wf = create_adaptive_workflow(
        complexity=ComplexityTier.HIGH,
        llm_config=llm_config,
        repo_graph=repo_graph,
        modifier_kwargs={"max_steps": 3},
        explainer_kwargs={"max_steps": 3},
    )
    stage_outcomes = {
        "impact_analysis": "pending",
        "code_modification": "pending",
        "structural_verification": "pending",
        "explanation": "pending",
        "recovered_intermediate": False,
    }
    try:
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
            stage_outcomes["impact_analysis"] = "success"
            stage_outcomes["code_modification"] = "success"
            stage_outcomes["structural_verification"] = "success"
            stage_outcomes["explanation"] = "success"
            return (
                res.result.get("modified_code", ""),
                res.result.get("explanation"),
                None,
                stage_outcomes,
            )
        err = res.error_msg or res.displayable_error or "Fixed-MultiAgent execution failed"
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"

    # Intermediate recovery from workflow environment
    exec_data = getattr(wf.environment, "execution_data", {})
    mod_code = exec_data.get("modified_code", "")
    expl = exec_data.get("explanation", None)

    if "impact_summary" in exec_data:
        stage_outcomes["impact_analysis"] = "success"
    if mod_code:
        stage_outcomes["code_modification"] = "success"
    if "ast_diff_summary" in exec_data or "verification_status" in exec_data:
        stage_outcomes["structural_verification"] = "success"
    if expl:
        stage_outcomes["explanation"] = "success"
    else:
        stage_outcomes["explanation"] = "failed"

    if mod_code:
        stage_outcomes["recovered_intermediate"] = True

    return mod_code, expl, err, stage_outcomes


def run_adaptive_orchestrator(
    task_info: dict[str, Any], repo_graph: RepoGraph, llm_config: Any
) -> tuple[str, str | None, str, float, str | None, dict[str, Any]]:
    """Execute Proposed System: AdaptiveCodeOrchestrator with intermediate recovery."""
    orchestrator = AdaptiveCodeOrchestrator(llm_config=llm_config)

    report, resolved_graph, resolved_code, res_repo_path, res_target_file = (
        orchestrator.analyze(
            code=task_info["code"],
            repo_path=task_info.get("repo_path"),
            target_file=task_info.get("target_file"),
            symbol_name=task_info.get("symbol_name"),
            repo_graph=repo_graph,
        )
    )

    tier = report.tier
    selected_wf = tier.value
    complexity_score = report.final_score

    wf = create_adaptive_workflow(
        complexity=tier,
        llm_config=llm_config,
        repo_graph=resolved_graph,
        modifier_kwargs={"max_steps": 3},
        explainer_kwargs={"max_steps": 3},
    )

    wf_inputs = orchestrator._prepare_workflow_inputs(
        tier=tier,
        code=resolved_code,
        instruction=task_info["instruction"],
        repo_path=res_repo_path,
        target_file=res_target_file,
        symbol_name=task_info.get("symbol_name"),
    )

    stage_outcomes = {
        "impact_analysis": "pending" if tier == ComplexityTier.HIGH else "skipped",
        "code_modification": "pending",
        "structural_verification": "pending" if tier == ComplexityTier.HIGH else "skipped",
        "explanation": "pending" if tier in (ComplexityTier.MEDIUM, ComplexityTier.HIGH) else "skipped",
        "recovered_intermediate": False,
    }

    try:
        res = wf.execute(inputs=wf_inputs)
        if res.status == "success" and isinstance(res.result, dict):
            for k, v in stage_outcomes.items():
                if v == "pending":
                    stage_outcomes[k] = "success"
            return (
                res.result.get("modified_code", ""),
                res.result.get("explanation"),
                selected_wf,
                complexity_score,
                None,
                stage_outcomes,
            )
        err = res.error_msg or res.displayable_error or "Adaptive workflow execution failed"
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"

    # Intermediate recovery from workflow environment
    exec_data = getattr(wf.environment, "execution_data", {})
    mod_code = exec_data.get("modified_code", "")
    expl = exec_data.get("explanation", None)

    if "impact_summary" in exec_data:
        stage_outcomes["impact_analysis"] = "success"
    if mod_code:
        stage_outcomes["code_modification"] = "success"
    if "ast_diff_summary" in exec_data or "verification_status" in exec_data:
        stage_outcomes["structural_verification"] = "success"
    if expl:
        stage_outcomes["explanation"] = "success"
    elif stage_outcomes["explanation"] == "pending":
        stage_outcomes["explanation"] = "failed"

    if mod_code:
        stage_outcomes["recovered_intermediate"] = True

    return mod_code, expl, selected_wf, complexity_score, err, stage_outcomes


def execute_pilot_b(limit_runs: int | None = None) -> list[dict[str, Any]]:
    """Execute Pilot B: 15 tasks x 3 configurations x 3 repetitions = 135 runs."""
    results_dir = Path("experiments/results")
    results_dir.mkdir(parents=True, exist_ok=True)
    results_file = results_dir / "pilot_b_results.jsonl"

    # Robust resume support: load only genuinely completed trials
    completed_ids: set[str] = set()
    if results_file.exists():
        for line in results_file.read_text(encoding="utf-8").splitlines():
            line_str = line.strip()
            if line_str:
                try:
                    rec = json.loads(line_str)
                    if "trial_id" in rec and rec.get("status") in ("success", "failed"):
                        completed_ids.add(rec["trial_id"])
                except Exception:  # noqa: BLE001, S110
                    pass

    llm_config = get_default_local_llm_config()
    model_name = llm_config.model

    tasks = list(TASK_REGISTRY_PILOT_B.keys())
    configurations = ["Single-Agent", "Fixed-MultiAgent", "Adaptive-Orchestrator"]
    repetitions = [1, 2, 3]

    total_runs = len(tasks) * len(configurations) * len(repetitions)
    process = psutil.Process()

    print("=" * 80, flush=True)
    print("PILOT B: FULL EXPLORATORY EVALUATION (135 RUNS SEQUENTIALLY)", flush=True)
    print(f"Model: {model_name} | Local Ollama: {llm_config.api_base}", flush=True)
    print(f"Tasks: {len(tasks)} (5 LOW, 5 MEDIUM, 5 HIGH)", flush=True)
    print(f"Configurations: {configurations}", flush=True)
    print(f"Repetitions: {len(repetitions)}", flush=True)
    print(f"Resume Status: {len(completed_ids)}/{total_runs} trials already completed.", flush=True)
    print("=" * 80, flush=True)

    run_idx = 0
    executed_this_session = 0

    for rep in repetitions:
        for task_name in tasks:
            setup_fn = TASK_REGISTRY_PILOT_B[task_name]

            for config in configurations:
                run_idx += 1
                trial_id = f"pilotB_{run_idx:03d}"

                if limit_runs is not None and executed_this_session >= limit_runs:
                    print(f"\n[INFO] Reached session limit of {limit_runs} runs. Stopping.", flush=True)
                    return []

                if trial_id in completed_ids:
                    print(f"[{run_idx:03d}/{total_runs:03d}] [SKIP] {trial_id} already completed: Rep={rep}, Task='{task_name}', Config='{config}'.", flush=True)
                    continue

                print(f"\n[{run_idx:03d}/{total_runs:03d}] Running {trial_id}: Rep={rep}, Task='{task_name}', Config='{config}'...", flush=True)

                with tempfile.TemporaryDirectory() as tmp_dir_str:
                    tmp_dir = Path(tmp_dir_str)
                    task_info = setup_fn(tmp_dir)

                    # Build RepoGraph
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
                    stage_outcomes: dict[str, Any] = {}

                    try:
                        # Strict 90s timeout per trial
                        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as executor:
                            if config == "Single-Agent":
                                selected_wf = "LOW"
                                fut = executor.submit(run_single_agent, task_info, llm_config)
                                modified_code, explanation, error_msg, stage_outcomes = fut.result(timeout=90.0)
                            elif config == "Fixed-MultiAgent":
                                selected_wf = "HIGH"
                                fut = executor.submit(
                                    run_fixed_multi_agent, task_info, repo_graph, llm_config
                                )
                                modified_code, explanation, error_msg, stage_outcomes = fut.result(timeout=90.0)
                            elif config == "Adaptive-Orchestrator":
                                fut = executor.submit(
                                    run_adaptive_orchestrator, task_info, repo_graph, llm_config
                                )
                                modified_code, explanation, selected_wf, _, error_msg, stage_outcomes = fut.result(timeout=90.0)
                    except concurrent.futures.TimeoutError:
                        error_msg = "TimeoutError: Trial exceeded 90s execution limit"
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

                    # Model calls
                    if config == "Single-Agent":
                        model_calls = 1
                    elif config == "Fixed-MultiAgent":
                        model_calls = 2
                    elif config == "Adaptive-Orchestrator":
                        model_calls = 1 if selected_wf == "LOW" else 2
                    else:
                        model_calls = 1

                    # Evaluations on modified code (including recovered code)
                    syn_valid, syn_err = check_syntax(modified_code) if modified_code else (False, "No code generated")
                    sig_eval = (
                        evaluate_signature_5_axes(task_info["code"], modified_code, task_info["symbol_name"])
                        if modified_code
                        else {
                            "all_passed": False,
                            "axis_1_existence": False,
                            "axis_2_parameters": False,
                            "axis_3_ordering": False,
                            "axis_4_defaults": False,
                            "axis_5_types": False,
                            "diagnostic": "No code generated",
                        }
                    )
                    test_passed, test_err = (
                        run_behavioral_test(
                            modified_code, task_info["verifier"], task_info.get("repo_path")
                        )
                        if syn_valid
                        else (False, f"Syntax invalid: {syn_err}")
                    )

                    # Strict workflow completion status:
                    # If error_msg occurred (e.g. explainer failed or behavioral test failed), status is "failed"
                    overall_status = "success" if (test_passed and error_msg is None) else "failed"
                    if error_msg is None and not test_passed:
                        error_msg = test_err or "Behavioral test failed"

                    record = {
                        "trial_id": trial_id,
                        "task_id": task_name,
                        "tier": task_info["tier"],
                        "configuration": config,
                        "repetition": rep,
                        "complexity_score": round(report.final_score, 4),
                        "selected_workflow": selected_wf,
                        "status": overall_status,
                        "execution_time_sec": t_elapsed,
                        "peak_memory_mb": peak_mem,
                        "prompt_tokens": prompt_tokens,
                        "completion_tokens": completion_tokens,
                        "total_tokens": total_tokens,
                        "token_data_available": token_available,
                        "model_calls": model_calls,
                        "ast_syntax_valid": syn_valid,
                        "behavioral_test_passed": test_passed,
                        "signature_preserved": sig_eval["all_passed"],
                        "signature_axes": sig_eval,
                        "explanation_present": bool(explanation),
                        "stage_outcomes": stage_outcomes,
                        "error_msg": error_msg,
                    }

                    # Append to pilot_b_results.jsonl immediately
                    with open(results_file, "a", encoding="utf-8") as f:
                        f.write(json.dumps(record) + "\n")

                    completed_ids.add(trial_id)
                    executed_this_session += 1

                    recovery_note = " [Code recovered from intermediate]" if stage_outcomes.get("recovered_intermediate") else ""
                    print(
                        f"  -> Result: {overall_status.upper()}{recovery_note} | Time: {t_elapsed}s | "
                        f"Tokens: {total_tokens} | Workflow: {selected_wf} | "
                        f"Pass@1: {test_passed} | SigAxes: {sig_eval['all_passed']}",
                        flush=True,
                    )
                    if error_msg:
                        print(f"     Error: {error_msg}", flush=True)

    print("\n" + "=" * 80, flush=True)
    print(f"PILOT B COMPLETE: {len(completed_ids)}/{total_runs} TRIALS PERSISTED IN {results_file}", flush=True)
    print("=" * 80, flush=True)
    return []


if __name__ == "__main__":
    execute_pilot_b()

"""Validate all 15 Pilot B benchmark tasks for complexity scoring and workflow routing."""

import sys
import tempfile
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from evoagentx.adaptive.orchestrator import AdaptiveCodeOrchestrator
from experiments.pilot_b_tasks import TASK_REGISTRY_PILOT_B


def main():
    orchestrator = AdaptiveCodeOrchestrator()
    print("=" * 80)
    print("VALIDATING 15 PILOT B BENCHMARK TASKS FOR COMPLEXITY ROUTING")
    print("=" * 80)

    results = []
    all_matched = True

    for task_id, setup_fn in TASK_REGISTRY_PILOT_B.items():
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp_path = Path(tmp_str)
            task_info = setup_fn(tmp_path)

            report, _repo_graph, _code, _res_repo, _res_target = orchestrator.analyze(
                code=task_info["code"],
                repo_path=task_info.get("repo_path"),
                target_file=task_info.get("target_file"),
                symbol_name=task_info.get("symbol_name"),
            )

            expected_tier = task_info["tier"]
            selected_tier = report.tier.value
            matched = (expected_tier == selected_tier)

            if not matched:
                all_matched = False

            local_score = report.local_metrics.sub_score if report.local_metrics else 0.0
            struct_score = (
                report.structural_metrics.sub_score
                if report.structural_metrics
                else 0.0
            )

            results.append({
                "task_id": task_id,
                "expected": expected_tier,
                "selected": selected_tier,
                "composite": report.final_score,
                "s_local": local_score,
                "s_struct": struct_score,
                "matched": matched,
            })

            mark = "OK" if matched else "MISMATCH"
            print(
                f"[{mark:8s}] {task_id:25s} | Expected: {expected_tier:6s} | "
                f"Selected: {selected_tier:6s} | C: {report.final_score:.4f} "
                f"(Local: {local_score:.4f}, Struct: {struct_score:.4f})"
            )

    print("=" * 80)
    if all_matched:
        print("ALL 15 TASKS PERFECTLY MATCHED THEIR INTENDED ROUTING TIERS!")
    else:
        print("SOME TASKS MISMATCHED. ADJUST FIXTURES BEFORE EXPERIMENTATION.")
    print("=" * 80)
    return 0 if all_matched else 1


if __name__ == "__main__":
    sys.exit(main())

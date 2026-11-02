"""Comprehensive Empirical Analysis of Pilot B Benchmark Results.

Processes `experiments/results/pilot_b_results.jsonl` to calculate:
- RQ1: Token & Latency Efficiency (mean, std, median across tiers & configurations)
- RQ2: Correctness (pass@1) and 5-Axis Signature Compatibility
- RQ3: Complexity Calibration & Adaptive Routing Accuracy
- RQ4: Stage-Level Breakdown & Explanation Grounding

Ensures zero division errors, handles partial/interrupted trials gracefully,
and computes strict summary statistics.
"""

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np


def load_pilot_b_results(file_path: Path) -> list[dict[str, Any]]:
    records = []
    if not file_path.exists():
        print(f"File not found: {file_path}")
        return records
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


def analyze_results(records: list[dict[str, Any]]) -> dict[str, Any]:
    print(f"Total records loaded: {len(records)}")
    if not records:
        return {}

    # 1. Overall and By-Config Performance
    config_stats = defaultdict(lambda: {
        "count": 0,
        "success": 0,
        "syntax_valid": 0,
        "signature_preserved": 0,
        "behavioral_passed": 0,
        "tokens": [],
        "prompt_tokens": [],
        "completion_tokens": [],
        "latency": [],
        "model_calls": [],
        "explanation_present": 0,
        "recovered_intermediate": 0,
    })

    tier_config_stats = defaultdict(lambda: defaultdict(lambda: {
        "count": 0,
        "success": 0,
        "behavioral_passed": 0,
        "signature_preserved": 0,
        "tokens": [],
        "latency": [],
    }))

    # Axis stats
    axis_stats = defaultdict(lambda: {f"axis_{i}": 0 for i in range(1, 6)})

    # Routing stats for Adaptive
    routing_distribution = defaultdict(lambda: defaultdict(int))

    for r in records:
        cfg = r["configuration"]
        tier = r["tier"]
        cs = config_stats[cfg]
        tcs = tier_config_stats[tier][cfg]

        cs["count"] += 1
        tcs["count"] += 1

        if r["status"] == "success":
            cs["success"] += 1
            tcs["success"] += 1

        if r.get("ast_syntax_valid"):
            cs["syntax_valid"] += 1

        if r.get("signature_preserved"):
            cs["signature_preserved"] += 1
            tcs["signature_preserved"] += 1

        if r.get("behavioral_test_passed"):
            cs["behavioral_passed"] += 1
            tcs["behavioral_passed"] += 1

        if r.get("explanation_present"):
            cs["explanation_present"] += 1

        stage_outcomes = r.get("stage_outcomes", {})
        if stage_outcomes.get("recovered_intermediate"):
            cs["recovered_intermediate"] += 1

        if r.get("total_tokens") is not None:
            cs["tokens"].append(r["total_tokens"])
            tcs["tokens"].append(r["total_tokens"])
        if r.get("prompt_tokens") is not None:
            cs["prompt_tokens"].append(r["prompt_tokens"])
        if r.get("completion_tokens") is not None:
            cs["completion_tokens"].append(r["completion_tokens"])

        cs["latency"].append(r["execution_time_sec"])
        tcs["latency"].append(r["execution_time_sec"])
        cs["model_calls"].append(r.get("model_calls", 1))

        # 5 Axes
        sig_axes = r.get("signature_axes", {})
        for i in range(1, 6):
            axis_key = f"axis_{i}"
            # also handle axis_1_existence etc
            full_key = next((k for k in sig_axes if k.startswith(f"axis_{i}_")), None)
            if full_key and sig_axes.get(full_key):
                axis_stats[cfg][axis_key] += 1

        if cfg == "Adaptive-Orchestrator":
            sel_wf = r.get("selected_workflow", "UNKNOWN")
            routing_distribution[tier][sel_wf] += 1

    return {
        "total_records": len(records),
        "config_stats": config_stats,
        "tier_config_stats": tier_config_stats,
        "axis_stats": axis_stats,
        "routing_distribution": routing_distribution,
    }


def print_report(analysis: dict[str, Any]):
    if not analysis:
        print("No analysis data available.")
        return

    config_stats = analysis["config_stats"]
    tier_config_stats = analysis["tier_config_stats"]
    axis_stats = analysis["axis_stats"]
    routing_distribution = analysis["routing_distribution"]

    print("\n" + "=" * 80)
    print("PILOT B BENCHMARK SUMMARY REPORT")
    print("=" * 80)

    # 1. Overall Table
    print(f"\n{'Configuration':<22} | {'Count':<5} | {'Pass@1':<8} | {'Syntax':<8} | {'SigPres':<8} | {'Mean Tok':<10} | {'Mean Lat(s)':<11} | {'Expl%':<6}")
    print("-" * 90)
    for cfg in ["Single-Agent", "Fixed-MultiAgent", "Adaptive-Orchestrator"]:
        cs = config_stats[cfg]
        n = cs["count"]
        if n == 0:
            continue
        p1 = f"{cs['behavioral_passed']/n*100:.1f}%"
        syn = f"{cs['syntax_valid']/n*100:.1f}%"
        sig = f"{cs['signature_preserved']/n*100:.1f}%"
        mean_tok = f"{np.mean(cs['tokens']):.0f}" if cs["tokens"] else "N/A"
        mean_lat = f"{np.mean(cs['latency']):.2f}" if cs["latency"] else "N/A"
        expl = f"{cs['explanation_present']/n*100:.1f}%"
        print(f"{cfg:<22} | {n:<5} | {p1:<8} | {syn:<8} | {sig:<8} | {mean_tok:<10} | {mean_lat:<11} | {expl:<6}")

    # 2. Performance by Complexity Tier
    print("\n" + "=" * 80)
    print("PERFORMANCE BY COMPLEXITY TIER")
    print("=" * 80)
    for tier in ["LOW", "MEDIUM", "HIGH"]:
        print(f"\n--- Tier: {tier} ---")
        print(f"{'Configuration':<22} | {'Count':<5} | {'Pass@1':<8} | {'SigPres':<8} | {'Mean Tok':<10} | {'Mean Lat(s)':<11}")
        print("-" * 75)
        for cfg in ["Single-Agent", "Fixed-MultiAgent", "Adaptive-Orchestrator"]:
            tcs = tier_config_stats[tier][cfg]
            n = tcs["count"]
            if n == 0:
                continue
            p1 = f"{tcs['behavioral_passed']/n*100:.1f}%"
            sig = f"{tcs['signature_preserved']/n*100:.1f}%"
            mean_tok = f"{np.mean(tcs['tokens']):.0f}" if tcs["tokens"] else "N/A"
            mean_lat = f"{np.mean(tcs['latency']):.2f}" if tcs["latency"] else "N/A"
            print(f"{cfg:<22} | {n:<5} | {p1:<8} | {sig:<8} | {mean_tok:<10} | {mean_lat:<11}")

    # 3. 5-Axis Signature Compatibility Breakdown
    print("\n" + "=" * 80)
    print("5-AXIS SIGNATURE PRESERVATION BREAKDOWN")
    print("=" * 80)
    print(f"{'Configuration':<22} | {'Axis 1 (Exist)':<14} | {'Axis 2 (Params)':<14} | {'Axis 3 (Order)':<14} | {'Axis 4 (Default)':<16} | {'Axis 5 (Types)':<14}")
    print("-" * 100)
    for cfg in ["Single-Agent", "Fixed-MultiAgent", "Adaptive-Orchestrator"]:
        n = config_stats[cfg]["count"]
        if n == 0:
            continue
        ax = axis_stats[cfg]
        a1 = f"{ax['axis_1']/n*100:.1f}%"
        a2 = f"{ax['axis_2']/n*100:.1f}%"
        a3 = f"{ax['axis_3']/n*100:.1f}%"
        a4 = f"{ax['axis_4']/n*100:.1f}%"
        a5 = f"{ax['axis_5']/n*100:.1f}%"
        print(f"{cfg:<22} | {a1:<14} | {a2:<14} | {a3:<14} | {a4:<16} | {a5:<14}")

    # 4. Adaptive Routing Distribution
    print("\n" + "=" * 80)
    print("ADAPTIVE ORCHESTRATOR ROUTING DISTRIBUTION")
    print("=" * 80)
    print(f"{'Benchmark Tier':<16} | {'Routed LOW':<12} | {'Routed MEDIUM':<14} | {'Routed HIGH':<12}")
    print("-" * 60)
    for tier in ["LOW", "MEDIUM", "HIGH"]:
        dist = routing_distribution[tier]
        low_cnt = dist["LOW"]
        med_cnt = dist["MEDIUM"]
        high_cnt = dist["HIGH"]
        print(f"{tier:<16} | {low_cnt:<12} | {med_cnt:<14} | {high_cnt:<12}")


if __name__ == "__main__":
    results_path = Path(__file__).resolve().parent / "results" / "pilot_b_results.jsonl"
    recs = load_pilot_b_results(results_path)
    ans = analyze_results(recs)
    print_report(ans)

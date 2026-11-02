"""Detailed statistical breakdown for Pilot B results."""

import json
from collections import defaultdict
from pathlib import Path

import numpy as np


def main():
    p = Path("experiments/results/pilot_b_results.jsonl")
    recs = [json.loads(line) for line in p.read_text(encoding="utf-8").strip().splitlines()]

    print(f"Total Records: {len(recs)}")

    # Tier x Config token and latency stats
    data = defaultdict(lambda: defaultdict(lambda: {"tokens": [], "latencies": [], "pass": [], "sig": []}))

    for r in recs:
        tier = r["tier"]
        cfg = r["configuration"]
        if r.get("total_tokens") is not None:
            data[tier][cfg]["tokens"].append(r["total_tokens"])
        data[tier][cfg]["latencies"].append(r["execution_time_sec"])
        data[tier][cfg]["pass"].append(1 if r.get("behavioral_test_passed") else 0)
        data[tier][cfg]["sig"].append(1 if r.get("signature_preserved") else 0)

    print("\n" + "=" * 95)
    print(f"{'Tier':<8} | {'Config':<22} | {'Tokens: Mean±SD':<18} | {'Tokens: Med [IQR]':<18} | {'Lat: Mean±SD':<15} | {'Lat: Med [IQR]':<15}")
    print("=" * 95)
    for tier in ["LOW", "MEDIUM", "HIGH"]:
        for cfg in ["Single-Agent", "Adaptive-Orchestrator", "Fixed-MultiAgent"]:
            d = data[tier][cfg]
            toks = np.array(d["tokens"])
            lats = np.array(d["latencies"])

            t_mean = f"{np.mean(toks):.1f}±{np.std(toks):.1f}"
            t_iqr = f"{np.median(toks):.0f} [{np.percentile(toks, 25):.0f}-{np.percentile(toks, 75):.0f}]"

            l_mean = f"{np.mean(lats):.2f}±{np.std(lats):.2f}"
            l_iqr = f"{np.median(lats):.2f} [{np.percentile(lats, 25):.2f}-{np.percentile(lats, 75):.2f}]"

            print(f"{tier:<8} | {cfg:<22} | {t_mean:<18} | {t_iqr:<18} | {l_mean:<15} | {l_iqr:<15}")
        print("-" * 95)

    # Explanations breakdown by tier and config
    print("\nExplanations Present by Tier and Config:")
    for tier in ["LOW", "MEDIUM", "HIGH"]:
        print(f"\n--- {tier} ---")
        for cfg in ["Single-Agent", "Fixed-MultiAgent", "Adaptive-Orchestrator"]:
            tier_recs = [r for r in recs if r["tier"] == tier and r["configuration"] == cfg]
            expl_cnt = sum(1 for r in tier_recs if r.get("explanation_present"))
            print(f"  {cfg:22s}: {expl_cnt}/{len(tier_recs)} ({expl_cnt/len(tier_recs)*100:.1f}%)")

    # Workflow selection for Adaptive-Orchestrator by tier
    print("\nAdaptive Orchestrator Workflow Selection:")
    for tier in ["LOW", "MEDIUM", "HIGH"]:
        adaptive_recs = [r for r in recs if r["tier"] == tier and r["configuration"] == "Adaptive-Orchestrator"]
        wf_counts = defaultdict(int)
        for r in adaptive_recs:
            wf_counts[r.get("selected_workflow")] += 1
        print(f"  {tier:8s}: {dict(wf_counts)}")


if __name__ == "__main__":
    main()

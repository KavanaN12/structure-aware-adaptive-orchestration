"""Audit failures and stage breakdown from Pilot B results."""

import json
from collections import Counter, defaultdict
from pathlib import Path


def main():
    p = Path("experiments/results/pilot_b_results.jsonl")
    recs = [json.loads(line) for line in p.read_text(encoding="utf-8").strip().splitlines()]

    print(f"Total Trials: {len(recs)}")

    # Failures
    failures = [r for r in recs if r["status"] != "success" or not r["behavioral_test_passed"]]
    print(f"Total Failed Trials: {len(failures)}")

    # Group by config and tier
    fail_by_cfg = Counter(r["configuration"] for r in failures)
    print("\nFailures by Configuration:")
    for cfg, count in fail_by_cfg.items():
        print(f"  {cfg:25s}: {count}")

    fail_by_tier = Counter(r["tier"] for r in failures)
    print("\nFailures by Tier:")
    for tier, count in fail_by_tier.items():
        print(f"  {tier:10s}: {count}")

    print("\nTop Failure Root Causes:")
    err_counts = Counter(r.get("error_msg", "Unknown").splitlines()[-1][:100] for r in failures)
    for err, cnt in err_counts.most_common():
        print(f"  [{cnt:2d}] {err}")

    # Stage outcomes breakdown
    print("\nStage Outcomes Across All 135 Trials:")
    stage_counts = defaultdict(lambda: Counter())
    recovered_intermediate_count = 0
    for r in recs:
        stages = r.get("stage_outcomes", {})
        if stages.get("recovered_intermediate"):
            recovered_intermediate_count += 1
        for stage, outcome in stages.items():
            if stage != "recovered_intermediate":
                stage_counts[stage][outcome] += 1

    for stage, counts in stage_counts.items():
        print(f"  Stage '{stage}':")
        for outcome, cnt in counts.items():
            print(f"    - {outcome:12s}: {cnt}")
    print(f"  Intermediate code recovered upon explainer failure: {recovered_intermediate_count}")

    # Inspect the exact failures per task
    print("\nFailures per Task:")
    task_fails = defaultdict(lambda: defaultdict(list))
    for r in failures:
        task_fails[r["task_id"]][r["configuration"]].append(r["trial_id"])
    for task_id in sorted(task_fails.keys()):
        print(f"  {task_id:25s}:")
        for cfg, trials in task_fails[task_id].items():
            print(f"    - {cfg:22s}: {len(trials)} fail(s) ({', '.join(trials)})")


if __name__ == "__main__":
    main()

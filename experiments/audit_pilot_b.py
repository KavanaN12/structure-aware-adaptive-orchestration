"""Audit Pilot B results from JSONL."""

import json
from collections import Counter, defaultdict

with open("experiments/results/pilot_b_results.jsonl", "r", encoding="utf-8") as f:
    records = [json.loads(line) for line in f if line.strip()]

print(f"Total Completed Records: {len(records)}")
status_counts = Counter(r["status"] for r in records)
print("Status counts:", dict(status_counts))

by_task = defaultdict(lambda: {"total": 0, "success": 0, "failed": 0, "errors": []})
by_tier = defaultdict(lambda: {"total": 0, "success": 0, "failed": 0})
by_cfg = defaultdict(lambda: {"total": 0, "success": 0, "failed": 0})

for r in records:
    t = r["task_id"]
    tier = r["tier"]
    cfg = r["configuration"]
    by_task[t]["total"] += 1
    by_tier[tier]["total"] += 1
    by_cfg[cfg]["total"] += 1
    if r["status"] == "success":
        by_task[t]["success"] += 1
        by_tier[tier]["success"] += 1
        by_cfg[cfg]["success"] += 1
    else:
        by_task[t]["failed"] += 1
        by_tier[tier]["failed"] += 1
        by_cfg[cfg]["failed"] += 1
        by_task[t]["errors"].append((r["trial_id"], cfg, r.get("error_msg")))

print("\nBreakdown by Tier:")
for tier, d in by_tier.items():
    print(f"  {tier:8s}: {d['success']}/{d['total']} passed ({d['failed']} failed)")

print("\nBreakdown by Configuration:")
for cfg, d in by_cfg.items():
    print(f"  {cfg:22s}: {d['success']}/{d['total']} passed ({d['failed']} failed)")

print("\nBreakdown by Task:")
for t, d in by_task.items():
    print(f"  {t:25s}: {d['success']}/{d['total']} passed ({d['failed']} failed)")
    for trial, cfg, err in d["errors"]:
        print(f"     [{trial}] {cfg}: {err}")

"""Audit NoAnswerError occurrences in fresh pilot_b_results.jsonl."""

import json
from collections import Counter

with open("experiments/results/pilot_b_results.jsonl", "r", encoding="utf-8") as f:
    recs = [json.loads(line) for line in f if line.strip()]

print(f"Total records in fresh pilot_b_results.jsonl: {len(recs)}")
status = Counter(r["status"] for r in recs)
print("Status:", dict(status))

no_answer_trials = [r for r in recs if "NoAnswerError" in (r.get("error_msg") or "")]
print(f"\nTotal NoAnswerError trials: {len(no_answer_trials)}")

by_cfg = Counter(r["configuration"] for r in no_answer_trials)
print("NoAnswerError by Config:", dict(by_cfg))

by_wf = Counter(r["selected_workflow"] for r in no_answer_trials)
print("NoAnswerError by Selected Workflow:", dict(by_wf))

by_tier = Counter(r["tier"] for r in no_answer_trials)
print("NoAnswerError by Task Tier:", dict(by_tier))

for r in no_answer_trials:
    err_summary = r["error_msg"].splitlines()[-1] if r["error_msg"] else ""
    print(f"  [{r['trial_id']}] Task={r['task_id']} | Cfg={r['configuration']} | WF={r['selected_workflow']} | Error={err_summary}")

print("\n" + "=" * 80)
print("ALL 34 TRIALS SUMMARY:")
for r in recs:
    st = r["status"]
    err = r["error_msg"].splitlines()[-1] if r["error_msg"] else "None"
    print(f"  [{r['trial_id']}] {r['task_id']:25s} | {r['configuration']:22s} | WF={r['selected_workflow']:6s} | {st.upper():7s} | Pass@1: {r['behavioral_test_passed']!s:5s} | Err: {err[:60]}")

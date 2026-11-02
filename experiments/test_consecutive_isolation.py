"""Test consecutive tasks isolation and verify helper modules import cleanly."""

import sys
import tempfile
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

from experiments.pilot_b_tasks import TASK_REGISTRY_PILOT_B
from experiments.run_pilot_b import run_behavioral_test


def test_consecutive_tasks():
    print("=" * 80)
    print("TESTING CONSECUTIVE ISOLATION ACROSS TASKS WITH DIFFERENT HELPERS")
    print("=" * 80)

    # Test all 10 coupled tasks (M1-M5, H1-H5) consecutively
    test_tasks = [
        "M1_filter_and_scale",
        "M2_paginate_records",
        "M3_parse_query_params",
        "M4_merge_sorted_intervals",
        "M5_compute_score_matrix",
        "H1_base_transformer",
        "H2_event_dispatcher",
        "H3_cache_backend",
        "H4_config_resolver",
        "H5_auth_authorizer",
    ]

    all_passed = True

    for task_name in test_tasks:
        setup_fn = TASK_REGISTRY_PILOT_B[task_name]
        with tempfile.TemporaryDirectory() as tmp_str:
            tmp_path = Path(tmp_str)
            task_info = setup_fn(tmp_path)

            # Test that baseline code imports and executes cleanly
            passed, err = run_behavioral_test(
                code=task_info["code"],
                verifier=lambda ns: True,  # Just verify execution without assertion errors
                repo_path=task_info["repo_path"],
            )

            status = "PASS" if passed else f"FAIL: {err}"
            print(f"[{task_name:25s}] Import & execution: {status}")
            if not passed:
                all_passed = False

    print("=" * 80)
    if all_passed:
        print("ALL CONSECUTIVE ISOLATION TESTS PASSED WITHOUT MODULE COLLISION!")
    else:
        print("ISOLATION TESTS FAILED!")
    print("=" * 80)
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(test_consecutive_tasks())

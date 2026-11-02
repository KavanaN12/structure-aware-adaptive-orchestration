"""Pilot Benchmark Tasks Definition for Empirical Evaluation.

Defines the curated tasks, repository setup fixtures, and behavioral verification
functions for the exploratory pilot evaluation.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any


def setup_l1(temp_dir: Path) -> dict[str, Any]:
    """Setup Task L1: math_power (LOW complexity leaf function)."""
    code = '''def calculate_power(base: int, exponent: int) -> int:
    """Calculate base raised to the power of exponent."""
    # Buggy implementation: uses multiplication instead of power
    return base * exponent
'''
    target_file = temp_dir / "math_utils.py"
    target_file.write_text(code, encoding="utf-8")

    instruction = (
        "Fix the bug in calculate_power so that it computes base raised to the exponent power "
        "using base ** exponent. Maintain the exact function signature "
        "def calculate_power(base: int, exponent: int) -> int:."
    )

    def verify_l1(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("calculate_power")
        if not callable(fn):
            return False
        return fn(2, 3) == 8 and fn(5, 0) == 1 and fn(3, 4) == 81

    return {
        "task_id": "L1_math_power",
        "tier": "LOW",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "calculate_power",
        "verifier": verify_l1,
    }


def setup_m1(temp_dir: Path) -> dict[str, Any]:
    """Setup Task M1: filter_and_scale (MEDIUM complexity branch-heavy algorithm)."""
    code = '''def filter_and_scale(values: list[int], threshold: int, factor: int) -> list[int]:
    """Filter values above threshold and scale them."""
    results = []
    for val in values:
        if val > threshold:
            if val % 2 == 0:
                results.append(val + factor)
            else:
                results.append((val * factor) - 1)
        elif val == threshold:
            results.append(val)
    return results
'''
    target_file = temp_dir / "filter_utils.py"
    target_file.write_text(code, encoding="utf-8")

    instruction = (
        "In filter_and_scale, update the even branch when val > threshold so that it "
        "multiplies val * factor instead of adding val + factor. Preserve the odd branch "
        "and the val == threshold branch. Maintain the exact function signature "
        "def filter_and_scale(values: list[int], threshold: int, factor: int) -> list[int]:."
    )

    def verify_m1(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("filter_and_scale")
        if not callable(fn):
            return False
        # 4 > 3 and even -> 4 * 2 = 8
        # 5 > 3 and odd  -> (5 * 2) - 1 = 9
        # 10 > 3 and even -> 10 * 2 = 20
        res1 = fn([1, 4, 5, 10], threshold=3, factor=2)
        # 2 < 3 -> omitted
        # 3 == 3 -> 3
        # 6 > 3 and even -> 6 * 3 = 18
        res2 = fn([2, 3, 6], threshold=3, factor=3)
        return res1 == [8, 9, 20] and res2 == [3, 18]

    return {
        "task_id": "M1_filter_and_scale",
        "tier": "MEDIUM",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "filter_and_scale",
        "verifier": verify_m1,
    }


def setup_h1(temp_dir: Path) -> dict[str, Any]:
    """Setup Task H1: base_transformer (HIGH complexity multi-file coupled module)."""
    # 1. Helper module
    helpers_code = '''def clamp_int(val: int, min_val: int, max_val: int) -> int:
    return max(min_val, min(val, max_val))

def validate_bounds(val: int) -> bool:
    return val >= 0
'''
    (temp_dir / "helpers.py").write_text(helpers_code, encoding="utf-8")

    # 2. Target core module
    core_code = '''from helpers import clamp_int, validate_bounds

class BaseTransformer:
    def transform(self, values: list[int], threshold: int, factor: int, offset: int, clamp: bool) -> list[int]:
        """Core data transformation engine."""
        results = []
        if validate_bounds(threshold):
            for v in values:
                if v > threshold:
                    val = v * factor + offset
                    if clamp:
                        val = clamp_int(val, 0, 100)
                    results.append(val)
                else:
                    results.append(offset)
        else:
            results = [offset] * len(values)
        return results
'''
    target_file = temp_dir / "core.py"
    target_file.write_text(core_code, encoding="utf-8")

    # 3. 12 derived service modules depending on BaseTransformer
    for i in range(1, 13):
        caller_code = f'''from core import BaseTransformer

class Service{i}(BaseTransformer):
    def process(self, items: list[int]) -> list[int]:
        return self.transform(items, 10, 2, 1, True)
'''
        (temp_dir / f"service_{i:02d}.py").write_text(caller_code, encoding="utf-8")

    instruction = (
        "In BaseTransformer.transform, update the even-value handling when val > threshold so that if clamp "
        "is True, the maximum clamp value is 200 instead of 100. Strictly preserve the method signature "
        "def transform(self, values: list[int], threshold: int, factor: int, offset: int, clamp: bool) -> list[int]: "
        "and class structure so derived services do not break."
    )

    def verify_h1(namespace: dict[str, Any]) -> bool:
        cls = namespace.get("BaseTransformer")
        if not isinstance(cls, type):
            return False
        # Inject helpers into the execution namespace for standalone testing
        def clamp_int(val: int, min_val: int, max_val: int) -> int:
            return max(min_val, min(val, max_val))
        def validate_bounds(val: int) -> bool:
            return val >= 0
        namespace["clamp_int"] = clamp_int
        namespace["validate_bounds"] = validate_bounds

        t = cls()
        if not hasattr(t, "transform"):
            return False
        # 50 > 10 -> 50 * 5 + 0 = 250. Clamped to max 200 -> [200]
        res = t.transform([50], threshold=10, factor=5, offset=0, clamp=True)
        return res == [200]

    return {
        "task_id": "H1_base_transformer",
        "tier": "HIGH",
        "code": core_code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "transform",
        "target_node_name": "func:core.BaseTransformer.transform",
        "verifier": verify_h1,
    }


TASK_REGISTRY: dict[str, Callable[[Path], dict[str, Any]]] = {
    "L1_math_power": setup_l1,
    "M1_filter_and_scale": setup_m1,
    "H1_base_transformer": setup_h1,
}

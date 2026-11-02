"""Pilot B Benchmark Tasks Definition (15 Curated Tasks).

Defines 15 tasks across three distinct complexity tiers:
- 5 genuinely LOW complexity tasks (C < 0.35 -> routes to LOW)
- 5 genuinely MEDIUM complexity tasks (0.35 <= C < 0.65 -> routes to MEDIUM)
- 5 genuinely HIGH complexity tasks (C >= 0.65 -> routes to HIGH)

All tasks include isolated repository fixtures, caller graphs, instructions,
and deterministic unit verifiers.
Uniquely namespaced helper modules (m1_helpers.py ... h5_helpers.py) prevent
cross-trial module cache collisions in sequential evaluation.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

# =====================================================================
# TIER 1: LOW COMPLEXITY TASKS (5 Tasks)
# Genuine C < 0.35 -> routes to LOW
# =====================================================================


def setup_l1(temp_dir: Path) -> dict[str, Any]:
    """Setup Task L1: math_power (Leaf function, power operator)."""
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
        "target_node_name": "func:math_utils.calculate_power",
        "verifier": verify_l1,
    }


def setup_l2(temp_dir: Path) -> dict[str, Any]:
    """Setup Task L2: format_log_message (Leaf string formatter)."""
    code = '''def format_log(level: str, message: str) -> str:
    """Format log message with bracketed level."""
    # Buggy: level is not uppercase
    return f"[{level}]: {message}"
'''
    target_file = temp_dir / "log_utils.py"
    target_file.write_text(code, encoding="utf-8")

    instruction = (
        "In format_log, ensure the level is capitalized in uppercase using level.upper(). "
        "Maintain the exact function signature "
        "def format_log(level: str, message: str) -> str:."
    )

    def verify_l2(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("format_log")
        if not callable(fn):
            return False
        return (
            fn("info", "server ready") == "[INFO]: server ready"
            and fn("error", "disk full") == "[ERROR]: disk full"
        )

    return {
        "task_id": "L2_format_log",
        "tier": "LOW",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "format_log",
        "target_node_name": "func:log_utils.format_log",
        "verifier": verify_l2,
    }


def setup_l3(temp_dir: Path) -> dict[str, Any]:
    """Setup Task L3: count_vowels (Leaf character counter)."""
    code = '''def count_vowels(text: str) -> int:
    """Count the total number of vowels in a string."""
    # Buggy: only counts lowercase vowels
    count = 0
    for ch in text:
        if ch in "aeiou":
            count += 1
    return count
'''
    target_file = temp_dir / "text_utils.py"
    target_file.write_text(code, encoding="utf-8")

    instruction = (
        "In count_vowels, update the condition so it counts both lowercase and uppercase vowels "
        "(a, e, i, o, u, A, E, I, O, U). Maintain the exact function signature "
        "def count_vowels(text: str) -> int:."
    )

    def verify_l3(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("count_vowels")
        if not callable(fn):
            return False
        return fn("Hello World") == 3 and fn("AEIOU") == 5 and fn("xyz") == 0

    return {
        "task_id": "L3_count_vowels",
        "tier": "LOW",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "count_vowels",
        "target_node_name": "func:text_utils.count_vowels",
        "verifier": verify_l3,
    }


def setup_l4(temp_dir: Path) -> dict[str, Any]:
    """Setup Task L4: celsius_to_fahr (Leaf numerical conversion)."""
    code = '''def celsius_to_fahr(temp_c: float) -> float:
    """Convert Celsius temperature to Fahrenheit."""
    # Buggy: uses 30.0 instead of 32.0 offset
    return (temp_c * 9.0 / 5.0) + 30.0
'''
    target_file = temp_dir / "temp_utils.py"
    target_file.write_text(code, encoding="utf-8")

    instruction = (
        "Fix the formula in celsius_to_fahr to compute (temp_c * 9.0 / 5.0) + 32.0. "
        "Maintain the exact function signature "
        "def celsius_to_fahr(temp_c: float) -> float:."
    )

    def verify_l4(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("celsius_to_fahr")
        if not callable(fn):
            return False
        return abs(fn(0.0) - 32.0) < 1e-4 and abs(fn(100.0) - 212.0) < 1e-4

    return {
        "task_id": "L4_celsius_to_fahr",
        "tier": "LOW",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "celsius_to_fahr",
        "target_node_name": "func:temp_utils.celsius_to_fahr",
        "verifier": verify_l4,
    }


def setup_l5(temp_dir: Path) -> dict[str, Any]:
    """Setup Task L5: clamp_range (Leaf bounding utility)."""
    code = '''def clamp_value(val: int, min_val: int, max_val: int) -> int:
    """Clamp value between min_val and max_val."""
    # Buggy: inverted logic
    if val < min_val:
        return max_val
    elif val > max_val:
        return min_val
    return val
'''
    target_file = temp_dir / "bounds_utils.py"
    target_file.write_text(code, encoding="utf-8")

    instruction = (
        "In clamp_value, correct the boundary returns: if val < min_val return min_val; "
        "if val > max_val return max_val; otherwise return val. Maintain the exact function signature "
        "def clamp_value(val: int, min_val: int, max_val: int) -> int:."
    )

    def verify_l5(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("clamp_value")
        if not callable(fn):
            return False
        return fn(5, 0, 10) == 5 and fn(-3, 0, 10) == 0 and fn(15, 0, 10) == 10

    return {
        "task_id": "L5_clamp_range",
        "tier": "LOW",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "clamp_value",
        "target_node_name": "func:bounds_utils.clamp_value",
        "verifier": verify_l5,
    }


# =====================================================================
# TIER 2: MEDIUM COMPLEXITY TASKS (5 Tasks)
# Genuine 0.35 <= C < 0.65 -> routes to MEDIUM
# Features moderate algorithmic branching + 4 repository callers + unique helpers
# =====================================================================


def _create_medium_fixture(
    temp_dir: Path,
    target_filename: str,
    target_code: str,
    target_fn_name: str,
    helpers_filename: str,
    helpers_code: str,
    num_callers: int = 4,
) -> Path:
    """Helper to create a repository fixture with moderate coupling for MEDIUM tier."""
    helpers_file = temp_dir / helpers_filename
    helpers_file.write_text(helpers_code, encoding="utf-8")

    target_file = temp_dir / target_filename
    target_file.write_text(target_code, encoding="utf-8")

    mod_name = target_filename.replace(".py", "")
    for i in range(1, num_callers + 1):
        caller_code = f'''from {mod_name} import {target_fn_name}

def caller_service_{i}(data):
    """Consumer service {i} calling {target_fn_name}."""
    return {target_fn_name}(data)
'''
        (temp_dir / f"caller_{i:02d}.py").write_text(caller_code, encoding="utf-8")

    return target_file


def setup_m1(temp_dir: Path) -> dict[str, Any]:
    """Setup Task M1: filter_and_scale (Moderate branching + 4 repo callers)."""
    helpers = '''def is_valid_threshold(t: int) -> bool:
    return t >= 0

def normalize_factor(f: int) -> int:
    return max(1, f)
'''
    code = '''from m1_helpers import is_valid_threshold, normalize_factor

def filter_and_scale(values: list[int], threshold: int, factor: int) -> list[int]:
    """Filter values above threshold and scale them."""
    results = []
    if not is_valid_threshold(threshold):
        return results
    norm_factor = normalize_factor(factor)
    for val in values:
        if val > threshold:
            if val % 2 == 0:
                results.append(val + norm_factor)
            else:
                results.append((val * norm_factor) - 1)
        elif val == threshold:
            results.append(val)
    return results
'''
    target_file = _create_medium_fixture(
        temp_dir, "filter_utils.py", code, "filter_and_scale", "m1_helpers.py", helpers, num_callers=4
    )

    instruction = (
        "In filter_and_scale, update the even branch when val > threshold so that it "
        "multiplies val * norm_factor instead of adding val + norm_factor. Preserve the odd branch "
        "and the val == threshold branch. Maintain the exact function signature "
        "def filter_and_scale(values: list[int], threshold: int, factor: int) -> list[int]:."
    )

    def verify_m1(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("filter_and_scale")
        if not callable(fn):
            return False
        res1 = fn([1, 4, 5, 10], threshold=3, factor=2)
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
        "target_node_name": "func:filter_utils.filter_and_scale",
        "verifier": verify_m1,
    }


def setup_m2(temp_dir: Path) -> dict[str, Any]:
    """Setup Task M2: paginate_records (Paging, bounds & validation + 4 repo callers)."""
    helpers = '''def clamp_page(p: int) -> int:
    return max(1, p)

def calc_offset(page: int, page_size: int) -> int:
    return (page - 1) * page_size
'''
    code = '''from m2_helpers import clamp_page, calc_offset

def paginate_records(records: list[dict], page: int, page_size: int) -> list[dict]:
    """Paginate a list of record dictionaries with clamping and validation."""
    if records is None or page_size <= 0:
        return []
    if len(records) == 0:
        return []
    safe_page = clamp_page(page)
    offset = calc_offset(safe_page, page_size)
    if offset >= len(records):
        return []
    end_idx = min(len(records), offset + page_size)
    # Buggy slice: currently uses offset - 1
    if safe_page > 1:
        return records[max(0, offset - 1):end_idx]
    return records[max(0, offset - 1):end_idx]
'''
    target_file = _create_medium_fixture(
        temp_dir, "page_utils.py", code, "paginate_records", "m2_helpers.py", helpers, num_callers=4
    )

    instruction = (
        "In paginate_records, fix the return slices so that they return records from offset to end_idx "
        "records[offset:end_idx] instead of records[max(0, offset - 1):end_idx]. "
        "Maintain the exact function signature "
        "def paginate_records(records: list[dict], page: int, page_size: int) -> list[dict]:."
    )

    def verify_m2(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("paginate_records")
        if not callable(fn):
            return False
        items = [{"id": i} for i in range(1, 6)]
        p1 = fn(items, 1, 2)
        p2 = fn(items, 2, 2)
        p3 = fn(items, 3, 2)
        return p1 == [{"id": 1}, {"id": 2}] and p2 == [{"id": 3}, {"id": 4}] and p3 == [{"id": 5}]

    return {
        "task_id": "M2_paginate_records",
        "tier": "MEDIUM",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "paginate_records",
        "target_node_name": "func:page_utils.paginate_records",
        "verifier": verify_m2,
    }


def setup_m3(temp_dir: Path) -> dict[str, Any]:
    """Setup Task M3: parse_query_params (Parsing branching + 4 repo callers)."""
    helpers = '''def sanitize_token(token: str) -> str:
    return token.strip()

def is_true_string(val: str) -> bool:
    return val.lower() in ("true", "1", "yes")
'''
    code = '''from typing import Any
from m3_helpers import sanitize_token, is_true_string

def parse_query(query_str: str, default_limit: int = 20) -> dict[str, Any]:
    """Parse key=value query string with typed limit and active flag."""
    params: dict[str, Any] = {"limit": default_limit, "active": False}
    if not query_str:
        return params
    for pair in query_str.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            key = sanitize_token(k)
            val = sanitize_token(v)
            if key == "limit":
                if val.isdigit():
                    params["limit"] = int(val)
            elif key == "active":
                # Buggy: always sets to True if key present
                params["active"] = True
            else:
                params[key] = val
    return params
'''
    target_file = _create_medium_fixture(
        temp_dir, "query_parser.py", code, "parse_query", "m3_helpers.py", helpers, num_callers=4
    )

    instruction = (
        "In parse_query, fix the active parsing branch so that it sets "
        "params['active'] = is_true_string(val) instead of unconditionally setting True. "
        "Maintain the exact function signature "
        "def parse_query(query_str: str, default_limit: int = 20) -> dict[str, Any]:."
    )

    def verify_m3(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("parse_query")
        if not callable(fn):
            return False
        res1 = fn("limit=50&active=true")
        res2 = fn("limit=bad&active=false")
        return res1 == {"limit": 50, "active": True} and res2 == {"limit": 20, "active": False}

    return {
        "task_id": "M3_parse_query_params",
        "tier": "MEDIUM",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "parse_query",
        "target_node_name": "func:query_parser.parse_query",
        "verifier": verify_m3,
    }


def setup_m4(temp_dir: Path) -> dict[str, Any]:
    """Setup Task M4: merge_sorted_intervals (Interval loop + 4 repo callers)."""
    helpers = '''def is_valid_interval(iv: list[int]) -> bool:
    return len(iv) == 2 and iv[0] <= iv[1]

def order_intervals(ivs: list[list[int]]) -> list[list[int]]:
    return sorted(ivs, key=lambda x: x[0])
'''
    code = '''from m4_helpers import is_valid_interval, order_intervals

def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
    """Merge overlapping intervals in a sorted list."""
    if not intervals:
        return []
    valid_ivs = []
    for iv in intervals:
        if is_valid_interval(iv):
            valid_ivs.append(iv)
    if not valid_ivs:
        return []
    sorted_ivs = order_intervals(valid_ivs)
    merged = [sorted_ivs[0]]
    for curr in sorted_ivs[1:]:
        prev = merged[-1]
        # Buggy condition: uses strict < instead of <=
        if curr[0] < prev[1]:
            prev[1] = max(prev[1], curr[1])
        else:
            merged.append(curr)
    return merged
'''
    target_file = _create_medium_fixture(
        temp_dir, "interval_utils.py", code, "merge_intervals", "m4_helpers.py", helpers, num_callers=4
    )

    instruction = (
        "In merge_intervals, fix the overlap check so that intervals that touch at the boundary "
        "(curr[0] <= prev[1]) are merged: update the condition to if curr[0] <= prev[1]:. "
        "Maintain the exact function signature "
        "def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:."
    )

    def verify_m4(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("merge_intervals")
        if not callable(fn):
            return False
        res1 = fn([[1, 3], [2, 6], [8, 10], [15, 18]])
        res2 = fn([[1, 4], [4, 5]])
        return res1 == [[1, 6], [8, 10], [15, 18]] and res2 == [[1, 5]]

    return {
        "task_id": "M4_merge_sorted_intervals",
        "tier": "MEDIUM",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "merge_intervals",
        "target_node_name": "func:interval_utils.merge_intervals",
        "verifier": verify_m4,
    }


def setup_m5(temp_dir: Path) -> dict[str, Any]:
    """Setup Task M5: compute_score_matrix (Calculation branching + 4 repo callers)."""
    helpers = '''def clamp_discount(d: float) -> float:
    return max(0.0, min(d, 0.9))

def compute_weighted_sum(vals: list[int], weights: list[float]) -> float:
    return sum(v * w for v, w in zip(vals, weights))
'''
    code = '''from m5_helpers import clamp_discount, compute_weighted_sum

def compute_discounted_score(
    values: list[int],
    weights: list[float],
    discount: float,
    threshold: float,
) -> float:
    """Compute score with threshold-based discount penalty."""
    if not values or not weights:
        return 0.0
    if len(values) != len(weights):
        return 0.0
    raw_score = compute_weighted_sum(values, weights)
    safe_discount = clamp_discount(discount)
    if raw_score > threshold:
        # Buggy: applies full discount instead of multiplier (1.0 - safe_discount)
        final_score = raw_score * safe_discount
    elif raw_score == threshold:
        final_score = raw_score
    else:
        final_score = raw_score
    return round(final_score, 2)
'''
    target_file = _create_medium_fixture(
        temp_dir, "score_utils.py", code, "compute_discounted_score", "m5_helpers.py", helpers, num_callers=4
    )

    instruction = (
        "In compute_discounted_score, fix the threshold discount formula so that when raw_score > threshold, "
        "final_score = raw_score * (1.0 - safe_discount) instead of multiplying by safe_discount directly. "
        "Maintain the exact function signature "
        "def compute_discounted_score(values: list[int], weights: list[float], discount: float, threshold: float) -> float:."
    )

    def verify_m5(namespace: dict[str, Any]) -> bool:
        fn = namespace.get("compute_discounted_score")
        if not callable(fn):
            return False
        res1 = fn([10, 20], [1.0, 1.0], 0.2, 25.0)
        res2 = fn([10], [1.0], 0.2, 25.0)
        return res1 == 24.0 and res2 == 10.0

    return {
        "task_id": "M5_compute_score_matrix",
        "tier": "MEDIUM",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "compute_discounted_score",
        "target_node_name": "func:score_utils.compute_discounted_score",
        "verifier": verify_m5,
    }


# =====================================================================
# TIER 3: HIGH COMPLEXITY TASKS (5 Tasks)
# Genuine C >= 0.65 -> routes to HIGH
# Features core shared contracts, base classes, 12 dependent services
# =====================================================================


def _create_high_fixture(
    temp_dir: Path,
    target_filename: str,
    target_code: str,
    target_cls_name: str,
    target_method_name: str,
    helpers_filename: str,
    helpers_code: str,
    num_callers: int = 12,
) -> Path:
    """Helper to create a repository fixture with high coupling and blast radius."""
    helpers_file = temp_dir / helpers_filename
    helpers_file.write_text(helpers_code, encoding="utf-8")

    target_file = temp_dir / target_filename
    target_file.write_text(target_code, encoding="utf-8")

    mod_name = target_filename.replace(".py", "")
    for i in range(1, num_callers + 1):
        caller_code = f'''from {mod_name} import {target_cls_name}

class ServiceConsumer{i}({target_cls_name}):
    """Service {i} inheriting from {target_cls_name}."""
    def run_job(self, data):
        return self.{target_method_name}(data)
'''
        (temp_dir / f"service_{i:02d}.py").write_text(caller_code, encoding="utf-8")

    return target_file


def setup_h1(temp_dir: Path) -> dict[str, Any]:
    """Setup Task H1: base_transformer (Core BaseTransformer class + 12 service callers)."""
    helpers = '''def clamp_int(val: int, min_val: int, max_val: int) -> int:
    return max(min_val, min(val, max_val))

def validate_bounds(val: int) -> bool:
    return val >= 0
'''
    code = '''from h1_helpers import clamp_int, validate_bounds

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
    target_file = _create_high_fixture(
        temp_dir, "core.py", code, "BaseTransformer", "transform", "h1_helpers.py", helpers, num_callers=12
    )

    instruction = (
        "In BaseTransformer.transform, update the clamping logic when clamp is True so that "
        "the maximum clamp value is 200 instead of 100: clamp_int(val, 0, 200). "
        "Strictly preserve the method signature "
        "def transform(self, values: list[int], threshold: int, factor: int, offset: int, clamp: bool) -> list[int]: "
        "and class structure so derived services do not break."
    )

    def verify_h1(namespace: dict[str, Any]) -> bool:
        cls = namespace.get("BaseTransformer")
        if not isinstance(cls, type):
            return False
        t = cls()
        if not hasattr(t, "transform"):
            return False
        res = t.transform([50], threshold=10, factor=5, offset=0, clamp=True)
        return res == [200]

    return {
        "task_id": "H1_base_transformer",
        "tier": "HIGH",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "transform",
        "target_node_name": "func:core.BaseTransformer.transform",
        "verifier": verify_h1,
    }


def setup_h2(temp_dir: Path) -> dict[str, Any]:
    """Setup Task H2: event_dispatcher (Event bus dispatcher + 12 handler services)."""
    helpers = '''def sanitize_event_type(evt: str) -> str:
    return evt.strip().lower()

def is_valid_payload(p: dict) -> bool:
    return isinstance(p, dict) and len(p) > 0
'''
    code = '''from h2_helpers import sanitize_event_type, is_valid_payload

class EventDispatcher:
    def dispatch(self, event_type: str, payload: dict, priority: int = 1, retries: int = 3, log_trace: bool = True) -> bool:
        """Dispatch event payload to subscribers with priority handling and loops."""
        if not is_valid_payload(payload):
            return False
        clean_evt = sanitize_event_type(event_type)
        if not clean_evt:
            return False
        status = False
        for attempt in range(max(1, retries)):
            if priority > 5:
                # Buggy priority handling: sets urgent to False
                payload["urgent"] = False
                status = True
                break
            elif priority > 0:
                payload["urgent"] = False
                status = True
                break
            else:
                status = False
        if log_trace and status:
            payload["dispatched"] = True
        return status
'''
    target_file = _create_high_fixture(
        temp_dir, "dispatcher.py", code, "EventDispatcher", "dispatch", "h2_helpers.py", helpers, num_callers=12
    )

    instruction = (
        "In EventDispatcher.dispatch, fix priority handling so that if priority > 5, "
        "it marks payload['urgent'] = True (while keeping payload['urgent'] = False when priority <= 5). "
        "Strictly preserve the method signature "
        "def dispatch(self, event_type: str, payload: dict, priority: int = 1, retries: int = 3, log_trace: bool = True) -> bool: "
        "and class structure so dependent subscribers do not break."
    )

    def verify_h2(namespace: dict[str, Any]) -> bool:
        cls = namespace.get("EventDispatcher")
        if not isinstance(cls, type):
            return False
        disp = cls()
        p1 = {"data": "test"}
        p2 = {"data": "test"}
        ok1 = disp.dispatch("user_login", p1, priority=10)
        ok2 = disp.dispatch("user_login", p2, priority=2)
        return ok1 and ok2 and p1.get("urgent") is True and p2.get("urgent") is False

    return {
        "task_id": "H2_event_dispatcher",
        "tier": "HIGH",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "dispatch",
        "target_node_name": "func:dispatcher.EventDispatcher.dispatch",
        "verifier": verify_h2,
    }


def setup_h3(temp_dir: Path) -> dict[str, Any]:
    """Setup Task H3: cache_backend (Base cache backend + 12 cache consumers)."""
    helpers = '''def hash_cache_key(k: str) -> str:
    return f"cache:{k.strip()}"

def sanitize_ttl(ttl_sec: int) -> int:
    return max(0, ttl_sec)
'''
    code = '''from typing import Any
from h3_helpers import hash_cache_key, sanitize_ttl

class BaseCacheBackend:
    def set_entry(self, key: str, value: Any, ttl: int = 300, namespace: str = "default", overwrite: bool = True) -> bool:
        """Store key-value entry with TTL expiration and validation loops."""
        if not key or not namespace:
            return False
        safe_key = hash_cache_key(key)
        safe_ttl = sanitize_ttl(ttl)
        # Buggy fallback: if safe_ttl is 0, rejects entry instead of defaulting to 60
        if safe_ttl == 0:
            return False
        elif safe_ttl > 3600:
            safe_ttl = 3600
        for ch in namespace:
            if not ch.isalnum() and ch != "_":
                return False
        if not overwrite and safe_key:
            return False
        return True
'''
    target_file = _create_high_fixture(
        temp_dir, "cache_base.py", code, "BaseCacheBackend", "set_entry", "h3_helpers.py", helpers, num_callers=12
    )

    instruction = (
        "In BaseCacheBackend.set_entry, if safe_ttl == 0, instead of returning False, "
        "set safe_ttl = 60 and proceed with setting the entry. "
        "Strictly preserve the method signature "
        "def set_entry(self, key: str, value: Any, ttl: int = 300, namespace: str = 'default', overwrite: bool = True) -> bool: "
        "and class structure so dependent cache stores do not break."
    )

    def verify_h3(namespace: dict[str, Any]) -> bool:
        cls = namespace.get("BaseCacheBackend")
        if not isinstance(cls, type):
            return False
        cache = cls()
        res_zero = cache.set_entry("session_123", {"user": "bob"}, ttl=0)
        res_normal = cache.set_entry("session_456", {"user": "alice"}, ttl=120)
        return res_zero is True and res_normal is True

    return {
        "task_id": "H3_cache_backend",
        "tier": "HIGH",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "set_entry",
        "target_node_name": "func:cache_base.BaseCacheBackend.set_entry",
        "verifier": verify_h3,
    }


def setup_h4(temp_dir: Path) -> dict[str, Any]:
    """Setup Task H4: config_resolver (Base config resolver + 12 service consumers)."""
    helpers = '''def normalize_section(sec: str) -> str:
    return sec.lower().strip()

def validate_key(k: str) -> bool:
    return len(k.strip()) > 0
'''
    code = '''from typing import Any
from h4_helpers import normalize_section, validate_key

class ConfigResolver:
    def resolve_key(self, key: str, section: str, default: Any = None, strict: bool = False, cache_result: bool = True) -> Any:
        """Resolve configuration key from specified section with fallback and loops."""
        if not validate_key(key):
            return default
        sec_name = normalize_section(section)
        # Buggy prefix handling: returns default if key starts with "env:"
        if key.startswith("env:"):
            return default
        elif key.startswith("sys:"):
            return key[4:].lower()
        for prefix in ("override:", "temp:"):
            if key.startswith(prefix):
                return key[len(prefix):]
        if strict and not sec_name:
            return default
        return f"{sec_name}:{key}"
'''
    target_file = _create_high_fixture(
        temp_dir, "resolver.py", code, "ConfigResolver", "resolve_key", "h4_helpers.py", helpers, num_callers=12
    )

    instruction = (
        "In ConfigResolver.resolve_key, update prefix handling: if key.startswith('env:'), "
        "strip the prefix and return key[4:].upper() instead of returning default. "
        "Strictly preserve the method signature "
        "def resolve_key(self, key: str, section: str, default: Any = None, strict: bool = False, cache_result: bool = True) -> Any: "
        "and class structure so dependent consumers do not break."
    )

    def verify_h4(namespace: dict[str, Any]) -> bool:
        cls = namespace.get("ConfigResolver")
        if not isinstance(cls, type):
            return False
        resolver = cls()
        res_env = resolver.resolve_key("env:api_token", "auth")
        res_normal = resolver.resolve_key("timeout", "database")
        return res_env == "API_TOKEN" and res_normal == "database:timeout"

    return {
        "task_id": "H4_config_resolver",
        "tier": "HIGH",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "resolve_key",
        "target_node_name": "func:resolver.ConfigResolver.resolve_key",
        "verifier": verify_h4,
    }


def setup_h5(temp_dir: Path) -> dict[str, Any]:
    """Setup Task H5: auth_authorizer (Base token authorizer + 12 route callers)."""
    helpers = '''def decode_token(t: str) -> dict:
    if "admin" in t:
        return {"role": "superadmin", "valid": True}
    return {"role": "user", "valid": True}

def check_expiry(t: str) -> bool:
    return len(t) > 5
'''
    code = '''from h5_helpers import decode_token, check_expiry

class BaseAuthorizer:
    def authorize(self, token: str, required_role: str, allow_admin: bool = True, audit_log: bool = False, max_age: int = 3600) -> bool:
        """Authorize token against required role with admin bypass and scopes."""
        if not check_expiry(token) or max_age <= 0:
            return False
        claims = decode_token(token)
        if not claims.get("valid", False):
            return False
        user_role = claims.get("role", "")
        # Buggy bypass: ignores allow_admin parameter
        if user_role == required_role:
            return True
        for role_scope in ("superuser", "root"):
            if user_role == role_scope and allow_admin:
                return True
        return False
'''
    target_file = _create_high_fixture(
        temp_dir, "auth_base.py", code, "BaseAuthorizer", "authorize", "h5_helpers.py", helpers, num_callers=12
    )

    instruction = (
        "In BaseAuthorizer.authorize, add admin bypass: if allow_admin is True and user_role == 'superadmin', "
        "return True immediately. Otherwise, return user_role == required_role. "
        "Strictly preserve the method signature "
        "def authorize(self, token: str, required_role: str, allow_admin: bool = True, audit_log: bool = False, max_age: int = 3600) -> bool: "
        "and class structure so dependent routes do not break."
    )

    def verify_h5(namespace: dict[str, Any]) -> bool:
        cls = namespace.get("BaseAuthorizer")
        if not isinstance(cls, type):
            return False
        auth = cls()
        res_admin = auth.authorize("admin_token_xyz", required_role="editor", allow_admin=True)
        res_user = auth.authorize("user_token_abc", required_role="user", allow_admin=False)
        res_deny = auth.authorize("user_token_abc", required_role="admin", allow_admin=False)
        return res_admin is True and res_user is True and res_deny is False

    return {
        "task_id": "H5_auth_authorizer",
        "tier": "HIGH",
        "code": code,
        "instruction": instruction,
        "repo_path": temp_dir,
        "target_file": target_file,
        "symbol_name": "authorize",
        "target_node_name": "func:auth_base.BaseAuthorizer.authorize",
        "verifier": verify_h5,
    }


TASK_REGISTRY_PILOT_B: dict[str, Callable[[Path], dict[str, Any]]] = {
    # 5 LOW Tasks
    "L1_math_power": setup_l1,
    "L2_format_log": setup_l2,
    "L3_count_vowels": setup_l3,
    "L4_celsius_to_fahr": setup_l4,
    "L5_clamp_range": setup_l5,
    # 5 MEDIUM Tasks
    "M1_filter_and_scale": setup_m1,
    "M2_paginate_records": setup_m2,
    "M3_parse_query_params": setup_m3,
    "M4_merge_sorted_intervals": setup_m4,
    "M5_compute_score_matrix": setup_m5,
    # 5 HIGH Tasks
    "H1_base_transformer": setup_h1,
    "H2_event_dispatcher": setup_h2,
    "H3_cache_backend": setup_h3,
    "H4_config_resolver": setup_h4,
    "H5_auth_authorizer": setup_h5,
}

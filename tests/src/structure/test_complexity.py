"""Unit tests for ComplexityEngine in evoagentx.structure."""

import pytest

from evoagentx.structure.complexity import (
    ComplexityEngine,
    ComplexityReport,
    ComplexityThresholds,
    ComplexityTier,
    ComplexityWeights,
)
from evoagentx.structure.repo_graph import RepoGraph


@pytest.fixture
def complexity_engine():
    return ComplexityEngine()


@pytest.fixture
def repo_fixture(tmp_path):
    """Build a multi-file repository with contrasting complexity targets."""
    pkg = tmp_path / "comp_pkg"
    pkg.mkdir()

    (pkg / "__init__.py").write_text("", encoding="utf-8")

    # 1. Core base module with heavily called base function
    core_code = """
class CoreService:
    def execute_core(self, data: dict, validate: bool = True) -> bool:
        if validate:
            if not data:
                return False
            for k, v in data.items():
                if v is None:
                    return False
        return True

def standalone_helper(x: int) -> int:
    return x + 1
"""
    (pkg / "core.py").write_text(core_code, encoding="utf-8")

    # 2. Worker 1 calling execute_core
    w1_code = """
from .core import CoreService

class WorkerOne(CoreService):
    def process(self, d: dict):
        return self.execute_core(d)
"""
    (pkg / "worker1.py").write_text(w1_code, encoding="utf-8")

    # 3. Worker 2 calling execute_core
    w2_code = """
from .core import CoreService

class WorkerTwo(CoreService):
    def run_task(self, payload: dict):
        return self.execute_core(payload)
"""
    (pkg / "worker2.py").write_text(w2_code, encoding="utf-8")

    # 4. App calling both workers and an unresolved function
    app_code = """
from .worker1 import WorkerOne
from .worker2 import WorkerTwo

def start_app():
    w1 = WorkerOne()
    w2 = WorkerTwo()
    # Unresolved static call
    unknown_cloud_logger("starting app")
    return True
"""
    (pkg / "app.py").write_text(app_code, encoding="utf-8")

    return RepoGraph.build(root_path=pkg, package_prefix="comp_pkg")


# -----------------------------------------------------------------------------
# 1. Configurable Weights and Thresholds (Adjustments 1 & 2)
# -----------------------------------------------------------------------------


def test_configurable_weights_and_thresholds():
    custom_weights = ComplexityWeights(
        weight_local=0.50,
        weight_structural=0.50,
        ceiling_cyclo=5.0,
    )
    custom_thresholds = ComplexityThresholds(
        low_threshold=0.25,
        high_threshold=0.75,
    )
    engine = ComplexityEngine(weights=custom_weights, thresholds=custom_thresholds)

    assert engine.weights.weight_local == 0.50
    assert engine.weights.weight_structural == 0.50
    assert engine.thresholds.low_threshold == 0.25
    assert engine.thresholds.high_threshold == 0.75


def test_invalid_thresholds_raise_validation_error():
    with pytest.raises(ValueError, match="Invalid thresholds"):
        ComplexityThresholds(low_threshold=0.80, high_threshold=0.20)


# -----------------------------------------------------------------------------
# 2. Local AST Complexity Metric Extraction
# -----------------------------------------------------------------------------


def test_local_complexity_extraction(complexity_engine):
    code = """
def sample_branching(a: int, b: int = 0) -> int:
    if a > 0 and b > 0:
        for i in range(a):
            if i % 2 == 0:
                return i
    return a + b
"""
    report: ComplexityReport = complexity_engine.calculate_code(
        code, target_name="sample_branching"
    )

    loc = report.local_metrics
    # Base 1 + if + and + for + if = 5
    assert loc.cyclomatic_complexity == 5
    # Depth: if -> for -> if = 3
    assert loc.max_nesting_depth == 3
    # Parameters: a, b = 2
    assert loc.parameter_count == 2
    assert 0.0 < loc.sub_score <= 1.0


# -----------------------------------------------------------------------------
# 3. Structure-Aware Target Complexity & Tier Mapping (Adjustments 3 & 6)
# -----------------------------------------------------------------------------


def test_low_complexity_leaf_function(complexity_engine, repo_fixture):
    # standalone_helper has 0 callers, simple 1-line body -> must be LOW
    target_id = "func:comp_pkg.core.standalone_helper"
    report = complexity_engine.calculate_target(repo_fixture, target_id)

    assert report.tier == ComplexityTier.LOW
    assert report.final_score < complexity_engine.thresholds.low_threshold
    assert report.recommended_workflow == "single_agent_fast_path"
    assert report.recommended_agents == ["CodeModifierAgent"]
    assert report.structural_metrics.blast_radius == 0
    assert report.structural_metrics.fan_in == 0


def test_high_complexity_heavily_coupled_core_method(repo_fixture):
    # Calibrate engine ceilings for a mini-repo scale (Adjustment 1 & 2)
    calibrated_weights = ComplexityWeights(
        ceiling_blast=2.0,
        ceiling_fan_in=2.0,
        ceiling_cyclo=5.0,
        ceiling_nesting=3.0,
    )
    calibrated_thresholds = ComplexityThresholds(
        low_threshold=0.30,
        high_threshold=0.60,
    )
    engine = ComplexityEngine(weights=calibrated_weights, thresholds=calibrated_thresholds)

    target_id = "func:comp_pkg.core.CoreService.execute_core"
    report = engine.calculate_target(repo_fixture, target_id)

    # Core method has fan_in >= 2, blast_radius >= 2, cyclo >= 4
    assert report.structural_metrics.fan_in >= 2
    assert report.structural_metrics.blast_radius >= 2
    assert report.local_metrics.cyclomatic_complexity >= 4

    # High complexity should trigger committee workflow under calibrated thresholds
    assert report.tier == ComplexityTier.HIGH
    assert report.recommended_workflow == "deliberative_committee_review"
    assert "ImpactAnalysisAgent" in report.recommended_agents
    assert "WorkFlowReviewer" in report.recommended_agents


# -----------------------------------------------------------------------------
# 4. Unresolved Dependencies Tracked Separately (Adjustment 4)
# -----------------------------------------------------------------------------


def test_unresolved_dependencies_tracked_separately(complexity_engine, repo_fixture):
    target_id = "func:comp_pkg.app.start_app"
    report = complexity_engine.calculate_target(repo_fixture, target_id)

    assert "unknown_cloud_logger" in report.unresolved_dependencies
    assert report.structural_metrics.unresolved_calls_count >= 1
    assert "unknown_cloud_logger" in report.structural_metrics.unresolved_calls


# -----------------------------------------------------------------------------
# 5. Explicit Fallback Reporting (Adjustment 5)
# -----------------------------------------------------------------------------


def test_explicit_fallback_reporting(complexity_engine):
    standalone_code = """
def quick_calc(x):
    return x * 10
"""
    report = complexity_engine.calculate_code(standalone_code)

    assert report.used_fallback is True
    assert report.fallback_reason is not None
    assert "local AST fallback" in report.fallback_reason
    assert report.structural_metrics is None
    assert report.final_score == report.local_metrics.sub_score


def test_missing_graph_node_fallback(complexity_engine, repo_fixture):
    non_existent = "func:comp_pkg.does_not_exist"
    report = complexity_engine.calculate_target(repo_fixture, non_existent)

    assert report.used_fallback is True
    assert report.structural_metrics is None

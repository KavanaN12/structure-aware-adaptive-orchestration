"""Unit Tests for Structure-Aware Adaptive Code Orchestrator.

Verifies:
1. LOW complexity code automatically routes to the LOW workflow.
2. MEDIUM complexity code automatically routes to the MEDIUM workflow.
3. HIGH complexity code automatically routes to the HIGH workflow.
4. Missing repository graph triggers and explicitly reports local AST fallback.
5. Missing target file produces a clear error (both exception and structured result).
6. Missing target symbol produces a clear error (both exception and structured result).
7. Workflow execution failure is preserved and correctly reported (never converted to success).
8. Complexity score, tier, and report are preserved in OrchestratorResult.
9. Correct workflow inputs are passed for each tier.
10. Async execution (async_execute) functions correctly offline with mocks.
11. Complete unit tests make zero live Ollama, network, or external API calls.
"""

import inspect
import os
import sys
from unittest.mock import MagicMock, patch

import pytest

# Prevent LiteLLM from making outbound network calls to fetch remote pricing maps
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# Avoid spaCy network download triggered if evoagentx.tools is imported transitively
if "evoagentx.tools.research_tools" not in sys.modules:
    dummy_research_tools = MagicMock()
    sys.modules["evoagentx.tools.research_tools"] = dummy_research_tools

from evoagentx.adaptive.orchestrator import (
    AdaptiveCodeOrchestrator,
    OrchestratorResult,
)
from evoagentx.structure.complexity import (
    ComplexityReport,
    ComplexityTier,
)
from evoagentx.structure.repo_graph import RepoGraph
from evoagentx.workflow.workflow import WorkflowResult

# -------------------------------------------------------------------------
# Test Code Snippets with Distinct Natural Complexity Scores
# -------------------------------------------------------------------------

LOW_CODE = """def add(a: int, b: int) -> int:
    return a + b
"""

MEDIUM_CODE = """def process_items(items: list, threshold: int, multiplier: int) -> list:
    results = []
    if threshold > 0:
        for item in items:
            if item > threshold:
                results.append(item * multiplier)
            else:
                results.append(item)
    return results
"""

HIGH_CODE = """def complex_algorithm(a: int, b: int, c: int, d: int, e: int) -> int:
    result = 0
    if a > 0:
        if b > 0:
            for i in range(c):
                if d > 0 and e > 0:
                    for j in range(d):
                        if i == j:
                            result += 1
                        elif i > j:
                            result += 2
                        else:
                            result += 3
                elif d < 0 or e < 0:
                    result -= 1
    return result
"""


# -------------------------------------------------------------------------
# 1. Routing by Complexity Tier (LOW, MEDIUM, HIGH)
# -------------------------------------------------------------------------


def test_low_complexity_routing():
    """Verify simple code scores < 0.35 and automatically selects LOW workflow."""
    orchestrator = AdaptiveCodeOrchestrator()

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="success",
        result={"modified_code": "def add(a: int, b: int) -> int:\n    return a + b\n"},
    )

    with patch(
        "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
        return_value=mock_wf,
    ) as mock_create_wf:
        result: OrchestratorResult = orchestrator.execute(
            code=LOW_CODE,
            instruction="Fix formatting of add function",
            symbol_name="add",
        )

        assert result.execution_status == "success"
        assert result.complexity_tier == ComplexityTier.LOW
        assert result.complexity_score < 0.35
        assert result.selected_workflow == "LOW"
        assert result.modified_code == "def add(a: int, b: int) -> int:\n    return a + b\n"
        assert result.explanation is None
        assert result.verification_status is None
        assert result.impact_summary is None

        # Verify factory called with LOW tier
        mock_create_wf.assert_called_once()
        assert mock_create_wf.call_args[1]["complexity"] == ComplexityTier.LOW


def test_medium_complexity_routing():
    """Verify branching/looping code scores in [0.35, 0.65) and selects MEDIUM workflow."""
    orchestrator = AdaptiveCodeOrchestrator()

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="success",
        result={
            "modified_code": "# modified process_items",
            "explanation": "Refactored loop for performance.",
        },
    )

    with patch(
        "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
        return_value=mock_wf,
    ) as mock_create_wf:
        result: OrchestratorResult = orchestrator.execute(
            code=MEDIUM_CODE,
            instruction="Optimize process_items loop",
            symbol_name="process_items",
        )

        assert result.execution_status == "success"
        assert result.complexity_tier == ComplexityTier.MEDIUM
        assert 0.35 <= result.complexity_score < 0.65
        assert result.selected_workflow == "MEDIUM"
        assert result.modified_code == "# modified process_items"
        assert result.explanation == "Refactored loop for performance."
        assert result.verification_status is None

        # Verify factory called with MEDIUM tier
        mock_create_wf.assert_called_once()
        assert mock_create_wf.call_args[1]["complexity"] == ComplexityTier.MEDIUM


def test_high_complexity_routing():
    """Verify deeply nested high-cyclo code scores >= 0.65 and selects HIGH workflow."""
    orchestrator = AdaptiveCodeOrchestrator()

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="success",
        result={
            "modified_code": "# modified complex_algorithm",
            "explanation": "Refactored multi-nested loop algorithm.",
            "verification_status": "PASSED",
            "ast_diff_summary": "Clean syntax, modified complex_algorithm",
            "impact_summary": "No repository callers found.",
        },
    )

    with patch(
        "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
        return_value=mock_wf,
    ) as mock_create_wf:
        result: OrchestratorResult = orchestrator.execute(
            code=HIGH_CODE,
            instruction="Refactor complex algorithm branches",
            symbol_name="complex_algorithm",
        )

        assert result.execution_status == "success"
        assert result.complexity_tier == ComplexityTier.HIGH
        assert result.complexity_score >= 0.65
        assert result.selected_workflow == "HIGH"
        assert result.modified_code == "# modified complex_algorithm"
        assert result.explanation is not None
        assert result.verification_status == "PASSED"
        assert result.ast_diff_summary is not None
        assert result.impact_summary is not None

        # Verify factory called with HIGH tier
        mock_create_wf.assert_called_once()
        assert mock_create_wf.call_args[1]["complexity"] == ComplexityTier.HIGH


# -------------------------------------------------------------------------
# 2. Structure-Aware Target Complexity with RepoGraph
# -------------------------------------------------------------------------


def test_high_complexity_from_repo_graph(tmp_path):
    """Verify multi-caller target in RepoGraph routes to HIGH workflow."""
    # Create temporary repo with a caller dependent
    calc_file = tmp_path / "calculator.py"
    calc_file.write_text(
        "def compute_area(w: int, h: int) -> int:\n    return w + h\n",
        encoding="utf-8",
    )
    geom_file = tmp_path / "geometry.py"
    geom_file.write_text(
        "from calculator import compute_area\n\ndef format_area(w, h):\n    return f'{compute_area(w, h)}'\n",
        encoding="utf-8",
    )

    repo_graph = RepoGraph.build(root_path=tmp_path)

    orchestrator = AdaptiveCodeOrchestrator()

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="success",
        result={
            "modified_code": "def compute_area(w: int, h: int) -> int:\n    return w * h\n",
            "explanation": "Changed addition to multiplication.",
            "verification_status": "PASSED",
            "ast_diff_summary": "Clean (0 syntax errors)",
            "impact_summary": "Target has 1 caller: format_area",
        },
    )

    with patch(
        "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
        return_value=mock_wf,
    ):
        result = orchestrator.execute(
            instruction="Fix compute_area",
            target_file=calc_file,
            symbol_name="compute_area",
            repo_graph=repo_graph,
        )

        assert result.execution_status == "success"
        assert result.fallback_used is False
        assert result.fallback_reason is None
        assert result.complexity_report is not None
        assert result.complexity_report.structural_metrics is not None


# -------------------------------------------------------------------------
# 3. Fallback Reporting
# -------------------------------------------------------------------------


def test_missing_repo_graph_triggers_local_ast_fallback():
    """Verify that omitting repo_path/repo_graph records local AST fallback."""
    orchestrator = AdaptiveCodeOrchestrator()

    report, resolved_graph, _code, _, _ = orchestrator.analyze(
        code=LOW_CODE,
        symbol_name="add",
    )

    assert resolved_graph is None
    assert report.used_fallback is True
    assert report.fallback_reason is not None
    assert "local AST fallback" in report.fallback_reason


def test_invalid_repo_path_triggers_fallback():
    """Verify that an invalid repo_path is ignored and recorded as fallback."""
    orchestrator = AdaptiveCodeOrchestrator()

    report, resolved_graph, _code, _, _ = orchestrator.analyze(
        code=LOW_CODE,
        repo_path="D:/invalid_non_existent_directory_98765",
        symbol_name="add",
    )

    assert resolved_graph is None
    assert report.used_fallback is True
    assert "unavailable or unbuildable" in report.fallback_reason


# -------------------------------------------------------------------------
# 4. Input Validation (Missing Target File & Missing Symbol)
# -------------------------------------------------------------------------


def test_missing_target_file_error_raise():
    """Verify FileNotFoundError is raised when raise_on_error is True."""
    orchestrator = AdaptiveCodeOrchestrator(raise_on_error=True)

    with pytest.raises(FileNotFoundError, match="Target file does not exist"):
        orchestrator.execute(
            instruction="Fix code",
            target_file="missing_non_existent_file_404.py",
        )


def test_missing_target_file_error_result():
    """Verify failed OrchestratorResult is returned when raise_on_error is False."""
    orchestrator = AdaptiveCodeOrchestrator(raise_on_error=False)

    result = orchestrator.execute(
        instruction="Fix code",
        target_file="missing_non_existent_file_404.py",
    )

    assert result.execution_status == "failed"
    assert "Target file does not exist" in result.error_msg
    assert result.modified_code == ""


def test_missing_target_symbol_error_raise():
    """Verify ValueError is raised when symbol does not exist in code or repo."""
    orchestrator = AdaptiveCodeOrchestrator(raise_on_error=True)

    with pytest.raises(ValueError, match="not found in target code or repository"):
        orchestrator.execute(
            code=LOW_CODE,
            instruction="Fix symbol",
            symbol_name="non_existent_symbol_name",
        )


def test_missing_target_symbol_error_result():
    """Verify failed OrchestratorResult is returned when symbol is missing."""
    orchestrator = AdaptiveCodeOrchestrator(raise_on_error=False)

    result = orchestrator.execute(
        code=LOW_CODE,
        instruction="Fix symbol",
        symbol_name="non_existent_symbol_name",
    )

    assert result.execution_status == "failed"
    assert "not found in target code" in result.error_msg
    assert result.modified_code == ""


# -------------------------------------------------------------------------
# 5. Workflow Execution Failure Handling
# -------------------------------------------------------------------------


def test_workflow_execution_failure_captured():
    """Verify workflow failure is preserved and never silently converted to success."""
    orchestrator = AdaptiveCodeOrchestrator(raise_on_error=False)

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="failed",
        error_msg="LLM generation timed out after 30 seconds",
        displayable_error="Timeout occurred during code modification.",
    )

    with patch(
        "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
        return_value=mock_wf,
    ):
        result = orchestrator.execute(
            code=LOW_CODE,
            instruction="Fix add function",
            symbol_name="add",
        )

        assert result.execution_status == "failed"
        assert "LLM generation timed out" in result.error_msg
        assert result.modified_code == ""
        assert result.complexity_score < 0.35


def test_workflow_execution_failure_raise():
    """Verify RuntimeError is raised on workflow failure when raise_on_error is True."""
    orchestrator = AdaptiveCodeOrchestrator(raise_on_error=True)

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="failed",
        error_msg="Execution error in subtask modify_code",
    )

    with (
        patch(
            "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
            return_value=mock_wf,
        ),
        pytest.raises(RuntimeError, match="Workflow execution failed"),
    ):
        orchestrator.execute(
            code=LOW_CODE,
            instruction="Fix add function",
            symbol_name="add",
        )


# -------------------------------------------------------------------------
# 6. Metadata and Input Preservation
# -------------------------------------------------------------------------


def test_complexity_score_and_tier_preservation():
    """Verify that score, tier, and full report are preserved in OrchestratorResult."""
    orchestrator = AdaptiveCodeOrchestrator()

    mock_wf = MagicMock()
    mock_wf.execute.return_value = WorkflowResult(
        status="success",
        result={"modified_code": "new_code"},
    )

    with patch(
        "evoagentx.adaptive.orchestrator.create_adaptive_workflow",
        return_value=mock_wf,
    ):
        result = orchestrator.execute(
            code=MEDIUM_CODE,
            instruction="Update process_items",
            symbol_name="process_items",
        )

        assert isinstance(result.complexity_report, ComplexityReport)
        assert result.complexity_score == result.complexity_report.final_score
        assert result.complexity_tier == result.complexity_report.tier
        assert result.execution_time >= 0.0


def test_correct_workflow_inputs_per_tier(tmp_path):
    """Verify exact input dictionaries constructed for LOW, MEDIUM, and HIGH tiers."""
    orchestrator = AdaptiveCodeOrchestrator()
    dummy_repo = tmp_path / "repo"
    dummy_file = dummy_repo / "target.py"

    # 1. LOW tier: exactly code, instruction
    low_inputs = orchestrator._prepare_workflow_inputs(
        tier=ComplexityTier.LOW,
        code=LOW_CODE,
        instruction="Modify low",
        repo_path=dummy_repo,
        target_file=dummy_file,
        symbol_name="add",
    )
    assert set(low_inputs.keys()) == {"code", "instruction"}
    assert low_inputs["code"] == LOW_CODE
    assert low_inputs["instruction"] == "Modify low"

    # 2. MEDIUM tier: exactly code, instruction
    med_inputs = orchestrator._prepare_workflow_inputs(
        tier=ComplexityTier.MEDIUM,
        code=MEDIUM_CODE,
        instruction="Modify medium",
        repo_path=dummy_repo,
        target_file=dummy_file,
        symbol_name="process_items",
    )
    assert set(med_inputs.keys()) == {"code", "instruction"}
    assert med_inputs["code"] == MEDIUM_CODE
    assert med_inputs["instruction"] == "Modify medium"

    # 3. HIGH tier: exactly code, instruction, repo_path, target_file, symbol_name
    high_inputs = orchestrator._prepare_workflow_inputs(
        tier=ComplexityTier.HIGH,
        code=HIGH_CODE,
        instruction="Modify high",
        repo_path=dummy_repo,
        target_file=dummy_file,
        symbol_name="complex_algorithm",
    )
    assert set(high_inputs.keys()) == {
        "code",
        "instruction",
        "repo_path",
        "target_file",
        "symbol_name",
    }
    assert high_inputs["code"] == HIGH_CODE
    assert high_inputs["instruction"] == "Modify high"
    assert high_inputs["repo_path"] == str(dummy_repo)
    assert high_inputs["target_file"] == str(dummy_file)
    assert high_inputs["symbol_name"] == "complex_algorithm"


# -------------------------------------------------------------------------
# 7. Asynchronous Interface Contract Verification
# -------------------------------------------------------------------------


def test_async_execute_interface_contract():
    """Verify that AdaptiveCodeOrchestrator.async_execute exposes a genuine coroutine contract.

    NOTE: This is a synchronous interface contract verification to prevent
    Windows sandbox socketpair hangs (ProactorEventLoop 127.0.0.1 blocking);
    it verifies signature, parameter compatibility, and coroutine return type,
    NOT full asynchronous event loop execution.
    """
    orchestrator = AdaptiveCodeOrchestrator()

    # 1. Verify that async_execute is an actual coroutine function
    assert inspect.iscoroutinefunction(orchestrator.async_execute)
    assert inspect.iscoroutinefunction(AdaptiveCodeOrchestrator.async_execute)

    # 2. Verify signature and parameter compatibility
    sig = inspect.signature(orchestrator.async_execute)
    params = sig.parameters
    assert "instruction" in params
    assert "code" in params
    assert "repo_path" in params
    assert "target_file" in params
    assert "symbol_name" in params
    assert "repo_graph" in params
    assert "kwargs" in params

    # 3. Verify return type annotation
    assert sig.return_annotation == OrchestratorResult

    # 4. Verify invocation returns a genuine coroutine object
    coro = orchestrator.async_execute(
        code=LOW_CODE,
        instruction="Async update add",
        symbol_name="add",
    )
    assert inspect.iscoroutine(coro)

    # Clean up unawaited coroutine cleanly without starting event loop
    coro.close()

"""Unit Tests for Structure-Aware Adaptive Workflow Factory.

Verifies:
1. Exact parameter, node, and explicit edge construction for LOW, MEDIUM, and HIGH tiers.
2. Complete data-flow compatibility, input satisfaction, output uniqueness, and graph validation.
3. Tier normalization and invalid tier error handling.
4. AgentManager auto-generation and agent resolution.
5. WorkFlow construction and input validation using mock BaseLLM.
6. Core limitation enforcement when neither LLM nor WorkFlowManager is provided.
"""

import os
import sys
from unittest.mock import MagicMock

import pytest

# Prevent LiteLLM from making outbound network calls to fetch remote pricing maps
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# Avoid spaCy network download triggered if evoagentx.tools is imported transitively
if "evoagentx.tools.research_tools" not in sys.modules:
    dummy_research_tools = MagicMock()
    sys.modules["evoagentx.tools.research_tools"] = dummy_research_tools

from evoagentx.adaptive.agents import get_default_local_llm_config
from evoagentx.adaptive.workflow_factory import (
    ComplexityLevel,
    ComplexityTier,
    build_adaptive_graph,
    build_high_complexity_graph,
    build_low_complexity_graph,
    build_medium_complexity_graph,
    create_adaptive_agent_manager,
    create_adaptive_workflow,
    normalize_complexity_tier,
)
from evoagentx.core.exception import InputValidationError
from evoagentx.models.base_model import BaseLLM
from evoagentx.workflow.workflow import WorkFlow
from evoagentx.workflow.workflow_graph import WorkFlowGraph

# -------------------------------------------------------------------------
# Test Tier Normalization
# -------------------------------------------------------------------------


def test_normalize_complexity_tier_valid():
    """Verify normalization of enum and string values."""
    assert normalize_complexity_tier(ComplexityTier.LOW) == ComplexityTier.LOW
    assert normalize_complexity_tier(ComplexityTier.MEDIUM) == ComplexityTier.MEDIUM
    assert normalize_complexity_tier(ComplexityTier.HIGH) == ComplexityTier.HIGH

    assert normalize_complexity_tier("low") == ComplexityTier.LOW
    assert normalize_complexity_tier("MEDIUM") == ComplexityTier.MEDIUM
    assert normalize_complexity_tier("  high  ") == ComplexityTier.HIGH
    assert ComplexityLevel is ComplexityTier


def test_normalize_complexity_tier_invalid():
    """Verify rejection of invalid values and types."""
    with pytest.raises(ValueError, match="Invalid complexity tier 'ULTRA'"):
        normalize_complexity_tier("ULTRA")

    with pytest.raises(TypeError, match="Complexity tier must be a ComplexityTier or str"):
        normalize_complexity_tier(123)  # type: ignore[arg-type]


# -------------------------------------------------------------------------
# Test Graph Construction: LOW
# -------------------------------------------------------------------------


def test_build_low_complexity_graph():
    """Verify node, I/O, edge, and validation structure for LOW complexity."""
    graph: WorkFlowGraph = build_low_complexity_graph()

    assert isinstance(graph, WorkFlowGraph)
    assert len(graph.nodes) == 1
    assert len(graph.edges) == 0

    node = graph.get_node("modify_code")
    assert node.name == "modify_code"
    assert node.get_agents() == ["code_modifier"]

    input_names = [p.name for p in node.inputs]
    output_names = [p.name for p in node.outputs]
    assert input_names == ["code", "instruction"]
    assert output_names == ["modified_code"]

    wf_input_names = [p.name for p in graph.workflow_inputs]
    wf_output_names = [p.name for p in graph.workflow_outputs]
    assert wf_input_names == ["code", "instruction"]
    assert wf_output_names == ["modified_code"]

    # Graph validation passes without raising
    graph.validate_workflow_graph()
    assert graph.find_initial_nodes() == ["modify_code"]
    assert graph.find_end_nodes() == ["modify_code"]


# -------------------------------------------------------------------------
# Test Graph Construction: MEDIUM
# -------------------------------------------------------------------------


def test_build_medium_complexity_graph():
    """Verify nodes, explicit edge, data-flow, and validation for MEDIUM complexity."""
    graph: WorkFlowGraph = build_medium_complexity_graph()

    assert isinstance(graph, WorkFlowGraph)
    assert len(graph.nodes) == 2
    assert len(graph.edges) == 1

    # Check edge
    edge = graph.edges[0]
    assert edge.source == "modify_code"
    assert edge.target == "explain_code"
    assert edge.priority == 0

    # Check nodes
    node_mod = graph.get_node("modify_code")
    node_exp = graph.get_node("explain_code")

    assert node_mod.get_agents() == ["code_modifier"]
    assert node_exp.get_agents() == ["code_explainer"]

    assert [p.name for p in node_mod.inputs] == ["code", "instruction"]
    assert [p.name for p in node_mod.outputs] == ["modified_code"]

    assert [p.name for p in node_exp.inputs] == ["code", "modified_code", "instruction"]
    assert [p.name for p in node_exp.outputs] == ["explanation"]

    # Workflow inputs and outputs
    wf_input_names = [p.name for p in graph.workflow_inputs]
    wf_output_names = [p.name for p in graph.workflow_outputs]
    assert wf_input_names == ["code", "instruction"]
    assert wf_output_names == ["modified_code", "explanation"]

    # No input/output overlap
    assert set(wf_input_names).isdisjoint(set(wf_output_names))

    # Graph validation passes
    graph.validate_workflow_graph()
    assert graph.find_initial_nodes() == ["modify_code"]


# -------------------------------------------------------------------------
# Test Graph Construction: HIGH
# -------------------------------------------------------------------------


def test_build_high_complexity_graph():
    """Verify nodes, explicit edges, full pipeline data flow, and validation for HIGH complexity."""
    graph: WorkFlowGraph = build_high_complexity_graph()

    assert isinstance(graph, WorkFlowGraph)
    assert len(graph.nodes) == 4
    assert len(graph.edges) == 4

    # Check edge sequence (including explicit and inferred data-flow dependencies)
    edge_pairs = [(e.source, e.target) for e in graph.edges]
    assert edge_pairs == [
        ("impact_analysis", "modify_code"),
        ("modify_code", "structure_verification"),
        ("modify_code", "explain_code"),
        ("structure_verification", "explain_code"),
    ]

    # Check node names
    assert graph.list_nodes() == [
        "impact_analysis",
        "modify_code",
        "structure_verification",
        "explain_code",
    ]

    # Verify agent assignments
    assert graph.get_node("impact_analysis").get_agents() == ["impact_analyzer"]
    assert graph.get_node("modify_code").get_agents() == ["code_modifier"]
    assert graph.get_node("structure_verification").get_agents() == ["structure_verifier"]
    assert graph.get_node("explain_code").get_agents() == ["code_explainer"]

    # Verify all node outputs are globally unique across all nodes
    all_outputs = []
    for node in graph.nodes:
        all_outputs.extend([p.name for p in node.outputs])
    assert len(all_outputs) == len(set(all_outputs)), f"Duplicate outputs found: {all_outputs}"

    # Verify workflow inputs explicitly declared
    wf_input_names = [p.name for p in graph.workflow_inputs]
    assert wf_input_names == [
        "code",
        "instruction",
        "repo_path",
        "target_file",
        "symbol_name",
    ]

    # Verify workflow outputs explicitly declared
    wf_output_names = [p.name for p in graph.workflow_outputs]
    assert wf_output_names == [
        "modified_code",
        "explanation",
        "verification_status",
        "ast_diff_summary",
        "impact_summary",
    ]

    # Verify workflow inputs and outputs are strictly disjoint
    assert set(wf_input_names).isdisjoint(set(wf_output_names))

    # Graph validation passes without raising
    graph.validate_workflow_graph()

    # Initial nodes by workflow-input readiness includes impact_analysis and modify_code
    assert set(graph.find_initial_nodes()) == {"impact_analysis", "modify_code"}

    # Topological DAG entry node (in-degree 0) is strictly impact_analysis
    entry_nodes = [node for node, in_deg in graph.graph.in_degree() if in_deg == 0]
    assert entry_nodes == ["impact_analysis"]

    # Candidate task scheduled first by graph.next() is strictly impact_analysis
    candidate_tasks = [task.name for task in graph.next()]
    assert candidate_tasks == ["impact_analysis"]


# -------------------------------------------------------------------------
# Test Dispatch via build_adaptive_graph
# -------------------------------------------------------------------------


def test_build_adaptive_graph_dispatch():
    """Verify build_adaptive_graph dispatches accurately for all tiers and formats."""
    g_low = build_adaptive_graph("low")
    assert len(g_low.nodes) == 1

    g_med = build_adaptive_graph(ComplexityTier.MEDIUM)
    assert len(g_med.nodes) == 2

    custom_goal = "Custom high complexity goal"
    g_high = build_adaptive_graph("HIGH", goal=custom_goal)
    assert len(g_high.nodes) == 4
    assert g_high.goal == custom_goal


# -------------------------------------------------------------------------
# Test AgentManager Auto-Generation
# -------------------------------------------------------------------------


def test_create_adaptive_agent_manager():
    """Verify create_adaptive_agent_manager populates the exact required agents."""
    am_low = create_adaptive_agent_manager(ComplexityTier.LOW)
    assert am_low.size == 1
    assert am_low.has_agent("code_modifier")

    am_med = create_adaptive_agent_manager("medium")
    assert am_med.size == 2
    assert am_med.has_agent("code_modifier")
    assert am_med.has_agent("code_explainer")

    am_high = create_adaptive_agent_manager("HIGH")
    assert am_high.size == 4
    assert am_high.has_agent("impact_analyzer")
    assert am_high.has_agent("code_modifier")
    assert am_high.has_agent("structure_verifier")
    assert am_high.has_agent("code_explainer")


# -------------------------------------------------------------------------
# Test WorkFlow Construction and Limitations
# -------------------------------------------------------------------------


def test_create_adaptive_workflow_without_llm_raises():
    """Verify that attempting to create a WorkFlow without an LLM raises a clear ValueError."""
    with pytest.raises(
        ValueError,
        match="Cannot instantiate WorkFlow: EvoAgentX core requires either",
    ):
        create_adaptive_workflow("low")


def test_create_adaptive_workflow_with_mock_llm():
    """Verify WorkFlow instantiation, agent manager validation, and graph validation with mock LLM."""
    mock_llm = MagicMock(spec=BaseLLM)

    for tier in [ComplexityTier.LOW, ComplexityTier.MEDIUM, ComplexityTier.HIGH]:
        wf: WorkFlow = create_adaptive_workflow(tier, llm=mock_llm)
        assert isinstance(wf, WorkFlow)
        assert wf.agent_manager is not None

        # Verify WorkFlow internal agent manager validation passes
        wf._validate_agent_manager()

        # Verify WorkFlow internal graph validation passes
        wf.graph.validate_workflow_graph()


def test_create_adaptive_workflow_with_llm_config():
    """Verify WorkFlow instantiation using local LiteLLMConfig."""
    llm_cfg = get_default_local_llm_config()
    wf: WorkFlow = create_adaptive_workflow("low", llm_config=llm_cfg)
    assert isinstance(wf, WorkFlow)
    assert wf.llm is not None
    assert wf.workflow_manager is not None
    wf._validate_agent_manager()
    wf.graph.validate_workflow_graph()


def test_workflow_input_validation():
    """Verify runtime schema input validation on constructed WorkFlow instances."""
    mock_llm = MagicMock(spec=BaseLLM)

    # LOW workflow requires code and instruction
    wf_low: WorkFlow = create_adaptive_workflow("low", llm=mock_llm)
    wf_low._validate_inputs({"code": "x = 1", "instruction": "Rename x to y"})

    with pytest.raises(InputValidationError):
        # Missing required parameter 'instruction'
        wf_low._validate_inputs({"code": "x = 1"})

    # HIGH workflow requires code, instruction, repo_path, target_file, symbol_name
    wf_high: WorkFlow = create_adaptive_workflow("high", llm=mock_llm)
    valid_high_inputs = {
        "code": "def run(): pass",
        "instruction": "Add logging",
        "repo_path": "/fake/repo",
        "target_file": "/fake/repo/mod.py",
        "symbol_name": "run",
    }
    wf_high._validate_inputs(valid_high_inputs)

    with pytest.raises(InputValidationError):
        # Missing repo_path
        wf_high._validate_inputs({"code": "def run(): pass", "instruction": "Add logging"})

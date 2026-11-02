"""Structure-Aware Adaptive Workflow Factory.

Constructs and validates multi-agent workflows tailored to task complexity:
- LOW: CodeModifierAgent
- MEDIUM: CodeModifierAgent -> CodeExplainerAgent
- HIGH: ImpactAnalysisAgent -> CodeModifierAgent -> StructureVerificationAgent -> CodeExplainerAgent

Preserves strict data-flow validation, explicit edges, and parameter compatibility
with EvoAgentX core without modifying existing core files.
"""

from typing import Any

from ..agents.agent_manager import AgentManager
from ..core.base_config import Parameter
from ..models.base_model import BaseLLM
from ..models.model_configs import LLMConfig
from ..models.model_utils import create_llm_instance
from ..structure.complexity import ComplexityTier
from ..structure.repo_graph import RepoGraph
from ..workflow.workflow import WorkFlow
from ..workflow.workflow_graph import WorkFlowEdge, WorkFlowGraph, WorkFlowNode
from ..workflow.workflow_manager import WorkFlowManager
from .agents import (
    DEFAULT_EXPLAINER_INPUTS,
    DEFAULT_MODIFIER_INPUTS,
    DEFAULT_STANDALONE_EXPLAINER_INPUTS,
    DEFAULT_STANDALONE_MODIFIER_INPUTS,
    CodeExplainerAgent,
    CodeModifierAgent,
    ImpactAnalysisAgent,
    StructureVerificationAgent,
)

# Alias for compatibility with external references
ComplexityLevel = ComplexityTier


# -------------------------------------------------------------------------
# Reusable Parameter Definitions
# -------------------------------------------------------------------------

# Core code parameters
PARAM_CODE = Parameter(
    name="code",
    type="str",
    description="Original Python source code to modify.",
    required=True,
)
PARAM_INSTRUCTION = Parameter(
    name="instruction",
    type="str",
    description="Instructions describing the requested modification.",
    required=True,
)
PARAM_MODIFIED_CODE = Parameter(
    name="modified_code",
    type="str",
    description="The complete modified Python code.",
    required=True,
)
PARAM_EXPLANATION = Parameter(
    name="explanation",
    type="str",
    description="Detailed explanation of changes made and architectural rationale.",
    required=True,
)

# Impact Analysis Parameters
PARAM_REPO_PATH = Parameter(
    name="repo_path",
    type="str",
    description="Path to the repository root directory.",
    required=True,
)
PARAM_TARGET_FILE = Parameter(
    name="target_file",
    type="str",
    description="Path to the target Python file containing the symbol.",
    required=True,
)
PARAM_SYMBOL_NAME = Parameter(
    name="symbol_name",
    type="str",
    description="Name of the target function, class, or method.",
    required=True,
)
PARAM_IMPACT_SUMMARY_REQUIRED = Parameter(
    name="impact_summary",
    type="str",
    description="Human-readable summary of repository blast radius and callers.",
    required=True,
)
PARAM_IMPACT_SUMMARY_OPTIONAL = Parameter(
    name="impact_summary",
    type="str",
    description="Contextual repository impact analysis summary.",
    required=False,
)
PARAM_AFFECTED_DEPENDENTS = Parameter(
    name="affected_dependents",
    type="list",
    description="List of node IDs of direct and transitive dependents.",
    required=True,
)
PARAM_FAN_IN = Parameter(
    name="fan_in",
    type="int",
    description="Number of direct callers/dependents.",
    required=True,
)
PARAM_TRANSITIVE_COUNT = Parameter(
    name="transitive_count",
    type="int",
    description="Total count of transitive dependents (blast radius size).",
    required=True,
)
PARAM_UNRESOLVED_CALLS_COUNT = Parameter(
    name="unresolved_calls_count",
    type="int",
    description="Number of unresolved external or dynamic calls.",
    required=True,
)

# Verification Parameters
PARAM_VERIFICATION_STATUS = Parameter(
    name="verification_status",
    type="str",
    description="Verification outcome: 'PASSED' or 'FAILED'.",
    required=True,
)
PARAM_AST_DIFF_SUMMARY_REQUIRED = Parameter(
    name="ast_diff_summary",
    type="str",
    description="Summary of added, removed, and modified functions and classes.",
    required=True,
)
PARAM_AST_DIFF_SUMMARY_OPTIONAL = Parameter(
    name="ast_diff_summary",
    type="str",
    description="Deterministic AST diff structural summary.",
    required=False,
)
PARAM_SYNTAX_ERRORS = Parameter(
    name="syntax_errors",
    type="list",
    description="List of syntax errors and their positions if parsing fails.",
    required=True,
)
PARAM_IS_VALID_SYNTAX = Parameter(
    name="is_valid_syntax",
    type="bool",
    description="True if modified_code parses cleanly without syntax errors.",
    required=True,
)


# -------------------------------------------------------------------------
# Tier Normalization
# -------------------------------------------------------------------------


def normalize_complexity_tier(tier: ComplexityTier | str) -> ComplexityTier:
    """Normalize a complexity tier from an enum or string.

    Args:
        tier: ComplexityTier enum or string representation (e.g. 'low', 'HIGH').

    Returns:
        Normalized ComplexityTier enum member.

    Raises:
        TypeError: If tier is neither a ComplexityTier nor a string.
        ValueError: If tier does not match any valid ComplexityTier member.
    """
    if isinstance(tier, ComplexityTier):
        return tier
    if isinstance(tier, str):
        normalized = tier.strip().upper()
        try:
            return ComplexityTier(normalized)
        except ValueError:
            valid = [t.value for t in ComplexityTier]
            raise ValueError(
                f"Invalid complexity tier '{tier}'. Expected one of: {valid}"
            ) from None
    raise TypeError(
        f"Complexity tier must be a ComplexityTier or str, got {type(tier).__name__}"
    )


# -------------------------------------------------------------------------
# Graph Builders
# -------------------------------------------------------------------------


def build_low_complexity_graph(goal: str | None = None) -> WorkFlowGraph:
    """Build a LOW complexity workflow graph.

    Topology:
        [modify_code] (CodeModifierAgent)

    Args:
        goal: Optional custom goal description for the workflow graph.

    Returns:
        A validated WorkFlowGraph for LOW complexity code modifications.
    """
    node = WorkFlowNode(
        name="modify_code",
        description="Modify Python source code based on user instruction",
        inputs=[PARAM_CODE, PARAM_INSTRUCTION],
        outputs=[PARAM_MODIFIED_CODE],
        agents=["code_modifier"],
    )

    graph_goal = goal or "Modify code based on instructions (low complexity)"
    workflow_inputs = [PARAM_CODE, PARAM_INSTRUCTION]
    workflow_outputs = [PARAM_MODIFIED_CODE]

    return WorkFlowGraph(
        goal=graph_goal,
        nodes=[node],
        edges=[],
        workflow_inputs=workflow_inputs,
        workflow_outputs=workflow_outputs,
    )


def build_medium_complexity_graph(goal: str | None = None) -> WorkFlowGraph:
    """Build a MEDIUM complexity workflow graph.

    Topology:
        [modify_code] -> [explain_code]

    Args:
        goal: Optional custom goal description for the workflow graph.

    Returns:
        A validated WorkFlowGraph for MEDIUM complexity modifications and explanations.
    """
    node_modify = WorkFlowNode(
        name="modify_code",
        description="Modify Python source code based on user instruction",
        inputs=[PARAM_CODE, PARAM_INSTRUCTION],
        outputs=[PARAM_MODIFIED_CODE],
        agents=["code_modifier"],
    )

    node_explain = WorkFlowNode(
        name="explain_code",
        description="Explain Python code modifications based on original code and instructions",
        inputs=[PARAM_CODE, PARAM_MODIFIED_CODE, PARAM_INSTRUCTION],
        outputs=[PARAM_EXPLANATION],
        agents=["code_explainer"],
    )

    edge = WorkFlowEdge(
        source="modify_code",
        target="explain_code",
        priority=0,
    )

    graph_goal = goal or "Modify code and explain modifications (medium complexity)"
    workflow_inputs = [PARAM_CODE, PARAM_INSTRUCTION]
    workflow_outputs = [PARAM_MODIFIED_CODE, PARAM_EXPLANATION]

    return WorkFlowGraph(
        goal=graph_goal,
        nodes=[node_modify, node_explain],
        edges=[edge],
        workflow_inputs=workflow_inputs,
        workflow_outputs=workflow_outputs,
    )


def build_high_complexity_graph(goal: str | None = None) -> WorkFlowGraph:
    """Build a HIGH complexity workflow graph.

    Topology:
        [impact_analysis] -> [modify_code] -> [structure_verification] -> [explain_code]

    Args:
        goal: Optional custom goal description for the workflow graph.

    Returns:
        A validated WorkFlowGraph for HIGH complexity structure-aware modifications.
    """
    node_impact = WorkFlowNode(
        name="impact_analysis",
        description="Deterministic repository blast-radius and dependent caller analysis",
        inputs=[PARAM_REPO_PATH, PARAM_TARGET_FILE, PARAM_SYMBOL_NAME],
        outputs=[
            PARAM_IMPACT_SUMMARY_REQUIRED,
            PARAM_AFFECTED_DEPENDENTS,
            PARAM_FAN_IN,
            PARAM_TRANSITIVE_COUNT,
            PARAM_UNRESOLVED_CALLS_COUNT,
        ],
        agents=["impact_analyzer"],
    )

    node_modify = WorkFlowNode(
        name="modify_code",
        description="Modify Python source code based on instruction and repository impact context",
        inputs=[PARAM_CODE, PARAM_INSTRUCTION, PARAM_IMPACT_SUMMARY_OPTIONAL],
        outputs=[PARAM_MODIFIED_CODE],
        agents=["code_modifier"],
    )

    node_verify = WorkFlowNode(
        name="structure_verification",
        description="Deterministic AST syntax and structural diff verification",
        inputs=[PARAM_CODE, PARAM_MODIFIED_CODE],
        outputs=[
            PARAM_VERIFICATION_STATUS,
            PARAM_AST_DIFF_SUMMARY_REQUIRED,
            PARAM_SYNTAX_ERRORS,
            PARAM_IS_VALID_SYNTAX,
        ],
        agents=["structure_verifier"],
    )

    node_explain = WorkFlowNode(
        name="explain_code",
        description="Explain Python code modifications incorporating AST structural diff summary",
        inputs=[
            PARAM_CODE,
            PARAM_MODIFIED_CODE,
            PARAM_INSTRUCTION,
            PARAM_AST_DIFF_SUMMARY_OPTIONAL,
        ],
        outputs=[PARAM_EXPLANATION],
        agents=["code_explainer"],
    )

    edges = [
        WorkFlowEdge(source="impact_analysis", target="modify_code", priority=0),
        WorkFlowEdge(source="modify_code", target="structure_verification", priority=0),
        WorkFlowEdge(source="modify_code", target="explain_code", priority=0),
        WorkFlowEdge(source="structure_verification", target="explain_code", priority=0),
    ]

    graph_goal = (
        goal
        or "Structure-aware code modification, verification, and explanation (high complexity)"
    )

    workflow_inputs = [
        PARAM_CODE,
        PARAM_INSTRUCTION,
        PARAM_REPO_PATH,
        PARAM_TARGET_FILE,
        PARAM_SYMBOL_NAME,
    ]

    workflow_outputs = [
        PARAM_MODIFIED_CODE,
        PARAM_EXPLANATION,
        PARAM_VERIFICATION_STATUS,
        PARAM_AST_DIFF_SUMMARY_REQUIRED,
        PARAM_IMPACT_SUMMARY_REQUIRED,
    ]

    return WorkFlowGraph(
        goal=graph_goal,
        nodes=[node_impact, node_modify, node_verify, node_explain],
        edges=edges,
        workflow_inputs=workflow_inputs,
        workflow_outputs=workflow_outputs,
    )


def build_adaptive_graph(
    complexity: ComplexityTier | str, goal: str | None = None
) -> WorkFlowGraph:
    """Build a WorkFlowGraph matching the specified complexity tier.

    Args:
        complexity: ComplexityTier enum or string ('LOW', 'MEDIUM', 'HIGH').
        goal: Optional custom goal description for the workflow graph.

    Returns:
        WorkFlowGraph configured and validated for the given complexity tier.
    """
    tier = normalize_complexity_tier(complexity)
    if tier == ComplexityTier.LOW:
        return build_low_complexity_graph(goal=goal)
    if tier == ComplexityTier.MEDIUM:
        return build_medium_complexity_graph(goal=goal)
    return build_high_complexity_graph(goal=goal)


# -------------------------------------------------------------------------
# AgentManager Factory
# -------------------------------------------------------------------------


def create_adaptive_agent_manager(
    complexity: ComplexityTier | str,
    repo_graph: RepoGraph | None = None,
    llm_config: LLMConfig | None = None,
    **kwargs: Any,
) -> AgentManager:
    """Create an AgentManager pre-populated with required agents for the given tier.

    Args:
        complexity: ComplexityTier enum or string ('LOW', 'MEDIUM', 'HIGH').
        repo_graph: Optional pre-computed RepoGraph for ImpactAnalysisAgent.
        llm_config: Optional LLMConfig to apply to LLM-backed agents (CodeModifier, CodeExplainer).
        **kwargs: Optional keyword arguments for agent customization:
            - modifier_kwargs (dict): Forwarded to CodeModifierAgent.
            - explainer_kwargs (dict): Forwarded to CodeExplainerAgent.
            - impact_kwargs (dict): Forwarded to ImpactAnalysisAgent.
            - verifier_kwargs (dict): Forwarded to StructureVerificationAgent.

    Returns:
        AgentManager containing the agents required to satisfy the tier's workflow graph.
    """
    tier = normalize_complexity_tier(complexity)
    agents = []

    modifier_kwargs = dict(kwargs.get("modifier_kwargs", {}))
    explainer_kwargs = dict(kwargs.get("explainer_kwargs", {}))
    impact_kwargs = dict(kwargs.get("impact_kwargs", {}))
    verifier_kwargs = dict(kwargs.get("verifier_kwargs", {}))

    if llm_config is not None:
        modifier_kwargs.setdefault("llm_config", llm_config)
        explainer_kwargs.setdefault("llm_config", llm_config)

    if tier == ComplexityTier.LOW:
        modifier_kwargs.setdefault("inputs", DEFAULT_STANDALONE_MODIFIER_INPUTS)
        agents.append(CodeModifierAgent(**modifier_kwargs))
    elif tier == ComplexityTier.MEDIUM:
        modifier_kwargs.setdefault("inputs", DEFAULT_STANDALONE_MODIFIER_INPUTS)
        explainer_kwargs.setdefault("inputs", DEFAULT_STANDALONE_EXPLAINER_INPUTS)
        agents.append(CodeModifierAgent(**modifier_kwargs))
        agents.append(CodeExplainerAgent(**explainer_kwargs))
    elif tier == ComplexityTier.HIGH:
        modifier_kwargs.setdefault("inputs", DEFAULT_MODIFIER_INPUTS)
        explainer_kwargs.setdefault("inputs", DEFAULT_EXPLAINER_INPUTS)
        agents.append(
            ImpactAnalysisAgent(repo_graph=repo_graph, **impact_kwargs)
        )
        agents.append(CodeModifierAgent(**modifier_kwargs))
        agents.append(StructureVerificationAgent(**verifier_kwargs))
        agents.append(CodeExplainerAgent(**explainer_kwargs))

    return AgentManager(agents=agents)


# -------------------------------------------------------------------------
# Workflow Factory
# -------------------------------------------------------------------------


def create_adaptive_workflow(
    complexity: ComplexityTier | str,
    goal: str | None = None,
    agent_manager: AgentManager | None = None,
    llm: BaseLLM | None = None,
    llm_config: LLMConfig | None = None,
    workflow_manager: WorkFlowManager | None = None,
    repo_graph: RepoGraph | None = None,
    **kwargs: Any,
) -> WorkFlow:
    """Create a structure-aware adaptive WorkFlow for the given complexity tier.

    Core EvoAgentX Requirement:
        EvoAgentX core WorkFlow requires either 'llm' or 'workflow_manager' during
        initialization (see evoagentx.workflow.WorkFlow.init_module).
        In accordance with production integrity constraints, no dummy or mock LLM
        is injected in production code. If neither 'llm', 'llm_config', nor
        'workflow_manager' is provided, a ValueError is raised explaining this limitation.
        For graph-only construction and validation without an LLM, use
        `build_adaptive_graph(complexity)`.

    Args:
        complexity: ComplexityTier enum or string ('LOW', 'MEDIUM', 'HIGH').
        goal: Optional custom goal description for the workflow.
        agent_manager: Optional custom AgentManager; if None, one is created automatically.
        llm: Language model required by WorkFlow / WorkFlowManager.
        llm_config: Optional LLMConfig used to instantiate llm and agent models if not supplied.
        workflow_manager: Optional pre-configured WorkFlowManager.
        repo_graph: Optional pre-computed RepoGraph for ImpactAnalysisAgent.
        **kwargs: Forwarded to create_adaptive_agent_manager or WorkFlow.

    Returns:
        Instantiated and validated WorkFlow ready for execution.
    """
    tier = normalize_complexity_tier(complexity)
    graph = build_adaptive_graph(tier, goal=goal)

    if llm is None and llm_config is not None:
        llm = create_llm_instance(llm_config)

    if agent_manager is None:
        agent_manager = create_adaptive_agent_manager(
            tier, repo_graph=repo_graph, llm_config=llm_config, **kwargs
        )

    if workflow_manager is None and llm is None:
        raise ValueError(
            "Cannot instantiate WorkFlow: EvoAgentX core requires either 'llm', 'llm_config', "
            "or 'workflow_manager' during WorkFlow initialization. For graph validation "
            "without an LLM, use 'build_adaptive_graph(complexity)'."
        )

    workflow_kwargs = {
        "graph": graph,
        "agent_manager": agent_manager,
    }
    if workflow_manager is not None:
        workflow_kwargs["workflow_manager"] = workflow_manager
    if llm is not None:
        workflow_kwargs["llm"] = llm

    return WorkFlow(**workflow_kwargs)

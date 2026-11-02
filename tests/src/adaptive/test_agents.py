"""Unit tests for structure-aware adaptive agent components."""

import json
import os
import sys

import pytest

# Prevent LiteLLM from making outbound network calls to fetch remote pricing maps
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

# Prevent optional, network-dependent spaCy download in evoagentx.tools.research_tools
sys.modules.setdefault("evoagentx.tools.research_tools", None)

from evoagentx.actions.action import ActionOutput
from evoagentx.actions.customize_action import CustomizeAction
from evoagentx.adaptive.agents import (
    CodeExplainerAgent,
    CodeModifierAgent,
    ImpactAnalysisAgent,
    StructureVerificationAgent,
    get_default_local_llm_config,
    locate_target_node_id,
    run_impact_analysis,
    run_structure_verification,
)
from evoagentx.agents.agent_manager import AgentManager
from evoagentx.core.message import Message
from evoagentx.memory.context_manager import ContextManager
from evoagentx.models.base_model import BaseLLM
from evoagentx.models.model_configs import LiteLLMConfig
from evoagentx.prompts.customize_agent import ANSWER_PROMPT
from evoagentx.structure.repo_graph import RepoGraph

# -------------------------------------------------------------------------
# Test Doubles / Fixtures
# -------------------------------------------------------------------------


class DummyTestLLM(BaseLLM):
    """Minimal concrete BaseLLM test double for offline unit testing."""

    def init_model(self) -> None:
        pass

    def formulate_messages(self, prompts, system_messages=None):
        return [[{"role": "user", "content": p}] for p in prompts]

    def single_generate(self, messages, **kwargs):
        return ""

    def batch_generate(self, batch_messages, **kwargs):
        return [""]

    async def single_generate_async(self, messages, **kwargs):
        return ""

    def supports_native_tool_calling(self) -> bool:
        return False


@pytest.fixture
def sample_repo(tmp_path):
    """Create a minimal multi-file repository for testing RepoGraph impact analysis."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("", encoding="utf-8")

    utils_code = '''
def helper(x: int) -> int:
    return x * 2

def isolated_helper(y: int) -> int:
    return y + 1
'''
    (pkg / "utils.py").write_text(utils_code, encoding="utf-8")

    service_code = '''
from .utils import helper

def process_data(value: int) -> int:
    return helper(value)
'''
    (pkg / "service.py").write_text(service_code, encoding="utf-8")

    app_code = '''
from .service import process_data

def run_pipeline(n: int) -> int:
    return process_data(n)
'''
    (pkg / "app.py").write_text(app_code, encoding="utf-8")

    graph = RepoGraph.build(root_path=tmp_path)
    return tmp_path, graph


@pytest.fixture
def mock_llm():
    """Create a concrete BaseLLM test double configured for local Ollama."""
    cfg = LiteLLMConfig(
        model="ollama/qwen2.5-coder:1.5b",
        is_local=True,
        api_base="http://localhost:11434",
    )
    return DummyTestLLM(config=cfg)


# -------------------------------------------------------------------------
# Tests for Helpers & ImpactAnalysisAgent
# -------------------------------------------------------------------------


def test_locate_target_node_id(sample_repo):
    """Test locating node IDs by exact key, function name, and suffix."""
    _, graph = sample_repo

    # Match by function name and file
    node_id = locate_target_node_id(graph, "helper", "pkg/utils.py")
    assert node_id is not None
    assert "helper" in node_id

    # Non-existent symbol returns None
    missing_id = locate_target_node_id(graph, "unknown_function")
    assert missing_id is None


def test_run_impact_analysis_with_dependents(sample_repo):
    """Test deterministic impact analysis when dependents exist."""
    tmp_path, graph = sample_repo

    result = run_impact_analysis(
        repo_path=str(tmp_path),
        target_file="pkg/utils.py",
        symbol_name="helper",
        repo_graph=graph,
    )

    assert result["fan_in"] == 1
    assert result["transitive_count"] >= 1
    assert len(result["affected_dependents"]) >= 1
    assert "Impact Analysis Report for `helper`" in result["impact_summary"]
    assert "- **Direct Dependents (Fan-In)**: 1" in result["impact_summary"]


def test_run_impact_analysis_isolated_symbol(sample_repo):
    """Test impact analysis on a leaf function with zero callers."""
    tmp_path, graph = sample_repo

    result = run_impact_analysis(
        repo_path=str(tmp_path),
        target_file="pkg/utils.py",
        symbol_name="isolated_helper",
        repo_graph=graph,
    )

    assert result["fan_in"] == 0
    assert result["transitive_count"] == 0
    assert result["affected_dependents"] == []


def test_impact_analysis_agent_execution(sample_repo):
    """Test ImpactAnalysisAgent execution through EvoAgentX agent interface."""
    tmp_path, graph = sample_repo

    agent = ImpactAnalysisAgent(repo_graph=graph)
    assert agent.name == "impact_analyzer"
    assert len(agent.inputs) == 3
    assert len(agent.outputs) == 5

    msg = agent.execute(
        action_name=agent.main_action_name,
        action_input_data={
            "repo_path": str(tmp_path),
            "target_file": "pkg/utils.py",
            "symbol_name": "helper",
        },
    )

    assert hasattr(msg.content, "fan_in")
    assert msg.content.fan_in == 1
    assert msg.content.transitive_count >= 1
    assert len(msg.content.affected_dependents) >= 1


# -------------------------------------------------------------------------
# Tests for StructureVerificationAgent
# -------------------------------------------------------------------------


def test_structure_verification_valid_syntax():
    """Test structural verification on valid code modification."""
    original = "def compute(x: int) -> int:\n    return x + 1\n"
    modified = "def compute(x: int) -> int:\n    return x + 2\n"

    result = run_structure_verification(code=original, modified_code=modified)

    assert result["verification_status"] == "PASSED"
    assert result["is_valid_syntax"] is True
    assert result["syntax_errors"] == []
    assert "Modified Functions" in result["ast_diff_summary"]
    assert "compute" in result["ast_diff_summary"]


def test_structure_verification_syntax_error():
    """Test structural verification detects Tree-sitter syntax errors."""
    original = "def compute(x: int) -> int:\n    return x + 1\n"
    broken = "def compute(x: int) -> int:\n    return x + \n"

    result = run_structure_verification(code=original, modified_code=broken)

    assert result["verification_status"] == "FAILED"
    assert result["is_valid_syntax"] is False
    assert len(result["syntax_errors"]) > 0
    assert result["syntax_errors"][0]["line"] == 2
    assert "Structural check FAILED" in result["ast_diff_summary"]


def test_structure_verification_empty_code():
    """Test structural verification fails on empty modified code."""
    result = run_structure_verification(code="def a(): pass", modified_code="   ")

    assert result["verification_status"] == "FAILED"
    assert result["is_valid_syntax"] is False
    assert len(result["syntax_errors"]) == 1


def test_structure_verification_agent_execution():
    """Test StructureVerificationAgent execution through agent interface."""
    agent = StructureVerificationAgent()
    assert agent.name == "structure_verifier"

    original = "class Service:\n    def run(self):\n        return 1\n"
    modified = "class Service:\n    def run(self):\n        return 2\n    def stop(self):\n        pass\n"

    msg = agent.execute(
        action_name=agent.main_action_name,
        action_input_data={"code": original, "modified_code": modified},
    )

    assert msg.content.verification_status == "PASSED"
    assert msg.content.is_valid_syntax is True
    assert "stop" in msg.content.ast_diff_summary


# -------------------------------------------------------------------------
# Tests for LLM CustomizeAgents (CodeModifierAgent & CodeExplainerAgent)
# -------------------------------------------------------------------------


def test_code_modifier_agent_initialization(mock_llm):
    """Test CodeModifierAgent constructor, default prompts, and LLM setup."""
    agent = CodeModifierAgent(llm=mock_llm)

    assert agent.name == "code_modifier"
    assert agent.llm == mock_llm
    input_names = [p.name for p in agent.inputs]
    assert "code" in input_names
    assert "instruction" in input_names
    assert "impact_summary" in input_names
    output_names = [p.name for p in agent.outputs]
    assert "modified_code" in output_names


def test_code_modifier_agent_action_pipeline_components(mock_llm):
    """Component-level synchronous test for CodeModifierAgent's CustomizeAction pipeline.

    Tests input validation, prompt interpolation, answer extraction, and output parsing
    directly without starting an asyncio event loop or making live LLM calls.
    """
    agent = CodeModifierAgent(llm=mock_llm)
    action = agent.action
    assert isinstance(action, CustomizeAction)

    # 1. Input specification and validation
    action_input_data = {
        "code": "def compute(x: int) -> int:\n    return x\n",
        "instruction": "Multiply by 10 instead.",
        "impact_summary": "Fan-in: 0 callers.",
    }
    validated_inputs = action.inputs_format(**action_input_data)
    assert validated_inputs.code == action_input_data["code"]
    assert validated_inputs.instruction == action_input_data["instruction"]
    assert validated_inputs.impact_summary == action_input_data["impact_summary"]

    # 2. Prompt interpolation via ContextManager and action prompt
    cm = ContextManager(llm=mock_llm)
    cm.add_system_prompt(agent.system_prompt)

    prompt_inputs = {
        key: json.dumps(val, indent=2, ensure_ascii=False) if isinstance(val, (dict, list)) else val
        for key, val in action_input_data.items()
    }
    user_prompt = action.prompt.format(**prompt_inputs)
    cm.add_user_prompt(user_prompt)
    cm.add_system_prompt(ANSWER_PROMPT)

    assert "def compute(x: int) -> int:" in user_prompt
    assert "Multiply by 10 instead." in user_prompt
    assert "Fan-in: 0 callers." in user_prompt
    assert any("You are an expert Python software engineer" in m["content"] for m in cm.context)

    # 3. Answer extraction from mocked LLM response
    mock_response = (
        "<answer>\n"
        "## modified_code\n"
        "```python\n"
        "def compute(x: int) -> int:\n"
        "    return x * 10\n"
        "```\n"
        "</answer>"
    )
    raw_answer = CustomizeAction._extract_answer(mock_response)
    assert raw_answer is not None
    assert "## modified_code" in raw_answer
    assert "return x * 10" in raw_answer

    # 4. Output parsing into structured ActionOutput model
    parsed_output = action.outputs_format.parse(
        content=raw_answer,
        parse_mode=action.parse_mode,
        title_format=getattr(action, "title_format", "## {title}"),
    )
    assert isinstance(parsed_output, ActionOutput)
    assert hasattr(parsed_output, "modified_code")
    assert "def compute(x: int) -> int:" in parsed_output.modified_code
    assert "return x * 10" in parsed_output.modified_code

    # 5. Message structuring
    msg = Message(
        content=parsed_output,
        agent=agent.name,
        action=agent.customize_action_name,
        prompt=user_prompt,
    )
    assert isinstance(msg, Message)
    assert msg.agent == "code_modifier"
    assert msg.action == agent.customize_action_name
    assert hasattr(msg.content, "modified_code")
    assert "return x * 10" in msg.content.modified_code


def test_code_explainer_agent_initialization(mock_llm):
    """Test CodeExplainerAgent constructor, default prompts, and LLM setup."""
    agent = CodeExplainerAgent(llm=mock_llm)

    assert agent.name == "code_explainer"
    assert agent.llm == mock_llm
    input_names = [p.name for p in agent.inputs]
    assert "code" in input_names
    assert "modified_code" in input_names
    assert "instruction" in input_names
    assert "ast_diff_summary" in input_names
    output_names = [p.name for p in agent.outputs]
    assert "explanation" in output_names


def test_code_explainer_agent_action_pipeline_components(mock_llm):
    """Component-level synchronous test for CodeExplainerAgent's CustomizeAction pipeline.

    Tests input validation, prompt interpolation for all fields, answer extraction,
    and structured explanation output parsing without starting an asyncio loop or live LLM.
    """
    agent = CodeExplainerAgent(llm=mock_llm)
    action = agent.action
    assert isinstance(action, CustomizeAction)

    # 1. Dynamic input validation
    action_input_data = {
        "code": "def compute(x: int) -> int:\n    return x\n",
        "modified_code": "def compute(x: int) -> int:\n    return x * 10\n",
        "instruction": "Multiply by 10 instead.",
        "ast_diff_summary": "- Modified Functions: ['compute']",
    }
    validated_inputs = action.inputs_format(**action_input_data)
    assert validated_inputs.code == action_input_data["code"]
    assert validated_inputs.modified_code == action_input_data["modified_code"]
    assert validated_inputs.instruction == action_input_data["instruction"]
    assert validated_inputs.ast_diff_summary == action_input_data["ast_diff_summary"]

    # 2. Prompt interpolation for all required fields via ContextManager
    cm = ContextManager(llm=mock_llm)
    cm.add_system_prompt(agent.system_prompt)

    prompt_inputs = {
        key: json.dumps(val, indent=2, ensure_ascii=False) if isinstance(val, (dict, list)) else val
        for key, val in action_input_data.items()
    }
    user_prompt = action.prompt.format(**prompt_inputs)
    cm.add_user_prompt(user_prompt)
    cm.add_system_prompt(ANSWER_PROMPT)

    assert "def compute(x: int) -> int:\n    return x\n" in user_prompt
    assert "def compute(x: int) -> int:\n    return x * 10\n" in user_prompt
    assert "Multiply by 10 instead." in user_prompt
    assert "- Modified Functions: ['compute']" in user_prompt
    assert any("explaining software modifications" in m["content"] for m in cm.context)

    # 3. Answer extraction from mocked LLM response
    mock_response = (
        "<answer>\n"
        "## explanation\n"
        "Updated the compute function return expression to multiply input by 10 to satisfy the instruction.\n"
        "</answer>"
    )
    raw_answer = CustomizeAction._extract_answer(mock_response)
    assert raw_answer is not None
    assert "## explanation" in raw_answer
    assert "multiply input by 10" in raw_answer

    # 4. Structured output parsing into ActionOutput model
    parsed_output = action.outputs_format.parse(
        content=raw_answer,
        parse_mode=action.parse_mode,
        title_format=getattr(action, "title_format", "## {title}"),
    )
    assert isinstance(parsed_output, ActionOutput)
    assert hasattr(parsed_output, "explanation")
    assert "multiply input by 10" in parsed_output.explanation

    # 5. Message packaging
    msg = Message(
        content=parsed_output,
        agent=agent.name,
        action=agent.customize_action_name,
        prompt=user_prompt,
    )
    assert isinstance(msg, Message)
    assert msg.agent == "code_explainer"
    assert msg.action == agent.customize_action_name
    assert hasattr(msg.content, "explanation")
    assert "multiply input by 10" in msg.content.explanation


# -------------------------------------------------------------------------
# Integration: AgentManager Registration
# -------------------------------------------------------------------------


def test_agent_manager_registration_all_agents(sample_repo, mock_llm):
    """Test that all 4 adaptive agents register cleanly into EvoAgentX AgentManager."""
    _, graph = sample_repo

    impact_agent = ImpactAnalysisAgent(repo_graph=graph)
    verifier_agent = StructureVerificationAgent()
    modifier_agent = CodeModifierAgent(llm=mock_llm)
    explainer_agent = CodeExplainerAgent(llm=mock_llm)

    agent_mgr = AgentManager()
    agent_mgr.add_agent(impact_agent)
    agent_mgr.add_agent(verifier_agent)
    agent_mgr.add_agent(modifier_agent)
    agent_mgr.add_agent(explainer_agent)

    assert agent_mgr.size == 4
    assert agent_mgr.has_agent("impact_analyzer")
    assert agent_mgr.has_agent("structure_verifier")
    assert agent_mgr.has_agent("code_modifier")
    assert agent_mgr.has_agent("code_explainer")

    # Verify retrieved agents match
    retrieved = agent_mgr.get_agent("structure_verifier")
    assert retrieved.name == "structure_verifier"
    assert isinstance(retrieved, StructureVerificationAgent)


def test_default_local_llm_config_values():
    """Test standard local Ollama config generation."""
    config = get_default_local_llm_config()
    assert config.llm_type == "LiteLLM"
    assert config.is_local is True
    assert "qwen2.5-coder" in config.model
    assert "11434" in config.api_base

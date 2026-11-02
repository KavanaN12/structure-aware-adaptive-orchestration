"""Structure-Aware Adaptive Multi-Agent Components.

Provides deterministic ActionAgents (ImpactAnalysisAgent, StructureVerificationAgent)
and LLM-driven CustomizeAgents (CodeModifierAgent, CodeExplainerAgent) designed to be
composed into LOW, MEDIUM, and HIGH adaptive workflows.
"""

import os
from pathlib import Path
from typing import Any

from pydantic import Field

# Prevent LiteLLM from making outbound network calls to fetch remote pricing maps
os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")

from ..agents.action_agent import ActionAgent
from ..agents.customize_agent import CustomizeAgent
from ..core.base_config import Parameter
from ..core.logging import logger
from ..models.model_configs import LiteLLMConfig, LLMConfig
from ..structure.ast_analyzer import ASTAnalyzer
from ..structure.repo_graph import RepoGraph

# -------------------------------------------------------------------------
# Default Parameter Specifications
# -------------------------------------------------------------------------

DEFAULT_IMPACT_INPUTS: list[dict[str, Any]] = [
    {
        "name": "repo_path",
        "type": "str",
        "description": "Path to the repository root directory.",
    },
    {
        "name": "target_file",
        "type": "str",
        "description": "Path to the target Python file containing the symbol.",
    },
    {
        "name": "symbol_name",
        "type": "str",
        "description": "Name of the target function, class, or method.",
    },
]

DEFAULT_IMPACT_OUTPUTS: list[dict[str, Any]] = [
    {
        "name": "impact_summary",
        "type": "str",
        "description": "Human-readable summary of repository blast radius and callers.",
    },
    {
        "name": "affected_dependents",
        "type": "list",
        "description": "List of node IDs of direct and transitive dependents.",
    },
    {
        "name": "fan_in",
        "type": "int",
        "description": "Number of direct callers/dependents.",
    },
    {
        "name": "transitive_count",
        "type": "int",
        "description": "Total count of transitive dependents (blast radius size).",
    },
    {
        "name": "unresolved_calls_count",
        "type": "int",
        "description": "Number of unresolved external or dynamic calls.",
    },
]

DEFAULT_VERIFICATION_INPUTS: list[dict[str, Any]] = [
    {
        "name": "code",
        "type": "str",
        "description": "Original Python source code before modification.",
    },
    {
        "name": "modified_code",
        "type": "str",
        "description": "Modified Python source code after modification.",
    },
]

DEFAULT_VERIFICATION_OUTPUTS: list[dict[str, Any]] = [
    {
        "name": "verification_status",
        "type": "str",
        "description": "Verification outcome: 'PASSED' or 'FAILED'.",
    },
    {
        "name": "ast_diff_summary",
        "type": "str",
        "description": "Summary of added, removed, and modified functions and classes.",
    },
    {
        "name": "syntax_errors",
        "type": "list",
        "description": "List of syntax errors and their positions if parsing fails.",
    },
    {
        "name": "is_valid_syntax",
        "type": "bool",
        "description": "True if modified_code parses cleanly without syntax errors.",
    },
]

DEFAULT_MODIFIER_INPUTS: list[dict[str, Any]] = [
    {
        "name": "code",
        "type": "str",
        "description": "Original Python source code to modify.",
    },
    {
        "name": "instruction",
        "type": "str",
        "description": "Instructions describing the requested modification.",
    },
    {
        "name": "impact_summary",
        "type": "str",
        "description": "Contextual repository impact analysis summary.",
        "required": False,
    },
]

DEFAULT_STANDALONE_MODIFIER_INPUTS: list[dict[str, Any]] = [
    {
        "name": "code",
        "type": "str",
        "description": "Original Python source code to modify.",
    },
    {
        "name": "instruction",
        "type": "str",
        "description": "Instructions describing the requested modification.",
    },
]

DEFAULT_MODIFIER_OUTPUTS: list[dict[str, Any]] = [
    {
        "name": "modified_code",
        "type": "str",
        "description": "The complete modified Python code.",
    }
]

DEFAULT_MODIFIER_PROMPT_STANDALONE: str = """You are an expert Python software engineer.
Modify the following Python code according to the instruction.
Maintain existing comments, docstrings, formatting, and signatures unless explicitly instructed otherwise.

## Original Code:
```python
{code}
```

## Instruction:
{instruction}

Output the modified code directly without any conversational preamble or conversational text.
Your response MUST be formatted as:
<answer>
## modified_code
```python
# Complete modified code here
```
</answer>
"""

DEFAULT_MODIFIER_PROMPT: str = """You are an expert Python software engineer.
Modify the following Python code according to the instruction.
Maintain existing comments, docstrings, formatting, and signatures unless explicitly instructed otherwise.

## Repository Impact Context:
{impact_summary}

## Original Code:
```python
{code}
```

## Instruction:
{instruction}

Output the modified code directly without any conversational preamble or conversational text.
Your response MUST be formatted as:
<answer>
## modified_code
```python
# Complete modified code here
```
</answer>
"""

DEFAULT_EXPLAINER_INPUTS: list[dict[str, Any]] = [
    {
        "name": "code",
        "type": "str",
        "description": "Original Python source code before modification.",
    },
    {
        "name": "modified_code",
        "type": "str",
        "description": "Modified Python source code after modification.",
    },
    {
        "name": "instruction",
        "type": "str",
        "description": "User instruction that motivated the change.",
    },
    {
        "name": "ast_diff_summary",
        "type": "str",
        "description": "Deterministic AST diff structural summary.",
        "required": False,
    },
]

DEFAULT_STANDALONE_EXPLAINER_INPUTS: list[dict[str, Any]] = [
    {
        "name": "code",
        "type": "str",
        "description": "Original Python source code before modification.",
    },
    {
        "name": "modified_code",
        "type": "str",
        "description": "Modified Python source code after modification.",
    },
    {
        "name": "instruction",
        "type": "str",
        "description": "User instruction that motivated the change.",
    },
]

DEFAULT_EXPLAINER_OUTPUTS: list[dict[str, Any]] = [
    {
        "name": "explanation",
        "type": "str",
        "description": "Detailed explanation of changes made and architectural rationale.",
    }
]

DEFAULT_EXPLAINER_PROMPT_STANDALONE: str = """You are an expert Python software engineer.
Provide a clear, structured explanation of the changes made to the code based on the user instruction.

## User Instruction:
{instruction}

## Original Code:
```python
{code}
```

## Modified Code:
```python
{modified_code}
```

Output the explanation directly without any conversational preamble or conversational text.
Your response MUST be formatted with the exact lowercase header '## explanation':
<answer>
## explanation
Detailed explanation of changes made here.
</answer>
"""

DEFAULT_EXPLAINER_PROMPT: str = """You are an expert Python software engineer.
Provide a clear, structured explanation of the changes made to the code based on the user instruction and structural diff.

## User Instruction:
{instruction}

## Original Code:
```python
{code}
```

## Modified Code:
```python
{modified_code}
```

## Structural AST Diff:
{ast_diff_summary}

Output the explanation directly without any conversational preamble or conversational text.
Your response MUST be formatted with the exact lowercase header '## explanation':
<answer>
## explanation
Detailed explanation of changes made here.
</answer>
"""


# -------------------------------------------------------------------------
# Helper Functions
# -------------------------------------------------------------------------


def get_default_local_llm_config(
    model: str = "ollama/qwen2.5-coder:1.5b",
    api_base: str = "http://localhost:11434",
) -> LiteLLMConfig:
    """Return standard LiteLLMConfig configured for the local Ollama instance."""
    return LiteLLMConfig(
        model=model,
        is_local=True,
        api_base=api_base,
    )


def locate_target_node_id(
    repo_graph: RepoGraph,
    symbol_name: str,
    file_path: str = "",
) -> str | None:
    """Locate a symbol's node ID in RepoGraph by exact match or attribute query."""
    if not repo_graph or not repo_graph.graph:
        return None

    # 1. Exact node key match
    if symbol_name in repo_graph.graph:
        return symbol_name

    # 2. Match by node attribute 'name' and optionally 'file_path'
    candidates = []
    norm_file = file_path.replace("\\", "/") if file_path else ""

    for node_id, data in repo_graph.graph.nodes(data=True):
        if data.get("name") == symbol_name:
            node_file = (data.get("file_path") or "").replace("\\", "/")
            if norm_file and (norm_file in node_file or node_file in norm_file):
                return node_id
            candidates.append(node_id)

    if candidates:
        return candidates[0]

    # 3. Suffix match on dotted path
    for prefix in ("func:", "class:", "method:"):
        for node_id in repo_graph.graph.nodes:
            if node_id.endswith(f".{symbol_name}") or node_id == f"{prefix}{symbol_name}":
                return node_id

    return None


def run_impact_analysis(
    repo_path: str = "",
    target_file: str = "",
    symbol_name: str = "",
    repo_graph: RepoGraph | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Execute deterministic repository impact analysis using RepoGraph."""
    graph = repo_graph

    if graph is None and repo_path:
        path_obj = Path(repo_path)
        if path_obj.exists() and path_obj.is_dir():
            try:
                graph = RepoGraph.build(root_path=path_obj)
            except (OSError, ValueError, KeyError) as e:
                logger.warning(f"Could not build RepoGraph for {repo_path}: {e}")

    if graph is None or not graph.graph:
        return {
            "impact_summary": (
                f"No repository dependency graph available. "
                f"Target '{symbol_name}' evaluated with zero graph context."
            ),
            "affected_dependents": [],
            "fan_in": 0,
            "transitive_count": 0,
            "unresolved_calls_count": 0,
        }

    target_id = locate_target_node_id(graph, symbol_name, target_file)

    if not target_id or target_id not in graph.graph:
        return {
            "impact_summary": (
                f"Target symbol '{symbol_name}' not found in dependency graph "
                f"or is isolated with 0 dependents."
            ),
            "affected_dependents": [],
            "fan_in": 0,
            "transitive_count": 0,
            "unresolved_calls_count": 0,
        }

    direct = graph.get_direct_dependents(target_id)
    transitive = graph.get_transitive_dependents(target_id)
    metrics = graph.get_metrics(target_id)

    summary_lines = [
        f"### Impact Analysis Report for `{symbol_name}`",
        f"- **Target Node ID**: `{target_id}`",
        f"- **Direct Dependents (Fan-In)**: {len(direct)}",
        f"- **Transitive Dependents (Blast Radius)**: {len(transitive)}",
        f"- **Direct Callers**: {sorted(direct) or ['None']}",
        f"- **Transitive Blast Radius**: {sorted(transitive) or ['None']}",
    ]

    return {
        "impact_summary": "\n".join(summary_lines),
        "affected_dependents": sorted(transitive),
        "fan_in": len(direct),
        "transitive_count": len(transitive),
        "unresolved_calls_count": metrics.get("unresolved_calls_count", 0),
    }


def run_structure_verification(
    code: str = "",
    modified_code: str = "",
    **kwargs: Any,
) -> dict[str, Any]:
    """Execute deterministic structural and AST verification.

    NOTE: This is a static structural check (syntax validity, AST nodes intact),
    NOT a proof of dynamic behavioral or semantic correctness.
    """
    if not modified_code or not modified_code.strip():
        return {
            "verification_status": "FAILED",
            "ast_diff_summary": "Structural check FAILED: modified_code is empty or missing.",
            "syntax_errors": [{"error": "Empty source code", "line": 0, "column": 0}],
            "is_valid_syntax": False,
        }

    analyzer = ASTAnalyzer()
    mod_struct = analyzer.analyze_code(modified_code)

    if mod_struct.has_syntax_errors:
        err_details = [
            {
                "error": "Syntax error",
                "line": err.line,
                "column": err.column,
                "message": err.message,
                "error_text": err.error_text,
            }
            for err in mod_struct.syntax_errors
        ]
        return {
            "verification_status": "FAILED",
            "ast_diff_summary": (
                f"Structural check FAILED with {len(mod_struct.syntax_errors)} syntax error(s). "
                f"First error at line {err_details[0]['line']}, column {err_details[0]['column']}."
            ),
            "syntax_errors": err_details,
            "is_valid_syntax": False,
        }

    # Extract structural diff against original code using analyzer.diff()
    diff = analyzer.diff(code or "", modified_code)

    modified_class_entries = []
    for c in diff.modified_classes:
        details = []
        if c.added_methods:
            details.append(f"added methods: {[m.name for m in c.added_methods]}")
        if c.removed_methods:
            details.append(f"removed methods: {[m.name for m in c.removed_methods]}")
        if c.modified_methods:
            details.append(f"modified methods: {[m.name for m in c.modified_methods]}")
        if details:
            modified_class_entries.append(f"{c.name} ({', '.join(details)})")
        else:
            modified_class_entries.append(c.name)

    diff_lines = [
        "### Structural AST Verification (Static Check Only)",
        "- **Syntax Validity**: Clean (0 syntax errors)",
        f"- **Added Functions**: {[f.name for f in diff.added_functions] or ['None']}",
        f"- **Removed Functions**: {[f.name for f in diff.removed_functions] or ['None']}",
        f"- **Modified Functions**: {[f.name for f in diff.modified_functions] or ['None']}",
        f"- **Added Classes**: {[c.name for c in diff.added_classes] or ['None']}",
        f"- **Removed Classes**: {[c.name for c in diff.removed_classes] or ['None']}",
        f"- **Modified Classes**: {modified_class_entries or ['None']}",
        "*Note: Static structural check verified. Does not guarantee dynamic behavioral correctness.*",
    ]

    return {
        "verification_status": "PASSED",
        "ast_diff_summary": "\n".join(diff_lines),
        "syntax_errors": [],
        "is_valid_syntax": True,
    }


# -------------------------------------------------------------------------
# Agent Classes
# -------------------------------------------------------------------------


class ImpactAnalysisAgent(ActionAgent):
    """Deterministic repository dependency and impact analysis agent."""

    repo_graph: Any | None = Field(
        default=None, exclude=True, description="Pre-computed RepoGraph instance"
    )

    def __init__(
        self,
        name: str = "impact_analyzer",
        description: str = "Deterministic repository dependency and impact analyzer",
        repo_graph: RepoGraph | None = None,
        inputs: list[dict[str, Any]] | None = None,
        outputs: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ):
        agent_inputs = inputs or DEFAULT_IMPACT_INPUTS
        agent_outputs = outputs or DEFAULT_IMPACT_OUTPUTS

        def _execute(
            repo_path: str = "",
            target_file: str = "",
            symbol_name: str = "",
            **func_kwargs: Any,
        ) -> dict[str, Any]:
            return run_impact_analysis(
                repo_path=repo_path,
                target_file=target_file,
                symbol_name=symbol_name,
                repo_graph=self.repo_graph,
                **func_kwargs,
            )

        async def _async_execute(
            repo_path: str = "",
            target_file: str = "",
            symbol_name: str = "",
            **func_kwargs: Any,
        ) -> dict[str, Any]:
            return _execute(
                repo_path=repo_path,
                target_file=target_file,
                symbol_name=symbol_name,
                **func_kwargs,
            )

        super().__init__(
            name=name,
            description=description,
            inputs=agent_inputs,
            outputs=agent_outputs,
            execute_func=_execute,
            async_execute_func=_async_execute,
            llm_config=None,
            repo_graph=repo_graph,
            **kwargs,
        )


class StructureVerificationAgent(ActionAgent):
    """Deterministic AST syntax and structural diff verification agent."""

    def __init__(
        self,
        name: str = "structure_verifier",
        description: str = "Deterministic AST syntax and structural diff verifier",
        inputs: list[dict[str, Any]] | None = None,
        outputs: list[dict[str, Any]] | None = None,
        **kwargs: Any,
    ):
        agent_inputs = inputs or DEFAULT_VERIFICATION_INPUTS
        agent_outputs = outputs or DEFAULT_VERIFICATION_OUTPUTS

        async def _async_execute(
            code: str = "",
            modified_code: str = "",
            **func_kwargs: Any,
        ) -> dict[str, Any]:
            return run_structure_verification(
                code=code,
                modified_code=modified_code,
                **func_kwargs,
            )

        super().__init__(
            name=name,
            description=description,
            inputs=agent_inputs,
            outputs=agent_outputs,
            execute_func=run_structure_verification,
            async_execute_func=_async_execute,
            llm_config=None,
            **kwargs,
        )


class CodeModifierAgent(CustomizeAgent):
    """LLM-driven agent responsible for modifying Python code based on instructions."""

    def __init__(
        self,
        name: str = "code_modifier",
        description: str = "Agent responsible for modifying Python code based on instructions",
        prompt: str | None = None,
        inputs: list[dict | Parameter] | None = None,
        outputs: list[dict | Parameter] | None = None,
        llm_config: LLMConfig | None = None,
        system_prompt: str | None = None,
        parse_mode: str = "title",
        **kwargs: Any,
    ):
        agent_inputs = inputs or DEFAULT_MODIFIER_INPUTS
        agent_outputs = outputs or DEFAULT_MODIFIER_OUTPUTS
        if prompt is not None:
            agent_prompt = prompt
        else:
            input_names = [
                p["name"] if isinstance(p, dict) else p.name for p in agent_inputs
            ]
            if "impact_summary" in input_names:
                agent_prompt = DEFAULT_MODIFIER_PROMPT
            else:
                agent_prompt = DEFAULT_MODIFIER_PROMPT_STANDALONE
        agent_sys_prompt = (
            system_prompt
            or "You are an expert Python software engineer tasked with precise, structure-preserving code modifications."
        )

        if llm_config is None and "llm" not in kwargs:
            llm_config = get_default_local_llm_config()

        super().__init__(
            name=name,
            description=description,
            prompt=agent_prompt,
            inputs=agent_inputs,
            outputs=agent_outputs,
            llm_config=llm_config,
            system_prompt=agent_sys_prompt,
            parse_mode=parse_mode,
            **kwargs,
        )


class CodeExplainerAgent(CustomizeAgent):
    """LLM-driven agent responsible for explaining Python code modifications."""

    def __init__(
        self,
        name: str = "code_explainer",
        description: str = "Agent responsible for explaining Python code modifications",
        prompt: str | None = None,
        inputs: list[dict | Parameter] | None = None,
        outputs: list[dict | Parameter] | None = None,
        llm_config: LLMConfig | None = None,
        system_prompt: str | None = None,
        parse_mode: str = "title",
        **kwargs: Any,
    ):
        agent_inputs = inputs or DEFAULT_EXPLAINER_INPUTS
        agent_outputs = outputs or DEFAULT_EXPLAINER_OUTPUTS
        if prompt is not None:
            agent_prompt = prompt
        else:
            input_names = [
                p["name"] if isinstance(p, dict) else p.name for p in agent_inputs
            ]
            if "ast_diff_summary" in input_names:
                agent_prompt = DEFAULT_EXPLAINER_PROMPT
            else:
                agent_prompt = DEFAULT_EXPLAINER_PROMPT_STANDALONE
        agent_sys_prompt = (
            system_prompt
            or "You are an expert Python software engineer tasked with explaining software modifications clearly and accurately."
        )

        if llm_config is None and "llm" not in kwargs:
            llm_config = get_default_local_llm_config()

        super().__init__(
            name=name,
            description=description,
            prompt=agent_prompt,
            inputs=agent_inputs,
            outputs=agent_outputs,
            llm_config=llm_config,
            system_prompt=agent_sys_prompt,
            parse_mode=parse_mode,
            **kwargs,
        )

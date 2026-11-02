"""Structure-Aware Adaptive Multi-Agent Code Orchestrator.

Integrates ComplexityEngine, RepoGraph, and the adaptive workflow factory to:
1. Validate target files and symbols.
2. Analyze target code and repository structure.
3. Compute an explainable, structure-aware complexity score without duplicating thresholds.
4. Automatically select the corresponding workflow tier (LOW, MEDIUM, HIGH).
5. Execute the workflow using local Ollama models.
6. Return an explainable, structured result with all artifacts and execution metadata preserved.
"""

import time
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from ..core.logging import logger
from ..models.model_configs import LLMConfig
from ..structure.ast_analyzer import ASTAnalyzer
from ..structure.complexity import (
    ComplexityEngine,
    ComplexityReport,
    ComplexityThresholds,
    ComplexityTier,
    ComplexityWeights,
)
from ..structure.repo_graph import RepoGraph
from ..workflow.workflow import WorkflowResult
from .agents import get_default_local_llm_config, locate_target_node_id
from .workflow_factory import create_adaptive_workflow


class OrchestratorResult(BaseModel):
    """Structured result returned by AdaptiveCodeOrchestrator.

    NOTE: Verification status reflects static AST syntax checks and structural diffs only;
    it does not constitute proof of dynamic behavioral correctness.
    """

    # Complexity & Routing metadata
    complexity_score: float = Field(
        description="Unified complexity score in range [0.0, 1.0]"
    )
    complexity_tier: ComplexityTier = Field(
        description="Classified complexity tier: LOW, MEDIUM, or HIGH"
    )
    selected_workflow: str = Field(
        description="Workflow topology selected (e.g. LOW, MEDIUM, HIGH)"
    )
    fallback_used: bool = Field(
        description="True if local AST fallback was used without repo graph"
    )
    fallback_reason: str | None = Field(
        default=None, description="Explanation if fallback occurred"
    )

    # Workflow Outputs
    modified_code: str = Field(
        default="", description="The modified source code"
    )
    explanation: str | None = Field(
        default=None,
        description="Explanation of changes if tier >= MEDIUM",
    )
    verification_status: str | None = Field(
        default=None,
        description="Static AST syntax verification status ('PASSED'/'FAILED')",
    )
    ast_diff_summary: str | None = Field(
        default=None,
        description="Static AST structural diff summary if tier == HIGH",
    )
    impact_summary: str | None = Field(
        default=None,
        description="Repository blast-radius impact summary if tier == HIGH",
    )

    # Execution Metadata
    execution_status: str = Field(
        description="'success' or 'failed'"
    )
    execution_time: float = Field(
        description="Total orchestrator execution time in seconds"
    )
    error_msg: str | None = Field(
        default=None, description="Error message if execution failed"
    )

    # Underlying Detail Objects
    complexity_report: ComplexityReport | None = Field(
        default=None, description="Full explainable complexity report"
    )
    workflow_result: Any | None = Field(
        default=None, exclude=True, description="Raw WorkflowResult"
    )


class AdaptiveCodeOrchestrator:
    """Structure-Aware Adaptive Multi-Agent Code Orchestrator.

    Integrates ComplexityEngine, RepoGraph, and workflow factory to automatically:
    1. Validate target files and symbols.
    2. Analyze target code and repository structure.
    3. Compute an explainable complexity score and tier without threshold duplication.
    4. Construct and execute the optimal workflow tier (LOW, MEDIUM, HIGH).
    5. Return an explainable, structured result with all artifacts preserved.
    """

    def __init__(
        self,
        complexity_engine: ComplexityEngine | None = None,
        llm_config: LLMConfig | None = None,
        weights: ComplexityWeights | None = None,
        thresholds: ComplexityThresholds | None = None,
        raise_on_error: bool = False,
    ):
        self.complexity_engine = complexity_engine or ComplexityEngine(
            weights=weights, thresholds=thresholds
        )
        self.llm_config = llm_config or get_default_local_llm_config()
        self.raise_on_error = raise_on_error
        self.analyzer = ASTAnalyzer()

    def validate_and_prepare(
        self,
        code: str | None = None,
        repo_path: str | Path | None = None,
        target_file: str | Path | None = None,
        symbol_name: str | None = None,
        repo_graph: RepoGraph | None = None,
    ) -> tuple[str, Path | None, Path | None, RepoGraph | None]:
        """Validate input parameters, files, and symbols before analysis or execution."""
        resolved_target_file: Path | None = None
        resolved_repo_path: Path | None = None

        # 1. Validate target_file if provided
        if target_file is not None:
            resolved_target_file = Path(target_file)
            if not resolved_target_file.exists():
                raise FileNotFoundError(
                    f"Target file does not exist: {target_file}"
                )
            if not resolved_target_file.is_file():
                raise ValueError(
                    f"Target path is not a regular file: {target_file}"
                )
            if code is None:
                code = resolved_target_file.read_text(encoding="utf-8")

        if code is None:
            raise ValueError(
                "Either 'code' or an existing 'target_file' must be provided."
            )

        # 2. Validate repo_path if provided
        if repo_path is not None:
            resolved_repo_path = Path(repo_path)
            if not resolved_repo_path.exists() or not resolved_repo_path.is_dir():
                logger.warning(
                    f"Repository path does not exist or is not a directory: {repo_path}"
                )
                resolved_repo_path = None

        # 3. Build or validate repo_graph
        if repo_graph is None and resolved_repo_path is not None:
            try:
                repo_graph = RepoGraph.build(root_path=resolved_repo_path)
            except (OSError, ValueError, KeyError) as e:
                logger.warning(
                    f"Could not build RepoGraph for {resolved_repo_path}: {e}"
                )
                repo_graph = None

        # 4. Validate symbol_name if provided
        if symbol_name:
            symbol_found = self._check_symbol_exists(
                code=code,
                symbol_name=symbol_name,
                repo_graph=repo_graph,
                target_file=str(resolved_target_file or ""),
            )
            if not symbol_found:
                raise ValueError(
                    f"Target symbol '{symbol_name}' not found in target code or repository."
                )

        return code, resolved_repo_path, resolved_target_file, repo_graph

    def _check_symbol_exists(
        self,
        code: str,
        symbol_name: str,
        repo_graph: RepoGraph | None = None,
        target_file: str = "",
    ) -> bool:
        """Check if symbol_name exists in AST of code or RepoGraph."""
        # Check local AST
        mod_struct = self.analyzer.analyze_code(code)
        for fn in mod_struct.functions:
            if fn.name == symbol_name:
                return True
        for cls in mod_struct.classes:
            if cls.name == symbol_name:
                return True
            for m in cls.methods:
                if m.name == symbol_name:
                    return True

        # Check RepoGraph
        if repo_graph is not None:
            target_id = locate_target_node_id(
                repo_graph=repo_graph,
                symbol_name=symbol_name,
                file_path=target_file,
            )
            if target_id is not None:
                return True

        return False

    def analyze(
        self,
        code: str | None = None,
        repo_path: str | Path | None = None,
        target_file: str | Path | None = None,
        symbol_name: str | None = None,
        repo_graph: RepoGraph | None = None,
    ) -> tuple[ComplexityReport, RepoGraph | None, str, Path | None, Path | None]:
        """Analyze complexity without executing workflow.

        Returns:
            Tuple of (ComplexityReport, resolved_repo_graph, code, resolved_repo_path, resolved_target_file).
        """
        code, res_repo_path, res_target_file, repo_graph = (
            self.validate_and_prepare(
                code=code,
                repo_path=repo_path,
                target_file=target_file,
                symbol_name=symbol_name,
                repo_graph=repo_graph,
            )
        )

        target_id: str | None = None
        if repo_graph is not None and symbol_name:
            target_id = locate_target_node_id(
                repo_graph=repo_graph,
                symbol_name=symbol_name,
                file_path=str(res_target_file or ""),
            )

        if repo_graph is not None and target_id is not None:
            report = self.complexity_engine.calculate_target(
                repo_graph=repo_graph,
                target_id=target_id,
            )
        else:
            report = self.complexity_engine.calculate_code(
                code=code,
                target_name=symbol_name,
            )
            if repo_path is not None and repo_graph is None:
                report.fallback_reason = (
                    f"Repository path '{repo_path}' is unavailable or unbuildable; "
                    "evaluated with local AST fallback."
                )

        return report, repo_graph, code, res_repo_path, res_target_file

    def _prepare_workflow_inputs(
        self,
        tier: ComplexityTier,
        code: str,
        instruction: str,
        repo_path: Path | None,
        target_file: Path | None,
        symbol_name: str | None,
    ) -> dict[str, Any]:
        """Construct input dictionary matching the workflow graph's declared inputs."""
        inputs: dict[str, Any] = {
            "code": code,
            "instruction": instruction,
        }
        if tier == ComplexityTier.HIGH:
            inputs["repo_path"] = str(repo_path) if repo_path else ""
            inputs["target_file"] = str(target_file) if target_file else ""
            inputs["symbol_name"] = symbol_name or ""
        return inputs

    def _build_result(
        self,
        report: ComplexityReport,
        workflow_result: WorkflowResult,
        elapsed: float,
    ) -> OrchestratorResult:
        """Construct OrchestratorResult from WorkflowResult and ComplexityReport."""
        if workflow_result.status == "success" and isinstance(
            workflow_result.result, dict
        ):
            return OrchestratorResult(
                complexity_score=report.final_score,
                complexity_tier=report.tier,
                selected_workflow=report.tier.value,
                fallback_used=report.used_fallback,
                fallback_reason=report.fallback_reason,
                modified_code=workflow_result.result.get("modified_code", ""),
                explanation=workflow_result.result.get("explanation"),
                verification_status=workflow_result.result.get(
                    "verification_status"
                ),
                ast_diff_summary=workflow_result.result.get("ast_diff_summary"),
                impact_summary=workflow_result.result.get("impact_summary"),
                execution_status="success",
                execution_time=elapsed,
                error_msg=None,
                complexity_report=report,
                workflow_result=workflow_result,
            )
        else:
            error_msg = (
                workflow_result.error_msg
                or workflow_result.displayable_error
                or "Workflow execution failed."
            )
            return OrchestratorResult(
                complexity_score=report.final_score,
                complexity_tier=report.tier,
                selected_workflow=report.tier.value,
                fallback_used=report.used_fallback,
                fallback_reason=report.fallback_reason,
                modified_code="",
                explanation=None,
                verification_status=None,
                ast_diff_summary=None,
                impact_summary=None,
                execution_status="failed",
                execution_time=elapsed,
                error_msg=error_msg,
                complexity_report=report,
                workflow_result=workflow_result,
            )

    def execute(
        self,
        instruction: str,
        code: str | None = None,
        repo_path: str | Path | None = None,
        target_file: str | Path | None = None,
        symbol_name: str | None = None,
        repo_graph: RepoGraph | None = None,
        **kwargs: Any,
    ) -> OrchestratorResult:
        """Synchronously analyze, route, and execute the adaptive workflow."""
        start_time = time.time()
        try:
            report, resolved_graph, resolved_code, res_repo_path, res_target_file = (
                self.analyze(
                    code=code,
                    repo_path=repo_path,
                    target_file=target_file,
                    symbol_name=symbol_name,
                    repo_graph=repo_graph,
                )
            )
        except (FileNotFoundError, ValueError) as err:
            if self.raise_on_error:
                raise
            return OrchestratorResult(
                complexity_score=0.0,
                complexity_tier=ComplexityTier.LOW,
                selected_workflow="NONE",
                fallback_used=True,
                fallback_reason=str(err),
                modified_code="",
                execution_status="failed",
                execution_time=round(time.time() - start_time, 2),
                error_msg=str(err),
            )

        # Construct selected workflow
        wf = create_adaptive_workflow(
            complexity=report.tier,
            llm_config=self.llm_config,
            repo_graph=resolved_graph,
            **kwargs,
        )

        # Prepare inputs
        wf_inputs = self._prepare_workflow_inputs(
            tier=report.tier,
            code=resolved_code,
            instruction=instruction,
            repo_path=res_repo_path,
            target_file=res_target_file,
            symbol_name=symbol_name,
        )

        # Execute
        wf_result: WorkflowResult = wf.execute(inputs=wf_inputs)
        elapsed = round(time.time() - start_time, 2)
        result = self._build_result(report, wf_result, elapsed)

        if result.execution_status != "success" and self.raise_on_error:
            raise RuntimeError(f"Workflow execution failed: {result.error_msg}")

        return result

    async def async_execute(
        self,
        instruction: str,
        code: str | None = None,
        repo_path: str | Path | None = None,
        target_file: str | Path | None = None,
        symbol_name: str | None = None,
        repo_graph: RepoGraph | None = None,
        **kwargs: Any,
    ) -> OrchestratorResult:
        """Asynchronously analyze, route, and execute the adaptive workflow."""
        start_time = time.time()
        try:
            report, resolved_graph, resolved_code, res_repo_path, res_target_file = (
                self.analyze(
                    code=code,
                    repo_path=repo_path,
                    target_file=target_file,
                    symbol_name=symbol_name,
                    repo_graph=repo_graph,
                )
            )
        except (FileNotFoundError, ValueError) as err:
            if self.raise_on_error:
                raise
            return OrchestratorResult(
                complexity_score=0.0,
                complexity_tier=ComplexityTier.LOW,
                selected_workflow="NONE",
                fallback_used=True,
                fallback_reason=str(err),
                modified_code="",
                execution_status="failed",
                execution_time=round(time.time() - start_time, 2),
                error_msg=str(err),
            )

        # Construct selected workflow
        wf = create_adaptive_workflow(
            complexity=report.tier,
            llm_config=self.llm_config,
            repo_graph=resolved_graph,
            **kwargs,
        )

        # Prepare inputs
        wf_inputs = self._prepare_workflow_inputs(
            tier=report.tier,
            code=resolved_code,
            instruction=instruction,
            repo_path=res_repo_path,
            target_file=res_target_file,
            symbol_name=symbol_name,
        )

        # Execute
        wf_result: WorkflowResult = await wf.async_execute(inputs=wf_inputs)
        elapsed = round(time.time() - start_time, 2)
        result = self._build_result(report, wf_result, elapsed)

        if result.execution_status != "success" and self.raise_on_error:
            raise RuntimeError(f"Workflow execution failed: {result.error_msg}")

        return result

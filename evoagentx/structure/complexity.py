"""Structure-Aware Complexity Estimation Engine.

Computes a normalized, explainable complexity score (0 to 1) based on local AST
metrics and repository-level graph dependencies to guide adaptive agent selection.
"""

from enum import Enum

from pydantic import BaseModel, Field, model_validator
from tree_sitter import Node

from .ast_analyzer import ASTAnalyzer, FunctionSymbol, ModuleStructure
from .repo_graph import RepoGraph


class ComplexityTier(str, Enum):
    """Categorical complexity tiers for adaptive orchestration."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


class ComplexityWeights(BaseModel):
    """Configurable weights and saturation ceilings for complexity scoring.

    All weights and ceilings are experimental defaults subject to empirical calibration.
    """

    # Top-level composition weights (Adjustment 1)
    weight_local: float = Field(
        default=0.35, description="Initial experimental weight for local AST complexity"
    )
    weight_structural: float = Field(
        default=0.65,
        description="Initial experimental weight for contextual graph complexity",
    )

    # Local AST sub-metric weights (sum to 1.0)
    weight_cyclo: float = Field(
        default=0.40, description="Weight for cyclomatic complexity"
    )
    weight_nesting: float = Field(
        default=0.30, description="Weight for control-flow nesting depth"
    )
    weight_params: float = Field(default=0.15, description="Weight for parameter count")
    weight_stmts: float = Field(default=0.15, description="Weight for statement count")

    # Structural graph sub-metric weights (sum to 1.0)
    weight_blast: float = Field(
        default=0.40, description="Weight for blast radius (transitive dependents)"
    )
    weight_fan_in: float = Field(
        default=0.25, description="Weight for direct dependents (fan-in)"
    )
    weight_fan_out: float = Field(
        default=0.20, description="Weight for direct dependencies (fan-out)"
    )
    weight_depth: float = Field(
        default=0.10, description="Weight for inheritance depth"
    )
    weight_cycle: float = Field(
        default=0.05, description="Weight for import cycle involvement"
    )

    # Saturation ceilings (values at or above this threshold map to normalized 1.0)
    ceiling_cyclo: float = 10.0
    ceiling_nesting: float = 4.0
    ceiling_params: float = 6.0
    ceiling_stmts: float = 50.0

    ceiling_blast: float = 12.0
    ceiling_fan_in: float = 6.0
    ceiling_fan_out: float = 8.0
    ceiling_depth: float = 3.0


class ComplexityThresholds(BaseModel):
    """Configurable tier boundaries for adaptive routing (Adjustment 2)."""

    low_threshold: float = Field(
        default=0.35,
        description="Provisional boundary separating LOW from MEDIUM complexity",
    )
    high_threshold: float = Field(
        default=0.65,
        description="Provisional boundary separating MEDIUM from HIGH complexity",
    )

    @model_validator(mode="after")
    def validate_thresholds(self) -> "ComplexityThresholds":
        if not (0.0 <= self.low_threshold < self.high_threshold <= 1.0):
            raise ValueError(
                f"Invalid thresholds: expected 0 <= low ({self.low_threshold}) < high ({self.high_threshold}) <= 1"
            )
        return self


class LocalComplexityMetrics(BaseModel):
    """Raw and normalized metrics extracted from the target AST."""

    cyclomatic_complexity: int
    max_nesting_depth: int
    parameter_count: int
    statement_count: int

    normalized_cyclo: float
    normalized_nesting: float
    normalized_params: float
    normalized_stmts: float

    sub_score: float = Field(
        description="Normalized local complexity score between 0.0 and 1.0"
    )


class StructuralComplexityMetrics(BaseModel):
    """Raw and normalized metrics extracted from the target's dependency neighbourhood."""

    blast_radius: int = Field(description="Count of upstream transitive dependents")
    fan_in: int = Field(description="Count of direct incoming callers/subclasses")
    fan_out: int = Field(description="Count of direct outgoing dependencies")
    inheritance_depth: int = Field(description="Depth in class inheritance hierarchy")
    in_cycle: bool = Field(description="True if target's module is in an import cycle")

    # Adjustment 4: Separate tracking of unresolved calls
    unresolved_calls_count: int
    unresolved_calls: list[str] = Field(default_factory=list)

    normalized_blast: float
    normalized_fan_in: float
    normalized_fan_out: float
    normalized_depth: float
    normalized_cycle: float

    sub_score: float = Field(
        description="Normalized structural complexity score between 0.0 and 1.0"
    )


class ComplexityReport(BaseModel):
    """Explainable result detailing all sub-factors, final score, and routing recommendations (Adjustment 6)."""

    target: str = Field(description="Canonical node ID or symbol name evaluated")
    final_score: float = Field(
        description="Unified complexity score in range [0.0, 1.0]"
    )
    tier: ComplexityTier = Field(
        description="Classified complexity tier: LOW, MEDIUM, or HIGH"
    )
    recommended_workflow: str = Field(
        description="Workflow configuration recommended for this task"
    )
    recommended_agents: list[str] = Field(description="List of agent roles to activate")
    rationale: str = Field(
        description="Human-readable justification for the score and recommendation"
    )

    local_metrics: LocalComplexityMetrics
    structural_metrics: StructuralComplexityMetrics | None = None

    # Adjustment 5: Explicit reporting of fallback state
    used_fallback: bool = False
    fallback_reason: str | None = None
    unresolved_dependencies: list[str] = Field(default_factory=list)


class ComplexityEngine:
    """Structure-aware complexity calculator with explainable reporting."""

    def __init__(
        self,
        weights: ComplexityWeights | None = None,
        thresholds: ComplexityThresholds | None = None,
        analyzer: ASTAnalyzer | None = None,
    ):
        self.weights = weights or ComplexityWeights()
        self.thresholds = thresholds or ComplexityThresholds()
        self.analyzer = analyzer or ASTAnalyzer()

    # -------------------------------------------------------------------------
    # Public Evaluation APIs
    # -------------------------------------------------------------------------

    def calculate_code(
        self,
        code: str,
        target_name: str | None = None,
    ) -> ComplexityReport:
        """Calculate complexity for standalone code where no repository graph is available (Adjustment 5)."""
        mod_struct = self.analyzer.analyze_code(code)

        # Select target function/method or take first available
        target_fn: FunctionSymbol | None = None
        if target_name:
            for fn in mod_struct.functions:
                if fn.name == target_name:
                    target_fn = fn
                    break
            if target_fn is None:
                for cls in mod_struct.classes:
                    for m in cls.methods:
                        if m.name == target_name:
                            target_fn = m
                            break

        if target_fn is None and mod_struct.functions:
            target_fn = mod_struct.functions[0]
        elif target_fn is None and mod_struct.classes and mod_struct.classes[0].methods:
            target_fn = mod_struct.classes[0].methods[0]

        target_display = (
            target_fn.name if target_fn else (target_name or "standalone_snippet")
        )
        local_metrics = self._compute_local_metrics(code, target_fn)

        # Fallback to local score when no graph exists
        final_score = round(local_metrics.sub_score, 4)
        tier = self._classify_tier(final_score)
        rec_wf, rec_agents, rationale = self._build_recommendation(
            target_display, final_score, tier, local_metrics, None, used_fallback=True
        )

        return ComplexityReport(
            target=target_display,
            final_score=final_score,
            tier=tier,
            recommended_workflow=rec_wf,
            recommended_agents=rec_agents,
            rationale=rationale,
            local_metrics=local_metrics,
            structural_metrics=None,
            used_fallback=True,
            fallback_reason="No repository graph provided; evaluated with local AST fallback.",
            unresolved_dependencies=[],
        )

    def calculate_target(
        self,
        repo_graph: RepoGraph,
        target_id: str,
    ) -> ComplexityReport:
        """Calculate change-scoped complexity for a specific target node in RepoGraph (Adjustment 3)."""
        if target_id not in repo_graph.graph:
            # Adjustment 5: Explicit missing graph node fallback
            return self.calculate_code(
                code="",
                target_name=target_id,
            )

        node_data = repo_graph.graph.nodes[target_id]
        file_path_str = node_data.get("file_path")
        code = ""
        if file_path_str:
            full_path = repo_graph.root_path / file_path_str
            if full_path.exists():
                with open(full_path, "r", encoding="utf-8") as f:
                    code = f.read()

        # Compute local metrics for the specific function/class
        symbol_name = node_data.get("name", target_id)
        mod_struct = self.analyzer.analyze_code(code) if code else ModuleStructure()
        target_fn = self._find_function_symbol(mod_struct, symbol_name)
        local_metrics = self._compute_local_metrics(code, target_fn)

        # Compute change-scoped structural metrics in the affected neighbourhood (Adjustment 3)
        structural_metrics = self._compute_structural_metrics(repo_graph, target_id)

        # Unified weighted composition (Adjustment 1)
        w_loc = self.weights.weight_local
        w_str = self.weights.weight_structural
        final_score = round(
            (w_loc * local_metrics.sub_score) + (w_str * structural_metrics.sub_score),
            4,
        )
        tier = self._classify_tier(final_score)

        rec_wf, rec_agents, rationale = self._build_recommendation(
            target_id,
            final_score,
            tier,
            local_metrics,
            structural_metrics,
            used_fallback=False,
        )

        return ComplexityReport(
            target=target_id,
            final_score=final_score,
            tier=tier,
            recommended_workflow=rec_wf,
            recommended_agents=rec_agents,
            rationale=rationale,
            local_metrics=local_metrics,
            structural_metrics=structural_metrics,
            used_fallback=False,
            fallback_reason=None,
            unresolved_dependencies=structural_metrics.unresolved_calls,
        )

    # -------------------------------------------------------------------------
    # Internal Metric Calculations
    # -------------------------------------------------------------------------

    def _compute_local_metrics(
        self,
        code: str,
        target_fn: FunctionSymbol | None,
    ) -> LocalComplexityMetrics:
        """Extract and normalize AST-level metrics for the target symbol."""
        if not code:
            return LocalComplexityMetrics(
                cyclomatic_complexity=1,
                max_nesting_depth=0,
                parameter_count=0,
                statement_count=0,
                normalized_cyclo=0.0,
                normalized_nesting=0.0,
                normalized_params=0.0,
                normalized_stmts=0.0,
                sub_score=0.0,
            )

        tree = self.analyzer._parser.parse(code.encode("utf-8"))
        root = tree.root_node

        # Locate the specific target node in the Tree-sitter tree if available
        fn_node: Node | None = None
        if target_fn:
            fn_node = self._locate_function_node(
                root, target_fn.name, target_fn.start_line
            )

        eval_node = fn_node if fn_node is not None else root
        cyclo, nesting, stmts = self._traverse_ast_metrics(eval_node)
        param_count = len(target_fn.parameters) if target_fn else 0

        # Monotonic saturation normalization
        w = self.weights
        norm_cyclo = min(1.0, cyclo / max(1.0, w.ceiling_cyclo))
        norm_nesting = min(1.0, nesting / max(1.0, w.ceiling_nesting))
        norm_params = min(1.0, param_count / max(1.0, w.ceiling_params))
        norm_stmts = min(1.0, stmts / max(1.0, w.ceiling_stmts))

        sub_score = (
            w.weight_cyclo * norm_cyclo
            + w.weight_nesting * norm_nesting
            + w.weight_params * norm_params
            + w.weight_stmts * norm_stmts
        )

        return LocalComplexityMetrics(
            cyclomatic_complexity=cyclo,
            max_nesting_depth=nesting,
            parameter_count=param_count,
            statement_count=stmts,
            normalized_cyclo=round(norm_cyclo, 4),
            normalized_nesting=round(norm_nesting, 4),
            normalized_params=round(norm_params, 4),
            normalized_stmts=round(norm_stmts, 4),
            sub_score=round(sub_score, 4),
        )

    def _traverse_ast_metrics(self, node: Node) -> tuple[int, int, int]:
        """Compute cyclomatic complexity, maximum nesting, and statement count."""
        cyclo = 1
        max_nesting = 0
        stmt_count = 0

        branch_types: set[str] = {
            "if_statement",
            "elif_clause",
            "for_statement",
            "while_statement",
            "except_clause",
            "boolean_operator",
            "conditional_expression",
            "case_clause",
        }
        nesting_containers: set[str] = {
            "if_statement",
            "elif_clause",
            "for_statement",
            "while_statement",
            "try_statement",
            "except_clause",
            "with_statement",
            "match_statement",
            "case_clause",
        }

        def _walk(n: Node, depth: int):
            nonlocal cyclo, max_nesting, stmt_count
            if n.type in branch_types:
                cyclo += 1

            is_nest = n.type in nesting_containers
            cur_depth = depth + 1 if is_nest else depth
            max_nesting = max(max_nesting, cur_depth)

            if n.type.endswith("_statement") or n.type in (
                "assignment",
                "return_statement",
                "expression_statement",
                "raise_statement",
            ):
                stmt_count += 1

            for child in n.children:
                _walk(child, cur_depth)

        body = node.child_by_field_name("body") or node
        _walk(body, 0)
        return cyclo, max_nesting, stmt_count

    def _compute_structural_metrics(
        self,
        repo_graph: RepoGraph,
        target_id: str,
    ) -> StructuralComplexityMetrics:
        """Extract and normalize neighbourhood graph metrics for the target symbol."""
        # 1. Blast Radius (Transitive dependents in the affected neighbourhood)
        blast_nodes = repo_graph.get_transitive_dependents(target_id)
        blast_radius = len(blast_nodes)

        # 2. Fan-in (Direct callers/subclasses)
        direct_deps = repo_graph.get_direct_dependents(target_id)
        fan_in = len(direct_deps)

        # 3. Fan-out (Direct dependencies consumed by target)
        direct_reqs = repo_graph.get_direct_dependencies(target_id)
        fan_out = len(direct_reqs)

        # 4. Inheritance Depth
        depth = self._calculate_inheritance_depth(repo_graph, target_id)

        # 5. Cycle Membership
        in_cycle = self._check_cycle_membership(repo_graph, target_id)

        # 6. Unresolved calls tracked separately (Adjustment 4)
        node_data = repo_graph.graph.nodes.get(target_id, {})
        unresolved_calls = node_data.get("unresolved_calls", [])

        # Normalization
        w = self.weights
        norm_blast = min(1.0, blast_radius / max(1.0, w.ceiling_blast))
        norm_fan_in = min(1.0, fan_in / max(1.0, w.ceiling_fan_in))
        norm_fan_out = min(1.0, fan_out / max(1.0, w.ceiling_fan_out))
        norm_depth = min(1.0, depth / max(1.0, w.ceiling_depth))
        norm_cycle = 1.0 if in_cycle else 0.0

        sub_score = (
            w.weight_blast * norm_blast
            + w.weight_fan_in * norm_fan_in
            + w.weight_fan_out * norm_fan_out
            + w.weight_depth * norm_depth
            + w.weight_cycle * norm_cycle
        )

        return StructuralComplexityMetrics(
            blast_radius=blast_radius,
            fan_in=fan_in,
            fan_out=fan_out,
            inheritance_depth=depth,
            in_cycle=in_cycle,
            unresolved_calls_count=len(unresolved_calls),
            unresolved_calls=unresolved_calls,
            normalized_blast=round(norm_blast, 4),
            normalized_fan_in=round(norm_fan_in, 4),
            normalized_fan_out=round(norm_fan_out, 4),
            normalized_depth=round(norm_depth, 4),
            normalized_cycle=round(norm_cycle, 4),
            sub_score=round(sub_score, 4),
        )

    def _calculate_inheritance_depth(self, repo_graph: RepoGraph, node_id: str) -> int:
        """Calculate inheritance chain depth for class or method nodes."""
        cls_id = node_id
        if node_id.startswith("func:") and "." in node_id:
            # Method form: func:mod.Class.method -> class:mod.Class
            parts = node_id[len("func:") :].rsplit(".", 1)
            cls_id = f"class:{parts[0]}"

        if cls_id not in repo_graph.graph:
            return 0

        depth = 0
        curr = cls_id
        visited: set[str] = set()

        while curr and curr in repo_graph.graph and curr not in visited:
            visited.add(curr)
            parent = None
            for succ in repo_graph.graph.successors(curr):
                edata = repo_graph.graph.get_edge_data(curr, succ) or {}
                if edata.get("edge_type") == "inherits":
                    parent = succ
                    break
            if parent:
                depth += 1
                curr = parent
            else:
                break

        return depth

    def _check_cycle_membership(self, repo_graph: RepoGraph, node_id: str) -> bool:
        """Check if target node's parent module is involved in an import cycle."""
        # Extract module prefix from node_id
        mod_id = node_id
        if not node_id.startswith("module:"):
            raw = node_id.split(":", 1)[-1]
            parts = raw.split(".")
            # Reconstruct module
            for i in range(len(parts), 0, -1):
                candidate_mod = f"module:{'.'.join(parts[:i])}"
                if candidate_mod in repo_graph.graph:
                    mod_id = candidate_mod
                    break

        import_cycles = repo_graph.detect_import_cycles()
        for cycle in import_cycles:
            if mod_id in cycle:
                return True
        return False

    def _classify_tier(self, score: float) -> ComplexityTier:
        """Map normalized score to configurable categorical complexity tier (Adjustment 2)."""
        if score < self.thresholds.low_threshold:
            return ComplexityTier.LOW
        if score < self.thresholds.high_threshold:
            return ComplexityTier.MEDIUM
        return ComplexityTier.HIGH

    def _build_recommendation(
        self,
        target: str,
        score: float,
        tier: ComplexityTier,
        local: LocalComplexityMetrics,
        structural: StructuralComplexityMetrics | None,
        used_fallback: bool,
    ) -> tuple[str, list[str], str]:
        """Construct explainable rationale and agent recommendations (Adjustment 6)."""
        if tier == ComplexityTier.LOW:
            wf = "single_agent_fast_path"
            agents = ["CodeModifierAgent"]
            rationale = (
                f"Target '{target}' has low complexity (score={score:.2f}). "
                f"Cyclomatic complexity={local.cyclomatic_complexity}, nesting={local.max_nesting_depth}. "
            )
            if structural:
                rationale += (
                    f"Blast radius={structural.blast_radius} dependent symbols. "
                )
            rationale += (
                "Recommended single fast agent to minimize latency and token overhead."
            )

        elif tier == ComplexityTier.MEDIUM:
            wf = "two_agent_modification_explanation"
            agents = ["CodeModifierAgent", "ExplanationAgent"]
            rationale = (
                f"Target '{target}' has moderate complexity (score={score:.2f}). "
                f"Cyclomatic complexity={local.cyclomatic_complexity}, statements={local.statement_count}. "
            )
            if structural:
                rationale += f"Blast radius={structural.blast_radius}, fan-in={structural.fan_in}. "
            rationale += "Recommended two-agent pipeline: code modification followed by structured explanation verification."

        else:
            wf = "deliberative_committee_review"
            agents = [
                "ImpactAnalysisAgent",
                "CodeModifierAgent",
                "ExplanationAgent",
                "WorkFlowReviewer",
            ]
            rationale = (
                f"Target '{target}' has high complexity (score={score:.2f}). "
                f"High branching (cyclo={local.cyclomatic_complexity}) or deep nesting ({local.max_nesting_depth}). "
            )
            if structural:
                rationale += f"Significant blast radius ({structural.blast_radius} dependents, fan-in={structural.fan_in}). "
            rationale += (
                "Recommended full committee: pre-modification impact analysis, localized patch generation, "
                "explanation grounding, and reviewer verification against AST diffs."
            )

        if used_fallback:
            rationale += " [Note: Scored with local AST fallback due to absent repository context]."

        return wf, agents, rationale

    def _find_function_symbol(
        self,
        mod_struct: ModuleStructure,
        name: str,
    ) -> FunctionSymbol | None:
        """Locate FunctionSymbol matching a given name in module or class methods."""
        for fn in mod_struct.functions:
            if fn.name == name:
                return fn
        for cls in mod_struct.classes:
            for m in cls.methods:
                if m.name == name:
                    return m
        return None

    def _locate_function_node(
        self, root: Node, name: str, start_line: int
    ) -> Node | None:
        """Locate matching function_definition node in Tree-sitter tree by name and line."""
        target: Node | None = None

        def _walk(n: Node):
            nonlocal target
            if target is not None:
                return
            if n.type == "function_definition":
                id_node = n.child_by_field_name("name") or next(
                    (c for c in n.children if c.type == "identifier"), None
                )
                if (
                    id_node
                    and id_node.text.decode("utf-8") == name
                    and abs((n.start_point.row + 1) - start_line) <= 2
                ):
                    target = n
                    return
            for child in n.children:
                _walk(child)

        _walk(root)
        return target

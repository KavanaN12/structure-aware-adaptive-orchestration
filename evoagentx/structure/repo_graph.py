"""Repository Dependency Graph Builder based on AST Analysis and NetworkX.

Builds a multi-file directed dependency graph representing modules, classes,
functions, and methods, linked by imports, inheritance, calls, and containment.
"""

import os
from pathlib import Path
from typing import Any

import networkx as nx

from ..core.logging import logger
from .ast_analyzer import (
    ASTAnalyzer,
    ImportSymbol,
    ModuleStructure,
)


class RepoGraph:
    """Multi-file repository structure and dependency graph."""

    def __init__(self, root_path: str | Path, package_prefix: str | None = None):
        self.root_path = Path(root_path).resolve()
        self.package_prefix = package_prefix or ""
        self.analyzer = ASTAnalyzer()
        self.graph = nx.DiGraph()

        # Internal index structures for fast resolution
        # module_dot_path -> ModuleStructure
        self.modules: dict[str, ModuleStructure] = {}
        # module_dot_path -> relative file path string
        self.module_files: dict[str, str] = {}
        # canonical symbol path -> node ID
        self.classes: dict[str, str] = {}
        self.functions: dict[str, str] = {}
        self.methods: dict[str, str] = {}

        # Local scope symbol mappings per module:
        # module_dot_path -> { local_name: canonical_target_id }
        self.local_scope_symbols: dict[str, dict[str, str]] = {}
        # module_dot_path -> { local_alias: imported_module_dot_path }
        self.local_scope_modules: dict[str, dict[str, str]] = {}

    @classmethod
    def build(
        cls,
        root_path: str | Path,
        package_prefix: str | None = None,
        exclude_dirs: list[str] | None = None,
    ) -> "RepoGraph":
        """Factory method: scans, parses, and resolves a repository into a RepoGraph."""
        repo_graph = cls(root_path=root_path, package_prefix=package_prefix)
        repo_graph.scan_and_build(exclude_dirs=exclude_dirs)
        return repo_graph

    # -------------------------------------------------------------------------
    # Construction Pipeline
    # -------------------------------------------------------------------------

    def scan_and_build(self, exclude_dirs: list[str] | None = None) -> None:
        """Run the 3-pass build pipeline over all Python files in root_path."""
        default_excludes = {
            ".venv",
            ".cache",
            ".git",
            "__pycache__",
            "build",
            "dist",
            ".tox",
            ".pytest_cache",
        }
        if exclude_dirs:
            default_excludes.update(exclude_dirs)

        # Pass 1: Discover and parse all Python files
        py_files: list[Path] = []
        for root, dirs, files in os.walk(self.root_path):
            dirs[:] = [d for d in dirs if d not in default_excludes and not d.startswith(".")]
            for f in files:
                if f.endswith(".py"):
                    py_files.append(Path(root) / f)

        for file_path in py_files:
            rel_path = file_path.relative_to(self.root_path)
            mod_dot_path = self._file_to_module_dot_path(rel_path)
            try:
                mod_struct = self.analyzer.analyze_file(str(file_path))
                self.modules[mod_dot_path] = mod_struct
                self.module_files[mod_dot_path] = str(rel_path).replace("\\", "/")
            except Exception as e:  # noqa: BLE001
                logger.warning("Failed to analyze file {}: {}", file_path, e)
                continue

        # Pass 2: Register nodes and build symbol table
        self._register_nodes()

        # Pass 3: Resolve cross-file edges (imports, inheritance, calls)
        self._resolve_edges()

    def _file_to_module_dot_path(self, rel_path: Path) -> str:
        """Convert a relative file path to a canonical module dot path."""
        parts = list(rel_path.with_suffix("").parts)
        if parts and parts[-1] == "__init__":
            parts = parts[:-1]
        mod_path = ".".join(parts)
        if self.package_prefix and mod_path:
            return f"{self.package_prefix}.{mod_path}"
        if self.package_prefix and not mod_path:
            return self.package_prefix
        return mod_path

    def _register_nodes(self) -> None:
        """Pass 2: Add module, class, function, and method nodes to graph."""
        for mod_path, mod_struct in self.modules.items():
            file_path = self.module_files[mod_path]
            mod_node_id = f"module:{mod_path}"

            self.graph.add_node(
                mod_node_id,
                node_type="module",
                name=mod_path.split(".")[-1] if mod_path else "root",
                file_path=file_path,
                line_start=1,
                line_end=mod_struct.total_lines,
                docstring=mod_struct.docstring,
                unresolved_calls=[],
            )

            # Register classes
            for cls_sym in mod_struct.classes:
                cls_canonical = (
                    f"{mod_path}.{cls_sym.name}" if mod_path else cls_sym.name
                )
                cls_node_id = f"class:{cls_canonical}"
                self.classes[cls_canonical] = cls_node_id

                self.graph.add_node(
                    cls_node_id,
                    node_type="class",
                    name=cls_sym.name,
                    file_path=file_path,
                    line_start=cls_sym.start_line,
                    line_end=cls_sym.end_line,
                    docstring=cls_sym.docstring,
                    base_classes=cls_sym.base_classes,
                    unresolved_calls=[],
                )
                # Containment edge: module contains class
                self.graph.add_edge(mod_node_id, cls_node_id, edge_type="contains")

                # Register methods
                for m_sym in cls_sym.methods:
                    m_canonical = f"{cls_canonical}.{m_sym.name}"
                    m_node_id = f"func:{m_canonical}"
                    self.methods[m_canonical] = m_node_id

                    self.graph.add_node(
                        m_node_id,
                        node_type="method",
                        name=m_sym.name,
                        file_path=file_path,
                        line_start=m_sym.start_line,
                        line_end=m_sym.end_line,
                        docstring=m_sym.docstring,
                        calls=m_sym.calls,
                        unresolved_calls=[],
                    )
                    # Containment edge: class contains method
                    self.graph.add_edge(cls_node_id, m_node_id, edge_type="contains")

            # Register module-level functions
            for fn_sym in mod_struct.functions:
                fn_canonical = f"{mod_path}.{fn_sym.name}" if mod_path else fn_sym.name
                fn_node_id = f"func:{fn_canonical}"
                self.functions[fn_canonical] = fn_node_id

                self.graph.add_node(
                    fn_node_id,
                    node_type="function",
                    name=fn_sym.name,
                    file_path=file_path,
                    line_start=fn_sym.start_line,
                    line_end=fn_sym.end_line,
                    docstring=fn_sym.docstring,
                    calls=fn_sym.calls,
                    unresolved_calls=[],
                )
                # Containment edge: module contains function
                self.graph.add_edge(mod_node_id, fn_node_id, edge_type="contains")

    def _resolve_edges(self) -> None:
        """Pass 3: Resolve imports, class inheritance, and function calls."""
        # Step A: Build local import maps for each module
        for mod_path, mod_struct in self.modules.items():
            self.local_scope_symbols[mod_path] = {}
            self.local_scope_modules[mod_path] = {}
            mod_node_id = f"module:{mod_path}"

            for imp in mod_struct.imports:
                target_mod_path = self._resolve_import_target_module(mod_path, imp)

                if imp.is_from:
                    # from target_mod_path import a, b as c
                    for name in imp.names:
                        alias = imp.aliases.get(name, name)
                        sym_canonical = (
                            f"{target_mod_path}.{name}" if target_mod_path else name
                        )
                        target_node_id = (
                            self.classes.get(sym_canonical)
                            or self.functions.get(sym_canonical)
                            or f"module:{sym_canonical}"
                        )
                        self.local_scope_symbols[mod_path][alias] = target_node_id

                    # Edge: module imports target module
                    target_mod_node = f"module:{target_mod_path}"
                    if target_mod_node in self.graph:
                        self.graph.add_edge(
                            mod_node_id, target_mod_node, edge_type="imports"
                        )
                else:
                    # import module as alias
                    imported_mod = imp.module
                    alias = imp.aliases.get(imported_mod, imported_mod.split(".")[0])
                    self.local_scope_modules[mod_path][alias] = imported_mod

                    target_mod_node = f"module:{imported_mod}"
                    if target_mod_node in self.graph:
                        self.graph.add_edge(
                            mod_node_id, target_mod_node, edge_type="imports"
                        )

        # Step B: Resolve Inheritance
        for mod_path, mod_struct in self.modules.items():
            for cls_sym in mod_struct.classes:
                cls_canonical = (
                    f"{mod_path}.{cls_sym.name}" if mod_path else cls_sym.name
                )
                child_node_id = f"class:{cls_canonical}"

                for base_name in cls_sym.base_classes:
                    base_node_id = self._resolve_symbol_in_scope(
                        mod_path, base_name, preferred_type="class"
                    )
                    if base_node_id and base_node_id in self.graph:
                        self.graph.add_edge(
                            child_node_id, base_node_id, edge_type="inherits"
                        )

        # Step C: Resolve Calls
        for mod_path, mod_struct in self.modules.items():
            # Check module-level functions
            for fn_sym in mod_struct.functions:
                fn_node_id = self.functions.get(f"{mod_path}.{fn_sym.name}")
                if fn_node_id:
                    self._resolve_calls_for_function(
                        mod_path, fn_node_id, fn_sym.calls, class_name=None
                    )

            # Check class methods
            for cls_sym in mod_struct.classes:
                cls_canonical = (
                    f"{mod_path}.{cls_sym.name}" if mod_path else cls_sym.name
                )
                for m_sym in cls_sym.methods:
                    m_node_id = self.methods.get(f"{cls_canonical}.{m_sym.name}")
                    if m_node_id:
                        self._resolve_calls_for_function(
                            mod_path, m_node_id, m_sym.calls, class_name=cls_sym.name
                        )

    def _resolve_import_target_module(
        self, current_module: str, imp: ImportSymbol
    ) -> str:
        """Resolve absolute or relative import to full canonical module dot path."""
        module_str = imp.module
        if not imp.is_from or not module_str.startswith("."):
            return module_str

        # Relative import resolution
        dots = len(module_str) - len(module_str.lstrip("."))
        rest = module_str[dots:]

        is_init = self.module_files.get(current_module, "").endswith("__init__.py")
        parts = current_module.split(".") if is_init else current_module.split(".")[:-1]

        levels_up = dots - 1
        base = (
            parts
            if levels_up == 0
            else (parts[:-levels_up] if levels_up <= len(parts) else [])
        )
        if rest:
            return ".".join(base + [rest]) if base else rest
        return ".".join(base)

    def _resolve_symbol_in_scope(
        self,
        current_module: str,
        name: str,
        preferred_type: str | None = None,
    ) -> str | None:
        """Look up a name in the current module's local definitions or imported symbols."""
        # 1. Check local scope imports
        if name in self.local_scope_symbols.get(current_module, {}):
            return self.local_scope_symbols[current_module][name]

        # 2. Check local classes in current module
        local_cls = (
            f"class:{current_module}.{name}" if current_module else f"class:{name}"
        )
        if local_cls in self.graph:
            return local_cls

        # 3. Check local functions in current module
        local_fn = f"func:{current_module}.{name}" if current_module else f"func:{name}"
        if local_fn in self.graph:
            return local_fn

        # 4. Check dotted name via imported module alias (e.g. u.helper)
        if "." in name:
            prefix, target_name = name.split(".", 1)
            if prefix in self.local_scope_modules.get(current_module, {}):
                target_mod = self.local_scope_modules[current_module][prefix]
                cand_cls = f"class:{target_mod}.{target_name}"
                if cand_cls in self.graph:
                    return cand_cls
                cand_fn = f"func:{target_mod}.{target_name}"
                if cand_fn in self.graph:
                    return cand_fn

        return None

    def _resolve_calls_for_function(
        self,
        current_module: str,
        caller_node_id: str,
        calls: list[str],
        class_name: str | None = None,
    ) -> None:
        """Resolve function call expressions or record them as unresolved."""
        unresolved: list[str] = []

        for call_expr in calls:
            resolved_node_id: str | None = None

            # Case A: self.method()
            if call_expr.startswith("self.") and class_name:
                method_name = call_expr[len("self.") :]
                resolved_node_id = self._resolve_method_in_class_hierarchy(
                    current_module, class_name, method_name
                )

            # Case B: Direct function call name()
            elif "." not in call_expr:
                resolved_node_id = self._resolve_symbol_in_scope(
                    current_module, call_expr, preferred_type="function"
                )

            # Case C: Qualified call (module.func or Class.method)
            else:
                resolved_node_id = self._resolve_symbol_in_scope(
                    current_module, call_expr
                )

            # Adjustment 1: Mark unresolved calls without guessing
            if resolved_node_id and resolved_node_id in self.graph:
                self.graph.add_edge(
                    caller_node_id,
                    resolved_node_id,
                    edge_type="calls",
                    call_expr=call_expr,
                )
            else:
                unresolved.append(call_expr)

        # Store unresolved calls in caller node attribute
        if unresolved:
            self.graph.nodes[caller_node_id]["unresolved_calls"] = unresolved

    def _resolve_method_in_class_hierarchy(
        self,
        current_module: str,
        class_name: str,
        method_name: str,
    ) -> str | None:
        """Search for a method in the current class or up its inheritance chain."""
        cand_id = (
            f"func:{current_module}.{class_name}.{method_name}"
            if current_module
            else f"func:{class_name}.{method_name}"
        )
        if cand_id in self.graph:
            return cand_id

        # Search base classes via inherits edges
        cls_node_id = (
            f"class:{current_module}.{class_name}"
            if current_module
            else f"class:{class_name}"
        )
        if cls_node_id in self.graph:
            for base_id in self.graph.successors(cls_node_id):
                edge_data = self.graph.get_edge_data(cls_node_id, base_id) or {}
                if edge_data.get("edge_type") == "inherits":
                    base_cls_name = self.graph.nodes[base_id].get("name", "")
                    base_mod_parts = base_id[len("class:") :].rsplit(".", 1)
                    base_mod = base_mod_parts[0] if len(base_mod_parts) > 1 else ""
                    found = self._resolve_method_in_class_hierarchy(
                        base_mod, base_cls_name, method_name
                    )
                    if found:
                        return found
        return None

    # -------------------------------------------------------------------------
    # Graph Query & Impact Analysis APIs
    # -------------------------------------------------------------------------

    def get_direct_dependents(
        self,
        node_id: str,
        edge_types: set[str] | None = None,
    ) -> set[str]:
        """Nodes that directly depend on node_id (immediate predecessors in dependency graph)."""
        valid_types = edge_types or {"calls", "inherits", "imports"}
        if node_id not in self.graph:
            return set()

        dependents: set[str] = set()
        for pred in self.graph.predecessors(node_id):
            edge_data = self.graph.get_edge_data(pred, node_id) or {}
            if edge_data.get("edge_type") in valid_types:
                dependents.add(pred)
        return dependents

    def get_transitive_dependents(
        self,
        node_id: str,
        max_depth: int | None = None,
        edge_types: set[str] | None = None,
    ) -> set[str]:
        """Nodes that transitively depend on node_id (blast radius of modifying node_id)."""
        valid_types = edge_types or {"calls", "inherits", "imports"}
        if node_id not in self.graph:
            return set()

        visited: set[str] = set()
        queue: list[tuple[str, int]] = [(node_id, 0)]

        while queue:
            curr, depth = queue.pop(0)
            if max_depth is not None and depth >= max_depth:
                continue

            for pred in self.graph.predecessors(curr):
                edge_data = self.graph.get_edge_data(pred, curr) or {}
                if edge_data.get("edge_type") in valid_types and pred not in visited:
                    visited.add(pred)
                    queue.append((pred, depth + 1))

        return visited

    def get_direct_dependencies(
        self,
        node_id: str,
        edge_types: set[str] | None = None,
    ) -> set[str]:
        """Nodes that node_id directly depends on (immediate successors in dependency graph)."""
        valid_types = edge_types or {"calls", "inherits", "imports"}
        if node_id not in self.graph:
            return set()

        dependencies: set[str] = set()
        for succ in self.graph.successors(node_id):
            edge_data = self.graph.get_edge_data(node_id, succ) or {}
            if edge_data.get("edge_type") in valid_types:
                dependencies.add(succ)
        return dependencies

    def get_transitive_dependencies(
        self,
        node_id: str,
        max_depth: int | None = None,
        edge_types: set[str] | None = None,
    ) -> set[str]:
        """Nodes that node_id transitively requires (prerequisite context)."""
        valid_types = edge_types or {"calls", "inherits", "imports"}
        if node_id not in self.graph:
            return set()

        visited: set[str] = set()
        queue: list[tuple[str, int]] = [(node_id, 0)]

        while queue:
            curr, depth = queue.pop(0)
            if max_depth is not None and depth >= max_depth:
                continue

            for succ in self.graph.successors(curr):
                edge_data = self.graph.get_edge_data(curr, succ) or {}
                if edge_data.get("edge_type") in valid_types and succ not in visited:
                    visited.add(succ)
                    queue.append((succ, depth + 1))

        return visited

    def detect_import_cycles(self) -> list[list[str]]:
        """Adjustment 3: Detect circular dependencies specifically in module-import graph."""
        import_edges = [
            (u, v)
            for u, v, d in self.graph.edges(data=True)
            if d.get("edge_type") == "imports"
            and self.graph.nodes[u].get("node_type") == "module"
            and self.graph.nodes[v].get("node_type") == "module"
        ]
        subgraph = self.graph.edge_subgraph(import_edges)
        return list(nx.simple_cycles(subgraph))

    def detect_call_cycles(self) -> list[list[str]]:
        """Adjustment 3: Detect circular dependencies specifically in function call graph."""
        call_edges = [
            (u, v)
            for u, v, d in self.graph.edges(data=True)
            if d.get("edge_type") == "calls"
        ]
        subgraph = self.graph.edge_subgraph(call_edges)
        return list(nx.simple_cycles(subgraph))

    def find_call_paths(self, source_func: str, target_func: str) -> list[list[str]]:
        """Find execution call paths linking an entrypoint to a target callee."""
        if source_func not in self.graph or target_func not in self.graph:
            return []

        call_edges = [
            (u, v)
            for u, v, d in self.graph.edges(data=True)
            if d.get("edge_type") == "calls"
        ]
        subgraph = self.graph.edge_subgraph(call_edges)
        try:
            return list(nx.all_shortest_paths(subgraph, source_func, target_func))
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

    def get_metrics(self, node_id: str | None = None) -> dict[str, Any]:
        """Get structural graph metrics for a specific node or the entire repository."""
        if node_id is not None:
            if node_id not in self.graph:
                return {}
            direct_dep = self.get_direct_dependents(node_id)
            direct_req = self.get_direct_dependencies(node_id)
            trans_dep = self.get_transitive_dependents(node_id)
            trans_req = self.get_transitive_dependencies(node_id)
            unresolved = self.graph.nodes[node_id].get("unresolved_calls", [])

            return {
                "node_id": node_id,
                "node_type": self.graph.nodes[node_id].get("node_type"),
                "fan_in": len(direct_dep),
                "fan_out": len(direct_req),
                "blast_radius_size": len(trans_dep),
                "transitive_requirements_size": len(trans_req),
                "unresolved_calls_count": len(unresolved),
            }

        # Repository-wide metrics
        edge_types_count: dict[str, int] = {}
        for _, _, d in self.graph.edges(data=True):
            e_type = d.get("edge_type", "unknown")
            edge_types_count[e_type] = edge_types_count.get(e_type, 0) + 1

        return {
            "total_nodes": self.graph.number_of_nodes(),
            "total_edges": self.graph.number_of_edges(),
            "edge_types": edge_types_count,
            "import_cycles_count": len(self.detect_import_cycles()),
            "call_cycles_count": len(self.detect_call_cycles()),
        }

    def get_all_unresolved_calls(self) -> dict[str, list[str]]:
        """Return all unresolved calls across the repository."""
        unresolved: dict[str, list[str]] = {}
        for n, data in self.graph.nodes(data=True):
            calls = data.get("unresolved_calls", [])
            if calls:
                unresolved[n] = calls
        return unresolved

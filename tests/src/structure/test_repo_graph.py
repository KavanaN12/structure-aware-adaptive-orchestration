"""Unit tests for RepoGraph in evoagentx.structure."""

import pytest

from evoagentx.structure.repo_graph import RepoGraph


@pytest.fixture
def mini_repo(tmp_path):
    """Create a temporary multi-file repository for testing."""
    pkg = tmp_path / "pkg"
    pkg.mkdir()

    # 1. pkg/__init__.py
    (pkg / "__init__.py").write_text("", encoding="utf-8")

    # 2. pkg/models.py
    models_code = """
class BaseModel:
    def save(self):
        return "base_save"

class IndependentModel:
    pass
"""
    (pkg / "models.py").write_text(models_code, encoding="utf-8")

    # 3. pkg/utils.py
    utils_code = """
def log_message(msg: str) -> None:
    pass

def helper_calc(val: int) -> int:
    return val * 2
"""
    (pkg / "utils.py").write_text(utils_code, encoding="utf-8")

    # 4. pkg/service.py
    service_code = """
from .models import BaseModel
from .utils import log_message, helper_calc

class UserService(BaseModel):
    def save(self):
        log_message("saving")
        val = self.calculate(5)
        return val

    def calculate(self, x: int) -> int:
        return helper_calc(x)
"""
    (pkg / "service.py").write_text(service_code, encoding="utf-8")

    # 5. pkg/controller.py
    controller_code = """
from .service import UserService

def handle_request():
    service = UserService()
    # Unresolved static call
    unknown_external_func()
    return True
"""
    (pkg / "controller.py").write_text(controller_code, encoding="utf-8")

    return pkg


def test_node_and_edge_generation(mini_repo):
    """Verify that modules, classes, and functions become exact graph nodes with correct edges."""
    rg = RepoGraph.build(root_path=mini_repo, package_prefix="pkg")
    g = rg.graph

    # Assert expected module nodes
    assert "module:pkg.models" in g
    assert "module:pkg.utils" in g
    assert "module:pkg.service" in g
    assert "module:pkg.controller" in g

    # Assert expected class nodes
    assert "class:pkg.models.BaseModel" in g
    assert "class:pkg.service.UserService" in g

    # Assert expected function / method nodes
    assert "func:pkg.utils.log_message" in g
    assert "func:pkg.utils.helper_calc" in g
    assert "func:pkg.service.UserService.save" in g
    assert "func:pkg.service.UserService.calculate" in g
    assert "func:pkg.controller.handle_request" in g

    # Verify containment edges
    assert g.has_edge("module:pkg.service", "class:pkg.service.UserService")
    assert (
        g.get_edge_data("module:pkg.service", "class:pkg.service.UserService")[
            "edge_type"
        ]
        == "contains"
    )
    assert g.has_edge(
        "class:pkg.service.UserService", "func:pkg.service.UserService.save"
    )

    # Verify inheritance edge
    assert g.has_edge("class:pkg.service.UserService", "class:pkg.models.BaseModel")
    assert (
        g.get_edge_data("class:pkg.service.UserService", "class:pkg.models.BaseModel")[
            "edge_type"
        ]
        == "inherits"
    )

    # Verify cross-file call edges
    assert g.has_edge("func:pkg.service.UserService.save", "func:pkg.utils.log_message")
    assert (
        g.get_edge_data(
            "func:pkg.service.UserService.save", "func:pkg.utils.log_message"
        )["edge_type"]
        == "calls"
    )

    assert g.has_edge(
        "func:pkg.service.UserService.save", "func:pkg.service.UserService.calculate"
    )
    assert g.has_edge(
        "func:pkg.service.UserService.calculate", "func:pkg.utils.helper_calc"
    )


def test_unresolved_calls_marked_without_guessing(mini_repo):
    """Adjustment 1: Verify unresolved calls are marked in node attributes and no guessed edges exist."""
    rg = RepoGraph.build(root_path=mini_repo, package_prefix="pkg")
    g = rg.graph

    # handle_request calls unknown_external_func()
    caller_node = "func:pkg.controller.handle_request"
    assert caller_node in g

    # Must record in unresolved_calls
    unresolved = g.nodes[caller_node].get("unresolved_calls", [])
    assert "unknown_external_func" in unresolved

    # Must NOT create speculative edges to unknown nodes
    for succ in g.successors(caller_node):
        assert "unknown" not in succ

    all_unresolved = rg.get_all_unresolved_calls()
    assert caller_node in all_unresolved
    assert "unknown_external_func" in all_unresolved[caller_node]


def test_direct_and_transitive_dependents_separate(mini_repo):
    """Adjustment 2: Verify direct dependents and transitive dependents are accurately separated."""
    rg = RepoGraph.build(root_path=mini_repo, package_prefix="pkg")

    target = "func:pkg.utils.helper_calc"

    # 1. Direct dependents: only UserService.calculate directly calls helper_calc
    direct_deps = rg.get_direct_dependents(target)
    assert direct_deps == {"func:pkg.service.UserService.calculate"}

    # 2. Transitive dependents: UserService.save calls calculate, which calls helper_calc
    trans_deps = rg.get_transitive_dependents(target)
    assert "func:pkg.service.UserService.calculate" in trans_deps
    assert "func:pkg.service.UserService.save" in trans_deps

    # 3. Max depth limit: depth=1 should equal direct dependents
    trans_deps_depth1 = rg.get_transitive_dependents(target, max_depth=1)
    assert trans_deps_depth1 == {"func:pkg.service.UserService.calculate"}


def test_direct_and_transitive_dependencies(mini_repo):
    """Verify direct dependencies and transitive dependencies query methods."""
    rg = RepoGraph.build(root_path=mini_repo, package_prefix="pkg")

    source = "func:pkg.service.UserService.save"

    # Direct dependencies of UserService.save: log_message and calculate
    direct_reqs = rg.get_direct_dependencies(source)
    assert "func:pkg.utils.log_message" in direct_reqs
    assert "func:pkg.service.UserService.calculate" in direct_reqs
    assert "func:pkg.utils.helper_calc" not in direct_reqs

    # Transitive dependencies should also include helper_calc (called by calculate)
    trans_reqs = rg.get_transitive_dependencies(source)
    assert "func:pkg.utils.helper_calc" in trans_reqs


def test_cycle_detection_separate_import_and_call(tmp_path):
    """Adjustment 3: Detect circular dependencies specifically in module imports vs function calls."""
    cycle_pkg = tmp_path / "cycle_pkg"
    cycle_pkg.mkdir()
    (cycle_pkg / "__init__.py").write_text("", encoding="utf-8")

    # Module A imports Module B, and Module B imports Module A (Import Cycle)
    (cycle_pkg / "mod_a.py").write_text("import cycle_pkg.mod_b\n", encoding="utf-8")
    (cycle_pkg / "mod_b.py").write_text("import cycle_pkg.mod_a\n", encoding="utf-8")

    # Function call cycle: func1 calls func2, func2 calls func1 (Call Cycle in same file)
    code_call_cycle = """
def rec_a():
    return rec_b()

def rec_b():
    return rec_a()
"""
    (cycle_pkg / "call_cycle.py").write_text(code_call_cycle, encoding="utf-8")

    rg = RepoGraph.build(root_path=cycle_pkg, package_prefix="cycle_pkg")

    # 1. Module import cycles must isolate mod_a <-> mod_b
    import_cycles = rg.detect_import_cycles()
    assert len(import_cycles) == 1
    cycle_mods = set(import_cycles[0])
    assert cycle_mods == {"module:cycle_pkg.mod_a", "module:cycle_pkg.mod_b"}

    # 2. Function call cycles must isolate rec_a <-> rec_b
    call_cycles = rg.detect_call_cycles()
    assert len(call_cycles) == 1
    cycle_funcs = set(call_cycles[0])
    assert cycle_funcs == {
        "func:cycle_pkg.call_cycle.rec_a",
        "func:cycle_pkg.call_cycle.rec_b",
    }


def test_find_call_paths(mini_repo):
    """Verify call path finding between two functions."""
    rg = RepoGraph.build(root_path=mini_repo, package_prefix="pkg")

    source = "func:pkg.service.UserService.save"
    target = "func:pkg.utils.helper_calc"

    paths = rg.find_call_paths(source, target)
    assert len(paths) == 1
    assert paths[0] == [
        "func:pkg.service.UserService.save",
        "func:pkg.service.UserService.calculate",
        "func:pkg.utils.helper_calc",
    ]


def test_graph_metrics(mini_repo):
    """Verify metric reporting at both node and repository levels."""
    rg = RepoGraph.build(root_path=mini_repo, package_prefix="pkg")

    # Node-level metrics
    node_metrics = rg.get_metrics("func:pkg.service.UserService.save")
    assert node_metrics["node_id"] == "func:pkg.service.UserService.save"
    assert node_metrics["node_type"] == "method"
    assert node_metrics["fan_out"] == 2  # calls log_message & calculate

    # Repo-level metrics
    repo_metrics = rg.get_metrics()
    assert repo_metrics["total_nodes"] > 5
    assert repo_metrics["total_edges"] > 5
    assert "calls" in repo_metrics["edge_types"]
    assert "inherits" in repo_metrics["edge_types"]
    assert "contains" in repo_metrics["edge_types"]
    assert "imports" in repo_metrics["edge_types"]

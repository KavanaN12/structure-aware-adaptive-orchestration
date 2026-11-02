"""Unit tests for ASTAnalyzer in evoagentx.structure."""

import pytest

from evoagentx.structure.ast_analyzer import (
    ASTAnalyzer,
    ASTDiff,
    ClassSymbol,
    FunctionSymbol,
    ModuleStructure,
    ParseError,
)


@pytest.fixture
def analyzer():
    return ASTAnalyzer()


# -----------------------------------------------------------------------------
# 1. Extraction Accuracy with Manually Prepared Expected Outputs
# -----------------------------------------------------------------------------


def test_extract_function_signature_and_docstring(analyzer):
    code = '''
"""Module docstring."""

@decorator_a
@decorator_b(param="val")
def calculate_area(width: float, height: float = 10.0, *flags: bool, **kwargs: str) -> float:
    """Calculate the area of a rectangle."""
    result = multiply(width, height)
    logger.info("Area calculated")
    return result
'''
    module: ModuleStructure = analyzer.analyze_code(code)

    assert module.docstring == "Module docstring."
    assert len(module.functions) == 1
    assert not module.has_syntax_errors

    fn: FunctionSymbol = module.functions[0]
    assert fn.name == "calculate_area"
    assert fn.return_type == "float"
    assert fn.docstring == "Calculate the area of a rectangle."
    assert fn.decorators == ["decorator_a", 'decorator_b(param="val")']
    assert not fn.is_async
    assert not fn.is_generator
    assert not fn.is_method

    # Verify parameters against exact manual expectations
    params = fn.parameters
    assert len(params) == 4

    assert params[0].name == "width"
    assert params[0].type_annotation == "float"
    assert params[0].default_value is None
    assert not params[0].is_args and not params[0].is_kwargs

    assert params[1].name == "height"
    assert params[1].type_annotation == "float"
    assert params[1].default_value == "10.0"

    assert params[2].name == "flags"
    assert params[2].is_args is True

    assert params[3].name == "kwargs"
    assert params[3].is_kwargs is True

    # Verify call extraction
    assert "multiply" in fn.calls
    assert "logger.info" in fn.calls


def test_extract_async_and_generator_functions(analyzer):
    code = """
async def fetch_stream(url: str):
    data = await http_get(url)
    for item in data:
        yield item
"""
    module = analyzer.analyze_code(code)
    assert len(module.functions) == 1

    fn = module.functions[0]
    assert fn.name == "fetch_stream"
    assert fn.is_async is True
    assert fn.is_generator is True
    assert "http_get" in fn.calls


def test_extract_classes_and_methods(analyzer):
    code = '''
@dataclass
class WorkflowNode(BaseNode, Executable):
    """Represents an execution node."""
    DEFAULT_TIMEOUT: int = 60
    name: str = "node"

    @classmethod
    def create(cls, name: str) -> "WorkflowNode":
        return cls(name=name)

    def execute(self, env) -> bool:
        """Run node logic."""
        env.log("Running")
        return True
'''
    module = analyzer.analyze_code(code)
    assert len(module.classes) == 1
    assert not module.has_syntax_errors

    cls: ClassSymbol = module.classes[0]
    assert cls.name == "WorkflowNode"
    assert cls.base_classes == ["BaseNode", "Executable"]
    assert cls.docstring == "Represents an execution node."
    assert cls.decorators == ["dataclass"]

    # Verify class-level attributes
    assert "DEFAULT_TIMEOUT" in cls.attributes
    assert "name" in cls.attributes

    # Verify member methods
    assert len(cls.methods) == 2
    m1, m2 = cls.methods

    assert m1.name == "create"
    assert m1.is_method is True
    assert m1.decorators == ["classmethod"]
    assert m1.return_type == '"WorkflowNode"'

    assert m2.name == "execute"
    assert m2.is_method is True
    assert m2.docstring == "Run node logic."
    assert "env.log" in m2.calls


def test_extract_imports(analyzer):
    code = """
import os
import sys as system
from math import sqrt, pi as PI, sin
from .utils import helper
from ..core.module import BaseModule
"""
    module = analyzer.analyze_code(code)
    assert len(module.imports) == 5

    # Check normal import
    imp1 = module.imports[0]
    assert imp1.module == "os"
    assert not imp1.is_from

    # Check aliased import
    imp2 = module.imports[1]
    assert imp2.module == "sys"
    assert imp2.aliases == {"sys": "system"}

    # Check from import with alias
    imp3 = module.imports[2]
    assert imp3.module == "math"
    assert imp3.is_from is True
    assert set(imp3.names) == {"sqrt", "pi", "sin"}
    assert imp3.aliases == {"pi": "PI"}

    # Check relative imports
    imp4 = module.imports[3]
    assert imp4.module == ".utils"
    assert imp4.names == ["helper"]

    imp5 = module.imports[4]
    assert imp5.module == "..core.module"
    assert imp5.names == ["BaseModule"]


# -----------------------------------------------------------------------------
# 2. Syntax Error Reporting and Malformed Code Resilience
# -----------------------------------------------------------------------------


def test_detect_syntax_errors_and_location(analyzer):
    code = """
def valid_func():
    return 1

if True
    x = 10

def another_valid():
    return 2
"""
    module = analyzer.analyze_code(code)

    # 1. Must report syntax errors with line/column locations
    assert module.has_syntax_errors is True
    assert len(module.syntax_errors) >= 1

    err: ParseError = module.syntax_errors[0]
    assert err.line >= 5
    assert err.column >= 1
    assert len(err.error_text) > 0
    assert err.message != ""

    # 2. Must be resilient: valid functions surrounding the error are still extracted!
    func_names = [f.name for f in module.functions]
    assert "valid_func" in func_names
    assert "another_valid" in func_names


def test_detect_unclosed_token_error(analyzer):
    code = """
def broken_fn(
    pass
"""
    module = analyzer.analyze_code(code)
    assert module.has_syntax_errors is True
    assert len(module.syntax_errors) >= 1
    assert module.syntax_errors[0].line >= 2


# -----------------------------------------------------------------------------
# 3. Basic AST Diffing
# -----------------------------------------------------------------------------


def test_ast_diff_functions(analyzer):
    old_code = """
def unchanged_func():
    return 0

def removed_func():
    pass

def modify_sig(a: int) -> int:
    return a * 2

def modify_body(x):
    return x + 1
"""

    new_code = """
def unchanged_func():
    return 0

def added_func():
    return 42

def modify_sig(a: int, b: int = 1) -> int:
    return a * 2 + b

def modify_body(x):
    logger.info("Updated body")
    return x + 10
"""

    diff: ASTDiff = analyzer.diff(old_code, new_code)
    assert diff.has_changes is True

    # Added / removed functions
    added_names = [f.name for f in diff.added_functions]
    removed_names = [f.name for f in diff.removed_functions]
    assert added_names == ["added_func"]
    assert removed_names == ["removed_func"]

    # Modified functions
    mod_map = {m.name: m for m in diff.modified_functions}
    assert "modify_sig" in mod_map
    assert mod_map["modify_sig"].signature_changed is True

    assert "modify_body" in mod_map
    assert mod_map["modify_body"].body_changed is True
    assert mod_map["modify_body"].signature_changed is False


def test_ast_diff_classes(analyzer):
    old_code = """
class BaseWorker:
    def work(self):
        return 1

class OldClass:
    pass
"""

    new_code = """
class BaseWorker(NewMixin):
    def work(self):
        return 2

    def rest(self):
        pass

class NewClass:
    pass
"""

    diff = analyzer.diff(old_code, new_code)
    assert diff.has_changes is True

    assert [c.name for c in diff.added_classes] == ["NewClass"]
    assert [c.name for c in diff.removed_classes] == ["OldClass"]

    assert len(diff.modified_classes) == 1
    cls_diff = diff.modified_classes[0]
    assert cls_diff.name == "BaseWorker"
    assert cls_diff.base_classes_changed is True
    assert [m.name for m in cls_diff.added_methods] == ["rest"]
    assert [m.name for m in cls_diff.modified_methods] == ["work"]


def test_ast_diff_imports(analyzer):
    old_code = """
import os
import sys
"""
    new_code = """
import os
import math
"""
    diff = analyzer.diff(old_code, new_code)
    assert diff.has_changes is True
    assert [i.module for i in diff.added_imports] == ["math"]
    assert [i.module for i in diff.removed_imports] == ["sys"]


def test_ast_diff_no_changes(analyzer):
    code = """
import os

def run():
    return True
"""
    diff = analyzer.diff(code, code)
    assert diff.has_changes is False
    assert len(diff.added_functions) == 0
    assert len(diff.removed_functions) == 0
    assert len(diff.modified_functions) == 0
    assert len(diff.added_classes) == 0
    assert len(diff.removed_classes) == 0
    assert len(diff.modified_classes) == 0

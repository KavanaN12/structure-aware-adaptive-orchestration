"""AST Analyzer for Python code based on Tree-sitter.

Extracts structured representations of modules, classes, functions, imports,
call sites, and syntax errors, and provides basic structural diffing.
"""

import bisect
import tree_sitter_python
from pydantic import BaseModel, Field
from tree_sitter import Language, Node, Parser


class ParseError(BaseModel):
    """Represents a parsing error or missing token identified by Tree-sitter."""

    line: int = Field(description="1-based start line of the error")
    column: int = Field(description="1-based start column of the error")
    end_line: int = Field(description="1-based end line of the error")
    end_column: int = Field(description="1-based end column of the error")
    error_text: str = Field(default="", description="Snippet of text causing the error")
    is_missing: bool = Field(
        default=False, description="True if an expected syntax token was missing"
    )
    message: str = Field(description="Human-readable description of the syntax issue")


class ParameterSymbol(BaseModel):
    """Represents a parameter in a function or method signature."""

    name: str
    type_annotation: str | None = None
    default_value: str | None = None
    is_args: bool = False
    is_kwargs: bool = False

    def signature_repr(self) -> str:
        prefix = "**" if self.is_kwargs else ("*" if self.is_args else "")
        res = f"{prefix}{self.name}"
        if self.type_annotation:
            res += f": {self.type_annotation}"
        if self.default_value is not None:
            res += f" = {self.default_value}"
        return res


class FunctionSymbol(BaseModel):
    """Represents a function or method definition."""

    name: str
    parameters: list[ParameterSymbol] = Field(default_factory=list)
    return_type: str | None = None
    docstring: str | None = None
    decorators: list[str] = Field(default_factory=list)
    is_async: bool = False
    is_method: bool = False
    is_generator: bool = False
    calls: list[str] = Field(
        default_factory=list,
        description="Names of functions/methods called inside the body",
    )
    start_line: int
    end_line: int
    raw_code: str | None = None


class ClassSymbol(BaseModel):
    """Represents a class definition."""

    name: str
    base_classes: list[str] = Field(default_factory=list)
    docstring: str | None = None
    decorators: list[str] = Field(default_factory=list)
    methods: list[FunctionSymbol] = Field(default_factory=list)
    attributes: list[str] = Field(default_factory=list)
    start_line: int
    end_line: int
    raw_code: str | None = None


class ImportSymbol(BaseModel):
    """Represents an import statement."""

    module: str
    names: list[str] = Field(default_factory=list)
    aliases: dict[str, str] = Field(default_factory=dict)
    is_from: bool = False
    line: int
    raw_text: str


class ModuleStructure(BaseModel):
    """Complete structural representation of a Python module or source snippet."""

    docstring: str | None = None
    imports: list[ImportSymbol] = Field(default_factory=list)
    classes: list[ClassSymbol] = Field(default_factory=list)
    functions: list[FunctionSymbol] = Field(default_factory=list)
    has_syntax_errors: bool = False
    syntax_errors: list[ParseError] = Field(default_factory=list)
    total_lines: int = 0


class FunctionDiff(BaseModel):
    """Basic difference record for a function between two versions."""

    name: str
    signature_changed: bool = False
    body_changed: bool = False
    docstring_changed: bool = False
    old_function: FunctionSymbol
    new_function: FunctionSymbol


class ClassDiff(BaseModel):
    """Basic difference record for a class between two versions."""

    name: str
    base_classes_changed: bool = False
    docstring_changed: bool = False
    added_methods: list[FunctionSymbol] = Field(default_factory=list)
    removed_methods: list[FunctionSymbol] = Field(default_factory=list)
    modified_methods: list[FunctionDiff] = Field(default_factory=list)
    old_class: ClassSymbol
    new_class: ClassSymbol


class ASTDiff(BaseModel):
    """High-level structural difference between two code versions."""

    added_functions: list[FunctionSymbol] = Field(default_factory=list)
    removed_functions: list[FunctionSymbol] = Field(default_factory=list)
    modified_functions: list[FunctionDiff] = Field(default_factory=list)

    added_classes: list[ClassSymbol] = Field(default_factory=list)
    removed_classes: list[ClassSymbol] = Field(default_factory=list)
    modified_classes: list[ClassDiff] = Field(default_factory=list)

    added_imports: list[ImportSymbol] = Field(default_factory=list)
    removed_imports: list[ImportSymbol] = Field(default_factory=list)

    has_changes: bool = False


class ASTAnalyzer:
    """Extracts structured symbols from Python code and performs AST-level comparisons."""

    def __init__(self):
        self._language = Language(tree_sitter_python.language())
        self._parser = Parser(self._language)

    @staticmethod
    def _text(node: Node, code_bytes: bytes) -> str:
        """Safely extract text from a tree-sitter node without using node.text.

        node.text returns a slice backed by the C tree buffer which can be
        invalidated during traversal on Apple Silicon, causing SIGSEGV inside
        pydantic-core when the resulting Python str is passed to a Pydantic
        model constructor.  Using start_byte/end_byte to slice the original
        Python bytes object avoids the dangling-pointer issue entirely.
        """
        return code_bytes[node.start_byte:node.end_byte].decode("utf-8", errors="replace")

    @staticmethod
    def _build_line_starts(code_bytes: bytes) -> list[int]:
        """Precompute byte offsets of line starts for fast line and column lookups."""
        return [0] + [i + 1 for i, b in enumerate(code_bytes) if b == 10]

    @staticmethod
    def _get_line(offset: int, line_starts: list[int]) -> int:
        """Return 1-based line number for a byte offset using binary search."""
        return bisect.bisect_right(line_starts, offset)

    @staticmethod
    def _get_point(offset: int, line_starts: list[int]) -> tuple[int, int]:
        """Return 1-based (line, column) for a byte offset using binary search."""
        idx = bisect.bisect_right(line_starts, offset) - 1
        return idx + 1, offset - line_starts[idx] + 1

    def analyze_file(self, file_path: str) -> ModuleStructure:
        """Parse and analyze a Python source file from disk."""
        with open(file_path, "r", encoding="utf-8") as f:
            code = f.read()
        return self.analyze_code(code)

    def analyze_code(self, code: str) -> ModuleStructure:
        """Parse and analyze a Python source code string."""
        code_bytes = code.encode("utf-8")
        line_starts = self._build_line_starts(code_bytes)
        tree = self._parser.parse(code_bytes)
        root = tree.root_node

        # 1. Collect syntax errors
        syntax_errors = self._collect_syntax_errors(root, code_bytes, line_starts)

        # 2. Extract module docstring
        module_docstring = self._extract_docstring_from_block(root, code_bytes)

        # 3. Extract top-level components
        imports: list[ImportSymbol] = []
        classes: list[ClassSymbol] = []
        functions: list[FunctionSymbol] = []

        for child in root.children:
            if child.type in ("import_statement", "import_from_statement"):
                imports.extend(self._extract_imports(child, code_bytes, line_starts))
            elif child.type == "function_definition":
                functions.append(
                    self._extract_function(child, code_bytes, line_starts, is_method=False)
                )
            elif child.type == "class_definition":
                classes.append(self._extract_class(child, code_bytes, line_starts))
            elif child.type == "decorated_definition":
                # A decorated definition wraps a function or class
                inner = self._find_decorated_target(child)
                if inner is not None:
                    decorators = self._extract_decorators(child, code_bytes)
                    if inner.type == "function_definition":
                        fn = self._extract_function(
                            inner, code_bytes, line_starts, is_method=False, decorators=decorators
                        )
                        functions.append(fn)
                    elif inner.type == "class_definition":
                        cls_sym = self._extract_class(
                            inner, code_bytes, line_starts, decorators=decorators
                        )
                        classes.append(cls_sym)

        total_lines = len(code.splitlines()) if code else 0

        return ModuleStructure(
            docstring=module_docstring,
            imports=imports,
            classes=classes,
            functions=functions,
            has_syntax_errors=len(syntax_errors) > 0,
            syntax_errors=syntax_errors,
            total_lines=total_lines,
        )

    def diff(self, old_code: str, new_code: str) -> ASTDiff:
        """Compute basic structural difference between original and modified code versions."""
        old_struct = self.analyze_code(old_code)
        new_struct = self.analyze_code(new_code)

        # Compare functions
        old_func_map = {f.name: f for f in old_struct.functions}
        new_func_map = {f.name: f for f in new_struct.functions}

        added_functions = [
            f for name, f in new_func_map.items() if name not in old_func_map
        ]
        removed_functions = [
            f for name, f in old_func_map.items() if name not in new_func_map
        ]
        modified_functions: list[FunctionDiff] = []

        for name, old_f in old_func_map.items():
            if name in new_func_map:
                new_f = new_func_map[name]
                f_diff = self._compare_functions(old_f, new_f)
                if f_diff is not None:
                    modified_functions.append(f_diff)

        # Compare classes
        old_class_map = {c.name: c for c in old_struct.classes}
        new_class_map = {c.name: c for c in new_struct.classes}

        added_classes = [
            c for name, c in new_class_map.items() if name not in old_class_map
        ]
        removed_classes = [
            c for name, c in old_class_map.items() if name not in new_class_map
        ]
        modified_classes: list[ClassDiff] = []

        for name, old_c in old_class_map.items():
            if name in new_class_map:
                new_c = new_class_map[name]
                c_diff = self._compare_classes(old_c, new_c)
                if c_diff is not None:
                    modified_classes.append(c_diff)

        # Compare imports
        old_import_texts = {imp.raw_text.strip(): imp for imp in old_struct.imports}
        new_import_texts = {imp.raw_text.strip(): imp for imp in new_struct.imports}

        added_imports = [
            imp
            for text, imp in new_import_texts.items()
            if text not in old_import_texts
        ]
        removed_imports = [
            imp
            for text, imp in old_import_texts.items()
            if text not in new_import_texts
        ]

        has_changes = any(
            [
                added_functions,
                removed_functions,
                modified_functions,
                added_classes,
                removed_classes,
                modified_classes,
                added_imports,
                removed_imports,
            ]
        )

        return ASTDiff(
            added_functions=added_functions,
            removed_functions=removed_functions,
            modified_functions=modified_functions,
            added_classes=added_classes,
            removed_classes=removed_classes,
            modified_classes=modified_classes,
            added_imports=added_imports,
            removed_imports=removed_imports,
            has_changes=has_changes,
        )

    # -------------------------------------------------------------------------
    # Helper Extraction Methods
    # -------------------------------------------------------------------------

    def _collect_syntax_errors(
        self, root: Node, code_bytes: bytes, line_starts: list[int]
    ) -> list[ParseError]:
        """Recursively scan for ERROR and MISSING nodes in the Tree-sitter CST."""
        errors: list[ParseError] = []

        def _traverse(node: Node):
            if node.type == "ERROR" or node.is_missing:
                start_line, start_col = self._get_point(node.start_byte, line_starts)
                end_line, end_col = self._get_point(node.end_byte, line_starts)
                text = self._text(node, code_bytes) if node.end_byte > node.start_byte else ""
                msg = (
                    f"Missing expected syntax token: '{node.type}'"
                    if node.is_missing
                    else f"Syntax error near: '{text.strip()}'"
                )
                errors.append(
                    ParseError(
                        line=start_line,
                        column=start_col,
                        end_line=end_line,
                        end_column=end_col,
                        error_text=text,
                        is_missing=node.is_missing,
                        message=msg,
                    )
                )
                return  # Don't recurse into children of an ERROR node
            for child in node.children:
                _traverse(child)

        _traverse(root)
        return errors

    def _extract_docstring_from_block(
        self, node: Node, code_bytes: bytes
    ) -> str | None:
        """Extract leading docstring from a module, class, or function block."""
        for child in node.children:
            if child.type == "expression_statement":
                for sub in child.children:
                    if sub.type == "string":
                        raw = self._text(sub, code_bytes)
                        return self._clean_docstring(raw)
            elif child.type in ("comment", "line_continuation"):
                continue
            else:
                break
        return None

    @staticmethod
    def _clean_docstring(raw: str) -> str:
        """Strip surrounding quotes from a Python docstring literal."""
        raw = raw.strip()
        for quote in ('"""', "'''", '"', "'"):
            if (
                raw.startswith(quote)
                and raw.endswith(quote)
                and len(raw) >= len(quote) * 2
            ):
                return raw[len(quote) : -len(quote)].strip()
        return raw

    def _extract_imports(
        self, node: Node, code_bytes: bytes, line_starts: list[int]
    ) -> list[ImportSymbol]:
        """Extract structured ImportSymbols from import_statement or import_from_statement."""
        results: list[ImportSymbol] = []
        raw_text = self._text(node, code_bytes).strip()
        line = self._get_line(node.start_byte, line_starts)

        if node.type == "import_statement":
            for child in node.children:
                if child.type == "dotted_name":
                    results.append(
                        ImportSymbol(
                            module=self._text(child, code_bytes),
                            names=[],
                            aliases={},
                            is_from=False,
                            line=line,
                            raw_text=raw_text,
                        )
                    )
                elif child.type == "aliased_import":
                    # Form: <dotted_name> as <identifier>
                    dotted = child.child_by_field_name("name")
                    alias = child.child_by_field_name("alias")
                    mod = (
                        self._text(dotted, code_bytes)
                        if dotted
                        else self._text(child.children[0], code_bytes)
                    )
                    alias_name = (
                        self._text(alias, code_bytes)
                        if alias
                        else self._text(child.children[-1], code_bytes)
                    )
                    results.append(
                        ImportSymbol(
                            module=mod,
                            names=[],
                            aliases={mod: alias_name},
                            is_from=False,
                            line=line,
                            raw_text=raw_text,
                        )
                    )

        elif node.type == "import_from_statement":
            module_name = ""
            names: list[str] = []
            aliases: dict[str, str] = {}
            is_import_section = False

            for child in node.children:
                if child.type in ("dotted_name", "relative_import"):
                    if not is_import_section:
                        module_name = self._text(child, code_bytes)
                    else:
                        names.append(self._text(child, code_bytes))
                elif child.type == "import":
                    is_import_section = True
                elif is_import_section:
                    if child.type == "identifier":
                        names.append(self._text(child, code_bytes))
                    elif child.type == "aliased_import":
                        d_name = child.child_by_field_name("name")
                        d_alias = child.child_by_field_name("alias")
                        orig = (
                            self._text(d_name, code_bytes)
                            if d_name
                            else self._text(child.children[0], code_bytes)
                        )
                        al = (
                            self._text(d_alias, code_bytes)
                            if d_alias
                            else self._text(child.children[-1], code_bytes)
                        )
                        names.append(orig)
                        aliases[orig] = al
                    elif child.type == "wildcard_import":
                        names.append("*")

            results.append(
                ImportSymbol(
                    module=module_name,
                    names=names,
                    aliases=aliases,
                    is_from=True,
                    line=line,
                    raw_text=raw_text,
                )
            )

        return results

    def _extract_decorators(self, decorated_node: Node, code_bytes: bytes) -> list[str]:
        """Extract decorator strings from a decorated_definition node."""
        decorators: list[str] = []
        for child in decorated_node.children:
            if child.type == "decorator":
                text = self._text(child, code_bytes).lstrip("@").strip()
                decorators.append(text)
        return decorators

    def _find_decorated_target(self, decorated_node: Node) -> Node | None:
        """Find the inner function_definition or class_definition in a decorated_definition."""
        for child in decorated_node.children:
            if child.type in ("function_definition", "class_definition"):
                return child
        return None

    def _extract_function(
        self,
        node: Node,
        code_bytes: bytes,
        line_starts: list[int],
        is_method: bool = False,
        decorators: list[str] | None = None,
    ) -> FunctionSymbol:
        """Extract a FunctionSymbol from a function_definition node."""
        name = ""
        parameters: list[ParameterSymbol] = []
        return_type: str | None = None
        is_async = any(c.type == "async" for c in node.children)
        raw_code = self._text(node, code_bytes)

        # Extract name, parameters, return type
        for child in node.children:
            if child.type == "identifier":
                name = self._text(child, code_bytes)
            elif child.type == "parameters":
                parameters = self._extract_parameters(child, code_bytes)
            elif child.type == "type":
                return_type = self._text(child, code_bytes)

        # Extract docstring and check generator / calls from body block
        docstring = None
        calls: list[str] = []
        is_generator = False

        block_node = node.child_by_field_name("body")
        if block_node is None:
            # Fallback search for block
            for child in node.children:
                if child.type == "block":
                    block_node = child
                    break

        if block_node is not None:
            docstring = self._extract_docstring_from_block(block_node, code_bytes)
            calls = self._extract_calls_from_node(block_node, code_bytes)
            is_generator = self._check_is_generator(block_node)

        start_line = self._get_line(node.start_byte, line_starts)
        end_line = self._get_line(node.end_byte, line_starts)

        return FunctionSymbol(
            name=name,
            parameters=parameters,
            return_type=return_type,
            docstring=docstring,
            decorators=decorators or [],
            is_async=is_async,
            is_method=is_method,
            is_generator=is_generator,
            calls=calls,
            start_line=start_line,
            end_line=end_line,
            raw_code=raw_code,
        )

    def _extract_parameters(
        self, params_node: Node, code_bytes: bytes
    ) -> list[ParameterSymbol]:
        """Parse function parameters into strongly typed ParameterSymbols."""
        params: list[ParameterSymbol] = []

        for child in params_node.children:
            if child.type in (
                "(",
                ")",
                ",",
                "keyword_separator",
                "positional_separator",
            ):
                continue

            if child.type == "identifier":
                params.append(ParameterSymbol(name=self._text(child, code_bytes)))

            elif child.type == "typed_parameter":
                # Form: identifier : type  OR  *args : type  OR  **kwargs : type
                id_node = child.child_by_field_name("name") or child.children[0]
                type_node = child.child_by_field_name("type") or (
                    child.children[2] if len(child.children) >= 3 else None
                )
                raw_name = self._text(id_node, code_bytes)
                is_args = False
                is_kwargs = False
                if id_node.type == "list_splat_pattern" or (
                    raw_name.startswith("*") and not raw_name.startswith("**")
                ):
                    is_args = True
                    raw_name = raw_name.lstrip("*")
                elif id_node.type == "dictionary_splat_pattern" or raw_name.startswith(
                    "**"
                ):
                    is_kwargs = True
                    raw_name = raw_name.lstrip("*")

                p_type = self._text(type_node, code_bytes) if type_node else None
                params.append(
                    ParameterSymbol(
                        name=raw_name,
                        type_annotation=p_type,
                        is_args=is_args,
                        is_kwargs=is_kwargs,
                    )
                )

            elif child.type == "default_parameter":
                # Form: name = value
                id_node = child.child_by_field_name("name") or child.children[0]
                val_node = child.child_by_field_name("value") or (
                    child.children[2] if len(child.children) >= 3 else None
                )
                p_name = self._text(id_node, code_bytes)
                p_val = self._text(val_node, code_bytes) if val_node else None
                params.append(ParameterSymbol(name=p_name, default_value=p_val))

            elif child.type == "typed_default_parameter":
                # Form: name : type = value
                id_node = child.child_by_field_name("name") or child.children[0]
                type_node = child.child_by_field_name("type")
                val_node = child.child_by_field_name("value")
                p_name = self._text(id_node, code_bytes)
                p_type = self._text(type_node, code_bytes) if type_node else None
                p_val = self._text(val_node, code_bytes) if val_node else None
                params.append(
                    ParameterSymbol(
                        name=p_name, type_annotation=p_type, default_value=p_val
                    )
                )

            elif child.type == "list_splat_pattern":
                # Form: *args
                id_node = next(
                    (c for c in child.children if c.type == "identifier"), None
                )
                p_name = (
                    self._text(id_node, code_bytes)
                    if id_node
                    else self._text(child, code_bytes).lstrip("*")
                )
                params.append(ParameterSymbol(name=p_name, is_args=True))

            elif child.type == "dictionary_splat_pattern":
                # Form: **kwargs
                id_node = next(
                    (c for c in child.children if c.type == "identifier"), None
                )
                p_name = (
                    self._text(id_node, code_bytes)
                    if id_node
                    else self._text(child, code_bytes).lstrip("*")
                )
                params.append(ParameterSymbol(name=p_name, is_kwargs=True))

        return params

    def _extract_class(
        self,
        node: Node,
        code_bytes: bytes,
        line_starts: list[int],
        decorators: list[str] | None = None,
    ) -> ClassSymbol:
        """Extract a ClassSymbol from a class_definition node."""
        name = ""
        base_classes: list[str] = []
        methods: list[FunctionSymbol] = []
        attributes: list[str] = []
        raw_code = self._text(node, code_bytes)

        for child in node.children:
            if child.type == "identifier":
                name = self._text(child, code_bytes)
            elif child.type == "argument_list":
                for arg in child.children:
                    if arg.type not in ("(", ")", ","):
                        base_classes.append(self._text(arg, code_bytes))

        block_node = node.child_by_field_name("body")
        if block_node is None:
            for child in node.children:
                if child.type == "block":
                    block_node = child
                    break

        docstring = None
        if block_node is not None:
            docstring = self._extract_docstring_from_block(block_node, code_bytes)

            for child in block_node.children:
                if child.type == "function_definition":
                    methods.append(
                        self._extract_function(child, code_bytes, line_starts, is_method=True)
                    )
                elif child.type == "decorated_definition":
                    inner = self._find_decorated_target(child)
                    if inner is not None and inner.type == "function_definition":
                        m_decs = self._extract_decorators(child, code_bytes)
                        methods.append(
                            self._extract_function(
                                inner, code_bytes, line_starts, is_method=True, decorators=m_decs
                            )
                        )
                elif child.type == "expression_statement":
                    # Class-level attribute assignment e.g. x = 1 or x: int = 1
                    for sub in child.children:
                        if sub.type == "assignment":
                            lhs = sub.child_by_field_name("left") or sub.children[0]
                            if lhs is not None:
                                attributes.append(self._text(lhs, code_bytes))

        start_line = self._get_line(node.start_byte, line_starts)
        end_line = self._get_line(node.end_byte, line_starts)

        return ClassSymbol(
            name=name,
            base_classes=base_classes,
            docstring=docstring,
            decorators=decorators or [],
            methods=methods,
            attributes=attributes,
            start_line=start_line,
            end_line=end_line,
            raw_code=raw_code,
        )

    def _extract_calls_from_node(self, node: Node, code_bytes: bytes) -> list[str]:
        """Collect all unique function or method call expressions within an AST subtree."""
        calls: set[str] = set()
        stack = [node]

        while stack:
            cur = stack.pop()
            if cur.type == "call":
                callee = cur.child_by_field_name("function") or (
                    cur.children[0] if cur.children else None
                )
                if callee is not None:
                    calls.add(self._text(callee, code_bytes).strip())
            for child in cur.children:
                stack.append(child)

        return sorted(calls)

    def _check_is_generator(self, node: Node) -> bool:
        """Check if an AST block contains yield or yield from statements."""
        stack = [node]

        while stack:
            cur = stack.pop()
            if cur.type in ("yield", "yield_expression"):
                return True
            for child in cur.children:
                stack.append(child)

        return False

    # -------------------------------------------------------------------------
    # Diff Helpers
    # -------------------------------------------------------------------------

    def _compare_functions(
        self, old_f: FunctionSymbol, new_f: FunctionSymbol
    ) -> FunctionDiff | None:
        """Compare two versions of the same function."""
        # Signature check: parameters & return type
        old_params = [p.signature_repr() for p in old_f.parameters]
        new_params = [p.signature_repr() for p in new_f.parameters]
        sig_changed = (old_params != new_params) or (
            old_f.return_type != new_f.return_type
        )

        doc_changed = old_f.docstring != new_f.docstring
        body_changed = (old_f.raw_code != new_f.raw_code) or (
            old_f.calls != new_f.calls
        )

        if sig_changed or body_changed or doc_changed:
            return FunctionDiff(
                name=old_f.name,
                signature_changed=sig_changed,
                body_changed=body_changed,
                docstring_changed=doc_changed,
                old_function=old_f,
                new_function=new_f,
            )
        return None

    def _compare_classes(
        self, old_c: ClassSymbol, new_c: ClassSymbol
    ) -> ClassDiff | None:
        """Compare two versions of the same class."""
        bases_changed = old_c.base_classes != new_c.base_classes
        doc_changed = old_c.docstring != new_c.docstring

        old_m_map = {m.name: m for m in old_c.methods}
        new_m_map = {m.name: m for m in new_c.methods}

        added_m = [m for name, m in new_m_map.items() if name not in old_m_map]
        removed_m = [m for name, m in old_m_map.items() if name not in new_m_map]
        modified_m: list[FunctionDiff] = []

        for name, old_m in old_m_map.items():
            if name in new_m_map:
                diff = self._compare_functions(old_m, new_m_map[name])
                if diff is not None:
                    modified_m.append(diff)

        if bases_changed or doc_changed or added_m or removed_m or modified_m:
            return ClassDiff(
                name=old_c.name,
                base_classes_changed=bases_changed,
                docstring_changed=doc_changed,
                added_methods=added_m,
                removed_methods=removed_m,
                modified_methods=modified_m,
                old_class=old_c,
                new_class=new_c,
            )
        return None

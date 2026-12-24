"""Reads the structure of Python, JavaScript and TypeScript files. Source is parsed, never imported or executed."""
import ast
import re
import warnings
from dataclasses import dataclass, field

import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Node, Parser

PYTHON = {".py"}
JAVASCRIPT = {".js", ".jsx", ".mjs", ".cjs"}
TYPESCRIPT = {".ts", ".tsx"}
DEEP_SUFFIXES = PYTHON | JAVASCRIPT | TYPESCRIPT

_JS = Language(tree_sitter_javascript.language())
_TS = Language(tree_sitter_typescript.language_typescript())
_TSX = Language(tree_sitter_typescript.language_tsx())

HTTP_METHODS = {"get", "post", "put", "patch", "delete", "options", "head"}
JS_FUNCTIONS = {"function_declaration", "function_expression", "arrow_function", "method_definition",
                "generator_function_declaration"}


@dataclass
class Function:
    name: str
    start: int            # 1-based, inclusive
    end: int
    exported: bool = False
    parameters: list[str] = field(default_factory=list)


@dataclass
class Route:
    method: str
    path: str
    line: int


@dataclass
class ParsedFile:
    language: str
    functions: list[Function] = field(default_factory=list)
    class_ranges: list[tuple[str, int, int]] = field(default_factory=list)      # (name, first line, last line)
    imports: list[tuple[str, int]] = field(default_factory=list)       # (module as written, line)
    routes: list[Route] = field(default_factory=list)
    http_calls: list[tuple[str, int]] = field(default_factory=list)    # URLs this file requests
    error: tuple[str, int] | None = None                               # syntax error message and line
    tree: object | None = None                                         # ast.Module or tree_sitter Node

    @property
    def classes(self) -> list[str]:
        return [name for name, _, _ in self.class_ranges]

    @property
    def symbols(self) -> list[str]:
        return list(dict.fromkeys([*self.classes, *(f.name for f in self.functions if f.name)]))

    def function_at(self, line: int) -> Function | None:
        """The smallest function containing a line."""
        around = [f for f in self.functions if f.start <= line <= f.end]
        return min(around, key=lambda f: f.end - f.start, default=None)


def parse(text: str, suffix: str) -> ParsedFile | None:
    try:
        if suffix in PYTHON:
            return _python(text)
        if suffix in JAVASCRIPT:
            return _javascript(text, _JS, "JavaScript")
        if suffix in TYPESCRIPT:
            return _javascript(text, _TSX if suffix == ".tsx" else _TS, "TypeScript")
    except RecursionError:       # absurdly nested input
        return ParsedFile("unknown")
    return None


# ---------- Python ----------

def _python(text: str) -> ParsedFile:
    out = ParsedFile("Python")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(text)
    except (SyntaxError, ValueError) as exc:
        out.error = (getattr(exc, "msg", None) or str(exc), getattr(exc, "lineno", None) or 1)
        return out
    out.tree = tree
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
            args = [a.arg for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]]
            out.functions.append(Function(node.name, start, node.end_lineno or start, parameters=args))
            out.routes += _python_routes(node)
        elif isinstance(node, ast.ClassDef):
            out.class_ranges.append((node.name, node.lineno, node.end_lineno or node.lineno))
        elif isinstance(node, ast.Import):
            out.imports += [(a.name, node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = "." * node.level + (node.module or "")
            sep = "" if base.endswith(".") or not base else "."
            # "from app.services import users" may name a module or something inside one, so both are recorded.
            out.imports += [(f"{base}{sep}{a.name}", node.lineno) for a in node.names]
        elif isinstance(node, ast.Call):
            name = dotted(node.func)
            first = _literal(node.args[0]) if node.args else None
            if first and re.fullmatch(r"(requests|httpx|session|client)\.(get|post|put|patch|delete)", name) and _is_url(first):
                out.http_calls.append((first, node.lineno))
            elif name in {"path", "re_path"} and first is not None and len(node.args) > 1:      # Django urls.py
                out.routes.append(Route("ANY", "/" + first.lstrip("/"), node.lineno))
    out.functions.sort(key=lambda f: f.start)
    return out


def dotted(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def _literal(node: ast.AST) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _python_routes(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[Route]:
    routes = []
    for d in node.decorator_list:
        if not (isinstance(d, ast.Call) and isinstance(d.func, ast.Attribute)):
            continue
        path = _literal(d.args[0]) if d.args else next((_literal(k.value) for k in d.keywords if k.arg in {"path", "rule"}), None)
        if path is None or not (path == "" or path.startswith("/")):
            continue
        attr = d.func.attr
        if attr in HTTP_METHODS or attr == "websocket":
            routes.append(Route(attr.upper(), path or "/", d.lineno))
        elif attr == "route":                                                                   # Flask
            methods = next((k.value for k in d.keywords if k.arg == "methods"), None)
            names = [m for e in getattr(methods, "elts", []) if (m := _literal(e))] or ["GET"]
            routes += [Route(m.upper(), path, d.lineno) for m in names]
    return routes


# ---------- JavaScript and TypeScript ----------

def text_of(node: Node | None) -> str:
    return node.text.decode("utf-8", errors="replace") if node is not None and node.text else ""


def line_of(node: Node) -> int:
    return node.start_point[0] + 1


def descend(node: Node):
    """Every node below `node`, in source order. Iterative, so deep nesting cannot exhaust the stack."""
    stack = [node]
    while stack:
        current = stack.pop()
        yield current
        stack.extend(reversed(current.children))


def js_string(node: Node | None) -> str | None:
    if node is None or node.type not in {"string", "template_string"}:
        return None
    return re.sub(r"\$\{[^}]*\}", ":param", text_of(node)[1:-1])


def _is_url(value: str) -> bool:
    return value.startswith(("/", "http://", "https://", ":param/"))


def _js_name(node: Node) -> str:
    named = text_of(node.child_by_field_name("name"))
    parent = node.parent
    if named or parent is None:
        return named
    if parent.type == "variable_declarator":
        return text_of(parent.child_by_field_name("name"))
    if parent.type == "assignment_expression":
        return text_of(parent.child_by_field_name("left")).split(".")[-1]
    if parent.type in {"pair", "public_field_definition", "field_definition"}:
        return text_of(parent.child_by_field_name("key") or parent.child_by_field_name("name") or parent.child_by_field_name("property"))
    return ""


def _statement(node: Node) -> Node:
    """Widen `(req) => {}` to the whole `export const f = (req) => {}`."""
    while node.parent is not None and node.parent.type in {"variable_declarator", "lexical_declaration", "variable_declaration",
                                                          "export_statement", "assignment_expression", "expression_statement"}:
        node = node.parent
    return node


def _javascript(text: str, language: Language, name: str) -> ParsedFile:
    out = ParsedFile(name)
    root = Parser(language).parse(text.encode("utf-8")).root_node
    out.tree = root
    for node in descend(root):
        kind = node.type
        if kind in JS_FUNCTIONS:
            whole = _statement(node)
            params = node.child_by_field_name("parameters") or node.child_by_field_name("parameter")
            names = [text_of(p) for p in params.named_children] if params is not None and params.named_children else ([text_of(params)] if params is not None and params.type == "identifier" else [])
            out.functions.append(Function(_js_name(node), line_of(whole), whole.end_point[0] + 1, whole.type == "export_statement", names))
        elif kind == "class_declaration":
            out.class_ranges.append((text_of(node.child_by_field_name("name")), line_of(node), node.end_point[0] + 1))
        elif kind in {"import_statement", "export_statement"}:
            if (source := js_string(node.child_by_field_name("source"))) is not None:
                out.imports.append((source, line_of(node)))
        elif kind == "call_expression":
            _js_call(node, out)
    return out


def _js_call(node: Node, out: ParsedFile) -> None:
    fn, args = node.child_by_field_name("function"), node.child_by_field_name("arguments")
    if fn is not None and fn.type == "await_expression" and fn.named_children:     # how the grammar reads `await api.get<T>(url)`
        fn = fn.named_children[0]
    if fn is None or args is None or not args.named_children:
        return
    first = js_string(args.named_children[0])
    if first is None:
        return
    name, line = text_of(fn), line_of(node)
    if name == "require" or fn.type == "import":
        out.imports.append((first, line))
    elif name == "fetch" and _is_url(first):
        out.http_calls.append((first, line))
    elif fn.type == "member_expression":
        obj = text_of(fn.child_by_field_name("object"))
        method = text_of(fn.child_by_field_name("property"))
        if method not in HTTP_METHODS or not _is_url(first):
            return
        if re.fullmatch(r"(\w*[rR]outer|app|server|fastify|\w+Routes)", obj) and len(args.named_children) > 1:
            out.routes.append(Route(method.upper(), first, line))
        elif re.fullmatch(r"(axios|api|http|client|\w*[aA]pi|\w*[cC]lient|\w*[aA]xios\w*)", obj):
            out.http_calls.append((first, line))

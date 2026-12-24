"""Rule-based checks. They only read syntax trees and text; the project's code is never run.

The rules favour few false alarms: each one looks for a specific, well-understood pattern.
"""
import ast
import re
from collections import defaultdict
from pathlib import PurePosixPath

from app.schemas.findings import Finding
from app.schemas.project import ProjectScan
from app.services.code_parser import ParsedFile, descend, dotted, line_of, text_of
from app.services.scanner_service import LOCKFILES, ProjectFiles, dependencies
from app.utils.security import redact

MAX_PER_RULE_AND_FILE = 3
LONG_FUNCTION = 80
MANY_BRANCHES = 15
DUPLICATE_LINES = 8


def run_checks(scan: ProjectScan, files: ProjectFiles) -> tuple[list[Finding], list[str]]:
    findings: list[Finding] = []
    checked: list[str] = []
    for f in scan.files:
        parsed = files.parsed(f.path)
        if f.kind in {"source", "test", "config"}:
            findings += _secrets(f.path, files) if f.kind != "test" else []
        if parsed is None:
            continue
        checked.append(f.path)
        check = _Check(f.path, files.safe(f.path).splitlines())
        if parsed.error:
            message, line = parsed.error
            check.add("Python file has a syntax error", "High", "Bug", "Potential defect", line, f"Python could not parse this file: {message}.",
                      "A file that cannot be parsed cannot be imported or run.",
                      "Open the file at this line and fix the syntax. If the project targets Python 2, confirm that this is intended.", "High")
        elif f.kind == "source" and parsed.language == "Python":
            _python(check, parsed)
        elif f.kind == "source" and parsed.tree is not None:
            _javascript(check, parsed)
        if f.kind == "source":
            _size(check, parsed)
            _unfinished(check)
        findings += check.findings
    findings += _duplicates(scan, files) + _dependencies(scan, files)
    return findings, checked


class _Check:
    def __init__(self, path: str, lines: list[str]):
        self.path, self.lines, self.findings = path, lines, []
        self.counts: dict[str, int] = defaultdict(int)

    def add(self, title, severity, category, kind, line, description, why, next_step, confidence="High", end=None) -> None:
        self.counts[title] += 1
        if self.counts[title] > MAX_PER_RULE_AND_FILE:
            return
        end = end or line
        evidence = "\n".join(self.lines[line - 1: min(end, line + 7)])
        self.findings.append(Finding(title=title, severity=severity, category=category, kind=kind, file=self.path, line_start=line, line_end=end,
                                     description=description, why_it_matters=why, evidence=evidence[:1200], confidence=confidence,
                                     next_step=next_step, source="rule"))


# ---------- any language ----------

def _secrets(path: str, files: ProjectFiles) -> list[Finding]:
    if path.endswith((".example", ".sample", ".template")):
        return []
    text, lines = redact(files.raw(path), path)
    check = _Check(path, text.splitlines())
    for line in lines:
        check.add("Possible hard-coded secret", "High", "Security", "Security risk", line,
                  "This line appears to contain a password, key or token written directly in the file. The value is hidden here and was not sent to the model.",
                  "Anyone who can read the code can use the credential, and it stays in version history after it is removed.",
                  "Confirm whether the value is real. If it is, revoke it, issue a new one and load it from an environment variable.", "Medium")
    return check.findings


def _size(check: _Check, parsed: ParsedFile) -> None:
    for f in parsed.functions:
        length = f.end - f.start + 1
        if length > LONG_FUNCTION and f.name and not (f.name[0].isupper() and check.path.endswith(("x", ".js"))):   # JSX components are naturally long
            check.add("Very long function", "Low", "Complexity", "Code quality", f.start, f"`{f.name}` is {length} lines long.",
                      "Long functions are harder to understand, test and change safely.", "Look for steps inside it that could become separate, named functions.")


def _unfinished(check: _Check) -> None:
    for n, line in enumerate(check.lines, 1):
        if re.search(r"(#|//|/\*|\*|<!--)\s*(TODO|FIXME|XXX|HACK)\b", line):
            check.add("Unfinished work is marked in the code", "Informational", "Incomplete code", "Needs manual check", n,
                      "A comment marks this as unfinished or temporary.", "Such notes often describe missing behaviour that users may run into.",
                      "Decide whether the work is still needed, then finish it, track it or delete the note.")


def _duplicates(scan: ProjectScan, files: ProjectFiles) -> list[Finding]:
    groups: dict[str, list[tuple[str, int, int, str]]] = defaultdict(list)
    for f in scan.files:
        parsed = files.parsed(f.path) if f.kind == "source" else None
        if not parsed:
            continue
        lines = files.raw(f.path).splitlines()
        for fn in parsed.functions:
            body = [re.sub(r"\s+", " ", x).strip() for x in lines[fn.start - 1: fn.end]]
            body = [x for x in body if x and not x.startswith(("#", "//"))]
            if len(body) >= DUPLICATE_LINES:
                groups["\n".join(body)].append((f.path, fn.start, fn.end, fn.name))
    out = []
    for places in groups.values():
        places = list({(p, s): (p, s, e, n) for p, s, e, n in places}.values())     # nested functions can share a line
        if len(places) > 1:
            (path, start, end, name), others = places[0], places[1:]
            check = _Check(path, files.safe(path).splitlines())
            check.add("Duplicated function", "Low", "Duplication", "Code quality", start,
                      f"`{name or 'This function'}` is repeated in {', '.join(f'{p}:{s}' for p, s, _, _ in others[:4])}.",
                      "A fix made in one copy is easily missed in the others.", "Move the shared code to one place and import it from there.", end=end)
            out += check.findings
    return out[:15]


def _dependencies(scan: ProjectScan, files: ProjectFiles) -> list[Finding]:
    out = []
    present = {PurePosixPath(p.path).name for p in scan.excluded}
    for manifest in scan.manifests:
        check, name = _Check(manifest, files.safe(manifest).splitlines()), PurePosixPath(manifest).name
        deps = dependencies(files, manifest)
        if name.startswith("requirements"):
            loose = {d: line for d, (version, line) in deps.items() if not version}
            if loose:
                check.add("Python packages without a version", "Low", "Dependencies", "Code quality", next(iter(loose.values())),
                          f"No version is given for: {', '.join(list(loose)[:8])}{' and others' if len(loose) > 8 else ''}.",
                          "A future install can pull in an incompatible release, so the project may stop working without any change to its code.",
                          "Pin the versions that you have tested, for example with `pip freeze`.")
        elif name == "package.json" and deps:
            loose = {d: line for d, (version, line) in deps.items() if version.strip() in {"*", "latest", "x", ""}}
            if loose:
                check.add("npm packages accept any version", "Medium", "Dependencies", "Potential defect", next(iter(loose.values())),
                          f"These accept any version: {', '.join(list(loose)[:8])}.", "A new major release can break the project at the next install.",
                          "Replace the wildcard with a version range that you have tested.")
            if not present & LOCKFILES:
                check.add("No lock file was found", "Low", "Dependencies", "Needs manual check", 1, "The archive has no package-lock.json, yarn.lock or pnpm-lock.yaml.",
                          "Without a lock file, two installs can produce different dependency versions.",
                          "If the project really has none, run the package manager's install command and commit the lock file.", "Medium")
        out += check.findings
    return out


# ---------- Python ----------

def _python(check: _Check, parsed: ParsedFile) -> None:
    for node in ast.walk(parsed.tree):
        if isinstance(node, ast.ExceptHandler):
            _python_except(check, node)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            _python_function(check, node)
        elif isinstance(node, ast.Call):
            _python_call(check, node)
        elif isinstance(node, ast.Compare):
            for op, right in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Is, ast.IsNot)) and isinstance(right, ast.Constant) and isinstance(right.value, (str, int, float)) and not isinstance(right.value, bool):
                    check.add("Value compared with `is`", "Medium", "Bug", "Confirmed defect", node.lineno,
                              "`is` compares identity, not value, but it is used here with a literal.",
                              "The comparison can be false for equal values, depending on how Python stores them.", "Use `==` or `!=`.")
        elif isinstance(node, ast.Assert) and isinstance(node.test, ast.Tuple) and node.test.elts:
            check.add("Assertion can never fail", "Medium", "Bug", "Confirmed defect", node.lineno,
                      "The assertion checks a non-empty tuple, which is always true.", "The condition is never really checked.",
                      "Remove the parentheses around the condition and the message.")


def _python_except(check: _Check, node: ast.ExceptHandler) -> None:
    silent = all(isinstance(s, (ast.Pass, ast.Continue)) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant)) for s in node.body)
    broad = node.type is None or dotted(node.type) in {"Exception", "BaseException"}
    if silent and broad:
        check.add("Errors are silently ignored", "Medium", "Error handling", "Potential defect", node.lineno,
                  "This handler catches every error and does nothing with it.", "Real failures disappear, which makes problems very hard to find.",
                  "Catch only the errors you expect, and log or report the rest.", end=node.end_lineno)
    elif node.type is None and not any(isinstance(s, ast.Raise) for s in ast.walk(node)):
        check.add("Bare `except` catches everything", "Low", "Error handling", "Potential defect", node.lineno,
                  "`except:` without a type also catches KeyboardInterrupt and SystemExit.", "It can hide programming errors and make the program hard to stop.",
                  "Name the expected exceptions, or use `except Exception`.", end=node.end_lineno)


def _python_function(check: _Check, node) -> None:
    for default in [*node.args.defaults, *(d for d in node.args.kw_defaults if d)]:
        if isinstance(default, (ast.List, ast.Dict, ast.Set)):
            check.add("Mutable default argument", "Medium", "Bug", "Potential defect", node.lineno,
                      f"`{node.name}` uses a list, dict or set as a default value. Python creates it once and shares it between calls.",
                      "If the function changes the value, data from one call leaks into the next.", "Default to `None` and create the value inside the function.")
            break
    branches = sum(isinstance(n, (ast.If, ast.For, ast.While, ast.ExceptHandler, ast.BoolOp, ast.IfExp, ast.comprehension)) for n in ast.walk(node))
    if branches > MANY_BRANCHES:
        check.add("Function has many branches", "Low", "Complexity", "Code quality", node.lineno, f"`{node.name}` contains {branches} branches and loops.",
                  "Many paths make a function hard to test completely.", "Split it by responsibility, or replace condition chains with a lookup.")


def _sql_text(node: ast.AST) -> bool:
    """A string built from variables that reads like SQL."""
    if isinstance(node, ast.JoinedStr):
        text, dynamic = "".join(v.value for v in node.values if isinstance(v, ast.Constant)), any(isinstance(v, ast.FormattedValue) for v in node.values)
    elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        text = " ".join(n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str))
        dynamic = any(isinstance(n, (ast.Name, ast.Attribute, ast.Call, ast.Subscript)) for n in ast.walk(node))
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format" and isinstance(node.func.value, ast.Constant):
        text, dynamic = str(node.func.value.value), True
    else:
        return False
    return dynamic and re.search(r"\b(select\b.+\bfrom|insert\s+into|update\b.+\bset|delete\s+from)\b", text, re.I | re.S) is not None


def _python_call(check: _Check, node: ast.Call) -> None:
    name, line, end = dotted(node.func), node.lineno, node.end_lineno
    keywords = {k.arg: k.value for k in node.keywords}
    is_true = lambda key: isinstance(keywords.get(key), ast.Constant) and keywords[key].value is True      # noqa: E731
    constant = bool(node.args) and isinstance(node.args[0], ast.Constant)
    if name in {"eval", "exec"} and node.args and not constant:
        check.add(f"`{name}` runs dynamic code", "High", "Security", "Security risk", line, f"`{name}` executes whatever text it receives.",
                  "If any part of that text comes from a user, they can run their own code.", "Use a safe parser such as `ast.literal_eval` or `json.loads`, or an explicit lookup.", end=end)
    elif name.startswith("subprocess.") and is_true("shell") and not constant or name in {"os.system", "os.popen"} and node.args and not constant:
        check.add("Shell command built from variables", "High", "Security", "Security risk", line, "A command assembled at run time is passed to the system shell.",
                  "Special characters in an input could run extra commands.", "Pass the command as a list of arguments without `shell=True`.", end=end)
    elif name.split(".")[-1] in {"execute", "executemany", "raw", "text"} and node.args and _sql_text(node.args[0]):
        check.add("SQL query built from variables", "High", "Security", "Security risk", line, "The query text is assembled from variables instead of using parameters.",
                  "If a value comes from a user, they can change the query (SQL injection).", "Put placeholders in the query and pass the values separately.", end=end)
    elif name in {"yaml.load"} and "Loader" not in keywords and len(node.args) < 2:
        check.add("Unsafe YAML loading", "Medium", "Security", "Security risk", line, "`yaml.load` is called without choosing a safe loader.",
                  "Older PyYAML versions can create arbitrary objects from the file, and newer ones raise an error here.", "Use `yaml.safe_load`.")
    elif name in {"pickle.load", "pickle.loads"}:
        check.add("Pickle data is loaded", "Medium", "Security", "Needs manual check", line, "Loading pickle data can run code contained in that data.",
                  "This is dangerous if the data can come from outside the application.", "Confirm that the data is always trusted, or use JSON.", "Medium")
    elif re.fullmatch(r"requests\.(get|post|put|patch|delete|head|request)", name) and "timeout" not in keywords and None not in keywords:
        check.add("HTTP request without a timeout", "Medium", "Error handling", "Potential defect", line, "`requests` waits forever by default when a server does not answer.",
                  "One slow server can block the application.", "Add a `timeout=` value.", end=end)
    elif name.endswith(".run") and is_true("debug"):
        check.add("Debug mode is switched on in code", "Medium", "Configuration", "Security risk", line, "The application is started with `debug=True`.",
                  "In production, the Flask debugger shows internal details and can let visitors run code.", "Read the setting from the environment, with debug off by default.")
    elif is_true("allow_credentials") and isinstance(keywords.get("allow_origins"), ast.List) and any(isinstance(e, ast.Constant) and e.value == "*" for e in keywords["allow_origins"].elts):
        check.add("Any website may send requests with credentials", "Medium", "Security", "Security risk", line, "CORS allows every origin together with credentials.",
                  "Another website may be able to act as a signed-in visitor.", "List the exact origins that need access.", end=end)
    if any(k == "verify" and isinstance(v, ast.Constant) and v.value is False for k, v in keywords.items()) and re.match(r"(requests|httpx)\.", name):
        check.add("Certificate checks are switched off", "High", "Security", "Security risk", line, "`verify=False` accepts any TLS certificate.",
                  "Someone on the network can read or change the traffic.", "Remove `verify=False`, or pass the path of your own certificate authority.")


# ---------- JavaScript and TypeScript ----------

def _uses_error_wrapper(parsed: ParsedFile) -> bool:
    return any("express-async" in module or "asyncHandler" in module or "catchAsync" in module for module, _ in parsed.imports)


def _javascript(check: _Check, parsed: ParsedFile) -> None:
    express = any(module == "express" for module, _ in parsed.imports)
    for node in descend(parsed.tree):
        kind, line, end = node.type, line_of(node), node.end_point[0] + 1
        if kind == "catch_clause":
            body = node.child_by_field_name("body")
            if body is not None and not body.named_children:
                check.add("Errors are silently ignored", "Medium", "Error handling", "Potential defect", line, "This `catch` block is empty.",
                          "Failures disappear, which makes problems very hard to find.", "Log the error, show it to the user or rethrow it.", end=end)
        elif kind == "call_expression":
            name = text_of(node.child_by_field_name("function"))
            args = node.child_by_field_name("arguments")
            first = args.named_children[0] if args is not None and args.named_children else None
            if name == "eval" and first is not None and first.type != "string":
                check.add("`eval` runs dynamic code", "High", "Security", "Security risk", line, "`eval` executes whatever text it receives.",
                          "If any part of that text comes from a user, they can run their own code.", "Use `JSON.parse` or an explicit lookup.")
            elif name == "cors" and express and (first is None or re.search(r"origin\s*:\s*['\"]\*['\"]", text_of(first))):
                check.add("API accepts requests from any website", "Low", "Configuration", "Needs manual check", line, "`cors()` is used without limiting the allowed origins.",
                          "Any website can call this API from a visitor's browser.", "If the API is not public, list the allowed origins.")
            elif re.search(r"\.(query|execute)$", name) and first is not None and first.type == "template_string" and "${" in text_of(first) \
                    and re.search(r"\b(select\b.+\bfrom|insert\s+into|update\b.+\bset|delete\s+from)\b", text_of(first), re.I | re.S):
                check.add("SQL query built from variables", "High", "Security", "Security risk", line, "The query text contains inserted values instead of parameters.",
                          "If a value comes from a user, they can change the query (SQL injection).", "Use placeholders and pass the values separately.", end=end)
        elif kind == "jsx_attribute" and text_of(node).startswith("dangerouslySetInnerHTML"):
            check.add("Raw HTML is inserted into the page", "Medium", "Security", "Needs manual check", line, "`dangerouslySetInnerHTML` skips React's escaping.",
                      "Untrusted HTML could run scripts in a visitor's browser.", "Confirm that the HTML is trusted, or clean it with a sanitizer.", "Medium")
        elif kind == "assignment_expression" and re.search(r"\.(innerHTML|outerHTML)$", text_of(node.child_by_field_name("left"))):
            right = node.child_by_field_name("right")
            if right is not None and right.type != "string" and not (right.type == "template_string" and "${" not in text_of(right)):
                check.add("Raw HTML is inserted into the page", "Medium", "Security", "Security risk", line, "A dynamic value is assigned to `innerHTML`.",
                          "If the value contains user input, it can run scripts in a visitor's browser.", "Use `textContent`, or clean the HTML first.", "Medium")
        elif kind in {"arrow_function", "function_expression", "function_declaration"} and not _uses_error_wrapper(parsed):
            _express_handler(check, node, parsed)


def _express_handler(check: _Check, node, parsed: ParsedFile) -> None:
    """An async (req, res) handler that awaits something outside any try block."""
    if not text_of(node).startswith("async"):
        return
    params = node.child_by_field_name("parameters")
    names = [re.split(r"[:?]", text_of(p))[0].strip() for p in params.named_children] if params is not None else []
    if names[:2] not in (["req", "res"], ["request", "response"], ["_req", "res"], ["_", "res"]):
        return
    parent = node.parent
    if parent is not None and parent.type == "arguments" and re.search(r"(async|catch|wrap)\w*$", text_of(parent.parent.child_by_field_name("function")), re.I):
        return                         # wrapped in an error-handling helper
    body = node.child_by_field_name("body")
    unprotected = next((n for n in descend(body) if n.type == "await_expression" and not _inside_try(n, body) and not _has_catch(n)), None) if body is not None else None
    if unprotected is not None:
        check.add("Request handler does not handle failures", "Medium", "Error handling", "Potential defect", line_of(node),
                  f"This async handler awaits an operation at line {line_of(unprotected)} outside any `try` block.",
                  "In Express 4, a rejected promise here leaves the request without a reply and can stop the Node process. Express 5 forwards it to the error handler.",
                  "Wrap the handler in `try/catch`, or use an async error wrapper. Check which Express version is installed.", "Medium", end=node.end_point[0] + 1)


def _has_catch(node) -> bool:
    """`await something().catch(...)`"""
    call = node.named_children[0] if node.named_children else None
    fn = call.child_by_field_name("function") if call is not None and call.type == "call_expression" else None
    return fn is not None and text_of(fn.child_by_field_name("property")) == "catch"


def _inside_try(node, limit) -> bool:
    while node is not None and node != limit:
        parent = node.parent
        if parent is not None and parent.type == "try_statement" and parent.child_by_field_name("body") == node:
            return True
        node = parent
    return False

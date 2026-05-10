import ast
import re


def ast_analyzer(code: str) -> dict:
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return {"error": str(exc), "findings": []}

    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(
                {
                    "type": "exception_swallowing",
                    "line": node.lineno,
                    "detail": "Bare except catches all exceptions",
                }
            )
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for default in node.args.defaults:
                if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        {
                            "type": "mutable_default",
                            "line": node.lineno,
                            "detail": f"{node.name} has a mutable default argument",
                        }
                    )
        if isinstance(node, ast.Compare):
            for op, comp in zip(node.ops, node.comparators):
                if (
                    isinstance(op, (ast.Eq, ast.NotEq))
                    and isinstance(comp, ast.Constant)
                    and comp.value is None
                ):
                    findings.append(
                        {
                            "type": "none_check",
                            "line": node.lineno,
                            "detail": "Use 'is None' / 'is not None' comparisons",
                        }
                    )
    return {"findings": findings}


def pattern_matcher(code: str) -> dict:
    findings = []
    lines = code.splitlines()
    patterns = [
        (r"\bopen\s*\(", "resource_leak", "File opened - verify context manager use"),
        (
            r"(?i)(password|secret|api_key|token)\s*=\s*[\"'][^\"']{4,}[\"']",
            "hardcoded_secret",
            "Possible hardcoded credential",
        ),
        (r"\b(eval|exec)\s*\(", "security", "eval/exec can lead to code execution risks"),
    ]
    for i, line in enumerate(lines, 1):
        for regex, issue_type, detail in patterns:
            if re.search(regex, line):
                findings.append(
                    {"type": issue_type, "line": i, "detail": detail, "snippet": line.strip()}
                )
    return {"findings": findings}


def security_scanner(code: str) -> dict:
    findings = []
    lines = code.splitlines()
    patterns = [
        (
            r"execute\s*\(.*\+|execute\s*\(.*format",
            "sql_injection",
            "Possible SQL injection - use parameterized queries",
        ),
        (r"subprocess.*shell\s*=\s*True", "security", "shell=True may allow command injection"),
        (r"pickle\.loads?\s*\(", "security", "pickle.loads on untrusted data can lead to RCE"),
        (r"(?i)\bmd5\b|\bsha1\b", "weak_crypto", "MD5/SHA1 are weak for security use"),
    ]
    for i, line in enumerate(lines, 1):
        for regex, issue_type, detail in patterns:
            if re.search(regex, line):
                findings.append({"type": issue_type, "line": i, "detail": detail})
    return {"findings": findings}


def complexity_checker(code: str) -> dict:
    results = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"results": []}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            complexity = 1
            for child in ast.walk(node):
                if isinstance(child, (ast.If, ast.While, ast.For, ast.ExceptHandler, ast.With)):
                    complexity += 1
            results.append(
                {
                    "function": node.name,
                    "line": node.lineno,
                    "complexity": complexity,
                    "flag": complexity > 7,
                }
            )
    return {"results": results}


def type_inference(code: str) -> dict:
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"findings": []}
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            findings.append(
                {
                    "type": "division_by_zero",
                    "line": node.lineno,
                    "detail": "Division detected - check denominator for zero/empty cases",
                }
            )
    return {"findings": findings}


def documentation_checker(code: str) -> dict:
    findings = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return {"findings": []}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            has_doc = (
                node.body
                and isinstance(node.body[0], ast.Expr)
                and isinstance(node.body[0].value, ast.Constant)
            )
            if not has_doc and len(node.body) > 3:
                findings.append(
                    {
                        "type": "missing_docstring",
                        "line": node.lineno,
                        "detail": f"Function {node.name} has no docstring",
                    }
                )
    return {"findings": findings}


TOOL_REGISTRY = {
    "ast_analyzer": {
        "fn": ast_analyzer,
        "description": "Finds structural Python problems: bare excepts, mutable defaults, None checks.",
    },
    "pattern_matcher": {
        "fn": pattern_matcher,
        "description": "Regex patterns for resource leaks, secrets, eval/exec.",
    },
    "security_scanner": {
        "fn": security_scanner,
        "description": "SQL injection, shell injection, unsafe pickle, weak crypto.",
    },
    "complexity_checker": {
        "fn": complexity_checker,
        "description": "Cyclomatic complexity per function. Flags complexity > 7.",
    },
    "type_inference": {
        "fn": type_inference,
        "description": "Division-related risk heuristics.",
    },
    "documentation_checker": {
        "fn": documentation_checker,
        "description": "Missing docstrings on non-trivial functions.",
    },
}


def run_tools(code: str, tool_names: list) -> dict:
    results = {}
    for name in tool_names:
        if name in TOOL_REGISTRY:
            try:
                results[name] = TOOL_REGISTRY[name]["fn"](code)
            except Exception as exc:  # pragma: no cover
                results[name] = {"error": str(exc)}
    return results


def get_tool_catalog_description() -> str:
    return "\n".join(
        f"- `{name}`: {meta['description']}" for name, meta in TOOL_REGISTRY.items()
    )


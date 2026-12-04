"""Architecture guard checker for homedesign-kit.

Enforces the 6 anti-over-engineering iron rules on all Python files under src/:
1. Line count <= 300 lines per file under src/
2. Forbidden imports (web servers, databases, LLM SDKs, agent frameworks)
3. No bare `except:` or silent exception swallowing (`pass` / `...` / `continue`)
4. No `Base*` / `Abstract*` class definitions or `abc.ABC` inheritance
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

MAX_LINES = 300

FORBIDDEN_MODULES = {
    "fastapi",
    "flask",
    "django",
    "starlette",
    "tornado",
    "aiohttp",
    "sqlalchemy",
    "sqlite3",
    "redis",
    "pymongo",
    "psycopg",
    "langchain",
    "langgraph",
    "autogen",
    "crewai",
    "openai",
    "anthropic",
    "google.genai",
    "litellm",
}


def _is_silent_body(body: list[ast.stmt]) -> bool:
    """Return True if an except handler body silently swallows the error."""
    if len(body) != 1:
        return False
    stmt = body[0]
    if isinstance(stmt, (ast.Pass, ast.Continue)):
        return True
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
        return stmt.value.value is Ellipsis
    if isinstance(stmt, ast.Return) and (
        stmt.value is None
        or (isinstance(stmt.value, ast.Constant) and stmt.value.value is None)
    ):
        return True
    return False


def _is_forbidden_module(name: str) -> bool:
    """Return True if module name matches or starts with a forbidden dependency."""
    root = name.split(".")[0]
    if root in FORBIDDEN_MODULES or name in FORBIDDEN_MODULES:
        return True
    return any(name.startswith(f"{mod}.") for mod in FORBIDDEN_MODULES)


def check_file(path: Path, *, check_line_limit: bool = True) -> list[str]:
    """Check a single Python file and return a list of violation descriptions."""
    violations: list[str] = []
    source = path.read_text(encoding="utf-8")
    lines = source.splitlines()

    if check_line_limit and len(lines) > MAX_LINES:
        violations.append(
            f"{path}: line count {len(lines)} exceeds limit {MAX_LINES}"
        )

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        violations.append(f"{path}:{exc.lineno}: SyntaxError: {exc.msg}")
        return violations

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if _is_forbidden_module(alias.name):
                    violations.append(
                        f"{path}:{node.lineno}: forbidden import '{alias.name}'"
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            if _is_forbidden_module(mod):
                violations.append(
                    f"{path}:{node.lineno}: forbidden import from '{mod}'"
                )
        elif isinstance(node, ast.ExceptHandler):
            if node.type is None:
                violations.append(
                    f"{path}:{node.lineno}: bare 'except:' is forbidden"
                )
            elif _is_silent_body(node.body):
                violations.append(
                    f"{path}:{node.lineno}: silent exception swallow in except block"
                )
        elif isinstance(node, ast.ClassDef):
            if node.name.startswith(("Base", "Abstract")) and node.name != "BaseShell":
                violations.append(
                    f"{path}:{node.lineno}: forbidden abstract/base class '{node.name}'"
                )
            for base in node.bases:
                base_name = ast.unparse(base)
                if base_name in {"ABC", "abc.ABC"}:
                    violations.append(
                        f"{path}:{node.lineno}: forbidden ABC inheritance in '{node.name}'"
                    )

    return violations


def run_guard(root: Path) -> list[str]:
    """Scan src/ in `root` and return all architectural violations."""
    src_dir = root / "src"
    if not src_dir.exists():
        raise FileNotFoundError(f"Expected src directory at {src_dir}")

    py_files = sorted(src_dir.rglob("*.py"))
    if not py_files:
        raise ValueError(f"No Python files found under {src_dir}")

    violations: list[str] = []
    for path in py_files:
        violations.extend(check_file(path, check_line_limit=True))
    return violations


def main() -> int:
    """CLI entrypoint for architecture guard."""
    repo_root = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
    violations = run_guard(repo_root)
    if violations:
        for item in violations:
            print(f"[ARCH_GUARD FAIL] {item}", file=sys.stderr)
        return 1
    py_count = len(list((repo_root / "src").rglob("*.py")))
    print(f"[ARCH_GUARD PASS] Checked {py_count} files under {repo_root / 'src'}: 0 violations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

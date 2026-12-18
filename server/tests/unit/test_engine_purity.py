import ast
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[2] / "gnosis" / "engine"

FORBIDDEN_MODULES = {
    "sqlite3",
    "sqlite_vec",
    "sqlalchemy",
    "alembic",
    "httpx",
    "requests",
    "urllib",
    "http",
    "socket",
    "aiohttp",
}
FORBIDDEN_PREFIXES = ("gnosis.db", "gnosis.providers", "gnosis.models")


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def test_engine_imports_no_database_network_or_provider() -> None:
    violations = []
    for path in ENGINE_DIR.rglob("*.py"):
        for module in imported_modules(path):
            if module in FORBIDDEN_MODULES or module.startswith(FORBIDDEN_PREFIXES):
                violations.append(f"{path.name}: {module}")
    assert violations == []

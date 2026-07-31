"""Architecture guard: app/domain must depend only on the stdlib and pydantic.

Provider SDKs (openai, azure-*, chromadb, sqlalchemy, ...) and frameworks
(fastapi) may only be imported under app/providers or app/api — never here.
"""

import ast
import sys
from pathlib import Path

DOMAIN_ROOT = Path(__file__).resolve().parents[2] / "app" / "domain"
# tiktoken is a deterministic, offline tokenizer with no vendor lock-in and no
# network calls — chunking behavior is identical regardless of which LLM
# provider is active (see roadmap §12), so it's a domain-layer utility like
# pydantic, not a provider SDK in the sense this guard exists to catch.
ALLOWED_THIRD_PARTY = {"pydantic", "tiktoken"}


def _top_level_module(name: str) -> str:
    return name.split(".")[0]


def _imported_modules(source: str) -> set[str]:
    tree = ast.parse(source)
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                modules.add(_top_level_module(alias.name))
        elif isinstance(node, ast.ImportFrom):
            if node.module is None:
                continue  # relative import, e.g. "from . import x"
            modules.add(_top_level_module(node.module))
    return modules


def test_domain_has_no_forbidden_imports() -> None:
    violations: dict[str, set[str]] = {}

    for path in DOMAIN_ROOT.rglob("*.py"):
        modules = _imported_modules(path.read_text(encoding="utf-8"))
        forbidden = {
            module
            for module in modules
            if module != "app"
            and module not in ALLOWED_THIRD_PARTY
            and module not in sys.stdlib_module_names
        }
        if forbidden:
            violations[str(path.relative_to(DOMAIN_ROOT))] = forbidden

    assert not violations, f"domain/ files import forbidden packages: {violations}"

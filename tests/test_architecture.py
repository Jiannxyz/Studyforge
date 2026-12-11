"""Check the production import boundaries and repository traceability links."""

import ast
import re
from importlib.util import resolve_name
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src"


def imported_modules(path: Path):
    package = ".".join(path.relative_to(SOURCE).parent.parts)
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            yield from ((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level:
                module = resolve_name("." * node.level + module, package)
            yield module, node.lineno


@pytest.mark.parametrize(
    ("pattern", "forbidden"),
    [
        ("views/**/*.py", {"data", "security", "sqlite3"}),
        ("viewmodels/**/*.py", {"data", "flet", "security", "sqlite3", "views"}),
        ("services/**/*.py", {"flet", "viewmodels", "views"}),
        ("ml/**/*.py", {"data", "flet", "security", "services", "sqlite3", "viewmodels", "views"}),
        ("services/learning_engine.py", {"data", "security", "sqlite3"}),
        ("services/scheduler.py", {"data", "security", "sqlite3"}),
    ],
)
def test_production_layers_keep_allowed_dependencies(pattern, forbidden):
    paths = sorted(SOURCE.glob(pattern))
    assert paths, f"No source files matched {pattern}"
    violations = [
        f"{path.relative_to(ROOT)}:{line} imports {module}"
        for path in paths
        for module, line in imported_modules(path)
        if module.split(".", 1)[0] in forbidden
    ]
    assert not violations, "\n".join(violations)


def test_ai_and_ml_traceability_references_existing_modules():
    trace = (ROOT / "docs/testing/ai-learning-traceability.md").read_text(encoding="utf-8")
    references = set(re.findall(r"`([a-z_][\w/]*\.py)`", trace))
    assert references, "Expected source paths in the ML and AI traceability notes"
    missing = sorted(
        path for path in references if not (SOURCE / path).is_file() and not (ROOT / path).is_file()
    )
    assert not missing, f"Missing traceability references: {missing}"

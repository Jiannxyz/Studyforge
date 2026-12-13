"""Check StudyForge imports against the combined project's layer boundaries.

Adapted from the CS 3110 Laboratory Learning Task 5 ``check_layers.py``.
The original presentation/services/data map is extended for the combined
Flet, MVVM, service, repository, security, and local-ML architecture.  The
documented exceptions in ADR-0001 are deliberately checked rather than
silently ignored.
"""

import argparse
import ast
from collections.abc import Iterator
from pathlib import Path

_LAYERS = {"views", "viewmodels", "services", "data", "security", "ml"}
_ENTRY_POINTS = {"desktop_lifecycle", "workspace", "main", "recovery_cli"}
_PORTS = {
    "services.academic_contracts",
    "services.academic_workflow",
    "services.account_port",
    "services.ai_port",
    "services.application_errors",
    "services.assessment_port",
    "services.course_port",
    "services.dashboard_port",
    "services.planner_port",
    "services.preferences_port",
    "services.topic_port",
    "services.undo_port",
}
_ALLOWED = {
    "views": {"viewmodels"},
    "viewmodels": set(),
    "services": {"data", "ml"},
    "data": set(),
    "security": {"data"},
    "ml": set(),
}
_EXCEPTIONS = {
    "views": {
        "desktop_lifecycle",
        "workspace",
        "ml.contracts",
        "services.academic_contracts",
        "services.account_port",
        "services.ai_port",
        "services.application_errors",
    },
    "viewmodels": _PORTS,
    "services": {"security.authorization", "security.keys", "security.protected_operations"},
    "data": {
        "services.academic_contracts",
        "services.academic_workflow",
        "services.application_errors",
    },
    "security": {"services.account_port", "services.application_errors"},
    "ml": set(),
}


def _imports(tree: ast.AST, package: tuple[str, ...], root: str) -> Iterator[tuple[int, str]]:
    """Yield import locations and normalized absolute module names."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name.removeprefix(f"{root}.")
        elif isinstance(node, ast.ImportFrom):
            origin = tuple(node.module.split(".")) if node.module else ()
            if node.level:
                origin = (*package[: len(package) + 1 - node.level], *origin)
            elif origin[:1] == (root,):
                origin = origin[1:]
            if len(origin) == 1 and origin[0] in _LAYERS:
                for alias in node.names:
                    yield node.lineno, ".".join((*origin, alias.name))
            elif origin:
                yield node.lineno, ".".join(origin)
            elif node.level or node.module == root:
                for alias in node.names:
                    yield node.lineno, alias.name


def _allowed(source: Path, module: str) -> bool:
    """Apply the layer map and the documented contract and composition exceptions."""
    layer, target = source.parts[0], module.split(".")[0]
    if target in {"flet", "flet_desktop", "flet_charts"}:
        return layer == "views"
    if target == "httpx":
        return source.parts == ("services", "llm_client.py")
    if target == "sqlite3":
        return layer in {"data", "services", "security"}
    if target not in _LAYERS | _ENTRY_POINTS:
        return True
    if source.parts == ("security", "accounts.py") and module in {
        "services.ai_learning",
        "services.production_academic",
    }:
        return True
    return target == layer or target in _ALLOWED[layer] or module in _EXCEPTIONS[layer]


def check_layers(source: Path) -> tuple[int, list[str]]:
    """Return the number of analyzed files and their import or parsing problems."""
    scanned = 0
    problems = []
    for path in sorted(source.rglob("*.py")):
        relative = path.relative_to(source)
        if relative.parts[0] not in _LAYERS:
            continue
        scanned += 1
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        except (OSError, SyntaxError, UnicodeError):
            problems.append(f"{path}: could not read or parse the source file")
            continue
        for line, module in _imports(tree, relative.parts[:-1], source.name):
            if not _allowed(relative, module):
                problems.append(f"{path}:{line}: {relative.parts[0]} may not import {module}")
    return scanned, problems


def main() -> int:
    """Run the architecture check from the command line and return a status code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="StudyForge source directory")
    source = parser.parse_args().source
    scanned, problems = check_layers(source)
    if not scanned:
        parser.error("No application layer modules were found.")
    for problem in problems:
        print(problem)
    print(f"Analyzed {scanned} application layer files. Violations: {len(problems)}.")
    return int(bool(problems))


if __name__ == "__main__":
    raise SystemExit(main())

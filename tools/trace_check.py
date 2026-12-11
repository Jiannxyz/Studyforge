"""Check requirement links to StudyForge design, source code, and pytest cases."""

import argparse
import ast
import csv
import re
from pathlib import Path

_REQUIREMENT_COLUMNS = ("requirement_id", "title", "design_ref", "code_ref")
_TEST_COLUMNS = ("test_id", "requirement_id", "pytest_node")
_IDENTIFIER = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+")


def _read(path: Path, fields: tuple[str, ...], errors: list[str]) -> list[dict[str, str]]:
    """Read a CSV with the required columns and reject incomplete rows."""
    rows = []
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.DictReader(handle, strict=True)
            headers = reader.fieldnames or ()
            if len(headers) != len(set(headers)) or not set(fields).issubset(headers):
                errors.append(f"{path}: expected unique columns including {', '.join(fields)}")
                return rows
            for row in reader:
                if None in row or any(not (row.get(field) or "").strip() for field in fields):
                    errors.append(f"{path}:{reader.line_num}: invalid field count or blank field")
                    continue
                rows.append({field: row[field].strip() for field in fields})
    except (OSError, UnicodeError, csv.Error):
        errors.append(f"{path}: could not read a valid CSV")
    if not rows:
        errors.append(f"{path}: expected at least one row")
    return rows


def _unique(rows: list[dict[str, str]], key: str, errors: list[str]) -> set[str]:
    """Collect IDs while reporting duplicates and invalid identifiers."""
    ids = set()
    for row in rows:
        identifier = row[key]
        if not _IDENTIFIER.fullmatch(identifier):
            errors.append(f"{key}: invalid identifier {identifier!r}")
        if identifier in ids:
            errors.append(f"{key}: duplicate identifier {identifier!r}")
        ids.add(identifier)
    return ids


def _reference(root: Path, value: str, folders: tuple[str, ...], suffix: str) -> Path | None:
    """Resolve only existing project files in the expected directory and format."""
    relative = Path(value)
    if not relative.parts or relative.parts[0] not in folders or relative.suffix != suffix:
        return None
    try:
        path = (root / relative).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return path if path.is_relative_to(root / relative.parts[0]) and path.is_file() else None


def _test_functions(path: Path) -> set[str]:
    """Read collected-style module test names without importing test code."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name.startswith("test_")
    }


def check_trace(
    root: Path, requirements_path: Path, tests_path: Path
) -> tuple[int, int, list[str]]:
    """Check IDs, reference targets, and coverage by at least one mapped test per requirement."""
    root = root.resolve()
    errors: list[str] = []
    requirements = _read(requirements_path, _REQUIREMENT_COLUMNS, errors)
    tests = _read(tests_path, _TEST_COLUMNS, errors)
    ids = _unique(requirements, "requirement_id", errors)
    _unique(tests, "test_id", errors)
    for row in requirements:
        references = (("design_ref", ("docs",), ".md"), ("code_ref", ("src", "scripts"), ".py"))
        for column, folders, suffix in references:
            if _reference(root, row[column], folders, suffix) is None:
                errors.append(
                    f"{row['requirement_id']}: missing or invalid {column} {row[column]!r}"
                )

    covered = set()
    for row in tests:
        requirement_id = row["requirement_id"]
        if requirement_id not in ids:
            errors.append(f"{row['test_id']}: unknown requirement {requirement_id!r}")
            continue
        filename, separator, function = row["pytest_node"].partition("::")
        path = _reference(root, filename, ("tests",), ".py")
        try:
            names = _test_functions(path) if path is not None and separator else set()
        except (OSError, SyntaxError, UnicodeError):
            names = set()
        if function not in names:
            errors.append(f"{row['test_id']}: missing pytest function {row['pytest_node']!r}")
            continue
        covered.add(requirement_id)
    errors.extend(f"{identifier}: no mapped pytest case" for identifier in sorted(ids - covered))
    return len(requirements), len(tests), errors


def main() -> int:
    """Run the traceability check from the repository root."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirements", type=Path)
    parser.add_argument("test_cases", type=Path)
    args = parser.parse_args()
    requirements, tests, errors = check_trace(Path.cwd(), args.requirements, args.test_cases)
    for error in errors:
        print(error)
    print(f"Checked {requirements} requirements and {tests} test links. Problems: {len(errors)}.")
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())

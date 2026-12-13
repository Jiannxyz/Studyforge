# ==============================================================================
# CS 3110: Software Engineering 1
# Source   : CS 3110: Laboratory Learning Task 6
# Section  : Milestone 5: Test Execution, Defect Reports, Traceability & Test Summary
# File     : trace_check.py
# Purpose  : Requirement-to-test traceability checker
# ==============================================================================

"""Check CS 3110 requirement-to-test traceability for StudyForge.

This retains the instructor tool's public CSV contract::

    requirements.csv: req_id,description
    test_cases.csv:   test_id,req_ids,status

``req_ids`` permits one or more semicolon-separated identifiers, and ``status``
must be PASS, FAIL, BLOCKED, or NOT RUN. StudyForge also retains optional
design_ref, code_ref, and pytest_node columns. When present they are checked
against real repository paths and test functions; those checks are stricter
than the classroom minimum and do not change the compatible CSV format.
"""

import ast
import csv
import re
import sys
from collections import Counter
from pathlib import Path

VALID_STATUS = {"PASS", "FAIL", "BLOCKED", "NOT RUN"}
_ID = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+")


def read_rows(path: Path) -> list[dict[str, str]]:
    """Read a UTF-8 CSV and normalize its headings and values."""
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [
            {key.strip(): (value or "").strip() for key, value in row.items() if key is not None}
            for row in csv.DictReader(handle, strict=True)
        ]


def _test_functions(path: Path) -> set[str]:
    """Return top-level pytest function names without importing test code."""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return {
        item.name
        for item in tree.body
        if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        and item.name.startswith("test_")
    }


def _project_file(root: Path, relative: str, folders: tuple[str, ...], suffix: str) -> Path | None:
    """Resolve a declared repository path only within its allowed directory."""
    candidate = Path(relative)
    if not candidate.parts or candidate.parts[0] not in folders or candidate.suffix != suffix:
        return None
    path = (root / candidate).resolve()
    return path if path.is_relative_to(root / candidate.parts[0]) and path.is_file() else None


def check_trace(
    root: Path, requirements_path: Path, tests_path: Path
) -> tuple[int, int, list[str]]:
    """Validate official links plus optional StudyForge evidence references.

    The returned errors describe malformed CSV, missing links, unknown IDs, or
    invalid optional source anchors. A requirement linked only to a non-PASS
    case is reported by the CLI but deliberately remains structurally traced,
    matching the instructor utility's behavior.
    """
    errors: list[str] = []
    try:
        requirements = read_rows(requirements_path)
        cases = read_rows(tests_path)
    except (OSError, UnicodeError, csv.Error) as error:
        return 0, 0, [f"Could not read traceability CSV: {error}"]

    if not requirements:
        errors.append("requirements.csv: expected at least one row")
    if not cases:
        errors.append("test_cases.csv: expected at least one row")

    identifiers: set[str] = set()
    for row in requirements:
        identifier = row.get("req_id", "")
        if not identifier or not row.get("description", ""):
            errors.append("requirements.csv: each row requires req_id and description")
            continue
        if not _ID.fullmatch(identifier):
            errors.append(f"req_id: invalid identifier {identifier!r}")
        if identifier in identifiers:
            errors.append(f"req_id: duplicate identifier {identifier!r}")
        identifiers.add(identifier)
        for column, folders, suffix in (
            ("design_ref", ("docs",), ".md"),
            ("code_ref", ("src", "scripts"), ".py"),
        ):
            if column in row and row[column]:
                if _project_file(root, row[column], folders, suffix) is None:
                    errors.append(f"{identifier}: invalid {column} {row[column]!r}")

    case_ids: set[str] = set()
    linked_by_requirement = {identifier: [] for identifier in identifiers}
    for row in cases:
        case_id = row.get("test_id", "")
        raw_ids = row.get("req_ids", "")
        status = row.get("status", "").upper()
        if not case_id or not raw_ids or not status:
            errors.append("test_cases.csv: each row requires test_id, req_ids, and status")
            continue
        if case_id in case_ids:
            errors.append(f"test_id: duplicate identifier {case_id!r}")
        case_ids.add(case_id)
        if status not in VALID_STATUS:
            errors.append(f"Invalid status value for {case_id}: {status!r}")
        requirement_ids = [item.strip() for item in raw_ids.split(";") if item.strip()]
        if not requirement_ids:
            errors.append(f"{case_id}: no requirement IDs")
        known_ids = []
        for identifier in requirement_ids:
            if identifier not in identifiers:
                errors.append(f"{case_id}: unknown requirement {identifier!r}")
            else:
                known_ids.append(identifier)
        node = row.get("pytest_node", "")
        valid_node = True
        if node:
            filename, separator, function = node.partition("::")
            source = _project_file(root, filename, ("tests",), ".py")
            try:
                functions = _test_functions(source) if source is not None and separator else set()
            except (OSError, SyntaxError, UnicodeError):
                functions = set()
            if function not in functions:
                errors.append(f"{case_id}: missing pytest function {node!r}")
                valid_node = False
        if valid_node:
            for identifier in known_ids:
                linked_by_requirement[identifier].append(case_id)

    errors.extend(
        f"{identifier}: no mapped test case"
        for identifier, linked in sorted(linked_by_requirement.items())
        if not linked
    )
    return len(requirements), len(cases), errors


def _report(requirements: list[dict[str, str]], cases: list[dict[str, str]]) -> int:
    """Print the instructor-compatible status report and its exit status."""
    linked = {
        row["req_id"]: [
            case["test_id"]
            for case in cases
            if row["req_id"]
            in {item.strip() for item in case["req_ids"].split(";") if item.strip()}
        ]
        for row in requirements
    }
    status = {case["test_id"]: case["status"].upper() for case in cases}
    width = max([len(", ".join(value)) for value in linked.values()] + [5]) + 2
    print(f"{'Requirement':<16}{'Tests':<{width}}Result")
    untested, non_passing = [], []
    for row in requirements:
        identifier = row["req_id"]
        test_ids = linked[identifier]
        if not test_ids:
            untested.append(identifier)
            outcome = "NOT TESTED"
        elif any(status[test_id] != "PASS" for test_id in test_ids):
            non_passing.append(identifier)
            outcome = "NOT YET PASSING"
        else:
            outcome = "VERIFIED"
        print(f"{identifier:<16}{', '.join(test_ids) or '-':<{width}}{outcome}")
    orphans = [
        row["test_id"]
        for row in cases
        if not (
            {item.strip() for item in row["req_ids"].split(";") if item.strip()}
            & linked.keys()
        )
    ]
    counts = Counter(row["status"].upper() for row in cases)
    executed = counts["PASS"] + counts["FAIL"]
    coverage = 100 * (len(requirements) - len(untested)) / max(len(requirements), 1)
    pass_rate = 100 * counts["PASS"] / max(executed, 1)
    print()
    print(f"Requirement test coverage : {coverage:.1f}%")
    print(f"Test pass rate (executed) : {pass_rate:.1f}%  {dict(sorted(counts.items()))}")
    print(f"Untested requirements     : {untested or 'none'}")
    print(f"Requirements not passing  : {non_passing or 'none'}")
    print(f"Orphan test cases         : {orphans or 'none'}")
    invalid = [row["test_id"] for row in cases if row["status"].upper() not in VALID_STATUS]
    if invalid:
        print(f"Invalid status values     : {invalid}")
    return int(bool(untested or orphans or invalid))


def main(argv: list[str]) -> int:
    """Run the checker using the instructor-compatible two-file CLI."""
    if len(argv) != 3:
        print(__doc__)
        return 2
    requirements_path, tests_path = Path(argv[1]), Path(argv[2])
    count, cases, errors = check_trace(Path.cwd(), requirements_path, tests_path)
    for error in errors:
        print(error)
    if errors:
        print(f"Checked {count} requirements and {cases} test links. Problems: {len(errors)}.")
        return 1
    return _report(read_rows(requirements_path), read_rows(tests_path))


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

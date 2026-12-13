"""Verify the CS 3110 checkers on repository inputs and invalid fixtures."""

from pathlib import Path

from tools.check_layers import check_layers
from tools.trace_check import check_trace

_ROOT = Path(__file__).resolve().parents[1]


def test_checked_in_source_and_trace_links_pass():
    count, problems = check_layers(_ROOT / "src")
    assert count > 0 and not problems
    requirements, cases, errors = check_trace(
        _ROOT, _ROOT / "docs/testing/requirements.csv", _ROOT / "docs/testing/test_cases.csv"
    )
    assert cases >= requirements > 0 and not errors


def test_layer_checker_resolves_import_syntax_and_reports_boundaries(tmp_path):
    source = tmp_path / "src"
    viewmodels = source / "viewmodels"
    viewmodels.mkdir(parents=True)
    (viewmodels / "overview.py").write_text(
        "import flet\nfrom src import data\nfrom services import course_port\n"
        "from ..data.repositories import CourseRepository\n",
        encoding="utf-8",
    )
    count, problems = check_layers(source)
    assert count == 1
    assert len(problems) == 3
    assert [line.rsplit(" ", 1)[-1] for line in problems] == ["flet", "data", "data.repositories"]


def test_trace_checker_reports_duplicate_ids_and_unverified_links(tmp_path):
    for folder in ("docs", "src", "tests"):
        (tmp_path / folder).mkdir()
    (tmp_path / "docs/design.md").write_text("# Fictional design\n", encoding="utf-8")
    (tmp_path / "src/flow.py").touch()
    (tmp_path / "tests/test_flow.py").write_text("def test_valid(): pass\n", encoding="utf-8")
    requirements = tmp_path / "requirements.csv"
    tests = tmp_path / "test_cases.csv"
    requirements.write_text(
        "req_id,description,design_ref,code_ref\n"
        "APP-01,First,docs/design.md,src/flow.py\n"
        "APP-01,Duplicate,docs/design.md,src/missing.py\n"
        "APP-02,Second,docs/design.md,src/flow.py\n",
        encoding="utf-8",
    )
    tests.write_text(
        "test_id,req_ids,status,pytest_node\n"
        "TC-01,APP-01,PASS,tests/test_flow.py::test_valid\n"
        "TC-02,APP-02,PASS,tests/test_flow.py::test_missing\n"
        "TC-03,APP-03,PASS,tests/test_flow.py::test_valid\n",
        encoding="utf-8",
    )
    _, _, errors = check_trace(tmp_path, requirements, tests)
    assert len(errors) == 5
    assert any("duplicate identifier" in error for error in errors)
    assert any("invalid code_ref" in error for error in errors)
    assert any("missing pytest function" in error for error in errors)
    assert any("no mapped test case" in error for error in errors)
    assert any("unknown requirement" in error for error in errors)

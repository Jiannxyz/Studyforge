# System test plan

## Objective

Demonstrate, with reproducible ordinary engineering checks, that the checked-in
StudyForge application meets the mapped implemented requirements. This plan
does not replace required human usability, UAT, package, peer-review, or IAS
verification evidence.

## Scope and levels

| Level | Focus | Automated evidence |
| --- | --- | --- |
| Unit | Pure mastery, priority, scheduling, state rules, ML parsing | `tests/test_learning_engine.py`, scheduler/model tests |
| Service/repository | Authorization, ownership, transactions, audit/cache behavior | account, planner, AI and persistence test modules |
| ViewModel/integration | Commands and state published to Flet-facing UI | ViewModel and project-check tests |
| Static architecture | Import/layer dependency direction | `python tools/check_layers.py src` |
| Traceability | Requirement-to-test completeness and latest status | `python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv` |
| Manual system/UAT | Keyboard flow, standalone package, representative user tasks | Pending sheets; do not report as completed without signed/observed results. |

## Entry, exit, and environment

The test environment is Windows with the repository virtual environment and
synthetic test inputs. The December 13, 2026 run uses Python 3.14.7 and reports
360 passing tests in `docs/evidence/pytest.txt`. Coverage is a diagnostic only;
the full application report is 82% combined line/branch coverage and must not
be misreported as an all-layer target.

Exit for the automated scope is: lint/static checks pass, the full regression
suite passes, and trace output has no orphan or untested requirements. Two
requirements remain NOT RUN (`REQ-NF-USAB-02`, keyboard accessibility; and
`REQ-NF-PORT-01`, clean-machine Windows package) and therefore block a claim of
complete system validation.

## Risks and controls

Synthetic fixtures are not real student data; all evidence must remain
fictional. Optional provider tests use fakes rather than live secrets. Tests
cannot establish a human accessibility experience, release package behavior, or
formal course approval, so the manual/UAT sheets retain those as pending.

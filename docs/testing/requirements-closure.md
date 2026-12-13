# StudyForge requirements closure

For current QA results see the [candidate and open decisions](../release/finalization-candidate.md). Older checkpoint counts below are historical.

This register tracks the combined CCCS 106 and CS 319 requirements and the separate CS 3110 evidence. It is an engineering index. The tested baseline was `main` at `0ebfe13`. The closure branch adds logging, demo seeding, docstrings, project documentation, and the local checkers. A passing software check identifies observed behavior. Classroom acceptance, instructor decisions, and official IAS evidence remain separate.

## Historical assignments at the compliance checkpoint

Jian reports an extended submission deadline of December 12, 2026 at 11:59 PM Philippine time. Jian temporarily owns frontend, ordinary QA, DevOps, packaging, and release preparation alongside backend work. The owner columns below record the original workstreams. Use this checklist for current responsibility.

| Remaining work | Current owner | Status or prerequisite |
| --- | --- | --- |
| Review integrated changes | Jian prepares the next PR. An available teammate reviews it. | Compliance PR #7 and R7 UI PR #8 are merged. The new presentation pass is on `feat/premium-ui`. Record genuine teammate review for the next PR. |
| Final Dashboard summary and responsive acceptance | Jian | R7 is integrated on `main`. The new Flet browser captures cover both widths and themes. Repeat at 360 and 1280 px from the reviewed Windows build. |
| QA, CI and Windows tooling | Jian | Review existing QA tests, workflow and `scripts/package-windows.ps1` on the manuscript branch before adapting them. Reconcile both versions of `docs/evidence/coverage.txt`, `docs/evidence/pytest.txt`, `docs/testing/requirements.csv`, and `docs/testing/test_cases.csv` using the current candidate and approved requirements. |
| Current Windows package and release preparation | Jian | Build from the reviewed candidate, verify on a separate Windows machine without Python, reproduce checksums, refresh screenshots and review the scan reports. The earlier QA evidence applies to its recorded baseline. |
| CS 3110 manuscript and diagrams | Team. Jian coordinates integration. | Review the manuscript draft and evidence on `docs/cs3110-manuscript`. Reconcile with the approved SRS and final build. |
| IAS verification, documents and recordings | Human team | Complete genuine gate, peer, authorship and submission evidence under the classroom rules. |
| Classroom confirmation and release | Jian and team | Confirm roster and declarations. After review and acceptance, prepare both tags on the same commit, the required source ZIP, unlisted recordings and classroom submissions. |

Reconcile the separate QA and manuscript work before the final Windows build. [Existing QA and manuscript branch](https://github.com/Jiannxyz/Studyforge/tree/docs/cs3110-manuscript)

## Closure branch verification

- [Pytest](../evidence/pytest.txt) records 348 passing tests on Python 3.14. A separate Python 3.12 run also passed 348 tests. Production source has 81.62% combined statement-and-branch coverage on 3.14. ViewModel and service branch coverage is 81.17%. The [course coverage report](../evidence/coverage.txt) includes the files in those two layers.
- The [layer result](../evidence/check_layers.txt) covers 67 files with zero violations. The [traceability result](../evidence/trace_check.txt) validates 19 engineering requirements and 27 links to pytest cases with zero problems.
- Ruff, formatting, `pip check`, and Git whitespace checks passed. Local pip-audit found no known vulnerabilities in the application and training pins. The local Bandit run reported one low-severity flag for the password guidance text in the form. Reviewed submission reports remain pending.

## Final UI branch verification

- The production-backed Flet browser preview rendered 17 screens at 360 and 1280 px in both themes with a disposable fictional database. The [Dashboard captures](../../README.md#dashboard-screenshots) show the computed table and responsive navigation.
- The Dashboard regression covers the empty denominator, unassessed topics and refresh after a score of zero. The production workflow covers the rendered table, form state during resize, persistent preferences and undo after restart. The AI screen regression covers task selection, in-flight rendering and quiz output.
- Pytest passed all 349 tests on Python 3.12.10 and 3.14.7. The Python 3.14 run recorded 81.77% combined production coverage and 81.25% ViewModel and service branch coverage.
- Ruff lint and formatting, `pip check` and the layer checker passed. Traceability covered 20 requirements and 29 test links, including both R7 regressions. The final native and clean-machine Windows walkthroughs are pending.

## Desktop presentation follow-up

- Flet browser previews with fictional records captured the updated sign-in, registration, Dashboard, Planner, and AI assistant at 360 and 1280 px in light and dark modes.
- The Planner preview was generated through the production service. The Dashboard still uses the same R7 ViewModel and DataTable. [Before-and-after Dashboard screenshots](../../README.md#dashboard-screenshots)
- Pytest passed 349 tests on Python 3.12 and 3.14. The Python 3.14 run measured 81.86% combined coverage and 81.25% ViewModel and service branch coverage. Ruff lint and formatting passed for the project source, tests and scripts.
- GitHub Actions passed on integrated `main` at `b786be5`. The follow-up design branch requires its own CI and review. The earlier Windows ZIP matches its documented SHA-256 and predates this redesign. [Main CI run](https://github.com/Jiannxyz/Studyforge/actions/runs/48943663273)

## CCCS 106

| ID | Implementation location | Verification and existing evidence | Remaining work | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| R1 | `pyproject.toml`, `src/main.py` | Version pins, Python 3.12 and 3.14 CI on baseline, Flet production entry wrapper | Run checks on reviewed release commit | Jian, Victoria | Implemented |
| R2 | `src/main.py`, `src/views/` | Production workspace tests exercise navigation. About shows version and team. | Record final packaged walkthrough | Christian, Victoria | Implemented |
| R3 | `src/views/accounts.py`, `src/views/shell.py` | Production routes rendered at 360 and 1280 px in both themes in Flet browser preview. The shell switches from sidebar to compact navigation while retaining mounted form state. [Browser screenshots](../../README.md#dashboard-screenshots) | Repeat both widths in the final Windows package | Christian, Victoria | Browser verified |
| R4 | `tools/check_layers.py`, [layer ADR](../architecture/adr/0001-combined-layer-dependencies.md) | AST checker covers layer imports and HTTP client placement | Review ADR with the team | Jian | Verified locally |
| R5 | `src/data/db.py`, `src/data/schema.sql`, `src/data/repositories.py` | Test SQLite foreign keys, CRUD/search, and persistent course and academic records | Repeat persistence from package on clean machine | Jian, Victoria | Verified locally |
| R6 | `src/viewmodels/app_state.py`, `src/services/llm_client.py` | README declares State as primary and API as additional. ST and API rows identify verification. | Show State workflow in recorded demo | Jian, Christian | Implemented |
| R7 | `src/views/dashboard.py`, `src/viewmodels/dashboard.py` | A Flet `DataTable` shows On Track, Moderate Risk, High Risk and Unassessed counts and shares from active topics. A recorded zero counts as an assessment. [Browser screenshots](../../README.md#dashboard-screenshots) | Show the live table from the final Windows package | Christian | Verified locally |
| R8 | `src/app_logging.py`, `src/services/llm_client.py`, `src/services/ai_learning.py`, `src/data/sqlite_connection.py` | Logging regression tests check safe messages, categories and rotation. Existing view and service tests exercise validation. | Observe a handled failure and its safe log entry in the final package | Jian, Victoria | Verified locally |
| R9 | `src/security/authentication.py`, `src/security/keys.py`, `.gitignore` | Password, session and key safeguards have automated coverage. Git path and credential-pattern checks are clear. | Review the final source ZIP, binary, screenshots and recordings | Jian, Victoria | Partial evidence |
| R10 | [Tests](../evidence/pytest.txt) and [module coverage](../evidence/coverage.txt) | 380 passing tests at `905716c`. The pytest-cov evidence separately reports ViewModels, repositories and the full data layer. | Recheck the final revision | Victoria, Jian | Verified on candidate |
| R11 | `.github/workflows/ci.yml` | Local Ruff and baseline CI passed. [Baseline CI](https://github.com/Jiannxyz/Studyforge/actions/runs/48760582341) | Green CI on reviewed final `main` | Victoria | Baseline verified |
| R12 | [Windows candidate](../release/finalization-candidate.md#windows-x64-acceptance) | Current Windows x64 ZIP and SHA-256 verified. The extracted executable initialized isolated storage on the development host. | Verify on a separate Windows machine without Python | Victoria | Partial evidence |
| R13 | `src/app_info.py`, `pyproject.toml`, `CHANGELOG.md` | Source and documented build use 1.0.0. The changelog describes current unreleased work. | Publish reviewed tag, checksums and GitHub release | Victoria, Jian | Pending release |
| R14 | Git history and GitHub pull requests | Feature branches and Conventional Commits exist. Baseline merged PRs lack recorded GitHub reviews. | Genuine teammate review of closure PR and reconciliation of contributions | All members | Partial evidence |
| R15 | `README.md`, `LICENSE`, public API docstrings | README updated with team-proposed classification and credits. MIT and public docstrings added. | Confirm brand provenance, user/admin approval facts, and team-authored disclosure and recordings | Jian, Christian, all members | Partial evidence |

| ID | Implementation location | Verification and existing evidence | Remaining work | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| ST1 | `src/viewmodels/app_state.py`, `src/workspace.py` | Dashboard and academic ViewModel shared-state regressions | Show automatic view updates in demo | Christian, Jian | Verified locally |
| ST2 | `src/services/academic_workflow.py`, `src/viewmodels/planner.py` | Four session states and tested invalid transitions | Show the workflow in demo | Christian, Jian | Verified locally |
| ST3 | `src/data/academic_mutations.py`, `src/viewmodels/undo.py` | Durable undo tests cover eligible deletes and session changes | Restore an item after restart in the demo. Confirm with the instructor whether ST3 covers adviser submission withdrawal or decision amendment. | Jian, Victoria | Partial evidence |
| ST4 | `src/viewmodels/settings.py`, `src/desktop_lifecycle.py` | Theme and budget survive restart and are loaded at sign-in | Repeat from final Windows package | Jian, Victoria | Verified locally |
| ST5 | `src/viewmodels/dashboard.py`, `src/services/planning_adapter.py` | Computed metrics and rankings tested from saved records. The R7 DataTable consumes the same derived Dashboard state. | Show an automatic refresh in the recorded demo | Jian, Christian | Verified locally |
| API1 | `src/services/llm_client.py`, `src/views/ai_assistant.py` | Async HTTPX and loading tests with mock transport. Four live tasks verified before closure. | Repeat the live smoke test if the provider configuration changes | Jian, Victoria | Implemented |
| API2 | `src/services/ai_learning.py` | Tests confirm consent and exact request fields per task | Use fictional data in the demo | Jian, Victoria | Verified locally |
| API3 | `src/services/llm_client.py`, `src/viewmodels/ai_assistant.py` | Timeouts, in-flight guard, and loading tests | Observe loading from package | Jian, Victoria | Verified locally |
| API4 | `src/services/llm_client.py`, `src/app_logging.py` | Tests cover network, HTTP, rate limit, malformed responses and safe logging | Record handled failure for demo | Jian, Victoria | Verified locally |
| API5 | `src/data/ai_repository.py`, `src/services/ai_learning.py` | Last-good response and timestamp tests. Prior live run recovered all four cached results. | Show offline reopening in demo | Jian, Victoria | Implemented |
| API6 | `.env.example`, `src/services/llm_client.py` | Environment configuration, quotas, cooldown and key handling verified in previous live smoke and local tests | Confirm current account and institutional conditions for actual use | Jian, Victoria | Implemented |
| ML | `src/ml/`, `src/assets/models/`, [model card](../ml/model-card.md) | Reproduced artifact and held-out evaluation, plus regression tests for fallback and model output | Reconcile the approved SRS. Retain module-to-topic limitation. | Jian | Engineering verified |

## CS 319

| ID | Implementation location | Verification and existing evidence | Remaining work | Owner | Status |
| --- | --- | --- | --- | --- | --- |
| S1, G6 | `src/security/accounts.py` | Account creation, role and last-admin safeguards tested with production services | Team demonstrates safeguards and records gate evidence | Jian, team | Implemented |
| S2, G1–G2 | `src/security/authentication.py` | Argon2id storage, minimum length, common-password rejection, generic failures and throttling regressions | Team records actual evidence | Jian, team | Implemented |
| S3, G3 | `src/security/authentication.py`, `src/data/identity_schema.sql` | Tests for expiry, sign-out, role and deactivation effects | Team records actual evidence | Jian, team | Implemented |
| S4, G4 | `src/security/authorization.py`, `src/data/authorization_repository.py` | Four stored roles and 18 permissions. Direct service matrix exercises each pair. | Approve and record the matrix in the team design | Jian, team | Implemented |
| S5, G5 | `src/security/protected_operations.py`, `src/services/production_academic.py` | Direct service tests cover scope, ownership, distinct submitter/reviewer, and denial | Team records official evidence | Jian, team | Implemented |
| S6, G7 | `src/security/audit.py`, `src/security/audit_checkpoint.py` | Regressions cover authenticated entries, sealed history and the first identifiable bad entry. PR #10 integrated the diagnostic. | Team documents scope and performs official verification, including PT09 | Jian, team | Implemented |
| S7 | `src/security/keys.py`, `src/security/accounts.py` | Tests cover encrypted names, masked retrieval and startup failure on missing or mismatched keys | Review the [field classification and local key-file risk](../security_design.md#field-classification) | Jian, team | Partial evidence |
| S8 | `src/data/`, `src/app_logging.py`, `src/services/application_errors.py` | Validation, parameter binding, fail-closed startup and generic error tests | Team runs the required formal verification on the submitted build | Jian, Victoria | Implemented |
| S9 | `src/security/recovery.py`, `src/recovery_cli.py` | Existing backup tests verify restored data, audit and keys with a disposable installation | Confirm [proposed objectives](../bia_and_recovery.md) and time the complete team exercise | Jian, team | Implemented |
| T, G8 | `tests/test_production_hardening.py`, `tests/test_authentication.py` | Automated four-role-by-18-permission direct service matrix and negative cases | Team records gate evidence and reconciles source references in formal documents | Victoria, team | Automated checks exist |
| PT01–PT10, peer exchange | Existing application tests and team process | Local regressions cover several failure categories | Human-authored tests and evidence, authorized peer exchange and retests | Victoria, team | Classroom evidence pending |
| Scans | [Bandit](../../security/bandit_report.txt), [pip-audit](../../security/pip_audit.txt) | Bandit reported one low-severity B105 on the password guidance string. pip-audit found no known advisories in the pinned requirements. | Team reviews the finding and confirms the reports apply to the release commit | Victoria | Reports generated |

### IAS team deliverables

The eight AI-assisted working files below are for review. Preserve the genuine observations and confirm the instructor exception before submission. The team must supply its own official verification, decisions and signed records.

| Required path | Existing project reference | Team-authored evidence still needed |
| --- | --- | --- |
| [rbac_gate_check.md](../rbac_gate_check.md) | G1–G8 rows above and existing security regressions | Actual gate outcomes and recording references |
| [security_design.md](../security_design.md) | [Layer ADR](../architecture/adr/0001-combined-layer-dependencies.md) and current identity/service code | Approved scenario, access model, traceability and field classification |
| [threat_model_and_risks.md](../threat_model_and_risks.md) | `src/security/keys.py` and README local-data behavior | Trust boundaries, STRIDE, scored risks and local key-file treatment |
| [policy_and_compliance.md](../policy_and_compliance.md) | Account policy and permission behavior in README | Actual team policies and privacy compliance mapping |
| [bia_and_recovery.md](../bia_and_recovery.md) | README recovery and `tests/test_production_hardening.py` | Team BIA, recovery objectives and actual restoration evidence |
| [test_and_pentest_report.md](../test_and_pentest_report.md) | Existing test suite and local scan summary | Complete formal cases, peer findings, fixes and retests |
| [dev_log.md](../dev_log.md) | Repository history | At least eight authentic dated development entries |
| [contribution_and_ai_statement.md](../contribution_and_ai_statement.md) | Assigned responsibilities and verified commits | Actual contribution details, instructor approval record and AI-use disclosures |

## CS 3110 and submission gates

| Requirement | Location and verification | Remaining work | Owner | Status |
| --- | --- | --- | --- | --- |
| LT5 architecture check | Run `python tools/check_layers.py src`. The ADR documents differences from the example map. | Reconcile with original LT5 and classroom feedback if available. | Jian | Local checker implemented |
| LT6 traceability check | Run `python tools/trace_check.py docs/testing/requirements.csv docs/testing/test_cases.csv`. It verifies current code, design and pytest references. | Reconcile the engineering CSVs with the approved full SRS and LT6 files. | Jian, team | Local checker implemented |
| Verification evidence | See `docs/evidence/` for the actual local test, coverage, layer and traceability output. | Victoria regenerates from reviewed release. Team supplies the actual UAT and defect evidence. | Victoria, team | Partial evidence |
| CS 3110 engineering package | [Candidate manuscript PDF](../CS3110_AASA_Capstone_Manuscript.pdf), SRS, traceability, UML, planning inputs and [engineering evidence](../evidence/) | Confirm the approved SRS and original laboratory artifacts. Add actual M2 self-review, effort records, UAT and separate recording. | Team | Partial evidence |
| Eligibility and declarations | README reflects the team's proposed Track A, scenario and SDGs | Verify both declarations, instructor approvals and the four-member roster exception | Jian, team | Pending confirmation |
| Shared release and combined submission | [Release checklists](../release/release-candidate.md) and README build instructions | Final Windows package and checksums, same-commit `v1.0.0` and `ias-final`, exact source ZIP, both unlisted recordings, both Classroom submissions, and IAS individual evaluations | Victoria, team | Pending |

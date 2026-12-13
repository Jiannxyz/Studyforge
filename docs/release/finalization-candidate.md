# StudyForge 1.0.0 release candidate

Application source and Windows build input are `8d9d888a68a0a340cf16b8adfb590257d0a03374`. The freeze updates the documentation and evidence for PT09 and the newer workspace, settings and profile changes. The approved PR #11 carried an earlier evidence snapshot. PR #12 introduced the UI and profile changes and has zero submitted reviews. A focused follow-up review remains open. [PT09 PR](https://github.com/Jiannxyz/Studyforge/pull/10) · [PR #11](https://github.com/Jiannxyz/Studyforge/pull/11) · [PR #12](https://github.com/Jiannxyz/Studyforge/pull/12)

## Application acceptance

| Item | Verification and open decision |
| --- | --- |
| State Management (primary option) | Regression tests cover shared refresh, study-session transitions, persistent Undo, preferences and derived metrics. ST3 approval remains open for withdrawal of a submitted adviser plan or amendment of a recorded review. The existing flow preserves the submission and decision history. Confirm the required scope with the instructor before changing that workflow. |
| Combined Guide §5.1 audit order | The service authorizes access before the repository operation. The successful mutation and its audit event commit together. Confirm whether the guide accepts a success event written after the mutation inside that transaction. |
| API integration (additional option) | Automated cases cover all four tasks, consent and cache behavior with controlled responses. A current-revision live run requires the team's configured Gemini access. Repeat it with fictional records if the API option is demonstrated. |
| Responsive source | At `8d9d888`, 24 browser captures cover six routes at 360 px and 1280 px in both themes. The four Dashboard images here are drawn from that run. Native Windows interaction and keyboard-only acceptance remain open. [360 px light](../screenshots/finalization/dashboard-360-light.png) · [360 px dark](../screenshots/finalization/dashboard-360-dark.png) · [1280 px light](../screenshots/finalization/dashboard-1280-light.png) · [1280 px dark](../screenshots/finalization/dashboard-1280-dark.png) |
| Automated verification | The expanded suite at `905716c` passed 380 tests locally on Python 3.14.7 and in both hosted jobs on Python 3.12 and 3.14. PR 14 changed tests and the release procedure. The production source still matches the Windows build input at `8d9d888`. Service and ViewModel branch coverage was 81.22% and combined production coverage was 82.38%. The layer checker found zero violations across 69 files. The trace checker mapped 40 requirements to 41 cases, with 39 passes and two manual checks pending. [Main CI](https://github.com/Jiannxyz/Studyforge/actions/runs/49113676574) |

[Test output](../evidence/pytest.txt) · [Coverage](../evidence/coverage.txt) · [Layer checker](../evidence/check_layers.txt) · [Trace checker](../evidence/trace_check.txt)

## Human IAS evidence checklist

Use the authorized disposable installation, the final candidate revision and fictional accounts. The team records actual results, dates, participant roles, revision and redacted evidence in its official documents. Every classroom verification item below remains pending.

| Cases | Expected evidence for the human team |
| --- | --- |
| G1–G3 | Adaptive salted password hashing and policy, equivalent login failure messages and throttling, expiring sessions, logout and revocation. |
| G4–G6 | Compare the approved permission matrix with all four roles and 18 permission codes, verify central enforcement and confirm administrator safeguards, including last-administrator and self-escalation restrictions. |
| G7–G8 | Review attributable and sanitized audit events. Review the positive and negative direct-service coverage for every role-permission pair. |
| PT01–PT02 | Invalid login and search input fails safely. Repeated failed authentication is throttled and recorded. |
| PT03–PT05 | Cross-account access, direct privileged actions by an unprivileged actor and unauthenticated protected operations are refused. Record applicable denial events. |
| PT06–PT07 | Invalid, expired and revoked opaque sessions are rejected. Revoked access stops on the next protected operation. |
| PT08 | Confidential fields remain masked or encrypted as appropriate. Inspect evidence for accidental exposure of credentials, raw session tokens or keys. |
| PT09 | Intact history verifies. Authorized diagnostics identify the first invalid or missing entry when supported and provide a safe category. Ambiguous cases leave the ID unknown. If startup refuses the installation, preserve the refusal evidence and use the instructor-approved verification path for the diagnostic. Unauthorized roles receive no diagnostic. |
| PT10 | Invalid values fail with safe validation messages and existing valid records are preserved. Record the scope applicable to the desktop release. |
| Recovery and key handling | Restore to a fresh disposable directory, compare fictional records and audit integrity and record measured recovery time and data loss. Account for local key-file access risks, fail-closed key loss or mismatch and the local checkpoint's rollback limits. |
| Peer exchange | Record actual scope, peer findings, fixes and retests. Record contributors' work and AI assistance accurately in the team's disclosure. |
| Development log and disclosure | Gather the actual dated work entries, authors, related commits and required sign-offs. Reconcile disclosed AI uses with the instructor's approval and preserve the team-authored statement. |

Engineering references include `tests/test_authentication.py`, `tests/test_production_hardening.py::test_all_four_roles_against_all_eighteen_service_permissions`, and the checkpoint, revocation, backup and profile regressions in `tests/test_production_security.py`. Relevant production paths are `src/security/audit.py`, `src/security/audit_checkpoint.py`, `src/security/keys.py` and `src/recovery_cli.py`. The HMAC checkpoint authenticates a sealed history anchor. Freshness of events after that anchor and coordinated local rollback remain limitations. Follow CS 319 §15.3 and the documented instructor exception. The team authors the official IAS documents and conducts official verification.

All eight working files are available for team review. The [disclosure](../contribution_and_ai_statement.md) records AI assistance and the unresolved approval scope. These files do not certify official tests, partner work, signatures or adoption of the proposed policies.

| Required path | Outstanding team evidence |
| --- | --- |
| [rbac_gate_check.md](../rbac_gate_check.md) | Actual G1–G8 results and recording references |
| [security_design.md](../security_design.md) | Confirm scenario, catalogue and field classifications |
| [threat_model_and_risks.md](../threat_model_and_risks.md) | Review boundaries and accept or adjust proposed risk ratings |
| [policy_and_compliance.md](../policy_and_compliance.md) | Review proposed policy, institutional responsibilities and privacy mapping |
| [bia_and_recovery.md](../bia_and_recovery.md) | Decide targets and measure the team exercise against them |
| [test_and_pentest_report.md](../test_and_pentest_report.md) | Official results, peer exchange, findings and retests |
| [dev_log.md](../dev_log.md) | Authentic dated team entries and required sign-off |
| [contribution_and_ai_statement.md](../contribution_and_ai_statement.md) | Actual contributions, instructor approval record and AI disclosure |

## Scan results

Bandit 1.9.4 reported one low-severity, medium-confidence B105 on the `_PASSWORD_GUIDANCE` literal in `src/views/accounts.py`. Its text is shown in account forms as guidance. It is a false positive for a hardcoded password. The report retains the finding and records zero medium or high findings. pip-audit 2.10.1 found no known advisories in the pinned `requirements.txt`. [Bandit report](../../security/bandit_report.txt) · [Dependency report](../../security/pip_audit.txt)

## CS 3110 manuscript and academic evidence

The manuscript uses the December 10 Word template and the revised December 13 brief. It describes the archived application source and includes current engineering evidence. The team still needs the approved SRS and lab reconciliation, genuine M2 self-review, actual effort records and UAT with at least three representative users. [Candidate DOCX](../CS3110_AASA_Capstone_Manuscript.docx) · [Candidate PDF](../CS3110_AASA_Capstone_Manuscript.pdf) · [CS 3110 checklist](../testing/cs3110-compliance-review.md)

## Windows x64 acceptance

`dist/final-release-candidate/8d9d888/StudyForge-1.0.0-rc-main-8d9d888-windows-x64.zip` contains the Flet runtime, schemas, assets and trained model. Its SHA-256 is `10d91c12404ab7d2561409b60d1a6036fd564e7bd5fa9adb7ca4e2fdba3a1cdb`. The extracted executable initialized fresh SQLite on the development host using the bundled runtime. Integrity and foreign-key checks passed. The tested database held four roles and zero accounts before first-run setup. The freeze leaves executable inputs unchanged.

- [ ] On a separate Windows x64 computer without Python, verify the ZIP against `SHA256SUMS.txt` with PowerShell `Get-FileHash -Algorithm SHA256`. Extract the entire `StudyForge/` folder.
- [ ] Run `StudyForge.exe` with `_internal` beside it. Record Windows version, checksum, revision and first-run behavior.
- [ ] Use fictional accounts. Verify first-run setup, sign-in, permission-appropriate workspaces, academic CRUD and search, a recommended plan, session transitions, preferences and persistent Undo after restart.
- [ ] Try three ordinary invalid inputs, such as a blank course name, score of 101 and negative study budget. Record the friendly feedback and confirm each submission leaves existing records intact. From a student workspace verify that administrator-only actions are unavailable and no unrelated account data appears.
- [ ] Check 360 px and 1280 px layouts in both themes, the computed R7 DataTable, and keyboard navigation. Capture genuine sanitized screenshots.
- [ ] Verify the packaged model and offline academic workflow. If the secondary API option is demonstrated, use the authorized Gemini configuration, verify all four tasks and reopen a cached result offline.
- [ ] For each task record tester, date, Windows edition/build, package hash, expected outcome, observed outcome and evidence link. Record failures and retests before accepting the package.

## Draft release notes

StudyForge 1.0.0 brings course and assessment tracking, mastery and risk estimates, adaptive study scheduling, persistent preferences and Undo into one Windows desktop workspace. The optional Gemini Study Assistant offers practice quizzes, topic explanations, summaries and answer feedback. Academic planning works offline. The risk model is advisory, and Gemini requests need consent and a configured provider. Administrators manage accounts, Advisers review assigned learners' plans, and Auditors can inspect integrity diagnostics. New installations start with administrator setup.

## Release gate

The four-member roster exception, declarations in both classrooms, Track A, organizational scenario, SDGs and art provenance still require team evidence. Tagging awaits genuine review, green hosted CI, complete academic evidence and independent Windows acceptance. Use the [prepared release commands](final-release-commands.md) after approval.

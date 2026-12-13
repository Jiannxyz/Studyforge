# StudyForge 1.0.0 release candidate

The application source is the PT09-integrated tree from `4d94e22b6c8dae5012f91fd5fd87cd5dd22d12d0`. The Windows build used that same source and dependency inputs as recorded in `9962ad6bad4886ef795c829b30dee7c6a40efb80`. This candidate adds the CS 3110 engineering package, current evidence and scanner reports. The final release awaits review and course evidence. [PT09 integration PR](https://github.com/Jiannxyz/Studyforge/pull/10)

## Application acceptance

| Item | Verification and open decision |
| --- | --- |
| State Management (primary option) | Regression tests cover shared refresh, study-session transitions, persistent Undo, preferences and derived metrics. ST3 approval remains open for withdrawal of a submitted adviser plan or amendment of a recorded review. The existing flow preserves the submission and decision history. Confirm the required scope with the instructor before changing that workflow. |
| Combined Guide §5.1 audit order | The service authorizes access before the repository operation. The successful mutation and its audit event commit together. Confirm whether the guide accepts a success event written after the mutation inside that transaction. |
| API integration (additional option) | Automated cases cover all four tasks, consent and cache behavior with controlled responses. A current-revision live run requires the team's configured Gemini access. Repeat it with fictional records if the API option is demonstrated. |
| Responsive source | The running Flet app was checked in a browser at 360 px and 1280 px in light and dark themes for Dashboard, Topics, Assessments, Planner, Study Sessions and the practice handoff. Windows acceptance and a human keyboard-only pass remain open. [360 px light](../screenshots/finalization/dashboard-360-light.png) · [360 px dark](../screenshots/finalization/dashboard-360-dark.png) · [1280 px light](../screenshots/finalization/dashboard-1280-light.png) · [1280 px dark](../screenshots/finalization/dashboard-1280-dark.png) |
| Local automated verification | Python 3.12.10 and 3.14.7 each passed 370 tests. Service and ViewModel branch coverage was 81.35% on both. The architecture checker found zero violations across 67 files. The trace checker linked 39 requirements to 40 cases, with 38 passed and two human checks pending. |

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

Engineering references include `tests/test_authentication.py`, `tests/test_production_hardening.py`, `tests/test_production_security.py`, `src/security/audit.py`, `src/security/audit_checkpoint.py`, `src/security/keys.py` and `src/recovery_cli.py`. The existing HMAC checkpoint authenticates a sealed history anchor. Freshness of events after that anchor and a coordinated rollback of local state remain limitations.

All eight team-authored IAS documents are pending in the candidate.

| Required path | Outstanding team evidence |
| --- | --- |
| `docs/rbac_gate_check.md` | Actual G1–G8 results and recording references |
| `docs/security_design.md` | Approved scenario, access matrix and data classification |
| `docs/threat_model_and_risks.md` | Trust boundaries, threats and risk decisions |
| `docs/policy_and_compliance.md` | Team policies and relevant privacy mapping |
| `docs/bia_and_recovery.md` | Business impact, recovery objectives and observed recovery results |
| `docs/test_and_pentest_report.md` | Official results, peer exchange, findings and retests |
| `docs/dev_log.md` | Authentic dated team entries and required sign-off |
| `docs/contribution_and_ai_statement.md` | Actual contributions, instructor approval record and AI disclosure |

## Scan results

Bandit 1.9.4 reported one low-severity, medium-confidence B105 at `src/views/accounts.py:27`. The literal is password guidance displayed in the form. The report retains the finding for team review. There were zero medium or high findings. pip-audit 2.10.1 found no known advisories in the pinned `requirements.txt`. [Bandit report](../../security/bandit_report.txt) · [Dependency report](../../security/pip_audit.txt)

## CS 3110 manuscript and academic evidence

The manuscript uses the December 10 Word template and the revised December 13 brief. The engineering package includes the SRS, requirements and test CSVs, UML source and figures, planning inputs, checker tools and reproducible output. The PDF was exported from the candidate DOCX with LibreOffice 26.8.3. It contains 24 pages, 14 rendered figures and 15 matching table-of-contents links. Pages 9 and 19 are section separators. The team still needs to reconcile the manuscript with the approved SRS and laboratory artifacts, provide the actual M2 self-review, verify effort records and complete representative UAT with at least three users. A keyboard-only check and an independent Windows check remain open. [Candidate DOCX](../CS3110_AASA_Capstone_Manuscript.docx) · [Candidate PDF](../CS3110_AASA_Capstone_Manuscript.pdf) · [CS 3110 release plan](cs3110-release-plan.md)

## Windows x64 acceptance

`StudyForge-1.0.0-rc-windows-x64.zip` contains the Flet runtime, schema files, assets and trained model. Its SHA-256 is `8af31d3e510d4372a462ed52b20642e7fee85ce69f1ad46eba554a0a684a5bb8`. The ZIP and checksum manifest are local build artifacts. The extracted executable initialized a fresh database on the development host with Python absent from PATH. SQLite integrity and foreign-key checks passed. The fresh database contained four roles and zero user accounts.

- [ ] On a separate Windows x64 computer without Python, verify the ZIP against `SHA256SUMS.txt` with PowerShell `Get-FileHash -Algorithm SHA256`. Extract the entire `StudyForge/` folder.
- [ ] Run `StudyForge.exe` with `_internal` beside it. Record Windows version, checksum, revision and first-run behavior.
- [ ] Use fictional accounts. Verify first-run setup, sign-in, permission-appropriate workspaces, academic CRUD and search, a recommended plan, session transitions, preferences and persistent Undo after restart.
- [ ] Check 360 px and 1280 px layouts in both themes, the computed R7 DataTable, and keyboard navigation. Capture genuine sanitized screenshots.
- [ ] Verify the packaged model and offline academic workflow. If the secondary API option is demonstrated, use the authorized Gemini configuration, verify all four tasks and reopen a cached result offline.
- [ ] Record failures, evidence and retest results before accepting the package.

## Draft release notes

StudyForge 1.0.0 brings course and assessment tracking, mastery and risk estimates, adaptive study scheduling, persistent preferences and Undo into one Windows desktop workspace. The optional Gemini Study Assistant offers practice quizzes, topic explanations, summaries and answer feedback. Academic planning works offline. The risk model is advisory, and Gemini requests need consent and a configured provider. Administrators manage accounts, Advisers review assigned learners' plans, and Auditors can inspect integrity diagnostics. New installations start with administrator setup.

## Release gate

The current candidate is for teammate review. The four-member roster exception, declarations in both classrooms, Track A, organizational scenario, SDGs and crest provenance still require the team's evidence. After genuine review, green hosted CI, completed course evidence and independent Windows acceptance, the team can authorize tagging. Both `v1.0.0` and `ias-final` must point to the same reviewed commit with evidence included. Create the prescribed source ZIPs from that revision using `git archive` and the approved team name. Keep the Windows executable ZIP separate. Publish and submit after approval, and add actual Unlisted recording links through the allowed README-only post-tag update.

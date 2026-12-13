# StudyForge final SRS requirements baseline

This working baseline describes the application at `8d9d888a68a0a340cf16b8adfb590257d0a03374`. It reconciles the supplied concept paper with the observed local-first implementation. Instructor confirmation of the roster, combined declaration and scope decisions remains outstanding.

The authoritative machine-readable trace set is `docs/testing/requirements.csv` and `docs/testing/test_cases.csv`. Every requirement below has a unique identifier, one singular shall statement, a source anchor, fit criterion, verification method, and current status in the manuscript. `PASS` in the trace CSV means the named regression passed in the current evidence run; `NOT RUN` identifies a human verification that cannot be fabricated.

## Functional requirements

| ID | Requirement | Priority | Current implementation status |
| --- | --- | --- | --- |
| REQ-F-001 | First-run administrator provisioning | Must | Implemented; automated regression. |
| REQ-F-002 | Sign-in and sign-out | Must | Implemented; automated regression. |
| REQ-F-003 | Course management | Must | Implemented; automated regression. |
| REQ-F-004 | Topic management with difficulty and deadline | Must | Implemented; automated regression. |
| REQ-F-005 | Assessment recording | Must | Implemented; automated regression. |
| REQ-F-006 | Retakes and corrections | Must | Implemented; automated regression. |
| REQ-F-007 | Derived dashboard analytics | Must | Implemented. The redesigned dashboard retains the computed risk DataTable. |
| REQ-F-008 | Local learning-risk prediction | Should | Implemented; benchmark limitation documented. |
| REQ-F-009 | Explainable adaptive priority | Must | Implemented; automated regression. |
| REQ-F-010 | Read-only plan preview | Must | Implemented; automated regression. |
| REQ-F-011 | Current-preview confirmation and stale-plan rejection | Must | Implemented; automated regression. |
| REQ-F-012 | Four-state study-session transitions | Must | Implemented; automated regression. |
| REQ-F-013 | Missed-session rescheduling with retained history | Must | Implemented; automated regression. |
| REQ-F-014 | Persistent preferences | Must | The workspace appearance selector persists theme changes and preserves the saved study budget. |
| REQ-F-015 | Persistent undo | Must | Implemented; automated regression. |
| REQ-F-016 | Assigned-adviser plan review | Must | Implemented; automated regression. |
| REQ-F-017 | Administrator account management | Must | Implemented; automated regression. |
| REQ-F-018 | Auditor integrity review | Must | Implemented; automated regression. |
| REQ-F-019 | AI practice quiz | Should | Implemented with mock-transport regression; live provider depends on configuration. |
| REQ-F-020 | AI topic explanation | Should | Implemented with mock-transport regression; live provider depends on configuration. |
| REQ-F-021 | AI material summary | Should | Implemented with mock-transport regression; live provider depends on configuration. |
| REQ-F-022 | AI answer feedback | Should | Implemented with mock-transport regression; live provider depends on configuration. |
| REQ-F-023 | Encrypted AI response cache | Should | Implemented; automated regression. |
| REQ-F-024 | Explicit AI practice-result saving | Should | Implemented; automated regression. |
| REQ-F-025 | Authorized local backup and restore | Must | Implemented; automated regression. |
| REQ-F-026 | Manage the signed-in account's local profile picture | Should | Settings supports upload, replacement and removal. TC-041 covers persistence, protected storage, isolation and removal. |

## Nonfunctional requirements

| ID | Category | Priority | Current implementation status |
| --- | --- | --- | --- |
| REQ-NF-PERF-01 | Performance: local scheduling responsiveness | Should | Measured under the documented synthetic benchmark condition. |
| REQ-NF-PERF-02 | Performance: provider timeout handling | Must | Implemented and mock-tested. |
| REQ-NF-USAB-01 | Usability: responsive layout preservation | Must | Automated source-view regression; final native package recheck remains pending. |
| REQ-NF-USAB-02 | Usability: keyboard accessibility | Must | Human keyboard-only verification pending; no PASS is claimed. |
| REQ-NF-IF-01 | Consent before external transmission | Must | TC-030 verifies zero calls without consent. The local service sends the topic and task inputs after consent. The provider receives no consent flag. |
| REQ-NF-DATA-01 | Data integrity | Must | Implemented and automated regression. |
| REQ-NF-RELY-01 | Reliability: atomic plan save | Must | Implemented and automated regression. |
| REQ-NF-AVAIL-01 | Availability: local-first operation without provider | Must | Implemented and automated regression. |
| REQ-NF-MAINT-01 | Maintainability: layer boundaries | Must | Implemented and checked by the CS 3110 layer tool. |
| REQ-NF-PORT-01 | Portability: standalone Windows package | Must | Packaging/clean-machine human verification pending; no PASS is claimed. |
| REQ-NF-SEC-01 | Security: authentication | Must | Implemented and automated regression. |
| REQ-NF-SEC-02 | Security: authorization and scope | Must | Implemented and automated regression. |
| REQ-NF-SEC-03 | Security: encrypted sensitive local data | Must | Includes local profile pictures. TC-038 and TC-041 cover protected storage. |
| REQ-NF-SEC-04 | Report the first identifiable invalid or missing audit entry with a safe failure category | Must | Integrated and regression-tested. Official PT09 remains pending. |

## Deferred and explicitly limited scope

| ID | Scope decision | Reason and current status |
| --- | --- | --- |
| DEF-01 | Hosted multi-device synchronization | Not implemented. The observed product is a per-installation local desktop application. |
| DEF-02 | Institutional or high-stakes academic decisions | Out of scope. Risk and priority are study-support signals, not grading or eligibility decisions. |
| DEF-03 | Advanced deep knowledge tracing and reinforcement learning | Not implemented. The bundled predictor has documented OULAD proxy-data limitations. |
| DEF-04 | Live Gemini availability guarantee | Out of scope. New generation needs explicit consent, a configured provider, and network access; validated cache remains local. |

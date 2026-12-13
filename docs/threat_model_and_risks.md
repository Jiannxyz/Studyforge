# StudyForge threat model and risk register

AI-assisted draft for AASA review, 13 December 2026. Application source `8d9d888`. Scores are proposed engineering judgments. The team must confirm priorities, residual risks and ownership before adoption.

## Assets and boundaries

Protect the integrity of grades, study history, adviser decisions, permissions, audit history and the bundled model. Keep account details, pictures, study material, cached answers, credentials and installation keys confidential. Keep local study and recovery available when the network fails. The Windows user and the installation directory form part of the trust assumptions.

```mermaid
flowchart LR
  U[Account holder] -->|B1 input| V[Flet and ViewModels]
  V -->|B2 commands| S[Services and access checks]
  S -->|B3 scoped reads and writes| D[(SQLite and audit events)]
  K[Environment or local key file] -->|B3 key access| S
  S -->|B3 verification| C[Local checkpoint and model files]
  S -->|B4 consented study fields| G[Gemini HTTPS endpoint]
  G -->|B4 generated content| S
  S -->|B5 snapshot| A[Restricted backup storage]
  A -->|B5 verified recovery| R[New installation directory]
```

B2 is a logical boundary inside the same process. It prevents the interface from being the sole access control. An attacker controlling the whole operating system is outside the protection a local application alone can provide.

## STRIDE analysis

Each row identifies what can go wrong at one boundary. The register below links those threats to implementation evidence.

| Boundary | Spoofing | Tampering | Repudiation | Information disclosure | Denial of service | Elevation of privilege |
| --- | --- | --- | --- | --- | --- | --- |
| B1 User to desktop | Borrowed account | Invalid score | Disputed change | Visible screen or password | Repeated sign-in failures | Requested privileged account |
| B2 Desktop to services | Expired session | Changed record reference | Disputed review | Other learner's progress | Repeated submissions | Unassigned or self-review |
| B3 Process to local storage | Substituted installation | Altered audit history | Missing event | Database and keys copied together | Missing key or model | Unexpected role assignment |
| B4 Client to provider | Wrong provider identity | Malformed generated result | Disputed consent | Personal text in learning input | Provider timeout | Generated content treated as authority |
| B5 Backup and recovery | Wrong installation keys | Changed snapshot | Disputed restore | Exposed backup | Unavailable recovery media | Old session retained |

## Risk register

Likelihood (L) and impact (I) each range from 1 (unlikely or limited) to 5 (frequent or severe). Score = L × I before treatment. A test supports a specific mitigation. It cannot prove that risk is zero. Evidence names identify existing pytest functions on the application revision.

| ID | Risk | L | I | Score | Treatment and implemented control | Verification |
| --- | --- | ---: | ---: | ---: | --- | --- |
| R01 | B1 account impersonation | 3 | 5 | 15 | Reduce through Argon2id, generic failures and persistent throttling | `test_throttling_survives_service_recreation_and_uses_generic_errors` |
| R02 | B1 invalid academic data | 3 | 3 | 9 | Reduce through domain validation and bounded errors | `test_invalid_fields_return_readable_compatible_errors` |
| R03 | B2 stale session | 3 | 5 | 15 | Reduce through live expiry and revocation | `test_deactivation_and_password_change_revoke_existing_sessions` |
| R04 | B2 access beyond assigned role | 3 | 5 | 15 | Reduce through live permission checks | `test_all_four_roles_against_all_eighteen_service_permissions` |
| R05 | B2 cross-account read or write | 3 | 5 | 15 | Reduce through service ownership checks | `test_roles_ownership_adviser_scope_and_revocation` |
| R06 | B2 inappropriate adviser decision | 2 | 5 | 10 | Reduce through assignment, snapshot and self-review checks | `test_adviser_scope_submission_snapshot_and_live_revocation` |
| R07 | B3 confidential name exposure | 3 | 4 | 12 | Reduce through encryption and masked administration views | `test_admin_account_projection_encryption_and_revocation` |
| R08 | B3 audit history altered | 2 | 5 | 10 | Reduce through chained authentication and sealed checkpoints | `test_audit_diagnostic_reports_the_first_failure`, `test_sealed_audit_checkpoint_detects_tail_deletion` |
| R09 | B3 installation key unavailable | 2 | 5 | 10 | Reduce integrity risk through rejection of absent or mismatched keys. Keep a separately protected copy for availability | `test_existing_installation_refuses_missing_and_wrong_keys`. Independent custody check pending |
| R10 | B4 unintended disclosure | 3 | 4 | 12 | Avoid unnecessary transmission through local consent and task-specific requests | `test_request_sends_only_scoped_fields_and_practice_refreshes_state` |
| R11 | B4 malformed or unavailable provider | 4 | 2 | 8 | Reduce through structured validation, bounded requests and preserved cached content | `test_failed_generation_preserves_saved_response`, `test_unavailable_network_has_a_safe_message` |
| R12 | B5 corrupt backup or session reuse | 2 | 5 | 10 | Reduce through authenticated restoration to a new destination and session revocation | `test_authenticated_backup_and_disposable_cli_restore` and [recovery observations](bia_and_recovery.md) |

## Review priorities

Protect the installation and recovery media first. Local file access may expose both the SQLite data and the keys. A coordinated rollback of database and checkpoint can escape local detection. Audit verification covers the retained history and its authenticated anchor. It cannot establish a complete external chronology. A user can still type sensitive information into an optional study prompt. Keep exercise data fictional and review the selected inputs.

Before release the team should review R01, R03, R04 and R05 with the [access gate evidence](rbac_gate_check.md), confirm independent recovery custody and record the outcome of the authorized peer exchange in the [test report](test_and_pentest_report.md). Reassess the model if the application leaves the local desktop environment.

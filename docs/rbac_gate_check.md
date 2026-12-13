# Access control gates

AASA / StudyForge 1.0.0 candidate, application revision `8d9d888`. AI-assisted evidence index for team review, 13 December 2026. The final column belongs to the team. NOT RUN means no official result has been supplied.

The [targeted run](evidence/ias-local-regressions.txt) records 25 passing cases on fictional installations. The [database observation](evidence/ias-disposable-observations.json) records the installed grants and an intact audit verification. The [authorization report](test_and_pentest_report.md) explains the scope of the assertions.

| Gate | Production source | Existing or newly observed evidence | Official result |
| --- | --- | --- | --- |
| G1 Password storage | [Password policy and Argon2id storage](../src/security/authentication.py#L70) | `test_new_password_policy_and_argon2id_encoding` | NOT RUN |
| G2 Login handling | [Sign-in and throttling](../src/security/authentication.py#L110) | `test_throttling_survives_service_recreation_and_uses_generic_errors` and inactive-account checks | NOT RUN |
| G3 Session handling | [Session validation and logout](../src/security/authentication.py#L136), [revocation trigger](../src/data/identity_schema.sql#L55) | `test_session_lifecycle_and_audit_fields`, `test_deactivation_and_password_change_revoke_existing_sessions` | NOT RUN |
| G4 Roles and permissions as data | [Role catalog](../src/security/authorization.py#L28), [seed and grant queries](../src/data/authorization_repository.py#L38) | `test_first_run_roles_keys_and_repeated_provisioning` and fresh SQLite catalog observation below | NOT RUN |
| G5 Central enforcement | [Live grant and scope checks](../src/security/authorization.py#L61), [service boundary](../src/security/protected_operations.py#L65) | Full role-permission regression and `test_adviser_scope_submission_snapshot_and_live_revocation` | NOT RUN |
| G6 Safe administration | [Account state changes](../src/security/accounts.py#L418), [role assignment](../src/security/accounts.py#L487) | `test_sensitive_admin_actions_require_password_and_permission_revocation_is_live` | NOT RUN |
| G7 Audit trail | [Audit writer](../src/security/audit.py#L27), [protected outcomes](../src/security/protected_operations.py#L102), [authorized detail](../src/security/accounts.py#L598) | Authentication audit-field regression and an intact Auditor verification with 9 verified entries. See the separate PT09 sheet for failure-coverage references. | NOT RUN |
| G8 Authorization tests | [Direct-service test](../tests/test_production_hardening.py#L285) | One passing test covering all 72 role-permission pairs and scope-appropriate fixtures | NOT RUN |

## Review record

Compare the [role matrix](security_design.md#permission-matrix) against the current installation. Record the tested SHA, date, tester, expected and observed result, and redacted evidence link per gate. A denied operation and an unavailable record have different meanings. Report both precisely. A failed gate stays open until the fix and retest have evidence.

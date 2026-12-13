# Security design and access policy

StudyForge 1.0.0 candidate, application `8d9d888`. AI-assisted engineering draft for team review. Track A is the team selection in the README. The original classroom declarations, four-member exception and instructor confirmation of scope remain unverified.

## Purpose and access model

The prototype models a higher education academic advising and student learning support unit. Students retain their own academic history. An adviser needs an assigned student's progress and the submitted snapshot to give feedback. An administrator manages access to the installation. A separate auditor inspects the history. The scenario uses fictional data.

RBAC separates these responsibilities. Ownership and assignment checks further restrict the record a role can operate on. An adviser can review an assigned submission but cannot review their own, including when also a Student. This follows the integrity goal of Biba by separating learner assertions from adviser decisions. It is a limited analogy. StudyForge has no formal lattice of security levels.

## Control traceability

C denotes confidentiality, I integrity and A availability. Risk names follow CS 319 section 5.3. The [test report](test_and_pentest_report.md) covers residual risks and scan evidence.

| Requirement | Control and source | CIA | OWASP risk |
| --- | --- | --- | --- |
| S1 Identity lifecycle | [First-run provisioning](../src/security/accounts.py#L105), [registration policy](../src/security/accounts.py#L138), [administration](../src/security/accounts.py#L324) and [last-admin safeguards](../src/security/accounts.py#L418). Student self-registration depends on the administrator-controlled setting. | I, C | Security Misconfiguration, Broken Access Control |
| S2 Authentication | [Argon2id storage](../src/security/authentication.py#L70), [generic sign-in failure and throttling](../src/security/authentication.py#L110), [reauthentication](../src/security/authentication.py#L153). | C, I | Identification and Authentication Failures, Cryptographic Failures |
| S3 Session handling | [Thirty-minute opaque sessions](../src/security/authentication.py#L18), [digest and active account validation](../src/security/authentication.py#L136), [logout](../src/security/authentication.py#L175) and [database revocation trigger](../src/data/identity_schema.sql#L55). | C, I | Identification and Authentication Failures |
| S4 RBAC | [Stored roles and grants](../src/data/identity_schema.sql#L20), [central live permission evaluation](../src/security/authorization.py#L61) and the [observed matrix](#permission-matrix). | C, I | Broken Access Control |
| S5 Protected resources | [Course commands](../src/services/production_academic.py#L141), [assessment commands](../src/services/production_academic.py#L240), [sessions](../src/services/production_academic.py#L318) and [ownership and adviser scopes](../src/security/authorization.py#L80). | C, I | Broken Access Control (object and function level) |
| S6 Audit integrity | [Audit append and verify](../src/security/audit.py#L33), [authenticated checkpoint](../src/security/audit_checkpoint.py#L37) and [Auditor diagnostic](../src/security/accounts.py#L598). [PT09 references](test_and_pentest_report.md#pt09-diagnostic) describe the supported output and limits. | I | Security Logging and Monitoring Failures |
| S7 Data protection | [Installation key handling and encrypted fields](../src/security/keys.py#L22), [protected profile data](../src/security/accounts.py#L282), [AI cache repository](../src/data/ai_repository.py#L19). Account display names, profile pictures and saved AI responses use application encryption. | C | Cryptographic Failures |
| S8 Input and errors | [Academic contracts](../src/services/academic_contracts.py), [picture validation](../src/security/profile_picture.py), [protected operation error mapping](../src/security/protected_operations.py#L102) and [bounded operational logging](../src/app_logging.py#L19). | C, I, A | Injection, Security Misconfiguration |
| S9 Backup and restoration | [Authenticated backup](../src/security/accounts.py#L644), [archive verification and restore](../src/security/recovery.py#L26), [recovery CLI](../src/recovery_cli.py#L15) and [local observations](bia_and_recovery.md). | A, I | Software and Data Integrity Failures |
| Dependencies | [Pinned packages](../requirements.txt) and [recorded audit](../security/pip_audit.txt) | C, I, A | Vulnerable and Outdated Components |

## Trust and transaction boundaries

[Desktop composition](../src/desktop_lifecycle.py) connects Flet views to ViewModels and production services. [Protected operations](../src/security/protected_operations.py) resolve the live session and current grants. Access is denied if the requested permission is absent. Owner checks follow the course or topic relationship. The storage layer uses parameterized SQLite statements. Scope and authentication failures are separate from a missing record.

For a protected write the service reserves the transaction, checks the checkpoint, identifies the actor and checks scope. It performs the change and adds the success event before commit. A raised error rolls the transaction back. Denials use a separate logging path. Confirm acceptance of this success-event ordering under Combined Guide section 5.1. [Layer decision](architecture/adr/0001-combined-layer-dependencies.md) and [data relationships](srs/data-dictionary.md) give the implementation boundaries.

The identity layer relates users to roles and roles to permissions through join tables. The course owner references the account identifier. Topics belong to courses, and attempts and sessions belong to topics. Assignments bind learners to advisers. Reviewers act on submitted plan snapshots. Undo retains earlier academic values separately from audit history.

## Permission matrix

On a disposable installation, the production lifecycle seeded **4 roles, 18 permission codes, and 31 role-to-permission links** in a new fictional SQLite installation. The stored grants matched `ROLE_GRANTS`. An em dash means the role has no seeded grant for that permission. The direct-service regression separately exercises the live implementation. Its allowed Undo path uses an unavailable reference to distinguish authorization from record existence.

| Permission | Student | Academic Adviser | Administrator | Auditor |
| --- | --- | --- | --- | --- |
| `account:manage` | — | — | Accounts | — |
| `advising:read` | — | Assigned learners | — | — |
| `assessment:read` | Own | — | Own | — |
| `assessment:write` | Own | — | Own | — |
| `audit:read` | — | — | — | Read and verify |
| `course:read` | Own | — | Own | — |
| `course:write` | Own | — | Own | — |
| `dashboard:read` | Own | — | Own | — |
| `preferences:read` | Own | — | Own | — |
| `preferences:write` | Own | — | Own | — |
| `role:assign` | — | — | Accounts | — |
| `session:read` | Own | — | Own | — |
| `session:write` | Own | — | Own | — |
| `study_plan:review` | — | Assigned submissions | — | — |
| `topic:read` | Own | — | Own | — |
| `topic:write` | Own | — | Own | — |
| `undo:apply` | Own | — | Own | — |
| `undo:read` | Own | — | Own | — |

Student and Academic Adviser may be combined. Administrator and Auditor are exclusive. The Administrator's academic grants remain owner-scoped. Adviser reviews require an assignment and exclude self-review. The newer profile picture workflow derives the subject from the live session and uses an own-account operation. It adds no catalog entry. [Compatibility and scopes](../src/security/authorization.py#L47) · [Profile service](../src/security/accounts.py#L282)

The thirteen own-record permissions support creating and revising academic records, reading derived progress, scheduling, saving preferences and restoring eligible changes. They allow administrators to maintain personal study records without granting access to another student's private history. The two administration grants separate account maintenance from role assignment. Advising separates progress access from review decisions. Audit access permits reading and integrity checks only. [Live evaluation](../src/security/authorization.py) intersects database grants with the role catalogue. Missing, incompatible or unrecognized grants cannot expand access.

## Credentials, sessions and keys

The first administrator chooses credentials during provisioning. Student registration depends on installation policy. Passwords require at least 12 characters, at most 1,024 UTF-8 bytes and a common-value check. Argon2id verifiers have individual salts. Generic sign-in failures and a five-failure throttle within a 15-minute window limit repeated attempts. A successful sign-in creates an opaque 30-minute token. The service keeps the token and the database retains its digest. Logout, expiry, deactivation and password changes invalidate access. Sensitive administration requires renewed confirmation.

Two independent keys protect field encryption and audit authentication. The launcher accepts the configured pair or creates a separate local key file for a new installation. Missing or mismatched keys on existing data stop startup. Fernet protects selected fields. Most academic data remains readable to someone with filesystem access. A copy of the entire local data folder may include the keys. Restrict access to the OS account and retain an independent protected recovery copy. [Checkpoint limits](test_and_pentest_report.md#pt09-diagnostic) and [recovery procedures](bia_and_recovery.md) apply.

## Field classification

This proposed handling scheme covers all 106 declared columns in the [23-table inventory](srs/sqlite-column-inventory.md). Internal fields support the application catalogue. Confidential fields identify accounts or describe activity and study records. Restricted fields include credentials, cryptographic state and protected payloads. A category describes required handling, not evidence of encryption.

| Table | Internal | Confidential | Restricted |
| --- | --- | --- | --- |
| `academic_undo` | - | `undo_id`, `actor_id`, `entity`, `record_id`, `action`, `label`, `performed_at`, `consumed_at` | `before_json`, `after_json` |
| `account_profile_pictures` | - | `user_id` | `protected_picture` |
| `adviser_assignments` | - | `adviser_id`, `learner_id` | - |
| `ai_response_cache` | - | `owner_id`, `topic_id`, `task`, `fingerprint`, `provider`, `model`, `generated_at` | `protected_content` |
| `assessment_results` | - | `result_id`, `topic_id`, `assessment_name`, `assessment_name_key`, `attempt_no`, `attempted_on`, `score_percent`, `deleted_at` | - |
| `courses` | - | `course_id`, `owner_id`, `code`, `name`, `description`, `deleted_at` | - |
| `desktop_sessions` | - | `user_id`, `expires_at` | `token_digest` |
| `permissions` | `id`, `code` | - | - |
| `plan_submissions` | - | `submission_id`, `author_id`, `plan_date`, `submitted_at`, `reviewer_id`, `reviewed_at`, `decision` | - |
| `role_permissions` | `role_id`, `permission_id` | - | - |
| `roles` | `id`, `name` | - | - |
| `saved_plans` | - | `preview_ref`, `actor_id`, `plan_date`, `preview_digest` | `receipt` |
| `security_audit` | - | `event_id`, `occurred_at`, `actor_id`, `action`, `outcome`, `resource_type`, `resource_id` | `previous_mac`, `event_mac` |
| `security_state` | - | `name` | `value` |
| `sign_in_attempts` | - | `failures`, `reset_at` | `bucket` |
| `student_registration_attempts` | - | `id`, `attempts`, `reset_at` | - |
| `study_preferences` | - | `owner_id`, `daily_budget_minutes`, `theme` | - |
| `study_sessions` | - | `session_id`, `topic_id`, `scheduled_date`, `planned_minutes`, `actual_minutes`, `status`, `outcome_at`, `rescheduled_from_id`, `deleted_at` | - |
| `submitted_plan_sessions` | - | `submission_id`, `session_id`, `planned_minutes` | - |
| `submitted_saved_plans` | - | `preview_ref`, `submission_id` | - |
| `topics` | - | `topic_id`, `course_id`, `title`, `difficulty`, `next_assessment_on`, `deleted_at` | - |
| `user_roles` | - | `user_id`, `role_id` | - |
| `users` | - | `id`, `username`, `is_active`, `created_at`, `updated_at` | `password_hash`, `display_name` |

Public project materials include the manual, licensed assets and published model description. Unsubmitted form text, topic inputs and generated answers inherit the underlying confidential classification. Raw passwords, session tokens, API credentials, installation keys, checkpoint files and recovery archives are restricted. Operational logs are internal and must be reviewed before sharing. See the [proposed handling procedures](policy_and_compliance.md).

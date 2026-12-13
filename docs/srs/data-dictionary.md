# StudyForge data dictionary

## Status and scope

This dictionary is derived from the checked-in SQLite DDL in
`src/data/identity_schema.sql` and `src/data/schema.sql` on the documentation
branch. It describes the implemented local desktop schema, not a hosted or
multi-campus deployment. IDs are positive integer surrogate keys unless a
table explicitly uses a composite or text key. The [column inventory](sqlite-column-inventory.md) records every declared column, type, nullability, default and foreign key from an in-memory initialization of the two schema files. Application repositories own database access.

## Identity and access tables

| Table | Purpose | Key fields and constraints |
| --- | --- | --- |
| `users` | Local account identity | `id` PK; unique case-insensitive `username`; password verifier, display name, active flag, creation/update timestamps. |
| `account_profile_pictures` | Optional local picture for an account | `user_id` INTEGER PK/FK to `users.id` with cascading deletion. `protected_picture` stores a nonempty encrypted BLOB up to 3 MiB. Picture removal deletes the row. |
| `roles` | Named RBAC role | `id` PK; unique case-insensitive `name`. |
| `permissions` | Atomic permission vocabulary | `id` PK; unique nonblank `code`. |
| `user_roles` | User-to-role assignment | Composite PK (`user_id`, `role_id`); both FK to identity tables. |
| `role_permissions` | Role-to-permission assignment | Composite PK (`role_id`, `permission_id`); both FK. |
| `sign_in_attempts` | Rate-limit bucket state | `bucket` PK, positive `failures`, integer `reset_at`; no credentials stored. |
| `student_registration_attempts` | Registration throttle state | Singleton `id = 1`, positive attempts and reset time. |
| `desktop_sessions` | Authenticated desktop sessions | SHA-256 `token_digest` BLOB PK, `user_id` FK, integer expiry; session rows are revoked by a trigger after deactivation or password change. |
| `security_audit` | Tamper-evident security event chain | `event_id` PK, timestamp, optional actor/resource, bounded action/outcome, 32-byte previous and event MACs. |
| `security_state` | Security metadata | Nonblank `name` PK and value, stored without rowid. |
| `adviser_assignments` | Approved adviser/learner visibility link | Composite PK (`adviser_id`, `learner_id`); both FK and cannot be equal. |
| `plan_submissions` | Student plan submitted for review | `submission_id` PK, author/reviewer FKs, plan date, UTC submission/review values and decision; reviewer cannot be author. |
| `submitted_plan_sessions` | Immutable submitted-plan session snapshot | Composite PK (`submission_id`, `session_id`), nonzero minutes, both FKs. |

## Academic and assistant tables

| Table | Purpose | Key fields and constraints |
| --- | --- | --- |
| `courses` | Student-owned course | `course_id` PK, owner FK, bounded code/name/description and soft-delete timestamp. A partial unique index prevents duplicate active owner/code pairs. |
| `topics` | Course topic | `topic_id` PK, course FK, bounded title, 1–5 difficulty, optional assessment date and soft deletion. Active titles are unique per course. |
| `assessment_results` | Attempted assessment | `result_id` PK, topic FK, bounded assessment name/key, positive attempt number, ISO local academic date and score 0–100 to two decimals. Active attempts are unique by topic/name/attempt. |
| `study_sessions` | Planned or recorded study session | `session_id` PK, topic FK, local scheduled date, 1–1440 minute planned/actual values, constrained state, UTC outcome instant, optional prior-session link and soft deletion. Partial indexes prevent simultaneous active sessions for one topic/day or duplicate replacements. |
| `study_preferences` | Per-user planning preference | `owner_id` is PK/FK; daily budget 0–1440 whole minutes and `system`, `light`, or `dark` theme. |
| `academic_undo` | Persistent undo record | `undo_id` PK, actor FK, entity/record/action/label, before/after JSON, time and optional consumption time. Only the latest unconsumed actor item is indexed. |
| `saved_plans` | Preview receipt for a later atomic save | Text `preview_ref` PK, actor FK, plan date, receipt and preview digest. |
| `submitted_saved_plans` | Link between saved preview and plan submission | Preview reference PK/FK and unique submission FK. |
| `ai_response_cache` | Protected, scoped assistant result cache | Composite PK (`owner_id`, `topic_id`, `task`), SHA-256 fingerprint, encrypted/protected content, provider/model and generated timestamp. |

## Integrity, retention, and privacy boundaries

Foreign keys express ownership and relationships; repository transactions
apply the business transitions. Soft-deleted academic records remain available
to the application workflow rather than being silently overwritten. Completed
and missed sessions retain their history, while a reschedule creates a linked
replacement. Submitted plan session rows preserve the submission snapshot.

The production schema stores password *verifiers* and session token digests,
not plaintext passwords or raw session tokens. The audit chain is designed for
integrity verification. The cache stores only the scoped AI result associated
with its owner/topic/task; prompts, API keys, and real student data must not be
put in this document, fixtures, screenshots, or release evidence.

The repository currently has no approved institution-wide retention schedule,
cloud synchronisation policy, or privacy impact assessment. Those are release
and governance decisions pending human/course confirmation, not inferred
claims of compliance.

# SQLite column inventory

Application source `8d9d888`. SQLite initialized both committed schema files in memory. The inventory records declared columns, defaults and relationships without installation data.

[Data dictionary](data-dictionary.md) ? [Academic DDL](../../src/data/schema.sql) ? [Identity DDL](../../src/data/identity_schema.sql)

## `academic_undo`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `undo_id` | `INTEGER` | ? | ? | PK 1 |
| `actor_id` | `INTEGER` | Yes | ? | `users.id` (NO ACTION) |
| `entity` | `TEXT` | Yes | ? | ? |
| `record_id` | `INTEGER` | Yes | ? | ? |
| `action` | `TEXT` | Yes | ? | ? |
| `label` | `TEXT` | Yes | ? | ? |
| `before_json` | `TEXT` | Yes | ? | ? |
| `after_json` | `TEXT` | Yes | ? | ? |
| `performed_at` | `TEXT` | Yes | ? | ? |
| `consumed_at` | `TEXT` | ? | ? | ? |

## `account_profile_pictures`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `user_id` | `INTEGER` | ? | ? | PK 1, `users.id` (CASCADE) |
| `protected_picture` | `BLOB` | Yes | ? | ? |

## `adviser_assignments`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `adviser_id` | `INTEGER` | Yes | ? | PK 1, `users.id` (NO ACTION) |
| `learner_id` | `INTEGER` | Yes | ? | PK 2, `users.id` (NO ACTION) |

## `ai_response_cache`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `owner_id` | `INTEGER` | Yes | ? | PK 1, `users.id` (NO ACTION) |
| `topic_id` | `INTEGER` | Yes | ? | PK 2, `topics.topic_id` (NO ACTION) |
| `task` | `TEXT` | Yes | ? | PK 3 |
| `fingerprint` | `TEXT` | Yes | ? | ? |
| `protected_content` | `TEXT` | Yes | ? | ? |
| `provider` | `TEXT` | Yes | ? | ? |
| `model` | `TEXT` | Yes | ? | ? |
| `generated_at` | `TEXT` | Yes | ? | ? |

## `assessment_results`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `result_id` | `INTEGER` | ? | ? | PK 1 |
| `topic_id` | `INTEGER` | Yes | ? | `topics.topic_id` (NO ACTION) |
| `assessment_name` | `TEXT` | Yes | ? | ? |
| `assessment_name_key` | `TEXT` | Yes | ? | ? |
| `attempt_no` | `INTEGER` | Yes | `1` | ? |
| `attempted_on` | `TEXT` | Yes | ? | ? |
| `score_percent` | `REAL` | Yes | ? | ? |
| `deleted_at` | `TEXT` | ? | ? | ? |

## `courses`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `course_id` | `INTEGER` | ? | ? | PK 1 |
| `owner_id` | `INTEGER` | Yes | ? | `users.id` (NO ACTION) |
| `code` | `TEXT` | Yes | ? | ? |
| `name` | `TEXT` | Yes | ? | ? |
| `description` | `TEXT` | Yes | `''` | ? |
| `deleted_at` | `TEXT` | ? | ? | ? |

## `desktop_sessions`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `token_digest` | `BLOB` | Yes | ? | PK 1 |
| `user_id` | `INTEGER` | Yes | ? | `users.id` (CASCADE) |
| `expires_at` | `INTEGER` | Yes | ? | ? |

## `permissions`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `id` | `INTEGER` | ? | ? | PK 1 |
| `code` | `TEXT` | Yes | ? | ? |

## `plan_submissions`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `submission_id` | `INTEGER` | ? | ? | PK 1 |
| `author_id` | `INTEGER` | Yes | ? | `users.id` (NO ACTION) |
| `plan_date` | `TEXT` | Yes | ? | ? |
| `submitted_at` | `TEXT` | Yes | ? | ? |
| `reviewer_id` | `INTEGER` | ? | ? | `users.id` (NO ACTION) |
| `reviewed_at` | `TEXT` | ? | ? | ? |
| `decision` | `TEXT` | ? | ? | ? |

## `role_permissions`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `role_id` | `INTEGER` | Yes | ? | PK 1, `roles.id` (NO ACTION) |
| `permission_id` | `INTEGER` | Yes | ? | PK 2, `permissions.id` (NO ACTION) |

## `roles`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `id` | `INTEGER` | ? | ? | PK 1 |
| `name` | `TEXT` | Yes | ? | ? |

## `saved_plans`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `preview_ref` | `TEXT` | Yes | ? | PK 1 |
| `actor_id` | `INTEGER` | Yes | ? | `users.id` (NO ACTION) |
| `plan_date` | `TEXT` | Yes | ? | ? |
| `receipt` | `TEXT` | Yes | ? | ? |
| `preview_digest` | `TEXT` | Yes | ? | ? |

## `security_audit`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `event_id` | `INTEGER` | ? | ? | PK 1 |
| `occurred_at` | `INTEGER` | Yes | ? | ? |
| `actor_id` | `INTEGER` | ? | ? | ? |
| `action` | `TEXT` | Yes | ? | ? |
| `outcome` | `TEXT` | Yes | ? | ? |
| `resource_type` | `TEXT` | ? | ? | ? |
| `resource_id` | `INTEGER` | ? | ? | ? |
| `previous_mac` | `BLOB` | Yes | ? | ? |
| `event_mac` | `BLOB` | Yes | ? | ? |

## `security_state`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `name` | `TEXT` | Yes | ? | PK 1 |
| `value` | `TEXT` | Yes | ? | ? |

## `sign_in_attempts`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `bucket` | `INTEGER` | ? | ? | PK 1 |
| `failures` | `INTEGER` | Yes | ? | ? |
| `reset_at` | `INTEGER` | Yes | ? | ? |

## `student_registration_attempts`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `id` | `INTEGER` | ? | ? | PK 1 |
| `attempts` | `INTEGER` | Yes | ? | ? |
| `reset_at` | `INTEGER` | Yes | ? | ? |

## `study_preferences`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `owner_id` | `INTEGER` | Yes | ? | PK 1, `users.id` (NO ACTION) |
| `daily_budget_minutes` | `INTEGER` | Yes | `120` | ? |
| `theme` | `TEXT` | Yes | `'system'` | ? |

## `study_sessions`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `session_id` | `INTEGER` | ? | ? | PK 1 |
| `topic_id` | `INTEGER` | Yes | ? | `topics.topic_id` (NO ACTION) |
| `scheduled_date` | `TEXT` | Yes | ? | ? |
| `planned_minutes` | `INTEGER` | Yes | ? | ? |
| `actual_minutes` | `INTEGER` | ? | ? | ? |
| `status` | `TEXT` | Yes | `'planned'` | ? |
| `outcome_at` | `TEXT` | ? | ? | ? |
| `rescheduled_from_id` | `INTEGER` | ? | ? | `study_sessions.session_id` (NO ACTION) |
| `deleted_at` | `TEXT` | ? | ? | ? |

## `submitted_plan_sessions`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `submission_id` | `INTEGER` | Yes | ? | PK 1, `plan_submissions.submission_id` (NO ACTION) |
| `session_id` | `INTEGER` | Yes | ? | PK 2, `study_sessions.session_id` (NO ACTION) |
| `planned_minutes` | `INTEGER` | Yes | ? | ? |

## `submitted_saved_plans`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `preview_ref` | `TEXT` | Yes | ? | PK 1, `saved_plans.preview_ref` (NO ACTION) |
| `submission_id` | `INTEGER` | Yes | ? | `plan_submissions.submission_id` (NO ACTION) |

## `topics`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `topic_id` | `INTEGER` | ? | ? | PK 1 |
| `course_id` | `INTEGER` | Yes | ? | `courses.course_id` (NO ACTION) |
| `title` | `TEXT` | Yes | ? | ? |
| `difficulty` | `INTEGER` | Yes | `3` | ? |
| `next_assessment_on` | `TEXT` | ? | ? | ? |
| `deleted_at` | `TEXT` | ? | ? | ? |

## `user_roles`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `user_id` | `INTEGER` | Yes | ? | PK 1, `users.id` (NO ACTION) |
| `role_id` | `INTEGER` | Yes | ? | PK 2, `roles.id` (NO ACTION) |

## `users`

| Column | Declared type | NOT NULL | Default | Key |
| --- | --- | --- | --- | --- |
| `id` | `INTEGER` | ? | ? | PK 1 |
| `username` | `TEXT` | Yes | ? | ? |
| `password_hash` | `TEXT` | Yes | ? | ? |
| `display_name` | `TEXT` | Yes | ? | ? |
| `is_active` | `INTEGER` | Yes | ? | ? |
| `created_at` | `TEXT` | Yes | `strftime('%Y-%m-%dT%H:%M:%fZ', 'now')` | ? |
| `updated_at` | `TEXT` | Yes | `strftime('%Y-%m-%dT%H:%M:%fZ', 'now')` | ? |

The NOT NULL column reports the schema declaration as exposed by SQLite. Integer primary-key behavior and additional table-level constraints follow the linked SQL.

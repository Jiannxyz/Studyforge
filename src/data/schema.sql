-- Course business data. Apply after the application creates its users table.
CREATE TABLE IF NOT EXISTS courses (
    course_id INTEGER PRIMARY KEY CHECK (course_id > 0),
    owner_id INTEGER NOT NULL REFERENCES users(id),
    code TEXT NOT NULL COLLATE NOCASE CHECK (length(trim(code)) BETWEEN 1 AND 20),
    name TEXT NOT NULL CHECK (length(trim(name)) BETWEEN 1 AND 100),
    description TEXT NOT NULL DEFAULT '' CHECK (length(description) <= 500),
    deleted_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS courses_active_owner_code
    ON courses (owner_id, code)
    WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS topics (
    topic_id INTEGER PRIMARY KEY CHECK (topic_id > 0),
    course_id INTEGER NOT NULL REFERENCES courses(course_id),
    title TEXT NOT NULL COLLATE NOCASE CHECK (length(trim(title)) BETWEEN 1 AND 120),
    difficulty INTEGER NOT NULL DEFAULT 3
        CHECK (typeof(difficulty) = 'integer' AND difficulty BETWEEN 1 AND 5),
    next_assessment_on TEXT,
    deleted_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS topics_active_course_title
    ON topics (course_id, title)
    WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS assessment_results (
    result_id INTEGER PRIMARY KEY CHECK (result_id > 0),
    topic_id INTEGER NOT NULL REFERENCES topics(topic_id),
    assessment_name TEXT NOT NULL CHECK (length(trim(assessment_name)) BETWEEN 1 AND 120),
    assessment_name_key TEXT NOT NULL CHECK (length(assessment_name_key) > 0),
    attempt_no INTEGER NOT NULL DEFAULT 1
        CHECK (typeof(attempt_no) = 'integer' AND attempt_no > 0),
    attempted_on TEXT NOT NULL CHECK (date(attempted_on, '+0 days') IS attempted_on),
    score_percent REAL NOT NULL CHECK (
        typeof(score_percent) IN ('integer', 'real')
        AND score_percent BETWEEN 0 AND 100 AND round(score_percent, 2) = score_percent
    ),
    deleted_at TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS assessment_results_active_attempt
    ON assessment_results (topic_id, assessment_name_key, attempt_no)
    WHERE deleted_at IS NULL;

CREATE TABLE IF NOT EXISTS study_sessions (
    session_id INTEGER PRIMARY KEY CHECK (session_id > 0),
    topic_id INTEGER NOT NULL REFERENCES topics(topic_id),
    scheduled_date TEXT NOT NULL CHECK (date(scheduled_date, '+0 days') IS scheduled_date),
    planned_minutes INTEGER NOT NULL
        CHECK (typeof(planned_minutes) = 'integer' AND planned_minutes BETWEEN 1 AND 1440),
    actual_minutes INTEGER CHECK (
        actual_minutes IS NULL
        OR (typeof(actual_minutes) = 'integer' AND actual_minutes BETWEEN 1 AND 1440)
    ),
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'in_progress', 'completed', 'missed')),
    outcome_at TEXT CHECK (
        outcome_at IS NULL
        OR (datetime(outcome_at) IS NOT NULL AND substr(outcome_at, -6) = '+00:00')
    ),
    rescheduled_from_id INTEGER REFERENCES study_sessions(session_id)
        CHECK (rescheduled_from_id <> session_id),
    deleted_at TEXT,
    CHECK ((status IN ('completed', 'missed')) = (outcome_at IS NOT NULL)),
    CHECK (status <> 'completed' OR actual_minutes IS NOT NULL)
);

CREATE INDEX IF NOT EXISTS study_sessions_active_topic_history
    ON study_sessions (topic_id, scheduled_date, session_id)
    WHERE deleted_at IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS study_sessions_active_open_topic_day
    ON study_sessions (topic_id, scheduled_date)
    WHERE deleted_at IS NULL AND status IN ('planned', 'in_progress');

CREATE UNIQUE INDEX IF NOT EXISTS study_sessions_active_replacement
    ON study_sessions (rescheduled_from_id)
    WHERE deleted_at IS NULL AND rescheduled_from_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS study_preferences (
    owner_id INTEGER NOT NULL PRIMARY KEY REFERENCES users(id) CHECK (owner_id > 0),
    daily_budget_minutes INTEGER NOT NULL DEFAULT 120
        CHECK (typeof(daily_budget_minutes) = 'integer' AND daily_budget_minutes BETWEEN 0 AND 1440),
    theme TEXT NOT NULL DEFAULT 'system' CHECK (theme IN ('system', 'light', 'dark'))
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS academic_undo (
    undo_id INTEGER PRIMARY KEY CHECK (undo_id > 0),
    actor_id INTEGER NOT NULL REFERENCES users(id),
    entity TEXT NOT NULL,
    record_id INTEGER NOT NULL CHECK (record_id > 0),
    action TEXT NOT NULL CHECK (action IN ('delete', 'restore_session', 'withdraw_replacement')),
    label TEXT NOT NULL,
    before_json TEXT NOT NULL,
    after_json TEXT NOT NULL,
    performed_at TEXT NOT NULL,
    consumed_at TEXT
);

CREATE INDEX IF NOT EXISTS academic_undo_actor
    ON academic_undo (actor_id, undo_id DESC) WHERE consumed_at IS NULL;

CREATE TABLE IF NOT EXISTS saved_plans (
    preview_ref TEXT PRIMARY KEY NOT NULL,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    plan_date TEXT NOT NULL,
    receipt TEXT NOT NULL,
    preview_digest TEXT NOT NULL
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS submitted_saved_plans (
    preview_ref TEXT PRIMARY KEY NOT NULL REFERENCES saved_plans(preview_ref),
    submission_id INTEGER NOT NULL UNIQUE REFERENCES plan_submissions(submission_id)
) WITHOUT ROWID;

CREATE TABLE IF NOT EXISTS ai_response_cache (
    owner_id INTEGER NOT NULL REFERENCES users(id),
    topic_id INTEGER NOT NULL REFERENCES topics(topic_id),
    task TEXT NOT NULL,
    fingerprint TEXT NOT NULL CHECK (length(fingerprint) = 64),
    protected_content TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    generated_at TEXT NOT NULL,
    PRIMARY KEY (owner_id, topic_id, task)
) WITHOUT ROWID;

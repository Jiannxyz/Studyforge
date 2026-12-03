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

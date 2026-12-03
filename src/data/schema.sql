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

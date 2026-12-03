-- Relational identity schema. Initialize before the Course business schema.

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    username TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (username = trim(username) AND length(username) > 0),
    password_hash TEXT NOT NULL CHECK (length(trim(password_hash)) > 0),
    display_name TEXT NOT NULL CHECK (length(trim(display_name)) > 0),
    is_active INTEGER NOT NULL CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS roles (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    name TEXT NOT NULL COLLATE NOCASE UNIQUE
        CHECK (name = trim(name) AND length(name) > 0)
);

CREATE TABLE IF NOT EXISTS permissions (
    id INTEGER PRIMARY KEY CHECK (id > 0),
    code TEXT NOT NULL UNIQUE CHECK (code = trim(code) AND length(code) > 0)
);

CREATE TABLE IF NOT EXISTS user_roles (
    user_id INTEGER NOT NULL REFERENCES users(id),
    role_id INTEGER NOT NULL REFERENCES roles(id),
    PRIMARY KEY (user_id, role_id)
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id INTEGER NOT NULL REFERENCES roles(id),
    permission_id INTEGER NOT NULL REFERENCES permissions(id),
    PRIMARY KEY (role_id, permission_id)
);

CREATE TABLE IF NOT EXISTS sign_in_attempts (
    bucket INTEGER PRIMARY KEY CHECK (bucket >= 0),
    failures INTEGER NOT NULL CHECK (failures > 0),
    reset_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS desktop_sessions (
    token_digest BLOB PRIMARY KEY NOT NULL CHECK (length(token_digest) = 32),
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
) WITHOUT ROWID;

CREATE INDEX IF NOT EXISTS desktop_sessions_expires_at ON desktop_sessions (expires_at);
CREATE INDEX IF NOT EXISTS desktop_sessions_user_id ON desktop_sessions (user_id);

CREATE TRIGGER IF NOT EXISTS users_revoke_desktop_sessions
AFTER UPDATE OF is_active, password_hash ON users
WHEN NEW.is_active = 0 OR OLD.password_hash <> NEW.password_hash
BEGIN
    DELETE FROM desktop_sessions WHERE user_id = NEW.id;
END;

CREATE TABLE IF NOT EXISTS security_audit (
    event_id INTEGER PRIMARY KEY CHECK (event_id > 0),
    occurred_at INTEGER NOT NULL,
    actor_id INTEGER CHECK (actor_id > 0),
    action TEXT NOT NULL CHECK (length(action) BETWEEN 1 AND 80),
    outcome TEXT NOT NULL CHECK (outcome IN ('success', 'denied', 'failure')),
    resource_type TEXT CHECK (length(resource_type) BETWEEN 1 AND 80),
    resource_id INTEGER CHECK (resource_id > 0),
    previous_mac BLOB NOT NULL CHECK (length(previous_mac) = 32),
    event_mac BLOB NOT NULL CHECK (length(event_mac) = 32)
);
